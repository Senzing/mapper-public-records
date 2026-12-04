"""Nevada CCB licensee workbook (.xlsx) -> NV-CANNABIS; mapping data in nv_cannabis.yaml."""

import openpyxl

from public_records import common


def rows(path, spec):
    """Rows of the spec's sheets as dicts keyed by the header row; `sheet_field` names the source sheet."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for name in spec["sheets"]:
            cells = book[name].iter_rows(min_row=spec["header_row"], values_only=True)
            header = [common.clean(h) for h in next(cells, ())]
            for values in cells:
                row = {h: v for h, v in zip(header, values) if h}
                if any(row.values()):
                    yield {**row, spec["sheet_field"]: name}
    finally:
        book.close()
