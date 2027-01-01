"""elucida/tabs/sec.py - Spektroelektrochemie: Spektrenserie (B&W Tek BWSpec) + Potential (Gamry), SEC-Tab.

Zuordnung Spektrum -> Potential über die Uhrzeit: t = Aufnahmezeit des Spektrums − Startzeit der Gamry-Messung
(+ einstellbarer Versatz, z. B. für Wartezeiten vor dem Scan); E = E(t) aus der Gamry-Tabelle interpoliert.
Spektren vor Beginn bzw. nach Ende des Scans behalten das Start- bzw. Endpotential (Ruhepotential).

Nernst-Fit für A(λ, E): A = A_red + (A_ox − A_red) / (1 + exp(−n·F·(E − E½)/(R·T))); E½ und n per Raster,
A_red/A_ox jeweils linear (kleinste Quadrate).
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import MaxNLocator, NullLocator
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QSizePolicy, QSpinBox,
                               QVBoxLayout, QWidget)

from elucida.tabs import cv as CV
from elucida.tabs import base as TABS
from elucida.tabs import stated as SAID
from elucida.app.i18n import T
from elucida.app import curve_colors as CCOL
from elucida.app import project as PRJ
from elucida.app import removal as RM
from elucida.app import style as STYLE
from elucida.app.style import HINT_CSS, make_form
from elucida.core import tables as TBL
from elucida.core import tddft as X
from elucida.formats.bwspec import (read_bwspec, is_bwspec, is_merged, merged_quantity,  # noqa: E402,F401
                                    read_spectrum)                                   # (Leser in elucida/formats)

F_RT = 96485.332 / (8.314462 * 298.15)          # 1/V bei 25 °C


def gamry_start(meta) -> dt.datetime | None:
    """Startzeit einer Gamry-Messung aus DATE (M/D/YYYY; D/M/YYYY nur, wenn es als M/D kein Datum ist) und TIME
    (H:MM:SS, auch mit AM/PM)."""
    m = re.fullmatch(r"(\d{1,2}:\d{1,2}:\d{1,2})(?:\s*([AP])\.?M\.?)?", str(meta.get("time", "")).strip(), re.I)
    if not m:
        return None
    clock = m[1]
    if m[2]:                                              # 12 AM = 0 Uhr, 12 PM = 12 Uhr (nicht %p: hängt an der Sprache)
        h, rest = clock.split(":", 1)
        if not 1 <= int(h) <= 12:
            return None
        clock = f"{int(h) % 12 + (12 if m[2].upper() == 'P' else 0)}:{rest}"
    for fmt in ("%m/%d/%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(f"{str(meta.get('date', '')).strip()} {clock}", fmt)
        except ValueError:
            continue
    return None


def potentials(spectra, gamry, offset_s=0.0, with_outside=False):
    """Potential je Spektrum (V vs. Referenzelektrode) über die Uhrzeit; None, wenn keine Zeiten.
    with_outside: (Potentiale, Anzahl Spektren außerhalb der Messung)."""
    t0 = gamry_start(gamry["meta"])
    if t0 is None or any(s["time"] is None for s in spectra):
        return (None, 0) if with_outside else None
    E = np.concatenate([c["E"] for c in gamry["cycles"]])
    T = np.concatenate([c["T"] for c in gamry["cycles"]])
    if not np.isfinite(T).all():                      # Datei ohne Zeitspalte
        return (None, 0) if with_outside else None
    o = np.argsort(T)
    ts = np.array([(s["time"] - t0).total_seconds() + offset_s for s in spectra])
    out = np.interp(ts, T[o], E[o])                   # außerhalb: Start- bzw. Endpotential
    return (out, int(np.sum((ts < T.min() - 30) | (ts > T.max() + 30)))) if with_outside else out


def beyond_record(spectra, gamry, offset_s=0.0):
    """Je Spektrum: aufgenommen vor dem ersten oder nach dem letzten Punkt der Potentialmessung (um mehr als einen Messabstand)?
    Dort gibt es kein gemessenes Potential, `potentials` nimmt Start- bzw. Endpotential."""
    t0 = gamry_start(gamry["meta"])
    T = np.concatenate([c["T"] for c in gamry["cycles"]])
    if t0 is None or any(s["time"] is None for s in spectra) or len(T) < 2 or not np.isfinite(T).all():
        return np.zeros(len(spectra), bool)
    ts = np.array([(s["time"] - t0).total_seconds() + offset_s for s in spectra])
    gap = float(np.median(np.diff(np.sort(T))))
    return (ts < T.min() - gap) | (ts > T.max() + gap)


def file_number(name):
    """Laufende Nummer im Dateinamen („Merge_0012.Abs8“ -> 12) oder None."""
    m = re.search(r"(\d+)(?:\.[A-Za-z]+\d*)?$", name)
    return int(m[1]) if m else None


def parse_map(text):
    """Zuordnungstabelle -> {Nr.: Wert}. Zeilen „Nr; Wert“ oder „von-bis; Wert“ (Spektren-Nr. wie im Tab)."""
    out = {}
    for n, ln in enumerate(text.splitlines(), 1):
        if not ln.strip():
            continue
        m = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*[;:\t ]\s*([-+−]?\d+(?:[.,]\d+)?)\s*", ln)
        if not m:
            raise ValueError(T("sec_map_bad", n=n))
        v = float(m[3].replace(",", ".").replace("−", "-"))
        out.update({k: v for k in range(int(m[1]), int(m[2] or m[1]) + 1)})
    return out


def assign_potentials(sp, gamry, st):
    """Serien ohne Zeitstempel -> (E, Maske zugeordnet, Hinweise) oder (None, None, Hinweise).
    Nur bestätigte Angaben zählen: nie Dateizeiten, nie gleichmäßig über die Laufzeit verteilen. Außerhalb der Messung
    gibt es kein Potential (kein Klemmen auf Start-/Endwert wie bei echten Zeitstempeln)."""
    mode = st["map_mode"]
    if mode == "none" or not st["map_ok"]:
        return None, None, []
    n = len(sp)
    try:
        table = parse_map(st["map_table"]) if mode in ("time", "potential") else {}
    except ValueError as ex:
        return None, None, [str(ex)]
    nums = [file_number(s["name"]) for s in sp]
    keys = nums if None not in nums else list(range(1, n + 1))    # Dateinummer: Lücken verschieben nichts
    if mode == "potential":
        E = np.array([table.get(k, np.nan) for k in keys])
        keep = np.isfinite(E)
    else:
        if gamry is None:
            return None, None, [T("sec_map_no_dta")]
        Eg = np.concatenate([c["E"] for c in gamry["cycles"]])
        Tg = np.concatenate([c["T"] for c in gamry["cycles"]])
        if not np.isfinite(Tg).all():
            return None, None, [T("sec_no_time")]
        if mode == "interval":
            if st["map_step"] <= 0:
                return None, None, [T("sec_map_no_step")]
            t = st["map_start"] + (np.array(keys, float) - keys[0]) * st["map_step"]
        else:
            t = np.array([table.get(k, np.nan) for k in keys])
        keep = np.isfinite(t) & (t >= Tg.min()) & (t <= Tg.max())
        o = np.argsort(Tg)
        E = np.interp(np.nan_to_num(t), Tg[o], Eg[o])
    notes = [T("sec_map_partial", k=int(keep.sum()), n=n)] if not keep.all() else []
    return (E, keep, notes) if keep.any() else (None, None, notes + [T("sec_map_empty")])


def nernst_fit(E, A, n_range=(0.3, 3.0)):
    """A(E) sigmoidal anpassen -> dict(e12, n, a_red, a_ox, r2, bound) oder None.
    bound = True: Optimum am Rand des Rasters (E½ am Rand der Messpunkte oder n an einer Grenze von n_range) –
    dann nicht bestimmbar, nicht als Ergebnis angeben."""
    E, A = np.asarray(E, float), np.asarray(A, float)
    ok = np.isfinite(E) & np.isfinite(A)
    E, A = E[ok], A[ok]
    if len(E) < 5 or np.ptp(A) <= 0 or len(np.unique(np.round(E, 4))) < 3:   # ohne Potentialänderung unbestimmt
        return None
    best = None
    for n in np.arange(n_range[0], n_range[1] + 1e-9, 0.05):
        for e12 in np.arange(E.min(), E.max() + 1e-9, 0.002):
            s = 1.0 / (1.0 + np.exp(-n * F_RT * (E - e12)))
            M = np.column_stack([1 - s, s])
            coef, *_ = np.linalg.lstsq(M, A, rcond=None)
            res = float(np.sum((M @ coef - A) ** 2))
            if best is None or res < best[0]:
                best = (res, e12, n, coef)
    res, e12, n, (a_red, a_ox) = best
    ss = float(np.sum((A - A.mean()) ** 2))
    bound = bool(e12 - E.min() < 0.003 or E.max() - e12 < 0.003 or n < n_range[0] + 0.025
                 or n > n_range[1] - 0.025)
    return {"e12": float(e12), "n": float(n), "a_red": float(a_red), "a_ox": float(a_ox),
            "r2": 1 - res / ss if ss > 0 else float("nan"), "bound": bound}


# ----------------------------------------------------------------------------
# SEC-Tab
# ----------------------------------------------------------------------------
POT_CMAP = LinearSegmentedColormap.from_list("pot", ["#1764e8", "#8a2be2", "#e8231b"])
START_COLOR, END_COLOR = "#1764e8", "#e8231b"          # wie üblich: Ausgangsspektrum blau, Endspektrum rot
# Zwischenspektren (Zwischenstufe, z. B. Radikalkation) wie in der SI grün, weitere aus fester Palette;
# die englischen Namen stehen in der Bildunterschrift
MID_COLORS = (("#2e9e3e", "green"), ("#f28e1c", "orange"), ("#8a2be2", "purple"), ("#17a2b8", "teal"))
LAM_RANGE = (250.0, 850.0)                              # brauchbarer Bereich des Spektrometers (Ränder verrauscht)
SEQ_CMAPS = ("viridis", "cividis", "magma")             # Heatmap A: sequentiell
DIV_CMAPS = ("RdBu_r", "PuOr_r", "coolwarm")            # Heatmap ΔA: divergierend, Mitte = 0


def _hex(c):
    return c if isinstance(c, str) else "#%02x%02x%02x" % tuple(int(255 * v) for v in c[:3])


def _natural(name):
    """Sortierschlüssel mit Zahlen als Zahlen (s_2 vor s_10)."""
    return [(0, int(x), "") if x.isdigit() else (1, 0, x) for x in re.split(r"(\d+)", str(name)) if x]


def number_parts(text, kind):
    """Einträge einer Zahlenliste, wie `numbers` sie trennt -> ([Text je Position], [„0,45 = 0.45“ …]). Semikolon, Komma
    mit Leerzeichen und Komma vor einem Vorzeichen trennen immer. Sonst, kind „E“ (Potential): zwei ganze Zahlen sind ein
    Dezimalkomma („0,45“), neben Dezimalpunkten trennt das Komma („0.3,1“), mehr ist mehrdeutig und abgelehnt
    („0,45,0,6“); „nm“: Dezimalkomma vor ein oder zwei Ziffern („350,5“), vor drei Trenner („373,432“); „no“ (Nummern):
    immer Trenner."""
    out, commas = [], []
    for chunk in re.split(r";|,\s+|\s+,|,(?=[+−-])", str(text)):
        chunk = chunk.strip().rstrip(",")
        parts = chunk.split(",")
        if len(parts) > 1 and kind != "no":
            whole = [bool(re.fullmatch(r"[+−-]?\d+", p)) for p in parts]
            if not all(w or not p or re.fullmatch(r"[+−-]?\d*\.\d*", p) for w, p in zip(whole, parts)):
                parts = [chunk]                            # „0,45x“: nichts davon benutzen
            elif kind == "E":
                if any(a and b for a, b in zip(whole, whole[1:])):
                    parts = [chunk] if len(parts) > 2 else [".".join(parts)]
            else:
                join = []
                for p in parts:
                    if join and join[-1] and 1 <= len(p) <= 2 and p.isdigit() and "." not in join[-1]:
                        join[-1] += "." + p
                    else:
                        join.append(p)
                parts = join
            commas += [f"{p.replace('.', ',')} = {p}" for p in parts if "." in p and p not in chunk]
        out += [p.strip() for p in parts]
    return out, commas


def numbers(text, kind):
    """Zahlenliste eines Eingabefelds -> ([(Wert, Position der Eingabe)], Unlesbares, [„0,45 = 0.45“ …]); getrennt wird wie
    in `number_parts`."""
    out, bad, (parts, commas) = [], [], number_parts(text, kind)
    for pos, p in enumerate(parts):
        try:
            v = float(p.replace("−", "-"))
            if np.isfinite(v):
                out.append((v, pos))
            else:
                bad.append(p)
        except ValueError:
            if p:
                bad.append(p)
    return out, bad, commas


class SECFigure(X.SimpleFigure):
    """SimpleFigure + Heatmap (cfg["heatmap"]): ein Rasterbild genau im Achsenbereich (kein Clip nötig, MuPDF
    ignoriert Clip-Pfade), y-Teilstriche mit E/t/Nr., Farbskala rechts neben der dafür schmaleren Achse."""
    cax = None

    def _plot(self, sticks):
        super()._plot(sticks)
        h = self.cfg.get("heatmap")
        if not h:
            return
        cfg, ax = self.cfg, self.ax
        im = ax.imshow(h["img"], extent=h["extent"], origin="lower", aspect="auto", cmap=h["cmap"], vmin=h["vmin"],
                       vmax=h["vmax"], interpolation="antialiased", zorder=0.5)
        ax.set_xlim(h["extent"][:2])
        ax.set_ylim(h["extent"][2:])
        ax.yaxis.set_minor_locator(NullLocator())         # Nebenstriche gälten der Reihenfolge, nicht E oder t
        ax.set_yticks(h["yticks"])
        ax.set_yticklabels(h["yticklabels"])
        self.cax = self.fig.add_axes([0.9, 0.1, 0.02, 0.8])
        cb = self.fig.colorbar(im, cax=self.cax)
        cb.set_label(TABS.core.fmt_text(h["clabel"], cfg), fontsize=TABS.core.axis_title_size(cfg))
        sc = cfg.get("scale", 1.0)
        self.cax.tick_params(direction=cfg["tick_direction"], length=3 * sc, width=max(0.5, 0.8 * sc))
        TABS.core.set_tick_size(cfg, self.cax)
        cb.outline.set_linewidth(ax.spines["left"].get_linewidth())

    def _fit_axes(self, pad_in=0.06):
        super()._fit_axes(pad_in)
        if self.cax is None:
            return
        rend = self._renderer()
        fw = self.fig.get_size_inches()[0] * self.fig.dpi
        p = self.ax.get_position()
        bar, gap = 0.14 * self.fig.dpi / fw, 0.12 * self.fig.dpi / fw
        self.cax.set_position([p.x1, p.y0, bar, p.height])           # vorläufig: Breite der Beschriftung messen
        over = (self.cax.get_tightbbox(rend).x1 - self.cax.get_window_extent(rend).x1) / fw
        width = p.width - bar - gap - over
        self.ax.set_position([p.x0, p.y0, width, p.height])
        self.cax.set_position([p.x0 + width + gap, p.y0, bar, p.height])


class HeatHover:
    """Maus über der Heatmap: λ, Spektrum (E, t oder Nr.) und Wert am nächsten Messpunkt (nicht am Bildpixel)."""

    def __init__(self, F, heat, on_text):
        self.F, self.h, self.on_text = F, heat, on_text
        c = F.fig.canvas
        self.cids = [c.mpl_connect("motion_notify_event", self.move),
                     c.mpl_connect("figure_leave_event", lambda _e: on_text(""))]

    def disconnect(self):
        for cid in self.cids:
            self.F.fig.canvas.mpl_disconnect(cid)
        self.on_text("")

    def text_at(self, x, y):
        h = self.h
        j = int(np.clip(round(y) - 1, 0, len(h["Z"]) - 1))
        k = int(np.argmin(np.abs(h["lam"] - x)))
        return T("sec_hover_heat", lam=float(h["lam"][k]), y=h["hover"][j], q=h["q"],
                 v=f"{float(h['Z'][j, k]):.4f}".replace("-", "−"))

    def move(self, ev):
        if ev.inaxes is not self.F.ax or ev.xdata is None:
            return self.on_text("")
        self.on_text(self.text_at(ev.xdata, ev.ydata))


class SECTab(TABS.FigureTab):
    LABEL_CARD = True                    # Karte „Beschriftungen im Bild“

    def label_view(self):
        m = self.st.get("mode", "spectra")
        return None if m == "heatmap" else m      # Heatmap: keine Labels (electrochem.md)
    COLOR_ROLES = (("col_start", START_COLOR, "tf_col_start"), ("col_end", END_COLOR, "tf_col_end"))   # Stilkarte
    STATE_KEY = "sec"
    GUIDE, GUIDE_ACTION = "sec", ("guide_add", "choose_spectra")
    TEXT_OPTS = ("fonts", "greek", "axis_sizes", "labels", "label_size", "axes_frame")
    CAP_FIELDS = ("solvent", "start", "mid", "end")
    SI_CAPTION = "UV-Vis spectroelectrochemistry of {name}."
    RESET_KEEP = ("spec_files", "dta", "offset_s", "e_shift", "electrode", "ref_from_cv", "mid", "quantity",
                  "map_mode", "map_start", "map_step", "map_table", "map_ok", "import_note",  # Daten, Zeit, Referenz
                  "mode", "first", "last", "fit", "baseline", "diff", "trace_lams")   # Bereich, Verlauf, Fit: Auswertung
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, x_min=250.0, x_max=850.0, ymax=0.0, spec_files=[], dta=None,
                         mode="spectra", first=1, last=0, highlight=True, mid="", gradient=False, diff=False,
                         baseline=False, bands="", trace_lams="", fit=True, offset_s=0.0, e_shift=0.0,
                         electrode="", ref_from_cv=False, cap_solvent="", cap_start="", cap_mid="",
                         cap_end="", quantity="abs", map_mode="none", map_start=0.0, map_step=0.0, map_table="",
                         map_ok=False, import_note="", hm_cmap="viridis", hm_cmap_d="RdBu_r", hm_cmax=0.0)
    OLD_DEFAULTS, OLD_DATA = {"electrode": SAID.OLD_ELECTRODE}, ("spec_files", "dta")


    def arrange(self):
        super().arrange()
        # Fit-Ergebnis + „SI-Text kopieren“ als Reiter neben der Abbildung wie in CV (nicht mitten in „Darstellung“)
        self.to_right(STYLE.split_group(self.group_titled("sec_display"), self.info_box, None, T("tab_results"), n=1),
                      T("tab_results"))
        g = STYLE.split_group(self.group_titled("sec_display"), self.cb_highlight, self.ed_bands, T("grp_highlight"))
        self.fold(g, "highlight", ("highlight", "mid", "gradient", "diff", "baseline", "bands"))
    def build_controls(self):
        st = self.st
        self.info = {}
        g = QGroupBox(T("sec_data"))
        f = make_form(g)
        row = QHBoxLayout()
        self.lbl_spec = QLabel("–")
        b = QPushButton(T("choose"))
        b.clicked.connect(self.choose_spectra)
        row.addWidget(self.lbl_spec, 1)
        row.addWidget(b)
        f.addRow(T("sec_spectra"), row)
        row = QHBoxLayout()
        self.lbl_dta = QLabel(Path(st["dta"]).name if st["dta"] else "–")
        b1, b2 = QPushButton(T("choose")), QPushButton(T("remove"))
        b1.clicked.connect(self.choose_dta)
        b2.clicked.connect(lambda: self.remove_data("dta"))
        for w_ in (self.lbl_dta, b1, b2):
            row.addWidget(w_, 1 if w_ is self.lbl_dta else 0)
        f.addRow(T("sec_potential"), row)
        self.sp_offset_s = QDoubleSpinBox(decimals=1, minimum=-600, maximum=600, singleStep=1, suffix=" s",
                                          value=st["offset_s"])
        self.sp_offset_s.setToolTip(T("sec_offset_tip"))
        f.addRow(T("sec_offset"), self.sp_offset_s)
        row = QHBoxLayout()
        self.sp_shift = QDoubleSpinBox(decimals=3, minimum=-5, maximum=5, singleStep=0.01, suffix=" V",
                                       value=st["e_shift"])
        self.sp_shift.setToolTip(T("sec_shift_tip"))
        self.cb_from_cv = QCheckBox(T("sec_from_cv"))
        self.cb_from_cv.setChecked(st["ref_from_cv"])
        row.addWidget(self.sp_shift)
        row.addWidget(self.cb_from_cv)
        self.lbl_shift = STYLE.SciLabel(T("sec_shift"))           # mit „aus CV-Tab“: Name der Referenz (_sync_shift)
        f.addRow(self.lbl_shift, row)
        self.ed_electrode = QLineEdit(st["electrode"])
        self.ed_electrode.setPlaceholderText(T("ec_ref_ph"))
        self.ed_electrode.setToolTip(T("ec_ref_tip"))
        f.addRow(T("cv_electrode"), self.ed_electrode)
        self.lv.addWidget(g)

        self.map_group = g = QGroupBox(T("sec_map"))
        f = make_form(g)
        self.cmb_map = QComboBox()
        for key in ("none", "interval", "time", "potential"):
            self.cmb_map.addItem(T("sec_map_" + key), key)
        self.cmb_map.setCurrentIndex(max(0, self.cmb_map.findData(st["map_mode"])))
        f.addRow(T("sec_map_mode"), self.cmb_map)
        self.sp_map_start = QDoubleSpinBox(decimals=1, minimum=-100000, maximum=100000, singleStep=1, suffix=" s",
                                           value=st["map_start"])
        self.sp_map_start.setToolTip(T("sec_map_start_tip"))
        f.addRow(T("sec_map_start"), self.sp_map_start)
        self.sp_map_step = QDoubleSpinBox(decimals=2, minimum=0, maximum=100000, singleStep=1, suffix=" s",
                                          value=st["map_step"])
        self.sp_map_step.setToolTip(T("sec_map_step_tip"))
        f.addRow(T("sec_map_step"), self.sp_map_step)
        self.ed_map = QPlainTextEdit(st["map_table"])
        self.ed_map.setPlaceholderText(T("sec_map_table_ph"))
        self.ed_map.setFixedHeight(84)
        f.addRow(self.ed_map)
        self.cb_map_ok = QCheckBox(T("sec_map_ok"))
        self.cb_map_ok.setToolTip(T("sec_map_ok_tip"))
        self.cb_map_ok.setChecked(st["map_ok"])
        f.addRow(self.cb_map_ok)
        self.lv.addWidget(g)
        self.cmb_map.currentIndexChanged.connect(self._map_mode_changed)
        for w_ in (self.sp_map_start, self.sp_map_step):
            w_.valueChanged.connect(self.changed)
        self.cb_map_ok.toggled.connect(self.changed)
        self.ed_map.textChanged.connect(self.timer.start)

        g = QGroupBox(T("sec_display"))
        f = make_form(g)
        self.cmb_mode = QComboBox()
        for key in ("spectra", "trace", "heatmap"):
            self.cmb_mode.addItem(T("sec_mode_" + key), key)
        self.cmb_mode.setCurrentIndex(max(0, self.cmb_mode.findData(st["mode"])))
        f.addRow(T("sec_mode"), self.cmb_mode)
        row = QHBoxLayout()
        self.sp_first = QSpinBox(minimum=1, maximum=9999, value=st["first"])
        self.sp_last = QSpinBox(minimum=0, maximum=9999, value=st["last"])
        self.sp_last.setSpecialValueText(T("sec_last_all"))
        for w_ in (self.sp_first, QLabel("–"), self.sp_last):
            row.addWidget(w_)
        f.addRow(T("sec_range"), row)
        self.lbl_range = STYLE.HintLabel("")
        self.lbl_range.setStyleSheet(HINT_CSS)
        f.addRow(self.lbl_range)
        self.cb_highlight = QCheckBox(T("sec_highlight"))
        self.cb_gradient = QCheckBox(T("sec_gradient"))
        self.cb_diff = QCheckBox(T("sec_diff"))
        self.cb_baseline = QCheckBox(T("sec_baseline"))
        for cb, key in ((self.cb_highlight, "highlight"), (self.cb_gradient, "gradient"), (self.cb_diff, "diff"),
                        (self.cb_baseline, "baseline")):
            cb.setChecked(st[key])
            f.addRow(cb)
            cb.toggled.connect(self.changed)
            if cb is self.cb_highlight:
                self.ed_mid = QLineEdit(st["mid"])
                self.ed_mid.setPlaceholderText(T("sec_mid_ph_e"))
                self.ed_mid.setToolTip(T("sec_mid_tip"))
                self.lbl_mid = QLabel(T("sec_mid"))
                f.addRow(self.lbl_mid, self.ed_mid)
        self.ed_bands = QLineEdit(st["bands"])
        self.ed_bands.setPlaceholderText(T("sec_bands_ph"))
        self.lbl_bands = QLabel(T("sec_bands"))
        f.addRow(self.lbl_bands, self.ed_bands)
        self.ed_trace = QLineEdit(st["trace_lams"])
        self.ed_trace.setPlaceholderText(T("sec_trace_ph"))
        self.lbl_trace = QLabel(T("sec_trace"))
        f.addRow(self.lbl_trace, self.ed_trace)
        self.cmb_hm_value = QComboBox()                  # Heatmap: A oder ΔA – derselbe Schlüssel diff wie der Chip
        for key in ("abs", "diff"):
            self.cmb_hm_value.addItem(T("sec_hm_" + key), key)
        self.cmb_hm_value.setCurrentIndex(int(bool(st["diff"])))
        self.lbl_hm_value = QLabel(T("sec_hm_value"))
        f.addRow(self.lbl_hm_value, self.cmb_hm_value)
        self.cmb_hm_cmap = QComboBox()                   # Heatmap: Liste folgt A/ΔA (_fill_cmaps)
        self.cmb_hm_cmap.setToolTip(T("sec_hm_cmap_tip"))
        self.lbl_hm_cmap = QLabel(T("sec_hm_cmap"))
        f.addRow(self.lbl_hm_cmap, self.cmb_hm_cmap)
        self.sp_hm_cmax = QDoubleSpinBox(decimals=3, minimum=0, maximum=1e6, singleStep=0.05, value=st["hm_cmax"])
        self.sp_hm_cmax.setSpecialValueText(T("auto"))
        self.sp_hm_cmax.setToolTip(T("sec_hm_cmax_tip"))
        self.lbl_hm_cmax = QLabel(T("sec_hm_cmax"))
        f.addRow(self.lbl_hm_cmax, self.sp_hm_cmax)
        self.cb_fit = QCheckBox(T("sec_fit"))
        self.cb_fit.setToolTip(T("sec_fit_tip"))
        self.cb_fit.setChecked(st["fit"])
        self.cb_fit.toggled.connect(self.changed)
        f.addRow(self.cb_fit)
        self.lbl_info = STYLE.SciLabel("", T("results_none_plain"))      # SEC hat keinen Schritt „Auswertung“
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.btn_go_display = QPushButton(T("sec_go_display"))   # leere Ergebnisse: Ansicht steht in Schritt 2 (Sichtung)
        self.btn_go_display.clicked.connect(lambda: self.steps.set_step(1))
        # Text und Knopf in einem Block: leer mittig untereinander, mit Ergebnissen füllt der Text die Karte von oben
        self.info_box = QWidget()
        self.info_box.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        iv = QVBoxLayout(self.info_box)
        iv.setContentsMargins(0, 0, 0, 0)
        iv.setSpacing(12)
        iv.addStretch(1)
        iv.addWidget(self.lbl_info)
        iv.addWidget(self.btn_go_display, 0, Qt.AlignHCenter)
        iv.addStretch(1)
        f.addRow(self.info_box)                          # „SI-Text kopieren“ steht im Reiter SI-Text
        self.lv.addWidget(g)
        self.lv.addWidget(self.caption_box())            # Bildunterschrift für den SI-Export
        for w_ in (self.sp_offset_s, self.sp_shift):
            w_.valueChanged.connect(self.changed)
        for w_ in (self.sp_first, self.sp_last):
            w_.valueChanged.connect(self.changed)
        self.cb_from_cv.toggled.connect(self.changed)
        self.cmb_mode.currentIndexChanged.connect(self.changed)
        self.cmb_mode.currentIndexChanged.connect(self._view_fields)
        self._fill_cmaps()
        self.cmb_hm_value.currentIndexChanged.connect(lambda i: self.cb_diff.setChecked(bool(i)))
        self.cb_diff.toggled.connect(self._sync_hm_value)
        self.cmb_hm_cmap.currentIndexChanged.connect(self.changed)
        self.sp_hm_cmax.valueChanged.connect(self.changed)
        for ed in (self.ed_mid, self.ed_bands, self.ed_trace, self.ed_electrode):
            ed.editingFinished.connect(self.changed)
        self._show_files()
        QTimer.singleShot(0, self, self._view_fields)           # nach tidy (Chip-Zeilen) und der Karte „Achsen“ (sp_ymax)

    def _view_fields(self, *_):
        """Nur die Felder der gewählten Ansicht zeigen (Muster EPR); Chip-Zeilen ohne sichtbaren Chip entfallen von
        selbst (ChipRow.sync)."""
        v = self.cmb_mode.currentData()
        own = {"spectra": (self.cb_highlight, self.cb_gradient, self.lbl_mid, self.ed_mid, self.lbl_bands,
                           self.ed_bands),
               "trace": (self.lbl_trace, self.ed_trace, self.cb_fit),
               "heatmap": (self.lbl_hm_value, self.cmb_hm_value, self.lbl_hm_cmap, self.cmb_hm_cmap, self.lbl_hm_cmax,
                           self.sp_hm_cmax)}
        for key, ws in own.items():
            for w_ in ws:
                w_.setVisible(key == v)
        self.cb_diff.setVisible(v != "heatmap")            # dort steht A/ΔA als Auswahl in der Karte Darstellung
        form = self.sp_ymax.parentWidget().layout()        # y-Maximum gilt nicht für die Heatmap (y = Reihenfolge)
        if isinstance(form, QFormLayout) and form.indexOf(self.sp_ymax) >= 0:
            form.setRowVisible(self.sp_ymax, v != "heatmap")

    def _sync_hm_value(self, on):
        self.cmb_hm_value.blockSignals(True)
        self.cmb_hm_value.setCurrentIndex(int(on))
        self.cmb_hm_value.blockSignals(False)

    def _fill_cmaps(self):
        """Farbskalen passend zur Größe: A sequentiell, ΔA divergierend (Mitte 0); jede Liste merkt ihre Wahl."""
        names, cur = (DIV_CMAPS, self.st["hm_cmap_d"]) if self.cb_diff.isChecked() else (SEQ_CMAPS, self.st["hm_cmap"])
        if [self.cmb_hm_cmap.itemData(i) for i in range(self.cmb_hm_cmap.count())] == list(names):
            return
        self.cmb_hm_cmap.blockSignals(True)
        self.cmb_hm_cmap.clear()
        for n_ in names:
            self.cmb_hm_cmap.addItem(n_[:1].upper() + n_[1:].removesuffix("_r"), n_)   # wie EPR: „Viridis“
        self.cmb_hm_cmap.setCurrentIndex(max(0, self.cmb_hm_cmap.findData(cur)))
        self.cmb_hm_cmap.blockSignals(False)

    def _set(self, k, v):
        if k == "dta" and v is None:
            return self.remove_data("dta")
        self.st[k] = v
        self._show_files()
        self.timer.start()

    def remove_data(self, what):
        """„dta“ (Potential), „spectra“ (ganze Serie) oder der Pfad eines Spektrums der Serie."""
        st, files = self.st, self.st["spec_files"]
        gone = [st["dta"]] if what == "dta" and st.get("dta") else list(files) if what == "spectra" else [p for p in files if p == what]
        if not gone:
            return False
        rest = files if what == "dta" else [p for p in files if p not in gone]
        merged = self.is_merged_series()

        def drop():
            if what == "dta":
                st["dta"] = None
            else:
                st["spec_files"] = rest
                st["import_note"] = "\n".join(self._file_warnings(rest)) if merged and rest else ""
                self.cb_map_ok.setChecked(False)             # bestätigt war die Zuordnung der bisherigen Serie
                st["map_ok"] = False
            self._show_files()
            self.timer.start()
        return RM.remove(self, gone, drop, T("rm_spectra") if what == "spectra" else Path(gone[0]).name)

    def _show_files(self):
        n = len(self.st["spec_files"])
        merged = self.is_merged_series()
        text = T("sec_n_spectra", n=n) if n else "–"
        self.lbl_spec.setText(f"{text} ({T('sec_q_' + self.st['quantity'])})" if merged else text)
        self.lbl_dta.setText(Path(self.st["dta"]).name if self.st.get("dta") else "–")
        self.map_group.setVisible(merged)
        self.sp_offset_s.setEnabled(not merged)
        self._map_mode_changed()

    def is_merged_series(self):
        files = self.st["spec_files"]
        return bool(files) and Path(files[0]).exists() and is_merged(files[0])

    def _map_mode_changed(self, *_):
        mode = self.cmb_map.currentData()
        for w_, on in ((self.sp_map_start, mode == "interval"), (self.sp_map_step, mode == "interval"),
                       (self.ed_map, mode in ("time", "potential")), (self.cb_map_ok, mode != "none")):
            w_.setVisible(on)
            form = w_.parentWidget().layout()                # Chips liegen in einer eigenen Zeile ohne Formular
            lab = form.labelForField(w_) if isinstance(form, QFormLayout) else None
            if lab:
                lab.setVisible(on)
        if _:
            self.changed()

    def collect(self):
        self.st.update(offset_s=self.sp_offset_s.value(),        # zeigt das Feld den CV-Wert, bleibt der eigene
                       e_shift=self.st["e_shift"] if getattr(self, "_shift_cv", False) else self.sp_shift.value(),
                       ref_from_cv=self.cb_from_cv.isChecked(),
                       mode=self.cmb_mode.currentData(), first=self.sp_first.value(), last=self.sp_last.value(),
                       highlight=self.cb_highlight.isChecked(), mid=self.ed_mid.text().strip(),
                       gradient=self.cb_gradient.isChecked(),
                       diff=self.cb_diff.isChecked(), baseline=self.cb_baseline.isChecked(),
                       bands=self.ed_bands.text().strip(), trace_lams=self.ed_trace.text().strip(),
                       fit=self.cb_fit.isChecked(), map_mode=self.cmb_map.currentData(),
                       map_start=self.sp_map_start.value(), map_step=self.sp_map_step.value(),
                       map_table=self.ed_map.toPlainText(), map_ok=self.cb_map_ok.isChecked(),
                       hm_cmax=self.sp_hm_cmax.value())
        SAID.named(self.st, "electrode", self.ed_electrode.text().strip())
        cm = self.cmb_hm_cmap.currentData()                  # Liste kann noch die der anderen Größe sein
        if cm:
            self.st["hm_cmap_d" if cm in DIV_CMAPS else "hm_cmap"] = cm
        self._fill_cmaps()

    def choose_spectra(self):
        if not self.main.ensure_project():
            return
        ps, _ = QFileDialog.getOpenFileNames(self, T("sec_spectra"), self.main.settings.value("last_dir", ""),
                                             T("sec_flt") + " (*.txt *.TXT);;" + T("flt_all"))
        if ps:
            self.load_spectra(ps)

    def load_spectra(self, ps):
        """Auswahl oder abgelegte Dateien; was nicht gelesen wird, wird immer gemeldet."""
        bw, merged = [p for p in ps if is_bwspec(p)], [p for p in ps if is_merged(p)]
        rest = len(ps) - len(bw) - len(merged)
        if not bw and not merged:
            self.main.error(T("sec_none_read", n=rest))
            return
        if bw and merged:
            self.main.error(T("sec_mixed"))
            return
        quantity = "abs"
        if merged:
            kinds = {merged_quantity(p) for p in merged}
            quantity = kinds.pop() if len(kinds) == 1 and None not in kinds else self._ask_quantity()
            if quantity is None:
                return
            merged = [p for p in merged if merged_quantity(p) in (quantity, None)]   # nie Abs und Raw in einer Serie
        chosen = sorted(bw or merged, key=lambda p: _natural(Path(p).name))
        notes = [T("sec_skipped", n=rest)] if rest else []
        notes += self._file_warnings(chosen) if merged else []
        self.st["spec_files"] = [self.main.import_file(p, PRJ.data_sub(self.STATE_KEY)) for p in chosen]
        self.st.update(quantity=quantity, import_note="\n".join(notes))
        self._show_files()
        self.timer.start()

    def _ask_quantity(self):
        names = [T("sec_q_abs"), T("sec_q_raw")]
        name, ok = QInputDialog.getItem(self, T("sec_spectra"), T("sec_q_ask"), names, 0, False)
        return ("abs", "raw")[names.index(name)] if ok else None

    @staticmethod
    def _file_warnings(paths):
        """Nur Warnungen, keine Zuordnung: Lücken in den Nummern und Dateizeiten, die rückwärts oder weit springen
        (Zähler neu gestartet, zwei Messungen in einem Ordner)."""
        out = []
        nums = [file_number(Path(p).stem) for p in paths]
        if None not in nums and nums[-1] - nums[0] + 1 != len(set(nums)):
            out.append(T("sec_gap", n=nums[-1] - nums[0] + 1 - len(set(nums))))
        times = [Path(p).stat().st_mtime for p in paths]
        for a, b, t0, t1 in zip(paths, paths[1:], times, times[1:]):
            if t1 < t0 or t1 - t0 > 600:
                out.append(T("sec_time_break", a=Path(a).stem, b=Path(b).stem))
        return out

    def choose_dta(self):
        if not self.main.ensure_project():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("sec_potential"), self.main.settings.value("last_dir", ""),
                                           "Gamry (*.DTA *.dta);;" + T("flt_all"))
        if p:
            self._set("dta", self.main.import_file(p, PRJ.data_sub(self.STATE_KEY)))

    # -- Daten ---------------------------------------------------------------------
    def series(self):
        """-> (Spektren nach Zeit sortiert, Potentiale in V vs. Referenzelektrode oder None)."""
        st = self.st
        files = [p for p in st["spec_files"] if Path(p).exists()]
        self.gone = len(st["spec_files"]) - len(files)     # verschoben/gelöscht: melden, nicht still weglassen
        sp = [self.cache(("bws", p), lambda p=p: read_spectrum(p)) for p in files]
        sp.sort(key=lambda s: (s["time"] is None, s["time"] or 0, _natural(s["name"])))
        E, self.outside, self.map_notes, self.beyond = None, 0, [], None
        g = None
        if st.get("dta") and Path(st["dta"]).exists() and sp:
            g = self.cache(("cv", st["dta"]), lambda: CV.read_gamry(st["dta"]))
        if sp and sp[0].get("merged"):
            E, keep, self.map_notes = assign_potentials(sp, g, st)
            if E is not None:                              # ohne Potential nicht zeigen, statt eines falschen Werts
                sp, E = [s for s, k in zip(sp, keep) if k], E[keep]
        elif g is not None:
            E, self.outside = potentials(sp, g, st["offset_s"], with_outside=True)
            self.beyond = None if E is None else beyond_record(sp, g, st["offset_s"])
        return sp, E

    def n_beyond(self, sel):
        """Zahl der gezeigten Spektren ohne gemessenes Potential (vor oder nach der Potentialmessung)."""
        b = getattr(self, "beyond", None)
        return 0 if b is None else int(sum(bool(b[i]) for i in sel))

    def map_sentence(self):
        """Herkunft der Potentiale einer Serie ohne Zeitstempel (Methodentext, Unterschrift)."""
        st = self.st
        return {"interval": f"The spectra files carry no timestamps; potentials were taken from the potentiostat "
                            f"record using a confirmed acquisition schedule (first spectrum at t = "
                            f"{st['map_start']:g} s, one spectrum every {st['map_step']:g} s).".replace("= -", "= −"),
                "time": "The spectra files carry no timestamps; potentials were taken from the potentiostat record "
                        "using a confirmed table of acquisition times.",
                "potential": "The spectra files carry no timestamps; potentials were assigned from a confirmed table "
                             "of applied potentials."}.get(st["map_mode"], "") if st["map_ok"] else ""

    def e_offset(self):
        """Verschiebung der Potentialachse (E_Achse = E − Offset) und Achsenbeschriftung der Referenz. „aus CV-Tab“
        ohne Fc-Referenz dort: Achse wie gemessen gegen die Elektrode **dieses** Tabs; Hinweis des CV-Tabs in ref_note."""
        st = self.st
        self.ref_note = ""
        if st["ref_from_cv"]:
            off, label, self.ref_note = self.main.cv_tab.reference_offset()
            return off, (label if label.startswith("Fc") else SAID.electrode(st["electrode"]))
        return st["e_shift"], ("Fc$^{0/+}$" if st["e_shift"] else SAID.electrode(st["electrode"]))

    def preset_electrode(self):
        return SAID.is_preset(self.st, "electrode", SAID.OLD_ELECTRODE)

    def confirm_electrode(self):
        """Die frühere Vorgabe stimmt: ab jetzt eine Angabe des Nutzers."""
        self.st["electrode_named"] = True
        self.timer.start()

    def electrode_note(self):
        """Hinweis, wenn die Achse gegen die Elektrode läuft und niemand sie angegeben hat (Gamry-Dateien nennen keine)."""
        if str(self.e_offset()[1]).startswith("Fc"):
            return ""
        return (T("ec_ref_empty") if not self.st["electrode"] else
                T("ec_ref_unstated", axis=self.st["electrode"]) if self.preset_electrode() else "")

    def shift_sentence(self):
        """Woher die Skala der Achse kommt (Methodentext)."""
        st, (off, lab) = self.st, self.e_offset()
        if not str(lab).startswith("Fc"):
            return f"Potentials are given vs. {lab}."
        if not st["ref_from_cv"]:
            return SAID.entered_shift(off, st["electrode"])
        cv = self.main.cv_tab
        if cv.st["ref_mode"] != "internal":
            return SAID.entered_shift(off, cv.st["ref_electrode"])
        comp, val = cv.st["ref_compound"], cv.st["ref_value"]
        return (f"Potentials were converted to the ferrocene/ferrocenium scale (Fc0/+) with the half-wave potential of "
                f"{CV.REF_NAMES_EN.get(comp, ('the internal standard', ''))[0]} from cyclic voltammetry ({SAID.volts(off + val)} V vs. "
                f"{SAID.electrode(cv.st['ref_electrode'])}" + ("" if comp == "fc" else f", corresponding to {SAID.volts(val, 2)} V vs. Fc0/+")
                + ").")

    def _sync_shift(self):
        """Feld „E(Fc⁺/Fc) gemessen“ zeigt den eigenen Wert; mit „aus CV-Tab“ gesperrt E½ der Referenz des CV-Tabs unter
        deren Namen (der eigene Wert bleibt in st["e_shift"])."""
        cv = bool(self.st["ref_from_cv"])
        v, name = self._cv_reference() if cv else (self.st["e_shift"], None)
        self._shift_cv = cv
        self.sp_shift.blockSignals(True)
        self.sp_shift.setValue(v)
        self.sp_shift.blockSignals(False)
        self.sp_shift.setEnabled(not cv)
        key = ("sec_shift" if not cv else "z1_sec_ref_e12_named" if name else "z1_sec_ref_e12" if name == ""
               else "z1_sec_ref_shift")
        self.sp_shift.setToolTip(T("sec_shift_tip") if not cv else T("z1_sec_ref_shift_tip") if name is None
                                 else T("z1_sec_ref_e12_tip"))
        self.lbl_shift.setText(T(key, name=name) if name else T(key))      # kurz für LABEL_W, Langform im Tooltip
        self.lbl_shift.setToolTip("" if not cv else T(key + "_long", name=name) if name else T(key + "_long"))

    def _cv_reference(self):
        """„aus CV-Tab“ (Entscheidung 82): E½ der dort benutzten Referenz gegen die Elektrode und ihr Name ("" = eigene
        Referenz ohne Namen). Die Achse rechnet mit E½ − Wert der Referenz (e_offset); bei Fc ist das dieselbe Zahl.
        Verschiebung von Hand und keine gefundene Referenz (0 wie bisher, der Hinweis nennt das): Name None, das Feld
        heißt „Verschiebung (CV)“ (Entscheidung 126) und zeigt die benutzte Verschiebung."""
        cv = self.main.cv_tab
        off, label, _ = cv.reference_offset()
        if label.startswith("Fc") and cv.st["ref_mode"] == "internal":
            return off + cv.st["ref_value"], CV.REFERENCES.get(cv.st["ref_compound"], ("",))[0]
        return off, None

    def showEvent(self, ev):
        """Referenz aus dem CV-Tab dort geändert: beim Anzeigen neu zeichnen (Export und SI rechnen ohnehin frisch)."""
        super().showEvent(ev)
        if self.st.get("ref_from_cv") and getattr(self, "_ref_used", None) is not None \
                and self._ref_used != (self.e_offset(), self.ref_note):    # .get: beim Schließen ist der Zustand leer
            QTimer.singleShot(0, self, self.render)

    def selection(self, n):
        """Indizes der gezeigten Spektren (Bereich erstes–letztes, 0-basiert)."""
        st = self.st
        i0 = min(max(st["first"], 1), n) - 1
        i1 = n - 1 if not st["last"] else min(max(st["last"], i0 + 1), n) - 1
        return list(range(i0, i1 + 1))

    def mid_indices(self, sel, Eax, with_pos=False):
        """Zwischenspektren aus st["mid"]: Potentiale (Achsenskala) -> gezeigtes Spektrum mit dem nächstliegenden
        Potential (bei gleichem Abstand das erste); ohne Potentiale Nummern der Spektren (wie „Spektren (Nr.)“).
        Erstes/letztes und Doppelte fallen weg, Reihenfolge wie eingegeben. with_pos: [(Index, Position der Eingabe)]
        (Namen in cap_mid gehören zur Eingabe, nicht zur gefilterten Liste)."""
        out, pos = [], []
        for v, k in numbers(self.st.get("mid", ""), "no" if Eax is None else "E")[0]:   # leere/ungültige zählen als Position
            if Eax is not None:
                i = sel[int(np.argmin(np.abs(Eax[sel] - v)))]
            else:
                i = int(round(v)) - 1
                if i not in sel:
                    continue
            if i not in (sel[0], sel[-1]) and i not in out:
                out.append(i)
                pos.append(k)
        n = len(MID_COLORS)
        return list(zip(out[:n], pos[:n])) if with_pos else out[:n]

    def _read(self, fields, lam0):
        """Zahlenfelder der gezeigten Ansicht {Schlüssel: Art} -> {Schlüssel: Werte}; λ außerhalb der gemessenen Spektren
        fällt weg (np.interp gäbe den Randwert). Unlesbares, Abgelehntes und gelesene Dezimalkommas stehen im Hinweis."""
        out, bad, commas, gone = {}, [], [], []
        for key, kind in fields.items():
            vals, b, c = numbers(self.st.get(key, ""), kind)
            bad, commas = bad + b, commas + c
            out[key] = [v for v, _ in vals if kind != "nm" or lam0.min() <= v <= lam0.max()]
            gone += [f"{v:g}" for v, _ in vals if v not in out[key]]
        if commas:
            self.add_note(T("sec_comma", t="; ".join(commas)))
        if bad:
            self.add_note(T("sec_number_bad", t="; ".join(bad)))
        if gone:
            self.add_note(T("sec_lam_range", t=", ".join(gone), a=f"{lam0.min():.0f}", b=f"{lam0.max():.0f}"))
        return out

    _x_is_E = None                                         # A gegen E oder gegen die Nummer (erst beim Zeichnen bekannt)

    def y_kind(self):
        """Die Heatmap zeigt an der y-Achse die Reihenfolge."""
        return "" if self.st["mode"] == "heatmap" else self.field_kind("y")[0]

    def axis_slot(self, k):
        if k == "x" and self.st["mode"] == "trace":
            return None if self._x_is_E is None else ("_E" if self._x_is_E else "_n", 1.0)
        return super().axis_slot(k)

    def field_kind(self, k):
        """A, ΔA oder Rohsignal; die Wellenlänge ist in Spektren und Heatmap dieselbe."""
        st = self.st
        return ("" if k == "x" else ("_raw" if st["quantity"] == "raw" else "_A") + ("_diff" if st["diff"] else "")), 1.0

    def figure_spec(self):
        st = self.st
        self._drawn = self._e_used = False                 # für den Methodentext
        # Start/Ende-Farben nur im Spektrenbild (Kurven und Bandenlabels); Rolle -> Grund (Stilkarte)
        self.roles_idle = {} if st["mode"] == "spectra" else dict.fromkeys(TABS.style_keys(self), "tf_idle_spectra")
        sp, E = self.series()
        self.fits = []                                     # (λ, Nernst-Fit) für den SI-Text
        self.ref_label = None
        self._heat = None                                  # Heatmap: Daten für Hover, CSV und Methodentext
        self._sync_shift()
        if not sp:
            self.lbl_info.setText("")
            self._show_go(True)
            return None
        sel = self.selection(len(sp))
        i0, i1 = sel[0], sel[-1]
        off, ref_label = self.e_offset()
        self.ref_label = ref_label
        self._ref_used = ((off, ref_label), self.ref_note)
        Eax = None if E is None else E - off
        self.ed_mid.setPlaceholderText(T("sec_mid_ph_e" if Eax is not None else "sec_mid_ph_n"))
        self._x_is_E = Eax is not None
        cfg = self.base_cfg()
        lam0 = sp[sel[0]]["lam"]
        bl_win = (lam0 >= 780) & (lam0 <= 820)              # Nullpunkt: Mittel 780–820 nm

        def on_grid(s):
            y = np.interp(lam0, s["lam"], s["A"])
            return y - float(np.mean(y[bl_win])) if (st["baseline"] and bl_win.any()) else y
        self._bl_applied = bool(st["baseline"] and bl_win.any())   # für den Methodentext
        ref_y = on_grid(sp[sel[0]])

        def ys(s):
            return on_grid(s) - ref_y if st["diff"] else on_grid(s)
        rng = (T("sec_range_info_e", a=CV._fmt_e(Eax[i0], 2), b=CV._fmt_e(Eax[i1], 2), n=len(sel))   # Stellen wie Legende
               if Eax is not None else T("sec_range_info", n=len(sel)))
        self.lbl_range.setText(rng)
        info = [self.ref_note] if self.ref_note else []    # Herkunft bzw. Fehlen der Referenz aus dem CV-Tab
        lim = (lam0.min(), lam0.max()) if sp[0].get("merged") else LAM_RANGE   # NIR nicht abschneiden
        x0, x1 = (st["x_min"], st["x_max"]) if not st["x_auto"] else (max(lim[0], lam0.min()),
                                                                      min(lim[1], lam0.max()))
        if st["mode"] == "trace":
            lams = self._read({"trace_lams": "nm"}, lam0)["trace_lams"]
            if not lams and st["trace_lams"].strip():      # alle abgelehnt: keine Kurve statt still einer anderen λ
                self.lbl_info.setText("")
                self._show_go(True)
                return None
            lams = lams or [float(lam0[np.argmax(np.abs(ys(sp[sel[-1]]) - ys(sp[sel[0]])))])]
            xs = Eax[sel] if Eax is not None else np.arange(1, len(sel) + 1, dtype=float)
            curves, labels = [], []
            for k, lam in enumerate(lams[:6]):
                a = np.array([float(np.interp(lam, lam0, ys(sp[i]))) for i in sel])
                col = CCOL.by_place(self.main, "sec", k + 1)[0] if len(lams) > 1 else "#000000"
                curves.append({"x": xs, "y": a, "color": col, "label": f"{lam:g} nm", "ls": "-", "lw": 1.3,
                               "marker": "o"})
                if st["fit"] and Eax is not None and st["quantity"] == "abs" and len(np.unique(np.round(xs, 2))) >= 5:
                    fit = nernst_fit(xs, a)
                    if fit and fit["bound"]:
                        info.append(T("sec_fit_bound", lam=f"{lam:g}"))
                    elif fit:
                        xf = np.linspace(xs.min(), xs.max(), 300)
                        s_ = 1 / (1 + np.exp(-fit["n"] * F_RT * (xf - fit["e12"])))
                        curves.append({"x": xf, "y": fit["a_red"] + (fit["a_ox"] - fit["a_red"]) * s_, "color": col,
                                       "label": None, "ls": "--", "lw": 1.0, "fitted": True, "hover_name": f"{T('cp_fit')} {lam:g} nm"})
                        info.append(T("sec_fit_info", lam=f"{lam:g}", e12=CV._fmt_e(fit["e12"]), n=f"{fit['n']:.2f}",
                                      r2=TABS.core.r2_text(fit['r2'])))
                        self.info[lam] = fit
                        self.fits.append((lam, fit))
            cfg["xlim"] = [float(xs.min()), float(xs.max())]
            span = float(np.ptp(np.concatenate([c["y"] for c in curves]))) or 1.0
            ymin = float(min(c["y"].min() for c in curves))
            cfg["ylim"] = [ymin - 0.08 * span, st["ymax"] if st["ymax"] > 0 else ymin + 1.15 * span]
            cfg["xlabel"] = f"E [V vs. {CV.axis_ref(ref_label)}]" if Eax is not None else T("sec_index")
            cfg["ylabel"] = (("Δ raw signal" if st["diff"] else "raw signal") if st["quantity"] == "raw"
                             else ("ΔA" if st["diff"] else "A")) + " [arb. u.]"
        elif st["mode"] == "heatmap":
            curves, labels = [], []
            cfg["heatmap"] = self._heatmap(sp, sel, Eax, ref_label, lam0, ys, x0, x1)
            cfg["xlim"], cfg["ylim"] = list(cfg["heatmap"]["extent"][:2]), list(cfg["heatmap"]["extent"][2:])
            cfg["xlabel"], cfg["ylabel"] = "wavelength [nm]", self._heat["ylabel"]
        else:
            curves, labels = [], []
            mids = self.mid_indices(sel, Eax) if st["highlight"] else []
            bands = self._read(dict({"mid": "no" if Eax is None else "E"} if st["highlight"] else {}, bands="nm"),
                               lam0)["bands"]
            if mids:
                info.append(T("sec_mid_info", items=", ".join(
                    f"{T('sec_index')} {i + 1}" + (f" ({CV._fmt_e(Eax[i], 2)} V)" if Eax is not None else "")
                    for i in mids)))
            # hervorgehoben: (Index, Farbe) – Start, Zwischenstufen, Ende
            marked = [(sel[0], TABS.role_color(st, "col_start", START_COLOR))] + \
                [(i, MID_COLORS[k][0]) for k, i in enumerate(mids)] + [(sel[-1], TABS.role_color(st, "col_end", END_COLOR))]
            mcol = dict(marked)
            if not bands:                                   # ohne Bandenlabels wirken die Farben nur über die Kurven
                if not st["highlight"] or st["gradient"]:
                    self.roles_idle = dict.fromkeys(TABS.style_keys(self), "tf_idle_sec_curves")
                elif len(sel) == 1:                         # ein Spektrum ist zugleich Ende
                    self.roles_idle = {"col_start": "tf_idle_single"}
            for j, i in enumerate(sel):
                hi = i in mcol
                if st["gradient"]:
                    col = _hex(POT_CMAP(j / max(1, len(sel) - 1)))
                    lw = 1.6 if (st["highlight"] and hi) else 0.8
                elif st["highlight"] and hi:
                    col, lw = mcol[i], 1.6
                else:
                    col, lw = "#b0b0b0", 0.5
                lab = None
                if hi and Eax is not None:
                    lab = CV._fmt_e(Eax[i], 2) + " V"
                curves.append({"x": lam0, "y": ys(sp[i]), "color": col, "label": lab, "ls": "-", "lw": lw,
                               "z": 3 if hi else 2, "uid": i, "file": sp[i],
                               "hover_name": lab or (CV._fmt_e(Eax[i], 2) + " V" if Eax is not None else f"{T('sec_index')} {i + 1}")})
            # Hervorgehobene Spektren zuletzt zeichnen (oben)
            curves.sort(key=lambda c: c.get("z", 2))
            ys_marked = [(ys(sp[i]), c) for i, c in marked]
            for lam in bands:
                # Farbe der hervorgehobenen Kurve mit der größten |A| an dieser Wellenlänge
                col = max(ys_marked, key=lambda yc: abs(float(np.interp(lam, lam0, yc[0]))))[1]
                labels.append({"key": f"label_sec_{lam:g}", "lam": lam, "text": f"λ =  {lam:g} nm", "color": col,
                               "near": True})
            cfg["xlim"] = [x0, x1]
            win = (lam0 >= x0) & (lam0 <= x1)
            vals = np.concatenate([c["y"][win] for c in curves])
            span = float(np.ptp(vals)) or 1.0
            ymin = min(0.0, float(vals.min()))
            cfg["ylim"] = [ymin - 0.03 * span, st["ymax"] if st["ymax"] > 0 else float(vals.max()) + 0.1 * span]
            cfg["xlabel"] = "wavelength [nm]"
            cfg["ylabel"] = (("Δ raw signal" if st["diff"] else "raw signal") if st["quantity"] == "raw"
                             else ("ΔA" if st["diff"] else "absorbance")) + " [arb. u.]"
        if self.gone:
            info.append(T("sec_gone", n=self.gone))
        if sp[0].get("merged"):
            info += ([st["import_note"]] if st["import_note"] else []) + self.map_notes
            if E is None:
                info.append(T("sec_no_map"))
        elif E is None and st.get("dta"):
            info.append(T("sec_no_time"))
        elif E is not None and self.outside:              # > 30 s außerhalb (Ruhepotential davor ist normal)
            info.append(T("sec_outside", n=self.outside))
        elif E is not None and self.n_beyond(sel):           # kurz davor oder danach: nur sagen, welches Potential da steht
            info.append(T("sec_beyond", n=self.n_beyond(sel)))
        if E is not None and self.electrode_note():
            self.add_note(self.electrode_note())               # unter der Abbildung wie im CV-Tab
        if info == [self.ref_note]:                        # nur der Referenzhinweis: Platzhalter bleibt sichtbar
            info.insert(0, T("results_none_plain"))
        self.lbl_info.setText("\n".join(info))
        self._show_go(self.lbl_info.text().startswith(T("results_none_plain")))
        self._drawn, self._e_used = True, Eax is not None
        return cfg, curves, labels, []

    def _show_go(self, on):
        """Leere Ergebnisse: Text und Knopf mittig; mit Ergebnissen füllt der Text die Karte von oben."""
        self.btn_go_display.setVisible(on)
        iv = self.info_box.layout()
        for i, k in enumerate((1, 0, 0, 1) if on else (0, 1, 0, 0)):
            iv.setStretch(i, k)

    def _heatmap(self, sp, sel, Eax, ref_label, lam0, ys, x0, x1):
        """Heatmap: Zeilen = gezeigte Spektren in Messreihenfolge (erstes unten), Spalten = λ. Das Bild liegt genau im
        Datenbereich [x0, x1] × [0.5, n + 0.5] (MuPDF ignoriert Clip-Pfade): Pixelmitten auf einem gleichmäßigen Raster,
        linear interpoliert. y-Beschriftung: E (nur wenn Potentiale da sind), sonst Zeit seit dem ersten gezeigten
        Spektrum aus den Dateien, sonst die Nummer – nie erfunden."""
        st = self.st
        win = (lam0 >= x0) & (lam0 <= x1)
        lam_w = lam0[win]
        Z = np.array([ys(sp[i])[win] for i in sel])
        m = max(2, len(lam_w))
        grid = x0 + (np.arange(m) + 0.5) * (x1 - x0) / m
        img = np.array([np.interp(grid, lam_w, z) for z in Z])
        n = len(sel)
        fin = Z[np.isfinite(Z)]
        raw = st["quantity"] == "raw"
        q = ("Δ raw signal" if st["diff"] else "raw signal") if raw else ("ΔA" if st["diff"] else "absorbance")
        if st["diff"]:                                     # Mitte der divergierenden Skala = 0
            top = st["hm_cmax"] if st["hm_cmax"] > 0 else (float(np.max(np.abs(fin))) if fin.size else 0.0) or 1.0
            vmin, vmax = -top, top
            cmap = st["hm_cmap_d"] if st["hm_cmap_d"] in DIV_CMAPS else DIV_CMAPS[0]
        else:
            vmax = st["hm_cmax"] if st["hm_cmax"] > 0 else (float(fin.max()) if fin.size else 1.0)
            vmin = min(float(fin.min()) if fin.size else 0.0, vmax)
            cmap = st["hm_cmap"] if st["hm_cmap"] in SEQ_CMAPS else SEQ_CMAPS[0]
        if Eax is not None:
            kind, yv = "E", np.array([Eax[i] for i in sel])
            ylab = [TABS.core.fmt_num(v, 2) for v in yv]                     # Achse wie bisher, nie „−0.00“
            hover = [f"E = {CV._fmt_e(v)} V" for v in yv]
            ylabel = f"E [V vs. {CV.axis_ref(ref_label)}]"
        elif all(sp[i]["time"] is not None for i in sel):
            kind = "t"
            yv = np.array([(sp[i]["time"] - sp[sel[0]]["time"]).total_seconds() for i in sel])
            unit, f_, nd = ("min", 60.0, 1) if yv.max() >= 600 else ("s", 1.0, 0)
            ylab = [f"{v / f_:.{nd}f}" for v in yv]
            hover = [f"t = {v:.0f} s" for v in yv]
            ylabel = f"t [{unit}]"
        else:
            kind, yv = "n", np.array([i + 1 for i in sel], float)
            ylab = [str(i + 1) for i in sel]
            hover = [f"{T('sec_index')} {i + 1}" for i in sel]
            ylabel = T("sec_index")
        ticks = [int(v) for v in MaxNLocator(nbins=8, integer=True).tick_values(1, n) if 1 <= v <= n] or [1]
        self._heat = dict(kind=kind, lam=lam_w, Z=Z, yv=yv, hover=hover, q=q, m=m, x0=x0, x1=x1, ylabel=ylabel,
                          nums=[i + 1 for i in sel])
        return dict(img=img, extent=(float(x0), float(x1), 0.5, n + 0.5), cmap=cmap, vmin=vmin, vmax=vmax,
                    clabel=q + " [arb. u.]", yticks=ticks, yticklabels=[ylab[k - 1] for k in ticks])

    def build(self, fig):
        quiet = TABS.core.LOG
        TABS.core.LOG = lambda *a: None
        try:
            spec = self.figure_spec()
        finally:
            TABS.core.LOG = quiet
        if spec is None:
            return None
        cfg, curves, labels, sticks = spec
        self.axes_apply(cfg)
        TABS.core.setup_fonts(TABS.plt, cfg)
        return SECFigure(TABS.plt, cfg, curves, labels, self.layout(), fig=fig, sticks=sticks)

    def render(self):
        super().render()
        if self.F is not None and self.F.cfg.get("heatmap") and self.hover is not None:
            self.hover.disconnect()                        # Kurven-Hover hat hier nichts: eigener für die Pixel
            self.hover = HeatHover(self.F, self._heat, self.main.show_hover)

    def export_to(self, base):
        out = super().export_to(base)
        h = self._heat if self.st["mode"] == "heatmap" else None
        if h:                                              # Daten der Heatmap statt einer leeren Kurventabelle
            from elucida.core import tables as TBL
            data = next(p for p in out if p.name.endswith("_data.csv"))
            ycol = h["kind"] != "n"
            head = ["spectrum no."] + ([h["ylabel"]] if ycol else []) + [f"{v:.10g} nm" for v in h["lam"]]
            TBL.write_csv(data, head, ([h["nums"][k]] + ([h["yv"][k]] if ycol else []) + [float(v) for v in z]
                                       for k, z in enumerate(h["Z"])))
        return out

    def si_caption(self, name):
        """Wie in der SI: „UV-Vis-SEC of <b>3b</b> in THF. Color coding: <b>neutral</b> (blue), <b>dication</b> (red).
        Starting potential (vs. Ag/AgNO3): −1.30 V; End potential (vs. Ag/AgNO3): 0.70 V.“ Potentiale aus dem Scan
        (erstes/letztes gezeigtes Spektrum), Namen der Spezies und Lösungsmittel aus den Feldern."""
        import html
        from elucida.si.lines import chem_html
        st = self.st
        sp, E = [], None
        try:
            sp, E = self.series()
        except Exception as ex:                            # Unterschrift ohne Potentiale, aber nicht unbemerkt
            self.main.log_signal.emit(f"SEC: {ex}")
        method = "UV-Vis-NIR-SEC" if sp and sp[0]["lam"].max() > 1100 else "UV-Vis-SEC"
        title = method if st["mode"] != "trace" else f"Absorbance at selected wavelengths during {method}"
        if st["quantity"] == "raw":
            title = f"Raw detector signal during {method}"
        heat = st["mode"] == "heatmap"
        if heat:
            raw = st["quantity"] == "raw"
            what = (("change of the raw detector signal" if raw else "absorbance change (Δ<i>A</i>)")
                    + " relative to the first spectrum shown") if st["diff"] else \
                ("raw detector signal" if raw else "absorbance")
            title = f"Color map of the {what} during {method}"
        h = f"{title} of <b>{html.escape(name)}</b>"
        if st.get("cap_solvent"):
            h += " in " + chem_html(st["cap_solvent"])
        h += "."
        sel = self.selection(len(sp)) if sp else []
        off, lab = self.e_offset()
        if heat and sel:
            label = ("the applied potential" if E is not None else
                     "the time since the first spectrum shown" if all(sp[i]["time"] is not None for i in sel) else
                     "the spectrum number")
            h += f" Spectra are arranged from bottom to top in the order of acquisition and labeled with {label}."
        if st["mode"] == "spectra" and st["highlight"] and not st["gradient"]:
            # nur Farben, die im Bild vorkommen: Zwischenspektren nur, wenn sie hervorgehoben sind
            mids = self.mid_indices(sel, None if E is None else E - off, with_pos=True) if sel else []
            names = [x.strip() for x in st.get("cap_mid", "").split(";")]
            # ein einziges Spektrum ist zugleich Ende (rot) – Blau kommt dann nicht vor
            # eigene Farbe der Stilkarte: kein Farbwort (nie einen Namen aus dem Hexwert raten)
            own = lambda k, d: TABS.role_color(st, k, d).lower() != d.lower()         # noqa: E731
            items = [(st.get("cap_start", ""), "" if own("col_start", START_COLOR) else "blue")] if len(sel) > 1 else []
            items += [(names[p] if p < len(names) else "", MID_COLORS[k][1]) for k, (_, p) in enumerate(mids)]
            items.append((st.get("cap_end", ""), "" if own("col_end", END_COLOR) else "red"))
            cols = [f"<b>{chem_html(t)}</b>" + (f" ({c})" if c else "") for t, c in items if t]
            if cols:
                h += " Color coding: " + ", ".join(cols) + "."
        if sp and E is not None:
            i0, i1 = sel[0], sel[-1]
            ref = ("Fc<sup>0/+</sup>" if str(lab) == "Fc$^{0/+}$" else chem_html(str(lab)))   # wie die Achse
            fe = lambda v: TABS.core.fmt_num(v, 2)                                           # noqa: E731  wie bisher, nie „−0.00“
            h += (f" Starting potential (vs. {ref}): {fe(E[i0] - off)} V; End potential (vs. {ref}): "
                  f"{fe(E[i1] - off)} V.")
            own = st["e_shift"] if not st["ref_from_cv"] else off if self.main.cv_tab.st["ref_mode"] == "manual" else 0.0
            if own:
                s = SAID.entered_shift_caption([own], st["electrode"] if not st["ref_from_cv"] else self.main.cv_tab.st["ref_electrode"])
                h += " " + s[0].upper() + s[1:] + "."
            if sp[0].get("merged"):
                h += " " + self.map_sentence()
        return h

    def kpis(self):
        txt = self.lbl_range.text().strip() if hasattr(self, "lbl_range") else ""
        return [(txt, "")] if txt else []

    @TBL.marks
    def methods_text(self):
        """SI-Text: Zuordnung der Potentiale, Basislinie, Differenzspektren (nur benutzte Schritte) und, wenn gefittet,
        der scheinbare Nernst-Fit. Ausdrücklich „apparent“: Im kontinuierlichen
        Scan hinkt die Dünnschichtzelle nach, E½ und n weichen vom CV ab; CV-Werte haben Vorrang."""
        fits = getattr(self, "fits", [])
        st = self.st
        source = self.map_sentence() if self.is_merged_series() else ""
        clock = ("Each spectrum was assigned the potential at its acquisition time, interpolated from the "
                 "time-resolved potentiostat record" + (f" (time offset {st['offset_s']:g} s)" if st["offset_s"] else "")
                 + ".")
        sp = []
        if source or getattr(self, "_e_used", False):
            try:
                sp, _e = self.series()
            except Exception:                              # unlesbare Datei: meldet das Zeichnen selbst
                sp = []
        n_out = self.n_beyond(self.selection(len(sp))) if sp else 0
        if n_out and not source:
            clock += (f" {n_out} of the spectra shown {'was' if n_out == 1 else 'were'} recorded before or after the potential record "
                      "and assigned its first or last potential.")
        source, clock = (x and f"{x} {self.shift_sentence()}" for x in (source, clock))
        q = "raw signal" if st["quantity"] == "raw" else "absorbance"
        steps = ((f"Each spectrum was corrected by subtracting its mean {q} between 780 and 820 nm. "
                  if getattr(self, "_bl_applied", False) else "")
                 + ("Difference spectra were obtained by subtracting the first spectrum shown. " if st["diff"] else ""))
        heat = getattr(self, "_heat", None) if st["mode"] == "heatmap" else None
        if heat:                                           # Heatmap: nur Schritte, die das Bild wirklich benutzt
            return " ".join(x for x in (
                (source or clock) if heat["kind"] == "E" else "", steps.strip(),
                f"For the color map, each spectrum was linearly interpolated onto an evenly spaced grid of {heat['m']} "
                f"wavelengths between {heat['x0']:g} and {heat['x1']:g} nm.") if x)
        if not fits:
            if not getattr(self, "_drawn", False):
                return source
            return " ".join(x for x in (source or (clock if self._e_used else ""), steps.strip()) if x)
        ref = str(self.ref_label or st["electrode"]).replace("Fc$^{0/+}$", "Fc0/+")
        m = [source or clock,
             steps
             + "Absorbance–potential traces at the indicated wavelengths were fitted with a Nernst-type sigmoid, "
             "`A`(`E`) = A_red + (A_ox − A_red)/[1 + exp(−`n``F`(`E` − E1/2)/`R``T`)] (`T` = 298.15 K); E1/2 and `n` were obtained by a "
             "grid search (E1/2 in 2 mV steps, `n` = 0.30–3.00 in steps of 0.05) with A_red and A_ox determined by "
             "linear least squares at each grid point.",
             "As the potential was swept continuously in a thin-layer cell, the electrolysis lags behind the "
             "applied potential; E1/2 and `n` are therefore apparent values (E1/2,app, n_app), and the half-wave "
             "potentials from cyclic voltammetry are considered more reliable."]
        res = [f"λ = {lam:g} nm: E1/2,app = {CV._fmt_e(f['e12'], 3)} V vs. {ref}, n_app = {f['n']:.2f}, "
               f"`R`² = {TABS.core.r2_text(f['r2'])}" for lam, f in fits]
        return " ".join(m) + "\n\n" + "; ".join(res) + "."

    def hover_text(self, x, val, name):
        if self.st["mode"] == "trace":
            at = f"E = {x:.3f} V" if self._x_is_E else f"{T('sec_index')} {x:.0f}"
            return f"{at}    {self._hover_q()} = {val:.4f}    {name}" if val is not None else at
        return f"λ = {x:.1f} nm    {self._hover_q()} = {val:.4f}    {name}" if val is not None else super().hover_text(x, val, name)

    def _hover_q(self):
        return ("Δ" if self.st["diff"] else "") + ("I" if self.st["quantity"] == "raw" else "A")

    def hover_note(self, c, i):
        st, s = self.st, c.get("file")
        if c.get("fitted"):
            return ""
        how = [T(k) for k, on in (("cp_h_base", getattr(self, "_bl_applied", False)), ("cp_h_diff", st["diff"])) if on]
        if s is None:                                         # Verlauf: Wert bei einer Wellenlänge
            lam, sp = (c.get("label") or "").removesuffix(" nm"), self.series()[0]
            if sp and lam and not np.isclose(np.asarray(sp[0]["lam"], float), float(lam)).any():
                how.append(T("cp_h_lam", lam=lam))
            return ", ".join(how)
        same = len(s["lam"]) == len(c["x"]) and np.isclose(s["lam"][i], c["x"][i])
        if not same:
            how.append(T("cp_h_grid"))
        return T("cp_raw", q="I" if st["quantity"] == "raw" else "A", v=f"{float(s['A'][i]):.4f}", how=", ".join(how)) if how and same else ", ".join(how)
