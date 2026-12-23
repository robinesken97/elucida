"""elucida/formats/echem_text.py - Elektrochemie aus Textexporten: BioLogic (.mpt), CH Instruments, Autolab NOVA, PalmSens
PSTrace; dazu ein allgemeiner Weg mit Spalten- und Einheitenwahl (`inspect`, `read_columns`).

Rückgabe wie `gamry.read_gamry`: dict(meta, cycles=[dict(E [V], I [A], T [s])]), fehlende Größen als NaN-Feld. Zusätzlich in
meta: source, columns (Größe -> Spaltenkopf der Datei), units (Größe -> Einheit der Datei), technique, reference (Text der Datei
oder ""), sign (siehe unten), warnings. scanrate in mV/s, nur wenn eindeutig angegeben.

Vorzeichen des Stroms: immer wie in der Datei, nie umgedreht. meta["sign"] = (Konvention, Beleg):
  („anodic+“, „doc“)      BioLogic: „Q charge, the charge passed during the oxidation step where the current is positive“
                          (EC-Lab Techniques and Applications Manual 10.38, Abschnitt CV)
  („anodic+“, „default“)  PSTrace: Vorgabe IUPAC, umschaltbar („Use polarographic conventions (default IUPAC)“, PSTrace-5.11-
                          Handbuch); die Datei nennt die Einstellung nicht
  (None, „“)              CH Instruments, NOVA, freie Spalten: steht nicht in der Datei
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.formats import textdata as TD

QUANTITIES = ("E", "I", "T", "cycle")                     # Größen des allgemeinen Wegs (T = Zeit)
_DIM = {"E": ("E",), "I": ("I", "J"), "T": ("t",)}
_NAMES = {"E": re.compile(r"potential|voltage|spannung|^<?ewe\b|^e$|^u$|^vf$", re.I),
          "I": re.compile(r"current|strom|^<?i>?$|^i\d$|^im$", re.I),
          "T": re.compile(r"\btime\b|\bzeit\b|^t$", re.I),
          "cycle": re.compile(r"cycle|zyklus|^scan$", re.I)}


def _meta(source, **kw):
    out = {"scanrate": None, "area": None, "date": "", "time": "", "convention": None, "source": source, "technique": "",
           "reference": "", "columns": {}, "units": {}, "sign": (None, ""), "warnings": []}
    out.update(kw)
    return out


def _cycle(n, E=None, I=None, t=None, **kw):              # noqa: E741
    nan = np.full(n, np.nan)
    return {"E": nan if E is None else E, "I": nan if I is None else I, "T": nan.copy() if t is None else t, **kw}


def _split_cycles(E, I, t, cyc, n):                        # noqa: E741
    """Ein Eintrag je Zyklusnummer in der Reihenfolge der Datei (cycle = Nummer); ohne Spalte ein Eintrag ohne Nummer."""
    if cyc is None:
        return [_cycle(n, E, I, t, cycle=None)]
    _, first = np.unique(cyc, return_index=True)
    out = []
    for c in cyc[np.sort(first)]:
        s = cyc == c
        out.append(_cycle(int(s.sum()), *(None if v is None else v[s] for v in (E, I, t)), cycle=int(c)))
    return out


# ------------------------------------------------------------------------------------------------- BioLogic EC-Lab
def is_mpt(path) -> bool:
    try:
        with open(path, "rb") as fh:
            return TD.decode(fh.read(200))[0].startswith("EC-Lab ASCII FILE")
    except OSError:
        return False


def read_mpt(path) -> dict:
    """BioLogic EC-Lab ASCII (.mpt): „Nb header lines : n“, Zeile n = Spaltenköpfe, danach Zahlen mit Tabulator, Dezimalpunkt
    oder -komma je nach Windows. Spalten nach Namen: Ewe (auch <Ewe>), I (sonst <I>), time, cycle number. Impedanz und
    Dateien ohne Messpunkte werden abgelehnt. Fläche: EC-Lab schreibt immer eine (Vorgabe 0,001 cm²), darum nur als
    meta["area_file"], nie als meta["area"]."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    m = re.search(r"Nb header lines\s*:\s*(\d+)", lines[1]) if len(lines) > 1 else None
    if not lines[0].startswith("EC-Lab ASCII FILE") or not m or int(m[1]) > len(lines) or int(m[1]) < 3:
        raise ValueError(T("rd_mpt_head", name=name))
    n = int(m[1])
    heads = [h.strip() for h in lines[n - 1].split("\t")]
    while heads and not heads[-1]:
        heads.pop()
    # „<Ewe/V>“ und „<Ewe>/V“ sind dieselbe Größe (Schreibweise der Version)
    col = {}
    for k, h in enumerate(heads):
        col.setdefault(re.sub(r"^<([^<>/]+)/([^<>]+)>$", r"<\1>/\2", h), k)
    if "freq/Hz" in col and "Re(Z)/Ohm" in col:
        raise ValueError(T("rd_ec_impedance", name=name))
    kE = next((k for k in ("Ewe/V", "<Ewe>/V") if k in col), None)
    kI = next((k for k in ("I/mA", "<I>/mA") if k in col), None)
    if kE is None:
        raise ValueError(T("rd_ec_columns", name=name, cols=", ".join(heads[:12])))
    body = [ln.split("\t") for ln in lines[n:] if ln.strip()]
    if not body:
        raise ValueError(T("rd_ec_empty", name=name))
    need = [c for c in (kE, kI, "time/s", "cycle number") if c in col]
    rows = [[r[col[c]].strip() if col[c] < len(r) else "" for c in need] for r in body]
    dec = TD.decimal_of(rows, "\t", name)
    a, _ = TD.to_array(rows, "\t", name, len(need), dec, n + 1)
    if np.isnan(a).any():                                  # abgeschnittene letzte Zeile, leere Felder
        raise ValueError(T("rd_ragged", name=name, line=n + 1 + int(np.where(np.isnan(a).any(axis=1))[0][0]),
                           n=len(body[int(np.where(np.isnan(a).any(axis=1))[0][0])]), m=len(heads)))
    v = {c: a[:, i] for i, c in enumerate(need)}
    meta = _meta("BioLogic EC-Lab", sign=("anodic+", "doc"), columns={"E": kE}, units={"E": "V"})
    if n > 4:
        meta["technique"] = lines[3].strip()
    for ln in lines[:n - 1]:
        for key, pat in (("reference", r"Reference electrode\s*:\s*(.+)"),
                         ("start", r"Acquisition started on\s*:\s*(.+)")):
            m = re.match(pat, ln.strip())
            if m:
                meta[key] = m[1].strip()
        m = re.match(r"Electrode surface area\s*:\s*([\d.,]+)\s*cm", ln.strip())
        if m:
            meta["area_file"] = float(m[1].replace(",", "."))
    meta["date"], _, meta["time"] = meta.get("start", "").partition(" ")     # Tag/Monat je nach Windows: nur Text
    meta["scanrate"] = _mpt_rate(lines[:n - 1])
    I = v[kI] * 1e-3 if kI else None                       # noqa: E741
    if kI:
        meta["columns"]["I"], meta["units"]["I"] = kI, "mA"
    else:
        meta["warnings"].append(T("rd_ec_no_current"))
    if "time/s" in v:
        meta["columns"]["T"], meta["units"]["T"] = "time/s", "s"
    if "cycle number" in v:
        meta["columns"]["cycle"] = "cycle number"
    return {"meta": meta, "cycles": _split_cycles(v[kE], I, v.get("time/s"), v.get("cycle number"), len(a))}


