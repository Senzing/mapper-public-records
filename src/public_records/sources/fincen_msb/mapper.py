"""FinCEN MSB Registrant Search export -> FINCEN-MSB; mapping data in fincen_msb.yaml.

The export ("View/download ... in Excel" on msb.fincen.gov) is tab-separated text with an .xls name.
"""

from public_records import common


def rows(path, spec):
    """Registrant rows (the trailing legend has no address) with activity codes spelled out."""
    cfg, labels = spec["registrant_rows"], spec["activity_labels"]
    for row in common.read_csv(path, spec):
        if not any(common.clean(row.get(c)) for c in cfg["address_columns"]):
            continue
        row[cfg["zip_column"]] = common.clean(row.get(cfg["zip_column"])).lstrip(cfg["zip_strip"])
        codes = common.clean(row.get(cfg["activities_column"])).split()
        row[cfg["names_field"]] = "; ".join(labels.get(c, c) for c in codes)
        yield row
