"""Gewählte Kurve (seit 2.1): Klick auf eine Kurve hebt sie in der Vorschau hervor und zeigt oben in der Karte, in jedem Tab an
derselben Stelle, Namen und Messwert, Farbe, Linienbreite, Ausblenden und was der Tab mit diesem Punkt anfangen kann.

Ein Tab nimmt teil, sobald er `curve_tools(c, i)` hat: c = Kurve wie in `CurveHover.curves`, i = Nummer des Messpunkts ->
dict, alles freiwillig:
  color   Funktion(Farbe)                       Farbe dieser Kurve setzen
  width   (Wert, Funktion(Wert))                Linienbreite nur dieser Kurve [pt]; ohne: die gemeinsame der Stilkarte
  hide    (Text, Funktion)                      aus dem Bild nehmen
  acts    [(Text, Symbol, Funktion[, Tooltip])] Befehle des Tabs für diesen Punkt
  note    Text                                  was gerade noch fehlt (zweite Grenze)
Die Funktionen sind die vorhandenen des Tabs: gerechnet, gespeichert und rückgängig gemacht wird dort.

Die Auswahl steht in `pview` (Ansicht im Fenster), nie im Zustand: Sie ist nicht Teil des Projekts und kein Rückgängig-Schritt."""
import numpy as np
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication, QColorDialog, QHBoxLayout, QVBoxLayout, QWidget

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.tabs.curve_pick import only_points


def _base(c):
    for k in ("key", "uid", "uids"):
        if c.get(k) is not None:
            return str(c[k])
    return str(c.get("label") or c.get("tag") or c.get("name") or "")


def key_of(curves, c):
    """Kennung einer Kurve, die einen Neuaufbau der Abbildung übersteht: eigene Kennung (sonst Name) und die Wievielte davon."""
    me = _base(c)
    return me, next(i for i, x in enumerate([x for x in curves if _base(x) == me]) if x is c)


def find(curves, want):
    """Gewählte Kurve in der neuen Abbildung wiederfinden. Hat eine Messung mehrere Kurven und ihre Zahl ändert sich (Zyklus
    ausgelassen), ist es die mit dem gewählten Messpunkt."""
    me, n = want["key"]
    same = [c for c in curves if _base(c) == me and len(c["x"])]
    first = [c for i, c in enumerate([c for c in curves if _base(c) == me]) if i == n and len(c["x"])]
    has = lambda c: bool(np.isclose(np.asarray(c["x"], float), want["x"], rtol=1e-9, atol=1e-12).any())               # noqa: E731
    both = lambda c: has(c) and np.isclose(np.asarray(c["val"], float)[np.nanargmin(np.abs(np.asarray(c["x"], float) - want["x"]))], want["val"])  # noqa: E731
    return next((c for test in (both, has) for c in first + same if test(c)), first[0] if first else None)


