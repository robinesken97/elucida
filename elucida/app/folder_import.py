"""Ordner mit gemischten Messdaten lesen: welche Messung steckt in welcher Datei (`scan`), zu welcher Verbindung gehört sie
(`Plan`)? Nichts wird angelegt oder verändert, das macht `folder_load`. Kein Qt: läuft im eigenen Thread.

Erkannt wird mit denselben Prüfungen wie beim Ablegen (`quick_compare.detect`, `formats/spectra_kind`, Leser der Formate). Was
eine Datei nicht eindeutig sagt, bleibt offen (`options`), mit Grund; nie nach der Endung geraten. Gründe sind Paare
(i18n-Schlüssel, Werte), erst die Oberfläche macht daraus Text."""
from __future__ import annotations

import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from elucida.app import folder_names as FN
from elucida.app import project as PRJ
from elucida.app import publication as PUB

MAX_DEPTH, MAX_UNITS, MAX_TEXT = 8, 3000, 60_000_000        # Ordnertiefe, Messungen, Bytes einer Textdatei, die ganz gelesen wird
SKIP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store", "icon\r"}
SKIP_DIRS = {"__macosx", "$recycle.bin", "system volume information", "node_modules"}
SKIP_EXT = {".tmp", ".temp", ".bak", ".lnk", ".url", ".crdownload", ".part", ".swp", ".lock", ".ini", ".db"}
VENDOR_DIRS = {".d", ".raw", ".fid", ".pro", ".lcd"}        # Messordner anderer Geräte: eine Messung, auch wenn nicht lesbar
ORCA_LEFT = (".gbw", ".hess", ".opt", ".engrad", ".densities", ".densitiesinfo", ".property.txt", ".bibtex", ".ges", ".cpcm", ".cpcm_corr",
             "_trj.xyz", ".chk", ".fchk", ".xtbrestart", ".smd.out", ".allxyz", ".carthess", ".interp")
DRAWN = (".svg", ".pdf", ".png", ".tif", ".tiff", ".cdx", ".emf")           # Exporte neben einer ChemDraw-Datei (`PRJ.import_file`)

# Messart -> (Tab, Platz: davon fasst eine Verbindung nur eine | None). Reihenfolge = Reihenfolge beim Laden
KINDS = {"structure": ("compound", "structure"), "scheme": ("syn", "scheme"), "eps": ("eps", None), "uvkin": ("uvkin", None),
         "fluo_em": ("fluo", "fluo_em"), "fluo_exc": ("fluo", "fluo_exc"), "fluo_decay": ("fluo", "fluo_decay"),
         "fluo_irf": ("fluo", "fluo_irf"), "sec": ("sec", "sec"), "sec_abs": ("sec", "sec"), "sec_raw": ("sec", "sec"), "cif": ("xray", None),
         "nmr_svg": ("nmr", None), "nmr_mnova": ("nmr", None), "nmr_fid": ("nmr", None), "dft": ("dft", None), "tddft": ("overlay", None),
         "hrms_report": ("hrms", "hrms_report"), "hrms_raw": ("hrms", "hrms_raw"), "ir": ("irms", "ir"), "ir_pdf": ("irms", "ir_pdf"),
         "raman": ("irms", "raman"), "ea_doc": ("irms", "ea_doc"), "ec_cv": ("cv", None), "hcell": ("hcell", None), "ec_ca": ("hcell", None),
         "epr": ("epr", None), "chrom": ("hplc", None), "thermal": ("hplc", None), "hplc_report": ("hplc", None), "other": ("other", None),
         "photo": ("eps", "photo")}
ORDER = list(KINDS)
TEXT_KINDS = ("eps", "uvkin", "fluo_em", "fluo_exc", "fluo_decay", "raman", "ir", "epr")       # Zahlenspalten ohne jeden Hinweis
_SK = {"irms_text": "ir"}                                     # Namen in `spectra_kind`, die hier anders heißen


class Cancelled(Exception):
    pass


@dataclass(eq=False)
class Unit:
    """Eine Messung: Datei, Messordner oder Reihe zusammengehöriger Dateien."""
    paths: list                                               # das lädt der Tab
    rel: str                                                  # Ort im gewählten Ordner, zum Anzeigen
    name: str
    kind: str | None = None
    options: tuple = ()
    why: tuple = ()                                           # warum diese Messart bzw. warum nicht erkannt
    parts: list = field(default_factory=list)                 # kommt mit (Begleitdateien)
    left: list = field(default_factory=list)                  # gehört dazu, wird nicht gebraucht
    words: list = field(default_factory=list)                 # Namen aus dem Inhalt: Titel, Probe
    size: int = 0
    together: tuple | None = None                             # ε-Datei: (Probennamen, mit Aufnahmezeiten)
    digest: str | None = None
    stem: str = ""                                            # Name, in dem die Verbindung stehen kann
    dirs: tuple = ()                                          # Ordner zwischen dem gewählten und dieser Messung
    # -- Zuordnung und Wahl des Nutzers
    gid: int | None = None
    gwhy: tuple = ()
    want: bool | None = None                                  # vom Nutzer an- oder abgewählt
    pick: int = 0                                             # zuletzt gewählt: gewinnt einen Platz, den es nur einmal gibt
    sure: bool = False                                        # Messart hat der Nutzer bestimmt
    state: str = "bad"                                        # use | off | ask | bad
    note: tuple = ()                                          # warum ausgelassen, offen oder zu beachten

    @property
    def path(self):
        return self.paths[0]

    @property
    def tab(self):
        return KINDS[self.kind][0] if self.kind else None


