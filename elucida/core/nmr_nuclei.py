"""
elucida/core/nmr_nuclei.py - was je Kern gilt (ohne Qt): Zeichen für die Kernzahl, Nachkommastellen, welche Auswertung und
welche Vorschläge es gibt und warum einer fehlt, Anfangsausschnitt, Name der Bezugssubstanz. Tab, Auswertungsseite, SI-Zeile
und Methodentext lesen nur hier; nichts, was nur an ¹H oder ¹³C geprüft ist, gilt still für andere Kerne.
"""
from __future__ import annotations

import math
import re

from elucida.app.i18n import T

TESTED = ("1H", "13C")                      # an echten Daten eingefroren (Signalsuche, Peakliste, Phase, Basislinie)
SYMBOL = {"2H": "D", "3H": "T"}             # Kernzahl „9D“: Isotope mit eigenem Zeichen
DIGITS = {"1H": 2}                          # Stellen von δ, alle übrigen 1
SIGNED = ("DEPT", "APT")                    # Vorzeichen zählt: keine Integrale (wie `tabs.nmr.SIGNED_KINDS`)
RANGE_MIN = 0.01                            # Anfangsausschnitt: Linien ab 1 % der höchsten liegen darin
RANGE_PAD = (0.15, 0.06)                    # … Rand je Seite: 15 % der Spanne der Linien, mindestens 6 % des Sweeps


def symbol(nucleus):
    """Zeichen hinter der Kernzahl: „H“, „F“, „P“, „D“; "" ohne lesbaren Kern."""
    m = re.fullmatch(r"\d+([A-Z][a-z]?)", nucleus or "")
    return SYMBOL.get(nucleus, m.group(1)) if m else ""


def count_text(n, nucleus):
    """Kernzahl wie gedruckt: „3F“, „1P“; "" ohne Zahl."""
    return "" if n is None else f"{n:g}{symbol(nucleus)}"


def read_symbol(nucleus):
    """Zeichen, das beim Lesen einer Zeile als Kernzahl gilt: „H“, „F“ …; ¹³C keines („2C“ bleibt wie eingegeben in der
    Zuordnung, die Zeile druckt dort keine Kernzahl)."""
    return "" if nucleus == "13C" else symbol(nucleus)


def digits(nucleus, own=None):
    """Nachkommastellen von δ: Wahl des Nutzers am Spektrum (0 bis 3), sonst ¹H 2, alle anderen 1."""
    return min(3, max(0, int(own))) if own is not None else DIGITS.get(nucleus, 1)


def signal_class(sig):
    """Klasse eines Signals wie in Tabelle und Eingabe: „br s“, „d“, „m“ (gespeichert: mult „s“ + broad)."""
    return ("br " if sig.get("broad") else "") + (sig.get("mult") or "m")


def split_class(text):
    """Eingabe „br s“, „br. s“, „brs“, „br“ -> („s“, True); „dd“ -> („dd“, False)."""
    m = re.fullmatch(r"\s*(br\.?|b(?=s))?\s*(\S*)\s*", text or "")
    if not m:
        return (text or "").strip(), False
    return (m.group(2) or ("s" if m.group(1) else "")), bool(m.group(1))


def evaluation(nucleus, kind="", noe=False):
    """Was ein eigenes 1D-Spektrum dieses Kerns hergibt -> dict:
    symbol: Zeichen der Kernzahl; digits: Vorgabe der Stellen von δ;
    integrals: gelten Integrale und Kernzahl (¹³C und DEPT/APT nicht);
    signals: „auto“ (Signalsuche) oder „manual“ (Bereich ziehen, Klasse und J eingeben); beide mit Kernzahl druckbar;
    peak_list: druckt die SI auch eine bestätigte Peakliste ohne Kernzahl (alle außer ¹H);
    suggest: {„multiplets“, „peaks“, „phase“: "" = möglich, sonst der Grund als Text};
    notes: Hinweise als Text (NOE)."""
    signed = any(kind.startswith(k) for k in SIGNED)
    out = dict(symbol=symbol(nucleus), digits=digits(nucleus), integrals=nucleus != "13C" and not signed,
               signals="auto" if nucleus == "1H" and not signed else "manual", peak_list=nucleus != "1H",
               suggest=dict(multiplets=T("nmr_signed_note") if signed else "" if nucleus == "1H"
                            else T("nmrx_no_search", nuc=sup(nucleus)),
                            peaks="", phase=T("nmr_signed_note") if signed else ""), notes=[])
    if noe and out["integrals"]:
        out["notes"].append(T("nmrx_noe"))
    return out


