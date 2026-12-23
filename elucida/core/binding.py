"""
elucida/core/binding.py - 1:1-Bindungskonstante aus UV-Vis- oder Emissionstitration, globaler Fit über mehrere λ.

Exaktes Modell H + G ⇌ HG (Thordarson, Chem. Soc. Rev. 2011, 40, 1305; Hibbert & Thordarson, Chem. Commun. 2016, 52, 12792):
  [HG] = 2·H_t·G_t/(b + √(b² − 4·H_t·G_t)), b = H_t + G_t + 1/K  (Form ohne Auslöschung)
  Signal(λ) = s_H(λ)·[H] + s_HG(λ)·[HG] (+ s_G(λ)·[G], wenn der Gast selbst beiträgt).
H_t und G_t sind die Gesamtkonzentrationen jeder Lösung nach Verdünnung (`totals`). Eine gemeinsame Konstante K für alle λ, die
Signalbeiträge je λ linear (variable Projektion). Keine linearisierten Auftragungen (Benesi-Hildebrand u. ä.).
95-%-Intervall von log K: Residuen je Lösung zusammengefasst (Sandwich-Schätzer, Liang & Zeger, Biometrika 1986, 73, 13) und mit
dem Hebel der Lösung korrigiert (Jackknife-Form HC3/CR3, MacKinnon & White, J. Econometrics 1985, 29, 305), t(0,975; Lösungen −
Parameter je λ). Grund: Volumen- und Konzentrationsfehler treffen alle λ einer Lösung gemeinsam. Nachgerechnet an erfundenen
Titrationen (14 Lösungen, 1 bis 101 λ, Fehler der Gastmenge 0–2 %) überdeckt es K in 90–99 % der Fälle; das übliche Intervall
des globalen Fits (alle λ unabhängig, `ci_independent`) bei 2 % Fehler und 21 bis 101 λ nur in 15–56 %.
Ob K überhaupt bestimmt ist: F-Test gegen „keine Bindung“ (P_BIND), dann das Profil der Fehlerquadratsumme, SSR(K) ≤
SSR_min·(1 + F(0,95; 1, ν)/ν) (Bates & Watts, Nonlinear Regression Analysis, 1988, Kap. 6): nach einer Seite offen -> Ablehnung
mit der Schranke. Umfasst das Intervall mehr als den Faktor WIDE, gibt es nur den Bereich (zwischen 5 und 10 lagen einzelne K um
das 15-Fache daneben). Bei sehr fester Bindung bestimmen Konzentrationsfehler das Ergebnis: über K·H_t = TIGHT[1] Ablehnung (bei
250 und 2 % Fehler nur noch 84 % Treffer).
Emission nur bei A < 0.1 der Lösungen der Konzentration proportional.
"""
from __future__ import annotations

import math

import numpy as np

from elucida.core import tables as TBL
from elucida.core import uvvis as core
from elucida.core.calc_common import Refused, columns, f_quantile_1, note, plain, positive, pm, sig

MIN_POINTS = 6
WIDE = 5.0                                      # Intervall von K weiter als dieser Faktor: keine Zahl
TIGHT = (20.0, 100.0)                           # K·H_t: ab hier Hinweis bzw. Ablehnung
P_BIND = 0.01                                   # Niveau des F-Tests „Bindung verbessert den Fit“
LOG_K = (-1.0, 12.0)                            # Suchbereich log10(K/M⁻¹)


def totals(V0_mL, added_mL, H0_M, G_stock_M, H_in_titrant_M=0.0):
    """Gesamtkonzentrationen nach Zugabe (kumulierte Volumina added_mL, additive Volumina): -> (H_t, G_t) in mol/L.
    H_in_titrant_M: Wirt in der Titrantlösung (gleich H0: konstante Wirtkonzentration)."""
    v0, h0, g0 = positive("volume", V0_mL), positive("conc_host", H0_M), positive("conc_guest", G_stock_M)
    v = np.atleast_1d(np.asarray(added_mL, float))
    if not np.all(np.isfinite(v)) or np.any(v < 0) or np.any(np.diff(v) < 0):
        raise Refused("volumes")
    return (h0 * v0 + float(H_in_titrant_M) * v) / (v0 + v), g0 * v / (v0 + v)


