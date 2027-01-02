"""elucida/selftest_exports.py – jede Auswertung in allen Formaten exportieren und die Dateien inhaltlich prüfen
(Selbsttest-Gruppe „exports“ und Werkzeug `tools/check_exports.py`).

Eigenes Fenster mit der neuen Oberfläche, eigene Einstellungen, Kopie des Beispielprojekts; das Projekt bekommt eine
zweite Verbindung mit denselben erfundenen Daten, damit jede Vergleichsart etwas zu vergleichen hat. Die Prüfungen
selbst stehen in `export_checks.py`."""
import contextlib
import os
import shutil
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from elucida import export_checks as CHECK

TABS_ = ("compound", "syn", "nmr", "irms", "hrms", "hplc", "eps", "uvkin", "fluo", "overlay", "cv", "sec", "hcell", "epr", "xray", "dft", "other")
COMPARE = ("cv", "spectra:eps", "spectra:abs_norm", "spectra:em", "spectra:abs_em", "spectra:ir", "spectra:epr", "spectra:epr_g",
           "spectra:sec", "spectra:td", "nmr", "hcell", "uvkin", "curves:chrom", "curves:hrms", "xy", "mo", "geo", "table", "panels")
PARTS = TABS_ + tuple("cmp:" + k for k in COMPARE) + ("path", "faults")
SLOW = ("dft", "epr", "path", "cmp:spectra:abs_norm", "cmp:spectra:em", "cmp:spectra:epr_g", "cmp:spectra:sec")   # nur im Werkzeug


def pump(sec=0.3):
    t0 = time.time()
    while time.time() - t0 < sec:
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        time.sleep(0.01)


def until(cond, limit=15.0, step=0.05):
    """Ereignisse verarbeiten, bis cond() gilt, höchstens limit s -> cond(). Für alles, was eintreten muss (Zeichnen über einen
    Timer, Rückgängig-Schritt): auf einem langsamen Rechner dauert es länger, ausbleiben darf es nicht."""
    t_end = time.time() + limit
    pump(step)
    while not cond() and time.time() < t_end:
        pump(step)
    return cond()


def two_resolutions(canvas, folder):
    """Abbildung mit 200 und 600 dpi gespeichert (darunter rundet matplotlib Schriftbreiten auf ganze Pixel) -> Mängel."""
    pics, box = [], canvas.figure.get_tightbbox(canvas.get_renderer()).padded(0.05)      # Rand wie beim Export (`F.export`)
    for dpi in (200, 600):
        f = folder / f"aufloesung_{dpi}.png"
        canvas.figure.savefig(f, dpi=dpi, facecolor="white", bbox_inches=box)
        pics.append(CHECK.png_picture(f))
    return CHECK.compare(*pics, "200 dpi gegen 600 dpi")


