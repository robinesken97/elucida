"""
elucida/app/project.py - Projektordner: Zustand aller Tabs in einer Datei, Eingabedateien als Kopie.

<Projekt>/                (seit 2.1; Ordner entstehen erst, wenn etwas hineinkommt)
    project.elucida    Zustand (YAML), Pfade relativ zum Projektordner (bis 2.0: project.uvvis, weiter lesbar)
    SI/                Word-Dateien und SI-Texte (<Name>_SI.docx, _methods.txt …)
    figures/           Abbildungen (<Name>_CV.pdf/.svg/.png …), werden beim Export überschrieben
    tables/            Tabellen und Datendateien (CSV, Excel, xyz, EasySpin-Text)
    data/<Analytik>/   Messdaten je Tab (nmr, ir, hrms, uvvis, cv, sec, epr, xray, dft …)
    structures/        ChemDraw-Strukturen (mit gleichnamigen Exporten), Schemata, Fotos
    .elucida/          Zwischenbilder für Word, Cache, Sicherung (versteckt)

Alte Projekte (data/, images/, exports/) bleiben lesbar: gespeicherte Pfade gelten weiter, nur neue Dateien und Exporte
kommen in die neue Struktur. project.uvvis wird gelesen; beim ersten Speichern entsteht project.elucida und die alte
Datei wandert als Sicherung nach .elucida/project.uvvis.old.
"""
from __future__ import annotations

import copy
import errno
import hashlib
import os
import pickle
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

import yaml

from elucida.core import yamlio as YAMLIO
from elucida import replace_file

PROJECT_FILE = "project.elucida"
OLD_PROJECT_FILES = ("project.uvvis",)          # bis 2.0 (UVVisTool/Spectravolt/Elucida 2.0): lesen, nie schreiben
FORMAT_VERSION = 1
STRUCTURES = "structures"
SI_DIR, FIGURES, TABLES, WORK = "SI", "figures", "tables", ".elucida"
QUICK_NAME = "Einzelauswertungen"                             # internes Projekt der Schnellauswertung (Datenordner)
# Unterordner von data/ je Tab (Schlüssel = STATE_KEY, ε-Tab „eps“)
DATA_SUB = {"eps": "uvvis", "overlay": "overlay", "uvkin": "uvvis-kinetics", "fluorescence": "fluorescence", "cv": "cv", "sec": "sec",
            "hcell": "hcell", "epr": "epr", "irms": "ir", "hrms": "hrms", "nmr": "nmr", "xray": "xray", "dft": "dft", "syn": "synthesis",
            "other": "other", "hplc": "hplc", "thermal": "thermal"}
# Teil der Exportnamen je Tab: <Verbindung>_<Label>.*
EXPORT_LABEL = {"eps": "UV-Vis", "overlay": "Overlay", "uvkin": "UV-Vis-kinetics", "fluorescence": "Fluorescence", "cv": "CV", "sec": "SEC",
                "hcell": "H-Cell", "epr": "EPR", "irms": "IR", "hrms": "HRMS", "nmr": "NMR", "xray": "X-ray", "dft": "DFT",
                "syn": "Synthesis", "other": "Figure", "hplc": "Analysis"}
FIGURE_EXT = {".pdf", ".svg", ".png", ".tif", ".tiff", ".jpg", ".jpeg", ".emf", ".eps"}
SI_SUFFIXES = ("_SI.pdf", "_SI.txt", "_methods.txt", "_captions.txt", "_NMR.txt")


def data_sub(key) -> str:
    """Ziel für Messdaten eines Tabs, z. B. „data/cv“ (für import_file)."""
    return "data/" + DATA_SUB.get(key, key)


def project_file(project_dir) -> Path:
    """Projektdatei eines Ordners: project.elucida, sonst die alte project.uvvis, sonst der neue Name (zum Anlegen)."""
    pdir = Path(project_dir)
    for name in (PROJECT_FILE,) + OLD_PROJECT_FILES:
        if (pdir / name).exists():
            return pdir / name
    return pdir / PROJECT_FILE


def is_project(path) -> Path | None:
    """Projektordner oder Projektdatei (project.elucida, alt project.uvvis) -> Projektordner, sonst None."""
    p = Path(path)
    if p.is_file() and p.name in (PROJECT_FILE,) + OLD_PROJECT_FILES:
        return p.parent
    if p.is_dir() and any((p / n).exists() for n in (PROJECT_FILE,) + OLD_PROJECT_FILES):
        return p
    return None


