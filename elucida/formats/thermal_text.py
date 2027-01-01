"""elucida/formats/thermal_text.py - TGA/DSC aus Textexporten: NETZSCH Proteus, TA Instruments (Universal Analysis und TRIOS),
Mettler-Toledo STARe, PerkinElmer Pyris; sonst über Spaltenwahl (`inspect`, `read_columns`).

Rückgabe: dict(source, curves=[dict(label, q=dict(Größe -> dict(v, unit, head)), segment (Feld oder None))], sample_mass
(Text mit Einheit oder ""), exo (Text der Datei oder ""), warnings). Größen: t, T (Probe), T_ref (Programm/Referenz), mass, mass_pct,
hf (Wärmestrom), dtg. Werte und Einheiten bleiben wie in der Datei, nichts wird umgerechnet, normiert oder im Vorzeichen
gedreht; nennt die Datei keine Einheit, ist sie "". Exotherm-Richtung: nur NETZSCH schreibt eine Angabe (#EXO), sie wird
wörtlich durchgereicht.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.formats import textdata as TD

_DEG = re.compile(r"[°º˚›?\ufffd]\s*C|deg\.?\s*C|Cel")           # Gradzeichen je nach Zeichensatz des Exports
MASS, PCT = ("mg", "g", "µg"), ("%",)
HEAT = ("mW", "W", "µW", "mW/mg", "W/g", "µV", "µV/mg", "mW/g")


def unit_of(u: str) -> str:
    """Einheit einer Spalte einheitlich: °C trotz fremdem Gradzeichen, sonst wie `textdata.norm_unit`."""
    u = TD.norm_unit((u or "").strip().strip("()[]"))
    return "°C" if _DEG.fullmatch(u) else re.sub(r"^u(?=[VW])", "µ", u)


def quantity(name: str, unit: str) -> str | None:
    """Spaltenname + Einheit -> Größe oder None. Streuungen, Raten und Sollwerte sind keine Messgrößen."""
    n = name.lower()
    if re.search(r"std|dev|setpoint|deriv|rate|balance|purge|sensit|flange|raw|gas|calib", n):
        return None
    if unit in ("min", "s", "h") and re.search(r"time|zeit|^t$", n) and "step" not in n:
        return "t"
    if unit in ("°C", "K") and re.search(r"temp|^t[sr]?$", n):
        return "T_ref" if n == "tr" or re.search(r"program|refer|furnace", n) else "T"
    if unit in MASS and re.search(r"mass|weight|gewicht|masse|^tg$|^value$", n):
        return "mass"
    if unit in PCT and re.search(r"mass|weight|gewicht|masse|^tg$", n):
        return "mass_pct"
    if unit in HEAT and re.search(r"dsc|heat|w[äa]rmestrom|^value$", n):
        return "hf"
    return None


def _curve(heads, units, a, label="", segment=None, name=""):
    """Spalten mit bekannter Größe; dieselbe Größe zweimal: ablehnen statt die erste zu nehmen."""
    q = {}
    for i, (h, u) in enumerate(zip(heads, units)):
        k = quantity(h, unit_of(u))
        if k is None or np.isnan(a[:, i]).all():
            continue
        if k in q:
            raise ValueError(T("rd_col_twice", name=name, col=f"{h} ({u})"))
        q[k] = {"v": a[:, i], "unit": unit_of(u), "head": f"{h} ({u})" if u else h}
    if not {"T", "t", "T_ref"} & set(q) or not {"mass", "mass_pct", "hf"} & set(q):
        raise ValueError(T("rd_th_columns", name=name, cols=", ".join(f"{h} ({u})" if u else h for h, u in zip(heads, units))[:200]))
    return {"label": label, "q": q, "segment": segment}


def _out(source, curves, **kw):
    return {"source": source, "curves": curves, "sample_mass": "", "exo": "", "warnings": [], **kw}


# ------------------------------------------------------------------------------------------------- NETZSCH Proteus
def is_netzsch(path) -> bool:
    try:
        with open(path, "rb") as fh:
            return TD.decode(fh.read(400))[0].lstrip().startswith("#EXPORTTYPE:")
    except OSError:
        return False


def read_netzsch(path) -> dict:
    """Proteus-Export: Kopf „#NAME:Wert“ (ältere Fassung) oder „#NAME:   ;Wert“ (Unicode), #DECIMAL und #SEPARATOR sagen, wie
    die Zahlen geschrieben sind; Spaltenköpfe in der Zeile „##Temp./°C;Time/min;Mass/%“. Andere Angaben zu Dezimalzeichen
    oder Trenner als POINT/COMMA, SEMICOLON/COMMA/TAB: ablehnen."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    k = next((i for i, ln in enumerate(lines[:400]) if ln.startswith("##")), None)
    if k is None:
        raise ValueError(T("rd_th_head", name=name))
    par = {}
    for ln in lines[:k]:
        m = re.match(r"#([^:]+):\s*;?(.*)$", ln)
        if m:
            par.setdefault(m[1].strip(), m[2].strip())
    dec = {"POINT": ".", "COMMA": ","}.get(par.get("DECIMAL", "").upper())
    sep = {"SEMICOLON": ";", "COMMA": ",", "TAB": "\t", "TABULATOR": "\t"}.get(par.get("SEPARATOR", "").upper())
    if dec is None or sep is None or dec == sep:
        raise ValueError(T("rd_th_format", name=name, dec=par.get("DECIMAL", "–"), sep=par.get("SEPARATOR", "–")))
    heads = TD.split(lines[k][2:], sep)
    rows = [TD.split(ln, sep) for ln in lines[k + 1:] if ln.strip()]
    if not rows:
        raise ValueError(T("rd_ec_empty", name=name))
    a, _ = TD.to_array(rows, sep, name, len(heads), dec, k + 2)
    names, units = [], []
    for h in heads:
        n, u = TD.split_unit(h)
        if not u and "/" in h:
            n, u = h.rsplit("/", 1)
        names.append(n)
        units.append(u)
    seg = next((a[:, i] for i, n in enumerate(names) if n.lower() == "segment"), None)
    return _out("NETZSCH Proteus", [_curve(names, units, a, par.get("MTYPE", ""), seg, name)], exo=par.get("EXO", ""),
                sample_mass=f"{par['SAMPLE MASS /mg']} mg" if par.get("SAMPLE MASS /mg") else "")


