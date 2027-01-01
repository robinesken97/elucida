"""Inhaltliche Prüfung geschriebener Exportdateien (Selbsttest `selftest_exports.py`, Werkzeug `tools/check_exports.py`):
jede Datei wird mit einem anderen Programmteil gelesen, als sie geschrieben hat – SVG mit Qt, PDF mit MuPDF, PPTX/DOCX als
Zip und XML, CSV/Excel gegeneinander. Alle Funktionen liefern eine Liste von Mängeln (leer = in Ordnung)."""
import csv
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

import numpy as np

WIDTH = 1000                             # Vergleich zweier Bilder auf dieser Breite (Pixel)
NEAR = 4                                 # so weit darf dieselbe Linie in zwei Programmen auseinanderliegen (Pixel)
LONE = 60                                # Pixel Tinte ohne Gegenstück, ab denen etwas fehlt oder zu viel ist
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_R = "{http://schemas.openxmlformats.org/package/2006/relationships}"
_SVG = "{http://www.w3.org/2000/svg}"
_CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"


def _gray(rgb):
    return np.asarray(rgb, float)[..., :3].mean(axis=2) / 255.0


def _flat(root):
    """Verschachtelte <svg> (Komposition eines Reaktionspfads) kennt QtSvg nicht: als <g transform> -> gab es welche?"""
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    inner = [el for el in root.iter(_SVG + "svg") if el is not root]
    for el in inner:
        num = lambda k: float(re.match(r"[\d.]+", el.get(k) or "0").group())           # noqa: E731
        x, y, w, h = (float(v) for v in re.split(r"[ ,]+", el.get("viewBox")))
        t = f"scale({num('width') / w} {num('height') / h}) translate({-x} {-y})"
        el.tag = _SVG + "g"
        el.attrib.clear()
        el.set("transform", t)
    return bool(inner)


