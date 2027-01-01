"""elucida/selftest_v210_tempo.py - Selbsttest-Gruppe „v210_tempo“: was die App schnell hält und was dabei nicht kaputtgehen darf.
Keine Zeitgrenzen (die schwanken je Rechner), sondern Aufbau: was beim Start geladen wird, was gepuffert ist und wann ein Puffer
verfällt, abgebrochene Exporte, Vorarbeit in Pausen. Erfundene Daten. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

from elucida.selftest_exports import Bench, pump

HEAVY = ("rdkit", "cv2", "onnxruntime", "rembg", "scipy.optimize", "scipy.ndimage", "docx", "openpyxl", "pymupdf", "skimage",
         "PySide6.QtWebEngineCore")


def start_imports(report):
    """Ein frischer Prozess: das Hauptfenster-Modul lädt nichts Schweres. Nur aus dem Quelltext (die gebaute App hat kein Python)."""
    from elucida import ROOT
    if getattr(sys, "frozen", False):
        return report.append("Start: imports checked from source only: OK")
    code = ("import sys; import elucida.app.main_window; "
            f"print('HEAVY', [m for m in {HEAVY!r} if m in sys.modules])")
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "PYTHONPATH": str(ROOT), "QT_QPA_PLATFORM": "offscreen"})
    line = next((x for x in r.stdout.splitlines() if x.startswith("HEAVY")), r.stderr[-800:])
    assert line == "HEAVY []", line
    report.append("Start: no heavy package is imported before the window: OK")


def caches(report):
    import matplotlib
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.font_manager import FontManager, fontManager
    from elucida.core import mathcache

    def picture(font, text=r"$\mathdefault{10^{-5}}\ \mathit{E}_{1/2}$", size=12):
        fig = Figure(figsize=(2, 1), dpi=80)
        c = FigureCanvasAgg(fig)
        with matplotlib.rc_context({"mathtext.fontset": font}):
            fig.text(0.1, 0.4, text, fontsize=size)
            c.draw()
        return hashlib.sha1(np.asarray(c.buffer_rgba()).tobytes()).hexdigest()
    mathcache.install()
    a, b = picture("dejavusans"), picture("stix")
    assert a != b and picture("dejavusans") == a and picture("stix") == b and picture("stix", size=14) != b
    raw = FontManager.findfont
    raw = getattr(raw, "__wrapped__", raw)
    for fam in ("DejaVu Sans", "Arial", "Times New Roman", "no such font"):
        for size in (6, 11.5, 30):
            p = matplotlib.font_manager.FontProperties(family=fam, size=size, weight="bold")
            assert str(fontManager.findfont(p)) == str(raw(fontManager, p)), (fam, size)
    report.append("Typeset formulas and font lookups kept between drawings follow font, size and settings: OK")


def couple_copies(report):
    from elucida.tabs import cv as CV
    from elucida.app import demo as DEMO
    cyc, _t = DEMO.cv_cycles([(0.3, 20.0)], 100, -0.4, 1.0, cycles=1, step=0.002)
    c = {"E": cyc[0][0], "I": cyc[0][1]}
    a, b = CV.couple_of(c, -0.4, 1.0), CV.couple_of(c, -0.4, 1.0)
    assert a and repr(a) == repr(b) == repr(CV.analyze_couple(np.asarray(c["E"], float), np.asarray(c["I"], float), -0.4, 1.0)), a
    a["marker"] = 1
    assert "marker" not in CV.couple_of(c, -0.4, 1.0)
    d = dict(c, E=np.asarray(c["E"], float) + 0.05)
    assert abs(CV.couple_of(d, -0.35, 1.05)["e12"] - b["e12"] - 0.05) < 1e-6, "changed data must be searched again"
    report.append("CV couples: the kept result is a copy and follows the data: OK")


def raster_threads(report):
    from elucida.tabs import dft_acid as ACID
    rng = np.random.default_rng(3)
    V = rng.random((300, 1, 3)) * (180, 140, 50) + rng.normal(0, 7, (300, 3, 3))
    A = rng.random((300, 3, 4))
    got, old = set(), ACID.RASTER_THREADS
    try:
        for n in (1, 2, 5):
            ACID.RASTER_THREADS = n
            for chunk in (1_000_000, 5000):
                z, a = ACID._raster(V, A, 180, 140, chunk)
                assert np.isfinite(z).any()
                got.add(hashlib.sha1(z.tobytes()).hexdigest())
                if chunk == 5000:
                    got.add("a" + hashlib.sha1(a.tobytes()).hexdigest())
    finally:
        ACID.RASTER_THREADS = old
    assert len(got) == 2, got
    report.append("ACID picture does not depend on the number of threads: OK")


def orbital_zones(report):
    """Orbitalbild: übersprungene Zellen (sicher innen oder außen) ändern kein Byte gegenüber der Rechnung an jeder Stützstelle."""
    from elucida.core import orbitals as ORB
    r = np.random.default_rng(5)
    g = [np.linspace(-4, 4, n) for n in (34, 38, 42)]
    X, Y, Z = np.meshgrid(*g, indexing="ij")
    full, saved = ORB.Volume.zones, []
    for i in range(6):
        d = sum(r.choice([-1, 1]) * np.exp(-0.6 * ((X - a) ** 2 + (Y - b) ** 2 + (Z - c) ** 2)) * (Z - c + 0.3)
                for a, b, c in r.uniform(-2, 2, (5, 3)))
        axes = np.diag([8 / (len(x) - 1) for x in g])
        axes[0, 1] = 0.02 * (i % 2)
        R, _ = np.linalg.qr(r.standard_normal((3, 3)))
        occ = np.where(r.random((120, 120)) < 0.3, 0.2, -np.inf).astype(np.float32) if i % 3 == 0 else None
        pics = []
        for zones in (full, lambda self, iso: np.ones(self.data.size, np.int8)):
            ORB.Volume.zones = zones
            try:
                v = ORB.Volume(d + 0.05 * (i == 4) * r.standard_normal(d.shape) if zones is full else v.data, [-4] * 3, axes)
                pics.append(ORB.render(v, (0.05, 0.2, 0.4)[i % 3], R, np.zeros(3), 0.2, (-5, 5), (-5, 5), 120, 120, (1, 0.2, 0.1, 1),
                                       (0.1, 0.3, 1, 1), occ=occ))
            finally:
                ORB.Volume.zones = full
        assert pics[0].tobytes() == pics[1].tobytes() and pics[0].any(), i
        saved.append(float((v.zones(0.2) != 1).mean()))
    assert min(saved) > 0.5, saved
    report.append("Orbital picture: cells skipped as surely inside or outside change no byte: OK")


def file_order(report, out):
    """Die Formate einer Abbildung entstehen in der gewählten Reihenfolge: ein Pfeil, der an einem anderen Text hängt (EPR, mehrere
    Ziele), liegt je nach der Auflösung der vorigen Zeichnung anders; eine andere Reihenfolge änderte das PDF."""
    from types import SimpleNamespace
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from elucida.core import uvvis
    from elucida.tabs import xray
    for cls in (xray.XrayFigure, uvvis.Figure):
        for first, more in (("pdf", ["svg", "png"]), ("svg", ["png"]), ("png", ["pdf"])):
            fig, got = Figure(figsize=(2, 1.5)), []
            FigureCanvasAgg(fig)
            fig.add_subplot().plot([0, 1])
            save = fig.savefig
            fig.savefig = lambda p, save=save, got=got, **kw: (got.append(Path(p).suffix[1:]), save(p, **kw))
            cfg = dict(output=str(Path(out) / f"tempo_order.{first}"), extra_formats=more, dpi=100, size_cm=[5, 4])
            cls.export(SimpleNamespace(cfg=cfg, fig=fig, axes_items={}, bg_face="white", bg_transparent=False))
            assert got == [first, *more], (cls.__name__, got)
    report.append("Files of one figure are written in the chosen order (positions depend on it): OK")


def pacing(report):
    from PySide6.QtWidgets import QDoubleSpinBox
    from elucida.app import pace as PACE
    from elucida.core import progress
    w = QDoubleSpinBox()
    hits = []
    t = PACE.RenderTimer(w, 300)
    t.timeout.connect(lambda: hits.append(1))
    time.sleep(0.35)
    t.start()
    assert t.interval() == PACE.CLICK_MS, t.interval()
    t.start()                                                # derselbe Klick meldet sich zweimal
    assert t.interval() == PACE.CLICK_MS
    time.sleep(0.06)
    t.start()                                                # Folge von Änderungen: nicht mittendrin
    assert t.interval() == 300
    t.stop()
    time.sleep(0.35)
    t.later()
    assert t.interval() == 300 and t.isActive()
    t.stop()
    assert not hits
    old = progress.install(lambda: None)                      # Export läuft: Vorschau wartet
    try:
        t.start()
        pump(0.1)
        assert not hits and t.isActive()
    finally:
        progress.install(old)
    pump(0.5)
    assert hits == [1], hits
    w.deleteLater()
    report.append("Drawing follows a click at once, typing and zooming after a pause: OK")


def key_order(w):
    """Felder in der Reihenfolge der Tabulatortaste."""
    out, x = [], w
    while (x := x.nextInFocusChain()) is not w and len(out) < 20000:
        out.append(x)
    return out


def building(bench, report):
    """Tab bauen: die Oberfläche entsteht von außen nach innen. Sonst berechnet Qt das Aussehen aller Felder bei jedem Umhängen neu
    (gezählt: rund 12 Meldungen je Feld, von außen nach innen rund 5)."""
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QApplication, QWidget
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    pump(0.5)

    class Count(QObject):
        n = 0

        def eventFilter(self, o, ev):
            if ev.type() == QEvent.StyleChange and o.isWidgetType():
                Count.n += 1
            return False
    f, worst = Count(w), (0, "")
    for k in ("cv", "hcell"):
        Count.n = 0
        QApplication.instance().installEventFilter(f)
        try:
            w.show_tab(k)
        finally:
            QApplication.instance().removeEventFilter(f)
        tab = w.main_tabs.currentWidget()
        worst = max(worst, (Count.n / max(1, len(tab.findChildren(QWidget))), k))
        pump(0.3)
        order = [x for x in key_order(w) if tab.isAncestorOf(x)]
        assert len(order) == len(set(map(id, order)))
    assert 0.5 < worst[0] < 8.0, worst
    report.append(f"Tabs are built from the outside in ({worst[0]:.1f} style changes per widget, 12 the other way round): OK")


def warming(bench, report):
    """Tabs in einer Pause vorbauen: kein Rückgängig-Schritt, nichts ungespeichert; Klick und Rückgängig danach wie sonst."""
    from elucida.app import warm as WARM
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("compound")
    pump(1.0)
    w.save_project()
    from elucida.core import memory
    free, calls = memory.free_gb(), []
    assert free is None or 0 < free < 10000, free
    keep, memory.free_gb, build, w.warmer.build = memory.free_gb, lambda: 1.0, w.warmer.build, calls.append
    quiet, w.warmer.quiet = w.warmer.quiet, lambda pause=None: True
    try:
        w.warmer.step()                                       # wenig Speicher frei: nichts auf Vorrat
        assert not calls and w.warmer.missing()
        memory.free_gb = lambda: 64.0
        for _ in range(4):                                    # zuerst die Karten und das Bild des ε-Tabs, falls noch ausstehend
            w.warmer.step()
            if calls:
                break
        assert len(calls) == 1 and "eps_panel" in w.__dict__ and w._eps_wait is None, calls
    finally:
        memory.free_gb, w.warmer.build, w.warmer.quiet = keep, build, quiet
    steps, dirty, warmer = len(w._undo), w._snap() != w._saved_snap, w.warmer
    todo = []
    while (k := warmer.missing()) and len(todo) < 30:
        todo.append(k)
        warmer.build(k) if k != "dft" else warmer.skip.add(k)
    web = w.__dict__.get("_nmr_web")
    assert "nmr" in todo and (web is None or web._view is None), "the web engine starts when its page is shown, not in a pause"
    assert len(todo) > 5 and not [k for k in todo if k != "dft" and not w._built(k)], todo
    pump(0.3)                                                 # ein gebauter, verborgener Tab merkt sich sein Bild erst im nächsten Durchlauf
    drawn = []
    while (t := warmer.undrawn()) is not None and len(drawn) < 30:
        drawn.append(t)
        warmer.draw(t)
    assert len(drawn) > 4 and sum(getattr(t, "F", None) is not None for t in drawn) > 4, drawn
    assert len(w._undo) == steps and (w._snap() != w._saved_snap) == dirty and not dirty
    w.show_tab("cv")
    pump(1.2)
    tab = w.cv_tab
    n = len(w._undo)
    w.undo() if n > 1 else None
    pump(0.6)
    assert w.cv_tab is tab or n > steps, "undo rebuilt a tab that had not changed"
    assert WARM._stamp(("x", str(bench.prj / "project.elucida"))) and not WARM._stamp(("x", "no such file"))
    report.append(f"Tabs built ahead in pauses ({len(todo)}) leave undo and saved state alone, none while memory is short: OK")


def saving(bench, report):
    """Vorschaubilder entstehen nach dem Speichern in Pausen, aber immer vor dem Verlassen der Verbindung."""
    from elucida.app import warm as WARM
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("cv")
    pump(1.0)
    w.cv_state["tempo_probe"] = 1
    w.autosave(force=True, later=True)
    assert w._extras is not None and (bench.prj / "project.elucida").read_text(encoding="utf-8").count("tempo_probe") == 1
    other = bench.pub / "S2"
    assert w.open_project(other, ask=False, recent=False) and w._extras is None
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.cv_state.pop("tempo_probe", None)
    w.save_project()
    w.show_tab("cv")                                          # Tab „Export“ in der laufenden App: Bilder kommen einzeln nach
    pump(1.0)
    w.cv_state["tempo_probe"] = 2
    w.autosave(force=True, later=True)
    errors, hook, sys.excepthook = [], sys.excepthook, lambda *a: errors.append(a[1])      # Fehler aus Timern werden sonst nur gedruckt
    (bench.prj / ".elucida" / "thumbs" / "cv.png").unlink(missing_ok=True)
    WARM.ON = True
    try:
        w.show_tab("export")
        cards = list(w.export_tab.cards)
        w.export_tab.set_current(len(cards) - 1)
        assert w._extras is not None
        pump(0.2)
        for _ in range(100):
            if w._extras is None:
                break
            pump(0.1)
        pump(1.0)
        assert not errors, errors
        mine = [c for c in cards if c.key == "cv" and c.idx == 0]
        assert mine and all(c.image is not None and c.stamp == (str(c.source), Path(c.source).stat().st_mtime_ns) for c in mine)
        assert w.export_tab.cards == cards and w.export_tab.current == len(cards) - 1, "cards stay while pictures follow"
        assert w._extras is None and (bench.prj / ".elucida" / "thumbs" / "cv.png").is_file()
    finally:
        WARM.ON, sys.excepthook = False, hook
    w.cv_state.pop("tempo_probe", None)
    w.save_project()
    report.append("Saving: pictures for the export tab follow in a pause and before leaving the compound: OK")


def files_of(d):
    return {p.relative_to(d).as_posix(): hashlib.sha1(p.read_bytes()).hexdigest() for k in ("SI", "figures", "tables")
            for p in (d / k).rglob("*") if p.is_file()}


def cancelling(bench, report):
    """Export abbrechen: die Dateien des vorigen Exports bleiben, keine halben; danach geht der nächste Export wie sonst."""
    from elucida.app import export_run as RUN
    from elucida.app import exporting as EXP
    from elucida.core import progress
    w, d = bench.win, bench.prj
    w.settings.setValue("si_files", "docx")
    assert w.open_project(d, ask=False, recent=False)
    w.project_dir = Path(d).as_posix()                        # anders geschrieben als im Zwischenordner gemerkt: gilt trotzdem
    real, at, said = RUN.Run.pulse, [10 ** 9], []

    def pulse(self, now=False):
        said.append(self.dialog.labelText())
        if len(said) >= at[0]:
            self.dialog.cancel()
        return real(self, now)
    keep = w.export_keys
    w.export_keys = lambda *a, **k: [x for x in keep(*a, **k) if x in ("irms", "cv")]
    RUN.Run.pulse = pulse
    try:
        out = w.export_all_tabs()
        first = files_of(d)
        assert out and all(Path(f).is_file() and Path(f).is_relative_to(d) for f in out) and len(set(said)) >= 3, said
        assert not (d / ".elucida" / "export" / "together").exists()
        w.show_tab("cv")
        pump(0.5)
        for name, act in (("all", w.export_all_tabs), ("one", lambda: w.export_key("cv")),
                          ("window", lambda: EXP.source(w).run(["svg", "png"], "view")), ("SI", w.export_si)):
            for n in (1, 4):
                said.clear()
                at[0] = n
                got = act()
                if len(said) < n:                            # kürzer als erwartet: fertig geworden
                    first = files_of(d)
                    continue
                assert not got and files_of(d) == first, (name, n, got)
                assert w.last_notice[0] and "_export_run" not in w.__dict__ and progress._handler is None, name
        at[0] = 10 ** 9
        assert w.export_si() is not False and (d / "SI" / "S3_SI.docx").is_file()
        # Gesamt-SI: danach ist die vorige Verbindung wieder offen, nichts bleibt gesperrt
        from PySide6.QtWidgets import QApplication
        target = bench.out / "gesamt.docx"
        target.write_bytes(b"old")
        for n in (1, 3, 5):
            said.clear()
            at[0] = n
            got = w.export_publication_si(bench.pub, [d, bench.pub / "S2"], ["cv", "ir"], path=target)
            assert len(said) >= n and got is None and target.read_bytes() == b"old", (n, len(said), got)
            assert Path(w.project_dir) == Path(d) and QApplication.overrideCursor() is None, n
            assert "_si_progress" not in w.__dict__ and "_export_run" not in w.__dict__ and progress._handler is None, n
        at[0] = 10 ** 9
    finally:
        RUN.Run.pulse = real
        del w.export_keys
    report.append("Cancelled export (all tabs, one tab, export window, SI, project SI): previous files unchanged, next export works: OK")


def placing(bench, report):
    """Zwischenordner von „Alles exportieren“: gilt für jede Schreibweise des Ordners; eine gesperrte Datei hält nur ihren Tab auf;
    ein Schritt aus einem Ereignis heraus bricht nichts ab."""
    from PySide6.QtCore import QTimer
    import elucida
    from elucida.app import export_run as RUN
    from elucida.core import progress
    PRJ, w, d = bench.PRJ, bench.win, bench.out / "Ablage"
    (d / "figures").mkdir(parents=True)
    (d / "figures" / "a.png").write_bytes(b"old a")
    (d / "figures" / "b.png").write_bytes(b"old b")
    stage = RUN.Placing(d)
    for p in (str(d), d.as_posix(), str(d) + os.sep, d):
        assert PRJ.export_dir(p, "figures").is_relative_to(stage.dir), p
    out = PRJ.export_dir(d.as_posix(), "figures")
    new = {k: out / f"{k}.png" for k in "abc"}
    for k, f in new.items():
        f.write_bytes(b"new " + k.encode())
    real, held = elucida.replace_file, []

    def busy(src, dst, *a, **k):
        if Path(dst).name == "a.png":
            raise PermissionError(13, "in use", str(dst))
        return real(src, dst, *a, **k)
    elucida.replace_file = busy
    try:
        said = []
        stage.later("one", lambda: said.append("one") or [])
        stage.later("two", lambda: said.append("two") or ["two"])
        lines = stage.commit({"one": [new["a"]], "two": [new["b"]]}, lambda k, ex: held.append(k))
    finally:
        elucida.replace_file = real
    got = {p.name: p.read_bytes() for p in (d / "figures").iterdir()}
    assert held == ["one"] and said == ["two"] and lines == ["two"], (held, said, lines)
    assert got == {"a.png": b"old a", "b.png": b"new b", "c.png": b"new c"}, got
    assert PRJ.export_dir(d, "figures") == d / "figures" and not stage.dir.exists()

    inner = []
    try:
        with RUN.running(w, "x", 3) as run:
            def slot():                                       # ein Ereignis, das selbst zeichnet
                run.dialog.cancel()
                progress.tick()
                inner.append(run.stopped)
            QTimer.singleShot(0, slot)
            time.sleep(0.1)
            for _ in range(20):
                run.step("y")
        raise AssertionError("not cancelled")
    except RUN.Cancelled:
        pass
    assert inner == [False], inner
    report.append("Files placed together: any spelling of the folder, a locked file holds back its tab only, nested steps never cancel: OK")


def taking_back(b, report):
    """Rückgängig von Lage und Text im Bild zeichnet nur neu: gleicher Tab, gleicher Zustand, gleiches Bild wie nach einem Neuaufbau."""
    w, seen = b.win, {}
    w.open_project(b.prj, ask=False, recent=False)

    def picture(tab):
        pump(0.05)
        tab.canvas.draw()
        return hashlib.sha1(np.asarray(tab.canvas.buffer_rgba()).tobytes()).hexdigest()
    def settled():
        pump(0.1)
        while w._restoring:
            pump(0.05)
    for key in ("cv", "hcell", "irms", "uvkin", "epr", "hrms", "fluo", "overlay", "sec", "hplc"):
        w.show_tab(key)
        pump(0.3)
        tab = w.__dict__[w._tab_spec(key)[0]]
        if tab.F is None:
            continue
        if tab.timer.isActive():
            tab.timer.stop()
            tab.render()
        w.push_undo()
        start, before = w._snap(), picture(tab)
        edits = []
        lay = tab.F.current_layout() if hasattr(tab.F, "current_layout") else {}
        k = next((k for k in lay if k != "legend" and len(lay[k]) == 2), None)
        if k is not None:
            edits.append(lambda: (tab.layout_changed({k: [lay[k][0] * 0.5 + 0.2, lay[k][1] * 0.5 + 0.2]}), tab.render()))
        edits.append(lambda: tab.set_label_over(dict(tab.label_over_all(), **{"txt:x|" + tab.F.ax.get_xlabel(): {"text": "t / h", "view": tab.label_view() or ""}})))
        if tab.label_view() is not None:
            edits.append(lambda: tab.set_extra_labels([{"id": "xlab_1", "text": "abc", "x": 0.4, "y": 0.6}]))
        for i, edit in enumerate(edits):
            edit()
            n, changed = len(w._undo), w._snap()
            assert changed != start, (key, i)
            w.undo()
            settled()
            assert w.__dict__[w._tab_spec(key)[0]] is tab, (key, i, "tab was rebuilt")
            x, y = (json.loads(v).get(key) or {} for v in (w._snap(), start))
            assert w._snap() == start and len(w._undo) == n - 1, (key, i, n, len(w._undo), {k: (x.get(k), y.get(k)) for k in {*x, *y} if x.get(k) != y.get(k)})
            assert picture(tab) == before, (key, i, "picture after undo")
            w.redo()
            settled()
            assert w._snap() == changed and w.__dict__[w._tab_spec(key)[0]] is tab, (key, i)
            w.undo()
            settled()
        seen[key] = len(edits)
        new = w.replace_tab(key)
        new.ensure_rendered()
        pump(0.2)
        assert picture(new) == before, (key, "picture of a rebuilt tab")
        new.sp_h.setValue(new.sp_h.value() + 1)                                # ein Feld: Neuaufbau wie bisher
        new.timer.stop()
        new.collect()
        new.render()
        w.undo()
        settled()
        assert w.__dict__[w._tab_spec(key)[0]] is not new and w._snap() == start, key
    assert len(seen) >= 6 and max(seen.values()) == 3, seen
    report.append(f"Undo of moved labels and own texts draws again without rebuilding the tab ({len(seen)} tabs): OK")


def undo_everywhere(b, report):
    """Rückgängig, das alle Tabs betrifft (Name der Verbindung, Schrift): nur der offene Tab entsteht gleich neu, die übrigen beim
    Zeigen; ein Textformat „nur dieser Tab“ lässt die anderen stehen."""
    w = b.win
    w.open_project(b.prj, ask=False, recent=False)
    for k in ("cv", "irms", "hcell"):
        w.show_tab(k)
        pump(0.3)
    w.irms_tab.right_tabs.setCurrentIndex(1)

    def no_tab(snap):
        return dict(json.loads(snap), tab=None)

    def settled():
        pump(0.1)
        while w._restoring:
            pump(0.05)
    w.push_undo()
    start, name = w._snap(), w.compound.get("name")
    w.set_compound({**w.compound, "name": "AB-1"})
    w.push_undo()
    changed = w._snap()
    w.undo()
    settled()
    assert no_tab(w._snap()) == no_tab(start) and w.compound.get("name") == name
    assert w._built("hcell") and not w._built("cv") and not w._built("irms"), "only the open tab is rebuilt at once"
    w.show_tab("irms")
    pump(0.3)
    assert w.irms_tab.F is not None and w.irms_tab.right_tabs.currentIndex() == 1
    w.redo()
    settled()
    assert no_tab(w._snap()) == no_tab(changed) and w._built("irms") and not w._built("hcell")
    w.undo()
    settled()
    for k in ("cv", "hcell", "irms"):
        w.show_tab(k)
        pump(0.3)
    cv, hcell, start = w.cv_tab, w.hcell_tab, w._snap()
    w.show_tab("cv")
    pump(0.2)
    w.tab_fmt["cv"] = {**w.text_format("cv"), "axis_size": 21.0}
    w.push_undo()
    assert no_tab(w._snap()) != no_tab(start)
    w.undo()
    settled()
    assert no_tab(w._snap()) == no_tab(start) and w.hcell_tab is hcell and w.__dict__["cv_tab"] is not cv
    report.append("Undo that concerns every tab rebuilds the open one, the others when shown; one tab's own font leaves the rest alone: OK")


def run(section, report, out, demo_pub):
    with section:
        start_imports(report)
    with section:
        caches(report)
    with section:
        couple_copies(report)
    with section:
        raster_threads(report)
    with section:
        orbital_zones(report)
    with section:
        file_order(report, out)
    with section:
        pacing(report)
    bench = Bench(Path(out) / "v210_tempo", demo_pub)
    try:
        for part in (building, warming, saving, cancelling, placing, taking_back, undo_everywhere):
            with section:
                part(bench, report)
    finally:
        bench.close()
