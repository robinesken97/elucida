"""elucida/formats/echem_any.py - ein Weg für alle Elektrochemie-Dateien: Gamry (.DTA), die Textleser (`echem_text`) oder die
Spaltenwahl des Nutzers. Kein Qt.

`cols` (gespeichert je Messung) = dict(columns={Größe: Spalte}, units={Größe: Einheit}, table, dec) aus „Spalten wählen“.
Das Vorzeichen des Stroms bleibt wie in der Datei; `sign_of` sagt, was über die Konvention bekannt ist."""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.formats import echem_text as ET
from elucida.formats import textdata as TD
from elucida.formats.gamry import gamry_tag, read_gamry

# TAG einer Gamry-Datei, soweit belegt (öffentliche Dateien und Quelltext von github.com/bcliang/gamry-parser, eigene Leser);
# alles andere mit Zeit und Strom (z. B. Chronopotentiometrie) ist unbekannt: der Nutzer entscheidet
GAMRY_CV, GAMRY_CA = ("CV", "DPV", "SQUARE_WAVE"), ("CHRONOA",)
_CV = re.compile(r"voltammetr|linear\s+(?:sweep|scan)|staircase", re.I)
_CA = re.compile(r"amperometr|coulometr|chrono|bulk\s+electrolysis|constant\s+current", re.I)
# Ablehnungen eines erkannten Formats, bei denen die Spaltenwahl weiterhilft; alles andere (abgeschnittene Zeilen, Impedanz,
# keine Messpunkte) bleibt abgelehnt
OPEN = ("rd_ec_columns", "rd_col_twice", "rd_chi_head", "rd_nova_head", "rd_ps_head", "rd_ps_units")


def is_gamry(path) -> bool:
    return Path(path).suffix.lower() == ".dta" or gamry_tag(path) is not None


def known(path) -> bool:
    """Gehört die Datei eindeutig zu einem der Leser?"""
    return is_gamry(path) or any(test(path) for test, _ in ET.READERS)


def read_any(path, cols=None) -> dict:
    """Messung lesen wie `read_gamry`; cols: Spaltenwahl des Nutzers."""
    if cols:
        return ET.read_columns(path, cols["columns"], cols.get("units"), cols.get("table"), cols.get("dec"))
    return read_gamry(path) if is_gamry(path) else ET.read_echem(path)


def needs_choice(path) -> str | None:
    """Braucht die Datei die Spaltenwahl? -> Grund als Text, sonst None. Erkannt, aber beschädigt oder keine passende Messung
    (abgeschnitten, Impedanz, leer, binär): ValueError."""
    name = Path(path).name
    if not known(path):
        TD.read_lines(path)
        return T("rd_ec_unknown", name=name)
    if is_gamry(path):
        return None
    try:
        ET.read_echem(path)
    except ValueError as ex:
        said = [re.sub(r"\\{\w+\\}", ".*", re.escape(T(k))) for k in OPEN]
        if any(re.fullmatch(p, str(ex), re.S) for p in said):
            return str(ex)
        raise
    return None


def has(d, *keys) -> bool:
    """Enthält die Messung Werte zu allen Größen?"""
    return all(any(k in c and np.isfinite(c[k]).any() for c in d["cycles"]) for k in keys)


def kind_of(d) -> str | None:
    """„cv“ (Strom gegen Potential), „ca“ (Strom gegen Zeit) oder None: die Datei sagt es nicht."""
    m = d["meta"]
    if "source" not in m:                                 # Gamry
        tag = (m.get("tag") or "").upper()
        return "ca" if tag in GAMRY_CA else None if tag not in GAMRY_CV and not m.get("pulse") and has(d, "T", "I") else "cv"
    if m.get("pulse") or _CV.search(m.get("technique") or ""):
        return "cv"
    if _CA.search(m.get("technique") or ""):
        return "ca"
    if has(d, "E", "I") and not has(d, "T"):
        return "cv"
    return "ca" if has(d, "T", "I") and not has(d, "E") else None


def gamry_kind(path) -> str | None:
    """Gamry-Datei: „cell“ (Laden/Entladen), „cv“, „ca“ oder None: Zeit und Strom sind da, das Verfahren ist nicht bekannt.
    Unlesbar: „cv“, der Leser dort nennt den Grund."""
    tag = (gamry_tag(path) or "").upper()
    if tag.startswith("PWR800"):
        return "cell"
    if tag in GAMRY_CV + GAMRY_CA:
        return "ca" if tag in GAMRY_CA else "cv"
    try:
        return kind_of(read_gamry(path))
    except (OSError, ValueError):
        return "cv"


