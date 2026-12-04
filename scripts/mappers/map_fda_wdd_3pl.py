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
"""Map the FDA WDD/3PL annual-reporting file to Senzing JSONL (FDA-WDD-3PL); mapping data in fda_wdd_3pl.yaml.

usage: uv run --script map_fda_wdd_3pl.py WDD_3PL_Facilities_Report.txt fda_wdd_3pl.jsonl [--all]
"""

import mapper_common as mc


def rows(path, spec):
    """Rows with the state licence typed LICENSE_<STATE>; a licence with no issuing state is not an id."""
    for row in mc.read_csv(path, spec):
        state = mc.clean(row.get("License_State")).removeprefix("US-")
        number = mc.clean(row.get("License_Number"))
        if state and number:
            row["_license_type"], row["_license_number"] = f"LICENSE_{state}", number
        yield row


if __name__ == "__main__":
    mc.main(__doc__, __file__, "fda_wdd_3pl.yaml", rows)
