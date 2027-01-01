"""
elucida/core/nmr_calc_eval.py - Rechnungen des NMR-Tabs aus dem Zustand (ohne Qt): qNMR, Evans-Methode, DOSY.

Zustand `nmr["qnmr" | "evans" | "dosy"]`, nur nach einer Eingabe vorhanden; fehlende Schlüssel heißen „keine Angabe“ und werden
genannt, nie ergänzt. `si` = False nimmt ein Ergebnis aus der SI, `from` nennt die aus der Messdatei gelesenen Schlüssel.
  qnmr   mode purity|yield; uid = Spektrum der Integrale (fehlt: eingetippt); sig [{lo, hi | I, N, name}] und s_lo, s_hi | s_I, s_N
         für den Standard, Bereiche auf der unkalibrierten Achse; s_name, s_m, s_M, s_P [%]; m, M; n_lim, ratio; repeat, t1, pulse;
         u_m, u_sm, u_sP, u_lim absolut, u_I in % aller Integrale
  evans  how lines|hz; para, ref [ppm] samt para_uid, ref_uid oder dnu [Hz]; nu0 [MHz], T [K], c, basis, geometry; source und chi
         (Betrag der diamagnetischen Korrektur in 10⁻⁶ cm³/mol); M; dm, dp (Dichte gemessen, angesetzt); solv, chi0 (Betrag in
         10⁻⁶ cm³/g), d0, ds; n (ungepaarte Elektronen); u_dnu, u_c, u_T, u_chi
  dosy   table (Text: Gradient, dann je Signal eine Spalte) oder ser (Ordner einer Pseudo-2D-Messung) mit ranges [[lo, hi]]
         (unkalibriert), ref [ppm], proc {lb, si, ph} und d16 [ms] (nur Hinweis);
         unit, gmax, gradient, shape, seq, delta, Delta, tau [ms], nucleus; T, eta [mPa s], eta_src (Quelle)
Alle Ergebnisse: dict(res, lacking [Textschlüssel], why Refused | None, notes [(Schlüssel, Werte)]).
"""
from __future__ import annotations

import re

import numpy as np

from elucida.core import dosy as DO
from elucida.core import evans as EV
from elucida.core import qnmr as QN
from elucida.core.calc_common import Refused, note, plain
from elucida.core.nmr_nuclei import sup

PARTS = ("qnmr", "evans", "dosy")
HEADS = {"qnmr": "Quantitative NMR Spectroscopy", "evans": "Magnetic Susceptibility in Solution (Evans Method)",
         "dosy": "Diffusion NMR Spectroscopy (DOSY)"}
UNITS = {"Gcm": 0.01, "Tm": 1.0, "pct": None}                 # Gradient -> T/m; % des größten Gradienten braucht gmax [G/cm]


def has(nmr, key):
    """Gibt es zu dieser Rechnung Angaben (der Schalter für die SI allein zählt nicht)?"""
    return any(v not in (None, "", []) for k, v in ((nmr or {}).get(key) or {}).items() if k not in ("si", "si_in", "from"))


def present(nmr):
    return [k for k in PARTS if has(nmr, k)]


def in_si(nmr, key):
    return bool(((nmr or {}).get(key) or {}).get("si", True))


def inputs_in_si(nmr, key):
    """Steht auch die Tabelle der Eingaben, Korrekturen und Annahmen in der SI? Ohne Angabe nicht: der Methodentext nennt sie."""
    return bool(((nmr or {}).get(key) or {}).get("si_in"))


def _out(res=None, lacking=(), why=None, notes=(), **kw):
    return dict(kw, res=res, lacking=list(lacking), why=why, notes=list(notes))


def _run(f, notes, **kw):
    try:
        r = f()
    except Refused as ex:
        return _out(why=ex, notes=notes, **kw)
    return _out(r, notes=notes + list(r["warnings"]), **kw)


def _miss(d, *keys):
    return ["nc_l_" + k for k in keys if d.get(k) in (None, "")]


