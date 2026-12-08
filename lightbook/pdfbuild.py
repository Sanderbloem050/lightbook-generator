"""Bouwt de Lightbook-PDF met reportlab en voegt optioneel CAD-plots toe."""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A3, A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak, Image,
)
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.utils import ImageReader

from .model import Lightbook

PAGES = {"a3": landscape(A3), "a4": landscape(A4)}
MARGIN = 15 * mm
INK = colors.HexColor("#1a1a1a")


def _avail(page) -> float:
    """Bruikbare breedte binnen de marges."""
    return page[0] - 2 * MARGIN


def _scale(widths_mm, avail) -> list:
    """Schaal een lijst kolombreedtes (mm) proportioneel naar de paginabreedte."""
    total = sum(widths_mm) * mm
    factor = avail / total
    return [w * mm * factor for w in widths_mm]
ACCENT = colors.HexColor("#c0202a")        # rood (koppen, accenten)
ACCENT_DK = colors.HexColor("#8f1620")     # donkerder rood voor totaalrijen
LIGHT = colors.HexColor("#fcecec")         # lichtroze rijband
GRID = colors.HexColor("#e2c9cb")
SUBTOTAL_BG = colors.HexColor("#f6d9db")


def _styles():
    ss = getSampleStyleSheet()
    ss.add(ParagraphStyle("LBTitle", parent=ss["Title"], fontSize=30,
                          textColor=INK, spaceAfter=6, leading=34))
    ss.add(ParagraphStyle("LBSub", parent=ss["Normal"], fontSize=14,
                          textColor=ACCENT, alignment=TA_CENTER, spaceAfter=2))
    ss.add(ParagraphStyle("LBMeta", parent=ss["Normal"], fontSize=11,
                          textColor=INK, alignment=TA_CENTER, leading=16))
    ss.add(ParagraphStyle("LBH2", parent=ss["Heading2"], fontSize=15,
                          textColor=INK, spaceBefore=4, spaceAfter=8))
    ss.add(ParagraphStyle("LBCell", parent=ss["Normal"], fontSize=8, leading=9))
    ss.add(ParagraphStyle("LBWarn", parent=ss["Normal"], fontSize=8,
                          textColor=colors.HexColor("#b7791f")))
    return ss


def _fmt_watt(w: float) -> str:
    if w >= 1000:
        return f"{w/1000:.2f} kW".replace(".", ",")
    return f"{int(round(w))} W"


def _table_style(header_span=None):
    return TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ])


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(colors.HexColor("#888888"))
    w = doc.pagesize[0]
    canvas.drawString(15 * mm, 8 * mm, doc._lb_title)
    canvas.drawRightString(w - 15 * mm, 8 * mm, f"Pagina {doc.page}")
    canvas.restoreState()


def _logo_row(logos, max_h=26 * mm, max_w=70 * mm):
    """Rij met logo's, elk geschaald op hoogte met behoud van aspect."""
    imgs = []
    for path in logos or []:
        p = Path(path)
        if not p.exists():
            continue
        try:
            iw, ih = ImageReader(str(p)).getSize()
        except Exception:  # noqa: BLE001
            continue
        if not ih:
            continue
        w = max_h * iw / ih
        if w > max_w:
            w = max_w
            h = max_w * ih / iw
        else:
            h = max_h
        imgs.append(Image(str(p), width=w, height=h))
    if not imgs:
        return None
    tbl = Table([imgs], colWidths=[None] * len(imgs), hAlign="CENTER")
    tbl.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
    ]))
    return tbl


def _cover(lb: Lightbook, ss, logos=None) -> list:
    logo_row = _logo_row(logos)
    el = [Spacer(1, 32 * mm if logo_row else 55 * mm)]
    if logo_row:
        el += [logo_row, Spacer(1, 16 * mm)]
    el.append(Paragraph(lb.project, ss["LBTitle"]))
    el.append(Paragraph("LIGHTBOOK", ss["LBSub"]))
    el.append(Spacer(1, 14 * mm))
    meta = []
    if lb.version:
        meta.append(f"Versie {lb.version}")
    if lb.author:
        meta.append(f"Auteur: {lb.author}")
    meta.append(date.today().strftime("%d-%m-%Y"))
    meta.append(f"{len(lb.fixtures)} fixtures  ·  {_fmt_watt(lb.total_watt())} totaal")
    if lb.source:
        meta.append(f"Bron: {lb.source}")
    el.append(Paragraph("<br/>".join(meta), ss["LBMeta"]))
    el.append(PageBreak())
    return el


