"""IR + EA in der neuen Oberfläche: IR, Rechnung und Raman sind Chips, die man ein- und ausblendet (übereinander, sobald beide
an sind). „Banden“ zeigt die Liste, darunter die fertige Zeile; die gewählte Bande ist im Bild markiert. „EA“ geht immer, auch
ohne Spektrum. Rechnung, Zustand, Abbildung und Export kommen unverändert aus `IRMSTab`."""
from pathlib import Path

from matplotlib.transforms import Bbox
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QAbstractItemView, QGridLayout, QLabel, QSizePolicy, QWidget

from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.si import lines as SI
from elucida.tabs.hand_panel import Slot, SlotPanelTab
from elucida.tabs.ir_ea import IR_OWN, IRMSTab
from elucida.tabs.raman_blank import BlankRows
from elucida.tabs.ea_report import EaReport


class EaGrid(QWidget):
    """Je Element: berechnet, gefunden, auf Wunsch eine zweite Messung, Δ (über 0.4 % in der Warnfarbe)."""

    def __init__(self, tab):
        super().__init__()
        self.tab, self.rows, self.second = tab, {}, False
        g = self.g = QGridLayout(self)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(8)
        g.setVerticalSpacing(2 * P.ROW_GAP + 1)
        self.heads = [P.label(x, "text2") for x in ("%", T("ea_calc"), T("ea_found"), T("ea_chk_found2"), "Δ")]
        for c, lb in enumerate(self.heads):
            lb.setAlignment(Qt.AlignCenter if c else Qt.AlignLeft | Qt.AlignVCenter)
            g.addWidget(lb, 0, c)
        self.heads[4].setToolTip(T("pan_ea_mean"))
        for r, el in enumerate(SI.EA_ELEMENTS, 1):
            name, calc, delta = P.label(el, "text", strong=True), P.label("", "text"), P.label("", "text", strong=True)
            a, b = tab.at(*(P.Entry(ed[el], T("pan_enter"), 78) for ed in (tab.ea_found_ed, tab.ea_found2_ed)))
            for x in (a, b):
                x.spin.setAlignment(Qt.AlignCenter)
            for c, w in enumerate((name, calc, a, b, delta)):
                if c in (1, 4):
                    w.setAlignment(Qt.AlignCenter)
                g.addWidget(w, r, c)
            P.name_fields(f"{el}, {T('ea_found')}", [a])
            P.name_fields(f"{el}, {T('ea_chk_found2')}", [b])
            self.rows[el] = (name, calc, a, b, delta)
        for c in (1, 4):
            g.setColumnStretch(c, 1)

    def paintEvent(self, ev):
        super().paintEvent(ev)
        p, c = QPainter(self), QColor(STYLE.colors()["hair"])
        for a, *_x in [r for r in self.rows.values() if r[0].isVisible()][1:]:
            p.fillRect(QRect(0, self.g.cellRect(self.g.getItemPosition(self.g.indexOf(a))[0], 0).top() - P.ROW_GAP - 1, self.width(), 1), c)

    def pull(self, *_):
        t, got = self.tab, {r[0]: r for r in getattr(self.tab, "_ea_rows", None) or []}
        self.second = "ea2" in t.pview["folds"] or bool(t.st.get("ea_found2"))
        self.heads[3].setVisible(self.second)
        for el, (name, calc, a, b, delta) in self.rows.items():
            c = t.ea_calc_lbl[el].text()
            on = c != "–" or not (a.is_open() and b.is_open())         # Element der Formel; Eingetragenes verschwindet nie
            for w in (name, calc, a, delta):
                w.setVisible(on)
            b.setVisible(on and self.second)
            calc.setText(c)
            r = got.get(el)
            delta.setText(core.fmt_num(r[5], 2, sign=True) if r else "")
            delta.setStyleSheet(f"color: {STYLE.colors()['text'] if not r or r[6] is not False else STYLE.colors()['warn']}; "
                                "background: transparent; font-weight: 600;")


