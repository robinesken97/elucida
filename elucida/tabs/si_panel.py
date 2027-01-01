"""Seite „SI-Aufbau“ (neue Oberfläche): links die Liste der Kapitel und Elemente, in der Mitte die Vorschau der Seiten,
rechts die Einstellungen der gewählten Zeile, ohne Wahl die des ganzen Dokuments. Dieselbe Seite für eine Verbindung (Tab „Export“) und für
das ganze Projekt (Projektseite, Reiter „Export“); woher Dokument und Elemente kommen, weiß die Quelle: `CompoundSource` hier,
`app/si_whole.WholeSource` für das Projekt.

Wer nichts ändert, exportiert den üblichen Aufbau; erst die erste Änderung legt ein Dokument an (`app/si_doc.py`). Jede Änderung ist ein
Rückgängig-Schritt. Rückgängig baut den Tab neu auf, deshalb merkt sich das Fenster die Ansicht (`_si_view`). Zeigen baut keinen Tab und
schreibt nichts; echte Abbildungen und sichere Nummern gibt es nach „Vorschau vervollständigen“ oder einem Export mit eigenem Aufbau."""
import html
from dataclasses import dataclass, field

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QApplication, QCheckBox, QDoubleSpinBox, QHBoxLayout, QMenu, QVBoxLayout, QWidget

from elucida.app import outputs as C
from elucida.app import panel as P
from elucida.app import si_doc as SIDOC
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.app.si_list import Line, SiList
from elucida.app.si_preview import Ctx, Preview, fill, labels_of, numbers, pictures
from elucida.si import document as D
from elucida.si import flow as FLOW
from elucida.si import items as ITEMS
from elucida.tabs import base as TABS

FULL = P.CARD_W - 2 * P.CARD_PAD


# -- Bausteine ---------------------------------------------------------------------------------------------------------------------------
class RichField(QWidget):
    """Formatfeld (fett, kursiv, tief, hoch, Sonderzeichen) wie bei Achsentiteln und Vorschrift. `typed` beim Schreiben (Vorschau),
    `done` beim Verlassen, wenn sich etwas geändert hat."""
    typed, done = Signal(str), Signal(str)

    def __init__(self, lines, name, auto=""):
        from elucida.tabs import synthesis as SYN
        super().__init__()
        self._html, self._qt, self._loaded, self._src = SYN.doc_html, SYN.simple_to_qt, "", None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        self.ed = TABS._label_edit(self.commit)
        self.ed.setAccessibleName(name)
        opt = self.ed.document().defaultTextOption()
        opt.setAlignment(Qt.AlignLeft)                     # schmales Feld: Blocksatz risse Lücken
        self.ed.document().setDefaultTextOption(opt)
        STYLE.grow(self.ed, lines * self.ed.fontMetrics().lineSpacing() + 20)
        v.addWidget(self.ed)
        h = QHBoxLayout()
        h.setSpacing(6)
        for b in SYN.format_buttons(self.ed) + [SYN.symbol_button(self.ed)]:
            b.setFixedSize(34, 28)
            b.setStyleSheet("QPushButton { padding: 0; min-height: 26px; max-height: 26px; }")
            h.addWidget(b)
        h.addStretch(1)
        self.b_auto = P.TextButton(auto, "reset") if auto else None
        if auto:
            h.addWidget(self.b_auto)
        v.addLayout(h)
        self._live = QTimer(self, singleShot=True, interval=350, timeout=self._typed)
        self.ed.textChanged.connect(self._live.start)

    def value(self):
        return self._html(self.ed)

    def load(self, text, hint=""):
        """Gespeicherten Text zeigen; ein Feld, in dem gerade geschrieben wird, bleibt."""
        if self.ed.hasFocus() and self.value() != self._loaded:
            return
        self.ed.setPlaceholderText(hint)
        if text == self._src and self.value() == self._loaded:
            return                                         # nichts Neues: Cursor und Auswahl bleiben
        self._src = text
        self.ed.blockSignals(True)
        self.ed.setHtml(self._qt(text or ""))
        self.ed.blockSignals(False)
        self._live.stop()
        self._loaded = self.value()

    def _typed(self):
        self.typed.emit(self.value())

    def commit(self):
        self._live.stop()
        val = self.value()
        if val != self._loaded:
            self._loaded = self._src = val
            self.done.emit(val)


class SideCard(P.Card):
    """Karte der rechten Spalte: Titel und ein Thema, ohne Schließen."""

    def __init__(self, topic):
        super().__init__("")
        self.close_.hide()
        self.title.setWordWrap(True)
        self.add(topic)
        self.show_topic(topic)


class _Sheet(QWidget):
    """Fläche der Liste: so breit wie gewünscht, in einem schmalen Fenster schmaler (feste Breite hielte das Fenster breit)."""
    want = 320

    def sizeHint(self):
        return QSize(self.want, super().sizeHint().height())

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), P._painter(self)
        p.setPen(QPen(QColor(c["border"]), 1))
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(self.rect().toRectF().adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)


def check(text, slot):
    cb = QCheckBox(text)
    cb.setCursor(Qt.PointingHandCursor)
    cb.setMinimumHeight(24)
    cb.clicked.connect(lambda _on: slot())
    return cb


def tell(cb, on):
    cb.blockSignals(True)
    cb.setChecked(on)
    cb.blockSignals(False)


