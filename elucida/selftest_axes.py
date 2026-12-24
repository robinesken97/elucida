"""elucida/selftest_axes.py - Selbsttest-Gruppe „axes“: Anpassen der Abbildungen (Achsenbereich, Bildgröße, Inset, Klicks).

Alles am Beispielprojekt mit der neuen Oberfläche; je Abschnitt eine Zusage an den Nutzer.
"""
from __future__ import annotations

import copy
import json
import re
import time
from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QAbstractButton, QApplication


def pump(sec=0.1):
    t0 = time.time()
    while time.time() - t0 < sec:
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)   # ersetzte Tabs: sonst bis 150 000 Widgets, Design-Wechsel > 15 min
        time.sleep(0.005)


class Tab:
    """Ein Tab des Hauptfensters, immer frisch geholt (Rückgängig und Neubau ersetzen das Objekt)."""

    def __init__(self, w, key):
        self.w, self.key = w, key
        w.show_tab(key)
        self.t.ensure_rendered()
        self.draw()
        assert self.t.F is not None, key

    @property
    def t(self):
        return getattr(self.w, self.w._tab_spec(self.key)[0])

    @property
    def st(self):
        return self.t.st

    def draw(self):
        self.t.timer.stop()
        self.t.render()
        return self.t.F

    def lim(self, k):
        a = self.t.F.ax
        return tuple(float(v) for v in (a.get_xlim() if k == "x" else a.get_ylim()))

    def set(self, name, value):
        """Bedienelement des Tabs stellen (Auswahl nach Daten, Schalter, Zahl) und zeichnen."""
        c = getattr(self.t, name)
        if isinstance(c, QAbstractButton):
            c.setChecked(value)
        elif hasattr(c, "findData"):
            assert c.findData(value) >= 0, (name, value)
            c.setCurrentIndex(c.findData(value))
        else:
            c.setValue(value)
        self.draw()

    def reopen(self):
        """Wie nach dem Öffnen: Tab aus dem Zustand neu bauen."""
        self.w.replace_tab(self.key)
        self.t.ensure_rendered()
        self.draw()

    def export_lim(self, k):
        from elucida.tabs import base as TABS
        fig = TABS.MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        TABS.FigureCanvasAgg(fig)
        a = self.t.build(fig).ax
        return tuple(float(v) for v in (a.get_xlim() if k == "x" else a.get_ylim()))


def near(a, b, tol=1e-9):
    return all(abs(x - y) <= tol * max(1.0, abs(x), abs(y)) for x, y in zip(a, b))


def inner(lim, digits=3):
    lo, hi = lim
    d = 0.1 * (hi - lo)
    return float(f"{lo + d:.{digits}g}"), float(f"{hi - d:.{digits}g}")


# Tab, Vorbereitung, Achse, Bedienelement, Größe A, Größe B, Faktor B/A (None = andere Größe: dort automatisch)
RANGE_CASES = (
    ("overlay", (), "y", "cmb_ymode", "norm", "eps", None),
    ("cv", (), "y", "cb_density", False, True, None),
    ("cv", (), "y", "cb_invert", False, True, -1.0),
    ("epr", (), "x", "cmb_unit", "mT", "G", 10.0),
    ("epr", (), "y", "cb_norm", False, True, None),
    ("hcell", (("cmb_view", "capacity"),), "y", "cmb_unit", "pct", "mAh", None),
    ("uvkin", (("cmb_view", "trace"), ("cmb_unit", "h")), "x", "cmb_unit", "h", "min", 60.0),
    ("uvkin", (("cmb_view", "trace"),), "y", "cmb_y", "abs", "rel", None),
    ("sec", (("cmb_mode", "spectra"),), "y", "cb_diff", False, True, None),
)