def _path_slots(state):
    """Alle Stellen im Zustand, an denen ein Dateipfad steht: (Container, Schlüssel, Unterordner)."""
    slots = []
    eps = state.get("eps") or {}
    files = eps.get("files") or []
    for i in range(len(files)):
        slots.append((files, i, data_sub("eps")))
    for st in (eps.get("series") or {}).values():
        slots += [(st, "structure", STRUCTURES), (st, "photo", STRUCTURES)]
    ov = state.get("overlay") or {}
    for e in ov.get("entries") or []:
        slots.append((e, "file", data_sub("overlay")))
        slots.append((e, "structure", STRUCTURES))
        files = e.get("files") or []                  # SEC-Serie: eine Datei je Spektrum
        slots += [(files, i, data_sub("overlay")) for i in range(len(files))]
        for src in e.get("sources") or []:            # kombinierte TD-DFT-Einträge
            slots.append((src, "file", data_sub("overlay")))
    for it in ((ov.get("nto") or {}).get("items") or {}).values():   # NTO-Dateien je Zustand (Paket B 1.2.0)
        slots.append((it, "file", data_sub("overlay")))
        files = it.get("files") or []
        slots += [(files, i, data_sub("overlay")) for i in range(len(files))]
    slots.append((ov, "structure", STRUCTURES))
    for e in (state.get("cv") or {}).get("files") or []:
        slots.append((e, "file", data_sub("cv")))
        slots.append((e, "structure", STRUCTURES))
    sec = state.get("sec") or {}
    specs = sec.get("spec_files") or []
    slots += [(specs, i, data_sub("sec")) for i in range(len(specs))]
    slots.append((sec, "dta", data_sub("sec")))
    for e in (state.get("hcell") or {}).get("entries") or []:   # je Messung eigener Ordner, Schrittdateien darunter
        sub = e.get("sub") or data_sub("hcell")
        steps = e.get("steps") or []
        slots += [(e, "file", sub)] + [(steps, i, sub + "/CHARGE_DISCHARGE") for i in range(len(steps))]
    for e in ((state.get("hcell") or {}).get("el") or {}).get("entries") or []:   # Elektrolyse und ihre Blindkurve
        slots += [(e, k, data_sub("hcell") + "/electrolysis") for k in ("file", "blank")]
    for e in (state.get("epr") or {}).get("entries") or []:
        slots += [(e, "file", data_sub("epr")), (e, "params", data_sub("epr"))]
    ecalc = (state.get("epr") or {}).get("calc")           # Rechnung für Spindichte/Hyperfein (Gaussian, Molden/Cube)
    if isinstance(ecalc, dict):
        slots += [(ecalc, "file", data_sub("epr")), (ecalc, "orb", data_sub("epr"))]
    slots.append((state.get("compound") or {}, "structure", STRUCTURES))
    ir = state.get("irms") or {}
    slots += [(ir, k, data_sub("irms")) for k in ("ir_file", "ir_pdf", "ir_doc", "ms_file", "ms_raw", "irc_file", "ram_file", "ea_doc")]
    slots.append((ir.get("ram_bg") or {}, "file", data_sub("irms")))     # Leerwert des Raman-Spektrums
    for e in (state.get("hplc") or {}).get("entries") or []:   # Chromatogramme und Berichte, TGA/DSC
        slots.append((e, "file", data_sub("thermal" if e.get("kind") in ("tga", "dsc") else "hplc")))
    hr = state.get("hrms") or {}
    slots += [(hr, "ms_file", data_sub("hrms")), (hr, "ms_raw", data_sub("hrms"))]
    for e in (state.get("xray") or {}).get("entries") or []:
        slots.append((e, "file", data_sub("xray")))
        if e.get("calc"):                                    # berechnete Geometrie zum Vergleich (Stufe 3)
            slots.append((e["calc"], "file", data_sub("xray")))
        if isinstance(e.get("pxrd"), dict):                  # gemessenes Pulverdiffraktogramm (1.2.0)
            slots.append((e["pxrd"], "file", data_sub("xray")))
    for e in (state.get("dft") or {}).get("entries") or []:
        slots.append((e, "file", data_sub("dft")))
        slots.append((e, "molden", data_sub("dft")))         # Orbitale: Molden-Datei der Rechnung
        slots += [(o, "file", data_sub("dft")) for o in e.get("orbitals") or []]   # je Orbital Cube oder Molden
    prof = (state.get("dft") or {}).get("profile") or {}
    slots += [(prof, "composition", STRUCTURES), (prof, "composition_off", STRUCTURES)]   # auch die beiseite gelegte Fläche
    for asset in (prof.get("composition_assets") or {}).values():
        source = (asset.get("orbital") or {}).get("source") or {}
        slots.append((source, "file", data_sub("dft")))
    for species in (prof.get("species") or {}).values():
        slots.append((species, "structure", STRUCTURES))
    for annotation in prof.get("annotations") or []:
        if annotation.get("kind") == "structure":
            slots.append((annotation, "structure", STRUCTURES))
        elif annotation.get("kind") == "orbital":
            source = (annotation.get("orbital") or {}).get("source") or {}
            slots.append((source, "file", data_sub("dft")))
    sp = prof.get("sp") or []                                   # Einzelpunkte des Energieprofils
    slots += [(sp, i, data_sub("dft")) for i in range(len(sp))]
    for d in prof.get("irc") or []:                             # IRC: Ausgabe + Trajektorie
        slots += [(d, "file", data_sub("dft")), (d, "trj", data_sub("dft"))]
    comp = (state.get("dft") or {}).get("composite")            # zusammengesetzte Energien: Anlagen und ihre Zuordnung
    if isinstance(comp, dict):
        cf = comp.get("files") or []
        slots += [(cf, i, data_sub("dft")) for i in range(len(cf))]
        for spec in (comp.get("species") or {}).values():
            slots += [(spec["files"], role, data_sub("dft")) for role, f in (spec.get("files") or {}).items() if f not in ("", "own")]
    nf = ((state.get("dft") or {}).get("nics") or {}).get("files") or []
    slots += [(nf, i, data_sub("dft")) for i in range(len(nf))]
    acid = (state.get("dft") or {}).get("acid")                 # ACID (1.2.0): AICD-Dateien im Ordner der Rechnung
    if isinstance(acid, dict):
        aicd = data_sub("dft") + "/" + (Path(acid.get("inc") or acid.get("mol") or "AICD").parent.name or "AICD")
        slots += [(acid, "log", data_sub("dft")), (acid, "cube", data_sub("dft")),
                  (acid, "inc", aicd), (acid, "mol", aicd)]
    nbo = (state.get("dft") or {}).get("nbo")                   # NBO (1.2.0): Ausgabe + NRT-CML, gewählte Datei
    if isinstance(nbo, dict):
        for f in nbo.get("files") or []:
            slots += [(f, "file", data_sub("dft")), (f, "cml", data_sub("dft"))]
        slots.append((nbo, "current", data_sub("dft")))
    for e in (state.get("other") or {}).get("entries") or []:   # Tab „Weitere“ (fremde Abbildungen)
        slots.append((e, "file", data_sub("other")))
    slots.append((state.get("nmr") or {}, "structure", STRUCTURES))
    slots.append((state.get("syn") or {}, "scheme", STRUCTURES))
    for e in (state.get("nmr") or {}).get("spectra") or []:
        slots += [(e, "file", data_sub("nmr")), (e, "bruker", data_sub("nmr")), (e, "mnova_doc", data_sub("nmr") + "/mnova")]
    for r in (state.get("nmr") or {}).get("raw") or []:      # TopSpin-Experimente, nach Art sortiert
        slots.append((r, "path", data_sub("nmr") + "/" + (r.get("kind") or "other")))
    slots.append(((state.get("nmr") or {}).get("dosy") or {}, "ser", data_sub("nmr") + "/DOSY"))
    mn = (state.get("nmr") or {}).get("mnova") or []          # Mnova-Dokumente
    slots += [(mn, i, data_sub("nmr") + "/mnova") for i in range(len(mn))]
    for e in (state.get("uvkin") or {}).get("entries") or []:   # UV-Vis-Kinetik: eine Datei je Zeile
        slots.append((e, "file", data_sub("uvkin")))
    fl = state.get("fluo") or {}
    slots += [(fl, "abs_file", data_sub("fluorescence")), (fl, "em_file", data_sub("fluorescence")),
              (fl, "esd_file", data_sub("fluorescence")), (fl, "exc_file", data_sub("fluorescence")),
              (fl, "decay_file", data_sub("fluorescence")), (fl, "irf_file", data_sub("fluorescence")),
              (fl, "structure", STRUCTURES), (fl, "photo_day", STRUCTURES), (fl, "photo_uv", STRUCTURES)]
    for r in [r for w in "xs" for r in (fl.get("qy") or {}).get(w) or []]:      # Quantenausbeute: Verdünnungsreihen
        slots += [(r, "em_file", data_sub("fluorescence")), (r, "abs_file", data_sub("fluorescence"))]
    return slots


