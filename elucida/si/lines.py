"""SI-Zeilen und SI-Export: UV-Vis-Zeile (ε-Tab), Elementaranalyse, Word-Datei (docx ohne Zusatzpaket).

Stil wie in den SI der Arbeitsgruppe: „m.p. …; IR [cm-1]: ṽ = …; HR-MS-ESI(+) calc. …; found …;
UV-Vis: λmax: 350 nm (ε = 12000 cm-1 M-1), …“. Die Elementaranalyse ist aufgebaut wie die HR-MS-Zeile:
„Elemental analysis (%) calc. C18H18N2O: C 77.67, H 6.52, N 10.06; found C 77.41, H 6.59, N 9.87“ (wie HR-MS).
"""
from __future__ import annotations

import contextlib
import html as _html
import math
import os
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from elucida.core import progress
from elucida.core import uvvis as core
from elucida.formats.elements import ELEMENTS
from elucida.app.i18n import T
from elucida.si import presets as PRE
from elucida.tabs.ir_ea import _FTOKS, element_of_key, formula_str, mono_mass, parse_formula
from elucida import replace_file

# Mittlere Atommassen (IUPAC 2021, konventionelle Werte) für die Elementaranalyse
AVG = {"H": 1.008, "D": 2.014, "Li": 6.94, "B": 10.81, "C": 12.011, "N": 14.007, "O": 15.999, "F": 18.998,
       "Na": 22.990, "Mg": 24.305, "Al": 26.982, "Si": 28.085, "P": 30.974, "S": 32.06, "Cl": 35.45, "K": 39.098,
       "Ca": 40.078, "Ti": 47.867, "V": 50.942, "Cr": 51.996, "Mn": 54.938, "Fe": 55.845, "Co": 58.933,
       "Ni": 58.693, "Cu": 63.546, "Zn": 65.38, "Ga": 69.723, "Ge": 72.630, "As": 74.922, "Se": 78.971,
       "Br": 79.904, "Rb": 85.468, "Sr": 87.62, "Y": 88.906, "Zr": 91.224, "Mo": 95.95, "Ru": 101.07,
       "Rh": 102.906, "Pd": 106.42, "Ag": 107.868, "Cd": 112.414, "In": 114.818, "Sn": 118.710, "Sb": 121.760,
       "Te": 127.60, "I": 126.904, "Cs": 132.905, "Ba": 137.327, "La": 138.905, "Hf": 178.49, "W": 183.84,
       "Re": 186.207, "Os": 190.23, "Ir": 192.217, "Pt": 195.084, "Au": 196.967, "Hg": 200.592, "Tl": 204.38,
       "Pb": 207.2, "Bi": 208.980}
EA_ELEMENTS = ("C", "H", "N", "S")          # was CHNS-Analysatoren messen


# ---------------------------------------------------------------------------- Geschützte Leerzeichen
NBSP = "\u00a0"
_UNITS = ("°C|K|°|Å|nm|pm|mm|cm|µm|μm|m|mg|µg|μg|g|kg|mmol|µmol|μmol|mol|mL|µL|μL|L|mM|µM|μM|M|N|equiv|eq|h|min|ms|s|"
          "ppm|kHz|MHz|GHz|Hz|mT|mV|V|eV|Eh|E<sub>h</sub>|kcal|kJ|atm|mbar|bar|Torr|Da|wt%|%")
_NB_RULES = [
    (re.compile(r"(?<=\d)[ ]+(?=(?:" + _UNITS + r")(?![A-Za-z0-9]))"), NBSP),          # Zahl ↔ Einheit: 67 °C, 0.82 mmol
    (re.compile(r"[ ]+([=±≈])[ ]+"), NBSP + r"\1" + NBSP),                            # ε = 12000, 7.39 ± 0.01
    (re.compile(r"(?<=</sup>)[ ]+(?=[A-Za-zµμ]+<sup>)"), NBSP),                        # cm<sup>-1</sup> M<sup>-1</sup>
    (re.compile(r"(?<=-1)[ ]+(?=[A-Za-zµμ]+-1\b)"), NBSP),                             # cm-1 M-1 (Klartext)
    (re.compile(r"(?<=⁻¹)[ ]+(?=[A-Za-zµμ]+⁻¹)"), NBSP),                               # cm⁻¹ M⁻¹
    (re.compile(r"(?<![\w.])([A-Z][a-z]?)[ ]+(?=\d{1,3}\.\d{2}\b)"), r"\1" + NBSP),     # Elementaranalyse: C 77.67
    (re.compile(r"\bm\.p\.[ ]+"), "m.p." + NBSP),
]


def nbsp(text):
    """Geschützte Leerzeichen (U+00A0) zwischen Zahl und Einheit, um =/±, in zusammengesetzten Einheiten und in der
    Elementaranalyse – Word bricht dort nicht mehr um. Funktioniert für Klartext und das kleine HTML der SI-Zeilen."""
    for rx, rep in _NB_RULES:
        text = rx.sub(rep, text)
    return text


# ---------------------------------------------------------------------------- Elementaranalyse
def mp_text(text: str) -> str:
    """Schmelzpunkt wie in der SI: „m.p.“ davor weg, nur Zahl/Bereich (auch „>300“) -> „ °C“ ergänzen."""
    mp = re.sub(r"(?i)^m\.?\s*p\.?\s*", "", text or "").strip()
    mp = re.sub(r"(?<=\d),(?=\d)", ".", mp)          # englische SI: Dezimalpunkt (auch „120,5 °C“)
    if re.fullmatch(r"[<>≤≥~]?\s*\d+(?:[.,]\d+)?(?:\s*[-–−]\s*\d+(?:[.,]\d+)?)?", mp):
        mp += " °C"
    return mp


_SOLV_PART = re.compile(rf"([\s,;·•+]*)(\d+(?:[.,]\d+)?)?\s*({_FTOKS})")


def _scan_solvate(text):
    """-> [[Anzahl, Formel, nur durch Leerzeichen getrennt und mit eigenem Faktor]]. Leerzeichen trennen Solvate, aber
    nicht innerhalb einer Formel („C4H8 O“, „CH3 OH“): ein Teil aus einem einzigen Element oder mit ungerader
    Elektronenzahl ist kein Solvat für sich, er gehört zum Teil davor."""
    s, out, pos = (text or "").strip().rstrip(",;·•+ "), [], 0

    def alone(f):                                      # kann der Teil ein eigenes Molekül sein?
        counts = parse_formula(f)
        z = sum((1 if el == "D" else ELEMENTS.index(element_of_key(el)) + 1) * k for el, k in counts.items())
        return len(counts) > 1 and z % 2 == 0
    while pos < len(s):
        m = _SOLV_PART.match(s, pos)
        if not m or out and not m.group(1) and s[pos - 1] not in " ":
            raise ValueError(T("ea_solvate_bad", s=s[pos:].strip()))
        sep, num, f = m.groups()
        blank = bool(out) and not sep.strip()
        if blank and not num and not (alone(out[-1][1]) and alone(f)):
            out[-1][1] += f
        else:
            out.append([float(num.replace(",", ".")) if num else 1.0, f, blank and (bool(num) or out[-1][0] != 1)])
        pos = m.end()
    for _, f, _ in out:
        parse_formula(f)                               # prüft die Formel
    return out


def parse_solvate(text: str) -> list[tuple[float, str]]:
    """'0.5 CH2Cl2, H2O' / '0.5CH2Cl2·H2O' / '0,5 CH2Cl2 H2O' -> [(0.5, 'CH2Cl2'), (1.0, 'H2O')]."""
    return [(n, f) for n, f, _ in _scan_solvate(text)]


def solvate_hint(text: str) -> str:
    """Lesart als „0.5 CH2Cl2 + H2O“, wenn Solvate nur durch Leerzeichen getrennt sind und nicht denselben Faktor haben
    (bis 1.5.1 galt der erste Faktor für alle: die berechneten Werte ändern sich); sonst ''."""
    parts = _scan_solvate(text)
    return " + ".join(("" if n == 1 else _num(n) + " ") + f for n, f, _ in parts) if any(b for *_, b in parts) else ""


def ea_composition(formula: str, solvate: str = "") -> dict:
    """Massenanteile in % (Formel + Solvat, mittlere Atommassen)."""
    counts = dict(parse_formula(formula))
    for n, f in parse_solvate(solvate):
        for el, k in parse_formula(f).items():
            counts[el] = counts.get(el, 0) + n * k
    missing = [el for el in counts if el not in AVG and not el.startswith("[")]
    if missing:
        raise ValueError("keine Atommasse für " + ", ".join(missing))
    # Isotope ([13C], D) wie ChemDraw: beim Element, mit der Masse des Isotops (C20[13C]H24N4: C 75.94; D bei H)
    mass = {el: AVG[el] if el in AVG else mono_mass(el) for el in counts}
    mw = sum(mass[el] * k for el, k in counts.items())
    out = {}
    for el, k in counts.items():
        e = "H" if el == "D" else element_of_key(el)
        out[e] = out.get(e, 0.0) + 100 * mass[el] * k / mw
    return out


def _num(n):
    return f"{n:g}"


def ea_formula_label(formula: str, solvate: str = "") -> str:
    """'C18H18N2O·0.5CH2Cl2' (Klartext)."""
    f = formula_str(parse_formula(formula))
    for n, s in parse_solvate(solvate):
        f += "·" + ("" if n == 1 else _num(n)) + s
    return f


def _sub_html(f):
    h = re.sub(r"(?<=[A-Za-z\)])(\d+(?:\.\d+)?)", r"<sub>\1</sub>", _html.escape(f))
    return re.sub(r"\[(\d+)([A-Z][a-z]?)\]", r"<sup>\1</sup>\2", h)          # Isotope wie RDKit: [13C]


# Formelteile in Freitext: Elementsymbole und übliche Abkürzungen (n-Bu4NPF6, Et2O, (CH3)2); zwei Buchstaben zuerst
_FORMULA_SYMS = sorted(set(ELEMENTS) | {"D", "Me", "Et", "Pr", "Bu", "Ph", "Cp", "Ac", "Tf", "Ts", "Ms", "Bn", "Bz",
                                        "Py", "Fc", "Cy", "Mes", "Dipp"}, key=len, reverse=True)
_FORMULA_RE = re.compile(r"(?:(?:" + "|".join(_FORMULA_SYMS) + r")\d{0,3}|\(|\)\d{0,3})+")
_GASES = {"H", "N", "O", "F", "Cl", "Br", "I"}          # ein Symbol mit kleiner Zahl nur so (N2, O2), nicht „S1“, „D3“
_NO_FORMULA = {"BP86", "B3P86", "BPW91", "B3PW91", "PW91", "VWN3", "VWN5", "CC2", "CC3", "NBO3", "NBO5", "NBO6", "NBO7"}      # Methoden
_REF_WORD = re.compile(r"(?:Figures?|Fig\.|Tables?|Schemes?|Charts?|Eqs?\.|Equations?|Sections?)\s*$")


def _formula_sub(m):
    tok = m.group(0)
    units = re.findall(r"[A-Z][a-z]*", tok)
    nums = [int(n) for n in re.findall(r"\d+", tok)]
    if not nums or tok in _NO_FORMULA or not _FORMULA_RE.fullmatch(tok) or max(nums) > 99 and len(nums) < 2:
        return tok                                     # B3LYP, def2-SVP, PBE0, M06-2X, SP300 (C100H202 ja)
    if len(units) == 1 and not (units[0] in _GASES or units[0] != "D" and nums[0] >= 4
                                and not _REF_WORD.search(m.string[:m.start()])):
        return tok                                     # S1/T1 (Zustände), D3/D4 (Grimme), Figure S12; S8, C60 ja
    return re.sub(r"(?<=[A-Za-z\)])(\d+)", r"<sub>\1</sub>", tok)


def chem_html(text):
    """Freitext -> HTML wie in der SI: „mL-1“/„s-1“ hochgestellt, Zahlen in Formeln (CH2Cl2, n-Bu4NPF6, AgNO3)
    tiefgestellt; Zahlen nach Leerzeichen (0.1 M, 200 mV) und in Namen (B3LYP, Figure S12) bleiben."""
    h = _html.escape(text or "", quote=False)
    h = re.sub(r"(?<=[A-Za-z])(-\d)\b", r"<sup>\1</sup>", h)      # eine Ziffer: „P-100“ und „SP-50“ sind Geräte
    return re.sub(r"(?<![A-Za-z0-9])[A-Z(][A-Za-z0-9()]*", _formula_sub, h)


