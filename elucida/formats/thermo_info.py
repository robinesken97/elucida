"""elucida/formats/thermo_info.py - was eine Ausgabe über ihre Thermochemie sagt: Behandlung kleiner Schwingungen, Skalierung der
Frequenzen, Temperaturen. Nur Gedrucktes; die Energien selbst liest `formats.calc`."""
from __future__ import annotations

import re

_SCALE_O = re.compile(r"(?m)^\s*Scaling factor for frequencies\s*=\s*(\d+\.\d+)")
_CUT = re.compile(r"(?m)^\s*Cut-Off Frequency\s+\.\.\.\s+(\d+\.?\d*)\s*cm\^-1")
_QRRHO = re.compile(r"(?m)^.*computed according to the QRRHO of S\. ?Grimme")      # ORCA 5.0 druckt nur diesen Satz
_TEMP_O = re.compile(r"(?m)^\s*Temperature\s+\.\.\.\s+(\d+\.?\d*)\s*K")
_SCALE_G = re.compile(r"(?i)frequencies scaled by\s+(\d*\.\d+)")
_TEMP_G = re.compile(r"(?m)^\s*Temperature\s+(\d+\.\d+)\s+Kelvin\.")


def add(c, text):
    """Ergänzt c["thermo"] um „scale“, „cutoff“ (wie gedruckt) und „temps“ (mehrere Temperaturen desselben Frequenzblocks, in
    Reihenfolge); „qrrho“ nur, wenn es noch fehlt und die Ausgabe es nennt. Ohne Thermochemie ändert sich nichts."""
    th = c.get("thermo")
    if not th or not th.get("G"):
        return
    if c.get("program") == "Gaussian":
        scale, temps = _SCALE_G.findall(text), _TEMP_G.findall(text)
    else:
        block = text[max(text.rfind("VIBRATIONAL FREQUENCIES"), 0):]
        scale, temps = _SCALE_O.findall(block), _TEMP_O.findall(block)
        if cut := _CUT.findall(block):
            th["cutoff"] = cut[-1]
        if "qrrho" not in th and _QRRHO.search(block):
            th["qrrho"] = True
    if scale:
        th["scale"] = scale[-1]
    temps = list(dict.fromkeys(temps))
    if len(temps) > 1:
        th["temps"] = temps
