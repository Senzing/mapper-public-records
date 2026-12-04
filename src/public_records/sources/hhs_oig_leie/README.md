# HHS OIG exclusions (`HHS-OIG-LEIE`)

| | |
| --- | --- |
| Source | HHS Office of Inspector General List of Excluded Individuals/Entities (LEIE), `UPDATED.csv` |
| Publisher URL | <https://oig.hhs.gov/exclusions/exclusions_list.asp> |
| Licence / terms | See the publisher's site, <https://oig.hhs.gov/exclusions/>. This repository ships no data; obtain it from the publisher under its terms |
| Refresh cadence | Monthly; the file is replaced with the complete current list |
| Pinned snapshot | `UPDATED.csv` (sha256 in `sources.yaml`); a fresh download differs once the month turns |
| Mapping | [`hhs_oig_leie.yaml`](hhs_oig_leie.yaml); no rows hook |

## Records

One record per exclusion. The file has no row id, so `RECORD_ID` is a 16-hex-digit digest of the
identity and exclusion columns (names, business name, DOB, UPIN, NPI, address, exclusion type and date);
identical rows are kept once. A row with `BUSNAME` is an `ORGANIZATION` (`NAME_ORG`), otherwise a
`PERSON` (`NAME_FIRST` / `NAME_MIDDLE` / `NAME_LAST`, `DATE_OF_BIRTH`). The file writes `0` for an empty
value; those are dropped.

## Identifiers

| Source column | Feature |
| --- | --- |
| `NPI` | `NPI_NUMBER` |
| `UPIN` | `OTHER_ID_TYPE` `UPIN`, `OTHER_ID_COUNTRY` `US` |

## Rows

Every row of the file is mapped; a repeated identical row is kept once.
