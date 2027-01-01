"""elucida/tabs/level_texts.py - Texte zu den Stufen eines Energieprofils und zu ihrer Thermochemie: gemittelte Wurzeln, tiefer
liegende Zustände, Stufen ohne G und H, Behandlung kleiner Schwingungen. Texte der Ausgabe englisch (HTML), Hinweise in der Sprache der
Oberfläche; nur, was die Ausgabe der Rechnung druckt."""
from __future__ import annotations

from elucida.app.i18n import T
from elucida.core.orbpanel import MULT

QUANTITY = {"G": "Gibbs free energy", "H": "enthalpy"}


def joined(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


# ---------------------------------------------------------------------------- Multireferenz
def averaged(c, r):
    """„3 singlet and 2 triplet roots“: Wurzeln, über die das CASSCF unter dem Ergebnis r gemittelt ist; "" bei einer einzigen Wurzel,
    unvollständiger Ausgabe und Methoden ohne CASSCF-Ergebnis. Gewichte liest `formats.multireference` nicht: nie genannt."""
    cas = next((x for x in c.get("multireference") or [] if x["method"] == "CASSCF" and x.get("group") == r.get("group")), None)
    if cas is None or r["method"] == "SORCI":
        return ""
    roots = {}
    for s in cas["states"]:
        roots[s["multiplicity"]] = roots.get(s["multiplicity"], 0) + 1
    n = sum(roots.values())
    if n < 2 or n != sum(cas["expected_roots"].values()):
        return ""
    return joined(f"{k} {MULT.get(m, f'multiplicity-{m}')}" for m, k in sorted(roots.items())) + " roots"


def lower_state(r, k):
    """(Zustand, Abstand in Hartree < 0) des tiefsten Zustands desselben Ergebnisses, wenn er unter dem gewählten liegt, sonst None."""
    num = lambda s: float(s["energy"].replace("D", "E").replace("d", "e"))      # noqa: E731
    low = min(r["states"], key=num)
    d = num(low) - num(r["states"][k])
    return (low, d) if d < -1e-9 else None


def averaged_sentence(rows, label):
    """Satz der Unterschrift: worüber die Orbitale der Multireferenz-Stufen gemittelt sind."""
    by = {}
    for r in rows:
        if r.get("mr_avg"):
            by.setdefault(r["mr_avg"], []).append(label(r["label"]))
    if not by:
        return ""
    mr = sum(1 for r in rows if r.get("mr"))
    if len(by) == 1:
        text, names = next(iter(by.items()))
        return f" The CASSCF orbitals were state-averaged over {text}" + ("." if len(names) == mr else f" ({', '.join(names)}).")
    return " The CASSCF orbitals were state-averaged over " + "; ".join(f"{t} ({', '.join(n)})" for t, n in by.items()) + "."


def mark_gaps(rows, missing):
    """Stufen hinter einer fehlenden kennzeichnen (`gap_before`: Pfade), damit kein Verbinder die Lücke überspringt."""
    for it in missing:
        for p in it["paths"]:
            on = [r for r in rows if p in r["paths"]]
            later = [r["step"] for r in on if r["step"] > it["step"]]
            if later and all(r["step"] != it["step"] for r in on):
                for r in on:
                    if r["step"] == min(later):
                        r["gap_before"] = set(r.get("gap_before") or ()) | {p}


def missing_sentence(names, kind):
    """Satz zu Stufen ohne G bzw. H (Multireferenz ohne Frequenzrechnung); names als HTML."""
    if not names:
        return ""
    one = len(names) == 1
    return (f" No {QUANTITY[kind]} is available for {joined(names)} (no frequency calculation); "
            f"{'this level is' if one else 'these levels are'} not shown.")


def nics_where(geo, k, n):
    """Klammer der Legende eines NICS-Scans: Höhe über der Ebene, Bereich entlang der Normalen, sonst die Nummer des Scans."""
    if geo[0] == "plane":
        return f"{geo[1]:.1f}"
    if geo[0] == "normal":
        lo, hi = (geo[1], geo[2]) if geo[1] < -0.05 and geo[2] > 0.05 else sorted((abs(geo[1]), abs(geo[2])))
        return f"{lo:.1f} to {hi:.1f} Å".replace("-", "−")
    return f"scan {k}" if n > 1 else ""


# ---------------------------------------------------------------------------- Thermochemie
def _num(s):
    """„1.000000000“ -> „1.000“, „0.965000000“ -> „0.965“: Nullen am Ende weg, mindestens drei Stellen."""
    a, _, b = s.partition(".")
    return f"{a or '0'}.{b.rstrip('0').ljust(3, '0')}"


def thermo_parts(thermos) -> list:
    """Angaben zur Thermochemie mehrerer Rechnungen als Satzteile (englisch, Klartext)."""
    ths = [t for t in thermos if t and t.get("G")]
    out = []
    q = [t for t in ths if t.get("qrrho")]
    if q:
        cut = list(dict.fromkeys(t["cutoff"] for t in q if t.get("cutoff")))
        out.append("vibrational entropies from the quasi-RRHO treatment"
                   + (" for some of the species" if len(q) < len(ths) else "")
                   + (f" (cut-off frequency {' or '.join(cut)} cm-1; " if cut else " (") + "reference frequency not given in the output)")
    scales = list(dict.fromkeys(_num(t["scale"]) for t in ths if t.get("scale")))
    if len(scales) == 1 and all(t.get("scale") for t in ths):
        out.append("frequencies not scaled" if float(scales[0]) == 1 else f"frequencies scaled by {scales[0]}")
    elif scales:
        out.append(f"frequency scaling factors {' and '.join(scales)}" + ("" if all(t.get("scale") for t in ths) else " (not given for all species)"))
    return out


def thermo_sentence(thermos) -> str:
    """„Vibrational entropies from …; frequencies not scaled.“ oder "" (Klartext, „cm-1“)."""
    p = "; ".join(thermo_parts(thermos))
    return p[:1].upper() + p[1:] + "." if p else ""


def html(text):
    return text.replace("cm-1", "cm<sup>−1</sup>")


def temps_note(c):
    """Hinweis: Ausgabe mit mehreren Temperaturen, welche gilt; sonst ""."""
    th = c.get("thermo") or {}
    return T("lvl_temps", all=", ".join(f"{t} K" for t in th["temps"]), t=th.get("T") or "?") if th.get("temps") else ""
