"""
elucida/formats/epr.py - CW-EPR-Dateien: Bruker BES3T (.dsc/.DTA, 2D mit .YGF), Bruker WinEPR (.par/.spc), ASCII (MS400, EasySpin), EasySpin-Parameter.
"""
from __future__ import annotations

import re
from pathlib import Path
import numpy as np


def _dsc(path):
    out = {}
    for ln in Path(path).read_text(encoding="latin-1", errors="replace").splitlines():
        m = re.match(r"^([A-Za-z][A-Za-z0-9_]{1,15})\s+(.*)$", ln.strip())
        if m and not ln.startswith(("*", "#", ".")):
            out[m.group(1)] = m.group(2).strip().strip("'")
    return out


def _f(h, key, default=None):
    try:
        return float(h[key])
    except (KeyError, ValueError, TypeError):
        return default


def _conv_ms(h):
    """Konversionszeit [ms]: SPTP (Standardschicht, s je Punkt), sonst Xepr „ConvTime 40.96 ms“; andere Einheit -> None."""
    if _f(h, "SPTP") is not None:
        return _f(h, "SPTP") * 1000.0
    m = re.match(r"^([-+0-9.eE]+)\s*(ms|s)$", h.get("ConvTime", "").strip())
    return None if not m else float(m.group(1)) * (1000.0 if m.group(2) == "s" else 1.0)


def _gain_db(h):
    """Empfängerverstärkung [dB] aus RCAG (Zahl, auch „60 dB“); andere Einheit -> None."""
    m = re.match(r"^([-+0-9.eE]+)\s*(dB)?$", h.get("RCAG", "").strip())
    return float(m.group(1)) if m else None


_FMT = {"D": "f8", "F": "f4", "I": "i4", "S": "i2"}


def read_bes3t(path) -> list:
    """Bruker BES3T (.DSC/.dsc + .DTA): -> [dict(B [mT], I, meta)], bei 2D je Zeile ein Spektrum.
    Unterstützt: reelle Daten, lineare x-Achse (IDX), D/F/I-Formate, Byte-Reihenfolge LIT/BIG."""
    p = Path(path)
    dsc = next((p.with_suffix(s) for s in (".dsc", ".DSC") if p.with_suffix(s).exists()), None)
    dta = next((p.with_suffix(s) for s in (".DTA", ".dta") if p.with_suffix(s).exists()), None)
    if dsc is None or dta is None:
        raise ValueError(f"{p.name}: .dsc und .DTA werden zusammen gebraucht")
    h = _dsc(dsc)
    if h.get("IKKF", "REAL") != "REAL":
        raise ValueError(f"{p.name}: komplexe Daten werden nicht unterstützt")
    nx, ny = int(_f(h, "XPTS", 0)), int(_f(h, "YPTS", 1) or 1)
    fmt = _FMT.get(h.get("IRFMT", "D"))
    unit = h.get("XUNI", "G").strip().lower()
    if fmt is None or h.get("BSEQ", "BIG") not in ("BIG", "LIT") or unit not in ("g", "mt", "t"):
        raise ValueError(f"{p.name}: unbekannte BES3T-Variante (IRFMT {h.get('IRFMT')}, BSEQ {h.get('BSEQ')}, "
                         f"XUNI {h.get('XUNI')})")
    order = "<" if h.get("BSEQ", "BIG") == "LIT" else ">"
    y = np.fromfile(dta, dtype=order + fmt).astype(float)
    if nx <= 1 or len(y) < nx * ny:
        raise ValueError(f"{p.name}: Datengröße passt nicht zur Beschreibung")
    if h.get("XTYP", "IDX") != "IDX":
        raise ValueError(f"{p.name}: nur lineare Feldachsen (XTYP IDX) werden unterstützt")
    B = _f(h, "XMIN", 0.0) + np.arange(nx) * _f(h, "XWID", 1.0) / (nx - 1)
    B = B / 10.0 if unit == "g" else (B * 1000.0 if unit == "t" else B)
    flip = nx > 1 and B[1] < B[0]                      # fallender Sweep: aufsteigend wie read_ascii
    yvals = None
    if ny > 1 and h.get("YTYP") == "IGD":
        ygf = next((p.with_suffix(s) for s in (".YGF", ".ygf") if p.with_suffix(s).exists()), None)
        if ygf is not None:
            yfmt = _FMT.get(h.get("YFMT", "D"))
            yvals = np.fromfile(ygf, dtype=order + yfmt) if yfmt else None
    meta = {"mw_GHz": (_f(h, "MWFQ") or 0) / 1e9 or None, "T_K": _f(h, "STMP"),
            "mod_mT": (_f(h, "B0MA") or 0) * 1000 or None, "power_mW": (_f(h, "MWPW") or 0) * 1000 or None,
            # Zahl der Scans: erledigte Scans der Aufnahme (Gerätelage), sonst Mittelungen des Deskriptors
            "n_scans": int(_f(h, "NbScansDone") or _f(h, "AVGS") or 0) or None,
            # Verstärkung und Konversionszeit nur zum Vergleich in der Spinzählung (nie umgerechnet)
            "gain_dB": _gain_db(h), "conv_ms": _conv_ms(h),
            "date": h.get("DATE", ""), "time": h.get("TIME", ""), "title": h.get("TITL", p.stem),
            "device": "Bruker BES3T"}
    out = []
    for k in range(ny):
        m = dict(meta)
        if yvals is not None and k < len(yvals):
            m["y"], m["y_name"], m["y_unit"] = float(yvals[k]), h.get("YNAM", ""), h.get("YUNI", "")
        I = y[k * nx:(k + 1) * nx]
        out.append({"B": B[::-1] if flip else B, "I": I[::-1] if flip else I, "meta": m})
    return out


