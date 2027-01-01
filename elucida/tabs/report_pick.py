"""elucida/tabs/report_pick.py - Zahlen aus Berichten (PDF, Bild, Text) bestätigen: Kandidaten mit Bildausschnitt, nichts vorgewählt.

Gemeinsam für Elementaranalyse (IR + EA) und Peaktabellen (HPLC + TGA); gelesen wird in formats/report_tables.py. Ohne Textebene
läuft die Texterkennung im Hintergrund (core/ocr.start), bis dahin gibt es keine Kandidaten."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from elucida.app import panel as P
from elucida.app.i18n import T
from elucida.core import ocr as OCR
from elucida.formats import report_tables as RT

CROP_W, CROP_H = 312, 26                                      # Ausschnitt in der Karte: Breite unter dem Kästchen, Zeilenhöhe


def read(tab, path, reader):
    """-> (Ergebnis von `reader(path, items)` oder None, Zustand „“ | „running“ | „missing“ | Fehlertext)."""
    if not path or not Path(path).exists():
        return None, T("hcell_gone", f=Path(path or "").name) if path else ""
    key = ("report", reader.__name__, str(path))
    if key in tab.main.extra_cache:
        return tab.main.extra_cache[key], ""
    items = None
    try:
        if tab.cache(("reportocr", str(path)), lambda: RT.needs_ocr(path)):
            res = OCR.start(tab.main, path)
            if res is None:
                return None, "running"
            if "error" in res:
                return None, res["error"]
            items = res["items"]
        return tab.cache(key, lambda: reader(path, items)), ""
    except (OSError, ValueError) as ex:
        return None, str(ex)


def signals(d):
    """Signale eines Textberichts mit mehreren Tabellen -> [(„DAD1 A, 254 nm“, Nummer der Tabelle)], sonst []. Gleich benannte: wie gedruckt."""
    names = [t.get("signal") for t in d["tables"]] if d else []
    short = [f"{t['detector']}, {t['wavelength']:g} nm" if t["wavelength"] else s for t, s in zip(d["tables"], names)] if all(names) and names else []
    names = short if len(set(short)) == len(names) else names
    return [(s, i) for i, s in enumerate(names)] if len(names) > 1 and all(names) else []


def state_text(state):
    return {"": "", "running": T("ms_ocr_running"), "missing": T("ocr_missing")}.get(state, state)


def pixmap(crop, ratio=1.0, w=CROP_W, h=CROP_H):
    """Bildausschnitt in natürlicher Lesegröße: höchstens w × h Punkte, nie vergrößert über die Zeilenhöhe."""
    a = np.ascontiguousarray(crop[..., :3])
    img = QImage(a.data, a.shape[1], a.shape[0], 3 * a.shape[1], QImage.Format_RGB888).copy()
    pm = QPixmap.fromImage(img.scaled(round(w * ratio), round(h * ratio), Qt.KeepAspectRatio, Qt.SmoothTransformation))
    pm.setDevicePixelRatio(ratio)
    return pm


class CandRow(QWidget):
    """Kandidat: gelesene Zahl mit Schalter rechts, darunter der Bildausschnitt; `extra` nimmt weitere Felder auf (Element, Lesart).
    tick(Kennung, an) beim Ankreuzen."""

    def __init__(self, tick):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 4)
        v.setSpacing(3)
        self.name, self.box, self.pic, self.extra = P.NameLabel(), P.Toggle(), QLabel(), P.Topic()
        for w in (P.row(self.name, self.box), self.pic, self.extra):
            v.addWidget(w)
        self.extra.hide()
        self.shown = None
        self.box.clicked.connect(lambda on: tick(self.key, on))

    def show_cand(self, key, text, crop, on, tip=""):
        if self.name.text() != text:
            self.name.setText(text)
            self.box.setAccessibleName(text)
        self.box.setChecked(on)
        self.box.setToolTip(tip)
        if self.shown != key:
            self.shown = key
            self.pic.setVisible(crop is not None and crop.size > 0)
            if crop is not None and crop.size:
                self.pic.setPixmap(pixmap(crop, self.devicePixelRatioF()))
                self.pic.setAccessibleName(tip or text)


# ---------------------------------------------------------------------------- Peaktabellen
PEAK_Q = (("rt", "t_R"), ("area", "area"), ("height", "height"), ("area_pct", "percent"))


def peak_rows(d):
    """Zeilen aller Peaktabellen eines Berichts -> [dict(id, table, cells {Größe: Kandidat}, crop, row)]."""
    out = []
    for i, t in enumerate(d["tables"]):
        for k, r in enumerate(t["rows"]):
            cells = {q: r["cells"][c] for c, q in PEAK_Q if c in r["cells"]}
            out.append({"id": f"{i}.{k}", "table": t, "cells": cells, "name": (r["cells"].get("name") or {}).get("text", ""), "crop": r["crop"],
                        "row": r["row"]})
    return out


def peak_value(c, pick):
    """Wert einer Zelle: eindeutig gelesen, sonst die Lesart, die der Nutzer gewählt hat, sonst None."""
    if c["ambiguous"]:
        return pick if pick in c["readings"] else None
    return c["value"]


def peak_entry(row, picks):
    """Bestätigte Zeile für den Zustand des Tabs: nur Zahlen, die feststehen."""
    vals = {q: peak_value(c, (picks or {}).get(f"{row['id']}:{q}")) for q, c in row["cells"].items()}
    return {"id": row["id"], "name": row["name"], **{q: v for q, v in vals.items() if v is not None}}


# ---------------------------------------------------------------------------- Elementaranalyse
def ea_rows(d, elements):
    """Zahlen der Elementaranalyse zum Bestätigen -> ([dict(id, element | None, value (Text mit Punkt), run, crop, row)], Zahl der
    nicht gezeigten berechneten und abgeleiteten Werte). Mehrdeutige Zahlen: je Lesart eine Zeile."""
    out, hidden = [], 0
    for k, c in enumerate(d["values"] + d["unlabelled"]):
        if c["role"] in ("calc", "derived"):
            hidden += 1
            continue
        if c["element"] is not None and c["element"] not in elements:
            continue
        if c["ambiguous"]:
            texts = [f"{v:g}" for v in c["readings"] if v <= 100]
        else:
            texts = [c["text"].rstrip("% ").replace(",", ".")] if c["value"] is not None else []
        out += [{"id": f"{k}.{j}", "element": c["element"], "value": t, "run": c["run"], "crop": c["crop"], "row": c["row"]}
                for j, t in enumerate(texts)]
    return out, hidden
