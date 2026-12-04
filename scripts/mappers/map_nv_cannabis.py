#!/usr/bin/env python3
# Copyright 2026 Senzing, Inc.
# Licensed under the Senzing Source-Available License, Version 1.0 (the "License").
# You may use this file only within the Field of Use defined in the License — i.e.,
# in direct support of a Licensed Senzing Instance. This file is provided "AS IS",
# without warranties or conditions of any kind.
# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml", "openpyxl"]
# ///
"""Map the Nevada CCB licensee workbook (.xlsx) to Senzing JSONL (NV-CANNABIS); data in nv_cannabis.yaml.

usage: uv run --script map_nv_cannabis.py Cannabis-Establishment-List-<date>.xlsx nv_cannabis.jsonl [--all]
"""

import openpyxl

import mapper_common as mc


def rows(path, spec):
    """Rows of the spec's sheets as dicts keyed by the header row; `_sheet` names the source sheet."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    for name in spec["sheets"]:
        cells = book[name].iter_rows(min_row=spec["header_row"], values_only=True)
        header = [mc.clean(h) for h in next(cells)]
        for values in cells:
            row = {h: v for h, v in zip(header, values) if h}
            if any(row.values()):
                yield {**row, "_sheet": name}


if __name__ == "__main__":
    mc.main(__doc__, __file__, "nv_cannabis.yaml", rows)
