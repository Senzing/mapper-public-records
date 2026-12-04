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
"""Map an IRS EO Business Master File state extract to Senzing JSONL (IRS-EO); data in irs_eo.yaml.

usage: uv run --script map_irs_eo.py eo_nv.csv irs_eo.jsonl [--all]
"""

import re

import mapper_common as mc


def rows(path, spec):
    for row in mc.read_csv(path, spec):
        row["ICO"] = re.sub(r"^%\s*", "", row.get("ICO") or "")  # "% NAME" = in care of NAME
        yield row


if __name__ == "__main__":
    mc.main(__doc__, __file__, "irs_eo.yaml", rows)
