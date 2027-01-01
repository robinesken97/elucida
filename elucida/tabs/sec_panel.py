"""SEC-Tab mit der neuen Oberfläche: die Spektrenserie und die Potential-Datei sind je ein Chip. Rechnung, Zustand,
Abbildung, Export und SI kommen unverändert aus `SECTab`."""
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QWidget

from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app.i18n import T
from elucida.tabs import base as TABS
from elucida.tabs import cv as CV
from elucida.tabs import stated as SAID
from elucida.tabs.auto_panel import ColorField
from elucida.tabs.file_panel import FilePanelTab, put_number, row_keys
from elucida.tabs.sec import MID_COLORS, SECTab, number_parts, numbers

MODES = ("spectra", "trace", "heatmap")
VALUE_W, ICON_W, NAME_W = 88, 28, 170                        # Spalten der Listen: Nummer bzw. Potential, Papierkorb, Name


class SECPanel(FilePanelTab, SECTab):
    OPEN = "view"
    KINDS = ("spectra", "potential")
    FILE_FIELDS = {"spectra": "spec_files", "potential": "dta"}
    LOOK = FilePanelTab.LOOK + ("view", "which")
    SKIP = ("curves",)                                       # Farben und Linienbreite stehen bei den Spektren
    GONE = {"cmb_hm_value": "cb_diff"}                       # A/ΔA der Heatmap: derselbe Schalter in jeder Ansicht

    @property
    def DROP(self):
        return (T("choose"), T("remove"))

    def __init__(self, main, state):
        super().__init__(main, state)
        for k in ("start", "mid", "end"):                     # stehen bei ihren Spektren, nicht noch einmal im SI-Text
            self.grp_caption.layout().setRowVisible(self.ed_cap[k], False)

    # -- Dateien --------------------------------------------------------------------------------------
    def files(self):
        st, out = self.st, []
        if st["spec_files"]:
            n = [Path(p).name for p in st["spec_files"]]
            out.append(("spectra", T("sec_n_spectra", n=len(n)), "\n".join(n[:1] + (["…"] if len(n) > 2 else []) + n[1:][-1:])))
        if st.get("dta"):
            p = Path(st["dta"])
            out.append(("potential", p.name, T("sec_potential") + ("" if p.exists() else "\n" + T("pan_unreadable"))))
        return out

    def add_files(self):
        """Spektren und Potential-Datei in einer Auswahl; die Art steht in der Endung."""
        ps = self.pick_files(T("sec_data"), f"{T('sec_flt')}, Gamry (*.txt *.TXT *.DTA *.dta);;{T('flt_all')}")
        dta = [p for p in ps if Path(p).suffix.lower() == ".dta"]
        spec = [p for p in ps if p not in dta]
        if len(dta) > 1:
            return self.main.error(T("pan_sec_one_dta"))
        had = bool(self.st["spec_files"])
        if spec:
            self.load_spectra(spec)
        if dta:
            self._set("dta", self.main.import_file(dta[0], PRJ.data_sub(self.STATE_KEY)))
        if spec and had:                                      # eine Serie je Tab: die neue ersetzt die alte
            self.tell(T("pan_sec_replaced"), links=[(T("act_undo"), self.main.undo)])

    def file_texts(self, key):
        return T(f"pan_sec_other_{key}"), T(f"pan_sec_remove_{key}")

    def change_file(self, key):
        self.choose_spectra() if key == "spectra" else self.choose_dta()

    def drop_file(self, key):
        return self.remove_data("spectra" if key == "spectra" else "dta")

    def item_spectra(self, t):
        t.add(P.Note(self.series_note))
        self._no_dta = t.field(T("pan_sec_dta"), self.push(T("choose"), "open", self.choose_dta))
        self._map = t.field(T("pan_sec_map"), *self.at(P.Select(self.cmb_map)))
        self._map_step = [t.field(T("sec_map_start"), self.entry(self.sp_map_start), tip=T("sec_map_start_tip")),
                          t.field(T("sec_map_step"), self.entry(self.sp_map_step, T("pan_enter")), tip=T("sec_map_step_tip"))]
        t.add(self.moved(self.ed_map))
        self._map_ok = self.add_switch(t, T("sec_map_ok"), self.cb_map_ok)
        t.add(P.Note(self.map_note))

    def item_potential(self, t):
        self._offset = t.field(T("sec_offset"), self.entry(self.sp_offset_s), tip=T("sec_offset_tip"))
        t.add(P.Note(lambda: T("pan_sec_map_there") if self.is_merged_series() else T("pan_sec_clock")))

    def series_note(self):
        """Erste und letzte Datei, Messgröße."""
        n = [Path(p).name for p in self.st["spec_files"]]
        if not n:
            return ""
        names = n[0] if len(n) == 1 else f"{n[0]} – {n[-1]}"
        return names + (f" · {T('sec_q_' + self.st['quantity'])}" if self.is_merged_series() else "")

    def map_note(self):
        """Was der Zuordnung noch fehlt (dieselben Sätze wie auf der Ergebnisseite)."""
        if not self.is_merged_series() or self.st["map_mode"] == "none":
            return T("pan_sec_no_time") if self.is_merged_series() else ""
        return "\n".join(getattr(self, "map_notes", ())) if self.st["map_ok"] else T("sec_map_ok_tip")

    # -- Ansicht, Spektren, Banden, Referenz ------------------------------------------------------------
    def build_eval(self):
        t = self.topic("view", T("sec_mode"))
        self.seg_mode = t.add(P.Segment([T("pan_sec_" + m) for m in MODES]))
        self.seg_mode.changed.connect(lambda i: self.cmb_mode.setCurrentIndex(self.cmb_mode.findData(MODES[i])))
        self.stands_for(self.seg_mode, self.cmb_mode)
        self.add_switch(t, T("pan_sec_diff"), self.cb_diff)
        self.add_switch(t, T("pan_sec_zero"), self.cb_baseline, T("sec_baseline_long"))
        self._heat_rows = [t.field(T("sec_hm_cmap"), *self.at(P.Select(self.cmb_hm_cmap)), tip=T("sec_hm_cmap_tip")),
                           t.field(T("sec_hm_cmax"), *self.at(P.Stepper(self.sp_hm_cmax, start=lambda: 0.5)),
                                   tip=T("sec_hm_cmax_tip"))]
        self._add_dock("view", "chart", T("sec_mode"))

        t = self.topic("which", T("pan_sec_which"))
        self._range = t.field(T("sec_range"), P.Stepper(self.sp_first, ends=False), "–", P.Stepper(self.sp_last, ends=False))
        self.row_first = self._species("start", self.sp_first, "col_start")
        self.list_mid = P.RowList(self._mid_row)
        self.row_last = self._species("end", self.sp_last, "col_end")
        t.add(P.Heads(lambda: [self.row_first, *self.list_mid.rows, self.row_last], [("ed", T("ov_name")), ("value", T("col_spec"))]))
        for w in (self.row_first, self.list_mid, self.row_last):
            t.add(w)
        self.stands_for(self.list_mid, self.ed_mid)
        self.b_mid = self.push(T("pan_sec_mid_add"), "add", self.add_mid, T("pan_sec_mid_add_tip"))
        self._mid_add = t.line(self.b_mid)
        self.note_mid = t.add(P.Note(self.mid_note))
        t.group(T("grp_show"))
        self._mark = self.add_switch(t, T("pan_sec_mark_on"), self.cb_highlight, T("sec_highlight_long"))
        self._grad = self.add_switch(t, T("sec_gradient"), self.cb_gradient)
        c = self.tf_card
        self._line = [t.field(T("pan_line_w"), *self.at(P.Stepper(c.sp_line)), tip=c.sp_line.toolTip())] if c.sp_line is not None else []
        self._add_dock("which", "curve", T("pan_sec_which"))

        t = self.topic("bands", T("pan_sec_bands"))
        self.list_band = t.add(P.RowList(self._band_row))
        self.stands_for(self.list_band, self.ed_bands, self.ed_trace)
        self.b_band_pick = self.push(T("pan_sec_band_pick"), "target", self.toggle_band_pick, soft=True)
        self.b_band_add = self.push(T("pan_sec_band_add"), "add", self.new_band)
        self.b_band_take = self.push(T("pan_sec_band_take"), "add", self.take_bands)
        t.line(self.b_band_pick, self.b_band_add)
        self._take = t.line(self.b_band_take)
        t.add(P.Note(self.band_note))
        self._fit = self.add_switch(t, T("sec_fit_long"), self.cb_fit)
        self._add_dock("bands", "baseline", T("pan_sec_bands"), T("pan_sec_bands_tip"))

        t = self.topic("ref", T("pan_ref"))
        self.st_shift = self.entry(self.sp_shift)
        self._ref = [self.add_switch(t, T("pan_sec_from_cv"), self.cb_from_cv), t.field(T("sec_shift"), self.st_shift)]
        self._electrode = t.field(T("pan_electrode"), *self.at(P.Line.of(self.ed_electrode)), tip=T("ec_ref_tip"))
        self._ref_ok = t.line(self.push(T("ec_ref_ok", ref=SAID.OLD_ELECTRODE), "check", self.confirm_electrode, T("ec_ref_ok_tip"), soft=True))
        t.add(P.Note(lambda: getattr(self, "ref_note", "") if self.has_potentials() else T("pan_sec_ref_none")))
        self._ref_dta = t.line(self.push(T("pan_sec_dta_add"), "open", self.choose_dta))
        self._add_dock("ref", "target", T("pan_ref"))

    def has_potentials(self):
        try:
            return self.series()[1] is not None
        except Exception:                                     # unlesbare Datei: der Hinweis steht unter der Abbildung
            return False

    def current_series(self):
        """(gezeigte Indizes, Potentiale auf der gezeigten Achse oder None); leer, wenn nichts lesbar ist."""
        try:
            sp, E = self.series()
        except Exception:                                     # unlesbare Datei: der Hinweis steht unter der Abbildung
            return [], None
        return self.selection(len(sp)) if sp else [], None if E is None else E - self.e_offset()[0]

    # -- Spektren: Anfang, Zwischenstufen, Ende -------------------------------------------------------
    def _species(self, key, sp, role):
        """Zeile für das erste bzw. letzte Spektrum: Farbe, Name der Spezies, Nummer."""
        sw, name, no = ColorField(self.tf_card.role_btns[role][0]), P.Line.of(self.ed_cap[key]), P.Stepper(sp, VALUE_W, ends=False)
        self.at(sw, no)
        name.setToolTip(T("pan_sec_name_tip"))
        no.spin.setPrefix(T("pan_sec_no") + " ")
        no.spin.setToolTip(T(f"pan_sec_{'first' if key == 'start' else 'last'}_tip"))
        return self._species_row(sw, name, no, None)

    def _species_row(self, sw, name, value, off):
        lab = P.label("", "text")
        gap = off or QWidget()
        gap.setFixedWidth(ICON_W)
        w = P.row(sw, name, lab, None, value, gap)
        name.setFixedWidth(NAME_W)
        w.sw, w.ed, w.lab, w.value = sw, name, lab, value
        return w

    def _mid_row(self, k):
        name = P._chem_line()
        name._setup(lambda: (self.mids()[1] + [""] * (k + 1))[k], lambda t: self.name_mid(k, t), NAME_W, T("pan_sec_mid"))
        name.setToolTip(T("pan_sec_name_tip"))
        v = P.Number(decimals=3, lo=-1e4, hi=1e4, step=0.01, width=VALUE_W, tip=T("pan_sec_mid_e"), trim=True)
        v.edited.connect(lambda x: self.move_mid(k, x))
        off = P.IconButton("trash", T("pan_sec_mid_off"), danger=True)
        off.clicked.connect(lambda: self.drop_mid(k))
        return self._species_row(P.Swatch(T("pan_sec_mid_color")), name, v, off)

    def _mid_kind(self):
        """Lesart der Zwischenstufen (`numbers`): Potentiale oder Nummern der Spektren."""
        return "no" if self.current_series()[1] is None else "E"

    def mids(self):
        """(Einträge, Namen) der Zwischenstufen in der Reihenfolge der Eingabe; die Namen gehören zur Eingabeposition."""
        vals = number_parts(self.st["mid"], self._mid_kind())[0] if self.st["mid"].strip() else []
        names = [x.strip() for x in self.st["cap_mid"].split(";")]
        return vals, names + [""] * (len(vals) - len(names))

    def set_mids(self, vals, names):
        """Beide Listen zusammen, ein Rückgängig-Schritt."""
        self.ed_mid.setText(", ".join(v for v in vals if v))
        self._put_names([n for v, n in zip(vals, names) if v] + names[len(vals):])   # Namen auf Vorrat bleiben
        self.st["cap_mid"] = self.ed_cap["mid"].text().strip()
        self._cand = None
        self.changed()

    def name_mid(self, k, text):
        names = self.mids()[1]
        names[k] = text.replace(";", ",").strip()
        self._put_names(names)
        self.cap_edited()

    def _put_names(self, names):
        while names and not names[-1]:
            names = names[:-1]
        self.ed_cap["mid"].setText("; ".join(names))

    def move_mid(self, k, x):
        vals, names = self.mids()
        vals[k] = f"{x:.3f}" if self.current_series()[1] is not None else f"{x:.0f}"
        self.set_mids(vals, names)

    def drop_mid(self, k):
        vals, names = self.mids()
        self.set_mids(vals[:k] + vals[k + 1:], names[:k] + names[k + 1:])

    def add_mid(self):
        """Angeklicktes Spektrum hervorheben, sonst eins aus der Mitte der Serie (danach frei einstellbar)."""
        sel, Eax = self.current_series()
        near = lambda i: i if Eax is None else sel[int(np.argmin(np.abs(Eax[sel] - round(float(Eax[i]), 4))))]   # noqa: E731
        i = getattr(self, "_cand", None)
        if i in sel and near(i) != i:                          # Rücklauf, Ruhepotential: nie still ein anderes nehmen
            return self.tell(T("pan_sec_mid_tie", n=i + 1, m=near(i) + 1), ms=8000)
        if i not in sel:
            used = set(self.mid_indices(sel, Eax)) | {sel[0], sel[-1]}
            free = [j for j in sel if j not in used and near(j) == j]
            if not free:
                return
            i = min(free, key=lambda j: abs(j - (sel[0] + sel[-1]) / 2))
        vals, names = self.mids()
        extra = names[len(vals):] or [""]
        self.set_mids(vals + [str(i + 1) if Eax is None else f"{Eax[i]:.4f}".rstrip("0")], names[:len(vals)] + extra)

    def mid_note(self):
        if not self._species_shown():
            return ""
        gone = [v for k, v in enumerate(self.mids()[0]) if v and k not in getattr(self, "_mid_seen", {k: 0})]
        return "\n".join(T("pan_sec_mid_unseen", v=v.replace("-", "−")) for v in gone) or T("pan_sec_click")

    def _species_shown(self):
        return self.st["mode"] == "spectra" and self.st["highlight"]

    def _sync_species(self):
        st, (sel, Eax) = self.st, self.current_series()
        on, grad = self._species_shown() and bool(sel), st["gradient"]
        rows = self.list_mid.set_count(len(self.mids()[0]) if on else 0, row_keys(len(self.mids()[0])))
        self._mid_seen = {p: (r, i) for r, (i, p) in enumerate(self.mid_indices(sel, Eax, with_pos=True))} if on else {}
        e = (lambda i: f" ({CV._fmt_e(Eax[i], 2)} V)") if Eax is not None else (lambda i: "")
        self._range.setVisible(not on)
        for w in (self.row_first, self.row_last):
            w.setVisible(on)
        if on:
            for w, key, i in ((self.row_first, "start", sel[0]), (self.row_last, "end", sel[-1])):
                w.lab.setText(T("pan_sec_" + key) + e(i))
                w.ed.setPlaceholderText(w.lab.text())
        for k, (w, v) in enumerate(zip(rows, self.mids()[0])):
            seen = self._mid_seen.get(k)
            w.lab.setText(T("pan_sec_mid"))
            w.sw.color, w.sw.pale = MID_COLORS[seen[0]][0] if seen else "#b0b0b0", not seen
            w.sw.update()
            put_number(w.value, next((x for x, _p in numbers(v, self._mid_kind())[0]), 0.0), bool(seen),
                       " V" if Eax is not None else "", "" if Eax is not None else T("pan_sec_no") + " ")
            w.ed.pull()
        for w in [self.row_first, *rows, self.row_last]:
            w.sw.setVisible(not grad)                          # Verlauf: Farben und Namen gelten nicht
            w.ed.setVisible(not grad)
            w.lab.setVisible(grad)
        cand = getattr(self, "_cand", None)
        self._mid_add.setVisible(on and len(self._mid_seen) < len(MID_COLORS))
        self.b_mid.setText(T("pan_sec_mid_this", n=cand + 1) + e(cand) if cand in sel else T("pan_sec_mid_add"))
        self.b_mid.updateGeometry()
        self.note_mid.pull()
        self.show_rows([self._mark, self._grad], st["mode"] == "spectra")

    # -- Banden: Labels der Spektren bzw. Wellenlängen für A gegen E -----------------------------------
    _picking = _blank = False
    _click = None

    @staticmethod
    def _lams(text):
        return [v for v, _p in numbers(text, "nm")[0]]

    def _band_ed(self):
        return self.ed_trace if self.st["mode"] == "trace" else self.ed_bands

    def set_bands(self, lams):
        ed = self._band_ed()
        ed.setText(", ".join(f"{v:g}" for v in dict.fromkeys(lams)))   # jede Wellenlänge einmal
        self._blank = False
        self.changed()

    def _band_row(self, k):
        num = P.Number(decimals=1, lo=0, hi=5000, step=1, width=72, tip=T("uvkin_lam"), trim=True)
        num.setSpecialValueText(T("pan_sec_band_new"))
        num.edited.connect(lambda v: self.move_band(k, v))
        off = P.IconButton("trash", T("pan_sec_band_off"), danger=True)
        off.setFixedWidth(ICON_W)
        off.clicked.connect(lambda: self.drop_band(k))
        dot, res = P.Swatch(""), P.label("", "text")
        dot.setEnabled(False)
        res.setTextInteractionFlags(P.Qt.TextSelectableByMouse)
        w = P.row(dot, num, P.label("nm", "text2"), res, None, off)
        w.dot, w.num, w.res, w.off = dot, num, res, off
        return w

    def move_band(self, k, v):
        lams = self._lams(self._band_ed().text())
        if v > 0:
            self.set_bands(lams[:k] + [v] + lams[k + 1:])

    def drop_band(self, k):
        lams = self._lams(self._band_ed().text())
        if k < len(lams):
            self.set_bands(lams[:k] + lams[k + 1:])
        else:                                                  # leere Zeile zum Eintragen
            self._blank = False
            self.sync_soon()

    def new_band(self):
        """Leere Zeile; sie gilt erst mit einer Wellenlänge."""
        self._blank = True
        self.sync_panel()
        self.list_band.rows[-1].num.setFocus()
        self.list_band.rows[-1].num.selectAll()

    def take_bands(self):
        self.set_bands((self._lams(self.st["trace_lams"]) + self._lams(self.st["bands"]))[:6])

    def toggle_band_pick(self):
        self._picking = not self._picking
        self.sync_soon()

    def band_note(self):
        if self.st["mode"] == "spectra":
            return T("pan_sec_picking") if self._picking else "" if self._lams(self.st["bands"]) or self._blank else T("pan_sec_band_none")
        return T("pan_sec_band_auto") if not self._lams(self.st["trace_lams"]) else ""

    def _sync_bands(self):
        st, trace = self.st, self.st["mode"] == "trace"
        own = self._lams(self._band_ed().text())
        curves = [c for c in self.F.curves if c.get("label")] if trace and self.F is not None else []
        auto = trace and not own and bool(curves) and not self._blank
        lams = own or ([float(curves[0]["label"].removesuffix(" nm"))] if auto else [])
        rows = self.list_band.set_count(len(lams) + bool(self._blank), row_keys(len(lams)))
        fits = {f"{lam:g}": f for lam, f in getattr(self, "fits", ())}
        fitting = trace and self._fit_on()
        drawn = {c["label"]: c["color"] for c in curves}       # λ außerhalb der Daten hat keine Kurve
        for k, w in enumerate(rows):
            lam = lams[k] if k < len(lams) else 0.0
            put_number(w.num, lam, not auto)
            w.num.setToolTip(T("pan_sec_band_auto") if auto else "")
            w.off.setVisible(not auto)
            c = drawn.get(f"{lam:g} nm") if lam else None
            w.dot.setVisible(c is not None)
            w.dot.color = c
            f = fits.get(f"{lam:g}")
            w.res.setText("" if not fitting or c is None else T("pan_sec_edge") if f is None else
                          f"<i>E</i><sub>1/2</sub> = {CV._fmt_e(f['e12'])} V<br><i>n</i> = {f['n']:.2f}, "
                          f"<i>R</i>² = {TABS.core.r2_text(f['r2'])}")
        self.b_band_pick.setVisible(st["mode"] == "spectra")
        self.b_band_pick.setText(T("pan_sec_band_done" if self._picking else "pan_sec_band_pick"))
        self.b_band_pick.updateGeometry()
        self.b_band_add.setVisible(not self._blank and not (trace and len(own) >= 6))   # A gegen E: höchstens sechs Kurven
        self._take.setVisible(trace and not set(self._lams(st["bands"])) <= set(own) and len(own) < 6)
        self._fit.setVisible(trace and self.can_fit())

    def can_fit(self):
        return self.has_potentials() and self.st["quantity"] == "abs"

    def _fit_on(self):
        return self.st["fit"] and self.can_fit()

    def can_range(self, k):
        return k == "x" or self.st["mode"] != "heatmap"       # y der Heatmap = Reihenfolge der Spektren

    @property
    def X_FIELDS(self):
        return self.st["mode"] != "trace"                     # A gegen E: Potentialachse, eigener Bereich

    def shown_range(self, k):
        if k == "x" and not self.X_FIELDS:
            own = self.axes_own().get("x")
            lo, hi = own or self.F.ax.get_xlim() if self.F is not None else (0.0, 1.0)
            return float(lo), float(hi), bool(own)
        return super().shown_range(k)

    # -- Klick in die Abbildung -----------------------------------------------------------------------
    def curve_clicked(self, curve):
        """Kurve -> ihr Spektrum bzw. ihre Wellenlänge; ein graues Spektrum lässt sich danach als Zwischenstufe hervorheben."""
        if self.st["mode"] == "trace":
            self.open_row("bands")
            lam = next((c["label"].removesuffix(" nm") for c in self.F.curves if c.get("label") and c["color"] == curve["color"]), "")
            k = next((k for k, w in enumerate(self.list_band.rows) if f"{w.num.value():g}" == lam), -1)
            return self.list_band.rows[k].flash() if 0 <= k < len(self.list_band.rows) else None
        i, sel = self._on_top(curve.get("uid")), self.current_series()[0]
        row = next((k for k, (_r, j) in self._mid_seen.items() if j == i), None)
        w = self.row_first if i == sel[0] else self.row_last if i == sel[-1] else None if row is None else self.list_mid.rows[row]
        self._cand = i if w is None else None
        top = next((c for c in self.hover.curves if c.get("uid") == i), None) if self._picked is not None and i != curve.get("uid") else None
        if top is not None:                                    # gemeint ist die hervorgehobene: auch sie wird gewählt
            self._picked = top, int(np.nanargmin(np.abs(np.asarray(top["x"]) - self._picked[0]["x"][self._picked[1]])))
        self._sync_species()
        self.open_row("which")
        if w is not None and w.isVisible():
            w.flash()

    def curve_tools(self, c, i):
        if self.st["mode"] == "trace":                         # A gegen E: die Kurve einer Wellenlänge
            lams = self._lams(self.st["trace_lams"])
            k = next((k for k, lam in enumerate(lams) if f"{lam:g} nm" == c.get("label")), None)
            return {} if k is None else {"hide": (T("pan_sec_band_off"), lambda: self.drop_band(k))}
        j, (sel, Eax), acts = c.get("uid"), self.current_series(), []
        if self.st["mode"] != "spectra" or j not in sel:
            return {}
        out = {}
        if self._species_shown():
            e = f" ({CV._fmt_e(Eax[j], 2)} V)" if Eax is not None else ""
            row = next((k for k, (_r, m) in self._mid_seen.items() if m == j), None)
            role = "col_start" if j == sel[0] else "col_end" if j == sel[-1] else None
            if role is not None and not self.st["gradient"]:
                out["color"] = lambda color: self.tf_card._set_role(role, self.tf_card.role_btns[role][1], color)
            if row is not None:
                acts.append((T("cp_sec_plain"), "trash", lambda: self.drop_mid(row)))
            elif role is None and len(self._mid_seen) < len(MID_COLORS):
                acts.append((T("cp_sec_mark", n=j + 1) + e, "add", lambda: (setattr(self, "_cand", j), self.add_mid()), T("pan_sec_mid_add_tip")))
        lam, lams = float(round(float(c["x"][i]))), self._lams(self.st["bands"])
        k = min((k for k, v in enumerate(lams) if abs(v - lam) <= 3), key=lambda k: abs(lams[k] - lam), default=None)
        acts.append((T("cp_band_drop", lam=f"{lams[k]:g}"), "trash", lambda: self.drop_band(k)) if k is not None else
                    (T("cp_sec_band", lam=f"{lam:g}"), "tag", lambda: self.set_bands(lams + [lam])))
        return dict(out, acts=acts)

    def _on_top(self, i):
        """Liegt am Klick eine hervorgehobene Kurve, ist sie gemeint: die grauen darunter unterscheiden sich dort kaum. Nicht weiter
        weg als 1,5 px: sonst wählte der Klick eine andere Kurve, als das Wertefeld nennt."""
        top = {self._mid_seen[k][1] for k in self._mid_seen} | {self.current_series()[0][0], self.current_series()[0][-1]}
        x, y = self._click or (None, None)
        if x is None or i in top or not self.st["highlight"]:
            return i
        near = []
        for c in self.F.curves:
            if c.get("uid") in top:
                px = self.F.ax.transData.transform(np.column_stack([c["x"], c["y"]]))
                near.append((float(np.min(np.hypot(px[:, 0] - x, px[:, 1] - y))), c["uid"]))
        d, j = min(near, default=(99.0, i))
        return j if d <= 1.5 * self.canvas.device_pixel_ratio else i

    def show_topic(self, key, save=True):
        super().show_topic(key, save)
        if self._picking and key != "bands":
            self._picking = False
            self.sync_soon()

    def figure_clicked(self, ev):
        """Heatmap: Farbskala und Fläche führen zur Farbskala; Achsen und Titel wie überall."""
        self._click = (ev.x, ev.y)
        if self._picking and self.F.ax.bbox.contains(ev.x, ev.y):
            return self.set_bands(self._lams(self.st["bands"]) + [float(round(self.F.ax.transData.inverted().transform((ev.x, ev.y))[0]))])
        if self.F.cfg.get("heatmap"):
            cax = self.F.cax
            over = cax.get_tightbbox(self.canvas.get_renderer()).contains(ev.x, ev.y)
            if over or self.F.ax.bbox.contains(ev.x, ev.y):
                return self.reveal(self.sp_hm_cmax if over else self.cmb_hm_cmap)
        super().figure_clicked(ev)

    # -- Ergebnisse: ohne Fit und ohne Hinweis keine leere Seite ---------------------------------------
    def _show_go(self, on):
        super()._show_go(on)
        self.btn_go_display.hide()

    def result_empty(self):
        txt = self.lbl_info.text()
        return super().result_empty() + [(self.info_box, not txt or txt.startswith(T("results_none_plain")))]

    # -- Abgleich -------------------------------------------------------------------------------------
    def sync_topics(self):
        super().sync_topics()
        st, mode, E = self.st, self.st["mode"], self.has_potentials()
        heat, merged = mode == "heatmap", self.is_merged_series()
        self.seg_mode.set_current(MODES.index(mode) if mode in MODES else 0, tell=False)
        self.show_rows(self._heat_rows, heat)
        self._sync_species()
        self._sync_bands()
        self.offer("bands", not heat)                         # Heatmap: keine Labels
        # Dateien
        self._no_dta.setVisible(not st.get("dta"))
        self._offset.setVisible(not merged)
        self._map.setVisible(merged)
        self.show_rows(self._map_step, merged and st["map_mode"] == "interval")
        self.ed_map.setVisible(merged and st["map_mode"] in ("time", "potential"))
        self._map_ok.setVisible(merged and st["map_mode"] != "none")
        # Referenz
        fc = str(getattr(self, "ref_label", None) or "").startswith("Fc")
        self.show_rows(self._ref, E)
        self._ref[1].setVisible(E and self.sp_shift.isEnabled())   # aus dem CV-Tab: der Wert steht im Satz darunter
        self._electrode.setVisible(E and not (fc and st["ref_from_cv"]))    # eigene Verschiebung: ihr Wert gilt gegen die Elektrode
        self._ref_ok.setVisible(E and not (fc and st["ref_from_cv"]) and self.preset_electrode())
        self._ref_dta.setVisible(not E and not st.get("dta"))
        self._ref[1].label.setText(self.lbl_shift.text())
        self._ref[1].label.setToolTip(self.sp_shift.toolTip())
        name = "Fc⁰/⁺" if fc else st["electrode"] or "?"
        self.topics["ref"].info = T("pan_vs", ref=name) if E else ""
