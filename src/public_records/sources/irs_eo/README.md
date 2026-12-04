# IRS exempt organizations (`IRS-EO`)

| | |
| --- | --- |
| Source | IRS Exempt Organizations Business Master File extract (EO BMF), the four regional files |
| Publisher URL | <https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf> |
| Licence / terms | "is not subject to copyright and may be freely copied" (<https://www.irs.gov/about-irs/use-of-content-from-irsgov>) |
| Refresh cadence | Monthly, second Tuesday (IRS Publication 5926) |
| Pinned snapshot | `eo1.csv`, `eo2.csv`, `eo3.csv`, `eo4.csv` (sha256 of each in `sources.yaml`) |
| Mapping | [`irs_eo.yaml`](irs_eo.yaml); rows hook in [`mapper.py`](mapper.py) |

## Records

One `ORGANIZATION` record per organization; `RECORD_ID` is the EIN. Codes stay raw; the IRS EO BMF data
dictionary decodes them. `ICO` is an "in care of" contact, not the organization, so it is payload
(`IN_CARE_OF`, with its leading `%` removed by the rows hook).

## Identifiers

| Source column | Feature |
| --- | --- |
| `EIN` | `TAX_ID_TYPE` `EIN`, `TAX_ID_COUNTRY` `US` |

## Rows

Every organization in the extract is mapped. The IRS publishes it as four regional files (`eo1` to
`eo4`) that together hold each organization once; the build reads them in that order as one input. The
per-state files and `eo_xx` / `eo_pr` (international, Puerto Rico) are subsets of the regional files, so
they are not fetched.
