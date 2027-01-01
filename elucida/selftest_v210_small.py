"""elucida/selftest_v210_small.py - Selbsttest-Gruppe „v210s“: Reaktionsschema als ChemDraw-Objekt in Word und PowerPoint,
Zeichenfläche eines Reaktionspfads im Bildstil der SI, Hinweise des Zeicheneditors in der Sprache der App.
Erfundene Daten, eigenes Fenster mit der neuen Oberfläche. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import zipfile
from pathlib import Path

from elucida.selftest_exports import Bench, pump, until

TLC = ('<tlcplate id="9001" BoundingBox="300 120 360 200" TopLeft="300 120" TopRight="360 120" BottomLeft="300 200" '
       'BottomRight="360 200" OriginFraction="0.1" SolventFrontFraction="0.1"><tlclane id="9002"><tlcspot id="9003" Rf="0.5"/>'
       '</tlclane></tlcplate></page>')


def _embedded(path, part):
    """CONTENTS des einzigen eingebetteten Objekts einer Office-Datei, sonst None."""
    import io

    import olefile
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.startswith(part + "/embeddings/")]
        if not names:
            return None
        assert len(names) == 1, names
        ole = olefile.OleFileIO(io.BytesIO(z.read(names[0])))
        assert ole.root.clsid == "41BA6D21-A02E-11CE-8FD9-0020AFD1F20C", ole.root.clsid
        return ole.openstream("CONTENTS").read()


def scheme_object(bench, report):
    from elucida.app import exporting as EXP
    from elucida.si import lines as SI
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("syn")
    t = w.syn_tab
    if t.drawing_editor is None or t.drawing_editor.view is None:
        report.append("Scheme as a ChemDraw object: no drawing editor here, skipped")
        return
    src = Path(t.st["scheme"]).read_text(encoding="utf-8")
    good, bad = bench.out / "fremd.cdxml", bench.out / "mit_dc.cdxml"
    good.write_text(src, encoding="utf-8", newline="")
    bad.write_text(src.replace("</page>", TLC), encoding="utf-8", newline="")
    for f, editable in ((good, True), (bad, False)):
        t.set_scheme(str(f))
        t = w.syn_tab
        p = Path(t.st["scheme"])
        assert until(lambda: t.drawing_editor.ready and t.drawing_editor.path == p.resolve(), 30), t.drawing_editor.status.text()
        before = {q.name: q.read_bytes() for q in p.parent.glob(p.stem + "*")}
        assert set(before) == {p.name}, sorted(before)          # nie im Zeicheneditor gespeichert, keine .cdx daneben
        work = bench.out / f.stem
        blocks = t.si_blocks(work)
        b = blocks[1]
        assert b[0] == ("ole" if editable else "image"), (f.name, b, t.drawing_editor.lossy)
        docx = work / "schema.docx"
        SI.write_docx(docx, blocks)
        data = _embedded(docx, "word")
        assert (data is not None and data.startswith(b"VjCD0100")) == editable, f.name
        if editable:
            assert b[6] and Path(b[6]).suffix == ".svg" and (docx.with_name("schema_structures") / "drawing_001.cdxml").read_bytes() == good.read_bytes()
        files = EXP.source(w).run(["pptx"], "all")
        deck = [x for x in files if x.suffix == ".pptx"]
        assert len(deck) == 1, files
        got = _embedded(deck[0], "ppt")
        assert got == data, (f.name, got and got[:8])            # in PowerPoint dieselbe Zeichnung wie in Word
        with zipfile.ZipFile(deck[0]) as z:
            xml = z.read("ppt/slides/slide1.xml").decode("utf-8")
            assert ("<p:oleObj " in xml) == editable and 'r:embed="rId2"' in xml and "svgBlip" in xml, xml[:900]
            assert ("oleObject1.bin" in z.read("ppt/slides/_rels/slide1.xml.rels").decode()) == editable
        assert {q.name: q.read_bytes() for q in p.parent.glob(p.stem + "*")} == before, "Datei des Nutzers angefasst"
    report.append("Scheme from a ChemDraw file without .cdx: editable object in Word and PowerPoint, picture when the editor would lose "
                  "something, the file itself untouched: OK")


def _svg_facts(path):
    """Aus der Datei selbst gelesen: (Breite in mm, [Schriftgrößen in pt gedruckt je eingesetztem Diagramm], [dünnste Linie],
    [Ecken der Achsenfläche in Einheiten der Zeichnung])."""
    import re
    import xml.etree.ElementTree as ET
    from elucida.app import path_style as PS
    root = ET.parse(path).getroot()
    unit = PS._num(root, "width") / PS._box(root)[2]
    fonts, lines, axes = [], [], []
    for _p, _i, el, m in PS._nested(root):
        box = PS._box(el)
        sx, sy = PS._num(el, "width") / box[2], PS._num(el, "height") / box[3]
        s = m[0] * sx * unit
        assert abs(m[3] * sy / (m[0] * sx) - 1) < 2e-3, "verzerrt"
        sizes = [float(g.group(1)) * 100 for x in el.iter() if (g := re.search(r"scale\(([\d.]+) -[\d.]+\)", x.get("transform") or ""))]
        width = [float(g.group(1)) for x in el.iter() if (g := re.search(r"stroke-width: ([\d.]+)", x.get("style") or ""))]
        fonts.append([round(v * s, 2) for v in sizes])
        lines.append(round(min(width) * s, 3))
        frame = next(x for x in el.iter() if (x.get("id") or "").endswith("patch_2"))
        xy = [float(v) for v in re.findall(r"-?[\d.]+", next(iter(frame)).get("d"))]
        axes.append([m[0] * (PS._num(el, "x") + min(xy[::2]) * sx) + m[4], m[3] * (PS._num(el, "y") + min(xy[1::2]) * sy) + m[5],
                     m[0] * sx * (max(xy[::2]) - min(xy[::2])), m[3] * sy * (max(xy[1::2]) - min(xy[1::2]))])
    return PS._num(root, "width") * 25.4 / 72, fonts, lines, axes


def path_style(bench, report):
    """Zeichenfläche des Pfads mit zwei Diagrammen, einem Pixelbild und einer gezeichneten Struktur: im Bildstil neu gezeichnete
    Diagramme in den Grenzen des Verlags, Achsenfläche an ihrer Stelle, gespeicherte Zeichnung unverändert."""
    import io
    import json

    from PIL import Image
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from elucida.app import exporting as EXP, path_composition as PC, publication as PUB, reaction_paths as RP, si_doc as SIDOC
    from elucida.si import document as D, presets as PRE
    w = bench.win
    w.open_publication(bench.pub)
    pump(0.3)
    w.pub_page.open_path(PUB.load(bench.pub)["reaction_paths"][0])
    pump(0.5)
    ws = w.pub_page.path_workspace
    ws.make_canvas()
    c = ws.composition
    if c.editor.view is None:
        report.append("Composition of a path in the figure style: no drawing editor here, skipped")
        return
    assert until(lambda: c.editor.ready and c.editor.path and not c._auto_pending, 60), c.editor.status.text()
    if not c.editor.editable:
        report.append("Composition of a path in the figure style: no WebGL 2 here, skipped")
        return
    c.insert_profile()                                     # zweites Diagramm darunter
    png = io.BytesIO()
    Image.linear_gradient("L").convert("RGB").save(png, format="PNG")
    c.put(dict(kind="orbital", png=png.getvalue().hex(), width=140.0, height=140.0), dict(kind="orbital", orbital={}))
    c.editor._js("window.elucida.tools.choose('benzene')")
    view = c.editor.view.focusProxy() or c.editor.view
    at = QPointF(view.width() * 0.6, view.height() * 0.3)
    for kind, held in ((QEvent.MouseMove, Qt.NoButton), (QEvent.MouseButtonPress, Qt.LeftButton), (QEvent.MouseButtonRelease, Qt.NoButton)):
        QApplication.sendEvent(view, QMouseEvent(kind, at, QPointF(view.mapToGlobal(at)), Qt.NoButton if kind == QEvent.MouseMove else Qt.LeftButton, held, Qt.NoModifier))
        pump(0.1)
    c.editor._js("window.elucida.tools.choose('select')")
    assert until(lambda: c.editor.dirty or "<b " in Path(c.editor.path).read_text(encoding="utf-8"), 10)
    assert c.save()
    prof = ws.host.tab.pages.prof
    stored = Path(prof["composition"])
    files = {p.name: p.read_bytes() for p in stored.parent.glob("reaction_path.*")}
    assert [a["kind"] for a in PC.composition_metadata(ws.host)[1]["assets"]].count("profile") == 2
    state, pro = json.dumps(prof, sort_keys=True, default=str), SIDOC.Project(bench.pub)
    _w, _f, lines0, axes0 = _svg_facts(stored.with_suffix(".svg"))
    assert len(axes0) == 2
    kinds = ["svg", "png", "pdf"]
    got = EXP.source(w).run(kinds, "view")
    plain = next(p for p in got if p.suffix == ".svg")
    assert plain.read_bytes() == stored.with_suffix(".svg").read_bytes(), "ohne Stil: die gespeicherte Zeichnung"
    try:
        for name, width in (("acs", 84.7), ("nchem", 89.0), ("elsevier", 90.0)):
            vals = dict(PRE.values("style", name), width=width)
            pro.change(D.set_choice(pro.current(), "style", vals))
            got = {p.suffix: p for p in EXP.source(w).run(kinds, "view")}
            assert (".tif" in got) == bool(vals.get("tiff")), (name, sorted(got))
            mm, fonts, lines, axes = _svg_facts(got[".svg"])
            assert abs(mm - width) < 0.2, (name, mm)
            lo, hi = vals["font_min"], vals.get("font_max") or 99
            assert all(lo - 0.02 <= v <= hi + 0.02 for fs in fonts for v in fs) and fonts[0], (name, lo, hi, fonts)
            if vals.get("line_min"):
                assert min(lines) >= vals["line_min"] - 0.005 > min(lines0) * mm / _w, (name, lines, lines0)
            assert all(abs(a - b) < 0.5 for p, q in zip(axes, axes0) for a, b in zip(p, q)), (name, axes, axes0)
            with Image.open(got[".png"]) as im:
                assert im.info["dpi"][0] >= 299 and abs(im.width / im.info["dpi"][0] * 25.4 - width) < 0.5, (name, im.size, im.info)
                im.convert("RGB").save(bench.out / f"pfad_{name}.png")
            assert {p.name: p.read_bytes() for p in stored.parent.glob("reaction_path.*")} == files, "gespeicherte Zeichnung verändert"
            assert json.dumps(prof, sort_keys=True, default=str) == state, "Einstellungen des Diagramms verändert"
        with PRE.drawing(SIDOC.chosen(ws.host, "style"), word=True):       # Gesamt-SI
            blocks = PRE.fit_blocks(RP.si_blocks(w, bench.pub), PRE.active())
        pic = next(b for b in blocks if b[0] == "image")
        seen = PRE.facts(pic)
        assert abs(pic[2] - 9.0) < 0.03 and seen["font"] >= 6.98 and seen["vector"], (pic, seen)
        col = SIDOC.collector(w, bench.pub, [], None)
        out, rep = col.blocks()
        wide = [b[2] for b in out if b[0] == "image" and "composition" in str(b[1])]
        assert wide and max(wide) < 9.03, wide
    finally:
        while pro.undo():
            pass
    plain_si = next(b for b in RP.si_blocks(w, bench.pub) if b[0] == "image")
    assert plain_si[2] > 15 and Path(plain_si[4]) == stored.with_suffix(".svg"), plain_si
    w.close_project()
    report.append("Composition of a reaction path in the figure style: width, fonts and lines within the publisher's limits in export and SI, "
                  "plot areas stay in place, TIFF, stored drawing untouched: OK")


def si_pointer(bench, report):
    """Seite „SI-Aufbau“ einer Verbindung nennt die Gesamt-SI, sobald sie zu einem Projekt gehört; die Karte der Projektseite heißt so."""
    import shutil

    from elucida.app.i18n import TEXTS, T
    w = bench.win
    solo = bench.out / "Einzeln"
    shutil.copytree(bench.prj, solo)
    for folder, inside in ((bench.prj, True), (solo, False)):
        w.close_project()
        if inside:
            w.open_publication(bench.pub)
        else:
            w.close_publication()
        assert w.open_project(folder, ask=False, recent=False)
        w.show_tab("export")
        w.export_tab.show_page(1)
        pump(0.3)
        head = w.export_tab.si_head
        assert (w.publication_dir is not None) == inside and (T("si_page_whole") in head.text()) == inside, (inside, head.text())
        assert head.isVisible() and head.height() >= head.fontMetrics().height() * (2 if inside else 1), head.height()
    en = [k for k, v in TEXTS.items() if "combined si" in str(v[1]).lower()]
    assert not en, f"zwei Namen für die Gesamt-SI: {en}"
    w.close_project()
    report.append("SI page of a compound points to the complete SI of its project; one name for it: OK")


# Meldungen des Editors, die unsere Werkzeuge auslösen (Wortlaut in reshiki_bg.wasm): jede muss übersetzt erscheinen
EDITOR_TEXTS = (
    "No compatible attachment: match elements and an eligible bond, with room for the new bonds.",
    "Choose a plain single/double bond or a compatible aromatic ring edge.", "Can't fuse to this bond", "Can't place the ring here",
    "Chain overlaps an atom \u00b7 Release on an endpoint to connect, or change direction", "Chain would repeat an existing bond",
    "Drag from a bonded explicit H to an existing acceptor", "Drag from a bonded H to an N, O, F or S acceptor",
    "Drag away from the starting atom to add a bond", "This symbol is a drawing annotation. Use free placement; explicit H bonds carry stereochemistry.",
    "Choose a piece in the Equipment panel", "Choose an icon in the Icons panel", "Click the drawing to place. Esc cancels.",
    "Click again to add another copy. Esc stops.", "Select something first")


def drawing_hints(bench, report):
    """Keine englische Hinweiszeile im Zeichenfeld, die Meldungen unserer Werkzeuge in der Sprache der App."""
    import json

    import elucida
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    from elucida.app import drawing_editor as DE, i18n, project as PRJ
    wasm = (elucida.ROOT / "assets" / "reshiki" / "editor" / "dist" / "editor" / "reshiki_bg.wasm").read_bytes()
    gone = [x for x in EDITOR_TEXTS if x.encode("utf-8") not in wasm]
    assert not gone, f"neue Fassung des Editors, Meldungen anders: {gone}"
    f = bench.out / "hinweis.cdxml"
    f.write_text(PRJ.EMPTY_CDXML, encoding="utf-8")
    was, seen = i18n.get_lang(), {}
    try:
        for lang in ("de", "en"):
            i18n.set_lang(lang)
            ed = DE.DrawingEditor()
            if ed.view is None:
                report.append("Hints of the drawing editor: no drawing editor here, skipped")
                return
            ed.resize(900, 560)
            ed.show()
            ed.open_path(f)
            try:
                assert until(lambda: ed.ready and ed.path, 60), ed.status.text()
                ed.autosave.timeout.disconnect()
                if not ed.editable:
                    report.append("Hints of the drawing editor: no WebGL 2 here, skipped")
                    return
                line = "document.getElementById('reshiki-editor-status')"
                for raw in EDITOR_TEXTS:
                    for _ in range(40):                          # direkt nach dem Öffnen schreibt der Editor selbst noch in die Zeile
                        got = ed._js(f"(async () => {{ const s = {line}, was = s.textContent; s.textContent = {json.dumps(raw + ' · No selection')}; "
                                     "await new Promise((r) => setTimeout(r, 30)); const t = document.querySelector('#bars .say').textContent; s.textContent = was; return t; })()")
                        if got:
                            break
                        pump(0.25)
                    assert got and not got.startswith("m_") and (lang == "en" or raw not in got), (lang, raw, got)
                    seen.setdefault(raw, set()).add(got)
                # Ring schwebt: der Editor schreibt seine Hinweiszeile unten ins Zeichenfeld, unsere Fläche liegt darüber
                ed._js("window.elucida.tools.choose('benzene')")
                view = ed.view.focusProxy() or ed.view
                for dx in (0, 3, 6):
                    at = QPointF(view.width() * 0.6 + dx, view.height() * 0.4)
                    QApplication.sendEvent(view, QMouseEvent(QEvent.MouseMove, at, QPointF(view.mapToGlobal(at)), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
                    pump(0.1)

                def strip():
                    im = ed.view.grab().toImage()
                    k = im.width() / ed.view.width()
                    return {im.pixel(int(x * k), int((ed.view.height() - y) * k)) for x in range(116, ed.view.width() - 12, 2) for y in range(50, 78, 2)}
                assert len(strip()) == 1, "Hinweiszeile des Editors sichtbar"
                ed._js("(() => { const s = document.createElement('style'); s.textContent = '#bars .foot::before{display:none}'; document.head.append(s); return true; })()")
                assert until(lambda: len(strip()) > 1, 10), "die Prüfung sieht die Hinweiszeile nicht (Editor zeigt sie nicht mehr?)"
            finally:
                ed.close()
                ed.deleteLater()
                pump(0.1)
    finally:
        i18n.set_lang(was)
    assert all(len(v) == 2 for v in seen.values()), seen
    report.append("Hints of the drawing editor: no English line in the drawing, its messages in the language of the app (German and English): OK")


def demo_precursor(bench, report):
    """Vorstufe S2 des Beispielprojekts: Overlay, CV und DFT sind gefüllt; die irreversible Welle hat keine Rückwelle und kein E½."""
    import numpy as np

    from elucida.app import demo_precursor as DPC
    from elucida.app import exporting as EXP
    for rate in (50.0, 100.0, 400.0):                        # Modell gegen bekannte Theorie: i_p = 0.496·a·√(αf·v), E_p bei ep
        (cyc,), _t = DPC.irreversible_cv(1.0, 20.0, rate, 0.2, 1.5)
        e, i = cyc
        up = i[:int(np.argmax(e)) + 1] - 1.4e-3 * rate - 0.4 * (e[:int(np.argmax(e)) + 1] - 0.2)
        k = int(np.argmax(up))
        want = 0.4958 * 20.0 * np.sqrt(0.5 * 96485.332 / (8.314462 * 298.15) * rate / 1000.0)
        assert abs(e[k] - 1.0) < 0.01 and abs(up[k] / want - 1) < 0.02, (rate, e[k], up[k], want)
    w = bench.win
    w.open_publication(bench.pub)
    assert w.open_project(bench.pub / "S2", ask=False, recent=False)
    for key in ("overlay", "cv", "dft"):
        w.show_tab(key)
        assert until(lambda: not EXP.source(w).missing()), (key, EXP.source(w).missing())
    w.show_tab("cv")
    t = w.cv_tab
    assert until(lambda: bool(t.results)), "CV of S2 without results"
    (r,) = t.results                                         # ohne Rückpeak: rot in der Tabelle, nirgends ausgewertet
    assert r["invalid"] and not r["bl_fail"] and abs(r["epa"] + r["offset"] - DPC.E_IRR) < 0.01, r
    assert not [x for x in t.F.ax.texts if "{1/2}" in x.get_text()] and "<i>E</i><sub>1/2</sub> =" not in t.methods_text(), t.methods_text()
    w.show_tab("dft")
    e = w.dft_tab.entry()
    assert len(w.dft_tab.orbpanel.rows(e)) == 4 and w.dft_tab.orbpanel.on(e)
    w.close_project()
    report.append("Example project: overlay, CV (irreversible: row marked red, its value used nowhere) and DFT with orbital overview of the precursor: OK")


def run(section, report, out, pub):
    """Aufruf am Ende von `selftest.selftest`. pub: Funktion (Fenster, Ordner) -> Projektordner."""
    b = None

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "v210s", pub)
        return b
    try:
        with section:
            # v210s: Reaktionsschema als ChemDraw-Objekt
            scheme_object(bench(), report)
        with section:
            # v210s: Zeichenfläche eines Reaktionspfads im Bildstil der SI
            path_style(bench(), report)
        with section:
            # v210s: Hinweis auf die Gesamt-SI
            si_pointer(bench(), report)
        with section:
            # v210s: Hinweise des Zeicheneditors in der Sprache der App
            drawing_hints(bench(), report)
        with section:
            # v210s: Beispielprojekt, Tabs der Vorstufe S2
            demo_precursor(bench(), report)
    finally:
        if b is not None:
            b.close()
    pump(0.1)
