"""Command line interface voor Lightbook."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .parsers import load
from .merge import merge_power
from .pdfbuild import build as build_pdf
from .ma3 import export as export_ma3


def _apply_meta(lb, args):
    if args.project:
        lb.project = args.project
    if args.version:
        lb.version = args.version
    if args.author:
        lb.author = args.author


def cmd_generate(args) -> int:
    src = Path(args.source)
    if not src.exists():
        print(f"Bron niet gevonden: {src}", file=sys.stderr)
        return 2

    lb = load(src)
    _apply_meta(lb, args)

    if args.power:
        merge_power(lb, args.power)

    out = Path(args.output) if args.output else src.with_suffix("").with_name(
        f"{src.stem}_Lightbook.pdf")

    catalog = None
    if getattr(args, "distros", None):
        from .distros import load_catalog
        catalog = load_catalog(args.distros)

    plots = list(args.plots or [])
    logos = list(args.logo or [])
    build_pdf(lb, out, plots=plots, logos=logos, pagesize=args.pagesize, catalog=catalog)
    print(f"[OK] Lightbook  -> {out}  ({len(lb.fixtures)} fixtures)")

    if args.ma3:
        xml_out = out.with_suffix(".ma3.xml")
        export_ma3(lb, xml_out)
        print(f"[OK] grandMA3   -> {xml_out}")

    for w in lb.warnings:
        print(f"[!]  {w}", file=sys.stderr)
    return 0


def cmd_inspect(args) -> int:
    src = Path(args.source)
    if not src.exists():
        print(f"Bron niet gevonden: {src}", file=sys.stderr)
        return 2
    lb = load(src)
    _apply_meta(lb, args)
    print(f"Bron: {lb.source}")
    print(f"Fixtures: {len(lb.fixtures)}  | gepatcht: {lb.patched_count()}"
          f"  | totaal: {round(lb.total_watt())} W")
    print("\nTypes:")
    for t, n, w in lb.type_totals():
        print(f"  {n:3d} x {t:30s} {round(w):>6} W")
    print("\nUniverses:")
    for u, n, lo, hi in lb.universe_allocation():
        print(f"  U{u}: {n} fixtures, adres {lo}-{hi}")
    print("\nFase-balans (auto tenzij toegewezen):")
    for row in lb.phase_balance():
        print(f"  L{row['phase']}: {row['circuits']:2d} circuits, "
              f"{row['fixtures']:3d} fix, {round(row['watt']):>6} W, "
              f"{row['current']:5.1f} A")
    print(f"  onbalans: {lb.phase_imbalance():.1f} A")
    if lb.has_circuits():
        print("\nCircuit-schema:")
        for c in lb.circuit_schema():
            ph = f"L{c['phase']}" if c["phase"] else "-"
            print(f"  {c['circuit']:20s} {ph}  {c['count']:3d} fix  "
                  f"{round(c['watt']):>6} W  {c['current']:5.1f} A")
    else:
        print("\n(Geen handmatige circuits — draai 'lightbook circuits' voor een sjabloon.)")
    for wmsg in lb.warnings:
        print(f"[!] {wmsg}", file=sys.stderr)
    return 0


def cmd_circuits(args) -> int:
    """Schrijf een invulsjabloon weg om handmatig circuits/fasen toe te wijzen."""
    import csv

    src = Path(args.source)
    if not src.exists():
        print(f"Bron niet gevonden: {src}", file=sys.stderr)
        return 2
    lb = load(src)
    out = Path(args.output) if args.output else src.with_name(f"{src.stem}_circuits.csv")
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["Spot", "Type", "Patch", "Wattage", "Circuit", "Output", "Phase"])
        for f in sorted(lb.fixtures, key=lambda x: (x.universe or 999, x.address or 9999)):
            w.writerow([f.fix_id, f.ftype, f.patch,
                        f"{int(round(f.watt))} W" if f.watt else "",
                        f.circuit, f.circuit_output, f.phase or ""])
    print(f"[OK] Circuit-sjabloon -> {out}")
    print("Vul 'Circuit' (verdelernaam, bv. '12ch distro 63A') en 'Output' "
          "(kanaal/uitgang, bv. 1.1) in — dan krijg je rack-sheets. 'Phase' is "
          "optioneel voor de fasebalans. Terug met:  lightbook generate <bron> "
          f"--power {out.name} --ma3")
    return 0


def cmd_web(args) -> int:
    from .web.app import run
    run(host=args.host, port=args.port, debug=args.debug,
        open_browser=not args.no_open)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="lightbook",
        description="Genereer een Lightbook-PDF + grandMA3 patch-XML uit "
                    "WYSIWYG (CSV/XLS) of MVR.")
    p.add_argument("--version", action="version", version=f"lightbook {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def add_meta(sp):
        sp.add_argument("--project", help="Projectnaam op het voorblad")
        sp.add_argument("--author", help="Auteur")
        sp.add_argument("-V", "--set-version", dest="version",
                        help="Versielabel op het voorblad")

    g = sub.add_parser("generate", help="Bouw de Lightbook-PDF")
    g.add_argument("source", help="Bronbestand (.csv/.xls/.xlsx/.mvr)")
    g.add_argument("plots", nargs="*", help="Optionele CAD-plot-PDF's om achteraan te voegen")
    g.add_argument("-o", "--output", help="Uitvoer-PDF (standaard <bron>_Lightbook.pdf)")
    g.add_argument("--power", help="Extra bron met wattage/circuit/fase om te mergen (CSV/XLS)")
    g.add_argument("--logo", action="append", help="Logo voor op het voorblad (herhaalbaar)")
    g.add_argument("--pagesize", choices=["a3", "a4"], default="a3",
                   help="Paginaformaat, liggend (standaard a3)")
    g.add_argument("--distros", help="JSON met eigen verdeler-catalogus (rack-sheets)")
    g.add_argument("--ma3", action="store_true", help="Ook grandMA3 patch-XML exporteren")
    add_meta(g)
    g.set_defaults(func=cmd_generate)

    i = sub.add_parser("inspect", help="Toon een samenvatting zonder PDF te maken")
    i.add_argument("source", help="Bronbestand (.csv/.xls/.xlsx/.mvr)")
    add_meta(i)
    i.set_defaults(func=cmd_inspect)

    c = sub.add_parser("circuits", help="Schrijf een circuit-invulsjabloon (CSV)")
    c.add_argument("source", help="Bronbestand (.csv/.xls/.xlsx/.mvr)")
    c.add_argument("-o", "--output", help="Uitvoer-CSV (standaard <bron>_circuits.csv)")
    c.set_defaults(func=cmd_circuits)

    w = sub.add_parser("web", help="Start de web-UI (drag-and-drop)")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=8770)
    w.add_argument("--debug", action="store_true")
    w.add_argument("--no-open", action="store_true", help="Browser niet automatisch openen")
    w.set_defaults(func=cmd_web)

    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
