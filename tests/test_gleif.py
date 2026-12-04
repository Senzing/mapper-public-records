"""GLEIF mapper tests over REAL GLEIF Golden Copy rows (publish 2026-11-02, CC0).

fixtures/gleif/{lei2,rr,repex}.csv are rows copied verbatim from the golden-copy CSVs (only all-empty columns
dropped); registration-authorities.json holds the api.gleif.org entries for gleif.yaml's codes. The tests zip
the CSVs the way GLEIF ships them and run the real build over the zips.
"""

import csv
import json

import pytest
from conftest import FIXTURES, by_id, features, source, spec, zip_file

from public_records import cli, fetch
from public_records.sources.gleif import mapper as gleif

DATA = FIXTURES / "gleif"
SPEC = spec("GLEIF")
OUTPUT = source("GLEIF")["output"]

SHARP = "2138003BEQLV9S2ALO67"  # Moscow, EGRUL (RA000499) OGRN
HSBC_JINTRUST = "21380029WFT97C1ZX319"  # London HQ, SAMR (RA000092) USCC
NV_LLC = "2138002DF1U5M1MQMF15"  # Las Vegas, Nevada SOS (RA000627)
CIK_FUND = "5493000GR5SLWM4MFT23"  # Las Vegas, EDGAR (RA000665) 10-digit CIK
SERIES_FUND = "2549002CKDQQEART4443"  # Las Vegas HQ, EDGAR series id S000090077 (not a CIK)
BLUEBAY = "0XNERYKNM1SJ16DXK809"  # London fund manager
BLUEBAY_FUND = "213800CRNQCSS4LK9682"  # London HQ fund managed by BLUEBAY
ANNULLED = "21380045ZWV47T9O3741"  # London, registration ANNULLED


def lei2_rows():
    with open(DATA / "lei2.csv", newline="", encoding="utf-8") as handle:
        return {row["LEI"]: row for row in csv.DictReader(handle)}


def golden_copy(tmp_path):
    files = {kind: zip_file(DATA / f"{kind}.csv", tmp_path / f"{kind}.csv.zip") for kind in ("lei2", "rr", "repex")}
    return {**files, "registration_authorities": DATA / "registration-authorities.json"}


