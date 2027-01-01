"""Tab „Export“ mit der neuen Oberfläche (Schalter wie `panel.py`): große Kacheln nach Gruppen, rechts eine Karte mit einem
Abschnitt je Ausgabe (Einstellungen, was geschrieben wird, Knopf). Auswahl, Formate, SI-Teile und alle Ausgaben kommen
unverändert aus `ExportTab`; dessen Felder bleiben verborgen als Träger. Zweite Seite „SI-Aufbau“: `tabs/si_panel.py`."""
import os

from PySide6.QtCore import QEvent, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QImageReader, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from elucida.app import outputs as C
from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app import tiles as TILES
from elucida.app.i18n import T
from elucida.app.outputs import Output, Sheet, scroll
from elucida.tabs.export import WORD_KEYS, CardArea, ExportCard, ExportTab, card_id, feeds, is_on, set_on, two_lines

FIG_W, FIG_H, PIC_H = 158, 172, 112


class FigureTile(QAbstractButton):
    """Abbildung, Bericht oder Tabelle: Vorschau, Name, Haken = gewählt. Abgewählt blass mit leerem Kreis."""

    def __init__(self, tab, key, idx, label, name, pred, pid="", si_only=False):
        super().__init__()
        self.tab, self.key, self.idx, self.label, self.pred, self.pid, self.si_only = tab, key, idx, label, pred, pid, si_only
        self.report, self.cid, self.feeds = key in WORD_KEYS, card_id(key, pid), feeds(key, pid, si_only)
        self.selected, self.image, self.source, self.tab_name = False, None, None, tab._name(key)
        self.setText(name)
        self.setFixedHeight(FIG_H)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)                       # nur die aktuelle Kachel ist ein Halt (`ExportPanel.set_current`)
        self.setAttribute(Qt.WA_Hover)
        self.current = False
        self.setCheckable(True)
        tips = [label, T("export_feeds", items=", ".join(T("export_btn_" + b) for b in ("img", "tab", "pptx", "si") if b in self.feeds))]
        if si_only:
            tips.append(T("export_si_only_tip"))
        self.setToolTip("\n".join(tips))
        self.setAccessibleName(label)

    kind = ExportCard.kind

    def keyPressEvent(self, ev):
        """Pfeiltasten, Leertaste, Strg+A: wie bisher über `CardArea`."""
        if ev.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down, Qt.Key_Space) or ev.modifiers() & Qt.ControlModifier:
            self.tab.area.keyPressEvent(ev)
        else:
            super().keyPressEvent(ev)

    def focusInEvent(self, ev):
        super().focusInEvent(ev)
        if not self.current and self in self.tab.cards:
            self.tab.set_current(self.tab.cards.index(self))

    def nextCheckState(self):
        """Gewählt ist, was der Tab sagt (`set_selected`), nicht jeder Klick."""

    def set_selected(self, on):
        self.setChecked(bool(on))
        if on != self.selected:
            self.selected = on
            self.update()

    def set_current(self, on):
        self.current = on
        self.update()

    def set_thumb(self, path):
        """Bild in der Größe lesen, in der es gebraucht wird (SVG bleibt scharf)."""
        self.source = path
        self.image = self.stamp = None
        if path:
            self.stamp = self.stamp_of(path)
            r, k = QImageReader(str(path)), max(1.0, self.devicePixelRatioF())
            s = r.size()
            if s.isValid() and s.width() and s.height():
                f = min(230 * k / s.width(), (PIC_H - 12) * k / s.height())
                r.setScaledSize(QSize(max(1, round(s.width() * f)), max(1, round(s.height() * f))))
            im = r.read()
            self.image = None if im.isNull() else im
        self.update()

    @staticmethod
    def stamp_of(path):
        """Stand des gezeigten Bilds: gleich geblieben, liest `refresh` es nicht noch einmal."""
        try:
            return (str(path), os.stat(path).st_mtime_ns) if path else None
        except OSError:                                       # inzwischen ersetzt oder gelöscht
            return None

    def paintEvent(self, _ev):
        c, p, w = STYLE.colors(), P._painter(self), self.width()
        P._focus_ring(p, self, 11)
        p.setPen(QPen(QColor(c["control" if self.underMouse() else "border"]), 1))
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 11, 11)
        dark, ground = C.paper()
        pm = C.scaled(self.image, w - 14, PIC_H - 12, self.devicePixelRatioF(), dark) if self.image is not None else None
        if pm is not None and dark:                           # Grund wie der Rand der Abbildung: kein Kasten im Kasten
            edge = pm.copy(0, 0, 1, 1).toImage().pixelColor(0, 0)
            ground = edge if edge.alpha() == 255 else ground
        pic = QRect(1, 1, w - 2, PIC_H)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(ground)
        p.setClipRect(pic)
        p.drawRoundedRect(QRectF(1, 1, w - 2, PIC_H + 20), 10, 10)
        p.restore()
        p.setPen(QPen(QColor(c["border"]), 1))
        p.drawLine(1, PIC_H + 1, w - 2, PIC_H + 1)
        p.setOpacity(1.0 if self.selected else TILES.FADE)
        if pm is None:
            pm = TILES.kind_pixmap(self.kind(), self.key, max(1.0, self.devicePixelRatioF()), 1.35)
        s = pm.deviceIndependentSize()
        p.drawPixmap(round(pic.x() + (pic.width() - s.width()) / 2), round(pic.y() + (PIC_H - s.height()) / 2), pm)
        p.setOpacity(1.0)
        r = QRectF(w - 28, PIC_H + 9, 18, 18)                 # neben dem Namen: deckt nichts von der Vorschau zu
        if self.selected:
            p.setPen(QPen(QColor(c["card"]), 1.5))
            p.setBrush(QColor(c["text2"]))
            p.drawEllipse(r)
            P.draw_icon(p, self, "check", c["card"], r.toRect(), 13)
        else:
            p.setPen(QPen(QColor(c["control"]), 1.4))
            p.setBrush(QColor(c["card"]))
            p.drawEllipse(r.adjusted(0.7, 0.7, -0.7, -0.7))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(STYLE.method_color(self.key)))
        p.drawEllipse(QRectF(11, PIC_H + 13.5, 7, 7))
        f = C.font(self, 12, QFont.DemiBold)
        fm = QFontMetrics(f)
        p.setFont(f)
        p.setPen(QColor(c["text" if self.selected else "text2"]))
        lines = two_lines(self.text(), fm, w - 24 - 36)
        for i, t in enumerate(lines):
            p.drawText(QRect(24, PIC_H + 9 + 17 * i, w - 58, 18), Qt.AlignLeft | Qt.AlignVCenter, t)
        if len(lines) < 2 and self.text() != self.tab_name:   # Teil eines Tabs: sein Name darunter
            g = C.font(self, 11)
            p.setFont(g)
            p.setPen(QColor(c["text2"]))
            p.drawText(QRect(24, PIC_H + 27, w - 34, 17), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(g).elidedText(self.tab_name, Qt.ElideRight, w - 34))


