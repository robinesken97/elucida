"""elucida/core/lab_curves.py - Tab „HPLC + TGA“ ohne Oberfläche: Datei -> gewählte Kurve -> Zahlen -> Methodentext.

Ein Eintrag ist ein dict des Projektzustands: uid, kind („chrom“ | „tga“ | „dsc“ | „report“), file, label und nur das, was der
Nutzer angegeben hat. Gelesen wird mit formats/chrom_text und formats/thermal_text, gerechnet mit core/chromatography und
core/thermal. Fehlt eine Angabe (Zeiteinheit, Basislinie, Bezugsmasse, exotherme Richtung …), steht sie in `todo` und es gibt
keine Zahl; nichts wird vorbelegt. Umgerechnet werden nur Einheiten derselben Größe (g -> mg, K -> °C, mW/g -> W/g).
"""
from __future__ import annotations

import re

import numpy as np

from elucida.app.i18n import T
from elucida.core import chromatography as CHR
from elucida.core import tables as TBL
from elucida.core import thermal as TH
from elucida.core import uvvis as core
from elucida.core.calc_common import Refused, note_text, plain
from elucida.formats import chrom_text as CT
from elucida.formats import thermal_text as TT

KINDS = ("chrom", "report", "tga", "dsc")
TIME = {"min": 60.0, "s": 1.0, "h": 3600.0}                    # -> s
MASS_MG = {"mg": 1.0, "g": 1000.0, "µg": 1e-3}
FLOW = {"W/g": (1.0, "W/g"), "mW/mg": (1.0, "W/g"), "mW/g": (1e-3, "W/g"), "mW": (1.0, "mW"), "W": (1e3, "mW"),
        "µW": (1e-3, "mW")}                                    # µV und µV/mg sind Thermospannungen: ohne Kalibrierung keine Enthalpie
TURN_K = 2.0                                                   # K: Umkehr der Temperatur trennt zwei Läufe


def detect(path):
    """„chrom“ | „thermal“ | None: nur bekannte Geräteformate, am Inhalt erkannt."""
    for kind, readers in (("chrom", CT.READERS), ("thermal", TT.READERS)):
        if any(test(path) for test, _read in readers):
            return kind
    return None


# Freie Textdateien (Spaltenwahl, app/column_dialog.py): Größen mit Beschriftung und wählbaren Einheiten, Pflichtgruppen
MODULE = {"chrom": CT, "thermal": TT}
COLUMNS = {"chrom": (("t", "lab_q_time", ("min", "s")), ("y", "lab_signal", ("mAU", "AU", "mV", "µV", "pA", "a.u."))),
           "thermal": (("T", "lab_q_temp", ("°C", "K")), ("t", "lab_q_time", ("min", "s", "h")), ("mass", "lab_q_mass", TT.MASS),
                       ("mass_pct", "lab_q_mass_pct", TT.PCT), ("hf", "lab_q_flow", ("mW", "W/g", "mW/mg", "µW", "W")))}
NEED = {"chrom": (("t",), ("y",)), "thermal": (("T",), ("mass", "mass_pct", "hf"))}


def free_kind(path):
    """Art einer freien Textdatei nach ihren Spaltenköpfen: Temperatur mit Masse oder Wärmestrom, Zeit ohne Temperatur, sonst None."""
    try:
        p = TT.inspect(path)["proposal"]
    except ValueError:
        return None
    if "T" in p:
        return "thermal" if {"mass", "mass_pct", "hf"} & set(p) else None
    return "chrom" if "t" in CT.inspect(path)["proposal"] and not {"mass", "mass_pct", "hf"} & set(p) else None


def column_args(kind, c):
    """Wahl des Dialogs -> Argumente von `read_columns` (stehen so im Projekt)."""
    more = {"table": c["table"], "dec": c["dec"]}
    if kind == "chrom":
        return {"t": c["columns"]["t"], "y": c["columns"]["y"], "t_unit": c["units"]["t"], "y_unit": c["units"]["y"], **more}
    return {"columns": c["columns"], "units": c["units"], **more}


def read(e):
    """Datei eines Eintrags lesen; `cols` = bestätigte Spaltenwahl einer freien Textdatei."""
    mod, plain_read = (CT, CT.read_chromatogram) if e["kind"] == "chrom" else (TT, TT.read_thermal)
    return mod.read_columns(e["file"], **e["cols"]) if e.get("cols") else plain_read(e["file"])


