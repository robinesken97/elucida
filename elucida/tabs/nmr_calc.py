"""elucida/tabs/nmr_calc.py - NMR-Tab: qNMR, Evans-Methode und DOSY (`CalcPart`).

Hängt am Tab wie `PhiPart` an der Fluoreszenz, rechnet aber allein aus dem Zustand (`core.nmr_calc_eval`): SI, Methodentext, Excel
und CSV brauchen die Seite „Rechnungen“ nicht. Bedienung in `tabs/nmr_calc_panel.py`."""
from __future__ import annotations

import html
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure as MplFigure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGroupBox, QHeaderView, QLabel, QScrollArea, QVBoxLayout, QWidget

from elucida.app import style as STYLE
from elucida.app.canvas_theme import register as register_canvas
from elucida.app.i18n import T, T_en
from elucida.core import evans as EV
from elucida.core import nmr_calc_eval as NCE
from elucida.core import tables as TBL
from elucida.core import tddft as X
from elucida.core import uvvis as core
from elucida.core.calc_common import note_text, plain, pm, sig
from elucida.si import lines as SI
from elucida.si import presets as PRE
from elucida.tabs import base as TABS
from elucida.tabs import nmr_calc_trace as TRACE
from elucida.tabs.uvkin_fits import up

TITLES = {"qnmr": "nc_qnmr", "evans": "nc_evans", "dosy": "nc_dosy"}
DOSY_STEM = "_DOSY"
WHAT = {"qnmr": "quantitative NMR", "evans": "Evans method", "dosy": "diffusion NMR"}


class TraceGrid(STYLE.FitGrid):
    """Eingaben, Korrekturen und Annahmen: Größe und Wert nach Inhalt, die Erläuterung bricht um statt waagrecht zu rollen."""

    def __init__(self):
        super().__init__(0, 3)
        for c in range(3):
            self.setItemDelegateForColumn(c, STYLE.RichDelegate(self, STYLE.sci))
        self.verticalHeader().setVisible(False)
        self.setEditTriggers(self.EditTrigger.NoEditTriggers)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setProperty("rows_fit", True)
        self.hide()

    def fit(self):
        hh = self.horizontalHeader()
        hh.setSectionResizeMode(QHeaderView.Fixed)
        need = [max(hh.sectionSizeHint(c), self.sizeHintForColumn(c)) for c in range(3)]
        spare = max(0, self.viewport().width() - sum(need)) // 3
        a, b = need[0] + spare, need[1] + spare
        for c, w in enumerate((a, b, max(160, self.viewport().width() - a - b))):
            hh.resizeSection(c, w)
        STYLE.wrap_rows(self, 2, self.rowCount())
        self._rows_h = self.height()


