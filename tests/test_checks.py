"""The two output gates: FEATURES shape (against a real exported engine config) and id conformance."""

import json

import pytest
from conftest import FIXTURES

from public_records import cli, id_conformance, shape_check
from public_records.fetch import sha256_file

CONFIG = FIXTURES / "engine_config.json"  # CFG_ATTR/CFG_DSRC of a Senzing SDK 4.4 config with config/*.gtc applied
GOOD = {"DATA_SOURCE": "GLEIF", "RECORD_ID": "1", "FEATURES": [
    {"RECORD_TYPE": "ORGANIZATION"}, {"NAME_TYPE": "PRIMARY", "NAME_ORG": "EXAMPLE"},
    {"NATIONAL_ID_TYPE": "REGISTRATION_NUMBER", "NATIONAL_ID_SUBTYPE": "OGRN", "NATIONAL_ID_NUMBER": "1",
     "NATIONAL_ID_COUNTRY": "RU"},
    {"REF_LEI_ID": "X"}, {"REL_POINTER_DOMAIN": "GLEIF", "REL_POINTER_KEY": "Y", "REL_POINTER_ROLE": "R"}],
    "PAYLOAD": "ok"}


def write(tmp_path, *records):
    path = tmp_path / "out.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records) + "\n", encoding="utf-8")
    return path


def test_shape_conformant_record():
    assert shape_check.violations(GOOD, shape_check.Registered(CONFIG)) == []


@pytest.mark.parametrize("record,problem", [
    ({**GOOD, "DATA_SOURCE": "NOPE"}, "unregistered DATA_SOURCE NOPE"),
    ({**GOOD, "FEATURES": []}, "no FEATURES list"),
    ({**GOOD, "NAME_ORG": "root"}, "feature attribute at root NAME_ORG"),
    ({**GOOD, "EXTRA": ["x"]}, "root list/object EXTRA"),
    ({**GOOD, "FEATURES": [{}]}, "empty or non-object feature"),
    ({**GOOD, "FEATURES": [{"NOT_AN_ATTR": "x"}]}, "unregistered attribute(s) ['NOT_AN_ATTR']"),
    ({**GOOD, "FEATURES": [{"NAME_ORG": "x", "ADDR_LINE1": "y"}]}, "mixed features ['ADDRESS', 'NAME']"),
    ({**GOOD, "FEATURES": [{"NAME_ORG": ""}]}, "empty/nested value in ['NAME_ORG']"),
    ({**GOOD, "FEATURES": [{"REL_POINTER_KEY": 5, "REL_POINTER_DOMAIN": "D"}]}, "REL_POINTER_KEY not a string"),
])
def test_shape_violations(record, problem):
    assert problem in shape_check.violations(record, shape_check.Registered(CONFIG))


def test_shape_check_files(tmp_path):
    lines = []
    assert shape_check.check_files(CONFIG, [write(tmp_path, GOOD)], lines.append)
    assert lines == [f"PASS {tmp_path / 'out.jsonl'}: 1 records, 0 with shape problems"]
    assert not shape_check.check_files(CONFIG, [write(tmp_path, GOOD, {**GOOD, "FEATURES": []})], lines.append)
    assert lines[-1] == "        1  no FEATURES list"


def vocab():
    settings, _, base = cli.load_sources()
    return id_conformance.Vocabulary(id_conformance.load_crosswalk(
        base / settings["crosswalk"], settings["crosswalk_version"], settings["crosswalk_sha256"]))


def issues_of(obj):
    issues = {}
    found = id_conformance.collections.defaultdict(id_conformance.collections.Counter)
    id_conformance.check_object(vocab(), obj, found)
    for kind, counter in found.items():
        issues[kind] = dict(counter)
    return issues


def test_vendored_crosswalk_is_the_pinned_version():
    settings, _, base = cli.load_sources()
    path = base / settings["crosswalk"]
    assert vocab().version == settings["crosswalk_version"] == "0.4.0"
    assert sha256_file(path) == settings["crosswalk_sha256"]


def test_crosswalk_pins_are_enforced():
    settings, _, base = cli.load_sources()
    path = base / settings["crosswalk"]
    with pytest.raises(id_conformance.CrosswalkMismatch, match="version"):
        id_conformance.load_crosswalk(path, version="9.9.9")
    with pytest.raises(id_conformance.CrosswalkMismatch, match="sha256"):
        id_conformance.load_crosswalk(path, sha256="0" * 64)


@pytest.mark.parametrize("obj,issues", [
    ({"TAX_ID_TYPE": "EIN", "TAX_ID_NUMBER": "1", "TAX_ID_COUNTRY": "US"}, {}),
    ({"OTHER_ID_TYPE": "LICENSE_NV", "OTHER_ID_NUMBER": "1", "OTHER_ID_COUNTRY": "US"}, {}),  # <STATE> pattern
    ({"NATIONAL_ID_NUMBER": "1", "NATIONAL_ID_COUNTRY": "US"}, {}),  # generic: blank TYPE is conformant
    ({"OTHER_ID_NUMBER": "1"}, {"OTHER_ID with no TYPE": {"": 1}}),
    ({"OTHER_ID_TYPE": "MADE_UP", "OTHER_ID_NUMBER": "1"}, {"non-canonical TYPE": {"OTHER_ID_TYPE=MADE_UP": 1}}),
    ({"OTHER_ID_TYPE": "LEI", "OTHER_ID_NUMBER": "1"},
     {"belongs in a specific feature": {"OTHER_ID_TYPE=LEI -> LEI_NUMBER": 1}}),
    ({"OTHER_ID_TYPE": "Government Gazette Number", "OTHER_ID_NUMBER": "1"},
     {"non-identifier mapped as an id": {"OTHER_ID_TYPE=Government Gazette Number": 1}}),
    ({"TAX_ID_TYPE": "EIN", "TAX_ID_NUMBER": "1"}, {"no issuing country (warn)": {"TAX_ID_TYPE=EIN": 1}}),
    ({"PASSPORT_NUMBER": "1"}, {"no issuing country (warn)": {"PASSPORT": 1}}),
    ({"REF_LEI_ID": "X"}, {"needs engine config (info)": {"REF_LEI_ID": 1}}),
])
def test_id_conformance_rules(obj, issues):
    assert issues_of(obj) == issues


def test_id_conformance_files(tmp_path):
    lines = []
    good = write(tmp_path, GOOD)
    assert id_conformance.check_files(vocab(), [good], lines.append)
    assert lines[0] == f"PASS {good}: 1 records, 0 identifier violations (crosswalk v0.4.0)"
    bad = write(tmp_path, {**GOOD, "FEATURES": [{"OTHER_ID_TYPE": "MADE_UP", "OTHER_ID_NUMBER": "1"}]})
    assert not id_conformance.check_files(vocab(), [bad], lines.append)
    assert "FAIL" in lines[-3]


def test_non_identifier_labels_are_split():
    vocab_ = id_conformance.Vocabulary({"canonical": {}, "non_identifiers": {"values": [
        {"label": "Vessel Flag / Former Flag (shared), "}]}})
    assert vocab_.non_ids == ["VESSEL_FLAG", "FORMER_FLAG"]
    assert vocab_.is_non_id("OTHER VESSEL FLAG")
