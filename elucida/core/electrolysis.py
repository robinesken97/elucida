"""
elucida/core/electrolysis.py - Chronoamperometrie/Elektrolyse: Ladung und Faraday-Ausbeute.

Q = ∫I dt (Trapezsumme über die gemessenen Punkte, Vorzeichen wie aufgezeichnet); Untergrund nur als gemessene Blindkurve
über dasselbe Zeitfenster, Q_netto = Q − Q_blind (Ladungen, nicht Punkt für Punkt: die Zeitraster dürfen verschieden sein).
Faraday-Ausbeute FE = z·n·F/|Q| (Faraday-Gesetz; IUPAC Gold Book „current efficiency“; Bard & Faulkner, Electrochemical
Methods, 2. Aufl. 2001, Kap. 11). Stoffmenge n und z nur als Eingabe, F aus CODATA 2018. Restströme werden nie geschätzt
oder extrapoliert; Unsicherheit nur aus Eingaben.
"""
from __future__ import annotations

import numpy as np

from elucida.core import tables as TBL
from elucida.core.calc_common import (FARADAY, Refused, columns, cut, note, number, plain, pm, positive, propagate, rising, sig,
                                      trapezoid)

E_TOL = 0.005                                  # V: Blindkurve beim selben Potential


def charge(t_s, I_A, t0=None, t1=None):
    """Ladung zwischen t0 und t1 [s] (Vorgabe: ganze Messung) -> dict(Q [C], t0, t1, n, warnings)."""
    t, I = columns(t_s, I_A, least=3)
    rising(t)
    t0, t1 = float(t[0]) if t0 is None else float(t0), float(t[-1]) if t1 is None else float(t1)
    x, y = cut(t, I, t0, t1)
    q, q_abs, warn = trapezoid(y, x), trapezoid(np.abs(y), x), []
    if q_abs == 0:
        raise Refused("charge_zero")
    if q_abs - abs(q) > 0.01 * q_abs:
        warn.append(note("current_both", p=sig(100 * (q_abs - abs(q)) / 2 / q_abs, 2)))
    if t0 > 0 and t0 == t[0]:
        warn.append(note("late_start", t=sig(t0)))
    return {"Q": q, "t0": t0, "t1": t1, "n": len(x), "warnings": warn}


def net_charge(t_s, I_A, blank=None, t0=None, t1=None, E_V=None, E_blank_V=None):
    """Wie `charge`, mit gemessener Blindkurve blank = (t, I) über dasselbe Zeitfenster. Potentiale: sind beide angegeben,
    müssen sie auf 5 mV gleich sein. -> zusätzlich Q_total, Q_blank (None ohne Blindkurve)."""
    r = charge(t_s, I_A, t0, t1)
    r.update(Q_total=r["Q"], Q_blank=None, E_V=E_V)
    if blank is None:
        return r
    if E_V is not None and E_blank_V is not None and abs(float(E_V) - float(E_blank_V)) > E_TOL:
        raise Refused("blank_potential", a=f"{float(E_V):g}", b=f"{float(E_blank_V):g}")
    tb = columns(*blank, least=3)[0]
    if tb[0] > r["t0"] or tb[-1] < r["t1"]:
        raise Refused("blank_short", a=f"{r['t0']:g}", b=f"{r['t1']:g}", lo=f"{tb[0]:g}", hi=f"{tb[-1]:g}")
    qb = charge(*blank, r["t0"], r["t1"])["Q"]
    net = r["Q"] - qb
    if net * r["Q"] <= 0:
        raise Refused("blank_larger")
    r.update(Q=net, Q_blank=qb)
    return r


def faradaic(q, n_mol, z, u_n=None, n_substrate_mol=None):
    """q: Ergebnis von net_charge oder Ladung in C; n_mol: gefundene Stoffmenge Produkt, z: Elektronen je Molekül Produkt.
    n_substrate_mol: Edukt für F/mol. -> dict(fe (Anteil), u, Q, z, n_mol, F_per_mol, warnings)."""
    d = q if isinstance(q, dict) else {"Q": number("charge", q), "warnings": []}
    z = positive("z", z)
    if z != int(z):
        raise Refused("whole", q="calc_q_z")
    if d["Q"] == 0:
        raise Refused("charge_zero")
    fe, u, parts, _ = propagate(lambda v: z * v["n"] * FARADAY / abs(v["Q"]), {"n": positive("amount", n_mol), "Q": d["Q"]},
                                {"n": u_n})
    warn = list(d.get("warnings") or [])
    if fe > 1:
        warn.append(note("fe_above", v=sig(100 * fe, 4)))
    if d.get("Q_blank") is None:
        warn.append(note("no_blank"))
    return {"fe": fe, "u": u, "parts": parts, "Q": d["Q"], "z": int(z), "n_mol": float(n_mol), "charge": d,
            "F_per_mol": abs(d["Q"]) / FARADAY / positive("substrate", n_substrate_mol) if n_substrate_mol is not None else None,
            "warnings": warn}


@TBL.marks
def methods_text(q, fe=None, product="product", reference=""):
    """Englischer Methodentext zu net_charge (q) und faradaic (fe); reference: Bezug des Potentials."""
    m = ["The charge was obtained by trapezoidal integration of the recorded current"
         + (f" at {plain(q['E_V'])} V" + (f" vs. {reference}" if reference else "") if q.get("E_V") is not None else "")
         + f" from {plain(q['t0'])} to {plain(q['t1'])} s."]
    if q.get("Q_blank") is not None:
        m.append("The charge of a separately recorded blank electrolysis over the same time "
                 f"({sig(q['Q_blank'], 4)} C) was subtracted from the total charge ({sig(q['Q_total'], 4)} C).")
    else:
        m.append("No background correction was applied.")
    res = [f"`Q` = {sig(q['Q'], 4)} C"]
    if fe is not None:
        m.append(f"The faradaic yield was calculated as `z``n``F`/|`Q`| with `z` = {fe['z']} electron{'s' if fe['z'] != 1 else ''} per molecule of {product} and "
                 f"`n` = {pm(fe['n_mol'] * 1e6, fe['parts'].get('n') and fe['parts']['n'] / fe['fe'] * fe['n_mol'] * 1e6, 'µmol')}.")
        if fe["u"] is not None:
            m.append("The standard uncertainty was propagated from the uncertainty of the amount of product only.")
        u = None if fe["u"] is None else 100 * fe["u"]
        res.append(f"faradaic yield {'(' if u else ''}{pm(100 * fe['fe'], u)}{')' if u else ''}%")
        if fe["F_per_mol"] is not None:
            res.append(f"{sig(fe['F_per_mol'])} F mol-1 of substrate")
    return " ".join(m) + "\n\n" + ", ".join(res) + "."