# ------------------------------------------------------------------------------------------------- TA Instruments
def is_ta(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return any(ln.strip() == "StartOfData" for ln in lines[:400]) or is_trios(path)


def is_trios(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return "[File Parameters]" in {ln.strip() for ln in lines[:60]} and any(ln.strip() == "[step]" for ln in lines)


def read_ta(path) -> dict:
    """Universal Analysis (Q-Serie): „Nsig n“, „Sig1 Time (min)“ …, Zahlen nach „StartOfData“. Zeilen mit negativer erster Zahl
    (−1, −3 …, übrige Signale null) sind Marken des Geräts zwischen Segmenten, keine Messpunkte: sie bleiben weg und werden
    gezählt (n_markers)."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    k = next((i for i, ln in enumerate(lines) if ln.strip() == "StartOfData"), None)
    if k is None:
        raise ValueError(T("rd_th_head", name=name))
    sigs, size, nsig = {}, "", None
    for ln in lines[:k]:
        f = ln.split("\t")
        m = re.fullmatch(r"Sig(\d+)", f[0].strip())
        if m and len(f) > 1:
            sigs[int(m[1])] = f[1].strip()
        elif f[0] == "Size" and len(f) > 2:
            size = f"{f[1].strip()} {f[2].strip()}"
        elif f[0] == "Nsig" and len(f) > 1 and f[1].strip().isdigit():
            nsig = int(f[1])
    if nsig is None or sorted(sigs) != list(range(1, nsig + 1)):
        raise ValueError(T("rd_th_head", name=name))
    heads = [TD.split_unit(sigs[i]) for i in range(1, nsig + 1)]
    rows, end = TD.rows_from(lines, k + 1, "\t", name)
    if any(ln.strip() for ln in lines[end:]) or not rows:
        raise ValueError(T("rd_not_number", name=name, line=end + 1, text=lines[min(end, len(lines) - 1)][:30]))
    a, _ = TD.to_array(rows, "\t", name, nsig, None, k + 2)
    mark = a[:, 0] < 0
    if (mark & ~((a[:, 0] == np.round(a[:, 0])) & (a[:, 2:] == 0).all(axis=1))).any() or mark.all():
        raise ValueError(T("rd_time_order", name=name, line=k + 2))
    out = _out("TA Instruments", [_curve([h[0] for h in heads], [h[1] for h in heads], a[~mark], "", None, name)],
               sample_mass=size)
    out["n_markers"] = int(mark.sum())
    return out


def read_trios(path) -> dict:
    """TRIOS-Text: Abschnitte „[step]“ mit Name, Zeile der Spalten, Zeile der Einheiten, dann Zahlen. Ein Eintrag je
    Schritt."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    curves, i = [], 0
    mass = next((ln.split("\t")[1].strip() for ln in lines[:400] if ln.startswith("Sample Mass\t")), "")
    while i < len(lines):
        if lines[i].strip() != "[step]":
            i += 1
            continue
        if i + 4 >= len(lines):
            raise ValueError(T("rd_th_head", name=name))
        label, heads = lines[i + 1].strip(), [h.strip() for h in lines[i + 2].split("\t")]
        units = [u.strip() for u in lines[i + 3].split("\t")]
        while heads and not heads[-1]:
            heads.pop()
        units = (units + [""] * len(heads))[:len(heads)]
        rows, end = TD.rows_from(lines, i + 4, "\t", name)
        if len(rows) < 2:
            raise ValueError(T("rd_ec_empty", name=name))
        if end < len(lines) and lines[end].strip() and lines[end].strip() != "[step]":
            raise ValueError(T("rd_not_number", name=name, line=end + 1, text=lines[end][:30]))
        a, _ = TD.to_array(rows, "\t", name, len(heads), None, i + 5)
        curves.append(_curve(heads, units, a, label, None, name))
        i = end
    if not curves:
        raise ValueError(T("rd_th_head", name=name))
    return _out("TA TRIOS", curves, sample_mass=mass)


# ------------------------------------------------------------------------------------------------- Mettler-Toledo STARe
_MT_HEAD = re.compile(r"\s*Index\s+t\s+Ts\s+Tr\s+(?:Value|Wert)\s*")           # deutsch: öffentliche DSC-Dateien von STARe 16.10


def is_mettler(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return any(_MT_HEAD.fullmatch(ln) for ln in lines[:400])


def read_mettler(path) -> dict:
    """STARe-Textausgabe: je Kurve „Curve:“ mit Kopf „Index t Ts Tr Value“ und Einheitenzeile „[s] [°C] [°C] [mg]“. Die Kurvenart
    steht unter „FileName:“ (z. B. Sample Weight, Heat Flow), im deutschen Export („Kurvenname:“, „Wert“) der Name der Messung."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    curves, mass, label = [], "", ""
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if s == "Kurvenname:":
            label = lines[i + 1].strip() if i + 1 < len(lines) and lines[i + 1].startswith(" ") else ""
        elif s == "FileName:":
            label = lines[i + 2].strip() if i + 2 < len(lines) and lines[i + 2].startswith(" ") else ""
        elif s == "SampleID:" and i + 1 < len(lines):
            m = re.search(r",\s*([\d.,]+ (?:mg|g|µg))\s*$", lines[i + 1])
            mass = m[1] if m else mass
        elif _MT_HEAD.fullmatch(lines[i]) and i + 2 < len(lines):
            units = re.findall(r"\[([^\]]*)\]", lines[i + 1])
            if len(units) != 4:
                raise ValueError(T("rd_th_head", name=name))
            rows, end = TD.rows_from(lines, i + 2, " ", name)
            if len(rows) < 2 or any(len(r) != 5 for r in rows):
                raise ValueError(T("rd_ragged", name=name, line=i + 3, n=len(rows[0]) if rows else 0, m=5))
            a, _ = TD.to_array(rows, " ", name, 5, None, i + 3)
            if np.any(np.diff(a[:, 0]) != 1):              # laufender Index: keine Zeile fehlt
                raise ValueError(T("rd_time_order", name=name, line=i + 3))
            curves.append(_curve(["t", "Ts", "Tr", "Value"], units, a[:, 1:], label, None, name))
            i = end
            continue
        i += 1
    if not curves:
        raise ValueError(T("rd_th_head", name=name))
    return _out("Mettler-Toledo STARe", curves, sample_mass=mass)


# ------------------------------------------------------------------------------------------------- PerkinElmer Pyris
_PE_COLS = {("Time", ""): ("t", "Time"), ("Unsubtracted", "Weight"): ("mass", "Unsubtracted Weight"),
            ("Program", "Temperature"): ("T_ref", "Program Temperature"),
            ("Sample", "Temperature"): ("T", "Sample Temperature")}


def is_pyris(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return lines[0].startswith("Filename:") and any(re.match(r"\d+\) TGA ", ln) for ln in lines[:600])


def read_pyris(path) -> dict:
    """Pyris-TGA-Text: Schritte „1) TGA Isothermal“ …, zweizeiliger Spaltenkopf (nur beim ersten Schritt), sieben Spalten ohne
    Einheiten. Die Einheiten bleiben darum leer (der Nutzer bestätigt sie); „Total Points in Run“ muss zur Zeilenzahl
    passen. segment = Nummer des Schritts. DSC-Dateien des Geräts lagen nicht vor und werden abgelehnt."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    starts = [i for i, ln in enumerate(lines) if re.match(r"\d+\) TGA ", ln)]
    if not starts:
        raise ValueError(T("rd_th_head", name=name))
    h = starts[0] + 1
    if h + 1 >= len(lines):
        raise ValueError(T("rd_th_head", name=name))
    top, sub = ([c.strip() for c in lines[j].split("\t")][1:] for j in (h, h + 1))
    heads = [(a_, b_) for a_, b_ in zip(top, sub + [""] * len(top))]
    if not set(_PE_COLS) <= set(heads):
        raise ValueError(T("rd_th_columns", name=name, cols=", ".join(" ".join(x).strip() for x in heads)))
    rows, seg = [], []
    for n, i in enumerate(starts, 1):
        got, _ = TD.rows_from(lines, i + 3 if i == starts[0] else i + 1, "\t", name)
        rows += [r[1:] for r in got]
        seg += [n] * len(got)
    total = next((ln.split("\t")[1].strip() for ln in lines[:200] if ln.startswith("Total Points in Run:\t")), "")
    if total.isdigit() and int(total) != len(rows):
        raise ValueError(T("rd_points", name=name, sec="TGA", n=len(rows), m=int(total)))
    if not rows:
        raise ValueError(T("rd_ec_empty", name=name))
    a, _ = TD.to_array(rows, "\t", name, len(heads), None, h + 3)
    q = {_PE_COLS[c][0]: {"v": a[:, j], "unit": "", "head": _PE_COLS[c][1]} for j, c in enumerate(heads) if c in _PE_COLS}
    mass = next((ln.split("\t")[1].strip() for ln in lines[:200] if ln.startswith("Sample Weight:\t")), "")
    return _out("PerkinElmer Pyris", [{"label": "TGA", "q": q, "segment": np.array(seg, float)}], sample_mass=mass,
                warnings=[T("rd_no_units")])


# ------------------------------------------------------------------------------------------------- allgemein
READERS = ((is_netzsch, read_netzsch), (is_trios, read_trios), (is_ta, read_ta), (is_mettler, read_mettler),
           (is_pyris, read_pyris))


def read_thermal(path) -> dict:
    """Bekanntes Format lesen; sonst ValueError mit dem Hinweis auf die Spaltenwahl."""
    for test, read in READERS:
        if test(path):
            return read(path)
    raise ValueError(T("rd_th_unknown", name=Path(path).name))


def inspect(path, table: int | None = None, dec: str | None = None) -> dict:
    """Spalten einer freien Textdatei -> wie `echem_text.inspect`, Vorschlag nur für Spalten, deren Name und Einheit eine Größe
    eindeutig nennen."""
    d = TD.find_tables(path, dec=dec)
    tabs = d["tables"]
    k, t = TD.pick(d, table, Path(path).name, view=True)
    cols, prop, amb = [], {}, {}
    for i, (h, n, u) in enumerate(zip(t["heads"], t["names"], t["units"])):
        cols.append({"index": i, "head": h, "name": n, "unit": unit_of(u), "first": [float(x) for x in t["data"][:3, i]]})
        q = quantity(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", n), unit_of(u))
        if q:
            amb.setdefault(q, []).append(i)
    prop = {q: v[0] for q, v in amb.items() if len(v) == 1}
    miss = ([] if {"T", "t"} & set(prop) else ["T"]) + ([] if {"mass", "mass_pct", "hf"} & set(prop) else ["mass/hf"])
    return {"columns": cols, "proposal": prop, "ambiguous": {q: v for q, v in amb.items() if len(v) > 1},
            "missing": miss + (["table"] if len(tabs) > 1 and table is None else []), "n_tables": len(tabs), "table": k,
            "n": len(t["data"]), "dec": d["dec"], "encoding": d["encoding"]}


_ALLOWED = {"t": ("s", "min", "h"), "T": ("°C", "K"), "T_ref": ("°C", "K"), "mass": MASS, "mass_pct": PCT, "hf": HEAT}


def read_columns(path, columns: dict, units: dict | None = None, table: int | None = None, dec: str | None = None) -> dict:
    """Bestätigte Spaltenwahl {Größe: Index} mit Einheiten für Spalten ohne Angabe im Kopf."""
    name = Path(path).name
    d = TD.find_tables(path, dec=dec)
    _, t = TD.pick(d, table, name)
    q, units = {}, units or {}
    if (not {"T", "t"} & set(columns) or not {"mass", "mass_pct", "hf"} & set(columns) or not set(columns) <= set(_ALLOWED)
            or len(set(columns.values())) != len(columns) or any(not 0 <= i < t["data"].shape[1] for i in columns.values())):
        raise ValueError(T("rd_ec_choice", name=name))
    ok = np.isfinite(t["data"][:, list(columns.values())]).all(axis=1)
    for k, i in columns.items():
        own, given = unit_of(t["units"][i]), unit_of(units.get(k, ""))
        if own and given and own != given:
            raise ValueError(T("rd_unit_conflict", name=name, col=t["heads"][i], unit=given))
        if (own or given) not in _ALLOWED[k]:
            raise ValueError(T("rd_unit_missing", name=name, col=t["heads"][i] or str(i + 1)))
        q[k] = {"v": t["data"][ok, i], "unit": own or given, "head": t["heads"][i]}
    warn = [] if ok.all() else [T("rd_rows_skipped", n=int((~ok).sum()), m=len(ok))]
    return _out("columns", [{"label": "", "q": q, "segment": None}], warnings=warn)
