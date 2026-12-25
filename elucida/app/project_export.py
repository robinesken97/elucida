"""Reiter „Export“ der Projektseite mit der neuen Oberfläche (Schalter wie `panel.py`), gestaltet wie der Export-Tab der
Verbindung: links jede Verbindung mit der Zahl ihrer Abbildungen in der SI und
dem Schalter „Datensatz“, rechts eine Karte mit Gesamt-SI und Datensätzen. Einstellungen, Dateien und Schreiben kommen
unverändert aus `PublicationExportPage`, `WholeSICard` und `DatasetsCard`; deren Felder bleiben die Träger."""
from pathlib import Path

from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPen
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QStackedWidget, QVBoxLayout, QWidget

from elucida.app import outputs as C
from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import publication as PUB
from elucida.app import style as STYLE
from elucida.app import welcome as WEL
from elucida.app.i18n import T
from elucida.app.outputs import Output, Sheet, scroll
from elucida.app.publication_export import PublicationExportPage

IN = STYLE.COL_PAD
STEP = 4                                # so viele Verbindungen liest ein Schritt, dazwischen reagiert die Seite


class PackRow(QAbstractButton):
    """Verbindung: Struktur, Name, Abbildungen in der SI, ob im Datensatz. Klick öffnet ihren Export-Tab."""
    opened = Signal(str)

    def __init__(self, page, path):
        super().__init__()
        self.path, self.info, self.image, self.count = path, None, None, None
        self.setFixedHeight(66)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda: self.opened.emit(self.path))
        self.sw = P.Toggle(None, T("pe_pack"), self)
        self.sw.setToolTip(T("pub_exp_zip_tip"))
        self.sw.toggled.connect(lambda on: page.set_pack([path], on))

    def title(self):
        return self.info["name"] if self.info else Path(self.path).name

    def note(self):
        figs = "" if self.count is None else T("pe_figs_1" if self.count == 1 else "pe_figs", n=self.count) if self.count else T("pe_figs_0")
        return " · ".join(x for x in (figs, "" if self.sw.isChecked() else T("pe_not_in_pack")) if x)

    def set_info(self, info, count):
        if info != self.info:
            self.image = QImage(info["thumb"]) if info and info["thumb"] else None
        self.info, self.count = info, count
        self.sync()

    def sync(self):
        self.setToolTip(T("pub_exp_tile_tip", name=self.title()))
        self.setAccessibleName(f"{self.title()}, {self.note()}")
        self.sw.setAccessibleName(f"{self.title()}: {T('pe_pack')}")
        self.update()

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.click()
        super().keyPressEvent(ev)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.sw.move(self.width() - P.SWITCH_W - 12, 21)

    def paintEvent(self, _ev):
        c, p, on = STYLE.colors(), P._painter(self), self.sw.isChecked()
        p.setPen(QPen(QColor(c["accent" if self.hasFocus() else "control" if self.underMouse() else "border"]), 1.5 if self.hasFocus() else 1))
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 11, 11)
        dark, ground = C.paper()
        pic = QRect(7, 7, 72, 52)
        p.setPen(QPen(QColor(c["border"]), 1))
        p.setBrush(ground)
        p.drawRoundedRect(QRectF(pic).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
        if self.image is not None and not self.image.isNull():
            pm = C.scaled(self.image, 62, 42, self.devicePixelRatioF(), dark)
            s = pm.deviceIndependentSize()
            p.drawPixmap(QPointF(pic.x() + (72 - s.width()) / 2, pic.y() + (52 - s.height()) / 2), pm)
        elif self.info is not None:                           # ohne Struktur: Kürzel wie in der Tabelle „Verbindungen“
            p.setFont(C.font(self, 13, QFont.DemiBold))
            p.setPen(QColor(c["text2"]))
            p.drawText(pic, Qt.AlignCenter, self.title()[:3])
        w = self.width() - 90 - P.SWITCH_W - 22
        p.setPen(QColor(c["text" if on else "text2"]))
        p.setFont(C.font(self, 13, QFont.DemiBold))
        p.drawText(QRect(90, 13, w, 20), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(self.title(), Qt.ElideRight, w))
        p.setPen(QColor(c["text2"]))
        p.setFont(C.font(self, 12))
        p.drawText(QRect(90, 33, w, 18), Qt.AlignLeft | Qt.AlignVCenter, p.fontMetrics().elidedText(self.note(), Qt.ElideRight, w))


class PackHead(QWidget):
    """Überschrift einer Gruppe: wie viele im Datensatz sind, alle oder keine davon."""

    def __init__(self, page, title):
        super().__init__()
        self.rows, self.title = [], title
        self.setFixedHeight(32)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(10)
        self.n = P.label("", "text2")
        self.b = P.TextButton("")
        self.b.clicked.connect(lambda: page.set_pack([r.path for r in self.rows], not all(r.sw.isChecked() for r in self.rows)))
        lb = P.label(title, "text", strong=True)
        lb.setFont(C.font(lb, 14, QFont.DemiBold))
        h.addWidget(lb)
        h.addWidget(self.n)
        h.addWidget(self.b)
        h.addStretch(1)

    def sync(self):
        k = sum(r.sw.isChecked() for r in self.rows)
        self.n.setText(T("pe_in_pack", n=k, m=len(self.rows)))
        self.b.setText(T("export_select_none" if k == len(self.rows) else "export_select_all"))
        self.b.setAccessibleName(f"{self.title}: {self.b.text()}")
        self.b.updateGeometry()


class ProjectExport(PublicationExportPage):
    ready = False

    def __init__(self, page):
        super().__init__(page)
        lay = self.layout()
        while lay.count():                                    # bisherige Anordnung: verborgen als Träger
            w = lay.takeAt(0).widget()
            w.hide()
        self.rows, self.heads, self.todo = {}, {}, []
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 2, 8, 20)
        self.board = C.Board(300)
        lv.addWidget(self.board)
        self.none = P.label(T("pub_empty"), "text2")
        self.none.setWordWrap(True)
        self.none.setAlignment(Qt.AlignCenter)
        self.none.setContentsMargins(0, 90, 0, 0)
        lv.addWidget(self.none)
        lv.addStretch(1)
        self.sheet = Sheet()
        v = QVBoxLayout(self.sheet)
        v.setContentsMargins(0, 4, 0, 4)
        v.setSpacing(0)
        si, dp = self.si_card, self.dp_card
        self.o_si = Output(T("pub_si"), si.export, True, main=True)
        self.o_si.b.setToolTip(T("pub_si_tip"))
        self.o_dp = Output(T("pub_exp_dp_grp"), dp.export)
        self.o_dp.b.setToolTip(T("pub_datapack_tip"))
        for o in (self.o_si, self.o_dp):
            v.addWidget(o)
        from elucida.app.si_cards import file_select
        self.sel_files = file_select(self.main)
        self._field(self.o_si, T("si_files_label"), self.sel_files)
        self._field(self.o_si, T("pub_si_template"), P.Select(si.cmb_tpl, P.WIDE_W))
        self._sub(self.o_si, T("pub_si_sections"))
        self.o_si.v.addWidget(P.Checks(si.cbs.values()))
        self._sub(self.o_si, T("pub_exp_options"))
        self.o_si.v.addWidget(P.Checks((si.cb_toc, si.cb_methods, si.cb_groups)))
        self.sel_paths = P.Select(si.cmb_paths, P.WIDE_W, {k: T("pe_paths_" + k) for k in ("off", "before", "after")})
        self._field(self.o_si, T("pub_exp_paths"), self.sel_paths)
        si.cbs["dft"].toggled.connect(lambda *_: self._sync_paths())
        self.lbl_kinds = self._sub(self.o_dp, T("pub_dp_groups"))
        self.kinds = P.Checks(dp.cb_groups.values())
        self.o_dp.v.addWidget(self.kinds)
        self._sub(self.o_dp, T("pub_exp_options"))
        self.extras = P.Checks((dp.cb_text, dp.cb_readme, dp.cb_fid))
        self.o_dp.v.addWidget(self.extras)
        self._sub(self.o_dp, T("dp_codes"))
        dp.tbl.setParent(None)
        dp.tbl.setHorizontalHeaderLabels([T("dp_code"), T("pe_in_names"), T("dp_code_text")])
        dp.tbl.setProperty("fieldw", None)
        dp.tbl.setMinimumWidth(0)
        dp.tbl.setMaximumWidth(16777215)
        self.o_dp.v.addWidget(dp.tbl)
        b = P.TextButton(T("dp_code_add"), "add")
        b.clicked.connect(lambda: dp.tbl.insertRow(dp.tbl.rowCount()))
        self.o_dp.v.addWidget(b)
        self.b_dir = C.Button(T("pe_dir"), "open")
        self.b_dir.clicked.connect(dp._choose_dir)
        dp.ed_dir.textChanged.connect(self.b_dir.setToolTip)
        self.lbl_dir = WEL.ElidedLabel("")
        P.ink(self.lbl_dir, "text2")
        dp.ed_dir.textChanged.connect(self._sync_dir)
        h = QHBoxLayout()
        h.setSpacing(10)
        h.addWidget(self.lbl_dir, 1)
        h.addWidget(self.b_dir)
        self.o_dp.v.addLayout(h)
        side = QWidget()
        side.setMaximumWidth(P.CARD_W)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 16)
        sv.addWidget(self.sheet)
        sv.addStretch(1)
        self.side = scroll(side)
        self.side.setFixedWidth(P.CARD_W + 10)
        files = QWidget()
        fh = QHBoxLayout(files)
        fh.setContentsMargins(IN, 0, IN, 0)
        fh.setSpacing(14)
        fh.addWidget(scroll(left), 1)
        fh.addWidget(self.side)
        # Umschalter „Dateien | SI-Aufbau“ wie im Tab „Export“ einer Verbindung
        self.si_project, self.si_page = None, None
        self.seg_page = P.Segment([""])
        self.seg_page.set_items([T("si_files"), T("si_build")], 0)
        self.seg_page.changed.connect(self.show_page)
        self.si_head = P.label(T("si_page_hint_pub"), "text2")
        self.si_head.hide()
        self.b_check = P.TextButton("", "alert")
        self.b_check.clicked.connect(lambda: self.si_page.show_check())
        self.b_check.hide()
        top = QHBoxLayout()
        top.setContentsMargins(IN + 2, 10, IN, 10)
        top.setSpacing(12)
        for w in (self.si_head, None, self.b_check, self.seg_page):
            top.addStretch(1) if w is None else top.addWidget(w)
        self.stack = QStackedWidget()
        self.stack.addWidget(files)
        col = QVBoxLayout()
        col.setSpacing(0)
        col.addLayout(top)
        col.addWidget(self.stack, 1)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(col, 1)
        self.reader = QTimer(self, interval=0)
        self.reader.timeout.connect(self._read_step)
        self.ready = True

    # -- Seite „SI-Aufbau“ ------------------------------------------------------------------------------------
    @property
    def si_open(self):
        return self.si_page is not None and self.stack.currentWidget() is self.si_page

    def set_publication(self, pdir):
        """Anderes Projekt: sein Dokument, die Seite bleibt offen, wenn sie es war."""
        from elucida.app import si_doc as SIDOC
        if self.si_page is not None and self.pdir is not None:
            self.si_page.commit()
            self.si_page.keep_view()
        if pdir and (self.si_project is None or self.si_project.pdir != Path(pdir)):
            try:
                self.si_project = SIDOC.of(self.main, pdir)
            except ValueError:                                # nicht lesbar: die Seite nennt den Grund, geschrieben wird nichts
                self.si_project = None
        self.si_card.project = self.si_project if pdir else None
        super().set_publication(pdir)
        self.si_card.sync_sections()
        if self.ready and pdir:
            v = self.main.__dict__.get("_si_view_pub")
            self.show_page(1 if v and v["open"] and v["dir"] == str(self.pdir) else 0)

    def show_page(self, i):
        if i == 1 and self.pdir is None:
            i = 0
        if i == 1 and self.si_page is None:
            from elucida.app.si_whole import WholeSource
            from elucida.tabs.si_panel import SiPage
            self.si_page = SiPage(WholeSource(self))
            self.si_page.changed.connect(self.si_card.sync_sections)
            self.si_page.checked.connect(self._checked)
            self.stack.addWidget(self.si_page)
        self.seg_page.set_current(i, tell=False)
        if self.si_page is not None:
            if i == 0 and self.si_open:
                self.si_page.commit()
            if self.pdir is not None:
                self.si_page.view["open"] = i == 1
        self.stack.setCurrentIndex(i)
        self.si_head.setVisible(i == 1)
        self.b_check.setVisible(i == 1 and bool(self.b_check.text()))
        if i == 1 and self.isVisible():
            self._fill_page()
        if self.__dict__.get("page") is not None and hasattr(self.page, "export_page"):
            self.page.sync_main_button()
            self.main._update_undo_actions()

    def _fill_page(self):
        self.si_page.refresh()
        QTimer.singleShot(0, self.si_page, self.si_page.restore_view)

    def _checked(self, n):
        self.b_check.setText(T("si_check_n", n=n) if n else "")
        self.b_check.updateGeometry()
        self.b_check.setVisible(bool(n) and self.si_open)

    def export_si(self):
        """„Gesamt-SI“ oben rechts auf der Seite „SI-Aufbau“."""
        self.si_page.commit()
        path = self.si_card.export(structure=True)
        if self.main.pub_page.export_page.si_open and self.main.pub_page.export_page.pdir is not None:
            self.main.pub_page.export_page._fill_page()       # erst jetzt gibt es alle Teile, auch Vergleiche und Pfade
        return path

    def undo(self, d):
        """Rückgängig (−1) bzw. Wiederholen (1) im Aufbau des Projekts."""
        self.si_page.commit()
        if self.si_project.undo() if d < 0 else self.si_project.redo():
            self.si_card.sync_sections()
            self.si_page.refresh()
            self.main._update_undo_actions()

    def can_undo(self, d):
        return self.si_project is not None and self.si_project.can(d)

    def hideEvent(self, ev):
        super().hideEvent(ev)
        if self.si_page is not None and self.pdir is not None:
            self.si_page.commit()
            self.si_page.keep_view()

    @staticmethod
    def _sub(o, text):
        lb = P.label(text, "text2")
        lb.setContentsMargins(0, 3, 0, 0)
        o.v.addWidget(lb)
        return lb

    @staticmethod
    def _field(o, text, w):
        h = QHBoxLayout()
        h.addWidget(P.label(text, "text2"), 1)
        w.setAccessibleName(text)
        h.addWidget(w)
        o.v.addLayout(h)

    def _sync_dir(self, text):
        self.lbl_dir._full = WEL.short_path(text)
        self.lbl_dir.setToolTip(text)
        self.lbl_dir.setText(self.lbl_dir.fontMetrics().elidedText(self.lbl_dir._full, Qt.ElideMiddle, max(10, self.lbl_dir.width())))

    def _sync_paths(self):
        self.sel_paths.setEnabled(self.si_card.cmb_paths.isEnabled())

    # -- Verbindungen -----------------------------------------------------------------------------------
    def fill(self):
        if not self.ready:
            return
        data = PUB.load(self.pdir) if self.pdir else {"groups": []}
        groups = [(g, [str(d) for d in ds]) for g, ds in (PUB.grouped(self.pdir) if self.pdir else [])]
        dirs = [d for _g, ds in groups for d in ds]
        for d in [d for d in self.rows if d not in dirs]:
            r = self.rows.pop(d)
            r.hide()
            r.deleteLater()
        for d in dirs:
            if d not in self.rows:
                r = self.rows[d] = PackRow(self, d)
                r.opened.connect(self.open_compound)
            self._check(self.rows[d], PUB.pack_on(self.pdir, d, data))
        for h in self.heads.values():
            h.hide()
            h.deleteLater()
        self.heads, sections = {}, []
        for g, ds in groups:
            mine = [self.rows[d] for d in ds]
            if mine:
                h = self.heads[g] = PackHead(self, g if g is not None else T("group_none") if data["groups"] else T("pub_compounds"))
                h.rows = mine
                sections.append((h, g, mine))
        self.board.set_sections(sections)
        self.none.setVisible(not sections)
        self.o_si.b.setEnabled(bool(self.rows))
        self.o_si.what.setText(T("pe_si_what", n=len(self.rows)))
        self._sync_paths()
        self.sync_rows()
        self.sync_dp_button()
        QTimer.singleShot(0, self, self._read_files)

    @staticmethod
    def _check(row, on):
        row.sw.blockSignals(True)
        row.sw.setChecked(on)
        row.sw.blockSignals(False)
        row.sw.update()
        row.sync()

    def sync_rows(self):
        """Struktur, Name und Zahl der Abbildungen lesen: erst, wenn die Seite zu sehen ist, und in kleinen Schritten."""
        self.todo = list(self.rows)
        if self.isVisible():
            self.reader.start()

    def _read_step(self):
        from elucida.tabs.compound import SI_FIG_KEYS
        now, self.todo = self.todo[:STEP], self.todo[STEP:]
        if not self.todo:
            self.reader.stop()
        for d in (d for d in now if d in self.rows):
            info, n = WEL.project_info(d), None
            if info is not None:
                try:
                    ex = (PRJ.read_yaml(PRJ.project_file(d).read_text(encoding="utf-8")) or {}).get("export") or {}
                    off = set(ex["si_off"]) if "si_off" in ex else self.main.legacy_si_off()      # wie beim Öffnen (B2)
                    n = len(({WEL.TAB_OF.get(b) for b in info["badges"]} & set(SI_FIG_KEYS)) - off)
                except Exception:                             # unlesbar: Zeile bleibt, ohne Zahl
                    pass
            self.rows[d].set_info(info, n)

    def set_pack(self, dirs, on):
        if self.pdir is None:
            return
        PUB.set_pack_on(self.pdir, dirs, on)
        for d in map(str, dirs):
            if d in self.rows:
                self._check(self.rows[d], on)
        self.dp_card._update()
        self.sync_dp_button()

    def sync_dp_button(self):
        if not self.ready:
            return
        on = sum(r.sw.isChecked() for r in self.rows.values())
        for h in self.heads.values():
            h.sync()
        dp = self.dp_card
        full = dp.plans is None or any(it.on for p in dp.selected_plans() for it in p.items)
        self.o_dp.b.setEnabled(bool(on) and full)
        self.o_dp.what.setText(dp.lbl_size.text() if dp.plans is not None and full else T("pe_in_pack", n=on, m=len(self.rows)))
        self.kinds.show_only(lambda cb: dp.plans is not None and not cb.isHidden())      # Datenarten, die es im Projekt gibt
        self.extras.show_only(lambda cb: not cb.isHidden())
        self.lbl_kinds.setVisible(not self.kinds.isHidden())
        self.sheet.fit()

    def showEvent(self, ev):
        super().showEvent(ev)
        if self.ready and self.si_open and self.pdir is not None:
            self._fill_page()
        if self.todo:
            self.reader.start()
        QTimer.singleShot(0, self, self._read_files)

    def _read_files(self):
        if self.pdir is not None and self.isVisible() and self.dp_card.plans is None:
            self.dp_card.load()                               # Laborkürzel und Größe (wie bisher beim Zeigen der Karte)
            self.sync_dp_button()

    def open_compound(self, d):
        super().open_compound(Path(d))

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.PaletteChange and self.ready:
            for lb in self.sheet.findChildren(STYLE.SciLabel) + self.board.findChildren(STYLE.SciLabel) + [self.lbl_dir, self.none]:
                P.ink(lb, "text" if lb.property("strong") else "text2")