def _esp_params(path):
    """Parameter einer WinEPR-Datei (.par, Zeilenende CR) -> dict oder {} (kein Kopf „DOS  Format“)."""
    try:
        raw = Path(path).read_bytes()[:100_000].decode("latin-1")
    except OSError:
        return {}
    lines = re.split(r"[\r\n]+", raw)
    if not re.fullmatch(r"DOS\s+Format\s*", lines[0]):
        return {}
    return {m[1]: m[2].strip() for m in (re.match(r"([A-Za-z]{2,12})\s+(\S.*)$", ln) for ln in lines[1:]) if m}


def _esp_pair(path):
    p = Path(path)
    return tuple(next((p.with_suffix(s) for s in ext if p.with_suffix(s).exists()), None) for ext in ((".par", ".PAR"), (".spc", ".SPC")))


def is_esp(path) -> bool:
    """.par oder .spc einer WinEPR-Messung: die .par daneben beginnt mit „DOS  Format“ (.spc gibt es auch von anderen Geräten)."""
    if Path(path).suffix.lower() not in (".par", ".spc"):
        return False
    par, _spc = _esp_pair(path)
    return par is not None and bool(_esp_params(par))


def read_esp(path) -> list:
    """Bruker WinEPR/EMX (.par + .spc) -> wie `read_bes3t`. Gelesen wird nur, was öffentliche Dateien (X- und Q-Band) belegen: „DOS  Format“
    = float32 in Intel-Reihenfolge, ein eindimensionaler Feldscan in Gauss, GST bis GST + GSI. Kleinster und größter Wert müssen MIN und
    MAX der .par ergeben, Mitte und Weite HCF und HSW: sonst ist die Kodierung oder Achse eine andere."""
    from elucida.app.i18n import T
    p = Path(path)
    par, spc = _esp_pair(p)
    if par is None or spc is None:
        raise ValueError(T("rd_esp_pair", name=p.name))
    h = _esp_params(par)
    bad = lambda what: ValueError(T("rd_esp", name=p.name, what=what))                     # noqa: E731
    if not h:
        raise bad("DOS  Format")
    for key, want in (("JSS", "0"), ("JUN", "G"), ("JEX", "field-sweep")):
        if h.get(key) != want:
            raise bad(f"{key} {h.get(key, '-')}")
    n, lo, width = _f(h, "ANZ", 0), _f(h, "GST"), _f(h, "GSI", 0.0)
    if n < 2 or n != int(n) or spc.stat().st_size != 4 * n or lo is None or not width > 0:
        raise bad("ANZ, GST, GSI")
    y = np.fromfile(spc, dtype="<f4").astype(float)
    for key, v in (("MIN", y.min()), ("MAX", y.max())):
        if _f(h, key) is None or not abs(v - _f(h, key)) <= 1e-6 * max(1.0, abs(v)):
            raise bad(key)
    for key, v in (("HCF", lo + width / 2), ("HSW", width)):
        if _f(h, key) is not None and abs(_f(h, key) - v) > 1e-3 * width:
            raise bad(key)
    B = (lo + np.arange(len(y)) * width / (len(y) - 1)) / 10.0
    meta = {"mw_GHz": _f(h, "MF"), "T_K": None, "mod_mT": (_f(h, "RMA") or 0) / 10.0 or None, "power_mW": _f(h, "MP"),
            "n_scans": int(_f(h, "JSD") or 0) or None, "gain_dB": None, "gain": _f(h, "RRG"), "conv_ms": _f(h, "RCT"), "date": h.get("JDA", ""), "time": h.get("JTM", ""),
            "title": p.stem, "device": "Bruker WinEPR"}
    return [{"B": B, "I": y, "meta": meta}]


