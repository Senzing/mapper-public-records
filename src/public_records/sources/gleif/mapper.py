"""GLEIF Golden Copy -> GLEIF records (one JSONL file); mapping data in gleif.yaml.

The three Golden Copy CSV zips are streamed, never extracted, and no record is held in memory:
  lei2   entity records -> one Senzing record per LEI (read twice: first for the set of mapped LEIs,
         then to write the records)
  rr     ACTIVE parent / branch / fund relationships -> REL_POINTERs between mapped LEIs (and the
         target's REL_ANCHOR); every parent LEI is also kept as a payload value
  repex  reporting exceptions (why no parent is reported) -> payload
gleif.yaml's registration-authority table is checked against GLEIF's RA list first.

Senzing config: the output uses features a default config lacks. Apply the file gleif.yaml names as
`senzing_config` (`sz_configtool -f`) before loading; the build prints its path.
"""

import csv
import io
import json
import re
import sys
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from public_records.common import clean

csv.field_size_limit(1 << 24)


class UnknownAuthority(Exception):
    """gleif.yaml names a registration authority GLEIF does not list."""


def check_authorities(spec, ra_path):
    """Every RA code in gleif.yaml must exist in GLEIF's RA list (the saved JSON array at `ra_path`)."""
    known = {item["id"] for item in json.loads(Path(ra_path).read_text(encoding="utf-8"))}
    listed = set(spec["registration_authorities"]) | set(spec.get("placeholder_authorities", []))
    missing = sorted(listed - known)
    if missing:
        raise UnknownAuthority(f"gleif.yaml names RA codes absent from GLEIF's list: {missing}")


def rows(zip_path):
    """Dict rows of the single CSV inside `zip_path`, streamed."""
    with zipfile.ZipFile(zip_path) as archive:
        (member,) = archive.namelist()
        with archive.open(member) as raw:
            yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))


def latest_files(source, get_json):
    """sources.yaml `files` for the newest publish named by `latest_api` (other kinds unchanged, unpinned)."""
    publish = get_json(source["latest_api"])["data"]
    files = {}
    for kind, entry in source["files"].items():
        if kind not in publish:
            files[kind] = {**entry, "sha256": None}
            continue
        latest = publish[kind]["full_file"][source["latest_format"]]
        files[kind] = {"file": latest["url"].rsplit("/", 1)[-1], "url": latest["url"], "bytes": latest["size"],
                       "records": latest["record_count"], "sha256": None}
    print(f"GLEIF latest publish {publish.get('publish_date', '?')}", file=sys.stderr)
    return files


def expand(group, n):
    return {k: (v.format(n=n) if isinstance(v, str) else v) for k, v in group.items()}


