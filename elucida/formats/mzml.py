"""elucida/formats/mzml.py - Massenspektren aus mzML 1.1 (offenes Austauschformat, HUPO-PSI), ohne Zusatzpaket.

Zwei Durchgänge: `index_mzml` liest die ganze Datei einmal im Strom (expat) und merkt sich je Spektrum nur Angaben und die
Stelle in der Datei; `read_scans` liest danach nur die gewählten Spektren. Daten: 32-/64-Bit-Gleitkomma, unkomprimiert oder
zlib, little-endian (Spezifikation 1.1.0). Abgelehnt: ältere Entwürfe (0.9x: big-endian!), numpress und andere
Kompressionen, Ganzzahlfelder, Längen, die nicht zu defaultArrayLength passen, sowie jede DOCTYPE- oder ENTITY-Angabe (keine
externen Dateien, keine Entity-Bomben). Bedeutung nur über die Nummern des PSI-Vokabulars, nie über Namen.
"""
from __future__ import annotations

import base64
import binascii
import zlib
from pathlib import Path
from xml.parsers import expat

import numpy as np

from elucida.app.i18n import T

CHUNK = 1 << 20
MAX_POINTS = 50_000_000                                    # Schutz gegen aufgeblähte zlib-Daten
_F64, _F32, _ZLIB, _RAW = "MS:1000523", "MS:1000521", "MS:1000574", "MS:1000576"
_MZ, _INT = "MS:1000514", "MS:1000515"
_POL = {"MS:1000130": "+", "MS:1000129": "-"}
_REP = {"MS:1000127": "centroid", "MS:1000128": "profile"}
_RT = {"UO:0000010": 1.0, "UO:0000031": 60.0, "UO:0000028": 1e-3}     # Sekunde, Minute, Millisekunde
_ION = {"MS:1000073": "ESI", "MS:1000070": "APCI", "MS:1000382": "APPI", "MS:1000075": "MALDI", "MS:1000389": "EI",
        "MS:1000398": "ESI", "MS:1000071": "CI"}           # nanoESI = ESI


class _Stop(Exception):
    """Fragment zu Ende gelesen."""


def is_mzml(path) -> bool:
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
    except OSError:
        return False
    return b"<mzML" in head or b"<indexedmzML" in head


def _num(text, name, kind=float):
    """Zahl aus einem Attribut; sonst beschädigt. Längen nie negativ."""
    try:
        v = kind(float(text)) if kind is int and not text.isdigit() else kind(text)
    except (ValueError, OverflowError):
        v = None
    if v is None or not np.isfinite(v) or kind is int and v < 0:
        raise ValueError(T("rd_mz_number", name=name, text=str(text)[:30] or "–"))
    return v