def _compound_sub(m):
    """Formel im Methodentext: nur mit mindestens zwei Elementen (CH2Cl2, C6F5I) oder „under N2“. Ein Symbol mit Zahl ist dort
    meist ein Atom, ein Zustand oder ein Formelzeichen (N2, S1, I0)."""
    tok = m.group(0)
    many = len(re.findall(r"[A-Z][a-z]*", tok)) > 1
    return _formula_sub(m) if many or tok in ("N2", "O2") and m.string[:m.start()].endswith("under ") else tok


_LOCANT = re.compile(r"(?<![A-Za-z>])((?:[NOSP](?:,[NOSP])*)|tert|sec|cis|trans|[nitompEZRS])(?=-[A-Za-z(\[<])")


def chem_name_html(text):
    """Name oder Formel eines Stoffs wie im Satz: Zahlen in Formeln tief (PdCl2(PPh3)2), Lokanten und Vorsilben kursiv
    (N,N-, tert-, n-, o-/m-/p-, cis-/trans-, (E)-/(Z)-, (R)-/(S)-). Nur Anzeige – gespeichert bleibt der reine Text."""
    h = chem_html(text)
    h = re.sub(r"\((E|Z|R|S)\)(?=-)", r"(<i>\1</i>)", h)
    return _LOCANT.sub(lambda m: ",".join(f"<i>{x}</i>" for x in m.group(1).split(",")), h)


def chem_plain(text):
    """Wie chem_html, aber als reiner Text mit tiefgestellten Ziffern (für Felder, die kein Rich-Text können)."""
    sub = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
    h = re.sub(r"<sub>(\d+)</sub>", lambda m: m.group(1).translate(sub), chem_html(text))
    return _html.unescape(re.sub(r"<[^>]+>", "", h))


from elucida.core.tables import MARK, marks, unmark  # noqa: E402,F401  (Größen-Markierung, gemeinsam)


def methods_html(text):
    """Methodentext (mit Markierung, sonst Klartext wie „SI-Text kopieren“) -> HTML für Word: Größen kursiv (`k`,
    Griechisch τ Φ ε ν λ χ, Indexgrößen A_0, E1/2, t1/2, Epa, ip, ΔBpp, v1/2, µB), Einheiten „cm-1“/„cm2“ und
    Zehnerpotenzen „10^-2“ hochgestellt, Indizes mit Unterstrich (A_red, τ_1, χ²_red) tiefgestellt. Summenformeln
    (CH2Cl2) wie in den Unterschriften, aber enger gefasst (`_compound_sub`; E1/2 ≠ E₁/2)."""
    h = _html.escape(text or "", quote=False)
    h = re.sub(r"(?<![A-Za-z0-9`])[A-Z(][A-Za-z0-9()]*(?![`/\d])", _compound_sub, h)
    h = re.sub(r"(?<![\w\-])([A-Z][A-Za-z0-9]*)\+(?=[\s.,;)]|$)", r"\1<sup>+</sup>", h)      # Kation: S3+, Fc+
    h = re.sub(r"(?<=[A-Za-z])(-\d)\b", r"<sup>\1</sup>", h)      # wie `chem_html`: Gerätenamen bleiben
    h = re.sub(r"10\^(-?\d+)", r"10<sup>\1</sup>", h)   # 3.90 × 10^-2 (core.sci_text)
    h = re.sub(r"10\^\(([-−]?)([A-Z])\)", r"10<sup>\1<i>\2</i></sup>", h)   # 1 − 10^(−A) (Quantenausbeute)
    h = re.sub(r"\b([Et])1/2(,app)?", r"<i>\1</i><sub>1/2\2</sub>", h)   # E1/2,app (SEC) ganz tief
    h = re.sub(r"\bv1/2\b", "<i>v</i><sup>1/2</sup>", h)   # ip vs. v1/2 (Randles–Ševčík)
    h = re.sub(r"\)(-?1/2)(?![\d/])", r")<sup>\1</sup>", h)   # (n·F·v·D/RT)1/2, (…)-1/2 (CV)
    h = re.sub(r"\bcm([23])\b", r"cm<sup>\1</sup>", h)
    h = re.sub(r"\bm2(?= s<sup>)", "m<sup>2</sup>", h)     # m2 s-1 (DOSY)
    h = h.replace("Fc0/+", "Fc<sup>0/+</sup>")         # wie die CV-Achse und die Unterschrift
    # CV/EPR-Kürzel wie in der Vorschau (STYLE._SCI): Epa, ΔEp, ip,r, isp, (isp)0, ΔBpp, µB
    h = re.sub(r"(?<![A-Za-z])E(pa|pc|p)\b", r"<i>E</i><sub>\1</sub>", h)
    h = re.sub(r"\bi(p,[rfac]|pa|pc|p|sp)\b", r"<i>i</i><sub>\1</sub>", h)
    h = re.sub(r"\)0(?=[/\s,.;)])", ")<sub>0</sub>", h)
    h = re.sub(r"ΔBpp\b", "Δ<i>B</i><sub>pp</sub>", h)
    h = re.sub(r"[µμ]B\b", "<i>µ</i><sub>B</sub>", h)
    h = re.sub(r"[µμ]_(eff|so|B)(?![A-Za-z])", r"<i>µ</i><sub>\1</sub>", h)                # Evans-Methode
    h = re.sub(r"Δν(?![A-Za-zα-ω_])", "Δ<i>ν</i>", h)
    h = re.sub(r"\b([EI])(a|0)\b", r"<i>\1</i><sub>\2</sub>", h)   # Ea (Arrhenius), I0 (EPR-Kinetik)
    h = re.sub(r"\bk0\b", "<i>k</i><sup>0</sup>", h)              # Standard-Geschwindigkeitskonstante (CV)
    h = re.sub(r"α2(?=·)", "<i>α</i><sup>2</sup>", h)            # Klingler–Kochi exp(−α2·n·F·ΔEp/RT)
    h = re.sub(r"\bD([OR])(?= = )", r"<i>D</i><sub>\1</sub>", h)   # DO = DR = D
    h = re.sub(r"(?<![A-Za-zα-ωΑ-Ω])(?<!<i>)([τλΦεχναψβ])(?![A-Za-zα-ω])", r"<i>\1</i>", h)   # Griechisch: Größe
    h = re.sub(r"(?<![A-Za-z0-9_])([A-Za-z])(?=_[A-Za-z0-9∞])", r"<i>\1</i>", h)   # A_0, k_r, Q_theo
    h = re.sub(r"(?:(?<=[A-Za-zνΔτλΦχ²])|(?<=</i>))_([A-Za-z0-9∞]+(?:,[A-Za-z0-9]+)*)", r"<sub>\1</sub>", h)
    return MARK.sub(r"<i>\1</i>", h)


def _ea_values(found, els):
    fv = {}
    for el in els:
        v = str((found or {}).get(el) or "").strip().replace(",", ".")
        if v:
            fv[el] = float(v)
            if not math.isfinite(fv[el]):
                raise ValueError(f"found {el}: {v}")
    return fv


def ea_check(formula: str, solvate: str, found: dict, found2: dict | None = None, rules: dict | None = None):
    """Je gemessenem Element -> [(El, calc, gefunden, 2. Messung oder None, Mittel oder None, Abweichung, ok)].
    Mit zweitem Wertesatz (Doppelbestimmung, Angew.) gilt das Mittel der beiden wie gedruckten Werte, sonst der eine
    Wert; Abweichung = Wert − calc wie gedruckt (2 Nachkommastellen), ok nach `presets.ea_ok`
    (rules: gewählte Datenregeln; None = die Regel nennt keine Grenze). Ein Element nur im zweiten Satz
    wird nicht verworfen: es steht mit diesem einen Wert unter „gefunden“ (welcher Satz, weiß ea_line)."""
    comp = ea_composition(formula, solvate)
    els = [el for el in EA_ELEMENTS if el in comp or (found or {}).get(el) or (found2 or {}).get(el)]
    f1, f2 = _ea_values(found, els), _ea_values(found2, els)
    rows = []
    for el in els:
        if el not in f1 and el not in f2:
            continue
        v1 = float(f"{f1.get(el, f2.get(el)):.2f}")
        v2 = float(f"{f2[el]:.2f}") if el in f1 and el in f2 else None
        mean = None
        if v2 is not None:                             # Mittel der gedruckten Werte, kaufmännisch gerundet (exakt)
            from decimal import Decimal, ROUND_HALF_UP
            mean = float(((Decimal(f"{v1:.2f}") + Decimal(f"{v2:.2f}")) / 2).quantize(Decimal("0.01"), ROUND_HALF_UP))
        d = (mean if mean is not None else v1) - float(f"{comp.get(el, 0.0):.2f}")
        rows.append((el, comp.get(el, 0.0), v1, v2, mean, d, PRE.ea_ok(d, rules)))
    return rows


def ea_line(formula: str, solvate: str, found: dict, found2: dict | None = None, rules: dict | None = None):
    """-> (Klartext, HTML, Hinweise). found: {'C': '77.41', …}; nur gemessene Elemente stehen bei found. found2: zweiter
    Wertesatz einer Doppelbestimmung (Angew.: beide Sätze und das Mittel angeben); geprüft wird dann das Mittel."""
    comp = ea_composition(formula, solvate)
    els = [el for el in EA_ELEMENTS if el in comp or (found or {}).get(el)]
    calc = ", ".join(f"{el} {comp.get(el, 0.0):.2f}" for el in els if el in comp)
    rows = ea_check(formula, solvate, found, found2, rules)
    notes = [(el, d) for el, _, _, _, _, d, ok in rows if ok is False]   # wie gedruckt verglichen (2 Nachkommastellen)
    label = ea_formula_label(formula, solvate)
    in1 = set(_ea_values(found, EA_ELEMENTS))
    in2 = set(_ea_values(found2, EA_ELEMENTS))
    if not in2:
        fnd = ", ".join(f"{el} {v1:.2f}" for el, _, v1, *_ in rows) if rows else "–"
    else:                                          # Doppelbestimmung: beide Wertesätze, Mittel nur wo zwei Werte
        set1 = ", ".join(f"{el} {v1:.2f}" for el, _, v1, *_ in rows if el in in1)
        set2 = ", ".join(f"{el} {v2 if v2 is not None else v1:.2f}" for el, _, v1, v2, *_ in rows if el in in2)
        once = [el for el, *_ in rows if (el in in1) != (el in in2)]
        extra = []
        if any(r[4] is not None for r in rows):
            extra.append("average " + ", ".join(f"{el} {m:.2f}" for el, _, _, _, m, *_ in rows if m is not None))
        if once:
            extra.append((", ".join(once[:-1]) + " and " + once[-1] if len(once) > 1 else once[0]) + " determined once")
        fnd = " and ".join(x for x in (set1, set2) if x) + (f" ({'; '.join(extra)})" if extra else "")
    # gleich aufgebaut wie die HR-MS-Zeile („calc. … ; found …“, Nutzerwunsch)
    plain = f"Elemental analysis (%) calc. {label}: {calc}; found {fnd}"
    html = f"<b>Elemental analysis</b> (%) calc. {_sub_html(label)}: {calc}; found {fnd}"
    return plain, html, notes


def ea_reason_line(reason: str):
    """Ohne Elementaranalyse: Begründung des Nutzers für die SI (Angew.: „an explanation for the omission“)."""
    reason = (reason or "").strip().rstrip(".")
    return (f"Elemental analysis: {reason}", f"<b>Elemental analysis</b>: {_html.escape(reason)}") if reason else ("", "")


# Reinheitsnachweis je Verbindung (Tab „Verbindung“; ACS/Organometallics: Identität und Reinheit samt Methode,
# Angew. B1): Schlüssel -> (Klartext, HTML); Reihenfolge = Reihenfolge im Satz
PURITY_METHODS = (("1H", "¹H NMR spectroscopy", "<sup>1</sup>H NMR spectroscopy"),
                  ("13C", "¹³C NMR spectroscopy", "<sup>13</sup>C NMR spectroscopy"),
                  ("qnmr", "quantitative ¹H NMR spectroscopy (qNMR)", "quantitative <sup>1</sup>H NMR spectroscopy (qNMR)"),
                  ("ea", "elemental analysis", "elemental analysis"),
                  ("hplc", "HPLC", "HPLC"), ("gc", "GC", "GC"))


