#!/usr/bin/env python3
# Copyright 2026 Senzing, Inc.
# Licensed under the Senzing Source-Available License, Version 1.0 (the "License").
# You may use this file only within the Field of Use defined in the License — i.e.,
# in direct support of a Licensed Senzing Instance. This file is provided "AS IS",
# without warranties or conditions of any kind.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Map the FinCEN MSB Registrant Search export to Senzing JSONL (FINCEN-MSB); data in fincen_msb.yaml.

The export ("View/download ... in Excel" on msb.fincen.gov) is tab-separated text with an .xls name.
usage: uv run --script map_fincen_msb.py msb_registrants.tsv fincen_msb.jsonl [--all]
"""

import mapper_common as mc


def rows(path, spec):
    """Registrant rows (the trailing code legend has no address) with activity codes spelled out."""
    labels = spec["activity_labels"]
    for row in mc.read_csv(path, spec):
        if not mc.clean(row.get("STREET ADDRESS")) and not mc.clean(row.get("CITY")):
            continue
        row["ZIP"] = mc.clean(row.get("ZIP")).lstrip("'")  # Excel text guard
        codes = mc.clean(row.get("MSB ACTIVITIES")).split()
        row["MSB_ACTIVITY_NAMES"] = "; ".join(labels.get(c, c) for c in codes)
        yield row


if __name__ == "__main__":
    mc.main(__doc__, __file__, "fincen_msb.yaml", rows)
