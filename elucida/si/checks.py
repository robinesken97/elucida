"""
elucida/si/checks.py - Prüfung der SI gegen ihren Aufbau und die gewählten Vorgaben (si/presets.py). Ohne Qt; rechnet nur mit
dem, was da ist: Aufbau (`document.resolve`), Meldung des letzten Exports (`document.Report`: Maße der Abbildungen, Nummern) und
Messwerte (`app/si_doc.facts`). Erzeugt nie selbst Abbildungen; was ohne Export nicht feststeht, heißt „nicht prüfbar“.

Jede Zeile ist erfüllt (ok), nicht erfüllt (bad) oder nicht prüfbar (open) und nennt die Quelle der Vorgabe. Ohne gewählte
Vorgabe prüft sie nur den Aufbau (fehlende Elemente, leere Unterschriften, Verweise). Fehlende Elementaranalysen meldet sie nie.
"""
from __future__ import annotations

import html
import math
import re
from dataclasses import dataclass

from elucida.app.i18n import T
from elucida.si import document as D
from elucida.si import items as ITEMS
from elucida.si import lines as SI
from elucida.si import presets as PRE

EPS_MM = 0.3                                               # Rundung der Größen (cm mit zwei Stellen)
CAP_CHAR_MM = 1.9                                          # mittlere Zeichenbreite der Unterschrift (wie lines.CHAR_CM)


@dataclass
class Line:
    key: str                                               # missing, empty, caption, refs, width, height, font, index, line, dpi, hrms, ea, data
    status: str                                            # ok | bad | open
    title: str
    detail: str = ""
    source: str = ""                                       # kurzer Name der Quelle, "" = Regel des Programms
    tip: str = ""                                          # Quellen mit Adresse, Abrufdatum, Pflicht oder Empfehlung
    must: str = ""                                         # must | should | said
    entry: str = ""                                        # Verbindung (Gesamt-SI)
    tab: str = ""                                          # Tab, der es zeigt ("" = nur die Zeile im Aufbau)
    ref: str = ""


def bad(lines):
    return sum(x.status == "bad" for x in lines)


def _where(ref):
    entry = D.entry_of(ref)
    tab = ITEMS.tab_of(ref.split(D.SEP, 1)[-1]) if ref else ""
    return {"ref": ref, "entry": entry or "", "tab": "" if tab in ("text", "cmp", "paths", "setup", "proc", "crystal", "cv_setup") else tab}


def _from(vals, part, *keys):
    """Quelle der ersten dieser Vorgaben, die es gibt."""
    v = next((PRE.origin(part, vals, k) for k in keys if vals.get(k) is not None), None)
    return {"source": PRE.source_text(v), "tip": PRE.source_tip(v), "must": v.must if v else ""}


def check(doc, chapters, report=None, data=()):
    """-> [Line]. chapters: `document.resolve` des Dokuments; report: letzter Export oder None; data: [`si_doc.facts`]."""
    names = {r.id: r.title for ch in chapters for x in ch.rows for r in [x] + x.parts}
    out = _structure(doc, chapters, report, names)
    style, rules = PRE.chosen(doc, "style"), PRE.chosen(doc, "rules")
    if style:
        out += _figures(style, report, names)
    for d in ([data] if isinstance(data, dict) else data) if rules else ():
        out += _data(rules, d)
    return out


# -- Aufbau ----------------------------------------------------------------------------------------------------------------------------
def _structure(doc, chapters, report, names):
    out = [Line("missing", "bad", T("sic_missing"), r.title, **_where(r.id))
           for ch in chapters if ch.on for x in ch.rows if x.on for r in [x] + x.parts if r.status == "missing" and r.on]
    if not out:
        out.append(Line("missing", "ok", T("sic_missing_ok")))
    if report is None:
        return out + [Line("caption", "open", T("sic_caption"), T("sic_after_export")), Line("refs", "open", T("sic_refs"), T("sic_after_export"))]
    out += [Line("empty", "bad", T("sic_empty"), t) for t in report.empty]
    blank = [ref for ref, fs in report.facts.items() if any(f["caption"] is not None and not _plain(f["caption"]) for f in fs)]
    out += [Line("caption", "bad", T("sic_caption_bad"), names.get(r, r), **_where(r)) for r in blank] or \
        [Line("caption", "ok", T("sic_caption"))]
    gone = list(_loose_refs(doc, report.count))
    out += [Line("refs", "bad", T("sic_refs_bad", ref=what), T("sic_refs_n", n=n, where=where), ref=nid) for what, n, where, nid in gone] or \
        [Line("refs", "ok", T("sic_refs"))]
    return out


