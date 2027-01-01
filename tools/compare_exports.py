"""Inhalt zweier Exportordner vergleichen (Umbauten, die an keiner Zahl und keinem Bild etwas ändern dürfen).

    python tools/compare_exports.py vorher nachher [--tol 0]

PNG/JPG: Pixel. SVG: Text, zufällige Kennungen der Reihe nach umbenannt, ohne Datum; eingebettete Bilder als Pixel. PDF: Text und
Seitenbilder. docx/xlsx/pptx/zip: jedes Teil einzeln nach denselben Regeln, ohne Zeitangaben. Alles andere: Bytes.
Ausgabe: je Abweichung eine Zeile, am Ende die Zahl der gleichen Dateien; Exit 1 bei einer Abweichung oder fehlenden Datei."""
import argparse
import base64
import io
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath

import numpy as np

PIXELS, PACKED = (".png", ".jpg", ".jpeg", ".tif", ".tiff"), (".docx", ".xlsx", ".pptx", ".zip")
TIMES = re.compile(rb"<(dcterms:created|dcterms:modified|dc:date|dcterms:date)[^>]*>[^<]*</\1>|\d{4}-\d\d-\d\d[T ]\d\d:\d\d(:\d\d(\.\d+)?)?")


def pixels(data):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(io.BytesIO(data)) as im:
        return np.asarray(im.convert("RGBA"))


def differ(a, b, tol):
    if a.shape != b.shape:
        return f"Größe {a.shape[1]}x{a.shape[0]} / {b.shape[1]}x{b.shape[0]}"
    d = np.abs(a.astype(int) - b.astype(int))
    return f"{int((d.max(-1) > tol).sum())} Pixel anders, höchstens um {int(d.max())}" if d.max() > tol else ""


def plain_svg(data):
    """-> (Text mit fortlaufenden Kennungen, eingebettete Bilder)."""
    text, pics, names = data.decode("utf-8", "replace"), [], {}

    def pic(m):
        pics.append(base64.b64decode(m.group(1)))
        return "data:image"
    text = re.sub(r"data:image/[a-z]+;base64,([A-Za-z0-9+/=\s]+)", pic, text)
    text = TIMES.sub(b"", text.encode()).decode()
    for m in re.finditer(r'\bid="([^"]+)"', text):
        names.setdefault(m.group(1), f"id{len(names)}")
    return re.sub(r'(?<=\bid=")[^"]+|(?<=url\(#)[^)]+|(?<=href="#)[^"]+', lambda m: names.get(m.group(), m.group()), text), pics


def compare(name, a, b, tol):
    """-> [Abweichungen] zweier Dateien gleichen Namens."""
    ext = PurePosixPath(name).suffix.lower()
    if a == b:
        return []
    try:
        if ext in PIXELS:
            d = differ(pixels(a), pixels(b), tol)
            return [d] if d else []
        if ext == ".svg":
            (ta, pa), (tb, pb) = plain_svg(a), plain_svg(b)
            out = [] if ta == tb else ["SVG-Text anders"]
            out += [f"Zahl der Bilder {len(pa)} / {len(pb)}"] if len(pa) != len(pb) else \
                [f"Bild {i}: {d}" for i, (x, y) in enumerate(zip(pa, pb), 1) for d in [differ(pixels(x), pixels(y), tol)] if d]
            return out
        if ext == ".pdf":
            import pymupdf
            da, db = pymupdf.open(stream=a), pymupdf.open(stream=b)
            if len(da) != len(db):
                return [f"{len(da)} / {len(db)} Seiten"]
            out = []
            for i, (p, q) in enumerate(zip(da, db), 1):
                if p.get_text() != q.get_text():
                    out.append(f"Seite {i}: Text anders")
                x, y = (np.frombuffer(k.samples, np.uint8).reshape(k.height, k.width, k.n) for k in (p.get_pixmap(dpi=110), q.get_pixmap(dpi=110)))
                d = differ(x, y, tol)
                out += [f"Seite {i}: {d}"] if d else []
            return out
        if ext in PACKED:
            with zipfile.ZipFile(io.BytesIO(a)) as za, zipfile.ZipFile(io.BytesIO(b)) as zb:
                na, nb = set(za.namelist()), set(zb.namelist())
                out = [f"nur in einem: {x}" for x in sorted(na ^ nb)]
                return out + [f"{x}: {d}" for x in sorted(na & nb) for d in compare(x, za.read(x), zb.read(x), tol)]
    except Exception as ex:                                      # noqa: BLE001 – nicht lesbar: dann zählen die Bytes
        return [f"Bytes anders ({type(ex).__name__}: {ex})"]
    return [] if TIMES.sub(b"", a) == TIMES.sub(b"", b) else ["Inhalt anders"]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("before", type=Path)
    ap.add_argument("after", type=Path)
    ap.add_argument("--tol", type=int, default=0, help="erlaubte Abweichung je Farbkanal")
    a = ap.parse_args()
    files = [{p.relative_to(r).as_posix(): p for p in r.rglob("*") if p.is_file()} for r in (a.before, a.after)]
    bad = [f"nur in {r}: {x}" for r, mine, other in ((a.before, files[0], files[1]), (a.after, files[1], files[0]))
           for x in sorted(mine.keys() - other.keys())]
    both = sorted(files[0].keys() & files[1].keys())
    same = 0
    for name in both:
        got = compare(name, files[0][name].read_bytes(), files[1][name].read_bytes(), a.tol)
        same += not got
        bad += [f"{name}: {x}" for x in got]
    print("\n".join(bad + [f"{same} von {len(both)} gemeinsamen Dateien gleich"]))
    return 1 if bad or not both else 0


if __name__ == "__main__":
    sys.exit(main())
