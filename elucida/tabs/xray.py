"""elucida/tabs/xray.py - Kristallstrukturen aus CIF: ORTEP-Abbildung, Bindungen/Winkel/Diederwinkel, SI-Tabellen.

CIF:   eigener Leser (CIF 1.1-Syntax: data_-Blöcke, loop_, Strings in '…'/"…", Textfelder ;…;), Zahlen bleiben
       zusätzlich als Text erhalten, damit Werte mit Standardabweichung exakt wie in der CIF erscheinen.
Modell: fraktionale -> kartesische Koordinaten (a entlang x, b in der xy-Ebene), U_ij -> U_kart = M·N·U·N·Mᵀ.
       Bindungen aus _geom_bond (mit Symmetriecode n_klm), sonst aus kovalenten Radien. Molekül über die Bindungen
       und die Symmetrieoperationen vervollständigen; erzeugte Atome tragen einen Zusatz (C1ⁱ) mit Fußnote.
ORTEP: Ellipsoid mit Wahrscheinlichkeit p: xᵀU⁻¹x = k², k² = χ²-Quantil (3 Freiheitsgrade); 50 % -> k = 1.5382.
       Projektion auf den Bildschirm = 2×2-Block von R·U·Rᵀ (exakter Umriss), dazu die drei Hauptachsen-Ellipsen
       (vordere Hälften) wie in Olex2.
esd:   Standardabweichungen nur aus der CIF (_geom_bond/_geom_angle/_geom_torsion), nie geschätzt.
"""
from __future__ import annotations

import functools
import itertools
import math
import re
import time
from pathlib import Path

import numpy as np

from elucida.core import gpuscene as SCENE
from elucida.core import orbitals as ORB
from elucida.core import pace as PACE
from elucida.core import progress
from elucida.formats.elements import (COV, element_of)  # noqa: E402,F401  (Leser in elucida/formats)
from elucida.formats.cif import (Block, parse_cif_text, read_cif, is_cif, _NUM, num)  # noqa: E402,F401  (Leser in elucida/formats)

# ---------------------------------------------------------------------------- CIF lesen


def structure_blocks(path) -> list[Block]:
    """Nur Blöcke mit Atomen (Olex2/SHELXL: ein Block je Struktur)."""
    return [b for b in read_cif(path) if b.column("_atom_site_fract_x")]


def esd_parts(s):
    """'1.392(3)' -> ('1.392', '3'); ohne esd -> ('1.392', None)."""
    m = _NUM.match(str(s).strip())
    if not m:
        return str(s), None
    return m.group(1), m.group(2)


def minus(s):
    """Echtes Minuszeichen statt Bindestrich (Tabellen, Diff.-Dichte)."""
    return re.sub(r"(^|[\s(/\[])-(?=[\d.])", "\\1\u2212", str(s))


# ---------------------------------------------------------------------------- Symmetrie
def parse_symop(s):
    """'-x+1/2, y+1/2, -z+1/2' -> (R 3×3 int, t 3)."""
    parts = [p.strip().lower().replace(" ", "") for p in str(s).split(",")]
    if len(parts) != 3:
        raise ValueError(f"Symmetrieoperation unlesbar: {s}")
    R = np.zeros((3, 3), int)
    t = np.zeros(3)
    for i, p in enumerate(parts):
        for term in re.findall(r"[+-]?[^+-]+", p):
            sign = -1 if term.startswith("-") else 1
            term = term.lstrip("+-")
            m = re.match(r"^(\d*\.?\d*(?:/\d+)?)\*?([xyz])$", term)
            if m:
                coef = m.group(1)
                c = float(eval_frac(coef)) if coef else 1.0
                R[i, "xyz".index(m.group(2))] += int(round(sign * c))
            else:
                t[i] += sign * eval_frac(term)
    return R, t


def eval_frac(s):
    if "/" in s:
        a, b = s.split("/")
        return float(a) / float(b)
    return float(s)


IDENT = (np.eye(3, dtype=int), np.zeros(3))


def tr_key(T):
    R, t = T
    return tuple(int(v) for v in R.ravel()) + tuple(round(float(v), 4) + 0.0 for v in t)


def compose(A, B):
    """(A∘B)(x) = A(B(x))."""
    return A[0] @ B[0], A[0] @ B[1] + A[1]


def inverse(A):
    Ri = np.rint(np.linalg.inv(A[0])).astype(int)
    return Ri, -Ri @ A[1]


def apply(T, frac):
    return T[0] @ frac + T[1]


def is_identity(T):
    return tr_key(T) == tr_key(IDENT)


def op_string(T):
    """(R, t) -> '1−x, 1−y, 1−z' (wie Fußnoten in SI-Tabellen)."""
    out = []
    for i in range(3):
        terms = []
        tv = float(T[1][i])
        if abs(tv) > 1e-6:
            fr = _frac_str(tv)
            terms.append(fr)
        for j, ax in enumerate("xyz"):
            c = int(T[0][i, j])
            if c:
                s = ("−" if c < 0 else ("+" if terms else "")) + (str(abs(c)) if abs(c) != 1 else "") + ax
                terms.append(s)
        out.append("".join(terms) or "0")
    return ", ".join(out)


def _frac_str(v):
    for den in (1, 2, 3, 4, 6, 8, 12):
        if abs(v * den - round(v * den)) < 1e-4:
            nume = int(round(v * den))
            s = str(abs(nume)) if den == 1 else f"{abs(nume)}/{den}"
            return ("−" if nume < 0 else "") + s
    return f"{v:g}".replace("-", "−")


def symcode(code, ops):
    """SHELXL-Code '3_665' -> Transformation (Operation 3, Translation +1,+1,0); '.' -> Identität. ops: Liste
    (Nummer = Zeile) oder dict Operations-ID -> Operation (_space_group_symop_id)."""
    if code in (None, ".", "?", ""):
        return IDENT
    m = re.match(r"^(\d+)(?:_(\d+))?$", str(code))
    if not m:
        raise ValueError(f"Symmetriecode unlesbar: {code}")
    n, tt = int(m.group(1)), m.group(2) or "555"            # '3' = Operation 3 ohne Translation
    if len(tt) % 3:
        raise ValueError(f"Symmetriecode unlesbar: {code}")
    k = len(tt) // 3                             # 555 = keine Translation; zweistellig (z. B. 1_105555) -> 55
    shift = np.array([int(tt[i * k:(i + 1) * k]) for i in range(3)], float) - (5 if k == 1 else 55)
    R, t = ops[str(n)] if isinstance(ops, dict) else ops[n - 1]
    return R, t + shift


ROMAN = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x", "xi", "xii", "xiii", "xiv", "xv", "xvi"]
SUP = str.maketrans("0123456789+−-=()nivx", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁿⁱᵛˣ")
SUB = str.maketrans("0123456789+−-=()", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎")


def roman(i):
    return ROMAN[i] if i < len(ROMAN) else str(i + 1)


# ---------------------------------------------------------------------------- Elemente
# Olex2-ähnliche Standardfarben (Beispielbilder), sonst Jmol/CPK
OLEX2_COLORS = {"C": "#8C8C8C", "H": "#FFFFFF", "N": "#1F3FE0", "O": "#E01010", "F": "#C8E632", "Cl": "#3CD23C",
                "S": "#E6A03C", "B": "#FFB5B5", "Br": "#A62929", "P": "#FF8000", "I": "#940094", "Si": "#F0C8A0"}
METAL_COLOR = "#0A7D8C"
JMOL = {"He": "#D9FFFF", "Li": "#CC80FF", "Be": "#C2FF00", "Ne": "#B3E3F5", "Na": "#AB5CF2", "Mg": "#8AFF00",
        "Al": "#BFA6A6", "Ar": "#80D1E3", "K": "#8F40D4", "Ca": "#3DFF00", "Se": "#FFA100", "Kr": "#5CB8D1",
        "Rb": "#702EB0", "Sr": "#00FF00", "Te": "#D47A00", "Xe": "#429EB0", "Cs": "#57178F", "Ba": "#00C900",
        "As": "#BD80E3", "Ge": "#668F8F", "Sb": "#9E63B5", "Ga": "#C28F8F", "In": "#A67573", "Sn": "#668080",
        "Tl": "#A6544D", "Pb": "#575961", "Bi": "#9E4FB5", "D": "#FFFFC0"}
METALS = set("Sc Ti V Cr Mn Fe Co Ni Cu Zn Y Zr Nb Mo Tc Ru Rh Pd Ag Cd Hf Ta W Re Os Ir Pt Au Hg "
             "La Ce Pr Nd Sm Eu Gd Tb Dy Ho Er Tm Yb Lu U Th".split())
BOND_TOL = 0.45


# Kugel-Stab wie im ORCA-Handbuch (Avogadro/Jmol-Farben, gesättigt): nur für den Stil „depth“
ORCA_COLORS = {"C": "#909090", "H": "#FFFFFF", "N": "#3050F8", "O": "#FF0D0D", "F": "#90E050", "Cl": "#1FF01F",
               "Br": "#A62929", "I": "#940094", "S": "#FFFF30", "P": "#FF8000", "Si": "#F0C8A0", "B": "#FFB5B5"}


def default_color(el, style=None):
    if style == "iboview":
        return ORB.ibo_color(el)
    if style == "depth" and el in ORCA_COLORS:
        return ORCA_COLORS[el]
    if el in OLEX2_COLORS:
        return OLEX2_COLORS[el]
    if el in METALS:
        return METAL_COLOR
    return JMOL.get(el, "#FF1493")


# ---------------------------------------------------------------------------- Zelle / ADP
def cell_of(b: Block):
    vals = [b.num(f"_cell_length_{x}") for x in "abc"] + [b.num(f"_cell_angle_{x}") for x in ("alpha", "beta", "gamma")]
    if any(v is None for v in vals):
        raise ValueError("Zellparameter fehlen")
    return vals


def ortho_matrix(a, b, c, al, be, ga):
    """Fraktional -> kartesisch (Å), a entlang x, b in der xy-Ebene."""
    ca, cb, cg = (math.cos(math.radians(v)) for v in (al, be, ga))
    sg = math.sin(math.radians(ga))
    v = a * b * c * math.sqrt(max(1e-12, 1 - ca * ca - cb * cb - cg * cg + 2 * ca * cb * cg))
    return np.array([[a, b * cg, c * cb],
                     [0, b * sg, c * (ca - cb * cg) / sg],
                     [0, 0, v / (a * b * sg)]])


def u_cart(M, U):
    """U_ij (CIF, bezogen auf a*, b*, c*) -> kartesische U-Matrix."""
    Minv = np.linalg.inv(M)
    nstar = np.diag(np.linalg.norm(Minv, axis=1))   # Zeilen von M⁻¹ = reziproke Vektoren -> |a*|, |b*|, |c*|
    A = M @ nstar
    return A @ U @ A.T


def chi2_scale(p):
    """k mit P(χ²₃ ≤ k²) = p (Ellipsoid mit Aufenthaltswahrscheinlichkeit p); 0.5 -> 1.5382."""
    p = min(max(float(p), 0.01), 0.999)

    def cdf(k):        # χ²-Verteilung mit 3 Freiheitsgraden, x = k²
        return math.erf(k / math.sqrt(2)) - math.sqrt(2 / math.pi) * k * math.exp(-k * k / 2)
    lo, hi = 0.0, 10.0
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cdf(mid) < p else (lo, mid)
    return (lo + hi) / 2


# ---------------------------------------------------------------------------- Struktur
class Structure:
    """Asymmetrische Einheit, Symmetrie, Bindungen (ASU-bezogen) und geom-Tabellen eines Blocks."""

    def __init__(self, block: Block):
        self.block = block
        self.name = block.name
        self.cell = cell_of(block)
        self.M = ortho_matrix(*self.cell)
        bad = [next(iter(lp)) for lp in block.loops if next(iter(lp)) in block.incomplete
               and next(iter(lp)).startswith(("_atom_site", "_geom_", "_space_group_symop", "_symmetry_equiv"))]
        if bad:                                      # sonst fehlte das letzte Atom/der letzte Wert still
            raise ValueError(T("xr_cif_truncated", tag=bad[0]))
        ops = block.column("_space_group_symop_operation_xyz", "_symmetry_equiv_pos_as_xyz")
        sg = re.sub(r"\s", "", block.get("_space_group_name_h-m_alt", "_symmetry_space_group_name_h-m") or "P1")
        self.no_symops = not ops and sg.upper() != "P1"   # Hinweis: als P1 gezeigt, Molekül evtl. unvollständig
        ops = ops or ["x, y, z"]
        self.ops = [parse_symop(o) for o in ops]
        ids = block.column("_space_group_symop_id", "_symmetry_equiv_pos_site_id")
        self.op_ids = (dict(zip([str(int(float(x))) if num(x) is not None else x for x in ids], self.ops))
                       if ids and len(ids) == len(self.ops) else self.ops)      # Codes beziehen sich auf die ID
        self.atoms = []
        aniso = {}
        for r in block.rows("_atom_site_aniso_label"):
            try:
                u = [num(r.get(f"_atom_site_aniso_u_{k}")) for k in ("11", "22", "33", "23", "13", "12")]
                if None in u:
                    bb = [num(r.get(f"_atom_site_aniso_b_{k}")) for k in ("11", "22", "33", "23", "13", "12")]
                    if None in bb:
                        continue
                    u = [v / (8 * math.pi ** 2) for v in bb]
                u11, u22, u33, u23, u13, u12 = u
                aniso[r["_atom_site_aniso_label"]] = np.array([[u11, u12, u13], [u12, u22, u23], [u13, u23, u33]])
            except (KeyError, TypeError):
                continue
        for r in block.rows("_atom_site_label"):
            lab = r["_atom_site_label"]
            xyz = [num(r.get(f"_atom_site_fract_{k}")) for k in "xyz"]
            if None in xyz:
                continue
            el = element_of(r.get("_atom_site_type_symbol"), lab)
            uiso = num(r.get("_atom_site_u_iso_or_equiv"))
            if uiso is None and num(r.get("_atom_site_b_iso_or_equiv")) is not None:
                uiso = num(r.get("_atom_site_b_iso_or_equiv")) / (8 * math.pi ** 2)
            part = r.get("_atom_site_disorder_group")
            try:
                part = int(part) if part not in (None, ".", "?") else 0
            except ValueError:
                part = 0
            occ = num(r.get("_atom_site_occupancy"))
            U = aniso.get(lab)
            # uiso: Ersatz 0.02 nur fürs Zeichnen (Kugel); u_iso_cif = Wert der CIF oder None (PXRD rechnet damit)
            self.atoms.append(dict(label=lab, el=el, frac=np.array(xyz, float), uiso=uiso or 0.02, u_iso_cif=uiso,
                                   U=u_cart(self.M, U) if U is not None else None,
                                   occ=1.0 if occ is None else occ, part=part,
                                   assembly=r.get("_atom_site_disorder_assembly") or "",
                                   calc=(r.get("_atom_site_calc_flag") or "").lower()))
        self.by_label = {a["label"]: i for i, a in enumerate(self.atoms)}
        self.geom_bond = self._geom("_geom_bond_atom_site_label_1", 2, "_geom_bond_distance", "_geom_bond")
        self.geom_angle = self._geom("_geom_angle_atom_site_label_1", 3, "_geom_angle", "_geom_angle")
        self.geom_torsion = self._geom("_geom_torsion_atom_site_label_1", 4, "_geom_torsion", "_geom_torsion")

    def _geom(self, first, n, value_tag, prefix):
        out = []
        for r in self.block.rows(first):
            labs = [r.get(f"{prefix}_atom_site_label_{k + 1}") for k in range(n)]
            val = r.get(value_tag)
            if None in labs or val in (None, "?", "."):
                continue
            codes = [r.get(f"{prefix}_site_symmetry_{k + 1}") for k in range(n)]
            if n == 3 and not codes[1]:
                codes[1] = "."
            try:
                trs = [symcode(c, self.op_ids) for c in codes]
            except (ValueError, IndexError, KeyError):
                continue
            out.append(dict(labels=labs, trs=trs, value=val))
        return out

    def cart(self, frac):
        return self.M @ frac

    # -- Fehlordnung --------------------------------------------------------------------
    def visible_asu(self, mode="main"):
        """Indizes der gezeigten ASU-Atome: 'main' = PART 0 + je Gruppe der Teil mit der größten Besetzung."""
        if mode == "all":
            return list(range(len(self.atoms)))
        if mode == "minor":
            main = set(self.visible_asu("main"))
            return [i for i, a in enumerate(self.atoms) if a["part"] == 0 or i not in main]
        site = self.disorder_sites()
        groups = {}
        for i, a in enumerate(self.atoms):
            if a["part"]:
                groups.setdefault(site[i], {}).setdefault(abs(a["part"]), []).append(a["occ"])
        keep = {}
        for st, parts in groups.items():
            keep[st] = max(sorted(parts), key=lambda p: (np.mean(parts[p]) - 1e-9 * p))
        return [i for i, a in enumerate(self.atoms) if not a["part"] or keep.get(site[i]) == abs(a["part"])]

    def disorder_sites(self):
        """Atomindex (PART ≠ 0) -> Fehlordnungsstelle: die disorder_assembly; ohne Angabe ('.', Olex2) eigene Stelle
        für jede räumlich getrennte, vollständige Gruppe (Atome mit Abstand < Summe der Kovalenzradien + BOND_TOL,
        alle PARTs, mit Symmetrie; ≥ 2 PARTs mit Besetzung Σ ≈ 1), sonst würden unabhängige PART 1/2 aller Stellen
        gemeinsam gewertet. Unvollständige Gruppen (z. B. Cl auf zwei Ringpositionen, 3 Å auseinander) bleiben
        zusammen."""
        if getattr(self, "_sites", None) is not None:
            return self._sites
        idx = [i for i, a in enumerate(self.atoms) if a["part"]]
        loose = [i for i in idx if self.atoms[i]["assembly"] in ("", ".", "?")]
        parent = {i: i for i in loose}

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        if loose:
            F = np.array([self.atoms[i]["frac"] for i in loose])
            rad = np.array([COV.get(self.atoms[i]["el"], 1.5) for i in loose])
            cut = rad[:, None] + rad[None, :] + BOND_TOL
            for R, t in self.ops:
                D = ((R @ F.T).T + t)[None, :, :] - F[:, None, :]
                D -= np.rint(D)                                  # nächstes Bild in der Zelle
                d = np.linalg.norm(D @ self.M.T, axis=2)
                for a, b in np.argwhere(d < cut):
                    parent[find(loose[a])] = find(loose[b])
        groups = {}
        for i in loose:
            groups.setdefault(find(i), {}).setdefault(abs(self.atoms[i]["part"]), []).append(self.atoms[i]["occ"])
        complete = {r for r, g in groups.items()
                    if len(g) >= 2 and abs(sum(float(np.mean(o)) for o in g.values()) - 1) < 0.02}
        self._sites = {i: ("site", find(i)) if i in parent and find(i) in complete
                       else ("asm", self.atoms[i]["assembly"]) for i in idx}
        return self._sites

    def parts(self):
        return sorted({a["part"] for a in self.atoms if a["part"]})

    # -- Bindungen in ASU-Form: (i, j, T) = Atom i (Identität) gebunden an T(Atom j) ----------
    def asu_bonds(self, visible):
        vis = set(visible)
        out = []
        if self.geom_bond:
            have_h = set()
            for g in self.geom_bond:
                i, j = (self.by_label.get(x) for x in g["labels"])
                if i is None or j is None or i not in vis or j not in vis:
                    continue
                if not self._part_ok(i, j):
                    continue
                Ti = g["trs"][0]
                T = compose(inverse(Ti), g["trs"][1])
                out.append((i, j, T))
                for k in (i, j):
                    if self.atoms[k]["el"] in ("H", "D"):
                        have_h.add(k)
            # H ohne Eintrag in _geom_bond (BOND $H fehlte): an das nächste Nicht-H-Atom hängen
            missing = [k for k in vis if self.atoms[k]["el"] in ("H", "D") and k not in have_h]
            if missing:
                cov = self._covalent(vis)
                out += [b for b in cov if (b[0] in missing) != (b[1] in missing)
                        and ({self.atoms[b[0]]["el"], self.atoms[b[1]]["el"]} - {"H", "D"})]
        else:
            out = self._covalent(vis)
        full = []
        for i, j, T in out:                          # beide Richtungen
            full.append((i, j, T))
            full.append((j, i, inverse(T)))
        return full

    def _part_ok(self, i, j):
        a, b = self.atoms[i], self.atoms[j]
        return not (a["part"] and b["part"] and a["part"] != b["part"] and a["assembly"] == b["assembly"])

    def _covalent(self, vis):
        idx = sorted(vis)
        if not idx:
            return []
        F = np.array([self.atoms[i]["frac"] for i in idx])
        rad = np.array([COV.get(self.atoms[i]["el"], 1.5) for i in idx])
        isH = np.array([self.atoms[i]["el"] in ("H", "D") for i in idx])
        cut = rad[:, None] + rad[None, :] + BOND_TOL
        offs = np.array([(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)], float)
        out, seen = [], set()
        for op in self.ops:
            img = (op[0] @ F.T).T + op[1]                       # Bilder aller Atome j
            D = img[None, :, :] - F[:, None, :]                 # (i, j, 3)
            base = -np.rint(D)
            for o in offs:
                Dc = (D + base + o) @ self.M.T
                d = np.linalg.norm(Dc, axis=2)
                hit = np.argwhere((d > 0.4) & (d < cut) & ~(isH[:, None] & isH[None, :]))
                for a, b in hit:
                    i, j = idx[a], idx[b]
                    if not self._part_ok(i, j):
                        continue
                    T = (op[0], op[1] + base[a, b] + o)
                    key = (i, j, tr_key(T))
                    rkey = (j, i, tr_key(inverse(T)))
                    if key in seen or rkey in seen:
                        continue
                    if i == j and is_identity(T):
                        continue
                    seen.add(key)
                    out.append((i, j, T))
        return out


class Molecule:
    """Vervollständigtes Modell: gezeigte Atome (mit Transformation zur ASU), Bindungen, Fragmente."""

    def __init__(self, S: Structure, disorder="main", max_factor=8):
        self.S = S
        vis = S.visible_asu(disorder)
        nbrs = {}
        for i, j, Tr in S.asu_bonds(vis):
            nbrs.setdefault(i, []).append((j, Tr))
        self.atoms, self.bonds = [], set()
        index, by_label = {}, {}
        self.truncated = False
        limit = max_factor * max(1, len(vis)) + 50

        def place(i, T):
            frac = apply(T, S.atoms[i]["frac"])
            key = (i,) + tuple(np.round(frac, 3) + 0.0)
            if key in index:
                return index[key], False
            R = T[0]
            a = S.atoms[i]
            U = None
            if a["U"] is not None:                   # U_kart dreht mit dem kartesischen Teil der Operation
                Rc = S.M @ R @ np.linalg.inv(S.M)
                U = Rc @ a["U"] @ Rc.T
            generated = not (np.array_equal(R, np.eye(3, dtype=int)) and i not in by_label)
            k = len(self.atoms)
            self.atoms.append(dict(asu=i, label=a["label"], el=a["el"], T=T, frac=frac, xyz=S.cart(frac), U=U,
                                   uiso=a["uiso"], part=a["part"], generated=generated and not is_identity(T)))
            index[key] = k
            by_label.setdefault(i, []).append(k)
            return k, True

        for start in vis:
            if start in by_label:
                continue
            k0, _ = place(start, IDENT)
            queue = [k0]
            while queue:
                k = queue.pop(0)
                at = self.atoms[k]
                for j, Trel in nbrs.get(at["asu"], []):
                    if len(self.atoms) >= limit:
                        self.truncated = True
                        break
                    kj, new = place(j, compose(at["T"], Trel))
                    if kj != k:
                        self.bonds.add((min(k, kj), max(k, kj)))
                    if new:
                        queue.append(kj)
        # Symmetriezusätze: je unterschiedlicher Operation eine römische Ziffer
        self.ops = {}
        for at in self.atoms:
            if at["generated"]:
                key = op_string(at["T"])
                if key not in self.ops:
                    self.ops[key] = roman(len(self.ops))
                at["sym"] = self.ops[key]
                at["opkey"] = key
            else:
                at["sym"], at["opkey"] = "", ""
            at["key"] = at["label"] + ("|" + at["opkey"] if at["opkey"] else "")
        self.bonds = sorted(self.bonds)
        self._fragments()

    def _fragments(self):
        n = len(self.atoms)
        parent = list(range(n))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        for a, b in self.bonds:
            parent[find(a)] = find(b)
        comps = {}
        for k in range(n):
            comps.setdefault(find(k), []).append(k)
        info = {}
        for root, c in comps.items():
            els = [self.atoms[k]["el"] for k in c]
            info[root] = (frag_kind(hill(els), hill([e for e in els if e not in ("H", "D")])), els)
        # Hauptmolekül = größtes Fragment, das kein bekanntes Lösungsmittel/Gegenion ist (z. B. BArF⁻ > Kation)
        frags = sorted(comps.items(), key=lambda rc: (info[rc[0]][0][0] is not None,
                                                      -sum(e not in ("H", "D") for e in info[rc[0]][1]), min(rc[1])))
        self.fragments = []
        main_heavy = None
        for fi, (root, c) in enumerate(frags):
            for k in c:
                self.atoms[k]["frag"] = fi
            (kind, name), els = info[root]
            heavy = hill([e for e in els if e not in ("H", "D")])
            if fi == 0:
                kind, main_heavy = "main", heavy
            elif heavy == main_heavy:                    # Z′ > 1 hat Vorrang vor Lösungsmittel/Ion (nie ausblenden)
                kind, name = "molecule", ""
            elif kind is None:
                kind = "other"
            self.fragments.append(dict(atoms=c, formula=hill(els), kind=kind, name=name))
        self._nbrs = None

    def neighbors(self):
        if self._nbrs is None:
            self._nbrs = {k: [] for k in range(len(self.atoms))}
            for a, b in self.bonds:
                self._nbrs[a].append(b)
                self._nbrs[b].append(a)
        return self._nbrs

    def substituent(self, a, b):
        """Atome hinter der Bindung a–b (die kleinere Seite, nach Nicht-H-Atomen). Liegt a–b in einem Ring: das
        Ringsystem hinter a (siehe beyond) oder None."""
        nb = self.neighbors()

        def side(start, block):
            seen, todo = {start}, [start]
            while todo:
                x = todo.pop()
                for y in nb[x]:
                    if y not in seen and not (x == start and y == block):
                        seen.add(y)
                        todo.append(y)
            return seen
        heavy = lambda c: sum(self.atoms[k]["el"] not in ("H", "D") for k in c)  # noqa: E731
        sb = side(b, a)
        if a not in sb:
            sa = side(a, b)
            return sb if heavy(sb) <= heavy(sa) else sa
        return self.beyond(a, b)

    def beyond(self, a, b):
        """Ringsystem hinter dem Verknüpfungsatom a (z. B. Spiro-C): alles, was von b aus ohne a erreichbar ist,
        sofern es höchstens die Hälfte des Fragments ist; sonst None."""
        nb = self.neighbors()
        seen, todo = {b}, [b]
        while todo:
            x = todo.pop()
            for y in nb[x]:
                if y != a and y not in seen:
                    seen.add(y)
                    todo.append(y)
        frag = [k for k, at in enumerate(self.atoms) if at.get("frag") == self.atoms[a].get("frag")]
        heavy = lambda c: sum(self.atoms[k]["el"] not in ("H", "D") for k in c)  # noqa: E731
        return seen if heavy(seen) <= (heavy(frag) - 1) / 2 else None

    def find_key(self, key):
        for k, a in enumerate(self.atoms):
            if a["key"] == key:
                return k
        return None

# Bekannte Lösungsmittel und Gegenionen (Hill-Formel mit H; ohne H zusätzlich über die Schweratome, weil H in
# fehlgeordneten Lösungsmitteln oft nicht verfeinert sind). Name "" = mehrdeutig (dann Formel in der Bildunterschrift).
SOLVENTS = {"C4H8O": "THF", "C4H10O": "Et₂O", "CH2Cl2": "CH₂Cl₂", "CHCl3": "CHCl₃", "CCl4": "CCl₄", "C7H8": "toluene",
            "C6H6": "benzene", "C6H14": "n-hexane", "C5H12": "n-pentane", "C7H16": "n-heptane", "C6H12": "cyclohexane",
            "C2H3N": "MeCN", "H2O": "water", "CH4O": "MeOH", "C2H6O": "EtOH", "C3H8O": "iPrOH", "C3H6O": "acetone",
            "C2H6OS": "DMSO", "C3H7NO": "DMF", "C4H8O2": "", "C4H10O2": "DME", "C2H4Cl2": "1,2-dichloroethane",
            "C6H5F": "fluorobenzene", "C6H4F2": "difluorobenzene", "C6H5Cl": "chlorobenzene",
            "C6H4Cl2": "dichlorobenzene", "C5H5N": "pyridine", "C8H10": "xylene", "C5H10O": "2-MeTHF",
            "C5H12O": "MTBE", "C3H4O3": "", "CS2": "CS₂"}
IONS = {"CF3O3S": "OTf⁻", "BF4": "BF₄⁻", "F6P": "PF₆⁻", "F6Sb": "SbF₆⁻", "AsF6": "AsF₆⁻", "ClO4": "ClO₄⁻",
        "NO3": "NO₃⁻", "C2F6NO4S2": "NTf₂⁻", "C32H12BF24": "BArF₂₄⁻", "C24BF20": "[B(C₆F₅)₄]⁻",
        "C24H20B": "BPh₄⁻", "C16AlF36O4": "[Al(OC(CF₃)₃)₄]⁻", "AlCl4": "AlCl₄⁻", "Cl4Ga": "GaCl₄⁻",
        "Cl4Fe": "FeCl₄⁻", "Cl6Sb": "SbCl₆⁻", "I3": "I₃⁻", "Cl": "Cl⁻", "Br": "Br⁻", "I": "I⁻", "F": "F⁻"}


def _heavy_map(d):
    out = {}
    for f, name in d.items():
        hv = re.sub(r"H\d*(?![a-z])", "", f)
        out.setdefault(hv, set()).add(name)
    return out


SOLVENTS_HEAVY, IONS_HEAVY = _heavy_map(SOLVENTS), _heavy_map(IONS)


def frag_kind(formula, heavy):
    """-> (Art 'solvent'|'ion'|None, Name) für ein abgetrenntes Fragment (Hill-Formeln mit und ohne H)."""
    for kind, full, hv in (("solvent", SOLVENTS, SOLVENTS_HEAVY), ("ion", IONS, IONS_HEAVY)):
        if formula in full:
            return kind, full[formula]
        if heavy in hv and heavy:
            names = hv[heavy]
            return kind, next(iter(names)) if len(names) == 1 else ""
    return None, ""


def disorder_occupancy(S):
    """'95% (A) and 5% (B)' für eine Fehlordnung mit zwei Teilen (Buchstaben aus den Atomlabels, sonst PART-Nummer);
    None ohne oder bei mehreren Fehlordnungen."""
    parts, by_site = {}, {}
    site = S.disorder_sites()
    for i, a in enumerate(S.atoms):
        if a["part"]:
            parts.setdefault(abs(a["part"]), []).append(a)
            by_site.setdefault(site[i], {}).setdefault(abs(a["part"]), []).append(a["occ"])
    if len(parts) != 2 or len({a["assembly"] for v in parts.values() for a in v}) > 1:
        return None
    occs = {tuple(sorted((p_, round(float(np.mean(o)), 3)) for p_, o in d.items())) for d in by_site.values()}
    if len(occs) > 1:                                # mehrere Stellen mit verschiedener Besetzung
        return None
    bits = []
    means = {p_: float(np.mean([a["occ"] for a in ats])) for p_, ats in parts.items()}
    first = round(100 * means[min(means)])
    for p_, ats in sorted(parts.items()):
        occ = round(100 * means[p_])
        if p_ != min(means) and abs(sum(means.values()) - 1) < 1e-3:
            occ = 100 - first                        # Summe 100 % (0.545/0.455 sonst 55 % und 46 %)
        tags = {re.sub(r"^[A-Z][a-z]?\d+", "", a["label"]) for a in ats}
        tag = next(iter(tags)) if len(tags) == 1 and next(iter(tags)) else f"PART {p_}"
        bits.append(f"{occ}% ({tag})")
    return " and ".join(bits)


def hill(els):
    cnt = {}
    for e in els:
        cnt[e] = cnt.get(e, 0) + 1
    keys = [k for k in ("C", "H") if k in cnt] + sorted(k for k in cnt if k not in ("C", "H"))
    if "C" not in cnt:
        keys = sorted(cnt)
    return "".join(f"{k}{cnt[k] if cnt[k] > 1 else ''}" for k in keys)


# ---------------------------------------------------------------------------- Geometrie
def distance(p):
    return float(np.linalg.norm(p[1] - p[0]))


def angle(p):
    u, v = p[0] - p[1], p[2] - p[1]
    return float(math.degrees(math.atan2(np.linalg.norm(np.cross(u, v)), np.dot(u, v))))


def torsion(p):
    """IUPAC-Vorzeichen (wie SHELXL): Blick entlang B->C, A nach D im Uhrzeigersinn = positiv."""
    b1, b2, b3 = p[1] - p[0], p[2] - p[1], p[3] - p[2]
    x = np.dot(np.cross(b1, b2), np.cross(b2, b3))
    y = np.linalg.norm(b2) * np.dot(b1, np.cross(b2, b3))
    return float(math.degrees(math.atan2(y, x)))


def geom_op(S: Structure, g, ats):
    """Symmetrieoperation G, die die Atome des _geom-Eintrags g (Label + Code S_k) auf die gewählten Atome bringt
    -> (R, t) oder None. Zuerst exakt über die Transformationen (T_k = G∘S_k), sonst über die Lagen (G(S_k(x_k)) =
    Lage des k-ten Atoms, Toleranz 2e-4 wie auf 4 Stellen gerundete spezielle Lagen), damit auch Atome auf speziellen
    Lagen (mehrere T für dieselbe Lage) passen; eng, damit fast symmetrische Sätze nicht als gleich gelten."""
    idx = [S.by_label.get(lab) for lab in g["labels"]]
    if None in idx:
        return None
    G = compose(ats[0]["T"], inverse(g["trs"][0]))
    if all(tr_key(compose(G, s)) == tr_key(a["T"]) for s, a in zip(g["trs"], ats)):
        return G
    src = [apply(s, S.atoms[i]["frac"]) for s, i in zip(g["trs"], idx)]
    for R, t in S.ops:
        d = ats[0]["frac"] - (R @ src[0] + t)
        shift = np.rint(d)
        if np.abs(d - shift).max() > 2e-4:
            continue
        G = (R, t + shift)
        if all(np.abs(apply(G, p) - a["frac"]).max() < 2e-4 for p, a in zip(src, ats)):
            return G
    return None


def _negated(txt):
    """Torsionstext mit umgekehrtem Vorzeichen ('90.0(2)' -> '-90.0(2)'); 0 und 180 bleiben."""
    s = str(txt).strip()
    v = num(s)
    if v is None or abs(v) in (0.0, 180.0):
        return s
    return s[1:] if s.startswith("-") else "-" + s.lstrip("+")


def match_geom(S: Structure, rows, atoms):
    """Eintrag aus _geom_* zu gewählten Atomen (Label + Transformation T): gesucht ist eine Operation G, die die
    Atome des Eintrags auf die gewählten bringt, auch in umgekehrter Reihenfolge. -> Textwert aus der CIF oder None.
    Torsionen: uneigentliche G (Inversion, Spiegelung) kehren das Vorzeichen um."""
    labs = [a["label"] for a in atoms]
    for g in rows:
        for order in (labs, labs[::-1]):
            if g["labels"] != order:
                continue
            G = geom_op(S, g, atoms if order is labs else atoms[::-1])
            if G is not None:
                if len(atoms) == 4 and np.linalg.det(G[0]) < 0:
                    return _negated(g["value"])
                return g["value"]
    return None


def cif_order(mol: Molecule, keys):
    """Atomreihenfolge wie in der _geom-Tabelle der CIF (z. B. C4–C5 statt angeklickt C5–C4); sonst unverändert."""
    idx = [mol.find_key(k) for k in keys]
    if None in idx or len(idx) not in (2, 3, 4):
        return list(keys)
    ats = [mol.atoms[k] for k in idx]
    rows = {2: mol.S.geom_bond, 3: mol.S.geom_angle, 4: mol.S.geom_torsion}[len(idx)]
    labs = [a["label"] for a in ats]
    if labs == labs[::-1]:
        return list(keys)
    for g in rows:
        if g["labels"] == labs:
            return list(keys)
        if g["labels"] == labs[::-1] and geom_op(mol.S, g, ats[::-1]) is not None:
            return list(keys)[::-1]
    return list(keys)


def measure(mol: Molecule, keys):
    """2/3/4 Atome -> dict(kind, value (float), text, esd (bool), source ('cif'|'calc'))."""
    idx = [mol.find_key(k) for k in keys]
    if None in idx or len(idx) not in (2, 3, 4) or len(set(idx)) != len(idx):
        return None
    ats = [mol.atoms[k] for k in idx]
    pts = [a["xyz"] for a in ats]
    kind = {2: "bond", 3: "angle", 4: "torsion"}[len(idx)]
    val = {2: distance, 3: angle, 4: torsion}[len(idx)](pts)
    txt = None
    if mol.S is not None:                            # CIF: Wert mit esd aus den geom-Tabellen; xyz: nur rechnen
        rows = {2: mol.S.geom_bond, 3: mol.S.geom_angle, 4: mol.S.geom_torsion}[len(idx)]
        txt = match_geom(mol.S, rows, ats)
    if txt is not None:
        return dict(kind=kind, value=val, text=txt, esd=esd_parts(txt)[1] is not None, source="cif")
    dec = 3 if kind == "bond" else 1
    txt = f"{val:.{dec}f}"
    if float(txt) == 0:
        txt = txt.lstrip("-")                        # kein „−0.0“
    return dict(kind=kind, value=val, text=txt, esd=False, source="calc")


def atom_name(a):
    return a["label"] + (a["sym"].translate(SUP) if a.get("sym") else "")


def param_name(mol, keys, sep="–"):
    names = []
    for k in keys:
        i = mol.find_key(k)
        names.append(atom_name(mol.atoms[i]) if i is not None else k.split("|")[0])
    return sep.join(names)


def param_label(keys):
    """Zeilenname unabhängig vom Modell (für die Tabelle über mehrere Verbindungen): 'C1–C2ⁱ'."""
    out = []
    for k in keys:
        lab, _, op = k.partition("|")
        out.append(lab)
    return "–".join(out)


# ---------------------------------------------------------------------------- Vergleich mit einer Rechnung (Stufe 3)
CALC_DEC = {"bond": 3, "angle": 1, "torsion": 1}   # feste Stellen der Rechenwerte (ohne s.u.): Å bzw. °
CALC_SAME_GEOM = 0.01   # Å: darunter ist die „Rechnung“ praktisch die Kristallgeometrie (Einzelpunkt darauf)
CALC_TOL = 0.05              # Å: andere Zuordnung so gut wie die beste (wie DFT.AMBIG_TOL) -> gleichwertig
CALC_SAME = {"bond": 5e-4, "angle": 0.05, "torsion": 0.05}   # gleichwertige Zuordnungen: Werte gelten als gleich
CALC_ALTS = 24               # so viele gleichwertige Zuordnungen werden gespeichert (tBu, Phenyl … vervielfachen sie)


def read_calc_geometry(path):
    """xyz (letztes Bild) oder ORCA-/Gaussian-Ausgabe (letzte Geometrie, Leser des DFT-Tabs) ->
    dict(els, xyz, calc = ausgewertete Rechnung oder None). Geisteratome (Bq/X einer NICS- oder ACID-Rechnung, bis zu
    Tausende) gehören nicht zum Molekül und fallen weg; die echten Atome behalten ihre Reihenfolge."""
    from elucida.formats.calc import read_calc
    from elucida.formats.elements import ELEMENTS
    from elucida.tabs import dft as DFT
    c = None
    if Path(path).suffix.lower() == ".xyz":
        from elucida.formats.calc import read_xyz
        fr = read_xyz(path)[-1]
    else:
        c = read_calc(path)
        if not c.get("normal", True):                      # abgeschnitten/abgebrochen: Teilgeometrie nie vergleichen
            raise ValueError(T("r2a_calc_abnormal"))
        fr = DFT.calc_frame(c, "", Path(path).with_suffix(".xyz"))[0]
    real = [i for i, e in enumerate(fr["els"]) if e in ELEMENTS or e in DFT.H_ELS]
    xyz = np.asarray(fr["xyz"], float)
    return dict(els=[fr["els"][i] for i in real], xyz=xyz[real], calc=c)


def calc_level(c):
    """Methode wie im DFT-Tab (Energieprofil): „B3LYP-D3/def2-SVP(SMD:THF)“; '' ohne Rechnung (reine xyz)."""
    from elucida.tabs import dft_pages as PAGES
    return PAGES.level_of_theory(c) if c else ""


def calc_geometry_note(c, level):
    """Satz für Tabellen und SI: worauf sich die Rechenwerte beziehen, nur mit dem, was die Rechnung selbst angibt."""
    if c is None:
        return "Calculated values (calc.) refer to the supplied calculated geometry; the level of theory is not stated."
    s = c.get("solvation") or {}
    env = ("solvated (" + s["model"] + (", " + s["solvent"] if s.get("solvent") else "") + ")") if s else "gas-phase"
    geo = "optimized " if c.get("opt_converged") else ""
    return f"Calculated values refer to the {geo}{env} geometry" + (f" at the {level} level of theory." if level else ".")


def _nbrs(n, bonds):
    nb = {k: [] for k in range(n)}
    for a, b in bonds:
        nb[a].append(b)
        nb[b].append(a)
    return nb


def match_calc(mol, frag, els, xyz):
    """Atome des CIF-Fragments `frag` den Atomen einer berechneten Geometrie zuordnen – nur über den Graphen, nie über
    Abstände oder Reihenfolge: gleiche Schweratome, gleiches Bindungsnetz der Schweratome (Isomorphie). Mehrere
    Zuordnungen (Symmetrie des Graphen): die mit der kleinsten Kabsch-Abweichung der Schweratome; H je Schweratom nach
    Abstand nach der Überlagerung (topologisch gleichwertig). Trägt ein Schweratom im Kristall weniger oder mehr H als
    in der Rechnung (hinterlegte CIFs lassen einzelne H weg; es kann aber auch eine andere Spezies sein), wird das
    Gerüst trotzdem zugeordnet und die Stelle gemeldet (`h_diff`), statt abzulehnen: geprüft an einer echten CIF, der
    ein H fehlte. Überzählige H bleiben ohne Partner.
    -> dict(map {Atom-Schlüssel: Index der Rechnung}, rmsd, mirror, n_heavy, n_h, h_diff [(Atom, H Kristall, H
    Rechnung)], alts [gleich gute andere Zuordnungen innerhalb CALC_TOL], rmsd_alt, truncated); ValueError mit der
    Stelle, die nicht passt."""
    from elucida.tabs import dft as DFT
    H = DFT.H_ELS
    idx = [k for k, a in enumerate(mol.atoms) if a.get("frag") == frag]
    pos = {k: i for i, k in enumerate(idx)}
    r_els = [mol.atoms[k]["el"] for k in idx]
    r_xyz = np.array([mol.atoms[k]["xyz"] for k in idx], float)
    r_bonds = [(pos[a], pos[b]) for a, b in mol.bonds if a in pos and b in pos]
    t_els, t_xyz = list(els), np.asarray(xyz, float)
    if hill([e for e in r_els if e not in H]) != hill([e for e in t_els if e not in H]):
        raise ValueError(T("xr_calc_formula", cif=hill(r_els), calc=hill(t_els)))
    t_bonds = DFT.bonds_of(t_els, t_xyz)
    rH = [i for i, e in enumerate(r_els) if e not in H]
    tH = [i for i, e in enumerate(t_els) if e not in H]
    rg, tg = DFT._graph(r_els, rH, r_bonds), DFT._graph(t_els, tH, t_bonds)
    hits = () if rg.GetNumBonds() != tg.GetNumBonds() else tg.GetSubstructMatches(
        rg, uniquify=False, maxMatches=DFT.MATCH_MAX, useChirality=False)
    if not hits:                                     # gleiche Atome, gleich viele Bindungen -> Teilgraph = Isomorphie
        from rdkit import Chem
        from rdkit.Chem import rdFMCS
        res = rdFMCS.FindMCS([rg, tg], timeout=5, atomCompare=rdFMCS.AtomCompare.CompareElements,
                             bondCompare=rdFMCS.BondCompare.CompareAny, ringMatchesRingOnly=False)
        inside = set(rg.GetSubstructMatch(Chem.MolFromSmarts(res.smartsString))) if res.numAtoms else set()
        off = [atom_name(mol.atoms[idx[rH[i]]]) for i in range(len(rH)) if i not in inside]
        raise ValueError(T("xr_calc_graph", nr=rg.GetNumBonds(), nt=tg.GetNumBonds(),
                           atoms=", ".join(off[:12]) + (" …" if len(off) > 12 else "") or "–"))
    scored = []
    for h in hits:
        mp = {rH[i]: tH[j] for i, j in enumerate(h)}
        rk = list(mp)
        r, R, cP, cQ = DFT.kabsch(t_xyz[[mp[k] for k in rk]], r_xyz[rk])
        scored.append((r, mp, R, cP, cQ))
    scored.sort(key=lambda s: s[0])
    r_nb, t_nb = _nbrs(len(r_els), r_bonds), _nbrs(len(t_els), t_bonds)

    h_diff = []

    def with_h(mp, R, cP, cQ, note=False):
        al = (R @ (t_xyz - cP).T).T + cQ
        full = dict(mp)
        for ri, ti in mp.items():
            rh = [j for j in r_nb[ri] if r_els[j] in H]
            th = [j for j in t_nb[ti] if t_els[j] in H]
            if len(rh) != len(th) and note:
                h_diff.append((atom_name(mol.atoms[idx[ri]]), len(rh), len(th)))
            k = min(len(rh), len(th))
            if k:                                    # die gemeinsamen H: beste Paarung nach der Überlagerung
                pairs = ([list(zip(rh, p)) for p in itertools.permutations(th, k)] if len(rh) <= len(th) else
                         [list(zip(p, th)) for p in itertools.permutations(rh, k)])
                full.update(min(pairs, key=lambda pr: sum(float(np.linalg.norm(al[j] - r_xyz[i])) for i, j in pr)))
        bound = {j for ri in mp for j in r_nb[ri] if r_els[j] in H}
        free = len(r_els) - len(mp) - len(bound)     # H ohne Schweratom (z. B. freies H₂O-H ohne Bindung)
        if free:
            raise ValueError(T("xr_calc_h_free", n=free))
        return {mol.atoms[idx[i]]["key"]: int(j) for i, j in full.items()}
    rmsd, best, R, cP, cQ = scored[0]
    amap = with_h(best, R, cP, cQ, note=True)
    alts, seen, rmsd_alt = [], [best], None
    for r2, mp2, R2, cP2, cQ2 in scored[1:]:
        if mp2 in seen:
            continue
        seen.append(mp2)
        rmsd_alt = r2 if rmsd_alt is None else rmsd_alt
        if r2 - rmsd > CALC_TOL or len(alts) >= CALC_ALTS:
            break
        alts.append(with_h(mp2, R2, cP2, cQ2))
    return dict(map=amap, rmsd=float(rmsd), mirror=bool(np.linalg.det(R) < 0), n_heavy=len(rH),
                n_h=len(amap) - len(rH), h_diff=h_diff, alts=alts, rmsd_alt=rmsd_alt,
                truncated=len(hits) >= DFT.MATCH_MAX)


def calc_measure(keys, amap, xyz):
    """Derselbe Parameter in der berechneten Geometrie (Atome über die Zuordnung) -> float oder None."""
    ix = [amap.get(k) for k in keys]
    if None in ix or len(ix) not in (2, 3, 4) or max(ix) >= len(xyz):
        return None
    return {2: distance, 3: angle, 4: torsion}[len(ix)]([np.asarray(xyz[i], float) for i in ix])


def calc_text(kind, v):
    """Rechenwert mit fester Stellenzahl (CALC_DEC), echtes Minus, kein „−0.0“."""
    t = f"{v:.{CALC_DEC[kind]}f}"
    return minus(t.lstrip("-") if float(t) == 0 else t)


def delta_text(kind, calc, exp):
    """Δ = Rechnung − Kristall mit Vorzeichen; Torsionen auf (−180°, 180°]."""
    d = calc - exp
    if kind == "torsion":
        d = -((-d + 180.0) % 360.0 - 180.0)
    t = f"{d:+.{CALC_DEC[kind]}f}"
    return minus(t[1:] if float(t) == 0 else t)


def _fib_dirs(n):
    """n gleichmäßig verteilte Richtungen auf der oberen Halbkugel (Gegenrichtung zeigt dieselbe Überdeckung)."""
    i = np.arange(n) + 0.5
    z = 1 - i / n
    r = np.sqrt(1 - z ** 2)
    phi = i * math.pi * (3 - math.sqrt(5))
    return np.column_stack([r * np.cos(phi), r * np.sin(phi), z])


def overlap_score(P, d0=0.9):
    """Überdeckung projizierter Atome (2D, Å): Summe exp(−(d/d0)²) über alle Paare – kleiner = übersichtlicher."""
    diff = P[:, None, :] - P[None, :, :]
    d2 = np.einsum("ijk,ijk->ij", diff, diff)
    iu = np.triu_indices(len(P), 1)
    return float(np.exp(-d2[iu] / d0 ** 2).sum())


def default_view(mol: Molecule, frag=0, use=None, n_dirs=240):
    """Startansicht: Blickrichtung mit der geringsten Überdeckung der Nicht-H-Atome (Halbkugel abgetastet, dazu die
    Normale der Hauptebene), größte Ausdehnung waagerecht. use = zu berücksichtigende Atomindizes (sonst das
    Hauptfragment ohne H)."""
    idx = list(use) if use else [k for k, a in enumerate(mol.atoms) if a.get("frag") == frag
                                  and a["el"] not in ("H", "D")]
    pts = np.array([mol.atoms[k]["xyz"] for k in idx] or [a["xyz"] for a in mol.atoms] or [[0, 0, 0]], float)
    if len(pts) < 3:
        u = pts[-1] - pts[0]
        if np.hypot(u[0], u[1]) < 0.01 * np.linalg.norm(u):      # zwei Atome längs z (übliche Lage zweiatomiger Moleküle):
            return np.array([[0.0, 0, 1], [0, 1, 0], [-1, 0, 0]])   # von der Seite zeigen, nicht ein Atom hinter dem anderen
        return np.eye(3)
    return _best_view(pts.tobytes(), n_dirs).copy()


@functools.lru_cache(maxsize=64)
def _best_view(raw, n_dirs):
    """Rechnung zu `default_view`, je Koordinatensatz (Bytes) einmal: ohne eigene Ansicht fragt jedes Zeichnen danach."""
    pts = np.frombuffer(raw).reshape(-1, 3)
    c = pts - pts.mean(axis=0)
    if len(c) > 160:                                   # sehr große Strukturen: Stichprobe reicht für die Wahl
        c = c[np.linspace(0, len(c) - 1, 160).astype(int)]
    w, v = np.linalg.eigh(c.T @ c)
    normal = v[:, 0]
    best = None
    for n, d in enumerate([normal] + list(_fib_dirs(n_dirs))):
        d = d / np.linalg.norm(d)
        e1 = np.cross(d, [1.0, 0, 0] if abs(d[0]) < 0.9 else [0, 1.0, 0])
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(d, e1)
        P = np.column_stack([c @ e1, c @ e2])
        sc = overlap_score(P) * (0.97 if n == 0 else 1.0)      # bei Gleichstand die Hauptebene bevorzugen
        if best is None or sc < best[0]:
            best = (sc, d, e1, e2, P)
    _, d, e1, e2, P = best
    w2, v2 = np.linalg.eigh(P.T @ P)
    ax = v2[:, 1]                                     # größte Ausdehnung im Bild -> x
    x = ax[0] * e1 + ax[1] * e2
    y = np.cross(d, x)
    R = np.array([x, y, d])
    if np.linalg.det(R) < 0:
        R[1] *= -1
    return R


# ---------------------------------------------------------------------------- Ausrichten
SCREEN_DIRS = {"down": (0.0, -1.0, 0.0), "up": (0.0, 1.0, 0.0), "right": (1.0, 0.0, 0.0), "left": (-1.0, 0.0, 0.0)}


def rot_between(u, t):
    """Kleinste Drehung, die den Einheitsvektor u auf t bringt (Rodrigues)."""
    u = np.asarray(u, float) / np.linalg.norm(u)
    t = np.asarray(t, float) / np.linalg.norm(t)
    v = np.cross(u, t)
    c = float(np.dot(u, t))
    if np.linalg.norm(v) < 1e-12 or c < -1 + 1e-9:     # fast antiparallel: 1 + c → 0, Rodrigues instabil
        if c > 0:
            return np.eye(3)
        a = np.cross(u, [1.0, 0, 0] if abs(u[0]) < 0.9 else [0, 1.0, 0])   # 180° um eine Senkrechte
        a /= np.linalg.norm(a)
        return 2 * np.outer(a, a) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def align_bond(R, mol, keys, direction="down"):
    """Bindung (erstes -> zweites Atom) im Bild in die Richtung drehen (unten/oben/rechts/links); die Bindung liegt
    danach in der Bildebene. Kleinste nötige Drehung, die Blickrichtung ändert sich so wenig wie möglich."""
    a, b = (mol.atoms[mol.find_key(k)]["xyz"] for k in keys[:2])
    v = np.asarray(R) @ (b - a)
    return orthonormalize(rot_between(v, SCREEN_DIRS[direction]) @ np.asarray(R))


def align_plane(R, mol, keys):
    """Ebene durch die gewählten Atome (≥ 3) in die Bildebene: Blick senkrecht darauf, von der Seite, die der
    bisherigen Ansicht näher ist."""
    pts = np.array([mol.atoms[mol.find_key(k)]["xyz"] for k in keys])
    c = pts - pts.mean(axis=0)
    sv, vt = np.linalg.svd(c)[1:]
    if len(sv) < 2 or sv[1] < 0.05 * sv[0]:           # (fast) auf einer Linie: keine Ebene, Normale beliebig
        raise ValueError("collinear")
    n = vt[-1]
    nv = np.asarray(R) @ n
    target = (0.0, 0.0, 1.0 if nv[2] >= 0 else -1.0)
    return orthonormalize(rot_between(nv, target) @ np.asarray(R))


def align_to_template(mol, template_path, frag=0):
    """Ausrichtung wie in einer ChemDraw-Zeichnung (CDXML): Atome der Zeichnung über das Bindungsnetz den Atomen der
    Struktur zuordnen (nur Elemente und Verknüpfung, ohne Bindungsordnung und H), dann die Drehung, deren Projektion
    am besten auf die 2D-Koordinaten passt (Kabsch). -> (R, dict(n, n_template, rmsd, ambiguous)); ValueError, wenn
    keine eindeutige Zuordnung gelingt."""
    from rdkit import Chem
    from rdkit.Chem import rdFMCS
    from elucida.core.chem import cdxml_text
    ms = [m for m in Chem.MolsFromCDXML(cdxml_text(template_path), sanitize=False, removeHs=False) if m is not None]
    if not ms:
        raise ValueError("keine Struktur in der Datei")
    tmol = max(ms, key=lambda m: sum(a.GetAtomicNum() > 1 for a in m.GetAtoms()))

    def heavy_graph(n_atoms, elem, bonds):
        rw = Chem.RWMol()
        for z_ in elem:
            a = Chem.Atom(int(z_))
            a.SetNoImplicit(True)
            rw.AddAtom(a)
        for i, j in bonds:
            if rw.GetBondBetweenAtoms(i, j) is None:
                rw.AddBond(i, j, Chem.BondType.SINGLE)
        m = rw.GetMol()
        m.UpdatePropertyCache(strict=False)
        Chem.FastFindRings(m)
        return m
    t_idx = [a.GetIdx() for a in tmol.GetAtoms() if a.GetAtomicNum() > 1]
    t_map = {k: i for i, k in enumerate(t_idx)}
    conf = tmol.GetConformer()
    t_xy = np.array([[conf.GetAtomPosition(k).x, conf.GetAtomPosition(k).y] for k in t_idx])
    t_bonds = [(t_map[b.GetBeginAtomIdx()], t_map[b.GetEndAtomIdx()]) for b in tmol.GetBonds()
               if b.GetBeginAtomIdx() in t_map and b.GetEndAtomIdx() in t_map]
    tg = heavy_graph(len(t_idx), [tmol.GetAtomWithIdx(k).GetAtomicNum() for k in t_idx], t_bonds)
    pt = Chem.GetPeriodicTable()
    c_idx = [k for k, a in enumerate(mol.atoms) if a.get("frag") == frag and a["el"] not in ("H", "D")]
    c_map = {k: i for i, k in enumerate(c_idx)}
    c_xyz = np.array([mol.atoms[k]["xyz"] for k in c_idx])
    c_bonds = [(c_map[a], c_map[b]) for a, b in mol.bonds if a in c_map and b in c_map]
    cg = heavy_graph(len(c_idx), [pt.GetAtomicNumber(mol.atoms[k]["el"]) for k in c_idx], c_bonds)
    lt = np.mean([np.linalg.norm(t_xy[i] - t_xy[j]) for i, j in t_bonds]) if t_bonds else 1.0
    lc = np.mean([np.linalg.norm(c_xyz[i] - c_xyz[j]) for i, j in c_bonds]) if c_bonds else 1.0

    def kabsch(m):
        ti = [a for a, _ in m]
        ci = [b for _, b in m]
        P = c_xyz[ci] - c_xyz[ci].mean(axis=0)
        Q = np.column_stack([t_xy[ti] * lc / lt, np.zeros(len(ti))])
        Q -= Q.mean(axis=0)
        U, S, Vt = np.linalg.svd(P.T @ Q)
        d = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0
        Rk = Vt.T @ np.diag([1, 1, d]) @ U.T              # Rk @ P ≈ Q
        proj = (Rk @ P.T).T[:, :2]
        return float(np.sqrt(np.mean(np.sum((proj - Q[:, :2]) ** 2, axis=1)))), Rk

    # Erst das Gerüst ohne endständige Atome zuordnen, dann je Gerüst-Zuordnung die Endatome (Methyle von tBu/iPr,
    # F von CF₃ …) bestmöglich verteilen: alle Permutationen durchzuprobieren sprengt sonst jedes Trefferlimit
    # (6 tBu = 6⁶ Zuordnungen, die besten Ansichten lagen nicht unter den ersten 2000).
    t_deg = np.bincount(np.array(t_bonds, int).ravel(), minlength=len(t_idx)) if t_bonds else np.zeros(len(t_idx))
    core = [i for i in range(len(t_idx)) if t_deg[i] >= 2]
    matches = []
    if len(core) >= 3:
        k_map = {i: n for n, i in enumerate(core)}
        tgc = heavy_graph(len(core), [tg.GetAtomWithIdx(i).GetAtomicNum() for i in core],
                          [(k_map[i], k_map[j]) for i, j in t_bonds if i in k_map and j in k_map])
        term = {}
        for i, j in t_bonds:
            for x, y in ((i, j), (j, i)):
                if t_deg[x] < 2 and y in k_map:
                    term.setdefault(y, []).append(x)
        c_nb = {}
        for i, j in c_bonds:
            c_nb.setdefault(i, []).append(j)
            c_nb.setdefault(j, []).append(i)
        def assign(cm, Rk, cc, tc):
            m, used = list(zip(core, cm)), set(cm)
            for par, tt in term.items():
                cands = [c for c in c_nb.get(cm[k_map[par]], []) if c not in used]
                best_p = None
                for perm in itertools.permutations(cands, len(tt)):
                    if any(cg.GetAtomWithIdx(c).GetAtomicNum() != tg.GetAtomWithIdx(t).GetAtomicNum()
                           for t, c in zip(tt, perm)):
                        continue
                    cost = sum(float(np.sum(((Rk @ (c_xyz[c] - cc))[:2] - (t_xy[t] * lc / lt - tc)) ** 2))
                               for t, c in zip(tt, perm))
                    if best_p is None or cost < best_p[0]:
                        best_p = (cost, perm)
                if best_p is None:
                    return None
                m += list(zip(tt, best_p[1]))
                used.update(best_p[1])
            return sorted(m) if len(m) == len(t_idx) else None
        for cm in cg.GetSubstructMatches(tgc, uniquify=False, maxMatches=2000, useChirality=False):
            _, Rk = kabsch(list(zip(core, cm)))
            m = assign(cm, Rk, c_xyz[list(cm)].mean(axis=0), (t_xy[core] * lc / lt).mean(axis=0))
            for _ in range(3):                           # nachverfeinern: Drehung aus allen Atomen, neu verteilen
                if m is None:
                    break
                matches.append(m)
                _, Rk = kabsch(m)
                ti_, ci_ = [a for a, _ in m], [b for _, b in m]
                m2 = assign(cm, Rk, c_xyz[ci_].mean(axis=0), (t_xy[ti_] * lc / lt).mean(axis=0))
                if m2 == m:
                    break
                m = m2
    # dazu die vollständige Suche (bis 2000 Treffer, wie bisher): kleine Moleküle sind damit nie schlechter
    pairs = cg.GetSubstructMatches(tg, uniquify=False, maxMatches=2000, useChirality=False)
    matches += [list(zip(range(len(t_idx)), m)) for m in pairs]
    if not matches:                                    # Zeichnung und Struktur weichen ab: größter gemeinsamer Teil
        res = rdFMCS.FindMCS([tg, cg], timeout=5, atomCompare=rdFMCS.AtomCompare.CompareElements,
                             bondCompare=rdFMCS.BondCompare.CompareAny, ringMatchesRingOnly=False)
        if not res.numAtoms or res.numAtoms < max(3, 0.6 * len(t_idx)):
            raise ValueError("Zeichnung passt nicht zur Struktur (weniger als 60 % der Atome zuzuordnen)")
        q = Chem.MolFromSmarts(res.smartsString)
        tm_ = tg.GetSubstructMatches(q, uniquify=False, maxMatches=50)
        cm_ = cg.GetSubstructMatches(q, uniquify=False, maxMatches=2000)
        if not tm_ or not cm_:
            raise ValueError("Zuordnung fehlgeschlagen")
        matches = [list(zip(tm_[0], m)) for m in cm_]
    best = [kabsch(m) for m in matches]
    best.sort(key=lambda x: x[0])
    rmsd, Rk = best[0]
    # mehrdeutig: fast gleich gute Zuordnung mit deutlich anderer Ansicht (z. B. symmetrische Moleküle)
    amb = any(r2 - rmsd < 0.05 and np.degrees(np.arccos(np.clip((np.trace(R2.T @ Rk) - 1) / 2, -1, 1))) > 20
              for r2, R2 in best[1:50])
    return orthonormalize(Rk), dict(n=len(matches[0]), n_template=len(t_idx), rmsd=rmsd, ambiguous=amb)


def rot(axis, ang):
    c, s = math.cos(ang), math.sin(ang)
    if axis == "x":
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == "y":
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def orthonormalize(R):
    u, _, vt = np.linalg.svd(np.asarray(R, float))
    Rn = u @ vt
    if np.linalg.det(Rn) < 0:
        Rn = -Rn
    return Rn


# ---------------------------------------------------------------------------- Projektion
def project(mol: Molecule, R, k, show, h_radius=0.11, n_seg=48):
    """Szene für die Abbildung (Koordinaten in Å, Bildschirm: x rechts, y oben, z zum Betrachter).
    -> dict(atoms=[dict(k, x, y, z, w, h, ang, iso, curves=[(xs, ys)], el, r_pick)], bonds=[(k1, k2, z)])"""
    R = np.asarray(R, float)
    center = np.array([a["xyz"] for a in mol.atoms]).mean(axis=0) if mol.atoms else np.zeros(3)
    out_atoms, pos = [], {}
    t = np.linspace(0, 2 * np.pi, n_seg + 1)
    ct, st = np.cos(t), np.sin(t)
    for i, a in enumerate(mol.atoms):
        if i not in show:
            continue
        p = R @ (a["xyz"] - center)
        pos[i] = p
        item = dict(k=i, x=float(p[0]), y=float(p[1]), z=float(p[2]), el=a["el"], curves=[], npd=False)
        U = a["U"]
        if a["el"] in ("H", "D"):
            item.update(w=2 * h_radius, h=2 * h_radius, ang=0.0, iso=True, kind="H")
        elif U is not None:
            Ur = R @ U @ R.T
            w2, v2 = np.linalg.eigh(Ur[:2, :2])
            ev, evec = np.linalg.eigh(U)
            if (ev <= 0).any() or (w2 <= 0).any():
                r = k * math.sqrt(max(a["uiso"], 1e-4))
                item.update(w=2 * r, h=2 * r, ang=0.0, iso=True, kind="iso", npd=True)
            else:
                item.update(w=2 * k * math.sqrt(w2[1]), h=2 * k * math.sqrt(w2[0]),
                            ang=float(math.degrees(math.atan2(v2[1, 1], v2[0, 1]))), iso=False, kind="aniso")
                axes = [R @ (evec[:, m] * k * math.sqrt(ev[m])) for m in range(3)]
                for m1, m2 in ((0, 1), (1, 2), (0, 2)):
                    off = np.outer(ct, axes[m1]) + np.outer(st, axes[m2])
                    front = off[:, 2] >= -1e-9
                    xs = np.where(front, p[0] + off[:, 0], np.nan)
                    ys = np.where(front, p[1] + off[:, 1], np.nan)
                    item["curves"].append((xs, ys))
        else:
            r = k * math.sqrt(max(a["uiso"], 1e-4))
            item.update(w=2 * r, h=2 * r, ang=0.0, iso=True, kind="iso")
        out_atoms.append(item)
    bonds = []
    for a, b in mol.bonds:
        if a in pos and b in pos:
            bonds.append((a, b, float((pos[a][2] + pos[b][2]) / 2)))
    return dict(atoms=out_atoms, bonds=bonds, center=center)


def pick(scene, x, y, tol=0.0):
    """Vorderstes Atom, dessen projizierter Umriss (x, y) enthält (Å, Toleranz in Å) -> Atomindex oder None."""
    best, bz = None, -1e9
    for it in scene["atoms"]:
        dx, dy = x - it["x"], y - it["y"]
        th = math.radians(it["ang"])
        u = dx * math.cos(th) + dy * math.sin(th)
        v = -dx * math.sin(th) + dy * math.cos(th)
        a, b = it["w"] / 2 + tol, it["h"] / 2 + tol
        if (u / a) ** 2 + (v / b) ** 2 <= 1 and it["z"] > bz:
            best, bz = it["k"], it["z"]
    return best


# ---------------------------------------------------------------------------- Tabellen (Rich Text)
def runs(markup):
    """Mini-Auszeichnung -> [(Text, Stil)]: *kursiv*, _{tief}, ^{hoch}, ~{Überstrich}."""
    out, ital, i, n = [], False, 0, len(markup)
    buf = ""

    def flush(style_extra=""):
        nonlocal buf
        if buf:
            out.append((buf, ("i" if ital else "") + style_extra))
            buf = ""
    while i < n:
        c = markup[i]
        if c == "\\" and i + 1 < n:                   # \* \_ \^ \~ \\ = Zeichen selbst (Namen, siehe esc_markup)
            buf += markup[i + 1]
            i += 2
        elif c == "*":
            flush()
            ital = not ital
            i += 1
        elif c in "_^~" and i + 1 < n and markup[i + 1] == "{":
            flush()
            j = markup.index("}", i)
            inner = markup[i + 2:j]
            st = {"_": "s", "^": "p", "~": "o"}[c]
            for t, s in runs(inner):
                out.append((t, s + st + ("i" if ital and "i" not in s else "")))
            i = j + 1
        else:
            buf += c
            i += 1
    flush()
    return out


def esc_markup(text):
    """Freitext (Verbindungsname, Referenz) unverändert in Markup einsetzen („Cp*“ sonst kursiv/verschluckt)."""
    return re.sub(r"([*_^~\\])", r"\\\1", str(text))


def to_html(markup):
    h = []
    for t, s in runs(markup):
        t = t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        if "o" in s:
            t = f'<span style="text-decoration: overline">{t}</span>'
        if "i" in s:
            t = f"<i>{t}</i>"
        if "s" in s:
            t = f"<sub>{t}</sub>"
        if "p" in s:
            t = f"<sup>{t}</sup>"
        h.append(t)
    return "".join(h)


_SUB_ALL = str.maketrans("0123456789+−-=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ")


def to_plain(markup):
    """Für CSV/Text: Tief-/Hochstellung als Unicode, falls möglich (sonst R_int), Überstrich kombinierend."""
    out = []
    for t, s in runs(markup):
        if "s" in s:
            t2 = t.translate(_SUB_ALL)
            t = t2 if all(c != d or c in " ,." for c, d in zip(t, t2)) else t
        if "p" in s:
            t2 = t.translate(SUP)
            t = t2 if all(c != d for c, d in zip(t, t2)) else "^" + t
        if "o" in s:
            t = "".join(ch + "\u0305" for ch in t)
        out.append(t)
    return "".join(out)


def to_rich_xlsx(markup):
    """CellRichText für openpyxl (kursiv, tief-/hochgestellt; Überstrich als kombinierendes Zeichen)."""
    from openpyxl.cell.rich_text import CellRichText, TextBlock
    from openpyxl.cell.text import InlineFont
    parts = []
    for t, s in runs(markup):
        if "o" in s:
            t = "".join(ch + "\u0305" for ch in t)
        if not ("i" in s or "s" in s or "p" in s):
            parts.append(t)
            continue
        # Schrift ausdrücklich setzen: formatierte Textläufe erben die Schrift der Zelle nicht
        f = InlineFont(rFont="Arial", sz=10, i=("i" in s) or None,
                       vertAlign="subscript" if "s" in s else ("superscript" if "p" in s else None))
        parts.append(TextBlock(f, t))
    if all(isinstance(p, str) for p in parts):
        return "".join(parts)
    return CellRichText(parts)


def space_group_markup(hm):
    """'P 21/c' -> '*P*2_{1}/*c*', 'P -1' -> '*P*~{1}', 'Pca21' -> '*Pca*2_{1}'."""
    s = str(hm or "").strip().strip("'\"")
    if not s:
        return ""
    s = re.sub(r"\s*:\s*\w+$", "", s)                # Ursprungswahl ':1'/':H' weglassen
    toks = s.split() if " " in s else None
    if toks and len(toks) == 4 and sum(t == "1" for t in toks[1:]) == 2:    # 'P 1 21/c 1' -> P2₁/c
        toks = [toks[0]] + [t for t in toks[1:] if t != "1"]
    out = []

    def screw(d1, d2):
        return int(d2) < int(d1) and d1 in "2346"

    def fmt_token(tok, first):
        res, i = "", 0
        while i < len(tok):
            c = tok[i]
            if c.isalpha():
                res += f"*{c}*"
                i += 1
            elif c == "-" and i + 1 < len(tok) and tok[i + 1].isdigit():
                res += "~{" + tok[i + 1] + "}"
                i += 2
            elif c.isdigit():
                if i + 1 < len(tok) and tok[i + 1].isdigit() and screw(c, tok[i + 1]):
                    res += c + "_{" + tok[i + 1] + "}"
                    i += 2
                else:
                    res += c
                    i += 1
            else:
                res += c
                i += 1
        return res
    if toks:
        out = [fmt_token(t, k == 0) for k, t in enumerate(toks)]
        txt = "".join(out)
    else:
        txt = fmt_token(s, True)
    return txt.replace("**", "")


def formula_markup(sum_formula):
    """'C20 H30 N2 Si' -> 'C_{20}H_{30}N_{2}Si'."""
    s = str(sum_formula or "").strip().strip("'\"")
    out = []
    for tok in s.split():
        m = re.match(r"^([A-Z][a-z]?)(\d*\.?\d*)([+-]?\d*[+-]?)$", tok)
        if not m:
            out.append(tok)
            continue
        el, n, ch = m.groups()
        out.append(el + (f"_{{{n}}}" if n and n != "1" else "") + (f"^{{{ch}}}" if ch else ""))
    return "".join(out)


RADIATION = [(0.71073, 0.002, "MoK_{*α*}"), (1.54178, 0.0012, "CuK_{*α*}"), (0.56086, 0.002, "AgK_{*α*}"),
             (1.34139, 0.002, "GaK_{*α*}")]


def radiation_markup(b: Block):
    lam = b.get("_diffrn_radiation_wavelength")
    v = num(lam)
    if v is None:
        return ""
    name = None
    for ref, tol, nm in RADIATION:
        if abs(v - ref) < tol:
            name = nm
    if name is None:
        typ = (b.get("_diffrn_radiation_type") or "").replace("\\a", "α").replace("\\b", "β").replace(" ", "")
        name = typ or "λ"
    return f"{name} (*λ* = {lam})"


def _dec(s):
    s = str(s)
    return len(s.split(".")[1]) if "." in s else 0


CRYSTAL_ROWS = [                                   # „Größe / Einheit“ nach Norm (Nutzerentscheidung 2026-11-12; vorher
                                                   # wie in den SI der Gruppe „Density (calc.) g / cm^3“, „hole/e. Å^-3“)
    ("ref", "Internal reference"),
    ("ccdc", "CCDC number"),
    ("formula", "Formula"),
    ("fw", "Formula weight / g mol^{-1}"),
    ("temp", "Temperature / K"),
    ("system", "Crystal system"),
    ("sg", "Space group"),
    ("a", "*a* / Å"), ("b", "*b* / Å"), ("c", "*c* / Å"),
    ("alpha", "*α* / °"), ("beta", "*β* / °"), ("gamma", "*γ* / °"),
    ("vol", "Volume / Å^{3}"),
    ("z", "*Z*"),
    ("rho", "Density (calc.) / g cm^{-3}"),
    ("mu", "Absorption coefficient / mm^{-1}"),
    ("f000", "*F*(000)"),
    ("size", "Crystal size / mm^{3}"),
    ("rad", "Radiation"),
    ("theta", "2*θ* range for data collection / °"),
    ("index", "Index ranges"),
    ("refl", "Reflections collected"),
    ("indep", "Independent reflections"),
    ("method", "Refinement method"),
    ("drp", "Data / restraints / parameters"),
    ("gof", "Goodness-of-fit on *F*^{2}"),
    ("rgt", "Final *R* indices [*I*>2*σ*(I)]"),     # Schwelle aus der CIF: rgt_label/crystal_table
    ("rall", "*R* indices (all data)"),
    ("diff", "Largest diff. peak and hole / e Å^{-3}"),
]


RGT_THR = "*I*>2*σ*(I)"                           # Standard (SHELXL), steht in der Zeilenbeschriftung


def threshold_markup(expr):
    """_reflns_threshold_expression ('I>2\\s(I)', 'I > 3sigma(I)', 'Fo>4sig(Fo)') -> Markup; ohne Angabe „“."""
    if not expr:
        return ""
    m = re.search(r"([IF])\w*\s*>\s*(\d+(?:\.\d+)?)\s*\*?\s*(?:\\s|sig|σ)", expr, re.I)
    if not m:
        return expr.replace("\\s", "σ").replace(" ", "")
    q = m.group(1).upper()
    return f"*{q}*>{m.group(2)}*σ*({q})"


def rgt_label(thr):
    return f"Final *R* indices [{thr}]" if thr else "Final *R* indices"     # ohne Schwelle in der CIF: keine behaupten


def crystal_values(b: Block, ref="", ccdc=""):
    """Spalte der Kristalldatentabelle: Schlüssel -> Markup (Zahlen exakt wie in der CIF, echtes Minus)."""
    g = b.get
    v = {}
    v["ref"] = esc_markup(ref or "")
    cc = g("_database_code_depnum_ccdc_archive") or ""
    cc = re.sub(r"(?i)^\s*ccdc\s*", "", cc.strip())
    v["ccdc"] = esc_markup(ccdc or cc)
    v["formula"] = formula_markup(g("_chemical_formula_sum"))
    v["fw"] = g("_chemical_formula_weight") or ""
    v["temp"] = g("_diffrn_ambient_temperature", "_cell_measurement_temperature") or ""
    v["system"] = g("_space_group_crystal_system", "_symmetry_cell_setting") or ""
    v["sg"] = space_group_markup(g("_space_group_name_h-m_alt", "_symmetry_space_group_name_h-m"))
    for k, tag in (("a", "_cell_length_a"), ("b", "_cell_length_b"), ("c", "_cell_length_c"),
                   ("alpha", "_cell_angle_alpha"), ("beta", "_cell_angle_beta"), ("gamma", "_cell_angle_gamma"),
                   ("vol", "_cell_volume"), ("z", "_cell_formula_units_z"), ("rho", "_exptl_crystal_density_diffrn"),
                   ("mu", "_exptl_absorpt_coefficient_mu"), ("f000", "_exptl_crystal_f_000"),
                   ("refl", "_diffrn_reflns_number"), ("gof", "_refine_ls_goodness_of_fit_ref")):
        v[k] = g(tag) or ""
    sizes = [g(f"_exptl_crystal_size_{x}") for x in ("max", "mid", "min")]
    v["size"] = " × ".join(s for s in sizes if s) if all(sizes) else ""
    v["rad"] = radiation_markup(b)
    t0, t1 = g("_diffrn_reflns_theta_min"), g("_diffrn_reflns_theta_max")
    if t0 and t1 and num(t0) is not None and num(t1) is not None:
        d0, d1 = _dec(esd_parts(t0)[0]), _dec(esd_parts(t1)[0])
        v["theta"] = f"{2 * num(t0):.{d0}f} to {2 * num(t1):.{d1}f}"
    else:
        v["theta"] = ""
    lim = [g(f"_diffrn_reflns_limit_{h}_{m}") for h in "hkl" for m in ("min", "max")]
    if all(lim):
        v["index"] = ", ".join(f"{minus(lim[2 * i])} ≤ *{h}* ≤ {minus(lim[2 * i + 1])}" for i, h in enumerate("hkl"))
    else:
        v["index"] = ""
    tot, rint, rsig = g("_reflns_number_total"), g("_diffrn_reflns_av_r_equivalents"), \
        g("_diffrn_reflns_av_unetI/netI", "_diffrn_reflns_av_sigmaI/netI")
    if tot:
        extra = []
        if rint:
            extra.append(f"*R*_{{int}} = {rint}")
        if rsig:
            extra.append(f"*R*_{{sigma}} = {rsig}")
        v["indep"] = tot + (f" [{', '.join(extra)}]" if extra else "")
    else:
        v["indep"] = ""
    coef = (g("_refine_ls_structure_factor_coef") or "").lower()
    mat = (g("_refine_ls_matrix_type") or "").lower()
    v["on"] = on = "*F*^{2}" if coef.startswith("fsq") else "*F*" if coef.startswith("f") else ""
    method = ("Full-matrix least-squares" if mat == "full" else f"{mat.capitalize()} least-squares" if mat else "Least-squares")
    v["method"] = (method + (f" on {on}" if on else "")) if on or mat else ""     # jedes Wort nur aus der CIF
    nref = g("_refine_ls_number_reflns", "_reflns_number_total")
    nres, npar = g("_refine_ls_number_restraints"), g("_refine_ls_number_parameters")
    v["drp"] = f"{nref}/{nres}/{npar}" if nref and nres and npar else ""
    r1, wr = g("_refine_ls_r_factor_gt"), g("_refine_ls_wr_factor_gt")
    v["rgt"] = f"*R*_{{1}} = {r1}, w*R*_{{2}} = {wr}" if r1 and wr else ""
    v["thr"] = threshold_markup(g("_reflns_threshold_expression"))
    r1a, wra = g("_refine_ls_r_factor_all"), g("_refine_ls_wr_factor_ref")
    v["rall"] = f"*R*_{{1}} = {r1a}, w*R*_{{2}} = {wra}" if r1a and wra else ""
    dmax, dmin = g("_refine_diff_density_max"), g("_refine_diff_density_min")
    if dmax and dmin:
        hole = minus(dmin.strip())                   # Vorzeichen wie in der CIF (nicht erzwingen)
        v["diff"] = f"{dmax}/{hole}"
    else:
        v["diff"] = ""
    return v


def write_table_csv(path, header, rows):
    """rows: [[markup, …]] -> CSV (core.tables: UTF-8 mit BOM, Komma, Kopf „Name [Einheit]“, ASCII-Minus)."""
    from elucida.core import tables as TBL
    return TBL.write_csv(path, [to_plain(h) for h in header], [[to_plain(c) for c in r] for r in rows])


def table_html(header, rows, title=None, notes=()):
    th = "".join(f'<th style="border-bottom:1px solid #000; padding:2px 8px; text-align:left">{to_html(h)}</th>'
                 for h in header)
    body = "".join("<tr>" + "".join(f'<td style="padding:1px 8px">{to_html(c)}</td>' for c in r) + "</tr>"
                   for r in rows)
    cap = f"<p><b>{to_html(title)}</b></p>" if title else ""
    foot = "".join(f'<p style="font-size:small">{to_html(n)}</p>' for n in notes)
    return f'{cap}<table style="border-collapse:collapse">{"<tr>" + th + "</tr>"}{body}</table>{foot}'


def table_view_html(header, rows, title=None, notes=()):
    """Tabelle für die Anzeige im Stil der übrigen Tabellen (Nutzerwunsch 2026-11-11): feine Linie unter jeder Zeile, Luft
    in den Zellen, Kopf gedämpft, alle Zellen mittig, über die ganze Breite. Die Zwischenablage behält `table_html`
    (Dreilinien-Tabelle wie in der SI)."""
    c = STYLE.colors()
    cell = f"border-bottom:1px solid {c['border']}; padding:6px 12px; text-align:center"     # alle Zellen mittig
    th = "".join(f'<th style="{cell}; font-weight:500; color:{c["text2"]}">{to_html(h)}</th>' for h in header)
    # Einheit hinter „ / “ nie umbrechen („g mol⁻¹“, „g cm⁻³“): geschützte Leerzeichen nur in der Anzeige
    unit = lambda x: re.sub(r"(?<= / )[^/]+$", lambda m: m.group(0).replace(" ", "\u00a0"), str(x))   # noqa: E731
    body = "".join("<tr>" + "".join(f'<td style="{cell}">{to_html(unit(x) if j == 0 else x)}</td>' for j, x in enumerate(r))
                   + "</tr>" for r in rows)
    cap = f'<p style="margin:0 0 4px 0"><b>{to_html(title)}</b></p>' if title else ""
    foot = "".join(f'<p style="font-size:small; color:{c["text2"]}">{to_html(n)}</p>' for n in notes)
    # 99 %: bei 100 % ist die Tabelle in Qt 1 px breiter als das Feld (Querrollbalken unter der Vorschau)
    return (f'{cap}<table width="99%" cellspacing="0" style="border-collapse:collapse"><tr>{th}</tr>{body}</table>'
            f'{foot}')


def table_plain(header, rows):
    return "\n".join("\t".join(to_plain(c) for c in r) for r in [header] + rows)


# ---------------------------------------------------------------------------- Abbildung (matplotlib)
import matplotlib  # noqa: E402
import matplotlib.patheffects as PE  # noqa: E402
from matplotlib.collections import LineCollection, PolyCollection  # noqa: E402
from matplotlib.colors import to_rgb  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Ellipse  # noqa: E402
from matplotlib.transforms import Affine2D  # noqa: E402

SEL_COLOR = "#FF8C00"
LIGHT = np.array([-0.55, 0.65]) / math.hypot(0.55, 0.65)    # Licht von oben links (Bildschirm), wie Mercury
_T48 = np.linspace(0, 2 * np.pi, 49)


def _ellipse_verts(cx, cy, w, h, ang, n=None):
    t = _T48 if n is None else np.linspace(0, 2 * np.pi, n + 1)
    th = math.radians(ang)
    x, y = w / 2 * np.cos(t), h / 2 * np.sin(t)
    return np.column_stack([cx + x * math.cos(th) - y * math.sin(th), cy + x * math.sin(th) + y * math.cos(th)])


def shade_colors(color, n):
    """Mercury-ähnliche, matte Schattierung: Rand etwas dunkler, Grundfarbe dominiert, schwacher Glanz oben links."""
    base = np.array(to_rgb(color))
    out = []
    for t in np.linspace(0, 1, n):
        if t < 0.3:
            c = base * (0.62 + 0.38 * t / 0.3)
        else:
            f = (t - 0.3) / 0.7
            c = base + (1 - base) * 0.45 * f ** 1.6
        out.append(tuple(np.clip(c, 0, 1)))
    return out


STYLES = ("mercury", "flat", "ballstick", "depth", "cartoon", "iboview")
BALL_STYLES = ("ballstick", "depth", "cartoon", "iboview")   # Kugeln nach Element statt Ellipsoiden, Stäbe statt Linien
XRAY_STYLES = ("mercury", "flat")                 # Auswahl im Tab X-Ray (Nutzerwunsch: nur Mercury und Olex2)
DFT_STYLES = ("mercury", "flat", "depth", "cartoon", "iboview")   # Auswahl im Tab DFT (alter Glanz-Stil „ballstick“ entfernt)


def allowed_style(style, allowed, fallback):
    """Stil alter Projekte, der im Tab nicht mehr wählbar ist -> Ersatz (zeichnen kann XrayFigure alle)."""
    return style if style in allowed else fallback
DEPTH_A = 8.0                             # Tiefe (Å), über die der Stil „depth“ voll aufhellt
DEPTH_MAX = 0.35                          # … bis 35 % zum Weiß
FOG_STYLES = ()                           # Stile mit Aufhellung nach hinten (ORCA-Vorlage hat keine)
# Phong-Beleuchtung (Grundanteil ka + diffus kd·(n·L) + Glanz ks·(n·H)^p), angepasst an eine IboView-Abbildung
# des Nutzers (Fit an die Kohlenstoffkugel: Licht oben links 40° über der Bildebene, Grundanteil 0.31, diffus 0.48 bei
# Grau 0.55; Glanzpunkt klein und rein weiß). „depth“: matt, weicher, kaum Glanz. Schichten = Höhenlinien der
# Helligkeit (Vektor in PDF/SVG): Kugeln über contourpy, Stäbe als Zylinder je nach Lage zum Licht.
SHADE = {
    "ballstick": dict(el=40.0, ka=0.567, kd=0.874, ks=0.32, p=160, nd=30, nr=16, outline=True),
    # Kugel-Stab wie im ORCA-Handbuch (an dessen Abbildung gemessen: Licht oben links 47° über der Bildebene,
    # Mitte/Lichtseite gesättigt, Schattenseite bis ~50 %, weicher Glanzpunkt bei halbem Radius), ohne Umriss
    "depth": dict(el=47.0, ka=0.5, kd=0.97, ks=0.3, p=150, nd=24, nr=14, outline=False, soft=True, spot=0.5),
    # Strichzeichnung wie in älteren JOC-Abbildungen (Nutzervorlage): weiße Kugeln mit Umriss, hohle Stäbe
    "cartoon": dict(el=45.0, ka=1.0, kd=0.0, ks=0.0, p=1, nd=1, nr=1, outline=True),
}


def _ibo_shade():
    """Atome im Orbitalbild wie IboView (drei Lichter, orbitals.ibo_light): Schichten über die diffuse Helligkeit
    D (normiert auf ihr Maximum) und den Glanz S > 0; ka/kd/ks so, dass shade_color die Werte von D/S liefert.
    Der schwache dunkle Ring um den Glanzpunkt (S < 0) entfällt."""
    U, V = np.meshgrid(np.linspace(-1, 1, 181), np.linspace(-1, 1, 181))
    W = np.sqrt(np.clip(1 - U ** 2 - V ** 2, 0, 1))
    D, S = ORB.ibo_light(np.stack([U, V, W], -1)[(U ** 2 + V ** 2) <= 1])
    i = int(np.argmax(S))
    return dict(el=45.0, ka=0.0, kd=float(D.max()), ks=float(S.max()), p=1, nd=24, nr=14, outline=False,
                soft=True, ibo=True, d_spec=float(D[i]))


SHADE["iboview"] = _ibo_shade()
SPEC_LEVELS = tuple(np.linspace(0.04, 0.96, 12))           # weich auslaufender Glanzpunkt


def _light3(style):
    """Lichtrichtung L und Halbvektor H (3D, Bildschirm: x rechts, y oben, z zum Betrachter) für einen Stil."""
    e = math.radians(SHADE[style]["el"])
    L = np.array([LIGHT[0] * math.cos(e), LIGHT[1] * math.cos(e), math.sin(e)])
    H = L + np.array([0.0, 0.0, 1.0])
    hr = SHADE[style].get("spot")                 # Glanzpunkt bei diesem Anteil des Radius (eigenes Glanzlicht)
    if hr is not None:
        H = np.array([LIGHT[0] * hr, LIGHT[1] * hr, math.sqrt(1 - hr * hr)])
    return L, H / np.linalg.norm(H)


def _fields(style, nx, ny, nz):
    """Helligkeitsfelder für die Schichten je Normale: (diffus 0…1, Glanz 0…1) – Phong (Licht L, Halbvektor H) oder
    wie IboView (drei Lichter, auf das Maximum normiert)."""
    sp = SHADE[style]
    if sp.get("ibo"):
        D, S = ORB.ibo_light(np.stack(np.broadcast_arrays(nx, ny, nz), -1))
        return D / sp["kd"], np.clip(S, 0, None) / sp["ks"]
    L, H = _light3(style)
    ndl = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, None)
    ndh = np.clip(nx * H[0] + ny * H[1] + nz * H[2], 0, None)
    return ndl, ndh ** sp["p"]


def spec_val(sp, lev):
    """Helligkeitszuschlag einer Glanzschicht: weich (soft, ORCA: auslaufender Lichtfleck) oder als Scheibe."""
    return sp["ks"] * lev if sp.get("soft") else sp["ks"] * (lev + (1 - lev) * 0.5)


_SPHERE_CACHE = {}


def sphere_unit_layers(style):
    """Schichten einer Kugel vom Radius 1: [(Polygon N×2, Art, Wert)], Art "d" = Helligkeit, "s" = Glanz.
    Erste Schicht = ganze Scheibe; Regionen gleicher oder größerer Helligkeit als Höhenlinien (contourpy)."""
    if style in _SPHERE_CACHE:
        return _SPHERE_CACHE[style]
    import contourpy
    sp = SHADE[style]
    g = np.linspace(-1.25, 1.25, 241)
    X, Y = np.meshgrid(g, g)
    rr = np.hypot(X, Y)
    s_ = np.where(rr > 1, 1 / np.maximum(rr, 1e-9), 1.0)       # außerhalb: Wert am Rand (für sauberes Abschneiden)
    u, v = X * s_, Y * s_
    w = np.sqrt(np.clip(1 - u ** 2 - v ** 2, 0, 1))
    ndl, ndh = _fields(style, u, v, w)
    t = np.linspace(0, 2 * np.pi, 97)
    out = [(np.column_stack([np.cos(t), np.sin(t)]), "d", sp["ka"] + sp["kd"] * 0.5 / sp["nd"])]

    def regions(field, lev):
        pts, offs = contourpy.contour_generator(X, Y, field, fill_type=contourpy.FillType.OuterOffset).filled(lev, 1e9)
        res = []
        for P, O in zip(pts, offs):
            P = P[O[0]:O[1]]
            n = np.hypot(P[:, 0], P[:, 1])
            res.append(np.where((n > 1)[:, None], P / np.maximum(n, 1e-9)[:, None], P))   # auf die Scheibe
        return res
    for j in range(1, sp["nd"]):
        for P in regions(ndl, j / sp["nd"]):
            out.append((P, "d", sp["ka"] + sp["kd"] * (j + 0.5) / sp["nd"]))
    for lev in (SPEC_LEVELS if sp["ks"] > 0 else ()):
        val = spec_val(sp, lev)
        for P in regions(ndh, lev):
            out.append((P, "s", val))
    _SPHERE_CACHE[style] = out
    return out


_SPHERE_DRAG = {}
DRAG_TOL_PX = 0.25                                         # Ziehen: Kugelumrisse höchstens so weit (Pixel) vereinfacht
DRAG_TOLS = (0.04, 0.02, 0.01, 0.005, 0.0025, 0.00125)      # Stufen (Anteil des Radius), gröbste passende gewinnt


def simplify_polyline(P, tol):
    """Douglas-Peucker: Punkte weglassen, solange die Linie höchstens tol (Einheiten von P) abweicht."""
    keep = np.zeros(len(P), bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(P) - 1)]
    while stack:
        i, j = stack.pop()
        if j <= i + 1:
            continue
        a, d, Q = P[i], P[j] - P[i], P[i + 1:j]
        L = math.hypot(d[0], d[1])
        dist = (np.abs(d[0] * (Q[:, 1] - a[1]) - d[1] * (Q[:, 0] - a[0])) / L if L > 0
                else np.hypot(Q[:, 0] - a[0], Q[:, 1] - a[1]))
        m = int(dist.argmax())
        if dist[m] > tol:
            keep[i + 1 + m] = True
            stack += [(i, i + 1 + m), (i + 1 + m, j)]
    return P[keep]


def simplify_polylines(lines, tol):
    """`simplify_polyline` für viele Linien auf einmal: in jeder Runde alle offenen Abschnitte zugleich, dieselben Punkte bleiben."""
    if not lines:
        return []
    P = np.concatenate(lines)
    ends = np.cumsum([len(Q) for Q in lines])
    i, j = ends - [len(Q) for Q in lines], ends - 1
    x, y = P[:, 0], P[:, 1]
    keep = np.zeros(len(P), bool)
    keep[i] = keep[j] = True
    while True:
        m = j > i + 1
        i, j = i[m], j[m]
        if not len(i):
            break
        n = j - i - 1                                          # Punkte zwischen den Enden, Abschnitt für Abschnitt
        at = np.cumsum(n) - n
        k = np.arange(at[-1] + n[-1]) + np.repeat(i + 1 - at, n)
        dx, dy = x[j] - x[i], y[j] - y[i]
        L = np.fromiter(map(math.hypot, dx.tolist(), dy.tolist()), float, len(i))
        qx, qy = x[k] - np.repeat(x[i], n), y[k] - np.repeat(y[i], n)
        ln = np.repeat(L, n)
        dist = np.where(ln > 0, np.abs(np.repeat(dx, n) * qy - np.repeat(dy, n) * qx) / np.where(ln > 0, ln, 1.0), np.hypot(qx, qy))
        top = np.maximum.reduceat(dist, at)
        hit = np.flatnonzero(dist == np.repeat(top, n))
        mid = k[hit[np.searchsorted(hit, at)]]                 # je Abschnitt der erste der am weitesten entfernten Punkte
        far = top > tol
        mid = mid[far]
        keep[mid] = True
        i, j = np.r_[i[far], mid], np.r_[mid, j[far]]
        o = np.argsort(i)
        i, j = i[o], j[o]
    return [Q[keep[b - len(Q):b]] for Q, b in zip(lines, ends)]


def sphere_layer_verts(style, tol=None):
    """Polygone der Einheitskugel (Schichten + Umriss) für die PolyCollection; tol: vereinfacht (nur beim Ziehen,
    die Contour-Polygone haben je Schicht Hunderte Punkte – Abbildung und Export immer mit tol=None)."""
    key = (style, tol)
    if key not in _SPHERE_DRAG:
        lay = [P for P, _, _ in sphere_unit_layers(style)]
        if tol is not None:
            lay = simplify_polylines(lay, tol)
        _SPHERE_DRAG[key] = lay + [_ellipse_verts(0.0, 0.0, 2.0, 2.0, 0.0)]
    return _SPHERE_DRAG[key]


_ROD_U = np.linspace(-1, 1, 241)


def rod_layouts(style, dx, dy):
    """Stäbe als Zylinder (Achse in der Bildebene, Richtungen dx, dy: Arrays, ein Eintrag je Stab), vektorisiert ->
    (Breitenanteil, Versatz in Stabbreiten zur Lichtseite), je Array Stab × Schicht in der Reihenfolge von
    rod_levels(style); leere Schicht -> 0, 0. Exakt dieselbe Rechnung wie früher je Stab (kein Raster über Winkel)."""
    dx, dy = np.asarray(dx, float), np.asarray(dy, float)
    n_ = np.hypot(dx, dy)
    n_ = np.where(n_ != 0, n_, 1.0)
    nx, ny = -dy / n_, dx / n_
    flip = np.where(nx * LIGHT[0] + ny * LIGHT[1] < 0, -1.0, 1.0)
    nx, ny = nx * flip, ny * flip
    u = _ROD_U
    w = np.sqrt(1 - u ** 2)
    ndl, ndh = _fields(style, u * nx[:, None], u * ny[:, None], w)
    lev = rod_levels(style)
    td = np.array([t for k, t, _ in lev if k == "d"])
    ts = np.array([t for k, t, _ in lev if k == "s"])
    m = np.concatenate([ndl[:, None, :] >= td[None, :, None], ndh[:, None, :] >= ts[None, :, None]], axis=1)
    hit = m.any(axis=2)
    u1 = u[m.argmax(axis=2)]                                     # erste und letzte Stützstelle der Schicht
    u2 = u[len(u) - 1 - m[:, :, ::-1].argmax(axis=2)]
    return np.where(hit, (u2 - u1) / 2, 0.0), np.where(hit, (u1 + u2) / 4, 0.0)


def rod_levels(style):
    """Schichten eines Stabs: [(Art, Schwelle, Wert)] – gleiche Helligkeitsstufen wie die Kugeln, gröber."""
    sp = SHADE[style]
    out = [("d", j / sp["nr"], sp["ka"] + sp["kd"] * (j + 0.5) / sp["nr"]) for j in range(sp["nr"])]
    out[0] = ("d", -1.0, out[0][2])                              # ganze Breite
    return out + [("s", lev, spec_val(sp, lev)) for lev in (SPEC_LEVELS if sp["ks"] > 0 else ())]


def shade_color(base, kind, val, style, fog=0.0):
    """Farbe einer Schicht: Grundfarbe × Helligkeit, Glanz = Helligkeit am Glanzpunkt + Weißanteil; dann Tiefe."""
    b = np.array(to_rgb(base))
    if kind == "d":
        c = b * val
    elif SHADE[style].get("ibo"):
        c = b * SHADE[style]["d_spec"] + val
    else:
        sp = SHADE[style]
        L, H = _light3(style)
        c = b * (sp["ka"] + sp["kd"] * float(np.dot(L, H))) + val
    c = np.clip(c, 0, 1)
    return tuple(np.clip(c + (1 - c) * fog, 0, 1))


ROD_W = {"ballstick": 0.2, "depth": 0.2, "cartoon": 0.17,      # Stabdicke (Å) wie in den Vorlagen
         "iboview": 2 * ORB.IBO_ROD_R * ORB.BOHR}
BALL_R = {"ballstick": 0.45, "depth": 0.45, "cartoon": 0.6}     # Kugelradius = Faktor × kovalenter Radius
BALL_RMIN = {"cartoon": 0.24, "depth": 0.21}                    # kleinster Radius (H), sonst 0.2 Å
BALL_SQRT = ("cartoon",)                      # Radius wächst nur mit √(kovalenter Radius): Cl, Br, Metalle nicht riesig
ROD_INNER = {"cartoon": 0.62}                                   # Kern des Stabs (Anteil der Breite), Rest = Umriss
PERSPECTIVE = {"cartoon": 0.07}                                 # Kugeln je Å näher am Betrachter größer


def ball_radius(el, style="ballstick"):
    """Kugelradius im Kugel-Stab-Modell (Å): proportional zum kovalenten Radius, H nicht zu klein."""
    if style == "iboview":
        return ORB.ibo_radius(el)
    cov = COV.get(el, 0.76)
    if style in BALL_SQRT:
        cov = 0.76 * math.sqrt(cov / 0.76)                    # C unverändert
    return max(BALL_RMIN.get(style, 0.2), BALL_R.get(style, 0.45) * cov)


def fogged(color, fog):
    c = np.array(to_rgb(color))
    return tuple(np.clip(c + (1 - c) * fog, 0, 1))


def shade_layers(it, n, shift=0.55, smin=0.25):
    """Polygone der Schattierungsschichten (äußere zuerst). Jede Schicht ist die verkleinerte Ellipse, zum Licht
    verschoben, aber immer ganz innerhalb des Umrisses (Abstand in der Metrik der Ellipse ≤ 1 − s)."""
    a, b = it["w"] / 2, it["h"] / 2
    th = math.radians(it["ang"])
    u = LIGHT[0] * math.cos(th) + LIGHT[1] * math.sin(th)
    v = -LIGHT[0] * math.sin(th) + LIGHT[1] * math.cos(th)
    nrm = math.sqrt((u / a) ** 2 + (v / b) ** 2) or 1.0
    verts = []
    for s in np.linspace(1.0, smin, n):
        d = (1 - s) * shift / nrm
        verts.append(_ellipse_verts(it["x"] + LIGHT[0] * d, it["y"] + LIGHT[1] * d, it["w"] * s, it["h"] * s,
                                    it["ang"]))
    return verts


def _radius_along(it, dx, dy):
    """Radius der projizierten Ellipse in Richtung (dx, dy)."""
    n = math.hypot(dx, dy) or 1.0
    th = math.radians(it["ang"])
    u = (dx * math.cos(th) + dy * math.sin(th)) / n
    v = (-dx * math.sin(th) + dy * math.cos(th)) / n
    a, b = it["w"] / 2, it["h"] / 2
    return 1.0 / math.sqrt((u / a) ** 2 + (v / b) ** 2)


def label_shown(a, o):
    """Label eines Atoms: Standard alle Nicht-H-Atome (H nur mit „H-Labels“), je Atom umschaltbar."""
    if not o.get("labels", True):
        return False
    over = (o.get("label_on") or {}).get(a["key"])
    if over is not None:
        return bool(over)
    if a["key"] in (o.get("wire") or ()):                     # Drahtmodell-Gruppen: standardmäßig ohne Label
        return False
    if o.get("label_mode") == "hetero" and a["el"] == "C":
        return False
    return a["el"] not in ("H", "D") or bool(o.get("h_labels"))


def wire_color(color):
    """Linienfarbe im Drahtmodell: Elementfarbe, sehr helle Farben (H) grau, damit sie auf Weiß sichtbar bleiben."""
    r, g, b = to_rgb(color)
    return "#9a9a9a" if 0.299 * r + 0.587 * g + 0.114 * b > 0.85 else color


def _half(xs, ys, half, overlap=0.0):
    """Hälfte einer Bindung (0 = zum ersten Atom, 1 = zum zweiten); overlap (Anteil der Länge) über die Mitte hinaus,
    damit zwischen zwei Stabhälften keine Naht sichtbar ist."""
    f = 0.5 + overlap if half == 0 else 0.5 - overlap
    xm, ym = xs[0] + f * (xs[1] - xs[0]), ys[0] + f * (ys[1] - ys[0])
    return ([xs[0], xm], [ys[0], ym]) if half == 0 else ([xm, xs[1]], [ym, ys[1]])


def _label_list(labels, n=8):
    """Atomlabels für Hinweise: bis n einzeln, sonst die ersten n und die Zahl der übrigen."""
    return join_en(list(labels)) if len(labels) <= n else ", ".join(labels[:n]) + f" and {len(labels) - n} more"


def join_en(items):
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


# ---------------------------------------------------------------------------- Packung (Paket C 1.2.0)
# van-der-Waals-Radien nach Bondi (J. Phys. Chem. 1964, 68, 441); Elemente ohne Wert dort bekommen keinen Vorschlag
BONDI = {"H": 1.20, "C": 1.70, "N": 1.55, "O": 1.52, "F": 1.47, "Si": 2.10, "P": 1.80, "S": 1.80, "Cl": 1.75,
         "Se": 1.90, "Br": 1.85, "I": 1.98}
BONDI_REF = "A. Bondi, J. Phys. Chem. 1964, 68, 441–451"
PACK_AXES = {"a": (0, 1), "b": (1, 2), "c": (2, 0)}       # Blickachse -> (Achse zum Betrachter, Achse nach rechts)
PACK_COLOR = "#1764e8"
PACK_DEFAULT = dict(on=False, axis="a", rule="centroid", h=False, si=False, tol=0.0, heavy=True, cg=4.0, ang=10.0,
                    color=PACK_COLOR, shown=[])
# Pulverdiffraktogramm (1.2.0; Rechnung in core/pxrd.py): je Struktur `entry["pxrd"]`
PXRD_DEFAULT = dict(file=None, anode="Cu", ka2=True, fwhm=0.10, eta=0.5, auto=True, lo=5.0, hi=50.0, zero=0.0,
                    stack=True, ticks=True, c_meas="#222222", c_calc=PACK_COLOR, si=False)
PXRD_STEP = 0.01                      # Raster der Rechnung [° 2θ]
PXRD_RANGE = (3.0, 50.0)              # 2θ-Bereich ohne Messung
_OFFS27 = [np.array(o, float) for o in itertools.product((-1, 0, 1), repeat=3)]


def _snap24(v):
    """Translation auf ein Vielfaches von 1/24 einrasten (alle kristallographischen Translationen: 1/2, 1/3, 1/4, 1/6,
    1/8, 1/12); andere Werte (Ursprungsverschiebung) bleiben exakt. Auch alte Projekte mit 0.3333 werden 1/3."""
    s = round(float(v) * 24) / 24
    return (s if abs(s - float(v)) < 1e-3 else float(v)) + 0.0


def g_key(G):
    """Operation (R, t) -> Liste (speicherbar, Vergleich über tr_key)."""
    return [int(v) for v in np.asarray(G[0]).ravel()] + [_snap24(v) for v in G[1]]


def g_of(k):
    return np.array(k[:9], int).reshape(3, 3), np.array([_snap24(v) for v in k[9:12]], float)


def axis_view(S, axis):
    """Blick entlang der Zellachse `axis` (sie zeigt zum Betrachter), die zyklisch nächste nach rechts."""
    i, j = PACK_AXES[axis]
    z = S.M[:, i] / np.linalg.norm(S.M[:, i])
    x = S.M[:, j] - z * float(S.M[:, j] @ z)
    x /= np.linalg.norm(x)
    return np.array([x, np.cross(z, x), z])


def cell_edges(S):
    """12 Zellkanten (kartesisch) und die Enden der Achsen a, b, c vom Ursprung."""
    C = {c: S.M @ np.array(c, float) for c in itertools.product((0, 1), repeat=3)}
    edges = [(C[p], C[q]) for p in C for q in C if p < q and sum(abs(u - v) for u, v in zip(p, q)) == 1]
    return edges, {"a": (C[(0, 0, 0)], C[(1, 0, 0)]), "b": (C[(0, 0, 0)], C[(0, 1, 0)]),
                   "c": (C[(0, 0, 0)], C[(0, 0, 1)])}


class PackMol:
    """Inhalt der Elementarzelle mit der Schnittstelle von Molecule (für XrayFigure/project): je Fragment des
    vervollständigten Moleküls und Symmetrieoperation eine Kopie, ganzzahlig verschoben nach der Regel – „centroid“:
    ganze Moleküle, deren Schwerpunkt in der Zelle liegt; „touch“: ganze Moleküle mit mindestens einem Atom in der Zelle.
    Gleiche Lage (Molekül auf einem Symmetrieelement) zählt einmal. extra: weitere Kopien [(Fragment, G)] (Partner
    gezeigter Abstände). Polymere: der Abbruch von Molecule (max_factor) gilt weiter (truncated)."""

    def __init__(self, mol, rule="centroid", hidden=(), extra=()):
        S = self.S = mol.S
        self.base, self.ops, self.truncated = mol, {}, mol.truncated
        self.atoms, self.bonds, self.fragments, self._cent = [], [], [], []
        self._nbrs = None
        for fi, fr in enumerate(mol.fragments):
            if fi in hidden:
                continue
            F0 = np.array([mol.atoms[k]["frac"] for k in fr["atoms"]])
            for op in S.ops:
                Fg = F0 @ op[0].T + op[1]
                base = -np.floor(Fg.mean(axis=0) + 1e-9)
                if rule == "touch":
                    shifts = [base + o for o in _OFFS27
                              if (((Fg + base + o) >= -1e-6) & ((Fg + base + o) <= 1 + 1e-6)).all(axis=1).any()]
                else:
                    shifts = [base]
                for sh in shifts:
                    self.add(fi, (op[0], op[1] + sh))
        for fi, G in extra:
            if fi not in hidden:
                self.add(fi, G)
        self.bonds = sorted(self.bonds)

    def add(self, fi, G):
        """Kopie des Fragments fi unter G (relativ zum vervollständigten Molekül) -> Index der Kopie (vorhanden: alt)."""
        mol, S = self.base, self.S
        fr = mol.fragments[fi]
        c = np.mean([apply(G, mol.atoms[k]["frac"]) for k in fr["atoms"]], axis=0)
        for ci, (fj, cj) in enumerate(self._cent):
            if fj == fi and np.linalg.norm(S.M @ (c - cj)) < 0.05:
                return ci
        ci = len(self.fragments)
        self._cent.append((fi, c))
        Rc = S.M @ G[0] @ np.linalg.inv(S.M)
        idx = {}
        for k in fr["atoms"]:
            a = mol.atoms[k]
            Tt = compose(G, a["T"])
            frac = apply(G, a["frac"])
            idx[k] = len(self.atoms)
            self.atoms.append(dict(asu=a["asu"], label=a["label"], el=a["el"], T=Tt, frac=frac, xyz=S.cart(frac),
                                   U=None if a["U"] is None else Rc @ a["U"] @ Rc.T, uiso=a["uiso"], part=a["part"],
                                   generated=not is_identity(Tt), sym="", opkey="",
                                   key=a["label"] + ("" if is_identity(Tt) else "|" + op_string(Tt)), frag=ci, base=k,
                                   G=g_key(G)))
        for p, q in mol.bonds:
            if p in idx and q in idx:
                self.bonds.append((min(idx[p], idx[q]), max(idx[p], idx[q])))
        self.fragments.append(dict(atoms=list(idx.values()), formula=fr["formula"],
                                   kind=fr["kind"] if fr["kind"] != "molecule" else "main", name=fr.get("name", ""),
                                   base=fi, G=g_key(G)))
        self._nbrs = None
        return ci

    neighbors = Molecule.neighbors
    find_key = Molecule.find_key

def _plane(P):
    """Schwerpunkt, Normale und RMS-Abweichung einer Ebene durch die Punkte P."""
    c = P.mean(axis=0)
    _, sv, vt = np.linalg.svd(P - c)
    return c, vt[2], float(sv[2] / math.sqrt(len(P)))


def mol_rings(mol, max_rms=0.1):
    """Ebene Ringe (5–7 Nicht-H-Atome, RMS-Abweichung von der Ebene < max_rms Å) aller Fragmente -> [Atomindizes]
    in fester Reihenfolge (Cg1, Cg2 …)."""
    nb = mol.neighbors()
    heavy = {k for k, a in enumerate(mol.atoms) if a["el"] not in ("H", "D")}
    found, out = set(), []

    def walk(path):
        last = path[-1]
        for y in nb[last]:
            if y not in heavy or y < path[0]:
                continue
            if y == path[0] and len(path) >= 5:
                key = frozenset(path)
                if key not in found:
                    found.add(key)
                    out.append(list(path))
            elif y not in path and len(path) < 7:
                walk(path + [y])
    for s0 in sorted(heavy):
        walk([s0])
    out = [r for r in out if _plane(np.array([mol.atoms[k]["xyz"] for k in r]))[2] < max_rms]
    # Ring ohne Sehne (kleinster Ring): enthält kein anderer gefundener Ring nur eine Teilmenge plus Sehne
    out = [r for r in out if not any(set(q) < set(r) for q in out)]
    return sorted(out, key=lambda r: (mol.atoms[r[0]].get("frag", 0), min(r)))


def contact_geom(mol, c, rings=None, ang_tol=10.0):
    """Abstand eines gespeicherten Kontakts -> dict(p1, p2 (kartesisch, ohne Zellverschiebung), d, angle, slip, value,
    unit) oder None (Atome fehlen, z. B. andere Fehlordnung). kind „atoms“: Atom–Atom; „cent“: Ringschwerpunkte (mit
    Versatz = Abstand in der Ebene des ersten Rings); „plane“: Abstand Cg2 zur mittleren Ebene von Ring 1, nur wenn
    die Ebenen innerhalb ang_tol parallel sind, sonst nur der Winkel (value = None)."""
    S = mol.S
    ia = [mol.find_key(k) for k in c["a"]]
    ib = [mol.find_key(k) for k in c["b"]]
    if None in ia or None in ib or not ia or not ib:
        return None
    Ga, Gb = g_of(c["ga"]), g_of(c["gb"])
    Pa = np.array([S.cart(apply(Ga, mol.atoms[k]["frac"])) for k in ia])
    Pb = np.array([S.cart(apply(Gb, mol.atoms[k]["frac"])) for k in ib])
    if c["kind"] == "atoms":
        d = float(np.linalg.norm(Pa[0] - Pb[0]))
        return dict(p1=Pa[0], p2=Pb[0], d=d, value=d, angle=None, slip=None)
    c1, n1, _ = _plane(Pa)
    c2, n2, _ = _plane(Pb)
    v = c2 - c1
    d = float(np.linalg.norm(v))
    ang = math.degrees(math.acos(min(1.0, abs(float(n1 @ n2)))))
    perp = abs(float(v @ n1))
    slip = math.sqrt(max(0.0, d * d - perp * perp))
    if c["kind"] == "cent":
        return dict(p1=c1, p2=c2, d=d, value=d, angle=ang, slip=slip, c1=c1, c2=c2)
    if ang <= ang_tol:
        foot = c1 + n1 * float(v @ n1)
        return dict(p1=c1, p2=foot, d=perp, value=perp, angle=ang, slip=slip, c1=c1, c2=c2)
    return dict(p1=c1, p2=c2, d=d, value=None, angle=ang, slip=slip, c1=c1, c2=c2)


def contact_id(c):
    ga, gb = g_key(g_of(c["ga"])), g_key(g_of(c["gb"]))        # alte Projekte (0.3333) = neue Vorschläge (1/3)
    return f"{c['kind']}:{','.join(c['a'])}@{ga}:{','.join(c['b'])}@{gb}"


def _site_key(asu, F):
    """Atommenge (ASU-Index, Lage) -> sortiertes Tupel; gleiche Lage = gleicher Schlüssel. Raster 0.001 mit Versatz
    0.2371, damit Koordinaten aus der CIF (4–5 Stellen, z. B. 0.1235) nie auf einer Rundungsgrenze liegen."""
    q = np.rint(np.asarray(F, float) * 1000 + 0.2371).astype(int)
    return tuple(sorted(zip((int(i) for i in asu), map(tuple, q.tolist()))))


def _pair_key(S, A, B):
    """Kanonischer Schlüssel eines Paars von Atommengen A, B (je (ASU-Indizes, frac N×3)): gleich für alle symmetrisch
    gleichen Paare (Operation der CIF + Gittertranslation, auch vertauscht). Ein Nachbar ist damit durch seine
    Atommenge bestimmt, nicht durch die Operation (Moleküle auf Symmetrieelementen: G und G∘h geben dasselbe Paar)."""
    best = None
    for R, t in S.ops:
        X, Y = A[1] @ R.T + t, B[1] @ R.T + t
        for (ia, P), (ib, Q) in (((A[0], X), (B[0], Y)), ((B[0], Y), (A[0], X))):
            sh = -np.floor(P.mean(axis=0) + 1e-6)
            k = (_site_key(ia, P + sh), _site_key(ib, Q + sh))
            if best is None or k < best:
                best = k
    return best


def contact_suggestions(mol, tol=0.0, heavy_only=True, cg_max=4.0, ang_tol=10.0, hidden=()):
    """Vorschläge zwischen Molekülen (Kopien je Symmetrieoperation und Translation ±1 um das jeweilige Fragment):
    je Molekülpaar der kürzeste Atom-Atom-Kontakt mit d ≤ r_vdW(1) + r_vdW(2) + tol (Bondi; Elemente ohne Radius
    entfallen, wahlweise ohne H) und je Ringpaar mit Cg···Cg ≤ cg_max der Schwerpunktabstand und der Ebenenabstand
    (nur parallel innerhalb ang_tol, sonst Winkel). Symmetrisch gleiche Paare einmal. -> [dict(kind, a, ga, b, gb,
    d, …)] nach d."""
    S = mol.S
    frs = [fi for fi in range(len(mol.fragments)) if fi not in hidden]
    rings = mol_rings(mol)
    data = {}
    for fi in frs:
        ks = mol.fragments[fi]["atoms"]
        F = np.array([mol.atoms[k]["frac"] for k in ks])
        r = np.array([BONDI.get(mol.atoms[k]["el"], np.nan) for k in ks])
        ok = np.isfinite(r) & ((not heavy_only) | np.array([mol.atoms[k]["el"] not in ("H", "D") for k in ks]))
        data[fi] = (ks, F, r, ok, [rg for rg in rings if mol.atoms[rg[0]].get("frag") == fi])
    asu = {fi: [mol.atoms[k]["asu"] for k in data[fi][0]] for fi in frs}
    own = {_site_key(asu[fi], data[fi][1]) for fi in frs}
    out, seen = [], set()
    I = g_key(IDENT)
    for f1 in frs:
        ks1, F1, r1, ok1, rg1 = data[f1]
        P1 = F1 @ S.M.T
        c1 = F1.mean(axis=0)
        ext1 = float(np.max(np.linalg.norm(P1 - P1.mean(axis=0), axis=1)))
        for f2 in frs:
            ks2, F2, r2, ok2, rg2 = data[f2]
            for op in S.ops:
                F2g = F2 @ op[0].T + op[1]
                base = np.rint(c1 - F2g.mean(axis=0))
                for o in _OFFS27:
                    G = (op[0], op[1] + base + o)
                    Fb = F2g + base + o
                    P2 = Fb @ S.M.T
                    ext2 = float(np.max(np.linalg.norm(P2 - P2.mean(axis=0), axis=1)))
                    if np.linalg.norm(P1.mean(axis=0) - P2.mean(axis=0)) > ext1 + ext2 + max(cg_max, 4.5):
                        continue
                    if _site_key(asu[f2], Fb) in own:          # Bild eines Moleküls auf sich selbst (Platzsymmetrie)
                        continue
                    D = np.linalg.norm(P1[:, None, :] - P2[None, :, :], axis=2)
                    crit = (D - (r1[:, None] + r2[None, :]) <= tol) & ok1[:, None] & ok2[None, :]
                    cands = []
                    if crit.any():
                        i, j = np.unravel_index(np.where(crit, D, np.inf).argmin(), D.shape)
                        # je Molekülpaar ein Atomkontakt: Schlüssel aus beiden ganzen Atommengen
                        sides = ((asu[f1], F1), (asu[f2], Fb))
                        cands.append((sides, dict(kind="atoms", a=[mol.atoms[ks1[i]]["key"]],
                                                  b=[mol.atoms[ks2[j]]["key"]], d=float(D[i, j]),
                                                  rvdw=float(r1[i] + r2[j]))))
                    for ra in rg1:
                        for rb in rg2:
                            ca = np.mean([mol.atoms[k]["xyz"] for k in ra], axis=0)
                            Frb = np.array([apply(G, mol.atoms[k]["frac"]) for k in rb])
                            if np.linalg.norm(ca - S.cart(Frb.mean(axis=0))) <= cg_max:
                                sides = (([mol.atoms[k]["asu"] for k in ra], np.array([mol.atoms[k]["frac"] for k in ra])),
                                         ([mol.atoms[k]["asu"] for k in rb], Frb))
                                for kind in ("cent", "plane"):
                                    cands.append((sides, dict(kind=kind, a=[mol.atoms[k]["key"] for k in ra],
                                                              b=[mol.atoms[k]["key"] for k in rb])))
                    # symmetrisch gleiche Paare (G, G⁻¹, Platzsymmetrie beider Seiten) einmal: Schlüssel aus den Atommengen
                    for sides, c in cands:
                        sig = (c["kind"], _pair_key(S, *sides))
                        if sig in seen:
                            continue
                        seen.add(sig)
                        c.update(ga=I, gb=g_key(G))
                        geo = contact_geom(mol, c, ang_tol=ang_tol)
                        c.update(d=geo["d"], value=geo["value"], angle=geo["angle"], slip=geo["slip"])
                        out.append(c)
    return sorted(out, key=lambda c: ({"atoms": 0, "cent": 1, "plane": 2}[c["kind"]], c["d"]))


def ring_defs(mol, rings):
    """Cg-Nummern der Ringe -> (Nummer je Ring, Bezugsoperation T_R je Ring, [(Nummer, Ring-Index des Vertreters)]).
    Ein Ring, dessen Atome alle unter derselben Operation T erzeugt sind, gilt als Bild des Rings der CIF-Atome
    (T_R = T, Definition mit den Labels ohne Code); symmetrisch gleiche Ringe des Moleküls teilen so eine Nummer. Ein Ring
    auf einem Symmetrieelement (Atome unter verschiedenen Operationen) behält T_R = Identität und nennt die erzeugten
    Atome mit ihrem Code (`ring_atoms`)."""
    nums, TR, defs, by_def = [], [], [], {}
    for i, r in enumerate(rings):
        Ts = {tr_key(mol.atoms[k]["T"]) for k in r}
        T = mol.atoms[r[0]]["T"] if len(Ts) == 1 else IDENT
        key = tuple(sorted(ring_atoms(mol, r, T)))
        if key not in by_def:
            by_def[key] = len(defs) + 1
            defs.append((by_def[key], i))
        nums.append(by_def[key])
        TR.append(T)
    return nums, TR, defs


def ring_atoms(mol, r, T):
    """Atomnamen eines Rings relativ zu seiner Bezugsoperation T (gleiche Operation: Label allein, sonst mit Code)."""
    return [mol.atoms[k]["label"] if tr_key(mol.atoms[k]["T"]) == tr_key(T) else atom_name(mol.atoms[k]) for k in r]


def contact_names(mol, contacts, rings):
    """Namen der Kontakte und Symmetriecodes wie in SI-Tabellen: „C5···C12ⁱⁱ“, „Cg1···Cg1ⁱⁱ“. Der erste Partner steht
    an der Lage der CIF-Atome (ohne Code), der Code des zweiten ist relativ dazu: (Ga∘T_a)⁻¹∘(Gb∘T_b) mit der Operation
    der Kopie G und der Erzeugung des Atoms bzw. Rings im Molekül T. Eine Nummerierung für alles: die Codes der
    erzeugten Atome des Moleküls (mol.ops, Bild und Parametertabellen) behalten ihre Ziffern, neue folgen danach
    -> ([Name], [(Ziffer, Operation)] der benutzten Codes, [Operation je Kontakt, "x, y, z" ohne])."""
    codes = dict(getattr(mol, "ops", None) or {})
    names, ops, used = [], [], set()
    nums, TR, _ = ring_defs(mol, rings)
    ring_ix = {frozenset(mol.atoms[k]["key"] for k in r): i for i, r in enumerate(rings)}

    def code(c, Ta, Tb):
        G = compose(inverse(compose(g_of(c["ga"]), Ta)), compose(g_of(c["gb"]), Tb))
        ops.append(op_string(G) if not is_identity(G) else "x, y, z")
        if is_identity(G):
            return ""
        key = op_string(G)
        if key not in codes:
            codes[key] = roman(len(codes))
        used.add(key)
        return codes[key].translate(SUP)
    for c in contacts:
        if c["kind"] == "atoms":
            a, b = (mol.atoms[mol.find_key(x[0])] for x in (c["a"], c["b"]))
            names.append(f"{a['label']}···{b['label']}{code(c, a['T'], b['T'])}")
        else:
            ia, ib = ring_ix.get(frozenset(c["a"])), ring_ix.get(frozenset(c["b"]))
            if ia is None or ib is None:
                names.append("Cg?···Cg?")
                ops.append("")
                continue
            for ix in (ia, ib):                       # Codes in der Cg-Definition eines Rings auf einem Symmetrieelement
                used.update(mol.atoms[k].get("opkey") for k in rings[ix]
                            if mol.atoms[k].get("opkey") and tr_key(mol.atoms[k]["T"]) != tr_key(TR[ix]))
            names.append(f"Cg{nums[ia]}···Cg{nums[ib]}{code(c, TR[ia], TR[ib])}")
    return names, [(r, op) for op, r in codes.items() if op in used], ops


def cg_definitions(mol, rings, contacts):
    """„Cg1: centroid of C1, C2, …“ für die Ringe der gezeigten Kontakte (Nummern wie contact_names)."""
    nums, TR, defs = ring_defs(mol, rings)
    keys = [frozenset(mol.atoms[k]["key"] for k in r) for r in rings]
    want = {nums[i] for c in contacts if c["kind"] != "atoms" for i, kk in enumerate(keys)
            if kk in (frozenset(c["a"]), frozenset(c["b"]))}
    return [(n, ", ".join(ring_atoms(mol, rings[i], TR[i]))) for n, i in defs if n in want]


def label_pt(cfg, own=None):
    """Größe der Atomlabels: eigene des Tabs (0 = Textformat), im Bildstil der SI in dessen Grenzen."""
    lo, hi = cfg.get("label_range") or (0, math.inf)
    return min(max(own or cfg["labels"]["font_size"], lo), hi)


class XrayFigure:
    """ORTEP-Abbildung eines Moleküls. Schnittstelle wie core.Figure, soweit Tab/Export sie brauchen
    (fig, ax, cfg, ann_items, axes_items, current_layout, export). Labels: Versatz in Punkten zum Atom,
    damit sie beim Drehen mitwandern; gespeicherte Versätze werden vor der automatischen Platzierung reserviert."""

    def __init__(self, cfg, mol, R, opts, layout, fig, selection=(), zoom=1.0, pan=(0.0, 0.0), ext=None):
        self.cfg, self.mol, self.opts, self.layout = cfg, mol, opts, layout or {}
        self.R = orthonormalize(R)
        self.zoom, self.pan = float(zoom), [float(pan[0]), float(pan[1])]
        self.selection = list(selection)
        fig.clear()
        fig.set_size_inches(cfg["figsize_in"], forward=False)
        self.bg_face, self.bg_transparent, self.bg_show = bg_parts(opts.get("bg", "white"))
        fig.set_facecolor(self.bg_show)                       # transparent: Vorschau weiß
        self.fig = fig
        self.ax = fig.add_axes([0, 0, 1, 1])
        self.ax.set_axis_off()
        self.axes_items, self.ann_items, self.curves = {}, {}, []
        self.k = chi2_scale(opts.get("prob", 50) / 100)
        wire = set(opts.get("wire") or ())
        self.wire = {k for k, a in enumerate(mol.atoms) if a["key"] in wire}
        self.show = self._visible()
        pts = np.array([mol.atoms[i]["xyz"] for i in self.show]) if self.show else np.zeros((1, 3))
        self.center = pts.mean(axis=0)
        self.rmax = float(np.max(np.linalg.norm(pts - self.center, axis=1))) + 1.0
        sc = cfg.get("scale", 1.0)
        self.style = opts.get("style", "mercury")
        self.ball = self.style in BALL_STYLES
        # Bindungsdicke in Å (Mercury: Zylinder); Kugel-Stab: kräftige Stäbe
        # Kugel-Stab: Stabdicke des Stils, mit „Bindungsdicke“ relativ zum Standard des Tabs skaliert
        self.bond_w = ROD_W[self.style] * float(opts.get("rod_scale", 1.0)) if self.ball \
            else float(opts.get("bond_w", 0.08))
        self.rods = None                                         # Kugel-Stab: Schichten aller Stabhälften (_build_rods)
        self.atom_rods = {}                                      # Kugel-Stab: Atom -> [LineCollection seiner Stabhälften]
        self.atom_rods_over = {}                                 # IboView: Stabhälften vor ihrem Atom
        self.sphere_tr = {}                                      # Kugel-Stab: Atom -> Transform der Einheitskugel
        self.lw_edge = max(0.4, 0.6 * sc)
        self.atom_art, self.bond_art, self.sel_art, self.bond_lines = {}, [], [], {}
        self.elem_lab = {}
        self.extra_art = []                                      # weitere Texte über den Atomen, beim Drehen mit gezeichnet
        self.auto_pos = {}
        self.orb, self.orb_art = opts.get("orbital"), None      # Orbital (elucida.core.orbitals): Bild über den Atomen
        self.scene = self._project()
        # Maßstab aus der Ausdehnung in der aktuellen Ansicht (beim Drehen bleibt er fest, nach dem Loslassen
        # passt das Neuzeichnen ihn an)
        self._fit_ext(ext)
        self._limits()
        self.lw_bond = max(0.6, self.bond_w * self.pt_per_A())
        self.lw_wire = max(0.7, 0.4 * self.lw_bond)
        if opts.get("bare"):                                   # nur für die Grafikkarte: Lagen und Stäbe, nichts von matplotlib
            self.order = []
            if self.style == "iboview":
                self.rods = dict(specs=self._ibo_rod_specs([(n, a, b) for n, (a, b, _) in enumerate(self.scene["bonds"])]))
            return
        self._build()
        self._attach_orbital()
        self._footnote()
        self._labels()
        from elucida.app import canvas_theme as CANVAS
        CANVAS.own_colors(fig.canvas, self)

    # -- Dunkler Canvas -------------------------------------------------------------------------
    dark = False                                                 # am Bildschirm: Atome und Flächen behalten ihr Licht, Grund schwarz

    def screen(self, dark):
        """Farben für den dunklen Canvas (nur Vorschau, `canvas_theme.own_colors`): Kugeln, Stäbe und Flächen behalten Farbe
        und Beleuchtung, nach hinten werden sie dunkler statt heller, sehr dunkle Elementfarben etwas heller; Linien, Labels,
        Umrisse und Maße kehren sich um. dark=False stellt genau die hellen Farben wieder her. -> False: Abbildung
        geleert, der Canvas zeigt etwas anderes."""
        if self.ax not in self.fig.axes:
            if self.dark:
                self.dark = False
                self._screen_colors.restore()
            return False
        sc = self.__dict__.setdefault("_screen_colors", None)
        if not dark:
            if self.dark:
                self.dark = False
                sc.restore()
                self._screen_colors = None
                self._place_rods()
            return True
        from elucida.app import canvas_theme as CANVAS
        new = not self.dark
        if new:
            self.dark, sc = True, CANVAS.ScreenColors()
            self._screen_colors = sc
            self._dark_atoms(sc)
        own = {id(p) for p, _ in self.atom_art.values()} if self.style != "cartoon" else set()
        own |= {id(a) for rods in self.atom_rods.values() for a in rods if self.style != "cartoon"}
        own |= {id(a) for a in self.atom_rods_over.values()}
        for k, t in self.elem_lab.items():                      # Symbole auf den Atomen: Licht wie ihr Atom, Rand schwarz
            if t not in sc:
                self._dark_symbol(sc, k, t)
        sc.rest(self.fig, own, halo=2.2 * self.cfg.get("scale", 1.0))
        if new:
            self._place_rods()
        return True

    def _lift(self, k):
        from elucida.app.canvas_theme import atom_lift
        colors, el = self.opts.get("colors") or {}, self.mol.atoms[k]["el"]
        return atom_lift(to_rgb(colors.get(el) or default_color(el, self.style)))

    def _dark_atoms(self, sc):
        """Füllfarben der Kugeln, Ellipsoide und (Kugel-Stab) Stäbe; die IboView-Stäbe färbt `_place_rods_ibo`."""
        if self.style == "cartoon" and not self.opts.get("cartoon_color"):
            return                                               # Strichzeichnung: ganz umgekehrt wie alle Linien
        by = self.scene["by_k"]
        for k, (p, _) in self.atom_art.items():
            if by[k].get("kind") == "wire":
                continue
            fog, lift = self._fog(by[k]["z"]) if self.style == "iboview" else 0.0, self._lift(k)

            def fill(f, fog=fog, lift=lift, k=k):
                f = np.array(f)
                if self.style == "iboview":                      # aus den Farben ohne Aufhellung
                    f[:, :3] = self._sphere_rgb(k)
                f[:, :3] = (f[:, :3] + (1 - f[:, :3]) * lift) * (1 - fog)
                return f
            sc.collection(p, fill)
        if self.rods is None or self.rods.get("ibo") or self.style == "cartoon":
            return
        for k, rods in self.atom_rods.items():                   # LineCollection: Farbe = Randfarbe
            lift = self._lift(k)
            for lc in rods:
                c = lc.get_colors().copy()
                new = c.copy()
                new[:, :3] += (1 - new[:, :3]) * lift
                lc.set_color(new)
                sc.keep(lc, lambda lc=lc, c=c: lc.set_color(c))

    def _sphere_rgb(self, k):
        colors, el = self.opts.get("colors") or {}, self.mol.atoms[k]["el"]
        return np.array([c for _, _, c in ORB.ibo_sphere_layers(colors.get(el) or default_color(el, self.style))], float)

    def _symbol_rgb(self, k, fog):
        """Farbe des Elementsymbols am dunklen Canvas (Rand schwarz)."""
        colors, el = self.opts.get("colors") or {}, self.mol.atoms[k]["el"]
        c = np.array(to_rgb(colors.get(el) or default_color(el, self.style))) * (1 - ORB.IBO_LABEL_DARK)
        return (c + (1 - c) * self._lift(k)) * (1 - fog)

    def _dark_symbol(self, sc, k, t):
        import matplotlib.patheffects as PE
        c, e = t.get_color(), t.get_path_effects()
        t.set_color(tuple(self._symbol_rgb(k, t._fog)))
        t.set_path_effects([PE.withStroke(linewidth=ORB.IBO_LABEL_EDGE * self._elem_fs(), foreground=(0, 0, 0))])
        sc.keep(t, lambda: (t.set_color(c), t.set_path_effects(e)))

    def _attach_orbital(self):
        if self.orb:
            self.orb_art = ORB.OrbitalImage(self.ax, self, self.orb)
            self.orb_art.set_zorder(45)                        # über allen Atomen, unter Auswahl und Labels
            self.ax.add_image(self.orb_art)
            self.order.append(self.orb_art)

    # -- Dieselbe Geometrie, andere Darstellung ------------------------------------------------
    VOLATILE = ("orbital", "labels", "h_labels", "label_on", "label_mode", "label_size", "label_color", "label_colors",
                "elem_labels", "ring_marks")

    @classmethod
    def geometry_key(cls, cfg, mol, opts):
        """Fingerabdruck von allem, woraus Kugeln und Stäbe entstehen; None: hier immer neu aufbauen (`renew`)."""
        if opts.get("style") != "iboview" or opts.get("wire") or opts.get("bare") or opts.get("label_arrows") or \
                cfg.get("text_over") or cfg.get("extra_labels"):                  # eigene Texte: nach dem Bauen eingesetzt
            return None
        try:                                                     # „_…“: Zielordner und Format des Exports, nicht das Bild
            return ORB.fingerprint(({k: v for k, v in cfg.items() if not k.startswith("_")}, {k: v for k, v in opts.items() if k not in cls.VOLATILE}, list(mol.bonds),
                                    [(a["key"], a["el"], a["xyz"], a.get("uiso"), a.get("frag")) for a in mol.atoms]))
        except TypeError:
            return None

    def renew(self, mol, R, opts, layout, selection=(), zoom=1.0, pan=(0.0, 0.0), ext=None):
        """Wie ein Neuaufbau mit diesen Angaben, aber ohne Kugeln und Stäbe neu anzulegen (gleiche `geometry_key`): Lagen,
        Aufhellung, Maßstab, Orbital, Elementsymbole, Auswahl und Labels. Ergibt dieselben Pixel (Selbsttest)."""
        self.screen(False)
        for a in [*self.ann_items.values(), *(e for _, e in self.sel_art), *self.elem_lab.values(), *self.extra_art]:
            a.remove()
        self.ann_items, self.sel_art, self.elem_lab, self.extra_art, self.auto_pos = {}, [], {}, [], {}
        self.mol, self.opts, self.layout, self.selection = mol, opts, layout or {}, list(selection)
        self.zoom, self.pan = float(zoom), [float(pan[0]), float(pan[1])]
        self.fig.set_size_inches(self.cfg["figsize_in"], forward=False)
        old, self.orb = self.orb, opts.get("orbital")
        if self.orb_art is not None and self.orb:
            self.orb_art.orb, self.orb_art.renewed = self.orb, True
            if any(old[k] is not self.orb[k] and old[k] != self.orb[k] for k in ("vol", "iso", "plus", "minus", "alpha")):
                self.orb_art.outdated()
                ORB.drop(self.orb_art)
        elif self.orb_art is not None:
            ORB.drop(self.orb_art)
            self.orb_art.remove()
            self.orb_art = None
        self.R = orthonormalize(R)
        self.scene = self._project()
        self._fit_ext(ext)
        self._limits()
        self.lw_bond = max(0.6, self.bond_w * self.pt_per_A())
        self.lw_wire = max(0.7, 0.4 * self.lw_bond)
        colors = self.opts.get("colors") or {}
        for it in self.scene["atoms"]:                         # Aufhellung nach der Tiefe wie in _build
            rgb, fog = self._sphere_rgb(it["k"]), self._fog(it["z"])
            self.atom_art[it["k"]][0].set_facecolors(np.clip(rgb + (1 - rgb) * fog, 0, 1))
        if self.rods is not None and self.rods["specs"]:
            zb = {n: z for n, (_, _, z) in enumerate(self.scene["bonds"])}
            self.rods["fog"] = np.array([self._fog(zb.get(sp["bond"], 0.0)) for sp in self.rods["specs"]])
        self._rings()
        self._elem_labels(colors)
        self.set_view(R)                                       # nicht self.R: noch einmal orthonormiert wäre es in der letzten Stelle
        if self.orb_art is None:                               # anders, und das Orbital derselben Ansicht würde neu gerechnet
            self._attach_orbital()
        for a in self.order:
            a.set_animated(False)
        self._labels()

    def _fit_ext(self, ext):
        """Ausdehnung der aktuellen Ansicht oder der festgehaltene Maßstab."""
        self.ext = self.view_ext()
        if ext and len(ext) == 2:
            # festgehaltener Maßstab (keep_scale: nach dem Drehen); neu angepasst nur, wenn Atome
            # in der neuen Ansicht sonst aus dem Bild ragten (Rand 0.6 Å darf aufgebraucht werden) – dann gleichmäßig
            # vergrößert, bis die Ausdehnung samt Rand passt
            fixed = (float(ext[0]), float(ext[1]))
            if self._scale((self.ext[0] - 0.6, self.ext[1] - 0.6)) <= self._scale(fixed) * (1 + 1e-9):
                self.ext = fixed
            else:
                f = self._scale(self.ext) / self._scale(fixed)
                self.ext = (fixed[0] * f, fixed[1] * f)

    def view_ext(self):
        """Halbe Ausdehnung (Å) von Atomen und Orbitallappen in der aktuellen Ansicht, mit Rand."""
        xs = [it["x"] + s_ * max(it["w"], it["h"]) / 2 for it in self.scene["atoms"] for s_ in (-1, 1)] or [-1, 1]
        ys = [it["y"] + s_ * max(it["w"], it["h"]) / 2 for it in self.scene["atoms"] for s_ in (-1, 1)] or [-1, 1]
        for x_, y_ in self.orbital_outline():                  # Orbitallappen ganz im Bild
            xs.append(x_)
            ys.append(y_)
        return max(abs(min(xs)), abs(max(xs)), 0.5) + 0.6, max(abs(min(ys)), abs(max(ys)), 0.5) + 0.6

    # -- Orbital ----------------------------------------------------------------------------
    def orbital_outline(self):
        """Ecken der Orbitallappen (Bildkoordinaten, Å): Ausdehnung von |ψ| > iso in der aktuellen Ansicht."""
        if not self.orb:
            return []
        P = ORB.support_points(self.orb["vol"], self.orb["iso"])
        if not len(P):
            return []
        S = (P - self.center) @ self.R.T
        lo, hi = S[:, :2].min(axis=0), S[:, :2].max(axis=0)
        return [(lo[0], lo[1]), (hi[0], hi[1])]

    def occluders(self):
        """-> (Kugeln, Stäbe, zoff) der aktuellen Ansicht für `ORB.occluder_depth` (nur Zahlen, auch für den Hintergrund)."""
        sc = self.scene
        spheres = [(it["x"], it["y"], it["z"], it["w"] / 2) for it in sc["atoms"] if it.get("kind") != "wire"]
        rods = []
        if self.rods is not None and self.rods.get("ibo") and self.rods["specs"]:
            P0, P1, _ = self._ibo_seg_geometry()
            rods = [(*p0, *p1, s["r0"], s["r1"]) for p0, p1, s in zip(P0, P1, self.rods["specs"])]
        elif self.ball:
            r0 = self.bond_w / 2
            r1 = r0
            for a, b, _ in sc["bonds"]:
                A, B = sc["by_k"][a], sc["by_k"][b]
                xm, ym, zm = (A["x"] + B["x"]) / 2, (A["y"] + B["y"]) / 2, (A["z"] + B["z"]) / 2
                rods += [(A["x"], A["y"], A["z"], xm, ym, zm, r0, r1), (B["x"], B["y"], B["z"], xm, ym, zm, r0, r1)]
        return spheres, rods, float((self.R @ (self.center - sc["center"]))[2])

    # -- Szene ----------------------------------------------------------------------------
    def _visible(self):
        o, mol = self.opts, self.mol
        hidden = set(o.get("hidden_frags") or [])
        kinds = set(o.get("hide_kinds") or [])
        hidden_atoms = set(o.get("hidden_atoms") or [])
        nb = mol.neighbors()
        out = []
        for i, a in enumerate(mol.atoms):
            fr = a.get("frag")
            if fr in hidden or mol.fragments[fr]["kind"] in kinds or a["key"] in hidden_atoms:
                continue
            if a["el"] in ("H", "D"):
                if not o.get("show_h", True):
                    continue
                # H an Drahtmodell-Gruppen nur mit eigener Option
                if not o.get("wire_h") and nb[i] and all(j in self.wire for j in nb[i]):
                    continue
            out.append(i)
        return out

    def _scale(self, ext):
        """Å pro Zoll, damit die Ausdehnung ext (halbe Breite/Höhe in Å) ins Bild passt (ohne Zoom)."""
        W, H = self.cfg["figsize_in"]
        foot = 0.06 if self.mol.ops else 0.0                        # Platz für die Symmetrie-Fußnote
        return max(2 * ext[0] / W, 2 * ext[1] / (H * (1 - 2 * foot))) * 1.04

    def _limits(self):
        W, H = self.cfg["figsize_in"]
        s = self._scale(self.ext) / self.zoom                       # Å pro Zoll
        cx, cy = self.pan
        self.ax.set_xlim(cx - W * s / 2, cx + W * s / 2)
        self.ax.set_ylim(cy - H * s / 2, cy + H * s / 2)

    def pt_per_A(self):
        x0, x1 = self.ax.get_xlim()
        return 72.0 * self.cfg["figsize_in"][0] / (x1 - x0)

    def _project(self):
        scene = project(self.mol, self.R, self.k, set(self.show), h_radius=self.opts.get("h_radius", 0.09))
        # Projektion um den Schwerpunkt der gezeigten Atome (nicht aller), damit das Bild zentriert bleibt
        off = self.R @ (self.center - scene["center"])
        for it in scene["atoms"]:
            it["x"] -= off[0]
            it["y"] -= off[1]
            for c in range(len(it["curves"])):
                xs, ys = it["curves"][c]
                it["curves"][c] = (xs - off[0], ys - off[1])
        zc = float(np.mean([it["z"] for it in scene["atoms"]])) if scene["atoms"] else 0.0
        pers = PERSPECTIVE.get(self.style, 0.0)
        for it in scene["atoms"]:
            if it["k"] in self.wire:                       # Drahtmodell: kein Ellipsoid, kleiner Klickbereich
                it.update(w=0.24, h=0.24, ang=0.0, iso=True, kind="wire", curves=[])
            elif self.ball:                                # Kugel-Stab: Kugel nach Element, keine Hauptachsen
                r = ball_radius(self.mol.atoms[it["k"]]["el"], self.style) * float(self.opts.get("ball_scale", 1.0))
                r *= min(1.35, max(0.7, 1 + pers * (it["z"] - zc)))       # Perspektive (nur Cartoon)
                it.update(w=2 * r, h=2 * r, ang=0.0, iso=True, curves=[])
        scene["by_k"] = {it["k"]: it for it in scene["atoms"]}
        return scene

    def _bond_xy(self, a, b):
        A, B = self.scene["by_k"][a], self.scene["by_k"][b]
        if self.style == "cartoon" and a not in self.wire and b not in self.wire:
            # Strichzeichnung (Nutzerfeedback zur JOC-Vorlage): ein Stab je Bindung, an beiden Enden dort, wo seine
            # Oberfläche die Kugel in 3D verlässt – zum Betrachter liegt das innerhalb des Kugelumrisses, der Stab kommt
            # also sichtbar aus der Kugel; Reihenfolge nach Tiefe (über der hinteren, unter der vorderen Kugel)
            D = np.array([B["x"] - A["x"], B["y"] - A["y"], B["z"] - A["z"]], float)
            L = float(np.linalg.norm(D))
            r = self.bond_w / 2
            sa = math.sqrt(max((A["w"] / 2) ** 2 - r * r, 0.0))
            sb = math.sqrt(max((B["w"] / 2) ** 2 - r * r, 0.0))
            if L <= sa + sb or L == 0:
                return [np.nan, np.nan], [np.nan, np.nan]
            d = D / L
            return [A["x"] + d[0] * sa, B["x"] - d[0] * sb], [A["y"] + d[1] * sa, B["y"] - d[1] * sb]
        if self.ball and a not in self.wire and b not in self.wire:
            # Kugel-Stab: Stab von Mitte zu Mitte, die Kugel verdeckt das Ende (jede Hälfte liegt direkt unter ihrem
            # Atom, siehe _zorders) – sonst stehen die Ecken dicker Stäbe über den Kugelrand
            return [A["x"], B["x"]], [A["y"], B["y"]]
        dx, dy = B["x"] - A["x"], B["y"] - A["y"]
        L = math.hypot(dx, dy)
        if L == 0:                                     # Blick genau längs der Bindung: nichts von ihr zu sehen
            return [np.nan, np.nan], [np.nan, np.nan]
        ra = 0.0 if A.get("kind") == "wire" else _radius_along(A, dx, dy)
        rb = 0.0 if B.get("kind") == "wire" else _radius_along(B, -dx, -dy)
        if L <= ra + rb:
            return [np.nan, np.nan], [np.nan, np.nan]
        ux, uy = dx / L, dy / L
        return [A["x"] + ux * ra, B["x"] - ux * rb], [A["y"] + uy * ra, B["y"] - uy * rb]

    def _layers(self, it):
        """Polygone eines Atoms: Schattierungsschichten (Mercury) bzw. eine Fläche (flach), zuletzt der Umriss."""
        if it.get("kind") == "wire":
            return []
        base = _ellipse_verts(it["x"], it["y"], it["w"], it["h"], it["ang"])
        if self.style == "flat":
            return [base, base]
        if self.ball:
            r = it["w"] / 2
            c = np.array([it["x"], it["y"]])
            return [c + r * P for P, _, _ in sphere_unit_layers(self.style)] + [base]
        n = 6 if it.get("kind") == "H" else 12
        return shade_layers(it, n) + [base]

    def _fog(self, z):
        """Tiefe nach hinten heller (DEPTH_A/DEPTH_MAX) – derzeit in keinem Stil (FOG_STYLES; Kugel-Stab wie ORCA
        ohne Aufhellung)."""
        if self.style == "iboview":                       # wie IboView: ab der Mitte nach hinten zu Weiß
            return float(ORB.ibo_fog(z))
        if self.style not in FOG_STYLES:
            return 0.0
        return DEPTH_MAX * min(1.0, max(0.0, (self._zmax - z) / DEPTH_A))

    def _build_rods(self, bonds, colors):
        """Kugel-Stab: alle Schichten aller Stabhälften als Segmente, je Atom eine LineCollection (Hälften und
        Schichten in derselben Reihenfolge wie früher die Einzellinien). Die Segmente sind Sichten auf einen
        gemeinsamen Puffer, den _place_rods bei jeder Drehung in einem Rechenschritt neu füllt."""
        outline = SHADE[self.style]["outline"]
        levels = ([("o", None, None)] if outline else []) + rod_levels(self.style)
        per_atom = {}
        for i, (n, a, b) in enumerate(bonds):
            fog = self._fog(self.scene["bonds"][n][2])
            for half, k in ((0, a), (1, b)):
                el = self.mol.atoms[k]["el"]
                base = "white" if self.style == "cartoon" else colors.get(el) or default_color(el, self.style)
                for j, (kind, _, val) in enumerate(levels):
                    col_ = ((0, 0, 0) if self.style == "cartoon" else (0.15, 0.15, 0.15)) if kind == "o" \
                        else shade_color(base, kind, val, self.style, fog)
                    # nur innere Schichten überlappen in der Mitte: der Außenrand der oberen Hälfte endet genau dort,
                    # sonst bliebe über den hellen Schichten der anderen Hälfte eine Naht
                    per_atom.setdefault(k, []).append((i, half, j - (1 if outline else 0), 0.0 if j == 0 else 0.02,
                                                       col_))
        segs = [t for k in per_atom for t in per_atom[k]]
        buf = np.full((len(segs), 2, 2), np.nan)
        self.rods = dict(ab=[(a, b) for _, a, b in bonds], bond=np.array([t[0] for t in segs], int),
                         half=np.array([t[1] for t in segs], int), layer=np.array([t[2] for t in segs], int),
                         ov=np.array([t[3] for t in segs]), buf=buf, frac=np.zeros(len(segs)), slices={})
        pos = 0
        for k, lst in per_atom.items():
            sl = slice(pos, pos + len(lst))
            pos += len(lst)
            lc = LineCollection(list(buf[sl]), colors=[t[4] for t in lst], linewidths=0, capstyle="butt",
                                antialiaseds=True)
            self.ax.add_collection(lc, autolim=False)
            self.atom_rods[k] = [lc]
            self.rods["slices"][k] = sl
        # Segmente teilen sich den Puffer (Path übernimmt float-Arrays ohne Kopie); sonst jedes Mal neu setzen
        first = next(iter(self.atom_rods.values()), [None])[0]
        self.rods["inplace"] = first is not None and np.shares_memory(first.get_paths()[0].vertices, buf)
        self._place_rods()

    def _ibo_rod_specs(self, bonds):
        """Stäbe wie IboView: je Bindung n = ⌈Bindungsordnung⌉ Stäbe nebeneinander (Dicke 1.4/n, Abstand 0.7 Stabradien,
        Richtung zum nächsten nicht kollinearen Nachbarn), Teilbindung (< 0.8) gestrichelt; jede Hälfte ab 0.12 × Zeichen-
        radius im Atom bis zur Mitte, verjüngt auf 72 %. -> Segmente dict(k, a, b, t0, t1, off, r0, r1, bond)."""
        atoms = self.mol.atoms
        X = np.array([a["xyz"] for a in atoms], float)
        els = [a["el"] for a in atoms]
        bo_map = self.opts.get("bond_orders") or {}
        rb = self.bond_w / 2
        thr = ORB.IBO_FULL_BOND
        specs = []
        for n, a, b in bonds:
            bo = float(bo_map.get((min(a, b), max(a, b)), 1.0))
            if abs(bo - math.floor(bo + 0.5)) < thr:
                bo = float(math.floor(bo + 0.5))
            nmb = max(1, math.ceil(bo - 1e-9))
            u = ORB.ibo_tan_u(X, els, a, b)
            L = float(np.linalg.norm(X[b] - X[a])) or 1.0
            for k, o in ((a, b), (b, a)):
                t_base = ORB.IBO_BOND_OFFS * ORB.IBO_RADII.get(els[k], 1.5) * ORB.BOHR / L
                for im in range(nmb):
                    scale = 1.4 / nmb if nmb > 1 else 1.0
                    cx = 2.0 * im / (nmb - 1) - 1.0 if nmb > 1 else 0.0
                    w = 1.0
                    if im == nmb - 1 and bo - (nmb - 1) < 1 - thr:
                        w = bo - (nmb - 1)
                        scale *= 0.25 + 0.75 * ORB.IBO_TAPER
                    off = u * (0.7 * rb * cx)
                    rr = rb * scale

                    def seg(t0, t1, r0, r1):
                        # t von Atom k aus gezählt -> Anteil a→b
                        ta, tb = (t0, t1) if k == a else (1 - t0, 1 - t1)
                        specs.append(dict(k=k, a=a, b=b, t0=ta, t1=tb, off=off, r0=r0, r1=r1, bond=n, im=im))
                    if w >= 1.0:
                        seg(t_base, 0.5, rr, rr * ORB.IBO_TAPER)
                    else:                                          # gestrichelt: Gewicht 1 − (1 − w)², Radius × √w
                        dw = 1 - (1 - w) ** 2
                        rr *= math.sqrt(w)
                        h = (0.5 - t_base) * L
                        nseg = int(math.floor(1 + h / (0.5 * ORB.BOHR)))
                        ds = 1 - dw
                        sh = h / (nseg - ds / 2)
                        for i in range(nseg):
                            s0 = t_base * L + i * sh
                            seg(s0 / L, min(0.5, (s0 + dw * sh) / L), rr, rr)
        return specs

    def _build_rods_ibo(self, bonds, colors):
        """IboView-Stäbe (_ibo_rod_specs) als Längsstreifen (ORB.IBO_ROD_STRIPS) mit der exakten Farbe des Zylinders;
        die Farben hängen von der Lage des Stabs ab und werden bei jeder Drehung neu gesetzt (_place_rods_ibo)."""
        specs = self._ibo_rod_specs(bonds)
        ns = ORB.IBO_ROD_STRIPS
        zb = {n: z for n, (_, _, z) in enumerate(self.scene["bonds"])}
        per_atom = {}
        for si, sp in enumerate(specs):
            per_atom.setdefault(sp["k"], []).append(si)
        order, slices, pos = [], {}, 0
        for k, lst in per_atom.items():
            rows = [(si, j) for si in lst for j in range(ns)]
            slices[k] = slice(pos, pos + len(rows))
            pos += len(rows)
            order += rows
            # unter dem Atom (Stab zeigt vom Betrachter weg) und darüber (zum Betrachter, ab der Kugeloberfläche)
            pcs = []
            for _ in range(2):
                pc = PolyCollection([], edgecolors="none", linewidths=0, antialiaseds=True)   # Lagen: _place_rods_ibo
                self.ax.add_collection(pc, autolim=False)
                pcs.append(pc)
            self.atom_rods[k] = [pcs[0]]
            self.atom_rods_over[k] = pcs[1]
        base = {}
        for sp in specs:
            el = self.mol.atoms[sp["k"]]["el"]
            base[sp["k"]] = np.array(to_rgb(colors.get(el) or default_color(el, self.style)))
        self.rods = dict(ibo=True, specs=specs, seg=np.array([t[0] for t in order], int),
                         strip=np.array([t[1] for t in order], int), slices=slices,
                         base=np.array([base[sp["k"]] for sp in specs]).reshape(-1, 3),
                         fog=np.array([self._fog(zb.get(sp["bond"], 0.0)) for sp in specs]))
        self._place_rods_ibo()

    def _ibo_seg_geometry(self):
        """Segmente in der aktuellen Ansicht -> (P0, P1 (N×3, Bildschirm, z), Richtung je Segment (dx, dy, dz))."""
        sp = self.rods["specs"]
        by = self.scene["by_k"]
        A = np.array([(by[s["a"]]["x"], by[s["a"]]["y"], by[s["a"]]["z"]) for s in sp], float)
        B = np.array([(by[s["b"]]["x"], by[s["b"]]["y"], by[s["b"]]["z"]) for s in sp], float)
        off = np.array([s["off"] for s in sp], float) @ self.R.T
        t0 = np.array([s["t0"] for s in sp])[:, None]
        t1 = np.array([s["t1"] for s in sp])[:, None]
        return A + t0 * (B - A) + off, A + t1 * (B - A) + off, B - A

    def _place_rods_ibo(self):
        r = self.rods
        if not r["specs"]:
            return
        P0, P1, D = self._ibo_seg_geometry()
        sp = r["specs"]
        ns = ORB.IBO_ROD_STRIPS
        cols = np.empty((len(sp), ns, 3))
        wps, wfs = np.empty((len(sp), 3)), np.empty((len(sp), 3))
        for bkey in np.unique(r["base"], axis=0):                 # je Grundfarbe ein Rechenschritt
            m = np.all(r["base"] == bkey, axis=1)
            cols[m], wps[m], wfs[m] = ORB.ibo_rod_colors(bkey, D[m])
        if self.dark:                                             # dunkler Canvas: nach hinten zu Schwarz
            if "lift" not in r:
                r["lift"] = np.array([self._lift(s["k"]) for s in sp])
            cols = (cols + (1 - cols) * r["lift"][:, None, None]) * (1 - r["fog"][:, None, None])
        else:
            cols = cols + (1 - cols) * r["fog"][:, None, None]
        si, j = r["seg"], r["strip"]
        u0 = -1 + 2 * j / ns
        u1 = np.minimum(1.0, -1 + 2 * (j + 1.6) / ns)              # leicht überlappend: keine Nähte
        r0 = np.array([s["r0"] for s in sp])[si]
        r1 = np.array([s["r1"] for s in sp])[si]
        # Wie der Tiefenpuffer in IboView: die Zylinderoberfläche liegt ab ihrem Austritt aus der Kugel vor ihr, solange der
        # Austritt auf der Vorderseite liegt. Das gilt auch für Stäbe, die leicht nach hinten zeigen; nur nach der Richtung
        # zu schalten ließ am Übergang eine Sichel aufploppen, sobald ein Stab die Bildebene kreuzte.
        by = self.scene["by_k"]
        own = np.array([s["k"] for s in sp])
        Ck = np.array([(by[k]["x"], by[k]["y"], by[k]["z"]) for k in own], float)
        Rk = np.array([by[k]["w"] / 2 for k in own])[si]
        dseg = (P1 - P0)[si]
        toward = dseg[:, 2] > 0

        def surface(uu):                                   # Oberfläche am Stabanfang, relativ zur Kugelmitte
            n3 = uu[:, None] * wps[si] + np.sqrt(np.clip(1 - uu ** 2, 0, 1))[:, None] * wfs[si]
            return P0[si] + r0[:, None] * n3 - Ck[si]

        def leaves(Q, d):                                  # Anteil des Stabs, ab dem |Q + t·d| = Kugelradius
            dd = np.maximum(np.einsum("ij,ij->i", d, d), 1e-12)
            qd = np.einsum("ij,ij->i", Q, d)
            disc = qd ** 2 - dd * (np.einsum("ij,ij->i", Q, Q) - Rk ** 2)
            t = (-qd + np.sqrt(np.maximum(disc, 0))) / dd
            return np.clip(np.where(disc > 0, t, 0.0), 0.0, 1.0)

        def corners(*edges):
            q = np.empty((len(si), 4, 2))
            for c, (tt, uu) in enumerate(edges):
                P = P0[si] + tt[:, None] * dseg
                rr = r0 + tt * (r1 - r0)
                # Punkt auf der sichtbaren Zylinderoberfläche (bei schrägen Stäben entlang der Achse verschoben)
                n3 = uu[:, None] * wps[si] + np.sqrt(np.clip(1 - uu ** 2, 0, 1))[:, None] * wfs[si]
                q[:, c, :] = P[:, :2] + rr[:, None] * n3[:, :2]
            return q
        s0, s1 = leaves(surface(u0), dseg), leaves(surface(u1), dseg)
        # Nach hinten zeigend: über der Kugel nur bis zu ihrem Umriss, danach gilt die Tiefe des Stabs (Schicht unter dem Atom)
        # (etwas darüber hinaus, sonst bleibt der geglättete Kugelrand als feine Linie auf dem Stab stehen)
        rim = 1.5 * self.data_per_px() / np.maximum(np.hypot(dseg[:, 0], dseg[:, 1]), 1e-9)
        e0 = np.where(toward, 1.0, np.minimum(1.0, leaves(surface(u0) * [1, 1, 0], dseg * [1, 1, 0]) + rim))
        e1 = np.where(toward, 1.0, np.minimum(1.0, leaves(surface(u1) * [1, 1, 0], dseg * [1, 1, 0]) + rim))
        uc = (u0 + u1) / 2
        Qc = surface(uc)
        over = toward | (Qc[:, 2] + leaves(Qc, dseg) * dseg[:, 2] > 0)
        zero, one = np.zeros(len(si)), np.ones(len(si))
        q_over = np.where(over[:, None, None], corners((s0, u0), (e0, u0), (e1, u1), (s1, u1)), 0.0)
        q_under = np.where(toward[:, None, None], 0.0, corners((zero, u0), (one, u0), (one, u1), (zero, u1)))
        fc = cols[si, j]
        for k, sl in r["slices"].items():
            for pc, qq in ((self.atom_rods[k][0], q_under[sl]), (self.atom_rods_over[k], q_over[sl])):
                pc.set_verts(qq)
                pc.set_facecolors(fc[sl])

    def _place_rods(self):
        """Geometrie aller Stabschichten nach der aktuellen Ansicht (Breite/Versatz je Lage zum Licht)."""
        r = self.rods
        if r is not None and r.get("ibo"):
            return self._place_rods_ibo()
        if r is None or not len(r["bond"]):
            return
        by = self.scene["by_k"]
        P = np.array([(by[a]["x"], by[a]["y"], by[b]["x"], by[b]["y"]) for a, b in r["ab"]], float)
        ok = np.isfinite(P).all(axis=1)
        dx, dy = P[:, 2] - P[:, 0], P[:, 3] - P[:, 1]
        frac, off = rod_layouts(self.style, np.where(ok, dx, 1.0), np.where(ok, dy, 0.0))
        frac[~ok], off[~ok] = 0.0, 0.0
        inner = ROD_INNER.get(self.style, 0.95) if SHADE[self.style]["outline"] else 1.0
        bi, lj = r["bond"], r["layer"]
        inside = lj >= 0
        fr = np.where(inside, frac[bi, np.maximum(lj, 0)] * inner, 1.0)          # Umriss (-1): volle Breite
        of = np.where(inside, off[bi, np.maximum(lj, 0)] * inner, 0.0) * self.bond_w
        # Versatz senkrecht zur Bindung zur Lichtseite (Glanzstreifen oben links)
        L = np.hypot(dx, dy)
        L = np.where(L != 0, L, 1.0)
        nx, ny = -dy / L, dx / L
        flip = np.where(nx * LIGHT[0] + ny * LIGHT[1] < 0, -1.0, 1.0)
        nx, ny = (nx * flip)[bi], (ny * flip)[bi]
        x0, y0, x1, y1 = (P[bi, c] for c in range(4))
        f = np.where(r["half"] == 0, 0.5 + r["ov"], 0.5 - r["ov"])
        xm, ym = x0 + f * (x1 - x0), y0 + f * (y1 - y0)
        h0 = r["half"] == 0
        buf = r["buf"]
        buf[:, 0, 0] = np.where(h0, x0, xm) + nx * of
        buf[:, 0, 1] = np.where(h0, y0, ym) + ny * of
        buf[:, 1, 0] = np.where(h0, xm, x1) + nx * of
        buf[:, 1, 1] = np.where(h0, ym, y1) + ny * of
        r["frac"] = fr
        self._rod_widths(reset=not r["inplace"])

    def _rod_widths(self, reset=False):
        """Linienbreiten der Stabschichten (Breitenanteil × Stabdicke in pt; leere Schicht = 0, wird nicht gezeichnet)."""
        r = self.rods
        if r.get("ibo"):                              # IboView-Stäbe: Breite steckt in der Geometrie (Å)
            return
        for k, sl in r["slices"].items():
            lc = self.atom_rods[k][0]
            if reset:
                lc.set_segments(list(r["buf"][sl]))
            lc.set_linewidths(self.lw_bond * r["frac"][sl])

    def _build(self):
        ax, colors = self.ax, self.opts.get("colors") or {}
        mercury = self.style == "mercury"
        zs = [it["z"] for it in self.scene["atoms"]] or [0.0]
        self._zmax = max(zs)
        for it in self.scene["atoms"]:
            a = self.mol.atoms[it["k"]]
            col = colors.get(a["el"]) or default_color(a["el"], self.style)
            verts = self._layers(it)
            if not verts:                                  # Drahtmodell: nur die Bindungen
                p = PolyCollection([], facecolors="none", edgecolors="none")
                ax.add_collection(p)
                self.atom_art[it["k"]] = (p, [])
                continue
            nfill = len(verts) - 1
            if self.style == "iboview":                    # wie IboView: genaue Schichten der fertigen Farbe
                lay = ORB.ibo_sphere_layers(col)
                fog = self._fog(it["z"])
                p = PolyCollection([], antialiaseds=True, closed=True)
                p.set_verts_and_codes([v for v, _, _ in lay], [c for _, c, _ in lay])
                rgb = np.array([c for _, _, c in lay], float)
                p.set_facecolors(np.clip(rgb + (1 - rgb) * fog, 0, 1))
                p.set_edgecolors("none")
                p.set_linewidths(0)
                tr = Affine2D().scale(it["w"] / 2).translate(it["x"], it["y"])
                self.sphere_tr[it["k"]] = tr
                p.set_transform(tr + ax.transData)
                ax.add_collection(p, autolim=False)            # die Grenzen setzt _limits
                self.atom_art[it["k"]] = (p, [])
                continue
            if self.ball:                                  # Einheitskugel, verschoben/skaliert über die Transform
                verts = sphere_layer_verts(self.style)
            if self.ball:                                  # wie die Vorlagen: IboView mit feinem Umriss, Tiefe ohne
                fog = self._fog(it["z"])
                faces = [shade_color(col, kd, v, self.style, fog) for _, kd, v in sphere_unit_layers(self.style)]
                edge, elw = "none", 0.0                    # wie die Vorlagen: Kugeln ohne Umriss
                if self.style == "cartoon":                # Strichzeichnung: weiß (oder Elementfarbe) mit Umriss
                    faces = [col if self.opts.get("cartoon_color") else "white"] * len(faces)
                    edge, elw = (0, 0, 0), self._cartoon_edge()
            elif mercury:
                faces, edge, elw = shade_colors(col, nfill), (0.1, 0.1, 0.1), 0.8 * self.lw_edge
            else:
                faces, edge, elw = [col], (0, 0, 0), self.lw_edge
            p = PolyCollection(verts, facecolors=faces + ["none"], edgecolors=["none"] * nfill + [edge],
                               linewidths=[0] * nfill + [elw], antialiaseds=True, closed=True)
            if self.ball:
                tr = Affine2D().scale(it["w"] / 2).translate(it["x"], it["y"])
                self.sphere_tr[it["k"]] = tr
                p.set_transform(tr + ax.transData)
            ax.add_collection(p)
            lines = []
            for xs, ys in it["curves"]:
                ln = Line2D(xs, ys, color="black", lw=max(0.35, (0.7 if mercury else 0.45) * self.cfg.get("scale", 1.0)),
                            solid_capstyle="butt")
                ax.add_line(ln)
                lines.append(ln)
            self.atom_art[it["k"]] = (p, lines)
        rod_bonds = []
        for n, (a, b, _) in enumerate(self.scene["bonds"]):
            xs, ys = self._bond_xy(a, b)
            if a in self.wire or b in self.wire:             # Drahtmodell (auch die Bindung zum Kern): zwei Hälften
                self.bond_lines[n] = []
                for half, k in ((0, a), (1, b)):
                    el = self.mol.atoms[k]["el"]
                    ln = Line2D(*_half(xs, ys, half), color=wire_color(colors.get(el) or default_color(el)),
                                lw=self.lw_wire, solid_capstyle="round")
                    ax.add_line(ln)
                    self.bond_art.append((a, b, ln, half))
                    self.bond_lines[n].append(ln)
                continue
            if self.style == "cartoon":                    # hohler Stab: schwarze Linie, weißer Kern (Rand = Kugelumriss)
                lo = Line2D(xs, ys, color="black", lw=self.lw_bond, solid_capstyle="butt")
                li = Line2D(xs, ys, color="white", lw=self._cartoon_core(), solid_capstyle="butt")
                ax.add_line(lo)
                ax.add_line(li)
                self.bond_art += [(a, b, lo, None), (a, b, li, "core")]
                self.bond_lines[n] = [lo, li]
                continue
            if self.ball:                                  # Zylinder (Phong), je Hälfte in der Atomfarbe
                self.bond_lines[n] = []
                rod_bonds.append((n, a, b))
                continue
            ln = Line2D(xs, ys, color="black", lw=self.lw_bond, solid_capstyle="butt")
            ax.add_line(ln)
            self.bond_art.append((a, b, ln, None))
            self.bond_lines[n] = [ln]
        self._rings()
        self.rod_pairs = [(a, b) for _, a, b in rod_bonds]
        if rod_bonds:
            (self._build_rods_ibo if self.style == "iboview" else self._build_rods)(rod_bonds, colors)
        self._elem_labels(colors)
        self._zorders()

    def _rings(self):
        """Auswahlringe um die gewählten Atome."""
        for k in self.selection:
            if k in self.scene["by_k"]:
                it = self.scene["by_k"][k]
                e = Ellipse((it["x"], it["y"]), it["w"] * 1.35 + 0.12, it["h"] * 1.35 + 0.12, angle=it["ang"],
                            facecolor="none", edgecolor=SEL_COLOR, lw=2.2, zorder=50)
                self.ax.add_patch(e)
                self.sel_art.append((k, e))

    def set_selection(self, selection):
        """Nur die Auswahlringe neu (Klick auf ein Atom): dasselbe Bild wie neu aufgebaut, ohne Atome und Labels."""
        old = [e for _, e in self.sel_art]
        for e in old:
            e.remove()
        self.selection, self.sel_art = list(selection), []
        self._rings()
        self.order = [a for a in self.order if a not in old] + [e for _, e in self.sel_art]

    def _elem_labels(self, colors):
        """IboView: Elementsymbole auf C und Heteroatomen (nicht H), Atomfarbe um 20 % dunkler mit schwarzem Rand,
        Größe 0.8 Bohr, unter dem Orbital; Aufhellung nach hinten wie die Atome."""
        self.elem_lab = {}
        if self.style != "iboview" or not self.opts.get("elem_labels", True):
            return
        import matplotlib.patheffects as PE
        fs = self._elem_fs()
        for it in self.scene["atoms"]:
            el = self.mol.atoms[it["k"]]["el"]
            if el in ("H", "D") or it.get("kind") == "wire":
                continue
            fog = self._fog(it["z"])
            col = np.array(to_rgb(colors.get(el) or default_color(el, self.style))) * (1 - ORB.IBO_LABEL_DARK)
            t = self.ax.text(it["x"], it["y"], el, ha="center", va="center", fontsize=fs, color=fogged(col, fog),
                             family=core.installed_fonts(ORB.IBO_LABEL_FONTS),   # ohne findfont-Meldungen
                             path_effects=[PE.withStroke(linewidth=ORB.IBO_LABEL_EDGE * fs,
                                                         foreground=fogged((0, 0, 0), fog))])
            t._fog = fog
            self.elem_lab[it["k"]] = t

    def _elem_fs(self):
        return ORB.IBO_LABEL_EM * ORB.BOHR * self.pt_per_A() * float(self.opts.get("ball_scale", 1.0))

    def _cartoon_edge(self):
        """Linienstärke des Umrisses (pt) in der Strichzeichnung: Kugeln und Stäbe gleich (Nutzerfeedback: Stabränder
        waren zu dick)."""
        return max(0.5, 0.75 * self.cfg.get("scale", 1.0))

    def _cartoon_core(self):
        return max(0.2, self.lw_bond - 2 * self._cartoon_edge())

    def _zorders(self):
        """Zeichenreihenfolge nach Tiefe (hinten zuerst); Bindungen zwischen ihren Atomen."""
        items = [(it["z"], "a", it["k"]) for it in self.scene["atoms"]]
        # Kugel-Stab: Stabhälften gehören zu ihrem Atom (direkt darunter gezeichnet), Drahtmodell-Bindungen wie sonst
        items += [(z, "b", n) for n, (a, b, z) in enumerate(self.scene["bonds"]) if self.bond_lines.get(n)]
        items.sort(key=lambda t: (t[0], t[1] == "a"))
        self.order = []
        step = 40 / max(1, len(items))
        for rank, (_, kind, key) in enumerate(items):
            zo = 2 + step * rank
            if kind == "a":
                p, lines = self.atom_art[key]
                rods = self.atom_rods.get(key, ())
                for j, ln in enumerate(rods):                # zwischen dem vorigen Element und dem Atom
                    ln.set_zorder(zo - 0.5 * step + 0.4 * step * j / max(1, len(rods)))
                    self.order.append(ln)
                p.set_zorder(zo)
                self.order.append(p)
                for ln in lines:
                    ln.set_zorder(zo + 1e-4)
                    self.order.append(ln)
                over = self.atom_rods_over.get(key)
                if over is not None:                          # IboView: Stäbe zum Betrachter vor der Kugel
                    over.set_zorder(zo + 1.5e-4)
                    self.order.append(over)
                t = self.elem_lab.get(key)
                if t is not None:                             # IboView: Elementsymbol auf seinem Atom
                    t.set_zorder(zo + 2e-4)
                    self.order.append(t)
            else:
                for j, ln in enumerate(self.bond_lines[key]):    # Strichzeichnung: weißer Kern über dem Rand
                    ln.set_zorder(zo + 1e-5 * j)
                    self.order.append(ln)
        self.order += [e for _, e in self.sel_art] + list(self.ann_items.values()) + self.extra_art
        if getattr(self, "orb_art", None) is not None:
            self.orb_art.stale = True
            self.order.append(self.orb_art)

    def set_view(self, R):
        """Nur Geometrie der vorhandenen Artists ändern (für flüssiges Drehen per Blitting)."""
        self.R = orthonormalize(R)
        self.scene = self._project()
        for it in self.scene["atoms"]:
            p, lines = self.atom_art[it["k"]]
            tr = self.sphere_tr.get(it["k"])
            if tr is not None:                             # Kugel: nur verschieben, Schichten bleiben
                tr.clear().scale(it["w"] / 2).translate(it["x"], it["y"])
                p.stale = True
            else:
                p.set_verts(self._layers(it))
            for ln, (xs, ys) in zip(lines, it["curves"]):
                ln.set_data(xs, ys)
        self._place_rods()
        for a, b, ln, half in self.bond_art:
            xs, ys = self._bond_xy(a, b)
            ln.set_data(*(_half(xs, ys, half) if half not in (None, "core") else (xs, ys)))
        for k, t in getattr(self, "elem_lab", {}).items():
            it = self.scene["by_k"][k]
            t.set_position((it["x"], it["y"]))
        self._follow()
        self._zorders()

    def _follow(self):
        """Auswahlringe und Labels zu ihren Atomen."""
        for k, e in self.sel_art:
            it = self.scene["by_k"][k]
            e.set_center((it["x"], it["y"]))
            e.width, e.height, e.angle = it["w"] * 1.35 + 0.12, it["h"] * 1.35 + 0.12, it["ang"]
        for key, ann in self.ann_items.items():
            ann.xy = self._anchor(ann._atom)

    # -- Bild auf der Grafikkarte beim Drehen (core/gpuscene) ----------------------------------
    def gpu_prepare(self):
        """Feste Angaben für `gpu_scene` (einmal je Ziehen): Atome, Stäbe, Symbole. False: dieses Bild zeichnet nur
        matplotlib (Ellipsoide, Strichzeichnung, Drahtmodell, Packung)."""
        self._gpu = None
        if type(self) is not XrayFigure or self.style not in ("iboview", "depth") or self.wire or not self.scene["atoms"]:
            return False
        atoms, colors = self.scene["atoms"], self.opts.get("colors") or {}
        idx = {it["k"]: i for i, it in enumerate(atoms)}
        rgb = np.array([to_rgb(colors.get(self.mol.atoms[it["k"]]["el"])
                               or default_color(self.mol.atoms[it["k"]]["el"], self.style)) for it in atoms], float)
        g = dict(lift=np.array([self._lift(it["k"]) for it in atoms]), X=np.array([self.mol.atoms[it["k"]]["xyz"] for it in atoms], float) - self.scene["center"], rgb=rgb,
                 r=np.array([it["w"] / 2 for it in atoms], float), atlas=None, phong=None,
                 bonds=np.array([(idx[a], idx[b]) for a, b, _ in self.scene["bonds"]], int).reshape(-1, 2))
        if self.style == "iboview":
            sp = self.rods["specs"] if self.rods else []
            g.update(rod=np.array([(idx[s["a"]], idx[s["b"]], idx[s["k"]], s["bond"]) for s in sp], int).reshape(-1, 4),
                     t0=np.array([s["t0"] for s in sp])[:, None], t1=np.array([s["t1"] for s in sp])[:, None],
                     off=np.array([s["off"] for s in sp], float).reshape(-1, 3),
                     r0=np.array([s["r0"] for s in sp]), r1=np.array([s["r1"] for s in sp]),
                     over_=ROD_LIFT * np.array([s["im"] for s in sp], float))
        else:                                                  # Stäbe von der Atommitte zur Bindungsmitte
            L, H = _light3(self.style)
            g["phong"] = dict(SHADE[self.style], L=L, H=H)
            n = len(g["bonds"])
            a, b = g["bonds"].T if n else (np.zeros(0, int),) * 2
            g.update(rod=np.concatenate([np.stack([a, b, a, np.arange(n)], 1), np.stack([b, a, b, np.arange(n)], 1)]),
                     t0=np.zeros((2 * n, 1)), t1=np.full((2 * n, 1), 0.5), off=np.zeros((2 * n, 3)),
                     r0=np.full(2 * n, self.bond_w / 2), r1=np.full(2 * n, self.bond_w / 2))
        own = {id(a) for p, lines in self.atom_art.values() for a in (p, *lines)}
        own |= {id(a) for rods in self.atom_rods.values() for a in rods} | {id(a) for a in self.atom_rods_over.values()}
        own |= {id(t) for t in self.elem_lab.values()}
        if self.orb_art is not None and self.orb.get("vol") is not None:
            own.add(id(self.orb_art))
        g["over"] = sorted((a for a in self.order if id(a) not in own), key=lambda a: a.get_zorder())   # Ringe, Labels
        g["sym"] = [(idx[k], self.mol.atoms[k]["el"]) for k in self.elem_lab]
        self._gpu = g
        return True

    def turn(self, R):
        """Nur die Lage der Atome nachführen (Drehen auf der Grafikkarte): Labels, Ringe und Klicks stimmen, die Atome von
        matplotlib bleiben stehen, bis `set_view` sie wieder setzt."""
        self.R = orthonormalize(R)
        g, sc = self._gpu, self.scene
        P = g["X"] @ self.R.T
        P[:, :2] -= (self.R @ (self.center - sc["center"]))[:2]
        g["P"] = P
        for it, (x, y, z) in zip(sc["atoms"], P.tolist()):
            it["x"], it["y"], it["z"] = x, y, z
        by = sc["by_k"]
        sc["bonds"] = [(a, b, (by[a]["z"] + by[b]["z"]) / 2) for a, b, _ in sc["bonds"]]
        self._follow()

    def gpu_scene(self, px_per_A, bg=(1.0, 1.0, 1.0), xlim=None, ylim=None, symbols=True):
        """Szene der aktuellen Ansicht für `gpuscene.render`; symbols: mit Elementsymbolen (IboView-Stil)."""
        g = self._gpu
        if "P" not in g:
            self.turn(self.R)
        P, r = g["P"], g["r"]
        prim = np.zeros((len(P) + len(g["rod"]), 16), np.float32)
        ibo = self.style == "iboview"
        prim[:len(P), :3], prim[:len(P), 3], prim[:len(P), 8:11] = P, r, g["rgb"]
        fog = ORB.ibo_fog(P[:, 2]) if ibo else np.zeros(len(P))
        prim[:len(P), 11] = fog
        if self.dark:
            prim[:len(P), 14] = g["lift"]
        if len(g["rod"]):
            a, b, k, n = g["rod"].T
            A, D, off = P[a], P[b] - P[a], g["off"] @ self.R.T
            q = prim[len(P):]
            q[:, :3], q[:, 3], q[:, 4:7], q[:, 7] = A + g["t0"] * D + off, g["r0"], A + g["t1"] * D + off, g["r1"]
            q[:, 8:11], q[:, 12], q[:, 13] = g["rgb"][k], 1.0 if ibo else 2.0, g["over_"] if ibo else P[k, 2]
            if self.dark:
                q[:, 14] = g["lift"][k]
            if ibo:
                q[:, 15] = r[k] - np.linalg.norm(q[:, :3] - P[k], axis=1) + 0.03     # Austritt aus der eigenen Kugel
                q[:, 11] = ORB.ibo_fog(P[g["bonds"][n], 2].mean(axis=1))
        sprites = None
        if g["sym"] and symbols:
            fs = self._elem_fs()
            key = (round(fs, 4), round(px_per_A, 4), tuple(sorted({el for _, el in g["sym"]})))
            if g["atlas"] is None or g["atlas"][0] != key:
                g["atlas"] = (key, *_symbol_atlas(key[2], fs, px_per_A * 72.0 / self.pt_per_A()))
            _, atlas, cols, side = g["atlas"]
            i = np.array([j for j, _ in g["sym"]])
            i = i[np.argsort(P[i, 2])]                         # hinterste zuerst
            name = dict(g["sym"])
            u = np.array([cols[name[j]] for j in i], float)
            sprites = np.zeros((len(i), 16), np.float32)
            sprites[:, :2], sprites[:, 2], sprites[:, 3] = P[i, :2], P[i, 2] + r[i] + 1e-3, side / 2 / px_per_A
            sprites[:, 4], sprites[:, 5], sprites[:, 6] = u / len(cols), 1.0, (u + 1) / len(cols)
            f = fog[i][:, None]
            c = g["rgb"][i] * (1 - ORB.IBO_LABEL_DARK)
            if self.dark:
                sprites[:, 8:11] = (c + (1 - c) * g["lift"][i][:, None]) * (1 - f)
            else:
                sprites[:, 8:11], sprites[:, 12:15] = c + (1 - c) * f, f
        o = self.orb if (self.orb_art is not None or self.opts.get("bare")) and (self.orb or {}).get("vol") is not None else None
        orb = None if o is None else dict(
            vol=o["vol"], iso=o["iso"], plus=o["plus"], minus=o["minus"], alpha=o.get("alpha", ORB.ORB_ALPHA), R=self.R,
            center=np.asarray(self.center, float), zoff=float((self.R @ (self.center - self.scene["center"]))[2]))
        if orb is not None:
            orb["S"] = SCENE.surface(orb)
        return dict(xlim=xlim or self.ax.get_xlim(), ylim=ylim or self.ax.get_ylim(), bg=bg, prims=prim, phong=g["phong"],
                    sprites=sprites, atlas=g["atlas"][1] if g["atlas"] else None, atlas_key=g["atlas"] and g["atlas"][0], fog=0.0 if self.dark else 1.0,
                    orb=orb)
    def set_drag(self, on):
        """Kugel-Stab beim Ziehen: Kugelschichten mit vereinfachten Polygonen (Abweichung ≤ DRAG_TOL_PX Pixel bei der
        aktuellen Größe), danach wieder die vollen. Ändert nur die Vorschau während der Bewegung."""
        if self.orb_art is not None:                       # Orbital beim Ziehen gröber gerechnet
            self.orb_art.drag = on
            self.orb_art.stale = True
        if not self.sphere_tr:
            return
        px = 1.0 / self.data_per_px()
        if self.style == "iboview":                         # IboView-Kugeln: Konturen beim Ziehen gröber
            colors = self.opts.get("colors") or {}
            for k in self.sphere_tr:
                el = self.mol.atoms[k]["el"]
                tol = None
                if on:
                    r_px = self.scene["by_k"][k]["w"] / 2 * px
                    tol = next((t for t in DRAG_TOLS if t * r_px <= DRAG_TOL_PX), None)
                lay = ORB.ibo_sphere_layers(colors.get(el) or default_color(el, self.style), tol=tol)
                self.atom_art[k][0].set_verts_and_codes([v for v, _, _ in lay], [c for _, c, _ in lay])
            return
        for k in self.sphere_tr:
            tol = None
            if on:
                r_px = self.scene["by_k"][k]["w"] / 2 * px
                tol = next((t for t in DRAG_TOLS if t * r_px <= DRAG_TOL_PX), None)
            self.atom_art[k][0].set_verts(sphere_layer_verts(self.style, tol))

    def set_zoom_pan(self, zoom=None, pan=None):
        if zoom is not None:
            self.zoom = zoom
        if pan is not None:
            self.pan = list(pan)
        self._limits()
        if zoom is None:                                    # nur verschoben: Dicken und Schriftgrößen bleiben
            return
        self.lw_bond = max(0.6, self.bond_w * self.pt_per_A())
        self.lw_wire = max(0.7, 0.4 * self.lw_bond)
        for _, _, ln, half in self.bond_art:
            ln.set_linewidth(self.lw_bond if half is None else self._cartoon_core() if half == "core" else self.lw_wire)
        if self.rods is not None:
            self._rod_widths()
        import matplotlib.patheffects as PE
        for t in getattr(self, "elem_lab", {}).values():
            fs = self._elem_fs()
            t.set_fontsize(fs)
            t.set_path_effects([PE.withStroke(linewidth=ORB.IBO_LABEL_EDGE * fs,
                                              foreground=(0, 0, 0) if self.dark else fogged((0, 0, 0), t._fog))])

    def artists(self):
        return self.order

    def _anchor(self, k):
        if isinstance(k, tuple):                           # Ringmitte (HOMA): Mittel der projizierten Ringatome
            P = [self.scene["by_k"][i] for i in k if i in self.scene["by_k"]]
            return float(np.mean([p_["x"] for p_ in P])), float(np.mean([p_["y"] for p_ in P]))
        it = self.scene["by_k"][k]
        return it["x"], it["y"]

    # -- Labels -----------------------------------------------------------------------------
    def _label_text(self, a, bold=False):
        t = a["label"]
        if a.get("sym"):
            t += r"$^{\math" + ("bf" if bold else "rm") + "{" + a["sym"] + "}}$"
        return t

    LABEL_CLEAR = 0.5    # Atomlabels mindestens eine halbe Schrifthöhe auseinander (Rand der Schrift = Halo mitgezählt)

    def _labels(self):
        with core.layout_dpi(self.fig):                    # Vorschau und Export: dieselben freien Stellen
            self._place_labels()

    def _place_labels(self):
        o = self.opts
        if not o.get("labels", True):
            return
        lc = self.cfg["labels"]
        fs = label_pt(self.cfg, o.get("label_size"))          # eigene Labelgröße des Tabs (0 = Textformat)
        todo = []
        halo = [PE.withStroke(linewidth=2.2 * self.cfg.get("scale", 1.0), foreground=self.bg_show)]
        # Mercury: fett ohne Rand (wie Mercury-Abbildungen); flach (Olex2): fett mit weißem Rand; Kugel-Stab: normal
        # mit weißem Rand (Labels über glänzenden Kugeln lesbar)
        extra = {"flat": dict(fontweight="bold", path_effects=halo), "mercury": dict(fontweight="bold")}.get(
            self.style, dict(path_effects=halo))
        for it in self.scene["atoms"]:
            a = self.mol.atoms[it["k"]]
            if not label_shown(a, o):
                continue
            key = "lbl_" + a["key"]
            ann = self.ax.annotate(self._label_text(a, self.style in ("flat", "mercury")), xy=(it["x"], it["y"]), xycoords="data",
                                   xytext=(0, 0), textcoords="offset points", ha="center", va="center",
                                   fontsize=fs, zorder=60,
                                   color=label_color(a["el"], o.get("colors") or {}, o.get("label_color"), self.style,
                                                      o.get("label_colors"))
                                   or lc.get("color") or "black",
                                   annotation_clip=False, arrowprops=o.get("label_arrows"), **extra)
            ann._atom = it["k"]
            self.ann_items[key] = ann
            todo.append((key, ann, it))
        if not todo:
            return
        from matplotlib.backends.backend_agg import RendererAgg
        W, H = self.fig.get_size_inches() * self.fig.dpi
        rend = RendererAgg(int(W), int(H), self.fig.dpi)
        tr = self.ax.transData
        ppt = self.fig.dpi / 72.0
        # Belegt: Atome (Kreise um den Umriss) und Bindungen (Punkte entlang der Linie), in Pixeln
        circ = []
        for it in self.scene["atoms"]:
            cx, cy = tr.transform((it["x"], it["y"]))
            rx = abs(tr.transform((it["x"] + max(it["w"], it["h"]) / 2, it["y"]))[0] - cx)
            circ.append((cx, cy, rx))
        for ring in o.get("ring_marks") or ():           # Ringmitten mit Wert (HOMA): dort kein Atomlabel
            P_ = [self.scene["by_k"][i] for i in ring if i in self.scene["by_k"]]
            if P_:
                cx, cy = tr.transform((float(np.mean([p_["x"] for p_ in P_])), float(np.mean([p_["y"] for p_ in P_]))))
                circ.append((cx, cy, 1.6 * fs * ppt))
        # Bindungen dicht abgetastet (alle ~2 px), mit halber Linienbreite + Rand: ein Label darf keine Bindung berühren
        segpts, seghw = [], []
        margin = 2.5 * ppt
        for _, _, ln, _h in self.bond_art:
            xs, ys = ln.get_data()
            if np.isfinite(xs).all():
                a_ = tr.transform((xs[0], ys[0]))
                b_ = tr.transform((xs[1], ys[1]))
                n_ = max(8, int(np.hypot(*(b_ - a_)) / 2))
                f_ = np.linspace(0, 1, n_)[:, None]
                segpts.append(a_ + f_ * (b_ - a_))
                seghw.append(np.full(n_, ln.get_linewidth() * ppt / 2 + margin))
        for a, b in self.rod_pairs:                      # Kugel-Stab, IboView: Stäbe statt Linien
            a_ = tr.transform((self.scene["by_k"][a]["x"], self.scene["by_k"][a]["y"]))
            b_ = tr.transform((self.scene["by_k"][b]["x"], self.scene["by_k"][b]["y"]))
            n_ = max(8, int(np.hypot(*(b_ - a_)) / 2))
            segpts.append(a_ + np.linspace(0, 1, n_)[:, None] * (b_ - a_))
            seghw.append(np.full(n_, self.bond_w / 2 * self.pt_per_A() * ppt + margin))
        circ = np.array(circ)
        segpts = np.vstack(segpts) if segpts else np.zeros((0, 2))
        seghw = np.concatenate(seghw) if seghw else np.zeros(0)
        boxes = []
        clear = self.LABEL_CLEAR * fs * ppt               # Mindestabstand zwischen zwei Labels (px)

        def cost(x0, y0, x1, y1, near):
            """Kosten aller Kandidaten eines Labels auf einmal (Spalten n×1); near: was sie überhaupt erreichen können."""
            ci, sp, sh, bs = near
            c = np.zeros(len(x0))
            if len(ci):
                d = np.hypot(np.clip(ci[:, 0], x0, x1) - ci[:, 0], np.clip(ci[:, 1], y0, y1) - ci[:, 1])
                c += np.clip(ci[:, 2] - d, 0, None).sum(axis=1) * 2
            if len(sp):
                dx = np.maximum(np.maximum(x0 - sp[:, 0], sp[:, 0] - x1), 0)
                dy = np.maximum(np.maximum(y0 - sp[:, 1], sp[:, 1] - y1), 0)
                over = np.clip(sh - np.hypot(dx, dy), 0, None)
                c += 40.0 * np.count_nonzero(over, axis=1) + 10.0 * over.sum(axis=1)
            if len(bs):
                ox = np.minimum(x1, bs[:, 2]) - np.maximum(x0, bs[:, 0])
                oy = np.minimum(y1, bs[:, 3]) - np.maximum(y0, bs[:, 1])
                c += np.where((ox > 0) & (oy > 0), 3.0 * ox * oy, 0).sum(axis=1)
                # näher als `clear`: las sich als ein Label („C1 C2“, Windows-Bericht 2026-11-20); teurer als ein Ring
                # weiter außen (Pfad 3D: C6/H36 knapp unter `clear`, Sichtung 1.4.0)
                c += np.where((ox > -clear) & (oy > -clear), 60.0 + 6.0 * (clear + np.minimum(ox, oy)), 0).sum(axis=1)
            return c + np.where((x0 < 0) | (y0 < 0) | (x1 > W) | (y1 > H), 1e4, 0)[:, 0]

        def hits(bx):
            """Label liegt auf einer Bindung (Linie selbst, ohne Rand) oder einem Atom."""
            x0, y0, x1, y1 = bx
            if len(circ):
                d = np.hypot(np.clip(circ[:, 0], x0, x1) - circ[:, 0], np.clip(circ[:, 1], y0, y1) - circ[:, 1])
                if (circ[:, 2] - d > 1.0).any():
                    return True
            if len(segpts):
                dx = np.maximum(np.maximum(x0 - segpts[:, 0], segpts[:, 0] - x1), 0)
                dy = np.maximum(np.maximum(y0 - segpts[:, 1], segpts[:, 1] - y1), 0)
                if (seghw - margin - np.hypot(dx, dy) > 0).any():
                    return True
            return False
        sizes = {}
        for key, ann, it in todo:
            bb = ann.get_window_extent(rend)
            sizes[key] = (bb.width, bb.height)
        # 1) gespeicherte Versätze zuerst eintragen – außer sie liegen (z. B. nach dem Drehen) auf einer Bindung oder
        #    einem Atom; dann wird das Label wie ein neues platziert
        kept = set()
        for key, ann, it in todo:
            pos = self.layout.get(key)
            if pos and len(pos) == 2:
                cx, cy = tr.transform((it["x"], it["y"]))
                w, h = sizes[key]
                bx = cx + pos[0] * ppt, cy + pos[1] * ppt
                box = (bx[0] - w / 2, bx[1] - h / 2, bx[0] + w / 2, bx[1] + h / 2)
                if hits(box):
                    continue
                ann.xyann = (float(pos[0]), float(pos[1]))
                boxes.append(box)
                kept.add(key)
        # 2) übrige: beste von 16 Richtungen, Abstand = Umriss + Rand
        ang = np.linspace(0, 2 * np.pi, 16, endpoint=False)
        ux, uy = np.array([math.cos(a) for a in ang]), np.array([math.sin(a) for a in ang])
        rings = (1.0, 1.35, 1.7, 2.1, 2.6, 3.2)
        hwmax = float(seghw.max()) if len(seghw) else 0.0
        placed, n_ = np.zeros((len(todo), 4)), len(boxes)
        placed[:n_] = np.array(boxes).reshape(-1, 4)
        for key, ann, it in todo:
            if key in kept:
                continue
            cx, cy = tr.transform((it["x"], it["y"]))
            w, h = sizes[key]
            rpx = np.array([abs(tr.transform((it["x"] + _radius_along(it, a, b), it["y"]))[0] - cx) for a, b in zip(ux, uy)])
            # Abstand so, dass die Textbox den Umriss gerade nicht berührt
            base = rpx + np.abs(ux) * w / 2 + np.abs(uy) * h / 2 + 3.0 * ppt
            rx, ry = float(base.max()) * rings[-1] + w / 2, float(base.max()) * rings[-1] + h / 2      # weiter reicht keine Box
            ci = circ[(np.abs(circ[:, 0] - cx) < rx + circ[:, 2]) & (np.abs(circ[:, 1] - cy) < ry + circ[:, 2])]
            m = (np.abs(segpts[:, 0] - cx) < rx + hwmax) & (np.abs(segpts[:, 1] - cy) < ry + hwmax)
            bs = placed[:n_]
            bs = bs[(bs[:, 0] < cx + rx + clear) & (bs[:, 2] > cx - rx - clear)
                    & (bs[:, 1] < cy + ry + clear) & (bs[:, 3] > cy - ry - clear)]
            near, best = (ci, segpts[m], seghw[m], bs), None
            for rr in rings:
                if best is not None and best[0] <= (rr - 1) * 40:      # weiter außen kostet schon der Abstand mehr
                    break
                dist = base * rr
                px, py = cx + ux * dist, cy + uy * dist
                bx = np.array([px - w / 2, py - h / 2, px + w / 2, py + h / 2])
                c = cost(*(v[:, None] for v in bx), near) + (rr - 1) * 40 + 0.01 * ang
                i = int(np.argmin(c))
                if best is None or c[i] < best[0]:
                    best = (float(c[i]), bx[:, i], float(ux[i] * dist[i] / ppt), float(uy[i] * dist[i] / ppt))
            _, bx, ox, oy = best
            ann.xyann = (round(ox, 1), round(oy, 1))
            placed[n_] = bx
            n_ += 1
        have = set(map(id, self.order))
        self.order += [a for a in self.ann_items.values() if id(a) not in have]
        self.auto_pos = self.current_layout()

    def _footnote(self):
        """Keine Symmetrie-Fußnote im Bild (Nutzerwunsch: wirkte wie ein loses „xyz“ unten links); die erzeugten Atome
        bleiben an ihrem Label erkennbar, die Codes stehen in den Parametertabellen."""
        self.foot = None

    # -- Schnittstelle Export/Tab ---------------------------------------------------------
    def current_layout(self):
        out = {}
        for key, ann in self.ann_items.items():
            out[key] = [round(float(v), 1) for v in ann.xyann]
        return out

    def data_per_px(self):
        x0, x1 = self.ax.get_xlim()
        return (x1 - x0) / max(1.0, self.ax.bbox.width)

    def export(self):
        from matplotlib.transforms import Bbox
        out = Path(self.cfg["output"])
        out.parent.mkdir(parents=True, exist_ok=True)
        paths = [out] + [out.with_suffix("." + e.lstrip(".")) for e in self.cfg["extra_formats"]]
        W, H = self.fig.get_size_inches()
        kw = dict(dpi=self.cfg["dpi"], bbox_inches=Bbox.from_bounds(0, 0, W, H), facecolor=self.bg_face,
                  transparent=self.bg_transparent)
        from elucida.core import images as IMG
        with ORB.scaled_once():                               # Reihenfolge der Dateien nie ändern: die Lage mancher Pfeile hängt
            # an der Auflösung, in der zuletzt gezeichnet wurde
            for p in dict.fromkeys(paths):
                progress.tick()
                fast = {"pil_kwargs": {"compress_level": 1}} if p.suffix.lower() == ".png" and self.cfg.get("png_fast") else {}
                if p.suffix.lower() == ".tif":
                    IMG.save_tiff(self.fig, p, **kw)
                    continue
                with matplotlib.rc_context({"svg.fonttype": "path"}):
                    self.fig.savefig(p, **kw, **fast)
                if p.suffix.lower() == ".svg":
                    IMG.svg_defs_first(p)
        return paths


class PackFigure(XrayFigure):
    """Packungsbild (Paket C 1.2.0): XrayFigure des Zellinhalts (PackMol) mit Zellkanten, Achsen a, b, c und den
    gezeigten Abständen als gestrichelte Linien mit Wert. cell = (Kanten, Achsen) kartesisch; contacts = [dict(p1, p2,
    text, cents)] kartesisch (Zellverschiebung schon eingerechnet). Die Zelle zählt zur Bildausdehnung."""

    def __init__(self, cfg, mol, R, opts, layout, fig, cell=None, contacts=(), **kw):
        self._cell, self._contacts = cell, list(contacts)
        super().__init__(cfg, mol, R, opts, layout, fig, **kw)
        self._draw_pack()

    def orbital_outline(self):
        """Ausdehnung um die Zellecken erweitern (sonst schnitte das Bild Kanten ab, die kein Atom erreicht)."""
        if not getattr(self, "_cell", None):
            return []
        P = np.array([p for e_ in self._cell[0] for p in e_])
        Q = (P - self.center) @ self.R.T
        return [(float(Q[:, 0].min()), float(Q[:, 1].min())), (float(Q[:, 0].max()), float(Q[:, 1].max()))]

    def _xy(self, p):
        q = self.R @ (np.asarray(p, float) - self.center)
        return float(q[0]), float(q[1])

    def _draw_pack(self):
        sc = self.cfg.get("scale", 1.0)
        fs = label_pt(self.cfg, self.opts.get("label_size"))
        halo = [PE.withStroke(linewidth=2.4 * sc, foreground=self.bg_show)]
        if self._cell:
            edges, axes = self._cell
            for p, q in edges:
                (x1, y1), (x2, y2) = self._xy(p), self._xy(q)
                self.ax.plot([x1, x2], [y1, y2], color="black", lw=max(0.6, 0.8 * sc), zorder=1,
                             solid_capstyle="round")
            lens = {k: math.dist(self._xy(o), self._xy(e_)) for k, (o, e_) in axes.items()}
            top = max(lens.values()) or 1.0
            for k, (o, e_) in axes.items():
                if lens[k] < 0.15 * top:                   # Blickachse (zeigt zum Betrachter): ohne Beschriftung
                    continue
                (x0, y0), (x1, y1) = self._xy(o), self._xy(e_)
                d = np.array([x1 - x0, y1 - y0]) / max(lens[k], 1e-9)
                self.ax.text(x1 + 0.45 * d[0], y1 + 0.45 * d[1], k, fontsize=fs * 1.1, style="italic",
                             ha="center", va="center", zorder=52, path_effects=halo)
        col = self.opts.get("contact_color") or PACK_COLOR
        placed = []                                        # schon gesetzte Werte: nicht übereinander
        from matplotlib.backends.backend_agg import RendererAgg
        W_, H_ = self.fig.get_size_inches() * self.fig.dpi
        rend = RendererAgg(int(W_), int(H_), self.fig.dpi)
        inv = self.ax.transData.inverted()
        for c in self._contacts:
            (x1, y1), (x2, y2) = self._xy(c["p1"]), self._xy(c["p2"])
            self.ax.plot([x1, x2], [y1, y2], color=col, lw=max(0.8, 1.0 * sc), ls=(0, (4, 2.5)), zorder=50,
                         dash_capstyle="round")
            for cg in c.get("cents") or ():
                self.ax.plot(*self._xy(cg), marker="o", ms=3.5 * sc, color=col, zorder=50.5)
            # Wert neben der Linie: unter den Stellen beidseits der Mitte (senkrecht versetzt, 0.6–3 Å) die, deren
            # Textkasten die wenigsten Atome und keinen schon gesetzten Wert überdeckt (nicht auf dem Motiv)
            L_ = math.hypot(x2 - x1, y2 - y1)
            nx, ny = ((-(y2 - y1) / L_, (x2 - x1) / L_) if L_ > 0.3 else (0.0, 1.0))
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            t_ = self.ax.text(mx, my, c["text"], fontsize=fs, color=col, zorder=53, path_effects=halo, va="center")
            best = None
            for dist in (0.6, 1.2, 1.8, 2.4, 3.0):
                for sgn in (1, -1):
                    sx = sgn * nx
                    t_.set_position((mx + sgn * nx * dist, my + sgn * ny * dist))
                    t_.set_ha("left" if sx > 0.3 else "right" if sx < -0.3 else "center")
                    bb = t_.get_window_extent(rend).transformed(inv)
                    n_ = sum(1 for it in self.scene["atoms"] if bb.x0 - 0.3 <= it["x"] <= bb.x1 + 0.3
                             and bb.y0 - 0.3 <= it["y"] <= bb.y1 + 0.3)
                    n_ += 100 * sum(1 for q in placed if bb.overlaps(q))
                    if best is None or n_ < best[0]:
                        best = (n_, t_.get_position(), t_.get_ha(), bb)
                if best[0] == 0:
                    break
            t_.set_position(best[1])
            t_.set_ha(best[2])
            placed.append(best[3])


FILL = 0.94                    # Vorgabe-Ansicht: Motiv samt Beschriftung füllt die Zeichenfläche bis auf diesen Rand


def content_box(F):
    """Rahmen (Pixel) um Atome, Orbitalflächen, Beschriftungen, Texte und Linien der Abbildung (ohne Fußnote)."""
    rend = F.fig.canvas.get_renderer()
    pts = [(it["x"] + sx * max(it["w"], it["h"]) / 2, it["y"] + sy * max(it["w"], it["h"]) / 2)
           for it in F.scene["atoms"] for sx in (-1, 1) for sy in (-1, 1)] + F.orbital_outline()
    P = F.ax.transData.transform(pts) if pts else np.zeros((1, 2))
    lo, hi = P.min(axis=0), P.max(axis=0)
    for a in list(F.ax.texts) + list(F.ax.lines):
        if a is getattr(F, "foot", None) or not a.get_visible():
            continue
        b = a.get_window_extent(rend)
        if 0 < b.width < 1e5 and 0 < b.height < 1e5:
            lo, hi = np.minimum(lo, (b.x0, b.y0)), np.maximum(hi, (b.x1, b.y1))
    return float(lo[0]), float(lo[1]), float(hi[0]), float(hi[1])


def fill_rotation(R, pts, size, pad=1.5):
    """Ansicht R in der Bildebene gedreht (Blickrichtung bleibt), sodass die Punkte (Å, kartesisch) die Fläche
    size = (Breite, Höhe) am besten füllen; pad (Å) je Seite für Beschriftungen. Nur bei deutlichem Gewinn (> 5 %)
    gegenüber R selbst, sonst bleibt die gewohnte Lage (Achse waagerecht)."""
    P = np.asarray(pts, float)
    if len(P) < 2:
        return R
    Q = (P - P.mean(axis=0)) @ np.asarray(R, float)[:2].T
    W, H = size

    def score(a):
        c, s_ = math.cos(a), math.sin(a)
        x, y = Q[:, 0] * c - Q[:, 1] * s_, Q[:, 0] * s_ + Q[:, 1] * c
        return min(W / (np.ptp(x) + 2 * pad), H / (np.ptp(y) + 2 * pad))
    best = max((math.radians(d) for d in range(0, 180, 3)), key=score)
    return rot("z", best) @ R if score(best) > 1.05 * score(0.0) else R


def fitted_view(make, fill=FILL):
    """Vorgabe-Ansicht, die die Fläche füllt (Regel „Abbildung“ in new-views.md): make(z, shift) -> XrayFigure mit
    Zoom-Faktor z und Verschiebung shift (Å) zusätzlich zur Ansicht des Nutzers. Beschriftungen haben feste Größe,
    deshalb in bis zu drei Schritten: messen, Maßstab und Lage nachziehen. Setzt F._auto_zoom/_auto_pan."""
    z, shift = 1.0, np.zeros(2)
    for step in range(3):
        F = make(z, shift)
        x0, y0, x1, y1 = content_box(F)
        W, H = F.fig.get_size_inches() * F.fig.dpi
        f = min(fill * W / max(1.0, x1 - x0), fill * H / max(1.0, y1 - y0))
        dpp = F.data_per_px()
        move = np.array([(x0 + x1) / 2 - W / 2, (y0 + y1) / 2 - H / 2]) * dpp
        if step == 2 or (abs(f - 1.0) < 0.02 and np.abs(move / dpp).max() < 2):
            break
        z, shift = z * f, shift + move
    F._auto_zoom, F._auto_pan = z, shift.copy()
    return F


def save_tight(F, svg):
    """Abbildung eng um das Molekül beschnitten (wie in der SI): SVG (Vektor, Text als Pfade) + PNG-Ersatz (600 dpi).
    -> (PNG, Breite cm, Höhe cm, SVG) für SI.write_docx."""
    from matplotlib.transforms import Bbox
    from elucida.core import images as IMG
    svg = Path(svg)
    svg.parent.mkdir(parents=True, exist_ok=True)
    rend = F.fig.canvas.get_renderer()
    # Atome über ihre Umrisse (get_window_extent der Polygone ist dafür nicht verlässlich), Text über seine Box
    pts = [(it["x"] + sx * max(it["w"], it["h"]) / 2, it["y"] + sy * max(it["w"], it["h"]) / 2)
           for it in F.scene["atoms"] for sx in (-1, 1) for sy in (-1, 1)] + F.orbital_outline()
    boxes = [Bbox.from_extents(*F.ax.transData.transform(pts).min(axis=0), *F.ax.transData.transform(pts).max(axis=0))
             ] if pts else []
    boxes += [a.get_window_extent(rend) for a in list(F.ann_items.values()) + ([F.foot] if F.foot else [])
              if a.get_visible()]
    boxes = [b for b in boxes if b.width > 0 and b.height > 0 and b.width < 1e5]
    bb = Bbox.union(boxes).transformed(F.fig.dpi_scale_trans.inverted()).padded(0.06)
    W, H = F.fig.get_size_inches()
    bb = Bbox.from_extents(max(0, bb.x0), max(0, bb.y0), min(W, bb.x1), min(H, bb.y1))
    with matplotlib.rc_context({"svg.fonttype": "path"}):
        kw = dict(bbox_inches=bb, facecolor=F.bg_face, transparent=F.bg_transparent)
        progress.tick()
        F.fig.savefig(svg, dpi=ORB.ORB_MAX_DPI, **kw)      # Orbitalbild im SVG so fein wie im PNG (sonst 90 dpi)
        progress.tick()
        F.fig.savefig(svg.with_suffix(".png"), dpi=600, pil_kwargs={"compress_level": 1}, **kw)   # docx packt nochmal
    IMG.svg_defs_first(svg)
    PRE.remember(svg.with_suffix(".png"), F, bb.width * 2.54, bb.height * 2.54, bonds=True)     # Schrift für die Prüfung der SI
    return str(svg.with_suffix(".png")), bb.width * 2.54, bb.height * 2.54, str(svg)


# ---------------------------------------------------------------------------- Maus
ROD_LIFT = 0.30                                             # Å: parallele Stäbe einer Bindung, der spätere liegt oben


def _scene_box(sc):
    """Umriss der Szene (Å): Atome, Stäbe und Isofläche -> (x0, x1, y0, y1)."""
    P = sc["prims"]
    xy, r = np.concatenate([P[:, :2], P[P[:, 12] > 0, 4:6]]), float(P[:, [3, 7]].max())
    lo, hi = xy.min(axis=0) - r, xy.max(axis=0) + r
    S = sc["orb"]["S"] if sc["orb"] is not None else ()
    if len(S):
        m = float(np.linalg.norm(sc["orb"]["vol"].axes.sum(axis=0)))
        lo, hi = np.minimum(lo, S[:, :2].min(axis=0) - m), np.maximum(hi, S[:, :2].max(axis=0) + m)
    return lo[0], hi[0], lo[1], hi[1]


def _symbol_atlas(els, fs, dpi):
    """Elementsymbole wie `_elem_labels` (gleiche Schrift, Größe fs pt bei dpi, Umriss) als Masken nebeneinander:
    -> (h×w×2 uint8: Schrift, Schrift mit Umriss; doppelte Auflösung), {Element: Spalte}, Seitenlänge in Bildpixeln."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg as Agg
    from matplotlib.figure import Figure as Fig
    side = int(math.ceil(2.4 * fs * dpi / 72)) + 2
    n = 2 * side
    fig = Fig(figsize=(len(els) * n / 100, n / 100), dpi=100)
    can, size, out = Agg(fig), fs * dpi / 72 * 2 * 72 / 100, []
    for edge in (None, ORB.IBO_LABEL_EDGE * size):
        fig.clear()
        fig.patch.set_facecolor("black")
        for j, el in enumerate(els):
            fig.text((j + 0.5) / len(els), 0.5, el, ha="center", va="center", fontsize=size, color="white",
                     family=core.installed_fonts(ORB.IBO_LABEL_FONTS),
                     path_effects=[PE.Normal() if edge is None else PE.withStroke(linewidth=edge, foreground="white")])
        can.draw()
        out.append(np.asarray(can.buffer_rgba())[..., 0].copy())
    return np.stack(out, -1), {el: j for j, el in enumerate(els)}, side


class XrayMouse:
    """Ziehen = Drehen (Blitting: nur das Molekül neu zeichnen), rechte/mittlere Taste = Verschieben,
    Mausrad = Zoom, Klick = Atom wählen (vorderstes gewinnt), Klick auf ein Label wählt es (orange), erst dann verschiebt
    Ziehen dieses Label: bei vielen Labels träfe sonst fast jedes Ziehen eines statt das Molekül zu drehen;
    Shift + Rahmen ziehen = mehrere Atome für Labels an/aus (tab.atoms_boxed)."""

    CLICK_PX = 4

    def __init__(self, F, tab):
        self.F, self.tab = F, tab
        self.fast = None                                   # Hintergrundfarbe, solange die Grafikkarte das ganze Bild zeichnet
        self.sprites = None                                # Labels dabei als fertige Bilder (`_labels_rigid`)
        self.dead = False                                  # Abbildung ersetzt
        self.mode, self.start, self.moved, self._bg = None, None, False, None
        self.box = None
        self.label, self._over = None, None                # gewähltes Label (Annotation, Farben vorher); Label unter dem Klick
        c = F.fig.canvas
        c.orb_background = True                            # interaktive Vorschau: volle Orbitalbilder im Hintergrund (1.5.0)
        self.cids = [c.mpl_connect("button_press_event", self.press),
                     c.mpl_connect("motion_notify_event", self.move),
                     c.mpl_connect("button_release_event", self.release),
                     c.mpl_connect("scroll_event", self.scroll)]
        if SCENE.wanted() and SCENE._S["ok"] is None:      # Einrichtung (Shader) einmal je Sitzung vor dem ersten Ziehen
            QTimer.singleShot(600, c, self._warm)

    def _warm(self):
        if self.dead or self.mode is not None or SCENE._S["ok"] is not None or not SCENE.wanted():
            return
        prepare = getattr(self.F, "gpu_prepare", None)
        if self.F.fig.canvas.isVisible() and type(self) is XrayMouse and prepare is not None and prepare():
            try:
                SCENE.render(self.F.gpu_scene(1.0 / self.F.data_per_px()), 64, 48)
            except Exception as ex:                        # noqa: BLE001 – beim Drehen zeichnet matplotlib
                SCENE.fail(str(ex) or type(ex).__name__)

    def disconnect(self):
        if self._bg is not None:                           # ersetzt, während das Mausrad noch zoomt
            self._end()
        self.dead, self.fast = True, None
        if getattr(self, "_zoom_timer", None) is not None:
            self._zoom_timer.stop()
        for cid in self.cids:
            self.F.fig.canvas.mpl_disconnect(cid)
        try:
            self.pick_label(None)
        except Exception:                                  # Abbildung schon geleert
            pass

    def _over_label(self, ev):
        return next((a for a in reversed(list(self.F.ann_items.values())) if a.contains(ev)[0]), None)

    def pick_label(self, ann):
        """Label wählen (None: keines): orange und mit der Maus verschiebbar."""
        if self.label is not None:
            old, color, edge = self.label
            old.draggable(False)
            old.set_color(color)
            if edge is not None:
                old.arrow_patch.set_color(edge)
            self.label = None
        if ann is not None:
            arrow = ann.arrow_patch
            self.label = (ann, ann.get_color(), arrow.get_edgecolor() if arrow is not None else None)
            ann.set_color(SEL_COLOR)
            if arrow is not None:
                arrow.set_color(SEL_COLOR)
            ann.draggable(True, use_blit=True)

    def press(self, ev):
        if ev.x is None:
            return
        if ev.dblclick and ev.button == 1:
            k = self.hit(ev)
            self.mode = None
            if k is not None:
                self.tab.atom_double_clicked(k)
            return
        if ev.button == 1 and "shift" in (ev.key or "") and ev.xdata is not None:
            from matplotlib.patches import Rectangle
            self.mode, self.start = "box", (ev.xdata, ev.ydata)
            self.box = Rectangle(self.start, 0, 0, fill=True, fc=(0.23, 0.51, 0.96, 0.08), ec="#3b82f6", lw=0.8,
                                 ls="--", zorder=1e6)
            self.F.ax.add_patch(self.box)
            return
        self._over = self._over_label(ev) if ev.button == 1 else None
        if self._over is not None and self.label is not None and self._over is self.label[0]:
            self.mode = "label"
            return
        self.mode = "rot" if ev.button == 1 else "pan"
        self.start = (ev.x, ev.y)
        self.R0 = self.F.R.copy()
        self.pan0 = list(self.F.pan)
        self.moved = False

    def _start_blit(self):
        canvas = self.F.fig.canvas
        if not getattr(canvas, "supports_blit", False):
            return
        for a in self.F.artists():
            a.set_animated(True)
        canvas.draw()
        self._bg = canvas.copy_from_bbox(self.F.fig.bbox)
        from elucida.app import canvas_theme as CANVAS
        CANVAS.moving(canvas, True)                        # dunkler Canvas: Umrechnung nur auf langsamen Rechnern gröber

    # -- Tempo beim Drehen -------------------------------------------------------------------
    @property
    def pace(self):
        """Auflösung beim Drehen, je Zeichenfläche gemerkt (überlebt den Neuaufbau der Abbildung nach dem Loslassen)."""
        return self.F.fig.canvas.__dict__.setdefault("_pace", PACE.Pace())

    def _begin(self):
        """Bewegung beginnt: Grafikkarte (ganzes Bild) oder matplotlib mit Atomen in vereinfachten Umrissen."""
        self._start_blit()
        self.fast = self._gpu_ready()
        canvas, art = self.F.fig.canvas, getattr(self.F, "orb_art", None)
        size = (tuple(canvas.get_width_height(physical=True)), self.fast is not None, id((getattr(self.F, "orb", None) or {}).get("vol")))
        if canvas.__dict__.get("_pace_for") != size:
            canvas.__dict__["_pace_for"] = size
            self.pace.forget()
        guess = None
        if self.fast is None:
            self.F.set_drag(True)
            guess = art.drag_guess() if art is not None else None
        else:
            self._crop = [0, 0]
            self.sprites = self._labels_rigid()
            if art is not None:                            # Dreiecksnetz (AICD) zeichnet matplotlib über den Atomen
                art.drag = True
        self.pace.begin(guess)
        self._frames = 0

    def _gpu_ready(self):
        """Hintergrundfarbe (RGB 0..1), wenn die Grafikkarte das ganze Bild zeichnen kann, sonst None."""
        prepare = getattr(self.F, "gpu_prepare", None)
        if prepare is None or self._bg is None or not SCENE.wanted() or not self.F.fig.canvas.isVisible():
            return None
        a = np.asarray(memoryview(self._bg))
        if not (a == a[0, 0]).all() or not prepare():      # fester Inhalt unter den Atomen: matplotlib
            return None
        return tuple(a[0, 0, :3] / 255.0)

    def _blit(self):
        """Ein Bild der Bewegung zeichnen; die Rechenzeit steuert die Auflösung der nächsten. Das Warten auf den
        Bildschirm (Qt blockiert im Malen bis zum nächsten Bildwechsel) zählt nicht: es hängt nicht von uns ab."""
        t0, turned, self._turn_s = time.perf_counter(), getattr(self, "_turn_s", 0.0), 0.0
        part = None
        if self.fast is not None:
            try:
                part = self._gpu_blit()
            except Exception as ex:                        # noqa: BLE001 – Rückfall: matplotlib zeichnet weiter
                SCENE.fail(str(ex) or type(ex).__name__)
                self.fast = None
                STAGE.DragStage.of(self.F.fig.canvas).leave()
                self.F.set_drag(True)
                self.F.set_view(self.F.R)
        if part is None:
            canvas = self.F.fig.canvas
            if self._bg is None:
                canvas.draw_idle()
                return
            art = getattr(self.F, "orb_art", None)
            if art is not None:
                art.spent = 0.0
            canvas.restore_region(self._bg)
            for a in sorted(self.F.artists(), key=lambda a: a.get_zorder()):
                self.F.ax.draw_artist(a)
            self._show_buffer(t0)
            part = art.spent if art is not None else getattr(self.F, "spent", 0.0)
        self._frames = getattr(self, "_frames", 0) + 1
        if self._frames > 1:                               # das erste Bild richtet ein (Gitter laden, Puffer anlegen)
            self._work_s += turned                         # Lagen neu setzen (vor dem Malen) gehört dazu
            self.pace.add(self._work_s, part)

    def _show_buffer(self, t0):
        """Puffer der Zeichenfläche zeigen; Rechenzeit seit t0 samt Umrechnung für den dunklen Canvas merken."""
        canvas = self.F.fig.canvas
        done = time.perf_counter() - t0
        canvas.blit(self.F.fig.bbox)
        ef = getattr(canvas, "_canvas_invert", None)
        self._work_s = done + (ef.draw_s if ef is not None and ef.isEnabled() else 0.0)

    def _labels_rigid(self):
        """Labels als fertige kleine Bilder [(Annotation, Versatz x, y zum Ankerpunkt in Pixeln, QImage)]: beim Drehen wandern
        sie mit ihrem Atom, ohne neu gesetzt zu werden. None: etwas anderes liegt über den Atomen (Ringe, Dreiecksnetz,
        mehrere Pfeile von einem Label), dann zeichnet matplotlib darüber."""
        from matplotlib.backends.backend_agg import RendererAgg
        from matplotlib.text import Annotation
        F, canvas, out = self.F, self.F.fig.canvas, []
        over = [a for a in F._gpu["over"] if a.get_visible()]
        if canvas.parentWidget() is None or any(type(a) is not Annotation or a.xycoords != "data" or a.anncoords != "offset points" for a in over):
            return None
        if not over:
            return out
        H, W = np.asarray(canvas.buffer_rgba()).shape[:2]
        r = RendererAgg(W, H, F.fig.dpi)
        buf = np.asarray(r.buffer_rgba())
        for a in over:
            a.draw(r)
            bb = a.get_window_extent(r)
            x0, x1, y0, y1 = max(0, int(bb.x0) - 6), min(W, int(bb.x1) + 7), max(0, int(bb.y0) - 6), min(H, int(bb.y1) + 7)
            if x0 >= x1 or y0 >= y1 or not buf[H - y1:H - y0, x0:x1, 3].any():
                return None                                # außerhalb: käme beim Drehen ohne Bild herein
            ax, ay = F.ax.transData.transform(a.xy)
            out.append((a, x0 - ax, y1 - ay, STAGE.label_image(buf[H - y1:H - y0, x0:x1])))
            buf[H - y1:H - y0, x0:x1] = 0
        return out

    def _stage_blit(self, scale=None):
        """Bild der Grafikkarte unmittelbar auf der Bühne über der Zeichenfläche; gerechnet wird nur der Ausschnitt mit
        Inhalt."""
        F, canvas = self.F, self.F.fig.canvas
        W, H = canvas.get_width_height(physical=True)
        t0 = time.perf_counter()
        sc = F.gpu_scene(1.0 / F.data_per_px(), self.fast)
        (xa, xb), (ya, yb) = sc["xlim"], sc["ylim"]
        dx, dy = (xb - xa) / W, (yb - ya) / H              # nicht ganz gleich: die Fläche hat ganze Pixel
        bx0, bx1, by0, by1 = _scene_box(sc)
        side = []
        for lo, hi, a, n, k, d in ((bx0, bx1, xa, W, 0, dx), (by0, by1, ya, H, 1, dy)):
            lo, hi = max(0.0, (lo - a) / d - 2), min(float(n), (hi - a) / d + 2)
            m = min(n, max(self._crop[k], int(math.ceil((hi - lo) / 64)) * 64, 64))   # wächst nur: Bildgröße der Karte bleibt
            self._crop[k] = m
            side.append((min(max(0, int((lo + hi - m) / 2)), n - m), m))
        (x0, w), (y0, h) = side
        sc.update(xlim=(xa + x0 * dx, xa + (x0 + w) * dx), ylim=(ya + y0 * dy, ya + (y0 + h) * dy))
        img = SCENE.render(sc, w, h, scale or self.pace.scale, "light")
        items = [(x0, H - y0 - h, w, h, img)]
        part = time.perf_counter() - t0
        for a, ox, oy, pic in self.sprites:
            ax, ay = F.ax.transData.transform(a.xy)
            items.append((round(ax + ox), H - round(ay + oy), pic.width(), pic.height(), pic))
        stage, done = STAGE.DragStage.of(canvas), time.perf_counter() - t0
        stage.show_frame(items, self.fast)
        self._work_s = done + stage.paint_s
        return part + stage.paint_s

    def _gpu_blit(self):
        """Atome, Symbole und Orbital von der Grafikkarte: auf die Bühne oder, wenn matplotlib noch etwas darüber zeichnen
        muss, in den Puffer der Zeichenfläche."""
        if self.sprites is not None:
            return self._stage_blit()
        F, canvas = self.F, self.F.fig.canvas
        buf = np.asarray(canvas.buffer_rgba())
        H, W = buf.shape[:2]
        t0 = time.perf_counter()
        img = SCENE.render(F.gpu_scene(1.0 / F.data_per_px(), self.fast), W, H, self.pace.scale)
        np.copyto(buf, img)
        part = time.perf_counter() - t0
        art = F.orb_art
        if art is not None:
            art.spent = 0.0
        for a in F._gpu["over"]:
            F.ax.draw_artist(a)
        self._show_buffer(t0)
        return part + (art.spent if art is not None else 0.0)

    def _last_frame(self):
        """Loslassen: sofort ein Bild in voller Auflösung, es bleibt stehen, bis die Zeichenfläche fertig ist."""
        stage = STAGE.DragStage.of(self.F.fig.canvas)
        if stage.isVisible():
            if self.pace.scale < 1:
                try:
                    self._stage_blit(1.0)
                except Exception as ex:                    # noqa: BLE001 – das letzte Ziehbild bleibt
                    SCENE.fail(str(ex) or type(ex).__name__)
            stage.settle()

    def _end(self):
        """Bewegung zu Ende: alles wieder von matplotlib in voller Auflösung (beim nächsten Zeichnen). -> war die
        Grafikkarte am Werk (dann stehen die Atome von matplotlib noch in der alten Ansicht)."""
        from elucida.app import canvas_theme as CANVAS
        CANVAS.moving(self.F.fig.canvas, False)
        if self.fast is not None and self.sprites is not None:
            self._last_frame()
        fast, self.fast = self.fast is not None, None
        if fast and getattr(self.F, "orb_art", None) is not None:
            self.F.orb_art.drag, self.F.orb_art.stale = False, True
        if self._bg is not None:
            for a in self.F.artists():
                a.set_animated(False)
            self._bg = None
        return fast

    def move(self, ev):
        if ev.x is None:
            return
        if self.mode == "box":
            if ev.xdata is not None and self.box is not None:
                self.box.set_bounds(self.start[0], self.start[1], ev.xdata - self.start[0], ev.ydata - self.start[1])
                self.F.fig.canvas.draw_idle()
            return
        if self.mode in ("rot", "pan"):
            dx, dy = ev.x - self.start[0], ev.y - self.start[1]
            if not self.moved and math.hypot(dx, dy) < self.CLICK_PX:
                return
            if not self.moved:
                self.moved = True
                if self._bg is None:                       # sonst zoomt das Mausrad gerade noch
                    self._begin()
            if self.mode == "rot":
                s = 2.5 * math.pi / max(200.0, min(self.F.fig.bbox.width, self.F.fig.bbox.height))
                R, t0 = rot("y", dx * s) @ rot("x", -dy * s) @ self.R0, time.perf_counter()
                self.F.turn(R) if self.fast is not None else self.F.set_view(R)
                self._turn_s = time.perf_counter() - t0
            else:
                d = self.F.data_per_px()
                if self._bg is not None and self.fast is None:   # Verschieben ändert die Achsengrenzen -> ohne Blitting
                    for a in self.F.artists():
                        a.set_animated(False)
                    self._bg = None
                self.F.set_zoom_pan(pan=(self.pan0[0] - dx * d, self.pan0[1] - dy * d))
            self._blit()
        elif self.mode is None:
            hit = self.hit(ev)
            self.tab.hover_atom(hit)

    def boxed(self):
        """Atome, deren Mitte im gezogenen Rahmen liegt (Bildkoordinaten der Szene)."""
        if self.box is None or self.F.scene is None:
            return []
        x0, y0 = self.box.get_x(), self.box.get_y()
        x1, y1 = x0 + self.box.get_width(), y0 + self.box.get_height()
        x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
        return [it["k"] for it in self.F.scene["atoms"] if x0 <= it["x"] <= x1 and y0 <= it["y"] <= y1]

    def hit(self, ev):
        if ev.xdata is None or self.F.scene is None:
            return None
        return pick(self.F.scene, ev.xdata, ev.ydata, tol=2 * self.F.data_per_px())

    def release(self, ev):
        mode, self.mode = self.mode, None
        if mode == "box":
            ks = self.boxed()
            self.box.remove()
            self.box = None
            self.F.fig.canvas.draw_idle()
            if ks:
                QTimer.singleShot(0, lambda: self.tab.atoms_boxed(ks))
            return
        if mode == "label":
            QTimer.singleShot(0, lambda: self.tab.labels_moved(self.F.current_layout()))
            return
        if mode is None:
            return
        if not self.moved:
            if mode == "rot":
                had = self.label is not None
                self.pick_label(self._over)
                if had or self._over is not None:
                    self.F.fig.canvas.draw_idle()
                if self._over is None:
                    self.tab.atom_clicked(self.hit(ev))
            return
        if getattr(self, "_zoom_timer", None) is not None:
            self._zoom_timer.stop()
        fast = self._end()
        if not fast:
            self.F.set_drag(False)
        self.F.fig.canvas.draw_idle()
        if mode == "rot":
            self.tab.view_changed(self.F.R)
        else:
            self.tab.pan_changed(self.F.pan)
        if fast and not self.dead:                         # Empfänger baut die Abbildung nicht (sofort) neu
            self.F.set_view(self.F.R)
        sync_view_buttons()

    def scroll(self, ev):
        if ev.x is None:
            return
        now = time.monotonic()
        if now - getattr(self, "_last", 0) < 0.03:      # Trackpads liefern sehr viele Ereignisse
            return
        self._last = now
        up = (ev.step > 0) if ev.step else (ev.button == "up")
        z = min(20.0, max(0.2, self.F.zoom * (1.08 if up else 1 / 1.08)))
        if self._bg is None and self.mode is None and SCENE.wanted() and self.F.gpu_prepare():
            self._begin()                                 # Zoomen zeichnet wie das Drehen auf der Grafikkarte …
        if self.mode is None and self._bg is not None and self.fast is None:
            self._end()                                   # … oder wie bisher matplotlib (auch nach einem Fehler der Karte)
        self.F.set_zoom_pan(zoom=z)
        if self.F.orb_art is not None or self.fast is not None:   # Orbital/Fläche: beim Zoomen wie beim Drehen (volle
            if self.fast is None:                         # Auflösung kostete ~1 s je Mausradschritt), nach dem letzten
                self.F.set_drag(True)                     # Schritt wieder voll
            if getattr(self, "_zoom_timer", None) is None:
                self._zoom_timer = QTimer(singleShot=True, interval=250)
                self._zoom_timer.timeout.connect(self._zoom_done)
            self._zoom_timer.start()
        if self.fast is not None:
            self._blit()
        else:
            self.F.fig.canvas.draw_idle()
        self.tab.zoom_changed(z)
        sync_view_buttons()

    def _zoom_done(self):
        if self.mode is None:                             # nicht mitten im Ziehen (das setzt beim Loslassen selbst zurück)
            if not self._end():
                self.F.set_drag(False)
            self.F.fig.canvas.draw_idle()


# ---------------------------------------------------------------------------- Tab
import uuid  # noqa: E402

from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure as MplFigure  # noqa: E402
from PySide6.QtCore import QEvent, QObject, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox,  # noqa: E402
                               QFileDialog, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)


class _WideFlip(QObject):
    """Ruft `cb` bei jeder Größenänderung von `view` (Tabellen nebeneinander oder untereinander neu setzen)."""

    def __init__(self, view, cb):
        super().__init__(view)
        self.cb, self.pending = cb, False
        view.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize and not self.pending:   # später: setHtml während des Zeichnens (Effekt der
            self.pending = True                                # Zeichenfläche, CanvasInvert) stürzte ab
            QTimer.singleShot(0, self, self._run)
        return False

    def _run(self):
        self.pending = False
        self.cb()


from elucida.core import uvvis as core  # noqa: E402
from elucida.app import drag_stage as STAGE  # noqa: E402
from elucida.app import project as PRJ  # noqa: E402
from elucida.app import removal as RM  # noqa: E402
from elucida.si import presets as PRE  # noqa: E402
from elucida.tabs import base as TABS  # noqa: E402
from elucida.tabs.late_page import Filled, Late  # noqa: E402
from elucida.tabs.layout_follow import follow_entries  # noqa: E402
from elucida.app.i18n import T, T_en  # noqa: E402
from elucida.tabs.ir_ea import copy_rich  # noqa: E402
from elucida.app import style as STYLE  # noqa: E402
from elucida.app.style import HINT_CSS, make_form  # noqa: E402

CAPTION_MAX = 8                       # bis zu so vielen ausgewählten Werten in der Bildunterschrift, sonst Tabellen
KIND_HEAD = {"bond": "Bond lengths [Å]", "angle": "Angles [°]", "torsion": "Torsion angles [°]"}
CALC_NOTE = "calculated from the atomic coordinates; no s.u. in the CIF"


class _Vis:
    """Minimale Figur-Attrappe, um XrayFigure._visible ohne Zeichnen zu nutzen (Bildunterschrift)."""

    def __init__(self, mol, opts):
        self.mol, self.opts = mol, opts
        self.wire = {k for k, a in enumerate(mol.atoms) if a["key"] in (opts.get("wire") or ())}


def label_size_spin(st):
    """Labelgröße in pt; 0 = wie unter Format → Text (Standard)."""
    sp = QDoubleSpinBox(decimals=1, minimum=0.0, maximum=30.0, singleStep=0.5, suffix=" pt",
                        value=float(st.get("label_pt", 0.0)))
    sp.setSpecialValueText(T("xr_label_size_std"))
    sp.setToolTip(T("xr_label_size_tip"))
    return sp


class LabelColorCombo(QComboBox):
    """Labelfarbe (X-Ray und DFT): schwarz (Standard), wie das Atom (zu helle Farben abgedunkelt, damit lesbar),
    eigene Farbe (Farbwähler, gespeichert als "#rrggbb") oder je Element (st["label_colors"], Dialog; Elemente ohne
    Eintrag wie das Atom); schreibt st["label_color"] und meldet über on_change. elements() -> Elemente der Daten."""

    def __init__(self, st, on_change, elements=None):
        super().__init__()
        self.st, self.on_change, self.elements = st, on_change, elements or (lambda: [])
        for key in ("black", "atom", "color", "element"):
            self.addItem(T("xr_label_color_" + key), key)
        self.sync()
        self.activated.connect(self._chosen)

    def value(self):
        v = self.st.get("label_color", "black")
        return v if v in ("black", "atom", "element") or (isinstance(v, str) and v.startswith("#")) else "black"

    def sync(self):
        from PySide6.QtGui import QColor, QIcon, QPixmap
        v = self.value()
        kind = v if v in ("black", "atom", "element") else "color"
        self.setItemText(2, T("bg_color_x", c=v) if kind == "color" else T("bg_color"))
        pm = QPixmap(12, 12)
        pm.fill(QColor(v if kind == "color" else "#000000"))
        self.setItemIcon(2, QIcon(pm))
        self.blockSignals(True)
        self.setCurrentIndex(self.findData(kind))
        self.blockSignals(False)

    def _chosen(self, _i):
        kind = self.currentData()
        if kind == "color":
            from PySide6.QtGui import QColor
            from PySide6.QtWidgets import QColorDialog
            cur = self.value()
            c = QColorDialog.getColor(QColor(cur if cur.startswith("#") else "#000000"), self, T("xr_label_color_pick"))
            if not c.isValid():
                self.sync()
                return
            kind = c.name()
        elif kind == "element":                          # jedes Mal den Dialog: dort werden die Farben gewählt
            if not self._per_element():
                self.sync()
                return
        if kind != self.value() or kind == "element":
            self.st["label_color"] = kind
            self.sync()
            self.on_change()


    def _per_element(self):
        """Dialog: Labelfarbe je Element (Start = Atomfarbe, abgedunkelt wie „Wie das Atom“). -> übernommen?"""
        from matplotlib.colors import to_hex
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGridLayout, QLabel, QVBoxLayout
        els = list(self.elements())
        if not els:
            return False
        style = self.st.get("style")
        cur = dict(self.st.get("label_colors") or {})
        new = {el: cur.get(el) or to_hex(label_color(el, self.st.get("colors") or {}, "atom", style)) for el in els}
        dlg = QDialog(self)
        dlg.setWindowTitle(T("xr_label_color_pick"))
        v = QVBoxLayout(dlg)
        grid = QGridLayout()
        for n, el in enumerate(els):
            grid.addWidget(QLabel(el), n // 4, 2 * (n % 4), Qt.AlignRight | Qt.AlignVCenter)
            b_ = TABS.color_button(new[el], lambda c, el=el: new.__setitem__(el, c))
            b_.setFixedSize(34, STYLE.CONTROL_H)
            grid.addWidget(b_, n // 4, 2 * (n % 4) + 1)
        v.addLayout(grid)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return False
        self.st["label_colors"] = dict(cur, **new)
        return True


def label_color_combo(st, on_change, elements=None):
    return LabelColorCombo(st, on_change, elements)


def label_color(el, colors, mode, style=None, per_element=None):
    """Farbe eines Atomlabels: schwarz (None), eigene Farbe ("#rrggbb"), je Element (per_element, sonst wie das Atom)
    oder Atomfarbe; helle Atomfarben (H weiß, Cl hellgrün) bis zur Lesbarkeit dunkler."""
    if mode == "element":
        if (per_element or {}).get(el):
            return label_color(el, colors, per_element[el], style)
        mode = "atom"
    if isinstance(mode, str) and mode.startswith("#"):
        try:
            return to_rgb(mode)
        except ValueError:
            return None
    if mode != "atom":
        return None
    c = np.array(to_rgb(colors.get(el) or default_color(el, style)))
    lum = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
    if lum > 0.45:
        c = c * (0.45 / lum)
    return tuple(np.clip(c, 0, 1))


def bg_parts(bg):
    """Hintergrund (Zustand „bg“: "white", "transparent" oder "#rrggbb") -> (Füllfarbe für savefig, transparent?,
    Farbe der Vorschau und der Label-Ränder)."""
    if bg == "transparent":
        return "none", True, "white"
    c = bg if isinstance(bg, str) and bg.startswith("#") else "white"
    return c, False, c


class BackgroundCombo(QComboBox):
    """Hintergrund der Abbildung (Vorschau, PDF/SVG/PNG, Word): Weiß, transparent oder eigene Farbe; schreibt st["bg"]
    und meldet die Änderung über on_change."""

    def __init__(self, st, on_change):
        super().__init__()
        self.st, self.on_change = st, on_change
        for key in ("white", "transparent", "color"):
            self.addItem(T("bg_" + key), key)
        self.setToolTip(T("bg_tip"))
        self.sync()
        self.activated.connect(self._chosen)

    def sync(self):
        from PySide6.QtGui import QColor, QIcon, QPixmap
        bg = self.st.get("bg", "white")
        kind = bg if bg in ("white", "transparent") else "color"
        self.setItemText(2, T("bg_color_x", c=bg) if kind == "color" else T("bg_color"))
        pm = QPixmap(12, 12)
        pm.fill(QColor(bg if kind == "color" else "#ffffff"))
        self.setItemIcon(2, QIcon(pm))
        self.blockSignals(True)
        self.setCurrentIndex(self.findData(kind))
        self.blockSignals(False)

    def _chosen(self, _i):
        kind = self.currentData()
        if kind == "color":
            from PySide6.QtGui import QColor
            from PySide6.QtWidgets import QColorDialog
            cur = self.st.get("bg", "")
            c = QColorDialog.getColor(QColor(cur if cur.startswith("#") else "#ffffff"), self, T("bg_pick"))
            if not c.isValid():
                self.sync()
                return
            kind = c.name()
        if kind != self.st.get("bg", "white"):
            self.st["bg"] = kind
            self.sync()
            self.on_change()


def keep_scale(e, F):
    """Nach dem Drehen (X-Ray und DFT, Nutzerentscheidung 2.3.7): Maßstab der Drehung im Zustand festhalten (e["ext"],
    halbe Breite/Höhe in Å), damit das Molekül beim Loslassen seine Größe behält – sonst passte das Neuzeichnen
    (render -> neue XrayFigure) ihn an die Ausdehnung in der neuen Ansicht an. Neu angepasst nur über „Ansicht
    zurücksetzen“/Ausrichten/„Darstellung auf Standard“ (ext wird gelöscht) oder wenn Atome sonst aus dem Bild ragten."""
    if F is not None:
        e["ext"] = [round(float(v), 6) for v in F.ext]


VIEW_KEYS = ("view", "zoom", "pan", "ext")
VIEW_HIST_MAX = 50


def remember_view(tab, e, kind=""):
    """Ansicht vor einer Änderung merken (X-Ray und DFT, „Vorherige Ansicht“; nicht im Undo, nur diese Sitzung).
    Mausrad: eine Folge von Zoomschritten zählt als ein Schritt."""
    import copy
    hist = tab.__dict__.setdefault("_view_hist", [])
    if kind and hist and hist[-1][0] is e and hist[-1][2] == kind:
        return
    hist.append((e, {k: copy.deepcopy(e.get(k)) for k in VIEW_KEYS}, kind))
    del hist[:-VIEW_HIST_MAX]


def previous_view(tab):
    """Letzte gemerkte Ansicht der gewählten Struktur wiederherstellen."""
    e, hist = tab.entry(), tab.__dict__.get("_view_hist") or []
    while hist:
        e0, snap, _ = hist.pop()
        if e0 is e:
            for k, v in snap.items():
                if v is None:
                    e.pop(k, None)
                else:
                    e[k] = v
            tab.render()
            return
    tab.main.statusBar().showMessage(T("xr_prev_view_none"), 4000)


_VIEW_BUTTONS = __import__("weakref").WeakSet()


def view_reset_button(store, done, drop=False):
    """„Startansicht“ für 3D-Seiten mit eigener Ansicht im Zustand (view/zoom/pan: NBO, ACID, 3D-NICS, EPR-Rechnung, NTO):
    Drehung, Zoom und Verschiebung auf automatisch; `done` zeichnet neu und legt den Rückgängig-Schritt an. Grau, solange
    schon die automatische Ansicht gilt (`b.sync()`, für alle über `sync_view_buttons` nach jeder Änderung). drop:
    Schlüssel entfernen statt auf automatisch setzen (NTO: `view` steht nur nach eigener Drehung im Eintrag)."""
    b = QPushButton(STYLE.icon("reset"), T("xr_reset_view"))
    b.setToolTip(T("view_reset_tip"))
    b.setFixedWidth(STYLE.VALUE_W)                     # einzelner Knopf: ganze Wertespalte

    def custom():
        try:
            d = store() or {}
        except Exception:                              # noqa: BLE001 – Zustand (noch) nicht da: nichts zurückzusetzen
            return False
        return bool(d.get("view") or float(d.get("zoom") or 1.0) != 1.0 or any(d.get("pan") or ()))

    def go():
        if custom():
            d = store()
            if drop:
                for k in ("view", "zoom", "pan"):
                    d.pop(k, None)
            else:
                d.update(view=None, zoom=1.0, pan=[0.0, 0.0])
            done()
        b.sync()
    b.sync = lambda: b.setEnabled(custom())
    b.clicked.connect(go)
    _VIEW_BUTTONS.add(b)
    QTimer.singleShot(0, b, b.sync)                    # nach dem Aufbau des Tabs (Zustand geladen)
    return b


def sync_view_buttons():
    """Alle „Startansicht“-Knöpfe nach dem Zustand grau/aktiv (nach Drehen, Rückgängig, Öffnen)."""
    import shiboken6
    for b in list(_VIEW_BUTTONS):
        if shiboken6.isValid(b):
            b.sync()


def reset_buttons(tab):
    """„Vorherige Ansicht“ + „Ansicht zurücksetzen“ + „Darstellung auf Standard“ (X-Ray und DFT)."""
    row = QHBoxLayout()
    for key, fn in (("xr_prev_view", lambda: previous_view(tab)), ("xr_reset_view", tab.reset_view),
                    ("xr_reset_display", tab.reset_display)):
        b = QPushButton(T(key))
        b.setToolTip(T(key + "_tip"))
        b.clicked.connect(fn)
        row.addWidget(b)
    row.addStretch(1)
    return row


def reset_display(tab, keep, entry_extra):
    """Alle Einstellungen des Tabs außer `keep` auf DEFAULT_STATE, eigene Labelgröße auf „wie Textformat“, die
    gewählte Struktur auf Startansicht (+ entry_extra). Rückgängig holt alles zurück."""
    import copy
    st = tab.st
    for k, v in tab.DEFAULT_STATE.items():
        if k not in keep:
            st[k] = copy.deepcopy(v)
    st.update(copy.deepcopy(tab.DISPLAY_EXTRA))        # Labelgröße „wie Textformat“, HOMA-Werte im Bild aus
    e = tab.entry()
    if e is not None:
        e.update(view=None, zoom=1.0, pan=[0.0, 0.0], layout={}, **copy.deepcopy(entry_extra))
        e.pop("ext", None)
    tab.sel = []                                       # sonst „Übernehmen“ mit altem Messwert
    tab.update_measure()
    tab.sync_widgets()
    tab.render()
    tab.main.push_undo()
    tab.main.statusBar().showMessage(T("xr_reset_display_done"), 6000)


class MeasureAlign:
    """Auswahl (bis 4 Atome), Messen und Ausrichten – gemeinsam für die Tabs X-Ray und DFT. Erwartet entry(),
    molecule(e), view_of(e, mol), render(push) und self.sel (Atom-Schlüssel, Label|Operation bzw. a<Index>)."""
    MEASURE_ESD = True          # X-Ray: Herkunft/esd des Werts melden; DFT: Werte aus der Geometrie, ohne esd

    def measure_box(self, title, take=None):
        """Gruppe mit Messwert der Auswahl, „Übernehmen“ (optional) und „Auswahl aufheben“ -> (Gruppe, Layout)."""
        g = QGroupBox(title)
        v = QVBoxLayout(g)
        self.lbl_meas = QLabel(T("xr_select_hint"))
        self.lbl_meas.setWordWrap(True)
        self.lbl_meas.setStyleSheet(HINT_CSS)              # Hinweis grau und mittig, der Messwert schwarz links
        self.lbl_meas.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
        self.lbl_meas.setTextInteractionFlags(Qt.TextSelectableByMouse)
        v.addWidget(self.lbl_meas)
        row = QHBoxLayout()
        self.btn_take = None
        if take is not None:
            self.btn_take = QPushButton(T("xr_take"))
            self.btn_take.clicked.connect(take)
            row.addWidget(self.btn_take, 1)
        b = QPushButton(T("xr_clear_sel"))
        b.clicked.connect(self.clear_selection)
        row.addWidget(b, 1)                               # Knöpfe teilen die Kartenbreite (nicht lose am linken Rand)
        v.addLayout(row)
        return g, v

    def align_box(self):
        """Gruppe „Ausrichten“: Bindung in eine Richtung, Ebene von vorn, schrittweise drehen, wenden, ChemDraw-Vorlage."""
        g = QGroupBox(T("xr_align"))
        f = make_form(g)
        # Mittig in der Karte, Zeile für Zeile (Nutzerwunsch Symmetrie); eigener Container, tidy lässt ihn so
        box = QWidget()
        col = QVBoxLayout(box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)

        def centered(*items):
            row = QHBoxLayout()
            row.setSpacing(8)
            row.addStretch(1)
            for x in items:
                row.addWidget(x)
            row.addStretch(1)
            col.addLayout(row)

        def caption(text):
            lb = QLabel(text)
            lb.setProperty("formlabel", True)
            return lb
        arrows = []
        for txt, d in (("↓", "down"), ("↑", "up"), ("←", "left"), ("→", "right")):
            b = QPushButton(txt)
            b.setFixedWidth(52)
            b.setToolTip(T("xr_align_bond_tip"))
            b.clicked.connect(lambda _=False, d=d: self.align_bond(d))
            arrows.append(b)
        centered(caption(T("xr_align_bond")), *arrows)
        b = QPushButton(T("xr_align_plane"))
        b.setToolTip(T("xr_align_plane_tip"))
        b.clicked.connect(self.align_plane)
        centered(b)
        self.cmb_step = QComboBox()
        for v_ in (5, 15, 45, 90):
            self.cmb_step.addItem(f"{v_}°", v_)
        self.cmb_step.setCurrentIndex(1)
        self.cmb_step.setFixedWidth(84)
        axes = []
        for txt, ax_, sg in (("x−", "x", -1), ("x+", "x", 1), ("y−", "y", -1), ("y+", "y", 1), ("z−", "z", -1),
                             ("z+", "z", 1)):
            b = QPushButton(txt)
            b.setFixedWidth(40)
            b.setStyleSheet("padding-left: 0; padding-right: 0;")
            b.setToolTip(T("xr_rot_tip"))
            b.clicked.connect(lambda _=False, a=ax_, s_=sg: self.rotate_view(a, s_ * self.cmb_step.currentData()))
            axes.append(b)
        centered(caption(T("xr_rotate")), self.cmb_step)
        centered(*axes)
        bs = []
        for txt, tip, slot in ((T("xr_flip"), T("xr_flip_tip"), lambda: self.rotate_view("y", 180)),
                               (T("xr_template"), T("xr_template_tip"), self.align_template)):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, f_=slot: f_())
            bs.append(b)
        centered(*bs)
        f.addRow(box)
        self.lbl_align = QLabel("")
        self.lbl_align.setWordWrap(True)
        self.lbl_align.setStyleSheet(HINT_CSS)
        self.lbl_align.hide()                             # leer: keine Zeile (die Karte hatte unten 20 px Luft zu viel)
        STYLE._watch(self.lbl_align, "setText", lambda: self.lbl_align.setVisible(bool(self.lbl_align.text())))
        f.addRow(self.lbl_align)
        return g

    def _take_enabled(self, on):
        if getattr(self, "btn_take", None) is not None:
            self.btn_take.setEnabled(on)

    def atoms_boxed(self, ks):
        """Shift + Rahmen: Menü für die Labels aller Atome im Rahmen."""
        from PySide6.QtGui import QCursor
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        a_off = m.addAction(T("xr_box_labels_off", n=len(ks)))
        a_on = m.addAction(T("xr_box_labels_on", n=len(ks)))
        a = m.exec(QCursor.pos())
        if a is not None:
            self.set_labels(ks, a is a_on)

    def labels_on(self, e=None):
        """Atomlabels in der Vorschau an?"""
        return self.st.get("labels", True)

    def labels_switch(self, on):
        self.st["labels"] = on

    def set_labels(self, ks, on):
        """Labels mehrerer Atome (Indizes im Molekül der Abbildung) an/aus; entspricht es der Vorgabe, fällt die
        Ausnahme weg."""
        e = self.entry()
        if e is None or self.F is None:
            return
        if on and not self.labels_on():
            self.labels_switch(True)
            self.cb_lab.setChecked(True)
        o = dict(self.opts(e), label_on={}, labels=True)
        lo = e.setdefault("label_on", {})
        for k in ks:
            a = self.F.mol.atoms[k]
            lo.pop(a["key"], None)
            if label_shown(a, o) != on:
                lo[a["key"]] = bool(on)
        if hasattr(self, "fill_atoms"):
            was, self._loading = self._loading, True
            self.fill_atoms()
            self._loading = was
        self.render()

    def toggle_atom(self, k):
        """Klick: Atom zur Auswahl (max. 4), erneuter Klick entfernt es, Klick ins Leere hebt sie auf."""
        if self.F is None:
            return
        if k is None:
            self.sel = []
        else:
            key = self.F.mol.atoms[k]["key"]
            if key in self.sel:
                self.sel.remove(key)
            else:
                if len(self.sel) >= 4:
                    self.sel = []
                self.sel.append(key)
        self.update_measure()
        self.show_selection()

    def clear_selection(self):
        self.sel = []
        self.update_measure()
        self.show_selection()

    def show_selection(self):
        """Auswahl im Bild: nur die Ringe neu; Packungsbild (Ringe unter den Abstandslinien) und Nummerieren ganz."""
        if self.F is None or isinstance(self.F, PackFigure) or getattr(self, "numbering", False):
            self.render(push=False)
            return
        self.F.set_selection([i for i in (self.F.mol.find_key(k) for k in self.sel) if i is not None])
        self.canvas.draw_idle()
        if hasattr(self, "sync_soon"):                    # neue Oberfläche: Karte folgt der Auswahl
            self.sync_soon()

    def update_measure(self):
        e = self.entry()
        mol = self.molecule(e) if e else None
        self._meas = None
        if mol is None or not self.sel:
            self.lbl_meas.setText(T("xr_select_hint"))
            self.lbl_meas.setStyleSheet(HINT_CSS)
            self.lbl_meas.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
            self._take_enabled(False)
            return
        names = param_name(mol, self.sel)
        m = measure(mol, self.sel) if len(self.sel) >= 2 else None
        self._meas = m
        self._take_enabled(m is not None)
        if m is None:
            self.lbl_meas.setText(names)
            self.lbl_meas.setStyleSheet("")
            self.lbl_meas.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            return
        unit = " Å" if m["kind"] == "bond" else "°"
        txt = f"{T('xr_kind_' + m['kind'])}  {names} = {minus(m['text'])}{unit}"
        warn = self.MEASURE_ESD and m["source"] == "calc"
        if warn:
            txt += "\n" + T("xr_no_esd_torsion" if m["kind"] == "torsion" else "xr_no_esd")
        elif self.MEASURE_ESD and not m["esd"]:
            txt += "\n" + T("xr_cif_no_esd")
        self.lbl_meas.setText(txt)
        self.lbl_meas.setStyleSheet(STYLE.WARN_CSS if warn else "")
        self.lbl_meas.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    # -- Ausrichten -----------------------------------------------------------------------
    def _set_view(self, R, msg="", warn=False):
        e = self.entry()
        if e is None:
            return
        remember_view(self, e)
        e["view"] = [round(float(v), 6) for v in np.asarray(orthonormalize(R)).ravel()]
        e["pan"] = [0.0, 0.0]
        e.pop("ext", None)
        self.lbl_align.setText(msg)
        self.lbl_align.setStyleSheet(STYLE.WARN_CSS if warn else HINT_CSS)
        self.render()

    def current_view(self):
        e = self.entry()
        mol = self.molecule(e) if e else None
        return (self.view_of(e, mol), mol) if mol is not None else (None, None)

    def align_bond(self, direction):
        R, mol = self.current_view()
        if R is None:
            return
        if len(self.sel) < 2:
            self.lbl_align.setText(T("xr_align_need2"))
            self.lbl_align.setStyleSheet(STYLE.WARN_CSS)
            return
        keys = self.sel[:2]
        self.sel = []
        self.update_measure()
        self._set_view(align_bond(R, mol, keys, direction),
                       T("xr_align_done_bond", bond=param_name(mol, keys, sep="→")))

    def align_plane(self):
        R, mol = self.current_view()
        if R is None:
            return
        if len(self.sel) < 3:
            self.lbl_align.setText(T("xr_align_need3"))
            self.lbl_align.setStyleSheet(STYLE.WARN_CSS)
            return
        keys = list(self.sel)
        try:
            Rn = align_plane(R, mol, keys)
        except ValueError:
            self.lbl_align.setText(T("xr_align_collinear"))
            self.lbl_align.setStyleSheet(STYLE.WARN_CSS)
            return
        self.sel = []
        self.update_measure()
        self._set_view(Rn, T("xr_align_done_plane", atoms=param_name(mol, keys, sep=", ")))

    def rotate_view(self, axis, deg):
        R, mol = self.current_view()
        if R is not None:
            self._set_view(rot(axis, math.radians(deg)) @ R)

    def template_path(self):
        """CDXML der Verbindung des Projekts (auch neben SVG/PDF/PNG), sonst None."""
        st = (self.main.compound or {}).get("structure")
        if st:
            p = Path(st)
            p = p if p.suffix.lower() == ".cdxml" else p.with_suffix(".cdxml")
            if PRJ.has_structure(p):
                return p
        return None

    def align_template(self, path=None):
        R, mol = self.current_view()
        if R is None:
            return
        p = path or self.template_path()
        if p is None:
            p, _ = QFileDialog.getOpenFileName(self, T("xr_template"), self.main.settings.value("last_img_dir", ""),
                                               "ChemDraw (*.cdxml)")
            if not p:
                return
        try:
            Rn, info = align_to_template(mol, p)
        except Exception as ex:
            self.lbl_align.setText(T("xr_template_fail", err=str(ex)))
            self.lbl_align.setStyleSheet(STYLE.WARN_CSS)
            return
        msg = T("xr_template_done", n=info["n"], nt=info["n_template"], rmsd=f"{info['rmsd']:.2f}", f=Path(p).name)
        warn = info["ambiguous"] or info["n"] < info["n_template"] or info["rmsd"] > 0.6
        if info["ambiguous"]:
            msg += "\n" + T("xr_template_amb")
        e = self.entry()
        if e is not None:
            e["layout"] = {}                              # Labels für die neue Ansicht neu setzen
        self._set_view(Rn, msg, warn)


class XrayTab(MeasureAlign, TABS.FigureTab):
    LINE_STYLE = False                 # Moleküle bzw. fremde Bilder: keine Linienbreiten der Stilkarte
    SI_PAGE = False                    # Bildunterschrift/SI stehen hier in eigenen Reitern
    DRAG_HINT = "drag_hint_plain"      # keine Kurven: kein Satz zur Einblendung am Mauszeiger
    STATE_KEY = "xray"
    GUIDE, GUIDE_ACTION = "xray", ("guide_add", "add_cif")
    TEXT_OPTS = ("fonts", "axis_sizes", "labels")            # Labelgröße hat der Tab selbst
    DEFAULT_STATE = dict(size="half_a4", w_cm=16.0, h_cm=11.0, fmt={"pdf": True, "svg": True, "png": True},
                         layout={}, entries=[], current=None, prob=50, show_h=True, disorder="main", labels=True,
                         h_labels=False, colors={}, bond_w=0.12, style="mercury", x_auto=True, x_min=0.0,
                         x_max=1.0, ymax=0.0, label_mode="all", hide_solv=False, hide_ions=False, wire_h=False,
                         bg="white", label_color="black", label_colors={}, calc_cols=True, calc_delta=False)
    # bleibt bei „Darstellung zurücksetzen“ und fehlt in Vorlagen: Fehlordnung/Fragmente (eingehende Daten), Spalten der
    # Rechnung (Tabellen, SI)
    RESET_KEEP = ("disorder", "hide_solv", "hide_ions", "calc_cols", "calc_delta")
    DISPLAY_EXTRA = dict(label_pt=0.0, homa_fig=False)      # Darstellung ohne DEFAULT_STATE (HOMA: homa_view.DEFAULTS)


    def arrange(self):
        super().arrange()
        g = STYLE.split_group(self.group_titled("xr_display"), self.lst_frag, None, T("grp_atoms"), n=4)
        self.fold(g, "atoms")
        self.fold(self.group_titled("xr_align"), "align")
        self.fold(self.group_titled("xr_colors"), "colors", ("colors",))
        # Abbildung, Auswertungen, dann was in die SI geht (Tabellen, Bildunterschrift); leere ohne Reiter
        self.to_right(self.grp_pack_res, T("xray_pack_page"))
        self.to_right(self.grp_pxrd_res, T("pxrd_page"))
        self.to_right(self.homa.page, T("homa_page"))
        self.to_right(self.group_titled("xr_tables"), T("xr_tables"))
        self.to_right(self.group_titled("xr_caption"), T("xr_caption"))

    def result_empty(self):
        """Ohne gezeigte Abstände keine Seite „Abstände“, ohne ebene Ringe keine Seite „HOMA“."""
        return [(self.grp_pack_res, self.tbl_pack_res.rowCount() == 0), (self.homa.page, self.homa.tbl.rowCount() == 0)]
    def __init__(self, main, state):
        self.sel = []                     # gewählte Atome (Schlüssel) der aktuellen Verbindung, nicht im Undo
        self._meas = None
        self._mol_cache = {}
        super().__init__(main, state)

    # -- Bedienelemente -------------------------------------------------------------------
    def build_controls(self):
        st = self.st
        g = QGroupBox(T("xr_structures"))
        v = QVBoxLayout(g)
        row = QHBoxLayout()
        for txt, fn in ((T("xr_add"), self.add_cif), ("↑", lambda: self.move_entry(-1)),
                        ("↓", lambda: self.move_entry(1)), (T("remove"), self.remove_entry)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.tbl = QTableWidget(0, 3)
        self.tbl.setHorizontalHeaderLabels([T("xr_name"), T("xr_ref"), "CCDC"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)   # „Interne Referenz“ ganz
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl.setMinimumHeight(110)
        TABS.RowDrag(self.tbl, self.move_row)
        self.tbl.itemChanged.connect(self.entry_edited)
        self.tbl.itemSelectionChanged.connect(self.entry_selected)
        v.addWidget(self.tbl)
        STYLE.hide_when_empty(self.tbl)
        self.lbl_info = STYLE.HintLabel("")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setTextFormat(Qt.RichText)
        self.lbl_info.setStyleSheet(HINT_CSS)
        v.addWidget(self.lbl_info)
        self.lv.addWidget(g)

        g = QGroupBox(T("xr_display"))
        f = make_form(g)
        self.cmb_style = QComboBox()
        for key in XRAY_STYLES:
            self.cmb_style.addItem(T("xr_style_" + key), key)
        self.cmb_style.setCurrentIndex(max(0, self.cmb_style.findData(allowed_style(st.get("style", "mercury"), XRAY_STYLES,
                                                                                    "mercury"))))
        f.addRow(T("xr_style"), self.cmb_style)
        self.sp_prob = QSpinBox(minimum=10, maximum=99, singleStep=5, suffix=" %", value=int(st["prob"]))
        self.sp_prob.setToolTip(T("xr_prob_tip"))
        f.addRow(T("xr_prob"), self.sp_prob)
        self.cmb_style.currentIndexChanged.connect(self._prob_for_style)
        self.cmb_dis = QComboBox()
        for key in ("main", "all", "minor"):
            self.cmb_dis.addItem(T("xr_dis_" + key), key)
        self.cmb_dis.setCurrentIndex(max(0, self.cmb_dis.findData(st["disorder"])))
        f.addRow(T("xr_disorder"), self.cmb_dis)
        self.cb_h = QCheckBox(T("xr_show_h"))
        self.cb_h.setChecked(st["show_h"])
        self.cb_lab = QCheckBox(T("xr_labels"))
        self.cb_lab.setChecked(st["labels"])
        self.cb_hlab = QCheckBox(T("xr_h_labels"))
        self.cb_hlab.setChecked(st["h_labels"])
        self.cb_wire_h = QCheckBox(T("xr_wire_h"))
        self.cb_wire_h.setToolTip(T("xr_wire_h_tip"))
        self.cb_wire_h.setChecked(st.get("wire_h", False))
        row = QHBoxLayout()
        for w_ in (self.cb_h, self.cb_lab, self.cb_hlab, self.cb_wire_h):
            row.addWidget(w_)
        row.addStretch(1)
        f.addRow(row)
        self.cmb_labmode = QComboBox()
        for key in ("all", "hetero"):
            self.cmb_labmode.addItem(T("xr_lab_" + key), key)
        f.addRow(T("xr_label_mode"), self.cmb_labmode)
        self.sp_bond = QDoubleSpinBox(decimals=2, minimum=0.02, maximum=0.4, singleStep=0.01, suffix=" Å",
                                      value=st.get("bond_w", 0.08))
        self.sp_bond.setToolTip(T("ball_rel_tip", std=f"{self.DEFAULT_STATE['bond_w']:g}"))
        f.addRow(T("xr_bond_lw"), self.sp_bond)
        self.cmb_bg = BackgroundCombo(st, self.changed)
        f.addRow(T("bg_label"), self.cmb_bg)
        self.sp_lab = label_size_spin(st)
        f.addRow(T("xr_label_size"), self.sp_lab)
        self.cmb_lcol = label_color_combo(st, self.changed, self.elements)
        f.addRow(T("xr_label_color"), self.cmb_lcol)
        f.addRow(reset_buttons(self))               # vor den Fragmenten: die wandern in die eingeklappte Karte „Atome“
        self.lst_frag = STYLE.check_table((T("xr_frag_no"), T("xr_frag_formula"), T("xr_frag_kind")))
        from elucida.si import lines as SI_                 # Summenformel mit tiefgestellten Zahlen
        self.lst_frag.setItemDelegateForColumn(2, STYLE.RichDelegate(self.lst_frag, SI_.chem_html))
        # wie die Tabelle der Atome darunter (Nutzerwunsch 2026-11-11, „sehen sehr unterschiedlich aus“): erste Spalte der
        # Name, dann „zeigen“ mit Kopftext, vier gleich breite Spalten – die Spalten beider Tabellen stehen übereinander
        self.lst_frag.horizontalHeaderItem(0).setText(T("xr_atom_shown"))
        self.lst_frag.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.lst_frag.horizontalHeader().moveSection(0, 1)
        self.lst_frag.setToolTip(T("xr_frags_tip"))
        self.lst_frag.itemChanged.connect(self.frag_toggled)
        self.cb_solv = QCheckBox(T("xr_hide_solv"))
        self.cb_ions = QCheckBox(T("xr_hide_ions"))
        self.cb_solv.setToolTip(T("xr_hide_tip"))
        self.cb_ions.setToolTip(T("xr_hide_tip"))
        f.addRow(self.cb_solv)                      # untereinander: nebeneinander bestimmten sie die Spaltenbreite
        f.addRow(self.cb_ions)                      # (unter Windows ~600 px, Abbildung zu schmal)
        f.addRow(T("xr_frags"), self.lst_frag)
        self.tbl_atoms = QTableWidget(0, 4)
        self.tbl_atoms.setHorizontalHeaderLabels([T("xr_atom"), T("xr_atom_shown"), T("xr_atom_label"),
                                                  T("xr_atom_wire")])
        self.tbl_atoms.verticalHeader().setVisible(False)
        # Streifen der Bildlaufleiste: hat die Atomtabelle eine, bleibt bei den Fragmenten derselbe Streifen frei (leere
        # fünfte Spalte), sonst stünden die Spalten der beiden Tabellen gegeneinander versetzt
        bar_ = self.tbl_atoms.verticalScrollBar()
        self.lst_frag.setColumnCount(5)
        self.lst_frag.setProperty("narrowcols", True)      # tidy: Mindestbreite der Spalten nicht auf 44 setzen
        self.lst_frag.horizontalHeader().setMinimumSectionSize(8)
        self.lst_frag.setHorizontalHeaderItem(4, QTableWidgetItem(" "))
        self.lst_frag.horizontalHeader().setSectionResizeMode(4, QHeaderView.Fixed)
        self.lst_frag.setColumnWidth(4, bar_.sizeHint().width())
        self.lst_frag.setColumnHidden(4, True)
        bar_.rangeChanged.connect(lambda lo, hi: self.lst_frag.setColumnHidden(4, hi <= lo))
        self.tbl_atoms.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)      # gleich breite Spalten
        self.tbl_atoms.setMinimumHeight(150)
        self.tbl_atoms.setToolTip(T("xr_atoms_tip"))
        self.tbl_atoms.itemChanged.connect(self.atom_toggled)
        f.addRow(T("xr_atoms"), self.tbl_atoms)
        row = QHBoxLayout()
        for txt, fn in ((T("xr_labels_all"), lambda: self.set_all_labels(True)),
                        (T("xr_labels_none"), lambda: self.set_all_labels(False)),
                        (T("xr_atoms_reset"), self.reset_atom_overrides)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        f.addRow(row)
        hint = QLabel(T("xr_mouse_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet(HINT_CSS)
        f.addRow(hint)
        self.lv.addWidget(g)

        self.lv.addWidget(self.align_box())

        g = QGroupBox(T("xr_colors"))
        v = QVBoxLayout(g)
        self.color_grid = QGridLayout()
        v.addLayout(self.color_grid)
        b = QPushButton(T("xr_colors_reset"))
        b.clicked.connect(self.reset_colors)
        v.addWidget(b)
        self.lv.addWidget(g)

        g, v = self.measure_box(T("xr_select"), take=self.take_param)
        row = QHBoxLayout()
        self.btn_wire = QPushButton(T("xr_wire"))
        self.btn_wire.setToolTip(T("xr_wire_tip"))
        self.btn_wire.clicked.connect(self.wire_selected)
        b = QPushButton(T("xr_unwire"))
        b.setToolTip(T("xr_unwire_tip"))
        b.clicked.connect(self.unwire_selected)
        row.addWidget(self.btn_wire)
        row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        row = QHBoxLayout()
        row.setSpacing(STYLE.FORM_GAP)
        lb = QLabel(T("xr_wire_name"))                    # wie eine Formularzeile: gedämpft, Feld an der Feldkante
        lb.setProperty("formlabel", True)
        lb.setFixedWidth(STYLE.LABEL_W)
        row.addWidget(lb)
        self.ed_wire = QLineEdit()
        self.ed_wire.setPlaceholderText(T("xr_wire_name_ph"))
        self.ed_wire.setToolTip(T("xr_wire_name_tip"))
        self.ed_wire.editingFinished.connect(self.wire_name_changed)
        row.addWidget(self.ed_wire, 1)
        v.addLayout(row)
        self.lst_par = QTableWidget(0, 2)                 # Tabelle wie überall (vorher eine schlichte Textliste)
        self.lst_par.setHorizontalHeaderLabels([T("xr_par_head"), T("xr_par_value")])
        self.lst_par.verticalHeader().setVisible(False)
        self.lst_par.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.lst_par.setSelectionMode(QAbstractItemView.SingleSelection)
        self.lst_par.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.lst_par.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.lst_par.setMaximumHeight(130)
        STYLE.empty_note(self.lst_par, T("xr_par_empty"))  # leere Liste: sagen, was hierher kommt
        v.addWidget(self.lst_par)
        row = QHBoxLayout()
        for txt, fn in (("↑", lambda: self.move_param(-1)), ("↓", lambda: self.move_param(1)),
                        (T("remove"), self.remove_param)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.lv.addWidget(g)
        self.lv.addWidget(self.calc_box())

        self.build_pack_cards()
        self.build_pxrd_cards()
        from elucida.tabs.homa_view import HomaView
        self.homa = HomaView(self, self.lv)                # HOMA (Paket A 1.2.0): Karte Auswertung, Seite rechts

        g = QGroupBox(T("xr_caption"))
        g.setProperty("hug", True)                        # Reiter rechts: Karte so hoch wie der Text, wie „SI-Text“
        v = QVBoxLayout(g)
        self.txt_cap = STYLE.SiText(empty=T("si_caption_empty"))    # Blocksatz, Formelzeichen wie im Satz
        b = STYLE.copy_button()
        b.clicked.connect(lambda: copy_rich(*self.shown_caption()))   # was sichtbar ist (Packung oder Molekül)
        v.addWidget(self.txt_cap)
        STYLE.card_actions(g, b)                          # „Kopieren“ oben rechts auf der Titelzeile, wie in jeder Karte
        self.lv.addWidget(g)

        g = QGroupBox(T("xr_tables"))
        v = QVBoxLayout(g)
        self.txt_tab = QTextBrowser()
        self.txt_tab.document().setDocumentMargin(14)     # Text nicht am Rahmen
        self.txt_tab.setMinimumHeight(200)
        STYLE.empty_note(self.txt_tab, T("tbl_empty_tables"))
        _WideFlip(self.txt_tab, lambda: self._tables_wide() != getattr(self, "_wide", None) and self.update_tables())
        v.addWidget(self.txt_tab)
        acts = []                                          # Aktionen oben rechts auf der Titelzeile wie in jeder Karte
        for txt, fn, ic in ((T("xr_excel"), self.save_excel, None),
                            (T("xr_copy_params"), lambda: copy_rich(*self.params_clip()), "copy"),
                            (T("xr_copy_crystal"), lambda: copy_rich(*self.crystal_clip()), "copy")):
            b = QPushButton(STYLE.icon(ic), txt) if ic else QPushButton(txt)
            b.clicked.connect(fn)
            acts.append(b)
        STYLE.card_actions(g, *acts)
        self.lv.addWidget(g)

        self.sp_prob.valueChanged.connect(self.changed)
        self.sp_bond.valueChanged.connect(self.changed)
        self.sp_lab.valueChanged.connect(self.changed)
        self.cmb_dis.currentIndexChanged.connect(self.disorder_changed)
        self.cmb_style.currentIndexChanged.connect(self.changed)
        for w_ in (self.cb_h, self.cb_lab, self.cb_hlab, self.cb_wire_h, self.cb_solv, self.cb_ions, self.cb_calc_cols,
                   self.cb_calc_delta):
            w_.toggled.connect(self.changed)
        self.cmb_labmode.currentIndexChanged.connect(self.changed)
        self.sync_widgets()

    def calc_box(self):
        """Karte „Vergleich mit Rechnung“ (Schritt Auswertung): Geometrie aus dem DFT-Tab oder einer Datei, Fragment der
        Kristallstruktur, Zuordnung als Tabelle, Spalten der Parametertabelle als Chips."""
        g = QGroupBox(T("xr_calc"))
        f = self._calc_form = make_form(g)
        self.cmb_calc = QComboBox()
        self.cmb_calc.setToolTip(T("xr_calc_src_tip"))
        self.cmb_calc.activated.connect(self.calc_source_chosen)
        self.btn_calc_file = QPushButton(T("xr_calc_file"))
        self.btn_calc_file.setToolTip(T("xr_calc_file_tip"))
        self.btn_calc_file.clicked.connect(self.add_calc_file)
        file_w = 100                                       # Auswahl + Knopf zusammen genau die Wertespalte (wie DFT „Vorlage“)
        self.cmb_calc.setFixedWidth(STYLE.VALUE_W - 8 - file_w)
        self.btn_calc_file.setFixedWidth(file_w)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.cmb_calc)
        row.addWidget(self.btn_calc_file)
        f.addRow(T("xr_calc_src"), row)
        self.cmb_cfrag = QComboBox()
        self.cmb_cfrag.setToolTip(T("xr_calc_frag_tip"))
        self.cmb_cfrag.activated.connect(self.calc_frag_chosen)
        f.addRow(T("xr_calc_frag"), self.cmb_cfrag)
        self.lbl_calc = STYLE.HintLabel("")
        self.lbl_calc.setWordWrap(True)
        f.addRow(self.lbl_calc)
        self.tbl_map = QTableWidget(0, 3)
        self.tbl_map.setHorizontalHeaderLabels([T("xr_calc_map_cif"), T("xr_calc_map_no"), T("xr_calc_map_el")])
        self.tbl_map.verticalHeader().setVisible(False)
        self.tbl_map.verticalHeader().setDefaultSectionSize(STYLE.CHECK_ROW_H)
        self.tbl_map.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)      # gleich breite Spalten
        self.tbl_map.setSelectionMode(QAbstractItemView.NoSelection)
        self.tbl_map.setFocusPolicy(Qt.NoFocus)
        self.tbl_map.setToolTip(T("xr_calc_map_tip"))
        f.addRow(T("xr_calc_map"), self.tbl_map)
        self.cb_calc_cols = QCheckBox(T("xr_calc_cols"))
        self.cb_calc_cols.setToolTip(T("xr_calc_cols_long"))
        self.cb_calc_delta = QCheckBox(T("xr_calc_delta"))
        self.cb_calc_delta.setToolTip(T("xr_calc_delta_long"))
        row = QHBoxLayout()
        row.addWidget(self.cb_calc_cols)
        row.addWidget(self.cb_calc_delta)
        row.addStretch(1)
        f.addRow(row)
        return g

    # -- Vergleich mit Rechnung ---------------------------------------------------------------
    def dft_sources(self):
        """Geometrien des DFT-Tabs derselben Verbindung, aus dessen Zustand gelesen (nicht aus dem Tab: der wird nach
        X-Ray gebaut und liest selbst X-Ray)."""
        out = []
        for d in (getattr(self.main, "dft_state", None) or {}).get("entries") or []:
            p = d.get("file") or ""
            if Path(p).suffix.lower() in (".xyz", ".out", ".log") and Path(p).exists():
                out.append(d)
        return out

    def calc_geom(self, e):
        """Berechnete Geometrie der Zuordnung einer Struktur -> dict(els, xyz, calc) oder None."""
        c = (e or {}).get("calc") or {}
        p = c.get("file")
        if not p or not Path(p).exists():
            return None
        try:
            return self.cache(("calcgeom", p), lambda: read_calc_geometry(p))
        except Exception as ex:                # Spalte „Rechnung“ fehlt dann; im Export mit Datei und Grund gemeldet
            self.main.skip_part(ex, p)
            return None

    def calc_on(self, e):
        """Spalte „Rechnung“ für diese Struktur: zugeordnet, Datei lesbar und Chip an."""
        return bool(self.st.get("calc_cols", True) and ((e or {}).get("calc") or {}).get("map")
                    and self.calc_geom(e) is not None)

    def calc_cells(self, e, keys, kind, exp_text):
        """[Rechnung] (+ [Δ]) als Text für einen Parameter; „–“, wenn ein Atom nicht zugeordnet ist."""
        c, g = e["calc"], self.calc_geom(e)
        v = calc_measure(keys, c["map"], g["xyz"])
        out = [calc_text(kind, v) if v is not None else "–"]
        if self.st.get("calc_delta"):
            x = num(exp_text.replace("−", "-"))
            out.append(delta_text(kind, v, x) if v is not None and x is not None else "–")
        return out

    def calc_head(self, e):
        """Kopf der Spalte: Methode wie im DFT-Tab, bei einer reinen xyz „calc.“."""
        return esc_markup(e["calc"].get("level") or "calc.")

    def calc_notes(self, e):
        """Satz zur Rechnung (Geometrie, Methode), RMSD der Überlagerung, Δ – für Tabelle, Excel/CSV und Word."""
        if not self.calc_on(e):
            return []
        c = e["calc"]
        txt = c.get("note") or ""
        if c.get("rmsd") is not None:
            txt += f" RMSD of the superposed non-hydrogen atoms (calc. vs. X-ray): {c['rmsd']:.3f} Å."
        if self.st.get("calc_delta"):
            txt += " Δ = calc. − X-ray."
        if c.get("h_diff"):
            txt += (" The number of hydrogen atoms differs between crystal structure and calculation ("
                    + "; ".join(f"{a}: {nr} vs. {nt}" for a, nr, nt in c["h_diff"][:6])
                    + (" …" if len(c["h_diff"]) > 6 else "") + "); only the atoms present in both are compared.")
        return [esc_markup(minus(txt.strip()))]

    def calc_differs(self, e, mol):
        """Ausgewählte Parameter, deren Rechenwert sich zwischen gleichwertigen Zuordnungen unterscheidet."""
        c, g = e.get("calc") or {}, self.calc_geom(e)
        if not c.get("alts") or g is None or mol is None:
            return []
        out = []
        for p in e.get("params") or []:
            m = measure(mol, p["atoms"])
            v = calc_measure(p["atoms"], c["map"], g["xyz"])
            if m is None or v is None:
                continue
            for alt in c["alts"]:
                w = calc_measure(p["atoms"], alt, g["xyz"])
                d = None if w is None else abs(v - w) if m["kind"] != "torsion" else abs((v - w + 180) % 360 - 180)
                if d is None or d > CALC_SAME[m["kind"]]:
                    out.append(param_name(mol, p["atoms"]))
                    break
        return out

    def calc_source_chosen(self, _i=None):
        e = self.entry()
        data = self.cmb_calc.currentData()
        if e is None or data == "file" or (data and data == "dft:" + ((e.get("calc") or {}).get("dft") or "")):
            return
        if data is None:
            return self.remove_calc()
        else:
            d = next((x for x in self.dft_sources() if x["uid"] == data[4:]), None)
            if d is None:
                return
            e["calc"] = dict(src="dft", dft=d["uid"], file=d["file"], name=d.get("name") or Path(d["file"]).stem,
                             frag=(e.get("calc") or {}).get("frag"))
            self.assign_calc(e)
        self.fill_calc()
        self.render()

    def remove_calc(self):
        """Verglichene Rechnung samt Zuordnung (und Datei, falls eigens dafür geladen) entfernen."""
        e = self.entry()
        c = (e or {}).get("calc")
        if not c:
            return False

        def drop():
            e.pop("calc", None)
            self.fill_calc()
            self.render()
        ok = RM.remove(self, [c], drop, c.get("name") or T("rm_calc"))
        if not ok:
            self.fill_calc()                                 # Auswahl zeigt wieder, was gilt
        return ok

    def add_calc_file(self):
        e = self.entry()
        if e is None or not self.main.ensure_project():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("xr_calc_file_tip"), self.main.settings.value("last_dir", ""),
                                           f"{T('xr_calc_flt')} (*.xyz *.out *.log);;{T('flt_all')}")
        if p:
            self.load_calc_file(e, p)

    def load_calc_file(self, e, p):
        """Geometrie aus einer Datei (Kopie in data/xray, das Original bleibt unverändert) zuordnen."""
        p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
        try:
            read_calc_geometry(p)
        except Exception as ex:
            self.main.error(f"{Path(p).name}: {ex}")
            return
        e["calc"] = dict(src="file", file=p, name=Path(p).stem, frag=(e.get("calc") or {}).get("frag"))
        self.assign_calc(e)
        self.fill_calc()
        self.render()

    def calc_frag_chosen(self, _i=None):
        e = self.entry()
        if e is None or not e.get("calc") or self.cmb_cfrag.currentData() == e["calc"].get("frag"):
            return
        e["calc"]["frag"] = self.cmb_cfrag.currentData()
        self.assign_calc(e)
        self.fill_calc()
        self.render()

    def assign_calc(self, e):
        """Zuordnung neu bestimmen und in der Struktur speichern (beim Öffnen gilt die gespeicherte: gleiche Tabelle).
        Passt nichts, bleibt nur die Meldung – nie eine Zuordnung nach Abstand oder Reihenfolge."""
        c = e["calc"]
        for k in ("map", "alts", "rmsd", "rmsd_alt", "mirror", "n_heavy", "n_h", "h_diff", "level", "note", "truncated"):
            c.pop(k, None)
        c["error"] = ""
        mol = self.molecule(e)
        try:
            self.main.extra_cache.pop(("calcgeom", c["file"]), None)       # Datei neu lesen
            g = self.calc_geom(e)
            if g is None:
                g = read_calc_geometry(c["file"])                         # Fehlermeldung des Lesers zeigen
            if mol is None:
                raise ValueError(T("xr_calc_no_cif"))
            frag = c.get("frag")
            if frag is None and len(mol.fragments) > 1:
                raise ValueError(T("xr_calc_need_frag", n=len(mol.fragments)))
            frag = frag or 0
            if frag >= len(mol.fragments):
                raise ValueError(T("xr_calc_need_frag", n=len(mol.fragments)))
            r = match_calc(mol, frag, g["els"], g["xyz"])
        except Exception as ex:
            msg = str(ex)
            if mol is not None and mol.S.parts() and self.st.get("disorder") == "all":
                msg += " " + T("xr_calc_dis_hint")
            c["error"] = msg
            return
        lvl = calc_level(g["calc"])
        c.update(map=r["map"], alts=r["alts"], rmsd=round(r["rmsd"], 4), mirror=r["mirror"], n_heavy=r["n_heavy"],
                 n_h=r["n_h"], h_diff=[list(x) for x in r["h_diff"]], level=lvl,
                 note=calc_geometry_note(g["calc"], lvl), truncated=r["truncated"],
                 rmsd_alt=None if r["rmsd_alt"] is None else round(r["rmsd_alt"], 4))

    def fill_calc(self):
        """Karte „Vergleich mit Rechnung“ aus dem Zustand der gewählten Struktur."""
        e = self.entry()
        mol = self.molecule(e) if e else None
        c = (e or {}).get("calc") or {}
        cur = "file" if c.get("src") == "file" else ("dft:" + c["dft"]) if c.get("src") == "dft" else None
        cmb = self.cmb_calc
        cmb.blockSignals(True)
        cmb.clear()
        cmb.addItem(T("xr_calc_none"), None)
        for d in self.dft_sources():
            cmb.addItem(f"DFT: {d.get('name') or Path(d['file']).stem}", "dft:" + d["uid"])
        if cur is not None and cmb.findData(cur) < 0:        # Datei, oder Eintrag im DFT-Tab inzwischen entfernt
            cmb.addItem((T("xr_calc_file_item") if cur == "file" else "DFT: ") + (c.get("name") or ""), cur)
        cmb.setCurrentIndex(max(0, cmb.findData(cur)))
        cmb.blockSignals(False)
        for w_ in (cmb, self.btn_calc_file):
            w_.setEnabled(mol is not None)
        frags = mol.fragments if mol is not None else []
        self.cmb_cfrag.blockSignals(True)
        self.cmb_cfrag.clear()
        if len(frags) > 1:
            self.cmb_cfrag.addItem(T("xr_calc_frag_pick"), None)
            from elucida.si import lines as SI_
            kinds = {"main": T("xr_main_frag"), "molecule": T("xr_kind_molecule"), "solvent": T("xr_kind_solvent"),
                     "ion": T("xr_kind_ion")}
            for i, fr in enumerate(frags):
                kind = kinds.get(fr.get("kind"), "")
                self.cmb_cfrag.addItem(f"{i + 1} · {SI_.chem_plain(fr['formula'])}" + (f" · {kind}" if kind else ""), i)
            self.cmb_cfrag.setCurrentIndex(max(0, self.cmb_cfrag.findData(c.get("frag"))))
        self.cmb_cfrag.blockSignals(False)
        self._calc_form.setRowVisible(self.cmb_cfrag, cur is not None and len(frags) > 1)
        amap, g = c.get("map") or {}, self.calc_geom(e)
        rows = [] if mol is None or g is None else [(atom_name(a), amap[a["key"]]) for a in mol.atoms
                                                    if a["key"] in amap and amap[a["key"]] < len(g["els"])]
        self.tbl_map.setRowCount(len(rows))
        for r, (lab, j) in enumerate(rows):
            for col, txt in enumerate((lab, str(j + 1), g["els"][j])):
                it = QTableWidgetItem(txt)
                it.setFlags(Qt.ItemIsEnabled)
                self.tbl_map.setItem(r, col, it)
        hh = self.tbl_map.horizontalHeader().sizeHint().height()      # so hoch wie die Zeilen, ab 6 scrollen
        self.tbl_map.setFixedHeight(hh + min(len(rows), 6) * STYLE.CHECK_ROW_H + 2)
        self._calc_form.setRowVisible(self.tbl_map, bool(rows))
        chips = self.cb_calc_cols.parentWidget()         # Zeile „Optionen“ (von tidy) nur mit Zuordnung
        if isinstance(chips, STYLE.ChipRow):
            self._calc_form.setRowVisible(chips, bool(rows))
        # Hinweis
        warn = False
        if cur is None:
            txt = ""
        elif c.get("error"):
            txt, warn = c["error"], True
        elif g is None:
            txt, warn = T("xr_calc_missing", f=Path(c.get("file") or "").name), True
            if c.get("file") and Path(c["file"]).exists():   # lesbar nicht (z. B. nicht normal beendet): Grund nennen
                try:
                    read_calc_geometry(c["file"])
                except Exception as ex:
                    txt = f"{Path(c['file']).name}: {ex}"
        elif mol is not None and any(mol.find_key(k) is None for k in amap):
            txt, warn = T("xr_calc_stale"), True
        else:
            bits = [T("xr_calc_done", nh=c.get("n_heavy", 0), nH=c.get("n_h", 0), rmsd=f"{c.get('rmsd') or 0:.3f}")]
            if c.get("mirror"):
                bits.append(T("xr_calc_mirror"))
            if (c.get("rmsd") or 1.0) < CALC_SAME_GEOM:      # Einzelpunkt auf den Kristallkoordinaten: kein Vergleich
                warn = True
                bits.append(T("xr_calc_same_geom", rmsd=f"{c['rmsd']:.3f}"))
            if c.get("h_diff"):                              # nicht still: andere H-Zahl kann eine andere Spezies sein
                warn = True
                bits.append(T("xr_calc_hdiff", atoms="; ".join(T("xr_calc_hdiff_at", atom=a, nr=nr, nt=nt)
                                                               for a, nr, nt in c["h_diff"][:6])
                              + (" …" if len(c["h_diff"]) > 6 else "")))
            diff = self.calc_differs(e, mol)
            if diff:
                warn = True
                bits.append(T("xr_calc_amb", params=", ".join(diff[:8]) + (" …" if len(diff) > 8 else "")))
            elif c.get("alts"):
                bits.append(T("xr_calc_equiv", n=len(c["alts"]) + 1))
            elif c.get("rmsd_alt") is not None:
                bits.append(T("xr_calc_next", alt=f"{c['rmsd_alt']:.3f}"))
            if c.get("truncated"):
                from elucida.tabs.dft import MATCH_MAX
                bits.append(T("dft_ref_truncated", n=MATCH_MAX))
            txt = "\n".join(bits)
        self.lbl_calc.setText(minus(txt))
        self.lbl_calc.setStyleSheet(STYLE.WARN_CSS if warn else HINT_CSS)

    def common_box(self):
        """Nur Größe und Formate (keine Achsen)."""
        g = QGroupBox(T("size"))
        f = make_form(g)
        st = self.st
        self.cmb_size = QComboBox()
        for key in ("half_a4", "custom"):
            self.cmb_size.addItem(T({"half_a4": "size_half_a4", "custom": "size_custom"}[key]), key)
        self.cmb_size.setCurrentIndex(max(0, self.cmb_size.findData(st["size"])))
        f.addRow(T("size"), self.cmb_size)
        row = QHBoxLayout()
        self.sp_w = QDoubleSpinBox(decimals=1, minimum=4, maximum=40, singleStep=0.5, suffix=" cm", value=st["w_cm"])
        self.sp_h = QDoubleSpinBox(decimals=1, minimum=3, maximum=40, singleStep=0.5, suffix=" cm", value=st["h_cm"])
        row.addWidget(self.sp_w)
        row.addWidget(QLabel("×"))
        row.addWidget(self.sp_h)
        f.addRow(T("size_wh"), row)
        self.cb_fmt = {}
        for e in ("pdf", "svg", "png"):                   # nur Träger von st["fmt"]: Formate im Tab „Export“
            cb = QCheckBox(e.upper(), g)
            cb.setChecked(st["fmt"].get(e, True))
            cb.hide()
            self.cb_fmt[e] = cb
        for w_ in (self.sp_w, self.sp_h):
            w_.valueChanged.connect(self.changed)
        self.cmb_size.currentIndexChanged.connect(self.changed)
        for cb in self.cb_fmt.values():
            cb.toggled.connect(self.changed)
        self._sync_common()
        return g

    def _sync_common(self):
        if self.cmb_size.currentData() == "half_a4":
            for sp, v in ((self.sp_w, 16.0), (self.sp_h, 11.0)):
                sp.blockSignals(True)
                sp.setValue(v)
                sp.blockSignals(False)
        custom = self.cmb_size.currentData() == "custom"
        self.sp_w.setEnabled(custom)
        self.sp_h.setEnabled(custom)

    def collect_common(self):
        self.st.update(size=self.cmb_size.currentData(), w_cm=self.sp_w.value(), h_cm=self.sp_h.value(),
                       fmt={e: cb.isChecked() for e, cb in self.cb_fmt.items()})

    def _prob_for_style(self, *_):
        """Ellipsoid-Wahrscheinlichkeit wirkt im Kugel-Stab-Stil nicht: ausgrauen und sagen, warum."""
        ball = self.cmb_style.currentData() in BALL_STYLES
        self.sp_prob.setEnabled(not ball)
        self.sp_prob.setToolTip(T("xr_prob_ball") if ball else T("xr_prob_tip"))

    def collect(self):
        self.st.update(prob=self.sp_prob.value(), show_h=self.cb_h.isChecked(), labels=self.cb_lab.isChecked(),
                       h_labels=self.cb_hlab.isChecked(), disorder=self.cmb_dis.currentData(),
                       bond_w=self.sp_bond.value(), style=self.cmb_style.currentData(), label_pt=self.sp_lab.value(),
                       label_mode=self.cmb_labmode.currentData(), wire_h=self.cb_wire_h.isChecked(),
                       label_color=self.cmb_lcol.value(),
                       hide_solv=self.cb_solv.isChecked(), hide_ions=self.cb_ions.isChecked(),
                       calc_cols=self.cb_calc_cols.isChecked(), calc_delta=self.cb_calc_delta.isChecked())
        self.cmb_labmode.setEnabled(self.cb_lab.isChecked())

    # -- Einträge -------------------------------------------------------------------------
    def entries(self):
        return self.st["entries"]

    def entry(self):
        es = self.entries()
        cur = self.st.get("current")
        for e in es:
            if e["uid"] == cur:
                return e
        return es[0] if es else None

    def add_cif(self):
        if not self.main.ensure_project():
            return
        ps, _ = QFileDialog.getOpenFileNames(self, T("xr_add"), self.main.settings.value("last_dir", ""),
                                             f"CIF (*.cif);;{T('flt_all')}")
        for p in ps:
            self.load_cif(p)

    def load_cif(self, p):
        """Jeder data_-Block mit Atomen wird ein Eintrag (eine Spalte in den Tabellen)."""
        p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
        try:
            blocks = self.cache(("cif", p), lambda: structure_blocks(p))
            if not blocks:
                raise ValueError(T("xr_no_atoms"))
            for b in blocks:
                Structure(b)
        except Exception as e:
            self.main.error(f"{Path(p).name}: {e}")
            return
        last, own = None, str((getattr(self.main, "compound", None) or {}).get("name") or "") if not self.entries() else ""
        for b in blocks:
            # Name: bei einem Block der Dateiname (Datenblöcke heißen oft nach dem Messlauf, z. B. „…sadabs“); die erste Struktur
            # einer Verbindung heißt wie sie, sonst stünde der Name des Messlaufs in Unterschrift und Tabelle
            name = (own or Path(p).stem) if len(blocks) == 1 else b.name
            e = dict(uid=uuid.uuid4().hex[:8], file=p, block=b.name, name=name, ref="", ccdc="", view=None,
                     zoom=1.0, pan=[0.0, 0.0], layout={}, hidden_frags=[], params=[], hidden_atoms=[],
                     label_on={}, wire=[], wire_name="")
            self.entries().append(e)
            last = e["uid"]
        self.st["current"] = last
        self.sel = []
        self.sync_widgets()
        self.render()

    def remove_entry(self, e=None):
        """Gewählte Struktur (oder e) entfernen; die gezeigte bleibt stehen, wenn eine andere geht."""
        e = e or self.entry()
        if e is None:
            return False

        def drop():
            self.st["entries"] = [x for x in self.entries() if x["uid"] != e["uid"]]
            if self.st.get("current") in (None, e["uid"]):
                self.st["current"] = self.entries()[0]["uid"] if self.entries() else None
                self.sel = []
            self.sync_widgets()
            self.render()
        return RM.remove(self, [e], drop, e.get("name") or Path(e["file"]).name)

    def move_entry(self, d):
        e = self.entry()
        if e is not None:
            i = self.entries().index(e)
            self.move_row(i, i + d)

    def move_row(self, src, dst):
        es = self.entries()
        e = es[src] if 0 <= src < len(es) else None
        if TABS.move_item(es, src, dst):
            self.st["current"] = e["uid"]                    # Auswahl bleibt an der gezogenen Struktur
            self.sync_widgets()
            self.render()

    def entry_edited(self, item):
        if self._loading:
            return
        es = self.entries()
        r = item.row()
        if r >= len(es):
            return
        key = ("name", "ref", "ccdc")[item.column()]
        es[r][key] = item.text().strip()
        self.update_tables()
        self.main.push_undo()

    def entry_selected(self):
        if self._loading:
            return
        rows = self.tbl.selectionModel().selectedRows()
        if not rows:
            return
        es = self.entries()
        r = rows[0].row()
        if r < len(es) and es[r]["uid"] != self.st.get("current"):
            self.st["current"] = es[r]["uid"]
            self.sel = []
            self.sync_widgets()
            self.render()

    # -- Modell ---------------------------------------------------------------------------
    def structure(self, e):
        p = e["file"]
        if not p or not Path(p).exists():
            return None
        blocks = self.cache(("cif", p), lambda: structure_blocks(p))
        for b in blocks:
            if b.name == e["block"]:
                return self.cache(("cifstruct", p, b.name), lambda: Structure(b))
        return None

    def molecule(self, e):
        S = self.structure(e)
        if S is None:
            return None
        key = (e["file"], e["block"], self.st["disorder"])
        if key not in self._mol_cache:
            self._mol_cache[key] = Molecule(S, self.st["disorder"])
        return self._mol_cache[key]

    def view_of(self, e, mol):
        v = e.get("view")
        if v and len(v) == 9:
            return np.array(v, float).reshape(3, 3)
        o = self.opts(e)
        hid, kinds, wire = set(o["hidden_frags"]), set(o["hide_kinds"]), o["wire"]
        use = [k for k, a in enumerate(mol.atoms) if a["el"] not in ("H", "D") and a["key"] not in wire
               and a["key"] not in set(o["hidden_atoms"]) and a.get("frag") not in hid
               and mol.fragments[a["frag"]]["kind"] not in kinds]
        return default_view(mol, use=use or None)        # alle sichtbaren Teile (auch Lösungsmittel/Ionen)

    # -- Oberfläche -----------------------------------------------------------------------
    def sync_widgets(self):
        self._loading = True
        st = self.st
        self.cmb_bg.sync()
        es = self.entries()
        self.tbl.setRowCount(len(es))
        cur = self.entry()
        for r, e in enumerate(es):
            for c, k in enumerate(("name", "ref", "ccdc")):
                val = e.get(k) or ""
                if k == "ccdc" and not val:
                    S = self.structure(e)
                    val = ""
                    if S is not None:
                        val = crystal_values(S.block)["ccdc"]
                it = QTableWidgetItem(val)
                if k == "name":
                    it.setToolTip(f"{Path(e['file']).name}: data_{e['block']}")
                self.tbl.setItem(r, c, it)
        if cur is not None:
            self.tbl.selectRow(es.index(cur))
        for w_, v in ((self.sp_prob, int(st["prob"])), (self.sp_bond, st.get("bond_w", 0.08)),
                      (self.sp_lab, st.get("label_pt", 0.0))):
            w_.setValue(v)
        self.cmb_dis.setCurrentIndex(max(0, self.cmb_dis.findData(st["disorder"])))
        self.cb_h.setChecked(st["show_h"])
        self.cb_lab.setChecked(st["labels"])
        self.cb_hlab.setChecked(st["h_labels"])
        self.cb_wire_h.setChecked(st.get("wire_h", False))
        self.cb_solv.setChecked(st.get("hide_solv", False))
        self.cb_ions.setChecked(st.get("hide_ions", False))
        self.cb_calc_cols.setChecked(st.get("calc_cols", True))
        self.cb_calc_delta.setChecked(st.get("calc_delta", False))
        self.cmb_labmode.setCurrentIndex(max(0, self.cmb_labmode.findData(st.get("label_mode", "all"))))
        self.cmb_labmode.setEnabled(st["labels"])
        self.cmb_lcol.sync()
        self.ed_wire.setText((cur or {}).get("wire_name") or "")
        self.cmb_style.setCurrentIndex(max(0, self.cmb_style.findData(allowed_style(st.get("style", "mercury"), XRAY_STYLES,
                                                                                    "mercury"))))
        self._prob_for_style()
        self.fill_colors()
        self.fill_atoms()
        self.fill_frags()
        self.fill_params()
        self.fill_calc()
        self._loading = False

    def fill_colors(self):
        while self.color_grid.count():
            w_ = self.color_grid.takeAt(0).widget()
            if w_ is not None:
                w_.deleteLater()
        order = self.elements()
        cols = self.st.get("colors") or {}
        for n, el in enumerate(order):
            box = QWidget()
            h = QHBoxLayout(box)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(8)
            h.addStretch(1)                                    # Paar mittig in seiner Zelle (wie die übrigen Farbfelder)
            h.addWidget(QLabel(el))
            b_ = TABS.color_button(cols.get(el) or default_color(el, self.st.get("style")),
                                   lambda c, el=el: self.set_color(el, c), small=True)       # flach wie alle Farbfelder
            h.addWidget(b_)
            h.addStretch(1)
            self.color_grid.addWidget(box, n // 4, n % 4)

    def elements(self):
        """Elemente aller Strukturen (C, H zuerst) – Farbfelder und Labelfarbe je Element."""
        els = set()
        for e in self.entries():
            S = self.structure(e)
            if S is not None:
                els |= {a["el"] for a in S.atoms}
        return [x for x in ("C", "H") if x in els] + sorted(els - {"C", "H"})

    def set_color(self, el, c):
        self.st.setdefault("colors", {})[el] = c
        self.render()

    def reset_colors(self):
        self.st["colors"] = {}
        self.fill_colors()
        self.render()

    def fill_frags(self):
        self.lst_frag.setRowCount(0)
        STYLE.fit_check_table(self.lst_frag, 3)
        e = self.entry()
        mol = self.molecule(e) if e else None
        if mol is None:
            return
        hidden = set(e.get("hidden_frags") or [])
        for i, fr in enumerate(mol.fragments):
            kind = fr.get("kind")
            tag = {"main": T("xr_main_frag"), "molecule": T("xr_kind_molecule"),
                   "solvent": T("xr_kind_solvent"), "ion": T("xr_kind_ion")}.get(kind, "")
            if fr.get("name") and kind in ("solvent", "ion"):
                tag = f"{fr['name']}, {tag}"
            tag = tag[:1].upper() + tag[1:]                # Zellwert groß (Entscheidung 199/200), „Name, solvent“ bleibt
            self.lst_frag.blockSignals(True)
            STYLE.check_row(self.lst_frag, i, (str(i + 1), fr["formula"], tag or "–"), i not in hidden)
            self.lst_frag.blockSignals(False)
        STYLE.fit_check_table(self.lst_frag, 3)

    def frag_toggled(self, item):
        if self._loading:
            return
        e = self.entry()
        hidden = set(e.get("hidden_frags") or [])
        i = item.data(Qt.UserRole)
        hidden.discard(i) if item.checkState() == Qt.Checked else hidden.add(i)
        e["hidden_frags"] = sorted(hidden)
        self.timer.start()

    def fill_atoms(self):
        """Je Atom: sichtbar (auch einzelne H) und Label (überschreibt die Vorgabe)."""
        was = self._loading
        self._loading = True
        e = self.entry()
        mol = self.molecule(e) if e else None
        kinds = set(self.opts(e)["hide_kinds"]) if e else set()
        atoms = [] if mol is None else [a for a in mol.atoms if a.get("frag") not in set(e.get("hidden_frags") or [])
                                        and mol.fragments[a["frag"]]["kind"] not in kinds
                                        and (self.st["show_h"] or a["el"] not in ("H", "D"))]
        wire = set((e or {}).get("wire") or [])
        self.tbl_atoms.setRowCount(len(atoms))
        hidden = set((e or {}).get("hidden_atoms") or [])
        o = self.opts(e) if e else {}
        for r, a in enumerate(atoms):
            it = QTableWidgetItem(atom_name(a))
            it.setFlags(Qt.ItemIsEnabled)
            it.setData(Qt.UserRole, a["key"])
            self.tbl_atoms.setItem(r, 0, it)
            for c, on in ((1, a["key"] not in hidden), (2, label_shown(a, o)), (3, a["key"] in wire)):
                it = QTableWidgetItem()
                it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
                it.setCheckState(Qt.Checked if on else Qt.Unchecked)
                it.setData(Qt.UserRole, a["key"])
                self.tbl_atoms.setItem(r, c, it)
        self._loading = was

    def atom_toggled(self, item):
        if self._loading or item.column() == 0:
            return
        e = self.entry()
        if e is None:
            return
        key, on = item.data(Qt.UserRole), item.checkState() == Qt.Checked
        if item.column() == 1:
            hidden = set(e.get("hidden_atoms") or [])
            hidden.discard(key) if on else hidden.add(key)
            e["hidden_atoms"] = sorted(hidden)
            self.sel = [k for k in self.sel if k not in hidden]
        elif item.column() == 3:
            wire = set(e.get("wire") or [])
            wire.add(key) if on else wire.discard(key)
            e["wire"] = sorted(wire)
        else:
            self.set_label(key, on)
            return
        self.timer.start()

    def set_label(self, key, on):
        """Label je Atom; entspricht es der Vorgabe, wird die Ausnahme gelöscht."""
        e = self.entry()
        mol = self.molecule(e) if e else None
        if mol is None:
            return
        k = mol.find_key(key)
        lo = e.setdefault("label_on", {})
        lo.pop(key, None)
        if k is not None and label_shown(mol.atoms[k], self.opts(e)) != on:
            lo[key] = bool(on)
        self.timer.start()

    def atom_double_clicked(self, k):
        """Doppelklick: Label dieses Atoms an/aus (der erste Klick des Doppelklicks wählt nicht aus)."""
        if self.F is None:
            return
        a = self.F.mol.atoms[k]
        if a["key"] in self.sel:
            self.sel.remove(a["key"])
            self.update_measure()
        self.set_label(a["key"], not label_shown(a, self.opts(self.entry())))
        self._loading = True
        self.fill_atoms()
        self._loading = False

    def set_all_labels(self, on):
        e = self.entry()
        mol = self.molecule(e) if e else None
        if mol is None:
            return
        o = dict(self.opts(e), label_on={})
        if not self.st["labels"]:
            self.st["labels"] = True
            self.cb_lab.setChecked(True)
        e["label_on"] = {a["key"]: on for a in mol.atoms if label_shown(a, o) != on}
        self.fill_atoms()
        self.render()

    def reset_atom_overrides(self):
        e = self.entry()
        if e is not None:
            e.update(hidden_atoms=[], label_on={})
            self.fill_atoms()
            self.render()

    def disorder_changed(self, *_):
        if self._loading:
            return
        self.sel = []
        self.changed()
        for e in self.entries():                      # anderes Modell (Fehlordnungsteil): Zuordnung neu bestimmen
            if e.get("calc"):
                self.assign_calc(e)
        self._loading = True
        self.fill_frags()
        self.fill_calc()
        self._loading = False

    def fill_params(self):
        self.lst_par.setRowCount(0)
        e = self.entry()
        mol = self.molecule(e) if e else None
        for r, p in enumerate((e or {}).get("params") or []):
            m = measure(mol, p["atoms"]) if mol else None
            name = param_name(mol, p["atoms"]) if mol else param_label(p["atoms"])
            self.lst_par.insertRow(r)
            self.lst_par.setItem(r, 0, QTableWidgetItem(name))
            self.lst_par.setItem(r, 1, QTableWidgetItem((minus(m["text"]) if m else "–") +
                                                        ("" if (m is None or m["source"] == "cif") else " *")))

    def move_param(self, d):
        e = self.entry()
        i = self.lst_par.currentRow()
        ps = (e or {}).get("params") or []
        j = i + d
        if 0 <= i < len(ps) and 0 <= j < len(ps):
            ps[i], ps[j] = ps[j], ps[i]
            self.fill_params()
            self.lst_par.selectRow(j)
            self.update_tables()
            self.main.push_undo()

    def remove_param(self):
        e = self.entry()
        i = self.lst_par.currentRow()
        ps = (e or {}).get("params") or []
        if 0 <= i < len(ps):
            del ps[i]
            self.fill_params()
            self.update_tables()
            self.main.push_undo()

    # -- Drahtmodell ------------------------------------------------------------------------
    def wire_selected(self):
        """Gewählte Bindung: der Substituent dahinter (kleinere Seite) wird Drahtmodell; sonst die gewählten Atome."""
        e = self.entry()
        mol = self.molecule(e) if e else None
        if mol is None or not self.sel:
            self.main.statusBar().showMessage(T("xr_wire_hint"), 6000)
            return
        idx = [mol.find_key(k) for k in self.sel]
        idx = [k for k in idx if k is not None]
        add = set(idx)
        if len(idx) == 2 and (min(idx), max(idx)) in set(mol.bonds):
            side = mol.substituent(idx[0], idx[1])
            if side is None:
                self.main.statusBar().showMessage(T("xr_wire_ring"), 8000)
                return
            add = side
        e["wire"] = sorted(set(e.get("wire") or []) | {mol.atoms[k]["key"] for k in add})
        self.sel = []
        self.update_measure()
        self.render()

    def unwire_selected(self):
        """Gewählte Atome (bzw. Substituent hinter der gewählten Bindung) wieder normal; ohne Auswahl alle."""
        e = self.entry()
        mol = self.molecule(e) if e else None
        if mol is None:
            return
        if not self.sel:
            e["wire"] = []
        else:
            idx = [k for k in (mol.find_key(x) for x in self.sel) if k is not None]
            drop = set(idx)
            if len(idx) == 2 and (min(idx), max(idx)) in set(mol.bonds):
                drop = mol.substituent(idx[0], idx[1]) or drop
            keys = {mol.atoms[k]["key"] for k in drop}
            e["wire"] = [k for k in e.get("wire") or [] if k not in keys]
        self.sel = []
        self.update_measure()
        self.render()

    def wire_name_changed(self):
        e = self.entry()
        if e is not None and self.ed_wire.text().strip() != (e.get("wire_name") or ""):
            e["wire_name"] = self.ed_wire.text().strip()
            self.update_tables()
            self.main.push_undo()

    # -- Bildunterschrift -------------------------------------------------------------------
    # -- Packung (Paket C 1.2.0) ------------------------------------------------------------
    def build_pack_cards(self):
        """Karten „Packung“ (Darstellung: Abbildung, Blickrichtung, Regel, H, Farbe, SI) und „Abstände in der Packung“
        (Auswertung: Vorschläge nach vdW-Radien, Ringe, eigene Kontakte); Ergebnisseite „Abstände“ (arrange)."""
        g = QGroupBox(T("xray_pack_card"))
        g.setToolTip(T("xray_pack_card_tip"))
        f = make_form(g)
        self.cmb_pack = QComboBox()
        self.cmb_pack.addItem(T("xray_pack_fig_mol"), False)
        self.cmb_pack.addItem(T("xray_pack_fig_pack"), True)
        f.addRow(T("xray_pack_fig"), self.cmb_pack)
        self.cmb_pack_axis = QComboBox()
        for ax_ in "abc":
            self.cmb_pack_axis.addItem(T("xray_pack_along", a=ax_), ax_)
        self.cmb_pack_axis.addItem(T("xray_pack_free"), "")
        self.cmb_pack_axis.setToolTip(T("xray_pack_axis_tip"))
        f.addRow(T("xray_pack_axis"), self.cmb_pack_axis)
        self.cmb_pack_rule = QComboBox()
        for key_ in ("centroid", "touch"):
            self.cmb_pack_rule.addItem(T("xray_pack_rule_" + key_), key_)
        self.cmb_pack_rule.setToolTip(T("xray_pack_rule_tip"))
        f.addRow(T("xray_pack_rule"), self.cmb_pack_rule)

        def pick_color(c):
            e_ = self.entry()
            if e_ is not None:
                self.pack(e_)["color"] = c
                self.render()
        self.btn_pack_color = TABS.color_button(PACK_COLOR, pick_color)
        f.addRow(T("xray_pack_color"), self.btn_pack_color)
        self.cb_pack_h = QCheckBox(T("xray_pack_h"))
        self.cb_pack_si = QCheckBox(T("xray_pack_si"))
        self.cb_pack_si.setToolTip(T("xray_pack_si_tip"))
        f.addRow(self.cb_pack_h)
        f.addRow(self.cb_pack_si)
        TABS.si_elsewhere(f, self.cb_pack_si, self, "xray", T("export_part_packing"))
        self.grp_pack = g
        # erste Karte im Schritt Darstellung (vor „Darstellung“): wer das Packungsbild sucht, findet es ohne Scrollen
        at = next((i for i in range(self.lv.count()) if isinstance(STYLE.item_at(self.lv, i).widget(), QGroupBox)
                   and STYLE.item_at(self.lv, i).widget().title() == T("xr_display")), self.lv.count())
        self.lv.insertWidget(at, g)

        g = QGroupBox(T("xray_pack_contacts"))
        g.setToolTip(T("xray_pack_contacts_tip"))
        f = make_form(g)
        self.sp_pack_tol = QDoubleSpinBox(decimals=2, minimum=-1.0, maximum=1.5, singleStep=0.05, suffix=" Å")
        self.sp_pack_tol.setToolTip(T("xray_pack_tol_tip"))
        f.addRow(T("xray_pack_tol"), self.sp_pack_tol)
        self.sp_pack_cg = QDoubleSpinBox(decimals=1, minimum=2.0, maximum=8.0, singleStep=0.1, suffix=" Å")
        self.sp_pack_cg.setToolTip(T("xray_pack_cg_tip"))
        f.addRow(T("xray_pack_cg"), self.sp_pack_cg)
        self.sp_pack_ang = QDoubleSpinBox(decimals=0, minimum=0.0, maximum=45.0, singleStep=1.0, suffix=" °")
        self.sp_pack_ang.setToolTip(T("xray_pack_ang_tip"))
        f.addRow(T("xray_pack_ang"), self.sp_pack_ang)
        self.cb_pack_heavy = QCheckBox(T("xray_pack_heavy"))
        self.cb_pack_heavy.setToolTip(T("xray_pack_heavy_tip"))
        f.addRow(self.cb_pack_heavy)
        self.tbl_pack = STYLE.check_table((T("xray_pack_col_kind"), T("xray_pack_col_contact"), "d [Å]"))
        self.tbl_pack.setToolTip(T("xray_pack_tbl_tip"))
        STYLE.empty_note(self.tbl_pack, T("xray_pack_none"))
        self.tbl_pack.itemChanged.connect(self.pack_toggled)
        f.addRow(self.tbl_pack)
        self.lbl_pack_off = STYLE.HintLabel("")              # P2-B8: Häkchen wirken nur im Packungsbild – das sagen
        self.lbl_pack_off.setWordWrap(True)
        self.lbl_pack_off.setStyleSheet(HINT_CSS)
        self.lbl_pack_off.linkActivated.connect(self._show_pack_choice)
        f.addRow(self.lbl_pack_off)
        row = QHBoxLayout()
        self.btn_pack_add = QPushButton(T("xray_pack_add"))
        self.btn_pack_add.setToolTip(T("xray_pack_add_tip"))
        self.btn_pack_add.clicked.connect(self.pack_add_selected)
        b = QPushButton(T("xray_pack_clear"))
        b.clicked.connect(self.pack_clear)
        row.addWidget(self.btn_pack_add)
        row.addWidget(b)
        f.addRow(row)
        self.lv.addWidget(g)
        self.cmb_pack.currentIndexChanged.connect(self.pack_changed)
        for w_ in (self.cmb_pack_axis, self.cmb_pack_rule):
            w_.currentIndexChanged.connect(self.pack_changed)
        for w_ in (self.cb_pack_h, self.cb_pack_si, self.cb_pack_heavy):
            w_.toggled.connect(self.pack_changed)
        for w_ in (self.sp_pack_tol, self.sp_pack_cg, self.sp_pack_ang):
            w_.valueChanged.connect(self.pack_changed)
        # Ergebnisseite: gezeigte Abstände wie in der SI (Kontakt, Art, d, Winkel, Versatz, Symmetrie)
        self.grp_pack_res = QGroupBox(T("xray_pack_page"))
        self.grp_pack_res.setProperty("hug", True)
        v = QVBoxLayout(self.grp_pack_res)
        self.tbl_pack_res = STYLE.summary_grid([T("xray_pack_col_contact"), T("xray_pack_col_kind"), "d [Å]",
                                                T("xray_pack_col_angle"), T("xray_pack_col_slip"),
                                                T("xray_pack_col_sym")])
        STYLE.name_table(self.tbl_pack_res, "contacts", "Packing contacts", csv=True)   # früher nur in captions.txt
        STYLE.rich_header(self.tbl_pack_res)
        v.addWidget(self.tbl_pack_res)
        self.lbl_pack_res = STYLE.SciLabel(empty=T("xray_pack_res_none"))
        self.lbl_pack_res.setWordWrap(True)
        v.addWidget(self.lbl_pack_res)
        self.lv.addWidget(self.grp_pack_res)
        self._pack_sug = []

    def pack(self, e):
        """Einstellungen des Packungsbilds einer Struktur (im Eintrag, mit Vorgaben ergänzt)."""
        pk = e.setdefault("pack", {})
        for k_, v_ in PACK_DEFAULT.items():
            pk.setdefault(k_, list(v_) if isinstance(v_, list) else v_)
        return pk

    def sync_pack_widgets(self):
        e = self.entry()
        ws = (self.cmb_pack, self.cmb_pack_axis, self.cmb_pack_rule, self.cb_pack_h, self.cb_pack_si, self.cb_pack_heavy,
              self.sp_pack_tol, self.sp_pack_cg, self.sp_pack_ang)
        for w_ in ws:
            w_.blockSignals(True)
        try:
            pk = self.pack(e) if e is not None else dict(PACK_DEFAULT)
            self.cmb_pack.setCurrentIndex(1 if pk["on"] else 0)
            self.cmb_pack_axis.setCurrentIndex(max(0, self.cmb_pack_axis.findData(pk["axis"])))
            self.cmb_pack_rule.setCurrentIndex(max(0, self.cmb_pack_rule.findData(pk["rule"])))
            self.cb_pack_h.setChecked(bool(pk["h"]))
            self.cb_pack_si.setChecked(bool(pk["si"]))
            self.cb_pack_heavy.setChecked(bool(pk["heavy"]))
            self.sp_pack_tol.setValue(float(pk["tol"]))
            self.sp_pack_cg.setValue(float(pk["cg"]))
            self.sp_pack_ang.setValue(float(pk["ang"]))
            self.btn_pack_color.setProperty("color", pk["color"])
            self.btn_pack_color.setStyleSheet(STYLE.swatch_css(pk['color']))
        finally:
            for w_ in ws:
                w_.blockSignals(False)

    def pack_changed(self, *_):
        e = self.entry()
        if e is None or self._loading:
            return
        pk, src = self.pack(e), self.sender()
        on = bool(self.cmb_pack.currentData())
        if on and not pk.get("used"):                       # erstes Packungsbild: auch in die SI
            pk.update(used=True, si=True)
        elif src is self.cb_pack_si:
            pk["si"] = self.cb_pack_si.isChecked()
        axis = self.cmb_pack_axis.currentData()
        if src is self.cmb_pack_axis and axis:              # neue Blickrichtung: Ansicht und Maßstab neu
            pk.update(axis=axis, view=None, pan=[0.0, 0.0], zoom=1.0)
            pk.pop("ext", None)
        pk.update(on=on, rule=self.cmb_pack_rule.currentData(), h=self.cb_pack_h.isChecked(),
                  heavy=self.cb_pack_heavy.isChecked(), tol=self.sp_pack_tol.value(), cg=self.sp_pack_cg.value(),
                  ang=self.sp_pack_ang.value())
        self.sel = []
        self.sync_pack_widgets()
        self.render()

    def pack_view(self, e, S):
        pk = self.pack(e)
        v = pk.get("view")
        if v and len(v) == 9:
            return np.array(v, float).reshape(3, 3)
        return axis_view(S, pk["axis"] or "a")

    def pack_suggestions(self, e, mol):
        """Vorschläge (zwischengespeichert je Struktur und Einstellungen)."""
        pk, o = self.pack(e), self.opts(e)
        hidden = tuple(sorted(set(o["hidden_frags"]) | {fi for fi, fr in enumerate(mol.fragments)
                                                         if fr["kind"] in set(o["hide_kinds"])}))
        key = ("packsug", e["file"], e["block"], self.st["disorder"], round(pk["tol"], 3), bool(pk["heavy"]),
               round(pk["cg"], 2), round(pk["ang"], 1), hidden)
        return self.cache(key, lambda: contact_suggestions(mol, pk["tol"], pk["heavy"], pk["cg"], pk["ang"], hidden))

    def pack_contacts(self, e, mol):
        """Gezeigte Abstände -> [(Kontakt, Geometrie)] (ohne fehlende, z. B. nach Wechsel der Fehlordnung)."""
        pk = self.pack(e)
        out = []
        for c in pk.get("shown") or []:
            geo = contact_geom(mol, c, ang_tol=pk["ang"])
            if geo is not None:
                out.append((c, geo))
        return out

    def build_pack(self, fig, e, mol, interactive=True):
        """Packungsbild: Zellinhalt nach der Regel, dazu die Partner gezeigter Abstände (eine Instanz je Abstand, die
        erste Kopie mit dem Schwerpunkt in der Zelle)."""
        S, pk, o = mol.S, self.pack(e), self.opts(e)
        hidden = set(o["hidden_frags"]) | {fi for fi, fr in enumerate(mol.fragments) if fr["kind"] in set(o["hide_kinds"])}
        extra, draw = [], []
        names, _, _ = contact_names(mol, [c for c, _ in self.pack_contacts(e, mol)], mol_rings(mol))
        for (c, geo), name in zip(self.pack_contacts(e, mol), names):
            fa = mol.atoms[mol.find_key(c["a"][0])]["frag"]
            fb = mol.atoms[mol.find_key(c["b"][0])]["frag"]
            Ga, Gb = g_of(c["ga"]), g_of(c["gb"])
            ca = np.mean([apply(Ga, mol.atoms[k]["frac"]) for k in mol.fragments[fa]["atoms"]], axis=0)
            t = -np.floor(ca + 1e-9)
            extra += [(fa, (Ga[0], Ga[1] + t)), (fb, (Gb[0], Gb[1] + t))]
            sh = S.M @ t
            txt = self.pack_value_text(c, geo)
            draw.append(dict(p1=geo["p1"] + sh, p2=geo["p2"] + sh, text=txt,
                             cents=[geo["c1"] + sh, geo["c2"] + sh] if "c1" in geo else []))
        key = ("packmol", e["file"], e["block"], self.st["disorder"], pk["rule"], tuple(sorted(hidden)),
               tuple((fi, tuple(g_key(G))) for fi, G in extra))
        pm = self.cache(key, lambda: PackMol(mol, pk["rule"], hidden, extra))
        if pm.truncated:
            self.add_note(T("xray_pack_truncated"))
        cfg = self.base_cfg()
        core.setup_fonts(TABS.plt, cfg)
        opts = dict(self.opts(e), labels=False, show_h=bool(pk["h"]), hidden_frags=[], hide_kinds=[], wire=set(),
                    hidden_atoms=[], label_on={}, contact_color=pk["color"])
        sel = [pm.find_key(k) for k in self.sel] if interactive else []

        R = self.pack_view(e, S)
        if not pk.get("view"):                             # Vorgabe: in der Bildebene so gedreht, dass das Motiv füllt
            cell = cell_edges(S)[0]
            R = fill_rotation(R, [a["xyz"] for a in pm.atoms] + [p for ed in cell for p in ed], cfg["figsize_in"])

        def make(z, shift):
            return PackFigure(cfg, pm, R, opts, {}, fig, cell=cell_edges(S), contacts=draw,
                              selection=[k for k in sel if k is not None], zoom=pk.get("zoom", 1.0) * z,
                              pan=tuple(np.array(pk.get("pan") or (0.0, 0.0), float) + shift), ext=pk.get("ext"))
        # Vorgabe-Ansicht (Blickrichtung ohne eigenes Drehen/Zoomen/Verschieben): Zelle, Moleküle und Werte füllen das Bild
        if pk.get("view") or pk.get("ext") or float(pk.get("zoom", 1.0)) != 1.0 or any(pk.get("pan") or ()):
            return make(1.0, np.zeros(2))
        return fitted_view(make)

    @staticmethod
    def pack_value_text(c, geo):
        """Wert im Bild und in Tabellen: Å mit drei Nachkommastellen wie die gerechneten Messwerte; Ebenen nicht
        parallel: der Winkel statt eines Abstands."""
        if geo["value"] is None:
            return f"{geo['angle']:.1f}°"
        return f"{geo['value']:.3f} Å"

    def show_pack(self):
        """Linke Tabelle (Vorschläge + eigene, Häkchen = im Bild) und Seite „Abstände“ auf den Stand bringen."""
        self.sync_pack_widgets()
        e = self.entry()
        mol = self.molecule(e) if e else None
        t = self.tbl_pack
        t.blockSignals(True)
        t.setRowCount(0)
        self._pack_rows = []
        if mol is None:
            t.blockSignals(False)
            STYLE.fill_summary(self.tbl_pack_res, [])
            self.lbl_pack_res.setText("")
            self.lbl_pack_off.setText("")
            return
        pk = self.pack(e)
        shown = {contact_id(c) for c in pk.get("shown") or []}
        sug = list(self.pack_suggestions(e, mol))
        own = [c for c in pk.get("shown") or [] if contact_id(c) not in {contact_id(x) for x in sug}]
        rows = sug + own
        rings = mol_rings(mol)
        # römische Ziffern wie auf der Seite „Abstände“ und in der Unterschrift: die gezeigten Kontakte zuerst nummerieren
        cs = self.pack_contacts(e, mol)
        first = [c for c, _ in cs]
        ids = {contact_id(c) for c in first}
        order = first + [c for c in rows if contact_id(c) not in ids]
        by_id = {contact_id(c): (n_, s_) for c, n_, s_ in zip(order, *contact_names(mol, order, rings)[::2])}
        names, syms = [by_id[contact_id(c)][0] for c in rows], [by_id[contact_id(c)][1] for c in rows]
        for c, name, sym in zip(rows, names, syms):
            geo = contact_geom(mol, c, ang_tol=pk["ang"])
            if geo is None:
                continue
            it_ = STYLE.check_row(t, len(self._pack_rows), (T("xray_pack_kind_" + c["kind"]), name,
                                                          self.pack_value_text(c, geo).replace(" Å", "")),
                                  contact_id(c) in shown)
            t.item(it_.row(), 2).setToolTip(minus(sym))          # Symmetrieoperation des Partners
            self._pack_rows.append(c)
        STYLE.fit_check_table(t, 8)
        t.blockSignals(False)
        self.btn_pack_add.setEnabled(bool(pk["on"]))
        self.lbl_pack_off.setText("" if pk["on"] or not self._pack_rows else T("xray_pack_off_hint"))
        # Seite „Abstände“: die gezeigten mit Symmetriecodes
        names, codes, syms = contact_names(mol, [c for c, _ in cs], rings)
        res = []
        for (c, geo), name, sym in zip(cs, names, syms):
            N = STYLE.num
            res.append([name, N(T("xray_pack_kind_" + c["kind"]), T_en("xray_pack_kind_" + c["kind"])),
                        N(f"{geo['value']:.3f}", geo["value"]) if geo["value"] is not None else "–",
                        N(f"{geo['angle']:.1f}", geo["angle"]) if geo.get("angle") is not None else "–",
                        N(f"{geo['slip']:.3f}", geo["slip"]) if c["kind"] == "cent" or
                        (c["kind"] == "plane" and geo["value"] is not None) else "–", sym])
        STYLE.fill_summary(self.tbl_pack_res, res)
        notes = []
        for n_, atoms_ in cg_definitions(mol, rings, [c for c, _ in cs]):
            notes.append(T("xray_pack_cg_def", n=n_, atoms=atoms_))
        if cs:
            notes.append(T("xray_pack_calc_note"))
        if res:                                               # ohne Abstände der Platzhalter, nicht das Zitat
            notes.append(T("xray_pack_bondi", ref=BONDI_REF))
        self.lbl_pack_res.setText("\n".join(notes), plain=bool(res))

    def _show_pack_choice(self, *_):
        """Link im Hinweis: Feld „Abbildung“ der Karte „Packung“ zeigen (schaltet nichts um)."""
        self.steps.reveal(self.cmb_pack)
        self.cmb_pack.setFocus()

    def pack_toggled(self, item):
        if item.column() != 0:
            return
        e = self.entry()
        i = item.data(Qt.UserRole)
        if e is None or i is None or i >= len(self._pack_rows):
            return
        pk = self.pack(e)
        c = self._pack_rows[i]
        cid = contact_id(c)
        keep = [x for x in pk.get("shown") or [] if contact_id(x) != cid]
        if item.checkState() == Qt.Checked:
            keep.append({k_: c[k_] for k_ in ("kind", "a", "ga", "b", "gb")} | ({"own": True} if c.get("own") else {}))
        pk["shown"] = keep
        QTimer.singleShot(0, self, self.render)

    def pack_add_selected(self):
        """Eigener Abstand: zwei im Packungsbild gewählte Atome aus verschiedenen Molekülen (Messlogik wie measure:
        Atom-Schlüssel, Lage über die Operation der Kopie)."""
        e = self.entry()
        if e is None or self.F is None or not isinstance(self.F.mol, PackMol) or len(self.sel) != 2:
            return self.main.error(T("xray_pack_add_need"))
        pm = self.F.mol
        a, b = (pm.atoms[pm.find_key(k)] for k in self.sel)
        if a["frag"] == b["frag"]:
            return self.main.error(T("xray_pack_add_same"))
        base = pm.base
        c = dict(kind="atoms", a=[base.atoms[a["base"]]["key"]], ga=a["G"], b=[base.atoms[b["base"]]["key"]],
                 gb=b["G"], own=True)
        pk = self.pack(e)
        if contact_id(c) not in {contact_id(x) for x in pk.get("shown") or []}:
            pk.setdefault("shown", []).append(c)
        self.sel = []
        self.render()

    def pack_clear(self):
        e = self.entry()
        if e is not None:
            self.pack(e)["shown"] = []
            self.render()

    def pack_caption(self, e=None):
        """Unterschrift des Packungsbilds -> (Klartext, HTML): Blickrichtung, Regel, Ausgeblendetes, Ellipsoide, die
        gezeigten Abstände (bis CAPTION_MAX hier, sonst Verweis auf die Tabelle), Symmetriecodes, Ringe, Herkunft."""
        import html as _html
        e = e or self.entry()
        mol = self.molecule(e) if e else None
        if mol is None:
            return "", ""
        pk, st = self.pack(e), self.st
        name = e.get("name") or e["block"]
        axis = pk["axis"]
        view = f"viewed along the crystallographic {axis} axis" if axis else "in a rotated view"
        view_h = f"viewed along the crystallographic <i>{axis}</i> axis" if axis else "in a rotated view"
        rule = ("molecules whose centroid lies within the unit cell" if pk["rule"] == "centroid"
                else "all molecules with at least one atom within the unit cell")
        cs = self.pack_contacts(e, mol)
        rings = mol_rings(mol)
        names, codes, _ = contact_names(mol, [c for c, _ in cs], rings)
        head = f"Crystal packing of {name}: unit cell {view}, {rule}"
        head_h = f"Crystal packing of <b>{_html.escape(name)}</b>: unit cell {view_h}, {rule}"
        tail = ""
        if not pk["h"]:
            tail += "; hydrogen atoms are omitted for clarity"
        tail += f". Thermal ellipsoids are shown with {int(st['prob'])}% probability."
        if cs and len(cs) <= CAPTION_MAX:
            parts = []
            for (c, geo), n in zip(cs, names):
                if c["kind"] == "atoms":
                    parts.append(f"{n} {geo['value']:.3f} Å")
                elif c["kind"] == "cent":
                    parts.append(f"{n} {geo['value']:.3f} Å (slip {geo['slip']:.3f} Å)")
                elif geo["value"] is not None:
                    parts.append(f"interplanar distance {n} {geo['value']:.3f} Å (interplanar angle {geo['angle']:.1f}°)")
                else:
                    parts.append(f"{n}: planes not parallel ({geo['angle']:.1f}°)")
            tail += " Dashed lines: " + "; ".join(parts) + "."
        elif cs:
            tail += " Dashed lines: intermolecular distances as listed in the following table."
        if cs:
            defs = [f"Cg{n_}: centroid of {atoms_}" for n_, atoms_ in cg_definitions(mol, rings, [c for c, _ in cs])]
            if defs:
                tail += " " + "; ".join(defs) + "."
            if codes and len(cs) <= CAPTION_MAX:
                tail += (" Symmetry code" + ("s" if len(codes) > 1 else "") + ": "
                         + "; ".join(f"({r}) {op}" for r, op in codes) + ".")
            tail += " Distances calculated from the atomic coordinates; no s.u. in the CIF."
        return minus(head + tail), head_h + _html.escape(minus(tail))

    def pack_si_blocks(self, e, out_dir):
        """Packungsbild für die SI (Haken „In die SI“): Bild eng beschnitten, Unterschrift, bei mehr als CAPTION_MAX
        Abständen eine Tabelle mit Symmetriecodes."""
        pk = self.pack(e)
        mol = self.molecule(e)
        if mol is None or not pk.get("si"):
            return []
        fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        FigureCanvasAgg(fig)
        F = self.build(fig, e, interactive=False, pack=True)
        if F is None:
            return []
        fname = e.get("name") or e["block"]
        out = []
        if out_dir is not None:
            out.append(("image",) + save_tight(F, Path(out_dir) / f"{core.safe_name(fname)}_packing.svg"))
        out.append(("figcap", self.pack_caption(e)[1]))
        cs = self.pack_contacts(e, mol)
        if len(cs) > CAPTION_MAX:
            names, codes, _ = contact_names(mol, [c for c, _ in cs], mol_rings(mol))
            rows = [[esc_markup(n), {"atoms": "contact", "cent": "centroid–centroid", "plane": "interplanar"}[c["kind"]],
                     f"{g['value']:.3f}" if g["value"] is not None else f"({g['angle']:.1f}°)"]
                    for (c, g), n in zip(cs, names)]
            out += [("tabcap", "Intermolecular distances in the crystal of", fname),
                    ("params", ["Contact", "Type", "*d* / Å"], rows, {"fit": True})]
            if codes:
                out.append(("note", "Symmetry codes: " + "; ".join(f"({r}) {minus(op)}" for r, op in codes) + "."))
            out.append(("note", "Calculated from the atomic coordinates; no s.u. in the CIF."))
        return out

    # -- Pulverdiffraktogramm (1.2.0) ------------------------------------------------------
    pxrd_fig, lbl_pxrd_res, txt_pxrd_cap = Filled("pxrd"), Filled("pxrd"), Filled("pxrd")

    def ensure_rendered(self):
        super().ensure_rendered()
        self.late["pxrd"].now()

    def build_pxrd_cards(self):
        """Karten „Pulverdiffraktogramm (PXRD)“ (Auswertung: Messung, Strahlung, Profil, Bereich, Nullpunkt, Hinweis) und
        „PXRD-Abbildung“ (Darstellung: gestapelt/überlagert, Reflexmarken, Farben, SI); Seite „PXRD“ rechts."""
        g = QGroupBox(T("pxrd_card"))
        g.setToolTip(T("pxrd_card_tip"))
        f = make_form(g)
        row = QHBoxLayout()
        self.lbl_pxrd = QLabel("–")
        self.lbl_pxrd.setWordWrap(True)
        b = QPushButton(T("choose"))
        b.clicked.connect(self.choose_pxrd)
        b2 = QPushButton(T("remove"))
        b2.clicked.connect(lambda: self.set_pxrd_file(None))
        row.addWidget(self.lbl_pxrd, 1)
        row.addWidget(b)
        row.addWidget(b2)
        f.addRow(T("pxrd_file"), row)
        self.cmb_pxrd_anode = QComboBox()
        from elucida.core import pxrd as PX
        for an_, (l1_, l2_) in PX.ANODES.items():
            self.cmb_pxrd_anode.addItem(T("pxrd_anode_item", a=an_, l1=f"{l1_:g}", l2=f"{l2_:g}"), an_)
        self.cmb_pxrd_anode.setToolTip(T("pxrd_anode_tip"))
        f.addRow(T("pxrd_anode"), self.cmb_pxrd_anode)
        self.cb_pxrd_ka2 = QCheckBox(T("pxrd_ka2"))
        self.cb_pxrd_ka2.setToolTip(T("pxrd_ka2_tip"))
        self.cb_pxrd_ka2.setProperty("chip_here", True)
        f.addRow(self.cb_pxrd_ka2)
        self.sp_pxrd_fwhm = QDoubleSpinBox(decimals=3, minimum=0.005, maximum=2.0, singleStep=0.01, suffix=" °")
        self.sp_pxrd_fwhm.setToolTip(T("pxrd_fwhm_tip"))
        f.addRow(T("pxrd_fwhm"), self.sp_pxrd_fwhm)
        self.sp_pxrd_eta = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=1.0, singleStep=0.1)
        self.sp_pxrd_eta.setToolTip(T("pxrd_eta_tip"))
        f.addRow(T("pxrd_eta"), self.sp_pxrd_eta)
        row = QHBoxLayout()
        self.cb_pxrd_auto = QCheckBox(T("ir_full"))
        self.sp_pxrd_lo = QDoubleSpinBox(decimals=1, minimum=1.0, maximum=170.0, singleStep=1.0, suffix=" °")
        self.sp_pxrd_hi = QDoubleSpinBox(decimals=1, minimum=2.0, maximum=170.0, singleStep=1.0, suffix=" °")
        for w_ in (self.cb_pxrd_auto, self.sp_pxrd_lo, QLabel("–"), self.sp_pxrd_hi):
            row.addWidget(w_)
        f.addRow(T("pxrd_range"), row)
        self.sp_pxrd_zero = QDoubleSpinBox(decimals=3, minimum=-2.0, maximum=2.0, singleStep=0.01, suffix=" °")
        self.sp_pxrd_zero.setToolTip(T("pxrd_zero_tip"))
        f.addRow(T("pxrd_zero"), self.sp_pxrd_zero)
        self.lbl_pxrd_note = STYLE.HintLabel("")
        self.lbl_pxrd_note.setWordWrap(True)
        self.lbl_pxrd_note.setStyleSheet(HINT_CSS)
        f.addRow(self.lbl_pxrd_note)
        self.grp_pxrd = g
        self.lv.addWidget(g)

        g = QGroupBox(T("pxrd_fig_card"))
        f = make_form(g)
        self.cmb_pxrd_stack = QComboBox()
        self.cmb_pxrd_stack.addItem(T("pxrd_stack"), True)
        self.cmb_pxrd_stack.addItem(T("pxrd_overlay"), False)
        f.addRow(T("pxrd_view"), self.cmb_pxrd_stack)

        def pick(key):
            def fn(c):
                e_ = self.entry()
                if e_ is not None:
                    self.pxrd(e_)[key] = c
                    self.show_pxrd()
            return fn
        self.btn_pxrd_meas = TABS.color_button(PXRD_DEFAULT["c_meas"], pick("c_meas"))
        f.addRow(T("pxrd_c_meas"), self.btn_pxrd_meas)
        self.btn_pxrd_calc = TABS.color_button(PXRD_DEFAULT["c_calc"], pick("c_calc"))
        f.addRow(T("pxrd_c_calc"), self.btn_pxrd_calc)
        self.cb_pxrd_ticks = QCheckBox(T("pxrd_ticks"))
        self.cb_pxrd_si = QCheckBox(T("pxrd_si"))
        self.cb_pxrd_si.setToolTip(T("pxrd_si_tip"))
        f.addRow(self.cb_pxrd_ticks)
        f.addRow(self.cb_pxrd_si)
        TABS.si_elsewhere(f, self.cb_pxrd_si, self, "xray", "PXRD")
        self.grp_pxrd_fig = g
        self.lv.addWidget(g)
        self.pxrd_texts = TABS.PageTexts(self, lambda: "pxrd", self.show_pxrd, "lab_card_pxrd")   # feste Texte (Achsentitel, Legende)
        self.lv.addWidget(self.pxrd_texts.box)
        for w_ in (self.cmb_pxrd_anode, self.cmb_pxrd_stack):
            w_.currentIndexChanged.connect(self.pxrd_changed)
        for w_ in (self.cb_pxrd_ka2, self.cb_pxrd_auto, self.cb_pxrd_ticks, self.cb_pxrd_si):
            w_.toggled.connect(self.pxrd_changed)
        for w_ in (self.sp_pxrd_fwhm, self.sp_pxrd_eta, self.sp_pxrd_lo, self.sp_pxrd_hi, self.sp_pxrd_zero):
            w_.valueChanged.connect(self.pxrd_changed)

        # Seite „PXRD“: Abbildung (füllt die Seite), Hinweise, Bildunterschrift mit „Kopieren“
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from elucida.app.canvas_theme import register as register_canvas
        from PySide6.QtWidgets import QStackedWidget
        self.grp_pxrd_res = QGroupBox(T("pxrd_page"))
        v = QVBoxLayout(self.grp_pxrd_res)
        self.pxrd_fig = MplFigure(figsize=(6.3, 4.3), dpi=TABS.PREVIEW_DPI)
        self.pxrd_canvas = register_canvas(FigureCanvasQTAgg(self.pxrd_fig))
        self.pxrd_host = TABS.CanvasHost(self.pxrd_canvas, self.pxrd_fig, margin=0)
        self.pxrd_host.setMinimumHeight(260)
        content = QWidget()
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.addWidget(self.pxrd_host, 1)
        self.lbl_pxrd_res = STYLE.SciLabel("")
        self.lbl_pxrd_res.setWordWrap(True)
        self.lbl_pxrd_res.setStyleSheet(HINT_CSS)
        cv.addWidget(self.lbl_pxrd_res)
        self.txt_pxrd_cap = STYLE.SiText(empty=T("si_caption_empty"))
        cv.addWidget(self.txt_pxrd_cap)
        self.pxrd_stack = QStackedWidget()
        none = STYLE.SciLabel("", T("pxrd_none"))
        none.setWordWrap(True)
        self.pxrd_stack.addWidget(none)
        self.pxrd_stack.addWidget(content)
        v.addWidget(self.pxrd_stack, 1)
        self.late = {"pxrd": Late(self, self.grp_pxrd_res, self._fill_pxrd)}
        b = STYLE.copy_button()
        b.clicked.connect(lambda: copy_rich(*self.pxrd_caption()))
        STYLE.card_actions(self.grp_pxrd_res, b)
        self.lv.addWidget(self.grp_pxrd_res)

    def pxrd(self, e):
        """Einstellungen des Pulverdiffraktogramms einer Struktur (im Eintrag, mit Vorgaben ergänzt)."""
        px = e.setdefault("pxrd", {})
        for k_, v_ in PXRD_DEFAULT.items():
            px.setdefault(k_, v_)
        return px

    def sync_pxrd_widgets(self):
        e = self.entry()
        px = self.pxrd(e) if e is not None else dict(PXRD_DEFAULT)
        ws = (self.cmb_pxrd_anode, self.cb_pxrd_ka2, self.sp_pxrd_fwhm, self.sp_pxrd_eta, self.cb_pxrd_auto,
              self.sp_pxrd_lo, self.sp_pxrd_hi, self.sp_pxrd_zero, self.cmb_pxrd_stack, self.cb_pxrd_ticks,
              self.cb_pxrd_si)
        for w_ in ws:
            w_.blockSignals(True)
        try:
            self.lbl_pxrd.setText(Path(px["file"]).name if px.get("file") else "–")
            self.cmb_pxrd_anode.setCurrentIndex(max(0, self.cmb_pxrd_anode.findData(px["anode"])))
            self.cb_pxrd_ka2.setChecked(bool(px["ka2"]))
            self.sp_pxrd_fwhm.setValue(float(px["fwhm"]))
            self.sp_pxrd_eta.setValue(float(px["eta"]))
            lo, hi = self.pxrd_range(e) if e is not None else PXRD_RANGE
            self.cb_pxrd_auto.setChecked(bool(px["auto"]))
            self.sp_pxrd_lo.setValue(lo)
            self.sp_pxrd_hi.setValue(hi)
            self.sp_pxrd_lo.setEnabled(not px["auto"])
            self.sp_pxrd_hi.setEnabled(not px["auto"])
            self.sp_pxrd_zero.setValue(float(px["zero"]))
            self.cmb_pxrd_stack.setCurrentIndex(0 if px["stack"] else 1)
            self.cb_pxrd_ticks.setChecked(bool(px["ticks"]))
            self.cb_pxrd_si.setChecked(bool(px["si"]))
            for btn, key in ((self.btn_pxrd_meas, "c_meas"), (self.btn_pxrd_calc, "c_calc")):
                btn.setProperty("color", px[key])
                btn.setStyleSheet(STYLE.swatch_css(px[key]))
        finally:
            for w_ in ws:
                w_.blockSignals(False)

    def pxrd_changed(self, *_):
        e = self.entry()
        if e is None or self._loading:
            return
        px = self.pxrd(e)
        auto = self.cb_pxrd_auto.isChecked()
        lo, hi = self.sp_pxrd_lo.value(), self.sp_pxrd_hi.value()
        if hi <= lo:                                       # min < max: das andere Feld weicht aus
            hi = lo + 1.0
        px.update(anode=self.cmb_pxrd_anode.currentData(), ka2=self.cb_pxrd_ka2.isChecked(),
                  fwhm=self.sp_pxrd_fwhm.value(), eta=self.sp_pxrd_eta.value(), auto=auto, zero=self.sp_pxrd_zero.value(),
                  stack=bool(self.cmb_pxrd_stack.currentData()), ticks=self.cb_pxrd_ticks.isChecked(),
                  si=self.cb_pxrd_si.isChecked())
        if not auto:
            px.update(lo=lo, hi=hi)
        self.show_pxrd()
        self.main.push_undo()

    def choose_pxrd(self):
        if self.entry() is None or not self.main.ensure_project():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("pxrd_file"), self.main.settings.value("last_dir", ""),
                                           f"{T('pxrd_flt')};;{T('flt_all')}")
        if p:
            self.set_pxrd_file(p)

    def set_pxrd_file(self, p):
        """Gemessenes Diffraktogramm (Kopie ins Projekt) zur gewählten Struktur oder entfernen; unlesbar: Meldung."""
        e = self.entry()
        if e is None:
            return
        px = self.pxrd(e)
        if p:
            from elucida.core import pxrd as PX
            from elucida.formats.xrdml import read_powder
            try:
                d = read_powder(p)
            except Exception as ex:
                return self.main.error(str(ex) if Path(p).name in str(ex) else f"{Path(p).name}: {ex}")
            if not (0 < float(np.min(d["x"])) and float(np.max(d["x"])) < 180):
                return self.main.error(f"{Path(p).name}: {T('pxrd_not_2theta')}")
            p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
            if not px.get("file"):
                px["si"] = True                            # erste Messung: auch in die SI
        old = px.get("file")

        def put():
            px["file"] = p
            if p and d.get("anode") in PX.ANODES:          # die Datei nennt ihre Röhre (XRDML)
                px["anode"] = d["anode"]
            self.sync_pxrd_widgets()
            self.show_pxrd()
            self.main.push_undo()
        return put() if p or not old else RM.remove(self, [old], put, Path(old).name)

    def pxrd_measured(self, e):
        """-> dict(x, y) aufsteigend in 2θ oder None."""
        p = self.pxrd(e).get("file")
        if not p or not Path(p).exists():
            return None
        from elucida.formats.xrdml import read_powder

        def read():
            try:
                d = read_powder(p)
            except Exception as ex:
                return str(ex)
            o = np.argsort(d["x"])
            return {"x": d["x"][o], "y": d["y"][o]}
        r = self.cache(("pxrd_meas", p), read)
        return r if isinstance(r, dict) else None

    def pxrd_range(self, e):
        px = self.pxrd(e)
        if not px["auto"]:
            return float(px["lo"]), float(px["hi"])
        m = self.pxrd_measured(e)
        if m is not None:
            return float(m["x"].min()), float(m["x"].max())
        return PXRD_RANGE

    def pxrd_calc(self, e):
        """Reflexliste der Struktur bis zum Ende des Bereichs (zwischengespeichert je Struktur, Anode, Bereich)."""
        from elucida.core import pxrd as PX
        S = self.structure(e)
        if S is None:
            return None
        px = self.pxrd(e)
        lam = PX.ANODES[px["anode"]][0]
        hi = self.pxrd_range(e)[1] + abs(float(px["zero"])) + 1.0
        key = ("pxrd", e["file"], e["block"], px["anode"], round(hi, 2))

        def calc():
            try:
                return PX.reflections(S, lam, min(hi, 170.0))
            except ValueError as ex:
                return T("pxrd_no_f0", el=str(ex))
        return self.cache(key, calc)

    def pxrd_spec(self, e):
        """-> (cfg, Kurven, Striche, Reflexe, Zusatz) für die Abbildung oder None (Grund in self._pxrd_err)."""
        from elucida.core import pxrd as PX
        self._pxrd_err = ""
        refl = self.pxrd_calc(e)
        if not isinstance(refl, list):
            self._pxrd_err = refl or ""
            return None
        px = self.pxrd(e)
        lam1, lam2 = PX.ANODES[px["anode"]]
        lo, hi = self.pxrd_range(e)
        x = np.arange(lo, hi + PXRD_STEP / 2, PXRD_STEP)
        y, lines = PX.pattern(refl, x, lam1, lam2 if px["ka2"] else None, float(px["fwhm"]), float(px["eta"]),
                              float(px["zero"]))
        m = self.pxrd_measured(e)
        cfg = self.base_cfg()
        cfg.update(xlabel="2θ [°]", ylabel="intensity [arb. u.]", y_axis="no_numbers", legend=bool(m is not None),
                   legend_beside=True, xlim=[lo, hi])
        curves, sticks = [], []
        lw = cfg["line_width"] * 1.1
        top = 1.0
        if m is not None:
            sel = (m["x"] >= lo) & (m["x"] <= hi)
            ym = m["y"] - (np.nanmin(m["y"][sel]) if sel.any() else np.nanmin(m["y"]))
            mx = np.nanmax(ym[sel]) if sel.any() else np.nanmax(ym)
            ym = ym / (mx or 1.0)
            off = 1.12 if px["stack"] else 0.0
            curves.append({"x": m["x"], "y": ym + off, "color": px["c_meas"], "label": "measured", "ls": "-",
                           "lw": lw})
            top = off + 1.0
        curves.append({"x": x, "y": y, "color": px["c_calc"], "label": "calculated", "ls": "-", "lw": lw})
        bottom = 0.0
        if px["ticks"]:
            t1 = np.array([p for p, _, k1 in lines if k1 and lo <= p <= hi])
            sticks.append({"x": t1, "h": np.full(len(t1), 0.06), "base": -0.09, "color": px["c_calc"]})
            bottom = -0.09
        cfg["ylim"] = [bottom - 0.03, top + 0.05]
        return cfg, curves, sticks, refl, dict(lines=lines, lo=lo, hi=hi, measured=m is not None)

    def build_pxrd(self, fig, e):
        spec = self.pxrd_spec(e)
        if spec is None:
            return None
        cfg, curves, sticks, _, _ = spec
        core.setup_fonts(TABS.plt, cfg)
        F = TABS.X.SimpleFigure(TABS.plt, cfg, curves, [], {}, fig=fig, sticks=sticks)
        TABS.own_texts(self, F, fig)                       # eigene feste Texte (Karte „Beschriftungen im Bild“)
        return F

    def show_pxrd(self):
        """Seite „PXRD“ und linke Karten auf den Stand bringen (nach jedem Zeichnen); die Seite selbst entsteht beim Zeigen
        (`_fill_pxrd`)."""
        if getattr(self, "pxrd_host", None) is None:
            return
        self.sync_pxrd_widgets()
        e = self.entry()
        refl = self.pxrd_calc(e) if e is not None and self.structure(e) is not None else None
        ok = isinstance(refl, list)
        self.pxrd_stack.setCurrentIndex(1 if ok else 0)
        self.pxrd_texts.box.setVisible(ok)                 # nur mit Diffraktogramm
        late = self.late["pxrd"]
        late.drop()
        if not ok:
            self.pxrd_texts.fill(None)
            self.pxrd_fig.clear()
            self.lbl_pxrd_note.setText(refl or "")
            self.lbl_pxrd_note.setStyleSheet(HINT_CSS)
            self.txt_pxrd_cap.setText("")
            return
        S = self.structure(e)
        from elucida.core import pxrd as PX
        tk = PX.temperature(S.block)
        notes = [T("pxrd_hint", t=f"{tk:.0f} K" if tk is not None else "?")]
        p = self.pxrd(e).get("file")
        if p and self.pxrd_measured(e) is None:
            notes.append(T("pxrd_meas_bad", e=self.main.extra_cache.get(("pxrd_meas", p)) or ""))
        miss = PX.no_u(S)
        if miss:
            notes.insert(0, T("fixx_pxrd_no_u", n=len(miss), atoms=", ".join(miss[:8]) + (" …" if len(miss) > 8 else "")))
        self.lbl_pxrd_note.setText("\n".join(notes))
        self.lbl_pxrd_note.setStyleSheet(STYLE.WARN_CSS if miss else HINT_CSS)
        late.due()

    def _fill_pxrd(self):
        e = self.entry()
        if e is None or self.structure(e) is None:
            return
        self.pxrd_host.set_figure_size(*self.base_cfg()["figsize_in"])
        self.pxrd_texts.fill(self.build_pxrd(self.pxrd_fig, e))
        self.pxrd_canvas.draw_idle()
        lo, hi = self.pxrd_range(e)
        n_ = sum(1 for r in self.pxrd_calc(e) or [] if lo <= r["tth"] <= hi)
        self.lbl_pxrd_res.setText(T("pxrd_res_note", n=n_, src=_f0_citation()), plain=True)
        self.txt_pxrd_cap.setText("<b>Figure Sn</b>: " + self.pxrd_caption(e)[1])

    def pxrd_caption(self, e=None):
        """Unterschrift des Pulverdiffraktogramms -> (Klartext, HTML): gemessen/berechnet, Strahlung, Temperatur der
        Strukturbestimmung, Profil, Nullpunkt; kein Gerät (steht im Kapiteltext der Gesamt-SI)."""
        import html as _html
        from elucida.core import pxrd as PX
        e = e or self.entry()
        S = self.structure(e) if e else None
        if S is None:
            return "", ""
        px = self.pxrd(e)
        name = e.get("name") or e["block"]
        lam1, lam2 = PX.ANODES[px["anode"]]
        tk = PX.temperature(S.block)
        rad = (f"{px['anode']} Kα1/Kα2, λ = {lam1:g}/{lam2:g} Å" if px["ka2"] else f"{px['anode']} Kα1, λ = {lam1:g} Å")
        rad_h = (f"{px['anode']} K<i>α</i><sub>1</sub>/K<i>α</i><sub>2</sub>, <i>λ</i> = {lam1:g}/{lam2:g} Å" if px["ka2"]
                 else f"{px['anode']} K<i>α</i><sub>1</sub>, <i>λ</i> = {lam1:g} Å")
        meas = self.pxrd_measured(e) is not None
        calc = (f"calculated{' (bottom)' if meas and px['stack'] else ''} from the single-crystal structure"
                f"{f' determined at {tk:.0f} K' if tk is not None else ''} "
                f"({{rad}}; pseudo-Voigt profile, FWHM {px['fwhm']:.2f}° 2θ, η = {px['eta']:.2f})")
        if meas:
            head = ("Powder X-ray diffraction pattern of {n}: measured" + (" (top)" if px["stack"] else "")
                    + " and " + calc)
        else:
            head = "Powder X-ray diffraction pattern of {n} " + calc
        tail = "."
        if meas:
            head += "; measured intensities minus their minimum, both patterns scaled to a maximum of 1"
        if abs(float(px["zero"])) > 1e-9:
            tail = f"; calculated pattern shifted by {float(px['zero']):+.3f}° in 2θ (zero point)."
        if px["ticks"]:
            tail += " Ticks: calculated Kα1 reflection positions."
        plain = minus(head.format(n=name, rad=rad) + tail)
        htm = (head.format(n="<b>" + _html.escape(name) + "</b>", rad=rad_h).replace("2θ", "2<i>θ</i>")
               .replace("η =", "<i>η</i> =") + _html.escape(minus(tail)).replace("2θ", "2<i>θ</i>"))
        return plain, htm

    def pxrd_methods(self, e):
        """Methodensatz (englisch, ohne Programm) mit der Quelle der Formfaktoren."""
        px = self.pxrd(e)
        from elucida.core import pxrd as PX
        lam1, lam2 = PX.ANODES[px["anode"]]
        return ("Powder patterns were calculated from the single-crystal structure: reflection positions from the unit "
                "cell, intensities I = |F|²·Lp summed over all reflections hkl, with F from the atomic positions, "
                "occupancies and isotropic or anisotropic displacement parameters of all atoms in the unit cell "
                "(symmetry operations of the CIF) and atomic scattering factors in the Cromer–Mann form "
                f"({_f0_citation()}; anomalous dispersion neglected); Lp = (1 + cos²2θ)/(sin²θ cos θ). Profile: "
                f"pseudo-Voigt, FWHM {px['fwhm']:.2f}° 2θ, η = {px['eta']:.2f}; "
                + (f"{px['anode']} Kα1/Kα2 ({lam1:g}/{lam2:g} Å, intensity ratio {PX.KA2_RATIO:g})" if px["ka2"]
                   else f"{px['anode']} Kα1 ({lam1:g} Å)")
                + " (wavelengths from International Tables for Crystallography, Vol. C). The calculated pattern is "
                "scaled to its strongest maximum; no refinement."
                + (" From the measured intensities, the minimum in the range shown was subtracted, and they were scaled to a maximum of 1."
                   if self.pxrd_measured(e) is not None else "") + self.pxrd_no_u_note(e))

    def pxrd_no_u_note(self, e):
        """Satz für Atome ohne Auslenkungsparameter in der CIF (gerechnet ohne Temperaturfaktor, nichts angenommen)."""
        from elucida.core import pxrd as PX
        S = self.structure(e)
        miss = PX.no_u(S) if S is not None else []
        if not miss:
            return ""
        return (f" The CIF contains no displacement parameters for {_label_list(miss)}; "
                + ("this atom was" if len(miss) == 1 else "these atoms were")
                + " included without a temperature factor (U = 0), so calculated intensities at high angles are "
                "overestimated.")

    def pxrd_si_blocks(self, e, out_dir):
        """SI (Haken „In die SI“): Methodentext (steht am Anfang des Kapitels), Abbildung, Unterschrift."""
        import html as _html
        from elucida.si import flow as FLOW
        if not self.pxrd(e).get("si") or self.structure(e) is None:
            return []
        fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        FigureCanvasAgg(fig)
        F = self.build_pxrd(fig, e)
        if F is None:
            return []
        out = []
        if out_dir is not None:
            fname = e.get("name") or e["block"]
            out.append(TABS.si_image(F, Path(out_dir) / f"{core.safe_name(fname)}_pxrd.svg"))
        out += [("figcap", self.pxrd_caption(e)[1]), ("gap",)]
        text = re.sub(r"\b(?:hkl|Lp|[IFU])\b(?!\.)|[θη]", r"<i>\g<0></i>", _html.escape(self.pxrd_methods(e), quote=False))
        return FLOW.tag([("char", "<b>Powder X-ray diffraction.</b> " + text)], role="methods") + FLOW.tag(out, topic=FLOW.POWDER)

    def pxrd_export(self, e, stem):
        """Export (Haken „In die SI“): Abbildung in den Formaten des Tabs und eine CSV mit Rechnung und Reflexliste."""
        if not self.pxrd(e).get("si") or self.structure(e) is None:
            return []
        fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        FigureCanvasAgg(fig)
        spec = self.pxrd_spec(e)
        F = self.build_pxrd(fig, e)
        if F is None or spec is None:
            return []
        F.cfg["output"] = str(PRJ.with_ext(stem, "." + F.cfg["_main_fmt"]))
        F.cfg["_base_dir"] = stem.parent
        F.export()
        files = [PRJ.with_ext(stem, "." + x) for x in [F.cfg["_main_fmt"]] + F.cfg["extra_formats"]]
        x_ = F.curves[-1]["x"]
        y_ = F.curves[-1]["y"]
        from elucida.core import tables as TBL         # BOM, Kopf „Name [Einheit]“ mit Å und ° (Entscheidung 170)
        imax = max((r["I"] for r in spec[3]), default=1.0) or 1.0
        p = TBL.write_csv(stem.with_name(stem.name + "_reflections.csv"),
                          ["h", "k", "l", "d [Å]", "2θ [°]", "multiplicity", "|F|^2", "I rel [%]"],
                          [[*r["hkl"], r["d"], r["tth"], r["m"], r["F2"], 100 * r["I"] / imax] for r in spec[3]])
        q = TBL.write_csv(stem.with_name(stem.name + "_calculated.csv"), ["2θ [°]", "I calc (max = 1)"],
                          [[a, b] for a, b in zip(x_, y_)])
        return files + [p, q]

    def caption(self, e=None):
        """Bildunterschrift im Stil der SI (ohne „Figure Sx:“) -> (Klartext, HTML). Folgt der Abbildung: Fehlordnung
        mit Besetzung, Ausgeblendetes, Drahtmodell; bis CAPTION_MAX ausgewählte Werte stehen in der Unterschrift,
        mehr kommen in eigene Tabellen (param_tables)."""
        import html as _html
        e = e or self.entry()
        mol = self.molecule(e) if e else None
        if mol is None:
            return "", ""
        st, o = self.st, self.opts(e)
        name = e.get("name") or e["block"]
        esc = _html.escape
        shown = set(XrayFigure._visible.__get__(_Vis(mol, o))())
        omit, solv, ions = [], [], []
        hid = set(o["hidden_frags"])
        for fi, fr in enumerate(mol.fragments):
            if not (fi in hid or fr["kind"] in set(o["hide_kinds"])) or fi == 0:
                continue
            lab = fr.get("name") or to_plain(formula_markup(fr["formula"]))
            if fr["kind"] == "solvent":
                solv.append(lab)
            elif fr["kind"] == "ion":
                ions.append(lab)
            elif fr["kind"] == "molecule":
                omit.append("the second independent molecule")
            else:
                omit.append("further fragments")
        heavy_hidden = [a for a in mol.atoms if a["key"] in set(o["hidden_atoms"]) and a["el"] not in ("H", "D")
                        and a.get("frag") not in hid]
        if not st["show_h"]:
            omit.insert(0, "hydrogen atoms")
        elif any(a["el"] in ("H", "D") and a["key"] in set(o["hidden_atoms"]) for a in mol.atoms):
            omit.insert(0, "selected hydrogen atoms")
        if heavy_hidden:
            omit.append("selected atoms")
        if solv:
            omit.append("co-crystallised " + join_en(sorted(set(solv))) if len(set(solv)) <= 2
                        else "co-crystallised solvent molecules")
        if ions:
            u = sorted(set(ions))
            omit.append(("the counterion " if len(u) == 1 else "the counterions ") + join_en(u))
        wire = [k for k in range(len(mol.atoms)) if mol.atoms[k]["key"] in o["wire"] and k in shown]
        occ = disorder_occupancy(mol.S)
        head = f"X-ray solid state structure of {name}"
        head_h = f"X-ray solid state structure of <b>{esc(name)}</b>"
        if occ and st["disorder"] in ("main", "minor"):
            extra = f" ({occ} occupancy; {'major' if st['disorder'] == 'main' else 'minor'} part shown)"
            head, head_h = head + extra, head_h + esc(extra)
        elif occ:
            head, head_h = head + f" ({occ} occupancy)", head_h + esc(f" ({occ} occupancy)")
        tail = f". Thermal ellipsoids are shown with {int(st['prob'])}% probability."
        clauses = []
        if omit:
            clauses.append(join_en(omit) + (" are" if len(omit) > 1 or omit[0].endswith("s") else " is") + " omitted")
        if wire:
            wn = e.get("wire_name") or "selected substituents"
            extra = " without hydrogen atoms" if st["show_h"] and not st.get("wire_h") else ""
            clauses.append(f"{wn} {'are' if wn.endswith('s') else 'is'} shown as wireframe{extra}")
        if clauses:
            sent = " and ".join(clauses) + " for clarity."
            tail += " " + sent[0].upper() + sent[1:]
        vals = self.param_values(e, mol)
        if vals and len(vals) <= CAPTION_MAX and not self.calc_on(e):     # mit Rechnung: Werte in der Tabelle
            kinds = [k for k in ("bond", "angle", "torsion") if any(v[0] == k for v in vals)]
            what = {("bond",): "bond lengths in [Å]", ("angle",): "angles in [°]", ("torsion",): "torsion angles in [°]",
                    ("bond", "angle"): "bond lengths and angles in [Å] and [°]",
                    ("bond", "torsion"): "bond lengths and torsion angles in [Å] and [°]",
                    ("angle", "torsion"): "angles and torsion angles in [°]",
                    ("bond", "angle", "torsion"): "bond lengths, angles and torsion angles in [Å] and [°]"}[tuple(kinds)]
            tail += f" Selected {what}: "
            tail_h = esc(minus(tail)) + "; ".join(esc(minus(f"{n}: {v}")) + ("" if cif else "<sup>a</sup>")
                                                  for _, n, v, cif in vals) + "."
            tail += "; ".join(f"{n}: {v}" + ("" if cif else "ᵃ") for _, n, v, cif in vals) + "."
            # wie in Acta Cryst./SI üblich: Symmetriecodes der genannten erzeugten Atome und Herkunft gerechneter Werte
            ops_ = self._sym_ops(e)
            if ops_:
                sym = (" Symmetry code" + ("s" if len(ops_) > 1 else "") + ": "
                       + "; ".join(f"({r}) {op}" for r, op in ops_) + ".")
                tail, tail_h = tail + sym, tail_h + esc(minus(sym))
            if not all(cif for *_, cif in vals):
                note = " Calculated from the atomic coordinates; no s.u. in the CIF."
                tail, tail_h = tail + " ᵃ" + note, tail_h + " <sup>a</sup>" + esc(note)   # wie Tabellen: „a …“
            return minus(head + tail), head_h + tail_h
        # Bild: keine Symmetriecodes (Nutzerwunsch 2.3); Unterschrift nur, wenn genannte Werte erzeugte Atome haben
        return minus(head + tail), head_h + esc(minus(tail))

    def param_values(self, e, mol=None):
        """Ausgewählte Parameter einer Struktur -> [(Art, Name, Wert (CIF-Text, echtes Minus), aus der CIF?)]."""
        mol = mol or self.molecule(e)
        out = []
        for kind in ("bond", "angle", "torsion"):
            for pp in e.get("params") or []:
                m = measure(mol, pp["atoms"]) if mol else None
                if m is not None and m["kind"] == kind:
                    out.append((kind, param_name(mol, cif_order(mol, pp["atoms"])), minus(m["text"]),
                                m["source"] == "cif"))
        return out

    def param_tables(self, e):
        """Eigene Tabellen wie „Table S1: Selected bond lengths for …“, nur bei mehr als CAPTION_MAX Werten:
        [(Titel-Rest, Kopf, Zeilen)], Zellen als Markup; Werte ohne esd mit Fußnote a."""
        mol = self.molecule(e)
        if mol is None:
            return []
        vals = self.param_values(e, mol)
        calc = self.calc_on(e)
        if len(vals) <= CAPTION_MAX and not (calc and vals):
            return []
        name = e.get("name") or e["block"]
        out = []
        for kind, title, qty, unit, n in (("bond", "Selected bond lengths", "Length", "Å", 2),
                                          ("angle", "Selected bond angles", "Angle", "°", 3),
                                          ("torsion", "Selected torsion angles", "Torsion angle", "°", 4)):
            rows = []
            for pp in e.get("params") or []:
                m = measure(mol, pp["atoms"])
                if m is None or m["kind"] != kind:
                    continue
                keys = cif_order(mol, pp["atoms"])
                names = [atom_name(mol.atoms[mol.find_key(k)]) for k in keys]
                rows.append(names + [minus(m["text"]) + ("^{a}" if m["source"] == "calc" else "")]
                            + (self.calc_cells(e, keys, kind, minus(m["text"])) if calc else []))
            if rows:
                head = [f"{qty} / {unit}"]
                if calc:                                # Größe (Herkunft) / Einheit
                    head = [f"{qty} (X-ray) / {unit}", f"{qty} ({self.calc_head(e)}) / {unit}"] + \
                        ([f"Δ / {unit}"] if self.st.get("calc_delta") else [])
                out.append((f"{title} for", name, ["Atom"] * n + head, rows))
        return out

    def _sym_ops(self, e):
        """[(römisch, Operation)] der in den ausgewählten Parametern vorkommenden erzeugten Atome, in Modellreihenfolge."""
        mol = self.molecule(e)
        used = {}
        for pp in (e.get("params") or []) if mol else []:
            for k in pp["atoms"]:
                i = mol.find_key(k)
                if i is not None and mol.atoms[i].get("sym"):
                    used[mol.atoms[i]["sym"]] = mol.atoms[i]["opkey"]
        order = list(mol.ops.values()) if mol else []
        return [(r, used[r]) for r in sorted(used, key=order.index)]

    def sym_note(self, e):
        """'Symmetry codes: i: −x, −y, −z' für die Word-Parametertabellen; '' ohne erzeugte Atome."""
        ops_ = self._sym_ops(e)
        return ("Symmetry codes: " + "; ".join(f"{r}: {op}" for r, op in ops_)) if ops_ else ""

    # -- Auswahl / Maus ---------------------------------------------------------------------
    def hover_atom(self, k):
        if self.F is None or k is None:
            self.main.show_hover("")
            return
        a = self.F.mol.atoms[k]
        self.main.show_hover(f"{atom_name(a)}  ({a['el']})" + (f"   {a['opkey']}" if a.get("opkey") else ""))

    def atom_clicked(self, k):
        self.toggle_atom(k)

    def take_param(self):
        e = self.entry()
        if e is None or self._meas is None:
            return
        keys = list(self.sel)
        if not any(p["atoms"] in (keys, keys[::-1]) for p in e["params"]):
            e["params"].append({"atoms": keys})
        self.sel = []
        self.update_measure()
        self.fill_params()
        self.render()

    def view_changed(self, R):
        e = self.entry()
        if e is not None and self.pack(e)["on"]:            # Packung: eigene Ansicht, Blickrichtung „frei“
            pk = self.pack(e)
            if self.F is not None and getattr(self.F, "_auto_zoom", None) is not None:   # Vorgabe-Ansicht festhalten
                pk.update(zoom=round(float(self.F.zoom), 4), pan=[round(float(v), 3) for v in self.F.pan])
            pk.update(view=[round(float(v), 6) for v in np.asarray(R).ravel()], axis="")
            keep_scale(pk, self.F)
            self.sync_pack_widgets()
            self.render()
            return
        if e is not None:
            remember_view(self, e)
            e["view"] = [round(float(v), 6) for v in np.asarray(R).ravel()]
            keep_scale(e, self.F)
            self.render()                          # nicht verschobene Labels werden neu platziert

    def pan_changed(self, pan):
        e = self.entry()
        if e is not None and self.pack(e)["on"]:
            self.pack(e)["pan"] = [round(float(pan[0]), 3), round(float(pan[1]), 3)]
            self.render()
            return
        if e is not None:
            remember_view(self, e)
            e["pan"] = [round(float(pan[0]), 3), round(float(pan[1]), 3)]
            self.render()

    def zoom_changed(self, z):
        e = self.entry()
        if e is not None and self.pack(e)["on"]:
            self.pack(e)["zoom"] = round(float(z), 4)
            self.timer.later()
            return
        if e is not None:
            remember_view(self, e, "zoom")
            e["zoom"] = round(float(z), 4)
            self.timer.later()

    def labels_moved(self, layout):
        """Nur tatsächlich verschobene Labels speichern; die übrigen bleiben automatisch platziert."""
        e = self.entry()
        if e is None or self.F is None:
            return
        lay = self.layout()
        for key, pos in layout.items():
            if key in lay or pos != self.F.auto_pos.get(key):
                lay[key] = pos
        self.main.push_undo()

    def reset_view(self):
        e = self.entry()
        if e is not None:
            remember_view(self, e)
            e.update(view=None, zoom=1.0, pan=[0.0, 0.0], layout={})
            e.pop("ext", None)
            self.render()

    def reset_display(self):
        """Darstellung auf Standard: Stil, Ellipsoide, Bindungsdicke, Labels, Farben …; für die gewählte Struktur auch
        Ansicht, Labels je Atom und Drahtmodell. CIFs, Namen, Referenzen, ausgewählte Parameter, Exportgröße und
        RESET_KEEP (Fehlordnung, ausgeblendete Atome/Fragmente, Spalten der Rechnung) bleiben."""
        reset_display(self, ("entries", "current", "size", "w_cm", "h_cm", "fmt", "layout") + self.RESET_KEEP,
                      dict(label_on={}, wire=[]))

    reset_defaults = reset_display

    def reset_layout(self):
        e = self.entry()
        if e is not None:
            e["layout"] = {}
        self.render()

    def layout(self):
        e = self.entry()
        if e is None:
            return {}
        return e.setdefault("layout", {}).setdefault(self.size_key(), {})

    # -- Abbildung ------------------------------------------------------------------------
    def opts(self, e):
        st = self.st
        return dict(prob=st["prob"], show_h=st["show_h"], labels=st["labels"], h_labels=st["h_labels"],
                    colors=st.get("colors") or {}, bond_w=st.get("bond_w", 0.08), hidden_frags=e.get("hidden_frags") or [],
                    style=allowed_style(st.get("style", "mercury"), XRAY_STYLES, "mercury"),
                    hidden_atoms=e.get("hidden_atoms") or [],
                    label_on=e.get("label_on") or {}, wire=set(e.get("wire") or []), wire_h=st.get("wire_h", False),
                    label_mode=st.get("label_mode", "all"), label_size=st.get("label_pt", 0.0),
                    label_color=st.get("label_color", "black"), label_colors=st.get("label_colors") or {},
                    rod_scale=st.get("bond_w", 0.12) / self.DEFAULT_STATE["bond_w"], bg=st.get("bg", "white"),
                    hide_kinds=[k for k, on in (("solvent", st.get("hide_solv")), ("ion", st.get("hide_ions")))
                                if on])

    def build(self, fig, e=None, interactive=True, pack=False):
        e = e or self.entry()
        if e is None:
            return None
        mol = self.molecule(e)
        if mol is None or not mol.atoms:
            return None
        if pack is None:
            pack = self.pack(e)["on"]
        if pack:
            return self.build_pack(fig, e, mol, interactive)
        cfg = self.base_cfg()
        core.setup_fonts(TABS.plt, cfg)
        lay = e.setdefault("layout", {}).setdefault(self.size_key(), {})
        sel = [mol.find_key(k) for k in self.sel] if interactive else []
        o = self.opts(e)
        self.homa.reserve(o, e, mol)
        F = XrayFigure(cfg, mol, self.view_of(e, mol), o, lay, fig,
                       selection=[k for k in sel if k is not None], zoom=e.get("zoom", 1.0),
                       pan=e.get("pan") or (0.0, 0.0), ext=e.get("ext"))
        self.homa.annotate(F, e)                           # HOMA in der Ringmitte (wahlweise)
        return F

    def render(self, push=True):
        self.notes_begin()
        try:
            if self.dragger:
                self.dragger.disconnect()
                self.dragger = None
            cfg = self.base_cfg()
            follow_entries(self)
            self.host.set_figure_size(*cfg["figsize_in"])
            self.F = self.build(self.fig, pack=None)       # None: Molekül oder Packung, wie gewählt
            self.preview_stack.setCurrentIndex(0 if self.F is None else 1)
            if self.F is None:
                self.fig.clear()
            else:
                self.dragger = XrayMouse(self.F, self)
            self.update_info()
            self.update_tables()
            self.fill_calc()                           # Geometrien des DFT-Tabs können sich geändert haben
            try:                                       # Packung: Vorschläge, Seite „Abstände“ (Zugabe, nie störend)
                self.show_pack()
            except Exception:
                import traceback
                self.main.log_signal.emit(traceback.format_exc())
            try:                                       # Pulverdiffraktogramm (Seite „PXRD“), Zugabe wie die Packung
                self.show_pxrd()
            except Exception:
                import traceback
                self.main.log_signal.emit(traceback.format_exc())
            try:                                       # HOMA-Seite (Zugabe, nie störend)
                self.homa.refresh()
            except Exception:
                import traceback
                self.main.log_signal.emit(traceback.format_exc())
            if not self._loading:
                self.fill_atoms()
            self.canvas.draw_idle()
            self.notes_show()
        except Exception as ex:
            import traceback
            self.main.log_signal.emit(traceback.format_exc())
            self.main.statusBar().showMessage(f"{T('err_title')}: {ex}", 8000)
            self.notes_show(error=ex)
        if push:                                       # auch wenn das Bild scheitert: Änderung speichern/rückgängig
            self.main.push_undo()

    def update_info(self):
        e = self.entry()
        mol = self.molecule(e) if e else None
        if mol is None:
            self.lbl_info.setText("")
            return
        S = mol.S
        import html as _html
        sg = to_html(space_group_markup(S.block.get("_space_group_name_h-m_alt", "_symmetry_space_group_name_h-m")))
        sg = re.sub(r"/(?![a-z]+>)", "/\u2060", sg)        # „P2₁/c“ nie am Schrägstrich umbrechen (nicht in </i>)
        bits = [_html.escape(T("xr_info", n=len(S.atoms), m=len(mol.atoms), sg="\x00")).replace("\x00", sg)]
        if mol.ops:
            bits.append(T("xr_sym_info", ops="; ".join(f"{r}: {op}" for op, r in mol.ops.items())))
        if S.parts():
            bits.append(T("xr_parts_info", parts=", ".join(str(p) for p in S.parts())))
        if not S.geom_bond:
            bits.append(T("xr_no_geom"))
        if not S.geom_torsion:
            bits.append(T("xr_no_torsion"))
        if mol.truncated:
            bits.append(T("xr_truncated"))
        npd = [a["label"] for a in S.atoms if a["U"] is not None and np.linalg.eigvalsh(a["U"]).min() <= 0]
        if npd:                                      # werden als Kugel aus U_iso gezeichnet (project)
            bits.append(T("xr_npd", atoms=", ".join(npd)))
        if S.no_symops:
            bits.append(T("xr_no_symops"))
        self.lbl_info.setText("<br>".join(b if i == 0 else _html.escape(b) for i, b in enumerate(bits)))
        self.lbl_info.setStyleSheet(STYLE.WARN_CSS if mol.truncated or npd or S.no_symops else HINT_CSS)

    # -- Tabellen -------------------------------------------------------------------------
    def crystal_table(self):
        """-> (Kopf, Zeilen) als Markup; eine Spalte je Verbindung."""
        cols = []
        for e in self.entries():
            S = self.structure(e)
            if S is not None:
                cols.append((e, crystal_values(S.block, e.get("ref", ""), e.get("ccdc", ""))))
        header = ["Compound"] + [esc_markup(e.get("name") or e["block"]) for e, _ in cols]
        thrs = {v["thr"] for _, v in cols if v["rgt"]}
        rgt_thr = thrs.pop() if len(thrs) == 1 else ""          # verschiedene Schwellen: jede am Wert
        ons = {v["on"] for _, v in cols if v["gof"]}
        rows = []
        for key, lab in CRYSTAL_ROWS:
            if key == "rgt":
                rows.append([rgt_label(rgt_thr)] + [v["rgt"] + (f" [{v['thr']}]" if v["rgt"] and v["thr"] and v["thr"] != rgt_thr
                                                                else "") for _, v in cols])
            elif key == "gof" and ons - {"*F*^{2}"}:              # nicht (überall) auf F² verfeinert: am Wert sagen
                rows.append(["Goodness-of-fit"] + [v["gof"] + (f" (on {v['on']})" if v["gof"] and v["on"] else "") for _, v in cols])
            else:
                rows.append([lab] + [v[key] for _, v in cols])
        return header, rows

    def params_table(self):
        """Zeilen = gewählte Parameter (gleichnamige Atome in einer Zeile), Spalten = Verbindungen."""
        es = [e for e in self.entries() if self.structure(e) is not None]
        rows_by_kind = {"bond": [], "angle": [], "torsion": []}
        cells, calc_used, notes, calc_cells = {}, False, [], {}
        calc_on = [self.calc_on(e) for e in es]
        for ci, e in enumerate(es):
            mol = self.molecule(e)
            used_ops = {}
            base = {}                                    # gleicher Zeilenname in einer Struktur (C1–C2 und C1–C2ⁱ)?
            for p in e.get("params") or []:
                lab_ = param_label(p["atoms"]).split("–")
                base.setdefault(min(tuple(lab_), tuple(lab_[::-1])), []).append(p)
            for p in e.get("params") or []:
                m = measure(mol, p["atoms"])
                if m is None:
                    continue
                label = param_label(p["atoms"])
                lab_ = label.split("–")
                if len(base[min(tuple(lab_), tuple(lab_[::-1]))]) > 1 and "|" in "".join(p["atoms"]):
                    label = param_name(mol, p["atoms"])      # die Variante mit erzeugten Atomen: eigene Zeile
                key = (m["kind"], label)
                if key not in rows_by_kind[m["kind"]]:
                    rev = (m["kind"], "–".join(label.split("–")[::-1]))
                    if rev in rows_by_kind[m["kind"]]:
                        key = rev
                    else:
                        rows_by_kind[m["kind"]].append(key)
                txt = minus(m["text"])
                if m["source"] == "calc":
                    txt += "^{a}"
                    calc_used = True
                syms = []
                for k in p["atoms"]:
                    i = mol.find_key(k)
                    if i is not None and mol.atoms[i].get("sym"):
                        syms.append(mol.atoms[i]["sym"])
                        used_ops[mol.atoms[i]["sym"]] = mol.atoms[i]["opkey"]
                cells[(key, ci)] = txt + ("" if not syms else " (" + ",".join("*" + s + "*" for s in syms) + ")")
                if calc_on[ci]:                          # Rechnung (+ Δ) gleich daneben
                    calc_cells[(key, ci)] = self.calc_cells(e, p["atoms"], m["kind"], minus(m["text"]))
            if used_ops:
                notes.append(f"{e.get('name') or e['block']}: " + "; ".join(f"{r}: {op}" for r, op in used_ops.items()))
        n_calc = 2 if self.st.get("calc_delta") else 1
        header = [""]
        for ci, e in enumerate(es):
            header.append(esc_markup(e.get("name") or e["block"]))
            if calc_on[ci]:
                header += [self.calc_head(e)] + (["Δ"] if n_calc == 2 else [])
        rows = []
        for kind in ("bond", "angle", "torsion"):
            if rows_by_kind[kind]:
                rows.append([KIND_HEAD[kind]] + [""] * (len(header) - 1))
                for key in rows_by_kind[kind]:
                    row = [key[1]]
                    for ci in range(len(es)):
                        row.append(cells.get((key, ci), "–"))
                        if calc_on[ci]:
                            row += calc_cells.get((key, ci), ["–"] * n_calc)
                    rows.append(row)
        if notes and any("(" in c for r in rows for c in r[1:]):
            notes.insert(0, "Symmetry codes:")
        if calc_used:
            notes.append("^{a} " + CALC_NOTE)
        for ci, e in enumerate(es):                      # worauf sich die Rechenwerte beziehen, RMSD
            notes += [(f"{esc_markup(e.get('name') or e['block'])}: " if len(es) > 1 else "") + n_
                      for n_ in self.calc_notes(e)]
        return header, rows, notes

    def crystal_clip(self):
        h, r = self.crystal_table()
        return table_plain(h, r), table_html(h, r)

    def params_clip(self):
        h, r, notes = self.params_table()
        title = "Selected bond lengths [Å], angles and torsion angles [°]"
        return table_plain(h, r) + ("\n" + "\n".join(to_plain(n) for n in notes) if notes else ""), \
            table_html(h, r, title, notes)

    def shown_caption(self):
        """Unterschrift des gezeigten Bilds -> (Klartext, HTML): Packung, wenn sie die Abbildung ist, sonst Molekül."""
        e_ = self.entry()
        return self.pack_caption(e_) if e_ is not None and self.pack(e_)["on"] else self.caption()

    def update_tables(self):
        cap_ = self.shown_caption()[1]
        self.txt_cap.setText("<b>Figure Sn</b>: " + cap_ if self.entries() else "")
        if not self.entries():
            self.txt_tab.setHtml("")
            return
        h, r = self.crystal_table()
        html = table_view_html(h, r, "Crystal data and structure refinement")
        h2, r2, notes = self.params_table()
        self._wide = self._tables_wide()
        p_ = table_view_html(h2, r2, "Selected bond lengths [Å], angles and torsion angles [°]", notes)
        if len(r2) and self._wide:                        # beide Tabellen nebeneinander: die Seite ist breit
            html = ('<table width="99%"><tr><td valign="top" width="50%">' + html + '</td><td width="28"></td>'
                    '<td valign="top">' + p_ + "</td></tr></table>")
        elif len(r2):                                     # schmal (1200 px): untereinander, sonst brechen die Zellen um
            html += '<p style="margin:0"></p>' + p_
        self.txt_tab.setHtml(html)

    def _tables_wide(self):
        """Passen beide Tabellen nebeneinander, ohne dass eine Zelle umbricht? Breite je Spalte = längster Text + 24 px."""
        if not self.st.get("entries"):                   # Tab im Pfad-Arbeitsbereich: Zustand ohne Einträge
            return getattr(self, "_wide", None)
        fm = self.txt_tab.fontMetrics()

        def need(h_, r_):
            cols = list(zip(*([h_] + [list(x) for x in r_]))) if r_ else []
            return sum(max(fm.horizontalAdvance(to_plain(str(x))) for x in c) + 24 for c in cols)
        h, r = self.crystal_table()
        h2, r2, _ = self.params_table()
        return need(h, r) + need(h2, r2) + 28 + 2 * 14 <= self.txt_tab.viewport().width()

    def write_excel(self, path):
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "Crystal data"
        h, r = self.crystal_table()
        self._sheet(ws, h, r, [], "Crystal data and structure refinement")
        ws2 = wb.create_sheet("Selected parameters")
        h2, r2, notes = self.params_table()
        self._sheet(ws2, h2, r2, notes, "Selected bond lengths [Å], angles and torsion angles [°]")
        from elucida.si import excel as XL               # Ergebnistabellen der Reiter (Packung, HOMA) wie angezeigt
        XL.add_table_sheets(wb, [(sh, h_, r_) for _, sh, h_, r_ in TABS.table_sheets(self)])
        wb.save(path)
        return path

    @staticmethod
    def _sheet(ws, header, rows, notes, title):
        """Tabelle im Stil des UV-Vis-Reports (`si/excel.py`): kein Gitter, Titel, Kopfzeile mit Linie, feine Zeilenlinien,
        erste Spalte links, übrige mittig; Fußnoten gedämpft darunter. Tabellen wie überall englisch beschriftet."""
        from elucida.core import tables as TBL
        from elucida.si import excel as XL
        XL._sheet(ws, [2, 38] + [36] * max(len(header) - 1, 0) + [2])
        XL._put(ws, 2, 2, title, XL.F_TITLE, align=XL.LEFT)
        ws.row_dimensions[2].height = 26
        r0 = 4
        for c, v in enumerate(header):
            XL._put(ws, r0, 2 + c, to_rich_xlsx(v), XL.F_BOLD, align=XL.LEFT if c == 0 else XL.CENTER, fill=XL.HEAD_FILL,
                    border=XL.HEAD_LINE)
        ws.row_dimensions[r0].height = XL.ROW_H + 2
        for ri, row in enumerate(rows, r0 + 1):
            for c in range(len(header)):
                v = row[c] if c < len(row) else None
                num = TBL.screen_number(v) if v and c and isinstance(v, str) else None   # reine Zahl: Zahlenzelle
                XL._put(ws, ri, 2 + c, num[0] if num else (to_rich_xlsx(v) if v else None), fmt=num[1] if num else None,
                        align=XL.LEFT if c == 0 else XL.CENTER, border=XL.ROW_LINE)
            ws.row_dimensions[ri].height = XL.ROW_H
        for k, n in enumerate(notes):
            XL._put(ws, r0 + len(rows) + 2 + k, 2, to_rich_xlsx(n), XL.F_MUTED, align=XL.LEFT)

    def save_excel(self):
        if not self.main.ensure_project():
            return
        pdir = Path(self.main.project_dir)
        p = PRJ.export_dir(pdir, PRJ.TABLES) / (PRJ.export_stem(self.main.export_name(), self.STATE_KEY)
                                                + "_tables.xlsx")
        try:
            self.write_excel(p)
        except PermissionError:
            return self.main.error(T("report_locked", p=p))
        if self.main.is_quick():                        # Schnellauswertung: in den gewählten Ordner
            p = (self.main.place_exports([p]) or [p])[0]
        self.main.exported([p.parent])

    # -- Export -----------------------------------------------------------------------------
    def copy_build(self, fig):
        return self.build(fig, interactive=False, pack=None)          # wie die Vorschau: Molekül oder Packung

    def copy_pages(self):                                # Seite „Abstände“ ist eine Tabelle: Hinweis
        e = self.entry()
        return [(self.grp_pxrd_res, lambda tmp: e and self.copy_built(tmp, lambda fig: self.build_pxrd(fig, e)))]

    def export_items(self):
        """[(Eintrag, Namensteil)] der Strukturen: "" bei einer, sonst „_<Name>“, gleiche Namen mit _2, _3 …"""
        es = [e for e in self.entries() if self.structure(e) is not None]
        if len(es) < 2:
            return [(e, "") for e in es]
        out, used = [], set()
        for e in es:
            nm = first = core.safe_name(e.get("name") or e["block"])
            k = 2
            while nm.casefold() in used:
                nm, k = f"{first}_{k}", k + 1
            used.add(nm.casefold())
            out.append((e, "_" + nm))
        return out

    def export_to(self, base: Path):
        """Je Verbindung eine Abbildung (eigene Ansicht), dazu Tabellen als CSV und Excel."""
        base = Path(base).resolve()
        base.parent.mkdir(parents=True, exist_ok=True)
        files = []
        es = [e for e in self.entries() if self.structure(e) is not None]
        for e, nm in self.export_items():
            fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
            FigureCanvasAgg(fig)
            F = self.build(fig, e, interactive=False)
            if F is None:
                continue
            name = base.name + nm
            stem = base.with_name(name)
            F.cfg["output"] = str(PRJ.with_ext(stem, "." + F.cfg["_main_fmt"]))
            files += F.export()
            files += self.pxrd_export(e, base.with_name(name + "_pxrd"))
            pk_ = self.pack(e)                            # Packungsbild, sobald benutzt (die SI wählt pk["si"])
            if pk_.get("on") or pk_.get("used") or pk_.get("si"):
                fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
                FigureCanvasAgg(fig)
                P_ = self.build(fig, e, interactive=False, pack=True)
                if P_ is not None:
                    P_.cfg["output"] = str(PRJ.with_ext(base.with_name(name + "_packing"), "." + P_.cfg["_main_fmt"]))
                    files += P_.export()
        if not files and not es:
            raise RuntimeError(T("tab_empty"))
        cap = base.with_name(base.name + "_captions.txt")
        cap.write_text("\n\n".join(f"{e.get('name') or e['block']}:\n{self.caption(e)[0]}"
                                   + (f"\n\n{e.get('name') or e['block']} (packing):\n{self.pack_caption(e)[0]}"
                                      if any(self.pack(e).get(f) for f in ("on", "used", "si")) else "")
                                   for e in es) + "\n", encoding="utf-8")
        files.append(cap)
        files += self.homa.export_csv(base.with_name(base.name + "_HOMA.csv"),   # immer; der Haken „In die SI“
                                      [(e.get("name") or e["block"], e) for e in es])   # gilt nur für Word

        h, r = self.crystal_table()
        files.append(write_table_csv(base.with_name(base.name + "_crystal_data.csv"), h, r))
        h2, r2, notes = self.params_table()
        files.append(write_table_csv(base.with_name(base.name + "_parameters.csv"), h2, r2 + [[n] for n in notes]))
        try:
            files.append(self.write_excel(base.with_name(base.name + "_tables.xlsx")))
        except PermissionError as ex:                    # Teil fehlt: in der Exportmeldung, nichts als veraltet ansehen
            if getattr(self.main, "_skips", None) is not None:
                self.main.skip_part(ex, base.with_name(base.name + "_tables.xlsx"))
            else:
                self.main.error(T("report_locked", p=base.with_name(base.name + "_tables.xlsx")))
        return files


def _f0_citation():
    from elucida.formats.xray_f0 import CITATION
    return CITATION


# ---------------------------------------------------------------------------- Testdaten (Selbsttest)
def make_test_cif(path, blocks=("xtest_a", "xtest_b")):
    """Künstliche Struktur für den Selbsttest: zentrosymmetrischer C₆-Ring auf dem Inversionszentrum (halber Ring
    in der ASU), Cl fehlgeordnet (PART 1 0.7 / PART 2 0.3), separates Wassermolekül, aniso U, _geom_bond und
    _geom_angle mit esd, keine _geom_torsion. Kein echter Datensatz."""
    cell = (7.0, 8.0, 9.0, 90.0, 100.0, 90.0)
    M = ortho_matrix(*cell)
    Mi = np.linalg.inv(M)
    r, rcl, rh = 1.39, 1.39 + 1.74, 1.39 + 0.95
    ex, ey = np.array([0.6, 0.8, 0.0]), np.array([-0.48, 0.36, 0.8])     # Ringebene (orthonormal)

    def cart(rad, deg):
        a = math.radians(deg)
        return rad * (math.cos(a) * ex + math.sin(a) * ey)
    water = np.array([3.4, 3.9, 2.2])
    atoms = [("C1", "C", cart(r, 0), "Uani", 1, "."), ("C2", "C", cart(r, 60), "Uani", 1, "."),
             ("C3", "C", cart(r, 120), "Uani", 1, "."), ("H3", "H", cart(rh, 120), "Uiso", 1, "."),
             ("Cl1", "Cl", cart(rcl, 0), "Uani", 0.7, "1"), ("Cl1B", "Cl", cart(rcl, 60), "Uani", 0.3, "2"),
             ("O1", "O", water, "Uani", 1, "."), ("H1O", "H", water + [0.96, 0, 0], "Uiso", 1, "."),
             ("H2O", "H", water + [-0.24, 0.93, 0], "Uiso", 1, ".")]
    lines = []
    for bn in blocks:
        lines += [f"data_{bn}", "_chemical_formula_sum 'C6 H4 Cl2 O'", "_chemical_formula_weight 163.00",
                  "_space_group_crystal_system monoclinic", "_space_group_name_H-M_alt 'P 21/c'",
                  "loop_", "  _space_group_symop_operation_xyz", " 'x, y, z'", " '-x, y+1/2, -z+1/2'",
                  " '-x, -y, -z'", " 'x, -y-1/2, z-1/2'",
                  "_cell_length_a 7.0000(3)", "_cell_length_b 8.0000(4)", "_cell_length_c 9.0000(4)",
                  "_cell_angle_alpha 90", "_cell_angle_beta 100.000(2)", "_cell_angle_gamma 90",
                  "_cell_volume 496.33(4)", "_cell_formula_units_Z 2", "_exptl_crystal_density_diffrn 1.091",
                  "_exptl_absorpt_coefficient_mu 0.611", "_exptl_crystal_F_000 164",
                  "_exptl_crystal_size_max 0.30", "_exptl_crystal_size_mid 0.20", "_exptl_crystal_size_min 0.10",
                  "_diffrn_ambient_temperature 100(2)", "_diffrn_radiation_wavelength 0.71073",
                  "_diffrn_reflns_theta_min 2.500", "_diffrn_reflns_theta_max 27.500",
                  "_diffrn_reflns_limit_h_min -9", "_diffrn_reflns_limit_h_max 9", "_diffrn_reflns_limit_k_min -10",
                  "_diffrn_reflns_limit_k_max 10", "_diffrn_reflns_limit_l_min -11", "_diffrn_reflns_limit_l_max 11",
                  "_diffrn_reflns_number 5000", "_reflns_number_total 1100", "_diffrn_reflns_av_R_equivalents 0.0310",
                  "_diffrn_reflns_av_unetI/netI 0.0250", "_refine_ls_structure_factor_coef Fsqd",
                  "_refine_ls_matrix_type full", "_refine_ls_number_reflns 1100", "_refine_ls_number_restraints 3",
                  "_refine_ls_number_parameters 70", "_refine_ls_goodness_of_fit_ref 1.050",
                  "_refine_ls_R_factor_gt 0.0350", "_refine_ls_wR_factor_gt 0.0900", "_refine_ls_R_factor_all 0.0400",
                  "_refine_ls_wR_factor_ref 0.0950", "_refine_diff_density_max 0.42", "_refine_diff_density_min -0.31",
                  "loop_", "  _atom_site_label", "  _atom_site_type_symbol", "  _atom_site_fract_x",
                  "  _atom_site_fract_y", "  _atom_site_fract_z", "  _atom_site_U_iso_or_equiv", "  _atom_site_adp_type",
                  "  _atom_site_occupancy", "  _atom_site_disorder_group"]
        for lab, el, xyz, adp, occ, part in atoms:
            f = Mi @ xyz
            lines.append(f" {lab} {el} {f[0]:.6f} {f[1]:.6f} {f[2]:.6f} 0.0300(5) {adp} {occ} {part}")
        lines += ["loop_", "  _atom_site_aniso_label"] + [f"  _atom_site_aniso_U_{k}" for k in
                                                         ("11", "22", "33", "23", "13", "12")]
        for lab, el, _, adp, _, _ in atoms:
            if adp == "Uani":
                lines.append(f" {lab} 0.0250(5) 0.0300(5) 0.0400(6) 0.0030(4) 0.0050(4) -0.0020(4)")
        lines += ["loop_", "  _geom_bond_atom_site_label_1", "  _geom_bond_atom_site_label_2", "  _geom_bond_distance",
                  "  _geom_bond_site_symmetry_2", "  _geom_bond_publ_flag",
                  " C1 C2 1.390(3) . ?", " C2 C3 1.390(3) . ?", " C3 C1 1.390(3) 3_555 ?", " C1 Cl1 1.740(2) . ?",
                  " C2 Cl1B 1.740(9) . ?", " C3 H3 0.9500 . ?", " O1 H1O 0.96(2) . ?", " O1 H2O 0.96(2) . ?",
                  "loop_", "  _geom_angle_atom_site_label_1", "  _geom_angle_atom_site_label_2",
                  "  _geom_angle_atom_site_label_3", "  _geom_angle", "  _geom_angle_site_symmetry_1",
                  "  _geom_angle_site_symmetry_3", "  _geom_angle_publ_flag",
                  " C2 C1 C3 120.0(2) . 3 ?", " C1 C2 C3 120.0(2) . . ?", ""]
    Path(path).write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return Path(path), {lab: xyz for lab, _, xyz, *_ in atoms}
