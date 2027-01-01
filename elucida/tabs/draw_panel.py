"""Tabs mit dem Zeichner in der neuen Oberfläche. „Verbindung“: links die Zeichnung, rechts alle Angaben in einer Karte.
„Synthese“: oben das Schema über die ganze Breite, darunter links die Vorschrift mit ihrer Prüfung, rechts die Mengen."""
from xml.etree import ElementTree as ET

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QFrame, QHBoxLayout, QMenu, QSizePolicy, QSplitter, QVBoxLayout, QWidget

from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.si import lines as SI
from elucida.tabs import synthesis as SYN
from elucida.tabs.compound import CompoundTab


class DrawPanel:
    """Mischklasse: verbirgt die frühere Spalte und stellt neben die Zeichenfläche eine feste Karte."""
    SIDE_W = P.CARD_W
    FILL = False                                              # Karte füllt die Höhe (sonst so hoch wie ihr Inhalt)

    def _frame(self, title):
        """-> (Fläche links, Thema der Karte)"""
        STYLE.tidy(self)
        self.setProperty("tidied", True)
        split = STYLE.item_at(self.layout(), 0).widget()
        split.widget(0).hide()
        split.handle(1).setEnabled(False)
        page = self.preview_stack.parentWidget()
        lay = page.layout()
        lay.removeWidget(self.preview_stack)
        lay.setContentsMargins(14, P.CARD_PAD - 4, 14, 12)
        body = QHBoxLayout()
        body.setSpacing(18)
        lay.addLayout(body, 1)
        main = QWidget()
        QVBoxLayout(main).setContentsMargins(0, 0, 0, 0)
        body.addWidget(main, 1)
        side = QWidget()
        side.setFixedWidth(self.SIDE_W)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 0)
        self.card = P.Card("")
        self.card.setFixedWidth(self.SIDE_W)
        self.card.close_.hide()
        sv.addWidget(self.card)
        if self.FILL:
            self.card.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
            self.card.layout().addStretch(1)
        else:
            sv.addStretch(1)
        body.addWidget(side)
        self._body, self._side = body, side
        t = P.Topic(title)
        self.card.add(t)
        return main, t

    def _finish(self, t):
        STYLE.sci_widgets(self.card)
        self.card.show_topic(t)
        self.sync_panel()

    def sync_panel(self):
        for w in self.card.findChildren(QWidget):
            pull = getattr(w, "pull", None)
            if callable(pull):
                pull()
        self.card.refresh()

    def sync_widgets(self):
        super().sync_widgets()
        if "card" in self.__dict__:
            self.sync_panel()


class CompoundPanel(DrawPanel, CompoundTab):
    def __init__(self, main, state):
        super().__init__(main, state)
        left, t = self._frame(T("tab_compound"))
        left.layout().addWidget(self.preview_stack)
        t.field(T("compound_name"), self._mirror("name"))
        t.field(T("compound_formula"), self._mirror("formula"))
        t.field(T("molar_mass"), P.Line.on(self.ed_mw.text, self._put_mw, hint=self.ed_mw.placeholderText(), grow=False))
        t.add(P.Note(self.lbl_mw_check))
        t.add(P.Note(self.lbl_several))
        pick = P.TextButton(T("pan_struct_file"), "add", tip=T("dlg_structure"))
        pick.clicked.connect(self.choose)
        self.b_draw = P.TextButton(T("pan_draw_instead"))
        self.b_draw.clicked.connect(self.draw_instead)
        self.b_struct_off = P.IconButton("trash", T("rm_structure_tip"), danger=True)
        self.b_struct_off.clicked.connect(self.remove_structure)
        t.line(pick, self.b_draw, self.b_struct_off)

        t.head(T("compound_grp_si"))
        self.row_mp = t.field(T("compound_mp"), self._mirror("mp"))
        self._switch(t, "oil", "compound_oil", "compound_oil_tip")
        self._switch(t, "known", "compound_known", "compound_known_tip")
        self.row_lit = t.field(T("compound_lit"), self._mirror("lit"))

        t.head(T("pan_purity_by"))
        self.pur = t.add(P.Checks(self.purity_cbs.values()))
        t.field(T("purity_other"), self._mirror("purity_other"))
        t.add(P.Note(self.lbl_purity_sug))
        self.b_sug = P.TextButton(T("purity_apply"), tip=T("purity_apply_tip"))
        self.b_sug.clicked.connect(self.apply_purity_suggestion)
        self.row_sug = t.line(self.b_sug)
        t.add(P.Note(self.lbl_purity_si))

        t.head(T("pan_lab"))
        t.field(T("compound_labbook"), self._mirror("labbook"), tip=T("compound_labbook_tip"))
        t.field(T("compound_note"), self._mirror("note"), tip=T("compound_note_tip"))
        self._switch(t, "sample", "compound_sample", "compound_sample_tip")
        self.row_no = t.field(T("compound_sample_no"), self._mirror("sample_no"))
        clear = P.TextButton(T("pan_clear_compound"), "trash", tip=T("btn_clear_compound_tip"))
        clear.clicked.connect(lambda: self.main.clear_tab(self.STATE_KEY))
        t.line(clear)
        self._finish(t)

    def _mirror(self, key):
        return P.Line.of(self.fields[key])

    def _switch(self, t, key, text, tip):
        cb = self.checks[key]
        t.field(T(text), P.Toggle(cb, T(text)), tip=T(tip))

    def _put_mw(self, v):
        self.ed_mw.setText(v)
        self.ed_mw.setModified(True)                          # nur eine echte Eingabe ersetzt den gespeicherten Wert
        self.ed_mw.editingFinished.emit()

    def sync_panel(self):
        for cb in self.pur.boxes:
            cb.setChecked(cb.src.isChecked())
        c = self.main.compound
        self.row_mp.setVisible(not c.get("oil"))
        self.row_lit.setVisible(bool(c.get("known")))
        self.row_no.setVisible(bool(c.get("sample")))
        self.row_sug.setVisible(not self.btn_purity_sug.isHidden())
        self.b_draw.setVisible(not self.btn_draw.isHidden())
        self.b_struct_off.setVisible(bool(c.get("structure")))
        super().sync_panel()

    def _load_drawing(self):
        super()._load_drawing()
        if "card" in self.__dict__:
            self.sync_panel()


