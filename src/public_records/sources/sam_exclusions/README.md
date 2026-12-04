# SAM.gov exclusions (`SAM-EXCLUSIONS`)

| | |
| --- | --- |
| Source | SAM.gov Exclusions public extract (V2), the daily zip |
| Publisher URL | <https://sam.gov/api/prod/fileextractservices/v1/api/listfiles?domain=Exclusions/Public%20V2> |
| Licence / terms | "Most material on our site is free of copyright and may be copied and distributed without permission"; public data must come from the public API; records created before 2022-04-04 may hold D&B data that may not be shared in bulk (<https://sam.gov/about/terms-of-use>). data.gov lists the extract as CC0 |
| Refresh cadence | Daily |
| Pinned snapshot | `SAM_Exclusions_Public_Extract_V2_26305.ZIP` (sha256 of the zip and of the CSV inside it in `sources.yaml`). SAM.gov has temporarily removed historical files, so an old pinned name may no longer download |
| Mapping | [`sam_exclusions.yaml`](sam_exclusions.yaml); no rows hook (the CSV is read straight out of the zip) |

## Records

One record per exclusion; `RECORD_ID` is the SAM Number. Individuals and firms share the file, typed by
`Classification`:

| Classification | `RECORD_TYPE` | Name |
| --- | --- | --- |
| Individual | `PERSON` | `NAME_PREFIX` / `NAME_FIRST` / `NAME_MIDDLE` / `NAME_LAST` / `NAME_SUFFIX` |
| Firm, Special Entity Designation | `ORGANIZATION` | `NAME_ORG` |
| Vessel | `VESSEL` | `NAME_ORG` |
| anything else | `ORGANIZATION` | `NAME_ORG` |

## Identifiers

| Source column | Feature |
| --- | --- |
| `Unique Entity ID` | `OTHER_ID_TYPE` `SAM_UEI`, `OTHER_ID_COUNTRY` `US` |
| `CAGE` | `OTHER_ID_TYPE` `CAGE` (the crosswalk gives CAGE no issuing country) |
| `NPI` | `NPI_NUMBER` (`0000000000` means none) |

## Rows

Every exclusion in the extract is mapped (the public extract lists active exclusions).
