"""Kurven unter der Maus (seit 2.1): welche Kurve ist gemeint, welcher Messpunkt, und was steht daneben.

Gemessen wird der Abstand zur **gezeichneten Linie** in Bildschirmpunkten, gezeigt wird immer der nächste **echte Messpunkt**
dieser Kurve. Marke, Wertefeld und Hervorhebung liegen auf einem eigenen Widget über der Zeichenfläche (`Layer`): nie Teil der
Abbildung, also nie im Export, in der SI oder in der Zwischenablage, und eine Mausbewegung zeichnet die Abbildung nicht neu.

Kurven sind dict(x, y, val, name) wie gezeichnet, dazu freiwillig: `ls` ("none" = nur Punkte), `ax` (eigene Achse: Inset, zweite
y-Achse), `fmt(x, Wert, Name)` (eigener Satz), `note` (Text oder Funktion(Nummer): wie der gezeigte Wert aus der Messung
entstand), `key` (Kennung für die Auswahl), `color`."""
import re

import numpy as np
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QLabel, QWidget
from shiboken6 import isValid

from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import figtexts as FT
from elucida.core import uvvis as core

REACH = 12                                                   # Abstand (Bildschirmpunkte), in dem eine Kurve als gemeint gilt
MARK = 4  # Halbmesser eines Symbols in Bildschirmpunkten
CLOSE = 5                                                    # … über Labels, Legende und Bildern: nur wer wirklich darauf zeigt
RED = "#d9534f"


def only_points(c):
    return str(c.get("ls", "-")).lower() in ("none", "", " ")


def name_of(c):
    """Name einer Kurve als Klartext (in der Abbildung steht Mathtext)."""
    t = str(c.get("hover_name") or c.get("label") or c.get("tag") or "")
    return (FT.to_plain(t) or t) if "$" in t else t


def curves_of(F, note=None):
    """Kurven einer Abbildung (ohne Hilfslinien) für `CurveHover`; Reihenfolge wie `PanelTab.curve_of`. `val` ist der Wert ohne
    Versatz und zweite Skala, note(Kurve, Nummer) sagt dazu, wie er aus der Messung entstand (`hover_note` des Tabs)."""
    out = []
    for c in F.curves:
        if c.get("aux"):
            continue
        new = dict(c, val=c.get("val", c["y"]), name=name_of(c) or (T("cp_fit") if c.get("fitted") else ""))
        up = shifted(c)
        new["note"] = lambda i, c=c, up=up: "; ".join(
            x for x in (T("cp_h_fitted") if c.get("fitted") else "", note(c, i) if note is not None else "", T("cp_up") if up else "") if x)
        out.append(new)
    for c in getattr(F, "sticks", ()):                       # Striche: berechnete Übergänge, Linien eines Massenspektrums
        ax = F.ax2 if c.get("axis2") else None
        x, h, b = np.asarray(c["x"], float), np.asarray(c["h"], float), float(c.get("base", 0.0))
        y = np.column_stack([np.full(len(x), b), b + h, np.full(len(x), np.nan)]).ravel()
        out.append(dict(x=np.repeat(x, 3), y=y, val=np.repeat(np.asarray(c.get("val", h), float), 3), name=c.get("name", ""), ls="-", extra=True,
                        stick=True, uid=c.get("uid"), key=("stick", c.get("uid"), c.get("name", "")), color=c.get("color"), note=c.get("note"), fmt=c.get("fmt"),
                        **({"ax": ax} if ax is not None else {})))
    return out


def _minus(t):
    """Echtes Minus; eine gerundete Null hat keins."""
    return re.sub(r"−(?=0(?:\.0+)?(?![\d.]))", "", re.sub(r"(?<![\w.)])-(?=\d)", "−", t))


def stick_f(x, v, name):
    """Berechneter Übergang: Wellenlänge und Oszillatorstärke (die Strichhöhe ist skaliert)."""
    return f"λ = {x:.1f} nm    f = {v:.4f}    {name}"


def value_html(text):
    """Wertezeile im Formelsatz; auch f (Oszillatorstärke) und y sind kursiv. Umbrechen nur zwischen den Größen, nie vor dem Wert."""
    gap = "\u00a0\u00a0\u00a0 "
    return gap.join(STYLE.sci(re.sub(r"\b([fy])(?= = )", r"\1" + STYLE.QTY, x)).replace(" ", "\u00a0") for x in text.split(gap))


