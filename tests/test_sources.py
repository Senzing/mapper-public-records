"""Every YAML-driven source mapped end to end from a small neutral fixture in its real file format."""

import openpyxl
import pytest
from conftest import FIXTURES, IRS_EO, features, spec, zip_file

from public_records.sources.fda_wdd_3pl import mapper as fda
from public_records.sources.fincen_msb import mapper as fincen
from public_records.sources.irs_eo import mapper as irs

DATA = FIXTURES / "sources"


def names(rec):
    return [{k: v for k, v in f.items() if k.startswith("NAME_")} for f in rec["FEATURES"]
            if any(k.startswith("NAME_") for k in f)]


def test_ppp_loans(map_fixture):
    (out,) = map_fixture("PPP_LOANS", DATA / "ppp_loans.csv")
    assert set(out) == {"1000000001", "1000000002", "1000000003", "1000000004", "1000000005"}  # every loan
    org = out["1000000001"]
    assert org["FEATURES"][0] == {"RECORD_TYPE": "ORGANIZATION"}
    assert names(org) == [{"NAME_TYPE": "PRIMARY", "NAME_ORG": "EXAMPLE WIDGETS LLC"}]
    assert "Race" not in org and "Gender" not in org  # Unanswered / Unknown/NotStated are null values
    assert org["ForgivenessAmount"] == "252000.5"
    for rid in ("1000000002", "1000000005"):  # individual borrowers: type unknown, one unparsed name
        assert features(out[rid], "RECORD_TYPE") == []
        assert features(out[rid], "NAME_ORG") == []
    assert names(out["1000000005"]) == [{"NAME_TYPE": "PRIMARY", "NAME_FULL": "CAFÉ EXAMPLE"}]  # cp1252


def test_us_labor_violations(map_fixture):
    (out,) = map_fixture("US-LABOR-VIOLATIONS", DATA / "us_labor_violations.csv")
    assert set(out) == {"9001", "9002", "9003", "9004"}
    assert names(out["9001"]) == [{"NAME_TYPE": "PRIMARY", "NAME_ORG": "EXAMPLE HOLDINGS LLC"},
                                  {"NAME_TYPE": "DBA", "NAME_ORG": "EXAMPLE DINER"}]
    assert names(out["9002"]) == [{"NAME_TYPE": "PRIMARY", "NAME_ORG": "Sample Co"}]  # trade == legal: once
    assert names(out["9003"]) == [{"NAME_TYPE": "DBA", "NAME_ORG": "EXAMPLE TRADE ONLY"}]  # legal N/A
    case = out["9001"]
    assert case["findings_start_date"] == "2020-01-01"  # payload_strip
    assert "cmp_assd" not in case and case["bw_atp_amt"] == "1500.0"  # drop_zero_payload
    assert "trade_nm" not in case and "case_id" not in case  # payload "rest" excludes mapped columns
    assert "findings_start_date" not in out["9002"]  # NaT is null


def test_irs_eo(map_fixture):
    (out,) = map_fixture("IRS-EO", *IRS_EO)
    assert set(out) == {"000000001", "000000002", "000000003", "000000004"}  # every regional file, as one input
    rec = out["000000001"]
    assert features(rec, "TAX_ID_NUMBER") == [{"TAX_ID_TYPE": "EIN", "TAX_ID_COUNTRY": "US",
                                               "TAX_ID_NUMBER": "000000001"}]
    assert rec["IN_CARE_OF"] == "EXAMPLE CONTACT"
    assert rec["ASSET_AMT"] == "0" and "SORT_NAME" not in rec


def test_irs_eo_rows_hook_column_comes_from_yaml():
    custom = {**spec("IRS-EO"), "in_care_of": {"column": "NAME", "strip": "^EXAMPLE "}}
    rows = list(irs.rows(IRS_EO[0], custom))
    assert rows[0]["NAME"] == "FOUNDATION"


