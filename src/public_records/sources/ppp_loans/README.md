# PPP loans (`PPP_LOANS`)

| | |
| --- | --- |
| Source | SBA Paycheck Protection Program FOIA data, the "150k plus" file |
| Publisher URL | <https://data.sba.gov/dataset/ppp-foia> |
| Licence / terms | "U.S. Government Works" (the dataset's License field) |
| Refresh cadence | Irregular; the latest release is 2024-09-30 |
| Pinned snapshot | `public_150k_plus_240930.csv` (sha256 in `sources.yaml`) |
| Mapping | [`ppp_loans.yaml`](ppp_loans.yaml); no rows hook |

## Records

One record per loan; `RECORD_ID` is the SBA `LoanNumber`. The borrower is the entity: name and business
address. Lenders stay payload, because a lender record would be a hub linking thousands of borrowers that
share nothing else.

| Output | When |
| --- | --- |
| `RECORD_TYPE` `ORGANIZATION`, `NAME_ORG` | every loan except the individual business types below |
| no `RECORD_TYPE`, `NAME_FULL` | `BusinessType` is Sole Proprietorship, Self-Employed Individuals or Independent Contractors |

The individual business types are not mapped as `PERSON`: the file gives one free-text `BorrowerName`,
and for those loans it holds a company or trade name about as often as a person's name (78 of the 5,141
Las Vegas loans in the 2024-09-30 file; many end in LLC or INC). The Entity Specification says not to
parse a single name field, to use `NAME_FULL` when person or organization is unknown and to omit
`RECORD_TYPE` when the type is unknown.

## Identifiers

None: the file carries no borrower identifier. `NAICSCode`, demographics and the loan amounts are payload.

## Row selection

Borrower address in Las Vegas, NV (whole-token match). `--all-rows` maps every loan.