class GroupHead(QWidget):
    """Überschrift einer Gruppe: Name, gewählt von allen, „Alle“ bzw. „Keine“ für diese Gruppe."""

    def __init__(self, tab, title):
        super().__init__()
        self.tab, self.title, self.cards = tab, title, []
        self.setFixedHeight(32)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 2, 0)
        h.setSpacing(10)
        self.lb, self.n = P.label(title, "text", strong=True), P.label("", "text2")
        self.lb.setFont(C.font(self.lb, 14, QFont.DemiBold))
        self.b = P.TextButton("")
        self.b.clicked.connect(self._flip)
        h.addWidget(self.lb)
        h.addWidget(self.n)
        h.addWidget(self.b)
        h.addStretch(1)

    def sync(self):
        k = sum(c.selected for c in self.cards)
        self.n.setText(T("ex_n_of", n=k, m=len(self.cards)))
        self.b.setText(T("export_select_none" if k == len(self.cards) else "export_select_all"))
        self.b.setAccessibleName(f"{self.title}: {self.b.text()}")
        self.b.updateGeometry()

    def _flip(self):
        on = not all(c.selected for c in self.cards)
        set_on(self.tab.main, [(c.key, c.pid, on) for c in self.cards])
        self.tab.sync_selection()


class ExportPanel(ExportTab):
    ready = False

    def __init__(self, main, state):
        super().__init__(main, state)
        self.setProperty("tidied", True)                      # ordnet seine Felder selbst (wie `panel_tab.py`)
        self.right_tabs.blockSignals(True)
        self.right_tabs.setCurrentIndex(0)                    # eine Fläche für alle: Gruppen statt Umschalter
        self.right_tabs.blockSignals(False)
        old = self.layout().takeAt(0).widget()
        old.hide()
        old.setParent(self)
        self._old, self.cards, self.current, self.heads = old, [], None, {}
        # links: Kopf und Kacheln
        left = QVBoxLayout()
        left.setSpacing(4)
        self.head = QWidget()
        row = QHBoxLayout(self.head)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(14)
        self.h_all = P.label("", "text", strong=True)
        self.h_all.setFont(C.font(self.h_all, 16, QFont.DemiBold))
        self.b_all, self.b_none = P.TextButton(T("ex_all")), P.TextButton(T("ex_none"))
        self.b_all.clicked.connect(lambda: self.select_all(True))
        self.b_none.clicked.connect(lambda: self.select_all(False))
        row.addWidget(self.h_all)
        row.addSpacing(6)
        row.addWidget(self.b_all)
        row.addWidget(self.b_none)
        self.hint = P.label(T("ex_hint"), "text2")
        self.hint.setWordWrap(True)
        left.addWidget(self.hint)
        left.addSpacing(8)
        self.area = CardArea(self)
        self.area.setFocusPolicy(Qt.NoFocus)                  # den Fokus trägt die aktuelle Kachel
        av = QVBoxLayout(self.area)
        av.setContentsMargins(0, 0, 8, 20)
        self.board = C.Board(FIG_W)
        av.addWidget(self.board)
        self.none = P.label(T("export_none"), "text2")
        self.none.setAlignment(Qt.AlignCenter)
        self.none.setWordWrap(True)
        self.none.setContentsMargins(20, 90, 20, 0)
        av.addWidget(self.none)
        av.addStretch(1)
        self.scroll = scroll(self.area)
        left.addWidget(self.scroll, 1)
        # rechts: eine Karte mit den Ausgaben
        self.sheet = Sheet()
        v = QVBoxLayout(self.sheet)
        v.setContentsMargins(0, 4, 0, 4)
        v.setSpacing(0)
        self.out = {"img": Output(T("export_btn_img"), self.run, True), "tab": Output(T("export_btn_tab"), self.run_tables),
                    "pptx": Output(T("ex_slides"), self.run_slides), "si": Output(T("export_btn_si"), self.run_si, main=True),
                    "zip": Output(T("export_dp_btn"), main.export_datapack)}
        for o in self.out.values():
            v.addWidget(o)
        self.out["img"].v.addWidget(P.Checks(self.cb_fmt.values()))
        si = self.out["si"].v
        si.addWidget(P.Checks(self.si_parts.values()))
        h = QHBoxLayout()
        h.addWidget(P.label(T("si_font"), "text"), 1)
        self.cmb_si_font.setParent(None)
        self.cmb_si_font.setAccessibleName(T("si_font"))
        self.cmb_si_font.setFixedSize(P.WIDE_W, P.FIELD_H)
        h.addWidget(self.cmb_si_font)
        from elucida.app.si_cards import file_select
        self.cmb_si_files = file_select(main)
        hf = QHBoxLayout()
        hf.addWidget(P.label(T("si_files_label"), "text"), 1)
        hf.addWidget(self.cmb_si_files)
        si.addLayout(hf)
        si.addLayout(h)
        self.out["zip"].what.setText(T("ex_zip_what"))
        self.out["zip"].b.setToolTip(T("export_dp_tip"))
        self.btn_img, self.btn_tables, self.btn_slides, self.btn_si, self.btn_dp = (o.b for o in self.out.values())
        self.out_buttons = {k: o.b for k, o in self.out.items() if k != "zip"}
        self.btn_all, self.grp_si = self.btn_img, self.out["si"]     # „Auswahl der SI ändern“ führt zu diesem Abschnitt
        side = QWidget()
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 16)
        sv.addWidget(self.sheet)
        sv.addStretch(1)
        self.side = scroll(side)
        self.side.setFixedWidth(P.CARD_W + 10)
        side.setMaximumWidth(P.CARD_W)
        self._footer_parts = (self.side, *self._footer_parts[1:])
        files = QWidget()
        body = QHBoxLayout(files)
        body.setContentsMargins(16, 0, 6, 0)
        body.setSpacing(14)
        body.addLayout(left, 1)
        body.addWidget(self.side)
        page = QWidget()
        pv = QVBoxLayout(page)
        pv.setContentsMargins(0, 0, 0, 0)
        pv.setSpacing(0)
        top = QWidget()                                       # wie in den anderen Tabs: Umschalter der Seiten oben rechts
        h = QHBoxLayout(top)
        h.setContentsMargins(16, P.CARD_PAD - 4, 14, 10)
        h.setSpacing(12)
        self.si_head = P.label(T("si_page_hint"), "text2")
        self.seg_page = P.Segment([""])
        self.seg_page.set_items([T("si_files"), T("si_build")], 0)
        self.seg_page.changed.connect(self.show_page)
        h.addWidget(self.head)
        h.addWidget(self.si_head, 1)
        h.addStretch(1)
        self.b_check = P.TextButton("", "alert")              # nicht erfüllte Punkte der Prüfung, auch wenn eine Zeile gewählt ist
        self.b_check.clicked.connect(lambda: self.si_page.show_check())
        self.b_check.hide()
        h.addWidget(self.b_check)
        h.addWidget(self.seg_page)
        pv.addWidget(top)
        self.stack = QStackedWidget()
        self.stack.addWidget(files)
        self.si_page = None
        pv.addWidget(self.stack, 1)
        self.layout().addWidget(page)
        self.ready = True
        self.refresh()
        v = main.__dict__.get("_si_view")
        self.show_page(1 if v and v["open"] and v["dir"] == main.project_dir else 0)

    # -- Seite „SI-Aufbau“ --------------------------------------------------------------------------------
    @property
    def si_open(self):
        return self.si_page is not None and self.stack.currentWidget() is self.si_page

    def show_page(self, i):
        """0 = Dateien, 1 = SI-Aufbau (gebaut beim ersten Zeigen)."""
        if i == 1 and self.si_page is None:
            from elucida.tabs.si_panel import CompoundSource, SiPage
            self.si_page = SiPage(CompoundSource(self))
            self.si_page.changed.connect(lambda: (self.sync_si(), self.sync_selection()))
            self.si_page.checked.connect(self._checked)
            self.stack.addWidget(self.si_page)
            QTimer.singleShot(0, self.si_page, self.si_page.restore_view)
        self.seg_page.set_current(i, tell=False)
        if self.si_page is not None:
            if i == 0 and self.si_open:
                self.si_page.commit()
            self.si_page.view["open"] = i == 1
        self.stack.setCurrentIndex(i)
        self.head.setVisible(i == 0)
        self.si_head.setVisible(i == 1)
        self.b_check.setVisible(i == 1 and bool(self.b_check.text()))
        if i == 1:
            whole = self.main.publication_dir is not None     # wo die Gesamt-SI steht: die Seite hier wurde für die einzige gehalten
            self.si_head.setText(T("si_page_hint") + ("\n" + T("si_page_whole") if whole else ""))
            self.si_page.refresh()
        QTimer.singleShot(0, self, self.main._sync_export_top)      # erst dann ist der Tab der offene

    def _checked(self, n):
        self.b_check.setText(T("si_check_n", n=n) if n else "")
        self.b_check.updateGeometry()
        self.b_check.setVisible(bool(n) and self.si_open)

    def hideEvent(self, ev):
        super().hideEvent(ev)
        if self.si_page is not None:
            self.si_page.commit()
            self.si_page.keep_view()

    def run_si(self):
        if self.si_page is not None:
            self.si_page.commit()
        out = super().run_si()
        if self.si_open:
            self.si_page.refresh()
        return out

    def export_dialog(self):
        """Strg+E: auf der Seite „SI-Aufbau“ die Word-Datei, sonst die Bilder der Auswahl."""
        return self.run_si() if self.si_open else super().export_dialog()

    # -- Kacheln ----------------------------------------------------------------------------------------
    def new_thumbs(self):
        """Seit dem Zeigen neu gezeichnete Vorschaubilder nachtragen; Kacheln, Auswahl, Fokus und Bildlauf bleiben."""
        for c in self.cards:
            path = None if c.si_only else self.thumb(c.key, c.idx, c.pred)
            if path and c.stamp_of(path) != c.stamp:
                self._thumb_queue.append((c, path))
        if self._thumb_queue:
            self._thumb_timer.start()

    def refresh(self):
        if not self.ready:                                    # erst nach dem Umbau
            self.cards, self.current = [], None
            return
        if self.__dict__.get("si_page") is not None and self.si_open:
            self.si_page.refresh()
        self.sync_formats()
        self.sync_si()
        old = self.cards[self.current].cid if self.current is not None and self.current < len(self.cards) else None
        had, self.cards, self.current, self._thumb_queue = {c.cid: c for c in self.cards}, [], None, []
        for k in self.main.export_keys():
            for i, lab, name, pred, pid in self._items(k):
                c = FigureTile(self, k, i, lab, name, pred, pid)
                path = self.thumb(k, i, pred)
                before = had.get(c.cid)
                stamp = c.stamp = c.stamp_of(path)
                if before is not None and before.image is not None and before.stamp == stamp:   # gleiches Bild: nicht neu lesen
                    c.image, c.source = before.image, path
                elif path:
                    self._thumb_queue.append((c, path))
                self.cards.append(c)
            for lab, pid in self._si_only(k):
                c = FigureTile(self, k, -1, lab, lab.split(" · ", 1)[-1], None, pid, si_only=True)
                c.stamp = None
                self.cards.append(c)
        for c in self.cards:
            c.clicked.connect(lambda _=False, c=c: self._picked(c))
        sections, used = [], []
        for sid, keys in self.segments[1:]:
            mine = [c for c in self.cards if c.key in keys]
            if not mine:
                continue
            h = self.heads.get(sid)
            if h is None:
                h = self.heads[sid] = GroupHead(self, T(sid))
            h.cards = mine
            used.append(sid)
            sections.append((h, sid, mine))
        for sid in [s for s in self.heads if s not in used]:
            h = self.heads.pop(sid)
            h.hide()
            h.deleteLater()
        self.board.set_sections(sections)
        for c in had.values():
            c.hide()
            c.deleteLater()
        self.board.setVisible(bool(sections))
        self.none.setVisible(not sections)
        self.hint.setVisible(bool(sections))
        for b in (self.b_all, self.b_none):
            b.setVisible(bool(sections))
        i = next((i for i, c in enumerate(self.cards) if c.cid == old), None)
        if i is not None:
            self.set_current(i)
        elif self.cards:
            self.cards[0].setFocusPolicy(Qt.TabFocus)
        self.sync_selection()
        if not hasattr(self, "_thumb_timer"):
            self._thumb_timer = QTimer(self, singleShot=True, interval=0, timeout=self._next_thumb)
        self._thumb_timer.start()

    def _picked(self, card):
        self._card_clicked(card, None)

    def set_current(self, i):
        """Genau eine Kachel ist ein Halt der Tab-Taste, mit den Pfeiltasten wandert er samt Fokus."""
        inside = self.area.hasFocus() or any(c.hasFocus() for c in self.cards)
        super().set_current(i)
        for c in self.cards:
            c.setFocusPolicy(Qt.TabFocus if c.current else Qt.NoFocus)
        if inside and not self.cards[i].hasFocus():
            self.cards[i].setFocus()

    def shown(self):
        return self.cards

    def sync_selection(self):
        for c in self.cards:
            c.set_selected(is_on(self.main, c.key, c.pid))
        self.sync_button()

    def sync_segments(self):
        pass                                                  # Gruppen statt Umschalter

    def _fit_segments(self):
        pass

    def sync_button(self, *_):
        if not self.ready:
            return
        super().sync_button()
        n, m = len(self.chosen()), len(self.cards)
        self.h_all.setText(T("export_n_of", n=n, m=m) if m else T("export_page"))
        self.b_all.setEnabled(n < m)
        self.b_none.setEnabled(n > 0)
        for h in self.heads.values():
            h.sync()
        k = self.counts()
        for b, o in self.out.items():
            if b != "zip":
                o.what.setText(T("ex_" + b + "_what" + ("" if k[b] != 1 else "_1"), n=k[b]) if k[b] else T("ex_nothing"))
        self.sheet.fit()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.PaletteChange and self.ready:
            for lb in self.findChildren(STYLE.SciLabel):
                if lb.property("strong") is not None:
                    P.ink(lb, "text" if lb.property("strong") else "text2")