def complex_conc(H, G, K):
    """[HG] in mol/L, exakt und ohne Auslöschung."""
    H, G = np.asarray(H, float), np.asarray(G, float)
    b = H + G + 1.0 / K
    return 2.0 * H * G / (b + np.sqrt(np.maximum(b * b - 4.0 * H * G, 0.0)))


def _design(H, G, K, guest):
    c = complex_conc(H, G, K)
    return np.column_stack([H - c, c] + ([G - c] if guest else []))


def _solve(H, G, Y, K, guest):
    X = _design(H, G, K, guest)
    n = np.maximum(np.linalg.norm(X, axis=0), 1e-300)
    c, *_ = np.linalg.lstsq(X / n, Y, rcond=None)
    r = Y - (X / n) @ c
    return float(np.sum(r * r)), c / n[:, None], r, X


def runs_p(signs):
    """Einseitige Wahrscheinlichkeit für höchstens so viele Vorzeichenwechsel bei zufälliger Folge (Wald & Wolfowitz, Ann.
    Math. Stat. 1940, 11, 147; exakt ausgezählt)."""
    s = [bool(v) for v in signs]
    a, b = sum(s), len(s) - sum(s)
    if not a or not b:
        return 2.0 / 2.0 ** len(s)
    runs, tot, p = 1 + sum(x != y for x, y in zip(s, s[1:])), math.comb(a + b, a), 0
    for k in range(2, runs + 1):
        i = k // 2
        p += (2 * math.comb(a - 1, i - 1) * math.comb(b - 1, i - 1) if k % 2 == 0 else
              math.comb(a - 1, i) * math.comb(b - 1, i - 1) + math.comb(a - 1, i - 1) * math.comb(b - 1, i))
    return p / tot