def shifted(c):
    """Nur im Bild verschoben (Stapel): gleicher Abstand zwischen Linie und Wert an jedem Punkt."""
    if c.get("val") is None:
        return False
    y, v = np.asarray(c["y"], float), np.asarray(c["val"], float)
    ok = np.isfinite(y) & np.isfinite(v)
    if not ok.any():
        return False
    d = y[ok] - v[ok]
    span = max(float(np.ptp(y[ok])), float(np.abs(d).max()), 1e-300)
    return abs(float(d[0])) > 1e-9 * span and float(np.ptp(d)) <= 1e-9 * span


class Scene:
    """Pixel aller Kurven auf einer Fläche (Hauptachse mit zweiter y-Achse, oder Inset), einmal je Lage gerechnet."""

    def __init__(self, curves, ax, cuts):
        self.curves, self.axes = curves, [c.get("ax") or ax for c in curves]
        self.px, self.inside, seg, self.first = [], [], [], []
        self.dot = np.array([only_points(c) for c in curves], bool)
        n = 0
        box = ax.bbox
        for k, (c, a) in enumerate(zip(curves, self.axes)):
            x, y = np.asarray(c["x"], float), np.asarray(c["y"], float)
            P = a.transData.transform(np.column_stack([x, y])) if len(x) else np.zeros((0, 2))
            for lo, hi in cuts:                              # unterbrochene Achse: was dort liegt, ist nicht im Bild
                P[(x > min(lo, hi)) & (x < max(lo, hi))] = np.nan
            ok = np.isfinite(P).all(axis=1)
            self.px.append(P)
            self.inside.append(ok & (P[:, 0] >= box.x0 - 1) & (P[:, 0] <= box.x1 + 1) & (P[:, 1] >= box.y0 - 1) & (P[:, 1] <= box.y1 + 1))
            i = np.arange(len(P))
            self.first.append(n)
            line = np.zeros(0, int) if only_points(c) else i[:-1][ok[:-1] & ok[1:]]
            lone = ok.copy()
            lone[line] = False
            lone[line + 1] = False
            lone = i[lone]
            seg.append(np.column_stack([np.r_[line, lone] + n, np.r_[line + 1, lone] + n, np.full(len(line) + len(lone), k)]))
            n += len(P)
        P = np.concatenate(self.px) if self.px else np.zeros((0, 2))
        S = np.concatenate(seg).astype(int) if seg else np.zeros((0, 3), int)
        self.a, self.b, self.k, self.i = P[S[:, 0]], P[S[:, 1]], S[:, 2], S[:, 0]
        self.lo, self.hi = np.minimum(self.a, self.b), np.maximum(self.a, self.b)
        keep = ((self.hi >= (box.x0, box.y0)) & (self.lo <= (box.x1, box.y1))).all(axis=1)
        for n_ in ("a", "b", "k", "i", "lo", "hi"):
            setattr(self, n_, getattr(self, n_)[keep])

    def near(self, x0, y0, x1, y1):
        """Strecken, deren Rechteck in dieses Fenster reicht."""
        return np.flatnonzero((self.lo[:, 0] <= x1) & (self.hi[:, 0] >= x0) & (self.lo[:, 1] <= y1) & (self.hi[:, 1] >= y0))

    def nearest(self, px, py, r, prefer=None, same=0.5):
        """-> (Nummer der Kurve, Nummer ihres nächsten Messpunkts) oder None. Liegen Kurven aufeinander (`same`), zählt die
        gewählte, sonst die zuletzt gezeichnete (sie liegt oben). Ein Symbol zählt als Fläche (`MARK`): Messpunkte gehen der Geraden
        durch sie vor."""
        s = self.near(px - r, py - r, px + r, py + r)
        if not len(s):
            return None
        q, a, d = np.array([px, py]), self.a[s], self.b[s] - self.a[s]
        L = (d * d).sum(axis=1)
        t = np.clip(((q - a) * d).sum(axis=1) / np.where(L > 0, L, 1.0), 0.0, 1.0)
        dist = np.hypot(*(a + t[:, None] * d - q).T)
        if dist.min() > r:
            return None
        dot = self.dot[self.k[s]]
        dist = np.where(dot, np.maximum(dist - 2 * same * MARK, 0.0), dist)
        on = dist <= dist.min() + same
        ks = set(self.k[s][on & dot if (on & dot).any() else on].tolist())
        k = prefer if prefer in ks else max(ks)
        if self.curves[k].get("stick"):                       # der getroffene Strich; sein Wert steht an der Spitze
            own = self.k[s] == k
            return k, int(self.i[s][own][np.argmin(dist[own])] - self.first[k]) + 1
        D = np.hypot(*(self.px[k] - q).T)
        seen = np.where(self.inside[k], D, np.nan)
        return k, int(np.nanargmin(seen if np.isfinite(seen).any() else D))


