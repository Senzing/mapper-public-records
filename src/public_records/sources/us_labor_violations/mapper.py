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
"""Map the DOL WHD enforcement (WHISARD) CSV to Senzing JSONL (US-LABOR-VIOLATIONS); data in us_labor_violations.yaml.

usage: uv run --script map_us_labor_violations.py whd_whisard.csv us_labor_violations.jsonl [--all]
"""

import mapper_common as mc

if __name__ == "__main__":
    mc.main(__doc__, __file__, "us_labor_violations.yaml")