def _get(cont, key):
    try:
        return cont[key]
    except (KeyError, IndexError, TypeError):
        return None


def _digest(p: Path):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


WRITTEN = {}                   # Projektordner -> Prüfsumme der Projektdatei, wie dieses Programm sie zuletzt schrieb


def _disk_key(project_dir):
    return os.path.normcase(str(Path(project_dir).resolve()))


def signature(project_dir):
    """Prüfsumme der Projektdatei auf der Platte; None ohne Datei."""
    try:
        return _digest(project_file(project_dir))
    except FileNotFoundError:
        return None


def changed_outside(project_dir, seen):
    """Projektdatei seit dem Öffnen (Prüfsumme `seen`) bzw. dem letzten eigenen Speichern von anderer Seite geändert?
    (zweites Elucida, anderer Rechner über OneDrive). Eine fehlende Datei zählt nicht: nichts zu verlieren."""
    now = signature(project_dir)
    return now is not None and now not in (seen, WRITTEN.get(_disk_key(project_dir)))


def side_file(project_dir) -> Path:
    """Freier Name in .elucida/ für eine zweite Fassung der Projektdatei (project.elucida.<Zeit>.bak)."""
    d, stamp, i = work_dir(project_dir), time.strftime("%Y%m%d-%H%M%S"), 1
    while (d / f"{PROJECT_FILE}.{stamp}{'' if i == 1 else f'_{i}'}.bak").exists():
        i += 1
    return d / f"{PROJECT_FILE}.{stamp}{'' if i == 1 else f'_{i}'}.bak"