class _TextScroll(P._HugScroll):
    """So hoch wie sein Text bei der eigenen Breite (die Karten rechnen mit ihrer festen), höchstens `most`; dann rollt er."""

    most = 112                                                # schon vor __init__ da: Qt fragt die Höhe beim Einsetzen des Inhalts

    def __init__(self, label, most):
        inner = QWidget()                                     # der Rollbereich fragt das Layout seines Inhalts
        lay = QVBoxLayout(inner)
        lay.setContentsMargins(0, 0, 12, 0)
        lay.addWidget(label)
        super().__init__(inner)
        self.most = most

    def _high(self):
        inner = self.widget()                                 # eine Ausnahme in sizeHint stürzt in Qt ab: beim Auf- und Abbau None
        lay = inner.layout() if inner is not None else None
        return min(self.most, lay.totalHeightForWidth(max(200, self.width())) + 1) if lay is not None else 0

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.size().width() != ev.oldSize().width():
            self.updateGeometry()


class _Pages(QSplitter):
    """Meldet neue Größe und Erscheinen als Signal. Kein Ereignisfilter des Tabs auf seinen eigenen Kindern: Qt riefe ihn noch,
    während der Tab schon abgebaut wird."""
    resized = Signal()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.resized.emit()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.resized.emit()


class _Lower(QWidget):
    resized = Signal()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.resized.emit()


