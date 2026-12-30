"""elucida/selftest_smoke.py - Rauchtest (Selbsttest-Gruppe „smoke“): was nur eine GEBAUTE App kaputt machen kann.

Läuft in der gebauten App und im AppImage allein (`--selftest-group smoke`), im vollen Selbsttest als erste Gruppe.
Eigenes Fenster, eigene Einstellungsdatei und eigener Unterordner `smoke/`: die übrigen Abschnitte sehen davon nichts.
Er prüft die Oberfläche, die Nutzer sehen (`PANEL.BY_SETTING` aus), nicht die frühere wie der Hauptteil des Selbsttests.
Prüft: jedes `--hidden-import`/`--collect-all` aus `tools/build.py` (Liste wird dort gelesen, die gebaute App trägt die
Datei mit), Repo-Dateien über `elucida.ROOT` (Symbole, Lizenzen, Zeicheneditor, Mnova-Skript, Handbuch-Verweise), Bibliotheken
(rdkit, pymupdf, onnxruntime/ISNet, pillow-heif, openpyxl, OpenCV, RapidOCR-Modelle), Start, Beispielprojekt mit jedem Tab gebaut und
gezeichnet, Zeicheneditor und NMR-Seite (WebEngine), ein Export, eine Word-SI und eine PPTX-Datei.
"""
from __future__ import annotations

import importlib
import re
import sys
import time
import zipfile
from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QFrame, QPushButton

from elucida import ROOT


def build_imports(text: str, platform: str = sys.platform) -> list[str]:
    """Module aus tools/build.py: --hidden-import und --collect-all (macOS-Zusätze nur unter darwin)."""
    mods, only = [], None                                 # only: Plattform eines `if sys.platform == …:`-Blocks
    for line in text.splitlines():
        ind = len(line) - len(line.lstrip())
        m = re.match(r'\s*if sys\.platform == "(\w+)":', line)
        if m:
            only = (m.group(1), ind)
            continue
        if only and line.strip() and ind <= only[1]:
            only = None
        if only and only[0] != platform:
            continue
        mods += re.findall(r'"--(?:hidden-import|collect-all)",\s*"([^"]+)"', line)
    return list(dict.fromkeys(mods))


def _pump(sec=0.3):
    t0 = time.time()
    while time.time() - t0 < sec:
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        time.sleep(0.01)


def _export_strips(w):
    """Untere Leisten mit „Exportieren“ im gezeigten Tab (frühere Oberfläche) -> [(Tab, sichtbar)]"""
    page = w.main_tabs.currentWidget()
    return [(w._tab_key, b.isVisibleTo(page)) for b in page.findChildren(QFrame, "bottomBar")
            if any(x.property("exportButton") for x in b.findChildren(QPushButton))]


