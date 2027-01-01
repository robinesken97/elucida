"""Neue Oberfläche (Entwurf 4) für Tabs, deren Themen von Hand gebaut sind (`SpanPanelTab`), und für Tabs ohne Messungsliste,
bei denen jede Datei ein Chip ist (`FilePanelTab`: SEC, HRMS).

Von Hand gebaut heißt: der Tab setzt jedes Bedienelement mit `self.at(...)` an seinen Platz. Was dabei übrig bleibt (auch ein
Feld, das später im alten Tab dazukommt), steht unter „⋯“: nie geht eine Funktion verloren."""
from types import SimpleNamespace

from PySide6.QtCore import QPoint
from PySide6.QtWidgets import (QAbstractSpinBox, QCheckBox, QComboBox, QFileDialog, QLineEdit, QMenu, QPlainTextEdit, QPushButton,
                               QTableWidget)

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.tabs.auto_panel import AutoPanelTab

FIELDS = (QAbstractSpinBox, QCheckBox, QComboBox, QLineEdit, QPlainTextEdit, QTableWidget, QPushButton)


def put_number(num, v, own=True, suffix=None, prefix=None):
    """Wert zeigen, ohne eine Eingabe zu melden; wo gerade getippt wird, bleibt das Feld."""
    if num.hasFocus():
        return
    if suffix is not None:
        num.setSuffix(suffix)
    if prefix is not None:
        num.setPrefix(prefix)
    num.set_value(v, own)


def row_keys(n):
    """Kennungen für Zeilen, die nur ihre Stelle im Text haben: kommt eine dazu oder weg, gibt ein offenes Feld auf."""
    return [(n, i) for i in range(n)]


class RangeList(P.RowList):
    """Bereiche „von – bis“ statt eines Textfelds „330-340, 480-485“. parse(Text) -> [(von, bis)], get()/put(Text) = das Feld."""

    def __init__(self, parse, get, put, unit):
        super().__init__(self._row)
        self.parse, self.get, self.put, self.unit, self._blank = parse, get, put, unit, False

    def values(self):
        return list(self.parse(self.get()))

    def store(self, vals):
        self._blank = False
        self.put(", ".join(f"{a:g}-{b:g}" for a, b in sorted(vals)))

    def add_range(self, a, b):
        self.store(self.values() + [(round(min(a, b), 1), round(max(a, b), 1))])

    def new(self):
        """Leere Zeile; sie gilt erst mit beiden Grenzen."""
        self._blank = True
        self.pull()
        self.rows[-1].nums[0].setFocus()

    def _row(self, k):
        nums = [P.Number(decimals=3, lo=0, hi=20000, step=1, width=96, tip=T("pan_range_tip"), trim=True) for _ in "ab"]
        off = P.IconButton("trash", T("pan_range_off"), danger=True)
        for n, key in zip(nums, ("from", "to")):
            n.setSpecialValueText(T("pan_epr_" + key))
            n.setAccessibleName(T("pan_epr_" + key))
            n.edited.connect(lambda _v: self._edited(k))
        off.clicked.connect(lambda: self._drop(k))
        w = P.row(nums[0], P.label("–", "text2"), nums[1], P.label(self.unit, "text2"), None, off)
        w.nums = nums
        return w

    def _edited(self, k):
        a, b = (n.value() for n in self.rows[k].nums)
        vals = self.values()
        if a > 0 and b > 0 and a != b:
            self.store(vals[:k] + [(min(a, b), max(a, b))] + vals[k + 1:])

    def _drop(self, k):
        vals = self.values()
        if k < len(vals):
            self.store(vals[:k] + vals[k + 1:])
        else:
            self._blank = False
            self.pull()

    def pull(self, *_):
        vals = self.values()
        rows = self.set_count(len(vals) + bool(self._blank), row_keys(len(vals)))
        for w, v in zip(rows, vals):
            for n, x in zip(w.nums, v):
                put_number(n, x)


