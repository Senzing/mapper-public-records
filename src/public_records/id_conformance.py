"""Check mapped Senzing JSONL against the identifier crosswalk VOCABULARY.

The crosswalk names, per identifier scheme, the canonical feature + TYPE every source must emit. How a
source's own labels map onto it is the mapper's business; this checks only the OUTPUT, so it works for any
mapper. Problems marked (info) or (warn) are reported but do not fail the check.
"""

import collections
import json
import re
from pathlib import Path

from public_records.common import read_jsonl
from public_records.fetch import sha256_file

TYPED_FAMILIES = ("NATIONAL_ID", "TAX_ID", "OTHER_ID", "TRUSTED_ID")
COUNTRY_EXPECTED = ("NATIONAL_ID", "TAX_ID", "PASSPORT")
SPECIFIC_FEATURES = ("SSN", "PASSPORT", "DRLIC")


class CrosswalkMismatch(Exception):
    """The crosswalk file is not the pinned version."""


def norm(label):
    return re.sub(r"[^A-Z0-9]+", "_", str(label).upper()).strip("_")


def load_crosswalk(path, version=None, sha256=None):
    """The crosswalk JSON at `path`, refused unless it is the pinned `version` / `sha256` (when given)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if version is not None and str(data.get("version")) != str(version):
        raise CrosswalkMismatch(f"{path}: crosswalk version {data.get('version')}, pinned {version}")
    if sha256 is not None and sha256_file(path) != sha256:
        raise CrosswalkMismatch(f"{path}: sha256 differs from the pinned {sha256}")
    return data


class Vocabulary:
    """The canonical TYPE tokens, specific-feature labels, custom features and non-identifiers."""

    def __init__(self, crosswalk):
        self.version = crosswalk.get("version")
        self.types = collections.defaultdict(set)  # family -> canonical TYPE tokens
        self.type_patterns = collections.defaultdict(list)
        self.feature_for = {}  # normalized example label -> specific feature it belongs in
        self.custom_features = {}  # attribute name -> config note
        for key, entry in crosswalk["canonical"].items():
            self.add_entry(key, entry)
        self.non_ids = []
        for item in crosswalk.get("non_identifiers", {}).get("values", []):
            for part in re.split(r"[/,]", re.sub(r"\(.*?\)", "", item["label"])):
                if part.strip():
                    self.non_ids.append(norm(part))

    def add_entry(self, key, entry):
        feature, attrs = entry["feature"], entry.get("attributes", {})
        for fam in TYPED_FAMILIES:
            token = attrs.get(f"{fam}_TYPE")
            if not token or token == "<TYPE>":
                continue
            if "<" in token:
                self.type_patterns[fam].append(re.compile("^" + re.sub(r"<[^>]+>", "[A-Z0-9]+", token) + "$"))
                self.types[fam].add(token.split("_<")[0])
            else:
                self.types[fam].add(token)
        if feature not in TYPED_FAMILIES and feature not in SPECIFIC_FEATURES:
            for label in [key, *entry.get("synonyms", [])]:
                self.feature_for[norm(label)] = feature
        if "config" in entry:
            for attr in attrs:
                self.custom_features[attr] = entry["config"]

    def type_ok(self, family, token):
        return token in self.types[family] or any(p.match(token) for p in self.type_patterns[family])

    def is_non_id(self, token):
        t = norm(token)
        return any(t == n or t.endswith("_" + n) or n in t for n in self.non_ids)


def objects(record):
    yield record
    for value in record.values():
        if isinstance(value, list):
            yield from (item for item in value if isinstance(item, dict))


def check_family(vocab, obj, fam, issues):
    token = str(obj.get(f"{fam}_TYPE") or "")
    if fam == "OTHER_ID" and not token:
        issues["OTHER_ID with no TYPE"][""] += 1
        return
    if token and vocab.is_non_id(token):
        issues["non-identifier mapped as an id"][f"{fam}_TYPE={token}"] += 1
        return
    specific = vocab.feature_for.get(norm(token)) if token else None
    if specific:
        issues["belongs in a specific feature"][f"{fam}_TYPE={token} -> {specific}"] += 1
        return
    if token and not vocab.type_ok(fam, token):
        issues["non-canonical TYPE"][f"{fam}_TYPE={token}"] += 1
    if fam in COUNTRY_EXPECTED and not obj.get(f"{fam}_COUNTRY"):
        issues["no issuing country (warn)"][f"{fam}_TYPE={token or '<blank>'}"] += 1


def check_object(vocab, obj, issues):
    for fam in TYPED_FAMILIES:
        if obj.get(f"{fam}_NUMBER"):
            check_family(vocab, obj, fam, issues)
    if obj.get("PASSPORT_NUMBER") and not obj.get("PASSPORT_COUNTRY"):
        issues["no issuing country (warn)"]["PASSPORT"] += 1
    for attr in vocab.custom_features:
        if obj.get(attr):
            issues["needs engine config (info)"][attr] += 1


def check_file(vocab, path, report=print, max_examples=8):
    """Report one file; return its number of identifier violations."""
    issues = collections.defaultdict(collections.Counter)
    records = 0
    for record in read_jsonl(path):
        records += 1
        for obj in objects(record):
            check_object(vocab, obj, issues)
    violations = sum(sum(c.values()) for k, c in issues.items() if not k.endswith(("(info)", "(warn)")))
    status = "PASS" if violations == 0 else "FAIL"
    report(f"{status} {path}: {records} records, {violations} identifier violations (crosswalk v{vocab.version})")
    for kind in sorted(issues):
        counter = issues[kind]
        report(f"  - {kind}: {sum(counter.values())}")
        for label, count in counter.most_common(max_examples):
            report(f"    {count:>7}  {label}")
    return violations


def check_files(vocab, paths, report=print):
    """True when no file has an identifier violation."""
    return sum(check_file(vocab, p, report) for p in paths) == 0
