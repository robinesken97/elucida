"""elucida/selftest_access.py - Bedienung mit Tastatur und Bildschirmleser (Selbsttest-Gruppe „access“).

Prüft an der neuen Oberfläche mit dem Beispielprojekt, je Seite: Tab und Umschalt+Tab laufen ganz herum, jedes erreichbare
Element nennt über `QAccessible` Name und Rolle, Umschalter und Kästchen auch ihren Zustand. Neue Seiten laufen von selbst mit.
Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import os
import sys

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QMainWindow, QScrollArea, QTabWidget, QWidget

from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.selftest_exports import until

R = QAccessible.Role
STATEFUL = (R.CheckBox, R.RadioButton, R.PageTab)
NO_ROLE = (R.NoRole, R.Client, R.Window, R.Pane, R.Grouping)
WEB = ("DrawingEditor", "QWebEngineView")                    # eigene Fokusführung im Webteil


def words(x):
    t = x.accessibleName() or (x.text() if callable(getattr(x, "text", None)) else "") or x.toolTip()
    return ascii(f"{type(x).__name__}#{x.objectName()} {str(t)[:50]}")


def in_web(x):
    """Gehört das Element zu einer eingebetteten Webseite? -> ihr äußerstes Widget"""
    hit = None
    while x is not None:
        if type(x).__name__ in WEB:
            hit = x
        x = x.parentWidget()
    return hit


def stops(win, back=False, limit=400):
    """Halte der Tab-Taste ab dem Fenster. -> (Liste, ganz herum?)"""
    win.setFocus()
    got, seen = [], set()
    for _ in range(limit):
        cur = win.focusWidget() or win
        web = in_web(cur)
        if web is not None:                                   # weiter hinter der Webseite
            for _i in range(60):
                STYLE.next_stop(win, not back)
                if in_web(win.focusWidget()) is not web:
                    break
        else:
            QTest.keyClick(cur, Qt.Key_Backtab if back else Qt.Key_Tab, Qt.ShiftModifier if back else Qt.NoModifier)
        x = win.focusWidget()
        if x is None or x is win:
            continue
        if x is cur and type(x).__name__ == "EntryTable":     # Eingabetabelle: Zelle für Zelle
            continue
        if id(x) in seen:
            return got, x is got[0]
        seen.add(id(x))
        got.append(x)
    return got, False


def faults(x):
    """Was einem Bildschirmleser an diesem Element fehlt ('' = nichts)."""
    i = QAccessible.queryAccessibleInterface(x)
    if i is None:
        return "keine Schnittstelle"
    s, out = i.state(), []
    if not i.text(QAccessible.Name).strip():
        out.append("Name")
    if i.role() in NO_ROLE and not isinstance(x, QScrollArea):   # rollbarer Text: Qt kennt dafür keine Rolle
        out.append("Rolle " + str(i.role()).split(".")[-1])
    if i.role() in STATEFUL and not (s.checkable or s.selectable):
        out.append("Zustand")
    return ", ".join(out)


def reachable(win):
    """Alles, was die Tab-Taste gerade erreichen darf."""
    return [x for x in win.findChildren(QWidget) if x.isVisible() and x.isEnabled() and x.window() is win
            and x.focusPolicy() & Qt.TabFocus and x.focusProxy() is None and in_web(x) is None]


def hidden_bars(win):
    return [x for x in win.findChildren(QTabWidget) if x.isVisible() and not x.tabBar().isVisible() and x.focusPolicy() != Qt.NoFocus]


def look(win, where, bad, rounds=True):
    """Eine Seite prüfen; Fehler landen in `bad`. -> Zahl der Halte"""
    n = 0
    for x in reachable(win):
        f = faults(x)
        if f:
            bad.append((where, words(x), f))
    bad += [(where, words(x), "verborgene Reiterleiste") for x in hidden_bars(win)]
    if rounds:
        for back in (False, True):
            got, whole = stops(win, back)
            n = max(n, len(got))
            if not whole:
                bad.append((where, "zurueck" if back else "vor", len(got), "haengt an", words(win.focusWidget() or win)))
    QApplication.processEvents()
    return n


def redone(w, step):
    """Rückgängig bzw. Wiederholen, dann warten, bis der Stand wirklich steht (Dauer je nach Rechner verschieden)."""
    step()
    assert until(lambda: not w._restoring), "undo/redo not finished"
    until(lambda: False, limit=0.3)                           # Nachlauf: angezeigte Seite, Fokus


def pages(w, out, pump):
    """Alle Seiten der neuen Oberfläche: -> (Name, Reiter mit Themen oder None) nacheinander gezeigt."""
    from pathlib import Path
    yield "S3", None
    for k in w._tab_keys:
        w.show_tab(k)
        pump(0.4)
        if k == "nmr":                                        # Abbildung und SI-Text; die Auswertung ist eine Webseite
            yield k, nmr_pages(w, pump)
            continue
        yield k, w.eps_panel if k == "eps" else w.__dict__.get(w._tab_spec(k)[0])
    w.open_publication(Path(w.project_dir).parent)
    pump(0.4)
    yield "project", None
    page = w.pub_page
    cp = page.compare_page
    page.project_tabs.setCurrentWidget(cp)
    for i, it in enumerate(list(cp.items())):                 # Vergleiche des Beispielprojekts
        cp.open(it["uid"])
        pump(0.6)
        yield "cmp" + str(i), cp.tab
    w.go_home()
    pump(0.3)
    yield "start", None


def rhythm(t):
    """Zeilen eines Themas auf dem Raster der Karten (`panel.ROW_GAP` …)? -> [(Zeile, Zeile, Abstand)] daneben."""
    from PySide6.QtCore import QPoint
    from elucida.app import panel as P
    from elucida.app import style as STYLE

    def rows(x):
        lay = QWidget.layout(x)
        if isinstance(x, (P.Topic, P.RowList)):
            for i in range(lay.count()):
                c = STYLE.item_at(lay, i).widget()
                if c is not None and c.isVisible():
                    yield from rows(c)
        else:
            yield x
    got = sorted(((x.mapTo(t, QPoint(0, 0)).y(), x.height(), type(x).__name__) for x in rows(t)), key=lambda r: r[0])
    ok = {P.DENSE, P.ROW_GAP, P.ROW_GAP + 1, P.ROW_GAP + P.ROW_PAD[0], P.BLOCK_GAP}      # +1: Tabelle; + ROW_PAD: Zeile hinter einem Umschalter
    return [(a[2], b[2], b[0] - a[0] - a[1]) for a, b in zip(got, got[1:]) if b[0] - a[0] - a[1] not in ok]


def nmr_pages(w, pump):
    """Die Qt-Seiten des NMR-Tabs, wie `run` sie bei jedem Tab durchgeht (sein Umschalter führt auch zur Webseite)."""
    from types import SimpleNamespace
    t = w.nmr_tab
    t.show_item_at(next(i for i, s in enumerate(t.spectra()) if t._kind(s) == "own"))
    t.show_front("figure")
    pump(0.4)
    assert not t.web_on() and t.topics
    return SimpleNamespace(_pages=[0, t._page_index("si")], right_tabs=t.right_tabs, topics=t.topics, topic_on=t.topic_on,
                           show_topic=t.show_topic)


def nmr_keys(w, pump, report):
    """NMR-Abbildung ohne Maus: Struktur und Ausschnitte wie die Elemente der anderen Tabs, auch nach einem Neuaufbau."""
    w.show_tab("nmr")
    pump(0.4)
    t = w.nmr_tab
    i = next(i for i, s in enumerate(t.spectra()) if t._kind(s) == "own")
    t.show_item_at(i)
    t.show_front("figure")
    if t.cmp_mode() != "single":
        t.set_cmp_mode("single")
    s = t.current()
    s.update(struct_on=True, struct_pos="auto", struct_xy=None)
    t.set_insets([dict(lo=2.0, hi=3.5)])
    pump(1.0)
    w._init_undo()
    for name in ("struct", "inset0"):
        t = w.nmr_tab
        m, f = t.mover, t.fig_stop
        assert f.isVisible() and f.accessibleName().startswith(T("tab_figure") + ": ") and "NMR" in f.accessibleName(), ascii(f.accessibleName())
        assert QAccessible.queryAccessibleInterface(f).role() == R.Graphic and set(m.keys()) == {"struct", "inset0"}, m.keys()
        while m.key() != name:
            QTest.keyClick(f, Qt.Key_PageDown)
        assert t.mark.isVisible() and name not in t.layout_here(), name
        x, y = m.at(name)
        steps, d = len(w._undo), (1 if x < 0.5 else -1)
        for _ in range(2):
            QTest.keyClick(f, Qt.Key_Right if d > 0 else Qt.Key_Left, Qt.ShiftModifier)
        assert abs(m.at(name)[0] - x - 0.1 * d) < 1e-6 and len(w._undo) == steps      # sofort zu sehen, erst nach der Pause gespeichert
        until(lambda: len(w._undo) > steps)
        pump(0.5)                                             # und es bleibt bei einem Schritt
        assert m.key() == name and name in t.layout_here() and len(w._undo) == steps + 1, (name, t.layout_here(), len(w._undo) - steps)
        assert abs(m.at(name)[0] - x - 0.1 * d) < 0.02 and abs(m.at(name)[1] - y) < 0.02, (name, m.at(name), (x, y))
        t.show_topic("texts")
        m.pick(name)
        assert m.box.isVisibleTo(t) and abs(m.nx.value() - 100 * m.at(name)[0]) < 0.1 and m.back_row.isVisibleTo(t)
        m.reset()
        pump(0.6)
        assert name not in t.layout_here() and m.key() == name
        QTest.keyClick(f, Qt.Key_Return)
        assert t.pview["open"] == ("struct" if name == "struct" else "insets")
        redone(w, w.undo)                                     # baut den Tab neu
        assert until(lambda: w.nmr_tab.fig_stop.isVisible()) and name in w.nmr_tab.layout_here()
        redone(w, w.redo)
    report.append("NMR figure by keyboard: structure and insets move with the arrow keys and by numbers, one undo step, automatic "
                  "again, card with Enter, also after undo: OK")


def figure_keys(w, pump, report):
    """Abbildung ohne Maus: Element wählen, verschieben, Zahlenfelder, automatisch, Text hinzufügen, Atome nach Namen."""
    def lay(t):
        return t.layout_here()
    for key in ("cv", "eps", "irms"):
        w.show_tab(key)
        pump(0.5)
        t = w.eps_panel if key == "eps" else w.__dict__[w._tab_spec(key)[0]]
        m, f = t.mover, t.fig_stop
        assert f.isVisible() and f.accessibleName().startswith(T("tab_figure") + ": "), (key, ascii(f.accessibleName()))
        assert QAccessible.queryAccessibleInterface(f).role() == R.Graphic
        QTest.keyClick(f, Qt.Key_PageDown)
        k = m.key()
        assert k is not None and k not in lay(t), (key, k)
        x, y = m.at(k)
        steps = len(w._undo)
        QTest.keyClick(f, Qt.Key_Left)
        QTest.keyClick(f, Qt.Key_Down)
        until(lambda: len(w._undo) > steps)
        pump(0.4)                                             # und es bleibt bei einem Schritt
        assert abs(m.at(k)[0] - x + 0.005) < 1e-3 and abs(m.at(k)[1] - y + 0.005) < 1e-3, (key, k, m.at(k), (x, y))
        assert list(lay(t)) == [k] and len(w._undo) == steps + 1, (key, list(lay(t)), len(w._undo) - steps)
        t.render()
        assert abs(m.at(k)[0] - x + 0.005) < 2e-3, (key, m.at(k), x)
        m.reset()
        assert not lay(t), (key, lay(t))                      # die automatische Lage bleibt ungespeichert
        x, y = m.at(k)
        m.put(k, 0.4, y)
        m.flush()
        assert abs(lay(t)[k][0] - 0.4) < 1e-3, (key, lay(t))
        m.reset()
        w.push_undo()
        redone(w, w.undo)
        redone(w, w.redo)
    w.show_tab("cv")
    pump(0.6)
    t = w.cv_tab
    n = len(t.st.get("extra_labels") or ())
    t.add_text()
    pump(0.5)
    own = t.st.get("extra_labels") or []
    assert len(own) == n + 1 and t.mover.key() == "xlab_" + own[-1]["id"], (own, t.mover.key())
    t.show_topic(None)
    w.undo()
    pump(0.6)
    w.show_tab("xray")
    pump(0.6)
    t = w.xray_tab
    for _ in range(60):                                       # erstes Bild entsteht im Hintergrund (Rechner unter Last)
        if t.F is not None:
            break
        pump(0.5)
    names = [a["label"] for a in t.F.mol.atoms][:2]
    t.pick_atoms(", ".join(names))
    assert len(t.sel) == 2 and t.sel_text().split(", ") == names, (ascii(t.sel_text()), names)
    t.pick_atoms("Qq99")                                      # unbekannt: Auswahl bleibt, Meldung nennt den Namen
    assert len(t.sel) == 2 and "Qq99" in w._toast.text()
    t.pick_atoms("")
    assert t.sel == []
    report.append("Figure by keyboard: elements move with the arrow keys and by numbers, one undo step, automatic places are never "
                  "stored, own text, atoms by name: OK")


def order_and_notices(w, pump, report):
    """Umordnen mit Strg+Pfeil (der Fokus geht mit) und Klick-Ziele einer Meldung mit F6 und Enter."""
    w.show_tab("cv")
    pump(0.6)
    w.activateWindow()
    pump(0.1)
    t = w.cv_tab
    names = [d["plain"] for d in t.chips.sig]
    assert len(names) >= 3, names
    t.chips.chips[0].setFocus()
    for i in (1, 2):
        QTest.keyClick(w.focusWidget(), Qt.Key_Right, Qt.ControlModifier)
        until(lambda: t.chips.focused() == i and [d["plain"] for d in t.chips.sig][i] == names[0])
        pump(0.5)                                             # der Fokus bleibt auch nach dem Zeichnen dort
        assert t.chips.focused() == i and [d["plain"] for d in t.chips.sig][i] == names[0], (i, t.chips.focused(), names)
    for _ in range(2):
        redone(w, w.undo)
    t = w.cv_tab
    assert until(lambda: [d["plain"] for d in t.chips.sig] == names), [d["plain"] for d in t.chips.sig]
    hit = []
    w.notify("selftest", links=[("ok", lambda: hit.append(1))])
    pump(0.2)
    w.focus_notice()
    assert w.focusWidget() is w._toast
    QTest.keyClick(w._toast, Qt.Key_Return)
    for _ in range(50):                                       # langsame Rechner: das Ausblenden braucht dort laenger
        pump(0.1)
        if hit and not w._toast.isVisible():
            break
    assert hit == [1] and not w._toast.isVisible(), (hit, w._toast.isVisible(), words(w.focusWidget() or w))
    report.append("Reordering keeps the focus on the measurement, links of a notice work with F6 and Enter: OK")


def compare_colors(w, demo, pump, report):
    """Farben neuer Zeilen im Vergleich und im Schnellvergleich: bisherige Palette wie immer, sonst die gewählte."""
    from elucida.app import curve_colors as CCOL
    from elucida.app import quick_compare as QC
    w.open_publication(demo)
    pump(0.4)
    cp = w.pub_page.compare_page
    w.pub_page.project_tabs.setCurrentWidget(cp)
    cp.open(next(x["uid"] for x in cp.items() if x["kind"] == "spectra"))
    pump(0.8)
    setting = w.settings.value(CCOL.SETTING)
    try:
        for name in ("classic", "safe"):
            pal = CCOL.PALETTES[name]
            w.settings.setValue(CCOL.SETTING, name)
            assert CCOL.name_of(w) == name
            it = {"st": {}}
            cp.sync_members(it)
            assert [m["color"] for m in it["st"]["members"]] == pal[:len(it["st"]["members"])] and len(it["st"]["members"]) >= 2
            data = {QC.GROUPS: {"g": {"files": [{"dir": f"d{i}", "title": str(i), "src": "cv"} for i in range(9)], "unrec": []}}}
            ms = next(x for x in QC.sync_items(data, "g", "Q", w) if x["part"] == "cv")["st"]["members"]
            assert [m["color"] for m in ms] == pal + pal[:1] and [m.get("ls") for m in ms] == [None] * 8 + ["dashdot"], ms[-1]
        t = cp.tab
        used = {m["color"] for m in t.st["members"]}
        n = len(t.st["members"])
        t.tbl.selectRow(0)
        t.add_measurement()
        new = [m for m in t.st["members"] if m["color"] not in used]
        assert len(t.st["members"]) == n + 1 and len(new) == 1 and new[0]["color"] in CCOL.SAFE, new
        t.st["members"].remove(new[0])
        t.fill_members()
        t.timer.stop()
        t.render()
    finally:
        w.settings.remove(CCOL.SETTING) if setting is None else w.settings.setValue(CCOL.SETTING, setting)
    report.append("Curve colours in comparisons and quick comparisons, ninth curve with its own line style: OK")


def palette(w, pump, report):
    """Geprüfte Kurvenfarben: Abstände nachgerechnet, vorhandene Kurven ändern sich nur auf Klick, ab der neunten eine Linienart."""
    import json
    from elucida.app import curve_colors as CCOL
    low = min_distances(CCOL.SAFE)
    assert low["normal"] >= 20 and min(low.values()) >= 10, low
    assert len(set(CCOL.SAFE)) == len(CCOL.PALETTES["classic"]) == 8
    looks = []
    for _ in range(20):
        looks.append(CCOL.next_look(None, looks))
    assert len({(x["color"], x.get("ls")) for x in looks}) == 20 and "ls" not in looks[7] and looks[8]["ls"] == "dashdot", looks[7:9]
    ms = [{"color": "#000000", "on": True}, {"color": "#000000", "ls": "dashdot", "on": True}]
    assert [CCOL.member_dash(ms, m) for m in ms] == ["-", "-."] and CCOL.member_dash(ms[1:], ms[1]) == "-"

    def drawn():
        out = {}
        for k in ("overlay", "uvkin", "hcell", "sec"):
            w.show_tab(k)
            pump(0.4)
            t = w.__dict__[w._tab_spec(k)[0]]
            t.ensure_rendered()
            out[k] = [(str(ln.get_color()), ln.get_linestyle()) for ln in t.F.ax.get_lines()]
        return out
    setting = w.settings.value(CCOL.SETTING)
    try:
        before = drawn()
        assert "colors" not in w.get_state() and CCOL.name_of(w) == "classic"
        CCOL.choose(w, "safe")
        pump(0.3)
        assert w.get_state()["colors"] == {"palette": "safe"} and drawn() == before      # die Wahl ändert nichts Vorhandenes
        assert CCOL.next_look(w, [])["color"] == "#000000" and CCOL.next_look(w, [{"color": "#000000"}])["color"] == CCOL.SAFE[1]
        steps = len(w._undo)
        assert CCOL.apply_existing(w) > 0 and len(w._undo) == steps + 1
        pump(0.5)
        after = drawn()
        assert after["uvkin"] != before["uvkin"] and after["overlay"] != before["overlay"], after
        assert not {c for v in after.values() for c, _ls in v} & (set(CCOL.PALETTES["classic"][1:]) - {"#e8231b", "#1764e8"}), after
        redone(w, w.undo)
        assert drawn() == before and w.curve_colors == {"palette": "safe"}
        CCOL.choose(w, "classic")
        assert "colors" not in json.loads(w._snap())
        assert CCOL.start_state(w.settings) == {}
    finally:
        w.settings.remove(CCOL.SETTING) if setting is None else w.settings.setValue(CCOL.SETTING, setting)
    report.append(f"Curve colours: checked palette (smallest distance {min(low.values()):.0f} for every type of colour vision), existing "
                  "curves change on request only, ninth curve gets its own line style: OK")


def min_distances(colors):
    """Kleinster Abstand (CIEDE2000) zweier Farben je Sehweise, auf hellem und dunklem Grund (Machado 2009, Stärke 1)."""
    from itertools import combinations
    import numpy as np
    from elucida.app.canvas_theme import dark_pixels
    seen = {"normal": np.eye(3),
            "protan": [[.152286, 1.052583, -.204868], [.114503, .786281, .099216], [-.003882, -.048116, 1.051998]],
            "deutan": [[.367322, .860646, -.227968], [.280085, .672501, .047413], [-.011820, .042940, .968881]],
            "tritan": [[1.255528, -.076749, -.178779], [-.078411, .930809, .147602], [.004733, .691367, .303900]]}
    xyz = np.array([[.4124564, .3575761, .1804375], [.2126729, .7151522, .0721750], [.0193339, .1191920, .9503041]])

    def lab(c, m):
        c = np.asarray(c, float) / 255
        c = np.clip(np.array(m) @ np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4), 0, 1)
        x = xyz @ c / np.array([.95047, 1, 1.08883])
        f = np.where(x > .008856, np.cbrt(x), 7.787 * x + 16 / 116)
        return 116 * f[1] - 16, 500 * (f[0] - f[1]), 200 * (f[1] - f[2])

    def dist(p, q):
        (l1, a1, b1), (l2, a2, b2) = p, q
        c = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
        g = .5 * (1 - np.sqrt(c ** 7 / (c ** 7 + 25 ** 7)))
        a1, a2 = a1 * (1 + g), a2 * (1 + g)
        c1, c2, h1, h2 = np.hypot(a1, b1), np.hypot(a2, b2), np.degrees(np.arctan2(b1, a1)) % 360, np.degrees(np.arctan2(b2, a2)) % 360
        gray = c1 * c2 < 1e-12
        dh = 0 if gray else (h2 - h1 + 180) % 360 - 180
        h = h1 + h2 if gray else (h1 + h2) / 2 if abs(h1 - h2) <= 180 else (h1 + h2 + (360 if h1 + h2 < 360 else -360)) / 2
        big_h, lm, c = 2 * np.sqrt(c1 * c2) * np.sin(np.radians(dh / 2)), (l1 + l2) / 2, (c1 + c2) / 2
        t = 1 - .17 * np.cos(np.radians(h - 30)) + .24 * np.cos(np.radians(2 * h)) + .32 * np.cos(np.radians(3 * h + 6)) \
            - .2 * np.cos(np.radians(4 * h - 63))
        sl, sc, sh = 1 + .015 * (lm - 50) ** 2 / np.sqrt(20 + (lm - 50) ** 2), 1 + .045 * c, 1 + .015 * c * t
        rt = -np.sin(np.radians(60 * np.exp(-((h - 275) / 25) ** 2))) * 2 * np.sqrt(c ** 7 / (c ** 7 + 25 ** 7))
        return float(np.sqrt(((l2 - l1) / sl) ** 2 + ((c2 - c1) / sc) ** 2 + (big_h / sh) ** 2 + rt * (c2 - c1) / sc * big_h / sh))
    assert abs(dist((50, 2.6772, -79.7751), (50, 0, -82.7485)) - 2.0425) < 1e-3       # Prüfwert Sharma 2005
    rgb = np.array([[int(c[i:i + 2], 16) for i in (1, 3, 5)] for c in colors], np.uint8)
    return {k: min(dist(p, q) for ground in (rgb, dark_pixels(rgb.copy())) for p, q in combinations([lab(c, m) for c in ground], 2))
            for k, m in seen.items()}


def schemes(report):
    """Farbrollen: Text 4,5:1 (hoher Kontrast 7:1), Fokusring, Kästchenrand und Bedienelemente 3:1 auf jeder Fläche."""
    from PySide6.QtGui import QColor

    def lum(c):
        v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in QColor(c).getRgbF()[:3]]
        return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]

    def ratio(a, b):
        x, y = sorted((lum(a), lum(b)), reverse=True)
        return (x + .05) / (y + .05)
    for look, c in STYLE.COLORS.items():
        need = 7.0 if "contrast" in look else 4.5
        for bg in ("card", "window", "field"):
            for role in ("text", "text2", "note", "warn"):
                assert ratio(c[role], c[bg]) >= need, (look, role, bg, round(ratio(c[role], c[bg]), 2))
            for role in ("focus", "check_border"):
                assert ratio(c[role], c[bg]) >= 3.0, (look, role, bg, round(ratio(c[role], c[bg]), 2))
        assert ratio(c["on_accent"], c["accent"]) >= 4.5, look
    report.append(f"Colour schemes ({len(STYLE.COLORS)}): text, warnings, focus ring and boxes stand out on every surface: OK")


def word(d, report):
    """Word-SI: Bilder mit Alternativtext, Überschriften als Überschriften, Dokumenttitel ohne Programm und Person."""
    import re
    import zipfile
    from PIL import Image
    from elucida import APP_NAME
    from elucida.si import lines as SI
    d.mkdir(exist_ok=True)
    png = d / "a.png"
    Image.new("RGB", (40, 30), "white").save(png)
    blocks = [("synthesis", "X1"), ("image", str(png), 8, 6), ("char", "<b>IR</b>: 1700."), ("pagebreak",), ("image", str(png), 8, 6),
              ("figcap", "Spectra of <b>X1</b> in CH<sub>2</sub>Cl<sub>2</sub> \"a\" < b"), ("heading", "X1: optimization"),
              ("text", "Energy"), ("image", str(png), 5, 4)]
    for name, bl in (("X1 SI", blocks), ("Paper SI", [("title", "A <i>paper</i>", "", ""), ("toc",), ("section", "1. Methods")] + blocks)):
        with zipfile.ZipFile(SI.write_docx(d / f"{name}.docx", bl)) as z:
            x, core_ = z.read("word/document.xml").decode("utf-8"), z.read("docProps/core.xml").decode("utf-8")
        descr = re.findall(r'<wp:docPr [^>]*descr="([^"]*)"', x)
        assert len(descr) == 3 and descr[0] == "Reaction scheme: synthesis of X1" and descr[1].startswith("Spectra of X1 in CH") \
            and "X1: optimization" in descr[2], descr
        assert re.search(r'<w:pStyle w:val="Heading\d"/>', x), name
        title = re.search(r"<dc:title>(.*?)</dc:title>", core_).group(1)
        assert title == ("A paper" if "toc" in str(bl) else "X1 SI"), title
        assert APP_NAME not in core_ and "creator" not in core_ and "modified" not in core_, core_
    report.append("Word SI: alternative text for every picture, real headings, document title without program or person: OK")


class Stray(QObject):
    """Merkt sich jedes Element, das ohne Platz im Fenster gezeigt wird: Qt macht daraus ein eigenes Fenster, das kurz aufblitzt.
    Nur unter Windows: ein Filter für die ganze Anwendung bekommt auch die inneren Elemente der Webseiten, und dafür stürzt PySide auf
    den anderen Systemen ab. Die geprüfte Reihenfolge des Einhängens ist überall gleich."""

    def __init__(self):
        super().__init__()
        self.got = []
        if sys.platform == "win32":
            QApplication.instance().installEventFilter(self)

    def eventFilter(self, o, ev):
        if ev.type() == QEvent.Show and isinstance(o, QWidget) and o.isWindow() and o.windowType() == Qt.Window \
                and not isinstance(o, (QMainWindow, QDialog)):
            self.got.append(words(o))
        return False


def popup_over_web(w, report, demo, pump):
    """Exportfenster über dem Zeicheneditor: der Fokus darf in die Webseite wandern; Esc, Klick daneben, auf den Knopf und
    Größenänderung schließen, ein Klick ins Exportfenster nicht."""
    from PySide6.QtCore import QPoint
    from elucida.app import export_popup as POP
    from elucida.app.drawing_editor import DrawingEditor
    assert w.open_project(demo / "S3", ask=False) is not False
    for key in w._tab_keys:
        w.show_tab(key)
        pump(0.4)
        ed = next((e for e in w.findChildren(DrawingEditor) if e.isVisible()), None)
        if ed is not None:
            break
    assert ed is not None, w._tab_keys
    win, b, tall = w.windowHandle(), POP.export_button(w), w.height()
    for _ in range(200):                                      # Webseite geladen: sie hat ihr Eingabefeld
        if ed.view.focusProxy() is not None:
            break
        pump(0.05)

    def shown():
        pop = POP.toggle(w)
        pump(0.1)
        assert pop is not None and pop.isVisible() and w.__dict__.get("_export_popup") is pop
        return pop

    def gone():
        pump(0.1)
        return "_export_popup" not in w.__dict__
    click = lambda at: QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, at)      # noqa: E731
    mid = lambda x: x.mapTo(w, x.rect().center())                                     # noqa: E731
    pop = shown()
    for _ in range(3):                                        # Fokus hin und her: hier stürzte es ab
        ed.view.setFocus(Qt.OtherFocusReason)
        pump(0.05)
        pop.save.setFocus(Qt.OtherFocusReason)
        pump(0.05)
    click(pop.mapTo(w, QPoint(6, 6)))
    pump(0.1)
    assert pop.isVisible(), "Klick ins Exportfenster"
    at = next(p for p in (mid(ed.view), ed.view.mapTo(w, QPoint(20, ed.view.height() - 20))) if not pop.geometry().contains(p))
    click(at)
    assert gone(), "Klick in die Webseite"
    shown()
    click(mid(b))
    assert gone(), "Klick auf den Knopf"
    pop = shown()
    QTest.keyClick(pop.save, Qt.Key_Escape)
    assert gone(), "Esc"
    shown()
    w.resize(w.width(), tall - 20)
    assert gone(), "Groesse"
    w.resize(w.width(), tall)
    report.append("Export popover over the drawing editor: focus moves into the page, Esc, click beside, button and resize close it: OK")


def run(section, report, out, w0, pump):
    from PySide6.QtWidgets import QPushButton
    from elucida.app.main_window import MainWindow
    from elucida.core import gpu3d, images, uvvis
    logs = [(m, m.LOG) for m in (uvvis, images, gpu3d)]       # das zweite Fenster nimmt die Meldungen an sich, danach w0 wieder
    own, web = w0.settings.value("ui/panel_cv"), os.environ.get("ELUCIDA_NMRWEB")
    w0.settings.setValue("ui/panel_cv", True)
    os.environ["ELUCIDA_NMRWEB"] = "1"                        # die NMR-Seiten der neuen Oberfläche gibt es nur mit der Webseite
    stray = Stray()
    w = MainWindow()                                          # eigenes: ε- und Projektseite entstehen mit dem Fenster (neue Oberfläche)
    w.resize(1500, 900)
    w.show()                                                  # verborgen gäbe es keinen einzigen Halt
    w.activateWindow()                                        # ohne aktives Fenster meldet Qt keinen Fokuswechsel
    pump(0.2)
    try:
        with section:
            told = []
            w.log_signal.connect(told.append)
            demo = w.open_demo_publication(out / "access_demo")
            assert demo, told[-3:]                            # der Grund steht nur im Protokoll
            assert w.open_project(demo / "S3", ask=False) is not False
            pump(0.5)
            bad, halts, off = [], {}, []
            for name, tab in pages(w, out, pump):
                halts[name] = look(w, name, bad)
                for i in list(getattr(tab, "_pages", [])):
                    tab.right_tabs.setCurrentIndex(i)
                    pump(0.1)
                    if i != tab._pages[0]:
                        look(w, f"{name} {ascii(tab.right_tabs.tabText(i))}", bad)
                    for key in list(tab.topics):
                        if tab.topic_on(key):
                            tab.show_topic(key)
                            pump(0.02)
                            look(w, f"{name} {i} {key}", bad, rounds=False)
                            if tab.topics[key].isVisible():
                                off += [(name, i, key, *r) for r in rhythm(tab.topics[key])]
                if getattr(tab, "_pages", None):
                    tab.right_tabs.setCurrentIndex(tab._pages[0])
                    pump(0.05)
            assert not bad, (len(bad), sorted({b_[0] for b_ in bad}), bad[:12])
            assert min(halts.values()) >= 8, halts
            assert not off, (len(off), off[:12])              # ein Abstand für alle Karten (Nutzerwunsch 2026-12-23)
            report.append(f"Keyboard and screen reader: Tab and Shift+Tab run through every page ({len(halts)} pages, up to "
                          f"{max(halts.values())} stops), every stop has a name, a role and its state: OK")
        with section:
            # Exportfenster über einer eingebetteten Webseite
            popup_over_web(w, report, demo, pump)
        with section:
            # Fokusring: nur nach der Tab-Taste, um das Element herum; Umschalter und Kacheln melden ihren Zustand
            assert w.open_project(demo / "S3", ask=False) is not False
            w.show_tab("cv")
            pump(0.4)
            t = w.cv_tab
            w.activateWindow()                                # ohne aktives Fenster meldet Qt keinen Fokuswechsel
            pump(0.1)
            stops(w, limit=6)
            ring, x = QApplication.instance()._focus_ring, w.focusWidget()
            assert ring.isVisible() and ring.w is x and ring.width() == x.width() + 2 * ring.GAP, (words(x), ring.size())
            b = next(b_ for b_ in w.findChildren(QPushButton) if b_.isVisible() and b_.isEnabled() and b_ is not x)
            w.setAttribute(Qt.WA_KeyboardFocusChange, False)  # wie nach einem Mausklick
            b.setFocus(Qt.MouseFocusReason)
            assert not ring.isVisible()
            seg = t.seg_page
            seg.setFocus()
            QTest.keyClick(w.focusWidget(), Qt.Key_End)
            pump(0.2)
            assert seg.current == len(seg.items) - 1 and w.focusWidget() is seg.parts[-1], (seg.current, words(w.focusWidget()))
            st = [QAccessible.queryAccessibleInterface(p_) for p_ in seg.parts]
            assert [bool(i_.state().checked) for i_ in st] == [False] * (len(st) - 1) + [True] and st[0].role() == R.RadioButton
            assert st[0].text(QAccessible.Name) == T("tab_figure")
            del st                                            # gehört Qt: ein toter Wrapper stürzt später ab (_held_qt_items)
            QTest.keyClick(w.focusWidget(), Qt.Key_Home)
            assert seg.current == 0
            w.show_tab("export")
            pump(0.4)
            et = w.export_tab
            c = et.cards[0]
            on = c.selected
            c.setFocus()
            assert et.current == 0 and QAccessible.queryAccessibleInterface(c).state().checked == on, \
                (et.current, c.hasFocus(), on, w.isActiveWindow(), words(w.focusWidget() or w), words(QApplication.activeWindow() or w))
            QTest.keyClick(c, Qt.Key_Space)
            assert et.cards[0].selected != on and QAccessible.queryAccessibleInterface(et.cards[0]).state().checked != on
            QTest.keyClick(et.cards[0], Qt.Key_Space)
            QTest.keyClick(et.cards[0], Qt.Key_Right)
            assert w.focusWidget() is et.cards[1] and et.cards[0].focusPolicy() == Qt.NoFocus
            report.append("Focus ring (keyboard only), switches and export tiles tell their state: OK")
        with section:
            # Eingabetabelle der Synthese: Tab von Zelle zu Zelle, danach hinaus, auch mit offener Eingabe
            w.show_tab("syn")
            pump(0.4)
            tb = w.syn_tab.tbl
            assert isinstance(tb, STYLE.EntryTable) and tb.rowCount() > 1
            cols = [c_ for c_ in range(tb.columnCount()) if not tb.isColumnHidden(c_)]
            tb.setFocus()
            tb.setCurrentCell(0, cols[0])
            QTest.keyClick(tb, Qt.Key_Tab)
            assert tb.currentColumn() == cols[1] and w.focusWidget() is tb
            tb.setCurrentCell(tb.rowCount() - 1, cols[-1])
            QTest.keyClick(tb, Qt.Key_Tab)
            assert w.focusWidget() is not tb, "Tabelle hält die Tab-Taste fest"
            tb.setFocus()
            tb.setCurrentCell(0, cols[0])
            QTest.keyClick(tb, Qt.Key_Backtab, Qt.ShiftModifier)
            assert w.focusWidget() is not tb
            report.append("Entry table: Tab moves through the cells and leaves after the last one: OK")
        with section:
            figure_keys(w, pump, report)
        with section:
            nmr_keys(w, pump, report)
        with section:
            order_and_notices(w, pump, report)
        with section:
            palette(w, pump, report)
        with section:
            compare_colors(w, demo, pump, report)
        with section:
            assert not stray.got, (len(stray.got), sorted(set(stray.got))[:8])
            report.append("No element ever appears as a window of its own while pages are built: OK")
        with section:
            schemes(report)
        with section:
            word(out / "access_word", report)
    finally:
        w.close_project()
        w.close()
        w.deleteLater()
        for m, log in logs:
            m.LOG = log
        QApplication.instance().removeEventFilter(stray)
        os.environ.pop("ELUCIDA_NMRWEB") if web is None else os.environ.update(ELUCIDA_NMRWEB=web)
        w0.settings.remove("ui/panel_cv") if own is None else w0.settings.setValue("ui/panel_cv", own)
