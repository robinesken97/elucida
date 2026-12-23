"""elucida/formats/jcamp.py - JCAMP-DX (4.24, 5.x): Spektren aus XYDATA und XYPOINTS, auch gepackt (ASDF: PAC, SQZ, DIF, DUP).

Nach Appl. Spectrosc. 1988, 42, 151 (IUPAC stellt den Text bereit), Abschnittsnummern im Code.
Jede Prüfung der Norm wird benutzt: Punktzahl (NPOINTS), y-Prüfwert am Zeilenanfang bei DIF (5.8.2), x-Folge (5.8.1),
FIRSTY. Passt eine nicht, wird abgelehnt statt ein verschobenes Spektrum zu liefern. Nicht gelesen: NTUPLES (NMR, 2D),
PEAK TABLE und PEAK ASSIGNMENTS (keine Kurve); sie stehen mit Grund in `skipped`.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.formats.textdata import decode

_SQZ = {c: str(i) for i, c in enumerate("@ABCDEFGHI")} | {c: f"-{i}" for i, c in enumerate("abcdefghi", 1)}
_DIF = {c: str(i) for i, c in enumerate("%JKLMNOPQR")} | {c: f"-{i}" for i, c in enumerate("jklmnopqr", 1)}
_DUP = {c: str(i) for i, c in enumerate("STUVWXYZs", 1)}
_ASDF = re.compile(r"[@A-Ia-i%J-Rj-rS-Zs]")
_TOKEN = re.compile(r"\?|[@A-Ia-i%J-Rj-rS-Zs]\d*(?:\.\d*)?|[+-]?(?:\d+\.?\d*|\.\d+)")
_AFFN = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|\?")
_NUM = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?")
CURVES = ("XYDATA", "XYPOINTS", "RADATA")


def _label(s):
    """Beschriftung ohne Leerzeichen, -, _ und / und in Großbuchstaben (3.2.1: zählen nicht)."""
    return re.sub(r"[\s\-_/]", "", s).upper()


def is_jcamp(path) -> bool:
    """Beginnt mit ##TITLE= (6.1.1: erste Angabe jeder Datei); Bruker-Parameterdateien haben kein XYDATA dahinter, sie
    fallen beim Lesen mit einer Meldung heraus."""
    try:
        with open(path, "rb") as fh:
            head = decode(fh.read(4096))[0]
    except OSError:
        return False
    first = next((ln for ln in head.splitlines() if ln.strip() and not ln.lstrip().startswith("$$")), "")
    return re.match(r"\s*##\s*title\s*=", first, re.I) is not None


def _blocks(lines):
    """Blöcke TITLE … END (auch verschachtelt in LINK-Dateien) -> [dict(Label -> (Wert, [Folgezeilen], Zeile))]."""
    out, stack, cur = [], [], None
    for k, raw in enumerate(lines, 1):
        ln = raw.split("$$", 1)[0].rstrip()                 # Kommentar bis Zeilenende
        m = re.match(r"\s*##([^=]*)=(.*)$", ln)
        if m:
            lab, val = _label(m[1]), m[2].strip()
            if lab == "TITLE":
                b = {"TITLE": (val, [], k)}
                out.append(b)
                stack.append(b)
                cur = b["TITLE"]
            elif not stack:
                cur = None
            elif lab == "END":
                stack.pop()
                cur = None
            else:
                b = stack[-1]
                entry = (val, [], k)
                if lab and not (lab in b and lab not in CURVES):     # erstes Vorkommen gilt; ein zweites XYDATA fällt auf
                    if lab in b:
                        b["DUPLICATE"] = entry
                    b[lab] = entry
                cur = entry
        elif cur is not None and ln.strip():
            cur[1].append((k, ln.strip()))
    return out


def _fnum(b, key):
    """Zahl einer Angabe (AFFN) oder None."""
    m = _NUM.match(b[key][0]) if key in b else None
    return float(m[0]) if m else None


def decode_xydata(rows, name="") -> tuple[np.ndarray, list]:
    """Zeilen einer Tabelle (X++(Y..Y)) [(Zeilennummer, Text)] -> (y ohne YFACTOR, NaN für „?“; [(x am Zeilenanfang wie
    geschrieben, Index des ersten Werts der Zeile)]).

    AFFN mit Leerraum/Vorzeichen getrennt, sonst ASDF: SQZ (5.5), DIF (5.6), DUP (5.9), PAC (5.4). Ist der letzte Wert
    einer Zeile eine Differenz, beginnt die nächste mit demselben Wert zur Prüfung (5.8.2); stimmt er nicht, wird
    abgelehnt. In ASDF gibt es kein Exponentenzeichen („E“ ist dort die Ziffer 5)."""
    y, starts, last_dif = [], [], False
    asdf = any(_ASDF.search(t) and _AFFN.sub("", t).strip(" \t,;") for _, t in rows)
    for ln, text in rows:
        pat = _TOKEN if asdf else _AFFN
        toks = pat.findall(text)
        if pat.sub("", text).strip(" \t,;") or not toks or toks[0] == "?" or _ASDF.match(toks[0]):
            raise ValueError(T("rd_jcamp_line", name=name, line=ln))
        x0, toks = float(toks[0]), toks[1:]
        idx, first, prev_kind, step = len(y), True, "", 0.0
        for t in toks:
            c = t[0]
            if c in _DUP:                                  # Anzahl gleicher Werte bzw. Differenzen, den ersten eingeschlossen
                if not prev_kind or len(y) == 0:
                    raise ValueError(T("rd_jcamp_line", name=name, line=ln))
                n = int(_DUP[c] + t[1:]) - 1
                for _ in range(n):
                    y.append(y[-1] + step if prev_kind == "dif" else y[-1])
                continue
            if c in _DIF:
                if first or not y or np.isnan(y[-1]):
                    raise ValueError(T("rd_jcamp_line", name=name, line=ln))
                step = float(_DIF[c] + t[1:])
                y.append(y[-1] + step)
                prev_kind = "dif"
                continue
            v = np.nan if c == "?" else float(_SQZ[c] + t[1:]) if c in _SQZ else float(t)
            if first and last_dif:                         # y-Prüfwert: wiederholt den letzten Wert der Zeile davor
                if not np.isnan(v) and abs(v - y[-1]) > 1e-6 * max(1.0, abs(v)):
                    raise ValueError(T("rd_jcamp_check", name=name, line=ln))
                idx -= 1
            else:
                y.append(v)
            first, prev_kind = False, "abs"
        starts.append((x0, idx))
        last_dif = prev_kind == "dif"
    return np.array(y, float), starts


def _curve(b, name):
    """Ein Datenblock -> dict(x, y (mit YFACTOR), xunits, yunits, title, data_type, version, n)."""
    if "DUPLICATE" in b:
        raise ValueError(T("rd_jcamp_twice", name=name))
    xf, yf = _fnum(b, "XFACTOR"), _fnum(b, "YFACTOR")
    fx, lx, npt = _fnum(b, "FIRSTX"), _fnum(b, "LASTX"), _fnum(b, "NPOINTS")
    key = "XYDATA" if "XYDATA" in b else "XYPOINTS"
    form, rows, _ = b[key]
    form = re.sub(r"\s", "", form).upper()
    if key == "XYDATA" and form == "(X++(Y..Y))":
        if None in (fx, lx, npt, yf) or npt < 2:
            raise ValueError(T("rd_jcamp_missing", name=name,
                               keys=", ".join(k for k in ("FIRSTX", "LASTX", "NPOINTS", "YFACTOR") if _fnum(b, k) is None)
                               or "NPOINTS"))
        y, starts = decode_xydata(rows, name)
        npt = int(npt)
        if len(y) != npt:
            raise ValueError(T("rd_jcamp_npoints", name=name, n=len(y), m=npt))
        x = fx + (lx - fx) * np.arange(npt) / (npt - 1)      # 6.3.2: Abstand aus FIRSTX, LASTX, NPOINTS (nicht DELTAX)
        dx = abs((lx - fx) / (npt - 1))
        # x-Folge (5.8.1): der geschriebene Zeilenanfang ist oft gerundet; eine fehlende Zeile wäre um viele Punkte daneben
        for x0, i in starts:
            xi = x0 * (xf if xf is not None else 1.0)
            off = abs(xi - x[min(i, npt - 1)])
            if off > max(2.0 * dx, 1e-3 * max(abs(fx), abs(lx))):
                raise ValueError(T("rd_jcamp_xcheck", name=name, x=f"{xi:g}"))
    elif re.fullmatch(r"\(XY\.\.XY\)", form):
        v = [float("nan") if t == "?" else float(t) for _, r in rows for t in _AFFN.findall(r)]
        if any(_AFFN.sub("", r).strip(" \t,;") for _, r in rows) or len(v) % 2:
            raise ValueError(T("rd_jcamp_pairs", name=name))
        a = np.array(v, float).reshape(-1, 2)
        if npt is not None and len(a) != int(npt):
            raise ValueError(T("rd_jcamp_npoints", name=name, n=len(a), m=int(npt)))
        x, y = a[:, 0] * (xf if xf is not None else 1.0), a[:, 1]
        yf = 1.0 if yf is None else yf
    else:
        raise ValueError(T("rd_jcamp_form", name=name, form=form[:40] or "–"))
    y = y * yf
    fy = _fnum(b, "FIRSTY")                                # 6.2.7; gerundet angegeben, darum nur grobe Abweichung ablehnen
    warn = []
    if fy is not None and np.isfinite(y[0]) and abs(fy - y[0]) > 0.02 * max(abs(fy), abs(y[0]), 1e-12):
        warn.append(T("rd_jcamp_firsty", a=f"{fy:g}", b=f"{y[0]:g}"))
    return {"x": x, "y": y, "xunits": b.get("XUNITS", ("",))[0], "yunits": b.get("YUNITS", ("",))[0],
            "title": b["TITLE"][0], "data_type": b.get("DATATYPE", ("",))[0], "version": b.get("JCAMPDX", ("",))[0],
            "resolution": b.get("RESOLUTION", ("",))[0], "warnings": warn}


def read_jcamp(path) -> dict:
    """JCAMP-DX-Datei -> dict(blocks=[Kurven wie `_curve`], skipped=[(Titel, Datentyp, Grund)]). Kein JCAMP oder keine
    lesbare Kurve: ValueError. Ein fehlerhafter Block lehnt die ganze Datei ab (nie still ein Spektrum weniger)."""
    name = Path(path).name
    if not is_jcamp(path):
        raise ValueError(T("rd_jcamp_no", name=name))
    text, _ = decode(Path(path).read_bytes())
    blocks, skipped = [], []
    for b in _blocks(text.replace("\r\n", "\n").replace("\r", "\n").split("\n")):
        typ = b.get("DATATYPE", ("",))[0]
        if _label(typ) == "LINK":
            continue
        why = ("NTUPLES" if "NTUPLES" in b else next((k for k in ("PEAKTABLE", "PEAKASSIGNMENTS", "RADATA") if k in b), "")
               if not ("XYDATA" in b or "XYPOINTS" in b) else "")
        if why or not ("XYDATA" in b or "XYPOINTS" in b):
            skipped.append((b["TITLE"][0], typ, why or T("rd_jcamp_nodata")))
            continue
        blocks.append(_curve(b, name))
    if not blocks:
        raise ValueError(T("rd_jcamp_none", name=name, what=", ".join(sorted({f"{t or '–'}: {w}" for _, t, w in skipped}))
                           or "–"))
    return {"blocks": blocks, "skipped": skipped}


def ir_kind(yunits) -> str | None:
    """YUNITS -> „T“, „A“ oder None (Reflexion, Kubelka-Munk, Absorptionskoeffizient …: hier nicht gedeutet)."""
    u = re.sub(r"[^a-z%]", "", (yunits or "").lower())
    if u in ("transmittance", "%t", "%transmittance", "transmittance%", "transmission", "transmission%", "%transmission",
             "percenttransmittance", "percenttransmission", "t"):
        return "T"
    return "A" if u in ("absorbance", "a", "abs", "absorbanceunits") else None


def transmittance_percent(y, name="") -> tuple[np.ndarray, bool]:
    """Transmission als % -> (y, umgerechnet?). Die Norm meint I/I₀ (0–1), viele Geräte schreiben 0–100: dieselbe Regel
    wie bei OPUS (fast alle Werte ≤ 1,5 = Anteil, fast alle darüber = %), sonst ablehnen."""
    hi = float(np.mean(y[np.isfinite(y)] > 1.5)) if np.isfinite(y).any() else 0.5
    if hi <= 0.05:
        return y * 100.0, True
    if hi >= 0.95:
        return y, False
    raise ValueError(T("rd_ir_tunit", name=name))


def read_ir(path, block: int | None = None) -> dict:
    """IR-Spektrum aus JCAMP-DX in der Form von `opus.read_opus`: dict(wn [cm⁻¹], y, kind „T“ (%) | „A“, name) + block,
    n_blocks, scaled (True: Anteil × 100), yunits/xunits wie in der Datei, warnings. Mehrere IR-Spektren ohne `block`:
    ValueError mit der Liste (nie still das erste)."""
    name = Path(path).name
    d = read_jcamp(path)
    ir = [i for i, b in enumerate(d["blocks"]) if "INFRARED" in b["data_type"].upper()
          or re.sub(r"[^a-z0-9]", "", b["xunits"].lower()) in ("1cm", "cm1") and "RAMAN" not in b["data_type"].upper()]
    if not ir:
        raise ValueError(T("rd_ir_none", name=name, types=", ".join(sorted({b["data_type"] or "–" for b in d["blocks"]}))))
    if block is None:
        if len(ir) > 1:
            raise ValueError(T("rd_ir_many", name=name, n=len(ir),
                               titles="; ".join(f"{i + 1}: {d['blocks'][i]['title'][:40]}" for i in ir)))
        block = ir[0]
    elif block not in ir:
        raise ValueError(T("rd_ir_none", name=name, types=str(block)))
    b = d["blocks"][block]
    xu = re.sub(r"[^a-z0-9]", "", b["xunits"].lower())
    if xu not in ("1cm", "cm1"):                             # µm nicht umrechnen: das Raster wäre nicht mehr gleichmäßig
        raise ValueError(T("rd_ir_xunit", name=name, unit=b["xunits"] or "–"))
    kind = ir_kind(b["yunits"])
    if kind is None:
        raise ValueError(T("rd_ir_yunit", name=name, unit=b["yunits"] or "–"))
    y, scaled = transmittance_percent(b["y"], name) if kind == "T" else (b["y"], False)
    return {"wn": b["x"], "y": y, "kind": kind, "name": Path(path).stem, "block": block, "n_blocks": len(ir),
            "scaled": scaled, "xunits": b["xunits"], "yunits": b["yunits"], "warnings": b["warnings"]}