def _range_kinds(w, report):
    """Eigener Bereich und Teilstrich-Schritt gehören Ansicht und Größe: anderswo automatisch bzw. exakt umgerechnet, beim
    Zurückschalten wieder da, in der Exportdatei gleich, nach dem Neubau gleich."""
    for key, prep, k, ctl, a, b, f in RANGE_CASES:
        tab = Tab(w, key)
        keep = copy.deepcopy(dict(tab.st))
        for name, v in prep:
            tab.set(name, v)
        tab.set(ctl, a)
        tag = (key, k, ctl)
        auto_a = tab.lim(k)
        tab.set(ctl, b)
        auto_b = tab.lim(k)
        tab.set(ctl, a)
        assert tab.lim(k) == auto_a, (tag, tab.lim(k), auto_a)
        own = inner(auto_a)
        step = float(f"{(own[1] - own[0]) / 4:.1g}")
        tab.t.set_range(k, own)
        tab.t.set_axis(k + "s", step)
        tab.draw()
        assert near(tab.lim(k), own), (tag, tab.lim(k), own)
        tab.set(ctl, b)
        want = auto_b if f is None else tuple(sorted(v * f for v in own))
        assert near(tab.lim(k), want), (tag, "nach dem Wechsel", tab.lim(k), want)
        assert near(tab.export_lim(k), want), (tag, "Export", tab.export_lim(k))
        got = tab.t.axes_own().get(k + "s")
        assert got is None if f is None else near((got,), (step * abs(f),)), (tag, "Teilstriche", got, step)
        assert tab.t.shown_range(k)[2] == (f is not None), (tag, tab.t.shown_range(k))
        tab.reopen()
        assert near(tab.lim(k), want), (tag, "neu geöffnet", tab.lim(k), want)
        tab.set(ctl, a)
        assert tab.lim(k) == own and tab.t.axes_own().get(k + "s") == step, (tag, "zurück", tab.lim(k), own)
        w.push_undo()
        tab.set(ctl, b)
        w.undo()
        t0 = time.time()
        while time.time() - t0 < 0.3 or w._restoring and time.time() - t0 < 30:   # CI: Löschen der alten Tabs dauert länger als 0,3 s
            pump(0.05)
        tab.draw()
        assert tab.lim(k) == own, (tag, "Rückgängig", tab.lim(k))
        tab.t.set_range(k, None)
        tab.t.set_axis(k + "s", None)
        tab.draw()
        assert tab.lim(k) == auto_a, (tag, "automatisch", tab.lim(k), auto_a)
        tab.st.clear()
        tab.st.update(keep)
        tab.reopen()
    report.append(f"Own axis range belongs to view and quantity, units converted exactly ({len(RANGE_CASES)} cases): OK")


def _range_old(w, report):
    """Ältere Stände: ein Bereich ohne Größe bzw. in den alten Feldern gilt für das, was der Tab beim Öffnen zeigt. Bild wie
    bisher, Anschauen schreibt nichts, eine andere Größe übernimmt ihn nicht."""
    cases = (("overlay", dict(mode="eps", axes={"main": {"y": [5.0, 60.0], "ys": 20.0}}), "y", (5.0, 60.0), "cmb_ymode", "norm"),
             ("cv", dict(density=True, axes={"cv": {"y": [-0.2, 0.3]}}), "y", (-0.2, 0.3), "cb_density", False),
             ("overlay", dict(mode="eps", ymax=60.0), "y", (None, 60.0), "cmb_ymode", "norm"),
             ("uvkin", dict(view="trace", y="rel", ymax=70.0), "y", (None, 70.0), "cmb_y", "abs"),
             ("sec", dict(mode="spectra", diff=True, ymax=0.1), "y", (None, 0.1), "cb_diff", False),
             ("epr", dict(mode="spectra", unit="G", x_auto=False, x_min=3300.0, x_max=3400.5), "x", (3300.0, 3400.5), "cmb_view", "index"))
    for key, upd, k, want, ctl, other in cases:
        tab = Tab(w, key)
        keep = copy.deepcopy(dict(tab.st))
        for v in ("axes", "ymax_by"):
            tab.st.pop(v, None)
        tab.st.update(ymax=0.0)
        tab.st.update({n: v for n, v in upd.items() if n not in ("axes", "ymax", "x_auto", "x_min", "x_max")})
        tab.reopen()
        now = getattr(tab.t, ctl)
        back = now.currentData() if hasattr(now, "currentData") else now.isChecked()
        tab.set(ctl, other)
        auto = tab.lim(k)
        tab.set(ctl, back)
        tab.st.update(copy.deepcopy(upd))
        tab.reopen()
        old = json.dumps(tab.st, sort_keys=True, default=str)
        same = lambda: all(v is None or abs(v - g) < 1e-9 for v, g in zip(want, tab.lim(k)))      # noqa: E731
        assert same(), (key, ctl, tab.lim(k), want)
        tab.draw()
        assert json.dumps(tab.st, sort_keys=True, default=str) == old, (key, "Anschauen ändert den Zustand")
        tab.set(ctl, other)
        assert near(tab.lim(k), auto), (key, ctl, "wandert mit", tab.lim(k), auto)
        tab.set(ctl, back)
        assert same(), (key, ctl, "zurück", tab.lim(k), want)
        tab.set(ctl, other)
        tab.reopen()
        tab.set(ctl, back)
        assert same(), (key, ctl, "zurück nach dem Öffnen", tab.lim(k), want)
        tab.st.clear()
        tab.st.update(keep)
        tab.reopen()
    report.append(f"Older projects keep their range for the quantity shown when opened ({len(cases)} cases): OK")