def save(project_dir, state, side=None) -> dict:
    """Kopiert alle referenzierten Dateien in den Projektordner und schreibt project.elucida (alte project.uvvis
    danach als Sicherung nach .elucida/project.uvvis.old). side: Zustand nur in diese Datei, project.elucida bleibt.
    Gibt den Zustand mit absoluten Pfaden auf die Kopien zurück."""
    pdir = Path(project_dir).resolve()
    pdir.mkdir(parents=True, exist_ok=True)
    abs_state = copy.deepcopy(state)
    inside = os.path.normcase(str(pdir) + os.sep)
    copied, seen = {}, {}                              # Quelle -> Ziel (gleiche Datei nur einmal)
    for cont, key, sub in _path_slots(abs_state):
        src = _get(cont, key)
        if not src:
            continue
        near = real(src, seen)                         # meist schon im Projekt: jeden Ordner nur einmal auflösen
        if os.path.normcase(near).startswith(inside):
            if os.path.exists(near):
                cont[key] = near
            continue
        src = Path(src).resolve()
        if not src.exists():
            continue
        if pdir in src.parents:                        # liegt schon im Projekt
            cont[key] = str(src)
            continue
        if str(src) not in copied:
            copied[str(src)] = str(_copy_unique(src, pdir / sub))
            # zur CDXML gehörige ChemDraw-Exporte (gleicher Name) mitnehmen
            sibs = {".cdxml": (".svg", ".pdf", ".png", ".tif", ".tiff", ".cdx", ".emf"),
                    ".dsc": (".dta", ".ygf", ".xml"), ".dta": (".dsc", ".ygf", ".xml"),   # Bruker BES3T
                    ".par": (".spc",), ".spc": (".par",)}                                         # Bruker WinEPR
            if src.suffix.lower() in sibs:
                target = Path(copied[str(src)])
                for sib in src.parent.glob(src.stem + ".*"):
                    if sib.stem == src.stem and sib.suffix.lower() in sibs[src.suffix.lower()]:
                        shutil.copy2(sib, target.with_suffix(sib.suffix))
                if src.suffix.lower() == '.cdxml':
                    meta = src.with_suffix('.elucida-drawing.json')
                    if meta.exists():
                        shutil.copy2(meta, target.with_suffix('.elucida-drawing.json'))
        cont[key] = copied[str(src)]
    rel_state = copy.deepcopy(abs_state)
    for cont, key, _ in _path_slots(rel_state):
        v = str(_get(cont, key) or "")
        if os.path.normcase(v).startswith(inside) and ".." not in v:
            cont[key] = Path(v[len(inside):]).as_posix()
    rel_state["format_version"] = FORMAT_VERSION
    text = YAMLIO.dump(rel_state, allow_unicode=True, sort_keys=False)
    if side is not None:
        Path(side).write_text(text, encoding="utf-8")
        return abs_state
    tmp = pdir / (PROJECT_FILE + ".tmp")               # atomar: Abbruch beim Schreiben lässt die alte Datei stehen
    tmp.write_text(text, encoding="utf-8")
    sig = _digest(tmp)
    replace_file(tmp, pdir / PROJECT_FILE)
    WRITTEN[_disk_key(pdir)] = sig
    for name in OLD_PROJECT_FILES:                     # alter Name: nicht zwei Projektdateien nebeneinander
        if (pdir / name).exists():
            os.replace(pdir / name, work_dir(pdir) / (name + ".old"))
    return abs_state


BRUKER_D_FILES = ("analysis.baf", "analysis.sqlite")      # aus einem .d-Ordner nur das, was gelesen wird
# Bruker-NMR-Experiment (TopSpin): ganzer Ordner (FID/ser, pdata …, Nutzerwunsch seit 2.1); gleich = diese Dateien
NMR_SAME_FILES = ("acqus", "acqu2s", "fid", "ser", "pulseprogram")


def _tree_digest(d: Path, names=None):
    """Inhalt eines Messordners (alle Dateien samt pdata bzw. nur names) -> Prüfsumme."""
    files = [d / n for n in names] if names else sorted(f for f in d.rglob("*") if f.is_file())
    return [(f.relative_to(d).as_posix(), _digest(f)) for f in files]


def to_trash(path) -> bool:
    """Datei oder Ordner in den Papierkorb; False: ging nicht (offen, Laufwerk ohne Papierkorb), dann unverändert."""
    from PySide6.QtCore import QFile
    return bool(QFile.moveToTrash(str(path)))


def move_folder(src, dst):
    """Ordner ganz oder gar nicht verschieben (dst darf nicht existieren). Umbenennen; nur auf ein anderes Laufwerk
    kopieren, die Kopie prüfen und das Original in den Papierkorb legen. Scheitert etwas (Datei offen, kein
    Papierkorb): OSError, und der Ordner liegt wie vorher an seinem Platz (nie shutil.move, das löscht einzeln)."""
    src, dst = Path(src), Path(dst)
    try:
        return os.rename(src, dst)
    except OSError as e:
        if e.errno != errno.EXDEV and getattr(e, "winerror", None) != 17:        # 17: ERROR_NOT_SAME_DEVICE
            raise
    from elucida.app.i18n import T
    try:
        shutil.copytree(src, dst)
        tree = _tree_digest(dst)
        if _tree_digest(src) != tree:
            raise OSError(T("move_copy_differs", p=src))
    except Exception:                                  # das Original ist unberührt: nur die eigene Kopie wieder weg
        shutil.rmtree(dst, ignore_errors=True)
        raise
    if to_trash(src):
        return None
    if not src.exists() or _tree_digest(src) != tree:  # Papierkorb nur zum Teil gelungen: die Kopie ist jetzt das Ganze
        raise OSError(T("move_half", p=src, dst=dst))
    shutil.rmtree(dst, ignore_errors=True)
    raise OSError(T("move_no_trash", p=src))


def _copy_dir(src: Path, dest_dir: Path, name=None) -> Path:
    """Messordner übernehmen: bei Bruker .d nur die gelesenen Dateien (Rohdaten + Index), NMR-Experimente ganz."""
    names = [n for n in BRUKER_D_FILES if (src / n).exists()] if src.suffix.lower() == ".d" else None
    same = names
    if names is None and (src / "acqus").is_file():
        same = [n for n in NMR_SAME_FILES if (src / n).exists()]
    base = Path(name or src.name)
    target, n = dest_dir / base.name, 2
    while target.exists() or _reclaimed(src, target, lambda old: old.is_dir() and _tree_digest(old, names) == _tree_digest(src, names)):
        if same and target.exists() and all((target / x).exists() and (target / x).stat().st_size == (src / x).stat().st_size
                        for x in same) and (_tree_digest(target, names) == _tree_digest(src, names)):
            return target                              # derselbe Messordner ist schon da
        target = dest_dir / f"{base.stem}_{n}{base.suffix}"
        n += 1
    if names:
        target.mkdir(parents=True)
        for x in names:
            shutil.copy2(src / x, target / x)
    else:
        shutil.copytree(src, target)
    return target