class _Reader:
    """Gemeinsamer Zustand beider Durchgänge: Parametergruppen, offenes Spektrum, offenes Datenfeld."""

    def __init__(self, name, want_data, groups=None):
        self.name, self.want = name, want_data
        self.groups = groups if groups is not None else {}
        self.group = self.sp = self.arr = None
        self.ion, self.version, self.in_scan, self.n_scan = set(), None, False, 0
        self.scans, self.base, self.buf, self.in_bin = [], 0, None, False
        self.precursor = 0

    def parser(self, encoding=None):
        p = expat.ParserCreate(encoding)
        p.buffer_text = True
        p.StartElementHandler, p.EndElementHandler, p.CharacterDataHandler = self.start, self.end, self.chars
        p.StartDoctypeDeclHandler = p.EntityDeclHandler = p.ExternalEntityRefHandler = self.refuse
        self.p = p
        return p

    def refuse(self, *_):
        raise ValueError(T("rd_mz_entity", name=self.name))

    def start(self, tag, at):
        tag = tag.rpartition(":")[2]
        if tag == "cvParam":
            self.cv(at.get("accession", ""), at.get("value", ""), at.get("unitAccession", ""))
        elif tag == "referenceableParamGroupRef":
            for c in self.groups.get(at.get("ref"), ()):
                self.cv(*c)
        elif tag == "referenceableParamGroup":
            self.group = self.groups.setdefault(at.get("id"), [])
        elif tag == "mzML":
            ns = at.get("xmlns", "")
            ver = at.get("version", "")
            self.version = ver
            if "schema_revision" in ns or "0.9" in ns or ver and not ver.startswith("1.1"):
                raise ValueError(T("rd_mz_version", name=self.name, v=ver or ns))
        elif tag == "spectrum":
            if "defaultArrayLength" not in at:             # Entwürfe 0.9x: anderer Aufbau
                raise ValueError(T("rd_mz_version", name=self.name, v=self.version or "0.9x"))
            self.sp = {"index": len(self.scans), "id": at.get("id", ""), "n": _num(at["defaultArrayLength"], self.name, int),
                       "offset": self.base + self.p.CurrentByteIndex, "ms_level": None, "polarity": None, "kind": None, "rt_s": None,
                       "tic": None, "ms1": False, "other": False, "arrays": []}
            self.n_scan = 0
        elif self.sp is not None:
            if tag == "scan":
                self.n_scan += 1
                self.in_scan = self.n_scan == 1            # zusammengefasste Spektren: Zeit des ersten Scans
            elif tag in ("precursor", "product"):
                self.precursor += 1
            elif tag == "binaryDataArray":
                self.arr = {"type": set(), "comp": set(), "what": set(), "n": _num(at["arrayLength"], self.name, int) if "arrayLength" in at else self.sp["n"],
                            "other": set()}
            elif tag == "binary" and self.arr is not None and self.want:
                self.in_bin, self.buf = True, []

    def cv(self, acc, val, unit):
        if self.group is not None:
            self.group.append((acc, val, unit))
        elif self.arr is not None:
            if acc in (_F64, _F32):
                self.arr["type"].add(acc)
            elif acc in (_ZLIB, _RAW):
                self.arr["comp"].add(acc)
            elif acc in (_MZ, _INT):
                self.arr["what"].add(acc)
            else:
                self.arr["other"].add(acc)
        elif self.sp is not None and not self.precursor:
            s = self.sp
            if acc == "MS:1000511":
                s["ms_level"] = _num(val, self.name, int)
            elif acc == "MS:1000579":
                s["ms1"] = True
            elif acc in _POL:
                s["polarity"] = _POL[acc]
            elif acc in _REP:
                s["kind"] = _REP[acc]
            elif acc == "MS:1000285":
                s["tic"] = _num(val, self.name)
            elif acc in ("MS:1000804", "MS:1000805", "MS:1000806"):     # UV/Vis-Spektren in derselben Liste
                s["other"] = True
            elif acc == "MS:1000016" and self.in_scan:
                if unit not in _RT:
                    raise ValueError(T("rd_mz_rt", name=self.name, unit=unit or "–"))
                s["rt_s"] = _num(val, self.name) * _RT[unit]
        elif acc in _ION:
            self.ion.add(_ION[acc])

    def chars(self, data):
        if self.in_bin:
            self.buf.append(data)

    def end(self, tag):
        tag = tag.rpartition(":")[2]
        if tag == "referenceableParamGroup":
            self.group = None
        elif tag in ("precursor", "product") and self.sp is not None:
            self.precursor -= 1
        elif tag == "scan":
            self.in_scan = False
        elif tag == "binary":
            self.in_bin = False
        elif tag == "binaryDataArray" and self.arr is not None:
            if self.want:
                self.arr["b64"] = "".join(self.buf or ())
                self.sp["arrays"].append(self.arr)
            self.arr = self.buf = None
        elif tag == "spectrum" and self.sp is not None:
            s = self.sp
            if s["ms_level"] is None and s["ms1"]:
                s["ms_level"] = 1
            self.scans.append(s)
            self.sp = None
            if self.want:
                raise _Stop


