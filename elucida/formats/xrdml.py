"""elucida/formats/xrdml.py - gemessenes Pulverdiffraktogramm (`read_powder`): PANalytical XRDML, sonst Textspalten (`xy.read_xy`).

Geprüft an öffentlichen Dateien im Schema 1.6 (Data Collector 5.4, Empyrean): eine Messung mit einem Scan, 2θ aus Anfang und
Ende gleichmäßig verteilt, Intensitäten als „counts“. Alles andere (mehrere Scans, Schwächerfaktoren, einzelne Winkel, andere Achse
oder Einheit, abgebrochene Messung) wird mit Grund abgelehnt statt geraten. Die Zählraten bleiben, wie sie in der Datei stehen.
"""
from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree as ET

import numpy as np

from elucida.app.i18n import T
from elucida.formats.xy import read_xy


def is_xrdml(path) -> bool:
    try:
        with open(path, "rb") as fh:
            return b"<xrdMeasurements" in fh.read(4096)
    except OSError:
        return False


def _tag(el):
    return el.tag.rpartition("}")[2]


def read_xrdml(path) -> dict:
    """-> dict(x (2θ in °), y (Zählungen), anode („Cu“ … oder ""))."""
    name, raw = Path(path).name, Path(path).read_bytes()

    def bad(what):
        return ValueError(T("rd_xrdml", name=name, what=what))
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise bad("DOCTYPE")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as ex:
        raise bad(f"XML: {ex}") from None
    found = {}
    for el in root.iter():
        found.setdefault(_tag(el), []).append(el)
    if len(found.get("xrdMeasurement", ())) != 1 or len(found.get("scan", ())) != 1:
        raise bad(T("rd_xrdml_scans", n=len(found.get("scan", ()))))
    scan = found["scan"][0]
    if scan.get("status") != "Completed":
        raise bad(f"status {scan.get('status')}")
    if scan.get("scanAxis") != "Gonio":
        raise bad(f"scanAxis {scan.get('scanAxis')}")
    if "beamAttenuationFactors" in found:
        raise bad("beamAttenuationFactors")
    pos = [p for p in found.get("positions", ()) if p.get("axis") == "2Theta"]
    ends = {_tag(c): c.text for c in pos[0]} if len(pos) == 1 and pos[0].get("unit") == "deg" else {}
    ints = found.get("intensities", ())
    if set(ends) != {"startPosition", "endPosition"} or len(ints) != 1 or ints[0].get("unit") != "counts":
        raise bad("positions 2Theta, intensities")
    try:
        a, b = float(ends["startPosition"]), float(ends["endPosition"])
        y = np.array([float(v) for v in (ints[0].text or "").split()])
    except (TypeError, ValueError):
        raise bad("positions 2Theta, intensities") from None
    if len(y) < 10 or not 0 <= a < b < 180 or not np.isfinite(y).all():
        raise bad("positions 2Theta, intensities")
    anode = {(e.text or "").strip() for e in found.get("anodeMaterial", ())}
    return {"x": np.linspace(a, b, len(y)), "y": y, "anode": anode.pop() if len(anode) == 1 else ""}


def read_powder(path) -> dict:
    """Wie `read_xy`; XRDML am Inhalt erkannt, dann mit `anode`."""
    return read_xrdml(path) if is_xrdml(path) else read_xy(path)
