"""elucida/formats/ir_any.py - IR-Spektrum aus einer OPUS-, JCAMP-DX- oder Textdatei, am Inhalt erkannt.

Was die Datei nicht sagt (welches von mehreren Spektren, Transmission oder Absorbanz, Bedeutung des Kommas), steht in `asks`;
das Spektrum gibt es erst mit der Angabe des Nutzers (`opts`: block, kind, dec). Kein Qt."""
from __future__ import annotations

import numpy as np

from elucida.formats import ir_text as IT
from elucida.formats import jcamp as JC
from elucida.formats import textdata as TD
from elucida.formats.opus import is_opus, read_opus


def _ordered(sp):
    """Wellenzahl fallend wie bei OPUS, ohne Punkte, die die Datei selbst als fehlend führt („?“)."""
    ok = np.isfinite(sp["wn"]) & np.isfinite(sp["y"])
    o = np.argsort(-sp["wn"][ok], kind="stable")
    return dict(sp, wn=sp["wn"][ok][o], y=sp["y"][ok][o])


def ir_blocks(path):
    """[(Nummer, Titel)] der IR-Spektren einer JCAMP-Datei."""
    out = []
    for i, b in enumerate(JC.read_jcamp(path)["blocks"]):
        try:
            JC.read_ir(path, i)
        except ValueError:
            continue
        out.append((i, b["title"] or str(i + 1)))
    return out


def _comma_unclear(path):
    """Zahlen wie „1,234“: beide Lesarten gehen, keine ist belegt."""
    try:
        TD.find_tables(path)
        return False
    except ValueError:
        try:
            return all(TD.find_tables(path, dec=x)["tables"] for x in ",.")
        except ValueError:
            return False


def read(path, opts=None) -> dict:
    """-> dict(sp (wie `opus.read_opus`) oder None, asks {„block“: [(Nummer, Titel)], „kind“: (mögliche), „dec“: True}, x_unit
    (steht cm⁻¹ in der Datei?)). Unlesbar: ValueError."""
    opts = opts or {}
    if is_opus(path):
        return {"sp": read_opus(path), "asks": {}, "x_unit": True}
    if JC.is_jcamp(path):
        many = ir_blocks(path)
        asks = {"block": many} if len(many) > 1 else {}
        block = opts.get("block")
        if asks and block not in [i for i, _t in many]:
            return {"sp": None, "asks": asks, "x_unit": True}
        return {"sp": _ordered(JC.read_ir(path, block if asks else None)), "asks": asks, "x_unit": True}
    asks, dec = {}, opts.get("dec")
    if _comma_unclear(path):
        asks["dec"] = True
        if dec not in (",", "."):
            return {"sp": None, "asks": asks, "x_unit": False}
    else:
        dec = None
    r = IT.read_ir_text(path, dec=dec)
    stated = r["stated"]
    if not (stated["kind"] and stated["x_unit"]):
        asks["kind"] = (r["kind"],) if stated["kind"] else ("T", "A")
        if opts.get("kind") not in asks["kind"]:
            return {"sp": None, "asks": asks, "x_unit": stated["x_unit"]}
        r = IT.read_ir_text(path, kind=opts["kind"], dec=dec)
    return {"sp": _ordered(r), "asks": asks, "x_unit": stated["x_unit"]}
