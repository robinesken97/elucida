"""elucida/tabs/scheme_object.py - Reaktionsschema als bearbeitbares ChemDraw-Objekt, auch ohne .cdx neben der Datei.

ChemDraw nimmt in einem Objekt nur CDX an (CDXML geprüft mit ChemDraw 22: das Objekt öffnet sich nicht). Fehlt die .cdx, wandelt der
Zeicheneditor die gerade geöffnete Datei um. Das gilt nur, wenn er dabei nichts verliert: gleiche Objekte (`losses` beim Öffnen)
und jede Beschriftung noch da; sonst bleibt es beim Bild. Die Datei selbst und ihr Ordner werden nie beschrieben."""
from __future__ import annotations

import base64
from collections import Counter
from pathlib import Path


def labels(cdxml):
    """Alle Beschriftungen einer CDXML ohne Leerraum, als Menge mit Anzahl (die Aufteilung in Textläufe zählt nicht).
    Von ChemDraw berechnete Anzeigen (`objecttag`, z. B. R/S) gehören nicht dazu: sie entstehen dort neu."""
    import xml.etree.ElementTree as ET
    out = Counter()

    def walk(el):
        for c in el:
            if c.tag == "t":
                out["".join("".join(c.itertext()).split())] += 1
            elif c.tag != "objecttag":
                walk(c)
    walk(ET.fromstring(cdxml))
    return out


def converted(editor, cdxml, folder):
    """CDX zu einer CDXML ohne eigene .cdx -> Pfad im Arbeitsordner `folder` oder None (kein Editor, Verlust, Fehler)."""
    from elucida.app import drawing_editor as DE
    p = Path(cdxml).resolve()
    if p.suffix.lower() != ".cdxml" or not p.is_file():
        return None
    sha = DE.fingerprint(p)
    out = Path(folder) / f"{p.stem}_{sha[:12]}.cdx"           # je Stand der Datei eine: nur einmal umwandeln
    if out.is_file():
        return out
    if editor is None or getattr(editor, "view", None) is None:
        return None
    if not editor.wait_ready() or editor.dirty or editor.lossy or editor.path != p or editor.expected != sha:
        return None
    try:
        got = editor._js("window.elucida.snapshot()")
        data = base64.b64decode(got["cdx"], validate=True)
        if not data.startswith(b"VjCD0100") or labels(p.read_bytes()) - labels(got["cdxml"]):    # mehr ist erlaubt: N, O … ohne eigenen Text
            return None
    except (RuntimeError, ValueError, KeyError, SyntaxError):
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".cdxml").write_bytes(p.read_bytes())     # für die Zeichnungen neben der Word-Datei: das Original
    out.write_bytes(data)
    return out
