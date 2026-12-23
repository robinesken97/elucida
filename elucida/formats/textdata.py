"""elucida/formats/textdata.py - gemeinsame Bausteine der Textleser (Elektrochemie, Chromatogramme, TGA/DSC, IR-Text).

Zeichensatz: BOM, sonst UTF-16 ohne BOM an den Nullbytes, sonst strenges UTF-8, sonst cp1252 (° und µ älterer Geräte).
Trenner und Dezimalzeichen gelten für die ganze Tabelle und werden nie je Zeile entschieden; leere Felder bleiben leer
(NaN), Spalten rücken nie auf. „1,234“ ohne weiteren Beleg für ein Dezimalkomma ist mehrdeutig (Tausendertrennung)
und wird abgelehnt, bis der Nutzer das Dezimalzeichen nennt. Einheiten werden nur aus dem Spaltenkopf genommen.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from elucida.app.i18n import T

MIN_ROWS = 5                                               # weniger Zahlenzeilen: keine Tabelle
SEPS = ("\t", ";", ",", " ")                               # " " = beliebiger Leerraum
NA = {"", "n.a.", "n/a", "na", "nan", "-", "--", "---", "?"}   # leeres Feld bzw. „kein Wert“ in Exporten
_DOT = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
_COMMA = re.compile(r"[+-]?(?:\d+(?:,\d*)?|,\d+)(?:[eE][+-]?\d+)?")
_THOUSANDS = re.compile(r"[+-]?[1-9]\d{0,2},\d{3}")        # „1,234“ kann 1.234 oder 1234 sein
_OVERFLOW = re.compile(r"\*{2,}")

# Einheit -> (Größenart, Faktor auf die Grundeinheit V, A, A/cm², s, C, nm)
UNITS = {"V": ("E", 1.0), "mV": ("E", 1e-3), "µV": ("E", 1e-6), "kV": ("E", 1e3),
         "A": ("I", 1.0), "mA": ("I", 1e-3), "µA": ("I", 1e-6), "nA": ("I", 1e-9), "pA": ("I", 1e-12),
         "A/cm2": ("J", 1.0), "mA/cm2": ("J", 1e-3), "µA/cm2": ("J", 1e-6), "A/m2": ("J", 1e-4),
         "s": ("t", 1.0), "ms": ("t", 1e-3), "min": ("t", 60.0), "h": ("t", 3600.0),
         "C": ("Q", 1.0), "mC": ("Q", 1e-3), "µC": ("Q", 1e-6), "mA.h": ("Q", 3.6), "A.h": ("Q", 3600.0),
         "nm": ("lam", 1.0), "V/s": ("rate", 1.0), "mV/s": ("rate", 1e-3)}


def decode(raw: bytes) -> tuple[str, str]:
    """Dateiinhalt -> (Text, Zeichensatz)."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace"), "utf-16"
    if raw[:3] == b"\xef\xbb\xbf":
        return raw[3:].decode("utf-8", errors="replace"), "utf-8"
    head = raw[:4000]
    if head and head.count(b"\0") > len(head) // 4:         # UTF-16 ohne BOM
        enc = "utf-16-le" if head[1:2] == b"\0" else "utf-16-be"
        return raw.decode(enc, errors="replace"), enc
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "cp1252"


def read_lines(path) -> tuple[list[str], str]:
    """Textdatei -> (Zeilen, Zeichensatz). Binärdatei: ValueError."""
    text, enc = decode(Path(path).read_bytes())
    if "\0" in text[:4000]:
        raise ValueError(T("rd_binary", name=Path(path).name))
    return text.replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n").split("\n"), enc   # nie splitlines


def split(line: str, sep: str) -> list[str]:
    """Felder einer Zeile; Leerraum am Rand und Anführungszeichen weg, leere Felder bleiben."""
    if sep == " ":
        return line.split()
    return [t.strip().strip('"').strip() for t in line.split(sep)]


def norm_unit(u) -> str:
    """Einheit in einheitlicher Schreibweise („uA“, „μA“ -> „µA“; „mA/cm²“, „mA cm-2“ -> „mA/cm2“; „sec“ -> „s“)."""
    u = (u or "").strip().replace("\u03bc", "\u00b5").replace("²", "2").replace("^", "").replace("⁻¹", "-1")
    u = re.sub(r"^u(?=[A-Z])", "\u00b5", u)
    u = re.sub(r"^((?:[mµnp]?)A)\s*[·* .]?\s*(c?m)-2$", r"\1/\g<2>2", u)
    return {"sec": "s", "Sec": "s", "seconds": "s", "Min": "min", "minutes": "min", "hr": "h", "mAh": "mA.h", "Ah": "A.h",
            "hours": "h"}.get(u, u)


