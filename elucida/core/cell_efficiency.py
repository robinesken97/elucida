"""
elucida/core/cell_efficiency.py - Spannungs- und Energieeffizienz je Lade/Entlade-Zyklus aus E(t), I(t).

Q = |∫I dt|, W = |∫E·I dt|, ladungsgemittelte Spannung Ē = W/Q je Halbzyklus;
  VE = Ē_Entladen/Ē_Laden,  EE = W_Entladen/W_Laden = CE·VE  (CE = Q_Entladen/Q_Laden desselben Zyklus, wie im Tab H-Cell)
(z. B. Yao, Lei, Shi, Ai & Lu, Nat. Energy 2021, 6, 582, für Flusszellen). Trapezsumme über die Messpunkte, keine Glättung.
Nur die Zellspannung ergibt eine Energie der Zelle. Ist E das Potential einer Halbzelle gegen eine Referenzelektrode, gibt es
weder VE noch EE, nur die mittleren Potentiale und ihren Abstand (das Verhältnis hinge vom Nullpunkt der Referenz ab).
Vollständig ist ein Halbzyklus, wenn die integrierte Ladung die Ladung der Kapazitätstabelle trifft (`tol`). Welche Zyklen
nicht zählen (erster, abgebrochener letzter), bestimmt der Aufrufer über `skipped`: dieselbe Liste wie für die CE.
"""
from __future__ import annotations

import numpy as np

from elucida.core import tables as TBL
from elucida.core.calc_common import Refused, columns, listed, note, sig, trapezoid

VOLTAGE = ("cell", "reference")
TOL = 0.01                                    # Ladung aus I(t) gegen Kapazitätstabelle


def half_cycle(t_s, E_V, I_A, charge_C=None, tol=TOL):
    """Ein Halbzyklus -> dict(Q [C], W [J], E_mean [V], end_s). Ablehnung ohne Strom, bei Vorzeichenwechsel des Stroms oder
    wenn die Ladung um mehr als tol von der Kapazitätstabelle (charge_C) abweicht (Schrittdatei unvollständig)."""
    if I_A is None:
        raise Refused("no_current")
    t, E, I = columns(t_s, E_V, I_A, least=3)
    if np.any(np.diff(t) < 0) or not t[-1] > t[0]:
        raise Refused("not_rising", q="calc_q_time")
    s = 1.0 if trapezoid(I, t) >= 0 else -1.0
    if np.any(s * I < -0.01 * np.abs(I).max()):
        raise Refused("current_sign")
    q, w = trapezoid(s * I, t), trapezoid(E * s * I, t)
    if not q > 0:
        raise Refused("charge_zero")
    if charge_C is not None and abs(q - abs(charge_C)) > tol * abs(charge_C):
        raise Refused("step_incomplete", q=sig(q, 4), c=sig(abs(charge_C), 4), p=f"{100 * tol:g}")
    return {"Q": q, "W": w, "E_mean": w / q, "sign": s, "E_min": float(E.min()), "E_max": float(E.max()),
            "checked": charge_C is not None}


def last_aborted(cycles, n_halves, planned_cycles):
    """Nummer des letzten Zyklus, wenn die Messung vor der eingestellten Zyklenzahl endete, sonst None (gleiche Bedingung wie
    der Hinweis im Tab H-Cell: weniger als 2·CYCLES Halbzyklen)."""
    return max(cycles) if cycles and planned_cycles and n_halves < int(2 * planned_cycles) else None