class GleifMapper:
    """Maps lei2 rows to Senzing records and adds the level-2 relationships and exceptions."""

    def __init__(self, spec):
        self.spec = spec
        self.col = spec["columns"]
        self.nulls = {str(v).upper() for v in spec["null_values"]}
        self.authorities = spec["registration_authorities"]
        self.placeholders = set(spec.get("placeholder_authorities", []))

    # -- addresses

    def address_groups(self):
        """(prefix, kind column or fixed kind) for every address slot."""
        for group in self.col["addresses"]:
            for n in range(1, group.get("repeat", 1) + 1):
                g = expand(group, n)
                yield g["prefix"], g.get("kind"), g.get("type")

    def addresses(self, row):
        """[(ADDR_TYPE, attrs)] for every mapped address, deduplicated."""
        col, out, seen = self.col, [], {}
        for prefix, kind, type_col in self.address_groups():
            kind = kind or clean(row.get(type_col))
            addr_type = self.spec["address_types"].get(kind)
            if not addr_type:
                continue

            def part(name, prefix=prefix):
                return clean(row.get(f"{prefix}.{name}"))

            lines = [v for v in (part(n) for n in col["address_lines"]) if v]
            if len(lines) > 6:
                lines = lines[:5] + [" ".join(lines[5:])]
            region = part(col["address_region"])
            attrs = {f"ADDR_LINE{i}": v for i, v in enumerate(lines, 1)}
            attrs.update({"ADDR_CITY": part(col["address_city"]),
                          "ADDR_STATE": region.split("-", 1)[1] if "-" in region else region,
                          "ADDR_POSTAL_CODE": part(col["address_postal"]),
                          "ADDR_COUNTRY": part(col["address_country"])})
            attrs = {k: v for k, v in attrs.items() if v}
            if not attrs:
                continue
            key = tuple(sorted(attrs.items()))
            if key in seen:  # identical legal + headquarters: keep it once, as BUSINESS
                if addr_type == "BUSINESS":
                    out[seen[key]] = ("BUSINESS", attrs)
                continue
            seen[key] = len(out)
            out.append((addr_type, attrs))
        return out

    # -- names and ids

    def names(self, row):
        out, seen = [], set()
        legal = clean(row.get(self.col["legal_name"]))
        if legal:
            out.append({"NAME_TYPE": "PRIMARY", "NAME_ORG": legal})
            seen.add(legal.upper())
        for group in self.col["other_names"]:
            for n in range(1, group["repeat"] + 1):
                g = expand(group, n)
                name = clean(row.get(g["value"]))
                if not name or name.upper() in seen:
                    continue
                seen.add(name.upper())
                name_type = self.spec["name_types"].get(clean(row.get(g["type"])), "AKA")
                out.append({"NAME_TYPE": name_type, "NAME_ORG": name})
        return out

    def id_value(self, row, column):
        v = clean(row.get(column))
        return "" if v.upper() in self.nulls else v

    def registration_id(self, row):
        """The registration authority's entity id as a crosswalk-conformant identifier feature (or None)."""
        number = self.id_value(row, self.col["ra_entity_id"])
        if not number:
            return None
        ra = clean(row.get(self.col["ra_id"]))
        country = clean(row.get(self.col["jurisdiction"]))[:2].upper()
        rule = self.authorities.get(ra) or {}
        for alt in rule.get("ids", []):
            if re.fullmatch(alt.get("pattern", ".*"), number):
                return {**alt["feature"], alt["number"]: number} if "feature" in alt else None
        feature = {"NATIONAL_ID_NUMBER": number}
        if ra not in self.placeholders:  # a real register: its scheme is the registration number
            feature["NATIONAL_ID_TYPE"] = "REGISTRATION_NUMBER"
            for sub in rule.get("subtypes", []):
                if re.fullmatch(sub["pattern"], number):
                    feature["NATIONAL_ID_SUBTYPE"] = sub["subtype"]
                    break
        if country:
            feature["NATIONAL_ID_COUNTRY"] = country
        return feature

    def payload(self, row):
        out = {}
        for key, column in self.spec["payload"].items():
            v = clean(row.get(column))
            if v:
                out[key] = v
        return out

    def mapped_lei(self, row):
        """The row's LEI, or "" when its registration status is skipped (or it has no LEI)."""
        if clean(row.get(self.col["registration_status"])) in self.spec["skip_registration_status"]:
            return ""
        return clean(row.get(self.col["lei"]))

    def record(self, row):
        """The Senzing record for a lei2 row, or None when it is not mapped."""
        lei = self.mapped_lei(row)
        if not lei:
            return None
        # REF_LEI_ID repeats the record's own LEI as an A1ES feature (registered by gleif_config_updates.gtc
        # next to this module): only GLEIF records carry it, so two LEIs never co-resolve, however much
        # else (a fund family's shared registration number) they have in common.
        features = [{"RECORD_TYPE": self.spec["record_type"]}, *self.names(row), {"LEI_NUMBER": lei},
                    {"REF_LEI_ID": lei}]
        reg = self.registration_id(row)
        if reg:
            features.append(reg)
        jurisdiction = clean(row.get(self.col["jurisdiction"]))
        if jurisdiction:
            features.append({"REGISTRATION_COUNTRY": jurisdiction[:2].upper()})
        created = clean(row.get(self.col["creation_date"]))[:10]
        if created:
            features.append({"REGISTRATION_DATE": created})
        features += [{"ADDR_TYPE": t, **a} for t, a in self.addresses(row)]
        rec = {"DATA_SOURCE": self.spec["data_source"], "RECORD_ID": lei, "FEATURES": features}
        rec.update(self.payload(row))
        return rec

    # -- level 2

    def relationships(self, rr_rows, mapped):
        """{child LEI: [(role, parent LEI)]} for ACTIVE relationships whose child is mapped."""
        col, roles = self.col, self.spec["relationship_roles"]
        skip = set(self.spec["skip_relationship_registration_status"])
        out = defaultdict(list)
        for row in rr_rows:
            child = clean(row.get(col["rr_child"]))
            role = roles.get(clean(row.get(col["rr_type"])))
            if child not in mapped or not role:
                continue
            if clean(row.get(col["rr_status"])) != self.spec["relationship_status"]:
                continue
            if clean(row.get(col["rr_registration_status"])) in skip:
                continue
            parent = clean(row.get(col["rr_parent"]))
            if parent and parent != child and (role, parent) not in out[child]:
                out[child].append((role, parent))
        return out

    def exceptions(self, repex_rows, mapped):
        """{LEI: {payload key: reasons}} for mapped LEIs."""
        col, keys = self.col, self.spec["exception_payload"]
        out = defaultdict(dict)
        for row in repex_rows:
            lei = clean(row.get(col["repex_lei"]))
            key = keys.get(clean(row.get(col["repex_category"])))
            if lei not in mapped or not key:
                continue
            reasons = [clean(row.get(col["repex_reason"].format(n=n)))
                       for n in range(1, col["repex_reason_repeat"] + 1)]
            reasons = [r for r in reasons if r]
            if reasons:
                have = out[lei].get(key, "")
                merged = [*filter(None, have.split("; ")), *(r for r in reasons if r not in have.split("; "))]
                out[lei][key] = "; ".join(merged)
        return out

    def link(self, rec, level2):
        """Add the record's REL_POINTERs (to mapped parents), its REL_ANCHOR and its level-2 payload."""
        lei, domain, payload_keys = rec["RECORD_ID"], self.spec["domain"], self.spec["relationship_payload"]
        if lei in level2.targets:
            rec["FEATURES"].append({"REL_ANCHOR_DOMAIN": domain, "REL_ANCHOR_KEY": lei})
        for role, parent in level2.relationships.get(lei, []):
            if parent in level2.mapped:
                rec["FEATURES"].append({"REL_POINTER_DOMAIN": domain, "REL_POINTER_KEY": parent,
                                        "REL_POINTER_ROLE": role})
            key = payload_keys.get(role)
            if key:
                rec[key] = "; ".join(filter(None, [rec.get(key), parent]))
        rec.update(level2.exceptions.get(lei, {}))


