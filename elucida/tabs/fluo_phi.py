"""elucida/tabs/fluo_phi.py - Fluoreszenz-Tab: relative Quantenausbeute aus Verdünnungsreihen von Probe und Standard.

`PhiPart` hängt am Tab wie `TauPart` (Abklingkurve): Dateien, Rechnung (`core.qy_eval`), Seite „Quantenausbeute“ mit Bild und
Tabellen, Unterschrift, Methodentext, Export. Zustand `st["qy"]` nur nach einer Eingabe (Aufbau: `core.qy_eval`). Das Ergebnis
ändert die Angabe Φ des Tabs (k_r, k_nr) nie von selbst, sondern nur über den Knopf „Übernehmen“."""
from __future__ import annotations

import html
import math
import uuid
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure as MplFigure
from PySide6.QtWidgets import QGroupBox, QLabel, QStackedWidget, QVBoxLayout, QWidget

from elucida.app import project as PRJ
from elucida.app import removal as RM
from elucida.app import style as STYLE
from elucida.app.canvas_theme import register as register_canvas
from elucida.app.i18n import T, T_en
from elucida.core import qy_eval as QE
from elucida.core import tables as TBL
from elucida.core import tddft as X
from elucida.core import uvvis as core
from elucida.core.calc_common import note_text, pm, sig
from elucida.si import presets as PRE
from elucida.tabs import base as TABS
from elucida.tabs.uvkin_fits import up

C = {"x": "#000000", "s": "#e8231b"}
STEM = "_quantum_yield"
OUT = "not in fit"


