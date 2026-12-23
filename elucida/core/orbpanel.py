"""elucida/core/orbpanel.py - Orbitalübersicht ohne Oberfläche: Auswahl eines Bereichs, Beschriftung, gemeinsamer Ausschnitt und
Anordnung der Kacheln. Orbitale sind dicts: id (Nummer + Spin), no, spin ("", "a", "b"), occ, ev (eV oder None), front
(„HOMO−1“ … oder None), item (Datei und MO wie `e["orbitals"]`). Nummern, Besetzungen und Energien stehen in der Datei, nichts
wird geschätzt."""
from __future__ import annotations

import math

import numpy as np

DEFAULT = dict(on=False, mode="rel", below=3, above=3, lo=0, hi=0, off=[], flip=[], cols=4, order="asc", name=True, number=True,
               energy=True, occ=False, w=16.0, pt=8.0, single=False)
MAX = 60                                        # so viele Orbitale höchstens auf einer Tafel
GAP = 0.07                                      # Abstand der Kacheln (Zoll)
MIN_PT = 6.0                                    # kleinste Schrift, wenn eine Beschriftung breiter ist als ihre Kachel
SPINS = {"a": "α", "b": "β"}


def active_space(rows, results=()):
    """Aktiver Raum -> dict(lo, hi, electrons, orbitals, result) oder None. Zuerst nennt ihn die Ausgabe (results: Ergebnisse aus
    `formats.multireference`), wenn ihre Elektronenzahl zu den Besetzungen dieser Orbitale passt. Sonst die Besetzungen der
    Datei: genau ein lückenloser Block gebrochen besetzter Orbitale zwischen lauter doppelt besetzten und lauter leeren mit
    ganzzahliger Summe. Natürliche Orbitale einer korrelierten Rechnung (alle gebrochen) und ROHF (n = 1) sind keiner."""
    rows = sorted((r for r in rows if r["no"] is not None and r["occ"] is not None), key=lambda r: r["no"])
    if not rows or any(r["spin"] for r in rows):
        return None
    for res in reversed([r for r in results if r.get("method") == "CASSCF"]):
        nel, norb, lo = (res.get(k) for k in ("active_electrons", "active_orbitals", "active_start"))
        if None in (nel, norb, lo):
            continue
        got = [r for r in rows if lo <= r["no"] < lo + norb]
        rest = [r for r in rows if not lo <= r["no"] < lo + norb]
        if len(got) == norb and abs(sum(r["occ"] for r in got) - nel) < 1e-3 * norb and \
                all(abs(r["occ"] - (2 if r["no"] < lo else 0)) < 1e-4 for r in rest):
            return dict(lo=lo, hi=lo + norb - 1, electrons=nel, orbitals=norb, result=res)
    part = [i for i, r in enumerate(rows) if min(abs(r["occ"]), abs(r["occ"] - 2)) > 1e-4]
    if not part or all(abs(rows[i]["occ"] - 1) < 1e-4 for i in part):
        return None
    a, b = part[0], part[-1]
    n = sum(rows[i]["occ"] for i in part)
    if b - a + 1 != len(part) or b == len(rows) - 1 or abs(n - round(n)) > 1e-3 * len(part) or \
            any(r["occ"] < 1 for r in rows[:a]) or any(r["occ"] > 1 for r in rows[b + 1:]):
        return None
    return dict(lo=rows[a]["no"], hi=rows[b]["no"], electrons=round(n), orbitals=len(part), result=None)


MULT = {1: "singlet", 2: "doublet", 3: "triplet", 4: "quartet", 5: "quintet", 6: "sextet", 7: "septet"}


def active_text(space):
    """„CASSCF(4,4), state-averaged with 3 singlet and 2 triplet roots“; ohne Ausgabe nur, was die Besetzungen hergeben.
    Gewichte der Zustände liest `formats.multireference` nicht: sie werden nie genannt."""
    res, size = space["result"], f"({space['electrons']},{space['orbitals']})"
    if res is None:
        return f"{space['electrons']} electrons in {space['orbitals']} orbitals"
    roots = {}
    for s in res["states"]:
        roots[s["multiplicity"]] = roots.get(s["multiplicity"], 0) + 1
    n = sum(roots.values())
    if n < 2 or n != sum(res["expected_roots"].values()):
        return "CASSCF" + size
    names = [f"{k} {MULT.get(m, f'multiplicity-{m}')}" for m, k in sorted(roots.items())]
    names = names if len(names) < 3 else [", ".join(names[:-1]), names[-1]]
    return f"CASSCF{size}, state-averaged with {' and '.join(names)} roots"


def minus(text):
    return text.replace("-", "\u2212")


def rows_of(table, names, items, ids=None):
    """Orbitale einer Tabelle {Spin: [(Nummer, Besetzung, eV)]} (`orbitals.molden_table`). names: {Spin: {Nummer: HOMO…}},
    items: {(Nummer, Spin): item}; nur Orbitale mit item. Sind alle Energien 0 oder unbekannt, nennt die Datei keine."""
    known = any(ev == ev and abs(ev) > 1e-9 for rows in table.values() for _, _, ev in rows)
    out = []
    for spin, rows in table.items():
        for no, occ, ev in rows:
            if (no, spin) in items:
                out.append(dict(id=f"{no}{spin}", no=no, spin=spin, occ=occ, ev=ev if known and ev == ev else None,
                                front=names.get(spin, {}).get(no), item=items[no, spin]))
    return out