class Bench:
    """Fenster mit Kopie des Beispielprojekts. pub: Funktion (Fenster, Ordner) -> Projektordner (Selbsttest: Vorlage)."""

    def __init__(self, out, pub=None, lang="de"):
        from elucida.app import main_window as MW
        from elucida.app import project as PRJ
        from elucida.app.i18n import get_lang
        from elucida.core import gpu3d, images, uvvis
        self.out, self.MW, self.PRJ = Path(out), MW, PRJ
        shutil.rmtree(self.out, ignore_errors=True)
        self.out.mkdir(parents=True)
        self.keep = (MW.SETTINGS_FILE, get_lang(), PRJ.to_trash)
        self.logs = [(m, m.LOG) for m in (uvvis, images, gpu3d)]      # jedes Fenster nimmt die Meldungen an sich
        MW.SETTINGS_FILE = self.out / "settings.ini"
        PRJ.to_trash = self._trash                              # nie den Papierkorb des Rechners füllen
        self.trashed = []
        self.win = w = MW.MainWindow()
        w.settings.setValue("ui/panel_cv", True)
        w.settings.setValue("update_auto", False)
        w.resize(1200, 800)
        w.switch_lang(lang)
        w.show()
        self.pub = Path((pub or (lambda win, d: win.open_demo_publication(d)))(w, self.out / "Projekt"))
        self.prj = self.pub / "S3"
        self.compare_ready, self.numbers = False, 0            # numbers: Zahlen der Anzeige, in den Dateien gesucht

    def _trash(self, p):
        self.trashed.append(Path(p))
        Path(p).unlink(missing_ok=True)
        return True

    def close(self):
        import shiboken6
        with contextlib.suppress(Exception):
            self.win.close()
            if "elucida.app.drawing_editor" in sys.modules:
                sys.modules["elucida.app.drawing_editor"].release_pages(QApplication.instance())
            shiboken6.delete(self.win)
        pump(0.3)
        self.MW.SETTINGS_FILE, lang, self.PRJ.to_trash = self.keep
        for m, log in self.logs:                               # sonst meldeten spätere Abschnitte an das gelöschte Fenster
            m.LOG = log
        from elucida.app import i18n as I18N
        if I18N.get_lang() != lang:
            I18N.set_lang(lang)

    # -- exportieren und prüfen
    def export(self, scope, folder):
        """Gezeigte Ansicht oder alles in allen Formaten -> (Dateien, Mängel)."""
        from elucida.app import exporting as EXP
        from elucida.app import export_popup as POP
        w, src = self.win, EXP.source(self.win)
        b = POP.export_button(w)
        bad = [] if b is not None and b.isEnabled() and b.isVisibleTo(w) else ["kein sichtbarer Knopf „Exportieren“"]
        miss, view = src.missing(), src.view()
        if miss:
            return [], bad + [f"nichts zu exportieren: {miss}"]
        if scope == "view" and view is None:
            return [], bad
        want = set(view[1] if scope == "view" else src.ALL)
        shown = self.shown_tables(src) if scope == "view" and view[0] == "table" else []
        self.numbers += len(CHECK.numbers(c for r in shown for c in r))
        files = src.run([k for k in EXP.KINDS if k in want], scope)
        if not files:
            return [], bad + [f"kein Export: {w.last_notice[0] if w.last_notice else '?'}"]
        bad += CHECK.check_files(files)
        got = {EXP.kind_of(f) for f in files}
        if scope == "all" or view[0] != "text":
            bad += [f"angeboten, aber nicht geschrieben: {k}" for k in sorted(want - got)]
        for f in files:                                        # Zahlen der Anzeige stehen in Excel und auf der Folie
            if shown and f.suffix in (".xlsx", ".pptx"):
                bad += CHECK.same_numbers(shown, f)
        st = Path(src.folder()) / ".elucida" / "export"
        if (st / "all").exists():
            bad.append("Zwischenordner nicht aufgeräumt")
        return files, bad

    @staticmethod
    def shown_tables(src):
        out = []
        for g in src.shown_grids():
            for r in range(g.rowCount()):
                if not g.isRowHidden(r):
                    out.append([g.item(r, c).text() for c in range(g.columnCount()) if not g.isColumnHidden(c) and g.item(r, c)
                                and g.horizontalHeaderItem(c) is not None and g.horizontalHeaderItem(c).text()])
        return out

    def twice(self, t):
        """Zweimal hintereinander gezeichnet: gleiches Bild, gleicher Stand (eine Größe, die beim Zeichnen zurück in den Stand
        geschrieben wird, änderte sich sonst jedes Mal). Und mit zwei Auflösungen gespeichert: gleiches Bild (Lagen oder
        Ausschnitte in Pixeln stimmten nur bei der dpi, mit der gezeichnet wurde). -> Mängel"""
        import json
        import numpy as np
        from elucida.core import orbitals as ORB
        w, got = self.win, []
        if not callable(getattr(t, "render", None)):
            return []
        for _ in range(3):                                     # das erste Bild zählt nicht: es folgt auf eine andere Ansicht
            t.render()
            t0 = time.time()
            pump(0.1)
            while ORB.busy() and time.time() - t0 < 30:
                pump(0.1)
            c = getattr(getattr(getattr(t, "F", None), "fig", None), "canvas", None)
            if not hasattr(c, "buffer_rgba"):
                return []
            c.draw()
            got.append((np.asarray(c.buffer_rgba()).astype(int), json.dumps(w.get_state() if t is w else t.st, sort_keys=True, default=str)))
        (a, s1), (b, s2) = got[1:]
        n = int((np.abs(a - b).max(2) > 8).sum()) if a.shape == b.shape else -1
        return ([f"zweites Zeichnen ergibt ein anderes Bild ({n} Pixel)"] if n else []) + (["zweites Zeichnen ändert den Stand"] if s1 != s2 else []) \
            + two_resolutions(c, self.out)

    # -- Tabs einer Verbindung
    def tab(self, key):
        """-> {Ansicht: (Dateien, Mängel)}"""
        w = self.win
        if w.project_dir is None or Path(w.project_dir) != self.prj:
            w.open_project(self.prj, ask=False, recent=False)
            pump(0.5)
        w.show_tab(key)
        pump(0.6)
        res = {}
        if key not in ("compound", "syn", "nmr"):
            t = None if key == "eps" else getattr(w, w._tab_spec(key)[0])
            rt = w.tabs if key == "eps" else getattr(t, "right_tabs", None)
            res["zweimal gezeichnet"] = [], self.twice(w if key == "eps" else t)
            for i in range(rt.count()) if rt is not None else ():
                if not (rt.isTabVisible(i) or i in getattr(rt, "overflow", ())):
                    continue
                rt.setTabVisible(i, True)
                rt.setCurrentIndex(i)
                pump(0.3)
                res[rt.tabText(i)] = self.export("view", self.prj)
            if rt is not None:
                rt.setCurrentIndex(0)
                pump(0.2)
        res["alles"] = self.export("all", self.prj)
        if key == "other":                                     # fertiges Bild des Nutzers, unverändert übernommen
            res = {v: (fs, [m for m in ms if " dpi" not in m]) for v, (fs, ms) in res.items()}
        return res

    # -- Vergleiche
    def _publication(self):
        """Projekt öffnen; zweite Verbindung S4 mit denselben Daten, Stand aller Verbindungen."""
        from elucida.app import publication as PUB
        w = self.win
        if not self.compare_ready:
            w.save_project() if w.project_dir else None
            s4 = self.pub / "S4"
            shutil.copytree(self.prj, s4, ignore=shutil.ignore_patterns("figures", "tables", "SI"))
            st = self.PRJ.load(s4)
            st.setdefault("compound", {})["name"] = "S4"
            self.PRJ.save(s4, st)
            d = PUB.load(self.pub)
            d["compounds"] = list(d["compounds"]) + ["S4"]
            PUB.save(self.pub, d)
        w.open_publication(self.pub)
        pump(0.5)
        cp = w.pub_page.compare_page
        w.pub_page.project_tabs.setCurrentWidget(cp)
        self.compare_ready = True
        return cp

    def compare(self, spec):
        cp = self._publication()
        kind, _, content = spec.partition(":")
        if kind == "panels":
            for k in ("cv", "hcell"):
                self._new(cp, k, "")
            us = [cp.items()[-2]["uid"], cp.items()[-1]["uid"]]
            cp.add("panels")
            pump(0.4)
            for u in us:
                cp.tab.add_panel(u)
                pump(0.4)
        else:
            self._new(cp, kind, content)
        res = {"zweimal gezeichnet": ([], self.twice(cp.tab))}
        rt = cp.tab.right_tabs
        for i in range(rt.count()):
            if rt.isTabVisible(i):
                rt.setCurrentIndex(i)
                pump(0.3)
                res[rt.tabText(i)] = self.export("view", self.pub)
        rt.setCurrentIndex(0)
        res["alles"] = self.export("all", self.pub)
        cp.save()
        return res

    def _new(self, cp, kind, content):
        cp.add(kind)
        pump(0.4)
        if content:
            cp.item["st"]["content"] = content
        if kind == "table":
            cp.item["st"]["table"]["cols"] = [
                {"id": f"c{i}", "kind": "auto", "key": k, "group": g} for i, (k, g) in enumerate(
                    (("formula", ""), ("mw", ""), ("uv_lam", "UV-Vis"), ("uv_eps", "UV-Vis")))]
        cp.build()
        pump(0.4)
        if not cp.tab.btn_refresh.isHidden():
            cp.refresh_snapshots()
            pump(0.8)
        cp.save()

    # -- Reaktionspfad
    def path(self):
        from elucida.app import publication as PUB
        w = self.win
        w.open_publication(self.pub)
        pump(0.3)
        item = PUB.load(self.pub)["reaction_paths"][0]
        w.pub_page.open_path(item)
        pump(2)
        ws, res = w.pub_page.path_workspace, {}
        for i, (_w, _i, name) in enumerate(ws.pages()):
            ws.go(i)
            pump(0.8)
            res[name] = self.export("view", self.pub)
        ws.go(0)
        pump(0.3)
        res["alles"] = self.export("all", self.pub)
        return res

    # -- Störungen
    def faults(self):
        """Wiederholt, abgebrochen, Zieldatei offen oder schreibgeschützt, Ordner nicht anlegbar, sehr lange Namen, Umlaute:
        klare Meldung, kein Absturz, die vorherigen Dateien bleiben vollständig."""
        from elucida.app import exporting as EXP
        w, res = self.win, {}
        w.open_project(self.prj, ask=False, recent=False)
        pump(0.3)
        w.show_tab("cv")
        pump(0.5)
        kinds = ["svg", "png", "pptx", "csv"]
        run = lambda: EXP.source(w).run(kinds, "all")                                              # noqa: E731
        text = lambda: w.last_notice[0] if w.last_notice else ""                                   # noqa: E731
        state = lambda fs: {f: f.read_bytes() for f in fs}                                         # noqa: E731
        self.trashed.clear()
        first = run()
        again = run()
        res["wiederholt"] = first, ([] if sorted(first) == sorted(again) else ["andere Dateien beim zweiten Mal"]) \
            + ([f"alte Datei mit anderem Namen: {p.name}" for p in self.trashed])
        before = state(first)

        def kept(names):
            bad = [f"{f.name} verändert" for f, b in before.items() if not f.is_file() or f.read_bytes() != b]
            t = text()
            return bad + ([] if any(n in t for n in names) else [f"Meldung nennt den Grund nicht: {t!r}"]) \
                + (["Zwischenordner nicht aufgeräumt"] if (self.prj / ".elucida" / "export" / "all").exists() else [])
        last = sorted(first)[-1]
        if sys.platform == "win32":
            with open(last, "rb"):                             # wie in PowerPoint oder Word geöffnet
                got = run()
            res["Zieldatei offen"] = [], kept([last.name]) + (["trotzdem Erfolg gemeldet"] if got else [])
        if not hasattr(os, "geteuid") or os.geteuid():         # root darf alles schreiben
            last.chmod(0o444)
            try:
                got = run()
                res["Zieldatei schreibgeschützt"] = [], kept([last.name]) + (["trotzdem Erfolg gemeldet"] if got else [])
            finally:
                last.chmod(0o644)
        real = EXP.TabSource.write

        def broken(src, base):
            real(src, base)
            raise RuntimeError("invented failure")
        EXP.TabSource.write = broken
        try:
            got = run()
        finally:
            EXP.TabSource.write = real
        res["abgebrochen"] = [], kept(["invented failure"]) + (["trotzdem Erfolg gemeldet"] if got else [])
        figs, away = self.prj / "figures", self.prj / "figures_away"
        figs.rename(away)
        figs.write_text("keine Mappe", encoding="utf-8")          # Ordner lässt sich nicht anlegen
        try:
            got = run()
            bad = [] if not got and text() else ["Ordner nicht anlegbar: keine Meldung"]
            bad += [] if figs.read_text(encoding="utf-8") == "keine Mappe" else ["fremde Datei „figures“ überschrieben"]
        finally:
            if figs.is_file():
                figs.unlink()
            elif figs.is_dir():
                shutil.rmtree(figs)
            away.rename(figs)
        res["Ordner nicht anlegbar"] = [], bad
        old = w.compound.get("name")
        for title, name in (("Umlaute und Sonderzeichen", "Größe <b>ä</b>/β: 5?"), ("sehr langer Name", "Verbindung " * 40)):
            w.compound["name"] = name
            files = run()
            res[title] = files, (CHECK.check_files(files) if files else [f"kein Export: {text()}"])
        w.compound["name"] = old
        cp = self._publication()                                # „NUL.svg“ wäre unter Windows ein Gerät
        self._new(cp, "cv", "")
        cp.rename("NUL")
        pump(0.4)                                               # der Umbenennung folgt ein Neuaufbau der Ansicht
        files = EXP.source(w).run(kinds, "all")
        res["Vergleich „NUL“"] = files, CHECK.check_files(files) if files else [f"kein Export: {text()}"]
        return res

    def part(self, name):
        if name == "faults":
            return self.faults()
        if name == "path":
            return self.path()
        return self.compare(name[4:]) if name.startswith("cmp:") else self.tab(name)


