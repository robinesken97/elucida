"""elucida/tabs/hcell.py - H-Zelle: galvanostatisches Laden/Entladen (Gamry Cyclic Charge Discharge), Tab „H-Cell“.

Kapazität je Halbzyklus = Spalte Charge der Kapazitätstabelle (C -> mAh: /3.6); Anteil an der theoretischen Kapazität
(Kopf CAPACITY oder eingegeben); Coulomb-Effizienz = Q_Entladen / Q_Laden desselben Zyklus. Der erste Zyklus zählt bei
neuen Messungen nicht für Erhalt und Effizienz (`skip_first` je Messung; er stellt erst den Zustand ein), ebenso der letzte
einer vorzeitig beendeten Messung (`skip_last`; er ist vielleicht unvollständig). Keine Glättung.
Kapazitätsverlust je Zyklus und Tag nur auf Wunsch aus einem Fit (`core/fade.py`, `st["fade"]`), mit Standardfehler. Zweite Ansicht: Potential gegen die echte Zeit aus den Schrittdateien, Zeitachse zwischen
nicht benachbarten Zyklen unterbrochen.

Spannungs- und Energieeffizienz (`core/cell_efficiency.py`) für dieselben Zyklen wie die Coulomb-Effizienz, nur wenn der Nutzer je
Messung gesagt hat, was das aufgezeichnete Potential ist (`volt`: „cell“ Zellspannung, „reference“ gegen eine Referenzelektrode;
dann nur der Abstand der mittleren Potentiale). Elektrolysen (Strom gegen Zeit) haben eine eigene Seite (`hcell_elys.py`).
"""
from __future__ import annotations

import copy
import filecmp
import re
import uuid
from pathlib import Path

import numpy as np
from matplotlib.colors import to_hex, to_rgb
from matplotlib.ticker import MaxNLocator, NullLocator
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from elucida.app import curve_colors as CCOL
from elucida.app import project as PRJ
from elucida.app import removal as RM
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.app.style import HINT_CSS, make_form
from elucida.core import cell_efficiency as CELL
from elucida.core import fade as FADE
from elucida.core import tables as TBL
from elucida.core import tddft as X
from elucida.core import uvvis as core
from elucida.core.calc_common import listed, note_text, pm
from elucida.formats import echem_any as ANY
from elucida.formats.gamry_cycling import STEP_DIR, read_cycling, read_step, step_files, step_key
from elucida.tabs import base as TABS
from elucida.tabs import cv as CV
from elucida.tabs.hcell_elys import ElysPart

C_PER_MAH = 3.6
# eine Messung wie die SI der Gruppe: Laden schwarze Quadrate, Entladen rote Kreise, Effizienz blaue Dreiecke
SI_LOOK = {"charge": ("#000000", "s", None), "discharge": ("#e8231b", "o", None), "ce": ("#1764e8", "^", None),
           "ve": ("#12805c", "D", None), "ee": ("#b35900", "v", None)}        # nur auf Wunsch im Bild
# mehrere Messungen (oder eigene Farbe): Farbe je Messung, Größe über das Zeichen (voll, offen, Dreieck)
OWN_LOOK = {"charge": ("o", None), "discharge": ("o", "none"), "ce": ("^", None), "ve": ("D", None), "ee": ("v", None)}
LEGEND = {"charge": "charge", "discharge": "discharge", "ce": "Coulombic efficiency", "ve": "voltage efficiency", "ee": "energy efficiency"}
T_FADE = {"lin": "linear", "exp": "exponential"}
EFF = ("ce", "ve", "ee")                                    # rechte Achse


def cycle_rows(halves, q_theo_mAh=None):
    """Halbzyklen -> je Zyklus dict(cycle, q_ch, q_dis [mAh], pct_ch, pct_dis [%], ce [%]); fehlt eine Hälfte, bleibt
    sie None und der Zyklus hat keine Effizienz."""
    per = {}
    for h in halves:
        per.setdefault(h["cycle"], {})[h["kind"]] = h["charge_C"] / C_PER_MAH
    out = []
    for n in sorted(per):
        q_ch, q_dis = per[n].get("charge"), per[n].get("discharge")
        pct = (lambda q: 100.0 * q / q_theo_mAh if q is not None and q_theo_mAh else None)   # noqa: E731
        out.append({"cycle": n, "q_ch": q_ch, "q_dis": q_dis, "pct_ch": pct(q_ch), "pct_dis": pct(q_dis),
                    "ce": 100.0 * q_dis / q_ch if q_ch and q_dis is not None else None})
    return out


def ended_early(d) -> bool:
    """Weniger Halbzyklen als eingestellt: Messung abgebrochen (Kopf CYCLES)."""
    return len(d["halves"]) < int(2 * (d["meta"].get("cycles") or 0))


def left_out(s) -> tuple:
    """Nicht gezählte Zyklen einer Zusammenfassung (Tab) oder eines Vergleichsstands: der erste, der abgebrochene letzte."""
    return tuple(c for c in (s.get("skipped"), s.get("aborted")) if c is not None)


def cycles_text(cs) -> str:
    """(1,) -> „cycle 1“, (1, 6) -> „cycles 1 and 6“."""
    return f"cycle {cs[0]}" if len(cs) == 1 else "cycles " + listed(map(str, cs))


def summary(rows, halves, skip_first=False, skip_last=False):
    """Erste/letzte Entladekapazität, Erhalt (letzte/erste; None bei nur einem Zyklus oder Entladen 0 im ersten),
    mittlere Effizienz, Dauer [h]. skip_first: der erste Zyklus der Datei („skipped“) zählt nicht, Bezug ist der nächste;
    skip_last: der letzte („aborted“) zählt nicht (nur bei vorzeitig beendeter Messung übergeben);
    „n“ und Dauer gelten für alle Zyklen, „n_eval“ für die ausgewerteten."""
    skipped = rows[0]["cycle"] if skip_first and rows else None
    aborted = rows[-1]["cycle"] if skip_last and rows and rows[-1]["cycle"] != skipped else None
    used = [r for r in rows if r["cycle"] not in (skipped, aborted)]
    dis = [r for r in used if r["q_dis"] is not None]
    ces = [r["ce"] for r in used if r["ce"] is not None]
    first, last = (dis[0], dis[-1]) if dis else (None, None)
    return {"first": first, "last": last, "n": len(rows), "n_eval": len(used), "skipped": skipped, "aborted": aborted,
            "retention": 100.0 * last["q_dis"] / first["q_dis"] if len(dis) > 1 and first["q_dis"] else None,
            "ce_mean": float(np.mean(ces)) if ces else None,
            "hours": max(h["end_s"] for h in halves) / 3600.0 if halves else None}


def fade_points(rows, halves, s):
    """Ausgewertete Zyklen mit Entladung -> [(Zyklus, Q [mAh], Ende der Entladung [s] oder None)] für `FADE.fit`."""
    end = {h["cycle"]: h.get("end_s") for h in halves if h["kind"] == "discharge"}
    return [(r["cycle"], r["q_dis"], end.get(r["cycle"])) for r in rows if r["q_dis"] is not None and r["cycle"] not in left_out(s)]


def span_text(cs) -> str:
    """[6, 7, 8] -> „6–8“, sonst die Liste."""
    return f"{cs[0]}–{cs[-1]}" if len(cs) > 2 and list(cs) == list(range(cs[0], cs[-1] + 1)) else listed(map(str, cs))


def loss_text(f) -> str:
    """Verlust mit Standardfehler ohne Einheit, überall dieselbe Zahl: „0.42 ± 0.03“ (Punkte genau auf der Geraden: ohne Fehler)."""
    return pm(f["loss"], f["se"] if f["se"] > 1e-9 * max(abs(f["loss"]), 1e-6) else None)


def auto_cycles(n_max):
    """Automatische Auswahl: erster, zweiter, dann gleichmäßig bis zum letzten, höchstens fünf."""
    if n_max <= 5:
        return list(range(1, n_max + 1))
    return sorted({1, 2} | {int(round(x)) for x in np.linspace(2, n_max, 4)[1:]})


def parse_cycles(text):
    """„1, 2, 50-52“ -> ([1, 2, 50, 51, 52], ungültige Teile)."""
    out, bad = [], []
    for tok in re.split(r"[,;\s]+", str(text).strip()):
        if not tok:
            continue
        m = re.fullmatch(r"(\d+)(?:[-–](\d+))?", tok)
        if not m:
            bad.append(tok)
            continue
        a, b = int(m[1]), int(m[2] or m[1])
        out += [n for n in range(min(a, b), max(a, b) + 1) if n > 0 and n not in out]
    return sorted(out), bad


_REF_CHARGE = re.compile(r"(.*?[A-Za-z)\]])([0-9]?[+−-]?/[+−-][0-9]?|[+−-]/[0-9]?)")       # „Ag0/+“: Paar am Ende


def ref_axis(ref):
    """Referenz für die Achse wie CV/SEC: „Ag0/+“ -> Ag$^{0/+}$, Ziffern in Formeln tief (AgNO$_3$)."""
    ref = str(ref).strip()
    m = _REF_CHARGE.fullmatch(ref)
    if m:
        return CV.axis_ref(m[1]) + "$^{" + m[2].replace("−", "-") + "}$"
    return CV.axis_ref(ref)


def ref_html(ref):
    """Dasselbe für die Unterschrift: Ag<sup>0/+</sup>."""
    from elucida.si.lines import chem_html
    m = _REF_CHARGE.fullmatch(str(ref).strip())
    return chem_html(m[1]) + f"<sup>{m[2]}</sup>" if m else chem_html(ref)


