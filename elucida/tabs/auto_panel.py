"""Umsetzer für die neue Oberfläche (`PanelTab`): zeigt die vorhandenen Karten eines Tabs als Themen, ohne dass der Tab
seine Bedienelemente ein zweites Mal bauen muss.

Ein Tab beschreibt nur, wohin seine Karten gehören (`CARDS`); jede Zeile einer Karte wird zu „Beschriftung … Feld“ mit den
Bausteinen aus `app/panel.py`. Die alten Bedienelemente bleiben verborgen und tragen weiter den Zustand: Prüfungen,
Grenzen und Rückgängig ändern sich nicht. Eine Karte ohne Eintrag landet unter „⋯“, damit nie eine Funktion verschwindet."""
from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QLabel,
                               QLayout, QLineEdit, QPushButton, QSizePolicy, QSpinBox, QTableWidget, QVBoxLayout, QWidget)
from shiboken6 import isValid

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.tabs.panel_tab import PanelTab


class Push(P.TextButton):
    """Knopf des Tabs als Textknopf; ein Menü öffnet sich am Knopf der Karte."""

    def __init__(self, src):
        super().__init__(src.text(), tip=src.toolTip())
        self.src = src
        self.clicked.connect(self._go)

    def _go(self):
        m = self.src.menu()
        if m is None:
            return self.src.click()
        m.popup(self.mapToGlobal(QPoint(0, self.height() + 4)))

    def pull(self, *_):
        if self.text() != self.src.text():
            self.setText(self.src.text())
            self.updateGeometry()
        self.setToolTip(self.src.toolTip())


class Icon(P.IconButton):
    """Symbolknopf des Tabs (Pfeile über einer Liste)."""

    def __init__(self, src):
        super().__init__("move_down" if src.toolTip() == T("move_down") else "move_up", src.toolTip())
        self.src = src
        self.clicked.connect(src.click)

    def pull(self, *_):
        pass


class ColorField(P.Swatch):
    """Farbfeld des Tabs (`TABS.color_button`)."""

    def __init__(self, src):
        super().__init__(src.toolTip() or T("ov_color"))
        self.src = src
        self.clicked.connect(src.click)

    def pull(self, *_):
        c = self.src.property("color")
        if c and c != self.color:
            self.color = c
            self.update()


def leaves(x):
    """Bedienelemente eines Layouts oder Behälters in ihrer Reihenfolge."""
    if isinstance(x, QLayout):
        out = []
        for i in range(x.count()):
            it = STYLE.item_at(x, i)
            for y in (it.widget(), it.layout()):
                if y is not None:
                    out += leaves(y)
        return out
    if type(x) is QWidget and x.layout() is not None:
        return leaves(x.layout())
    return [x]


def rows_in(lay):
    """[(Beschriftung (QLabel oder None), [Bedienelemente])] eines Karten-Layouts, vor dem Umordnen durch `tidy`."""
    out = []
    if isinstance(lay, QFormLayout):
        for r in range(lay.rowCount()):
            got = {}
            for role in (QFormLayout.LabelRole, QFormLayout.FieldRole, QFormLayout.SpanningRole):
                it = STYLE.item_at(lay, r, role)
                x = None if it is None else it.widget() or it.layout()
                if x is not None:
                    got[role] = x
            lb = got.get(QFormLayout.LabelRole)
            field = got.get(QFormLayout.FieldRole) or got.get(QFormLayout.SpanningRole)   # Zeile über beide Spalten: beide Rollen
            inner = field.layout() if type(field) is QWidget else field
            if lb is None and isinstance(inner, (QFormLayout, QVBoxLayout)) or lb is field and type(field) is QWidget \
                    and isinstance(inner, (QFormLayout, QVBoxLayout)):
                out += rows_in(inner)                         # eingeklappter Teil (`STYLE.Fold`) oder Unterbereich
            elif field is not None:
                out.append((lb if isinstance(lb, QLabel) and lb is not field else None, leaves(field)))
        return out
    for i in range(lay.count()):
        it = STYLE.item_at(lay, i)
        x = it.widget() or it.layout()
        inner = x.layout() if type(x) is QWidget else x
        if isinstance(inner, (QFormLayout, QVBoxLayout)):     # Formular oder Untereinander: Zeile für Zeile
            out += rows_in(inner)
        elif x is not None:
            out.append((None, leaves(x)))
    return out


def boxes_of(w):
    """Behälter zwischen dem Bedienelement und seiner Karte: blendet der Tab einen aus, gilt das für alles darin."""
    out, p = [], w.parentWidget()
    while p is not None and not isinstance(p, QGroupBox):
        out.append(p)
        p = p.parentWidget()
    return out if p is not None else []


