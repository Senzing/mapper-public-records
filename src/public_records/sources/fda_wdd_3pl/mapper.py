"""FDA WDD/3PL annual-reporting file -> FDA-WDD-3PL; mapping data in fda_wdd_3pl.yaml."""

from public_records import common


def rows(path, spec):
    """Rows with the state licence typed LICENSE_<STATE> (the `license_id` block names the columns)."""
    cfg = spec["license_id"]
    for row in common.read_csv(path, spec):
        state = common.clean(row.get(cfg["state_column"])).removeprefix(cfg["state_prefix"])
        number = common.clean(row.get(cfg["number_column"]))
        if state and number:
            row[cfg["type_field"]] = cfg["type_template"].format(state=state)
            row[cfg["number_field"]] = number
        yield row
