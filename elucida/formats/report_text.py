"""elucida/formats/report_text.py - Berichte als Textdatei: „Area Percent Report“ der Agilent ChemStation (`read_area_percent`)
und „Name: Wert“-Listen von Elementaranalysatoren (`read_ea_text`). Ergebnis im Aufbau von `report_tables`, ohne Bildausschnitt.

Geprüft an öffentlichen Dateien:
- ChemStation: *_Report.TXT (UTF-16, fünf DAD-Signale je Datei, englisch). Spalten nach der Linie „----|-------|…“, nie nach
  Leerzeichen. Die Flächen müssen die Zeile „Totals“ ergeben, sonst wird abgelehnt (abgeschnitten oder nicht verstanden). Ein Signal
  ohne Tabelle liefert nichts; wie ein Bericht ganz ohne Peaks aussieht, ist nicht belegt.
- Elementaranalysator: eine Analyse je Datei, Zeilen „Weight  [mg]:“, „C  [%]:“, „S/IR  [%]:“, „C  Factor:“, „C  Area:“.
  Gelesen werden nur die Zeilen mit [%]. „S/IR“ und „S/TCD“ sind zwei Detektoren: ohne Element, der Nutzer ordnet zu.
  Dateien ohne solche Zeilen (Datensatz ohne Kopf) nennen die Bedeutung ihrer Zahlen nicht und werden abgelehnt.
"""
from __future__ import annotations

import re
from pathlib import Path

from elucida.app.i18n import T
from elucida.formats import textdata as TD

_TITLE = re.compile(r"^\s*Area Percent Report\s*$")
_SIGNAL = re.compile(r"^Signal\s+\d+\s*:\s*(\S.*?)\s*$")
_RULER = re.compile(r"^-+(?:\|-+){3,}\|?\s*$")
_TOTALS = re.compile(r"^Totals\s*:\s+(\S+)")
_NUM = re.compile(r"\d+(?:\.\d+)?(?:e[-+]?\d{1,2})?")
_PCT_LINE = re.compile(r"^\s*(\S+)\s*\[%\]\s*:\s*(\S+)\s*$")
_WEIGHT = re.compile(r"^\s*Weight\s*\[mg\]\s*:", re.M)
_MAX = 4_000_000                                              # Byte: Berichte sind klein, Messdaten nicht


def _lines(path):
    """Zeilen einer kleinen Textdatei; [] bei allem anderen (binär, zu groß, nicht lesbar)."""
    try:
        p = Path(path)
        return TD.read_lines(p)[0] if p.is_file() and p.stat().st_size <= _MAX else []
    except (OSError, ValueError):
        return []


def kind(path) -> str | None:
    """„peaks“ (Area Percent Report), „ea“ (Elementaranalyse) oder None, nur am Inhalt erkannt."""
    lines = _lines(path)
    if any(_TITLE.match(ln) for ln in lines[:200]):
        return "peaks"
    head = lines[:60]
    return "ea" if any(_WEIGHT.match(ln) for ln in head) and any(_PCT_LINE.match(ln) for ln in head) else None


def _cand(text, value, n, row, **kw):
    return {"text": text, "value": value, "ambiguous": False, "readings": [], "page": 1, "line": n, "row": row.strip()[:160], "bbox": None,
            "source": "text", "crop": None, **kw}


# ------------------------------------------------------------------------------------------------- Agilent ChemStation
def _cut(line, spans):
    """Felder einer Zeile an den Spalten der Linie; None, wenn auf einer Trennstelle oder hinter der Tabelle etwas steht."""
    line = line.rstrip()
    edge = {a - 1 for a, _b in spans[1:]} | set(range(spans[-1][1], len(line)))
    if any(k < len(line) and line[k] != " " for k in edge):
        return None
    return [line[a:b].strip() for a, b in spans]


def _columns(names, units):
    """Spaltenkopf und Einheit -> [(Art | None, Kopf, Einheit)]; None, wenn Zeit, Fläche oder Flächen-% nicht genau einmal da sind."""
    out = []
    for name, unit in zip(names, units):
        u = unit.strip("[] ")
        k = {"Peak": "number", "RetTime": "rt", "Type": "type", "Height": "height"}.get(name)
        if name == "Area":
            k = "area_pct" if u == "%" else "area"
        out.append((k, name, "" if k == "number" else u))
    kinds = [k for k, _n, _u in out if k]
    return out if {"number", "rt", "area", "area_pct"} <= set(kinds) and len(set(kinds)) == len(kinds) else None


