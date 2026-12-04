# GLEIF Golden Copy (`GLEIF`)

| | |
| --- | --- |
| Source | GLEIF Golden Copy: LEI-CDF level 1 entity records (`lei2`), level 2 relationship records (`rr`) and reporting exceptions (`repex`), as CSV zips, plus the GLEIF Registration Authorities list |
| Publisher URL | <https://www.gleif.org/en/lei-data/gleif-golden-copy/download-the-golden-copy> |
| Licence / terms | CC0 1.0; do not imply GLEIF endorsement (<https://www.gleif.org/en/meta/lei-data-terms-of-use>) |
| Refresh cadence | Three publishes a day (00:00, 08:00 and 16:00 UTC) |
| Pinned snapshot | The 2026-11-02 08:00 publish (URLs and sha256 of each zip in `sources.yaml`). `--latest` takes the newest publish from the Golden Copy API instead |
| Mapping | [`gleif.yaml`](gleif.yaml); the build in [`mapper.py`](mapper.py) |
| Engine config | [`gleif_config_updates.gtc`](gleif_config_updates.gtc) and [`../../config/national_id_subtype.gtc`](../../config/national_id_subtype.gtc), for a Senzing SDK 4.4 configuration |

## Records

One `ORGANIZATION` record per LEI (`RECORD_ID` = the LEI); `ANNULLED` and `DUPLICATE` registrations are
skipped. The zips are streamed, never extracted.

- Names: the legal name is `PRIMARY`; trading names `DBA`; previous, alternative-language and
  transliterated names `AKA`; repeats are dropped.
- Addresses: headquarters `BUSINESS`, legal `LEGAL` (an identical legal and headquarters address is kept
  once, as `BUSINESS`), with their alternative-language and transliterated forms.
- `REGISTRATION_COUNTRY` (the legal jurisdiction's country) and `REGISTRATION_DATE` (entity creation).
- Relationships: `ACTIVE` direct and ultimate parents, branches, fund managers, umbrella funds and
  master funds become `REL_POINTER` features (domain `GLEIF`, key = parent LEI) when the parent is in the
  output; the parent carries the `REL_ANCHOR`. Every parent LEI is also kept as payload
  (`DIRECT_PARENT_LEI`, `FUND_MANAGER_LEI` and so on), and reporting exceptions as
  `DIRECT_PARENT_EXCEPTION` / `ULTIMATE_PARENT_EXCEPTION`.

## Identifiers

| Source | Feature |
| --- | --- |
| `LEI` | `LEI_NUMBER`, and `REF_LEI_ID` (the record's own LEI as an exclusive feature, so two LEIs never resolve together) |
| registration authority entity id, any register | `NATIONAL_ID_TYPE` `REGISTRATION_NUMBER`, `NATIONAL_ID_COUNTRY` = jurisdiction country |
| EGRUL (RA000499), 13 / 15 digits | adds `NATIONAL_ID_SUBTYPE` `OGRN` / `OGRNIP` |
| SAMR (RA000092), 18 characters | adds `NATIONAL_ID_SUBTYPE` `USCC` |
| EDGAR (RA000665), 10 digits | `OTHER_ID_TYPE` `CIK`, `OTHER_ID_COUNTRY` `US`; any other EDGAR id (series ids, file numbers) is payload only |
| placeholder authorities (RA999999, RA888888) | `NATIONAL_ID` with a blank type (generic id) |

`gleif.yaml` lists the authorities; every code in it is checked against the GLEIF Registration
Authorities list before mapping.

## Row selection

One output file per city in `gleif.yaml` (`gleif-lasvegas.jsonl`, `gleif-london.jsonl`,
`gleif-moscow.jsonl`): a record is kept for a city when one of its legal or headquarters addresses
holds the city token (and `NV` for Las Vegas) as a whole token. `--all-rows` writes every record to
`gleif-all.jsonl`.
