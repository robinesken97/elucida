"""Karte „Quantenausbeute“ des Fluoreszenz-Tabs (neue Oberfläche): Probe | Standard | Messung, das Ergebnis darunter. Mischklasse
für `FluoPanel`; Dateien, Rechnung und Seite in `tabs/fluo_phi.py`."""
from __future__ import annotations

import html
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core.calc_common import pm
from elucida.tabs.fluo_phi import PhiPart
from elucida.tabs.panel_tab import PageFigure
from elucida.tabs.state_fields import StateFields
from elucida.tabs.uvkin_fits import up

NO_A = -1.0


class PhiTopics(StateFields):
    KPI_WITHOUT_FIGURE = True                                 # Quantenausbeute und Lebensdauer auch ohne Spektren im Bild

    # -- Tab: Seite, Rechnung, Ausgaben -------------------------------------------------------------------------------
    def build_controls(self):
        self.qy = PhiPart(self)
        super().build_controls()
        self.qy.build_texts(self.lv)

    def arrange(self):
        super().arrange()
        self.qy_page = self.qy.build_page()
        self.to_right(self.qy_page, T("uvq_page"))

    def result_empty(self):
        return super().result_empty() + [(self.qy_page, not self.qy.has() and self.page_key() != "qy")]

    def figure_spec(self):
        spec = super().figure_spec()
        self.qy.update()
        return spec

    def si_figure(self, out_dir, name):
        return super().si_figure(out_dir, name) + self.qy.si_figures(out_dir, name)

    def copy_pages(self):
        return super().copy_pages() + [(self.qy_page, self.qy.copy_figure)]

    def export_to(self, base):
        alone = self.F is None and self.tau.res is None and self.qy.res is not None     # nur Quantenausbeute geladen
        return ([] if alone else super().export_to(base)) + self.qy.export_to(base)

    def methods_text(self, marked=False):
        return "\n\n".join(t for t in (super().methods_text(marked=marked), self.qy.methods_text(marked=marked)) if t)

    def methods_title(self):
        """Überschrift im Methodenkapitel der SI."""
        return "Time-resolved fluorescence" if self.qy.res is None else "Fluorescence quantum yield" if self.tau.res is None else "Fluorescence"

    def kpis(self):
        r = self.qy.res
        if r is not None and self.page_key() == "qy":
            return [("Φ", pm(r["phi"], r["u"]))]
        return super().kpis() if self.F is not None or self.tau.res is not None else []

    def show_caption(self):
        super().show_caption()
        if getattr(self, "lbl_cap", None) is not None and self.qy.res is not None:
            name = (getattr(self.main, "compound", None) or {}).get("name") or "X"
            first = getattr(self.lbl_cap, "_plain", "") if self.F is not None or self.tau.res is not None else ""
            self.lbl_cap.setText((first + "<br><br>" if first else "") + "<b>Figure Sn</b>: " + self.qy.caption(name))

    def refresh_summary(self):
        super().refresh_summary()
        if self.F is None and self.qy.res is not None and self.lbl_methods is not None and self.right_tabs.currentWidget() is self.si_page:
            self.lbl_methods.setText(self.methods_text(marked=True))

    # -- Karte ----------------------------------------------------------------------------------------------------------
    def build_qy(self):
        q, t = "qy", self.topic("qy", T("uvq_page"))
        self.qy_lists = {}
        parts = self.parts(t, [T("uvq_series_x"), T("uvq_series_s"), T("uvq_measurement")], "qy_part")
        self.qy_seg = self._parts[-1][0]
        for w, a in zip("xs", parts):
            if w == "s":
                a.field(T("uvq_std_name"), P.Line.on(lambda: self._part_get(q, "std_name") or "", lambda v: self._part_set(q, "std_name", v.strip() or None)))
                a.field(T("uvq_phi"), self._entry(q, "phi", 4, width=90), "±", self._entry(q, "u_phi", 4, width=80), tip=T("uvq_phi_tip"))
                a.field(T("uvq_source"), P.Line.on(lambda: self._part_get(q, "source") or "", lambda v: self._part_set(q, "source", v.strip() or None),
                                                  hint=T("uvq_source_ph")), tip=T("uvq_source_tip"))
            a.field(T("uvq_n_sample" if w == "x" else "uvq_n_std"), self._entry(q, "n_" + w, 4), tip=T("uvq_n_tip"))
            em, ab = P.TextButton(T("fl_em"), "add", tip=T("uvq_add_em_tip")), P.TextButton(T("fl_abs"), "add", tip=T("uvq_add_abs_tip"))
            em.clicked.connect(lambda _=False, w=w: self.pick_emission(w))
            ab.clicked.connect(lambda _=False, w=w: self.pick_absorption(w))
            self._rows_when(lambda w=w: bool(self.qy.rows(w)), a.add(P.row(P.label(T("ov_name"), "text2"), None, self._head_a(), self._gap_w(30), self._gap_w(P.SWITCH_W), head=True)))
            self.qy_lists[w] = a.add(P.RowList(lambda i, w=w: self._qy_row(w, i)))
            a.line(em, ab)
            self._range_row(a, w)
        m = parts[2]
        m.field(T("uvq_ex"), self._entry(q, "ex", 1, "nm"), tip=T("uvq_ex_tip"))
        m.field(T("uvq_corrected"), self._pick(q, "corrected", [(T("uvb_yes"), "yes"), (T("uvb_no"), "no")]), tip=T("uvq_corrected_tip"))
        m.field(T("uvq_quantity"), self._pick(q, "quantity", [(T("uvq_photons"), "photons"), (T("uvq_energy"), "energy")]), tip=T("uvq_quantity_tip"))
        on = lambda: self.qy.res is not None                                                 # noqa: E731
        self._result(t, T("uvq_result"), lambda: pm(self.qy.res["phi"], self.qy.res["u"]) if on() else "", on).label.setToolTip(T("uvq_result_tip"))
        b = P.TextButton(T("uvq_take"), "check", soft=True, tip=T("uvq_take_tip"))
        b.clicked.connect(self.take_phi)
        self._rows_when(lambda: on() and self.st.get("phi") != self._phi_text(), t.line(b))
        t.add(P.Note(lambda: up("\n".join(self.qy.notes())), css=STYLE.NOTE_CSS))
        self._add_dock("qy", "chart", T("uvq_page"))

    def _head_a(self):
        lb = P.label("<i>A</i>(λ<sub>ex</sub>)", "text2")
        lb.setFixedWidth(78)
        lb.setAlignment(P.Qt.AlignCenter)
        return lb

    @staticmethod
    def _gap_w(n):
        x = P.QWidget()
        x.setFixedWidth(n)
        return x

    def _qy_row(self, which, i):
        on, name = P.Toggle(), P.label("", "text")
        on.setToolTip(T("pan_in_fit"))
        name.setTextFormat(P.Qt.RichText)
        name.setMinimumWidth(10)
        A = P.Number(4, NO_A, 10, 0.01, 78, T("uvq_A_tip"), trim=True)
        A.setSpecialValueText("–")
        off = P.IconButton("trash", T("uvq_drop"), danger=True)
        row = lambda: self.qy_lists[which].rows[i].entry                                       # noqa: E731
        on.clicked.connect(lambda v: self._qy_put(which, row(), use=None if v else False))
        A.edited.connect(lambda v: self._qy_put(which, row(), A=None if v <= NO_A else v))
        off.clicked.connect(lambda: self.qy.remove(which, [row()["uid"]], row()["label"]) and self.sync_soon())
        w = P.row(name, A, off, on)
        w.layout().setStretch(0, 1)
        w.on, w.name, w.A = on, name, A
        return w

    def _qy_put(self, which, row, **kw):
        self.qy.put(which, row["uid"], **kw)
        self.sync_soon()

    def _range_row(self, a, which):
        """Integrationsbereich: grau = gemeinsamer Bereich aller Spektren, eine Eingabe legt ihn fest."""
        lo, hi = (P.Number(0, 100, 3500, 5, 70, T("uvq_range_tip")) for _ in "ab")

        def edited(_v):
            self._part_set("qy", "lo_" + which, lo.value())
            self._part_set("qy", "hi_" + which, hi.value())

        def pull(*_):
            from elucida.core import qy_eval as QE
            a_, b_, own = QE.limits(self.qy.q, which, [p["sample"] for p in self.qy.used(which) if p["sample"] is not None])
            for n, v in ((lo, a_), (hi, b_)):
                if not n.hasFocus():
                    n.set_value(v, own)
        for n in (lo, hi):
            n.edited.connect(edited)
        lo.pull = pull
        self._rows_when(lambda: bool(self.qy.rows(which)), a.field(T("uvq_range"), lo, "–", hi, unit="nm", tip=T("uvq_range_tip")))
        b = P.TextButton(T("pan_auto_again"), "reset", tip=T("uvq_range_tip"))
        b.clicked.connect(lambda: [self._part_set("qy", k + which, None) for k in ("lo_", "hi_")])
        self._rows_when(lambda: bool(self.qy.q.get("lo_" + which)), a.line(b))

    def _phi_text(self):
        r = self.qy.res
        return pm(r["phi"], r["u"]).split(" ± ")[0] if r is not None else ""

    def take_phi(self):
        """Ergebnis als Angabe Φ der Kennwerte (k_r, k_nr) übernehmen."""
        self.tau.ed_phi.setText(self._phi_text())
        self.tau.ed_phi.editingFinished.emit()
        self.sync_soon()

    # -- Dateien ----------------------------------------------------------------------------------------------------------
    def fill_add_menu(self, m):
        super().fill_add_menu(m)
        m.addSeparator()
        for w in "xs":
            m.addAction(T("uvq_menu", s=T("uvq_series_" + w)), lambda w=w: self.pick_emission(w))

    def _ask(self, title, many):
        if not self.main.ensure_project():
            return []
        flt, last = f"{T('flt_csv')};;{T('flt_all')}", self.main.settings.value("last_dir", "")
        got = QFileDialog.getOpenFileNames(self, title, last, flt)[0] if many else [QFileDialog.getOpenFileName(self, title, last, flt)[0]]
        return [p for p in got if p]

    def pick_emission(self, which):
        ps = self._ask(T("fl_em"), True)
        if ps:
            self.load_yield(which, ps)

    def pick_absorption(self, which):
        for p in self._ask(T("fl_abs"), False):
            self.load_yield(which, [p], "abs")

    def load_yield(self, which, paths, kind="em"):
        """Dateien einer Reihe laden und die Seite zeigen."""
        if kind == "em":
            self.qy.add_emission(which, paths)
        else:
            for p in paths:
                msg = self.qy.add_absorption(which, p)
                if msg:
                    self.tell(msg, ms=0)
        self.pview["qy_part"] = "xs".index(which)
        self.qy_seg.set_current("xs".index(which))
        self.qy.update()
        self.sync_panel()
        if self.qy.has():
            self.show_topic("qy")

    def drop_yield(self, paths):
        """Auf der Seite abgelegte Dateien: Absorption oder Emission nach dem Inhalt, in die gerade offene Reihe. -> genommen?"""
        from elucida.formats import spectra_kind as SK
        which = "xs"[min(1, self.pview.get("qy_part", 0))]
        for p in paths:
            ks = SK.kinds(p)
            self.load_yield(which, [p], "em" if "fluo_em" in ks else "abs")
        return True

    # -- Abgleich -----------------------------------------------------------------------------------------------------------
    def build_qy_page(self):
        self.add_page_figure("qy", PageFigure(self.qy.canvas, lambda: self.qy.fig, self.qy.texts,
                                              lambda: (self.qy.F.ax, self.qy.F.ax) if self.qy.F is not None else None, "qy", {"x": "x", "y": "y"}))

    def sync_qy(self):
        self.sync_rules()
        for w, lst in self.qy_lists.items():
            ps = self.qy.series[w]
            for r, p in zip(lst.set_count(len(ps), [p["row"]["uid"] for p in ps]), ps):
                r.entry = p["row"]
                r.on.setChecked(p["row"].get("use", True))
                r.name.setText(html.escape(P.elided(p["row"]["label"], 20)))
                files = [Path(p["row"][k]).name for k in ("em_file", "abs_file") if p["row"].get(k)]
                r.name.setToolTip("\n".join([p["row"]["label"]] + files))
                if not r.A.hasFocus():
                    r.A.set_value(NO_A if p["A"] is None else p["A"], p["src"] != "file")
