"""
elucida/core/quantum_yield.py - relative Fluoreszenzquantenausbeute aus Verdünnungsreihen (Steigungsmethode).

Φ_x = Φ_s·(S_x/S_s)·(n_x²/n_s²); S = Steigung der integrierten, spektral korrigierten Emission (in Photonen) gegen den
Absorptionsgrad f = 1 − 10^(−A) bei der Anregungswellenlänge (Brouwer, Pure Appl. Chem. 2011, 83, 2213, Gl. 1, als Reihe;
Würth et al., Nat. Protoc. 2013, 8, 1535). Wahlweise gegen A selbst (verbreitet, aber genähert: bei A = 0.1 liegt f schon
11 % unter ln(10)·A; der Fehler hebt sich nur bei gleichen Absorbanzbereichen auf).
Bedingungen: gleiche Anregungswellenlänge und gleiche Geräteeinstellung für Probe und Standard, korrigierte Spektren,
A < 0.1 an der Anregungswellenlänge (Punkte darüber fallen sichtbar aus dem Fit). Φ_s und beide Brechungsindizes nur als
Eingabe. Unsicherheit: Standardfehler der Steigungen und eingegebene u(Φ_s), u(n).
"""
from __future__ import annotations

import math

import numpy as np

from elucida.core import tables as TBL
from elucida.core.calc_common import (Refused, columns, cut, line_fit, note, plain, pm, positive, propagate, rising, sig,
                                      trapezoid, uncertainties)
from elucida.core import uvvis as core

A_MAX = 0.1
MIN_POINTS = 4


def integrate_emission(lam_nm, intensity, lo, hi, quantity):
    """Integral der Emission lo…hi [nm] in Photonen. quantity: „photons“ (Photonenfluss je nm) oder „energy“ (Strahlungs-
    leistung je nm, wird mit λ gewichtet); nie vorbelegt."""
    if quantity not in ("photons", "energy"):
        raise Refused("photon_scale")
    x, y = columns(lam_nm, intensity, least=3)
    o = np.argsort(x)
    x, y = rising(x[o], "wavelength"), y[o]
    x, y = cut(x, y * (x / 1000.0 if quantity == "energy" else 1.0), float(lo), float(hi))
    v = trapezoid(y, x)
    if not v > 0:
        raise Refused("emission_zero")
    return v


def slope(A, F, xaxis="factor", origin=False, a_max=A_MAX):
    """Eine Reihe: Steigung mit Standardfehler. xaxis „factor“ (1 − 10^−A) oder „absorbance“; origin: Gerade durch null."""
    A, F = columns(A, F)
    if xaxis not in ("factor", "absorbance"):
        raise Refused("qy_axis")
    if np.any(A <= 0) or np.any(F <= 0):
        raise Refused("qy_positive")
    used = A < a_max
    n = len(np.unique(np.round(A[used], 6)))
    if n < MIN_POINTS:
        raise Refused("qy_few", n=n, m=MIN_POINTS, a=f"{a_max:g}")
    x = 1.0 - 10.0 ** (-A) if xaxis == "factor" else A
    warn = [] if used.all() else [note("qy_dropped", n=int((~used).sum()), a=f"{a_max:g}")]
    if origin:
        r = core.linfit(x[used], F[used], intercept=False)
        b, se, a0, se_a, dof, r2 = r["slope"], r["se_slope"], 0.0, None, r["n"] - 1, r["r2"]
    else:
        r = line_fit(x[used], F[used])
        b, se, a0, se_a, dof, r2 = (r["b"], math.sqrt(r["cov"][1, 1]), r["a"], math.sqrt(r["cov"][0, 0]), r["dof"], r["r2"])
        if abs(a0) > core.t_quantile(0.975, dof) * se_a and abs(a0) > 0.02 * F[used].max():
            warn.append(note("qy_intercept", p=sig(100 * a0 / F[used].max(), 2)))
    if not b > 0:
        raise Refused("qy_slope")
    return {"slope": b, "se": se, "intercept": a0, "se_intercept": se_a, "dof": dof, "r2": r2, "used": used, "x": x, "F": F,
            "A": A, "n": int(used.sum()), "xaxis": xaxis, "origin": origin, "a_max": a_max, "warnings": warn}


