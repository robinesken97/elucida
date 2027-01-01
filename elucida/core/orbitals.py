"""elucida/core/orbitals.py - Molekülorbitale als Isoflächen im DFT-Tab, Aussehen wie IboView (G. Knizia).

Daten:   Gaussian-Cube (ORCA `orca_plot`, Gaussian `cubegen`): Gitter liegt vor. Werte ψ in a.u. (Bohr^-3/2).
Isowert: wie IboView als Anteil der Orbitaldichte (Standard 80 %): Gitterpunkte nach ψ² absteigend, aufsummieren
         bis zum Anteil; Schwelle = geometrisches Mittel der beiden Nachbarwerte. Wahlweise absolut (a.u.).
Bild:    Raycasting auf dem Gitter (trilinear), je Pixel bis zu 4 Vorderseiten vor dem vordersten Atom, von hinten
         nach vorn überlagert (IboView: Depth Peeling, 4 Schichten, Rückseiten weggelassen). Licht wie IboView: drei
         Lichter (Mayavi), diffus 0.7·c^0.8, Glanz 0.7·(−0.5·c^16 + 1.2·c^64) mit c = n·L (ohne Blickrichtung);
         Deckkraft = 0.6 · diffuser Anteil / |n_z| (Ränder deckender); Aufhellung nach hinten wie IboView.
         Die Orbitale sind ein Rasterbild über den (vektoriellen) Atomen; wo ein Atom davor liegt, bleibt es frei.
"""
from __future__ import annotations

import contextlib
import functools
import math
import os
import re
import time
from pathlib import Path

import numpy as np

from elucida.core import gpu3d as GPU  # noqa: E402
from elucida.core import pace  # noqa: E402
from elucida.formats.elements import BOHR, ELEMENTS  # noqa: E402,F401
from elucida.formats.orbital_files import (read_cube, parse_molden)  # noqa: E402,F401  (Leser in elucida/formats)

# ---------------------------------------------------------------------------- Aussehen wie IboView
# Zeichenradien (Bohr) und Farben (RasMol „CPKnew“, C = #999999) wie IboView; Kugelradius = 0.4 × Tabelle
IBO_RADII = dict(zip(ELEMENTS, map(float, (
    "0.87 1.6 2.52 2.03 1.58 1.43 1.32 1.29 1.26 1.74 2.91 2.69 2.35 2.11 2.08 2.04 1.97 1.95 3.69 3.33 2.86 2.67 "
    "2.65 2.54 2.61 2.52 2.35 2.2 2.46 2.25 2.38 2.26 2.29 2.25 2.25 2.17 4.27 3.88 3.21 2.96 2.78 2.8 2.5 2.79 2.52 "
    "2.53 2.62 2.65 2.76 2.64 2.66 2.62 2.61 2.39 4.86 4.3 3.67 3.48 3.44 3.43 3.4 3.36 3.35 3.28 3.27 3.23 3.2 3.16 "
    "3.14 3.09 3.16 3.04 2.86 2.88 2.59 2.59 2.59 2.58 2.38 2.53 2.87 2.76 2.86 2.83 2.92 2.68").split())))
IBO_COLORS = {"H": "#FFFFFF", "He": "#FFC0CB", "Li": "#B22121", "B": "#00FF00", "C": "#999999", "N": "#87CEE6",
              "O": "#FF0000", "F": "#DAA520", "Na": "#0000FF", "Mg": "#228B22", "Al": "#696969", "Si": "#DAA520",
              "P": "#FFAA00", "S": "#FFFF00", "Cl": "#00FF00", "Ca": "#696969", "Ti": "#696969", "Cr": "#696969",
              "Mn": "#696969", "Fe": "#FFAA00", "Ni": "#802828", "Cu": "#802828", "Zn": "#802828", "Br": "#802828",
              "Ag": "#696969", "I": "#A020F0", "Ba": "#FFAA00", "Au": "#DAA520"}
IBO_OTHER = "#FF1493"
IBO_BALL = 0.4                                  # Kugelradius = 0.4 × Zeichenradius
IBO_ROD_R = 0.35 * 0.4 / 0.5                    # Stabradius am Atom (Bohr)
IBO_TAPER = 0.72                                # Stab zur Bindungsmitte auf 72 % verjüngt
IBO_BOND_OFFS = 0.3 * IBO_BALL                  # Stab beginnt 0.12 × Zeichenradius vom Atommittelpunkt
IBO_FULL_BOND = 0.2                             # Bindungsordnung so nah an einer ganzen Zahl -> ganz; darunter keine Bindung
IBO_LABEL_EM = 0.8                              # Elementsymbol: Schriftgröße 0.8 Bohr (m_LabelSize 80)
IBO_LABEL_DARK = 0.2                            # … in der Atomfarbe, 20 % dunkler (m_LabelBrightness −0.2)
IBO_LABEL_EDGE = 0.035                          # … mit dünnem schwarzem Rand (Strichbreite × Schriftgröße)
IBO_LABEL_FONTS = ["Liberation Sans", "Arial", "Helvetica", "DejaVu Sans"]   # IboView: Liberation Sans
# drei Lichter (Ansicht: x rechts, y oben, z zum Betrachter) mit Gewicht
IBO_LIGHTS = ((np.array([0.5, 0.5, 0.70710678]), 1.0), (np.array([-0.4330127, -0.25, 0.8660254]), 0.6),
              (np.array([0.4330127, -0.25, 0.8660254]), 0.5))
IBO_REG = {"atom": (0.8, 0.7, 0.4, -0.5), "orbital": (0.8, 0.7, 0.7, -0.5)}   # Exponent, diffus, Glanz, Glanz-Vorfaktor
IBO_FADE = (1.0 * BOHR, 22.0 * BOHR)            # Aufhellung ab 1 Bohr hinter der Mitte, voll weiß nach weiteren 22 Bohr
ISO_FRACTION = 80.0                             # % der Orbitaldichte innerhalb der Fläche
ISO_ABS = 0.01                                  # fester Isowert (a.u.), Vorgabe wie IboView „Compute Surface“
ORB_ALPHA = 0.6
MOLDEN_SPACING = 0.1                            # Å, Gitter für MOs aus Molden (IboView: 12 Punkte/Å)
MAX_LAYERS = 4


_COV_IBO = {"H": 0.31, "B": 0.84, "C": 0.76, "N": 0.71, "O": 0.66, "F": 0.57, "Si": 1.11, "P": 1.07, "S": 1.05,
            "Cl": 1.02, "Br": 1.2, "I": 1.39}


@functools.lru_cache(maxsize=8)
def _ibo_atoms(els):
    """Kovalente Radien und Gewicht (B–O/P/S bevorzugt) je Atom für `ibo_tan_u`."""
    z = np.array([ELEMENTS.index(e) + 1 if e in ELEMENTS else 0 for e in els])
    return np.array([_COV_IBO.get(e, 1.2) for e in els]), np.where((z >= 5) & (z <= 8) | (z >= 15) & (z <= 16), 1.5, 1.0)


def ibo_tan_u(X, els, i, j):
    """Richtung, in der IboView die Stäbe einer Mehrfachbindung nebeneinander legt: senkrecht zur Bindung in der Ebene
    mit dem nächsten nicht kollinearen Atom (Abstand relativ zu den kovalenten Radien, B–O/P/S bevorzugt)."""
    i, j = min(i, j), max(i, j)
    X = np.asarray(X, float)
    v = X[j] - X[i]
    v = v / (np.linalg.norm(v) or 1.0)
    o0 = np.cross(v, [1.0, 0.0, 0.0])
    if o0 @ o0 < 1e-1:
        o0 = np.cross(v, [0.0, 1.0, 0.0])
    o0 /= np.linalg.norm(o0)
    tu = -np.cross(v, o0)
    cov, pi = _ibo_atoms(tuple(els))
    di, dj = np.sum((X[i] - X) ** 2, axis=1), np.sum((X[j] - X) ** 2, axis=1)
    near = np.minimum(di / (0.5 * (cov[i] + cov) * pi) ** 2, dj / (0.5 * (cov[j] + cov) * pi) ** 2)
    cos_thr = math.cos(math.radians(10.0))
    for k in np.argsort(near, kind="stable"):
        if di[k] < 1e-6 or dj[k] < 1e-6:
            continue
        w = X[k] - X[i]
        w = w / np.linalg.norm(w)
        if abs(v @ w) > cos_thr:
            continue
        tv = np.cross(v, w)
        tv /= np.linalg.norm(tv)
        return np.cross(tv, v)
    return tu


def ibo_radius(el):
    """Kugelradius (Å) wie IboView."""
    return IBO_BALL * IBO_RADII.get(el, 1.5) * BOHR


def ibo_color(el):
    return IBO_COLORS.get(el, IBO_OTHER)


def ibo_light(n, kind="atom"):
    """Helligkeit je Normale (…×3, Ansicht) -> (diffus D, Glanz S): Farbe = Grundfarbe·D + S (weiß), wie IboView."""
    e, kd, ks, k3 = IBO_REG[kind]
    D = np.zeros(n.shape[:-1])
    S = np.zeros(n.shape[:-1])
    for L, w in IBO_LIGHTS:
        c = np.clip(n @ L, 0.0, 1.0)
        D += w * kd * c ** e
        S += w * ks * (k3 * c ** 16 + 1.2 * c ** 64)
    return D, S


IBO_SPHERE_LEVELS = 64                          # Kugel: Höhenlinien der fertigen Helligkeit (Vektor)
IBO_ROD_STRIPS = 24                             # Stab: Längsstreifen über die Breite (exakte Farbe je Streifen)
_SPHERE_IBO = {}


def ibo_shade_rgb(base, n, kind="atom"):
    """Fertige Farbe wie IboView (ohne Aufhellung): clip(Grundfarbe · D + S)."""
    D, S = ibo_light(n, kind)
    return np.clip(np.asarray(base, float)[None, :] * D[..., None] + S[..., None], 0, 1)


def _simplify_codes(paths, tol):
    """Pfade [(Punkte, Codes)] mit mehreren Teilpfaden (MOVETO … CLOSEPOLY) je Teilpfad nach Douglas-Peucker vereinfachen."""
    from elucida.tabs.xray import simplify_polylines
    parts = [np.split(P, np.nonzero(C == 1)[0][1:]) for P, C in paths]
    short = iter(simplify_polylines([Q for qs in parts for Q in qs if len(Q) > 8], tol))
    out = []
    for qs in parts:
        qs = [next(short) if len(Q) > 8 else Q for Q in qs]
        out.append((np.vstack(qs), np.concatenate([np.r_[1, np.full(max(0, len(Q) - 2), 2), 79][:len(Q)].astype(np.uint8)
                                                   for Q in qs])))
    return out


@functools.lru_cache(maxsize=1)
def _ibo_sphere_light():
    """Raster der Einheitskugel und ihre Helligkeit, für alle Farben gleich -> (X, Y, innen, D, S)."""
    g = np.linspace(-1.02, 1.02, 361)
    X, Y = np.meshgrid(g, g)
    rr = np.hypot(X, Y)
    sc = np.where(rr > 0.999, 0.999 / np.maximum(rr, 1e-9), 1.0)            # außerhalb: Wert am Rand
    u, v = X * sc, Y * sc
    n = np.stack([u, v, np.sqrt(np.clip(1 - u ** 2 - v ** 2, 0, 1))], -1)
    return (X, Y, rr <= 1, *ibo_light(n))


IBO_SPHERE_TOL = 1.5e-3                         # Kugelkonturen vereinfacht (Anteil des Radius; < 0.1 px im Export)


