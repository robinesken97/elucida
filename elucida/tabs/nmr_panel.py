"""NMR-Tab, zweite Ansicht („Abbildung | SI-Text“) in der neuen Oberfläche: die Abbildung genau so, wie sie in Word steht, groß auf
der Fläche, je Spektrum ein Chip, die Einstellungen in der Karte. Ausgewertet wird auf der Seite von `nmr_web`; derselbe Umschalter
führt hin und zurück. Rechnung, Zustand, Freigaben, Export und SI kommen unverändert aus `NMRTab`."""
import html as _h
import re
from collections import OrderedDict
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontMetrics, QImage, QPainter, QPixmap, QTextDocument
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGroupBox, QHBoxLayout, QLabel, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from elucida.app import canvas_theme as CANVAS
from elucida.app import panel as P
from elucida.app import panel_pages as PP
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import figtexts as FT
from elucida.tabs import base as TABS
from elucida.tabs import nmr as NMR
from elucida.tabs import nmr_temp as NT
from elucida.tabs import nmr_web as NW
from elucida.tabs import panel_move as PM
from elucida.tabs.auto_panel import ColorField as _ColorField
from elucida.tabs.file_panel import menu_at, put_number
from elucida.tabs.nmr_calc_panel import CalcTopics
from elucida.tabs.panel_tab import PanelTab

FIGURE = 4                                                    # Seite der Abbildung in `preview_stack` (0–3: `NMRTab`)
WHY = {"nmr_own_phase": "nmrw_need_phase", "nmr_own_ref": "nmrw_need_ref", "nmr_2d_uncal_held": "nsi_need_axes",
       "nmr_raw_unreadable": "nmr_raw_unreadable"}
LOOK2D = (("nsi_contours", (("nmr_2d_c_positive", "positive", None), ("nmr_2d_c_negative", "negative", None),
                            ("nmrv_st_width", None, "contour_width"))),
          ("nmr_2d_traces", (("nsi_line", "curve", "spectrum_width"),)),
          ("nmr_2d_cross", (("nsi_font", "labels", "label_size"),)))


def plain(html):
    return _h.unescape(re.sub(r"<[^>]+>", "", html))


class ColorField(_ColorField):
    """Farbfeld neben einer Zahl; mit seiner Größe teilt sich die Wertespalte richtig auf (`P.share_column`)."""

    def sizeHint(self):
        return self.minimumSize()


def canvas_ink(role):
    """Schriftfarbe auf der Fläche der Abbildung (hell oder schwarz, unabhängig vom Design): Kontrast >= 4.5."""
    return {"text": ("#1f1f1f", "#ececec"), "text2": ("#5c5c5c", "#b8b8b8"), "note": ("#8a5200", "#e6ad5c")}[role][CANVAS._dark]


class FigureArea(QWidget):
    """Eine SVG so groß wie möglich, in Gerätepixeln gezeichnet. Griffe (Struktur, Ausschnitte) lassen sich ziehen; Lagen sind
    Anteile des Bilds, oben links (0, 0)."""
    clicked = Signal(float, float)
    dropped = Signal(object, float, float)
    wheeled = Signal(object, int)
    placed = Signal()

    def __init__(self, store):
        super().__init__()
        self.store, self.margin, self.inset = store, 0, (18, 18, 10, 6)
        self.file = self.data = self.image = None
        self.size_pt, self.grips = (454.0, 312.0), []
        self._press = self._drag = self._ghost = None         # _ghost: mit der Tastatur verschoben, noch nicht gespeichert
        v = QVBoxLayout(self)
        self.lbl = QLabel("", alignment=Qt.AlignCenter, wordWrap=True)
        v.addWidget(self.lbl)
        self.setMouseTracking(True)
        self.setMinimumSize(200, 160)
        self._fine = QTimer(self, singleShot=True, interval=60)
        self._fine.timeout.connect(self._render)

    @property
    def aspect(self):
        return self.size_pt[0] / self.size_pt[1]

    def show_text(self, text):
        self.file = self.data = self.image = None
        self.grips = []
        self.lbl.setStyleSheet(f"font-size: 15px; color: {canvas_ink('text2')};")
        self.lbl.setText(text)
        self.lbl.show()
        self.update()

    def show_file(self, path):
        import pymupdf
        self.lbl.hide()
        if path != self.file or self.data is None:
            self.data = Path(path).read_bytes()               # Bytes statt Pfad: die Datei bleibt nicht gesperrt
            r = pymupdf.open(stream=self.data, filetype="svg")[0].rect
            self.file, self.size_pt = path, (max(r.width, 1.0), max(r.height, 1.0))
        self._render()

    def box(self):
        a, b, c, d = self.inset
        w, h = max(40.0, self.width() - a - c), max(40.0, self.height() - b - d)
        bw = min(w, h * self.aspect)
        bh = bw / self.aspect
        return QRectF(a + (w - bw) / 2, b + (h - bh) / 2, bw, bh)

    def rect_of(self, q):
        """Anteile (x, y, b, h) -> Rechteck in diesem Widget."""
        b = self.box()
        return QRectF(b.x() + q[0] * b.width(), b.y() + q[1] * b.height(), q[2] * b.width(), q[3] * b.height())

    def _render(self):
        if self.data is None:
            return
        px = max(40, round(self.box().width() * self.devicePixelRatioF()))
        key = (self.file, px, CANVAS._dark)
        if key not in self.store:
            import pymupdf
            page = pymupdf.open(stream=self.data, filetype="svg")[0]
            z = px / page.rect.width
            pix = page.get_pixmap(matrix=pymupdf.Matrix(z, z))
            img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888).convertToFormat(QImage.Format_RGB32)
            self.store[key] = CANVAS.dark_image(img) if CANVAS._dark else img
            while len(self.store) > 12:
                self.store.popitem(last=False)
        self.image = self.store[key]
        self.update()
        self.placed.emit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.data is not None:
            self._fine.start()                                # bis dahin das vorhandene Bild, gestreckt
            self.placed.emit()

    def paintEvent(self, _ev):
        if self.image is None:
            return
        p, b = QPainter(self), self.box()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(b, self.image)
        if self._drag is None and self._ghost is None:
            return
        _key, q, (x, y) = self._drag or self._ghost
        paper = QColor("#000000" if CANVAS._dark else "#ffffff")
        paper.setAlpha(205)
        p.fillRect(self.rect_of(q), paper)
        W, H = self.image.width(), self.image.height()
        p.drawImage(self.rect_of((x, y, q[2], q[3])), self.image, QRectF(q[0] * W, q[1] * H, q[2] * W, q[3] * H))
        p.setPen(QColor(STYLE.colors()["accent"]))
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.rect_of((x, y, q[2], q[3])))

    def show_moved(self, ghost=None):
        """Element an neuer Lage zeigen, bis die Abbildung neu gezeichnet ist: (Griff, Kasten, (x, y)) oder None."""
        self._ghost = ghost
        self.update()

    # -- Maus -----------------------------------------------------------------------------------------------------------
    def frac(self, pos):
        b = self.box()
        return (pos.x() - b.x()) / b.width(), (pos.y() - b.y()) / b.height()

    def grip_at(self, pos):
        return next(((k, q) for k, q in self.grips if self.rect_of(q).contains(QPointF(pos))), None) if self.image else None

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton and self.image is not None:
            self._press = (ev.position(), self.grip_at(ev.position()))

    def mouseMoveEvent(self, ev):
        if self._press is None:
            on = self.grip_at(ev.position()) is not None
            self.setCursor(Qt.OpenHandCursor if on else Qt.ArrowCursor)
            return
        at, grip = self._press
        d = ev.position() - at
        if grip is None or self._drag is None and max(abs(d.x()), abs(d.y())) <= PanelTab.CLICK_PX:
            return
        (key, q), b = grip, self.box()
        self._drag = (key, q, (min(max(q[0] + d.x() / b.width(), 0.0), 1 - q[2]), min(max(q[1] + d.y() / b.height(), 0.0), 1 - q[3])))
        self.setCursor(Qt.ClosedHandCursor)
        self.update()

    def mouseReleaseEvent(self, ev):
        press, drag, self._press, self._drag = self._press, self._drag, None, None
        self.update()
        if drag is not None:
            self.setCursor(Qt.OpenHandCursor)
            return self.dropped.emit(drag[0], *drag[2])
        if press is not None:
            x, y = self.frac(ev.position())
            if 0 <= x <= 1 and 0 <= y <= 1:
                self.clicked.emit(x, y)

    def wheelEvent(self, ev):
        hit, n = self.grip_at(ev.position()), ev.angleDelta().y() / 120
        if hit is None or not n:
            return super().wheelEvent(ev)
        self.wheeled.emit(hit[0], (1 if n > 0 else -1) * max(1, round(abs(n))))
        ev.accept()


class GripMover(PM.Mover):
    """Struktur und Ausschnitte der SI-Abbildung mit der Tastatur: dieselbe Bedienung wie in allen Tabs, Lagen als Anteile des
    Bilds (`FigureArea.grips`), gespeichert auf demselben Weg wie nach dem Ziehen (`element_dropped`)."""
    TIPS = ("nsi_pos_x", "nsi_pos_y", "nsi_pos_tip")
    el = None

    def grips(self):
        """{Name: (Griff, Kasten)}; ein Ausschnitt heißt „inset<Nummer>“."""
        on = self.tab.figure_area() is not None
        return {k if isinstance(k, str) else f"inset{k[1]}": (k, q) for k, q in self.tab.host.grips} if on else {}

    def keys(self):
        return list(self.grips())

    def key(self):
        return self.el if self.el in self.grips() else None

    def name(self, k):
        return T("acc_el_struct" if k == "struct" else "nsi_el_inset")

    def in_axes(self):
        return True

    def box_of(self, k):
        """Kasten eines Elements, wie er gerade zu sehen ist (oben links = 0, 0)."""
        x, y, w, h = self.grips()[k][1]
        return (self.moved[k][0], 1 - self.moved[k][1] - h, w, h) if k in self.moved else (x, y, w, h)

    def at(self, k):
        x, y, _w, h = self.box_of(k)
        return x, 1 - y - h

    def put(self, k, x, y):
        if self.moved and k not in self.moved:
            self.flush()
        key, q = self.grips()[k]
        x, y = min(max(x, 0.0), max(0.0, 1 - q[2])), min(max(y, 0.0), max(0.0, 1 - q[3]))
        self.moved = {k: (x, y)}
        self.tab.host.show_moved((key, q, (x, 1 - y - q[3])))
        self.timer.start()
        self.tab.place_mark()
        self.sync()

    def flush(self, drawing=False):
        self.timer.stop()
        moved, at = self.moved, self.grips()
        self.moved = {}
        self.tab.host.show_moved()
        for k, (x, y) in moved.items():
            if k in at:
                self.tab.element_dropped(at[k][0], x, 1 - y - at[k][1][3])
                self.sync()
                if k in self.keys():
                    self.say(k)

    def pick(self, k):
        self.el = k
        self.tab.place_mark()
        self.sync()


