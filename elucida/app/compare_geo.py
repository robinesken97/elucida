"""elucida/app/compare_geo.py - Rechnungen und Kristallstrukturen einer Verbindung für Vergleiche, ohne ihre Tabs zu bauen.

Gelesen wird wie beim NMR-Stapel direkt aus Projektdatei und Rohdaten; die Funktionen sind dieselben wie in den Tabs (`DFTTab`,
`XRayTab`), nur ohne Oberfläche. Nichts wird geändert."""
from __future__ import annotations

import copy
import io
from pathlib import Path

import numpy as np

from elucida.app import project as PRJ
from elucida.app.i18n import T
from elucida.core import orbitals as ORB
from elucida.tabs import dft as DFT
from elucida.tabs import xray as XRAY

PX = 1100                                                   # Breite eines Orbitalbilds


def _stamp(path):
    try:
        s = Path(path).stat()
        return str(path), s.st_mtime_ns, s.st_size
    except OSError:
        return str(path), 0, 0


def state_of(main, rec, key):
    """Zustand eines Tabs aus der Projektdatei der Verbindung, Pfade aufgelöst (Kopie im Zwischenspeicher, nie ändern)."""
    pf = PRJ.project_file(rec["dir"])
    slot, sig = ("cmpstate", str(rec["dir"]), key), _stamp(pf)
    got = main.extra_cache.get(slot)
    if got is None or got[0] != sig:
        st = (PRJ.read_yaml(Path(pf).read_text(encoding="utf-8")) or {}).get(key) or {}
        for cont, k, _sub in PRJ._path_slots({key: st}):
            v = PRJ._get(cont, k)
            if v and not Path(v).is_absolute():
                cont[k] = str((Path(rec["dir"]) / v).resolve())
        got = main.extra_cache[slot] = sig, st
    return got[1]


class DFTReader(DFT.FileReader):
    """Der DFT-Tab einer anderen Verbindung, nur zum Lesen: seine Funktionen mit ihrem Zustand."""

    def __init__(self, main, st):
        super().__init__(**copy.deepcopy(st))
        self.st = {**DFT.DFTTab.DEFAULT_STATE, **self.st}
        self.extra, self.notes = main.extra_cache, []

    def __getattr__(self, name):
        f = DFT.DFTTab.__dict__.get(name) if not name.startswith("__") else None
        if f is None or isinstance(f, property):
            raise AttributeError(name)
        return f.__get__(self) if hasattr(f, "__get__") else f

    def cache(self, key, fn):
        files = tuple(_stamp(v) for v in key if isinstance(v, str) and ("/" in v or "\\" in v))
        slot = ("cmpdft", files) + tuple(key)
        if slot not in self.extra:
            self.extra[slot] = fn()
        return self.extra[slot]

    def add_note(self, text):
        self.notes.append(text)

    def unreadable(self, p, ex):
        self.add_note(T("skip_item", f=Path(p).name, e=str(ex)))

    def note_unreadable(self, p, ex):
        self.unreadable(p, ex)


def dft(main, rec):
    return DFTReader(main, state_of(main, rec, "dft"))


def entry_of(reader, uid):
    es = reader.st.get("entries") or []
    return next((e for e in es if (e.get("uid") or e["file"]) == uid), None)