def ibo_sphere_layers(base, levels=IBO_SPHERE_LEVELS, tol=None):
    """Einheitskugel wie IboView als Vektorschichten: Bereiche {Helligkeit ≥ t} (mit Löchern, z. B. der dunkle Ring um
    die Glanzpunkte) für gleichmäßige Stufen t, Farbe = Mittel der echten Farbe im Band. -> [(Punkte, Codes, RGB)]."""
    from matplotlib.colors import to_rgb
    import contourpy
    rgb = tuple(to_rgb(base))
    tol = IBO_SPHERE_TOL if tol is None else tol
    key = (rgb, levels, tol)
    if key in _SPHERE_IBO:
        return _SPHERE_IBO[key]
    if tol != IBO_SPHERE_TOL:                                   # gröber (beim Ziehen): aus den vollen Schichten
        full = ibo_sphere_layers(base, levels)
        out = [(*pc, c) for pc, (_, _, c) in zip(_simplify_codes([(P, C) for P, C, _ in full], tol), full)]
        _SPHERE_IBO[key] = out
        return out
    X, Y, inside, D, S = _ibo_sphere_light()
    col = np.clip(np.asarray(rgb, float)[None, :] * D[..., None] + S[..., None], 0, 1)       # wie `ibo_shade_rgb`
    lum = col @ np.array([0.299, 0.587, 0.114])
    lo, hi = float(lum[inside].min()), float(lum[inside].max())
    t = np.linspace(lo, hi, levels + 1)
    t_ = np.linspace(0, 2 * np.pi, 145)
    circ = np.column_stack([np.cos(t_), np.sin(t_)])
    band = np.clip(np.searchsorted(t, lum[inside], side="right") - 1, 0, levels - 1)
    order = np.argsort(band, kind="stable")                     # Bildpunkte nach Stufe, innerhalb in der Reihenfolge des Rasters
    ends = np.searchsorted(band[order], np.arange(levels + 1))
    in_bands = col[inside][order]
    out, paths = [], []
    gen = contourpy.contour_generator(X, Y, lum, fill_type=contourpy.FillType.OuterCode)
    for j in range(levels):
        m = in_bands[ends[j]:ends[j + 1]]
        c = tuple(m.mean(axis=0)) if len(m) else None
        if j == 0:
            out.append((circ, np.array([1] + [2] * (len(circ) - 2) + [79], np.uint8), c or rgb))
            continue
        if c is None:
            continue
        pts, codes = gen.filled(t[j], 1e9)
        for P, C in zip(pts, codes):
            nr = np.hypot(P[:, 0], P[:, 1])
            P = np.where((nr > 1)[:, None], P / np.maximum(nr, 1e-9)[:, None], P)       # auf die Scheibe
            paths.append((P, np.asarray(C, np.uint8)))
            out.append(c)
    out[1:] = [(*pc, c) for pc, c in zip(_simplify_codes(paths, tol), out[1:])]
    _SPHERE_IBO[key] = out
    return out


def ibo_rod_colors(base, axis3, kind="atom", strips=IBO_ROD_STRIPS):
    """Farben der Längsstreifen eines Zylinders mit Achse axis3 (N×3, Ansicht): Normale über die sichtbare Breite
    u ∈ [−1, 1] = u·w⊥ + √(1−u²)·w_vorn (exakt auch für schräge Stäbe). -> (Farben N×strips×3, w⊥, w_vorn je N×3)."""
    a = np.asarray(axis3, float)
    a = a / np.maximum(np.linalg.norm(a, axis=1), 1e-12)[:, None]
    wp = np.cross(a, [0.0, 0.0, 1.0])
    nwp = np.linalg.norm(wp, axis=1)
    wp = np.where((nwp > 1e-6)[:, None], wp / np.maximum(nwp, 1e-12)[:, None], [1.0, 0.0, 0.0])
    wf = np.cross(wp, a)
    wf = np.where((wf[:, 2] < 0)[:, None], -wf, wf)
    uc = -1 + (np.arange(strips) + 0.5) * 2 / strips
    n = uc[None, :, None] * wp[:, None, :] + np.sqrt(1 - uc ** 2)[None, :, None] * wf[:, None, :]
    return ibo_shade_rgb(base, n, kind), wp, wf


def ibo_fog(z):
    """Anteil Weiß nach Tiefe z (Å, + zum Betrachter, 0 = Mitte)."""
    return np.clip((-np.asarray(z, float) - IBO_FADE[0]) / IBO_FADE[1], 0.0, 1.0)


def _hsv(h, s, v):
    import colorsys
    return colorsys.hsv_to_rgb((h % 360.0) / 360.0, s, v)


SCHEMES = ("hue", "sat", "opposite")


def orbital_colors(k, scheme="hue"):
    """Farben (+, −) und Deckkraft des k-ten Orbitals wie IboView: je Orbital ein neuer Farbton."""
    if scheme == "sat":
        h = k * 60.0
        return _hsv(h, 0.6, 1.0), _hsv(h, 0.35, 1.0), ORB_ALPHA
    if scheme == "opposite":
        h = -(k + 1) * 60.0
        return _hsv(h + 90.0, 0.5, 1.0), _hsv(h - 90.0, 0.5, 1.0), 0.5
    h = -(k + 1) * 120.0
    return _hsv(h + 25.0, 0.6, 1.0), _hsv(h - 25.0, 0.6, 1.0), ORB_ALPHA


# ---------------------------------------------------------------------------- Cube lesen


def cube_mo(path, cube=None):
    """MO-Nummer und Spin aus der MO-Liste oder dem Dateinamen (ORCA: „name.mo21a.cube“) -> (Nummer, „a“/„b“/"")."""
    if cube and cube["mos"][0] is not None:
        return cube["mos"][0], ""
    # „mo“/„MO“ (ORCA: klein), nicht mitten im Wort („demo12“) und nicht „Mo2“ (Molybdän); letzter Treffer
    m = re.findall(r"(?<![A-Za-z\d])(?:mo|MO)(\d+)([ab]?)(?![A-Za-z\d])", Path(path).name)
    return (int(m[-1][0]), m[-1][1]) if m else (None, "")


def write_cube(path, els, xyz, origin, axes, data, title="Elucida test cube", comment="orbital"):
    """Cube schreiben (Bohr, wie Gaussian/ORCA) – für Testdaten."""
    Z = {e: i + 1 for i, e in enumerate(ELEMENTS)}
    n = data.shape
    with open(path, "w", newline="\n") as f:
        f.write(f"{title}\n{comment}\n")
        f.write(f"{len(els):5d}" + "".join(f"{v / BOHR:12.6f}" for v in origin) + "\n")
        for i in range(3):
            f.write(f"{n[i]:5d}" + "".join(f"{v / BOHR:12.6f}" for v in axes[i]) + "\n")
        for e, p in zip(els, xyz):
            f.write(f"{Z[e]:5d}{float(Z[e]):12.6f}" + "".join(f"{v / BOHR:12.6f}" for v in p) + "\n")
        flat = data.reshape(-1, n[2])
        for row in flat:
            for i in range(0, len(row), 6):
                f.write("".join(f"{v:13.5E}" for v in row[i:i + 6]) + "\n")


# ---------------------------------------------------------------------------- Orbitalenergien
HARTREE_EV = 27.211386245988


_ORB_ROW = re.compile(r"^\s*(\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)(?:\s+\d+-\S+)?\s*$")     # ggf. „34-Ag“ (UseSym)


def orbital_energies(text) -> dict:
    """Letzte Orbitalenergien einer Ausgabe -> {Spin: [(Nummer, Besetzung, E in eV)]}; Spin "" (geschlossen),
    "a"/"b" (offen). ORCA: Block „ORBITAL ENERGIES“ (Nummern ab 0 wie orca_plot); Gaussian: „Alpha/Beta occ./virt.
    eigenvalues“ (Nummern ab 1 wie cubegen)."""
    out = {}
    i = text.rfind("ORBITAL ENERGIES")
    if i >= 0:
        spin = ""
        for ln in text[i:].splitlines()[1:]:
            t, m = ln.split(), _ORB_ROW.match(ln)
            if "SPIN UP" in ln:
                spin = "a"
            elif "SPIN DOWN" in ln:
                spin = "b"
            elif m:
                out.setdefault(spin, []).append((int(m.group(1)), float(m.group(2)), float(m.group(4))))
            elif not t or t[0] in ("NO", "*") or t[0].startswith("*") or set(ln.strip()) == {"-"} and not out:
                continue
            elif out:
                break
        return out
    j = text.rfind("Population analysis using the SCF")
    part = text[j:] if j >= 0 else text
    for spin, key in (("a", "Alpha"), ("b", "Beta")):
        rows = []
        for m in re.finditer(key + r"\s+(occ|virt)\. eigenvalues --([^\r\n]*)", part):   # nur CR: „.“ liefe weiter
            for v in re.findall(r"\*{10}|-?\d+\.\d+", m.group(2)):         # ********** = Wert < −999.99999 (5F10.5)
                rows.append((len(rows) + 1, 1.0 if m.group(1) == "occ" else 0.0,
                             float("nan") if v.startswith("*") else float(v) * HARTREE_EV))
        if rows:
            out[spin] = rows
    if "a" in out and "b" not in out:                           # geschlossenschalig: doppelt besetzt, ohne Spin
        out = {"": [(n, 2.0 * o, e) for n, o, e in out["a"]]}
    return out


def frontier_name(no, spin, table):
    """„HOMO“, „HOMO−2“, „LUMO+1“ … aus den Besetzungen (Spin des Orbitals), sonst None."""
    rows = table.get(spin or "") or table.get("") or table.get("a")       # geschlossenschalig: „mo7a“ = Spin ""
    if not rows or no is None or any(min(abs(o - k) for k in (0, 1, 2)) > 1e-3 for _, o, _ in rows):
        return None                                              # gebrochene Besetzungen (CASSCF, NO): kein HOMO
    return frontier_text(no, max((n for n, o, _ in rows if o > 0.5), default=None))


def frontier_names(spin, table):
    """{Nummer: „HOMO−2“ …} aller Orbitale eines Spins (wie `frontier_name`, die Besetzungen nur einmal geprüft)."""
    rows = table.get(spin) or []
    if not rows or frontier_name(rows[0][0], spin, table) is None:
        return {}
    homo = max(n for n, o, _ in rows if o > 0.5)
    return {n: frontier_text(n, homo) for n, _, _ in rows}


def frontier_text(no, homo):
    if homo is None:
        return None
    d = no - homo
    if d <= 0:
        return "HOMO" + (f"\u2212{-d}" if d else "")
    return "LUMO" + (f"+{d - 1}" if d > 1 else "")


def orbital_energy(no, spin, table):
    for n, _, e in table.get(spin) or table.get("") or []:
        if n == no:
            return e if e == e else None                         # NaN: Gaussian „**********“
    return None


# ---------------------------------------------------------------------------- Isowert
def iso_for_fraction(data, frac=ISO_FRACTION):
    """Isowert, dessen Fläche frac % von Σψ² (auf dem Gitter) umschließt – wie IboView (iso_threshold)."""
    d = np.asarray(data).ravel()
    if d.dtype == np.float32:                                    # gleiche Reihenfolge wie die Quadrate, schneller sortiert
        w = np.sort(np.abs(d))[::-1].astype(np.float64) ** 2
    else:
        w = np.sort(d.astype(np.float64) ** 2)[::-1]
    c = np.cumsum(w)
    if c[-1] <= 0:
        return 0.0
    i = int(np.searchsorted(c, c[-1] * frac / 100.0, side="right"))
    i = min(max(i, 1), len(w) - 1)
    return float(math.sqrt(math.sqrt(w[i - 1] * w[i])))


def grid_norm(data, axes):
    """Σψ²·dV (Bohr³): ≈ 1, wenn das Gitter das ganze Orbital enthält (sonst ist der Anteil zu groß geschätzt)."""
    dv = abs(np.linalg.det(np.asarray(axes) / BOHR))
    return float(np.sum(np.asarray(data, np.float64) ** 2) * dv)


