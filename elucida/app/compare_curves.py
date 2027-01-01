"""elucida/app/compare_curves.py - Vergleichsart „Messkurven“: dieselbe Messart von mehreren Verbindungen oder mehrere Messungen
einer Verbindung in einem Bild, für alle Messarten mit denselben Reglern (Anordnung, Abstand, Faktor, Versatz, Balken).

Die Kurven kommen fertig aus dem Stand der Verbindung (`compare_traces`), mit Achsentitel, Einheit und Bedingungen. Eine andere
Achse, Einheit oder Messart als die erste Kurve kommt nicht ins Bild, verschiedene Bedingungen nennt ein Hinweis. Die einzigen
Rechnungen sind Normierung, Faktor und Versatz je Kurve; sie stehen in Unterschrift und Methodentext, die CSV behält die Messwerte."""
from __future__ import annotations

import html
import re

import numpy as np
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QGroupBox, QWidget

from elucida.app import compare_traces as TR
from elucida.app import comparison as CMP
from elucida.app.i18n import T
from elucida.app.style import make_form
from elucida.core import log_axis as LOG
from elucida.core import tables as TBL
from elucida.core import tddft as X
from elucida.core import uvvis as core
from elucida.tabs import base as TABS

# Inhalt -> Vorgaben: stack (gestapelt), norm (None | "max" | "range"; on = Vorgabe an), base (Grundlinie bei 0), bar, log, pad (Rand der x-Achse)
RULES = {
    "chrom": dict(stack=True, norm="max", base=True, bar=True), "tga": dict(bar=True), "dsc": dict(stack=True, bar=True),
    "raman": dict(stack=True, norm="range", on=True, base=True, numbers=False), "hrms": dict(stack=True, base=True, pad=0.02, peaks=True),
    "exc": dict(norm="max", on=True), "decay": dict(norm="max", on=True, log=True), "sec_e": dict(pad=0.03),
    "hcell_q": dict(bar=True, pad=0.02), "hcell_t": dict(bar=True, pad=0.02), "elys_i": dict(bar=True, pad=0.02), "elys_q": dict(bar=True, pad=0.02),
    "pxrd": dict(stack=True, norm="range", on=True, base=True, numbers=False)}
TITLE = {"chrom": ("Chromatogram", "Chromatograms"), "tga": ("Thermogravimetric analysis",) * 2, "dsc": ("Differential scanning calorimetry",) * 2,
         "raman": ("Raman spectrum", "Raman spectra"), "hrms": ("High-resolution mass spectrum", "High-resolution mass spectra"),
         "exc": ("Excitation spectrum", "Excitation spectra"), "decay": ("Photoluminescence decay", "Photoluminescence decays"),
         "sec_e": ("Absorbance against potential during the spectroelectrochemistry",) * 2,
         "hcell_q": ("Charge–discharge curve", "Charge–discharge curves"), "hcell_t": ("Potential against time during the cycling",) * 2,
         "elys_i": ("Current during the electrolysis",) * 2, "elys_q": ("Charge during the electrolysis",) * 2,
         "pxrd": ("Powder X-ray diffraction pattern", "Powder X-ray diffraction patterns")}
CURVE = {"chrom": "chromatogram", "tga": "curve", "dsc": "curve", "raman": "spectrum", "exc": "spectrum", "decay": "decay", "pxrd": "pattern"}
T_UNITS = (("h", 1 / 3600, 7200), ("min", 1 / 60, 600), ("s", 1.0, 0))      # wie die Elektrolyse im Tab
PREFIX = (("", 1.0), ("m", 1e3), ("µ", 1e6))
LINE_W = 1.2


def num(v, d=6):
    return f"{v:.{d}g}".replace("-", "−")


def quantity(axis):
    """„mass [%]“ -> („mass“, „%“)."""
    q, _, u = axis.partition(" [")
    return q, u.rstrip("]")


def plain(axis):
    """Achsentitel als Klartext für Hinweise („E [V vs. Fc0/+]“)."""
    return re.sub(r"\$|\\mathregular|[\^_{}]", "", axis)


