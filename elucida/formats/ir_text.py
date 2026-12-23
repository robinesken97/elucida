"""elucida/formats/ir_text.py - IR-Spektrum aus einer einfachen Textdatei (zwei Spalten: Wellenzahl, Signal).

Ob Transmission oder Absorbanz, steht nur im Spaltenkopf oder in den Zeilen darüber; fehlt es, bleibt `kind` None und der
Nutzer wählt (nie aus dem Kurvenverlauf geraten). Rückgabe wie `opus.read_opus`.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.formats import textdata as TD
from elucida.formats.jcamp import transmittance_percent

_WN = re.compile(r"wave\s*num|wellenzahl|cm\s*\^?[-−⁻]\s*[1¹]|1/cm", re.I)
_OTHER_X = re.compile(r"\b(?:nm|µm|um|micro(?:n|met)\w*|wavelength|wellenl\w*|raman)\b", re.I)
_T = re.compile(r"%\s*T\b|\bT\s*[\[(]?%|transmit|transmission|durchl", re.I)
_A = re.compile(r"absorb|extinktion|\babs\b|\bA\.?U\.?\b", re.I)


def read_ir_text(path, kind: str | None = None, dec: str | None = None) -> dict:
    """-> dict(wn, y, kind „T“ (in %) | „A“ | None, name, scaled (Anteil × 100), stated (dict: x_unit/kind aus der Datei
    belegt?), heads). `kind` und `dec` = Angaben des Nutzers; widerspricht `kind` dem Spaltenkopf, wird abgelehnt.
    Mehr als zwei Zahlenspalten oder mehrere Tabellen: ablehnen (Zuordnung unklar)."""
    name = Path(path).name
    d = TD.find_tables(path, dec=dec)
    if len(d["tables"]) != 1 or d["tables"][0]["data"].shape[1] != 2:
        raise ValueError(T("rd_ir_two", name=name, n=d["tables"][0]["data"].shape[1], m=len(d["tables"])))
    t = d["tables"][0]
    head = t["heads"] or ["", ""]
    above = " ".join(t["above"])
    x_head, y_head = head[0], head[1]
    if _OTHER_X.search(x_head) or not any(head) and _OTHER_X.search(above):
        raise ValueError(T("rd_ir_xunit", name=name, unit=x_head or above[:60]))
    is_t, is_a = bool(_T.search(y_head)), bool(_A.search(y_head))
    if not (is_t or is_a):                                 # Kopf ohne Angabe: Zeilen darüber
        is_t, is_a = bool(_T.search(above)), bool(_A.search(above))
    found = "T" if is_t and not is_a else "A" if is_a and not is_t else None
    if kind and found and kind != found:
        raise ValueError(T("rd_ir_kind", name=name, head=y_head or above[:60]))
    kind = kind or found
    a = t["data"][np.isfinite(t["data"]).all(axis=1)]
    y, scaled = transmittance_percent(a[:, 1], name) if kind == "T" else (a[:, 1], False)
    return {"wn": a[:, 0], "y": y, "kind": kind, "name": Path(path).stem, "scaled": scaled, "heads": head,
            "stated": {"x_unit": bool(_WN.search(x_head) or _WN.search(above)), "kind": found is not None}}
