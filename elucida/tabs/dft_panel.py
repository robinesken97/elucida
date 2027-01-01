"""DFT mit der neuen Oberfläche: jede Geometrie ein Chip; unten Orbitale, Messen, Ansicht und Nummern, danach das Aussehen.
Orbitalübersicht, NICS, ACID, NBO, Multireferenz und HOMA stehen unter „⋯“; ihre Karte gehört zu ihrer Ergebnisseite."""
import html
import re
from pathlib import Path

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import orbpanel as OP
from elucida.si import lines as SI
from elucida.tabs import dft as DFT
from elucida.tabs.mol_panel import MolPanel
from elucida.tabs.panel_tab import PageFigure


class DftPanel(MolPanel, DFT.DFTTab):
    OPEN = "orbitals"
    REMOVE = "pan_remove_geometry"
    STAY = ("measure", "view", "number")
    LOOK = ("orbitals", "measure", "view", "number", "style", "labels", "font", "size")
    MORE = ("orbpanel", "composite", "nics", "acid", "nbo", "mr", "homa", "size")
    CARDS = ((("dft_structures", "dft_orbitals", "orp_card", "dft_numbering", "xr_display", "dft_measure", "xr_align", "dft_nics_card",
               "dft_nics_display", "acid_card", "acid_display", "acid_arrows_card", "homa_card", "nbo_card",
               "nbo_display", "mr_card", "cmp_card"), "hand", "", None, "hand"),)

    TOPIC_PAGES = dict(MolPanel.TOPIC_PAGES, nics=("nics",), acid=("acid",), nbo=("nbo",), mr=("mr",), texts_nics=("nics",),
                       composite=("composite",), orbpanel=("orbpanel",),
                       font=("", "nics"))

    def own_pages(self):
        return {"orbpanel": self.orbpanel.group, "nics": self.pages.nics_group, "acid": self.acid_page.group, "nbo": self.nbo.page, "mr": self.mr_page,
                "homa": self.homa.page, "composite": self.composite.page}

    def topic_has(self, key):
        if key == "font" and self._page == "nics":
            return super().topic_has("texts_nics")            # Schrift hat nur der Scan, nicht das 3D-Bild
        return {"orbpanel": self.orbpanel.on(self.entry()), "mr": self.mr_page.choice.count() > 1, "homa": self.homa.tbl.rowCount() > 0}.get(key, super().topic_has(key))

    def replaced(self):
        return (self.tbl, self.cmb_orb, self.pages.tbl_nics_files, self.acid_page.tbl, self.nbo.tbl_files, self.homa.cb_si)

    def _profile_column(self, *_):
        """Die frühere Spalte bleibt verborgen."""

    def _sync_calc_heads(self):
        """Welche Rechnung eine Seite zeigt, sagt der gewählte Chip."""

    # -- Geometrien als Chips ----------------------------------------------------------------------------------
    def item_rows(self):
        cur, es = self.entry(), self.entries()
        return [{"title": SI.chem_html(self.name_of(e)), "plain": self.name_of(e), "tip": Path(e["file"]).name, "visible": True, "color": None}
                for e in es], next((i for i, e in enumerate(es) if e is cur), -1)

    def item_switched(self):
        self.stop_numbering()

    def item_taken(self, other):
        super().item_taken(other)
        if other:
            self.item_switched()

    def sync_item(self):
        self.sync_widgets(orbital_only=True)

    def move_item(self, src, dst):
        es = self.entries()
        if 0 <= src < len(es) and 0 <= dst < len(es) and src != dst:
            es.insert(dst, es.pop(src))
            self.sync_widgets()
            self.render()

    def build_item(self, t):
        self._plan()

        def put(v):
            if self.items_current >= 0:
                self.tbl.item(self.items_current, 0).setText(v)
                self.sync_soon()
        t.field(T("ov_name"), P.Line.on(lambda: (self.entry() or {}).get("name") or "", put))
        t.add(P.Note(self.lbl_info))
        b = P.TextButton(T(self.REMOVE), "trash", tip=T("pan_remove"))
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(b)

    # -- Orbitale, Messen, Ansicht, Nummern ------------------------------------------------------------------------
    def build_eval(self):
        t = self.topic("orbitals", T("dft_orbitals"))
        self._add_dock("orbitals", "orbital", T("dft_orbitals"))
        self.orbs = t.add(P.RowList(self._orb_row, 2, [("name", T("col_orb"), True), ("val", lambda: "" if all(
            w.val.text().startswith("n") for w in self.orbs.rows) else "<i>E</i>")]))         # „n = …“ sagt selbst, was es ist
        self.mo_rows = t.add(P.Topic())
        add = P.IconButton("add", T("dft_orb_mo_tip"))
        add.clicked.connect(self.add_molden_mo)
        off = P.IconButton("trash", T("rm_molden_tip"), danger=True)
        off.clicked.connect(self.remove_molden)
        self.mo_rows.below(T("pan_orb_mo"), P.row(*self.at(P.Select(self.cmb_mo, P.CARD_W - 108)), add, off))
        b = P.TextButton(T("pan_orb_load"), "add", soft=True, tip=T("dft_orb_add_tip"))
        b.clicked.connect(self.add_orbital)
        t.line(b)
        self.b_orp = P.TextButton(T("orp_make"), "grid", tip=T("orp_make_tip"))
        self.b_orp.clicked.connect(self.make_orbpanel)
        self.row_orp = t.line(self.b_orp)
        s = self.surf_rows = t.add(P.Topic())
        s.head(T("pan_orb_surface"))
        s.add(*self.at(P.Choice(self.cmb_iso, [T("pan_orb_frac"), T("pan_orb_abs")]))).setToolTip(T("dft_orb_iso_tip"))
        self.row_iso = s.field(T("pan_orb_enclose"), *self.at(P.Stepper(self.sp_iso)), tip=T("dft_orb_iso_tip"))
        s.field(T("dft_orb_alpha"), *self.at(P.Stepper(self.sp_alpha)), tip=T("dft_orb_alpha_tip"))
        s.field(T("dft_orb_scheme"), *self.at(P.Select(self.cmb_scheme, texts={"hue": T("pan_orb_hue"), "sat": T("pan_orb_sat"),
                                                                              "opposite": T("pan_orb_opp")})))
        t.add(P.Note(self.lbl_orb))

        t = self.topic("measure", T("pan_measure"))
        self._add_dock("measure", "ruler", T("pan_measure"))
        self.value_head(t)
        self.b_clear = P.TextButton(T("xr_clear_sel"))
        self.b_clear.clicked.connect(self.clear_selection)
        self.row_clear = t.line(self.b_clear)

        t = self.topic("view", T("pan_view3d"))
        self._add_dock("view", "turn", T("pan_view3d"))
        self.build_view(t)

        self._number_topic()
        self._orbpanel_topic()
        self._nics_topic()
        self._acid_topic()
        self._nbo_topic()
        self._mr_topic()
        self._homa_topic()
        t = self.topic("composite", T("cmp_card"))
        t.add(self.composite.body)                            # dieselbe Karte wie in der Spalte des Reaktionspfads
        self._add_dock("composite", "table", T("cmp_card"))
        super().build_eval()

    def _orb_row(self, i):
        on, name, val, off = P.Toggle(), P.label("", "text"), P.label("", "text2"), P.IconButton("trash", T("pan_remove"), danger=True)
        on.setAccessibleName(T("pan_visible"))
        on.clicked.connect(lambda v: self.cmb_orb.setCurrentIndex(i + 1 if v else 0))
        off.clicked.connect(lambda: self._drop_orbital(i))
        w = P.row(name, None, val, off, on)
        w.on, w.name, w.val = on, name, val
        return w

    def _drop_orbital(self, i):
        """Ein anderes als das gezeigte Orbital entfernen lässt das gezeigte stehen."""
        now = self.orb_index(self.entry())
        self.drop_orbital(self.entry(), i, None if now in (None, i) else now - (now > i))

    def _more_menu(self):
        m = super()._more_menu()
        if self.has_old_profile():
            m.addAction(STYLE.icon("trash"), T("rm_profile_btn"), self.remove_profile).setToolTip(T("rm_profile_tip"))
        return m

    def _number_topic(self):
        t = self.topic("number", T("pan_atom_nums"))
        self._add_dock("number", "number", T("pan_atom_nums"))
        self.num_idle, self.num_busy = t.add(P.Topic()), t.add(P.Topic())
        a, b = self.num_idle, self.num_busy
        a.add(P.Note(lambda: T("dft_renumbered") if (self.entry() or {}).get("order") else T("dft_file_order")))
        new = P.TextButton(T("pan_num_new"), "number", soft=True, tip=T("dft_num_tip"))
        new.clicked.connect(lambda: (self.set_numbering(True), self.sync_soon()))
        a.line(new)
        a.add(P.Note(lambda: T("pan_num_how")))
        self.b_order, save = P.TextButton(T("dft_order_reset"), "reset", tip=T("dft_order_reset_tip")), \
            P.TextButton(T("dft_save_xyz"), "export", tip=T("dft_save_xyz_tip"))
        self.b_order.clicked.connect(self.reset_order)
        save.clicked.connect(lambda: self.save_xyz())
        self.ref_rows = a.add(P.Topic())
        self.ref_rows.head(T("pan_num_as")).setToolTip(T("dft_ref_tip"))
        self.ref_rows.add(*self.at(P.Select(self.cmb_ref, P.CARD_W - 40)))
        match = P.TextButton(T("pan_num_match"), tip=T("dft_ref_apply_tip"))
        match.clicked.connect(self.apply_reference)
        self.ref_rows.line(match)
        self.ref_rows.add(P.Note(self.lbl_ref))
        a.line(self.b_order, save)

        b.add(P.Note(self.lbl_num))
        self.add_switch(b, T("dft_h_follow"), self.cb_hfollow)
        self.b_apply, self.b_back, stop = P.TextButton(T("dft_num_apply"), soft=True), P.TextButton(T("dft_num_back"), "undo"), \
            P.TextButton(T("cancel"))
        self.b_apply.clicked.connect(self.apply_numbering)
        self.b_back.clicked.connect(self.undo_pick)
        stop.clicked.connect(lambda: self.set_numbering(False))
        b.line(self.b_apply, self.b_back, stop)

    def atom_clicked(self, k):
        if self.numbering and self.pview["open"] != "number":
            self.show_topic("number")                         # man sieht, dass Klicks gerade nummerieren
        super().atom_clicked(k)
        self.sync_soon()

    # -- Seiten mit eigener Abbildung ----------------------------------------------------------------------------------
    def _nics_topic(self):
        t, g = self.topic("nics", "NICS"), self.pages
        self._add_dock("nics", "orbital", "NICS")
        a, b = self.nics_parts = self.parts(t, [T("pan_files"), T("tab_figure")], "nics_part")
        a.add(P.Note(lambda: "" if g.nics["files"] else T("pan_nics_none")))
        self.file_rows(a, g.tbl_nics_files, g.remove_nics)
        self.add_button(a, T("pan_nics_add"), g.add_nics, "nics", T("dft_nics_add"))
        a.below(T("pan_geom_level"), *self.at(P.Line.of(g.ed_nics_geom, P.CARD_W - 36)), tip=T("dft_nics_geom_tip"))
        self.row_nics_show = b.add(*self.at(P.Choice(g.cmb_nics_show, [T("dft_nics3d"), T("dft_nics_scan")])))
        self.nics_grid = b.add(P.Topic())
        for head, sp, btn, al in (("pan_nics_pos", g.sp_nics_pos, g.btn_nics_pos, g.sp_nics_alpha),
                                  ("pan_nics_neg", g.sp_nics_neg, g.btn_nics_neg, g.sp_nics_alpha_neg)):
            self.nics_grid.head(T(head))
            self.nics_grid.field(T("acid_iso"), *self.at(P.Stepper(sp)))
            self.nics_grid.field(T("dft_nics3d_alpha"), *self.at(P.Stepper(al)))
            self.color_row(self.nics_grid, T("ov_color"), btn)
        self.start_view(self.nics_grid, lambda: g.nics, lambda: (g.sync_nics(), g.changed()))
        b.add(P.Note(lambda: T("pan_nics_scan") if self.topic_has("texts_nics") else ""))

    def build_pages(self):
        g = self.pages
        self.add_page_figure("nics", PageFigure(g.nics_canvas, lambda: g.nics_fig, g.nics_texts))   # Texte hat nur der Scan

    # -- Orbitalübersicht --------------------------------------------------------------------------------------------
    def make_orbpanel(self):
        if self.orbpanel.create():
            self.sync_result_tabs()
            self.show_topic("orbpanel")

    def _orbpanel_topic(self):
        t, g = self.topic("orbpanel", T("orp_page")), self.orbpanel
        self._add_dock("orbpanel", "grid", T("orp_page"))
        a, b = self.parts(t, [T("orp_range"), T("tab_figure")], "orbpanel_part")
        a.add(*self.at(P.Choice(g.cmb_mode, [T("orp_rel_short"), T("orp_abs_short")])))
        self.orp_rel = [a.field("HOMO \u2212", *self.at(P.Stepper(g.spins["below"])), tip=T("orp_rel_tip")),
                        a.field("LUMO +", *self.at(P.Stepper(g.spins["above"])), tip=T("orp_rel_tip"))]
        self.orp_abs = [a.field(T("orp_from"), *self.at(P.Stepper(g.spins["lo"])), tip=T("orp_abs_tip")),
                        a.field(T("orp_to"), *self.at(P.Stepper(g.spins["hi"])), tip=T("orp_abs_tip"))]
        self.orp_active = P.TextButton(T("orp_active"), "orbital", soft=True, tip=T("orp_active_tip"))
        self.orp_active.clicked.connect(g.show_active)
        self.row_orp_active = a.line(self.orp_active)
        a.add(P.Note(self._active_note))
        self.orp_head = a.head(T("orp_which"))
        self.orp_rows = a.add(P.RowList(self._orp_row, 2))
        self.orp_again = P.TextButton(T("orp_again"), "cycle", soft=True)
        self.orp_again.clicked.connect(lambda: g.retry())
        self.row_orp_again = a.line(self.orp_again)
        off = P.TextButton(T("orp_drop"), "trash", tip=T("orp_drop_tip"))
        off.clicked.connect(self._drop_orbpanel)
        a.line(off)
        b.field(T("orp_cols"), *self.at(P.Stepper(g.spins["cols"])), tip=T("orp_cols_tip"))
        b.field(T("orp_order"), *self.at(P.Select(g.cmb_order)))
        b.field(T("orp_w"), *self.at(P.Stepper(g.spins["w"])), tip=T("orp_w_tip"))
        b.head(T("orp_below"))
        self.orp_checks = {k: self.add_switch(b, T("orp_" + k), g.checks[k]) for k in ("name", "number", "energy", "occ")}
        b.field(T("size"), *self.at(P.Stepper(g.spins["pt"])))
        b.head(T("orp_export"))
        self.add_switch(b, T("orp_single"), g.checks["single"], T("orp_single_tip"))
        t.add(P.Note(lambda: T("orp_view_hint")))

    def _active_note(self):
        """Woher der aktive Raum stammt, bzw. warum es keinen Knopf dafür gibt."""
        g, e = self.orbpanel, self.entry()
        try:
            rows = g.rows(e) if g.on(e) else []
            frac = any(r["occ"] is not None and min(abs(r["occ"] - k) for k in (0, 1, 2)) > 1e-3 for r in rows)
            a = g.active(e) if frac else None
        except Exception:                                     # unlesbare Datei: der Hinweis steht auf der Seite
            return ""
        if frac and any(r.get("natural") for r in rows):
            return T("orp_natural")
        return "" if not frac or a and a["result"] else T("orp_active_occ" if a else "orp_active_unsure")

    def _drop_orbpanel(self):
        self.orbpanel.discard()
        self.go_page("")
        self.show_topic("orbitals")
        self.tell(T("pan_removed", name=T("orp_page")), links=[(T("act_undo"), self.main.undo)])

    def _orp_row(self, i):
        on, name, val, flip = P.Toggle(None, T("pan_visible")), P.label("", "text"), P.label("", "text2"), P.IconButton("cycle", T("orp_flip"))
        w = P.row(name, None, val, flip, on)
        on.clicked.connect(lambda *_: self.orbpanel.toggle("off", w.rid))
        flip.clicked.connect(lambda *_: self.orbpanel.toggle("flip", w.rid))
        w.on, w.name, w.val, w.flip, w.rid = on, name, val, flip, ""
        return w

    def _sync_orbpanel(self, e):
        g, rows = self.orbpanel, []
        try:
            rows = OP.in_range(g.rows(e), g.st(e)) if g.on(e) else []
            some = bool(e) and g.enabled and not g.on(e) and bool(e.get("molden") or e.get("orbitals"))
        except Exception:                                     # unlesbare Datei: der Hinweis steht auf der Seite
            some = False
        st = g.st(e)
        self.row_orp.setVisible(some)
        for w in self.orp_rel:
            w.setVisible(st["mode"] == "rel")
        for w in self.orp_abs:
            w.setVisible(st["mode"] == "abs")
        rows = rows if len(rows) <= 2 * OP.MAX else []
        self.orp_head.setVisible(bool(rows))
        for r, w in zip(rows, self.orp_rows.set_count(len(rows))):
            bits = OP.parts(r, {**OP.DEFAULT, "occ": st["occ"]}, spin=True)
            w.rid = r["id"]
            w.on.setChecked(r["id"] not in st["off"])
            w.name.setText(html.escape(bits[0][0] if len(bits[0]) == 1 else f"{bits[0][0]} ({r['no']})"))
            w.val.setText(html.escape(bits[1][-1].replace("$n$", "n") if len(bits) > 1 else ""))      # P.label setzt n kursiv
            w.flip.role = "accent" if r["id"] in st["flip"] else "text2"
            w.flip.update()
        self.row_orp_active.setVisible(bool(rows) and g.active(e) is not None)
        self.row_orp_again.setVisible(bool(g.on(e) and g.why_stopped(e)))
        known = g.rows(e) if rows else []
        self.orp_checks["energy"].setEnabled(any(r["ev"] is not None for r in known))
        self.orp_checks["occ"].setEnabled(any(r["occ"] is not None for r in known))
        self.orp_checks["name"].setEnabled(any(OP.front_of(r) for r in known))

    def _acid_topic(self):
        t, g = self.topic("acid", "ACID"), self.acid_page
        self._add_dock("acid", "orbital", "ACID")
        a, b = self.parts(t, [T("pan_files"), T("tab_figure")], "acid_part")
        a.add(P.Note(lambda: "" if g.tbl.rowCount() else T("pan_acid_none")))
        self.file_rows(a, g.tbl, g.remove)
        self.add_button(a, T("pan_acid_add"), g.add, "acid", T("acid_add"))
        a.below(T("pan_geom_level"), *self.at(P.Line.of(g.ed_geom, P.CARD_W - 36)), tip=T("acid_geom_tip"))
        b.head(T("pan_orb_surface"))
        self.row_acid_iso = b.field(T("acid_iso"), *self.at(P.Stepper(g.sp_iso)), tip=T("acid_iso_tip"))
        b.field(T("dft_nics3d_alpha"), *self.at(P.Stepper(g.sp_alpha)))
        self.color_row(b, T("acid_color"), g.btn_color)
        b.add(P.Note(g.lbl_iso_file))
        self.h_arrows = b.head(T("acid_arrows"))
        self.row_arrows = self.add_switch(b, T("pan_show"), g.cb_arrows)
        self.arrow_rows = [b.field(T("size"), *self.at(P.Stepper(g.sp_arrow)), tip=T("acid_arrow_size_tip")),
                           b.field(T("acid_density"), *self.at(P.Stepper(g.sp_density)), tip=T("acid_density_tip")),
                           self.color_row(b, T("pan_acid_shaft"), g.btn_shaft), self.color_row(b, T("pan_acid_head"), g.btn_head)]
        self.field_rows = [self.add_switch(b, T("acid_field"), g.cb_field), self.color_row(b, T("ov_color"), g.btn_field, T("acid_field_tip"))]
        self.start_view(b, lambda: g.acid, g.changed)

    def _nbo_topic(self):
        t, g = self.topic("nbo", "NBO"), self.nbo
        self._add_dock("nbo", "molecule", "NBO")
        a, b, c = self.parts(t, [T("pan_files"), T("tab_figure"), T("pan_tables")], "nbo_part")
        a.add(P.Note(lambda: "" if g.tbl_files.rowCount() else T("pan_nbo_none")))
        self.file_rows(a, g.tbl_files, g.remove, lambda: next((i for i, f in enumerate(g.st["files"]) if f is g.entry()), 0))
        a.add(P.Note(g.lbl_files))
        self.add_button(a, T("pan_nbo_add"), g.add, "nbo", T("nbo_add"))
        b.head(T("nbo_atoms"))
        b.field(T("pan_label_text"), *self.at(P.Select(g.cmb_atoms, texts={"charge": T("pan_nbo_charge"), "spin": T("pan_nbo_spin"),
                                                                           "none": T("pan_nbo_none_lab")})), tip=T("nbo_atoms_tip"))
        b.field(T("nbo_els"), *self.at(P.Line.of(g.ed_els)), tip=T("nbo_els_tip"))
        self.color_row(b, T("ov_color"), g.btn_q, T("nbo_color_q"))
        b.head(T("nbo_bonds"))
        b.field(T("pan_label_text"), *self.at(P.Select(g.cmb_bonds, texts={"nrt": T("pan_nbo_nrt"), "wiberg": "Wiberg",
                                                                           "none": T("pan_nbo_none_lab")})), tip=T("nbo_bonds_tip"))
        b.field(T("nbo_thr"), *self.at(P.Stepper(g.sp_thr)), tip=T("nbo_thr_tip"))
        self.color_row(b, T("ov_color"), g.btn_bo, T("nbo_color_bo"))
        b.head(T("pan_both"))
        b.field(T("nbo_dec"), *self.at(P.Stepper(g.sp_dec)))
        self.add_switch(b, T("nbo_show_h"), g.cb_h)
        self.add_switch(b, T("nbo_h_labels"), g.cb_hlab)
        self.start_view(b, lambda: g.st, g.figure_changed)
        self.row_nbo_spin = c.field(T("nbo_spin"), *self.at(P.Select(g.cmb_spin)), tip=T("nbo_spin_tip"))
        c.field(T("pan_nbo_rs"), *self.at(P.Stepper(g.sp_rs)), tip=T("nbo_rs_max_tip"))
        c.head(T("pan_e2_head"))
        c.field(T("pan_from"), *self.at(P.Stepper(g.sp_e2)), tip=T("nbo_e2_min_tip"))

    def _mr_topic(self):
        t, g = self.topic("mr", T("mr_card")), self.mr_page
        self._add_dock("mr", "table", T("mr_card"))
        for text, cmb in (("mr_result", g.choice), ("mr_singlet", g.singlet), ("mr_triplet", g.triplet), ("mr_sign", g.sign)):
            t.below(T(text), *self.at(P.Select(cmb, P.CARD_W - 40)))

    # -- Aussehen ----------------------------------------------------------------------------------------------------
    def build_look(self):
        t = self.topic("style", T("xr_style"))
        self._add_dock("style", "brush", T("xr_style"))
        self.pick_style = P.Select(self.cmb_style, texts={"mercury": "Mercury", "flat": "Olex2"})
        self.row_style = t.field(T("xr_style"), *self.at(self.pick_style))
        t.add(P.Note(lambda: "" if self.cmb_style.isEnabled() else T("pan_orb_style")))
        self.row_ccol = self.add_switch(t, T("dft_cartoon_color"), self.cb_ccol)
        self.add_switch(t, T("xr_show_h"), self.cb_h)
        self.ball_rows = [t.field(T("dft_radius"), *self.at(P.Stepper(self.sp_rad)), tip=self.sp_rad.toolTip()),
                          t.field(T("xr_bond_lw"), *self.at(P.Stepper(self.sp_bond)), tip=self.sp_bond.toolTip())]
        t.field(T("bg_label"), *self.at(P.Select(self.cmb_bg)), tip=T("bg_tip"))

        t = self.topic("labels", T("xr_labels"))
        self._add_dock("labels", "tag", T("xr_labels"))
        self.add_switch(t, T("pan_labels_show"), self.cb_lab)
        self.add_switch(t, T("dft_export_labels"), self.cb_explab)
        t.group(T("grp_content"))
        t.field(T("pan_label_text"), *self.at(P.Select(self.cmb_lstyle, texts={"el_num": T("pan_lab_short_el"), "num": T("pan_lab_short_num"),
                                                                              "ref": T("pan_lab_short_ref")})), tip=T("dft_lab_ref_tip"))
        self.add_switch(t, T("xr_h_labels"), self.cb_hlab)
        self.add_switch(t, T("dft_zero_based"), self.cb_zero)
        self.row_symbols = self.add_switch(t, T("dft_orb_labels"), self.cb_orb_lab)
        self.mol_label_rows(t)
        t.add(P.Note(lambda: T("pan_label_hint")))

    # -- Abgleich ----------------------------------------------------------------------------------------------------
    def sync_topics(self):
        super().sync_topics()
        e, st = self.entry(), self.st
        if self.items_current >= 0:
            self.topics["item"].title = self.chips.sig[self.items_current]["title"]
        k = self.orb_index(e)
        for i, w in enumerate(self.orbs.set_count(self.cmb_orb.count() - 1)):
            full = self.cmb_orb.itemText(i + 1)
            m = re.search(r"[−-]?\d+\.\d+ eV", full)
            name = full.split(" (")[0].split(",")[0]
            w.on.setChecked(i == k)
            w.name.setText(html.escape(name))
            n = re.search(r"n = [−-]?\d\.\d+", full)                 # aktives Orbital: Besetzung statt Energie
            w.val.setText(n.group(0) if n else m.group(0) if m else "")
            w.setToolTip(full)
        self.mo_rows.setVisible(self.cmb_mo.count() > 0)
        self.surf_rows.setVisible(k is not None)
        self.row_iso.label.setText(T("pan_orb_enclose" if st.get("orb_iso_mode", "frac") == "frac" else "pan_orb_abs"))
        self.row_clear.setVisible(bool(self.sel))
        self._sync_orbpanel(e)

        self.num_idle.setVisible(not self.numbering)
        self.num_busy.setVisible(self.numbering)
        for b in (self.b_apply, self.b_back):
            b.setEnabled(bool(self.picks))
        self.b_order.setVisible(bool((e or {}).get("order") or (e or {}).get("ref_labels")))
        self.ref_rows.setVisible(self.cmb_ref.count() > 0)

        ibo = k is not None or st.get("style") == "iboview"
        self.row_ccol.setVisible(st.get("style") == "cartoon" and k is None)
        self.pick_style.setToolTip(self.cmb_style.toolTip())
        self.row_symbols.setVisible(ibo)
        self.row_style.setVisible(k is None)

        data = self.pages.nics_data()[0]
        grid, scan = any(d["grid"] for d in data), any(d["scan"] for d in data)
        three = grid and (self.pages.nics["show"] == "3d" or not scan)
        self.row_nics_show.setVisible(grid and scan)
        self.nics_grid.setVisible(three)
        g = self.acid_page
        try:
            src = g.data()[0]
        except Exception:
            src = None
        mesh = src is not None and src["kind"] == "mesh"
        arrows, field = mesh and len(src["mesh"]["arrows"]) > 0, mesh and src["mesh"]["field"] is not None
        self.row_acid_iso.setVisible(not mesh)
        self.h_arrows.setVisible(arrows or field)
        self.row_arrows.setVisible(arrows)
        for w in self.arrow_rows:
            w.setVisible(arrows and g.cb_arrows.isChecked())
        self.field_rows[0].setVisible(field)
        self.field_rows[1].setVisible(field and g.cb_field.isChecked())
        cur = self.nbo.entry()
        self.row_nbo_spin.setVisible(bool(cur and (self.nbo.data(cur)[0] or {}).get("spin")))