def _size(tab, w_cm=None, h_cm=None):
    """Bildgröße über die Felder des Tabs (None = eng beschnitten)."""
    t = tab.t
    t.cmb_size.setCurrentIndex(t.cmb_size.findData("custom" if w_cm else "std"))
    if w_cm:
        t.sp_w.setValue(w_cm)
        t.sp_h.setValue(h_cm)
    tab.draw()


def _tight_spot(tab, a, b):
    """Stelle der Legende, die bei Größe a frei ist und bei Größe b auf einer Kurve läge (dort ist sie im Verhältnis breiter)."""
    from elucida.core import uvvis as core
    from elucida.tabs.layout_follow import boxes

    def measure(size):
        _size(tab, *size)
        tab.t.reset_layout()
        F = tab.t.F
        with core.layout_dpi(F.fig):
            return F._measure_af(boxes(F, F._renderer())["legend"])[2:], F._line_mask(240, pad=0), F._line_mask(240, pad=4)
    (wb, hb), _thin, _wide = measure(b)
    (wa, ha), thin, wide = measure(a)
    n = 240
    ia, ja, ib, jb = (int(v * n) for v in (wa, ha, wb, hb))
    for i in range(6, n - max(ia, ib) - 6):
        for j in range(6, n - max(ja, jb) - 6):
            if not wide[j:j + ja + 1, i:i + ia + 1].any() and thin[j + 3:j + jb - 3, i + 3:i + ib - 3].any():
                return [round(i / n, 4), round(j / n, 4)]
    raise AssertionError(("keine Prüfstelle", (wa, ha), (wb, hb)))


def _gives_way(w, tab):
    """Die mitgenommene Legende läge auf einer Kurve: sie rückt an eine freie Stelle, zurück steht sie wieder am alten Platz."""
    from elucida.tabs.layout_follow import hits
    a, b = (16.0, 8.0), (9.0, 11.0)
    spot = _tight_spot(tab, a, b)
    tab.t._follow.cleared.clear()
    tab.t.layout_changed({"legend": list(spot)})
    tab.draw()
    on = frozenset(("legend", "~curve"))
    assert on not in hits(tab.t.F), ("Prüfstelle nicht frei", spot)
    _size(tab, *b)
    got = list(tab.t.F.legend._loc)
    assert on not in hits(tab.t.F), ("Legende auf der Kurve", spot, got)
    assert max(abs(got[0] - spot[0]), abs(got[1] - spot[1])) > 0.01, ("nicht gerückt", spot, got)
    assert near(tab.t.layout().get("legend") or [], got, 1e-3) and tab.t.layout(), "nächste freie Stelle, nicht wieder automatisch"
    assert max(abs(got[0] - spot[0]), abs(got[1] - spot[1])) < 0.35, ("zu weit gerückt", spot, got)
    _size(tab, *a)
    assert near(tab.t.F.legend._loc, spot, 1e-3), (spot, tab.t.F.legend._loc)


def _grab_ok(F):
    """Greifflächen der Pfeile passen zur Auflösung der Vorschau (`tddft._one_scan_arrow`)."""
    from elucida.core import tddft as X
    ps = [t.arrow_patch.get_picker() for t in F.ax.texts if getattr(t, "arrow_patch", None) is not None]
    ps = [p for p in ps if type(p) in (int, float)]
    want = 2 * X.ARROW_GRAB_PT * F.fig.dpi / 72
    assert all(abs(p - want) < 1e-6 for p in ps), (ps, want)
    return len(ps)


