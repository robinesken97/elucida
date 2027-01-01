"""elucida/core/first_order.py - Zerfall erster Ordnung mit Endwert, I(t) = I∞ + (I0 − I∞)·exp(−k·t), und die Prüfung, ob die
Abweichungen vom Fit einen Gang haben. Ohne Endwert rechnet weiter `tabs/epr.fit_first_order`; ohne Qt.
"""
from __future__ import annotations

import numpy as np

from elucida.core import uvvis as core
from elucida.core.binding import runs_p

MIN_POINTS = 4                         # k, I0 und I∞: erst ab vier Punkten gibt es ein Intervall
TREND_P, TREND_REL = 0.05, 1e-3        # Gang: Vorzeichenfolge seltener als 5 %, und mehr als ein Tausendstel des größten Werts
END_Q = 0.995                          # zweite Prüfung: Endwert verbessert den Fit deutlich (F-Test, 1 %)
FLAT = 0.02                            # k·t_Ende darunter: im Rauschen nicht von einer Geraden zu trennen, I∞ unbestimmt


def has_trend(resid, values):
    """Liegen die Punkte abschnittsweise über und unter der Kurve (Vorzeichenfolge, `binding.runs_p`)?"""
    r, v = np.asarray(resid, float), np.asarray(values, float)
    if len(r) < 4 or np.sqrt(np.mean(r * r)) <= TREND_REL * np.max(np.abs(v)):
        return False
    return runs_p(r > 0) < TREND_P


def end_helps(t, I, ssr):
    """Beschreibt ein Endwert die Punkte deutlich besser als der Fit auf null (Quadratsumme ssr)? F-Test mit 1 und n − 3
    Freiheitsgraden, ab fünf Punkten; bei wenigen Punkten ist die Vorzeichenfolge allein blind."""
    t, I = np.asarray(t, float), np.asarray(I, float)
    n = len(t)
    if n < 5 or np.sqrt(ssr / n) <= TREND_REL * np.max(np.abs(I)):
        return False
    f = fit_with_end(t, I)
    if f is None:
        return False
    r = I - curve(f, t - f["t0"])
    return (ssr - float(r @ r)) * (n - 3) > core.t_quantile(END_Q, n - 3) ** 2 * float(r @ r)


def fit_with_end(t, I):
    """Kleinste Quadrate auf den gemessenen Werten; I0 und I∞ linear, k > 0. 95-%-Intervalle aus s²(JᵀJ)⁻¹ mit n − 3
    Freiheitsgraden. None: weniger als vier Punkte, oder die Kurve wird nicht flacher (I∞ unbestimmt: nichts schätzen).
    -> dict wie `fit_first_order`, dazu end, ci_end."""
    t, I = np.asarray(t, float), np.asarray(I, float)
    o = np.argsort(t, kind="stable")
    t0 = float(t[o][0]) if len(t) else 0.0
    t, I = t[o] - t0, I[o]
    n = len(t)
    if n < MIN_POINTS or not t[-1] > 0 or len(np.unique(t)) < MIN_POINTS or not np.ptp(I) > 0:
        return None

    def solve(k):
        X = np.column_stack([np.exp(-k * t), np.ones(n)])
        c = np.linalg.lstsq(X, I, rcond=None)[0]
        r = I - X @ c
        return float(r @ r), c, r
    u = np.linspace(np.log(1e-3 / t[-1]), np.log(50.0 / np.min(np.diff(np.unique(t)))), 241)
    i = int(np.argmin([solve(np.exp(v))[0] for v in u]))
    a, b = u[max(0, i - 1)], u[min(len(u) - 1, i + 1)]
    for _ in range(80):                                      # Goldener Schnitt in ln k
        c1, c2 = b - 0.6180339887498949 * (b - a), a + 0.6180339887498949 * (b - a)
        a, b = (a, c2) if solve(np.exp(c1))[0] <= solve(np.exp(c2))[0] else (c1, b)
    k = float(np.exp((a + b) / 2))
    ssr, (amp, end), r = solve(k)
    if k * t[-1] < FLAT or i == len(u) - 1:
        return None
    e = np.exp(-k * t)
    J = np.column_stack([-amp * t * e, e, np.ones(n)])
    s = np.linalg.norm(J, axis=0)
    if not s.all() or np.linalg.cond(J / s) > 1e8:
        return None
    se = np.sqrt(np.diag(np.linalg.inv((J / s).T @ (J / s))) * ssr / (n - 3)) / s
    z = core.t_quantile(0.975, n - 3)
    ss = float(np.sum((I - I.mean()) ** 2))
    return {"k": k, "I0": float(amp + end), "se_k": float(se[0]), "ci_k": (k - z * float(se[0]), k + z * float(se[0])), "n": n,
            "n_all": n, "t0": t0, "r2": 1 - ssr / ss, "trend": has_trend(r, I), "end": float(end),
            "ci_end": (float(end - z * se[2]), float(end + z * se[2]))}


def curve(f, t):
    """Fitkurve zu einer Zeit ab dem ersten Punkt."""
    end = f.get("end") or 0.0
    return end + (f["I0"] - end) * np.exp(-f["k"] * np.asarray(t, float))
