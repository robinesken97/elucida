"""elucida/tabs/stated.py - Angaben, die weder die Datei noch der Nutzer gemacht hat (2.1): sie stehen nirgends als Tatsache.

Neue Daten: leeres Feld, Achse und Texte sagen „not specified“. Alte Projekte tragen die frühere Vorgabe im Zustand; sie ist
von einer Eingabe nicht zu unterscheiden, bleibt deshalb stehen und wird mit einem Hinweis zur Prüfung gezeigt, bis der
Nutzer das Feld ändert oder bestätigt (Schlüssel `<Feld>_named`)."""
from __future__ import annotations

from elucida.core import uvvis as core

FC_AXIS = "Fc$^{0/+}$"
OLD_ELECTRODE = "Ag/AgNO₃"                                       # Vorgabe in CV und SEC bis 2.0.4
NO_ELECTRODE = "reference electrode (not specified)"


def electrode(text):
    """Bezugselektrode für Achse und Texte; ohne Angabe sagt es der Name."""
    return (text or "").strip() or NO_ELECTRODE


def is_preset(st, key, old):
    """Steht im Zustand noch die frühere Vorgabe, ohne dass der Nutzer sie geändert oder bestätigt hat?"""
    return st.get(key) == old and not st.get(key + "_named")


def named(st, key, new):
    """Wert aus dem Feld übernehmen; ein geänderter gilt als Angabe des Nutzers."""
    if new != st.get(key) and (new or st.get(key)):
        st[key + "_named"] = True
    st[key] = new


def volts(v, nd=3):
    return core.fmt_num(v, nd, sign=True)


def entered_shift(off, el):
    """Satz zu einer eingegebenen Verschiebung auf die Fc-Skala (E = E_gemessen − off)."""
    return (f"The measured potentials were shifted by {volts(-off)} V to the ferrocene/ferrocenium scale (Fc0/+), using an entered "
            f"half-wave potential of Fc0/+ of {volts(off)} V vs. {electrode(el)}.")


def entered_shift_caption(offs, el):
    """Dasselbe als Zusatz der Unterschrift (HTML); offs: Werte der gezeigten Messungen."""
    from elucida.si.lines import chem_html
    fc = "Fc<sup>0/+</sup>"
    offs = sorted({round(v, 4) for v in offs})
    if len(offs) != 1:
        return f"potentials shifted to the {fc} scale with entered values"
    return (f"potentials shifted by {volts(-offs[0])} V to the {fc} scale (entered E<sub>1/2</sub>({fc}) = {volts(offs[0])} V vs. "
            f"{chem_html(electrode(el))})")
