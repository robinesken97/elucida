"""Wege aus der App zu den Dateien: die Datei hinter einem Eintrag und die Ordner der Verbindung und des Projekts."""
import os
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from elucida.app import project as PRJ
from elucida.app.exporting import reveal as show_file  # noqa: F401  (Datei markiert im Explorer bzw. Finder)
from elucida.app.i18n import T

FIRST = ("file", "files", "path", "bruker", "dta")           # die Messung vor Struktur, Foto und Zusatzdateien
TAB_SUB = {"fluo": "fluorescence"}                            # Tab-Schlüssel, die in `PRJ.DATA_SUB` anders heißen


def files_of(data) -> list:
    """Vorhandene Dateien und Messordner, die in einem Stück Zustand stehen (Pfad, Liste, Eintrag), ohne doppelte."""
    out = []

    def walk(x):
        if isinstance(x, dict):
            for k in sorted(x, key=lambda k: FIRST.index(k) if k in FIRST else len(FIRST)):
                walk(x[k])
        elif isinstance(x, (list, tuple)):
            for y in x:
                walk(y)
        elif isinstance(x, (str, Path)) and len(str(x)) < 1000 and os.path.isabs(x) and str(x) not in out and os.path.exists(x):
            out.append(str(x))
    walk(data)
    return out


def folders(project_dir, publication_dir=None, tab=None) -> list:
    """[(Schlüssel, Ordner)] zum Öffnen; nur was es gibt. tab: Tab, dessen Messdaten gemeint sind."""
    out = []
    if project_dir:
        p = Path(project_dir)
        data = p / "data" / PRJ.DATA_SUB.get(TAB_SUB.get(tab, tab), "?") if tab != "compound" else p / PRJ.STRUCTURES
        if tab == "syn" and not data.is_dir():
            data = p / PRJ.STRUCTURES
        out = [("compound", p), ("data", data if data.is_dir() else p / "data"), ("figures", p / PRJ.FIGURES),
               ("tables", p / PRJ.TABLES), ("si", p / PRJ.SI_DIR)]
    if publication_dir:
        out.append(("project", Path(publication_dir)))
    return [(k, d) for k, d in out if d.is_dir()]


def fill_menu(menu, main):
    """Menü am Ordner-Knopf: jedes Mal neu, Exporte legen Ordner an."""
    menu.clear()
    tab = main._tab_key
    for key, d in folders(main.project_dir, main.publication_dir, tab):
        text = T("place_" + key)
        if key == "data" and d.name not in ("data", PRJ.STRUCTURES):
            text = T("place_data_of", tab=T(main._tab_spec(tab)[3]) if tab != "eps" else T("tab_eps"))
        elif key == "data" and d.name == PRJ.STRUCTURES:
            text = T("place_structures")
        if key == "project":
            menu.addSeparator()
        menu.addAction(text, lambda d=d: QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))).setToolTip(str(d))
