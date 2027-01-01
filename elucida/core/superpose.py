"""elucida/core/superpose.py - zwei Moleküle überlagern: Atome über die Verknüpfung zuordnen (RDKit), dann Kabsch. Ohne Oberfläche.

Molekül = dict(els, xyz (n×3, Å), bonds [(i, j)]), ein zusammenhängendes Teilchen. Zugeordnet wird nur, was eindeutig ist:
- gleiches Bindungsnetz: unter allen Zuordnungen, die das Netz erlaubt, die mit der kleinsten RMSD (das ist die RMSD zweier
  symmetrischer Moleküle; eine andere, gleich gute Zuordnung ändert sie nicht);
- verschiedene Netze: der größte gemeinsame zusammenhängende Teil, nur wenn er eindeutig ist, sonst `Refused`.
Bindungsordnungen zählen nicht (weder CIF noch xyz nennen sie). Gedreht wird nur echt (det = +1); das Spiegelbild nur auf Wunsch."""
from __future__ import annotations

import itertools

import numpy as np

H = ("H", "D")
MAX_MATCHES = 20000                                          # so viele Zuordnungen werden höchstens durchgerechnet
MIN_SHARE, MIN_ATOMS = 0.5, 4                                # gemeinsamer Teil: Anteil am kleineren Molekül, Zahl der Atome
MIRROR_GAIN = 0.05                                           # Å: um so viel (und mindestens um die Hälfte) besser passt das Spiegelbild


class Refused(ValueError):
    """Keine eindeutige Überlagerung; `why`: „small“, „none“, „ambiguous“, „many“, „h“."""

    def __init__(self, why, **info):
        super().__init__(why)
        self.why, self.info = why, info


def heavy(mol):
    return [k for k, e in enumerate(mol["els"]) if e not in H]


def graph(mol, idx):
    """RDKit-Molekül nur aus Elementen und Verknüpfung (Einfachbindungen, keine impliziten H)."""
    from rdkit import Chem
    pt, pos, rw = Chem.GetPeriodicTable(), {k: i for i, k in enumerate(idx)}, Chem.RWMol()
    for k in idx:
        a = Chem.Atom(pt.GetAtomicNumber(mol["els"][k]))
        a.SetNoImplicit(True)
        rw.AddAtom(a)
    for a, b in {tuple(sorted(b)) for b in mol["bonds"]}:
        if a in pos and b in pos:
            rw.AddBond(pos[a], pos[b], Chem.BondType.SINGLE)
    m = rw.GetMol()
    m.UpdatePropertyCache(strict=False)
    Chem.FastFindRings(m)
    return m


def fit(P, Q, mirror=False):
    """P auf Q: (RMSD, R, Schwerpunkt P, Schwerpunkt Q), Zeilen = Atome; R @ (p − cP) + cQ. mirror: bestes Spiegelbild (det = −1)."""
    cP, cQ = P.mean(axis=0), Q.mean(axis=0)
    U, _s, Vt = np.linalg.svd((P - cP).T @ (Q - cQ))
    d = (np.sign(np.linalg.det(U @ Vt)) or 1.0) * (-1.0 if mirror else 1.0)
    R = Vt.T @ np.diag([1.0, 1.0, d]) @ U.T
    return float(np.sqrt(np.mean(np.sum(((P - cP) @ R.T - (Q - cQ)) ** 2, axis=1)))), R, cP, cQ


def _rmsds(P, Q, maps, mirror):
    """RMSD aller Zuordnungen auf einmal: P (m×3) fest, Q[maps] (k×m×3)."""
    p = P - P.mean(axis=0)
    out = []
    for a in range(0, len(maps), 2000):
        q = Q[maps[a:a + 2000]]
        q = q - q.mean(axis=1, keepdims=True)
        C = np.einsum("mi,kmj->kij", p, q)
        s = np.linalg.svd(C, compute_uv=False)
        sign = np.sign(np.linalg.det(C))
        s[:, 2] *= np.where(sign == 0, 1.0, sign) * (-1.0 if mirror else 1.0)
        out.append((np.sum(p ** 2) + np.sum(q ** 2, axis=(1, 2)) - 2 * s.sum(axis=1)) / len(p))
    return np.sqrt(np.maximum(np.concatenate(out), 0.0))


def assign(cost):
    """Kleinste Kostensumme einer kleinen n×n-Matrix durch Probieren aller Reihenfolgen -> Spalte je Zeile."""
    n = len(cost)
    if n > 6:
        raise Refused("many")
    perms = np.array(list(itertools.permutations(range(n))))
    return perms[int(cost[np.arange(n), perms].sum(axis=1).argmin())]