def thermal_kinds(d):
    """Was eine TGA/DSC-Datei enthält: [„tga“, „dsc“] (simultane Messung: beides)."""
    qs = set().union(*(c["q"] for c in d["curves"]))
    return (["tga"] if qs & {"mass", "mass_pct"} else []) + (["dsc"] if "hf" in qs else [])


def sample_mg(text):
    """Einwaage der Datei („4,20 mg“) in mg oder None; „1,234“ kann Tausend heißen: keine Zahl."""
    m = re.fullmatch(r"\s*(\d+(?:[.,]\d+)?)\s*(mg|g|µg|ug)\s*", text or "")
    if not m or re.fullmatch(r"[1-9]\d{0,2},\d{3}", m[1]):
        return None
    v = float(m[1].replace(",", ".")) * MASS_MG[m[2].replace("ug", "µg")]
    return v if v > 0 else None


# ---------------------------------------------------------------------------- Abbildungen (auch aus dem Zustand, ohne Tab)
SUFFIX = {"chrom": "_chromatogram", "tga": "_TGA", "dsc": "_DSC"}


def hosts(entries):
    """{uid: Eintrag, in dessen Abbildung die Messung mit steht} (`with`). Eine Messung, die selbst woanders steht, nimmt keine
    weitere mit: ihre eigene Abbildung gibt es in SI und Export nicht."""
    out, by = {}, {e["uid"]: e for e in entries}
    for e in entries:
        if e["uid"] in out:
            continue
        for u in e.get("with") or []:
            if u != e["uid"] and by.get(u, {}).get("kind") == e["kind"] and not any(h["uid"] == u for h in out.values()):
                out.setdefault(u, e)
    return out


def figure_items(entries):
    """[(Eintrag, Namensteil)] der Abbildungen für SI und Export; gleiche Art mehrmals: mit ihrem Namen. Berichte haben keine, eine
    Messung in der Abbildung einer anderen keine eigene."""
    inside = hosts(entries)
    es, out, used = [e for e in entries if e["kind"] != "report" and e["uid"] not in inside], [], set()
    for e in es:
        twin = sum(x["kind"] == e["kind"] for x in es) > 1
        sfx = SUFFIX[e["kind"]] + (f"_{core.safe_name(e['label']).replace(' ', '_')}" if twin else "")
        base, n = sfx, 2
        while sfx.lower() in used:
            sfx, n = f"{base}_{n}", n + 1
        used.add(sfx.lower())
        out.append((e, sfx))
    return out


# ---------------------------------------------------------------------------- Chromatogramm
def chrom_curve(e, d):
    """Gewähltes Signal -> dict(t, y, t_unit, y_unit, label, wavelength, asks)."""
    s = d["signals"][min(int(e.get("signal") or 0), len(d["signals"]) - 1)]
    return {"t": s["t"], "y": s["y"], "t_unit": s["t_unit"] or e.get("t_unit") or "", "y_unit": s["y_unit"] or e.get("y_unit") or "",
            "label": s["label"], "wavelength": s["wavelength"],
            "asks": [k for k in ("t_unit", "y_unit") if not s[k]]}


def peaks_of(e):
    """Peaks eines Eintrags nach der Zeit; Nummer = Stelle in dieser Liste."""
    return sorted(e.get("peaks") or [], key=lambda p: (p["a"], p["b"]))


def ratio(e, rows, key):
    """ee (key „ee“) oder dr („dr“) der zwei vom Nutzer benannten Peaks -> dict, None (nichts gewählt) oder Refused."""
    ids = [i for i in (e.get(key) or []) if i]
    if len(ids) < 2 or ids[0] == ids[1]:
        return None
    by = {r["id"]: r for r in rows}
    if any(i not in by for i in ids):
        return None
    pair = [by[i] for i in ids]
    q = next((k for k in ("area", "percent") if all(p.get(k) is not None for p in pair)), None)
    if q is None:
        return None
    try:
        r = CHR.enantiomeric_excess(*(p[q] for p in pair)) if key == "ee" else \
            CHR.diastereomeric_ratio(*(p[q] for p in pair), e.get("response"))
    except Refused as ex:
        return ex
    return dict(r, peaks=[p["n"] for p in pair])