class CalcPart:
    def __init__(self, tab):
        self.tab, self._cache, self.F, self.shown = tab, {}, None, "qnmr"

    # -- Zustand ------------------------------------------------------------------------------------------------------
    @property
    def st(self):
        return self.tab.st

    def ser_spectra(self):
        """Verarbeitete Stufen der Pseudo-2D-Messung (`bruker_dosy.spectra`) oder None."""
        from elucida.formats import bruker_dosy as BD
        d = self.part("dosy")
        try:
            return BD.spectra(d["ser"], d.get("proc")) if d.get("ser") else None
        except (OSError, ValueError):
            return None

    def part(self, key):
        return self.st.get(key) or {}

    def present(self):
        return NCE.present(self.st)

    def compound(self):
        return getattr(self.tab.main, "compound", None) or {}

    def M(self):
        return self.compound().get("mw") or None

    # -- Spektrum -------------------------------------------------------------------------------------------------------
    def own(self):
        """Eigene 1D-Spektren, deren Flächen und Lagen sich rechnen lassen."""
        return [s for s in self.tab.spectra() if s.get("source") == "bruker" and s.get("proc") and s.get("kind", "1D") == "1D"]

    def find(self, uid):
        return next((s for s in self.own() if s["uid"] == uid), None)

    def name_of(self, uid):
        """Name eines Spektrums (Ordner der Messung) oder leer."""
        s = self.find(uid) if uid else None
        return Path(s.get("bruker") or s.get("file") or "").name if s else ""

    def ref(self, uid):
        """Referenzierung (ppm) eines Spektrums: gespeichert sind Bereiche auf der unkalibrierten Achse."""
        return ((self.find(uid) or {}).get("proc") or {}).get("ref") or 0.0

    def spectrum(self, uid):
        """Angaben für `nmr_calc_eval.qnmr` oder None (entfernt, nicht lesbar)."""
        from elucida.core import nmr_analysis as NA
        s = self.find(uid)
        if s is None:
            return None
        try:
            ds = self.tab.raw_ds(s)
            c = self.tab.raw_y(s, ds)
            y = c["y"]
        except (OSError, ValueError):
            return None
        from elucida.tabs.nmr import own_release, proc_item      # hier: nmr importiert dieses Modul
        return dict(proc=proc_item(s, ds, c), described=own_release(s) is None, areas=lambda r: NA.integrate(y, ds["ax"], r), windows=self.tab.solvent_ranges(s, ds), repeat=self.repeat(s),
                    nucleus=ds["nucleus"], phase=bool(s["proc"].get("phase_ok")))

    @staticmethod
    def repeat(s):
        """AQ + D1 [s] aus den Parametern der Messung, None wenn eines fehlt."""
        p = s.get("params") or {}
        aq, d1 = p.get("aq"), p.get("d1")
        return float(aq) + float(d1) if isinstance(aq, (int, float)) and isinstance(d1, (int, float)) else None

    def ser_data(self, d):
        """(Gradienten, Intensitäten, Namen) der Pseudo-2D-Messung oder None."""
        from elucida.formats import bruker_dosy as BD
        try:
            return BD.intensities(d)
        except (OSError, ValueError):
            return None

    # -- Rechnung ---------------------------------------------------------------------------------------------------------
    def result(self, key):
        """Ergebnis einer Rechnung (`nmr_calc_eval`), None ohne Angaben."""
        if not NCE.has(self.st, key):
            return None
        p = self.part(key)
        sp = self.spectrum(p.get("uid")) if key == "qnmr" and p.get("uid") else None
        stamp = (repr(p), self.M(), repr((self.find(p.get("uid")) or {}).get("proc")), sp is None, repr(sp and (sp["windows"], sp["repeat"])))
        if self._cache.get(key, (None,))[0] != stamp:
            if key == "evans":
                d = NCE.evans(p, self.M())
            elif key == "qnmr":
                d = NCE.qnmr(p, self.M(), sp)
                if sp is not None and not sp["phase"] and d["res"] is not None:
                    d["notes"].append(("calc_nc_phase", {}))
            else:
                d = NCE.dosy(p, self.ser_data(p) if p.get("ser") else None)
            self._cache[key] = stamp, d
        return self._cache[key][1]

    def notes(self, key):
        """Was fehlt oder zu beachten ist (Sprache der Oberfläche)."""
        d = self.result(key)
        if d is None:
            return []
        if d["lacking"]:
            p = self.part(key)
            if d["lacking"] == ["nc_l_tau"] and p.get("d16"):
                return [T("nc_need", what=T("nc_l_tau")) + " " + T("nc_tau_d16", v=f"{p['d16']:g}")]
            return [T("nc_need", what=", ".join(T(k) for k in d["lacking"]))]
        out = [str(d["why"])] if d["why"] is not None else []
        for n in d["notes"]:
            t = note_text(n[:2])
            out.append(f"{n[2]}: {t}" if len(n) > 2 and n[2] else t)
        for f in d.get("fits") or ():
            if "why" in f:
                out.append(f"{f['name']}: {f['why']}")
        return [up(t[:1].upper() + t[1:]) for t in dict.fromkeys(out)]

    def headline(self, key):
        """Das Ergebnis in einer Zeile für die Karte."""
        r = (self.result(key) or {}).get("res")
        if r is None:
            return ""
        if key == "evans":
            return f"µ_eff = {pm(r['mu_eff'], r['u_mu'], 'µ_B')}"
        if key == "qnmr":
            return self._pct(r["value"], r["u"])
        return "<br>".join(up(f"D = {self._D(f)}") for f in r["fits"][:4]) + ("<br>…" if len(r["fits"]) > 4 else "")

    @staticmethod
    def _pct(v, u):
        t = pm(100 * v, u and 100 * u, n=4)
        return f"({t}) %" if u else f"{t} %"

    @staticmethod
    def _D(f):
        return pm(f["D"], f["t"] * f["se"], "m² s⁻¹")

    # -- Tabellen: [(Name der Datei, Blatt, Kopf, Zeilen)], Zahlen tragen ihren Rohwert -----------------------------------
    def tables(self, key, t=T):
        d = self.result(key)
        if d is None or d["res"] is None and not d.get("fits"):
            return []
        p = self.part(key)
        return getattr(self, "_table_" + key)(d, p, t) + ([TRACE.table(key, p, d, self, t)] if d["res"] is not None else [])

    def _table_evans(self, d, e, t):
        r, N = d["res"], STYLE.num
        i, rows = r["inputs"], []
        add = lambda q, v, raw=None: rows.append([q, v if raw is None else N(v, raw)])                        # noqa: E731
        add("Δν [Hz]", pm(i["dnu"], e.get("u_dnu"), n=4), i["dnu"])
        add("c [mmol L⁻¹]", sig(r["c_mol_L"] * 1e3, 4), r["c_mol_L"] * 1e3)
        add("χ_M [cm³ mol⁻¹]", up(pm(r["chi_M"], r["u_chi_M"])), r["chi_M"])
        if "chi_dia" in i:
            src = e.get("source")
            add("χ_dia [cm³ mol⁻¹]", up(plain(i["chi_dia"])) + (f", {t('nc_s_' + src)}" if src else ""), i["chi_dia"])
            add("χ_para [cm³ mol⁻¹]", up(pm(r["chi_para"], r["u_chi_para"])), r["chi_para"])
        else:
            add("χ_dia", t("nc_q_dia_none"))
        add("χT [cm³ K mol⁻¹]", pm(r["chiT"], None), r["chiT"])
        add("µ_eff [µ_B]", pm(r["mu_eff"], r["u_mu"]), r["mu_eff"])
        if d["n"] is not None:
            add(t("nc_q_so", n=f"{d['n']:g}") + " [µ_B]", sig(EV.spin_only(d["n"])), EV.spin_only(d["n"]))
        return [("Evans", "Evans", [t("nc_col_q"), t("nc_col_v")], rows)]

    def _table_qnmr(self, d, q, t):
        r, N, raw, ref = d["res"], STYLE.num, bool(q.get("uid")), self.ref(q.get("uid"))
        what = t("nc_purity" if r["kind"] == "purity" else "nc_yield") + " [%]"
        where = lambda a, b: [NCE.ppm(a, b, ref)] if raw else []                                              # noqa: E731
        I = d["I"]
        rel = lambda v: N(sig(v / I[0], 4), v / I[0])              # noqa: E731  bezogen auf den Standard: die rohe Fläche hat keine Einheit
        rows = [[q.get("s_name") or t("nc_standard"), *where(q.get("s_lo", 0), q.get("s_hi", 0)), f"{r['N_s']:g}", rel(I[0]), "–"]]
        for k, (s, v) in enumerate(zip(q["sig"], r["each"]), 1):
            rows.append([s.get("name") or t("nc_signal_n", n=k), *where(s.get("lo", 0), s.get("hi", 0)), f"{s['N']:g}", rel(I[k]),
                         N(sig(100 * v, 4), 100 * v)])
        gap = [""] * (len(rows[0]) - 2)
        rows.append([t("nc_mean") if len(r["each"]) > 1 else t("nc_result"), *gap, N(pm(100 * r["value"], r["u"] and 100 * r["u"], n=4), 100 * r["value"])])
        if r["kind"] == "yield":
            rows.append([t("nc_amount"), *gap, N(sig(r["n_mmol"], 4), r["n_mmol"])])
        return [("qNMR", "qNMR", [t("nc_col_signal"), *([t("nc_col_range")] if raw else []), t("nc_N"), t("nc_col_I"), what], rows)]

    def _table_dosy(self, d, p, t):
        N, rows, pts = STYLE.num, [], []
        r_h = any(f.get("rh") for f in d["fits"])
        for f in d["fits"]:
            if "why" in f:
                rows.append([f["name"], "–", "–", *(["–"] if r_h else []), "–", "–"])
            else:
                u = f["t"] * f["se"]
                rows.append([f["name"], N(pm(f["D"] * 1e10, u * 1e10), f["D"] * 1e10), *(
                    [N(pm(f["rh"][0] * 1e10, f["rh"][1] * 1e10), f["rh"][0] * 1e10)] if r_h else []),
                    N(f"{100 * f['left']:.0f}", 100 * f["left"]), N(core.r2_text(f["r2"]), f["r2"]), t("nc_bent") if f["curved"] else ""])
            g = np.sort(f["g"], kind="stable") if "D" in f else f["g"]          # der Fit ordnet nach b, also nach g
            for k in range(len(f["b"])):
                fit = f["fit"][k] if "why" not in f else None
                pts.append([f["name"], N(sig(g[k], 4), float(g[k])), N(sig(f["b"][k], 4), float(f["b"][k])), N(sig(f["I"][k], 5), float(f["I"][k])),
                            N(sig(fit, 5), float(fit)) if fit is not None else "–"])
        head = [t("nc_col_signal"), "D [10⁻¹⁰ m² s⁻¹]", *(["r_H [Å]"] if r_h else []), t("nc_col_left"), "R²", t("nc_col_note")]
        return [("DOSY", "DOSY", head, rows),
                ("DOSY_points", "DOSY points", [t("nc_col_signal"), "g [T m⁻¹]", "b [s m⁻²]", "I", "I (fit)"], pts)]

    # -- Abbildung der DOSY-Abfälle ------------------------------------------------------------------------------------------
    def cfg(self, style=None):
        """Einstellungen wie `FigureTab.base_cfg` mit dem Textformat des NMR-Tabs; style: Bildstil der SI."""
        main = self.tab.main
        cfg = core.deep_merge(core.DEFAULTS, {})
        cfg["_base_dir"] = Path.home()
        if style:
            core.apply_export_size(cfg, *PRE.size_cm(style, *(v * 2.54 for v in core.DEFAULTS["figsize_in"])))
        core.apply_text_format(cfg, main.text_format("nmr"))
        fmt = main.__dict__.get("_fmt_override") or main.export_fmt()
        fmts = [e for e in ("pdf", "svg", "png") if fmt.get(e)] or ["pdf"]
        if style:
            PRE.fit_cfg(cfg, style)
            fmts += PRE.more_formats(style)
        cfg["_main_fmt"], cfg["extra_formats"] = fmts[0], fmts[1:]
        return cfg

    def build(self, fig, style=None):
        """I/I0 gegen b mit den angepassten Abfällen. -> F oder None"""
        r = (self.result("dosy") or {}).get("res")
        if r is None:
            return None
        cfg, curves, low = self.cfg(style), [], 0.0
        for k, f in enumerate(r["fits"]):
            col = TABS.PALETTE[k % len(TABS.PALETTE)]
            y = f["I"] / f["I0"]
            low = min(low, float(y.min()))
            curves.append({"x": f["b"] / 1e9, "y": y, "color": col, "label": f["name"], "ls": "none", "marker": "o", "ms": 5, "uid": f"dosy{k}"})
            x = np.linspace(0, float(f["b"].max()), 200)
            curves.append({"x": x / 1e9, "y": np.exp(-f["D"] * x), "color": col, "label": None, "ls": "-", "lw": 1.2, "aux": True})
        cfg["xlim"] = [0.0, 1.04 * float(r["b"].max()) / 1e9]
        cfg["ylim"] = [1.1 * low, 1.12]
        cfg["xlabel"] = "$\\mathit{b}$ [10$^{9}$ s m$^{−2}$]"
        cfg["ylabel"] = "$\\mathit{I}$/$\\mathit{I}_{0}$"
        cfg["legend"] = len(r["fits"]) > 1
        core.setup_fonts(plt, cfg)
        F = X.SimpleFigure(plt, cfg, curves, [], {}, fig=fig)
        TABS.apply_lines(fig, self.tab.main.text_format("nmr"))
        return F

    def offscreen(self):
        fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        FigureCanvasAgg(fig)
        style = PRE.for_tab(PRE.active(), "nmr") if PRE.active() else None
        F = self.build(fig, style)
        if F is not None and style:
            PRE.finish(fig, style)
            PRE.raster(F, style)
        return F

    def caption(self, name):
        r = self.result("dosy")["res"]
        fits = r["fits"]
        vals = "; ".join((f"{html.escape(f['name'])}: " if len(fits) > 1 else "") + f"<i>D</i> = {pm(f['D'], f['t'] * f['se'], 'm2 s-1')}" for f in fits)
        from elucida.si.lines import methods_html
        from elucida.core.nmr_nuclei import sup
        vals = methods_html(vals).replace("&lt;i&gt;", "<i>").replace("&lt;/i&gt;", "</i>").replace("m2 ", "m<sup>2</sup> ")
        return (f"{sup(r['nucleus'])} diffusion NMR of <b>{html.escape(name)}</b>: signal intensity against the diffusion weighting <i>b</i>, "
                f"divided by the fitted intensity at <i>b</i> = 0; lines: monoexponential fits. {vals} (95% confidence intervals of the fits).")

    # -- SI, Methodentext, Dateien ---------------------------------------------------------------------------------------------
    def si_keys(self):
        return [k for k in self.present() if NCE.in_si(self.st, k) and (self.result(k) or {}).get("res") is not None]

    def methods(self, key):
        """Englischer Methodentext (mit Markierung)."""
        p, d = self.part(key), self.result(key)
        nuc, where = "1H", None
        if key == "qnmr" and p.get("uid") and d and d["res"]:
            s, ref = self.spectrum(p["uid"]), self.ref(p["uid"])
            nuc = s["nucleus"] if s else nuc
            rs = [NCE.ppm(x["lo"], x["hi"], ref) for x in p["sig"]]
            where = NCE.ppm(p["s_lo"], p["s_hi"], ref), " and ".join([", ".join(rs[:-1])] * (len(rs) > 1) + rs[-1:])
        out = NCE.methods(key, p, d, self.compound().get("name") or "", nuc, where)
        sp = self.spectrum(p["uid"]) if where else None
        if sp is not None and not sp["described"]:            # steht sonst im Absatz des Spektrums
            from elucida.core import nmr_methods as NMM
            out = out.replace("\n\n", " " + " ".join(NMM.processing(sp["proc"])) + "\n\n", 1)
        return out

    def methods_text(self):
        """Methodentexte aller Rechnungen, die in die SI gehen."""
        return "\n\n".join(self.methods(k) for k in self.si_keys())

    def blocks(self, key, out_dir):
        """Word-Blöcke einer Rechnung: Abbildung (DOSY) und Tabelle, ohne Überschrift."""
        from elucida.app.exporting import grid_table, table_blocks
        name, out = self.tab.compound_name(), []
        if key == "dosy":
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            svg = Path(out_dir) / f"{core.safe_name(name or 'X')}_nmr{DOSY_STEM}.svg"
            out += [TABS.si_image(self.offscreen(), svg), ("figcap", self.caption(name))]
        title = {"qnmr": "Quantitative NMR results for", "evans": "Magnetic susceptibility in solution (Evans method) of",
                 "dosy": "Diffusion coefficients of"}[key]
        tabs, d = self.tables(key, T_en), self.result(key)
        said = STYLE.sci(TRACE.meaning(key, d, T_en))
        for k, (_n, _s, head, rows) in ((0, tabs[0]), (1, tabs[-1]))[:2 if NCE.inputs_in_si(self.st, key) else 1]:
            what = f"{title} <b>{html.escape(name)}</b>. {said}" if k == 0 else f"Inputs, corrections and assumptions for the {WHAT[key]} of <b>{html.escape(name)}</b>."
            out += table_blocks(grid_table(what, head, rows))
        return out

    def si_parts(self, out_dir):
        """[(Rechnung, Überschrift, Blöcke)] für die SI."""
        return [(k, NCE.HEADS[k], self.blocks(k, out_dir)) for k in self.si_keys()]

    def sheets(self, keys=None):
        """[(Name, Blatt, Kopf, Zeilen)] aller Ergebnistabellen (englisch); auch, was nicht in die SI geht."""
        return [x for k in (self.present() if keys is None else keys) for x in self.tables(k, T_en)]

    def export_to(self, base, keys=None, figure=True):
        """Je Tabelle <base>_<Name>.csv (Rohwerte), alle zusammen <base>_tables.xlsx (Zahlen wie angezeigt), dazu die DOSY-Abbildung."""
        from elucida.app.exporting import save_figure
        from elucida.si import excel as XL
        base, sheets = Path(base), self.sheets(keys)
        raw = lambda c: getattr(c, "raw", c)                                                                   # noqa: E731
        out = [TBL.write_csv(base.with_name(f"{base.name}_{n}.csv"), h, [[raw(c) for c in r] for r in rows]) for n, _s, h, rows in sheets]
        if sheets:
            out.append(XL.write_tables(base.with_name(base.name + "_tables.xlsx"), [(s, h, [[str(c) for c in r] for r in rows]) for _n, s, h, rows in sheets]))
        F = self.offscreen() if figure and "dosy" in (self.present() if keys is None else keys) else None
        if F is not None:
            out += save_figure(F, base.with_name(base.name + DOSY_STEM), csv=False)
        return [Path(p) for p in out]

    def copy_figure(self, tmp):
        """DOSY-Abbildung zum Kopieren -> (SVG, PNG) oder None."""
        F = self.offscreen()
        if F is None:
            return None
        img = TABS.si_image(F, Path(tmp) / f"nmr{DOSY_STEM}.svg")
        return img[4], img[1]

    # -- Seite --------------------------------------------------------------------------------------------------------------------
    def build_page(self):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        v = QVBoxLayout(body)
        v.setContentsMargins(14, 0, 14, 0)
        v.setSpacing(12)
        self.g_res = QGroupBox(T("nc_qnmr"))
        g = QVBoxLayout(self.g_res)
        g.setContentsMargins(*STYLE.CARD_MARGINS)
        g.setSpacing(8)
        self.fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        self.canvas = register_canvas(FigureCanvasQTAgg(self.fig))
        self.host = TABS.CanvasHost(self.canvas, self.fig, margin=0)
        self.host.setMinimumHeight(380)
        g.addWidget(self.host)
        self.sfig = MplFigure(figsize=(10, 2.4), dpi=TABS.PREVIEW_DPI)          # erste Stufe der Messung, Bereiche farbig
        self.scanvas = register_canvas(FigureCanvasQTAgg(self.sfig))
        self.shost = TABS.CanvasHost(self.scanvas, self.sfig, margin=0)
        self.shost.setMinimumHeight(190)
        self.shost.setToolTip(T("nc_drag_tip"))
        g.addWidget(self.shost)
        self.grids = {}
        for k, n in (("qnmr", 5), ("evans", 2), ("dosy", 6)):
            self.grids[k] = STYLE.name_table(STYLE.summary_grid([""] * n), T("nc_evans_short" if k == "evans" else "nc_" + k), T("nc_evans_short" if k == "evans" else "nc_" + k), csv=True)
            g.addWidget(self.grids[k])
        for c in (0, 1):
            self.grids["evans"].setItemDelegateForColumn(c, STYLE.RichDelegate(self.grids["evans"], STYLE.sci))
        for t in self.grids.values():                         # Zellen mittig, Linien zeichnet die Zelle: wie alle Tabellen
            STYLE.center_cells(t)
            t.setShowGrid(False)
            t.setWordWrap(False)
        self.formula = QLabel("", wordWrap=True)
        self.formula.setTextFormat(Qt.RichText)
        self.formula.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.said = QLabel("", wordWrap=True, textFormat=Qt.RichText)
        g.addWidget(self.said)
        self.lbl = QLabel("", wordWrap=True, textFormat=Qt.RichText)     # mehrzeilig erkennt Qt HTML nicht von selbst
        g.addWidget(self.lbl)
        v.addWidget(self.g_res)
        self.g_in = QGroupBox(T("nc_trace"))
        STYLE.rule_titles(self.g_res)
        STYLE.rule_titles(self.g_in)
        i = QVBoxLayout(self.g_in)
        i.setContentsMargins(*STYLE.CARD_MARGINS)
        i.setSpacing(8)
        i.addWidget(self.formula)
        self.trace = STYLE.name_table(TraceGrid(), T("nc_trace"), T("nc_trace"), csv=True)
        STYLE.center_cells(self.trace)
        self.trace.setShowGrid(False)
        i.addWidget(self.trace)
        v.addWidget(self.g_in)
        self.g_met = QGroupBox(T("nc_method"))
        m = QVBoxLayout(self.g_met)
        m.setContentsMargins(12, 0, 12, 10)
        self.met = QLabel("", wordWrap=True)
        self.met.setTextFormat(Qt.RichText)
        self.met.setTextInteractionFlags(Qt.TextSelectableByMouse)
        m.addWidget(self.met)
        v.addWidget(self.g_met)
        v.addStretch(1)
        area.setWidget(body)
        self.page = area
        return area

    def draw_first(self):
        """Spektrum bei kleinstem Gradienten mit den Integrationsbereichen; Ziehen fügt einen Bereich hinzu. -> gezeichnet?"""
        from matplotlib.widgets import SpanSelector
        r, d = self.ser_spectra(), self.part("dosy")
        if r is None:
            return False
        ref, y, cfg = d.get("ref") or 0.0, r["rows"][r["first"]], self.cfg()
        x = r["ax"] + ref
        self.sfig.clear()
        ax = self.sfig.add_axes([0.02, 0.27, 0.96, 0.7])
        with plt.rc_context({"font.family": cfg["font"]} if cfg.get("font") else {}):
            ax.plot(x, y, "-", color="black", lw=0.8)
            for k, (lo, hi) in enumerate(d.get("ranges") or []):
                ax.axvspan(lo + ref, hi + ref, color=TABS.PALETTE[k % len(TABS.PALETTE)], alpha=0.2, lw=0)
            rs = d.get("ranges") or []
            a, b = (min(p[0] for p in rs), max(p[1] for p in rs)) if rs else (float(r["ax"][-1]), float(r["ax"][0]))
            pad = 0.05 * (b - a) + 0.2 if rs else 0.0
            ax.set_xlim(b + pad + ref, a - pad + ref)
            ax.set_yticks([])
            for s in ("top", "left", "right"):
                ax.spines[s].set_visible(False)
            ax.tick_params(labelsize=13)
            ax.set_xlabel("$\\mathit{δ}$ [ppm]", fontsize=14)

        def done(lo, hi):
            if hi - lo > 1e-3:
                self.tab.dosy_range(sorted((round(lo - ref, 4), round(hi - ref, 4))))
        self._span = SpanSelector(ax, done, "horizontal", useblit=False, props=dict(alpha=0.3, facecolor=TABS.PALETTE[len(d.get("ranges") or []) % len(TABS.PALETTE)]))
        self.scanvas.draw_idle()
        return True

    def show(self, key=None):
        """Seite auf eine Rechnung stellen und mit dem Zustand abgleichen."""
        self.shown = key or self.shown
        k = self.shown
        self.g_res.setTitle(T(TITLES[k]))
        STYLE._group_titles.place(self.g_res)
        tabs, r = self.tables(k), (self.result(k) or {}).get("res")
        for name, g in self.grids.items():
            if name != k or not tabs:
                STYLE.fill_summary(g, [])
                continue
            _n, _s, head, rows = tabs[0]
            g.setHorizontalHeaderLabels(head + [""] * (g.columnCount() - len(head)))
            STYLE.rich_header(g)
            STYLE.fill_summary(g, [row + [""] * (g.columnCount() - len(row)) for row in rows], hidden=range(len(head), g.columnCount()))
        self.F = None
        fig = k == "dosy" and r is not None
        self.host.setVisible(fig)
        if fig:
            self.host.set_figure_size(*self.cfg()["figsize_in"])
            self.F = self.build(self.fig)
            self.canvas.draw_idle()
        raw = k == "dosy" and bool(self.part(k).get("ser"))
        self.shost.setVisible(raw)
        if raw:
            self.shost.set_figure_size(10, 2.4)
            self.shost.setVisible(self.draw_first())
        notes = "\n".join(self.notes(k))
        self.lbl.setText(STYLE.sci(notes or ("" if r is not None else T("nc_empty_" + k))).replace("\n", "<br>"))
        self.lbl.setStyleSheet(STYLE.NOTE_CSS if notes else STYLE.HINT_CSS)
        self.lbl.setAlignment(Qt.AlignLeft | Qt.AlignVCenter if r is not None else Qt.AlignCenter)      # Anleitung direkt unter dem Titel: mittig
        self.lbl.setVisible(bool(self.lbl.text()))
        self.g_in.setVisible(r is not None)
        self.said.setVisible(r is not None)
        if r is not None:
            d, p = self.result(k), self.part(k)
            self.said.setText(STYLE.sci(TRACE.meaning(k, d, T)).replace("\n", "<br>"))
            self.formula.setText(T("nc_formula") + ": " + ", ".join(SI.methods_html(x) for x in TRACE.formula(k, p, d, T)))
            self.trace.setHorizontalHeaderLabels(tabs[-1][2])
            STYLE.fill_summary(self.trace, tabs[-1][3])
        self.met.setText(STYLE.si_display(self.methods(k), methods=True) if r is not None else "")
        self.g_met.setVisible(r is not None)