# ---------------------------------------------------------------------------- Volumen und Raycasting
class Volume:
    """Gitter eines Orbitals: Werte, Gradient (Indexraum), Abbildung Ort (Å) <-> Index."""

    def __init__(self, data, origin, axes):
        self.data = np.ascontiguousarray(data, dtype=np.float32)
        self.n = np.array(self.data.shape)
        self.origin = np.asarray(origin, float)
        self.axes = np.asarray(axes, float)                    # Zeile i = Schritt entlang Index i (Å)
        self.inv = np.linalg.inv(self.axes.T)                  # Ort - origin -> Index
        self.step = float(min(np.linalg.norm(self.axes, axis=1)))
        self._grad = self._zones = None
        self._flat = self.data.ravel()
        n0, n1, n2 = self.n
        self.strides = np.array([n1 * n2, n2, 1], np.int64)
        self._corner = np.array([[i, j, k] for i in (0, 1) for j in (0, 1) for k in (0, 1)], np.int64) @ self.strides

    def grad(self):
        if self._grad is None:
            self._grad = [np.ascontiguousarray(g, dtype=np.float32).ravel() for g in np.gradient(self.data)]
        return self._grad

    def zones(self, iso):
        """Je Zelle (flach, wie `_flat`), wie |Wert| in ihr zu iso steht: 0 überall darunter, 2 überall darüber, 1 zu prüfen. Trilinear
        liegt jeder Wert zwischen den acht Ecken; der Rand deckt die Rundung der float32-Gewichte."""
        got = self._zones                                       # Vorschau und Hintergrund fragen zugleich, auch mit anderem iso
        if got is None or got[0] != iso:
            lo, hi = self.data.copy(), self.data.copy()
            for ax in range(3):
                a, b = [slice(None)] * 3, [slice(None)] * 3
                a[ax], b[ax] = slice(None, -1), slice(1, None)
                a, b = tuple(a), tuple(b)
                np.minimum(lo[a], lo[b], out=lo[a])
                np.maximum(hi[a], hi[b], out=hi[a])
            top = np.maximum(np.abs(lo), np.abs(hi))
            z = np.ones(self.data.shape, np.int8)
            z[top < iso * (1 - 1e-4)] = 0
            z[np.maximum(lo, -hi) > iso + 1e-4 * top] = 2       # alle Ecken gleichen Vorzeichens und darüber
            got = self._zones = (iso, z.ravel())
        return got[1]

    def nbytes(self):
        """Speicher von Werten, Gradient und gemerkten Randpunkten."""
        return (self.data.nbytes + sum(g.nbytes for g in self._grad or ()) + (self._zones[1].nbytes if self._zones else 0)
                + sum(a.nbytes for a in list(self.__dict__.get("_cache", {}).values())))

    def index_of(self, P):
        return (np.asarray(P, float) - self.origin) @ self.inv.T

    def sample(self, I, fields=None):
        """Trilinear an Indexpositionen I (N×3); außerhalb 0. fields: flache Arrays (Standard: Werte)."""
        fields = [self._flat] if fields is None else fields
        n = self.n
        ok = np.all((I >= 0) & (I <= n - 1.0001), axis=1)
        Ic = np.where(ok[:, None], I, 0.0)
        i0 = np.floor(Ic).astype(np.int64)
        f = (Ic - i0).astype(np.float32)
        base = i0 @ self.strides
        fx, fy, fz = f[:, 0], f[:, 1], f[:, 2]
        wts = []
        for cx in (1 - fx, fx):
            for cy in (1 - fy, fy):
                wts.append(cx * cy)
        out = []
        for F in fields:
            acc = np.zeros(len(I), np.float32)
            for c in range(8):
                w = wts[c >> 1] * (fz if c & 1 else 1 - fz)
                acc += w * F[base + self._corner[c]]
            out.append(np.where(ok, acc, 0.0))
        return out if len(out) > 1 else out[0]


TILE = 8                                                        # Pixel je Kachel für die Tiefenbereiche


TRACE_THREADS = min(4, os.cpu_count() or 1)                      # Kerne je Orbitalbild (der Rest bleibt der Oberfläche)


