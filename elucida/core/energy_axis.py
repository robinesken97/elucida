"""
elucida/core/energy_axis.py - zweite Achse nm ↔ eV ↔ 10³ cm⁻¹ für UV-Vis, TD-DFT und Emission.

E = h·c/λ, ṽ = 1/λ (IUPAC Green Book, 3. Aufl. 2007, Kap. 2.5); h·c = 1239.84198 eV nm wie im übrigen Programm
(formats.calc.HC_EV_NM). Nur die Teilung der Achse wird umgerechnet, nie die Intensität: ein Emissionsspektrum je
Wellenlänge bleibt eines je Wellenlänge (die Umrechnung auf „je Energie“ verlangte den Faktor λ²/hc und verschöbe das
Maximum; Mooney & Kambhampati, J. Phys. Chem. Lett. 2013, 4, 3316).
Wellenlängen gelten wie angezeigt: die Brechzahl der Luft (ca. 3·10⁻⁴) wird nicht korrigiert.
"""
from __future__ import annotations

import math

import numpy as np

from elucida.core.calc_common import Refused
from elucida.formats.calc import HC_EV_NM

UNITS = ("nm", "eV", "kK")                     # kK = 10³ cm⁻¹
LABEL = {"nm": "$\\lambda$ [nm]", "eV": "$E$ [eV]", "kK": "$\\tilde{\\nu}$ [10$^{3}$ cm$^{-1}$]"}
_K = {"eV": HC_EV_NM, "kK": 1.0e4}             # x[Einheit] = K/λ[nm]


def convert(x, src, dst):
    """Werte umrechnen; Null und Negatives haben keine Entsprechung (NaN). Unbekannte Einheit: Ablehnung."""
    if src not in UNITS or dst not in UNITS:
        raise Refused("axis_unit", u=f"{src}/{dst}")
    x = np.asarray(x, float)
    if src == dst:
        return x.copy()
    with np.errstate(divide="ignore", invalid="ignore"):
        ok = np.where(x > 0, x, np.nan)
        nm = ok if src == "nm" else _K[src] / ok
        return nm if dst == "nm" else _K[dst] / nm


def axis_functions(src, dst):
    """(hin, zurück) für `ax.secondary_xaxis(functions=…)`. matplotlib tastet auch λ ≤ 0 ab: dort stetig und monoton über
    einen winzigen positiven Wert fortgesetzt statt NaN (NaN bräche die Achse ab)."""
    convert(1.0, src, dst)                                     # Einheiten prüfen

    def make(a, b):
        return lambda v: convert(np.maximum(np.asarray(v, float), 1e-9), a, b)
    return make(src, dst), make(dst, src)


def ticks(lo, hi, src, dst, n=6):
    """Runde Teilstriche der zweiten Achse im Bereich lo…hi der ersten: -> (Werte in dst, Lage in src). Schritt 1, 2, 2.5
    oder 5 × 10^k, höchstens n Striche."""
    lo, hi = sorted((float(lo), float(hi)))
    if not lo > 0:
        raise Refused("axis_range")
    a, b = sorted(float(v) for v in convert([lo, hi], src, dst))
    if not b > a:
        raise Refused("axis_range")
    k = math.floor(math.log10((b - a) / n))
    for f in (1, 2, 2.5, 5, 10, 20, 25, 50):
        step = f * 10.0 ** k
        i0, i1 = math.ceil(a / step - 1e-9), math.floor(b / step + 1e-9)
        if i1 - i0 + 1 <= n:
            break
    vals = np.array([round(i * step, 10) for i in range(i0, i1 + 1)])
    return vals, convert(vals, dst, src)


def methods_text(dst):
    """Satz für Unterschrift/Methodentext, nur wenn die zweite Achse gezeigt ist."""
    if dst not in UNITS:
        raise Refused("axis_unit", u=dst)
    what = {"nm": "wavelength (nm)", "eV": "photon energy (eV)", "kK": "wavenumber (10^3 cm-1)"}[dst]
    rel = {"nm": "", "eV": " with E = hc/λ", "kK": " as 1/λ"}[dst]
    return (f"The second horizontal axis gives the {what}, converted from the first axis{rel}; intensities were not "
            "rescaled.")