def _mpt_rate(head):
    """Vorschub [mV/s] aus „dE/dt“ und „dE/dt unit“ (Spalten zu je 20 Zeichen, eine je Sequenz); None, wenn er fehlt, die
    Einheit unbekannt ist oder die Sequenzen verschiedene Werte haben."""
    val = next((ln[20:].split() for ln in head if re.match(r"dE/dt\s{2,}", ln)), None)
    unit = next((ln[20:].split() for ln in head if re.match(r"dE/dt unit\s", ln)), None)
    if not val or not unit or len(val) != len(unit):
        return None
    f = {"mV/s": 1.0, "V/s": 1000.0, "mV/mn": 1.0 / 60.0}
    try:
        rates = {round(float(v.replace(",", ".")) * f[u], 9) for v, u in zip(val, unit)}
    except (KeyError, ValueError):
        return None
    return rates.pop() if len(rates) == 1 else None


# ------------------------------------------------------------------------------------------------- CH Instruments
_CHI_HEAD = re.compile(r"(?:Potential|Current|Time|Charge|i\d|Q\d)[^,\t/]*/\S+?(?:(?:,\s*|\t|\s+)[^,\t/]+/[^,\t\s]+)*,?")


def _chi_head(lines):
    """Zeile der Spaltenköpfe („Potential/V, Current/A“) -> Index oder None."""
    return next((k for k, ln in enumerate(lines) if _CHI_HEAD.fullmatch(ln.strip())
                 and len(re.findall(r"/", ln)) >= 2), None)


