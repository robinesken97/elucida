"""
elucida/core/chromatography.py - HPLC/GC: Basislinie, Peakflächen, Flächenprozent, ee und dr.

Fläche = ∫(Signal − Basislinie) dt zwischen gewählten Grenzen (Trapezsumme). Basislinie (nie vorbelegt):
  „each“    Gerade zwischen den Grenzen jedes Peaks (Tal zu Tal),
  „common“  eine Gerade von der ersten bis zur letzten Grenze, überlappende Peaks durch senkrechtes Lot getrennt,
  „points“  Streckenzug durch gewählte Zeiten ohne Peak,
  „zero“    Signal wie aufgezeichnet (nur nach Blindabzug sinnvoll).
Begriffe nach IUPAC (Ettre, Pure Appl. Chem. 1993, 65, 819). Flächen-% = Anteil an der Summe der integrierten Flächen; ohne
Responsfaktoren ist das nie ein Massen- oder Stoffmengenanteil und heißt auch nicht so.
ee = |A1 − A2|/(A1 + A2) (IUPAC Gold Book): Enantiomere haben im achiralen Detektor dieselbe Empfindlichkeit. dr aus Flächen
nur mit eingegebenem Responsfaktor oder ausdrücklich angenommener Gleichheit (Diastereomere können verschieden ansprechen).
"""
from __future__ import annotations

import numpy as np

from elucida.core import tables as TBL
from elucida.core.calc_common import Refused, columns, cut, note, plain, positive, rising, sig, trapezoid
from elucida.core import uvvis as core

BASELINES = ("each", "common", "points", "zero")
VALLEY_MAX = 0.02                              # Tal über 2 % des kleineren Peaks: nicht basisliniengetrennt
NEG_MAX = 0.02


def _level(t, y, at, half):
    """Signal an einer Stelle: Mittel im Fenster ± half oder (half = 0) linear interpoliert."""
    m = np.abs(t - at) <= half
    return float(y[m].mean()) if half > 0 and m.sum() >= 2 else float(np.interp(at, t, y))


def baseline(t, y, peaks, kind, points=None, half=0.0):
    """-> Funktion (Zeiten, Peaknummer) -> Basislinie."""
    if kind not in BASELINES:
        raise Refused("base_kind")
    if kind == "zero":
        return lambda x, i: np.zeros(len(x))
    if kind == "points":
        p = np.unique(np.asarray(points if points is not None else [], float))
        if len(p) < 2 or p[0] > min(a for a, _ in peaks) or p[-1] < max(b for _, b in peaks):
            raise Refused("base_points")
        if p[0] < t[0] or p[-1] > t[-1]:
            raise Refused("outside", a=f"{p[0]:g}", b=f"{p[-1]:g}", lo=f"{t[0]:g}", hi=f"{t[-1]:g}")
        v = [_level(t, y, a, half) for a in p]
        return lambda x, i: np.interp(x, p, v)
    ends = peaks if kind == "each" else [(peaks[0][0], peaks[-1][1])] * len(peaks)
    lev = [(_level(t, y, a, half), _level(t, y, b, half)) for a, b in ends]
    return lambda x, i: np.interp(x, ends[i], lev[i])