def chrom_eval(e, d):
    """-> dict(curve, res (None ohne vollständige Angaben), rows, ee, dr, todo, notes)."""
    c = chrom_curve(e, d)
    out = {"curve": c, "res": None, "rows": [], "ee": None, "dr": None, "todo": [], "notes": list(d["warnings"])}
    if not c["t_unit"]:
        out["todo"].append(T("lab_ask_tunit"))
        return out
    ps = peaks_of(e)
    if not ps:
        return out
    try:
        res = CHR.integrate(c["t"], c["y"], [(p["a"], p["b"]) for p in ps], e.get("base"), e.get("points"), float(e.get("half") or 0.0))
    except Refused as ex:
        out["todo"].append(str(ex))
        return out
    out["res"] = res
    out["rows"] = [dict(r, id=p["id"], n=n, name=p.get("name") or "") for n, (p, r) in enumerate(zip(ps, res["peaks"]), 1)]
    out["notes"] += [note_text(w) for w in res["warnings"]]
    _ratios(e, out)
    return out


def _ratios(e, out):
    for k in ("ee", "dr"):
        r = ratio(e, out["rows"], k)
        if isinstance(r, Refused):
            out["todo"].append(str(r))
        else:
            out[k] = r


def report_eval(e):
    """Bestätigte Zeilen eines Berichts (Integrale des Geräts, nichts nachgerechnet) -> wie `chrom_eval`."""
    out = {"rows": [dict(r, n=n) for n, r in enumerate(e.get("rows") or [], 1)], "ee": None, "dr": None, "todo": [], "notes": [],
           "res": None, "curve": None}
    if out["rows"] and not e.get("t_unit"):                    # ohne Einheit kein Text: „min“ wäre geraten
        out["todo"].append(T("lab_ask_tunit"))
    _ratios(e, out)
    return out


@TBL.marks
def chrom_text(e, r):
    """Englischer Methodentext mit Ergebnis (Kern: core/chromatography)."""
    if r["res"] is None:
        return ""
    lam = r["curve"]["wavelength"] or e.get("lam")
    det = f"UV detection at {core.round_half_up(lam, 0):.0f} nm" if lam else ""
    return CHR.methods_text(r["res"], r["ee"], r["dr"], det, r["curve"]["t_unit"], marked=True)


@TBL.marks
def report_text(e, r):
    """Werte aus einem Bericht: Herkunft genannt, ee und dr aus den gedruckten Flächen."""
    unit = e.get("t_unit")
    if not r["rows"] or not unit:
        return ""
    m = ["Retention times and peak areas were taken from the report of the chromatography data system."]
    if any(x.get("percent") is not None for x in r["rows"]):
        m.append("Percentages are area percentages without response factors and do not represent mass or mole fractions.")
    if r["ee"]:
        m.append("The enantiomeric excess was calculated as |A_1 − A_2|/(A_1 + A_2) from the peak areas of the enantiomers.")
    if r["dr"]:
        f = r["dr"]["response"]
        m.append("The diastereomeric ratio was calculated from the peak areas " + (
            "assuming equal detector response of the diastereomers." if f == "equal" else f"with a relative response factor of {plain(f)}."))
    res = ["; ".join(f"`t`R = {x['t_R']:g} {unit}" + (f" ({core.round_half_up(x['percent'], 1):.1f} area%)" if x.get("percent") is not None else "")
                     for x in r["rows"])]
    if r["ee"]:
        res.append(f"ee = {core.round_half_up(r['ee']['ee'], 1):.1f}%")
    if r["dr"]:
        res.append("dr = " + ":".join(f"{core.round_half_up(v, 0):.0f}" for v in r["dr"]["dr"]))
    return " ".join(m) + "\n\n" + "; ".join(res) + "."


# ---------------------------------------------------------------------------- TGA/DSC
def _celsius(v, unit):
    return v - 273.15 if unit == "K" else v


def runs(temp, segment=None):
    """Abschnitte einer Messung, aus denen der Nutzer wählt: Segmente der Datei, sonst Läufe zwischen den Umkehrpunkten der
    Temperatur (Umkehr > TURN_K) -> [dict(i0, i1 (ausschließlich), T0, T1, seg (Nummer oder None))]."""
    n, x = len(temp), np.asarray(temp, float)
    if n < 2:
        return []
    if segment is not None and np.isfinite(segment).all() and len(np.unique(segment)) > 1:
        cut = [0] + [int(i) + 1 for i in np.flatnonzero(np.diff(segment))] + [n]
        return [dict(i0=a, i1=b, T0=float(x[a]), T1=float(x[b - 1]), seg=int(segment[a])) for a, b in zip(cut, cut[1:]) if b - a > 1]
    if not np.isfinite(x).all():
        return []
    turn, k_hi, k_lo, up = [0], 0, 0, None
    for i in range(1, n):
        if x[i] > x[k_hi]:
            k_hi = i
        if x[i] < x[k_lo]:
            k_lo = i
        if up is not False and x[k_hi] - x[i] > TURN_K:            # gefallen: der Lauf endete am höchsten Punkt
            if up:
                turn.append(k_hi)
            up, k_lo, k_hi = False, i, i
        elif up is not True and x[i] - x[k_lo] > TURN_K:
            if up is False:
                turn.append(k_lo)
            up, k_hi, k_lo = True, i, i
    turn = sorted(set(turn + [n - 1]))
    return [dict(i0=a, i1=b + 1, T0=float(x[a]), T1=float(x[b]), seg=None) for a, b in zip(turn, turn[1:]) if b > a]


