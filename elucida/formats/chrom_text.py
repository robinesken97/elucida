"""elucida/formats/chrom_text.py - HPLC-/GC-Chromatogramme aus Textexporten: Shimadzu LabSolutions (ASCII), Agilent (CSV einer
Wellenlängentabelle, CHROMTAB.CSV), Thermo Chromeleon (Text), Waters Empower (.arw, ein Kanal); sonst über Spaltenwahl.

Rückgabe: dict(source, signals=[dict(t, y, t_unit, y_unit, detector, channel, wavelength [nm] | None, label)], peaks=[dict(
detector, columns, rows (Text wie in der Datei))], skipped=[(Abschnitt, Grund)], warnings). Zeit und Signal bleiben in der
Einheit der Datei; steht keine da, ist sie "" und der Nutzer trägt sie ein. Einzige Rechnung: Shimadzu nennt zu ganzzahligen
Werten einen „Intensity Multiplier“, y = Wert · Faktor in der genannten Einheit. Peaktabellen sind Integrale des Geräts:
Flächen-% sind keine Massen-%, die Spaltennamen der Datei bleiben stehen.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.formats import textdata as TD


def _signal(t, y, t_unit="", y_unit="", detector="", channel="", wavelength=None, label=""):
    return {"t": t, "y": y, "t_unit": t_unit, "y_unit": y_unit, "detector": detector, "channel": channel,
            "wavelength": wavelength, "label": label or " ".join(s for s in (detector, channel) if s)}


def _out(source, signals, **kw):
    return {"source": source, "signals": signals, "peaks": [], "skipped": [], "warnings": [], **kw}


def _monotonic(t, name, line):
    if len(t) < 2 or np.any(np.diff(t) < 0) or not np.isfinite(t).all():
        raise ValueError(T("rd_time_order", name=name, line=line))


# ------------------------------------------------------------------------------------------------- Shimadzu LabSolutions
_SH_CURVE = re.compile(r"(LC |GC |PDA Multi )?Chromatogram\s*\((.+)\)")


def is_shimadzu(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return any(re.fullmatch(r"\[[^\[\]]*Chromatogram[^\[\]]*\]", ln.strip().rstrip(",")) for ln in lines)


def read_shimadzu(path) -> dict:
    """LabSolutions-ASCII: Abschnitte „[…]“, Angaben „Name<Trenner>Wert“, je Kurve „R.Time (min)<Trenner>Intensity“. „# of
    Points“ muss zur Zeilenzahl passen (abgeschnittene Datei). PDA-3D-Tabellen werden übergangen und genannt."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    marks = [k for k, ln in enumerate(lines) if re.fullmatch(r"\[[^\[\]]+\]", ln.strip().rstrip(","))]
    out = _out("Shimadzu LabSolutions", [])
    for k, end in zip(marks, marks[1:] + [len(lines)]):
        sec = lines[k].strip().rstrip(",")[1:-1].strip()
        body = lines[k + 1:end]
        m = re.fullmatch(r"Peak Table\s*\((.+)\)", sec)
        if m:
            p = _sh_peaks(body, m[1])
            if p:
                out["peaks"].append(p)
            continue
        m = _SH_CURVE.fullmatch(sec)
        if m:
            sig = _sh_curve(body, k + 2, m, name)
            if sig is not None:
                out["signals"].append(sig)
                if sig["y_unit"] == "mAU" and np.abs(sig["y"]).max() > 1e4:      # über 10 Absorbanzeinheiten misst kein Gerät
                    out["warnings"].append(T("rd_chrom_mau", label=sig["label"], v=f"{np.abs(sig['y']).max():.0f}"))
            else:
                out["warnings"].append(T("rd_col_empty", cols=sec))
        elif re.search(r"3D|MS ?Spectrum|MS Chromatogram", sec):
            out["skipped"].append((sec, T("rd_skip_3d") if "3D" in sec else T("rd_skip_section")))
    if not out["signals"]:
        raise ValueError(T("rd_chrom_none", name=name))
    return out