def integrate(t, y, peaks, kind, points=None, half=0.0):
    """peaks: [(Anfang, Ende)] in der Zeiteinheit der Daten; gemeinsame Grenze = Lot, Überschneidung wird abgelehnt.
    half: halbes Fenster für den Basislinienwert an den Grenzen (0 = der Punkt selbst).
    -> dict(peaks=[dict(a, b, t_R (höchster Punkt), height, area, percent)], kind, total, warnings)."""
    t, y = columns(t, y, least=5)
    rising(t)
    peaks = sorted((float(a), float(b)) for a, b in peaks)
    if not peaks:
        raise Refused("no_peaks")
    for (_, b), (a, _) in zip(peaks, peaks[1:]):
        if a < b - 1e-9:
            raise Refused("peaks_overlap", a=f"{a:g}", b=f"{b:g}")
    for a, b in peaks:
        cut(t, y, a, b)                                           # Grenzen prüfen, bevor die Basislinie sie benutzt
    base, out, warn = baseline(t, y, peaks, kind, points, half), [], []
    for i, (a, b) in enumerate(peaks):
        x, v = cut(t, y, a, b)
        if len(x) < 5:
            raise Refused("few_points", n=len(x), m=5)
        h = v - base(x, i)
        area, neg = trapezoid(h, x), -trapezoid(np.minimum(h, 0), x)
        if not area > 0:
            raise Refused("area_negative", n=i + 1)
        if neg > NEG_MAX * area:
            warn.append(note("base_above", n=i + 1, p=sig(100 * neg / area, 2)))
        k = int(np.argmax(h))
        if k in (0, len(h) - 1):
            warn.append(note("peak_at_edge", n=i + 1))
        out.append({"a": a, "b": b, "t_R": float(x[k]), "height": float(h[k]), "area": area,
                    "edges": (float(h[0]), float(h[-1]))})
    total = sum(p["area"] for p in out)
    for p in out:
        p["percent"] = 100.0 * p["area"] / total
    for i, (p, q) in enumerate(zip(out, out[1:])):
        if abs(q["a"] - p["b"]) < 1e-9:                                 # gemeinsame Grenze: Höhe des Tals prüfen
            x = np.array([p["b"]])
            low = min(p["height"], q["height"])
            # „each“ legt die Basislinie durch das Tal selbst: Höhe dort über der Geraden zwischen den äußeren Grenzen
            v = float(np.interp(x, t, y)[0]) - (float(np.interp(p["b"], [p["a"], q["b"]], np.interp([p["a"], q["b"]], t, y)))
                                                if kind == "each" else float(base(x, i)[0]))
            if v > VALLEY_MAX * low:
                warn.append(note("not_resolved", a=i + 1, b=i + 2, p=sig(100 * v / low, 2)))
    if kind == "zero":
        warn.append(note("base_zero"))
    return {"peaks": out, "kind": kind, "points": None if points is None else [float(v) for v in points], "half": float(half),
            "total": total, "warnings": warn}


def enantiomeric_excess(a1, a2):
    """ee [%] und er aus zwei Peakflächen: -> dict(ee, er (zwei Prozentzahlen), major (1 oder 2; 0 = gleich))."""
    a, b = positive("area", a1), positive("area", a2)
    return {"ee": 100 * abs(a - b) / (a + b), "er": (100 * a / (a + b), 100 * b / (a + b)),
            "major": 0 if a == b else 1 if a > b else 2}


def diastereomeric_ratio(a1, a2, response=None):
    """dr aus zwei Peakflächen. response: Verhältnis der Empfindlichkeiten f1/f2 (Fläche je Stoffmenge), eingegeben, oder
    „equal“ (ausdrücklich gleich angenommen). -> dict(dr (zwei Prozentzahlen), ratio (Hauptisomer : 1), response)."""
    if response is None:
        raise Refused("dr_response")
    f = 1.0 if response == "equal" else positive("response", response)
    a, b = positive("area", a1) / f, positive("area", a2)
    return {"dr": (100 * a / (a + b), 100 * b / (a + b)), "ratio": max(a, b) / min(a, b),
            "response": response if response == "equal" else f}


_BASE = {"each": "a straight baseline drawn between the integration limits of each peak",
         "common": "one straight baseline drawn from the first to the last integration limit, with overlapping peaks divided by a "
                   "perpendicular drop",
         "points": "a piecewise linear baseline through chosen peak-free times", "zero": "no baseline correction"}


@TBL.marks
def methods_text(r, ee=None, dr=None, detection="", unit="min"):
    """Englischer Methodentext; detection z. B. „UV detection at 254 nm“ (Angabe des Nutzers)."""
    m = ["Peak areas were obtained by trapezoidal integration of the chromatogram" + (f" ({detection})" if detection else "")
         + f" between chosen limits with {_BASE[r['kind']]}."]
    if r["half"] > 0 and r["kind"] != "zero":
        m.append(f"The baseline level at each limit is the mean signal within ±{plain(r['half'])} {unit}.")
    if len(r["peaks"]) > 1:
        m.append("Percentages are area percentages of the integrated peaks without response factors and do not represent mass or "
                 "mole fractions.")
    if ee:
        m.append("The enantiomeric excess was calculated as |A_1 − A_2|/(A_1 + A_2) from the peak areas of the enantiomers.")
    if dr:
        m.append("The diastereomeric ratio was calculated from the peak areas "
                 + ("assuming equal detector response of the diastereomers." if dr["response"] == "equal" else
                    f"with a relative response factor of {plain(dr['response'])}."))
    res = ["; ".join(f"`t`R = {core.round_half_up(p['t_R'], 2):.2f} {unit}"
                     + (f" ({core.round_half_up(p['percent'], 1):.1f} area%)" if len(r["peaks"]) > 1 else "")
                     for p in r["peaks"])]
    if ee:
        res.append(f"ee = {core.round_half_up(ee['ee'], 1):.1f}%")
    if dr:
        res.append("dr = " + ":".join(f"{core.round_half_up(v, 0):.0f}" for v in dr["dr"]))
    return " ".join(m) + "\n\n" + "; ".join(res) + "."