def _size_keeps(w, report):
    """Neue Bildgröße: verschobene Legende, Struktur und Labels bleiben an ihrem Platz und überlappen danach nichts Neues;
    zurück holt die alte Lage; „Layout zurücksetzen“ bleibt zurückgesetzt; ein Rückgängig-Schritt; Öffnen übernimmt nichts."""
    from elucida.tabs.layout_follow import hits
    n = 0
    for key, prep in (("cv", ()), ("overlay", ()), ("sec", ()), ("uvkin", (("cmb_view", "trace"),)), ("hcell", (("cmb_view", "capacity"),)),
                      ("hcell", (("cmb_view", "potential"),)), ("epr", ())):
        tab = Tab(w, key)
        keep = copy.deepcopy(dict(tab.st))
        for name, v in prep:
            tab.set(name, v)
        _size(tab, 16.0, 11.0)
        tab.t.reset_layout()
        F, moved = tab.t.F, {}
        now = F.current_layout()
        if F.legend is not None and isinstance(F.legend._loc, tuple) and F.legend._loc[0] < 1:
            moved["legend"] = [0.03, 0.03]
        moved.update({k: [round(0.4 + 0.1 * i, 2), 0.5, *now[k][2:]] for i, k in enumerate([k for k in now if k.startswith("image_")][:1])})
        moved.update({k: [round(min(0.8, now[k][0] + 0.04), 3), round(max(0.02, now[k][1] - 0.05), 3)]
                      for k in [k for k in now if k.startswith("label_")][:2]})
        if not moved:
            continue
        n += len(moved)
        tab.t.layout_changed(copy.deepcopy(moved))
        tab.draw()
        was, before = tab.t.F.current_layout(), hits(tab.t.F)
        w.push_undo()
        steps = len(w._undo)
        _size(tab, 12.0, 8.25)                                        # gleiches Verhältnis: genau dieselbe Lage
        assert _grab_ok(tab.t.F) or key != "cv", "CV: Pfeil fehlt"
        got = tab.t.F.current_layout()
        new = {tuple(sorted(h)) for h in hits(tab.t.F) - before}
        assert not new, (key, "überlappt neu", new)
        for k in moved:
            assert abs(got[k][0] - was[k][0]) < 0.1 and abs(got[k][1] - was[k][1]) < 0.1, (key, k, was[k], got[k])
        _size(tab, 9.0, 11.0)                                         # hoch und schmal: hier darf etwas ausweichen
        new = {tuple(sorted(h)) for h in hits(tab.t.F) - before}
        assert not new, (key, "schmal: überlappt neu", new)
        assert set(tab.st["layout"]) <= {"16x11", "9x11"}, (key, "Zwischengrößen", list(tab.st["layout"]))
        _size(tab, 16.0, 11.0)
        back = tab.t.F.current_layout()
        assert all(near(back[k], was[k], 1e-3) for k in moved), (key, was, back)
        _size(tab, 12.0, 8.0)
        tab.t.reset_layout()
        assert not tab.t.layout(), key
        _size(tab, 16.0, 11.0)
        _size(tab, 12.0, 8.0)
        assert not tab.t.layout(), (key, "zurückgesetzt kam wieder")
        tab.st.update(size="custom", w_cm=10.0, h_cm=7.0)
        tab.reopen()
        assert not tab.t.layout(), (key, "Öffnen übernimmt eine Lage")
        assert len(w._undo) >= steps, key
        if key == "overlay":
            _gives_way(w, tab)
        tab.st.clear()
        tab.st.update(keep)
        tab.reopen()
    report.append(f"New figure size keeps moved elements without new overlaps ({n} elements): OK")