class SpanPanelTab(AutoPanelTab):
    GONE = {}                                                 # Feld, das es doppelt gäbe -> Feld, das dasselbe einstellt
    DROP = ()                                                 # dasselbe für Knöpfe ohne Attribut: Text oder Tooltip
    _span_pick = None                                         # (Schlüssel, Funktion, nur ein Punkt): Bereich im Bild aufziehen
    X_FIELDS = True                                           # Bereich der x-Achse steht in x_auto/x_min/x_max des Tabs

    def topic(self, key, title):
        if self.auto_cards is None:                           # Bestand, bevor etwas umzieht
            self.auto_cards = self._find_cards()
        return super().topic(key, title)

    def at(self, *mirrors):
        for m in mirrors:
            if getattr(m, "src", None) is not None:
                self.auto_rows[m.src] = SimpleNamespace(widget=m)
        return super().at(*mirrors)

    def moved(self, w):
        """Ein Element des Tabs zieht selbst um (Tabelle, Editor, Diagramm). -> w"""
        STYLE.center_cells(w)
        return self.stands_for(w, w)

    def stands_for(self, w, *srcs):
        """`w` zeigt und ändert, was sonst in den Feldern `srcs` steht (Liste statt Textfeld mit Kommas). -> w"""
        for s in srcs:
            self.auto_rows[s] = SimpleNamespace(widget=w)
            self._places.append((s, self._topic))
        return w

    # -- Bereich im Bild aufziehen (oder eine Stelle anklicken) -------------------------------------------
    def pick_span(self, key, fn, point=False):
        """Im Bild wählen: fn(von, bis) bzw. fn(Stelle); derselbe Knopf beendet es, ein anderes Thema auch."""
        self._span_pick = None if self._span_pick and self._span_pick[0] == key else (key, fn, point)
        if self._span_pick and not self.__dict__.get("_span_cid"):
            self._span_cid = self.canvas.mpl_connect("motion_notify_event", self._span_moved)
        self.sync_soon()

    def end_span(self):
        self._span_pick = None
        self.sync_soon()

    def span_value(self, x):
        """Wert der x-Achse -> Einheit der Felder."""
        return x

    def show_topic(self, key, save=True):
        super().show_topic(key, save)
        if self._span_pick:
            self.end_span()

    def _span_x(self, x):
        box = self.F.ax.bbox
        return self.F.ax.transData.inverted().transform((min(max(x, box.x0), box.x1), box.y0))[0]

    def _span_moved(self, ev):
        """Der blaue Rahmen zeigt den aufgezogenen Bereich."""
        if not self._span_pick or self._span_pick[2] or self.__dict__.get("_press") is None or ev.x is None or self.F is None:
            return
        box, q, o = self.F.ax.bbox, self.canvas.device_pixel_ratio, self.canvas.pos()
        a, b = sorted(min(max(v, box.x0), box.x1) for v in (self._press[0], ev.x))
        self.mark.setGeometry(round(o.x() + a / q), round(o.y() + self.canvas.height() - box.y1 / q), max(2, round((b - a) / q)), round(box.height / q))
        self.mark.show()
        self.mark.raise_()

    def _released(self, ev):
        if not self._span_pick or self.F is None:
            return super()._released(ev)
        p, self._press = self._press, None
        if p is None or ev.x is None:
            return
        _key, fn, point = self._span_pick
        if point:
            if self.F.ax.bbox.contains(ev.x, ev.y):
                fn(self.span_value(self._span_x(ev.x)))
        elif abs(ev.x - p[0]) > self.CLICK_PX:
            fn(*(self.span_value(self._span_x(x)) for x in (p[0], ev.x)))
        self.place_mark()

    # -- Themen, die es in dieser Ansicht nicht gibt ------------------------------------------------------
    _off = frozenset()                                       # Themen, zu denen es gerade nichts gibt (`offer`)

    def topic_has(self, key):
        return key not in self._off and super().topic_has(key)

    def offer(self, key, on):
        """Thema anbieten oder nicht; ein offenes, das es nicht mehr gibt, geht zu."""
        self._off = self._off - {key} if on else self._off | {key}
        if not on and self.pview["open"] == key:
            self.show_topic(None)

    def entry(self, src, missing=None):
        """Messgröße zum Eintippen; `missing` = Text ohne Angabe, auch wo die Vorlage an dieser Stelle 0 zeigt."""
        e, = self.at(P.Entry(src, missing))
        if missing and not e.spin.specialValueText():
            e.spin.setSpecialValueText(missing)
            e.pull()
        return e

    def push(self, text, icon, fn, tip="", soft=False):
        b = P.TextButton(text, icon, soft=soft, tip=tip)
        b.clicked.connect(lambda: fn())
        return b

    @staticmethod
    def show_rows(widgets, on):
        for w in widgets:
            w.setVisible(bool(on))

    def leftover(self):
        """[(Kartentitel, Zeilen)] mit allem, was keinen Platz hat."""
        for n, twin in self.GONE.items():
            self.auto_rows[getattr(self, n)] = self.auto_rows[getattr(self, twin)]
        out = []
        for g, title, rows in self.auto_cards:
            keep = []
            for lb, xs in rows:
                xs = [x for x in xs if isinstance(x, FIELDS) and x not in self.auto_rows and x not in self.replaced()
                      and not (isinstance(x, QPushButton) and (x.text() in self.DROP or x.toolTip() in self.DROP))]
                if xs:
                    keep.append((lb, xs))
            if keep:
                out.append((g, title, keep))
        return out

    def _size_topic(self):
        rest = self.leftover()
        if rest:
            t = self.topic("rest", T("pan_rest"))
            for g, title, rows in rest:
                self.fill_topic(t, rows, g, t.head(title) if len(rest) > 1 else None)
            self.MORE = ("rest",) + tuple(self.MORE)
        super()._size_topic()

    def set_range(self, k, lim):
        """x-Bereich: wie bisher in den Feldern des Tabs, weil er auch bestimmt, was gerechnet und gezeichnet wird."""
        if k == "x" and self.X_FIELDS and lim is not None and lim[0] < lim[1]:
            self.sp_xmin.setValue(lim[0])
            self.sp_xmax.setValue(lim[1])
            self.cb_xauto.setChecked(False)
            return self.changed()
        super().set_range(k, lim)

    def reveal(self, widget):
        """Wie `AutoPanelTab.reveal`, leuchtet aber die Zeile an, in der der Spiegel steht."""
        self.build_topics()
        r = self.auto_rows.get(widget)
        w = r.widget if r is not None else widget
        while w is not None and not isinstance(w, P.FieldRow) and w.parentWidget() is not self.card.inner:
            w = w.parentWidget()
        if not isinstance(w, P.FieldRow):
            return super().reveal(widget)
        self.open_row(next(k for k, t in self.topics.items() if t.isAncestorOf(w)))
        self.card.show_widget(w)
        w.flash()


