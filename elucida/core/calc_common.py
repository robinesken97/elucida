"""
elucida/core/calc_common.py - Unterbau der Rechenkerne ohne Oberfläche (cell_efficiency, qnmr, dosy, evans,
quantum_yield, binding, eyring, electrolysis, chromatography, thermal, energy_axis).

- `Refused`: Ablehnung mit Schlüssel und Werten; der Text folgt der Programmsprache (`calc_texts`).
- `note`: Hinweis zu einem gültigen Ergebnis als (Schlüssel, Werte), Text über `note_text`.
- `levenberg`: kleinste Quadrate mit voller Kovarianz s²(JᵀJ)⁻¹, s² = SSR/(n − p) (Bevington & Robinson, Data Reduction
  and Error Analysis, 3. Aufl. 2003, Kap. 8).
- `propagate`: lineare Fortpflanzung eingegebener, unabhängiger Standardunsicherheiten (GUM, JCGM 100:2008, Gl. 10).
  Fehlende Eingaben zählen nicht mit und werden genannt, nie geschätzt.
"""
from __future__ import annotations

import math

import numpy as np

from elucida.app import i18n
from elucida.core import calc_texts  # noqa: F401  trägt die Texte in i18n ein
from elucida.core import uvvis as core

# CODATA 2018 (seit der SI-Revision 2019 exakt, außer µ_B)
R_GAS = 8.314462618                    # J mol⁻¹ K⁻¹
FARADAY = 96485.33212                  # C mol⁻¹
K_B = 1.380649e-23                     # J K⁻¹
H_PLANCK = 6.62607015e-34              # J s
N_A = 6.02214076e23                    # mol⁻¹
MU_B = 9.2740100783e-24                # J T⁻¹
KELVIN = 273.15


def _word(v):
    return i18n.T(v) if isinstance(v, str) and v.startswith("calc_") and v in i18n.TEXTS else v


def note(key, **kw):
    """Hinweis zu einem gültigen Ergebnis: (Schlüssel, Werte)."""
    return "calc_" + key, kw


def note_text(item):
    """Hinweis oder Ablehnung (Schlüssel, Werte) in der Programmsprache; Größennamen („calc_q_…“) werden übersetzt."""
    key, kw = item
    return i18n.T(key, **{k: _word(v) for k, v in kw.items()})


class Refused(ValueError):
    """Keine Zahl statt einer fragwürdigen: `key` (mit „calc_“) und `kw`; str() folgt der Programmsprache."""

    def __init__(self, key, **kw):
        self.key, self.kw = "calc_" + key, kw
        super().__init__(self.key)

    def __str__(self):
        return note_text((self.key, self.kw))


# ---------------------------------------------------------------------------- Eingaben prüfen
def number(name, v, low=None, strict=True):
    """Eingegebene Zahl prüfen: fehlt sie, ist sie nicht endlich oder nicht größer als `low`, wird abgelehnt."""
    if v is None or isinstance(v, bool):
        raise Refused("need", q="calc_q_" + name)
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise Refused("need", q="calc_q_" + name) from None
    if not math.isfinite(v):
        raise Refused("need", q="calc_q_" + name)
    if low is not None and (v <= low if strict else v < low):
        raise Refused("too_small", q="calc_q_" + name, v=f"{v:g}", low=f"{low:g}")
    return v


def positive(name, v):
    return number(name, v, 0.0)


def columns(*arrays, least=2):
    """Messreihen: gleich lang, endlich, mindestens `least` Punkte. Fehlwerte werden nie still entfernt."""
    try:
        out = [np.asarray(a, float).ravel() for a in arrays]
    except (TypeError, ValueError):
        raise Refused("not_finite") from None
    if len({len(a) for a in out}) != 1:
        raise Refused("lengths")
    if any(not np.all(np.isfinite(a)) for a in out):
        raise Refused("not_finite")
    if len(out[0]) < least:
        raise Refused("few_points", n=len(out[0]), m=least)
    return out if len(out) > 1 else out[0]