def offset(front):
    """„HOMO−2“ -> −2, „HOMO“ -> 0, „LUMO“ -> 1, „LUMO+1“ -> 2; sonst None."""
    if not front:
        return None
    n = int(front[4:].replace("\u2212", "-") or 0)
    return n if front.startswith("HOMO") else n + 1


def in_range(rows, st):
    """Orbitale des eingestellten Bereichs, auch ausgeschlossene; relativ zu HOMO/LUMO oder nach Nummer (je Spin)."""
    if st["mode"] == "rel":
        return [r for r in rows if (d := offset(r["front"])) is not None and -st["below"] <= d <= st["above"] + 1]
    lo, hi = sorted((st["lo"], st["hi"]))
    return [r for r in rows if r["no"] is None or lo <= r["no"] <= hi]


def blocks(rows, st):
    """Gezeigte Orbitale als [(Spin, [Orbital …])] in der eingestellten Reihenfolge, α und β getrennt."""
    off, out = set(st["off"]), []
    for spin in ("", "a", "b"):
        got = [r for r in in_range(rows, st) if r["spin"] == spin and r["id"] not in off]
        got.sort(key=lambda r: (r["no"] is None, r["no"] or 0), reverse=st["order"] == "desc")
        if got:
            out.append((spin, got))
    return out


def parts(r, st, spin=False):
    """Zeilenteile unter einer Kachel: [[Name, Nummer], [Energie, Besetzung]]; spin: α/β nennen (Einzelbild ohne Überschrift)."""
    sp = " " + SPINS[r["spin"]] if spin and r["spin"] else ""
    first, second = [], []
    if st["name"] and r["front"]:
        first.append(r["front"] + sp)
    if r["no"] is None:
        first.append(r["item"].get("label", ""))
    elif st["number"] or not first:                            # nie ganz ohne Kennung
        first.append(f"MO {r['no']}" + ("" if first else sp))
    if st["energy"] and r["ev"] is not None:
        second.append(minus(f"{r['ev']:.2f} eV"))
    if st["occ"] and r["occ"] is not None:
        second.append(f"$n$ = {r['occ']:.2f}")
    return [p for p in (first, second) if p]


def lines(r, st, width, room, spin=False):
    """Beschriftung als Zeilen: je Teil eine Zeile, zu breite umbrochen. width(Text) und room in derselben Einheit."""
    out = []
    for p in parts(r, st, spin):
        text = f"{p[0]} ({p[1]})" if len(p) == 2 and p[1].startswith("MO ") else ", ".join(p)
        out += [text] if len(p) == 1 or width(text) <= room else p
    return out


def hull(P, n=600):
    """Punkte, die P in n gleichmäßig verteilten Richtungen begrenzen: genügt für den Ausschnitt jeder Ansicht."""
    P = np.asarray(P, float)
    if len(P) <= n:
        return P
    k = np.arange(n) + 0.5
    phi, th = np.arccos(1 - 2 * k / n), math.pi * (1 + 5 ** 0.5) * k
    D = np.stack([np.cos(th) * np.sin(phi), np.sin(th) * np.sin(phi), np.cos(phi)], axis=1)
    keep = set()
    for i in range(0, n, 50):
        keep.update(np.argmax(P @ D[i:i + 50].T, axis=0).tolist())
    return P[sorted(keep)]


def over(top, base):
    """Orbital (RGBA float, Zeile 0 unten) über das Molekül (RGBA 8 Bit, Zeile 0 oben), beide mit gerader Deckkraft."""
    t, b = np.clip(top[::-1], 0, 1).astype(np.float32), base.astype(np.float32) / 255
    a = t[..., 3:] + b[..., 3:] * (1 - t[..., 3:])
    rgb = (t[..., :3] * t[..., 3:] + b[..., :3] * b[..., 3:] * (1 - t[..., 3:])) / np.maximum(a, 1e-6)
    return (np.concatenate([np.clip(rgb, 0, 1), a], axis=2) * 255 + 0.5).astype(np.uint8)


def layout(counts, cols, w_in, aspect, label_in, head_in):
    """Lagen in Zoll von oben links: Kacheln je Block, Überschriften, Größe. counts: Zahl je Block, aspect: Höhe/Breite.
    Alle Kacheln sind gleich groß, auch über die Blöcke hinweg."""
    cols = max(1, min(cols, max(counts)))
    tw = (w_in - GAP * (cols - 1)) / cols
    th, y, tiles, heads = tw * aspect, 0.0, [], []
    for n in counts:
        if head_in:
            heads.append(y)
            y += head_in
        rows = math.ceil(n / cols)
        tiles.append([((i % cols) * (tw + GAP), y + (i // cols) * (th + label_in + GAP)) for i in range(n)])
        y += rows * (th + label_in + GAP)
    return dict(tiles=tiles, heads=heads, tile=(tw, th), size=(w_in, max(0.2, y - GAP)), cols=cols)
