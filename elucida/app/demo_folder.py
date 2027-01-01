"""elucida/app/demo_folder.py - wo die Beispiele liegen; ohne deren Generatoren (`demo.py` lädt fast alle Tabs)."""
from __future__ import annotations

import functools
from pathlib import Path

from elucida.core import images as IMG

TEMPLATE_DIR = "Beispielvorlage"      # fertiges Beispielprojekt je Version und Einstellungen: Öffnen = Kopie
DEMO_DIRS = ("Beispielverbindung", "Beispielprojekt", "Beispielpublikation", TEMPLATE_DIR)   # im Datenordner (alte Namen mit)


@functools.lru_cache(maxsize=4)
def _demo_roots(base):
    return tuple((Path(base) / d).resolve() for d in DEMO_DIRS)


def is_demo(path) -> bool:
    """Liegt der Ordner in einem der Beispiele (Datenordner)? Die erscheinen nie in „Zuletzt geöffnet“."""
    try:
        p = Path(path).resolve()
        return any(p == r or r in p.parents for r in _demo_roots(str(IMG.app_data_dir())))
    except OSError:
        return False