def purity_line(methods, other: str = ""):
    """Gewählte Nachweise (+ Freitext des Nutzers) -> (Klartext, HTML) „Purity was established by … .“; leer ohne
    Angabe (nichts wird vermutet). ¹H und ¹³C zusammen: „¹H and ¹³C NMR spectroscopy“."""
    on = [m for m in PURITY_METHODS if m[0] in set(methods or ())]
    if {"1H", "13C"} <= {m[0] for m in on}:
        on = [("nmr", "¹H and ¹³C NMR spectroscopy", "<sup>1</sup>H and <sup>13</sup>C NMR spectroscopy")
              if m[0] == "1H" else m for m in on if m[0] != "13C"]
    items = [(p, h) for _, p, h in on]
    other = (other or "").strip().rstrip(".")
    if other:
        items.append((other, _html.escape(other)))
    if not items:
        return "", ""

    def join(xs):
        return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]
    return (f"Purity was established by {join([p for p, _ in items])}.",
            f"Purity was established by {join([h for _, h in items])}.")


# ---------------------------------------------------------------------------- UV-Vis
def uvvis_line(results, cfg, solvent: str = ""):
    """ε-Ergebnisse -> (Klartext, HTML): UV-Vis: λmax: 350 nm (ε = 12000 cm-1 M-1), … Nur Banden, die auch im Bild
    stehen (nicht abgewählt, R² ≥ Schwelle); ε gerundet auf die Genauigkeit des Standardfehlers (wie in der Tabelle,
    ohne ±). Ohne Molmasse: a in L g-1 cm-1."""
    molar = bool(core.conc_factor(cfg))
    items_p, items_h = [], []
    xl = cfg.get("xlim")
    for r in sorted(results, key=lambda r: r["lam"]):
        if not r.get("fit") or r.get("hidden") or (xl and not min(xl) <= r["lam"] <= max(xl)):   # wie das Bild
            continue
        v, _ = core.fmt_ve(r["eps"], r["eps_err"], max_decimals=core.eps_max_decimals(cfg))
        sh = ", sh" if r.get("shoulder") and (cfg.get("labels") or {}).get("mark_shoulders") else ""
        lam = core.fmt_lam(r["lam"])
        if molar:
            items_p.append(f"{lam} nm (ε = {v} cm-1 M-1{sh})")
            items_h.append(f"{lam} nm (<i>ε</i> = {v} cm<sup>-1</sup> M<sup>-1</sup>{sh})")   # Größe kursiv wie J, N
        else:
            items_p.append(f"{lam} nm (a = {v} L g-1 cm-1{sh})")
            items_h.append(f"{lam} nm (<i>a</i> = {v} L g<sup>-1</sup> cm<sup>-1</sup>{sh})")
    if not items_p:
        return "", ""
    head = "UV-Vis" + (f" ({solvent})" if solvent else "")
    plain = f"{head}: λmax: " + ", ".join(items_p)
    html = f"<b>{_html.escape(head)}</b>: <b>λ<sub>max</sub></b>: " + ", ".join(items_h)
    return plain, html


def kept_text(info):
    """Was die Reihen-Basislinie mit einem zu c proportionalen Anteil im Fenster gemacht hat: belassen oder keiner da."""
    how = ("linear regression of the window absorbance against `c`; criterion: slope larger than twice its standard error")
    if info.get("kept_slope"):
        return f"; a contribution proportional to the concentration in this range ({how}) was retained"
    return f"; no contribution proportional to the concentration was found in this range ({how})"


@marks
def eps_methods(cfg, results, spectra, solvent: str = "", with_results: bool = True):
    """SI-Text (englisch) zur ε-Bestimmung einer Verdünnungsreihe nach prepare_series: Basislinie, Fit A/d = m·c + b
    (OLS), Cutoff, Unsicherheiten; danach die Ergebnisse je Bande (ε ± SE wie in der Tabelle gerundet, 95-%-KI, n,
    R²; with_results=False: nur die Methode – im Word-Export doppelt zu Bild und UV-Vis-Zeile, Nutzerwunsch).
    Exponenten wie in der SI als „-1“."""
    fitted = [r for r in results if r.get("fit")]
    if not fitted:
        return ""
    molar = bool(core.conc_factor(cfg))
    unit = {"uM": "µM", "mg/mL": "mg mL-1"}.get(cfg["conc_unit"], cfg["conc_unit"])
    cs = sorted({s_["c"] for s_ in spectra})
    coef, cunit = ("ε", "cm-1 M-1") if molar else ("`a`", "L g-1 cm-1")   # Größen markiert (MARK)
    m = ["Molar absorption coefficients were determined from a dilution series" if molar else
         "Specific absorption coefficients `a` (no molar mass given) were determined from a dilution series",
         ""]
    m[0] += (f"{' in ' + solvent if solvent else ''} ({len(cs)} concentrations, {cs[0]:g}–{cs[-1]:g} {unit}, "
             f"path length {cfg['path_length_cm']:g} cm" + (f"; mass concentrations converted with `M` = "
                                                            f"{float(cfg['molar_mass_g_mol']):.2f} g mol-1"
                                                            if molar and cfg["conc_unit"] == "mg/mL" else "") + ").")
    bl = cfg.get("_baseline_info")
    if bl:
        a, b = bl["window"]
        txt = (f"Each spectrum was baseline-corrected by its median absorbance between {a:.0f} and {b:.0f} nm "
               "(the range of lowest absorbance of the most concentrated solution)")
        if cfg.get("baseline_mode") == "series" and len(spectra) >= 3:
            txt += kept_text(bl)
        m[1] = txt + "."
    sampling = "interpolated at the band wavelength"
    if cfg.get("avg_window_nm"):
        sampling = f"averaged over ±{cfg['avg_window_nm']:g} nm around the band wavelength"
    snap = (f", which was set to the local maximum within ±{cfg['snap_window_nm']:g} nm of the most concentrated "
            "unsaturated spectrum" if cfg.get("snap_window_nm") else "")
    from elucida.core import band_position as BPOS
    where = BPOS.text(cfg.get("_band_pos"), cfg["max_abs_fit"], [r["lam"] for r in fitted])
    if where:
        m.append(where)
    cuts = sorted({float(r["cutoff"]) for r in fitted})
    cut_txt = (f"`A` ≤ {cuts[0]:g}" if len(cuts) == 1 else
               f"`A` ≤ {cfg['max_abs_fit']:g} (band-specific limits: " + ", ".join(
                   f"{core.fmt_lam(r['lam'])} nm: {r['cutoff']:g}" for r in fitted if r["cutoff"] != cfg["max_abs_fit"]) + ")")
    model = "`A`/`d` = " + coef + "·`c` + `b`" if cfg["fit_intercept"] else "`A`/`d` = " + coef + "·`c`"
    dof = "`n` − 2" if cfg["fit_intercept"] else "`n` − 1"
    m.append(f"At each band, the absorbance ({sampling}{snap}) divided by the path length was fitted against the "
             f"concentration by ordinary least squares ({model}), using only points with {cut_txt} to stay in "
             f"the linear range; {coef} is the slope. Uncertainties are given as standard error (SE) and 95% "
             f"confidence interval (`t`(0.975; {dof})·SE); "
             + (f"{coef} and its uncertainties are given as integers." if molar
                else f"{coef} was rounded to the precision of the SE."))
    if any(r.get("hidden") for r in fitted):
        m.append(f"Bands with `R`² < {cfg['min_r2']:g} or deselected bands are listed but not labelled in the figure.")
    if not with_results:
        return " ".join(x for x in m if x)
    res = []
    for r in sorted(fitted, key=lambda r: r["lam"]):
        v, e = core.fmt_ve(r["eps"], r["eps_err"], max_decimals=core.eps_max_decimals(cfg))
        ci = r.get("eps_ci95")
        _, ci_s = core.fmt_ve(r["eps"], ci, max_decimals=core.eps_max_decimals(cfg)) if ci == ci else (None, None)
        sh = " (sh)" if r.get("shoulder") and (cfg.get("labels") or {}).get("mark_shoulders") else ""
        txt = f"{core.fmt_lam(r['lam'])} nm{sh}: {coef} = {v}" + (f" ± {e}" if e else "") + f" {cunit}"
        txt += f" (SE; 95% CI ± {ci_s}" if ci_s else " ("
        txt += f"{'; ' if ci_s else ''}`n` = {r['fit']['n']}, `R`² = {core.r2_text(r['fit']['r2'])})"
        if r.get("hidden"):
            txt += " [not in figure]"
        res.append(txt)
    return " ".join(x for x in m if x) + "\n\n" + "; ".join(res) + "."


# ---------------------------------------------------------------------------- Absatz und Word-Datei
def join_lines(parts):
    """Teilzeilen (Klartext, HTML) zu einem Absatz im SI-Stil: durch „; “ getrennt, Punkt am Ende."""
    parts = [(p.rstrip(" .;"), h.rstrip(" .;")) for p, h in parts if p]
    if not parts:
        return "", ""
    return "; ".join(p for p, _ in parts) + ".", "; ".join(h for _, h in parts) + "."


def html_runs(h):
    """Kleines HTML (b, i, sub, sup, br) -> [(Text, {b, i, sub, sup, br})]."""
    out, st = [], {"b": 0, "i": 0, "sub": 0, "sup": 0}
    for tok in re.split(r"(<[^>]+>)", h or ""):
        m = re.fullmatch(r"<(/?)(b|i|sub|sup)\s*>", tok)
        if m:
            st[m.group(2)] += -1 if m.group(1) else 1
        elif re.fullmatch(r"<br\s*/?>", tok):
            out.append(("", {"br"}))
        elif tok.startswith("<"):
            continue
        elif tok:
            out.append((_html.unescape(tok), {k for k, v in st.items() if v > 0}))
    return out


def markup_runs(markup, bold=False):
    """Tabellen-Markup des X-Ray-Tabs (*kursiv*, _{tief}, ^{hoch}, ~{Überstrich}, Zeilenumbruch \n) -> Läufe."""
    from elucida.tabs import xray as XRAY
    out = []
    for li, line in enumerate(str(markup).split("\n")):
        if li:
            out.append(("", {"br"}))
        for t, s_ in XRAY.runs(line):
            st = {k for k, c in (("i", "i"), ("sub", "s"), ("sup", "p"), ("ov", "o")) if c in s_}
            out.append((t, st | ({"b"} if bold else set())))
    return out


# ---------------------------------------------------------------------------- docx (Stil der SI)
# Gemessen an einer SI der Arbeitsgruppe (Word): A4, Ränder 2.5 cm, Arial 11 pt, Blocksatz, 1.5-zeilig, Hoch-/Tiefstellung
# 7 pt (Word: vertAlign), Dreilinien-Tabellen, Unterschriften „Figure Sn: …“ / „Table Sn: …“ (fett bis zum Doppelpunkt).
_FONT = '<w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial" w:eastAsia="Arial"/>'   # set_font ändert sie
TEXT_W = 11906 - 2 * 1417                  # Textbreite in twips (A4, 2.5 cm Rand)
COL_GAP = 425                              # Abstand zweier Spalten (0.75 cm)
_MONO = '<w:rFonts w:ascii="Courier New" w:hAnsi="Courier New" w:cs="Courier New" w:eastAsia="Courier New"/>'


# Vorlagen der Gesamt-SI: Kopf des Titelblatts und Bezeichnung von Abbildungen/Tabellen (Verlage schreiben für die SI
# kaum etwas vor; „group“ = SI der Gruppe, Angewandte/Wiley). colon: Trennzeichen nach der Nummer.
TEMPLATES = {
    # Gruppe: wie die eigene Angewandte-SI (gemessen)
    "group": dict(header="Supplementary Materials for", fig="Figure S", tab="Table S", colon=":", page="S"),
    # Wiley: „Supporting Information“, muss mit einem Inhaltsverzeichnis beginnen (Notice to Authors Angewandte)
    "wiley": dict(header="Supporting Information for", fig="Figure S", tab="Table S", colon=".", page=""),
    # ACS: Inhaltsverzeichnis mit Seitenzahlen verlangt (JOC); Seiten wie üblich S1, S2 …
    "acs": dict(header="Supporting Information for", fig="Figure S", tab="Table S", colon=".", page="S"),
    # RSC: „Fig. 1 Caption“ wie im Artikel, ohne Satzzeichen nach der Nummer
    "rsc": dict(header="Supplementary Information for", fig="Fig. S", tab="Table S", colon="", page=""),
    # Nature: „Supplementary Figure 1“, eigene Zählung, Legende wie im Artikel („|“)
    "nature": dict(header="Supplementary Information for", fig="Supplementary Figure ", tab="Supplementary Table ",
                   colon=" |", page=""),
}
_TEMPLATE = "group"
_PAGE_NUMBERS = False
# Bezeichner der Gesamt-SI (Projekteinstellung `si_naming`, Nature-Zeitschriften): "" = wie die Vorlage,
# "s" = „Figure S1 / Table S1“, "supplementary" = „Supplementary Figure 1 / Supplementary Table 1“
NAMINGS = {"s": ("Figure S", "Table S"), "supplementary": ("Supplementary Figure ", "Supplementary Table ")}
_NAMING = ""


