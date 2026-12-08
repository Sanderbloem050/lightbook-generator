"""CSV/TSV-parser voor WYSIWYG-exports."""

from __future__ import annotations

import csv
from pathlib import Path

from ..model import Lightbook
from .tabular import rows_to_lightbook


def parse_csv(path: str | Path) -> Lightbook:
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig", errors="replace")
    # Scheidingsteken raden (komma, puntkomma of tab).
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        delim = dialect.delimiter
    except csv.Error:
        delim = ";" if sample.count(";") > sample.count(",") else ","

    reader = csv.reader(text.splitlines(), delimiter=delim)
    all_rows = [r for r in reader]
    if not all_rows:
        lb = Lightbook(source=p.name)
        lb.warnings.append("Leeg CSV-bestand.")
        return lb

    headers = all_rows[0]
    rows = all_rows[1:]
    lb = rows_to_lightbook(headers, rows, source=p.name)
    return lb
