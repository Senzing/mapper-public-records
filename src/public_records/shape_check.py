#!/usr/bin/env python3
# Copyright 2026 Senzing, Inc.
# Licensed under the Senzing Source-Available License, Version 1.0 (the "License").
# You may use this file only within the Field of Use defined in the License — i.e.,
# in direct support of a Licensed Senzing Instance. This file is provided "AS IS",
# without warranties or conditions of any kind.
"""Check that every record in Senzing JSONL files has the Entity Specification's FEATURES-array shape.

A record passes when: it has a non-empty FEATURES list; FEATURES is the only list/object at the root; no
registered feature attribute is at the root; every FEATURES object is non-empty, uses registered attributes
of ONE feature only and has no empty values; REL_ANCHOR_KEY / REL_POINTER_KEY values are strings.

Registered attributes come from an exported engine config (CFG_ATTR), e.g. the one a bootstrap registered
(the default config plus dev-data/engine-config.yaml).

usage: features_shape_check.py --config g2config.json FILE.jsonl [...]   (exit 1 on any violation)
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter

ROOT_KEYS = {"DATA_SOURCE", "RECORD_ID", "FEATURES"}
STRING_KEYS = ("REL_ANCHOR_KEY", "REL_POINTER_KEY")


def attribute_features(config_path: str) -> dict[str, str]:
    with open(config_path, encoding="utf-8") as fh:
        cfg = json.load(fh)["G2_CONFIG"]
    return {a["ATTR_CODE"]: a["FTYPE_CODE"] for a in cfg["CFG_ATTR"]}


def violations(record: dict, attrs: dict[str, str]) -> list[str]:
    out = []
    feats = record.get("FEATURES")
    if not isinstance(feats, list) or not feats:
        return ["no FEATURES list"]
    for key, value in record.items():
        if key in ROOT_KEYS:
            continue
        if isinstance(value, (list, dict)):
            out.append(f"root list/object {key}")
        if key in attrs:
            out.append(f"feature attribute at root {key}")
    for obj in feats:
        if not isinstance(obj, dict) or not obj:
            out.append("empty or non-object feature")
            continue
        unknown = [k for k in obj if k not in attrs]
        families = {attrs[k] for k in obj if k in attrs}
        if unknown:
            out.append(f"unregistered attribute(s) {sorted(unknown)}")
        if len(families) > 1:
            out.append(f"mixed features {sorted(families)}")
        if any(v is None or v == "" or isinstance(v, (list, dict)) for v in obj.values()):
            out.append(f"empty/nested value in {sorted(obj)}")
        out += [f"{k} not a string" for k in STRING_KEYS if k in obj and not isinstance(obj[k], str)]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", required=True, help="exported engine config JSON (G2_CONFIG.CFG_ATTR)")
    ap.add_argument("files", nargs="+")
    args = ap.parse_args()
    attrs = attribute_features(args.config)
    bad = 0
    for path in args.files:
        records, problems = 0, Counter()
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                records += 1
                found = violations(json.loads(line), attrs)
                problems.update(set(found))
                bad += bool(found)
        status = "PASS" if not problems else "FAIL"
        print(f"{status} {path}: {records} records, {sum(problems.values())} problem kinds-per-record")
        for p, n in problems.most_common(10):
            print(f"  {n:>7}  {p}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