class IRMSPanel(BlankRows, EaReport, SlotPanelTab, IRMSTab):
    OPEN = "bands"
    SLOTS = (Slot("ir", "ir_group", ("ir_file", "ir_pdf", "ir_doc"), "ir_color"),
             Slot("calc", "pan_ir_calc", ("irc_file",), "irc_color"),
             Slot("raman", "raman_card", ("ram_file",), "ram_color"))
    LOOK = SlotPanelTab.LOOK + ("struct",)
    TOPIC_PAGES = {"assign": ("irc",)}

    def prepare(self):
        super().prepare()
        self.done(self.cmb_ram_view, self.tbl_ea, self.cb_yauto, self.sp_ymin, self.sp_ymax2)   # Chips, Raster, Achsen

    def is_empty(self):
        """Die Elementaranalyse braucht kein Spektrum."""
        return False

    def own_pages(self):
        return {"irc": self.grp_irc_res}

    def _sync_pages(self):
        super()._sync_pages()
        have = bool(self.filled())
        if have and not self.__dict__.get("_had_file", have) and self.pview["open"] == "ea" and not getattr(self, "_ea_rows", None):
            self.pview["open"] = self.pview["opens"][""] = "bands"     # erstes Spektrum: seine Banden, nicht die leere Elementaranalyse
            self.show_topic("bands", save=False)
        self._had_file = have
        self.btn_files.setVisible(bool(self.filled()))        # leer: der große Knopf der Anleitung genügt

    def _stored(self, page):
        key = super()._stored(page)
        return "ea" if key == "bands" and page == "" and not self.filled() else key

    # -- Dateien ------------------------------------------------------------------------------------------
    def slot_pick(self, key):
        {"ir": self.choose_ir, "calc": self.choose_calc, "raman": self.choose_raman}[key]()

    def add_slot(self, key):
        """Neu geladen und doch nicht im Bild (die andere Messung ist gewählt): dazu zeigen."""
        super().add_slot(key)
        if self.slot_shown(key) is False:
            self.slot_show(key, True)

    def slot_clear(self, key):
        done = self.set_calc(None) if key == "calc" else self.clear_ir() if key == "ir" else self.set_raman(None)
        if done and not self.filled():
            self.pview["open"] = self.pview["opens"][""] = "ea"   # was ohne Spektrum bleibt
        return done

    def slot_swatch(self, key):
        return {"ir": self.btn_ircolor, "calc": self.btn_irc_color, "raman": self.btn_ram_color}[key]

    # Was die Datei nicht sagt: mehrere Spektren, Transmission oder Absorbanz, Bedeutung des Kommas (formats/ir_any)
    def _ir_questions(self, t):
        self._ir_asks = {}
        for k, text in (("block", "irx_which"), ("dec", "irx_dec"), ("kind", "irx_quantity")):
            s = P.Select(None, P.WIDE_W)
            s.picked.connect(lambda v, k=k: self.set_ir_opt(**{k: v}))
            self._ir_asks[k] = (t.field(T(text), s), s)
        t.add(P.Note(self._ir_ask_text, css=STYLE.NOTE_CSS))
        t.add(P.Note(lambda: T("irx_scaled") if (self.raw_spectrum() or {}).get("scaled") else ""))

    def _ir_file(self):
        """Gelesene Datei oder None (keine, unlesbar)."""
        p = self.st.get("ir_file")
        try:
            return self.ir_read() if p and Path(p).exists() else None
        except (OSError, ValueError):
            return None

    def _ir_ask_text(self):
        r = self._ir_file()
        if r is None or r["sp"] is not None:
            return ""
        opts = self.st.get("ir_opts") or {}
        k = next(k for k in ("block", "dec", "kind") if k in r["asks"] and k not in opts)
        return T("irx_ask_" + k)

    def _sync_ir_questions(self):
        r, opts = self._ir_file(), self.st.get("ir_opts") or {}
        asks = r["asks"] if r else {}
        items = {"block": lambda: [(t, i) for i, t in asks["block"]], "dec": lambda: [(T("irx_dec_comma"), ","), (T("irx_dec_point"), ".")],
                 "kind": lambda: [(T(f"irx_{k}" + ("" if r["x_unit"] else "_wn")), k) for k in asks["kind"]]}
        for k, (row, s) in self._ir_asks.items():
            row.setVisible(k in asks)
            if k in asks:
                s.set_items([(T("lab_choose"), None)] + items[k]())
                s.show_data(opts.get(k))

    def slot_warn(self, key):
        if key == "ir" and self._ir_ask_text():
            return self._ir_ask_text()
        if key == "ir" and self.pdf_error():
            return T("ir_pdf_curve_none", e=self.pdf_error())
        if key == "ir" and self.raw_uncorrected():
            return T("ir_base_hint")
        if key == "calc" and self.st.get("irc_file") and self.calc_modes() is None:
            e = self.main.extra_cache.get(("irmodes", self.st["irc_file"]))
            return T("ir_calc_bad", e=e if isinstance(e, str) else "")
        if key == "raman" and self.blank().get("file") and self.blank_spectrum() is None:
            return T("rb_unreadable")
        return T("raman_unreadable") if key == "raman" and self.st.get("ram_file") and self.raman_spectrum() is None else ""

    def _shown(self):
        """(Spektren im Bild, vorhandene Spektren)"""
        have = {k for k, sp in (("ir", self.spectrum()), ("raman", self.raman_spectrum())) if sp is not None}
        view = self.st.get("ram_view", "ir")
        want = {"ir", "raman"} if view == "stack" else {view}
        return (want & have if view == "ir" or "raman" in have else have & {"ir"}), have

    def slot_shown(self, key):
        got, have = self._shown()
        return None if key not in have or got == have == {key} else key in got

    def slot_show(self, key, on):
        got, have = self._shown()
        want = got | {key} if on else (got - {key}) or have - {key}
        if want:
            self._set_view("stack" if len(want) == 2 else next(iter(want)))

    def _set_view(self, view):
        if view != "stack":
            self.pview["kind"] = view                         # „Banden“ zeigt die Liste des gezeigten Spektrums
        self.cmb_ram_view.setCurrentIndex(self.cmb_ram_view.findData(view))

    def item_rows(self):
        rows, cur = super().item_rows()
        for d, s in zip(rows, self.filled()):
            if s.key == "calc" and self._calc_out():
                d["visible"] = False
        return rows, cur

    def _calc_out(self):
        """Rechnung geladen und lesbar, aber nicht im Bild (übereinander, Raman ohne berechnete Aktivitäten)."""
        return self.F is not None and self.calc_modes() is not None and \
            "calc" not in {c.get("uid") for c in getattr(self.F, "curves", ())}

    def slot_rows(self, key, t):
        self.file_row(t, T("pan_file"), {"ir": self.lbl_ir, "calc": self.lbl_irc, "raman": self.lbl_ram}[key], off=False)
        if key == "ir":
            self._ir_questions(t)
            self.show_row(t, key)
            self.only(self.color_row(t, key), lambda: self.spectrum() is not None)
            self.only(self.add_switch(t, T("pan_base_off"), self.cb_base), lambda: self.raw_spectrum() is not None)
            self.only(self.number(t, T("pan_line_w"), self.sp_ir_lw, T("pan_ir_lw_tip")), lambda: self.spectrum() is not None)
        elif key == "calc":
            self.color_row(t, key)
            self.number(t, T("ir_calc_scale"), self.sp_irc_scale)
            self.add_switch(t, T("pan_ir_broad"), self.cb_irc_fwhm, self.sp_irc_fwhm.toolTip())
            self.only(self.number(t, T("ov_fwhm"), self.sp_irc_fwhm), self.cb_irc_fwhm.isChecked)
            self.only(self.add_switch(t, T("raman_calc"), self.cb_ram_calc),
                      lambda: bool((self.calc_modes() or {}).get("raman")) and bool(self.st.get("ram_file")))
            t.add(P.Note(lambda: T("pan_ir_calc_out") if self._calc_out() else ""))
        else:
            self.show_row(t, key)
            self.color_row(t, key)
            self.entry(t, T("raman_exc"), self.sp_ram_exc)
            self.number(t, T("pan_line_w"), self.sp_ir_lw, T("pan_ir_lw_tip"))
            self.blank_rows(t)
        t.add(P.Note(lambda: "" if key == "ir" and self._ir_ask_text() else self.slot_warn(key), css=STYLE.WARN_CSS))

    # -- Banden -------------------------------------------------------------------------------------------
    def build_eval(self):
        t = self.topic("bands", T("pan_bands"))
        self.seg_kind = t.add(P.Segment([T("ir_group"), T("raman_card")]))
        self.seg_kind.changed.connect(self._kind_picked)
        self.only(self.seg_kind, lambda: len(self._kinds()) == 2)
        a = self.part_ir = t.add(P.Topic())
        self.only(self.number(a, T("ir_prom"), self.sp_prom), self.sp_prom.isEnabled)
        a.add(P.Note(lambda: self.doc_head.findChild(QLabel).text() if self.st.get("ir_doc") else ""))
        self.table_box(a, self.tbl_doc, 6)
        a.add(P.Note(self.lbl_doc))
        self._doc_form = _Shown()                             # die Zahlen des Dokuments stehen jetzt hier
        self.only(self.table_box(a, self.tbl_ir, 5),          # die fertige Zeile darunter bleibt sichtbar; nur Zahlen aus einem
                  lambda: self.tbl_ir.rowCount() > 0 and not (self.st.get("ir_doc") and self.spectrum() is None))   # Dokument: Liste darüber
        self.only(self.add_switch(a, T("pan_ir_strength"), self.cb_int), lambda: self.spectrum() is not None)
        self.only(self.add_switch(a, T("pan_ir_wn"), self.cb_irlab), lambda: self.F is not None)
        x = self.extra(a, "ir_bands")
        self.add_switch(x, T("pan_ir_whole"), self.cb_full)
        self.only(self.span(x, T("ir_range"), self.sp_lo, self.sp_hi), lambda: not self.cb_full.isChecked())
        self.only(self.add_switch(x, T("pan_ir_thr"), self.btn_thr), self.btn_thr.isEnabled)
        x.add(P.Note(lambda: T("pan_ir_thr_how") if self.btn_thr.isChecked() else ""))
        b = P.TextButton(T("ir_thr_clear"), "trash")
        b.clicked.connect(self.btn_thr_clear.click)
        b.clicked.connect(self.sync_soon)
        self.only(x.line(b), lambda: bool(self.st.get("ir_thr")))
        self.copy_line(a, T("pan_ir_line"), lambda: self._ir_line, T("ir_copy"))
        a = self.part_raman = t.add(P.Topic())
        self.number(a, T("ir_prom"), self.sp_ram_prom)
        self.table_box(a, self.tbl_ram, 5)
        self.only(self.add_switch(a, T("pan_ir_wn"), self.cb_irlab), lambda: self.F is not None)
        self.copy_line(a, T("pan_raman_line"), lambda: self._ram_line, T("raman_copy"))
        self._add_dock("bands", "table", T("pan_bands"))
        for tb, kind in ((self.tbl_ir, "ir"), (self.tbl_ram, "raman")):
            tb.setSelectionBehavior(QAbstractItemView.SelectRows)
            tb.setSelectionMode(QAbstractItemView.SingleSelection)
            STYLE.switch_table(tb)
            tb.itemSelectionChanged.connect(lambda tb=tb, kind=kind: self._band_picked(tb, kind))
        self._build_ea()
        t = self.topic("assign", T("pan_irc_assign"))
        self.number(t, T("ir_calc_scale"), self.sp_irc_scale)
        self.add_switch(t, T("pan_assign_auto"), self.cb_irc_tol, T("ir_calc_tol_tip"))
        self.only(self.number(t, T("ir_calc_tol"), self.sp_irc_tol), self.cb_irc_tol.isChecked)
        self.add_switch(t, T("pan_in_si"), self.cb_irc_si)
        hand = [t.head(T("pan_assign_hand")), self.choice(t, T("ir_calc_band"), self.cmb_irc_band),
                self.choice(t, T("ir_calc_mode"), self.cmb_irc_mode)]
        on, off = P.TextButton(T("pan_irc_pair"), "add"), P.TextButton(T("pan_irc_unpair"), "close")
        for b, src in ((on, self.btn_irc_pair), (off, self.btn_irc_unpair)):
            b.clicked.connect(src.click)
        hand.append(t.line(on, off))
        self.only(hand, lambda: self.cmb_irc_band.count() > 0)
        self.only(off, lambda: self.cmb_irc_band.currentData() in [q[0] for q in self.st.get("irc_pairs") or []])
        self.cmb_irc_band.currentIndexChanged.connect(self.sync_soon)
        self.tbl_irc.cellClicked.connect(self._assigned_picked)
        self._add_dock("assign", "edit", T("pan_irc_assign"))

    def _assigned_picked(self, r, _c):
        """Zeile der Ergebnistabelle: ihre Bande steht in der Karte."""
        v = self.tbl_irc.item(r, 0).text()
        self.cmb_irc_band.setCurrentIndex(next((i for i in range(self.cmb_irc_band.count())
                                                if str(self.cmb_irc_band.itemData(i)) == v), self.cmb_irc_band.currentIndex()))

    def _kinds(self):
        return [k for k in ("ir", "raman") if any(self.st.get(f) for s in self.SLOTS if s.key == k for f in s.files)]

    def _kind(self):
        ks = self._kinds()
        k = self.pview.get("kind", "ir")
        return k if k in ks else ks[0] if ks else "ir"

    def _kind_picked(self, i):
        self.pview["kind"] = ("ir", "raman")[i]
        self.sync_soon()

    def _band_picked(self, tb, kind):
        r = tb.currentRow()
        if self._loading or r < 0 or not tb.selectedItems():
            return
        self.pview["band"] = (kind, tb.item(r, 0).data(Qt.UserRole))
        self.place_mark()

    def _keep_band(self, tb, kind):
        """Neu gefüllte Liste: Zeilen wählbar, die gewählte Bande bleibt gewählt."""
        if self.__dict__.get("part_raman") is None:
            return
        old, self._loading = self._loading, True
        tb.clearSelection()
        for r in range(tb.rowCount()):
            for c in range(tb.columnCount()):
                tb.item(r, c).setFlags(tb.item(r, c).flags() | Qt.ItemIsSelectable)
            if (kind, tb.item(r, 0).data(Qt.UserRole)) == self.pview.get("band"):
                tb.selectRow(r)
        self._loading = old

    def fill_ir_table(self, peaks):
        super().fill_ir_table(peaks)
        self._keep_band(self.tbl_ir, "ir")

    def fill_raman(self):
        super().fill_raman()
        self._keep_band(self.tbl_ram, "raman")

    # -- Elementaranalyse -----------------------------------------------------------------------------------
    def _build_ea(self):
        t = self.topic("ea", T("pan_ea"))
        self._value(t, T("compound_formula"), lambda: self.lbl_ea_formula.text() if self.formula()[0] else "")
        t.add(P.Note(lambda: "" if self.formula()[0] else self.lbl_ea_formula.text(), css=STYLE.NOTE_CSS))
        have = lambda: bool(self.formula()[0])                                           # noqa: E731
        self.only(t.field(T("ea_solvate"), *self.at(P.Line.of(self.ed_solv)), tip=self.ed_solv.toolTip()), have)
        self.ea_grid = t.add(EaGrid(self))
        self.only(self.ea_grid, have)
        t.add(P.Note(self.lbl_ea_info))
        b = P.TextButton(T("pan_ea_second"), "add", tip=T("ea_chk_found2_tip"))
        b.clicked.connect(lambda: (self.pview["folds"].add("ea2"), self.sync_panel()))
        self.only(t.line(b), lambda: have() and not self.ea_grid.second)
        self._build_ea_doc(t, have)
        ed, = self.at(P.Line.of(self.ed_reason))
        ed.setMinimumWidth(80)
        ed.setMaximumWidth(P.CARD_W)
        ed.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.only(t.below(T("ea_chk_reason"), ed, tip=self.ed_reason.toolTip()), lambda: not self.st.get("ea_found"))
        self.copy_line(t, T("pan_ea_line"), lambda: self._ea_line, T("ea_copy"))
        self._add_dock("ea", "edit", T("pan_ea"))

    # -- Aussehen -------------------------------------------------------------------------------------------
    def look_axis(self, k, topic):
        if k == "y":
            self.only(self.choice(topic, T("pan_ir_y"), self.cmb_mode), lambda: "ir" in self._shown()[0])

    def build_look(self):
        t = self.topic("struct", T("pan_struct"))
        self.add_switch(t, T("pan_visible"), self.cb_irstruct)
        self.only(self.number(t, T("pan_struct_w"), self.sp_struct_w), self.cb_irstruct.isChecked)
        self._add_dock("struct", "image", T("pan_struct"))

    def topic_has(self, key):
        if key == "bands":
            return bool(self._kinds())
        if key == "struct":
            return self.F is not None and getattr(self, "_fig_kind", "ir") == "ir" and \
                (bool(self.st.get("ir_struct")) or PRJ.has_structure((self.main.compound or {}).get("structure")))
        return key not in self.LOOK or self.F is not None

    def element_field(self, key):
        return self.cb_irstruct if key.startswith("image_struktur") else None

    # Bereiche stehen wie bisher in x_auto/x_min/x_max und y_auto/y_min/y_max; Raman und „übereinander“ haben keine y-Werte
    def can_range(self, k):
        return k == "x" or getattr(self, "_fig_kind", "ir") == "ir"

    def shown_range(self, k):
        lo, hi, own = super().shown_range(k)
        return (lo, hi, own) if k == "x" else (lo, hi, self.can_range("y") and not self.st.get("y_auto", True))

    def set_range(self, k, lim):
        auto, a, b = (self.cb_xauto, self.sp_xmin, self.sp_xmax) if k == "x" else (self.cb_yauto, self.sp_ymin, self.sp_ymax2)
        if lim is None:
            return auto.setChecked(True)
        if not self._range_ok(lim, self.falling(k)):
            return
        auto.setChecked(False)
        for sp, v in zip((a, b), sorted(lim)):
            sp.blockSignals(True)
            sp.setValue(v)
            sp.blockSignals(False)
        self.changed()

    # -- Bild -------------------------------------------------------------------------------------------------
    def click_free(self):
        return not self.btn_thr.isChecked()                   # Klicks setzen gerade die Schwellenlinie

    def point_acts(self, key, c, i):
        """Bande an dieser Stelle: in die Liste, aus der Zeile für die SI nehmen oder wieder dazu."""
        if key not in ("ir", "raman") or self.F is None:
            return []
        x, tb = float(c["x"][i]), self.tbl_ram if key == "raman" else self.tbl_ir
        a = self.F.ax.transData.transform([(x, 0.0), (x + 1.0, 0.0)])
        px = self.canvas.device_pixel_ratio / max(1e-9, abs(a[1][0] - a[0][0]))                       # ein Pixel im Bild, in cm⁻¹
        near = max(2.0, 5.0 * px)
        r = min((r for r in range(tb.rowCount()) if abs(tb.item(r, 0).data(Qt.UserRole) - x) <= near),
                key=lambda r: abs(tb.item(r, 0).data(Qt.UserRole) - x), default=None)
        if r is None:
            v = self.band_at(key, x, max(2.0, 3.0 * px))
            return [(T("cp_ir_add", v=f"{core.round_half_up(v):.0f}"), "add", lambda: self.own_band(key, v), T("cp_ir_add_tip"))]
        it = tb.item(r, 0)
        v, on = it.data(Qt.UserRole), it.checkState() == Qt.Checked
        out = [(T("cp_ir_off" if on else "cp_ir_on", v=v), "eyeoff" if on else "check", lambda: tb.item(r, 0).setCheckState(Qt.Unchecked if on else Qt.Checked))]
        if any(round(w) == v for w in self.st.get(IR_OWN[key]) or []):
            out.append((T("cp_band_drop_cm", v=v), "trash", lambda: self.own_band(key, v, False)))
        return out

    def figure_clicked(self, ev):
        """Banden sind schmal: ein Klick in ihre Nähe genügt, wenn dort nichts anderes liegt."""
        self._click, self._hit = ev.xdata, False
        super().figure_clicked(ev)
        ax = self.F.ax if self.F is not None else None
        if self._hit or ax is None or not ax.bbox.contains(ev.x, ev.y) or self.hover is None or self.hover._blocked_click(ev) or \
                self.dragger is not None and self.dragger.label_key_at(ev) is not None or \
                any(a.get_visible() and a.contains(ev)[0] for a in self.F.ann_items.values()):
            return
        got = self._shown()[0]
        kind = ("ir" if ev.y > (ax.bbox.y0 + ax.bbox.y1) / 2 else "raman") if len(got) == 2 else next(iter(got), None)
        tb = self.tbl_ram if kind == "raman" else self.tbl_ir
        if any(abs(ax.transData.transform((tb.item(r, 0).data(Qt.UserRole), 0))[0] - ev.x) < 10 for r in range(tb.rowCount())):
            self.curve_clicked({"uid": kind})

    def curve_clicked(self, curve):
        """Klick auf ein Spektrum: seine Bandenliste, die nächste Bande ist gewählt."""
        kind, self._hit = curve.get("uid"), True
        if kind in ("calc", "blank"):
            return self.pick_slot("calc" if kind == "calc" else "raman")
        tb = self.tbl_ram if kind == "raman" else self.tbl_ir
        self.pview["kind"] = kind
        self.show_topic("bands")
        self.sync_panel()
        rows = [(abs(tb.item(r, 0).data(Qt.UserRole) - self._click), r) for r in range(tb.rowCount())]
        x0, x1 = self.F.ax.get_xlim()
        if rows and min(rows)[0] < 0.03 * abs(x1 - x0):
            tb.selectRow(min(rows)[1])
            tb.scrollToItem(tb.item(min(rows)[1], 0))

    def _mark_box(self):
        band = self.pview.get("band")
        if self.pview["open"] != "bands" or band is None or band[0] != self._kind() or band[0] not in self._shown()[0]:
            return super()._mark_box()
        box, x = self.F.ax.bbox, self.F.ax.transData.transform((band[1], 0))[0]
        return Bbox.from_extents(x - 2, box.y0, x + 2, box.y1) if box.x0 <= x <= box.x1 else None

    def sync_topics(self):
        super().sync_topics()
        kind = self._kind()
        self.seg_kind.set_current(int(kind == "raman"), tell=False)
        self.part_ir.setVisible(kind == "ir")
        self._sync_ir_questions()
        self._sync_ea_doc()
        self.part_raman.setVisible(kind == "raman")


class _Shown:
    """Steht für das alte Formular: `fill_doc` blendet damit die Zeilen des Dokuments ein und aus."""

    @staticmethod
    def setRowVisible(w, on):
        w.setVisible(on)
