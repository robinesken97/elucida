"""elucida/tabs/dft.py - DFT-Geometrien (xyz): Ansicht wie im X-Ray-Tab, Atome per Klick umnummerieren, xyz speichern.

xyz:   Atomzahl, Kommentarzeile, je Atom „El x y z“ (Symbol, Label wie „C12“ oder Ordnungszahl); mehrere Bilder
       hintereinander (ORCA-Trajektorie) werden alle gelesen, gezeigt wird das letzte. Beim Speichern bleiben die
       Atomzeilen Zeichen für Zeichen erhalten (nur umsortiert, keine Rundung); die Reihenfolge gilt für alle Bilder.
Bindungen: kovalente Radien wie im X-Ray-Tab (d < r1 + r2 + 0.45 Å, keine H–H).
Nummerierung: `order` = Atomindizes der Datei in der aktuellen Reihenfolge (None = wie in der Datei). Angeklickte
       Atome kommen der Reihe nach nach vorn, der Rest behält seine Reihenfolge (wahlweise H direkt hinter ihrem Atom).
"""
from __future__ import annotations

import contextlib
import json
import re
import uuid
from pathlib import Path

import numpy as np

from elucida.core import orbitals as ORB
from elucida.tabs import xray as XRAY
from elucida.tabs import dft_acid as ACID
from elucida.tabs import dft_orbpanel as ORP
from elucida.tabs import dft_pages as PAGES
from elucida.tabs import excited as EXC
from elucida.tabs import level_texts as LT
from elucida.formats.elements import element_of
from elucida.app import jobs as JOBS
from elucida.app.i18n import T
from elucida.formats.calc import (parse_xyz, read_text, read_xyz, is_orca, is_gaussian, parse_orca, parse_gaussian, read_calc, is_xyz, is_calc, ELEMENTS, ORCA_THERMO, ORCA_CHECKED, decode)  # noqa: E402,F401  (Leser in elucida/formats)

H_ELS = ("H", "D")


# ---------------------------------------------------------------------------- xyz lesen/schreiben


# ---------------------------------------------------------------------------- Rechnungen (ORCA 6, Gaussian)


def calc_frame(c, comment="", partner=None):
    """Geometrie einer Rechnung als xyz-Bild (Zeilen wie in der Ausgabe). partner = gleichnamige xyz neben der Ausgabe
    (ORCA schreibt sie mit 14 statt 6 Nachkommastellen): ihre Zeilen gelten, wenn Elemente und Koordinaten
    (± 1e-4 Å) zur letzten Geometrie der Ausgabe passen – sonst (z. B. Startgeometrie) wird sie ignoriert.
    -> (Bild, Partner benutzt)"""
    rows = c["geometry"]
    fr = dict(comment=comment, lines=[r[0] for r in rows], els=[element_of(r[1][0], r[1][0]) for r in rows],
              xyz=np.array([[float(v) for v in r[1][1:4]] for r in rows], float))
    if partner is not None and Path(partner).is_file():
        try:
            px = read_xyz(partner)[-1]
        except ValueError:
            return fr, False
        if px["els"] == fr["els"] and np.abs(px["xyz"] - fr["xyz"]).max() < 1e-4:
            return dict(fr, lines=px["lines"], xyz=px["xyz"]), True
    return fr, False


def imaginary(c):
    return [f for f in (c.get("freqs") or []) if float(f) < 0]


def calc_warnings(c):
    """Hinweise für die Anzeige (nicht für den SI-Text)."""
    w = []
    if EXC.warning(c):
        w.append(EXC.warning(c))
    if not c["normal"]:
        w.append(T("dft_w_abnormal"))
    if c["opt_requested"] and not c["opt_converged"]:
        w.append(T("dft_w_not_converged"))
    elif c["opt_converged"] and any(r[3] == "NO" for r in c["conv"]):
        w.append(T("dft_w_partly"))
    if not c["opt_requested"]:
        w.append(T("dft_w_no_opt"))
    if c["program"] == "ORCA" and not c["version"].startswith(ORCA_CHECKED):
        w.append(T("dft_w_orca_version", v=c["version"] or "?"))
    if c.get("mr_unread"):
        w.append(T("o7_w_mr_part" if c.get("multireference") else "o7_w_mr", v=c["version"] or "?"))
    if c.get("moist") is not None:
        w.append(T("o7_w_moist", c=" + ".join(c["moist"]) or "?"))
    if c.get("early_hessian"):
        w.append(T("dft_w_early_hess"))
    elif c["freq_requested"] and not c["freqs"]:
        w.append(T("dft_w_no_freq"))
    im = imaginary(c)
    if im:
        w.append(T("dft_w_imag", n=len(im), v=", ".join(XRAY.minus(f) for f in im)))
    if c["freqs"] and not c["thermo"].get("G"):
        w.append(T("dft_w_no_thermo"))
    return w


def calc_notes(c):
    """Hinweise ohne Fehler (Solvatationsmodell): Hinweisfarbe statt Warnrot (unslop #10)."""
    s, ms = c.get("solvation"), EXC.broken(c)
    return ([T("bs_note", ms=ms, m=c["mult"])] if ms else []) + \
        ([T("dft_w_solv_smd" if s["model"] == "SMD" else "dft_w_solv_cpcm")] if s else []) + \
        ([LT.temps_note(c)] if LT.temps_note(c) else [])


CONV_NAMES = {"Energy change": "Energy change", "RMS gradient": "RMS gradient", "MAX gradient": "Max. gradient",
              "RMS step": "RMS step", "MAX step": "Max. step", "Maximum Force": "Max. force", "RMS Force": "RMS force",
              "Maximum Displacement": "Max. displacement", "RMS Displacement": "RMS displacement"}


SI_DEFAULTS = dict(method="each", conv=True, freq=True, zpe=False)
METHOD_MODES = ("each", "top", "off")            # Methode je Struktur / einmal oben („Computational details“) / gar nicht


def method_mode(v):
    """Gespeicherter Wert -> Modus (frühere Fassung: True/False)."""
    return "each" if v is True else "off" if v is False else v if v in METHOD_MODES else "each"


def method_line(c):
    prog = c["program"] + (f" {c['version']}" if c["version"] else "")
    return prog, " ".join(c["keywords"])


def computational_details(items):
    """items = [(Name, Rechnung)] -> [(Klartext, HTML)]: je verschiedener Eingabezeile ein Absatz; bei mehreren
    Methoden mit den Strukturen dahinter (wie „Sample Input Files“ in der SI, aber ohne Platzhalter)."""
    import html as _h
    groups = {}
    for name, c in items:
        if c["keywords"]:
            groups.setdefault(method_line(c), []).append(name)
    out = []
    for (prog, kw), names in groups.items():
        t = f"{prog}: {kw}"
        h = f"{_h.escape(prog)}: {_h.escape(kw)}"
        if len(groups) > 1:
            t += f" ({', '.join(names)})"
            h += f" ({_h.escape(', '.join(names))})"
        elif len(names) > 1:
            t, h = "All calculations: " + t, "All calculations: " + h
        out.append((t, h))
    return out


def pg_html(pg):
    """Punktgruppe mit tiefgestelltem Rest: C2h -> C<sub>2h</sub> (Gaussian schreibt C2H)."""
    pg = (pg or "").strip()
    return f"{pg[0].upper()}<sub>{pg[1:].lower()}</sub>" if len(pg) > 1 else pg


def mono_lines(lines):
    """Koordinatenzeilen für Festbreitenschrift: gemeinsamen Einzug entfernen, sonst unverändert."""
    lines = [ln.rstrip() for ln in lines]
    ind = min((len(ln) - len(ln.lstrip()) for ln in lines if ln.strip()), default=0)
    return [ln[ind:] for ln in lines]


def si_parts(c, name, coord_lines, opts=None):
    """SI-Block (englisch, Aufbau wie die SI der Gruppe): Name, Abbildung, „Charge/Multiplicity/Point group“,
    wahlweise Methode/Konvergenz/Frequenzen, Koordinaten (Festbreite, Zeilen unverändert), Energietabelle.
    -> dict(name, fields, extra=[(Klartext, HTML)], conv, conv_at, coords=[Zeilen], energies=(Köpfe, Werte))"""
    import html as _h
    o = dict(SI_DEFAULTS, **(opts or {}))
    o["method"] = method_mode(o["method"])
    mi = XRAY.minus
    f_pl, f_ht = [], []
    if c["charge"] is not None:
        f_pl.append(f"Charge: {mi(str(c['charge']))}")
    if EXC.broken(c):                                     # nicht die Multiplizität des High-Spin-Starts
        f_pl.append("Broken symmetry")
    elif c["mult"] is not None:
        f_pl.append(f"Multiplicity: {c['mult']}")
    f_ht = [_h.escape(x) for x in f_pl]
    if c.get("point_group"):
        f_pl.append(f"Point group: {c['point_group']}")
        f_ht.append(f"Point group: <i>{pg_html(c['point_group'])}</i>")
    extra, conv_at = [], 0
    s = c.get("solvation")
    if o["method"] == "each":
        prog, kw = method_line(c)
        if kw:
            extra.append((f"{prog}: {kw}", f"{_h.escape(prog)}: {_h.escape(kw)}"))
        if s:
            bits = [x for x in (s["solvent"].lower() if s["solvent"] else "",
                                f"ε = {s['eps']}" if s["eps"] else "") if x]
            t = f"Solvation: {s['model']}" + (f" ({', '.join(bits)})" if bits else "") + "."
            extra.append((t, _h.escape(t)))
    if o["conv"] and c["opt_requested"]:
        # nicht konvergiert: nur Hinweis in der Anzeige, im SI-Text neutral die letzte Tabelle
        t = "Geometry optimization converged (final cycle):" if c["opt_converged"] and c["conv"] else \
            "Geometry optimization converged." if c["opt_converged"] else \
            "Final geometry optimization cycle:" if c["conv"] else ""
        if t:
            extra.append((t, _h.escape(t)))
    conv_at = len(extra)                                   # Konvergenztabelle direkt unter dieser Zeile
    th = c["thermo"]
    if o["freq"] and c["freqs"]:                          # leerer Block (abgebrochen): keine Aussage
        im = imaginary(c)
        if not im:
            t = "Frequency calculation: no imaginary frequencies."
        else:
            t = (f"Frequency calculation: {len(im)} imaginary frequenc{'y' if len(im) == 1 else 'ies'} "
                 f"({', '.join(mi(f) for f in im)} cm-1).")
        if th.get("G") and th.get("T"):
            t = t[:-1] + f"; thermochemistry at {th['T']} K" + (f" and {th['P']} atm" if th.get("P") else "") + \
                (" (quasi-RRHO)" if th.get("qrrho") else "") + "."
        extra.append((t, _h.escape(t).replace("cm-1", "cm<sup>-1</sup>")))
        if t := LT.thermo_sentence([th]):                 # Parameter, soweit gedruckt, Skalierung
            extra.append((t, LT.html(_h.escape(t))))
    if o["method"] != "off" and s and s.get("e_diel"):
        t = f"{s['model'] if s['model'] == 'CPCM' else 'CPCM/SMD'} dielectric energy (included in E_el): " \
            f"{mi(s['e_diel'])} Eh"
        if s.get("e_cds"):
            t += f"; SMD cavity/dispersion term: {mi(s['e_cds'])} Eh"
        extra.append((t + ".", _h.escape(t).replace("Eh", "E<sub>h</sub>").replace("E_el", "<i>E</i><sub>el</sub>") + "."))
    if t := EXC.spin_sentence(c):                          # <S²> offenschaliger Rechnungen, Broken Symmetry
        extra.append((EXC.plain(t), XRAY.to_html(t)))
    if t := EXC.sentence(c):                               # Energie eines angeregten Zustands
        extra.append((EXC.plain(t), XRAY.to_html(t)))
    conv = (["Item", "Value", "Threshold", "Conv."],
            [[CONV_NAMES.get(r[0], r[0]), mi(r[1]), r[2], r[3].lower()] for r in c["conv"]]) \
        if o["conv"] and c["conv"] else None
    e_el = th.get("E_el") or c["energy"]
    cols = [(k, v) for k, v in (("E_el", e_el), ("ZPE", th.get("ZPE") if o["zpe"] else None), ("H", th.get("H")),
                                ("G", th.get("G"))) if v]
    energies = None
    if cols:
        head = {"E_el": ("*E*_{el} [E_{h}]", "E_el [Eh]"), "ZPE": ("ZPE [E_{h}]", "ZPE [Eh]"),
                "H": ("*H* [E_{h}]", "H [Eh]"), "G": ("*G* [E_{h}]", "G [Eh]")}
        energies = ([head[k][0] for k, _ in cols], [head[k][1] for k, _ in cols], [mi(v) for _, v in cols])
    return dict(name=name, fields=(f_pl, f_ht), extra=extra, conv=conv, conv_at=conv_at,
                coords=[mi(ln) for ln in mono_lines(coord_lines)], energies=energies)


def si_plain(p):
    """SI-Block als Text (Tabellen mit Tabulatoren, lassen sich in Word in eine Tabelle umwandeln)."""
    k = p["conv_at"]
    out = [p["name"], "\t".join(p["fields"][0])] + [pl for pl, _ in p["extra"][:k]]
    if p["conv"]:
        out += ["\t".join(p["conv"][0])] + ["\t".join(r) for r in p["conv"][1]]
    out += [pl for pl, _ in p["extra"][k:]] + [""] + p["coords"]
    if p["energies"]:
        out += ["", "\t".join(p["energies"][1]), "\t".join(p["energies"][2])]
    return "\n".join(out)


def si_html(p, view=False):
    """SI-Block als HTML. `view`: Anzeige in der App mit Tabellen im Stil aller Tabellen (`XRAY.table_view_html`,
    Nutzerwunsch 2026-11-13: einheitliche Tabellen, die Vorschau muss nicht wie die SI aussehen); ohne `view` die
    schlichte Form für die Zwischenablage."""
    import html as _h

    def table(head, rows, raw_head=False):
        return ("<table cellspacing='0' cellpadding='2'><tr>" +
                "".join(f"<th>{h if raw_head else _h.escape(h)}</th>" for h in head) + "</tr>" +
                "".join("<tr>" + "".join(f"<td align='right'>{_h.escape(v)}</td>" for v in r) + "</tr>"
                        for r in rows) + "</table>")
    k = p["conv_at"]
    out = [f"<p><b>{_h.escape(p['name'])}</b></p>", "<p>" + "&nbsp;&nbsp;&nbsp;&nbsp;".join(p["fields"][1]) + "</p>"]
    out += [f"<p>{h}</p>" for _, h in p["extra"][:k]]
    if p["conv"]:
        out.append(XRAY.table_view_html(*p["conv"]) if view else table(*p["conv"]))
    out += [f"<p>{h}</p>" for _, h in p["extra"][k:]]
    xyz = [ln.split() for ln in p["coords"] if ln.strip()]
    if view and xyz and all(len(r) == 4 for r in xyz):        # Anzeige: Koordinaten als Tabelle wie alle Tabellen
        out.append(XRAY.table_view_html(["Atom", "*x*", "*y*", "*z*"], xyz))
    else:
        # Festbreite wie im Word-Export (Courier New): die Spalten der Koordinaten stehen nur so untereinander
        out.append("<pre style=\"font-family: 'Courier New', monospace; font-size: 9pt\">" +
                   _h.escape("\n".join(p["coords"])) + "</pre>")
    if p["energies"]:
        out.append(XRAY.table_view_html(p["energies"][0], [p["energies"][2]]) if view else
                   table([XRAY.to_html(h) for h in p["energies"][0]], [p["energies"][2]], raw_head=True))
    return "".join(out)


# ---------------------------------------------------------------------------- Pflichtangaben (ACS, Org. Lett., Angew.)
DASH = "–"                                        # Wert steht nicht in der Ausgabe
# Kopf der Energietabelle: (Markup für Word, Text für App/CSV)
SI_TABLE_HEAD = (("Structure", "Structure"), ("*N*_{imag}", "N_imag"), ("*E*_{el} [E_{h}]", "E_el [Eh]"),
                 ("*E*_{nuc} [E_{h}]", "E_nuc [Eh]"), ("*H* [E_{h}]", "H [Eh]"), ("*G* [E_{h}]", "G [Eh]"),
                 ("*H*_{corr} [E_{h}]", "H_corr [Eh]"), ("−*TS* [E_{h}]", "−TS [Eh]"))
SI_TABLE_CAPTION = ("Electronic energies, nuclear repulsion energies, enthalpies, free energies and thermal "
                    "corrections (Hartree) and number of imaginary frequencies of the computed structures")
SI_TABLE_NOTE = ("Values as printed in the output; – = not given in the output. *H*_{corr}: thermal correction to "
                 "the enthalpy; −*TS*: entropy correction to the free energy.")
# ORCA druckt H − E_el nicht („Thermal Enthalpy correction“ = kB·T, geprüft an echten ORCA-6-Opt+Freq-Ausgaben)
SI_TABLE_NOTE_ORCA = " ORCA prints no *H*_{corr}; its “thermal enthalpy correction” is only *k*_{B}*T*."
INPUT_EXT = (".inp", ".gjf", ".com")              # Eingabedateien neben der Ausgabe (gleicher Name)


def si_energy(c, mr=False):
    """E(el) der Energietabelle (dieselbe Zahl wie im SI-Block) oder None; Multireferenz: der allgemeine letzte
    Einzelpunkt bezeichnet keinen Zustand, deshalb keiner (wie `si_of`)."""
    return None if mr else (c["thermo"].get("E_el") or c["energy"])


def si_table_row(name, c, mr=False):
    """Zeile der Energietabelle: Werte als Text wie in der Ausgabe (echtes Minus), fehlende als Strich. −TS: ORCA
    „Total entropy correction“, sonst das Vorzeichen des gedruckten „Final entropy term“ (TS) umgekehrt; Gaussian
    druckt −TS nicht in Hartree (Strich). Kernabstoßung nur, wenn gedruckt – nie berechnet."""
    th = c["thermo"]
    ts = th.get("mTS") or (("-" + th["TS"].lstrip("+") if not th["TS"].startswith("-") else th["TS"][1:])
                           if th.get("TS") else None)
    vals = [si_energy(c, mr), c.get("nuc_rep"), None if mr else th.get("H"), None if mr else th.get("G"),
            None if mr else th.get("H_corr"), None if mr else ts]
    n_im = str(len(imaginary(c))) if c.get("freqs") else DASH
    return [name, n_im] + [XRAY.minus(v) if v else DASH for v in vals]


def empty_columns(rows):
    """Spalten (außer dem Namen), die in keiner Zeile einen Wert haben: in App und Word weglassen (nur ORCA: keine
    H-Korrektur; nur Gaussian: kein −TS). Die CSV behält alle Spalten (festes Schema)."""
    return [j for j in range(1, len(SI_TABLE_HEAD)) if rows and all(r[j] == DASH for r in rows)]


def si_table_note(rows, prog, items=()):
    """Notiz unter der Energietabelle, mit items = [(Name, Rechnung)] auch zu Energien angeregter Zustände; steht in der Spalte H_corr ein „–“ einer ORCA-Rechnung, sagt sie warum."""
    orca = "ORCA" in prog and any(r[6] == DASH for r in rows) and 6 not in empty_columns(rows)
    return SI_TABLE_NOTE + (SI_TABLE_NOTE_ORCA if orca else "") + EXC.table_note(items)


def program_note(items):
    """items = [(Name, Rechnung)] -> „Program: ORCA 6.1.1.“ bzw. je Programm mit den Strukturen (ACS: Version
    verlangt; das Rechenprogramm, nie Elucida)."""
    groups = {}
    for name, c in items:
        groups.setdefault(method_line(c)[0], []).append(name)
    if len(groups) == 1:
        return f"Program: {next(iter(groups))}."
    return "Programs: " + "; ".join(f"{p} ({', '.join(n)})" for p, n in groups.items()) + "."


