"""elucida/tabs/excited.py - Endenergie einer TD-DFT/CIS-Rechnung: zu welchem Zustand sie gehört.

ORCA gibt als „FINAL SINGLE POINT ENERGY“ E(SCF) + ΔE des gewählten Zustands aus (ohne Angabe Zustand 1), auch bei einem
einfachen Einzelpunkt mit `%tddft nroots n`. `formats.calc` erkennt das an den gedruckten Zahlen (`c["excited"]`), hier stehen
die Texte dazu. Kein Wert wird geändert. Spin-Flip: Zustand 1 ist der tiefste Zustand, keine Anregung aus dem Grundzustand."""
from __future__ import annotations

from elucida.app.i18n import T
from elucida.tabs import xray as XRAY


def state(c):
    """Angabe zum Zustand der Endenergie oder None. Multireferenz-Stufen nennen ihren Zustand selbst."""
    return None if not c or c.get("mr_level") else c.get("excited")


def _kind(x):
    return x["kind"] if x["clear"] else "unclear"


def tag(x):
    """Kurz in der Sprache der Oberfläche: „angeregter Zustand 1“."""
    return T("exc_tag_" + _kind(x), n=x["root"])


def tag_en(x):
    return {"td": "excited state {}", "soc": "excited state {} with spin-orbit coupling", "sf": "spin-flip state {}",
            "unclear": "state not identified"}[_kind(x)].format(x["root"])


def named(name, c):
    """Name der Struktur, mit dem Zustand dahinter, wenn die Energie nicht die des Grundzustands ist."""
    x = state(c)
    return T("exc_row", name=name, tag=tag(x)) if x else name


def warning(c):
    """Meldung im DFT-Tab oder ""."""
    x = state(c)
    return T("exc_w_" + _kind(x), n=x["root"], e=XRAY.minus(x["e_scf"])) if x else ""


def sentence(c, name=""):
    """Satz für SI-Block und Energietabelle (englisch, Markup) oder ""."""
    x = state(c)
    if not x:
        return ""
    th = c.get("thermo") or {}
    q = ["*E*_{el}"] + [f"*{k}*" for k in ("H", "G") if th.get(k)]
    what = (", ".join(q[:-1]) + " and " + q[-1] if len(q) > 1 else q[0]) + (f" of {XRAY.esc_markup(name)}" if name else "")
    verb = "refer" if len(q) > 1 else "refers"
    if not x["clear"]:
        return f"The calculation includes TD-DFT/CIS states; the state to which {what} {verb} could not be identified."
    e = f"{XRAY.minus(x['e_scf'])} E_{{h}}"
    if x["kind"] == "sf":
        return (f"{what} {verb} to state {x['root']} of a spin-flip TD-DFT/CIS calculation (state 1 is its lowest state); "
                f"SCF energy of the reference state: {e}.")
    soc = " with spin–orbit coupling" if x["kind"] == "soc" else ""
    return (f"{what} {verb} to excited state {x['root']} of a TD-DFT/CIS calculation{soc}, not to the ground state; "
            f"SCF energy of the ground state: {e}.")


def plain(markup):
    """Satz als Text in der Schreibweise des SI-Blocks („E_el“, „Eh“)."""
    return XRAY.to_plain(markup.replace("*E*_{el}", "E\\_el").replace("E_{h}", "Eh"))


def table_note(items):
    """Sätze unter der Energietabelle; items = [(Name, Rechnung)]."""
    return "".join(" " + sentence(c, n) for n, c in items if state(c))


def used(rows):
    """[(Stufe, Zustand oder None)] der elektronischen Energien eines Energieprofils: Einzelpunkt, sonst die Opt-Rechnung. (Liegt
    nur die Opt-Rechnung im angeregten Zustand, hebt sich ihre Energie in G − E_el auf.)"""
    from elucida.tabs.dft_pages import calcs_of, label_plain
    out = []
    for r in rows:
        for p in calcs_of(r):
            name = label_plain(r["label"])
            if p.get("name") and p.get("opt") is not r.get("opt"):                 # weiteres Konformer der Stufe
                name += f" / {p['name']}"
            out.append((name, state(p["sp"] or p["opt"])))
    return out


def profile_note(rows):
    """Hinweis unter dem Energieprofil oder ""."""
    got = used(rows)
    names = list(dict.fromkeys(f"{n} ({tag(x)})" for n, x in got if x))
    if not names:
        return ""
    return T("exc_profile", names=", ".join(names)) + (" " + T("exc_mixed") if any(x is None for _n, x in got) else "")


def profile_sentence(rows):
    """Satz im Methodentext des Profils (englisch, HTML) oder ""."""
    import html
    names = list(dict.fromkeys(f"{html.escape(n)}: {tag_en(x)}" for n, x in used(rows) if x))
    return f" The electronic energies of the following species come from TD-DFT/CIS calculations ({'; '.join(names)})." if names else ""
