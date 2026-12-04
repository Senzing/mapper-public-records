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
"""Map the SBA PPP FOIA "150k plus" CSV to Senzing JSONL (PPP_LOANS); mapping data in ppp_loans.yaml.

usage: uv run --script map_ppp_loans.py public_150k_plus_<date>.csv ppp_loans.jsonl [--all]
"""

import mapper_common as mc

if __name__ == "__main__":
    mc.main(__doc__, __file__, "ppp_loans.yaml")