def input_files(p):
    """Eingabedateien mit demselben Namen neben einer Ausgabe (.inp/.gjf/.com), nur vorhandene."""
    p = Path(p)
    return [p.with_suffix(x) for x in INPUT_EXT if p.suffix.lower() in (".out", ".log") and p.with_suffix(x).is_file()]


def collection_text(items):
    """items = [(Name, Bild, Reihenfolge, E_el oder None)] -> EINE xyz-Datei mit allen Strukturen hintereinander
    (ACS/Org. Lett.: maschinenlesbar in einer Datei): Atomzahl, Kommentar „Name  E_el = … Eh“, je Atom „El x y z“
    in Å; Ziffern wie in der Ausgabe (keine Rundung), ASCII-Minus für Leseprogramme."""
    out = []
    for name, fr, order, e, *state in items:              # state: Zustand, wenn E_el nicht die des Grundzustands ist
        out += [str(len(order)), " ".join(str(name).split()) + (f"  E_el = {e} Eh" if e else "") + "".join(f" ({s})" for s in state if s and e)]
        for k in order:
            x, y, z = fr["lines"][k].split()[1:4]
            out.append(f"{fr['els'][k]:<2s} {x:>18s} {y:>18s} {z:>18s}")
    return "\n".join(out) + "\n"


def frames_from_file(p):
    """Geometrie einer Datei ohne Tab (Datenpaket): xyz oder Rechnung, sonst None (Cube/Molden hängen an einer
    Geometrie des Tabs)."""
    p = Path(p)
    if p.suffix.lower() == ".xyz":
        return read_xyz(p), None
    if p.suffix.lower() in (".out", ".log"):
        c = read_calc(p)
        return [calc_frame(c, p.stem, p.with_suffix(".xyz"))[0]], c
    return None, None


def collection_from_state(st, root=None):
    """Sammel-xyz aus dem Zustand des DFT-Tabs (Datenpaket) -> Text oder "" ohne Geometrie. Gleiche Zeilen wie
    `DFTTab.structure_items` für xyz- und Rechnungseinträge."""
    items = []
    for e in st.get("entries") or []:
        p = Path(e.get("file") or "")
        if root is not None and not p.is_absolute():
            p = Path(root) / p
        if not p.is_file():
            continue
        try:
            frames, c = frames_from_file(p)
        except Exception:
            continue
        if not frames:
            continue
        n = len(frames[-1]["els"])
        o = e.get("order")
        order = list(o) if o and sorted(o) == list(range(n)) else list(range(n))
        mr = bool(c and c.get("multireference"))
        items.append((e.get("name") or p.stem, frames[-1], order, si_energy(c, mr) if c else None,
                      EXC.label_en(c)))
    return collection_text(items) if items else ""


def write_xyz(path, frames, order=None):
    """Alle Bilder in der Reihenfolge order (Atomindizes der Datei) schreiben; Zeilen unverändert."""
    n = len(frames[0]["lines"])
    order = list(range(n)) if order is None else list(order)
    if sorted(order) != list(range(n)):
        raise ValueError("order is not a permutation of the atoms")
    out = []
    for f in frames:
        out += [str(n), f["comment"]] + [f["lines"][k] for k in order]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(out) + "\n")
    return path


# ---------------------------------------------------------------------------- Modell
def bonds_of(els, xyz, chunk=400):
    """Bindungen aus kovalenten Radien (wie X-Ray): [(i, j)] mit i < j."""
    xyz = np.asarray(xyz, float)
    rad = np.array([XRAY.COV.get(e, 1.5) for e in els])
    isH = np.array([e in H_ELS for e in els])
    out = []
    for s in range(0, len(els), chunk):                  # zeilenweise in Blöcken: Speicher bleibt klein
        d = np.linalg.norm(xyz[s:s + chunk, None, :] - xyz[None, :, :], axis=2)
        cut = rad[s:s + chunk, None] + rad[None, :] + XRAY.BOND_TOL
        hit = (d > 0.4) & (d < cut) & ~(isH[s:s + chunk, None] & isH[None, :])
        for a, b in np.argwhere(hit):
            if s + a < b:
                out.append((int(s + a), int(b)))
    return out


class XyzMolecule(XRAY.Molecule):
    """Molekül aus einer xyz-Geometrie mit der Schnittstelle von X-Ray (XrayFigure, default_view, Fragmente).
    Atomindex = Index in der Datei, Schlüssel „a<Index>“ bleibt beim Umnummerieren gleich."""

    def __init__(self, els, xyz, bonds, labels, uiso=0.0264):
        self.S, self.truncated, self.ops = None, False, {}
        self.atoms = [dict(asu=i, label=labels[i], el=e, xyz=np.asarray(xyz[i], float), U=None, uiso=uiso, part=0,
                           generated=False, sym="", opkey="", key=f"a{i}") for i, e in enumerate(els)]
        self.bonds = sorted(bonds)
        self._fragments()


def renumber(order, picked, els=None, nbrs=None):
    """Neue Reihenfolge: angeklickte Atome (Dateiindizes) zuerst, Rest in der bisherigen Reihenfolge. Mit nbrs
    (Nachbarn je Atom): erst alle übrigen Schweratome, dann die nicht angeklickten H nach ihrem Atom geordnet – die
    angeklickten Atome behalten die Nummern der Klickreihenfolge (wie C1, C2 … mit H1A, H1B … in der Kristallographie)."""
    order = list(order)
    inside = set(order)
    picked = [k for k in dict.fromkeys(picked) if k in inside]
    chosen = set(picked)
    rest = [k for k in order if k not in chosen]
    if nbrs is None or els is None:
        return picked + rest
    pos = {k: i for i, k in enumerate(order)}
    seq = picked + [r for r in rest if els[r] not in H_ELS]
    placed = set(seq)
    for k in list(seq):
        for h in sorted(nbrs.get(k, ()), key=pos.get):
            if els[h] in H_ELS and h not in placed:
                seq.append(h)
                placed.add(h)
    return seq + [k for k in rest if k not in placed]


# ---------------------------------------------------------------------------- Vergleichsmodus (Nummerierung übernehmen)
def _graph(els, idx, bonds):
    """RDKit-Molekül nur aus Elementen und Verknüpfung (Einfachbindungen, keine impliziten H)."""
    from rdkit import Chem
    pt = Chem.GetPeriodicTable()
    pos = {k: i for i, k in enumerate(idx)}
    rw = Chem.RWMol()
    for k in idx:
        a = Chem.Atom(pt.GetAtomicNumber(els[k]))
        a.SetNoImplicit(True)
        rw.AddAtom(a)
    for a, b in bonds:
        if a in pos and b in pos and rw.GetBondBetweenAtoms(pos[a], pos[b]) is None:
            rw.AddBond(pos[a], pos[b], Chem.BondType.SINGLE)
    m = rw.GetMol()
    m.UpdatePropertyCache(strict=False)
    Chem.FastFindRings(m)
    return m


def kabsch(P, Q):
    """Beste Überlagerung von P auf Q (n×3); Spiegelung nur bei deutlich besserer Passung (Enantiomer im Kristall)
    -> (RMSD, R, cP, cQ)."""
    cP, cQ = P.mean(axis=0), Q.mean(axis=0)
    U, _, Vt = np.linalg.svd((P - cP).T @ (Q - cQ))
    d0 = np.sign(np.linalg.det(Vt.T @ U.T)) or 1.0

    def fit(d):
        R = Vt.T @ np.diag([1.0, 1.0, d]) @ U.T
        return float(np.sqrt(np.mean(np.sum(((R @ (P - cP).T).T - (Q - cQ)) ** 2, axis=1)))), R
    # echte Drehung (det = +1); Spiegelung nur, wenn sie deutlich besser passt – bei ebenen Schweratomen passen
    # beide gleich gut, dann zählt die Drehung (sonst werden H-Atome ober- und unterhalb der Ebene vertauscht);
    # „deutlich“ = halbe Abweichung und mindestens AMBIG_TOL besser (Koordinatenrauschen ≫ 1e-3 Å)
    rp, Rp = fit(d0)
    rm, Rm = fit(-d0)
    return (rm, Rm, cP, cQ) if rm < min(0.5 * rp, rp - AMBIG_TOL) else (rp, Rp, cP, cQ)


MATCH_MAX = 20000            # Obergrenze für Zuordnungen (symmetrische Gruppen: tBu, Phenyl … vervielfachen sie)
AMBIG_TOL = 0.05             # Å: zweite Zuordnung praktisch so gut wie die beste -> als mehrdeutig warnen


def match_reference(ref, tgt):
    """Nummerierung einer Vorlage auf eine Geometrie übertragen. ref/tgt = dict(els, xyz, bonds, order, labels?).
    Schweratome über die Verknüpfung (Substruktur, sonst gemeinsamer Teil ≥ 80 %), bei mehreren Zuordnungen die mit
    der kleinsten Abweichung nach Überlagerung; H über ihr Schweratom und den Abstand nach Überlagerung.
    -> dict(order, labels, n_heavy, n_ref_heavy, n_tgt_heavy, n_h, rmsd, rmsd_alt (nächstbeste andere Zuordnung bei
    symmetrischem Bindungsnetz), ambiguous=[Vorlagen-Labels, wenn rmsd_alt ≤ rmsd + AMBIG_TOL], partial, truncated);
    ValueError, wenn nichts passt."""
    from rdkit import Chem
    from rdkit.Chem import rdFMCS
    rH = [k for k, e in enumerate(ref["els"]) if e not in H_ELS]
    tH = [k for k, e in enumerate(tgt["els"]) if e not in H_ELS]
    rg, tg = _graph(ref["els"], rH, ref["bonds"]), _graph(tgt["els"], tH, tgt["bonds"])
    small_ref = len(rH) <= len(tH)
    q, m = (rg, tg) if small_ref else (tg, rg)
    hits = m.GetSubstructMatches(q, uniquify=False, maxMatches=MATCH_MAX, useChirality=False)
    partial = False
    if hits:
        pairs = [list(zip(range(len(h)), h)) for h in hits]           # (Index in q, Index in m)
    else:
        res = rdFMCS.FindMCS([q, m], timeout=10, atomCompare=rdFMCS.AtomCompare.CompareElements,
                             bondCompare=rdFMCS.BondCompare.CompareAny, ringMatchesRingOnly=False)
        if not res.numAtoms or res.numAtoms < max(3, 0.8 * q.GetNumAtoms()):
            raise ValueError(T("dft_match_none"))
        sm = Chem.MolFromSmarts(res.smartsString)
        qm = q.GetSubstructMatch(sm)
        mm = m.GetSubstructMatches(sm, uniquify=False, maxMatches=MATCH_MAX)
        pairs = [list(zip(qm, h)) for h in mm]
        partial = True
    truncated = len(pairs) >= MATCH_MAX
    rxyz, txyz = np.asarray(ref["xyz"], float), np.asarray(tgt["xyz"], float)
    scored = []
    for pr in pairs:
        mp = {(rH[a] if small_ref else rH[b]): (tH[b] if small_ref else tH[a]) for a, b in pr}   # ref -> tgt
        rk = list(mp)
        r, R, cP, cQ = kabsch(txyz[[mp[k] for k in rk]], rxyz[rk])
        scored.append((r, mp, R, cP, cQ))
    scored.sort(key=lambda s: s[0])
    rmsd, best, R, cP, cQ = scored[0]
    # symmetrisches Bindungsnetz: nächstbeste andere Zuordnung immer melden (gewählt wird nach Geometrie)
    alt = next(((r2, mp2) for r2, mp2, *_ in scored[1:] if mp2 != best), None)
    amb = {k for r2, mp2, *_ in scored[1:] if r2 - rmsd <= AMBIG_TOL       # alle praktisch gleich guten, nicht nur
           for k in best if mp2.get(k) != best[k]}                       # die nächstbeste (unabhängige Gruppen)
    # H: je zugeordnetem Schweratom die H-Nachbarn nach Abstand (Ziel auf die Vorlage überlagert)
    def h_nbrs(g, k):
        return [j for a, b in g["bonds"] for j in ((b,) if a == k else (a,) if b == k else ())
                if g["els"][j] in H_ELS]
    t_al = (R @ (txyz - cP).T).T + cQ
    full = dict(best)
    used = set(best.values())
    for rk, tk in best.items():
        rh, th = h_nbrs(ref, rk), [j for j in h_nbrs(tgt, tk) if j not in used]
        cand = sorted((float(np.linalg.norm(t_al[j] - rxyz[i])), i, j) for i in rh for j in th)
        for _, i, j in cand:                           # gierig nach Abstand (je Atom höchstens 3–4 H)
            if i not in full and j not in used:
                full[i] = j
                used.add(j)
    ref_order = list(ref.get("order") or range(len(ref["els"])))
    new = [full[k] for k in ref_order if k in full]
    new += [k for k in (tgt.get("order") or range(len(tgt["els"]))) if k not in used]
    labels = {full[k]: ref["labels"][k] for k in full} if ref.get("labels") else {}
    rl = ref.get("labels") or {}
    return dict(order=new, labels=labels, n_heavy=len(best), n_ref_heavy=len(rH), n_tgt_heavy=len(tH),
                n_h=len(full) - len(best), rmsd=rmsd, rmsd_alt=alt[0] if alt else None, partial=partial,
                truncated=truncated,
                ambiguous=sorted((rl.get(k) or f"{ref['els'][k]}{ref_order.index(k) + 1}" for k in amb),
                                 key=lambda s: (re.sub(r"\d.*", "", s), len(s), s)))


def number_of(order, base=1):
    """Dateiindex -> angezeigte Nummer."""
    return {k: i + base for i, k in enumerate(order)}


CUBE_EXT = (".cube", ".cub")


def is_cube(path):
    return Path(path).suffix.lower() in CUBE_EXT and Path(path).is_file()


def cube_frame(c, comment=""):
    """Geometrie eines Cubes als xyz-Bild (Å, 8 Nachkommastellen; der Cube speichert Bohr mit 6 Stellen)."""
    lines = [f"{el:<2s} {x:16.8f} {y:16.8f} {z:16.8f}" for el, (x, y, z) in zip(c["els"], c["xyz"])]
    return dict(comment=comment or c["comment"].strip(), lines=lines, els=list(c["els"]), xyz=np.array(c["xyz"]))


def is_molden(path):
    """Molden-Datei (ORCA: orca_2mkl name -molden -> name.molden.input), sonst am Kopf „[Molden Format]“ erkannt."""
    p = Path(path)
    if not p.is_file():
        return False
    n = p.name.lower()
    if n.endswith(".molden") or n.endswith(".molden.input"):
        return True
    if p.suffix.lower() not in (".input", ".mold", ".txt"):
        return False
    with open(p, "rb") as fh:
        return b"[molden format]" in fh.read(400).lower()


def molden_frame(m, comment=""):
    """Geometrie einer Molden-Datei als xyz-Bild (Å)."""
    return cube_frame(dict(els=m["els"], xyz=np.asarray(m["xyz"]) * ORB.BOHR, comment=m["title"].strip()), comment)


def cube_fits(frame, c, tol=0.02):
    """Gehört der Cube zu dieser Geometrie? Gleiche Elemente in gleicher Reihenfolge, Koordinaten ± tol Å."""
    return list(frame["els"]) == list(c["els"]) and np.abs(np.asarray(frame["xyz"]) - c["xyz"]).max() < tol


def make_test_xyz(path):
    """Künstliches Molekül für den Selbsttest (Chlorethan, Bindungslängen gerundet, zwei Bilder wie eine kurze
    Trajektorie, Windows-Zeilenenden). Kein echter Datensatz."""
    atoms = [("H", 1.48, 0.0, -1.60), ("C", 0.0, 0.0, 0.0), ("Cl", 0.0, 0.0, 1.79), ("C", 1.43, 0.0, -0.51),
             ("H", -0.51, 0.89, -0.36), ("H", -0.51, -0.89, -0.36), ("H", 1.96, 0.89, -0.15),
             ("H", 1.96, -0.89, -0.15)]           # erstes Atom = H am zweiten C: Reihenfolge absichtlich „unordentlich“
    lines = []
    for title, dz in (("start geometry", 0.05), ("E -539.123456789 (test)", 0.0)):
        lines += [str(len(atoms)), title]
        lines += [f"  {el:<2s} {x:12.6f} {y:12.6f} {z + (dz if el == 'Cl' else 0.0):12.6f}" for el, x, y, z in atoms]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write("\r\n".join(lines) + "\r\n")                 # Windows-Zeilenenden wie aus ORCA unter Windows
    return Path(path)


_TEST_GEOM = [("C", "0.000000", "0.000000", "0.000000"), ("Cl", "0.000000", "0.000000", "1.790000"),
              ("C", "1.430000", "0.000000", "-0.510000"), ("H", "-0.510000", "0.890000", "-0.360000"),
              ("H", "-0.510000", "-0.890000", "-0.360000"), ("H", "1.960000", "0.890000", "-0.150000"),
              ("H", "1.960000", "-0.890000", "-0.150000"), ("H", "1.480000", "0.000000", "-1.600000")]


def make_test_orca(path):
    """Künstliche ORCA-6-Ausgabe (nur die gelesenen Abschnitte, Format wie ORCA 6.1; Zahlen erfunden) als UTF-16 mit
    CRLF wie aus der Windows-PowerShell: Opt + Freq mit CPCM, eine imaginäre Frequenz. Kein echter Datensatz."""
    geo = [f"  {el:<2s}  {x:>12s} {y:>12s} {z:>12s}" for el, x, y, z in _TEST_GEOM]
    L = ["", "                                 *****************", "                                 * O   R   C   A *",
         "                                 *****************", "", "                 Program Version 6.1.1 -  RELEASE  -",
         "", "================================================================================",
         "                                       INPUT FILE",
         "================================================================================", "NAME = test.inp",
         "|  1> %pal nprocs 4 end", "|  2> ! B3LYP D4 def2-SVP TightOpt Freq CPCM(thf)", "|  3> * xyz 0 1"]
    L += [f"|{i + 4:3d}> {g.strip()}" for i, g in enumerate(geo)]
    L += [f"|{len(geo) + 4:3d}> *", "|{0:3d}> ".format(len(geo) + 5) + "                        ****END OF INPUT****",
          "", " Total Charge           Charge          ....    0", " Multiplicity           Mult            ....    1",
          "", "CPCM SOLVATION MODEL", "--------------------", "CPCM parameters:",
          "  Epsilon                                         ...       7.5650",
          "Solvent:                                          ... TETRAHYDROFURAN", "",
          "CPCM Dielectric    :         -0.00412345678901 Eh              -0.11221 eV", "",
          "          ----------------------|Geometry convergence|-------------------------",
          "          Item                value                   Tolerance       Converged",
          "          ---------------------------------------------------------------------",
          "          Energy change      -0.0000002000            0.0000010000      YES",
          "          RMS gradient        0.0000150000            0.0000300000      YES",
          "          MAX gradient        0.0000500000            0.0001000000      YES",
          "          RMS step            0.0002000000            0.0006000000      YES",
          "          MAX step            0.0008000000            0.0010000000      YES",
          "          ---------------------------------------------------------------------", "",
          "                    ***********************HURRAY********************",
          "                    ***        THE OPTIMIZATION HAS CONVERGED     ***", "",
          "---------------------------------", "CARTESIAN COORDINATES (ANGSTROEM)",
          "---------------------------------"] + geo + ["", "-------------------------   --------------------",
                                                         "FINAL SINGLE POINT ENERGY      -539.987654321098",
                                                         "", "-----------------------", "VIBRATIONAL FREQUENCIES",
                                                         "-----------------------", ""]
    fr = ["0.00"] * 6 + ["-31.20", "245.10", "330.40", "655.70", "790.00", "980.30", "1010.50", "1080.20", "1260.30",
                         "1290.80", "1450.10", "1460.40", "1470.20", "1480.90", "3010.20", "3050.70", "3080.10",
                         "3110.60"]
    L += [f"   {i:2d}:   {v:>9s} cm**-1" + ("  ***imaginary mode***" if v.startswith("-") else "")
          for i, v in enumerate(fr)]
    L += ["", "--------------------------", "THERMOCHEMISTRY AT 298.15K", "--------------------------", "",
          "Temperature         ...   298.15 K", "Pressure            ...     1.00 atm",
          "Quasi RRHO          ...     True",
          "Electronic energy                ...   -539.98765432 Eh",
          "Zero point energy                ...      0.06543210 Eh      41.06 kcal/mol",
          "Total thermal energy                   -539.91765432 Eh",
          "Total Enthalpy                    ...   -539.91670987 Eh",
          "Point Group:  C1, Symmetry Number:   1  ",
          "Final entropy term                ...      0.03012345 Eh     18.90 kcal/mol",
          "Final Gibbs free energy         ...   -539.94683332 Eh",
          "G-E(el)                           ...      0.04082100 Eh     25.62 kcal/mol", "",
          "                             ****ORCA TERMINATED NORMALLY****"]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(b"\xff\xfe" + ("\r\n".join(L) + "\r\n").encode("utf-16-le"))
    return Path(path)