def write_ccb_workbook(path):
    """A workbook laid out like the CCB list: title row, header row 2, legend columns right of County."""
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "ACTIVE LICENSE LIST"
    sheet.append(["Cannabis Compliance Board - Active Licenses"])
    sheet.append(["CE ID", "LicenseNumber", "LicenseName", "LicenseType", "LicenseStatus", "County", None, "Legend"])
    sheet.append(["C001", "RC001", "EXAMPLE DISPENSARY LLC", "Retail Store", "Active", "Clark", None, "A = Active"])
    sheet.append(["C002", "RC002", "SAMPLE CULTIVATION INC", "Cultivation", "Active", "Washoe", None, None])
    sheet.append([None] * 8)
    book.create_sheet("INACTIVE").append(["CE ID", "LicenseNumber"])
    book.save(path)


def test_nv_cannabis(map_fixture, tmp_path):
    write_ccb_workbook(tmp_path / "ccb.xlsx")
    (out,) = map_fixture("NV-CANNABIS", tmp_path / "ccb.xlsx")
    assert list(out) == ["RC001", "RC002"]  # every licence; the blank row and the legend column are skipped
    rec = out["RC001"]
    assert features(rec, "OTHER_ID_NUMBER") == [{"OTHER_ID_TYPE": "LICENSE_NV", "OTHER_ID_COUNTRY": "US",
                                                 "OTHER_ID_NUMBER": "RC001"}]
    assert rec["LIST"] == "ACTIVE LICENSE LIST" and rec["CE_ID"] == "C001"
    assert "Legend" not in rec and not any(k is None for k in rec)


@pytest.mark.parametrize("zipped", [False, True])
def test_sam_exclusions(map_fixture, tmp_path, zipped):
    path = DATA / "sam_exclusions.csv"
    if zipped:  # SAM.gov ships the CSV inside a zip; it is read in place
        path = zip_file(path, tmp_path / "SAM_Exclusions.ZIP", "SAM_Exclusions.CSV")
    (out,) = map_fixture("SAM-EXCLUSIONS", path)
    assert set(out) == {"S4MR000001", "S4MR000002", "S4MR000003", "S4MR000004", "S4MR000005"}
    person, firm = out["S4MR000001"], out["S4MR000002"]
    assert person["FEATURES"][0] == {"RECORD_TYPE": "PERSON"}
    assert names(person) == [{"NAME_TYPE": "PRIMARY", "NAME_FIRST": "PERSONA", "NAME_MIDDLE": "Q",
                              "NAME_LAST": "EXAMPLE"}]
    assert features(person, "NPI_NUMBER") == [{"NPI_NUMBER": "1234567893"}]
    assert firm["FEATURES"][0] == {"RECORD_TYPE": "ORGANIZATION"}
    assert features(firm, "OTHER_ID_NUMBER") == [
        {"OTHER_ID_TYPE": "SAM_UEI", "OTHER_ID_COUNTRY": "US", "OTHER_ID_NUMBER": "EXAMPL3UEI01"},
        {"OTHER_ID_TYPE": "CAGE", "OTHER_ID_NUMBER": "1ABC5"}]
    assert features(firm, "NPI_NUMBER") == []  # 0000000000 is null
    assert features(firm, "ADDR_LINE2")[0]["ADDR_LINE2"] == "SUITE 5"
    assert out["S4MR000003"]["FEATURES"][0] == {"RECORD_TYPE": "VESSEL"}
    assert out["S4MR000004"]["FEATURES"][0] == {"RECORD_TYPE": "ORGANIZATION"}


def test_hhs_oig_leie(map_fixture):
    (out,) = map_fixture("HHS-OIG-LEIE", DATA / "hhs_oig_leie.csv")
    assert len(out) == 3  # the repeated business row is skipped
    person = next(r for r in out.values() if names(r)[0].get("NAME_FIRST") == "PERSONB")
    business = next(r for r in out.values() if r["FEATURES"][0] == {"RECORD_TYPE": "ORGANIZATION"})
    assert names(person) == [{"NAME_TYPE": "PRIMARY", "NAME_FIRST": "PERSONB", "NAME_MIDDLE": "R",
                              "NAME_LAST": "EXAMPLE"}]
    assert features(person, "DATE_OF_BIRTH") == [{"DATE_OF_BIRTH": "19700101"}]
    assert features(person, "OTHER_ID_NUMBER") == [{"OTHER_ID_TYPE": "UPIN", "OTHER_ID_COUNTRY": "US",
                                                    "OTHER_ID_NUMBER": "A12345"}]
    assert features(person, "NPI_NUMBER") == []  # the file writes "0" for no NPI
    assert "REINDATE" not in person and "WAIVERDATE" not in person
    assert names(business) == [{"NAME_TYPE": "PRIMARY", "NAME_ORG": "EXAMPLE PHARMACY"}]
    assert features(business, "NPI_NUMBER") == [{"NPI_NUMBER": "1234567893"}]
    assert len(business["RECORD_ID"]) == 16


