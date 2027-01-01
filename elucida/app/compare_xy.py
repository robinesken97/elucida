"""elucida/app/compare_xy.py - Vergleichsart „Größe gegen Größe“: ein Punkt je Verbindung (oder Messung), x und y aus den Werten der
Eigenschaftstabelle oder von Hand (Hammett-Konstanten, Konzentrationen).

Gezeichnet wird die Zahl, die der Tab zeigt (`comparison.auto_value`), nie eine nachgerechnete. Was sich nicht als eine Zahl lesen lässt,
eine andere Einheit oder eine andere Referenz als der erste Punkt hat, bleibt mit Hinweis draußen. Eine Gerade gibt es nur auf Wunsch."""
from __future__ import annotations

import html
import re

import numpy as np
from PySide6.QtWidgets import QCheckBox, QComboBox, QGroupBox, QLineEdit, QWidget

from elucida.app import comparison as CMP
from elucida.app.i18n import T
from elucida.app.style import make_form
from elucida.core import fade as FADE
from elucida.core import tables as TBL
from elucida.core import uvvis as core
from elucida.tabs import base as TABS

MIN_POINTS = FADE.MIN_POINTS
# keine Größen: Text, Bereiche oder Spalten mit eigenem Ziel (IR-Bande, NMR-Signal)
NOT_NUMERIC = {"formula", "mp", "uv_solv", "cv_ref", "dft_method", "xr_sg", "xr_system", "hrms_ion", "sec_ref", "hx_fit", "ir_band", "nmr_shift", "epr_a"}
# Messung, Serie oder Rechnung einer Verbindung, aus der ein Stand seinen Wert nimmt: Stand -> (Schlüssel der Zeile, Liste, Kennung, Name)
CHOICE = {"cv": ("file", "files", "uid", "label"), "eps": ("series", "series", "name", "name"), "hcell": ("hc_cell", "cells", "uid", "label"),
          "dft": ("dft_calc", "calcs", "uid", "name"), "xray": ("xr_struct", "structures", "name", "name"), "uvkin": ("uk_series", "series", "name", "name")}
CHOICE["x_hcell"], CHOICE["x_dft"] = CHOICE["hcell"], CHOICE["dft"]
_NUM = re.compile(r"([+−-]?\d+(?:\.\d+)?(?:e[+−-]?\d+)?)(?:\s*±\s*\d+(?:\.\d+)?|\(\d+\))?(?:\s*\((?:sh|\d+ nm)\))?(?:\s+([A-Za-zµ°%Å].*))?")


def numbers(text):
    """Text einer Zelle -> [(Zahl, Einheit, Text)] oder None, wenn ein Teil keine einzelne Zahl ist (Bereich, „<“, Wort)."""
    out = []
    for part in re.split(r"[,;]\s+", str(text or "").strip()):
        m = _NUM.fullmatch(part.strip())
        if m is None:
            return None
        out.append((float(m.group(1).replace("−", "-")), (m.group(2) or "").strip(), part.strip()))
    return out


def math(markup):
    """Kopf einer Spalte (Markup) -> Achsentext: „*E*_{1/2}“ -> E kursiv, Index steil."""
    from elucida.tabs import xray as XRAY
    out = ""
    for t, s in XRAY.runs(markup):
        if "s" in s or "p" in s:
            out += ("$_{" if "s" in s else "$^{") + ("\\mathit{" if "i" in s else "\\mathrm{") + t.replace(" ", "\\ ") + "}}$"
        else:
            if "i" not in s or (len(t) == 1 and t in core._GREEK_QTY):   # griechische Größen setzt `fmt_text` kursiv in der Symbolschrift
                out += t
            else:
                out += f"$\\{'mathtt' if re.search('[α-ωΑ-Ω]', t) else 'mathit'}{{{t}}}$"
    return out