def make_test_gaussian(path):
    """Künstliche Gaussian-Ausgabe (Format nach Gaussian 16 aus dem Gedächtnis, Zahlen erfunden): Opt + Freq mit
    SCRF/SMD. Kein echter Datensatz."""
    Z = {"H": 1, "C": 6, "Cl": 17}
    L = [" Entering Gaussian System, Link 0=g16", " Gaussian 16:  ES64L-G16RevC.01  3-Jul-2019",
         " ----------------------------------------------------------------------",
         " #p B3LYP/def2SVP opt freq scrf=(smd,solvent=thf)",
         " ----------------------------------------------------------------------",
         " Charge =  0 Multiplicity = 1"]
    orient = [" " + "-" * 69, " Center     Atomic      Atomic             Coordinates (Angstroms)",
              " Number     Number       Type             X           Y           Z", " " + "-" * 69]
    orient += [f" {i + 1:6d} {Z[el]:10d} {0:11d} {x:>13s} {y:>11s} {z:>11s}" for i, (el, x, y, z) in
               enumerate(_TEST_GEOM)] + [" " + "-" * 69]
    L += ["                         Standard orientation:"] + orient
    L += [" SCF Done:  E(RB3LYP) =  -539.987000000     A.U. after   10 cycles",
          "         Item               Value     Threshold  Converged?",
          " Maximum Force            0.000012     0.000450     YES",
          " RMS     Force            0.000004     0.000300     YES",
          " Maximum Displacement     0.000210     0.001800     YES",
          " RMS     Displacement     0.000070     0.001200     YES", "    -- Stationary point found.",
          " Optimization completed.", " Full point group                 CS      NOp   2"]
    L += ["                         Standard orientation:"] + orient
    L += [" SCF Done:  E(RB3LYP) =  -539.987654321     A.U. after    1 cycles",
          " Frequencies --    245.1023               330.4012               655.7034",
          " Frequencies --    790.0011               980.3022              1010.5013",
          " Temperature   298.150 Kelvin.  Pressure   1.00000 Atm.",
          " Zero-point correction=                           0.065432 (Hartree/Particle)",
          " Sum of electronic and thermal Enthalpies=           -539.916710",
          " Sum of electronic and thermal Free Energies=        -539.946833",
          " Normal termination of Gaussian 16 at Thu Oct 22 10:00:00 2026."]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")
    return Path(path)


# ---------------------------------------------------------------------------- Tab
import matplotlib.patheffects as PE  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from matplotlib.figure import Figure as MplFigure  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,  # noqa: E402
                               QGroupBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QTextBrowser, QVBoxLayout, QWidget)

from elucida.core import uvvis as core  # noqa: E402
from elucida.app import project as PRJ  # noqa: E402
from elucida.app import removal as RM  # noqa: E402
from elucida.tabs import base as TABS  # noqa: E402
from elucida.tabs.layout_follow import follow_entries  # noqa: E402
from elucida.app import style as STYLE  # noqa: E402
from elucida.app.style import HINT_CSS, make_form  # noqa: E402

PICK_COLOR = XRAY.SEL_COLOR
OLD_COLOR = "#9a9a9a"


def export_names(names):
    """Dateinamen je Geometrie: eindeutig (gleiche Namen sonst überschrieben: _2, _3 …) und ohne Punkt (with_suffix
    schnitte „opt.1“ zu „opt“ ab)."""
    out = []
    for n in names:
        name = first = core.safe_name(n).replace(".", "_")
        k = 2
        while name in out:
            name, k = f"{first}_{k}", k + 1
        out.append(name)
    return out


class FileReader:
    """Leser des Tabs ohne Tab, für den Hintergrund: dieselben Funktionen mit eigenem Zwischenspeicher, kein Qt.
    seed: schon Gelesenes aus dem Hauptfenster (nur gelesen, nie geändert)."""

    def __init__(self, seed=(), **st):
        self.seed, self.got, self.st = dict(seed), {}, st

    def cache(self, key, fn):
        if key in self.seed:
            return self.seed[key]
        if key not in self.got:
            self.got[key] = fn()
        return self.got[key]

    def note_unreadable(self, p, ex):
        """Meldet der Tab selbst, wenn er die Datei zeigt."""


def read_all(r, p, step):
    """Alles aus der Datei p lesen, was der Tab zum Zeigen braucht (r: FileReader im Hintergrund)."""
    if isinstance(p, _Extra):
        with contextlib.suppress(Exception):                # meldet der Tab selbst
            p.read(r)
        return
    if Path(p).suffix.lower() in CUBE_EXT:
        r.cube_of(p)
    elif is_molden(p):
        r.molden_of(p)
        step(text=T("job_basis", f=Path(p).name))
        r.basis_of(p)
    else:
        r.orb_table(dict(file=p))
    step()
    last = r.frames_of(p)[-1]
    r.cache(("xyzbonds", p), lambda: bonds_of(last["els"], last["xyz"]))


class _Extra(str):
    """Datei einer Ergebnisseite mit ihrem Leser: read(FileReader)."""


def page_files(st):
    """Was der Tab neben den Strukturen liest und rechnet, als `_Extra`: Dateien von NICS, NBO und ACID, Schattierung der Kugeln."""
    from elucida.formats import aicd, calc, nbo

    def one(kind, p, parse):
        x = _Extra(p)
        x.read = lambda r: r.cache((kind, p), lambda: parse(calc.read_text(p)))
        return x
    st = st or {}
    inc, es = (st.get("acid") or {}).get("inc"), st.get("entries") or []
    out = [one("nics", p, calc.parse_nics) for p in (st.get("nics") or {}).get("files") or []]
    out += [one("nbo", f["file"], nbo.parse_nbo) for f in (st.get("nbo") or {}).get("files") or [] if f.get("file")]
    out += [one("acid_inc", inc, aicd.read_isoober)] if inc else []
    if es and (any(e.get("orbitals") for e in es) or
               XRAY.allowed_style(st.get("style", "mercury"), XRAY.DFT_STYLES, "depth") == "iboview"):       # mit Orbital immer so
        x = _Extra(es[0]["file"])
        x.read = lambda r: [ORB.ibo_sphere_layers((st.get("colors") or {}).get(el) or XRAY.default_color(el, "iboview"))
                            for el in sorted({el for e in es for el in r.frames_of(e["file"])[-1]["els"]})]
        out.append(x)
    return out


def read_ahead(r, st, step):
    """Alles lesen, was ein DFT-Tab mit diesem Zustand beim Aufbau und ersten Zeichnen braucht (Vorarbeit in Pausen, `warm`); was
    sich nicht lesen lässt, meldet der Tab selbst."""
    st = st or {}
    todo = [lambda p=p: read_all(r, p, step) for e in st.get("entries") or []
            for p in (e.get("file"), e.get("molden"), *(o.get("file") for o in e.get("orbitals") or [])) if p]
    for fn in todo + [lambda p=p: p.read(r) for p in page_files(st)]:
        step()
        with contextlib.suppress(Exception):
            fn()


def unread_files(st, cache):
    """Große Dateien (`JOBS.BIG`) eines DFT-Zustands, die noch nicht gelesen sind: der Tab läse sie beim Aufbau alle."""
    out = []
    for e in (st or {}).get("entries") or []:
        for p in [e.get("file"), e.get("molden"), *(o.get("file") for o in e.get("orbitals") or [])]:
            if not p or p in out or not Path(p).is_file() or Path(p).stat().st_size <= JOBS.BIG:
                continue
            kind = "cube" if Path(p).suffix.lower() in CUBE_EXT else "molden" if is_molden(p) else "calc"
            if (kind, p) not in cache:
                out.append(p)
    return out + page_files(st) if out else []                # gewartet wird ohnehin: dann auch der Rest nicht im Hauptthread


def new_entry(p):
    return dict(uid=uuid.uuid4().hex[:8], file=p, name=Path(p).stem, order=None, view=None, zoom=1.0,
                pan=[0.0, 0.0], layout={}, label_on={})


