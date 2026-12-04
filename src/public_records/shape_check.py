"""Check that every record in Senzing JSONL files has the Entity Specification's FEATURES-array shape.

A record passes when: its DATA_SOURCE is registered; it has a non-empty FEATURES list; FEATURES is the only
list/object at the root; no registered feature attribute is at the root; every FEATURES object is non-empty,
uses registered attributes of ONE feature only and has no empty values; REL_ANCHOR_KEY / REL_POINTER_KEY
values are strings.

Registered attributes come from an exported engine config (G2_CONFIG.CFG_ATTR) that already has this
repository's .gtc files applied (see the README).
"""

import json
from collections import Counter

from public_records.common import read_jsonl

ROOT_KEYS = {"DATA_SOURCE", "RECORD_ID", "FEATURES"}
STRING_KEYS = ("REL_ANCHOR_KEY", "REL_POINTER_KEY")


class Registered:
    """The attributes ({code: feature}) and data sources an exported engine config registers."""

    def __init__(self, config_path):
        with open(config_path, encoding="utf-8") as handle:
            cfg = json.load(handle)["G2_CONFIG"]
        self.attrs = {a["ATTR_CODE"]: a["FTYPE_CODE"] for a in cfg["CFG_ATTR"]}
        self.data_sources = {d["DSRC_CODE"] for d in cfg["CFG_DSRC"]}


def root_violations(record, attrs):
    out = []
    for key, value in record.items():
        if key in ROOT_KEYS:
            continue
        if isinstance(value, (list, dict)):
            out.append(f"root list/object {key}")
        if key in attrs:
            out.append(f"feature attribute at root {key}")
    return out


def feature_violations(obj, attrs):
    if not isinstance(obj, dict) or not obj:
        return ["empty or non-object feature"]
    out = []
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


def violations(record, registered):
    """Every shape problem of one record (empty = conformant)."""
    out = []
    if record.get("DATA_SOURCE") not in registered.data_sources:
        out.append(f"unregistered DATA_SOURCE {record.get('DATA_SOURCE')}")
    feats = record.get("FEATURES")
    if not isinstance(feats, list) or not feats:
        return out + ["no FEATURES list"]
    out += root_violations(record, registered.attrs)
    for obj in feats:
        out += feature_violations(obj, registered.attrs)
    return out


def check_file(path, registered, report=print):
    """Report one file; return the number of records with a violation."""
    records, bad, problems = 0, 0, Counter()
    for record in read_jsonl(path):
        records += 1
        found = violations(record, registered)
        problems.update(set(found))
        bad += bool(found)
    report(f"{'PASS' if not bad else 'FAIL'} {path}: {records} records, {bad} with shape problems")
    for problem, count in problems.most_common(10):
        report(f"  {count:>7}  {problem}")
    return bad


def check_files(config_path, paths, report=print):
    """True when every record of every file passes."""
    registered = Registered(config_path)
    return sum(check_file(p, registered, report) for p in paths) == 0