class CurvesTab(CMP.CompareTab):
    KIND = "curves"
    SI_PAGE = True
    LABEL_CARD = True
    X_RANGE = (-1e6, 1e6, 3, 1.0)
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, x_min=0.0, x_max=100.0, ymax=0.0, members=[], content="", stack=None, stack_gap=1.1,
                         normalize=None, log=None, peaks=None, fit=False, scale_bar=False, structures=False, struct_color=True, struct_w=0.0)
    CHECKS = ("normalize", "log", "peaks", "fit", "scale_bar", "structures", "struct_color")
    _screen = False

    # -- Karten ----------------------------------------------------------------------------------------------------------
    def contents(self):
        """Inhalte, von denen es im Projekt Kurven gibt oder nach „Aktualisieren“ geben kann (Stand fehlt oder ist veraltet)."""
        recs = [self.page.records[m["dir"]] for m in self.members()]
        return [c for c in TR.SOURCE if any(CMP.status(r, "curves", {"content": c}) != "none" for r in recs)]

    def build_controls(self):
        if self.st["content"] not in TR.SOURCE:               # neuer Vergleich: erste vorhandene Messart
            self.st["content"] = next(iter(self.contents()), "hcell_q")
        super().build_controls()

    def rule(self, key):
        return RULES[self.st["content"]].get(key)

    def on(self, key):
        """Gilt die Darstellung? None im Zustand = Vorgabe der Messart."""
        st, r = self.st, RULES[self.st["content"]]
        if key == "log":
            return bool(r.get("log")) and st["log"] is not False
        if key == "stack":
            return not self.on("log") and bool(r.get("stack") if st["stack"] is None else st["stack"])
        if key == "normalize":
            return bool(r.get("norm")) and bool(r.get("on") if st["normalize"] is None else st["normalize"])
        if key == "peaks":
            return bool(r.get("peaks") if st["peaks"] is None else st["peaks"])
        if key == "scale_bar":
            return bool(r.get("bar") and st["scale_bar"])
        return bool(st[key])

    def kind_controls(self):
        st = self.st
        self.det = QGroupBox(T("cmp_member"))
        f = make_form(self.det)
        self.cmb_trace = QComboBox()
        self.cmb_trace.setToolTip(T("cmp_cv_trace_tip"))
        self.cmb_trace.currentIndexChanged.connect(self.detail_changed)
        f.addRow(T("cmp_measurement"), self.cmb_trace)
        self.sp_factor = QDoubleSpinBox(decimals=3, minimum=0.001, maximum=1e6, singleStep=0.1, value=1.0)
        self.sp_factor.setToolTip(T("cmp_factor_tip"))
        f.addRow(T("cmp_factor"), self.sp_factor)
        self.sp_shift = QDoubleSpinBox(decimals=2, minimum=-20.0, maximum=20.0, singleStep=0.1, value=0.0)
        self.sp_shift.setToolTip(T("cmp_shift_tip"))
        f.addRow(T("cmp_shift"), self.sp_shift)
        self.sp_bar = TABS.scale_bar_spin(0.0)
        self.sp_bar.setToolTip(T("cmp_bar_unit_tip"))
        f.addRow(T("cv_scale_bar_v"), self.sp_bar)
        for w in (self.sp_factor, self.sp_shift, self.sp_bar):
            w.valueChanged.connect(self.detail_changed)
        self.form_det = f
        self.lv.addWidget(self.det)
        g = QGroupBox(T("cv_display"))
        f = make_form(g)
        self.cmb_content = QComboBox()
        self.cmb_content.setToolTip(T("cmp_cv_content_tip"))
        have = self.contents()
        for c in TR.SOURCE:
            if c in have or c == st["content"]:
                self.cmb_content.addItem(T("cmp_cc_" + c), c)
        self.cmb_content.setCurrentIndex(max(0, self.cmb_content.findData(st["content"])))
        self.cmb_content.currentIndexChanged.connect(self.content_changed)
        f.addRow(T("cmp_content"), self.cmb_content)
        self.cmb_stack = QComboBox()
        for on in (True, False):
            self.cmb_stack.addItem(T("cmp_stacked" if on else "cmp_overlaid"), on)
        self.cmb_stack.currentIndexChanged.connect(self.display_changed)
        f.addRow(T("cmp_arrange"), self.cmb_stack)
        self.sp_gap = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=20.0, singleStep=0.1, value=st["stack_gap"])
        self.sp_gap.setToolTip(T("cmp_gap_tip"))
        self.sp_gap.valueChanged.connect(self.changed)
        f.addRow(T("cmp_gap"), self.sp_gap)
        self.sp_struct_w = self.struct_size_spin()
        self.cb = {}
        text = {"normalize": "cmp_normalize", "scale_bar": "cv_scale_bar", "structures": "cmp_structures", "struct_color": "cmp_struct_color"}
        for key in self.CHECKS:
            cb = self.cb[key] = QCheckBox(T(text.get(key, "cmp_cv_" + key)))
            cb.toggled.connect(self.display_changed)
            f.addRow(cb)
        self.cb["normalize"].setToolTip(T("cmp_cv_normalize_tip"))
        self.cb["log"].setToolTip(T("cmp_cv_log_tip"))
        self.cb["scale_bar"].setToolTip(T("cmp_cv_bar_tip"))
        f.addRow(T("cmp_struct_size"), self.sp_struct_w)
        self.sp_struct_w.valueChanged.connect(self.changed)
        self.form = f
        self.lv.addWidget(g)
        self.show_display()

    def show_display(self):
        """Felder auf das stellen, was gilt; was es bei dieser Messart nicht gibt, verschwindet."""
        keep, self._loading = self._loading, True
        self.cmb_stack.setCurrentIndex(0 if self.on("stack") else 1)
        for k, cb in self.cb.items():
            cb.setChecked(self.on(k))
        self._loading = keep
        c, tr = self.st["content"], self._any_trace()
        log = self.on("log")
        for w, on in ((self.cmb_stack, not log), (self.sp_gap, self.on("stack")), (self.cb["normalize"], bool(self.rule("norm"))),
                      (self.cb["log"], bool(self.rule("log"))), (self.cb["peaks"], any(t.get("labels") for t in tr)),
                      (self.cb["fit"], any(t.get("fit") for t in tr)), (self.cb["scale_bar"], bool(self.rule("bar"))),
                      (self.cb["struct_color"], self.st["structures"]), (self.sp_struct_w, self.st["structures"])):
            self.form.setRowVisible(w, bool(on))
        self.form_det.setRowVisible(self.sp_shift, not log)   # log-Achse: ein Versatz wäre ein Faktor
        self.form_det.setRowVisible(self.sp_bar, self.on("scale_bar"))
        self.cmb_content.setEnabled(self.cmb_content.count() > 1)
        return c

    def _any_trace(self):
        return [t for m in self.members() for t in TR.traces(self.page.records[m["dir"]], self.st["content"])]

    def display_changed(self, *_):
        if self._loading:
            return
        self.changed()
        self.show_display()

    def collect(self):
        st, r = self.st, RULES[self.st["content"]]
        auto = {"stack": bool(r.get("stack")), "normalize": bool(r.get("on")), "log": bool(r.get("log")), "peaks": bool(r.get("peaks"))}
        new = {k: cb.isChecked() for k, cb in self.cb.items()}
        if not self.on("log"):
            new["stack"] = bool(self.cmb_stack.currentData())
        for k, v in new.items():
            st[k] = None if auto.get(k) == v else v          # Vorgabe der Messart nicht festschreiben
        st.update(stack_gap=self.sp_gap.value(), struct_w=self.sp_struct_w.value())

    def content_changed(self, *_):
        c = self.cmb_content.currentData()
        if self._loading or not c or c == self.st["content"]:
            return
        self.st.update(content=c, stack=None, normalize=None, log=None, peaks=None)
        for m in self.members():                              # Faktor, Versatz und Balken gehörten zur anderen Größe
            for k in ("factor", "shift", "bar"):
                m.pop(k, None)
        self.show_display()
        self.pin()
        self.fill_members()
        self.changed()

    def y_kind(self):
        return f"_{self.st['content']}" + ("_norm" if self.on("normalize") else "")

    def axis_slot(self, k):
        return (self.y_kind() if k == "y" else f"_{self.st['content']}"), 1.0

    field_kind = axis_slot

    # -- Messung je Zeile ------------------------------------------------------------------------------------------------
    def trace_of(self, rec, m):
        """Gewählte Kurve der Zeile, sonst die nächste noch nicht gezeigte."""
        c = self.st["content"]
        ts = TR.traces(rec, c)
        own = next((t for t in ts if t["uid"] == (m.get("trace") or {}).get(c)), None)
        if own is not None or not ts:
            return own
        same = [x for x in self.st["members"] if x["dir"] == m["dir"]]
        uids = {t["uid"] for t in ts}
        used = {(x.get("trace") or {}).get(c) for x in same}
        free = [t for t in ts if t["uid"] not in used] or ts
        auto = [x for x in same if (x.get("trace") or {}).get(c) not in uids]
        return free[min(next((i for i, x in enumerate(auto) if x is m), 0), len(free) - 1)]

    def _pin(self, m):
        t = self.trace_of(self.page.records[m["dir"]], m)
        if t is not None:
            m["trace"] = dict(m.get("trace") or {}, **{self.st["content"]: t["uid"]})

    def pin(self):
        """Steht eine Verbindung mehrmals da, ihre Messungen festschreiben: Umordnen darf sie nicht vertauschen."""
        for m in self.members():
            if self._dup(m):
                self._pin(m)

    def add_measurement(self):
        m = self.current_member()
        if m is None:
            return
        self._pin(m)
        super().add_measurement()
        for k in ("factor", "shift", "bar", "trace"):
            self.current_member().pop(k, None)
        self.pin()
        self.fill_members()

    def measurement_of(self, m, rec):
        t = self.trace_of(rec, m)
        return t["what"] if t is not None else ""

    def show_member(self):
        if not hasattr(self, "cmb_trace"):
            return
        m = self.current_member()
        self._loading = True
        self.cmb_trace.clear()
        rec = self.page.records[m["dir"]] if m else None
        for t in TR.traces(rec, self.st["content"]) if rec else ():
            self.cmb_trace.addItem(t["what"] or "–", t["uid"])
        t = self.trace_of(rec, m) if rec else None
        if t is not None:
            self.cmb_trace.setCurrentIndex(max(0, self.cmb_trace.findData(t["uid"])))
        for w, k, auto in ((self.sp_factor, "factor", 1.0), (self.sp_shift, "shift", 0.0), (self.sp_bar, "bar", 0.0)):
            w.setValue(float((m or {}).get(k, auto)))
        self.det.setEnabled(t is not None)
        self._loading = False

    def detail_changed(self, *_):
        m = self.current_member()
        if self._loading or m is None or self.cmb_trace.currentData() is None:
            return
        m["trace"] = dict(m.get("trace") or {}, **{self.st["content"]: self.cmb_trace.currentData()})
        for k, w, auto in (("factor", self.sp_factor, 1.0), ("shift", self.sp_shift, 0.0), ("bar", self.sp_bar, 0.0)):
            if w.value() != auto:                            # nur mit eigenem Wert gespeichert
                m[k] = w.value()
            else:
                m.pop(k, None)
        self.fill_members()
        self.timer.start()

    # -- Daten fürs Bild ---------------------------------------------------------------------------------------------------
    def rows(self):
        """-> ([(Mitglied, Verbindung, Kurve)], [Hinweis: nicht gezeigt], [Hinweis: verschiedene Bedingungen])."""
        rows, missing, out, c = [], [], {}, self.st["content"]
        norm = self.on("normalize")
        for m in self.drawn():
            rec = self.rec(m)
            t = self.trace_of(rec, m)
            if t is None:
                if CMP.status(rec, "curves", self.st) in ("outdated", "missing"):
                    missing.append(rec["name"])
                continue
            if rows:
                first = rows[0][2]
                if t["xl"] != first["xl"]:
                    out.setdefault(T("cmp_cv_out_axis", a=plain(t["xl"]), b=plain(first["xl"]), names="{names}"), []).append(rec["name"])
                    continue
                if t["yl"] != first["yl"] and not norm:
                    out.setdefault(T("cmp_cv_out_axis", a=plain(t["yl"]), b=plain(first["yl"]), names="{names}"), []).append(rec["name"])
                    continue
                a, b = t.get("range"), first.get("range")
                if a and b and (a[1] < b[0] or a[0] > b[1]) and self.own_xlim() is None:      # Massenspektren ganz verschiedener Ionen
                    out.setdefault(T("cmp_cv_out_range", names="{names}"), []).append(rec["name"])
                    continue
                k = next((k for k, v in (first.get("same") or {}).items() if (t.get("same") or {}).get(k) != v), None)
                if k:
                    out.setdefault(T("cmp_cv_out_" + k, a=(t["same"] or {}).get(k), b=first["same"][k], names="{names}"), []).append(rec["name"])
                    continue
            rows.append((m, rec, t))
        skipped = [t.replace("{names}", ", ".join(dict.fromkeys(ns))) for t, ns in out.items()]
        if missing:
            skipped.append(T("cmp_missing_note", names=", ".join(dict.fromkeys(missing))))
        told = []
        for k in dict.fromkeys(k for *_x, t in rows for k in (t.get("vary") or {})):
            vals = [((t.get("vary") or {}).get(k) or "", rec["name"]) for _m, rec, t in rows]
            if len({v for v, _n in vals}) > 1:
                told.append(T("cmp_cv_vary", what=T("cmp_vary_" + k), vals=", ".join(f"{v or T('cmp_cv_unknown')} ({n})" for v, n in vals)))
        if c == "dsc" and any((t.get("same") or {}).get("exo") == "?" for *_x, t in rows):
            told.append(T("cmp_cv_exo_unknown"))
        return rows, skipped, told

    def own_xlim(self):
        """Eigener x-Bereich (Achsen-Thema, alte Felder) oder None; der gemeinsame Bereich einer Zusammenstellung zählt nicht."""
        own = self.axes_own().get("x")
        if own:
            return sorted(map(float, own))
        return None if self.st["x_auto"] else sorted((self.st["x_min"], self.st["x_max"]))

    def units(self, rows):
        """Anzeigeeinheit der Elektrolysen (gleich für alle Kurven) -> (Faktor x, Faktor y, Titel x, Titel y, Einheit y)."""
        t = rows[0][2]
        fam = t.get("fam")
        if not fam:
            return 1.0, 1.0, t["xl"], t["yl"], t["unit"]
        tmax = max(max(r[2]["x"]) for r in rows)
        ymax = max(max(abs(v) for v in r[2]["y"] if v is not None) for r in rows)
        tu, fx, _ = next(u for u in T_UNITS if tmax >= u[2])
        pre, fy = next((p for p in PREFIX if ymax * p[1] >= 1), PREFIX[-1])
        return fx, fy, f"t [{tu}]", f"{fam} [{pre}{t['unit']}]", pre + t["unit"]

    def data(self):
        """Alles, was Bild, Unterschrift und Methodentext brauchen -> dict(rows=[dict(m, rec, t, x, v, f, sub, y)], xl, yl, unit, lim,
        skipped, told). v: Messwert in der Anzeigeeinheit, y = (v − sub) · f (ohne Stapelabstand)."""
        rows, skipped, told = self.rows()
        out = dict(rows=[], skipped=skipped, told=told, lim=self.own_xlim(), xl="", yl="", unit="")
        if not rows:
            return out
        fx, fy, out["xl"], out["yl"], out["unit"] = self.units(rows)
        lim, norm = out["lim"], self.rule("norm") if self.on("normalize") else None
        empty, flat = [], []
        for m, rec, t in rows:
            x = np.asarray(t["x"], float) * fx
            v = np.asarray([np.nan if q is None else q for q in t["y"]], float) * fy
            at = np.isfinite(v) & (True if lim is None else (x >= lim[0]) & (x <= lim[1]))
            if not at.any():
                empty.append(rec["name"])
                continue
            f = float(m.get("factor") or 1.0)
            sub = float(v[at].min()) if norm == "range" else 0.0
            top = float(v[at].max()) - sub
            if norm and top <= 0:                             # nichts, worauf sich normieren ließe
                flat.append(rec["name"])
                continue
            n = 1.0 / top if norm else 1.0
            out["rows"].append(dict(m=m, rec=rec, t=t, x=x, v=v, at=at, n=n, f=n * f, sub=sub, y=(v - sub) * n * f))
        for names, key in ((empty, "cmp_cv_outside"), (flat, "cmp_cv_flat")):
            if names:
                skipped.append(T(key, names=", ".join(names)))
        rs = out["rows"]
        log, stack = self.on("log"), self.on("stack")
        span = max((float(np.ptp(r["y"][r["at"]])) for r in rs), default=1.0) or 1.0
        # gestapelt mit Zahlen an den Peaks: so viel mehr Abstand, dass sie unter der Kurve darüber stehen
        gap = self.st["stack_gap"] + (0.25 if self.on("peaks") and self.st["stack_gap"] >= 1 and any(r["t"].get("labels") for r in rs) else 0.0)
        for k, r in enumerate(rs):
            shift = 0.0 if log else float(r["m"].get("shift") or 0.0)
            r["off"] = ((len(rs) - 1 - k) * gap if stack else 0.0) * span + shift * span
            r["shift"] = shift
        out.update(span=span, log=log, stack=stack and len(rs) > 1, norm=norm)
        return out

    def _build(self, fig):
        self._screen = fig is not None and isinstance(fig.canvas, QWidget)
        try:
            return super()._build(fig)
        finally:
            self._screen = False

    def told(self, texts):
        """Nicht Gezeigtes mit Grund unter das Bild; beim Export auch in dessen Meldung."""
        for text in texts:
            self.add_note(text)
            if not self._screen:
                self.main.skip_part(text, part=T("cmp_kind_curves"), withheld=True)

    def figure_spec(self):
        st, cfg = self.st, self.base_cfg()
        d = self.data()
        self.told(d["skipped"])
        for text in d["told"]:
            self.add_note(text)
        rs = d["rows"]
        if not rs:
            return None
        log, stack = d["log"], d["stack"]
        curves, labels, sticks, traces = [], [], [], []
        Y = (lambda y: LOG.log10(y)) if log else (lambda y: y)                                           # noqa: E731
        for i, r in enumerate(rs):
            m, t, name, x = r["m"], r["t"], r["rec"]["name"], r["x"]
            y = Y(r["y"]) + r["off"]
            c = {"member": m["key"], "x": x, "y": y, "val": r["v"], "color": m["color"], "label": name, "lw": LINE_W, "ls": self.dash(m),
                 "ylabel": self.raw_label(d, r)}
            if t.get("marker"):
                c["marker"] = "o"
            if t.get("sticks"):                               # Linien bis zur Grundlinie; die Peaks selbst für CSV, Anzeige und Klick
                sx, sy = np.repeat(x, 3), np.repeat(y, 3)
                sy[0::3] = sy[2::3] = r["off"]
                curves.append(dict(c, x=sx, y=sy, aux=True, lw=0.9))
                c.update(label=None, tag=name, ls="none")
            curves.append(c)
            if st["fit"] and t.get("fit"):
                fy = np.asarray([np.nan if q is None else q for q in t["fit"]["y"]], float)
                curves.append({"x": np.asarray(t["fit"]["x"], float), "y": Y((fy - r["sub"]) * r["f"]) + r["off"], "val": fy, "color": "black", "lw": 0.9,
                               "ls": "--", "label": None, "tag": f"{name}, fit", "ylabel": self.raw_label(d, r)})
            traces.append((m, r["rec"], x, y))
            if self.on("peaks"):
                for j, (px, py, text, side) in enumerate(t.get("labels") or ()):
                    if d["lim"] is None or d["lim"][0] <= px <= d["lim"][1]:
                        labels.append({"key": f"label_{m['key']}_{j}", "lam": px, "y": float(Y((py - r["sub"]) * r["f"]) + r["off"]), "text": text,
                                       "side": side, "color": m["color"], "off_lines": True})
        cfg["xlim"] = d["lim"] or self.auto_xlim(rs)
        seen = [dict(c, y=c["y"][(c["x"] >= cfg["xlim"][0]) & (c["x"] <= cfg["xlim"][1])]) for c in curves]
        ally = np.concatenate([c["y"][np.isfinite(c["y"])] for c in seen])
        h = float(ally.max() - ally.min()) or 1.0
        low = 0.02 if self.rule("base") else 0.06
        cfg["ylim"] = [float(ally.min()) - low * h, float(ally.max()) + (0.16 if labels else 0.08) * h]
        if log and d["norm"]:                                 # Untergrund der Messung, nicht einzelne Nullen
            cfg["ylim"][1] = float(ally.max()) + 0.05 * h
        if st["ymax"] > 0:
            cfg["ylim"][1] = float(LOG.log10([st["ymax"]])[0]) if log else st["ymax"]
        cfg["xlabel"], cfg["ylabel"] = d["xl"], self.y_title(d)
        cfg["y_log"] = log
        true = not stack and self.rule("numbers") is not False and all(r["f"] == r["n"] and not r["shift"] for r in rs)
        cfg["y_axis"] = "numbers" if true else "no_numbers" if cfg["frame"] or not self.rule("base") else "off"
        if self.on("scale_bar"):
            cfg["scale_bars"] = self.bars(d, curves, cfg["ylim"][1] - cfg["ylim"][0])
        if stack and st["stack_gap"] > 0:                     # Namen neben den Kurven
            cfg["legend"] = False
            cfg["right_ticks"] = [(r["off"] + (0.0 if self.rule("base") else float(np.nanmedian(r["y"][r["at"]]))), r["rec"]["name"], r["m"]["color"])
                                  for r in rs]
        else:
            cfg["legend"], cfg["legend_beside"] = len(rs) > 1, True
        if st["structures"]:
            cfg["images"] = self.struct_images(dict(cfg, xlim=cfg["xlim"]), traces)
        return cfg, curves, labels, sticks

    def struct_images(self, cfg, traces):
        keep, self.st = self.st, dict(self.st, stack=self.on("stack"))      # None im Zustand heißt „Vorgabe der Messart“
        try:
            return super().struct_images(cfg, traces)
        finally:
            self.st = keep

    def auto_xlim(self, rs):
        ends = [r["t"].get("range") or (np.nanmin(r["x"]), np.nanmax(r["x"])) for r in rs]
        lo, hi = float(min(e[0] for e in ends)), float(max(e[1] for e in ends))
        pad = (self.rule("pad") or 0.0) * ((hi - lo) or 1.0) if not any(r["t"].get("range") for r in rs) else 0.0
        return [lo - pad, hi + pad] if hi > lo else [lo - 0.5, hi + 0.5]

    def y_title(self, d):
        q, u = quantity(d["yl"])
        own = any(r["f"] != r["n"] for r in d["rows"])
        if d["norm"]:
            return ("scaled " if own else "normalized ") + ("intensity" if q == "counts" else q)
        return f"{q} (scaled)" if own else d["yl"]

    def raw_label(self, d, r):
        """Spaltentitel der CSV: Größe und Einheit der Messwerte, dazu was das Bild daraus macht."""
        q, u = quantity(r["t"]["yl"] if not r["t"].get("fam") else d["yl"])
        how = ([f"minimum {num(r['sub'])} subtracted"] if r["sub"] else []) + ([f"factor {num(r['f'])}"] if r["f"] != 1.0 else [])
        return (f"{q} [{u}]" if u else q) + (f" (as measured; in the figure: {', '.join(how)})" if how else "")

    def bars(self, d, curves, height):
        """Maßstabsbalken wie im CV-Stapel: ein gemeinsamer oder je Kurve einer, mit dem wirklichen Messwert."""
        rs, unit, out = d["rows"], d["unit"], []
        each = len({r["f"] for r in rs}) > 1 or any(r["t"]["unit"] != rs[0]["t"]["unit"] for r in rs)
        own = next((r["m"]["bar"] for r in rs if r["m"].get("bar")), 0.0)
        by = {c["member"]: c for c in curves if c.get("member")}
        for r in rs if each else rs[:1]:
            span = float(np.ptp(r["v"][r["at"]])) if each else max(float(np.ptp(q["v"][q["at"]])) for q in rs)
            v, text = X.scale_bar(r["m"].get("bar") if each else own, span, r["t"]["unit"] if d["norm"] else unit)
            if v * r["f"] >= height:
                self.add_note(T("cv_scale_bar_long"))
                continue
            out.append((f"scale_bar_{r['m']['key']}" if each else "scale_bar", v * r["f"], text, r["m"]["color"] if each else "black",
                        float(np.nanmedian(by[r["m"]["key"]]["y"])) if each else None))
        return out

    def axes_apply(self, cfg):
        """Eigene y-Grenzen gelten in der Einheit der Achse, auch wenn das Bild den Logarithmus zeichnet."""
        auto = list(cfg["ylim"])
        super().axes_apply(cfg)
        own = self.axes_own().get("y")
        if cfg.get("y_log"):
            cfg.pop("y_step", None)
            if own:
                lim = [float(v) for v in LOG.log10(own)]
                cfg["ylim"] = [v if np.isfinite(v) else a for v, a in zip(lim, auto)]

    def hover_text(self, x, val, name):
        q, u = quantity(plain(self.F.cfg.get("xlabel") or "x"))
        head = f"{q} = {num(x, 5)} {u.partition(' vs.')[0]}".rstrip()
        return head + (f"  ·  {num(val, 4)}" if val is not None and np.isfinite(val) else "") + (f"  ·  {name}" if name else "")

    # -- Texte --------------------------------------------------------------------------------------------------------------
    def range_text(self, d):
        """„ between 1540 and 1660 cm-1“ bei eigenem Bereich, sonst leer."""
        if d["lim"] is None:
            return ""
        from elucida.si.lines import chem_html
        u = quantity(plain(d["xl"]))[1]
        return f" between {num(d['lim'][0])} and {num(d['lim'][1])}" + (f" {chem_html(u)}" if u and " vs" not in u else "")

    def changes(self, d):
        """Sätze zu allem, was das Bild gegenüber den Messwerten ändert (HTML); gleich in Unterschrift und Methodentext."""
        rs, c, out = d["rows"], self.st["content"], []
        if d["norm"]:
            what = CURVE.get(c, "curve")
            out.append(f"From each {what} its lowest value{self.range_text(d)} was subtracted and the result divided by its highest value." if d["norm"] == "range"
                       else f"Each {what} is divided by its highest value{self.range_text(d)}.")
        own = [(r["rec"]["name"], r["f"] / r["n"]) for r in rs]
        if any(abs(v - 1) > 1e-9 for _n, v in own):
            out.append("Values multiplied by " + CMP._per_compound([(n, "" if abs(v - 1) < 1e-9 else f"{v:g}") for n, v in own], str) + ".")
        if d["stack"] and self.st["stack_gap"] > 0:
            out.append("Curves are offset vertically.")
        elif any(r["shift"] for r in rs):
            out.append("Curves offset vertically: " + CMP._join_names([r["rec"]["name"] for r in rs if r["shift"]]) + ".")
        return out

    def hows(self, d):
        """Was schon vor dem Vergleich gerechnet ist; gleiche Sätze einmal."""
        groups = {}
        for r in d["rows"]:
            if r["t"].get("how"):
                groups.setdefault(r["t"]["how"], []).append(r["rec"]["name"])
        return [h if len(ns) == len(d["rows"]) else f"{CMP._join_names(ns)}: {h}" for h, ns in groups.items()]

    def si_caption(self, name):
        d = CMP._quiet(self.data)
        rs, c = d["rows"], self.st["content"]
        if not rs:
            return ""
        names = [r["rec"]["name"] for r in rs]
        conds = [r["t"].get("cond") or "" for r in rs]
        if len(set(conds)) > 1:                              # was der Name schon nennt („505 nm“), nicht noch einmal
            conds = ["" if r["t"]["what"] and r["t"]["what"] in n and r["t"]["what"] in c_ else c_ for n, r, c_ in zip(names, rs, conds)]
        cond = CMP._per_compound(list(zip(names, conds)), str)
        inside = "; ".join(x for x in ("from top to bottom" if d["stack"] and self.st["stack_gap"] > 0 else "", cond) if x)
        h = f"{TITLE[c][len(rs) > 1]} of {CMP._join_names(names)}" + (f" ({inside})" if inside else "") + "."
        ref = quantity(d["yl"] if c.startswith("hcell") else d["xl"])[1].partition(" vs. ")[2]
        if ref:
            from elucida.tabs import xray as XRAY
            h += " Potentials vs. " + XRAY.to_html(re.sub(r"\$([\^_]\{[^}]*\})\$", r"\1", ref)) + "."
        more = self.hows(d) + self.changes(d)
        if d["log"]:
            more.append("Logarithmic intensity axis.")
        fits = [(r["rec"]["name"], r["t"]["fit"]["model"]) for r in rs if self.st["fit"] and r["t"].get("fit")]
        if fits:
            more.append(f"Dashed: {CMP._per_compound(fits, str)} fits.")
        labs = {r["t"]["lab"] for r in rs if r["t"].get("lab") and r["t"].get("labels")} if self.on("peaks") else ()
        if labs:
            more.append(f"Numbers on the curves: {'; '.join(sorted(labs))}.")
        if self.on("scale_bar") and len({r["f"] for r in rs}) > 1:
            more.append("Scale bars give the measured values of each curve.")
        return " ".join([h] + more)

    @TBL.marks
    def methods_text(self):
        from PySide6.QtGui import QTextDocumentFragment
        d = CMP._quiet(self.data)
        if not d["rows"]:
            return ""
        facs = [(r["rec"]["name"], r["f"], r["sub"]) for r in d["rows"]]
        out = self.hows(d) + self.changes(d)
        if any(f != 1.0 for _n, f, _s in facs):
            out.append("Factors used in the figure: " + ", ".join(f"{num(f)} ({html.escape(n)}" + (f", after subtracting {num(s)}" if s else "") + ")"
                                                                  for n, f, s in facs) + ".")
        if not self.changes(d):
            out.append("The measured values are shown without scaling or offset.")
        less = [f"{html.escape(r['rec']['name'])} ({sum(v is not None and v == v for v in r['t']['y'])} of {r['t']['full']})" for r in d["rows"] if r["t"].get("full")]
        if less:
            out.append("For the figure the lowest and highest measured point of each short section of the curve are used, unchanged; points shown: " + ", ".join(less) + ".")
        return QTextDocumentFragment.fromHtml(" ".join(out)).toPlainText()

    def _build_si_page(self):
        super()._build_si_page()
        self._methods_actions[1].hide()                      # „Aufbau-Text“ gehört dem Tab einer Methode, nicht einem Vergleich
