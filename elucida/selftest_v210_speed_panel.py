"""elucida/selftest_v210_speed_panel.py - Selbsttest-Gruppe „v210_speed_panel“: Themen der Karte, die erst beim Öffnen entstehen.
Jedes Thema jedes Tabs öffnen, auch mit Rückgängig, während es offen ist: gleicher Stand, gleich beim ersten Bild fertig; was
verborgen ist, bleibt ungestaltet. Keine Zeitgrenzen. Erfundene Daten (Beispielprojekt). Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import json
from pathlib import Path

from elucida.selftest_exports import Bench, pump, until

LATE = ("axes", "curves", "texts", "font", "size")


def _tabs(w):
    """(Schlüssel, Tab holen) je Tab mit Karte; der Tab wird nach jedem Neuaufbau frisch geholt."""
    for key in [k for k in w._tab_keys if k not in ("compound", "export")]:
        w.show_tab(key)
        pump(0.25)

        def get(key=key):
            return w.main_tabs.widget(w._tab_keys.index(key))
        if hasattr(get(), "pview") and hasattr(get(), "topics"):
            yield key, get


def _ready(get):
    """Warten, bis die Abbildung gezeichnet, die Karte danach abgeglichen und ein Rückgängig-Schritt zu Ende ist."""
    until(lambda: getattr(get(), "_first_done", True) and not get()._sync_timer.isActive() and not get().main._restoring)
    pump(0.05)


def _state(w):
    return json.dumps(w.get_state(), sort_keys=True, default=str)


def _seen(topic):
    """Was im Thema zu sehen ist: [(Klasse, Text oder Wert, bedienbar)]."""
    from PySide6.QtWidgets import QComboBox, QWidget
    return [(type(x).__name__, x.currentText() if isinstance(x, QComboBox) else x.text() if callable(getattr(x, "text", None)) else "",
             x.isEnabled()) for x in topic.findChildren(QWidget) if x.isVisible()]


def _open(t, key):
    if key != "item":
        t.show_topic(key)
    elif t.chips.chips and t.pview["open"] != "item":
        t.pick_item(0)
    return t.card.topic is t.topics[key]


def hidden_cost(w, report):
    """Frisch gebaute Tabs: gemeinsame Themen noch leer, die frühere Spalte und geschlossene Themen kaum gestaltet."""
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QWidget
    from elucida.app import panel as P
    n_late = 0
    for key, get in _tabs(w):
        t = get()
        if not t.RAW_COLUMN or key == "eps":                   # den Inhalt von eps baut das Hauptfenster
            continue
        w.replace_tab(key)
        t = get()
        waiting = [k for k in t._fills if k in LATE]
        assert t.pview["open"] not in t._fills, (key, t.pview["open"])
        for k in set(waiting) & {"font", "size"}:              # in den anderen stehen die Zeilen des Tabs schon
            assert not t.topics[k].findChildren(P.FieldRow), (key, k, "built too early")
        n_late += len(waiting)
        col = t._left_parts[3]
        inside = col.findChildren(QWidget)
        done = sum(x.testAttribute(Qt.WA_WState_Polished) for x in inside)
        if key not in ("xray", "dft"):                         # dort schaltet der Tab beim Füllen viele alte Zeilen um
            assert done <= 0.5 * len(inside) + 20, (key, "old column is styled", done, len(inside))
        t.build_topics()
        assert not t._fills and all(t.topics[k].form.count() for k in waiting), (key, waiting)
    assert n_late >= 30, n_late
    report.append(f"Panel tabs: {n_late} shared topics wait for their first use, hidden parts are not styled: OK")


def every_topic(w, report):
    """Jedes Thema öffnen: schon das erste Bild stimmt (ein weiterer Abgleich ändert nichts), der Stand bleibt. Mit einem später
    gebauten oder dem ersten eigenen Thema offen eine Änderung zurücknehmen: derselbe Stand, dasselbe Thema offen und fertig."""
    shown = undone = 0
    for key, get in _tabs(w):
        _ready(get)
        before = _state(w)
        rows = {}
        for k in list(get().topics):
            t = get()
            if not t.topic_on(k) and not t.topic_pages(k) or not _open(t, k):
                continue
            first = _seen(t.topics[k])
            t.sync_panel()
            if t.card.topic is not t.topics[k]:                # gilt mit diesen Daten nicht (z. B. keine Struktur): geht wieder zu
                continue
            assert _seen(t.topics[k]) == first, (key, k, "not ready at once", first, _seen(t.topics[k]))
            rows[k] = [x[0] for x in first]
            shown += 1
            pump(0.03)
        _ready(get)
        if key != "nmr":                                       # Blick in die Auswertungen trägt dort Vorgaben ein (bekannt)
            assert _state(w) == before, (key, "looking changed the state")
        if key in ("nmr", "eps") or getattr(get(), "cmb_size", None) is None:
            continue
        own = next((k for k in rows if k not in LATE and k != "item"), None)
        for k in [k for k in rows if k in LATE or k == own]:
            get().show_topic(k)
            n = len(w._undo)
            box = get().cmb_size                               # Größe: betrifft nur diesen Tab, nur er wird neu gebaut
            box.setCurrentIndex((box.currentIndex() + 1) % box.count())
            assert until(lambda: len(w._undo) > n), (key, k, "no undo step")
            w.undo()
            _ready(get)
            t = get()
            assert _state(w) == before, (key, k, "undo did not restore the state")
            assert t.card.topic is t.topics[k] and k not in t._fills, (key, k, "topic closed by the rebuild")
            assert [x[0] for x in _seen(t.topics[k])] == rows[k], (key, k, "other rows after the rebuild")
            undone += 1
    assert shown >= 120 and undone >= 50, (shown, undone)
    report.append(f"Panel tabs: {shown} topics opened, {undone} times undone with the topic open, state and rows the same: OK")


def late_texts(w, report):
    """Textliste vor ihrem Bau: Zeilen sind bekannt, die Suche nach einem Feld baut das Thema, der Text wirkt."""
    from elucida.tabs import base as TABS
    w.show_tab("cv")
    w.replace_tab("cv")
    t = w.cv_tab
    t.ensure_rendered()
    pump(0.3)
    late = t.label_card
    assert isinstance(late, TABS.LateLabels) and late.card is None and late.rows, "text list built too early"
    keys = [r["key"] for r in late.rows]
    table = late.table                                         # fragt nach einem Teil der Karte
    assert t.label_card.table is table and sorted(r["key"] for r in t.label_card.rows if not r.get("group")) == sorted(keys)
    assert late.rows is t.label_card.rows
    w.replace_tab("cv")
    t = w.cv_tab
    pump(0.3)
    assert "font" in t._fills
    t.reveal(t.tf_card.sp_line)
    assert t.card.topic is not None and "font" not in t._fills
    report.append("Figure texts: the list is built when it is needed, rows and search as before: OK")


def tab_key(w, report):
    """Ein später gebautes Thema steht für die Tab-Taste zwischen dem Kopf der Karte und der Leiste, von oben nach unten."""
    from PySide6.QtCore import QPoint, Qt
    w.show_tab("hcell")
    w.replace_tab("hcell")
    t = w.hcell_tab
    for k in ("font", "size", "axes"):
        t.show_topic(k)
        pump(0.2)
        chain, x = [], t.nextInFocusChain()
        while x is not None and x is not t:
            if t.isAncestorOf(x) and x.isVisible() and x.isEnabled() and x.focusPolicy() & Qt.TabFocus:
                chain.append(x)
            x = x.nextInFocusChain()
        where = [("topic" if t.topics[k].isAncestorOf(x) else "dock" if t.dock.isAncestorOf(x) else "head" if x is t.card.close_ else "")
                 for x in chain]
        a = where.index("topic")
        n = where.count("topic")
        assert n >= (1 if k == "size" else 3) and where[a:a + n] == ["topic"] * n and where.index("head") < a < where.index("dock"), (k, where)
        ys = [x.mapTo(t.card, QPoint(0, x.height() // 2)).y() for x in chain[a:a + n]]
        assert all(q >= p - 16 for p, q in zip(ys, ys[1:])), (k, ys)
    report.append("Topics built later: the Tab key goes through them from top to bottom, before the dock: OK")


def chip_widths(w, report):
    """Dateileiste: beim ersten Zeigen eines Tabs hat jeder sichtbare Eintrag die Breite seines Namens (war: abgeschnitten)."""
    from elucida.app.panel import Chips
    n = 0
    w.resize(1600, 1000)
    pump(0.2)
    for key in ("epr", "cv", "nmr", "hplc", "fluo"):
        w.show_tab(key)
        pump(0.4)
        for row in w.__dict__[w._tab_spec(key)[0]].findChildren(Chips):
            for c in row.chips:
                if c.isVisible():
                    n += 1
                    assert c.width() == c.sizeHint().width(), (key, c.d["plain"], c.width(), c.sizeHint().width())
    assert n >= 12, n
    report.append(f"File chips keep the width of their names when a tab is shown first ({n}): OK")


def run(section, report, out, pub=None):
    b = None

    def win():
        nonlocal b
        if b is None:
            b = Bench(Path(out) / "v210_speed_panel", pub)
            b.win.open_project(b.prj, ask=False, recent=False)
            pump(0.5)
        return b.win
    try:
        with section:
            # v210 Tempo: Dateileiste beim ersten Zeigen
            chip_widths(win(), report)
        with section:
            # v210 Tempo: gemeinsame Themen entstehen erst beim Öffnen
            hidden_cost(win(), report)
        with section:
            # v210 Tempo: jedes Thema öffnen und dabei zurücknehmen
            every_topic(win(), report)
        with section:
            # v210 Tempo: Textliste der Abbildung bei Bedarf
            late_texts(win(), report)
        with section:
            # v210 Tempo: Tab-Taste durch später gebaute Themen
            tab_key(win(), report)
    finally:
        if b is not None:
            b.close()
