"""
elucida/core/dosy.py - Diffusionskoeffizient je Signal aus dem Abfall mit der Gradientenstärke (Stejskal-Tanner).

I = I0·exp(−D·b), b = γ²·g²·σ²·δ²·Δ' (Stejskal & Tanner, J. Chem. Phys. 1965, 42, 288). Gradientenform s(ε), ε = 0…1, größter
Wert 1, mit S(ε) = ∫s, σ = S(1), λ = ∫S/σ, κ = ∫S²/σ² (hier aus b = γ²∫(∫g dt')² dt hergeleitet, der Selbsttest rechnet das
Integral numerisch nach; allgemeine Behandlung: Sinnaeve, Concepts Magn. Reson. A 2012, 40A, 39):
  monopolar (Spinecho, STE, LED):  Δ' = Δ + 2(κ − λ)·δ               Rechteck: Δ − δ/3, halber Sinus: Δ − δ/4
  bipolares Paar (Pulse je δ/2):   Δ' = Δ − τ/2 + (κ − λ − ½)·δ/2    Rechteck: Δ − δ/3 − τ/2
Δ: Beginn des ersten Kodier- bis Beginn des ersten Dekodiergradienten; τ: Pause zwischen den beiden Pulsen eines Paars (Ende bis
Beginn). Für Rechtecke stehen beide Formen so im Bruker-Handbuch „DOSY and Diffusion by NMR“ (Kap. 1; bipolar nach Wu, Chen &
Johnson, J. Magn. Reson. A 1995, 115, 260).
Bruker (dasselbe Handbuch, Kap. 4.2): D20 = Δ, P30 = δ, bei bipolaren Programmen P30 = δ/2. Die mit dem Programm „dosy“ erzeugte
Liste difflist enthält bereits σ·g (Kap. 2): `gradient` = „effective“, sonst ginge σ doppelt ein. Einheit hier T/m (1 G/cm = 0.01
T/m). τ zeichnet das Handbuch (Kap. 1) als Pause zwischen den beiden Pulsen eines Paars, nennt aber keinen Parameter dafür (D16 heißt dort
nur „gradient recovery delay“; Pause vermutlich D16 + P2): der Nutzer gibt es an oder bestätigt es.
Bekannt sind nur die Pulsprogramme in PROGRAMS und die Formen in SHAPES (oder eingegebene Formpunkte); alles andere wird
abgelehnt, auch Doppel-STE und INEPT-DOSY. Geglättetes Rechteck (SMSQ…): die genaue Form ist nicht belegt, ihr Integral steckt
aber in der Liste difflist. Darum nur mit „effective“, Δ' wie beim Rechteck; die wahre Form liegt zwischen Rechteck und halbem
Sinus, der Fehler von Δ' ist also höchstens δ/12 (monopolar) bzw. δ/48 (bipolar) und steht als Anteil im Methodentext.
"""
from __future__ import annotations

import math
import re

import numpy as np

from elucida.core import tables as TBL
from elucida.core import uvvis as core
from elucida.core.calc_common import K_B, Refused, columns, levenberg, note, number, plain, pm, positive, sig

GAMMA_H = 2.6752218744e8                         # rad s⁻¹ T⁻¹ (CODATA 2018, Proton)
# Handbuch „DOSY and Diffusion by NMR“, Kap. 4.1 (2D-Serien): Name -> bipolar
PROGRAMS = {"stegp1s": False, "ledgp2s": False, "stebpgp1s": True, "stebpgp1s19": True, "ledbpgp2s": True}
SHAPES = ("rect", "sine", "smooth")
MIN_STEPS = 6
ALPHA_CURVE = 0.99                               # Hinweis „nicht monoexponentiell“: Krümmung auf diesem Niveau von 0 verschieden


def program(name):
    """Pulsprogramm („<ledbpgp2s>“) -> bipolar (bool); unbekannt: Ablehnung."""
    key = str(name).strip().strip("<>").lower()
    if key not in PROGRAMS:
        raise Refused("dosy_program", p=key or "–")
    return PROGRAMS[key]


