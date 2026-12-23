"""
elucida/si/presets.py - Vorgaben der Verlage als drei getrennte Wahlen: Bildstil („style“), SI-Form („form“), Datenregeln
(„rules“); dazu eigene Presets dieses Rechners, der Bildstil beim Zeichnen und die Grenzen für HRMS und Elementaranalyse.

Eingebaut sind nur Werte, die auf der Seite des Verlags gelesen wurden (`READ`); jeder nennt Quelle, wofür er gilt und ob die
Quelle ihn verlangt („must“), empfiehlt („should“) oder ob das nicht eindeutig ist („said“). Verlage, deren Seite nicht lesbar
war, stehen ohne Zahl in `UNREAD`. Ein fehlender Wert heißt „keine Angabe gefunden“ und wird nie durch einen anderen ersetzt.

Ins SI-Dokument kommt immer eine Kopie der Werte (`values`): spätere Änderungen hier oder an einem eigenen Preset wirken nie
still auf ein Projekt.

Bildstil: Schicht nur beim Zeichnen für SI und Export (`drawing`); Tab, Projektdatei und Rückgängig bleiben, wie sie sind.
Messwerte ändern sich nie. Dieses Modul lädt nichts aus dem Programm außer den Texten (Tabs, SI und Prüfung greifen darauf zu).
"""
from __future__ import annotations

import contextlib
import copy
import json
import math
import re
import uuid
from dataclasses import dataclass, field

from elucida.app.i18n import T

PARTS = ("style", "form", "rules")
READ = "2026-12-22"                                        # Abrufdatum aller Quellen
WORD_W_CM = 16.0                                           # Satzspiegel der Word-Datei (tabs.base.SI_MAX_W_CM)
INDEX = 0.7                                                # Hoch-/Tiefgestelltes in Abbildungen: Anteil der Schriftgröße (Mathtext)

_ACS = "https://researcher-resources.acs.org/publish/author_guidelines?coden="
_THIEME = "https://www.thieme.de/statics/dokumente/thieme/final/de/dokumente/"
_ELSEVIER = "https://www.elsevier.com/about/policies-and-standards/author/artwork-and-media-instructions/"
SOURCES = {                                                # Kürzel -> (Name, Adresse)
    "JA": ("J. Am. Chem. Soc., Author Guidelines", _ACS + "jacsat"),
    "IC": ("Inorg. Chem., Author Guidelines", _ACS + "inocaj"),
    "OM": ("Organometallics, Author Guidelines", _ACS + "orgnd7"),
    "JOC": ("J. Org. Chem., Author Guidelines", _ACS + "joceah"),
    "OL": ("Org. Lett., Author Guidelines", _ACS + "orlef7"),
    "AN": ("Angew. Chem., Notice to Authors", "https://onlinelibrary.wiley.com/page/journal/15213773/homepage/notice-to-authors"),
    "NC": ("Nature Chemistry, Formatting", "https://www.nature.com/nchem/submission-guidelines/aip-and-formatting"),
    "NCOM": ("Nature Communications, How to submit", "https://www.nature.com/ncomms/submit/how-to-submit"),
    "NFG": ("Nature, Research Figure Guide",
            "https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications/"),
    "NCH": ("Nature, Chemical characterization (2019)",
            "https://www.nature.com/documents/nature-chemical-characterization-guidelines.pdf"),
    "EG": ("Elsevier, Artwork sizing", _ELSEVIER + "artwork-sizing"),
    "EO": ("Elsevier, Artwork overview", _ELSEVIER + "artwork-overview"),
    "SL": ("Synlett, Instructions (2026)", _THIEME + "zw_synlett/Instr_ST_26_feb.pdf"),
    "SS": ("Synthesis, Instructions (2022)", _THIEME + "zw_synthesis/CFZ-Synthesis-Authors-Instructions-2022.pdf"),
}
UNREAD = ("RSC (Chem. Sci., Dalton Trans., Chem. Commun.)", "Science", "Chem. Eur. J.", "Tetrahedron")   # Abruf abgelehnt


@dataclass(frozen=True)
class V:
    """Ein Wert mit Herkunft. must: must | should | said; scope: main (Haupttext) | si | both | open (nicht festgelegt)."""
    value: object
    src: str
    must: str = "said"
    scope: str = "main"


@dataclass(frozen=True)
class Preset:
    id: str
    name: str
    vals: dict = field(default_factory=dict)               # Schlüssel -> V
    own: bool = False