# ---------------------------------------------------------------------------- Evans
def evans(e, M=None):
    """M: Molmasse der Verbindung, falls im Teil keine eigene steht."""
    M, notes = e.get("M") or M, []
    lines = e.get("how", "lines") == "lines"
    lack = _miss(e, *(("para", "ref") if lines else ("dnu",)), "nu0", "T", "c", "basis", "geometry")
    src = e.get("source")
    if src in ("pascal", "ligand"):
        lack += _miss(e, "chi")
    if e.get("solv"):
        lack += _miss(e, "chi0", "d0", "ds")
    elif e.get("basis") == "mass_fraction" or e.get("dm"):
        lack += _miss(e, "dp")
    if not M and (src == "estimate" or e.get("solv") or e.get("basis") in ("mass", "mass_fraction")):
        lack.append("nc_l_M")
    if e.get("solv") and e.get("dm"):
        lack += _miss(e, "dp")
    if lack:
        return _out(lacking=dict.fromkeys(lack))
    dnu = (e["para"] - e["ref"]) * e["nu0"] if lines else e["dnu"]
    if lines and e.get("para_uid") and e.get("ref_uid") and e["para_uid"] != e["ref_uid"]:
        notes.append(note("nc_two_spectra"))
    chi = EV.estimated_chi_dia(M) if src == "estimate" else -e["chi"] * 1e-6 if src in ("pascal", "ligand") else None
    u = {"dnu": e.get("u_dnu"), "c": e.get("u_c"), "T": e.get("u_T")}
    if src in ("pascal", "ligand") and e.get("u_chi"):
        u["chi_dia"] = e["u_chi"] * 1e-6
    solvent = {"chi0": -e["chi0"] * 1e-6, "d0": e["d0"], "ds": e["ds"]} if e.get("solv") else None
    dens = {"measured": e.get("dm"), "prepared": e.get("dp")} if e.get("dp") else None
    out = _run(lambda: EV.evans(dnu, e["nu0"], e["T"], e["c"], e["basis"], e["geometry"], chi, M, solvent, dens,
                                {k: v for k, v in u.items() if v}), notes, dnu=dnu, source=src, n=e.get("n"))
    return out


def _evans_text(e, d):
    t = EV.methods_text(d["res"], d["source"] if "chi_dia" in d["res"]["inputs"] else None, d["n"], marked=True)
    read = [q for k, q in (("nu0", "ν_0"), ("T", "`T`")) if k in (e.get("from") or ())]
    return t.replace("\n\n", f" {' and '.join(read)} {'were' if len(read) > 1 else 'was'} read from the acquisition parameters." + "\n\n", 1) if read else t


# ---------------------------------------------------------------------------- qNMR
def qnmr(q, M=None, spectrum=None):
    """spectrum: dict(areas(Bereiche) -> Flächen, windows = Restsignale des Lösungsmittels, repeat = AQ + D1 [s] oder None,
    nucleus) des gewählten Spektrums oder None (nicht lesbar). Flächen sind roh, nie gerundete oder normierte Integrale."""
    M, kind, raw = q.get("M") or M, q.get("mode", "purity"), bool(q.get("uid"))
    sig, lack, notes = q.get("sig") or [], [], []
    if raw and spectrum is None:
        return _out(lacking=["nc_l_spectrum"])
    keys = ("lo", "hi") if raw else ("I",)
    if not sig:
        lack.append("nc_l_sig")
    if any(s.get(k) is None for s in sig for k in keys):
        lack.append("nc_l_range" if raw else "nc_l_I")
    if any(not s.get("N") for s in sig):
        lack.append("nc_l_N")
    lack += _miss(q, *(("s_lo",) if raw and (q.get("s_lo") is None or q.get("s_hi") is None) else () if raw else ("s_I",)),
                  "s_N", "s_m", "s_M", "s_P", *(("m",) if kind == "purity" else ("n_lim",)))
    if kind == "purity" and not M:
        lack.append("nc_l_M")
    rep = q.get("repeat") or (spectrum or {}).get("repeat")
    if lack:
        return _out(lacking=dict.fromkeys(lack), repeat=rep)
    if raw:
        rng = [(q["s_lo"], q["s_hi"])] + [(s["lo"], s["hi"]) for s in sig]
        I = [float(v) for v in spectrum["areas"](rng)]
        pairs, solv = QN.overlap(rng, spectrum["windows"])
        if pairs:
            notes.append(note("nc_overlap", n=len(pairs)))
        if solv:
            notes.append(note("nc_solvent", n=len(solv)))
    else:
        I = [q["s_I"]] + [s["I"] for s in sig]
    rel = (q.get("u_I") or 0) / 100
    signals = [{"I": v, "N": s["N"], "u_I": rel * v if rel else None} for v, s in zip(I[1:], sig)]
    std = {"I": I[0], "N": q["s_N"], "m_mg": q["s_m"], "M": q["s_M"], "P": q["s_P"] / 100}
    u = {"I_s": rel * I[0] if rel else None, "m_s": q.get("u_sm"), "P_s": q["u_sP"] / 100 if q.get("u_sP") else None}
    u.update({"m_x": q.get("u_m")} if kind == "purity" else {"n_lim": q.get("u_lim")})
    u = {k: v for k, v in u.items() if v}
    t = (rep, q.get("t1"), q.get("pulse"))
    return _run((lambda: QN.purity(signals, std, q["m"], M, u, *t)) if kind == "purity" else
                (lambda: QN.nmr_yield(signals, std, q["n_lim"], q.get("ratio") or 1.0, u, *t)), notes, I=I, repeat=rep)