class FilePanelTab(SpanPanelTab):
    """Je Datei (oder Serie) ein Chip ohne Farbe; seine Karte trägt, was zu dieser Datei gehört. Der Tab nennt `files()`,
    baut `item_<Schlüssel>(Thema)` und kennt `change_file(Schlüssel)` und `drop_file(Schlüssel)` (-> entfernt?)."""
    ORDERED = False
    KINDS = ()                                                # Schlüssel aller Arten
    GUIDE_ACTION = ("guide_add", "add_files")

    def files(self):
        """[(Schlüssel, Name, Tooltip)] der geladenen Dateien."""
        raise NotImplementedError

    def item_rows(self):
        self._files = self.files()
        rows = [{"title": P.elided(n, 30), "plain": n, "tip": tip, "visible": True, "color": None} for _k, n, tip in self._files]
        return rows, next((i for i, f in enumerate(self._files) if f[0] == self.pview["sel"]), -1)

    def build_item(self, t):
        self.kinds = {}
        for k in self.KINDS:
            self.kinds[k] = t.add(P.Topic())
            getattr(self, "item_" + k)(self.kinds[k])
        self.b_other = self.push("", "open", lambda: self.change_file(self.pview["sel"]))
        self.b_off = self.push("", "trash", lambda: self.remove_item(self.items_current), T("pan_remove_tip"))
        t.line(self.b_other)
        t.line(self.b_off)

    def file_texts(self, _key):
        """(Text für „andere wählen“, Text für „entfernen“): Tätigkeit und Gegenstand."""
        return T("pan_other_file"), T("pan_remove_file")

    def pick_item(self, i):
        if not 0 <= i < len(self._files) or (self._files[i][0] == self.pview["sel"] and self.pview["open"] == "item"):
            self.pview["sel"] = None
        else:
            self.pview["sel"] = self._files[i][0]
        self.sync_panel()
        self.show_topic("item" if self.pview["sel"] else None)

    def open_file(self, key):
        """Karte dieser Datei zeigen."""
        i = next((i for i, f in enumerate(self._files) if f[0] == key), -1)
        if i >= 0 and (self.pview["sel"] != key or self.pview["open"] != "item"):
            self.pick_item(i)

    def move_item(self, _src, _dst):
        """Dateien haben keine Reihenfolge."""

    FILE_FIELDS = {}                                          # Schlüssel der Datei -> Feld im Zustand

    def item_data(self, i):
        return self.st.get(self.FILE_FIELDS.get(self._files[i][0]))

    def fill_chip_menu(self, m, i):
        other, off = self.file_texts(self._files[i][0])
        m.addAction(STYLE.icon("open"), other, lambda: self.change_file(self._files[i][0]))
        m.addAction(STYLE.icon("trash"), off, lambda: self.remove_item(i))

    def remove_item(self, i):
        """Datei aus dem Tab nehmen: ein Rückgängig-Schritt mit Meldung (app/removal.py)."""
        if self.drop_file(self._files[i][0]):
            self.pview["sel"] = None
            self.sync_soon()

    def pick_files(self, title, flt):
        """Dateiauswahl für „Dateien“; [] = abgebrochen oder keine Verbindung offen."""
        if not self.main.ensure_project():
            return []
        return QFileDialog.getOpenFileNames(self, title, self.main.settings.value("last_dir", ""), flt)[0]

    def sync_topics(self):
        super().sync_topics()
        for k, t in self.kinds.items():
            t.setVisible(k == self.pview["sel"])
        if self.items_current >= 0:
            self.topics["item"].title = self._files[self.items_current][1]
            for b, text in zip((self.b_other, self.b_off), self.file_texts(self.pview["sel"])):
                b.setText(text)
                b.updateGeometry()


def menu_at(button, entries):
    """Menü unter einem Knopf: [(Text, Funktion, Tooltip)]."""
    m = QMenu(button)
    m.setToolTipsVisible(True)
    for text, fn, tip in entries:
        m.addAction(text, fn).setToolTip(tip)
    m.aboutToHide.connect(m.deleteLater)
    m.popup(button.mapToGlobal(QPoint(0, button.height() + 4)))