def _size_eps(w, report):
    """Dasselbe im ε-Tab (Inset, Struktur, Labels; alle Serien) und bei den Atomlabels von X-Ray."""
    from elucida.tabs.layout_follow import hits
    w.show_tab("eps")
    w.render()

    def size(ww, hh):
        w.cmb_size.setCurrentIndex(w.cmb_size.findData("custom"))
        w.sp_w.setValue(ww)
        w.sp_h.setValue(hh)
        w.timer.stop()
        w.render()
    glob, lays = copy.deepcopy(w.glob), {g: copy.deepcopy(s["layout"]) for g, s in w.series.items()}
    size(16.0, 11.0)
    w.reset_layout()
    now = w.F.current_layout()
    key = "inset" if "inset" in now else next(iter(now))
    moved = {key: [round(now[key][0] - 0.03, 3), round(now[key][1] - 0.02, 3), *now[key][2:]]}
    w.layout_changed(copy.deepcopy(moved))
    w.render()
    was, before = w.F.current_layout(), hits(w.F)
    for ww, hh in ((12.0, 8.25), (10.0, 10.0)):
        size(ww, hh)
        new = {tuple(sorted(h)) for h in hits(w.F) - before}
        assert not new, (ww, hh, new)
        if ww == 12.0:
            assert near(w.F.current_layout()[key][:2], was[key][:2], 0.05), (was[key], w.F.current_layout()[key])
    size(16.0, 11.0)
    assert near(w.F.current_layout()[key], was[key], 1e-3)
    w.glob.update(glob)
    for g, s in w.series.items():
        s["layout"] = lays[g]
    w.apply_globals()
    w.render()
    tab = Tab(w, "xray")
    e = tab.t.entry()
    keep = copy.deepcopy(dict(tab.st))
    _size(tab, 16.0, 11.0)
    auto = tab.t.F.current_layout()
    for k, (x, y) in auto.items():                          # ein Label weiter nach außen, wo keine Bindung im Weg ist
        far = [round(1.6 * x, 1), round(1.6 * y, 1)]
        tab.t.labels_moved(dict(auto, **{k: far}))
        tab.draw()
        if tab.t.F.current_layout()[k] == far:
            break
        tab.t.layout().pop(k)
    assert tab.t.F.current_layout()[k] == far, k
    _size(tab, 8.0, 5.5)
    assert near(tab.t.layout()[k], [v / 2 for v in far], 0.02), (tab.t.layout()[k], far)
    assert e["layout"]["16x11"][k] == far
    tab.st.clear()
    tab.st.update(keep)
    tab.reopen()
    report.append("New figure size in UV-Vis (inset) and X-ray (atom labels): OK")


def _inset_text(w, report):
    """Eigene Größe für Achsentitel, Zahlen und Legende gilt im selben Verhältnis im Inset; automatisch bleibt alles wie bisher;
    Zahlen der Tabelle passen in ihre Zellen, das Inset bleibt im Bild und überlappt nichts Neues."""
    from elucida.tabs.layout_follow import hits
    w.show_tab("eps")
    w.render()
    lay = copy.deepcopy(w.series[w.current]["layout"])
    w.reset_layout()

    def sizes():
        a, cells = w.F.axes_items["inset"], w.F._inset_table.get_celld()
        return (a.xaxis.label.get_fontsize(), a.get_xticklabels()[0].get_fontsize(), a.get_legend().get_texts()[0].get_fontsize(),
                cells[0, 0].get_text().get_fontsize())
    F, i = w.F, w.F.cfg["inset"]
    fs, auto, before = F.cfg["font_size"], sizes(), hits(F)
    assert near(auto, (i["font_size"], 0.9 * i["font_size"], 0.8 * i["font_size"], i["table_font_size"])), auto
    assert list(F.inset_size) == list(i["size"]), "Vorgabe unverändert"
    try:
        w.update_text_format("epsilon", {"axis_pt": 1.3 * fs, "tick_pt": 1.4 * 0.875 * fs, "legend_pt": 1.5 * 0.8 * fs})
        w.render()
        big = sizes()
        assert near([b / a for a, b in zip(auto, big)], (1.3, 1.4, 1.5, 1.4), 1e-6), (auto, big)
        a, tab, rend = w.F.axes_items["inset"], w.F._inset_table, w.F._renderer()
        for (r, c), cell in tab.get_celld().items():
            t, b = cell.get_text().get_window_extent(rend), cell.get_window_extent(rend)
            assert t.width <= b.width + 1 and t.height <= b.height + 1, ("Tabelle", r, c, t.width, b.width, t.height, b.height)
        b, f = a.get_tightbbox(rend), w.F.fig.bbox
        assert b.x0 >= -1 and b.y0 >= -1 and b.x1 <= f.x1 + 1 and b.y1 <= f.y1 + 1, (b, f)
        new = {tuple(sorted(h)) for h in hits(w.F) - before}
        assert not new, new
    finally:
        w.set_own_text_format("epsilon", False)
        w.series[w.current]["layout"] = lay
        w.render()
    assert near(sizes(), auto), "wieder automatisch"
    report.append("Inset text follows the chosen font sizes, automatic unchanged: OK")


