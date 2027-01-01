"""elucida/tabs/td_texts.py - Herkunft gerechneter Spektren im Overlay für Unterschrift, Methodentext und Projektvergleich: Rechenniveau,
Spin-Bahn-Kopplung, Gewichte kombinierter Rechnungen, Verbreiterung und Verschiebung. Genannt wird nur, was im Eintrag oder in der
Ausgabe steht; ältere Vergleichsdaten ohne diese Angaben lassen die Teile weg."""
from __future__ import annotations

import re

from elucida.core import tddft as X

FWHM, SHIFT = 0.3, 0.0                                     # Voreinstellung der Einträge (wie beim Zeichnen)


def variant(path, v, cache):
    """„soc“, „nosoc“ oder "" (nur eine Tabelle ohne Spin-Bahn-Kopplung: nichts zu unterscheiden)."""
    try:
        v = v or cache(("tddft", path, None), lambda: X.parse_tddft(path))["variant"]
        v = str(v)
        kind = v.split(":")[2] if v.startswith("mr:") else v
        if kind == "soc":
            return "soc"
        return "nosoc" if any(x == "soc" or x.startswith("mr:") and x.split(":")[2] == "soc"
                              for x in cache(("tdv", path), lambda: X.tddft_variants(path))) else ""
    except Exception:                                      # nicht lesbar: das Zeichnen meldet den Fehler
        return ""


def level(path, v, method, cache):
    """Rechenniveau der Ausgabe oder "" (nicht lesbar, kein Kopf)."""
    from elucida.core import theory_level as TL

    def read():
        try:
            return TL.level(_job(path, v), "" if method in ("", "TD-DFT") else method)
        except Exception:                                  # gemerkt: sonst läse jedes Zeichnen die Datei erneut
            return ""
    return cache(("tdlevel", path, v, method), read)


def _job(path, v):
    """Die Rechnung, zu der die Absorptionstabelle gehört (mehrere Jobs in einer Ausgabe: nicht einfach die letzte)."""
    from elucida.formats import calc as CALC
    text = CALC.read_text(path)
    L = text.splitlines()
    if CALC.is_orca(text):
        at, starts = X.parse_tddft(path, v)["index"], [i for i, ln in enumerate(L) if ln.strip() == "INPUT FILE"]
        if len(starts) < 2:
            return CALC.parse_orca(text)
        a = max([s for s in starts if s <= at], default=0)
        return CALC.parse_orca("\n".join(L[a:next((s for s in starts if s > at), len(L))]))
    at = max(i for i, ln in enumerate(L) if re.match(r"\s*Excited State\s+\d+:", ln))
    end = next((i for i, ln in enumerate(L) if i > at and ln.strip().startswith(("Initial command:", "Link1:"))), len(L))
    return CALC.parse_gaussian("\n".join(L[:end]))


def record(tab, e):
    """{"sources": [{"method", "level", "soc", "weight"}], "fwhm", "shift"} eines Rechnungs-Eintrags (auch für den Vergleich gespeichert)."""
    out = []
    for s in tab.sources(e):
        try:
            m = tab.cache(("tddft", s["file"], s.get("variant")), lambda s=s: X.parse_tddft(s["file"], s.get("variant"))).get("method") or "TD-DFT"
        except Exception:
            m = ""
        out.append({"method": m, "level": level(s["file"], s.get("variant"), m, tab.cache), "soc": variant(s["file"], s.get("variant"), tab.cache),
                    "weight": float(s.get("weight", 1.0))})
    return {"sources": out, "fwhm": float(e.get("fwhm", FWHM)), "shift": float(e.get("shift", SHIFT))}


SOC = {"soc": "with spin–orbit coupling", "nosoc": "without spin–orbit coupling"}


def _source(s, name=False):
    """„TD-DFT at B3LYP/def2-TZVP, with spin–orbit coupling“."""
    lev, m = s.get("level") or "", s.get("method") or ""
    head = lev if lev and (not name or m in lev) else f"{m} at {lev}" if lev and m else f"{m}, not specified further in the output" if name and m else ""
    return ", ".join(x for x in (head, SOC.get(s.get("soc"), "")) if x)