@dataclass
class Level2:
    """The mapped LEIs and their level-2 data: relationships, the parents they point at and exceptions."""

    mapped: set
    relationships: dict
    exceptions: dict
    targets: set = field(init=False)

    def __post_init__(self):
        self.targets = {parent for pairs in self.relationships.values() for _, parent in pairs
                        if parent in self.mapped}


def mapped_leis(mapper, lei2_rows):
    """The set of LEIs the build maps (first pass over lei2)."""
    leis, read = set(), 0
    for row in lei2_rows:
        read += 1
        lei = mapper.mapped_lei(row)
        if lei:
            leis.add(lei)
    print(f"lei2: read {read:,}, mapped {len(leis):,}", file=sys.stderr)
    return leis


def build(spec, files, out_dir, output):
    """Map the Golden Copy `files` ({kind: path}) to the one JSONL file `output`; return [(path, records)]."""
    check_authorities(spec, files["registration_authorities"])
    mapper = GleifMapper(spec)
    mapped = mapped_leis(mapper, rows(files["lei2"]))
    level2 = Level2(mapped, mapper.relationships(rows(files["rr"]), mapped),
                    mapper.exceptions(rows(files["repex"]), mapped))
    out_dir.mkdir(parents=True, exist_ok=True)
    path, written, pointers = out_dir / output, 0, 0
    with open(path, "w", encoding="utf-8") as handle:
        for row in rows(files["lei2"]):
            rec = mapper.record(row)
            if rec is None:
                continue
            mapper.link(rec, level2)
            pointers += sum(1 for f in rec["FEATURES"] if "REL_POINTER_KEY" in f)
            handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
            written += 1
    print(f"rr: {sum(map(len, level2.relationships.values())):,} relationships of mapped children, {pointers:,} "
          f"to mapped parents; repex: {len(level2.exceptions):,} LEIs with exceptions", file=sys.stderr)
    return [(path, written)]
