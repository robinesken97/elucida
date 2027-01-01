"""README.txt im Projektordner: erklärt den Aufbau, wenn jemand den Ordner ohne Elucida öffnet (Nutzerwunsch 2027-01-01).

Entsteht beim Export, englisch wie alles Exportierte. Eine fremde oder geänderte README.txt wird nie angefasst: überschrieben
wird nur die eigene, unveränderte Fassung (Prüfsumme in `.elucida/readme.json`), und eine gelöschte kommt nicht wieder."""
import hashlib
import json
from pathlib import Path

from elucida import replace_file
from elucida.app import project as PRJ
from elucida.core import images as IMG

NAME, MARK = "README.txt", "readme.json"
COMPOUND = (("data/", "copies of the loaded measurement and calculation files, one folder per method"),
            (PRJ.STRUCTURES + "/", "ChemDraw files of structures and reaction schemes, photographs"),
            (PRJ.FIGURES + "/", "exported figures"),
            (PRJ.TABLES + "/", "exported values (CSV, Excel, coordinates)"),
            (PRJ.SI_DIR + "/", "Supporting Information of this compound (text, Word, PDF)"),
            (PRJ.PROJECT_FILE, "settings of all evaluations; opens with Elucida"))
DATA_NOTES = ("data/overlay/ holds the spectra compared with a calculation, data/other/ figures from other programs.",
              "Outputs of quantum chemical calculations are stored with the evaluation that uses them: dft, overlay, ir or epr.")


def project_of(near):
    """Projektordner, zu dem ein Exportziel gehört: Verbindung, Reaktionspfad und Vergleich liegen höchstens drei Ebenen tiefer."""
    from elucida.app import publication as PUB
    p = Path(near).resolve()
    return next((d for d in (p, *p.parents[:3]) if (d / PUB.PUB_FILE).is_file()), None)


def _rows(rows, indent=""):
    w = max(len(a) for a, _b in rows)
    return [f"{indent}{a:<{w}}  {b}" for a, b in rows]


def text(pdir) -> str:
    """Inhalt; nennt nur Ordner, die es gibt, und jeden Reaktionspfad mit seinem Namen (sein Ordner heißt nach der Kennung)."""
    from elucida.app import publication as PUB
    pdir = Path(pdir)
    meta = PUB.load(pdir)
    top = [(PUB.PUB_FILE, "project file: details and order of the compounds; opens with Elucida")]
    if (pdir / "si.elucida").is_file():
        top.append(("si.elucida", "structure of the complete Supporting Information"))
    top += [(n + "/", t) for n, t in ((PUB.SI_DIR, "Supporting Information of the whole project"),
                                      (PUB.PACK_DIR, "data packages for a repository"),
                                      ("comparisons", "comparisons of several compounds: figures, tables, SI"),
                                      ("reaction_paths", "reaction energy profiles, see below")) if (pdir / n).is_dir()]
    top.append(("all other folders", "one folder per compound, each complete in itself"))
    out = ["This folder holds the data of one project.", "", "PROJECT", *_rows(top), "", "EACH COMPOUND", *_rows(COMPOUND), *DATA_NOTES,
           "Folders are only created when needed. The hidden folder .elucida holds previews and backups."]
    if any((pdir / c / n).is_dir() for c in meta["compounds"] for n in ("images", "exports")):
        out.append("Older compounds may have images/ (structures, photographs) and exports/ (all exported files) instead.")
    paths = [(f"reaction_paths/{x['uid']}/", " ".join(str(x.get("name") or "").split()) + end)
             for key, end in (("reaction_paths", ""), ("removed_reaction_paths", " (taken out of the project)"))
             for x in meta.get(key) or [] if (pdir / "reaction_paths" / str(x.get("uid"))).is_dir()]
    if paths:
        out += ["", "REACTION PATHS", *_rows(paths)]
    out += ["", "Elucida: https://github.com/robinesken97/elucida",
            "This file is updated with each export as long as nobody edits it. Once edited or deleted, it is left alone."]
    return "\n".join(out) + "\n"


def _sum(data):
    return hashlib.sha256(data).hexdigest()


def update(near):
    """Nach einem Export in `near`: README.txt anlegen oder die eigene auffrischen. -> Pfad, wenn geschrieben. Ein Fehler (Ordner
    schreibgeschützt, Netzlaufwerk weg) hält den Export nie auf."""
    try:
        pdir = project_of(near)
        if pdir is None or pdir.name == PRJ.QUICK_NAME and pdir.parent == IMG.app_data_dir().resolve():   # interner Ordner
            return None
        f, mark = pdir / NAME, pdir / PRJ.WORK / MARK
        known = json.loads(mark.read_text(encoding="utf-8")).get("sha256") if mark.is_file() else None
        now = _sum(f.read_bytes()) if f.exists() else None
        if now != known:                                      # fremd, von Hand geändert oder gelöscht
            return None
        data = text(pdir).replace("\n", "\r\n").encode("utf-8")
        if now == _sum(data):
            return None
        mark = PRJ.work_dir(pdir) / MARK
        tmp = mark.with_name("readme.tmp")
        tmp.write_bytes(data)
        replace_file(tmp, f)
        mark.write_text(json.dumps({"sha256": _sum(data)}), encoding="utf-8")
        return f
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