class CurveBar(QWidget):
    """Block unter dem Kopf der Karte."""

    def __init__(self, picker):
        super().__init__()
        self.picker = picker
        v = QVBoxLayout(self)
        v.setContentsMargins(P.BLEED, 10, P.CARD_PAD - 6, 12)
        v.setSpacing(4)
        self.sw = P.Swatch(T("pan_color_tip"))
        self.sw.clicked.connect(picker.ask_color)
        self.name = P.semibold(P.NameLabel())
        self.b_hide = P.IconButton("eyeoff", T("pan_hide"))
        self.b_hide.clicked.connect(lambda: picker.run("hide"))
        self.b_close = P.IconButton("close", T("cp_clear"))
        self.b_close.clicked.connect(lambda: picker.clear())
        v.addLayout(self._line(self.sw, (self.name, 1), self.b_hide, self.b_close))
        self.value = P.label("", "text")
        self.value.setWordWrap(True)
        self.b_prev, self.b_next = P.IconButton("left", T("cp_prev")), P.IconButton("right", T("cp_next"))
        self.b_prev.clicked.connect(lambda: picker.step(-1))
        self.b_next.clicked.connect(lambda: picker.step(1))
        self.b_copy = P.IconButton("copy", T("cp_copy"))
        self.b_copy.clicked.connect(picker.copy)
        v.addLayout(self._line((self.value, 1), self.b_prev, self.b_next, self.b_copy))
        self.note = P.label("", "text2")
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        self.width_all = None
        sp = getattr(picker.tab.tf_card, "sp_line", None) if picker.tab.tf_card is not None else None
        if sp is not None:
            self.width_all = self._field(T("cp_width_all"), P.Stepper(sp))
            self.width_all.setToolTip(sp.toolTip())
            v.addWidget(self.width_all)
        self.num = P.Number(2, 0.1, 20, 0.1, P.CTRL_W, trim=True)
        self.num.set_unit("pt")
        self.num.edited.connect(lambda x: picker.run("width", x))
        self.width_one = self._field(T("cp_width_one"), self.num)
        v.addWidget(self.width_one)
        self.acts = QVBoxLayout()
        self.acts.setContentsMargins(0, 2, 0, 0)
        self.acts.setSpacing(2)
        v.addLayout(self.acts)
        self.buttons, self.shown = [], None
        self.hide()

    @staticmethod
    def _line(*items):
        h = QHBoxLayout()
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        for x in items:
            h.addWidget(*(x if isinstance(x, tuple) else (x,)))
        return h

    @staticmethod
    def _field(text, w):
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 2, 0, 2)
        h.addWidget(P.label(text, "text"), 1)
        h.addWidget(w)
        P.name_fields(text, [w])
        return row

    def fill(self, c, i, tools):
        h = self.picker.hover
        self.name.setText(c["name"] or T("cp_unnamed"))
        self.name.setToolTip(c["name"])
        self.sw.color = c.get("color") or "#000000"
        self.sw.setEnabled("color" in tools)
        self.sw.setToolTip(T("pan_color_tip") if "color" in tools else "")
        self.sw.update()
        text = h.line((c, i), False)                         # umbrechen nur zwischen den Größen, nie vor dem Wert
        self.value.setText("\u00a0\u00a0\u00a0 ".join(x.replace(" ", "\u00a0") for x in text.split("\u00a0\u00a0\u00a0 ")))
        notes = h.notes((c, i)) + [x for x in (tools.get("note"),) if x]
        self.note.setText("\n".join(notes))
        self.note.setVisible(bool(notes))
        hide = tools.get("hide")
        self.b_hide.setVisible(hide is not None)
        if hide is not None:
            self.b_hide.set_tip(hide[0])
        one = tools.get("width")
        self.width_one.setVisible(one is not None)
        if one is not None and not self.num.hasFocus():
            self.num.set_value(one[0])
        if self.width_all is not None:
            self.width_all.setVisible(one is None and not only_points(c))
        acts = tools.get("acts") or []
        sig = [(a[0], a[1]) for a in acts]
        if sig != self.shown:
            self.shown = sig
            for b in self.buttons:
                self.acts.removeWidget(b)
                b.hide()
                b.deleteLater()
            self.buttons = []
            for n, (text, icon) in enumerate(sig):
                b = P.TextButton(text, icon)
                b.clicked.connect(lambda _=False, n=n: self.picker.run("acts", n))
                self.acts.addWidget(b, 0, Qt.AlignLeft)
                self.buttons.append(b)
        for b, a in zip(self.buttons, acts):
            b.setToolTip(a[3] if len(a) > 3 else "")

    def paintEvent(self, _ev):
        p = P._painter(self)
        p.fillRect(QRectF(-20, self.height() - 1, self.width() + 40, 1), QColor(STYLE.colors()["hair"]))


