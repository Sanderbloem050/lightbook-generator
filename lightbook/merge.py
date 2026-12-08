"""Voeg extra gegevens uit een tweede bron samen met de hoofd-Lightbook.

Typisch gebruik: patch/posities uit een MVR, wattage/PowerCh uit een CSV. Er
wordt gematcht op Fixture ID; valt dat weg, dan op patch."""

from __future__ import annotations

from pathlib import Path

from .model import Lightbook
from .parsers import load


def merge_power(base: Lightbook, power_source: str | Path) -> Lightbook:
    """Kopieer watt / power_channel / circuit uit power_source naar base."""
    extra = load(power_source)
    by_id = {f.fix_id: f for f in extra.fixtures if f.fix_id}
    by_patch = {f.patch: f for f in extra.fixtures if f.patch}

    matched = 0
    for f in base.fixtures:
        src = by_id.get(f.fix_id) or by_patch.get(f.patch)
        if not src:
            continue
        matched += 1
        if src.watt:
            f.watt = src.watt
        if src.power_channel:
            f.power_channel = src.power_channel
        if src.circuit:
            f.circuit = src.circuit
        if src.circuit_output:
            f.circuit_output = src.circuit_output
        if src.phase in (1, 2, 3):
            f.phase = src.phase
        if src.voltage and src.voltage != 230:
            f.voltage = src.voltage

    base.warnings.append(
        f"Power-merge uit {Path(power_source).name}: {matched}/{len(base.fixtures)} "
        "fixtures gekoppeld."
    )
    # De 'geen wattage'-waarschuwing van de MVR is nu achterhaald.
    base.warnings = [w for w in base.warnings if "geen wattage-info" not in w]
    return base