# -- Bildstil: Maße in mm, Schrift und Linien in pt ----------------------------------------------------------------------------
# widths: Spaltenbreiten; between: erlaubter Bereich der breiten Abbildungen; max_w/max_h: Grenzen (max_h mit Unterschrift:
# caption_pt je Zeile); font_min/font_max, index_min; line_min; dpi_line/dpi_gray/dpi_mixed/dpi_color/dpi_photo; fonts; letters:
# Buchstaben a, b, c der Teilbilder (für Tafeln, noch ohne Wirkung); tiff: die Quelle nennt TIFF als Format
_ACS_FIG = dict(
    max_h=V(232.8, "JA, IC, OM, OL", "must"), caption_pt=V(12.0, "JA, IC, OM, OL", "said"),
    font_min=V(4.5, "JA, IC, OM, OL", "must"), line_min=V(0.5, "JA, IC, OM, OL", "must"),
    dpi_line=V(1200, "JA, IC, OM, OL", "must"), dpi_gray=V(600, "JA, IC, OM, OL", "must"), dpi_color=V(300, "JA, IC, OM, OL", "must"),
    fonts=V(["Arial", "Helvetica"], "JA, IC, OM, OL", "should"))
STYLES = [
    Preset("acs", "ACS (JACS, Inorg. Chem., Organometallics, Org. Lett.)", dict(
        widths=V([84.7, 177.8], "JA, IC, OM, OL", "must"), between=V([105.8, 177.8], "JA, IC, OM, OL", "must"),
        max_w=V(177.8, "JA, IC, OM, OL", "must"), **_ACS_FIG, tiff=V(True, "JA", "should"))),
    Preset("joc", "J. Org. Chem.", dict(widths=V([84.7], "JOC", "must"))),
    Preset("angew", "Angew. Chem.", dict(dpi_photo=V(300, "AN", "must"), tiff=V(True, "AN", "said"))),
    Preset("nchem", "Nature Chemistry", dict(
        max_w=V(180.0, "NC", "must"), font_min=V(5.0, "NC, NFG", "must"), font_max=V(7.0, "NC, NFG", "must"),
        fonts=V(["Arial", "Helvetica"], "NC, NFG", "must"), dpi_line=V(1200, "NC", "must"), dpi_photo=V(300, "NC", "must"), letters=V({"pt": 8.0, "bold": True}, "NFG", "must"))),
    Preset("ncomms", "Nature Communications", dict(
        widths=V([88.0, 180.0], "NCOM", "must"), max_w=V(180.0, "NCOM", "must"), font_min=V(5.0, "NFG", "must"),
        font_max=V(7.0, "NFG", "must"), fonts=V(["Arial", "Helvetica"], "NFG", "must"), dpi_line=V(1200, "NCOM", "must"),
        dpi_photo=V(300, "NCOM", "must"), letters=V({"pt": 8.0, "bold": True}, "NFG, NCOM", "must"), tiff=V(True, "NCOM", "said"))),
    Preset("elsevier", "Elsevier", dict(
        widths=V([90.0, 140.0, 190.0], "EG", "should", "open"), min_w=V(30.0, "EG", "should", "open"),
        max_w=V(190.0, "EG", "should", "open"), font_min=V(7.0, "EG", "should", "open"), index_min=V(6.0, "EG", "should", "open"),
        fonts=V(["Arial", "Helvetica", "Times New Roman", "Courier New"], "EO", "should", "open"),
        dpi_line=V(1000, "EG", "said", "open"), dpi_mixed=V(500, "EG", "said", "open"), dpi_photo=V(300, "EG", "said", "open"),
        tiff=V(True, "EO", "should", "open"))),
    Preset("thieme", "Thieme (Synlett, Synthesis)", dict(
        widths=V([83.0, 173.0], "SL, SS", "must"), max_w=V(173.0, "SL, SS", "must"), dpi_photo=V(300, "SL, SS", "must"))),
]

