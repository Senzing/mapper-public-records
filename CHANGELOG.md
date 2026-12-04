# Changelog

All notable changes to this project will be documented in this file.

The changelog format is based on [Keep a Changelog] and [CommonMark].
This project adheres to [Semantic Versioning].

## [Unreleased]

### Changed in Unreleased

- IRS exempt organizations, HHS OIG exclusions and FDA wholesale distributors are pinned to the current
  publisher files (IRS 2026-11-09, HHS OIG 2026-11-10, FDA 2026-12-04).
- Every source maps every record in its file. The Las Vegas (and, for GLEIF, London and Moscow) row
  selection is gone, with the `--all-rows` option and the `select` blocks in the source YAML.
- IRS exempt organizations maps the whole EO BMF extract: the four regional files `eo1` to `eo4`
  (about 2.0 million organizations) instead of the Nevada file. A source can now list several files in
  `sources.yaml`; they are mapped in order as one input.
- DOL wage and hour maps every case (about 371,000) instead of the Nevada cases. DOL offers the data only
  through its Open Data Portal API, which needs a key, so the pin stays on the public mirror.
- GLEIF writes one output file, `gleif.jsonl`, and streams the Golden Copy without holding the records
  in memory.
- Sources whose publisher states no reuse terms point to the publisher's site instead of saying
  "unknown — verify"; the README says the repository ships no source data.

## [0.1.0] - 2026-12-04

### Added to 0.1.0

- Mappers for the GLEIF Golden Copy and eight US public sources: SBA PPP loans, DOL wage and hour
  enforcement, IRS exempt organizations, Nevada cannabis licensees, SAM.gov exclusions, HHS OIG exclusions,
  FinCEN money services businesses and FDA wholesale distributors (including 3PLs).
- `mapper-public-records` command: `list`, `build`, `map`, `check-ids` and `check-shape`.
- Every download is verified against the sha256 pinned in `sources.yaml`; `--accept-new` takes a new
  snapshot and prints its hash, and `--latest` takes the newest GLEIF publish.
- Identifier conformance against a vendored, version-pinned Senzing identifier crosswalk (v0.4.0).
- Engine configuration files: `config/data_sources.gtc`, `config/national_id_subtype.gtc` and
  `sources/gleif/gleif_config_updates.gtc`.
- Licence or terms, cadence and URL for every source.
- Tests for every mapper, the shared engine, downloads, both checks and the command line.

### Changed in 0.1.0 (from the mappers this repository was split out of)

- DOL wage and hour: the legal name is `PRIMARY` and the trade name `DBA` (they were the other way round,
  with the legal name typed `LEGAL`); a trade name equal to the legal name is not repeated.
- FDA and FinCEN: a DBA name equal to the primary name is not repeated.
- PPP loans: loans to sole proprietors, self-employed individuals and independent contractors carry the
  borrower name as `NAME_FULL` with no `RECORD_TYPE`, since the single name field does not say whether
  it holds a person or a business.
- GLEIF: downloads the pinned publish rather than always the latest one.

[CommonMark]: https://commonmark.org/
[Keep a Changelog]: https://keepachangelog.com/
[Semantic Versioning]: https://semver.org/
