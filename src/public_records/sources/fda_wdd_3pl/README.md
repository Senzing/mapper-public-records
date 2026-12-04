# FDA wholesale distributors and 3PLs (`FDA-WDD-3PL`)

| | |
| --- | --- |
| Source | FDA Drug Supply Chain Security Act (DSCSA) annual reporting database for prescription drug wholesale distributors (WDD) and third-party logistics providers (3PL) |
| Publisher URL | <https://www.fda.gov/drugs/drug-supply-chain-security-act-dscsa/annual-licensure-reporting-wholesale-drug-distributors-and-third-party-logistics-providers> |
| Licence / terms | "Unless otherwise noted, the contents of the FDA website ... are not copyrighted. They are in the public domain" (<https://www.fda.gov/about-fda/about-website/website-policies>) |
| Refresh cadence | Updated every business day; firms report annually |
| Pinned snapshot | `WDD_3PL_Facilities_Report.txt` (sha256 in `sources.yaml`) |
| Mapping | [`fda_wdd_3pl.yaml`](fda_wdd_3pl.yaml); rows hook in [`mapper.py`](mapper.py) |

## Records

One `ORGANIZATION` record per facility licence. The file has no row id, so `RECORD_ID` is a digest of
the facility and licence columns; identical rows are kept once. Facility name `PRIMARY`, doing-business-as
name `DBA` (dropped when it repeats the facility name), business address, work phone and email. The
contact person's name is payload only.

## Identifiers

| Source column | Feature |
| --- | --- |
| `License_Number` + `License_State` | `OTHER_ID_TYPE` `LICENSE_<STATE>` (for example `LICENSE_NV`), `OTHER_ID_COUNTRY` `US` |

Licences are state-issued, so the crosswalk puts the issuing state in the type. The rows hook derives it
from `License_State` (`US-NV` becomes `LICENSE_NV`); the columns and the type template are in the
`license_id` block of the YAML. A licence with no issuing state is not mapped as an identifier.

## Rows

Every row of the file is mapped; a repeated identical facility licence is kept once.