def relative(sample, standard, phi_std, n_sample, n_std, lam_ex_sample, lam_ex_std, corrected, u_phi=None, u_n=None,
             xaxis="factor", origin=False, a_max=A_MAX):
    """sample/standard: (A, F) je Reihe; corrected: True, wenn die Spektren auf die Geräteempfindlichkeit korrigiert sind
    (sonst Ablehnung). u_phi: Standardunsicherheit von Φ_s, u_n: (u(n_x), u(n_s)); beides nur eingegeben."""
    if corrected is not True:
        raise Refused("qy_uncorrected")
    if abs(positive("lam_ex", lam_ex_sample) - positive("lam_ex", lam_ex_std)) > 0.05:
        raise Refused("qy_excitation")
    phi = positive("phi_std", phi_std)
    if phi > 1:
        raise Refused("phi_range")
    s, r = slope(*sample, xaxis, origin, a_max), slope(*standard, xaxis, origin, a_max)
    vals = {"S_x": s["slope"], "S_s": r["slope"], "phi": phi, "n_x": positive("n_index", n_sample),
            "n_s": positive("n_index", n_std)}
    for k in ("n_x", "n_s"):
        if not 1.0 <= vals[k] <= 2.0:
            raise Refused("n_range", v=f"{vals[k]:g}")
    un = u_n or (None, None)
    v, u, parts, missing = propagate(lambda d: d["phi"] * d["S_x"] / d["S_s"] * (d["n_x"] / d["n_s"]) ** 2, vals,
                                     {"S_x": s["se"], "S_s": r["se"], "phi": u_phi, "n_x": un[0], "n_s": un[1]})
    warn = [(k, dict(kw, series="calc_series_" + w)) for w, q in (("sample", s), ("standard", r)) for k, kw in q["warnings"]]
    mx = [float(q["A"][q["used"]].max()) for q in (s, r)]
    if xaxis == "absorbance" and max(mx) > 1.5 * min(mx):
        warn.append(note("qy_ranges", a=sig(mx[0], 2), b=sig(mx[1], 2)))
    if v > 1:
        warn.append(note("phi_above", v=sig(v)))
    return {"phi": v, "u": u, "parts": parts, "missing": missing, "sample": s, "standard": r, "phi_std": phi, "u_phi": u_phi,
            "n": (vals["n_x"], vals["n_s"]), "lam_ex": float(lam_ex_sample), "xaxis": xaxis, "origin": origin,
            "a_max": a_max, "warnings": warn}


@TBL.marks
def methods_text(r, standard="the standard"):
    """Englischer Methodentext aus den benutzten Einstellungen."""
    s, t = r["sample"], r["standard"]
    x = "absorption factor `f` = 1 − 10^(−A)" if r["xaxis"] == "factor" else "absorbance"
    drop = int((~s["used"]).sum() + (~t["used"]).sum())
    m = [f"The fluorescence quantum yield was determined relative to {standard} (Φ = {pm(r['phi_std'], r['u_phi'])}) from "
         f"dilution series with excitation at {core.fmt_lam(r['lam_ex'])} nm. The integrated, spectrally corrected emission (in "
         f"photons) was plotted against the {x} at the excitation wavelength ({s['n']} solutions of the sample, {t['n']} of "
         f"the standard, `A` < {plain(r['a_max'])}) and fitted with a straight line "
         + ("through the origin" if r["origin"] else "with intercept") + " (unweighted least squares).",
         f"The quantum yield was calculated as Φ_x = Φ_std·(S_x/S_std)·(n_x²/n_std²) from the slopes S and the refractive "
         f"indices n_x = {plain(r['n'][0])} and n_std = {plain(r['n'][1])}."]
    if drop:
        m.append(f"{drop} solution{'s' if drop > 1 else ''} with `A` ≥ {plain(r['a_max'])} {'were' if drop > 1 else 'was'} not "
                 "included in the fits.")
    more = [w for k, w in (("phi", "quantum yield of the standard"), ("n_x", "refractive indices")) if k in r["parts"]
            or (k == "n_x" and "n_s" in r["parts"])]
    m.append("The standard uncertainty contains the standard errors of both slopes"
             + (f" and the {uncertainties(more)}" if more else "")
             + ("" if "phi" in r["parts"] else "; the uncertainty of the reference quantum yield is not included") + ".")
    return " ".join(m) + (f"\n\nΦ = {pm(r['phi'], r['u'])} (`R`² = {core.r2_text(s['r2'])} for the sample and "
                          f"{core.r2_text(t['r2'])} for the standard).")
