"""elucida/tabs/hcell_elys.py - Elektrolyse als eigene Seite im Tab H-Cell: Strom gegen Zeit, Ladung, Blindkurve,
Faraday-Ausbeute (`core/electrolysis.py`).

Zustand `st["el"]` (nur mit Daten vorhanden): entries = [dict(uid, file, label, visible, color, blank, cols, blank_cols, flip, t0, t1 [s],
E [V], n, u_n, n_sub [µmol], z, product)], dazu charge (Ladung im Bild), ref, conc, solvent. Fehlt n oder z, gibt es keine
Ausbeute; ohne Blindkurve steht das als Hinweis da. Das Potential kommt aus der Datei, wenn es dort konstant ist, sonst vom Nutzer."""
from __future__ import annotations

import html
import uuid
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure as MplFigure
from PySide6.QtWidgets import QGroupBox, QStackedWidget, QVBoxLayout, QWidget

from elucida.app import curve_colors as CCOL
from elucida.app import project as PRJ
from elucida.app import removal as RM
from elucida.app import style as STYLE
from elucida.app.canvas_theme import register as register_canvas
from elucida.app.i18n import T
from elucida.core import electrolysis as EL
from elucida.core import tables as TBL
from elucida.core import uvvis as core
from elucida.core.calc_common import cut, note_text, pm, sig
from elucida.core.images import save_paths, save_tiff
from elucida.formats import echem_any as ANY
from elucida.si import presets as PRE
from elucida.tabs import base as TABS

SUB = "electrolysis"                                       # Ordner unter data/hcell
FIELDS = ("t0", "t1", "E", "n", "u_n", "n_sub", "z")       # Zahlen je Messung, ohne Eingabe kein Schlüssel


def steady(E, t, t0, t1):
    """Potential der Datei [V], wenn es im Zeitfenster konstant ist (98 % der Punkte in 2 · 5 mV), sonst None."""
    if E is None:
        return None
    v = E[(t >= t0) & (t <= t1)]
    if len(v) < 3 or np.ptp(np.percentile(v, (1, 99))) > 2 * EL.E_TOL:
        return None
    return round(float(np.median(v)), 3)


def running(t, y, t0, t1):
    """Ladung [C] seit t0 -> (t, Q), Trapezsumme wie im Ergebnis."""
    x, v = cut(t, y, t0, t1)
    return x, np.concatenate([[0.0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(x))])


def _unit(vmax, units):
    """Passende Einheit [(Name, Faktor)], größte zuerst: die erste, in der der Höchstwert mindestens 1 ist."""
    return next((u for u in units if vmax * u[1] >= 1), units[-1])


T_UNITS = (("h", 1 / 3600, 7200), ("min", 1 / 60, 600), ("s", 1.0, 0))
I_UNITS, Q_UNITS = (("A", 1.0), ("mA", 1e3), ("µA", 1e6)), (("C", 1.0), ("mC", 1e3), ("µC", 1e6))


