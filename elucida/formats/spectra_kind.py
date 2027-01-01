"""elucida/formats/spectra_kind.py - Welche Messung steckt in einer Textdatei mit Zahlenspalten (oder einer Cary-Datei)?

Nur, was die Datei selbst sagt: Spaltenköpfe, Einheiten, Probennamen, Aufnahmezeiten. Ein Ergebnis = eindeutig, mehrere =
der Nutzer wählt (nie raten, nie nach dem Dateinamen). Ohne jeden Hinweis bleibt es bei Absorptionsspektren: deren Tab fragt
selbst nach den Konzentrationen. Kein Qt."""
from __future__ import annotations

import re
from pathlib import Path

from elucida.core import uvvis as core

KINDS = ("eps", "uvkin", "fluo_em", "fluo_exc", "fluo_decay", "fluo_irf", "raman", "epr", "irms_text", "ec_cv", "ec_ca", "chrom", "thermal")
_TIME = re.compile(r"^\W*(?:delay\s+)?(?:time|zeit|t)\b[^\t;,]*(?<![A-Za-z])(?:ps|ns|[µμu]s)(?![A-Za-z])", re.I)
_FIELD = re.compile(r"^\W*(?:magnetic\s+)?(?:B0?|field|magnetfeld)\s*[\[(/]\s*(?:m?T|k?G|gauss)\b", re.I)
_WAVENUMBER = re.compile(r"wave\s*number|wellenzahl|cm\s*\^?\s*[-−⁻]\s*[1¹]|1\s*/\s*cm", re.I)
_NM = re.compile(r"wavelength|wellenl[äa]nge|\bnm\b", re.I)
_SCAN = re.compile(r"scan\s*(?:mode|type)\W+(emission|excitation)\b", re.I)


def _head(text):
    """Zeilen vor dem Zahlenblock (höchstens 40): Spaltenköpfe und Angaben darüber."""
    out = []
    for ln in text.splitlines()[:40]:
        s = ln.strip()
        if s and re.match(r"[-+]?[\d.]", s) and len(re.findall(r"[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?", s)) >= 2 \
                and not re.search(r"[A-Za-zµμ]{2,}", s):
            break
        if s:
            out.append(s)
    return out


def _text(path):
    raw = Path(path).read_bytes()
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    return core._read_text(path)


def _absorption(samples):
    """Absorptionsspektren: Verdünnungsreihe, Titration oder Zeitreihe derselben Lösung?"""
    from elucida.tabs.uvkin import eq_from_name, is_baseline
    real = [s for s in samples if not is_baseline(s["name"])]
    if len(real) < 2:
        return ("eps",)
    if all(eq_from_name(s["name"]) is not None for s in real):
        return ("uvkin",)                                     # Äquivalente stehen im Namen: Titration
    conc = {s["parsed"][1:] for s in real if s["parsed"]}
    timed = all(s.get("time") is not None for s in real)
    if len(conc) == 1 and all(s["parsed"] for s in real) and timed and len({s["time"] for s in real}) > 1:
        return ("uvkin",)                                     # eine Konzentration, verschiedene Zeiten
    if len(conc) < 2 and timed:
        return ("eps", "uvkin")
    return ("eps",)


def says_absorption(path) -> bool:
    """Nennt die Datei selbst eine Wellenlänge oder Absorbanz (oder ist sie eine Cary-Datei)? U1: dann ist sie auch auf dem Tab
    CV oder H-Cell ein Spektrum, ohne Rückfrage."""
    if Path(path).suffix.lower() in core.BINARY_EXT:
        return True
    head = "\n".join(_head(_text(path)))
    return bool(_NM.search(head) or re.search(r"\babs", head, re.I))


def device_kind(path):
    """Dateien mit eigenem Kopf: „chrom“ (HPLC/GC), „thermal“ (TGA/DSC), „jcamp“, „mzml“, Textberichte „peaks“ (Peaktabellen)
    und „ea“ (Elementaranalyse) oder None."""
    from elucida.core.lab_curves import detect
    from elucida.formats.jcamp import is_jcamp
    from elucida.formats.mzml import is_mzml
    from elucida.formats.report_text import kind as report_kind
    p = Path(path)
    if not p.is_file() or p.suffix.lower() in core.BINARY_EXT | {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".docx"}:
        return None
    return "mzml" if is_mzml(p) else "jcamp" if is_jcamp(p) else detect(p) or report_kind(p)


def kinds(path) -> tuple[str, ...]:
    """Mögliche Messarten einer Datei (.csv, .txt oder Cary-Binärdatei), wahrscheinlichste zuerst."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext in core.BINARY_EXT:
        if ext in (".fbsw", ".fdsw"):                         # Cary Eclipse: Emission oder Anregung steht nicht belegt fest
            return ("fluo_em", "fluo_exc")
        try:
            return _absorption(core.read_samples([p]))
        except Exception:                                     # unlesbar: der Tab meldet den Grund
            return ("eps",)
    dev = device_kind(p)
    if dev in ("chrom", "thermal"):
        return (dev,)
    # -- U1: Elektrochemie (EC-Lab, CH Instruments, NOVA, PSTrace, Spalten mit Potential und Strom)
    from elucida.formats.echem_any import drop_kinds
    ec = drop_kinds(p)
    if ec:
        return ec
    # -- Ende U1
    text = _text(p)
    head = _head(text)
    joined = "\n".join(head)
    if re.search(r"\braman\b", joined, re.I):
        return ("raman",)
    if any(_TIME.search(ln) for ln in head):
        return ("fluo_irf",) if re.search(r"\b(?:irf|prompt|instrument\s+response)\b", joined, re.I) else ("fluo_decay",)
    if any(_FIELD.search(ln) for ln in head):
        return ("epr",)
    if _WAVENUMBER.search(joined) and not _NM.search(joined):
        if re.search(r"%\s*T\b|transmi|durchl", joined, re.I):   # Transmission gibt es nur im IR
            return ("irms_text",)
        return ("raman", "irms_text")
    if re.search(r"intensit|counts|\bcps\b", joined, re.I) and not re.search(r"\babs", joined, re.I):
        scan = {m.lower() for m in _SCAN.findall(text)}
        return {frozenset({"emission"}): ("fluo_em",), frozenset({"excitation"}): ("fluo_exc",)}.get(
            frozenset(scan), ("fluo_em", "fluo_exc"))
    try:
        return _absorption(core.read_samples([p]))
    except Exception:
        return ("eps",)


def kinds_together(paths) -> tuple[str, ...]:
    """Mehrere Absorptionsdateien auf einmal: dieselben Probennamen in jeder Datei = dieselbe Lösung zu verschiedenen
    Zeiten oder wiederholt gemessen, also Kinetik oder Verdünnungsreihe – fragen. Sonst die Art der einzelnen Dateien."""
    each = [kinds(p) for p in paths]
    if len(paths) < 2 or any(k != ("eps",) for k in each):
        return each[0] if len(set(each)) == 1 else tuple(dict.fromkeys(k for ks in each for k in ks))
    try:
        names = [frozenset(s["name"] for s in core.read_samples([p])) for p in paths]
        timed = all(s.get("time") is not None for p in paths for s in core.read_samples([p]))
    except Exception:
        return ("eps",)
    return ("uvkin", "eps") if timed and len(set(names)) == 1 else ("eps",)