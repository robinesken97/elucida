"""Tabs, deren Themen von Hand gebaut sind (Muster `tabs/cv_panel.py`): gemeinsame Bausteine über `PanelTab` hinaus.

`HandPanelTab`: `at` merkt sich, welches alte Bedienelement wo steht; was am Ende keinen Platz hat, zeigt der Umsetzer unter
„⋯“, damit nie eine Funktion verschwindet. `only` blendet Zeilen aus, die gerade nicht gelten. `SlotPanelTab`: Tab mit
festen Dateiplätzen (Absorption, Emission …) statt einer Liste: jeder belegte Platz ein Chip mit eigener Karte."""
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox, QLabel, QLineEdit, QMenu, QTableWidget, QVBoxLayout,
                               QWidget)

from elucida.app import panel as P
from elucida.app import panel_pages as PP
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.tabs.auto_panel import AutoPanelTab, _TableFit

_FIELDS = (QAbstractSpinBox, QCheckBox, QComboBox, QLineEdit, QTableWidget)


class FileField(P.TextButton):
    """Datei: Name (Klick wählt eine andere) oder „Wählen …“. src: Knopf des Tabs, lb: sein Text mit dem Namen."""

    def __init__(self, src, lb):
        super().__init__(T("choose"), "open")
        self.src, self.lb = src, lb
        self.clicked.connect(src.click)

    def name(self):
        return self.lb.text() if self.lb.text() != "–" else ""

    def pull(self, *_):
        t = self.name() or T("choose")
        self.setToolTip(self.name())
        if t != self.text():
            self.setText(t)
            self.updateGeometry()


