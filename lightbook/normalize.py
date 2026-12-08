"""Hulpfuncties om ruwe waarden om te zetten naar het datamodel."""

from __future__ import annotations

import re


def parse_watt(value) -> float:
    """'65 W', '709W', '1.2 kW', '' -> float watt."""
    if value is None:
        return 0.0
    s = str(value).strip().lower().replace(",", ".")
    if not s:
        return 0.0
    m = re.search(r"([\d.]+)\s*(k?w)?", s)
    if not m:
        return 0.0
    try:
        num = float(m.group(1))
    except ValueError:
        return 0.0
    if m.group(2) == "kw":
        num *= 1000
    return num


def parse_int(value) -> int | None:
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    m = re.search(r"-?\d+", s.replace(".0", ""))
    return int(m.group(0)) if m else None


def parse_patch(value) -> tuple[int | None, int | None]:
    """WYG-patchnotatie -> (universe, address).

    Accepteert '1.001', '1/001', '1-1', '2.373' en kaal adres '885'
    (dat laatste alleen als absoluut, zie split_absolute)."""
    if value is None:
        return None, None
    s = str(value).strip()
    if not s:
        return None, None
    m = re.match(r"(\d+)\s*[.\-/]\s*(\d+)", s)
    if m:
        return int(m.group(1)), int(m.group(2))
    if s.isdigit():
        # Kaal getal: behandel als absoluut DMX-adres (1-based).
        return split_absolute(int(s))
    return None, None


def split_absolute(absolute: int, universe_size: int = 512) -> tuple[int, int]:
    """Absoluut DMX-adres (1-based, zoals MVR) -> (universe, address)."""
    absolute = max(1, absolute)
    universe = (absolute - 1) // universe_size + 1
    address = (absolute - 1) % universe_size + 1
    return universe, address


def manufacturer_from_gdtf(spec: str) -> tuple[str, str]:
    """'CLF@CLF LEDWash RGBW [Bulb=LED].gdtf' -> ('CLF', 'CLF LEDWash RGBW').

    Modus-/lensvarianten tussen [] worden uit de typenaam gehaald."""
    name = spec.rsplit(".gdtf", 1)[0]
    if "@" in name:
        manuf, rest = name.split("@", 1)
    else:
        manuf, rest = "", name
    rest = re.sub(r"\s*\[[^\]]*\]", "", rest).strip()
    return manuf.strip(), rest


def parse_voltage(value, default: int = 230) -> int:
    """'AC208ND,208', '230V', '120' -> spanning in volt.

    Neemt het laatste getal in de string (WYG zet de spanning achteraan)."""
    if value is None:
        return default
    nums = re.findall(r"\d+", str(value))
    if not nums:
        return default
    v = int(nums[-1])
    return v if v >= 90 else default   # negeer kleine getallen (bv. modusnummers)


def parse_phase(value) -> int | None:
    """'L1', 'L2', 'fase 3', 'A/B/C', 'R/S/T' -> 1/2/3, anders None."""
    if value is None:
        return None
    s = str(value).strip().upper()
    if not s:
        return None
    m = re.search(r"L\s*([123])", s) or re.search(r"FASE\s*([123])", s)
    if m:
        return int(m.group(1))
    letters = {"A": 1, "B": 2, "C": 3, "R": 1, "S": 2, "T": 3}
    if s in letters:
        return letters[s]
    m = re.fullmatch(r"([123])", s)
    if m:
        return int(m.group(1))
    return None


def parse_channel(circuit_output) -> int | None:
    """Kanaalnummer uit een Circuit#/output-notatie.

    '1.1'->1, '12.4'->12, 'A3.2'->3, 'B1'->1, '7'->7, '' -> None."""
    if circuit_output is None:
        return None
    s = str(circuit_output).strip()
    if not s:
        return None
    token = s.split(".")[0]          # deel vóór de output-punt = kanaal
    nums = re.findall(r"\d+", token)
    return int(nums[-1]) if nums else None


def clean(value) -> str:
    return "" if value is None else str(value).strip()