def _qnmr_text(q, d, name, nucleus, where):
    t = QN.methods_text(d["res"], name or "the analyte", q.get("s_name") or "", sup(nucleus), marked=True)
    if not q.get("uid") or not where:
        return t
    first, sep, rest = t.partition("\n\n")
    return f"{first} The signals were integrated over {where[1]} ppm, the signal of the standard over {where[0]} ppm.{sep}{rest}"


# ---------------------------------------------------------------------------- DOSY
def _num(t):
    t = t.replace("−", "-")
    if re.fullmatch(r"[+-]?\d+,\d+", t):                     # deutsches Komma
        t = t.replace(",", ".")
    return float(t)


def _is_num(t):
    try:
        return np.isfinite(_num(t))
    except ValueError:
        return False


def parse_table(text):
    """Text (aus Excel, TopSpin oder getippt) -> (Gradienten, [Spalten], [Namen]). Trennzeichen Tabulator oder Semikolon, sonst
    Leerzeichen, sonst Komma; erste Zeile darf Namen enthalten. Ungleich lange Zeilen und Nichtzahlen: Ablehnung, nie überlesen."""
    lines = [x.rstrip() for x in str(text or "").splitlines() if x.strip()]
    if not lines:
        raise Refused("nc_table_empty")
    sep = next((s for s in "\t;" if any(s in x for x in lines)), None)
    if sep is None and not any(re.search(r"\S\s+\S", x) for x in lines):
        sep = ","
    rows = [[c.strip() for c in (x.split(sep) if sep else x.split())] for x in lines]
    names = None
    if not all(_is_num(c) for c in rows[0]):
        names = rows.pop(0)[1:]
    n = len(rows[0]) if rows else 0
    if n < 2:
        raise Refused("nc_table_columns")
    for i, r in enumerate(rows, 2 if names is not None else 1):
        if len(r) != n or not all(_is_num(c) for c in r):
            raise Refused("nc_table_row", n=i)
    if names is not None and len(names) != n - 1:
        if sep is not None:
            raise Refused("nc_table_head")
        names = None                                          # Leerzeichen in den Namen: nicht zuzuordnen
    a = np.array([[_num(c) for c in r] for r in rows])
    return a[:, 0], [a[:, k] for k in range(1, n)], [x or f"signal {i}" for i, x in enumerate(names or [""] * (n - 1), 1)]