def rising(x, name="time"):
    """Streng steigende Achse, sonst Ablehnung."""
    if np.any(np.diff(x) <= 0):
        raise Refused("not_rising", q="calc_q_" + name)
    return x


def trapezoid(y, x):
    """Trapezsumme (eigene Zeile: np.trapz/np.trapezoid heißen je numpy-Version anders)."""
    y, x = np.asarray(y, float), np.asarray(x, float)
    return float(np.sum((y[1:] + y[:-1]) * np.diff(x)) / 2.0)


def cut(x, y, a, b):
    """Ausschnitt [a, b] mit linear interpolierten Randpunkten; Grenzen außerhalb der Messung: Ablehnung."""
    if not a < b:
        raise Refused("limits", a=f"{a:g}", b=f"{b:g}")
    if a < x[0] or b > x[-1]:
        raise Refused("outside", a=f"{a:g}", b=f"{b:g}", lo=f"{x[0]:g}", hi=f"{x[-1]:g}")
    m = (x > a) & (x < b)
    return (np.concatenate([[a], x[m], [b]]),
            np.concatenate([[np.interp(a, x, y)], y[m], [np.interp(b, x, y)]]))


# ---------------------------------------------------------------------------- Rechnen
def propagate(f, values, u):
    """f(dict) -> Zahl; values {Name: Wert}, u {Name: Standardunsicherheit oder None}. u² = Σ (∂f/∂x)²·u(x)², Ableitungen
    als zentrale Differenzen. -> (Wert, u oder None ohne jede Eingabe, {Name: Beitrag}, [Namen ohne Unsicherheit])."""
    bad = set(u or {}) - set(values)
    if bad:
        raise KeyError(f"uncertainty for unknown quantity: {sorted(bad)}")
    v0, parts, missing = float(f(values)), {}, []
    for k, x in values.items():
        s = (u or {}).get(k)
        if s is None:
            missing.append(k)
            continue
        s = float(s)
        if not math.isfinite(s) or s < 0:
            raise Refused("bad_u")
        h = max(abs(x), s, 1e-300) * 1e-5
        parts[k] = abs(f(dict(values, **{k: x + h})) - f(dict(values, **{k: x - h}))) / (2 * h) * s
    return v0, math.sqrt(sum(p * p for p in parts.values())) if parts else None, parts, missing


def jacobian(res, p, scale):
    J = np.empty((len(res(p)), len(p)))
    for k in range(len(p)):
        d = np.zeros(len(p))
        d[k] = 1e-5 * scale[k]
        J[:, k] = (res(p + d) - res(p - d)) / (2 * d[k])
    return J


def levenberg(res, p0, scale=None, iters=200):
    """Levenberg-Marquardt auf den Residuen res(p). scale: typische Größe je Parameter (Schrittweite der Ableitung).
    -> dict(p, cov, se, ssr, dof, ok). cov = s²(JᵀJ)⁻¹; singulär oder ohne Freiheitsgrad: cov/se = NaN, ok = False."""
    p = np.asarray(p0, float).copy()
    scale = np.maximum(np.abs(p), 1e-12) if scale is None else np.asarray(scale, float)
    r = res(p)
    cost, lam, done = float(r @ r), 1e-3, False
    for _ in range(iters):
        J = jacobian(res, p, scale)
        H, g = J.T @ J, J.T @ r
        better = False
        for _ in range(25):
            try:
                step = np.linalg.solve(H + lam * np.diag(np.maximum(np.diag(H), 1e-300)), -g)
            except np.linalg.LinAlgError:
                lam *= 10
                continue
            r2 = res(p + step)
            c2 = float(r2 @ r2)
            if np.isfinite(c2) and c2 <= cost:
                better = True
                break
            lam *= 5
        if not better:
            done = True                                   # kein Abstieg mehr möglich: Minimum erreicht
            break
        small = np.all(np.abs(step) <= 1e-10 * np.maximum(np.abs(p), scale))
        p, r, cost, lam = p + step, r2, c2, max(lam / 5, 1e-12)
        if small:
            done = True
            break
    J = jacobian(res, p, scale)
    dof = len(r) - len(p)
    cov = np.full((len(p), len(p)), np.nan)
    if dof > 0:
        n = np.sqrt(np.maximum(np.sum(J * J, axis=0), 1e-300))    # Spalten normieren: Kondition ohne Einheiten
        H = (J / n).T @ (J / n)
        if np.linalg.cond(H) < 1e13:
            cov = np.linalg.inv(H) / np.outer(n, n) * cost / dof
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    return {"p": p, "cov": cov, "se": se, "ssr": cost, "dof": dof, "ok": bool(done and np.all(np.isfinite(se)))}


