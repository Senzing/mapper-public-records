"""The shared mapping engine: selection, RECORD_ID, RECORD_TYPE, features, payload and duplicates."""

import hashlib
import json

import pytest
from conftest import read_jsonl, zip_file

from public_records import common

SPEC = {
    "data_source": "TEST",
    "record_type": "ORGANIZATION",
    "record_id": "id",
    "features": [{"constants": {"NAME_TYPE": "PRIMARY"}, "columns": {"NAME_ORG": "name"}}],
}


def test_clean_collapses_whitespace():
    assert common.clean(None) == ""
    assert common.clean("  a \t b\n") == "a b"
    assert common.clean(7) == "7"


def test_is_zero():
    assert common.is_zero("0") and common.is_zero("0.00")
    assert not common.is_zero("1.5") and not common.is_zero("abc")


@pytest.mark.parametrize("text,found", [("las vegas, nv", True), ("north las vegas, nv", True),
                                        ("las vegasx, nv", False), ("atlas vegas, nv", False)])
def test_token_regex_whole_tokens(text, found):
    assert bool(common.token_regex("las vegas").search(text)) is found


def test_selector_address_rule():
    keep = common.selector({"address": ["street", "city", "state"], "city": "las vegas", "state": "nv"})
    assert keep({"street": "1 Main", "city": "Las Vegas", "state": "NV"})
    assert keep({"street": "1 Main, Las Vegas", "city": "", "state": "US-NV"})  # hyphen boundary for the state
    assert not keep({"street": "1 Main", "city": "Las Vegas", "state": "NM"})
    assert not keep({"street": "1 Main", "city": "Reno", "state": "NV"})


def test_selector_equals_and_none():
    keep = common.selector({"column": "County", "equals": ["clark"]})
    assert keep({"County": " CLARK "}) and not keep({"County": "WASHOE"}) and not keep({})
    assert common.selector(None)({}) and common.selector({})({"x": 1})
    with pytest.raises(ValueError):
        common.selector({"unknown": 1})


def test_record_id_column_and_hash():
    mapper = common.Mapper(SPEC)
    assert mapper.record_id({"id": " 42 "}) == "42"
    hashed = common.Mapper({**SPEC, "record_id": {"hash": ["a", "b"]}})
    expected = hashlib.sha1("x|y".encode("utf-8")).hexdigest()[:16]
    assert hashed.record_id({"a": "x", "b": " y "}) == expected  # cleaned values, "|"-joined, sha1, 16 hex
    assert hashed.record_id({"a": "x", "b": "y", "other": "ignored"}) == expected  # only the hash columns
    assert hashed.record_id({"a": "", "b": None}) == ""  # nothing to hash: no id


def test_record_id_hash_is_pinned():
    """The digest is part of the output contract: a code change must not silently re-key every record."""
    hashed = common.Mapper({**SPEC, "record_id": {"hash": ["a", "b"]}})
    assert hashed.record_id({"a": "x", "b": "y"}) == "89edcd3be181361c"
    assert hashed.record_id({"a": "EXAMPLE", "b": "1  TEST ST"}) == "285f79e58e27fa77"


def test_record_type_forms():
    assert common.Mapper(SPEC).record_type({}) == "ORGANIZATION"
    present = common.Mapper({**SPEC, "record_type": {"present": "biz", "then": "ORGANIZATION", "else": "PERSON"}})
    assert present.record_type({"biz": "X"}) == "ORGANIZATION" and present.record_type({"biz": ""}) == "PERSON"
    by_value = common.Mapper({**SPEC, "record_type": {"column": "kind", "values": {"Individual": "PERSON",
                                                                                  "Unknown": None},
                                                      "default": "ORGANIZATION"}})
    assert by_value.record_type({"kind": "Individual"}) == "PERSON"
    assert by_value.record_type({"kind": "Firm"}) == "ORGANIZATION"
    assert by_value.record_type({"kind": "Unknown"}) is None
    assert by_value.features({"kind": "Unknown", "name": "X"}) == [{"NAME_TYPE": "PRIMARY", "NAME_ORG": "X"}]


def test_feature_conditions():
    spec = {**SPEC, "features": [
        {"constants": {"NAME_TYPE": "PRIMARY"}, "columns": {"NAME_ORG": "legal"}},
        {"constants": {"NAME_TYPE": "DBA"}, "columns": {"NAME_ORG": "trade"}, "unless_same_as": "legal"},
        {"columns": {"NAME_FULL": "full"}, "when": {"column": "kind", "in": ["Sole"]}},
        {"columns": {"EMAIL_ADDRESS": "email"}, "when": {"column": "kind", "not_in": ["Sole"]}},
    ]}
    mapper = common.Mapper(spec)
    row = {"legal": "ACME LLC", "trade": "acme llc", "full": "A NAME", "kind": "Sole", "email": "a@example.com"}
    assert mapper.features(row) == [{"RECORD_TYPE": "ORGANIZATION"}, {"NAME_TYPE": "PRIMARY", "NAME_ORG": "ACME LLC"},
                                    {"NAME_FULL": "A NAME"}]
    row.update(trade="ACME STORE", kind="Corp")
    assert mapper.features(row)[2:] == [{"NAME_TYPE": "DBA", "NAME_ORG": "ACME STORE"},
                                        {"EMAIL_ADDRESS": "a@example.com"}]