def _terminal_maps(A, B, ga, gb, ha, hb, mirror):
    """Zu viele Zuordnungen (tert-Butyl, Isopropyl, CF3 …): Gerüst ohne endständige Atome vollständig zuordnen, die endständigen je
    Gerüstzuordnung nach Abstand. -> Zuordnungen (Zeilen) oder `Refused`, wenn auch das Gerüst zu viele hat."""
    from rdkit import Chem

    def split(g):
        core = [a.GetIdx() for a in g.GetAtoms() if a.GetDegree() > 1]
        ends = {c: {} for c in core}
        for a in g.GetAtoms():
            if a.GetDegree() == 1:
                c = a.GetNeighbors()[0].GetIdx()
                if c not in ends:
                    raise Refused("many")
                ends[c].setdefault(a.GetAtomicNum(), []).append(a.GetIdx())
        rw = Chem.RWMol()
        pos = {c: i for i, c in enumerate(core)}
        for c in core:                                        # Isotop = Kennung der endständigen Nachbarn
            a = Chem.Atom(g.GetAtomWithIdx(c).GetAtomicNum())
            a.SetNoImplicit(True)
            rw.AddAtom(a)
        for b in g.GetBonds():
            i, j = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
            if i in pos and j in pos:
                rw.AddBond(pos[i], pos[j], Chem.BondType.SINGLE)
        m = rw.GetMol()
        m.UpdatePropertyCache(strict=False)
        Chem.FastFindRings(m)
        return core, ends, m
    ca, ea, ma = split(ga)
    cb, eb, mb = split(gb)
    if len(ca) < 3:
        raise Refused("many")
    kind = {}
    for core, ends, m in ((ca, ea, ma), (cb, eb, mb)):
        for i, c in enumerate(core):
            sig = tuple(sorted((z, len(v)) for z, v in ends[c].items()))
            m.GetAtomWithIdx(i).SetIsotope(1 + kind.setdefault(sig, len(kind)))
    hits = mb.GetSubstructMatches(ma, uniquify=False, maxMatches=MAX_MATCHES)
    if len(hits) >= MAX_MATCHES:
        raise Refused("many")
    PA, PB, maps = np.asarray(A["xyz"], float)[ha], np.asarray(B["xyz"], float)[hb], set()
    for hit in hits:
        base = {c: cb[hit[i]] for i, c in enumerate(ca)}
        full, last = dict(base), None
        for _round in range(20):                              # Endatome nach Abstand, neu überlagern, bis es steht
            ks = list(full)
            _r, R, c0, c1 = fit(PB[[full[k] for k in ks]], PA[ks], mirror)
            moved = (PB - c0) @ R.T + c1
            full = dict(base)
            for c, groups in ea.items():
                for z, ends in groups.items():
                    other = eb[base[c]][z]
                    cost = np.sum((PA[ends][:, None] - moved[other][None]) ** 2, axis=2)
                    for i, j in enumerate(assign(cost)):
                        full[ends[i]] = other[j]
            now = tuple(full[k] for k in range(len(ha)))
            if now == last:
                break
            last = now
        maps.add(last)
    return np.array(sorted(maps), int)


def _common(ga, gb):
    """Größter gemeinsamer zusammenhängender Teil, nur wenn er eindeutig ist -> [(Atome in A, Atome in B)] aller gleichwertigen
    Zuordnungen. Eindeutig: genau ein größtes Muster, und jede Lage geht durch die Symmetrie des Moleküls in die erste über."""
    from rdkit import Chem
    from rdkit.Chem import rdFMCS
    p = rdFMCS.MCSParameters()
    p.AtomTyper, p.BondTyper = rdFMCS.AtomCompare.CompareElements, rdFMCS.BondCompare.CompareAny
    p.BondCompareParameters.RingMatchesRingOnly = True
    p.BondCompareParameters.CompleteRingsOnly = True
    p.Timeout, p.StoreAll, p.MaximizeBonds = 10, True, True
    res = rdFMCS.FindMCS([ga, gb], p)
    n, small = res.numAtoms, min(ga.GetNumAtoms(), gb.GetNumAtoms())
    if res.canceled:
        raise Refused("many")
    if n < max(MIN_ATOMS, MIN_SHARE * small):
        raise Refused("none", n=n)
    found = []
    smarts = list(res.degenerateSmartsQueryMolDict) or [res.smartsString]
    for s in smarts:
        q = Chem.MolFromSmarts(s)
        ma, mb = (m.GetSubstructMatches(q, uniquify=False, maxMatches=MAX_MATCHES) for m in (ga, gb))
        if not ma or not mb or max(len(ma), len(mb)) >= MAX_MATCHES:
            raise Refused("many")
        found.append((ma, mb))

    def one_orbit(g, sets):
        """Gehen alle Atommengen durch Symmetrie des Bindungsnetzes ineinander über?"""
        sets = {frozenset(s) for s in sets}
        if len(sets) < 2:
            return True
        autos = g.GetSubstructMatches(g, uniquify=False, maxMatches=MAX_MATCHES)
        if len(autos) >= MAX_MATCHES:
            raise Refused("many")
        first = next(iter(sets))
        return sets <= {frozenset(a[k] for k in first) for a in autos}
    for g, side in ((ga, 0), (gb, 1)):
        if not one_orbit(g, [h for f in found for h in f[side]]):
            raise Refused("ambiguous", n=n)
    pairs = set()
    for ma, mb in found:
        if len(ma) * len(mb) > MAX_MATCHES * 10:
            raise Refused("many")
        for a, b in itertools.product(ma, mb):
            o = np.argsort(a)
            pairs.add((tuple(a[i] for i in o), tuple(b[i] for i in o)))
    return sorted(pairs)