def _plain(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", "", h or ""))).strip()


def _loose_refs(doc, count):
    """Verweise der eigenen Texte und Unterschriften auf Nummern, die es in der Ausgabe nicht gibt: (Verweis, Zahl der
    Abbildungen bzw. Tabellen, Stelle, Kennung). „Figure 3“ ohne S meint den Artikel und zählt nicht."""
    for ch in (doc or {}).get("nodes") or []:
        for c in ch.get("children") or []:
            text = _plain(" ".join(str(c.get(k) or "") for k in ("html", "caption")))
            if not text or c.get("on") is False:
                continue
            for m in SI._REF_RE.finditer(text):
                n = count[1 if m.group(2).startswith("Table") else 0]
                its = re.split("(" + SI._REF_SEP + ")", m.group(3))
                own = bool(m.group(1)) or its[0].startswith("S")
                over = [i for i in its[0::2] if own and int(re.search(r"\d+", i).group(0)) > n]
                if over:
                    yield f"{m.group(2)} {over[0]}", n, c.get("name") or D.plain(text), c.get("ref") or c.get("id") or ""


# -- Abbildungen -------------------------------------------------------------------------------------------------------------------------
def _figures(style, report, names):
    figs = [(ref, f) for ref, fs in (report.facts if report else {}).items() for f in fs]
    out = []
    for key, keys, judge in (("width", ("widths", "max_w", "min_w"), _width), ("height", ("max_h",), _height),
                             ("font", ("font_min", "font_max"), _font), ("index", ("index_min",), _index),
                             ("line", ("line_min",), _line), ("dpi", ("dpi_photo", "dpi_color", "dpi_line"), _dpi)):
        if not any(style.get(k) for k in keys):
            continue
        src = _from(style, "style", *keys)
        if not figs:
            out.append(Line(key, "open", T("sic_" + key), T("sic_after_export"), **src))
            continue
        got = [(ref, *judge(style, f)) for ref, f in figs]
        good = [ref for ref, s, _d in got if s == "ok"]
        out += [Line(key, "bad", T("sic_" + key), f"{names.get(ref, ref)}: {d}", **src, **_where(ref)) for ref, s, d in got if s == "bad"]
        if good:
            text = T("sic_n_figs" if len(good) > 1 else "sic_1_fig", n=len(good))
            if key in ("font", "index", "line") and any(f.get("inner") for ref, f in figs if ref in good):
                text += ", " + T("sic_inner")
            out.append(Line(key, "ok", T("sic_" + key), text, **src))
        unsure = {}
        for ref, s, d in got:
            if s == "open":
                unsure.setdefault(d, []).append(ref)
        for d, refs in unsure.items():
            shown = ", ".join(dict.fromkeys(names.get(r, r) for r in refs[:3])) + (f" (+{len(refs) - 3})" if len(refs) > 3 else "")
            out.append(Line(key, "open", T("sic_" + key), f"{d}: {shown}", **src, **(_where(refs[0]) if len(refs) == 1 else {})))
    return out


def _width(style, f):
    w = f["w"] * 10
    text = T("sic_mm", v=f"{w:.1f}")
    lo, hi = style.get("min_w") or 0, style.get("max_w")
    small = min(style.get("widths") or [0])
    a, _b = style.get("between") or (0, 0)
    if hi is None:                                         # nur die einspaltige Breite gelesen
        return ("ok", text) if w <= small + EPS_MM else ("open", T("sic_width_one", v=f"{small:g}"))
    if w > hi + EPS_MM:
        return "bad", T("sic_over", v=text, lim=T("sic_mm", v=f"{hi:g}"))
    if w < lo - EPS_MM:
        return "bad", T("sic_under", v=text, lim=T("sic_mm", v=f"{lo:g}"))
    if small + EPS_MM < w < a - EPS_MM:
        return "bad", T("sic_width_gap", v=text, a=f"{small:g}", b=f"{a:g}")
    return "ok", text


def _height(style, f):
    pt, cap = style.get("caption_pt") or 0, _plain(f.get("caption"))
    n = math.ceil(len(cap) / max(10.0, f["w"] * 10 / CAP_CHAR_MM)) if cap and pt else 0
    h = f["h"] * 10 + n * pt * 25.4 / 72
    text = T("sic_height_cap", v=f"{h:.0f}") if n else T("sic_mm", v=f"{h:.1f}")
    return ("ok", text) if h <= style["max_h"] + EPS_MM else ("bad", T("sic_over", v=text, lim=T("sic_mm", v=f"{style['max_h']:g}")))


def _pt(value, lo, hi=None):
    """Gedruckte Größe in pt gegen ihre Grenzen, wie angezeigt gerundet (eine Nachkommastelle)."""
    v = round(value, 1)
    if lo and v < lo:
        return "bad", T("sic_under", v=f"{v:g} pt", lim=f"{lo:g} pt")
    if hi and v > hi:
        return "bad", T("sic_over", v=f"{v:g} pt", lim=f"{hi:g} pt")
    return "ok", f"{v:g} pt"


def _font(style, f):
    if not f.get("drawn") or not (f.get("font") or f.get("struct")):
        return ("ok", "") if f.get("drawn") and not f.get("inner") else ("open", T("sic_foreign"))      # Bild ohne Text
    if f.get("struct") and _pt(f["struct"], style.get("font_min"))[0] == "bad":      # Atomsymbole der eingesetzten Struktur
        return "bad", T("sic_struct") + " " + _pt(f["struct"], style["font_min"])[1]
    if not f.get("font"):
        return "ok", ""
    state = _pt(f["font"], style.get("font_min"))
    top = _pt(f.get("font_max") or f["font"], None, style.get("font_max"))
    return state if state[0] == "bad" else top


def _index(style, f):
    if not f.get("drawn"):
        return "open", T("sic_foreign")
    return _pt(f["index"], style["index_min"]) if f.get("index") else ("ok", "")


def _line(style, f):
    if f.get("bonds"):
        return "open", T("sic_bonds")
    if not f.get("drawn") or not f.get("line"):
        return "open", T("sic_foreign")
    v = round(f["line"], 2)
    return ("ok", f"{v:g} pt") if v >= style["line_min"] else ("bad", T("sic_under", v=f"{v:g} pt", lim=f"{style['line_min']:g} pt"))


def _dpi(style, f):
    want = style.get("dpi_photo") or style.get("dpi_color") or style.get("dpi_line")
    if f["vector"]:
        return "ok", T("sic_vector")
    if not f.get("dpi"):
        return "open", T("sic_no_dpi")
    v = round(f["dpi"])
    return ("ok", f"{v} dpi") if v >= want else ("bad", T("sic_under", v=f"{v} dpi", lim=f"{want:g} dpi"))


# -- Messwerte ---------------------------------------------------------------------------------------------------------------------------
def _data(rules, d):
    """HRMS und Elementaranalyse einer Verbindung. Nicht vorhandene Messungen sind kein Mangel (die EA ist freiwillig). Nennt der
    Verlag keine Grenze, gilt die übliche Schwelle, und die Zeile sagt das; ausgeschaltet hat sie nur der Nutzer."""
    who, entry = (f"{d['name']}: " if d.get("name") else ""), d.get("entry") or ""
    hrms, ea, hit = d.get("hrms"), d.get("ea"), {}

    def line(art, tab, status, text, calc=None):
        src = {} if PRE.is_off(rules, art) else {"source": T("pre_usual")} if PRE.usual(rules, art, calc) else _from(rules, "rules", art)
        hit[art] = Line(art, status, T("sic_" + art), who + text, tab=tab, entry=entry, **src)
    if hrms is not None:
        calc = hrms.get("calc")
        ok = PRE.hrms_ok(hrms["dev"], hrms["found"], calc, rules) if hrms else None
        if not hrms:
            line("hrms", "hrms", "open", T("sic_hrms_shut"))
        elif ok is None:
            line("hrms", "hrms", "open", T("sic_off"))
        else:
            mz = "mz" in PRE.hrms_limit(rules, calc)
            v = f"{abs(hrms['found'] - calc):.4f} m/z" if mz else f"{abs(hrms['dev']):.1f} ppm"
            line("hrms", "hrms", "ok" if ok else "bad", T("sic_within" if ok else "sic_over", v=v, lim=PRE.hrms_text(rules, calc)), calc)
    if ea is not None:
        worst = max(ea, key=lambda r: abs(r[5]), default=None)
        if worst is None:
            line("ea", "irms", "open", T("sic_ea_bad_formula"))
        elif PRE.is_off(rules, "ea"):
            line("ea", "irms", "open", T("sic_off"))
        else:
            ok = all(PRE.ea_ok(r[5], rules) for r in ea)
            line("ea", "irms", "ok" if ok else "bad", T("sic_within" if ok else "sic_over", v=f"{worst[0]} {abs(worst[5]):.2f} %", lim=PRE.ea_text(rules)))
    if rules.get("either") and any(x.status == "ok" for x in hit.values()):      # eins von beiden genügt der Quelle
        for x in hit.values():
            if x.status == "bad":
                x.status, x.detail = "ok", x.detail + " " + T("sic_either")
    return list(hit.values())
