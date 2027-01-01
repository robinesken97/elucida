"""EPR-Tab mit der neuen Oberfläche: Messungen und Simulationen sind Chips; Ansicht (Spektren, Verlauf, Spinzählung), Korrektur,
Simulation bzw. Auswertung und Rechnung (DFT) sind die Themen. Rechnung, Zustand, Abbildung, Export und SI kommen unverändert
aus `EPRTab`."""
import re
from fractions import Fraction
from pathlib import Path

import numpy as np
from PySide6.QtCore import QTimer

from elucida.app import panel as P
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.tabs import epr as EPR
from elucida.tabs.auto_panel import ColorField
from elucida.tabs.entry_panel import EntryPanelTab
from elucida.tabs.file_panel import SpanPanelTab, RangeList, menu_at, put_number, row_keys

SERIES = ("time", "T", "index", "arr")                       # x-Achse im Verlauf (`cmb_view`)
FIRST = ("1H", "14N", "13C", "19F", "31P", "2H", "15N", "11B", "63Cu", "51V", "55Mn", "59Co")   # häufige Kerne zuerst
_SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
CALC_PARTS = ("file", "spin", "hfc")


def nucleus_label(n):
    """„14N“ -> „¹⁴N“, „I=3/2“ -> „I = 3/2“."""
    return n.replace("I=", "I = ") if n.startswith("I=") else re.sub(r"^\d+", lambda m: m[0].translate(_SUP), n)


