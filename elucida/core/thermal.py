"""
elucida/core/thermal.py - TGA: Massenverlust zwischen gewählten Grenzen, Vergleich mit dem Solvatgehalt; DSC: Fläche, Onset.

TGA: Δm/% = 100·(m(T1) − m(T2))/m_Bezug (Bezugsmasse gewählt: erste Grenze oder Anfang der Messung).
Solvat: w = 100·Σ n_i·M_i/(M + Σ n_i·M_i); Solvatanzahl aus dem Verlust n = Δ/(100 − Δ)·M/M_Solvat (gilt nur, wenn die
Bezugsmasse das vollständige Solvat ist und zwischen den Grenzen nur dieses Solvat geht).
DSC: ΔH = ∫(Φ − Φ_Basis) dt/m mit Gerade zwischen zwei gewählten Temperaturen; Onset = Schnittpunkt der extrapolierten
Basislinie vor dem Peak (Gerade durch einen gewählten Bereich) mit der Tangente an der steilsten Stelle der Anfangsflanke
(extrapolierte Anfangstemperatur, wie ASTM E1356 sie definiert; Begriffe: Lever et al., Pure Appl. Chem. 2014, 86, 545). Beides nur mit
gewählter Basislinie, nie automatisch. Ausgabe endotherm positiv (ΔH); die Richtung der Rohdaten wird angegeben.
"""
from __future__ import annotations

import numpy as np

from elucida.core import tables as TBL
from elucida.core.calc_common import Refused, columns, cut, line_fit, note, plain, positive, sig, trapezoid
from elucida.core import uvvis as core

T_NOISE = 0.5                                  # K: so weit darf die Temperatur beim Heizen zurückspringen


def _heating(T, y, *more):
    """Heizlauf: Temperatur steigt bis auf Rauschen (T_NOISE); doppelte/rückläufige Punkte fallen für die Interpolation weg.
    Isotherme Stücke, Kühlen und mehrere Läufe in einer Datei werden abgelehnt."""
    cols = columns(T, y, *more, least=5)
    T = cols[0]
    top = np.maximum.accumulate(T)
    if np.max(top - T) > T_NOISE:
        raise Refused("not_heating")
    keep = np.concatenate([[True], T[1:] > top[:-1]])
    return [c[keep] for c in cols]


def _mean_at(x, y, at, half):
    if at - half < x[0] or at + half > x[-1]:
        raise Refused("outside", a=f"{at - half:g}", b=f"{at + half:g}", lo=f"{x[0]:g}", hi=f"{x[-1]:g}")
    m = np.abs(x - at) <= half
    return float(y[m].mean()) if half > 0 and m.sum() >= 2 else float(np.interp(at, x, y))


# ---------------------------------------------------------------------------- TGA
def mass_loss(T_C, mass, T1, T2, reference, half_K=0.0):
    """Massenverlust [%] zwischen T1 und T2 [°C]; mass in mg oder %. reference: „limit“ (Masse bei T1) oder „start“ (erster
    Messpunkt), nie vorbelegt. half_K: Masse an der Grenze als Mittel über ±half_K. Massenzunahme: Ablehnung."""
    if reference not in ("limit", "start"):
        raise Refused("mass_reference")
    x, m0 = _heating(T_C, mass)
    if np.any(m0 <= 0):
        raise Refused("mass_positive")
    if not T1 < T2:
        raise Refused("limits", a=f"{T1:g}", b=f"{T2:g}")
    a, b = _mean_at(x, m0, float(T1), half_K), _mean_at(x, m0, float(T2), half_K)
    if b > a:
        raise Refused("mass_gain", v=sig(100 * (b - a) / a, 2))
    ref = a if reference == "limit" else float(np.asarray(mass, float).ravel()[0])
    return {"loss": 100.0 * (a - b) / ref, "m1": a, "m2": b, "m_ref": ref, "T1": float(T1), "T2": float(T2),
            "reference": reference, "half": float(half_K), "warnings": []}


def solvate_content(M, parts):
    """Massenanteil [%] des Solvats: M der Verbindung ohne Solvat, parts [(Anzahl, Molmasse)]."""
    if not parts:
        raise Refused("solvate_none")
    s = sum(positive("solvate_n", n) * positive("molar", m) for n, m in parts)
    return 100.0 * s / (positive("molar", M) + s)