# -- SI-Form --------------------------------------------------------------------------------------------------------------------
# si_name: so heißt die SI beim Verlag; template: Titelblatt und Satz (lines.TEMPLATES); naming: Bezeichner (lines.NAMINGS);
# toc, title_page, pages: an/aus, fehlt = wie bisher
_SUPP = "Supporting Information"
FORMS = [
    Preset("jacs", "J. Am. Chem. Soc.", dict(si_name=V(_SUPP, "JA", "must", "si"), pages=V(True, "JA", "must", "si"))),
    Preset("joc", "J. Org. Chem.", dict(toc=V(True, "JOC", "must", "si"), pages=V(True, "JOC", "must", "si"))),
    Preset("acs", "Inorg. Chem., Organometallics, Org. Lett.", dict(si_name=V(_SUPP, "IC, OM, OL", "must", "si"))),
    Preset("angew", "Angew. Chem.", dict(si_name=V(_SUPP, "AN", "must", "si"), toc=V(True, "AN", "must", "si"))),
    Preset("nature", "Nature Chemistry, Nature Communications", dict(
        si_name=V("Supplementary Information", "NC, NCOM", "must", "si"), naming=V("supplementary", "NC, NCOM", "must", "both"))),
    Preset("thieme", "Thieme (Synlett, Synthesis)", dict(si_name=V(_SUPP, "SL, SS", "must", "si"))),
]

# -- Datenregeln ------------------------------------------------------------------------------------------------------------------
# hrms: {ppm} oder {mz, upto}: höchste Abweichung in ppm bzw. m/z (bis zu dieser Masse); ea: höchste Abweichung in % absolut;
# either: eins von beiden genügt; nmr: Nachkommastellen (δ 1H, δ 13C, J), nur zur Ansicht; off: vom Nutzer ausgeschaltete
# Warnungen („hrms“, „ea“). Nennt der Verlag keine Grenze, gilt die übliche Schwelle weiter (nie still ausschalten)
RULES = [
    Preset("jacs", "J. Am. Chem. Soc.", dict(nmr=V([2, 1, 1], "JA", "must", "both"))),
    Preset("acs", "Inorg. Chem., Organometallics", {}),
    Preset("joc", "J. Org. Chem.", dict(hrms=V({"mz": 0.003, "upto": 1000}, "JOC", "should", "open"),
                                        ea=V(0.4, "JOC", "must", "open"), nmr=V([2, 1], "JOC", "must", "both"))),
    Preset("ol", "Org. Lett.", dict(hrms=V({"ppm": 5.0}, "OL", "must", "open"), ea=V(0.4, "OL", "must", "open"),
                                    either=V(True, "OL", "must", "open"), nmr=V([2, 1], "OL", "must", "both"))),
    Preset("angew", "Angew. Chem.", dict(hrms=V({"ppm": 5.0}, "AN", "must", "si"), nmr=V([2, 1], "AN", "must", "si"))),
    Preset("nature", "Nature Chemistry, Nature Communications", dict(ea=V(0.4, "NC, NCH", "should", "open"))),
    Preset("synthesis", "Synthesis", dict(ea=V(0.4, "SS", "must", "main"))),
]
BUILTIN = {"style": STYLES, "form": FORMS, "rules": RULES}
KEYS = {"style": ("width", "widths", "between", "min_w", "max_w", "max_h", "caption_pt", "font_min", "font_max", "index_min", "line_min",
                  "dpi_line", "dpi_gray", "dpi_mixed", "dpi_color", "dpi_photo", "fonts", "letters", "tiff"),
        "form": ("si_name", "template", "naming", "toc", "title_page", "pages"),
        "rules": ("hrms", "ea", "either", "nmr", "off")}


# -- Wahl ----------------------------------------------------------------------------------------------------------------------------
def find(part, pid, own=()):
    return next((p for p in list(BUILTIN[part]) + list(own) if p.id == pid), None)


def values(part, preset):
    """Preset (oder seine Kennung) -> Werte zum Kopieren ins SI-Dokument: {id, name, Schlüssel: Wert}."""
    p = find(part, preset) if isinstance(preset, str) else preset
    if p is None:
        raise KeyError(preset)
    return {"id": p.id, "name": p.name, **{k: copy.deepcopy(v.value) for k, v in p.vals.items()}}


