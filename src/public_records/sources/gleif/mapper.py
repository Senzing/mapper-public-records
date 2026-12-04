#!/usr/bin/env python3
# Copyright 2026 Senzing, Inc.
# Licensed under the Senzing Source-Available License, Version 1.0 (the "License").
# You may use this file only within the Field of Use defined in the License — i.e.,
# in direct support of a Licensed Senzing Instance. This file is provided "AS IS",
# without warranties or conditions of any kind.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml>=6"]
# ///
"""Build the demo GLEIF city files (gleif-<city>.jsonl) directly from the GLEIF Golden Copy; data in gleif.yaml.

usage: uv run --script build_gleif.py --dl DL_DIR --out OUT_DIR [--spec gleif.yaml] [--no-fetch]

Steps: ask the golden-copy API for the latest publish and download each `source.files` kind (CSV zip)
into DL_DIR unless a complete copy is there (DL_DIR/manifest.json records date, URL, bytes, sha256);
fetch the Registration Authorities list and check gleif.yaml's RA table against it; then stream the
CSVs straight out of the zips (never extracted):
  lei2   entity records -> Senzing records for every LEI whose legal/headquarters address is in a city
  rr     ACTIVE parent / branch / fund relationships -> REL_POINTERs between selected LEIs (and the
         target's REL_ANCHOR); every parent LEI is also kept as a payload value
  repex  reporting exceptions (why no parent is reported) -> payload

Senzing config: the output uses features a default config lacks. Apply the file gleif.yaml names as
`senzing_config` (`sz_configtool -f`) before loading; the run ends by printing its path.
"""

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from mapper_common import clean, token_regex  # noqa: E402  (shared whole-token rule)

csv.field_size_limit(1 << 24)


# ---------------------------------------------------------------- download


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def get_json(url):
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.api+json, application/json"})
    with urllib.request.urlopen(request) as response:
        return json.load(response)


def download(url, dest, size):
    """Fetch `url` to `dest` unless a file of the expected byte `size` is already there."""
    if dest.exists() and dest.stat().st_size == size:
        return
    print(f"downloading {url}", file=sys.stderr)
    partial = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(url) as response, open(partial, "wb") as handle:
        while block := response.read(1 << 20):
            handle.write(block)
    if partial.stat().st_size != size:
        sys.exit(f"{url}: got {partial.stat().st_size} bytes, the API says {size}")
    partial.rename(dest)