class PhiPart:
    def __init__(self, tab):
        self.tab, self.F, self.d = tab, None, None
        self.series, self.lacking = {"x": [], "s": []}, []

    @property
    def st(self):
        return self.tab.st

    @property
    def q(self):
        return self.st.get("qy") or {}

    @property
    def res(self):
        return self.d["res"] if self.d else None

    def rows(self, which):
        return self.q.get(which) or []

    def has(self):
        return bool(self.rows("x") or self.rows("s"))

    # -- Dateien --------------------------------------------------------------------------------------------------
    def add_emission(self, which, paths):
        """Jedes Spektrum der Dateien eine Lösung der Reihe. -> Anzahl neuer Lösungen"""
        new, bad = [], []
        have = {(r["em_file"], r["em_sample"]) for r in self.rows(which)}
        for p in paths:
            try:
                q = self.tab.main.import_file(p, PRJ.data_sub(self.tab.STATE_KEY))
                ss = self.tab.samples(q)
            except Exception as ex:
                bad.append(f"{Path(p).name}: {ex}")
                continue
            new += [{"uid": uuid.uuid4().hex[:8], "label": s["name"], "em_file": q, "em_sample": s["key"]} for s in ss if (q, s["key"]) not in have]
            exs = {float(s["ex"]) for s in ss if s.get("ex")}
            if len(exs) == 1 and not self.q.get("ex"):              # λex steht in der Datei
                self.st["qy"] = dict(self.q, ex=exs.pop())
        if bad:
            self.tab.main.error("\n".join(bad))
        if new:
            self.st["qy"] = dict(self.q, **{which: self.rows(which) + new})
            self.tab.timer.start()
        return len(new)

    def add_absorption(self, which, path):
        """Absorptionsspektren den Lösungen ohne Absorption zuordnen (`qy_eval.match`). -> Meldung oder „“"""
        try:
            q = self.tab.main.import_file(path, PRJ.data_sub(self.tab.STATE_KEY))
            ss = self.tab.samples(q)
        except Exception as ex:
            self.tab.main.error(f"{Path(path).name}: {ex}")
            return ""
        open_ = [r for r in self.rows(which) if r.get("A") is None and not r.get("abs_file")]
        m = QE.match(open_, ss)
        if not m:
            return T("uvq_no_match", name=Path(path).name)
        self.st["qy"] = dict(self.q, **{which: [dict(r, abs_file=q, abs_sample=m[r["uid"]]) if r["uid"] in m else r for r in self.rows(which)]})
        self.tab.timer.start()
        left = len(open_) - len(m)
        return T("uvq_some_match", n=left) if left else ""

    def put(self, which, uid, **kw):
        """Angaben einer Lösung ändern; None entfernt den Schlüssel."""
        self.st["qy"] = dict(self.q, **{which: [{k: v for k, v in dict(r, **kw).items() if v is not None} if r["uid"] == uid else r
                                                for r in self.rows(which)]})
        self.tab.timer.start()

    def remove(self, which, uids, name):
        gone = [r for r in self.rows(which) if r["uid"] in uids]

        def drop():
            q = dict(self.q, **{which: [r for r in self.rows(which) if r["uid"] not in uids]})
            q = {k: v for k, v in q.items() if v not in ([], None)}
            if q:
                self.st["qy"] = q
            else:
                self.st.pop("qy", None)
            self.tab.timer.start()
        return bool(gone) and RM.remove(self.tab, gone, drop, name)

    # -- Rechnung ---------------------------------------------------------------------------------------------------
    def read(self, r):
        """(Emission, A bei λex, Herkunft „file“/„own“/„“) einer Lösung."""
        def get(kind):
            p = r.get(kind + "_file")
            try:
                return self.tab.sample(p, r.get(kind + "_sample")) if p and Path(p).exists() else None
            except Exception as ex:
                self.tab.note_unreadable(p, ex)
                return None
        A = QE.absorbance(r, get("abs"), self.q.get("ex"))
        return get("em"), A, "" if A is None else "own" if r.get("A") is not None else "file"

    def update(self):
        self.d, self.lacking = None, []
        self.series = {"x": [], "s": []}
        if not self.has():
            return self.show_page() if hasattr(self, "stack") else None
        no_a = gone = 0
        for w in "xs":
            for r in self.rows(w):
                em, A, src = self.read(r)
                p = {"row": r, "sample": em, "A": A, "src": src}
                self.series[w].append(p)
                if r.get("use", True):
                    gone, no_a = gone + (em is None), no_a + (A is None)
        self.lacking = [T(k) for k in QE.missing(self.q)]
        self.lacking += [T("uvq_series_" + w) for w in "xs" if not self.rows(w)]
        self.lacking += ([T("uvq_lack_A", n=no_a)] if no_a else []) + ([T("uvq_lack_file", n=gone)] if gone else [])
        if not self.lacking:
            self.d = QE.evaluate(self.q, {w: self.used(w) for w in "xs"})
        if hasattr(self, "stack"):
            self.show_page()

    def used(self, w):
        return [p for p in self.series[w] if p["row"].get("use", True)]

    def notes(self):
        """Was zu beachten ist, für Karte und Seite."""
        if self.lacking:
            return [T("uvq_need", what=", ".join(self.lacking))]
        if self.d is None:
            return []
        out = [str(self.d["why"])] if self.d["why"] is not None else [note_text(w) for w in self.res["warnings"]]
        for w, (lo, hi, _own) in self.d["lim"].items():
            if QE.scattered(lo, hi, self.q.get("ex")):
                out.append(T("uvq_scatter", s=T("uvq_series_" + w), a=f"{lo:.0f}", b=f"{hi:.0f}"))
        return [n[:1].upper() + n[1:] for n in out]

    # -- Seite --------------------------------------------------------------------------------------------------------
    def build_page(self):
        g = QGroupBox(T("uvq_page"))
        v = QVBoxLayout(g)
        self.stack = QStackedWidget()
        self.none = STYLE.SciLabel("", T("uvq_empty"))
        self.none.setWordWrap(True)
        self.stack.addWidget(self.none)
        content = QWidget()
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        self.fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        self.canvas = register_canvas(FigureCanvasQTAgg(self.fig))
        self.host = TABS.CanvasHost(self.canvas, self.fig, margin=0)
        self.host.setMinimumHeight(380)                    # die Seite rollt: das Bild bleibt lesbar
        cv.addWidget(self.host, 4)
        grid = lambda n, name, sheet: STYLE.name_table(STYLE.summary_grid([""] * n), name, sheet, csv=True)   # noqa: E731
        self.t_res = grid(7, "quantum_yield_result", "Quantum yield")
        self.t_pts = grid(6, "quantum_yield_solutions", "Quantum yield solutions")
        cv.addWidget(self.t_res)
        cv.addWidget(self.t_pts)
        self.lbl = QLabel("", wordWrap=True)
        self.lbl.setStyleSheet(STYLE.HINT_CSS)
        cv.addWidget(self.lbl)
        self.stack.addWidget(content)
        v.addWidget(self.stack, 1)
        return g

    def build_texts(self, lv):
        self.texts = TABS.PageTexts(self.tab, lambda: "qy", self.show_page, "lab_card_qy")
        lv.addWidget(self.texts.box)
        self.texts.box.hide()

    def build(self, fig):
        """Integrierte Emission gegen den Absorptionsgrad mit beiden Geraden; nicht benutzte Punkte hohl. -> F oder None"""
        r = self.res
        if r is None:
            return None
        cfg = self.tab.base_cfg()
        for k in ("extra_labels", "label_over", "energy_axis"):     # gehören zur Hauptabbildung des Tabs
            cfg.pop(k, None)
        ser = {"x": r["sample"], "s": r["standard"]}
        top = max(float(s["F"].max()) for s in ser.values())
        e = math.floor(math.log10(top))
        f, curves, hollow = 10.0 ** e, [], []
        for w, s in ser.items():
            name = self.sample_name() if w == "x" else self.q["std_name"]
            for on in (True, False):
                m = s["used"] if on else ~s["used"]
                if m.any():
                    hollow += [] if on else [len(curves)]
                    x, y = (np.repeat(v[m], 2 if m.sum() == 1 else 1) for v in (s["x"], s["F"]))      # ein Punkt allein: doppelt, sonst
                    curves.append({"x": x, "y": y / f, "val": y, "color": C[w], "label": name if on else f"{name}, {OUT}", "ls": "none",   # läge die Legende darauf
                                   "marker": "o", "ms": 6, "tag": name + ("" if on else " (not used)"), "uid": "qy" + w})
            t = np.array([0.0, float(s["x"][s["used"]].max())])
            curves.append({"x": t, "y": (s["intercept"] + s["slope"] * t) / f, "color": C[w], "label": None, "ls": "-", "lw": 1.2, "aux": True})
        xm = max(float(s["x"].max()) for s in ser.values())
        lo = min(0.0, min(float(c["y"].min()) for c in curves))
        cfg["xlim"], cfg["ylim"] = [0.0, 1.06 * xm], [lo, (1.35 if hollow else 1.12) * top / f]     # Platz für die Legende über einem hohlen Punkt
        cfg["xlabel"] = "absorption factor 1 − 10$^{−A}$"
        cfg["ylabel"] = f"integrated emission [10$^{{{e}}}$ arb. u.]" if e else "integrated emission [arb. u.]"
        cfg["legend"] = cfg["legend_beside"] = True
        TABS.axes_to_cfg((self.st.get("axes") or {}).get("qy") or {}, cfg)
        core.setup_fonts(plt, cfg)
        F = X.SimpleFigure(plt, cfg, curves, [], {}, fig=fig)
        for i in hollow:
            F.ax.get_lines()[i].set_markerfacecolor("none")
        for h, t in zip(F.legend.legend_handles, F.legend.get_texts()):
            if OUT in t.get_text():
                h.set_markerfacecolor("none")
        TABS.own_texts(self.tab, F, fig)
        if self.tab.LINE_STYLE:
            TABS.apply_lines(fig, self.tab.main.text_format(self.tab.STATE_KEY))
        return F

    def sample_name(self):
        return (getattr(self.tab.main, "compound", None) or {}).get("name") or "sample"

    def show_page(self):
        r = self.res
        self.F = None
        if r is not None:
            self.host.set_figure_size(*self.tab.base_cfg()["figsize_in"])
            self.F = self.build(self.fig)
            self.canvas.draw_idle()
            self.texts.fill(self.F)
        notes = "\n".join(self.notes())
        self.stack.setCurrentIndex(0 if r is None and not self.has() else 1)
        self.host.setVisible(r is not None)
        self.lbl.setText(up(notes))
        self.lbl.setStyleSheet(STYLE.NOTE_CSS if notes else STYLE.HINT_CSS)
        self.texts.box.hide()
        self.fill_tables()

    def fill_tables(self):
        r, N, Q = self.res, STYLE.num, STYLE.QTY
        res, pts = [], []
        if r is not None:
            for w, s in (("x", r["sample"]), ("s", r["standard"])):
                phi = pm(r["phi"], r["u"]) if w == "x" else pm(r["phi_std"], r["u_phi"])
                a, e = (up(x) for x in (sig(s["slope"], 4), sig(s["se"], 2)))
                res.append([self.sample_name() if w == "x" else self.q["std_name"], N(phi, r["phi"] if w == "x" else r["phi_std"]),
                            N(f"{a} ± {e}", s["slope"]), core.r2_text(s["r2"]), str(s["n"]), f"{self.q['n_' + w]:g}",
                            "{:.0f}–{:.0f}".format(*self.d["lim"][w][:2])])
        heads = [T("uvq_col_series"), "Φ", T("uvq_col_slope"), "R²", T("uvkin_col_n"), f"n{Q}", T("uvq_col_range")]
        for g, h, rows in ((self.t_res, heads, res),):
            g.setHorizontalHeaderLabels(h)
            STYLE.rich_header(g)
            STYLE.fill_summary(g, rows)
        for w in "xs":
            F = self.d["F"].get(w) if self.d else None
            s = None if r is None else r["sample" if w == "x" else "standard"]
            k = 0
            for p in self.series[w]:
                on, A = p["row"].get("use", True), p["A"]
                val = F[k] if on and F is not None and k < len(F) else None
                why = "uve_off" if not on else "uvq_above" if s is not None and not s["used"][k] else ""
                k += on
                pts.append([T("uvq_series_" + w), p["row"]["label"], N(f"{A:.4f}", A) if A is not None else "–",
                            N(f"{1 - 10 ** -A:.4f}", 1 - 10 ** -A) if A is not None else "–", N(up(sig(val, 4)), val) if val is not None else "–",
                            N(T(why), T_en(why)) if why else ""])
        ex = f"{core.fmt_lam(self.q['ex'])} nm" if self.q.get("ex") else "λex"
        self.t_pts.setHorizontalHeaderLabels([T("uvq_col_series"), T("ov_name"), f"A ({ex})", "1 − 10⁻ᴬ", T("uvq_col_F"), T("col_warn")])
        STYLE.rich_header(self.t_pts)
        STYLE.fill_summary(self.t_pts, pts)

    # -- SI, Export -----------------------------------------------------------------------------------------------------
    def caption(self, name):
        from elucida.si.lines import chem_html, methods_html
        r = self.res
        h = (f"Integrated fluorescence emission of <b>{html.escape(name)}</b> (black) and {chem_html(self.q['std_name'])} (red) against the "
             f"absorption factor at <i>λ</i><sub>ex</sub> = {core.fmt_lam(r['lam_ex'])} nm; lines: linear fits")
        drop = any(not s["used"].all() for s in (r["sample"], r["standard"]))
        return h + (f"; open symbols (`A` ≥ {r['a_max']:g}) not included".replace("`A`", "<i>A</i>") if drop else "") + "." + methods_html(
            f" Relative quantum yield of the sample: Φ = {pm(r['phi'], r['u'])}" + (" (standard uncertainty)." if r["u"] else "."))

    def _offscreen(self):
        fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        FigureCanvasAgg(fig)
        with self.tab.drawing_style(fig) as style:             # für SI und Export im gewählten Bildstil, wie die Abbildung des Tabs
            F = self.build(fig)
        if F is not None:
            PRE.finish(fig, style)
            PRE.raster(F, style)
        return F

    def si_figures(self, out_dir, name):
        F = self._offscreen()
        if F is None:
            return []
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        svg = Path(out_dir) / f"{core.safe_name(name)}_{self.tab.STATE_KEY}{STEM}.svg"
        return [TABS.si_image(F, svg), ("figcap", self.caption(name))]

    def copy_figure(self, tmp):
        return self.tab.copy_built(tmp, self.build)

    def export_to(self, base):
        """<base>_quantum_yield in den Formaten des Tabs und je Lösung A, Absorptionsgrad, Integral als CSV (Rohwerte)."""
        F = self._offscreen()
        if F is None:
            return []
        from elucida.app.exporting import save_figure
        base = Path(base).resolve()
        out = [Path(p) for p in save_figure(F, base.with_name(base.name + STEM), csv=False)]
        rows = []
        for w, s in (("x", self.res["sample"]), ("s", self.res["standard"])):
            for p, A, x, F_, on in zip(self.used(w), s["A"], s["x"], s["F"], s["used"]):
                rows.append([T_en("uvq_series_" + w), p["row"]["label"], A, x, F_, "yes" if on else "no"])
        out.append(TBL.write_csv(base.with_name(base.name + STEM + ".csv"),
                                 ["series", "name", f"A ({core.fmt_lam(self.res['lam_ex'])} nm)", "1-10^(-A)", "integrated emission", "in fit"], rows))
        return out

    def methods_text(self, marked=False):
        return QE.methods(self.q, self.d, marked=marked) if self.d else ""
