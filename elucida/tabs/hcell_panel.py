"""H-Zelle mit der neuen Oberfläche: Messungen als Chips; „Zyklen“ stellt, was aufgetragen wird, samt der theoretischen
Kapazität jeder Messung und der Frage, was ihr Potential ist, je in einer Liste. Seite „Elektrolyse“ (`hcell_elys.py`): eigene
Chips, eigene Karte je Messung mit Blindkurve, Zeitfenster und Angaben zur Faraday-Ausbeute."""
from pathlib import Path

from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QDoubleSpinBox, QFileDialog

from elucida.app import panel as P
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.core.calc_common import sig
from elucida.formats import echem_any as ANY
from elucida.tabs.entry_panel import EntryPanelTab
from elucida.tabs import hcell as HC
from elucida.tabs.hcell import HCellTab
from elucida.tabs.panel_tab import PageFigure


class HCellPanel(EntryPanelTab, HCellTab):
    OPEN = "cycles"
    CARDS = ((("hcell_data", "hcell_eval"), "hand", "", None, "hand"),)
    DISPLAY_EXTRA = {**HCellTab.DISPLAY_EXTRA, "axes": {}, "show_ve": False, "show_ee": False, "show_fade": False}
    TOPIC_PAGES = {"elys": ("el",), "texts_el": ("el",), "axes": ("", "el"), "font": ("", "el"), "size": ("", "el")}

    def __init__(self, main, state):
        super().__init__(main, state)
        if self.el.entries and not self.st["entries"]:        # nur Elektrolysen: gleich ihre Seite
            self.go_page("el")

    # -- zwei Listen: Laden/Entladen und Elektrolyse -------------------------------------------------------
    def el_mode(self):
        return self._page == "el" or bool(self.el.entries) and not self.st["entries"]

    def is_empty(self):
        return not self.st["entries"] and not self.el.entries

    def item_rows(self):
        if not self.el_mode():
            return super().item_rows()
        out, cur = [], -1
        for i, e in enumerate(self.el.entries):
            t, on = core.unit_html(e["label"]), bool(e.get("visible", True))
            plain = QTextDocumentFragment.fromHtml(t).toPlainText()
            sub = ([T("el_with_blank")] if e.get("blank") else []) + ([] if on else [T("pan_hidden")])
            out.append({"title": t, "plain": plain, "tip": " · ".join([plain] + sub), "visible": on, "color": self.el.color_of(e)})
            cur = i if e["uid"] == self.pview["sel"] else cur
        return out, cur

    def chosen_el(self):
        i, es = self.items_current, self.el.entries
        return es[i] if self.el_mode() and 0 <= i < len(es) else None

    def chosen(self):
        return None if self.el_mode() else super().chosen()

    def pick_item(self, i):
        if not self.el_mode():
            return super().pick_item(i)
        es = self.el.entries
        same = 0 <= i < len(es) and es[i]["uid"] == self.pview["sel"] and self.pview["open"] == "item"
        self.pview["sel"] = es[i]["uid"] if 0 <= i < len(es) and not same else None
        self.sync_panel()
        self.show_topic("item" if self.pview["sel"] else None)

    def item_data(self, i):
        return self.el.entries[i] if self.el_mode() else super().item_data(i)

    def show_item(self, i, on):
        if not self.el_mode():
            return super().show_item(i, on)
        self.el.entries[i]["visible"] = bool(on)
        self.timer.start()

    def move_item(self, src, dst):
        if not self.el_mode():
            return super().move_item(src, dst)
        es = self.el.entries
        if 0 <= src < len(es) and 0 <= dst < len(es):
            es.insert(dst, es.pop(src))
            self.pview["sel"] = es[dst]["uid"] if self.pview["sel"] else None
            self.timer.start()
            self.sync_soon()

    def color_item(self, i, c):
        if not self.el_mode():
            return super().color_item(i, c)
        self.el.entries[i]["color"] = c
        self.timer.start()

    def remove_item(self, i):
        if not self.el_mode():
            return super().remove_item(i)
        if self.el.remove(self.el.entries[i]):
            self.pview["sel"] = None
            self.sync_soon()

    def _set_name(self, text):
        e = self.chosen_el()
        if e is None:
            return super()._set_name(text)
        e["label"] = text.strip() or Path(e["file"]).stem
        self.timer.start()

    def load_files(self, ps):
        """Neu geladen: die Seite zeigen, auf der die Messung steht."""
        had, n = {e["uid"] for e in self.el.entries}, len(self.st["entries"])
        super().load_files(ps)
        new = [e for e in self.el.entries if e["uid"] not in had]
        if new and len(self.st["entries"]) == n:
            self.go_page("el")
            self.pview["sel"] = new[0]["uid"]
            self.sync_panel()
            self.show_topic("item")                           # die Karte fragt, was für die Ausbeute fehlt
        elif len(self.st["entries"]) > n:
            self.go_page("")

    # -- Seite „Elektrolyse“ ------------------------------------------------------------------------------
    def own_pages(self):
        return {"el": self.el.group}

    def topic_has(self, key):
        return key == "item" or self._page != "" or self.F is not None or key == "cycles"

    def build_pages(self):
        a = self.el
        self.add_page_figure("el", PageFigure(a.canvas, lambda: a.fig, a.texts, a.axes, "el", {"x": "ax1.x", "y": "y"}))

    def _page_shown(self):
        super()._page_shown()
        self.refresh_summary()                                # Kennzahlen gehören zur gezeigten Seite

    def build_item(self, t):
        self.cyc_part, self.el_part = t.add(P.Topic()), t.add(P.Topic())
        super().build_item(self.cyc_part)
        self._el_item(self.el_part)

    def _el_number(self, t, text, key, unit, dec, hi, step=1.0, lo=0.0, tip=""):
        """Angabe zur Elektrolyse als `P.Entry`; leer = keine Angabe (kein Schlüssel im Zustand)."""
        none = lo - step
        sp = QDoubleSpinBox(self, decimals=dec, minimum=none, maximum=hi, singleStep=step, suffix=" " + unit if unit else "")
        sp.hide()
        sp.setSpecialValueText(T("pan_enter"))
        sp.setValue(none)

        def put(v):
            e = self.chosen_el()
            if e is not None:
                self.el.set_value(key, None if v <= none + 1e-9 or v < lo else int(v) if key == "z" else round(float(v), dec), e)
        sp.valueChanged.connect(put)
        ent = P.Entry(sp, T("pan_enter"))
        self._el_nums[key] = (sp, ent, none)
        return t.field(text, ent, tip=tip)

    def _el_item(self, t):
        self._el_nums, el = {}, self.el
        cur = self.chosen_el
        self.el_name = P.Line.on(lambda: (cur() or {}).get("label", ""), self._set_name)
        t.field(T("ov_name"), self.el_name)
        self.el_color, self.el_vis = P.Swatch(T("pan_color_tip")), P.Toggle(None, T("pan_visible"))
        self.el_color.clicked.connect(lambda: self.ask_color(self.items_current))
        self.el_vis.toggled.connect(lambda on: cur() is not None and self.show_item(self.items_current, on))
        t.field(T("ov_color"), self.el_color)
        t.field(T("pan_visible"), self.el_vis)
        self.b_blank, self.b_blank_off = P.TextButton("", "open"), P.IconButton("trash", T("el_blank_off"), danger=True)
        self.b_blank.clicked.connect(self.choose_blank)
        self.b_blank_off.clicked.connect(lambda: cur() is not None and el.drop_blank(cur()))
        t.field(T("el_blank"), self.b_blank, self.b_blank_off, tip=T("el_blank_tip"))
        self._el_number(t, T("el_from"), "t0", "s", 1, 1e7, 1.0, tip=T("el_window_tip"))
        self._el_number(t, T("el_to"), "t1", "s", 1, 1e7, 1.0, tip=T("el_window_tip"))
        self._el_number(t, T("el_E"), "E", "V", 3, 20.0, 0.01, -20.0, tip=T("el_E_tip"))
        t.head(T("el_yield"))
        self.el_prod = P.Line.on(lambda: (cur() or {}).get("product", ""),
                                 lambda s: cur() is not None and el.set_value("product", s.strip(), cur()), hint=T("el_product_ph"))
        t.field(T("el_product"), self.el_prod)
        self._el_number(t, T("el_n"), "n", "µmol", 3, 1e7, 1.0, tip=T("el_n_tip"))
        self._el_number(t, T("el_u_n"), "u_n", "µmol", 3, 1e6, 0.1, tip=T("el_u_tip"))
        self._el_number(t, T("el_z"), "z", "", 0, 100, 1.0, tip=T("el_z_tip"))
        self._el_number(t, T("el_n_sub"), "n_sub", "µmol", 3, 1e7, 1.0, tip=T("el_fmol_tip"))
        t.add(P.Note(self._el_result, css="color: palette(text); font-weight: 600;"))
        t.add(P.Note(lambda: "\n".join(el.notes_of(r)) if (r := el.result(cur())) else "", css=P.STYLE.NOTE_CSS))
        self.el_flip = P.Toggle(None, T("ec_flip"))
        self.el_flip.toggled.connect(lambda on: cur() is not None and el.set_value("flip", True if on else None, cur()))
        t.field(T("ec_flip"), self.el_flip, tip=T("ec_flip_tip"))
        t.add(P.Note(lambda: T(ANY.sign_of(r["meta"])[1]) if (r := el.result(cur())) else ""))
        off = P.TextButton(T("pan_remove_short"), "trash", tip=T("pan_remove"))
        off.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(off)

    def _el_result(self):
        r = self.el.result(self.chosen_el())
        if r is None or r["q"] is None:
            return ""
        out = [f"Q = {sig(r['q']['Q'], 4)} C"]
        if r["fe"]:
            out.append(f"{T('el_kpi_fe')} {self.el.percent(r['fe'])} %")
            if r["fe"]["F_per_mol"] is not None:
                out.append(f"{sig(r['fe']['F_per_mol'])} F\u00a0mol⁻¹")
        return " · ".join(x.replace(" ", "\u00a0") for x in out)

    def choose_blank(self):
        e = self.chosen_el()
        if e is None or not self.main.ensure_project():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("el_blank"), self.main.settings.value("last_dir", ""),
                                           T("ec_filter") + ";;" + T("flt_all"))
        if p:
            self.el.set_blank(e, p)

    def _sync_el(self):
        e, el = self.chosen_el(), self.el
        self.cyc_part.setVisible(not self.el_mode())
        self.el_part.setVisible(self.el_mode())
        self._quiet(self.sw_charge, el.st.get("charge", True))
        self.page_figs["el"].roles["x"] = "ax1.x" if len(el.fig.axes) > 1 else "x"      # Zeitachse unten, auch ohne Ladung
        if e is None:
            return
        d = self.chips.sig[self.items_current]
        self.topics["item"].title = d["title"]
        self.el_color.color = d["color"]
        self.el_color.update()
        self._quiet(self.el_vis, d["visible"])
        self._quiet(self.el_flip, bool(e.get("flip")))
        self.b_blank.setText(Path(e["blank"]).name if e.get("blank") else T("choose"))
        self.b_blank.setToolTip(Path(e["blank"]).name if e.get("blank") else T("el_blank_tip"))
        self.b_blank.updateGeometry()
        self.b_blank_off.setVisible(bool(e.get("blank")))
        r = el.result(e)
        auto = {} if r is None else {"t0": f"{r['t'][0]:g}", "t1": f"{r['t'][-1]:g}",
                                     "E": f"{r['E_V']:g}".replace("-", "−") if r["from_file"] else None}
        for key, (sp, ent, none) in self._el_nums.items():    # ohne eigenen Wert grau der Wert der Datei
            text = T("el_file_value", v=auto[key]) if auto.get(key) else T("pan_enter")
            for w in (sp, ent.spin):
                if w.specialValueText() != text:
                    w.setSpecialValueText(text)
            if ent.spin.hasFocus():
                continue
            sp.blockSignals(True)
            sp.setValue(e.get(key, none))
            sp.blockSignals(False)
            ent.pull()

    def curve_clicked(self, curve):
        if not self.el_mode():
            super().curve_clicked(curve)

    def curve_tools(self, c, i):
        out = super().curve_tools(c, i)
        e = next((e for e in self.listed() if e["uid"] == c.get("uid")), None)
        if e is not None and str(c.get("color")).lower() != str(self.entry_color(e)).lower():
            out.pop("color", None)                             # eine Messung allein: feste Farben je Größe, nicht die der Messung
        return out

    def point_acts(self, e, c, i):
        """Auslassen kennt die Auswertung für den ersten Zyklus und den letzten einer vorzeitig beendeten Messung."""
        r = next((r for r in self._results if r[0]["uid"] == e["uid"]), None)
        if r is None or self.st["view"] != "capacity" or not r[2]:
            return []
        n, rows = int(round(float(c["x"][i]))), r[2]
        sw = self.cb_skip if n == rows[0]["cycle"] else self.cb_skip_last if n == rows[-1]["cycle"] and self._early(e) else None
        if sw is None or self.table.currentRow() < 0 or self.listed()[self.table.currentRow()] is not e:
            return []
        out = n in HC.left_out(r[3])
        return [(T("cp_hc_in" if out else "cp_hc_out", n=n), "check" if out else "eyeoff", lambda: sw.setChecked(not out), sw.toolTip())]

    def replaced(self):
        return self.table, self.sp_qtheo

    def entry_color(self, e):
        return self.color_of(e)

    def item_info(self, e):
        r = next((r for r in self._results if r[0]["uid"] == e["uid"]), None)
        if r is None:
            return ""
        out = [f"{r[3]['n']} {T('hcell_col_n')}"]
        for key, name in (("retention", "hcell_kpi_ret"), ("ce_mean", "hcell_kpi_ce")):
            if r[3][key] is not None:
                out.append(f"{T(name)} {r[3][key]:.1f} %")
        return " · ".join(out)

    def item_head(self, t):
        super().item_head(t)
        self.add_switch(t, T("hcell_skip_long"), self.cb_skip)   # je Messung, gilt für beide Ansichten
        self.row_last = self.add_switch(t, T("hcell_skip_last_long"), self.cb_skip_last)
        self.only(self.row_last, lambda: self._early(self.selected())) if hasattr(self, "only") else None

    def _elys_topic(self):
        """Was für alle Elektrolysen gilt: Ladung im Bild, Bezug des Potentials, Bedingungen der Unterschrift."""
        t = self.topic("elys", T("el_setup"))
        self.sw_charge = P.Toggle(None, T("el_charge"))
        self.sw_charge.toggled.connect(lambda on: self.el.set_value("charge", None if on else False))
        t.field(T("el_charge"), self.sw_charge)
        for key, text in (("ref", "el_ref"), ("conc", "el_conc"), ("solvent", "el_solvent")):
            ed = P._chem_line()                               # Formeln tiefgestellt wie in der Bildunterschrift
            ed._setup(lambda key=key: self.el.st.get(key, ""), lambda s, key=key: self.el.set_value(key, s.strip()), P.WIDE_W, T(text + "_ph"))
            t.field(T(text), ed)
        self._add_dock("elys", "edit", T("el_setup"))

    def build_eval(self):
        self._elys_topic()
        t = self.topic("cycles", T("hcell_cycles"))
        self._add_dock("cycles", "cycle", T("hcell_cycles"))
        self.old = t.add(P.Topic())                           # Altstand: Hinweis und der Weg zur heutigen Regel
        self.old.add(P.Note(lambda: T("hcell_old_rule") if self.old_rule() else ""))
        b = P.TextButton(T("hcell_reeval"), "reset", soft=True, tip=self.btn_rule.toolTip())
        b.clicked.connect(self.re_evaluate)
        self.old.line(b)
        t.add(*self.at(P.Choice(self.cmb_view, [T("pan_capacity"), T("pan_potential")])))
        cap, pot = self.sides = t.add(P.Topic()), t.add(P.Topic())
        cap.field(T("unit"), *self.at(P.Select(self.cmb_unit, texts={"pct": T("pan_pct_theory"), "mAh": "mAh"})))
        self.add_switch(cap, T("hcell_show_ce"), self.cb_ce)
        self.row_eff = []
        for key in ("ve", "ee"):
            sw = P.Toggle(None, T("hcell_show_" + key))
            sw.toggled.connect(lambda on, key=key: self._set_show(key, on))
            self.row_eff.append((key, sw, cap.field(T("hcell_show_" + key), sw, tip=T(f"hcell_{key}_tip"))))
        cap.head(T("pan_q_theory")).setToolTip(T("hcell_qtheo_tip"))
        self.q_rows = cap.add(P.RowList(self._q_row, heads=[("name", T("col_meas"), True), ("q", "<i>Q</i><sub>theo</sub> (= 100 %)")]))
        self.q_rows.head.setToolTip(T("hcell_qtheo_tip"))
        cap.add(P.Note(lambda: T("pan_q_hint")))
        self.sel_meas = P.Select(None, P.WIDE_W)
        self.sel_meas.picked.connect(self._meas_picked)
        self.row_meas = pot.field(T("hcell_meas"), self.sel_meas)
        pot.field(T("hcell_cycles"), *self.at(P.Line.of(self.ed_cycles)), tip=self.ed_cycles.toolTip())
        pot.field(T("hcell_ref"), *self.at(P.Line.of(self.ed_ref)), tip=self.ed_ref.toolTip())
        t.head(T("hcell_volt")).setToolTip(T("hcell_volt_tip"))
        self.v_rows = t.add(P.RowList(self._v_row, heads=[("name", T("col_meas"), True), ("sel", T("col_pot"))]))
        t.add(P.Note(self._volt_note))
        t.head(T("hcell_fade")).setToolTip(T("hcell_fade_tip"))
        self.seg_fade = t.add(P.Segment([T("off"), T("hcell_fade_lin"), T("hcell_fade_exp")]))
        self.seg_fade.changed.connect(lambda i: self._set_fade("fade", ("", "lin", "exp")[i]))
        P.name_fields(T("hcell_fade"), [self.seg_fade])
        self.fade_rows = t.add(P.Topic())
        self.sel_fade = P.Select(None, P.WIDE_W)
        self.sel_fade.set_items([(T("hcell_fade_last"), "last"), (T("hcell_fade_all"), "all")])
        self.sel_fade.picked.connect(lambda v: self._set_fade("fade_last", 0 if v == "all" else 5))
        self.fade_rows.field(T("hcell_cycles"), self.sel_fade)
        self.num_fade = P.Number(0, 3, 9999, 1, 92, T("hcell_fade_n_tip"))
        self.num_fade.edited.connect(lambda v: self._set_fade("fade_last", int(v)))
        self.row_fade_n = self.fade_rows.field(T("hcell_fade_n"), self.num_fade, tip=T("hcell_fade_n_tip"))
        self.sw_fade = P.Toggle(None, T("hcell_fade_show"))
        self.sw_fade.toggled.connect(lambda on: self._set_fade("show_fade", bool(on)))
        self.row_fade_show = self.fade_rows.field(T("hcell_fade_show"), self.sw_fade)
        self.fade_rows.add(P.Note(self._fade_note, css="color: palette(text);"))
        super().build_eval()

    def _v_row(self, i):
        name, sel = P.label("", "text"), P.Select(None, P.WIDE_W)
        name.setTextFormat(P.Qt.RichText)
        sel.set_items([(T("choose"), None), (T("hcell_volt_cell"), "cell"), (T("hcell_volt_reference"), "reference")])
        w = P.row(name, None, sel)
        w.name, w.sel, w.uid = name, sel, None
        sel.picked.connect(lambda v: self._set_volt(w.uid, v))
        return w

    def _set_volt(self, uid, v):
        e = next((e for e in self.st["entries"] if e["uid"] == uid), None)
        if e is None or e.get("volt") == v:
            return
        if v is None:
            e.pop("volt", None)
        else:
            e["volt"] = v
        self.timer.start()

    def _set_show(self, key, on):
        self.st["show_" + key] = bool(on)
        self.timer.start()

    def _set_fade(self, key, v):
        if self.st.get(key) != v:
            self.st[key] = v
            self.timer.start()
            self.sync_soon()

    def _fade_note(self):
        """Ergebnis je Messung oder der Grund, warum es keins gibt."""
        out, es = [], [r[0] for r in self._results]
        for e in es:
            f = self._fade.get(e["uid"])
            if f is None:
                continue
            name = QTextDocumentFragment.fromHtml(core.unit_html(e["label"])).toPlainText()
            if f["why"]:
                out.append(T("hcell_fade_" + f["why"], name=name, n=len(f["cycles"])))
                continue
            r2 = lambda x: f" (R² {core.r2_text(x['r2'])})" if x["r2"] is not None else ""       # noqa: E731
            vals = [T("hcell_fade_per_" + k, v=HC.loss_text(f[k])) + r2(f[k]) for k in ("cycle", "day") if f[k]]
            out.append("\n".join(([name] if len(es) > 1 else []) + vals + [f"{T('hcell_cycles')} {HC.span_text(f['cycles'])}"]))
        return "\n".join(out)

    def _volt_note(self):
        es = [e for e in self.st["entries"] if e.get("visible", True)]
        if any(e.get("volt") is None for e in es):
            return T("hcell_volt_ask")
        out = []
        for e in es:
            s = (self._eff.get(e["uid"]) or {}).get("sum")
            if s is None:
                continue
            vals = [f"{T('hcell_show_' + k)} {s[k]['mean']:.1f} %" for k in ("ve", "ee") if s[k]] if s["voltage"] == "cell" else \
                [T("hcell_gap_value", v=f"{s['gap']['mean']:.3f}")] if s["gap"] else []
            if vals:
                out.append((f"{QTextDocumentFragment.fromHtml(core.unit_html(e['label'])).toPlainText()}: " if len(es) > 1 else "")
                           + " · ".join(vals))
        return "\n".join(out)

    def look_axis(self, k, t):
        if k == "y":                                          # zweite Skala rechts: Coulomb-Effizienz
            self.sp_ce = P.Number(1, 0, 1000, 5, 92, T("pan_ce_max_tip"), trim=True)
            self.sp_ce.setSpecialValueText(T("auto"))
            P.STYLE.SpecialReset(self.sp_ce)
            self.sp_ce.edited.connect(self._set_ce_max)
            self.row_ce = t.field(T("pan_ce_max"), self.sp_ce, unit="%")

    def second_axis_clicked(self):
        self.open_row("y")                                    # Coulomb-Effizienz steht bei der y-Achse
        self.reveal(self.row_ce)

    def _set_ce_max(self, v):
        self.st["ce_max"] = float(v)
        self.timer.start()

    def _q_row(self, i):
        name, q = P.NameLabel(), P.Number(3, 0, 1e5, 0.01, P.WIDE_W, T("hcell_qtheo_tip"), trim=True)
        q.setSpecialValueText("–")
        q.set_unit("mAh")
        w = P.row(name, None, q)
        w.name, w.q, w.uid = name, q, None
        q.edited.connect(lambda v: self._set_q(w.uid, v))
        return w

    def _set_q(self, uid, v):
        e = next((e for e in self.st["entries"] if e["uid"] == uid), None)
        if e is None:
            return
        e["q_theo"] = float(v)                                # leer (0) = wieder der Wert aus der Datei
        self.select_changed()
        self.timer.start()

    def _meas_picked(self, uid):
        i = next((i for i, e in enumerate(self.st["entries"]) if e["uid"] == uid), -1)
        if i >= 0:
            self.table.setCurrentCell(i, self.LABEL_COL)

    def sync_topics(self):
        super().sync_topics()
        es, cap = self.st["entries"], self.st["view"] == "capacity"
        for side, on in zip((*self.sides, self.old), (cap, not cap, self.old_rule())):
            side.setVisible(on)
        for w, e in zip(self.q_rows.set_count(len(es), [e["uid"] for e in es]), es):
            w.uid = e["uid"]
            w.name.setText(core.si_units(e["label"]))
            w.name.setToolTip(e["label"])
            own = (e.get("q_theo") or 0) > 0
            try:
                v = e["q_theo"] if own else self.data(e)["meta"].get("capacity_mAh") or 0.0
            except (OSError, ValueError):
                v = e.get("q_theo") or 0.0
            if not w.q.hasFocus():
                w.q.set_value(v, own)
        for w, e in zip(self.v_rows.set_count(len(es), [e["uid"] for e in es]), es):
            w.uid = e["uid"]
            w.name.setText(core.si_units(e["label"]))
            w.name.setToolTip(e["label"])
            w.sel.setAccessibleName(f"{T('hcell_volt')}: {e['label']}")
            w.sel.show_data(e.get("volt"))
        cell = any(x["sum"]["voltage"] == "cell" for x in self._eff.values())
        for key, sw, row in self.row_eff:
            row.setVisible(cap and cell)
            self._quiet(sw, bool(self.st.get("show_" + key)))
        fade, last = self.st.get("fade") or "", self.st.get("fade_last", 5)
        self.seg_fade.set_current(("", "lin", "exp").index(fade) if fade in ("lin", "exp") else 0, tell=False)
        self.fade_rows.setVisible(bool(fade))
        self.sel_fade.show_data("last" if last else "all")
        self.row_fade_n.setVisible(bool(last))
        if last and not self.num_fade.hasFocus():
            self.num_fade.set_value(last)
        self.row_fade_show.setVisible(cap)
        self._quiet(self.sw_fade, bool(self.st.get("show_fade")))
        self._sync_el()
        self.row_ce.setVisible(cap and self._page != "el" and (self.st["show_ce"] or cell and any(self.st.get("show_" + k) for k in ("ve", "ee"))))
        if not self.sp_ce.hasFocus():
            self.sp_ce.set_value(self.st.get("ce_max") or 0.0)
        self.sel_meas.set_items([(core.si_units(e["label"]), e["uid"]) for e in es])
        foc = self.focus()
        self.sel_meas.show_data(foc[0]["uid"] if foc else self.st["current"])
        self.row_meas.setVisible(len(es) > 1)

    def can_range(self, k):
        return k == "y" or self.st["view"] == "capacity"      # Potential: Zeitachse mit Brüchen