def split_unit(head: str) -> tuple[str, str]:
    """Spaltenkopf -> (Name, Einheit oder ""): „Name (V)“, „Name [V]“, „Name/(mW/mg)“, „Name/V“ (nur bekannte Einheit
    oder %/°C/mg nach dem letzten Schrägstrich, sonst bleibt der Kopf ganz)."""
    h = head.strip()
    m = re.fullmatch(r"(.*?)\s*/?\s*(?:\(([^()]*(?:\([^()]*\)[^()]*)*)\)|\[([^\[\]]*)\])", h)
    if m and m[1]:
        return m[1].strip(), norm_unit(m[2] if m[2] is not None else m[3])
    if "/" in h:
        name, u = h.rsplit("/", 1)
        u = norm_unit(u)
        if name.strip() and (u in UNITS or u in ("%", "mg", "g", "mW", "K", "cm-1") or re.fullmatch(r".?C", u)):
            return name.strip(), u
    return h, ""


def is_num(tok: str, dec: str) -> bool:
    return (_COMMA if dec == "," else _DOT).fullmatch(tok) is not None


def to_float(tok: str, dec: str) -> float:
    return float(tok.replace(",", ".") if dec == "," else tok)


def _any_num(tok):
    return _DOT.fullmatch(tok) is not None or _COMMA.fullmatch(tok) is not None


def is_row(toks: list[str], sep: str, least: int = 2) -> bool:
    """Zahlenzeile: mindestens `least` Zahlen, jedes andere Feld leer oder „kein Wert“. Trennt das Komma, ist es nie
    dezimal."""
    n = 0
    for t in toks:
        if (_DOT.fullmatch(t) if sep == "," else _any_num(t)):
            n += 1
        elif t.lower() not in NA:
            return False
    return n >= least


def decimal_of(rows, sep: str, name: str) -> str:
    """Dezimalzeichen einer Tabelle aus allen ihren Feldern. Gemischt oder mehrdeutig („1,234“ überall): ValueError."""
    if sep == ",":
        return "."
    comma, dot, clear = False, False, False
    for toks in rows:
        for t in toks:
            if "," in t:
                comma = True
                clear = clear or not _THOUSANDS.fullmatch(t)
            elif "." in t and t.lower() not in NA:
                dot = True
    if comma and dot:
        raise ValueError(T("rd_dec_mixed", name=name))
    if comma and not clear:
        raise ValueError(T("rd_dec_ambiguous", name=name))
    return "," if comma else "."


def to_array(rows, sep: str, name: str, ncol: int | None = None, dec: str | None = None, first: int = 1):
    """Zahlenzeilen -> (Feld (n, ncol) mit NaN für leere Felder, Dezimalzeichen). Zeilen mit mehr Feldern als Spalten
    und (bei Leerraum als Trenner) mit weniger Feldern werden abgelehnt: die Zuordnung wäre geraten."""
    dec = dec or decimal_of(rows, sep, name)
    ncol = ncol or max(len(r) for r in rows)
    out = np.full((len(rows), ncol), np.nan)
    pat = _COMMA if dec == "," else _DOT
    for i, r in enumerate(rows):
        if len(r) > ncol and any(r[ncol:]) or sep == " " and len(r) < ncol:
            raise ValueError(T("rd_ragged", name=name, line=first + i, n=len(r), m=ncol))
        for k, t in enumerate(r[:ncol]):
            if pat.fullmatch(t):
                out[i, k] = float(t.replace(",", ".") if dec == "," else t)
            elif t.lower() not in NA:
                raise ValueError(T("rd_not_number", name=name, line=first + i, text=t[:30]))
    return out, dec


def rows_from(lines, start: int, sep: str, name: str, least: int = 1):
    """Zahlenzeilen ab `start` bis zur ersten Zeile, die keine ist -> (Zeilen, Zeile danach). Steht dort ein Überlauf
    („****“) in einer sonst gültigen Zahlenzeile, wird abgelehnt statt still gekürzt."""
    rows, i = [], start
    while i < len(lines):
        toks = split(lines[i], sep)
        if not any(toks) or not is_row(toks, sep, least):
            if _OVERFLOW.search(lines[i]) and is_row(split(_OVERFLOW.sub("0", lines[i]), sep), sep, least):
                raise ValueError(T("fixr_overflow", line=i + 1))
            break
        rows.append(toks)
        i += 1
    return rows, i