def clean(part, vals):
    """Werte einer Wahl aus einem Dokument oder einer Datei: nur Bekanntes in der erwarteten Art, sonst fehlt der Wert.
    Kein Wörterbuch -> None (keine Wahl)."""
    if not isinstance(vals, dict):
        return None
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x < 1e5             # noqa: E731
    kind = {"widths": lambda x: isinstance(x, list) and x and all(map(num, x)),
            "between": lambda x: isinstance(x, list) and len(x) == 2 and all(map(num, x)),
            "fonts": lambda x: isinstance(x, list) and x and all(isinstance(f, str) for f in x),
            "nmr": lambda x: isinstance(x, list) and all(isinstance(n, int) for n in x),
            "letters": lambda x: isinstance(x, dict) and num(x.get("pt")),
            "off": lambda x: isinstance(x, list) and x and set(x) <= {"hrms", "ea"},
            "hrms": lambda x: isinstance(x, dict) and any(num(x.get(k)) for k in ("ppm", "mz")),
            **dict.fromkeys(("tiff", "either", "toc", "title_page", "pages"), lambda x: isinstance(x, bool)),
            **dict.fromkeys(("si_name", "template", "naming"), lambda x: isinstance(x, str))}
    out = {k: str(vals.get(k) or "") for k in ("id", "name")}
    return {**out, **{k: copy.deepcopy(vals[k]) for k in KEYS[part] if k in vals and kind.get(k, num)(vals[k])}}


def chosen(doc, part):
    """Gewählte Werte aus einem SI-Dokument, None = keine Wahl (alles wie bisher)."""
    return clean(part, doc.get(part)) if isinstance(doc, dict) else None


def origin(part, vals, key):
    """Herkunft eines Werts: das V des eingebauten Presets, solange der Wert unverändert ist, sonst None (eigene Angabe)."""
    p = find(part, (vals or {}).get("id"))
    v = p.vals.get(key) if p else None
    return v if v is not None and v.value == vals.get(key) else None


def source_text(v):
    """„J. Org. Chem., Author Guidelines“ (mehrere: die erste und die Zahl der übrigen)."""
    if v is None:
        return T("pre_src_own")
    ks = v.src.split(", ")
    return SOURCES[ks[0]][0] + (f" (+{len(ks) - 1})" if len(ks) > 1 else "")


def source_tip(v):
    """Alle Quellen mit Adresse, Abrufdatum, Pflicht/Empfehlung und Geltung (Tooltip)."""
    if v is None:
        return T("pre_src_own")
    return "\n".join([f"{SOURCES[k][0]}: {SOURCES[k][1]}" for k in v.src.split(", ")]
                     + [T("pre_read", d=READ) + " · " + T("pre_" + v.must) + " · " + T("pre_scope_" + v.scope)])


# -- eigene Presets (dieser Rechner) ---------------------------------------------------------------------------------------------------
def own(settings, part):
    """[Preset] der eigenen Presets eines Teils; Unlesbares zählt nicht."""
    try:
        raw = json.loads(str(settings.value("si_presets/" + part, "") or "[]"))
    except ValueError:
        return []
    out = []
    for r in raw if isinstance(raw, list) else []:
        c = clean(part, r)
        if c and c["id"].startswith("own:") and c["name"]:
            out.append(Preset(c["id"], c["name"], {k: V(v, "") for k, v in c.items() if k not in ("id", "name")}, True))
    return out


def _store(settings, part, presets):
    settings.setValue("si_presets/" + part, json.dumps([values(part, p) for p in presets], ensure_ascii=False))


def free_name(settings, part, name):
    """Name ohne Dopplung: „Meine Vorgabe“, „Meine Vorgabe 2“ …"""
    name = re.sub(r"\s+", " ", name or "").strip() or T("pre_own_name")
    have = {p.name.casefold() for p in list(BUILTIN[part]) + own(settings, part)}
    n, k = name, 2
    while n.casefold() in have:
        n, k = f"{name} {k}", k + 1
    return n


def add_own(settings, part, vals, name):
    """Werte als eigenes Preset merken -> Preset (Kennung neu)."""
    c = clean(part, vals) or {}
    p = Preset("own:" + uuid.uuid4().hex[:8], free_name(settings, part, name),
               {k: V(v, "") for k, v in c.items() if k not in ("id", "name")}, True)
    _store(settings, part, own(settings, part) + [p])
    return p


def rename_own(settings, part, pid, name):
    """Umbenennen; leerer Name ändert nichts. -> neuer Name. Projekte behalten den kopierten Namen."""
    ps = own(settings, part)
    old = next(p for p in ps if p.id == pid)
    if not (name or "").strip() or name.strip() == old.name:
        return old.name
    _store(settings, part, [p for p in ps if p is not old])                # der eigene alte Name zählt nicht als vergeben
    new = free_name(settings, part, name)
    _store(settings, part, [Preset(p.id, new, p.vals, True) if p is old else p for p in ps])
    return new


