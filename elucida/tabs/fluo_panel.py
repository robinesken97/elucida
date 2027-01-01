"""Fluoreszenz-Tab in der neuen Oberfläche. Jede Datei ist ein Chip, ihre Karte nennt auch, was sie ergibt (λabs, λem, Stokes);
die Seiten „Abklingkurve“ (Fit, Achsen, Texte dieses Bilds) und „Kennwerte“ (Φ, ε, τ) haben eigene Themen. Rechnung,
Zustand, Abbildung und Export kommen unverändert aus `FluoTab`."""
from matplotlib.transforms import Bbox

from elucida.app import panel as P
from elucida.app import removal as RM
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.tabs.base import INNER_FILTER_A, FluoTab, fmt_stokes
from elucida.tabs.energy_panel import second_axis_row, sync_second_axis
from elucida.tabs.file_panel import put_number
from elucida.tabs.fluo_phi_panel import PhiTopics
from elucida.tabs.hand_panel import Slot, SlotPanelTab
from elucida.tabs.panel_tab import PageFigure


BAND_NM = 20                                                # Suchbereich um die angeklickte Stelle, je Seite


class FluoPanel(PhiTopics, SlotPanelTab, FluoTab):
    MORE = ("qy", "size")                                    # Quantenausbeute: unter „⋯“, bis ihre Seite Daten hat
    SLOTS = (Slot("abs", "fl_abs", ("abs_file",), "c_abs", ""),
             Slot("em", "fl_em", ("em_file",), "c_em", ""),
             Slot("exc", "fluo_tau_exc", ("exc_file",), "c_exc", ""),
             Slot("esd", "fl_esd", ("esd_file",), None, ""),
             Slot("decay", "fluo_tau_decay", ("decay_file", "irf_file"), None, "decay"))
    LOOK = SlotPanelTab.LOOK + ("images",)
    TOPIC_PAGES = {"fit": ("decay",), "props": ("props",), "texts_decay": ("decay",), "axes": ("", "decay", "qy"),
                   "font": ("", "decay", "qy"), "size": ("", "decay", "qy"), "qy": ("qy",), "texts_qy": ("qy",)}

    # -- Dateien ------------------------------------------------------------------------------------------
    def prepare(self):
        super().prepare()
        self._label = {"abs": self.w_abs[0], "em": self.w_em[0], "exc": self.w_exc[0], "esd": self.lbl_esd,
                       "decay": self.tau.lbl_decay}
        self._sample = {"abs": self.w_abs[1], "em": self.w_em[1], "exc": self.w_exc[1]}
        self._swatch = dict(zip(("abs", "em", "exc"), next(
            c for _g, _t, rows in self.auto_cards for _l, xs in rows
            for c in [[x for x in xs if x.property("color") is not None]] if len(c) == 3)))

    def slot_pick(self, key):
        self.buttons_of(self._label[key])[0].click()

    def slot_clear(self, key):
        if key != "decay" or not self.st.get("irf_file"):
            return self.remove_data(key + "_file")
        ps = [self.st[k] for k in ("decay_file", "irf_file") if self.st.get(k)]      # Lampenprofil gehört zur Messung: ein Schritt
        return RM.remove(self, ps, lambda: [self.remove_data(k) for k in ("decay_file", "irf_file")], T("fluo_tau_decay"))

    def slot_swatch(self, key):
        return self._swatch[key]

    def slot_warn(self, key):
        lb = {"em": self.lbl_info, "decay": self.tau.lbl_info}.get(key)
        return lb.text() if lb is not None and lb.styleSheet() == STYLE.WARN_CSS else ""

    def _nm(self, key):
        v = (self.info or {}).get(key)
        return f"{core.fmt_lam(v)} nm" if v else ""

    def slot_rows(self, key, t):
        self.file_row(t, T("pan_file"), self._label[key], off=False)
        if key in self._sample:
            cmb = self._sample[key]
            self.only(self.choice(t, T("pan_sample"), cmb), lambda: cmb.count() > 1)   # eine Probe: nichts zu wählen
            self.color_row(t, key)
        if key == "abs":
            self.span(t, T("pan_band"), self.sp_alo, self.sp_ahi, "nm", T("pan_band_tip"))
            self.entry(t, "ε", self.ed_eps, "M⁻¹ cm⁻¹")
            self._value(t, "λ_abs", lambda: self._nm("lam_abs"))
        elif key == "em":
            self.entry(t, T("fl_ex"), self.sp_ex)
            ok = P.TextButton(T("fl_ex_ok"), "check", soft=True, tip=T("ec_ref_ok_tip"))
            ok.clicked.connect(lambda: self.confirm_ex())
            self.only(t.line(ok), lambda: self.ex_note() == T("fl_ex_preset"))
            self._em_row(t)
            self.add_switch(t, T("pan_scatter"), self.cb_mask, T("fl_mask_long"))
            self.only(t.head(T("pan_from_file")), lambda: bool(self._nm("lam_em")))
            self._value(t, "λ_em", lambda: self._nm("lam_em"))
            self._value(t, T("pan_stokes"), self._stokes)
            self.only(self.add_switch(t, T("pan_stokes_show"), self.cb_stokes), lambda: bool(self._stokes()))
            self._value(t, T("pan_a_ex"), self._a_ex)
            t.add(P.Note(lambda: T("fl_inner_filter", lim=INNER_FILTER_A) if self.slot_warn("em") else "", css=STYLE.WARN_CSS))
        elif key == "exc":
            self.entry(t, T("fluo_tau_exc_det"), self.sp_exc_det)
        elif key == "esd":
            sp, cmb = self.esd_widgets
            self.number(t, T("ov_shift"), sp)
            self.choice(t, T("pan_unit"), cmb)
        elif key == "decay":
            a = self.tau
            self.file_row(t, T("fluo_tau_irf"), a.lbl_irf)
            self.choice(t, T("fluo_tau_unit"), a.cmb_unit)
            t.head(T("pan_conditions"))
            self.entry(t, T("fluo_tau_ex"), a.sp_ex)
            self.entry(t, T("fluo_tau_em"), a.sp_em)
            t.add(P.Note(a.lbl_info))

    def _em_row(self, t):
        """Emissionsbereich (`em_window`): grau = ganzes Spektrum, eine Eingabe legt ihn fest."""
        em = [P.Number(decimals=0, lo=100, hi=3500, step=5, width=70, tip=T("fl_em_window_tip")) for _ in "ab"]

        def edited(_v):
            for sp, n in zip((self.sp_elo, self.sp_ehi), em):
                sp.setValue(n.value())
            self.cb_em_auto.setChecked(False)
            self.sync_soon()

        def pull(*_):
            own = not self.cb_em_auto.isChecked()
            x = next((c["x"] for c in (self.F.curves if self.F is not None else ()) if c.get("uid") == "em"), None)
            whole = (x.min(), x.max()) if x is not None and not own else (self.sp_elo.value(), self.sp_ehi.value())
            for n, v in zip(em, whole):
                put_number(n, float(v), own)
        for n in em:
            n.edited.connect(edited)
        em[0].pull, em[0].hi_field = pull, em[1]
        t.field(T("pan_band"), em[0], "–", em[1], unit="nm", tip=T("fl_em_window_tip"))
        b = P.TextButton(T("pan_auto_again"), "reset", tip=T("fl_em_window_tip"))
        b.clicked.connect(lambda: self.cb_em_auto.setChecked(True))
        b.clicked.connect(self.sync_soon)
        self.only(t.line(b), lambda: not self.cb_em_auto.isChecked())
        for w in (self.sp_elo, self.sp_ehi, self.cb_em_auto):
            self.mirrors[w] = em[0]
            self.auto_rows.setdefault(w, None)
            self._places.append((w, self._topic))

    def _stokes(self):
        i = self.info or {}
        return f"{fmt_stokes(i['stokes_cm'])} cm⁻¹" if i.get("stokes_cm") is not None else ""

    def _a_ex(self):
        a = (self.info or {}).get("a_ex")
        return f"{a:.3f}" if a is not None else ""

    def point_acts(self, key, c, i):
        """Bande an dieser Stelle auswerten: der Suchbereich von λ_abs bzw. λ_em (er legt auch das Maximum 1 fest)."""
        x = round(float(c["x"][i]))
        a, b = x - BAND_NM, x + BAND_NM
        if key not in ("abs", "em"):
            return []

        def search(sps):
            for sp, v in zip(sps, (a, b)):
                sp.setValue(v)
            if key == "em":
                self.cb_em_auto.setChecked(False)
            self.sync_soon()
        out = [(T("cp_fl_max", a=a, b=b), "target", lambda: search((self.sp_alo, self.sp_ahi) if key == "abs" else (self.sp_elo, self.sp_ehi)),
                T("cp_fl_max_tip"))]
        if key == "em" and not self.cb_em_auto.isChecked():
            out.append((T("cp_fl_whole"), "reset", lambda: (self.cb_em_auto.setChecked(True), self.sync_soon())))
        return out

    # -- Seiten -------------------------------------------------------------------------------------------
    def own_pages(self):
        return {"decay": self.tau.stack.parentWidget(), "props": self.tau.tbl_props.parentWidget(), "qy": self.qy_page}

    def is_empty(self):
        return not self.filled() and not self.qy.has() and self._page != "qy"

    def topic_has(self, key):
        """Ohne Spektrum steht auf der Abbildung die Anleitung: dort gibt es nichts einzustellen."""
        return key == "item" or self._page != "" or self.F is not None

    def build_eval(self):
        a = self.tau
        t = self.topic("fit", T("pan_fit"))
        self.segment(t, a.cmb_n, {1: T("pan_exp_1"), 2: T("pan_exp_2")})
        self.only(self.number(t, T("pan_fit_from"), a.sp_start), lambda: not self.st.get("irf_file"))
        self.choice(t, T("fluo_counts"), a.cmb_counts)
        for i in (0, 1):
            self._value(t, f"τ_{i + 1}", lambda i=i: self._tau(i))
        self._value(t, "χ²_red", lambda: self._fit_value("chi2_red"))
        t.add(P.Note(lambda: a.fit_note() if a.res is not None else a.err or ""))
        self._add_dock("fit", "chart", T("pan_fit"))
        t = self.topic("props", T("pan_props"))
        self.entry(t, T("pan_phi"), a.ed_phi)
        t.field("ε", P.Entry(self.ed_eps, T("pan_enter"), unit="M⁻¹ cm⁻¹"), tip=self.ed_eps.toolTip())   # Karte „Absorption“ stellt dasselbe
        self.only(self.choice(t, T("fluo_tau_avg"), a.cmb_avg), lambda: self.st.get("tau_n") == 2)
        self._add_dock("props", "edit", T("pan_props"))
        self.build_qy()

    def _tau(self, i):
        r = self.tau.res
        if r is None or i >= len(r["tau"]):
            return ""
        us = self.tau.us()
        return f"{self.tau.fmt_tau(r['tau'][i], us)} {self.tau.tau_unit()}"

    def _fit_value(self, key):
        r = self.tau.res
        return f"{r[key]:.2f}" if r is not None and r.get(key) is not None else ""

    def build_pages(self):
        a = self.tau
        self.add_page_figure("decay", PageFigure(
            a.canvas, lambda: a.fig, a.texts, lambda: (a.fig.axes[1], a.fig.axes[0]) if len(a.fig.axes) > 1 else None, "decay",
            {"x": "ax1.x", "y": "y"}, ticks="x"))
        self.build_qy_page()

    def sync_topics(self):
        super().sync_topics()
        self.sync_qy()
        sync_second_axis(self)

    # -- Bild ---------------------------------------------------------------------------------------------
    def build_look(self):
        st, sizes = self.st, {k: sp for k, (sp, _key) in self._size_spins.items()}
        t = self.topic("images", T("fl_images"))
        self.file_row(t, T("structure"), self.lbl_struct)
        self.only(self.number(t, T("pan_struct_w"), sizes["image_struktur"], T("img_size")), lambda: st.get("structure"))
        t.group(T("grp_photos"))
        for key, lb, cmb in (("photo_day", self.lbl_day, self.cmb_bg_day), ("photo_uv", self.lbl_uv, self.cmb_bg_uv)):
            self.file_row(t, T("fl_" + key), lb)
            self.only(self.choice(t, T("bg_method"), cmb), lambda key=key: st.get(key))
        self.only(self.number(t, T("pan_photo_size"), sizes["image_fotos"], T("img_size")),
                  lambda: st.get("photo_day") or st.get("photo_uv"))
        self._add_dock("images", "image", T("fl_images"))

    def look_axis(self, k, t):
        if k == "x":
            second_axis_row(self, t)

    # Obergrenze der y-Achse: hier beginnt der Tab mit einem Wert (1.2), der als automatisch gilt
    def shown_range(self, k):
        lo, hi, own = super().shown_range(k)
        return lo, hi, own and (k == "x" or bool(self.axes_own().get("y")) or self.st["ymax"] not in (0, self.DEFAULT_STATE["ymax"]))

    def set_range(self, k, lim):
        super().set_range(k, lim)
        if lim is None and k == "y" and self.sp_ymax.value() == 0:
            self.sp_ymax.setValue(self.DEFAULT_STATE["ymax"])
            self.changed()

    def element_field(self, key):
        return {"image_struktur": self.lbl_struct,
                "image_fotos": self.lbl_day if self.st.get("photo_day") else self.lbl_uv}.get(key)

    def _mark_box(self):
        """Karte der Absorption offen: Rahmen um die Bande, auf die normiert wird."""
        s = self.chosen()
        if self.pview["open"] == "item" and s is not None and s.key == "abs" and self._page == "":
            ax = self.F.ax
            x0, x1 = (ax.transData.transform((v, 0))[0] for v in (self.st["alo"], self.st["ahi"]))
            box = ax.bbox
            x0, x1 = max(x0, box.x0), min(x1, box.x1)
            return Bbox.from_extents(x0, box.y0, x1, box.y1) if x1 > x0 else None
        return super()._mark_box()