# -- Karten der rechten Spalte -----------------------------------------------------------------------------------------------------------------
class RowTopic(P.Topic):
    """Gemeinsames einer gewählten Zeile: Häkchen, Kapitel, Hinweis zum Stand."""

    def __init__(self, page):
        super().__init__("")
        self.page, self.row, self.ch = page, None, None
        self.note = P.label("", "text2")
        self.note.setWordWrap(True)
        self.add(self.note)
        self.cb = self.add(check(T("si_in"), lambda: page.toggle(self.row.id)))

    def chapter_field(self):
        self.sel = P.Select(None, P.WIDE_W)
        self.sel.picked.connect(lambda key: self.page.to_chapter(self.row.id, key))
        self.r_sel = self.field(T("si_chapter"), self.sel)

    def show_row(self, ch, row):
        self.ch, self.row, self.title = ch, row, P.plain(row.title)
        tell(self.cb, row.on)
        locked = self.page.src.locked(row)
        self.cb.setEnabled(not locked)
        self.cb.setToolTip(T("si_locked") if locked else "")
        self.sel.set_items([(self.page.chapter_name(c), c.key) for c in self.page.chapters])
        self.sel.show_data(ch.key)
        self.sel.setToolTip(self.sel.currentText())


class ItemTopic(RowTopic):
    def __init__(self, page):
        super().__init__(page)
        self.chapter_field()
        sp = QDoubleSpinBox(decimals=1, minimum=0.0, maximum=D.WIDTH_RANGE[1], singleStep=0.5)
        sp.setSpecialValueText(T("auto"))
        sp.setSuffix(" cm")
        sp.setParent(self)
        sp.hide()
        sp.valueChanged.connect(self._width)
        self.width_ = P.Entry(sp, T("auto"))
        self.r_width = self.field(T("si_width"), self.width_, tip=T("si_width_tip"))
        self.per = P.Select(None, P.WIDE_W)
        self.per.set_items([(T("si_per_auto"), None), ("1", 1), ("3", 3), ("4", 4)])
        self.per.picked.connect(lambda n: self.page.set(self.row.id, per_page=n))
        self.r_per = self.field(T("si_per_page"), self.per, tip=T("si_per_tip"))
        self.cap = RichField(5, T("si_caption"), T("pan_auto"))
        self.cap.typed.connect(lambda h: self.page.trial(self.row.id, caption=h or None))
        self.cap.done.connect(self._caption)
        self.cap.b_auto.clicked.connect(lambda: (self.cap.ed.clearFocus(), self.page.set(self.row.id, caption=None)))
        self.r_cap = self.below(T("si_caption"), self.cap)
        self.b_tab = P.TextButton("", "open")
        self.b_tab.clicked.connect(lambda: self.page.src.open(self.row.id))
        self.b_del = P.TextButton(T("si_row_del"), "trash")
        self.b_del.clicked.connect(lambda: self.page.remove(self.row.id))
        self.line(self.b_tab, self.b_del)

    def _width(self, v):
        if 0 < v < D.WIDTH_RANGE[0]:
            return self.width_.src.setValue(D.WIDTH_RANGE[0])
        self.page.set(self.row.id, width=round(v, 1) or None)

    def _caption(self, h):
        self.page.set(self.row.id, caption=None if not P.plain(h) or h == self.auto else h)

    def show_row(self, ch, row):
        super().show_row(ch, row)
        p, node, it, gone = self.page, row.node, row.item, row.status == "missing"
        real = p.real.get(row.id)
        note = T("si_missing_note") if gone else T("si_new_note") if row.status == "new" else \
            T("si_locked") if p.src.locked(row) else \
            T("si_empty_note") if real is not None and real.blocks == [] else T("si_pale_note") if not ch.on else ""
        self.note.setText(note)
        self.note.setVisible(bool(note))
        wide = it is not None and D.resizable(it)
        for w, on in ((self.cb, not gone), (self.r_sel, not gone), (self.r_width, wide), (self.r_per, it is not None and it.paged and it.kind == "figure"),
                      (self.b_del, gone)):                # auch als Papierkorb in der Zeile der Liste
            w.setVisible(bool(on))
        src = self.width_.src
        src.blockSignals(True)
        src.setValue(float(node.get("width") or 0))
        src.blockSignals(False)
        self.width_.pull()
        self.per.show_data(node.get("per_page"))
        full = real if real is not None and real.blocks else it
        self.r_cap.setVisible(full is not None and D.captions(full))
        old = next((b[1] for b in real.blocks if b[0] == "figcap"), "") if real is not None and real.blocks else ""
        own = node.get("caption")
        self.cap.load(own if own is not None else old, T("si_caption_auto"))
        self.auto = None if own is not None else self.cap.value()
        self.cap.b_auto.setVisible(own is not None)
        text = p.src.open_text(row.id)
        self.b_tab.setVisible(bool(text) and not gone)
        self.b_tab.setText(text)
        self.b_tab.updateGeometry()


class TextTopic(RowTopic):
    def __init__(self, page):
        super().__init__(page)
        self.text = RichField(9, T("si_text"))
        self.text.typed.connect(lambda h: page.trial(self.row.id, html=h))
        self.text.done.connect(lambda h: page.set(self.row.id, html=h))
        self.form.insertWidget(1, self.text)
        self.head_ = self.add(check(T("si_as_head"), lambda: page.set(self.row.id, style="heading" if self.head_.isChecked() else None)))
        self.chapter_field()
        b = P.TextButton(T("si_text_del"), "trash")
        b.clicked.connect(lambda: page.remove(self.row.id))
        self.line(b)

    def show_row(self, ch, row):
        super().show_row(ch, row)
        self.title = T("si_text")
        self.note.setText("" if ch.on else T("si_pale_note"))
        self.note.setVisible(not ch.on)
        self.text.load(row.node.get("html") or "", T("si_text_hint"))
        tell(self.head_, row.node.get("style") == "heading")


