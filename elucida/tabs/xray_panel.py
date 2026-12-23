"""X-Ray mit der neuen Oberfläche: jede Struktur ein Chip; unten „Messen“, „Ansicht“, „Atome“ und „Packung“, danach das
Aussehen. Vergleich mit einer Rechnung, HOMA und das Pulverdiffraktogramm stehen unter „⋯“."""
import html
from pathlib import Path

from elucida.app import panel as P
from elucida.app.i18n import T
from elucida.si import lines as SI
from elucida.tabs import xray as XRAY
from elucida.tabs.auto_panel import AutoRow
from elucida.tabs.mol_panel import ElementColors, MolPanel
from elucida.tabs.panel_tab import PageFigure


class XrayPanel(MolPanel, XRAY.XrayTab):
    OPEN = "measure"
    REMOVE = "pan_remove_structure"
    LOOK = ("view", "atoms", "style", "labels", "font", "size")
    MORE = ("calc", "homa", "pxrd", "size")
    CARDS = ((("xr_structures", "xr_display", "grp_atoms", "xr_align", "xr_colors", "xr_select", "xr_calc", "xray_pack_card",
               "xray_pack_contacts", "pxrd_card", "pxrd_fig_card", "homa_card"), "hand", "", None, "hand"),)

    TOPIC_PAGES = dict(MolPanel.TOPIC_PAGES, pxrd=("pxrd",), texts_pxrd=("pxrd",), font=("", "pxrd"), size=("", "pxrd"))

    def own_pages(self):
        return {"pxrd": self.grp_pxrd_res, "homa": self.homa.page}

    def replaced(self):
        return (self.tbl, self.lst_frag, self.lst_par, self.tbl_map, self.tbl_pack,
                self.cb_pxrd_auto, self.sp_pxrd_lo, self.sp_pxrd_hi, self.cb_pack_si, self.cb_pxrd_si, self.homa.cb_si)   # SI: Tab „Export“

    # -- Strukturen als Chips --------------------------------------------------------------------------------
    def item_rows(self):
        cur, out = self.entry(), []
        for e in self.entries():
            name = e.get("name") or e["block"]
            out.append({"title": SI.chem_html(name), "plain": name, "tip": f"{Path(e['file']).name}: data_{e['block']}", "visible": True,
                        "color": None})
        return out, next((i for i, e in enumerate(self.entries()) if e is cur), -1)

    def move_item(self, src, dst):
        self.move_row(src, dst)

    def _put(self, key, text):
        """Name, Referenz oder CCDC-Nummer der gezeigten Struktur (über ihre Zeile: Tabellen und Verlauf wie bisher)."""
        r = self.items_current
        if r >= 0:
            self.tbl.item(r, ("name", "ref", "ccdc").index(key)).setText(text)
            self.sync_soon()

    def build_item(self, t):
        self._plan()

        def cell(c):
            it = self.tbl.item(self.items_current, c) if self.items_current >= 0 else None
            return it.text() if it is not None else ""
        for c, (key, text) in enumerate((("name", T("ov_name")), ("ref", T("xr_ref")), ("ccdc", "CCDC"))):
            t.field(text, P.Line.on(lambda c=c: cell(c), lambda v, key=key: self._put(key, v), hint=T("pan_enter") if key != "name" else ""))
        t.add(P.Note(self.lbl_info))
        b = P.TextButton(T(self.REMOVE), "trash", tip=T("pan_remove"))
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(b)

    # -- Messen, Ansicht, Atome, Packung ------------------------------------------------------------------------
    def packed(self):
        e = self.entry()
        return e is not None and bool((e.get("pack") or {}).get("on"))

    def measure_topic(self):
        return "pack" if self.packed() else "measure"

    def build_eval(self):
        t = self.topic("measure", T("pan_measure"))
        self._add_dock("measure", "ruler", T("pan_measure"))
        self.value_head(t)
        self.b_take = P.TextButton(T("pan_take"), "add", soft=True, tip=T("pan_take_tip"))
        self.b_take.clicked.connect(self.take_param)
        self.b_clear = P.TextButton(T("xr_clear_sel"))
        self.b_clear.clicked.connect(self.clear_selection)
        self.row_take = t.line(self.b_take, self.b_clear)
        self.h_par = t.head(T("pan_params"))
        self.h_par.setToolTip(T("pan_take_tip"))
        self.pars = t.add(P.RowList(self._par_row, heads=[("name", T("col_size"), True), ("val", T("col_value"))]))
        t.add(P.Note(lambda: T("pan_params_none") if not (self.entry() or {}).get("params") else ""))

        t = self.topic("view", T("pan_view3d"))
        self._add_dock("view", "turn", T("pan_view3d"))
        self.view_mol, self.view_pack = t.add(P.Topic()), t.add(P.Topic())
        self.build_view(self.view_mol)
        self.view_pack.add(P.Note(lambda: T("pan_view_packed")))
        b = P.TextButton(T("xray_pack_card"))
        b.clicked.connect(lambda: self.show_topic("pack"))
        self.view_pack.line(b)

        self._atoms_topic()
        self._pack_topic()
        self._calc_topic()
        self._homa_topic()
        self._pxrd_topic()
        super().build_eval()

    def _par_row(self, i):
        name, val = P.label("", "text"), P.label("", "text")
        P.semibold(val)
        up, off = P.IconButton("to_up", T("move_up")), P.IconButton("trash", T("pan_remove"), danger=True)
        up.clicked.connect(lambda: self._par_do(i, lambda: self.move_param(-1)))
        off.clicked.connect(lambda: self._par_do(i, self.remove_param))
        w = P.row(name, None, val, up, off)
        w.name, w.val, w.up = name, val, up
        return w

    def _par_do(self, i, fn):
        self.lst_par.setCurrentCell(i, 0)
        fn()
        self.sync_soon()

    def _atoms_topic(self):
        t = self.topic("atoms", T("xr_atoms"))
        self._add_dock("atoms", "molecule", T("xr_atoms"))
        a, b = self.parts(t, [T("pan_what_shown"), T("pan_single_atoms")], "atoms_part")
        self.add_switch(a, T("xr_show_h"), self.cb_h)
        self.row_dis = a.field(T("xr_disorder"), *self.at(P.Select(self.cmb_dis)))
        self.h_frag = a.head(T("xr_frags"))
        self.h_frag.setToolTip(T("xr_frags_tip"))
        self.frags = a.add(P.RowList(self._frag_row, heads=[("name", T("col_frag"), True), ("kind", T("col_kind"))]))
        self.row_solv = self.add_switch(a, T("xr_hide_solv"), self.cb_solv)
        self.row_ions = self.add_switch(a, T("xr_hide_ions"), self.cb_ions)

        b.add(P.Note(lambda: self.picked_text() or T("pan_atoms_pick")))
        self.b_hide, self.b_lab = P.TextButton(T("pan_hide")), P.TextButton(T("pan_label_onoff"))
        self.b_wire, self.b_unwire = P.TextButton(T("pan_wire"), tip=T("xr_wire_tip")), P.TextButton(T("pan_unwire"), tip=T("xr_unwire_tip"))
        self.b_hide.clicked.connect(self._hide_picked)
        self.b_lab.clicked.connect(self._label_picked)
        self.b_wire.clicked.connect(self.wire_selected)
        self.b_unwire.clicked.connect(self.unwire_selected)
        self.row_pick = b.line(self.b_hide, self.b_lab, self.b_wire)
        self.row_wname = b.field(T("pan_wire_name"), *self.at(P.Line.of(self.ed_wire)), tip=self.ed_wire.toolTip())
        self.row_wire_h = self.add_switch(b, T("xr_wire_h"), self.cb_wire_h)
        self.row_unwire = b.line(self.b_unwire)
        self.atoms_box = b.add(AutoRow.mirror(self, self.tbl_atoms, False))
        self._places.append((self.tbl_atoms, "atoms"))
        on, off, std = (P.TextButton(T(k)) for k in ("xr_labels_all", "xr_labels_none", "xr_atoms_reset"))
        on.clicked.connect(lambda: self.set_all_labels(True))
        off.clicked.connect(lambda: self.set_all_labels(False))
        std.clicked.connect(self.reset_atom_overrides)
        b.line(on, off, std)

    def _frag_row(self, i):
        on, name, kind = P.Toggle(None, T("pan_visible")), P.label("", "text"), P.label("", "text2")
        name.setTextFormat(P.Qt.RichText)
        on.clicked.connect(lambda v: self.lst_frag.item(i, 0).setCheckState(P.Qt.Checked if v else P.Qt.Unchecked))
        w = P.row(name, None, kind, on)
        w.on, w.name, w.kind = on, name, kind
        return w

    def _hide_picked(self):
        e = self.entry()
        if e is not None and self.sel:
            e["hidden_atoms"] = sorted(set(e.get("hidden_atoms") or []) | set(self.sel))
            self.sel = []
            self.update_measure()
            self.render()

    def _label_picked(self):
        """Labels der gewählten Atome umschalten: ist eines aus, gehen alle an, sonst alle aus."""
        if self.F is None or not self.sel:
            return
        ks = [k for k in map(self.F.mol.find_key, self.sel) if k is not None]
        o = self.opts(self.entry())
        self.set_labels(ks, not all(o["labels"] and XRAY.label_shown(self.F.mol.atoms[k], o) for k in ks))

    def _pack_topic(self):
        t = self.topic("pack", T("xray_pack_card"))
        self._add_dock("pack", "cell", T("xray_pack_card"))
        t.add(*self.at(P.Choice(self.cmb_pack, [T("xray_pack_fig_mol"), T("pan_unit_cell")])))
        t.add(P.Note(lambda: "" if self.packed() else T("pan_pack_off")))
        p = self.pack_rows = t.add(P.Topic())
        p.field(T("xray_pack_axis"), *self.at(P.Select(self.cmb_pack_axis)), tip=T("xray_pack_axis_tip"))
        p.field(T("xray_pack_rule"), *self.at(P.Select(self.cmb_pack_rule, texts={"centroid": T("pan_rule_in"), "touch": T("pan_rule_touch")})),
                tip=T("xray_pack_rule_tip"))
        self.add_switch(p, T("xray_pack_h"), self.cb_pack_h)
        p.head(T("pan_contacts")).setToolTip(T("xray_pack_contacts_tip"))
        p.add(P.Note(lambda: (self.picked_text() if len(self.sel) == 2 else "") or T("pan_contacts_pick")))
        self.contacts = p.add(P.RowList(self._contact_row, heads=[("name", T("col_contact"), True), ("val", T("col_value"))]))
        p.add(P.Note(lambda: "" if getattr(self, "_pack_rows", None) else T("xray_pack_none")))
        self.b_padd, self.b_pclear = P.TextButton(T("pan_contact_add"), "add", soft=True, tip=T("xray_pack_add_tip")), P.TextButton(T("xray_pack_clear"))
        self.b_padd.clicked.connect(self.pack_add_selected)
        self.b_pclear.clicked.connect(self.pack_clear)
        p.line(self.b_padd, self.b_pclear)
        self.sw_pack = P.Swatch(T("ov_color"))
        self.sw_pack.clicked.connect(self.btn_pack_color.click)
        p.field(T("ov_color"), self.sw_pack)
        p.head(T("pan_suggest"))
        for key, sp in (("xray_pack_tol", self.sp_pack_tol), ("xray_pack_cg", self.sp_pack_cg), ("xray_pack_ang", self.sp_pack_ang)):
            p.field(T(key), *self.at(P.Stepper(sp)), tip=sp.toolTip())
        self.add_switch(p, T("xray_pack_heavy"), self.cb_pack_heavy)

    def _contact_row(self, i):
        on, name, val = P.Toggle(None, T("pan_visible")), P.label("", "text"), P.label("", "text2")
        on.clicked.connect(lambda v: self.tbl_pack.item(i, 0).setCheckState(P.Qt.Checked if v else P.Qt.Unchecked))
        w = P.row(name, None, val, on)
        w.on, w.name, w.val = on, name, val
        return w

    # -- unter „⋯“: Vergleich mit Rechnung, HOMA, Pulverdiffraktogramm --------------------------------------------------
    def _calc_topic(self):
        t = self.topic("calc", T("xr_calc"))
        t.field(T("xr_calc_src"), *self.at(P.Select(self.cmb_calc)), tip=T("xr_calc_src_tip"))
        b = P.TextButton(T("pan_calc_file"), "add", tip=T("xr_calc_file_tip"))
        b.clicked.connect(self.add_calc_file)
        t.line(b)
        self.row_cfrag = t.field(T("xr_calc_frag"), *self.at(P.Select(self.cmb_cfrag)), tip=T("xr_calc_frag_tip"))
        t.add(P.Note(self.lbl_calc))
        self.calc_rows = [t.head(T("xr_tables")), self.add_switch(t, T("xr_calc_cols"), self.cb_calc_cols),
                          self.add_switch(t, T("xr_calc_delta"), self.cb_calc_delta)]
        self.h_map = t.head(T("xr_calc_map"))
        self.h_map.setToolTip(T("xr_calc_map_tip"))
        self.map_rows = t.add(P.RowList(self._map_row, 2))

    def _map_row(self, _i):
        a, b = P.label("", "text"), P.label("", "text2")
        w = P.row(a, None, b)
        w.a, w.b = a, b
        return w

    def _pxrd_topic(self):
        t = self.topic("pxrd", T("pan_pxrd"))
        self._add_dock("pxrd", "chart", T("pan_pxrd"))
        a, b = self.parts(t, [T("pan_px_data"), T("tab_figure")], "pxrd_part")
        self.lb_px = P.NameLabel()
        pick, self.b_px_off = P.TextButton(T("pan_px_pick"), "add", soft=True), P.IconButton("trash", T("pan_remove"), danger=True)
        pick.clicked.connect(self.choose_pxrd)
        self.b_px_off.clicked.connect(lambda: self.set_pxrd_file(None))
        self.row_px = a.add(P.row(self.lb_px, None, self.b_px_off))
        self.row_px_pick = a.line(pick)
        from elucida.core import pxrd as PX
        a.field(T("pxrd_anode"), *self.at(P.Select(self.cmb_pxrd_anode, texts={k: f"{k} Kα" for k in PX.ANODES})), tip=T("pxrd_anode_tip"))
        self.add_switch(a, "Kα2", self.cb_pxrd_ka2)
        a.field(T("pxrd_zero"), *self.at(P.Stepper(self.sp_pxrd_zero)), tip=T("pxrd_zero_tip"))
        a.group(T("grp_profile"))
        a.field(T("pxrd_fwhm"), *self.at(P.Stepper(self.sp_pxrd_fwhm)), tip=T("pxrd_fwhm_tip"))
        a.field(T("pxrd_eta"), *self.at(P.Stepper(self.sp_pxrd_eta)), tip=T("pxrd_eta_tip"))
        a.add(P.Note(self.lbl_pxrd_note))
        b.field(T("pxrd_view"), *self.at(P.Select(self.cmb_pxrd_stack, texts={True: T("pan_px_stack"), False: T("pxrd_overlay")})))
        self.px_lo, self.px_hi = (P.Number(1, 1, 170, 1, 82, trim=True) for _ in "ab")
        self.px_lo.edited.connect(lambda v: self._px_range(v, self.px_hi.value()))
        self.px_hi.edited.connect(lambda v: self._px_range(self.px_lo.value(), v))
        b.field(T("pxrd_range"), self.px_lo, "–", self.px_hi)
        back = P.TextButton(T("pan_auto_again"), "reset")
        back.clicked.connect(lambda: self.cb_pxrd_auto.setChecked(True))
        self.row_px_auto = b.line(back)
        self.sw_px = []
        for key, src in (("pxrd_c_meas", self.btn_pxrd_meas), ("pxrd_c_calc", self.btn_pxrd_calc)):
            sw = P.Swatch(T(key))
            sw.clicked.connect(src.click)
            self.sw_px.append((sw, src))
            b.field(T(key), sw)
        self.add_switch(b, T("pxrd_ticks"), self.cb_pxrd_ticks)

    def build_pages(self):
        self.add_page_figure("pxrd", PageFigure(self.pxrd_canvas, lambda: self.pxrd_fig, self.pxrd_texts))

    def _px_range(self, lo, hi):
        e = self.entry()
        if e is None:
            return
        if hi <= lo:
            self.tell(T("pan_range_bad"), ms=0)
            return self.sync_soon()
        self.pxrd(e).update(auto=False, lo=round(lo, 1), hi=round(hi, 1))
        self.show_pxrd()
        self.main.push_undo()

    def show_pxrd(self):
        super().show_pxrd()
        self.sync_soon()                                      # läuft auch ohne neues Zeichnen des Moleküls

    # -- Aussehen ----------------------------------------------------------------------------------------------
    def build_look(self):
        t = self.topic("style", T("xr_style"))
        self._add_dock("style", "brush", T("xr_style"))
        t.field(T("xr_style"), *self.at(P.Select(self.cmb_style, texts={"mercury": "Mercury", "flat": "Olex2"})))
        t.field(T("xr_prob"), *self.at(P.Stepper(self.sp_prob)), tip=T("xr_prob_tip"))
        t.field(T("xr_bond_lw"), *self.at(P.Stepper(self.sp_bond)), tip=self.sp_bond.toolTip())
        t.field(T("bg_label"), *self.at(P.Select(self.cmb_bg)), tip=T("bg_tip"))
        t.head(T("xr_colors"))
        t.add(ElementColors(self._element_colors, self.set_color))
        b = P.TextButton(T("pan_std_colors"), "reset")
        b.clicked.connect(self.reset_colors)
        self.row_std_col = t.line(b)

        t = self.topic("labels", T("xr_labels"))
        self._add_dock("labels", "tag", T("xr_labels"))
        self.add_switch(t, T("pan_labels_show"), self.cb_lab)
        self.lab_rows = [t.field(T("xr_label_mode"), *self.at(P.Select(self.cmb_labmode, texts={"all": T("pan_lab_all"), "hetero": T("pan_lab_hetero")}))),
                         self.add_switch(t, T("xr_h_labels"), self.cb_hlab)]
        self.mol_label_rows(t)
        t.add(P.Note(lambda: T("pan_label_hint")))

    def _element_colors(self):
        own = self.st.get("colors") or {}
        return [(el, own.get(el) or XRAY.default_color(el, self.st.get("style"))) for el in self.elements()]

    # -- Abgleich ----------------------------------------------------------------------------------------------
    def sync_topics(self):
        super().sync_topics()
        e, packed = self.entry(), self.packed()
        mol = self.molecule(e) if e is not None else None
        if self.items_current >= 0:
            self.topics["item"].title = self.chips.sig[self.items_current]["title"]
        self.row_take.setVisible(bool(self.sel))
        self.b_take.setVisible(self._meas is not None and not packed)
        ps = (e or {}).get("params") or []
        for i, w in enumerate(self.pars.set_count(self.lst_par.rowCount(), [id(p) for p in ps])):
            text = self.lst_par.item(i, 1).text()
            w.name.setText(self.lst_par.item(i, 0).text())
            w.val.setText(text + ("" if text.startswith("–") else " Å" if len(ps[i]["atoms"]) == 2 else "°"))
            w.val.setToolTip(T("xr_no_esd") if text.endswith("*") else "")
            w.up.setEnabled(i > 0)
        self.view_mol.setVisible(not packed)
        self.view_pack.setVisible(packed)

        frags = mol.fragments if mol is not None else []
        kinds, wire = {f.get("kind") for f in frags}, (e or {}).get("wire") or []
        self.row_dis.setVisible(mol is not None and bool(mol.S.parts()))
        self.h_frag.setVisible(len(frags) > 1)
        n = self.lst_frag.rowCount() if len(frags) > 1 else 0
        for i, w in enumerate(self.frags.set_count(n)):
            w.on.setChecked(self.lst_frag.item(i, 0).checkState() == P.Qt.Checked)
            w.name.setText(SI.chem_html(self.lst_frag.item(i, 2).text()))
            w.kind.setText(html.escape(self.lst_frag.item(i, 3).text()))
        self.row_solv.setVisible("solvent" in kinds or self.cb_solv.isChecked())
        self.row_ions.setVisible("ion" in kinds or self.cb_ions.isChecked())
        self.row_pick.setVisible(bool(self.sel) and not packed)
        for w in (self.row_wname, self.row_wire_h, self.row_unwire):
            w.setVisible(bool(wire))
        self.atoms_box.fit.fit()

        self.pack_rows.setVisible(packed)
        self.b_padd.setVisible(len(self.sel) == 2)
        rows = getattr(self, "_pack_rows", None) or []
        for i, w in enumerate(self.contacts.set_count(len(rows))):
            it = self.tbl_pack.item(i, 0)
            w.on.setChecked(it.checkState() == P.Qt.Checked)
            w.name.setText(html.escape(self.tbl_pack.item(i, 2).text()))
            v = self.tbl_pack.item(i, 3).text()
            w.val.setText(v if v.endswith("°") else v + " Å")
            w.setToolTip("\n".join(x for x in (self.tbl_pack.item(i, 1).text(), self.tbl_pack.item(i, 2).toolTip()) if x))
        self.b_pclear.setVisible(any(w.on.isChecked() for w in self.contacts.rows))
        self.sw_pack.color = self.btn_pack_color.property("color")
        self.sw_pack.update()

        c = (e or {}).get("calc") or {}
        self.row_cfrag.setVisible(bool(c) and len(frags) > 1)
        n = self.tbl_map.rowCount()
        for w in self.calc_rows + [self.h_map]:
            w.setVisible(n > 0)
        for i, w in enumerate(self.map_rows.set_count(n)):
            a, no, el = (self.tbl_map.item(i, k).text() for k in range(3))
            w.a.setText(a)
            w.b.setText(f"{no} · {el}")

        px = (e or {}).get("pxrd") or {}
        self.lb_px.setText(self.lbl_pxrd.text())
        self.lb_px.setToolTip(self.lbl_pxrd.text())
        self.row_px.setVisible(bool(px.get("file")))
        self.row_px_pick.setVisible(not px.get("file"))
        for w, src in ((self.px_lo, self.sp_pxrd_lo), (self.px_hi, self.sp_pxrd_hi)):
            if not w.hasFocus():
                w.set_value(src.value(), not px.get("auto", True))
        self.row_px_auto.setVisible(not px.get("auto", True))
        for sw, src in self.sw_px:
            sw.color = src.property("color")
            sw.update()
        self.row_std_col.setVisible(bool(self.st.get("colors")))
        for w in self.lab_rows:
            w.setVisible(self.cb_lab.isChecked())
