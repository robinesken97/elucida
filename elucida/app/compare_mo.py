"""elucida/app/compare_mo.py - Vergleichsart „Grenzorbitale“: HOMO und LUMO mehrerer Verbindungen auf einer Energieachse, auf Wunsch
mit den Orbitalbildern der DFT-Tabs.

Energien und Abstand stehen im Stand der Verbindung (`compare_more._dft`), gezeichnet und beschriftet werden dieselben Zahlen. Nur
geschlossenschalige Rechnungen haben ein HOMO; offene Schalen und Mehrreferenz-Rechnungen nennt ein Hinweis. Verschiedene Methoden,
Basissätze, Lösungsmittelmodelle oder Programme stehen nie ohne Warnung nebeneinander (B3LYP ist je nach Programm verschieden definiert)."""
from __future__ import annotations

import html

import numpy as np
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QGroupBox, QWidget

from elucida.app import comparison as CMP
from elucida.app.i18n import T
from elucida.app.style import make_form
from elucida.core import tables as TBL
from elucida.core import uvvis as core
from elucida.tabs import base as TABS

HALF = 0.3                                                  # halbe Länge eines Niveaus (Abstand der Verbindungen = 1)


def ev(v):
    return f"{core.round_half_up(v, 2):.2f}".replace("-", "−")