@dataclass
class Scan:
    root: str
    units: list = field(default_factory=list)
    compounds: list = field(default_factory=list)             # schon vorhandene Verbindungen (Elucida-Ordner)
    notes: list = field(default_factory=list)                 # (Schlüssel, Werte): Grenzen, gesperrte Ordner
    skipped: int = 0                                          # System- und temporäre Dateien
    pdfs: list = field(default_factory=list)                  # noch zu lesen: MuPDF nur im Hauptthread (`read_pdf`)


# ------------------------------------------------------------------------------------------------- eine Datei
def _size(p):
    try:
        return os.path.getsize(p)
    except OSError:
        return 0


def _said(ex, p):
    """Meldung eines Lesers ohne den Dateinamen davor."""
    text = str(ex).replace(str(p), Path(p).name)
    return re.sub(r"^" + re.escape(Path(p).name) + r"\s*:\s*", "", text).strip() or type(ex).__name__


def _bad(key, **kw):
    return None, (), (key, kw)


def recognize(path) -> tuple:
    """Datei oder Messordner -> (Messart | None, Möglichkeiten, Grund). PDF: `read_pdf`."""
    p = Path(path)
    if p.is_file():
        try:
            with open(p, "rb") as fh:
                if not fh.read(1):
                    return _bad("fi_empty")
        except OSError as ex:
            return _bad("fi_unreadable", e=ex.strerror or str(ex))
    try:
        return _recognize(p)
    except Cancelled:
        raise
    except Exception as ex:                                   # beschädigt: der Leser nennt den Grund
        return _bad("fi_broken", e=_said(ex, p))