def shown(w, boxes=()):
    """Zeigt der Tab dieses Bedienelement? (selbst oder sein Behälter ausgeblendet, nicht über die verborgene Spalte)"""
    return isValid(w) and not w.isHidden() and not any(isValid(b) and b.isHidden() for b in boxes)


def trim_table(t):
    """Leere Spalten ausblenden, dazu die der Eigenschaft `fieldcols` (stehen als Felder darunter): die Karte ist schmaler
    als die frühere Spalte, die Köpfe wären sonst abgeschnitten. Spalten zum Eintragen bleiben, auch leer; was der Tab
    selbst ausblendet, bleibt aus."""
    skip, edit = t.property("fieldcols") or (), t.editTriggers() != QTableWidget.NoEditTriggers
    ours = set(t.property("trimmed") or ())

    def used(r, c):
        it = t.item(r, c)
        if it is None:
            return t.cellWidget(r, c) is not None or edit
        return t.cellWidget(r, c) is not None or bool(it.text()) or it.data(Qt.CheckStateRole) is not None \
            or edit and bool(it.flags() & Qt.ItemIsEditable)
    for c in range(1, t.columnCount()):
        off = c in skip or not any(used(r, c) for r in range(t.rowCount()))
        if off and not t.isColumnHidden(c):
            t.setColumnHidden(c, True)
            ours.add(c)
        elif not off and c in ours:
            t.setColumnHidden(c, False)
            ours.discard(c)
    t.setProperty("trimmed", sorted(ours))


class _TableFit(QObject):
    """Spaltenbreiten einer Liste der Karte: nach Inhalt, der Name nimmt den Rest (nie waagerecht rollen). Eine Tabelle, die
    ihre Höhe selbst festlegt (`STYLE.FitGrid` mit `_rows_h` oder „hug“), bleibt unberührt: zwei Regeln für dieselbe Höhe
    lösten einander bei jeder Größenänderung aus, ohne Ende."""
    most = 9                                                  # Zeilen, ab denen eine Bildlaufleiste kommt

    def __init__(self, t):
        super().__init__(t)
        self.t = t
        t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        t.viewport().installEventFilter(self)

    def eventFilter(self, _obj, ev):
        if ev.type() == QEvent.Resize:
            self.fit()
        return False

    def fit(self):
        """Erst sichtbar: vorher stimmen weder Breite noch Zeilenhöhe. So hoch wie die Zeilen, ab neun mit Bildlaufleiste."""
        t, n = self.t, min(self.most, self.t.rowCount())
        if isinstance(t, STYLE.FitGrid) and (getattr(t, "_rows_h", None) is not None or t.property("hug")):
            return
        if t.isVisible() and n:
            STYLE.fit_columns(t)
            h = t.horizontalHeader().sizeHint().height() + sum(t.rowHeight(r) for r in range(n)) + 3
            if t.height() != h or t.minimumHeight() != h:
                t.setFixedHeight(h)


