# FinCEN money services businesses (`FINCEN-MSB`)

| | |
| --- | --- |
| Source | FinCEN Money Services Business (MSB) Registrant Search, the page's "download in Excel" export (tab-separated text) |
| Publisher URL | <https://msb.fincen.gov/> |
| Licence / terms | See the publisher's site, <https://msb.fincen.gov/>; data.gov lists the dataset as CC0. This repository ships no data; obtain it from the publisher under its terms |
| Refresh cadence | Weekly |
| Pinned snapshot | `msb_registrants.tsv` (POST `site=AA`; sha256 in `sources.yaml`); a fresh download differs every week |
| Mapping | [`fincen_msb.yaml`](fincen_msb.yaml); rows hook in [`mapper.py`](mapper.py) |

## Records

One `ORGANIZATION` record per registrant: legal name `PRIMARY`, DBA name `DBA` (dropped when it repeats
the legal name) and the business address. The rows hook drops the legend printed at the foot of the
export, removes the Excel text guard from the ZIP and spells the activity codes out
(`MSB_ACTIVITY_NAMES`) from the legend the YAML carries.

### Record id

The export carries no registration number or other key: its 13 columns are names, address, activities,
states, branch count and two dates. So `RECORD_ID` is a 16-hex-digit digest of the identity columns
(legal name, DBA, street, city, state, ZIP). It is stable across refreshes for an unchanged registrant.
A registrant that amends its name or address gets a new `RECORD_ID`, and the old one drops out of the
next snapshot. The dates are left out on purpose: a re-registration would otherwise change the id.
Identical rows (the same registrant listed twice) are kept once.

## Identifiers

None: the export carries no identifier.

## Rows

Every registrant in the export is mapped. Rows with neither a street nor a city are the legend printed
at the foot of the export, not registrants, and are skipped; a repeated identical registrant is kept once.