def change_own(settings, part, vals):
    """Werte eines eigenen Presets nachziehen (Kennung und Name bleiben)."""
    c = clean(part, vals)
    ps = own(settings, part)
    if c and any(p.id == c["id"] for p in ps):
        _store(settings, part, [Preset(p.id, p.name, {k: V(v, "") for k, v in c.items() if k not in ("id", "name")}, True)
                                if p.id == c["id"] else p for p in ps])


def delete_own(settings, part, pid):
    _store(settings, part, [p for p in own(settings, part) if p.id != pid])


# -- Datenregeln: eine Stelle für alle Grenzen ------------------------------------------------------------------------------------------
HRMS_PPM = 5.0                                             # ohne gewählte Regel, wie bisher
EA_TOL = 0.4                                               # übliche Grenze der Journals (absolut, in %)


def is_off(rules, art):
    """Hat der Nutzer diese Warnung („hrms“, „ea“) ausdrücklich ausgeschaltet?"""
    return art in ((rules or {}).get("off") or ())


def usual(rules, art, calc=None):
    """Gilt die übliche Schwelle, weil die gewählte Regel keine nennt (oder nur bis zu einer kleineren Masse)?"""
    if rules is None or is_off(rules, art):
        return False
    lim = rules.get(art)
    return not lim or art == "hrms" and bool(lim.get("upto") and calc and calc > lim["upto"])


def ea_tol(rules=None):
    """Höchste Abweichung der Elementaranalyse in % absolut; None = vom Nutzer ausgeschaltet."""
    return None if is_off(rules, "ea") else (rules or {}).get("ea") or EA_TOL


def hrms_limit(rules=None, calc=None):
    """Grenze {ppm} oder {mz}; None = vom Nutzer ausgeschaltet."""
    if is_off(rules, "hrms"):
        return None
    return {"ppm": HRMS_PPM} if rules is None or usual(rules, "hrms", calc) else rules["hrms"]


def ea_ok(d, rules=None):
    """Abweichung (wie gedruckt, 2 Nachkommastellen) innerhalb der Grenze? None = keine Grenze."""
    tol = ea_tol(rules)
    return None if tol is None else abs(d) <= tol + 1e-9


def hrms_ok(dev, found=None, calc=None, rules=None):
    """Massenabweichung innerhalb der Grenze? dev in ppm. Geprüft wird die gedruckte Zahl: ppm mit einer, m/z mit vier
    Nachkommastellen („+5.0“ ist immer gleich bewertet). None = ausgeschaltet. Grenze in m/z ohne bekannte Massen: üblich in ppm."""
    lim = hrms_limit(rules, calc)
    if not lim:
        return None
    if lim.get("ppm") or found is None or calc is None:
        return abs(float(f"{dev:.1f}")) <= (lim.get("ppm") or HRMS_PPM)
    return round(abs(float(f"{found:.4f}") - float(f"{calc:.4f}")), 4) <= lim["mz"] + 1e-9


def hrms_text(rules=None, calc=None):
    """Grenze als Text: „5 ppm“, „0.003 m/z“, "" = ausgeschaltet."""
    lim = hrms_limit(rules, calc)
    return "" if not lim else f"{lim['ppm']:g} ppm" if lim.get("ppm") else f"{lim['mz']:g} m/z"


def ea_text(rules=None):
    tol = ea_tol(rules)
    return "" if tol is None else f"{tol:g} %"


def limit_note(rules, art, calc=None):
    """Woher die Grenze stammt: Name der Regel oder „Verlag nennt keine Grenze, übliche Schwelle“."""
    return "" if rules is None else T("pre_usual") if usual(rules, art, calc) else rules["name"]


def verdict_text(ok, limit):
    """Status einer Prüftabelle: „≤ 5 ppm“, „> 5 ppm“, ausgeschaltet „nicht geprüft“."""
    return T("pre_no_limit") if ok is None else ("≤ " if ok else "> ") + limit


# -- Bildstil: Schicht beim Zeichnen ------------------------------------------------------------------------------------------------------
_ACTIVE = None                                             # (Werte, für Word?) während SI und Export


@contextlib.contextmanager
def drawing(style, word=False):
    """Während dieses Blocks zeichnen die Abbildungen für SI und Export im Bildstil (None: wie im Tab). word: Breiten höchstens
    Satzspiegel. Die Vorschau der Tabs ist nie gemeint (`FigureTab.drawing_style`)."""
    global _ACTIVE
    keep, _ACTIVE = _ACTIVE, (dict(style, word=bool(word)) if style else None)
    try:
        yield _ACTIVE
    finally:
        _ACTIVE = keep


