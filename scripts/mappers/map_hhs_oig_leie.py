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
"""Map the HHS OIG LEIE UPDATED.csv to Senzing JSONL (HHS-OIG-LEIE); mapping data in hhs_oig_leie.yaml.

usage: uv run --script map_hhs_oig_leie.py UPDATED.csv hhs_oig_leie.jsonl [--all]
"""

import mapper_common as mc

if __name__ == "__main__":
    mc.main(__doc__, __file__, "hhs_oig_leie.yaml")