class AutoRow:
    """Eine Zeile der Karte: Spiegel der Bedienelemente, sichtbar und bedienbar wie die Vorlage."""

    def __init__(self, tab, topic, lb, items):
        if len(items) == 1 and isinstance(items[0], QTableWidget):
            lb = None                                         # Liste in voller Breite; das Thema nennt, was sie zeigt
        self.lb, self.items, self.widget, self.own_text = lb, items, None, True
        many = sum(isinstance(x, (QAbstractSpinBox, QComboBox, QLineEdit)) for x in items) > 1
        parts, text, self.seps = [], lb.text() if lb is not None else "", []
        folds = [f.body for f in tab.folds]                   # zugeklappt heißt nicht ausgeblendet
        self.pairs = []
        self.boxes = {x: [b for b in boxes_of(x) if b not in folds] for x in items}   # vor dem Umziehen von Tabellen
        for x in items:
            m = self.mirror(tab, x, many)
            if m is None:
                continue
            if isinstance(x, QCheckBox) and not text and not parts:
                text = x.text()                               # Schalter ohne Beschriftung davor: sein Text ist die Beschriftung
            elif isinstance(x, QCheckBox) and len(items) == 1 and x.text():
                text, self.own_text = f"{text}: {x.text()}", False
            elif isinstance(x, QCheckBox) and x.text():
                parts.append(x.text())
            if isinstance(m, str):                            # „–“, „×“ zwischen zwei Feldern
                m = P.label(m, "text2")
                self.seps.append(m)
            else:
                self.pairs.append((x, m))
            parts.append(m)
        if not self.pairs:
            return
        lone = len(self.pairs) == 1 and not text
        first = self.pairs[0][1]
        if lone and isinstance(first, P.Note):
            self.widget = topic.add(first)
        elif lone and not isinstance(first, (P.Stepper, P.Select, P.Line, P.LongLine, P.Toggle, Push, Icon, ColorField)):
            self.widget = topic.add(first)                    # Tabelle oder eigenes Element in voller Breite
        elif len(self.pairs) == 1 and any(self.pairs[0][0] is getattr(tab, n) for n in tab.WIDE):
            first.setMinimumWidth(80)
            first.setMaximumWidth(P.CARD_W)
            first.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.widget = topic.below(text.rstrip(":"), first, tip=self.pairs[0][0].toolTip())
        elif not text and all(isinstance(m, (Push, Icon, ColorField)) for _x, m in self.pairs):
            self.widget = topic.line(*[m for _x, m in self.pairs])
        else:
            self.widget = topic.field(text.rstrip(":"), *parts, tip=self.pairs[0][0].toolTip())
        self.text = text
        cb = items[0] if isinstance(items[0], QCheckBox) and len(self.pairs) > 1 else None   # Schalter + Werte: die Werte
        # stehen nur da, wenn sie gelten („auto“ aus, „Gestapelt“ an)
        span = [type(x).__name__ for x in items[1:]] == ["QDoubleSpinBox", "QLabel", "QDoubleSpinBox"]   # ☑ von – bis
        auto = cb is not None and (span or cb.text() in (T("auto"), T("xrange_auto"))) and not cb.property("auto_unchecked")
        self.rule = (cb, not auto) if cb is not None else None
        for x, m in self.pairs:
            tab.auto_rows[x] = self
            if getattr(x, "_off_spin", None) is not None:
                tab.off_of[x._off_spin] = x
            tab._places.append((x, tab._topic))
            if isinstance(m, (Push, Icon)):
                m.clicked.connect(tab.sync_soon)
            elif isinstance(x, QTableWidget):                 # andere Zeile gewählt oder Liste geändert: Felder nachziehen
                x.currentCellChanged.connect(lambda *_: tab.sync_soon())
                for sig in (x.model().rowsInserted, x.model().rowsRemoved, x.model().dataChanged):
                    sig.connect(lambda *_: tab.sync_soon())

    @staticmethod
    def mirror(tab, x, many):
        if isinstance(x, QCheckBox):
            return P.Toggle(x, x.text())
        if isinstance(x, (QSpinBox, QDoubleSpinBox)):
            wide = len(x.suffix() + x.prefix()) + x.decimals() if isinstance(x, QDoubleSpinBox) else len(x.suffix())
            return P.Stepper(x, 82 + 6 * max(0, wide - 3), ends=False) if many else \
                P.Stepper(x, P.CTRL_W + 8 * max(0, wide - 7), start=tab.STARTS.get(id(x)))
        if isinstance(x, QComboBox):
            return P.Select(x, 104 if many else P.WIDE_W, tab.short_texts(x))
        if isinstance(x, QLineEdit):
            return P.Line.of(x, 104 if many else P.WIDE_W)
        if isinstance(x, QPushButton):
            if x.text() and x.text() in tab.DROP:             # steht schon oben neben den Chips
                return None
            if x.text():
                return Push(x)
            return ColorField(x) if x.property("color") is not None else Icon(x)
        if isinstance(x, QLabel):
            return P.Note(x) if x.wordWrap() or not many else x.text() or None
        w = QWidget()                                        # Tabellen, Editoren …: das Element selbst zieht um
        QVBoxLayout(w).setContentsMargins(0, 0, 0, 0)
        w.layout().addWidget(x)
        STYLE.tidy(w)
        w.layout().setContentsMargins(0, 0, 0, 0)            # `tidy` rückt ein; hier beginnt alles an der Kartenkante
        if isinstance(x, QTableWidget):                      # Kopf der gewählten Spalte nie fett
            x.horizontalHeader().setHighlightSections(False)
            w.fit = _TableFit(x)
        return w

    def sync(self, tab, card_on=True):
        """-> sichtbar?"""
        if self.widget is None:
            return False
        any_on = False
        for x, m in self.pairs:
            on = card_on and shown(x, self.boxes[x]) and not (isinstance(x, QComboBox) and not x.count())   # nichts zu wählen: keine Zeile
            on = on and (x not in tab.off_of or tab.off_of[x].isChecked())
            if isinstance(x, QTableWidget):
                trim_table(x)
                m.fit.fit()
            if self.rule and x is not self.rule[0]:
                on = on and self.rule[0].isChecked() == self.rule[1]
            if not isinstance(m, P.Note):
                m.setVisible(on)
                m.setEnabled(self._enabled(x))
            any_on |= on and not (isinstance(m, P.Note) and not x.text())
        for m in self.seps:                                   # nicht als letztes Zeichen stehen lassen
            m.setVisible(sum(not m_.isHidden() for x, m_ in self.pairs if not isinstance(x, QCheckBox)) > 1)
        if self.lb is not None and isValid(self.lb) and hasattr(self.widget, "label"):
            t = self.lb.text().rstrip(":") if self.own_text else self.text
            if self.widget.label.text() != t:
                self.widget.label.setText(t)
        if not card_on or not isinstance(self.pairs[0][1], P.Note) or len(self.pairs) > 1:
            self.widget.setVisible(any_on)
        return any_on

    @staticmethod
    def _enabled(x):
        """Selbst oder über seine Karte abgeschaltet."""
        while x is not None and not isinstance(x, QGroupBox):
            if x.testAttribute(Qt.WA_ForceDisabled):
                return False
            x = x.parentWidget()
        return x is None or not x.testAttribute(Qt.WA_ForceDisabled)