def thermal_curve(e, d):
    """Gewählte Kurve und gewählter Abschnitt -> dict(T [°C], t [s] | None, y, unit, runs, program (nur Programmtemperatur),
    asks (Einheiten, die die Datei nicht nennt), todo)."""
    want = ("mass_pct", "mass") if e["kind"] == "tga" else ("hf",)
    cs = [i for i, c in enumerate(d["curves"]) if set(want) & set(c["q"])]
    if not cs:
        raise ValueError(T("lab_no_quantity"))
    i = e.get("curve")
    c = d["curves"][i if i in cs else cs[0]]
    q, own, asks = c["q"], e.get("units") or {}, []

    def unit(k):
        u = q[k]["unit"]
        if not u:
            asks.append(k)
        return u or own.get(k) or ""
    ky = next(k for k in want if k in q)
    kt = "T" if "T" in q else "T_ref" if "T_ref" in q else None
    out = {"curves": cs, "label": c["label"], "T": None, "t": None, "y": q[ky]["v"], "unit": unit(ky), "key": ky, "runs": [],
           "program": kt == "T_ref", "asks": asks, "todo": []}
    if kt is None:
        out["todo"].append(T("lab_no_temp"))
        return out
    ut = unit(kt)
    if not ut or not out["unit"]:
        out["todo"].append(T("lab_ask_units"))
    out["T_unit"] = "°C" if ut else ""
    temp = _celsius(q[kt]["v"], ut)
    out["runs"] = runs(temp, c["segment"])
    if "t" in q:
        ut = unit("t")
        out["t"] = q["t"]["v"] * TIME[ut] if ut in TIME else None
    p, sel = e.get("piece"), slice(None)
    if isinstance(p, int) and 0 <= p < len(out["runs"]):
        sel = slice(out["runs"][p]["i0"], out["runs"][p]["i1"])
    elif len(out["runs"]) > 1:
        out["todo"].append(T("lab_ask_piece"))
    out["T"], out["y"] = temp[sel], out["y"][sel]
    out["t"] = out["t"][sel] if out["t"] is not None else None
    if e["kind"] == "tga" and out["unit"] in MASS_MG:
        out["y"], out["unit"] = out["y"] * MASS_MG[out["unit"]], "mg"
    return out


def tga_eval(e, d, formula=""):
    """Je Stufe der Massenverlust, mit Solvat der berechnete Gehalt -> dict(curve, rows, todo, notes)."""
    c = thermal_curve(e, d)
    out = {"curve": c, "rows": [], "todo": list(c["todo"]), "notes": list(d["warnings"])}
    if c["program"]:
        out["notes"].append(T("lab_program_temp"))
    if c["todo"]:
        return out
    for n, s in enumerate(e.get("steps") or [], 1):
        row = {"id": s["id"], "n": n, "a": s["a"], "b": s["b"], "res": None, "calc": None, "solvate": (s.get("solvate") or "").strip(), "why": ""}
        try:
            row["res"] = TH.mass_loss(c["T"], c["y"], s["a"], s["b"], e.get("reference"), float(e.get("half") or 0.0))
        except Refused as ex:
            row["why"] = str(ex)
            if str(ex) not in out["todo"]:
                out["todo"].append(str(ex))
        if row["solvate"]:
            try:
                row["calc"] = TH.solvate_from_formula(formula, row["solvate"])["percent"] if formula else None
                if not formula:
                    out["notes"].append(T("lab_no_formula"))
            except (Refused, ValueError):
                out["notes"].append(T("lab_solvate_bad", t=row["solvate"]))
        out["rows"].append(row)
    return out


def tga_text(e, r):
    """Je Stufe ein Satz des Kerns; Bedingungen (Gas, Heizrate) sind Angaben des Nutzers."""
    paras = [TH.tga_text(x["res"], x["calc"], x["solvate"], e.get("gas") or "", e.get("rate") or None, marked=True) for x in r["rows"] if x["res"]]
    if len(paras) > 1:                                         # mehrere Stufen: Bereich vor jedes Ergebnis
        paras = [p.replace("\n\nMass loss", f"\n\n{x['a']:g}–{x['b']:g} °C: mass loss")
                 for p, x in zip(paras, (x for x in r["rows"] if x["res"]))]
    return _join(paras, r["curve"]["program"])