def _pale(color):
    """Blasse Variante einer Farbe (ausgelassener Zyklus): zwei Drittel Weiß."""
    return to_hex([1 - (1 - v) / 3 for v in to_rgb(color)])


def skipped_text(skip, total):
    """Satz der Bildunterschrift zu ausgelassenen Zyklen (Tab und Vergleich). skip: [(Name als HTML, Zyklus oder Zyklen)], total: Zahl
    der gezeigten Messungen."""
    if not skip:
        return ""
    skip = [(lab, n if isinstance(n, tuple) else (n,)) for lab, n in skip]
    if len(skip) == total and len({n for _, n in skip}) == 1:
        what = cycles_text(skip[0][1])
        return f" {what[0].upper()}{what[1:]} (pale symbols) {'was' if len(skip[0][1]) == 1 else 'were'} not included in the evaluation."
    what = " and ".join(f"{cycles_text(n)} of {lab}" for lab, n in skip)
    return f" {what[0].upper()}{what[1:]} (pale symbols) {'was' if sum(len(n) for _, n in skip) == 1 else 'were'} not included in the evaluation."


def split_skipped(curve, skipped, kind):
    """Punkte einer Reihe -> (gezählte Punkte, ausgelassene Zyklen blass und ohne Legende oder None). skipped: Zyklus,
    Zyklen oder None."""
    skipped = tuple(c for c in (skipped if isinstance(skipped, tuple) else (skipped,)) if c is not None and c in curve["x"])
    if not skipped:
        return curve, None
    cut = lambda m: {k: curve[k][m] for k in ("x", "y", "val") if k in curve}          # noqa: E731
    out = np.isin(curve["x"], skipped)                       # tag: Spaltenkopf der Kurven-CSV
    return dict(curve, **cut(~out)), dict(curve, **cut(out), color=_pale(curve["color"]), label=None,
                                          tag=f"{LEGEND[kind]} ({cycles_text(skipped)}, not evaluated)")


def _num(v):
    return f"{v:.4g}".replace("-", "−")


class HCellFigure(X.SimpleFigure):
    """SimpleFigure + zweite Skala rechts (Effizienz auf die linke Achse umgerechnet, ein Faktor) bzw. unterbrochene
    Zeitachse (Teilstriche mit der echten Zeit, Bruchzeichen in den Lücken). Punkte ohne Linien: Legende meidet nur
    die Punkte, nicht die Fläche darunter."""

    def _plot(self, sticks):
        super()._plot(sticks)
        cfg, ax = self.cfg, self.ax
        for line, c in zip(ax.get_lines(), self.curves):      # offene Zeichen (Entladen bei Farbe je Messung)
            if c.get("mfc"):
                line.set_markerfacecolor(c["mfc"])
        sc = cfg.get("scale", 1.0)
        if cfg.get("right_axis"):
            r1, label = cfg["right_axis"]
            y0, y1 = ax.get_ylim()
            ax2 = ax.twinx()
            ax2.set_ylim(y0 * r1 / y1, r1)
            ax2.set_ylabel(core.fmt_text(label, cfg), fontsize=core.axis_title_size(cfg))
            ax2.minorticks_on()
            ax2.tick_params(which="both", direction=cfg["tick_direction"])
            ax2.tick_params(which="major", length=6 * sc, width=max(0.6, sc))
            ax2.tick_params(which="minor", length=3 * sc, width=max(0.5, 0.8 * sc))
            core.set_tick_size(cfg, ax2)
            ax2.spines["top"].set_visible(False)
            ax.tick_params(which="both", right=False)
            self.ax2 = ax2
        if cfg.get("xticks"):
            pos, labels = cfg["xticks"]
            ax.xaxis.set_minor_locator(NullLocator())        # Nebenstriche gälten der gestauchten Achse
            ax.set_xticks(pos)
            ax.set_xticklabels(labels, fontsize=core.tick_size(cfg))
        for xg in cfg.get("xbreaks") or []:                  # Bruchzeichen auf der unteren (und oberen) Achse
            tr = ax.get_xaxis_transform()
            d = 0.006 * (ax.get_xlim()[1] - ax.get_xlim()[0])
            for yb in ((0.0, 1.0) if cfg["frame"] else (0.0,)):
                ax.plot([xg - 2 * d, xg + 2 * d], [yb, yb], transform=tr, color="white", lw=3 * sc, clip_on=False,
                        zorder=6, solid_capstyle="butt")
                for s in (-1, 1):
                    ax.plot([xg + s * d - d, xg + s * d + d], [yb - 0.015, yb + 0.015], transform=tr, color="black",
                            lw=max(0.6, sc), clip_on=False, zorder=7)

    def _envelope(self, n):
        if self.cfg.get("scatter"):
            return np.full(n, -1.0)
        # Potentialkurven enden mit einem fast senkrechten Sprung zum Abbruchpotential: das Abtasten der Basisklasse
        # verfehlte ihn (Legende lag darauf). Hier zählt jede Strecke zwischen zwei Messpunkten.
        (x0, x1), (y0, y1) = self.ax.get_xlim(), self.ax.get_ylim()
        env = np.full(n, -1.0)
        for s in self.spectra:
            k = np.clip(((np.asarray(s["x"], float) - x0) / (x1 - x0) * n).astype(int), -1, n)
            y = (np.asarray(s["y"], float) - y0) / (y1 - y0)
            for a, b, ya, yb in zip(k[:-1], k[1:], y[:-1], y[1:]):
                lo, hi = max(min(a, b), 0), min(max(a, b), n - 1)
                if lo <= hi:
                    env[lo:hi + 1] = np.maximum(env[lo:hi + 1], max(ya, yb))
        env = np.clip(env, -1, 1)
        return np.maximum.reduce([env, np.roll(env, 1), np.roll(env, -1)]) + 0.02

    def _extra_blocks(self, rend):
        out = super()._extra_blocks(rend)
        if self.cfg.get("scatter"):
            (x0, x1), (y0, y1) = self.ax.get_xlim(), self.ax.get_ylim()
            for c in self.curves:
                for x, y in zip(c["x"], c["y"]):
                    out.append(((x - x0) / (x1 - x0) - 0.012, (y - y0) / (y1 - y0) - 0.02, 0.024, 0.04))
        return out