@dataclass
class Group:
    """Aufeinanderfolgende Zeilen einer Verbindung in einem Kapitel der Gesamt-SI: eine Zeile der Liste."""
    id: str
    entry: str
    title: str
    rows: list = field(default_factory=list)
    kind: str = "group"
    status: str = ""

    @property
    def on(self):
        return any(r.on for r in self.rows)


class GroupTopic(P.Topic):
    """Verbindung in einem Kapitel: alles an oder aus, in ein anderes Kapitel, öffnen."""

    def __init__(self, page):
        super().__init__("")
        self.page, self.row, self.ch = page, None, None
        self.cb = self.add(check(T("si_in"), lambda: page.toggle(self.row.id)))
        self.sel = P.Select(None, P.WIDE_W)
        self.sel.picked.connect(lambda key: page.to_chapter(self.row.id, key))
        self.field(T("si_chapter"), self.sel)
        self.b_tab = P.TextButton("", "open")
        self.b_tab.clicked.connect(lambda: page.src.open(self.row.id))
        self.line(self.b_tab)

    def show_row(self, ch, row):
        self.ch, self.row, self.title, self.info = ch, row, row.title, T("si_n_rows", n=len(row.rows))
        tell(self.cb, row.on)
        self.cb.setEnabled(not all(self.page.src.locked(r) for r in row.rows))
        self.sel.set_items([(self.page.chapter_name(c), c.key) for c in self.page.chapters])
        self.sel.show_data(ch.key)
        self.sel.setToolTip(self.sel.currentText())
        self.b_tab.setText(self.page.src.open_text(row.id))
        self.b_tab.updateGeometry()


class ChapterTopic(P.Topic):
    def __init__(self, page):
        super().__init__("")
        self.page, self.ch = page, None
        self.cb = self.add(check(T("si_in"), lambda: page.toggle(self.ch.key)))
        self.name = P.Line.on(lambda: self.ch.title if self.ch else "", self._rename)
        self.r_name = self.field(T("si_head"), self.name, tip=T("si_head_tip"))
        self.b_text = P.TextButton(T("si_text_here"), "add")
        self.b_text.clicked.connect(lambda: page.add_text(self.ch.key))
        self.b_del = P.TextButton(T("si_ch_del"), "trash")
        self.b_del.clicked.connect(lambda: page.remove(self.ch.key))
        self.line(self.b_text, self.b_del)

    def _rename(self, text):
        self.page.set(self.ch.key, title=text.strip() or None)

    def show_chapter(self, ch):
        own = ch.key.startswith("own:")
        self.ch, self.title = ch, self.page.chapter_name(ch)
        tell(self.cb, ch.on)
        self.name.setPlaceholderText(self.page.src.usual_head(ch) or T("si_head_none"))
        self.name.pull()
        self.b_del.setVisible(own and not ch.rows)


class DocTopic(P.Topic):
    """Ganzes Dokument: Stand des Aufbaus, Neues und Fehlendes, Schrift, zurück zum Üblichen."""

    def __init__(self, page, font):
        super().__init__(T("si_whole"))
        self.page = page
        self.state = P.label("", "text2")
        self.state.setWordWrap(True)
        self.add(self.state)
        self.news, self.gone = P.label("", "text"), P.label("", "text")
        self.b_seen, self.b_clean = P.TextButton(T("si_seen")), P.TextButton(T("si_clean"))
        self.b_seen.clicked.connect(page.seen)
        self.b_clean.clicked.connect(page.clean)
        self.rows_ = []
        for lb, b in ((self.news, self.b_seen), (self.gone, self.b_clean)):
            lb.setWordWrap(True)
            w = P.row(lb, None, b)
            w.layout().setStretch(0, 1)
            w.layout().setStretch(1, 0)
            self.rows_.append(self.add(w))
        self.font_ = P.Select(font, P.WIDE_W)
        self.font_.picked.connect(lambda _f: page.refresh())
        self.field(T("si_font"), self.font_)
        self.b_reset = P.TextButton(T("si_reset"), "reset", tip=T("si_reset_tip"))
        self.b_reset.clicked.connect(page.reset)
        self.r_reset = self.line(self.b_reset)

    def show_doc(self, own, n_new, n_gone):
        self.state.setText(T(self.page.src.OWN if own else "si_state_usual"))
        for w, lb, n, key in ((self.rows_[0], self.news, n_new, "si_n_new"), (self.rows_[1], self.gone, n_gone, "si_n_gone")):
            lb.setText(T(key, n=n))
            w.setVisible(n > 0)
        self.r_reset.setVisible(own)
        self.font_.pull()