class HandPanelTab(AutoPanelTab):
    DISPLAY_EXTRA = {"axes": {}}                              # eigene Achsenvorgaben: Vorlagen tragen sie, Zurücksetzen leert

    def prepare(self):
        self.auto_cards, self.item_auto, self.mirrors, self._rules = self._find_cards(), [], {}, []

    def at(self, *mirrors):
        for m in mirrors:
            src = getattr(m, "src", None)
            if src is not None:
                self.mirrors[src] = m
                self.auto_rows.setdefault(src, None)
        return super().at(*mirrors)

    def done(self, *widgets):
        """Bedienelemente, die ein eigenes Element der Karte ersetzt."""
        for w in widgets:
            self.auto_rows.setdefault(w, None)

    def only(self, rows, when):
        """Zeile(n) nur zeigen, solange `when()` gilt. -> rows"""
        self._rules.append((rows if isinstance(rows, (list, tuple)) else [rows], when))
        return rows

    def entry(self, t, text, src, unit="", tip=""):
        """Messgröße oder Angabe zum Eintippen (`number`: Einstellung, die man ausprobiert)."""
        return t.field(text, *self.at(P.Entry(src, T("pan_enter"), unit=unit)), tip=tip or src.toolTip())

    def number(self, t, text, sp, tip="", **kw):
        return t.field(text, *self.at(P.Stepper(sp, **kw)), tip=tip or sp.toolTip())

    def choice(self, t, text, cmb, texts=None, tip=""):
        return t.field(text, *self.at(P.Select(cmb, P.WIDE_W, texts)), tip=tip or cmb.toolTip())

    def span(self, t, text, lo, hi, unit="", tip=""):
        """„von – bis“ in einer Zeile."""
        a, b = self.at(P.Stepper(lo, 70, ends=False), P.Stepper(hi, 70, ends=False))
        return t.field(text, a, "–", b, unit=unit, tip=tip or lo.toolTip())

    def segment(self, t, cmb, texts=None):
        """Auswahl mit zwei oder drei Möglichkeiten als Umschalter über die ganze Breite."""
        seg = t.add(P.Segment([(texts or {}).get(cmb.itemData(i), cmb.itemText(i)) for i in range(cmb.count())]))
        seg.setToolTip(cmb.toolTip())
        seg.src = cmb
        seg.pull = lambda *_: seg.set_current(cmb.currentIndex(), tell=False)
        seg.changed.connect(cmb.setCurrentIndex)
        self.at(seg)
        return seg

    def buttons_of(self, lb):
        """Knöpfe „Wählen …“ und (falls vorhanden) „Entfernen“ der Zeile, die mit dem Dateinamen `lb` beginnt."""
        return next(items[1:] for _g, _t, rows in self.auto_cards for _l, items in rows if items and items[0] is lb)

    def file_row(self, t, text, lb, off=True):
        """Datei mit Papierkorb (`off`), sobald eine gewählt ist."""
        bs = self.buttons_of(lb)
        f = FileField(bs[0], lb)
        row = [f]
        if off and len(bs) > 1:
            b = P.IconButton("trash", T("pan_file_off"), danger=True)
            b.clicked.connect(bs[1].click)
            self.only(b, lambda: bool(f.name()))
            row.append(b)
        for b in row:
            b.clicked.connect(self.sync_soon)
        self.mirrors[lb] = f
        self._places.append((lb, self._topic))
        return t.field(text, *row)

    def _value(self, t, text, get, tip=""):
        """Ergebniszeile einer Karte; ohne Wert keine Zeile."""
        lb = P.label("", "text", strong=True)
        lb.pull = lambda *_: lb.setText(get() or "")
        return self.only(t.field(text, lb, tip=tip), lambda: bool(get()))

    def table_box(self, t, table, most=9):
        """Tabelle des Tabs in die Karte holen: volle Breite, so hoch wie ihre Zeilen (ab `most` mit Bildlaufleiste)."""
        w = QWidget()
        QVBoxLayout(w).setContentsMargins(0, 0, 0, 0)
        w.layout().addWidget(table)
        STYLE.tidy(w)
        w.layout().setContentsMargins(0, 0, 0, 0)             # bündig mit den Zeilen darüber
        table.horizontalHeader().setHighlightSections(False)
        w.fit = _TableFit(table)
        w.fit.most = most
        w.pull = lambda *_: w.fit.fit()
        self.done(table)
        self._places.append((table, self._topic))
        return self.only(t.add(w), lambda: table.rowCount() > 0)

    def copy_line(self, t, text, line, tip=""):
        """Fertige Zeile für die SI: Überschrift, Text wie in Word, darunter „Kopieren“ (wie bei HRMS). line() ->
        (Klartext, HTML); ohne Inhalt keine Zeile."""
        from elucida.tabs.ir_ea import copy_rich
        b = P.TextButton(T("pan_copy_line"), "copy", tip=tip)
        b.clicked.connect(lambda: copy_rich(*line()))
        head, c = t.head(text), STYLE.colors()
        head.setToolTip(tip)
        body = QLabel()
        body.setStyleSheet(f"QLabel {{ background: {c['field']}; border: 1px solid {c['control']}; border-radius: 7px; padding: 8px 10px; }}")
        body.setTextFormat(Qt.RichText)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.pull = lambda *_: body.setText(line()[1]) if body.text() != line()[1] else None
        t.add(body)
        self.only([head, body, t.line(b)], lambda: bool(line()[0]))
        return head

    def reveal(self, widget):
        self.build_topics()
        super().reveal(self.mirrors.get(widget, widget))

    def build_eval(self):
        pass

    def build_look(self):
        pass

    def build_rest(self):
        """Was kein Thema bekommen hat, je alter Karte unter „⋯“."""
        for i, (g, title, rows) in enumerate(self.auto_cards):
            rest = [r for r in rows if any(isinstance(x, _FIELDS) and x not in self.auto_rows for x in r[1])]
            if rest:
                self.fill_topic(self.topic(f"card{i}", title), rest, g)
                self.MORE = tuple(k for k in self.MORE if k != "size") + (f"card{i}",) + (("size",) if "size" in self.MORE else ())

    def sync_topics(self):
        super().sync_topics()
        for rows, when in self._rules:
            on = bool(when())
            for r in rows:
                r.setVisible(on)