def run(section, report, out: Path, with_isnet: bool):
    """Abschnitte des Rauchtests (je `with section:`, Titel „smoke: …: OK“)."""
    from elucida.app import main_window as MW
    from elucida.app import panel as PANEL
    from elucida.app.i18n import get_lang
    from elucida.selftest import make_selftest_inputs
    sm = out / "smoke"
    keep = (MW.SETTINGS_FILE, get_lang(), PANEL.BY_SETTING)
    PANEL.BY_SETTING = False                             # wie beim Nutzer: neue Oberfläche ohne jede Einstellung
    MW.SETTINGS_FILE = sm / "smoke_settings.ini"         # eigene Einstellungen: die übrigen Abschnitte sehen nichts davon
    sm.mkdir(parents=True, exist_ok=True)
    MW.SETTINGS_FILE.unlink(missing_ok=True)
    ws = None
    try:
        with section:   # smoke: hidden imports and own modules
            src = ROOT / "tools" / "build.py"
            assert src.is_file(), f"tools/build.py fehlt unter ROOT ({ROOT})"
            mods = build_imports(src.read_text(encoding="utf-8"))
            assert len(mods) >= 15 and "PySide6.QtWebEngineWidgets" in mods and "rdkit" in mods, mods
            bad = []
            for m in mods:
                try:
                    importlib.import_module(m)
                except Exception as e:                       # ImportError, aber auch Fehler beim Laden nativer Teile
                    bad.append(f"{m}: {type(e).__name__}: {e}")
            subs = []                                        # --collect-submodules: jedes eigene Modul
            for pkg in re.findall(r'"--collect-submodules",\s*"([^"]+)"', src.read_text(encoding="utf-8")):
                import pkgutil
                base = importlib.import_module(pkg)
                subs += [m.name for m in pkgutil.walk_packages(base.__path__, pkg + ".")
                         if not m.name.endswith(".__main__")]          # startet die App
            assert len(subs) > 50, f"nur {len(subs)} eigene Module gefunden"
            for m in subs:
                try:
                    importlib.import_module(m)
                except Exception as e:
                    bad.append(f"{m}: {type(e).__name__}: {e}")
            assert not bad, bad
            report.append(f"smoke: {len(mods)} hidden imports / collected packages and {len(subs)} own modules from "
                          f"tools/build.py import: OK")
        with section:   # smoke: font cache of the built app is kept
            if getattr(sys, "frozen", False):
                import matplotlib
                from matplotlib import font_manager  # noqa: F401  (legt den Cache an)

                from elucida import mplcache
                here = Path(matplotlib.get_configdir()).resolve()
                assert here.parent == mplcache.cache_root().resolve(), here
                assert list(here.glob("fontlist*.json")), here
                report.append("smoke: font cache in a lasting folder: OK")
            else:
                report.append("smoke: font cache (only in the built app): OK")
        with section:   # smoke: repo files via elucida.ROOT
            from elucida.app.main_window import resource_path
            from elucida.tabs import base as TABS
            assert resource_path("assets") == ROOT / "assets", (resource_path("assets"), ROOT)
            need = ["assets/icon-light.svg", "assets/icon-dark.svg", "assets/icon.png", "assets/icon.ico",
                    "assets/reshiki/embedded.html", "assets/reshiki/host.js", "assets/reshiki/smooth.js",
                    "assets/reshiki/editor/dist/editor/reshiki_bg.wasm", "assets/reshiki/headless/dist/wasm/reshiki_web_bg.wasm",
                    "assets/opennmr/embedded.html", "assets/opennmr/nmr.js", "assets/opennmr/embedded.css",
                    "assets/opennmr/LICENSE-MIT", "assets/opennmr/LICENSE-APACHE", "assets/opennmr/THIRD-PARTY-NOTICES.txt",
                    "assets/reshiki/licenses/editor/THIRD-PARTY-NOTICES.txt",
                    "assets/reshiki/licenses/headless/THIRD-PARTY-NOTICES.txt",
                    *(f"assets/fonts/Inter-{n}.ttf" for n in ("Regular", "Italic", "Medium", "SemiBold", "SemiBoldItalic", "Bold")),
                    "assets/fonts/InterVariable.woff2", "assets/licenses/Inter.txt", "assets/ms/contaminants.tsv",
                    "assets/mnova/elucida_export.qs", "assets/shaders/orb.vert.qsb",
                    "assets/shaders/orb1.frag.qsb", "assets/shaders/orb2.frag.qsb"] + [
                    f"assets/shaders/{n}.qsb" for n in ("scene.vert", "sprite.vert", "scene.frag", "sprite.frag", "scene_orb.frag",
                                                        "scene_comp.frag", "scene_up.frag")]
            missing = [n for n in need if not (ROOT / n).is_file() or (ROOT / n).stat().st_size == 0]
            assert not missing, missing
            pngs = list((ROOT / "assets" / "png").glob("*.png"))
            lic = list((ROOT / "assets" / "licenses").glob("*.txt"))
            drawl = [p for p in (ROOT / "assets" / "reshiki" / "licenses").rglob("*") if p.is_file()]
            assert pngs and lic and len({p.parent.name for p in drawl}) == 2, (len(pngs), len(lic), len(drawl))
            assert all(p.stat().st_size > 0 for p in pngs + lic), "leere Datei in assets"
            from PySide6.QtGui import QShader                # 3D-Shader der GPU-Vorschau (gpu3d) lesbar
            for n in ("orb.vert.qsb", "orb1.frag.qsb", "orb2.frag.qsb", "scene.vert.qsb", "scene_orb.frag.qsb"):
                assert QShader.fromSerialized((ROOT / "assets" / "shaders" / n).read_bytes()).isValid(), n
            for lang in ("de", "en"):                        # Handbuch: Verweise auf die Online-Fassung
                assert TABS.MANUAL[lang].startswith("docs/manual.") and TABS.README_URL.startswith("https://")
            report.append(f"smoke: repo files via elucida.ROOT ({len(pngs)} icons, {len(lic)} licence texts, drawing editor, NMR page, "
                          f"Mnova script, 3D shaders, manual links): OK")
        with section:   # smoke: text recognition (RapidOCR models in the package)
            from elucida.core import ocr as OCR
            frozen = bool(getattr(sys, "frozen", False))
            if not OCR.available() and not frozen:           # aus dem Quelltext ohne rapidocr: nur dann überspringen
                report.append("smoke: text recognition SKIPPED: package rapidocr not installed (source run)")
            else:
                assert OCR.available(), "rapidocr fehlt in der gebauten App (tools/build.py)"
                import matplotlib
                from PIL import Image, ImageDraw, ImageFont
                font = ImageFont.truetype(str(Path(matplotlib.get_data_path()) / "fonts" / "ttf" / "DejaVuSans.ttf"), 28)
                img = Image.new("RGB", (420, 70), "white")
                ImageDraw.Draw(img).text((16, 16), "found 176.0710", fill="black", font=font)
                img.save(sm / "ocr_smoke.png")
                t0 = time.time()
                res = OCR.run(sm / "ocr_smoke.png")            # Modelle fehlen -> {"error": ...}
                assert "items" in res, res
                nums = [it["number"] for it in res["items"] if it["number"] is not None]
                assert 176.071 in nums, [it["word"] for it in res["items"]]
                report.append(f"smoke: text recognition (RapidOCR models found, 176.0710 read in "
                              f"{time.time() - t0:.1f} s): OK")
        with section:   # smoke: start, UV-Vis project
            csv, cdxml, photo = make_selftest_inputs(sm / "input")
            ws = MW.MainWindow()
            ws._allow_download = with_isnet
            assert ws.center.currentIndex() == 0, "Start: Startbildschirm"
            from PySide6.QtGui import QFontDatabase
            assert "Inter" in QFontDatabase.families(), "Schrift der Oberfläche nicht geladen (assets/fonts)"
            assert not ws.settings.contains("ui/panel_cv") and ws.btn_export_top is not None and ws.eps_panel is not None, \
                "ohne Einstellung läuft nicht die neue Oberfläche"
            assert ws.create_project(sm / "projekt")
            ws.open_csv(csv)
            assert set(ws.groups) == {"TEST-A", "TEST-B"}, ws.groups
            ws.set_structure(str(cdxml), "TEST-A", render=False, sync=True)          # rdkit
            st = ws.series["TEST-A"]
            assert st["mw"] and abs(st["mw"] - 95.10) < 0.05, st["mw"]
            st["bg"] = "isnet" if with_isnet else "grabcut"
            try:                                                # Fehlerbild: OpenCV-Stand der gebauten App
                import cv2
                cv = f"cv2 {cv2.__version__}"
            except Exception as ex:                             # noqa: BLE001 – nur für die Meldung
                cv = f"import cv2 failed: {type(ex).__name__}: {ex}"
            from elucida.core import images as IMG
            bg_log, log0 = [], IMG.LOG                          # Grund einer gescheiterten Freistellung (sonst nur im
            IMG.LOG = lambda m="": (bg_log.append(str(m)), log0(m))   # Protokoll der Sitzung, nicht im Bericht)
            try:
                ws.set_photo(str(photo), "TEST-A", render=False, sync=True)            # pillow-heif, onnxruntime/OpenCV
            finally:
                IMG.LOG = log0
            bgm = st["photo_asset"]["bg_method"]
            assert bgm == ("isnet" if with_isnet else "grabcut"), (bgm, cv, [m.strip() for m in bg_log if m.strip()])
            ws.render()
            files = ws.export_all(sm)
            assert files and all(f.exists() and f.stat().st_size > 200 for f in files), files
            import pymupdf
            pdf = next(f for f in files if f.suffix == ".pdf")
            page = pymupdf.open(str(pdf))[0]
            assert page.get_drawings() and page.get_images(), "PDF ohne Pfade/Foto"
            assert page.get_pixmap(dpi=50).width > 50                                  # MuPDF rendert
            xlsx = [f for f in files if f.suffix == ".xlsx"]
            if xlsx:
                import openpyxl
                assert openpyxl.load_workbook(xlsx[0]).sheetnames
            report.append(f"smoke: start, UV-Vis project (rdkit, HEIC photo, background {bgm} with {cv}, PDF/SVG/PNG "
                          f"export, MuPDF): OK")
        with section:   # smoke: example project, all tabs
            assert ws is not None, "kein Fenster (voriger Abschnitt)"
            demo_log = []                                       # Grund im Bericht (Fehler, Rückfrage zum Speichern)

            def demo_line(m):
                demo_log.append(str(m))
            ws.log_signal.connect(demo_line)
            try:
                d = ws.open_demo_publication(sm / "demo")
                assert d, ("open_demo_publication", ws.statusBar().currentMessage(), demo_log[-6:])
                assert ws.open_project(Path(d) / "S3", ask=False, recent=False), ("open_project S3", demo_log[-6:])
            except BaseException:
                ws.log_signal.disconnect(demo_line)
                raise
            _pump(0.5)
            from elucida.tabs.entry_panel import panel_tab
            from elucida.tabs.export_panel import ExportPanel
            drawn, old_ui, strips = [], [], []
            for key in ws._TAB_ORDER:
                ws.show_tab(key)
                _pump(0.2)
                strips += _export_strips(ws)
                if key == "eps":
                    ws.render()
                    drawn.append(key)
                    continue
                tab = getattr(ws, ws._tab_spec(key)[0])
                if key != "nmr" and type(tab) is not (ExportPanel if key == "export" else panel_tab(key)):
                    old_ui.append((key, type(tab).__name__))     # NMR: eigener Abschnitt unten
                if hasattr(tab, "ensure_rendered"):
                    tab.ensure_rendered()
                    if getattr(tab, "F", None) is not None:
                        drawn.append(key)
            tabs = [k for k in ws._TAB_ORDER if k != "eps"]         # ε ist das Hauptfenster selbst
            assert tabs and all(ws._built(k) for k in tabs), [k for k in tabs if not ws._built(k)]
            assert len(drawn) >= 10, drawn
            assert not old_ui, f"Tabs in der früheren Oberfläche: {old_ui}"
            assert strips and not any(on for _k, on in strips), f"untere Leiste mit „Exportieren“ sichtbar: {strips}"
            ws.log_signal.disconnect(demo_line)
            assert not (tb := [m for m in demo_log if "Traceback" in m]), tb[0]
            report.append(f"smoke: example project, all {len(ws._TAB_ORDER)} tabs built in the new interface, {len(drawn)} figures "
                          f"drawn, no exception logged: OK")
        with section:   # smoke: drawing editor (WebEngine)
            ws.show_tab("compound")
            ed = getattr(ws.comp_tab, "drawing_editor", None)
            assert ed is not None, "kein Zeichner im Tab Verbindung"
            ed.wait_ready(90)
            assert ed.ready, "Zeicheneditor (WebEngine) nicht bereit"
            kind = "canvas" if ed.editable else "files only, no WebGL 2 here"
            report.append(f"smoke: drawing editor (WebEngine) loads ({kind}): OK")
        with section:   # smoke: NMR page (WebEngine)
            from elucida.tabs import nmr_web as NW
            from elucida.tabs.nmr_panel import NMRPanel
            ws.show_tab("nmr")
            tab = ws.nmr_tab
            assert type(tab) is NMRPanel and tab.web is not None and tab._ready, \
                f"NMR-Seite nicht geladen (WebEngine, assets/opennmr): {type(tab).__name__}"
            own = next(s for s in tab.spectra() if s.get("source") == "bruker" and s.get("kind", "1D") == "1D")
            tab.st["current"] = own["uid"]
            tab.show_front("web")
            got, t0 = [], time.time()                        # Seite steht, hat Zustand (Name des Spektrums) und eine Zeichenfläche
            js = """(() => { const a = document.getElementById("app"); return a ? JSON.stringify({text: a.innerText,
                draw: a.querySelectorAll("canvas, svg").length}) : ""; })()"""
            name = NW.Api.name(own)
            while time.time() - t0 < 90 and not (got and name in got[-1] and '"draw":0' not in got[-1]):
                tab.web.page.runJavaScript(js, lambda r: got.append(str(r)))
                _pump(0.3)
            assert tab.front.isVisibleTo(tab) and not tab.old.isVisibleTo(tab), "Auswertung nicht vorn"
            assert not any(on for _k, on in _export_strips(ws)), "untere Leiste mit „Exportieren“ unter der Auswertung"
            assert got and name in got[-1] and '"draw":0' not in got[-1], (name, got[-1:], tab.web.ready, tab.web.page.isLoading(), tab.web.page.signalsBlocked(), tab.web.page.url().toString())
            tab.show_front("figure")                          # zweite Ansicht: Abbildung für SI und Vergleich
            _pump(0.5)
            assert tab.old.isVisibleTo(tab) and tab.dock.isVisibleTo(tab) and not tab.btn_web.isVisibleTo(tab), "Abbildung nicht vorn"
            tab.show_front("web")
            report.append("smoke: NMR page (WebEngine) loads and shows the spectrum, figure view of the new interface: OK")
        with section:   # smoke: one export, Word SI, PPTX
            ws.show_tab("cv")
            _pump(0.3)
            before = set((Path(ws.project_dir) / "figures").glob("*")) if (Path(ws.project_dir) / "figures").exists() else set()
            ws.export_key("cv")
            _pump(0.3)
            new = set((Path(ws.project_dir) / "figures").glob("*")) - before
            assert any(p.suffix == ".pdf" for p in new) and any(p.suffix == ".svg" for p in new), sorted(new)
            ws.set_si_files("both")
            ws.export_si()
            si = list((Path(ws.project_dir) / "SI").glob("*_SI.docx"))
            assert si, "keine Word-SI"
            with zipfile.ZipFile(si[0]) as z:
                assert "word/document.xml" in z.namelist() and len(z.read("word/document.xml")) > 1000
            import pymupdf
            with pymupdf.open(si[0].with_suffix(".pdf")) as pdf:      # gedruckt von Qt WebEngine der gebauten App
                assert len(pdf) >= 2 and "Table of Contents" in pdf[0].get_text() and pdf.get_toc(), len(pdf)
            from elucida.si import pptx as PPTX
            png = next(p for p in new if p.suffix == ".png")
            svg = next(p for p in new if p.suffix == ".svg")
            pp = PPTX.write_pptx(sm / "smoke.pptx", [(str(png), 16.0, 11.0, str(svg), "Smoke <b>1</b>.")])
            with zipfile.ZipFile(pp) as z:
                assert any(n.startswith("ppt/slides/slide") for n in z.namelist()), z.namelist()
            report.append("smoke: one export (CV: PDF/SVG/PNG), one SI (Word and PDF), one PPTX: OK")
    finally:
        if ws is not None:
            try:
                ws.close()
                import shiboken6
                if "elucida.app.drawing_editor" in sys.modules:
                    sys.modules["elucida.app.drawing_editor"].release_pages(QApplication.instance())
                shiboken6.delete(ws)
            except Exception:
                pass
            _pump(0.3)
        MW.SETTINGS_FILE, PANEL.BY_SETTING = keep[0], keep[2]
        from elucida.app import i18n as I18N
        if I18N.get_lang() != keep[1]:
            I18N.set_lang(keep[1])