class CurveHover:
    """Maus über den Kurven. Schnittstelle wie früher `HoverReadout`: `curves`, `nearest(px, py)` -> (Kurve, Nummer) oder None,
    `hit`, `disconnect`. Doppelklick auf einen Punkt -> on_pick(x). `on_text` bekommt nur noch die Lage der Maus abseits der
    Kurven; der Wert steht im Feld neben dem Punkt und in `text`."""

    def __init__(self, F, curves, on_text, fmt, on_pick=None):
        self.F, self.curves, self.on_text, self.fmt, self.on_pick = F, curves, on_text, fmt, on_pick
        self.hit, self.text, self.chosen, self._said, self._scenes, self._boxes = None, "", None, False, {}, None
        c = F.fig.canvas
        self.canvas = c
        self._layer = None
        self.layer.show_for(self)
        self.cids = [c.mpl_connect("draw_event", self.drawn),
                     c.mpl_connect("motion_notify_event", self.move),
                     c.mpl_connect("figure_leave_event", self.leave),
                     c.mpl_connect("button_press_event", self.press)]

    @property
    def layer(self):
        """Die Lage über der Zeichenfläche. Beim Neubau der Oberfläche (Design, Sprache) geht sie mit ihrem Rahmen, die Fläche
        der UV-Vis-Abbildung bleibt: dann entsteht eine neue."""
        lay = Layer.of(self.canvas)
        if lay is not self._layer:
            self._layer = lay
            if lay.hover is None:
                lay.show_for(self)
        return lay

    def drawn(self, _ev=None):
        self._boxes = None
        self.layer.place()

    def over_element(self, ev):
        """Maus auf Label, Pfeil oder Balken? Erst das Rechteck (je Zeichnen einmal gemessen): den Umriss eines Pfeils zu prüfen dauert
        je Bewegung mehrere Millisekunden."""
        if self._boxes is None:
            self._boxes = [(a, a.get_window_extent().padded(6 * self.ratio())) for a in self.F.ann_items.values()]
        return any(b.contains(ev.x, ev.y) and a.contains(ev)[0] for a, b in self._boxes)

    def disconnect(self):
        for cid in self.cids:
            self.canvas.mpl_disconnect(cid)
        self.hit, self.chosen, self.text = None, None, ""
        if isValid(self.canvas):
            self.layer.show_for(None, self)
        self.on_text("")

    # -- Wo ist die Maus? ----------------------------------------------------------------------------------
    def ratio(self):
        return getattr(self.canvas, "device_pixel_ratio", 1) or 1

    def inset_at(self, px, py):
        """Inset mit eigenen Messpunkten an dieser Stelle."""
        own = [c["ax"] for c in self.curves if c.get("ax") is not None]
        return next((a for a in self.F.axes_items.values() if a in own and a.get_visible() and a.bbox.contains(px, py)), None)

    def scene(self, inset=None):
        """Pixel der Kurven; neu gerechnet, sobald die Achse anders liegt (Zoom, Fenstergröße, gezogenes Inset)."""
        small = list(self.F.axes_items.values())
        cs = [c for c in self.curves if (c.get("ax") if c.get("ax") in small else None) is inset]
        ax = inset or self.F.ax
        key = tuple((a.bbox.bounds, a.get_xlim(), a.get_ylim()) for a in {id(a): a for a in [ax] + [c.get("ax") or ax for c in cs]}.values())
        old = self._scenes.get(id(inset))
        if old is None or old[0] != key:
            cuts = (getattr(self.F, "cfg", None) or {}).get("x_breaks") or () if inset is None else ()
            old = self._scenes[id(inset)] = (key, Scene(cs, ax, cuts))
        return old[1]

    def _reach(self, ev):
        """Umkreis in Pixeln; 0 = hier gehört die Maus dem Ziehen. Über Labels, Legende und Bildern zählt nur die Kurve, auf die
        gezeigt wird; das Inset verdeckt, was unter ihm liegt."""
        if ev.button is not None:
            return 0
        if self.inset_at(ev.x, ev.y) is not None:
            return REACH * self.ratio()
        if not self.in_axes(ev.x, ev.y):
            return 0
        over = [k for k, a in self.F.axes_items.items() if a.get_visible() and a.get_window_extent().contains(ev.x, ev.y)]
        if "inset" in over:
            return 0
        leg = getattr(self.F, "legend", None)
        if over or leg is not None and leg.contains(ev)[0] or self.over_element(ev):
            return CLOSE * self.ratio()
        return REACH * self.ratio()

    def in_axes(self, px, py):
        """In der Achse? Mit 1.5 px Rand: Mauspixel sind ganze Zahlen, eine Kurve auf der Achse läge sonst draußen."""
        b = self.F.ax.bbox
        return b.x0 - 1.5 <= px <= b.x1 + 1.5 and b.y0 - 1.5 <= py <= b.y1 + 1.5

    def nearest(self, px, py, r=None):
        """Nächste Kurve zum Pixel (px, py) und ihr nächster Messpunkt -> (Kurve, Nummer) oder None."""
        sc = self.scene(self.inset_at(px, py))
        if not sc.curves:
            return None
        mine = next((k for k, c in enumerate(sc.curves) if self.chosen and c is self.chosen[0]), None)
        hit = sc.nearest(px, py, REACH * self.ratio() if r is None else r, mine, 0.5 * self.ratio())
        return None if hit is None else (sc.curves[hit[0]], hit[1])

    def pixel(self, hit):
        """Pixel des Messpunkts, None: nicht im Bild (zwischen zwei Punkten hineingezoomt)."""
        c, i = hit
        ax = c.get("ax")
        sc = self.scene(ax if ax in list(self.F.axes_items.values()) else None)
        k = next(k for k, x in enumerate(sc.curves) if x is c)
        return sc.px[k][i] if i < len(sc.px[k]) and sc.inside[k][i] else None

    def at_point(self, hit, px, py):
        """Liegt der Messpunkt selbst unter der Maus (sonst nur die Linie dazwischen)?"""
        p = self.pixel(hit)
        return p is not None and np.hypot(p[0] - px, p[1] - py) <= REACH * self.ratio()

    # -- Text ----------------------------------------------------------------------------------------------
    def line(self, hit, name=True):
        """Werte des Messpunkts als ein Satz; name=False: ohne den Namen der Kurve."""
        c, i = hit
        t = (c.get("fmt") or self.fmt)(float(c["x"][i]), float(c["val"][i]), c["name"] if name else "").strip()
        return re.sub(r" {2,}", "\u00a0\u00a0\u00a0 ", _minus(t))       # Abstand, den auch HTML behält; echtes Minus

    def notes(self, hit):
        """Was zum gezeigten Wert gesagt werden muss: wie er entstand, und ob der Punkt außerhalb des Bilds liegt."""
        c, i = hit
        note = c.get("note")
        note = note(i) if callable(note) else note
        far = T("cp_outside_calc" if c.get("fitted") else "cp_outside") if self.pixel(hit) is None else ""
        return [_minus(x) for x in (note, far) if x]

    def box_html(self, hit):
        c = STYLE.colors()
        name = hit[0]["name"]
        rows = [f"<b>{core.unit_html(name)}</b>" if name else "", value_html(self.line(hit, False))]
        rows += [f"<span style='color:{c['text2']}'>{STYLE.sci(x)}</span>" for x in self.notes(hit)]
        return "<br>".join(r for r in rows if r)

    # -- Maus ----------------------------------------------------------------------------------------------
    def move(self, ev):
        if ev.x is None:
            return self.leave(ev)
        r = self._reach(ev)
        hit = self.nearest(ev.x, ev.y, r) if r else None
        if hit is None and not r:
            return self.leave(ev)
        if hit is not None:
            if self._said:
                self._said = False
                self.on_text("")
            if self.hit is None or hit[0] is not self.hit[0] or hit[1] != self.hit[1]:
                self.hit, self.text = hit, self.line(hit)
                self.layer.show_hit(hit)
            return
        self._none()
        if self.inset_at(ev.x, ev.y) is None:
            self._said = True
            self.on_text(self.fmt(float(self.F.ax.transData.inverted().transform((ev.x, ev.y))[0]), None, None))

    def _none(self):
        if self.hit is not None:
            self.hit, self.text = None, ""
            self.layer.show_hit(None)

    def leave(self, _ev=None):
        self._none()
        if self._said:
            self._said = False
            self.on_text("")

    def press(self, ev):
        if ev.button == 1 and ev.dblclick and ev.x is not None and self.on_pick and self.hit and self.hit[0].get("ax") is None \
                and not self._blocked_click(ev):
            return self.on_pick(float(self.hit[0]["x"][self.hit[1]]))
        if ev.button is not None and ev.x is not None and self._blocked_click(ev):
            self.leave()                                     # Ziehen beginnt: nichts bleibt neben dem Element stehen

    def _blocked_click(self, ev):
        return any(a.get_window_extent().contains(ev.x, ev.y) for a in self.F.axes_items.values()) \
            or any(a.contains(ev)[0] for a in self.F.ann_items.values())

    # -- Auswahl -------------------------------------------------------------------------------------------
    def choose(self, hit):
        """Kurve mit Messpunkt hervorheben (nur auf dem Bildschirm), None = keine."""
        self.chosen = hit
        if isValid(self.canvas):
            self.layer.show_chosen()