class EPRPanel(SpanPanelTab, EntryPanelTab, EPR.EPRTab):
    OPEN = "view"
    LOOK = SpanPanelTab.LOOK + ("view",)
    MORE = ("field", "size")
    ADD_FILES = "pan_epr_add"
    GUIDE_ACTION = ("guide_add", "add_exp")

    @property
    def X_FIELDS(self):
        return self.st["mode"] == "spectra"                   # Verlauf: Bereich gilt nur dieser Ansicht

    # -- Einträge ---------------------------------------------------------------------------------------
    def add_files(self):
        menu_at(self.btn_files, [(T("epr_add_exp"), self.add_exp, ""), (T("epr_add_sim"), self.add_sim, T("epr_add_sim_tip")),
                                 (T("pan_epr_iso"), self.add_iso, T("epr_add_iso_tip")),
                                 (T("pan_epr_calc_add"), self.calc_pages.pick_file, T("epr_calc_file_tip"))])

    def add_iso(self):
        n = len(self.st["entries"])
        super().add_iso()
        if len(self.st["entries"]) > n:                       # gleich zu ihren Kernen und zum Fit
            self.show_entry(self.st["entries"][-1]["uid"])

    def show_entry(self, uid):
        i = next((i for i, e in enumerate(self.st["entries"]) if e["uid"] == uid), -1)
        if i >= 0 and (self.pview["sel"] != uid or self.pview["open"] != "item"):
            self.pick_item(i)

    def entry_color(self, e):
        if self.st["mode"] != "spectra":
            return None                                       # Verlauf und Spinzählung zeigen die Kurvenfarben nicht
        if self.st["ramp"] and e["kind"] == "exp" and self.F is not None:
            return next((c["color"] for c in self.F.curves if c.get("uid") == e["uid"]), e["color"])
        return e["color"]

    def entry_sub(self, e):
        return [T("epr_kind_" + e["kind"]), f"{e['T']:.0f} K" if e.get("T") else ""]

    def color_item(self, i, c):
        """Eigene Farbe. Gilt gerade der Farbverlauf, behalten die anderen ihre gezeigte Farbe und der Verlauf geht aus."""
        if self.st["ramp"]:
            for e in self.st["entries"]:
                e["color"] = self.entry_color(e) or e["color"]
            self.cmb_ramp.setCurrentIndex(max(0, self.cmb_ramp.findData("")))
        super().color_item(i, c)

    def fill_chip_menu(self, m, i):
        super().fill_chip_menu(m, i)
        m.actions()[-1].setText(self.remove_text(i))
        if len(self.st["entries"]) > 1:
            m.addSeparator()
            m.addAction(T("pan_epr_reverse"), self.reverse)

    def remove_text(self, i):
        return T("pan_remove_short" if i < 0 or self.st["entries"][i]["kind"] == "exp" else "pan_epr_remove_sim")

    @property
    def DROP(self):
        return [T(k) for k in ("move_up", "move_down", "epr_add_exp", "epr_add_sim", "epr_add_iso", "epr_reverse", "remove", "choose", "epr_dark_all", "epr_fit_btn",
                                            "epr_fit_joint", "epr_calc_remove", "epr_calc_clear", "epr_calc_es", "xr_reset_view")]

    def replaced(self):
        return (self.table,)                                  # Liste der Einträge: die Chips

    def build_item(self, t):
        """Simulation: zuerst ihr Modell und der Fit, dann Name und Farbe; Messung: zuerst der Name."""
        a = t.add(P.Topic())
        self._to = a.field(T("pan_epr_meas"), *self.at(P.Select(self.cmb_fit)), tip=T("epr_fit_tip"))
        self._scale = a.field(T("pan_epr_dark_k"), *self.at(P.Stepper(self.sp_scale)), tip=T("epr_scale_tip"))
        self.b_params, self.b_params_off = self.push("", "open", self.choose_params), P.IconButton("trash", T("remove"), danger=True)
        self.b_params_off.clicked.connect(self.remove_params)
        self._sim = [a.field(T("epr_shift"), *self.at(P.Stepper(self.sp_shift)), tip=T("epr_shift_tip")),
                     a.field(T("epr_params"), self.b_params, self.b_params_off)]
        # eigene S = ½-Simulation: Kerne wählen und fitten, darunter g und Linienbreite (Startwert und Ergebnis)
        self._iso = [a.head(T("pan_epr_couplings"))]
        self.list_nuc = a.add(P.RowList(self._nuc_row, heads=[("n", T("col_number")), ("kind", T("col_nuc")), ("a", "<i>a</i>")]))
        self.stands_for(self.list_nuc, self.ed_nuclei)
        self._iso.append(a.line(self.push(T("pan_epr_nucleus"), "add", self.add_nucleus, T("epr_nuclei_tip"))))
        self.b_fit = self.push(T("pan_epr_fit"), "wand", self.fit_current, soft=True)
        self.b_joint = self.push("", "wand", self.fit_joint, T("epr_fit_joint_tip"))
        self._iso.append(a.line(self.b_fit, self.b_joint))
        a.add(P.Note(self.fit_note, css="color: palette(text);"))
        self._iso += [a.head(T("pan_epr_line")), a.field("g", self.entry(self.sp_g)),
                      a.field(T("epr_lw"), self.entry(self.sp_lw)), a.field(T("epr_lorentz"), *self.at(P.Stepper(self.sp_lor))),
                      self.add_switch(a, T("pan_epr_lor_fit"), self.cb_fit_lor)]
        self._look = t.head(T("epr_display"))
        self.item_head(t)
        # Messung
        self._exp = [t.field(T("epr_dark"), *self.at(P.Select(self.cmb_dark)), tip=T("epr_dark_tip"))]
        self._dark = [t.field(T("pan_epr_dark_k"), *self.at(P.Stepper(self.sp_dark_k)), tip=T("epr_dark_tip"))]
        self._dark_all = t.line(self.push(T("pan_epr_dark_all"), "add", self.dark_for_all, T("epr_dark_all_tip")))
        self._funit = t.field(T("epr_funit"), *self.at(P.Select(self.cmb_funit)), tip=T("epr_funit_tip"))
        t.add(P.Note(self.lbl_meta))
        self.b_iso = self.push(T("pan_epr_iso"), "wand", self.add_iso, T("epr_add_iso_tip"))
        self._new_iso = t.line(self.b_iso)
        self.b_off = self.push("", "trash", lambda: self.remove_item(self.items_current), T("pan_remove_tip"))
        t.line(self.b_off)

    def fit_note(self):
        """Güte und Warnungen; g, ΔB und Kopplungen stehen in den Feldern darüber (in MHz: Tooltip von a)."""
        e = self.current()
        if e is None or e["kind"] != "iso":
            return ""
        bad = EPR.unknown_nuclei(e.get("nuclei", ""))
        return "\n".join(self.fit_text(e).split("\n")[2 + len(self.iso_groups(e)):]
                         + ([T("epr_nuclei_unknown", parts="; ".join(bad))] if bad else []))

    # Kerne: „1 14N 0.86; 6 1H 0.93“ als Zeilen Anzahl × Kern, a
    def nuclei(self):
        """[[Anzahl, Kern, a]] als Texte, wie sie im Feld stehen (auch nicht lesbare)."""
        out = []
        for part in re.split(r"[;\n]+", self.ed_nuclei.text()):
            tok = EPR._nuc_tokens(part)
            if tok:
                out.append((tok + ["", "", ""])[:3])
        return out

    def set_nuclei(self, rows):
        self.ed_nuclei.setText("; ".join(" ".join(r) for r in rows))
        self.ed_nuclei.editingFinished.emit()
        self.sync_soon()

    def _nuc_edit(self, k, j, text):
        rows = self.nuclei()
        if k < len(rows) and rows[k][j] != text:
            rows[k][j] = text
            self.set_nuclei(rows)

    def _nuc_row(self, k):
        n = P.Number(decimals=0, lo=1, hi=99, step=1, width=50, tip=T("pan_epr_nuc_n"))
        kind = P.Select(None, 84)
        a = P.Number(decimals=4, lo=0, hi=1000, step=0.01, width=80, tip=T("pan_epr_nuc_a"))
        P.name_fields(T("pan_epr_nuc_n"), [n])
        P.name_fields(T("epr_calc_nucleus"), [kind])
        P.name_fields("a", [a])
        n.edited.connect(lambda v: self._nuc_edit(k, 0, f"{v:.0f}"))
        kind.picked.connect(lambda d: self._nuc_edit(k, 1, d))
        a.edited.connect(lambda v: self._nuc_edit(k, 2, f"{v:g}"))
        off = P.IconButton("trash", T("pan_epr_nuc_off"), danger=True)
        off.clicked.connect(lambda: self.set_nuclei([r for i, r in enumerate(self.nuclei()) if i != k]))
        w = P.row(n, P.label("×", "text2"), kind, None, a, P.label("mT", "text2"), off)
        w.n, w.kind, w.a = n, kind, a
        return w

    def add_nucleus(self):
        """Neue Gruppe mit Startwerten; der Fit bestimmt a, Anzahl und Kern wählt der Nutzer."""
        self.set_nuclei(self.nuclei() + [["1", "1H", "0.5"]])

    def _sync_nuclei(self, on):
        rows = self.nuclei() if on else []
        names = list(FIRST) + sorted(set(EPR.NUCLEAR_SPIN) - set(FIRST) - {"D"}, key=lambda x: int(re.match(r"\d+", x)[0]))
        names += [f"I={Fraction(k, 2)}" for k in range(1, 10)]
        for w, (n, kind, a) in zip(self.list_nuc.set_count(len(rows), row_keys(len(rows))), rows):
            num = lambda x: float(x) if re.fullmatch(r"-?\d*\.?\d+", x) else 0.0                  # noqa: E731
            put_number(w.n, num(n) or 1)
            put_number(w.a, num(a))
            w.a.setToolTip(f"{EPR.hfc_texts(num(a), self.sp_g.value())[1]} MHz · {T('pan_epr_nuc_a')}")
            w.kind.set_items([(nucleus_label(x), x) for x in names + ([kind] if kind not in names else [])])
            w.kind.show_data(kind)

    # -- Themen -----------------------------------------------------------------------------------------
    def build_eval(self):
        t = self.topic("view", T("sec_mode"))
        self.seg_view = t.add(P.Segment([T("pan_epr_view_" + k) for k in ("spectra", "series", "conc")]))
        self.seg_view.changed.connect(self.set_view)
        self.stands_for(self.seg_view, self.cmb_view)
        self.sel_x = P.Select(None)
        self.sel_x.set_items([(T("pan_epr_x_" + k), k) for k in SERIES])
        self.sel_x.picked.connect(lambda k: self.cmb_view.setCurrentIndex(self.cmb_view.findData(k)))
        self._against = t.field(T("pan_epr_against"), self.sel_x)
        t.add(P.Note(self.no_values))
        self.seg_stack = t.add(P.Segment([T("cmp_overlaid"), T("cmp_stacked")]))
        self.seg_stack.changed.connect(lambda i: self.cb_stack.setChecked(bool(i)))
        self.stands_for(self.seg_stack, self.cb_stack)
        self._gap = t.field(T("pan_gap"), *self.at(P.Stepper(self.sp_gap)))
        self._norm_view = self.add_switch(t, T("epr_normalize"), self.cb_norm)
        self._add_dock("view", "chart", T("sec_mode"))

        t = self.topic("corr", T("pan_epr_corr"))
        t.field(T("epr_bl_method"), *self.at(P.Select(self.cmb_bl)), tip=T("epr_bl_method_tip"))
        self._bl = {"order": t.field(T("epr_bl_order"), *self.at(P.Stepper(self.sp_bl_order))),
                    "edge": t.field(T("epr_bl_edge"), *self.at(P.Stepper(self.sp_bl_edge)), tip=T("epr_bl_edge_tip")),
                    "width": t.field(T("epr_bl_width"), *self.at(P.Stepper(self.sp_bl_width)), tip=T("epr_bl_width_tip"))}
        t.field(T("epr_smooth"), *self.at(P.Stepper(self.sp_smooth, start=lambda: 0.1)), tip=T("epr_smooth_tip"))
        self._bl["regions"], self.list_free = self._ranges(t, T("pan_epr_free"), self.ed_bl_regions, "free")
        self._hide, self.list_hide = self._ranges(t, T("pan_epr_hide"), self.ed_exclude, "hide")
        self._add_dock("corr", "baseline", T("pan_epr_corr"))

        t = self.topic("sim", T("epr_kind_sim"))
        self.list_sim = t.add(P.RowList(self._sim_row))
        t.add(P.Note(lambda: "" if self.sims() else T("pan_epr_no_sim")))
        t.line(self.push(T("pan_epr_iso"), "wand", self.add_iso, T("epr_add_iso_tip"), soft=True),
               self.push(T("pan_epr_sim_file"), "open", self.add_sim, T("epr_add_sim_tip")))
        self._sum = self.add_switch(t, T("epr_show_sum"), self.cb_sum)
        self._res = self.add_switch(t, T("epr_show_residual"), self.cb_res)
        self._below = [self.add_switch(t, T("epr_sim_below"), self.cb_sim_below),
                       t.field(T("pan_gap"), *self.at(P.Stepper(self.sp_sim_gap)), tip=T("epr_sim_gap_tip"))]
        self._zfs = self.add_switch(t, T("epr_show_params"), self.cb_params)
        self._add_dock("sim", "wand", T("epr_kind_sim"))

        t = self.topic("eval", T("pan_epr_eval"))
        self._ev = {"method": t.field(T("epr_int_method"), *self.at(P.Select(self.cmb_int_method)), tip=T("epr_int_method_tip")),
                    "center": t.field(T("epr_int_center"), self.entry(self.sp_int_center),
                                      tip=T("epr_int_center_tip"))}
        self.win = [P.Number(decimals=3, lo=0, hi=20000, step=1, width=84, tip=T("epr_int_window_tip"), trim=True) for _ in "ab"]
        for n, key in zip(self.win, ("from", "to")):
            n.setSpecialValueText(T("pan_epr_" + key))
            n.edited.connect(self.window_edited)
        t.field(T("epr_int_window"), self.win[0], "–", self.win[1], unit="mT", tip=T("epr_int_window_tip"))
        self.stands_for(self.win[0], self.ed_int_window)
        self._ev["curie"] = self.add_switch(t, T("pan_epr_curie"), self.cb_curie, T("epr_curie_tip"))
        self._ev.update(kin=self.add_switch(t, T("epr_kin_fit"), self.cb_kin, T("epr_kin_tip")),
                        end=self.add_switch(t, T("kin_end"), self.cb_end, T("kin_end_tip")),
                        norm=t.field(T("epr_kin_norm_label"), *self.at(P.Select(self.cmb_kin_norm)), tip=T("epr_kin_norm_tip")),
                        loss=t.field(T("epr_kin_loss"), *self.at(P.Stepper(self.sp_kin_loss)), tip=T("epr_kin_loss_tip")))
        self._conc = [t.head(T("pan_epr_known")),
                      t.field(T("pan_epr_conc_unit"), *self.at(P.Select(self.cmb_conc_unit)), tip=T("epr_conc_unit_tip"))]
        self.list_conc = t.add(P.RowList(self._conc_row, heads=[("name", T("col_meas"), True), ("c", "<i>c</i>")]))
        self.stands_for(self.list_conc, self.ed_conc)
        t.add(P.Note(self.eval_note, css="color: palette(text);"))
        self._add_dock("eval", "target", T("pan_epr_eval"))

        self._build_calc()

        t = self.topic("field", T("pan_epr_field"))
        t.field(T("epr_ref_freq"), self.entry(self.sp_ref_freq, T("pan_enter")), tip=T("epr_ref_freq_tip"))
        t.field(T("epr_calib"), *self.at(P.Select(self.cmb_calib)), tip=T("epr_calib_tip"))
        self._glit = t.field(T("pan_epr_glit"), self.entry(self.sp_calib_g), tip=T("epr_calib_tip"))
        t.field(T("epr_T_offset"), self.entry(self.sp_T_offset), tip=T("epr_T_offset_tip"))

    def look_curves(self, t):
        self._many = [t.field(T("pan_epr_name_by"), *self.at(P.Select(self.cmb_trace)), tip=T("epr_trace_label_tip")),
                      t.field(T("epr_ramp"), *self.at(P.Select(self.cmb_ramp)), tip=T("epr_ramp_tip"))]

    def _ranges(self, t, title, ed, key):
        """Feldbereiche als Liste „von – bis“, auch im Bild aufzuziehen. -> (Widget mit allem, Liste)"""
        box = t.add(P.Topic())
        box.head(title).setToolTip(ed.toolTip())
        lst = box.add(RangeList(EPR.ranges, ed.text, lambda s: (ed.setText(s), ed.editingFinished.emit()), "mT"))
        self.stands_for(lst, ed)
        lst.b_pick = self.push(T("pan_span_pick"), "target", lambda: self.pick_span(key, lst.add_range))
        box.line(lst.b_pick, self.push(T("pan_range_add"), "add", lst.new))
        box.add(P.Note(lambda: T("pan_span_hint") if self._span_pick and self._span_pick[0] == key else ""))
        return box, lst

    def set_view(self, i):
        """Spektren | Verlauf | Spinzählung. Diese braucht das Doppelintegral ohne I·T, sonst gäbe es kein Bild."""
        if i == 2:
            self.cb_curie.setChecked(False)
            self.cmb_int_method.setCurrentIndex(self.cmb_int_method.findData("double"))
        key = "spectra" if i == 0 else "conc" if i == 2 else self.series_key()
        self.cmb_view.setCurrentIndex(self.cmb_view.findData(key))

    def series_key(self):
        """x-Achse des Verlaufs: die letzte Wahl, solange die Dateien sie hergeben; sonst Zeit, Temperatur oder Nummer."""
        n = {"time": 0, "T": 0}
        for e in self.exps():
            try:
                meta = self.spectrum(e)["meta"]
            except Exception:                                 # Datei fehlt: der Hinweis steht unter der Abbildung
                continue
            n["time"] += EPR.measured_at(meta) is not None
            n["T"] += bool(meta.get("T_K"))
        n["arr"] = min(n.values())
        last = self.st["int_x"]
        return last if last == "index" or n.get(last, 0) > 1 else next((k for k in ("time", "T") if n[k] > 1), "index")

    def no_values(self):
        """Verlauf ohne Werte: was fehlt und was geht."""
        empty = self.st["mode"] != "spectra" and self.st["int_x"] in SERIES and self.F is None and self.exps()
        return T("pan_epr_no_x") if empty else ""

    # -- Simulationen -----------------------------------------------------------------------------------
    def sims(self):
        return [e for e in self.st["entries"] if e["kind"] != "exp"]

    def _sim_row(self, _k):
        dot, name, res = P.Swatch(T("pan_color_tip")), P.TextButton(""), P.label("", "text2")
        dot.clicked.connect(lambda: self.ask_color(next(i for i, e in enumerate(self.st["entries"]) if e["uid"] == w.key)))
        name.clicked.connect(lambda: self.show_entry(w.key))
        name.most = 190
        w = P.row(dot, name, None, res)
        w.dot, w.name, w.res = dot, name, res
        return w

    def _sync_sims(self):
        for w, e in zip(self.list_sim.set_count(len(self.sims()), [e["uid"] for e in self.sims()]), self.sims()):
            w.dot.color, w.dot.pale = e["color"], not e["visible"]
            w.dot.update()
            w.name.setText(core.si_units(e["label"]))
            w.name.updateGeometry()
            r = e.get("fit") if e["kind"] == "iso" else None
            w.res.setText(f"<i>R</i>² = {core.r2_text(r['r2'])}" if r and self.fit_ok(e) else T("pan_epr_unfitted") if e["kind"] == "iso" else "")

    # -- Auswertung -------------------------------------------------------------------------------------
    def window_edited(self, *_):
        """Fenster gilt mit beiden Grenzen, ohne beide der ganze Sweep."""
        a, b = (n.value() for n in self.win)
        if (a > 0) == (b > 0) and (a < b or not a):
            self.ed_int_window.setText(f"{a:g}-{b:g}" if a else "")
            self.ed_int_window.editingFinished.emit()

    def eval_note(self):
        """Ergebnis dort, wo man es einstellt: Zerfälle je Temperatur, darunter dieselben Sätze wie auf der Ergebnisseite."""
        if self.st["mode"] == "spectra":
            return ""
        out = []
        for r in getattr(self, "iso_results", None) or [] if self.st["int_x"] in ("time", "arr") else []:
            f = r["fit"]
            name = f"{r['T']:.0f} K: " if r["T"] is not None else ""
            half = f", t½ = {np.log(2) / f['k'] / 60:.3g} min" if f and f["k"] > 0 else ""
            out.append(name + (f"k = {EPR.sci_signed(f['k'])} s⁻¹{half}" if f else T("kin_end_none" if self.st.get("kin_end") else "epr_iso_short"))
                       + (f", I∞ = {f['end']:.3g}" if f and "end" in f else "")
                       + (f", R² = {core.r2_text(f['r2'])}" if f else ""))
        txt = self.lbl_info.text()
        return "\n".join(out + ([] if txt.startswith(T("results_none_plain")) else [txt]))

    def exps(self):
        return [e for e in self.st["entries"] if e["kind"] == "exp"]

    def _conc_row(self, _k):
        name = P.TextButton("")
        name.clicked.connect(lambda: self.show_entry(w.key))
        c, res = P.Number(decimals=3, lo=0, hi=1e6, step=0.1, width=84, tip=T("epr_conc_tip"), trim=True), P.label("", "text")
        c.setSpecialValueText(T("pan_epr_sample"))
        P.name_fields(T("epr_conc"), [c])
        c.edited.connect(lambda v: self.set_conc(w.key, v))
        unit, name.most = P.label("", "text2"), 130
        w = P.row(name, None, res, c, unit)
        w.name, w.c, w.res, w.unit = name, c, res, unit
        return w

    def set_conc(self, uid, v):
        """Bekannte Konzentration einer Messung (Referenz); 0 = Probe."""
        e = next(e for e in self.exps() if e["uid"] == uid)
        if v > 0:
            e["conc"] = float(v)
        else:
            e.pop("conc", None)
        self.show_details()
        self.timer.start()

    def _sync_conc(self, on):
        es = self.exps() if on else []
        r = getattr(self, "spin_result", None) if on else None
        found = {lab: c for lab, _v, c in r["samples"]} if r else {}
        for w, e in zip(self.list_conc.set_count(len(es), [e["uid"] for e in es]), es):
            w.name.setText(core.si_units(e["label"]))
            w.name.updateGeometry()
            put_number(w.c, e.get("conc") or 0.0, bool(e.get("conc")))
            w.unit.setText(self.st.get("spin_unit", "mM"))
            f = found.get(e["label"])
            w.res.setText(f"= {f:.3g}".replace("-", "−") if f is not None and not e.get("conc") else "")

    # -- Rechnung (DFT): Datei, Fläche (Seite „Spindichte“), Kopplungen (Seite „Hyperfein“) -------------------
    def _build_calc(self):
        cp, t = self.calc_pages, self.topic("calc", T("pan_epr_calc"))
        self.seg_calc = t.add(P.Segment([T("pan_epr_calc_file"), T("epr_calc_tab_spin"), T("epr_calc_tab_hfc")]))
        self.seg_calc.changed.connect(self.show_calc)
        p = self.calc_parts = {k: t.add(P.Topic()) for k in CALC_PARTS}
        f = p["file"]
        self.b_calc, self.b_orb = self.push("", "open", cp.pick_file, T("epr_calc_file_tip")), self.push("", "open", cp.pick_orb, T("epr_calc_orb_tip"))
        f.field(T("epr_calc_file"), self.b_calc)
        self.b_orb_off = P.IconButton("trash", T("pan_file_off"), danger=True)
        self.b_orb_off.clicked.connect(cp.remove_orb)
        self._orb = f.field(T("epr_calc_orb"), self.b_orb, self.b_orb_off)
        self.stands_for(self.b_calc, cp.ed_file)
        self.stands_for(self.b_orb, cp.ed_orb)
        f.add(P.Note(lambda: cp.lbl_calc.text() or T("pan_epr_calc_none")))
        self._calc_off = f.line(self.push(T("epr_calc_remove"), "trash", cp.remove))
        s = p["spin"]
        s.field(T("epr_calc_surface"), *self.at(P.Select(cp.cmb_surface)), tip=T("epr_calc_surface_tip"))
        iso, alpha = self.at(P.Stepper(cp.sp_iso), P.Stepper(cp.sp_alpha))
        self._surf = [s.field(T("epr_calc_iso"), iso), s.field(T("epr_calc_alpha"), alpha)]
        cols = [b for b in cp.display_card.findChildren(P.QAbstractButton) if b.property("color")]
        self._surf.append(s.field(T("epr_calc_colors"), *[self.at(ColorField(b))[0] for b in cols]))
        s.field(T("epr_calc_thresh"), *self.at(P.Stepper(cp.sp_thresh)), tip=T("epr_calc_thresh_tip"))
        h = p["hfc"]
        sim = P.Select(cp.cmb_sim)
        self._calc_sim = h.field(T("epr_calc_sim"), *self.at(sim), tip=T("epr_calc_sim_tip"))
        h.add(self.moved(cp.tbl_groups))
        h.add(P.Note(cp.lbl_assign)).linkActivated.connect(cp.show_page)
        self.b_clear = self.push(T("pan_epr_calc_clear"), "trash", cp.clear_group, T("epr_calc_clear_tip"))
        self._clear = h.line(self.b_clear)
        h.field(T("epr_calc_unit"), *self.at(P.Select(cp.cmb_unit)))
        h.field(T("epr_calc_nuclei"), *self.at(P.Line.of(cp.ed_nuclei)), tip=T("epr_calc_nuclei_tip"))
        h.field(T("epr_calc_min"), *self.at(P.Stepper(cp.sp_min)), tip=T("epr_calc_min_tip"))
        self.add_switch(h, T("epr_calc_signed"), cp.cb_signed, T("epr_calc_signed_long"))
        self.add_switch(h, T("pan_epr_dipole"), cp.cb_dipole, T("epr_calc_dipole_long"))
        self.b_es = self.push(T("epr_calc_es"), "export", cp.save_easyspin, T("epr_calc_es_tip"))
        self._es = h.line(self.b_es)
        self.b_turn = self.push(T("xr_reset_view"), "reset", self.reset_turn, T("view_reset_tip"))
        self._turn = t.line(self.b_turn)
        self._add_dock("calc", "redox", T("pan_epr_calc"))

    def reset_turn(self):
        self.calc_pages.calc.update(view=None, zoom=1.0, pan=[0.0, 0.0])
        self.calc_pages.changed()

    def calc_page(self):
        """Gezeigter Teil der Rechnung nach der offenen Seite."""
        cur = self.right_tabs.currentWidget()
        for k in ("spin", "hfc"):
            g = self.calc_pages.groups[k]
            if cur is g or cur is not None and cur.isAncestorOf(g):
                return k
        return "file"

    def show_calc(self, i):
        if CALC_PARTS[i] == "file":
            self.right_tabs.setCurrentWidget(self.preview_stack)
        else:
            self.calc_pages.show_page(CALC_PARTS[i])
        self.sync_soon()

    def reveal(self, widget):
        """Feld der Rechnung: erst seinen Teil (und dessen Seite) zeigen."""
        r = self.auto_rows.get(widget)
        if r is not None and self.items_current < 0 and self.topics["item"].isAncestorOf(r.widget):
            has = lambda rows: any(x is r.widget or x.isAncestorOf(r.widget) for x in rows)       # noqa: E731
            kind = "iso" if has([*self._iso, self.list_nuc]) else "sim" if has([*self._sim, self._scale]) else "exp"
            i = next((i for i, e in enumerate(self.st["entries"]) if e["kind"] == kind), -1)      # Feld eines Eintrags: der erste, der es hat
            if i < 0:
                return
            self.pick_item(i)
        for i, k in enumerate(CALC_PARTS):
            if r is not None and self.calc_parts[k].isAncestorOf(r.widget) and self.calc_page() != k:
                self.show_calc(i)
                self.sync_panel()
        super().reveal(widget)

    def _sync_pages(self):
        super()._sync_pages()
        if self.__dict__.get("calc_parts") and self.calc_page() != getattr(self, "_calc_seen", "file"):
            self._calc_seen = self.calc_page()
            if self._calc_seen != "file" and self.pview["open"] != "calc":
                self.show_topic("calc")                       # Seite und Karte gehören zusammen
            self.sync_soon()

    def _sync_calc(self):
        cp, on, part = self.calc_pages, self.calc_pages.has_data(), self.calc_page()
        self.seg_calc.setVisible(on)
        self.seg_calc.set_current(CALC_PARTS.index(part), tell=False)
        new = [w for k, w in self.calc_parts.items() if w.isVisibleTo(self.topics["calc"]) != (k == part)]
        for w in new:
            w.setVisible(w is self.calc_parts[part])
        tb = cp.tbl_groups
        tb.setFixedHeight(tb.horizontalHeader().height() + sum(tb.rowHeight(i) for i in range(min(6, tb.rowCount()))) + 4)
        for b, ed in ((self.b_calc, cp.ed_file), (self.b_orb, cp.ed_orb)):
            b.setText(ed.text() or T("choose"))
            b.setToolTip(ed.text() or ed.toolTip())
            b.updateGeometry()
        self._orb.setVisible(on)
        self.b_orb_off.setVisible(bool(cp.calc["orb"]))
        self._calc_off.setVisible(on or bool(cp.ed_file.text()))
        self.show_rows(self._surf, cp.cmb_surface.currentData() != "none")
        self._calc_sim.setVisible(cp.cmb_sim.count() > 1)
        self._clear.setVisible(cp.row() is not None and bool(cp.assign().get(str(cp.row()))))
        self._es.setVisible(cp.btn_es.isEnabled())
        c = cp.calc
        self._turn.setVisible(part != "file" and bool(c["view"] or c["zoom"] != 1.0 or any(c["pan"])))
        if new:                                              # Höhe der Tabelle steht jetzt: die Karte wächst im selben Zug
            P.refit(self.calc_parts[part])

    # -- Achsen, Texte, Klicks ----------------------------------------------------------------------------
    def look_axis(self, k, t):
        if k == "x":
            self._unit = t.field(T("epr_unit"), *self.at(P.Select(self.cmb_unit)))
        else:
            self.stands_for(self.seg_axis, self.cmb_yaxis)

    def set_numbers(self, k, mode):
        """y-Zahlen der Spektren stehen wie bisher in `y_axis` (Auswahl des Tabs)."""
        if k == "y" and self.st["mode"] == "spectra":
            if self.axes_own().get("yn"):
                self.set_axis("yn", None)
            return self.cmb_yaxis.setCurrentIndex(max(0, self.cmb_yaxis.findData(mode)))
        super().set_numbers(k, mode)

    def look_texts(self, t):
        self._labels = [t.head(T("pan_epr_labels"))]
        self._labels[0].setToolTip(T("epr_labels_tip"))
        self.list_lab = t.add(P.RowList(self._label_row))
        self.stands_for(self.list_lab, self.ed_labels)
        self.b_lab = self.push(T("pan_sec_band_pick"), "target", lambda: self.pick_span("label", self.add_label, point=True))
        self._labels.append(t.line(self.b_lab))

    def _label_row(self, k):
        name = P.Line.on(lambda: (self.labels() + [("", 0)] * (k + 1))[k][0], lambda s: self.edit_label(k, 0, s), 130)
        x, unit = P.Number(decimals=3, lo=-1e5, hi=1e5, step=1, width=72, trim=True), P.label("", "text2")
        P.name_fields(T("pan_epr_label"), [name])
        P.name_fields(T("epr_unit"), [x])
        x.edited.connect(lambda v: self.edit_label(k, 1, v))
        off = P.IconButton("trash", T("pan_epr_label_off"), danger=True)
        off.clicked.connect(lambda: self.set_labels([r for i, r in enumerate(self.labels()) if i != k]))
        w = P.row(name, None, x, unit, off)
        w.ed, w.x, w.unit = name, x, unit
        return w

    def labels(self):
        return EPR._labels(self.ed_labels.text())

    def set_labels(self, rows):
        self.ed_labels.setText(", ".join(f"{n}@{x:g}" for n, x in rows))
        self.ed_labels.editingFinished.emit()

    def edit_label(self, k, j, v):
        rows = [list(r) for r in self.labels()]
        if k < len(rows):
            rows[k][j] = re.sub(r"[,@]", " ", v).strip() or rows[k][j] if j == 0 else v
            self.set_labels(rows)

    def add_label(self, x):
        self.set_labels(self.labels() + [(T("pan_epr_label"), round(x, 1))])
        self.end_span()
        self.sync_panel()
        self.list_lab.rows[-1].ed.setFocus()
        self.list_lab.rows[-1].ed.selectAll()

    def span_value(self, x):
        """Feld im Bild -> Einheit der Felder (mT); Labels stehen in der gezeigten Einheit."""
        return x / 10.0 if self.st["unit"] == "G" and self._span_pick[0] != "label" else x

    def second_axis_clicked(self):
        self.reveal(self.cmb_trace)                           # Name, Zeit oder Temperatur neben jeder Kurve

    def curve_clicked(self, curve):
        if curve.get("uid"):
            return super().curve_clicked(curve)
        self.open_row("sim" if self.st["mode"] == "spectra" else "eval")

    def point_acts(self, e, c, i):
        """g-Wert an dieser Stelle ins Bild schreiben (Zeile in „Beschriftungen“)."""
        if self.st["mode"] != "spectra" or not self._mw:
            return []
        x = round(float(c["x"][i]), 2)
        g = EPR.g_text(EPR.g_value(self._mw, x / (10.0 if self.st["unit"] == "G" else 1.0)))
        mine = [r for r in self.labels() if abs(r[1] - x) < 1e-6 and r[0].startswith("g =")]
        if mine:
            return [(T("cp_epr_g_off", g=g), "trash", lambda: self.set_labels([r for r in self.labels() if r not in mine]))]
        return [(T("cp_epr_g", g=g), "tag", lambda: self.set_labels(self.labels() + [(f"g = {g}", x)]), T("cp_epr_g_tip"))]

    # -- Ergebnisse ---------------------------------------------------------------------------------------
    def result_empty(self):
        txt = self.lbl_info.text()
        rows = any(t.rowCount() for t in (self.tbl_iso, self.tbl_spin, self.tbl_fit))
        return super().result_empty() + [(self.grp_results, not rows and (not txt or txt.startswith(T("results_none_plain"))))]

    # -- Abgleich -----------------------------------------------------------------------------------------
    def show_details(self):
        super().show_details()
        self.sync_soon()

    def sync_topics(self):
        super().sync_topics()
        st, e = self.st, self.current() if self.items_current >= 0 else None
        kind = e["kind"] if e else ""
        # gewählter Eintrag
        n_exp = len(self.exps())
        self.show_rows(self._exp, kind == "exp" and n_exp > 1)
        self.show_rows(self._dark, kind == "exp" and bool(e.get("dark")))
        self._dark_all.setVisible(kind == "exp" and bool(e.get("dark")) and n_exp > 2)
        self._funit.setVisible(kind in ("exp", "sim") and not self.cmb_funit.isHidden())
        self._to.setVisible(kind in ("sim", "iso"))
        self._scale.setVisible(kind == "sim" and not e.get("fit_to"))
        self.show_rows(self._sim, kind == "sim")
        self._look.setVisible(kind in ("sim", "iso"))
        has = kind == "sim" and bool(e.get("params"))
        self.b_params.setText(Path(e["params"]).name if has else T("choose"))
        self.b_params.updateGeometry()
        self.b_params_off.setVisible(has)
        self.show_rows(self._iso, kind == "iso")
        self._sync_nuclei(kind == "iso")
        mates = len(self.iso_mates(e)) if kind == "iso" else 0
        self.b_joint.setVisible(mates > 1)
        self.b_joint.setText(T("pan_epr_joint", n=mates))
        self.b_joint.updateGeometry()
        self._new_iso.setVisible(kind == "exp" and st["mode"] == "spectra")
        self.b_off.setText(self.remove_text(self.items_current))
        self.b_off.updateGeometry()
        # Ansicht
        view = "spectra" if st["mode"] == "spectra" else st["int_x"]
        spectra, conc = view == "spectra", view == "conc"
        shown = [x for x in self.exps() if x["visible"]]
        self.seg_view.set_current(0 if spectra else 2 if conc else 1, tell=False)
        self._against.setVisible(view in SERIES)
        self.sel_x.show_data(view)
        self.seg_stack.setVisible(spectra and (len(shown) > 1 or bool(self.sims()) or st["stack"]))
        self.seg_stack.set_current(int(st["stack"]), tell=False)
        self._gap.setVisible(spectra and st["stack"])
        self.show_rows(self._many, spectra and (len(shown) > 1 or bool(st["ramp"]) or st["trace_label"] != "name"))
        self._norm_view.setVisible(not conc)
        # Korrektur
        m = EPR.bl_method(st)
        for k, on in (("order", m == "poly"), ("edge", m == "poly" and not self.list_free.values()), ("width", m == "smooth"),
                      ("regions", m in ("poly", "spline"))):
            self._bl[k].setVisible(on)
        for lst, key in ((self.list_free, "free"), (self.list_hide, "hide")):
            lst.pull()
            lst.b_pick.setVisible(spectra)
            lst.b_pick.setText(T("pan_sec_band_done" if self._span_pick and self._span_pick[0] == key else "pan_span_pick"))
            lst.b_pick.updateGeometry()
        # Simulation, Auswertung: je nach Ansicht
        comps = [[s for s in self.sims() if s["visible"] and s.get("fit_to") == x["uid"]] for x in self.exps()]
        self._sync_sims()
        self._sum.setVisible(any(len(c) > 1 for c in comps))
        self._res.setVisible(any(comps))
        self._below[0].setVisible(any(comps) and st["stack"])
        self._below[1].setVisible(any(comps) and st["stack"] and st["sim_below"])
        self._zfs.setVisible(any(x.get("params") for x in self.sims()))
        kin = st["kin_fit"]
        on = {"method": not conc, "center": st["int_method"] == "gauss" and not conc, "curie": not conc, "kin": view in ("time", "T"),
              "norm": view == "T" and kin, "end": view == "arr" or view == "time" and kin,
              "loss": (view == "arr" or view == "time" and kin) and not st.get("kin_end")}
        for k, w in self._ev.items():
            w.setVisible(bool(on[k]))
        win = (EPR.ranges(st["int_window"]) or [(0.0, 0.0)])[0]
        if not any(n.hasFocus() for n in self.win):
            for n, v in zip(self.win, win):
                put_number(n, v, v > 0)
        self.show_rows(self._conc, conc)
        self._sync_conc(conc)
        swap = {"sim": "eval", "eval": "sim"}.get(self.pview["open"])
        self.offer("sim", spectra)
        self.offer("eval", not spectra)
        if swap and self.pview["open"] is None:               # am selben Platz in der Leiste
            self.show_topic(swap)
        self._glit.setVisible(bool(st.get("calib_uid")))
        # Achsen, Texte
        self._unit.setVisible(spectra)
        self.show_rows(self._labels, spectra)
        labs = self.labels() if spectra else []
        for w, (_n, x) in zip(self.list_lab.set_count(len(labs), row_keys(len(labs))), labs):
            put_number(w.x, x)
            w.unit.setText(st["unit"])
            w.ed.pull()
        self.b_lab.setText(T("cancel") if self._span_pick and self._span_pick[0] == "label" else T("pan_sec_band_pick"))
        self.b_lab.updateGeometry()
        self._sync_calc()
