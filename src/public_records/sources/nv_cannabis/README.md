# Nevada cannabis licensees (`NV-CANNABIS`)

| | |
| --- | --- |
| Source | Nevada Cannabis Compliance Board (CCB) list of licensees (`.xlsx`) |
| Publisher URL | <https://ccb.nv.gov/list-of-licensees/> |
| Licence / terms | See the publisher's site, <https://ccb.nv.gov/> (and its disclaimer, <https://ccb.nv.gov/disclaimer/>). This repository ships no data; obtain it from the publisher under its terms |
| Refresh cadence | Not stated; each list says "Current as of" its date and the file name carries the date |
| Pinned snapshot | `Cannabis-Establishment-List-10.02.26_V.2.xlsx` (sha256 in `sources.yaml`) |
| Mapping | [`nv_cannabis.yaml`](nv_cannabis.yaml); rows hook in [`mapper.py`](mapper.py) reads the workbook |

## Records

One `ORGANIZATION` record per licence; `RECORD_ID` is `LicenseNumber`. The rows hook reads the sheets
the YAML names from its header row, ignoring the status legend to the right of `County`, and records the
sheet name (`LIST` payload).

## Identifiers

| Source column | Feature |
| --- | --- |
| `LicenseNumber` | `OTHER_ID_TYPE` `LICENSE_NV`, `OTHER_ID_COUNTRY` `US` (a state-issued licence: the crosswalk puts the state in the type) |

## Rows

Every licence on the `ACTIVE LICENSE LIST` sheet is mapped. Blank rows, and the status legend in the
unnamed columns right of `County`, are skipped.
