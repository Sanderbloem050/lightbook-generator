"""Catalogus van stroomverdelers (distros/racks) en hun faserotatie.

Elk verdelertype heeft een vast aantal kanalen, een ampèregrens per kanaal en
een manier waarop kanalen over de fasen L1/L2/L3 verdeeld zijn:

- "rotating": kanaal 1→L1, 2→L2, 3→L3, 4→L1, …  (standaard 3-fase distro)
- "blocked":  eerste derde op L1, tweede derde op L2, laatste derde op L3
              (zoals dimmerracks per fase geblokt bedraad)

De standaardcatalogus is gebaseerd op een praktijk-patchbooktemplate en
kan met een JSON-bestand worden aangevuld of overschreven (zie load_catalog).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class DistroType:
    key: str                 # herkenbare sleutel/naam
    channels: int            # aantal powerkanalen
    amp: float               # ampèregrens per kanaal
    phase_mode: str = "rotating"   # "rotating" of "blocked"
    voltage: int = 230       # spanning per kanaal (L-N)
    multi: int = 0           # aantal Multi-uitgangen (info)
    schuko: int = 0          # aantal Schuko-uitgangen (info)
    box_size: int = 8        # uitgangen per break-out box (multikabel-fan-out)
    aliases: list[str] = field(default_factory=list)

    def phase_of(self, channel: int) -> int:
        """Fase 1/2/3 voor een kanaalnummer (1-based)."""
        n = max(1, channel)
        if self.phase_mode == "blocked":
            third = max(1, math.ceil(self.channels / 3))
            return min(3, (n - 1) // third + 1)
        return (n - 1) % 3 + 1     # rotating

    def max_watt_per_channel(self) -> float:
        return self.amp * self.voltage


# -- Standaardcatalogus (uit Patchbook 2026) --------------------------------

DEFAULT_CATALOG: dict[str, DistroType] = {
    d.key: d for d in [
        DistroType("12ch distro 63A", 12, 16, "rotating", multi=6, schuko=6,
                   aliases=["63a", "12ch 63", "distro 63"]),
        DistroType("LSC 24x 13A", 24, 13, "rotating", multi=10, schuko=12,
                   aliases=["lsc", "24x 13", "24x13"]),
        DistroType("SRS 32A", 9, 10, "rotating",
                   aliases=["srs", "srs 32"]),
        DistroType("32A RST", 6, 10, "rotating", schuko=6,
                   aliases=["rst", "32a rst"]),
        DistroType("24ch dimmer", 24, 10, "blocked", multi=10, schuko=12,
                   aliases=["24ch dim", "24 dimmer"]),
        DistroType("12ch dimmer", 12, 10, "rotating", multi=6, schuko=6,
                   aliases=["12ch dim", "12 dimmer"]),
        DistroType("12ch dim pack", 12, 10, "blocked", multi=2,
                   aliases=["dim pack", "dimpack"]),
    ]
}

# Terugval als een verdeler niet in de catalogus staat.
GENERIC = DistroType("Onbekende verdeler", channels=12, amp=16, phase_mode="rotating")


def match_type(circuit_name: str, catalog: dict[str, DistroType] | None = None) -> DistroType:
    """Zoek het verdelertype bij een circuitnaam (soepel, hoofdletterongevoelig)."""
    cat = catalog or DEFAULT_CATALOG
    name = (circuit_name or "").strip().lower()
    if not name:
        return GENERIC
    for d in cat.values():
        if d.key.lower() in name or name in d.key.lower():
            return d
        if any(a in name for a in d.aliases):
            return d
    return GENERIC


def load_catalog(path: str | Path | None) -> dict[str, DistroType]:
    """Laad een JSON-catalogus en vul de standaard aan/overschrijf hem.

    JSON-vorm: lijst van objecten met key/channels/amp/phase_mode/voltage/..."""
    cat = dict(DEFAULT_CATALOG)
    if not path:
        return cat
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for obj in data:
        d = DistroType(
            key=obj["key"], channels=int(obj["channels"]), amp=float(obj["amp"]),
            phase_mode=obj.get("phase_mode", "rotating"),
            voltage=int(obj.get("voltage", 230)),
            multi=int(obj.get("multi", 0)), schuko=int(obj.get("schuko", 0)),
            box_size=int(obj.get("box_size", 8)),
            aliases=[a.lower() for a in obj.get("aliases", [])],
        )
        cat[d.key] = d
    return cat