def active():
    return _ACTIVE


def for_tab(style, key):
    """Stil für die Abbildungen eines Tabs: Verkleinert die Seitenaufteilung in Word sie noch (`page`: Tab -> Faktor), gelten die
    Grenzen für das Gedruckte, gezeichnet wird entsprechend kräftiger."""
    f = ((style or {}).get("page") or {}).get(key)
    if not f or f >= 1:
        return style
    return {**style, **{k: style[k] / f for k in ("font_min", "font_max", "index_min", "line_min") if style.get(k)}}


REDRAWN = ("irms", "hrms", "eps", "overlay", "uvkin", "fluo", "cv", "sec", "hcell", "epr")      # Tabs mit Kurven


def page_need(facts, style):
    """Tabs, deren Abbildungen nach der Seitenaufteilung Schrift oder Linien unter den Grenzen haben -> {Tab: Faktor}.
    facts: {Verweis: [Maße]} (`document.Report.facts`)."""
    out = {}
    for ref, fs in facts.items():
        key, _, name = ref.split("|", 1)[-1].partition(":")
        if key not in REDRAWN or name in ("nto", "spin", "hfc"):       # Moleküle werden verkleinert, nicht neu gezeichnet
            continue
        for f in fs:
            k = f.get("k") or 1.0
            if f.get("drawn") and k < 0.999 and any(style.get(lo) and f.get(x) and round(float(f[x]), d) < style[lo] for x, lo, d in (
                    ("font", "font_min", 1), ("struct", "font_min", 1), ("index", "index_min", 1), ("line", "line_min", 2))):
                out[key] = min(out.get(key, 1.0), k)
    return out


def size_cm(style, w, h):
    """Größe einer Abbildung (cm) im Bildstil: gewählte Breite, sonst die des Tabs in den Grenzen; Seitenverhältnis bleibt."""
    width = style.get("width") or w * 10
    top = min(style.get("max_w") or math.inf, WORD_W_CM * 10 if style.get("word") else math.inf)
    width = max(min(width, top), min(style.get("min_w") or 0, top))
    lo, hi = style.get("between") or (0, 0)
    small = min(style.get("widths") or [0])
    if not style.get("width") and small < width < lo:      # zwischen ein- und zweispaltig: das nächste Erlaubte
        width = lo if lo - width <= width - small else small
    k = width / 10 / w
    if style.get("max_h") and h * k * 10 > style["max_h"]:
        k = style["max_h"] / 10 / h
    return round(w * k, 2), round(h * k, 2)


def fit_cfg(cfg, style):
    """Schrift einer Abbildung in die Grenzen des Stils bringen (nach Größe und Textformat); was passt, bleibt unverändert."""
    lo, hi = style.get("font_min") or 0, style.get("font_max") or math.inf
    more = max(lo, (style.get("index_min") or 0) / INDEX)   # Achsentitel mit Hochgestelltem: auch das nicht zu klein
    fit = lambda pt, lo=lo: min(max(pt, lo), hi)           # noqa: E731
    base = cfg["font_size"]
    from elucida.core.uvvis import inset_sizes
    *inset, grow = inset_sizes(cfg)                         # vor den Grenzen des Hauptbilds, sonst wirkten sie im Inset doppelt
    was = copy.deepcopy((cfg.get("axis_pt"), cfg.get("tick_pt"), cfg.get("legend_pt"), base, inset))
    for key, pt, least in (("axis_pt", cfg.get("axis_pt") or base * 1.3, more), ("tick_pt", cfg.get("tick_pt") or base, lo),
                           ("legend_pt", cfg.get("legend_pt") or base * 0.8, lo)):
        if fit(pt, least) != pt:
            cfg[key] = fit(pt, least)
    cfg["font_size"] = fit(base)
    cfg["struct_pt"] = min(max(lo, 0.85 * (cfg.get("legend_pt") or base * 0.8)), hi)     # Atomsymbole eingesetzter Strukturen
    for d, k in ((cfg["labels"], "font_size"), (cfg["inset"], "font_size"), (cfg["inset"], "table_font_size")):
        d[k] = fit(d[k])
    inset = [fit(pt) for pt in inset]
    if was != (cfg.get("axis_pt"), cfg.get("tick_pt"), cfg.get("legend_pt"), cfg["font_size"], inset):
        cfg["inset"]["sizes"] = inset + [grow]
    fonts = style.get("fonts")
    if fonts and cfg["font"] and cfg["font"][0] not in fonts:
        cfg["font"] = list(dict.fromkeys(list(fonts[:1]) + list(cfg["font"])))
    return cfg


