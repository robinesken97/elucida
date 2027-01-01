"""elucida/tabs/panel_move.py - Elemente der Abbildung ohne Maus verschieben (neue Oberfläche).

`FigureStop` macht die Abbildung zu einem Halt der Tab-Taste und nennt sie dem Bildschirmleser (Unterschrift, Messungen,
Ergebnisse); `Mover` verschiebt darin Texte, Legende, Inset, Pfeil, Balken und Bilder mit den Pfeiltasten oder über Zahlenfelder.
Beides geht denselben Weg wie das Ziehen mit der Maus (`Dragger.moved` -> `layout_changed`): nur Bewegtes wird gespeichert, ein
Rückgängig-Schritt je Pause. Eine automatische Lage wird nur gezeigt, nie festgehalten."""
from __future__ import annotations

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QWidget

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.tabs import base as TABS

STEP, FAR = 0.005, 0.05                                      # Pfeiltaste und Umschalt+Pfeiltaste (Anteil der Achsen)
POINTS = 400                                                 # Moleküle: Lage in Punkt neben dem Atom, 0.005 -> 2 pt
KINDS = (("legend", "legend"), ("inset", "inset"), ("image_kuevette", "photo"), ("image_struktur", "struct"),
         ("image_ref", "struct"), ("image_std", "struct"), ("image_", "image"), ("arrow", "arrow"), ("scale_bar", "bar"))


class FigureStop(QLabel):
    """Durchsichtiges Bild genau über der Zeichenfläche: Fokus und Zugangsname; die Maus geht hindurch. Als `QLabel` mit Bild
    trägt es die Rolle „Grafik“, die Zeichenfläche von matplotlib hätte keine."""
    focus_radius = 10

    def __init__(self, tab):
        super().__init__(tab.host)
        self.tab = tab
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        pm = QPixmap(1, 1)
        pm.fill(Qt.transparent)
        self.setPixmap(pm)
        self.setFocusPolicy(Qt.TabFocus)
        self.hide()

    def follow(self):
        area = self.tab.figure_area()
        self.setVisible(area is not None)
        if area is not None and self.geometry() != area:
            self.setGeometry(area)

    def describe(self):
        tab = self.tab
        cap = P.plain(tab.figure_caption()).removeprefix("Figure Sn:").strip()
        cap = cap or (T("tab_" + tab.STATE_KEY) if "tab_" + tab.STATE_KEY in TABS.TEXTS_ else "")
        self.setAccessibleName(T("tab_figure") + (f": {cap}" if cap else ""))
        parts = [str(d.get("plain") or P.plain(d["title"])) for d in tab.chips.sig or () if d.get("visible", True)]
        parts += [" ".join(P.plain(str(x)) for x in k[:2]) for k in getattr(tab.kpi_box, "items", ())]
        self.setAccessibleDescription(", ".join(p for p in parts if p) + ". " + T("acc_fig_keys"))

    def keyPressEvent(self, ev):
        m, k = self.tab.mover, ev.key()
        turn = {Qt.Key_PageUp: -1, Qt.Key_PageDown: 1}.get(k)
        go = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, 1), Qt.Key_Down: (0, -1)}.get(k)
        if turn is not None:
            return m.turn(turn)
        if go is not None and not ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            return m.nudge(*(x * (FAR if ev.modifiers() & Qt.ShiftModifier else STEP) for x in go))
        if k in (Qt.Key_Return, Qt.Key_Enter) and m.key() is not None:
            return self.tab.open_element(m.key())
        super().keyPressEvent(ev)


