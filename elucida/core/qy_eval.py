"""elucida/core/qy_eval.py - relative Quantenausbeute im Fluoreszenz-Tab: von den Eingaben zum Rechenkern (`quantum_yield`), ohne Qt.

Zustand q = st["qy"]: x (Probe) und s (Standard) = Listen von Lösungen {uid, label, em_file, em_sample, A oder abs_file/abs_sample,
use}; ex [nm], quantity (photons | energy), corrected (yes | no), std_name, phi, u_phi, source, n_x, n_s, dazu eigene
Integrationsgrenzen lo_x, hi_x, lo_s, hi_s. Fehlt eine Angabe, gibt es keine Rechnung (`missing`)."""
from __future__ import annotations

import numpy as np

from elucida.core import quantum_yield as QY
from elucida.core import uvvis as core
from elucida.core.calc_common import Refused

SCATTER = 12.0                                  # nm um λex und 2·λex: dort liegt Streulicht (wie im Spektrenbild)
NEEDS = (("ex", "uvq_ex"), ("corrected", "uvq_corrected"), ("quantity", "uvq_quantity"), ("std_name", "uvq_std_name"), ("phi", "uvq_phi"),
         ("source", "uvq_source"), ("n_x", "uvq_n_sample"), ("n_s", "uvq_n_std"))


def missing(q):
    """Textschlüssel der fehlenden Angaben."""
    return [t for k, t in NEEDS if not (q or {}).get(k)]


def conc_of(name):
    p = core.parse_sample_name(str(name))
    return p[1:] if p else None


def match(rows, samples):
    """Absorptionsspektren den Lösungen zuordnen: gleicher Name, sonst gleiche Konzentration im Namen, beide Male nur, wenn es
    auf beiden Seiten genau eines gibt. -> {uid: Schlüssel der Probe}"""
    out = {}
    for key in (lambda n: str(n).strip().lower(), conc_of):
        left = [r for r in rows if r["uid"] not in out]
        free = [s for s in samples if s["key"] not in out.values()]
        for r in left:
            k = key(r["label"])
            mine, theirs = [x for x in left if key(x["label"]) == k], [s for s in free if key(s["name"]) == k]
            if k and len(mine) == len(theirs) == 1:
                out[r["uid"]] = theirs[0]["key"]
    return out


def absorbance(row, sample, ex):
    """A bei λex: eingetragen, sonst aus dem zugeordneten Absorptionsspektrum (linear interpoliert), sonst None."""
    if row.get("A") is not None:
        return float(row["A"])
    if sample is None or not ex:
        return None
    x, y = np.asarray(sample["x"], float), np.asarray(sample["y"], float)
    o = np.argsort(x)
    return float(np.interp(ex, x[o], y[o])) if x.min() <= ex <= x.max() else None


def limits(q, which, spectra):
    """Integrationsbereich einer Reihe: eigene Grenzen, sonst der gemeinsame Bereich aller Spektren. -> (von, bis, eigen?)"""
    lo, hi = q.get("lo_" + which), q.get("hi_" + which)
    if lo and hi:
        return float(lo), float(hi), True
    if not spectra:
        return 0.0, 0.0, False
    return max(float(np.min(s["x"])) for s in spectra), min(float(np.max(s["x"])) for s in spectra), False


def scattered(lo, hi, ex):
    """Liegt Streulicht (λex oder 2·λex) im Integrationsbereich?"""
    return bool(ex) and any(lo - SCATTER < c < hi + SCATTER for c in (ex, 2 * ex))


def evaluate(q, series):
    """series: {x|s: [dict(row, sample (Emission), A)]} der benutzten Lösungen. -> dict(res, why, F je Reihe, lim je Reihe)."""
    out = {"res": None, "why": None, "F": {}, "lim": {}}
    try:
        exs = {}
        for w in "xs":
            spectra = [p["sample"] for p in series[w]]
            lo, hi, _own = out["lim"][w] = limits(q, w, spectra)
            out["F"][w] = [QY.integrate_emission(s["x"], s["y"], lo, hi, q["quantity"]) for s in spectra]
            seen = sorted({float(s["ex"]) for s in spectra if s.get("ex")})        # λex aus der Messdatei gilt vor der Eingabe
            if len(seen) > 1:
                raise Refused("qy_excitation")
            exs[w] = seen[0] if seen else float(q["ex"])
        if any(abs(v - float(q["ex"])) > 0.5 for v in exs.values()):
            raise Refused("qy_ex_file", a=core.fmt_lam(q["ex"]), b=core.fmt_lam(next(v for v in exs.values() if abs(v - float(q["ex"])) > 0.5)))
        A = {w: [p["A"] for p in series[w]] for w in "xs"}
        out["res"] = QY.relative((A["x"], out["F"]["x"]), (A["s"], out["F"]["s"]), q["phi"], q["n_x"], q["n_s"], exs["x"], exs["s"],
                                 q["corrected"] == "yes", q.get("u_phi"))
    except Refused as ex:
        out["why"] = ex
    return out


def methods(q, d, marked=False):
    from elucida.core import tables as TBL
    r = d["res"]
    if r is None:
        return ""
    (a, b, _), (c, e, _) = d["lim"]["x"], d["lim"]["s"]
    band = f"between {a:.0f} and {b:.0f} nm" + ("" if (a, b) == (c, e) else f" (sample) and {c:.0f} and {e:.0f} nm (standard)")
    std = f"{q['std_name']} (reference value: {str(q['source']).strip().rstrip('.')})"
    t = QY.methods_text(r, std, marked=True)
    t = t.replace(f"relative to {std} (Φ = ", f"relative to {std}, Φ = ", 1).replace(") from dilution series", ", from dilution series", 1)
    how = " Spectra recorded as radiant power were converted to photons (weighting with λ)." if q["quantity"] == "energy" else ""
    first, sep, rest = t.partition("\n\n")
    t = (f"{first} The emission was integrated {band} as measured (trapezoidal rule, no solvent blank subtracted).{how}") + sep + rest
    return t if marked else TBL.unmark(t)