def cycle_efficiencies(halves, voltage, skipped, tol=TOL):
    """halves: [{"cycle", "kind" („charge“/„discharge“), "t_s", "E", "I", "charge_C"}] (Schrittdateien + Kapazitätstabelle);
    voltage: „cell“ oder „reference“, nie vorbelegt; skipped: Zyklen, die auch bei der CE nicht zählen.
    -> je Zyklus dict(cycle, counted, charge, discharge (half_cycle oder None), ce, ve, ee [%], gap [V], why). Was fehlt,
    bleibt None mit Grund `why` (Schlüssel, Werte); andere Zyklen laufen weiter."""
    if voltage not in VOLTAGE:
        raise Refused("voltage_kind")
    per = {}
    for h in halves:
        d = per.setdefault(h["cycle"], {})
        if h["kind"] in d or h["kind"] not in ("charge", "discharge"):
            raise Refused("half_twice", c=h["cycle"])
        d[h["kind"]] = h
    rows = []
    for n in sorted(per):
        r = {"cycle": n, "counted": n not in set(skipped), "charge": None, "discharge": None, "ce": None, "ve": None,
             "ee": None, "gap": None, "why": None}
        rows.append(r)
        if len(per[n]) < 2:
            r["why"] = note("half_missing")
            continue
        try:
            c, d = (half_cycle(h["t_s"], h["E"], h["I"], h.get("charge_C"), tol) for h in
                    (per[n]["charge"], per[n]["discharge"]))
            r["charge"], r["discharge"] = c, d
            if c["sign"] == d["sign"]:
                raise Refused("same_direction")
            r["ce"] = 100.0 * d["Q"] / c["Q"]
            r["gap"] = c["E_mean"] - d["E_mean"]
            if voltage == "cell":
                if c["E_min"] <= 0 or d["E_min"] < 0:          # umgepolt: der „Entlade“-Schritt nähme Energie auf
                    raise Refused("voltage_sign")
                r["ve"] = 100.0 * d["E_mean"] / c["E_mean"]
                r["ee"] = 100.0 * d["W"] / c["W"]
        except Refused as ex:
            r["why"] = (ex.key, ex.kw)
    return rows


def summary(rows, voltage):
    """Mittel und Bereich über die gezählten Zyklen mit Wert; keine Standardabweichung (Zyklen sind keine Wiederholungen)."""
    out = {"voltage": voltage, "cycles": [r["cycle"] for r in rows if r["counted"] and r["ce"] is not None],
           "skipped": [r["cycle"] for r in rows if not r["counted"]],
           "failed": [r["cycle"] for r in rows if r["counted"] and r["why"] is not None],
           "checked": all(h["checked"] for r in rows for h in (r["charge"], r["discharge"]) if h)}
    for k in ("ce", "ve", "ee", "gap"):
        v = [r[k] for r in rows if r["counted"] and r[k] is not None and (voltage == "reference" or r["why"] is None)]
        out[k] = {"mean": float(np.mean(v)), "min": min(v), "max": max(v), "n": len(v)} if v else None
    return out


def _range(s, unit, f):
    a, b, c = (f.format(s[k]).replace("-", "−") for k in ("mean", "min", "max"))
    return f"{a}{unit}" + ("" if s["n"] < 2 else f" ({s['n']} cycles)" if b == c else f" (range {b}–{c}{unit}, {s['n']} cycles)")


@TBL.marks
def methods_text(s, tol=TOL):
    """Englischer Methodentext zu `summary`."""
    cell = s["voltage"] == "cell"
    m = ["For each half cycle the charge `Q` = |∫`I` d`t`| and the charge-averaged "
         + ("cell voltage" if cell else "potential against the reference electrode")
         + " (∫`E``I` d`t`/∫`I` d`t`) were obtained from the recorded data by the trapezoidal rule."
         + (f" Half cycles whose integrated charge deviated by more than {100 * tol:g}% from the recorded capacity were excluded."
            if s["checked"] else "")]
    if cell:
        m.append("The voltage efficiency is the ratio of the charge-averaged cell voltages of discharge and charge, and the energy "
                 "efficiency is the ratio of the energies ∫`E``I` d`t` of discharge and charge of the same cycle (product of "
                 "Coulombic and voltage efficiency).")
    else:
        m.append("Because the potential of one half cell was recorded against a reference electrode, no voltage or energy "
                 "efficiency of the cell is given.")
    for k, t in (("skipped", "not included in the evaluation"), ("failed", "excluded (incomplete or unsuitable data)")):
        if s[k]:
            m.append(f"Cycle{'s' if len(s[k]) > 1 else ''} {listed(str(c) for c in s[k])} "
                     f"{'were' if len(s[k]) > 1 else 'was'} {t}.")
    res = []
    if cell and s["ee"]:
        res = [f"Mean energy efficiency {_range(s['ee'], '%', '{:.1f}')}", f"voltage efficiency {_range(s['ve'], '%', '{:.1f}')}"]
    elif not cell and s["gap"]:
        res = ["Mean difference between the charge-averaged potentials of charge and discharge "
               + _range(s["gap"], " V", "{:.3f}")]
    return " ".join(m) + ("\n\n" + ", ".join(res) + "." if res else "")