def _same_file(a: Path, b: Path) -> bool:
    return a.is_file() and a.stat().st_size == b.stat().st_size and _digest(a) == _digest(b)


def _reclaimed(src, target, same) -> bool:
    """Name gehört einer entfernten Datei (bis zum Schließen in .elucida/removed): dieselbe Datei kommt zurück an ihren Platz,
    eine andere bekommt einen neuen Namen. -> True, wenn der Name vergeben ist."""
    from elucida.app import removal as RM
    old = RM.stored(target)
    if old is not None and same(old):
        try:
            RM.fetch(target)
        except OSError:
            pass                                       # gesperrt: neu kopieren, unter neuem Namen
    return old is not None


def _copy_unique(src: Path, dest_dir: Path, name=None) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        return _copy_dir(src, dest_dir, name)
    target = dest_dir / src.name
    n = 2
    while target.exists() or _reclaimed(src, target, lambda old: _same_file(old, src)):
        if target.exists() and _same_file(target, src):
            return target                              # identische Datei bereits vorhanden
        target = dest_dir / f"{src.stem}_{n}{src.suffix}"
        n += 1
    shutil.copy2(src, target)
    return target


def import_group(project_dir, srcs, sub) -> list:
    """Zusammengehörige Dateien (gleicher Stamm, z. B. BES3T .dsc/.DTA/.YGF/.xml) unter einem gemeinsamen freien Stamm
    übernehmen – einzeln umbenannt passten Beschreibung und Daten sonst nicht mehr zusammen. -> Zielpfade."""
    pdir = Path(project_dir).resolve()
    srcs = [Path(s).resolve() for s in srcs]
    if all(pdir == s.parent or pdir in s.parents for s in srcs):
        return [str(s) for s in srcs]
    dest_dir = pdir / sub
    dest_dir.mkdir(parents=True, exist_ok=True)

    same = _same_file
    from elucida.app import removal as RM
    base, stem, n = srcs[0].stem, srcs[0].stem, 2
    while True:
        # Groß-/Kleinschreibung egal (same.DSC neben same.dsc: der Leser nähme die falsche); frei nur, wenn jede
        # vorhandene Datei dieses Stamms gleich einer der neuen ist (keine fremden Partner wie alte .YGF)
        want = {(stem + s.suffix).lower(): s for s in srcs}
        have = {q.name.lower(): q for q in dest_dir.iterdir() if q.stem.lower() == stem.lower()}
        old = {k: RM.stored(dest_dir / (stem + s.suffix)) for k, s in want.items() if k not in have}   # entfernt, Name belegt
        old = {k: q for k, q in old.items() if q is not None}
        if all(k in want and same(q, want[k]) for k, q in {**have, **old}.items()):
            if old:
                RM.fetch(dest_dir / next(iter(old.values())).name)
                have = {q.name.lower(): q for q in dest_dir.iterdir() if q.stem.lower() == stem.lower()}
            break
        stem, n = f"{base}_{n}", n + 1
    targets = []
    for s in srcs:
        t = have.get((stem + s.suffix).lower())
        if t is None:
            t = dest_dir / (stem + s.suffix)
            shutil.copy2(s, t)
        targets.append(t)
    return [str(t) for t in targets]


_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)


def read_yaml(text):
    """Wie yaml.safe_load, mit dem C-Leser (libyaml), wenn vorhanden: dieselben Daten, Projektdateien ~10× schneller
    gelesen (Startbildschirm und Projektseite lesen jede Projektdatei). Derselbe Text wird nur einmal gelesen (Schlüssel
    ist der Inhalt, nicht Datei oder Uhrzeit: nie veraltet); jeder Aufruf bekommt eine eigene Kopie."""
    return _remember(("yaml", text), lambda: yaml.load(text, Loader=_LOADER))


_SEEN, _SEEN_MAX, _SEEN_LOCK = {}, 32e6, threading.Lock()  # zuletzt gelesene Projektdateien (gepickelt), älteste zuerst;
                                                           # zusammen höchstens so viele Bytes


def _remember(key, make):
    with _SEEN_LOCK:
        raw = _SEEN.pop(key, None)
        if raw is not None:
            _SEEN[key] = raw
    if raw is not None:
        return pickle.loads(raw)
    val = make()
    raw = pickle.dumps(val, pickle.HIGHEST_PROTOCOL)
    with _SEEN_LOCK:
        _SEEN[key] = raw
        n = sum(map(len, _SEEN.values()))
        while n > _SEEN_MAX and _SEEN:
            n -= len(_SEEN.pop(next(iter(_SEEN))))
    return val