class Picker:
    """Auswahl einer Kurve in einem Tab der neuen Oberfläche: hält Klick, Karte und Hervorhebung zusammen."""

    def __init__(self, tab):
        self.tab, self.tools = tab, {}
        self.on = hasattr(tab, "curve_tools") and tab.tf_card is not None
        self.bar = CurveBar(self) if self.on else None
        if self.on:
            tab.card.layout().insertWidget(1, self.bar)

    @property
    def hover(self):
        h = self.tab.hover
        return h if hasattr(h, "choose") else None           # SEC-Heatmap hat ihren eigenen

    def chosen(self):
        """(Kurve, Nummer) der Auswahl in der gezeigten Abbildung oder None."""
        want, h = self.tab.pview.get("curve"), self.hover
        if not self.on or want is None or h is None or self.tab.F is None:
            return None
        c = find(h.curves, want)
        if c is None:
            return None
        x, i = np.asarray(c["x"], float), want["i"]
        same = i < len(x) and np.isfinite(want["val"]) and np.isclose(float(c["val"][i]), want["val"])      # Achse verschoben (Referenz)
        if not (same or i < len(x) and np.isclose(x[i], want["x"], rtol=1e-9, atol=1e-12)):      # anderer Ausschnitt oder andere Daten
            if not np.isfinite(x).any():
                return None
            i = int(np.nanargmin(np.abs(x - want["x"])))
        return c, i

    def take(self, hit):
        """Nach einem Klick ins Bild: getroffene Kurve wählen, daneben = keine."""
        if not self.on or self.hover is None:
            return
        if hit is None:
            return self.clear()
        c, i = hit
        self.tab.pview["curve"] = {"key": key_of(self.hover.curves, c), "i": int(i), "x": float(c["x"][i]), "val": float(c["val"][i])}
        if self.tab.card.topic is None:                      # Karte zu: sie trägt die Befehle
            last = self.tab.pview.get("curve_topic") or self.tab.OPEN
            self.tab.show_topic(last if last in self.tab.topics and self.tab.topic_on(last) else "axes")
        self.sync()
        self.tab.sync_soon()                                 # Zeile der Kurve in der Karte

    def clear(self):
        """-> True, wenn etwas gewählt war."""
        was = self.tab.pview.pop("curve", None)
        self.sync()
        if was is not None:
            self.tab.sync_soon()
        return was is not None

    def step(self, d):
        """Ein Messpunkt weiter (die Maus trifft ihn nur auf einen Nachbarn genau)."""
        hit = self.chosen()
        if hit is None:
            return
        c, i = hit
        x = np.asarray(c["x"], float)
        ax = c.get("ax") or self.tab.F.ax
        if len(x) > 1 and (x[-1] < x[0]) != bool(ax.xaxis_inverted()) and (np.all(np.diff(x) <= 0) or np.all(np.diff(x) >= 0)):
            d = -d                                           # „rechts“ ist rechts im Bild
        y = np.asarray(c["y"], float)
        while 0 <= i + d < len(x):
            i += d
            if np.isfinite(x[i]) and np.isfinite(y[i]):
                self.tab.pview["curve"].update(i=int(i), x=float(x[i]), val=float(c["val"][i]))
                return self.sync()
            d = 1 if d > 0 else -1

    def copy(self):
        hit = self.chosen()
        if hit is not None:
            c, i = hit
            QApplication.clipboard().setText(f"{float(c['x'][i]):.10g}\t{float(c['val'][i]):.10g}")
            self.tab.tell(T("cp_copied", v=self.hover.line(hit)))

    def ask_color(self):
        hit = self.chosen()
        if hit is None or "color" not in self.tools:
            return
        c = QColorDialog.getColor(QColor(self.bar.sw.color), self.tab)
        if c.isValid():
            self.run("color", c.name())

    def run(self, what, arg=None):
        """Befehl ausführen; der Tab rechnet, zeichnet und merkt sich den Schritt selbst."""
        t = self.tools.get(what)
        if t is None or what == "acts" and arg >= len(t):
            return
        if what == "acts":
            t[arg][2]()
        elif what == "color":
            t(arg)
        elif what == "width":
            t[1](arg)
        else:
            self.tab.pview.pop("curve", None)                # ausgeblendet: nichts mehr gewählt
            t[1]()
        self.tab.sync_soon()

    def sync(self):
        """Hervorhebung und Karte nach der Auswahl; nach jedem Zeichnen, weil die Abbildung dann neu ist."""
        if not self.on:
            return
        hit, h = self.chosen(), self.hover
        if h is not None:
            h.choose(hit)
        self.tools = dict(self.tab.curve_tools(*hit) or {}) if hit is not None else {}
        if hit is not None:
            self.bar.fill(*hit, self.tools)
        if self.bar.isHidden() != (hit is None):
            self.bar.setVisible(hit is not None)
        self.tab.card.refresh()
