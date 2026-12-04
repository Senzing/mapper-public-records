"""IRS EO Business Master File extract (regional files) -> IRS-EO; mapping data in irs_eo.yaml."""

import re

from public_records import common


def rows(path, spec):
    """Rows with the in-care-of marker removed from the `in_care_of` column."""
    cfg = spec["in_care_of"]
    strip = re.compile(cfg["strip"])
    for row in common.read_csv(path, spec):
        row[cfg["column"]] = strip.sub("", row.get(cfg["column"]) or "")
        yield row
