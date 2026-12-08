"""Flask web-UI voor Lightbook — drag-and-drop, zelfde pipeline als de CLI."""

from __future__ import annotations

import io
import tempfile
import uuid
import zipfile
from pathlib import Path

from flask import Flask, render_template, request, jsonify, send_file, abort

from ..parsers import load
from ..merge import merge_power
from ..pdfbuild import build as build_pdf
from ..ma3 import build_xml as build_ma3_xml

ALLOWED_SOURCE = {".csv", ".tsv", ".txt", ".xls", ".xlsx", ".mvr"}
UPLOAD_ROOT = Path(tempfile.gettempdir()) / "lightbook_uploads"


def create_app() -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 512 * 1024 * 1024  # 512 MB (grote MVR + plots)
    UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

    @app.errorhandler(413)
    def too_large(_e):
        return jsonify(error="Upload te groot (max 512 MB). Splits de plots of "
                             "voeg ze los toe."), 413

    @app.errorhandler(Exception)
    def on_error(e):
        from werkzeug.exceptions import HTTPException
        if isinstance(e, HTTPException):
            return jsonify(error=e.description), e.code
        import traceback
        traceback.print_exc()
        return jsonify(error=f"Serverfout: {e}"), 500

    @app.get("/favicon.ico")
    def favicon():
        return ("", 204)

    @app.get("/api/ping")
    def ping():
        return jsonify(ok=True)

    @app.get("/api/distros")
    def api_distros():
        from ..distros import DEFAULT_CATALOG
        return jsonify([
            {"key": d.key, "channels": d.channels, "amp": d.amp,
             "phase_mode": d.phase_mode, "voltage": d.voltage,
             "multi": d.multi, "schuko": d.schuko, "box_size": d.box_size}
            for d in DEFAULT_CATALOG.values()
        ])

    def _save_upload(file_storage) -> Path:
        session = UPLOAD_ROOT / uuid.uuid4().hex
        session.mkdir(parents=True, exist_ok=True)
        name = Path(file_storage.filename).name
        dest = session / name
        file_storage.save(dest)
        return dest

    def _summary_dict(lb) -> dict:
        return {
            "project": lb.project,
            "source": lb.source,
            "fixtures": len(lb.fixtures),
            "patched": lb.patched_count(),
            "total_watt": round(lb.total_watt()),
            "types": [
                {"type": t, "count": n, "watt": round(w)}
                for t, n, w in lb.type_totals()
            ],
            "universes": [
                {"universe": u, "count": n, "lo": lo, "hi": hi}
                for u, n, lo, hi in lb.universe_allocation()
            ],
            "phases": [
                {"phase": p["phase"], "circuits": p["circuits"],
                 "fixtures": p["fixtures"], "watt": round(p["watt"]),
                 "current": round(p["current"], 1)}
                for p in lb.phase_balance()
            ],
            "imbalance": round(lb.phase_imbalance(), 1),
            "has_circuits": lb.has_circuits(),
            "has_racks": lb.has_racks(),
            "racks": [
                {"name": rk["name"], "type": rk["type"].key,
                 "channels": len(rk["channels"]), "watt": round(rk["total_watt"]),
                 "overload": rk["any_overload"],
                 "l1": round(rk["phase_current"][1], 1),
                 "l2": round(rk["phase_current"][2], 1),
                 "l3": round(rk["phase_current"][3], 1)}
                for rk in lb.rack_sheets()
            ],
            "circuits": [
                {"circuit": c["circuit"],
                 "phase": c["phase"], "count": c["count"],
                 "watt": round(c["watt"]), "current": round(c["current"], 1)}
                for c in lb.circuit_schema()
            ],
            "warnings": lb.warnings,
        }

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.post("/api/inspect")
    def api_inspect():
        f = request.files.get("source")
        if not f or not f.filename:
            return jsonify(error="Geen bronbestand geüpload."), 400
        if Path(f.filename).suffix.lower() not in ALLOWED_SOURCE:
            return jsonify(error=f"Onbekend formaat: {f.filename}"), 400
        src = _save_upload(f)
        try:
            lb = load(src)
        except Exception as e:  # noqa: BLE001
            return jsonify(error=f"Kon bron niet lezen: {e}"), 400

        power = request.files.get("power")
        if power and power.filename:
            pw = _save_upload(power)
            merge_power(lb, pw)

        data = _summary_dict(lb)
        data["token"] = src.parent.name  # sessie-id voor generate
        data["filename"] = src.name
        # Fixturelijst voor het toewijs-scherm (index = volgorde, stabiel)
        data["fixture_list"] = [
            {"idx": i, "fix_id": f.fix_id, "type": f.ftype,
             "watt": round(f.watt), "patch": f.patch, "position": f.position,
             "circuit": f.circuit, "output": f.circuit_output}
            for i, f in enumerate(lb.fixtures)
        ]
        return jsonify(data)

    @app.post("/api/generate")
    def api_generate():
        f = request.files.get("source")
        if not f or not f.filename:
            return jsonify(error="Geen bronbestand geüpload."), 400
        if Path(f.filename).suffix.lower() not in ALLOWED_SOURCE:
            return jsonify(error=f"Onbekend formaat: {f.filename}"), 400

        src = _save_upload(f)
        session_dir = src.parent
        try:
            lb = load(src)
        except Exception as e:  # noqa: BLE001
            return jsonify(error=f"Kon bron niet lezen: {e}"), 400

        lb.project = request.form.get("project") or lb.project
        lb.version = request.form.get("version") or lb.version
        lb.author = request.form.get("author") or lb.author

        # Toewijzingen uit het web-scherm (index -> circuit/output) toepassen
        assign_raw = request.form.get("assign")
        if assign_raw:
            import json as _json
            try:
                for a in _json.loads(assign_raw):
                    i = a.get("idx")
                    if isinstance(i, int) and 0 <= i < len(lb.fixtures):
                        if a.get("circuit") is not None:
                            lb.fixtures[i].circuit = a["circuit"]
                        if a.get("output") is not None:
                            lb.fixtures[i].circuit_output = a["output"]
            except (ValueError, TypeError):
                pass

        power = request.files.get("power")
        if power and power.filename:
            merge_power(lb, _save_upload(power))

        # Plot-PDF's
        plots = []
        for plot in request.files.getlist("plots"):
            if plot and plot.filename and Path(plot.filename).suffix.lower() == ".pdf":
                dest = session_dir / Path(plot.filename).name
                plot.save(dest)
                plots.append(dest)

        # Logo's
        logos = []
        for logo in request.files.getlist("logos"):
            if logo and logo.filename:
                dest = session_dir / Path(logo.filename).name
                logo.save(dest)
                logos.append(dest)

        want_ma3 = request.form.get("ma3") in ("1", "true", "on", "yes")
        pagesize = request.form.get("pagesize", "a3").lower()
        if pagesize not in ("a3", "a4"):
            pagesize = "a3"
        stem = (lb.project or "Lightbook").replace(" ", "_")
        pdf_path = session_dir / f"{stem}_Lightbook.pdf"
        build_pdf(lb, pdf_path, plots=plots, logos=logos, pagesize=pagesize)

        if not want_ma3:
            return send_file(pdf_path, as_attachment=True,
                             download_name=pdf_path.name,
                             mimetype="application/pdf")

        # PDF + MA3-XML als zip terugsturen
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(pdf_path, pdf_path.name)
            z.writestr(f"{stem}_Lightbook.ma3.xml", build_ma3_xml(lb))
        buf.seek(0)
        return send_file(buf, as_attachment=True,
                         download_name=f"{stem}_Lightbook.zip",
                         mimetype="application/zip")

    return app


def _open_when_ready(host: str, port: int, url: str):
    """Wacht tot de server luistert en open dan pas de browser."""
    import socket
    import time
    import webbrowser

    check_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    for _ in range(100):          # max ~10s
        try:
            with socket.create_connection((check_host, port), timeout=0.3):
                break
        except OSError:
            time.sleep(0.1)
    webbrowser.open(url)


def run(host="127.0.0.1", port=8770, debug=False, open_browser=True):
    import threading

    app = create_app()
    disp_host = "127.0.0.1" if host in ("0.0.0.0", "") else host
    url = f"http://{disp_host}:{port}/"
    print(f"Lightbook web-UI draait op {url}  (Ctrl+C om te stoppen)")
    if open_browser:
        threading.Thread(target=_open_when_ready, args=(host, port, url),
                         daemon=True).start()
    # threaded: meerdere verzoeken tegelijk (upload + favicon + download)
    app.run(host=host, port=port, debug=debug, threaded=True)