def solvate_from_formula(formula, solvate):
    """Summenformel + Solvat wie in der Elementaranalyse („0.5 CH2Cl2, H2O“), dieselben Atommassen (SI.AVG).
    -> dict(M, parts=[(n, M, Formel)], percent)."""
    from elucida.si import lines as SI                             # spät: zieht die Tab-Module mit
    from elucida.tabs.compound import formula_mass
    M = formula_mass(formula)
    parts = [(n, formula_mass(f), f) for n, f in SI.parse_solvate(solvate)]
    if not M or any(not m for _, m, _ in parts):
        raise Refused("formula")
    return {"M": M, "parts": parts, "percent": solvate_content(M, [(n, m) for n, m, _ in parts])}


def solvate_number(loss, M, M_solvate):
    """Solvatmoleküle je Formeleinheit aus dem Verlust [%] (ein einziges Solvat, Bezugsmasse = Solvat)."""
    if not 0 < loss < 100:
        raise Refused("loss_range")
    return loss / (100.0 - loss) * positive("molar", M) / positive("molar", M_solvate)


@TBL.marks
def tga_text(r, calc=None, solvate="", gas="", rate_K_min=None):
    """Englischer Methodentext; calc: berechneter Solvatgehalt [%], solvate: Formel wie eingegeben („0.5 CH2Cl2“)."""
    m = [f"The mass loss between {plain(r['T1'])} and {plain(r['T2'])} °C was taken from the recorded thermogravimetric curve"
         + (f" ({'; '.join(x for x in ((f'{plain(rate_K_min)} K min-1' if rate_K_min else ''), gas) if x)})"
            if rate_K_min or gas else "")
         + " and refers to the mass " + (f"at {plain(r['T1'])} °C" if r["reference"] == "limit" else
                                         "at the start of the measurement") + "."]
    if r["half"] > 0:
        m.append(f"The mass at each limit is the mean within ±{plain(r['half'])} K.")
    res = f"Mass loss {core.round_half_up(r['loss'], 2):.2f}%"
    if calc is not None:
        res += f" (calc. for {solvate or 'the solvate'}: {core.round_half_up(calc, 2):.2f}%)"
    return " ".join(m) + "\n\n" + res + "."


# ---------------------------------------------------------------------------- DSC
def _flow(flow, exo, unit, mass_mg):
    if exo not in ("up", "down"):
        raise Refused("exo")
    if unit not in ("W/g", "mW"):
        raise Refused("flow_unit")
    s = 1.0 if exo == "down" else -1.0                             # endotherm positiv
    return np.asarray(flow, float) * s / (positive("mass", mass_mg) if unit == "mW" else 1.0)      # mW/mg = W/g


def dsc_area(T_C, flow, T1, T2, exo, unit, mass_mg=None, t_s=None, rate_K_min=None, M=None, half_K=0.0):
    """Peakfläche [J/g] (endotherm positiv) über der Geraden zwischen T1 und T2 [°C]. exo: Richtung exothermer Signale in den
    Rohdaten („up“/„down“); unit „W/g“ oder „mW“ (dann mass_mg). Zeit aus t_s [s] oder konstanter Heizrate rate_K_min."""
    if t_s is None and rate_K_min is None:
        raise Refused("dsc_time")
    f = _flow(flow, exo, unit, mass_mg)
    x, y, *t = _heating(T_C, f, *([] if t_s is None else [t_s]))
    if not T1 < T2:
        raise Refused("limits", a=f"{T1:g}", b=f"{T2:g}")
    b1, b2 = _mean_at(x, y, float(T1), half_K), _mean_at(x, y, float(T2), half_K)
    xs, ys = cut(x, y, float(T1), float(T2))
    if len(xs) < 5:
        raise Refused("few_points", n=len(xs), m=5)
    h = ys - np.interp(xs, [T1, T2], [b1, b2])
    ts = np.interp(xs, x, t[0]) if t else xs * 60.0 / positive("rate", rate_K_min)
    area = trapezoid(h, ts)
    part, warn = trapezoid(np.abs(h), ts), []
    if part == 0 or abs(area) < 0.5 * part:
        raise Refused("dsc_mixed")
    if part - abs(area) > 0.1 * part:
        warn.append(note("dsc_crosses", p=sig(100 * (part - abs(area)) / 2 / part, 2)))
    k = int(np.argmax(h * np.sign(area)))
    return {"dh": area, "dH_kJ_mol": area * positive("molar", M) / 1000.0 if M is not None else None, "T_peak": float(xs[k]),
            "T1": float(T1), "T2": float(T2), "half": float(half_K), "base": (b1, b2), "endo": area > 0,
            "time": "recorded" if t_s is not None else "rate", "rate": rate_K_min, "warnings": warn}