def _sh_curve(body, first, m, name):
    h = next((i for i, ln in enumerate(body) if re.match(r"R\.Time\s*\(\w+\)", ln.strip())), None)
    if h is None:
        raise ValueError(T("rd_chrom_section", name=name, sec=m[0]))
    head = body[h].strip()
    sep = "\t" if "\t" in head else "," if "," in head else ";"
    if len([x for x in TD.split(head, sep) if x]) != 2:
        raise ValueError(T("rd_chrom_section", name=name, sec=m[0]))
    par = {}
    for ln in body[:h]:
        f = TD.split(ln, sep)
        if len(f) > 1 and f[0]:
            par[f[0]] = f[1]
    rows, end = TD.rows_from(body, h + 1, sep, name)
    if any(ln.strip() for ln in body[h + 1 + len(rows):]):
        raise ValueError(T("rd_not_number", name=name, line=first + end, text=body[end][:30]))
    npt = par.get("# of Points", "")
    if npt.isdigit() and int(npt) != len(rows):
        raise ValueError(T("rd_points", name=name, sec=m[0], n=len(rows), m=int(npt)))
    if not rows:
        return None
    a, dec = TD.to_array(rows, sep, name, 2, None, first + h + 1)
    _monotonic(a[:, 0], name, first + h + 1)
    y, unit = a[:, 1], TD.norm_unit(par.get("Intensity Units", ""))
    if unit:
        mult = par.get("Intensity Multiplier", "")
        pat_dec = "," if "," in mult else "."
        if not TD.is_num(mult, pat_dec):                    # Einheit ohne Faktor: Größe der Zahlen unklar
            raise ValueError(T("rd_chrom_multiplier", name=name, sec=m[0]))
        y = y * TD.to_float(mult, pat_dec)
    lam = par.get("Wavelength(nm)", "").replace(",", ".")
    det, _, ch = m[2].rpartition("-Ch")
    return _signal(a[:, 0], y, TD.split_unit(TD.split(head, sep)[0])[1], unit, det or (m[1] or "").strip().replace(
        "PDA Multi", "PDA"), f"Ch{ch}" if det else m[2], float(lam) if TD.is_num(lam, ".") else None)


def _sh_peaks(body, det):
    h = next((i for i, ln in enumerate(body) if ln.startswith("Peak#")), None)
    if h is None:
        return None
    sep = "\t" if "\t" in body[h] else ","
    cols = TD.split(body[h], sep)
    rows = []
    for ln in body[h + 1:]:
        f = TD.split(ln, sep)
        if not f or not f[0].isdigit():
            break
        rows.append((f + [""] * len(cols))[:len(cols)])
    return {"detector": det, "columns": cols, "rows": rows}