def shape_name(name):
    """Bruker-Formname („SINE.100“) -> Schlüssel aus SHAPES; unbekannte Form: Ablehnung."""
    key = str(name).strip().strip("<>").split(".")[0].upper()
    if key in ("SINE", "RECT", "SQUARE"):
        return "sine" if key == "SINE" else "rect"
    if key.startswith("SMSQ"):
        return "smooth"
    raise Refused("dosy_shape", s=str(name))


def shape_factors(shape):
    """σ, λ, κ für „rect“, „sine“ (halbe Sinuswelle), „smooth“ (σ unbekannt = None, λ und κ wie Rechteck) oder eine Folge gleich langer Formpunkte (0…1, größter Wert 1)."""
    if isinstance(shape, str):
        if shape not in SHAPES:
            raise Refused("dosy_shape", s=shape)
        return {"rect": (1.0, 0.5, 1 / 3), "sine": (2 / math.pi, 0.5, 0.375), "smooth": (None, 0.5, 1 / 3)}[shape]
    s = columns(shape, least=10)
    if s.min() < 0 or abs(s.max() - 1) > 1e-3:
        raise Refused("dosy_points")
    n = len(s)                                                    # jeder Punkt gilt 1/n der Pulslänge (Treppe)
    S0 = np.concatenate([[0.0], np.cumsum(s)[:-1]]) / n
    sigma = float(s.sum() / n)
    lam = float(np.sum(S0 / n + s / (2 * n * n)))
    kap = float(np.sum(S0 ** 2 / n + S0 * s / (n * n) + s ** 2 / (3 * n ** 3)))
    return sigma, lam / sigma, kap / sigma ** 2


def b_values(g_T_m, delta_s, Delta_s, bipolar, shape, gradient, tau_s=None, gamma=GAMMA_H):
    """b [s/m²] je Gradientenstufe. delta_s: gesamte Kodierdauer δ (bipolar: beide Pulse zusammen, 2·P30); gradient: „peak“
    (Spitzenwert, σ wird angewandt) oder „effective“ (σ·g, z. B. aus difflist), nie vorbelegt; tau_s bei bipolar nötig."""
    if gradient not in ("peak", "effective"):
        raise Refused("dosy_gradient")
    g = columns(g_T_m, least=2)
    if np.any(g < 0):
        raise Refused("dosy_negative")
    d, D = positive("delta", delta_s), positive("Delta", Delta_s)
    sigma, lam, kap = shape_factors(shape)
    if sigma is None and gradient == "peak":
        raise Refused("dosy_smooth_peak")
    if bipolar:
        tau = number("tau", tau_s, 0.0, strict=False)
        eff = D - tau / 2 + (kap - lam - 0.5) * d / 2
        room = D - d - tau
    else:
        eff, room = D + 2 * (kap - lam) * d, D - d
    if room < 0:
        raise Refused("dosy_times")
    return gamma ** 2 * (g * (sigma if gradient == "peak" else 1.0)) ** 2 * d ** 2 * eff


def gamma_of(nucleus):
    """γ [rad s⁻¹ T⁻¹] über das doppelt belegte Frequenzverhältnis Ξ (core.nmr_analysis.XI, Harris 2001)."""
    from elucida.core.nmr_analysis import XI
    if nucleus not in XI:
        raise Refused("dosy_nucleus", n=str(nucleus))
    return GAMMA_H * XI[nucleus] / 100.0


