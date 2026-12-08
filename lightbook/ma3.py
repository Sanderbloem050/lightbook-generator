"""Export naar een grandMA3-patch-XML (GMA3).

Let op: dit is een patch-startpunt. grandMA3 koppelt fixtures aan FixtureTypes
(GDTF). Deze export levert per fixture de FID, naam en DMX-adres in
'universe.address'-notatie, gegroepeerd per type. Bij import in MA3 wijs je de
juiste GDTF-fixturetype toe waar nodig; adressen en FID's staan dan al klaar.
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape

from .model import Lightbook

DATA_VERSION = "1.9.0.0"


def _attr(value: str) -> str:
    return escape(str(value), {'"': "&quot;"})


def build_xml(lb: Lightbook) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>']
    lines.append(f'<GMA3 DataVersion="{DATA_VERSION}">')
    lines.append(f'    <Patch Name="{_attr(lb.project)}">')

    # Groepeer per fixturetype voor overzicht.
    by_type: dict[str, list] = {}
    for f in lb.fixtures:
        by_type.setdefault(f.ftype or "Onbekend", []).append(f)

    for ftype in sorted(by_type):
        fixtures = by_type[ftype]
        lines.append(f'        <FixtureType Name="{_attr(ftype)}">')
        for f in sorted(fixtures, key=lambda x: (x.universe or 999, x.address or 9999)):
            fid = f.fix_id or ""
            name = f"{ftype} {fid}".strip()
            attrs = [f'FID="{_attr(fid)}"', f'Name="{_attr(name)}"']
            if f.patch:
                attrs.append(f'DMXAddress="{_attr(f.patch)}"')
            if f.mode:
                attrs.append(f'Mode="{_attr(f.mode)}"')
            if f.footprint:
                attrs.append(f'Footprint="{f.footprint}"')
            if f.watt:
                attrs.append(f'Power="{int(round(f.watt))}"')
            if f.position:
                attrs.append(f'Layer="{_attr(f.position)}"')
            lines.append("            <Fixture " + " ".join(attrs) + " />")
        lines.append("        </FixtureType>")

    lines.append("    </Patch>")
    lines.append("</GMA3>")
    return "\n".join(lines) + "\n"


def export(lb: Lightbook, out_path: str | Path) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_xml(lb), encoding="utf-8")
    return out