def _tick_step(w, report):
    """Schritt mit zu vielen Teilstrichen: nicht übernommen, der Grund steht am Feld; ein brauchbarer Schritt gilt."""
    from elucida.app import panel as P
    n = 0
    for key in ("cv", "overlay"):
        tab = Tab(w, key)
        keep = copy.deepcopy(dict(tab.st))
        for i, k in enumerate("xy"):
            tab.t.open_row(k)
            a = tab.t.axis_topics[i]
            step, (lo, hi) = a.axis["step"], sorted(tab.lim(k))
            good = round((hi - lo) / 4, 3)
            step.setValue(good)                                       # wie eingetippt, samt den Nachkommastellen des Felds
            tab.draw()
            pump(0.3)
            assert tab.t.axes_own().get(k + "s") == good, (key, k, tab.t.axes_own())
            step.setValue((hi - lo) / 400)
            tab.draw()
            pump(0.3)
            assert tab.t.axes_own().get(k + "s") == good, (key, k, "still übernommen", tab.t.axes_own())
            text = " ".join(x.text() for x in a.findChildren(P.Note) if x.text())
            count, most, least = (float(v) for v in re.findall(r"\d+(?:\.\d+)?", text)[1:4])
            assert 380 < count < 420 and most == 50, (key, k, text)
            tab.t.set_axis(k + "s", None)                             # geltender Schritt geändert (Rückgängig): Ablehnung ist überholt
            tab.draw()
            pump(0.3)
            assert not any(x.text() for x in a.findChildren(P.Note)), (key, k, "überholter Hinweis")
            tab.t.set_axis(k + "s", good)
            tab.draw()
            pump(0.3)
            assert abs(step.value() - good) < 1e-6, (key, k, step.value(), good)
            step.setValue(least)                                      # der genannte kleinste Schritt lässt sich eintragen und gilt
            tab.draw()
            pump(0.3)
            assert tab.t.axes_own().get(k + "s") == least, (key, k, least, tab.t.axes_own())
            assert not any(x.text() for x in a.findChildren(P.Note)), (key, k, "Hinweis bleibt nach gültigem Schritt")
            tab.t.set_axis(k + "s", round((hi - lo) / 300, 9))        # gespeichert (altes Projekt, anderer Bereich): begründet
            tab.draw()
            pump(0.3)
            assert any(x.text() for x in a.findChildren(P.Note)), (key, k, "kein Hinweis zum gespeicherten Schritt")
            tab.t.set_axis(k + "s", None)
            tab.draw()
            pump(0.3)
            assert not any(x.text() for x in a.findChildren(P.Note)), (key, k, "Hinweis bleibt stehen")
            n += 1
        tab.st.clear()
        tab.st.update(keep)
        tab.reopen()
    report.append(f"Tick step with too many ticks is refused with a reason ({n} axes): OK")


def _click(tab, px, py):
    """Links-Klick an der Stelle (Pixel der Vorschau) wie mit der Maus. -> geöffnetes Thema"""
    from matplotlib.backend_bases import MouseEvent
    t = tab.t
    t.show_topic(None)
    t.canvas.draw()
    for name in ("button_press_event", "button_release_event"):
        t.canvas.callbacks.process(name, MouseEvent(name, t.canvas, px, py, button=1))
    pump(0.05)
    return t.pview["open"]


def _click_curve(tab, c, between=False, alone=4):
    """Punkt der Kurve anklicken, der frei liegt (nicht unter Legende, Label oder Bild; alone: Pixel zu anderen Kurven)."""
    from matplotlib.backend_bases import MouseEvent
    F = tab.t.F
    x, y = [float(v) for v in c["x"]], [float(v) for v in c["y"]]
    if between:
        x, y = zip(*[(x[0] + f * (x[1] - x[0]), y[0] + f * (y[1] - y[0])) for f in (0.12, 0.27, 0.43, 0.58, 0.77)])
    others = [F.ax.transData.transform((p, q)) for d in F.curves if d is not c for p, q in zip(d["x"], d["y"])]
    for i in sorted(range(len(x)), key=lambda i: abs(i - len(x) / 2)):
        px, py = F.ax.transData.transform((x[i], y[i]))
        ev = MouseEvent("motion_notify_event", tab.t.canvas, px, py)
        if not F.ax.bbox.contains(px, py) or F.legend is not None and F.legend.contains(ev)[0] or tab.t.hover._blocked_click(ev):
            continue
        if min((abs(px - a) + abs(py - b) for a, b in others), default=99) >= (25 if between else alone):
            return i, _click(tab, px, py)
    raise AssertionError(("keine freie Stelle", c.get("label"), len(x), between))