class SpecRow(QAbstractButton):
    """Zeile der Spektrenliste: Kern und Name, darunter der Stand; rechts „In die SI“ und Entfernen. Ein Klick zeigt es."""
    H, LOW = 48, 34                                          # mit bzw. ohne Hinweis unter dem Namen

    def __init__(self, tab, i):
        super().__init__()
        self.tab, self.i, self.d = tab, i, None
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedHeight(self.LOW)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        h = QHBoxLayout(self)
        h.setContentsMargins(8, 0, 8, 0)
        h.setSpacing(8)
        self.words = QWidget()                               # Platz des gemalten Texts (Spaltenkopf)
        self.words.setAttribute(Qt.WA_TransparentForMouseEvents)
        h.addWidget(self.words, 1)
        self.use = P.Toggle(None, T("nmrw_use"))                # der einzige Schalter dafür
        self.off = P.IconButton("trash", T("nsi_remove"), danger=True)
        h.addWidget(self.off)
        h.addWidget(self.use)
        self.use.toggled.connect(lambda on: tab.use_item(self.i, on))
        self.off.clicked.connect(lambda: tab.remove_item(self.i))
        self.clicked.connect(lambda: tab.show_item_at(self.i))

    def contextMenuEvent(self, ev):
        P.commit_field(self)
        self.tab._chip_menu(self.i, ev.globalPos())

    def show_data(self, d, current):
        self.setChecked(current)
        tab_quiet(self.use, d["use"])
        self.use.setToolTip(T("nmrw_use_tip" if d["own"] else "nsi_use_image_tip"))
        if d != self.d:
            self.d = d
            self.setToolTip(d["tip"])
            self.setAccessibleName(f"{d['plain']}, {d['state']}")
            self.note = "" if d["state"] in (T("nsi_in_si"), T("nsi_out")) else d["state"]   # das sagt schon der Schalter
            self.setFixedHeight(self.H if self.note else self.LOW)
        self.update()

    def sizeHint(self):
        return QSize(220, self.height())

    def paintEvent(self, _ev):
        if self.d is None:
            return
        c, p, d = STYLE.colors(), P._painter(self), self.d
        if self.isChecked() or self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["sel" if self.isChecked() else "hover"]))
            p.drawRoundedRect(QRectF(self.rect()), 7, 7)
        room = self.off.x() - 16
        f = QFont(self.font())
        f.setWeight(QFont.DemiBold)
        doc = QTextDocument()
        doc.setDefaultFont(f)
        doc.setDocumentMargin(0)
        used = QFontMetrics(f).horizontalAdvance(plain(d["title"])) + 10
        name = QFontMetrics(self.font()).elidedText(d["name"], Qt.ElideMiddle, max(20, room - used))
        doc.setHtml(f"<span style='color:{c['text']}'>{d['title']}</span>&nbsp; "
                    f"<span style='color:{c['text2']}; font-weight:400'>{_h.escape(name)}</span>")
        p.save()
        p.translate(8, 5 if self.note else (self.height() - doc.size().height()) / 2)
        doc.drawContents(p)
        p.restore()
        p.setPen(QColor(c["note"] if d["open"] else c["text2"]))
        p.drawText(QRectF(8, 25, room, 18), Qt.AlignVCenter, QFontMetrics(self.font()).elidedText(self.note, Qt.ElideRight, room))
        P._focus_ring(p, self, 10)


def tab_quiet(toggle, on):
    PanelTab._quiet(toggle, on)


class TextBlock(QWidget):
    """Ein Text der SI-Seite: links, was er ist, rechts „Kopieren“, darunter der Text."""

    def __init__(self, copy):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 6)
        v.setSpacing(6)
        self.head = QLabel("")
        self.head.setTextFormat(Qt.RichText)
        self.btn = P.TextButton(T("si_copy"), "copy")
        self.btn.clicked.connect(copy)
        h = QHBoxLayout()
        h.addWidget(self.head, 1)
        h.addWidget(self.btn)
        v.addLayout(h)
        self.body = STYLE.SiText()
        self.body.setMinimumWidth(120)                        # bricht mit der Karte um, statt über ihren Rand zu stehen
        v.addWidget(self.body)

    def show_data(self, head, html):
        self.head.setText(head)
        if self.body.text() != html:
            self.body.setText(html)


