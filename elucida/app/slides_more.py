"""elucida/app/slides_more.py - Abbildungen für „Folien aus Auswahl“, die nicht aus der Hauptabbildung ihres Tabs kommen: Packung und
Pulverdiffraktogramm (X-Ray), Orbitalbilder (DFT), NTO (Overlay). Dieselben Bilder und Unterschriften wie in der SI.

cards: nur gewählte Karten (Tab „Export“). Packung, PXRD und NTO haben ihren eigenen Schalter „In die SI“, den lesen die Tabs selbst."""
from __future__ import annotations

from pathlib import Path

from elucida.core import uvvis as core
from elucida.tabs import export as EXPORTTAB


def xray(main, cards=False):
    """Kristallstruktur, Packung, PXRD; die Struktur ohne ihre Karte nicht, auch wenn Packung oder PXRD gewählt sind."""
    blocks = main.si_xray_part()
    if not cards or EXPORTTAB.is_on(main, "xray", _structure_id(main)):
        return blocks
    out, drop = [], False
    for b in blocks:
        if b[0] == "image":
            drop = Path(str(b[1])).stem.endswith("_xray")
        elif b[0] != "figcap":
            drop = False
        if not drop:
            out.append(b)
    return out


def _structure_id(main):
    return "structure" if any(pid == "structure" for _l, _p, pid in EXPORTTAB.parts(main, "xray")) else ""


def orbitals(main, folder, cards=False):
    """Je Geometrie ihre Orbitalbilder; deren Unterschrift steht in der SI als Text."""
    tab, out = main.dft_tab, []
    for n, e in enumerate(tab.entries()):
        name = e.get("name") or Path(e.get("file") or "").stem
        if not e.get("orbitals") or tab.geometry(e) is None or cards and not EXPORTTAB.is_on(main, "dft", "orb:" + core.safe_name(name)):
            continue
        out += [("figcap", b[1]) if b[0] == "text" else b for b in tab.orbital_blocks(e, name, folder, n)]
    return out


def nto(main, folder, name):
    return main.ov_tab.nto.si_blocks(folder, name) if (main.ov_state.get("nto") or {}).get("items") else []