def _clicks(w, report):
    """Klick auf eine Kurve oder auf die Zahlen der zweiten Achse führt überall zur passenden Einstellung."""
    n = 0
    tab = Tab(w, "hcell")
    keep = copy.deepcopy(dict(tab.st))
    uids = [e["uid"] for e in tab.st["entries"]]
    for view in ("capacity", "potential"):
        tab.set("cmb_view", view)
        for c in [c for c in tab.t.F.curves if not c.get("aux") and len(c["x"])][:3]:
            tab.t.pview["sel"] = None
            _i, got = _click_curve(tab, c, alone=0)                   # Laden und Entladen liegen fast aufeinander
            assert got == "item" and tab.t.pview["sel"] in uids, (view, c.get("label"), got)
            n += 1
    tab.set("cmb_view", "capacity")
    tab.st["show_ce"] = True
    tab.draw()
    b = tab.t.F.ax2.yaxis.get_tightbbox(tab.t.canvas.get_renderer())
    assert _click(tab, b.x0 + 4, (b.y0 + b.y1) / 2) == "axes" and tab.t.pview["axis"] == 1 and tab.t.row_ce.isVisible()
    pump(0.4)                                                 # der Rahmen steht um die Zahlen der zweiten Achse und bleibt
    q, m = tab.t.canvas.device_pixel_ratio, tab.t.mark
    b = tab.t.F.ax2.yaxis.get_tightbbox(tab.t.canvas.get_renderer())
    assert tab.t._el == "ax2" and m.isVisible() and abs(m.geometry().center().x() - tab.t.canvas.x() - (b.x0 + b.x1) / 2 / q) < 8, \
        (tab.t._el, m.isVisible(), m.geometry(), b)
    n += 1
    tab.st.clear()
    tab.st.update(keep)
    tab.reopen()

    tab = Tab(w, "cv")
    keep = copy.deepcopy(dict(tab.st))
    for plot in ("rs", "dep"):
        tab.set("cmb_plot", plot)
        c = next(c for c in tab.t.F.curves if c.get("marker") and len(c["x"]))
        tab.t.pview["sel"] = None
        i, got = _click_curve(tab, c)
        assert got == "item" and tab.t.pview["sel"] == c["uids"][i], (plot, got, tab.t.pview["sel"])
        n += 1
    tab.set("cmb_plot", "rs")
    line = next(c for c in tab.t.F.curves if not c.get("marker") and len(c["x"]) == 2)
    assert _click_curve(tab, line, between=True)[1] == "diffusion"
    n += 1
    tab.st.clear()
    tab.st.update(keep)
    tab.reopen()

    for key, prep, topic in (("overlay", (("cb_sticks", True), ("cmb_stick", "faxis")), "sticks"), ("epr", (), None)):
        tab = Tab(w, key)
        keep = copy.deepcopy(dict(tab.st))
        for name, v in prep:
            tab.set(name, v)
        F = tab.t.F
        if getattr(F, "ax2", None) is None:
            assert not prep, (key, "keine zweite Achse")              # EPR: Namen rechts nur bei mehreren Spektren im Stapel
            continue
        b = F.ax2.yaxis.get_tightbbox(tab.t.canvas.get_renderer())
        got = _click(tab, b.x0 + 4, (b.y0 + b.y1) / 2)
        assert got is not None and got == (topic or got), (key, got)
        n += 1
        tab.st.clear()
        tab.st.update(keep)
        tab.reopen()
    report.append(f"Curves and numbers of the second axis open their setting on click ({n} targets): OK")