def set_template(key, page_numbers=False, naming=""):
    """Vorlage für die folgenden Word-Exporte (Standard „group“; die Gesamt-SI setzt sie und danach zurück).
    page_numbers: Seitenzahl in der Fußzeile (Gesamt-SI; ACS mit „S“ davor). naming: Bezeichner (`NAMINGS`)."""
    global _TEMPLATE, _PAGE_NUMBERS, _NAMING
    _TEMPLATE = key if key in TEMPLATES else "group"
    _PAGE_NUMBERS = bool(page_numbers)
    _NAMING = naming if naming in NAMINGS else ""


def labels():
    """(Abbildung, Tabelle) vor der Nummer, z. B. („Figure S“, „Table S“): die eine Stelle für Unterschriften und
    Verweise im Text."""
    tpl = TEMPLATES[_TEMPLATE]
    return NAMINGS.get(_NAMING, (tpl["fig"], tpl["tab"]))


_REF_SP = "[  ]"
_REF_ITEM = r"S?" + _REF_SP + r"?\d+(?:[a-z](?![A-Za-z]))?"           # S3, S 3, S3a, 3 (nach „Supplementary“)
_REF_SEP = r"(?:" + _REF_SP + r"*[–—−-]" + _REF_SP + r"*|," + _REF_SP + r"*(?:and" + _REF_SP + r"+)?|" \
    + _REF_SP + r"+(?:and|&)" + _REF_SP + r"+)"
_REF_RE = re.compile(r"\b(Supplementary" + _REF_SP + r"+)?(Fig(?:ure)?s?\.?|Tables?)" + _REF_SP + r"+("
                     + _REF_ITEM + r"(?:" + _REF_SEP + _REF_ITEM + r")*)")


def rename_refs(text):
    """Verweise auf SI-Abbildungen/-Tabellen im Text (auch von Hand geschrieben) auf die gewählten Bezeichner umstellen;
    ohne eigene Bezeichner unverändert. Erkannt: „Figure S3“, „Fig. S3“, „Fig S3“, „Figure S 3“, „Figure S1a“,
    „Figures S1 and S2“, „Figure S1–S3“/„S1–3“, „Tables S1, S2“, „Supplementary Figure(s) 2 (and 3)“. Nur Formen mit
    „S“ oder „Supplementary“: ein „Figure 3“ meint den Artikel und bleibt; in einer Aufzählung endet der Verweis vor dem
    ersten Eintrag ohne „S“ (ein Bereich „S1–3“ zählt mit). Mehrere Einträge oder ein Bereich: Mehrzahl („Supplementary
    Figures 1–3“)."""
    if not _NAMING or not isinstance(text, str):
        return text
    fig, tab = labels()
    sep_re = re.compile("(" + _REF_SEP + ")")

    def sub(m):
        sup, head = bool(m.group(1)), m.group(2)
        parts = sep_re.split(m.group(3))
        items, seps = parts[0::2], parts[1::2]
        k = 0                                          # Einträge, die zum SI-Verweis gehören
        for i, it in enumerate(items):
            if not (sup or it.startswith("S") or (i > 0 and re.search("[–—−-]", seps[i - 1]))):
                break
            k = i + 1
        if k == 0:
            return m.group(0)
        label = tab if head.startswith("Table") else fig
        if k > 1 or head.rstrip(".").endswith("s"):
            label = label.replace("Figure", "Figures").replace("Table", "Tables")
        pre = "S" if label.rstrip().endswith("S") else ""
        nums = [re.sub("^S" + _REF_SP + "?", "", it) for it in items[:k]]
        out = label + nums[0] + "".join(sp + pre + n for sp, n in zip(seps[:k - 1], nums[1:]))
        return out + "".join(parts[2 * k - 1:])
    return _REF_RE.sub(sub, text)


def set_font(name):
    """Schriftart aller Word-Exporte (Standard Arial wie die SI der Gruppe); die Größe bleibt 11 pt, weil
    two_per_page mit dieser Zeilenhöhe rechnet."""
    global _FONT
    n = _html.escape((name or "").strip() or "Arial", quote=True)
    _FONT = f'<w:rFonts w:ascii="{n}" w:hAnsi="{n}" w:cs="{n}" w:eastAsia="{n}"/>'


def _run_xml(text, st, size=22):
    if "br" in st:
        return "<w:r><w:br/></w:r>"
    if "ov" in st:                          # Überstrich: Formelobjekt „Balken oben“, Text als Arial (m:nor)
        wr = _FONT + ("<w:b/>" if "b" in st else "") + ("<w:i/>" if "i" in st else "") + \
            f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
        t = _html.escape(text, quote=False)
        return ('<m:oMath><m:bar><m:barPr><m:pos m:val="top"/><m:ctrlPr><w:rPr>' + wr + '</w:rPr></m:ctrlPr>'
                '</m:barPr><m:e><m:r><m:rPr><m:nor/></m:rPr><w:rPr>' + wr + f'</w:rPr><m:t>{t}</m:t></m:r></m:e>'
                '</m:bar></m:oMath>')
    if "\t" in text and text.strip("\t") == "":
        return "<w:r>" + "<w:tab/>" * len(text) + "</w:r>"
    props = (_MONO if "mono" in st else _FONT) + ("<w:b/><w:bCs/>" if "b" in st else "") + \
        ("<w:i/><w:iCs/>" if "i" in st else "")
    if "sub" in st:
        props += '<w:vertAlign w:val="subscript"/>'
    elif "sup" in st:
        props += '<w:vertAlign w:val="superscript"/>'
    props += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    t = _html.escape(text, quote=False)
    if "sup" in st:                         # Exponent „-1“: geschützter Trennstrich, Word bricht „cm-1“ sonst nach dem „-“
        t = t.replace("-", '</w:t><w:noBreakHyphen/><w:t xml:space="preserve">')
    return f'<w:r><w:rPr>{props}</w:rPr><w:t xml:space="preserve">{t}</w:t></w:r>'


def _seq_xml(kind, num, size=22, again=False):
    """Word-Feld SEQ (Abbildungs-/Tabellennummer), fett, mit fortlaufendem Vorgabewert; in einer SI mit eigenen
    SEQ-Feldern zählt Word beim Aktualisieren (F9) einfach weiter. again: dieselbe Nummer noch einmal (\\c)."""
    props = _FONT + f'<w:b/><w:bCs/><w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    same = "\\c " if again else ""
    # Feld aus einzelnen Läufen, jeder fett: „fldSimple“ verliert die Schrift, sobald Word die Nummer aktualisiert
    return "".join(f'<w:r><w:rPr>{props}</w:rPr>{x}</w:r>' for x in (
        '<w:fldChar w:fldCharType="begin"/>', f'<w:instrText xml:space="preserve"> SEQ {kind} {same}\\* ARABIC </w:instrText>',
        '<w:fldChar w:fldCharType="separate"/>', f'<w:t>{num}</w:t>', '<w:fldChar w:fldCharType="end"/>'))


# Seitenfüllung: Textfläche A4 (oben 2.5 cm, unten 2.0 cm) mit Reserve; Arial 11 pt, 1.5-zeilig ≈ 0.67 cm je Zeile,
# im Mittel ≈ 0.19 cm je Zeichen
PAGE_BODY_CM = 29.7 - 2.5 - 2.0 - 0.7
MIN_FIG_CM = 7.0           # kleiner nie: dann kommen die Abbildungen auf die nächste Seite
LINE_CM, CHAR_CM = 0.67, 0.19


def _text_cm(markup, prefix=0, extra=0.0):
    """Geschätzte Höhe eines Absatzes über die ganze Textbreite (HTML ohne Tags, prefix = „Figure S12: “)."""
    plain = re.sub(r"<[^>]+>", "", markup or "")
    per_line = max(20, int(TEXT_W / 567 / CHAR_CM))
    return math.ceil((len(plain) + prefix) / per_line) * LINE_CM + extra


HEADING_CM = 1.6            # Überschrift (Unter-)Kapitel inkl. Abstand davor/danach (in Word gemessen ~1.5 cm)


def _block_cm(t):
    """Höhe eines Textblocks vor Abbildungen; Überschriften mit ihrem Abstand."""
    if t[0] in ("subsection", "heading", "section"):
        return HEADING_CM
    return _text_cm(t[1] if len(t) > 1 and isinstance(t[1], str) else "", extra=0.35)


def is_fixed(b):
    """Bild, das schon für die Word-Seite angeordnet ist (Orbitalübersicht) und nicht mehr verkleinert wird: siebtes Feld."""
    return b[0] == "image" and len(b) > 6 and bool(b[6])


def figure_room_cm(cap):
    """Höhe, die ein Bild mit dieser Unterschrift allein auf einer Seite haben darf; eine Kapitelüberschrift darüber und eine
    Zeile mehr Unterschrift haben noch Platz."""
    return PAGE_BODY_CM - HEADING_CM - 0.63 - _text_cm(cap, prefix=12) - LINE_CM


CAPS = ("figcap", "figcont")         # Unterschrift und „(continued)“ eines geteilten Bilds
CAP_EST_CM = 0.21 + 0.42 + LINE_CM   # Unterschrift einer Abbildung, solange ihr Text noch nicht feststeht (eine Zeile)


def _fig_capacity(text_blocks, per_page):
    """Wie viele Abbildungen nach diesem Text noch auf dieselbe Seite kommen: so viele (höchstens per_page), wie mit
    mindestens MIN_FIG_CM Höhe je Bild samt Unterschrift Platz haben – also auch **eine** allein, wo zwei zu klein
    würden (vorher blieb unter einem langen Methodentext der Rest der Seite leer, Nutzerwunsch 2026-11-12)."""
    rest = PAGE_BODY_CM - sum(_block_cm(t) for t in text_blocks)
    return next((n for n in range(per_page, 0, -1) if (rest - n * CAP_EST_CM) / n >= MIN_FIG_CM), 0)


_PAGED = True


@contextlib.contextmanager
def unpaged():
    """Erzeuger, die ihre Abbildungen selbst auf Seiten setzen (NMR), liefern sie hier einzeln und in voller Größe; die
    Seiten macht das SI-Dokument (si/document.py)."""
    global _PAGED
    was, _PAGED = _PAGED, False
    try:
        yield
    finally:
        _PAGED = was