# -- Quelle: offene Verbindung ------------------------------------------------------------------------------------------------------------------
class CompoundSource:
    """Dokument, Elemente und Blöcke der offenen Verbindung."""
    OWN, VIEW, can_draw, groups = "si_state_own", "_si_view", True, False
    removed = ()

    def __init__(self, tab):
        self.tab, self.main, self.font = tab, tab.main, tab.cmb_si_font

    def folder(self):
        return self.main.project_dir

    def access(self):
        from elucida.app import si_cards
        return si_cards.CompoundAccess(self.main)

    def load(self):
        """Alles neu aus dem Zustand -> (Dokument, eigener Aufbau?, Elemente, {Verweis: echtes Element})."""
        m = self.main
        doc, own = SIDOC.current(m), SIDOC.own_structure(m)
        avail, real = SIDOC.known(m), SIDOC.real(m)
        procs = ()
        if m.publication_dir and (m.syn_state or {}).get("gp"):
            from elucida.app import publication as PUB
            procs = PUB.load(m.publication_dir)["procedures"]
        self.ctx = Ctx(m.get_state(), m.project_dir, m.settings, procs, m)
        self.its, self.known = fill(self.ctx, avail, real, pictures(self.ctx, self.tab))
        return doc, own, avail, real

    def blocks(self, doc):
        """Blöcke der Vorschau zu einem Dokument, Verweise mit echten Blöcken."""
        form = doc.get("form") or {}
        bl = FLOW.single(D.compile_single(doc, self.its, self.ctx.title)[0], form.get("toc", True), bool(SIDOC.own_structure(self.main)))
        return FLOW.layout(bl), self.known

    def stored(self):
        return SIDOC.stored(self.main)

    def store(self, doc):
        SIDOC.store(self.main, doc)

    def reset(self):
        SIDOC.reset(self.main)

    def undo(self):
        self.main.undo()

    def set_on(self, doc, avail, ids, on):
        """An/Aus der Elemente -> neues Dokument oder None (schon gespeichert)."""
        SIDOC.set_on(self.main, ids, on)

    def locked(self, _row):
        return False

    def tab_of(self, id_):
        tab, _, name = id_.partition(":")
        tab = name if tab in ("methods", "setup") else tab
        return tab if ":" in id_ and ITEMS.origin(id_) else ""

    def entry_title(self, _id):
        return ""

    def open_text(self, id_):
        tab = self.tab_of(id_)
        return T("si_open_tab", tab=T("tab_" + tab)) if tab else ""

    def open(self, id_):
        if self.tab_of(id_):
            self.main.show_tab(self.tab_of(id_))

    def show_tab(self, _entry, tab):
        self.main.show_tab(tab)

    def usual_head(self, ch):
        return D.METHODS_HEAD if ch.key == "methods" else ""

    def chapter_name(self, ch):
        return T("si_ch_" + ch.key) if ch.key in D.SINGLE else T("si_ch_own")

    def draw(self):
        SIDOC.measure(self.main)