def real(path, seen) -> str:
    """Wie `str(path.resolve())`, aber jeden Ordner nur einmal auflösen (`seen` gilt für einen Aufruf): eine Verbindung nennt
    viele Dateien in wenigen Ordnern, und Windows braucht je Auflösung rund 1 ms (30 Verbindungen: 3 s)."""
    p = Path(path)
    if p.name in ("", ".."):
        return str(p.resolve())
    if p.parent not in seen:
        links = set()
        try:                                             # Verknüpfungen aus einer Auflistung statt einer Abfrage je Datei
            with os.scandir(p.parent) as it:
                links = {os.path.normcase(e.name) for e in it if e.is_symlink()}
        except OSError:
            pass
        seen[p.parent] = p.parent.resolve(), links
    folder, links = seen[p.parent]
    return str(p.resolve() if os.path.normcase(p.name) in links else folder / p.name)


def load(project_dir) -> dict:
    """Projektdatei lesen (project.elucida oder alte project.uvvis), relative Pfade auf den Projektordner beziehen."""
    pdir = Path(project_dir).resolve()
    text = project_file(pdir).read_text(encoding="utf-8")

    def make():
        state, seen = yaml.load(text, Loader=_LOADER) or {}, {}
        for cont, key, _ in _path_slots(state):
            v = _get(cont, key)
            if v and not Path(v).is_absolute():
                cont[key] = real(pdir / v, seen)
        return state
    return _remember(("load", str(pdir), text), make)


def missing_files(state) -> list:
    return [_get(c, k) for c, k, _ in _path_slots(state) if _get(c, k) and not Path(_get(c, k)).exists()]


def is_temporary(p):
    """Datei im Temp-Ordner des Systems (Ablegen aus Packprogramm oder Outlook): kann gleich wieder verschwinden."""
    try:
        return Path(tempfile.gettempdir()).resolve() in Path(p).resolve().parents
    except OSError:
        return False


def import_file(project_dir, src, sub, name=None) -> str:
    """Datei ins Projekt übernehmen (Kopie nach data/ bzw. images/), falls sie nicht schon darin liegt.
    Bei CDXML werden gleichnamige ChemDraw-Exporte (SVG/PDF/PNG/TIFF) mitkopiert. name: Zielname eines Ordners
    (NMR-Experimente: <Datensatz>_<Nummer>, sonst hießen alle „10“, „11“ …)."""
    pdir = Path(project_dir).resolve()
    src = Path(src).resolve()
    if pdir == src.parent or pdir in src.parents:
        return str(src)
    dest_dir = pdir / sub
    dest_dir.mkdir(parents=True, exist_ok=True)
    target = _copy_unique(src, dest_dir, name)
    if src.suffix.lower() in (".out", ".log") and src.with_suffix(".xyz").is_file():   # ORCA: Endgeometrie, 14 Stellen
        shutil.copy2(src.with_suffix(".xyz"), target.with_suffix(".xyz"))
    if src.suffix.lower() in (".out", ".log"):         # Eingabedatei (ACS: je Rechnung verlangt), nie überschreiben
        for x in (".inp", ".gjf", ".com"):
            if src.with_suffix(x).is_file() and not target.with_suffix(x).exists():
                shutil.copy2(src.with_suffix(x), target.with_suffix(x))
    if src.suffix.lower() == ".cdxml":
        for sib in src.parent.glob(src.stem + ".*"):
            if sib.stem == src.stem and sib.suffix.lower() in (".svg", ".pdf", ".png", ".tif", ".tiff", ".cdx", ".emf"):
                shutil.copy2(sib, target.with_suffix(sib.suffix))
        meta = src.with_suffix('.elucida-drawing.json')
        if meta.exists():
            shutil.copy2(meta, target.with_suffix('.elucida-drawing.json'))
    return str(target)


def write(project_dir, state):
    """Zustand speichern (automatisch). Dateien außerhalb des Projekts werden dabei noch übernommen."""
    return save(project_dir, state)


def create(project_dir):
    """Projektordner anlegen bzw. einen vorhandenen Ordner zum Projekt machen (Unterordner erst bei Bedarf)."""
    pdir = Path(project_dir).resolve()
    pdir.mkdir(parents=True, exist_ok=True)
    if not is_project(pdir):
        save(pdir, {})
    return pdir


def backup(project_dir):
    """Sicherung vor dem Öffnen: .elucida/project.elucida.bak (bzw. project.uvvis.bak bei alten Projekten)."""
    pf = project_file(project_dir)
    try:
        ok = isinstance(read_yaml(pf.read_text(encoding="utf-8")), dict)
    except (OSError, ValueError, yaml.YAMLError):
        ok = False
    if ok:                                             # leere/kaputte Datei nie über die letzte gute Sicherung
        shutil.copy2(pf, work_dir(project_dir) / (pf.name + ".bak"))


def _hide(d: Path):
    """Ordner unter Windows verstecken (unter macOS/Linux reicht der Punkt am Anfang)."""
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(d), 0x02)       # FILE_ATTRIBUTE_HIDDEN
        except Exception:
            pass


def work_dir(project_dir, *parts) -> Path:
    """Arbeitsordner .elucida/… (Zwischenbilder für Word, Cache, Sicherung); nichts für den Nutzer."""
    root = Path(project_dir) / WORK
    if not root.exists():
        root.mkdir(parents=True)
        _hide(root)
    d = root.joinpath(*parts)
    d.mkdir(parents=True, exist_ok=True)
    return d


_REDIRECT = {}                         # Verbindung -> Zwischenordner, solange „Alles exportieren“ läuft (`export_run.Placing`)


def _same(project_dir):
    """Ein Schlüssel je Ordner, gleich wie der Pfad geschrieben ist (Schrägstriche, Groß- und Kleinschreibung)."""
    return os.path.normcase(os.path.abspath(project_dir))


