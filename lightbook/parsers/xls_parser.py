"""XLS/XLSX-parser voor WYSIWYG 'All Data (Sortable)'-exports.

Oud .xls (BIFF) wordt met xlrd gelezen, .xlsx met openpyxl."""

from __future__ import annotations

from pathlib import Path

from ..model import Lightbook
from .tabular import rows_to_lightbook


def _read_xls(path: Path) -> tuple[list[str], list[list]]:
    import xlrd

    wb = xlrd.open_workbook(str(path))
    sh = wb.sheet_by_index(0)
    if sh.nrows == 0:
        return [], []
    headers = [str(sh.cell_value(0, c)) for c in range(sh.ncols)]
    rows = [
        [str(sh.cell_value(r, c)) for c in range(sh.ncols)]
        for r in range(1, sh.nrows)
    ]
    return headers, rows


def _read_xlsx(path: Path) -> tuple[list[str], list[list]]:
    from openpyxl import load_workbook

    wb = load_workbook(str(path), read_only=True, data_only=True)
    sh = wb.active
    rows_iter = sh.iter_rows(values_only=True)
    try:
        headers = ["" if v is None else str(v) for v in next(rows_iter)]
    except StopIteration:
        return [], []
    rows = [["" if v is None else str(v) for v in row] for row in rows_iter]
    return headers, rows


def parse_xls(path: str | Path) -> Lightbook:
    p = Path(path)
    if p.suffix.lower() == ".xlsx":
        headers, rows = _read_xlsx(p)
    else:
        headers, rows = _read_xls(p)
    if not headers:
        lb = Lightbook(source=p.name)
        lb.warnings.append("Leeg werkblad.")
        return lb
    return rows_to_lightbook(headers, rows, source=p.name)
