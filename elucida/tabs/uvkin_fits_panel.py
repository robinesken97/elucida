"""Karten „Bindung“ und „Eyring“ des Kinetik-Tabs (neue Oberfläche): Angaben, Volumenspalte, Temperaturen und das Ergebnis dort,
wo man es einstellt. Mischklasse für `UVKinPanel`; Rechnung und Zustand in `tabs/uvkin_fits.py`."""
from __future__ import annotations

from PySide6.QtWidgets import QDoubleSpinBox

from elucida.app import panel as P
from elucida.app import removal as RM
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvkin_eval as UE
from elucida.core import uvvis as core
from elucida.core.calc_common import Refused, note_text, sig
from elucida.tabs import base as TABS
from elucida.tabs.state_fields import StateFields
from elucida.tabs.uvkin_fits import BIND, EYRING, K_UNITS, ci_text, up

NO_T = -300.0                                                # Feld „Temperatur“: keine Angabe
CONC = [("mM", "mM"), ("µM", "uM"), ("M", "M")]


def k_short(v):
    """Eingetragene Zahl für ein schmales Feld: „0.0123“, sonst „3.92e-4“; keine Stelle geht verloren."""
    if not v:
        return ""
    if 1e-3 <= v < 1e5:
        return f"{v:.12g}"
    a, _, b = f"{v:.11e}".partition("e")
    return a.rstrip("0").rstrip(".") + f"e{int(b)}"


