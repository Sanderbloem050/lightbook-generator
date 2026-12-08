"""Parsers voor de ondersteunde bronformaten."""

from __future__ import annotations

from pathlib import Path

from ..model import Lightbook


def load(path: str | Path) -> Lightbook:
    """Kies automatisch de juiste parser op basis van de extensie."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext == ".mvr":
        from .mvr_parser import parse_mvr
        return parse_mvr(p)
    if ext in (".xls", ".xlsx"):
        from .xls_parser import parse_xls
        return parse_xls(p)
    if ext in (".csv", ".txt", ".tsv"):
        from .csv_parser import parse_csv
        return parse_csv(p)
    raise ValueError(f"Onbekend bronformaat: {p.suffix} ({p.name})")
