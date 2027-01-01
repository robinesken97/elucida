"""elucida/tabs/nmr_temp.py - Temperatur eines NMR-Spektrums: 298 K ist eine Annahme, solange weder die Datei noch der Nutzer sie nennt.

`temp_ok` am Spektrum: bestätigt, eingetragen oder aus der Datei gelesen. Der Schlüssel entsteht nur dabei, nie beim Öffnen; ein Wert ungleich
298 K stammt immer aus der Datei oder vom Nutzer (auch in älteren Projekten). Gerechnet und beschriftet wird unverändert mit `temp`."""
from __future__ import annotations

import html

from elucida.app.i18n import T

ASSUMED = 298.0


def value(s):
    return float(s.get("temp") or ASSUMED)


def assumed(s):
    """Ist die Temperatur nur die Voreinstellung?"""
    return s is not None and not s.get("temp_ok") and not (s.get("params") or {}).get("te") and value(s) == ASSUMED


def edited(s, new):
    """Der Nutzer hat die Temperatur geändert: keine Annahme mehr. Vor dem Übernehmen aufrufen."""
    if float(new) != value(s):
        s["temp_ok"] = True


def from_file(s, t):
    """Temperatur aus der Datei übernehmen (None: bleibt Annahme) -> Wert für `temp`."""
    if t:
        s["temp_ok"] = True
    return t or s["temp"]


def confirm(tab, specs=None):
    """„298 K bestätigen“ für die gezeigten Spektren."""
    for s in specs if specs is not None else shown(tab):
        if assumed(s):
            s["temp_ok"] = True
    tab.changed()


def shown(tab):
    """Spektren der gezeigten Abbildung: das gewählte oder alle des Vergleichs."""
    g, s = tab.group(), tab.current()
    return [s] if g is None or s is None else list(g[0])


def note(tab):
    """Hinweis der Karte „Spektrum“ oder ""."""
    return T("nmrt_note") if assumed(tab.current()) else ""


def notes(tab, ink):
    """Hinweis mit Knopf unter der Abbildung: [(Farbe, HTML)], leer ohne Annahme."""
    if not any(assumed(s) for s in shown(tab) if s is not None):
        return []
    return [("note", f"{html.escape(T('nmrt_note'))} <a href='temp' style='color:{ink}'>{html.escape(T('nmrt_confirm'))}</a>")]