def test_features_skip_empty_and_null_values():
    mapper = common.Mapper({**SPEC, "null_values": ["N/A"], "features": [
        {"constants": {"ADDR_TYPE": "BUSINESS"}, "columns": {"ADDR_LINE1": "street", "ADDR_CITY": "city"}}]})
    assert mapper.features({"street": "N/A", "city": " "}) == [{"RECORD_TYPE": "ORGANIZATION"}]
    assert mapper.features({"street": "1 Main", "city": "n/a"})[1] == {"ADDR_TYPE": "BUSINESS", "ADDR_LINE1": "1 Main"}


def test_payload_forms():
    row = {"id": "1", "name": "X", "amount": "0.0", "date": "2020-01-01 00:00:00", "note": "kept", "": "blank header"}
    rest = common.Mapper({**SPEC, "payload": "rest", "drop_zero_payload": True, "payload_strip": " 00:00:00$"})
    assert rest.payload(row) == {"date": "2020-01-01", "note": "kept"}
    keep_zero = common.Mapper({**SPEC, "payload": ["amount", "note"]})
    assert keep_zero.payload(row) == {"amount": "0.0", "note": "kept"}
    renamed = common.Mapper({**SPEC, "payload": {"NOTE": "note", "MISSING": "nope"}})
    assert renamed.payload(row) == {"NOTE": "kept"}
    assert not common.Mapper(SPEC).payload(row)


def test_duplicates_fail_or_skip():
    row = {"id": "1", "name": "X"}
    strict = common.Mapper(SPEC)
    assert strict.record(row) == {"DATA_SOURCE": "TEST", "RECORD_ID": "1", "FEATURES": [
        {"RECORD_TYPE": "ORGANIZATION"}, {"NAME_TYPE": "PRIMARY", "NAME_ORG": "X"}]}
    with pytest.raises(ValueError, match="duplicate RECORD_ID 1"):
        strict.record(row)
    lenient = common.Mapper({**SPEC, "duplicates": "skip"})
    assert lenient.record(row) and lenient.record(row) is None and lenient.dups == 1
    assert lenient.record({"id": "", "name": "no id"}) is None


def test_map_rows_counts_and_output(tmp_path):
    rows = [{"id": "1", "name": "A", "city": "LAS VEGAS", "state": "NV"},
            {"id": "1", "name": "A", "city": "LAS VEGAS", "state": "NV"},
            {"id": "", "name": "B", "city": "LAS VEGAS", "state": "NV"},
            {"id": "3", "name": "C", "city": "RENO", "state": "NV"}]
    spec = {**SPEC, "duplicates": "skip", "select": {"address": ["city", "state"], "city": "las vegas", "state": "nv"}}
    out = tmp_path / "nested" / "out.jsonl"
    counts = common.map_rows(rows, spec, out)
    assert (counts.read, counts.selected, counts.written, counts.no_id, counts.duplicates) == (4, 3, 1, 1, 1)
    assert str(counts) == "read 4, selected 3, wrote 1, no RECORD_ID 1, duplicate RECORD_ID skipped 1"
    assert [r["RECORD_ID"] for r in read_jsonl(out)] == ["1"]
    every = common.map_rows(rows[3:], spec, out, select_all=True)
    assert every.written == 1 and json.loads(out.read_text(encoding="utf-8"))["RECORD_ID"] == "3"


def test_read_csv_plain_and_zipped(tmp_path):
    text = tmp_path / "rows.txt"
    text.write_text("a\tb\n1\tCAFÉ\n", encoding="cp1252")
    spec = {"encoding": "cp1252", "delimiter": "\t"}
    assert list(common.read_csv(text, spec)) == [{"a": "1", "b": "CAFÉ"}]
    archive = zip_file(text, tmp_path / "rows.zip")
    assert list(common.read_csv(archive, spec)) == [{"a": "1", "b": "CAFÉ"}]


def test_load_yaml(tmp_path):
    path = tmp_path / "x.yaml"
    path.write_text("a: [1, 2]\n", encoding="utf-8")
    assert common.load_yaml(path) == {"a": [1, 2]}