def _clip_layers(raw):
    """QtSvg und MuPDF übergehen Clip-Pfade. Deshalb je Clip-Bereich eine eigene SVG und sein Rechteck, in das der Prüfer
    selbst schneidet -> [(SVG, Rechteck (x0, y0, x1, y1) in Nutzerkoordinaten | None)]."""
    import copy
    root = ET.fromstring(raw)
    if _flat(root):                                           # Clip-Rechtecke lägen in verschobenen Koordinaten
        return [(ET.tostring(root, encoding="unicode"), None)]
    clips = {}
    for el in root.iter(_SVG + "clipPath"):
        r = el.find(_SVG + "rect")
        p = el.find(_SVG + "path")
        if r is not None:
            x, y, w, h = (float(r.get(k) or 0) for k in ("x", "y", "width", "height"))
            clips[el.get("id")] = (x, y, x + w, y + h)
        elif p is not None and not re.search(r"[a-zHVA]", re.sub(r"[z]", "", p.get("d") or "")) and p.get("transform") is None:
            v = [float(t) for t in re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", p.get("d"))]
            clips[el.get("id")] = (min(v[0::2]), min(v[1::2]), max(v[0::2]), max(v[1::2]))
    used = [c for c in clips if f"url(#{c})" in raw]
    if not used:
        return [(raw, None)]
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")

    def layer(want):
        tree = copy.deepcopy(root)

        def walk(el, inside):
            """Behält Teilbäume mit dem gesuchten Clip (want) bzw. alles ohne einen (None)."""
            for ch in list(el):
                m = re.search(r"url\(#([^)]+)\)", ch.get("clip-path") or "")
                cid = m.group(1) if m and m.group(1) in clips else None
                if ch.tag == _SVG + "defs" or cid is not None and cid == want:
                    continue
                if cid is not None:
                    el.remove(ch)
                    continue
                walk(ch, inside)
                if want is not None and ch.tag != _SVG + "g" and ch.tag != _SVG + "svg":
                    el.remove(ch)
        walk(tree, False)
        return ET.tostring(tree, encoding="unicode")
    return [(layer(None), None)] + [(layer(c), clips[c]) for c in used]


def svg_picture(path, width=WIDTH):
    """SVG mit QtSvg gezeichnet (weder matplotlib noch MuPDF), Clip-Rechtecke angewandt -> (Graubild, Mängel)."""
    out = None
    for svg, clip in _clip_layers(Path(path).read_text(encoding="utf-8")):
        g, bad = _svg_layer(svg, clip, width)
        if g is None:
            return None, bad
        out = g if out is None else np.minimum(out, g)
    return out, []


def _svg_layer(svg, clip, width):
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer
    r = QSvgRenderer(svg.encode("utf-8"))
    if not r.isValid():
        return None, ["SVG nicht lesbar (Qt)"]
    vb = r.viewBoxF()
    if vb.width() <= 0 or vb.height() <= 0:
        return None, ["SVG ohne Größe"]
    img = QImage(width, max(1, round(width * vb.height() / vb.width())), QImage.Format_RGB888)
    img.fill(0xFFFFFFFF)
    p = QPainter(img)
    if clip is not None:
        k = width / vb.width()
        p.setClipRect(QRectF((clip[0] - vb.x()) * k, (clip[1] - vb.y()) * k, (clip[2] - clip[0]) * k, (clip[3] - clip[1]) * k))
    r.render(p, QRectF(0, 0, img.width(), img.height()))
    p.end()
    a = np.frombuffer(img.constBits(), np.uint8).reshape(img.height(), img.bytesPerLine())[:, :img.width() * 3]
    return _gray(a.reshape(img.height(), img.width(), 3)), []


def png_picture(path):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(path) as im:
        im.load()
        if im.mode in ("RGBA", "LA", "P"):
            im = im.convert("RGBA")
            bg = Image.new("RGBA", im.size, "white")
            bg.alpha_composite(im)
            im = bg
        return _gray(np.asarray(im.convert("RGB").resize((WIDTH, max(1, round(WIDTH * im.height / im.width))), Image.LANCZOS)))


def png_size(path):
    from PIL import Image
    with Image.open(path) as im:
        dpi = im.info.get("dpi", (0, 0))[0]
        return ([f"nur {dpi:.0f} dpi"] if dpi < 299 else []) + ([f"nur {im.width} Pixel breit"] if im.width < 300 else [])


def pdf_picture(path):
    import pymupdf
    with pymupdf.open(str(path)) as doc:
        if doc.page_count < 1:
            return None, ["PDF ohne Seite"]
        page = doc[0]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(WIDTH / page.rect.width, WIDTH / page.rect.width), alpha=False)
        a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
        loose = [f[3] for f in page.get_fonts() if f[1] == "n/a" and f[2] != "Type3"]
        return _gray(a), [f"PDF: Schrift {n} nicht eingebettet" for n in loose]


def ink(g):
    """Anteil nicht weißer Fläche."""
    return float((g < 0.97).mean())


def _near(mask, r):
    """Maske um r Pixel verbreitert."""
    out = mask.copy()
    for ax in (0, 1):
        src = out.copy()
        for k in range(1, r + 1):
            out |= _shift(src, k, ax) | _shift(src, -k, ax)
    return out


def _shift(m, k, ax):
    out = np.zeros_like(m)
    a, b = [slice(None)] * 2, [slice(None)] * 2
    a[ax], b[ax] = (slice(k, None), slice(None, -k)) if k > 0 else (slice(None, k), slice(-k, None))
    out[tuple(a)] = m[tuple(b)]
    return out


def lone_ink(a, b):
    """(nur in a, nur in b): deutliche Tinte eines Bilds, neben der im anderen nichts steht [Pixel]."""
    h = min(a.shape[0], b.shape[0])
    a, b = a[:h], b[:h]
    return (int(((a < 0.75) & ~_near(b < 0.97, NEAR)).sum()), int(((b < 0.75) & ~_near(a < 0.97, NEAR)).sum()))


