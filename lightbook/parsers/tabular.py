"""Gedeelde kolom-mapping voor de tabulaire WYSIWYG-bronnen (CSV en XLS).

WYSIWYG 'All Data (Sortable)' heeft vaste kolomnamen; we mappen ze soepel
(hoofdletterongevoelig, meerdere aliassen) naar het Fixture-model."""

from __future__ import annotations

from ..model import Fixture, Lightbook
from ..normalize import (
    parse_watt, parse_int, parse_patch, parse_voltage, parse_phase, clean,
)

# Aliassen per veld -> lijst mogelijke kolomkoppen (lowercase).
COLUMN_ALIASES: dict[str, list[str]] = {
    "fix_id":      ["spot", "fixture id", "fixtureid", "id fix", "unit", "unit number"],
    "channel":     ["channel", "chan", "id chan", "control channel"],
    "ftype":       ["type", "fixture type", "model"],
    "manufacturer": ["manufacturer", "make", "brand"],
    "mode":        ["mode", "dmx mode", "gdtf mode"],
    "patch":       ["patch", "address", "dmx", "absolute address"],
    "footprint":   ["# of data channels", "channels", "footprint", "ch", "data channels"],
    "watt":        ["wattage", "watt", "power", "w"],
    "position":    ["layer", "position", "pos"],
    "circuit":     ["circuit name", "circuit", "verdeler", "groep",
                    "power circuit", "stroomgroep", "distro"],
    "circuit_output": ["circuit #", "circuit number", "circuit no", "outout",
                       "output", "uitgang", "kanaal"],
    "power_channel": ["powerch", "power channel", "hookup circuit"],
    "phase":       ["phase", "fase", "l"],
    "voltage":     ["circuit type", "voltage", "spanning", "volt"],
    "x":           ["x"],
    "y":           ["y"],
    "z":           ["z"],
}


def build_index(headers: list[str]) -> dict[str, int]:
    """Map veldnaam -> kolomindex op basis van de aliassen."""
    lower = [h.strip().lower() for h in headers]
    idx: dict[str, int] = {}
    for field, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in lower:
                idx[field] = lower.index(alias)
                break
    return idx


def cell(row: list, idx: dict[str, int], field: str) -> str:
    i = idx.get(field)
    if i is None or i >= len(row):
        return ""
    return clean(row[i])


def rows_to_lightbook(headers: list[str], rows: list[list], source: str) -> Lightbook:
    idx = build_index(headers)
    lb = Lightbook(source=source)

    required = {"ftype", "patch"}
    missing = required - set(idx)
    if missing:
        lb.warnings.append(
            "Kolommen niet gevonden: "
            + ", ".join(sorted(missing))
            + f". Gevonden koppen: {', '.join(headers)}"
        )

    for r in rows:
        if not any(clean(c) for c in r):
            continue  # lege regel overslaan
        universe, address = parse_patch(cell(r, idx, "patch"))
        f = Fixture(
            fix_id=cell(r, idx, "fix_id"),
            channel=cell(r, idx, "channel"),
            manufacturer=cell(r, idx, "manufacturer"),
            ftype=cell(r, idx, "ftype"),
            mode=cell(r, idx, "mode"),
            universe=universe,
            address=address,
            footprint=parse_int(cell(r, idx, "footprint")),
            watt=parse_watt(cell(r, idx, "watt")),
            position=cell(r, idx, "position"),
            circuit=cell(r, idx, "circuit"),
            circuit_output=cell(r, idx, "circuit_output"),
            power_channel=cell(r, idx, "power_channel"),
            phase=parse_phase(cell(r, idx, "phase")),
            voltage=parse_voltage(cell(r, idx, "voltage")),
            x=cell(r, idx, "x"),
            y=cell(r, idx, "y"),
            z=cell(r, idx, "z"),
        )
        lb.fixtures.append(f)

    if not lb.fixtures:
        lb.warnings.append("Geen fixtures gevonden in de bron.")
    return lb
