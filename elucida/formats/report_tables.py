"""elucida/formats/report_tables.py - Berichte als PDF oder Bild: Elementaranalyse (`read_ea`) und Peaktabellen von HPLC/GC
(`read_peaks`). Textebene zuerst (`ocr.text_items`), ohne sie Texterkennung (`ocr.recognise`). Textdateien: `report_text`.

Ergebnis sind immer nur Kandidaten zum Bestätigen, nichts wird übernommen, ergänzt oder korrigiert. Jeder Kandidat trägt
die gelesene Zeichenfolge (`text`), Seite, Zeile, Ort und Bildausschnitt. Zuordnungen (Element, berechnet/gefunden,
Spalte) stehen nur da, wenn der Bericht sie eindeutig nennt, sonst None mit Grund (`why`). Zahlen wie „1,234“ sind
mehrdeutig: `ambiguous` und beide Lesarten in `readings`; `value` nur, wenn andere Zahlen desselben Berichts das
Dezimalzeichen belegen. Flächen-% heißen area_pct und sind keine Massen-%. Kurven in Bildern werden nicht ausgelesen.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.core import ocr as OCR
from elucida.formats import report_text as TXT
from elucida.formats.ms_report import header_line

ELEMENTS = {"C", "H", "N", "S", "O", "F", "Cl", "Br", "I", "P", "B", "Si", "Se", "Na", "K", "Li", "Mg", "Ca", "Al", "Fe", "Co",
            "Ni", "Cu", "Zn", "Ru", "Rh", "Pd", "Ag", "Ir", "Pt", "Au", "Sn", "Ti", "Zr", "Mn", "Cr", "Mo", "W"}
_NAMES = {"carbon": "C", "kohlenstoff": "C", "hydrogen": "H", "wasserstoff": "H", "nitrogen": "N", "stickstoff": "N",
          "sulfur": "S", "sulphur": "S", "schwefel": "S", "oxygen": "O", "sauerstoff": "O"}
_NUMBER = re.compile(r"[-−+]?\d+(?:[.,]\d+)*")
_CALC = re.compile(r"\b(?:calc(?:d|ulated|\.)?|theor(?:y|etical|etisch|ie)?|ber(?:echnet)?|soll(?:wert)?|expected)\b", re.I)
_FOUND = re.compile(r"\b(?:found|gef(?:unden)?|gemessen|measured|istwert|experimental)\b", re.I)
_DERIVED = re.compile(r"\b(?:mean|average|mittel(?:wert)?|abw(?:eichung)?|dev(?:iation)?|diff(?:erence|erenz)?|std|sd|rsd|error|"
                      r"fehler|δ|ratio)\b|Δ|∆", re.I)
_HEAD_DE = re.compile(r"\b(?:probe|bearbeiter|auftrag|datum|kunde|labor|einwaage|seite)", re.I)      # Kopfdaten auf Deutsch
_INLINE = re.compile(r"(?<![A-Za-z0-9])([A-Z][a-z]?)\s*(?:\[?\(?%\)?\]?)?\s*[,:=]?\s*(\d{1,3}[.,]\d+)(?![\d.,]*\d)")


# ------------------------------------------------------------------------------------------------- Wörter, Zeilen, Zellen
def is_text(path) -> bool:
    """Weder PDF noch Bild: Textdatei eines Geräts (`report_text`), ohne Bildausschnitte."""
    return Path(path).suffix.lower() not in (".pdf", *OCR.IMAGE_EXT)


def needs_ocr(path) -> bool:
    """Bild oder PDF ohne Textebene (die Erkennung dauert etwa 1 s je Seite: im Hintergrund über `ocr.start`)."""
    if is_text(path):
        return False
    if Path(path).suffix.lower() != ".pdf":
        return True
    import pymupdf
    try:
        with pymupdf.open(str(path)) as doc:
            return not any(page.get_text("words") for page in doc)
    except Exception:
        raise ValueError(T("rd_rep_file", name=Path(path).name)) from None


def _items(path, items):
    """-> (Wörter, „text“ | „ocr“). `items` = schon erkannte Wörter (Cache von `ocr.start`)."""
    name = Path(path).name
    if Path(path).suffix.lower() not in (".pdf", *OCR.IMAGE_EXT):
        raise ValueError(T("rd_rep_file", name=name))
    if not needs_ocr(path):
        return OCR.text_items(path), "text"
    if items is None:
        res = OCR.run(path)
        if "error" in res:
            raise ValueError(T("rd_rep_no_ocr" if res["error"] == "missing" else "rd_rep_file", name=name))
        items = res["items"]
    return items, "ocr"


def _slope(words):
    """Schräglage einer Seite (dy/dx) aus Wörtern derselben erkannten Zeile; 0, wenn keine Zeile lang genug ist."""
    lines = {}
    for w in words:
        lines.setdefault(w["text"], []).append(w["bbox"])
    s = []
    for b in lines.values():
        a, z = min(b), max(b, key=lambda q: q[0])
        h = a[3] - a[1]
        dx, dy = (z[0] + z[2] - a[0] - a[2]) / 2, (z[1] + z[3] - a[1] - a[3]) / 2
        if dx > 6 * h and abs(dy) < 0.15 * dx:             # gleiche Texte in zwei Zeilen fallen durch die Steigung heraus
            s.append((dx, dy / dx))
    if not s:
        return 0.0
    s.sort(key=lambda t: t[1])
    half, acc = sum(dx for dx, _ in s) / 2, 0.0
    for dx, m in s:                                        # nach Länge gewichteter Median
        acc += dx
        if acc >= half:
            return m
    return 0.0


def _rows(items):
    """Wörter -> Zeilen nach ihrer Lage [dict(page, line (ab 1 je Seite), h, cells=[dict(text, x0, x1, bbox)], text)]."""
    out = []
    for page in sorted({it["page"] for it in items}):
        words = [it for it in items if it["page"] == page and it["word"].strip()]
        m = _slope(words)
        hs = [w["bbox"][3] - w["bbox"][1] for w in words]
        if not hs:
            continue
        H = float(np.median(hs))
        key = sorted(((w["bbox"][1] + w["bbox"][3]) / 2 - m * (w["bbox"][0] + w["bbox"][2]) / 2, w["bbox"][0], k)
                     for k, w in enumerate(words))
        rows = []
        for yc, _, k in key:
            if rows and yc - rows[-1][0] <= 0.45 * H:
                rows[-1][1].append(k)
                rows[-1][0] = yc if len(rows[-1][1]) < 2 else rows[-1][0] + (yc - rows[-1][0]) / len(rows[-1][1])
            else:
                rows.append([yc, [k]])
        for n, (yc, ks) in enumerate(rows, 1):
            cells = []
            for w in sorted((words[k] for k in ks), key=lambda w: w["bbox"][0]):
                t, b = w["word"].strip(), w["bbox"]
                gap = b[0] - cells[-1]["x1"] if cells else 1e9
                both = cells and _NUMBER.fullmatch(cells[-1]["last"].strip(";,")) and _NUMBER.fullmatch(t.strip(";,"))
                if gap <= 0.5 * H and not both:
                    c = cells[-1]
                    o = c["bbox"]
                    c.update(text=c["text"] + ("" if gap < 0.02 * H and t[0] in ".,%)]" else " ") + t, last=t, x1=b[2],
                             bbox=(min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3])))
                else:
                    cells.append({"text": t, "last": t, "x0": b[0], "x1": b[2], "bbox": tuple(b)})
            out.append({"page": page, "line": n, "h": H, "y": yc, "cells": cells, "text": " ".join(c["text"] for c in cells)})
    return out


# ------------------------------------------------------------------------------------------------- Zahlen
def _evidence(rows):
    """Belegtes Dezimalzeichen der Zeilen: „,“, „.“, „beide“ oder None (kein Beleg)."""
    toks = [t for r in rows for t in re.findall(r"(?<![\d.,])\d+[.,]\d+(?![\d.,]*\d)", r["text"])]
    comma = any(re.fullmatch(r"(?:\d+,(?:\d{1,2}|\d{4,})|0,\d+|\d{4,},\d+)", t) for t in toks)
    dot = any(re.fullmatch(r"(?:\d+\.(?:\d{1,2}|\d{4,})|0\.\d+|\d{4,}\.\d+)", t) for t in toks)
    return "beide" if comma and dot else "," if comma else "." if dot else None


def number(text: str, dec: str | None = None) -> dict:
    """Gelesene Zeichenfolge -> dict(text, value | None, ambiguous, readings). `dec` = im Bericht belegtes Dezimalzeichen.
    Zwei verschiedene Trennzeichen („1.234,5“) oder drei Ziffern nach einem („1,234“) gelten als mehrdeutig."""
    t = text.strip().rstrip("%").strip().replace("−", "-")
    out = {"text": text.strip(), "value": None, "ambiguous": False, "readings": []}
    if not _NUMBER.fullmatch(t):
        return out
    seps = re.findall(r"[.,]", t)
    if not seps:
        out["value"] = float(t)
    elif len(seps) == 1:
        s = seps[0]
        v = float(t.replace(",", "."))
        thousands = re.fullmatch(r"[-+]?[1-9]\d{0,2}[.,]\d{3}", t) is not None
        # der Punkt ist nur mehrdeutig, wenn der Bericht sonst Dezimalkommas hat
        if thousands and (s == "," or dec in (",", "beide")):
            out.update(ambiguous=True, readings=[v, float(re.sub("[.,]", "", t))])
            out["value"] = v if dec == s else None
        else:
            out["value"] = v
    else:
        last = seps[-1]
        body, frac = t.rsplit(last, 1)
        out["ambiguous"] = True
        if last not in seps[:-1]:
            out["readings"] = [float(re.sub("[.,]", "", body) + "." + frac)]
        elif re.fullmatch(r"[-+]?\d{1,3}(?:[.,]\d{3})+", t) and len(set(seps)) == 1:
            out["readings"] = [float(re.sub("[.,]", "", t))]
    return out


def _cand(row, cell, source, dec, **kw):
    """Kandidat aus einer Zelle: Zahl, Ort und Herkunft."""
    return {**number(cell["text"], dec), "page": row["page"], "line": row["line"], "row": row["text"][:160], "bbox": cell["bbox"],
            "source": source, "crop": None, **kw}


def _add_crops(path, source, cands):
    """Bildausschnitt je Kandidat (Seite mit ocr.DPI gerendert, Rand wie bei der Texterkennung)."""
    if not cands:
        return
    img = OCR.page_images(path)
    f = OCR.DPI / 72 if source == "text" and Path(path).suffix.lower() == ".pdf" else 1.0
    for c in cands:
        x0, y0, x1, y1 = (int(round(v * f)) for v in c["bbox"])
        p = OCR.CROP_PAD
        c["crop"] = img[c["page"]][max(0, y0 - p):y1 + p, max(0, x0 - p):x1 + p].copy()


def _nearest(cell, heads):
    """Spalte einer Zelle: genau eine überlappt, oder eine liegt deutlich näher als die nächste; sonst None."""
    over = [h for h in heads if min(cell["x1"], h["x1"]) > max(cell["x0"], h["x0"])]
    if len(over) == 1:
        return over[0]
    if over:
        return None
    xc = (cell["x0"] + cell["x1"]) / 2
    d = sorted(((abs((h["x0"] + h["x1"]) / 2 - xc), k) for k, h in enumerate(heads)))
    if not d or len(d) == 1 and d[0][0] > 3 * (cell["bbox"][3] - cell["bbox"][1]):
        return None
    return heads[d[0][1]] if len(d) == 1 or d[0][0] <= 0.5 * d[1][0] else None


# ------------------------------------------------------------------------------------------------- Elementaranalyse
def element_of(text: str) -> str | None:
    """Kopf- oder Zeilenzelle, die nur ein Element nennt („C“, „C [%]“, „% C“, „C-Gehalt (%)“, „Kohlenstoff“), sonst None.
    Verhältnisse, Flächen, Faktoren („C/N“, „C Area“) sind kein Element. „0“ wird nie als O gelesen."""
    t = re.sub(r"[\[\](){}%:]|\b(?:content|gehalt|found|gef(?:unden)?|calc(?:d|ulated)?|ber(?:echnet)?|theory|soll|wt|w)\b\.?", " ",
               re.sub(r"-(?=Gehalt)", " ", text), flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" .-")
    return t if t in ELEMENTS else _NAMES.get(t.lower())


def _role(text):
    """„calc“, „found“, „derived“ (Mittelwert, Abweichung, Verhältnis: keine Messung) oder None (nicht genannt oder mehrere)."""
    r = {k for k, p in (("calc", _CALC), ("found", _FOUND)) if p.search(text)}
    if _DERIVED.search(text):
        r.add("derived")
    return ("derived" if "derived" in r else r.pop()) if len(r) == 1 or "derived" in r else None


def _pct(text):
    """Gelesene Zelle, die eine Zahl mit Nachkommastellen zwischen 0 und 100 sein kann (auch mehrdeutige)."""
    m = re.fullmatch(r"(\d{1,3}(?:[.,]\d+))\s*%?", text.strip(" ;"))
    return m is not None and float(m[1].replace(",", ".")) <= 100


def read_ea(path, items=None) -> dict:
    """Elementaranalyse aus PDF/Bild -> dict(source, dec, values, unlabelled).

    values: Kandidaten mit eindeutigem Element: element, role („found“, „calc“, „derived“ = Mittelwert/Abweichung, None = der
    Bericht nennt es nicht), run (Text, der die Bestimmung nennt: Zeilenanfang oder Spaltenkopf; Doppelbestimmungen bleiben
    getrennt), unit („%“, wenn sie bei Zahl oder Kopf steht), dazu text/value/ambiguous/readings/page/line/row/bbox/crop.
    unlabelled: Zahlen 0–100 mit Nachkommastellen, deren Element nicht eindeutig ist (element None, why = Grund).
    Zeilen, die nach Kopfdaten aussehen (Probe, Name, Datum …), liefern außerhalb erkannter Tabellen nichts."""
    if is_text(path):
        return TXT.read_ea_text(path)
    items, source = _items(path, items)
    rows = _rows(items)
    dec = _evidence(rows)
    values, loose = [], []
    heads, mode, page, y = [], None, None, 0.0
    for r in rows:
        if r["page"] != page or r["y"] - y > 4 * r["h"]:   # eine Tabelle endet mit der Seite oder einer großen Lücke
            heads, mode, page = [], None, r["page"]
        y = r["y"]
        cells = r["cells"]
        els = [element_of(c["text"]) for c in cells]
        nums = [c for c in cells if _pct(c["text"])]
        if sum(e is not None for e in els) >= 2 and not nums:            # Kopfzeile „C [%]  H [%]  N [%]“
            heads, mode = [dict(c, element=e, role=_role(c["text"])) for c, e in zip(cells, els)], "cols"
            continue
        roles = [_role(c["text"]) for c in cells]
        if sum(x in ("calc", "found") for x in roles) >= 1 and len(cells) >= 2 and not nums and not _INLINE.search(r["text"]):
            heads, mode = [dict(c, element=None, role=x) for c, x in zip(cells, roles)], "roles"      # „Theorie  Gef. 1  Gef. 2“
            continue
        if mode != "cols" and els[0] and nums and (len(nums) == len(cells) - 1 or not _inline_pairs(r["text"])):
            for c in nums:                                 # Zeile je Element
                h = _nearest(c, heads) if mode == "roles" else None
                values.append(_cand(r, c, source, dec, element=els[0], role=h["role"] if h else None,
                                    run=h["text"] if h else "", unit=_unit(c, cells[0], h)))
            continue
        pairs = _inline_pairs(r["text"])
        if pairs:                                          # „C, 45.32; H, 3.12“
            marks = sorted([(m.start(), "calc") for m in _CALC.finditer(r["text"])]
                           + [(m.start(), "found") for m in _FOUND.finditer(r["text"])])
            for pos, el, tok in pairs:
                before = [k for p, k in marks if p < pos]
                cell = _token_cell(items, r, tok, sum(1 for p, _, t in pairs if t == tok and p < pos))
                values.append(_cand(r, dict(cell, text=tok), source, dec, element=el, role=before[-1] if before else None,
                                    run="", unit="%" if "%" in r["text"] else ""))
            continue
        if mode == "cols" and nums:
            got = [(c, _nearest(c, heads)) for c in nums]
            label = " ".join(c["text"] for c in cells if c not in nums)[:80]
            for c, h in got:
                if h is not None and h["element"] and sum(q is h for _, q in got) == 1:
                    rr = _role(label)
                    role = h["role"] if rr is None else rr if h["role"] in (None, rr) else None
                    values.append(_cand(r, c, source, dec, element=h["element"], role=role, run=label, unit=_unit(c, h)))
                else:
                    loose.append(_cand(r, c, source, dec, element=None, role=None, run=label, unit=_unit(c),
                                       why=h["text"] if h is not None and not h["element"] else T("rd_rep_column")))
            continue
        if not header_line(r["text"]) and not _HEAD_DE.search(r["text"]):
            seen = {}
            for tok in re.findall(r"(?<![\w.,/:-])\d{1,3}[.,]\d+(?![\w/:-]|[.,]\d)", r["text"]):      # auch mitten im Text
                if _pct(tok):
                    cell = dict(_token_cell(items, r, tok, seen.get(tok, 0)), text=tok)
                    seen[tok] = seen.get(tok, 0) + 1
                    loose.append(_cand(r, cell, source, dec, element=None, role=None, run="", unit="", why=T("rd_rep_no_head")))
    _add_crops(path, source, values + loose)
    return {"source": source, "dec": dec, "values": values, "unlabelled": loose}


def _unit(*cells):
    return "%" if any(c is not None and "%" in c["text"] for c in cells) else ""


def _inline_pairs(text):
    """[(Position, Element, Zahl)] einer Fließtextzeile; nur ganze Elementsymbole direkt vor einer Zahl."""
    out = [(m.start(), m[1], m[2]) for m in _INLINE.finditer(text) if m[1] in ELEMENTS and float(m[2].replace(",", ".")) <= 100]
    return out if len(out) >= 2 else []


def _token_cell(items, row, tok, nth):
    """Ort der nth-ten Zahl `tok` einer Zeile (für den Bildausschnitt); nicht gefunden: die ganze Zeile."""
    y0, y1 = min(c["bbox"][1] for c in row["cells"]), max(c["bbox"][3] for c in row["cells"])
    hit = sorted((it["bbox"] for it in items if it["page"] == row["page"] and y0 <= (it["bbox"][1] + it["bbox"][3]) / 2 <= y1
                  and re.search(rf"(?<![\d.,]){re.escape(tok)}(?!\d)", it["word"])))
    if nth < len(hit):
        return {"bbox": tuple(hit[nth])}
    return {"bbox": (min(c["bbox"][0] for c in row["cells"]), y0, max(c["bbox"][2] for c in row["cells"]), y1)}


# ------------------------------------------------------------------------------------------------- HPLC/GC
_COLS = (("area_pct", re.compile(r"(?:%\s*(?:peak\s*)?(?:area|fläche)|(?:rel\.?\s*)?(?:peak\s*)?(?:area|fläche)\s*[\[(]?%[\])]?|"
                                 r"rel\.?\s*(?:area|fläche)|area\s*percent|flächen\s*-?\s*(?:%|prozent)|(?:area|fläche)\s*sum\s*%)", re.I)),
         ("height_pct", re.compile(r"(?:%\s*(?:height|höhe)|(?:rel\.?\s*)?(?:height|höhe)\s*[\[(]?%[\])]?|rel\.?\s*(?:height|höhe))",
                                   re.I)),
         ("rt", re.compile(r"(?:peak\s*)?(?:ret(?:ention)?\.?\s*-?(?:time|zeit)|retentionszeit|r\.?\s?t\.?|r\.time|t\s?r|rettime|time|zeit)", re.I)),
         ("area", re.compile(r"(?:peak\s*)?(?:area|fläche|peakfläche)", re.I)),
         ("height", re.compile(r"(?:peak\s*)?(?:height|höhe|peakhöhe)", re.I)),
         ("number", re.compile(r"(?:peak\s*)?(?:#|no\.?|nr\.?|number)|peak", re.I)),
         ("name", re.compile(r"(?:peak\s*|compound\s*)?name|compound|component|substanz|verbindung", re.I)),
         ("type", re.compile(r"(?:peak\s*)?(?:type|typ|mark)", re.I)))
_UNIT_CELL = re.compile(r"[\[(]?\s*(?:min|sec|s|%|#|n\.a\.|(?:m|µ|u)?(?:AU|V|A|S|RIU|RFU)(?:\s*[*·.]?\s*(?:min|sec|s))?|nRIU(?:\s*[*·.]?\s*s)?|"
                        r"pA(?:\s*[*·.]?\s*s)?|counts?(?:\s*[*·.]?\s*(?:min|s))?)\s*[\])]?", re.I)
_DETECTOR = re.compile(r"\b(?:DAD\s?\d?|VWD\s?\d?|MWD\s?\d?|PDA|RID\s?\d?|FID\s?\d?|TCD\s?\d?|ELSD\s?\d?|ECD\s?\d?|FLD\s?\d?|CAD|MSD|TIC|"
                       r"UV_VIS_\d+|UV(?:[/ -]?VIS)?|Detector\s[A-Z](?:[ -]?Ch\d)?|Detektor\s[A-Z])(?![A-Za-z])")
_LAMBDA = re.compile(r"(?:Sig\s*=\s*|(?:wavelength|wellenlänge|λ)\s*[:=]?\s*)(\d{3})(?:[.,]\d+)?(?!\d)|(?<![\d.,])(\d{3})(?:[.,]\d+)?\s*nm", re.I)


def column_kind(head: str) -> tuple[str | None, str]:
    """Spaltenkopf -> (Art oder None, Einheit aus Klammern). „Conc. %“, „Amount“, „Norm“ … bleiben ohne Art."""
    t = re.sub(r"\s+", " ", head.strip())
    m = re.search(r"\s*[\[(]([^\])]*)[\])]\s*$|/\s*(min|s|mAU|mV)\s*$", t)
    unit = (m[1] or m[2] or "").strip() if m else ""
    base = t[:m.start()].strip() if m and unit != "%" else t
    for kind, pat in _COLS:
        if pat.fullmatch(base):
            return kind, unit or ("%" if kind.endswith("_pct") else "")
    return None, unit


def _header(rows, i):
    """Kopfzeile einer Peaktabelle ab Zeile i -> (Spalten, Index der ersten Zeile danach) oder None. Zeilen aus lauter
    Einheiten darunter zählen dazu („Area“ + „%“ = Flächen-%)."""
    if any(_pct(c["text"]) for c in rows[i]["cells"]):
        return None
    cols = []
    for c in rows[i]["cells"]:
        k, u = column_kind(c["text"])
        cols.append(dict(c, kind=k, unit=u, head=c["text"]))
    j = i + 1
    if j < len(rows) and rows[j]["page"] == rows[i]["page"]:
        cells = [w for c in rows[j]["cells"] for w in [c]]
        if cells and all(_UNIT_CELL.fullmatch(c["text"]) for c in cells):
            for c in cells:
                h = _nearest(c, cols)
                if h is None:
                    return None                            # Einheit ohne eindeutige Spalte: Kopf nicht verstanden
                u = c["text"].strip("[]() ")
                if u == "%" and h["kind"] in ("area", "height"):
                    h["kind"] += "_pct"
                if u != "#" and not h["unit"]:
                    h["unit"] = u
                h["x0"], h["x1"] = min(h["x0"], c["x0"]), max(h["x1"], c["x1"])
            j += 1
    kinds = [c["kind"] for c in cols if c["kind"]]
    if "rt" not in kinds or not {"area", "area_pct", "height"} & set(kinds) or len(set(kinds)) != len(kinds):
        return None
    return cols, j


def read_peaks(path, items=None) -> dict:
    """Peaktabellen eines HPLC-/GC-Berichts -> dict(source, tables=[dict(page, line, dec, detector, wavelength [nm] | None, columns=
    [dict(kind, head, unit)], rows=[dict(cells={Art: Kandidat}, unassigned=[Kandidat], page, line, row, bbox, crop)], area_pct_sum)]).

    Arten: rt, area, height, area_pct, height_pct, number, name, type; andere Spalten stehen als kind None in columns, ihre Werte
    in unassigned mit why = Spaltenkopf. Eine Zeile bleibt eine Einheit: ohne lesbare Retentionszeit endet die Tabelle.
    detector/wavelength aus den Zeilen über der Tabelle, nur wenn dort genau eine Angabe steht. area_pct_sum: Summe zur
    Kontrolle, None, sobald ein Wert fehlt oder mehrdeutig ist."""
    if is_text(path):
        if TXT.kind(path) != "peaks":
            raise ValueError(T("rd_rep_file", name=Path(path).name))
        return TXT.read_area_percent(path)
    items, source = _items(path, items)
    rows = _rows(items)
    tables, i, last = [], 0, 0
    while i < len(rows):
        head = _header(rows, i)
        if head is None:
            i += 1
            continue
        cols, j = head
        det, lam = _detector([r["text"] for r in rows[last:i] if r["page"] == rows[i]["page"]])
        end = next((k for k in range(j, len(rows)) if rows[k]["page"] != rows[i]["page"] or _header(rows, k)), len(rows))
        dec = _evidence(rows[j:end])                       # Dezimalzeichen je Tabelle
        tab = {"page": rows[i]["page"], "line": rows[i]["line"], "dec": dec, "detector": det, "wavelength": lam, "rows": [],
               "columns": [{"kind": c["kind"], "head": c["head"], "unit": c["unit"]} for c in cols]}
        while j < len(rows) and rows[j]["page"] == rows[i]["page"]:
            r = rows[j]
            if re.fullmatch(r"[-–—_=|+ ]+", r["text"]):    # Linie aus Strichen
                j += 1
                continue
            got = [(c, _nearest(c, cols)) for c in r["cells"]]
            row = {"cells": {}, "unassigned": [], "page": r["page"], "line": r["line"], "row": r["text"][:160], "crop": None,
                   "source": source, "bbox": tuple(f(c["bbox"][k] for c in r["cells"]) for k, f in enumerate((min, min, max, max)))}
            for c, h in got:
                one = h is not None and sum(q is h for _, q in got) == 1
                if one and h["kind"] and (h["kind"] in ("name", "type", "number") or _NUMBER.fullmatch(c["text"].rstrip("% "))):
                    row["cells"][h["kind"]] = _cand(r, c, source, dec, unit=h["unit"])
                else:
                    row["unassigned"].append(_cand(r, c, source, dec, why=h["head"] if h is not None else T("rd_rep_column")))
            if "rt" not in row["cells"] or re.search(r"\b(?:total|summe|sum)", r["text"], re.I):
                break
            tab["rows"].append(row)
            j += 1
        if tab["rows"]:
            pct = [r["cells"].get("area_pct") for r in tab["rows"]]
            ok = all(p is not None and p["value"] is not None and not p["ambiguous"] for p in pct)
            tab["area_pct_sum"] = sum(p["value"] for p in pct) if ok else None
            tables.append(tab)
            last = j
        i = max(j, i + 1)
    _add_crops(path, source, [c for t in tables for r in t["rows"] for c in (r, *r["cells"].values(), *r["unassigned"])])
    return {"source": source, "tables": tables}


def _detector(texts):
    """Detektor und Wellenlänge aus der nächsten Zeile über der Tabelle, die etwas davon nennt."""
    for t in reversed(texts):
        det = {re.sub(r"\s+", " ", m[0]) for m in _DETECTOR.finditer(t)}
        lam = {float(m[1] or m[2]) for m in _LAMBDA.finditer(t)}
        if det or lam:
            return det.pop() if len(det) == 1 else "", lam.pop() if len(lam) == 1 else None
    return "", None