def fit(b, intensity, level=0.95):
    """Ein Signal: I = I0·exp(−D·b), ungewichtete kleinste Quadrate auf den gemessenen Intensitäten. -> dict(D [m² s⁻¹], se,
    ci, I0, r2, n, resid, curved, curve_sign, …). Krümmung: Zusatzglied I0·exp(−D·b + c·b²) signifikant (ALPHA_CURVE)."""
    b, y = columns(b, intensity, least=MIN_STEPS)
    if len(np.unique(b)) < MIN_STEPS:
        raise Refused("few_points", n=len(np.unique(b)), m=MIN_STEPS)
    o = np.argsort(b, kind="stable")
    b, y = b[o], y[o]
    if not y[:2].mean() > 0:
        raise Refused("dosy_start")
    bs, ys = float(b.max()), float(np.abs(y).max())
    x, v = b / bs, y / ys                                          # dimensionslos rechnen
    pos = v > 0.05 * v[:2].mean()
    s0 = -np.polyfit(x[pos], np.log(v[pos]), 1)[0] if pos.sum() >= 2 and np.ptp(x[pos]) > 0 else 1.0
    r = levenberg(lambda p: p[0] * np.exp(np.clip(-p[1] * x, -50, 50)) - v, [v[:2].mean(), s0], [1.0, max(abs(s0), 0.1)])
    t = core.t_quantile(0.5 + level / 2, r["dof"])
    I0, D, se = r["p"][0], r["p"][1], r["se"][1]
    if not r["ok"] or not D - t * se > 0:
        raise Refused("dosy_no_decay")
    warn, curved, sign = [], False, 0
    left = float(np.exp(-D * (x.max() - x.min())))
    if left > 0.5:
        warn.append(note("dosy_little", p=sig(100 * (1 - left), 2)))
    exact = r["ssr"] < 1e-18 * float(v @ v)                       # rauschfrei: Krümmung nicht prüfbar, Fit ist exakt
    if len(x) >= 6 and not exact:
        q = levenberg(lambda p: p[0] * np.exp(np.clip(-p[1] * x + p[2] * x * x, -50, 50)) - v, [I0, D, 0.0],
                      [1.0, max(abs(D), 0.1), max(abs(D), 0.1)])
        if q["ok"] and abs(q["p"][2]) > core.t_quantile(0.5 + ALPHA_CURVE / 2, q["dof"]) * q["se"][2]:
            curved, sign = True, int(np.sign(q["p"][2]))
            warn.append(note("dosy_curved_" + ("up" if sign > 0 else "down")))
    sst = float(np.sum((v - v.mean()) ** 2))
    return {"D": D / bs, "se": se / bs, "ci": ((D - t * se) / bs, (D + t * se) / bs), "I0": I0 * ys, "n": len(b), "t": t,
            "dof": r["dof"], "r2": 1 - r["ssr"] / sst, "b": b, "I": y, "fit": I0 * ys * np.exp(-D * x), "curved": curved,
            "curve_sign": sign, "level": level, "left": left, "warnings": warn,
            "resid": y - I0 * ys * np.exp(-D * x)}


def hydrodynamic_radius(D, T_K, eta_mPas, ci=None):
    """Stokes-Einstein r_H = k_B·T/(6π·η·D) [m] einer Kugel mit haftender Randbedingung. D [m² s⁻¹], η [mPa s]; ci: Grenzen von D
    -> (r_H, halbe Breite aus dem Fit von D oder None). Unsicherheiten von η und T sind nicht enthalten."""
    k = K_B * positive("temp", T_K) / (6 * math.pi * positive("viscosity", eta_mPas) * 1e-3)
    D = positive("diffusion", D)
    return k / D, None if ci is None else (k / ci[0] - k / ci[1]) / 2


def _reduced(shape, k, bipolar):
    if bipolar:
        return "Δ' = Δ − τ/2 " + ("− δ/3" if shape in ("rect", "smooth") else f"− {sig(-(k[2] - k[1] - 0.5) / 2)}δ")
    return "Δ' = Δ " + ("− δ/3" if shape in ("rect", "smooth") else "− δ/4" if shape == "sine" else f"− {sig(2 * (k[1] - k[2]))}δ")


def _marked(text):
    """Griechische Größen markieren, die `si.lines.methods_html` nicht selbst erkennt."""
    return re.sub(r"(?<![`A-Za-zΔ])([γδησΔ])(?![A-Za-zα-ω`])", r"`\1`", text)


