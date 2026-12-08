"""Basistests: normalisatie, parsers en PDF/XML-generatie op de sample-data."""

import io
from pathlib import Path

from lightbook.model import Fixture, Lightbook
from lightbook.normalize import (
    parse_watt, parse_patch, split_absolute, manufacturer_from_gdtf,
    parse_voltage, parse_phase,
)
from lightbook.parsers import load
from lightbook.merge import merge_power
from lightbook.pdfbuild import build_body_pdf
from lightbook.ma3 import build_xml

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "sample_demo.csv"
DEMO_MVR = ROOT / "sample_demo.mvr"
DEMO_XLSX = ROOT / "sample_demo.xlsx"


def test_parse_watt():
    assert parse_watt("65 W") == 65.0
    assert parse_watt("1.2 kW") == 1200.0
    assert parse_watt("") == 0.0
    assert parse_watt("709W") == 709.0


def test_parse_patch():
    assert parse_patch("1.001") == (1, 1)
    assert parse_patch("2.373") == (2, 373)
    assert parse_patch("") == (None, None)


def test_split_absolute():
    assert split_absolute(1) == (1, 1)
    assert split_absolute(512) == (1, 512)
    assert split_absolute(513) == (2, 1)
    assert split_absolute(885) == (2, 373)


def test_manufacturer_from_gdtf():
    m, t = manufacturer_from_gdtf("CLF@CLF LEDWash RGBW [Bulb=LED].gdtf")
    assert m == "CLF"
    assert t == "CLF LEDWash RGBW"


def test_parse_voltage_phase():
    assert parse_voltage("AC208ND,208") == 208
    assert parse_voltage("AC230ND,230") == 230
    assert parse_voltage("") == 230
    assert parse_phase("L2") == 2
    assert parse_phase("B") == 2
    assert parse_phase("") is None


def _fx(watt, circuit="", phase=None):
    return Fixture(ftype="X", watt=watt, circuit=circuit, phase=phase,
                   universe=1, address=1)


def test_phase_balance_no_circuits():
    # Zonder circuits: per fixture balanceren -> netjes verdeeld over 3 fasen.
    lb = Lightbook(fixtures=[_fx(1000) for _ in range(9)])
    bal = lb.phase_balance()
    assert [b["fixtures"] for b in bal] == [3, 3, 3]
    assert lb.phase_imbalance() == 0.0
    assert not lb.has_circuits()


def test_phase_balance_keeps_circuits_whole():
    # Een circuit blijft op één fase; vaste fase blijft staan.
    lb = Lightbook(fixtures=[
        _fx(2000, "A", phase=1), _fx(500, "A", phase=1),
        _fx(1000, "B"), _fx(1000, "C"),
    ])
    assert lb.has_circuits()
    schema = {c["circuit"]: c for c in lb.circuit_schema()}
    assert schema["A"]["phase"] == 1          # vaste fase gerespecteerd
    assert schema["A"]["count"] == 2
    # B en C worden gebalanceerd op de lichtere fasen (niet L1)
    assert schema["B"]["phase"] in (2, 3)
    assert schema["C"]["phase"] in (2, 3)


def test_distro_phase_map():
    from lightbook.distros import DEFAULT_CATALOG, match_type
    d63 = DEFAULT_CATALOG["12ch distro 63A"]
    assert (d63.phase_of(1), d63.phase_of(2), d63.phase_of(3), d63.phase_of(4)) == (1, 2, 3, 1)
    dim = DEFAULT_CATALOG["24ch dimmer"]           # blocked in derden
    assert dim.phase_of(1) == 1 and dim.phase_of(9) == 2 and dim.phase_of(17) == 3
    assert match_type("12ch distro 63A").key == "12ch distro 63A"
    assert match_type("LSC iets").key == "LSC 24x 13A"


def test_rack_sheets_overload():
    from lightbook.normalize import parse_channel
    assert parse_channel("1.1") == 1 and parse_channel("A3.2") == 3 and parse_channel("7") == 7
    # 5x 771W op één 16A-kanaal (63A distro) -> overbelast
    fx = [Fixture(ftype="Bar", watt=771, circuit="12ch distro 63A", circuit_output="1.1")
          for _ in range(5)]
    fx.append(Fixture(ftype="Beam", watt=220, circuit="12ch distro 63A", circuit_output="2.1"))
    lb = Lightbook(fixtures=fx)
    assert lb.has_racks()
    rk = lb.rack_sheets()[0]
    ch1 = rk["channels"][0]
    assert ch1["channel"] == 1 and ch1["phase"] == 1 and ch1["overload"] is True
    ch2 = rk["channels"][1]
    assert ch2["phase"] == 2 and ch2["overload"] is False


def test_load_mvr():
    lb = load(DEMO_MVR)
    assert len(lb.fixtures) == 44
    assert lb.patched_count() == 44
    # Fabrikant komt uit de GDTF-spec, positie uit de Layer-naam
    assert all(f.manufacturer == "Generic" for f in lb.fixtures)
    assert len({f.position for f in lb.fixtures}) == 7


def test_merge_power_into_mvr():
    """Een MVR heeft geen wattage; dat komt uit de power-CSV."""
    lb = load(DEMO_MVR)
    assert lb.total_watt() == 0
    merge_power(lb, DEMO)
    assert lb.total_watt() == 14080


def test_build_pdf_and_xml():
    lb = load(DEMO)
    lb.project = "Test"
    pdf = build_body_pdf(lb)
    assert pdf[:4] == b"%PDF"
    xml = build_xml(lb)
    assert "<GMA3" in xml and 'DMXAddress="1.001"' in xml


def test_load_demo_csv():
    """De meegeleverde demoplot moet de hele keten doorkomen."""
    lb = load(DEMO)
    assert len(lb.fixtures) == 44
    assert lb.patched_count() == 44
    assert lb.total_watt() == 14080
    assert [u[0] for u in lb.universe_allocation()] == [1, 2, 3]
    assert len(lb.rack_sheets()) == 4
    assert build_body_pdf(lb)[:4] == b"%PDF"
    assert "<GMA3" in build_xml(lb)


def test_load_xlsx_matches_csv():
    """De Excel-lezer moet exact hetzelfde opleveren als de CSV-lezer."""
    csv_lb, xlsx_lb = load(DEMO), load(DEMO_XLSX)
    assert len(xlsx_lb.fixtures) == len(csv_lb.fixtures)
    assert xlsx_lb.total_watt() == csv_lb.total_watt()
    # tekstcellen moeten tekst blijven: "1.100" mag geen float 1.1 worden
    assert [(f.universe, f.address) for f in xlsx_lb.fixtures] ==            [(f.universe, f.address) for f in csv_lb.fixtures]
    assert [f.circuit for f in xlsx_lb.fixtures] == [f.circuit for f in csv_lb.fixtures]