class FitTopics(StateFields):
    """Zeilen im Thema „Auswertung“ und in der Liste „Spektren“ für die Ansichten Bindung und Eyring."""

    def build_result(self, t):
        """Ergebnis der Ansicht über den Angaben, dazu, was fehlt oder zu beachten ist."""
        f, on, ey = self.part, lambda: self.view() == BIND, lambda: self.view() == EYRING                    # noqa: E731
        res = lambda: (f.bind or {}).get("res")                                               # noqa: E731
        for text, get in ((f"K{STYLE.QTY}", lambda: up(UE.k_text(f.bind)) + " M⁻¹" if f.bind and UE.k_text(f.bind) else ""),
                          (T("uvb_ci_short"), lambda: ci_text(res()["ci"]) + " M⁻¹" if res() else ""),
                          (T("uvb_bound_short"), lambda: f"{100 * res()['bound'].max():.0f} %" if res() else "")):
            self._result(t, text, get, on).label.setToolTip(T("uvb_ci_tip"))
        for n in "HSG":
            self._result(t, f"Δ{n}{STYLE.QTY}‡", lambda n=n: next((x[1] for x in f.result_lines() if x[0] == n), ""), ey
                         ).label.setToolTip(T("uve_ci_tip"))
        t.add(P.Note(self._bind_note, css=STYLE.NOTE_CSS))
        t.add(P.Note(self._ey_note, css=STYLE.NOTE_CSS))
        self._rows_when(lambda: on() or ey(), t.head(T("pan_props")))

    # -- Bindung ----------------------------------------------------------------------------------------------------
    def build_binding(self, t):
        on = lambda: self.view() == BIND                                                    # noqa: E731
        f, b = self.part, "binding"
        self._rows_when(on, *[
            t.field(T("uvb_v0"), self._entry(b, "V0", 3, "mL"), tip=T("uvb_v0_tip")),
            t.field(T("uvb_host"), self._entry(b, "H", 6, width=90), self._pick(b, "H_unit", CONC, width=90, empty="uvb_unit"), tip=T("uvb_host_tip")),
            t.field(T("uvb_guest"), self._entry(b, "G", 6, width=90), self._pick(b, "G_unit", CONC, width=90, empty="uvb_unit"), tip=T("uvb_guest_tip")),
            t.field(T("uvb_both"), self._pick(b, "both", [(T("uvb_both_yes"), "yes"), (T("uvb_no"), "no")]), tip=T("uvb_both_tip")),
            t.field(T("uvb_absorbs"), self._pick(b, "guest", [(T("uvb_yes"), "yes"), (T("uvb_no"), "no")]), tip=T("uvb_absorbs_tip"))])
        self.ln_lams = P.Line.on(lambda: self._part_get(b, "lams") or "", self._put_lams)
        self._rows_when(on, t.field(T("uvb_lams"), self.ln_lams, tip=T("uvb_lams_tip")))
        self._rows_when(on, t.field(T("uvb_d"), self._entry(b, "d", 3, "cm"), tip=T("uvb_d_tip")))

    def _bind_note(self):
        f = self.part
        if self.view() != BIND:
            return ""
        if f.lacking:
            return T("uvb_need", what=", ".join(f.lacking))
        if f.bind is None:
            return ""
        if f.bind["res"] is None:
            return up(str(f.bind["why"]))
        return "\n".join([note_text(w) for w in f.bind["res"]["warnings"]] + ([f.eq_differs()] if f.eq_differs() else []))

    def _put_lams(self, text):
        try:
            UE.parse_lams(text)
        except Refused as ex:
            self.ln_lams.setText(self._part_get("binding", "lams") or "")
            return self.tell(str(ex), ms=0)
        self._part_set("binding", "lams", text.strip() or None)

    # -- Volumenspalte ------------------------------------------------------------------------------------------------
    def build_volumes(self, t):
        """Über der Liste der Spektren: je Zugabe oder insgesamt, und das Ausfüllen."""
        on = lambda: self.view() == BIND                                                    # noqa: E731
        self.seg_vol = P.Segment([T("uvb_v_step"), T("uvb_v_total")])
        self.seg_vol.setToolTip(T("uvb_v_tip"))
        self.seg_vol.set_current(int(bool(self.pview.get("vol_total"))), tell=False)
        self.seg_vol.changed.connect(self._vol_mode)
        self._rows_when(on, t.add(self.seg_vol))

    def build_fill(self, t):
        on = lambda: self.view() == BIND                                                    # noqa: E731
        head = t.head(T("uvb_fill"))
        sp = self._step_src = QDoubleSpinBox(self, decimals=2, minimum=0, maximum=1e6, suffix=" µL")
        sp.setSpecialValueText("–")
        sp.hide()
        go = P.TextButton(T("uvb_fill_go"), "check", soft=True, tip=T("uvb_fill_step_tip"))
        go.clicked.connect(self.fill_steps)
        eq = P.TextButton(T("uvb_fill_eq"), "wand", tip=T("uvb_fill_eq_tip"))
        eq.clicked.connect(self.fill_from_eq)
        self._rows_when(on, head, t.field(T("uvb_fill_step"), P.Entry(sp, T("pan_enter"), 90), go, tip=T("uvb_fill_step_tip")), t.line(eq))

    def _vol_mode(self, i):
        self.pview["vol_total"] = bool(i)
        self.sync_soon()

    def _before(self, k, es):
        """Volumen vor der k-ten Zugabe."""
        return next((e["v_ul"] for e in reversed(es[:k]) if e.get("v_ul") is not None), 0.0)

    def volume_shown(self, k, es):
        v = es[k].get("v_ul")
        return None if v is None else v if self.pview.get("vol_total") else round(v - self._before(k, es), 6)

    def put_volume(self, i, value):
        """Eingabe in Zeile i; je Zugabe verschieben sich alle späteren Volumina mit."""
        es, e = self.part.entries(), self._spec(i)
        k = next((n for n, x in enumerate(es) if x is e), None)
        if k is None:
            return
        old = e.get("v_ul")
        if value < 0:
            e.pop("v_ul", None)
        else:
            e["v_ul"] = round(value + (0.0 if self.pview.get("vol_total") else self._before(k, es)), 6)
            if old is not None and not self.pview.get("vol_total"):
                for x in es[k + 1:]:
                    if x.get("v_ul") is not None:
                        x["v_ul"] = round(x["v_ul"] + e["v_ul"] - old, 6)
        self.timer.start()
        self.sync_soon()

    def _fill(self, values):
        for e, v in values:
            e["v_ul"] = round(float(v), 2)
        self.timer.start()
        self.sync_soon()

    def fill_steps(self):
        self.focusWidget() and self.focusWidget().clearFocus()                          # offene Eingabe im Feld übernehmen
        v = self._step_src.value()
        if v <= 0:
            return self.tell(T("uvb_fill_none"), ms=0)
        self._fill([(e, n * v) for n, e in enumerate(self.part.entries())])

    def fill_from_eq(self):
        b = self.st.get("binding") or {}
        lack = [T(k) for k in UE.missing(b) if k != "uvb_absorbs"]
        if lack:
            return self.tell(T("uvb_need", what=", ".join(lack)), ms=0)
        es = [e for e in self.part.entries() if e.get("eq") is not None]
        vs = UE.volumes_from_eq(b, [e["eq"] for e in es])
        if not es or None in vs:
            return self.tell(T("uvb_fill_high" if es else "uvtit_none"), ms=0)
        self._fill(zip(es, vs))

    # -- Eyring -------------------------------------------------------------------------------------------------------
    def eyring_button(self):
        """Leerer Tab: k-Werte eintragen, ohne Spektren zu laden."""
        b = P.TextButton(T("uve_start"), "edit", tip=T("uve_start_tip"))
        b.clicked.connect(self.start_table)
        return b

    def start_table(self):
        self.st["view"] = EYRING
        self.st["eyring"] = dict(self.st.get("eyring") or {}, src="table", rows=[{} for _ in range(4)])
        self._sync_view_combo()
        self.timer.start()
        self.sync_panel()
        self.show_topic("eval")

    def build_source(self, t):
        self.seg_src = P.Segment([T("uve_from_fits"), T("uve_entered")])
        self.seg_src.changed.connect(lambda i: self._part_set("eyring", "src", ("fits", "table")[i]))
        self._rows_when(lambda: self.view() == EYRING, t.add(self.seg_src))

    def build_eyring(self, t):
        f, e = self.part, "eyring"
        on, table = lambda: self.view() == EYRING, lambda: self.view() == EYRING and f.source() == "table"   # noqa: E731
        self._rows_when(on, t.field(T("uve_T_unit"), self._pick(e, "T_unit", [("°C", "C"), ("K", "K")], "C")))
        self._rows_when(table, t.field(T("uve_unit"), self._pick(e, "unit", [(b, a) for a, b in K_UNITS]), tip=T("uve_unit_tip")))
        self.h_T, self.h_k = P.label("", "text2"), P.label("<i>k</i>", "text2")
        self.h_T.setFixedWidth(70)
        self.h_k.setFixedWidth(84)
        self._rows_when(lambda: on() and f.source() == "fits", t.add(P.row(P.label(T("uvkin_series"), "text2"), None, self.h_T, self.h_k, head=True)))
        self.ey_fits = t.add(P.RowList(self._fit_row))
        self.h_T2, u = P.label("", "text2"), P.label("<i>u</i>(<i>k</i>)", "text2")
        self.h_T2.setFixedWidth(70)
        self.h_T.setAlignment(P.Qt.AlignCenter)
        self.h_T2.setAlignment(P.Qt.AlignCenter)
        k2 = P.label("<i>k</i>", "text2")
        for lb in (k2, u):
            lb.setFixedWidth(80)
            lb.setAlignment(P.Qt.AlignCenter)
        u.setToolTip(T("uve_u_tip"))
        self._rows_when(table, t.add(P.row(self.h_T2, k2, u, None, self._gap(30), self._gap(P.SWITCH_W), head=True)))
        self.ey_table = t.add(P.RowList(self._table_row))
        add = P.TextButton(T("uve_add"), "add")
        add.clicked.connect(self.add_k_row)
        self._rows_when(table, t.line(add))
        self.n_dG = P.Number(2, -273.15, 2000, 5, 90, T("uve_dG_tip"), trim=True)
        self.n_dG.edited.connect(lambda v: self._part_set(e, "T_dG", UE.kelvin(v, f.T_unit())))
        self.lb_dG = P.label("", "text2")
        self._rows_when(on, t.field(T("uve_dG_at"), self.n_dG, self.lb_dG, tip=T("uve_dG_tip")))

    def _fit_row(self, i):
        name, n, k = P.label("", "text"), self._T_number(), P.label("", "text2")
        name.setTextFormat(P.Qt.RichText)
        name.setMinimumWidth(10)
        k.setFixedWidth(84)
        n.edited.connect(lambda v: self._put_series_T(self.ey_fits.rows[i].key, v))
        w = P.row(name, n, k)
        w.layout().setStretch(0, 1)
        w.name, w.n, w.k = name, n, k
        return w

    @staticmethod
    def _T_number():
        n = P.Number(2, NO_T, 2000, 5, 70, T("uve_T_tip"), trim=True)
        n.setSpecialValueText("–")
        return n

    def _T_in(self, v):
        return None if v <= NO_T else UE.kelvin(v, self.part.T_unit())

    def _T_out(self, T_K):
        return NO_T if not T_K else UE.celsius(T_K) if self.part.T_unit() == "C" else T_K

    def _put_series_T(self, name, v):
        for e in self.rows_of(name):
            t = self._T_in(v)
            if t:
                e["T_K"] = t
            else:
                e.pop("T_K", None)
        self.timer.start()
        self.sync_soon()

    def _table_row(self, i):
        on, n, off = P.Toggle(), self._T_number(), P.IconButton("trash", T("uve_row_off"), danger=True)
        on.setToolTip(T("uve_use"))
        get = lambda key: lambda: k_short(self._k_row(i).get(key))                                 # noqa: E731
        k, u = (P.Line.on(get(key), lambda text, key=key: self._put_k(i, key, text), 80, "–") for key in "ku")
        k.setToolTip(T("uve_k_tip"))
        u.setToolTip(T("uve_u_tip"))
        on.clicked.connect(lambda v: self._put_row(i, "use", None if v else False))
        n.edited.connect(lambda v: self._put_row(i, "T", self._T_in(v)))
        off.clicked.connect(lambda: self.drop_k_row(i))
        w = P.row(n, k, u, None, off, on)
        w.on, w.n, w.k, w.u = on, n, k, u
        return w

    def _k_row(self, i):
        rows = self._part_get("eyring", "rows") or []
        return rows[i] if i < len(rows) else {}

    def _put_row(self, i, key, value):
        rows = [dict(r) for r in self._part_get("eyring", "rows") or []]
        if i < len(rows):
            rows[i] = {k: v for k, v in dict(rows[i], **{key: value}).items() if v is not None}
            self._part_set("eyring", "rows", rows)

    def _put_k(self, i, key, text):
        s = text.strip().replace(",", ".").replace("−", "-")
        v = TABS.parse_num(s) if s else None
        if s and (v is None or v <= 0):
            self.tell(T("uve_bad", t=text), ms=0)
            w = getattr(self.ey_table.rows[i], key)
            return w.setText(w.get())
        self._put_row(i, key, v)

    def add_k_row(self):
        self._part_set("eyring", "rows", [dict(r) for r in self._part_get("eyring", "rows") or []] + [{}])

    def drop_k_row(self, i):
        rows = self._part_get("eyring", "rows") or []
        if i >= len(rows):
            return
        r = rows[i]

        def drop():
            self.st["eyring"] = dict(self.st["eyring"], rows=[x for x in self.st["eyring"]["rows"] if x is not r])
            self.timer.start()
        RM.remove(self, [r], drop, T("uve_row_name", n=i + 1))
        self.sync_soon()

    def _ey_note(self):
        f = self.part
        if self.view() != EYRING:
            return ""
        r = f.ey["res"] if f.ey else None
        out = [str(f.ey["why"])] if f.ey and f.ey["why"] is not None else []
        if f.used and not f.k_unit:
            out.append(T("uve_need_unit"))
        if r is not None:
            out += [note_text(w) for w in r["warnings"]]
            lo, hi = r["T_range"]
            if f.result_lines()[-1][-1]:
                c = lambda v: f"{self._T_out(v):.0f}"                                                     # noqa: E731
                out.append(T("uve_extra", a=c(lo), b=c(hi), u="°C" if f.T_unit() == "C" else "K"))
            if f.source() == "table" and any(p[3] for p in f.used) and not r["weighted"]:
                out.append(T("uve_u_some"))
        return "\n".join(out)

    # -- Abgleich ------------------------------------------------------------------------------------------------------
    def sync_fits(self):
        f, v = self.part, self.view()
        self.sync_rules()
        if v == BIND:
            d = f.bind or {}
            auto = d.get("lam") if d.get("auto") else []
            self.ln_lams.setPlaceholderText(T("uvb_lams_auto", lams=", ".join(core.fmt_lam(x) for x in auto)) if auto else T("auto"))
        unit = "°C" if f.T_unit() == "C" else "K"
        for lb in (self.h_T, self.h_T2):
            lb.setText(f"<i>T</i> [{unit}]")
        self.lb_dG.setText(unit)
        if not self.n_dG.hasFocus():
            self.n_dG.set_value(self._T_out(f.T_dG()), bool(self._part_get("eyring", "T_dG")))
        self.seg_src.set_current(int(f.source() == "table"), tell=False)
        pts = f.points if v == EYRING and f.source() == "fits" else []
        self.h_k.setText("<i>k</i> [s⁻¹]")
        for w, (name, T_K, k, _u, why) in zip(self.ey_fits.set_count(len(pts), [p[0] for p in pts]), pts):
            w.name.setText(core.unit_html(name))
            w.k.setText(up(sig(k)) if k else "–")
            w.k.setToolTip(T(why) if why else "")
            if not w.n.hasFocus():
                w.n.set_value(self._T_out(T_K))
        rows = (self._part_get("eyring", "rows") or []) if v == EYRING and f.source() == "table" else []
        for w, r in zip(self.ey_table.set_count(len(rows)), rows):
            w.on.setChecked(r.get("use", True))
            if not w.n.hasFocus():
                w.n.set_value(self._T_out(r.get("T")))
            w.k.pull()
            w.u.pull()