def _summary(lb: Lightbook, ss) -> list:
    el = [Paragraph("Systeem-samenvatting", ss["LBH2"])]

    # Fixture-totalen
    data = [["Type", "Aantal", "Watt/st (gem.)", "Totaal watt"]]
    for t, n, w in lb.type_totals():
        avg = _fmt_watt(w / n) if n else "-"
        data.append([t, str(n), avg, _fmt_watt(w)])
    data.append(["TOTAAL", str(len(lb.fixtures)), "", _fmt_watt(lb.total_watt())])
    tbl = Table(data, colWidths=[95 * mm, 25 * mm, 35 * mm, 35 * mm])
    st = _table_style()
    st.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    st.add("BACKGROUND", (0, -1), (-1, -1), SUBTOTAL_BG)
    tbl.setStyle(st)
    el += [Paragraph("Fixture-totalen", ss["LBCell"]), Spacer(1, 2 * mm), tbl, Spacer(1, 6 * mm)]

    # Universe-allocatie + power per circuit naast elkaar (twee tabellen onder elkaar)
    udata = [["Universe", "Fixtures", "Adresbereik"]]
    for u, n, lo, hi in lb.universe_allocation():
        udata.append([f"Universe {u}", str(n), f"{lo} – {hi}"])
    utbl = Table(udata, colWidths=[45 * mm, 30 * mm, 45 * mm])
    utbl.setStyle(_table_style())
    el += [Paragraph("Universe-allocatie", ss["LBCell"]), Spacer(1, 2 * mm), utbl, Spacer(1, 6 * mm)]

    # Fase-balans (L1/L2/L3) op de samenvattingspagina.
    pb = lb.phase_balance()
    pdata = [["Fase", "Circuits", "Fixtures", "Belasting", "Stroom @230V"]]
    for row in pb:
        pdata.append([f"L{row['phase']}", str(row["circuits"]), str(row["fixtures"]),
                      _fmt_watt(row["watt"]), f"{row['current']:.1f} A"])
    pdata.append(["TOTAAL", "", str(len(lb.fixtures)),
                  _fmt_watt(lb.total_watt()),
                  f"{lb.total_watt()/230:.1f} A"])
    ptbl = Table(pdata, colWidths=[30 * mm, 30 * mm, 30 * mm, 35 * mm, 35 * mm])
    st = _table_style()
    st.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    st.add("BACKGROUND", (0, -1), (-1, -1), SUBTOTAL_BG)
    ptbl.setStyle(st)
    imb = lb.phase_imbalance()
    lbl = f"Fase-balans (onbalans {imb:.1f} A tussen zwaarste en lichtste fase)"
    el += [Paragraph(lbl, ss["LBCell"]), Spacer(1, 2 * mm), ptbl]
    if not lb.has_circuits():
        el += [Spacer(1, 2 * mm), Paragraph(
            "Fasen automatisch gebalanceerd — nog geen handmatige circuits "
            "toegewezen. Gebruik <b>lightbook circuits</b> voor een invulsjabloon.",
            ss["LBWarn"])]

    if lb.warnings:
        el.append(Spacer(1, 6 * mm))
        for w in lb.warnings:
            el.append(Paragraph("⚠ " + w, ss["LBWarn"]))
    el.append(PageBreak())
    return el


def _patch_list(lb: Lightbook, ss, avail) -> list:
    el = [Paragraph("Patch List", ss["LBH2"])]
    head = ["ID FIX", "ID CHAN", "Manufacturer", "Type", "Mode",
            "Patch", "Ch", "W", "Positie", "Circuit"]
    data = [head]
    fixtures = sorted(
        lb.fixtures,
        key=lambda f: (f.universe or 999, f.address or 9999, f.fix_id),
    )
    for f in fixtures:
        data.append([
            f.fix_id, f.channel, f.manufacturer,
            Paragraph(f.ftype, ss["LBCell"]), f.mode,
            f.patch, str(f.footprint or ""),
            _fmt_watt(f.watt) if f.watt else "",
            Paragraph(f.position, ss["LBCell"]),
            Paragraph(f.power_key, ss["LBCell"]),
        ])
    widths = [16, 16, 34, 44, 18, 18, 10, 16, 40, 40]
    tbl = Table(data, colWidths=_scale(widths, avail), repeatRows=1)
    tbl.setStyle(_table_style())
    el += [tbl, PageBreak()]
    return el


def _recommend_cee(peak_a: float) -> str:
    """Kleinste standaard 3-fase CEE-aansluiting die de piekfase aankan."""
    for amp in (16, 32, 63, 125):
        if peak_a <= amp * 0.9:   # 10% marge
            return f"3-fase {amp}A CEE"
    return "meerdere voedingen / >125A"