def theory(rec, name=False):
    """Wie gerechnet: eine Rechnung oder die gewichtete Summe mehrerer; "" wenn nichts bekannt ist."""
    srcs = rec.get("sources") or []
    if len(srcs) < 2:
        t = _source(srcs[0], name) if srcs else ""
        w = srcs[0].get("weight", 1.0) if srcs else 1.0
        return t + (("; " if t else "") + f"oscillator strengths multiplied by {w:g}" if w != 1 else "")
    texts = [_source(s, name) for s in srcs]
    ws = [f"{s.get('weight', 1.0):g}" for s in srcs]
    if len(set(texts)) == 1:
        return (texts[0] + "; " if texts[0] else "") + f"sum of {len(srcs)} calculations with the weights {', '.join(ws)}"
    return "sum of " + " and ".join(f"{w} × ({t or 'calculation'})" for w, t in zip(ws, texts))


def _minus(t):
    return t.replace("-", "−")


def shift_text(v):
    return f"shifted by {_minus(f'{v:+.2f}')} eV" if abs(v) >= 0.005 else ""


def drawn(rec):
    """„broadened with Gaussian functions (FWHM 0.30 eV), shifted by −0.20 eV“."""
    return ", ".join(x for x in (f"Gaussian broadening with a full width at half maximum of {rec['fwhm']:.3g} eV", shift_text(rec["shift"])) if x)


def _group(rows, fn):
    """[(Text, [Namen])] in der Reihenfolge des Auftretens."""
    by = {}
    for n, r in rows:
        by.setdefault(fn(r), []).append(n)
    return list(by.items())


def sentences(rows, name=False, esc=str):
    """Sätze zu [(Name, record)]: gleiche Angaben einmal, sonst je Name."""
    out = []
    for lead, fn in (("Level of theory", lambda r: esc(theory(r, name))), ("Calculated spectra", drawn)):
        groups = [(t, n) for t, n in _group(rows, fn) if t]
        if len(groups) == 1 and len(groups[0][1]) == len(rows):
            out.append(f"{lead}: {groups[0][0]}.")
        elif groups:                                       # je Rechnung verschieden: mit Namen
            out.append(f"{lead}: " + "; ".join(f"{t} ({', '.join(esc(x) for x in n)})" for t, n in groups) + ".")
    return " ".join(out)


def _visible(tab, kind):
    return [e for e in tab.st["entries"] if e.get("visible", True) and e["kind"] == kind]


def _esd(tab, esc):
    es = [e for e in _visible(tab, "esd") if shift_text(float(e.get("shift") or 0.0))]
    return ("Vibronic spectra: " + "; ".join(f"{esc(e['label'])} {shift_text(float(e['shift']))}" for e in es) + ".") if es else ""


def caption(tab):
    """Sätze der Unterschrift (HTML, mit führendem Leerzeichen) oder ""."""
    from elucida.si.lines import chem_html
    rows = [(X.bare_label(e["label"]), record(tab, e)) for e in _visible(tab, "calc")]
    dashed = "Dashed marks of fixed height show spin-forbidden transitions without intensity." if rows and tab.st.get("triplets") else ""
    t = " ".join(x for x in (sentences(rows, esc=chem_html) if rows else "", _esd(tab, chem_html), dashed) if x)
    return " " + t if t else ""


def methods(tab):
    """Methodentext der gerechneten Spektren (Größen in Backticks); "" ohne Rechnung im Bild."""
    rows = [(X.bare_label(e["label"]), record(tab, e)) for e in _visible(tab, "calc")]
    if not rows:                                           # nur ESD: die Verschiebung steht in der Unterschrift
        return ""
    m = ["Calculated absorption spectra were obtained from the excitation energies and oscillator strengths of the calculations.",
         sentences(rows, name=True),
         "Each transition contributes ε(ν) = `C`·(`f`/`s`)·exp(−((ν − ν₀)/`s`)²) with the wavenumber ν, `C` = 1.306 × 10⁸ L mol⁻¹ cm⁻², "
         "`s` = `w`/(2√(ln 2)) and the full width at half maximum `w`."]
    if any(shift_text(r["shift"]) for _n, r in rows):
        m.append("The shift was added to the excitation energies of the figure; tabulated energies are unshifted.")
    if any(len(r["sources"]) > 1 for _n, r in rows):
        m.append("For combined calculations the oscillator strengths were multiplied by the weights before the contributions were summed.")
    return " ".join(x for x in m + [_esd(tab, str)] if x)
