"""CV-Tab mit der neuen Oberfläche (Muster der anderen Tabs). Rechnung, Zustand, Abbildung, Export und SI kommen unverändert
aus `CVTab`."""
from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QCheckBox

from elucida.app import panel as P
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.formats import echem_any as ANY
from elucida.tabs import stated as SAID
from elucida.tabs.cv import CVTab, couple_of, one_cycle, suggest_couples
from elucida.tabs.panel_tab import PanelTab


class CVPanelTab(PanelTab, CVTab):
    MORE = ("diffusion", "electrons", "setup", "size")
    OPEN = "couples"
    DISPLAY_EXTRA = {"axes": {}}                              # eigene Achsenvorgaben: Vorlagen tragen sie, Zurücksetzen leert

    def prepare(self):
        for cb in (self.cb_density, self.cb_gradient, self.cb_invert, self.cb_e12_each, self.cb_bar, self.cb_arrow,
                   *self.tf_card.findChildren(QCheckBox)):
            P.STYLE.long_tip(cb)

    # -- Messungen ------------------------------------------------------------------------------------
    def item_rows(self):
        st, refs, grad = self.st, self.ref_uids(), getattr(self, "grad_colors", {}) or {}
        out, cur = [], -1
        for i, e in enumerate(st["files"]):
            sub = [e["group"]] if e.get("group") else []
            try:
                d = self.data(e["file"])
                rate, n = d["meta"]["scanrate"], len(d["cycles"])
                if rate and f"{round(rate, 1):g}" not in e["label"]:
                    sub.append(f"{round(rate, 1):g} mV s⁻¹")
                sub.append(T("pan_cycles", n=n) if n != 1 else T("pan_cycle_1"))
            except Exception:
                sub.append(T("pan_unreadable"))
            if not e["visible"]:
                sub.append(T("pan_hidden"))
            if e["uid"] in refs:
                sub.append(T("pan_ref"))
            plain = QTextDocumentFragment.fromHtml(core.unit_html(e["label"])).toPlainText()
            out.append({"title": core.unit_html(e["label"]), "plain": plain, "tip": " · ".join([plain] + sub),
                        "visible": bool(e["visible"]), "ref": e["uid"] in refs,
                        "color": grad.get(e["uid"], e["color"]) if st["gradient"] else e["color"]})
            if e["uid"] == self.pview["sel"]:
                cur = i
        if cur != self.table.currentRow() and cur >= 0:      # Tab neu gebaut (Rückgängig): Auswahl wieder setzen
            self.table.selectRow(cur)
        return out, cur

    def item_data(self, i):
        return self.st["files"][i]

    def build_item(self, r):
        cur = self.current_file
        self.ed_name = P.Line.on(lambda: (cur() or {}).get("label", ""), lambda t: self._set_cell(1, t))
        r.field(T("ov_name"), self.ed_name)
        self.sw_color, self.sw_vis = P.Swatch(T("pan_color_tip")), P.Toggle(None, T("pan_visible"))
        self.sw_color.clicked.connect(lambda: self.ask_color(self.items_current))
        self.sw_vis.toggled.connect(lambda on: self.items_current >= 0 and self.show_item(self.items_current, on))
        r.field(T("ov_color"), self.sw_color)
        r.field(T("pan_visible"), self.sw_vis)
        self.ed_group = P.Line.on(lambda: (cur() or {}).get("group", ""), lambda t: self._set_cell(4, t),
                                  hint=T("pan_group_hint"))
        r.field(T("cv_group"), self.ed_group, tip=T("cv_group_tip"))
        self.sw_std = P.Toggle(None, T("pan_has_std"))
        self.sw_std.toggled.connect(lambda on: cur() and self.set_ref_run(cur(), on))
        r.field(T("pan_has_std"), self.sw_std, tip=T("cv_ref_col_tip"))
        short = {k: T("pan_fref_" + k) for k in ("global", "internal", "manual")}
        r.field(T("cv_ref"), P.Select(self.cmb_fref, P.WIDE_W, short))
        self._own_int = [r.field(T("cv_ref_file"), P.Select(self.cmb_fref_file, P.WIDE_W)),
                         r.field(T("pan_window"), P.Stepper(self.sp_fref_lo, 70, ends=False), "–",
                                 P.Stepper(self.sp_fref_hi, 70, ends=False), unit="V", tip=T("cv_ref_window_long")),
                         r.field(T("pan_standard"), P.Select(self.cmb_fcompound, 110),
                                 P.Stepper(self.sp_fref_value, 92, ends=False), tip=T("cv_ref_value_tip"))]
        self._own_man = [r.field(T("cv_offset"), P.Stepper(self.sp_foffset), tip=T("cv_offset_tip"))]
        r.add(P.Note(self.lbl_fref_info))
        self.b_struct, self.b_struct_off = P.TextButton("", "open"), P.IconButton("trash", T("pan_struct_off"), danger=True)
        self.b_struct.clicked.connect(self.choose_file_structure)
        self.b_struct_off.clicked.connect(lambda: self.set_file_structure(None))
        r.field(T("structure"), self.b_struct, self.b_struct_off)
        self._struct = [r.field(T("pan_struct_w"), P.Stepper(self.sp_struct_w), tip=T("img_size")),
                        r.field(T("ov_struct_color"), P.Toggle(self.cb_fstruct_color))]
        self.sw_flip = P.Toggle(None, T("ec_flip"))
        self.sw_flip.toggled.connect(self.flip_current)
        r.field(T("ec_flip"), self.sw_flip, tip=T("ec_flip_tip"))
        r.add(P.Note(self.sign_note))
        off = P.TextButton(T("pan_remove_short"), "trash", tip=T("pan_remove"))
        off.clicked.connect(lambda: self.remove_item(self.items_current))
        r.line(off)

    def sign_note(self):
        """Was die Datei der gewählten Messung zum Vorzeichen des Stroms sagt."""
        try:
            return T(ANY.sign_of(self.data(self.current_file()["file"])["meta"])[1])
        except Exception:                                    # nichts gewählt oder nicht lesbar
            return ""

    def flip_current(self, on):
        e = self.current_file()
        if e is None or bool(e.get("flip")) == bool(on):
            return
        if on:
            e["flip"] = True
        else:
            e.pop("flip", None)                              # ohne eigene Wahl kein Schlüssel
        self.timer.start()

    def _set_cell(self, col, text):
        it = self.table.item(self.table.currentRow(), col)
        if it is not None:
            it.setText(text)

    def pick_item(self, i):
        """Messung wählen, ihre Karte zeigen; noch ein Klick schließt sie."""
        fs = self.st["files"]
        if not 0 <= i < len(fs) or (fs[i]["uid"] == self.pview["sel"] and self.pview["open"] == "item"):
            self.pview["sel"] = None
            self.table.setCurrentCell(-1, -1)
        else:
            self.pview["sel"] = fs[i]["uid"]
            self.table.selectRow(i)
        self.sync_panel()
        self.show_topic("item" if self.pview["sel"] else None)

    def curve_clicked(self, curve):
        """Messkurve oder Punkt einer Auftragung: Karte der Messung; Ausgleichsgerade: was aus ihr gerechnet wird."""
        uid, uids = curve.get("uid"), curve.get("uids")
        if uid is None and uids and self._hit_point is not None:
            uid = uids[self._hit_point]
        i = next((i for i, e in enumerate(self.st["files"]) if e["uid"] == uid), -1)
        if i < 0:
            return self.open_row("diffusion") if self.st["plot"] in ("rs", "rs_v") else super().curve_clicked(curve)
        if (self.pview["open"] != "item" or self.st["files"][i]["uid"] != self.pview["sel"]):
            self.pick_item(i)

    def curve_tools(self, c, i):
        uids = c.get("uids")
        uid = uids[i] if c.get("uid") is None and uids and i < len(uids) else c.get("uid")
        k = next((k for k, e in enumerate(self.st["files"]) if e["uid"] == uid), -1)
        if k < 0:
            return {}
        out = {"color": lambda color: self.color_item(k, color), "hide": (T("pan_hide"), lambda: self.show_item(k, False))}
        if self.st["plot"] == "cv" and c.get("_off_e") is not None:
            out["acts"] = self._couple_acts(self.st["files"][k], float(c["x"][i]) + c["_off_e"])
        return out

    def _couple_acts(self, e, em):
        """Redoxpaar an dieser Stelle (em: Potential wie gemessen): auswerten oder nicht, Basislinie, als Standard nehmen."""
        cyc, half = self.cycle_of(e), 0.25
        shift = self.file_offset(e)[0] - self.reference_offset()[0]      # Fenster stehen in Potentialen der globalen Referenz
        mid = lambda w: abs((w[0] + w[1]) / 2 - em)                                                 # noqa: E731
        found = min((w for w in (suggest_couples(cyc["E"], cyc["I"]) if one_cycle(cyc) else []) if w[0] <= em <= w[1]), key=mid, default=None)
        cs, on = self.st["couples"], self.st["baseline"]
        k = min((k for k, w in enumerate(cs) if min(w) <= em - shift <= max(w)), key=lambda k: abs(sum(cs[k]) / 2 - em + shift), default=None)
        if k is None:
            lo, hi = found or (round(em - half, 2), round(em + half, 2))
            def add():
                self.st["couples"].append([lo - shift, hi - shift])
                self.fill_couples()
                self.timer.start()
            out = [(T("cp_cv_add"), "redox", add, T("cp_cv_add_tip", a=f"{lo - self.file_offset(e)[0]:.2f}".replace("-", "−"), b=f"{hi - self.file_offset(e)[0]:.2f}".replace("-", "−")))]
        else:
            out = [(T("cp_cv_base_off" if on else "cp_cv_base_on"), "baseline", self.cb_baseline.toggle, self.cb_baseline.toolTip()),
                   (T("cp_cv_drop", n=k + 1), "trash", lambda: self.drop_couple(k))]
        st = self.st
        if found and not (st["ref_mode"] == "internal" and st.get("ref_uid") == e["uid"] and st["ref_lo"] <= sum(found) / 2 <= st["ref_hi"]):
            r = couple_of(cyc, *found)
            if r is not None and not r["invalid"] and r["epa"] > r["epc"]:
                out.append((T("cp_cv_ref", name=self.cmb_compound.currentText()), "target", lambda: self.apply_ref_pick(e["uid"], r["epa"], r["epc"]), T("cp_cv_ref_tip")))
        return out

    def show_item(self, i, on):
        self.st["files"][i]["visible"] = bool(on)
        self.fill_table()
        self.timer.start()

    def move_item(self, src, dst):
        self.move_row(src, dst)
        self.pview["sel"] = self.st["files"][dst]["uid"] if self.pview["sel"] else None
        self.sync_soon()

    def color_item(self, i, c):
        """Eigene Farbe. Gilt gerade der Farbverlauf, behalten die anderen ihre gezeigte Farbe und der Verlauf geht aus."""
        fs, grad = self.st["files"], getattr(self, "grad_colors", {}) or {}
        if grad and self.st["gradient"]:
            for e in fs:
                e["color"] = grad.get(e["uid"], e["color"])
            self.grad_colors = {}
            self.cb_gradient.setChecked(False)
        fs[i]["color"] = c
        self.fill_table()
        self.timer.start()

    def remove_item(self, i):
        """Messung aus dem Tab nehmen, ein Rückgängig-Schritt. War sie die Referenz, gilt danach keine (nie still eine andere)."""
        if self.remove_data(self.st["files"][i]["uid"]):
            self.pview["sel"] = None
            self.sync_soon()

    # -- Hinweise unter dem Bild ------------------------------------------------------------------------
    def eval_notes(self):
        """Hinweise zur Auswertung: was `note` sagt (Fläche, Referenz, Scanraten) und die Warnungen der Ergebnistabellen mit
        ihrer Anzahl. Die Referenz selbst ohne Warnung ist kein Hinweis, sie steht im Thema „Referenz“."""
        if not any(e["visible"] for e in self.st["files"]):
            return []
        out = [x for x in (getattr(self, "note", "") or "").split("\n") if x and (x not in self.ref_lines or "⚠" in x)]
        return out + [lb.text() for lb in self.warn_lbls.values() if lb.text()]

    def notes_show(self, error=None):
        plain = [n.lstrip("⚠ ") for n in self._notes]
        for x in (self.eval_notes() if error is None else ()):
            x = x.lstrip("⚠ ").strip()
            if x not in plain:                                # manche stehen schon da (`add_note`)
                plain.append(x)
                self._notes.append(x)
        self.lbl_note.setToolTip("\n".join(lb.toolTip() for lb in self.warn_lbls.values() if lb.text() and lb.toolTip()))
        super().notes_show(error)

    # -- Auswertung -----------------------------------------------------------------------------------
    def build_eval(self):
        t = self.topic("cycle", T("cv_cycle"))
        t.field(T("pan_cycle_used"), *self.at(P.Stepper(self.sp_cycle)), tip=T("cv_cycle_tip"))
        t.add(P.Note(lambda: T("cv_cycle_tip")))
        self._add_dock("cycle", "cycle", T("cv_cycle"), T("cv_cycle_tip"))

        t = self.topic("baseline", T("cv_baseline"))
        self.add_switch(t, T("pan_bl_on"), self.cb_baseline, T("cv_baseline_tip"))
        self._bl = [t.field(T("pan_gap"), *self.at(P.Stepper(self.sp_bl_gap)), tip=T("cv_baseline_tip")),
                    self.add_switch(t, T("cv_show_bl"), self.cb_show_bl)]
        t.add(P.Note(lambda: T("pan_bl_note") if self.st["baseline"] else ""))
        self._add_dock("baseline", "baseline", T("cv_baseline"), T("cv_baseline_tip"))

        t = self.topic("couples", T("pan_couple"))
        self._places.append((self.tbl_couples, "couples"))
        self.box_couples, self.couple_rows = t.add(P.Topic()), []
        self.couple_heads = self.box_couples.add(P.Heads(lambda: self.couple_rows, [(lambda w: w.nums[0], T("col_from")), (lambda w: w.nums[1], T("col_to"))]))
        b1, b2 = P.TextButton(T("pan_find"), "wand", soft=True, tip=T("pan_find_tip")), P.TextButton(T("pan_couple_add"), "add")
        b1.clicked.connect(self.suggest)
        b2.clicked.connect(self.add_couple)
        t.line(b1, b2)
        t.add(P.Note(lambda: T("pan_couple_tip") + "."))
        self._add_dock("couples", "redox", T("pan_couple"), T("cv_couples_tip"))

        t = self.topic("ref", T("cv_ref"))
        self._places.append((self.cmb_ref, "ref"))
        self.sel_ref = P.Select(None, P.WIDE_W)
        self.sel_ref.picked.connect(self.ref_picked)
        t.field(T("pan_ref_in"), self.sel_ref, tip=T("cv_ref_col_tip"))
        self.b_pick = P.TextButton(T("pan_pick"), "target", soft=True, tip=T("cv_ref_pick_tip"))
        self.b_pick.clicked.connect(lambda: self.btn_ref_pick.setChecked(not self.btn_ref_pick.isChecked()))
        self._ref_int = [t.line(self.b_pick),
                         t.field(T("pan_standard"), *self.at(P.Select(self.cmb_compound, 95),
                                                             P.Stepper(self.sp_ref_value, 97, ends=False)),
                                 tip=T("cv_ref_value_tip")),
                         t.field(T("pan_window"), *self.at(P.Stepper(self.sp_ref_lo, 72, ends=False)), "–",
                                 *self.at(P.Stepper(self.sp_ref_hi, 72, ends=False)), unit="V", tip=T("cv_ref_window_long"))]
        self._ref_man = [t.field(T("cv_offset"), *self.at(P.Stepper(self.sp_offset)), tip=T("cv_offset_tip"))]
        t.field(T("pan_electrode"), *self.at(P.Line.of(self.ed_electrode)), tip=T("ec_ref_tip"))
        self.b_ref_ok = P.TextButton(T("ec_ref_ok", ref=SAID.OLD_ELECTRODE), "check", soft=True, tip=T("ec_ref_ok_tip"))
        self.b_ref_ok.clicked.connect(lambda: self.confirm_electrode())
        self._ref_ok = t.line(self.b_ref_ok)
        t.add(P.Note(self.ref_state))
        t.group(T("grp_in_fig"))
        self._mk = self.add_switch(t, T("cv_ref_marker"), self.cb_ref_marker)
        self._std = self.add_switch(t, T("cv_ref_color"), self.cb_ref_color)
        self._add_dock("ref", "target", T("pan_ref"), T("cv_ref_col_tip"))

        t, todo = self.topic("diffusion", T("grp_diffusion")), T("pan_enter")
        t.field(T("cv_rs_n"), *self.at(P.Stepper(self.sp_rs_n)), tip=self.sp_rs_n.toolTip())
        for key, sp, miss in (("cv_rs_area", self.sp_rs_area, todo), ("cv_rs_conc", self.sp_rs_conc, todo),
                              ("cv_rs_temp", self.sp_rs_temp, None), ("cv_k0_D", self.sp_k0_D, None), ("cv_k0_alpha", self.sp_k0_alpha, todo)):
            if key == "cv_k0_D":
                t.group(T("grp_k0"))
            t.field(T(key), *self.at(P.Entry(sp, miss)), tip=sp.toolTip())
        t.add(P.Note(self.lbl_rs_hint))
        t = self.topic("electrons", T("grp_electrons"))
        t.head(T("pan_n_std"))
        for key, sp in (("cv_n_cstd", self.sp_n_cstd), ("cv_n_D", self.sp_n_D), ("cv_n_Dstd", self.sp_n_Dstd)):
            t.field(T(key), *self.at(P.Entry(sp, todo)), tip=sp.toolTip())
        t.add(P.Note(lambda: T("pan_n_note"))).setToolTip(T("cv_n_hint").replace("\u200b", ""))
        t.head(T("pan_n_coul")).setToolTip(T("cv_n_coul_tip"))
        t.field(T("pan_couple_1of"), *self.at(P.Select(self.cmb_n_couple, texts={0: T("pan_pick_couple"), None: T("pan_pick_couple")})),
                tip=T("cv_n_coul_tip"))
        self._coul = [t.field(T(key), *self.at(P.Entry(sp, todo)), tip=sp.toolTip())
                      for key, sp in (("cv_n_coul_q", self.sp_n_q), ("cv_n_coul_mol", self.sp_n_mol))]
        t = self.topic("setup", T("cv_acs_group"))
        own = self.project_setup() is None                   # im Projekt steht der Aufbau einmal in den Angaben
        for key, ed in self.ed_acs.items():
            if own:
                lk = ("fixt_cv_" if key == "acs_ref" else "cv_") + key
                t.field(T(lk), *self.at(P.Line.of(ed)))
        t.add(P.Note(self.lbl_acs_pub))
        t.group(T("grp_in_si"))
        t.add(P.Note(self.lbl_acs_text, css="color: palette(text);", boxed=True))
        t.add(P.Note(self.lbl_acs_file))
        t.add(P.Note(self.lbl_acs_missing, css=P.STYLE.NOTE_CSS))

    # -- Referenz: Messung mit dem Standard wählen genügt, wenn darin genau ein Paar steht --------------------------
    def ref_state(self):
        """Ein Satz zum Stand der Referenz (dieselben Zahlen wie in der Auswertung)."""
        try:
            return self.reference_offset()[2]
        except Exception:                                    # unlesbare Referenzdatei: die Karte bleibt benutzbar
            return ""

    def toggle_ref_pick(self, on):
        super().toggle_ref_pick(on)
        self.sync_soon()                                     # Knopf heißt solange „Abbrechen“

    def cancel_ref_pick(self):
        super().cancel_ref_pick()
        self.sync_soon()

    def ref_picked(self, data):
        if data in ("none", "manual"):
            return self.set_ref_mode(data)
        self.set_ref_mode("internal")
        self.cmb_ref_file.setCurrentIndex(max(0, self.cmb_ref_file.findData(data)))
        e = next((x for x in self.st["files"] if x["uid"] == data), None)
        try:
            c = self.cycle_of(e)
            r = couple_of(c, self.sp_ref_lo.value(), self.sp_ref_hi.value())
            if r is not None and not r["invalid"]:
                return                                       # das bisherige Fenster passt schon
            found = suggest_couples(c["E"], c["I"]) if one_cycle(c) else []
        except Exception:
            return
        if len(found) == 1:                                  # genau ein Paar: das ist der Standard
            self.sp_ref_lo.setValue(found[0][0])
            self.sp_ref_hi.setValue(found[0][1])
            self.tell(T("pan_ref_found", lo=f"{found[0][0]:.2f}", hi=f"{found[0][1]:.2f}"), ms=8000)
        else:                                                # keins oder mehrere: nicht raten
            self.tell(T("pan_ref_choose"), ms=8000)

    def set_ref_mode(self, mode):
        self.cmb_ref.setCurrentIndex(max(0, self.cmb_ref.findData(mode)))

    def couple_edited(self, i, j, v):
        self.st["couples"][i][j] = round(v + self._offset, 6)
        self.fill_couples()
        self.timer.start()

    def drop_couple(self, i):
        del self.st["couples"][i]
        self.fill_couples()
        self.timer.start()

    def _sync_couples(self):
        cs, lay = self.st["couples"], self.box_couples.layout()
        while len(self.couple_rows) > len(cs):
            w = self.couple_rows.pop()
            lay.removeWidget(w)
            w.hide()
            w.deleteLater()
        while len(self.couple_rows) < len(cs):
            i = len(self.couple_rows)
            nums = [P.Number(decimals=3, lo=-10, hi=10, step=0.01, width=82, tip=T("pan_couple_tip")) for _ in "ab"]
            for j, n in enumerate(nums):
                n.edited.connect(lambda v, i=i, j=j: self.couple_edited(i, j, v))
            off = P.IconButton("trash", T("pan_couple_off"), danger=True)
            off.clicked.connect(lambda _=False, i=i: self.drop_couple(i))
            w = self.box_couples.add(P.row(P.label(str(i + 1), "text2"), None, nums[0], P.label("–", "text2"), nums[1], P.label("V", "text2"), off))
            w.nums = nums
            self.couple_rows.append(w)
        for w, c in zip(self.couple_rows, cs):
            for n, v in zip(w.nums, c):
                if not n.hasFocus():
                    n.set_value(v - self._offset)
        self.box_couples.setVisible(bool(cs))
        self.couple_heads.soon()

    # -- Aussehen: was nur die CV hat ----------------------------------------------------------------------
    def look_first(self, t):
        t.field(T("cv_plot"), *self.at(P.Select(self.cmb_plot, P.WIDE_W, {k: T("pan_plot_" + k) for k in self.PLOTS})),
                tip=T("cv_plot_tip"))

    def look_axis(self, k, t):
        if k == "y":
            self._dens = self.add_switch(t, T("cv_density"), self.cb_density)
            self.add_switch(t, T("cv_invert"), self.cb_invert)

    def build_look(self):
        t = self.topic("curves", T("pan_curves"))
        self.seg_stack = t.add(P.Segment([T("cmp_overlaid"), T("cmp_stacked")]))
        self.seg_stack.changed.connect(lambda i: self.cb_stack.setChecked(bool(i)))
        self._places.append((self.cb_stack, "curves"))
        self._gap = t.field(T("pan_gap"), *self.at(P.Stepper(self.sp_gap)), tip=T("cv_stack_gap_tip"))
        t.field(T("pan_line_w"), *self.at(P.Stepper(self.tf_card.sp_line)), tip=self.tf_card.sp_line.toolTip())
        self.add_switch(t, T("cv_gradient"), self.cb_gradient)
        self._bar = [self.add_switch(t, T("cv_scale_bar"), self.cb_bar),
                     t.field(T("cv_scale_bar_v"), *self.at(P.Stepper(self.sp_bar, start=lambda: 10.0)))]
        self._arrow = self.add_switch(t, T("pan_arrow"), self.cb_arrow)
        self._add_dock("curves", "curve", T("pan_curves"))

    def look_texts(self, t):
        self._cvt = [self.add_switch(t, T("pan_labels"), self.cb_e12)]
        self._lab = [t.field(T("pan_label_kind"), *self.at(P.Select(
                         self.cmb_peaklab, P.WIDE_W, {k: T("pan_peaklab_" + k) for k in ("e12", "epa", "epc", "both")})),
                         tip=T("cv_peaklab_tip")),
                     self.add_switch(t, T("cv_e12_each"), self.cb_e12_each)]

    def element_field(self, key):
        """Struktur einer Messung -> ihre Karte, Struktur des Standards, Pfeil und Balken -> ihr Schalter."""
        if key.startswith("image_struktur_"):
            i = next((i for i, e in enumerate(self.st["files"]) if e["uid"] == key[15:]), -1)
            if i < 0:
                return None
            if self.pview["sel"] != self.st["files"][i]["uid"] or self.pview["open"] != "item":
                self.pick_item(i)
            return self.b_struct
        return {"image_ref": self._mk.switch, "arrow_scan": self._arrow.switch,
                "scale_bar": self._bar[1]}.get("image_ref" if key.startswith("image_ref_") else key)

    # -- x-Achse der CV: Bereich wie bisher in x_auto/x_min/x_max ---------------------------------------------
    def shown_range(self, k):
        st = self.st
        if st["plot"] == "cv":
            if k == "x" and not st["x_auto"]:
                return st["x_min"], st["x_max"], True
            if k == "y" and st["ymax"] > 0 and not self.axes_own().get("y"):
                lo, hi, _ = super().shown_range(k)
                return lo, hi, True
        return super().shown_range(k)

    def set_range(self, k, lim):
        if self.st["plot"] == "cv" and (lim is None or lim[0] < lim[1]):
            if k == "x":
                if lim is not None:
                    self.sp_xmin.setValue(lim[0])
                    self.sp_xmax.setValue(lim[1])
                self.cb_xauto.setChecked(lim is None)
                return self.changed()
            self.sp_ymax.setValue(0.0)
        super().set_range(k, lim)

    def set_numbers(self, k, mode):
        """y-Zahlen der CV stehen wie bisher in `y_axis` (Auswahl des Tabs)."""
        if k == "y" and self.st["plot"] == "cv":
            return self.cmb_yaxis.setCurrentIndex(max(0, self.cmb_yaxis.findData(mode)))
        super().set_numbers(k, mode)

    def click_free(self):
        return self._pick is None

    # -- Abgleich -----------------------------------------------------------------------------------------
    def fill_table(self):
        super().fill_table()
        self.sync_soon()

    def show_file_ref(self):
        super().show_file_ref()
        self.sync_soon()

    def fill_couples(self):
        super().fill_couples()
        self.sync_soon()

    def _sync_ref_widgets(self):
        super()._sync_ref_widgets()
        self.sync_soon()

    @staticmethod
    def _show(widgets, on):
        for w in widgets:
            w.setVisible(on)

    def sync_topics(self):
        st, e = self.st, self.current_file()
        # gewählte Messung
        i, fmode = self.items_current, self.cmb_fref.currentData()
        if i >= 0:
            d = self.chips.sig[i]
            self.topics["item"].title = d["title"]
            self.sw_color.color = d["color"]
            self.sw_color.update()
            self._quiet(self.sw_vis, d["visible"])
        self._quiet(self.sw_flip, bool(e and e.get("flip")))
        self._show(self._own_int, fmode == "internal")
        self._show(self._own_man, fmode == "manual")
        self._quiet(self.sw_std, e is not None and e["uid"] in self.ref_uids())
        has = bool(e and e.get("structure"))
        self.b_struct.setText(self.lbl_fstruct.text() if has else T("choose"))
        self.b_struct.updateGeometry()
        self.b_struct_off.setVisible(has)
        self._show(self._struct, has)
        # Auswertung
        b = self.dock.buttons
        b["cycle"].setText(f"{T('cv_cycle')} {st['cycle']}")
        b["cycle"].updateGeometry()
        self._show(self._bl, st["baseline"])
        self.topics["baseline"].info = "" if st["baseline"] else T("off")
        n = len(st["couples"])
        self.topics["couples"].info = T("pan_none_yet") if not n else T("pan_couple_1") if n == 1 else T("pan_couples", n=n)
        self._sync_couples()
        mode = st["ref_mode"]
        self.sel_ref.set_items([(T("pan_ref_none"), "none")] + [
            (QTextDocumentFragment.fromHtml(core.unit_html(x["label"])).toPlainText(), x["uid"]) for x in st["files"]]
            + [(T("pan_ref_manual"), "manual")])
        self.sel_ref.show_data(st.get("ref_uid") if mode == "internal" else mode)
        self._show(self._ref_int, mode == "internal")
        self._show(self._ref_man, mode == "manual")
        self._ref_ok.setVisible(self.preset_electrode())
        self.b_pick.setText(T("cancel") if self.btn_ref_pick.isChecked() else T("pan_pick"))
        self.b_pick.updateGeometry()
        try:
            lab = self.reference_offset()[1]
            self.topics["ref"].info = T("pan_vs", ref="?" if lab == SAID.NO_ELECTRODE else self.ref_text(lab))   # kurz wie im SEC-Tab
        except Exception:                                    # unlesbare Referenzdatei
            self.topics["ref"].info = ""
        self.topics["diffusion"].info = "" if st["rs_area"] > 0 and st["rs_conc"] > 0 else T("pan_missing")
        self._show(self._coul, bool(self.cmb_n_couple.currentData()))
        self.topics["electrons"].info = "" if self.n_inputs() else T("pan_missing")
        miss = len(self.acs_missing()) if st["files"] else 0
        self.topics["setup"].info = T("pan_missing_n", n=miss) if miss else ""
        # Aussehen
        cv = st["plot"] == "cv"
        self.seg_stack.set_current(int(bool(st["stack"])), tell=False)
        self._show([self.seg_stack, self._dens, *self._cvt, self._bar[0], self._arrow], cv)
        self._mk.setVisible(cv and mode == "internal")
        self._show([self._bar[1]], cv and st["scale_bar"])
        self._gap.setVisible(cv and st["stack"])
        self._show(self._lab, cv and st["show_e12"])
        self._std.setVisible(cv and mode == "internal" and st["ref_marker"])