def checker_works(folder):
    """Erkennt die Prüfung Schäden? Heile Abbildung ohne Mangel; fehlende Kurve, fehlender Clip, Text statt Pfaden, leeres
    Bild und falsche Zahl in der Tabelle müssen auffallen."""
    import re
    import matplotlib
    import numpy as np
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.transforms import Bbox
    from elucida.core import tables as TBL
    from elucida.core.images import save_paths
    folder.mkdir(parents=True, exist_ok=True)
    fig = Figure(figsize=(5, 3.5))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    x = np.linspace(0, 10, 200)
    ax.plot(x, np.sin(x), "k", x, x - 2, "r")                 # Gerade läuft weit aus dem gezeigten Bereich
    ax.set_xlim(2, 8)
    ax.set_ylim(-1.2, 1.2)
    fs = [folder / f"heil.{e}" for e in ("svg", "pdf", "png")]
    for f in fs:
        save_paths(fig, f, dpi=300)
    assert not CHECK.check_files(fs), CHECK.check_files(fs)
    raw, png = fs[0].read_text(encoding="utf-8"), fs[2]
    assert not two_resolutions(fig.canvas, folder), two_resolutions(fig.canvas, folder)
    line, clip = ax.lines[0], Bbox(ax.bbox.extents.reshape(2, 2))       # Ausschnitt in Pixeln: gilt nur für fig.dpi
    line.set_clip_box(clip)
    assert any("fehlt etwas" in m or "zu viel" in m for m in two_resolutions(fig.canvas, folder))
    line.set_clip_box(ax.bbox)

    def found(name, svg):
        a = folder / f"{name}.svg"
        a.write_text(svg, encoding="utf-8")
        shutil.copyfile(png, folder / f"{name}.png")
        return CHECK.check_files([a, folder / f"{name}.png"])
    curve = max(re.findall(r"<path [^>]*clip-path[^>]*/>", raw, re.S), key=len)
    assert any("fehlt etwas" in m for m in found("ohne_kurve", raw.replace(curve, "")))
    assert any("zu viel" in m for m in found("ohne_clip", re.sub(r'clip-path="[^"]*"', "", raw)))
    assert any("leer" in m for m in found("leer", re.sub(r"<g .*</g>", "", raw, flags=re.S)))
    with matplotlib.rc_context({"svg.fonttype": "none"}):
        fig.savefig(folder / "schrift.svg")
    assert any("Text statt Pfaden" in m for m in CHECK.check_files([folder / "schrift.svg"]))
    t = TBL.write_csv(folder / "zahlen.csv", ["a", "b"], [[1.5, 2.25], [3.0, 4.0]])
    assert not CHECK.same_numbers([["1.5", "2.25"], ["3", "4"]], t) and CHECK.same_numbers([["1.5", "2.26"]], t)


def run(section, report, out, pub=None, parts=None):
    """Abschnitte des Selbsttests, je Tab, Vergleichsart und Störung einer."""
    b = None
    try:
        with section:
            checker_works(Path(out) / "exports_checker")
            report.append("exports: the check finds a missing curve, a missing clip, live text, an empty figure, a wrong number, a clip in pixels: OK")
        with section:
            b = Bench(Path(out) / "exports", pub)
            report.append("exports: window with the example project: OK")
        for name in parts or [p for p in PARTS if p not in SLOW]:
            with section:
                assert b is not None, "kein Fenster (voriger Abschnitt)"
                res = b.part(name)
                bad = [f"{v}: {m}" for v, (_, ms) in res.items() for m in ms]
                assert not bad, bad[:12]
                n = len({f for fs, _ in res.values() for f in fs})
                assert n, "keine Datei"
                report.append(f"exports {name}: {len(res)} views, {n} files read back: OK")
        with section:
            assert parts or b.numbers > 100, f"nur {b.numbers} angezeigte Zahlen verglichen"
            report.append(f"exports: {b.numbers} displayed numbers found in Excel and on the slides: OK")
    finally:
        if b is not None:
            b.close()
