# Copyright 2026 Senzing, Inc.
# Licensed under the Senzing Source-Available License, Version 1.0 (the "License").
# You may use this file only within the Field of Use defined in the License — i.e.,
# in direct support of a Licensed Senzing Instance. This file is provided "AS IS",
# without warranties or conditions of any kind.
"""Unit tests for build_gleif.py over REAL GLEIF Golden Copy rows (publish 2026-11-02, CC0).

testdata/{lei2,rr,repex}.csv are rows copied verbatim from the golden-copy CSVs (only all-empty columns
dropped). The tests zip them the way GLEIF ships them and run the real build over the zips.

run: uv run --with pyyaml --with pytest pytest scripts/mappers/gleif/test_build_gleif.py
"""

import csv
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_gleif  # noqa: E402

SPEC = yaml.safe_load((HERE / "gleif.yaml").read_text(encoding="utf-8"))
DATA = HERE / "testdata"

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


def features(rec, attr):
    return [f for f in rec["FEATURES"] if attr in f]


class ConfigTest(unittest.TestCase):
    def test_senzing_config_registers_what_the_output_uses(self):
        text = (HERE / SPEC["senzing_config"]).read_text(encoding="utf-8")
        for name in ("REF_LEI_ID", "NATIONAL_ID_SUBTYPE"):
            self.assertIn(name, text)


class BuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        files = {}
        for kind in ("lei2", "rr", "repex"):
            files[kind] = tmp / f"{kind}.csv.zip"
            with zipfile.ZipFile(files[kind], "w", zipfile.ZIP_DEFLATED) as archive:
                archive.write(DATA / f"{kind}.csv", f"{kind}.csv")
        build_gleif.build(SPEC, files, tmp / "out")
        cls.out = {}
        for city in SPEC["cities"]:
            path = tmp / "out" / SPEC["output"].format(name=city)
            cls.out[city] = {r["RECORD_ID"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_city_selection(self):
        self.assertEqual(set(self.out["moscow"]), {SHARP})
        self.assertEqual(set(self.out["lasvegas"]), {NV_LLC, CIK_FUND, SERIES_FUND})
        self.assertEqual(set(self.out["london"]), {HSBC_JINTRUST, BLUEBAY, BLUEBAY_FUND})

    def test_annulled_registration_skipped(self):
        self.assertFalse(any(ANNULLED in recs for recs in self.out.values()))

    def test_record_shape(self):
        for recs in self.out.values():
            for rec in recs.values():
                self.assertEqual(rec["DATA_SOURCE"], "GLEIF")
                self.assertEqual(rec["FEATURES"][0], {"RECORD_TYPE": "ORGANIZATION"})
                self.assertEqual(features(rec, "LEI_NUMBER"), [{"LEI_NUMBER": rec["RECORD_ID"]}])
                self.assertEqual(features(rec, "REF_LEI_ID"), [{"REF_LEI_ID": rec["RECORD_ID"]}])
                for feat in rec["FEATURES"]:
                    self.assertTrue(feat and all(isinstance(v, str) and v for v in feat.values()))
                for key, value in rec.items():
                    if key != "FEATURES":
                        self.assertIsInstance(value, str)

    def test_ogrn_subtype(self):
        rec = self.out["moscow"][SHARP]
        self.assertEqual(features(rec, "NATIONAL_ID_NUMBER"), [{
            "NATIONAL_ID_NUMBER": "1077746147544", "NATIONAL_ID_TYPE": "REGISTRATION_NUMBER",
            "NATIONAL_ID_SUBTYPE": "OGRN", "NATIONAL_ID_COUNTRY": "RU"}])
        names = features(rec, "NAME_ORG")
        self.assertEqual(names[0]["NAME_TYPE"], "PRIMARY")
        self.assertIn({"NAME_TYPE": "AKA", "NAME_ORG": "SHARP ELECTRONICS RUSSIA LLC"}, names)

    def test_uscc_subtype(self):
        rec = self.out["london"][HSBC_JINTRUST]
        self.assertEqual(features(rec, "NATIONAL_ID_NUMBER"), [{
            "NATIONAL_ID_NUMBER": "91310000717860374G", "NATIONAL_ID_TYPE": "REGISTRATION_NUMBER",
            "NATIONAL_ID_SUBTYPE": "USCC", "NATIONAL_ID_COUNTRY": "CN"}])

    def test_us_state_register(self):
        rec = self.out["lasvegas"][NV_LLC]
        self.assertEqual(features(rec, "NATIONAL_ID_NUMBER"), [{
            "NATIONAL_ID_NUMBER": "NV20243199800", "NATIONAL_ID_TYPE": "REGISTRATION_NUMBER", "NATIONAL_ID_COUNTRY": "US"}])
        self.assertEqual(rec["DIRECT_PARENT_EXCEPTION"], "NATURAL_PERSONS")
        self.assertEqual(rec["ULTIMATE_PARENT_EXCEPTION"], "NATURAL_PERSONS")
        for addr in features(self.out["lasvegas"][NV_LLC], "ADDR_TYPE"):
            self.assertEqual(addr["ADDR_STATE"], "NV")  # "US-NV" without the country prefix

    def test_edgar_cik_and_series(self):
        cik = self.out["lasvegas"][CIK_FUND]
        self.assertEqual(features(cik, "OTHER_ID_NUMBER"), [{
            "OTHER_ID_TYPE": "CIK", "OTHER_ID_COUNTRY": "US", "OTHER_ID_NUMBER": "0001160363"}])
        series = self.out["lasvegas"][SERIES_FUND]
        self.assertEqual(features(series, "OTHER_ID_NUMBER") + features(series, "NATIONAL_ID_NUMBER"), [])
        self.assertEqual(series["REGISTRATION_AUTHORITY_ENTITY_ID"], "S000090077")

    def test_relationships(self):
        fund = self.out["london"][BLUEBAY_FUND]
        self.assertEqual(features(fund, "REL_POINTER_KEY"), [{
            "REL_POINTER_DOMAIN": "GLEIF", "REL_POINTER_KEY": BLUEBAY, "REL_POINTER_ROLE": "FUND_MANAGED_BY"}])
        self.assertEqual(fund["FUND_MANAGER_LEI"], BLUEBAY)
        self.assertEqual(fund["SUBFUND_OF_LEI"], "213800DOQJAHSWZFIC21")  # parent not in the demo: payload only
        self.assertEqual(features(self.out["london"][BLUEBAY], "REL_ANCHOR_KEY"),
                         [{"REL_ANCHOR_DOMAIN": "GLEIF", "REL_ANCHOR_KEY": BLUEBAY}])
        sharp = self.out["moscow"][SHARP]
        self.assertEqual(features(sharp, "REL_POINTER_KEY") + features(sharp, "REL_ANCHOR_KEY"), [])
        self.assertEqual(sharp["DIRECT_PARENT_LEI"], "353800YEPK9PD7QO3449")


class SelectionTest(unittest.TestCase):
    def setUp(self):
        self.mapper = build_gleif.GleifMapper(SPEC)
        self.rows = lei2_rows()

    def test_las_vegas_needs_nevada(self):
        row = dict(self.rows[NV_LLC])
        self.assertEqual(self.mapper.select(self.mapper.addresses(row)), ["lasvegas"])
        for prefix in ("Entity.LegalAddress", "Entity.HeadquartersAddress"):
            row[f"{prefix}.Region"] = "US-NM"  # Las Vegas, New Mexico
        self.assertEqual(self.mapper.select(self.mapper.addresses(row)), [])

    def test_identical_legal_and_headquarters_once_as_business(self):
        addresses = self.mapper.addresses(self.rows[SHARP])
        self.assertEqual([t for t, _, _ in addresses], ["BUSINESS"])

    def test_registration_authorities_exist_in_gleif_list(self):
        # testdata/registration-authorities.json: the api.gleif.org entries for gleif.yaml's codes
        build_gleif.check_authorities(SPEC, DATA)  # exits on an unknown code
        bogus = {**SPEC, "registration_authorities": {**SPEC["registration_authorities"], "RA000000": {}}}
        with self.assertRaises(SystemExit):
            build_gleif.check_authorities(bogus, DATA)


if __name__ == "__main__":
    unittest.main()