def read_area_percent(path) -> dict:
    """„Area Percent Report“ -> wie `report_tables.read_peaks`, je Signal eine Tabelle; dazu `signal` (gedruckte Bezeichnung)."""
    name, lines = Path(path).name, _lines(path)
    bad = lambda k: ValueError(T("rd_rep_txt_row", name=name, n=k + 1))                     # noqa: E731
    tables, signal, k = [], "", next((i for i, ln in enumerate(lines) if _TITLE.match(ln)), len(lines))
    while k < len(lines):
        m = _SIGNAL.match(lines[k])
        if m:
            signal = m[1]
        if not _RULER.match(lines[k]):
            k += 1
            continue
        rule, edges = lines[k].rstrip().rstrip("|"), [-1]
        edges += [i for i, c in enumerate(rule) if c == "|"] + [len(rule)]
        spans = [(a + 1, b) for a, b in zip(edges, edges[1:])]
        names, units = _cut(lines[k - 2], spans), _cut(lines[k - 1], spans)
        cols = _columns(names, units) if names and units else None
        if cols is None or not signal:
            raise bad(k)
        rows, start = [], k
        k += 1
        while k < len(lines) and not _TOTALS.match(lines[k]):
            f = _cut(lines[k], spans)
            if f is None or any(not _NUM.fullmatch(t) for t, (q, _n, _u) in zip(f, cols) if q != "type") or f[0] != str(len(rows) + 1):
                raise bad(k)
            cells = {q: _cand(t, float(t) if q != "type" else None, k + 1, lines[k], unit=u) for t, (q, _n, u) in zip(f, cols) if q}
            rest = [_cand(t, float(t), k + 1, lines[k], why=n) for t, (q, n, _u) in zip(f, cols) if not q]
            rows.append({"cells": cells, "unassigned": rest, "page": 1, "line": k + 1, "row": lines[k].strip()[:160], "crop": None,
                         "source": "text", "bbox": None})
            k += 1
        total = _TOTALS.match(lines[k])[1] if k < len(lines) else ""
        area = sum(r["cells"]["area"]["value"] for r in rows)
        if not rows or not _NUM.fullmatch(total) or abs(area - float(total)) > 2e-5 * float(total):     # gedruckt: sechs Stellen
            raise ValueError(T("rd_rep_txt_total", name=name, signal=signal))
        lam = re.search(r"\bSig=(\d{3})(?=,|\s|$)", signal)
        tables.append({"page": 1, "line": start - 1, "dec": ".", "signal": signal, "detector": signal.split(",")[0].strip(),
                       "wavelength": float(lam[1]) if lam else None, "rows": rows,
                       "columns": [{"kind": q, "head": n, "unit": u} for q, n, u in cols],
                       "area_pct_sum": sum(r["cells"]["area_pct"]["value"] for r in rows)})
        signal = ""
        k += 1
    return {"source": "text", "tables": tables}


# ------------------------------------------------------------------------------------------------- Elementaranalyse
def read_ea_text(path) -> dict:
    """Prozentzeilen eines Elementaranalysators -> wie `report_tables.read_ea`, dazu `sample` (Zeile „Name:“)."""
    from elucida.formats.report_tables import ELEMENTS, _evidence, number
    name, lines = Path(path).name, _lines(path)
    hits = [(k, m[1], m[2]) for k, m in ((k, _PCT_LINE.match(ln)) for k, ln in enumerate(lines)) if m]
    if kind(path) != "ea":
        raise ValueError(T("rd_ea_txt_head", name=name))
    keys = [el for _k, el, _t in hits]
    if len(set(keys)) < len(keys) or sum(bool(_WEIGHT.match(ln)) for ln in lines) > 1:
        raise ValueError(T("rd_ea_txt_many", name=name))
    dec = _evidence([{"text": t} for _k, _el, t in hits])
    values, loose = [], []
    for k, el, t in hits:
        c = number(t, dec)
        low = c["value"] if c["value"] is not None else min(c["readings"], default=None)
        if low is None or not 0 <= low <= 100:                # „n.a.“ oder kein Prozentwert: keine Zahl zum Übernehmen
            continue
        c = _cand(t, c["value"], k + 1, lines[k], unit="%", role=None) | {q: c[q] for q in ("ambiguous", "readings")}
        if el in ELEMENTS:
            values.append(dict(c, element=el, run=""))
        else:
            loose.append(dict(c, element=None, run=el, why=el))
    sample = next((ln.partition(":")[2].strip() for ln in lines if re.match(r"\s*Name\s*:", ln)), "")
    return {"source": "text", "dec": dec, "values": values, "unlabelled": loose, "sample": sample}