def redirect(project_dir, folder):
    """Exporte dieser Verbindung vorerst nach `folder`; None: wieder in die Verbindung."""
    if folder is None:
        _REDIRECT.pop(_same(project_dir), None)
    else:
        _REDIRECT[_same(project_dir)] = Path(folder)


def export_dir(project_dir, kind) -> Path:
    """Exportziel SI/, figures/ oder tables/ (wird angelegt)."""
    assert kind in (SI_DIR, FIGURES, TABLES), kind
    d = (_REDIRECT.get(_same(project_dir)) if _REDIRECT else None) or Path(project_dir)
    d = d / kind
    d.mkdir(parents=True, exist_ok=True)
    return d


def export_stem(name, key) -> str:
    """Dateiname ohne Endung: <Verbindung>_<Tab>, z. B. „S2_CV“."""
    from elucida.core.uvvis import safe_name
    return f"{short_name(safe_name(name))}_{EXPORT_LABEL.get(key, key)}"


NAME_MAX = 80                          # Zeichen eines Namens in Exportdateien (Windows: 255 je Name, 260 je Pfad)


def short_name(name) -> str:
    """Sehr langer Name für Dateien gekürzt; die Prüfsumme hält zwei gleich beginnende Namen auseinander."""
    import zlib
    return name if len(name) <= NAME_MAX else f"{name[:NAME_MAX - 9].rstrip(' ._')}_{zlib.crc32(name.encode()):08x}"


