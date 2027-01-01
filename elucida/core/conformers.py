"""elucida/core/conformers.py - freie Energie einer Spezies aus mehreren Konformeren (Reaktionspfad), ohne Qt und ohne Leser.

„lowest“: das Konformer mit dem tiefsten G. „boltzmann“: G = −RT ln Σ gᵢ exp(−Gᵢ/RT), gerechnet relativ zum tiefsten G (mit den
absoluten Energien liefe die Exponentialfunktion über). gᵢ ist die Entartung, immer 1, solange der Nutzer nichts einträgt.

Die Summe gilt nur für unterscheidbare Konformere derselben Spezies bei gleicher Temperatur, gleichem Druck und gleicher Methode.
Was dagegen spricht, ist ein Fehler ohne Wert, nie ein still gerechneter; Meldungen gehen als Code zurück wie in `composite.py`."""
from __future__ import annotations

from decimal import Decimal, localcontext

from elucida.core import composite as C

MODES = ("lowest", "boltzmann")
SAME_E = Decimal("0.000001")                      # Eh: gleiche Endenergie trotz anderer Atomreihenfolge


def rt(T):
    """RT in Hartree."""
    return C.convert(C.R_GAS * Decimal(T) / 1000, "kJ")


def _names(confs, idx):
    return ", ".join(confs[i]["name"] for i in idx)


def check(confs, kind="G", mode="lowest"):
    """Meldungen zu den Konformeren einer Stufe. confs: [dict(name, G, E, T, P, level, els, xyz, charge, mult, g, n_imag, graph)];
    graph: Kennung des Bindungsnetzes, falls bekannt."""
    out, first = [], confs[0]
    miss = [i for i, c in enumerate(confs) if c.get("G") is None]
    if miss:
        out.append(C.issue("no_G", names=_names(confs, miss)))
    if mode == "boltzmann" and kind != "G":
        out.append(C.issue("only_G", kind=kind))
    if any(sorted(c["els"]) != sorted(first["els"]) for c in confs):
        out.append(C.issue("atoms"))
    for key in ("charge", "mult"):
        if len({c.get(key) for c in confs}) > 1:
            out.append(C.issue(key, values=[str(c.get(key)) for c in confs]))
    if len({c.get("ms") for c in confs}) > 1:                # Broken Symmetry und High-Spin haben dieselbe Multiplizität in der Eingabe
        out.append(C.issue("ms", "warn"))
    for key, code in (("T", "temperature"), ("P", "pressure"), ("level", "level")):
        vals = [c.get(key) or "" for c in confs]
        if key != "level":                                  # „298.15“ und „298.150“ sind dieselbe Angabe
            vals = [str(C.number(v).normalize()) if C.number(v) is not None else v for v in vals]
        if len(set(vals)) > 1:
            out.append(C.issue(code, values=list(dict.fromkeys(c.get(key) or "?" for c in confs))))
        elif not vals[0] and not miss and (key == "T" or key == "level"):
            out.append(C.issue("no_" + code))
    if len({c["graph"] for c in confs if c.get("graph")}) > 1:       # Isomere oder ein lang gewordener Abstand: der Nutzer entscheidet
        out.append(C.issue("bonds", "warn"))
    if len({c.get("n_imag") for c in confs if c.get("n_imag") is not None}) > 1:
        out.append(C.issue("n_imag", "warn"))
    for i, a in enumerate(confs):
        for b in confs[i + 1:]:
            same = C.same_geometry(a, b) if list(a["els"]) == list(b["els"]) else \
                a.get("E") is not None and b.get("E") is not None and abs(a["E"] - b["E"]) < SAME_E
            if same:                                        # doppelt gezählt verschöbe G um −RT ln 2
                out.append(C.issue("same", "error" if list(a["els"]) == list(b["els"]) else "warn", a=a["name"], b=b["name"]))
    return out


def combine(mode, confs, kind="G"):
    """-> dict(value [Eh] oder None, best (Index des tiefsten G) oder None, weights [Anteile], issues)."""
    issues = check(confs, kind, mode) if len(confs) > 1 else []
    if any(i["level"] == "error" for i in issues) or any(c.get("G") is None for c in confs):
        return dict(value=None, best=None, weights=[], issues=issues)
    with localcontext() as ctx:
        ctx.prec = 40
        gs = [Decimal(c["G"]) for c in confs]
        best = min(range(len(gs)), key=lambda i: gs[i])
        T = C.number(confs[0].get("T"))
        weights = []
        if T:                                                # Anteile gehören auch beim tiefsten G in die Tabelle
            e = rt(T)
            q = [Decimal(int(c.get("g") or 1)) * (-(g - gs[best]) / e).exp() for c, g in zip(confs, gs)]
            weights = [x / sum(q) for x in q]
        value = gs[best]
        if mode == "boltzmann" and len(confs) > 1 or mode == "boltzmann" and int(confs[0].get("g") or 1) > 1:
            value = gs[best] - e * sum(q).ln()
        return dict(value=+value, best=best, weights=weights, issues=issues)
