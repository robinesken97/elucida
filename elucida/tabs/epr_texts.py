"""elucida/tabs/epr_texts.py - Angaben zu geladenen EPR-Simulationen (EasySpin) für Unterschrift und Methodentext: Spin, g, D und E aus der
Parameterdatei, von Hand eingestellte Feldverschiebung. Nur, was in der Datei als Zahl steht; fehlt sie, steht nichts da."""
from __future__ import annotations

import html
import math
from pathlib import Path


def sims(tab):
    """Sichtbare geladene Simulationen."""
    return [e for e in tab.st["entries"] if e["visible"] and e["kind"] == "sim"]


def _named(tab):
    """Mehr als eine Simulation in der Abbildung (geladen oder eigene): jede Angabe nennt ihre."""
    return sum(bool(e["visible"]) and e["kind"] in ("sim", "iso") for e in tab.st["entries"]) > 1


def num(v):
    """Vier Nachkommastellen, bei kleinen Werten so viele, dass drei Ziffern stehen bleiben (30 MHz = 0.00100 cm⁻¹)."""
    return f"{v:.{max(4, 2 - math.floor(math.log10(abs(v))))}f}".replace("-", "−") if v else "0"


def parameters(e):
    """[(Zeichen, Wert)] der Parameterdatei: S, g (ein bis drei Hauptwerte), D und |E| in cm⁻¹, E/D."""
    from elucida.tabs import epr as EPR
    if not e.get("params"):
        return []
    try:
        p = EPR.parse_easyspin(Path(e["params"]).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []
    out = []
    s, g, d = p.get("Sys.S"), p.get("Sys.g"), p.get("Sys.D")
    if isinstance(s, list) and len(s) == 1:
        out.append(("S", f"{s[0]:g}" if s[0] % 1 == 0 else f"{int(s[0] * 2)}/2"))
    if isinstance(g, list) and 1 <= len(g) <= 3:             # mehr Werte: mehrere Zentren, nicht zugeordnet
        out.append(("g", ", ".join(EPR.g_text(v) for v in g)))
    if isinstance(d, list) and 1 <= len(d) <= 3:
        D, E = EPR.zfs_DE(d)
        out += [("D", f"{num(D / EPR.MHZ_PER_CM)} cm-1")]
        if len(d) > 1:
            out += [("|E|", f"{num(abs(E) / EPR.MHZ_PER_CM)} cm-1")] + ([("E/D", f"{abs(E / D):.3f}")] if D else [])
    return out


def _shift(e):
    v = float(e.get("shift") or 0.0)
    return f"{v:+.3f} mT".replace("-", "−") if abs(v) >= 5e-4 else ""


def caption(tab):
    """Sätze der Unterschrift (HTML) oder ""."""
    es, out = sims(tab), ""
    sym = {"S": "<i>S</i>", "g": "<i>g</i>", "D": "<i>D</i>", "|E|": "|<i>E</i>|", "E/D": "<i>E</i>/<i>D</i>"}
    for e in es:
        p = "; ".join(f"{sym[k]} = {v}".replace("cm-1", "cm<sup>−1</sup>") for k, v in parameters(e))
        if p:
            out += " Simulation parameters" + (f" ({html.escape(e['label'])})" if _named(tab) else "") + f": {p}."
    return out + _moved(es, _named(tab), html.escape)


def _moved(es, named, esc=str):
    got = [(e, _shift(e)) for e in es if _shift(e)]
    if not got:
        return ""
    if not named:
        return f" The simulated spectrum was shifted by {got[0][1]} along the field axis."
    return " Simulated spectra were shifted along the field axis: " + ", ".join(f"{esc(e['label'])} by {s}" for e, s in got) + "."


def methods(tab):
    """Dasselbe als Sätze des Methodentexts (Größen in Backticks) oder ""."""
    es = sims(tab)
    sym = {"S": "`S`", "g": "`g`", "D": "`D`", "|E|": "|`E`|", "E/D": "`E`/`D`"}
    out = [f"{e['label']}: " + ", ".join(f"{sym[k]} = {v}" for k, v in parameters(e)) for e in es if parameters(e)]
    return ((" Simulation parameters: " + "; ".join(out) + ".") if out else "") + _moved(es, _named(tab))
