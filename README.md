<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/senzing-logo-dark-theme.png">
    <img src="assets/senzing-logo-light-theme.png" alt="Senzing" width="240">
  </picture>
</p>

<h1 align="center">mapper-public-records</h1>

<p align="center"><b>Public-record sources, mapped and checked for entity resolution</b></p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-F57826?style=flat-square&labelColor=0F0D0C" alt="Python 3.11 | 3.12 | 3.13">
  <img src="https://img.shields.io/badge/license-Apache--2.0-F57826?style=flat-square&labelColor=0F0D0C" alt="License: Apache-2.0">
</p>

<img src="assets/ember-rule.svg" alt="" width="100%" height="4">

This repository turns nine public data sources (US federal and state registers, exclusion lists and the
GLEIF Golden Copy) into JSON Lines ready to load into the SENZING® SDK. Each source is pinned to a
snapshot by sha256 and mapped by a YAML spec. Every output passes an identifier check against the
Senzing identifier crosswalk and, when you supply your engine configuration, a FEATURES shape check.

It maps records; it does not load them. Load the output with your usual Senzing SDK tools (for example
`sz_file_loader`).

## Sources

| Source | `DATA_SOURCE` | Licence / terms (as the publisher states) | Records | Identifiers |
| --- | --- | --- | --- | --- |
| [SBA PPP loans](src/public_records/sources/ppp_loans/README.md) | `PPP_LOANS` | U.S. Government Works | organizations (borrowers); individual borrowers untyped | none |
| [DOL wage and hour enforcement](src/public_records/sources/us_labor_violations/README.md) | `US-LABOR-VIOLATIONS` | mirror: Public Domain Mark; DOL dataset: see [dataportal.dol.gov](https://dataportal.dol.gov/) | organizations (one per case) | none |
| [IRS exempt organizations](src/public_records/sources/irs_eo/README.md) | `IRS-EO` | not subject to copyright | organizations | `TAX_ID` `EIN` |
| [Nevada cannabis licensees](src/public_records/sources/nv_cannabis/README.md) | `NV-CANNABIS` | see [ccb.nv.gov](https://ccb.nv.gov/) | organizations (one per licence) | `OTHER_ID` `LICENSE_NV` |
| [SAM.gov exclusions](src/public_records/sources/sam_exclusions/README.md) | `SAM-EXCLUSIONS` | free of copyright (with a D&B data caveat); data.gov: CC0 | persons, organizations, vessels | `OTHER_ID` `SAM_UEI`, `CAGE`; `NPI_NUMBER` |
| [HHS OIG exclusions (LEIE)](src/public_records/sources/hhs_oig_leie/README.md) | `HHS-OIG-LEIE` | see [oig.hhs.gov](https://oig.hhs.gov/exclusions/) | persons, organizations | `NPI_NUMBER`; `OTHER_ID` `UPIN` |
| [FinCEN money services businesses](src/public_records/sources/fincen_msb/README.md) | `FINCEN-MSB` | see [msb.fincen.gov](https://msb.fincen.gov/); data.gov: CC0 | organizations | none |
| [FDA wholesale distributors and 3PLs](src/public_records/sources/fda_wdd_3pl/README.md) | `FDA-WDD-3PL` | public domain | organizations (one per facility licence) | `OTHER_ID` `LICENSE_<STATE>` |
| [GLEIF Golden Copy](src/public_records/sources/gleif/README.md) | `GLEIF` | CC0 1.0 | organizations, with parent, branch and fund relationships | `LEI_NUMBER`, `REF_LEI_ID`; `NATIONAL_ID` `REGISTRATION_NUMBER` (+ `OGRN` / `OGRNIP` / `USCC` subtype); `OTHER_ID` `CIK` |

Each source's README gives its URL, refresh cadence, record shape and identifier typing.
[`sources.yaml`](src/public_records/sources.yaml) holds the download URL, the pinned snapshot (bytes and
sha256), the cadence and the full licence statement with the URL that makes it; where we found no
statement, it points to the publisher's site.

This repository ships no source data. `build` downloads each file from its publisher, and you obtain
and use the data under that publisher's terms. The test fixtures are synthetic, apart from a few GLEIF
Golden Copy rows (CC0).

## Install

Python 3.11 or later.

```console
git clone https://github.com/Senzing/mapper-public-records.git
cd mapper-public-records
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

## Usage

The `mapper-public-records` command (also `python -m public_records`):

| Command | What it does |
| --- | --- |
| `list` | the sources, their snapshots, cadence and licence |
| `build [SOURCE ...]` | download, verify, map and check the named sources (all when none is named) |
| `map SOURCE OUT_DIR FILE ...` | map files you already have; no download and no hash check |
| `check-ids FILE ...` | the identifier check on any Senzing JSONL |
| `check-shape --engine-config CONFIG.json FILE ...` | the FEATURES shape check on any Senzing JSONL |

Sources are named by their `sources.yaml` key or mapper name, in any case (`IRS-EO`, `irs_eo`).

### One source

```console
mapper-public-records build IRS-EO --dl ~/data/public-records/dl --out ~/data/public-records/out
```

### All sources

```console
export PUBLIC_RECORDS_DL=~/data/public-records/dl
export PUBLIC_RECORDS_OUT=~/data/public-records/out
mapper-public-records build --engine-config my-config.json
```

`--dl` and `--out` default to `PUBLIC_RECORDS_DL` and `PUBLIC_RECORDS_OUT`. Keep both outside the
repository: the PPP and GLEIF downloads are each around 500 MB, and the GLEIF output (every LEI, about
3.5 million records) is about 3.6 GB.

### Pinned snapshots and refreshes

Every download is checked against the sha256 pinned in `sources.yaml`. A file already in `--dl` that
matches its pin is reused without downloading. When the publisher has moved on, the build stops:

```text
FAILED: dl/IRS-EO/eo1.csv: <bytes> bytes, sha256 <new sha256> (pinned 5d1047c1…)
  the file is not the pinned snapshot; rerun with --accept-new to use it and pin the new sha256 in sources.yaml
```

| Option | Effect |
| --- | --- |
| `--accept-new` | use a file whose sha256 differs from its pin, and print the bytes and sha256 to pin |
| `--latest` | GLEIF only: take the newest Golden Copy publish instead of the pinned one (implies `--accept-new`) |
| `--no-fetch` | use only what is already in `--dl` (still verified) |

Most sources replace their file at a fixed URL (IRS, HHS OIG, FinCEN and FDA monthly to daily), so a
fresh download of those needs `--accept-new`. SBA, SAM.gov and the CCB publish dated file names: to
refresh them, update the URL and file name in `sources.yaml` first. Each download is logged to
`provenance.tsv` in `--dl`.

### Rows

Every source maps every record in its file. The only rows left out are ones that are not records: the
legend at the foot of the FinCEN export, blank rows and legend columns in the cannabis workbook, GLEIF
registrations that are `ANNULLED` or `DUPLICATE`, and a repeat of an identical row in the sources whose
`RECORD_ID` is a digest. Each source README says which apply.

## Engine configuration

The Senzing SDK must know each `DATA_SOURCE` before it loads records, and the GLEIF records use two
features that the Senzing SDK 4.4 default configuration lacks (the 4.5 and later defaults have both).
Apply the `.gtc` files with `sz_configtool` from your Senzing project directory:

| File | Needed | Registers |
| --- | --- | --- |
| [`config/data_sources.gtc`](src/public_records/config/data_sources.gtc) | always | the nine data sources |
| [`sources/gleif/gleif_config_updates.gtc`](src/public_records/sources/gleif/gleif_config_updates.gtc) | GLEIF on Senzing SDK 4.4 | `REF_LEI_ID` (exclusive, compared exactly) |
| [`config/national_id_subtype.gtc`](src/public_records/config/national_id_subtype.gtc) | GLEIF on Senzing SDK 4.4 | `NATIONAL_ID_SUBTYPE` |

```console
sz_configtool -f src/public_records/config/data_sources.gtc
sz_configtool -f src/public_records/sources/gleif/gleif_config_updates.gtc
sz_configtool -f src/public_records/config/national_id_subtype.gtc
```

`-f` runs every command in the file without prompting and saves at the end. All three files were
applied to a Senzing SDK 4.4.0 default configuration with `sz_configtool` 4.4.0, and applying them a
second time changes nothing (existing data sources and features are reported and skipped).

## Output

One JSON object per line, in the Entity Specification's FEATURES-array shape: `DATA_SOURCE`,
`RECORD_ID`, a `FEATURES` list with one feature per object, and source columns kept as flat payload at
the root. Empty values are never written. A record from the GLEIF file, abbreviated:

```json
{
  "DATA_SOURCE": "GLEIF",
  "RECORD_ID": "2138002DF1U5M1MQMF15",
  "FEATURES": [
    {"RECORD_TYPE": "ORGANIZATION"},
    {"NAME_TYPE": "PRIMARY", "NAME_ORG": "CONTINENTAL LEGACY INVESTMENTS LLC"},
    {"LEI_NUMBER": "2138002DF1U5M1MQMF15"},
    {"REF_LEI_ID": "2138002DF1U5M1MQMF15"},
    {"NATIONAL_ID_NUMBER": "NV20243199800", "NATIONAL_ID_TYPE": "REGISTRATION_NUMBER", "NATIONAL_ID_COUNTRY": "US"},
    {"REGISTRATION_COUNTRY": "US"},
    {"REGISTRATION_DATE": "2024-09-12"},
    {"ADDR_TYPE": "BUSINESS", "ADDR_LINE1": "C/O GREENWAY FAMILY OFFICE SERVICES LLC",
     "ADDR_LINE2": "2300 WEST SAHARA AVE. SUITE 800", "ADDR_CITY": "LAS VEGAS", "ADDR_STATE": "NV",
     "ADDR_POSTAL_CODE": "89102", "ADDR_COUNTRY": "US"}
  ],
  "ENTITY_STATUS": "ACTIVE",
  "REGISTRATION_AUTHORITY": "RA000627",
  "DIRECT_PARENT_EXCEPTION": "NATURAL_PERSONS"
}
```

`RECORD_ID` is the source's own key where it has one (loan number, EIN, SAM Number, licence number, LEI,
case id). HHS OIG, FinCEN and FDA publish no key, so their `RECORD_ID` is a 16-hex-digit digest of the
identity columns; each source README says which.

## Validation

`build` stops at the first output that fails a check:

| Check | Runs | Fails on |
| --- | --- | --- |
| Identifier conformance | always | an identifier `*_TYPE` that is not a canonical token of the vendored crosswalk, an untyped `OTHER_ID`, an id that belongs in a specific feature, a non-identifier mapped as an id |
| FEATURES shape | with `--engine-config` | an unregistered `DATA_SOURCE` or attribute, a feature object mixing two features, an empty value, a list or object in the payload |
| JSON analyzer | with `--analyzer` | the analyzer's exit code |

The crosswalk is a pinned copy of the Senzing identifier crosswalk v0.4.0
([`crosswalk/`](src/public_records/crosswalk/README.md)); the check refuses any other version.
`--engine-config` takes an exported engine configuration (`G2_CONFIG` JSON) that already has the `.gtc`
files applied. `--analyzer` takes a command, run with `-o <output>.analyzer.md` and the output on
standard input, for example `--analyzer "sz_json_analyzer --config-json my-config.json"`.

Run the checks on any file with `check-ids` and `check-shape`.

## How a source is mapped

Everything source-specific that is data lives in the source's YAML: data source, record type, record
id, features (source column to attribute, with constants such as `NAME_TYPE`) and payload. The shared
engine in [`common.py`](src/public_records/common.py) documents the spec keys. A source with a quirk of
its own (a workbook, a trailing legend, a licence typed by its issuing state) adds a small `rows` hook in
its `mapper.py`; the columns the hook reads come from the YAML too. A source published as several files
(the IRS regional files) lists each under `files` in `sources.yaml`, and they are mapped in that order as
one input. GLEIF, with three files and relationships between records, has its own build in its
`mapper.py`.

## Tests

```console
python -m pip install --requirement requirements.txt --requirement development-requirements.txt
python -m pip install --no-deps --editable .
pytest --cov=public_records --cov-report=term-missing
pylint $(git ls-files '*.py')
```

The tests run every mapper over small fixtures in its real file format, drive `build` end to end over
`file://` URLs and check both gates against a real engine configuration export. They need no network
and no Senzing SDK. One test also runs the Senzing SDK `sz_json_analyzer` when it is on the `PATH`.
CI runs pytest (100% coverage required) and pylint on Python 3.11, 3.12 and 3.13.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). To add a source: add its entry to `sources.yaml`, a package under
`src/public_records/sources/` with its YAML, `mapper.py` and README, its `DATA_SOURCE` to
`config/data_sources.gtc` and tests over a small fixture.

## License

The code is licensed under Apache-2.0; see [LICENSE](LICENSE). The repository ships no source data: the
data each source publishes is obtained from that publisher and used under its terms (see [Sources](#sources)).
