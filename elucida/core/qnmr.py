"""
elucida/core/qnmr.py - qNMR mit internem Standard: Reinheit und NMR-Ausbeute.

Reinheit (Massenanteil): P_x = (I_x/I_s)·(N_s/N_x)·(M_x/M_s)·(m_s/m_x)·P_s
  (Bharti & Roy, TrAC 2012, 35, 5; Malz & Jancke, J. Pharm. Biomed. Anal. 2005, 38, 813).
Stoffmenge: n_x = (I_x/I_s)·(N_s/N_x)·n_s, n_s = m_s·P_s/M_s; Ausbeute = n_x/(ν·n_limitierend).
Gilt nur bei vollständiger Relaxation. Anteil des vollen Signals im Gleichgewicht bei Wiederholzeit t_r (Akquisition + Pause) und
Pulswinkel θ: (1 − E)/(1 − E·cos θ), E = exp(−t_r/T1) (Ernst & Anderson, Rev. Sci. Instrum. 1966, 37, 93); verlangt sind 99.3 %,
das ist t_r = 5·T1 bei 90°. Ohne Winkel gilt 90°. T1 wird nie geschätzt: ohne Angabe steht ein Hinweis, der Methodentext
behauptet nichts.
Integral I, Kernzahl N; Einwaagen in mg, Molmassen in g/mol, Stoffmengen in mmol. Unsicherheit nur aus eingegebenen
Standardunsicherheiten (GUM); Streuung mehrerer Signale ist keine Unsicherheit und steht als Bereich daneben.
"""
from __future__ import annotations

import math

from elucida.core import tables as TBL
from elucida.core.calc_common import Refused, cap, listed, note, plain, pm, positive, propagate, sig, uncertainties

RELAX = 5.0                                   # Wiederholzeit in Einheiten von T1 (90°-Puls) -> 99.3 % Signal
_WORD = {"I_s": "integral of the standard", "m_x": "mass of the sample", "m_s": "mass of the standard",
         "M_x": "molar mass of the analyte", "M_s": "molar mass of the standard", "P_s": "purity of the standard",
         "n_lim": "amount of the limiting reagent"}


def _signals(signals, u):
    if not signals:
        raise Refused("need", q="calc_q_integral")
    vals = {}
    for i, s in enumerate(signals):
        vals[f"I_{i}"] = positive("integral", s.get("I"))
        n = positive("nuclei", s.get("N"))
        if abs(n - round(n)) > 1e-9:
            raise Refused("whole", q="calc_q_nuclei")
        if s.get("u_I") is not None:
            u[f"I_{i}"] = s["u_I"]
    return vals, [float(s["N"]) for s in signals]


def _standard(std, u):
    vals = {"I_s": positive("integral_std", std.get("I")), "m_s": positive("mass_std", std.get("m_mg")),
            "M_s": positive("molar_std", std.get("M")), "P_s": positive("purity_std", std.get("P"))}
    if vals["P_s"] > 1.0:
        raise Refused("purity_std_range")
    n = positive("nuclei_std", std.get("N"))
    if abs(n - round(n)) > 1e-9:
        raise Refused("whole", q="calc_q_nuclei_std")
    return vals, n


def recovery(repeat_s, t1_s, pulse_deg=90.0):
    """Anteil des voll relaxierten Signals (0…1) im Gleichgewicht vieler Scans."""
    E = math.exp(-positive("repeat", repeat_s) / positive("t1", t1_s))
    return (1 - E) / (1 - E * math.cos(math.radians(positive("pulse", pulse_deg))))


def relaxation(repeat_s=None, t1_s=None, pulse_deg=None):
    """Hinweis zur Relaxation oder None. repeat_s = Akquisitionszeit + Pause, t1_s = längstes T1 der benutzten Signale."""
    if repeat_s is None or t1_s is None:
        return note("relax_unknown")
    a, p = recovery(repeat_s, t1_s, 90.0 if pulse_deg is None else pulse_deg), 90.0 if pulse_deg is None else float(pulse_deg)
    return None if a >= 1 - math.exp(-RELAX) - 1e-9 else note("relax_short", p=sig(100 * a), f=sig(repeat_s / t1_s, 2), w=f"{p:g}")


def overlap(ranges, windows=()):
    """Bereiche [(lo, hi)], die sich überschneiden oder ein Restsignal des Lösungsmittels (`windows`) enthalten -> (Paare von
    Nummern, Nummern). Nur was sich am Bereich ablesen lässt; eine verdeckte Linie darin findet die Rechnung nicht."""
    rs = [tuple(sorted(r)) for r in ranges]
    pairs = [(i, j) for i in range(len(rs)) for j in range(i + 1, len(rs)) if min(rs[i][1], rs[j][1]) > max(rs[i][0], rs[j][0])]
    return pairs, [i for i, (lo, hi) in enumerate(rs) if any(lo < (a + b) / 2 < hi for a, b in windows)]


SPREAD = 0.02                                                          # ab diesem Anteil am Mittel werden abweichende Signale genannt


def _result(kind, f, vals, u, nx, extra):
    """Wert je Signal, Mittel über die Signale, Unsicherheit aus den Eingaben (gemeinsame Größen richtig gemeinsam)."""
    n = len(nx)
    each = [f(vals, i) for i in range(n)]
    v, uv, parts, missing = propagate(lambda d: sum(f(d, i) for i in range(n)) / n, vals, u)
    out = dict(extra, kind=kind, value=v, u=uv, each=each, parts=parts, missing=missing, inputs=dict(vals), N=nx)
    out["warnings"] = list(extra.get("warnings") or [])
    if v and max(each) - min(each) > SPREAD * v:                       # steht nicht im ±: das kommt nur aus den Eingaben
        out["warnings"].append(note("spread", a=sig(100 * min(each)), b=sig(100 * max(each)), p=f"{100 * SPREAD:g}"))
    return out