def compare(a, b, what):
    """Zwei Bilder derselben Abbildung: gleiche Form, jede Linie in beiden."""
    ra, rb = a.shape[0] / a.shape[1], b.shape[0] / b.shape[1]
    if abs(ra - rb) > 0.02 * max(ra, rb):
        return [f"{what}: anderes Seitenverhältnis ({ra:.3f} gegen {rb:.3f})"]
    more, less = lone_ink(a, b)
    return ([f"{what}: zu viel ({more} Pixel ohne Gegenstück)"] if more > LONE else []) + \
        ([f"{what}: es fehlt etwas ({less} Pixel ohne Gegenstück)"] if less > LONE else [])


def check_svg_text(path):
    raw = Path(path).read_text(encoding="utf-8")
    out = []
    root = ET.fromstring(raw)
    if next(root.iter(_SVG + "text"), None) is not None:
        out.append("SVG mit Text statt Pfaden: sieht ohne die Schrift anders aus")
    for el in root.iter():
        for k, v in el.attrib.items():
            if k.endswith("href") and v and not v.startswith(("#", "data:")):
                out.append(f"SVG verweist auf eine andere Datei: {v[:60]}")
    ids = {el.get("id") for el in root.iter() if el.get("id")}
    lost = {m for m in re.findall(r"url\(#([^)]+)\)", raw) if m not in ids}
    if lost:
        out.append(f"SVG: Verweise ins Leere ({len(lost)}, z. B. {sorted(lost)[0]})")
    return out


def check_figures(files):
    """SVG, PDF und PNG derselben Abbildung (gleicher Name) einzeln und gegeneinander."""
    by, out = {}, []
    for f in files:
        if f.suffix.lower() in (".svg", ".pdf", ".png"):
            by.setdefault(f.name[:-4], {})[f.suffix.lower()[1:]] = f
    for name, got in sorted(by.items()):
        pics = {}
        for ext, f in got.items():
            try:
                if ext == "svg":
                    bad = check_svg_text(f)
                    g, more = svg_picture(f)
                    bad += more
                elif ext == "pdf":
                    g, bad = pdf_picture(f)
                else:
                    g, bad = png_picture(f), png_size(f)
            except Exception as ex:
                g, bad = None, [f"nicht lesbar: {type(ex).__name__}: {ex}"]
            out += [f"{f.name}: {b}" for b in bad]
            if g is None:
                continue
            if ink(g) < 0.0005:
                out.append(f"{f.name}: leer")
            pics[ext] = g
        ref = "png" if "png" in pics else next(iter(pics), None)
        for ext in pics:
            if ext != ref:
                out += [f"{name}: {b}" for b in compare(pics[ext], pics[ref], f"{ext.upper()} gegen {ref.upper()}")]
    return out


def _package(path):
    """Zip-Paket (PPTX, DOCX, XLSX): jedes XML lesbar, jeder Verweis hat ein Ziel, jede Datei einen Inhaltstyp."""
    out = []
    with zipfile.ZipFile(path) as z:
        if z.testzip():
            return None, ["Zip beschädigt"]
        names = set(z.namelist())
        if len(names) != len(z.namelist()):
            out.append("doppelte Datei im Paket")
        xml = {n: ET.fromstring(z.read(n)) for n in names if n.endswith((".xml", ".rels"))}
        media = {n: z.read(n)[:8] for n in names if "/media/" in n}
    ct = xml.get("[Content_Types].xml")
    if ct is None:
        return None, ["kein [Content_Types].xml"]
    ext = {e.get("Extension", "").lower() for e in ct.iter(_CT + "Default")}
    parts = {e.get("PartName", "").lstrip("/") for e in ct.iter(_CT + "Override")}
    out += [f"ohne Inhaltstyp: {n}" for n in sorted(names) if n != "[Content_Types].xml" and n not in parts
            and n.rsplit(".", 1)[-1].lower() not in ext]
    out += [f"Inhaltstyp ohne Datei: {n}" for n in sorted(parts - names)]
    for n, r in xml.items():
        if not n.endswith(".rels"):
            continue
        p = PurePosixPath(n)
        base = p.parent.parent
        for e in r.iter(_R + "Relationship"):
            if e.get("TargetMode") == "External":
                continue
            t = e.get("Target")
            full = t.lstrip("/") if t.startswith("/") else _norm(base / t)
            if full not in names:
                out.append(f"{n}: Ziel fehlt: {t}")
    for n, head in media.items():
        if n.endswith(".png") and head[:4] != b"\x89PNG":
            out.append(f"{n}: kein PNG")
    return xml, out