class XYTab(CMP.CompareTab):
    KIND = "xy"
    SI_PAGE = True
    LABEL_CARD = True
    X_RANGE = (-1e6, 1e6, 3, 1.0)
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, x_min=0.0, x_max=1.0, ymax=0.0, members=[], x={}, y={}, names=True, fit="")
    _screen = False

    # -- Karten ----------------------------------------------------------------------------------------------------------
    def quantities(self):
        """{Schlüssel: (Kopf, Auswahltext)} der Werte, die eine Zahl sein können."""
        return {k: v for k, v in CMP.auto_columns(list(self.page.records.values())).items() if k not in NOT_NUMERIC}

    def build_controls(self):
        if not self.st["x"] and not self.st["y"]:            # neuer Vergleich: die ersten beiden Größen mit mindestens zwei Werten
            recs = [self.page.records[m["dir"]] for m in self.members()]
            have = [k for k in self.quantities() if k != "mw" and sum(len(numbers(CMP.auto_value(k, r, {})) or ()) == 1 for r in recs) >= 2]
            for a, k in zip("yx", have + ["mw", "mw"]):
                self.st[a] = {"kind": "auto", "key": k}
        super().build_controls()

    def kind_controls(self):
        self.det = QGroupBox(T("cmp_member"))
        f = make_form(self.det)
        self.cmb_meas, self.cmb_pick, self.ed_val = {}, {}, {}
        for a in "xy":
            w = self.cmb_meas[a] = QComboBox()
            w.setToolTip(T("cmp_xy_meas_tip"))
            f.addRow(T("cmp_xy_meas", a=a), w)
            p = self.cmb_pick[a] = QComboBox()
            p.setToolTip(T("cmp_xy_pick_tip"))
            f.addRow(T("cmp_xy_value", a=a), p)
            e = self.ed_val[a] = QLineEdit()
            e.setToolTip(T("cmp_xy_own_tip"))
            e.setPlaceholderText(T("cmp_xy_own_ph"))
            f.addRow(T("cmp_xy_value", a=a), e)
            w.currentIndexChanged.connect(self.detail_changed)
            p.currentIndexChanged.connect(self.detail_changed)
            e.editingFinished.connect(self.detail_changed)
        self.form_det = f
        self.lv.addWidget(self.det)
        g = QGroupBox(T("cv_display"))
        f = make_form(g)
        self.cmb_q, self.ed_head, self.ed_unit = {}, {}, {}
        for a in "xy":
            c = self.cmb_q[a] = QComboBox()
            c.setToolTip(T("cmp_xy_q_tip"))
            c.addItem(T("cmp_xy_free"), "")
            for k, (_h, label) in self.quantities().items():
                c.addItem(label, k)
            own = self.st[a]
            if own.get("kind") == "auto" and c.findData(own["key"]) < 0:      # gerade keine Verbindung mit diesem Wert
                c.addItem(own["key"], own["key"])
            c.setCurrentIndex(max(0, c.findData(own.get("key", ""))))
            f.addRow(T("cmp_xy_axis", a=a), c)
            h = self.ed_head[a] = QLineEdit(own.get("head", ""))
            h.setPlaceholderText(T("cmp_xy_head_ph"))
            f.addRow(T("cmp_xy_head", a=a), h)
            u = self.ed_unit[a] = QLineEdit(own.get("unit", ""))
            u.setPlaceholderText(T("cmp_unit_ph"))
            f.addRow(T("cmp_xy_unit", a=a), u)
            c.currentIndexChanged.connect(self.axis_changed)
            h.editingFinished.connect(self.axis_changed)
            u.editingFinished.connect(self.axis_changed)
        self.cmb_fit = QComboBox()
        self.cmb_fit.setToolTip(T("cmp_xy_fit_tip"))
        for k in ("", "lin"):
            self.cmb_fit.addItem(T("cmp_xy_fit_" + (k or "none")), k)
        self.cmb_fit.setCurrentIndex(max(0, self.cmb_fit.findData(self.st["fit"])))
        self.cmb_fit.currentIndexChanged.connect(self.changed)
        f.addRow(T("cmp_xy_fit"), self.cmb_fit)
        self.cb = {"names": QCheckBox(T("cmp_xy_names"))}
        self.cb["names"].setChecked(bool(self.st["names"]))
        self.cb["names"].toggled.connect(self.changed)
        f.addRow(self.cb["names"])
        self.form = f
        self.lv.addWidget(g)
        self.show_axes()

    def show_axes(self):
        for a in "xy":
            free = not self.cmb_q[a].currentData()
            self.form.setRowVisible(self.ed_head[a], free)
            self.form.setRowVisible(self.ed_unit[a], free)

    def axis_changed(self, *_):
        if self._loading:
            return
        self.changed()
        self.show_axes()
        self.fill_members()

    def collect(self):
        for a in "xy":
            k = self.cmb_q[a].currentData()
            own = {n: w.text().strip() for n, w in (("head", self.ed_head[a]), ("unit", self.ed_unit[a])) if w.text().strip()}
            self.st[a] = dict(own, kind="auto", key=k) if k else dict(own, kind="free")
        self.st.update(names=self.cb["names"].isChecked(), fit=self.cmb_fit.currentData())

    def key_of(self, a):
        """Kennung der Größe einer Achse (eigene Achsenbereiche je Größe)."""
        q = self.st[a]
        return "_" + (q.get("key") or "own:" + q.get("head", "")) if q else ""

    def y_kind(self):
        return self.key_of("y")

    def axis_slot(self, k):
        return self.key_of(k), 1.0

    field_kind = axis_slot

    # -- Werte -------------------------------------------------------------------------------------------------------------
    def choice(self, a, rec):
        """(Schlüssel der Zeile, [(Kennung, Name)]) der Messungen, aus denen die Größe dieser Achse kommen kann."""
        c = CHOICE.get(CMP.col_source(self.st[a].get("key") or "") if self.st[a].get("kind") == "auto" else None)
        if c is None:
            return None, []
        src = CMP.col_source(self.st[a]["key"])
        return c[0], [(e[c[2]], str(e.get(c[3]) or e[c[2]])) for e in (rec["tabs"].get(src) or {}).get(c[1]) or []]

    def cell(self, a, rec, m):
        """Text des Werts an Achse a, wie ihn der Tab zeigt bzw. wie eingegeben."""
        q = self.st[a]
        if q.get("kind") == "auto":
            return CMP.auto_value(q["key"], rec, m)
        return ((m.get("vals") or {}).get(a) or "").replace(",", ".")

    def context(self, a, rec, m):
        """Was zwei Werte vergleichbar macht -> (Art, Text, muss gleich sein)."""
        k = self.st[a].get("key") if self.st[a].get("kind") == "auto" else ""
        k = k or ""
        if re.fullmatch(r"cv\d+_(e12|epa|epc)", k):
            return "ref", (CMP.cv_file(rec, m) or {}).get("ref") or "", True
        if k == "sec_e12":
            return "ref", (rec["tabs"].get("sec") or {}).get("ref") or "", True
        for pre, ctx, name in (("dft_", "dft_method", "method"), ("dx_gap", "dft_method", "method"), ("uv_", "uv_solv", "solvent"), ("hx_", "hx_fit", "fit")):
            if k.startswith(pre) and name == "method":
                return name, (CMP.MORE.calc(rec, m) or {}).get("level") or CMP.auto_value(ctx, rec, m).lstrip("! "), False
            if k.startswith(pre):
                return name, CMP.auto_value(ctx, rec, m), False
        return "", "", False

    def axis(self, a, unit=None, ref=""):
        """(Größe als Markup, Einheit als Markup, Achsentext)."""
        q = self.st[a]
        if q.get("kind") == "auto":
            head, _, u = CMP.head_of({"kind": "auto", "key": q["key"]}, list(self.page.records.values())).partition(" / ")
        else:
            head, _, u = CMP.head_markup(q.get("head", "") or a, q.get("unit", "")).partition(" / ")
        u = u or CMP.unit_markup(unit or "")
        text = math(head)
        if u or ref:
            from elucida.tabs import cv as CV
            text += f" [{math(u)}" + (f" vs. {CV.axis_ref(ref)}" if ref else "") + "]"
        return head, u, text

    def data(self):
        """-> dict(pts=[dict(m, rec, x, y, tx, ty, ctx)], skipped, told, ax={a: (Größe, Einheit, Achsentext)}, fit)."""
        pts, out, why = [], {}, {"empty": [], "text": [], "many": []}
        for m in self.drawn():
            rec, p = self.rec(m), {}
            if CMP.status(rec, "xy", self.st) in ("outdated", "missing"):
                out.setdefault(T("cmp_missing_note", names="{names}"), []).append(rec["name"])
                continue
            for a in "xy":
                text = self.cell(a, rec, m)
                got = numbers(text) if text else None
                pick = (m.get("pick") or {}).get(a)
                if got and len(got) > 1:
                    got = [v for v in got if v[2] == pick] if pick else got
                if not text or got is None or len(got) != 1:
                    why["empty" if not text else "text" if got is None else "many"].append(rec["name"])
                    p = None
                    break
                p[a], p["u" + a], p["t" + a] = got[0]
                p["c" + a] = self.context(a, rec, m)
            if p is None:
                continue
            bad = next(((a, "unit") for a in "xy" if pts and p["u" + a] != pts[0]["u" + a]), None) or next(
                ((a, "ref") for a in "xy" if pts and p["c" + a][2] and p["c" + a][1] != pts[0]["c" + a][1]), None)
            if bad:
                a, kind = bad
                mine, first = (p["u" + a], pts[0]["u" + a]) if kind == "unit" else (CMP.ref_plain(p["c" + a][1]), CMP.ref_plain(pts[0]["c" + a][1]))
                out.setdefault(T("cmp_xy_out_" + kind, a=a, mine=mine or "–", first=first or "–", names="{names}"), []).append(rec["name"])
                continue
            pts.append(dict(p, m=m, rec=rec))
        skipped = [t.replace("{names}", ", ".join(dict.fromkeys(ns))) for t, ns in out.items()]
        skipped += [T("cmp_xy_" + k, names=", ".join(dict.fromkeys(ns))) for k, ns in why.items() if ns]
        told = []
        for a in "xy":
            vals = [(p["c" + a][1], p["rec"]["name"]) for p in pts if p["c" + a][0] and not p["c" + a][2]]
            if len({v for v, _n in vals}) > 1:
                told.append(T("cmp_cv_vary", what=T("cmp_xy_vary_" + next(p["c" + a][0] for p in pts if p["c" + a][0])),
                              vals=", ".join(f"{v or T('cmp_cv_unknown')} ({n})" for v, n in vals)))
        d = dict(pts=pts, skipped=skipped, told=list(dict.fromkeys(told)), fit=None)
        d["ax"] = {a: self.axis(a, pts[0]["u" + a] if pts else None, pts[0]["c" + a][1] if pts and pts[0]["c" + a][2] else "") for a in "xy"}
        if self.st["fit"] == "lin" and pts:
            if len(pts) < MIN_POINTS or len({p["x"] for p in pts}) < 2:
                d["told"].append(T("cmp_xy_fit_few", n=MIN_POINTS))
            else:
                d["fit"] = FADE.regress([p["x"] for p in pts], [p["y"] for p in pts])
        return d

    def _build(self, fig):
        self._screen = fig is not None and isinstance(fig.canvas, QWidget)
        try:
            return super()._build(fig)
        finally:
            self._screen = False

    def figure_spec(self):
        st, cfg, d = self.st, self.base_cfg(), self.data()
        for text in d["skipped"]:
            self.add_note(text)
            if not self._screen:
                self.main.skip_part(text, part=T("cmp_kind_xy"), withheld=True)
        for text in d["told"]:
            self.add_note(text)
        pts = d["pts"]
        if not pts:
            return None
        x, y = (np.array([p[a] for p in pts]) for a in "xy")
        curves = [{"x": x, "y": y, "val": y, "ls": "none", "label": None, "tag": "points", "names": [p["rec"]["name"] for p in pts]}]
        labels = []
        for p in pts:                                        # jeder Punkt für sich: Farbe, Klick und Anzeige der Verbindung (doppelt: Labels meiden ihn)
            curves.append({"member": p["m"]["key"], "x": np.array([p["x"]] * 2), "y": np.array([p["y"]] * 2), "val": np.array([p["y"]] * 2), "ls": "none",
                           "marker": "o", "ms": 6, "color": p["m"]["color"], "label": None, "tag": p["rec"]["name"], "aux": True})
            if st["names"]:
                labels.append({"key": f"label_{p['m']['key']}", "lam": p["x"], "y": p["y"], "text": p["rec"]["name"], "color": p["m"]["color"],
                               "off_lines": True, "_p": p})
        f = d["fit"]
        if f:
            xf = np.array([x.min(), x.max()])                 # nur zwischen den Punkten, nie darüber hinaus
            curves.append({"x": xf, "y": f["a"] + f["b"] * xf, "color": "black", "ls": "--", "lw": 1.0, "label": None, "tag": "linear fit"})
        ends = np.concatenate([y, curves[-1]["y"]]) if f else y
        for k, v, pad in (("xlim", x, 0.1), ("ylim", ends, 0.12)):
            h = float(np.ptp(v)) or abs(float(v[0])) * 0.2 or 1.0
            cfg[k] = [float(v.min()) - pad * h, float(v.max()) + (pad + (0.06 if k == "ylim" else 0.0)) * h]
        if not st["x_auto"]:
            cfg["xlim"] = [st["x_min"], st["x_max"]]
        x0, x1 = cfg["xlim"]
        for lab in labels:                                   # Seite: weg von der Geraden; am Rand nach innen, damit der Name ganz im Bild steht
            p, half = lab.pop("_p"), 0.5 * core.label_kw(cfg)["fontsize"] * 0.6 * len(lab["text"]) / (72 * cfg["figsize_in"][0] * 0.8)
            at = (p["x"] - x0) / ((x1 - x0) or 1.0)
            under = f and p["y"] < f["a"] + f["b"] * p["x"]
            lab["side"] = "right" if at - half < 0.015 else "left" if at + half > 0.985 else "below" if under else "above"
        if st["ymax"] > 0:
            cfg["ylim"][1] = st["ymax"]
        cfg["xlabel"], cfg["ylabel"], cfg["legend"] = d["ax"]["x"][2], d["ax"]["y"][2], False
        return cfg, curves, labels, []

    def hover_text(self, x, val, name):
        return "" if val is None else f"{name}  ·  x = {x:.5g}, y = {val:.5g}".replace("-", "−")

    # -- Messung je Zeile ---------------------------------------------------------------------------------------------------
    def measurement_of(self, m, rec):
        names = []
        for a in "xy":
            key, opts = self.choice(a, rec)
            if len(opts) > 1:
                names.append(next((n for i, n in opts if i == m.get(key)), opts[0][1]))
        return ", ".join(dict.fromkeys(names))

    def show_member(self):
        if not hasattr(self, "cmb_meas"):
            return
        m = self.current_member()
        keep, self._loading = self._loading, True
        rec = self.page.records[m["dir"]] if m else None
        for a in "xy":
            w, p, e = self.cmb_meas[a], self.cmb_pick[a], self.ed_val[a]
            w.clear()
            p.clear()
            key, opts = self.choice(a, rec) if rec else (None, [])
            for i, n in opts:
                w.addItem(n, i)
            if key:
                w.setCurrentIndex(max(0, w.findData(m.get(key))))
            free = self.st[a].get("kind") != "auto"
            got = (numbers(self.cell(a, rec, m)) or []) if rec and not free else []
            p.addItem(T("cmp_xy_choose"), None)
            for _v, _u, t in got:
                p.addItem(t, t)
            p.setCurrentIndex(max(0, p.findData(((m or {}).get("pick") or {}).get(a))))
            e.setText(((m or {}).get("vals") or {}).get(a, ""))
            same = a == "y" and key and key == self.choice("x", rec)[0]       # x und y aus derselben Messung: ein Feld
            self.form_det.setRowVisible(w, len(opts) > 1 and not same)
            self.form_det.setRowVisible(p, len(got) > 1)
            self.form_det.setRowVisible(e, free)
        self.det.setEnabled(m is not None)
        self._loading = keep

    def detail_changed(self, *_):
        m = self.current_member()
        if self._loading or m is None:
            return
        rec = self.page.records[m["dir"]]
        for a in "xy":
            key, opts = self.choice(a, rec)
            if len(opts) > 1 and not (a == "y" and key == self.choice("x", rec)[0]):
                m[key] = self.cmb_meas[a].currentData()
            for name, v in (("pick", self.cmb_pick[a].currentData()), ("vals", self.ed_val[a].text().strip())):
                own = dict(m.get(name) or {})
                own.pop(a, None)
                if v:
                    own[a] = v
                if own:
                    m[name] = own
                else:
                    m.pop(name, None)
        self.fill_members()
        self.timer.start()

    # -- Texte --------------------------------------------------------------------------------------------------------------
    def fit_text(self, d):
        """„slope 0.52 ± 0.03 V per eV, intercept …, R² = 0.98“ (HTML)."""
        f = d["fit"]
        b, se = core.fmt_ve(f["b"], f["se"]) if f["se"] > 0 else (f"{f['b']:.4g}".replace("-", "−"), None)
        ux, uy = (CMP._html(d["ax"][a][1]) for a in "xy")
        unit = f" {uy or '1'} per {ux}" if ux else f" {uy}" if uy else ""
        r2 = f", <i>R</i><sup>2</sup> = {core.r2_text(f['r2'])}" if f["r2"] is not None else ""
        return f"slope {b}" + (f" ± {se}" if se else "") + unit + f", intercept {f['a']:.4g}".replace("-", "−") + (f" {uy}" if uy else "") + r2

    def conditions(self, d):
        """Referenz, Methode, Lösungsmittel der Werte; gleiche einmal, sonst je Verbindung."""
        from elucida.si.lines import chem_html
        out = []
        for a in "xy":
            vals = [(p["rec"]["name"], p["c" + a][1]) for p in d["pts"]]
            kind = next((p["c" + a][0] for p in d["pts"] if p["c" + a][0]), "")
            if kind == "method":
                out.append("calculated at " + CMP._per_compound(vals, html.escape))
            elif kind == "solvent":
                out.append("in " + CMP._per_compound(vals, chem_html))
            elif kind == "fit":
                out.append("capacity loss from a fit of the discharge capacity: " + CMP._per_compound(vals, html.escape))
        return "; ".join(t for t in dict.fromkeys(out) if t[-3:] != "in " and not t.endswith(("at ", ": ")))

    def si_caption(self, name):
        d = CMP._quiet(self.data)
        if not d["pts"]:
            return ""
        x, y = (CMP._html(d["ax"][a][0]) for a in "xy")
        h = f"{y} against {x} of {CMP._join_names([p['rec']['name'] for p in d['pts']])}"
        ref = next((p["c" + a][1] for p in d["pts"][:1] for a in "xy" if p["c" + a][2] and p["c" + a][1]), "")
        if ref:
            from elucida.tabs import cv as CV
            from elucida.tabs import xray as XRAY
            h += " (potentials vs. " + XRAY.to_html(re.sub(r"\$([\^_]\{[^}]*\})\$", r"\1", CV.axis_ref(ref))) + ")"
        c = self.conditions(d)
        h += f"; {c}." if c else "."
        if d["fit"]:
            h += f" Dashed: unweighted linear least-squares fit of the {len(d['pts'])} points ({self.fit_text(d)})."
        return h

    @TBL.marks
    def methods_text(self):
        from PySide6.QtGui import QTextDocumentFragment
        d = CMP._quiet(self.data)
        if not d["pts"]:
            return ""
        t = "The values are plotted as rounded in the respective evaluation."
        if d["fit"]:
            t += (f" A straight line was fitted to the {len(d['pts'])} points by unweighted linear least squares: {self.fit_text(d)}. The error of the slope is its "
                  "standard error from the fit; uncertainties of the individual values are not included.")
        return QTextDocumentFragment.fromHtml(t).toPlainText()

    def _build_si_page(self):
        super()._build_si_page()
        self._methods_actions[1].hide()                      # „Aufbau-Text“ gehört dem Tab einer Methode, nicht einem Vergleich