def index_mzml(path) -> dict:
    """-> dict(path, scans=[dict(index, id, n, ms_level, polarity „+“/„-“/None, kind „centroid“/„profile“/None, rt_s, tic, …)],
    ionisation (nur wenn eindeutig, sonst ""), version, groups, encoding). Keine Spektren (reine Chromatogrammdatei), kaputtes
    oder abgeschnittenes XML: ValueError."""
    name = Path(path).name
    r = _Reader(name, False)
    p = r.parser()
    enc = []
    p.XmlDeclHandler = lambda _v, e, _s: enc.append(e)
    try:
        with open(path, "rb") as fh:
            while True:
                block = fh.read(CHUNK)
                p.Parse(block, not block)
                if not block:
                    break
    except expat.ExpatError as e:
        raise ValueError(T("rd_mz_xml", name=name, line=e.lineno)) from None
    if r.version is None:
        raise ValueError(T("rd_mz_no", name=name))
    if not r.scans:
        raise ValueError(T("rd_mz_empty", name=name))
    return {"path": str(path), "scans": r.scans, "ionisation": r.ion.pop() if len(r.ion) == 1 else "",
            "version": r.version, "groups": r.groups, "encoding": (enc or [None])[0]}


def _array(a, name, scan):
    """Ein Datenfeld entpacken; jede unbekannte oder fehlende Angabe lehnt ab."""
    if len(a["type"]) != 1 or len(a["comp"]) != 1:
        raise ValueError(T("rd_mz_coding", name=name, scan=scan, what=", ".join(sorted(a["other"] | a["type"] | a["comp"])) or "–"))
    size = 8 if _F64 in a["type"] else 4
    try:
        raw = base64.b64decode("".join(a["b64"].split()), validate=True)
        if _ZLIB in a["comp"] and raw:
            if a["n"] > MAX_POINTS:
                raise ValueError(T("rd_mz_length", name=name, scan=scan, n="?", m=a["n"]))
            z = zlib.decompressobj()
            raw = z.decompress(raw, a["n"] * size + 1)      # nie mehr entpacken, als angekündigt ist
            if not z.eof and len(raw) <= a["n"] * size:
                raise zlib.error("incomplete")
    except (binascii.Error, zlib.error):
        raise ValueError(T("rd_mz_coding", name=name, scan=scan, what="base64/zlib")) from None
    if len(raw) != a["n"] * size:
        raise ValueError(T("rd_mz_length", name=name, scan=scan, n=len(raw) // size, m=a["n"]))
    return np.frombuffer(raw, "<f8" if size == 8 else "<f4").astype(float)


def read_scans(index: dict, which) -> list[tuple[np.ndarray, np.ndarray]]:
    """Gewählte Spektren (Nummern aus index["scans"]) -> [(m/z aufsteigend, Intensität)] in der Reihenfolge von `which`."""
    name, out = Path(index["path"]).name, []
    with open(index["path"], "rb") as fh:
        for i in which:
            s = index["scans"][i]
            r = _Reader(name, True, index["groups"])
            p = r.parser(index["encoding"])
            fh.seek(s["offset"])
            try:
                while True:
                    block = fh.read(1 << 16)
                    p.Parse(block, not block)
                    if not block:
                        raise ValueError(T("rd_mz_xml", name=name, line=0))
            except _Stop:
                pass
            except expat.ExpatError as e:                  # die Datei wurde zwischen den Durchgängen geändert
                raise ValueError(T("rd_mz_xml", name=name, line=e.lineno)) from None
            got = r.scans[0]
            if got["id"] != s["id"] or got["n"] != s["n"]:
                raise ValueError(T("rd_mz_changed", name=name))
            mz = [a for a in got["arrays"] if _MZ in a["what"]]
            it = [a for a in got["arrays"] if _INT in a["what"]]
            if not s["n"] and not got["arrays"]:
                out.append((np.zeros(0), np.zeros(0)))
                continue
            if len(mz) != 1 or len(it) != 1 or mz[0]["n"] != it[0]["n"]:
                raise ValueError(T("rd_mz_arrays", name=name, scan=s["id"]))
            x, y = _array(mz[0], name, s["id"]), _array(it[0], name, s["id"])
            if len(x) > 1 and np.any(np.diff(x) < 0):
                o = np.argsort(x, kind="stable")
                x, y = x[o], y[o]
            out.append((x, y))
    return out


def select(index: dict, rt_lo=None, rt_hi=None, polarity=None, kind=None, ms_level=1) -> list[int]:
    """Nummern der Scans einer MS-Stufe im Zeitbereich [s], optional nur eine Polarität/Art. UV/Vis-Spektren nie."""
    out = []
    for s in index["scans"]:
        if (s["other"] or s["ms_level"] != ms_level or polarity and s["polarity"] != polarity or kind and s["kind"] != kind):
            continue
        if (rt_lo is not None or rt_hi is not None) and (
                s["rt_s"] is None or rt_lo is not None and s["rt_s"] < rt_lo or rt_hi is not None and s["rt_s"] > rt_hi):
            continue
        out.append(s["index"])
    return out


def sum_scans(index: dict, which, tol_ppm: float = 5.0) -> dict:
    """Mittel der gewählten Scans -> dict(mz, y, kind, polarity, n). Nie über verschiedene Polarität, MS-Stufe oder
    Centroid/Profil hinweg. Centroid: wie im HRMS-Tab (`averaged_spectrum`: Linien innerhalb tol_ppm zusammengefasst, m/z
    intensitätsgewichtet, Intensität durch die Zahl der Scans). Profil: nur Scans mit genau demselben m/z-Raster werden
    Punkt für Punkt gemittelt; bei verschiedenen Rastern wird abgelehnt (Umrechnen auf ein gemeinsames Raster wäre eine
    Rechenregel, die es noch nicht gibt)."""
    name = Path(index["path"]).name
    which = list(which)
    if not which:
        raise ValueError(T("rd_mz_select", name=name))
    sc = [index["scans"][i] for i in which]
    if len({(s["ms_level"], s["polarity"], s["kind"]) for s in sc}) != 1 or any(s["other"] for s in sc):
        raise ValueError(T("rd_mz_mixed", name=name))
    kind = sc[0]["kind"]
    if kind is None and len(sc) > 1:                       # Art nicht angegeben: nie zusammenfassen
        raise ValueError(T("rd_mz_kind", name=name))
    data = read_scans(index, which)
    n = len(data)
    if n == 1:
        mz, y = data[0]
    elif kind == "profile":
        mz = data[0][0]
        if any(len(d[0]) != len(mz) or np.any(d[0] != mz) for d in data[1:]):
            raise ValueError(T("rd_mz_grid", name=name, n=n))
        y = np.mean([d[1] for d in data], axis=0)
    else:
        mz, y = np.concatenate([d[0] for d in data]), np.concatenate([d[1] for d in data])
        o = np.argsort(mz)
        mz, y = mz[o], y[o]
        if len(mz):
            start = np.concatenate([[0], np.where(np.diff(mz) > tol_ppm * 1e-6 * mz[1:])[0] + 1])
            w = np.maximum(y, 1e-12)
            mz, y = np.add.reduceat(mz * w, start) / np.add.reduceat(w, start), np.add.reduceat(y, start) / n
    return {"mz": mz, "y": y, "kind": kind, "polarity": sc[0]["polarity"], "n": n}


def read_mzml(path, which=None) -> dict:
    """In der Form von `bruker_ms.read_bruker_d` (für den HRMS-Tab): dict(sample, instrument, polarity, ionisation, spectra=[(rt_s,
    mz, int)], spectrum_polarity, kind „raw“) + representation. Vorgabe: alle MS1-Scans; nur Centroid (der Tab rechnet mit Linien), Profil-
    Dateien: ValueError mit Hinweis. Bei großen Dateien `which` angeben."""
    name = Path(path).name
    ix = index_mzml(path)
    which = select(ix) if which is None else list(which)
    sc = [ix["scans"][i] for i in which]
    if not sc:
        raise ValueError(T("rd_mz_select", name=name))
    if {s["kind"] for s in sc} != {"centroid"}:
        raise ValueError(T("rd_mz_centroid", name=name))
    if any(s["rt_s"] is None for s in sc):
        raise ValueError(T("rd_mz_rt", name=name, unit="–"))
    pol = {s["polarity"] for s in sc}
    data = read_scans(ix, which)
    return {"sample": Path(path).stem, "instrument": "", "ionisation": ix["ionisation"], "kind": "raw", "representation": "centroid",
            "polarity": "±" if pol == {"+", "-"} else (pol.pop() or "") if len(pol) == 1 else "",
            "spectra": [(s["rt_s"], mz, y) for s, (mz, y) in zip(sc, data)], "spectrum_polarity": [s["polarity"] for s in sc]}
