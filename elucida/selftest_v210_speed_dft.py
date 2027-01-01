"""elucida/selftest_v210_speed_dft.py - Selbsttest-Gruppe „v210_speed_dft“: was den DFT-Tab schnell hält und was dabei gleich bleiben
muss. Keine Zeitgrenzen, sondern Zählungen: was nur gefüllt, gezeichnet und gerechnet wird, wenn es zu sehen ist oder sich geändert hat.
Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import contextlib
import json
from pathlib import Path

import numpy as np

from elucida.selftest_exports import Bench, pump, until


@contextlib.contextmanager
def counted(*places):
    """Aufrufe zählen: places = (Objekt, Name) -> dict(Name: Anzahl)."""
    n, keep = {}, []

    def wrap(o, name):
        f = o.__dict__[name]
        keep.append((o, name, f))
        n[name] = 0

        def g(*a, **k):
            n[name] += 1
            return f(*a, **k)
        g.__module__, g.__qualname__ = f.__module__, f.__qualname__        # der Fingerabdruck nennt die Funktion
        setattr(o, name, g)
    for p in places:
        wrap(*p)
    try:
        yield n
    finally:
        for o, name, f in keep:
            setattr(o, name, f)


def quiet(w):
    """Warten, bis der DFT-Tab gezeichnet ist und sich nichts mehr ändert (ein beladener Rechner braucht dafür länger)."""
    from elucida.core import orbitals as ORB
    last = [None]

    def still():
        t = w.__dict__.get("dft_tab")
        if t is None or t.F is None or not hasattr(t.canvas, "renderer") or ORB.busy():
            return False
        art = getattr(t.F, "orb_art", None)
        now = (id(t.F), t.canvas.width(), t.canvas.height(), t.timer.isActive(), None if art is None else (art._key, art._want),
               [t.page_there(p) for p in t.own_pages()])
        same, last[0] = now == last[0] and not now[3] and (art is None or art._key is not None and art._want is None), now
        return same
    t = w.__dict__.get("dft_tab")
    assert until(still, 40, 0.3), ("DFT tab does not come to rest", last[0] and last[0][1:4], last[0] and last[0][5], t.F is None, t.isVisible(),
                                   hasattr(t.canvas, "renderer"), ORB.busy(), t.canvas.isVisible(), t.right_tabs.currentIndex())


def fresh(bench):
    """S3 neu geöffnet, der DFT-Tab gerade gezeigt: keine Ergebnisseite war zu sehen."""
    w = bench.win
    w.show_tab("compound")
    for d in (bench.pub / "S2", bench.prj):                    # dieselbe Verbindung noch einmal geöffnet behielte ihren Tab
        assert w.open_project(d, ask=False, recent=False)
    pump(0.3)
    w.show_tab("dft")
    quiet(w)
    return w, w.dft_tab


def sheets(t):
    from elucida.tabs import base as TABS
    return sorted((x[1:] for x in TABS.table_sheets(t)), key=lambda x: x[0])      # die Reihenfolge folgt den zuletzt gezeigten Seiten


def lines(report):
    from elucida.tabs import xray as XRAY
    rng = np.random.default_rng(5)
    ls = [np.cumsum(rng.normal(size=(n, 2)), axis=0) for n in (2, 3, 9, 40, 400, 1500)]
    a = np.linspace(0, 2 * np.pi, 300)
    ls += [np.column_stack([np.cos(a), np.sin(a)]), np.zeros((12, 2)), np.column_stack([a, 0 * a])]
    for tol in (1e-3, 0.05, 1.0):
        for p, q in zip(XRAY.simplify_polylines(ls, tol), ls):
            assert np.array_equal(p, XRAY.simplify_polyline(q, tol)), tol
    assert XRAY.simplify_polylines([], 0.1) == []
    report.append("Sphere contours: simplifying all lines at once keeps the same points: OK")


def pages(bench, report):
    """Ergebnisseiten entstehen beim Zeigen; wer sie vorher liest (Excel, CSV, Word), bekommt dasselbe wie nach dem Ansehen."""
    from elucida.tabs import dft_nbo as NBO
    from elucida.tabs import dft_pages as PAGES
    w, t = fresh(bench)
    late = t.nbo.late
    assert late["npa"].open and late["fig"].open and t.pages.late["nics"].open, "filled without being shown"
    assert not t.pages.profile_built, "energy profile page built in the tab of a compound"
    before = sheets(t)                                         # vor jeder Seite: füllt über `ensure_rendered`
    assert not any(x.open for x in t.late_pages()) and len(before) > 5, len(before)

    w, t = fresh(bench)
    snap, steps = w._snap(), len(w._undo)
    with counted((NBO.NboPage, "_fill"), (PAGES.DftPages, "build_nics3d")) as n:
        other = 1 - t.items_current
        for i in (other, 1 - other):
            t.pick_item(i)
            quiet(w)
        assert n == {"_fill": 0, "build_nics3d": 0}, n
        assert not t.pages.profile_built
    w, t = fresh(bench)
    reached = []
    with counted((NBO.NboPage, "_fill"), (PAGES.DftPages, "build_nics3d")) as n:
        for page in t.own_pages():
            if not t.page_there(page):
                continue
            reached.append(page)
            t.go_page(page)                                    # sofort, ohne Ereignisschleife: nie ein leeres Bild dazwischen
            for host, F in ((t.nbo.host, t.nbo.F), (t.pages.nics_host, None)) if page in ("nbo", "nics") else ():
                want = (F.cfg if F is not None else t.base_cfg())["figsize_in"]
                if host.isVisible():
                    assert abs(host.fig_in[0] / host.fig_in[1] - want[0] / want[1]) < 1e-3, (page, host.fig_in, want)
            if t.nbo.page.isVisible():
                for i in range(t.nbo.sub.count()):
                    if t.nbo.sub.isTabVisible(i):
                        t.nbo.sub.setCurrentIndex(i)
                        open_ = [k for k, x in t.nbo.late.items() if x.page.isVisible() and x.open]
                        assert not open_, open_
                t.nbo.sub.setCurrentIndex(0)
            assert not (t.pages.nics_group.isVisible() and t.pages.late["nics"].open)
        first = dict(n)
        assert first["_fill"] >= 6 and first["build_nics3d"] == 1, (first, reached)
        t.go_page("")
        for page in t.own_pages():
            if t.page_there(page):
                t.go_page(page)
        assert dict(n) == first, "a page seen before was filled again"
        t.go_page("")
    quiet(w)
    assert w._snap() == snap and len(w._undo) == steps, "looking at pages changed the compound"
    after = sheets(t)
    assert after == before, ("tables after visiting the pages differ from those of a tab just opened",
                             next(((p, q) for p, q in zip(before, after) if p != q), None))
    t.go_page("nbo")                                           # Aussehen ändert sich, während die Seite verborgen ist
    f0 = t.nbo.F
    t.go_page("")
    t.st["bond_w"] = t.st["bond_w"] * 1.5
    t.sync_widgets()
    t.render()
    t.go_page("nbo")
    assert t.nbo.F is not f0 and abs(t.nbo.F.bond_w - f0.bond_w) > 1e-6, "page shown with the earlier look"
    t.go_page("")
    report.append("DFT result pages are filled when shown, at once; tables and state do not depend on having looked: OK")


def texts_of(fig):
    from matplotlib.text import Text
    return [round(float(v), 2) for v in fig.get_size_inches() / fig.get_size_inches()[0]] + \
        [(x.get_text(), round(float(x.get_fontsize()), 3)) for x in fig.findobj(Text) if x.get_text()]


def styled(bench, report):
    """Wird eine Seite erst während eines Exports im Bildstil der SI gelesen, zeigt sie danach trotzdem ihr eigenes Bild."""
    from elucida.app import exporting as EXP
    from elucida.app import si_doc as SIDOC
    from elucida.si import presets as PRE
    w, t = fresh(bench)
    w.show_tab("xray")
    pump(0.6)
    figs = lambda: [texts_of(f) for f in (w.dft_tab.nbo.fig, w.dft_tab.pages.nics_fig, w.xray_tab.pxrd_fig)]           # noqa: E731
    t.ensure_rendered()
    plain = figs()
    w, t = fresh(bench)
    w.show_tab("xray")
    pump(0.6)
    SIDOC.choose(w, "style", dict(PRE.values("style", "acs"), width=40.0, font_min=14.0, font_max=20.0))     # in jedem Bild zu sehen
    try:
        assert t.nbo.late["fig"].open and t.pages.late["nics"].open and w.xray_tab.late["pxrd"].open
        with SIDOC.styled(w):
            assert PRE.active()
            t.ensure_rendered()
            w.xray_tab.ensure_rendered()
        assert figs() == plain, [(a[:4], b[:4]) for a, b in zip(figs(), plain) if a != b]
        w.show_tab("dft")
        quiet(w)
        snap, steps, size = w._snap(), len(w._undo), texts_of(t.fig)
        EXP.source(w).prepare()                                # Exportfenster geöffnet
        quiet(w)
        assert w._snap() == snap and len(w._undo) == steps and texts_of(t.fig) == size, "opening the export window changed something"
    finally:
        SIDOC.choose(w, "style", None)
    report.append("Pages first read during an export in a journal style keep their own look on screen: OK")


def powder(bench, report):
    """X-Ray: das Pulverdiffraktogramm entsteht beim Zeigen seiner Seite, nicht bei jedem Zeichnen des Moleküls."""
    from elucida.tabs import xray as XRAY
    w, _t = fresh(bench)
    with counted((XRAY.XrayTab, "build_pxrd")) as n:
        w.show_tab("xray")
        pump(0.6)
        x = w.xray_tab
        x.render()
        assert n["build_pxrd"] == 0 and x.page_there("pxrd"), n
        x.go_page("pxrd")
        assert n["build_pxrd"] == 1 and x.__dict__["_late_pxrd_fig"].axes and x.pxrd_texts.card.rows, n
        seen = x.lbl_pxrd_res.text(), x.txt_pxrd_cap.text() if hasattr(x.txt_pxrd_cap, "text") else ""
        x.go_page("")
        x.render()
        assert n["build_pxrd"] == 1, n
        assert len(x.pxrd_fig.axes) == 1 and n["build_pxrd"] == 2, "reading the figure must bring it up to date"
        assert seen[0] == x.lbl_pxrd_res.text() and seen[0]
    report.append("X-ray: the powder pattern is drawn when its page is shown or read: OK")


def orbital(bench, report):
    """Dieselbe Fläche in derselben Ansicht wird nicht noch einmal gerechnet: zweite Struktur und zurück, Vorschaubild, Export."""
    from elucida.app import exporting as EXP
    from elucida.core import orbitals as ORB
    w, t = fresh(bench)
    art = t.F.orb_art
    assert art is not None and art._key is not None
    pic = np.asarray(art.get_array()).copy()
    here = t.items_current
    with counted((ORB, "render")) as n:
        t.render()
        quiet(w)
        assert n["render"] == 0, "redrawing the same view calculated the orbital again"
        for i in (1 - here, here):
            t.pick_item(i)
            quiet(w)
        assert n["render"] == 0 and np.array_equal(t.F.orb_art.get_array(), pic), n
        w._export_thumb("dft") if hasattr(w, "_export_thumb") else None
        t.fig.savefig(bench.out / "thumb.png", dpi=36)
        small = n["render"]
        t.canvas.draw()
        quiet(w)
        assert n["render"] == small and np.array_equal(t.F.orb_art.get_array(), pic), "saving the picture cost the preview its orbital"
    ORB._SAVED.clear()
    files = {}
    for ahead in (False, True):
        ORB._SAVED.clear()
        src = EXP.source(w)
        if ahead:
            src.prepare()
            assert ORB._AHEAD, "nothing calculated ahead"
        with counted((ORB, "render")) as n:
            out = [Path(p) for p in src.run(["png"], "view")]
        assert n["render"] == (0 if ahead else 1), (ahead, n)
        files[ahead] = [p.read_bytes() for p in out if p.suffix == ".png"]
        quiet(w)
    assert files[True] and files[True] == files[False], "export with the orbital calculated ahead differs"
    assert not ORB._AHEAD
    report.append("An orbital already calculated for the same view is used again (structures, card picture, export window): OK")


def undoing(bench, report):
    """`take_back`: Ansicht und Darstellung im stehenden Tab zurücknehmen ergibt Zustand, Felder und Bild eines neu gebauten."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QDoubleSpinBox, QLabel, QSpinBox
    w, t = fresh(bench)
    read = {QComboBox: "currentText", QDoubleSpinBox: "value", QSpinBox: "value", QAbstractButton: "isChecked", QLabel: "text"}

    def fields(tab):
        tab.ensure_rendered()
        tab.render()
        quiet(w)
        return [(type(x).__name__, getattr(x, f)(), x.isEnabled(), x.isVisibleTo(tab)) for c, f in read.items() for x in tab.findChildren(c)], \
            np.asarray(tab.canvas.buffer_rgba()).copy(), w._snap()
    ids = [e["uid"] for e in t.entries()]

    def plain(state):                                          # ohne die Lagen: das Zeichnen legt für eine neue Größe ein leeres Fach an
        d = json.loads(json.dumps(state, default=str))
        for e in d["entries"]:
            e.pop("layout", None)
        return d

    def entry(**kw):
        def change(st):
            next(e for e in st["entries"] if e["uid"] == st["current"]).update(kw)
        return change
    c, s = float(np.cos(0.4)), float(np.sin(0.4))
    cases = [entry(view=[c, s, 0.0, -s, c, 0.0, 0.0, 0.0, 1.0], zoom=1.3, pan=[0.1, 0.05]), entry(orb_cur=None),
             lambda st: st.update(current=next(u for u in ids if u != st["current"])),
             lambda st: st.update(size="custom", w_cm=12.0, h_cm=9.0), lambda st: st.update(style="cartoon", show_h=False, radius=0.35),
             lambda st: st.update(orb_iso_mode="abs", orb_abs=0.03, orb_alpha=0.4, orb_scheme="sat")]
    keep, w._restoring = w._restoring, True
    try:
        for k, change in enumerate(cases):
            new = json.loads(json.dumps(w.dft_state, default=str))
            change(new)
            t = w.dft_tab
            entries = [id(e) for e in t.entries()]
            assert t.take_back(new), k
            assert plain(w.dft_state) == plain(new) and [id(e) for e in t.entries()] == entries, k
            quiet(w)
            assert not t.pages.profile_built, "energy profile page built in the tab of a compound"
            a = fields(t)
            w.replace_tab("dft")
            quiet(w)
            b = fields(w.dft_tab)
            assert a[2] == b[2], k
            assert a[0] == b[0], (k, [x for x in zip(a[0], b[0]) if x[0] != x[1]][:5], len(a[0]), len(b[0]))
            assert np.array_equal(a[1], b[1]), (k, int((a[1] != b[1]).any(-1).sum()))
        t = w.dft_tab
        for change in (entry(name="other"), lambda st: st["entries"].pop(), lambda st: st["nbo"].update(files=[]), lambda st: None):
            new = json.loads(json.dumps(w.dft_state, default=str))
            change(new)
            snap = w._snap()
            assert not t.take_back(new) and w._snap() == snap, "a change of the data must rebuild the tab"
    finally:
        w._restoring = keep
    report.append("DFT: undoing a view or display change in the tab gives the same state, fields and picture as building it anew: OK")


def run(section, report, out, demo_pub):
    with section:
        lines(report)
    bench = Bench(Path(out) / "v210_speed_dft", demo_pub)
    try:
        for part in (pages, styled, powder, orbital, undoing):
            with section:
                part(bench, report)
    finally:
        bench.close()