class NMRPanel(CalcTopics, PanelTab, NW.NMRWebTab):
    REMOVE = "nsi_remove"
    OPEN = "spectra"
    SKIP = ("axes", "curves", "texts", "font", "size")
    RAW_COLUMN = False                                        # eigener Rahmen (`_make`); ohne WebEngine bleibt die frühere Ansicht
    MORE = ("compare", "pred", "size", "raw")
    TOPIC_PAGES = {"spectra": None, "assign": ("si",), "report": ("si",), "imp": ("si",), "qnmr": ("calc",), "evans": ("calc",), "dosy": ("calc",)}
    _ready = False                                            # erst mit Webfenster und fertigem Rahmen gilt die neue Ansicht
    _tool = None                                              # inset | mark: im lebenden Spektrum aufziehen bzw. setzen
    _hit = None
    _alone = False                                            # lebende Ansicht ohne die Spuren des Vergleichs

    def __init__(self, main, state):
        NW.NMRWebTab.__init__(self, main, state)
        if self.web is None:                                  # ohne WebEngine wertet die bisherige Ansicht aus: sie bleibt
            return NW.NMRWebTab.show_front(self)
        self._make()
        self._ready = True
        self.fill_count()                                     # Kernzahl oben: das Feld entstand erst nach dem ersten Füllen
        self._enter("")
        self.show_front()
        self.sync_panel()
        self.show_topic(self.pview["open"], save=False)
        for w in (self._footer_parts[2], *(t for t in self.topics.values() if t is not self.card.topic)):
            STYLE.unpolished(w)                               # was verborgen ist, gestaltet Qt erst beim Zeigen

    # -- Aufbau ------------------------------------------------------------------------------------------------------------
    def _make(self):
        self._split = STYLE.item_at(self.old.layout(), 1).widget()
        STYLE.tidy(self)
        self.setProperty("tidied", True)                      # Karte und Leiste ordnen sich selbst
        self.topics, self._places, self._topic, self._el, self._page, self.page_figs = {}, [], None, None, "", {}
        self._mirrors, self._parts, self._fills, self._styled = {}, [], {}, set()
        self.mover = GripMover(self)
        self.btn_next.hide()
        self.btn_web.hide()
        self._cards._set_show = self.show_option              # Schalter schreiben in den Zustand, auch ohne lebende Ansicht
        self._cards.redraw = lambda: None
        self.card = P.Card(T("pan_close"))
        self.card.closed.connect(lambda: self.show_topic(None))
        self._add_tail()
        self.dock = PP.PageDock()
        self.dock.picked.connect(self._dock_picked)
        self._build_stage()
        self._item_topic()
        self._spectra_topic()
        self.dock.add_line()
        self._axes_topic()
        self._look_topic()
        self._look2d_topic()
        self._inset_topic()
        self._struct_topic()
        self._texts_topic()
        self._font_topic()
        self._add_dock("font", "font", T("pan_font_short"))
        self._size_topic()
        self._compare_topic()
        self._pred_topic()
        self._raw_topic()
        self._si_topics()
        self._calc_topics()
        self.dock.add("more", "dots", T("pan_more")).icon_only = True
        self._figure_page()
        self._calc_page()
        self._build_frame()
        self.seg_page.changed.disconnect()
        self.seg_page.changed.connect(self._seg_picked)
        self._footer_parts[2].hide()
        for i in range(self._split.count()):
            self._split.handle(i).setEnabled(False)
            self._split.handle(i).setCursor(Qt.ArrowCursor)
        self._left_parts = (None, None, self.card.scroll, None)
        self.steps.reveal = self.reveal
        self.mark = P.RegionMark(self.host)
        self.fig_stop = PM.FigureStop(self)
        STYLE.sci_widgets(self.stage)
        self._sync_timer = QTimer(self, singleShot=True, interval=0)
        self._sync_timer.timeout.connect(self.sync_panel)
        self.right_tabs.currentChanged.connect(lambda *_: self._page_shown())

    def _figure_page(self):
        """Seite mit der Abbildung und den Hinweisen darunter; Seite „SI-Text“."""
        fig = self.right_tabs.widget(0)
        STYLE.item_at(fig.layout(), 0).widget().hide()        # frühere Leiste des Vergleichs
        fig.layout().setSpacing(0)
        self.host = FigureArea(self.main.__dict__.setdefault("_nmr_stage", OrderedDict()))
        self.host.clicked.connect(self.figure_clicked_at)
        self.host.dropped.connect(self.element_dropped)
        self.host.wheeled.connect(lambda key, n: self.sp_sw.setValue(self.sp_sw.value() + n) if key == "struct" else None)
        self.host.placed.connect(self.place_mark)
        self.preview_stack.insertWidget(FIGURE, self.host)
        self.lbl_notes = QLabel("", wordWrap=True)
        self.lbl_notes.setTextFormat(Qt.RichText)
        self.lbl_notes.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        self.lbl_notes.setContentsMargins(24, 4, 24, 4)
        self.lbl_notes.linkActivated.connect(lambda h: self.ask_freq() if h == "freq" else NT.confirm(self) if h == "temp" else self.to_web())
        fig.layout().addWidget(self.lbl_notes)
        for lb in (self.lbl_cap, self.lbl_cap_raw, self.lbl_cap_2d, self.lbl_cmp_notes):
            lb.setMaximumHeight(0)
        self.empty_guide = self.preview_stack.widget(0).findChild(TABS.EmptyGuide)
        self.empty_guide.refill(panel=True)
        b = self.empty_guide.btn
        b.clicked.disconnect()
        b.setText(T("guide_add"))
        b.clicked.connect(lambda: self.add_files(b))
        self.page_si = QScrollArea()
        self.page_si.setWidgetResizable(True)
        self.page_si.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(14, 0, 14, 0)
        v.setSpacing(12)
        self.si_cards = {}
        for key, title in (("lines", "nsi_lines"), ("captions", "nsi_captions"), ("methods", "si_methods_title")):
            g = QGroupBox(T(title))
            gv = QVBoxLayout(g)
            gv.setSpacing(6)
            gv.setContentsMargins(12, 0, 12, 8)               # bündig mit dem Titel der Karte
            rows = P.RowList(lambda i, key=key: TextBlock(lambda: self.copy_text(key, i)), P.BLOCK_GAP)
            none = P.label("", "text2")
            none.setWordWrap(True)
            if key == "lines":                                # nur Ausgabe: Text und Peakliste bleiben, wie sie sind
                self.seg_digits = P.Segment(["1", T("nsi_digits_source")])
                self.seg_digits.setFixedWidth(240)
                self.seg_digits.changed.connect(lambda i: self.set_si_digits(i == 1))
                P.name_fields(T("nsi_digits"), [self.seg_digits])
                self.row_digits = P.row(P.label(T("nsi_digits"), "text2"), self.seg_digits)
                self.row_digits.setToolTip(T("nsi_digits_tip"))
                gv.addWidget(self.row_digits, 0, Qt.AlignLeft)
            gv.addWidget(rows)
            gv.addWidget(none)
            if key == "lines":
                self.lbl_missing = P.label("", "text")
                self.lbl_missing.setWordWrap(True)
                gv.addWidget(self.lbl_missing)
            self.si_cards[key] = SimpleNamespace(rows=rows, none=none, data=[])
            v.addWidget(g)
        v.addStretch(1)
        self.page_si.setWidget(body)
        self.right_tabs.addTab(self.page_si, T("tab_si_text"))

    # -- Was gezeigt wird ----------------------------------------------------------------------------------------------------
    def _kind(self, s=None):
        """own (eigenes 1D), own2d, mnova (Bild) oder None."""
        s = s or self.current()
        if s is None:
            return None
        if s.get("source") != "bruker":
            return "mnova"
        return "own" if s.get("kind", "1D") == "1D" else "own2d"

    def group(self):
        """Gezeigter Vergleich: (Spektren, Grund, warum er nicht in die SI geht) oder None."""
        s = self.current()
        for _nuc, specs, why in self.cmp_groups() if s is not None and self._line_pick is None else ():      # Evans: ein Spektrum allein
            if len(specs) >= 2 and any(m["uid"] == s["uid"] for m in specs):
                return specs, why
        return None

    def cmp(self):
        c = super().cmp()
        return dict(c, mode="single") if self._alone else c

    def live(self):
        """Lebende Ansicht statt der SI-Abbildung: beim Aufziehen und Setzen und mit Vorhersage (nur am Bildschirm)."""
        return self._kind() == "own" and (self._tool is not None or self.pred_on() and self.pred_refusal(self.current()) is None)

    def is_empty(self):
        return not any(self.st.get(k) for k in ("spectra", "raw", "mnova", "text")) and not self.calc.present() and self.page_key() != "calc"

    def evaluable(self):
        """Spektren, die sich auswerten lassen; das gezeigte zuerst."""
        own = [s for s in self.spectra() if self._kind(s) == "own2d" or self._kind(s) == "own" and s.get("proc")]
        cur = self.current()
        return sorted(own, key=lambda s: s is not cur)

    def to_web(self):
        own = self.evaluable()
        if own and own[0]["uid"] != (self.current() or {}).get("uid"):    # MNova-Bild gewählt: das erste eigene
            self.st["current"] = own[0]["uid"]
            self.main.__dict__["_nmr_front"] = "web"
            self.sync_widgets()
        if own:
            self.show_front("web")

    def show_front(self, front=None):
        if not self._ready:                                   # noch im Aufbau
            return None if self.web is not None or not hasattr(self, "front") else NW.NMRWebTab.show_front(self, front)
        if front in ("figure", "si", "calc"):
            self.right_tabs.setCurrentIndex(self._page_index("" if front == "figure" else front))
            front = "figure"
        if front:
            self.main.__dict__["_nmr_front"] = front
        on = self.web_on()
        self.front.setVisible(on)
        self.old.setVisible(not on)
        if on:
            return self.push_web()
        self.draw_figure()

    def update_preview(self, xy=None):
        if not self._ready:
            return NW.NMRWebTab.update_preview(self, xy)
        if not self.mine() or "spectra" not in self.st:       # schon ersetzt bzw. Verbindung geschlossen
            return
        on = self.web_on()
        if self.front.isVisibleTo(self) != on:
            return self.show_front()
        self.push_web() if on else self.draw_figure()

    def sync_widgets(self):
        super().sync_widgets()
        self.sync_soon()

    def view_display_changed(self, d):
        super().view_display_changed(d)
        self.sync_soon()

    def text_changed(self):
        super().text_changed()
        self.sync_soon()

    def assign_edited(self, item):
        super().assign_edited(item)
        self.sync_soon()

    def imp_toggled(self, on):
        super().imp_toggled(on)
        self.sync_soon()

    def compound_changed(self):
        super().compound_changed()
        self.sync_soon()

    def render(self, *_a, **_kw):
        """Neu zeichnen wie die anderen Tabs (`PanelTab.render` meint deren Zeichenfläche)."""
        self.update_preview()

    def text_format_changed(self):
        self.update_preview() if self._ready else super().text_format_changed()

    def draw_figure(self):
        """Abbildung und Hinweise zum gewählten Spektrum."""
        s, notes = self.current(), []
        if self.is_empty():
            self.preview_stack.setCurrentIndex(0)
            self.lbl_notes.hide()
            return self.sync_soon()
        if self.live():
            self._alone = self._tool is not None or self.group() is None
            try:
                NMR.NMRTab.update_preview(self)
            finally:
                self._alone = False
            self._dress_view()
            notes = [("text2", t) for t in (T("nsi_pred_live") if self.pred_on() else "",) if t]
            if self.lbl_cmp_notes.text():
                notes.append(("text2", self.lbl_cmp_notes.text()))
            notes += [("text2", _h.escape(t)) for t in self.cmp_why(True) if self._tool is None]
        else:
            self.preview_stack.setCurrentIndex(FIGURE)
            notes = self._show_file(s)
        links = self._kind() in ("own", "own2d") and self.figure_source(s)[1] in ("nmr_own_phase", "nmr_own_ref")
        link = f" <a href='web' style='color:{canvas_ink('text')}'>{_h.escape(T('nmrw_back'))}</a>" if links and notes else ""
        notes = [*notes, *(NT.notes(self, canvas_ink("text")) if s is not None else ())]
        self.lbl_notes.setText("<br>".join(f"<span style='color:{canvas_ink(r)}'>{t}</span>" for r, t in notes) + link)
        self.lbl_notes.setVisible(bool(notes))
        self.sync_soon()

    def _show_file(self, s):
        """SI-Abbildung zeichnen -> Hinweise [(Farbe, HTML)]."""
        if s is None:
            self.host.show_text(T("nsi_none"))
            return []
        cmp_, notes, name = self.group(), [], Path(s["file"]).name
        try:
            if cmp_ is not None:
                f, why = self.cmp_svg(cmp_[0]), cmp_[1]
                self.host.grips = []
                self.host.show_file(f)
                nuc = NMR.sup_nuclei((s.get("nuclei") or [""])[0])
                return [("note", _h.escape(T("nmr_cmp_withheld", why=T(why, nuc=nuc))))] if why else []
            if self._kind() == "mnova" and NMR.is_emf(s["file"]):
                self.host.show_text(T("nmr_emf_preview", f=name))
                return []
            self.host.show_file(self.figure_svg(s))
            src, why = self.figure_source(s)
            if why == "nmr_own_not_chosen" and src is None:
                notes.append(("text2", _h.escape(T("nsi_not_chosen"))))
            elif why:
                notes.append(("note", _h.escape(T("nsi_mnova_instead" if src else "nsi_not_in_si", why=self.why_text(why)))))
            if self._kind() == "own":
                notes += [("note", _h.escape(t)) for t in [*(self.raw_place(s).get("notes") or ()), *self.line_notes(s)]]
            if self.freq_missing(s):
                ask = f"<a href='freq' style='color:{canvas_ink('text')}'>{_h.escape(T('nsi_freq_enter'))}</a>"
                notes.append(("note", f"{_h.escape(T('nsi_freq_missing'))} {ask}"))
            notes += [("text2", _h.escape(t)) for t in self.cmp_why(True)]
            out = self.range_state(s)[2]
            if out:
                notes.append(("note", _h.escape(self.range_warning(s, out))))
        except Exception as ex:                               # Datei fehlt oder unlesbar: Grund statt Bild
            bad = [] if cmp_ is None else [x for x in cmp_[0] if self._own_ds(x) is None]
            self.host.show_text("\n".join(T("nsi_cmp_unread", name=NW.Api.name(x)) for x in bad) or T("skip_item", f=name, e=ex))
            return []
        self.host.grips = self._grips(s)
        rows = (self.hits(s) or {}).get("rows")
        if rows is not None:
            sig = (self._texts_view(), repr(rows), repr(self.st.get("text_over")))
            if sig != getattr(self, "_texts_sig", None):
                self._texts_sig = sig
                self.texts.fill(SimpleNamespace(text_rows=rows))
        return notes

    def line_notes(self, only=None):
        """Was in den NMR-Zeilen eigener Spektren mit „In die SI“ fehlt (offene Signale, fehlende Freigabe, nicht Druckbares);
        ohne `only` auch, was sich im MNova-Text nicht lesen lässt."""
        out, own = [], set()
        for s in self.spectra():
            if s.get("source") != "bruker" or not s.get("si_use") or s.get("kind", "1D") != "1D" or only not in (None, s):
                continue
            why, nuc = NMR.own_release(s), NMR.sup_nuclei((s.get("nuclei") or [""])[0])
            if why is not None:
                if only is None:                              # unter der Abbildung steht der Grund schon
                    out.append(f"{nuc}: " + T("nsi_not_in_si", why=self.why_text(why)))
                continue
            b = NMR.own_block(s, lambda g, s=s: self._nh(s, g))
            own.add(b["nucleus"])
            out += ([T("nmr_own_open", nuc=nuc, n=b["open"])] if b["open"] else []) + list(b["errs"])
        if only is None:
            out += [T(key, nuc=NMR.sup_nuclei(nuc)) for nuc, key, _ in NMR.read_nmr_text(self.st.get("text"))[1] if nuc not in own]
        return list(dict.fromkeys(out))

    def freq_missing(self, s):
        """Steht s in der SI, ohne dass seine Frequenz bekannt ist? Die Unterschrift lässt sie dann weg."""
        src = self.figure_source(s)[0]
        return src is not None and NMR.freq_missing(dict(s, source=src), self.blocks())

    def ask_freq(self):
        self.show_topic("item")
        self.ln_mhz.setFocus(Qt.OtherFocusReason)

    def cmp_why(self, figure=False):
        """Warum eingeschaltete Spuren nicht (alle) im Bild stehen -> [Texte]. In der Karte auch, was zu einem Vergleich noch
        fehlt; unter der Abbildung (`figure`) nicht, dort ist ein einzelnes Spektrum nichts Besonderes."""
        s = self.current()
        if self.cmp_mode() == "single" or self._kind(s) != "own":
            return []
        on = [x for x in self._cmp_specs() if x["uid"] in (self.cmp().get("members") or ())]
        out = [T("nsi_cmp_unread", name=NW.Api.name(x)) for x in on if self._own_ds(x) is None]
        if self.group() is None:
            alone = len(on) > 1 or on and on[0] is not s      # das gezeigte ist aus, andere sind an
            out += [T("nsi_cmp_alone", name=NW.Api.name(s))] if alone else [] if figure else [T("nsi_cmp_two")]
        return out

    @staticmethod
    def why_text(why):
        return T(WHY[why]) if why in WHY else T("nmrw_need_use") if why == "nmr_own_not_chosen" else T(why)

    # -- Lage der Elemente im Bild (Klick, Ziehen, Rahmen) -------------------------------------------------------------------
    def own_view(self, s, tmp):
        v, xy, scale = super().own_view(s, tmp)
        v.after_draw = lambda: setattr(self, "_hit", self._measure(v))      # `raw_svg` zeichnet danach genau einmal
        return v, xy, scale

    def fill_2d(self, v, s, ds, ax2, ax1):
        super().fill_2d(v, s, ds, ax2, ax1)
        if v.screen or not self._ready:
            return
        draw = v.export_svg

        def export(path, *size):
            out = draw(path, *size)
            self._hit = self._measure(v)
            return out
        v.export_svg = export

    @staticmethod
    def _measure(v):
        """Achse, Ausschnitte und Texte der gezeichneten Abbildung als Anteile des Bilds, dazu die Zeilen von „Texte“."""
        fig = v.ax.figure
        W, H, r = fig.bbox.width, fig.bbox.height, fig.canvas.get_renderer()
        part = lambda b: (b.x0 / W, 1 - b.y1 / H, b.width / W, b.height / H)                                  # noqa: E731
        two = not hasattr(v, "_inset_boxes")
        below = 0.0 if two else v._pt(15) / H
        return dict(
            axes=part(v.ax.bbox), scale=part(v.ax.xaxis.get_tightbbox(r)), rows=list(v.text_rows), two=two,
            bands=(0.0, 0.0) if two else (v._bands()[0], v._base()),
            insets=[dict(lo=v.insets[k]["lo"], hi=v.insets[k]["hi"], at=part(ia.bbox), below=below)
                    for k, ia in (() if two else v._inset_boxes)],
            texts=[(t._elu_key, part(t.get_window_extent(r))) for _role, t in FT.items(fig, v)
                   if getattr(t, "_elu_key", None) and t.get_visible()])

    def raw_svg(self, s):
        return self._seen(super().raw_svg, s)

    def raw_svg2d(self, s):
        return self._seen(super().raw_svg2d, s)

    def _seen(self, draw, s):
        """SVG zeichnen und dabei die Lagen messen; aus dem Zwischenspeicher früherer Sitzungen kommt nur die Datei."""
        self._hit = None
        f = draw(s)
        if self._hit is not None:
            self.main.extra_cache[("nmrhit", f)] = self._hit
        return f

    def hits(self, s):
        """Lagen im Bild des eigenen Spektrums oder None (MNova-Bild)."""
        if self._kind(s) not in ("own", "own2d"):
            return None
        f = self.svg_source(s)
        key = ("nmrhit", f)
        if key not in self.main.extra_cache:
            try:
                Path(f).unlink()                              # eigene Zwischendatei: gleich noch einmal gezeichnet
            except OSError:
                return None
            self.svg_source(s)
        return self.main.extra_cache.get(key)

    def struct_box(self, s):
        """Struktur samt Beschriftung im Bild (Anteile) oder None."""
        st = self.structure_asset() if s.get("struct_on", True) else None
        if st is None:
            return None
        x, y = self.struct_xy(s, st)
        w, a = self.struct_frac(s) * self.struct_scale(s), self.host.aspect
        return x, y, w, (w * NMR.struct_aspect(st) + NMR.label_height(self.label(s)) * self.label_f(s)) * a

    def _grips(self, s):
        out = [(("inset", k), (i["at"][0], i["at"][1], i["at"][2], i["at"][3] + i["below"]))
               for k, i in enumerate((self.hits(s) or {}).get("insets") or ())]
        box = self.struct_box(s)
        return ([("struct", box)] if box is not None else []) + out

    def element_dropped(self, key, x, y):
        s = self.current()
        if key == "struct":
            s.update(struct_pos="manual", struct_xy=[round(x, 4), round(y, 4)])
            return self.changed()
        h = self.hits(s)
        it, (ax, ay, aw, ah) = h["insets"][key[1]], h["axes"]
        w, hi = it["at"][2] / aw, it["at"][3] / ah
        pos = [min(max((x - ax) / aw, 0.0), max(0.0, 1 - w)),
               min(max((ay + ah - y - it["at"][3]) / ah, 0.0), max(0.0, 1 - hi)), w, hi]
        items = self.insets()
        k = self._inset_index(items, it)
        items[k]["pos"] = [float(q) for q in pos]
        self.set_insets(items)

    @staticmethod
    def _inset_index(items, hit):
        return min(range(len(items)), key=lambda k: abs(items[k]["lo"] - hit["lo"]) + abs(items[k]["hi"] - hit["hi"]))

    def figure_clicked_at(self, x, y):
        """Klick ins Bild öffnet, was das Getroffene einstellt."""
        if self.calc_click(x, y):                             # Linie für die Evans-Methode
            return
        if self.group() is not None:
            return self.show_topic("compare")
        s, inside = self.current(), lambda q: q[0] <= x <= q[0] + q[2] and q[1] <= y <= q[1] + q[3]
        grip = next((k for k, q in self.host.grips if inside(q)), None)
        if grip is not None:
            return self._open_grip(grip)
        h = self.hits(s)
        if h is None:
            return self.show_topic("item")
        key = next((k for k, q in h["texts"] if inside(q)), None)
        if key is not None:
            self.show_topic("texts")
            return self.texts.card.select(key)
        ax, ay, aw, ah = h["axes"]
        if y > ay + ah or h["two"] and x > ax + aw:
            return self.show_topic("axes")
        if h["two"]:
            return self.show_topic("look2")
        up = (ay + ah - y) / ah
        top, base = h["bands"]
        self.show_topic("look1")
        self.seg_look.set_current(1 if up > 1 - top else 2 if up < base else 0)

    def _open_grip(self, grip):
        """Karte zur Struktur bzw. zu einem Ausschnitt."""
        if grip == "struct":
            return self.show_topic("struct")
        self.show_topic("insets")
        self._el = self._inset_of(grip)
        self.sync_topics()
        self.place_mark()

    def _inset_of(self, grip):
        """Nummer des Ausschnitts im Zustand zu einem Griff im Bild."""
        return self._inset_index(self.insets(), self.hits(self.current())["insets"][grip[1]])

    # -- Tastatur in der Abbildung (`panel_move`) ------------------------------------------------------------------------------
    def figure_area(self):
        there = self._page == "" and not self.web_on() and self.preview_stack.currentIndex() == FIGURE and self.host.image is not None
        return self.host.rect() if there else None

    def figure_caption(self):
        from elucida.tabs import nmr_compare as NC
        s, grp = self.current(), self.group()
        if s is None:
            return ""
        return NC.caption_html(grp[0], self.blocks(), self.compound_name(), self.cmp()) if grp else \
            NMR.caption_html(s, self.blocks(), self.compound_name())

    def open_element(self, key):
        self._open_grip(self.mover.grips()[key][0])

    def layout_here(self):
        """Von Hand gesetzte Elemente der gezeigten Abbildung."""
        s, out = self.current(), {}
        for k, (grip, _q) in self.mover.grips().items():
            if s.get("struct_pos") == "manual" if k == "struct" else self.insets()[self._inset_of(grip)].get("pos"):
                out[k] = True
        return out

    def drop_place(self, key):
        if key == "struct":
            self.current().update(struct_pos="auto", struct_xy=None)
            return self.changed()
        items = self.insets()
        items[self._inset_of(self.mover.grips()[key][0])].pop("pos", None)
        self.set_insets(items)

    def show_topic(self, key, save=True):
        self.mover.el = None                                  # der Rahmen gehört wieder dem Thema
        super().show_topic(key, save)

    def place_mark(self):
        mark = self.__dict__.get("mark")
        if mark is None or not P.isValid(mark):
            return
        if self.fig_stop is not None:
            self.fig_stop.follow()
        q, s, key = None, self.current(), self.pview["open"]
        if self.mover.key() is not None:
            q = self.mover.box_of(self.mover.key())
        elif s is not None and self._page == "" and self.preview_stack.currentIndex() == FIGURE and self.host.image is not None \
                and self.group() is None:
            h = self.main.extra_cache.get(("nmrhit", self._source_file))
            if key == "struct":
                q = next((r for k, r in self.host.grips if k == "struct"), None)
            elif key == "insets" and self._el is not None and h and self._el < len(self.insets()):
                it = self.insets()[self._el]
                i = min(range(len(h["insets"])), key=lambda k: abs(h["insets"][k]["lo"] - it["lo"]), default=None)
                q = None if i is None else next((r for k, r in self.host.grips if k == ("inset", i)), None)
            elif key == "axes" and h and not h["two"]:
                q = h["scale"]
        if q is None:
            return mark.hide()
        r = self.host.rect_of(q)
        mark.setGeometry(QRect(round(r.x()) - 6, round(r.y()) - 4, round(r.width()) + 12, round(r.height()) + 8)
                         .intersected(self.host.rect()))
        mark.show()
        mark.raise_()

    @property
    def _source_file(self):
        """Datei des zuletzt gezeichneten eigenen Spektrums (ohne neu zu zeichnen)."""
        s = self.current()
        try:
            return self.svg_source(s) if self._kind(s) in ("own", "own2d") else None
        except (OSError, ValueError):
            return None

    # -- Lebende Ansicht (Ausschnitte aufziehen, Marken setzen, Vorhersage) -----------------------------------------------------
    def _dress_view(self):
        v = self._view
        if v is None or self.preview_stack.currentIndex() != 2:
            return
        if not getattr(v, "dressed", False):
            v.dressed = True
            v.bar.hide()
            v.btn_delete.hide()                               # entfernt wird in der Karte, dort steht jede Zeile mit Papierkorb
            v.lbl_note.setMaximumHeight(0)                    # ob ein Ausschnitt Platz hat, sagt die SI-Abbildung
            v.host.margin, v.host.inset = 0, self.host.inset
            v.host.layout().setContentsMargins(*v.host.inset)
            v.mode_changed.connect(self._mode_left)
        mode = self._tool or "pointer"
        if v.mode != mode:
            v.set_mode(mode)

    def _mode_left(self, mode):
        """Esc in der Ansicht beendet das Werkzeug wie „Fertig“."""
        if mode == "pointer" and self._tool is not None:
            QTimer.singleShot(0, self, lambda: self.set_tool(None))

    def set_tool(self, tool):
        self._tool = tool
        if tool is not None:                                  # sonst liegt die Markierung des gewählten Ausschnitts darüber
            self._el = None
        self.draw_figure()
        s = self.raw_current()
        if tool is not None and s is not None and self.preview_stack.currentIndex() == 2:
            ref = s["proc"].get("ref") or 0.0                 # Bereich der SI-Abbildung, nie die letzte Zoomstufe
            self._view.fit_highest(record=False, xlim=self.si_xlim(s, self.raw_ds(s), ref))
            self._view.canvas.setFocus()

    # -- Seiten und Umschalter --------------------------------------------------------------------------------------------------
    def own_pages(self):
        return {"si": self.page_si, "calc": self.page_calc}

    def on_figure(self):
        return self.page_key() == ""

    def page_key(self):
        cur = self.right_tabs.currentWidget()
        return next((k for k, w in self.own_pages().items() if cur is w), "")

    def _page_index(self, page):
        return self.right_tabs.indexOf(self.own_pages()[page]) if page else 0

    def page_there(self, page):
        return True

    def go_page(self, page):
        self.right_tabs.setCurrentIndex(self._page_index(page))

    def _seg_picked(self, i):
        key = self._pages[i]
        if key == "web":
            self.to_web()
            return self._sync_pages()
        self.go_page(key)
        self.draw_figure()

    PAGES = (("web", "pan_view"), ("", "tab_figure"), ("calc", "nc_page"), ("si", "tab_si_text"))

    def web_pages(self):
        """Derselbe Umschalter an derselben Stelle auch in der Auswertung."""
        return [[key or "figure", T(name)] for key, name in self.PAGES]

    def _sync_pages(self):
        none = self.is_empty()
        if none and not self.on_figure():
            return self.right_tabs.setCurrentIndex(0)
        names = {key: T(name) for key, name in self.PAGES}
        self._pages = (["web"] if self.evaluable() else []) + ["", "calc", "si"]
        self.seg_page.set_items([names[k] for k in self._pages], self._pages.index(self.page_key()))
        self.seg_page.setVisible(not none)
        self.btn_files.setVisible(not none)
        self.kpi_box.setVisible(not none)
        self.stage.set_mode(self.on_figure(), none)

    # -- Spektren als Chips ------------------------------------------------------------------------------------------------------
    def state_of(self, s):
        """Stand für die SI -> (in der SI?, noch etwas zu tun?, Text)."""
        why = self.figure_source(s)[1]
        if why is None:
            miss = self.freq_missing(s)
            return True, miss, T("nsi_in_si_freq" if miss else "nsi_in_si")
        if why == "nmr_own_not_chosen":
            return False, False, T("nsi_out")
        text = self.why_text(why)
        return False, True, text[:1].upper() + text[1:]

    def spec_rows(self):
        sp = self.spectra()
        base = [NMR.sup_nuclei("/".join(s.get("nuclei") or [])) or "?" if s.get("kind", "1D") == "1D" else s["kind"] for s in sp]
        out = []
        for s, b in zip(sp, base):
            in_si, open_, state = self.state_of(s)
            name = NW.Api.name(s)
            if s.get("source") != "bruker" and "." in name:   # Bilddatei ohne Endung
                name = name.rsplit(".", 1)[0]
            out.append(dict(uid=s["uid"], title=b, plain=b, name=name, own=s.get("source") == "bruker", use=bool(s.get("si_use")) if s.get("source") == "bruker" else not s.get("si_off"),
                            in_si=in_si, open=open_, state=state, many=base.count(b) > 1, tip=f"{b} · {name}\n{state}"))
        return out

    def item_rows(self):
        out, cur = [], self.current()
        for d in self.spec_rows():
            title = f"{d['title']} {P.elided(d['name'], 14)}" if d["many"] else d["title"]
            html = _h.escape(title)
            out.append(dict(title=PP.warned(html) if d["open"] else html, plain=title, tip=d["tip"], color="",
                            visible=d["in_si"] or cur is not None and d["uid"] == cur["uid"],
                            ref=False))
        return out, self.spectra().index(cur) if cur is not None else -1

    def chip_current(self):
        return self.items_current                             # gezeigt wird immer genau ein Spektrum

    def show_item_at(self, i):
        """Spektrum i zeigen, das offene Thema bleibt, wenn es dafür gilt."""
        self.mover.flush()                                    # gehört noch zum bisherigen Spektrum
        sp = self.spectra()
        if not 0 <= i < len(sp):
            return
        self.main.__dict__["_nmr_front"] = "figure"
        if sp[i]["uid"] != (self.current() or {}).get("uid"):
            self._tool = self._el = None
            self.st["current"], self._sel_uid = sp[i]["uid"], None
            self.sync_widgets()

    def pick_item(self, i):
        same = i == self.items_current
        self.show_item_at(i)
        self.show_topic(None if same and self.pview["open"] == "item" else "item")

    def move_item(self, src, dst):
        """Eigene Reihenfolge: gilt für Chips, Listen, Spuren des Vergleichs und die SI. Gleicht sie der üblichen, steht nichts
        im Zustand."""
        uids = [s["uid"] for s in self.spectra()]
        uids.insert(dst, uids.pop(src))
        self.set_order(uids)

    def set_order(self, uids):
        self.st.pop("order", None)
        if uids is not None and uids != [s["uid"] for s in self.spectra()]:
            self.st["order"] = uids
        self.changed()

    def use_item(self, i, on):
        """„In die SI“ für das i-te Spektrum; je Kern höchstens ein eigenes, das abgewählte wird genannt. MNova-Bilder stehen in
        der SI, bis man sie herausnimmt (`si_off`); ihre NMR-Zeile bleibt."""
        sp = self.spectra()
        if not 0 <= i < len(sp):
            return
        if sp[i].get("source") != "bruker":
            if on == (not sp[i].get("si_off")):
                return
            self.show_item_at(i)
            sp[i].pop("si_off", None) if on else sp[i].update(si_off=True)
            return self.changed()
        was = {x["uid"] for x in sp if x.get("si_use")}
        self.show_item_at(i)
        self.si_use_toggled(on)
        off = [NW.Api.name(x) for x in self.spectra() if x["uid"] in was and not x.get("si_use") and x["uid"] != sp[i]["uid"]]
        if off:
            self.tell(T("nsi_use_moved", name=", ".join(off)), links=[(T("act_undo"), self.main.undo)])

    def item_data(self, i):
        return self.spectra()[i]

    def fill_chip_menu(self, m, i):
        s = self.spectra()[i]
        if self.st.get("order"):
            m.addAction(T("nsi_order_back"), lambda: self.set_order(None))
        if s.get("mnova_doc"):
            m.addAction(T("mnova_open"), lambda: self.open_doc(s))
            m.addAction(T("mnova_reread"), lambda: self.reread_mnova(s["mnova_doc"]))
        if m.actions():
            m.addSeparator()
        m.addAction(STYLE.icon("trash"), T(self.REMOVE), lambda: self.remove_item(i))

    def open_doc(self, s):
        from elucida.app.publication_view import open_mnova
        open_mnova(self, [s["mnova_doc"]] if s.get("mnova_doc") in (self.st.get("mnova") or ()) else self.st.get("mnova") or [])

    def remove_item(self, i):
        """Spektrum mit seinen Dateien entfernen (`removal`: Meldung mit „Rückgängig“)."""
        return self.remove_data([self.spectra()[i]["uid"]])

    def add_files(self, at=None):
        menu_at(at or self.btn_files, [(T("nsi_add_bruker"), self.add_topspin, T("nmr_topspin_tip")),
                                       (T("mnova_store"), self.add_mnova, T("nmr_mnova_tip")),
                                       (T("nsi_add_image"), self.add_svg, ""),
                                       (T("nc_add"), lambda: self.calc_start("qnmr"), T("nc_add_tip"))])

    def _item_topic(self):
        t = self.topic("item", "")
        w = P.WIDE_W
        self.row_src = t.add(P.Choice(self.cmb_source, [T("nsi_src_image"), T("nsi_src_raw")]))
        self._places.append((self.cmb_source, "item"))
        t.add(P.Note(lambda: self.state_of(self.current())[2] + "." if self.current() is not None else ""))
        t.field(T("nmr_nuclei"), *self.at(P.Line.of(self.ed_nuc)), tip=self.ed_nuc.toolTip())
        t.add(P.Note(lambda: "" if (self.current() or {}).get("nuclei") else T("nmr_nuc_missing"), css=STYLE.WARN_CSS))
        t.field(T("nmr_kind"), *self.at(P.Select(self.cmb_kind, w)))
        t.field(T("nmr_temp"), *self.at(P.Entry(self.sp_temp, width=w)))
        t.add(P.Note(lambda: NT.note(self), css=STYLE.WARN_CSS))
        ok = P.TextButton(T("nmrt_confirm"), "check", tip=T("nmrt_confirm_tip"))
        ok.clicked.connect(lambda: NT.confirm(self, [self.current()]))
        self.row_temp_ok = t.line(ok)
        mhz, = self.at(P.Line.of(self.ed_freq))
        self.ln_mhz = mhz
        t.field(T("nmr_freq"), mhz, tip=self.ed_freq.toolTip())
        t.field(T("nmr_solvent"), *self.at(P.Line.of(self.ed_solv)))
        self.row_mxuse = t.field(T("nmr_mx_use"), *self.at(P.Select(self.cmb_mx, w)), tip=T("nmr_mx_use_tip"))
        self.row_nominal = self.add_switch(t, T("nmr_2d_nominal"), self.cb_2d_nominal)
        x = self.extra(t, "item")
        self.box_par = QWidget()                              # die Tabelle misst ihre Höhe selbst (`FitGrid`)
        QVBoxLayout(self.box_par).setContentsMargins(0, 0, 0, 0)
        self.box_par.layout().addWidget(self.tbl_par)
        self.tbl_par.show()
        x.add(self.box_par)
        link, te = P.TextButton(T("nmr_bruker"), tip=T("nmr_bruker_tip")), P.TextButton(T("nmr_bruker_temp"), tip=T("nmr_bruker_temp_tip"))
        link.clicked.connect(self.add_bruker)
        te.clicked.connect(self.temp_from_bruker)
        self.b_te = te
        x.line(link, te)
        # was die Auswertungsseite nicht hat (die Stellen haben beide, ein Wert), je Zeile mit der Bedingung (Rohdaten) -> zeigen
        self.h_eval = x.head(T("pan_view"))
        self.rows_eval = [
            (x.field(T("nmr_ref_target"), *self.at(P.Entry(self.sp_ref, width=w)), tip=self.sp_ref.toolTip()), lambda ds: True),
            (x.field(T("nmr_area_min"), *self.at(P.Entry(self.sp_area, width=w)), tip=self.sp_area.toolTip()),
             lambda ds: self.sp_area.isEnabled()),
            (x.field(T("nmrx_digits"), *self.at(P.Stepper(self.sp_digits)), tip=self.sp_digits.toolTip()), lambda ds: True),
            (self.add_switch(x, T("nmrx_dec_head"), self.cb_dec, self.cb_dec.toolTip()), lambda ds: bool(ds["dec"]))]
        off = P.TextButton(T(self.REMOVE), "trash")
        off.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(off)

    def _spectra_topic(self):
        t = self.topic("spectra", T("nmr_spectra"))
        self.list_spec = t.add(P.RowList(lambda i: SpecRow(self, i), 2, [("words", T("col_spec"), True), ("use", T("nmrw_use"))]))
        t.add(P.Note(lambda: "" if self.spectra() else T("nsi_none")))
        t.head("MNova")
        self.lb_docs = P.Note(lambda: self.lbl_mnova.text())
        t.add(self.lb_docs)
        t.add(P.Note(self.lbl_mnova_refused, css=STYLE.WARN_CSS))
        t.add(P.Note(self.lbl_mx_new, css=STYLE.WARN_CSS))
        t.add(P.Note(self.lbl_mx_run))
        go, again = P.TextButton(T("mnova_open"), tip=T("mnova_open_tip")), P.TextButton(T("mnova_reread"), tip=T("mnova_reread_tip"))
        go.clicked.connect(self.open_mnova)
        again.clicked.connect(lambda: self.reread_mnova())
        self.row_doc = t.line(go, again)
        new = P.TextButton(T("mnova_store"), "add", tip=T("nmr_mnova_tip"))
        new.clicked.connect(self.add_mnova)
        t.line(new)
        self._add_dock("spectra", "nmrv_peaks", T("nmr_spectra"))

    # -- Achsen und Darstellung --------------------------------------------------------------------------------------------------
    def _range_row(self, t, text, put):
        nums = [P.Number(decimals=2, step=0.5, width=82, tip=T("pan_range_tip")) for _ in "ab"]
        for n in nums:
            n.edited.connect(lambda _v: put(nums[0].value(), nums[1].value()))
        row = t.field(text, nums[0], "–", nums[1], unit="ppm")
        return nums, row

    def _back(self, t, fn):
        b = P.TextButton(T("pan_auto_again"), "reset")
        b.clicked.connect(fn)
        return t.line(b)

    def _axes_topic(self):
        t = self.topic("axes", T("pan_axes"))
        bx = self._cards._boxes
        a, b = self.box_ax1, self.box_ax2 = t.add(P.Topic()), t.add(P.Topic())
        self.n_x, _ = self._range_row(a, T("pan_range"), self.set_range_1d)
        self._places += [(w, "axes") for w in (self.cb_rng, *self.sp_rng)]
        self.b_x = self._back(a, lambda: self.set_range_1d(None, None))
        a.group(T("grp_show"))
        self.add_switch(a, T("nmrv_show_y_axis"), bx["y_axis"])
        self.add_switch(a, T("nmrv_show_grid"), bx["grid"])
        self.add_switch(a, T("nmrv_show_title"), bx["title"])
        a.field(T("nsi_axis_font"), *self.at(ColorField(bx["axis_color"]), P.Stepper(bx["axis_font_size"])))
        self.n_2d = [self._range_row(b, text, lambda _a, _b: self.set_range_2d()) for text in ("F2", "F1")]
        self.b_2d = self._back(b, lambda: self.set_range_2d(auto=True))
        b.field(T("nsi_axis_font"), *self.at(ColorField(self._c2d["axis"]), P.Stepper(self._w2d["axis_font_size"])))
        self._add_dock("axes", "axes", T("pan_axes"))

    def set_range_1d(self, a, b):
        """Bereich der Abbildung (gespeichert auf der unkalibrierten Achse wie `si_range_changed`); None = automatisch."""
        s = self.raw_current()
        if s is None:
            return
        if a is not None and abs(a - b) < 1e-6:
            self.tell(T("nsi_range_bad"), ms=6000)
            return self.sync_soon()
        ref = s["proc"].get("ref") or 0.0
        v = s.setdefault("view", {})
        v.pop("si_xlim", None)
        if a is not None:
            v["si_xlim"] = [max(a, b) - ref, min(a, b) - ref]
        self.changed()

    def set_range_2d(self, auto=False):
        s = self.current()
        v2 = s.setdefault("view2d", {})
        if auto:
            v2.pop("xlim", None)
            v2.pop("ylim", None)
            return self.changed()
        lims = [(max(n[0].value(), n[1].value()), min(n[0].value(), n[1].value())) for n, _row in self.n_2d]
        if any(hi - lo < 1e-6 for hi, lo in lims):
            self.tell(T("nsi_range_bad"), ms=6000)
            return self.sync_soon()
        v2.update(xlim=list(lims[0]), ylim=list(lims[1]))
        self.changed()

    def show_option(self, k, v):
        """Eine Einstellung der 1D-Abbildung in den Zustand (`view_opts` + diese eine). Nie über die lebende Ansicht: sie zeigt
        womöglich noch ein anderes Spektrum, dessen Ausschnitte landeten sonst in diesem."""
        s = self.raw_current()
        if self._loading or s is None or self._kind(s) != "own":
            return
        d = self.view_opts(s, s["proc"].get("ref") or 0.0)
        if d.get(k) == v:
            return
        d[k] = v
        self._cards.opts[k] = v
        self.view_display_changed(d)
        self.update_preview()

    def fill_options(self):
        from elucida.tabs.nmr_view import NMRView
        s = self.raw_current()
        if s is not None and self._kind(s) == "own":
            NMRView.set_display(self._cards, self.view_opts(s, s["proc"].get("ref") or 0.0))

    def _look_foot(self, t):
        for key, fn, icon in (("nmr_look_all", self.look_to_all, "copy"), ("nmr_look_reset", self.look_reset, "reset")):
            b = P.TextButton(T(key.replace("nmr_", "nsi_")), icon, tip=T(key + "_tip"))
            b.clicked.connect(fn)
            row = t.line(b)
            if key == "nmr_look_all":
                self._all_rows.append(row)

    def _look_topic(self):
        """1D: Spektrum, Verschiebungen, Integrale, Marken."""
        t, bx = self.topic("look1", T("nmr_raw_display")), self._cards._boxes
        self._all_rows = []
        a, b, c, d = self.parts(t, [T("nsi_line"), T("nsi_shifts"), T("nsi_integrals"), T("nmrv_st_marks")], "look1")
        self.seg_look = self._parts[-1][0]
        pair = lambda top, text, ck, nk: top.field(text, *self.at(ColorField(bx[ck]), P.Stepper(bx[nk])), tip=T("nmrv_st_" + nk))  # noqa: E731
        pair(a, T("pan_line_w"), "spectrum_color", "spectrum_width")
        a.field(T("nmrv_height"), *self.at(P.Stepper(bx["height"])), tip=T("nmrv_height_tip"))
        self.add_switch(b, T("nsi_shifts_show"), bx["peak_labels"])
        pair(b, T("nsi_font"), "peak_label_color", "peak_label_size")
        b.field(T("nmrv_digits"), *self.at(P.Select(bx["digits"])), tip=T("nmrv_digits_tip"))
        self.add_switch(b, T("nsi_solvent"), bx["solvents"])
        pair(b, T("nsi_font"), "solvent_label_color", "solvent_label_size")
        self.add_switch(b, T("nmrv_show_mult_labels_long"), bx["mult_labels"])
        self.row_ml = b.field(T("nsi_content"), *self.at(P.Select(self._cards.cmb_mult)), tip=T("nmrv_ml_tip"))
        self.add_switch(c, T("nmrv_show_int_values"), bx["int_values"])
        pair(c, T("nsi_font"), "integral_value_color", "integral_value_size")
        pair(c, T("nsi_bracket"), "integral_bracket_color", "integral_bracket_width")
        self.add_switch(c, T("nmrv_show_int_curves"), bx["int_curves"])
        self.b_mark = P.TextButton(T("nsi_mark_set"), "nmrv_mark", soft=True, tip=T("nsi_mark_tip"))
        self.b_mark.clicked.connect(lambda: self.set_tool(None if self._tool == "mark" else "mark"))
        d.line(self.b_mark)
        self.list_mark = d.add(P.RowList(self._mark_row))
        d.field(T("nsi_symbol"), *self.at(P.Select(bx["mark_symbol"])), tip=T("nmrv_mark_symbol_tip"))
        d.field(T("nsi_meaning"), *self.at(P.Line.of(self.ed_marks)), tip=T("nmr_marks_tip"))
        pair(d, T("nsi_font"), "mark_color", "mark_size")
        self._look_foot(t)
        self._add_dock("look1", "brush", T("nmr_raw_display"))

    def marks(self):
        s = self.raw_current()
        return list((s.get("ana") or {}).get("marks") or ()) if s is not None and self._kind(s) == "own" else []

    def _mark_row(self, k):
        text, off = P.label("", "text"), P.IconButton("trash", T("nsi_mark_off"), danger=True)
        off.clicked.connect(lambda: self.drop_mark(k))
        w = P.row(text, None, off)
        w.text = text
        return w

    def drop_mark(self, k):
        s, ms = self.raw_current(), self.marks()
        name = f"{ms[k].get('text') or '*'} {ms[k]['x'] + (s['proc'].get('ref') or 0.0):.2f} ppm"
        s["ana"]["marks"] = ms[:k] + ms[k + 1:]
        self.changed()
        self.tell(T("pan_removed", name=name), links=[(T("act_undo"), self.main.undo)])

    def _look2d_topic(self):
        t = self.topic("look2", T("nmr_raw_display"))
        for head, rows in LOOK2D:
            t.head(T(head))
            if head == "nmr_2d_traces":
                t.field(T("nsi_from"), *self.at(P.Select(self._w2d["traces"])), tip=T("nmr_2d_traces_tip"))
            if head == "nmr_2d_cross":
                self.add_switch(t, T("nmr_2d_labels"), self._w2d["labels"])
            for text, color, num in rows:
                t.field(T(text)[:1].upper() + T(text)[1:], *self.at(*([ColorField(self._c2d[color])] if color else []),
                                          *([P.Stepper(self._w2d[num])] if num else [])))
        self._look_foot(t)
        self._add_dock("look2", "brush", T("nmr_raw_display"))

    # -- Ausschnitte, Struktur ----------------------------------------------------------------------------------------------------
    def insets(self):
        """Ausschnitte des gezeigten Spektrums in ppm der Abbildung (Kopie)."""
        s = self.raw_current()
        return self.view_opts(s, s["proc"].get("ref") or 0.0)["insets"] if s is not None and self._kind(s) == "own" else []

    def inset_parts(self):
        """[(Nummer des Ausschnitts, Nummer des Teils, von, bis)]: ein Ausschnitt kann mehrere Bereiche haben („//“)."""
        return [(k, j, q["hi"], q["lo"]) for k, it in enumerate(self.insets())
                for j, q in enumerate(it.get("parts") or [dict(lo=it["lo"], hi=it["hi"])])]

    def _put_parts(self, items, k, parts):
        parts = sorted(parts, key=lambda q: -q["hi"])
        items[k].pop("parts", None)
        items[k].pop("ymax", None)
        items[k].update(lo=min(q["lo"] for q in parts), hi=max(q["hi"] for q in parts), **(dict(parts=parts) if len(parts) > 1 else {}))
        self.set_insets(items)

    def _inset_topic(self):
        t = self.topic("insets", T("nmr_inset_card"))
        self.list_inset = t.add(P.RowList(self._inset_row))
        t.add(P.Note(lambda: T("nsi_inset_note") if self.insets() and self._tool is None else
                     T("nsi_inset_live") if self._tool == "inset" else "" if self.insets() else T("nsi_inset_none")))
        self.b_inset = P.TextButton(T("nsi_inset_draw"), "nmrv_inset", soft=True, tip=T("nmrv_inset_tip"))
        self.b_inset.clicked.connect(lambda: self.set_tool(None if self._tool == "inset" else "inset"))
        t.line(self.b_inset)
        b = P.TextButton(T("nmr_inset_auto"), "wand", tip=T("nmr_inset_auto_tip"))
        b.clicked.connect(self.suggest_insets)
        t.line(b)
        self._places += [(w, "insets") for w in (self.btn_inset_auto, self.btn_inset_clear)]
        b = P.TextButton(T("nsi_inset_place"), "reset", tip=T("nsi_inset_place_tip"))
        b.clicked.connect(lambda: self.set_insets([{k: v for k, v in i.items() if k not in ("pos", "size")} for i in self.insets()]))
        self.row_place = t.line(b)
        self._add_dock("insets", "nmrv_inset", T("nmr_inset_card"))

    def _inset_row(self, k):
        nums = [P.Number(decimals=2, step=0.01, width=82, tip=T("nsi_inset_range")) for _ in "ab"]
        off = P.IconButton("trash", T("nsi_inset_off"), danger=True)
        off.clicked.connect(lambda: self.drop_inset(k))
        for n in nums:
            n.edited.connect(lambda _v: self.edit_inset(k))
        w = P.row(nums[0], P.label("–", "text2"), nums[1], P.label("ppm", "text2"), None, off)
        w.nums = nums
        return w

    def edit_inset(self, r):
        a, b = (n.value() for n in self.list_inset.rows[r].nums)
        rows, items = self.inset_parts(), self.insets()
        if r >= len(rows) or abs(a - b) < 1e-6:
            return self.sync_soon()
        k, j = rows[r][:2]
        parts = [dict(q) for q in items[k].get("parts") or [dict(lo=items[k]["lo"], hi=items[k]["hi"])]]
        parts[j].update(lo=min(a, b), hi=max(a, b))
        self._el = k
        self._put_parts(items, k, parts)

    def drop_inset(self, r):
        """Einen Bereich entfernen; mit dem letzten verschwindet der Ausschnitt."""
        k, j, hi, lo = self.inset_parts()[r]
        items, self._el = self.insets(), None
        parts = [q for i, q in enumerate(items[k].get("parts") or ()) if i != j]
        self._put_parts(items, k, parts) if parts else self.set_insets(items[:k] + items[k + 1:])
        self.tell(T("pan_removed", name=f"{hi:.2f} – {lo:.2f} ppm"), links=[(T("act_undo"), self.main.undo)])

    def _struct_topic(self):
        t = self.topic("struct", T("pan_struct"))
        short = {"auto": T("pan_auto"), "manual": T("nsi_by_hand")}
        self.add_switch(t, T("nsi_struct_show"), self.cb_struct)
        t.field(T("nsi_place"), *self.at(P.Select(self.cmb_spos, P.CTRL_W, short)))
        t.field(T("nmr_fig_size"), *self.at(P.Stepper(self.sp_sw)), tip=T("nsi_struct_size_tip"))
        self.add_switch(t, T("nsi_struct_no"), self.cb_lab_no, T("nmr_label_no_long"))
        self.add_switch(t, T("nmr_label_info"), self.cb_lab_info, T("nmr_label_info_long"))
        t.add(P.Note(self.lbl_struct))
        b, back = P.TextButton(T("nmr_struct_pick"), tip=T("nmr_struct_pick_tip")), P.TextButton(T("nsi_struct_back"), "reset")
        b.clicked.connect(self.pick_structure)
        back.clicked.connect(self.remove_structure)
        self.b_struct_back = back
        t.line(b)
        self.row_struct_back = t.line(back)
        t.add(P.Note(lambda: T("nsi_struct_drag") if self.structure_path() and self.cb_struct.isChecked() else ""))
        self._add_dock("struct", "molecule", T("pan_struct"))

    # -- Texte, Größe, Vergleich, Vorhersage, Rohdaten -----------------------------------------------------------------------------
    def _texts_view(self):
        if not self._ready:
            return super()._texts_view()
        return "2d" if self._kind() == "own2d" else "1d"

    def _texts_redraw(self):
        self._texts_sig = None
        self.update_preview()

    def _texts_topic(self):
        t, body = self.topic("texts", T("pan_texts_short")), QWidget()
        x = self.texts
        x.card = self._text_list(TABS.LabelCard(body, x.get, lambda over: (x.set(over), self.sync_soon()), lambda _w: None,
                                                get_view=x.view))
        t.add(body)
        self.mover.build(t)
        self._add_dock("texts", "letter", T("pan_texts_short"))

    def _size_topic(self):
        t = self.topic("size", T("nmr_fig_size"))
        for text, sp in zip(("pan_width", "pan_height"), self.row_size.sp):
            t.field(T(text), *self.at(P.Stepper(sp)))
        t.add(P.Note(lambda: T("nsi_size_note")))

    def _compare_topic(self):
        from elucida.tabs import nmr_compare as NC
        t = self.topic("compare", T("nsi_compare"))
        self.seg_cmp = t.add(P.Segment([T("nmr_cmp_" + k) for k in NC.MODES]))
        self.seg_cmp.changed.connect(lambda i: self.set_cmp_mode(NC.MODES[i]))
        t.add(P.Note(lambda: T("nmr_cmp_need_own") if self._kind() != "own" else ""))
        self.box_cmp = c = t.add(P.Topic())
        self.list_cmp = c.add(P.RowList(self._cmp_row, heads=[("name", T("col_spec"), True), ("ed", T("col_label"))]))
        c.add(P.Note(lambda: "\n".join(self.cmp_why())))
        self.row_off, = [c.field(T("nmr_cmp_offset"), *self.at(P.Stepper(self.sp_cmp_off)), tip=T("nmr_cmp_offset_tip"))]
        c.group(T("grp_in_si"))
        c.below(T("nmr_cmp_caption_long"), self.at(P.Line.of(self.ed_cmp_cap, P.CARD_W - 2 * P.CARD_PAD))[0])
        c.below(T("nmr_cmp_heading"), self.at(P.Line.of(self.ed_cmp_head, P.CARD_W - 2 * P.CARD_PAD))[0], tip=T("nmr_cmp_heading_tip"))
        c.add(P.Note(lambda: T("nsi_cmp_note")))

    def _own_1d(self):
        from elucida.tabs import nmr_compare as NC
        return [s for s in self.spectra() if NC.own_1d(s)]

    def _cmp_row(self, k):
        on, name = P.Toggle(None, ""), P.label("", "text")
        ed = P.Line.on(lambda: self._cmp_label(k), lambda text: self.set_cmp_label(k, text), P.WIDE_W - P.SWITCH_W - 8)
        ed.setToolTip(T("nmr_cmp_label_tip"))
        ed.setAccessibleName(T("nmr_cmp_label"))
        on.toggled.connect(lambda v: self.set_member(k, v))
        w = P.row(name, None, ed, on)
        w.on, w.name, w.ed = on, name, ed
        return w

    def _cmp_specs(self):
        """Zeilen der Karte: eigene 1D-Spektren vom Kern des gezeigten."""
        from elucida.tabs import nmr_compare as NC
        return NC.same_nucleus(self.spectra(), self.current())

    def _cmp_label(self, k):
        sp = self._cmp_specs()
        return (self.cmp().get("labels") or {}).get(sp[k]["uid"], "") if k < len(sp) else ""

    def set_cmp_label(self, k, text):
        from elucida.tabs import nmr_compare as NC
        lab, uid = NC.state(self.st)["labels"], self._cmp_specs()[k]["uid"]
        lab.pop(uid, None)
        if text.strip():
            lab[uid] = text.strip()
        self.changed()

    def set_member(self, k, on):
        from elucida.tabs import nmr_compare as NC
        m, uid = NC.state(self.st)["members"], self._cmp_specs()[k]["uid"]
        if on != (uid in m):
            m.append(uid) if on else m.remove(uid)
            self._raw_s = None
            self.changed()

    def set_cmp_mode(self, k):
        self._tool = None
        super().set_cmp_mode(k)

    def _pred_topic(self):
        t = self.topic("pred", T("nmr_pred"))
        self.sw_pred, = self.at(P.Toggle(self.cb_pred, T("nmr_pred")))
        t.field(T("nsi_pred_show"), self.sw_pred)
        t.add(P.Note(lambda: self.pred_refusal(self.current()) or T("nsi_pred_note")))

    def pred_toggled(self, on):
        super().pred_toggled(on)
        self.sync_soon()

    def _raw_topic(self):
        t = self.topic("raw", T("nmr_raw"))
        self.list_raw = t.add(P.RowList(self._raw_row))
        self._places.append((self.tbl_raw, "raw"))
        t.add(P.Note(self.lbl_raw_why, css=STYLE.WARN_CSS))
        t.add(P.Note(lambda: T("nsi_raw_note")))

    def _raw_row(self, k):
        name, show, go, off = P.NameLabel(), P.IconButton("nmrv_peaks", T("nmr_raw_show")), \
            P.IconButton("open", T("nsi_raw_open")), P.IconButton("trash", T("nsi_raw_off"), danger=True)
        show.clicked.connect(lambda: self.raw_do(k, self.show_raw_row))
        go.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.raw_rows()[k][4])))
        off.clicked.connect(lambda: self.drop_raw(k))
        w = P.row(name, None, show, go, off, spacing=2)
        w.name, w.show_it = name, show
        return w

    def raw_do(self, k, fn):
        self.tbl_raw.selectRow(k)
        self.main.__dict__["_nmr_front"] = "figure"
        fn()

    def drop_raw(self, k):
        self.raw_do(k, self.remove_raw)

    # -- Seite „SI-Text“ -------------------------------------------------------------------------------------------------------------
    def _si_topics(self):
        t = self.topic("assign", T("nmr_assign"))
        self.list_sig = t.add(P.RowList(self._sig_row, heads=[("text", T("col_signal"), True), ("ed", T("nmr_assign"))]))
        self._places.append((self.tbl_sig, "assign"))
        t.add(P.Note(lambda: T("nsi_assign_note") if self.tbl_sig.rowCount() else T("nsi_assign_none")))
        self._add_dock("assign", "tag", T("nmr_assign"))
        t = self.topic("report", T("nsi_report"))
        t.add(P.Note(lambda: T("nsi_report_note")))
        self.ed_text.setMinimumHeight(170)
        self.ed_text.setMaximumHeight(260)
        t.add(self.ed_text)
        self._places.append((self.ed_text, "report"))
        t.add(P.Note(self.lbl_mx))
        yes, no = P.TextButton(T("nmr_mx_adopt"), "check", soft=True), P.TextButton(T("nmr_mx_keep"))
        yes.clicked.connect(self.mx_adopt)
        no.clicked.connect(self.mx_keep)
        self.row_adopt = t.line(yes, no)
        b = P.TextButton(T("nmr_peaks"), "nmrv_peaks", tip=T("nmr_peaks_tip"))
        b.clicked.connect(self.peaks_from_svg)
        self.row_peaks = t.line(b)
        self._add_dock("report", "letter", T("nsi_report"))
        t = self.topic("imp", T("nmr_imp_chip"))
        self.add_switch(t, T("nsi_imp_check"), self.cb_imp, T("nmr_imp_chip_long"))
        self.list_imp = t.add(P.RowList(self._imp_row, heads=[("text", T("col_signal"), True), ("ok", T("col_checked"))]))
        self._places.append((self.tbl_imp, "imp"))
        t.add(P.Note(lambda: self.lbl_imp.text() if self.cb_imp.isChecked() else ""))
        t.add(P.Note(lambda: (T("nsi_imp_note") if self.tbl_imp.rowCount() else T("nsi_imp_none")) if self.cb_imp.isChecked() else ""))
        self._add_dock("imp", "flask", T("nmr_imp_chip"))

    def _sig_row(self, r):
        text = QLabel("")
        text.setTextFormat(Qt.RichText)
        ed = P.Line.on(lambda: self._cell(self.tbl_sig, r, 5), lambda v: self.tbl_sig.item(r, 5).setText(v))
        ed.setToolTip(T("nmr_assign_tip"))
        w = P.row(text, None, ed)
        w.text, w.ed = text, ed
        return w

    @staticmethod
    def _cell(t, r, c):
        it = t.item(r, c)
        return it.text() if it is not None else ""

    def _imp_row(self, r):
        text, ok = QLabel("", wordWrap=True), P.Toggle(None, T("nsi_imp_ok"))
        ok.setToolTip(T("nsi_imp_ok_tip"))
        ok.toggled.connect(lambda on: self.set_imp(r, on))
        w = P.row(text, None, ok)
        w.layout().setStretch(0, 1)
        w.text, w.ok = text, ok
        return w

    def imp_key(self, r):
        return "|".join(self._cell(self.tbl_imp, r, c) for c in (0, 1, 3))

    def set_imp(self, r, on):
        """Treffer von Hand geprüft: nur ein Vermerk an der Liste, nie im Druck."""
        key, had = self.imp_key(r), list(self.st.get("imp_ok") or ())
        self.st["imp_ok"] = [k for k in had if k != key] + ([key] if on else [])
        if not self.st["imp_ok"]:
            self.st.pop("imp_ok")
        self.main.push_undo()
        self.sync_soon()

    def imp_open(self):
        """Treffer (nicht nur „möglich“), die noch niemand geprüft hat."""
        ok = set(self.st.get("imp_ok") or ())
        maybe = T("nmr_imp_possible", name="").strip()
        return [r for r in range(self.tbl_imp.rowCount()) if self.imp_key(r) not in ok and maybe not in self._cell(self.tbl_imp, r, 3)]

    def captions(self):
        """[(Überschrift, HTML)] der Unterschriften aller Abbildungen, die in die SI gehen."""
        from elucida.tabs import nmr_compare as NC
        bl, name, out = self.blocks(), self.compound_name(), []
        for s, d in zip(self.spectra(), self.spec_rows()):
            src = self.figure_source(s)[0]
            if src is not None:
                out.append((f"{d['title']} {d['name']}" if d["many"] else d["title"], "<b>Figure Sn</b>: " + NMR.caption_html(dict(s, source=src), bl, name)))
        for nuc, specs, why in self.cmp_groups():
            if why is None:
                out.append((f"{T('nsi_compare')} {NMR.sup_nuclei(nuc)}", "<b>Figure Sn</b>: " + NC.caption_html(specs, bl, name, self.cmp())))
        return out

    def _sync_si(self):
        """Texte der Seite „SI-Text“."""
        counts, bl = {}, self.blocks()
        self.seg_digits.set_current(int(self.si_digits() is None), tell=False)
        self.row_digits.setVisible(any(b["nucleus"] != "1H" and b["signals"] and b.get("source") != "own" for b in bl))
        for ok, row in NMR.count_check(bl, (getattr(self.main, "compound", None) or {}).get("formula")):
            counts[row[0]] = (ok, f"{row[1]} / {row[2]} · {row[3].lstrip('✓⚠ ')}")
        c, lines = STYLE.colors(), []
        for nuc, (text, html) in self.nmr_lines_by_nucleus():
            sup = NMR.sup_nuclei(nuc)
            ok, n = counts.get(sup, (True, ""))
            head = f"<b>{sup}</b>&nbsp;&nbsp;<span style='color:{c['text2'] if ok else c['note']}'>{_h.escape(n)}</span>"
            lines.append((head, html, text))
        try:
            meth = self.methods_text()
        except (OSError, ValueError) as ex:
            meth = ""
            self.main.log_signal.emit(f"  {ex}")
        caps = [(f"<b>{_h.escape(h)}</b>", x, plain(x)) for h, x in self.captions()]
        data = dict(lines=lines, captions=caps, methods=[("", meth, meth)] if meth else [])
        none = dict(lines=T("nsi_lines_none"), captions=T("si_caption_empty"), methods=T("nsi_methods_none"))
        missing = self.line_notes()
        self.lbl_missing.setStyleSheet(f"color: {STYLE.colors()['note']};")
        self.lbl_missing.setText("\n".join(missing))
        self.lbl_missing.setVisible(bool(missing))
        for key, card in self.si_cards.items():
            card.data = data[key]
            for w, (head, html, _text) in zip(card.rows.set_count(len(card.data)), card.data):
                w.body.methods = key == "methods"
                w.show_data(head, html)
            card.none.setText("" if card.data else none[key])
            card.none.setVisible(not card.data)

    def copy_text(self, key, i):
        from elucida.si import lines as SI
        from elucida.tabs.ir_ea import copy_rich
        _head, html, text = self.si_cards[key].data[i]
        copy_rich(self.si_cards[key].rows.rows[i].body.text() if key == "methods" else text,
                  SI.methods_html(html) if key == "methods" else html)
        self.tell(T("nsi_copied"), ms=3000)

    # -- Abgleich ----------------------------------------------------------------------------------------------------------------------
    def topic_has(self, key):
        k, cmp_ = self._kind(), self.group() is not None
        own = k in ("own", "own2d")
        return {"axes": own, "look1": k == "own", "look2": k == "own2d", "insets": k == "own" and not cmp_,
                "struct": k is not None and not cmp_, "texts": own, "font": own, "size": own and not cmp_,
                "compare": bool(self._own_1d()), "pred": bool(self._own_1d()),
                "raw": bool(self.st.get("raw") or self.st.get("mnova"))}.get(key, True)

    def fill_count(self):
        box, self.kpi_box = self.kpi_box, None                # Kacheln setzt dieser Tab mit Warnfarbe selbst
        try:
            super().fill_count()
        finally:
            self.kpi_box = box
        t, items = self.tbl_count, []
        for r in range(min(2, t.rowCount())):
            note = self._cell(t, r, 3)
            n, unit = (self._cell(t, r, 1).split() + ["", ""])[:2]
            if self._cell(t, r, 0) == "¹H" and unit != "H":   # Signale ohne H-Zahl sind keine Zahl der H
                n = "?"
            items.append((self._cell(t, r, 0), f"{n}/{self._cell(t, r, 2)}", note.startswith("⚠"), note))
        if isinstance(box, P.Kpis):
            box.show_items([i[:3] for i in items])
            for lb, i in zip(box.labels, items):
                lb.setToolTip(i[3].lstrip("✓⚠ "))
        else:
            box.show_items([i[:2] for i in items])

    def sync_panel(self):
        if not self._ready or not self.mine() or "spectra" not in self.st:
            return
        if self.web_on():                                     # verborgen: gleicht sich beim Zeigen ab
            return
        self.fill_options()
        self.fill_mx_run()
        s = self.current()
        if s is not None:
            self.topics["item"].title = P.elided(self.item_rows()[0][self.spectra().index(s)]["plain"], 30)
        super().sync_panel()

    def _own_ds(self, s):
        """Rohdaten des Spektrums, None wenn sie fehlen oder unlesbar sind (der Grund steht im Bild)."""
        try:
            return self.raw_ds(s)
        except (OSError, ValueError):
            return None

    def sync_topics(self):
        s, kind, rows = self.current(), self._kind(), self.spec_rows()
        self.sync_calc()
        for w, d in zip(self.list_spec.set_count(len(rows), [d["uid"] for d in rows]), rows):
            w.show_data(d, s is not None and d["uid"] == s["uid"])
        if s is not None:
            self.ln_mhz.setPlaceholderText(T("nsi_freq_ph" if NMR.freq_missing(s, self.blocks()) else "pan_auto"))
        docs = bool(self.st.get("mnova"))
        self.row_doc.setVisible(docs)
        both = s is not None and bool(s.get("bruker")) and Path(s["file"]).is_file()
        self.row_src.setVisible(both)
        mx = (s or {}).get("mx") or {}
        self.row_mxuse.setVisible(bool(mx.get("mult")) and not self.cmb_mx.isHidden() and s.get("kind", "1D") == "1D"
                                  and (s.get("nuclei") or [""])[0] != "1H")
        self.row_nominal.setVisible(kind == "own2d")
        ds = self._own_ds(s) if kind == "own" and s.get("proc") else None
        self.h_eval.setVisible(ds is not None)
        for r, on in self.rows_eval:
            r.setVisible(ds is not None and on(ds))
        self.box_par.setVisible(self.tbl_par.rowCount() > 0)
        self.tbl_par.setMinimumWidth(0)                       # gilt für die Spalte der bisherigen Ansicht, die Karte ist schmaler
        self.b_te.setVisible(bool(((s or {}).get("params") or {}).get("te")))
        self.row_temp_ok.setVisible(NT.assumed(s))
        self._sync_axes(s, kind)
        many = sum(x.get("source") == "bruker" for x in self.st["spectra"]) > 1
        for r in self._all_rows:
            r.setVisible(many)
        self.row_ml.setEnabled(self._cards._boxes["mult_labels"].isChecked())
        parts = self.inset_parts()
        for w, (_k, _j, hi, lo) in zip(self.list_inset.set_count(len(parts), [q[:2] for q in parts]), parts):
            put_number(w.nums[0], hi)
            put_number(w.nums[1], lo)
        self.row_place.setVisible(any(i.get("pos") for i in self.insets()))
        for b, tool, text in ((self.b_inset, "inset", "nsi_inset_draw"), (self.b_mark, "mark", "nsi_mark_set")):
            b.setText(T("nsi_done" if self._tool == tool else text))
            b.updateGeometry()
        ms, ref = self.marks(), ((s or {}).get("proc") or {}).get("ref") or 0.0
        for w, m in zip(self.list_mark.set_count(len(ms)), ms):
            w.text.setText(f"{m.get('text') or '*'}   {m['x'] + ref:.2f} ppm")
        mine, comp = self.st.get("structure"), (getattr(self.main, "compound", None) or {}).get("structure")
        self.row_struct_back.setVisible(bool(mine) and (not comp or Path(mine) != Path(comp)))
        self.b_struct_back.setText(T("nsi_struct_back" if comp else self.REMOVE))
        self._sync_compare(s, kind)
        self.sw_pred.setEnabled(self.cb_pred.isEnabled())
        raws = self.raw_rows()
        for w, r in zip(self.list_raw.set_count(len(raws), [r[4] for r in raws]), raws):
            w.name.setText(f"{NMR.sup_nuclei(r[0])} · {r[1]}")
            w.name.setToolTip("\n".join(x for x in (r[1], r[2], r[3]) if x))
            w.show_it.setVisible(r[0] != "MNova")
        if self._page == "si":
            self._sync_si()
        n = self.tbl_sig.rowCount()
        for r, w in enumerate(self.list_sig.set_count(n, [self.tbl_sig.item(r, 5).data(Qt.UserRole) for r in range(n)])):
            cell = [self._cell(self.tbl_sig, r, c) for c in range(3)]
            w.text.setText(f"{cell[0]}&nbsp; <b>{_h.escape(cell[1])}</b>&nbsp; {_h.escape(cell[2])}")
            w.ed.pull()
        self.row_adopt.setVisible(bool(self.st.get("mx_pending")))
        self.row_peaks.setVisible(kind == "mnova" and s.get("kind", "1D") == "1D" and (s.get("nuclei") or [""])[0] not in ("", "1H"))
        open_, c = self.imp_open(), STYLE.colors()
        for r, w in enumerate(self.list_imp.set_count(self.tbl_imp.rowCount())):
            cell = [self._cell(self.tbl_imp, r, k) for k in range(4)]
            w.text.setText(f"<span style='color:{c['text']}'>{cell[0]} {_h.escape(cell[1])}</span> "
                           f"<span style='color:{c['note'] if r in open_ else c['text2']}'>{_h.escape(cell[3])} ({_h.escape(cell[2])})</span>")
            self._quiet(w.ok, self.imp_key(r) in (self.st.get("imp_ok") or ()))

    def _sync_axes(self, s, kind):
        self.box_ax1.setVisible(kind == "own")
        self.box_ax2.setVisible(kind == "own2d")
        try:
            if kind == "own" and s.get("proc"):
                own = bool((s.get("view") or {}).get("si_xlim"))
                for n, v in zip(self.n_x, self.si_xlim(s, self.raw_ds(s), s["proc"].get("ref") or 0.0)):
                    put_number(n, v, own)
                self.b_x.setVisible(own)
            elif kind == "own2d":
                ds = self.raw_2d_ds(s)
                ax2, ax1, _ = self.axes_2d(s, ds)
                v2 = s.get("view2d") or {}
                own = bool(v2.get("xlim") and v2.get("ylim"))
                for (nums, row), lim, nuc, f in zip(self.n_2d, self.range_2d(s, ds, ax2, ax1), (ds["nuc2"], ds["nuc1"]), ("F2", "F1")):
                    row.label.setText(f"{NMR.sup_nuclei(nuc)} ({f})")
                    for n, v in zip(nums, lim):
                        put_number(n, v, own)
                self.b_2d.setVisible(own)
        except (OSError, ValueError):                         # Rohdaten verschwunden: Grund steht auf der Fläche
            pass

    def _sync_compare(self, s, kind):
        from elucida.tabs import nmr_compare as NC
        mode, sp = self.cmp_mode(), self._cmp_specs()
        self.seg_cmp.set_current(NC.MODES.index(mode), tell=False)
        self.seg_cmp.setEnabled(kind == "own")
        self.box_cmp.setVisible(mode != "single")
        self.row_off.setVisible(mode == "stack")
        titles = {d["uid"]: f"{d['title']} {P.elided(d['name'], 10)}" for d in self.spec_rows()}
        c = self.cmp()
        for w, x in zip(self.list_cmp.set_count(len(sp), [x["uid"] for x in sp]), sp):
            self._quiet(w.on, x["uid"] in (c.get("members") or ()))
            w.on.setAccessibleName(titles[x["uid"]])
            w.name.setText(titles[x["uid"]])
            w.name.setToolTip(NW.Api.name(x))
            w.ed.setPlaceholderText(NC.label_of(x, sp, dict(c, labels={})))
            w.ed.pull()

    def _more_menu(self):
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        m.setToolTipsVisible(True)
        for key in self._more_topics():
            m.addAction(self.topics[key].title, lambda key=key: self.show_topic(key))
        m.addSeparator()
        m.addAction(STYLE.icon("trash"), T("btn_clear_tab"),
                    lambda: self.main.clear_tab(self.main.tab_key_of(self))).setToolTip(T("btn_clear_tab_tip"))
        return m

    # -- Export (`exporting.NmrSource`) -----------------------------------------------------------------------------------------------------
    def text_shown(self):
        """Steht gerade die Seite „SI-Text“ da? Dann exportiert „Diese Ansicht“ ihren Text."""
        return not self.web_on() and self._page == "si"

    def si_texts(self):
        """Texte der Seite „SI-Text“ als HTML, in ihrer Reihenfolge."""
        from elucida.si import lines as SI
        meth = self.methods_text()
        return [h for _, h in self.nmr_lines()] + [h for _, h in self.captions()] + ([SI.methods_html(meth)] if meth else [])