def drop_kinds(path) -> tuple[str, ...]:
    """Abgelegte Textdatei: mögliche Arten „ec_cv“/„ec_ca“, leer = keine Elektrochemie."""
    p, both = Path(path), ("ec_cv", "ec_ca")
    if gamry_tag(p) is not None:
        k = gamry_kind(p)
        return both if k is None else () if k == "cell" else ("ec_" + k,)
    try:
        if any(test(p) for test, _ in ET.READERS):
            if needs_choice(p):                           # erkannt, aber Spalten umbenannt
                return both
            d = ET.read_echem(p)
            k = kind_of(d)
            return ("ec_" + k,) if k else both if has(d, "I") else ("ec_cv",)
        head = "\n".join(TD.read_lines(p)[0][:60])
        if not re.search(r"potential|voltage|spannung|current|strom", head, re.I):
            return ()
        s = ET.inspect(p)
    except (OSError, ValueError):                         # Impedanz, leer, beschädigt: nichts fragen, der Tab nennt den Grund
        return ("ec_cv",) if any(test(p) for test, _ in ET.READERS) else ()
    own = {q for q, i in s["proposal"].items() if q in ("E", "I") and s["columns"][i]["unit"]}
    if "I" not in own and "I" not in s["ambiguous"]:
        return ()
    if "E" in own:
        return both if "T" in s["proposal"] else ("ec_cv",)
    return ("ec_ca",) if "T" in s["proposal"] else ()


def sign_of(meta) -> tuple[str | None, str]:
    """(„anodic+“ oder None, Textschlüssel): was die Datei bzw. ihr Programm zum Vorzeichen des Stroms sagt."""
    if "source" not in meta:                              # Gamry: CONVENTION 1 oder ohne Angabe = anodisch positiv
        return ("anodic+", "ec_sign_gamry") if meta.get("convention") in (None, 1) else (None, "ec_sign_other")
    conv, how = meta["sign"]
    return conv, {"doc": "ec_sign_doc", "default": "ec_sign_default"}.get(how, "ec_sign_none")


def reference_of(meta) -> str:
    """Bezugselektrode, wie die Datei sie nennt („SCE Saturated Calomel Electrode“, ohne ihren Zahlenwert), sonst ""."""
    ref = re.sub(r"\s*\([-+]?\d+(?:[.,]\d+)?\s*V\)\s*$", "", meta.get("reference") or "").strip()
    return "" if ref.lower() in ("unspecified", "none") else ref


def passes(E) -> int:
    """Zahl der Durchläufe (Richtungswechsel über ein Fünftel der Spanne) einer Kurve ohne Zyklusnummern."""
    E = np.asarray(E, float)
    E = E[np.isfinite(E)]
    if len(E) < 3 or not np.ptp(E) > 0:
        return 0
    tol, n, d, ext = 0.2 * float(np.ptp(E)), 0, 0, E[0]
    for v in E:
        if d == 0:
            if abs(v - ext) > tol:
                d, n, ext = (1 if v > ext else -1), 1, v
        elif (v - ext) * d > 0:
            ext = v
        elif abs(v - ext) > tol:
            d, n, ext = -d, n + 1, v
    return n


def read_cv(path, cols=None) -> dict:
    """Für den CV-Tab: Strom und Potential müssen da sein und das Potential muss laufen, sonst ValueError."""
    d = read_any(path, cols)
    if "source" not in d["meta"]:
        return d                                          # Gamry wie bisher
    name = Path(path).name
    if any("J" in c for c in d["cycles"]):
        raise ValueError(T("ec_density", name=name))
    if kind_of(d) == "ca":
        raise ValueError(T("ec_not_cv", name=name, t=d["meta"]["technique"] or T("ec_i_t")))
    ok = [c for c in d["cycles"] if np.isfinite(c["E"]).all() and np.isfinite(c["I"]).all() and len(c["E"]) >= 10
          and np.ptp(c["E"]) > 0.01]
    if not ok:
        raise ValueError(T("ec_no_cv", name=name))
    if len(ok) < len(d["cycles"]):                        # kurze Stücke (Endpunkt), wie bei Gamry
        d["meta"]["warnings"].append(T("ec_short_cycles", n=len(d["cycles"]) - len(ok)))
    if any("I2" in c for c in ok):
        d["meta"]["warnings"].append(T("ec_second_we"))
    d["cycles"] = ok
    return d


def read_ca(path, cols=None) -> dict:
    """Strom gegen Zeit -> dict(meta, t [s], I [A], E [V] oder None). Mehrere Stücke hintereinander wie in der Datei."""
    d, name = read_any(path, cols), Path(path).name
    if any("J" in c for c in d["cycles"]):
        raise ValueError(T("ec_density", name=name))
    if kind_of(d) == "cv":
        raise ValueError(T("ec_not_ca", name=name))
    if not has(d, "T", "I"):
        raise ValueError(T("ec_no_ca", name=name))
    t, i, e = (np.concatenate([c[k] for c in d["cycles"]]) for k in ("T", "I", "E"))
    if not (np.isfinite(t).all() and np.isfinite(i).all()):
        raise ValueError(T("ec_no_ca", name=name))
    return {"meta": d["meta"], "t": t, "I": i, "E": e if np.isfinite(e).all() else None}