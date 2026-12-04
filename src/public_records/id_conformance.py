#!/usr/bin/env python3
# Copyright 2026 Senzing, Inc.
# Licensed under the Senzing Source-Available License, Version 1.0 (the "License").
# You may use this file only within the Field of Use defined in the License — i.e.,
# in direct support of a Licensed Senzing Instance. This file is provided "AS IS",
# without warranties or conditions of any kind.
"""Check mapped Senzing JSONL against the identifier crosswalk VOCABULARY.

The crosswalk names, per identifier scheme, the canonical feature + TYPE every source must emit. How a
source's own labels map onto it is the mapper's business; this checks only the OUTPUT, so it works for any
mapper. Runs next to the MCP JSON analyzer (structure); this one is about identifier agreement across sources.

usage: id_conformance.py --crosswalk identifier_crosswalk.json FILE.jsonl [FILE.jsonl ...]
exit:  0 = conformant, 1 = violations, 2 = usage error
"""

import argparse
import collections
import json
import re
import sys

TYPED_FAMILIES = ("NATIONAL_ID", "TAX_ID", "OTHER_ID", "TRUSTED_ID")
COUNTRY_EXPECTED = ("NATIONAL_ID", "TAX_ID", "PASSPORT")


def norm(label):
    return re.sub(r"[^A-Z0-9]+", "_", str(label).upper()).strip("_")


class Vocabulary:
    def __init__(self, crosswalk):
        canonical = crosswalk["canonical"]
        self.types = collections.defaultdict(set)  # family -> canonical TYPE tokens
        self.type_patterns = collections.defaultdict(list)
        self.feature_for = {}  # normalized example label -> specific feature it belongs in
        self.custom_features = {}  # attribute name -> config note
        for key, entry in canonical.items():
            feature = entry["feature"]
            attrs = entry.get("attributes", {})
            for fam in TYPED_FAMILIES:
                token = attrs.get(f"{fam}_TYPE")
                if not token or token == "<TYPE>":
                    continue
                if "<" in token:
                    self.type_patterns[fam].append(re.compile("^" + re.sub(r"<[^>]+>", "[A-Z0-9]+", token) + "$"))
                    self.types[fam].add(token.split("_<")[0])
                else:
                    self.types[fam].add(token)
            if feature not in TYPED_FAMILIES and feature not in ("SSN", "PASSPORT", "DRLIC"):
                for label in [key, *entry.get("synonyms", [])]:
                    self.feature_for[norm(label)] = feature
            if "config" in entry:
                for attr in attrs:
                    self.custom_features[attr] = entry["config"]
        self.non_ids = []
        for item in crosswalk.get("non_identifiers", {}).get("values", []):
            for part in re.split(r"[/,]", re.sub(r"\(.*?\)", "", item["label"])):
                if part.strip():
                    self.non_ids.append(norm(part))

    def type_ok(self, family, token):
        if token in self.types[family]:
            return True
        return any(p.match(token) for p in self.type_patterns[family])

    def is_non_id(self, token):
        t = norm(token)
        return any(t == n or t.endswith("_" + n) or n in t for n in self.non_ids)


def objects(record):
    yield record
    for value in record.values():
        if isinstance(value, list):
            for item in value:
                if isinstance(item, dict):
                    yield item


def check_object(vocab, obj, issues):
    for fam in TYPED_FAMILIES:
        number = obj.get(f"{fam}_NUMBER")
        if not number:
            continue
        token = str(obj.get(f"{fam}_TYPE") or "")
        if fam == "OTHER_ID" and not token:
            issues["OTHER_ID with no TYPE"][""] += 1
            continue
        if token and vocab.is_non_id(token):
            issues["non-identifier mapped as an id"][f"{fam}_TYPE={token}"] += 1
            continue
        specific = vocab.feature_for.get(norm(token)) if token else None
        if specific:
            issues["belongs in a specific feature"][f"{fam}_TYPE={token} -> {specific}"] += 1
            continue
        if token and not vocab.type_ok(fam, token):
            issues["non-canonical TYPE"][f"{fam}_TYPE={token}"] += 1
        if fam in COUNTRY_EXPECTED and not obj.get(f"{fam}_COUNTRY"):
            issues["no issuing country (warn)"][f"{fam}_TYPE={token or '<blank>'}"] += 1
    if obj.get("PASSPORT_NUMBER") and not obj.get("PASSPORT_COUNTRY"):
        issues["no issuing country (warn)"]["PASSPORT"] += 1
    for attr, config in vocab.custom_features.items():
        if obj.get(attr):
            issues["needs engine config (info)"][attr] += 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--crosswalk", required=True)
    parser.add_argument("--max-examples", type=int, default=8)
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    try:
        with open(args.crosswalk, encoding="utf-8") as handle:
            vocab = Vocabulary(json.load(handle))
    except (OSError, ValueError, KeyError) as err:
        print(f"cannot read crosswalk: {err}", file=sys.stderr)
        return 2

    failed = False
    for path in args.files:
        issues = collections.defaultdict(collections.Counter)
        records = 0
        with open(path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                records += 1
                record = json.loads(line)
                for obj in objects(record):
                    check_object(vocab, obj, issues)
        violations = sum(sum(c.values()) for k, c in issues.items() if not k.endswith(("(info)", "(warn)")))
        status = "PASS" if violations == 0 else "FAIL"
        failed |= violations > 0
        print(f"## {path}: {status} — {records} records, {violations} identifier violations")
        for kind in sorted(issues):
            counter = issues[kind]
            print(f"- {kind}: {sum(counter.values())}")
            for label, count in counter.most_common(args.max_examples):
                print(f"    {count:>7}  {label}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