class OrbitalsTab(CMP.CompareTab):
    KIND = "mo"
    SI_PAGE = True
    LABEL_CARD = True
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, x_min=0.0, x_max=1.0, ymax=0.0, members=[], values=True, gap=True, pics=False, pic_h=22.0)
    CHECKS = ("values", "gap", "pics")
    _screen, _dry, _ax = False, False, None

    def kind_controls(self):
        self.det = QGroupBox(T("cmp_member"))
        f = make_form(self.det)
        self.cmb_calc = QComboBox()
        self.cmb_calc.currentIndexChanged.connect(self.detail_changed)
        f.addRow(T("cmp_dft_calc"), self.cmb_calc)
        self.lv.addWidget(self.det)
        g = QGroupBox(T("cv_display"))
        f = make_form(g)
        self.cb = {}
        for k in self.CHECKS:
            cb = self.cb[k] = QCheckBox(T("cmp_mo_" + k))
            cb.setChecked(bool(self.st[k]))
            cb.toggled.connect(self.display_changed)
            f.addRow(cb)
        self.cb["pics"].setToolTip(T("cmp_mo_pics_tip"))
        self.sp_pic = QDoubleSpinBox(decimals=0, minimum=10.0, maximum=35.0, singleStep=1.0, value=self.st["pic_h"])
        self.sp_pic.setSuffix(" %")
        self.sp_pic.setToolTip(T("cmp_mo_pic_h_tip"))
        self.sp_pic.valueChanged.connect(self.changed)
        f.addRow(T("cmp_mo_pic_h"), self.sp_pic)
        self.form = f
        f.setRowVisible(self.sp_pic, bool(self.st["pics"]))
        self.lv.addWidget(g)

    def display_changed(self, *_):
        if self._loading:
            return
        self.changed()
        self.form.setRowVisible(self.sp_pic, self.cb["pics"].isChecked())

    def collect(self):
        self.st.update({k: cb.isChecked() for k, cb in self.cb.items()}, pic_h=self.sp_pic.value())

    # -- Werte -------------------------------------------------------------------------------------------------------------
    @staticmethod
    def calcs(rec):
        return (rec["tabs"].get("x_dft") or {}).get("calcs") or []

    def calc_of(self, rec, m):
        """Gewählte Rechnung, sonst die erste mit Grenzorbitalen."""
        cs = self.calcs(rec)
        return next((c for c in cs if c["uid"] == m.get("dft_calc")), None) or next((c for c in cs if c.get("mo")), cs[0] if cs else None)

    def data(self):
        """-> dict(rows=[(m, rec, Rechnung)], skipped, told)."""
        rows, old, none, shell = [], [], [], []
        for m in self.drawn():
            rec = self.rec(m)
            c = self.calc_of(rec, m)
            if CMP.status(rec, "mo", self.st) in ("outdated", "missing"):
                old.append(rec["name"])
            elif c is None or not c.get("mo") and not c.get("table"):
                none.append(rec["name"])
            elif not c.get("mo"):
                shell.append(rec["name"])
            else:
                rows.append((m, rec, c))
        skipped = [T(k, names=", ".join(dict.fromkeys(n))) for k, n in (("cmp_missing_note", old), ("cmp_mo_none", none), ("cmp_mo_shell", shell)) if n]
        told = []
        if len({(c["level"].lower(), c.get("prog")) for _m, _r, c in rows}) > 1:
            told.append(T("cmp_mo_levels", vals=", ".join(f"{self.level(c, True) or T('cmp_cv_unknown')} ({r['name']})" for _m, r, c in rows)))
        elif rows and not rows[0][2]["level"]:
            told.append(T("cmp_mo_level_none"))
        return dict(rows=rows, skipped=skipped, told=told)

    @staticmethod
    def level(c, prog=False):
        return c["level"] + (f" [{c['prog']}]" if prog and c.get("prog") and c["level"] else "")

    def _build(self, fig):
        try:
            if self.st["pics"]:
                self._measure_axes()
            self._screen = fig is not None and isinstance(fig.canvas, QWidget)
            return super()._build(fig)
        finally:
            self._screen, self._ax = False, None

    def _measure_axes(self):
        """Achsengröße in Zoll ohne Bilder: danach richten sich die Bildbreiten (in schmalen Feldern nehmen die Ränder viel Platz)."""
        from matplotlib.backends.backend_agg import FigureCanvasAgg
        from matplotlib.figure import Figure
        notes, self._screen, self._dry = list(self._notes), True, True          # Hinweise und Meldungen kommen beim echten Zeichnen
        try:
            fig = Figure(figsize=self.base_cfg()["figsize_in"], dpi=TABS.PREVIEW_DPI)
            FigureCanvasAgg(fig)
            F = super()._build(fig)
            if F is not None:
                (_x, _y, w, h), (fw, fh) = F.ax.get_position().bounds, fig.get_size_inches()
                self._ax = (w * fw, h * fh)
        finally:
            self._notes, self._dry = notes, False

    def pictures(self, rows):
        """{(Nummer, „HOMO“/„LUMO“): (Bild, Isowert)}; was im DFT-Tab nicht geladen ist, nennt ein Hinweis."""
        from elucida.app import compare_geo as GEO
        out, gone = {}, []
        for k, (_m, rec, c) in enumerate(rows):
            for which in ("HOMO", "LUMO"):
                try:
                    got = GEO.orbital_picture(self.main, rec, c["uid"], which)
                except Exception as ex:
                    self.add_note(T("skip_item", f=f"{which} {rec['name']}", e=str(ex)))
                    continue
                if got is None:
                    gone.append(f"{which} {rec['name']}")
                else:
                    out[k, which] = got
        if gone:
            self.add_note(T("cmp_mo_pics_gone", names=", ".join(gone)))
        return out

    def figure_spec(self):
        st, cfg, d = self.st, self.base_cfg(), self.data()
        for text in d["skipped"]:
            self.add_note(text)
            if not self._screen:
                self.main.skip_part(text, part=T("cmp_kind_mo"), withheld=True)
        for text in d["told"]:
            self.add_note(text)
        rows = d["rows"]
        if not rows:
            return None
        pics = self.pictures(rows) if st["pics"] and not self._dry else {}
        curves, labels, arrows, names = [], [], [], []
        ax_w, ax_h = self._ax or [v * 0.84 for v in cfg["figsize_in"]]
        fs = core.label_kw(cfg)["fontsize"] / 72
        unit = " eV" if 0.55 * fs * 8 < 0.5 * ax_w / len(rows) else ""      # schmales Feld: die Einheit steht an der Achse
        for k, (m, rec, c) in enumerate(rows):
            homo, lumo = c["mo"]
            for which, e, side in (("HOMO", homo, "below"), ("LUMO", lumo, "above")):
                x = np.array([k - HALF, k + HALF])
                curves.append({"member": m["key"], "x": x, "y": np.array([e, e]), "val": np.array([e, e]), "color": m["color"], "lw": 2.0, "label": None,
                               "tag": f"{rec['name']} {which}", "x_csv": "position in the figure"})
                if st["values"]:
                    labels.append({"key": f"label_{which.lower()}_{m['key']}", "lam": float(k), "y": e, "text": ev(e), "color": m["color"], "side": side,
                                   "off_lines": True})
            if st["gap"]:
                mid = (homo + lumo) / 2
                arrows += [(k, mid, k, lumo), (k, mid, k, homo)]
                curves.append({"x": np.array([k, k]), "y": np.array([homo, lumo]), "color": "black", "lw": 0.8, "label": None, "aux": True})
                labels.append({"key": f"label_gap_{m['key']}", "lam": float(k), "y": mid, "text": c["gap"] + unit, "side": "right", "off_lines": True})
            several = sum(1 for m2, _r, _c in rows if m2["dir"] == m["dir"]) > 1
            names.append((k, rec["name"] + (f"\n{c['name']}" if several and c.get("name") else "")))
        n, e = len(rows), [v for _m, _r, c in rows for v in c["mo"]]
        span = (max(e) - min(e)) or 1.0
        text = max(0.085, 2.2 * fs / ax_h) if st["values"] else 0.02
        level = max(0.07, 2.4 * fs / ax_h) if st["gap"] else 0.07          # Anteil zwischen den äußersten Niveaus: der Abstand steht dazwischen
        pic = min(st["pic_h"] / 100, max(0.1, 0.48 - level / 2 - text)) if pics else 0.0       # kleines Feld: Platz zwischen den Niveaus bleibt
        xlim = [-0.5, n - 0.5] if st["x_auto"] else [st["x_min"], st["x_max"]]
        wide = 0.94 / abs(xlim[1] - xlim[0]) * ax_w / ax_h    # Platz je Verbindung in Einheiten der Achsenhöhe
        if pics:                                             # so hoch wird das höchste Bild wirklich: kein leerer Streifen darüber
            pic = min(pic, max(wide * a["rgba"].shape[0] / a["rgba"].shape[1] for a, _iso in pics.values()))
        pad = text + (pic + 0.02 if pics else 0.03)          # Anteil der Achse über dem höchsten und unter dem tiefsten Niveau
        full = span / (1 - 2 * pad)
        cfg["xlim"], cfg["ylim"] = xlim, [min(e) - pad * full, max(e) + pad * full]
        if st["ymax"] != 0:
            cfg["ylim"][1] = st["ymax"]
        (lo, hi), (x0, x1) = cfg["ylim"], cfg["xlim"]
        for (k, which), (asset, _iso) in pics.items():
            at = (rows[k][2]["mo"][which == "LUMO"] - lo) / (hi - lo)
            rh, rw = asset["rgba"].shape[:2]
            h = min(pic, wide * rh / rw)
            w = h * rw / rh * ax_h / ax_w
            y = at + text if which == "LUMO" else at - text - h
            cfg["images"].append({"file": f"{which}.png", "id": f"{which.lower()}_{rows[k][0]['key']}", "_asset": asset, "width": w, "height": h,
                                  "pos": [(k - x0) / (x1 - x0) - w / 2, y], "keep_width": True})
        cfg.update(arrows=arrows, x_names=names, xlabel="", ylabel="$\\mathit{E}$ [eV]", legend=False)
        return cfg, curves, labels, []

    def hover_text(self, x, val, name):
        return "" if val is None else f"{name}: {ev(val)} eV"

    # -- Rechnung je Zeile ----------------------------------------------------------------------------------------------------
    def measurement_of(self, m, rec):
        c = self.calc_of(rec, m)
        return (c or {}).get("name") or "" if len(self.calcs(rec)) > 1 else ""

    def show_member(self):
        if not hasattr(self, "cmb_calc"):
            return
        m = self.current_member()
        keep, self._loading = self._loading, True
        self.cmb_calc.clear()
        if m is not None:
            rec = self.page.records[m["dir"]]
            for c in self.calcs(rec):
                self.cmb_calc.addItem(c.get("name") or c["uid"], c["uid"])
            self.cmb_calc.setCurrentIndex(max(0, self.cmb_calc.findData((self.calc_of(rec, m) or {}).get("uid"))))
        self.det.setEnabled(m is not None and self.cmb_calc.count() > 0)
        self._loading = keep

    def detail_changed(self, *_):
        m = self.current_member()
        if self._loading or m is None or not self.cmb_calc.currentData():
            return
        m["dft_calc"] = self.cmb_calc.currentData()
        self.fill_members()
        self.timer.start()

    # -- Texte --------------------------------------------------------------------------------------------------------------
    def levels(self, rows):
        two = len({c.get("prog") for _m, _r, c in rows}) > 1
        return CMP._per_compound([(r["name"], self.level(c, two)) for _m, r, c in rows], html.escape)

    def si_caption(self, name):
        d = CMP._quiet(self.data)
        rows = d["rows"]
        if not rows:
            return ""
        h = f"Energies of the frontier orbitals (HOMO and LUMO) of {CMP._join_names([r['name'] for _m, r, _c in rows])}"
        lv = self.levels(rows)
        h += f", calculated at {lv}" if lv else ""
        h += ("; arrows: HOMO–LUMO gap." if self.st["gap"] else ".")
        pics = CMP._quiet(lambda: self.pictures(rows)) if self.st["pics"] else {}
        if pics:
            h += " Orbitals: " + CMP._per_compound(list(dict.fromkeys((rows[k][1]["name"], i) for (k, _w), (_a, i) in pics.items())), html.escape) + "."
        return h

    @TBL.marks
    def methods_text(self):
        rows = CMP._quiet(self.data)["rows"]
        if not rows:
            return ""
        t = "HOMO and LUMO energies are the orbital energies printed in the outputs of the closed-shell calculations"
        lv = self.levels(rows)
        t += f" ({lv.replace('&lt;', '<').replace('&gt;', '>').replace('&amp;', '&')})." if lv else "."
        if self.st["gap"]:
            t += " The HOMO–LUMO gap is the difference of the two unrounded orbital energies; it is not an excitation energy."
        if len({(c["level"].lower(), c.get("prog")) for _m, _r, c in rows}) > 1:
            t += " The calculations differ in method, basis set, solvent model or program; their absolute orbital energies are not directly comparable."
        return t

    def _build_si_page(self):
        super()._build_si_page()
        self._methods_actions[1].hide()