class DFTTab(XRAY.MeasureAlign, TABS.FigureTab):
    LINE_STYLE = False                 # Moleküle bzw. fremde Bilder: keine Linienbreiten der Stilkarte
    SI_PAGE = False                    # Bildunterschrift/SI stehen hier in eigenen Reitern
    DRAG_HINT = "drag_hint_plain"      # keine Kurven: kein Satz zur Einblendung am Mauszeiger
    STATE_KEY = "dft"
    GUIDE, GUIDE_ACTION = "dft", ("guide_add", "add_xyz")
    TEXT_OPTS = ("fonts", "axis_sizes", "labels")             # Labelgröße hat der Tab selbst
    DEFAULT_STATE = dict(size="half_a4", w_cm=16.0, h_cm=11.0, fmt={"pdf": True, "svg": True, "png": True},
                         layout={}, entries=[], current=None, show_h=True, labels=True, h_labels=True, export_labels=False,
                         label_style="el_num", zero_based=False, radius=0.25, bond_w=0.08, style="mercury",
                         h_follow=False, x_auto=True, x_min=0.0, x_max=1.0, ymax=0.0, bg="white", label_color="black", label_colors={},
                         cartoon_color=False,
                         orb_iso_mode="frac", orb_frac=ORB.ISO_FRACTION, orb_abs=ORB.ISO_ABS, orb_alpha=ORB.ORB_ALPHA,
                         orb_scheme="hue", orb_labels=True,
                         profile=PAGES.PROFILE_DEFAULT, nics=PAGES.NICS_DEFAULT,
                         acid=ACID.ACID_DEFAULT)   # Reiter Energieprofil/NICS (F4)
    # bleibt bei „Darstellung zurücksetzen“ und fehlt in Vorlagen: Nummerierung, Profil und NICS/ACID mit ihren Dateien
    # (deren Darstellung setzt reset_display einzeln zurück); NBO steht nicht in DEFAULT_STATE und gilt damit als Daten
    RESET_KEEP = ("label_style", "zero_based", "profile", "nics", "acid")
    DISPLAY_EXTRA = XRAY.XrayTab.DISPLAY_EXTRA
    # Vorlagen: Darstellung von NBO/NICS/ACID ohne Dateien, Auswahl, Tabellenschwellen und Ansicht des Moleküls
    DISPLAY_PARTS = dict(nbo=("atoms", "bonds", "dec", "els", "show_h", "h_labels", "rs_max", "color_q", "color_bo"),
                         nics=("show", "iso_pos", "iso_neg", "color_pos", "color_neg", "alpha_pos", "alpha_neg"),
                         acid=("iso", "color", "alpha", "arrows", "arrow_scale", "arrow_density", "color_shaft",
                               "color_head", "field", "color_field"))

    # Größe/Formate wie im X-Ray-Tab (keine Achsen)
    common_box = XRAY.XrayTab.common_box
    _sync_common = XRAY.XrayTab._sync_common
    collect_common = XRAY.XrayTab.collect_common

    MANY_ATOMS = 100                      # ab hier Atomlabels zunächst aus (Rechnen und Lesbarkeit)
    MEASURE_ESD = False                   # Werte aus der berechneten Geometrie (keine esd wie in einer CIF)


    def arrange(self):
        super().arrange()
        self.fold(self.group_titled("dft_numbering"), "numbering")
        self.fold(self.group_titled("dft_measure"), "measure")
        self.fold(self.group_titled("xr_align"), "align")
        # Reihenfolge: Abbildung, Auswertungen, Tabellen und Text für die SI zuletzt; Auswertungen ohne Daten erscheinen
        # nicht als Reiter (result_empty), was dann nicht passt, steht unter „Mehr ▾“ (ResultTabs)
        if not getattr(self.main, "EXPORT_TAB", False):                # nur im Reaktionspfad, siehe `show_profile_tab`
            self.to_right(self.pages.prof_group, T("dft_profile"))
        self.to_right(self.orbpanel.group, T("orp_page"))
        self.to_right(self.pages.nics_group, T("dft_nics"))
        self.to_right(self.acid_page.group, T("acid"))
        self.to_right(self.homa.page, T("homa_page"))
        self.to_right(self.nbo.page, T("nbo_tab"))                     # NBO (dft_nbo.py)
        self.to_right(self.composite.page, T("cmp_page"))
        from elucida.tabs.multireference import MultireferencePage
        self.mr_page = MultireferencePage(self)
        self.to_right(self.mr_page, T('rp_multireference'))
        self.lv.addWidget(self.mr_page.card)                 # Auswertung links, Schritt „Auswertung“
        self.mr_page.sync()
        from elucida.tabs.dft_pop import PopulationPage      # Ladungen/Spinpopulationen (eigenes Modul)
        self.pop_page = PopulationPage(self)
        self.to_right(self.pop_page, T("dft_pop_tab"))
        # P2-B5: beide Seiten gelten je Rechnung (Chip „In die SI“) – Kopfzeile nennt sie, Link zeigt die Tabelle „Strukturen“
        self.calc_heads = []
        for page in (self.mr_page, self.pop_page):
            lb = STYLE.HintLabel("")
            lb.setStyleSheet(HINT_CSS)
            lb.linkActivated.connect(self._show_structures)
            page.layout().insertWidget(0, lb)
            self.calc_heads.append(lb)
        self._sync_calc_heads()
        self.to_right(self.grp_si_tbl, T("dft_si_tbl"))
        self.to_right(self.group_titled("dft_si"), T("tab_si_text"))     # wie in den anderen Tabs (Karte: „Rechnung für die SI“)

    def result_empty(self):
        """Seiten ohne Daten (keine Reiter): Orbitalübersicht, NICS, ACID, NBO, Multireferenz, Ladungen, HOMA ohne Ringe."""
        return [(self.orbpanel.group, self.orbpanel.stack.currentIndex() == 0),
                (self.pages.nics_group, self.pages.nics_stack.currentIndex() == 0),
                (self.acid_page.group, self.acid_page.stack.currentIndex() == 0),
                (self.homa.page, self.homa.tbl.rowCount() == 0),
                (self.nbo.page, self.nbo.stack.currentIndex() == 0),
                (self.composite.page, not self.composite.eq),
                (self.mr_page, self.mr_page.choice.count() <= 1),
                (self.pop_page, self.pop_page.stack.currentIndex() == 0)]
    def __init__(self, main, state):
        self.numbering = False            # Klick-Modus „Nummerieren“ (nicht im Undo)
        self.picks = []                   # angeklickte Dateiindizes in Klickreihenfolge
        self.sel = []                     # Auswahl zum Messen/Ausrichten (Atom-Schlüssel a<Index>), nicht im Undo
        super().__init__(main, state)
        # Die Seite „Energieprofil“ bringt ihre eigene Spalte mit: solange sie offen ist, weicht die Spalte der 3D-Ansicht
        self.right_tabs.currentChanged.connect(self._profile_column)
        self.show_profile_tab()
        for stack in (self.orbpanel.stack, self.pages.nics_stack, self.acid_page.stack, self.nbo.stack, self.pop_page.stack):
            stack.currentChanged.connect(lambda *_: self.sync_result_tabs())   # Daten geladen/entfernt: Reiter folgt
        self.sync_result_tabs()

    def _profile_column(self, *_):
        self._split.widget(0).setVisible(self.right_tabs.currentWidget() is not (self.pages.profile_page() or 0))

    def show_profile_tab(self):
        """Ein Energieprofil vergleicht mehrere Verbindungen und gehört in den Reaktionspfad des Projekts (Nutzerwunsch
        2026-11-11): im DFT-Tab einer Verbindung steht der Reiter nur noch, wenn sie schon ein Profil gespeichert hat
        (nichts geht verloren, nichts wird umgeräumt)."""
        rt = getattr(self, "right_tabs", None)
        i = rt.indexOf(self.pages.profile_page()) if rt is not None and self.pages.profile_page() is not None else -1
        if i >= 0:                                           # nie mehr im DFT-Tab einer Verbindung (Nutzerwunsch): gespeicherte
            rt.removeTab(i)                                  # Profildaten bleiben in der Projektdatei, nur der Reiter fehlt
            # (herausgenommen statt verborgen: eine verborgene Seite zählt weiter zur Mindestbreite des Fensters)

    # -- Bedienelemente -------------------------------------------------------------------
    def build_controls(self):
        st = self.st
        g = QGroupBox(T("dft_structures"))
        v = QVBoxLayout(g)
        row = QHBoxLayout()
        for txt, fn in ((T("dft_add"), self.add_xyz), (T("remove"), self.remove_entry)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.tbl = QTableWidget(0, 2)
        self.tbl.setHorizontalHeaderLabels([T("dft_name"), T("dft_file")])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)   # Name und Datei gleich breit
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl.setMinimumHeight(100)
        self.tbl.itemChanged.connect(self.entry_edited)
        self.tbl.itemSelectionChanged.connect(self.entry_selected)
        v.addWidget(self.tbl)
        STYLE.hide_when_empty(self.tbl)
        self.lbl_info = STYLE.HintLabel("")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet(HINT_CSS)
        v.addWidget(self.lbl_info)
        self.btn_old_profile = QPushButton(T("rm_profile_btn"))
        self.btn_old_profile.setToolTip(T("rm_profile_tip"))
        self.btn_old_profile.clicked.connect(self.remove_profile)
        self.btn_old_profile.setVisible(self.has_old_profile())
        v.addWidget(self.btn_old_profile)
        self.lv.addWidget(g)
        self.lv.addWidget(self.orbital_box())

        # Seite „Rechnung für die SI“ wie die übrigen SI-Karten (Nutzerwunsch 2026-11-11): Optionen als Feld und Chips,
        # Platzhalter groß in der Mitte, „Kopieren“ und „Word speichern“ oben rechts auf der Titelzeile
        g = QGroupBox(T("dft_si"))
        v = QVBoxLayout(g)
        self.lbl_warn = STYLE.SciLabel("")                   # „ΔG_solv“, „E(el)“ wie im Satz
        self.lbl_warn.setWordWrap(True)
        self.lbl_warn.setStyleSheet(STYLE.WARN_CSS)
        v.addWidget(self.lbl_warn)
        self.lbl_solv = STYLE.SciLabel("")
        self.lbl_solv.setWordWrap(True)
        self.lbl_solv.setStyleSheet(STYLE.NOTE_CSS)
        v.addWidget(self.lbl_solv)
        f = STYLE.make_form()
        self.cmb_method = QComboBox()
        for k in METHOD_MODES:
            self.cmb_method.addItem(T("dft_method_" + k), k)
        self.cmb_method.setToolTip(T("dft_method_tip"))
        self.cmb_method.currentIndexChanged.connect(self.si_opts_changed)
        f.addRow(T("dft_si_with").rstrip(":"), self.cmb_method)
        self.cb_si = {}
        for k in ("conv", "freq", "zpe"):
            cb = STYLE.HeadSwitch(T("dft_si_" + k), row=True)
            cb.setChecked(self.st.get("si_" + k, SI_DEFAULTS[k]))
            cb.toggled.connect(self.si_opts_changed)
            self.cb_si[k] = cb
            f.addRow(cb)
        v.addLayout(f)
        self.txt_si = QTextBrowser()
        self.txt_si.setMinimumHeight(180)
        self.lbl_si_none = STYLE.SciLabel("", T("dft_si_hint"))     # ohne Rechnung: Platzhalter statt leerem Textfeld
        self.lbl_si_none.setWordWrap(True)
        self.si_stack = QStackedWidget()
        self.si_stack.addWidget(self.lbl_si_none)
        self.si_stack.addWidget(self.txt_si)
        v.addWidget(self.si_stack, 1)
        self.btn_si_copy = STYLE.copy_button(T("dft_si_copy_tip"))
        self.btn_si_copy.clicked.connect(self.copy_si)
        self.btn_si_word = QPushButton(T("dft_si_word"))
        self.btn_si_word.setToolTip(T("dft_si_word_tip"))
        self.btn_si_word.clicked.connect(lambda: self.save_docx())
        STYLE.card_actions(g, self.btn_si_word, self.btn_si_copy)
        self.lv.addWidget(g)

        # Pflichtangaben der Zeitschriften (ACS, Org. Lett., Angew.): Energietabelle aller Rechnungen, Programm,
        # Eingabedateien, Sammel-xyz (Reiter rechts, arrange)
        self.grp_si_tbl = QGroupBox(T("dft_si_tbl"))
        v = QVBoxLayout(self.grp_si_tbl)
        self.grp_si_tbl.setProperty("hug", True)             # wenige Zeilen: Karte so hoch wie die Tabelle
        # App (Abnahme new-views): zwei Tabellen, damit bei 1200 px nichts quer rollt – Energien, darunter Korrekturen
        # und Angaben je Rechnung (Programm/Eingabedatei nur, wenn sie sich unterscheiden); Einheit einmal im Satz
        self.tbl_si = STYLE.summary_grid([T("dft_si_col_name"), "N_imag", "E_el [Eₕ]", "H" + STYLE.QTY + " [Eₕ]",
                                          "G" + STYLE.QTY + " [Eₕ]"])   # kursiv; Einheit im Kopf wie in Word
        self.tbl_si2 = STYLE.summary_grid([T("dft_si_col_name"), "E_nuc [Eₕ]", "H_corr [Eₕ]", "−TS [Eₕ]", T("dft_si_col_prog"),
                                           T("dft_si_col_input")])
        STYLE.name_table(self.tbl_si, "energies", "Energies")             # Rohwerte (Text der Ausgabe): _energies.csv
        STYLE.name_table(self.tbl_si2, "energy_details", "Energy details")
        for t in (self.tbl_si, self.tbl_si2):
            t.elide_col = 0                                  # lange Namen gekürzt, Tooltip mit dem vollen Namen
            v.addWidget(t)
        self.tbl_si2.lead_peer, self.tbl_si.lead_follower = self.tbl_si, self.tbl_si2   # Spalte „Struktur“ fluchtet
        self.lbl_si_tbl = STYLE.SciLabel("", T("dft_si_tbl_none"))     # ohne Rechnung: Satz statt leerer Fläche
        self.lbl_si_tbl.setWordWrap(True)
        v.addWidget(self.lbl_si_tbl)
        self.lbl_si_inp = STYLE.SciLabel("")               # fehlende Eingabedateien (ACS: „required“)
        self.lbl_si_inp.setWordWrap(True)
        self.lbl_si_inp.setStyleSheet(STYLE.WARN_CSS)
        self.lbl_si_inp.setToolTip(T("dft_si_inp_tip"))
        v.addWidget(self.lbl_si_inp)
        self.btn_si_tbl_copy = STYLE.copy_button(T("dft_si_tbl_copy_tip"))
        self.btn_si_tbl_copy.clicked.connect(self.copy_si_table)
        self.btn_si_tbl_copy.setProperty("tablecopy", True)  # kopiert die Tabelle schon (HTML + TSV): kein zweiter Knopf
        self.btn_si_xyz = QPushButton(T("dft_si_xyz"))
        self.btn_si_xyz.setToolTip(T("dft_si_xyz_tip"))
        self.btn_si_xyz.clicked.connect(lambda: self.save_collection())
        STYLE.card_actions(self.grp_si_tbl, self.btn_si_xyz, self.btn_si_tbl_copy)
        self.lv.addWidget(self.grp_si_tbl)

        g = QGroupBox(T("dft_numbering"))                 # im Raster der Spalte (grafische Sichtung 2026-11-11):
        f = make_form(g)                                  # Knopfreihen gleich breit in der Wertespalte, Vorlage als Feld
        self.btn_num = QPushButton(T("dft_num_start"))
        self.btn_num.setCheckable(True)
        self.btn_num.setToolTip(T("dft_num_tip"))
        self.btn_num.toggled.connect(self.set_numbering)
        self.btn_undo_pick = QPushButton(T("dft_num_back"))
        self.btn_undo_pick.clicked.connect(self.undo_pick)
        self.btn_apply = QPushButton(T("dft_num_apply"))
        self.btn_apply.clicked.connect(self.apply_numbering)
        self.btn_num.setFixedWidth(STYLE.VALUE_W)         # einzelner Knopf: ganze Wertespalte wie die Paare darunter
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.btn_num)
        f.addRow(row)
        self.lbl_num = STYLE.HintLabel("")
        self.lbl_num.setWordWrap(True)
        f.addRow(self.lbl_num)
        row = QHBoxLayout()
        row.addWidget(self.btn_undo_pick)
        row.addWidget(self.btn_apply)
        f.addRow(row)
        self.cb_hfollow = QCheckBox(T("dft_h_follow"))
        self.cb_hfollow.setToolTip(T("dft_h_follow_tip"))
        self.cb_hfollow.setChecked(st.get("h_follow", False))
        f.addRow(self.cb_hfollow)
        self.cmb_ref = QComboBox()
        self.cmb_ref.setToolTip(T("dft_ref_tip"))
        self.btn_ref = QPushButton(T("dft_ref_apply"))
        self.btn_ref.setToolTip(T("dft_ref_apply_tip"))
        self.btn_ref.clicked.connect(self.apply_reference)
        ref_w = 100                                       # Auswahl + Knopf zusammen genau die Wertespalte
        self.cmb_ref.setFixedWidth(STYLE.VALUE_W - 8 - ref_w)
        self.btn_ref.setFixedWidth(ref_w)
        row = QHBoxLayout()
        row.setSpacing(8)
        row.addWidget(self.cmb_ref)
        row.addWidget(self.btn_ref)
        f.addRow(T("dft_ref"), row)
        self.lbl_ref = STYLE.HintLabel("")
        self.lbl_ref.setWordWrap(True)
        f.addRow(self.lbl_ref)
        row = QHBoxLayout()
        b = QPushButton(T("dft_order_reset"))
        b.setToolTip(T("dft_order_reset_tip"))
        b.clicked.connect(self.reset_order)
        row.addWidget(b)
        b = QPushButton(T("dft_save_xyz"))
        b.setToolTip(T("dft_save_xyz_tip"))
        b.clicked.connect(lambda: self.save_xyz())
        row.addWidget(b)
        f.addRow(row)
        self.lv.addWidget(g)

        g = QGroupBox(T("xr_display"))
        f = make_form(g)
        self.cmb_style = QComboBox()
        for key in XRAY.DFT_STYLES:
            self.cmb_style.addItem(T("xr_style_" + key), key)
        f.addRow(T("xr_style"), self.cmb_style)
        self.cb_ccol = QCheckBox(T("dft_cartoon_color"))      # Strichzeichnung: Kugeln in Elementfarben (Standard weiß)
        self.cb_ccol.setToolTip(T("dft_cartoon_color_tip"))
        f.addRow("", self.cb_ccol)
        self.cb_h = QCheckBox(T("xr_show_h"))
        self.cb_lab = QCheckBox(T("xr_labels"))
        self.cb_hlab = QCheckBox(T("xr_h_labels"))
        row = QHBoxLayout()
        for w_ in (self.cb_h, self.cb_lab, self.cb_hlab):
            row.addWidget(w_)
        row.addStretch(1)
        f.addRow(row)
        self.cb_explab = QCheckBox(T("dft_export_labels"))
        self.cb_explab.setToolTip(T("dft_export_labels_tip"))
        f.addRow(self.cb_explab)
        self.cb_orb_lab = QCheckBox(T("dft_orb_labels"))
        self.cb_orb_lab.setToolTip(T("dft_orb_labels_tip"))
        f.addRow(self.cb_orb_lab)
        self.cmb_lstyle = QComboBox()
        for key in ("el_num", "num", "ref"):
            self.cmb_lstyle.addItem(T("dft_lab_" + key), key)
        self.cmb_lstyle.setToolTip(T("dft_lab_ref_tip"))
        f.addRow(T("dft_label_style"), self.cmb_lstyle)
        self.cb_zero = QCheckBox(T("dft_zero_based"))
        self.cb_zero.setProperty("chip_here", True)      # gehört zum Feld darüber
        self.cb_zero.setToolTip(T("dft_zero_based_tip"))
        f.addRow(self.cb_zero)
        self.sp_rad = QDoubleSpinBox(decimals=2, minimum=0.05, maximum=0.8, singleStep=0.01, suffix=" Å")
        self.sp_rad.setToolTip(T("ball_rel_tip", std=f"{self.DEFAULT_STATE['radius']:g}"))
        f.addRow(T("dft_radius"), self.sp_rad)
        self.sp_bond = QDoubleSpinBox(decimals=2, minimum=0.02, maximum=0.4, singleStep=0.01, suffix=" Å")
        self.sp_bond.setToolTip(T("ball_rel_tip", std=f"{self.DEFAULT_STATE['bond_w']:g}"))
        f.addRow(T("xr_bond_lw"), self.sp_bond)
        self.cmb_bg = XRAY.BackgroundCombo(self.st, self.changed)
        f.addRow(T("bg_label"), self.cmb_bg)
        self.sp_lab = XRAY.label_size_spin(self.st)
        f.addRow(T("xr_label_size"), self.sp_lab)
        self.cmb_lcol = XRAY.label_color_combo(self.st, self.changed, self.elements)
        f.addRow(T("xr_label_color"), self.cmb_lcol)
        f.addRow(XRAY.reset_buttons(self))
        hint = QLabel(T("dft_mouse_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet(HINT_CSS)
        f.addRow(hint)
        self.lv.addWidget(g)
        g, _ = self.measure_box(T("dft_measure"))           # Messen und Ausrichten wie im Tab X-Ray
        self.lv.addWidget(g)
        self.lv.addWidget(self.align_box())

        for w_ in (self.sp_rad, self.sp_bond, self.sp_lab):
            w_.valueChanged.connect(self.changed)
        for w_ in (self.cmb_style, self.cmb_lstyle):
            w_.currentIndexChanged.connect(self.changed)
        for w_ in (self.cb_h, self.cb_lab, self.cb_hlab, self.cb_zero, self.cb_hfollow, self.cb_explab, self.cb_ccol,
                   self.cb_orb_lab):
            w_.toggled.connect(self.changed)
        self.pages = PAGES.DftPages(self)
        self.orbpanel = ORP.OrbitalPanelPage(self)                   # Orbitalübersicht: Bereich, Anordnung
        self.lv.addWidget(self.orbpanel.card)
        for card in (self.pages.nics_card, self.pages.nics_display,   # NICS: Dateien (Daten), Abbildung (Darstellung)
                     self.pages.nics_texts.box):                        # feste Texte des Scans (Achsentitel, Legende)
            self.lv.addWidget(card)
        self.acid_page = ACID.AcidPage(self)                         # ACID: Cube/Rechnung (Daten), Abbildung (Darstellung)
        for card in (self.acid_page.card, self.acid_page.display, self.acid_page.arrow_card):
            self.lv.addWidget(card)
        from elucida.tabs.homa_view import HomaView
        self.homa = HomaView(self, self.lv, nics=True)   # HOMA (Paket A 1.2.0), NICS derselben Geometrie daneben
        from elucida.tabs.dft_nbo import NboPage
        self.nbo = NboPage(self)                                       # NBO: Dateien (Daten), Darstellung
        from elucida.tabs.dft_composite import CompositePage
        self.composite = CompositePage(self, self.lv)                  # zusammengesetzte Energien (core/composite.py)
        for card in (self.nbo.card, self.nbo.display):
            self.lv.addWidget(card)
        self.sync_widgets()

    def orbital_box(self):
        """Karte „Orbitale“: Cube-Dateien der gewählten Geometrie, Auswahl, Isowert, Deckkraft, Farben (IboView)."""
        g = QGroupBox(T("dft_orbitals"))
        f = make_form(g)
        row = QHBoxLayout()
        for txt, tip, fn in ((T("dft_orb_add"), T("dft_orb_add_tip"), self.add_orbital),
                             (T("remove"), "", self.remove_orbital)):
            b = QPushButton(txt)
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        f.addRow(row)
        self.cmb_orb = QComboBox()
        self.cmb_orb.setToolTip(T("dft_orb_select_tip"))
        self.cmb_orb.currentIndexChanged.connect(self.orbital_selected)
        f.addRow(T("dft_orb_select"), self.cmb_orb)
        self.row_mo = QWidget()
        rm = QHBoxLayout(self.row_mo)
        rm.setContentsMargins(0, 0, 0, 0)
        self.cmb_mo = QComboBox()
        self.cmb_mo.setToolTip(T("dft_orb_mo_tip"))
        self.cmb_mo.setMaxVisibleItems(20)
        b = QPushButton(T("dft_orb_mo_add"))
        b.clicked.connect(self.add_molden_mo)
        off = QPushButton(STYLE.icon("trash", lone=True), "")
        off.setToolTip(T("rm_molden_tip"))
        off.setAccessibleName(T("rm_molden_tip"))
        off.setFixedWidth(STYLE.CONTROL_H)
        off.clicked.connect(self.remove_molden)
        rm.addWidget(self.cmb_mo, 1)
        rm.addWidget(b)
        rm.addWidget(off)
        f.addRow(T("dft_orb_mo"), self.row_mo)
        self.cmb_iso = QComboBox()                     # wie IboView „Iso Surface Settings“ (FB-20)
        for k in ("frac", "abs"):
            self.cmb_iso.addItem(T("dft_orb_iso_" + k), k)
        self.cmb_iso.setToolTip(T("dft_orb_iso_tip"))
        f.addRow(T("dft_orb_iso"), self.cmb_iso)
        from elucida.app.main_window import TrimSpin   # hier: main_window importiert die Tabs
        self.sp_iso = TrimSpin(decimals=4, minimum=0.0001, maximum=99.99, singleStep=1.0)   # „80 %“, nicht „80.0000 %“
        self.sp_iso.setToolTip(T("dft_orb_iso_tip"))
        f.addRow(T("dft_orb_thr"), self.sp_iso)
        self.sp_alpha = QDoubleSpinBox(decimals=2, minimum=0.1, maximum=1.0, singleStep=0.05)
        self.sp_alpha.setToolTip(T("dft_orb_alpha_tip"))
        f.addRow(T("dft_orb_alpha"), self.sp_alpha)
        self.cmb_scheme = QComboBox()
        for k in ORB.SCHEMES:
            self.cmb_scheme.addItem(T("dft_orb_scheme_" + k), k)
        f.addRow(T("dft_orb_scheme"), self.cmb_scheme)
        self.lbl_orb = STYLE.HintLabel("")
        self.lbl_orb.setWordWrap(True)
        self.lbl_orb.setStyleSheet(HINT_CSS)
        f.addRow(self.lbl_orb)
        self.cmb_iso.currentIndexChanged.connect(self.iso_mode_changed)
        self.sp_iso.valueChanged.connect(self.changed)
        self.sp_alpha.valueChanged.connect(self.changed)
        self.cmb_scheme.currentIndexChanged.connect(self.changed)
        return g

    def collect(self):
        mode = self.cmb_iso.currentData()
        self.st.update(orb_iso_mode=mode, orb_alpha=self.sp_alpha.value(), orb_scheme=self.cmb_scheme.currentData(),
                       orb_labels=self.cb_orb_lab.isChecked(),
                       **{"orb_frac" if mode == "frac" else "orb_abs": self.sp_iso.value()})
        if self.cb_lab.isChecked() != self.labels_on():
            self.labels_switch(self.cb_lab.isChecked())
        self.st.update(show_h=self.cb_h.isChecked(), h_labels=self.cb_hlab.isChecked(),
                       label_style=self.cmb_lstyle.currentData(), zero_based=self.cb_zero.isChecked(),
                       radius=self.sp_rad.value(), bond_w=self.sp_bond.value(), label_pt=self.sp_lab.value(), style=self.cmb_style.currentData(),
                       h_follow=self.cb_hfollow.isChecked(), export_labels=self.cb_explab.isChecked(),
                       label_color=self.cmb_lcol.value(), cartoon_color=self.cb_ccol.isChecked())
        self.cb_ccol.setVisible(self.st["style"] == "cartoon")
        self.cb_orb_lab.setVisible(self.st["style"] == "iboview" or not self.cmb_style.isEnabled())
        self.update_num_status()

    def sync_widgets(self, orbital_only=False):
        """orbital_only: nur ein anderes Orbital oder eine andere Geometrie gewählt; NICS, ACID und NBO (eigene Dateien) hängen
        nicht daran und bleiben stehen."""
        self._loading = True
        st = self.st
        self.cmb_bg.sync()
        es = self.entries()
        self.tbl.setRowCount(len(es))
        for r, e in enumerate(es):
            self.tbl.setItem(r, 0, QTableWidgetItem(e.get("name") or ""))
            it = QTableWidgetItem(Path(e["file"]).name)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.tbl.setItem(r, 1, it)
        cur = self.entry()
        if cur is not None:
            self.tbl.selectRow(es.index(cur))
        self.cmb_style.setCurrentIndex(max(0, self.cmb_style.findData(XRAY.allowed_style(st.get("style", "mercury"), XRAY.DFT_STYLES, "depth"))))
        self.cmb_lstyle.setCurrentIndex(max(0, self.cmb_lstyle.findData(st.get("label_style", "el_num"))))
        self.cb_ccol.setChecked(st.get("cartoon_color", False))
        self.cb_ccol.setVisible(XRAY.allowed_style(st.get("style", "mercury"), XRAY.DFT_STYLES, "depth") == "cartoon")
        self.cb_h.setChecked(st["show_h"])
        self.cb_lab.setChecked(self.labels_on(cur))
        self.cb_hlab.setChecked(st["h_labels"])
        self.cb_zero.setChecked(st.get("zero_based", False))
        self.cb_hfollow.setChecked(st.get("h_follow", False))
        self.cb_explab.setChecked(st.get("export_labels", False))
        self.cb_orb_lab.setChecked(st.get("orb_labels", True))
        self.cb_orb_lab.setVisible(st.get("style") == "iboview")
        for k, cb in self.cb_si.items():
            cb.setChecked(st.get("si_" + k, SI_DEFAULTS[k]))
        self.cmb_method.setCurrentIndex(max(0, self.cmb_method.findData(method_mode(st.get("si_method", "each")))))
        self.sp_rad.setValue(st.get("radius", 0.25))
        self.sp_bond.setValue(st.get("bond_w", 0.08))
        self.sp_lab.setValue(st.get("label_pt", 0.0))
        self.cmb_lcol.sync()
        self.fill_refs()
        self.sync_orbitals()
        self._loading = False
        self.update_num_status()
        self.pages.sync()
        if not orbital_only:
            self.pages.sync_nics()
            self.acid_page.sync()
            self.nbo.sync()
        else:
            for late in self.late_pages():                 # offene Seite: nur neu, wenn sich das Aussehen geändert hat
                if late.page.isVisible():
                    late.again()
        self.orbpanel.sync()
        self.pages.refresh()

    # -- Rückgängig ohne Neuaufbau ------------------------------------------------------------------------------------------
    # Was `sync_widgets(orbital_only=True)` und das Zeichnen vollständig aus dem Zustand nachziehen; jede andere Änderung baut den Tab neu
    TAKES = {"current", "size", "w_cm", "h_cm", "style", "radius", "bond_w", "label_pt", "label_style", "show_h", "h_labels", "labels",
             "zero_based", "cartoon_color", "orb_iso_mode", "orb_frac", "orb_abs", "orb_alpha", "orb_scheme", "orb_labels", "entries"}
    TAKES_ENTRY = {"view", "zoom", "pan", "layout", "label_on", "labels", "orb_cur"}

    def take_back(self, new):
        """Rückgängig/Wiederholen: unterscheidet sich der Zustand new nur in Ansicht, Auswahl und Darstellung, übernimmt ihn der
        gezeigte Tab. -> False: geht so nicht (nichts geändert), der Aufrufer baut den Tab neu auf."""
        st, gone = self.st, object()
        old = json.loads(json.dumps(st, default=str))
        diff = lambda a, b: {k for k in a.keys() | b.keys() if a.get(k, gone) != b.get(k, gone)}          # noqa: E731
        ch, was, now = diff(old, new), old.get("entries") or [], new.get("entries") or []
        if not ch or ch - self.TAKES or self.F is None or not self.isVisible() or len(was) != len(now) or \
                any(a.get("uid") != b.get("uid") or diff(a, b) - self.TAKES_ENTRY for a, b in zip(was, now)):
            return False

        def put(cur, src, keys):
            for k in keys:
                if k in src:
                    cur[k] = src[k]
                else:
                    cur.pop(k, None)
        put(st, new, ch - {"entries"})
        for e, a, b in zip(st["entries"], was, now):           # die Einträge bleiben dieselben Objekte
            put(e, b, diff(a, b))
        self.timer.stop()
        self.item_taken("current" in ch)
        self._loading = True
        self.cmb_size.setCurrentIndex(max(0, self.cmb_size.findData(st["size"])))
        self.sp_w.setValue(st["w_cm"])
        self.sp_h.setValue(st["h_cm"])
        self._sync_common()
        self._loading = False
        self.sync_widgets(orbital_only=ch <= {"current", "entries"})       # Größe und Stil gelten auch für NBO, NICS und ACID
        self.render()
        return True

    def item_taken(self, other):
        """Auswahl der Atome wie in einem neuen Tab."""
        self.sel = []
        self.update_measure()

    # -- Ergebnisseiten, die erst beim Zeigen entstehen (`late_page`) ------------------------------------------------------
    def late_pages(self):
        return [*self.nbo.late.values(), *self.pages.late.values()]

    def page_look(self):
        """Fingerabdruck dessen, was die Bilder der Ergebnisseiten außer ihren eigenen Einstellungen aus dem Tab übernehmen."""
        cfg = {k: v for k, v in self.base_cfg().items() if not k.startswith("_")}
        return repr((cfg, [self.st.get(k) for k in ("radius", "bond_w", "style", "label_pt", "cartoon_color", "bg", "text_over", "axes", "extra_labels")],
                     (getattr(self.main, "compound", None) or {}).get("name")))

    def ensure_rendered(self):
        """Auch die Ergebnisseiten: wer danach Tabellen des Tabs sucht (Excel, CSV, Word), findet sie gefüllt."""
        super().ensure_rendered()
        for late in self.late_pages():
            late.now()

    # -- Atomlabels -----------------------------------------------------------------------
    def labels_on(self, e=None):
        """An, wenn die Karte sie zeigt und diese Geometrie sie nicht zunächst ausgelassen hat (`auto_labels`)."""
        e = e or self.entry() or {}
        return bool(self.st.get("labels", True)) and e.get("labels", True)

    def labels_switch(self, on):
        """Schalter der Karte: gilt für alle Geometrien; Einschalten hebt das Auslassen der gezeigten auf."""
        self.st["labels"] = on
        e = self.entry()
        if on and e is not None and "labels" in e:
            e["labels"] = True

    def auto_labels(self, e, n):
        """Beim Laden: mit Orbital oder ab MANY_ATOMS Atomen zunächst ohne Atomlabels (nur Vorschau; der Export hat
        seinen eigenen Haken). Wer sie einmal eingeschaltet hat, behält sie."""
        if "labels" not in e and (e.get("orbitals") or n >= self.MANY_ATOMS):
            e["labels"] = False

    # -- Einträge -------------------------------------------------------------------------
    def entries(self):
        return self.st["entries"]

    def entry(self):
        es = self.entries()
        cur = self.st.get("current")
        for e in es:
            if e["uid"] == cur:
                return e
        return es[0] if es else None

    def add_xyz(self):
        if not self.main.ensure_project():
            return
        ps, _ = QFileDialog.getOpenFileNames(self, T("dft_add"), self.main.settings.value("last_dir", ""),
                                             f"{T('dft_flt')} (*.xyz *.out *.log *.cube *.cub *.molden *.input);;"
                                             f"{T('flt_all')}")
        self.open_files(ps)

    def open_files(self, ps):
        """Dateien aus Dialog oder Ablegen: kleine sofort, große im Hintergrund (`load_later`, in derselben Reihenfolge)
        -> Zahl der sofort geladenen."""
        bar, n = JOBS.of(self.main), 0
        for p in ps:
            slow = bar is not None and self.main.project_dir and (
                Path(p).stat().st_size > JOBS.BIG or any(j.key[0] == "load" for j in bar.jobs))
            if slow and Path(p).suffix.lower() != ".gbw":
                if PRJ.is_temporary(p):                       # kann gleich verschwinden: erst übernehmen
                    p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
                self.load_later(bar, p)
            else:
                self.load_xyz(p)
                n += 1
        return n

    def load_later(self, bar, p):
        """Datei im Hintergrund lesen, prüfen und in die Verbindung kopieren; danach lädt `load_xyz` wie sonst, die
        gelesenen Daten liegen schon im Zwischenspeicher. Abgelehnte oder abgebrochene Dateien werden nicht kopiert."""
        main, pdir, sub = self.main, self.main.project_dir, PRJ.data_sub(self.STATE_KEY)
        src, name = str(Path(p).resolve()), Path(p).name

        def work(step):
            r, was = FileReader(), Path(src).stat()
            read_all(r, src, step)
            step(text=T("job_copy", f=name))
            dst, now = PRJ.import_file(pdir, src, sub), Path(src).stat()
            if (was.st_size, was.st_mtime_ns) != (now.st_size, now.st_mtime_ns):    # Rechnung läuft noch: Kopie neu lesen
                return dst, {}
            return dst, {tuple(dst if q == src else q for q in key): v for key, v in r.got.items()
                         if key[0] != "calcxyz" or Path(dst).stem == Path(src).stem}         # nennt den Dateinamen

        def done(res):
            if isinstance(res, Exception):
                main.error(f"{name}: {res}")
                return
            dst, got = res
            main.extra_cache.update(got)
            main.log_import(src, dst)
            if main.dft_tab.load_xyz(dst) is not None:        # der heutige Tab (inzwischen vielleicht ersetzt)
                main.loaded_in("dft", 1)
        bar.start(("load", src), name, T("job_read", f=name), work, done)

    def load_xyz(self, p):
        """xyz oder Ausgabe einer Rechnung (ORCA 6, Gaussian); Name = Dateiname ohne Endung. Cube: Orbital."""
        if Path(p).suffix.lower() == ".gbw":
            hint = getattr(self.main, "gbw_hint", None)
            hint(p) if hint else self.main.error(T("drop_unknown", name=Path(p).name))
            return None
        if Path(p).suffix.lower() in CUBE_EXT:
            return self.load_cube(p)
        if is_molden(p):
            return self.load_molden(p)
        p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
        try:
            n = len(self.frames_of(p)[-1]["els"])
        except Exception as ex:
            self.main.error(f"{Path(p).name}: {ex}")
            return None
        e = new_entry(p)
        self.auto_labels(e, n)
        self.entries().append(e)
        self.st["current"] = e["uid"]
        self.stop_numbering()
        self.sync_widgets()
        self.render()
        return e

    # -- Orbitale (Cube) ---------------------------------------------------------------------
    def add_orbital(self):
        if not self.main.ensure_project():
            return
        ps, _ = QFileDialog.getOpenFileNames(self, T("dft_orb_add"), self.main.settings.value("last_dir", ""),
                                             f"{T('dft_orb_flt')} (*.cube *.cub *.molden *.input);;{T('flt_all')}")
        self.open_files(ps)

    def cube_of(self, p):
        return self.cache(("cube", p), lambda: ORB.read_cube(p))

    def entry_for(self, p, frame):
        """Geometrie, an die Orbitale aus p gehören: die gewählte, wenn Atome und Koordinaten passen, sonst neu."""
        e = self.entry()
        g = self.geometry(e) if e is not None else None
        if g is not None and cube_fits(g[0][-1], frame):
            return e
        if e is not None:
            self.main.statusBar().showMessage(T("dft_orb_new_entry", f=Path(p).name), 8000)
        e = dict(uid=uuid.uuid4().hex[:8], file=p, name=Path(p).name.split(".")[0], order=None, view=None,
                 zoom=1.0, pan=[0.0, 0.0], layout={}, label_on={})
        self.entries().append(e)
        self.st["current"] = e["uid"]
        return e

    def molden_of(self, p):
        return self.cache(("molden", p), lambda: dict(ORB.parse_molden(read_text(p)), natural=ORB.natural_file(p)))

    def basis_of(self, p):
        """Basis der Molden-Datei mit geprüfter Konvention (CᵀSC = 1), sonst ValueError."""
        def make():
            b = ORB.Basis(self.molden_of(p))
            err = b.setup()
            if err > ORB.Basis.MAX_ORTH_ERR:
                raise ValueError(T("dft_orb_molden_conv", err=f"{err:.1e}"))
            return b
        return self.cache(("basis", p), make)

    def load_molden(self, p):
        """Molden-Datei: alle MOs verfügbar, HOMO und LUMO werden gleich angelegt (weitere über die Liste). Bei
        gebrochenen Besetzungen (CASSCF, natürliche Orbitale) stattdessen die beiden aktiven um n = 1."""
        p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
        try:
            m = self.molden_of(p)
            self.basis_of(p)
        except Exception as ex:
            self.main.error(f"{Path(p).name}: {ex}")
            return None
        e = self.entry_for(p, molden_frame(m))
        e["molden"] = p
        orbs = e.setdefault("orbitals", [])
        tab = ORB.molden_table(m)
        spin = "" if "" in tab else "a"
        homo = max((n for n, o, _ in tab[spin] if o > 0.5), default=None)
        pair = [None if no is None else ORB.molden_index(m, no, spin) for no in (homo, None if homo is None else homo + 1)]
        act = ORB.active_mos(m)
        if act:
            pair = [min((i for i in act if act[i] >= 1), key=act.get, default=None),
                    max((i for i in act if act[i] < 1), key=act.get, default=None)]
        for i in pair:
            if i is not None and not any(it.get("mo") == i and it["file"] == p for it in orbs):
                orbs.append(dict(file=p, mo=i))
        self.auto_labels(e, len(m["els"]))
        hi = next((i for i in pair if i is not None), None)
        e["orb_cur"] = next((k for k, it in enumerate(orbs) if it["file"] == p and it.get("mo") == hi),
                            len(orbs) - 1)                       # HOMO, auch wenn er schon in der Liste war
        self.stop_numbering()
        self.sync_widgets()
        self.render()
        return e

    def add_molden_mo(self):
        """MO aus der Liste der Molden-Datei als weiteres Orbital anlegen und zeigen."""
        e = self.entry()
        i = self.cmb_mo.currentData()
        if e is None or i is None or not e.get("molden"):
            return
        orbs = e.setdefault("orbitals", [])
        k = next((k for k, it in enumerate(orbs) if it.get("mo") == i and it["file"] == e["molden"]), None)
        if k is None:
            orbs.append(dict(file=e["molden"], mo=i))
            k = len(orbs) - 1
        e["orb_cur"] = k
        self.orbital_again(e)
        self.sync_widgets(orbital_only=True)
        self.render()

    def mo_label(self, m, i):
        """Bezeichnung des i-ten MOs einer Molden-Datei: „HOMO (MO 7, −12.05 eV)“, aktives „MO 45 (n = 1.23, −8.20 eV)“,
        natürliches Orbital „MO 45 (n = 1.23)“ (`ORB.natural_file`)."""
        if "_names" not in m:                              # alle auf einmal: die Liste zeigt jedes MO der Datei
            tab, act, count, names = ORB.molden_table(m), ORB.active_mos(m), {}, []
            fronts = {} if act or m.get("natural") else {spin: ORB.frontier_names(spin, tab) for spin in tab}
            for j, mo in enumerate(m["mos"]):
                spin = mo["spin"] if "" not in tab else ""
                k = count.get(mo["spin"], 0)
                count[mo["spin"]] = k + 1
                no = tab[spin][k][0]
                fr = fronts.get(spin, {}).get(no)
                sp = {"a": " α", "b": " β"}.get(spin, "")
                en = f"{mo['energy'] * ORB.HARTREE_EV:.2f} eV".replace("-", "\u2212")
                names.append(f"MO {no}{sp} (n = {round(mo['occ'], 2) + 0.0:.2f})".replace("-", "\u2212") if m.get("natural") else
                             f"MO {no} (n = {act[j]:.2f}, {en})" if j in act else
                             f"{fr}{sp} (MO {no}{sp}, {en})" if fr else f"MO {no}{sp}, {en}")
            m["_names"] = names
        return m["_names"][i]

    def load_cube(self, p):
        """Cube an die gewählte Geometrie hängen, wenn Atome und Koordinaten passen; sonst neue Geometrie aus dem
        Cube. Mehrere Orbitale in einem Cube (Gaussian) -> je Orbital ein Eintrag."""
        p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
        try:
            c = self.cube_of(p)
        except Exception as ex:
            self.main.error(f"{Path(p).name}: {ex}")
            return None
        e = self.entry_for(p, c)
        orbs = e.setdefault("orbitals", [])
        for j in range(len(c["data"])):
            orbs.append(dict(file=p, idx=j))
        self.auto_labels(e, len(c["els"]))
        e["orb_cur"] = len(orbs) - 1
        self.stop_numbering()
        self.sync_widgets()
        self.render()
        return e

    def remove_orbital(self):
        e = self.entry()
        k = self.orb_index(e)
        return False if k is None else self.drop_orbital(e, k, min(k, len(e["orbitals"]) - 2) if len(e["orbitals"]) > 1 else None)

    def drop_orbital(self, e, k, show):
        """Orbital k entfernen und danach Orbital `show` zeigen (None: keins). Eine Cube-Datei geht mit ihrem letzten Orbital,
        eine Molden-Datei bleibt für die Liste der MOs (`remove_molden`)."""
        item = e["orbitals"][k]
        try:
            name = self.orb_name(e, item)
        except Exception:
            name = Path(item["file"]).name

        def drop():
            e["orbitals"].pop(k)
            e["orb_cur"] = show
            self.sync_widgets()
            self.render()
        return RM.remove(self, [] if "mo" in item else [item], drop, name)

    def remove_molden(self):
        """Molden-Datei der Geometrie mit allen Orbitalen daraus entfernen; die Geometrie bleibt."""
        e = self.entry()
        p = (e or {}).get("molden")
        if not p:
            return False
        orbs = e.get("orbitals") or []
        k = self.orb_index(e)
        now = orbs[k] if k is not None else None

        def drop():
            e["molden"] = None
            e["orbitals"] = [it for it in orbs if it["file"] != p]
            e["orb_cur"] = next((i for i, it in enumerate(e["orbitals"]) if it is now), None)
            self.sync_widgets()
            self.render()
        return RM.remove(self, [p] + [it for it in orbs if it["file"] == p], drop, Path(p).name)

    def has_old_profile(self):
        """Energieprofil aus einer früheren Version im Zustand einer Verbindung: ohne Reiter, aber mit seinen Dateien."""
        p = self.st.get("profile") or {}
        return getattr(self.main, "removal", None) is not None and bool(p.get("sp") or p.get("irc") or p.get("species"))

    def remove_profile(self):
        def drop(state):
            (state.get("dft") or {}).pop("profile", None)
        return RM.remove_state(self.main, drop, T("rm_profile"))

    def orb_index(self, e):
        """Index des gezeigten Orbitals der Geometrie oder None."""
        if e is None:
            return None
        k = e.get("orb_cur")
        return k if isinstance(k, int) and 0 <= k < len(e.get("orbitals") or []) else None

    def orb_table(self, e):
        """Orbitalenergien der Rechnung dieser Geometrie (ORCA/Gaussian-Ausgabe) oder {}."""
        p = e["file"] if e else None
        if not p or Path(p).suffix.lower() not in (".out", ".log") or not Path(p).exists():
            return {}
        return self.cache(("orbE", p), lambda: ORB.orbital_energies(read_text(p)))

    def orb_name(self, e, item):
        """Bezeichnung eines Orbitals: „HOMO−1 (MO 20, −9.87 eV)“, sonst MO-Nummer oder Dateiname."""
        if "mo" in item:
            return self.mo_label(self.molden_of(item["file"]), item["mo"])
        c = self.cube_of(item["file"])
        mo, spin = ORB.cube_mo(item["file"], c) if len(c["data"]) == 1 else (c["mos"][item.get("idx", 0)], "")
        tab = self.orb_table(e)
        own = mo is not None and not ORB.natural_file(item["file"])      # die Tabelle der Ausgabe gehört zu den kanonischen Orbitalen
        fr = ORB.frontier_name(mo, spin, tab) if own else None
        en = ORB.orbital_energy(mo, spin, tab) if own else None
        sp = {"a": " α", "b": " β"}.get(spin, "")
        bits = [f"MO {mo}{sp}"] if mo is not None else []
        if en is not None:
            bits.append(f"{en:.2f} eV".replace("-", "\u2212"))
        if fr:
            return fr + sp + (f" ({', '.join(bits)})" if bits else "")
        return ", ".join(bits) or Path(item["file"]).stem

    def orb_short(self, e, item):
        """Kurzname für Dateien: HOMO-1, LUMO, MO20 …"""
        n = self.orb_name(e, item).split(" (")[0].replace("\u2212", "-").replace(" α", "a").replace(" β", "b")
        return core.safe_name(n.replace(", ", "_").replace(" ", ""))

    SMALL_BASIS = 150                     # bis zu so vielen Basisfunktionen ist ein Orbital sofort gerechnet

    def orbital_waits(self, e, k):
        """Orbital k der Vorschau noch nicht gerechnet und zu groß für sofort: Molekül ohne Orbital zeigen."""
        if k is None or JOBS.of(self.main) is None:
            return False
        c, item = self.main.extra_cache, e["orbitals"][k]
        if "mo" not in item or not Path(item["file"]).exists() or self.small_basis(item["file"]):
            return False
        return ("orbvol", item["file"], "mo", item["mo"]) not in c

    def small_basis(self, p):
        b = self.main.extra_cache.get(("basis", p))
        return b is not None and b.nao <= self.SMALL_BASIS

    def bonds_wait(self, e):
        """Bindungsordnungen der Vorschau noch nicht gerechnet: Bindungen bis dahin nach Abstand."""
        mp = e.get("molden")
        return bool(JOBS.of(self.main) is not None and mp and Path(mp).exists() and not self.small_basis(mp)
                    and ("bondorders", mp) not in self.main.extra_cache)

    def compute_bonds(self, e):
        """Bindungsordnungen im Hintergrund, nach dem Orbital: sie dauern bei großen Molekülen am längsten."""
        main, bar, mp = self.main, JOBS.of(self.main), e["molden"]
        why = main.extra_cache.get(("bondstop", mp))
        if why is not None:
            self.add_note(why)
            return
        seed = {q: main.extra_cache[q] for q in (("molden", mp), ("basis", mp)) if q in main.extra_cache}

        def show():
            tab = main.dft_tab if main._built("dft") else None
            if tab is not None and tab.F is not None and tab.F.orb is not None and (tab.entry() or {}).get("molden") == mp:
                tab.render(push=False)
                self.renew_thumb(main)

        def done(res):
            if isinstance(res, Exception):
                main.extra_cache[("bondstop", mp)] = T("dft_bonds_failed", e=res)
            else:
                main.extra_cache[("bondorders", mp)] = res
            show()

        def stopped():
            main.extra_cache[("bondstop", mp)] = T("dft_bonds_stopped")
            show()
        bar.start(("bonds", mp), T("dft_bonds"), T("job_bonds"),
                  lambda step: ORB.iao_bond_orders(FileReader(seed).basis_of(mp)), done, stopped)

    def compute_orbital(self, e, k):
        """Gitter und Isowert des Orbitals im Hintergrund, danach neu zeichnen. Nach „Abbrechen“ oder einem Fehler erst
        wieder, wenn das Orbital neu gewählt wird (`("orbstop", …)` im Zwischenspeicher)."""
        main, bar, item = self.main, JOBS.of(self.main), dict(e["orbitals"][k])
        f, mo, frac = item["file"], item["mo"], float(self.st.get("orb_frac", ORB.ISO_FRACTION))
        key, stop = ("orb", f, mo), ("orbstop", f, mo)
        why = main.extra_cache.get(stop)
        if why is not None:
            self.add_note(why)
            return
        bar.drop([j for j in bar.jobs if j.key[0] == "orb" and j.key != key], quiet=True)     # schon ein anderes gewählt
        name = self.orb_name(e, item).split(" (")[0]
        seed = {q: main.extra_cache[q] for q in (("molden", f), ("basis", f)) if q in main.extra_cache}

        def work(step):
            r = FileReader(seed, orb_frac=frac)
            vol = r.orb_volume(item, step=lambda part: step(0.9 * part))
            step(0.9)
            iso = r.orb_iso(item, vol)
            r.orb_norm(item, vol)
            ORB.prepare_surface(vol, iso, lambda: step(0.95))
            r.got["isoval", self.orb_owner(item), ("frac", frac)] = iso
            return r.got

        def show():
            self.show_orbital(main, item)

        def done(res):
            if isinstance(res, Exception):
                main.extra_cache[stop] = T("dft_orb_failed", n=name, e=res)
            else:
                main.extra_cache.update(res)
            show()

        def stopped():
            main.extra_cache[stop] = T("dft_orb_stopped", n=name)
            show()
        bar.start(key, name, T("job_orb", n=name), work, done, stopped)

    @staticmethod
    def orb_owner(item):
        return (item["file"], item.get("idx", 0), item.get("mo"))

    @staticmethod
    def show_orbital(main, item):
        """Nach einer Hintergrundrechnung neu zeichnen, wenn der heutige Tab dieses Orbital noch zeigt."""
        tab = main.dft_tab if main._built("dft") else None
        e = tab.entry() if tab is not None and tab.F is not None else None
        j = tab.orb_index(e) if e else None
        if j is not None and tab.orb_owner(e["orbitals"][j]) == tab.orb_owner(item):
            tab.render(push=False)
            tab.renew_thumb(main)

    @staticmethod
    def renew_thumb(main):
        """Bild kam nach dem Speichern: Vorschaubild der Karte (Tab „Export“) mit dem nächsten Speichern neu, obwohl sich
        der Zustand nicht geändert hat."""
        main.__dict__.get("_thumb_fp", {}).pop("dft", None)
        if not any(j.key[0] == "bonds" for j in main.job_bar.jobs):    # danach kommt noch ein Bild
            main.autosave_timer.start()

    def orbital_again(self, e):
        """Orbital vom Nutzer (neu) gewählt: ein früherer Abbruch gilt nicht mehr."""
        k = self.orb_index(e)
        if k is not None:
            self.main.extra_cache.pop(("orbstop", e["orbitals"][k]["file"], e["orbitals"][k].get("mo")), None)
            self.main.extra_cache.pop(("bondstop", e.get("molden")), None)
            JOBS.iso_again(self.main, self.orb_owner(e["orbitals"][k]))

    def orb_volume(self, item, step=None):
        if "mo" in item:                                    # Molden: MO auf dem Gitter auswerten (gecacht)
            def make():
                b = self.basis_of(item["file"])
                data, origin, axes = ORB.molden_grid(b, b.m["mos"][item["mo"]]["c"], ORB.MOLDEN_SPACING, step=step)
                return ORB.Volume(data, origin, axes)
            key = ("orbvol", item["file"], "mo", item["mo"])
            vol = self.cache(key, make)
            if hasattr(self, "main"):                       # nicht im Hintergrund (eigener Zwischenspeicher)
                ORB.trim_volumes(self.main.extra_cache, key)
            return vol
        return self.cache(("orbvol", item["file"], item.get("idx", 0)),
                          lambda: ORB.Volume(self.cube_of(item["file"])["data"][item.get("idx", 0)],
                                             self.cube_of(item["file"])["origin"], self.cube_of(item["file"])["axes"]))

    def orb_iso(self, item, vol):
        st = self.st
        if st.get("orb_iso_mode", "frac") == "abs":
            return float(st.get("orb_abs", ORB.ISO_ABS))
        frac = float(st.get("orb_frac", ORB.ISO_FRACTION))
        return self.cache(("orbiso", item["file"], item.get("idx", 0), item.get("mo"), frac),
                          lambda: ORB.iso_for_fraction(vol.data, frac))

    def orb_norm(self, item, vol):
        return self.cache(("orbnorm", item["file"], item.get("idx", 0), item.get("mo")),
                          lambda: ORB.grid_norm(vol.data, vol.axes))

    def orbital_now(self, e, k):
        """Wie `orbital_opts`, für die Vorschau: Isowert und Randpunkte großer Gitter rechnet der Hintergrund, bis dahin
        bleibt die zuletzt gezeigte Fläche (oder das Molekül ohne Orbital, dann None)."""
        self._iso_late, self._iso_text = False, ""
        item = (e.get("orbitals") or [None])[k] if k is not None else None
        if item is None or JOBS.of(self.main) is None or not Path(item["file"]).exists():
            return self.orbital_opts(e, k)
        vol, st, main = self.orb_volume(item), self.st, self.main
        if vol.data.size <= JOBS.SMALL_GRID:
            return self.orbital_opts(e, k)
        if st.get("orb_iso_mode", "frac") == "abs":
            x = float(st.get("orb_abs", ORB.ISO_ABS))
            want, calc = ("abs", x), lambda: x
        else:
            x = float(st.get("orb_frac", ORB.ISO_FRACTION))
            want, calc = ("frac", x), lambda: ORB.iso_for_fraction(vol.data, x)

        def note(text):
            self._iso_text = text
            self.add_note(text)
        iso = JOBS.iso_now(main, self.orb_owner(item), self.orb_name(e, item).split(" (")[0], vol, want, calc,
                           lambda: self.show_orbital(main, item), note)
        val = main.extra_cache.get(("isoval", self.orb_owner(item), want))
        self._iso_late = iso is None or iso != val
        if not self._iso_late and want[0] == "frac":
            main.extra_cache.setdefault(("orbiso", item["file"], item.get("idx", 0), item.get("mo"), x), iso)
        return None if iso is None else self.orbital_opts(e, k, iso)

    def orbital_opts(self, e, k, iso=None):
        """Orbital k der Geometrie für XrayFigure (opts["orbital"]) oder None. iso: statt des eingestellten Isowerts
        (nur Vorschau, solange die neue Fläche noch rechnet)."""
        orbs = e.get("orbitals") or []
        if k is None or not 0 <= k < len(orbs):
            return None
        item = orbs[k]
        if not Path(item["file"]).exists():
            self.add_note(T("dft_orb_missing", f=Path(item["file"]).name))
            return None
        vol = self.orb_volume(item)
        plus, minus, alpha = ORB.orbital_colors(k, self.st.get("orb_scheme", "hue"))
        a = float(self.st.get("orb_alpha", ORB.ORB_ALPHA)) * alpha / ORB.ORB_ALPHA
        return dict(vol=vol, iso=self.orb_iso(item, vol) if iso is None else iso, plus=plus, minus=minus, alpha=min(1.0, a))

    def bond_orders(self, e):
        """IAO-Wiberg-Bindungsordnungen (≥ 0.2) aus der Molden-Datei der Geometrie wie IboView, sonst None (Cube:
        Einfachbindungen nach Abstand, wie IboView ohne Wellenfunktion)."""
        mp = (e or {}).get("molden")
        if not mp or not Path(mp).exists():
            return None
        try:
            return self.cache(("bondorders", mp), lambda: ORB.iao_bond_orders(self.basis_of(mp)))
        except Exception as ex:
            self.note_unreadable(mp, ex)
            return None

    def orbital_selected(self, _i=None):
        if self._loading:
            return
        e = self.entry()
        if e is None:
            return
        e["orb_cur"] = self.cmb_orb.currentData()
        self.orbital_again(e)
        self.sync_widgets(orbital_only=True)
        self.render()

    def iso_mode_changed(self, _i=None):
        if self._loading:
            return
        mode = self.cmb_iso.currentData()
        self.st["orb_iso_mode"] = mode
        self._loading = True
        self.sync_iso_spin()
        self._loading = False
        self.changed()

    def sync_iso_spin(self):
        frac = self.st.get("orb_iso_mode", "frac") == "frac"
        # Stellen/Bereich/Schritt wie IboView: Hauptfenster (Dichte %) bzw. „Compute Surface“ (absolut)
        self.sp_iso.setDecimals(4 if frac else 5)
        self.sp_iso.setRange(0.0001, 99.99) if frac else self.sp_iso.setRange(0.00001, 100000.0)
        self.sp_iso.setSingleStep(1.0 if frac else 0.001)
        self.sp_iso.setSuffix(" %" if frac else " a.u.")
        self.sp_iso.setValue(self.st.get("orb_frac", ORB.ISO_FRACTION) if frac else self.st.get("orb_abs", ORB.ISO_ABS))

    def sync_orbitals(self):
        """Orbital-Karte nach dem Zustand (nur innerhalb von sync_widgets)."""
        st, e = self.st, self.entry()
        self.cmb_orb.clear()
        self.cmb_orb.addItem(T("dft_orb_none"), None)
        for k, item in enumerate((e or {}).get("orbitals") or []):
            try:
                self.cmb_orb.addItem(self.orb_name(e, item), k)
            except Exception:
                self.cmb_orb.addItem(Path(item["file"]).name, k)
        k = self.orb_index(e)
        self.cmb_orb.setCurrentIndex(0 if k is None else k + 1)
        self.cmb_mo.clear()
        mp = (e or {}).get("molden")
        if mp and Path(mp).exists():
            try:
                m = self.molden_of(mp)
                for i in range(len(m["mos"])):
                    self.cmb_mo.addItem(self.mo_label(m, i), i)
                homo = max((i for i, mo in enumerate(m["mos"]) if mo["occ"] > 0.5 and mo["spin"] == "a"), default=0)
                self.cmb_mo.setCurrentIndex(homo)
            except Exception as ex:                        # sonst leere MO-Liste ohne Grund
                self.note_unreadable(mp, ex)
        self.row_mo.setVisible(self.cmb_mo.count() > 0)
        lab_ = self.row_mo.parentWidget().layout().labelForField(self.row_mo) if self.row_mo.parentWidget() else None
        if lab_ is not None:
            lab_.setVisible(self.cmb_mo.count() > 0)
        self.cmb_iso.setCurrentIndex(max(0, self.cmb_iso.findData(st.get("orb_iso_mode", "frac"))))
        self.sync_iso_spin()
        self.sp_alpha.setValue(st.get("orb_alpha", ORB.ORB_ALPHA))
        self.cmb_scheme.setCurrentIndex(max(0, self.cmb_scheme.findData(st.get("orb_scheme", "hue"))))
        self.cb_orb_lab.setVisible(k is not None or st.get("style") == "iboview")
        self.cmb_style.setEnabled(k is None)                 # mit Orbital: Atome immer wie IboView
        self.cmb_style.setToolTip(T("dft_orb_style") if k is not None else "")
        self.update_orb_info()

    def update_orb_info(self):
        e = self.entry()
        k = self.orb_index(e)
        if k is None:
            self.lbl_orb.setText(T("dft_orb_hint") if not (e or {}).get("orbitals") else "")
            return
        item = e["orbitals"][k]
        if self.orbital_waits(e, k):
            self.lbl_orb.setText(self.main.extra_cache.get(("orbstop", item["file"], item.get("mo"))) or T("dft_orb_busy"))
            return
        try:
            vol = self.orb_volume(item)
        except Exception as ex:
            self.lbl_orb.setText(str(ex))
            return
        if getattr(self, "_iso_late", False):
            self.lbl_orb.setText(self._iso_text or T("iso_busy"))
            return
        iso = self.orb_iso(item, vol)
        bits = [T("dft_orb_info", iso=f"{iso:.4f}", n="×".join(str(x) for x in vol.n),
                  h=f"{vol.step:.3f}")]
        if "mo" in item:
            b = self.basis_of(item["file"])
            bits.append(T("dft_orb_molden_ok", v=" / ".join(b.variant), err=f"{b.err:.0e}"))
        norm = self.orb_norm(item, vol)
        if self.st.get("orb_iso_mode", "frac") == "frac" and not 0.9 <= norm <= 1.1:
            bits.append(T("dft_orb_norm", v=f"{norm:.2f}"))
        if vol.step > 0.25:
            bits.append(T("dft_orb_coarse", h=f"{vol.step:.2f}"))
        self.lbl_orb.setText("\n".join(bits))

    def remove_entry(self, e=None):
        """Gewählte Geometrie (oder e) entfernen; die gezeigte bleibt stehen, wenn eine andere geht."""
        e = e or self.entry()
        if e is None:
            return False

        def drop():
            self.st["entries"] = [x for x in self.entries() if x["uid"] != e["uid"]]
            if self.st.get("current") in (None, e["uid"]):
                self.st["current"] = self.entries()[0]["uid"] if self.entries() else None
                self.stop_numbering()
            self.sync_widgets()
            self.render()
        return RM.remove(self, [e], drop, self.name_of(e) if hasattr(self, "name_of") else e.get("name") or Path(e["file"]).name)

    def entry_edited(self, item):
        if self._loading or item.column() != 0:
            return
        es = self.entries()
        if item.row() < len(es):
            es[item.row()]["name"] = item.text().strip()
            self.main.push_undo()

    def entry_selected(self):
        if self._loading:
            return
        rows = self.tbl.selectionModel().selectedRows()
        es = self.entries()
        if rows and rows[0].row() < len(es) and es[rows[0].row()]["uid"] != self.st.get("current"):
            self.st["current"] = es[rows[0].row()]["uid"]
            self.stop_numbering()
            self.sel = []
            self.update_measure()
            self.sync_widgets(orbital_only=True)
            self.render()

    # -- Modell ---------------------------------------------------------------------------
    def frames_of(self, p):
        if Path(p).suffix.lower() == ".xyz":
            return self.cache(("xyz", p), lambda: read_xyz(p))
        if Path(p).suffix.lower() in CUBE_EXT:
            return self.cache(("cubexyz", p), lambda: [cube_frame(self.cube_of(p))])
        if is_molden(p):
            return self.cache(("moldenxyz", p), lambda: [molden_frame(self.molden_of(p))])
        return [self.calc_geom(p)[0]]

    def calc_geom(self, p):
        """-> (Bild, Partner-xyz benutzt) einer Rechnung."""
        c = self.calc_file(p)
        return self.cache(("calcxyz", p), lambda: calc_frame(c, Path(p).stem, Path(p).with_suffix(".xyz")))

    def calc_file(self, p):
        return self.cache(("calc", p), lambda: read_calc(p))

    def calc_of(self, e):
        """Ausgewertete Rechnung eines Eintrags oder None (reine xyz/Cube)."""
        p = e["file"] if e else None
        if not p or Path(p).suffix.lower() not in (".out", ".log") or not Path(p).exists():
            return None
        try:
            return self.calc_file(p)
        except Exception as ex:
            return self.unreadable(p, ex)

    def unreadable(self, p, ex):
        """Gespeicherte Datei, die der Leser (inzwischen) ablehnt: wie ein Eintrag ohne Daten behandeln (None), der Eintrag
        bleibt; Hinweis unter der Abbildung und Meldung im Export (`skip_part`), nie still."""
        self.main.skip_part(ex, p)
        msg = T("skip_item", f=Path(p).name, e=ex)
        self.__dict__.setdefault("bad_files", {})[p] = msg      # Energieprofil: nie ohne diese Stufe rechnen
        if getattr(self, "_notes", None) is not None and msg not in self._notes:
            self._notes.append(msg)
        return None

    def si_of(self, e):
        c = self.calc_of(e)
        if c is None:
            return None
        g = self.geometry(e)
        order = self.order(e, len(g[1]))
        lines = g[0][-1]["lines"]
        opts = {k: self.st.get("si_" + k, v) for k, v in SI_DEFAULTS.items()}
        p = si_parts(c, e.get("name") or Path(e["file"]).stem, [lines[k] for k in order], opts)
        from elucida.tabs.multireference import si_extra
        p["extra"] += si_extra(c, e)
        # A generic final single-point value does not identify an MR root/method.
        # The explicitly selected MR result above is the source of state energies.
        if c.get("multireference"):
            p["energies"] = None
        return p

    def elements(self):
        """Elemente aller Geometrien (C, H zuerst) für die Labelfarbe je Element."""
        els = set()
        for e in self.entries():
            g = self.geometry(e)
            if g is not None:
                els |= set(g[1])
        return [x for x in ("C", "H") if x in els] + sorted(els - {"C", "H"})

    def geometry(self, e):
        """-> (Bilder, Elemente, Koordinaten des letzten Bildes, Bindungen) oder None."""
        p = e["file"]
        if not p or not Path(p).exists():
            return None
        try:
            frames = self.frames_of(p)
        except Exception as ex:
            return self.unreadable(p, ex)
        last = frames[-1]
        bonds = self.cache(("xyzbonds", p), lambda: bonds_of(last["els"], last["xyz"]))
        return frames, last["els"], last["xyz"], bonds

    def order(self, e, n):
        o = e.get("order")
        return list(o) if o and sorted(o) == list(range(n)) else list(range(n))

    def base(self):
        return 0 if self.st.get("zero_based") else 1

    def label_text(self, el, num, k=None, e=None):
        """Label eines Atoms: Element + Nummer, nur Nummer oder (Stil „ref“) das Label der Vorlage, z. B. aus der CIF."""
        style = self.st.get("label_style")
        if style == "ref" and k is not None:
            lab = ((e or self.entry() or {}).get("ref_labels") or {}).get(str(k))
            if lab:
                return lab
        return str(num) if style == "num" else f"{el}{num}"

    def molecule(self, e, interactive=True):
        g = self.geometry(e)
        if g is None:
            return None
        _, els, xyz, bonds = g
        num = number_of(self.order(e, len(els)), self.base())
        picked = set()
        if interactive and self.numbering:                         # angeklickte Atome: neue Nummer
            for i, k in enumerate(self.picks):
                num[k] = i + self.base()
            picked = set(self.picks)
        labels = [f"{el}{num[k]}" if k in picked else self.label_text(el, num[k], k, e) for k, el in enumerate(els)]
        r = self.st.get("radius", 0.25)
        return XyzMolecule(els, xyz, bonds, labels, uiso=(r / XRAY.chi2_scale(0.5)) ** 2)

    def view_of(self, e, mol):
        v = e.get("view")
        if v and len(v) == 9:
            return np.array(v, float).reshape(3, 3)
        # anders als bei X-Ray mit H: beim Nummerieren muss jedes Atom anklickbar sein (nichts verdeckt)
        return XRAY.default_view(mol, use=list(range(len(mol.atoms))))

    def layout(self):
        e = self.entry()
        if e is None:
            return {}
        return e.setdefault("layout", {}).setdefault(self.size_key(), {})

    # -- Abbildung ------------------------------------------------------------------------
    def opts(self, e, interactive=True, orb="cur"):
        st = self.st
        label_on = dict(e.get("label_on") or {})
        numbering = interactive and self.numbering
        if numbering:
            label_on.update({f"a{k}": True for k in self.picks})
        r = st.get("radius", 0.25)
        k = self.orb_index(e) if orb == "cur" else orb
        wait = interactive and self.orbital_waits(e, k)
        # Labels: Vorschau wie eingestellt (zum Nummerieren), Export/Word nur mit „Labels im Export“
        labels = self.labels_on(e) if interactive else st.get("export_labels", False)
        o = dict(prob=50, show_h=st["show_h"], labels=labels or numbering, h_labels=st["h_labels"],
                    colors={}, bond_w=st.get("bond_w", 0.08), hidden_frags=[],
                    style=XRAY.allowed_style(st.get("style", "mercury"), XRAY.DFT_STYLES, "depth"),
                    hidden_atoms=[], label_on=label_on, wire=set(), wire_h=False, label_mode="all", hide_kinds=[],
                    label_size=st.get("label_pt", 0.0), label_color=st.get("label_color", "black"),
                    label_colors=st.get("label_colors") or {}, cartoon_color=st.get("cartoon_color", False),
                    h_radius=0.55 * r, bg=st.get("bg", "white"),
                    # Kugel-Stab: Atomradius/Bindungsdicke relativ zum Standard (Standardwerte = Aussehen der Vorlage)
                    ball_scale=r / self.DEFAULT_STATE["radius"],
                    rod_scale=st.get("bond_w", 0.08) / self.DEFAULT_STATE["bond_w"],
                    orbital=None if wait else (self.orbital_now if interactive else self.orbital_opts)(e, k))
        if o["orbital"] is not None or wait or interactive and k is not None and self._iso_late:   # Orbital: Atome wie
            # IboView (Nutzerwunsch), auch solange die Fläche noch rechnet
            o["style"] = "iboview"
        o["elem_labels"] = st.get("orb_labels", True)
        return o

    def build(self, fig, e=None, interactive=True, orb="cur"):
        e = e or self.entry()
        if e is None:
            return None
        mol = self.molecule(e, interactive)
        if mol is None or not mol.atoms:
            return None
        cfg = self.base_cfg()
        core.setup_fonts(TABS.plt, cfg)
        lay = e.setdefault("layout", {}).setdefault(self.size_key(), {})
        if interactive and self.numbering:
            sel = list(self.picks)
        else:
            sel = [i for i in (mol.find_key(k) for k in self.sel) if i is not None] if interactive else []
        o = self.opts(e, interactive, orb)
        late = interactive and self.orbital_waits(e, self.orb_index(e))
        if late:
            self.compute_orbital(e, self.orb_index(e))     # kommt nach, das Molekül ist schon da
        known = late and ("bondorders", e.get("molden")) in self.main.extra_cache    # schon mit seinen richtigen Bindungen
        if o["orbital"] is not None or known:              # wie IboView: Bindungen/-ordnungen aus der Wellenfunktion
            wait = interactive and self.bonds_wait(e)
            if wait:
                self.compute_bonds(e)
            bo = None if wait else self.bond_orders(e)
            if bo is not None:
                mol.bonds = sorted(bo)
                mol._fragments()
                o["bond_orders"] = bo
        if not (interactive and self.numbering):
            self.homa.reserve(o, e, mol)
        view = dict(selection=sel, zoom=e.get("zoom", 1.0), pan=e.get("pan") or (0.0, 0.0), ext=e.get("ext"))
        # Vorschau, nur Darstellung anders (Farbe, Deckkraft, Isowert, Ansicht, Labels): Kugeln und Stäbe bleiben
        same = XRAY.XrayFigure.geometry_key(cfg, mol, o) if interactive and not self.numbering else None
        F = self.F if same is not None and fig is self.fig else None
        if F is not None and getattr(F, "_same", None) == same and F.ax in fig.axes:
            F.renew(mol, self.view_of(e, mol), o, lay, **view)
        else:
            F = XRAY.XrayFigure(cfg, mol, self.view_of(e, mol), o, lay, fig, **view)
        F._same = same
        if interactive and self.numbering:
            # neu vergeben: Nummer mittig auf dem Atom (der Auswahlring belegt den Platz daneben), nicht anklickbar,
            # damit ein erneuter Klick das Atom trifft; noch nicht vergebene Labels grau
            picked = {f"lbl_a{k}" for k in self.picks}
            for key, ann in F.ann_items.items():
                if key in picked:
                    ann.xyann = (0.0, 0.0)
                    ann.set_color("white")
                    ann.set_fontweight("bold")
                    ann.set_path_effects([PE.withStroke(linewidth=3.5, foreground=PICK_COLOR)])
                    ann.contains = lambda ev: (False, {})
                else:
                    ann.set_color(OLD_COLOR)
        if not (interactive and self.numbering):
            self.homa.annotate(F, e)                       # HOMA in der Ringmitte (wahlweise)
        return F

    def render(self, push=True):
        self.notes_begin()
        try:
            if self.dragger:
                self.dragger.disconnect()
                self.dragger = None
            cfg = self.base_cfg()
            follow_entries(self)
            self.host.set_figure_size(*cfg["figsize_in"])
            self.F = self.build(self.fig)
            self.preview_stack.setCurrentIndex(0 if self.F is None else 1)
            if self.F is None:
                self.fig.clear()
            else:
                self.dragger = XRAY.XrayMouse(self.F, self)
            self.update_info()
            try:                                       # HOMA-Seite (Zugabe, nie störend)
                self.homa.refresh()
            except Exception:
                import traceback
                self.main.log_signal.emit(traceback.format_exc())
            self.canvas.draw_idle()
            self.notes_show()
        except Exception as ex:
            import traceback
            self.main.log_signal.emit(traceback.format_exc())
            self.main.statusBar().showMessage(f"{T('err_title')}: {ex}", 8000)
            self.notes_show(error=ex)
        if push:                                       # auch wenn das Bild scheitert: Änderung speichern/rückgängig
            self.main.push_undo()

    def update_info(self):
        e = self.entry()
        g = self.geometry(e) if e else None
        if g is None:
            self.lbl_info.setText("")
            self.update_si()
            return
        frames, els, _, _ = g
        from elucida.si.lines import chem_plain              # Summenformel mit tiefgestellten Zahlen
        bits = [T("dft_info", n=len(els), formula=chem_plain(XRAY.hill(els)))]
        if len(frames) > 1:
            bits.append(T("dft_frames", n=len(frames)))
        if self.calc_of(e) is not None:
            bits.append(T("dft_partner_used") if self.calc_geom(e["file"])[1] else T("dft_partner_none"))
        if frames[-1]["comment"].strip():
            bits.append(T("dft_comment", c=frames[-1]["comment"].strip()[:120]))
        mol = self.F.mol if self.F is not None else None
        if mol is not None and len(mol.fragments) > 1:
            bits.append(T("dft_fragments", n=len(mol.fragments)))
        bits.append(T("dft_renumbered") if e.get("order") else T("dft_file_order"))
        self.lbl_info.setText("\n".join(bits))
        self.update_orb_info()
        self.update_si()

    def _sync_calc_heads(self):
        import html as _html
        e = self.entry()
        text = T("dft_page_calc", name=_html.escape(e.get("name") or Path(e["file"]).name)) if e else ""
        for lb in getattr(self, "calc_heads", ()):
            lb.setText(text)

    def _show_structures(self, *_):
        """Link der Kopfzeile: Schritt mit der Tabelle „Strukturen“ zeigen (Wahl der Rechnung)."""
        self.steps.reveal(self.tbl)
        self.tbl.setFocus()

    def update_si(self):
        self._sync_calc_heads()
        if hasattr(self, "mr_page"):
            self.mr_page.sync()
        if hasattr(self, "pop_page"):
            self.pop_page.sync()
        try:                                             # Zugabe: ein Fehler dort stört weder Bild noch SI-Text
            self.composite.sync()
        except Exception:
            import traceback
            self.main.log_signal.emit(traceback.format_exc())
        self.update_si_table()
        e = self.entry()
        c = self.calc_of(e) if e else None
        self.btn_si_copy.setEnabled(c is not None)
        self.btn_si_word.setEnabled(any(self.calc_of(x) is not None for x in self.entries()))
        self.lbl_warn.setVisible(c is not None and bool(calc_warnings(c)))
        self.lbl_solv.setVisible(c is not None and bool(calc_notes(c)))
        self.si_stack.setCurrentIndex(0 if c is None else 1)
        if c is None:
            self.lbl_warn.setText("")
            self.lbl_solv.setText("")
            self.txt_si.setHtml("")
            return
        self.lbl_warn.setText("\n".join(calc_warnings(c)))
        self.lbl_solv.setText("\n".join(calc_notes(c)))
        self.txt_si.setHtml(si_html(self.si_of(e), view=True))

    # -- Pflichtangaben: Energietabelle, Sammel-xyz, Eingabedateien ----------------------------
    def calc_items(self):
        """[(Eintrag, Name, Rechnung)] aller Einträge mit Rechnung und Geometrie, in der Reihenfolge des Tabs."""
        out = []
        for e in self.entries():
            c = self.calc_of(e) if self.geometry(e) is not None else None
            if c is not None:
                out.append((e, e.get("name") or Path(e["file"]).stem, c))
        return out

    def si_table(self):
        """-> (Zeilen, Hinweis „Program: …“) der Energietabelle; dieselben Zahlen wie SI-Block und Export."""
        items = self.calc_items()
        rows = [si_table_row(n, c, bool(c.get("multireference"))) for _, n, c in items]
        return rows, program_note([(n, c) for _, n, c in items]) if items else ""

    def missing_inputs(self):
        """Namen der Rechnungen ohne gleichnamige Eingabedatei neben der Ausgabe."""
        return [n for e, n, _ in self.calc_items() if not input_files(e["file"])]

    def structure_items(self):
        """[(Name, letztes Bild, Reihenfolge, E_el oder None)] aller Geometrien des Tabs (Sammel-xyz)."""
        out = []
        for e in self.entries():
            g = self.geometry(e)
            if g is None:
                continue
            c = self.calc_of(e)
            out.append((e.get("name") or Path(e["file"]).stem, g[0][-1], self.order(e, len(g[1])),
                        si_energy(c, bool(c.get("multireference"))) if c is not None else None,
                        EXC.label_en(c)))
        return out

    def update_si_table(self):
        if not hasattr(self, "tbl_si"):
            return
        rows, _ = self.si_table()
        items = self.calc_items()
        miss = self.missing_inputs()
        progs = [method_line(c)[0] for _, _, c in items]
        inp = [", ".join(f.name for f in input_files(e["file"])) for e, _, _ in items]
        STYLE.fill_summary(self.tbl_si, [[EXC.named(r[0], c)] + [r[j] for j in (1, 2, 4, 5)] for r, (_, _, c) in zip(rows, items)])
        empty = empty_columns(rows)
        hidden2 = [k for k, j in ((1, 3), (2, 6), (3, 7)) if j in empty] + [4] * (len(set(progs)) == 1) + [5] * (not miss)
        STYLE.fill_summary(self.tbl_si2, [[r[0], r[3], r[6], r[7], pg, T("dft_si_inp_yes") if f else DASH]
                                          for r, pg, f in zip(rows, progs, inp)], hidden=hidden2)
        self.tbl_si2.setVisible(bool(rows) and len(hidden2) < 5)          # nur Name übrig: keine zweite Tabelle
        for t in (self.tbl_si, self.tbl_si2):
            for i in range(t.rowCount()):
                t.item(i, 0).setToolTip(t.item(i, 0).text())
        for i, f in enumerate(inp):
            if f:
                self.tbl_si2.item(i, 5).setToolTip(f)
        n_geo = len(self.structure_items())
        bits = ([T("dft_si_prog", p=progs[0])] if len(set(progs)) == 1 else []) + \
            [T("dft_si_xyz_note", n=n_geo) if n_geo != 1 else T("dft_si_xyz_note_1")] + ([T("dft_si_inp_all")] if not miss else [])
        early = [n for _, n, c in items if c.get("early_hessian")]         # warum H, G und N_imag fehlen
        bits += [T("dft_si_early_hess", names=", ".join(early))] if early else []
        self.lbl_si_tbl.setText(" ".join(bits) if rows else "", plain=bool(rows))
        self.lbl_si_inp.setText(T("dft_si_inp_missing", n=len(miss)) if miss else "", plain=True)
        self.lbl_si_inp.setVisible(bool(miss))
        self.btn_si_tbl_copy.setEnabled(bool(rows))
        self.btn_si_xyz.setEnabled(bool(n_geo))

    def kpis(self):
        """Kachel: Eingabedateien vorhanden / Rechnungen, in der Warnfarbe, wenn eine fehlt (ACS verlangt sie)."""
        n = len(self.calc_items())
        if not n:
            return []
        miss = self.missing_inputs()
        have = n - len(miss)
        tip = T("dft_si_kpi_tip", n=n, have=have) + ("\n" + T("dft_si_kpi_miss", names=", ".join(miss)) if miss else "")
        return [(T("dft_si_kpi_input"), f"{have}/{n}", have < n, tip)]

    def kpi_clicked(self, _i=0):
        """Klick auf die Kachel: die Seite mit der Tabelle der Rechnungen (Spalte „Eingabe“) zeigen."""
        rt = self.right_tabs
        j = next((k for k in range(rt.count()) if rt.widget(k).isAncestorOf(self.tbl_si)), -1)
        if j >= 0:
            rt.setTabVisible(j, True)
            rt.setCurrentIndex(j)

    def copy_si_table(self):
        rows, prog = self.si_table()
        if not rows:
            return
        from elucida.tabs.ir_ea import copy_rich
        head = [h for _, h in SI_TABLE_HEAD]
        note = si_table_note(rows, prog, [x[1:] for x in self.calc_items()])
        pl = ("\n".join("\t".join(r) for r in [head] + rows) + "\n" + XRAY.to_plain(note) + " " + prog
              ).replace("\u2212", "-")                    # Excel: ASCII-Minus (Entscheidung 170)
        ht = XRAY.table_html([m for m, _ in SI_TABLE_HEAD], [[XRAY.esc_markup(v) for v in r] for r in rows])
        import html as _h
        copy_rich(pl, ht + f"<p>{XRAY.to_html(note)} {_h.escape(prog)}</p>")
        self.main.statusBar().showMessage(T("dft_si_copied"), 4000)

    def write_collection(self, path):
        items = self.structure_items()
        if not items:
            return None
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(collection_text(items))
        return path

    def save_collection(self, path=None):
        """Alle Strukturen des Tabs als eine xyz-Datei (Werkzeug der Seite; der Export schreibt sie immer mit)."""
        if path is None:
            stem = PRJ.export_stem(self.main.export_name(), self.STATE_KEY) + "_structures.xyz"
            start = PRJ.export_dir(self.main.project_dir, PRJ.TABLES) / stem if self.main.project_dir else Path(stem)
            path, _ = QFileDialog.getSaveFileName(self, T("dft_si_xyz"), str(start), "xyz (*.xyz)")
            if not path:
                return None
        out = self.write_collection(path)
        if out is not None:
            self.main.log_signal.emit(T("saved", p=str(out)))
            self.main.statusBar().showMessage(T("saved", p=str(out)), 6000)
        return out

    def si_opts_changed(self, *_):
        if self._loading:
            return
        for k, cb in self.cb_si.items():
            self.st["si_" + k] = cb.isChecked()
        self.st["si_method"] = self.cmb_method.currentData()
        self.update_si()
        self.main.push_undo()

    def copy_si(self):
        e = self.entry()
        p = self.si_of(e)
        if p is not None:
            from elucida.tabs.ir_ea import copy_rich
            pl, ht = si_plain(p), si_html(p)
            if method_mode(self.st.get("si_method")) == "top":
                det = computational_details([(p["name"], self.calc_of(e))])
                pl = "\n".join(t for t, _ in det) + "\n\n" + pl
                ht = "".join(f"<p>{h}</p>" for _, h in det) + ht
            copy_rich(pl, ht)
            self.main.statusBar().showMessage(T("dft_si_copied"), 4000)

    # -- Maus (Schnittstelle von XrayMouse) -----------------------------------------------
    def hover_atom(self, k):
        if self.F is None or k is None:
            self.main.show_hover("")
            return
        e = self.entry()
        a = self.F.mol.atoms[k]
        cur = number_of(self.order(e, len(self.F.mol.atoms)), self.base())[k]
        txt = self.label_text(a["el"], cur, k, e)
        if e.get("order"):
            txt += "   " + T("dft_hover_file", lab=f"{a['el']}{k + self.base()}")
        self.main.show_hover(txt)

    def atom_clicked(self, k):
        """Im Modus „Nummerieren“: Atom erhält die nächste Nummer; erneuter Klick nimmt es wieder heraus.
        Sonst: Auswahl zum Messen/Ausrichten wie im Tab X-Ray."""
        if not self.numbering:
            self.toggle_atom(k)
            return
        if self.F is None or k is None:
            return
        if k in self.picks:
            self.picks.remove(k)
        else:
            self.picks.append(k)
        self.update_num_status()
        self.render(push=False)

    def atom_double_clicked(self, k):
        """Doppelklick: Label an/aus (beim Nummerieren nicht – dort zählt jeder Klick einzeln)."""
        if self.numbering or self.F is None:
            return
        e = self.entry()
        a = self.F.mol.atoms[k]
        e.setdefault("label_on", {})[a["key"]] = not XRAY.label_shown(a, self.opts(e))
        self.render()

    def view_changed(self, R):
        e = self.entry()
        if e is not None:
            XRAY.remember_view(self, e)
            e["view"] = [round(float(v), 6) for v in np.asarray(R).ravel()]
            XRAY.keep_scale(e, self.F)
            self.render()

    def pan_changed(self, pan):
        e = self.entry()
        if e is not None:
            XRAY.remember_view(self, e)
            e["pan"] = [round(float(pan[0]), 3), round(float(pan[1]), 3)]
            self.render()

    def zoom_changed(self, z):
        e = self.entry()
        if e is not None:
            XRAY.remember_view(self, e, "zoom")
            e["zoom"] = round(float(z), 4)
            self.timer.later()

    def labels_moved(self, layout):
        e = self.entry()
        if e is None or self.F is None or self.numbering:          # beim Nummerieren stehen Nummern auf den Atomen
            return
        lay = self.layout()
        for key, pos in layout.items():
            if key in lay or pos != self.F.auto_pos.get(key):
                lay[key] = pos
        self.main.push_undo()

    def reset_view(self):
        e = self.entry()
        if e is not None:
            XRAY.remember_view(self, e)
            e.update(view=None, zoom=1.0, pan=[0.0, 0.0], layout={})
            e.pop("ext", None)
            self.render()

    def reset_display(self):
        """Darstellung auf Standard (Stil, Radien, Bindungsdicke, Labels …; Ansicht und Labels je Atom der gewählten
        Geometrie). Dateien, Namen, Nummerierung (order, Labelstil, Zählung ab 0) und SI-Auswahl bleiben."""
        import copy
        self.nbo.reset_display()                                       # NBO-Darstellung ebenso (Dateien bleiben)
        for key, default, data in (("nics", PAGES.NICS_DEFAULT, ("files", "geom")),      # NICS/ACID: nur Darstellung
                                   ("acid", ACID.ACID_DEFAULT, ("cube", "log", "inc", "mol", "geom"))):
            d = self.st.setdefault(key, {})
            for k, v in default.items():
                if k not in data:
                    d[k] = copy.deepcopy(v)
        XRAY.reset_display(self, ("entries", "current", "size", "w_cm", "h_cm", "fmt", "layout") + self.RESET_KEEP,
                           dict(label_on={}))

    reset_defaults = reset_display

    def reset_layout(self):
        e = self.entry()
        if e is not None:
            e["layout"] = {}
        self.render()

    # -- Nummerieren ----------------------------------------------------------------------
    def set_numbering(self, on):
        self.numbering = bool(on) and self.entry() is not None
        self.picks = []
        if self.numbering and self.sel:                       # Klicks nummerieren jetzt, Messauswahl weg
            self.sel = []
            self.update_measure()
        if self.btn_num.isChecked() != self.numbering:
            self.btn_num.blockSignals(True)
            self.btn_num.setChecked(self.numbering)
            self.btn_num.blockSignals(False)
        self.btn_num.setText(T("dft_num_cancel" if self.numbering else "dft_num_start"))
        self.update_num_status()
        self.render(push=False)

    def stop_numbering(self):
        if self.numbering or self.picks:
            self.numbering, self.picks = False, []
            self.btn_num.blockSignals(True)
            self.btn_num.setChecked(False)
            self.btn_num.blockSignals(False)
            self.btn_num.setText(T("dft_num_start"))
        self.update_num_status()

    def undo_pick(self):
        if self.picks:
            self.picks.pop()
            self.update_num_status()
            self.render(push=False)

    def update_num_status(self):
        if not hasattr(self, "lbl_num"):
            return
        e = self.entry()
        g = self.geometry(e) if e else None
        n = len(g[1]) if g else 0
        self.btn_undo_pick.setEnabled(self.numbering and bool(self.picks))
        self.btn_apply.setEnabled(self.numbering and bool(self.picks))
        if not self.numbering:
            self.lbl_num.setText(T("dft_num_hint"))
            self.lbl_num.setStyleSheet(HINT_CSS)
            return
        b = self.base()
        txt = T("dft_num_next", next=len(self.picks) + b, k=len(self.picks), n=n)
        if self.picks and len(self.picks) < n:
            txt += "\n" + T("dft_num_rest_h" if self.st.get("h_follow") else "dft_num_rest",
                            a=len(self.picks) + b, b=n - 1 + b)
        self.lbl_num.setText(txt)
        self.lbl_num.setStyleSheet("")

    def apply_numbering(self):
        e = self.entry()
        g = self.geometry(e) if e else None
        if g is None or not self.picks:
            return
        _, els, _, bonds = g
        nbrs = None
        if self.st.get("h_follow"):
            nbrs = {k: [] for k in range(len(els))}
            for a, b in bonds:
                nbrs[a].append(b)
                nbrs[b].append(a)
        new = renumber(self.order(e, len(els)), self.picks, els, nbrs)
        e["order"] = None if new == list(range(len(els))) else new
        self.stop_numbering()
        self.main.statusBar().showMessage(T("dft_num_done"), 6000)
        self.render()

    def reset_order(self):
        e = self.entry()
        if e is not None and (e.get("order") or e.get("ref_labels")):
            e.update(order=None, ref_labels={}, ref_name="")
            self.lbl_ref.setText("")
            self.stop_numbering()
            self.render()

    # -- Vergleichsmodus: Nummerierung einer Vorlage übernehmen -------------------------------
    def fill_refs(self):
        """Vorlagen: die anderen Geometrien dieses Tabs und die Strukturen des X-Ray-Tabs (CIF)."""
        cur = self.entry()
        keep = self.cmb_ref.currentData()
        self.cmb_ref.blockSignals(True)
        self.cmb_ref.clear()
        for x in self.entries():
            if cur is not None and x["uid"] != cur["uid"]:
                self.cmb_ref.addItem(f"DFT: {x.get('name') or Path(x['file']).stem}", f"dft:{x['uid']}")
        # Einträge aus dem Zustand des X-Ray-Tabs (derselbe Inhalt wie xray_tab.entries(), ohne den Tab zu bauen)
        for x in ((getattr(self.main, "xray_state", None) or {}).get("entries") or []):
            self.cmb_ref.addItem(f"X-Ray: {x.get('name') or x['block']}", f"xray:{x['uid']}")
        if keep is not None and self.cmb_ref.findData(keep) >= 0:
            self.cmb_ref.setCurrentIndex(self.cmb_ref.findData(keep))
        self.cmb_ref.blockSignals(False)
        self.btn_ref.setEnabled(cur is not None and self.cmb_ref.count() > 0)

    def reference(self, data):
        """-> (dict(els, xyz, bonds, order, labels), Name) einer Vorlage. CIF: Hauptmolekül (Fragment 0), Labels wie
        in der CIF (erzeugte Atome mit Symmetriezusatz)."""
        kind, uid = data.split(":", 1)                   # „dft:<uid>“ bzw. „xray:<uid>“
        if kind == "dft":
            x = next(x for x in self.entries() if x["uid"] == uid)
            g = self.geometry(x)
            if g is None:
                raise ValueError(T("dft_ref_missing"))
            return dict(els=g[1], xyz=g[2], bonds=g[3], order=self.order(x, len(g[1])), labels=None), \
                x.get("name") or Path(x["file"]).stem
        xt = self.main.xray_tab
        x = next(x for x in xt.entries() if x["uid"] == uid)
        mol = xt.molecule(x)
        if mol is None:
            raise ValueError(T("dft_ref_missing"))
        idx = [k for k, a in enumerate(mol.atoms) if a.get("frag") == 0]
        pos = {k: i for i, k in enumerate(idx)}
        return dict(els=[mol.atoms[k]["el"] for k in idx], xyz=np.array([mol.atoms[k]["xyz"] for k in idx]),
                    bonds=[(pos[a], pos[b]) for a, b in mol.bonds if a in pos and b in pos], order=None,
                    labels={i: XRAY.atom_name(mol.atoms[k]) for i, k in enumerate(idx)}), x.get("name") or x["block"]

    def apply_reference(self):
        """Nummerierung der gewählten Vorlage auf die aktuelle Geometrie übertragen (Undo möglich)."""
        e = self.entry()
        g = self.geometry(e) if e else None
        data = self.cmb_ref.currentData()
        if g is None or data is None:
            return
        try:
            ref, name = self.reference(data)
            r = match_reference(ref, dict(els=g[1], xyz=g[2], bonds=g[3], order=self.order(e, len(g[1]))))
        except (ValueError, StopIteration) as ex:
            self.lbl_ref.setText(T("dft_ref_fail", err=str(ex)))
            self.lbl_ref.setStyleSheet(STYLE.WARN_CSS)
            return
        self.stop_numbering()
        e["order"] = None if r["order"] == list(range(len(g[1]))) else r["order"]
        e["ref_labels"] = {str(k): v for k, v in r["labels"].items()}
        e["ref_name"] = name
        bits = [T("dft_ref_done", ref=name, n=r["n_heavy"], nr=r["n_ref_heavy"], nt=r["n_tgt_heavy"], nh=r["n_h"],
                  rmsd=f"{r['rmsd']:.2f}")]
        warn = r["partial"] or bool(r["ambiguous"]) or r["truncated"]
        if r["rmsd_alt"] is not None:
            bits.append(T("dft_ref_sym", alt=f"{r['rmsd_alt']:.2f}"))
        if r["ambiguous"]:
            bits.append(T("dft_ref_amb", atoms=", ".join(r["ambiguous"][:12]) + (" …" if len(r["ambiguous"]) > 12 else "")))
        if r["partial"]:
            bits.append(T("dft_ref_partial"))
        if r["truncated"]:
            bits.append(T("dft_ref_truncated", n=MATCH_MAX))
        rest = len(g[1]) - r["n_heavy"] - r["n_h"]
        if rest:
            bits.append(T("dft_ref_rest", n=rest))
        if r["labels"]:
            self.st["label_style"] = "ref"                    # CIF-Vorlage: Labels der Kristallstruktur zeigen
            self.cmb_lstyle.blockSignals(True)
            self.cmb_lstyle.setCurrentIndex(self.cmb_lstyle.findData("ref"))
            self.cmb_lstyle.blockSignals(False)
        self.lbl_ref.setText("\n".join(bits))
        self.lbl_ref.setStyleSheet(STYLE.WARN_CSS if warn else HINT_CSS)
        self.render()

    # -- Speichern / Export ---------------------------------------------------------------
    def default_xyz_path(self, e):
        name = core.safe_name(e.get("name") or Path(e["file"]).stem)
        if self.main.project_dir:
            return PRJ.export_dir(self.main.project_dir, PRJ.TABLES) / f"{name}.xyz"
        return Path(e["file"]).with_name(f"{name}_renumbered.xyz")

    def save_xyz(self, path=None):
        """Aktuelle Reihenfolge als xyz; die Datei im Projekt (data/) wird nie überschrieben."""
        e = self.entry()
        g = self.geometry(e) if e else None
        if g is None:
            return None
        if path is None:
            path, _ = QFileDialog.getSaveFileName(self, T("dft_save_xyz"), str(self.default_xyz_path(e)),
                                                  "xyz (*.xyz)")
            if not path:
                return None
        path = Path(path)
        if path.suffix.lower() != ".xyz":
            path = PRJ.with_ext(path, ".xyz")
        if path.resolve() == Path(e["file"]).resolve():
            self.main.error(T("dft_no_overwrite"))
            return None
        write_xyz(path, g[0], self.order(e, len(g[1])))
        self.main.log_signal.emit(T("saved", p=str(path)))
        self.main.statusBar().showMessage(T("saved", p=str(path)), 6000)
        return path

    def copy_build(self, fig):
        return self.build(fig, interactive=False)        # sichtbares Orbital, Beschriftung wie im Export

    def copy_pages(self):
        pg = self.pages
        return [(w, lambda tmp: self.copy_built(tmp, lambda fig: pg.build(fig)[0])) for w in [pg.profile_page()] if w is not None] + [
                (pg.nics_group, lambda tmp: self.copy_built(tmp, pg.nics_copy)),
                (self.orbpanel.group, lambda tmp: self.copy_built(tmp, self.orbpanel.build)),
                (self.acid_page.group, lambda tmp: self.copy_built(tmp, lambda fig: self.acid_page.build(fig, False)[0]))]

    def export_to(self, base: Path):
        """Je Geometrie eine Abbildung (eigene Ansicht) und die xyz-Datei in der aktuellen Reihenfolge."""
        base = Path(base).resolve()
        base.parent.mkdir(parents=True, exist_ok=True)
        es = [e for e in self.entries() if self.geometry(e) is not None]
        extra = self.pages.export_to(base) + self.nbo.export_to(base)   # Energieprofil, IRC, NICS (F4), NBO
        if not es:
            if extra:
                return extra
            raise RuntimeError(T("tab_empty"))
        files = []
        names = export_names([e.get("name") or Path(e["file"]).stem for e in es])
        for e, nm in zip(es, names):
            name = base.name + ("_" + nm if len(es) > 1 else "")
            stem = base.with_name(name)
            fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
            FigureCanvasAgg(fig)
            F = self.build(fig, e, interactive=False, orb=None)
            if F is not None:
                F.cfg["output"] = str(PRJ.with_ext(stem, "." + F.cfg["_main_fmt"]))
                files += F.export()
            for k, item in enumerate(e.get("orbitals") or []):          # je Orbital eine Abbildung
                if not Path(item["file"]).exists():
                    continue
                fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
                FigureCanvasAgg(fig)
                F = self.build(fig, e, interactive=False, orb=k)
                if F is not None:
                    o = stem.with_name(stem.name + "_" + self.orb_short(e, item))
                    F.cfg["output"] = str(PRJ.with_ext(o, "." + F.cfg["_main_fmt"]))
                    files += F.export()
            g = self.geometry(e)
            files.append(write_xyz(PRJ.with_ext(stem, ".xyz"), g[0], self.order(e, len(g[1]))))
        files.append(self.write_collection(base.with_name(base.name + "_structures.xyz")))   # ACS: eine Datei
        files += self.homa.export_csv(base.with_name(base.name + "_HOMA.csv"),     # immer; der Haken „In die SI“
                                      [(e.get("name") or Path(e["file"]).stem, e) for e in es])   # gilt nur für Word
        rows, prog = self.si_table()
        if rows:                                         # Energietabelle maschinenlesbar (dieselben Zahlen wie die SI)
            from elucida.core import tables as TBL
            any_exc = any(EXC.label_en(c) for _, _, c in self.calc_items())      # Spalte nur, wenn sie etwas sagt
            files.append(TBL.write_csv(base.with_name(base.name + "_energies.csv"),
                                       [h for _, h in SI_TABLE_HEAD] + ["Program"] + ["State"] * any_exc,
                                       [["" if v == DASH else v for v in r] + [method_line(c)[0]]   # fehlend = leer
                                        + [EXC.label_en(c)] * any_exc
                                        for r, (_, _, c) in zip(rows, self.calc_items())]))
        files += self.composite.export_csv(base.with_name(base.name + "_composite.csv"))
        from elucida.tabs import dft_pop as POP          # Ladungen/Spinpopulationen als CSV (gedruckte Werte)
        files += [f for f in [POP.write_csv(self, base.with_name(base.name + "_charges.csv"))] if f]
        if any(self.calc_of(e) is not None for e in es):
            files.append(self.save_docx(base.with_name(base.name + "_SI.docx")))
            si = [si_plain(self.si_of(e)) for e in es if self.calc_of(e) is not None]
            txt = base.with_name(base.name + "_SI.txt")
            txt.write_text("\n\n\n".join(si) + "\n", encoding="utf-8")
            files.append(txt)
        return files + extra

    def docx_blocks(self, img_dir):
        """Blöcke für SI.write_docx: je Rechnung Name, Abbildung (eng beschnitten), Text, Konvergenz, Koordinaten; am
        Ende die Energietabelle einspaltig. Beginnt zweispaltig (in der Gesamt-SI folgt die nächste Verbindung). In der SI
        ordnet `flow.chapter` die Teile nach ihren Themen."""
        from elucida.si import flow as FLOW
        blocks = [("columns", 2)]
        if method_mode(self.st.get("si_method")) == "top":
            items = [(e.get("name") or Path(e["file"]).stem, self.calc_of(e)) for e in self.entries()
                     if self.calc_of(e) is not None]
            det = computational_details(items)
            if det:
                blocks += FLOW.tag([("heading", "Computational details")] + [("text", h) for _, h in det], role="methods")
        for n, e in enumerate(self.entries()):
            p = self.si_of(e) if self.geometry(e) is not None else None
            if p is None:
                continue
            if len(blocks) > 1:
                blocks.append(("gap",))
            blocks.append(("heading", p["name"]))
            fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
            FigureCanvasAgg(fig)
            F = self.build(fig, e, interactive=False, orb=None)
            if F is not None:
                svg = Path(img_dir) / f"{n}_{core.safe_name(p['name'])}_dft.svg"  # Namen können gleich sein
                blocks.append(("image",) + XRAY.save_tight(F, svg))
            blocks.append(("fields", p["fields"][1]))
            k = p["conv_at"]
            blocks += [("text", h) for _, h in p["extra"][:k]]
            if p["conv"]:
                blocks.append(("coords",) + tuple(p["conv"]))
            blocks += [("text", h) for _, h in p["extra"][k:]]
            blocks.append(("mono", p["coords"]))
            if p["energies"]:
                blocks.append(("energies", p["energies"][0], [p["energies"][2]]))
            blocks += self.orbital_blocks(e, p["name"], img_dir, n)
        blocks = FLOW.tag(blocks, topic=FLOW.STRUCTURES)
        rows, prog = self.si_table()
        if rows:                                         # Energietabelle über die ganze Breite (einspaltig)
            keep = [j for j in range(len(SI_TABLE_HEAD)) if j not in empty_columns(rows)]
            blocks += FLOW.tag([("columns", 1), ("tabcap", SI_TABLE_CAPTION, ""),
                                ("params", [SI_TABLE_HEAD[j][0] for j in keep],
                                 [[XRAY.esc_markup(r[j]) for j in keep] for r in rows], {"fit": True}),
                                ("note", si_table_note(rows, prog, [x[1:] for x in self.calc_items()]) + " " + XRAY.esc_markup(prog))], topic=FLOW.ENERGIES)
        comp = FLOW.tag(self.composite.si_blocks(""), topic=FLOW.ENERGIES)
        blocks += ([] if rows or not comp else [("columns", 1)]) + comp
        from elucida.tabs import dft_pop as POP          # Ladungstabellen der Rechnungen mit „In die SI“
        blocks += FLOW.tag(POP.si_blocks(self), topic=FLOW.CHARGES)
        homa = []
        for e in self.entries():                         # HOMA je Geometrie (Haken „In die SI“), einspaltig
            if self.geometry(e) is not None:
                homa += self.homa.si_blocks(e, e.get("name") or Path(e["file"]).stem)
        if homa:
            blocks += ([] if rows else [("columns", 1)]) + FLOW.tag(homa, topic=FLOW.AROMATICITY)
        return blocks + FLOW.tag(self.nbo.docx_blocks(img_dir), topic=FLOW.NBO)

    def orbital_caption(self, e, item, name):
        """Unterschrift (HTML, englisch): „HOMO (−5.43 eV) of <b>X</b>, isosurface enclosing 80% of the orbital
        density.“ bzw. mit absolutem Isowert."""
        lab = ("Natural orbital " if ORB.natural_file(item["file"]) else "") + self.orb_name(e, item)
        if self.st.get("orb_iso_mode", "frac") == "abs":
            iso = f"isovalue ±{self.st.get('orb_abs', ORB.ISO_ABS):g} a.u."
        else:
            iso = f"isosurface enclosing {self.st.get('orb_frac', ORB.ISO_FRACTION):g}% of the orbital density"
        return f"{lab} of <b>{name}</b>, {iso}."

    def orbital_blocks(self, e, name, img_dir, n=0):
        """Word: je Orbital der Geometrie ein Bild (eng beschnitten) mit Unterschrift."""
        out = []
        for k, item in enumerate(e.get("orbitals") or []):
            if not Path(item["file"]).exists():
                continue
            fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
            FigureCanvasAgg(fig)
            F = self.build(fig, e, interactive=False, orb=k)
            if F is None:
                continue
            svg = Path(img_dir) / f"{n}_{core.safe_name(name)}_{self.orb_short(e, item)}.svg"
            out.append(("image",) + XRAY.save_tight(F, svg))
            out.append(("text", self.orbital_caption(e, item, name)))
        return out

    def save_docx(self, path=None):
        """SI-Abschnitt aller Rechnungen als Word-Datei (Stil wie die SI der Gruppe)."""
        from elucida.si import lines as SI
        if path is None:
            if not self.main.ensure_project():
                return None
            path, _ = QFileDialog.getSaveFileName(
                self, T("dft_si_word"), str(PRJ.export_dir(self.main.project_dir, PRJ.SI_DIR) /
                                            (PRJ.export_stem(self.main.export_name(), self.STATE_KEY) + ".docx")),
                "Word (*.docx)")
            if not path:
                return None
        path = Path(path)
        img_dir = (PRJ.work_dir(self.main.project_dir, self.STATE_KEY) if self.main.project_dir
                   else path.parent / "si_images")
        img_dir.mkdir(parents=True, exist_ok=True)
        try:
            out = SI.write_docx(path, self.docx_blocks(img_dir), columns=2)     # zweispaltig wie die SI der Gruppe
        except PermissionError:
            self.main.error(T("report_locked", p=path))
            return None
        self.main.log_signal.emit(T("saved", p=str(out)))
        return out

for _n in ("cube_of", "molden_of", "basis_of", "frames_of", "calc_geom", "calc_file", "orb_table", "orb_volume", "orb_iso",
           "orb_norm"):
    setattr(FileReader, _n, getattr(DFTTab, _n))
