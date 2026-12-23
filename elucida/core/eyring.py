"""
elucida/core/eyring.py - Aktivierungsparameter aus k(T) nach Eyring.

k = κ·(k_B·T/h)·exp(ΔS‡/R)·exp(−ΔH‡/(R·T)) (Eyring, J. Chem. Phys. 1935, 3, 107; IUPAC Gold Book „transition state theory“),
κ = 1. Fit der linearen Form ln(k/T) = −ΔH‡/(R·T) + ln(k_B/h) + ΔS‡/R (gleichwertig zum passend gewichteten direkten Fit:
Lente, Fábián & Poë, New J. Chem. 2005, 29, 759). Standard: gleiche relative Fehler von k (ungewichtet in ln k); mit
eingegebenen u(k) Gewichte (k/u)², Kovarianz mit der Streuung um die Gerade skaliert.
ΔH‡ und ΔS‡ sind stark korreliert: ΔG‡(T) = ΔH‡ − T·ΔS‡ wird mit der vollen Kovarianz fortgepflanzt,
u² = u²(H) + T²·u²(S) − 2T·cov(H, S). 95-%-Intervalle mit t(0,975; n − 2). Ab vier verschiedenen Temperaturen.
k erster Ordnung in s⁻¹, min⁻¹ oder h⁻¹; zweiter Ordnung in M⁻¹ s⁻¹ (dann Standardzustand 1 mol/L, wird genannt).
"""
from __future__ import annotations

import math

import numpy as np

from elucida.core import tables as TBL
from elucida.core import uvvis as core
from elucida.core.calc_common import H_PLANCK, K_B, R_GAS, Refused, columns, line_fit, note, plain, pm, sig

UNITS = {"s-1": 1.0, "min-1": 1 / 60.0, "h-1": 1 / 3600.0, "M-1 s-1": 1.0}
MIN_T = 4
LN_KB_H = math.log(K_B / H_PLANCK)                # 23.76


def fit(T_K, k, unit, u_k=None):
    """T_K, k: Messwerte (mehrere k je Temperatur erlaubt); unit: Schlüssel aus UNITS, nie vorbelegt. u_k: Standard-
    unsicherheiten von k (alle) oder None. -> dict(dH, dS [J mol⁻¹ (K⁻¹)], se_*, ci_*, cov, t, dof, r2, T_range, …)."""
    if unit not in UNITS:
        raise Refused("rate_unit", u=str(unit))
    T, k = columns(T_K, k, least=MIN_T)
    if np.any(T <= 0) or np.any(k <= 0):
        raise Refused("rate_positive")
    nT = len(np.unique(np.round(T, 2)))
    if nT < MIN_T:
        raise Refused("few_temps", n=nT, m=MIN_T)
    w = None
    if u_k is not None:
        uk = columns(u_k, k)[0]
        if np.any(uk <= 0):
            raise Refused("bad_u")
        w = (k / uk) ** 2
    f = line_fit(1.0 / T, np.log(k * UNITS[unit] / T), w)
    dH, dS = -R_GAS * f["b"], R_GAS * (f["a"] - LN_KB_H)
    J = np.array([[0.0, -R_GAS], [R_GAS, 0.0]])                        # (H, S) aus (Achsenabschnitt, Steigung)
    cov = J @ f["cov"] @ J.T
    t = core.t_quantile(0.975, f["dof"])
    seH, seS = math.sqrt(cov[0, 0]), math.sqrt(cov[1, 1])
    warn = []
    if np.ptp(T) < 20.0:
        warn.append(note("narrow_T", d=sig(np.ptp(T))))
    if abs(dS) <= t * seS:
        warn.append(note("dS_zero"))
    return {"dH": dH, "dS": dS, "se_dH": seH, "se_dS": seS, "ci_dH": (dH - t * seH, dH + t * seH),
            "ci_dS": (dS - t * seS, dS + t * seS), "cov": cov, "t": t, "dof": f["dof"], "r2": f["r2"], "n": len(T), "nT": nT,
            "T_range": (float(T.min()), float(T.max())), "unit": unit, "weighted": w is not None,
            "x": 1.0 / T, "y": np.log(k * UNITS[unit] / T), "resid": f["resid"], "warnings": warn}


def gibbs(r, T_K):
    """ΔG‡(T) = ΔH‡ − T·ΔS‡ mit voller Kovarianz: -> dict(dG, se, ci, extrapolated)."""
    T = float(T_K)
    if not T > 0:
        raise Refused("rate_positive")
    g = np.array([1.0, -T])
    v, se = r["dH"] - T * r["dS"], math.sqrt(max(float(g @ r["cov"] @ g), 0.0))
    lo, hi = r["T_range"]
    return {"T": T, "dG": v, "se": se, "ci": (v - r["t"] * se, v + r["t"] * se), "extrapolated": not lo <= T <= hi}


def rate(r, T_K):
    """Modellwert k(T) in der Einheit der Eingabe (Kurve im Bild)."""
    T = np.asarray(T_K, float)
    return K_B * T / H_PLANCK * np.exp(r["dS"] / R_GAS - r["dH"] / (R_GAS * T)) / UNITS[r["unit"]]


@TBL.marks
def methods_text(r, T_dG=()):
    """Englischer Methodentext; T_dG: Temperaturen [K], für die ΔG‡ genannt wird."""
    lo, hi = r["T_range"]
    second = r["unit"].startswith("M-1")
    m = [f"Activation parameters were obtained from {r['n']} rate constants at {r['nT']} temperatures ({plain(lo)}–{plain(hi)} K)"
         " by " + ("a weighted" if r["weighted"] else "an unweighted") + " linear least-squares fit of the Eyring equation in the "
         "form ln(`k`/`T`) = −ΔH‡/(`R``T`) + ln(k_B/`h`) + ΔS‡/`R` with a transmission coefficient of 1"
         + (" (weights (`k`/`u`(`k`))² from the stated uncertainties of `k`)" if r["weighted"] else "") + "."]
    if second:
        m.append("The parameters refer to a standard state of 1 mol L-1.")
    m.append(f"Uncertainties are 95% confidence intervals from the scatter about the line (`t`(0.975; {r['dof']}) = "
             f"{r['t']:.2f}); the uncertainty of the temperature is not included.")
    if len(T_dG):
        m.append("ΔG‡ = ΔH‡ − TΔS‡ was propagated with the full covariance of ΔH‡ and ΔS‡.")
    res = [f"ΔH‡ = {pm(r['dH'] / 1000, r['t'] * r['se_dH'] / 1000, 'kJ mol-1')}",
           f"ΔS‡ = {pm(r['dS'], r['t'] * r['se_dS'], 'J mol-1 K-1')}"]
    for T in T_dG:
        g = gibbs(r, T)
        res.append(f"ΔG‡({plain(T)} K) = {pm(g['dG'] / 1000, r['t'] * g['se'] / 1000, 'kJ mol-1')}"
                   + (" (extrapolated)" if g["extrapolated"] else ""))
    return " ".join(m) + "\n\n" + ", ".join(res) + f" (`R`² = {core.r2_text(r['r2'])})."