def _join(paras, program):
    """Mehrere Texte „Rechenweg, Leerzeile, Ergebnis“ zu einem: jeder Satz einmal, die Ergebnisse zusammen."""
    if not paras:
        return ""
    how, res = [], []
    for p in paras:
        a, b = p.split("\n\n")
        how += [s for s in re.split(r"(?<=[.)])\s+(?=[A-Z])", a) if s not in how]
        res.append(b.rstrip("."))
    if program:
        how.append("Temperatures refer to the temperature program.")
    return " ".join(how) + "\n\n" + "; ".join(res) + "."


def dsc_eval(e, d, M=None):
    """Je Peak Fläche, Maximum und (mit gewähltem Basislinienbereich) Onset -> dict(curve (y in W/g bzw. mW wie gemessen), rows,
    todo, notes, mass (mg), mass_file)."""
    c = thermal_curve(e, d)
    own = sample_mg(d["sample_mass"])
    out = {"curve": c, "rows": [], "todo": list(c["todo"]), "notes": list(d["warnings"]), "mass": e.get("mass") or own, "mass_file": own,
           "exo_file": d["exo"]}
    if c["program"]:
        out["notes"].append(T("lab_program_temp"))
    if c["todo"]:
        return out
    if c["unit"] not in FLOW:
        out["todo"].append(T("lab_flow_volt", u=c["unit"]))
        return out
    f, unit = FLOW[c["unit"]]
    c["y"], c["unit"] = c["y"] * f, unit
    if e.get("exo") not in ("up", "down"):
        out["todo"].append(T("calc_exo"))
        return out
    for n, p in enumerate(e.get("peaks") or [], 1):
        row = {"id": p["id"], "n": n, "a": p["a"], "b": p["b"], "base": p.get("base"), "area": None, "onset": None, "why": ""}
        try:
            row["area"] = TH.dsc_area(c["T"], c["y"], p["a"], p["b"], e["exo"], unit, out["mass"], c["t"],
                                      None if c["t"] is not None else e.get("rate") or None, M, float(e.get("half") or 0.0))
            out["notes"] += [note_text(w) for w in row["area"]["warnings"]]
            if row["base"]:
                row["onset"] = TH.dsc_onset(c["T"], c["y"], row["base"], row["area"]["T_peak"], e["exo"], unit, out["mass"],
                                            float(e.get("window") or 1.0))
        except Refused as ex:
            row["why"] = str(ex)
            if str(ex) not in out["todo"]:
                out["todo"].append(str(ex))
        out["rows"].append(row)
    return out


def dsc_text(e, r, M=None):
    mass = r["mass"] if r["curve"]["unit"] == "mW" else None
    paras = [TH.dsc_text(x["area"], x["onset"], e.get("gas") or "", mass, marked=True) for x in r["rows"] if x["area"]]
    t = _join(paras, r["curve"]["program"])
    if t and M is not None:
        a, b = t.split("\n\n")
        t = a + f" Molar enthalpies refer to `M` = {core.round_half_up(M, 2):.2f} g mol-1.\n\n" + b
    return t


def evaluate(e, d, formula="", M=None):
    """Auswertung eines Eintrags; d = `read(e)` (Bericht: None)."""
    if e["kind"] == "report":
        return report_eval(e)
    if e["kind"] == "chrom":
        return chrom_eval(e, d)
    return tga_eval(e, d, formula) if e["kind"] == "tga" else dsc_eval(e, d, M)


def methods(e, r, M=None, marked=False):
    """Methodentext eines Eintrags; marked: Größen in Backticks (für `methods_html`). Indizes wie überall mit Unterstrich."""
    t = _methods(e, r, M)
    for a in ("`T`onset", "`T`peak", "`t`R"):
        t = t.replace(a, a[1] + "_" + a[3:])
    t = t.replace("Δh = ", "Δ`h` = ").replace("ΔH = ", "Δ`H` = ")
    return t if marked else TBL.unmark(t)


def _methods(e, r, M):
    if e["kind"] == "report":
        return report_text(e, r, marked=True)
    if e["kind"] == "chrom":
        return chrom_text(e, r, marked=True)
    return tga_text(e, r) if e["kind"] == "tga" else dsc_text(e, r, M)