def _norm(p):
    out = []
    for x in PurePosixPath(p).parts:
        if x == "..":
            out.pop()
        elif x != ".":
            out.append(x)
    return "/".join(out)


def slides(path):
    """[(Zahl Bilder, Tabellen [[Zellen]], Unterschrift)] je Folie, in Reihenfolge."""
    with zipfile.ZipFile(path) as z:
        n = sum(1 for x in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", x))
        roots = [ET.fromstring(z.read(f"ppt/slides/slide{k}.xml")) for k in range(1, n + 1)]
    out = []
    for r in roots:
        tabs = [[["".join(t.text or "" for t in tc.iter(_A + "t")) for tc in tr.iter(_A + "tc")] for tr in tb.iter(_A + "tr")]
                for tb in r.iter(_A + "tbl")]
        cap = " ".join("".join(t.text or "" for t in sp.iter(_A + "t")) for sp in r.iter(_P + "sp"))
        out.append((sum(1 for _ in r.iter(_P + "pic")), tabs, cap))
    return out


def check_pptx(path):
    xml, out = _package(path)
    if xml is None:
        return out
    size = next(xml["ppt/presentation.xml"].iter(_P + "sldSz"))
    W, H = int(size.get("cx")), int(size.get("cy"))
    ss = slides(path)
    if not ss:
        out.append("keine Folie")
    for k, (pics, tabs, cap) in enumerate(ss, 1):
        if not pics and not tabs:
            out.append(f"Folie {k}: weder Bild noch Tabelle")
        if not cap.strip():
            out.append(f"Folie {k}: ohne Unterschrift")
        r = xml[f"ppt/slides/slide{k}.xml"]
        if sum(1 for el in r.iter() if el.tag.endswith("}svgBlip")) < pics:
            out.append(f"Folie {k}: Bild ohne SVG")
        boxes = []
        for el in list(r.iter(_A + "xfrm")) + list(r.iter(_P + "xfrm")):
            o, e = el.find(_A + "off"), el.find(_A + "ext")
            if o is None or e is None or int(e.get("cx")) == 0:
                continue
            x, y, w, h = int(o.get("x")), int(o.get("y")), int(e.get("cx")), int(e.get("cy"))
            if x < 0 or y < 0 or x + w > W + 1 or y + h > H + 1:
                out.append(f"Folie {k}: ragt über die Folie")
            boxes.append((y, y + h, x, w))
        boxes = sorted(set(boxes))                                  # eingebettetes Objekt: Rahmen und Vorschaubild liegen genau aufeinander
        if any(b[0] < a[1] - 2 for a, b in zip(boxes, boxes[1:])):
            out.append(f"Folie {k}: Bild oder Tabelle und Text überlappen")
        for t in tabs:
            if len({len(row) for row in t}) != 1:
                out.append(f"Folie {k}: Tabelle mit ungleich langen Zeilen")
    return out


def check_docx(path):
    xml, out = _package(path)
    if xml is None:
        return out
    body = xml.get("word/document.xml")
    if body is None or not "".join(t.text or "" for t in body.iter() if t.tag.endswith("}t")).strip():
        out.append("Word-Datei ohne Text")
    return out


def read_csv(path):
    raw = Path(path).read_bytes()
    rows = list(csv.reader(raw.decode("utf-8-sig").splitlines()))
    return raw, rows


def check_csv(path):
    raw, rows = read_csv(path)
    out = []
    if not raw.startswith(b"\xef\xbb\xbf"):
        out.append("CSV ohne BOM (Excel liest Sonderzeichen falsch)")
    if len(rows) < 2:
        out.append("CSV ohne Daten")
    if len({len(r) for r in rows}) > 1:
        out.append("CSV mit ungleich langen Zeilen")
    if rows and not any(c.strip() for c in rows[0]):
        out.append("CSV ohne Kopf")
    if any(c.strip().lower() in ("nan", "inf", "-inf") for r in rows for c in r):
        out.append("CSV enthält nan/inf")
    return out


def check_xlsx(path):
    from openpyxl import load_workbook
    _, out = _package(path)
    wb = load_workbook(path, read_only=True)
    try:
        sheets = {ws.title: [r for r in ws.iter_rows(values_only=True)] for ws in wb.worksheets}
    finally:
        wb.close()
    for n, rows in sheets.items():
        if not any(v is not None for r in rows for v in r):
            out.append(f"Blatt „{n}“ leer")
        if any(isinstance(v, str) and v.startswith("#") and v.endswith("!") for r in rows for v in r):
            out.append(f"Blatt „{n}“ mit Fehlerwert")
    return out


def numbers(cells):
    """Zahlen aus angezeigten Zellen in Reihenfolge (Minus und Leerzeichen vereinheitlicht)."""
    out = []
    for c in cells:
        if isinstance(c, (int, float)) and not isinstance(c, bool):
            out.append(float(c))
        elif isinstance(c, str):
            t = c.replace("−", "-").replace("\u2009", "").replace("\u202f", "")
            if re.fullmatch(r"\s*[+-]?\d+(\.\d+)?\s*", t):
                out.append(float(t))
    return out


def same_numbers(shown, path, tol=0.0):
    """Stehen alle angezeigten Zahlen in dieser Excel- oder PPTX-Datei? shown: [[Zellen]]"""
    want = numbers(c for r in shown for c in r)
    if not want:
        return []
    if Path(path).suffix == ".csv":                            # Rohwerte: höchstens genauer als die Anzeige
        have = numbers(c for r in read_csv(path)[1] for c in r)
    elif Path(path).suffix == ".pptx":
        have = numbers(c for _, tabs, _ in slides(path) for t in tabs for r in t for c in r)
    else:
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True)
        have = numbers(v for ws in wb.worksheets for r in ws.iter_rows(values_only=True) for v in r)
        wb.close()
    miss = [v for v in want if not any(abs(v - h) <= tol + 1e-12 * max(1, abs(v)) for h in have)]
    return [f"{Path(path).name}: {len(miss)} angezeigte Zahlen fehlen (z. B. {miss[0]:g})"] if miss else []


CHECKS = {".pptx": check_pptx, ".docx": check_docx, ".csv": check_csv, ".xlsx": check_xlsx}


def check_files(files):
    """Alle Dateien eines Exports prüfen -> [Mangel]; auch Namen: doppelt (Groß/klein), verbotene Zeichen, Länge."""
    files = [Path(f) for f in files]
    out = [f"{f.name}: fehlt oder leer" for f in files if not f.is_file() or not f.stat().st_size]
    files = [f for f in files if f.is_file() and f.stat().st_size]
    seen = {}
    for f in files:
        key = str(f).casefold()
        if key in seen:
            out.append(f"{f.name}: doppelter Dateiname")
        seen[key] = f
        if re.search(r'[<>:"|?*\\/]', f.name) or len(f.name) > 150 or f.stem != f.stem.strip(" ."):
            out.append(f"{f.name}: ungeeigneter Dateiname")
    out += check_figures(files)
    for f in files:
        fn = CHECKS.get(f.suffix.lower())
        if fn is None:
            continue
        try:
            out += [f"{f.name}: {b}" for b in fn(f)]
        except Exception as ex:
            out.append(f"{f.name}: nicht lesbar: {type(ex).__name__}: {ex}")
    return out
