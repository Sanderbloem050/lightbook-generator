"""Datamodel voor de Lightbook. Alle parsers normaliseren naar deze structuur."""

from __future__ import annotations

from dataclasses import dataclass, field
from collections import defaultdict

import re

NOT_ASSIGNED = "(niet toegewezen)"
NOMINAL_VOLTAGE = 230   # fase-spanning L-N voor stroomberekening op de verdeler


def _circuit_sort_key(name: str):
    """Natuurlijke sortering; niet-toegewezen circuits achteraan."""
    if name == NOT_ASSIGNED:
        return (2, "")
    # Getallen opvullen zodat lexicale sortering = natuurlijke sortering.
    key = re.sub(r"\d+", lambda m: m.group().zfill(6), name.lower())
    return (0, key)


@dataclass
class Fixture:
    """Eén armatuur, genormaliseerd los van het bronformaat."""

    fix_id: str = ""          # Fixture ID (WYG 'Spot' / MVR FixtureID)
    channel: str = ""         # Console control channel (kan leeg zijn)
    manufacturer: str = ""    # Fabrikant (uit GDTF-spec of type-tabel)
    ftype: str = ""           # Type / model, bv. "CLF LEDWash RGBW"
    mode: str = ""            # GDTF-mode / modusnaam
    universe: int | None = None
    address: int | None = None
    footprint: int | None = None   # aantal DMX-kanalen
    watt: float = 0.0
    position: str = ""        # Layer / positie, bv. "08. Led 2:"
    circuit: str = ""         # Circuit name = verdeler/multi-instantie, leeg = geen
    circuit_output: str = ""  # Circuit # = uitgang/kanaal op die verdeler
    power_channel: str = ""   # PowerCh A/B/C/Schuko indien bekend
    phase: int | None = None  # Vaste fase 1/2/3 indien bekend
    voltage: int = 230        # Spanning in volt (uit Circuit Type)
    x: str = ""
    y: str = ""
    z: str = ""

    @property
    def current(self) -> float:
        """Stroom in ampère bij de eigen spanning."""
        if not self.voltage:
            return 0.0
        return self.watt / self.voltage

    @property
    def patch(self) -> str:
        """Patchnotatie 'universe.address', bv. '1.001'. Leeg als onbekend."""
        if self.universe is None or self.address is None:
            return ""
        return f"{self.universe}.{self.address:03d}"

    @property
    def power_key(self) -> str:
        """Groeperingssleutel voor het power/circuit-schema.

        Alleen een handmatig toegewezen circuit telt; geen terugval op positie."""
        return self.circuit or self.power_channel or NOT_ASSIGNED