def dosy(d, data=None):
    """data: (Gradienten, [Intensitäten], [Namen]) einer gelesenen Messung, sonst gilt die Tabelle."""
    lack = [] if d.get("ser") or str(d.get("table") or "").strip() else ["nc_l_table"]
    if d.get("ser") and data is None:
        lack.append("nc_l_ser")
    if d.get("ser") and data is not None and not data[1]:
        lack.append("nc_l_ranges")
    lack += _miss(d, "unit", "gradient", "shape", "seq", "delta", "Delta")
    if d.get("unit") == "pct":
        lack += _miss(d, "gmax")
    if d.get("seq") == "bipolar":
        lack += _miss(d, "tau")
    if lack:
        return _out(lacking=dict.fromkeys(lack))
    try:
        g, cols, names = data if d.get("ser") else parse_table(d["table"])
        g = np.asarray(g, float) * (UNITS[d["unit"]] or d.get("gmax", 0) * 1e-4)
        bip, nuc = d["seq"] == "bipolar", d.get("nucleus") or "1H"
        tau = d["tau"] * 1e-3 if bip else None
        b = DO.b_values(g, d["delta"] * 1e-3, d["Delta"] * 1e-3, bip, d["shape"], d["gradient"], tau, DO.gamma_of(nuc))
    except Refused as ex:
        return _out(why=ex)
    fits = []
    for name, y in zip(names, cols):
        try:
            fits.append(dict(DO.fit(b, y), name=name, g=g))
        except Refused as ex:
            fits.append(dict(name=name, why=ex, b=b, I=np.asarray(y, float), g=g))
    good = [f for f in fits if "D" in f]
    notes = []
    for f in good:
        f["rh"] = DO.hydrodynamic_radius(f["D"], d["T"], d["eta"], f["ci"]) if d.get("T") and d.get("eta") else None
        notes += [(k, kw, f["name"]) for k, kw in f["warnings"]]
    if bool(d.get("T")) != bool(d.get("eta")):
        notes.append(note("nc_radius") + ("",))
    res = dict(fits=good, all=fits, g=g, b=b, nucleus=nuc, tau=tau, bipolar=bip) if good else None
    return _out(res, notes=notes, fits=fits)


def _dosy_text(d, r):
    f = r["res"]["fits"]
    both = d.get("T") and d.get("eta")
    t = DO.methods_text(f, d["delta"] * 1e-3, d["Delta"] * 1e-3, r["res"]["bipolar"], d["shape"], d["gradient"], r["res"]["tau"],
                           (float(r["res"]["g"].min()), float(r["res"]["g"].max())), [x["name"] for x in f], sup(r["res"]["nucleus"]),
                        d["T"] if both else None, d["eta"] if both else None, marked=True)
    if both and d.get("eta_src"):
        t = t.replace(" mPa s and `T`", f" mPa s ({d['eta_src']}) and `T`", 1)
    read = [q for k, q in (("gradient", "the gradient strengths"), ("delta", "`δ`"), ("Delta", "`Δ`")) if k in (d.get("from") or ())]
    if read:
        said = ", ".join(read[:-1]) + " and " * (len(read) > 1) + read[-1]
        t = t.replace("\n\n", f" {said[0].upper() + said[1:]} {'was' if read in (['`δ`'], ['`Δ`']) else 'were'} read from the acquisition data." + "\n\n", 1)
    if not both:
        t = t.replace("\n\n", (f" The sample temperature was {plain(d['T'])} K." if d.get("T") else " The sample temperature was not stated.") + "\n\n", 1)
    if d.get("ser") and d.get("proc"):                        # Herkunft der Intensitäten: Verarbeitung und Bereiche
        p, n = d["proc"], "\n\n"
        rs = [ppm(lo, hi, d.get("ref") or 0.0) for lo, hi in d["ranges"]]
        t = t.replace(n, f" The FIDs of all gradient steps were processed identically (exponential window, LB = {plain(p['lb'])} Hz; {p['si']} points; "
                         f"PHC0 = {plain(p['ph'][0])}°, PHC1 = {plain(p['ph'][1])}°; fifth-order polynomial baseline for each step); the intensities are the "
                         f"areas over {', '.join(rs[:-1]) + ' and ' * (len(rs) > 1) + rs[-1]} ppm." + n, 1)
    return t


# ---------------------------------------------------------------------------- Methodentext
def methods(key, part, d, name="", nucleus="1H", where=None):
    """Englischer Methodentext (mit Größen-Markierung) eines Ergebnisses, leer ohne Ergebnis."""
    if d is None or d["res"] is None:
        return ""
    return _evans_text(part, d) if key == "evans" else _qnmr_text(part, d, name, nucleus, where) if key == "qnmr" else _dosy_text(part, d)


def ppm(lo, hi, ref=0.0):
    a, b = sorted((lo + ref, hi + ref))
    return f"{b:.2f}–{a:.2f}"