def dsc_onset(T_C, flow, base, T_peak, exo, unit="W/g", mass_mg=None, window_K=1.0):
    """Extrapolierte Anfangstemperatur [°C]. base = (Ta, Tb): gewählter Bereich der Basislinie vor dem Peak (Gerade nach
    kleinsten Quadraten); T_peak: Peaktemperatur; Tangente = steilste Gerade durch ein Fenster window_K auf der Flanke
    zwischen Tb und T_peak."""
    x, y = _heating(T_C, _flow(flow, exo, unit, mass_mg))
    a, b = map(float, base)
    if not a < b < T_peak:
        raise Refused("onset_base")
    m = (x >= a) & (x <= b)
    if a < x[0] or T_peak > x[-1] or m.sum() < 5:
        raise Refused("few_points", n=int(m.sum()), m=5)
    g = line_fit(x[m], y[m])
    d = y - (g["a"] + g["b"] * x)
    s = np.sign(np.interp(T_peak, x, d)) or 1.0
    best = None
    flank = np.flatnonzero((x >= b) & (x <= T_peak))
    for i in flank:
        w = flank[(x[flank] >= x[i]) & (x[flank] <= x[i] + window_K)]
        if len(w) < 3 or x[w[-1]] - x[i] < 0.5 * window_K:
            continue
        q = line_fit(x[w], s * d[w])
        if best is None or q["b"] > best["b"]:
            best = q
    noise = float(np.sqrt(g["s2"]))
    if best is None or best["b"] <= 0 or s * np.interp(T_peak, x, d) < 5 * noise:
        raise Refused("onset_none")
    T_on = -best["a"] / best["b"]
    if not a <= T_on <= T_peak:
        raise Refused("onset_none")
    return {"T_onset": float(T_on), "base": (a, b), "T_peak": float(T_peak), "window": float(window_K),
            "baseline": (g["a"], g["b"]), "slope": best["b"] * s, "warnings": []}


@TBL.marks
def dsc_text(area=None, onset=None, gas="", mass_mg=None):
    """Englischer Methodentext zu dsc_area und dsc_onset; mass_mg: nur, wenn durch die Probenmasse geteilt wurde."""
    m, res = [], []
    if onset is not None:
        m.append("The extrapolated onset temperature is the intersection of the baseline before the peak (straight line fitted "
                 f"between {plain(onset['base'][0])} and {plain(onset['base'][1])} °C) with the tangent of steepest slope on the "
                 f"leading edge (linear fit over {plain(onset['window'])} K).")
        res.append(f"`T`onset = {core.round_half_up(onset['T_onset'], 1):.1f} °C")
    if area is not None:
        m.append("The enthalpy was obtained by integrating the difference between the heat flow and a straight baseline drawn between "
                 f"{plain(area['T1'])} and {plain(area['T2'])} °C over "
                 + ("the recorded time." if area["time"] == "recorded" else
                    f"time, calculated from the constant heating rate of {plain(area['rate'])} K min-1."))
        if area.get("half"):
            m.append(f"The heat flow at these limits was averaged over ±{plain(area['half'])} K.")
        if mass_mg:
            m.append(f"The heat flow was divided by the sample mass of {mass_mg:.4g} mg.")
        m.append("`T`peak is the temperature of the largest deviation from this baseline.")
        res.append(f"`T`peak = {core.round_half_up(area['T_peak'], 1):.1f} °C")
        res.append(f"Δh = {sig(area['dh'])} J g-1 ({'endothermic' if area['endo'] else 'exothermic'})")
        if area["dH_kJ_mol"] is not None:
            res.append(f"ΔH = {sig(area['dH_kJ_mol'])} kJ mol-1")
    if gas:
        m.append(f"Measurements were carried out under {gas}.")
    return " ".join(m) + "\n\n" + ", ".join(res) + "."