@dataclass
class Lightbook:
    """De volledige dataset plus projectmetadata."""

    fixtures: list[Fixture] = field(default_factory=list)
    project: str = "Lightbook"
    version: str = ""
    author: str = ""
    source: str = ""          # herkomst-bestandsnaam
    warnings: list[str] = field(default_factory=list)

    # -- Afgeleide overzichten --------------------------------------------

    def type_totals(self) -> list[tuple[str, int, float]]:
        """(type, aantal, totaal watt) gesorteerd op aantal aflopend."""
        counts: dict[str, int] = defaultdict(int)
        watts: dict[str, float] = defaultdict(float)
        for f in self.fixtures:
            counts[f.ftype] += 1
            watts[f.ftype] += f.watt
        rows = [(t, counts[t], watts[t]) for t in counts]
        rows.sort(key=lambda r: (-r[1], r[0].lower()))
        return rows

    def universe_allocation(self) -> list[tuple[int, int, int, int]]:
        """(universe, aantal, min_adres, max_adres) gesorteerd op universe."""
        by_u: dict[int, list[int]] = defaultdict(list)
        for f in self.fixtures:
            if f.universe is None or f.address is None:
                continue
            hi = f.address + (f.footprint - 1 if f.footprint else 0)
            by_u[f.universe].append(f.address)
            by_u[f.universe].append(hi)
        rows = []
        counts: dict[int, int] = defaultdict(int)
        for f in self.fixtures:
            if f.universe is not None and f.address is not None:
                counts[f.universe] += 1
        for u in sorted(by_u):
            rows.append((u, counts[u], min(by_u[u]), max(by_u[u])))
        return rows

    def has_circuits(self) -> bool:
        """True als er minstens één fixture handmatig aan een circuit hangt."""
        return any(f.power_key != NOT_ASSIGNED for f in self.fixtures)

    def has_racks(self) -> bool:
        """True als er fixtures aan een verdeler (Circuit name) hangen."""
        return any(f.circuit for f in self.fixtures)

    def rack_sheets(self, catalog=None) -> list[dict]:
        """Per verdeler-instantie een rack-schema: kanalen, fase, belasting, amp.

        Groepeert op Circuit name (verdeler), koppelt het verdelertype uit de
        catalogus en verdeelt de fixtures over de kanalen via Circuit #."""
        from .distros import match_type
        from .normalize import parse_channel

        instances: dict[str, list[Fixture]] = defaultdict(list)
        for f in self.fixtures:
            if f.circuit:
                instances[f.circuit].append(f)

        out = []
        for name in sorted(instances, key=_circuit_sort_key):
            rows = instances[name]
            dtype = match_type(name, catalog)
            chans: dict[int, list[Fixture]] = defaultdict(list)
            for f in rows:
                chans[parse_channel(f.circuit_output) or 0].append(f)

            phase_watt = {1: 0.0, 2: 0.0, 3: 0.0}
            channels = []
            for ch in sorted(chans):
                cf = chans[ch]
                watt = sum(x.watt for x in cf)
                phase = dtype.phase_of(ch) if ch else None
                if phase:
                    phase_watt[phase] += watt
                cur = watt / dtype.voltage
                channels.append({
                    "channel": ch, "phase": phase, "fixtures": cf,
                    "watt": watt, "current": cur, "amp": dtype.amp,
                    "load": (cur / dtype.amp) if dtype.amp else 0.0,
                    "overload": dtype.amp > 0 and cur > dtype.amp,
                })
            out.append({
                "name": name, "type": dtype, "channels": channels,
                "phase_watt": phase_watt,
                "phase_current": {p: phase_watt[p] / dtype.voltage for p in (1, 2, 3)},
                "total_watt": sum(c["watt"] for c in channels),
                "any_overload": any(c["overload"] for c in channels),
            })
        return out

    def circuit_schema(self) -> list[dict]:
        """Per circuit: fase, spanning, fixtures, watt, stroom. Gesorteerd."""
        groups: dict[str, list[Fixture]] = defaultdict(list)
        for f in self.fixtures:
            groups[f.power_key].append(f)

        _, phase_map = self._balance_units()
        out = []
        for circuit in sorted(groups, key=_circuit_sort_key):
            rows = groups[circuit]
            watt = sum(f.watt for f in rows)
            volts = sorted({f.voltage for f in rows})
            out.append({
                "circuit": circuit,
                "phase": phase_map.get(circuit),
                "voltage": volts[0] if len(volts) == 1 else None,
                "voltages": volts,
                "fixtures": rows,
                "count": len(rows),
                "watt": watt,
                "current": watt / NOMINAL_VOLTAGE,
            })
        return out

    def _fixture_phase(self, f: "Fixture", catalog=None) -> int | None:
        """Echte fase van een fixture: vast, of via verdeler-uitgang-rotatie."""
        from .distros import match_type
        from .normalize import parse_channel
        if f.phase in (1, 2, 3):
            return f.phase
        if f.circuit:
            ch = parse_channel(f.circuit_output)
            if ch:
                return match_type(f.circuit, catalog).phase_of(ch)
        return None

    def phase_balance(self, catalog=None) -> list[dict]:
        """Per fase 1/2/3: circuits, fixtures, watt en stroom (A @ 230V).

        De fase van elke fixture komt uit de verdeler-uitgang (roterend/geblokt)
        of een vaste Phase; fixtures zonder bekende fase worden gebalanceerd."""
        watt = {1: 0.0, 2: 0.0, 3: 0.0}
        fix = {1: 0, 2: 0, 3: 0}
        circuits = {1: set(), 2: set(), 3: set()}
        floating = []
        for f in self.fixtures:
            p = self._fixture_phase(f, catalog)
            if p:
                watt[p] += f.watt
                fix[p] += 1
                if f.circuit:
                    circuits[p].add(f.circuit)
            else:
                floating.append(f)
        # Resterende fixtures zonder bekende fase greedy balanceren.
        for f in sorted(floating, key=lambda x: -x.watt):
            p = min(watt, key=watt.get)
            watt[p] += f.watt
            fix[p] += 1
        return [{
            "phase": p,
            "circuits": len(circuits[p]),
            "fixtures": fix[p],
            "watt": watt[p],
            "current": watt[p] / NOMINAL_VOLTAGE,
        } for p in (1, 2, 3)]

    def phase_imbalance(self, catalog=None) -> float:
        """Verschil (A) tussen de zwaarst en lichtst belaste fase."""
        cur = [p["current"] for p in self.phase_balance(catalog)]
        return max(cur) - min(cur) if cur else 0.0

    def _balance_units(self):
        """Verdeel de last over L1/L2/L3.

        Een toegewezen circuit blijft één geheel op één fase (je splitst een
        verdeler niet). Fixtures zonder circuit worden per stuk gebalanceerd.
        Vaste fasen (kolom Phase) blijven staan; de rest wordt greedy verdeeld.

        Returns (units, circuit_phase_map). Elke unit: {circuit, fixtures, watt, phase}."""
        groups: dict[str, list[Fixture]] = defaultdict(list)
        for f in self.fixtures:
            groups[f.power_key].append(f)

        raw_units = []
        for circuit, rows in groups.items():
            if circuit == NOT_ASSIGNED:
                for f in rows:   # los balanceren per fixture
                    raw_units.append({"circuit": circuit, "fixtures": [f],
                                      "watt": f.watt, "phase": f.phase})
            else:
                phases = {f.phase for f in rows if f.phase in (1, 2, 3)}
                fixed = next(iter(phases)) if len(phases) == 1 else None
                raw_units.append({"circuit": circuit, "fixtures": rows,
                                  "watt": sum(f.watt for f in rows), "phase": fixed})

        load = {1: 0.0, 2: 0.0, 3: 0.0}
        for u in raw_units:
            if u["phase"] in (1, 2, 3):
                load[u["phase"]] += u["watt"]
        # Zwaarste eenheden eerst naar de lichtst belaste fase.
        for u in sorted((x for x in raw_units if x["phase"] not in (1, 2, 3)),
                        key=lambda x: -x["watt"]):
            p = min(load, key=load.get)
            u["phase"] = p
            load[p] += u["watt"]

        # Circuit -> fase (alleen voor echte circuits; NOT_ASSIGNED is verdeeld)
        circuit_phase: dict[str, int] = {}
        for u in raw_units:
            if u["circuit"] != NOT_ASSIGNED:
                circuit_phase[u["circuit"]] = u["phase"]
        return raw_units, circuit_phase

    def total_watt(self) -> float:
        return sum(f.watt for f in self.fixtures)

    def patched_count(self) -> int:
        return sum(1 for f in self.fixtures if f.universe is not None)