# ------------------------------------------------------------------------------------------------- Agilent
def is_agilent(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return lines[0].startswith('"Path","File","Date Acquired"') or _lam_head(lines[0]) is not None


def _lam_head(line):
    """„,220.00000,254.00000“ (leeres erstes Feld, dann Wellenlängen) -> [nm] oder None."""
    f = line.split(",")
    if len(f) < 2 or f[0].strip() or not all(re.fullmatch(r"\s*\d{3,4}\.\d+\s*", x) for x in f[1:]):
        return None
    v = [float(x) for x in f[1:]]
    return v if all(150 <= x <= 1200 for x in v) and v == sorted(v) else None


def read_agilent(path) -> dict:
    """Zwei belegte Formen: (1) CSV mit den Wellenlängen in der ersten Zeile und der Zeit in der ersten Spalte (DAD-Export
    der ChemStation, UTF-16), ein Signal je Wellenlänge; (2) CHROMTAB.CSV mit Kopfzeilen „Path“,„File“,… und Abschnitten „TIC: …“ /
    „Signal: …“, auch mehrere Läufe. Einheiten nennt keine der beiden: t_unit und y_unit bleiben leer."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    lam = _lam_head(lines[0])
    if lam is not None:
        rows, end = TD.rows_from(lines, 1, ",", name)
        if any(ln.strip() for ln in lines[end:]) or not rows:
            raise ValueError(T("rd_not_number", name=name, line=end + 1, text=lines[min(end, len(lines) - 1)][:30]))
        a, _ = TD.to_array(rows, ",", name, len(lam) + 1, ".", 2)
        if np.isnan(a).any():
            raise ValueError(T("rd_ragged", name=name, line=2 + int(np.where(np.isnan(a).any(axis=1))[0][0]), n=0, m=len(lam) + 1))
        _monotonic(a[:, 0], name, 2)
        return _out("Agilent CSV", [_signal(a[:, 0], a[:, i + 1], wavelength=w, label=f"{w:g} nm")
                                    for i, w in enumerate(lam)], warnings=[T("rd_no_units")])
    if not lines[0].startswith('"Path","File","Date Acquired"'):
        raise ValueError(T("rd_chrom_none", name=name))
    sigs, run, i = [], 0, 0
    while i < len(lines):
        ln = lines[i].strip()
        if not ln:
            i += 1
        elif ln.startswith('"Path","File"'):
            run += 1
            i += 2                                         # Kopf und Wertezeile (Pfad, Probe: nicht übernommen)
        else:
            f = next(csv.reader([ln]))
            m = re.fullmatch(r"(TIC|Signal): .*[\\/]([^\\/]+)", f[0]) if len(f) == 1 else None
            rows, end = TD.rows_from(lines, i + 1, ",", name) if m else ([], i)
            if not rows:
                raise ValueError(T("rd_not_number", name=name, line=i + 1, text=ln[:30]))
            a, _ = TD.to_array(rows, ",", name, 2, ".", i + 2)
            _monotonic(a[:, 0], name, i + 2)
            sigs.append(_signal(a[:, 0], a[:, 1], detector="TIC" if m[1] == "TIC" else m[2].rsplit(".", 1)[0],
                                channel=str(run)))
            i = end
    if not sigs:
        raise ValueError(T("rd_chrom_none", name=name))
    if run == 1:
        for s in sigs:
            s["channel"], s["label"] = "", s["detector"]
    return _out("Agilent CHROMTAB", sigs, warnings=[T("rd_no_units")])


# ------------------------------------------------------------------------------------------------- Chromeleon
def is_chromeleon(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return any(ln.strip() == "Chromatogram Data:" for ln in lines[:200])


def read_chromeleon(path) -> dict:
    """Chromeleon-7-Textexport eines Kanals: „Time (min)<Tab>Step (s)<Tab>Value (mAU)“ nach „Chromatogram Data:“; Dezimalkomma
    oder -punkt. „Data Points“ muss zur Zeilenzahl passen. Die Wellenlänge steht nicht als eigenes Feld fest: nur der Text von
    „Signal Info“ wird durchgereicht (signal_info)."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    k = next((i for i, ln in enumerate(lines) if ln.strip() == "Chromatogram Data:"), None)
    if k is None or k + 1 >= len(lines):
        raise ValueError(T("rd_chrom_none", name=name))
    heads = TD.split(lines[k + 1], "\t")
    par = {}
    for ln in lines[:k]:
        f = ln.split("\t")
        if len(f) > 1:
            par.setdefault(f[0].strip(), f[1].strip())
    pairs = [TD.split_unit(h) for h in heads]
    names = [p[0] for p in pairs]
    if names.count("Time") != 1 or names.count("Value") != 1:
        raise ValueError(T("rd_chrom_section", name=name, sec="Chromatogram Data"))
    rows, end = TD.rows_from(lines, k + 2, "\t", name)
    if any(ln.strip() for ln in lines[end:]):
        raise ValueError(T("rd_not_number", name=name, line=end + 1, text=lines[end][:30]))
    npt = par.get("Data Points", "")
    if npt.isdigit() and int(npt) != len(rows):
        raise ValueError(T("rd_points", name=name, sec="Chromatogram Data", n=len(rows), m=int(npt)))
    if not rows:
        raise ValueError(T("rd_chrom_none", name=name))
    # Dezimalzeichen der ganzen Datei: Kopfwerte derselben Ausgabe belegen es, wenn die Tabelle mehrdeutig ist
    a, _ = TD.to_array(rows, "\t", name, len(heads), None, k + 3)
    it, iy = names.index("Time"), names.index("Value")
    _monotonic(a[:, it], name, k + 3)
    if np.isnan(a[:, iy]).any():
        raise ValueError(T("rd_col_empty", cols=heads[iy]))
    out = _out("Chromeleon", [_signal(a[:, it], a[:, iy], pairs[it][1], pairs[iy][1], par.get("Detector", ""),
                                      par.get("Channel", ""))])
    out["signal_info"] = par.get("Signal Info", "")
    return out


# ------------------------------------------------------------------------------------------------- Waters
def is_arw(path) -> bool:
    try:
        lines, _ = TD.read_lines(path)
    except (OSError, ValueError):
        return False
    return lines[0].startswith('"SampleName"\t') and len(lines) > 3


def read_arw(path) -> dict:
    """Waters Empower (.arw), ein Kanal: Zeile 1 Feldnamen, Zeile 2 Werte in Anführungszeichen, dann Zeit<Tab>Signal ohne
    Einheiten. 3D-Exporte (mehr als zwei Spalten) werden abgelehnt."""
    name = Path(path).name
    lines, _ = TD.read_lines(path)
    keys = TD.split(lines[0], "\t")
    vals = dict(zip(keys, TD.split(lines[1], "\t")))
    rows, end = TD.rows_from(lines, 2, "\t", name)
    if not rows or any(len(r) != 2 for r in rows) or any(ln.strip() for ln in lines[end:]):
        raise ValueError(T("rd_chrom_section", name=name, sec=".arw"))
    a, _ = TD.to_array(rows, "\t", name, 2, None, 3)
    _monotonic(a[:, 0], name, 3)
    return _out("Waters Empower", [_signal(a[:, 0], a[:, 1], channel=vals.get("Channel", ""))], warnings=[T("rd_no_units")])


# ------------------------------------------------------------------------------------------------- allgemein
READERS = ((is_shimadzu, read_shimadzu), (is_chromeleon, read_chromeleon), (is_agilent, read_agilent), (is_arw, read_arw))


def read_chromatogram(path) -> dict:
    """Bekanntes Format lesen; sonst ValueError mit dem Hinweis auf die Spaltenwahl (`inspect`/`read_columns`)."""
    for test, read in READERS:
        if test(path):
            return read(path)
    raise ValueError(T("rd_chrom_unknown", name=Path(path).name))


def inspect(path, table: int | None = None, dec: str | None = None) -> dict:
    """Spalten einer freien Textdatei -> wie `echem_text.inspect`; Vorschlag „t“ (Zeitspalte) und „y“ (einzige andere)."""
    d = TD.find_tables(path, dec=dec)
    tabs = d["tables"]
    k, t = TD.pick(d, table, Path(path).name, view=True)
    cols = [{"index": i, "head": h, "name": n, "unit": u, "first": [float(x) for x in t["data"][:3, i]]}
            for i, (h, n, u) in enumerate(zip(t["heads"], t["names"], t["units"]))]
    ts = [c["index"] for c in cols if re.search(r"time|zeit|^t$|^rt$|r\.t", c["name"].strip(), re.I)]
    prop = {"t": ts[0]} if len(ts) == 1 else {}
    if prop and len(cols) == 2:
        prop["y"] = 1 - ts[0]
    miss = [q for q in ("t", "y") if q not in prop] + (["table"] if len(tabs) > 1 and table is None else [])
    return {"columns": cols, "proposal": prop, "missing": miss, "n_tables": len(tabs), "table": k, "n": len(t["data"]),
            "dec": d["dec"], "encoding": d["encoding"]}


def read_columns(path, t: int, y, t_unit: str = "", y_unit: str = "", table: int | None = None, dec: str | None = None) -> dict:
    """Bestätigte Spaltenwahl: t = Zeitspalte, y = Index oder Liste. Einheiten aus dem Kopf, sonst die Angabe des Nutzers;
    ohne Zeiteinheit: ValueError."""
    name = Path(path).name
    d = TD.find_tables(path, dec=dec)
    _, tb = TD.pick(d, table, name)
    ys = [y] if isinstance(y, int) else list(y)
    if not ys or any(not 0 <= i < tb["data"].shape[1] for i in (t, *ys)) or t in ys:
        raise ValueError(T("rd_ec_choice", name=name))
    own, given = tb["units"][t], TD.norm_unit(t_unit)
    if own and given and own != given:
        raise ValueError(T("rd_unit_conflict", name=name, col=tb["heads"][t], unit=given))
    tu = own or given
    if TD.UNITS.get(tu, ("",))[0] != "t":
        raise ValueError(T("rd_unit_missing", name=name, col=tb["heads"][t] or str(t + 1)))
    sigs = []
    for i in ys:
        ok = np.isfinite(tb["data"][:, t]) & np.isfinite(tb["data"][:, i])
        _monotonic(tb["data"][ok, t], name, tb["first"])
        sigs.append(_signal(tb["data"][ok, t], tb["data"][ok, i], tu, tb["units"][i] or TD.norm_unit(y_unit),
                            label=tb["names"][i]))
    return _out("columns", sigs)