def sup(nucleus):
    """„19F“ -> „¹⁹F“."""
    k = len(nucleus) - len(nucleus.lstrip("0123456789"))
    return nucleus[:k].translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")) + nucleus[k:]


def _nice(v):
    """Kleinster Wert 1, 2, 5 · 10ⁿ ≥ v (Raster des Ausschnitts)."""
    e = 10.0 ** math.floor(math.log10(max(v, 1e-6)))
    return next(k * e for k in (1, 2, 5, 10) if k * e >= v * (1 - 1e-9))


def first_range(data, lines, spans=()):
    """Anfangsausschnitt für Kerne ohne übliche Achse (nicht ¹H/¹³C) -> (links, rechts) in ppm, fallend.
    data = (kleinster, größter) Wert der Achse, lines = [(ppm, Höhe)] (`nmr_analysis.line_list`) auf derselben Achse, spans =
    [(lo, hi, …)] der gedruckten Signale. Darin liegen alle gedruckten Signale und alle Linien ab RANGE_MIN der höchsten,
    mit Rand, auf ein rundes Raster erweitert und nie über die Messung hinaus. Ohne Linien und Signale das ganze Spektrum."""
    lo0, hi0 = min(data), max(data)
    top = max((h for _, h in lines), default=0.0)
    at = [x for x, h in lines if h >= RANGE_MIN * top] + [v for s in spans for v in s[:2]]
    at = [x for x in at if lo0 <= x <= hi0]
    if not at:
        return float(hi0), float(lo0)
    lo, hi = min(at), max(at)
    pad = max(RANGE_PAD[0] * (hi - lo), RANGE_PAD[1] * (hi0 - lo0))
    g = _nice((hi - lo + 2 * pad) / 10)
    lo, hi = max(lo0, math.floor((lo - pad) / g) * g), min(hi0, math.ceil((hi + pad) / g) * g)
    return float(hi), float(lo)


def scale_text(nucleus, scale=None):
    """Bezugssubstanz der Ξ-Skala eines Kerns („CCl3F“, „85% H3PO4“; ¹⁵N nach Wahl „liquid NH3“/„MeNO2“), "" unbekannt."""
    from elucida.core import nmr_analysis as NA
    return NA.xi_of(nucleus, scale)[1]


# ---------------------------------------------------------------------------- Entkopplung aus dem Pulsprogramm
_ON, _OFF = re.compile(r"\bcpd(?:s|ngs|hd)?\d*:f(\d)"), re.compile(r"\bdo:f(\d)")
_PULSE = re.compile(r"(?:^|[\s(])p\d+(?:\*[\d.]+)?(?::\w+)?\s+ph\d+")


def decoupling(program, nuclei):
    """Entkopplung aus dem Text des ausgeführten Pulsprogramms (Datei `pulseprogram`) -> dict(nucleus, noe) oder None.
    nuclei: {Kanal: Kern} aus acqus (NUC1 …). nucleus = Kern, der während der Aufnahme entkoppelt wird; noe = der Entkoppler
    läuft schon vor dem ersten Puls (Wartezeit: NOE, Integrale nicht quantitativ). Nicht erkennbar: None, nie geraten – NUC2
    allein und der Name des Programms belegen nichts."""
    on, early, wait = set(), None, False
    for raw in program.splitlines():
        ln = raw.split(";")[0]
        if not ln.strip() or ln.lstrip().startswith(("#", '"', "define")):
            continue
        for m in sorted([*_ON.finditer(ln), *_OFF.finditer(ln)], key=lambda m: m.start()):
            if m.re is _ON:
                on.add(m.group(1))
            else:
                on.discard(m.group(1))
        if early is None and _PULSE.search(ln):
            early = set(on)
        if re.search(r"\bgo\s*=", ln) or wait and re.search(r"\baq\b", ln):
            ch = sorted(c for c in on if c != "1" and nuclei.get(int(c)) not in (None, nuclei.get(1)))
            if len(ch) != 1:                               # nichts oder zwei Kanäle: nicht eindeutig zu nennen
                return None
            return dict(nucleus=nuclei[int(ch[0])], noe=ch[0] in (early or ()))
        wait = wait or bool(re.search(r"\badc\b", ln))
    return None
