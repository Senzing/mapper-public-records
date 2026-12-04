# Senzing identifier crosswalk (vendored)

`identifier_crosswalk.json` is a pinned copy of the Senzing identifier crosswalk, the canonical vocabulary
of identifier features and `*_TYPE` tokens that every Senzing mapper is checked against. It is the
reference data the Senzing MCP server serves.

| Field | Value |
| --- | --- |
| `version` | 0.4.0 |
| `updated` | 2026-11-03 |
| sha256 | `3cc67021695381bb360a715a75af6b5f6bcb20370fca38ed39bf99b968ffad8a` |
| Copied | 2026-12-04, unmodified |

`sources.yaml` (`settings.crosswalk_version`, `settings.crosswalk_sha256`) pins the same version and hash;
the id-conformance gate refuses to run against any other file. To move to a newer crosswalk, replace the
file, update both pins and re-run the gate over every source's output.