def is_chi(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    head = lines[:400]
    if any(re.match(r"Instrument Model:\s*CHI", ln) for ln in head):
        return True
    return _chi_head(head) is not None and any(re.match(r"(?:Init|High|Low|Final) E \(V\)\s*=", ln) for ln in head)


def read_chi(path) -> dict:
    """CH-Instruments-Textdatei: Kopf (Datum, Verfahren, „Name (Einheit) = Wert“), Zeile „Potential/V, Current/A[, Charge/C,
    Time/s]“, Zahlen mit Komma, Tabulator oder Leerzeichen (Handbuch „Text File Format“; untereinander geschriebene Werte
    werden nicht gelesen). Zwei Arbeitselektroden: I = i1, I2 = i2. „Segment“ ist die Zahl der Durchläufe
    („each is half cycle“, Handbuch 900D), meta["segments"] nennt sie. Bei mehr als zwei teilt `_chi_cycles` in Zyklen, wenn die
    Umkehrpunkte der Daten zu den Angaben im Kopf passen (meta["split"]); sonst bleibt die Kurve ein Stück. Nennt der Kopf mehr Spalten, als Werte da sind (Time/s
    ohne Zahlen kommt vor), fehlen die letzten; das steht in warnings."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    k = _chi_head(lines)
    if k is None:
        what = " ".join(lines[:300])
        raise ValueError(T("rd_ec_impedance", name=name) if "Freq/Hz" in what else T("rd_chi_head", name=name))
    heads = [h.strip() for h in re.split(r",\s*|\t|\s{2,}|\s(?=\S+/)", lines[k].strip().rstrip(",")) if h.strip()]
    i = k + 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    sep = next((s for s in (",", "\t", " ") if i < len(lines) and TD.is_row(TD.split(lines[i], s), s)), None)
    rows, end = TD.rows_from(lines, i, sep, name) if sep else ([], i)
    if len(rows) < TD.MIN_ROWS:
        raise ValueError(T("rd_ec_empty", name=name))
    if any(ln.strip() for ln in lines[end:]):              # noch Text hinter den Zahlen: unbekannter Aufbau
        raise ValueError(T("rd_not_number", name=name, line=end + 1, text=next(ln for ln in lines[end:] if ln.strip())[:30]))
    n_val = len(rows[0])
    if any(len(r) != n_val for r in rows) or n_val > len(heads):
        bad = next((j for j, r in enumerate(rows) if len(r) != n_val), 0)
        raise ValueError(T("rd_ragged", name=name, line=i + 1 + bad, n=len(rows[bad]), m=len(heads)))
    a, _ = TD.to_array(rows, sep, name, n_val, None, i + 1)
    par = {}
    for ln in lines[:k]:
        m = re.fullmatch(r"\s*(.+?)\s*=\s*(\S+)\s*", ln)
        if m and re.search(r"\(|Segment|Init P/N", m[1]):
            par.setdefault(m[1], m[2])
    meta = _meta("CH Instruments")
    if re.match(r"[A-Z][a-z]+\.? \d{1,2}, \d{4}", lines[0]):
        m = re.match(r"(.+?\d{4})\s+([\d:]+)", lines[0])
        meta["date"], meta["time"] = (m[1], m[2]) if m else (lines[0].strip(), "")
        meta["technique"] = lines[1].strip()
    rate = par.get("Scan Rate (V/s)")
    if rate and TD.is_num(rate, "."):
        meta["scanrate"] = float(rate) * 1000.0
    if (par.get("Segment") or "").isdigit():
        meta["segments"] = int(par["Segment"])
    if len(heads) > n_val:
        meta["warnings"].append(T("rd_col_empty", cols=", ".join(heads[n_val:])))
    got = {}
    for j, h in enumerate(heads[:n_val]):
        q, u = TD.split_unit(h)
        dim, f = TD.UNITS.get(u, ("", 1.0))
        key = {("Potential", "E"): "E", ("Current", "I"): "I", ("i1", "I"): "I", ("i2", "I"): "I2",
               ("Time", "t"): "T"}.get((q, dim))
        if key and key not in got:
            got[key] = a[:, j] * f
            meta["columns"][key], meta["units"][key] = h, u
    if "I" not in got and "E" not in got:
        raise ValueError(T("rd_ec_columns", name=name, cols=", ".join(heads)))
    c = _cycle(len(a), got.get("E"), got.get("I"), got.get("T"), cycle=None)
    if "I2" in got:
        c["I2"] = got["I2"]
    if "Pulse" in meta["technique"] or "Square Wave" in meta["technique"]:
        meta["pulse"] = "DPV" if meta["technique"].startswith("Differential Pulse") else \
            "SWV" if "Square Wave" in meta["technique"] else "pulse"
    cuts = _chi_cycles(c["E"], par) if "pulse" not in meta else None
    if cuts:
        meta["split"] = True
        parts = [{k: v[a:b] if isinstance(v, np.ndarray) else v for k, v in c.items()} for a, b in cuts]
        for n, p in enumerate(parts, 1):
            p["cycle"] = n
        if meta["segments"] % 2:
            parts[-1]["half"] = True
        return {"meta": meta, "cycles": parts}
    return {"meta": meta, "cycles": [c]}


def _chi_cycles(E, par):
    """Grenzen [(von, bis)] der Zyklen einer CHI-Kurve aus mehr als zwei Durchläufen: je zwei Durchläufe, der erste beginnt am
    Startpotential. None, wenn etwas nicht genau passt: erster Punkt = Init E, so viele Umkehrpunkte wie Segment − 1, abwechselnd bei
    High E und Low E. Ein Umkehrpunkt gehört zum Durchlauf, der dort beginnt; bei ungerader Zahl hat der letzte Zyklus nur einen."""
    try:
        n, (start, high, low) = int(par["Segment"]), (float(par[k]) for k in ("Init E (V)", "High E (V)", "Low E (V)"))
    except (KeyError, ValueError):
        return None
    if n < 3 or not np.isfinite(E).all():
        return None
    d = np.diff(E)
    i = np.flatnonzero(d)
    if len(i) < n:
        return None
    s = np.sign(d[i])
    turns = i[1:][s[1:] != s[:-1]]
    tol = 1.5 * float(np.median(np.abs(d[i]))) + 1e-9
    if len(turns) != n - 1 or abs(E[0] - start) > tol:
        return None
    up = s[0] > 0
    if any(abs(E[k] - (high if up == (j % 2 == 0) else low)) > tol for j, k in enumerate(turns)):
        return None
    b = [0, *(int(k) for k in turns[1::2]), len(E)]
    return list(zip(b[:-1], b[1:]))


# ------------------------------------------------------------------------------------------------- Autolab NOVA
NOVA_E, NOVA_EA, NOVA_I = "WE(1).Potential (V)", "Potential applied (V)", "WE(1).Current (A)"


def is_nova(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return any(NOVA_I in ln or NOVA_E in ln for ln in lines[:5])


def read_nova(path) -> dict:
    """Autolab NOVA, ASCII-Export: eine Kopfzeile, Spalten und Trenner legt der Nutzer beim Export fest, darum nur nach
    Namen: E = gemessenes „WE(1).Potential (V)“ (fehlt es, das angelegte „Potential applied (V)“, mit Hinweis), I = „WE(1).Current
    (A)“, „Time (s)“, „Scan“. Einmalwerte (Grenzen, Vorschub) stehen in eigenen Spalten „Column n“ ohne Bedeutung im
    Namen; nur eine einzige Spalte mit Einheit V/s und einem Wert gilt als Vorschub."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    k = next((i for i, ln in enumerate(lines[:5]) if NOVA_I in ln or NOVA_E in ln), None)
    if k is None:
        raise ValueError(T("rd_nova_head", name=name))
    sep = next((s for s in ("\t", ";", ",") if s in lines[k]), "\t")
    heads = TD.split(lines[k], sep)
    rows = [TD.split(ln, sep) for ln in lines[k + 1:] if ln.strip()]
    if not rows:
        raise ValueError(T("rd_ec_empty", name=name))
    a, _ = TD.to_array(rows, sep, name, len(heads), None, k + 2)
    col = {}
    for j, h in enumerate(heads):
        if h in col and h in (NOVA_E, NOVA_EA, NOVA_I, "Time (s)", "Scan"):
            raise ValueError(T("rd_col_twice", name=name, col=h))
        col.setdefault(h, j)
    kE = NOVA_E if NOVA_E in col else NOVA_EA if NOVA_EA in col else None
    if kE is None and NOVA_I not in col:
        raise ValueError(T("rd_ec_columns", name=name, cols=", ".join(heads[:12])))
    meta = _meta("Autolab NOVA")
    if kE == NOVA_EA:
        meta["warnings"].append(T("rd_ec_applied"))
    need = {"E": kE, "I": NOVA_I if NOVA_I in col else None, "T": "Time (s)" if "Time (s)" in col else None,
            "cycle": "Scan" if "Scan" in col else None}
    v = {q: a[:, col[c]] for q, c in need.items() if c}
    if not {"E", "I", "T"} & set(v):
        raise ValueError(T("rd_ec_columns", name=name, cols=", ".join(heads[:12])))
    data = np.vstack([x for q, x in v.items() if q != "cycle"])
    empty = np.isnan(data).all(axis=0)                     # Zeilen, in denen nur andere Spalten Werte haben
    data = np.vstack(list(v.values()))
    if empty.all():
        raise ValueError(T("rd_ec_empty", name=name))
    if np.isnan(data[:, ~empty]).any():
        bad = int(np.where(np.isnan(data).any(axis=0) & ~empty)[0][0])
        raise ValueError(T("rd_ragged", name=name, line=k + 2 + bad, n=int(np.isfinite(data[:, bad]).sum()), m=len(v)))
    v = {q: x[~empty] for q, x in v.items()}
    meta["columns"] = {q: c for q, c in need.items() if c}
    meta["units"] = {q: u for q, u in (("E", "V"), ("I", "A"), ("T", "s")) if q in v}
    if kE == NOVA_E and NOVA_EA in col:
        meta["applied"] = a[~empty, col[NOVA_EA]]          # angelegtes Potential, nie mit dem gemessenen vermischt
    rates = [set(np.round(x[np.isfinite(x)], 12)) for h, j in col.items() if TD.split_unit(h)[1] in ("V/s", "mV/s")
             for x in [a[:, j] * TD.UNITS[TD.split_unit(h)[1]][1] * 1000.0]]
    if len(rates) == 1 and len(rates[0]) == 1 and next(iter(rates[0])) > 0:
        meta["scanrate"] = float(next(iter(rates[0])))
    return {"meta": meta, "cycles": _split_cycles(v.get("E"), v.get("I"), v.get("T"), v.get("cycle"), int((~empty).sum()))}


# ------------------------------------------------------------------------------------------------- PalmSens PSTrace
_PS_DATE = "Date and time measurement:"


def is_pstrace(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return any(ln.startswith(_PS_DATE) for ln in lines[:60])


def read_pstrace(path) -> dict:
    """PalmSens PSTrace, CSV-Export (UTF-16 oder UTF-8): je Kurve zwei Spalten nebeneinander, darüber Titel, „Date and time
    measurement:“ und die Einheitenzeile („V,µA,V,µA“), die die Spaltenpaare festlegt. Jede Kurve ist ein Eintrag mit title,
    date, scan („Scan n“ im Titel). Titel dürfen Kommas enthalten: sie werden an „,,“ getrennt und nur benutzt, wenn ihre
    Zahl zu den Kurven passt. Impedanz und andere Paare als E/I, t/I, t/E werden abgelehnt."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    k = next((i for i, ln in enumerate(lines[:60]) if ln.startswith(_PS_DATE)), None)
    if k is None or k + 1 >= len(lines):
        raise ValueError(T("rd_ps_head", name=name))
    if sum(ln.startswith(_PS_DATE) for ln in lines) != 1:  # Messungen untereinander: unbekannter Aufbau
        raise ValueError(T("rd_ps_head", name=name))
    units = [TD.norm_unit(u) for u in lines[k + 1].split(",")]
    while units and not units[-1]:
        units.pop()
    dims = [TD.UNITS.get(u, ("?",))[0] for u in units]
    pairs = [tuple(dims[i:i + 2]) for i in range(0, len(dims), 2)]
    if not pairs or len(dims) % 2 or not set(pairs) <= {("E", "I"), ("t", "I"), ("t", "E")}:
        raise ValueError(T("rd_ps_units", name=name, units=lines[k + 1].strip()[:60]))
    rows = [TD.split(ln, ",") for ln in lines[k + 2:]]
    while rows and not any(rows[-1]):
        rows.pop()
    if not rows:
        raise ValueError(T("rd_ec_empty", name=name))
    a, _ = TD.to_array(rows, ",", name, len(units), ".", k + 3)
    titles = [t.strip() for t in lines[k - 1].rstrip(",").split(",,")] if k else []
    dates = lines[k].split(",")[1::2]
    meta = _meta("PalmSens PSTrace", sign=("anodic+", "default"))
    if len(titles) != len(pairs):
        if len(pairs) > 1:
            meta["warnings"].append(T("rd_ps_titles", n=len(titles), m=len(pairs)))
        titles = titles if len(pairs) == 1 else [""] * len(pairs)
    if len(pairs) == 1 and len(titles) > 1:
        titles = [lines[k - 1].strip().rstrip(",")]
    curves = []
    for i, (dx, dy) in enumerate(pairs):
        x, y = a[:, 2 * i], a[:, 2 * i + 1]
        ok = np.isfinite(x) & np.isfinite(y)
        n = int(ok.sum())
        if (np.isfinite(x) != np.isfinite(y)).any() or not ok[:n].all():      # Lücke mitten in der Kurve
            raise ValueError(T("rd_ragged", name=name, line=k + 3 + int(np.where(~ok)[0][0]), n=1, m=2))
        if not n:
            meta["warnings"].append(T("rd_col_empty", cols=titles[i] or str(i + 1)))
            continue
        x, y = x[:n] * TD.UNITS[units[2 * i]][1], y[:n] * TD.UNITS[units[2 * i + 1]][1]
        got = {{"E": "E", "I": "I", "t": "t"}[dx]: x, {"E": "E", "I": "I"}[dy]: y}
        m = re.search(r"\bScan (\d+)\b", titles[i])
        curves.append(_cycle(n, got.get("E"), got.get("I"), got.get("t"), cycle=int(m[1]) if m else None, title=titles[i],
                             date=dates[i].strip() if i < len(dates) else ""))
    if not curves:
        raise ValueError(T("rd_ec_empty", name=name))
    for q, d in (("E", "E"), ("I", "I"), ("T", "t")):
        u = sorted({units[j] for j, x in enumerate(dims) if x == d})
        if u:
            meta["columns"][q], meta["units"][q] = "/".join(u), "/".join(u)
    meta["date"], _, meta["time"] = curves[0]["date"].partition(" ")
    pulse = {"DPV" if "Differential Pulse" in t or "DPV" in t else "SWV" if "Square Wave" in t or "SWV" in t else ""
             for t in (c["title"] for c in curves)}
    if len(pulse) == 1 and "" not in pulse:
        meta["pulse"] = pulse.pop()
    return {"meta": meta, "cycles": curves}


# ------------------------------------------------------------------------------------------------- allgemeiner Weg
READERS = ((is_mpt, read_mpt), (is_pstrace, read_pstrace), (is_nova, read_nova), (is_chi, read_chi))


def read_echem(path) -> dict:
    """Textexport eines bekannten Geräts. Unbekannt: ValueError mit dem Hinweis auf die Spaltenwahl (`inspect`)."""
    for test, read in READERS:
        if test(path):
            return read(path)
    raise ValueError(T("rd_ec_unknown", name=Path(path).name))


def inspect(path, table: int | None = None, dec: str | None = None) -> dict:
    """Spalten einer beliebigen Textdatei -> dict(columns=[dict(index, head, name, unit, first=[…])], proposal={Größe: Index},
    ambiguous={Größe: [Indizes]}, missing=[Größen], n_tables, table, n, dec, encoding).

    Der Vorschlag nennt eine Größe nur, wenn genau eine Spalte nach Namen und Einheit passt; er wird nie von selbst
    benutzt. Mehrere Tabellen ohne `table`: nur n_tables und die größte als Ansicht, missing enthält „table“."""
    d = TD.find_tables(path, dec=dec)
    tabs = d["tables"]
    k, t = TD.pick(d, table, Path(path).name, view=True)
    cols = [{"index": i, "head": h, "name": n, "unit": u, "first": [float(x) for x in t["data"][:3, i]]}
            for i, (h, n, u) in enumerate(zip(t["heads"], t["names"], t["units"]))]
    proposal, ambiguous = {}, {}
    for q in QUANTITIES:
        hits = [c["index"] for c in cols if _NAMES[q].search(c["name"].strip())
                and (q == "cycle" or not c["unit"] or TD.UNITS.get(c["unit"], ("?",))[0] in _DIM[q])]
        if len(hits) == 1:
            proposal[q] = hits[0]
        elif hits:
            ambiguous[q] = hits
    missing = [q for q in ("E", "I") if q not in proposal]
    if len(tabs) > 1 and table is None:
        missing.append("table")
    return {"columns": cols, "proposal": proposal, "ambiguous": ambiguous, "missing": missing, "n_tables": len(tabs),
            "table": k, "n": len(t["data"]), "dec": d["dec"], "encoding": d["encoding"]}


def read_columns(path, columns: dict, units: dict | None = None, table: int | None = None, dec: str | None = None) -> dict:
    """Vom Nutzer bestätigte Spaltenwahl lesen: columns = {„E“: Index, „I“: …, „T“: …, „cycle“: …}, units = {Größe: Einheit}
    für Spalten ohne Einheit im Kopf (ein Widerspruch zum Kopf wird abgelehnt). Stromdichte bleibt Stromdichte: Schlüssel J
    [A/cm²] statt I. Rückgabe wie die anderen Leser."""
    name = Path(path).name
    d = TD.find_tables(path, dec=dec)
    _, t = TD.pick(d, table, name)
    units = units or {}
    if not {"E", "I"} & set(columns) or len(set(columns.values())) != len(columns):
        raise ValueError(T("rd_ec_choice", name=name))
    meta, v = _meta("columns"), {}
    for q, i in columns.items():
        if q not in QUANTITIES or not 0 <= i < t["data"].shape[1]:
            raise ValueError(T("rd_ec_choice", name=name))
        x = t["data"][:, i]
        meta["columns"][q] = t["heads"][i] or str(i + 1)
        if q == "cycle":
            v[q] = x
            continue
        given, own = TD.norm_unit(units.get(q)), t["units"][i]
        if given and own and given != own and own in TD.UNITS:
            raise ValueError(T("rd_unit_conflict", name=name, col=t["heads"][i], unit=given))
        u = given or own
        dim, f = TD.UNITS.get(u, ("", 1.0))
        if dim not in _DIM[q]:
            raise ValueError(T("rd_unit_missing", name=name, col=t["heads"][i] or str(i + 1)))
        v["J" if dim == "J" else q] = x * f
        meta["units"][q] = u
    ok = np.isfinite(np.vstack(list(v.values()))).all(axis=0)
    if not ok.all():
        meta["warnings"].append(T("rd_rows_skipped", n=int((~ok).sum()), m=len(ok)))
    v = {q: x[ok] for q, x in v.items()}
    cyc = v.get("cycle")
    if cyc is not None and np.any(cyc != np.round(cyc)):
        raise ValueError(T("rd_cycle_int", name=name, col=meta["columns"]["cycle"]))
    cycles = _split_cycles(v.get("E"), v.get("I"), v.get("T"), cyc, int(ok.sum()))
    if "J" in v:
        for c, part in zip(cycles, _split_cycles(None, v["J"], None, cyc, int(ok.sum()))):
            c["J"] = part["I"]
    return {"meta": meta, "cycles": cycles}