def superpose(A, B, with_h=False, mirror=False):
    """B auf A -> dict(pairs [(Atom in A, Atom in B)], rmsd, R, cA, cB (x → R @ (x − cB) + cA), heavy (zugeordnete Nicht-H-Atome), same
    (gleiches Netz), n_maps (Zuordnungen, die das Netz erlaubt), far (größter Abstand, Paar), other (RMSD des Spiegelbilds bzw. des
    Originals)). `Refused`, wenn nichts Eindeutiges herauskommt."""
    ha, hb = heavy(A), heavy(B)
    if min(len(ha), len(hb)) < MIN_ATOMS:
        raise Refused("small")
    ga, gb = graph(A, ha), graph(B, hb)
    PA, PB = np.asarray(A["xyz"], float), np.asarray(B["xyz"], float)
    same = len(ha) == len(hb) and ga.GetNumBonds() == gb.GetNumBonds()
    hits = gb.GetSubstructMatches(ga, uniquify=False, maxMatches=MAX_MATCHES) if same else ()
    same = bool(hits)
    best = {}
    if same:
        for mir in (False, True):
            maps = np.array(hits, int) if len(hits) < MAX_MATCHES else _terminal_maps(A, B, ga, gb, ha, hb, mir)
            r = _rmsds(PA[ha], PB[hb], maps, mir)
            best[mir] = float(r.min()), list(range(len(ha))), list(maps[int(r.argmin())]), len(maps)
    else:
        groups = {}
        for a, b in _common(ga, gb):
            groups.setdefault(a, []).append(b)
        for mir in (False, True):
            for a, bs in groups.items():
                r = _rmsds(PA[ha][list(a)], PB[hb], np.array(bs, int), mir)
                if mir not in best or r.min() < best[mir][0] - 1e-9:
                    best[mir] = float(r.min()), list(a), list(bs[int(r.argmin())]), sum(map(len, groups.values()))
    _r, a, b, n = best[mirror]
    pairs = [(ha[i], hb[j]) for i, j in zip(a, b)]
    heavies = list(pairs)
    if with_h:
        pairs += _hydrogens(A, B, PA, PB, pairs, mirror)
    ia, ib = map(list, zip(*pairs))
    rmsd, R, cB, cA = fit(PB[ib], PA[ia], mirror)
    d = np.linalg.norm((PB[ib] - cB) @ R.T + cA - PA[ia], axis=1)
    k = int(d.argmax())
    return dict(pairs=pairs, rmsd=rmsd, R=R, cA=cA, cB=cB, heavy=len(heavies), n_h=len(pairs) - len(heavies), same=same, n_maps=n, dist=d,
                far=(float(d[k]), pairs[k]), other=best[not mirror][0], heavy_rmsd=best[mirror][0], full=(len(ha), len(hb)))


def _hydrogens(A, B, PA, PB, pairs, mirror):
    """H-Atome der zugeordneten Atome, je Atom nach Abstand; verschieden viele H an einem Atom -> `Refused`."""

    def on(mol):
        out = {}
        for i, j in mol["bonds"]:
            for k, h in ((i, j), (j, i)):
                if mol["els"][h] in H and mol["els"][k] not in H:
                    out.setdefault(k, []).append(h)
        return out
    na, nb = on(A), on(B)
    odd = [i for i, j in pairs if len(na.get(i, ())) != len(nb.get(j, ()))]
    if odd:
        raise Refused("h", atoms=odd)
    if not any(na.get(i) for i, _j in pairs):
        raise Refused("h", atoms=[])
    got = list(pairs)
    for _round in range(20):
        ia, ib = map(list, zip(*got))
        _r, R, c0, c1 = fit(PB[ib], PA[ia], mirror)
        moved, new = (PB - c0) @ R.T + c1, list(pairs)
        for i, j in pairs:
            if na.get(i):
                cost = np.sum((PA[na[i]][:, None] - moved[nb[j]][None]) ** 2, axis=2)
                new += [(na[i][x], nb[j][y]) for x, y in enumerate(assign(cost))]
        if new == got:
            break
        got = new
    return got[len(pairs):]