class Mover(QObject):
    """Bewegliche Elemente der gezeigten Abbildung; das gewählte ist `tab._el` (dasselbe wie nach einem Klick ins Bild)."""
    TIPS = ("acc_pos_x", "acc_pos_y", "acc_pos_tip")          # worauf sich die Zahlen beziehen

    def __init__(self, tab):
        super().__init__(tab)
        self.tab, self.lay0, self.moved, self.shot = tab, None, {}, None
        self.box = None                                      # Zeilen im Thema „Texte“
        self.timer = QTimer(self, singleShot=True, interval=600)
        self.timer.timeout.connect(self.flush)

    # -- Elemente ---------------------------------------------------------------------------------------------
    def keys(self):
        F = self.tab.F
        if F is None or self.tab.dragger is None or not hasattr(F, "current_layout"):
            return []
        out = [k for k in F.current_layout() if k != "legend"
               and (a := F.ann_items.get(k) or getattr(F, "axes_items", {}).get(k)) is not None and a.get_visible()]
        return out + (["legend"] if getattr(F, "legend", None) is not None and F.legend.get_visible() else [])

    def key(self):
        return self.tab._el if self.tab._el in self.keys() else None

    def name(self, k):
        F = self.tab.F
        r = next((r for r in getattr(F, "label_rows", ()) if r["key"] == k), None)
        if r is not None:
            t = r["text"] if r["text"] is not None else r["auto"]
        else:
            kind = next((v for p, v in KINDS if k.startswith(p)), None)
            if kind is not None:
                return T("acc_el_" + kind)
            t = F.ann_items[k].get_text() if k in F.ann_items else ""
        return TABS._label_line(t) or T("acc_el_text")

    def names(self):
        """[(Name, Schlüssel)], gleiche Namen durchgezählt."""
        ks = self.keys()
        ns = [self.name(k) for k in ks]
        return [(n if ns.count(n) == 1 else f"{n} ({ns[:i + 1].count(n)})", k) for i, (n, k) in enumerate(zip(ns, ks))]

    # -- Lage -------------------------------------------------------------------------------------------------
    def in_axes(self):
        """Lage in Achsenbruchteilen? (Moleküle: Punkt neben dem Atom)"""
        return isinstance(self.tab.F, core.Figure)

    def at(self, k):
        """Linke untere Ecke des Elements, wie sie im Layout steht."""
        F = self.tab.F
        if k == "legend" and not isinstance(F.legend._loc, tuple):   # automatisch gesetzt
            b = F.legend.get_window_extent(self.tab.canvas.get_renderer())
            return tuple(float(v) for v in F.ax.transAxes.inverted().transform((b.x0, b.y0)))
        return tuple(F.current_layout()[k][:2])

    def put(self, k, x, y):
        F, tab = self.tab.F, self.tab
        if self.lay0 is None or self.shot is not F:
            self.flush()
            self.lay0, self.shot = F.current_layout(), F
        if k.startswith("xlab_"):                             # eigene Labels gelten nur im Bild
            x, y = min(max(x, 0.0), 1.0), min(max(y, 0.0), 1.0)
        if k == "legend":
            F.legend._loc = (x, y)
        elif k in F.ann_items:
            F.ann_items[k].xyann = (x, y)
        else:
            a = F.axes_items[k]
            p, q = a.get_position(), F.ax.get_position()
            a.set_position([q.x0 + x * q.width, q.y0 + y * q.height, p.width, p.height])
        self.moved = {n: v for n, v in F.current_layout().items() if self.lay0.get(n) != v}   # wie `Dragger.moved`
        tab.canvas.draw_idle()
        self.timer.start()
        self.sync()

    def flush(self, drawing=False):
        """Bewegung speichern (nach einer Pause, vor jedem neuen Zeichnen)."""
        self.timer.stop()
        moved, k, was, self.moved, self.lay0, self.shot = self.moved, self.key(), self.shot, {}, None, None
        if not moved:
            return
        d, tab = self.tab.dragger, self.tab
        report = getattr(d, "on_change", None) or getattr(d, "cb", None)      # ε-Tab bzw. Tabs mit Achsen
        if report is not None:
            report(moved)
        elif hasattr(tab, "labels_moved") and tab.F is not None:               # Molekül: alle Lagen der Labels
            tab.labels_moved(dict(tab.F.current_layout(), **moved))
        if was is not tab.F and not drawing:                  # inzwischen neu gezeichnet, noch mit der alten Lage
            tab.render()
        if k is not None:
            self.sync()
            self.say(k)

    def forget(self):
        """Noch nicht gespeicherte Bewegung verwerfen (Rückgängig)."""
        self.timer.stop()
        self.moved, self.lay0, self.shot = {}, None, None

    def say(self, k):
        t = dict((b, a) for a, b in self.names()).get(k, "")
        if self.in_axes():
            t = T("acc_el_at", el=t, x=f"{self.at(k)[0] * 100:.0f}", y=f"{self.at(k)[1] * 100:.0f}")
        STYLE.announce(self.tab.fig_stop, t)

    def turn(self, d):
        """Bild auf/ab: voriges oder nächstes Element wählen."""
        ks = self.keys()
        if ks:
            i = ks.index(self.key()) + d if self.key() is not None else 0 if d > 0 else -1
            self.pick(ks[i % len(ks)])
            self.say(self.key())

    def pick(self, k):
        self.tab._mark_element(k)
        self.sync()

    def nudge(self, dx, dy):
        k = self.key()
        if k is None:
            return self.turn(1)
        x, y = self.at(k)
        f = 1 if self.in_axes() else POINTS
        self.put(k, x + dx * f, y + dy * f)

    # -- Zeilen im Thema „Texte“ --------------------------------------------------------------------------------
    def build(self, t):
        self.box = t.add(QWidget())
        inner = P.Topic()
        v = P.QVBoxLayout(self.box)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(inner)
        inner.head(T("acc_pos"))
        self.sel = P.Select(None, P.WIDE_W)
        self.sel.setPlaceholderText(T("choose"))
        self.sel.picked.connect(self.pick)
        inner.field(T("acc_pos_el"), self.sel)
        self.nx, self.ny = (P.Number(decimals=1, lo=-100, hi=200, step=0.5, width=82, tip=T(k)) for k in self.TIPS[:2])
        for n in (self.nx, self.ny):
            n.edited.connect(lambda _v: self.key() is not None and self.put(self.key(), self.nx.value() / 100, self.ny.value() / 100))
        self.row = inner.field(T("acc_pos_xy"), self.nx, self.ny, tip=T(self.TIPS[2]))
        self.back = P.TextButton(T("acc_pos_auto"), "reset")
        self.back.clicked.connect(self.reset)
        self.back_row = inner.line(self.back)

    def sync(self):
        if self.box is None:
            return
        on = self.in_axes() and bool(self.keys())
        self.box.setVisible(on)
        if not on:
            return
        k = self.key()
        self.sel.set_items(self.names())
        self.sel.show_data(k)
        self.row.setVisible(k is not None)
        own = k is not None and (k in self.moved or k in self.tab.layout_here())
        self.back_row.setVisible(own and k is not None and not k.startswith("xlab_"))
        if k is not None and not (self.nx.hasFocus() or self.ny.hasFocus()) or k is not None and k in self.moved:
            for n, v_ in zip((self.nx, self.ny), self.at(k)):
                n.set_value(round(v_ * 100, 1), own or k.startswith("xlab_"))

    def reset(self):
        """Lage wieder automatisch wählen."""
        k = self.key()
        self.flush()
        self.tab.drop_place(k)
        if k in self.keys():
            self.pick(k)