class ElysPart:
    """Elektrolyse im Tab H-Cell (Seite, Rechnung, SI, Export)."""

    def __init__(self, tab):
        self.tab, self.results, self.text_rows = tab, [], []

    # -- Daten ---------------------------------------------------------------------------------------------
    @property
    def st(self):
        """Zustand zum Lesen; schreiben nur über `own()` (ohne Daten kein Schlüssel)."""
        return self.tab.st.get("el") or {}

    def own(self):
        return self.tab.st.setdefault("el", {"entries": []})

    @property
    def entries(self):
        return self.st.get("entries") or []

    def set_value(self, key, v, e=None):
        """Angabe setzen (None oder "" = wieder ohne)."""
        d = self.own() if e is None else e
        if v is None or v == "":
            d.pop(key, None)
        else:
            d[key] = v
        self.tab.timer.start()

    def load(self, ps, cols=None):
        """Strom-Zeit-Messungen übernehmen; Unlesbares wird gemeldet, unbekannte Dateien fragen nach den Spalten. -> Anzahl"""
        n, memo = 0, {} if len(ps) > 1 else None
        for p in ps:
            got = self._take(p, cols, memo)
            if got is None:
                continue
            es = self.own()["entries"]
            es.append({"uid": uuid.uuid4().hex[:8], "label": Path(p).stem.replace("_", " "), "visible": True, "file": got[0],
                       **({"cols": got[1]} if got[1] else {})})
            n += 1
        if n:
            self.tab.timer.start()
        return n

    def _take(self, p, cols=None, memo=None):
        from elucida.app import column_dialog as CD
        main = self.tab.main
        try:
            go = True
            if cols is None:
                cols, go = CD.echem_choice(self.tab, p, "ca", memo)
            if not go:
                return None
            ANY.read_ca(p, cols)
            return main.import_file(p, f"{PRJ.data_sub(self.tab.STATE_KEY)}/{SUB}"), cols
        except (OSError, ValueError) as ex:
            main.error(str(ex))

    def set_blank(self, e, p, cols=None):
        """Blindkurve einer Messung wählen."""
        got = self._take(p, cols)
        if got is None:
            return False
        e["blank"] = got[0]
        e.pop("blank_cols", None)
        if got[1]:
            e["blank_cols"] = got[1]
        self.tab.timer.start()
        return True

    def drop_blank(self, e):
        def drop():
            e.pop("blank", None)
            e.pop("blank_cols", None)
            self.tab.timer.start()
        return RM.remove(self.tab, [e["blank"]], drop, T("el_blank")) if e.get("blank") else False

    def remove(self, e):
        """Messung samt Blindkurve entfernen: ein Rückgängig-Schritt."""
        def drop():
            es = self.own()["entries"]
            es.remove(e)
            if not es and set(self.st) == {"entries"}:
                self.tab.st.pop("el")
            self.tab.timer.start()
        return RM.remove(self.tab, [e], drop, core.si_units(e["label"]))

    def read(self, p, cols=None):
        return self.tab.cache(("elys", p, repr(cols)), lambda: ANY.read_ca(p, cols))

    def color_of(self, e):
        if e.get("color"):
            return e["color"]
        return "#000000" if len(self.entries) < 2 else CCOL.by_place(self.tab.main, "hcell", self.entries.index(e))[0]

    # -- Rechnung ------------------------------------------------------------------------------------------
    def evaluate(self, e):
        """Eine Messung -> dict(e, t, I, E, tb, Ib, q, fe, t0, t1, E_V, from_file, need, notes); q/fe None mit Grund in notes."""
        d = self.read(e["file"], e.get("cols"))
        s = -1.0 if e.get("flip") else 1.0
        t, y = d["t"], s * d["I"]
        r = {"e": e, "t": t, "I": y, "E": d["E"], "meta": d["meta"], "tb": None, "Ib": None, "q": None, "fe": None, "need": [],
             "notes": list(d["meta"].get("warnings") or []), "t0": e.get("t0", float(t[0])), "t1": e.get("t1", float(t[-1]))}
        file_E = steady(d["E"], t, r["t0"], r["t1"])
        r["from_file"], r["E_V"] = "E" not in e and file_E is not None, e.get("E", file_E)
        blank, blank_E = None, None
        try:
            if e.get("blank"):
                b = self.read(e["blank"], e.get("blank_cols"))
                r["tb"], r["Ib"] = b["t"], s * b["I"]
                blank, blank_E = (r["tb"], r["Ib"]), steady(b["E"], b["t"], r["t0"], r["t1"])
            r["q"] = EL.net_charge(t, y, blank, r["t0"], r["t1"], r["E_V"], blank_E)
            r["need"] = [k for k in ("n", "z") if e.get(k) is None]
            if not r["need"]:
                r["fe"] = EL.faradaic(r["q"], e["n"] * 1e-6, e["z"], None if e.get("u_n") is None else e["u_n"] * 1e-6,
                                      None if e.get("n_sub") is None else e["n_sub"] * 1e-6)
            r["notes"] += [note_text(w) for w in (r["fe"] or r["q"])["warnings"]]
        except (OSError, ValueError) as ex:
            r["notes"].append(str(ex))
        return r

    def update(self):
        """Sichtbare Messungen rechnen, Seite und Tabelle füllen."""
        self.results, self.gone = [], []
        for e in self.entries:
            if not e.get("visible", True):
                continue
            try:
                self.results.append(self.evaluate(e))
            except (OSError, ValueError) as ex:              # Datei fehlt oder ist nicht lesbar
                self.gone.append(f"{e['label']}: {ex}")
                self.tab.main.skip_part(ex, e["file"])
        if hasattr(self, "stack"):
            self.show_page()

    def result(self, e):
        return next((r for r in self.results if e is not None and r["e"]["uid"] == e["uid"]), None)

    # -- Seite ---------------------------------------------------------------------------------------------
    def build_page(self, lv):
        """Karte der rechten Seite; die festen Texte der Abbildung hängen wie überall an einer (verborgenen) Karte links."""
        g = self.group = QGroupBox(T("el_page"))
        v = QVBoxLayout(g)
        self.stack = QStackedWidget()
        self.none = STYLE.SciLabel("", T("el_empty"))
        self.none.setWordWrap(True)
        self.stack.addWidget(self.none)
        body = QWidget()
        bv = QVBoxLayout(body)
        bv.setContentsMargins(0, 0, 0, 0)
        self.fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        self.canvas = register_canvas(FigureCanvasQTAgg(self.fig))
        self.host = TABS.CanvasHost(self.canvas, self.fig, margin=0)
        self.host.setMinimumHeight(260)
        bv.addWidget(self.host, 4)
        self.tbl = STYLE.name_table(STYLE.summary_grid([T("hcell_meas"), "Q [C]", "Q_blank [C]", "Q_net [C]", "n [µmol]", "z" + STYLE.QTY,
                                                        T("el_col_fe"), "F mol⁻¹"], rich=(1, 2, 3)), "electrolysis_results", "Electrolysis", csv=True)
        self.tbl.horizontalHeaderItem(7).setToolTip(T("el_fmol_tip"))
        bv.addWidget(self.tbl)
        self.lbl = STYLE.SciLabel("")
        self.lbl.setWordWrap(True)
        self.lbl.setStyleSheet(STYLE.NOTE_CSS)
        bv.addWidget(self.lbl)
        self.stack.addWidget(body)
        v.addWidget(self.stack, 1)
        self.texts = TABS.PageTexts(self.tab, lambda: "el", self.show_page, "lab_card_el")
        lv.addWidget(self.texts.box)
        self.texts.box.hide()
        return g

    def show_page(self):
        ok = bool(self.results)
        self.stack.setCurrentIndex(1 if ok else 0)
        self.none.setText("\n".join(self.gone) or T("el_none_shown" if self.entries else "el_empty"))
        self.texts.box.setVisible(ok)
        if not ok:
            return STYLE.fill_summary(self.tbl, [])
        cfg = self.cfg()
        self.host.set_figure_size(*cfg["figsize_in"])
        self.draw(self.fig)
        self.canvas.draw_idle()
        self.texts.card.fill(self.text_rows)
        rows = self.table_rows()
        STYLE.fill_summary(self.tbl, rows, hidden=[i for i in range(len(rows[0])) if all(not r[i] for r in rows)
                                                   or i == 0 and len(rows) < 2])
        many = len(self.results) > 1
        notes = self.gone + [(f"{r['e']['label']}: " if many else "") + n for r in self.results for n in self.notes_of(r)]
        self.lbl.setText("\n".join(notes), plain=True)
        self.lbl.setVisible(bool(notes))

    def notes_of(self, r):
        """Hinweise einer Messung, dazu, was für die Ausbeute noch fehlt."""
        need = [T("calc_q_amount" if k == "n" else "calc_q_z") for k in r["need"]]
        return r["notes"] + ([T("el_need", items=", ".join(need))] if need else [])

    def table_rows(self):
        num, out = STYLE.num, []
        for r in self.results:
            q, fe = r["q"], r["fe"]
            if q is None:
                out.append([r["e"]["label"]] + [""] * 7)
                continue
            blank = q["Q_blank"] is not None
            out.append([r["e"]["label"], num(sig(q["Q_total"], 4), q["Q_total"]),
                        num(sig(q["Q_blank"], 4), q["Q_blank"]) if blank else "", num(sig(q["Q"], 4), q["Q"]) if blank else "",
                        num(self.amount(r), fe["n_mol"] * 1e6) if fe else "", str(fe["z"]) if fe else "",
                        num(self.percent(fe), 100 * fe["fe"]) if fe else "",
                        num(sig(fe["F_per_mol"]), fe["F_per_mol"]) if fe and fe["F_per_mol"] is not None else ""])
        return out

    @staticmethod
    def percent(fe):
        return pm(100 * fe["fe"], None if fe["u"] is None else 100 * fe["u"])

    @staticmethod
    def amount(r):
        return pm(r["e"]["n"], r["e"].get("u_n"))

    def kpis(self):
        r = next((r for r in self.results if r["q"] is not None), None)
        if r is None:
            return []
        return [("Q", f"{sig(r['q']['Q'], 4)} C")] + ([(T("el_kpi_fe"), f"{self.percent(r['fe'])} %")] if r["fe"] else [])

    # -- Abbildung -----------------------------------------------------------------------------------------
    def cfg(self):
        cfg = self.tab.base_cfg()
        cfg.pop("extra_labels", None)                        # eigene Labels gehören zur Hauptabbildung des Tabs
        return cfg

    def draw(self, fig):
        """Strom gegen Zeit, darunter die Ladung; Blindkurve gestrichelt in der Farbe ihrer Messung, eigene Zeitgrenzen als
        feine Linien. Größe und Schrift wie die Abbildung des Tabs."""
        cfg, res = self.cfg(), self.results
        core.setup_fonts(plt, cfg)
        lw, sc = cfg["line_width"], cfg.get("scale", 1.0)
        fig.clear()
        fig.set_size_inches(cfg["figsize_in"], forward=False)
        two = self.st.get("charge", True) and any(r["q"] is not None for r in res)
        axs = fig.subplots(2, 1, sharex=True, gridspec_kw=dict(height_ratios=[3, 2])) if two else [fig.subplots()]
        ax, span = axs[0], max(float(r["t"][-1] - min(r["t"][0], 0)) for r in res)
        tu, tf, _ = next(u for u in T_UNITS if span >= u[2])
        iu, i_f = _unit(max(float(np.abs(r["I"]).max()) for r in res), I_UNITS)
        blank = False
        for r in res:
            c = self.color_of(r["e"])
            name = core.math_units(r["e"]["label"]) if len(res) > 1 else "electrolysis"
            ax.plot(r["t"] * tf, r["I"] * i_f, color=c, lw=lw * 1.5, label=core.fmt_text(name, cfg), zorder=3)
            if r["tb"] is not None:
                ax.plot(r["tb"] * tf, r["Ib"] * i_f, color=c, lw=lw * 1.1, ls=(0, (4, 2)), zorder=2,
                        label=None if blank else core.fmt_text("blank", cfg))
                blank = True
        if two:
            qs = [(r, running(r["t"], r["I"], r["t0"], r["t1"]), running(r["tb"], r["Ib"], r["t0"], r["t1"])
                   if r["q"]["Q_blank"] is not None else None) for r in res if r["q"] is not None]
            qu, qf = _unit(max(float(np.abs(q[1]).max()) for _r, q, _b in qs), Q_UNITS)
            for r, q, b in qs:
                c = self.color_of(r["e"])
                axs[1].plot(q[0] * tf, q[1] * qf, color=c, lw=lw * 1.5, zorder=3)
                if b is not None:
                    axs[1].plot(b[0] * tf, b[1] * qf, color=c, lw=lw * 1.1, ls=(0, (4, 2)), zorder=2)
            axs[1].set_ylabel(core.fmt_text(f"Q [{qu}]", cfg), fontsize=core.axis_title_size(cfg))
        for r in res:
            for k in ("t0", "t1"):
                if k in r["e"] and r["q"] is not None:
                    for a in axs:
                        a.axvline(r[k] * tf, color="#8a8a8a", lw=lw * 0.8, ls=":", zorder=1)
        hi = max(float(max(r["t"][-1], r["tb"][-1] if r["tb"] is not None else 0)) for r in res) * tf
        lo = min(float(r["t"][0]) for r in res) * tf
        ax.set_xlim(min(lo, 0.0) if lo < 0.05 * hi else lo, hi)
        ax.set_ylabel(core.fmt_text(f"I [{iu}]", cfg), fontsize=core.axis_title_size(cfg))
        axs[-1].set_xlabel(core.fmt_text(f"t [{tu}]", cfg), fontsize=core.axis_title_size(cfg))
        for a in axs:
            a.margins(y=0.08)
            a.minorticks_on()
            a.tick_params(which="both", direction=cfg.get("tick_direction", "out"), labelsize=core.tick_size(cfg))
            a.tick_params(which="major", length=6 * sc, width=max(0.6, sc))
            a.tick_params(which="minor", length=3 * sc, width=max(0.5, 0.8 * sc))
            if not cfg.get("frame", True):
                a.spines["top"].set_visible(False)
                a.spines["right"].set_visible(False)
        if len(res) > 1 or blank:
            ax.legend(frameon=False, fontsize=cfg["font_size"], loc="best")
        self.tab.axes_to("el", axs[-1], *axs)
        self.text_rows = TABS.FT.apply(fig, None, self.tab.st.get("text_over"), cfg)
        fig.tight_layout(pad=0.6, h_pad=0.3)
        fig.align_ylabels(axs)
        if self.tab.LINE_STYLE:
            TABS.apply_lines(fig, self.tab.main.text_format(self.tab.STATE_KEY))
        return fig

    def axes(self):
        a = self.fig.axes
        return (a[-1], a[0]) if a else None

    def figure(self):
        fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        FigureCanvasAgg(fig)
        with self.tab.drawing_style(fig) as style:             # für SI und Export im gewählten Bildstil, wie die Abbildung des Tabs
            self.draw(fig)
        PRE.finish(fig, style)
        return fig

    # -- SI, Export ----------------------------------------------------------------------------------------
    def caption(self, name):
        from elucida.si.lines import chem_html
        st, res = self.st, self.results
        two = st.get("charge", True) and any(r["q"] is not None for r in res)
        h = "Current" + (" (top) and charge (bottom)" if two else "") + f" during the electrolysis of <b>{html.escape(name)}</b>"
        if st.get("conc"):
            h += f" ({chem_html(st['conc'])})"
        if st.get("solvent"):
            h += " in " + chem_html(st["solvent"])
        E = {r["E_V"] for r in res}
        if len(E) == 1 and None not in E:
            h += " at " + f"{next(iter(E)):g}".replace("-", "−") + " V" + (f" vs. {chem_html(st['ref'])}" if st.get("ref") else "")
        if any(r["tb"] is not None for r in res):
            h += "; dashed: blank electrolysis"
        if any(k in r["e"] for r in res for k in ("t0", "t1")):
            h += "; dotted lines: limits of the integration"
        return h + "."

    def si_figures(self, out_dir, name):
        if not self.results:
            return []
        fig, svg = self.figure(), Path(out_dir) / f"{core.safe_name(name)}_hcell_electrolysis.svg"
        svg.parent.mkdir(parents=True, exist_ok=True)
        save_paths(fig, svg, facecolor="white")
        fig.savefig(svg.with_suffix(".png"), dpi=600, facecolor="white", pil_kwargs={"compress_level": 1})
        PRE.remember(svg.with_suffix(".png"), fig)             # Schrift und Linien für die Prüfung der SI
        w, h = fig.get_size_inches()
        sc = min(1.0, TABS.SI_MAX_W_CM / (w * 2.54))
        return [("image", str(svg.with_suffix(".png")), w * 2.54 * sc, h * 2.54 * sc, str(svg)), ("figcap", self.caption(name))]

    def copy_figure(self, tmp):
        if not self.results:
            return None
        fig, svg = self.figure(), Path(tmp) / "electrolysis.svg"
        save_paths(fig, svg, facecolor="white")
        fig.savefig(svg.with_suffix(".png"), dpi=300, facecolor="white")
        return svg, svg.with_suffix(".png")

    def export_to(self, base: Path):
        """<base>_electrolysis in den Formaten des Tabs und <base>_electrolysis.csv (je Messung t, I, E, dazu die Blindkurve; Strom
        mit dem Vorzeichen der Auswertung)."""
        if not self.results:
            return []
        fig, out = self.figure(), base.with_name(base.name + "_electrolysis")
        with self.tab.drawing_style(fig) as style:             # Formate wie die Abbildung des Tabs, im Bildstil samt TIFF
            cfg = self.cfg()
        fine = int(max(300, (style or {}).get("dpi_line") or 0))
        files = []
        for e in [cfg["_main_fmt"]] + cfg["extra_formats"]:
            files.append(PRJ.with_ext(out, "." + e))
            if e == "tif":
                save_tiff(fig, files[-1], facecolor="white", dpi=fine)
            else:
                save_paths(fig, files[-1], facecolor="white", dpi=fine if e == "png" else "figure")
        head, cols = [], []
        for r in self.results:
            n = r["e"]["label"]
            parts = [("t [s]", r["t"]), ("I [A]", r["I"])] + ([("E [V]", r["E"])] if r["E"] is not None else [])
            parts += [("blank t [s]", r["tb"]), ("blank I [A]", r["Ib"])] if r["tb"] is not None else []
            head += [f"{n} {h}" for h, _ in parts]
            cols += [v for _, v in parts]
        rows = [[float(c[i]) if i < len(c) else None for c in cols] for i in range(max(map(len, cols)))]
        return files + [TBL.write_csv(PRJ.with_ext(out, ".csv"), head, rows)]

    @TBL.marks
    def methods_text(self):
        """Englisch: je Messung ein Absatz mit Rechenweg und Ergebnis."""
        out, many = [], len(self.results) > 1
        for r in self.results:
            if r["q"] is None:
                continue
            e = r["e"]
            txt = EL.methods_text(r["q"], r["fe"], e.get("product") or "product", self.st.get("ref") or "", marked=True)
            if e.get("flip"):
                txt = "The sign of the recorded current was reversed. " + txt
            out.append((f"{core.si_units(e['label'])}: " if many else "") + txt)
        return "\n\n".join(out)