def fit(H_M, G_M, Y, lam_nm, signal, guest_signal, path_cm=1.0, A_ex_max=None, level=0.95):
    """H_M, G_M: Gesamtkonzentrationen je Lösung [mol/L]; Y: (Lösungen × λ); signal: „absorbance“ oder „emission“, nie
    vorbelegt; guest_signal: trägt der freie Gast bei diesen λ bei? A_ex_max: größte Absorbanz bei der Anregung (Emission).
    -> dict(K [M⁻¹], ci, se_logK, ci_independent, coef (Zeilen H, HG[, G]; bei Absorbanz ε in M⁻¹ cm⁻¹), fit, resid, bound, …)."""
    if signal not in ("absorbance", "emission") or guest_signal is None:
        raise Refused("signal_kind")
    H, G = columns(H_M, G_M, least=MIN_POINTS)
    Y = np.asarray(Y, float)
    Y = Y[:, None] if Y.ndim == 1 else Y
    lam = np.atleast_1d(np.asarray(lam_nm, float))
    if Y.shape != (len(H), len(lam)):
        raise Refused("lengths")
    if not np.all(np.isfinite(Y)):
        raise Refused("not_finite")
    if np.any(H <= 0) or np.any(G < 0):
        raise Refused("conc_positive")
    nG = len(np.unique(np.round(G / G.max(), 9))) if G.max() > 0 else 1
    if nG < MIN_POINTS:
        raise Refused("few_ratios", n=nG, m=MIN_POINTS)
    ncol, m = 2 + bool(guest_signal), len(lam)
    dof = Y.size - ncol * m - 1
    if dof < 3:
        raise Refused("few_points", n=len(H), m=ncol + 4)

    def ssr(x):
        return _solve(H, G, Y, 10.0 ** x, guest_signal)[0]
    grid = np.linspace(*LOG_K, 261)
    val = np.array([ssr(x) for x in grid])
    i = int(np.argmin(val))
    lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]
    q = (math.sqrt(5) - 1) / 2                                     # Goldener Schnitt: ein Parameter, keine Ableitung nötig
    a, b = hi - q * (hi - lo), lo + q * (hi - lo)
    fa, fb = ssr(a), ssr(b)
    while hi - lo > 1e-9:
        if fa <= fb:
            hi, b, fb = b, a, fa
            a = hi - q * (hi - lo)
            fa = ssr(a)
        else:
            lo, a, fa = a, b, fb
            b = lo + q * (hi - lo)
            fb = ssr(b)
    x = (lo + hi) / 2
    best, coef, R, _ = _solve(H, G, Y, 10.0 ** x, guest_signal)
    exact = best <= 1e-16 * float(np.sum(Y * Y))                     # rauschfrei: Residuen sind nur Rechengenauigkeit
    best = max(best, 1e-24 * float(np.sum(Y * Y)), 1e-300)
    limit = best * (1 + f_quantile_1(level, dof) / dof)

    def bound(direction):
        """Grenze des Profils in dieser Richtung oder None (bis zum Rand des Suchbereichs unter der Schwelle)."""
        prev = x
        for g in (grid[grid > x] if direction > 0 else grid[grid < x][::-1]):
            if ssr(g) > limit:
                u, v = prev, g
                for _ in range(60):
                    w = (u + v) / 2
                    u, v = (u, w) if ssr(w) > limit else (w, v)
                return (u + v) / 2
            prev = g
        return None
    xl, xu = bound(-1), bound(+1)
    # Verbessert die Bindung den Fit überhaupt? F-Test gegen „Signal nur aus freiem Wirt (und Gast)“, sonst wären auch die
    # Schranken Zufall
    X0 = _design(H, G, 1e-30, guest_signal)[:, [0, 2] if guest_signal else [0]]
    X0 = X0 / np.linalg.norm(X0, axis=0)
    ssr0 = float(np.sum((Y - X0 @ np.linalg.lstsq(X0, Y, rcond=None)[0]) ** 2))
    F = (ssr0 - best) / (m + 1) / (best / dof)
    if core._betai(dof / 2.0, (m + 1) / 2.0, dof / (dof + (m + 1) * max(F, 0.0))) > P_BIND:
        raise Refused("k_unknown")
    if xl is None and xu is None:
        raise Refused("k_unknown")
    if xu is None:
        raise Refused("k_lower", k=sig(10.0 ** xl, 2))
    if xl is None:
        raise Refused("k_upper", k=sig(10.0 ** xu, 2))
    K = 10.0 ** x
    s2 = best / dof
    # Ableitung nach log10 K, senkrecht zu den linearen Anteilen (variable Projektion)
    h = 1e-4
    D = (_design(H, G, 10.0 ** (x + h), guest_signal) - _design(H, G, 10.0 ** (x - h), guest_signal)) / (2 * h) @ coef
    X = _design(H, G, K, guest_signal)
    Q, _ = np.linalg.qr(X / np.maximum(np.linalg.norm(X, axis=0), 1e-300))
    D = D - Q @ (Q.T @ D)
    dd = float(np.sum(D * D))
    se = math.sqrt(s2 / dd)
    # Beitrag je Lösung (alle λ einer Lösung gehören zusammen), Residuen mit dem Hebel der Lösung korrigiert (CR3)
    n = len(H)
    lever = np.sum(Q * Q, axis=1) + np.sum(D * D, axis=1) / dd
    g = np.sum(D * R, axis=1) / np.maximum(1.0 - lever, 1e-6)
    se_pts = math.sqrt(float(g @ g) * (n - 1) / n) / dd
    c = complex_conc(H, G, K)
    frac = c / H
    warn = []
    half = core.t_quantile(0.5 + level / 2, n - ncol - 1) * se_pts
    U = np.linalg.svd(R, full_matrices=False)[0]                   # stärkstes gemeinsames Muster der Residuen entlang der Titration
    p = 1.0 if exact else runs_p(U[np.argsort(G / H, kind="stable"), 0] > 0)
    if K * H.max() > TIGHT[1] and not exact:
        raise Refused("k_tight", c=sig(K * H.max(), 2), k=sig(TIGHT[1] / H.max(), 1))
    a, b = min(x - half, xl), max(x + half, xu)
    if 10.0 ** (b - a) > WIDE:
        raise Refused("k_model" if p < 0.05 else "k_wide", a=sig(10.0 ** a, 2), b=sig(10.0 ** b, 2))
    if p < 0.05:
        warn.append(note("resid_trend"))
    if frac.max() < 0.5:
        warn.append(note("low_bound", p=sig(100 * frac.max(), 2)))
    if K * H.max() > TIGHT[0]:
        warn.append(note("tight", c=sig(K * H.max(), 2)))
    if signal == "emission" and not (A_ex_max is not None and 0 <= float(A_ex_max) < 0.1):
        warn.append(note("inner_filter"))
    if signal == "absorbance":
        coef = coef / positive("path", path_cm)
        if np.any(coef[:2] < -0.05 * np.abs(coef[:2]).max()):
            warn.append(note("eps_negative"))
    return {"K": K, "logK": x, "ci": (10.0 ** (x - half), 10.0 ** (x + half)), "se_logK": se_pts,
            "ci_independent": (10.0 ** xl, 10.0 ** xu), "se_independent": se, "t_dof": n - ncol - 1, "coef": coef, "lam": lam,
            "fit": Y - R, "resid": R, "rmsd": math.sqrt(float(np.mean(R * R))), "bound": frac, "dof": dof, "n": n, "m": m,
            "H": H, "G": G, "signal": signal, "guest": bool(guest_signal), "path": float(path_cm), "level": level,
            "A_ex_max": A_ex_max, "p_runs": p, "warnings": warn}