class AutoPanelTab(PanelTab):
    """`CARDS`: [(Textschlüssel der Kartentitel, Thema, Symbol, Textschlüssel in der Leiste, Platz)]; Platz „eval“ (vor dem
    Strich), „look“ (nach den Achsen), „item“ (Karte der gewählten Messung), „more“ (unter „⋯“), „hand“ (der Tab baut die
    Themen selbst; `lost` findet, was dabei fehlt) oder „skip“ (ersetzt)."""
    CARDS = ()
    ITEM_ROWS = ()                                            # Attribute von Feldern, die zur gewählten Messung gehören
    DROP = ()                                                 # Texte von Knöpfen, die oben schon stehen
    STARTS = {}
    WIDE = ()                                                 # Attribute von Textfeldern in voller Breite unter ihrer Beschriftung
    HEADS = {}                                                # Kartentitel (Schlüssel) → kürzere Zwischenüberschrift

    def __init__(self, main, state):
        self.auto_rows, self._auto_topics, self.off_of, self.auto_cards = {}, [], {}, None
        super().__init__(main, state)

    def short_texts(self, combo):
        """Kurze Texte {Daten: Text} einer Auswahlliste, deren Einträge in der Karte zu lang wären, oder None."""

    def _find_cards(self):
        """[(Karte, Titel, Zeilen)] der verborgenen Spalte, wie der Tab sie geordnet hat; ohne die gemeinsamen Karten
        (Achsen und Größe, Beschriftungen, Schrift, Rechenweg), für die es eigene Themen gibt; die Beschriftungen einer
        Ergebnisseite (`TABS.PageTexts`) baut `add_page_figure`."""
        left, base = self._left_parts[0], {f.group: f.base for f in self.folds}
        shared = [self.grp_common, getattr(self.label_card, "body", None) if self.label_card is not None else None,
                  self.tf_card.box if self.tf_card is not None else None,
                  self.chain_row.parentWidget() if self.chain_row is not None else None]
        out = []
        for g in left.findChildren(QGroupBox):
            if g.layout() is None or g.property("page_texts") or any(x is not None and (g is x or g.isAncestorOf(x)) for x in shared):
                continue
            p = g.parentWidget()
            while p is not None and p is not left and not isinstance(p, QGroupBox):
                p = p.parentWidget()
            if p is left:                                     # keine Karte in einer Karte
                out.append((g, base.get(g, g.title()), rows_in(g.layout())))
        return out

    def _plan(self):
        """[(Karte, Titel, Zeilen, Thema, Symbol, Text, Platz)] in der Reihenfolge von `CARDS`, Rest unter „⋯“."""
        if self.auto_cards is None:
            self.auto_cards = self._find_cards()
            own = [getattr(self, n) for n in self.ITEM_ROWS]
            self.item_auto = [r for _g, _t, rows in self.auto_cards for r in rows if any(x in own for x in r[1])]
            self.auto_cards = [(g, t, [r for r in rows if r not in self.item_auto]) for g, t, rows in self.auto_cards]
        by = {}
        for keys, topic, icon, short, place in self.CARDS:
            for k in keys:
                by[T(k)] = (topic, icon, short, place)
        out = []
        for i, (g, title, rows) in enumerate(self.auto_cards):
            topic, icon, short, place = by.get(title, (f"card{i}", "", None, "more"))
            out.append((g, title, rows, topic, icon, T(short) if short else title, place))
        order = [c[1] for c in self.CARDS]
        return sorted(out, key=lambda c: order.index(c[3]) if c[3] in order else len(order))

    def replaced(self):
        """Alte Bedienelemente, die in der neuen Oberfläche etwas anderes ersetzt (Liste → Chips oder Zeilen)."""
        return ()

    def lost(self):
        """Bedienelemente der alten Karten, die nirgends mehr stehen: [(Karte, Klasse, Text)], für den Selbsttest."""
        self.build_topics()
        skip = {T(k) for ks, *_x, place in self.CARDS if place == "skip" for k in ks}
        there = set(self.auto_rows) | {src for src, _k in self._places} | set(self.replaced())
        kinds, c = (QAbstractSpinBox, QCheckBox, QComboBox, QLineEdit, QTableWidget), self.tf_card
        lines = [] if c is None else [("", type(x).__name__, x.toolTip()) for x in [c.sp_line] + [b for b, _d in c.role_btns.values()]
                                      if x is not None and x not in there]
        pages = [f.texts.box for f in self.page_figs.values()]
        lines += [("", "PageTexts", g.title()) for g in self._left_parts[0].findChildren(QGroupBox)
                  if g.property("page_texts") and g not in pages]
        return lines + [(title, type(x).__name__, getattr(x, "text", str)()) for _g, title, rows in self.auto_cards if title not in skip
                for _lb, xs in rows for x in xs if isinstance(x, kinds) and x not in there]

    def fill_topic(self, t, rows, group=None, head=None):
        made = [AutoRow(self, t, lb, items) for lb, items in rows]
        self._auto_topics.append((t, [r for r in made if r.widget is not None], group, head))

    def _build_place(self, place):
        for g, title, rows, key, icon, short, where in self._plan():
            if where != place:
                continue
            if key in self.topics:                            # mehrere Karten in einem Thema: Zwischenüberschrift
                self._topic = key
                head = next((T(v) for k, v in self.HEADS.items() if T(k) == title), title)
                self.fill_topic(self.topics[key], rows, g, self.topics[key].head(head))
                continue
            self.fill_topic(self.topic(key, short), rows, g)  # Karte heißt wie ihr Knopf in der Leiste
            if place == "more":
                self.MORE = tuple(k for k in self.MORE if k != "size") + (key,) + (("size",) if "size" in self.MORE else ())
            else:
                self._add_dock(key, icon, short)

    def build_item(self, t):
        plan = self._plan()
        self.item_head(t)
        for g, _title, rows, _key, _icon, _short, where in plan:
            if where == "item":
                self.fill_topic(t, rows, g)
        self.fill_topic(t, self.item_auto)
        self.item_foot(t)

    def item_head(self, t):
        pass

    def item_foot(self, t):
        pass

    def build_eval(self):
        self._build_place("eval")
        self._build_place("more")

    def build_look(self):
        self._build_place("look")

    # -- Bereich der Achsen: wie bisher in x_auto/x_min/x_max und ymax, wo der Tab sie hat ----------------------------
    def shown_range(self, k):
        st = self.st
        if k == "x" and not st.get("x_auto", True) and not self.axes_own().get("x"):
            lo, hi = sorted((st["x_min"], st["x_max"]))
            return (hi, lo, True) if self.falling("x") else (lo, hi, True)
        lo, hi, own = super().shown_range(k)
        return lo, hi, own or (k == "y" and (st.get("ymax") or 0) > 0)

    def set_range(self, k, lim):
        if lim is None:                                       # beide Wege der Vorgabe lösen
            if k == "x" and not self.cb_xauto.isChecked():
                self.cb_xauto.setChecked(True)
                self.changed()
            elif k == "y" and self.sp_ymax.value() > 0:
                self.sp_ymax.setValue(0.0)
                self.changed()
        super().set_range(k, lim)

    def reveal(self, widget):
        self.build_topics()
        r = self.auto_rows.get(widget)
        if r is None or r.widget is None:
            return super().reveal(widget)
        key = next((k for k, t in self.topics.items() if t.isAncestorOf(r.widget)), None)
        self.open_row(key)
        self.card.show_widget(r.widget)
        if isinstance(r.widget, P.FieldRow):
            r.widget.flash()

    def sync_topics(self):
        for _t, rows, g, head in self._auto_topics:
            on = g is None or not g.isHidden()                # Karte ausgeblendet (z. B. nichts gewählt): ihre Zeilen auch
            seen = [r.sync(self, on) for r in rows]
            if head is not None:
                head.setVisible(any(seen))