def fetch(spec, dl_dir):
    """Download the latest publish's files; return {kind: zip path} and write DL_DIR/manifest.json."""
    source = spec["source"]
    publish = get_json(source["api"])["data"]
    manifest = {"publish_date": publish["publish_date"], "api": source["api"], "files": {}}
    for kind in source["files"]:
        entry = publish[kind]["full_file"][source["format"]]
        dest = dl_dir / entry["url"].rsplit("/", 1)[-1]
        download(entry["url"], dest, entry["size"])
        manifest["files"][kind] = {"file": dest.name, "url": entry["url"], "bytes": entry["size"],
                                   "records": entry["record_count"], "sha256": sha256(dest)}
    ra_file = dl_dir / "registration-authorities.json"
    if not ra_file.exists():
        authorities, page = [], 1
        while True:
            body = get_json(source["registration_authorities"].format(page=page))
            authorities += body["data"]
            if page >= body["meta"]["pagination"]["lastPage"]:
                break
            page += 1
        ra_file.write_text(json.dumps(authorities, ensure_ascii=False))
    manifest["registration_authorities"] = {"file": ra_file.name, "sha256": sha256(ra_file)}
    (dl_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return {kind: dl_dir / f["file"] for kind, f in manifest["files"].items()}


def local_files(spec, dl_dir):
    """--no-fetch: the zips named by DL_DIR/manifest.json."""
    manifest = json.loads((dl_dir / "manifest.json").read_text())
    return {kind: dl_dir / manifest["files"][kind]["file"] for kind in spec["source"]["files"]}


def check_authorities(spec, dl_dir):
    """Every RA code in gleif.yaml must exist in GLEIF's RA list."""
    known = {item["id"] for item in json.loads((dl_dir / "registration-authorities.json").read_text())}
    listed = set(spec["registration_authorities"]) | set(spec.get("placeholder_authorities", []))
    missing = sorted(listed - known)
    if missing:
        sys.exit(f"gleif.yaml names RA codes absent from GLEIF's list: {missing}")


def rows(zip_path):
    """Dict rows of the single CSV inside `zip_path`, streamed."""
    with zipfile.ZipFile(zip_path) as archive:
        (member,) = archive.namelist()
        with archive.open(member) as raw:
            yield from csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8", newline=""))


# ---------------------------------------------------------------- mapping


def expand(group, n):
    return {k: (v.format(n=n) if isinstance(v, str) else v) for k, v in group.items()}


class GleifMapper:
    def __init__(self, spec):
        self.spec = spec
        self.col = spec["columns"]
        self.nulls = {str(v).upper() for v in spec["null_values"]}
        self.cities = {
            name: ([token_regex(t.lower(), left=" ,-") for t in rule["tokens"]],
                   [token_regex(t.lower(), left=" ,-") for t in rule.get("require", [])])
            for name, rule in spec["cities"].items()
        }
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
        """[(ADDR_TYPE, attrs, selection text)] for every mapped address, deduplicated."""
        col, out, seen = self.col, [], {}
        for prefix, kind, type_col in self.address_groups():
            kind = kind or clean(row.get(type_col))
            addr_type = self.spec["address_types"].get(kind)
            if not addr_type:
                continue
            part = lambda name: clean(row.get(f"{prefix}.{name}"))  # noqa: E731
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
            text = ", ".join(v for v in [*lines, part(col["address_city"]), region,
                                         part(col["address_country"]), part(col["address_postal"])] if v).lower()
            key = tuple(sorted(attrs.items()))
            if key in seen:  # identical legal + headquarters: keep it once, as BUSINESS
                if addr_type == "BUSINESS":
                    out[seen[key]] = ("BUSINESS", attrs, text)
                continue
            seen[key] = len(out)
            out.append((addr_type, attrs, text))
        return out

    def select(self, addresses):
        """City names whose rule one of the addresses satisfies."""
        found = []
        for name, (tokens, required) in self.cities.items():
            for _, _, text in addresses:
                if any(t.search(text) for t in tokens) and all(r.search(text) for r in required):
                    found.append(name)
                    break
        return found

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

    def record(self, row):
        """(record, [city]) for a lei2 row, or (None, []) when it is skipped or in no city."""
        status = clean(row.get(self.col["registration_status"]))
        if status in self.spec["skip_registration_status"]:
            return None, []
        addresses = self.addresses(row)
        cities = self.select(addresses)
        if not cities:
            return None, []
        lei = clean(row.get(self.col["lei"]))
        # REF_LEI_ID repeats the record's own LEI as an A1ES feature (dev-data/engine-config/
        # gleif_config_updates.gtc): only GLEIF records carry it, so two LEIs never co-resolve, however
        # much else (a fund family's shared registration number) they have in common.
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
        features += [{"ADDR_TYPE": t, **a} for t, a, _ in addresses]
        rec = {"DATA_SOURCE": self.spec["data_source"], "RECORD_ID": lei, "FEATURES": features}
        rec.update(self.payload(row))
        return rec, cities

    # -- level 2

    def relationships(self, rr_rows, selected):
        """{child LEI: [(role, parent LEI)]} for ACTIVE relationships whose child is selected."""
        col, roles = self.col, self.spec["relationship_roles"]
        skip = set(self.spec["skip_relationship_registration_status"])
        out = defaultdict(list)
        for row in rr_rows:
            child = clean(row.get(col["rr_child"]))
            role = roles.get(clean(row.get(col["rr_type"])))
            if child not in selected or not role:
                continue
            if clean(row.get(col["rr_status"])) != self.spec["relationship_status"]:
                continue
            if clean(row.get(col["rr_registration_status"])) in skip:
                continue
            parent = clean(row.get(col["rr_parent"]))
            if parent and parent != child and (role, parent) not in out[child]:
                out[child].append((role, parent))
        return out

    def exceptions(self, repex_rows, selected):
        """{LEI: {payload key: reasons}} for selected LEIs."""
        col, keys = self.col, self.spec["exception_payload"]
        out = defaultdict(dict)
        for row in repex_rows:
            lei = clean(row.get(col["repex_lei"]))
            key = keys.get(clean(row.get(col["repex_category"])))
            if lei not in selected or not key:
                continue
            reasons = [clean(row.get(col["repex_reason"].format(n=n))) for n in range(1, col["repex_reason_repeat"] + 1)]
            reasons = [r for r in reasons if r]
            if reasons:
                have = out[lei].get(key, "")
                merged = [*filter(None, have.split("; ")), *(r for r in reasons if r not in have.split("; "))]
                out[lei][key] = "; ".join(merged)
        return out

    def link(self, records, rels, excs):
        """Add REL_POINTERs (to loaded parents), the targets' REL_ANCHOR and the level-2 payload."""
        domain, payload_keys = self.spec["domain"], self.spec["relationship_payload"]
        targets = {parent for pairs in rels.values() for _, parent in pairs if parent in records}
        for lei, rec in records.items():
            if lei in targets:
                rec["FEATURES"].append({"REL_ANCHOR_DOMAIN": domain, "REL_ANCHOR_KEY": lei})
            for role, parent in rels.get(lei, []):
                if parent in records:
                    rec["FEATURES"].append({"REL_POINTER_DOMAIN": domain, "REL_POINTER_KEY": parent,
                                            "REL_POINTER_ROLE": role})
                key = payload_keys.get(role)
                if key:
                    rec[key] = "; ".join(filter(None, [rec.get(key), parent]))
            rec.update(excs.get(lei, {}))


# ---------------------------------------------------------------- main


def build(spec, files, out_dir):
    mapper = GleifMapper(spec)
    records, cities, read = {}, defaultdict(list), 0
    for row in rows(files["lei2"]):
        read += 1
        rec, found = mapper.record(row)
        for city in found:
            cities[city].append(rec["RECORD_ID"])
        if rec:
            records[rec["RECORD_ID"]] = rec
    print(f"lei2: read {read:,}, selected {len(records):,}", file=sys.stderr)
    rels = mapper.relationships(rows(files["rr"]), records)
    excs = mapper.exceptions(rows(files["repex"]), records)
    mapper.link(records, rels, excs)
    pointers = sum(1 for r in records.values() for f in r["FEATURES"] if "REL_POINTER_KEY" in f)
    print(f"rr: {sum(map(len, rels.values())):,} relationships of selected children, {pointers:,} to loaded parents; "
          f"repex: {len(excs):,} LEIs with exceptions", file=sys.stderr)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name in spec["cities"]:
        path = out_dir / spec["output"].format(name=name)
        with open(path, "w", encoding="utf-8") as handle:
            for lei in sorted(cities[name]):
                handle.write(json.dumps(records[lei], ensure_ascii=False) + "\n")
        print(f"{path}: {len(cities[name]):,} records", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dl", type=Path, required=True, help="download directory (kept between runs)")
    ap.add_argument("--out", type=Path, required=True, help="output directory for gleif-<city>.jsonl")
    ap.add_argument("--spec", type=Path, default=HERE / "gleif.yaml")
    ap.add_argument("--no-fetch", action="store_true", help="reuse the zips named by <dl>/manifest.json")
    args = ap.parse_args()
    spec = yaml.safe_load(args.spec.read_text(encoding="utf-8"))
    dl_dir = args.dl.expanduser()
    dl_dir.mkdir(parents=True, exist_ok=True)
    files = local_files(spec, dl_dir) if args.no_fetch else fetch(spec, dl_dir)
    check_authorities(spec, dl_dir)
    build(spec, files, args.out.expanduser())
    config = (args.spec.parent / spec["senzing_config"]).resolve()
    print(f"Senzing config: apply {config} (sz_configtool -f) before loading", file=sys.stderr)


if __name__ == "__main__":
    main()
