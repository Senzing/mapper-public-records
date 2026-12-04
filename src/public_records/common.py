# Copyright 2026 Senzing, Inc.
# Licensed under the Senzing Source-Available License, Version 1.0 (the "License").
# You may use this file only within the Field of Use defined in the License — i.e.,
# in direct support of a Licensed Senzing Instance. This file is provided "AS IS",
# without warranties or conditions of any kind.
"""Shared engine for the demo-dataset source mappers (scripts/mappers/map_*.py).

Each mapper reads its source into dict rows and hands them here with its YAML spec. The spec holds
everything source-specific that is data rather than logic:

  data_source / record_type / record_id   DATA_SOURCE, RECORD_TYPE and the RECORD_ID column
              record_type may be {column, values: {value: TYPE}, default} or {present: column, then,
              else} for mixed person/org lists;
              record_id may be {hash: [cols]} (a stable digest) for sources with no id of their own,
              and duplicates: skip drops repeat ids (e.g. identical rows) instead of failing
  select      the row filter: {address: [cols], city, state} (CORD's Las Vegas rule) or
              {column, equals: [values]}; --all on the command line disables it
  features    list of {constants: {...}, columns: {ATTR: column}}; a feature is emitted only when
              one of its column values is non-empty
  payload     [columns], {OUT_KEY: column}, or "rest" (every column not used above)
  null_values values treated as empty; drop_zero_payload drops numeric-zero payload values;
              payload_strip is a regex removed from payload values (e.g. a midnight time on dates)

Output is Senzing JSONL in the FEATURES-array shape, no empty values, RECORD_ID unique per run.
"""

import argparse
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml


def load_spec(path):
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def base_args(description, spec_default):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("input", help="source file")
    parser.add_argument("output", help="Senzing JSONL to write")
    parser.add_argument("--spec", default=spec_default, help="mapping YAML (default: next to the script)")
    parser.add_argument("--all", action="store_true", help="skip the row selection (map every row)")
    return parser


def read_csv(path, spec):
    """Rows of a delimited file; `encoding` and `delimiter` come from the spec."""
    with open(path, newline="", encoding=spec.get("encoding", "utf-8-sig")) as handle:
        yield from csv.DictReader(handle, delimiter=spec.get("delimiter", ","))


def main(doc, script, spec_name, reader=read_csv):
    """Entry point shared by the map_*.py scripts: parse args, load the spec, map `reader`'s rows."""
    args = base_args(doc.splitlines()[0], Path(script).with_name(spec_name)).parse_args()
    spec = load_spec(args.spec)
    run(reader(args.input, spec), args, spec)


def token_regex(token, left=" ,"):
    # A whole token: start/space/comma (plus any extra `left` chars) before, end/space/comma after.
    return re.compile(rf"(^|[{re.escape(left)}]){re.escape(token)}($|[ ,])")


def selector(select):
    """Return a row predicate for the spec's `select` block (None = keep everything)."""
    if not select:
        return lambda row: True
    if "address" in select:
        city = token_regex(select["city"].lower())
        state = token_regex(select["state"].lower(), left=" ,-")
        cols = select["address"]

        def by_address(row):
            text = ", ".join(clean(row.get(c)) for c in cols).lower()
            return bool(city.search(text) and state.search(text))

        return by_address
    wanted = {str(v).upper() for v in select["equals"]}
    return lambda row: clean(row.get(select["column"])).upper() in wanted


def clean(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def is_zero(value):
    try:
        return float(value) == 0
    except ValueError:
        return False


class Mapper:
    def __init__(self, spec):
        self.spec = spec
        self.nulls = {str(v).upper() for v in spec.get("null_values", [""])} | {""}
        self.drop_zero = spec.get("drop_zero_payload", False)
        self.strip = re.compile(spec["payload_strip"]) if spec.get("payload_strip") else None
        rid = spec["record_id"]
        self.used = set(rid["hash"]) if isinstance(rid, dict) else {rid}
        self.skip_dups = spec.get("duplicates") == "skip"
        self.dups = 0
        for feat in spec["features"]:
            self.used.update(feat.get("columns", {}).values())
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
        rtype = self.spec["record_type"]
        if not isinstance(rtype, dict):
            return rtype
        if "present" in rtype:
            return rtype["then"] if self.value(row, rtype["present"]) else rtype["else"]
        return rtype["values"].get(self.value(row, rtype["column"]), rtype["default"])

    def features(self, row):
        out = [{"RECORD_TYPE": self.record_type(row)}]
        for feat in self.spec["features"]:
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
            if self.skip_dups:
                self.dups += 1
                return None
            raise ValueError(f"duplicate RECORD_ID {rid}")
        self.seen.add(rid)
        rec = {"DATA_SOURCE": self.spec["data_source"], "RECORD_ID": rid, "FEATURES": self.features(row)}
        rec.update(self.payload(row))
        return rec


def run(rows, args, spec):
    """Select, map and write `rows`; print a one-line count summary to stderr."""
    keep = (lambda row: True) if args.all else selector(spec.get("select"))
    mapper = Mapper(spec)
    read = written = no_id = 0
    with open(args.output, "w", encoding="utf-8") as out:
        for row in rows:
            read += 1
            if not keep(row):
                continue
            rec = mapper.record(row)
            if rec is None:
                no_id += 1
                continue
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            written += 1
    no_id -= mapper.dups
    summary = f"read {read}, wrote {written}, no RECORD_ID {no_id}, duplicate RECORD_ID skipped {mapper.dups}"
    print(f"{spec['data_source']}: {summary}", file=sys.stderr)
