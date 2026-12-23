"""elucida/core/fade.py - Kapazitätsverlust je Zyklus und je Tag aus einem Fit der Entladekapazität (H-Zelle), ohne Oberfläche.

Ungewichtete lineare Regression (kleinste Quadrate), Standardfehler der Steigung s/√Sxx mit s² = SSR/(n − 2).
- linear: Q = a + b·x; Verlust = −100·b/Q_fit(x₀), Bezug ist der Fitwert am ersten gefitteten Zyklus (als exakt genommen).
- exponentiell: ln Q = a − k·x; Verlust je Einheit = 100·(1 − e^(−k)), bezogen auf die jeweilige Kapazität; der Standardfehler von
  k ist linear fortgepflanzt (100·e^(−k)·s_k).
x ist die Zyklusnummer bzw. (eigener Fit) die Zeit am Ende der Entladung in Tagen. R² in der gefitteten Größe (Q bzw. ln Q)."""
from __future__ import annotations

import numpy as np

MODELS = ("lin", "exp")
DAY = 86400.0
MIN_POINTS = 3


def regress(x, y):
    """-> dict(a, b, se (der Steigung), r2 oder None bei konstantem y)"""
    x, y = np.asarray(x, float), np.asarray(y, float)
    dx, dy = x - x.mean(), y - y.mean()
    sxx, syy = float(dx @ dx), float(dy @ dy)
    b = float(dx @ dy) / sxx
    a = float(y.mean() - b * x.mean())
    ssr = float(np.sum((y - a - b * x) ** 2))
    return {"a": a, "b": b, "se": float(np.sqrt(ssr / (len(x) - 2) / sxx)), "r2": 1.0 - ssr / syy if syy > 0 else None}


def rate(x, q, model):
    """Verlust in % je Einheit von x -> dict(loss, se, r2, a, b) (a, b: Fit von Q bzw. ln Q)."""
    f = regress(x, q if model == "lin" else np.log(q))
    if model == "lin":
        ref = f["a"] + f["b"] * float(x[0])
        if not ref > 0:
            return None
        loss, se = -100.0 * f["b"] / ref, 100.0 * f["se"] / ref
    else:
        keep = float(np.exp(f["b"]))
        loss, se = 100.0 * (1.0 - keep), 100.0 * keep * f["se"]
    return dict(f, loss=loss, se=se)


def value(f, x, model):
    """Fitwert(e) der Kapazität [mAh]."""
    y = f["a"] + f["b"] * np.asarray(x, float)
    return y if model == "lin" else np.exp(y)


def fit(points, model, last=None):
    """points: [(Zyklus, Q_Entladen [mAh], Ende der Entladung [s] oder None)] der ausgewerteten Zyklen, aufsteigend; last: nur die
    letzten so vielen (None: alle) -> dict(model, last, cycles, cycle (Fit gegen den Zyklus), day (gegen die Zeit in Tagen, None ohne
    Zeit), why (Schlüssel des Grunds, wenn es keinen Fit gibt), no_time)."""
    pts = [p for p in points if p[1] is not None]
    pts = pts[-last:] if last else pts
    out = {"model": model, "last": last, "cycles": [p[0] for p in pts], "cycle": None, "day": None, "why": None, "no_time": False}
    n, q = np.array(out["cycles"], float), np.array([p[1] for p in pts], float)
    if len(pts) < MIN_POINTS:
        out["why"] = "few"
    elif np.any(~np.isfinite(q)) or np.any(q <= 0):
        out["why"] = "zero"                                    # Entladen 0: kein Logarithmus, kein sinnvoller Bezug
    if out["why"]:
        return out
    out["cycle"] = rate(n, q, model)
    if out["cycle"] is None:
        return dict(out, why="zero")
    t = [p[2] for p in pts]
    if any(v is None or not np.isfinite(v) for v in t) or np.any(np.diff(t) <= 0):
        out["no_time"] = True
    else:
        out["day"] = rate(np.array(t, float) / DAY, q, model)
    return out
