"""MVR-parser (GDTF My Virtual Rig).

Een .mvr is een zip met GeneralSceneDescription.xml. Fixtures staan onder Layers;
de Layer-naam gebruiken we als positie. Adressen zijn absoluut (1-based)."""

from __future__ import annotations

import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from ..model import Fixture, Lightbook
from ..normalize import split_absolute, manufacturer_from_gdtf, clean


def _fixture_from_elem(elem: ET.Element, layer_name: str) -> Fixture:
    spec = clean(elem.findtext("GDTFSpec"))
    manuf, ftype = manufacturer_from_gdtf(spec) if spec else ("", clean(elem.get("name")))
    if not ftype:
        ftype = clean(elem.get("name"))

    mode = clean(elem.findtext("GDTFMode"))
    if mode.lower() == "none":
        mode = ""

    universe = address = None
    addr_elem = elem.find("./Addresses/Address")
    if addr_elem is not None and clean(addr_elem.text):
        try:
            universe, address = split_absolute(int(clean(addr_elem.text)))
        except ValueError:
            pass

    return Fixture(
        fix_id=clean(elem.findtext("FixtureID")),
        channel=clean(elem.findtext("UnitNumber")),
        manufacturer=manuf,
        ftype=ftype,
        mode=mode,
        universe=universe,
        address=address,
        position=layer_name,
    )


def parse_mvr(path: str | Path) -> Lightbook:
    p = Path(path)
    lb = Lightbook(source=p.name)

    with zipfile.ZipFile(p) as z:
        xml_names = [n for n in z.namelist() if n.lower().endswith(".xml")]
        if not xml_names:
            lb.warnings.append("Geen GeneralSceneDescription.xml in de MVR.")
            return lb
        data = z.read(xml_names[0])

    root = ET.fromstring(data)

    # Loop over alle Layers; pak per Layer de Fixtures eronder.
    layers = root.findall(".//Layer")
    seen = 0
    for layer in layers:
        layer_name = clean(layer.get("name"))
        for fx in layer.findall(".//Fixture"):
            lb.fixtures.append(_fixture_from_elem(fx, layer_name))
            seen += 1

    # Fixtures zonder Layer (los in de scene) alsnog meenemen.
    all_fx = root.findall(".//Fixture")
    if len(all_fx) > seen:
        in_layers = {id(fx) for layer in layers for fx in layer.findall(".//Fixture")}
        for fx in all_fx:
            if id(fx) not in in_layers:
                lb.fixtures.append(_fixture_from_elem(fx, ""))

    if not lb.fixtures:
        lb.warnings.append("Geen fixtures in de MVR gevonden.")
    lb.warnings.append(
        "MVR bevat geen wattage-info; power-totalen zijn 0 tenzij je een "
        "power-CSV meegeeft (--power)."
    )
    return lb