def _trace(vol, iso, R, center, zoff, X, Y, top, floor, cp, cm, alpha, max_layers, step, budget, cancel=None, fog_to=1.0):
    """Strahlen (Bildschirm X, Y; von top bis floor, z zum Betrachter) -> (Farbe vormultipliziert N×3, Deckkraft N).
    Bündel unabhängiger Strahlen auf mehreren Kernen (numpy gibt den GIL frei); das Ergebnis hängt nicht davon ab.
    cancel: wird je Strahlenbündel gerufen und wirft `Cancelled`, wenn die Rechnung überholt ist."""
    N = len(X)
    C = np.zeros((N, 3), np.float32)
    A = np.zeros(N, np.float32)
    if not N:
        return C, A
    nst = np.maximum(np.ceil((top - floor) / step).astype(int) + 2, 2)
    order = np.argsort(nst)
    dirI = R[2] @ vol.inv.T                                     # Indexschritt je Å Tiefe
    base_all = vol.index_of(np.column_stack([X, Y, np.zeros(N)]) @ R + center)
    zones = None
    if len(vol._flat):
        vol.grad()                                              # einmal, bevor die Bündel sie zugleich brauchen
        zones = vol.zones(iso)
    pos, bundles = 0, []
    while pos < N:
        # Strahlen ähnlicher Schrittzahl zusammen (aufsteigend; Speicher je Kern etwa ≤ budget Stützstellen)
        cnt = max(1, budget // int(nst[order[pos]]))
        while cnt > 1 and cnt * int(nst[order[min(pos + cnt, N) - 1]]) > budget:
            cnt //= 2
        bundles.append(order[pos:pos + cnt])
        pos += len(bundles[-1])

    def bundle(sel):
        if cancel is not None:
            cancel()
        ns = int(nst[sel].max())
        fl = floor[sel]
        # Stützstellen von vorn nach hinten: z_j = top − j·step
        zs = top[sel][:, None] - step * np.arange(ns)[None, :]
        live = zs >= fl[:, None] - step
        b = base_all[sel]

        def index(r, j):                                        # Indexposition der Stützstellen
            return b[r] + zs[r, j][:, None] * dirI
        # innen oder außen sagt meist schon die Zelle; gerechnet wird nur, wo die Fläche hindurchgeht
        at = np.zeros(zs.shape, np.int64)
        for k in range(3):
            x = zs * dirI[k]
            x += b[:, k, None]
            live &= x >= 0
            live &= x <= vol.n[k] - 1.0001
            at += x.astype(np.int32) * vol.strides[k]
        zone = zones.take(at, mode="clip")
        zone[~live] = 0
        ins = zone == 2
        r_, j_ = np.nonzero(zone == 1)
        ins[r_, j_] = np.abs(vol.sample(index(r_, j_))) > iso
        # Eintritt in eine Fläche (außen -> innen, nur Vorderseiten wie IboView)
        ent = ~ins[:, :-1] & ins[:, 1:]
        r_, j_ = np.nonzero(ent)
        if not len(r_):
            return
        v1 = vol.sample(index(r_, j_ + 1))
        a0, a1 = np.abs(vol.sample(index(r_, j_))), np.abs(v1)
        t = np.clip((iso - a0) / np.maximum(a1 - a0, 1e-12), 0, 1)
        zc = zs[r_, j_] - t * step
        keep = zc > fl[r_]
        r_, j_, t, zc, v1 = r_[keep], j_[keep], t[keep], zc[keep], v1[keep]
        if not len(r_):
            return
        # je Strahl die hintersten max_layers (IboView schält von hinten), dann von hinten nach vorn überlagern
        o = np.lexsort((zc, r_))                                 # je Strahl aufsteigend in z = von hinten
        r_, j_, t, zc, v1 = r_[o], j_[o], t[o], zc[o], v1[o]
        first = np.r_[True, r_[1:] != r_[:-1]]
        rank = np.arange(len(r_)) - np.maximum.accumulate(np.where(first, np.arange(len(r_)), 0))
        keep = rank < max_layers
        r_, j_, t, zc, v1, rank = r_[keep], j_[keep], t[keep], zc[keep], v1[keep], rank[keep]
        I0 = index(r_, j_)
        Ic = I0 + t[:, None] * (index(r_, j_ + 1) - I0)
        g = np.column_stack(vol.sample(Ic, vol.grad()))
        sign = np.sign(v1)
        nw = -(sign[:, None] * g) @ vol.inv                     # Index-Gradient -> Ort; nach außen (kleineres |ψ|)
        nv = nw @ R.T
        nv /= np.maximum(np.linalg.norm(nv, axis=1), 1e-12)[:, None]
        D, Sp = ibo_light(nv, "orbital")
        base_c = np.where((sign > 0)[:, None], cp, cm)
        col = np.clip(base_c * D[:, None] + Sp[:, None], 0, 1)
        fog = ibo_fog(zc + zoff)[:, None]
        col = col + (1 - col) * fog if fog_to else col * (1 - fog)       # nach hinten zu Weiß, am dunklen Canvas zu Schwarz
        # alpha: eine Deckkraft, oder (positiv, negativ) je Vorzeichen der Fläche (3D-NICS: rot deckend, blau durchscheinend)
        al = np.where(sign > 0, alpha[0], alpha[1]) if isinstance(alpha, (tuple, list)) else alpha
        a = np.clip(al * D / np.clip(np.abs(nv[:, 2]), 0.1, 1.0), 0, 1)
        Cb = np.zeros((len(sel), 3), np.float32)
        Ab = np.zeros(len(sel), np.float32)
        for lay in range(max_layers):                          # Schicht für Schicht, hinterste zuerst
            s_ = rank == lay
            if not s_.any():
                break
            rr, aa = r_[s_], a[s_]
            Cb[rr] = col[s_] * aa[:, None] + Cb[rr] * (1 - aa[:, None])
            Ab[rr] = aa + Ab[rr] * (1 - aa)
        C[sel], A[sel] = Cb, Ab
    if len(bundles) == 1 or TRACE_THREADS < 2:
        for sel in bundles:
            bundle(sel)
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(min(TRACE_THREADS, len(bundles))) as pool:
            list(pool.map(bundle, bundles))                     # Ausnahme (Cancelled) kommt hier an
    return C, A


AA_EDGE = 0.03                                  # Kantenglättung: Pixel mit Sprung > 3 % zum Nachbarn 2×2 nachrechnen


def render(vol: Volume, iso, R, center, zoff, xlim, ylim, W, H, cplus, cminus, alpha=ORB_ALPHA, occ=None,
           max_layers=MAX_LAYERS, step_frac=0.5, budget=300_000, occ2=None, aa=True, cancel=None, fog_to=1.0):
    """Orbital als RGBA-Bild (H×W×4, Zeile 0 unten, gerade Deckkraft).
    Bildschirm s = R·(p − center) (Å, z zum Betrachter); zoff: Tiefe der Szenenmitte relativ dazu (Aufhellung).
    occ: Tiefe des vordersten Atoms je Pixel (H×W, −inf = frei); nur Flächen davor zählen. aa: Kanten (Silhouetten,
    Schichtwechsel, Atomränder) mit 2×2 Unterabtastung wie IboViews doppelte Auflösung; occ2 = Verdeckung in 2W×2H.
    cancel: Abbruchprüfung der Hintergrundrechnung (siehe `background`). fog_to: Farbe in der Ferne, 1 Weiß wie das Papier,
    0 Schwarz (nur Bildschirm mit dunklem Canvas)."""
    img = np.zeros((H, W, 4), np.float32)
    if iso <= 0 or W < 1 or H < 1:
        return img
    occ, occ2 = (o() if callable(o) else o for o in (occ, occ2))
    R = np.asarray(R, float)
    center = np.asarray(center, float)
    px = (xlim[1] - xlim[0]) / W
    py = (ylim[1] - ylim[0]) / H
    # Bereich mit |ψ| > iso: Oberflächen-Gitterpunkte -> Bildschirm, je Kachel kleinste/größte Tiefe (mit Rand)
    sup = surface_points(vol, iso)
    if not len(sup):
        return img
    S = (sup - center) @ R.T
    m = float(np.linalg.norm(vol.axes.sum(axis=0)))             # Raumdiagonale einer Zelle
    TW, TH = (W + TILE - 1) // TILE, (H + TILE - 1) // TILE
    zmin = np.full((TH, TW), np.inf)
    zmax = np.full((TH, TW), -np.inf)
    tx = np.floor((S[:, 0] - xlim[0]) / (px * TILE)).astype(int)
    ty = np.floor((S[:, 1] - ylim[0]) / (py * TILE)).astype(int)
    k = int(math.ceil(m / min(px, py) / TILE)) + 1
    ok = (tx >= -k) & (tx < TW + k) & (ty >= -k) & (ty < TH + k)
    tx, ty, sz = tx[ok], ty[ok], S[ok, 2]
    for dx in range(-k, k + 1):
        for dy in range(-k, k + 1):
            a, b = tx + dx, ty + dy
            o = (a >= 0) & (a < TW) & (b >= 0) & (b < TH)
            np.minimum.at(zmin, (b[o], a[o]), sz[o])
            np.maximum.at(zmax, (b[o], a[o]), sz[o])
    act = np.isfinite(zmin)
    if not act.any():
        return img
    step = vol.step * step_frac
    lo_t, hi_t = zmin - m, zmax + m
    iy, ix = np.nonzero(np.repeat(np.repeat(act, TILE, 0), TILE, 1)[:H, :W])
    lo = lo_t[iy // TILE, ix // TILE]
    hi = hi_t[iy // TILE, ix // TILE]
    floor = np.maximum(occ[iy, ix], lo) if occ is not None else lo
    cp, cm = np.array(cplus[:3], np.float32), np.array(cminus[:3], np.float32)
    args = (vol, iso, R, center, zoff)
    rest = (cp, cm, alpha, max_layers, step, budget, cancel, fog_to)
    C, A = _trace(*args, (ix + 0.5) * px + xlim[0], (iy + 0.5) * py + ylim[0], hi, floor, *rest)
    pre = np.zeros((H, W, 4), np.float32)
    pre[iy, ix, :3], pre[iy, ix, 3] = C, A
    if aa:
        # Kantenpixel: Sprung in Deckkraft oder Farbe zu einem Nachbarn -> 2×2 Unterabtastung
        d = np.zeros((H, W), bool)
        for ax_ in (0, 1):
            g = np.abs(np.diff(pre, axis=ax_)).max(axis=-1) > AA_EDGE
            if ax_ == 0:
                d[1:] |= g
                d[:-1] |= g
            else:
                d[:, 1:] |= g
                d[:, :-1] |= g
        d &= np.repeat(np.repeat(act, TILE, 0), TILE, 1)[:H, :W]
        ey, ex = np.nonzero(d)
        if len(ey):
            sub = np.zeros((len(ey), 4), np.float32)
            for oy in (0.25, 0.75):
                for ox in (0.25, 0.75):
                    X_ = (ex + ox) * px + xlim[0]
                    Y_ = (ey + oy) * py + ylim[0]
                    lo_e = lo_t[ey // TILE, ex // TILE]
                    if occ2 is not None:
                        fl = np.maximum(occ2[2 * ey + int(oy > 0.5), 2 * ex + int(ox > 0.5)], lo_e)
                    elif occ is not None:
                        fl = np.maximum(occ[ey, ex], lo_e)
                    else:
                        fl = lo_e
                    Cs, As = _trace(*args, X_, Y_, hi_t[ey // TILE, ex // TILE], fl, *rest)
                    sub[:, :3] += Cs / 4
                    sub[:, 3] += As / 4
            pre[ey, ex] = sub
    hit = pre[..., 3] > 0
    img[hit, :3] = pre[hit, :3] / pre[hit, 3:4]
    img[hit, 3] = pre[hit, 3]
    return img


# ---------------------------------------------------------------------------- Tiefe der Atome (Verdeckung)
def occluder_depth(spheres, rods, xlim, ylim, W, H, zoff=None):
    """Tiefe der vordersten Atomoberfläche je Pixel (−inf = frei). spheres: (x, y, z, r); rods: (x0, y0, z0, x1, y1,
    z1, r0, r1) – Kegelstumpf, Tiefe über die Achse + Halbkreisprofil (Achse nahe der Bildebene genügt hier).
    zoff: davon abgezogen (Tiefe relativ zur Mitte des Orbitals)."""
    D = np.full((H, W), -np.inf, np.float32)
    px = (xlim[1] - xlim[0]) / W
    py = (ylim[1] - ylim[0]) / H

    def window(x0, x1, y0, y1):
        i0 = max(0, int((x0 - xlim[0]) / px))
        i1 = min(W, int((x1 - xlim[0]) / px) + 2)
        j0 = max(0, int((y0 - ylim[0]) / py))
        j1 = min(H, int((y1 - ylim[0]) / py) + 2)
        if i0 >= i1 or j0 >= j1:
            return None
        X = (np.arange(i0, i1) + 0.5) * px + xlim[0]
        Y = (np.arange(j0, j1) + 0.5) * py + ylim[0]
        return (slice(j0, j1), slice(i0, i1)), X[None, :], Y[:, None]

    for x, y, z, r in spheres:
        w = window(x - r, x + r, y - r, y + r)
        if w is None:
            continue
        sl, X, Y = w
        d2 = r * r - (X - x) ** 2 - (Y - y) ** 2
        zz = np.where(d2 > 0, z + np.sqrt(np.maximum(d2, 0)), -np.inf)
        D[sl] = np.maximum(D[sl], zz)
    for x0, y0, z0, x1, y1, z1, r0, r1 in rods:
        rr = max(r0, r1)
        w = window(min(x0, x1) - rr, max(x0, x1) + rr, min(y0, y1) - rr, max(y0, y1) + rr)
        if w is None:
            continue
        sl, X, Y = w
        dx, dy = x1 - x0, y1 - y0
        L2 = dx * dx + dy * dy
        if L2 < 1e-12:
            continue
        t = ((X - x0) * dx + (Y - y0) * dy) / L2
        dist2 = (X - x0 - t * dx) ** 2 + (Y - y0 - t * dy) ** 2
        rt = r0 + (r1 - r0) * np.clip(t, 0, 1)
        d2 = rt * rt - dist2
        zz = np.where((t >= 0) & (t <= 1) & (d2 > 0), z0 + t * (z1 - z0) + np.sqrt(np.maximum(d2, 0)), -np.inf)
        D[sl] = np.maximum(D[sl], zz)
    return D if zoff is None else D - zoff


# ---------------------------------------------------------------------------- Molden (Gauß-Basis)
# Kartesische Reihenfolge im Molden-Format; kugelförmige Funktionen m = 0, +1, −1, +2, −2 …
_MOLDEN_CART = {0: ["", ], 1: ["x", "y", "z"], 2: ["xx", "yy", "zz", "xy", "xz", "yz"],
                3: ["xxx", "yyy", "zzz", "xyy", "xxy", "xxz", "xzz", "yzz", "yyz", "xyz"],
                4: ["xxxx", "yyyy", "zzzz", "xxxy", "xxxz", "xyyy", "yyyz", "xzzz", "yzzz", "xxyy", "xxzz", "yyzz",
                    "xxyz", "xyyz", "xyzz"]}


def _mono(word):
    return (word.count("x"), word.count("y"), word.count("z"))


def _cart(l):
    """Alle Monome x^a y^b z^c mit a+b+c = l (feste interne Reihenfolge)."""
    return [(a, b, l - a - b) for a in range(l, -1, -1) for b in range(l - a, -1, -1)]


def _poly_mul(p, q):
    out = {}
    for k1, c1 in p.items():
        for k2, c2 in q.items():
            k = (k1[0] + k2[0], k1[1] + k2[1], k1[2] + k2[2])
            out[k] = out.get(k, 0.0) + c1 * c2
    return out


def solid_harmonic(l, m):
    """Reelle Kugelflächenfunktion r^l·Y_lm als Polynom {(a, b, c): Koeffizient}, ohne Condon-Shortley-Phase,
    unnormiert (m > 0: cos-Typ, m < 0: sin-Typ). Normiert wird später numerisch über die Überlappung."""
    am = abs(m)
    xy = {}
    for k in range(am + 1):                                       # (x + i y)^|m|: Real- bzw. Imaginärteil
        if (k % 2 == 0) == (m >= 0):
            sign = (-1) ** (k // 2)
            xy[(am - k, k, 0)] = xy.get((am - k, k, 0), 0.0) + sign * math.comb(am, k)
    zr = {}
    for k in range((l - am) // 2 + 1):
        c = (-1) ** k * math.comb(l, k) * math.comb(2 * l - 2 * k, l) * math.factorial(l - 2 * k) / \
            math.factorial(l - 2 * k - am)
        r2 = {(0, 0, 0): 1.0}
        for _ in range(k):
            r2 = _poly_mul(r2, {(2, 0, 0): 1.0, (0, 2, 0): 1.0, (0, 0, 2): 1.0})
        term = _poly_mul(r2, {(0, 0, l - 2 * k - am): c})
        for key, v in term.items():
            zr[key] = zr.get(key, 0.0) + v
    return {k: v for k, v in _poly_mul(zr, xy).items() if abs(v) > 1e-12}


def _sph_order(l):
    return [0] + [s * m for m in range(1, l + 1) for s in (1, -1)]


def _prim_norm(a, l):
    """Norm von x^l·exp(−a r²) (axiale Funktion): (2a/π)^{3/4} (4a)^{l/2} / √(2l−1)!!"""
    df = 1.0
    for k in range(2 * l - 1, 0, -2):
        df *= k
    return (2 * a / math.pi) ** 0.75 * (4 * a) ** (l / 2) / math.sqrt(df)


def _overlap_1d(la, lb, PA, PB, p):
    """1D-Überlappungen (Obara–Saika) für Paare: S[i][j] (Arrays), i ≤ la, j ≤ lb, ohne Vorfaktor."""
    S = [[None] * (lb + 1) for _ in range(la + 1)]
    S[0][0] = np.sqrt(np.pi / p)
    h = 0.5 / p
    for i in range(la + 1):
        for j in range(lb + 1):
            if i == 0 and j == 0:
                continue
            if i > 0:
                v = PA * S[i - 1][j]
                if i > 1:
                    v = v + (i - 1) * h * S[i - 2][j]
                if j > 0:
                    v = v + j * h * S[i - 1][j - 1]
            else:
                v = PB * S[i][j - 1]
                if j > 1:
                    v = v + (j - 1) * h * S[i][j - 2]
            S[i][j] = v
    return S


def cart_overlap(C, L, EX, W):
    """Überlappung kartesischer Schalenfunktionen (Σ Gewicht · Primitive) aller Schalenpaare -> {(i, j): Block}.
    C: Zentren je Schale, L: Drehimpuls, EX/W: Exponenten/Gewichte (aufgefüllt, Gewicht 0 = leer).
    Vektorisiert je Drehimpulspaar über alle Schalenpaare (Primitive auf gleiche Zahl aufgefüllt); weit entfernte
    Paare (Überlappung < e^−40) entfallen."""
    n = len(L)
    amin = np.where(W != 0, EX, np.inf).min(axis=1)
    blocks = {}
    I, J = np.triu_indices(n)
    AB2 = np.sum((C[I] - C[J]) ** 2, axis=1)
    keep = amin[I] * amin[J] / (amin[I] + amin[J]) * AB2 < 40.0
    I, J, AB2 = I[keep], J[keep], AB2[keep]
    for la in range(L.max() + 1):
        for lb in range(L.max() + 1):
            sel = np.nonzero((L[I] == la) & (L[J] == lb))[0]
            ca, cb = _cart(la), _cart(lb)
            ax, ay, az = (np.array([c[d] for c in ca]) for d in range(3))
            bx, by, bz = (np.array([c[d] for c in cb]) for d in range(3))
            for k0 in range(0, len(sel), 4000):
                ss = sel[k0:k0 + 4000]
                i_, j_ = I[ss], J[ss]
                a = EX[i_][:, :, None]
                b = EX[j_][:, None, :]
                p = a + b
                K = np.exp(-a * b / p * AB2[ss][:, None, None]) * W[i_][:, :, None] * W[j_][:, None, :]
                A, B = C[i_], C[j_]
                S1 = []
                for d in range(3):
                    Pd = (a * A[:, d, None, None] + b * B[:, d, None, None]) / p
                    S1.append(_overlap_1d(la, lb, Pd - A[:, d, None, None], Pd - B[:, d, None, None], p))
                Sx = np.array([[S1[0][u][v] for v in range(lb + 1)] for u in range(la + 1)])
                Sy = np.array([[S1[1][u][v] for v in range(lb + 1)] for u in range(la + 1)])
                Sz = np.array([[S1[2][u][v] for v in range(lb + 1)] for u in range(la + 1)])
                # (la+1, lb+1, P, ni, nj) -> Block (P, nu, nv)
                prod = Sx[ax[:, None], bx[None, :]] * Sy[ay[:, None], by[None, :]] * Sz[az[:, None], bz[None, :]]
                blk = np.einsum("uvpij,pij->puv", prod, K)
                for q, (i, j) in enumerate(zip(i_, j_)):
                    blocks[(int(i), int(j))] = blk[q]
    return blocks


def _shell_arrays(centers, shells, weights):
    """Schalen -> Arrays für cart_overlap (Primitive auf gleiche Zahl aufgefüllt)."""
    n = len(shells)
    npr = max(len(sh["ex"]) for sh in shells)
    EX, W = np.ones((n, npr)), np.zeros((n, npr))
    for i, sh in enumerate(shells):
        k = len(sh["ex"])
        EX[i, :k] = sh["ex"]
        W[i, :k] = weights(sh)
    return np.asarray(centers)[[sh["at"] for sh in shells]], np.array([sh["l"] for sh in shells]), EX, W


class Basis:
    """Gauß-Basis einer Molden-Datei: AO-Transformationen, Überlappung, Auswertung von MOs auf Gittern.
    Jede AO wird numerisch auf 1 normiert (Molden-Standard). Die Konvention (Koeffizienten bezogen auf normierte oder
    rohe Primitive, Vorzeichen der f/g-Funktionen ±3/±4 wie ORCA) wird an CᵀSC = 1 geprüft: die Variante mit der
    kleinsten Abweichung gilt; über MAX_ORTH_ERR wird die Datei abgelehnt (nicht raten)."""

    MAX_ORTH_ERR = 1e-3

    def __init__(self, m):
        self.m = m
        self.centers = np.asarray(m["xyz"], float)
        self.shells = []
        for at, l, ex, co in m["shells"]:
            pure = l >= 2 and m["pure"].get(l, False)
            out = _sph_order(l) if pure else [_mono(w) for w in _MOLDEN_CART[l]]
            self.shells.append(dict(at=at, l=l, ex=np.asarray(ex, float), co=np.asarray(co, float), pure=pure,
                                    out=out, cart=_cart(l)))
        self.nao = sum(len(s["out"]) for s in self.shells)
        self.variant, self.err = None, None

    def _T(self, sh, sign):
        """Matrix AO (Dateireihenfolge) × Monome der Schale, unnormiert."""
        idx = {c: k for k, c in enumerate(sh["cart"])}
        T = np.zeros((len(sh["out"]), len(sh["cart"])))
        for r, o in enumerate(sh["out"]):
            if sh["pure"]:
                for mono, v in solid_harmonic(sh["l"], o).items():
                    T[r, idx[mono]] = v
                if sign == "orca" and ((sh["l"] == 3 and abs(o) == 3) or (sh["l"] == 4 and abs(o) >= 3)):
                    T[r] *= -1
            else:
                T[r, idx[o]] = 1.0
        return T

    def _weights(self, sh, prim):
        return sh["co"] * np.array([_prim_norm(a, sh["l"]) for a in sh["ex"]]) if prim == "norm" else sh["co"]

    def _cart_overlap(self, prim):
        """Überlappung der kartesischen Schalenfunktionen aller Schalenpaare (siehe cart_overlap)."""
        return cart_overlap(*_shell_arrays(self.centers, self.shells, lambda sh: self._weights(sh, prim)))

    def setup(self, mos=None):
        """Konvention bestimmen, Normierung je AO setzen. -> größte Abweichung von CᵀSC = 1."""
        mos = mos or self.m["mos"]
        C = np.array([mo["c"] for mo in mos]).T
        spin = np.array([mo.get("spin", "a") for mo in mos])
        if C.shape[0] != self.nao:
            raise ValueError(f"Molden: {C.shape[0]} MO coefficients, basis has {self.nao} functions")
        self.errors = {}
        need_sign = any(s["pure"] and s["l"] >= 3 for s in self.shells)
        best = None
        for prim in ("norm", "raw"):
            blocks = self._cart_overlap(prim)
            for sign in ("std", "orca") if need_sign else ("std",):
                Ts = [self._T(s, sign) for s in self.shells]
                off = np.cumsum([0] + [len(s["out"]) for s in self.shells])
                S = np.zeros((self.nao, self.nao))
                for (i, j), blk in blocks.items():
                    v = Ts[i] @ blk @ Ts[j].T
                    S[off[i]:off[i + 1], off[j]:off[j + 1]] = v
                    S[off[j]:off[j + 1], off[i]:off[i + 1]] = v.T
                nrm = 1 / np.sqrt(np.diag(S))
                Sn = S * nrm[:, None] * nrm[None, :]
                err = max(float(np.abs(C[:, spin == sp].T @ Sn @ C[:, spin == sp] - np.eye((spin == sp).sum())).max())
                          for sp in set(spin))                 # α und β je für sich orthonormal
                self.errors[(prim, sign)] = err
                if best is None or err < best[0]:
                    best = (err, (prim, sign), Ts, nrm, Sn)
        self.err, self.variant, self._Ts, self._nrm, self.S = best
        return self.err

    def on_grid(self, c, g, eps=1e-9, step=None):
        """MO mit Koeffizienten c auf dem rechtwinkligen Gitter g = (x, y, z) (Bohr) -> Werte [nx, ny, nz]. Eine
        Gauß-Funktion ist das Produkt aus je einem Faktor in x, y und z: je Schale nur drei kurze Tabellen statt aller
        Punkte (30- bis 50-mal schneller als `evaluate`, Abweichung < 1e-7 a.u.). step(Anteil): Fortschritt."""
        if self.variant is None:
            self.setup()
        out = np.zeros(tuple(len(q) for q in g))
        off = 0
        for n, (sh, T) in enumerate(zip(self.shells, self._Ts)):
            if step is not None and n % 8 == 0:
                step(n / len(self.shells))
            k = len(sh["out"])
            w = (c[off:off + k] * self._nrm[off:off + k]) @ T          # Gewichte je Monom
            off += k
            if not np.any(np.abs(w) > 1e-14):
                continue
            wt = self._weights(sh, self.variant[0])
            A = self.centers[sh["at"]]
            amp = float(np.abs(wt).sum() * np.abs(w).sum())            # Reichweite wie in `evaluate`
            r = math.sqrt((max(0.0, math.log(max(amp, eps) / eps) / float(sh["ex"].min())) + 1.0) * (1 + 0.1 * sh["l"])
                          + 4.0 * sh["l"])
            s = tuple(slice(*np.searchsorted(g[d], (A[d] - r, A[d] + r))) for d in range(3))
            q = [g[d][s[d]] - A[d] for d in range(3)]
            if not all(len(x) for x in q):
                continue
            E = [np.exp(-np.outer(sh["ex"], x * x)) for x in q]
            use = [(m, wk) for m, wk in zip(sh["cart"], w) if wk]
            X = np.concatenate([E[0] * q[0] ** m[0] * (wt * wk)[:, None] for m, wk in use])
            Y = np.concatenate([E[1] * q[1] ** m[1] for m, _ in use])
            Z = np.concatenate([E[2] * q[2] ** m[2] for m, _ in use])
            XY = (X[:, :, None] * Y[:, None, :]).reshape(len(X), -1)
            out[s] += (XY.T @ Z).reshape(len(q[0]), len(q[1]), len(q[2]))
        return out

    def evaluate(self, c, P, eps=1e-9):
        """MO mit Koeffizienten c an Punkten P (N×3, Bohr) -> Werte (a.u.)."""
        if self.variant is None:
            self.setup()
        prim = self.variant[0]
        val = np.zeros(len(P))
        off = 0
        for sh, T in zip(self.shells, self._Ts):
            k = len(sh["out"])
            w = (c[off:off + k] * self._nrm[off:off + k]) @ T          # Gewichte je Monom
            off += k
            if not np.any(np.abs(w) > 1e-14):
                continue
            wt = self._weights(sh, prim)
            A = self.centers[sh["at"]]
            amin = float(sh["ex"].min())
            amp = float(np.abs(wt).sum() * np.abs(w).sum())
            rc2 = max(0.0, math.log(max(amp, eps) / eps) / amin) + 1.0
            d = P - A
            r2 = np.einsum("ij,ij->i", d, d)
            sel = np.nonzero(r2 < rc2 * (1 + 0.1 * sh["l"]) + 4.0 * sh["l"])[0]
            if not len(sel):
                continue
            ds, rs = d[sel], r2[sel]
            R = np.exp(-np.outer(rs, sh["ex"])) @ wt
            ang = np.zeros(len(sel))
            for (a, b, cc), wk in zip(sh["cart"], w):
                if wk:
                    ang += wk * ds[:, 0] ** a * ds[:, 1] ** b * ds[:, 2] ** cc
            val[sel] += ang * R
        return val


def _pure_T(l):
    """Kugelförmige Funktionen (Molden-Reihenfolge) bzw. p kartesisch als Monom-Matrix (für die MINAO-Schalen)."""
    cart = _cart(l)
    idx = {c: k for k, c in enumerate(cart)}
    if l < 2:
        out = [_mono(w) for w in _MOLDEN_CART[l]]
        T = np.zeros((len(out), len(cart)))
        for r, o in enumerate(out):
            T[r, idx[o]] = 1.0
        return T
    order = _sph_order(l)
    T = np.zeros((len(order), len(cart)))
    for r, m in enumerate(order):
        for mono, v in solid_harmonic(l, m).items():
            T[r, idx[mono]] = v
    return T


def iao_bond_orders(basis: Basis, thresh=0.2):
    """Bindungsordnungen wie IboView: Wiberg-Index in intrinsischen Atomorbitalen (IAO, Knizia 2013) mit MINAO als
    Minimalbasis. -> {(i, j): Bindungsordnung ≥ thresh} oder None (Element ohne MINAO, z. B. K, Rb, Lanthanoide).
    Geschlossenschalig: B = Σ D_μν² (Gesamtdichte), offen: B = 2 Σ_σ Σ D^σ_μν²."""
    from elucida.core import minao
    if basis.variant is None:
        basis.setup()
    els = basis.m["els"]
    if any(e not in minao.MINAO for e in els):
        return None
    mshells = []
    for at, e in enumerate(els):
        for l, prims in minao.MINAO[e]:
            ex = np.array([p[0] for p in prims])
            for c in range(1, len(prims[0])):
                co = np.array([p[c] for p in prims])
                mshells.append(dict(at=at, l=l, ex=ex, co=co))
    prim = basis.variant[0]
    allsh = list(basis.shells) + mshells
    wfun = lambda sh: (basis._weights(sh, prim) if "pure" in sh else          # noqa: E731
                       sh["co"] * np.array([_prim_norm(a, sh["l"]) for a in sh["ex"]]))
    blocks = cart_overlap(*_shell_arrays(basis.centers, allsh, wfun))
    Ts = list(basis._Ts) + [_pure_T(sh["l"]) for sh in mshells]
    off = np.cumsum([0] + [T.shape[0] for T in Ts])
    S = np.zeros((off[-1], off[-1]))
    for (i, j), blk in blocks.items():
        v = Ts[i] @ blk @ Ts[j].T
        S[off[i]:off[i + 1], off[j]:off[j + 1]] = v
        S[off[j]:off[j + 1], off[i]:off[i + 1]] = v.T
    nrm = 1 / np.sqrt(np.diag(S))
    S = S * nrm[:, None] * nrm[None, :]
    n1 = basis.nao
    S1, S12, S2 = S[:n1, :n1], S[:n1, n1:], S[n1:, n1:]
    at2 = np.concatenate([[sh["at"]] * Ts[len(basis.shells) + k].shape[0] for k, sh in enumerate(mshells)])

    def orth(X):
        w, V = np.linalg.eigh(X.T @ S1 @ X)
        return X @ (V * (1 / np.sqrt(np.maximum(w, 1e-14)))) @ V.T

    mos = basis.m["mos"]
    spins = sorted({mo["spin"] for mo in mos})
    closed = spins == ["a"]
    dens = []
    # nur α gespeichert mit Besetzung 1 (ROHF): α = einfach + doppelt besetzte, β = doppelt besetzte
    rohf = closed and any(abs(mo["occ"] - 1) < 1e-6 for mo in mos)
    for sp in (["a", "b"] if rohf else spins):
        src = [mo for mo in mos if mo["spin"] == ("a" if rohf else sp)]
        occ = np.array([mo["occ"] for mo in src])
        occ = np.clip(occ - (sp == "b"), 0.0, 1.0) if rohf else occ / 2.0 if closed else occ
        keep = occ > 1e-8
        if keep.any():                                           # sonst z. B. H₂⁺: keine β-Elektronen
            dens.append((np.array([mo["c"] for mo in src]).T[:, keep], occ[keep]))
    closed = closed and not rohf
    Cref = dens[0][0]                                            # IAOs aus den (α-)besetzten Orbitalen
    P12 = np.linalg.solve(S1, S12)
    Ct = orth(P12 @ np.linalg.solve(S2, S12.T @ Cref))
    Cr = orth(Cref)
    O = Cr @ Cr.T @ S1
    Ot = Ct @ Ct.T @ S1
    I1 = np.eye(n1)
    A = orth((O @ Ot + (I1 - O) @ (I1 - Ot)) @ P12)
    B = np.zeros((len(els), len(els)))
    for Cs, occ in (dens * 2 if closed else dens):              # geschlossen: α = β
        Dm = (A.T @ S1 @ Cs) * occ[None, :] @ (A.T @ S1 @ Cs).T
        sq = Dm ** 2
        for i in range(len(els)):
            mi = at2 == i
            for j in range(i + 1, len(els)):
                B[i, j] += 2 * sq[np.ix_(mi, at2 == j)].sum()
    return {(i, j): float(B[i, j]) for i in range(len(els)) for j in range(i + 1, len(els)) if B[i, j] >= thresh}


def molden_grid(basis: Basis, c, spacing=0.12, margin=4.0, thresh=1e-3, step=None):
    """MO auf einem Gitter (Å): grob über Atome ± margin, dann fein (spacing Å) über den Bereich mit |ψ| > thresh
    (+1 Å). -> (Werte float32, origin Å, axes Å) wie ein Cube. step(Anteil): Fortschritt des feinen Gitters."""
    X = basis.centers * BOHR
    lo, hi = X.min(axis=0) - margin, X.max(axis=0) + margin
    hc = 0.35
    gc = [np.arange(lo[d], hi[d] + hc, hc) for d in range(3)]
    big = np.argwhere(np.abs(basis.on_grid(c, [x / BOHR for x in gc])) > thresh)
    if len(big):
        a, b = big.min(axis=0), big.max(axis=0)
        lo, hi = (np.array([gc[d][i[d]] for d in range(3)]) for i in (a, b))
        lo, hi = lo - 1.0, hi + 1.0
    n = np.ceil((hi - lo) / spacing).astype(int) + 1
    g = [lo[d] + spacing * np.arange(n[d]) for d in range(3)]
    return basis.on_grid(c, [x / BOHR for x in g], step=step).astype(np.float32), lo, np.eye(3) * spacing


def ao_values(basis: Basis, P):
    """Alle Basisfunktionen an Punkten P (N×3, Bohr) -> N×nao (Normierung und Konvention wie Basis.evaluate)."""
    if basis.variant is None:
        basis.setup()
    out = np.zeros((len(P), basis.nao))
    off = 0
    for sh, T in zip(basis.shells, basis._Ts):
        k = len(sh["out"])
        d = P - basis.centers[sh["at"]]
        R = np.exp(-np.outer(np.einsum("ij,ij->i", d, d), sh["ex"])) @ basis._weights(sh, basis.variant[0])
        mono = np.stack([d[:, 0] ** a * d[:, 1] ** b * d[:, 2] ** c for a, b, c in sh["cart"]], 1)
        out[:, off:off + k] = (mono @ T.T) * basis._nrm[off:off + k] * R[:, None]
        off += k
    return out


def spin_density_grid(basis: Basis, spacing=0.15, margin=4.0, thresh=2e-4):
    """Spindichte ρα − ρβ (a.u.) aus den besetzten MOs einer Molden-Datei auf einem Gitter wie molden_grid. Ohne
    β-Orbitale (ROHF): die einfach besetzten. Ohne ungepaarte Elektronen: ValueError.
    shortcut: Gitter 0.15 Å statt 0.1 Å (Dichte ist glatter als ein MO, Rechenzeit ~ 1/Schritt³); feiner, falls die
    Fläche kantig wirkt."""
    mos = basis.m["mos"]
    if any(mo["spin"] == "b" for mo in mos):
        sel = [(mo["c"], mo["occ"] * (1.0 if mo["spin"] == "a" else -1.0)) for mo in mos if mo["occ"] > 1e-6]
    else:
        sel = [(mo["c"], 1.0) for mo in mos if 0.5 < mo["occ"] < 1.5]
    if not sel or abs(sum(w for _, w in sel)) < 1e-6:
        raise ValueError("Molden: no unpaired electrons")
    C = np.array([c for c, _ in sel]).T
    w = np.array([w_ for _, w_ in sel])

    def rho(G):
        out = np.empty(len(G), np.float32)
        for k in range(0, len(G), 20_000):
            out[k:k + 20_000] = ((ao_values(basis, G[k:k + 20_000] / BOHR) @ C) ** 2) @ w
        return out
    X = basis.centers * BOHR
    lo, hi = X.min(axis=0) - margin, X.max(axis=0) + margin
    gc = [np.arange(lo[d], hi[d] + 0.35, 0.35) for d in range(3)]
    G = np.stack(np.meshgrid(*gc, indexing="ij"), -1).reshape(-1, 3)
    big = np.abs(rho(G)) > thresh
    if big.any():
        lo, hi = G[big].min(axis=0) - 1.0, G[big].max(axis=0) + 1.0
    n = np.ceil((hi - lo) / spacing).astype(int) + 1
    g = [lo[d] + spacing * np.arange(n[d]) for d in range(3)]
    G = np.stack(np.meshgrid(*g, indexing="ij"), -1).reshape(-1, 3)
    return rho(G).reshape(tuple(n)), lo, np.eye(3) * spacing


def natural_file(path):
    """Datei mit natürlichen Orbitalen nach ihrem Namen (ORCA: name.uno, name.unso, name.mp2nat …)? Sie haben eine Besetzung, aber keine
    Orbitalenergie: ORCA schreibt dort der Reihe nach die Energien der kanonischen α-Orbitale hinein (geprüft an .uno und .unso)."""
    return bool(re.search(r"\.(uno|unso|nat|mp2nat)(?=\.|$)", Path(path).name, re.I))


def molden_table(m):
    """Orbitalenergien aus der Molden-Datei wie orbital_energies: {Spin: [(Nummer, Besetzung, eV)]}.
    Nummern je Spin ab 0 (ORCA) bzw. ab 1 (andere); ohne β-Orbitale Spin ""."""
    base = 0 if m.get("orca") else 1
    out = {}
    for mo in m["mos"]:
        rows = out.setdefault(mo["spin"], [])
        rows.append((len(rows) + base, mo["occ"], mo["energy"] * HARTREE_EV))
    if set(out) == {"a"}:
        out = {"": out["a"]}
    return out


def active_mos(m):
    """{Index: Besetzung} der aktiven Orbitale einer Multireferenz-Rechnung (gebrochen besetzt, 0.02 < n < 1.98); {} bei
    ganzzahligen Besetzungen. ROHF (n = 1) und natürliche Orbitale getrennter Spins (n ≤ 1) sind keine."""
    if any(mo["spin"] == "b" for mo in m["mos"]) or all(min(abs(mo["occ"] - k) for k in (0, 1, 2)) <= 0.02 for mo in m["mos"]):
        return {}
    return {i: mo["occ"] for i, mo in enumerate(m["mos"]) if 0.02 < mo["occ"] < 1.98}


def molden_index(m, no, spin):
    """Index in m["mos"] für Nummer/Spin (wie molden_table)."""
    base = 0 if m.get("orca") else 1
    k = 0
    for i, mo in enumerate(m["mos"]):
        if mo["spin"] == (spin or "a"):
            if k + base == no:
                return i
            k += 1
    return None


# ---------------------------------------------------------------------------- Testdaten
def make_test_cube(path, n=48):
    """Ethen mit einem π-artigen Orbital (p_z an beiden C, gleiche Phase; zwei Lappen ober-/unterhalb der Ebene)."""
    els = ["C", "C", "H", "H", "H", "H"]
    xyz = np.array([[-0.667, 0, 0], [0.667, 0, 0], [-1.232, 0.923, 0], [-1.232, -0.923, 0],
                    [1.232, 0.923, 0], [1.232, -0.923, 0]])
    lo, hi = -5.0, 5.0
    g = np.linspace(lo, hi, n)
    h = g[1] - g[0]
    X, Y, Z = np.meshgrid(g, g, g, indexing="ij")
    a = 0.9 * BOHR ** 2                                          # Exponent (Å^-2)
    psi = sum(Z * np.exp(-a / BOHR ** 2 * 0.8 * ((X - c[0]) ** 2 + (Y - c[1]) ** 2 + Z ** 2)) for c in xyz[:2])
    dv = (h / BOHR) ** 3
    psi = psi / math.sqrt(float(np.sum(psi ** 2)) * dv)
    write_cube(path, els, xyz, np.array([lo, lo, lo]), np.eye(3) * h, psi.astype(np.float32),
               comment="pi orbital (test)")
    return path


# ---------------------------------------------------------------------------- Bild in der Abbildung
ORB_MAX_DPI = 300                               # Export: Orbitalbild höchstens so fein (PDF/SVG eingebettet)
DRAG_STEP = 1.0                                 # beim Drehen ohne Grafikkarte halb so viele Tiefenschritte (Gitterabstände je
                                                # Schritt); die Auflösung regelt `core/pace.py` nach der gemessenen Rechenzeit
_COST = {}                                      # gemessene Rechenzeit je Pixel (s): (Orbital?, "full"/"drag")
SAVED_MB = 128                                  # fertige Bilder für weitere Formate desselben Exports (`saved_image`)

from matplotlib.image import AxesImage  # noqa: E402


# ---------------------------------------------------------------------------- Rechnung im Hintergrund
class Cancelled(Exception):
    """Hintergrundrechnung überholt (neuere Ansicht angefordert oder Programmende)."""


_BG = {"n": 0, "jobs": {}}                      # Pool, Relais, offene Aufträge (GUI-Seite), Programmende


def _relay():
    """QObject im GUI-Thread: Ergebnisse der Hintergrundrechnung kommen über sein Signal (queued) dort an."""
    if "relay" not in _BG:
        from concurrent.futures import ThreadPoolExecutor
        from PySide6.QtCore import QCoreApplication, QObject, Signal

        class _Relay(QObject):
            ready = Signal(object)
        r = _Relay()
        r.ready.connect(_finish)
        _BG.update(relay=r, pool={k: ThreadPoolExecutor(max_workers=1, thread_name_prefix="elucida-" + k)
                                  for k in ("3d", "load")})     # eigene Reihe zum Laden: 3D-Bilder warten nicht darauf
        app = QCoreApplication.instance()
        if app is not None:                                       # Programmende: laufende Rechnung sofort abbrechen
            app.aboutToQuit.connect(lambda: _BG.update(stop=True))
    return _BG["relay"]


def _finish(msg):
    """GUI-Thread: Ergebnis eines Auftrags an seinen Besitzer, wenn kein neuerer Auftrag kam."""
    jid, res = msg
    cell, gen, done = _BG["jobs"].pop(jid)
    _BG["n"] -= 1
    if res is not Cancelled and cell[0] == gen:
        done(res)


def background(owner, work, done, pool="3d"):
    """work(cancel) im Hintergrund-Thread (nur numpy, keine matplotlib-/Qt-Objekte) -> done(Ergebnis) im GUI-Thread
    (Fehler: done(Exception)). Ein neuer Auftrag desselben owner macht ältere ungültig (Generationszähler): eine laufende
    Rechnung bricht bei der nächsten Prüfung ab (`cancel()` wirft `Cancelled`), ein spätes Ergebnis wird verworfen.
    Der Hintergrund-Thread hält weder owner noch done (Qt-Objekte dürfen nur im GUI-Thread freigegeben werden)."""
    relay = _relay()
    cell = owner.__dict__.setdefault("_bg_cell", [0])
    cell[0] += 1
    gen, jid = cell[0], object()
    _BG["jobs"][jid] = (cell, gen, done)
    _BG["n"] += 1

    def cancel():
        if cell[0] != gen or _BG.get("stop"):
            raise Cancelled

    def run():
        try:
            res = work(cancel)
        except Cancelled:
            res = Cancelled
        except Exception as ex:                                   # noqa: BLE001 – im GUI-Thread gemeldet
            res = ex
        relay.ready.emit((jid, res))
    _BG["pool"][pool].submit(run)


def drop(owner):
    """Laufende/wartende Hintergrundrechnung von owner verwerfen (z. B. beim Ziehen: das Ziehbild gilt)."""
    owner.__dict__.setdefault("_bg_cell", [0])[0] += 1


def busy():
    """Noch offene Hintergrundrechnungen (Selbsttest, Warten vor dem Lesen der Vorschau)."""
    return _BG["n"] > 0


_COLLECT = []                                   # aktive Sammelliste (`collecting`): Aufträge statt Rechnen


class collecting:
    """`with collecting(jobs):` – Bilder rechnen nicht, sondern legen (Bild, Schlüssel, fn, args, kw) in jobs ab
    (NTO: Figuren im GUI-Thread, Raster im Hintergrund, danach `OrbitalImage.show`)."""

    def __init__(self, jobs):
        self.jobs = jobs

    def __enter__(self):
        _COLLECT.append(self.jobs)
        return self.jobs

    def __exit__(self, *exc):
        _COLLECT.remove(self.jobs)


# ---------------------------------------------------------------------------- Fertige Bilder beim Speichern
_SAVED = {}                                     # Fingerabdruck aller Eingaben -> (Form, Pixel mit Inhalt, ihre Werte)


def fingerprint(x):
    """Inhalt der Eingaben einer Bildrechnung als Bytes: jedes Gitter, jede Zahl, jede Farbe zählt mit dem Wert, nie mit
    Namen oder Speicheradresse – ein geänderter Wert ist damit immer ein anderer Schlüssel."""
    import hashlib
    h = hashlib.blake2b(digest_size=32)

    def add(v):
        if isinstance(v, np.ndarray):
            h.update(f"a{v.shape}{v.dtype.str}".encode())
            if v.size:
                h.update(np.ascontiguousarray(v).data)
        elif isinstance(v, Volume):
            for a in (v.data, v.origin, v.axes):
                add(a)
        elif isinstance(v, functools.partial):
            add((v.func, v.args, v.keywords))
        elif isinstance(v, dict):
            for k in sorted(v, key=str):
                add((str(k), v[k]))
        elif isinstance(v, (set, frozenset)):
            add(("set", sorted(v, key=str)))
        elif isinstance(v, (list, tuple)):
            h.update(f"l{len(v)}".encode())
            for a in v:
                add(a)
        elif callable(v):
            h.update(f"f{v.__module__}.{v.__qualname__}".encode())
        elif v is None or isinstance(v, (str, bytes, bool, int, float, np.generic)):
            h.update(f"v{type(v).__name__}{v!r};".encode())
        else:
            raise TypeError(type(v).__name__)
    add(x)
    return h.digest()


_AHEAD = {}                                     # Fingerabdruck -> Vorlauf: dict(on: begonnen, end: Event, img)


_VIEWS = {}                                     # dasselbe für die Vorschau: zurück zur vorigen Struktur, Rückgängig
VIEWS_MB = 48


def _keep(store, key, img):
    """Fertiges Bild merken: nur die Pixel mit Inhalt, zusammen höchstens SAVED_MB (Vorschau: VIEWS_MB), die ältesten gehen zuerst."""
    if img.dtype != np.float32:
        return
    flat = img.reshape(-1, 4)
    on = np.flatnonzero(flat.any(axis=1)).astype(np.int32)
    store.pop(key, None)
    store[key] = (img.shape, on, flat[on])
    _limit(store)


def _limit(store):
    most = (SAVED_MB if store is _SAVED else VIEWS_MB) * 2 ** 20
    while store and sum(p.nbytes + v.nbytes for _, p, v in store.values()) > most:
        store.pop(next(iter(store)))


def _kept(store, key):
    hit = store.pop(key, None)
    if hit is None:
        return None
    store[key] = hit                                              # zuletzt benutzt steht hinten
    _limit(store)
    img = np.zeros(hit[0], np.float32)
    img.reshape(-1, 4)[hit[1]] = hit[2]
    return img


def save_ahead(art, dpi):
    """Fläche einer fertigen, noch nicht gespeicherten Abbildung im Hintergrund für das Speichern mit dpi rechnen (das Exportfenster
    ist offen). Passt am Ende etwas nicht (`fingerprint`), rechnet der Export wie sonst selbst."""
    import threading
    fig = art.figure
    was = fig.dpi
    fig.set_dpi(72)                                               # PDF und SVG: Punkte; PNG ergibt dieselbe Bildgröße
    try:
        with collecting([]) as jobs:
            art._request(*art._target(dpi / 72))
    finally:
        fig.set_dpi(was)
    for _, _, fn, args, kw in jobs:
        try:
            key = fingerprint((fn, args, kw))
        except TypeError:
            continue
        if key in _SAVED or key in _AHEAD:
            continue
        box = _AHEAD[key] = dict(on=False, end=threading.Event(), img=None)

        def work(cancel, fn=fn, args=args, kw=kw, box=box):
            box["on"] = True
            try:
                box["img"] = fn(*args, **kw, cancel=cancel)
            finally:
                box["end"].set()

        def done(_, key=key, box=box):
            if _AHEAD.pop(key, None) is box and box["img"] is not None:
                _keep(_SAVED, key, box["img"])
        background(art, work, done, pool="load")


def saved_image(fn, args, kw):
    """Bild zum Speichern: dieselbe Fläche in derselben Größe (PDF, SVG, PNG und Word eines Exports) wird einmal gerechnet.
    Gemerkt werden nur die Pixel mit Inhalt, zusammen höchstens SAVED_MB, die ältesten gehen zuerst."""
    try:
        key = fingerprint((fn, args, kw))
    except TypeError:                                             # Eingabe ohne sicheren Fingerabdruck: rechnen
        return fn(*args, **kw)
    ahead = _AHEAD.pop(key, None)                                 # läuft schon im Hintergrund: nur den Rest abwarten
    if ahead is not None and ahead["on"]:
        ahead["end"].wait()
        if ahead["img"] is not None:
            _keep(_SAVED, key, ahead["img"])
            return ahead["img"]
    img = _kept(_SAVED, key)
    if img is None:
        img = fn(*args, **kw)
        _keep(_SAVED, key, img)
    return img


_SCALED = None                                                    # während `scaled_once`: je Bild das zuletzt auf die Datei gebrachte


@contextlib.contextmanager
def scaled_once():
    """SVG und PDF einer Abbildung betten dasselbe Orbitalbild ein: matplotlib bringt es nur einmal auf deren Auflösung (0,3-1 s je
    Bild). Behalten wird es nur bis zur zweiten Datei, höchstens bis zum Ende des Blocks."""
    global _SCALED
    keep, _SCALED = _SCALED, {}
    try:
        yield
    finally:
        _SCALED = keep


class OrbitalImage(AxesImage):
    """Orbital als Bild über den Atomen. Gerechnet wird erst beim Zeichnen, in der Auflösung des Ziels (Vorschau:
    Bildschirmpixel, Export: dpi, höchstens ORB_MAX_DPI) und neu nur, wenn Ansicht oder Größe sich ändern.
    Volles Bild einer sichtbaren Vorschau mit `canvas.orb_background` (XrayMouse) im Hintergrund (1.5.0, Fenster bleibt
    bedienbar): bis zum Ergebnis bleibt das vorige Bild stehen. Speichern (Export, SI, Kacheln) und Ziehen: synchron.
    Mit GPU (`gpu3d`, nur Vorschau): Ziehen in voller Auflösung, volles Bild sofort; Speichern rechnet immer numpy."""

    gpu = True                                                    # Raycasting (`render`) kann auf die GPU (gpu3d)

    def __init__(self, ax, fig_obj, orb):
        super().__init__(ax, origin="lower", interpolation="bilinear")
        self.F, self.orb = fig_obj, orb
        self.drag = False
        self.spent = 0.0                                          # Rechenzeit der Fläche seit dem letzten Nullsetzen (s)
        self._key = self._want = None
        self._gpu = False                                         # gezeigtes Bild von der GPU (nie speichern)
        self.set_data(np.zeros((2, 2, 4), np.float32))
        x0, x1 = ax.get_xlim()
        y0, y1 = ax.get_ylim()
        self.set_extent((x0, x1, y0, y1))

    def _target(self, magnification):
        """-> (W, H, key) des Bilds für dieses Zeichnen; ein Ziehbild hat nie den Schlüssel des vollen Bilds."""
        ax = self.axes
        bb = ax.bbox
        # Zielpixel (Agg: Bildschirm/PNG; PDF/SVG: Punkte × Vergrößerung = dpi des Exports) -> wirksame dpi begrenzen
        w_in = ax.get_position().width * ax.figure.get_figwidth()
        dpi = bb.width * magnification / max(w_in, 1e-9)
        f = min(1.0, (self.max_dpi or ORB_MAX_DPI) / max(dpi, 1e-9))
        if self.drag:                                             # so fein, wie es flüssig geht (core/pace.py)
            f *= self.drag_scale(bb.width * bb.height * (magnification * f) ** 2)
        W = max(2, int(round(bb.width * magnification * f)))
        H = max(2, int(round(bb.height * magnification * f)))
        return W, H, (W, H, self.F.R.tobytes(), tuple(ax.get_xlim()), tuple(ax.get_ylim()), bool(self.drag),
                      bool(getattr(self.F, "dark", False)))

    def drag_guess(self, px=None):
        """Geschätzte Dauer eines Ziehbilds in voller Auflösung ohne Grafikkarte (s) aus den bisherigen Bildern."""
        if self.gpu and GPU.wanted():
            return None
        px = px or self.axes.bbox.width * self.axes.bbox.height
        return px * (_COST.get((self.gpu, "drag")) or 0.4 * _COST.get((self.gpu, "full"), 4e-6))

    def drag_scale(self, px):
        """Anteil der vollen Auflösung für ein Ziehbild: der Regler der Zeichenfläche, ohne ihn (Platzhalter) geschätzt."""
        p = self.figure.canvas.__dict__.get("_pace") if self.figure.canvas is not None else None
        if p is None or self._placeholder:
            p = pace.Pace()
            p.begin(self.drag_guess(px))
        return max(p.scale, self.min_scale)

    min_scale = 0.0
    max_dpi = None                                                # feiner als ORB_MAX_DPI (NTO: klein gezeichnet, größer gedruckt)

    _placeholder = renewed = _filed = False                       # _filed: gerade liegt das Bild einer Datei vor
    _screen = None                                                # Bild der Vorschau, während gespeichert wird: (Schlüssel, Bild, GPU)
    _seen = None                                                  # Schlüssel des gezeigten Bilds, auch wenn es überholt ist
    fine = None                                                   # Ziehbild ohne Grafikkarte mit geglätteten Kanten (None: nach Größe)

    def make_image(self, renderer, magnification=1.0, unsampled=False):
        W, H, key = self._target(magnification)
        canvas = self.figure.canvas
        saving = canvas is not None and canvas.is_saving()
        if not saving and self._screen is not None and self._screen[0] == key != self._key:
            self.show(*self._screen)                              # das Speichern (Vorschaubild der Karte) hatte das Bild ersetzt
        if (key != self._key and key != self._want) or (self._gpu and saving):
            self._request(W, H, key)
        return self.enlarged(magnification) or super().make_image(renderer, magnification, unsampled)

    def enlarged(self, magnification):
        """8-Bit-Bild der Vorschau (Ziehbild, Grafikkarte) auf die Fläche der Achse vergrößert (Qt, weich) wie `make_image`,
        rund siebenmal schneller als matplotlib; None: kein solches Bild dieser Ansicht."""
        a, bb = self.get_array(), self.axes.bbox
        if magnification != 1.0 or self._key is None or a.dtype != np.uint8 or self._key[5] != self.drag or \
                (self._key[3], self._key[4]) != (tuple(self.axes.get_xlim()), tuple(self.axes.get_ylim())):
            return None
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QImage
        a = np.ascontiguousarray(a)
        w, h = int(round(bb.width)), int(round(bb.height))
        q = QImage(a.data, a.shape[1], a.shape[0], 4 * a.shape[1], QImage.Format.Format_RGBA8888)
        if (w, h) != (a.shape[1], a.shape[0]):
            q = q.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        q = q.convertToFormat(QImage.Format.Format_RGBA8888)
        out = np.frombuffer(q.constBits(), np.uint8).reshape(h, q.bytesPerLine() // 4, 4)[:, :w].copy()
        return out, bb.x0, bb.y0, None                            # Zeile 0 unten wie bei origin="lower"

    def _make_image(self, A, in_bbox, out_bbox, clip_bbox, magnification=1.0, unsampled=False, round_to_pixel_border=True):
        def make():
            return super(OrbitalImage, self)._make_image(A, in_bbox, out_bbox, clip_bbox, magnification, unsampled, round_to_pixel_border)
        tr = self.get_transform()
        if _SCALED is None or magnification == 1.0 or not tr.is_affine or np.ndim(self.get_alpha() or 0):
            return make()
        state = (*(tuple(b.extents) for b in (in_bbox, out_bbox, clip_bbox)), tr.get_matrix().tobytes(), magnification, unsampled,
                 round_to_pixel_border, self.origin, self.get_interpolation(), self.get_interpolation_stage(), self.get_filternorm(),
                 self.get_filterrad(), self.get_resample(), self.get_alpha())
        hit = _SCALED.pop(id(self), None)
        if hit is not None and hit[0] is A and hit[1] == state:
            return hit[2]
        got = make()
        _SCALED[id(self)] = A, state, got
        return got

    def _request(self, W, H, key):
        """Bild W×H für key anfordern (`_job`); MeshImage rechnet das Dreiecksnetz. Die Verdeckung durch die Atome rechnet
        erst `render` (im Hintergrund, wenn es dort läuft), aus den Lagen von jetzt."""
        xl, yl = key[3], key[4]
        o = self.orb
        spheres, rods, zoff = self.F.occluders()

        def occ(k):
            return functools.partial(occluder_depth, spheres, rods, xl, yl, k * W, k * H, zoff)
        quick, fine = self.drag and not (self.gpu and GPU.wanted()), self.fine
        if fine is None:                                          # gröber als der Bildschirm: das Vergrößern glättet die Kanten
            fine = W * H >= 0.7 * self.axes.bbox.width * self.axes.bbox.height
        self._job(key, render, (o["vol"], o["iso"], self.F.R.copy(), np.array(self.F.center), zoff, xl, yl, W, H,
                                o["plus"], o["minus"]),
                  dict(alpha=o.get("alpha", ORB_ALPHA), occ=occ(1), occ2=None if self.drag else occ(2),
                       aa=not quick or fine,
                       step_frac=DRAG_STEP if quick else 0.5, **({"fog_to": 0.0} if getattr(self.F, "dark", False) else {})))

    def show(self, key, img, gpu=False):
        """Fertiges Bild für key übernehmen."""
        self._screen, self._filed = None, False
        self._key, self._seen, self._gpu = key, key, gpu
        if self.drag and img.dtype != np.uint8:                   # 8 bit: matplotlib vergrößert das viel schneller
            img = (np.clip(img, 0, 1) * 255 + 0.5).astype(np.uint8)
        self.set_data(img)
        self.set_extent((key[3][0], key[3][1], key[4][0], key[4][1]))
        canvas = self.figure.canvas if self.figure is not None else None
        if canvas is not None:
            canvas.__dict__["_orb_shown"] = self

    def _job(self, key, fn, args, kw):
        """Bild für key: fn(*args, cancel=…, **kw) -> RGBA. Gesammelt (`collecting`), im Hintergrund (sichtbare
        Vorschau mit Freigabe, nicht beim Speichern oder Ziehen) oder sofort."""
        if _COLLECT:
            _COLLECT[-1].append((self, key, fn, args, kw))
            return
        t0 = time.perf_counter()
        self._draw_job(key, fn, args, kw)
        self.spent += time.perf_counter() - t0

    def _draw_job(self, key, fn, args, kw):
        canvas = self.figure.canvas
        kind = (self.gpu, "drag" if self.drag else "full")

        def timed(**more):
            t = time.perf_counter()
            img = fn(*args, **kw, **more)
            s = (time.perf_counter() - t) / max(1, key[0] * key[1])
            _COST[kind] = s if kind not in _COST else 0.5 * (_COST[kind] + s)
            return img
        preview = (not canvas.is_saving() and (self.drag or getattr(canvas, "orb_background", False) and canvas.isVisible()))
        if preview and fn is render and GPU.wanted():             # GPU: nur Vorschau, Fehler -> wie ohne GPU
            try:
                img = self._scene_image(key)
                if img is None:
                    img = GPU.render(*args, **kw)
            except Exception as ex:                               # noqa: BLE001
                GPU.fail(str(ex) or type(ex).__name__)
                if self.drag:                                     # nächstes Ziehbild rechnet die CPU (kleiner)
                    self.stale = True
                    return
            else:
                drop(self)
                self._want = None
                self.show(key, img, gpu=True)
                return
        if (self.drag or not getattr(canvas, "orb_background", False) or canvas.is_saving()
                or getattr(self, "_bg_failed", False) or not canvas.isVisible()):
            drop(self)                                            # eine laufende Rechnung ist damit überholt
            self._want = None
            if canvas.is_saving():
                keep = self._screen if self._filed or self._key is None else (self._key, self.get_array(), self._gpu)
                self.show(key, saved_image(fn, args, kw))
                self._screen, self._filed = keep, True
            else:
                self.show(key, timed())
            return
        try:
            fp = fingerprint((fn, args, kw))
        except TypeError:
            fp = None
        img = None if fp is None else _kept(_VIEWS, fp)
        if img is not None:                                       # schon einmal gezeigt: gleich wieder da
            for a in (self, self._before(canvas)):
                if a is not None:
                    drop(a)
            self.renewed, self._want = False, None
            self.show(key, img)
            return
        self._adopt(canvas, key)
        self._want = key

        def done(res):
            import shiboken6
            if not shiboken6.isValid(canvas) or self.axes is None:  # Tab ersetzt oder Bild aus der Figur entfernt
                return
            if fp is not None and isinstance(res, np.ndarray):
                _keep(_VIEWS, fp, res)
            if isinstance(res, Exception):                        # Rückfall: beim nächsten Zeichnen sofort rechnen
                self._bg_failed = True
                self._want = None
            elif self._want == key:
                self._want = None
                self.show(key, res)
            self.stale = True
            canvas.draw_idle()
        background(self, lambda cancel: timed(cancel=cancel), done)

    def outdated(self):
        """Andere Fläche: neu rechnen; das gezeigte Bild steht bis dahin."""
        self._key = self._want = self._screen = None

    def _scene_image(self, key):
        """Fläche mit Verdeckung durch die Atome in einem Zug auf der Grafikkarte (`gpuscene`), 8 Bit; None: geht hier nicht."""
        from elucida.core import gpuscene
        prepare = getattr(self.F, "gpu_prepare", None)
        if not gpuscene.wanted() or prepare is None or not prepare():
            return None
        try:
            sc = self.F.gpu_scene(1.0, symbols=False)
            sc["prims"][:, 14] = 1.0                              # Atome nur als Tiefe
            return gpuscene.render(sc, key[0], key[1], screen="alpha")[::-1].copy()
        except Exception as ex:                                   # noqa: BLE001 – weiter mit gpu3d
            gpuscene.fail(str(ex) or type(ex).__name__)
            return None

    def _adopt(self, canvas, key):
        """Neu aufgebaute Abbildung (Drehen speichert die Ansicht und baut sie neu): das zuletzt gezeigte Bild eines nicht
        mehr gezeichneten Vorgängers bleibt Platzhalter, seine Rechnung ist überholt. Nur bei derselben Drehung (Loslassen
        nach dem Ziehen); sonst (Startansicht, Rückgängig) ein grobes Bild wie beim Ziehen, nie Gerüst und Fläche in
        verschiedenen Drehungen (Windows-Bericht 1.5.0: ACID nach „Startansicht“ 3 s gemischt)."""
        if self.renewed:                                          # `XrayFigure.renew`: dieselbe Abbildung, neue Ansicht
            self.renewed = False
            if self._seen is None or not same_view(self._seen, key):
                self._coarse()
            return
        prev = self._before(canvas)
        if prev is None:
            return
        drop(prev)
        canvas.__dict__.pop("_orb_shown", None)
        if self._key is None:
            if same_view(prev._key, key):
                self.set_data(prev.get_array())
                self.set_extent(prev.get_extent())
            else:
                self._coarse()

    def _before(self, canvas):
        """Zuletzt gezeigtes Bild der Zeichenfläche, wenn es nicht mehr zur Abbildung gehört."""
        prev = canvas.__dict__.get("_orb_shown")
        if prev is None or prev is self or (prev.axes is not None and prev.axes in self.figure.axes
                                            and prev in prev.axes.images):
            return None
        return prev

    def _coarse(self):
        """Platzhalter in Ziehqualität, synchron (ein Ziehbild: wenige ms); das volle Bild kommt im Hintergrund."""
        self.drag = self._placeholder = True
        try:
            W, H, key = self._target(1.0)
            self._request(W, H, key)
        finally:
            self.drag = self._placeholder = False


def same_view(a, b, tol=1e-4):
    """Zwei Bildschlüssel (W, H, R-Bytes, xlim, ylim, Ziehbild) zeigen dieselbe Drehung (gespeicherte ist auf 6 Stellen gerundet).
    Größe und Achsengrenzen egal: das Bild sitzt über seine Ausdehnung in Datenkoordinaten richtig über den Atomen."""
    return a is not None and b is not None and np.allclose(np.frombuffer(a[2]), np.frombuffer(b[2]), atol=tol)


def surface_points(vol: Volume, iso):
    """Orte (Å) der Gitterpunkte mit |ψ| > 0.9·iso, die einen Nachbarn darunter haben (Rand des Lappens) – genügen
    für die Tiefenbereiche je Kachel; gecacht je Isowert."""
    key = ("surf", float(iso))
    cache = vol.__dict__.setdefault("_cache", {})
    if key not in cache:
        inside = np.abs(vol.data) > iso * 0.9
        edge = np.zeros_like(inside)
        for ax_ in range(3):
            for sh in (1, -1):
                edge |= inside & ~np.roll(inside, sh, axis=ax_)
        idx = np.argwhere(edge)
        cache[key] = vol.origin + idx @ vol.axes
        _trim(cache)
    return cache[key]


VOLUMES_MB = 800                                # Gitter samt Gradient im Zwischenspeicher der App (`trim_volumes`)


def trim_volumes(cache, key):
    """Gitter `key` gerade benutzt: es steht jetzt hinten; ältere gehen, sobald alle zusammen VOLUMES_MB überschreiten (die
    letzten acht bleiben, so viele zeigt eine NTO-Seite zugleich). Ein großes Orbital braucht mit Gradient rund 80 MB, wer
    fünfzig durchsah, belegte sonst 4 GB. Weggeworfenes rechnet der Hintergrund bei Bedarf neu."""
    if key in cache:
        cache[key] = cache.pop(key)
    own = [k for k, v in cache.items() if isinstance(v, Volume)]
    size = sum(v.nbytes() for v in {id(cache[k]): cache[k] for k in own}.values())
    for k in own[:-8]:
        if size <= VOLUMES_MB * 2 ** 20:
            break
        size -= cache.pop(k).nbytes()


def _trim(cache, n=12):
    """Punkte nur für die letzten Isowerte behalten (Regler: sonst wächst der Speicher mit jedem Schritt)."""
    for k in list(cache)[:-n]:
        cache.pop(k, None)


def surface_ready(vol: Volume, iso):
    """Alles, was ein Bild dieser Isofläche vorab braucht, ist gerechnet."""
    c = vol.__dict__.get("_cache", {})
    return vol._grad is not None and ("surf", float(iso)) in c and ("sup", float(iso)) in c


def prepare_surface(vol: Volume, iso, step=None):
    """Gradient und Randpunkte einer Isofläche vorab (Hintergrund); step() bricht ab, wenn niemand mehr wartet."""
    for f in (vol.grad, lambda: surface_points(vol, iso), lambda: support_points(vol, iso)):
        if step is not None:
            step()
        f()


def support_points(vol: Volume, iso):
    """Orte (Å) der Gitterpunkte mit |ψ| > iso (für Bildausschnitt und Zuschnitt)."""
    key = ("sup", float(iso))
    cache = vol.__dict__.setdefault("_cache", {})
    if key not in cache:
        idx = np.argwhere(np.abs(vol.data) > iso)
        cache[key] = vol.origin + idx @ vol.axes
        _trim(cache)
    return cache[key]


def make_test_molden(path, orca=False):
    """Testdatei: H2 (STO-3G, R = 1.4 Bohr, σg/σu analytisch normiert) und weit entfernt ein Atom mit je einer
    s-, p-, d-, f-, g-Schale (kugelförmig, eine Primitive), MOs = einzelne AOs. Orthonormal nur, wenn Überlappung,
    Kugelflächenfunktionen und Normierung stimmen. orca: Koeffizienten bezogen auf rohe Primitive, Titel wie orca_2mkl."""
    ex = [3.42525091, 0.62391373, 0.16885540]
    co = [0.15432897, 0.53532814, 0.44463454]
    # Überlappung der beiden 1s (STO-3G) bei R = 1.4 Bohr
    S = 0.0
    for a, ca in zip(ex, co):
        for b, cb in zip(ex, co):
            p = a + b
            S += ca * cb * _prim_norm(a, 0) * _prim_norm(b, 0) * (math.pi / p) ** 1.5 * math.exp(-a * b / p * 1.96)
    g, u = 1 / math.sqrt(2 * (1 + S)), 1 / math.sqrt(2 * (1 - S))
    lines = ["[Molden Format]", "[Title]", " created by orca_2mkl (test)" if orca else " Elucida test", "[Atoms] AU",
             "H     1    1   0.0000000000   0.0000000000   0.0000000000",
             "H     2    1   0.0000000000   0.0000000000   1.4000000000",
             "Ne    3   10  30.0000000000   0.0000000000   0.0000000000", "[GTO]"]

    def shell(t, exps, coefs, l):
        out = [f" {t}   {len(exps)} 1.00"]
        for a, c in zip(exps, coefs):
            out.append(f"  {a:18.10E} {c * (_prim_norm(a, l) if orca else 1.0):18.10E}")
        return out
    for at in (1, 2):
        lines += [f"  {at} 0"] + shell("s", ex, co, 0) + [""]
    lines += ["  3 0"]
    for t, l in (("s", 0), ("p", 1), ("d", 2), ("f", 3), ("g", 4)):
        lines += shell(t, [1.1], [1.0], l)
    lines += ["", "[5D7F]", "[9G]", "[MO]"]
    nao = 2 + 1 + 3 + 5 + 7 + 9
    mos = [({1: g, 2: g}, -0.578, 2.0), ({1: u, 2: -u}, 0.671, 0.0)]
    mos += [({k: 1.0}, 1.0 + 0.1 * k, 0.0) for k in range(3, nao + 1)]
    for c, e, o in mos:
        lines += [" Sym= A", f" Ene= {e:.6f}", " Spin= Alpha", f" Occup= {o:.6f}"]
        lines += [f"{k:5d} {c.get(k, 0.0):14.8f}" for k in range(1, nao + 1)]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