def line_fit(x, y, w=None):
    """Gerade y = a + b·x (w: relative Gewichte 1/u²) mit voller Kovarianz s²(XᵀWX)⁻¹; `core.linfit` liefert die
    Kovarianz von a und b nicht. x wird zentriert (Kondition). -> dict(a, b, cov [[aa, ab], [ab, bb]], dof, s2, r2)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    w = np.ones_like(x) if w is None else np.asarray(w, float)
    xm = float(w @ x / w.sum())
    ym = float(w @ y / w.sum())
    sxx = float(w @ (x - xm) ** 2)
    if not sxx > 0:
        raise Refused("same_x")
    b = float(w @ ((x - xm) * (y - ym)) / sxx)
    res = y - ym - b * (x - xm)
    dof = len(x) - 2
    s2 = float(w @ res ** 2) / dof if dof > 0 else math.nan
    vb, vm = s2 / sxx, s2 / float(w.sum())
    sst = float(w @ (y - ym) ** 2)
    return {"a": ym - b * xm, "b": b, "cov": np.array([[vm + xm * xm * vb, -xm * vb], [-xm * vb, vb]]), "dof": dof,
            "s2": s2, "r2": 1 - float(w @ res ** 2) / sst if sst > 0 else math.nan, "resid": res, "n": len(x)}


def f_quantile_1(p, dof):
    """Quantil der F-Verteilung mit (1, dof) Freiheitsgraden: t²."""
    return core.t_quantile(0.5 + p / 2.0, dof) ** 2


# ---------------------------------------------------------------------------- Zahlen im englischen Methodentext
def sig(v, n=3):
    """Zahl mit n gültigen Stellen, kaufmännisch gerundet; sehr große/kleine als „1.23 × 10^-4“ (core.sci_text)."""
    v = float(v)
    if v == 0:
        return "0"
    if not 1e-3 <= abs(v) < 1e5:
        return ("−" if v < 0 else "") + core.sci_text(abs(v), n)
    d = n - 1 - math.floor(math.log10(abs(v)))
    s = f"{core.round_half_up(v, d):.{max(d, 0)}f}"
    return s.replace("-", "−")


def plain(v):
    """Eingegebene Zahl, wie sie eingetippt ist (höchstens 6 Stellen, ohne Nullen am Ende)."""
    v = float(v)
    return ("−" if v < 0 else "") + (f"{abs(v):.6g}" if v == 0 or 1e-4 <= abs(v) < 1e6 else core.sci_text(abs(v)))


def pm(v, u, unit="", n=3):
    """„1.23 ± 0.04 unit“ (Stellen nach dem Fehler, core.fmt_ve); ohne Unsicherheit nur der Wert mit n Stellen."""
    unit = " " + unit if unit else ""
    if u is None or not math.isfinite(u) or u <= 0:
        return sig(v, n) + unit
    if 1e-3 <= abs(v) < 1e5:
        a, e = core.fmt_ve(v, u)
        return f"{a} ± {e}{unit}"
    ex = math.floor(math.log10(abs(v)))
    a, e = core.fmt_ve(v / 10.0 ** ex, u / 10.0 ** ex)
    return f"({a} ± {e}) × 10^{ex}{unit}"


def listed(words):
    """„a, b and c“."""
    words = list(words)
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1] if words else ""


def uncertainties(words):
    """„uncertainty of the a“ / „uncertainties of the a, b and c“."""
    words = list(words)
    return ("uncertainty" if len(words) == 1 else "uncertainties") + " of the " + listed(words)


def cap(s):
    return s[:1].upper() + s[1:]
