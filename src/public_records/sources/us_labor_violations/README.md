# Wage and Hour Division enforcement (`US-LABOR-VIOLATIONS`)

| | |
| --- | --- |
| Source | US Department of Labor, Wage and Hour Division (WHD) compliance actions (WHISARD) |
| Publisher URL | <https://dataportal.dol.gov/> (official, API only, needs a free API key); pinned from the public mirror <https://labordata.bunkum.us/whisard> |
| Licence / terms | Mirror metadata: Public Domain Mark 1.0 for the source data. DOL: federal materials "are generally part of the public domain" and must not imply DOL endorsement. For the Open Data Portal dataset see <https://dataportal.dol.gov/>. This repository ships no data; obtain it from the publisher under its terms |
| Refresh cadence | WHD refreshes roughly quarterly; the mirror checks daily |
| Pinned snapshot | `whd_whisard.csv`, every case in the mirror (sha256 in `sources.yaml`) |
| Mapping | [`us_labor_violations.yaml`](us_labor_violations.yaml); no rows hook |

## Records

One `ORGANIZATION` record per case; `RECORD_ID` is `case_id`. Names follow the other mappers: the legal
name is `PRIMARY` and the trade name a `DBA`, dropped when it repeats the legal name (case-insensitive).
The business address is `ADDR_TYPE` `BUSINESS`.

Every other column is payload (`payload: rest`), so the per-act breakdown columns of the full export
ride along when present. Zero amounts and the `N/A` / `NaT` placeholders are dropped; a midnight time
is removed from dates.

## Identifiers

None: WHISARD carries no employer identifier.

## Rows

Every case is mapped. DOL publishes WHD enforcement data only through its Open Data Portal API, which
needs a free API key (a request without one is refused), and the old bulk downloads on
enforcedata.dol.gov are gone; so the pin is the mirror's full `cases` table, streamed as one CSV. Swap
in the official export once a key is registered.