def find_sep(lines) -> str | None:
    """Trenner, mit dem die meisten Zeilen Zahlenzeilen sind (Reihenfolge SEPS bei Gleichstand); None ohne Tabelle."""
    sample = lines
    if len(lines) > 9000:                                  # Anfang und Mitte genügen
        k = len(lines) // 2
        sample = lines[:3000] + lines[k - 1500:k + 1500]
    best, n_best = None, 0
    for sep in SEPS:
        n = sum(is_row(split(ln, sep), sep) for ln in sample)
        if n > n_best:
            best, n_best = sep, n
    return best if n_best >= MIN_ROWS else None


def find_tables(path, sep: str | None = None, dec: str | None = None) -> dict:
    """Alle Zahlentabellen einer Textdatei ohne Gerätewissen -> dict(tables=[dict(heads (Spaltenköpfe wörtlich, "" ohne
    Kopf), names, units, data (n, k), first (Zeile ab 1), above (Textzeilen direkt darüber))], sep, dec, encoding).
    Blöcke unter MIN_ROWS Zeilen zählen nicht. Ohne Tabelle: ValueError."""
    name = Path(path).name
    lines, enc = read_lines(path)
    sep = sep or find_sep(lines)
    if sep is None:
        raise ValueError(T("rd_no_table", name=name))
    blocks, i = [], 0
    while i < len(lines):
        if not lines[i].strip() or not is_row(split(lines[i], sep), sep):
            i += 1
            continue
        rows, j = rows_from(lines, i, sep, name, 2)
        if len(rows) >= MIN_ROWS:
            blocks.append((i, rows))
        i = max(j, i + 1)
    if not blocks:
        raise ValueError(T("rd_no_table", name=name))
    dec = dec or decimal_of([r for _, rows in blocks for r in rows], sep, name)      # ein Dezimalzeichen je Datei
    tables = []
    for i, rows in blocks:
        width = max(len(r) for r in rows)
        while sep != " " and width > 1 and not any(len(r) >= width and r[width - 1] for r in rows):
            width -= 1                                    # Trenner am Zeilenende
        heads, units, above = _heads(lines, i, sep, width)
        width = max(width, len(heads))
        data, _ = to_array(rows, sep, name, width, dec, i + 1)
        heads += [""] * (width - len(heads))
        pairs = [split_unit(h) for h in heads]
        if units:
            pairs = [(n or h, norm_unit(u).strip("[]()") or u0) for (n, u0), h, u in
                     zip(pairs, heads, units + [""] * (width - len(units)))]
        tables.append({"heads": heads, "names": [p[0] for p in pairs], "units": [p[1] for p in pairs], "data": data,
                       "first": i + 1, "above": above})
    return {"tables": tables, "sep": sep, "dec": dec, "encoding": enc}


def pick(d: dict, table: int | None, name: str, view: bool = False) -> tuple[int, dict]:
    """Eine Tabelle aus `find_tables` -> (Nummer, Tabelle). Mehrere ohne Angabe: ablehnen; view (nur Ansicht): die größte."""
    tabs = d["tables"]
    if table is None:
        if len(tabs) > 1 and not view:
            raise ValueError(T("rd_tables", name=name, n=len(tabs)))
        table = max(range(len(tabs)), key=lambda i: len(tabs[i]["data"]))
    if not 0 <= table < len(tabs):
        raise ValueError(T("rd_tables", name=name, n=len(tabs)))
    return table, tabs[table]


def _heads(lines, i, sep, width):
    """Spaltenköpfe über der ersten Datenzeile i: die nächste nicht leere Zeile mit genau so vielen Feldern (Leerfelder am
    Ende erlaubt); stehen darin nur Einheiten, ist die Zeile darüber der Kopf. Passt nichts: keine Köpfe."""
    k = i - 1
    while k >= 0 and not lines[k].strip():
        k -= 1
    above = [ln for ln in lines[max(0, k - 5):k + 1] if ln.strip()]

    def fields(j):
        if j < 0 or not lines[j].strip():
            return []
        f = split(lines[j], sep)
        if sep == " " and len(f) != width:                 # „Potential /V  Current /A“: nur wenn es zweifelsfrei aufgeht
            f = [t for t in re.split(r"\s{2,}|\t", lines[j].strip()) if t]
        while f and not f[-1]:
            f.pop()
        fits = len(f) == width or sep != " " and len(f) > width and all(f)       # mehr Köpfe als Werte: Spalte ohne Werte
        return f if fits and any(re.search(r"[^\W\d]|%", t) for t in f) else []
    f = fields(k)
    if not f:
        return [], [], above
    bare = [norm_unit(t.strip("[]()")) for t in f]
    if all(not b or b in UNITS or b in ("%", "mg", "g", "mW", "K", "cm-1") or re.fullmatch(r"[^\w\s]?C", b) for b in bare):
        up = fields(k - 1)
        if up:
            return up, bare, above
    return f, [], above