@TBL.marks
def methods_text(r, host="host", guest="guest", diluted=True):
    """Englischer Methodentext aus den benutzten Einstellungen. diluted: Gesamtkonzentrationen aus den Volumina."""
    lam = [core.fmt_lam(v) for v in r["lam"]]
    what = "absorbances" if r["signal"] == "absorbance" else "emission intensities"
    where = f"at {lam[0]} nm" if len(lam) == 1 else (f"at {', '.join(lam)} nm" if len(lam) <= 6 else
                                                     f"at {len(lam)} wavelengths between {min(map(int, lam))} and "
                                                     f"{max(map(int, lam))} nm")
    m = [f"The association constant was obtained by a {'global ' if r['m'] > 1 else ''}nonlinear least-squares fit of the {what} "
         f"{where} of {r['n']} solutions to the exact 1:1 binding model (quadratic equation for the concentration of the "
         f"complex, without assuming an excess of {guest})"
         + (", with one common constant for all wavelengths" if r["m"] > 1 else "") + ".",
         f"The total concentrations of {host} and {guest} "
         + ("were corrected for the dilution on addition of the titrant." if diluted else "were used as prepared."),
         f"The signal contributions of free {host}" + (f", free {guest}" if r["guest"] else "") + " and complex were determined "
         "linearly at each wavelength" + ("." if r["guest"] else f"; free {guest} was taken as not contributing."),
         f"The {100 * r['level']:g}% confidence interval of log `K` was calculated from the residuals "
         + ("pooled for each solution (cluster-robust covariance), because errors in volume and concentration affect all "
            "wavelengths of a solution together" if r["m"] > 1 else "with a heteroscedasticity-robust covariance")
         + f", with `t`({0.5 + r['level'] / 2:g}; {r['t_dof']})."]
    if r["signal"] == "emission":
        m.append("No correction for inner-filter effects was applied" + (
            f" (absorbance at the excitation wavelength ≤ {plain(r['A_ex_max'])})." if r["A_ex_max"] is not None else "."))
    lo, hi = r["ci"]
    return (" ".join(m) + f"\n\n`K` = {pm(r['K'], None)} M-1 ({100 * r['level']:g}% interval {sig(lo)} to {sig(hi)} M-1); up to "
            f"{sig(100 * float(r['bound'].max()), 2)}% of the {host} bound; root-mean-square residual {sig(r['rmsd'], 2)}.")
