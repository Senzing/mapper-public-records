"""Shared engine for the YAML-driven source mappers.

Each source reads its file into dict rows (optionally through a `rows` hook in its mapper module) and
hands them here with its YAML spec. The spec holds everything source-specific that is data, not logic:

  data_source   DATA_SOURCE
  record_type   a constant; {column, values: {value: TYPE}, default}; or {present: column, then, else}.
                A value mapped to null omits RECORD_TYPE (the Entity Specification: omit it when unknown)
  record_id     a column, or {hash: [columns]} (a stable digest) for sources with no id of their own;
                `duplicates: skip` drops repeat ids instead of failing
  select        the row filter: {address: [columns], city, state} (whole-token match on the joined
                address) or {column, equals: [values]}; `select_all` disables it
  features      list of {constants: {...}, columns: {ATTR: column}}; a feature is emitted only when one
                of its column values is non-empty. Optional per feature:
                  when: {column, in: [values]} / {column, not_in: [values]}   emit only for these rows
                  unless_same_as: column    skip when its value equals that column's (case-insensitive)
  payload       [columns], {OUT_KEY: column}, or "rest" (every column not used above)
  null_values   values treated as empty; drop_zero_payload drops numeric-zero payload values;
                payload_strip is a regex removed from payload values (e.g. a midnight time on dates)
  encoding / delimiter   for delimited text (a zip holding one such file is read in place)

Output is Senzing JSONL in the FEATURES-array shape, no empty values, RECORD_ID unique per run.
"""

import csv
import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass
from pathlib import Path

import yaml

csv.field_size_limit(1 << 24)


def read_jsonl(path):
    """The records of a JSONL file (blank lines skipped)."""
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def load_yaml(path):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def clean(value):
    """The value as a string with runs of whitespace collapsed and ends trimmed ("" for None)."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def is_zero(value):
    try:
        return float(value) == 0
    except ValueError:
        return False


def read_csv(path, spec):
    """Dict rows of a delimited file, or of the single file inside a zip; encoding/delimiter from the spec."""
    encoding, delimiter = spec.get("encoding", "utf-8-sig"), spec.get("delimiter", ",")
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            (member,) = archive.namelist()
            with archive.open(member) as raw:
                text = io.TextIOWrapper(raw, encoding=encoding, newline="")
                yield from csv.DictReader(text, delimiter=delimiter)
        return
    with open(path, newline="", encoding=encoding) as handle:
        yield from csv.DictReader(handle, delimiter=delimiter)


def token_regex(token, left=" ,"):
    """A whole token: start/space/comma (plus any extra `left` chars) before, end/space/comma after."""
    return re.compile(rf"(^|[{re.escape(left)}]){re.escape(token)}($|[ ,])")


def selector(select):
    """A row predicate for the spec's `select` block (no block keeps every row)."""
    if not select:
        return lambda row: True
    match select:
        case {"address": cols, "city": city, "state": state}:
            city_re = token_regex(city.lower())
            state_re = token_regex(state.lower(), left=" ,-")

            def by_address(row):
                text = ", ".join(clean(row.get(c)) for c in cols).lower()
                return bool(city_re.search(text) and state_re.search(text))

            return by_address
        case {"column": column, "equals": values}:
            wanted = {str(v).upper() for v in values}
            return lambda row: clean(row.get(column)).upper() in wanted
        case _:
            raise ValueError(f"unsupported select block: {select}")


class Mapper:
    """Maps one source's rows to Senzing records according to its spec."""

    def __init__(self, spec):
        self.spec = spec
        self.nulls = {str(v).upper() for v in spec.get("null_values", [""])} | {""}
        self.drop_zero = spec.get("drop_zero_payload", False)
        self.strip = re.compile(spec["payload_strip"]) if spec.get("payload_strip") else None
        rid = spec["record_id"]
        self.used = set(rid["hash"]) if isinstance(rid, dict) else {rid}
        for feat in spec["features"]:
            self.used.update(feat.get("columns", {}).values())
        self.dups = 0
        self.seen = set()

    def value(self, row, column):
        v = clean(row.get(column))
        return "" if v.upper() in self.nulls else v

    def record_id(self, row):
        rid = self.spec["record_id"]
        if not isinstance(rid, dict):
            return self.value(row, rid)
        parts = [self.value(row, c) for c in rid["hash"]]
        return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16] if any(parts) else ""

    def record_type(self, row):
        """The row's RECORD_TYPE, or None to omit it."""
        match self.spec["record_type"]:
            case {"present": column, "then": then, "else": otherwise}:
                return then if self.value(row, column) else otherwise
            case {"column": column, "values": values, "default": default}:
                return values.get(self.value(row, column), default)
            case constant:
                return constant

    def applies(self, feat, row):
        """Whether a feature's `when` / `unless_same_as` conditions allow it for this row."""
        when = feat.get("when")
        if when:
            value = self.value(row, when["column"])
            if "in" in when and value not in when["in"]:
                return False
            if "not_in" in when and value in when["not_in"]:
                return False
        other = feat.get("unless_same_as")
        if other:
            mine = [self.value(row, c).upper() for c in feat["columns"].values()]
            if self.value(row, other).upper() in mine:
                return False
        return True

    def features(self, row):
        rtype = self.record_type(row)
        out = [{"RECORD_TYPE": rtype}] if rtype else []
        for feat in self.spec["features"]:
            if not self.applies(feat, row):
                continue
            attrs = {a: self.value(row, c) for a, c in feat.get("columns", {}).items()}
            attrs = {a: v for a, v in attrs.items() if v}
            if attrs:
                out.append({**feat.get("constants", {}), **attrs})
        return out

    def payload(self, row):
        spec = self.spec.get("payload", {})
        if spec == "rest":
            pairs = [(c, c) for c in row if c and c not in self.used]
        else:
            pairs = spec.items() if isinstance(spec, dict) else [(c, c) for c in spec]
        out = {}
        for key, column in pairs:
            v = self.value(row, column)
            if v and self.strip:
                v = self.strip.sub("", v)
            if v and not (self.drop_zero and is_zero(v)):
                out[key] = v
        return out

    def record(self, row):
        """Map one row; None when it has no RECORD_ID (or repeats one under duplicates: skip)."""
        rid = self.record_id(row)
        if not rid:
            return None
        if rid in self.seen:
            if self.spec.get("duplicates") == "skip":
                self.dups += 1
                return None
            raise ValueError(f"duplicate RECORD_ID {rid}")
        self.seen.add(rid)
        rec = {"DATA_SOURCE": self.spec["data_source"], "RECORD_ID": rid, "FEATURES": self.features(row)}
        rec.update(self.payload(row))
        return rec


@dataclass
class Counts:
    """What one mapping run read and wrote."""

    read: int = 0
    selected: int = 0
    written: int = 0
    no_id: int = 0
    duplicates: int = 0

    def __str__(self):
        return (f"read {self.read}, selected {self.selected}, wrote {self.written}, no RECORD_ID {self.no_id}, "
                f"duplicate RECORD_ID skipped {self.duplicates}")


def map_rows(rows, spec, output, select_all=False):
    """Select, map and write `rows` to the JSONL file `output`; return the Counts."""
    keep = (lambda row: True) if select_all else selector(spec.get("select"))
    mapper, counts = Mapper(spec), Counts()
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w", encoding="utf-8") as out:
        for row in rows:
            counts.read += 1
            if not keep(row):
                continue
            counts.selected += 1
            rec = mapper.record(row)
            if rec is None:
                continue
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            counts.written += 1
    counts.duplicates = mapper.dups
    counts.no_id = counts.selected - counts.written - counts.duplicates
    return counts