def _text(path):
    """UTF-8 (auch mit BOM), sonst Latin-1."""
    raw = Path(path).read_bytes()
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _ascii_xy(path):
    """Zahlenzeilen -> (B, I). Dateiweit: ein Dezimalzeichen (Punkt oder Komma), feste Spaltenzahl; eine Zahlenzeile,
    die nicht passt (gemischte Trenner, verschmolzene Zahlen „330.37-6.92“, Überlauf „****“), lehnt die Datei mit
    Zeilennummer ab statt still falsch zu lesen oder wegzulassen. Zeilen mit Text (Kopf, Kommentar) zählen nicht."""
    from elucida.app.i18n import T
    rows, mark, width, name = [], None, None, Path(path).name
    for k, raw in enumerate(_text(path).splitlines(), 1):
        ln = raw.strip().replace("−", "-")
        if not re.search(r"[\d*]", ln) or re.search(r"[^\d\s.,;+\-eE*]", ln):
            continue                                   # Kopfzeile/Kommentar
        ln = re.sub(r"\s*,\s+|\s+,\s*", ",", ln)       # „330, 1.25“: Komma mit Leerzeichen = Spaltentrenner
        if re.search(r"[\s;]", ln):                    # Spalten ␣/; -> Komma in einer Zahl = Dezimalkomma
            tok = [t for t in re.split(r"[\s;]+", ln) if t]
            marks = {"," if "," in t else "." for t in tok if "," in t or "." in t}
        else:                                          # nur Kommas: Spaltentrenner, Dezimalpunkt
            tok = ln.split(",")
            marks = {"."} if "." in ln else set()
        try:
            if len(marks) > 1 or (mark and marks and marks != {mark}):
                raise ValueError
            mark = mark or next(iter(marks), None)
            vals = [float(t.replace(",", ".")) for t in tok]
            if len(vals) < 2 or width not in (None, len(vals)):
                raise ValueError
        except ValueError:
            raise ValueError(T("r2l_epr_ascii_line", name=name, line=k, text=raw.strip()[:40])) from None
        width = len(vals)
        rows.append(vals[:2])
    if len(rows) < 10:
        raise ValueError(f"{Path(path).name}: keine zweispaltigen Daten gefunden")
    a = np.array(rows)
    return a[:, 0], a[:, 1]


def _field_unit(text):
    """Feldeinheit aus dem Spaltenkopf der Feldspalte (letzte Textzeile vor den Daten, erste Spalte) -> "mt"/"g"/None.
    Nur ganze Wörter („Amt“ oder ein Probenname mit „MT“ im Titel sind keine Einheit)."""
    head = None
    for ln in text.splitlines():
        s = ln.strip()
        if s and not re.search(r"[^\d\s.,;+\-eE*−]", s):
            break                                      # erste Zahlenzeile
        if s:
            head = s
    if head is None:
        return None
    first = re.split(r"\t|;|,|\s{2,}", head)[0]
    if re.search(r"(?<![A-Za-z])mT(?![A-Za-z])|\bmillitesla\b", first, re.I):
        return "mt"
    if re.search(r"[\[(]\s*G\s*[\])]|\bgauss\b", first, re.I) or re.search(r"\bG\b", first):
        return "g"
    return None