def no_device(stem) -> str:
    """Ganzer Dateiname einer Exportdatei: Gerätenamen von Windows („NUL“, „COM1“) mit Unterstrich, sonst ginge die Datei
    ins Leere. Nur nötig, wo der Name des Nutzers allein steht (Vergleich, Reaktionspfad)."""
    import re
    return "_" + stem if re.fullmatch(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", stem, re.I) else stem


def with_ext(path, ext) -> Path:
    """Endung an einen Namen ohne Endung anhängen (ext mit Punkt). Nie with_suffix: aus „S3.1_CV“ würde „S3.pdf“."""
    p = Path(path)
    return p.with_name(p.name + ext)


def export_kind(path) -> str:
    """Zielordner einer Exportdatei nach Art: Abbildung, SI-Text/Word oder Tabelle/Daten."""
    p = Path(path)
    if p.suffix.lower() in FIGURE_EXT and not p.name.endswith(SI_SUFFIXES):
        return FIGURES
    if p.suffix.lower() == ".docx" or p.name.endswith(SI_SUFFIXES):
        return SI_DIR
    return TABLES


def patient(do, *args, wait=2.0):
    """Schritt an einer eben erst geschriebenen Datei: Virenscanner und Cloud-Abgleich halten sie unter Windows kurz offen, dann
    noch einmal. Bleibt sie länger gesperrt (in Word, Excel geöffnet), kommt der Fehler wie sonst."""
    end = time.monotonic() + wait
    while True:
        try:
            return do(*args)
        except PermissionError:
            if time.monotonic() > end:
                raise
            time.sleep(0.05)


def staging(project_dir, key) -> Path:
    """Leerer Zwischenordner für einen Export; place_exports verteilt die Dateien danach."""
    d = work_dir(project_dir, "export", key)
    for f in d.iterdir():
        patient(shutil.rmtree if f.is_dir() else os.unlink, f)
    return d


def check_targets(paths):
    """PermissionError mit dem Namen der Datei, wenn eine vorhandene Zieldatei geöffnet oder schreibgeschützt ist –
    vor dem Ablegen geprüft: sonst lägen neue Abbildungen neben alten Tabellen."""
    import errno
    for dst in map(Path, paths):
        if not dst.exists():
            continue
        if not os.access(dst, os.W_OK):
            raise PermissionError(errno.EACCES, "read-only", str(dst))
        try:
            os.replace(dst, dst)                       # auf sich selbst: scheitert unter Windows, solange sie offen ist
        except PermissionError as ex:
            raise PermissionError(errno.EACCES, "in use", str(dst)) from ex


def place_exports(project_dir, files) -> list:
    """Geschriebene Exportdateien nach SI/, figures/, tables/ verschieben (gleichnamige werden überschrieben).
    PermissionError, wenn eine Zieldatei gerade offen ist (Windows/Excel): dann bleiben alle alten Dateien."""
    out = []
    check_targets(export_dir(project_dir, export_kind(f)) / Path(f).name for f in files if Path(f).exists())
    for f in files:
        f = Path(f)
        if not f.exists():
            continue
        dst = export_dir(project_dir, export_kind(f)) / f.name
        patient(os.replace, f, dst)
        from elucida.formats.ole import copy_editable_companions
        copy_editable_companions(f, dst)               # erst nach der Word-Datei (gesperrt = keine halbe Ablage)
        out.append(dst)
        if f.parent.parent.name == "export" and not any(f.parent.iterdir()):
            f.parent.rmdir()                           # leerer Zwischenordner (.elucida/export/<Tab>)
    if out:
        from elucida.app import folder_readme
        folder_readme.update(project_dir)
    return out


MANIFEST = "exports.json"              # .elucida/exports.json: je Export-Schlüssel die zuletzt geschriebenen Dateien


def retire_stale(project_dir, key, written, scope=None):
    """Nach einem vollständig gelungenen Export (Entscheidung 170): Dateien, die der vorige Export unter `key`
    schrieb und dieser nicht mehr, in den Papierkorb (nie löschen). Ohne Eintrag (erster Export mit Manifest, ältere
    Versionen) nur vermerken: Dateien ohne Eintrag bleiben unberührt. scope(Dateiname) -> bool: nur diese Dateien hat der
    Export ersetzt (gewählte Formate), die übrigen bleiben liegen und vermerkt. -> (in den Papierkorb, nicht verschiebbar)"""
    import json
    root = Path(project_dir)
    mf = root / WORK / MANIFEST
    try:
        data = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
    except (OSError, ValueError):
        data = {}
    now = []
    for p in map(Path, written):
        try:
            now.append(p.resolve().relative_to(root.resolve()).as_posix())
        except ValueError:                             # außerhalb der Verbindung (Schnellauswertung): nie verwalten
            pass
    gone, failed = [], []
    rest = [r for r in data.get(key) or [] if scope is not None and not scope(r.rsplit("/", 1)[-1])]

    def renamed(rel, p):                               # nur Groß/klein anders: unter Windows/macOS dieselbe, frische Datei
        return any(r.casefold() == rel.casefold() and os.path.samefile(root / r, p) for r in now if (root / r).exists())
    for rel in data.get(key) or []:
        if rel in now or rel in rest or "/" not in rel or rel.split("/", 1)[0] not in (SI_DIR, FIGURES, TABLES):
            continue                                   # nur eigene Exportordner, nie Daten/Strukturen
        p = root / rel
        if p.is_file() and not renamed(rel, p):
            (gone if to_trash(p) else failed).append(p)
    data[key] = sorted(set(now) | set(rest) | {p.relative_to(root).as_posix() for p in failed})
    work_dir(root)
    mf.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return gone, failed


# -- Leere ChemDraw-Dateien je Verbindung (Nutzerwunsch: sofort in ChemDraw bearbeitbar, ohne erst eine anzulegen) ----
# Dokumenteinstellungen wie ChemDraw-Stil „ACS Document 1996“: Bindungslänge 14.4 pt, Abstand 18 %, Linie 0.6 pt,
# fett 2 pt, Rand 1.6 pt, Schraffur 2.5 pt, Kettenwinkel 120°, Arial 10 (Labels im Formelstil)
EMPTY_CDXML = """<?xml version="1.0" encoding="UTF-8" ?>
<!DOCTYPE CDXML SYSTEM "http://www.cambridgesoft.com/xml/cdxml.dtd" >
<CDXML CreationProgram="Elucida" BoundingBox="0 0 0 0" FractionalWidths="yes" InterpretChemically="yes"
 ShowAtomQuery="yes" ShowAtomStereo="no" ShowAtomEnhancedStereo="yes" ShowAtomNumber="no" ShowBondQuery="yes"
 ShowBondRxn="yes" ShowBondStereo="no" ShowTerminalCarbonLabels="no" ShowNonTerminalCarbonLabels="no"
 HideImplicitHydrogens="no" LabelFont="3" LabelSize="10" LabelFace="96" CaptionFont="3" CaptionSize="10"
 HashSpacing="2.50" MarginWidth="1.60" LineWidth="0.60" BoldWidth="2" BondLength="14.40" BondSpacing="18"
 ChainAngle="120" LabelJustification="Auto" CaptionJustification="Left" PrintMargins="36 36 36 36" color="0"
 bgcolor="1"><colortable><color r="1" g="1" b="1"/><color r="0" g="0" b="0"/></colortable><fonttable><font id="3"
 charset="iso-8859-1" name="Arial"/></fonttable><page id="1" BoundingBox="0 0 540 720" HeaderPosition="36"
 FooterPosition="36" HeightPages="1" WidthPages="1"/></CDXML>
"""


def template_paths(project_dir) -> tuple[Path, Path]:
    """(Struktur, Reaktionsschema) als CDXML in structures/, benannt nach dem Ordner der Verbindung."""
    pdir = Path(project_dir)
    d = pdir / STRUCTURES
    return d / f"{pdir.name}.cdxml", d / f"{pdir.name}_scheme.cdxml"


def ensure_templates(project_dir) -> tuple[Path, Path]:
    """Leere ChemDraw-Dateien anlegen, falls sie fehlen (vorhandene bleiben unangetastet)."""
    paths = template_paths(project_dir)
    for p in paths:
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(EMPTY_CDXML, encoding="utf-8")
    return paths


def cdxml_has_content(path) -> bool:
    """Enthält die CDXML schon etwas (Atome, Texte, Pfeile)? Leere Vorlagen zählen nicht als Struktur."""
    try:
        txt = Path(path).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    return any(tag in txt for tag in ("<n ", "<n>", "<fragment", "<t ", "<arrow", "<graphic"))


def has_structure(path) -> bool:
    """Strukturdatei benutzbar: vorhanden und, falls CDXML, nicht leer. Eine geleerte Zeichnung (der Zeichner speichert die leere
    Fläche) gilt als keine Struktur, statt beim Lesen „keine Struktur in CDXML“ zu melden (Windows-Bericht 2026-11-20)."""
    if not path or not Path(path).is_file():
        return False
    return Path(path).suffix.lower() != ".cdxml" or cdxml_has_content(path)


FIGURE_EXT |= {".pptx", ".cdxml", ".cdx"}   # Folien (si/pptx.py) und die Zeichnung der Komposition: zu den Abbildungen
