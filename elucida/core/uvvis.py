#!/usr/bin/env python3
"""
elucida/core/uvvis.py - Kern der UV-Vis-Auswertung (Lambert-Beer an Verdünnungsreihen).

Wird von der GUI (elucida/app/main_window.py) genutzt, läuft aber auch allein:
  python -m elucida.core.uvvis config.yaml            # rendern + auswerten
  python -m elucida.core.uvvis messung.csv            # Cary-CSV mit Standardeinstellungen
  python -m elucida.core.uvvis config.yaml -i         # Layout mit der Maus anpassen ('w' = speichern)
  python -m elucida.core.uvvis --demo ORDNER          # Beispieldaten erzeugen
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import csv
import functools
import math
import os
import re
import sys
import traceback
from pathlib import Path

import matplotlib
import matplotlib.patches
import matplotlib.transforms
import numpy as np
import yaml

from elucida.core import yamlio as YAMLIO
from PIL import Image

from elucida.core import energy_draw  # noqa: E402
from elucida.core import images as IMG  # noqa: E402
from elucida.core import mathcache, progress  # noqa: E402
from elucida.core import pngthread as PNGT  # noqa: E402
from elucida.app.i18n import T, T_en  # noqa: E402

LOG = print          # GUI ersetzt das durch ihr Protokollfenster


def log(msg=""):
    LOG(msg)

# ----------------------------------------------------------------------------
# Defaults
# ----------------------------------------------------------------------------
DEFAULTS = {
    "output": "uvvis.pdf",
    "extra_formats": ["png"],
    "dpi": 600,
    "figsize_in": [8.0, 6.0],
    "size_cm": None,                         # z. B. [16, 10.5]: exakte Exportgröße, Schrift skaliert
    "scale": 1.0,                            # wird aus size_cm berechnet
    "axes_rect": [0.12, 0.13, 0.85, 0.84],   # Position der Hauptachse in Figurkoordinaten
    "font": ["Arial", "Helvetica", "Liberation Sans", "DejaVu Sans"],
    "symbol_font": ["Times New Roman", "Liberation Serif", "Nimbus Roman", "DejaVu Serif"],
    "greek_symbol_font": True,               # griechische Buchstaben (λ, ε) in der Symbolschrift
    "structure_frame": False,                # Rechteck um die Strukturformel
    "font_size": 16,
    "path_length_cm": 1.0,
    "conc_unit": "mM",                       # mM | uM | M | mg/mL
    "molar_mass_g_mol": None,                # nötig für ε bei mg/mL
    "cary_file": None,                       # Cary-Mehrprobenexport: Proben/Konz. aus Kopfzeile
    "groups": {},                            # Overrides je Probenserie (Präfix vor der Konz.)
    "select": None,                          # nur diese Serien rendern
    "baseline_nm": "auto",                   # auto | [a, b] | null
    "baseline_mode": "series",               # series: konz.-proportionalen Anteil behalten | simple | window (voller Mittelwert)
    "baseline_width_nm": 20,
    "baseline_search_nm": [300, None],       # wo das Basislinienfenster gesucht wird
    "avg_window_nm": 0.0,                    # A(λ) als Mittel über ±Fenster statt Interpolation
    "snap_window_nm": 0.0,                   # λ auf lokales Maximum ±Fenster schieben
    "max_abs_fit": 1.0,                      # Punkte mit A > Wert nicht fitten (Linearitäts-Cutoff)
    "fit_intercept": True,
    "min_fit_points": 3,                     # weniger Punkte -> kein ε
    "min_r2": 0.98,                          # schlechtere Fits: in CSV, aber nicht im Bild
    "wavelengths_nm": "auto",                # Liste oder auto (Peaksuche)
    "peak_range_nm": [230, None],            # Bereich der automatischen Peaksuche
    "peak_min_prominence": 0.05,             # relativ zur Peakhöhe
    "bands_add_auto": False,                 # Liste in wavelengths_nm zusätzlich zur Automatik
    "find_shoulders": False,                 # Schultern automatisch suchen
    "band_cutoff": {},                       # {λ (gerundet): Cutoff A} pro Bande
    "band_hidden": [],                       # λ (gerundet), die nicht im Bild erscheinen
    "xlim": None,
    "ylim": None,                            # default: [0, max_abs_fit]
    "xlabel": "wavelength [nm]",
    "ylabel": "absorbance [arb. u.]",
    "frame": False,                          # Rahmen oben/rechts
    "tick_direction": "out",
    "line_color": "black",
    "line_width": 1.0,
    "spectra": [],
    "r2_mode": "legend",                     # legend | label | off
    "labels": {
        "show": True,
        "show_error": False,
        "eps_digits": "auto",                # auto = nach Unsicherheit runden, oder int = sign. Stellen
        "eps_unit": r"cm$^{-1}$ M$^{-1}$",
        "mark_shoulders": False,             # „(sh)“ an Schultern in der Abbildung
        "index": False,                      # λ₁/ε₁, λ₂/ε₂ … (aufsteigend nach λ, nur Banden im Bild)
        "font_size": 15,
        "color": "#000000",
        "bold": False,
        "italic": False,
        "pos": {},                           # optional fest: {336: [x, y]} in Achsenbruchteilen
    },
    "inset": {
        "show": True,
        "size": [0.36, 0.34],                # Breite/Höhe der Inset-Achse (Achsenbruchteile)
        "pos": "auto",
        "prefer": "top-right",
        "table": True,
        "font_size": 9,
        "table_font_size": 6.5,
        "show_excluded": False,
        "xlabel": None,                      # default: "c [<conc_unit>]"
        "ylabel": r"A/d [cm$^{-1}$]",
        "colors": ["#000000", "#e8231b", "#1764e8", "#1f9e4a", "#a35ce0", "#e08a00", "#00a0b0"],
    },
    "images": [],
    "layout_file": None,                     # default: <config>_layout.yaml
}

_UNIT_TEXT = {"uM": "µM", "mg/mL": "mg mL⁻¹"}


R2_DIGITS = 2                    # Nachkommastellen von R² in Tabelle, Bild und SI-Texten (ε-Tab → Erweitert, je Verbindung)


def sci_text(v, digits=3):
    """1.23e-04 -> „1.23 × 10^-4“ (Ergebniszeilen und Methodentexte; die Anzeige setzt den Exponenten hoch)."""
    mant, ex = f"{v:.{digits - 1}e}".split("e")
    return f"{mant} × 10^{int(ex)}"


def fmt_num(v, dec=0, sign=False):
    """Feste Stellenzahl (Python rundet halb-gerade), echtes Minus, nie „−0.00“; sign: „+“ vor positiven Werten
    (null ohne Vorzeichen). Gemeinsam für Werte, die nahe null liegen können (E½, ppm, HOMA, NICS)."""
    s = f"{float(v):.{dec}f}"
    if float(s) == 0:
        return s.lstrip("-")
    return ("+" + s if sign and not s.startswith("-") else s).replace("-", "−")


def r2_text(r2):
    """R² mit der gewählten Stellenzahl – überall dieselbe Zahl (Tabelle, Bild, SI-Text, Methodentext)."""
    return f"{r2:.{R2_DIGITS}f}"


def unit_text(u):
    """Konzentrationseinheit für die Anzeige (Bild, Listen): µM, mg mL⁻¹ – die Schlüssel („uM“, „mg/mL“) bleiben."""
    return _UNIT_TEXT.get(u, u)


def math_units(text):
    """Einheiten in Bildbeschriftungen mit negativem Exponenten als Mathtext: „50 mV/s“ -> „50 mV s⁻¹“ (als Mathtext,
    die Schrift Arial hat kein hochgestelltes Minus). Der gespeicherte Name bleibt, wie er eingegeben wurde."""
    text = re.sub(r"\b(mV|V|mg|g|mA|µA)/(s|mL|L|mol)\b", r"\1 \2$^{-1}$", str(text))
    text = re.sub(r"(?<= )(s|mL|L|mol|cm)-(\d)\b", r"\1$^{-\2}$", text)             # „50 mV s-1“ wie in der SI
    return text.replace("⁻¹", "$^{-1}$").replace("⁻²", "$^{-2}$")


def si_units(text):
    """Einheiten wie in der SI der Gruppe: „mV/s“ -> „mV s-1“ (Word stellt „-1“ hoch). Für Namen in SI-Texten."""
    return re.sub(r"\b(mV|V|mg|g|mA|µA)/(s|mL|L|mol)\b", r"\1 \2-1", str(text))


def unit_html(text):
    """Name mit Einheit für die Anzeige: „50 mV/s“ und „50 mV s-1“ -> 50 mV s⁻¹ (HTML, hochgestellt)."""
    import html as _html
    h = _html.escape(si_units(text), quote=False)
    return re.sub(r"(?<= )(s|mL|L|mol|cm)-(\d)\b", r"\1<sup>−\2</sup>", h)


def unit_math(u, inverse=False):
    """Konzentrationseinheit für die Abbildung (Mathtext): mg mL⁻¹ statt mg/mL (Nutzerwunsch 2026-11-11, Einheiten mit
    negativem Exponenten wie cm⁻¹ M⁻¹); inverse: Kehrwert für die Steigung (mg⁻¹ mL)."""
    if u == "mg/mL":
        return r"mg$^{-1}$ mL" if inverse else r"mg mL$^{-1}$"
    u = unit_text(u)                                       # „uM“ ist nur der Schlüssel: im Bild µM
    return u + "$^{-1}$" if inverse else u


CONC_TO_M = {"mM": 1e-3, "uM": 1e-6, "µM": 1e-6, "M": 1.0, "mg/mL": None}


def conc_factor(cfg):
    """Faktor Konzentrationseinheit -> mol/L. None = keine Molmasse (spezifischer Koeff.)."""
    if cfg["conc_unit"] == "mg/mL":
        mw = cfg.get("molar_mass_g_mol")
        return (1.0 / float(mw)) if mw else None
    return CONC_TO_M[cfg["conc_unit"]]


def axis_floor(spectra, xlim):
    """Untere Achsengrenze ohne Basislinie: 0 oder knapp unter den Kurven. 5. Perzentil: Rauschen im fernen UV zählt nicht."""
    low = min(np.percentile(s["y"][(s["x"] >= xlim[0]) & (s["x"] <= xlim[1])], 5) for s in spectra)
    return min(0.0, math.floor(low * 120) / 100)


def clip_polyline(x, y, xlim, ylim):
    """Linienzug auf das Rechteck xlim×ylim beschneiden: Schnittpunkte mit dem Rand
    einfügen, Teile außerhalb durch NaN-Lücken ersetzen. Nur in der Messung benachbarte Punkte werden verbunden: fehlen
    dazwischen welche (außerhalb von xlim), bleibt eine Lücke – im CV sonst eine Linie zwischen Hin- und Rücklauf."""
    x0, x1 = sorted(xlim)
    y0, y1 = sorted(ylim)
    x, y = np.asarray(x, float), np.asarray(y, float)
    idx = np.flatnonzero((x >= x0) & (x <= x1))
    runs = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
    if len(runs) > 1:
        out_x, out_y = [], []
        for k, r in enumerate(runs):
            if k:
                out_x.append([x[r[0]]])
                out_y.append([np.nan])
            cx, cy = _clip_run(x[r], y[r], y0, y1)
            out_x.append(cx)
            out_y.append(cy)
        return np.concatenate(out_x), np.concatenate(out_y)
    return (x[idx], y[idx]) if len(idx) < 2 else _clip_run(x[idx], y[idx], y0, y1)


def _clip_run(x, y, y0, y1):
    """Zusammenhängende Punkte an den y-Grenzen kappen (`clip_polyline`)."""
    out_x, out_y = [x[0]], [y[0] if y0 <= y[0] <= y1 else np.nan]
    for i in range(1, len(x)):
        xa, ya, xb, yb = x[i - 1], y[i - 1], x[i], y[i]
        for lim in (y0, y1):                       # Grenzübergänge zwischen a und b
            if (ya - lim) * (yb - lim) < 0:
                t = (lim - ya) / (yb - ya)
                xc = xa + t * (xb - xa)
                entering = (y0 <= yb <= y1)
                if entering:
                    out_x += [xc, xc]
                    out_y += [np.nan, lim]
                else:
                    out_x += [xc, xc]
                    out_y += [lim, np.nan]
        out_x.append(xb)
        out_y.append(yb if y0 <= yb <= y1 else np.nan)
    return np.array(out_x), np.array(out_y)


def safe_name(name):
    """Datei-/Ordnername ohne problematische Zeichen."""
    return re.sub(r'[\\/:*?"<>|]+', "_", str(name)).strip() or "serie"


def apply_export_size(cfg, w_cm, h_cm, scale=None):
    """Figur exakt w×h cm groß machen; Schrift, Linien und Abstände mitskalieren (scale: fester Faktor, Felder einer
    Zusammenstellung haben alle denselben).
    Referenz ist das Standardformat 8×6 Zoll (20.3×15.2 cm)."""
    w_in, h_in = w_cm / 2.54, h_cm / 2.54
    s = scale or min(w_in / 8.0, h_in / 6.0)
    cfg["size_cm"] = [w_cm, h_cm]
    cfg["figsize_in"] = [w_in, h_in]
    cfg["scale"] = s
    cfg["font_size"] = DEFAULTS["font_size"] * s
    cfg["line_width"] = max(0.6, DEFAULTS["line_width"] * s)
    cfg["labels"]["font_size"] = DEFAULTS["labels"]["font_size"] * s
    cfg["inset"]["font_size"] = max(5.5, DEFAULTS["inset"]["font_size"] * s)
    cfg["inset"]["table_font_size"] = max(5.0, DEFAULTS["inset"]["table_font_size"] * s)
    return cfg


# Textformat aus der GUI (Menü Format): gilt für alle Tabs, wird im Projekt gespeichert
TEXT_DEFAULTS = {"font": "Arial", "symbol_font": "Times New Roman", "greek": True, "label_pt": 0.0,
                 "bold": False, "italic": False, "color": "#000000", "struct_frame": False,
                 "axes_frame": True,                     # geschlossener Rahmen wie die Origin-Abbildungen der SI
                 "line_w": 1.0, "axis_w": 0.0}           # Stilkarte (R8): Kurven × Faktor, Achsenlinien in pt (0 = wie gezeichnet)


# Schriftgrößen der Achsen (Nutzerwunsch 2026-11-27): Achsentitel, Achsenzahlen, Legende in pt; fehlt oder 0 = auto
# (aus der Exportgröße wie bisher, Bild pixelgleich). Bewusst nicht in TEXT_DEFAULTS: nur gespeichert, wenn gesetzt
SIZE_KEYS = ("axis_pt", "tick_pt", "legend_pt")
# auto = Vielfaches von font_size (Nutzerwunsch 2026-12-23: Achsen kleiner, vorher 1.3 und 1.0)
AUTO_SIZE = {"axis_pt": 1.0, "tick_pt": 0.875, "legend_pt": 0.8}


def auto_size(cfg, key):
    return cfg.get(key) or cfg["font_size"] * AUTO_SIZE[key]


def axis_title_size(cfg):
    return auto_size(cfg, "axis_pt")


def legend_size(cfg):
    return auto_size(cfg, "legend_pt")


def tick_size(cfg):
    return auto_size(cfg, "tick_pt")


def inset_sizes(cfg):
    """Schrift des Insets in pt -> (Achsentitel, Zahlen, Legende, Tabelle, Wachstum). Eine eigene Größe (Titel, Zahlen, Legende)
    wirkt im selben Verhältnis wie im Hauptbild; automatisch bleibt alles beim bisherigen (Faktor genau 1)."""
    fs, i = cfg["font_size"], cfg["inset"]
    if i.get("sizes"):                                       # Bildstil der SI: Endwerte in seinen Grenzen (`presets.fit_cfg`)
        return tuple(i["sizes"])
    t, n, leg = (cfg[k] / (fs * AUTO_SIZE[k]) if cfg.get(k) else 1.0 for k in SIZE_KEYS)
    own = any(cfg.get(k) for k in SIZE_KEYS)
    return (i["font_size"] * t, i["font_size"] * 0.9 * n, i["font_size"] * 0.8 * leg, i["table_font_size"] * n,
            max(1.0, t, n, leg) if own else None)


def set_tick_size(cfg, *axes):
    """Eigene Größe der Achsenzahlen; auto fasst nichts an (`setup_fonts` setzt sie in rcParams)."""
    if cfg.get("tick_pt"):
        for a in axes:
            a.tick_params(which="both", labelsize=cfg["tick_pt"])


def apply_text_format(cfg, tf):
    """Textformat übernehmen. Nach apply_export_size aufrufen (setzt die Labelgröße sonst zurück)."""
    tf = dict(TEXT_DEFAULTS, **(tf or {}))
    cfg["font"] = list(dict.fromkeys([tf["font"]] + DEFAULTS["font"]))
    cfg["symbol_font"] = list(dict.fromkeys([tf["symbol_font"]] + DEFAULTS["symbol_font"]))
    cfg["greek_symbol_font"] = bool(tf["greek"])
    cfg["structure_frame"] = bool(tf["struct_frame"])
    cfg["frame"] = bool(tf["axes_frame"])
    lc = cfg["labels"]
    lc.update(bold=bool(tf["bold"]), italic=bool(tf["italic"]), color=tf["color"] or "#000000")
    if tf["label_pt"] and tf["label_pt"] > 0:
        lc["font_size"] = float(tf["label_pt"])
    for k in SIZE_KEYS:
        if (tf.get(k) or 0) > 0:
            cfg[k] = float(tf[k])
    return cfg


_GREEK = re.compile("[Α-Ωα-ωϑϕϵ]")
_GREEK_SET = re.compile(r"\\mathcal\{[^{}]*\}|" + _GREEK.pattern)      # ausdrücklich steil gesetzt (δ im NMR) bleibt so
_TEX_GREEK = {"alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "Delta": "Δ", "epsilon": "ϵ",
              "varepsilon": "ε", "eta": "η", "theta": "θ", "lambda": "λ", "mu": "μ", "nu": "ν", "pi": "π",
              "sigma": "σ", "tau": "τ", "phi": "φ", "chi": "χ", "omega": "ω", "Omega": "Ω"}
_TEX_GREEK_RE = re.compile(r"\\(" + "|".join(sorted(_TEX_GREEK, key=len, reverse=True)) + r")(?![A-Za-z])")
_FONT_CMDS = ("mathrm", "mathit", "mathbf", "mathbfit", "mathsf", "mathcal", "mathtt")


def _wrap_math(p, cmd):
    """Mathtext-Inhalt fett/kursiv setzen: jeder Zeichenlauf -> {\\cmd{…}}, Befehle bleiben."""
    out, buf, i = [], [], 0

    def flush():
        if buf:
            out.append("{\\%s{%s}}" % (cmd, "".join(buf)))
            buf.clear()
    while i < len(p):
        c = p[i]
        if c == "\\":
            flush()
            m = re.match(r"\\([A-Za-z]+)", p[i:])
            if not m:
                out.append(p[i:i + 2])
                i += 2
                continue
            name = m.group(1)
            i += len(m.group(0))
            if name in _FONT_CMDS and i < len(p) and p[i] == "{":
                depth, j = 0, i
                while j < len(p):
                    depth += {"{": 1, "}": -1}.get(p[j], 0)
                    if depth == 0:
                        break
                    j += 1
                arg = p[i + 1:j]
                i = j + 1
                # Symbolschrift (sf/cal) behält ihre Schrift, normale Schriftbefehle bekommen den Stil
                out.append("{\\%s{%s}}" % (cmd, arg) if name in ("mathrm", "mathit", "mathbf")
                           else "\\%s{%s}" % (name, arg))
            else:
                out.append("\\" + name)
        elif c in "{}^_ ":
            flush()
            out.append(c)
            i += 1
        else:
            buf.append(c)
            i += 1
    flush()
    return "".join(out)


# Formelzeichen in Bildtexten wie im Satz (Nutzerwunsch 2026-11-11 „überall“): Größen kursiv, Einheiten, Zahlen und
# beschreibende Indizes steil. Griechische Größen (nicht μ als Vorsatz, nicht Δ/Ω/Σ, nicht σ/π als Orbitalnamen):
_GREEK_QTY = "λεϵνδτφϕΦθϑχρ"
_SYM_SUB = re.compile(r"(?<![A-Za-z\\{}])([A-Za-z])((?:\$\^\{[^}$]*\}\$)?)\$_\{?([a-z][a-z,]*|1/2)\}?\$")   # E$_{pa}$, i$_p$
_SYM_IDX = re.compile(r"(?<![A-Za-z\\{}])([A-Za-z])(?=\$_\{\d+\}\$ = )")                                # a$_{1}$ = …
_SYM_POW = re.compile(r"(?<![A-Za-z\\{}])([viR])(?=\$\^\{?(?:1/2|2)\}?\$)")                             # v$^{1/2}$, R$^2$
_SYM_PLAIN = [(re.compile(r"\b(A)/d\b"), "$\\IT{A}$/$\\IT{d}$"),                                              # A/d zuerst
              (re.compile(r"(?<![A-Za-zäöüÄÖÜß\\{}$])([EMTJnjcdgvBVmhItiaAfkUDQ])(?= \[)"), "$\\IT{G1}$"),   # E [V]
              (re.compile(r"(?<![A-Za-zäöüÄÖÜß\\{}$])([EMTJnjcdgvBSDaA])(?= = )"), "$\\IT{G1}$"),          # a = …
              (re.compile(r"Δ([EGHAB])\b"), "Δ$\\IT{G1}$"),
              (re.compile(r"(?<=[a-z] )(f)$"), "$\\IT{f}$"), (re.compile(r"(?<=\()(v)(?= / )"), "$\\IT{v}$")]


# hochgestellte Zeichen als Text („mV s⁻¹“): Arial kennt ⁻, ⁺, ⁰ und ⁴–⁹ nicht und zeigte Kästchen -> Mathtext
_SUP_RUN = re.compile("[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]*[⁰⁴⁵⁶⁷⁸⁹⁺⁻][⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻]*")
_SUP_TO = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")


def sup_math(s):
    """„s⁻¹“ -> „s$^{-1}$“ (nur außerhalb von Mathtext)."""
    if not s or not isinstance(s, str) or not _SUP_RUN.search(s):
        return s
    parts = _DOLLAR.split(s)
    if len(parts) % 2 == 0:
        return s
    parts[::2] = [_SUP_RUN.sub(lambda m: "$^{%s}$" % m.group().translate(_SUP_TO), q) for q in parts[::2]]
    return "$".join(parts)


_DOLLAR = re.compile(r"(?<!\\)\$")                 # \$ = wörtliches $ (Editor), kein Formelrand
_DOLLARS = re.compile(r"(?<!\\)\$\$")


def math_symbols(s, it="mathit", rm="mathrm"):
    """Bildtext -> Mathtext mit kursiven Größen: „E [V]“, „ΔE“, „A/d“, „i$_p$“ (Index steil), „v$^{1/2}$“. Der
    gespeicherte Text bleibt, wie er eingegeben wurde; chemische Formeln (Index nur aus Ziffern) bleiben steil."""
    if not s or not isinstance(s, str):
        return s
    s = sup_math(s)
    s = _SYM_SUB.sub(lambda m: "$\\%s{%s}$%s$_{\\%s{%s}}$" % (it, m.group(1), m.group(2), rm, m.group(3)), s)
    s = _SYM_IDX.sub(lambda m: "$\\%s{%s}$" % (it, m.group(1)), s)
    s = _SYM_POW.sub(lambda m: "$\\%s{%s}$" % (it, m.group(1)), s)
    parts = _DOLLAR.split(s)
    if len(parts) % 2 == 0:                    # unpaariges $: lieber nichts anfassen
        return s
    for i in range(0, len(parts), 2):
        for pat, rep in _SYM_PLAIN:
            parts[i] = pat.sub(lambda m, rep=rep: rep.replace("IT", it).replace("G1", m.group(1)), parts[i])
    return _DOLLARS.sub("", "$".join(parts))


def label_text_ok(s):
    """Eigener Text eines Labels: Mathtext zwischen $…$ muss sich setzen lassen (sonst bräche die Abbildung samt Export)."""
    from matplotlib import cbook
    from matplotlib.mathtext import MathTextParser
    try:                                       # zeilenweise wie matplotlib beim Zeichnen
        for line in s.splitlines():
            if cbook.is_math_text(line):
                MathTextParser("path").parse(line)
        return True
    except Exception:
        return False


def fmt_text(s, cfg, label=False):
    """Bildtext setzen: Größen kursiv (`math_symbols`), griechische Buchstaben in der Symbolschrift (Größen kursiv:
    Labels \\mathsf im Labelstil, sonst \\mathtt; übrige steil \\mathcal – alle in setup_fonts belegt). Für Labels
    Mathtext zusätzlich fett/kursiv."""
    if not s or not isinstance(s, str):
        return s
    greek = cfg.get("greek_symbol_font", True)
    lc = cfg.get("labels") or {}
    it = "mathbfit" if (label and lc.get("bold")) else "mathit"
    s = math_symbols(s, it)
    if not greek:                              # ohne Symbolschrift: griechische Größen kursiv in der Textschrift
        parts = _DOLLAR.split(s)
        if len(parts) % 2:
            parts[::2] = [re.sub("[%s]" % _GREEK_QTY, lambda m: "$\\%s{%s}$" % (it, m.group()), q) for q in parts[::2]]
            s = _DOLLARS.sub("", "$".join(parts))
    wrap = {(True, False): "mathbf", (False, True): "mathit", (True, True): "mathbfit"}.get(
        (bool(lc.get("bold")), bool(lc.get("italic")))) if label else None
    if not (greek or wrap):
        return s
    parts = _DOLLAR.split(s)
    if len(parts) % 2 == 0:                    # unpaariges $: lieber nichts anfassen
        return s
    slot = "mathsf" if label else "mathtt"

    def sym(ch):
        return "\\%s{%s}" % (slot if ch in _GREEK_QTY else "mathcal", ch)
    out = []
    for i, p in enumerate(parts):
        if i % 2 == 0:
            out.append(_GREEK.sub(lambda m: "$" + sym(m.group()) + "$", p) if greek else p)
        else:
            if greek:
                p = _GREEK_SET.sub(lambda m: m.group() if m.group()[0] == "\\" else sym(m.group()), p)   # zuerst Unicode, sonst doppelt
                p = _TEX_GREEK_RE.sub(lambda m: sym(_TEX_GREEK[m.group(1)]), p)
            out.append("$" + (_wrap_math(p, wrap) if wrap else p) + "$")
    return _DOLLARS.sub("", "".join(out))      # λ$_{em}$ -> ein Mathe-Block: Index sitzt richtig


def label_kw(cfg):
    lc = cfg["labels"]
    return dict(fontsize=lc["font_size"], color=lc.get("color") or "black",
                fontweight="bold" if lc.get("bold") else "normal",
                fontstyle="italic" if lc.get("italic") else "normal")


def eps_max_decimals(cfg):
    """ε in M⁻¹ cm⁻¹ immer ganzzahlig (Wert und Fehler); spezifisches a (L g⁻¹ cm⁻¹) nach Unsicherheit gerundet."""
    return 0 if conc_factor(cfg) else None


def coeff_symbol_unit(cfg):
    if conc_factor(cfg) is None:
        return "a", r"L g$^{-1}$ cm$^{-1}$"
    return "ε", cfg["labels"]["eps_unit"]


def deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


# ----------------------------------------------------------------------------
# Daten einlesen (CSV/TXT, Komma- oder Punkt-Dezimal, Header/Metadaten egal)
# ----------------------------------------------------------------------------
_MODES = [("\t", False), ("\t", True), (";", True), (";", False),
          (",", False), (None, False), (None, True), (",", True)]   # (",", True): Felder mit Dezimalkomma in „"“


def _parse_line(s, delim, dec_comma):
    if delim == "," and '"' in s:                       # „"400,0","0,05"“: das Komma im Feld trennt nicht
        parts = next(csv.reader([s]), [])
        if dec_comma and any("," in p for p in parts) and any("." in p for p in parts):
            return None                                  # „"1,234.5"“, „"400,0","0.05"“: Tausender oder dezimal? nicht raten
    else:
        parts = s.split(delim) if delim else s.split()
    vals = []
    for p in parts:
        p = p.strip().strip('"').strip("'")
        if p == "":
            vals.append(np.nan)
            continue
        if dec_comma:
            p = p.replace(",", ".")
        try:
            vals.append(float(p))
        except ValueError:
            return None
    return vals


def _read_text(path):
    """UTF-8, sonst Windows-ANSI (cp1252, z. B. µ = 0xB5 in Probennamen)."""
    raw = Path(path).read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


_COMMA_NUM = re.compile(r"\s*[-+]?\d[\d.]*(,[\d.]+)*(?:[eE][-+]?\d+)?\s*")


def _comma_line(s):
    """Zeile nur aus Zahlen (mindestens zwei), davon eine in Anführungszeichen mit Komma?"""
    if '"' not in s:
        return False
    f = [p for p in next(csv.reader([s]), []) if p.strip()]
    return len(f) >= 2 and any("," in p for p in f) and all(_COMMA_NUM.fullmatch(p) for p in f)


def read_table(path, info=None):
    """Zahlenzeilen einer Textdatei als Array. info (dict): bekommt „quoted_comma“ (Komma-CSV mit Dezimalkomma in
    Anführungszeichen, die bis 1.5.1 als A = 0 gelesen wurde)."""
    lines = _read_text(path).splitlines()
    best, mode = [], None
    for delim, dc in _MODES:
        rows = []
        for line in lines:
            s = line.strip()
            if not s:
                continue
            v = _parse_line(s, delim, dc)
            if v is not None and np.isfinite(v).sum() >= 2:
                rows.append(v)
        if len(rows) > len(best):
            best, mode = rows, (delim, dc)
    if mode is None or mode[0] == ",":
        for line in lines[1:]:                           # nie nur einen Teil der Punkte lesen
            if _comma_line(line) and _parse_line(line.strip(), ",", True) is None:
                raise ValueError(T("csv_comma_mixed", name=Path(path).name, line=line.strip()[:40]))
    if info is not None:
        info["quoted_comma"] = mode == (",", True)
    if not best:
        raise ValueError(f"Keine numerischen Daten in {path} gefunden")
    width = max(len(r) for r in best)
    arr = np.full((len(best), width), np.nan)
    for i, r in enumerate(best):
        arr[i, :len(r)] = r
    return arr


def load_spectrum(entry, base_dir):
    path = Path(entry["file"])
    if not path.is_absolute():
        path = base_dir / path
    arr = read_table(path)
    xc, yc = entry.get("columns", [0, 1])
    return _clean_xy(arr[:, xc], arr[:, yc])


_CONC_RE = re.compile(r"((?:\d+[p.,]\d+|\.?\d+)(?:e[-+]?\d+)?)\s*(mg_?/?ml|mm|um|µm)(?![a-z])", re.I)
_UNIT_MAP = {"mgml": "mg/mL", "mg/ml": "mg/mL", "mg_ml": "mg/mL", "mm": "mM", "um": "uM", "µm": "uM",
             "\u03bcm": "uM"}                     # µ (U+00B5) und griechisches μ (U+03BC)


_PATH_WORD = r"(?:cell|cuvette|cuvet|k(?:ü|ue)vette|path(?:[\W_]*length)?|schichtdicke)"
_PATH_BEFORE = re.compile(_PATH_WORD + r"[\W_]*$", re.I)
_PATH_AFTER = re.compile(r"[\W_]*" + _PATH_WORD + r"(?![a-zäöüß])", re.I)


def parse_sample_name(name):
    """Probenname -> (Serie, Konzentration, Einheit) oder None (nichts oder nicht eindeutig: der Nutzer trägt ein).
    „1mm“ neben „cell“, „Küvette“, „path“ … ist die Schichtdicke; kleines „mm“ neben einer anderen Angabe ebenso.
    Danach noch zwei verschiedene Angaben: nicht raten."""
    hits = [m for m in _CONC_RE.finditer(name)
            if not (m.group(2) == "mm" and (_PATH_BEFORE.search(name[:m.start()]) or _PATH_AFTER.match(name[m.end():])))]
    if len(hits) > 1:
        hits = [m for m in hits if m.group(2) != "mm"] or hits
    read = [_read_conc(name, m) for m in hits]
    if not read or None in read or len({r[1:] for r in read}) > 1:
        return None
    return read[0]


def parse_sample_name_v1(name):
    """Lesart bis 1.5.1 (erster Treffer, „1mm cell“ = 1 mM): nur zum Vergleich beim Öffnen gespeicherter Projekte."""
    m = _CONC_RE.search(name)
    return _read_conc(name, m) if m else None


def _read_conc(name, m):
    if m.start() and name[m.start() - 1] in "pP" and not name[:m.start() - 1][-1:].isdigit():
        return None                                  # „p5mM“: 0,5 oder 5? Nicht raten, Dialog fragt
    if re.match(r"0\d", m.group(1)):
        return None                                  # „05mgml“: 0,5 oder aufgefüllte 5? Ebenso (ergab negative ε)
    conc = float(m.group(1).lower().replace("p", ".").replace(",", "."))
    unit = _UNIT_MAP.get(m.group(2).lower().replace(" ", ""), m.group(2))
    group = name[:m.start()].rstrip("-_ ") or DEFAULT_SERIES
    return group, conc, unit


DEFAULT_SERIES = "probe"     # Schlüssel der Reihe ohne Namensteil (gespeichert, sprachfrei); angezeigt über series_label


def series_label(g):
    """Anzeigename einer Reihe: der Standardschlüssel „probe“ in der Programmsprache, sonst der Name selbst."""
    return T("r2a_series_sample") if g == DEFAULT_SERIES else str(g)


_US_TIME = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{4}) (\d{1,2}):(\d{2}):(\d{2}) ([AP]M)", re.I)
_DE_TIME = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4}) (\d{1,2}):(\d{2}):(\d{2})")


def _collection_time(text):
    """„5/31/2026 12:02:46 PM“ (Cary, US) oder „31.05.2026 12:02:46“ (deutsche Windows-Einstellung) -> datetime, sonst
    None (nie raten). Ohne strptime-%p: das hängt von der Spracheinstellung ab (Qt setzt sie unter Linux)."""
    import datetime
    text = text.strip()
    try:
        m = _US_TIME.fullmatch(text)
        if m:
            mo, d, y, h, mi, s = map(int, m.groups()[:6])
            if not 1 <= h <= 12:
                return None
            h = h % 12 + (12 if m[7].upper() == "PM" else 0)
            return datetime.datetime(y, mo, d, h, mi, s)
        m = _DE_TIME.fullmatch(text)
        if m:
            d, mo, y, h, mi, s = map(int, m.groups())
            return datetime.datetime(y, mo, d, h, mi, s)
    except ValueError:                                  # 31.02. o. ä.
        return None
    return None


def cary_times(lines, n):
    """Aufnahmezeiten der n Spalten eines Cary-Exports aus den Metadatenblöcken nach den Daten (je Probe „<Name>,“,
    dann „<Name>“, dann „Collection Time: …“), **nach Reihenfolge** zugeordnet (Namen können doppelt vorkommen).
    Stimmt die Zahl der Blöcke nicht, gibt es keine Zeiten (None je Spalte)."""
    starts = [i for i in range(len(lines) - 1)
              if lines[i].rstrip().endswith(",") and lines[i].rstrip()[:-1].strip() == lines[i + 1].strip()
              and lines[i + 1].strip()]
    if len(starts) != n:
        return [None] * n
    out = []
    for a, b in zip(starts, starts[1:] + [len(lines)]):
        hit = next((ln.split(":", 1)[1] for ln in lines[a:b] if ln.strip().startswith("Collection Time:")), None)
        out.append(_collection_time(hit) if hit else None)
    return out


_NUM_FIELD = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _eclipse_z(path, lines):
    """Cary-Eclipse-Export mit „Z Axis“: Zeile 1 Spaltenköpfe, Zeile 2 Probennamen (erstes Feld leer), Zeile 3 Index der
    Z-Achse „,1,…,n“, danach je Zeile λ und n Intensitäten bis zu den Metadaten. -> (Namen, Array n_λ × (n + 1)).
    Passt etwas nicht (Namen ≠ Index, Datenzeile mit anderer Spaltenzahl, Daten nach den Metadaten): ablehnen, nie
    kürzer lesen."""
    bad = ValueError(T("r4_eclipse_layout", name=Path(path).name))

    def fields(ln):
        f = [c.strip() for c in next(csv.reader([ln]), [])]
        while f and not f[-1]:
            f.pop()
        return f
    if len(lines) < 3:
        raise bad
    names, idx = fields(lines[1]), fields(lines[2])
    n = len(idx) - 1
    if n < 1 or idx[0] or idx[1:] != [str(k + 1) for k in range(n)] or len(names) != n + 1 or names[0]:
        raise bad
    data, end = [], len(lines)
    for i in range(3, len(lines)):
        f = fields(lines[i])
        if len(f) < 2 or not _NUM_FIELD.fullmatch(f[0]):    # Ende des Zahlenblocks (Metadaten)
            end = i
            break
        if len(f) != n + 1 or not all(_NUM_FIELD.fullmatch(x) for x in f):
            raise bad
        data.append([float(x) for x in f])
    later = (fields(ln) for ln in lines[end:])
    if len(data) < 5 or any(len(f) >= 2 and all(_NUM_FIELD.fullmatch(x) for x in f) for f in later):
        raise bad
    return names[1:], np.array(data, float)


def read_cary_samples(path):
    """Cary-Export: Zeile 1 = Probennamen (je 2 Spalten), danach λ/Abs-Paare.
    -> Liste von dict(key, name, x, y, parsed=(serie, c, einheit) | None, time=datetime | None)."""
    text = _read_text(path)
    lines = [ln for ln in text.splitlines() if ln.strip()]      # Leerzeilen (z. B. \r\r\n) ignorieren
    first = lines[0] if lines else ""
    zcols = None
    if len(lines) > 1 and "intensity" in first.lower() and lines[1].lstrip().startswith(","):
        if "z axis" in [c.strip().lower() for c in first.split(",")]:
            names, zcols = _eclipse_z(path, lines)
        else:
            # Cary-Eclipse-Export: Zeile 1 Spaltenköpfe, Zeile 2 Probennamen (je 2 Spalten)
            names = [n.strip() for n in lines[1].split(",")[1::2]]
            arr = read_table(path)
            used = int(np.isfinite(arr).any(axis=0).sum())
            if used != 2 * len([n for n in names if n]):      # z. B. eine λ-Spalte + n Intensitäten ohne „Z Axis“
                raise ValueError(T("r4_eclipse_layout", name=Path(path).name))
    else:                                                       # Komma, sonst Semikolon/Tab (Excel-Export)
        # Trennzeichen aus der Struktur aller Zeilen: das, bei dem die meisten Zeilen nur aus Zahlen bestehen (mit „;“/Tab
        # auch Dezimalkomma). Eine Datenzeile „800,0;0,123“ allein hat mehr Kommas als Semikolons; Namen können Kommas
        # enthalten, die Namenszeile hat oft weniger Trenner als die Daten.
        def fits(d):
            ok = 0
            for ln in lines[1:200]:                              # Komma im Feld bei d = ",": stand in Anführungszeichen
                f = [x.strip() for x in next(csv.reader([ln], delimiter=d), []) if x.strip()]
                ok += len(f) >= 2 and all(_NUM_FIELD.fullmatch(x.replace(",", ".")) for x in f)
            return ok
        delim = max((",", ";", "\t"), key=fits)
        names = [n.strip() for n in next(csv.reader([first], delimiter=delim), [])[0::2]]
    ex_list = [float(v) for v in _EX_RE.findall(text)]
    n_named = len(names)
    while n_named and not names[n_named - 1]:                  # Zeile 1 endet mit „,,“: leerer letzter Name
        n_named -= 1
    times = cary_times(lines, n_named) + [None] * (len(names) - n_named)
    info = {}
    arr = read_table(path, info) if zcols is None else zcols
    if zcols is None and "," in first and not np.any(arr[np.isfinite(arr)] % 1):
        used = int(np.isfinite(arr).any(axis=0).sum())           # „400,0,0,05“: Dezimalkomma = Trennzeichen, A wäre 0
        bare = all(_NUM_FIELD.fullmatch(n) for n in names if n)  # ohne Namenszeile: Zeile 1 sind schon Daten
        if (used == 4 and np.nanmax(arr[:, 2]) < 10) if bare else used > 2 * n_named:
            raise ValueError(T("csv_comma_plain", name=Path(path).name))
    samples, seen = [], {}
    for k, name in enumerate(names):
        cx, cy = (0, k + 1) if zcols is not None else (2 * k, 2 * k + 1)
        if cy >= arr.shape[1] or not np.isfinite(arr[:, cy]).any():
            if name:                                   # benannte Probe ohne Datenspalten: nie still weglassen
                raise ValueError(T("r4_cary_no_data", name=Path(path).name, sample=name))
            continue
        name = name or f"#{k + 1}"
        seen[name] = seen.get(name, 0) + 1
        key = name if seen[name] == 1 else f"{name} ({seen[name]})"   # doppelte Namen
        x, y = _clean_xy(arr[:, cx], arr[:, cy])
        if len(x) < 5:
            continue
        samples.append({"key": key, "name": name, "x": x, "y": y, "parsed": parse_sample_name(name),
                        "ex": ex_list[k] if k < len(ex_list) else None, "time": times[k],
                        "quoted_comma": bool(info.get("quoted_comma"))})
    return samples


_EX_RE = re.compile(r"Ex\. Wavelength \(nm\)\s+([\d.]+)")
BINARY_EXT = {".dsw", ".bsw", ".spc", ".fbsw", ".fdsw"}
_HEADERISH = re.compile(r"^(#?\d*|wave.*|.*\(nm\).*|abs.*|nm|x|y)$", re.I)


_DSW_TRAILER = (b"Collection Time:", b"Parameter List", b"<Current Wavelength>")


def _records_to_end(data, p):
    """Metadatenblock nach dem letzten Spektrum = Kette aus (int32-Länge, Text); vollständig nur, wenn sie genau am
    Dateiende aufgeht (bei einer abgeschnittenen Datei läuft sie in den Kopf des nächsten Spektrums oder darüber)."""
    while p + 4 <= len(data):
        n = int.from_bytes(data[p:p + 4], "little", signed=True)
        if n < 0 or p + 4 + n > len(data):
            return False
        p += 4 + n
    return p == len(data)


def _dsw_complete(cf, name):
    """Abgeschnittene .DSW nie still kürzer lesen (parseuv sucht Zahlenpaare und nimmt, was da ist). Geprüft an
    10 echten Cary-60-Dateien: je Spektrum ein Kopfblock „TContinuumStore“ und danach ein Metadatenblock (Collection
    Time …, Kette aus Länge + Text bis ans Dateiende). Nur prüfen, was die Datei selbst angibt."""
    from elucida.app.i18n import T
    data, sp = cf._data, cf.spectra
    if not sp:
        return
    heads = data.count(b"TContinuumStore")
    ends = [s.metadata["file_offset"] + s.metadata["data_bytes"] for s in sp]
    gaps = [data[e:(sp[k + 1].metadata["file_offset"] if k + 1 < len(sp) else len(data))] for k, e in enumerate(ends)]
    bad = ((heads and heads != len(sp))
           or any(m in gaps[0] and m not in g for g in gaps[1:] for m in _DSW_TRAILER)
           or (heads and (_DSW_TRAILER[0] not in gaps[-1] or not _records_to_end(data, ends[-1]))))
    if bad:
        raise ValueError(T("r2l_dsw_incomplete", name=name))


def read_binary_samples(path):
    """Cary WinUV .DSW/.BSW (und Shimadzu .SPC) über den mitgelieferten parseuv-Parser."""
    from elucida.formats.parseuv_lite import CaryFile
    cf = CaryFile(str(path))
    if Path(path).suffix.lower() == ".dsw":
        _dsw_complete(cf, Path(path).name)
    raw = Path(path).read_bytes().decode("cp1252", errors="replace")
    ex_list = [float(v) for v in _EX_RE.findall(raw)]
    out = []
    spectra = [sp for sp in cf.spectra if not sp.title.lower().startswith("baseline")]  # Gerätebasislinien
    for k, sp in enumerate(spectra):
        x, y = _clean_xy(np.asarray(sp.wavelengths, float), np.asarray(sp.absorbances, float))
        if len(x) >= 5:
            out.append({"key": sp.title, "name": sp.title, "x": x, "y": y,
                        "parsed": parse_sample_name(sp.title),
                        "ex": ex_list[k] if len(ex_list) == len(spectra) else
                        (ex_list[0] if len(set(ex_list)) == 1 else None),
                        "time": None})                 # parseuv kennt nur die Methodenzeit, keine je Spektrum
    return out


def read_samples(paths):
    """Eine oder mehrere Dateien (Cary-CSV/TXT, .DSW, .BSW) -> gemeinsame Probenliste.
    Bei mehreren Dateien wird der Dateiname vorangestellt, damit Schlüssel eindeutig bleiben."""
    paths = [Path(p) for p in (paths if isinstance(paths, (list, tuple)) else [paths])]
    allsamples = []
    for p in paths:
        smp = read_binary_samples(p) if p.suffix.lower() in BINARY_EXT else read_cary_samples(p)
        if len(smp) == 1 and (not smp[0]["parsed"]) and _HEADERISH.match(smp[0]["name"].strip()):
            smp[0]["name"] = smp[0]["key"] = p.stem       # Einzelmessung ohne sinnvollen Namen
            smp[0]["parsed"] = parse_sample_name(p.stem)
        for s_ in smp:
            if len(paths) > 1:
                s_["key"] = f"{p.stem}: {s_['name']}"
            else:
                s_["key"] = s_.get("key") or s_["name"]
            s_["file"] = str(p)
        allsamples += smp
    seen = {}
    for s_ in allsamples:                                  # verbleibende Doppelungen
        seen[s_["key"]] = seen.get(s_["key"], 0) + 1
        if seen[s_["key"]] > 1:
            s_["key"] = f"{s_['key']} ({seen[s_['key']]})"
    return allsamples


def _one_unit(sp):
    """M, mM und µM einer Serie auf die häufigste dieser Einheiten bringen (bei Gleichstand die der höchsten Konzentration).
    Umgerechnete Proben tragen ihre Angabe in `given`. mg/mL lässt sich ohne Molmasse nicht umrechnen: dann None."""
    us = [s_["unit"] for s_ in sp]
    if any(CONC_TO_M.get(u) is None for u in us):
        return None
    top = max(sp, key=lambda s_: s_["c"] * CONC_TO_M[s_["unit"]])["unit"]
    unit = max(dict.fromkeys(us), key=lambda u: (us.count(u), u == top))
    for s_ in sp:
        if s_["unit"] != unit:                             # zwölf Stellen: 500 µM sind 0.5 mM, nicht 0.49999999999999994
            s_.update(given=(s_["c"], s_["unit"]), unit=unit,
                      c=float(f"{s_['c'] * CONC_TO_M[s_['unit']] / CONC_TO_M[unit]:.12g}"))
    return unit


def converted(groups) -> list:
    """Umgerechnete Konzentrationen aller Serien: [„500 µM = 0.5 mM“] in Reihenfolge der Proben, jede Angabe einmal."""
    return list(dict.fromkeys(f"{s_['given'][0]:g} {unit_text(s_['given'][1])} = {s_['c']:g} {unit_text(s_['unit'])}"
                              for sp in groups.values() for s_ in sp if s_.get("given")))


def group_samples(samples, overrides=None, default_series="serie"):
    """Proben zu Serien. overrides: {key: {conc, unit, series}} hat Vorrang vor dem Namen.
    Proben ohne Konzentration werden ausgelassen. Verschiedene molare Einheiten einer Serie werden umgerechnet (`_one_unit`),
    mg/mL neben molaren abgelehnt. -> (groups, units, missing_keys)"""
    overrides = overrides or {}
    groups, missing = {}, []
    for s_ in samples:
        o = overrides.get(s_["key"]) or {}
        if o.get("off"):                                 # abgewählt: bleibt in der Datei, zählt nirgends mit
            continue
        if o.get("conc"):
            g, c, u = o.get("series") or default_series, float(o["conc"]), o.get("unit", "mM")
        elif s_["parsed"] and not o.get("skip"):
            g, c, u = s_["parsed"]
        else:
            if not o.get("skip"):
                missing.append(s_["key"])
            continue
        groups.setdefault(g, []).append({"x": s_["x"], "y": s_["y"], "c": c, "unit": u,
                                         "name": s_["key"], "color": o.get("color")})
    units = {}
    for g, sp in groups.items():
        us = {s_["unit"] for s_ in sp}
        units[g] = us.pop() if len(us) == 1 else _one_unit(sp)
        if units[g] is None:
            raise ValueError(T("mixed_units", g=series_label(g), u=", ".join(sorted({unit_text(s_["unit"]) for s_ in sp}))))
    return groups, units, missing


def load_cary(path):
    groups, _, missing = group_samples(read_samples([path]), default_series=Path(path).stem)
    for k in missing:
        log("  " + T("no_conc_in_name", name=k))
    return groups


def _clean_xy(x, y):
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    x, idx = np.unique(x, return_index=True)
    return x, y[idx]


def apply_baseline(spectra, cfg):
    """Automatische Basislinienkorrektur einer Verdünnungsreihe.

    Fenster: dort, wo die konzentrierteste Probe am wenigsten absorbiert.
    series-Modus: Messwert im Fenster = Offset_i + a_w * c_i. Der zu c proportionale Teil
    (echte Restabsorption, z. B. Bandenausläufer) bleibt erhalten, nur der Offset wird
    abgezogen. simple-Modus: kompletter Fensterwert (Median) wird abgezogen. window-Modus (manuelles Fenster,
    Entscheidung E4): der volle Mittelwert im Fenster.
    """
    bl = cfg["baseline_nm"]
    if not bl:
        return None
    if bl == "auto":
        ref = max(spectra, key=lambda s_: s_["c"])
        lo, hi = cfg["baseline_search_nm"]
        xmin = max(max(s_["x"].min() for s_ in spectra), lo if lo is not None else -np.inf)
        xmax = min(min(s_["x"].max() for s_ in spectra), hi if hi is not None else np.inf)
        w = float(cfg["baseline_width_nm"])
        best = None
        for a in np.arange(xmin, xmax - w + 1e-9, 2.0):
            sel = (ref["x"] >= a) & (ref["x"] <= a + w)
            if sel.sum() < 5:
                continue
            v = float(np.median(ref["y"][sel]))
            if best is None or v < best[0]:
                best = (v, a)
        if best is None:
            log("  " + T("no_baseline_window"))
            return None
        bl = [best[1], best[1] + w]
    a, b = sorted(bl)
    sels = [(s_["x"] >= a) & (s_["x"] <= b) for s_ in spectra]
    if not all(sel.any() for sel in sels):                 # Fenster ausserhalb der Daten: nicht korrigieren
        log("  " + T("baseline_outside", a=a, b=b))
        return None
    mid = np.mean if cfg["baseline_mode"] == "window" else np.median
    vals = np.array([mid(s_["y"][sel]) for s_, sel in zip(spectra, sels)])
    c = np.array([s_["c"] for s_ in spectra])
    offs, kept = vals.copy(), 0.0
    if cfg["baseline_mode"] == "series" and len(spectra) >= 3:
        ft = linfit(c, vals, True)
        if ft and np.isfinite(ft["se_slope"]) and ft["slope"] > 2 * ft["se_slope"] > 0:
            kept = ft["slope"]
            offs = vals - kept * c
    for s_, o in zip(spectra, offs):
        s_["y"] = s_["y"] - o
    log("  " + T("baseline_window", a=a, b=b, offs=", ".join(f"{o:+.4f}" for o in offs)))
    if kept:
        log("  " + T("baseline_kept", k=kept, u=cfg["conc_unit"]))
    return {"window": (a, b), "offsets": offs.tolist(), "kept_slope": kept}


def _composite(spectra, cfg):
    """Zusammengesetztes A/c-Spektrum: je λ die höchste ungesättigte Konzentration (geglättet)."""
    xs = np.concatenate([s["x"] for s in spectra])
    lo, hi = cfg["peak_range_nm"]
    lo = max(lo if lo is not None else xs.min(), xs.min())
    hi = min(hi if hi is not None else xs.max(), xs.max())
    grid = np.arange(math.ceil(lo), math.floor(hi) + 1, 1.0)
    comp = np.full(grid.shape, np.nan)
    aref = np.full(grid.shape, np.nan)
    for s in sorted(spectra, key=lambda s: -s["c"]):
        yi = np.interp(grid, s["x"], s["y"], left=np.nan, right=np.nan)   # ausserhalb nicht gemessen
        ok = np.isnan(comp) & (yi <= cfg["max_abs_fit"])
        comp[ok] = yi[ok] / s["c"]
        aref[ok] = yi[ok]
    if not len(grid):
        return grid, comp, aref
    comp = np.convolve(np.nan_to_num(comp), np.ones(7) / 7, mode="same")
    return grid, comp, np.nan_to_num(aref)


def detect_peaks(spectra, cfg):
    """Maxima des zusammengesetzten Spektrums mit Mindest-Prominenz."""
    grid, comp, aref = _composite(spectra, cfg)
    peaks = []
    n = len(comp)
    for i in range(5, n - 5):
        v = comp[i]
        if v <= 0 or v < comp[max(0, i - 8):i + 9].max():
            continue
        j = i
        while j > 0 and comp[j - 1] <= v:
            j -= 1
        k = i
        while k < n - 1 and comp[k + 1] <= v:
            k += 1
        prom = v - max(comp[j:i + 1].min(), comp[i:k + 1].min())
        if prom >= cfg["peak_min_prominence"] * v and aref[i] >= 0.02:
            peaks.append(float(grid[i]))
    return peaks


def detect_shoulders(spectra, cfg, peaks, min_dist=18.0, rel_curv=1.5e-4, edge_nm=40.0):
    """Schultern und schwache Nebenbanden: Minima der 2. Ableitung (stark geglättet) mit
    deutlicher negativer Krümmung, nicht direkt neben einem gefundenen Maximum und nicht an den
    verrauschten Datenrändern. Heuristisch – im Zweifel Bande lieber von Hand eintragen."""
    grid, comp, aref = _composite(spectra, cfg)
    if not len(grid):                                      # Suchbereich ausserhalb der Messung
        return []
    sm = np.convolve(comp, np.ones(15) / 15, mode="same")
    d2 = np.gradient(np.gradient(sm))
    cand = []
    for i in range(len(sm)):
        lam = float(grid[i])
        if lam < grid[0] + edge_nm or lam > grid[-1] - edge_nm:
            continue
        if d2[i] >= 0 or d2[i] > d2[max(0, i - 10):i + 11].min() or sm[i] <= 0 or aref[i] < 0.02:
            continue
        curv = -d2[i] / sm[i]
        if curv < rel_curv or any(abs(lam - p) < min_dist for p in peaks):
            continue
        cand.append((curv, lam))
    out = []
    for curv, lam in sorted(cand, reverse=True):          # stärkste zuerst, Nachbarn verwerfen
        if all(abs(lam - o) >= min_dist for o in out):
            out.append(lam)
    return sorted(out)


def is_peak(grid, comp, lam, win=8.0):
    """True, wenn das zusammengesetzte Spektrum bei λ ein lokales Maximum hat (sonst Schulter)."""
    sel = np.where(np.abs(grid - lam) <= win)[0]
    if len(sel) < 3:
        return True
    k = sel[np.argmax(comp[sel])]
    return sel[0] < k < sel[-1]


def abs_at(x, y, lam, win):
    if win and win > 0:
        sel = (x >= lam - win) & (x <= lam + win)
        if sel.any():
            return float(y[sel].mean())
    return float(np.interp(lam, x, y, left=np.nan, right=np.nan))


# ----------------------------------------------------------------------------
# Auswertung
# ----------------------------------------------------------------------------
def _betacf(a, b, x, itmax=200, eps=3e-14):
    """Kettenbruch für die regularisierte unvollständige Betafunktion (Numerical Recipes)."""
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, itmax + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(1.0 + aa / c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c if abs(1.0 + aa / c) > 1e-300 else 1e-300
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < eps:
            break
    return h


def _betai(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    if x < (a + 1) / (a + b + 2):
        return math.exp(lbt) * _betacf(a, b, x) / a
    return 1.0 - math.exp(lbt) * _betacf(b, a, 1 - x) / b


def t_quantile(p, df):
    """Quantil der Student-t-Verteilung (z. B. p = 0.975 für ein zweiseitiges 95 %-Intervall)."""
    if df <= 0:
        return float("nan")

    def cdf(t):
        x = df / (df + t * t)
        tail = 0.5 * _betai(df / 2.0, 0.5, x)
        return 1.0 - tail if t > 0 else tail
    lo, hi = 0.0, 1e3
    for _ in range(200):
        mid = (lo + hi) / 2
        if cdf(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def linfit(x, y, intercept=True):
    x = np.asarray(x, float)
    y = np.asarray(y, float)
    n = len(x)
    if n < (2 if intercept else 1) or (np.ptp(x) == 0 if intercept else not (x @ x) > 0):
        return None                                      # z. B. alle Konzentrationen gleich: Steigung unbestimmt
    if intercept:
        X = np.column_stack([x, np.ones(n)])
        (m, b), *_ = np.linalg.lstsq(X, y, rcond=None)
        res = y - (m * x + b)
        rss = float(res @ res)
        dof = n - 2
        if dof > 0:
            cov = rss / dof * np.linalg.inv(X.T @ X)
            se_m, se_b = np.sqrt(np.diag(cov))
        else:
            se_m = se_b = np.nan
    else:
        m = float(x @ y / (x @ x))
        b, se_b = 0.0, np.nan
        res = y - m * x
        rss = float(res @ res)
        dof = n - 1
        se_m = math.sqrt(rss / dof / (x @ x)) if dof > 0 else np.nan
    sst = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - rss / sst if sst > 0 else np.nan
    return dict(slope=float(m), se_slope=float(se_m), intercept=float(b),
                se_intercept=float(se_b), rss=rss, r2=r2, n=n)


def _decimals_for(v, e, digits):
    if digits == "auto" and e is not None and np.isfinite(e) and e > 0:
        exp = math.floor(math.log10(e))
        lead = e / 10 ** exp
        nsig = 2 if lead < 3 else 1          # Fehler auf 1 (bzw. 2 bei führender 1/2) Stellen
        return nsig - 1 - exp
    n = 4 if digits == "auto" else int(digits)
    if v == 0 or not np.isfinite(v):
        return 0
    return n - 1 - math.floor(math.log10(abs(v)))


def ve_decimals(v, e=None, digits="auto", max_decimals=None):
    """Nachkommastellen von fmt_ve (auch für das Zahlenformat im Excel-Bericht: überall dieselbe Zahl)."""
    d = _decimals_for(v, e, digits)
    if max_decimals is not None:
        d = 0 if (max_decimals == 0 and digits == "auto") else min(d, max_decimals)
    return d


def round_half_up(x, decimals=0):
    """Kaufmännisch runden (5 weg von der Null) auf `decimals` Stellen, auch negative (Zehner). Python rundet sonst
    halb-gerade (7264.5 -> 7264), anders als λ (`fmt_lam`) und Excel: überall dieselbe Regel (Literaturprüfung 2026-11;
    DIN 1333 / ISO 80000-1 Anhang B)."""
    from decimal import Decimal, ROUND_HALF_UP
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-int(decimals)), rounding=ROUND_HALF_UP))


def fmt_lam(lam) -> str:
    """λ in Bild, Tabelle, SI, Excel immer ganzzahlig (Nutzerwunsch P8 R3), 330.5 -> 331 (nicht halb-gerade)."""
    return str(math.floor(float(lam) + 0.5))


def fmt_ve(v, e=None, digits="auto", max_decimals=None):
    """Wert ± Fehler, gerundet nach Unsicherheit. max_decimals=0 (ε): ganzzahlig, auch bei großem Fehler
    (wie in den Publikationen der Gruppe: 7264 ± 318, nicht 7300 ± 300)."""
    d = ve_decimals(v, e, digits, max_decimals)
    vs = f"{round_half_up(v, d) or 0.0:.{max(d, 0)}f}"         # „or 0.0“: −0.0 -> 0 (ε einer Bande ohne Absorption)
    es = None
    if e is not None and np.isfinite(e):
        er = round_half_up(e, d)
        if er == 0 and e >= 0:                         # z. B. ε ganzzahlig, SE = 0,65 -> „± 1“ statt „± 0“
            er = 10.0 ** (-d)
        es = f"{er:.{max(d, 0)}f}"
    return vs.replace("-", "\u2212"), es


def evaluate(cfg, spectra):
    d = float(cfg["path_length_cm"])
    fac = conc_factor(cfg) or 1.0         # ohne Molmasse: a in L g-1 cm-1 (mg/mL = g/L)
    results = []
    for lam0 in cfg["wavelengths_nm"]:
        lam = float(lam0)
        if cfg["snap_window_nm"] > 0:
            w = cfg["snap_window_nm"]
            cand = [s for s in spectra if (((s["x"] >= lam - w) & (s["x"] <= lam + w)).any() and
                    np.nanmax(s["y"][(s["x"] >= lam - w) & (s["x"] <= lam + w)]) <= cfg["max_abs_fit"])]
            if cand:
                s = max(cand, key=lambda s: s["c"])
                sel = (s["x"] >= lam - w) & (s["x"] <= lam + w)
                lam = float(s["x"][sel][np.argmax(s["y"][sel])])
        cut = (cfg.get("band_cutoff") or {}).get(int(round(float(lam0))), cfg["max_abs_fit"])
        pts = []
        for s in spectra:
            A = abs_at(s["x"], s["y"], lam, cfg["avg_window_nm"])
            pts.append((s["c"], A, np.isfinite(A) and A <= cut))
        used = [(c, A) for c, A, ok in pts if ok]
        excl = [(c, A) for c, A, ok in pts if not ok and np.isfinite(A)]
        fit = linfit([c for c, _ in used], [A / d for _, A in used], cfg["fit_intercept"]) \
            if len(used) >= cfg["min_fit_points"] else None
        r = dict(lam=lam, lam_requested=float(lam0), used=used, excluded=excl, fit=fit, cutoff=cut)
        if fit is None and len(used) >= cfg["min_fit_points"]:
            r["no_fit"], r["no_fit_en"] = T("no_fit_conc"), T_en("no_fit_conc")
        if int(round(float(lam0))) in set(cfg.get("band_hidden") or []):
            r["hidden"] = True                      # in Tabelle/CSV, aber nicht im Bild
        if fit and not fit["r2"] >= cfg["min_r2"]:             # auch R² undefiniert (alle A gleich)
            log("  " + T("r2_hidden", lam=lam, r2=fit["r2"], min=cfg["min_r2"]))
            r["hidden"] = True
        if fit:
            r["eps"] = fit["slope"] / fac
            r["eps_err"] = fit["se_slope"] / fac
            dof = fit["n"] - (2 if cfg["fit_intercept"] else 1)
            r["t95"] = t_quantile(0.975, dof) if dof > 0 else float("nan")
            r["eps_ci95"] = r["t95"] * r["eps_err"] if np.isfinite(r["eps_err"]) else float("nan")
            warn = []                                   # (Schlüssel, Werte): Anzeige in der Programmsprache, CSV englisch
            if fit["n"] < 4:
                warn.append(("few_points", dict(n=fit["n"])))
            if cfg["fit_intercept"] and np.isfinite(fit["se_intercept"]) and fit["se_intercept"] > 0 \
                    and abs(fit["intercept"]) > r["t95"] * fit["se_intercept"]:         # 95 %, wie das KI
                warn.append(("intercept_sig", dict(b=fit["intercept"], e=fit["se_intercept"])))
            r["warnings"] = [T(k, **kw) for k, kw in warn]
            r["warnings_en"] = [T_en(k, **kw) for k, kw in warn]
        results.append(r)
    return results


def write_results(results, path, cfg):
    """Ergebnis-CSV der Serie (core.tables: Komma, BOM, Kopf „Name [Einheit]“, Rohwerte, Hinweise englisch)."""
    from elucida.core import tables as TBL
    inv = {"M": "M^-1", "mM": "mM^-1", "uM": "µM^-1", "mg/mL": "mL mg^-1"}.get(cfg["conc_unit"], cfg["conc_unit"] + "^-1")
    coef = "ε [M^-1 cm^-1]" if conc_factor(cfg) else "a [L g^-1 cm^-1]"
    head = ["λ [nm]", "n used", "n excluded", f"slope [{inv} cm^-1]", f"SE slope [{inv} cm^-1]", "intercept [cm^-1]",
            "SE intercept [cm^-1]", "R^2", "RSS", coef, "SE " + coef, "CI95 " + coef, "warnings"]
    rows = []
    for r in results:
        ft = r["fit"]
        if not ft:
            rows.append([r["lam"], len(r["used"]), len(r["excluded"])] + [None] * 9 + [r.get("no_fit_en") or "no fit"])
            continue
        rows.append([r["lam"], ft["n"], len(r["excluded"]), ft["slope"], ft["se_slope"], ft["intercept"],
                     ft["se_intercept"], ft["r2"], ft["rss"], r["eps"], r["eps_err"], r.get("eps_ci95"),
                     " | ".join(r.get("warnings_en", r["warnings"]))])
    return TBL.write_csv(path, head, rows)


def print_results(results, cfg):
    head = "ε / M⁻¹cm⁻¹" if conc_factor(cfg) else "a / L g⁻¹cm⁻¹"
    log(f"\n{'λ/nm':>7} {'n':>3} {head:>20} {T('hdr_intercept'):>18} {'R²':>8}")
    for r in results:
        ft = r["fit"]
        if not ft:
            log(f"{r['lam']:7.1f}   –  " + (r.get("no_fit") or T("no_fit", n=len(r["used"]), cut=cfg["max_abs_fit"],
                                                                 min=cfg["min_fit_points"])))
            continue
        v, e = fmt_ve(r["eps"], r["eps_err"], max_decimals=eps_max_decimals(cfg))
        b, be = fmt_ve(ft["intercept"], ft["se_intercept"])
        eps_s = f"{v} ± {e}" if e else v
        b_s = f"{b} ± {be}" if be else b
        log(f"{r['lam']:7.1f} {ft['n']:3d} {eps_s:>20} {b_s:>18} {ft['r2']:8.5f}")
        for wmsg in r["warnings"]:
            log(f"{'':12}⚠ {wmsg}")
    log()


# ----------------------------------------------------------------------------
# Freiflächen-Suche (Raster in Achsenbruchteilen)
# ----------------------------------------------------------------------------
class FreeSpace:
    def __init__(self, n=240, margin=0.01):
        self.n = n
        self.margin = margin
        self.curves = np.zeros((n, n), bool)         # [iy, ix] unter der Spektrenhülle
        self.elems = np.zeros((n, n), bool)          # platzierte Elemente
        self.c = (np.arange(n) + 0.5) / n

    def block_below(self, env):
        self.curves |= self.c[:, None] <= env[None, :]

    def block_rect(self, x0, y0, w, h, pad=0.012):
        n = self.n
        ix0, ix1 = int(max(0, math.floor((x0 - pad) * n))), int(min(n, math.ceil((x0 + w + pad) * n)))
        iy0, iy1 = int(max(0, math.floor((y0 - pad) * n))), int(min(n, math.ceil((y0 + h + pad) * n)))
        self.elems[iy0:iy1, ix0:ix1] = True

    def is_free(self, x0, y0, w, h):
        """Rechteck (Achsenbruchteile) frei von Kurven und Elementen und innerhalb des Rands?"""
        n, m = self.n, self.margin
        if x0 < m or y0 < m or x0 + w > 1 - m or y0 + h > 1 - m:
            return False
        ix0, ix1 = int(math.floor(x0 * n)), int(math.ceil((x0 + w) * n))
        iy0, iy1 = int(math.floor(y0 * n)), int(math.ceil((y0 + h) * n))
        return not (self.elems[iy0:iy1, ix0:ix1].any() or self.curves[iy0:iy1, ix0:ix1].any())

    def find(self, w, h, score_fn, over_curves=False, curves=None):
        """over_curves=True: nur Überlappung mit anderen Elementen vermeiden (Notlösung). curves: andere Sperrfläche
        als die Hülle (z. B. nur die Kurvenlinien: Platz zwischen gestapelten Kurven)."""
        occ = self.elems if over_curves else (self.elems | (self.curves if curves is None else curves))
        n = self.n
        wc, hc = int(math.ceil(w * n)), int(math.ceil(h * n))
        m = int(math.ceil(self.margin * n))
        if wc + 2 * m > n or hc + 2 * m > n:
            return None
        S = np.zeros((n + 1, n + 1))
        S[1:, 1:] = occ.cumsum(0).cumsum(1)
        A = S[hc:, wc:] - S[:n + 1 - hc, wc:] - S[hc:, :n + 1 - wc] + S[:n + 1 - hc, :n + 1 - wc]
        iy, ix = np.mgrid[0:A.shape[0], 0:A.shape[1]]
        ok = (A == 0) & (ix >= m) & (ix + wc <= n - m) & (iy >= m) & (iy + hc <= n - m)
        if not ok.any():
            return None
        X, Y = ix / n, iy / n
        sc = np.where(ok, score_fn(X, Y, wc / n, hc / n), np.inf)
        k = np.unravel_index(np.argmin(sc), sc.shape)
        return float(X[k]), float(Y[k])


def corner_score(prefer):
    if callable(prefer):                             # eigene Wertung (Vergleich: Struktur neben ihrer Kurve)
        return prefer
    return {
        "top-right": lambda X, Y, w, h: (1 - X - w) + (1 - Y - h),
        "top-left": lambda X, Y, w, h: X + (1 - Y - h),
        "top": lambda X, Y, w, h: abs(X + w / 2 - 0.5) + (1 - Y - h),
        "bottom-right": lambda X, Y, w, h: (1 - X - w) + Y,
        "right": lambda X, Y, w, h: (1 - X - w) + 0.5 * abs(Y + h / 2 - 0.5),
        "auto": lambda X, Y, w, h: 0.5 * (1 - Y - h) + 0.2 * abs(X + w / 2 - 0.5),
    }.get(prefer, None) or corner_score("auto")


def anchor_score(ax_, ay_):
    def f(X, Y, w, h):
        dx = np.maximum.reduce([X - ax_, np.zeros_like(X), ax_ - (X + w)])
        dy = np.maximum.reduce([Y - ay_, np.zeros_like(Y), ay_ - (Y + h)])
        below = (Y + h / 2 < ay_) * 0.3            # Labels lieber oberhalb der Bande
        return np.hypot(dx, dy) + 0.15 * np.abs(X + w / 2 - ax_) + below
    return f


# ----------------------------------------------------------------------------
# Bilder
# ----------------------------------------------------------------------------
# ----------------------------------------------------------------------------
# Plot
# ----------------------------------------------------------------------------
def first_font(names, default):
    from matplotlib import font_manager as fm
    for name in names:
        try:
            fm.findfont(fm.FontProperties(family=name), fallback_to_default=False)
            return name
        except Exception:
            continue
    return default


@functools.lru_cache(maxsize=None)
def _installed_fonts(names):
    found = [n for n in names if first_font([n], None) is not None]
    return found or list(names)


def installed_fonts(names):
    """Nur die vorhandenen Familien einer Liste, in derselben Reihenfolge (Prüfung wie `first_font`). matplotlib meldet
    sonst jede fehlende Familie bei jedem Text („findfont: Font family 'Liberation Sans' not found“); die Schrift, die es
    nimmt, bleibt gleich: es reiht dieselben gefundenen Familien in derselben Reihenfolge. Keine gefunden: Liste unverändert."""
    return list(_installed_fonts(tuple(names)))


def setup_fonts(plt, cfg):
    mathcache.install()
    family = first_font(cfg["font"], "DejaVu Sans")
    sym = first_font(cfg.get("symbol_font") or DEFAULTS["symbol_font"], "DejaVu Serif")
    lc = cfg.get("labels") or {}
    sym_lbl = sym + (":bold" if lc.get("bold") else "") + ":italic"      # griechische Größen in Labels: immer kursiv
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": [family] + cfg["font"],
        "font.size": cfg["font_size"], "xtick.labelsize": tick_size(cfg), "ytick.labelsize": tick_size(cfg),
        "mathtext.fontset": "custom",
        "mathtext.rm": family,
        "mathtext.it": f"{family}:italic",
        "mathtext.bf": f"{family}:bold",
        "mathtext.bfit": f"{family}:bold:italic", "mathtext.tt": f"{sym}:italic",
        # Symbolschrift für griechische Buchstaben (fmt_text): cal = steil (Δ, µ), tt = kursiv (Größen: λ, ε, ν),
        # sf = kursiv im Labelstil
        "mathtext.cal": sym, "mathtext.sf": sym_lbl,
        "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "none",
        "axes.linewidth": max(0.6, cfg.get("scale", 1.0)),
    })
    return family


class _ImageFrame(matplotlib.patches.FancyBboxPatch):
    """Abgerundeter Rahmen um ein Bild (Struktur). Hängt an der Figur, nicht an der Bildachse:
    die Achse wird beim Vektorexport ausgeblendet, der Rahmen muss bleiben. Position wird bei
    jedem Zeichnen aus der Bildachse berechnet (folgt also dem Ziehen mit der Maus)."""

    def __init__(self, target, pad_pt, radius_pt, lw):
        super().__init__((0, 0), 1, 1, boxstyle="round,pad=0,rounding_size=1", fill=False,
                         ec="black", lw=lw, transform=matplotlib.transforms.IdentityTransform(),
                         zorder=4)
        self._target, self._pad_pt, self._radius_pt = target, pad_pt, radius_pt

    def _update(self):
        dpi = self.figure.dpi
        bb = self._target.get_window_extent()
        p = self._pad_pt * dpi / 72
        self.set_bounds(bb.x0 - p, bb.y0 - p, bb.width + 2 * p, bb.height + 2 * p)
        self.set_boxstyle("round", pad=0, rounding_size=self._radius_pt * dpi / 72)

    def draw(self, renderer):
        self._update()
        super().draw(renderer)

    def get_window_extent(self, renderer=None):
        self._update()
        return super().get_window_extent(renderer)


def conc_ramp(concs):
    """Konzentration -> Farbe: geordnete Größe, also eine Farbskala (viridis ohne das blasse Gelb)."""
    from matplotlib import colormaps
    from matplotlib.colors import to_hex
    cs = sorted(set(concs))
    return {c: to_hex(colormaps["viridis"](0.85 * i / max(1, len(cs) - 1))) for i, c in enumerate(cs)}


class _NoNear(Exception):
    """Durchgang mit λ-Labels über dem Maximum abbrechen: keins passt (_place_checked)."""


MAX_TICKS = 50


def ticks_fit(lim, step):
    """Passt der eigene Abstand der Teilstriche zum Bereich? Mehr als `MAX_TICKS` wären ein schwarzer Balken."""
    return bool(step) and 0 < abs(lim[1] - lim[0]) / abs(step) <= MAX_TICKS


def least_step(lim):
    """Kleinster glatter Abstand, der im Bereich noch passt."""
    v = abs(lim[1] - lim[0]) / MAX_TICKS
    e = 10.0 ** math.floor(math.log10(v)) if v > 0 else 1.0
    return next(float(f"{m * e:.6g}") for m in (1, 2, 2.5, 5, 10) if m * e >= v * (1 - 1e-9))


def own_ticks(ax, xlim, ylim, cfg):
    """Eigener Abstand der Teilstriche (`x_step`, `y_step`), nie Hunderte (`ticks_fit`; den Grund nennt das Feld)."""
    from matplotlib.ticker import MultipleLocator
    for axis, lim, step in ((ax.xaxis, xlim, cfg.get("x_step")), (ax.yaxis, ylim, cfg.get("y_step"))):
        if ticks_fit(lim, step):
            axis.set_major_locator(MultipleLocator(step))


def own_numbers(ax, cfg):
    """Zahlen je Achse (`x_axis`, `y_axis`): numbers | no_numbers (gestapelte Kurven: sie wären irreführend) | off."""
    y_axis, x_axis = cfg.get("y_axis", "numbers"), cfg.get("x_axis", "numbers")
    if y_axis in ("no_numbers", "off"):
        ax.tick_params(axis="y", which="both", left=False, labelleft=False)
    if y_axis == "off":
        ax.spines["left"].set_visible(False)
        ax.set_ylabel("")
    if x_axis in ("no_numbers", "off"):
        ax.tick_params(axis="x", which="both", bottom=False, labelbottom=False)
    if x_axis == "off":
        ax.spines["bottom"].set_visible(False)
        ax.set_xlabel("")


LAYOUT_DPI = 90                                              # wie die Abbildungen für Export und SI gebaut werden


@contextlib.contextmanager
def layout_dpi(fig, build=False):
    """Messen und platzieren immer bei derselben dpi. Die Vorschau hat eine eigene (Fenstergröße, Bildschirm); Text ist je
    dpi ein wenig anders breit, eine knappe freie Stelle fiel dann anders aus als in der Exportdatei."""
    # build: die Abbildung entsteht gerade (statt nur gemessen zu werden), ihre Pfeile bekommen Greifflächen in Pixeln der Vorschau
    dpi = LAYOUT_DPI if fig is None else fig.dpi
    if dpi == LAYOUT_DPI:
        yield
        return
    fig._set_dpi(LAYOUT_DPI, forward=False)
    try:
        yield
    finally:
        fig._set_dpi(dpi, forward=False)
        for arrow in (getattr(t, "arrow_patch", None) for a in fig.axes for t in a.texts) if build else ():
            if arrow is not None and type(arrow.get_picker()) in (int, float):    # Greiffläche steht in Pixeln
                arrow.set_picker(arrow.get_picker() * dpi / LAYOUT_DPI)


def at_layout_dpi(init):
    """Konstruktor einer Abbildung (fig=…) bei fester dpi ausführen (`layout_dpi`)."""
    @functools.wraps(init)
    def run(self, *a, fig=None, **k):
        with layout_dpi(fig, build=True):
            return init(self, *a, fig=fig, **k)
    return run


class Figure:
    @at_layout_dpi
    def __init__(self, plt, cfg, spectra, results, layout, fig=None):
        self.plt, self.cfg, self.spectra, self.results, self.layout = plt, cfg, spectra, results, layout
        if fig is None:
            fig = plt.figure(figsize=cfg["figsize_in"])
        else:
            fig.clear()
            fig.set_size_inches(cfg["figsize_in"], forward=False)
        self.fig = fig
        self.ax = self.fig.add_axes(cfg["axes_rect"])
        self.axes_items = {}     # id -> Axes   (Inset, Bilder)
        self._inset_table = None
        self._inset_beside = False   # kein Platz im Bild: Inset rechts neben der (schmaleren) Achse
        self.tight_off = {}      # id -> (dx0, dy0, w, h) Tight-Box relativ zur Achsenposition
        self.ann_items = {}      # id -> Annotation
        self.legend = None
        self._main()
        self._fit_axes(0.01 if cfg.get("size_cm") else 0.06)
        self._inset()
        self._labels()
        self._extra_labels()
        self._images()
        self._place_checked(lambda: (self._place(), self._conc_legend()))

    def _conc_legend(self):
        """Legende der Konzentrationen, nur auf Wunsch (`conc_legend`; bis 2.7.1 immer mit den Farben)."""
        handles = [h for h in self.ax.get_lines() if not h.get_label().startswith("_")]
        if not handles:
            return
        loc = self.layout.get("legend")
        self.legend = self.ax.legend(handles=handles, loc=tuple(loc) if loc else "best", frameon=False,
                                     fontsize=legend_size(self.cfg), handlelength=1.8)
        self.legend.set_draggable(True, use_blit=True, update="loc")
        self._place_legend()

    def _place_legend(self):
        """Legende in freie Fläche setzen (Kurven, Bilder und Labels meiden), falls nicht verschoben."""
        self._own_texts()
        if self.legend is None or self.layout.get("legend"):
            return
        hit = self._legend_spot()
        if hit is None:                                  # Notlösung: über den Kurven
            self._fallback = True
            hit = self._legend_spot(over_curves=True)
        if hit is not None:
            self.legend.set_loc(tuple(hit))

    def _legend_spot(self, over_curves=False):
        """Freie Stelle für die Legende -> (x, y) in Achsenbruchteilen oder None; over_curves: Notlösung."""
        rend = self._renderer()
        fs = FreeSpace()
        fs.block_below(self._envelope(fs.n))
        for r in self._extra_blocks(rend):
            fs.block_rect(*r)
        for a in self.axes_items.values():
            fr = getattr(a, "_frame", None)
            bb = fr.get_window_extent(rend) if fr is not None else a.get_tightbbox(rend)
            fs.block_rect(*self._measure_af(bb))
        for ann in self.ann_items.values():
            fs.block_rect(*self._measure_af(ann.get_window_extent(rend)))
        _, _, w, h = self._measure_af(self.legend.get_window_extent(rend))
        return fs.find(w, h, corner_score("top-right"), over_curves=over_curves)

    # -- Hauptplot -----------------------------------------------------------
    def _main(self):
        cfg, ax = self.cfg, self.ax
        xs = np.concatenate([s["x"] for s in self.spectra])
        xlim = cfg["xlim"] or (xs.min(), xs.max())
        ylim = cfg["ylim"] or (0, cfg["max_abs_fit"])
        if cfg["baseline_nm"] is None and ylim[0] == 0 and not cfg.get("ylim_own"):    # ohne Korrektur liegt der Nullpunkt oft leicht darunter
            ylim = (axis_floor(self.spectra, xlim), ylim[1])
        ramp = conc_ramp([s["c"] for s in self.spectra]) if cfg.get("conc_colors") else {}
        named = set()
        for s in self.spectra:
            # Kurven geometrisch an den Achsengrenzen kappen statt per Clip-Pfad:
            # manche SVG-Renderer (MuPDF, evtl. Word) ignorieren Clip-Pfade
            cx, cy = clip_polyline(s["x"], s["y"], xlim, ylim)
            c = s.get("c")
            label = f"{c:g} {unit_math(cfg['conc_unit'])}" if cfg.get("conc_legend") and c not in named else "_"
            named.add(c)
            # eigene Farbe der Messung vor dem Farbverlauf nach Konzentration, sonst die Linienfarbe
            ax.plot(cx, cy, color=s.get("color") or ramp.get(c) or cfg["line_color"], label=label,
                    lw=cfg["line_width"], solid_joinstyle="round", solid_capstyle="butt")
        ax.set_xlim(xlim)
        ax.set_ylim(ylim)
        ax.set_xlabel(fmt_text(cfg["xlabel"], cfg), fontsize=axis_title_size(cfg))
        ax.set_ylabel(fmt_text(cfg["ylabel"], cfg), fontsize=axis_title_size(cfg))
        ax.minorticks_on()
        ax.tick_params(which="both", direction=cfg["tick_direction"], top=False, right=False)
        set_tick_size(cfg, ax)
        sc = cfg.get("scale", 1.0)
        ax.tick_params(which="major", length=6 * sc, width=max(0.6, sc))
        ax.tick_params(which="minor", length=3 * sc, width=max(0.5, 0.8 * sc))
        if not cfg["frame"]:
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
        own_ticks(ax, xlim, ylim, cfg)
        own_numbers(ax, cfg)
        energy_draw.draw(self)                             # zweite x-Achse (cfg["energy_axis"])

    def _own_texts(self):
        """Eigene Texte (Achsentitel, Legende, Inset, Farbskala; core.figtexts) vor dem Einpassen und Platzieren, damit
        ihre Größe zählt; ohne `text_over` nichts (Bild unverändert). Der Tab setzt sie nach dem Zeichnen noch einmal."""
        if self.cfg.get("text_over"):
            from elucida.core import figtexts
            figtexts.apply(self.fig, self, self.cfg["text_over"], self.cfg)

    def _wrap_ylabel(self, rend, fh):
        """Zu langer y-Titel: zwei Zeilen statt abgeschnitten (Bildhöhe) bzw. in einem Feld der Zusammenstellung statt über
        dem Buchstaben (Achsenhöhe). Umbruch vor der Einheit, sonst an der Mitte; nie in einer Formel ($…$)."""
        lab = self.ax.yaxis.label
        text = lab.get_text()
        if not text or "\n" in text or not lab.get_visible():
            return
        room = fh
        if self.cfg.get("in_panel"):
            xb = self.ax.xaxis.get_tightbbox(rend)
            room -= max(0.0, self.ax.get_window_extent(rend).y0 - xb.y0) if xb is not None else 0.0
        size = lab.get_window_extent(rend).height
        if size <= room:
            return
        cuts = [i for i, ch in enumerate(text) if ch == " " and text[:i].count("$") % 2 == 0]
        if not cuts:
            return
        longest = lambda i: max(i, len(text) - i - 1)        # noqa: E731
        unit = next((i for i in cuts if text[i + 1:i + 2] == "[" and longest(i) / len(text) * size <= room), None)
        i = unit if unit is not None else min(cuts, key=longest)
        lab._elu_wrap = (text, text[:i] + "\n" + text[i + 1:])     # figtexts: der Umbruch gehört nicht zum Text
        lab.set_text(lab._elu_wrap[1])

    def _fit_axes(self, pad_in=0.06):
        """Achse so setzen, dass Achsenbeschriftungen exakt in die Figur passen
        (wichtig bei fester Exportgröße, da dann nicht zugeschnitten wird)."""
        self._own_texts()
        rend = self._renderer()
        fw, fh = self.fig.get_size_inches() * self.fig.dpi
        self._wrap_ylabel(rend, fh)
        tb = self.ax.get_tightbbox(rend)
        ab = self.ax.get_window_extent(rend)
        pad = pad_in * self.fig.dpi
        left = (ab.x0 - tb.x0 + pad) / fw
        bottom = (ab.y0 - tb.y0 + pad) / fh
        right = 1 - (tb.x1 - ab.x1 + pad) / fw
        top = 1 - (tb.y1 - ab.y1 + pad) / fh
        side = self.cfg.get("min_margins")               # Zusammenstellung: Achsen untereinander auf einer Linie (Zoll)
        if side:
            left = max(left, side[0] * self.fig.dpi / fw)
            right = min(right, 1 - side[1] * self.fig.dpi / fw)
        if right - left > 0.3 and top - bottom > 0.3:
            self.ax.set_position([left, bottom, right - left, top - bottom])

    def _af_to_fig(self, x, y):
        disp = self.ax.transAxes.transform((x, y))
        return self.fig.transFigure.inverted().transform(disp)

    def _fig_to_af(self, x, y):
        disp = self.fig.transFigure.transform((x, y))
        return self.ax.transAxes.inverted().transform(disp)

    def _set_axes_af(self, a, x, y, w, h):
        x0, y0 = self._af_to_fig(x, y)
        x1, y1 = self._af_to_fig(x + w, y + h)
        a.set_position([x0, y0, x1 - x0, y1 - y0])
        a._af = (x, y, w, h)                             # zum Festhalten an genau dieser Stelle (_place_checked)

    # -- Inset ---------------------------------------------------------------
    def _inset(self):
        icfg = self.cfg["inset"]
        if not icfg["show"]:
            return
        self._legend_labels = []
        self._inset_legend = None
        fits = [r for r in self.results if r["fit"] and not r.get("hidden")]
        if not fits:
            return
        iax = self.fig.add_axes([0, 0, 0.1, 0.1])
        fs, fs_num, fs_leg, tfs, grow = inset_sizes(self.cfg)
        self.inset_size = size = icfg["size"] if grow is None else \
            [min(v * grow, max(v, top)) for v, top in zip(icfg["size"], self.INSET_MAX)]     # größere Schrift braucht Platz
        self._inset_own = None if grow is None else tfs
        self._set_axes_af(iax, 0.5, 0.5, *size)
        cols = icfg["colors"]
        d = self.cfg["path_length_cm"]
        for i, r in enumerate(fits):
            col = cols[i % len(cols)]
            mark = r.get("shoulder") and self.cfg["labels"].get("mark_shoulders")
            base = f"{fmt_lam(r['lam'])} nm" + (" (sh)" if mark else "")
            with_r2 = f"{base}   $R^2$ = {r2_text(r['fit']['r2'])}" if r["fit"] else base
            self._legend_labels.append((base, with_r2))
            # R² nur in der Legende, wenn es nicht schon in der Inset-Tabelle steht
            lbl = with_r2 if (self.cfg["r2_mode"] == "legend" and not icfg["table"]) else base
            if r["used"]:
                c, A = np.array(r["used"]).T
                iax.plot(c, A / d, "s", color=col, ms=max(2.5, 4 * self.cfg.get("scale", 1.0)),
                         label=lbl, zorder=3)
            if icfg["show_excluded"] and r["excluded"]:
                c, A = np.array(r["excluded"]).T
                iax.plot(c, A / d, "s", mfc="none", color=col,
                         ms=max(2.5, 4 * self.cfg.get("scale", 1.0)), zorder=3)
            ft = r["fit"]
            if ft and r["used"]:
                cc = np.array([c for c, _ in r["used"]])
                xx = np.array([cc.min(), cc.max()])
                iax.plot(xx, ft["slope"] * xx + ft["intercept"], "-", color=col, lw=0.9, zorder=2)
        iax.set_xlabel(fmt_text(icfg["xlabel"] or f"c [{unit_math(self.cfg['conc_unit'])}]", self.cfg), fontsize=fs,
                       labelpad=1)
        iax.set_ylabel(fmt_text(icfg["ylabel"], self.cfg), fontsize=fs, labelpad=1)
        iax.tick_params(labelsize=fs_num, direction="out", length=3, pad=1.5)
        iax.set_ylim(bottom=0)
        iax.set_xlim(left=0)
        self._inset_legend = iax.legend(fontsize=fs_leg, loc="best", frameon=True, fancybox=False,
                   edgecolor="0.3", handletextpad=0.2, borderpad=0.3, labelspacing=0.2,
                   handlelength=1.0)
        if icfg["table"]:
            cu = self.cfg["conc_unit"]
            rows = []
            for r in fits:
                ft = r["fit"]
                s, se = fmt_ve(ft["slope"], ft["se_slope"])
                b, be = fmt_ve(ft["intercept"], ft["se_intercept"])
                rows.append([fmt_lam(r["lam"]), f"{s} ± {se}" if se else s,
                             f"{b} ± {be}" if be else b, r2_text(ft['r2'])])
            header = [fmt_text(h, self.cfg) for h in
                      ("λ [nm]", f"slope [cm$^{{-1}}$ {unit_math(cu, inverse=True)}]", r"intercept [cm$^{-1}$]", "R$^2$")]
            h_in = self.fig.get_size_inches()[1] * self.ax.get_position().height * size[1]
            row_h = tfs * 1.55 / 72 / h_in
            nrow = len(rows) + 1
            tab = iax.table(cellText=rows, colLabels=header, cellLoc="center",
                            bbox=[0, 1.04, 1, nrow * row_h])
            tab.auto_set_font_size(False)
            tab.set_fontsize(tfs)
            for (ri, ci), cell in tab.get_celld().items():
                cell.set_linewidth(0.4)
                cell.PAD = 0.02
                if ri == 0:
                    cell.set_facecolor("#eeeeee")
            tab.auto_set_column_width(list(range(4)))
            self._inset_table = tab
        self.axes_items["inset"] = iax

    INSET_MAX = (0.55, 0.5)              # so groß wird das Inset durch eine eigene Schriftgröße höchstens (Achsenbruchteile)

    def _inset_x(self, x, aw):
        """Verschobenes Inset, das breiter werden musste: nicht über den rechten Rand."""
        return x if getattr(self, "_inset_own", None) is None or x > 1 else max(0.0, min(x, 0.99 - aw))

    def _inset_room(self, aw, ah):
        """Eigene Schriftgröße: Inset mindestens so breit wie seine Tabelle, deren Zeilen so hoch wie die Schrift -> (aw, ah).
        Ohne eigene Größe unverändert."""
        tab = self._inset_table
        if getattr(self, "_inset_own", None) is None or tab is None or not tab.get_visible():
            return aw, ah
        rend, cols, rows = self._renderer(), {}, 0
        for (r, c), cell in tab.get_celld().items():
            cols[c] = max(cols.get(c, 0.0), cell.get_text().get_window_extent(rend).width)
            rows = max(rows, r + 1)
        h_in = self.fig.get_size_inches()[1] * self.ax.get_position().height * ah
        tab._bbox = [0, 1.04, 1, rows * self._inset_own * 1.55 / 72 / h_in]
        return max(aw, 1.1 * sum(cols.values()) / self.ax.bbox.width), ah

    # -- Labels --------------------------------------------------------------
    def label_text(self, key, auto, ident=None):
        """Eigener Text / im Bild ausgeblendet aus cfg["label_over"] (Karte „Beschriftungen im Bild“); merkt jedes Label
        mit seinem automatischen Text in `label_rows` (auch ausgeblendete, für die Karte). -> Text oder None (ausgeblendet).
        Tabelle, SI, Excel und Bildunterschrift benutzen nie den Text eines Labels: sie behalten die berechneten Werte.
        ident: Kennung für Schlüssel, die nur durchzählen (EPR `label_epr_<k>`): ein Eintrag mit anderer Kennung gehört
        zu einem anderen Label (eines davor wurde entfernt) und gilt nicht."""
        # shortcut: overrides hang on the label key, which mostly contains the measured value (λ, E, m/z); after a
        # baseline/peak change that key is gone and its override is silently ignored. Keys without a value
        # (fluorescence, H-Cell cycles) keep their override across data changes, so the hint compares against the
        # current automatic text on every render. Upgrade to matching by nearest position if users lose their texts often.
        o = (self.cfg.get("label_over") or {}).get(key)
        o = o if isinstance(o, dict) and o.get("id", ident) == ident else {}
        text = o.get("text") if isinstance(o.get("text"), str) and label_text_ok(o["text"]) else None
        self.__dict__.setdefault("label_rows", []).append(
            {"key": key, "auto": auto, "text": text, "hidden": bool(o.get("hidden")), "id": ident})
        return None if o.get("hidden") else auto if text is None else text

    def _labels(self):
        lcfg = self.cfg["labels"]
        if not lcfg["show"]:
            return
        lo, hi = self.ax.get_xlim()
        shown = [r for r in self.results if r["fit"] and not r.get("hidden") and lo <= r["lam"] <= hi]
        # Indizes über alle Banden im Bild, auch im Bild ausgeblendete Labels: die Bande bleibt in Tabelle und SI
        num = {id(r): i for i, r in enumerate(sorted(shown, key=lambda r: r["lam"]), 1)}
        for r in shown:
            v, e = fmt_ve(r["eps"], r["eps_err"], lcfg["eps_digits"], eps_max_decimals(self.cfg))
            eps = f"({v} ± {e})" if (lcfg["show_error"] and e) else v
            sym, unit = coeff_symbol_unit(self.cfg)
            sh = " (sh)" if (r.get("shoulder") and lcfg.get("mark_shoulders")) else ""
            ix = f"$_{{{num[id(r)]}}}$" if lcfg.get("index") else ""
            txt = f"λ{ix} =  {fmt_lam(r['lam'])} nm{sh}\n{sym}{ix} =  {eps} {unit}"
            if self.cfg["r2_mode"] == "label":
                txt += f"\n$R^2$ =  {r2_text(r['fit']['r2'])}"
            txt = self.label_text(f"label_{r['lam']:g}", txt)
            if txt is None:
                continue
            ann = self.ax.annotate(fmt_text(txt, self.cfg, label=True), xy=(r["lam"], 0), xycoords="data",
                                   xytext=(0.5, 0.5), textcoords="axes fraction",
                                   ha="left", va="bottom", linespacing=1.4, annotation_clip=False,
                                   zorder=5, **label_kw(self.cfg))
            ann._near = True                             # λ-Label: knapp über seinem Maximum (Entscheidung 130)
            self.ann_items[f"label_{r['lam']:g}"] = ann

    # -- Bilder --------------------------------------------------------------
    STRUCT_MAX = 0.45    # breiter als so viel der Achse macht der Bildstil eine Struktur nie

    def _struct_grow(self, ax_bb):
        """Bildstil der SI (cfg["struct_pt"]): alle Strukturen im Bild gemeinsam so weit vergrößern, dass ihre Atomsymbole die
        genannte Schrift erreichen. Eine gespeicherte Lage gilt dann nicht mehr (sie gehört zur kleineren). Ist kein Platz, setzt
        `_place` sie wie immer kleiner; die Prüfung der SI misst das. -> Faktor ≥ 1"""
        want, grow, top = self.cfg.get("struct_pt"), 1.0, 1e-9
        structs = [im for im in self.cfg["images"] if str(im.get("id", "")).startswith("struktur")]
        if not want or not structs:
            return 1.0
        for im in structs:
            asset = im["_asset"] = im.get("_asset") or load_asset(im, self.cfg)
            frac, w = IMG.structure_font(asset), float(im.get("width", 0.18))
            saved = self.layout.get("image_" + str(im["id"]))
            if saved and len(saved) == 4 and not im.get("keep_width"):
                w = im["width"] = float(saved[2])
            top = max(top, w)
            if frac:
                grow = max(grow, want / (frac * w * ax_bb.width / self.fig.dpi * 72))
        grow = max(1.0, min(grow, self.STRUCT_MAX / top))
        if grow > 1.02:
            self.layout = {k: v for k, v in self.layout.items() if k not in {"image_" + str(im["id"]) for im in structs}}
            return grow
        return 1.0

    def _images(self):
        ax_bb = self.ax.get_window_extent()
        grow = self._struct_grow(ax_bb)
        for im in self.cfg["images"]:
            asset = im.get("_asset") or load_asset(im, self.cfg)
            arr = asset["rgba"]
            w = float(im.get("width", 0.18))
            if str(im.get("id", "")).startswith("struktur"):
                w *= grow
            h = w * arr.shape[0] / arr.shape[1] * ax_bb.width / ax_bb.height
            if "height" in im:
                h = float(im["height"])
                w = h * arr.shape[1] / arr.shape[0] * ax_bb.height / ax_bb.width
            a = self.fig.add_axes([0, 0, 0.1, 0.1])
            a.imshow(arr, interpolation="antialiased", interpolation_stage="rgba", aspect="auto")
            a.set_axis_off()
            a._img_wh = (w, h)
            a._vector = (asset["pdf"], asset["clip"]) if asset.get("pdf") else None
            a._photo = asset.get("photo")                # Foto: im dunklen Canvas unverändert (canvas_theme)
            a._struct_font = IMG.structure_font(asset) if self.cfg.get("struct_pt") else None
            self._set_axes_af(a, 0.5, 0.5, w, h)
            a._frame = None
            frame = im.get("frame", self.cfg.get("structure_frame") and str(im.get("id", "")).startswith("struktur"))
            if frame:
                sc = self.cfg.get("scale", 1.0)
                a._frame = self.fig.add_artist(_ImageFrame(a, pad_pt=6 * sc, radius_pt=8 * sc,
                                                           lw=max(0.6, 0.9 * sc)))
            iid = im.get("id") or Path(im["file"]).stem
            self.axes_items[f"image_{iid}"] = a
            im["_id"] = f"image_{iid}"

    # -- automatische Platzierung --------------------------------------------
    def _envelope(self, n):
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        fine = np.linspace(0, 1, 4 * n)
        xd = x0 + fine * (x1 - x0)
        env = np.full(fine.shape, -np.inf)
        for s in self.spectra:
            x, y = np.asarray(s["x"], float), np.asarray(s["y"], float)
            ok = np.isfinite(x) & np.isfinite(y)
            x, y = x[ok], y[ok]
            if len(x) < 2:
                continue
            # dichter als das Raster (verrauschte EPR-Spektren, 60 000 Punkte): Abtasten an 4·n Stellen ließ die
            # Rauschspitzen durchrutschen, die Fläche galt als frei und die Legende lag über den Kurven
            dense = np.count_nonzero((x >= min(x0, x1)) & (x <= max(x0, x1))) > len(fine)
            if np.all(np.diff(x) > 0) and not dense:
                yi = np.interp(xd, x, y, left=-np.inf, right=-np.inf)
            else:
                # nicht monoton (z. B. CV mit Hin- und Rücklauf, absteigende Wellenlängen): Maximum je Abschnitt
                yi = np.full(fine.shape, -np.inf)
                k = np.round((x - x0) / (x1 - x0) * (len(fine) - 1)).astype(int)
                inside = (k >= 0) & (k < len(fine))
                np.maximum.at(yi, k[inside], y[inside])
                got = np.isfinite(yi)
                if got.sum() >= 2:                       # Lücken im Datenbereich überbrücken
                    lo, hi = np.flatnonzero(got)[[0, -1]]
                    span = np.arange(lo, hi + 1)
                    yi[span] = np.interp(span, np.flatnonzero(got), yi[got])
            env = np.maximum(env, (yi - y0) / (y1 - y0))
        env = np.clip(env, -1, 1).reshape(n, 4).max(1)
        env = np.maximum.reduce([env, np.roll(env, 1), np.roll(env, -1)])
        return env + 0.02

    def _measure_af(self, bb):
        inv = self.ax.transAxes.inverted()
        (x0, y0), (x1, y1) = inv.transform([[bb.x0, bb.y0], [bb.x1, bb.y1]])
        return x0, y0, x1 - x0, y1 - y0

    def _frame_pad(self, a):
        """Rand eines Bildrahmens in Achsenbruchteilen (0, wenn das Bild keinen Rahmen hat)."""
        fr = getattr(a, "_frame", None)
        if fr is None:
            return 0.0, 0.0
        p = (fr._pad_pt * self.fig.dpi + fr.get_linewidth() * self.fig.dpi) / 72
        ab = self.ax.get_window_extent()
        return p / ab.width, p / ab.height

    def _line_mask(self, n, pad=3):
        """Raster [iy, ix] der Kurvenlinien selbst (mit `pad` Zellen Abstand) statt der Fläche unter der Hülle: für
        Bilder mit "between" (Struktur im Stapel neben ihrer eigenen Kurve, auch unterhalb der obersten)."""
        x0, x1 = self.ax.get_xlim()
        y0, y1 = self.ax.get_ylim()
        mask = np.zeros((n, n), bool)
        for s in self.spectra:
            x, y = np.asarray(s["x"], float), np.asarray(s["y"], float)
            ok = np.isfinite(x) & np.isfinite(y)
            fx, fy = (x[ok] - x0) / ((x1 - x0) or 1.0) * n, (y[ok] - y0) / ((y1 - y0) or 1.0) * n
            if len(fx) < 2:
                continue
            arc = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(fx), np.diff(fy)))])
            if not np.all(np.diff(arc) > 0):                 # doppelte Punkte: Bogenlänge muss steigen
                keep = np.concatenate([[True], np.diff(arc) > 0])
                fx, fy, arc = fx[keep], fy[keep], arc[keep]
            t = np.linspace(0.0, arc[-1], int(min(400000, max(2, arc[-1] * 2))))   # halbe Zelle je Schritt
            ix, iy = np.floor(np.interp(t, arc, fx)).astype(int), np.floor(np.interp(t, arc, fy)).astype(int)
            inside = (ix >= 0) & (ix < n) & (iy >= 0) & (iy < n)
            mask[iy[inside], ix[inside]] = True
        out = mask.copy()
        for dy in range(-pad, pad + 1):                      # um `pad` Zellen aufweiten
            for dx in range(-pad, pad + 1):
                sl_to = (slice(max(0, dy), n + min(0, dy)), slice(max(0, dx), n + min(0, dx)))
                sl_from = (slice(max(0, -dy), n + min(0, -dy)), slice(max(0, -dx), n + min(0, -dx)))
                out[sl_to] |= mask[sl_from]
        return out

    def _extra_blocks(self, rend):
        """Weitere feste Flächen (Achsenbruchteile), die Labels/Inset/Bilder meiden sollen."""
        return []

    def _renderer(self):
        # eigener Agg-Renderer mit fig.dpi: unabhängig von GUI-Backend/HiDPI-Skalierung
        from matplotlib.backends.backend_agg import RendererAgg
        w, h = self.fig.get_size_inches() * self.fig.dpi
        return RendererAgg(int(w), int(h), self.fig.dpi)

    _near_on, _near_hits, _fallback, _pin, _near_possible, _log_elem = False, set(), False, None, False, False

    def _fixed_labels(self):
        out = {f"label_{float(k):g}": v for k, v in (self.cfg["labels"].get("pos") or {}).items()}
        out.update(getattr(self, "_extra_pos", {}))       # eigene Labels: feste Stelle, vor allem anderen reserviert
        return out

    def _extra_labels(self):
        """Eigene Labels (cfg["extra_labels"], Karte „Beschriftungen im Bild“): freier Text an fester Stelle in
        Achsenbruchteilen (Unterkante links; gleich für jede Exportgröße), über `_fixed_labels` vor den automatischen
        Elementen reserviert. Auch ausgeblendete stehen in `label_rows` (für die Karte)."""
        self._extra_pos = {}
        for e in self.cfg.get("extra_labels") or ():
            key = f"xlab_{e['id']}"
            text = e.get("text") if isinstance(e.get("text"), str) else ""
            self.__dict__.setdefault("label_rows", []).append(
                {"key": key, "auto": "", "text": text, "hidden": bool(e.get("hidden")), "extra": True, "id": None})
            if e.get("hidden") or not text.strip() or not label_text_ok(text):
                continue
            x, y = (min(max(float(e.get(c, 0.5)), 0.0), 1.0) for c in ("x", "y"))
            ann = self.ax.annotate(fmt_text(text, self.cfg, label=True), xy=(x, y), xycoords="axes fraction",
                                   ha="left", va="bottom", linespacing=1.4, annotation_clip=False, zorder=5,
                                   **label_kw(self.cfg))
            ann._extra = True
            self.ann_items[key] = ann
            self._extra_pos[key] = [x, y]

    def _layout_state(self):
        """Lage von Achse(n), Inset, Tabelle und Bildern (Vergleich mit und ohne λ-Labels über dem Maximum)."""
        tab, ax2 = getattr(self, "_inset_table", None), getattr(self, "ax2", None)
        return (self.ax.get_position(original=True).bounds,
                None if ax2 is None else ax2.get_position(original=True).bounds,
                {k: (a.get_position(original=True).bounds, getattr(a, "_img_wh", None)) for k, a in self.axes_items.items()},
                None if tab is None else tab.get_visible(),
                getattr(self, "_inset_beside", False), getattr(self, "_beside_box", None))

    def _set_layout_state(self, st):
        ax, ax2, items, tab, self._inset_beside, self._beside_box = st
        self.ax.set_position(ax)
        if ax2 is not None:
            self.ax2.set_position(ax2)
        for k, (b, wh) in items.items():
            self.axes_items[k].set_position(b)
            if wh is not None:
                self.axes_items[k]._img_wh = wh
        if tab is not None:
            self._inset_table.set_visible(tab)

    def _snapshot(self):
        leg, ileg = self.legend, getattr(self, "_inset_legend", None)
        return (self._layout_state(), {k: (a, tuple(a.get_position())) for k, a in self.ann_items.items()},
                None if leg is None else (leg, leg._loc, leg.get_draggable()),
                None if ileg is None else [t.get_text() for t in ileg.get_texts()], list(self.ax._children))

    def _restore(self, snap):
        """Zustand eines Schnappschusses zurück, ohne neu zu platzieren: Künstler, die ein Durchgang angelegt hat (Pfeil,
        Legende), fallen aus der Achse, die des Schnappschusses kommen in derselben Reihenfolge zurück."""
        st, anns, leg, ileg, children = snap
        self._set_layout_state(st)
        for t, txt in zip(self._inset_legend.get_texts() if ileg is not None else (), ileg or ()):
            t.set_text(txt)
        self.ax._children[:] = children                  # nicht remove(): das koppelt den Künstler von der Achse ab
        self.ann_items.clear()
        for k, (a, p) in anns.items():
            a.set_position(p)
            self.ann_items[k] = a
        if self.legend is not None and (leg is None or self.legend is not leg[0]):
            self.legend.set_draggable(False)
        self.legend = self.ax.legend_ = None if leg is None else leg[0]
        if leg is not None:
            leg[0]._set_loc(leg[1])
            if bool(leg[0].get_draggable()) != bool(leg[2]):
                leg[0].set_draggable(bool(leg[2]), use_blit=True, update="loc")
        self.ax.stale = True

    def _near_ok(self, keys):
        """λ-Labels von links nach rechts nach λ geordnet und keins auf der Legende (auch einer gezogenen)?"""
        rend = self._renderer()
        x0, x1 = self.ax.get_xlim()
        bbs = [self.ann_items[k].get_window_extent(rend) for k in
               sorted(keys, key=lambda k: (self.ann_items[k].xy[0] - x0) / (x1 - x0))]
        if not all(a.x0 + a.width / 2 < b.x0 + b.width / 2 for a, b in zip(bbs, bbs[1:])):
            return False
        lb = self.legend.get_window_extent(rend) if self.legend is not None else None
        return lb is None or not any(b.overlaps(lb) for b in bbs)

    @staticmethod
    def _same(a, b):
        if isinstance(a, dict):
            return isinstance(b, dict) and a.keys() == b.keys() and all(Figure._same(a[k], b[k]) for k in a)
        if isinstance(a, (tuple, list)):
            return isinstance(b, (tuple, list)) and len(a) == len(b) and all(map(Figure._same, a, b))
        if isinstance(a, float) and isinstance(b, float):
            return abs(a - b) < 1e-9
        return a == b

    def _place_checked(self, run):
        """run() setzt alles (Labels, Inset, Bilder, Legende, Pfeil). Erst bisherig; dann (Entscheidung 138) mit Inset,
        Tabelle, Struktur und Foto an genau dieser Stelle (wie gespeichert) die λ-Labels knapp über ihr Maximum.
        Behalten nur, wenn sie nach λ geordnet sind und nicht auf der Legende liegen und Legende, Pfeil und Labels ohne
        Notlösung frei Platz fanden – sonst zurück zum bisherigen Ergebnis (ohne dritten Durchgang)."""
        self._own_texts()
        fixed = self._fixed_labels()
        auto = [k for k, a in self.ann_items.items() if getattr(a, "_near", False) and getattr(a, "_anchor_y", None)
                is None and not (self.layout.get(k) or fixed.get(k))]
        if not auto:
            return run()
        global LOG
        keep_log, lines, near_lines = LOG, [], []
        start = self._snapshot()
        try:
            LOG = lambda m: lines.append((self._log_elem, m))
            self._near_possible = False
            run()
            old = self._snapshot()
            # Achse schmaler (Inset oder Legende daneben): so nicht festzuhalten -> bisherig
            if self._near_possible and self._same(old[0][:2], start[0][:2]) and not old[0][4]:
                pin = {k: a._af for k, a in self.axes_items.items() if getattr(a, "_af", None)}
                self._restore(start)
                self._set_layout_state(old[0])           # Tabelle, Bildgrößen wie bisher
                for t, txt in zip(self._inset_legend.get_texts() if old[3] is not None else (), old[3] or ()):
                    t.set_text(txt)
                LOG = lambda m: near_lines.append((self._log_elem, m))
                self._near_on, self._near_hits, self._fallback, self._pin = True, set(), False, pin
                try:
                    run()
                    ok = (not self._fallback and self._near_ok(auto) and self._same(self._layout_state(), old[0]))
                except _NoNear:                          # kein Label passt über sein Maximum: Rest sparen
                    ok = False
                except Exception:                        # Fehler im neuen Durchgang: Abbildung bleibt die bisherige
                    traceback.print_exc()
                    ok = False
                if ok:
                    self._set_layout_state(old[0])       # exakt wie bisher (Rundung beim Festhalten)
                    # Inset/Tabelle/Bilder stammen aus dem bisherigen Durchgang (festgehalten): deren Meldungen von dort
                    lines = [x for x in lines if x[0]] + [x for x in near_lines if not x[0]]
                else:
                    self._restore(old)
        finally:
            self._near_on, self._pin, self._log_elem, LOG = False, None, False, keep_log
        for _, msg in lines:
            log(msg)

    def _place(self):
        fig, ax = self.fig, self.ax
        rend = self._renderer()
        self._rend = rend
        self._log_elem = False                           # Meldungen zu Inset/Tabelle/Bildern (für _place_checked)
        fs = FreeSpace()
        env = self._envelope(fs.n)
        fs.block_below(env)
        for r in self._extra_blocks(rend):
            fs.block_rect(*r)
        lay = self.layout if self._pin is None else {**self._pin, **self.layout}
        warn_over = []

        def find(key, w, h, score):
            hit = fs.find(w, h, score)
            if hit is None:
                hit = fs.find(w, h, score, over_curves=True)
                if hit is not None:
                    warn_over.append(key)
            return hit

        # 0) Alles mit gespeicherter (oder fester) Position zuerst eintragen. Sonst kann ein neu
        #    hinzugekommenes Element (z. B. eine Bande, die erst jetzt genug Fitpunkte hat) genau auf
        #    einem gespeicherten landen, weil dieses erst später in der Schleife eingetragen würde.
        x0, x1 = ax.get_xlim()
        fixed_lbl = self._fixed_labels()
        for key, ann in self.ann_items.items():
            pos = lay.get(key) or fixed_lbl.get(key)
            if pos:
                ann.set_position(tuple(pos[:2]))
                fs.block_rect(*self._measure_af(ann.get_window_extent(rend)))
        if "inset" in self.axes_items:
            icfg0 = self.cfg["inset"]
            ipos = lay.get("inset") or (icfg0["pos"] if isinstance(icfg0["pos"], (list, tuple)) else None)
            if ipos:
                iax = self.axes_items["inset"]
                aw0, ah0 = self._inset_room(*((ipos[2], ipos[3]) if len(ipos) == 4 else self.inset_size))
                self._set_axes_af(iax, self._inset_x(ipos[0], aw0), ipos[1], aw0, ah0)
                fs.block_rect(*self._measure_af(iax.get_tightbbox(rend)))
        for im in self.cfg["images"]:
            a = self.axes_items.get(im.get("_id", ""))
            ppos = lay.get(im.get("_id", "")) or (im.get("pos") if isinstance(im.get("pos"), (list, tuple)) else None)
            if a is not None and ppos:
                w0, h0 = a._img_wh
                if len(ppos) == 4 and not im.get("keep_width"):
                    w0, h0 = ppos[2], ppos[2] * (h0 / w0 if w0 else 1.0)
                px, py = self._frame_pad(a)
                fs.block_rect(ppos[0] - px, ppos[1] - py, w0 + 2 * px, h0 + 2 * py)

        # 1) Labels: sie gehören an ihre Bande, alles andere ist verschiebbar. Nicht gespeicherte Bandenlabels
        #    geordnet (Nutzerwunsch): eine Reihe auf gleicher Höhe, sonst ein Block untereinander, sonst einzeln
        ordered = self._place_labels_ordered(
            [k for k, a_ in self.ann_items.items() if not (lay.get(k) or fixed_lbl.get(k))
             and getattr(a_, "_anchor_y", None) is None], fs, env, rend)
        spots = self._spots_off_lines([k for k, a_ in self.ann_items.items() if getattr(a_, "_off_lines", False)
                                       and a_._anchor_y is not None and not (lay.get(k) or fixed_lbl.get(k))], fs, rend)
        for key, ann in self.ann_items.items():
            if key in ordered:
                continue
            _, _, bw, bh = self._measure_af(ann.get_window_extent(rend))
            pos = lay.get(key) or fixed_lbl.get(key)
            if pos is None:
                lam = ann.xy[0]
                axn = (lam - x0) / (x1 - x0)
                ay = getattr(ann, "_anchor_y", None)       # Label gehört zu einer Kurve (z. B. gestapelte CVs)
                if ay is not None:
                    pos = spots.get(key) or self._curve_spot(ann, rend)[:2]
                else:
                    ayn = min(1.0, float(env[min(fs.n - 1, max(0, int(axn * fs.n)))]))
                    pos = find(key, bw, bh, anchor_score(axn, ayn))
                    if pos is None:
                        self._fallback = True
                        pos = (min(axn, 1 - bw), 1 - bh)
            ann.set_position(tuple(pos))
            fs.block_rect(pos[0], pos[1], bw, bh)

        # 2) Inset: ggf. verkleinern, notfalls ohne Tabelle
        self._log_elem = True
        if "inset" in self.axes_items:
            iax = self.axes_items["inset"]
            icfg = self.cfg["inset"]
            fixed = icfg["pos"] if isinstance(icfg["pos"], (list, tuple)) else None
            pos = lay.get("inset") or fixed
            aw, ah = self.inset_size
            if pos is None and self._inset_beside:
                self._put_beside(iax)
            elif pos is None:
                tries = [(1.0, True), (1.0, False), (0.85, False), (0.7, False)]
                for f, tab in tries:
                    if not tab and self._inset_table is not None:
                        self._inset_table.set_visible(False)
                        self._legend_r2(True)          # Tabelle weg -> R² zurück in die Legende
                    self._set_axes_af(iax, 0.5, 0.5, *self._inset_room(aw * f, ah * f))
                    dx, dy, tw, th = self._axes_tight(iax, rend)
                    hit = fs.find(tw, th, corner_score(icfg["prefer"]))
                    if hit:
                        break
                if hit:
                    aw, ah = self._inset_room(aw * f, ah * f)
                    if f < 1 or not tab:
                        log("  " + T("inset_shrunk", f=f, tab="" if tab else T("without_table")))
                else:                                  # nirgends frei: nie über die Kurven (Nutzerwunsch), sondern
                    if not self._inset_beside:         # rechts neben die Achse, die dafür schmaler wird
                        self._make_room_right(iax, rend, aw * 0.85, min(0.7, ah * 1.5))   # Höhe ist frei
                        return self._place()           # alles neu, Labels jetzt in der schmaleren Achse
                    self._put_beside(iax)
                    pos = None
                if hit:
                    pos = (hit[0] - dx, hit[1] - dy)
            else:
                if len(pos) == 4:
                    aw, ah = pos[2], pos[3]
                aw, ah = self._inset_room(aw, ah)
                pos = (self._inset_x(pos[0], aw), pos[1])
                self._set_axes_af(iax, 0.5, 0.5, aw, ah)
            if pos is not None:
                dx, dy, tw, th = self._axes_tight(iax, rend)
                self._set_axes_af(iax, pos[0], pos[1], aw, ah)
                fs.block_rect(pos[0] + dx, pos[1] + dy, tw, th)

        # 3) Bilder (schrumpfen, falls nicht genug Platz)
        lines = None
        for im in self.cfg["images"]:
            key = im["_id"]
            a = self.axes_items[key]
            w, h = a._img_wh
            px, py = self._frame_pad(a)
            pos = lay.get(key) or (im.get("pos") if isinstance(im.get("pos"), (list, tuple)) else None)
            if pos is None:
                hit = None
                if im.get("between") and lines is None:
                    lines = self._line_mask(fs.n)
                # "fixed": Strukturen im gemeinsamen Maßstab schrumpfen nicht einzeln (sonst ungleich groß). "air": Abstand zu
                # Kurven und Text (Anteil der Achsenbreite), so weit wie möglich; ohne ihn klebt das Bild an einer Bande
                k = ax.bbox.width / ax.bbox.height
                for f, air in [(f, a_) for f in ((1.0,) if im.get("fixed") else (1.0, 0.9, 0.8, 0.7, 0.6, 0.5))
                               for a_ in ((im["air"], im["air"] / 2, 0.0) if im.get("air") else (0.0,))]:
                    hit = fs.find(w * f + 2 * (px + air), h * f + 2 * (py + air * k), corner_score(im.get("prefer", "auto")),
                                  curves=lines if im.get("between") else None)
                    if hit:
                        hit = (hit[0] + air, hit[1] + air * k)
                        if f < 1:
                            log("  " + T("image_shrunk", key=key, f=f))
                        w, h = w * f, h * f
                        break
                hit = hit or find(key, w + 2 * px, h + 2 * py, corner_score(im.get("prefer", "auto")))
                pos = (hit[0] + px, hit[1] + py) if hit else (0.5, 0.5)
            else:
                if len(pos) == 4 and not im.get("keep_width"):   # keep_width: Größe kommt vom Tab (gemeinsamer Maßstab)
                    # nur die Breite übernehmen; die Höhe folgt immer aus dem Seitenverhältnis des Bildes
                    # (sonst Verzerrung, wenn sich Bild oder Achsengröße geändert haben)
                    ratio = h / w if w else 1.0
                    w = pos[2]
                    h = w * ratio
                pos = pos[:2]
            self._set_axes_af(a, pos[0], pos[1], w, h)
            fs.block_rect(pos[0] - px, pos[1] - py, w + 2 * px, h + 2 * py)

        self._log_elem = False
        for k in warn_over:
            log("  " + T("no_space", key=k))
        self._fallback = self._fallback or bool(warn_over)
        self.check_overlaps()

    def _curve_spot(self, ann, rend):
        """Üblicher Platz eines Labels an seiner Kurve (`_anchor_y`): über, unter oder neben dem Peak.
        -> (x, y, Breite, Höhe, Peakhöhe) in Achsenbruchteilen."""
        _, _, bw, bh = self._measure_af(ann.get_window_extent(rend))
        (x0, x1), (y0, y1) = self.ax.get_xlim(), self.ax.get_ylim()
        axn = (ann.xy[0] - x0) / (x1 - x0)
        # direkt über den Peak dieser Kurve: die Hüllkurve aller Kurven würde die Lücken zwischen gestapelten Kurven
        # sperren und das Label ganz nach oben schieben
        ayn = min(1.0, max(0.0, (ann._anchor_y - y0) / (y1 - y0)))
        side = getattr(ann, "_anchor_side", "above")
        if side == "left":                                   # links neben dem Peak, auf Peakhöhe (wie in CV-Vergleichen)
            px = axn - bw - 0.012
        elif side == "right":
            px = axn + 0.012
        else:
            px = axn - bw / 2
        py = (ayn - 0.35 * bh if side in ("left", "right") else ayn - bh - 0.015 if side == "below" else ayn + 0.015)
        return min(max(px, 0.0), 1 - bw), min(max(py, 0.0), 1 - bh), bw, bh, ayn

    MAX_SHIFT = 0.3      # weiter weg gehört ein Label sichtbar nicht mehr zu seinem Peak

    def _spots_off_lines(self, keys, fs, rend):
        """Labels an Kurven (`_off_lines`) nie auf einer Kurve (auch nicht der Nachbarkurve im Stapel) und nicht auf
        einem anderen Element (Robin 2026-12-22): alle derselben Seite rücken um denselben kleinsten Versatz, damit sie an
        jeder Kurve gleich stehen; geht das nicht, jedes einzeln an die nächste freie Stelle. -> {Schlüssel: (x, y)}"""
        out = {}
        if not keys:
            return out
        lines, n = self._line_mask(fs.n, pad=2), fs.n
        reach = int(self.MAX_SHIFT * n)
        S = np.zeros((n + 1, n + 1))
        S[1:, 1:] = (lines | fs.elems).cumsum(0).cumsum(1)
        dy, dx = np.mgrid[-reach:reach + 1, -reach:reach + 1]
        groups = {}
        for k in keys:
            groups.setdefault(getattr(self.ann_items[k], "_anchor_side", "above"), []).append(k)
        for side, ks in groups.items():
            spots, free = {k: self._curve_spot(self.ann_items[k], rend) for k in ks}, []
            for x, y, bw, bh, ay in spots.values():
                ix, iy = int(x * n) + dx, int(y * n) + dy
                jx, jy = ix + int(math.ceil(bw * n)) + 1, iy + int(math.ceil(bh * n)) + 1
                ok = (ix >= 0) & (iy >= 0) & (jx <= n) & (jy <= n)
                ix, iy, jx, jy = (np.clip(v, 0, n) for v in (ix, iy, jx, jy))
                ok &= S[jy, jx] - S[iy, jx] - S[jy, ix] + S[iy, ix] == 0
                mid = y + dy / n + bh / 2
                free.append((ok, np.hypot(dx, dy) + 0.3 * n * ((mid > ay) if side == "below" else (mid < ay))))
            cost = np.max([c for _, c in free], axis=0)
            both = np.logical_and.reduce([ok for ok, _ in free])
            boxes = [spots[k][:4] for k in ks]
            apart = all(abs(a[0] - b[0]) >= min(a[2], b[2]) or abs(a[1] - b[1]) >= min(a[3], b[3])
                        for i, a in enumerate(boxes) for b in boxes[i + 1:])     # überlagerte Kurven: Peaks fast gleich
            taken = []
            order = sorted(zip(ks, free), key=lambda t: spots[t[0]][1], reverse=side == "below") if not apart else zip(ks, free)
            for k, (ok, c) in order:                          # von den Kurven weg stapeln
                x, y, bw, bh = spots[k][:4]
                for tx, ty, tw, th in taken if not apart else ():
                    ok = ok & ((x + dx / n + bw <= tx) | (x + dx / n >= tx + tw) | (y + dy / n + bh <= ty) | (y + dy / n >= ty + th))
                sc = np.where(both, cost, np.inf) if apart and both.any() else np.where(ok, c, np.inf)
                i = np.unravel_index(np.argmin(sc), sc.shape)
                if not np.isfinite(sc[i]):
                    self._fallback = True
                    i = (reach, reach)
                out[k] = (x + dx[i] / n, y + dy[i] / n)
                taken.append((*out[k], bw, bh))
        return out

    def _legend_r2(self, on):
        leg = getattr(self, "_inset_legend", None)
        if leg is None or self.cfg["r2_mode"] != "legend":
            return
        for txt, (base, with_r2) in zip(leg.get_texts(), self._legend_labels):
            txt.set_text(with_r2 if on else base)

    LABEL_COLUMNS = ()   # Abstand der Labelspalten einer Reihe in Schriftgrößen, mit Vorrang; ε bleibt beim bisherigen (Robin)
    LABEL_GAP = 0.4      # λ-Label über seinem Maximum: Abstand in Labelhöhen (Entscheidung 130)
    LABEL_SHIFT = 0.4    # höchstens so weit seitlich (Labelbreiten), die Bande bleibt unter dem Label
    LABEL_RISE = 1.0     # höchstens so weit höher (Labelhöhen): noch „knapp über dem Maximum“

    def _label_near(self, axn, bw, bh, fs, env):
        """Platz knapp über dem eigenen Maximum (Entscheidung 130): mittig über λ, Unterkante = Hülle unter der ganzen
        Labelbreite + LABEL_GAP · Labelhöhe, wenn nötig etwas seitlich oder höher. -> (x, y) oder None."""
        n, m = fs.n, fs.margin
        x_id = min(max(axn - bw / 2, m), 1 - m - bw)
        dxs = sorted(np.linspace(-self.LABEL_SHIFT, self.LABEL_SHIFT, 17) * bw, key=abs)
        for up in np.linspace(0, self.LABEL_RISE, 11) * bh:
            for dx in dxs:
                x = x_id + dx
                if not x <= axn <= x + bw:
                    continue
                i0 = min(n - 1, max(0, int(x * n)))
                y = max(float(env[i0:max(i0 + 1, math.ceil((x + bw) * n))].max()), 0.0) + self.LABEL_GAP * bh + up
                if fs.is_free(x, y, bw, bh):
                    return x, y
        return None

    def _place_labels_ordered(self, keys, fs, env, rend):
        """Labels ordentlich setzen (sortiert nach x der Bande): λ-Labels (`_near`) im Durchgang mit `_near_on` zuerst
        einzeln knapp über ihr Maximum (`_label_near`); die übrigen ab zwei erst als Reihe – alle Oberkanten gleich
        hoch, jedes möglichst über seiner Bande, so hoch wie frei –, sonst als linksbündiger Block untereinander nahe
        den Banden. Nur ganz frei von Kurven und anderen Elementen; sonst nichts (dann Einzelplatzierung). -> gesetzte."""
        x0, x1 = self.ax.get_xlim()
        items = []
        for k in keys:
            ann = self.ann_items[k]
            _, _, bw, bh = self._measure_af(ann.get_window_extent(rend))
            axn = (ann.xy[0] - x0) / (x1 - x0)
            items.append((axn, k, bw, bh))
        items.sort()
        near = set()
        if not self._near_on and not self._near_possible:   # bisheriger Durchgang: passt überhaupt eins? (ohne Inset
            self._near_possible = any(getattr(self.ann_items[k], "_near", False)    # und Bilder: Obermenge)
                                      and self._label_near(axn, bw, bh, fs, env) for axn, k, bw, bh in items)
        for axn, k, bw, bh in items if self._near_on else ():
            hit = getattr(self.ann_items[k], "_near", False) and self._label_near(axn, bw, bh, fs, env)
            if hit:
                self.ann_items[k].set_position(hit)
                gy = self.LABEL_GAP * bh                 # Abstand zum nächsten Label wie zum Maximum (Entscheidung 138)
                gx = gy * self.ax.bbox.height / self.ax.bbox.width
                fs.block_rect(hit[0] - gx, hit[1] - gy, bw + 2 * gx, bh + 2 * gy)
                near.add(k)
        self._near_hits = self._near_hits | near
        if self._near_on and not self._near_hits:
            raise _NoNear
        items = [it for it in items if it[1] not in near]
        if len(items) < 2:
            return near
        # Abstände wachsen mit der Labelschrift (Windows-Bericht 2026-11-20): bei größerer Labelschrift schrumpfte die
        # Lücke relativ zur Schrift (18 pt: 0.18 statt 0.3 Schrifthöhen, zwei λ/ε-Labels lasen sich als eins). Bei der
        # Vorgabegröße genau wie bisher; mehr Abstand verschiebt Blöcke und Bilder und kostet Entscheidung 130 (Robin)
        fs_lbl = max(self.ann_items[it[1]].get_fontsize() for it in items)
        grow = max(1.0, round(fs_lbl / self.cfg["font_size"] / (DEFAULTS["labels"]["font_size"] / DEFAULTS["font_size"]), 6))
        gap_x, gap_y = 0.015 * grow, 0.012 * grow
        em = fs_lbl * self.fig.dpi / 72 / self.ax.bbox.width
        hmax = max(it[3] for it in items)

        def row_xs(gap_x):
            xs, right = [], fs.margin
            for axn, _, bw, _ in items:                  # von links: über der Bande, ohne Überlappung
                x = max(min(axn - bw / 2, 1 - fs.margin - bw), right)
                xs.append(x)
                right = x + bw + gap_x
            if right - gap_x > 1 - fs.margin:            # rechts zu weit: von rechts zurückschieben
                left = 1 - fs.margin
                for i in range(len(items) - 1, -1, -1):
                    xs[i] = min(xs[i], left - items[i][2])
                    left = xs[i] - gap_x
                if xs[0] < fs.margin:
                    return None
            return xs
        for gap in [max(gap_x, k * em) for k in self.LABEL_COLUMNS] + [gap_x]:   # so weit auseinander, wie eine Reihe Platz hat
            xs = row_xs(gap)
            if xs is None:
                continue
            top = 1 - fs.margin
            while top - hmax > 0.25:                     # höchste freie Reihe
                if all(fs.is_free(x, top - bh, bw, bh) for x, (_, _, bw, bh) in zip(xs, items)):
                    for x, (_, k, bw, bh) in zip(xs, items):
                        self.ann_items[k].set_position((x, top - bh))
                        fs.block_rect(x, top - bh, bw, bh)
                    return near | {it[1] for it in items}
                top -= 0.01
        W = max(it[2] for it in items)
        H = sum(it[3] for it in items) + gap_y * (len(items) - 1)
        mx = float(np.mean([it[0] for it in items]))
        my = min(1.0, float(np.max([env[min(fs.n - 1, max(0, int(it[0] * fs.n)))] for it in items])))
        hit = fs.find(W, H, anchor_score(mx, my))
        if hit is None:
            return near
        y = hit[1] + H
        for _, k, bw, bh in items:                       # kleinste Wellenlänge oben
            y -= bh
            self.ann_items[k].set_position((hit[0], y))
            fs.block_rect(hit[0], y, bw, bh)
            y -= gap_y
        return near | {it[1] for it in items}

    def _make_room_right(self, iax, rend, aw, ah):
        """Achse schmaler machen, damit das Inset (Größe aw × ah der bisherigen Achse) rechts daneben Platz hat. Ohne
        Tabelle (in der schmalen Spalte zu eng), R² dann in der Legende."""
        if self._inset_table is not None:
            self._inset_table.set_visible(False)
            self._legend_r2(True)
        self._set_axes_af(iax, 0.5, 0.5, aw, ah)
        fw, fh = self.fig.get_size_inches() * self.fig.dpi
        tb, ib = iax.get_tightbbox(rend), iax.get_window_extent(rend)
        gap = 0.12 * self.fig.dpi
        p = self.ax.get_position()
        need = (tb.width + 2 * gap) / fw
        self.ax.set_position([p.x0, p.y0, max(0.3, p.width - need), p.height])
        k = self.ax.get_position().width / p.width
        for a in self.axes_items.values():             # Bildgrößen sind Achsenbruchteile: Seitenverhältnis halten
            if hasattr(a, "_img_wh"):
                a._img_wh = (a._img_wh[0], a._img_wh[1] * k)
        # Inset-Achse in Figurenbruchteilen und Abstand der Achse zur Tight-Box (Achsenbeschriftung links, Tabelle oben)
        self._beside_box = (ib.width / fw, ib.height / fh, (ib.x0 - tb.x0 + gap) / fw, (tb.y1 - ib.y1) / fh)
        self._inset_beside = True
        log("  " + T("inset_beside"))

    def fit_inset(self):
        """Inset nach dem Zeichnen in einer schmalen Größe (Bildstil der SI) lesbar halten: Passt die Tabelle nicht in ihre
        Spalten, bleibt sie weg und R² steht in der Legende (wie `_make_room_right`); deckt die Legende Punkte oder Geraden zu,
        reicht die y-Achse des Insets weiter nach oben. Werte ändern sich nicht. -> True, wenn die Tabelle wegbleibt."""
        iax, leg, tab = self.axes_items.get("inset"), getattr(self, "_inset_legend", None), self._inset_table
        if iax is None:
            return False
        rend, off = self._renderer(), False
        if tab is not None and tab.get_visible():
            tab.get_window_extent(rend)                    # legt die Zellen fest
            off = any(c.get_text().get_window_extent(rend).width > c.get_window_extent(rend).width + 1 for c in tab.get_celld().values())
            if off:
                tab.set_visible(False)
                self._legend_r2(True)
        if leg is not None and leg.get_visible():
            box, ax = leg.get_window_extent(rend).padded(2), iax.get_window_extent(rend)
            tops = [float(np.nanmax(ln.get_ydata())) for ln in iax.lines if len(ln.get_ydata())]

            def covered(ln):
                x, y = iax.transData.transform(np.column_stack([ln.get_xdata(), ln.get_ydata()])).T
                if len(x) > 1 and ln.get_linestyle() not in ("None", "none", "", " "):
                    s = np.linspace(0, len(x) - 1, 200)
                    x, y = (np.interp(s, np.arange(len(v)), v) for v in (x, y))
                return bool(np.any((x > box.x0) & (x < box.x1) & (y > box.y0) & (y < box.y1)))
            room = 1 - box.height / ax.height - 0.08
            if tops and room > 0.35 and any(covered(ln) for ln in iax.lines):
                leg.set_loc("upper left")
                iax.set_ylim(top=max(tops) / room)
        return off

    def _put_beside(self, iax):
        w, h, left, top = self._beside_box
        p = self.ax.get_position()
        iax.set_position([p.x1 + left, p.y1 - top - h, w, h])

    def _axes_tight(self, a, rend):
        p = a.get_position()
        px, py = self._fig_to_af(p.x0, p.y0)
        tx, ty, tw, th = self._measure_af(a.get_tightbbox(rend))
        return tx - px, ty - py, tw, th

    def check_overlaps(self):
        rend = self._renderer()
        boxes = {k: a.get_tightbbox(rend) for k, a in self.axes_items.items()}
        for k, a in self.axes_items.items():
            if getattr(a, "_frame", None) is not None:
                boxes[k] = a._frame.get_window_extent(rend)
        boxes.update({k: a.get_window_extent(rend) for k, a in self.ann_items.items()})
        keys = list(boxes)
        bad = []
        for i, k1 in enumerate(keys):
            for k2 in keys[i + 1:]:
                b1, b2 = boxes[k1], boxes[k2]
                ix = min(b1.x1, b2.x1) - max(b1.x0, b2.x0)
                iy = min(b1.y1, b2.y1) - max(b1.y0, b2.y0)
                if ix > 2 and iy > 2:
                    bad.append(f"{k1} ↔ {k2}")
        for b in bad:
            log("  " + T("overlap", pair=b))
        return bad

    # -- Layout sichern / exportieren ----------------------------------------
    def current_layout(self):
        out = {}
        for key, a in self.axes_items.items():
            if key == "inset" and self._inset_beside:  # ergibt sich bei jedem Zeichnen neu
                continue
            p = a.get_position()
            (x0, y0), (x1, y1) = self._fig_to_af(p.x0, p.y0), self._fig_to_af(p.x1, p.y1)
            out[key] = [round(float(v), 4) for v in
                        (x0, y0, x1 - x0, y1 - y0)]
        for key, ann in self.ann_items.items():
            out[key] = [round(float(v), 4) for v in ann.xyann]
        if self.legend is not None and isinstance(self.legend._loc, tuple):
            out["legend"] = [round(float(v), 4) for v in self.legend._loc]
        elif "legend" in self.layout:
            out["legend"] = self.layout["legend"]
        return out

    def export(self):
        """PDF/SVG mit Struktur als Vektorgrafik, PNG gerastert.
        Mit size_cm: exakt diese Größe (kein Zuschnitt), sonst eng zugeschnitten."""
        out = Path(self.cfg["output"])
        if not out.is_absolute():
            out = self.cfg["_base_dir"] / out
        out.parent.mkdir(parents=True, exist_ok=True)
        paths = [out] + [out.with_suffix("." + e.lstrip(".")) for e in self.cfg["extra_formats"]]
        W, H = self.fig.get_size_inches()
        if self.cfg.get("size_cm"):
            from matplotlib.transforms import Bbox
            bb = Bbox.from_bounds(0, 0, W, H)
        else:
            bb = self.fig.get_tightbbox(self._renderer()).padded(0.05)    # in Zoll
        vec = [a for a in self.axes_items.values() if getattr(a, "_vector", None)]
        kw = dict(dpi=self.cfg["dpi"], bbox_inches=bb, facecolor=self.cfg.get("facecolor", "white"))

        def rects():
            for a in vec:
                q = a.get_position()
                yield ((q.x0 * W - bb.x0) * 72, (bb.y1 - q.y1 * H) * 72,
                       (q.x1 * W - bb.x0) * 72, (bb.y1 - q.y0 * H) * 72), a._vector

        files = sorted(dict.fromkeys(paths), key=lambda p: p.suffix.lower() != ".png")     # PNG zuerst: gepackt wird nebenher
        with PNGT.packing() as save_png:
            for p in files:
                progress.tick()
                ext = p.suffix.lower()
                if ext in (".pdf", ".svg") and vec:
                    for a in vec:
                        a.set_visible(False)
                    with matplotlib.rc_context({"svg.fonttype": "path"}):
                        self.fig.savefig(p, **kw)
                    for a in vec:
                        a.set_visible(True)
                    items = [(r, v[0], v[1]) for r, v in rects()]
                    (IMG.overlay_vectors if ext == ".pdf" else IMG.overlay_vectors_svg)(p, items)
                elif ext == ".svg":
                    with matplotlib.rc_context({"svg.fonttype": "path"}):
                        self.fig.savefig(p, **kw)
                elif ext == ".tif":                                 # Pixelbild ohne Durchsicht, verlustfrei gepackt
                    IMG.save_tiff(self.fig, p, **kw)
                elif ext == ".png":                             # PNG-Ersatz in Word: schwach packen (docx packt nochmal)
                    save_png(self.fig, p, {"compress_level": 1} if self.cfg.get("png_fast") else None, **kw)
                else:
                    self.fig.savefig(p, **kw)
                if ext == ".svg":
                    IMG.svg_defs_first(p)
                log("  " + T("saved", p=p))


def load_asset(im, cfg):
    p = Path(im["file"]).expanduser()
    if not p.is_absolute():
        p = cfg["_base_dir"] / p
    ext = p.suffix.lower()
    kind = im.get("kind") or ("structure" if ext in IMG.VECTOR_EXT | IMG.CHEM_EXT
                              else "photo" if im.get("remove_bg") else "raster")
    if kind == "structure":
        return IMG.load_structure(p)
    if kind == "photo":
        return IMG.load_photo(p, im.get("remove_bg", "auto"), cfg["_base_dir"] / ".uvvis_cache")
    arr = IMG.open_any_image(p)
    if im.get("white_to_alpha"):
        arr = IMG.white_to_alpha(arr)
    if im.get("trim", True):
        arr = IMG.trim_uniform(arr)
    return {"rgba": arr, "pdf": None, "clip": None}


class Dragger:
    """Maus: Inset/Bilder/Labels verschieben (linke Taste), Inset/Bilder skalieren (Mausrad).
    'w' = Layout speichern + exportieren (nur Kommandozeile)."""

    def __init__(self, F, layout_path):
        self.F, self.layout_path, self.drag = F, layout_path, None
        self._lay0 = None                     # Layout beim Drücken (gemeldet wird nur, was sich bewegt hat)
        self._cursor = None
        self._bg = None                       # Hintergrund ohne das gezogene Element (Blitting)
        for ann in F.ann_items.values():
            ann.draggable(True, use_blit=True)  # nur das Label neu zeichnen, nicht die ganze Abbildung
        c = F.fig.canvas
        self.cids = [c.mpl_connect("button_press_event", self.press),
                     c.mpl_connect("motion_notify_event", self.move),
                     c.mpl_connect("button_release_event", self.release),
                     c.mpl_connect("scroll_event", self.scroll),
                     c.mpl_connect("key_press_event", self.key)]

    def disconnect(self):
        for cid in self.cids:
            self.F.fig.canvas.mpl_disconnect(cid)
        for ann in self.F.ann_items.values():
            try:
                ann.draggable(False)
            except Exception:
                pass

    def moved(self, lay0):
        """Nur die Positionen, die sich seit lay0 geändert haben: ein Klick ohne Ziehen hält die automatische
        Platzierung nicht fest, Ziehen nur das gezogene Element."""
        return {k: v for k, v in self.F.current_layout().items() if lay0.get(k) != v}

    def _axes_at(self, ev):
        for a in reversed(list(self.F.axes_items.values())):
            if a.get_window_extent().contains(ev.x, ev.y):
                return a
        return None

    on_label_menu = None                      # Rechtsklick auf ein Label -> Schlüssel (GUI: Kontextmenü der Karte)
    on_empty_menu = None                      # Rechtsklick auf eine freie Stelle -> (x, y) in Achsenbruchteilen

    def label_key_at(self, ev):
        """Schlüssel des Labels unter der Maus (nur Labels der Karte „Beschriftungen im Bild“, keine Legende/Pfeile)."""
        keys = {r["key"] for r in getattr(self.F, "label_rows", ())}
        k = next((k for k, a in self.F.ann_items.items() if k in keys and a.get_visible() and a.contains(ev)[0]), None)
        if k is None and getattr(self.F, "text_rows", None):     # feste Texte (Achsentitel, Legende …; core.figtexts)
            from elucida.core import figtexts
            k = figtexts.key_at(self.F.fig, self.F, ev)
        return k

    def _over_label(self, ev):
        leg = getattr(self.F, "legend", None)
        if leg is not None and leg.contains(ev)[0]:
            return True
        return any(a.contains(ev)[0] for a in self.F.ann_items.values())

    def _set_cursor(self, kind):
        if kind == self._cursor:
            return
        self._cursor = kind
        try:
            from matplotlib.backend_tools import Cursors
            self.F.fig.canvas.set_cursor(Cursors.MOVE if kind else Cursors.POINTER)
        except Exception:
            pass

    def press(self, ev):
        if ev.button == 3 and ev.x is not None and self.on_label_menu is not None and self.label_key_at(ev):
            # matplotlib greift das Label mit jeder Taste (Blitting ohne das Label): wie Ziehen behandeln, damit
            # Loslassen neu zeichnet und eine Verschiebung gemeldet wird; das Menü kommt beim Loslassen
            self._lay0 = self.F.current_layout()
            self._label_drag = True
            return
        if ev.button != 1 or ev.x is None:
            return
        self._lay0 = self.F.current_layout()
        if self._over_label(ev):
            self._label_drag = True           # matplotlib zieht das Label selbst (Blitting, ohne Neuzeichnen danach)
            return
        a = self._axes_at(ev)
        if a is not None:
            self.drag = (a, ev.x, ev.y, a.get_position().frozen())
            self._start_blit(a)

    def _start_blit(self, a):
        """Einmal alles ohne das gezogene Inset/Bild zeichnen und als Hintergrund merken; beim Ziehen wird
        dann nur noch dieses eine Element darübergelegt (unabhängig davon, wie voll die Abbildung ist)."""
        canvas = self.F.fig.canvas
        if not getattr(canvas, "supports_blit", False):
            return
        a.set_animated(True)
        canvas.draw()
        self._bg = canvas.copy_from_bbox(self.F.fig.bbox)

    def move(self, ev):
        if ev.x is None:
            return
        if not self.drag:
            self._set_cursor(self._over_label(ev) or self._axes_at(ev) is not None)
            return
        a, x0, y0, p = self.drag
        fb = self.F.fig.bbox
        a.set_position([p.x0 + (ev.x - x0) / fb.width, p.y0 + (ev.y - y0) / fb.height,
                        p.width, p.height])
        canvas = self.F.fig.canvas
        if self._bg is not None:
            canvas.restore_region(self._bg)
            self.F.fig.draw_artist(a)
            canvas.blit(self.F.fig.bbox)
        else:
            canvas.draw_idle()

    def release(self, ev):
        if ev.button == 3 and self.on_label_menu is not None and ev.x is not None:
            key = self.label_key_at(ev)               # Menü erst beim Loslassen: matplotlib hat das Label dann losgelassen
            if key:
                self.on_label_menu(key)
            elif self.on_empty_menu is not None and not self._over_label(ev) and self._axes_at(ev) is None:
                xa, ya = self.F.ax.transAxes.inverted().transform((ev.x, ev.y))
                self.on_empty_menu((min(max(float(xa), 0.0), 0.95), min(max(float(ya), 0.0), 0.95)))
        if self.drag and self._bg is not None:
            self.drag[0].set_animated(False)     # wieder normal mitzeichnen (Export, Reihenfolge)
        if self.drag or getattr(self, "_label_drag", False):
            # immer ganz neu zeichnen: Blitting-Hintergründe (auch der der Hover-Anzeige) sind ohne das gezogene
            # Element entstanden; sonst verschwinden Struktur/Labels beim nächsten Blit bis zum nächsten Klick
            self.F.fig.canvas.draw_idle()
        self.drag, self._bg, self._label_drag = None, None, False

    def scroll(self, ev):
        """Mausrad: Inset oder Bild um seinen Mittelpunkt vergrößern/verkleinern."""
        if ev.x is None:
            return False
        a = self._axes_at(ev)
        if a is None:
            return False
        # Mausrad: ein Schritt pro Raste. Trackpads (v. a. macOS) liefern Pixel-Deltas und sehr
        # viele Ereignisse -> pro Ereignis kleiner fester Schritt und Zeitdrossel.
        import time
        now = time.monotonic()
        if now - getattr(self, "_last_scroll", 0) < 0.05:
            return False
        self._last_scroll = now
        up = (ev.step > 0) if ev.step else (ev.button == "up")
        f = 1.03 if up else 1 / 1.03
        p = a.get_position()
        w, h = p.width * f, p.height * f
        if not (0.03 < w < 0.95 and 0.03 < h < 0.95):
            return False
        cx, cy = p.x0 + p.width / 2, p.y0 + p.height / 2
        x0, y0 = cx - w / 2, cy - h / 2
        ap = self.F.ax.get_position()                 # innerhalb der Hauptachse halten
        x0 = min(max(x0, ap.x0), ap.x1 - w)
        y0 = min(max(y0, ap.y0), ap.y1 - h)
        a.set_position([x0, y0, w, h])
        self.F.fig.canvas.draw_idle()
        return True

    def key(self, ev):
        if ev.key == "w" and self.layout_path:
            lay = self.F.current_layout()
            self.layout_path.write_text(YAMLIO.dump(lay, sort_keys=True), encoding="utf-8")
            log("  " + T("saved", p=self.layout_path))
            self.F.export()


# ----------------------------------------------------------------------------
# Demo
# ----------------------------------------------------------------------------
def make_demo(d: Path):
    from PIL import ImageDraw
    d.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1)
    wl = np.arange(220, 1101, 1.0)
    bands = [(225, 18000, 12), (250, 9000, 20), (336, 9620, 14), (290, 2500, 15), (395, 4200, 12),
             (418, 4300, 10), (498, 1000, 35), (540, 600, 25), (669, 134.5, 9),
             (747, 161, 10), (850, 93.7, 12)]
    eps = sum(e * np.exp(-0.5 * ((wl - l) / s) ** 2) for l, e, s in bands)
    concs = [0.390625, 0.78125, 1.5625, 3.125, 6.25]
    entries = []
    for i, c in enumerate(concs):
        A = eps * c * 1e-3 * 0.1
        A = np.where(A > 3.5, 3.5 + rng.normal(0, 0.4, A.shape), A)
        A += rng.normal(0, 0.0015, A.shape) * (1 + 6 * (wl > 1050))
        f = d / f"probe_{i+1}.csv"
        if i == 0:   # deutsches Format zum Testen des Parsers
            lines = ["Probe 1;;", "Wellenlänge (nm);Abs"] + \
                    [f"{x:.1f};{y:.5f}".replace(".", ",") for x, y in zip(wl, A)]
        else:
            lines = ["Wavelength (nm),Abs"] + [f"{x:.1f},{y:.5f}" for x, y in zip(wl, A)]
        f.write_text("\n".join(lines), encoding="utf-8")
        entries.append({"file": f.name, "conc": c})
    # Platzhalterbilder
    im = Image.new("RGBA", (600, 420), (255, 255, 255, 0))
    dr = ImageDraw.Draw(im)
    pts = [(150, 120), (230, 70), (310, 120), (310, 210), (230, 260), (150, 210), (150, 120)]
    dr.line(pts, fill="black", width=8)
    dr.line([(310, 120), (400, 95), (440, 170), (380, 235), (310, 210)], fill="black", width=8)
    dr.line([(380, 235), (380, 360)], fill="black", width=8)
    dr.line([(440, 170), (540, 170)], fill="black", width=8)
    im.save(d / "struktur.png")
    im = Image.new("RGB", (300, 700), "white")
    dr = ImageDraw.Draw(im)
    dr.rectangle([110, 20, 190, 120], fill=(90, 90, 90))
    dr.rectangle([60, 120, 240, 680], fill=(200, 200, 205))
    dr.rectangle([75, 300, 225, 670], fill=(190, 95, 45))
    im.save(d / "kuevette.png")
    cfg = {
        "output": "demo_uvvis.pdf",
        "path_length_cm": 0.1,
        "conc_unit": "mM",
        "baseline_nm": [1000, 1080],
        "max_abs_fit": 1.6,
        "wavelengths_nm": [336, 498, 669, 747, 850],
        "xlim": [220, 1100],
        "ylim": [0, 2.0],
        "spectra": entries,
        "images": [
            {"file": "struktur.png", "width": 0.17, "prefer": "top"},
            {"file": "kuevette.png", "width": 0.09, "prefer": "right"},
        ],
    }
    (d / "config.yaml").write_text(YAMLIO.dump(cfg, sort_keys=False, allow_unicode=True),
                                   encoding="utf-8")
    log(f"Demo: {d}/config.yaml")


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
# ----------------------------------------------------------------------------
# API für GUI und Kommandozeile
# ----------------------------------------------------------------------------
def load_series(path, overrides=None):
    """Datei(en) -> ({serie: [spektren]}, {serie: einheit}, [proben ohne Konzentration])."""
    paths = path if isinstance(path, (list, tuple)) else [path]
    groups, units, missing = group_samples(read_samples(paths), overrides, Path(paths[0]).stem)
    log(T("cary_series", name=", ".join(Path(p).name for p in paths), s=", ".join(groups) or "–"))
    return groups, units, missing


def prepare_series(cfg, spectra, tag=""):
    """Basislinie, Banden, Fits. Arbeitet auf Kopien -> beliebig oft aufrufbar.
    Gibt (cfg, spectra, results) zurück."""
    cfg = copy.deepcopy(cfg)
    spectra = [dict(s_, y=s_["y"].copy()) for s_ in spectra]
    log("\n" + T("series_head", tag=tag or "–", n=len(spectra), d=cfg["path_length_cm"],
                 u=cfg["conc_unit"]))
    for s_ in sorted(spectra, key=lambda s_: -s_["c"]):
        log(f"  {s_.get('name', ''):30s} c = {s_['c']:g} {cfg['conc_unit']}")
    if cfg["conc_unit"] == "mg/mL" and not cfg.get("molar_mass_g_mol"):
        log("  " + T("no_mw"))
    bl = apply_baseline(spectra, cfg)                 # Basislinie immer aus dem vollen Datenbereich
    cfg["_baseline_info"] = bl
    lo, hi = cfg["peak_range_nm"]
    x1 = min(s_["x"].max() for s_ in spectra)
    if bl and bl["window"][1] >= x1 - 2 * float(cfg["baseline_width_nm"]):
        # Fenster am langwelligen Ende: dahinter nur Rauschen. Liegt es dazwischen (Banden auf beiden Seiten)
        # oder am Messbeginn, wird die Suche nicht abgeschnitten.
        hi = min(hi if hi is not None else np.inf, bl["window"][0] - 10)
    if cfg.get("xlim"):                                # Peaksuche nur im dargestellten Bereich
        lo = max(lo if lo is not None else -np.inf, min(cfg["xlim"]))
        hi = min(hi if hi is not None else np.inf, max(cfg["xlim"]))
    cfg["peak_range_nm"] = [None if lo in (None, -np.inf) else float(lo),
                            None if hi in (None, np.inf) else float(hi)]
    manual = [] if cfg["wavelengths_nm"] in ("auto", None, []) else [float(v) for v in cfg["wavelengths_nm"]]
    auto = []
    if not manual or cfg.get("bands_add_auto"):
        auto = detect_peaks(spectra, cfg)
        if cfg.get("find_shoulders"):
            auto += detect_shoulders(spectra, cfg, auto)
        log("  " + T("peaks_found", l=", ".join(f"{l_:g}" for l_ in sorted(auto)) or "–"))
    cfg["wavelengths_nm"] = sorted(manual + [a for a in auto if all(abs(a - m) > 5 for m in manual)])
    results = evaluate(cfg, spectra)
    grid, comp, _ = _composite(spectra, cfg)
    for r in results:
        r["shoulder"] = not is_peak(grid, comp, r["lam"])
    print_results(results, cfg)
    return cfg, spectra, results


def build_figure(plt, cfg, spectra, results, layout=None, fig=None):
    return Figure(plt, cfg, spectra, results, layout or {}, fig=fig)


def run_group(plt, cfg, spectra, cpath, tag, relayout):
    cfg, spectra, results = prepare_series(cfg, spectra, tag)
    out = Path(cfg["output"])
    out = out if out.is_absolute() else cpath.parent / out
    if tag:
        out = out.with_name(f"{out.stem}_{tag}{out.suffix}")
    cfg["output"] = str(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    write_results(results, out.with_name(out.stem + "_results.csv"), cfg)
    lpath = Path(cfg["layout_file"]) if cfg["layout_file"] else \
        cpath.with_name(cpath.stem + (f"_layout_{tag}" if tag else "_layout") + ".yaml")
    layout = {}
    if lpath.exists() and not relayout:
        layout = yaml.safe_load(lpath.read_text(encoding="utf-8")) or {}
    return build_figure(plt, cfg, spectra, results, layout), lpath


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", nargs="?", help="config.yaml oder direkt eine Cary-CSV")
    ap.add_argument("--interactive", "-i", action="store_true")
    ap.add_argument("--relayout", action="store_true")
    ap.add_argument("--demo", metavar="ORDNER")
    args = ap.parse_args()
    if args.demo:
        make_demo(Path(args.demo))
        return
    if not args.config:
        ap.error("config.yaml / CSV")

    import matplotlib
    if not args.interactive:
        matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    cpath = Path(args.config).resolve()
    if cpath.suffix.lower() in (".csv", ".txt"):
        user = {"cary_file": cpath.name, "output": f"{cpath.stem}.pdf"}
    else:
        user = yaml.safe_load(cpath.read_text(encoding="utf-8")) or {}
    base = deep_merge(DEFAULTS, {k: v for k, v in user.items() if k != "groups"})
    base["_base_dir"] = cpath.parent
    setup_fonts(plt, base)

    jobs = []
    if base["cary_file"]:
        cf = Path(base["cary_file"])
        cf = cf if cf.is_absolute() else cpath.parent / cf
        groups, units, missing = load_series(cf, user.get("concentrations"))
        for k in missing:
            log("  " + T("no_conc_in_name", name=k))
        for g, sp in groups.items():
            if base["select"] and g not in base["select"]:
                continue
            gcfg = deep_merge(base, (user.get("groups") or {}).get(g, {}))
            gcfg["_base_dir"] = cpath.parent
            gcfg["conc_unit"] = units[g]
            jobs.append((g if len(groups) > 1 else "", gcfg, sp))
    else:
        sp = []
        for e in base["spectra"]:
            x, y = load_spectrum(e, cpath.parent)
            sp.append({"x": x, "y": y, "c": float(e["conc"]), "color": e.get("color"),
                       "name": Path(e["file"]).name})
        jobs.append(("", base, sp))

    figs = []
    for tag, cfg, sp in jobs:
        F, lpath = run_group(plt, cfg, sp, cpath, tag, args.relayout)
        figs.append((F, lpath))
        if not args.interactive:
            F.export()
    if args.interactive:
        draggers = [Dragger(F, lp) for F, lp in figs]   # noqa: F841
        plt.show()


if __name__ == "__main__":
    main()
