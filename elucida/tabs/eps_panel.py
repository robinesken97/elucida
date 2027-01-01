"""UV-Vis (ε) mit der neuen Oberfläche (Entwurf 4). Der Tab steckt im Hauptfenster: `EpsHost` reicht dessen Bedienelemente
und Zustand so weiter, wie `PanelTab` sie von einem `FigureTab` kennt; gerechnet und gezeichnet wird weiter in
`MainWindow.render`. Chips sind die Serien der Messdateien, die Messungen einer Serie stehen als Liste in „Messungen“."""
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QCheckBox, QColorDialog, QFrame, QLabel, QVBoxLayout, QWidget

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.tabs import base as TABS
from elucida.tabs.auto_panel import AutoPanelTab, rows_in
from elucida.tabs.energy_panel import second_axis_row

_MAIN = ("canvas", "fig", "timer", "tf_card", "chain_row", "btn_next", "btn_export", "steps", "preview_stack", "cmb_size",
         "sp_w", "sp_h", "cb_xauto", "sp_ymax", "ed_solvent")


class EpsHost(QWidget):
    """Was `PanelTab` von einem Tab erwartet, aus dem Hauptfenster."""
    STATE_KEY = "eps"
    grp_common = btn_presets = None                          # Achsen und Größe haben eigene Themen; keine Vorlagen
    panel = {}

    def __init__(self, main, _state):
        super().__init__(getattr(main, "tab_parent", None))
        self.main = main
        for n in _MAIN:
            setattr(self, n, getattr(main, n))
        self.host, self.right_tabs = main.canvas_host, main.tabs
        self._left_parts, self._split = main._eps_parts[:4], main._eps_parts[4]
        self.folds = [SimpleNamespace(group=s, base=s.title, body=s.body) for s in main.eps_sections]
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self._split)

    st = property(lambda self: self.main.glob)
    F = property(lambda self: self.main.F)
    dragger = property(lambda self: self.main.dragger)
    hover = property(lambda self: self.main.hover)
    series = property(lambda self: self.main.series.get(self.main.current) or {})

    @property
    def label_card(self):
        return self.main.label_card

    @label_card.setter
    def label_card(self, card):
        self.main.label_card = card

    @property
    def kpi_box(self):
        return self.main.kpi_box

    @kpi_box.setter
    def kpi_box(self, box):
        box.show_items(list(getattr(self.main.kpi_box, "items", ())))
        self.main.kpi_box = box

    axes_own, set_axis, y_kind = TABS.FigureTab.axes_own, TABS.FigureTab.set_axis, TABS.FigureTab.y_kind
    axis_slot, _axes_view, _axes_store = TABS.FigureTab.axis_slot, TABS.FigureTab._axes_view, TABS.FigureTab._axes_store

    def card_view(self):
        return ""

    def label_over_all(self):
        return dict(self.series.get("label_over") or {}, **(self.series.get("text_over") or {}))

    def set_label_over(self, over):
        self.main.set_label_over(over)

    def extra_here(self):
        return self.series.get("extra_labels")

    def set_extra_labels(self, extra):
        self.main.set_extra_labels(extra)

    def reset_layout(self):
        self.main.reset_layout()

    def size_key(self):
        return self.main.size_key()

    def own_labels_allowed(self):
        return True

    def reset_defaults(self):
        self.main.reset_defaults()

    def add_files(self):
        self.main.choose_csv()

    def render(self):
        self.main.render()

    def changed(self, *a):
        self.main.changed(*a)