def _same_layout(w, report):
    """Automatisch platzierte Legende, Labels, Inset und Atomlabels liegen in Vorschau und Export gleich, egal welche
    Auflösung die Vorschau hat; der Export (90 dpi) ist der Maßstab."""
    from elucida.tabs import base as TABS

    def places(build, dpi):
        fig = TABS.MplFigure(figsize=(8, 6), dpi=dpi)
        TABS.FigureCanvasAgg(fig)
        F = build(fig)
        assert abs(fig.dpi - dpi) < 1e-9, "Auflösung der Figur geändert"
        return _places(F)

    def _places(F):
        out = dict(F.current_layout())
        leg = getattr(F, "legend", None)
        if leg is not None and isinstance(leg._loc, tuple):
            out["legend"] = list(leg._loc)
        return {k: [round(float(v), 4) for v in vs] for k, vs in out.items()}
    n, bad = 0, []

    def check(name, build, F):
        nonlocal n
        want = places(build, TABS.PREVIEW_DPI)
        for tag, got in (("133", places(build, 133.0)), ("221", places(build, 221.7)), ("Vorschau", _places(F))):
            n += 1
            bad.extend((name, tag, k, want.get(k), got.get(k)) for k in want.keys() | got.keys() if want.get(k) != got.get(k))
    for key in ("cv", "overlay", "sec", "hcell", "epr", "uvkin", "xray", "fluo", "irms", "hrms"):
        tab = Tab(w, key)
        keep = copy.deepcopy(dict(tab.st))
        for ww, hh in ((12.0, 9.0), (8.0, 6.0), (16.0, 8.0), (7.0, 7.0)):
            _size(tab, ww, hh)
            tab.t.layout().clear()
            tab.draw()
            check(f"{key} {ww:g}x{hh:g}", tab.t.build, tab.t.F)
        tab.st.clear()
        tab.st.update(keep)
        tab.reopen()
    w.show_tab("eps")
    seen, orig = [], w.eps_figure
    w.eps_figure = lambda *a: seen.append(a[:4]) or orig(*a)
    try:
        w.render()
    finally:
        del w.eps_figure
    check("eps", lambda fig: orig(*seen[-1], fig), w.F)
    assert not bad, (len(bad), "von", n, bad[:6])
    report.append(f"Preview and export place everything alike at any screen resolution ({n} figures): OK")


def _language_theme(w, report):
    """Sprache und Design bei offenem CV-Tab mehrfach wechseln: die Abbildung hat danach dieselben Kurven, auch auf dem Bildschirm."""
    from elucida.app.i18n import get_lang
    tab = Tab(w, "cv")
    lang, mode = get_lang(), str(w.settings.value("ui/theme", "auto"))
    want = [(c.get("uid"), len(c["x"])) for c in tab.t.F.curves]
    assert want
    try:
        for i in range(2):
            for what, do in (("Sprache", lambda i=i: w.switch_lang(("en", "de")[i % 2])), ("Design", lambda i=i: w.switch_theme(("light", "dark")[i % 2]))):
                do()
                t0 = time.time()                              # nur warten, nicht selbst zeichnen
                while time.time() - t0 < 20 and tab.t.F is None:
                    pump(0.05)
                pump(0.3)
                F = tab.t.F
                assert F is not None and [(c.get("uid"), len(c["x"])) for c in F.curves] == want, (i, what)
                lines = [ln for ln in F.ax.get_lines() if len(ln.get_xdata()) > 50 and ln.get_visible()]
                px = tab.t.canvas.grab().toImage()
                colors = {px.pixel(x, y) for x in range(0, px.width(), 3) for y in range(0, px.height(), 3)}
                assert lines and len(colors) > 8, (i, what, len(lines), len(colors))
    finally:
        w.switch_lang(lang)
        w.switch_theme(mode)
        pump(0.5)
    report.append("Language and theme switched back and forth with the CV tab open: the figure keeps its curves: OK")


def run(section, report, out: Path, w):
    own, shown, size = w.settings.value("ui/panel_cv"), w.isVisible(), w.size()
    w.settings.setValue("ui/panel_cv", True)
    w.resize(1400, 900)
    w.show()                                                  # verborgen zeichnet nach dem Rückgängig niemand
    try:
        with section:
            assert w.open_demo(out / "axes_demo")
            pump(0.5)
        with section:
            _range_kinds(w, report)
        with section:
            _range_old(w, report)
        with section:
            _size_keeps(w, report)
        with section:
            _size_eps(w, report)
        with section:
            _inset_text(w, report)
        with section:
            _tick_step(w, report)
        with section:
            _clicks(w, report)
        with section:
            _same_layout(w, report)
        with section:
            _language_theme(w, report)
    finally:
        w.close_project()
        w.setVisible(shown)
        w.resize(size)
        w.settings.setValue("ui/panel_cv", own) if own is not None else w.settings.remove("ui/panel_cv")