def test_fincen_msb(map_fixture):
    (out,) = map_fixture("FINCEN-MSB", DATA / "fincen_msb.tsv")
    assert len(out) == 3  # the repeated registrant is skipped; the legend is not a registrant
    money = next(r for r in out.values() if r.get("BRANCHES") == "2")
    assert names(money) == [{"NAME_TYPE": "PRIMARY", "NAME_ORG": "EXAMPLE MONEY LLC"},
                            {"NAME_TYPE": "DBA", "NAME_ORG": "EXAMPLE CHECK CASHING"}]
    assert features(money, "ADDR_POSTAL_CODE")[0]["ADDR_POSTAL_CODE"] == "89101"  # Excel guard removed
    assert money["MSB_ACTIVITY_NAMES"] == "Check casher; Money transmitter; 999"  # unknown code kept as is
    exchange = next(r for r in out.values() if r.get("BRANCHES") == "0" and r.get("RECEIVED_DATE") == "01/05/2025")
    assert names(exchange) == [{"NAME_TYPE": "PRIMARY", "NAME_ORG": "SAMPLE EXCHANGE INC"}]  # DBA == legal


def test_fincen_msb_rows_hook_drops_the_legend():
    rows = list(fincen.rows(DATA / "fincen_msb.tsv", spec("FINCEN-MSB")))
    assert [r["LEGAL NAME"] for r in rows] == ["EXAMPLE MONEY LLC", "EXAMPLE MONEY LLC", "SAMPLE EXCHANGE INC",
                                               "EXAMPLE FOREIGN LTD"]


def test_fda_wdd_3pl(map_fixture):
    (out,) = map_fixture("FDA-WDD-3PL", DATA / "fda_wdd_3pl.txt")
    assert len(out) == 4  # one record per facility licence; the repeated licence is skipped
    licences = sorted(f["OTHER_ID_TYPE"] + ":" + f["OTHER_ID_NUMBER"]
                      for r in out.values() for f in features(r, "OTHER_ID_NUMBER"))
    assert licences == ["LICENSE_AZ:AZ-1", "LICENSE_CA:CA0001", "LICENSE_NV:WD0001"]  # no state: not an id
    nv = next(r for r in out.values() if features(r, "OTHER_ID_NUMBER")
              and features(r, "OTHER_ID_NUMBER")[0]["OTHER_ID_NUMBER"] == "WD0001")
    assert names(nv) == [{"NAME_TYPE": "PRIMARY", "NAME_ORG": "EXAMPLE DISTRIBUTION LLC"}]  # DBA == name
    assert features(nv, "PHONE_NUMBER") == [{"PHONE_TYPE": "WORK", "PHONE_NUMBER": "1-702-555-0100"}]
    assert features(nv, "EMAIL_ADDRESS") == [{"EMAIL_ADDRESS": "contact@example.com"}]
    logistics = next(r for r in out.values() if r["License_Number"] == "3PL-77")
    assert names(logistics)[1] == {"NAME_TYPE": "DBA", "NAME_ORG": "SAMPLE LOGISTICS"}


def test_fda_rows_hook_types_licences_from_yaml():
    rows = list(fda.rows(DATA / "fda_wdd_3pl.txt", spec("FDA-WDD-3PL")))
    assert rows[0]["_license_type"] == "LICENSE_NV" and rows[0]["_license_number"] == "WD0001"
    assert "_license_type" not in rows[3]