def orbital_picture(main, rec, uid, which):
    """Bild des HOMO oder LUMO, wie der DFT-Tab der Verbindung es zeigt (Ansicht, Isowert, Farben) -> (Bilddaten, Text zum Isowert)
    oder None, wenn dieses Orbital dort nicht geladen ist. Nur geladene Orbitale: nichts wird gerechnet."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    r = dft(main, rec)
    e = entry_of(r, uid)
    for k, item in enumerate((e or {}).get("orbitals") or []):
        if not Path(item["file"]).exists() or r.orb_name(e, item).split(" ")[0] != which:
            continue

        def make():
            mol, o = r.molecule(e, False), r.opts(e, False, orb=k)
            bo = r.bond_orders(e)
            if bo is not None:
                mol.bonds = sorted(bo)
                mol._fragments()
                o["bond_orders"] = bo
            o.update(bg="transparent", labels=False)
            cfg = copy.deepcopy(main_cfg(r))
            fig = Figure(figsize=cfg["figsize_in"], dpi=PX / cfg["figsize_in"][0])
            FigureCanvasAgg(fig)
            XRAY.XrayFigure(cfg, mol, r.view_of(e, mol), o, {}, fig, zoom=e.get("zoom", 1.0))
            return dict(rgba=cropped(fig), pdf=None, clip=None, photo=True), iso_text(r)
        look = repr(sorted((n, v) for n, v in r.st.items() if isinstance(v, (str, int, float, bool)))) + repr(
            (e.get("view"), e.get("zoom"), k))
        return r.cache(("orbpic", item["file"], e["file"], which, item.get("idx"), item.get("mo"), look), make)
    return None


def main_cfg(_r):
    from elucida.core import uvvis as core
    cfg = copy.deepcopy(core.DEFAULTS)
    cfg.update(figsize_in=[4.0, 4.0], _base_dir=".", output="orbital.png")
    return cfg


def cropped(fig):
    from PIL import Image
    s = io.BytesIO()
    fig.savefig(s, format="png", transparent=True, dpi=fig.dpi)
    s.seek(0)
    a = np.asarray(Image.open(s).convert("RGBA")).copy()
    y, x = np.nonzero(a[:, :, 3])
    return a[y.min():y.max() + 1, x.min():x.max() + 1].copy() if len(x) else a


def iso_text(r):
    """Isowert wie in der Unterschrift des DFT-Tabs (`DFTTab.orbital_caption`)."""
    if r.st.get("orb_iso_mode", "frac") == "abs":
        return f"isovalue ±{r.st.get('orb_abs', ORB.ISO_ABS):g} a.u."
    return f"isosurface enclosing {r.st.get('orb_frac', ORB.ISO_FRACTION):g}% of the orbital density"




# ============================================================================ Molekülgeometrien (Überlagerung)
MIN_HEAVY = 4                                               # kleinere Teilchen (Lösungsmittel, Ionen) stehen nicht zur Wahl


def sources(main, rec):
    """Strukturen einer Verbindung aus Kristall und Rechnung -> [dict(id, kind „xray“/„dft“, name)]; öffnet keine Messdatei."""
    out = [dict(id=f"x:{e.get('name') or ''}:{e.get('block') or ''}", kind="xray", name=e.get("name") or e.get("block") or "", e=e)
           for e in state_of(main, rec, "xray").get("entries") or [] if e.get("file")]
    return out + [dict(id=f"d:{e.get('uid') or e['file']}", kind="dft", name=e.get("name") or Path(e["file"]).stem, e=e)
                  for e in state_of(main, rec, "dft").get("entries") or [] if e.get("file")]


def geometry(main, rec, src):
    """Struktur einer Quelle -> dict(mol, parts [Atomnummern je Teilchen mit ≥ MIN_HEAVY Nicht-H-Atomen], view oder None, level, disorder,
    truncated). Fehlordnung: nur die Hauptlage. ValueError mit Text, wenn die Datei fehlt oder nicht lesbar ist."""
    e = src["e"]
    if not Path(e["file"]).exists():
        raise ValueError(T("cmp_geo_gone", f=Path(e["file"]).name))
    slot = ("cmpgeo", _stamp(e["file"]), src["id"])

    def read():
        if src["kind"] == "xray":
            b = next((b for b in XRAY.structure_blocks(e["file"]) if b.name == e.get("block")), None)
            if b is None:
                raise ValueError(T("cmp_geo_gone", f=Path(e["file"]).name))
            S = XRAY.Structure(b)
            mol = XRAY.Molecule(S, "main")
            level, parts = "", bool(S.parts())
        else:
            from elucida.tabs import dft_pages as PG
            r = dft(main, rec)
            mol = r.molecule(e, False)
            if mol is None:
                raise ValueError("; ".join(r.notes) or Path(e["file"]).name)
            level, parts = PG.level_of_theory(r.calc_of(e)), False
        big = [f["atoms"] for f in mol.fragments if sum(mol.atoms[k]["el"] not in ("H", "D") for k in f["atoms"]) >= MIN_HEAVY]
        return dict(mol=mol, parts=big, level=level, disorder=parts, truncated=bool(mol.truncated))
    got = main.extra_cache.get(slot)
    if got is None:
        got = main.extra_cache[slot] = read()
    v = e.get("view")
    return dict(got, view=np.array(v, float).reshape(3, 3) if v and len(v) == 9 else None)


def particle(geo, k):
    """Teilchen k einer Struktur für `core.superpose`: els, xyz, bonds, labels."""
    mol, idx = geo["mol"], sorted(geo["parts"][k])
    pos = {a: i for i, a in enumerate(idx)}
    return dict(els=[mol.atoms[a]["el"] for a in idx], xyz=np.array([mol.atoms[a]["xyz"] for a in idx], float),
                bonds=[(pos[a], pos[b]) for a, b in mol.bonds if a in pos and b in pos], labels=[mol.atoms[a]["label"] for a in idx],
                disorder=any(mol.atoms[a].get("part") for a in idx))
