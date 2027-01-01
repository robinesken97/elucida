"""elucida/tabs/uvkin_fits.py - Kinetik-Tab: Ansichten „Bindung“ (Titration, 1:1-Bindungskonstante) und „Eyring“ (k gegen T).

`FitPart` hängt am Tab wie `TauPart` am Fluoreszenz-Tab: Daten sammeln, rechnen (`core.uvkin_eval`), Abbildung der Ansicht,
Tabellen, Unterschrift und Methodentext. Zustand nur nach einer Eingabe (alte Projekte bleiben gleich):
`st["binding"]` (Angaben, siehe `uvkin_eval`), `st["eyring"]` = {src: fits | table, unit, T_unit: C | K, T_dG [K], rows: [{T, k, u, use}]},
je Spektrum `v_ul` (kumuliertes Volumen) und `T_K` (Temperatur seiner Reihe)."""
from __future__ import annotations

import html
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QLabel

from elucida.app import style as STYLE
from elucida.app.i18n import T, T_en
from elucida.core import tables as TBL
from elucida.core import uvkin_eval as UE
from elucida.core import uvvis as core
from elucida.core.calc_common import Refused, note_text, pm, sig

BIND, EYRING = "binding", "eyring"
COLORS = ("#000000", "#e8231b", "#1764e8", "#1f9e4a", "#a35ce0")
UP = str.maketrans("0123456789-−", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁻")
K_UNITS = (("s-1", "s⁻¹"), ("min-1", "min⁻¹"), ("h-1", "h⁻¹"), ("M-1 s-1", "M⁻¹ s⁻¹"))


def up(text):
    """„1.2 × 10^-4“ -> „1.2 × 10⁻⁴“ (Karten, Kacheln, Tabellen)."""
    import re
    return re.sub(r"10\^([-−]?\d+)", lambda m: "10" + m.group(1).translate(UP), str(text))


def signed(v):
    """„+0.0004“, „−0.0012“, „0.0000“ ohne Vorzeichen."""
    t = f"{v:+.4f}"
    return t[1:] if float(t) == 0 else t.replace("-", "−")


def ci_text(ci):
    return f"{up(sig(ci[0]))} … {up(sig(ci[1]))}"


class FitPart:
    def __init__(self, tab):
        self.tab, self.bind, self.ey, self.points, self.lacking = tab, None, None, [], []
        self.used, self.k_unit, self.lam = [], None, None

    @property
    def st(self):
        return self.tab.st

    # -- Titration: Daten ---------------------------------------------------------------------------------------
    def entries(self):
        """Zeilen der Titration in Reihenfolge der Zugabe: mit Äquivalenten oder Volumen, sonst ohne Reihe (Zeilen einer
        Zeitreihe gehören nicht dazu). Geordnet nach Äquivalenten, wenn alle welche haben, sonst wie geladen."""
        es = [e for e in self.st["entries"] if e.get("eq") is not None or e.get("v_ul") is not None or not str(e.get("series", "")).strip()]
        return sorted(es, key=lambda e: e["eq"]) if es and all(e.get("eq") is not None for e in es) else es

    def rows(self):
        out = []
        for e in self.entries():
            s = self.tab.sample_of(e) if e.get("use", True) else None
            if s is not None:
                out.append({"e": e, "x": s["x"], "y": s["y"], "v": e.get("v_ul"), "eq": e.get("eq")})
        return out

    def eq_of(self, e):
        """Äquivalente einer Zeile: eingetragen, sonst aus Volumen und Konzentrationen, sonst None."""
        if e.get("eq") is not None or e.get("v_ul") is None or UE.missing(self.st.get("binding")):
            return e.get("eq")
        try:
            H, G = UE.concentrations(self.st["binding"], [e["v_ul"]])
        except Refused:
            return None
        return float(G[0] / H[0])

    def update_bind(self):
        """Rechnen, sobald alles eingetragen ist; `lacking`: Texte der fehlenden Angaben."""
        st, rows, b = self.st, self.rows(), self.st.get("binding") or {}
        self.bind, self.lacking = None, [T(k) for k in UE.missing(b)]
        n = sum(r["v"] is None for r in rows)
        if n:
            self.lacking.append(T("uvb_volumes", n=n))
        if self.lacking or not rows:
            return
        lim = (st["x_min"], st["x_max"]) if not st["x_auto"] else (None, None)
        key = ("uvkin_bind", tuple((r["e"]["file"], r["e"]["idx"], r["v"]) for r in rows), repr(sorted(b.items())), lim)
        self.bind = self.tab.cache(key, lambda: UE.bind(rows, b, *lim))

    def eq_differs(self):
        """Äquivalente im Namen und aus den Volumina widersprechen sich um mehr als 5 %? -> Text oder „“."""
        d = self.bind
        if not d or "eq" not in d:
            return ""
        for r, q in zip(d["rows"], d["eq"]):
            if r["eq"] is not None and abs(r["eq"] - q) > 0.05 * max(abs(r["eq"]), abs(q), 0.05):
                return T("uvb_eq_differs", name=r["e"]["label"], a=f"{r['eq']:g}", b=sig(q))
        return ""

    def bind_spec(self):
        """A(λ) gegen Äquivalente mit dem globalen Fit; solange Angaben fehlen, die Punkte gegen die eingetragenen
        Äquivalente, ohne solche gegen die Nummer der Lösung."""
        tab, st, rows = self.tab, self.st, self.rows()
        self.update_bind()
        if not rows:
            tab.add_note(T("uvb_no_rows"))
            return None
        d, x_title = self.bind, "equivalents"
        if d is None:
            tab.add_note(T("uvb_need", what=", ".join(self.lacking)))
            eq = [r["eq"] for r in rows]
            if any(q is None for q in eq):
                eq, x_title = list(range(1, len(rows) + 1)), "solution no."
            try:
                lam = UE.parse_lams((st.get("binding") or {}).get("lams"))
            except Refused:
                lam = []
            lam = lam if isinstance(lam, list) and lam else UE.auto_lams(rows)
            d = {"eq": np.array(eq, float), "lam": lam, "Y": UE._at(rows, lam) if lam else np.zeros((len(rows), 0)),
                 "shown": range(len(lam)), "res": None, "why": None}
        elif d["why"] is not None:
            tab.add_note(up(d["why"]))
        if "Y" not in d or not len(d["lam"]) or "eq" not in d:
            return None
        if self.eq_differs():
            tab.add_note(self.eq_differs())
        for w in (d["res"] or {}).get("warnings", ()):
            tab.add_note(note_text(w))
        curves = []
        for n, k in enumerate(list(d["shown"])[:UE.MAX_SHOWN]):
            c = COLORS[n % len(COLORS)]
            curves.append({"x": d["eq"], "y": d["Y"][:, k], "color": c, "label": f"{core.fmt_lam(d['lam'][k])} nm", "ls": "none",
                           "marker": "o", "ms": 6})
            if d["res"] is not None:
                xf, yf = UE.model(d, k)
                curves.append({"x": xf, "y": yf, "color": c, "label": None, "tag": f"fit {core.fmt_lam(d['lam'][k])} nm", "ls": "-", "lw": 1.2, "fitted": True})
        cfg = tab.base_cfg()
        xs, ys = (np.concatenate([np.asarray(c[k], float) for c in curves]) for k in "xy")
        px, span = 0.04 * (float(np.ptp(xs)) or 1.0), float(np.ptp(ys)) or 1.0
        cfg["xlim"] = [float(xs.min()) - px, float(xs.max()) + px]
        cfg["ylim"] = [min(0.0, float(ys.min()) - 0.05 * span), st["ymax"] if st["ymax"] > 0 else float(ys.max()) + 0.12 * span]
        cfg["xlabel"], cfg["ylabel"] = x_title, "absorbance"
        cfg["legend"] = cfg["legend_beside"] = True
        cfg["y_axis"] = "numbers"
        return cfg, curves, [], []

    # -- Eyring: Daten ------------------------------------------------------------------------------------------
    def e(self):
        return self.st.get("eyring") or {}

    def source(self):
        """„fits“ (Reihen des Tabs) oder „table“ (eingetragen); ohne Wahl nach dem, was da ist."""
        return self.e().get("src") or ("table" if self.e().get("rows") or not self.tab.series_rows() else "fits")

    def T_unit(self):
        return self.e().get("T_unit") or "C"

    def T_dG(self):
        return self.e().get("T_dG") or 298.15

    def series_T(self, name):
        return next((e["T_K"] for e in self.st["entries"] if str(e.get("series", "")).strip() == name and e.get("T_K")), None)

    def update_eyring(self):
        """Punkte [(Name, T [K] oder None, k oder None, u, Grund des Weglassens)] und Rechnung."""
        pts, self.lacking = [], []
        if self.source() == "fits":
            data, self.lam, _unit = self.tab.trace()
            for name, f in self.tab.fit_series(data).items():
                T_, k = self.series_T(name), f["k"] if f is not None else None
                why = "uve_no_fit" if f is None else "uve_rise" if k <= 0 else "uve_no_T" if not T_ else ""
                pts.append((name, T_, k, None, why))
            unit = "s-1"
        else:
            for i, r in enumerate(self.e().get("rows") or [], 1):
                why = "uve_off" if not r.get("use", True) else "uve_row" if not r.get("T") or not r.get("k") else ""
                pts.append((str(i), r.get("T"), r.get("k"), r.get("u"), why))
            unit = self.e().get("unit")
            if not unit and pts:
                self.lacking.append(T("uve_unit"))
        self.points, self.k_unit = pts, unit
        used = [(p[1], p[2], p[3]) for p in pts if not p[4]]
        self.used = [p for p in pts if not p[4]]
        self.ey = UE.eyring(used, unit, self.T_dG()) if used and unit else None

    def eyring_spec(self):
        tab = self.tab
        self.update_eyring()
        gone = [p for p in self.points if p[4] and p[4] != "uve_off"]
        if gone:
            tab.add_note(T("uve_skipped", what="; ".join(f"{p[0]}: {T(p[4])}" for p in gone)))
        if not self.used or not self.k_unit:
            tab.add_note(T("uve_need_unit") if self.used else T("uve_need_fits" if self.source() == "fits" else "uve_need_rows"))
            return None
        if self.ey["why"] is not None:
            tab.add_note(str(self.ey["why"]))
        from elucida.core.eyring import UNITS, rate
        r = self.ey["res"]
        T_ = np.array([p[1] for p in self.used], float)
        y = np.log(np.array([p[2] for p in self.used], float) * UNITS[self.k_unit] / T_)
        if not np.isfinite(y).all():
            return None
        x = 1000.0 / T_
        curves = [{"x": x, "y": y, "color": "#000000", "label": None, "tag": "ln(k/T)", "ls": "none", "marker": "o", "ms": 6}]
        if r is not None:
            for w in r["warnings"]:
                tab.add_note(note_text(w))
            t = np.linspace(*r["T_range"], 100)
            curves.append({"x": 1000.0 / t, "y": np.log(rate(r, t) * UNITS[self.k_unit] / t), "color": "#e8231b", "label": None,
                           "tag": "fit", "ls": "-", "lw": 1.2, "fitted": True})
        cfg = tab.base_cfg()
        px, py = 0.06 * (float(np.ptp(x)) or 0.1), 0.08 * (float(np.ptp(y)) or 1.0)
        cfg["xlim"], cfg["ylim"] = [float(x.min()) - px, float(x.max()) + px], [float(y.min()) - py, float(y.max()) + py]
        cfg["xlabel"], cfg["ylabel"] = "1/$T$ [10$^{-3}$ K$^{-1}$]", "ln($k$/$T$)"
        cfg["legend"], cfg["y_axis"] = False, "numbers"
        return cfg, curves, [], []

    # -- Ergebnisseite ------------------------------------------------------------------------------------------
    def build_tables(self, layout):
        Q = STYLE.QTY
        grid = lambda n, name, sheet, rich=(): STYLE.name_table(STYLE.summary_grid([""] * n, rich), name, sheet)   # noqa: E731
        self.t_bind, self.t_eps, self.t_bpts = grid(5, "binding", "Binding constant"), grid(4, "binding_epsilon", "Binding epsilon"), \
            grid(9, "binding_points", "Binding solutions")
        self.t_ey, self.t_epts = grid(6, "eyring", "Eyring", (0,)), grid(6, "eyring_points", "Eyring points")
        self.grids = (self.t_bind, self.t_eps, self.t_bpts, self.t_ey, self.t_epts)
        self.heads = {
            self.t_bind: [f"K{Q} [M⁻¹]", T("uvb_ci"), T("uvb_bound"), T("uvb_n"), "RMSD"],
            self.t_eps: ["λ [nm]", f"ε ({T('uvb_free_host')})", f"ε ({T('uvb_complex')})", f"ε ({T('uvb_free_guest')})"],
            self.t_ey: [T("uve_quantity"), T("uve_value"), T("uve_ci"), T("uve_unit_col"), "R²", T("col_warn")],
            self.t_epts: [T("uve_series"), "T [K]", f"k{Q}", f"u{Q}(k{Q})", f"ln(k{Q}/T{Q})", T("col_warn")]}
        for g in self.grids:
            layout.addWidget(g)
        self.lbl_why = QLabel("", wordWrap=True)
        self.lbl_why.setStyleSheet(STYLE.NOTE_CSS)
        layout.addWidget(self.lbl_why)

    def _fill(self, g, heads, rows, hidden=()):
        g.setHorizontalHeaderLabels(heads)
        STYLE.rich_header(g)
        STYLE.fill_summary(g, rows, hidden=hidden)

    def show_tables(self, view):
        for g in self.grids:
            STYLE.fill_summary(g, [])
        self.lbl_why.setText("")
        if view == BIND:
            self._show_bind()
        elif view == EYRING:
            self._show_eyring()
        self.lbl_why.setVisible(bool(self.lbl_why.text()))

    def _show_bind(self):
        d, N = self.bind, STYLE.num
        if d is None or "Y" not in d or "eq" not in d:
            if self.lacking:
                self.lbl_why.setText(T("uvb_need", what=", ".join(self.lacking)))
            return
        r, unit = d["res"], d["b"]["H_unit"]
        f = core.CONC_TO_M[unit]
        if r is not None:
            self.lbl_why.setText("\n".join(note_text(w) for w in r["warnings"]))      # unter der Tabelle: dort ist Platz
            self._fill(self.t_bind, self.heads[self.t_bind],
                       [[N(up(sig(r["K"])), float(r["K"])), ci_text(r["ci"]), N(f"{100 * r['bound'].max():.0f}", 100 * float(r["bound"].max())),
                         f"{r['n']} × {r['m']}", N(up(sig(r["rmsd"], 2)), r["rmsd"])]])
            if d["b"].get("d"):
                self._fill(self.t_eps, self.heads[self.t_eps],
                           [[core.fmt_lam(d["lam"][k])] + [N(f"{core.round_half_up(v):.0f}".replace("-", "−"), float(v)) for v in r["coef"][:, k]]
                            + [""] * (3 - len(r["coef"])) for k in d["shown"]], hidden=() if r["guest"] else (3,))
        else:
            lim = UE.limit(d)
            self._fill(self.t_bind, self.heads[self.t_bind],
                       [[N(up(lim) if lim else "–", lim or ""), "–", "–", f"{len(d['V'])} × {len(d['lam'])}", "–"]],
                       hidden=(1, 2, 4))
            self.lbl_why.setText(up(d["why"]))
        k = list(d["shown"])[0]
        lam, u = core.fmt_lam(d["lam"][k]), core.unit_text(unit)
        self._fill(self.t_bpts, [T("ov_name"), "V [µL]", f"{T('uvb_h_t')} [{u}]", f"{T('uvb_g_t')} [{u}]", T("uvtit_eq_col"), T("uvb_bound"),
                                 f"A ({lam} nm)", f"Fit ({lam} nm)", T("uvb_resid")],
                   [[x["e"]["label"], N(f"{v:g}", v), N(sig(h / f), h / f), N(sig(g / f), g / f), N(sig(q), q),
                     N(f"{100 * r['bound'][i]:.0f}", 100 * float(r["bound"][i])) if r else "–", N(f"{d['Y'][i, k]:.3f}", d["Y"][i, k]),
                     N(f"{r['fit'][i, k]:.3f}", r["fit"][i, k]) if r else "–",
                     N(signed(r["resid"][i, k]), r["resid"][i, k]) if r else "–"]
                    for i, (x, v, h, g, q) in enumerate(zip(d["rows"], d["V"], d["H"], d["G"], d["eq"]))], hidden=() if r else (5, 7, 8))

    def result_lines(self):
        """[(Name, „88.0 ± 1.2 kJ mol⁻¹“, extrapoliert?)] der Karte und der Tabelle."""
        r = self.ey["res"] if self.ey else None
        return [(n, pm(v, u, unit), v, u, unit, ex) for n, v, u, unit, ex in UE.pm_parts(r, self.T_dG())] if r is not None else []

    def _show_eyring(self):
        N, Q = STYLE.num, STYLE.QTY
        rows = []
        for n, text, v, u, unit, ex in self.result_lines():
            name = f"Δ{n}{Q}‡" + (f" ({self.T_dG():g} K)" if n == "G" else "")
            val = text[:-len(unit)].strip().split(" ± ")
            rows.append([name, N(val[0], v), "± " + val[1] if len(val) > 1 else "–", unit, "", N(T("uve_extrapolated"), T_en("uve_extrapolated")) if ex else ""])
        if rows:
            rows[0][4] = core.r2_text(self.ey["res"]["r2"])
            self.lbl_why.setText("\n".join(note_text(w) for w in self.ey["res"]["warnings"]))
            self._fill(self.t_ey, self.heads[self.t_ey], rows)
        elif self.ey is not None and self.ey["why"] is not None:
            self.lbl_why.setText(str(self.ey["why"]))
        if self.points and self.k_unit:
            from elucida.core.eyring import UNITS
            u = dict(K_UNITS)[self.k_unit]
            h = list(self.heads[self.t_epts])
            h[2], h[3] = f"k [{u}]", f"u{Q}(k{Q}) [{u}]"
            self._fill(self.t_epts, h, [
                [name, N(f"{T_:.2f}", T_) if T_ else "–", N(up(sig(k)), k) if k else "–", N(up(sig(su, 2)), su) if su else "–",
                 N(f"{np.log(k * UNITS[self.k_unit] / T_):.3f}".replace("-", "−"), float(np.log(k * UNITS[self.k_unit] / T_))) if T_ and k and k > 0 else "–",
                 N(T(why), T_en(why)) if why else ""] for name, T_, k, su, why in self.points],
                hidden=() if any(p[3] for p in self.points) else (3,))

    def kpis(self, view):
        if view == BIND:
            d = self.bind
            if d is None or not UE.k_text(d):
                return [(f"K{STYLE.QTY}", "–")] if d is not None else []
            out = [(f"K{STYLE.QTY}", up(UE.k_text(d)).replace(" … ", "–") + " M⁻¹")]
            return out + ([(T("uvb_ci_short"), ci_text(d["res"]["ci"]))] if d["res"] else [])
        return [(f"Δ{n}{STYLE.QTY}‡", text) for n, text, *_ in self.result_lines()[:2]]

    # -- Unterschrift, Methodentext, Dateien ------------------------------------------------------------------------
    def _guest(self):
        return (self.st.get("cap_reagent") or "").strip()

    def caption(self, name, view):
        n = "<b>" + html.escape(name) + "</b>"
        if view == EYRING:
            from elucida.si.lines import methods_html
            r = self.ey["res"] if self.ey else None
            what = "second-order" if (self.k_unit or "").startswith("M-1") else "first-order"
            h = f"Eyring plot of the {what} rate constants of {n}" + self.tab._cap_tail()
            if r is None:
                return h + "."
            lo, hi = r["T_range"]
            return h + f" between {lo:.0f} and {hi:.0f} K; line: linear least-squares fit" + methods_html(
                " (" + ", ".join(f"Δ`{q}`‡ = {pm(v, u, unit.replace('⁻¹', '-1'))}" for q, v, u, unit, _x in UE.pm_parts(r))
                    + ("; ±: 95% confidence interval" if any(p[2] and np.isfinite(p[2]) for p in UE.pm_parts(r)) else "") + ").")
        from elucida.si.lines import chem_html, methods_html
        d = self.bind
        lam = [core.fmt_lam(d["lam"][k]) for k in d["shown"]] if d and d.get("lam") and "shown" in d else []
        at = (" and ".join([", ".join(lam[:-1]), lam[-1]] if len(lam) > 1 else lam) + " nm") if lam else ""
        g = chem_html(self._guest()) or "guest"
        h = f"Absorbance of {n}" + (f" at {at}" if at else "") + self.tab._cap_tail() + f" against the equivalents of {g} added"
        if d and d["res"] is not None:
            r = d["res"]
            h += methods_html(f"; lines: {'global ' if r['m'] > 1 else ''}fit to the 1:1 binding model (`K` = {sig(r['K'])} M-1, 95% interval "
                              f"{sig(r['ci'][0])} to {sig(r['ci'][1])} M-1)")
        return h + "."

    def methods(self, view):
        """Text mit Größen-Markierung `x`."""
        if view == BIND:
            return UE.binding_methods(self.bind, self._guest(), marked=True) if self.bind else ""
        from elucida.core import eyring as EY
        r = self.ey["res"] if self.ey else None
        if r is None:
            return ""
        head = ""
        if self.source() == "fits":
            lam, win = core.fmt_lam(self.lam), self.st["win"]
            head = ("First-order rate constants were obtained at each temperature by a least-squares fit of "
                    + ("`A`(`t`) = A_∞ + (A_0 − A_∞)·exp(−`k`·`t`)" if self.st.get("fit_end") else "`A`(`t`) = A_0·exp(−`k`·`t`)") + " to "
                    + (f"the maximum absorbance within {lam} ± {win:g} nm" if win > 0 else f"the absorbance at {lam} nm") + " as measured. ")
        import re
        t = EY.methods_text(r, (self.T_dG(),), marked=True).replace("TΔS‡", "`T`ΔS‡")
        return head + re.sub(r"Δ([HSG])‡", r"Δ`\1`‡", t)

    def ready(self, view):
        """Ergebnis (auch eine Schranke) da, das neben der gezeigten Ansicht in SI und Export gehört?"""
        if view == BIND:
            if UE.missing(self.st.get("binding")):
                return False
            self.update_bind()
            return bool(self.bind) and (self.bind["res"] is not None or bool(UE.limit(self.bind)))
        if not self.st.get("eyring"):
            return False
        self.update_eyring()
        return bool(self.ey) and self.ey["res"] is not None

    def write(self, base, views):
        """Rohwerte je Auswertung: <base>_binding.csv, <base>_eyring.csv."""
        out, base = [], Path(base)
        if BIND in views and self.bind and "eq" in self.bind:
            d, r = self.bind, self.bind["res"]
            head = ["name", "added volume [µL]", "host [M]", "guest [M]", "equiv", "bound fraction"]
            for v in d["lam"]:
                head += [f"A ({core.fmt_lam(v)} nm)", f"fit ({core.fmt_lam(v)} nm)"]
            rows = [[x["e"]["label"], d["V"][i], d["H"][i], d["G"][i], d["eq"][i], r["bound"][i] if r else None]
                    + [z for k in range(len(d["lam"])) for z in (d["Y"][i, k], r["fit"][i, k] if r else None)] for i, x in enumerate(d["rows"])]
            out.append(TBL.write_csv(base.with_name(base.name + "_binding.csv"), head, rows))
        if EYRING in views and self.points and self.k_unit:
            out.append(TBL.write_csv(base.with_name(base.name + "_eyring.csv"), ["series", "T [K]", f"k [{self.k_unit}]", f"u(k) [{self.k_unit}]", "used"],
                                     [[n, T_, k, u, "no" if why else "yes"] for n, T_, k, u, why in self.points]))
        return out