def _power_schema(lb: Lightbook, ss, avail) -> list:
    el = [Paragraph("Power / Circuit-schema", ss["LBH2"])]

    # -- Fase-balans met CEE-advies --
    pb = lb.phase_balance()
    peak = max((p["current"] for p in pb), default=0.0)
    data = [["Fase", "Circuits", "Fixtures", "Belasting", "Stroom @230V"]]
    for row in pb:
        data.append([f"L{row['phase']}", str(row["circuits"]), str(row["fixtures"]),
                     _fmt_watt(row["watt"]), f"{row['current']:.1f} A"])
    data.append(["TOTAAL", "", "", _fmt_watt(lb.total_watt()),
                 f"{lb.total_watt()/230:.1f} A"])
    tbl = Table(data, colWidths=_scale([28, 28, 28, 34, 34], avail * 0.55))
    st = _table_style()
    st.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    st.add("BACKGROUND", (0, -1), (-1, -1), SUBTOTAL_BG)
    tbl.setStyle(st)
    el += [tbl, Spacer(1, 3 * mm)]
    el.append(Paragraph(
        f"Piekfase {peak:.1f} A · onbalans {lb.phase_imbalance():.1f} A · "
        f"advies aansluiting: <b>{_recommend_cee(peak)}</b>", ss["LBCell"]))
    el.append(Spacer(1, 7 * mm))

    if lb.has_racks():
        el.append(Paragraph(
            "De fasen hierboven volgen de uitgang-rotatie van de verdelers. "
            "Zie de <b>Rack-schema's</b> verderop voor de belasting per uitgang "
            "en break-out box.", ss["LBCell"]))
        return el

    if not lb.has_circuits():
        el.append(Paragraph(
            "Nog geen handmatige circuits toegewezen — de fasen hierboven zijn "
            "automatisch gebalanceerd. Wil je een echt circuit-schema per "
            "verdeler? Draai <b>lightbook circuits &lt;bron&gt; -o circuits.csv</b>, "
            "vul de kolommen <b>Circuit</b> en (optioneel) <b>Phase</b> in, en "
            "geef dat bestand mee met <b>--power circuits.csv</b>.", ss["LBWarn"]))
        return el

    # -- Circuit-schema per verdeler --
    el.append(Paragraph("Circuit-schema", ss["LBH2"]))
    for c in lb.circuit_schema():
        volt = f"{c['voltage']}V" if c["voltage"] else "/".join(f"{v}V" for v in c["voltages"])
        phase = f"L{c['phase']}" if c["phase"] else "—"
        el.append(Paragraph(
            f"<b>{c['circuit']}</b> — fase {phase}, {volt} — "
            f"{c['count']} fixtures, {_fmt_watt(c['watt'])}, {c['current']:.1f} A",
            ss["LBCell"]))
        el.append(Spacer(1, 1.5 * mm))
        rows = [["ID FIX", "Type", "Patch", "Watt", "A"]]
        for f in sorted(c["fixtures"], key=lambda x: (x.universe or 999, x.address or 9999)):
            rows.append([f.fix_id, Paragraph(f.ftype, ss["LBCell"]), f.patch,
                         _fmt_watt(f.watt) if f.watt else "",
                         f"{f.current:.1f}" if f.watt else ""])
        rows.append(["", "", "Subtotaal", _fmt_watt(c["watt"]), f"{c['current']:.1f}"])
        t = Table(rows, colWidths=_scale([22, 70, 24, 26, 18], avail * 0.8))
        st = _table_style()
        st.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
        st.add("BACKGROUND", (0, -1), (-1, -1), SUBTOTAL_BG)
        t.setStyle(st)
        el += [t, Spacer(1, 5 * mm)]

    el.append(Spacer(1, 2 * mm))
    el.append(Paragraph(
        f"<b>Totaal geïnstalleerd vermogen: {_fmt_watt(lb.total_watt())} "
        f"({lb.total_watt()/230:.1f} A @230V)</b>", ss["LBH2"]))
    return el


def _fixture_summary(fixtures) -> str:
    """'2× Robin LEDBeam 150 · 1× Strike P38' voor een kanaalrij."""
    counts = {}
    for f in fixtures:
        counts[f.ftype] = counts.get(f.ftype, 0) + 1
    return " · ".join(f"{n}× {t}" for t, n in counts.items())