def two_per_page(blocks, per_page=2):
    """Abbildungen (image + figcap) seitenweise zu je per_page setzen; vorangehender Text (z. B. Aufbau-Absatz)
    beginnt eine neue Seite und zählt mit. Bilder werden – im Seitenverhältnis – so verkleinert, dass alles auf die
    Seite passt (16 × 11 cm mit zweizeiliger Unterschrift sind zu zweit sonst ≈ 1 cm zu hoch); keine Abbildung mit
    Unterschrift nimmt mehr als die halbe Seite ein. Text mit `after` (eigener Text im SI-Aufbau, `document.Mark`) bleibt unter
    seiner Abbildung, solange die Bilder dafür nicht zu klein werden. Schon angeordnete Bilder (`is_fixed`) behalten ihre Größe;
    ist eines mit Unterschrift höher als sein Anteil der Seite, steht es allein."""
    cap_cm = lambda c: 0.63 + (_text_cm(c[1], prefix=12) if c else 0.0)                      # noqa: E731
    fixed_cm = lambda figs: sum(i[3] for i, _c, _t in figs if is_fixed(i))                   # noqa: E731
    loose = lambda figs: sum(not is_fixed(i) for i, _c, _t in figs)                          # noqa: E731
    tail_cm = lambda figs: sum(_block_cm(x) for _i, _c, tail in figs for x in tail)           # noqa: E731
    if not _PAGED:
        return list(blocks)
    pages, cur = [], {"text": [], "figs": []}
    i = 0
    while i < len(blocks):
        b = blocks[i]
        if b[0] == "image":
            cap = blocks[i + 1] if i + 1 < len(blocks) and blocks[i + 1][0] in CAPS else None
            if is_fixed(b) and b[3] + cap_cm(cap) > PAGE_BODY_CM / per_page or cur.get("solo"):
                own = is_fixed(b) and b[3] + cap_cm(cap) > PAGE_BODY_CM / per_page
                if cur["figs"] or own and sum(_block_cm(x) for x in cur["text"]) + b[3] + cap_cm(cap) > PAGE_BODY_CM and cur["text"]:
                    pages.append(cur)
                    cur = {"text": [], "figs": []}
                if own:
                    cur["figs"].append([list(b), cap, []])
                    cur["solo"] = True
                    i += 2 if cap else 1
                    continue
            n = len(cur["figs"]) + 1
            full = tail_cm(cur["figs"]) and (PAGE_BODY_CM - sum(_block_cm(x) for x in cur["text"]) - tail_cm(cur["figs"])
                                             - n * CAP_EST_CM) / n < MIN_FIG_CM
            if full or len(cur["figs"]) >= (_fig_capacity(cur["text"], per_page) if cur["text"] else per_page):
                pages.append(cur)
                cur = {"text": [], "figs": []}
            cur["figs"].append([list(b), cap, []])
            i += 2 if cap else 1
            continue
        if b[0] == "pagebreak":
            i += 1
            continue
        if cur["figs"] and getattr(b[1] if len(b) > 1 else None, "after", False):
            n, used = len(cur["figs"]), sum(_block_cm(x) for x in cur["text"] + [b]) + tail_cm(cur["figs"])
            caps = sum(0.21 + 0.42 + (_text_cm(c[1], prefix=12) if c else 0.0) for _, c, _t in cur["figs"])
            rest = PAGE_BODY_CM - used - caps - fixed_cm(cur["figs"])
            if rest >= loose(cur["figs"]) * MIN_FIG_CM and rest >= 0:
                cur["figs"][-1][2].append(b)
                i += 1
                continue
        if cur["figs"]:                                  # Text nach Abbildungen: neue Seite
            pages.append(cur)
            cur = {"text": [], "figs": []}
        cur["text"].append(b)
        i += 1
    if cur["text"] or cur["figs"]:
        pages.append(cur)
    split = []
    for pg in pages:                                    # langer Text davor (Gesamt-SI: Auswertung je Verbindung):
        used = sum(_block_cm(t) for t in pg["text"])
        caps = sum(0.21 + 0.42 + (_text_cm(c[1], prefix=12) if c else 0.0) for _, c, _t in pg["figs"]) + tail_cm(pg["figs"])
        if pg["text"] and pg["figs"] and PAGE_BODY_CM - used - caps - fixed_cm(pg["figs"]) < loose(pg["figs"]) * MIN_FIG_CM:
            split += [{"text": pg["text"], "figs": []}, {"text": [], "figs": pg["figs"]}]   # Bilder auf neue Seite
        else:
            split.append(pg)
    pages = split
    out = []
    for k, pg in enumerate(pages):
        if k:
            out.append(("pagebreak",))
        used = sum(_block_cm(t) for t in pg["text"])
        caps = sum(0.21 + 0.42 + (_text_cm(c[1], prefix=12) if c else 0.0) for _, c, _t in pg["figs"]) + tail_cm(pg["figs"])
        if pg["figs"]:
            hmax = (PAGE_BODY_CM - used - caps) / per_page
            if pg["text"]:                               # neben Text: die Bilder teilen sich den Rest, jedes mit seiner
                n = len(pg["figs"])                      # Unterschrift höchstens eine halbe Seite
                hmax = min((PAGE_BODY_CM - used - caps) / n, PAGE_BODY_CM / per_page - caps / n)
            space, still = PAGE_BODY_CM - used - caps, fixed_cm(pg["figs"])
            if still:                                        # die anderen Bilder teilen sich, was daneben bleibt
                hmax = min(hmax, (space - still) / max(1, loose(pg["figs"])))
            for img, _, _t in pg["figs"]:
                if is_fixed(img):                            # nur eine sehr lange eigene Unterschrift lässt weniger Platz
                    if still > space > 0:
                        img[2], img[3] = img[2] * space / still, img[3] * space / still
                elif img[3] > hmax > 0:
                    f = hmax / img[3]
                    img[2], img[3] = img[2] * f, hmax
        out += pg["text"]
        for img, cap, tail in pg["figs"]:
            out.append(tuple(img))
            if cap:
                out.append(cap)
            out += tail
    return out


def _ppr(align="both", line=360, before=0, after=0, keep_next=False, tabs="", style="", page_before=False, ind=0):
    """Absatzeigenschaften in der Reihenfolge des OOXML-Schemas (Word ist da streng): pStyle, keepNext,
    pageBreakBefore, tabs, spacing, ind, jc."""
    x = f'<w:pStyle w:val="{style}"/>' if style else ""
    x += "<w:keepNext/>" if keep_next else ""
    x += "<w:pageBreakBefore/>" if page_before else ""
    x += f"<w:tabs>{tabs}</w:tabs>" if tabs else ""
    x += f'<w:spacing w:before="{before}" w:after="{after}" w:line="{line}" w:lineRule="auto"/>'
    x += f'<w:ind w:left="{ind}"/>' if ind else ""
    return f"<w:pPr>{x}<w:jc w:val=\"{align}\"/></w:pPr>"


_PBB_AT = re.compile(r"<w:pPr>((?:<w:pStyle [^>]*/>)?(?:<w:keepNext/>)?(?:<w:keepLines/>)?)")


def _page_break_before(xml):
    """„Seitenumbruch oberhalb“ an der richtigen Stelle in die erste Absatz-Eigenschaft setzen."""
    if "<w:pageBreakBefore/>" in xml[:300]:
        return xml
    if xml.startswith("<w:p>") and xml[5:12] == "<w:pPr>":
        return _PBB_AT.sub(lambda m: "<w:pPr>" + m.group(1) + "<w:pageBreakBefore/>", xml, count=1)
    if xml.startswith("<w:p>"):
        return "<w:p><w:pPr><w:pageBreakBefore/></w:pPr>" + xml[5:]
    return None


def _para(runs, size=22, **kw):
    return "<w:p>" + _ppr(**kw) + "".join(_run_xml(t, s, size) for t, s in runs) + "</w:p>"


def _label_para(kind, num, runs, again=False, **kw):
    """„Figure S1: …“ / „Table S1: …“ – Kürzel und Nummer fett, der Doppelpunkt nie (Robin 2026-11-27, Abbildungen und
    Tabellen gleich); Vorlagen mit Punkt (Zeitschriften) wie bisher. again: „Figure S1 (continued): …“."""
    tpl = TEMPLATES[_TEMPLATE]
    lab = _run_xml(labels()[0] if kind == "Figure" else labels()[1], {"b"})
    if _TEMPLATE == "group":                   # SI der Gruppe: Doppelpunkt nie fett
        colon = _run_xml(":", set())
    else:
        colon = _run_xml(tpl["colon"], {"b"}) if tpl["colon"] else ""
    return "<w:p>" + _ppr(**kw) + lab + _seq_xml(kind, num, again=again) + \
        (_run_xml(" (continued)", {"b"}) if again else "") + colon + _run_xml(" ", set()) + \
        "".join(_run_xml(t, s) for t, s in runs) + "</w:p>"


def _border(sides):
    b = "".join(f'<w:{s} w:val="single" w:sz="4" w:space="0" w:color="000000"/>' for s in sides)
    return f"<w:tcBorders>{b}</w:tcBorders>" if b else ""


def _head_runs(text):
    """Tabellenkopf: ganz fett (wie in der SI)."""
    return markup_runs(text, bold=True)


# Spaltenbreiten der SI-Tabellen (gemessen: 4.76 / 3.49 / 3.99 / 3.49 cm, weitere abwechselnd), twips
COL_PATTERN = (2700, 1980, 2265, 1980)


def fit_widths(header, rows):
    """Spaltenbreiten nach dem Inhalt (Vergleichstabelle: Köpfe wie „IR (C≡C) / cm⁻¹“ brachen in gleich breiten
    Spalten um): längster Text je Spalte ohne Markup-Zeichen, Kopf fett etwas breiter; nie breiter als der Satzspiegel."""
    def n(t):
        return len(re.sub(r"[*_^{}]", "", str(t or "")))
    w = [max([int(n(h) * 1.3)] + [n(r[j]) for r in rows if j < len(r)] + [5]) * 115 + 320 for j, h in enumerate(header)]
    tot = sum(w)
    return [int(x * TEXT_W / tot) for x in w] if tot > TEXT_W else w


def col_widths(n):
    w = list(COL_PATTERN[:n]) + [COL_PATTERN[2 + (i % 2)] for i in range(max(0, n - len(COL_PATTERN)))]
    tot = sum(w)
    return [int(x * TEXT_W / tot) for x in w] if tot > TEXT_W else w


def table_widths(header, rows):
    """Spaltenbreiten und Schriftgröße (halbe Punkte) einer Tabelle: jede Spalte so breit wie ihr längster Text; passt das nicht,
    werden die breitesten schmaler (nie unter ihr längstes Wort), erst danach die Schrift kleiner."""
    def n(t, f):
        return max((f(x) for x in re.sub("([→−–≥≤%MW])", r"\1.", re.sub(r"[*_^{}]", "", str(t or ""))).split("\n")), default=0)
    word = lambda x: max((len(w) for w in x.split()), default=0)                             # noqa: E731
    cols = range(len(header))
    long_, least = ([max([int(n(header[j], f) * 1.2) + 1] + [n(r[j], f) for r in rows if j < len(r)] + [4]) for j in cols]
                    for f in (len, word))
    for size in (20, 18, 16, 14):
        ideal, low = ([int(x * 5.6 * size) + 12 * size for x in w] for w in (long_, least))
        if sum(ideal) <= TEXT_W:
            return ideal, size
        if sum(low) <= TEXT_W:
            a, b = 0, max(ideal)
            while b - a > 1:                               # Obergrenze, bei der alle Spalten zusammen passen
                m = (a + b) // 2
                a, b = (m, b) if sum(max(lo, min(i, m)) for i, lo in zip(ideal, low)) <= TEXT_W else (a, m)
            return [max(lo, min(i, a)) for i, lo in zip(ideal, low)], size
    return [int(x * TEXT_W / sum(low)) for x in low], 14


FOLD_ROWS = 16              # ab so vielen Zeilen stehen schmale Tabellen in zwei oder drei Blöcken nebeneinander
HEAD_PAD, EDGE_PAD = 40, 60  # Luft (twips) um den Text im Kopf; mindestens über der ersten und unter der letzten Zeile
CRYSTAL_PAD = 60            # Zeilenabstand der Kristalldaten (twips)
KEEP_ROWS = 12              # bis zu so vielen Zeilen bleibt eine Tabelle auf einer Seite