def scale_of(style, w, h):
    """Verkleinerung (höchstens 1) einer Abbildung, die nicht neu gezeichnet, sondern nur verkleinert wird (cm)."""
    return min(1.0, size_cm(style, w, h)[0] / w)


def scaled_cfg(cfg, style, w, h):
    """Moleküle, Energieprofile und andere Seiten: gezeichnet wie immer, danach verkleinert. Schrift hier so groß, dass sie
    verkleinert noch in den Grenzen liegt; Bindungen und Linien schrumpfen mit dem Bild. Pixelbild entsprechend feiner."""
    k = scale_of(style, w, h)
    lo = (style.get("font_min") or 0) / k
    hi = max(lo, style.get("font_max") or math.inf)
    fit_cfg(cfg, {"font_min": lo, "font_max": hi, "fonts": style.get("fonts")})
    cfg.pop("struct_pt")                                   # die Struktur schrumpft mit dem Bild
    cfg["label_range"] = (lo, hi)                          # eigene Labelgröße der Molekül-Tabs
    if not style.get("word"):
        cfg["dpi"] = max(cfg["dpi"], math.ceil((style.get("dpi_line") or 0) * k))
    return cfg


def fit_blocks(blocks, style):
    """Bilder eines Elements für Word verkleinern, wo sie noch breiter oder höher sind, als der Stil erlaubt. Im Stil Gezeichnetes
    hat seine Größe schon und bleibt."""
    out = []
    for b in blocks or ():
        if b[0] == "image" and b[2] and b[3] and not (len(b) > 6 and b[6]):      # b[6]: im Stil für die Seite angeordnet
            k = scale_of(style, b[2], b[3])
            if k < 0.999:
                b = b[:2] + (b[2] * k, b[3] * k) + b[4:]
        out.append(b)
    return out if blocks is not None else None


def _walk(artist):
    """Sichtbare Teile einer Abbildung (Teile unter Verborgenem zählen nicht)."""
    for a in artist.get_children():
        if a.get_visible():
            yield a
            yield from _walk(a)


def _strokes(fig):
    """[(Objekt, Breite in pt, setzen)] aller gezeichneten Linien, Rahmen und Teilstriche."""
    from matplotlib.collections import LineCollection
    from matplotlib.lines import Line2D
    from matplotlib.spines import Spine
    import numpy as np
    for a in _walk(fig):
        if isinstance(a, Line2D):
            tick = a.get_linestyle() in ("None", "none", "", " ")
            ms = a.get_marker() not in (None, "None", "none", "", " ")
            if tick and ms:                                # Teilstriche: Strich ist der Rand des Zeichens
                yield a, float(a.get_markeredgewidth()), a.set_markeredgewidth
            elif not tick and len(a.get_xdata(orig=False)):
                yield a, float(a.get_linewidth()), a.set_linewidth
        elif isinstance(a, (LineCollection, Spine)):
            w = np.atleast_1d(np.asarray(a.get_linewidth(), dtype=float))
            if w.size and w.min() > 0:
                yield a, float(w.min()), lambda v, a=a, w=w: a.set_linewidth(np.maximum(w, v) if w.size > 1 else v)


def finish(fig, style):
    """Nach dem Zeichnen: keine Linie dünner als die Grenze des Stils."""
    lo = (style or {}).get("line_min")
    if lo and fig is not None:
        for _a, w, put in list(_strokes(fig)):
            if 0 < w < lo:
                put(lo)