def _rack_sheets(lb: Lightbook, ss, avail, catalog=None) -> list:
    racks = lb.rack_sheets(catalog)
    if not racks:
        return []
    el = [PageBreak(), Paragraph("Rack-schema's (stroomverdelers)", ss["LBH2"])]
    OVERLOAD_BG = colors.HexColor("#f7c6c9")

    for rk in racks:
        dt = rk["type"]
        flag = "  ⚠ OVERBELAST" if rk["any_overload"] else ""
        el.append(Paragraph(
            f"<b>{rk['name']}</b> — {dt.channels}ch · {dt.amp:.0f}A/kanaal · "
            f"{dt.phase_mode} · {_fmt_watt(rk['total_watt'])}{flag}", ss["LBCell"]))
        # fase-samenvatting van deze verdeler
        pc = rk["phase_current"]
        el.append(Paragraph(
            f"L1 {pc[1]:.1f} A · L2 {pc[2]:.1f} A · L3 {pc[3]:.1f} A", ss["LBWarn"]
            if False else ss["LBCell"]))
        el.append(Spacer(1, 1.5 * mm))

        # Uitgangen groeperen per break-out box (multikabel-fan-out van bs stuks)
        bs = dt.box_size or 8
        boxes: dict[int, list] = {}
        for c in rk["channels"]:
            ch = c["channel"] or 0
            boxes.setdefault((ch - 1) // bs + 1 if ch else 0, []).append(c)

        head = ["Uitg. (box.uitg)", "Fase", "Fixtures", "Watt", "A", "Belasting", "Status"]
        widths = [26, 14, 84, 22, 14, 22, 24]
        for bn in sorted(boxes):
            lo, hi = (bn - 1) * bs + 1, bn * bs
            el.append(Paragraph(
                f"Break-out box {bn} — uitgangen {lo}–{hi}" if bn else
                "Zonder uitgangnummer", ss["LBCell"]))
            el.append(Spacer(1, 1 * mm))
            data = [head]
            over_rows = []
            for c in boxes[bn]:
                ch = c["channel"] or 0
                onbox = (ch - 1) % bs + 1 if ch else 0
                if c["overload"]:
                    over_rows.append(len(data))
                data.append([
                    f"BO{bn}.{onbox}" if ch else "—",
                    f"L{c['phase']}" if c["phase"] else "—",
                    Paragraph(_fixture_summary(c["fixtures"]), ss["LBCell"]),
                    _fmt_watt(c["watt"]) if c["watt"] else "",
                    f"{c['current']:.1f}" if c["watt"] else "",
                    f"{c['load']*100:.0f}%" if c["amp"] else "",
                    "OVERBELAST" if c["overload"] else "ok",
                ])
            t = Table(data, colWidths=_scale(widths, avail), repeatRows=1)
            st = _table_style()
            for ri in over_rows:
                st.add("BACKGROUND", (0, ri), (-1, ri), OVERLOAD_BG)
                st.add("TEXTCOLOR", (-1, ri), (-1, ri), colors.HexColor("#8f1620"))
                st.add("FONTNAME", (-1, ri), (-1, ri), "Helvetica-Bold")
            t.setStyle(st)
            el += [t, Spacer(1, 4 * mm)]

    return el


def build_body_pdf(lb: Lightbook, logos: list[str | Path] | None = None,
                   pagesize: str = "a3", catalog=None) -> bytes:
    """Genereer alleen de gegenereerde pagina's (zonder plots)."""
    page = PAGES.get(pagesize.lower(), PAGES["a3"])
    avail = _avail(page)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=page,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN, bottomMargin=MARGIN,
        title=f"{lb.project} — Lightbook", author=lb.author or "Lightbook",
    )
    doc._lb_title = f"{lb.project}  ·  Lightbook {lb.version}".strip()
    ss = _styles()
    story = []
    story += _cover(lb, ss, logos)
    story += _summary(lb, ss)
    story += _patch_list(lb, ss, avail)
    story += _power_schema(lb, ss, avail)
    story += _rack_sheets(lb, ss, avail, catalog)
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def build(lb: Lightbook, out_path: str | Path, plots: list[str | Path] | None = None,
          logos: list[str | Path] | None = None, pagesize: str = "a3",
          catalog=None) -> Path:
    """Bouw de complete Lightbook-PDF en schrijf naar out_path.

    plots: optionele lijst PDF-bestanden (CAD-plots) die achteraan worden geplakt.
    logos: optionele afbeeldingen voor op het voorblad.
    pagesize: 'a3' (standaard) of 'a4'."""
    from pypdf import PdfReader, PdfWriter

    body = build_body_pdf(lb, logos=logos, pagesize=pagesize, catalog=catalog)
    writer = PdfWriter()
    writer.append(PdfReader(io.BytesIO(body)))

    for plot in plots or []:
        p = Path(plot)
        if not p.exists():
            lb.warnings.append(f"Plot niet gevonden: {p}")
            continue
        if p.suffix.lower() != ".pdf":
            lb.warnings.append(f"Plot overgeslagen (geen PDF): {p.name}")
            continue
        writer.append(PdfReader(str(p)))

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("wb") as fh:
        writer.write(fh)
    return out