def mw_from_name(stem) -> tuple:
    """Mikrowellenfrequenz [GHz] aus einem Dateinamen -> (ν oder None, Zahl, die keine ist, oder None)."""
    # „9p402995GHz“ zuerst, dann Zahlen mit ≥ 3 Nachkommastellen (MS400: „-9p412345-“, vor „Probe1p5“), sonst eine frei
    # stehende Zahl in einem üblichen Band (X, K, Q, W: „-9p40“); mit Buchstaben oder Einheit dahinter ist es eine Menge
    # („_M1“, „_s1“: Kürzel mit Nummer, keine Einheit)
    amount = r"(?![\dA-Za-z])(?![ _-]?(?:[mµun]?M|[mµun]?mol|eq|equiv|mg|g|m[Ll]|K|mT|G|mW|dB|min|h|s|d)(?![A-Za-z0-9]))"
    for pat, lo in ((r"(?<![\d.])(\d{1,3})[pP](\d+)[ _-]?(?i:GHz)", 1),
                    (r"(?<![\d.])(\d{1,3})[pP](\d{3,})" + amount, 1),
                    (r"(?<![\d.A-Za-z])(\d{1,3})[pP](\d+)" + amount, 8)):
        for m in re.finditer(pat, stem):
            v = float(f"{m.group(1)}.{m.group(2)}")
            if lo <= v <= 100:
                return v, None
    return None, next((m[0] for m in re.finditer(r"(?<![\d.])\d{1,3}p\d+(?!\d)", stem)
                       if 1 <= float(m[0].replace("p", ".")) <= 100), None)


def read_ascii(path, unit=None) -> dict:
    """Zweispaltiger Text (MS400-Export, EasySpin-Simulation): B, I. Einheit aus der Kopfzeile ('[mT]', '[G]'), sonst
    die übergebene (`unit` "mT"/"G": Angabe des Nutzers), sonst **angenommen** (Median > 1500 -> G) und in
    meta["unit_src"] als "assumed" gekennzeichnet: der Tab zeigt das und lässt die Einheit wählen (W-Band in mT oder
    ein Tieffeld-Ausschnitt in G lägen sonst um den Faktor 10 daneben). Mikrowellenfrequenz aus Dateinamen wie
    '…-9p412345-…' (GHz); eine Zahl wie „1p5mM“ ist keine: meta["mw_name"] nennt sie dann, ν fehlt."""
    p = Path(path)
    B, I = _ascii_xy(p)
    src = "header"
    found = _field_unit(_text(p))
    if found:
        unit = found
    elif unit:
        unit, src = unit.lower(), "user"
    else:
        unit, src = ("g" if np.median(B) > 1500 else "mt"), "assumed"
    B = B / 10.0 if unit == "g" else B
    o = np.argsort(B)
    mw, skipped = mw_from_name(p.stem)
    return {"B": B[o], "I": I[o], "meta": {"mw_GHz": mw, "mw_name": skipped, "title": p.stem, "device": "ASCII",
                                           "unit": "G" if unit == "g" else "mT", "unit_src": src}}


def read_any(path, unit=None) -> list:
    """unit: Feldeinheit einer Textdatei ohne Angabe im Kopf (Wahl des Nutzers); BES3T nennt sie selbst."""
    p = Path(path)
    if p.suffix.lower() in (".dsc", ".dta"):
        return read_bes3t(p)
    if p.suffix.lower() in (".par", ".spc"):
        return read_esp(p)
    return [read_ascii(p, unit)]


def parse_easyspin(text) -> dict:
    """MATLAB-Zeilen wie 'Sys.D = [1100 160];' -> {'Sys.D': [1100.0, 160.0], …} (nur Zahlen/Vektoren).
    Kommentare (%) werden entfernt; Zeichenketten und Funktionsaufrufe bleiben als Text."""
    num = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
    out = {}
    for ln in str(text).splitlines():
        ln, stmts, depth, cur = ln.split("%")[0], [], 0, ""
        for ch in ln:                                  # mehrere Anweisungen je Zeile: ';' außerhalb von [...]
            depth += (ch == "[") - (ch == "]")
            if ch == ";" and depth <= 0:
                stmts.append(cur)
                cur = ""
            else:
                cur += ch
        for st in stmts + [cur]:
            m = re.match(r"^((?:Sys|Exp|Opt|Fit\w*|Vary)\w*\.\w+)\s*=\s*(.+)$", st.strip())
            if not m:
                continue
            key, val = m.group(1), m.group(2).strip()
            toks = re.split(r"[\s,]+", val[1:-1].strip()) if val.startswith("[") and val.endswith("]") else [val]
            if all(re.fullmatch(num, x) for x in toks if x):     # '[1000-100 20]' ist ein Ausdruck, kein Vektor
                out[key] = [float(x) for x in toks if x]
            else:                                      # Ausdrücke ([1.1 0.16]*1000, Matrizen) bleiben Text
                out[key] = val
    return out