class Layer(QWidget):
    """Über der Zeichenfläche, für die Maus durchlässig: Hervorhebung, Marken und Wertefeld."""
    PAD, GAP = 8, 14

    def __init__(self, canvas):
        super().__init__(canvas.parentWidget() or canvas)
        self.canvas, self.hover, self.hit = canvas, None, None
        self.halo, self.marks, self.box, self.corner = QPainterPath(), [], QRectF(), 0
        self.clip, self.glow = QRectF(), None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self.label = QLabel(self, textFormat=Qt.RichText)
        self.label.setStyleSheet("background: transparent;")
        self.label.hide()
        canvas.installEventFilter(self)
        self.hide()

    @classmethod
    def of(cls, canvas):
        """Eine Lage je Zeichenfläche; zieht die Fläche um (ε bei Design- oder Sprachwechsel), entsteht eine neue."""
        old = canvas.__dict__.get("_curve_layer")
        if old is not None and isValid(old):
            if old.parentWidget() is (canvas.parentWidget() or canvas):
                return old
            old.hide()
            old.deleteLater()
        canvas.__dict__["_curve_layer"] = new = cls(canvas)
        return new

    def eventFilter(self, _obj, ev):
        if ev.type() in (QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide):
            self.follow()
        return False

    def show_for(self, hover, old=None):
        if not isValid(self) or old is not None and self.hover is not old:
            return
        self.hover, self.hit = hover, None
        self.halo, self.glow, self.marks, self.box = QPainterPath(), None, [], QRectF()
        self.label.hide()
        self.follow()
        self.update()

    def follow(self):
        if not isValid(self.canvas):
            return
        on = self.hover is not None and self.canvas.isVisible()
        own = self.parentWidget() is self.canvas
        g = self.canvas.rect() if own else self.canvas.geometry()
        if g != self.geometry():
            self.setGeometry(g)
        if on != (not self.isHidden()):
            self.setVisible(on)
            if on:
                self.raise_()

    def place(self):
        """Nach jedem Zeichnen: Abbildung oder Fläche liegt anders."""
        if self.hover is None or not isValid(self):
            return
        self.follow()
        self._chosen_path()
        self._marks()
        self.update()

    def point(self, p):
        q = self.hover.ratio()
        return QPointF(p[0] / q, self.height() - p[1] / q)

    # -- Hervorhebung --------------------------------------------------------------------------------------
    def show_chosen(self):
        self._chosen_path()
        self._marks()
        self.update()

    def _chosen_path(self):
        self.halo, self.glow = QPainterPath(), None
        h = self.hover
        if h is None or h.chosen is None:
            return
        c = h.chosen[0]
        inset = c.get("ax") if c.get("ax") in list(h.F.axes_items.values()) else None
        sc, q = h.scene(inset), h.ratio()
        b = (inset or h.F.ax).bbox
        self.clip = QRectF(b.x0 / q, self.height() - b.y1 / q, b.width / q, b.height / q)
        k = next((k for k, x in enumerate(sc.curves) if x is c), None)
        if k is None:
            return
        P = sc.px[k] / q
        P = np.column_stack([P[:, 0], self.height() - P[:, 1]])
        ok = np.isfinite(P).all(axis=1)
        if only_points(c):
            for x, y in P[ok & sc.inside[k]][:2000]:
                self.halo.addEllipse(QPointF(x, y), 5, 5)
            return
        P = np.clip(P, -4000, 20000)                         # weit außerhalb: Qt rechnet sonst mit riesigen Pfaden
        for part in np.split(np.arange(len(P)), np.flatnonzero(~ok)):
            p = P[part[ok[part]]]
            if len(p) > 1:
                move = np.r_[True, np.abs(np.diff(np.round(p * 2), axis=0)).sum(axis=1) > 0]   # halbe Punkte genügen
                self.halo.addPolygon(QPolygonF([QPointF(*v) for v in p[move]]))

    # -- Marken und Wertefeld ------------------------------------------------------------------------------
    def _marks(self):
        h, self.marks = self.hover, []
        for hit, full in ((h.chosen, True), (self.hit, False)):
            p = h.pixel(hit) if hit is not None else None
            if p is not None:
                self.marks.append((self.point(p), full))

    def show_hit(self, hit):
        dirty = self._area()
        self.hit = hit
        self._marks()
        self.box = QRectF()
        if hit is None:
            self.label.hide()
        else:
            self._place_box(hit)
        self.update((dirty | self._area()).toAlignedRect())

    def _area(self):
        r = self.box.adjusted(-2, -2, 2, 2) if not self.box.isEmpty() else QRectF()
        for p, _full in self.marks:
            r |= QRectF(p.x() - 9, p.y() - 9, 18, 18)
        return r

    def _place_box(self, hit):
        """Neben den Punkt, ganz in der Fläche, möglichst ohne eine Kurve zu verdecken; die Ecke wechselt nur, wenn es sich lohnt."""
        h, q, lb = self.hover, self.hover.ratio(), self.label
        c = STYLE.colors()
        lb.setStyleSheet(f"background: transparent; color: {c['text']};")
        lb.setText(h.box_html(hit))
        lb.setWordWrap(False)
        if lb.sizeHint().width() > 300:
            lb.setWordWrap(True)
            lb.setFixedWidth(300)
        else:
            lb.setMinimumWidth(0)
            lb.setMaximumWidth(16777215)
        lb.adjustSize()
        w, hgt = lb.width() + 2 * self.PAD + 2, lb.height() + 2 * self.PAD - 4
        p = h.pixel(hit)
        if p is None:                                        # Punkt nicht im Bild: Feld in die Ecke der Achse
            b = h.F.ax.bbox
            p = np.array([b.x0 + b.width / 2, b.y0 + b.height / 2])
        at = self.point(p)
        ax = hit[0].get("ax")
        inset = ax if ax in list(h.F.axes_items.values()) else None
        sc = h.scene(inset)
        own = next(k for k, x in enumerate(sc.curves) if x is hit[0])
        H, best = self.height(), None
        sides = ((1, -1), (-1, -1), (1, 1), (-1, 1), (1, 0), (-1, 0), (0, -1), (0, 1))
        near = [(sx, sy, g, g) for g in (1, 3, 6) for sx, sy in sides]
        wide = sorted(((sx, sy, gx, gy) for gx in (1, 6, 11, 16, 21) for gy in (1, 6, 11, 16) for sx, sy in sides[:4]), key=lambda v: v[2] + v[3])
        for n, (dx, dy, gx, gy) in enumerate(near + wide):
            if n == 0 or n == len(near):                     # nahe Plätze; weiter weg nur, wenn alle die eigene Kurve verdecken
                if best is not None and best[0] < 1000:
                    break
                far = (6 if n == 0 else 21) * self.GAP + max(w, hgt)
                s = sc.near(p[0] - far * q, p[1] - far * q, p[0] + far * q, p[1] + far * q)
                lo, hi, mine = sc.lo[s] / q, sc.hi[s] / q, sc.k[s] == own
            x = at.x() + (gx * self.GAP if dx > 0 else -gx * self.GAP - w if dx < 0 else -w / 2)
            y = at.y() + (gy * self.GAP if dy > 0 else -gy * self.GAP - hgt if dy < 0 else -hgt / 2)
            if x < 2 or y < 2 or x + w > self.width() - 2 or y + hgt > H - 2:
                continue
            over = (lo[:, 0] <= x + w) & (hi[:, 0] >= x) & (lo[:, 1] <= H - y) & (hi[:, 1] >= H - y - hgt)
            hid = int((over & mine).sum())
            cost = (1000 + min(hid, 900) if hid else 0) + 10 * len(set(sc.k[s][over & ~mine].tolist())) + (gx + gy) * self.GAP / 8 + n % 8 - 6 * (n % 8 == self.corner)
            if best is None or cost < best[0]:
                best = cost, x, y, n % 8
        if best is None:
            best = 0, min(max(2.0, at.x() + self.GAP), self.width() - w - 2), min(max(2.0, at.y() - self.GAP - hgt), H - hgt - 2), 0
        self.corner = best[3]
        self.box = QRectF(round(best[1]), round(best[2]), w, hgt)
        lb.move(int(self.box.x()) + self.PAD + 1, int(self.box.y()) + self.PAD - 2)
        lb.show()

    def _glow(self, accent):
        """Hervorhebung als Bild: eine dichte Kurve nachzuziehen kostet je Mausbewegung sonst bis zu 70 ms."""
        q = self.devicePixelRatioF()
        if self.glow is None or self.glow[0] != (accent, self.size(), q):
            m = QPixmap(self.size() * q)
            m.setDevicePixelRatio(q)
            m.fill(Qt.transparent)
            p, col = QPainter(m), QColor(accent)
            col.setAlpha(95)
            p.setRenderHint(QPainter.Antialiasing)
            p.setClipRect(self.clip)
            p.strokePath(self.halo, QPen(col, 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.end()
            self.glow = (accent, self.size(), q), m
        return self.glow[1]

    def paintEvent(self, _ev):
        p, c = QPainter(self), STYLE.colors()
        p.setRenderHint(QPainter.Antialiasing)
        if not self.halo.isEmpty():
            p.drawPixmap(0, 0, self._glow(c["accent"]))
        for at, full in self.marks:
            p.setPen(QPen(QColor(c["accent"] if full else RED), 2))
            p.setBrush(QColor(c["card"]) if full else Qt.NoBrush)
            p.drawEllipse(at, 5, 5)
        if not self.box.isEmpty():
            p.setPen(QPen(QColor(c["border_strong"]), 1))
            p.setBrush(QColor(c["card"]))
            p.drawRoundedRect(self.box.adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)



def eps_curves(F, cfg, spectra, results, measured):
    """Spektren einer ε-Serie (`key` = Probe) und die Messpunkte ihres Insets. `measured`: dieselben Spektren wie in der Datei."""
    unit, out = core.unit_text(cfg["conc_unit"]), []
    for s, m in zip(spectra, measured):
        raw = m["y"] if len(m["y"]) == len(s["y"]) and not np.array_equal(m["y"], s["y"], equal_nan=True) else None
        out.append(dict(x=s["x"], y=s["y"], val=s["y"], name=f"{s['c']:g} {unit}", key=s.get("name"), color=s.get("color"),
                        note=None if raw is None else lambda i, raw=raw: T("cp_raw_abs", a=float(raw[i]))))
    inset, d = F.axes_items.get("inset"), cfg["path_length_cm"]
    if inset is None:
        return out

    def text(c, y, name):
        return (T("cp_inset", c=c, u=unit, y=y) + "    " + name).strip()
    for r in results:
        if not r["fit"] or r.get("hidden"):
            continue
        for part, note in (("used", None), ("excluded", T("cp_inset_out"))):
            if r[part] and (part == "used" or cfg["inset"]["show_excluded"]):
                c, A = np.array(r[part], float).T
                out.append(dict(x=c, y=A / d, val=A / d, name=f"{core.fmt_lam(r['lam'])} nm", ls="none", ax=inset, fmt=text, note=note,
                                extra=True))
    return out