def _recognize(p):
    from elucida.app import quick_compare as QC
    from elucida.core import images as IMG
    from elucida.core import uvvis as core
    from elucida.formats import bwspec as BW
    from elucida.formats import spectra_kind as SK
    from elucida.tabs import dft as DFT
    ext = p.suffix.lower()
    if p.is_file():
        if ext == ".cdxml":
            return _chemdraw(p)
        if ext in IMG.RASTER_EXT:
            from elucida.tabs.other import EXTS
            return None, (("other",) if ext in EXTS else ()) + ("photo", "hplc_report"), ("fi_image", {})
        if ext == ".gbw":
            return _bad("fi_gbw")
        if ext in (".inp", ".gjf", ".com"):
            return _bad("fi_input_only")
        if ext == ".cdx":
            return _bad("fi_cdx")
        if DFT.is_cube(p):
            from elucida.formats.orbital_files import read_cube
            if _size(p) < MAX_TEXT:
                read_cube(p)
            return "dft", (), ("fi_cube", {})
        if DFT.is_molden(p):
            return "dft", (), ("fi_molden", {})
        if _size(p) > MAX_TEXT and ext in (".csv", ".txt", ".asc", ".dat"):
            return _bad("fi_big", mb=MAX_TEXT // 1_000_000)
    src, why, _lp = QC.detect(p)
    if src == "sec":
        if BW.is_bwspec(p):
            return "sec", (), ("fi_head", {})
        q = BW.merged_quantity(p)
        return ("sec_" + q, (), ("fi_sec_name", {})) if q else (None, ("sec_abs", "sec_raw"), ("fi_sec_ask", {}))
    if src == "xray":
        from elucida.tabs import xray as XRAY
        blocks = XRAY.structure_blocks(str(p))
        if not blocks:
            return _bad("fi_cif_none")
        for b in blocks:
            XRAY.Structure(b)
        return "cif", (), ("fi_head", {})
    if src == "nmr":
        if p.is_dir():
            return "nmr_fid", (), ("fi_folder", {})
        if ext != ".mnova":
            return "nmr_svg", (), ("fi_head", {})
        from elucida.formats.mnova_doc import version
        with open(p, "rb") as fh:
            v = version(fh.read(4096))
        return ("nmr_mnova", (), ("fi_mnova", {"v": v})) if v else _bad("fi_mnova_bad")
    if src == "dft":
        if ext == ".xyz":
            from elucida.formats.calc import read_xyz
            read_xyz(p)
            return "dft", (), ("fi_xyz", {})
        return "dft", (), ("fi_calc", {})
    if src == "hrms":
        if p.is_dir():
            return "hrms_raw", (), ("fi_folder", {})
        if ext == ".docx":
            from elucida.formats.ms_report import read_ms_report
            r = read_ms_report(p)
            return ("hrms_report", (), ("fi_report", {})) if r.get("mz") or r.get("exact_mass") or r.get("rows") else _bad("fi_docx")
        return "hrms_raw", (), ("fi_head", {})
    if src == "irms":
        from elucida.formats import ir_any as IRX
        IRX.read(p)
        return "ir", (), ("fi_head", {})
    if src == "epr" and ext in (".dta", ".dsc"):
        from elucida.formats.epr import read_any
        read_any(p)
        return "epr", (), ("fi_head", {})
    if src in ("cv", "hcell") or why == "qc_why_hcell":
        if src == "cv":
            from elucida.formats.gamry import read_gamry
            read_gamry(p)
            return "ec_cv", (), ("fi_head", {})
        from elucida.formats.gamry_cycling import read_cycling
        read_cycling(p)
        return "hcell", (), ("fi_head", {}) if src else ("fi_hcell_alone", {})
    if ext == ".svg":
        return None, ("other", "structure"), ("fi_image", {})
    if p.is_dir():
        return _bad("fi_vendor", x=ext)
    dev = SK.device_kind(p)
    if dev in ("chrom", "thermal"):
        from elucida.core import lab_curves as LC
        LC.read({"kind": "chrom" if dev == "chrom" else "tga", "file": str(p)})
        return dev, (), ("fi_head", {})
    if ext == ".dta":
        ks = ("ec_ca",) if why == "qc_why_nocompare" else ("ec_cv", "ec_ca")
    elif ext in {".csv", ".txt", ".mpt"} | core.BINARY_EXT:
        ks = SK.kinds(p)
    elif ext in (".out", ".log") and _tddft(p):
        return "tddft", (), ("fi_tddft", {})
    elif ext in (".xy", ".xye"):
        return _bad("fi_pxrd")
    else:
        return _bad("fi_unknown", x=ext or "–")
    ks = tuple(dict.fromkeys(_SK.get(k, k) for k in ks))
    if any(k.startswith("ec_") for k in ks):
        from elucida.formats.echem_any import needs_choice
        if needs_choice(p):
            return _bad("fi_columns")
        return (ks[0], (), ("fi_head", {})) if len(ks) == 1 else (None, ks, ("fi_ec_ask", {}))
    if ks == ("eps",):
        if not core.read_samples([p]):
            return _bad("fi_no_data")
        if not SK.says_absorption(p):                         # ohne Spaltenköpfe: nicht still als Absorption nehmen
            return None, TEXT_KINDS, ("fi_nohint", {})
        return "eps", (), ("fi_columns_say", {})
    if ks[0] == "ir":
        from elucida.formats import ir_any as IRX
        IRX.read(p)
    elif ks[0] in ("raman", "fluo_em", "fluo_exc") and ext not in core.BINARY_EXT:
        from elucida.formats.xy import read_xy
        read_xy(p)
    return (ks[0], (), ("fi_columns_say", {})) if len(ks) == 1 else (None, ks, ("fi_several", {}))


def _tddft(p):
    from elucida.core.tddft import parse_tddft
    try:
        return len(parse_tddft(p)["E"]) > 0
    except Exception:
        return False


def _chemdraw(p):
    if not PRJ.cdxml_has_content(p):
        return _bad("fi_cdxml_empty")
    text = Path(p).read_text(encoding="utf-8", errors="ignore")
    if "<fragment" not in text and "<n " not in text:
        return None, ("scheme", "structure"), ("fi_cdxml_odd", {})
    return ("scheme", (), ("fi_cdxml_arrow", {})) if re.search(r"<(?:arrow|step)\b", text) else ("structure", (), ("fi_cdxml_one", {}))


def read_pdf(path) -> tuple:
    """PDF -> wie `recognize`. Nur im Hauptthread (MuPDF ist nicht für mehrere Threads gebaut)."""
    from elucida.formats import opus as OPUS
    from elucida.formats import report_tables as RT
    from elucida.formats.ms_report import read_ms_pdf
    p, every = Path(path), ("hrms_report", "hplc_report", "ea_doc", "ir_pdf", "other")
    try:
        if not _size(p):
            return _bad("fi_empty")
        if RT.needs_ocr(p):
            return None, every, ("fi_pdf_scan", {})
        if OPUS.is_opus_pdf(p) and OPUS.read_ir_pdf(p):
            return "ir_pdf", (), ("fi_report", {})
        got = []
        if read_ms_pdf(p).get("kind") == "smartformula":
            got.append("hrms_report")
        if RT.read_peaks(p)["tables"]:
            got.append("hplc_report")
        if {"C", "H"} <= {v["element"] for v in RT.read_ea(p)["values"]}:
            got.append("ea_doc")
    except Exception as ex:
        return _bad("fi_broken", e=_said(ex, p))
    if len(got) == 1:
        return got[0], (), ("fi_report", {})
    return None, tuple(got) + tuple(k for k in every if k not in got), ("fi_pdf_ask", {})


def _words(u) -> list[str]:
    """Namen aus dem Inhalt: Titel des Experiments, Datenblock der CIF, Titel der Messung, Probe im Bericht."""
    p, out = Path(u.path), []
    try:
        if u.kind == "nmr_fid":
            for t in sorted(p.glob("pdata/*/title"))[:1]:
                out += t.read_text(encoding="utf-8", errors="replace").splitlines()[:3]
        elif u.kind == "cif":
            out += re.findall(r"^data_(\S+)", p.read_text(encoding="utf-8", errors="replace")[:200_000], re.M)[:3]
        elif p.suffix.lower() == ".dta":
            with open(p, "rb") as fh:
                m = re.search(rb"^TITLE\t[^\t\r\n]*\t([^\t\r\n]*)", fh.read(4000), re.M)
            out += [m[1].decode("latin-1")] if m else []
        elif p.suffix.lower() in (".jdx", ".dx", ".jcamp"):
            with open(p, "rb") as fh:
                m = re.search(rb"##TITLE=([^\r\n]*)", fh.read(4000), re.I)
            out += [m[1].decode("utf-8", "replace")] if m else []
        elif u.kind == "hrms_report" and p.suffix.lower() == ".docx":
            from elucida.formats.ms_report import read_ms_report
            out.append(read_ms_report(p).get("sample") or "")
    except (OSError, ValueError):
        pass
    return [x.strip() for x in out if x.strip()]


def _together(u):
    from elucida.core import uvvis as core
    try:
        s = core.read_samples([u.path])
    except Exception:
        return None
    return frozenset(x["name"] for x in s), all(x.get("time") is not None for x in s)


# ------------------------------------------------------------------------------------------------- Ordner
def _ignored(name, is_dir):
    low = name.lower()
    if low.startswith((".", "~$", "._")):
        return True
    return low in SKIP_DIRS if is_dir else low in SKIP_NAMES or Path(low).suffix in SKIP_EXT


def experiment(d) -> bool:
    return (Path(d) / "acqus").is_file()


class _Walk:
    def __init__(self, root, step, depth, most):
        self.root, self.step, self.depth, self.most = Path(root), step, depth, most
        self.out, self.raw = Scan(str(root)), []              # raw: [Unit], noch ohne Messart
        self.full = False

    def add(self, paths, d, name=None, **kw):
        if len(self.raw) >= self.most:
            self.full = True
            return None
        p = Path(paths[0])
        try:
            rel = p.relative_to(self.root).as_posix()
        except ValueError:
            rel = p.name
        try:
            dirs = Path(d).relative_to(self.root).parts
        except ValueError:
            dirs = ()
        u = Unit([str(x) for x in paths], rel, name or p.name, stem=kw.pop("stem", None) or (p.stem if p.is_file() else p.name), dirs=dirs, **kw)
        self.raw.append(u)
        return u

    def walk(self, d, level):
        if self.full:
            return
        self.step(text=d.name, n=len(self.raw))
        if level and PRJ.is_project(d):
            self.out.compounds.append(str(d))
            return
        if level and PUB.is_publication(d):                   # nur ihre Verbindungen; `sync` schriebe in den fremden Ordner
            found = [c for c in sorted(d.iterdir(), key=lambda c: PUB.natural_key(c.name)) if c.is_dir() and PRJ.is_project(c)]
            self.out.compounds += [str(c) for c in found]
            self.out.notes.append(("fi_note_pub", {"d": d.name, "n": len(found)}))
            return
        files, dirs = [], []
        try:
            with os.scandir(d) as it:
                entries = sorted(it, key=lambda e: PUB.natural_key(e.name))
        except OSError as ex:
            self.out.notes.append(("fi_note_denied", {"d": self.rel(d), "e": ex.strerror or str(ex)}))
            return
        for e in entries:
            try:
                link, is_dir = e.is_symlink() or getattr(e, "is_junction", lambda: False)(), e.is_dir()
            except OSError:
                link, is_dir = False, False
            if link:
                self.out.notes.append(("fi_note_link", {"d": self.rel(Path(e.path))}))
            elif _ignored(e.name, is_dir):
                self.out.skipped += 1
            else:
                (dirs if is_dir else files).append(Path(e.path))
        files = self.cells(d, files, dirs)
        for group in self.series(files):
            self.step()
            self.add(**group, d=d)
        for c in dirs:
            if experiment(c):
                self.add([c], d, name=f"{d.name}/{c.name}" if c.name.isdigit() else c.name, stem=d.name if c.name.isdigit() else c.name)
            elif c.suffix.lower() in VENDOR_DIRS or (c / "fid").is_file() or (c / "ser").is_file():
                self.add([c], d)
            elif level + 1 > self.depth:
                self.out.notes.append(("fi_note_depth", {"d": self.rel(c), "n": self.depth}))
            else:
                self.walk(c, level + 1)

    def rel(self, p):
        try:
            return p.relative_to(self.root).as_posix()
        except ValueError:
            return str(p)

    def cells(self, d, files, dirs):
        """H-Zelle: Hauptdatei und der Ordner mit ihren Schrittdateien sind eine Messung."""
        from elucida.formats.gamry import gamry_tag
        from elucida.formats.gamry_cycling import STEP_DIR, step_files
        steps = [c for c in dirs if c.name.lower() == STEP_DIR.lower()]
        mains = [p for p in files if p.suffix.lower() == ".dta" and (gamry_tag(p) or "").startswith("PWR800")] if steps else []
        if not mains:
            return files
        dirs.remove(steps[0])
        for p in mains:
            own = step_files(p)
            self.add([p], d, parts=[str(x) for x in own])
        rest = [x for x in steps[0].rglob("*") if x.is_file() and x not in set(step_files(mains[0]))]
        if rest:
            self.out.notes.append(("fi_note_steps", {"d": self.rel(steps[0]), "n": len(rest)}))
        return [p for p in files if p not in mains]

    def series(self, files):
        """Dateien eines Ordners zu Messungen: Rechnung mit Eingabe und Geometrie, EPR-Paare, SEC-Reihen; sonst jede für sich."""
        from elucida.formats import bwspec as BW
        from elucida.tabs import dft as DFT
        by = {p.name.lower(): p for p in files}
        used, out, sec = set(), [], {}
        for p in files:
            low = p.name.lower()
            stem = low[:len(low) - len(p.suffix)]
            if DFT.is_calc(p):
                parts = [by[stem + x] for x in (".xyz", ".inp", ".gjf", ".com") if stem + x in by]
                left = [q for n, q in by.items() if n.startswith(stem) and n[len(stem):] in ORCA_LEFT]
                used |= {p, *parts, *left}
                out.append(dict(paths=[p], parts=[str(x) for x in parts], left=[str(x) for x in left]))
            elif p.suffix.lower() == ".dsc" and stem + ".dta" in by:
                parts = [by[stem + x] for x in (".dta", ".ygf", ".xml") if stem + x in by]
                used |= {p, *parts}
                out.append(dict(paths=[p], parts=[str(x) for x in parts]))
        for p in files:
            if p in used:
                continue
            if p.suffix.lower() == ".txt" and (BW.is_bwspec(p) or BW.is_merged(p)):
                kind = "bw" if BW.is_bwspec(p) else BW.merged_quantity(p) or "?"
                sec.setdefault((re.sub(r"\d+(?=\D*$)", "", p.name.lower()), kind), []).append(p)
                used.add(p)
        for ps in sec.values():
            first = ps[0]
            out.append(dict(paths=ps) if len(ps) == 1 else
                       dict(paths=ps, name=f"{first.name} … {ps[-1].name}", stem=re.sub(r"[-_ ]*\d+$", "", first.stem.split(".")[0]) or first.stem))
        out += [dict(paths=[p]) for p in files if p not in used]
        return sorted(out, key=lambda g: PUB.natural_key(Path(g["paths"][0]).name))


def scan(root, step=None, depth=MAX_DEPTH, most=MAX_UNITS, paths=None) -> Scan:
    """Ordner (oder eine Auswahl `paths`) durchsuchen und jede Messung erkennen. step(text=, n=, part=) meldet und bricht ab
    (wirft). PDF stehen danach in `pdfs`: `finish` im Hauptthread."""
    step = step or (lambda **kw: None)
    w = _Walk(root, step, depth, most)
    if paths is None:
        w.walk(Path(root), 0)
    else:
        w.pick([Path(p) for p in paths])
    out = w.out
    if w.full:
        out.notes.append(("fi_note_most", {"n": most}))
    for i, u in enumerate(w.raw):
        step(text=u.name, n=len(w.raw), part=i / max(1, len(w.raw)))
        p = Path(u.path)
        u.size = sum(_size(x) for x in u.paths)
        if p.suffix.lower() == ".pdf" and p.is_file():
            out.pdfs.append(u)
        else:
            set_kind(u, recognize(p))
    out.units = w.raw
    _digests(out.units, step)
    return out


def _pick(self, paths):
    """Auswahl einzelner Dateien und Ordner (Ablegen in einer Verbindung)."""
    files = [p for p in paths if p.is_file() and not _ignored(p.name, False)]
    for folder in dict.fromkeys(p.parent for p in files):
        mine, near = [p for p in files if p.parent == folder], []
        mine = self.cells(folder, mine, near := [c for c in folder.iterdir() if c.is_dir() and c.name.upper() == "CHARGE_DISCHARGE"])
        for group in self.series(mine):
            self.add(**group, d=folder)
    for p in paths:
        if p.is_dir():
            if experiment(p):
                self.add([p], p.parent, name=f"{p.parent.name}/{p.name}" if p.name.isdigit() else p.name,
                         stem=p.parent.name if p.name.isdigit() else p.name)
            elif p.suffix.lower() in VENDOR_DIRS:
                self.add([p], p.parent)
            else:
                self.walk(p, 1)


_Walk.pick = _pick


def set_kind(u, got):
    u.kind, u.options, u.why = got
    u.words = _words(u) if u.kind else []
    u.together = _together(u) if u.kind == "eps" else None


def finish(out, u):
    """Eine PDF aus `out.pdfs` erkennen (Hauptthread)."""
    set_kind(u, read_pdf(u.path))


def absorb(out):
    """Exporte neben einer ChemDraw-Datei (gleicher Name) gehören zu ihr, solange sie nicht selbst als Messung erkannt sind;
    eine Ausgabe-PDF oder ein Bild neben nichts bleibt eigene Datei. Nach `finish`."""
    drawn = {os.path.splitext(u.path)[0].lower(): u for u in out.units if u.path.lower().endswith(".cdxml")}
    gone = []
    for u in out.units:
        stem, ext = os.path.splitext(u.path)
        owner = drawn.get(stem.lower())
        if owner is not None and u is not owner and ext.lower() in DRAWN and u.kind is None and len(u.paths) == 1:
            owner.parts.append(u.path)
            gone.append(u)
    out.units = [u for u in out.units if u not in gone]
    return out


def _digests(units, step):
    """Gleicher Inhalt: erst gleiche Größe, dann Prüfsumme (bei Messordnern alle Dateien darin)."""
    import hashlib
    sizes = Counter()

    def weight(u):
        if Path(u.path).is_dir():
            return "d", sum(_size(f) for f in Path(u.path).rglob("*") if f.is_file())
        return len(u.paths), u.size
    w = {id(u): weight(u) for u in units}
    sizes.update(w.values())
    for u in units:
        if sizes[w[id(u)]] < 2 or not w[id(u)][1]:
            continue
        step()
        try:
            if Path(u.path).is_dir():
                u.digest = hashlib.sha1(repr(PRJ._tree_digest(Path(u.path))).encode()).hexdigest()
            else:
                u.digest = "+".join(PRJ._digest(Path(p)) for p in u.paths)
        except OSError:
            u.digest = None


def read_all(root, step=None, **kw) -> Scan:
    """Alles nacheinander in einem Thread (Selbsttest, kleine Auswahl)."""
    out = scan(root, step, **kw)
    for u in out.pdfs:
        finish(out, u)
    return absorb(out)


# ------------------------------------------------------------------------------------------------- Zuordnung
@dataclass(eq=False)
class Group:
    gid: int
    name: str
    why: tuple = ()
    key: tuple = ()


class Plan:
    """Vorschlag und was der Nutzer daraus macht. `one`: alles in die offene Verbindung (Name)."""

    def __init__(self, scan_, one=None):
        self.scan, self.units, self.one = scan_, scan_.units, one
        self.groups, self.picks = [], 0
        self.taken = set()                                    # Namen, die es im Zielprojekt schon gibt (klein)
        self.full = {}                                        # {Platz: Datei}: hat die offene Verbindung schon (`folder_load.occupied`)
        if one is not None:
            self.groups = [Group(0, one)]
            for u in self.units:
                u.gid, u.gwhy = 0, ()
        else:
            self._assign()
        self.check()

    # -- Vorschlag -------------------------------------------------------------------------------------
    def _assign(self):
        for u in self.units:
            u.gid, u.gwhy, u.note = None, (), ()
        named, conflict = self._by_folder(), set()
        known = {n.key: n for n in named.values()}
        rest = [u for u in self.units if id(u) not in named]
        by = FN.by_names([u.stem for u in rest])
        for i, n in by.items():
            known.setdefault(n.key, n)
        for u in self.units:                                  # Ordner und Dateiname nennen verschiedene Verbindungen
            n = named.get(id(u))
            if n is not None:
                other = [k for k in known if k != n.key and FN.contains(u.stem, k)]
                if other and not FN.contains(u.stem, n.key):
                    conflict.add(id(u))
                    u.gwhy = ("fi_g_conflict", {"a": n.label, "b": known[other[0]].label})
        for i, u in enumerate(rest):
            hits = [k for k in known if FN.contains(u.stem, k)]
            hits = [k for k in hits if not any(k != h and len(h) > len(k) and h[:len(k)] == k for h in hits)]
            if i in by:
                named[id(u)] = known[by[i].key]
                u.gwhy = ("fi_g_name", {"p": by[i].label})
            elif len(hits) == 1:
                named[id(u)] = known[hits[0]]
                u.gwhy = ("fi_g_name", {"p": known[hits[0]].label})
            elif hits:
                u.gwhy = ("fi_g_two", {"a": known[hits[0]].label, "b": known[hits[1]].label})
            else:
                said = {k for w in u.words for k in known if FN.contains(w, k)}
                if len(said) == 1:
                    k = said.pop()
                    named[id(u)] = known[k]
                    u.gwhy = ("fi_g_content", {"t": next(w for w in u.words if FN.contains(w, k))[:60]})
                elif said:
                    u.gwhy = ("fi_g_two", dict(zip("ab", (known[k].label for k in sorted(said)))))
        if not named and self.units and not conflict:         # nichts deutet auf mehrere Verbindungen
            top = FN.folder_name(Path(self.scan.root).name)
            if top is not None and not any(FN.runs(u.stem) for u in self.units):
                for u in self.units:
                    named[id(u)], u.gwhy = top, ("fi_g_root", {"d": Path(self.scan.root).name})
        keys = {}
        for u in self.units:
            n = named.get(id(u))
            if n is None or id(u) in conflict:
                continue
            if n.key not in keys:
                keys[n.key] = Group(len(keys), known.get(n.key, n).label, key=n.key)
            u.gid = keys[n.key].gid
        for u in self.units:
            if u.gid is None and not u.gwhy:
                u.gwhy = ("fi_g_none", {})
        self.groups = sorted(keys.values(), key=lambda g: PUB.natural_key(g.name))

    def _by_folder(self) -> dict:
        """{id(Messung): Name} aus den Ordnern dazwischen. Ein Ordner mit mehreren benannten Unterordnern ist ein Sammelordner
        und zählt nicht; „NMR“, „2026-05-03“ oder „Messungen“ nennen keine Verbindung."""
        names, children, direct = {}, {}, Counter()
        for u in self.units:
            direct[u.dirs] += 1
            for k in range(1, len(u.dirs) + 1):
                d = u.dirs[:k]
                if d not in names:
                    names[d] = FN.folder_name(d[-1])
                children.setdefault(d[:-1], set()).add(d)
        by = {id(self.units[i]): n for i, n in FN.by_names([u.stem for u in self.units]).items() if n.code}
        often, series, out = Counter(n.key for n in by.values()), {}, {}
        for u in self.units:
            if id(u) in by:
                series.setdefault(u.dirs, set()).add(u.kind)
        for u in self.units:
            path = [u.dirs[:k] for k in range(1, len(u.dirs) + 1)]
            for d in path:
                n = names[d]
                if n is None:
                    continue
                if not n.code and id(u) in by and (often[by[id(u)].key] > 1 or len(series[u.dirs]) > 1):
                    continue                                  # Ordner heißt nach Person oder Thema, die Dateien nach Verbindungen
                subs = [names[c] for c in children.get(d, ()) if names[c] is not None]
                kinds = {s.key for s in subs if s.code or not direct[d]}
                if not n.code and len(kinds) > 1:             # Sammelordner
                    continue
                out[id(u)] = n
                u.gwhy = ("fi_g_folder", {"d": "/".join(d)})
                break
        return out

    # -- Prüfen ----------------------------------------------------------------------------------------
    def check(self):
        """Zustand jeder Messung neu bestimmen: gleicher Inhalt, ein Platz für mehrere, offene Fragen."""
        seen = {}
        for u in sorted(self.units, key=lambda u: (u.gid is None, u.kind is None, -u.pick)):
            u.state, u.note = ("use", ()) if u.kind else ("ask" if u.options else "bad", ())
            if u.digest and u.state != "bad":
                first = seen.setdefault((u.digest, None), u)
                same = seen.setdefault((u.digest, u.gid), u)
                if same is not u or first is not u and u.gid is None:
                    if u.want is not True:
                        u.state, u.note = "off", ("fi_dup", {"p": (same if same is not u else first).rel})
                        continue
                elif first is not u and u.gid is not None:    # in zwei Verbindungen: beide bleiben, aber sichtbar
                    u.note = ("fi_dup_other", {"p": first.rel})
            if u.want is False:
                u.state, u.note = "off", ("fi_off", {})
            elif u.kind and u.gid is None:
                u.state = "ask"
        for g in self.groups:
            mine = [u for u in self.units if u.gid == g.gid and u.state == "use"]
            for u in mine:
                has = self.full.get(KINDS[u.kind][1] or u.kind)
                if has and u.want is not True:
                    u.state, u.note = "off", ("fi_full", {"p": has})
            mine, slots = [u for u in mine if u.state == "use"], {}
            for u in mine:
                slot = KINDS[u.kind][1]
                if slot:
                    slots.setdefault(slot, []).append(u)
            for us in slots.values():
                win = max(us, key=lambda u: u.pick)            # zuletzt gewählt, sonst das erste
                for u in us:
                    if u is not win:
                        u.state, u.note = "off", ("fi_slot", {"p": win.name})
            eps = [u for u in mine if u.kind == "eps" and u.state == "use"]
            named = Counter(u.together[0] for u in eps if u.together)
            for u in eps:                                     # dieselben Proben in mehreren Dateien: Zeitreihe oder Wiederholung?
                if u.together and named[u.together[0]] > 1 and not u.sure:
                    u.state, u.note = "ask", ("fi_eps_time", {})
                elif len(eps) > 1 and not u.note:             # ε kennt einen Datensatz je Verbindung
                    u.note = ("fi_eps_set", {"n": len(eps)})
            if not eps and "eps" not in self.full:
                for u in mine:
                    if u.kind == "photo" and u.state == "use":
                        u.state, u.note = "ask", ("fi_photo_eps", {})

    def choices(self, u) -> tuple:
        """Messarten, die der Nutzer wählen kann (leer: nichts zu wählen)."""
        if u.options:
            return u.options
        if u.kind in ("eps", "uvkin"):
            return "eps", "uvkin"
        if u.kind in ("structure", "scheme") and u.path.lower().endswith(".cdxml"):
            return "structure", "scheme"
        return ()

    # -- Ändern ----------------------------------------------------------------------------------------
    def group(self, gid):
        return next((g for g in self.groups if g.gid == gid), None)

    def of(self, gid, state=None):
        return [u for u in self.units if u.gid == gid and (state is None or u.state == state)]

    def _next(self):
        self.picks += 1
        return self.picks

    def set_use(self, units, on):
        for u in units:
            u.want = bool(on)
            if on:
                u.pick = self._next()
        self.check()

    def set_kind(self, units, kind):
        for u in units:
            if kind in self.choices(u):
                u.kind, u.sure, u.want = kind, True, None if u.want is False else u.want
                u.pick = self._next()
                if not u.options:
                    u.options = self.choices(u) or (kind,)
                u.together = u.together or (_together(u) if kind == "eps" else None)
        self.check()

    def move(self, units, gid):
        for u in units:
            if u.gid != gid:
                u.gid, u.gwhy = gid, ("fi_g_user", {})
        self.groups = [g for g in self.groups if g.gid == gid or any(u.gid == g.gid for u in self.units)]
        self.check()

    def problem(self, name, gid=None) -> tuple:
        """Grund, warum eine Verbindung so nicht heißen kann, sonst ()."""
        from elucida.core.uvvis import safe_name
        name = (name or "").strip()
        if not name or not safe_name(name).strip(" ._") or name.startswith("."):
            return "fi_name_empty", {}
        low = safe_name(name).casefold()
        if low.split(".")[0] in {"con", "prn", "aux", "nul", *(f"{x}{k}" for x in ("com", "lpt") for k in range(1, 10))} or name[-1] == ".":
            return "fi_name_bad", {"n": name}
        if any(g.gid != gid and safe_name(g.name.strip()).casefold() == low for g in self.groups):
            return "fi_name_twice", {"n": name}
        return ()

    def rename(self, gid, name) -> tuple:
        bad = self.problem(name, gid)
        if not bad:
            self.group(gid).name = name.strip()
        return bad

    def split(self, units, name) -> tuple:
        """Gewählte Messungen in eine neue Verbindung."""
        bad = self.problem(name)
        if bad or not units:
            return bad
        g = Group(max([g.gid for g in self.groups] + [-1]) + 1, name.strip(), ("fi_g_user", {}))
        self.groups.append(g)
        self.move(units, g.gid)
        return ()

    def merge(self, gid, into):
        self.move(self.of(gid), into)
        self.groups = [g for g in self.groups if g.gid != gid]
        self.check()

    def suggest(self, units) -> str:
        """Vorschlag für den Namen einer neuen Verbindung aus den gewählten Dateien."""
        for u in units:
            for n in FN.runs(u.stem):
                if not self.problem(n.label):
                    return n.label
        return ""

    def renamed(self, g) -> str | None:
        """Name, unter dem die Verbindung im Zielprojekt angelegt wird, falls es ihren dort schon gibt."""
        from elucida.core.uvvis import safe_name
        name, k = safe_name(g.name), 2
        mine = {safe_name(x.name).casefold() for x in self.groups if x is not g}
        if name.casefold() not in self.taken:
            return None
        while f"{name}_{k}".casefold() in self.taken | mine:
            k += 1
        return f"{name}_{k}"

    def counts(self) -> dict:
        return Counter(u.state for u in self.units)

    def todo(self) -> list:
        """[(Gruppe, [Messungen in Ladereihenfolge])] mit mindestens einer Messung."""
        out = []
        for g in self.groups:
            us = sorted(self.of(g.gid, "use"), key=lambda u: ORDER.index(u.kind))
            if us:
                out.append((g, us))
        return out