class SynthPanel(DrawPanel, SYN.SynthTab):
    SIDE_W, FILL = 560, True
    DRAW_H = 340                                              # Zeichner mit einer Gleichung (Werkzeuge in zwei Spalten)

    def __init__(self, main, state):
        super().__init__(main, state)
        left, t = self._frame(T("pan_syn_amounts"))
        self.txt_prev.hide()                                  # der Text steht darunter im Editor
        left.layout().addWidget(self.name_group)
        low = _Lower()                                       # Vorschrift und Mengen nebeneinander, unten bündig
        self._body.removeWidget(self._side)
        lh = QHBoxLayout(low)
        lh.setContentsMargins(0, 0, 0, 0)
        lh.setSpacing(18)
        lh.addWidget(self._text_box(), 1)
        lh.addWidget(self._side)
        sp = self.sp_main = _Pages(Qt.Vertical)
        sp.setChildrenCollapsible(False)
        sp.setHandleWidth(12)
        sp.addWidget(self.preview_stack)
        sp.addWidget(low)
        sp.setStretchFactor(0, 3)
        sp.setStretchFactor(1, 2)
        sp.setSizes([340, 390])
        self._own_split = False
        sp.splitterMoved.connect(self._split_moved)
        sp.resized.connect(self._fit_split, Qt.QueuedConnection)
        low.resized.connect(self._fit_table, Qt.QueuedConnection)
        left.layout().addWidget(sp, 1)

        t.add(self.tbl)
        self.tbl.show()
        STYLE.round_frame(self.tbl)
        add, self.b_scheme = P.TextButton(T("pan_syn_add"), "add", soft=True), P.TextButton(T("pan_syn_from_scheme"), tip=T("syn_from_scheme_tip"))
        add.clicked.connect(self._add_and_edit)
        self.b_scheme.clicked.connect(self.rows_from_scheme)
        self.b_add = add
        t.line(add, self.b_scheme)
        self.f_per = t.field(T("syn_per"), P.Stepper(self.sp_per), tip=T("syn_per_tip"))
        r = self.row_box = t.add(P.Topic())
        self.h_row = r.head("")
        self.h_row.setTextFormat(Qt.RichText)
        self.roles = P.Select(None)
        for ro in SYN.ROLES:
            self.roles.addItem(T("syn_role_" + ro), ro)
        self.roles.activated.connect(lambda _i: self.role_changed(self._row(), self.roles.currentData()))
        r.field(T("syn_col_role"), self.roles)
        for key, text, hint in (("M", T("syn_col_M"), "C18H18N2O"), ("rho", T("pan_density"), "0.789"), ("c_M", T("pan_conc1"), "2.5")):
            r.field(text, P.Line.on(lambda key=key: self._cell(key), lambda v, key=key: self._put_cell(key, v), hint=hint, grow=False))
        put, off = P.TextButton(T("pan_syn_into_text"), tip=T("syn_insert_tip")), P.TextButton(T("pan_syn_drop"), "trash")
        put.clicked.connect(self._put_amounts)
        off.clicked.connect(self.remove_row)
        r.line(put, off)

        self.tbl.itemSelectionChanged.connect(self.sync_panel)
        self._finish(t)
        self._fit_table()
        self.update_preview()

    # -- Vorschrift --------------------------------------------------------------------------------------------
    def _text_box(self):
        box = QFrame()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        h = QHBoxLayout()
        h.setSpacing(6)
        self.lb_head = P.label("", "text", strong=True)
        self.lb_head.setTextFormat(Qt.RichText)
        h.addWidget(self.lb_head, 1)
        for b in SYN.format_buttons(self.ed_proc) + [SYN.symbol_button(self.ed_proc)]:
            b.setFixedHeight(STYLE.CONTROL_H)
            h.addWidget(b)
        h.addWidget(self.btn_gp)
        self.b_more = P.IconButton("dots", T("pan_more"))
        self.b_more.clicked.connect(self._more)
        h.addWidget(self.b_more)
        v.addLayout(h)
        self.ed_proc.setMaximumHeight(16777215)
        self.ed_proc.setMinimumHeight(110)
        v.addWidget(self.ed_proc, 1)
        self.h_check = P.label(T("pan_syn_check"), "text", strong=True)
        v.addWidget(self.h_check)
        self.lbl_check.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.check_scroll = _TextScroll(self.lbl_check, 112)   # viele Reagenzien: rollt, statt den Text zu verdrängen
        v.addWidget(self.check_scroll)
        return box

    def _more(self):
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        m.setToolTipsVisible(True)
        m.addAction(T("pan_syn_join"), self.join_lines).setToolTip(T("syn_join_lines_tip"))
        m.addAction(T("syn_scheme_pick"), self.pick_scheme)
        if self.st.get("scheme"):
            m.addAction(STYLE.icon("trash"), T("rm_file_named", name=T("rm_scheme")), self.remove_scheme)
        m.addSeparator()
        m.addAction(STYLE.icon("trash"), T("btn_clear_tab"), lambda: self.main.clear_tab(self.STATE_KEY))
        m.popup(self.b_more.mapToGlobal(self.b_more.rect().bottomLeft()))

    def update_preview(self):
        super().update_preview()
        if "lb_head" in self.__dict__:
            self.lb_head.setText(T("pan_syn_of", name=SI.chem_html(self.compound_name())))
            self.txt_prev.hide()

    # -- Mengen ------------------------------------------------------------------------------------------------
    def _row(self):
        r = self.tbl.currentRow()
        return r if 0 <= r < len(self.st["reagents"]) and self.tbl.selectedIndexes() else -1

    def _cell(self, key):
        r = self._row()
        return str(self.st["reagents"][r].get(key) or "") if r >= 0 else ""

    def _put_cell(self, key, v):
        r = self._row()
        if r >= 0:
            self.tbl.item(r, SYN.COLS.index(key)).setText(v)

    def _put_amounts(self):
        """An die Schreibmarke; steht sie noch am Anfang des Textes (nie hineingeklickt), dann ans Ende."""
        cur = self.ed_proc.textCursor()
        if cur.atStart():
            cur.movePosition(QTextCursor.End)
            self.ed_proc.setTextCursor(cur)
        self.insert_amounts()

    def _add_and_edit(self):
        self.add_row()
        r = self.tbl.rowCount() - 1
        self.tbl.setCurrentCell(r, 0)
        self.tbl.editItem(self.tbl.item(r, 0))

    def fill_table(self):
        """Die gewählte Zeile bleibt gewählt, wenn die Tabelle nach einer Eingabe neu gefüllt wird."""
        r, c = self._row(), self.tbl.currentColumn()
        super().fill_table()
        if 0 <= r < self.tbl.rowCount():
            self.tbl.blockSignals(True)
            self.tbl.setCurrentCell(r, max(0, c))
            self.tbl.blockSignals(False)
        if "card" in self.__dict__:
            self.sync_panel()
            self._fit_table()

    def _split_moved(self, *_):
        self._own_split = True

    def _drawing_saved(self, path):
        self._saving = True
        try:
            super()._drawing_saved(path)
        finally:
            self._saving = False

    def set_scheme(self, p):
        old = self.st.get("scheme")
        super().set_scheme(p)
        if self.st.get("scheme") != old and not self.__dict__.get("_saving"):
            self._fit_split()

    def _fit_split(self):
        """Höhe des Zeichners: für eine Gleichung niedrig, mehr nur, wenn auf dem Pfeil etwas Großes steht; leer genug zum
        Zeichnen. Nicht beim Speichern (die Ansicht spränge unter der Hand), und nie mehr, sobald man selbst gezogen hat."""
        sp = self.sp_main
        full = sp.height()
        if self._own_split or full < 200 or not sp.isVisible():
            return
        want, p = 0.45 * full, self.st.get("scheme")
        if p and str(p).lower().endswith(".cdxml") and PRJ.cdxml_has_content(p):
            from elucida.app.demo import cdxml_extent
            try:
                x0, y0, x1, y1 = cdxml_extent(ET.parse(p).getroot())
                k = min(1.3, 0.86 * (self.preview_stack.width() - 208) / max(1.0, x1 - x0))
                want = self.DRAW_H + max(0.0, (y1 - y0) * k - 90)
            except Exception:                                 # unlesbares Schema: der Zeichner sagt es, hier nur die Höhe
                want = self.DRAW_H
        want = int(min(max(want, self.DRAW_H), 0.6 * full))
        if abs(sp.sizes()[0] - want) > 4:
            sp.setSizes([want, full - sp.handleWidth() - want])

    def _fit_table(self):
        """Viele Reagenzien: nur die Tabelle rollt, Kopfzeile und „Zeile“ bleiben stehen (nicht Karte und Tabelle
        ineinander). So hoch wie ihre Zeilen, höchstens bis über die Knöpfe, mindestens drei Zeilen."""
        if "b_add" not in self.__dict__:
            return
        head, row = self.tbl.horizontalHeader().sizeHint().height() + 2, STYLE.CHECK_ROW_H
        top = self.tbl.mapTo(self.card, QPoint(0, 0)).y() + self.card.scroll.verticalScrollBar().value()
        free = self.card.height() - top - self.b_add.sizeHint().height() - self.f_per.sizeHint().height() - P.ROW_GAP - 36
        self.tbl.setFixedHeight(min(head + max(len(self.st.get("reagents") or ()), 3) * row, max(free, head + 3 * row)))

    def row_menu(self, row, button):
        self.tbl.setCurrentCell(row, 0)
        menu = QMenu(self)
        menu.setAttribute(Qt.WA_DeleteOnClose)
        for role in SYN.ROLES:
            a = menu.addAction(T("syn_role_" + role), lambda r=role: self.role_changed(row, r))
            a.setCheckable(True)
            a.setChecked((self.st["reagents"][row].get("role") or "reagent") == role)
        menu.addSeparator()
        menu.addAction(T("pan_syn_into_text"), self._put_amounts)
        menu.addAction(STYLE.icon("trash"), T("pan_syn_drop"), self.remove_row)
        menu.popup(button.mapToGlobal(button.rect().bottomLeft()))

    def update_check(self):
        super().update_check()
        if "h_check" in self.__dict__:
            self._show_check()

    def _show_check(self):
        on = not self.lbl_check.isHidden()
        self.h_check.setVisible(on)
        self.check_scroll.setVisible(on)

    def sync_panel(self):
        r = self._row()
        self.row_box.setVisible(r >= 0)
        if r >= 0:
            row = self.st["reagents"][r]
            self.h_row.setText(SI.chem_name_html(str(row.get("name") or "")) or T("pan_syn_unnamed"))
            self.roles.setCurrentIndex(max(0, self.roles.findData(row.get("role") or "reagent")))
        self.b_scheme.setVisible(self.btn_from_scheme.isEnabled())
        self._show_check()
        super().sync_panel()
