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
"""Map the SAM.gov Exclusions public extract CSV to Senzing JSONL (SAM-EXCLUSIONS); data in sam_exclusions.yaml.

usage: uv run --script map_sam_exclusions.py SAM_Exclusions_Public_Extract_V2_<day>.CSV sam_exclusions.jsonl [--all]
"""

import mapper_common as mc

if __name__ == "__main__":
    mc.main(__doc__, __file__, "sam_exclusions.yaml")