class Slot(NamedTuple):
    """Fester Dateiplatz. title: Textschlüssel, files: Zustandsschlüssel seiner Dateien, color: Schlüssel der Kurvenfarbe
    oder None, page: Seite, zu der er gehört (`PanelTab.own_pages`), None = überall."""
    key: str
    title: str
    files: tuple
    color: str = None
    page: str = None


class SlotPanelTab(HandPanelTab):
    """Der Tab stellt `SLOTS`, `slot_rows` (Zeilen der Karte), `slot_pick` (Datei wählen), `slot_clear` (Platz leeren -> geändert?),
    `slot_swatch` (verborgenes Farbfeld) und nach Bedarf `slot_warn`, `slot_shown`/`slot_show`."""
    SLOTS = ()
    ORDERED = False
    REMOVE = "pan_file_remove"
    GUIDE_ACTION = ("guide_add", "add_files")

    def filled(self):
        return [s for s in self.SLOTS if any(self.st.get(f) for f in s.files)]

    def chosen(self):
        i, ss = self.items_current, self.filled()
        return ss[i] if 0 <= i < len(ss) else None

    def slot_warn(self, key):
        """Was bei dieser Datei zu beachten ist (Punkt am Chip) oder ""."""
        return ""

    def slot_shown(self, key):
        """Im Bild? None = es gibt keinen Schalter dafür."""

    def slot_show(self, key, on):
        pass

    def item_rows(self):
        out, cur = [], -1
        self.chips.drag_to = lambda _x: None                  # feste Reihenfolge: nichts zu ziehen
        for i, s in enumerate(self.filled()):
            names, warn, title = [Path(self.st[f]).name for f in s.files if self.st.get(f)], self.slot_warn(s.key), T(s.title)
            out.append({"title": PP.warned(title) if warn else title, "plain": title, "tip": "\n".join([" · ".join([title] + names)] + ([warn] if warn else [])),
                        "visible": self.slot_shown(s.key) is not False, "color": self.st[s.color] if s.color else None})
            if s.key == self.pview["sel"]:
                cur = i
        return out, cur

    def pick_item(self, i):
        ss = self.filled()
        s = ss[i] if 0 <= i < len(ss) else None
        if s is None or s.key == self.pview["sel"] and self.pview["open"] == "item":
            self.pview["sel"] = None
        else:
            if s.page is not None and s.page != self._page and (s.page or self._page != "rest"):   # SI-Text bleibt stehen
                self.go_page(s.page)
            self.pview["sel"] = s.key
        self.sync_panel()
        self.show_topic("item" if self.pview["sel"] else None)

    def pick_slot(self, key):
        """Karte eines Platzes zeigen (Klick auf seine Kurve, gerade geladen)."""
        i = next((i for i, s in enumerate(self.filled()) if s.key == key), -1)
        if i >= 0 and (self.pview["open"] != "item" or self.pview["sel"] != key):
            self.pick_item(i)

    def curve_clicked(self, curve):
        self.pick_slot(curve.get("uid"))

    def curve_tools(self, c, i):
        """Gewählte Kurve (`tabs/curve_panel.py`): dieselben Funktionen wie Chip und Karte ihres Platzes."""
        ss = self.filled()
        k = next((k for k, s in enumerate(ss) if s.key == c.get("uid")), -1)
        if k < 0:
            return {}
        out = {"acts": self.point_acts(ss[k].key, c, i)}
        if ss[k].color:
            out["color"] = lambda color: self.color_item(k, color)
        if self.slot_shown(ss[k].key) is not None:
            out["hide"] = T("pan_hide"), lambda: self.slot_show(ss[k].key, False)
        return out

    def point_acts(self, key, c, i):
        """Befehle des Tabs für Messpunkt i der Kurve c dieses Platzes (`curve_panel`: acts)."""
        return []

    def move_item(self, src, dst):
        """Die Reihenfolge der Plätze steht fest."""

    def show_item(self, i, on):
        self.slot_show(self.filled()[i].key, bool(on))

    def color_item(self, i, c):
        s = self.filled()[i]
        b = self.slot_swatch(s.key)
        b.setProperty("color", c)
        b.setStyleSheet(STYLE.swatch_css(c, b.property("cellcss")))
        self.st[s.color] = c
        self.timer.start()
        self.sync_soon()

    def item_data(self, i):
        return [self.st.get(f) for f in self.filled()[i].files]

    def fill_chip_menu(self, m, i):
        d, s = self.chips.sig[i], self.filled()[i]
        if s.color:
            m.addAction(T("pan_color_tip"), lambda: self.ask_color(i))
        if self.slot_shown(s.key) is not None:
            m.addAction(T("pan_hide" if d["visible"] else "pan_show"), lambda: self.show_item(i, not d["visible"]))
        if m.actions():
            m.addSeparator()
        m.addAction(STYLE.icon("trash"), T(self.REMOVE), lambda: self.remove_item(i))

    def remove_item(self, i):
        """Datei aus dem Tab nehmen: ein Rückgängig-Schritt."""
        if self.slot_clear(self.filled()[i].key):             # meldet selbst, mit „Rückgängig“ (app/removal.py)
            self.pview["sel"] = None
            self.sync_soon()

    # -- Hinzufügen ---------------------------------------------------------------------------------------
    def add_files(self, *_):
        """Eine Datei sagt nicht, ob sie Absorption oder Emission ist: das Menü fragt, geraten wird nie."""
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        self.fill_add_menu(m)
        b = self.empty_guide.btn if self.empty_guide is not None and self.empty_guide.isVisible() else self.btn_files
        m.popup(b.mapToGlobal(QPoint(0, b.height() + 6)))

    def fill_add_menu(self, m):
        have = {s.key for s in self.filled()}
        for s in self.SLOTS:
            m.addAction(T("pan_replace" if s.key in have else "pan_choose", name=T(s.title)), lambda s=s: self.add_slot(s.key))

    def add_slot(self, key):
        """Datei für einen Platz wählen, danach zeigt die Karte, was geladen wurde."""
        s = next(s for s in self.SLOTS if s.key == key)
        old = [self.st.get(f) for f in s.files]
        self.slot_pick(key)
        if [self.st.get(f) for f in s.files] != old:
            self.pview["sel"] = None
            self.pick_slot(key)

    # -- Karte --------------------------------------------------------------------------------------------
    def build_item(self, t):
        self.slot_parts, self._slot_sw, self._slot_vis = {}, {}, {}
        for s in self.SLOTS:
            part = self.slot_parts[s.key] = t.add(P.Topic())
            self.slot_rows(s.key, part)
        b = P.TextButton(T(self.REMOVE), "trash", tip=T("pan_file_off"))
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(b)

    def show_row(self, t, key):
        """„Im Bild zeigen“; nur da, wenn es etwas umzuschalten gibt (`slot_shown` nicht None)."""
        sw = self._slot_vis[key] = P.Toggle(None, T("pan_visible"))
        sw.toggled.connect(lambda on: self.show_item(self.items_current, on))
        return self.only(t.field(T("pan_visible"), sw), lambda: self.slot_shown(key) is not None)

    def color_row(self, t, key):
        sw = self._slot_sw[key] = P.Swatch(T("pan_color_tip"))
        sw.clicked.connect(lambda: self.ask_color(self.items_current))
        return t.field(T("ov_color"), sw)

    def sync_topics(self):
        super().sync_topics()
        s = self.chosen()
        for k, part in self.slot_parts.items():
            part.setVisible(s is not None and s.key == k)
        if s is not None:
            self.topics["item"].title = T(s.title)
            if s.key in self._slot_sw:
                self._slot_sw[s.key].color = self.st[s.color]
                self._slot_sw[s.key].update()
            if s.key in self._slot_vis:
                self._quiet(self._slot_vis[s.key], self.slot_shown(s.key) is not False)