# -- Seite ---------------------------------------------------------------------------------------------------------------------------------------
class SiPage(QWidget):
    checked = Signal(int)                                  # Prüfung: Zahl der nicht erfüllten Punkte
    changed = Signal()                                     # Auswahl oder Aufbau geändert (Kacheln auf der anderen Seite)

    def __init__(self, src):
        super().__init__()
        self.src, self.main, self.chapters, self.real, self.doc = src, src.main, [], {}, None
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 0, 6, 12)
        h.setSpacing(14)
        # links: Liste
        self.left = _Sheet()
        self.left.setMinimumWidth(320)
        v = QVBoxLayout(self.left)
        v.setContentsMargins(10, 10, 10, 10)
        v.setSpacing(8)
        row = QHBoxLayout()
        row.setContentsMargins(8, 0, 4, 0)
        row.setSpacing(14)
        self.count = P.label("", "text", strong=True)
        self.b_text, self.b_chapter = P.TextButton(T("si_add_text"), "add"), P.TextButton(T("si_add_chapter"), "add")
        self.b_text.clicked.connect(lambda: self.add_text())
        self.b_chapter.clicked.connect(lambda: self.add_chapter())
        row.addWidget(self.count, 1)
        row.addWidget(self.b_text)
        row.addWidget(self.b_chapter)
        v.addLayout(row)
        self.list = SiList()
        self.scroll = C.scroll(self.list)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        v.addWidget(self.scroll, 1)
        h.addWidget(self.left)
        # Mitte: Vorschau
        mid = QVBoxLayout()
        mid.setSpacing(6)
        row = QHBoxLayout()
        row.setContentsMargins(P.BLEED, 10, P.BLEED, 0)
        row.setSpacing(12)
        self.where, self.guess = P.label("", "text", strong=True), P.label(T("si_guess"), "text2")
        self.guess.setToolTip(T("si_guess_tip"))
        self.b_draw = P.TextButton(T("si_draw"), "image", tip=T("si_draw_tip"))
        self.b_draw.clicked.connect(self.draw)
        keep = self.b_draw.sizePolicy()
        keep.setRetainSizeWhenHidden(src.can_draw)         # verborgen: die Vorschau rückt nicht
        self.b_draw.setSizePolicy(keep)
        self.where.setMinimumHeight(self.b_draw.sizeHint().height())      # auch ohne den Knopf auf einer Höhe mit der Liste
        row.addWidget(self.where)
        row.addWidget(self.guess)
        row.addStretch(1)
        row.addWidget(self.b_draw)
        mid.addLayout(row)
        self.preview = Preview()
        self.preview.picked.connect(lambda ref: self.select(ref, focus=bool(ref)))
        self.preview.moved.connect(self._where)
        mid.addWidget(self.preview, 1)
        h.addLayout(mid, 1)
        # rechts: Karte der Zeile oder Karten des Dokuments
        side = QWidget()
        side.setMaximumWidth(P.CARD_W)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 16)
        sv.setSpacing(12)
        self.b_back = P.TextButton(T("si_whole"), "to_left", tip=T("si_back_tip"))
        self.b_back.clicked.connect(lambda: self.select(""))
        self.back = QWidget()
        bh = QHBoxLayout(self.back)
        bh.setContentsMargins(P.BLEED, 8, 0, 0)
        bh.addWidget(self.b_back)
        bh.addStretch(1)
        sv.addWidget(self.back)
        self.t_item, self.t_text, self.t_chapter, self.t_group = ItemTopic(self), TextTopic(self), ChapterTopic(self), GroupTopic(self)
        self.t_doc = DocTopic(self, src.font)
        self.row_cards = [SideCard(t) for t in (self.t_item, self.t_text, self.t_chapter, self.t_group)]
        self.c_item, self.c_text, self.c_chapter, self.c_group = self.row_cards
        self.c_doc = SideCard(self.t_doc)
        self.doc_cards = [self.c_doc] + self._preset_cards()
        for c in (*self.row_cards, *self.doc_cards):
            sv.addWidget(c)
        sv.addStretch(1)
        self.side = C.scroll(side)
        self.side.setFixedWidth(P.CARD_W + 10)
        h.addWidget(self.side)
        for sig, fn in ((self.list.picked, self._picked), (self.list.toggled, self.toggle), (self.list.opened, src.open),
                        (self.list.entered, self._enter), (self.list.removed, self.remove), (self.list.folded, self._fold),
                        (self.list.moved, self.drop), (self.list.chapter_moved, self.move_chapter), (self.list.nudged, self.nudge),
                        (self.list.menu, self._menu)):
            sig.connect(fn)
        STYLE.sci_widgets(self)

    # -- Karten der Verlagsvorgaben und der Prüfung (`app/si_cards.py`)
    def _preset_cards(self):
        from elucida.app import si_cards
        self.topics = si_cards.cards(self.src.access())
        for t in self.topics.values():
            t.changed.connect(self.refresh)
        self.topics["check"].show_item.connect(self._show_item)
        self.topics["check"].counted.connect(self.checked)
        return [SideCard(t) for t in self.topics.values()]

    def _show_item(self, entry, tab, ref):
        """„Zeigen“ in der Prüfung: die Zeile hier, sonst der Tab."""
        if self._find(ref)[0] is not None:
            self.select(ref, focus=True)
        elif tab:
            self.src.show_tab(entry, tab)

    def show_check(self):
        """Hinweis oben: zur Karte „Prüfung“."""
        self.select("")
        QTimer.singleShot(0, self, lambda: self.side.ensureWidgetVisible(self.doc_cards[-1], 0, 0))

    # -- Ansicht im Fenster gemerkt (Rückgängig baut den Tab neu auf)
    @property
    def view(self):
        v = self.main.__dict__.get(self.src.VIEW)
        if v is None or v["dir"] != self.src.folder():
            v = self.main.__dict__[self.src.VIEW] = {"dir": self.src.folder(), "open": False, "sel": "", "folds": set(), "opens": set(),
                                                     "list": 0, "prev": 0, "focus": False}
        return v

    def keep_view(self):
        v = self.view
        v["list"], v["prev"] = self.scroll.verticalScrollBar().value(), self.preview.verticalScrollBar().value()
        v["focus"] = any(w.hasFocus() for w in self.list.rows.values())

    def restore_view(self):
        v = self.view
        self.scroll.verticalScrollBar().setValue(v["list"])
        self.preview.verticalScrollBar().setValue(v["prev"])
        if self.view["sel"]:                               # andere Fensterbreite oder Sprache: die gewählte Zeile bleibt zu sehen
            QTimer.singleShot(150, self, lambda: self.preview.select(self.view["sel"]))
        if v["focus"] and self.list.current in self.list.rows:
            self.list.rows[self.list.current].setFocus(Qt.OtherFocusReason)

    # -- Anzeige
    def chapter_name(self, ch):
        return ch.title or (ch.key[4:] if ch.key.startswith("new:") else self.src.chapter_name(ch))

    def refresh(self):
        """Liste, Vorschau und Karten aus dem Zustand; schreibt nichts."""
        try:
            self.doc, self.own, self.avail, self.real = self.src.load()
        except ValueError as ex:                           # neuere Fassung oder nicht lesbar: nur sagen, nie ändern
            self.doc, self.own, self.chapters = None, False, []
            self.list.set_rows([], "")
            self.preview.show_blocks([], set(), {})
            for w in (self.back, *self.row_cards, *self.doc_cards, self.b_text, self.b_chapter, self.b_draw):
                w.hide()
            self.count.setText(str(ex))
            self.count.setWordWrap(True)
            return
        for w in (self.b_text, self.b_chapter):
            w.show()
        self.chapters = D.resolve(self.doc, self.avail, self.src.removed)
        self._draw_pages(self.doc)
        self._lines()
        self._cards()

    def _draw_pages(self, doc):
        """Vorschau zu einem Dokument (auch zu einem, das gerade erst getippt wird)."""
        self.blocks, known = self.src.blocks(doc)
        self.nums = numbers(self.blocks)
        self.preview.family = str(self.main.settings.value("si_font", "Arial") or "Arial")
        self.preview.labels = labels_of(doc)
        names = {r.id: P.plain(r.title) for ch in self.chapters for r in ch.rows}
        self.preview.show_blocks(self.blocks, known, names)
        self.b_draw.setVisible(self.src.can_draw and any(r.on and ch.on and r.item is not None and r.id not in known
                                                         for ch in self.chapters for r in ch.rows if r.kind == "item"))
        self._where(self.preview.page())

    def _where(self, n):
        self.where.setText(T("si_page_of", n=n, m=self.preview.count()))

    def _tag(self, id_):
        figs, tabs = self.nums.get(id_, ([], []))
        sure = self.preview.unsure
        r = self.real.get(id_)
        if r is not None and r.blocks == []:
            return T("si_empty")
        s = "S" if self.preview.labels[0].endswith("S") else ""      # „Supplementary Figure 1“ zählt ohne S
        if figs and (sure is None or figs[-1] < sure):
            return f"{s}{figs[0]}" + (f"–{figs[-1]}" if len(figs) > 1 else "")
        if tabs and sure is None:
            return T("si_tab_n", n=f"{s}{tabs[0]}" + (f"–{tabs[-1]}" if len(tabs) > 1 else ""))
        return ""

    def units(self, ch):
        """Zeilen eines Kapitels, wie die Liste sie zeigt: [Zeile | Group]; herausgenommene Verbindungen fehlen."""
        out, seen = [], {}
        for r in ch.rows:
            if r.status == "removed":
                continue
            e = D.entry_of(r.id) if self.src.groups and r.kind == "item" else None
            if e and out and isinstance(out[-1], Group) and out[-1].entry == e:
                out[-1].rows.append(r)
            elif e:
                k = seen[e] = seen.get(e, -1) + 1
                out.append(Group(f"{ch.key}//{e}" + (f"//{k}" if k else ""), e, self.src.entry_title(r.id), [r]))
            else:
                out.append(r)
        return [u.rows[0] if isinstance(u, Group) and len(u.rows) == 1 else u for u in out]      # einzelne Zeile: ohne eigene Ebene

    @staticmethod
    def _rich(r, title):
        """Anfang eines eigenen Texts mit Hoch- und Tiefstellung; „“ = der Titel genügt (Überschrift, keine Auszeichnung)."""
        if r.kind == "text":
            h = "" if r.node.get("style") == "heading" else r.node.get("html") or ""
        else:                                              # eigener Text einer Verbindung in der Gesamt-SI
            h = next((b[1] for b in r.item.blocks or [] if b[0] == "char"), "") if r.item is not None and r.item.kind == "text" else ""
        head, short = title[:-len(D.plain(h))] if D.plain(h) else "", D.rich(h)
        return html.escape(html.unescape(head)) + short if short and title.endswith(D.plain(h)) else ""

    def _line(self, ch, r, depth=0, strip=""):
        text = r.kind == "text"
        tab = "" if text else self.src.tab_of(r.id)
        title = r.title or T("si_text_empty") if text else r.title
        title = title[len(strip):] if strip and title.startswith(strip) else title
        return Line(r.id, ch.key, "text" if text else "item", title, r.on, r.status,
                    "" if r.status else self._tag(r.id) if r.on and ch.on else "", STYLE.method_color(tab) if tab else "", not ch.on,
                    checkable=r.status != "missing", locked=self.src.locked(r), depth=depth, rich=self._rich(r, title),
                    words=text or r.item is not None and r.item.kind == "text")

    def _lines(self):
        v, out, n = self.view, [], 0
        for ch in self.chapters:
            units = self.units(ch)
            if not units and not ch.key.startswith("own:") and v["sel"] != ch.key:
                continue                                   # Kapitel ohne Daten
            fold = ch.key in v["folds"]
            out.append(Line(ch.key, ch.key, "chapter", self.chapter_name(ch), ch.on, folded=fold, count=len(units)))
            n += sum(r.on and ch.on and r.kind == "item" and r.item is not None for r in ch.rows)
            for u in () if fold else units:
                if not isinstance(u, Group):
                    out.append(self._line(ch, u))
                    continue
                shut = u.id not in v["opens"]
                new = sum(r.status == "new" for r in u.rows)
                out.append(Line(u.id, ch.key, "group", u.title, u.on, "new" if new else "", folded=shut, count=len(u.rows), pale=not ch.on,
                                locked=all(self.src.locked(r) for r in u.rows)))
                out += [] if shut else [self._line(ch, r, 1, u.title + " · ") for r in u.rows]
        self.count.setText(T("si_n_in", n=n))
        self.list.set_rows(out, v["sel"])

    def _find(self, id_):
        """(Kapitel, Zeile oder Group); Kapitel selbst: (Kapitel, None)."""
        for ch in self.chapters:
            if ch.key == id_:
                return ch, None
            for r in ch.rows:
                if r.id == id_:
                    return ch, r
            if self.src.groups:
                for u in self.units(ch):
                    if u.id == id_:
                        return ch, u
        return None, None

    def _cards(self):
        ch, r = self._find(self.view["sel"])
        card = None if ch is None else self.c_chapter if r is None else {"text": self.c_text, "group": self.c_group}.get(r.kind, self.c_item)
        if card is self.c_chapter:
            self.t_chapter.show_chapter(ch)
        elif card is not None:
            card.topic.show_row(ch, r)
        else:
            rows = [x for c in self.chapters for x in c.rows]
            self.t_doc.show_doc(self.own, sum(x.status == "new" for x in rows), sum(x.status == "missing" for x in rows))
        self.back.setVisible(card is not None)
        for c in self.row_cards:
            c.setVisible(c is card)
        for c in self.doc_cards:
            c.setVisible(card is None)
        for c in ((card,) if card is not None else self.doc_cards):
            if card is None and c is not self.c_doc:
                c.topic.refresh()
            P.refit(c.topic)
        self.preview.select(self.view["sel"], reveal=False)

    # -- Wahl
    def select(self, id_, focus=False):
        """Zeile wählen („“ = ganzes Dokument); liegt sie in einem zugeklappten Kapitel, geht es auf."""
        ch, r = self._find(id_)
        if r is not None:
            up = next((u.id for u in self.units(ch) if isinstance(u, Group) and any(x.id == id_ for x in u.rows)), None)
            if ch.key in self.view["folds"] or up and up not in self.view["opens"]:
                self.view["folds"].discard(ch.key)
                self.view["opens"] |= {up} if up else set()
                self._lines()
        self.list.pick(id_ if ch is not None else "", focus)

    def _picked(self, id_):
        self.commit()
        self.view["sel"] = id_
        if self.list.current != id_:                       # das Übernehmen hat die Liste noch mit der alten Wahl neu gefüllt
            self.list.set_rows(self.list.lines, id_)
        self._cards()
        ch, r = self._find(id_)
        inner = (ch.rows if r is None else r.rows if r.kind == "group" else ()) if ch is not None else ()
        self.preview.select(id_, show=next((x.id for x in inner if x.on), ""))      # Kapitel, Verbindung: ihr erstes Element
        self.side.verticalScrollBar().setValue(0)

    def _fold(self, key):
        folds = self.view["folds"] if self._find(key)[1] is None else self.view["opens"]     # Verbindungen sind zu, bis man sie öffnet
        (folds.discard if key in folds else folds.add)(key)
        self._lines()

    def _enter(self, id_):
        """Eingabe: das erste Feld der Karte."""
        ch, r = self._find(id_)
        if ch is not None:
            t = self.t_chapter if r is None else {"text": self.t_text, "group": self.t_group}.get(r.kind, self.t_item)
            (self.t_text.text.ed if t is self.t_text else t.cb if t.cb.isVisible() else t.b_del).setFocus(Qt.TabFocusReason)

    def keyPressEvent(self, ev):
        """Esc in der Karte: zurück zur Zeile in der Liste."""
        if ev.key() == Qt.Key_Escape and self.view["sel"]:
            self.commit()
            return self.list.pick(self.view["sel"], focus=True)
        super().keyPressEvent(ev)

    def _menu(self, id_, pos):
        ch, r = self._find(id_)
        if ch is None:
            return
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        if r is not None and r.status != "missing" and self.src.open_text(id_):
            m.addAction(STYLE.icon("open"), self.src.open_text(id_), lambda: self.src.open(id_))
            m.addSeparator()
        for key, icon, d in (("si_up", "to_up", -1), ("si_down", "to_down", 1)):
            m.addAction(STYLE.icon(icon), T(key), lambda d=d: self.nudge(id_, d)).setEnabled(self._goal(id_, d) is not None)
        if r is not None and (r.kind == "text" or r.status == "missing") or r is None and ch.key.startswith("own:") and not ch.rows:
            m.addSeparator()
            m.addAction(STYLE.icon("trash"), T("si_ch_del" if r is None else "si_text_del" if r.kind == "text" else "si_row_del"), lambda: self.remove(id_))
        m.popup(pos)

    # -- Änderungen: je ein Rückgängig-Schritt
    @property
    def how(self):
        """Vorhandenes und Herausgenommenes für die Bedienschritte des Dokuments."""
        return {"avail": self.avail, "removed": self.src.removed}

    def apply(self, doc):
        if doc != self.src.stored():
            self.src.store(doc)
        self.refresh()
        self.changed.emit()

    def commit(self):
        """Offene Eingabe übernehmen (Wechsel der Zeile, Export)."""
        for f in (self.t_item.cap, self.t_text.text):
            if f.isVisibleTo(self):
                f.commit()

    def set(self, id_, **props):
        ch, r = self._find(id_)
        if ch is None:
            return
        node = (ch.node or {}) if r is None else r.node
        if all(node.get(k) == v for k, v in props.items()):
            return
        self.apply(D.set_node(self.doc, node_id=id_, **self.how, **props))

    def trial(self, id_, **props):
        """Vorschau mit dem Text, der gerade geschrieben wird; gespeichert wird beim Verlassen."""
        if self._find(id_)[0] is not None:
            self._draw_pages(D.set_node(self.doc, node_id=id_, **self.how, **props))
            self.preview.select(id_, reveal=False)

    def toggle(self, id_):
        ch, r = self._find(id_)
        if ch is None or r is not None and r.status == "missing":
            return
        if r is None or r.kind == "text":
            return self.apply(D.set_node(self.doc, node_id=id_, **self.how, on=not (ch.on if r is None else r.on)))
        rows = [x for x in (r.rows if r.kind == "group" else [r]) if x.status != "missing" and not self.src.locked(x)]
        if rows:
            doc = self.src.set_on(self.doc, self.avail, [x.id for x in rows], not r.on)
            if doc is not None:
                return self.apply(doc)
            self.refresh()
            self.changed.emit()

    def _ids(self, r):
        return [x.id for x in r.rows] if r.kind == "group" else [r.id]

    def move(self, id_, key, index):
        """Zeile oder Verbindung an diesen Platz des Kapitels (gezählt ohne sie selbst)."""
        self.commit()
        r = self._find(id_)[1]
        ids, was_open = self._ids(r), id_ in self.view["opens"]
        self.apply(D.move(self.doc, node_id=ids, key=key, index=index, **self.how))
        to = next(c for c in self.chapters if c.key == key)
        now = next((u.id for u in self.units(to) if isinstance(u, Group) and any(x.id == ids[0] for x in u.rows)), None)
        if r.kind == "group" and now:                      # im neuen Kapitel heißt sie anders
            if was_open:
                self.view["opens"].add(now)
                self._lines()
            id_ = now
        self.select(id_ if r.kind != "group" or now else ids[0], focus=True)

    def _index(self, up, ids):
        """Platz unter der Zeile `up` -> (Kapitel, Platz ohne die bewegten `ids`)."""
        ch, r = self._find(up)
        at = 0
        if r is None and ch.key in self.view["folds"]:
            at = len(ch.rows)
        elif r is not None:
            rows = [x.id for x in ch.rows]
            at = rows.index(r.rows[-1].id) + 1 if r.kind == "group" and r.id not in self.view["opens"] else \
                rows.index(r.rows[0].id) if r.kind == "group" else rows.index(r.id) + 1
        return ch.key, sum(x.id not in ids for x in ch.rows[:at])

    def drop(self, id_, up):
        r = self._find(id_)[1]
        ids = self._ids(r)
        if up not in ids:
            self.move(id_, *self._index(up, ids))

    def to_chapter(self, id_, key):
        ch, _r = self._find(id_)
        if ch is not None and key != ch.key:
            self.move(id_, key, len(next(c for c in self.chapters if c.key == key).rows))

    def move_chapter(self, key, before):
        self.commit()
        keys = [n.get("key") for n in D.opened(self.doc, self.avail, key, removed=self.src.removed)["nodes"]]
        rest = [k for k in keys if k != key]
        self.apply(D.move_chapter(self.doc, key=key, index=rest.index(before) if before in rest else len(rest), **self.how))
        self.select(key, focus=True)

    def _goal(self, id_, d):
        """Ziel eines Schritts nach oben oder unten: Funktion oder None am Ende der Liste."""
        ch, r = self._find(id_)
        shown = [c for c in self.chapters if any(x.id == c.key for x in self.list.lines)]
        if ch is None or ch not in shown:
            return None
        i = shown.index(ch)
        if r is None:
            j = i + d
            if not 0 <= j < len(shown):
                return None
            before = shown[j].key if d < 0 else shown[j + 1].key if j + 1 < len(shown) else ""
            return lambda: self.move_chapter(ch.key, before)
        ids, units = self._ids(r), self.units(ch)
        rows = [x.id for x in ch.rows]
        k = next((n for n, u in enumerate(units) if u.id == id_), None)
        if k is None:                                      # Zeile einer aufgeklappten Verbindung: eine Zeile weiter
            n = rows.index(id_) + d
            return (lambda: self.move(id_, ch.key, n)) if 0 <= n < len(rows) else None
        if 0 <= k + d < len(units):                        # über die ganze Nachbarzeile hinweg, auch eine zugeklappte Verbindung
            near = self._ids(units[k + d])
            at = rows.index(near[0]) if d < 0 else rows.index(near[-1]) + 1
            return lambda: self.move(id_, ch.key, sum(x not in ids for x in rows[:at]))
        if not 0 <= i + d < len(shown):
            return None
        to = shown[i + d]
        return lambda: self.move(id_, to.key, len(to.rows) if d < 0 else 0)

    def nudge(self, id_, d):
        go = self._goal(id_, d)
        if go is not None:
            go()

    def add_text(self, key=None):
        """Eigener Text hinter der gewählten Zeile, sonst am Ende des Kapitels; der Cursor steht gleich im Feld."""
        self.commit()
        ch, r = self._find(self.view["sel"])
        if key is not None or ch is None:
            first = [c for c in self.chapters if c.rows and c.on] or self.chapters
            ch, r = next((c for c in self.chapters if c.key == key), first[0]), None
        i = len(ch.rows) if r is None else ch.rows.index(r.rows[-1] if r.kind == "group" else r) + 1
        doc, id_ = D.add_text(self.doc, key=ch.key, index=i, **self.how)
        self.apply(doc)
        self.select(id_)
        self.t_text.text.ed.setFocus(Qt.OtherFocusReason)

    def add_chapter(self):
        """Neues Kapitel hinter dem gewählten, der Cursor steht in seiner Überschrift."""
        self.commit()
        ch, _r = self._find(self.view["sel"])
        doc = self.doc if ch is None or ch.node is not None else D.opened(self.doc, self.avail, ch.key, removed=self.src.removed)
        keys = [n.get("key") for n in doc["nodes"]]
        doc, key = D.add_chapter(doc, T("si_ch_new"), keys.index(ch.key) + 1 if ch is not None else None)
        self.apply(doc)
        self.select(key)
        self.t_chapter.name.setFocus(Qt.OtherFocusReason)
        self.t_chapter.name.selectAll()

    def remove(self, id_):
        """Eigener Text, eine Zeile ohne Element oder ein leeres eigenes Kapitel; Rückgängig bringt es zurück."""
        ch, r = self._find(id_)
        if ch is None or not (r is not None and (r.kind == "text" or r.status == "missing")
                              or r is None and ch.key.startswith("own:") and not ch.rows):
            return
        ids = [x.id for x in self.list.lines]
        near = ids[max(0, ids.index(id_) - 1)] if id_ in ids else ""
        self.view["sel"] = near if near != id_ else ""
        for f in (self.t_text.text, self.t_item.cap):
            f.load(f.value())
            f._loaded = f.value()                          # nichts mehr in die entfernte Zeile schreiben
        self.apply(D.remove(self.doc, id_))
        if self.view["sel"]:
            self.list.pick(self.view["sel"], focus=True)

    def seen(self):
        self.apply(D.opened(self.doc, self.avail, removed=self.src.removed))

    def clean(self):
        doc = self.doc
        for ch in self.chapters:
            for r in ch.rows:
                if r.status == "missing":
                    doc = D.remove(doc, r.id)
        self.apply(doc)

    def reset(self):
        """Zurück zum üblichen Aufbau; Häkchen der Elemente und gewählte Vorgaben bleiben. Über „Rückgängig“ wieder da."""
        self.view["sel"] = ""
        self.src.reset()
        self.refresh()
        self.changed.emit()
        self.main.notify(T("si_reset_done"), [(T("act_undo"), self.src.undo)])

    # -- echte Abbildungen
    def draw(self):
        """Alles Gewählte einmal erzeugen wie beim Export (ohne Datei): die Vorschau zeigt danach echte Bilder, Texte und Nummern."""
        main = self.main
        self.commit()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        main._si_progress = True
        try:
            self.src.draw()                                # wie der Export, samt Maßen für die Prüfung
        finally:
            main.__dict__.pop("_si_progress", None)
            main.statusBar().clearMessage()
            QApplication.restoreOverrideCursor()
        if main.last_skips:
            main.notify(T("parts_skipped", items="\n".join(main.last_skips)), ms=0)
        self.refresh()

    # -- Größe, Farben
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        room = self.width() - self.side.width() - 48
        self.left.want = max(320, min(470, round(room * 0.47)))
        self.left.setMaximumWidth(self.left.want)
        self.left.updateGeometry()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == ev.Type.PaletteChange and hasattr(self, "side"):
            for lb in self.findChildren(STYLE.SciLabel):
                if lb.property("strong") is not None:
                    P.ink(lb, "text" if lb.property("strong") else "text2")
            self.preview.paper.update()