def reduced_text(shape, k, bipolar):
    """Δ' als Formel mit Größen-Markierung."""
    return _marked(_reduced(shape, k, bipolar))


@TBL.marks
def methods_text(fits, delta_s, Delta_s, bipolar, shape, gradient, tau_s=None, g_range=None, names=None, nucleus="1H",
                 T_K=None, eta_mPas=None):
    """Englischer Methodentext; fits: Liste aus `fit`, names: Bezeichnung je Signal (z. B. „7.26 ppm“), g_range [T/m]; T_K und
    eta_mPas: dazu die hydrodynamischen Radien."""
    form = {"rect": "rectangular", "sine": "half-sine-shaped", "smooth": "smoothed rectangular"}.get(shape if isinstance(shape, str) else "", "shaped")
    k = shape_factors(shape)
    red = _reduced(shape, k, bipolar)
    one, eff = fits[0], gradient == "effective"
    m = [f"Diffusion coefficients were obtained from the {nucleus} signal intensities at {one['n']} {'effective ' if eff else ''}gradient strengths"
         + (f" ({plain(g_range[0])}–{plain(g_range[1])} T m-1)" if g_range is not None else "")
         + f" by unweighted nonlinear least-squares fits of the Stejskal–Tanner equation `I` = I_0·exp(−`D`γ²`g`²{'' if eff else 'σ²'}δ²Δ') with "
         f"{red}, δ = {plain(delta_s * 1e3)} ms" + (" (total length of the bipolar pair)" if bipolar else "")
         + f", Δ = {plain(Delta_s * 1e3)} ms" + (f", τ = {plain(tau_s * 1e3)} ms" if bipolar else "")
         + f" and {form} gradient pulses "
         + ("(shape factor contained in the effective gradient strength; Δ' taken as for rectangular pulses, which changes `D` by at most "
            f"{sig(100 * delta_s / (48 if bipolar else 12) / (Delta_s - (tau_s or 0) / 2 - delta_s / 3), 2)}%)." if k[0] is None else
            f"(shape factor σ = {sig(k[0])}" + (", contained in the effective gradient strength)." if eff else ").")),
         f"Uncertainties are {100 * one['level']:g}% confidence intervals from the fit; the calibration of the gradient strength is "
         "not included. No correction for convection was applied."]
    bent = [i for i, f in enumerate(fits) if f["curved"]]
    if bent:
        m.append(f"The decay deviated significantly (`p` < {1 - ALPHA_CURVE:.2g}, additional quadratic term in the exponent) from "
                 f"a single exponential for {len(bent)} of {len(fits)} signals; the values of these signals are apparent "
                 "diffusion coefficients.")
    radii = [hydrodynamic_radius(f["D"], T_K, eta_mPas, f["ci"]) for f in fits] if T_K is not None and eta_mPas is not None else None
    if radii:
        m.append(f"Hydrodynamic radii were calculated with the Stokes–Einstein equation r_H = k_B`T`/(6πη`D`) for η = {plain(eta_mPas)} mPa s "
                 f"and `T` = {plain(T_K)} K, assuming spherical particles that are large compared with the solvent molecules (stick boundary "
                 "condition); their uncertainties contain only the fit of `D`.")
    names = names or [f"signal {i + 1}" for i in range(len(fits))]
    text = _marked(" ".join(m).replace("6πη", "6π`η`").replace("γ²`g`²", "`γ`²`g`²").replace("δ²Δ'", "`δ`²`Δ`'"))
    return text + "\n\n" + "; ".join(
        (f"{n}: " if len(fits) > 1 or names[0] != "signal 1" else "") + f"`D` = {pm(f['D'], f['t'] * f['se'], 'm2 s-1')}"
        + (" (apparent)" if f["curved"] else "") + (f", r_H = {pm(radii[i][0] * 1e10, radii[i][1] * 1e10, 'Å')}" if radii else "")
        for i, (n, f) in enumerate(zip(names, fits))) + "."