def params_shape(header, rows, opts=()):
    """Tabelle „params“ -> (Kopf, Zeilen, Breiten, Schriftgröße, Zeilenabstand, leere Trennspalten)."""
    plain = not set(opts) - {"fit"}
    w, size = table_widths(header, rows)
    if not dict(opts).get("fit") and len(rows) <= KEEP_ROWS:      # wenige Zeilen: Breiten der Gruppe, solange alles hineinpasst
        w0 = col_widths(len(header))
        w = w0 if all(a >= b for a, b in zip(w0, w)) else w
    k = min(3, (TEXT_W + 300) // (sum(w) + 300), -(-len(rows) // 8)) if plain and len(rows) >= FOLD_ROWS else 1
    if k < 2:
        return header, rows, w, size, 120 if len(rows) <= KEEP_ROWS else 80, ()
    m, n = -(-len(rows) // k), len(header)
    out = []
    for i in range(m):
        r = []
        for j in range(k):
            r += ([""] if j else []) + list(rows[j * m + i] if j * m + i < len(rows) else [""] * n)
        out.append(r)
    head, wide, gaps = [], [], []
    for j in range(k):
        if j:
            gaps.append(len(head))
            head, wide = head + [""], wide + [300]
        head, wide = head + list(header), wide + list(w)
    return head, out, wide, size, 80, tuple(gaps)


def table_cm(b, cols=1):
    """Geschätzte Höhe einer Tabelle (cm), wie `write_docx` sie setzt."""
    def h(rows, w, size, after):
        tot = 0.0
        for r in rows:
            n = max((sum(max(1, math.ceil(len(re.sub(r"[*_^{}]", "", x)) * 5.0 * size / max(1, wj - 120))) for x in str(c or "").split("\n"))
                     for c, wj in zip(r, w)), default=1)
            tot += n * 0.0203 * size + after / 567
        return tot
    header, rows = b[1], b[2]
    if b[0] == "params":
        head, rows, w, size, after, _g = params_shape(header, rows, dict(b[3]) if len(b) > 3 else {})
        return h([head], w, size, 2 * HEAD_PAD) + h(rows, w, size, after) + 0.2
    if b[0] == "crystal":
        w, size = table_widths(header, rows)
        return h([header], w, size, 2 * HEAD_PAD) + h(rows, w, size, CRYSTAL_PAD) + 0.2
    size = (14 if b[0] == "coords" else 16) if cols > 1 else 18
    return (len(rows) + 1) * 0.0203 * size + 0.65


def _spacer(pt=6):
    """Abstand ohne Leerzeile (trennt zugleich zwei Tabellen)."""
    return f'<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="{int(pt * 20)}" w:lineRule="exact"/></w:pPr></w:p>'


def _table(header, rows, widths, row_after=0, line=240, bold_rows=(), span_equal=(), width=None, size=20,
           bold_cols=(), top=None, gaps=()):
    """Dreilinien-Tabelle, alles zentriert. widths: Spaltenbreiten (twips). span_equal: Zeilenindizes, deren gleiche
    Werte über alle Spalten zusammengefasst werden (z. B. Refinement method). bold_rows: Zeilen mit fetten Werten.
    bold_cols: Spalten mit fetten Werten (Namen der Verbindungen). top: Gruppenkopf über dem Kopf [(Markup, Spalten)]
    (Linie darüber, kurze Linie unter beschrifteten Gruppen). gaps: leere Spalten zwischen Blöcken nebeneinander.
    Bis `KEEP_ROWS` Zeilen bleibt sie auf einer Seite, sonst wenigstens der Kopf mit drei Zeilen und die letzten drei."""
    tw = width or sum(widths)
    grid = "".join(f'<w:gridCol w:w="{w}"/>' for w in widths)
    x = (f'<w:tbl><w:tblPr><w:tblW w:w="{tw}" w:type="dxa"/><w:jc w:val="center"/>'
         '<w:tblLayout w:type="fixed"/>'
         '<w:tblCellMar><w:left w:w="60" w:type="dxa"/><w:right w:w="60" w:type="dxa"/></w:tblCellMar></w:tblPr>'
         f'<w:tblGrid>{grid}</w:tblGrid>')

    def cell(runs, w, sides, span=1, head=False, keep=False, first=False, last=False):
        tcpr = f'<w:tcW w:w="{w}" w:type="dxa"/>' + (f'<w:gridSpan w:val="{span}"/>' if span > 1 else "") + \
            _border(sides) + '<w:vAlign w:val="center"/>'
        pad = row_after // 2
        sp = dict(line=240, before=HEAD_PAD, after=HEAD_PAD) if head else \
            dict(line=line, before=max(pad, EDGE_PAD if first else 0), after=max(pad, EDGE_PAD if last else 0))
        return f"<w:tc><w:tcPr>{tcpr}</w:tcPr>" + _para(runs, size=size, align="center", keep_next=head or keep, **sp) + "</w:tc>"
    if top:
        x += '<w:tr><w:trPr><w:tblHeader/></w:trPr>'
        j = 0
        for t, span in top:
            x += cell(_head_runs(t), sum(widths[j:j + span]), ("top", "bottom") if t else ("top",), span=span, head=True)
            j += span
        x += "</w:tr>"
    x += '<w:tr><w:trPr><w:tblHeader/></w:trPr>' + "".join(
        cell(_head_runs(h), widths[j], () if j in gaps else ("bottom",) if top else ("top", "bottom"), head=True)
        for j, h in enumerate(header)) + "</w:tr>"
    if not row_after:                                       # enge Zeilen (Koordinaten): Luft unter dem Kopf auf jeder Seite, als Teil des Kopfs
        x += (f'<w:tr><w:trPr><w:trHeight w:val="{EDGE_PAD}" w:hRule="exact"/><w:tblHeader/></w:trPr><w:tc><w:tcPr><w:tcW w:w="{tw}" w:type="dxa"/>'
              + (f'<w:gridSpan w:val="{len(widths)}"/>' if len(widths) > 1 else "") + f"</w:tcPr>{_spacer(1)}</w:tc></w:tr>")
    n = len(rows)
    for i, r in enumerate(rows):
        sides = ("bottom",) if i == n - 1 else ()
        x += "<w:tr><w:trPr><w:cantSplit/></w:trPr>"
        vals = r[1:]
        keep = i < n - 1 and (n <= KEEP_ROWS or i < 2 or i >= n - 3)
        edge = dict(keep=keep, first=i == 0 and bool(row_after), last=i == n - 1)
        if i in span_equal and len(vals) > 1 and len(set(vals)) == 1:
            x += cell(markup_runs(r[0]), widths[0], sides, **edge) + cell(markup_runs(vals[0]), sum(widths[1:]), sides, span=len(vals), **edge)
        else:
            x += "".join(cell(markup_runs(c or "", bold=(j > 0 and i in bold_rows) or j in bold_cols), widths[j],
                              () if j in gaps else sides, **edge)
                         for j, c in enumerate(r))
        x += "</w:tr>"
    return x + "</w:tbl>"


def _media_ext(p):
    """Endung eines Bildes in word/media: EMF bleibt EMF (Vektor, z. B. NMR aus Mnova), sonst PNG."""
    return ".emf" if Path(p).suffix.lower() == ".emf" else ".png"


def _plain(markup):
    """Text ohne Auszeichnung für Alternativtexte und Dokumenteigenschaften (Hoch- und Tiefstellung als Zeichenfolge)."""
    return re.sub(r"\s+", " ", unmark(_html.unescape(re.sub(r"<[^>]*>", "", str(markup or ""))))).strip()


def alt_text(blocks, i):
    """Alternativtext des Bilds an Stelle i: seine Unterschrift, beim Schema die Synthese, sonst die nächste Überschrift darüber."""
    nxt = blocks[i + 1] if i + 1 < len(blocks) else ("",)
    if nxt[0] in CAPS:
        return _plain(nxt[1])
    for b in reversed(blocks[:i]):
        if b[0] == "synthesis":
            return f"Reaction scheme: synthesis of {_plain(b[1])}" if b is blocks[i - 1] else ""
        if b[0] in ("heading", "subsection", "section"):
            return _plain(b[1])
    return ""


def _image_xml(rid, n, w_cm, h_cm, svg_rid=None, page_break=False, alt=""):
    cx, cy = int(w_cm * 360000), int(h_cm * 360000)
    # „Seitenumbruch oberhalb“ statt eigenem Absatz (der sonst überläuft); Reihenfolge nach Schema in _ppr
    ppr = _ppr(align="center", line=240, after=120, keep_next=True, page_before=page_break)
    return ('<w:p>' + ppr +
            '<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
            f'<wp:extent cx="{cx}" cy="{cy}"/><wp:docPr id="{n}" name="Picture {n}"{_alt("descr", alt)}/>'
            '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
            f'<pic:nvPicPr><pic:cNvPr id="{n}" name="image{n}.png"/><pic:cNvPicPr/></pic:nvPicPr>'
            f'<pic:blipFill><a:blip r:embed="{rid}">' +
            ('<a:extLst><a:ext uri="{96DAC541-7B7A-43D3-8B79-37D633B846F1}"><asvg:svgBlip '
             'xmlns:asvg="http://schemas.microsoft.com/office/drawing/2016/SVG/main" '
             f'r:embed="{svg_rid}"/></a:ext></a:extLst>' if svg_rid else "") +
            '</a:blip><a:stretch><a:fillRect/></a:stretch></pic:blipFill>'
            f'<pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic>'
            '</wp:inline></w:drawing></w:r></w:p>')


_SHAPETYPE = ('<v:shapetype id="_x0000_t75" coordsize="21600,21600" o:spt="75" o:preferrelative="t" '
              'path="m@4@5l@4@11@9@11@9@5xe" filled="f" stroked="f"><v:stroke joinstyle="miter"/><v:formulas>'
              '<v:f eqn="if lineDrawn pixelLineWidth 0"/><v:f eqn="sum @0 1 0"/><v:f eqn="sum 0 0 @1"/>'
              '<v:f eqn="prod @2 1 2"/><v:f eqn="prod @3 21600 pixelWidth"/><v:f eqn="prod @3 21600 pixelHeight"/>'
              '<v:f eqn="sum @0 0 1"/><v:f eqn="prod @6 1 2"/><v:f eqn="prod @7 21600 pixelWidth"/>'
              '<v:f eqn="sum @8 21600 0"/><v:f eqn="prod @7 21600 pixelHeight"/><v:f eqn="sum @10 21600 0"/>'
              '</v:formulas><v:path o:extrusionok="f" gradientshapeok="t" o:connecttype="rect"/>'
              '<o:lock v:ext="edit" aspectratio="t"/></v:shapetype>')


def _alt(name, text):
    return f' {name}="{_html.escape(text)}"' if text else ""


def _ole_xml(n, w_cm, h_cm, first=False, page_break=False, alt=""):
    """ChemDraw-OLE-Objekt; Doppelklick-Bearbeitung wird von ChemDraw nur unter Windows unterstützt."""
    from elucida.formats import ole as OLE
    wpt, hpt = w_cm / 2.54 * 72, h_cm / 2.54 * 72
    ppr = _ppr(align="center", line=240, after=120, keep_next=True, page_before=page_break)
    return (f'<w:p>{ppr}<w:r><w:object w:dxaOrig="{int(wpt * 20)}" w:dyaOrig="{int(hpt * 20)}">'
            + (_SHAPETYPE if first else "") +
            f'<v:shape id="_x0000_iOle{n}" type="#_x0000_t75" style="width:{wpt:.2f}pt;height:{hpt:.2f}pt"{_alt("alt", alt)} o:ole="">'
            f'<v:imagedata r:id="rIdOlePrev{n}" o:title=""/></v:shape>'
            f'<o:OLEObject Type="Embed" ProgID="{OLE.CHEMDRAW_PROGID}" ShapeID="_x0000_iOle{n}" '
            f'DrawAspect="Content" ObjectID="_18{54180700 + n:08d}" r:id="rIdOle{n}"/></w:object></w:r></w:p>')


def toc_entries(blocks):
    """Kapitel („section“) mit geschätzter Seite fürs Inhaltsverzeichnis: Seiten wie in write_docx gezählt
    (Titelblatt, Verzeichnis, jedes Kapitel neue Seite, Seitenumbrüche, Text-/Bildhöhen grob). Word aktualisiert die
    Zahlen beim Öffnen, OnlyOffice über „Inhaltsverzeichnis aktualisieren“."""
    page, used, cols, out = 0, 0.0, 1, []
    body = 29.7 - 2.5 - 2.0 + 0.8                      # Textfläche + Toleranz (Zeilenhöhen grob geschätzt)

    def add(h):
        nonlocal page, used
        h /= cols
        if used + h > body:
            page += 1 + int((used + h - body) // body)
            used = (used + h - body) % body
        else:
            used += h
    brk = False
    for b in blocks:
        k = b[0]
        if k in ("title", "toc", "section") or (brk and k != "pagebreak" and k != "subsection"):   # Umbruch wirkt auf den nächsten Block
            page, used, brk = page + 1, 0.0, False
        if k == "section":
            out.append((b[1], page, 1))
            add(1.2)
        elif k == "subsection":                         # Unterkapitel (Gruppe), steht auf der Seite des Folgenden
            if brk:
                page, used, brk = page + 1, 0.0, False
            out.append((b[1], page, 2))
            add(HEADING_CM)
        elif k == "columns":
            cols = b[1]
        elif k == "pagebreak":
            brk = True
        elif k == "image":                               # wie two_per_page: Bild + Abstand, Unterschrift
            add(b[3] + 0.21 + 0.42)
        elif k in CAPS:
            add(_text_cm(b[1], prefix=12))
        elif k in ("char", "text"):
            add(_text_cm(b[1] if isinstance(b[1], str) else "", extra=0.35))
        elif k in ("crystal", "params", "coords", "energies"):   # Zellen brechen um: Zeilen je Tabellenzeile zählen
            w_cell = 30 if k == "crystal" else 40
            lines = sum(max(1 + str(c).count("\n") + len(str(c)) // w_cell for c in row) for row in b[2])
            add(0.5 * (lines + 1) + 0.6 * cols)
        elif k == "mono":
            add(0.42 * len(b[1]))
        elif k in ("synthesis", "heading", "tabcap", "fields", "gap", "note"):
            add(0.9)
        elif k == "ole":
            add(b[4] + 0.6)
    return out


def _sect(columns):
    """Abschnittseigenschaften (A4, Ränder wie in der SI), fortlaufend, mit Spaltenzahl."""
    foot = '<w:footerReference w:type="default" r:id="rIdFooter1"/>' if _PAGE_NUMBERS else ""   # Schema: zuerst
    return ('<w:sectPr>' + foot + '<w:type w:val="continuous"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1417" '
            'w:right="1417" w:bottom="1134" w:left="1417" w:header="708" w:footer="708" w:gutter="0"/>' +
            (f'<w:cols w:num="{columns}" w:space="{COL_GAP}"/>' if columns > 1 else "") + '</w:sectPr>')


_REF_KINDS = ("char", "text", "figcap", "tabcap", "note")     # Blöcke mit Fließtext (Verweise auf Abbildungen)


def write_docx(path, blocks, columns=1):
    """Blöcke:
    ("synthesis", Name)                   „Synthesis of <b>Name</b>“
    ("char", HTML)                        Charakterisierungsabsatz (Abstand davor wie in der SI)
    ("image", PNG, Breite cm, Höhe cm[, SVG[, CDX[, fest]]])  Abbildung zentriert; optional bearbeitbare Begleitdateien
    ("figcap", HTML)                      „Figure Sn: …“
    ("figcont", HTML)                     „Figure Sn (continued): …“ unter dem nächsten Teil derselben Abbildung
    ("tabcap", Markup, Name)              „Table Sn: <Markup> <b>Name</b>.“
    ("crystal", Kopf, Zeilen)             Kristalldaten (erste Spalte breiter, Referenz fett, Methode zusammengefasst)
    ("params", Kopf, Zeilen[, Optionen])  Ausgewählte Bindungen/Winkel; Optionen dict(bold_cols, top, fit) (Vergleich)
    ("note", Markup)                      Fußnote unter einer Tabelle
    ("heading", Text)                     fette Überschrift (DFT: Name der Rechnung)
    ("text", HTML)                        linksbündiger Absatz, einzeilig (DFT-Angaben)
    ("coords", Kopf, Zeilen)              kompakte Tabelle (Konvergenz)
    ("fields", [HTML, …])                 eine Zeile, Felder auf Tabstopps verteilt (Charge / Multiplicity / Point group)
    ("mono", [Zeilen])                    Festbreitenschrift, Größe so, dass die längste Zeile in die Spalte passt
    ("energies", Köpfe, Zeilen)           Energietabelle über die Spaltenbreite
    ("columns", n)                        ab hier n Spalten (fortlaufender Abschnittswechsel, z. B. DFT zweispaltig)
    ("pagebreak",)                        Seitenumbruch (NMR: zwei Spektren je Seite)
    ("ole", CDX, Vorschau, Breite cm, Höhe cm[, PNG[, SVG]])  bearbeitbares ChemDraw-Objekt (CDX), Vorschau EMF (Vektor) oder PNG;
                                          PNG, SVG: Bild für die PDF-Datei
    ("gap",)                              Leerzeile
    ("title", Titel, Autoren, Adresse)    Titelseite der Gesamt-SI („Supplementary Materials for“)
    ("toc"[, Einträge])                   „Table of Contents“ + Verzeichnis (Word aktualisiert die Seiten beim Öffnen); Einträge
                                          [(Titel, Seite, Ebene)] aus `si/flow.py`, sonst grob geschätzt
    ("part", Text)                        Kapitel der SI einer Verbindung („2. NMR Spectra“, Überschrift 1, neue Seite)
    ("grid", n) … ("next",) … ("endgrid",)  n Zellen nebeneinander, dazwischen beliebige Blöcke (Rechnungen, `flow.uncolumn`)
    ("section", Text)                     Kapitel („1. Materials and Methods“, Überschrift 1, neue Seite)
    ("subsection", Text)                  Unterkapitel („2.1 Precursor“, Überschrift 2; Gruppen im Projekt)
    columns = Spalten am Anfang (2: ganzes Dokument zweispaltig wie die DFT-SI der Gruppe)"""
    body, media, svgs, oles, editable = [], [], [], [], []
    sizes = []                                   # gedruckte Breite je Bild (cm)
    if _NAMING:                                  # Verweise im Text wie die Unterschriften (Projekteinstellung)
        blocks = [(b[0],) + tuple(rename_refs(x) for x in b[1:]) if b[0] in _REF_KINDS else b for b in blocks]
    n_fig = n_tab = 0
    def col_width(n):
        return TEXT_W if n == 1 else (TEXT_W - COL_GAP * (n - 1)) // n
    col_w = col_width(columns)
    pending_break = False
    toc_used = False
    n_sec = 0
    # Überschriften für Navigation und Bildschirmleser; Aussehen bleibt (Abstände und Fett stehen am Absatz). In der Gesamt-SI
    # Ebene 3: ihr Inhaltsverzeichnis nimmt nur 1 und 2 auf
    alone = not any(b[0] in ("section", "toc", "part") for b in blocks)
    parts = any(b[0] == "part" for b in blocks)
    head = "Heading1" if alone else "Heading3"
    outer, cell_at = None, 0                     # Gitter: Spalten davor, Anfang der Zelle in `body`

    def end_cell():
        if len(body) == cell_at or not body[-1].endswith("</w:p>"):       # eine Zelle endet immer mit einem Absatz
            body.append(_spacer(2))
        body.append("</w:tc>")

    def marked(xml):
        """Überschrift mit Sprungmarke für das Verzeichnis."""
        nonlocal n_sec
        n_sec += 1
        return xml.replace("</w:pPr>", f'</w:pPr><w:bookmarkStart w:id="{n_sec}" w:name="_Toc{n_sec}"/>'
                                       f'<w:bookmarkEnd w:id="{n_sec}"/>', 1)
    for i_b, b in enumerate(blocks):
        k = b[0]
        force_break = pending_break and k != "image"   # kein Bild danach: Umbruch am nächsten Absatz
        if force_break:
            pending_break = False
        n_before = len(body)
        if k in ("grid", "next"):                # Zellen ohne Rahmen nebeneinander (`flow._grid`)
            if k == "grid":
                outer, columns = columns, b[1]
                w_ = TEXT_W // columns
                col_w = w_ - 160
                body.append('<w:tbl><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:jc w:val="center"/><w:tblLayout w:type="fixed"/>'
                            '<w:tblCellMar><w:left w:w="80" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tblCellMar></w:tblPr>'
                            '<w:tblGrid>%s</w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr>' %
                            (w_ * columns, f'<w:gridCol w:w="{w_}"/>' * columns))
            else:
                end_cell()
            body.append(f'<w:tc><w:tcPr><w:tcW w:w="{TEXT_W // columns}" w:type="dxa"/></w:tcPr>')
            cell_at = len(body)
        elif k == "endgrid":
            end_cell()
            body.append("</w:tr></w:tbl>" + _spacer(6))
            columns, outer = outer, None
            col_w = col_width(columns)
        elif k == "columns":
            if b[1] != columns:                  # Abschnitt mit der bisherigen Spaltenzahl beenden
                body.append('<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="20" w:lineRule="exact"/>'
                            f"{_sect(columns)}</w:pPr></w:p>")
                columns = b[1]
                col_w = col_width(columns)
        elif k == "synthesis":
            x_ = _para([("Synthesis of ", set()), (b[1], {"b"})], keep_next=True, style=head)
            body.append(marked(x_) if parts else x_)
        elif k == "char":
            body.append(_para(html_runs(nbsp(b[1])), before=200))
        elif k == "image":
            media.append(Path(b[1]))
            sizes.append(min(b[2], col_w / 567.0))
            if len(b) > 5 and b[5]:
                source = Path(b[5])
                formats = {'cdx': source.read_bytes()}
                if source.with_suffix('.cdxml').is_file():
                    formats['cdxml'] = source.with_suffix('.cdxml').read_bytes()
                editable.append(formats)
            svg_rid = None
            if len(b) > 4 and b[4] and Path(b[4]).exists():
                svgs.append((len(media), Path(b[4])))
                svg_rid = f"rIdSvg{len(media)}"
            w_cm = min(b[2], col_w / 567.0)
            body.append(_image_xml(f"rIdImg{len(media)}", len(media), w_cm, b[3] * w_cm / b[2], svg_rid,
                                   page_break=pending_break, alt=alt_text(blocks, i_b)))
            pending_break = False
        elif k == "figcap":
            n_fig += 1
            body.append(_label_para("Figure", n_fig, html_runs(nbsp(b[1])), after=240))
        elif k == "figcont":
            body.append(_label_para("Figure", max(1, n_fig), html_runs(nbsp(b[1])), again=True, after=240))
        elif k == "tabcap":
            n_tab += 1
            name = [(" ", set()), (b[2] + ".", {"b"})] if b[2] else [(".", set())]   # ohne Namen: nur der Punkt
            body.append(_label_para("Table", n_tab, markup_runs(b[1]) + name,
                                    before=240, after=120, keep_next=True))
        elif k == "crystal":
            header, rows = b[1], b[2]
            widths, size = table_widths(header, rows)
            ref_row = [i for i, r in enumerate(rows) if r[0] == "Internal reference"]
            meth = [i for i, r in enumerate(rows) if r[0] == "Refinement method"]
            body.append(_table(header, rows, widths, row_after=CRYSTAL_PAD, bold_rows=ref_row, span_equal=meth, size=size))
        elif k == "params":
            header, rows = b[1], b[2]                      # optional b[3]: dict(bold_cols, top) (Vergleichstabelle)
            opts = dict(b[3]) if len(b) > 3 else {}        # fit: Breiten nach Inhalt statt des festen Musters
            header, rows, w, size, after, gaps = params_shape(header, rows, opts)
            opts.pop("fit", None)
            body.append(_table(header, rows, w, row_after=after, size=size, gaps=gaps, **opts))
        elif k == "note":
            body.append(_para(markup_runs(b[1]), size=18, line=240, before=40, after=120))
        elif k == "heading":
            body.append(_para([(b[1], {"b"})], align="left", before=240, after=120, keep_next=True, style=head))
        elif k == "part":
            body.append(marked(_para([(b[1], {"b"})], size=24, align="left", after=160, keep_next=True, page_before=len(body) > 0,
                                     style="Heading1")))
        elif k == "text":
            body.append(_para(html_runs(nbsp(b[1])), line=240 if columns > 1 else 276, after=60,
                              align="left" if outer is not None else "both",      # schmale Zelle: Blocksatz risse Löcher
                              size=18 if columns > 1 else 22))
        elif k == "coords":
            header, rows = b[1], b[2]
            n = len(header)
            w = [int(col_w * 0.27)] + [int(col_w * 0.6 / (n - 2))] * (n - 2) + [int(col_w * 0.13)] if n > 2 else \
                [col_w // n] * n
            body.append(_table(header, rows, w, line=240, size=14 if columns > 1 else 18))
            body.append(_spacer())
        elif k == "fields":
            n = max(1, len(b[1]))
            tabs = "".join(f'<w:tab w:val="left" w:pos="{int(col_w * i / n)}"/>' for i in range(1, n))
            runs = []
            for i, h in enumerate(b[1]):
                if i:
                    runs.append(("\t", set()))
                runs += html_runs(h)
            body.append(_para(runs, align="left", line=240, before=60, after=60, tabs=tabs, size=18))
        elif k == "mono":
            lines = b[1] or [""]
            longest = max(len(ln) for ln in lines)
            # Courier: Zeichenbreite 0.6 × Schriftgröße; halbe Punkte, höchstens 8 pt
            size = max(10, min(16, int(2 * col_w / 20 / (0.6 * max(1, longest)))))
            for ln in lines:
                body.append(_para([(ln, {"mono"})], size=size, align="left", line=240))
        elif k == "energies":
            header, rows = b[1], b[2]
            n = len(header)
            body.append(_table(header, rows, [col_w // n] * n, line=240, size=16 if columns > 1 else 18))
            body.append(_spacer())
        elif k == "ole":
            from elucida.formats import ole as OLE
            source = Path(b[1])
            cdx = source.read_bytes()
            formats = {"cdx": cdx}
            cdxml = source.with_suffix(".cdxml")
            if cdxml.is_file():
                formats["cdxml"] = cdxml.read_bytes()
            editable.append(formats)
            oles.append((OLE.write_cfb(OLE.chemdraw_streams(cdx)), Path(b[2])))
            body.append(_ole_xml(len(oles), b[3], b[4], first=len(oles) == 1, page_break=pending_break,
                                 alt=alt_text(blocks, i_b)))
            pending_break = False
        elif k == "pagebreak":
            pending_break = True                 # am nächsten Bild als „Seitenumbruch oberhalb“
        elif k == "gap":
            body.append(_spacer(8))
        elif k == "title":                       # Titelblatt wie die SI der Gruppe (gemessen: 18 pt, Rest 11 pt)
            body.append(_para([(TEMPLATES[_TEMPLATE]["header"], set())], size=36, align="center", before=1200,
                              after=720))
            body.append(_para(html_runs("<b>" + nbsp(b[1]) + "</b>"), align="center", after=600))
            if len(b) > 2 and b[2]:
                body.append(_para(html_runs(nbsp(b[2])), align="center", after=600))
            for ln in (b[3] if len(b) > 3 and b[3] else "").splitlines():
                body.append(_para(html_runs(nbsp(ln)), align="center"))
        elif k == "toc":                         # Einträge schon eingetragen (OnlyOffice/Vorschau aktualisieren
            toc_used = True                      # Felder nicht selbst), Seiten geschätzt; Word setzt sie beim Öffnen
            body.append(_para([("Table of Contents", {"b"})], size=24, align="left", after=240, page_before=True))
            entries = b[1] if len(b) > 1 else toc_entries(blocks)
            # Seiten mit „S“: das Verzeichnisfeld von Word schriebe die Zahlen ohne den Buchstaben neu; dort aktualisiert Word
            # nur die Seitenzahl je Eintrag
            fld_b = fld_e = "" if TEMPLATES[_TEMPLATE]["page"] and entries else None
            fld_b = fld_b if fld_b is not None else ('<w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r><w:r><w:instrText '
                     'xml:space="preserve"> TOC \\o "1-2" \\h \\z \\u </w:instrText></w:r>'
                     '<w:r><w:fldChar w:fldCharType="separate"/></w:r>')
            fld_e = fld_e if fld_e is not None else '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
            if not entries:
                body.append("<w:p>" + fld_b + fld_e + "</w:p>")
            for j, (title, page, lvl) in enumerate(entries):
                num = str(page)
                body.append(f'<w:p><w:pPr><w:pStyle w:val="TOC{lvl}"/><w:tabs><w:tab w:val="right" w:leader="dot" '
                            f'w:pos="{TEXT_W}"/></w:tabs><w:spacing w:after="{40 if parts else 60}" w:line="{276 if parts else 360}" w:lineRule="auto"/>'
                            '</w:pPr>' + (fld_b if j == 0 else "") +
                            f'<w:hyperlink w:anchor="_Toc{j + 1}" w:history="1">' + _run_xml(title, set()) +
                            _run_xml("\t" + TEMPLATES[_TEMPLATE]["page"], set()) +
                            '<w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> '
                            f'PAGEREF _Toc{j + 1} \\h </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/>'
                            '</w:r>' + _run_xml(num, set()) + '<w:r><w:fldChar w:fldCharType="end"/></w:r>'
                            '</w:hyperlink>' + (fld_e if j == len(entries) - 1 else "") + '</w:p>')
        elif k == "subsection":                      # Unterkapitel (Gruppe im Projekt), Überschrift 2
            n_sec += 1
            body.append(_para([(b[1], {"b"})], align="left", style="Heading2", before=240, after=200,
                              keep_next=True, ind=0 if parts else 357).replace(
                "</w:pPr>", f'</w:pPr><w:bookmarkStart w:id="{n_sec}" w:name="_Toc{n_sec}"/>'
                            f'<w:bookmarkEnd w:id="{n_sec}"/>', 1))
        elif k == "section":
            n_sec += 1
            body.append(_para([(b[1], {"b"})], align="left", style="Heading1", page_before=True, after=240,
                              keep_next=True, ind=357).replace(
                "</w:pPr>", f'</w:pPr><w:bookmarkStart w:id="{n_sec}" w:name="_Toc{n_sec}"/>'
                            f'<w:bookmarkEnd w:id="{n_sec}"/>', 1))
        if force_break and len(body) > n_before:   # „Seitenumbruch oberhalb“ statt leerem Absatz (der rutschte bei
            new = _page_break_before(body[n_before])   # voller Seite selbst auf die nächste -> leere Seite)
            if new is not None:
                body[n_before] = new
            else:                                # Tabelle o. Ä.: wie bisher eigener Umbruch-Absatz
                body.insert(n_before, '<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
    ns = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
          'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
          'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
          'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office"')
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           f'<w:document {ns}><w:body>' + "".join(body) + _sect(columns) + '</w:body></w:document>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults>'
              f'<w:rPrDefault><w:rPr>{_FONT}<w:sz w:val="22"/><w:szCs w:val="22"/><w:lang w:val="en-GB"/></w:rPr>'
              '</w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="0" w:line="360" w:lineRule="auto"/></w:pPr>'
              '</w:pPrDefault></w:docDefaults>'
              # Kapitel der Gesamt-SI: wie Fließtext fett, Gliederungsebene 1 (Inhaltsverzeichnis)
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/>'
              '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:outlineLvl w:val="0"/></w:pPr>' +
              ('' if alone else '<w:rPr><w:b/></w:rPr>') + '</w:style>'     # allein: „Synthesis of X“ ist nur halb fett
              '<w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/><w:basedOn w:val="Normal"/>'
              '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:outlineLvl w:val="1"/></w:pPr>'
              '<w:rPr><w:b/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/><w:basedOn w:val="Normal"/>'
              '<w:next w:val="Normal"/><w:qFormat/><w:pPr><w:keepNext/><w:outlineLvl w:val="2"/></w:pPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="TOC1"><w:name w:val="toc 1"/><w:basedOn w:val="Normal"/>'
              '<w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9061"/></w:tabs></w:pPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="TOC2"><w:name w:val="toc 2"/><w:basedOn w:val="Normal"/>'
              '<w:pPr><w:tabs><w:tab w:val="right" w:leader="dot" w:pos="9061"/></w:tabs><w:ind w:left="357"/></w:pPr>'
              '</w:style>'
              '</w:styles>')
    ctypes = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/>'
              '<Default Extension="jpg" ContentType="image/jpeg"/>'
              '<Default Extension="svg" ContentType="image/svg+xml"/><Default Extension="emf" ContentType="image/x-emf"/>'
              '<Default Extension="bin" ContentType="application/vnd.openxmlformats-officedocument.oleObject"/>'
              '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
              'wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/'
              'vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/><Override PartName="/word/settings.xml" '
              'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"/>' +
              ('<Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.'
               'wordprocessingml.footer+xml"/>' if _PAGE_NUMBERS else '') +
              '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.'
              'core-properties+xml"/></Types>')
    # Dokumenttitel: Titel des Artikels, sonst der Dateiname; nie Programm, Person oder Datum
    title = next((_plain(b[1]) for b in blocks if b[0] == "title"), "") or Path(path).stem.replace("_", " ")
    props = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
             f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>{_html.escape(title)}</dc:title>'
             '<dc:language>en-GB</dc:language></cp:coreProperties>')
    # Word 2013+ (sonst öffnet Word das Dokument im Kompatibilitätsmodus)
    settings = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
                'xmlns:w14="http://schemas.microsoft.com/office/word/2010/wordml" mc:Ignorable="w14">' +
                ('<w:updateFields w:val="true"/>' if toc_used else '') +       # Schema: updateFields vor compat
                '<w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/'
                'word" w:val="15"/></w:compat><w:doNotAutoCompressPictures/>'        # Word rechnet die Bilder beim Speichern nicht herunter
                '<w14:defaultImageDpi w14:val="32767"/></w:settings>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
            'officeDocument" Target="word/document.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/'
            'package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/></Relationships>')
    # Bilder klein packen, bevor die Verweise entstehen (Endung und ob das Vektorbild bleibt)
    from elucida.si import pack as PACK
    vec = dict(svgs)

    def pack(job):
        i, m, w_ = job
        sv = vec[i].read_bytes() if i in vec else None
        return (m.read_bytes(), ".emf", sv) if _media_ext(m) == ".emf" else PACK.picture(m.read_bytes(), sv, w_)
    with ThreadPoolExecutor(min(6, os.cpu_count() or 2)) as pool:        # fehlt ein Bild: Fehler, bevor die alte Datei weg ist
        packed = []
        for got in pool.map(pack, [(i, m, w_) for i, (m, w_) in enumerate(zip(media, sizes), 1)]):
            packed.append(got)
            progress.tick()
    for i, (_d, _e, sv) in enumerate(packed, 1):
        if i in vec and sv is None:
            doc = re.sub(r'<a:extLst><a:ext uri="\{96DAC541[^>]*><asvg:svgBlip [^>]*r:embed="rIdSvg%d"/></a:ext></a:extLst>' % i, "", doc)
    drels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
             '<Relationship Id="rIdStyles" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
             'styles" Target="styles.xml"/><Relationship Id="rIdSettings" Type="http://schemas.openxmlformats.org/'
             'officeDocument/2006/relationships/settings" Target="settings.xml"/>' +
             ('<Relationship Id="rIdFooter1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
              'relationships/footer" Target="footer1.xml"/>' if _PAGE_NUMBERS else '') +
             "".join(f'<Relationship Id="rIdImg{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                     f'relationships/image" Target="media/image{i}{e}"/>' for i, (_d, e, _s) in enumerate(packed, 1)) +
             "".join(f'<Relationship Id="rIdSvg{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                     f'relationships/image" Target="media/image{i}.svg"/>' for i, (_d, _e, s) in enumerate(packed, 1) if s) +
             "".join(f'<Relationship Id="rIdOle{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                     f'relationships/oleObject" Target="embeddings/oleObject{i}.bin"/>'
                     f'<Relationship Id="rIdOlePrev{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                     f'relationships/image" Target="media/ole{i}{pv.suffix.lower()}"/>'
                     for i, (_, pv) in enumerate(oles, 1)) +
             '</Relationships>')
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    oles_b = [(bin_, pv.suffix.lower(), pv.read_bytes()) for bin_, pv in oles]
    tmp = path.with_name(path.name + ".tmp")
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.writestr("[Content_Types].xml", ctypes)
        z.writestr("_rels/.rels", rels)
        z.writestr("docProps/core.xml", props)
        z.writestr("word/document.xml", doc)
        z.writestr("word/styles.xml", styles)
        z.writestr("word/settings.xml", settings)
        if _PAGE_NUMBERS:                        # Seitenzahl unten mittig (ACS: S1, S2 …)
            pre = _run_xml(TEMPLATES[_TEMPLATE]["page"], set(), 18) if TEMPLATES[_TEMPLATE]["page"] else ""
            z.writestr("word/footer1.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                       '<w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
                       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                       '<w:p><w:pPr><w:jc w:val="center"/></w:pPr>' + pre +
                       "".join(f'<w:r><w:rPr>{_FONT}<w:sz w:val="18"/><w:szCs w:val="18"/></w:rPr>{x}</w:r>' for x in (
                           '<w:fldChar w:fldCharType="begin"/>', '<w:instrText xml:space="preserve"> PAGE </w:instrText>',
                           '<w:fldChar w:fldCharType="separate"/>', '<w:t>1</w:t>', '<w:fldChar w:fldCharType="end"/>')) +
                       '</w:p></w:ftr>')
        z.writestr("word/_rels/document.xml.rels", drels)
        for i, (b, ext, sv) in enumerate(packed, 1):
            z.writestr(f"word/media/image{i}{ext}", b)
            if sv:
                z.writestr(f"word/media/image{i}.svg", sv)
        for i, (bin_, ext, b) in enumerate(oles_b, 1):
            z.writestr(f"word/embeddings/oleObject{i}.bin", bin_)
            z.writestr(f"word/media/ole{i}{ext}", b)
    replace_file(tmp, path)                            # atomar (Word offen: PermissionError, alte Datei bleibt)
    from elucida.formats import ole as OLE
    try:                                               # DOCX ist fertig: Begleitdateien dürfen sie nicht als gescheitert melden
        OLE.write_editable_companions(path, editable)
    except OSError as ex:
        core.LOG(f"{OLE.editable_directory(path).name}: {ex}")
    return path