def measure(F):
    """Maße der fertigen Abbildung (`core.Figure` oder matplotlib-Abbildung) für die Prüfung: {w, h (cm, gezeichnet), font, index
    (kleinste Schrift, pt), line (pt), struct (Atomsymbole eingesetzter Strukturen, pt), pixels: enthält ein Pixelbild, inner:
    enthält eine eingesetzte Grafik, deren Schrift hier nicht bekannt ist}. Felder einer Zusammenstellung zählen mit."""
    from matplotlib.image import AxesImage
    from matplotlib.text import Text
    fig = getattr(F, "fig", F)
    sets = [a for a in getattr(F, "axes_items", {}).values() if hasattr(a, "_vector")]
    inner = [a for a in sets if a._vector]
    W = fig.get_size_inches()[0] * 72
    struct = [a._struct_font * a.get_position().width * W for a in sets if getattr(a, "_struct_font", None)]
    dark = [a for a in sets if not getattr(a, "_struct_font", None) and getattr(a, "_photo", None) is None]     # Fotopaar: Maske statt True
    texts = [(a.get_text(), float(a.get_fontsize())) for a in _walk(fig) if isinstance(a, Text) and a.get_text().strip()]
    small = [pt * INDEX for t, pt in texts if "$" in t and re.search(r"[_^]", t)]
    pics = [a for a in _walk(fig) if isinstance(a, AxesImage)]
    lines = [w for _a, w, _p in _strokes(fig) if w > 0]
    w, h = fig.get_size_inches()
    out = {"w": w * 2.54, "h": h * 2.54, "font": min((pt for _t, pt in texts), default=None), "font_max": max((pt for _t, pt in texts), default=None), "index": min(small, default=None),
            "line": min(lines, default=None), "struct": min(struct, default=None),
           "pixels": any(a.axes not in inner for a in pics), "inner": bool(dark)}
    for m in getattr(F, "parts", ()):                      # Felder einer Zusammenstellung, schon in ihrer Größe gezeichnet
        for k, pick in (("font", min), ("index", min), ("line", min), ("struct", min), ("font_max", max)):
            both = [x for x in (out[k], m[k]) if x]
            out[k] = pick(both) if both else None
        out["pixels"], out["inner"] = out["pixels"] or m["pixels"], out["inner"] or m["inner"]
    return out


def line_art(m):
    """Strichbild: ohne Pixelbild (Foto, Farbfläche). Eigene Lesart, die Quellen erklären den Begriff nicht."""
    return not m["pixels"]


def more_formats(style):
    """Weitere Dateien im Export: TIFF, wenn die Quelle es nennt (nie für Word)."""
    return ["tif"] if (style or {}).get("tiff") and not style.get("word") else []


def raster(F, style):
    """Auflösung des Pixelbilds im Export: Strichbilder so fein, wie der Stil es nennt; in Word nie (dort steht das SVG)."""
    dpi = (style or {}).get("dpi_line")
    if dpi and not style.get("word") and F is not None and dpi > F.cfg.get("dpi", 0) and line_art(measure(F)):
        F.cfg["dpi"] = int(dpi)


MEASURED: dict = {}                                        # Bilddatei -> Maße (letzter Export)


def remember(path, F, w=None, h=None, bonds=False):
    """Maße der eben geschriebenen Abbildung merken; geht das nicht, sind sie nicht prüfbar (der Export läuft weiter). w, h (cm):
    Ausschnitt, der in der Datei steht. F: Abbildung oder schon gemessene Maße. bonds: Molekül, Bindungen und Umrisse sind keine
    Linien im Sinn der Vorgaben."""
    MEASURED.pop(str(path), None)
    with contextlib.suppress(Exception):
        m = dict(F) if isinstance(F, dict) else measure(F)
        MEASURED[str(path)] = {**m, "w": w or m["w"], "h": h or m["h"], **({"line": None, "bonds": True} if bonds else {})}


def facts(block):
    """Block („image“, Bild, b, h[, SVG]) -> Maße in der Word-Datei samt denen der gezeichneten Abbildung (soweit bekannt)."""
    out = {"w": block[2], "h": block[3], "vector": bool(len(block) > 4 and block[4]) or str(block[1]).lower().endswith(".emf")}
    if not out["vector"]:
        try:
            from PIL import Image
            with Image.open(block[1]) as im:
                out["dpi"] = im.width / (block[2] / 2.54)
        except Exception:                                  # keine lesbare Größe: dann nicht prüfbar
            pass
    m = MEASURED.get(str(block[1])) or _text_of(block)
    if m:
        k = block[2] / m["w"] if m["w"] else 1.0
        out.update({x: m.get(x) * k if m.get(x) else None for x in ("font", "font_max", "index", "line", "struct")}, inner=m.get("inner", True), drawn=True, k=k, bonds=bool(m.get("bonds")))
    return out


def _text_of(block):
    """Maße einer eingefügten Vektorgrafik aus ihrem eigenen Text (MNova, „Weitere“), None ohne lesbaren Text."""
    if len(block) > 4 and block[4] and str(block[4]).lower().endswith(".svg"):
        with contextlib.suppress(Exception):
            from elucida.core import images as IMG
            return IMG.text_sizes(block[4])
    return None
