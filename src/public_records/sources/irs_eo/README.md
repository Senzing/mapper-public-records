# IRS exempt organizations (`IRS-EO`)

| | |
| --- | --- |
| Source | IRS Exempt Organizations Business Master File extract (EO BMF), per-state file |
| Publisher URL | <https://www.irs.gov/charities-non-profits/exempt-organizations-business-master-file-extract-eo-bmf> |
| Licence / terms | "is not subject to copyright and may be freely copied" (<https://www.irs.gov/about-irs/use-of-content-from-irsgov>) |
| Refresh cadence | Monthly, second Tuesday (IRS Publication 5926) |
| Pinned snapshot | `eo_nv.csv` (sha256 in `sources.yaml`) |
| Mapping | [`irs_eo.yaml`](irs_eo.yaml); rows hook in [`mapper.py`](mapper.py) |

## Records

One `ORGANIZATION` record per organization; `RECORD_ID` is the EIN. Codes stay raw; the IRS EO BMF data
dictionary decodes them. `ICO` is an "in care of" contact, not the organization, so it is payload
(`IN_CARE_OF`, with its leading `%` removed by the rows hook).

## Identifiers

| Source column | Feature |
| --- | --- |
| `EIN` | `TAX_ID_TYPE` `EIN`, `TAX_ID_COUNTRY` `US` |

## Row selection

Address in Las Vegas, NV. `--all-rows` maps the whole state file.