class EpsPanel(AutoPanelTab, EpsHost):
    """Themen nach dem Ablauf: welche Messungen mit welcher Konzentration, welche Banden, welche Basislinie; danach das Bild."""
    OPEN = "data"
    CAN_MOVE = False                                         # Reihenfolge kommt aus den Dateien

    def layout_here(self):
        m = self.main
        return m.get_layout(m.current) if m.current in m.series else {}

    def drop_place(self, key):
        if self.layout_here().pop(key, None) is not None:
            self.render()
    LOOK = AutoPanelTab.LOOK + ("shown",)
    CARDS = ((("grp_data", "grp_eval", "adv_eval", "grp_compound", "adv_images", "adv_plot"), "hand", "", None, "hand"),
             (("conc_title",), "conc", "", "pan_assign", "more"),
             (("grp_plot",), "plot", "", None, "skip"))       # Achsen und Größe

    @property
    def DROP(self):
        return (T("act_open"),)

    def _find_cards(self):
        """Karten des ε-Tabs sind `STYLE.card` (Rahmen mit Titelzeile); die Klappbereiche zählen als eigene Karten."""
        out, m = [], self.main
        shared = [m.chain_row, m.tf_card, self.label_card.body]
        for g in self._left_parts[0].findChildren(QFrame, "card"):
            if any(g.isAncestorOf(x) for x in shared):
                continue
            title = g.findChild(QLabel, "cardTitle").text()
            out.append((g, title, [(lb, xs) for lb, xs in rows_in(g.layout()) if not any(x in m.eps_sections for x in xs)]))
            for s in m.eps_sections:
                if g.isAncestorOf(s):
                    rows = rows_in(s.form)
                    if s is m.sec_conc:                       # Einheit und Verdünnungsreihe stehen in „Messungen“
                        rows = [r for r in rows if m.tbl_conc in r[1]]
                    out.append((s, s.title, rows))
        return out

    def replaced(self):
        m = self.main
        return m.cmb_series, m.lst_conc, m.ed_mw, m.ed_bands, m.cb_bands_add

    # -- Messungen: Konzentration je Probe direkt in der Zeile ----------------------------------------------------
    def build_eval(self):
        m, t = self.main, self.topic("data", T("conc_list"))
        self._add_dock("data", "table", T("conc_list"))
        t.add(P.Note(lambda: T("pan_conc_missing") if m.samples and not m.groups else ""))
        t.field(T("unit"), *self.at(P.Select(m.cmb_unit)))
        t.add(P.Note(lambda: T("pan_units_differ") if m.lbl_conc_intro.text() == T("conc_units_differ") else ""))
        self.meas = t.add(P.RowList(self._meas_row, heads=[("name", T("col_sample"), True), ("c", "<i>c</i>")]))
        self._places.append((m.lst_conc, "data"))
        t.add(P.Note(m.lbl_conc_warn, css=STYLE.NOTE_CSS))
        self.b_dil = P.TextButton(T("pan_dil_open"), "wand")
        self.b_dil.clicked.connect(lambda: self._show_dilution(not self.pview.get("dil")))
        self.b_colors = P.TextButton(T("conc_colors_reset"), "reset")
        self.b_colors.clicked.connect(m.conc_colors_reset)
        t.line(self.b_dil, self.b_colors)
        go = P.TextButton(T("pan_dil_go"), "check", soft=True, tip=T("dil_hint"))
        go.clicked.connect(self.fill_dilution)
        self.dil = [t.head(T("pan_dilution")),
                    t.field(T("pan_dil_first"), *self.at(P.Entry(m.sp_dil_start))),
                    t.field(T("pan_dil_factor"), *self.at(P.Stepper(m.sp_dil_fac))), t.line(go)]
        t.head(T("pan_sample"))
        solvent, = self.at(P.Line.of(m.ed_solvent))
        solvent.setPlaceholderText(T("pan_solvent_ph"))
        t.field(T("si_solvent"), solvent, tip=T("si_solvent_ph"))
        t.field(T("path_length_short"), *self.at(P.Entry(m.sp_d)), tip=m.sp_d.toolTip())
        self.mw_row = P.TextButton(T("compound_edit"), tip=T("compound_tip"))
        self.mw_row.clicked.connect(m.edit_compound)
        t.field(T("molar_mass_short"), P.Note(m.lbl_mw), self.mw_row).label.setWordWrap(False)
        t.add(P.Note(lambda: m.lbl_chem.text() if m.lbl_chem.styleSheet() else "", css=STYLE.NOTE_CSS))
        self.h_files = t.head(T("rm_files"))
        self.files = t.add(P.RowList(self._file_row, 2))

        t = self.topic("bands", T("pan_bands"))
        self.h_bands = t.head(T("pan_bands_shown"))
        self._add_dock("bands", "chart", T("pan_bands"))
        self.band_lam, self.band_eps, amax, self.band_bin = self._cell("<i>λ</i>"), self._cell(""), self._cell("<i>A</i> ≤", 56), self._cell("", 30)
        for x in (self.band_lam, self.band_eps, amax):
            x.setAlignment(Qt.AlignCenter)                    # Formelzeichen mittig über den Werten (Nutzerwunsch 2026-12-23)
        amax.setToolTip(T("pan_band_cut"))
        self.band_head = t.add(P.row(self.band_lam, None, self.band_eps, None, amax, self.band_bin, self._cell("", P.SWITCH_W), spacing=12, head=True))
        self.bands = t.add(P.RowList(self._band_row))
        self._places.append((m.ed_bands, "bands"))
        t.add(P.Note(self._band_warnings, css=STYLE.NOTE_CSS))
        t.head(T("pan_bands_find"))
        t.add(P.Note(lambda: T("pan_bands_hint"), css=f"color: {STYLE.colors()['dim']}; font-size: 13px;"))
        self.ln_band = P.Line.on(lambda: "", self.add_bands, hint=T("pan_band_add_ph"))
        t.field(T("pan_band_add"), self.ln_band)
        self.sw_auto = P.Toggle(None, T("pan_bands_auto"))
        self.sw_auto.toggled.connect(self.auto_bands)
        t.field(T("pan_bands_auto"), self.sw_auto)
        self.row_sh = self.add_switch(t, T("find_shoulders"), m.cb_shoulders)
        t.head(T("pan_fit_all"))
        t.field("<i>A</i> ≤", *self.at(P.Stepper(m.sp_cut)), tip=T("cutoff_tip").split("\n")[0])
        t.field(T("min_points"), *self.at(P.Stepper(m.sp_min)))
        t.field(T("min_r2"), *self.at(P.Stepper(m.sp_r2)), tip=m.sp_r2.toolTip())

        t = self.topic("baseline", T("baseline"))
        self._add_dock("baseline", "baseline", T("baseline"), T("baseline_tip"))
        t.field(T("pan_window"), *self.at(P.Select(m.cmb_bl)), tip=T("baseline_tip"))
        lo, hi = self.at(P.Stepper(m.sp_bla, 90, ends=False), P.Stepper(m.sp_blb, 90, ends=False))
        self.row_bl = t.field(T("pan_range"), lo, "–", hi)
        t.add(P.Note(self._baseline_note))
        t.add(P.Note(self._baseline_missing, css=STYLE.NOTE_CSS))
        super().build_eval()                                  # Rest: Proben und Serien unter „⋯“

    @staticmethod
    def _cell(text, width=None, strong=False):
        lb = P.label(text, "text" if strong else "text2")
        if width:
            lb.setFixedWidth(width)
        return lb

    def _meas_row(self, i):
        on, c, sw = P.Toggle(), P.Number(6, 0, 1e6, 1, 76, trim=True), P.Swatch(T("conc_col_color"))
        on.setToolTip(T("pan_in_fit"))
        c.setSpecialValueText("–")
        name = P.NameLabel()                                  # Probenname wie in der Datei, nie als Formelzeichen gesetzt
        unit = self._cell("", 42)
        w = P.row(name, c, unit, sw, on)
        w.layout().setStretch(0, 1)
        w.on, w.name, w.c, w.unit, w.sw = on, name, c, unit, sw
        on.clicked.connect(lambda v, i=i: self.use_sample(i, v))
        c.edited.connect(lambda v, i=i: self.set_conc(i, v))
        sw.clicked.connect(lambda i=i: self.color_sample(i))
        return w

    def _file_row(self, i):
        name, off = P.NameLabel(), P.IconButton("trash", T("rm_file_tip"), danger=True)
        off.clicked.connect(lambda: self.main.remove_eps_file(self.files.rows[i].key))
        w = P.row(name, off)
        w.layout().setStretch(0, 1)
        w.name = name
        return w

    def _sync_files(self):
        files = self.main.eps_files()
        for w, p in zip(self.files.set_count(len(files), files), files):
            name = Path(p).name
            w.name.setText(name)
            w.name.setToolTip(name)
        self.h_files.setVisible(bool(files))

    def samples_here(self):
        """[(Probe, Zeile in `lst_conc` oder None)]: die der gewählten Serie, danach die ohne Konzentration."""
        m = self.main
        rows = {m.lst_conc.item(r, 0).data(Qt.UserRole): r for r in range(m.lst_conc.rowCount())}
        known = [k for k in rows]
        other = [s["key"] for i, s in enumerate(m.samples or []) if s["key"] not in rows and m.tbl_conc.item(i, 2) is not None
                 and not m.tbl_conc.item(i, 2).text()]
        return [(k, rows[k]) for k in known] + [(k, None) for k in other]

    def _table_row(self, key):
        return next(i for i, s in enumerate(self.main.samples) if s["key"] == key)

    def set_conc(self, i, v):
        self._set_concs({self._here[i][0]: v})

    def _set_concs(self, values):
        """Konzentrationen {Probe: c} eintragen, ein Schritt; Proben ohne Serie im Namen kommen in die gezeigte Serie."""
        m = self.main
        m._conc_loading = True
        for key, v in values.items():
            r = self._table_row(key)
            m.tbl_conc.item(r, 2).setText(f"{v:.6g}" if v else "")
            if m.current and not m.samples[r]["parsed"] and not (m.conc.get(key) or {}).get("series"):
                m.tbl_conc.item(r, 1).setText(m.current)
        m._conc_loading = False
        m.conc_apply()
        self.sync_soon()

    def use_sample(self, i, on):
        m, r = self.main, self._here[i][1]
        if r is not None:
            m.lst_conc.item(r, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)
        self.sync_soon()

    def color_sample(self, i):
        key, r = self._here[i]
        c = QColorDialog.getColor(P.QColor(self.meas.rows[i].sw.color), self)
        if c.isValid() and r is not None:
            self.main.conc_color_picked(key, c.name())

    def _show_dilution(self, on):
        self.pview["dil"] = bool(on)
        for w in self.dil:
            w.setVisible(bool(on))
        self.card.refresh()

    def fill_dilution(self):
        """Gezeigte Proben von oben nach unten: Start, Start/Faktor, …"""
        m = self.main
        if m.sp_dil_start.value() <= 0:
            return m.lbl_conc_warn.setText(T("start_missing")) or self.sync_soon()
        self._set_concs({k: m.sp_dil_start.value() / m.sp_dil_fac.value() ** n for n, (k, _r) in enumerate(self._here)})

    def _sync_todo(self):
        """Dateien geladen, aber noch keine Konzentration: statt der Einführung steht da, was fehlt."""
        m, st = self.main, self.preview_stack
        todo = bool(m.samples) and not m.groups
        if todo and not hasattr(self, "todo"):
            self.todo = P.QWidget()
            v = QVBoxLayout(self.todo)
            v.setSpacing(6)
            self.todo_lines = P.label("", "text", strong=True), P.label("", "text2")
            v.addStretch(1)
            for lb in self.todo_lines:
                lb.setAlignment(Qt.AlignCenter)
                lb.setWordWrap(True)
                v.addWidget(lb)
            v.addStretch(1)
            st.addWidget(self.todo)
        if todo:
            self.todo_lines[0].setText(T("pan_loaded_title", n=len(m.samples)))
            self.todo_lines[1].setText(T("pan_loaded_todo"))
            st.setCurrentWidget(self.todo)
        elif hasattr(self, "todo") and st.currentWidget() is self.todo:
            st.setCurrentIndex(1 if m.current in m.groups else 0)

    def _sync_meas(self):
        self._sync_todo()
        m = self.main
        self._here = self.samples_here()
        unit = m.cmb_unit.currentText() if m.cmb_unit.currentData() else ""
        m.tbl_conc.horizontalHeaderItem(2).setText(T("col_conc") + (f" [{unit}]" if unit else ""))
        for w, (key, r) in zip(self.meas.set_count(len(self._here), [k for k, _r in self._here]), self._here):
            w.on.setChecked(r is not None and m.lst_conc.item(r, 0).checkState() == Qt.Checked)
            w.on.setEnabled(r is not None)
            w.name.setText(key)
            w.name.setToolTip(key)
            P.semibold(w.name, key == (self.pview.get("curve") or {"key": ("",)})["key"][0])      # im Bild gewählt
            if not w.c.hasFocus():
                w.c.set_value(float(m.tbl_conc.item(self._table_row(key), 2).text() or 0))
            w.unit.setText(m.lst_conc.item(r, 2).text() if r is not None else unit)
            w.sw.setVisible(r is not None)
            if r is not None:
                w.sw.color = m.lst_conc.cellWidget(r, 3).property("color") or "#000000"
                w.sw.update()
        self.b_colors.setVisible(any(o.get("color") for o in m.conc.values()))
        missing = not m.groups
        self.b_dil.setVisible(not missing)
        for w in self.dil:
            w.setVisible(missing or bool(self.pview.get("dil")))

    # -- Banden: Wert, Häkchen und eigener Grenzwert in einer Zeile ----------------------------------------------------
    def _band_row(self, i):
        on, lam, val = P.Toggle(None, T("pan_band_in_fig")), P.label("", "text"), P.label("", "text")
        on.setToolTip(T("pan_band_in_fig"))
        cut = P.Number(2, 0, 5, 0.1, 56, T("pan_band_cut"), trim=True)
        off = P.IconButton("trash", T("pan_band_drop"), danger=True)
        w = P.row(lam, None, val, None, cut, off, on, spacing=12)
        w.on, w.lam, w.val, w.cut, w.off = on, lam, val, cut, off
        on.clicked.connect(lambda v, i=i: self.main.table.item(i, 0).setCheckState(Qt.Checked if v else Qt.Unchecked))
        cut.edited.connect(lambda v, i=i: self.main.table.item(i, 5).setText(f"{v:g}" if v else ""))
        off.clicked.connect(lambda _=False, i=i: self.drop_band(i))
        return w

    def own_bands(self):
        try:
            return [float(x) for x in self.main.ed_bands.text().replace(";", ",").split(",") if x.strip()]
        except ValueError:
            return []

    def _set_bands(self, bands):
        self.main.ed_bands.setText(", ".join(f"{b:g}" for b in sorted(set(bands))))
        self.main.changed()

    def add_bands(self, text):
        try:
            new = [float(x) for x in text.replace(";", ",").split(",") if x.strip()]
        except ValueError:
            return self.tell(T("pan_band_bad"), ms=0)
        self.ln_band.clear()
        self._set_bands(self.own_bands() + new)

    def drop_band(self, i):
        key = self.main._row_keys[i]
        self._set_bands([b for b in self.own_bands() if int(round(b)) != key])

    def auto_bands(self, on):
        """Aus: genau die gezeigten Banden bleiben als eigene stehen und lassen sich einzeln entfernen."""
        m = self.main
        if not on and not self.own_bands() and m._last:
            m.ed_bands.setText(", ".join(f"{r['lam_requested']:g}" for r in m._last[1]))
        m.cb_bands_add.setChecked(bool(on))
        m.changed()

    def _band_warnings(self):
        t, out = self.main.table, []
        for r in range(t.rowCount()):
            x = t.item(r, 6).text() if t.item(r, 6) is not None else ""
            low = t.item(r, 4).toolTip() if t.item(r, 4) is not None else ""
            out += [f"{t.item(r, 7).text()} nm: {y}" for y in (x, low.split(" (")[0]) if y]
        return "\n".join(out)

    def _sync_bands(self):
        m, own = self.main, {int(round(b)) for b in self.own_bands()}
        t = m.table
        self.band_head.setVisible(t.rowCount() > 0)
        self.h_bands.setVisible(t.rowCount() > 0)
        self.h_bands.show_count(t.rowCount())
        self.band_eps.setText(STYLE.sci(t.horizontalHeaderItem(2).text()) if t.rowCount() else "")
        self.band_bin.setVisible(bool(own))
        for i, w in enumerate(self.bands.set_count(t.rowCount(), list(m._row_keys[:t.rowCount()]))):
            w.on.setChecked(t.item(i, 0).checkState() == Qt.Checked)
            lam, _x, sh = t.item(i, 7).text().partition(" ")
            w.lam.setText(f"{lam} nm {sh}".strip())
            eps, pm, err = t.item(i, 2).text().partition(" ± ")
            w.val.setText(f"<b>{eps}</b> <span style='color:{STYLE.colors()['dim']}'>± {err}</span>" if pm else eps)
            cut = float(t.item(i, 5).text() or 0)
            if not w.cut.hasFocus():
                w.cut.set_value(cut, abs(cut - m.glob["cutoff"]) > 1e-9)
            w.off.setVisible(m._row_keys[i] in own)
            keep = w.off.sizePolicy()
            keep.setRetainSizeWhenHidden(bool(own))           # Papierkorb nur an eigenen Banden, die Spalte bleibt gerade
            w.off.setSizePolicy(keep)
        for head, cells in ((self.band_lam, [w.lam for w in self.bands.rows]), (self.band_eps, [w.val for w in self.bands.rows])):
            wide = max([x.sizeHint().width() for x in (head, *cells)])
            for x in (head, *cells):
                x.setFixedWidth(wide)                         # Spalte so breit wie ihr längster Wert
        auto = not own or m.cb_bands_add.isChecked()
        self._quiet(self.sw_auto, auto)
        self.row_sh.setVisible(auto)

    def _baseline_note(self):
        m = self.main
        bl = (m._last[0].get("_baseline_info") if getattr(m, "_last", None) else None) or {}
        w = bl.get("window")
        return T("pan_bl_window", a=f"{w[0]:.0f}", b=f"{w[1]:.0f}") if w is not None else ""

    def _baseline_missing(self):
        """Fenster außerhalb der Messdaten: es wird nichts abgezogen, das darf nicht nur im Protokoll stehen."""
        m = self.main
        if m.glob["baseline"] != "manual" or not getattr(m, "_last", None) or m._last[0].get("_baseline_info"):
            return ""
        return T("pan_bl_outside")

    # -- Aussehen ------------------------------------------------------------------------------------------
    def build_look(self):
        m = self.main
        t = self.topic("curves", T("pan_curves"))
        self._add_dock("curves", "curve", T("pan_curves"))
        self.add_switch(t, T("conc_colors"), m.cb_conc_colors)
        self.add_switch(t, T("conc_legend"), m.cb_conc_legend)
        if m.tf_card.sp_line is not None:
            t.field(T("pan_line_w"), *self.at(P.Stepper(m.tf_card.sp_line)), tip=m.tf_card.sp_line.toolTip())

        t = self.topic("shown", T("pan_in_figure"))
        self._add_dock("shown", "eye", T("pan_in_figure"))
        a, b, c = self.parts(t, [T("pan_inset"), T("structure"), T("pan_cuvette")], "shown")
        self.add_switch(a, T("pan_shown"), m.cb_inset)
        self.in_rows = [self.add_switch(a, T("inset_table"), m.cb_tab), self.add_switch(a, T("show_excl"), m.cb_excl)]
        a.field(T("r2_mode"), *self.at(P.Select(m.cmb_r2, texts={"legend": T("pan_r2_inset")})))
        a.field(T("r2_digits"), *self.at(P.Stepper(m.sp_r2d)), tip=m.sp_r2d.toolTip())
        self.add_switch(b, T("pan_shown"), m.cb_structure)
        self.row_struct = b.field(T("pan_size_w"), *self.at(P.Stepper(m.sp_struct_w)))
        b.add(P.Note(lambda: "" if m.cb_structure.isEnabled() else T("pan_no_struct")))
        pick, self.b_nophoto = P.TextButton(T("choose")), P.TextButton(T("remove"))
        pick.clicked.connect(m.choose_photo)
        self.b_nophoto.clicked.connect(m.remove_photo)
        c.field(T("photo"), P.Note(m.lbl_photo), pick, self.b_nophoto)
        self.photo_rows = [c.field(T("pan_size_w"), *self.at(P.Stepper(m.sp_photo_w))),
                           c.field(T("bg_method"), *self.at(P.Select(m.cmb_bg, texts={"grabcut": T("pan_bg_outline"), "isnet": T("pan_bg_ai")})))]
        c.head(T("pan_color_calc")).setToolTip(T("color_tip"))
        self.add_switch(c, T("pan_color_on"), m.cb_color)
        self.color_rows = [c.field("<i>c</i>", *self.at(P.Entry(m.sp_color_c))), c.field("<i>d</i>", *self.at(P.Entry(m.sp_color_d)))]
        c.add(m.lbl_color)
        c.add(m.lbl_color_info)
        self.color_rows.append(c.add(P.Note(lambda: T("pan_color_note"))))
        super().build_look()

    def look_texts(self, t):
        m = self.main
        self.add_switch(t, T("show_err"), m.cb_err)
        self.add_switch(t, T("label_index"), m.cb_lidx)
        self.row_marksh = self.add_switch(t, T("mark_sh"), m.cb_marksh)

    def sync_topics(self):
        super().sync_topics()
        m = self.main
        self._sync_meas()
        self._sync_files()
        self._sync_bands()
        self.row_bl.setVisible(m.cmb_bl.currentData() == "manual")
        for w in self.in_rows:
            w.setVisible(m.cb_inset.isChecked())
        self.row_struct.setVisible(m.cb_structure.isChecked())
        photo = bool(self.series.get("photo"))
        for w in (*self.photo_rows, self.b_nophoto):
            w.setVisible(photo)
        for w in self.color_rows:
            w.setVisible(m.cb_color.isChecked())

    # -- Serien als Chips -----------------------------------------------------------------------------------
    def is_empty(self):
        return not self.main.samples                          # Konzentrationen unbekannt: Karte zum Eintragen zeigen

    def item_rows(self):
        out = []
        for g in self.main.groups:
            name = core.unit_html(g)
            plain = QTextDocumentFragment.fromHtml(name).toPlainText()
            out.append({"title": name, "plain": plain, "tip": plain, "visible": True, "color": None})
        names = list(self.main.groups)
        return out, names.index(self.main.current) if self.main.current in names else -1

    def chip_current(self):
        """Mehrere Serien: die gezeigte bleibt hervorgehoben; eine allein nur mit ihrer Karte „Messungen“."""
        return self.items_current if len(self.main.groups) > 1 or self.pview["open"] == "data" else -1

    def pick_item(self, i):
        """Serie wählen; ihre Karte ist „Messungen“."""
        names = list(self.main.groups)
        if not 0 <= i < len(names):
            return
        same = names[i] == self.main.current
        if not same:
            self.main.cmb_series.setCurrentIndex(self.main.cmb_series.findData(names[i]))
        self.sync_panel()
        self.show_topic(None if same and self.pview["open"] == "data" else "data")

    def move_item(self, _src, _dst):
        self.sync_soon()                                      # Reihenfolge kommt aus den Dateien

    def _chip_menu(self, i, pos):
        pass

    def build_item(self, t):
        self._plan()                                          # Karten einsammeln, bevor `tidy` sie umordnet

    # -- Achsen: x begrenzt auch die Bandensuche und bleibt in x_auto/x_min/x_max ------------------------------------
    def look_axis(self, k, t):
        if k == "x":
            t.add(P.Note(lambda: T("pan_eps_range")))
            second_axis_row(self, t)

    def shown_range(self, k):
        if k == "x":
            return super().shown_range(k)
        lo, hi = self.F.ax.get_ylim() if self.F is not None else (0.0, self.st["ymax"])
        return float(lo), float(hi), bool(self.axes_own().get("y")) or self.st["ymax"] != self.main.glob_default("ymax")

    def set_range(self, k, lim):
        m = self.main
        if not self._range_ok(lim, False):
            return
        if k == "x":
            if lim is not None:
                m._loading = True                             # beide Grenzen zusammen, dann einmal rechnen
                m.sp_xmin.setValue(round(lim[0]))
                m.sp_xmax.setValue(round(lim[1]))
                m._loading = False
            if m.cb_xauto.isChecked() != (lim is None):
                m._loading = True
                m.cb_xauto.setChecked(lim is None)
                m._loading = False
            for sp in (m.sp_xmin, m.sp_xmax):
                sp.setEnabled(lim is not None)
            return m.changed()
        plain = lim is None or lim[0] == 0 and round(lim[1], 2) == lim[1] and m.glob["baseline"] != "off"
        m._loading = True                                     # y ab null: wie bisher nur das Maximum
        m.sp_ymax.setValue(m.glob_default("ymax") if lim is None else lim[1])
        m._loading = False
        m.collect_globals()
        self.set_axis("y", None if plain else [round(float(v), 6) for v in lim])

    # -- Klick ins Bild ------------------------------------------------------------------------------------
    def curve_of(self, i):
        return {"row": i}

    def curve_clicked(self, curve):
        spec = self.main._color_spectra[0][curve["row"]] if self.main._color_spectra else None
        self.show_topic("data")
        for w, (key, _r) in zip(self.meas.rows, self._here):
            if spec is not None and key == spec.get("name"):
                self.card.show_widget(w)
                w.flash()

    def curve_tools(self, c, i):
        """Probe dieser Kurve, Wellenlänge dieses Messpunkts."""
        row = next((k for k, (key, r) in enumerate(self._here) if key == c.get("key") and r is not None), None)
        out = {"acts": self._band_acts(round(float(c["x"][i])))}
        if row is not None:
            out["color"] = lambda color: self.main.conc_color_picked(c["key"], color)
            out["hide"] = T("cp_unfit"), lambda: self.use_sample(row, False)
        return out

    def _band_acts(self, lam):
        """Bande an dieser Stelle (±2 nm wie beim Doppelklick): beschriften oder entfernen; sonst als Bande auswerten."""
        t, keys = self.main.table, list(self.main._row_keys)
        k = min((k for k in range(min(t.rowCount(), len(keys))) if abs(keys[k] - lam) <= 2), key=lambda k: abs(keys[k] - lam), default=None)
        if k is None:
            return [(T("cp_band_add", lam=lam), "add", lambda: self.add_band_at(lam), T("cp_band_add_tip"))]
        on = t.item(k, 0).checkState() == Qt.Checked
        out = [(T("cp_band_hide" if on else "cp_band_show", lam=keys[k]), "tag",
                lambda: self.main.table.item(k, 0).setCheckState(Qt.Unchecked if on else Qt.Checked))]
        if keys[k] in {int(round(b)) for b in self.own_bands()}:
            out.append((T("cp_band_drop", lam=keys[k]), "trash", lambda: self.drop_band(k)))
        return out

    def add_band_at(self, lam):
        """Bande dazu; waren bisher nur automatische da, bleiben sie (die eigene Liste allein würde sie ersetzen)."""
        m = self.main
        if not self.own_bands() and not m.cb_bands_add.isChecked():
            m.cb_bands_add.blockSignals(True)
            m.cb_bands_add.setChecked(True)
            m.cb_bands_add.blockSignals(False)
        self._set_bands(self.own_bands() + [lam])

    def element_field(self, key):
        m = self.main
        return {"inset": m.cb_inset, "image_struktur": m.sp_struct_w, "image_kuevette": m.sp_photo_w}.get(key)