@pytest.fixture(scope="module")
def out(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("gleif")
    written = gleif.build(SPEC, golden_copy(tmp), tmp / "out", OUTPUT)
    return {path.name: by_id(path) for path, _ in written} | {
        city: by_id(tmp / "out" / OUTPUT.format(name=city)) for city in SPEC["cities"]}


def test_senzing_config_registers_what_the_output_uses():
    text = "".join((cli.spec_path(source("GLEIF")).parent / name).read_text(encoding="utf-8")
                   for name in SPEC["senzing_config"])
    for name in ("REF_LEI_ID", "NATIONAL_ID_SUBTYPE"):
        assert name in text


def test_city_selection(out):
    assert set(out["moscow"]) == {SHARP}
    assert set(out["lasvegas"]) == {NV_LLC, CIK_FUND, SERIES_FUND}
    assert set(out["london"]) == {HSBC_JINTRUST, BLUEBAY, BLUEBAY_FUND}


def test_annulled_registration_skipped(out):
    assert not any(ANNULLED in out[city] for city in SPEC["cities"])


def test_record_shape(out):
    for city in SPEC["cities"]:
        for rec in out[city].values():
            assert rec["DATA_SOURCE"] == "GLEIF"
            assert rec["FEATURES"][0] == {"RECORD_TYPE": "ORGANIZATION"}
            assert features(rec, "LEI_NUMBER") == [{"LEI_NUMBER": rec["RECORD_ID"]}]
            assert features(rec, "REF_LEI_ID") == [{"REF_LEI_ID": rec["RECORD_ID"]}]
            for feat in rec["FEATURES"]:
                assert feat and all(isinstance(v, str) and v for v in feat.values())
            assert all(isinstance(v, str) for k, v in rec.items() if k != "FEATURES")


def test_ogrn_subtype(out):
    rec = out["moscow"][SHARP]
    assert features(rec, "NATIONAL_ID_NUMBER") == [{
        "NATIONAL_ID_NUMBER": "1077746147544", "NATIONAL_ID_TYPE": "REGISTRATION_NUMBER",
        "NATIONAL_ID_SUBTYPE": "OGRN", "NATIONAL_ID_COUNTRY": "RU"}]
    names = features(rec, "NAME_ORG")
    assert names[0]["NAME_TYPE"] == "PRIMARY"
    assert {"NAME_TYPE": "AKA", "NAME_ORG": "SHARP ELECTRONICS RUSSIA LLC"} in names


def test_uscc_subtype(out):
    assert features(out["london"][HSBC_JINTRUST], "NATIONAL_ID_NUMBER") == [{
        "NATIONAL_ID_NUMBER": "91310000717860374G", "NATIONAL_ID_TYPE": "REGISTRATION_NUMBER",
        "NATIONAL_ID_SUBTYPE": "USCC", "NATIONAL_ID_COUNTRY": "CN"}]


def test_us_state_register(out):
    rec = out["lasvegas"][NV_LLC]
    assert features(rec, "NATIONAL_ID_NUMBER") == [{
        "NATIONAL_ID_NUMBER": "NV20243199800", "NATIONAL_ID_TYPE": "REGISTRATION_NUMBER", "NATIONAL_ID_COUNTRY": "US"}]
    assert rec["DIRECT_PARENT_EXCEPTION"] == "NATURAL_PERSONS"
    assert rec["ULTIMATE_PARENT_EXCEPTION"] == "NATURAL_PERSONS"
    for addr in features(rec, "ADDR_TYPE"):
        assert addr["ADDR_STATE"] == "NV"  # "US-NV" without the country prefix


def test_edgar_cik_and_series(out):
    assert features(out["lasvegas"][CIK_FUND], "OTHER_ID_NUMBER") == [{
        "OTHER_ID_TYPE": "CIK", "OTHER_ID_COUNTRY": "US", "OTHER_ID_NUMBER": "0001160363"}]
    series = out["lasvegas"][SERIES_FUND]
    assert features(series, "OTHER_ID_NUMBER") + features(series, "NATIONAL_ID_NUMBER") == []
    assert series["REGISTRATION_AUTHORITY_ENTITY_ID"] == "S000090077"


def test_relationships(out):
    fund = out["london"][BLUEBAY_FUND]
    assert features(fund, "REL_POINTER_KEY") == [{
        "REL_POINTER_DOMAIN": "GLEIF", "REL_POINTER_KEY": BLUEBAY, "REL_POINTER_ROLE": "FUND_MANAGED_BY"}]
    assert fund["FUND_MANAGER_LEI"] == BLUEBAY
    assert fund["SUBFUND_OF_LEI"] == "213800DOQJAHSWZFIC21"  # parent not in the output: payload only
    assert features(out["london"][BLUEBAY], "REL_ANCHOR_KEY") == [{"REL_ANCHOR_DOMAIN": "GLEIF",
                                                                   "REL_ANCHOR_KEY": BLUEBAY}]
    sharp = out["moscow"][SHARP]
    assert features(sharp, "REL_POINTER_KEY") + features(sharp, "REL_ANCHOR_KEY") == []
    assert sharp["DIRECT_PARENT_LEI"] == "353800YEPK9PD7QO3449"


def test_las_vegas_needs_nevada():
    mapper = gleif.GleifMapper(SPEC)
    row = dict(lei2_rows()[NV_LLC])
    assert mapper.select(mapper.addresses(row)) == ["lasvegas"]
    for prefix in ("Entity.LegalAddress", "Entity.HeadquartersAddress"):
        row[f"{prefix}.Region"] = "US-NM"  # Las Vegas, New Mexico
    assert not mapper.select(mapper.addresses(row))


def test_identical_legal_and_headquarters_once_as_business():
    addresses = gleif.GleifMapper(SPEC).addresses(lei2_rows()[SHARP])
    assert [t for t, _, _ in addresses] == ["BUSINESS"]


def test_registration_authorities_exist_in_gleif_list(tmp_path):
    gleif.check_authorities(SPEC, DATA / "registration-authorities.json")
    bogus = {**SPEC, "registration_authorities": {**SPEC["registration_authorities"], "RA000000": {}}}
    with pytest.raises(gleif.UnknownAuthority):
        gleif.check_authorities(bogus, DATA / "registration-authorities.json")
    with pytest.raises(gleif.UnknownAuthority):  # the build checks before mapping anything
        gleif.build(bogus, golden_copy(tmp_path), tmp_path / "out", OUTPUT)


def test_all_rows_writes_every_mapped_record(tmp_path):
    written = gleif.build(SPEC, golden_copy(tmp_path), tmp_path / "out", OUTPUT, select_all=True)
    assert len(written) == 1
    path, count = written[0]
    assert path.name == OUTPUT.format(name=SPEC["all_rows_name"])
    assert set(by_id(path)) == set(lei2_rows()) - {ANNULLED}
    assert count == len(lei2_rows()) - 1


def test_null_registration_id_and_placeholder_authority():
    mapper = gleif.GleifMapper(SPEC)
    row = dict(lei2_rows()[NV_LLC])
    row["Entity.RegistrationAuthority.RegistrationAuthorityEntityID"] = "N/A"
    assert mapper.registration_id(row) is None
    row["Entity.RegistrationAuthority.RegistrationAuthorityEntityID"] = "12345"
    row["Entity.RegistrationAuthority.RegistrationAuthorityID"] = SPEC["placeholder_authorities"][0]
    row["Entity.LegalJurisdiction"] = ""
    assert mapper.registration_id(row) == {"NATIONAL_ID_NUMBER": "12345"}  # generic: blank TYPE, no country


def test_long_address_overflows_into_line_six():
    mapper = gleif.GleifMapper(SPEC)
    row = dict(lei2_rows()[NV_LLC])
    lines = SPEC["columns"]["address_lines"]
    for n, part in enumerate(lines, 1):
        row[f"Entity.LegalAddress.{part}"] = f"PART {n}"
    legal = next(a for t, a, _ in mapper.addresses(row) if t == "LEGAL")
    assert legal["ADDR_LINE6"] == " ".join(f"PART {n}" for n in range(6, len(lines) + 1))
    assert "ADDR_LINE7" not in legal


def test_unmapped_and_empty_addresses_are_skipped():
    mapper = gleif.GleifMapper(SPEC)
    row = {"Entity.OtherAddresses.OtherAddress.1.type": "UNLISTED_TYPE",
           "Entity.OtherAddresses.OtherAddress.1.City": "LAS VEGAS",
           "Entity.LegalAddress.City": ""}
    assert not mapper.addresses(row)


def test_relationship_and_exception_filters():
    mapper = gleif.GleifMapper(SPEC)
    col = SPEC["columns"]
    child, parent = NV_LLC, CIK_FUND
    base = {col["rr_child"]: child, col["rr_parent"]: parent, col["rr_type"]: "IS_DIRECTLY_CONSOLIDATED_BY",
            col["rr_status"]: "ACTIVE", col["rr_registration_status"]: "PUBLISHED"}
    rows = [base, dict(base),  # a repeat is kept once
            {**base, col["rr_status"]: "INACTIVE"},
            {**base, col["rr_registration_status"]: "RETIRED"},
            {**base, col["rr_type"]: "UNLISTED"},
            {**base, col["rr_parent"]: child}]  # a self-reference
    assert dict(mapper.relationships(rows, {child})) == {child: [("DIRECT_PARENT", parent)]}
    category = "DIRECT_ACCOUNTING_CONSOLIDATION_PARENT"
    repex = [{col["repex_lei"]: child, col["repex_category"]: category, "Exception.Reason.1": "NATURAL_PERSONS"},
             {col["repex_lei"]: child, col["repex_category"]: category, "Exception.Reason.1": "NON_CONSOLIDATING",
              "Exception.Reason.2": "NATURAL_PERSONS"},
             {col["repex_lei"]: child, col["repex_category"]: category},  # no reason
             {col["repex_lei"]: child, col["repex_category"]: "UNLISTED", "Exception.Reason.1": "X"}]
    assert dict(mapper.exceptions(repex, {child})) == {
        child: {"DIRECT_PARENT_EXCEPTION": "NATURAL_PERSONS; NON_CONSOLIDATING"}}


def test_latest_files_reads_the_publish_api(tmp_path):
    publish = {"data": {"publish_date": "2026-12-01 08:00:00"}}
    for kind in ("lei2", "rr", "repex"):
        publish["data"][kind] = {"full_file": {"csv": {"url": f"https://example.invalid/x/{kind}.csv.zip",
                                                       "size": 10, "record_count": 2}}}
    api = tmp_path / "latest.json"
    api.write_text(json.dumps(publish), encoding="utf-8")
    src = {**source("GLEIF"), "latest_api": api.as_uri()}
    files = gleif.latest_files(src, fetch.get_json)
    assert files["lei2"] == {"file": "lei2.csv.zip", "url": "https://example.invalid/x/lei2.csv.zip", "bytes": 10,
                             "records": 2, "sha256": None}
    ra = source("GLEIF")["files"]["registration_authorities"]
    assert files["registration_authorities"] == {**ra, "sha256": None}


def test_record_edge_cases():
    mapper = gleif.GleifMapper(SPEC)
    row = dict(lei2_rows()[SHARP])
    row["Entity.LegalName"] = ""  # no legal name: other names only
    row["Entity.RegistrationAuthority.RegistrationAuthorityEntityID"] = "123"  # matches no OGRN/OGRNIP pattern
    rec, cities = mapper.record(row)
    assert cities == ["moscow"]
    assert features(rec, "NAME_ORG")[0]["NAME_TYPE"] == "AKA"
    assert features(rec, "NATIONAL_ID_NUMBER") == [{"NATIONAL_ID_NUMBER": "123", "NATIONAL_ID_TYPE":
                                                    "REGISTRATION_NUMBER", "NATIONAL_ID_COUNTRY": "RU"}]
    row["Entity.RegistrationAuthority.RegistrationAuthorityEntityID"] = ""
    row["Entity.LegalJurisdiction"] = ""
    rec = mapper.record(row)[0]
    assert features(rec, "NATIONAL_ID_NUMBER") + features(rec, "REGISTRATION_COUNTRY") == []
    for prefix in ("Entity.LegalAddress", "Entity.HeadquartersAddress"):
        row[f"{prefix}.City"] = "SAMPLETOWN"
    for key in [k for k in row if k.startswith(("Entity.OtherAddresses", "Entity.Transliterated"))]:
        row[key] = ""
    assert mapper.record(row) == (None, [])  # in no city


def test_a_repeated_legal_address_form_is_kept_once():
    mapper = gleif.GleifMapper(SPEC)
    row = {k: v for k, v in lei2_rows()[NV_LLC].items() if not k.startswith("Entity.HeadquartersAddress")}
    alt = "Entity.TransliteratedOtherAddresses.TransliteratedOtherAddress.1"
    for key in [k for k in row if k.startswith("Entity.LegalAddress.")]:
        row[alt + key.removeprefix("Entity.LegalAddress")] = row[key]
    row[f"{alt}.type"] = "AUTO_ASCII_TRANSLITERATED_LEGAL_ADDRESS"
    assert [t for t, _, _ in mapper.addresses(row)] == ["LEGAL"]


def test_link_role_without_payload_key():
    mapper = gleif.GleifMapper({**SPEC, "relationship_payload": {}})
    records = {"A": {"FEATURES": []}, "B": {"FEATURES": []}}
    mapper.link(records, {"A": [("DIRECT_PARENT", "B")]}, {})
    assert records["A"] == {"FEATURES": [{"REL_POINTER_DOMAIN": "GLEIF", "REL_POINTER_KEY": "B",
                                          "REL_POINTER_ROLE": "DIRECT_PARENT"}]}