def purity(signals, standard, m_mg, M, u=None, repeat_s=None, t1_s=None, pulse_deg=None):
    """Reinheit als Massenanteil (0…1). signals: [{"I", "N", "u_I"?}], standard: {"I", "N", "m_mg", "M", "P"} (P als Anteil,
    nie vorbelegt), u: Standardunsicherheiten zu „I_s, m_s, M_s, P_s, m_x, M_x“ in den Einheiten der Größen."""
    u = dict(u or {})
    sv, nx = _signals(signals, u)
    st, ns = _standard(standard, u)
    vals = dict(sv, **st, m_x=positive("mass", m_mg), M_x=positive("molar", M))

    def f(d, i):
        return d[f"I_{i}"] / d["I_s"] * ns / nx[i] * d["M_x"] / d["M_s"] * d["m_s"] / d["m_x"] * d["P_s"]
    r = _result("purity", f, vals, u, nx, {"N_s": ns, "relax": (repeat_s, t1_s, pulse_deg)})
    w = relaxation(repeat_s, t1_s, pulse_deg)
    r["warnings"] += [w] if w else []
    if r["value"] > 1.0:
        r["warnings"].append(note("above_100", v=sig(100 * r["value"], 4)))
    return r


def nmr_yield(signals, standard, n_limiting_mmol, ratio=1.0, u=None, repeat_s=None, t1_s=None, pulse_deg=None):
    """NMR-Ausbeute als Anteil. n_limiting_mmol: Stoffmenge des limitierenden Edukts, ratio ν: mol Produkt je mol Edukt laut
    Reaktionsgleichung; u zu „I_s, m_s, M_s, P_s, n_lim“."""
    u = dict(u or {})
    sv, nx = _signals(signals, u)
    st, ns = _standard(standard, u)
    vals = dict(sv, **st, n_lim=positive("limiting", n_limiting_mmol))
    nu = positive("ratio", ratio)

    def amount(d, i):                                                  # mmol: mg/(g/mol)
        return d[f"I_{i}"] / d["I_s"] * ns / nx[i] * d["m_s"] * d["P_s"] / d["M_s"]
    r = _result("yield", lambda d, i: amount(d, i) / (nu * d["n_lim"]), vals, u, nx,
                {"N_s": ns, "ratio": nu, "relax": (repeat_s, t1_s, pulse_deg)})
    r["n_mmol"] = sum(amount(vals, i) for i in range(len(nx))) / len(nx)
    w = relaxation(repeat_s, t1_s, pulse_deg)
    r["warnings"] += [w] if w else []
    if r["value"] > 1.0:
        r["warnings"].append(note("above_100", v=sig(100 * r["value"], 4)))
    return r


@TBL.marks
def methods_text(r, analyte="the analyte", standard="", nucleus="1H"):
    """Englischer Methodentext aus den benutzten Angaben."""
    d, k = r["inputs"], len(r["N"])
    what = "purity (mass fraction)" if r["kind"] == "purity" else "NMR yield"
    m = [f"The {what} of {analyte} was determined by quantitative {nucleus} NMR spectroscopy with "
         + (f"{standard} as" if standard else "an") + f" internal standard (`m` = {plain(d['m_s'])} mg, `M` = {plain(d['M_s'])} g mol-1, purity {plain(100 * d['P_s'])}%, "
         f"{r['N_s']:g} nuclei per molecule in the integrated signal)."]
    if r["kind"] == "purity":
        m.append("It was calculated as P_x = (I_x/I_std)·(N_std/N_x)·(M_x/M_std)·(m_std/m_x)·P_std from the integrals `I`, the "
                 f"numbers of nuclei `N`, the molar masses `M` and the weighed masses `m` (m_x = {plain(d['m_x'])} mg, "
                 f"M_x = {plain(d['M_x'])} g mol-1).")
    else:
        m.append("The amount of product was calculated as n_x = (I_x/I_std)·(N_std/N_x)·n_std and related to "
                 f"{plain(d['n_lim'])} mmol of the limiting reagent ({plain(r['ratio'])} mol of product per mol).")
    if k > 1:
        m.append(f"The mean of {k} signals ({listed(f'{x:g}' for x in r['N'])} nuclei) is given.")
    rep, t1, ang = r["relax"]
    if ang is not None:
        m.append(f"The excitation pulse angle was {plain(ang)}°.")
    if rep is not None and t1 is not None:
        m.append(f"The repetition time (acquisition time plus relaxation delay) was {plain(rep)} s, i.e. "
                 f"{sig(rep / t1, 2)} times the longest T_1 of the integrated signals ({plain(t1)} s); no correction for incomplete relaxation was applied.")
    else:
        m.append("Complete relaxation between the scans was not verified.")
    if r["u"] is not None:
        names = [_WORD[p] for p in r["parts"] if p in _WORD]
        if any(p not in _WORD for p in r["parts"]):
            names.insert(0, "integrals of the analyte")
        m.append(f"The standard uncertainty was propagated from the {uncertainties(names)}"
                 + (", assumed to be independent" if len(r["parts"]) > 1 else "") + "; other contributions are not included.")
    val = pm(100 * r["value"], r["u"] and 100 * r["u"], n=4)
    res = f"{cap(what.split(' (')[0])}: " + (f"({val})%" if r["u"] else f"{val}%")
    if k > 1:
        res += f" (individual signals {sig(100 * min(r['each']))} to {sig(100 * max(r['each']))}%)"
    return " ".join(m) + "\n\n" + res + "."

