"""elucida/core/nmr_look.py - Farben eigener NMR-Spektren, dieselben am Bildschirm (`tabs/nmr_web.py`) und in der
SI-Abbildung (`tabs/nmr_view.py`). Vorgabe wie in MNova. Gespeichert wird nur, was abweicht: `s["look"] = {Name: "#rrggbb"}`."""
from __future__ import annotations

import colorsys
import re

LOOK = {"curve": "#800000", "labels": "#000080", "integrals": "#008000", "values": "#000080", "solvent": "#808080",
        "axis": "#000000", "marks": "#000000", "positive": "#ff0000", "negative": "#1f4fbf"}   # positive/negative: Höhenlinien (2D)
# so hießen die Farben in `s["view"]`, bevor es `s["look"]` gab: dort von Hand Gesetztes gilt weiter
VIEW_KEYS = {"spectrum_color": "curve", "peak_label_color": "labels", "integral_bracket_color": "integrals",
             "integral_value_color": "values", "solvent_label_color": "solvent", "axis_color": "axis", "mark_color": "marks"}


def look(s):
    """Farben eines Spektrums; Unbekanntes und Unlesbares fällt auf die Vorgabe zurück."""
    old = s.get("view") or {}
    own = {n: old[k] for k, n in VIEW_KEYS.items() if k in old}
    own.update(s["look"] if isinstance(s.get("look"), dict) else {})
    return {k: own[k].lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", str(own.get(k, ""))) else v for k, v in LOOK.items()}


def set_color(s, name, color=None):
    """Eine Farbe setzen; None oder die Vorgabe selbst: Eintrag weg. -> True, wenn sich etwas geändert hat."""
    if name not in LOOK or (color is not None and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(color))):
        raise ValueError(f"{name}: {color}")
    before = look(s)
    own = dict(s.get("look") or {})
    own.pop(name, None)
    for k in [k for k, n in VIEW_KEYS.items() if n == name and k in (s.get("view") or {})]:
        del s["view"][k]
    if color is not None and color.lower() != LOOK[name]:
        own[name] = color.lower()
    if own:
        s["look"] = own
    else:
        s.pop("look", None)
    return look(s) != before


def on_dark(color):
    """Dieselbe Farbe lesbar auf dunklem Grund: Farbton bleibt, Helligkeit mindestens 72 %."""
    r, g, b = (int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, li, sat = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(h, max(li, 1 - li, 0.72), min(sat, 0.85))
    return "#" + "".join(f"{round(v * 255):02x}" for v in (r, g, b))