class HCellTab(TABS.FigureTab):
    LABEL_CARD = True                    # Karte „Beschriftungen im Bild“

    def label_view(self):
        return self.st.get("view", "capacity")
    COLOR_ROLES = tuple((f"col_{k}", SI_LOOK[k][0], f"tf_col_{k}") for k in ("charge", "discharge", "ce"))   # Stilkarte
    STATE_KEY = "hcell"
    _fade = {}                                                # Fit der Entladekapazität je Messung (`fade_of`), sonst leer
    GUIDE, GUIDE_ACTION = "hcell", ("guide_add", "add_files")
    CAP_FIELDS = ("conc", "solvent")
    X_RANGE = (0.0, 100000.0, 0, 1.0)
    XRANGE_TEXT = "hcell_xrange"
    RESET_KEEP = ("el", "entries", "current", "cycles", "ref",         # Messungen (mit Q_theo je Messung), gewählte Zyklen
                  "view")                                        # Kapazität/Potential: Methodentext
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, x_min=1.0, x_max=100.0, ymax=0.0, entries=[], current=None,
                         view="capacity", unit="pct", show_ce=True, ce_max=0.0, cycles="", ref="", cap_conc="", cap_solvent="")
    DISPLAY_EXTRA = {"ymax_by": {},      # eigenes y-Maximum je Größe {"pct"|"mAh"|"V": Wert}; ymax = das der gezeigten
                     "cyc_anchor": {}}   # Mitte des Zyklus (Achsenbruchteil) beim Verschieben seines Labels, je Bildgröße

    def arrange(self):
        super().arrange()
        self.to_right(self.el.group, T("el_page"))
        self.to_right(self.group_titled("hcell_results"), T("tab_results"))

    def result_empty(self):
        es, el = self.st.get("entries"), self.el.entries
        return [(self.el.group, not el), (self.res_group, bool(el) and not es)]

    def build_controls(self):
        st = self.st
        self._results, self._segs, self._eff, self._fade = [], [], {}, {}
        self.el = ElysPart(self)
        self._cyc_x, self._cyc_last = {}, None           # Mitte der gezeigten Zyklen (jetzt, letztes Zeichnen)
        self._y_of = None                                # Größe, zu der st["ymax"] gehört (None: noch nicht gezeichnet)
        g = QGroupBox(T("hcell_data"))
        v = QVBoxLayout(g)
        row = QHBoxLayout()
        for txt, fn in ((T("hcell_add"), self.add_files), ("↑", lambda: self.move(-1)), ("↓", lambda: self.move(1)),
                        (T("remove"), self.remove)):
            b = STYLE.list_button(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        v.addLayout(row)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["", T("ov_name"), T("ov_color"), T("hcell_n_cycles")])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setMinimumHeight(120)
        self.table.itemChanged.connect(self.table_edited)
        self.table.currentCellChanged.connect(self.select_changed)
        TABS.RowDrag(self.table, self.move_row)
        v.addWidget(self.table)
        STYLE.hide_when_empty(self.table)
        self.lv.addWidget(g)

        # Auswertung: eine Ansichtswahl oben, darunter nur die Felder der gewählten Ansicht (_view_fields)
        g = QGroupBox(T("hcell_eval"))
        f = make_form(g)
        self.cmb_view = QComboBox()
        for key in ("capacity", "potential"):
            self.cmb_view.addItem(T("hcell_view_" + key), key)
        self.cmb_view.setCurrentIndex(max(0, self.cmb_view.findData(st["view"])))
        f.addRow(T("sec_mode"), self.cmb_view)
        self.sp_qtheo = QDoubleSpinBox(decimals=3, minimum=0.0, maximum=100000.0, singleStep=0.01, suffix=" mAh",
                                       value=0.0)
        self.sp_qtheo.setSpecialValueText(T("hcell_from_file"))
        self.sp_qtheo.setToolTip(T("hcell_qtheo_tip"))
        self.cmb_unit = QComboBox()
        for key, txt in (("pct", "%"), ("mAh", "mAh")):
            self.cmb_unit.addItem(txt, key)
        self.cmb_unit.setCurrentIndex(max(0, self.cmb_unit.findData(st["unit"])))
        self.ed_cycles = QLineEdit(st["cycles"])
        self.ed_cycles.setPlaceholderText(T("hcell_cycles_ph"))
        self.ed_cycles.setToolTip(T("hcell_cycles_tip"))
        self.ed_ref = STYLE.ChemEdit(st["ref"])
        self.ed_ref.setPlaceholderText(T("hcell_ref_ph"))
        self.ed_ref.setToolTip(T("hcell_ref_tip"))
        self._rows = {}
        for key, lab, w_ in (("qtheo", "hcell_qtheo", self.sp_qtheo), ("unit", "hcell_unit", self.cmb_unit),
                             ("cycles", "hcell_cycles", self.ed_cycles), ("ref", "hcell_ref", self.ed_ref)):
            l_ = QLabel(T(lab))
            f.addRow(l_, w_)
            self._rows[key] = (l_, w_)
        self.cb_ce = QCheckBox(T("hcell_show_ce"))
        self.cb_ce.setChecked(st["show_ce"])
        f.addRow(self.cb_ce)
        self.cb_skip = QCheckBox(T("hcell_skip"))            # gilt je Messung wie Q_theo (Feld zeigt die gewählte)
        self.cb_skip.setToolTip(T("hcell_skip_tip"))
        f.addRow(self.cb_skip)
        self.cb_skip_last = QCheckBox(T("hcell_skip_last"))  # nur bei vorzeitig beendeter Messung
        self.cb_skip_last.setToolTip(T("hcell_skip_last_tip"))
        f.addRow(self.cb_skip_last)
        self.btn_rule = QPushButton(T("hcell_reeval"))       # nur bei Messungen von vor dem Schalter
        self.btn_rule.setToolTip(T("hcell_reeval_tip"))
        self.btn_rule.clicked.connect(self.re_evaluate)
        f.addRow(self.btn_rule)
        self.lv.addWidget(g)

        g = self.res_group = QGroupBox(T("hcell_results"))
        v = QVBoxLayout(g)
        self.tbl_res = STYLE.name_table(STYLE.FitGrid(0, 9), "cycles", "Cycles")   # CSV mit Rohwerten: _cycles.csv
        STYLE.empty_note(self.tbl_res, T("hcell_results_none"))
        self.tbl_res.setHorizontalHeaderLabels([T("hcell_meas"), "#", "Q_charge [mAh]", "Q_discharge [mAh]",
                                                T("hcell_pct_col"), "CE [%]", "VE [%]", "EE [%]", "ΔE [V]"])
        for c_, tip_ in ((6, "hcell_ve_tip"), (7, "hcell_ee_tip"), (8, "hcell_gap_tip")):
            self.tbl_res.horizontalHeaderItem(c_).setToolTip(T(tip_))
            self.tbl_res.setColumnHidden(c_, True)            # erst mit der Angabe, was gemessen wurde
        self.tbl_res.horizontalHeaderItem(4).setToolTip(T("hcell_pct_tip"))
        self.tbl_res.horizontalHeaderItem(5).setToolTip(T("hcell_ce_tip"))
        self.tbl_res.verticalHeader().setVisible(False)
        self.tbl_res.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl_res.setMinimumHeight(140)
        self.tbl_res.setProperty("hug", True)            # so hoch wie die Zeilen, die Zusammenfassung folgt direkt
        v.addWidget(self.tbl_res)
        self.tbl_sum = STYLE.summary_grid([T("hcell_meas"), "Q_theo [mAh]", T("hcell_col_first"), T("hcell_col_last"),
                                           T("hcell_col_ret"), T("hcell_col_ce"), T("hcell_col_n"), T("hcell_col_h"),
                                           T("hcell_col_ve"), T("hcell_col_ee"), T("hcell_col_gap"),
                                           T("hcell_col_fade_cycle"), T("hcell_col_fade_day"), T("hcell_col_fade_r2")])
        STYLE.name_table(self.tbl_sum, "summary", "Summary per measurement", csv=True)
        v.addWidget(self.tbl_sum)                        # Zusammenfassung je sichtbarer Messung
        self.lv.addWidget(g)
        self.lv.addWidget(self.caption_box())
        self.el.build_page(self.lv)

        self.cmb_view.currentIndexChanged.connect(self._view_fields)
        for w_ in (self.cmb_view, self.cmb_unit):
            w_.currentIndexChanged.connect(self.changed)
        self.sp_qtheo.valueChanged.connect(self.qtheo_changed)
        self.cb_ce.toggled.connect(self.changed)
        self.cb_skip.toggled.connect(self.skip_changed)
        self.cb_skip_last.toggled.connect(self.skip_last_changed)
        for ed in (self.ed_cycles, self.ed_ref):
            ed.editingFinished.connect(self.changed)
        self._view_fields()
        QTimer.singleShot(0, self, self._view_fields)           # noch einmal nach tidy: erst dann gibt es die Chip-Zeile
        self.fill_table()

    def _view_fields(self, *_):
        """Nur die Felder der gewählten Ansicht zeigen (Zeile „Optionen“: Effizienz-Chip nur bei der Kapazität; der
        ausgelassene erste Zyklus betrifft Tabelle und Methodentext beider Ansichten). „Neu auswerten“ nur bei Altständen."""
        cap = self.cmb_view.currentData() == "capacity"
        show = {"qtheo": cap, "unit": cap, "cycles": not cap, "ref": not cap}
        for (l_, w_), on in [(self._rows[k], v) for k, v in show.items()] + [((None, self.btn_rule), self.old_rule())]:
            form = w_.parentWidget().layout() if w_.parentWidget() else None
            if hasattr(form, "setRowVisible") and form.indexOf(w_) >= 0:
                form.setRowVisible(w_, on)                # samt Zeilenabstand (verborgene Widgets ließen eine Lücke)
            else:
                for x in (l_, w_):
                    if x is not None:
                        x.setVisible(on)
        self.cb_ce.setVisible(cap)
        card = self.cmb_view.parentWidget()
        if card is not None and card.layout() is not None:   # Höhe der Karte neu (Qt hielt die alte Höhe fest)
            card.layout().invalidate()
            card.updateGeometry()

    def collect(self):
        if self._y_of is None:                           # noch nie gezeichnet: ymax gehört zur bisherigen Größe
            self._y_of = self._y_quantity()
        self.st.update(view=self.cmb_view.currentData(), unit=self.cmb_unit.currentData(),
                       show_ce=self.cb_ce.isChecked(), cycles=self.ed_cycles.text().strip(),
                       ref=self.ed_ref.text().strip())
        self.own_ymax(self._y_quantity(), keep=True)

    def save_setup(self):
        """Vorlage: immer mit y-Maximum je Größe und Lage der Zyklus-Labels, auch wenn der Stand sie noch nicht kennt."""
        if self._y_of is not None:                          # vor dem ersten Zeichnen ist die Größe nicht bekannt
            self.own_ymax(self._y_quantity(), keep=True)
        for k, v in self.DISPLAY_EXTRA.items():
            self.st.setdefault(k, copy.deepcopy(v))
        super().save_setup()

    def _y_quantity(self):
        """Größe der (linken) y-Achse: „V“, „pct“ oder „mAh“ (Prozent nur, wenn jede Messung ein Q_theo hat)."""
        if self.st["view"] == "potential":
            return "V"
        return "pct" if self.st["unit"] == "pct" and all(r[4] for r in self._results) else "mAh"

    def y_kind(self):
        return "_mAh" if self._y_quantity() == "mAh" else ""

    def axis_old(self, k):
        return "", 1.0                                       # Eintrag ohne Zusatz ist hier immer Prozent

    def field_kind(self, k):
        return "", 1.0                                       # `ymax` hat seine eigene Ablage je Größe (`own_ymax`)

    def own_ymax(self, q, keep=False):
        """Eigenes y-Maximum der Größe q (0 = automatisch): es gilt je Größe, sonst stünden 80 % als 80 V an der Achse.
        Ein Altstand (nur `ymax`) gilt für die Größe, die er zuerst zeigt; erst eine Änderung (keep) schreibt `ymax_by`."""
        st, by = self.st, dict(self.st.get("ymax_by") or {})
        owner = self._y_of or (None if by else q)
        if owner:
            by[owner] = st["ymax"]
        self._y_of = q
        st["ymax"] = by.get(q, 0.0)
        by = {k: v for k, v in by.items() if v}
        if by != (st.get("ymax_by") or {}) and (keep or owner != q):
            st["ymax_by"] = by
        if self.sp_ymax.value() != st["ymax"]:
            self.sp_ymax.blockSignals(True)
            self.sp_ymax.setValue(st["ymax"])
            self.sp_ymax.blockSignals(False)
        return st["ymax"]

    # -- Messungen ---------------------------------------------------------------------
    def add_files(self):
        if not self.main.ensure_project():
            return
        ps, _ = QFileDialog.getOpenFileNames(self, T("hcell_add"), self.main.settings.value("last_dir", ""),
                                             T("ec_filter") + ";;" + T("flt_all"))
        self.load_files(ps)

    def _folder(self, p):
        """Eigener Unterordner je Messung (Hauptdatei + CHARGE_DISCHARGE/), damit die Schrittdateien zweier Messungen
        sich nicht mischen; dieselbe Hauptdatei landet wieder im selben Ordner."""
        base = f"{PRJ.data_sub(self.STATE_KEY)}/{core.safe_name(Path(p).stem)}"
        pdir = self.main.project_dir
        sub, n = base, 2
        while pdir and (Path(pdir) / sub).exists():
            t = Path(pdir) / sub / Path(p).name
            if t.is_file() and filecmp.cmp(t, p, shallow=False):
                break
            sub, n = f"{base}_{n}", n + 1
        return sub

    def load_files(self, ps):
        """Hauptdateien übernehmen (mit ihren Schrittdateien CHARGE_#n/DISCHARGE_#n); Unlesbares wird gemeldet. Strom-Zeit-Messungen
        (kein Laden/Entladen) kommen auf die Seite „Elektrolyse“."""
        ca = [p for p in ps if not ANY.is_gamry(p) or ANY.gamry_kind(p) in ("ca", None)]
        if ca:
            self.el.load(ca)
        ps = [p for p in ps if p not in ca]
        for p in ps:
            try:
                read_cycling(p)
            except (OSError, ValueError) as ex:
                self.main.error(str(ex))
                continue
            sub = self._folder(p)
            steps = [self.main.import_file(s, f"{sub}/{STEP_DIR}") for s in step_files(p)]
            self.st["entries"].append({"uid": uuid.uuid4().hex[:8], "file": self.main.import_file(p, sub),
                                       "steps": steps, "sub": sub, "label": Path(p).stem, "visible": True,
                                       "color": None, "q_theo": 0.0, "skip_first": True, "skip_last": True})
        self.fill_table()
        self.timer.start()

    def data(self, e):
        return self.cache(("hcell", e["file"]), lambda: read_cycling(e["file"]))

    def step(self, p):
        return self.cache(("hcell_step", p), lambda: read_step(p))

    @staticmethod
    def steps_of(e):
        return {step_key(p): p for p in e.get("steps") or [] if step_key(p)}

    def move(self, d):
        self.move_row(self.table.currentRow(), self.table.currentRow() + d)

    def move_row(self, src, dst):
        if TABS.move_item(self.st["entries"], src, dst):
            self.fill_table()
            self.table.selectRow(dst)
            self.timer.start()

    def remove(self, e=None):
        """Gewählte Messung (oder e) samt Schrittdateien entfernen."""
        e = e or self.selected()
        if e is None:
            return False

        def drop():
            self.st["entries"].remove(e)
            self.fill_table()
            self.timer.start()
        return RM.remove(self, [e], drop, core.si_units(e["label"]))

    def fill_table(self):
        self._loading = True
        es = self.st["entries"]
        self.table.setRowCount(len(es))
        for i, e in enumerate(es):
            it = QTableWidgetItem()
            it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            it.setCheckState(Qt.Checked if e.get("visible", True) else Qt.Unchecked)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QTableWidgetItem(e["label"]))
            self.table.setCellWidget(i, 2, TABS.color_button(self.color_of(e), lambda c, e=e: self._set_color(e, c),
                                                              cell=True))
            try:
                n = str(len({h["cycle"] for h in self.data(e)["halves"]}))
            except Exception:
                n = "–"
            it = QTableWidgetItem(n)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 3, it)
        STYLE.fit_columns(self.table)
        uids = [e["uid"] for e in es]
        if es:                                            # gewählte Messung: gespeichert, sonst die erste
            self.table.setCurrentCell(uids.index(self.st["current"]) if self.st["current"] in uids else 0, 1)
        self._loading = False
        self.select_changed()

    def color_of(self, e):
        """Farbe einer Messung: eigene, sonst nach Position in der Liste (eine Messung ohne eigene Farbe zeichnet im
        Stil der SI, das Feld zeigt dann Schwarz)."""
        if e.get("color"):
            return e["color"]
        return CCOL.by_place(self.main, "hcell", self.st["entries"].index(e))[0] if e in self.st["entries"] else "#000000"

    def _set_color(self, e, c):
        e["color"] = c
        self.timer.start()

    def selected(self):
        """Gewählte Messung (Zeile der Liste), sonst None."""
        r = self.table.currentRow()
        return self.st["entries"][r] if 0 <= r < len(self.st["entries"]) else None

    def select_changed(self, *_):
        """Q_theo gilt je Messung: Feld zeigt den Wert der gewählten; Potential-Ansicht und Tabelle folgen ihr."""
        e = self.selected()
        self.sp_qtheo.blockSignals(True)
        self.sp_qtheo.setValue(e.get("q_theo", 0.0) if e else 0.0)
        self.sp_qtheo.blockSignals(False)
        self.sp_qtheo.setEnabled(e is not None)
        self.cb_skip.blockSignals(True)
        self.cb_skip.setChecked(bool(e.get("skip_first")) if e else True)
        self.cb_skip.blockSignals(False)
        self.cb_skip.setEnabled(e is not None)
        self._sync_last(e)
        self._view_fields()
        if self._loading or e is None or e["uid"] == self.st["current"]:
            return
        self.st["current"] = e["uid"]
        self.timer.start()

    def qtheo_changed(self, v):
        e = self.selected()
        if e is not None and not self._loading:
            e["q_theo"] = float(v)
            self.timer.start()

    def skip_changed(self, on):
        e = self.selected()
        if e is not None and not self._loading:
            e["skip_first"] = bool(on)
            self._view_fields()
            self.timer.start()

    def skip_last_changed(self, on):
        e = self.selected()
        if e is not None and not self._loading:
            e["skip_last"] = bool(on)
            self._view_fields()
            self.timer.start()

    def _early(self, e) -> bool:
        """Messung vorzeitig beendet? (nicht lesbar: nein)"""
        try:
            return e is not None and ended_early(self.data(e))
        except (OSError, ValueError, KeyError):
            return False

    def _sync_last(self, e):
        self.cb_skip_last.blockSignals(True)
        self.cb_skip_last.setChecked(bool(e.get("skip_last")) if e else True)
        self.cb_skip_last.blockSignals(False)
        self.cb_skip_last.setVisible(self._early(e))

    def old_rule(self):
        """Messungen von vor den Schaltern „Ersten Zyklus auslassen“ und „Abgebrochenen letzten Zyklus auslassen“: der Zyklus
        zählt dort weiter mit, bis der Nutzer neu auswertet (gespeicherte Ergebnisse ändern sich nie still)."""
        es = self.st.get("entries") or []                     # beim Öffnen kurz leer
        return any("skip_first" not in e for e in es) or any("skip_last" not in e and self._early(e) for e in es)

    def re_evaluate(self):
        for e in self.st["entries"]:
            e.setdefault("skip_first", True)
            e.setdefault("skip_last", True)
        self.select_changed()
        self.timer.start()

    def table_edited(self, item):
        if self._loading:
            return
        e = self.st["entries"][item.row()]
        if item.column() == 0:
            e["visible"] = item.checkState() == Qt.Checked
        elif item.column() == 1:
            e["label"] = item.text().strip() or Path(e["file"]).stem
        self.timer.start()

    # -- Auswertung --------------------------------------------------------------------
    @staticmethod
    def q_theo(e, d):
        """-> (Q_theo [mAh] oder None, Herkunft „entered“/„file“/None) dieser Messung."""
        if (e.get("q_theo") or 0) > 0:
            return float(e["q_theo"]), "entered"
        q = d["meta"].get("capacity_mAh")
        return (q, "file") if q else (None, None)

    def evaluate(self):
        """Sichtbare, lesbare Messungen -> [(Eintrag, Daten, Zeilen, Zusammenfassung, Q_theo, Herkunft)]."""
        out = []
        for e in self.st["entries"]:
            if not e.get("visible", True):
                continue
            if not Path(e["file"]).exists():
                self.add_note(T("hcell_gone", f=Path(e["file"]).name))
                continue
            try:
                d = self.data(e)
            except (OSError, ValueError) as ex:
                self.note_unreadable(e["file"], ex)        # Hinweis + im Export mit Datei und Grund
                continue
            q, src = self.q_theo(e, d)
            rows = cycle_rows(d["halves"], q)
            out.append((e, d, rows, summary(rows, d["halves"], bool(e.get("skip_first")), bool(e.get("skip_last")) and ended_early(d)),
                        q, src))
        return out

    def efficiency(self, r):
        """Spannungs- und Energieeffizienz einer ausgewerteten Messung -> dict(rows {Zyklus: Zeile}, sum) oder None ohne Angabe,
        was gemessen wurde. Zyklen, die bei der Coulomb-Effizienz nicht zählen, zählen auch hier nicht."""
        e, d, _rows, s, _q, _src = r
        volt = e.get("volt")
        if volt not in CELL.VOLTAGE:
            return None
        steps, out = self.steps_of(e), left_out(s)

        def calc():
            halves = []
            for h_ in d["halves"]:
                p = steps.get((h_["kind"], h_["cycle"]))
                if p is None or not Path(p).exists():
                    continue
                try:
                    x = self.step(p)
                except (OSError, ValueError):                # der Halbzyklus fehlt, der Grund steht an der Zeile
                    continue
                halves.append(dict(h_, t_s=x["t_s"], E=x["E"], I=x["I"]))
            rows = CELL.cycle_efficiencies(halves, volt, out)
            return {"rows": {x["cycle"]: x for x in rows}, "sum": CELL.summary(rows, volt)}
        there = sum(Path(p).exists() for p in steps.values())
        return self.cache(("hcell_eff", e["file"], volt, out, there), calc)

    def fade_of(self, r):
        """Fit der Entladekapazität einer ausgewerteten Messung (`FADE.fit`) oder None, wenn keiner gewählt ist."""
        model = self.st.get("fade")
        if model not in FADE.MODELS:
            return None
        return FADE.fit(fade_points(r[2], r[1]["halves"], r[3]), model, self.st.get("fade_last", 5) or None)

    def eff_notes(self, r):
        """Gezählte Zyklen ohne Spannungseffizienz, nach Grund zusammengefasst."""
        eff, by = self._eff.get(r[0]["uid"]), {}
        if eff is None:
            return []
        for x in r[2]:
            got = eff["rows"].get(x["cycle"])
            if x["cycle"] in left_out(r[3]) or got is not None and got["why"] is None:
                continue
            by.setdefault(T("hcell_no_steps") if got is None else note_text(got["why"]), []).append(x["cycle"])
        return [T("hcell_eff_none", name=r[0]["label"], n=", ".join(map(str, ns[:8])) + (" …" if len(ns) > 8 else ""), why=why)
                for why, ns in by.items()]

    def focus(self):
        """Ergebnis der gewählten Messung, sonst der ersten sichtbaren (Potential-Ansicht, Tabelle, Kacheln)."""
        res = self._results
        return next((r for r in res if r[0]["uid"] == self.st["current"]), res[0] if res else None)

    def cycle_layout(self):
        """Layout zum Zeichnen: ein verschobenes Zyklus-Label behält seinen Abstand zum Zyklus. Gespeichert ist die Lage in
        der Achse; bei anderen gewählten Zyklen stünde es sonst über einem anderen Zyklus. Altstände (ohne `cyc_anchor`)
        gelten für die zuerst gezeigte Auswahl, die Lage dazu wird erst bei deren Änderung gemerkt."""
        lay, now = self.layout(), self._cyc_x
        if not now:                                         # Kapazität: keine Zyklus-Labels
            return lay
        last, self._cyc_last = self._cyc_last, now
        anchors = (self.st.get("cyc_anchor") or {}).get(self.layout_key()) or {}
        if self._style:                                     # Bildstil der SI: nur Kopien, der Zustand bleibt
            anchors = dict(anchors)
        keys = [k for k in lay if k.startswith("label_cyc_")]
        if last is not None and last != now:
            for k in [k for k in keys if k not in anchors]:
                if k in last:
                    if not self._style:
                        anchors = self.st.setdefault("cyc_anchor", {}).setdefault(self.size_key(), {})
                    anchors[k] = last[k]
                else:                                       # Lage zu unbekannter Auswahl: automatisch setzen
                    del lay[k]
        return dict(lay, **{k: [min(max(lay[k][0] + now[k] - anchors[k], 0.0), 1.0), lay[k][1]]
                            for k in keys if k in lay and k in now and k in anchors})

    LAYOUT_ALSO = ("cyc_anchor",)

    def put_layout(self, key, pos):
        super().put_layout(key, pos)
        if key in self._cyc_x:
            self.st.setdefault("cyc_anchor", {}).setdefault(self.size_key(), {})[key] = self._cyc_x[key]

    def layout_changed(self, layout):
        moved = {k: self._cyc_x[k] for k in layout or {} if k in self._cyc_x}
        if moved:
            self.st.setdefault("cyc_anchor", {}).setdefault(self.size_key(), {}).update(moved)
        super().layout_changed(layout)

    def figure_spec(self):
        self._segs, self._cyc_x = [], {}
        self.roles_idle = {}
        res = self._results = self.evaluate()
        self._eff = {r[0]["uid"]: eff for r in res for eff in [self.efficiency(r)] if eff is not None}
        self._fade = {r[0]["uid"]: f for r in res for f in [self.fade_of(r)] if f is not None}
        self.el.update()                                    # Elektrolysen: eigene Seite
        self.show_results()
        if not res:
            return None
        if any("skip_first" not in r[0] or "skip_last" not in r[0] and ended_early(r[1]) for r in res):
            self.add_note(T("hcell_old_rule"))
        for e, d, rows, s, _q, _src in res:                  # vorzeitig beendet: Hinweis, ob der letzte Zyklus zählt
            planned, n = int(2 * (d["meta"].get("cycles") or 0)), len(d["halves"])
            if n < planned:
                last = rows[-1]
                self.add_note(T("hcell_ended_early_" + ("cha" if last["q_dis"] is None else "out" if s["aborted"] is not None else "dis"),
                                name=e["label"], n=n,
                                m=planned, c=last["cycle"], r=d["meta"].get("stop") or "–"))
        for e, _d, _rows, s, _q, _src in res:                # kein Erhalt: Grund nennen (Tabelle zeigt nur einen Strich)
            if s["first"] is None and left_out(s):
                self.add_note(T("hcell_only_first" if len(left_out(s)) == 1 else "hcell_only_out", n=", ".join(map(str, left_out(s))), name=e["label"]))
            if s["first"] is not None and s["retention"] is None:
                self.add_note(T("hcell_no_ret_zero" if not s["first"]["q_dis"] else "hcell_no_ret_single",
                                n=s["first"]["cycle"], name=e["label"]))
        for r in res:
            for n_ in self.eff_notes(r):
                self.add_note(n_)
            f = self._fade.get(r[0]["uid"])
            if f is not None and (f["why"] or f["no_time"]):
                self.add_note(T("hcell_fade_" + (f["why"] or "no_time"), name=r[0]["label"], n=len(f["cycles"])))
        cfg = self.base_cfg()
        if self.st["view"] == "potential":
            return self.potential_spec(cfg, res)
        return self.capacity_spec(cfg, res)

    def capacity_spec(self, cfg, res):
        """Alle sichtbaren Messungen in einem Bild; Prozent je Messung mit ihrer eigenen theoretischen Kapazität."""
        st = self.st
        pct = st["unit"] == "pct" and all(r[4] for r in res)
        if st["unit"] == "pct" and not pct:
            self.add_note(T("hcell_no_qtheo"))
        ymax = self.own_ymax("pct" if pct else "mAh")
        many = len(res) > 1
        own = many or any(r[0].get("color") for r in res)   # Farben je Messung gewinnen (Stilkarte)
        self.roles_idle = dict.fromkeys(TABS.style_keys(self), "tf_idle_many" if many else "tf_idle_own") if own else \
            {} if st["show_ce"] else {"col_ce": "tf_idle_ce"}
        series = []                                         # (Messung k, Größe, Zyklen, Werte)
        for k, (_e, _d, rows, _s, _q, _src) in enumerate(res):
            for kind, key in (("charge", "q_ch"), ("discharge", "q_dis"), ("ce", "ce")):
                if kind == "ce" and not st["show_ce"]:
                    continue
                vkey = {"q_ch": "pct_ch", "q_dis": "pct_dis"}.get(key) if pct else key
                pts = [(r["cycle"], r[vkey or key]) for r in rows if r[key] is not None]
                if pts:
                    series.append((k, kind, *(np.array(v, float) for v in zip(*pts))))
            eff = self._eff.get(_e["uid"])
            for kind in EFF[1:]:                            # nur bei Zellspannung und auf Wunsch
                pts = [(n, x[kind]) for n, x in eff["rows"].items() if x[kind] is not None] if eff and st.get("show_" + kind) else []
                if pts:
                    series.append((k, kind, *(np.array(v, float) for v in zip(*pts))))
        caps = [y for _, kind, _, y in series if kind not in EFF]
        ces = [y for _, kind, _, y in series if kind in EFF]
        top = float(max((y.max() for y in caps), default=1.0))
        y1 = ymax if ymax > 0 else (max(105.0, 1.05 * top) if pct else 1.15 * top)
        r1 = (st.get("ce_max") or max(105.0, 1.05 * max(float(y.max()) for y in ces))) if ces else None
        curves, pale = [], []
        for k, kind, x, y in series:
            e, skipped = res[k][0], left_out(res[k][3])
            if kind == "charge" and many:                   # Block je Messung in der Legende: Name als Kopfzeile
                curves.append({"x": np.array([]), "y": np.array([]), "label": e["label"], "ls": "none",
                               "aux": True})
            if many or e.get("color"):
                col = self.color_of(e)
                marker, mfc = OWN_LOOK[kind]
            else:
                col, marker, mfc = SI_LOOK[kind]
                col = TABS.role_color(self.st, "col_" + kind, col)   # Stilkarte
            c = {"x": x, "y": y * y1 / r1 if kind in EFF else y, "color": col, "label": LEGEND[kind], "ls": "none",
                 "marker": marker, "mfc": mfc, "ms": 3.5 if len(x) > 60 else 4.5, "uid": e["uid"], "kind": kind}
            if kind in EFF:
                c["val"] = y
            c, faint = split_skipped(c, skipped, kind)
            curves.append(c)
            pale += [faint] if faint else []                # hinter den anderen
        curves += pale
        for e, _d, _rows, _s, q, _src in res if st.get("show_fade") else ():
            f = self._fade.get(e["uid"])
            if f is None or f["cycle"] is None:
                continue
            x = np.linspace(f["cycles"][0], f["cycles"][-1], 60)
            y = FADE.value(f["cycle"], x, f["model"])
            own_c = many or e.get("color")
            curves.append({"x": x, "y": 100.0 * y / q if pct else y, "ls": "--", "marker": None, "aux": True, "uid": e["uid"],
                           "color": self.color_of(e) if own_c else TABS.role_color(st, "col_discharge", SI_LOOK["discharge"][0]),
                           "label": None if many else T_FADE[f["model"]] + " fit"})
        if r1:
            cfg["right_axis"] = (r1, "efficiency [%]")
        nmax = max((float(x.max()) for _, _, x, _ in series), default=1.0)
        cfg["xlim"] = [0.0, nmax + max(1.0, 0.03 * nmax)] if st["x_auto"] else [st["x_min"], st["x_max"]]
        cfg["ylim"] = [0.0, y1]
        cfg["xlabel"] = "cycle number"
        cfg["ylabel"] = "capacity [% of theoretical]" if pct else "capacity [mAh]"
        cfg["scatter"] = cfg["legend_beside"] = True
        return cfg, curves, [], []

    def selected_cycles(self, n_max):
        if not self.st["cycles"]:
            return auto_cycles(n_max)
        sel, bad = parse_cycles(self.st["cycles"])
        if bad:
            self.add_note(T("hcell_cycles_bad", t=", ".join(bad)))
        return sel

    def potential_spec(self, cfg, res):
        st = self.st
        e, d = self.focus()[:2]
        if len(res) > 1:
            self.add_note(T("hcell_first_only", name=e["label"]))
        steps = self.steps_of(e)
        have = {h["cycle"] for h in d["halves"]} | {n for _, n in steps}
        self.roles_idle = {"col_ce": "tf_idle_ce"}          # Potentialverlauf ohne CE (Stilkarte)
        parts = []                                          # (Zyklus, Art, t [h], E [V])
        for n in self.selected_cycles(max(have) if have else 0):
            if n not in have:
                self.add_note(T("hcell_no_cycle", n=n))
                continue
            for kind in ("charge", "discharge"):
                p = steps.get((kind, n))
                if p is None or not Path(p).exists():       # nie rekonstruieren: fehlt die Datei, fehlt die Kurve
                    self.add_note(T("hcell_step_missing", n=n, kind=T("hcell_" + kind),
                                    f=f"{kind.upper()}_#{n}.DTA"))
                    continue
                try:
                    s = self.step(p)
                except (OSError, ValueError) as ex:
                    self.note_unreadable(p, ex)
                    continue
                parts.append((n, kind, s["t_s"] / 3600.0, s["E"]))
        if not parts:
            self.add_note(T("hcell_no_curves"))
            return None
        runs = []                                           # benachbarte Zyklen = ein Abschnitt der Zeitachse
        for n in sorted({p[0] for p in parts}):
            if runs and n == runs[-1][-1] + 1:
                runs[-1].append(n)
            else:
                runs.append([n])
        spans = [(min(p[2].min() for p in parts if p[0] in r), max(p[2].max() for p in parts if p[0] in r))
                 for r in runs]
        total = sum(t1 - t0 for t0, t1 in spans) or 1.0
        gap = 0.06 * total if len(runs) > 1 else 0.0
        x0, segs = 0.0, []
        for t0, t1 in spans:
            segs.append((x0, x0 + t1 - t0, t0))
            x0 += t1 - t0 + gap
        self._segs = segs
        seg_of = {n: segs[i] for i, r in enumerate(runs) for n in r}
        curves, labels, named, Es = [], [], set(), []
        for n, kind, t, E in parts:
            xs, xe, t0 = seg_of[n]
            curves.append({"x": t - t0 + xs, "y": E, "color": TABS.role_color(self.st, "col_" + kind, SI_LOOK[kind][0]),
                           "ls": "-", "lw": 1.3,
                           "label": kind if kind not in named else None, "uid": e["uid"], "hover_name": f"{LEGEND[kind]}, {T('cp_cycle', n=n)}"})
            named.add(kind)
            Es.append(E)
        for n in sorted({p[0] for p in parts}):
            xs = np.concatenate([c["x"] for c, p in zip(curves, parts) if p[0] == n])
            labels.append({"key": f"label_cyc_{n}", "lam": float((xs.min() + xs.max()) / 2), "text": f"#{n}"})
        pos, texts = [], []
        for k, ((xs, xe, t0), (a, b)) in enumerate(zip(segs, spans)):
            frac = (b - a) / (total + gap * (len(segs) - 1))
            # neben einem Bruch Abstand zur Kante: sonst stoßen die Zahlen zweier Abschnitte aneinander
            lo = a + (0.15 * (b - a) if k > 0 else 0.0)
            hi = b - (0.15 * (b - a) if k < len(segs) - 1 else 0.0)
            ticks = [v for v in MaxNLocator(nbins=max(1, int(round(7 * frac))), steps=[1, 2, 2.5, 5, 10])
                     .tick_values(a, b) if lo <= v <= hi]
            # so viele Stellen, dass jede Zahl die echte Zeit ist (Schritte 2.5 und 0.25 brauchen eine mehr als 2 und 0.2)
            exact = lambda d, vs: all(abs(round(v, d) - v) < 1e-9 * max(1.0, abs(v)) for v in vs)      # noqa: E731
            if not ticks:                                   # sonst die gröbste runde Zeit nahe der Mitte des Abschnitts
                mid = (a + b) / 2
                ticks = [next((round(mid, d) for d in range(7) if lo <= round(mid, d) <= hi), mid)]
            places = lambda vs: next((d for d in range(10) if exact(d, vs)), 10)                     # noqa: E731
            # längere Zahlen: weglassen, was nicht nebeneinander passt (Ziffer etwa halb so breit wie die Schriftgröße)
            chars_h = 0.85 * cfg["figsize_in"][0] * 72 / (0.5 * core.tick_size(cfg)) / (total + gap * (len(segs) - 1))
            while len(ticks) > 1 and (ticks[1] - ticks[0]) * chars_h < len(f"{ticks[-1]:.{places(ticks)}f}") + 1:
                ticks = ticks[::2]
            dec = places(ticks)
            for v in ticks:
                pos.append(v - t0 + xs)
                texts.append(f"{v:.{dec}f}")
        cfg["xticks"] = (pos, texts)
        cfg["xbreaks"] = [segs[i][1] + gap / 2 for i in range(len(segs) - 1)]
        span = segs[-1][1] - segs[0][0] or 1.0
        cfg["xlim"] = [segs[0][0] - 0.01 * span, segs[-1][1] + 0.01 * span]
        allE = np.concatenate(Es)
        lo, hi = float(np.nanmin(allE)), float(np.nanmax(allE))
        rng = (hi - lo) or 0.1
        ymax = self.own_ymax("V")
        cfg["ylim"] = [lo - 0.08 * rng, ymax if ymax > 0 else hi + 0.2 * rng]
        if ymax > 0 and hi - lo < 0.25 * (ymax - cfg["ylim"][0]):       # Altstand: Prozent-Maximum an der Potentialachse
            self.add_note(T("hcell_ymax_far", y=f"{ymax:g}"))
        x0, x1 = cfg["xlim"]
        self._cyc_x = {lb["key"]: round((lb["lam"] - x0) / (x1 - x0), 6) for lb in labels}
        cfg["xlabel"] = "t [h]"
        cfg["ylabel"] = "cell voltage [V]" if e.get("volt") == "cell" else f"E [V vs. {ref_axis(st['ref'])}]" if st["ref"] else "E [V]"
        if not st["ref"] and e.get("volt") != "cell":
            self.add_note(T("hcell_ref_missing" if e.get("volt") == "reference" else "hcell_volt_missing"))
        cfg["legend_beside"] = True
        return cfg, curves, labels, []

    def build(self, fig):
        quiet = core.LOG
        core.LOG = lambda *a: None
        try:
            spec = self.figure_spec()
        finally:
            core.LOG = quiet
        if spec is None:
            return None
        cfg, curves, labels, sticks = spec
        top = cfg["ylim"][1]
        self.axes_apply(cfg)
        if "right_axis" in cfg and cfg["ylim"][1] != top:       # Effizienz ist auf die linke Achse umgerechnet: Verhältnis bleibt
            cfg["right_axis"] = (cfg["right_axis"][0] * cfg["ylim"][1] / top, cfg["right_axis"][1])
        core.setup_fonts(TABS.plt, cfg)
        layout = self.cycle_layout() if isinstance(self, HCellTab) else self.layout()    # Vergleich nutzt nur build
        return HCellFigure(TABS.plt, cfg, curves, labels, layout, fig=fig, sticks=sticks)

    def hover_text(self, x, val, name):
        if self.st["view"] == "potential":
            seg = next((s for s in self._segs if s[0] - 1e-9 <= x <= s[1] + 1e-9), None)
            t = f"t = {x - seg[0] + seg[2]:.3f} h" if seg else ""
            return f"{t}    E = {val:.3f} V    {name}" if val is not None else t
        n = T("cp_cycle", n=f"{x:.0f}")
        if val is None:
            return n
        pct = name not in (LEGEND["charge"], LEGEND["discharge"]) or "%" in self.F.cfg["ylabel"]
        return f"{n}    {val:.1f} %    {name}" if pct else f"{n}    Q = {val:.3f} mAh    {name}"

    def hover_note(self, c, i):
        """Prozent und Effizienzen sind gerechnet: die Kapazität aus der Messung dazu."""
        if self.st["view"] == "potential" or c.get("kind") is None:
            return ""
        if c["kind"] in EFF:
            return T("cp_h_eff")
        rows = next((r[2] for r in self._results if r[0]["uid"] == c.get("uid")), ())
        q = next((r["q_ch" if c["kind"] == "charge" else "q_dis"] for r in rows if r["cycle"] == c["x"][i]), None)
        return T("cp_h_pct", q=f"{q:.3f}") if q is not None and "%" in self.F.cfg["ylabel"] else ""

    # -- Ergebnisse ----------------------------------------------------------------------
    @staticmethod
    def _f(v, fmt):
        return "–" if v is None else format(v, fmt)

    def show_results(self):
        """Tabelle je Zyklus der gewählten Messung, Zusammenfassung für jede sichtbare."""
        res = self._results
        foc = self.focus()
        many = len(res) > 1
        rows = foc[2] if foc else []
        self.tbl_res.setRowCount(len(rows))
        self.tbl_res.setColumnHidden(0, not many)
        f = self._f
        grey = self.palette().brush(QPalette.Disabled, QPalette.Text)
        eff = self._eff.get(foc[0]["uid"]) if foc else None
        cell = eff is not None and eff["sum"]["voltage"] == "cell"
        for c_, on in ((6, cell), (7, cell), (8, eff is not None and not cell)):
            self.tbl_res.setColumnHidden(c_, not on)
        for i, r in enumerate(rows):
            x = (eff["rows"].get(r["cycle"]) if eff else None) or {}
            for j, v in enumerate((foc[0]["label"], str(r["cycle"]), f(r["q_ch"], ".3f"), f(r["q_dis"], ".3f"),
                                   f(r["pct_dis"], ".1f"), f(r["ce"], ".1f"), f(x.get("ve"), ".1f"), f(x.get("ee"), ".1f"),
                                   f(x.get("gap"), ".3f"))):
                it = QTableWidgetItem(v)
                if r["cycle"] in left_out(foc[3]):
                    it.setForeground(grey)
                    it.setToolTip(T("hcell_skipped_tip" if r["cycle"] == foc[3]["skipped"] else "hcell_aborted_tip"))
                self.tbl_res.setItem(i, j, it)
        self.tbl_res.fit()
        srows = []
        for e, _d, _rs, s, q, src in res:
            N = STYLE.num                                # CSV: Kapazität als Zahl (Anteil und Zyklus in _cycles.csv)
            cyc = lambda c: N(f"{c['q_dis']:.3f} ({f(c['pct_dis'], '.1f')} %, #{c['cycle']})", c["q_dis"])   # noqa: E731
            num = lambda v, fmt: "–" if v is None else N(format(v, fmt), v)                                   # noqa: E731
            srows.append([e["label"], N(f"{q:.3f} ({T('hcell_src_' + src)})", q) if q else "–",
                          cyc(s["first"]) if s["first"] is not None else "–",
                          cyc(s["last"]) if s["first"] is not None else "–",
                          num(s["retention"], ".1f"), num(s["ce_mean"], ".1f"), str(s["n"]), num(s["hours"], ".1f")])
            es = (self._eff.get(e["uid"]) or {}).get("sum") or {}
            mean = lambda k: (es.get(k) or {}).get("mean")                                                    # noqa: E731
            srows[-1] += [num(mean("ve"), ".1f"), num(mean("ee"), ".1f"),
                          num(mean("gap") if es.get("voltage") == "reference" else None, ".3f")]
            fd = self._fade.get(e["uid"]) or {}
            fits = [fd.get(k) for k in ("cycle", "day")]
            srows[-1] += [N(loss_text(x), x["loss"]) if x else "–" for x in fits]
            srows[-1].append(N(core.r2_text(fits[0]["r2"]), fits[0]["r2"]) if fits[0] and fits[0]["r2"] is not None else "–")
        STYLE.fill_summary(self.tbl_sum, srows, hidden=(() if many else (0,)) + tuple(
            c_ for c_ in range(8, 14) if all(r[c_] == "–" for r in srows)))

    def kpis(self):
        foc = self.focus()
        if foc is None or getattr(self, "_page", "") == "el":
            return self.el.kpis()
        s = foc[3]
        return [(T("hcell_kpi_ret"), f"{s['retention']:.1f} %" if s["retention"] is not None else "–", False, T("hcell_kpi_ret_tip")),
                (T("hcell_kpi_ce"), f"{s['ce_mean']:.1f} %" if s["ce_mean"] is not None else "–", False, T("hcell_kpi_ce_tip"))]

    def export_to(self, base: Path):
        """Abbildung wie die anderen Tabs, dazu die Tabelle je Zyklus als CSV (die Kurven-CSV entfällt: Effizienz auf
        die linke Achse umgerechnet bzw. gestauchte Zeitachse wären dort irreführend)."""
        el = self.el.export_to(Path(base).resolve())
        if not self._results and el:                          # nur Elektrolysen: kein Bild der Zyklen
            return el + self._methods_file(Path(base).resolve())
        files = super().export_to(base)
        data = Path(base).resolve().with_name(Path(base).name + "_data.csv")
        data.unlink(missing_ok=True)
        files = [f for f in files if f != data]
        from elucida.core import tables as TBL         # früher mit Semikolon: jetzt die eine CSV-Form (Komma)
        def more(e, n):                                       # Spannung und Energie: nur mit der Angabe, was gemessen wurde
            if not self._eff:
                return []
            eff = self._eff.get(e["uid"])
            x = (eff["rows"].get(n) if eff else None) or {}
            return [x.get("ve"), x.get("ee")] + [(x.get(k) or {}).get("E_mean") for k in ("charge", "discharge")] + [
                x.get("gap"), {"cell": "cell voltage", "reference": "vs. reference electrode"}.get(e.get("volt"), "")]
        extra = ["voltage efficiency [%]", "energy efficiency [%]", "mean E charge [V]", "mean E discharge [V]",
                 "difference of mean E [V]", "recorded potential"] if self._eff else []
        p = TBL.write_csv(Path(base).resolve().with_name(Path(base).name + "_cycles.csv"),
                          ["measurement", "cycle", "Q_charge [mAh]", "Q_discharge [mAh]", "Q_charge [%]", "Q_discharge [%]",
                           "coulombic efficiency [%]", "Q_theo [mAh]", "Q_theo source", "evaluated"] + extra,
                          [[e["label"], r["cycle"]] + [r[k] for k in ("q_ch", "q_dis", "pct_ch", "pct_dis", "ce")]
                           + [q or None, src or "", int(r["cycle"] not in left_out(s))] + more(e, r["cycle"])
                           for e, _d, rows, s, q, src in self._results for r in rows])
        return files + [p] + self._fade_file(base) + el

    def _fade_file(self, base):
        """Fit der Entladekapazität mit Rohwerten: je Messung eine Zeile gegen den Zyklus und eine gegen die Zeit."""
        rows = []
        for e, *_ in self._results:
            f = self._fade.get(e["uid"]) or {}
            for key in ("cycle", "day"):
                x = f.get(key)
                if x:
                    rows.append([e["label"], T_FADE[f["model"]], key, span_text(f["cycles"]), len(f["cycles"]), x["loss"], x["se"],
                                 x["r2"], x["a"], x["b"], "Q [mAh]" if f["model"] == "lin" else "ln(Q/mAh)"])
        if not rows:
            return []
        return [TBL.write_csv(Path(base).resolve().with_name(Path(base).name + "_fade.csv"),
                              ["measurement", "model", "per", "cycles", "n", "capacity loss [%]", "standard error [%]", "R2", "intercept",
                               "slope", "fitted quantity"], rows)]

    def _methods_file(self, base):
        txt, p = self.methods_text(), base.with_name(base.name + "_methods.txt")
        if not txt:
            return []
        p.write_text(txt + "\n", encoding="utf-8")
        return [p]

    # -- Elektrolyse: zweite Abbildung in Export, SI und Zwischenablage -------------------------------------
    def si_figure(self, out_dir, name):
        return super().si_figure(out_dir, name) + self.el.si_figures(out_dir, name)

    def copy_pages(self):
        return [(self.el.group, self.el.copy_figure)]

    def show_caption(self):
        super().show_caption()
        if getattr(self, "lbl_cap", None) is not None and self.el.results:
            name = (getattr(self.main, "compound", None) or {}).get("name") or "X"
            first = getattr(self.lbl_cap, "_plain", "") if self.F is not None else ""
            self.lbl_cap.setText((first + "<br><br>" if first else "") + "<b>Figure Sn</b>: " + self.el.caption(name))

    def refresh_summary(self):
        super().refresh_summary()
        if self.F is None and self.el.results and self.lbl_methods is not None:   # nur Elektrolysen
            self.lbl_methods.setText(self.methods_text(marked=True))
        if self.F is None and self.el.results and getattr(self, "kpi_box", None) is not None:
            self.kpi_box.show_items(self.kpis())

    # -- SI ---------------------------------------------------------------------------------
    def si_caption(self, name):
        """Kapazität: „Charge–discharge H-cell cycling of **X** (c active material in Elektrolyt).“
        Potential: Abbruchpotentiale und Strom aus der Datei."""
        import html
        from elucida.si.lines import chem_html
        st = self.st
        res = self._results or self.evaluate()
        names = [r[0]["label"] for r in res] if len(res) > 1 and st["view"] != "potential" else [name]
        bs = [f"<b>{html.escape(n)}</b>" for n in names]
        b = ", ".join(bs[:-1]) + " and " + bs[-1] if len(bs) > 1 else bs[0]
        if st["view"] == "potential":
            foc = next((r for r in res if r[0]["uid"] == st["current"]), res[0] if res else None)
            m = foc[1]["meta"] if foc else {}
            volt = foc[0].get("volt") if foc else None
            h = ("Cell voltage" if volt == "cell" else "Potential" + (f" (vs. {ref_html(st['ref'])})" if st["ref"] else
                 " (vs. reference electrode)" if volt == "reference" else "")) + f" over time during the cycling of {b}"
            cuts = []
            if m.get("charge_cut_V") is not None:
                cuts.append(f"charge {_num(m['charge_cut_V'])} V")
            if m.get("discharge_cut_V") is not None:
                cuts.append(f"discharge {_num(m['discharge_cut_V'])} V")
            if cuts:
                h += "; cut-off potentials for " + " and ".join(cuts)
            ic, idis = m.get("charge_A"), m.get("discharge_A")
            if ic is not None and idis is not None:
                cur = (f"{_num(ic * 1000)} mA" if abs(ic - idis) < 1e-12 else
                       f"{_num(ic * 1000)} mA (charge) and {_num(idis * 1000)} mA (discharge)")
                h += f", constant-current electrolysis with {cur}"
            return h + "."
        conc, solv = st.get("cap_conc", "").strip(), st.get("cap_solvent", "").strip()
        inner = " ".join(x for x in ((chem_html(conc) + " active material") if conc else "",
                                     ("in " + chem_html(solv)) if solv else "") if x)
        pct = st["unit"] == "pct" and res and all(r[4] for r in res)
        out = f"Charge–discharge H-cell cycling of {b}" + (f" ({inner})" if inner else "") + (
            "; capacities in percent of the theoretical capacity." if pct else ".")
        skip = [(html.escape(r[0]["label"]), left_out(r[3])) for r in res if left_out(r[3])]
        out += skipped_text(skip, len(res))
        fits = [f for r in res for f in [self._fade.get(r[0]["uid"])] if f and f["cycle"]] if st.get("show_fade") else []
        if fits:
            cyc, s_ = {tuple(f["cycles"]) for f in fits}, "s" if len(fits) > 1 else ""
            out += (f" Dashed line{s_}: {T_FADE[fits[0]['model']]} fit{s_} of the discharge capacity"
                    + (f" (cycles {span_text(fits[0]['cycles'])})" if len(cyc) == 1 else "") + ".")
        return out

    @TBL.marks                                       # gleiche Signatur wie die anderen Tabs (marked=True)
    def methods_text(self):
        """Englisch, nur benutzte Schritte, ohne Programmnamen; danach die Ergebnisse."""
        res, el = self._results, self.el.methods_text(marked=True)
        if not res:
            return el
        how = {"file": "as set in the cycling method", "entered": "as entered"}
        qs = [(r[0]["label"], f"{r[4]:.3f} mAh, {how[r[5]]}") for r in res if r[4]]
        m = ["Charge and discharge capacities were taken for each half cycle from the charge passed during the "
             "constant-current step as recorded by the potentiostat (1 mAh = 3.6 C)."]
        if len(qs) == 1:
            m.append(f"Capacities in percent refer to the theoretical capacity Q_theo = {qs[0][1].split(', ')[0]} "
                     f"({qs[0][1].split(', ')[1]}).")
        elif qs:
            m.append("Capacities in percent refer to the theoretical capacity Q_theo of each measurement ("
                     + "; ".join(f"{n}: {t}" for n, t in qs) + ").")
        m.append("The Coulombic efficiency of each cycle was calculated as Q_discharge/Q_charge of the same cycle; "
                 "cycles with only one half cycle were excluded. No smoothing "
                 + ("was applied." if any(f["cycle"] for f in self._fade.values()) else "or fitting was applied."))
        skip = [(r[0]["label"], left_out(r[3]), r[3]["first"]["cycle"] if r[3]["retention"] is not None else None)
                for r in res if left_out(r[3])]
        if skip and len(skip) == len(res) and len({s[1:] for s in skip}) == 1:
            _, n, ref = skip[0]
            what = cycles_text(n)
            m.append(f"{what[0].upper()}{what[1:]} {'was' if len(n) == 1 else 'were'} not included in the evaluation"
                     + (f"; the capacity retention refers to cycle {ref}." if ref else "."))
        elif skip:
            what = " and ".join(f"{cycles_text(n)} of {lab}" + (f" (retention refers to cycle {ref})" if ref else "")
                                for lab, n, ref in skip)
            m.append(f"{what[0].upper()}{what[1:]} {'was' if sum(len(n) for _l, n, _r in skip) == 1 else 'were'} not included in the evaluation.")
        cut = [(r[0]["label"], r[3]["aborted"]) for r in res if r[3]["aborted"] is not None]
        if cut:                                              # Grund: sonst liest sich der fehlende letzte Zyklus wie Auswahl
            m.append("The measurement" + ("" if len(res) == 1 else " of " + " and ".join(lab for lab, _ in cut)) + " ended before the set number "
                     f"of cycles; the last recorded cycle{' of each' if len(cut) > 1 else ''} was therefore not counted.")
        m += self.fade_sentences(res) + self.eff_sentences(res)
        if self.st["view"] == "potential":
            m.append("Potential–time curves are shown as recorded; the time axis is interrupted between "
                     "non-consecutive cycles.")
        out = []
        for e, _d, rows, s, _q, _src in res:
            if s["first"] is None:
                continue
            pa = f" ({s['first']['pct_dis']:.1f}%)" if s["first"]["pct_dis"] is not None else ""
            pb = f" ({s['last']['pct_dis']:.1f}%)" if s["last"]["pct_dis"] is not None else ""
            t = (f"{s['n']} cycle{'s' if s['n'] != 1 else ''} over {s['hours']:.1f} h: discharge capacity "
                 f"{s['first']['q_dis']:.3f} mAh{pa} in cycle {s['first']['cycle']}")
            if s["last"] is not s["first"]:
                t += f" and {s['last']['q_dis']:.3f} mAh{pb} in cycle {s['last']['cycle']}"
            if s["retention"] is not None:                   # nicht berechenbar (Entladen 0, ein Zyklus): Text ohne Zahl
                t += f" (retention {s['retention']:.1f}%)"
            if s["ce_mean"] is not None:
                t += f", mean Coulombic efficiency {s['ce_mean']:.1f}%"
                if left_out(s):                              # welche Zyklen gemittelt sind
                    ns = [r["cycle"] for r in rows if r["ce"] is not None and r["cycle"] not in left_out(s)]
                    t += f" (cycles {ns[0]}–{ns[-1]})" if len(ns) > 1 else f" (cycle {ns[0]})"
            t += self.fade_result(e) + self.eff_result(e)
            out.append((f"{e['label']}: " if len(res) > 1 else "") + t)
        return " ".join(m) + ("\n\n" + "; ".join(out) + "." if out else "") + ("\n\n" + el if el else "")

    def fade_sentences(self, res):
        """Rechenweg des Kapazitätsverlusts: Modell, Zyklen, Bezug, Fehler."""
        fits = [f for r in res for f in [self._fade.get(r[0]["uid"])] if f and f["cycle"]]
        if not fits:
            return []
        lin, last, day = fits[0]["model"] == "lin", fits[0]["last"], any(f["day"] for f in fits)
        which = f"the last {last} evaluated cycles" if last and all(len(f["cycles"]) == last for f in fits) else "the evaluated cycles given below"
        both = " and per day" if day else ""
        t = [f"The capacity loss was determined from an unweighted linear least-squares fit of {'' if lin else 'the natural logarithm of '}"
             f"the discharge capacity against the cycle number for {which}"
             + (" and from a separate fit of the same points against the time at the end of the discharge." if day else ".")]
        if lin:
            t.append(f"The loss per cycle{both} is the negative slope divided by the fitted capacity at the first fitted cycle"
                     + (" of the respective fit" if day else "") + "; the errors are the standard errors of the slope, with this reference taken as exact.")
        else:
            t.append(f"The loss per cycle{both} is 1 − exp(slope) and refers to the fitted capacity at the start of the respective cycle"
                     + (" or day" if day else "") + "; the errors were propagated from the standard errors of the slope.")
        return t

    def fade_result(self, e):
        f = self._fade.get(e["uid"])
        if f is None or not f["cycle"]:
            return ""
        val = lambda x: f"({loss_text(x)})%" if "±" in loss_text(x) else f"{loss_text(x)}%"       # noqa: E731
        r2 = lambda x: f" (R² = {core.r2_text(x['r2'])})" if x["r2"] is not None else ""          # noqa: E731
        return (f", capacity loss from the {T_FADE[f['model']]} fit of cycles {span_text(f['cycles'])}: {val(f['cycle'])} per cycle{r2(f['cycle'])}"
                + (f" and {val(f['day'])} per day{r2(f['day'])}" if f["day"] else ""))

    def eff_sentences(self, res):
        """Rechenweg der Spannungs- und Energieeffizienz bzw. des Potentialabstands, je Art der Messung einmal."""
        out = []
        for volt in CELL.VOLTAGE:
            rs = [r for r in res if r[0]["uid"] in self._eff and r[0]["volt"] == volt]
            if not rs:
                continue
            sums = [self._eff[r[0]["uid"]]["sum"] for r in rs]
            one = dict(sums[0], skipped=[], failed=[], checked=any(s["checked"] for s in sums), ee=None, gap=None)
            txt = CELL.methods_text(one, marked=True)
            out.append((f"For {', '.join(core.si_units(r[0]['label']) for r in rs)}: " if len(rs) < len(res) else "") + txt)
            for r, s in zip(rs, sums):
                if s["failed"]:                              # ausgelassene Zyklen (erster, letzter) stehen schon oben
                    out.append(f"Without these values (incomplete or unsuitable data): {cycles_text(tuple(s['failed']))}"
                               + (f" of {core.si_units(r[0]['label'])}." if len(res) > 1 else "."))
        return out

    def eff_result(self, e):
        s = (self._eff.get(e["uid"]) or {}).get("sum")
        if s is None:
            return ""
        if s["voltage"] == "cell":
            return f", mean voltage efficiency {s['ve']['mean']:.1f}%, mean energy efficiency {s['ee']['mean']:.1f}%" if s["ee"] else ""
        return f", mean difference between the charge-averaged potentials of charge and discharge {s['gap']['mean']:.3f} V" if s["gap"] else ""
