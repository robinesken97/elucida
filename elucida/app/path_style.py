"""elucida/app/path_style.py - Zeichenfläche eines Reaktionspfads im Bildstil der SI (si/presets.py), nur für SI und Export.

Die Zeichenfläche wird als Ganzes auf die Breite des Stils verkleinert. Schrift und Linien eines eingesetzten Diagramms lägen dann
unter den Grenzen des Verlags: Es wird aus seinen Daten neu gezeichnet, so kräftig, dass es gedruckt darin liegt. Die Achsenfläche
bleibt genau, wo sie war (daneben Gezeichnetes passt weiter), nur die Ränder wachsen mit den Zahlen. Strukturen und Texte der
Zeichenfläche schrumpfen mit. Die gespeicherte Zeichnung ändert sich nie."""
from __future__ import annotations

import math
import re
import uuid
import xml.etree.ElementTree as ET
from pathlib import Path

from elucida.si import presets as PRE

SVG, XLINK = "http://www.w3.org/2000/svg", "http://www.w3.org/1999/xlink"
CM = 2.54 / 72                                             # pt -> cm
LIMITS = ("font_min", "font_max", "index_min", "line_min")


def _matrix(text):
    """transform einer Gruppe des Editors („matrix(a b c d e f)“) -> 6 Zahlen; anderes: None."""
    if not text:
        return 1.0, 0.0, 0.0, 1.0, 0.0, 0.0
    m = re.fullmatch(r"\s*matrix\(([^()]*)\)\s*", text)
    v = [float(x) for x in re.split(r"[\s,]+", m.group(1).strip())] if m else []
    return tuple(v) if len(v) == 6 else None


def _mul(p, q):
    a, b, c, d, e, f = p
    g, h, i, j, k, l = q                                   # noqa: E741
    return a * g + c * h, b * g + d * h, a * i + c * j, b * i + d * j, a * k + c * l + e, b * k + d * l + f


def _nested(el, m=(1.0, 0.0, 0.0, 1.0, 0.0, 0.0)):
    """[(Elternteil, Stelle, eingesetztes <svg>, Matrix dorthin)]; Matrix None: unbekannte Angabe auf dem Weg."""
    for i, x in enumerate(list(el)):
        own = _matrix(x.get("transform")) if m else None
        if x.tag == f"{{{SVG}}}svg":
            yield el, i, x, m
        else:
            yield from _nested(x, _mul(m, own) if own else None)


def _paths(el):
    """Woran ein eingesetztes Diagramm zu erkennen ist: alle seine Linien."""
    return [" ".join((x.get("d") or "").split()) for x in el.iter(f"{{{SVG}}}path")]


def _num(el, key, default=0.0):
    m = re.match(r"\s*(-?[\d.]+(?:e[-+]?\d+)?)", el.get(key) or "", re.I)
    return float(m.group(1)) if m else default


def _margins(F):
    """(Breite, Höhe der Figur, Ränder links, unten, rechts, oben) in pt."""
    W, H = (float(x) * 72 for x in F.fig.get_size_inches())
    q = F.ax.get_position()
    return W, H, q.x0 * W, q.y0 * H, (1 - q.x1) * W, (1 - q.y1) * H


def _build(host, rec, style, size=None):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from elucida.app.path_composition import profile_figure
    prof, fig = host.tab.st["profile"], Figure()
    FigureCanvasAgg(fig)
    had, was = "size_cm" in prof, prof.get("size_cm")
    if size:
        prof["size_cm"] = [x * CM for x in size]
    try:
        with PRE.drawing(style):
            F, _notes = profile_figure(host, rec["mode"], rec.get("frame", False), rec.get("layout") or {}, fig, rec.get("v", 1) > 2)
            PRE.finish(fig, style)
    finally:
        if size:
            prof.pop("size_cm", None)
            if had:
                prof["size_cm"] = was
    return F


def redrawn(host, rec, style, factor, work):
    """Diagramm mit Schrift und Linien, die um `factor` verkleinert in den Grenzen liegen. -> (<svg>, (x, y, b, h) in pt im Rahmen des
    bisherigen Bilds, Maße)"""
    strong = {k: style[k] / factor for k in LIMITS if style.get(k)}
    if style.get("fonts"):
        strong["fonts"] = style["fonts"]
    W0, H0, l0, b0, r0, t0 = _margins(_build(host, rec, None))
    F = _build(host, rec, strong)
    W, H, le, bo, ri, to = _margins(F)
    if max(abs(le - l0), abs(bo - b0), abs(ri - r0), abs(to - t0)) > 0.3:      # Achsenfläche wie bisher, Ränder nach der neuen Schrift
        F = _build(host, rec, strong, (W0 - l0 - r0 + le + ri, H0 - b0 - t0 + bo + to))
        W, H, le, bo, ri, to = _margins(F)
    out = Path(work) / ("styled_" + uuid.uuid4().hex + ".svg")
    F.cfg.update(output=str(out), extra_formats=[], size_cm=[W * CM, H * CM])
    F.export()
    try:
        return ET.parse(out).getroot(), (l0 - le, t0 - to, W, H), PRE.measure(F)
    finally:
        out.unlink(missing_ok=True)


def _put(parent, i, old, new, at, prefix):
    """`new` an die Stelle von `old`; at: Lage in pt im Rahmen des alten Bilds."""
    for x in new.iter():
        for k, v in list(x.attrib.items()):
            if k == "id":
                x.set(k, prefix + v)
            elif k.rpartition("}")[2] == "href" and v.startswith("#"):
                x.set(k, "#" + prefix + v[1:])
            elif "url(#" in v:
                x.set(k, v.replace("url(#", "url(#" + prefix))
    for x in [x for x in new if x.tag == f"{{{SVG}}}metadata"]:
        new.remove(x)
    sx, sy = _num(old, "width") / _box(old)[2], _num(old, "height") / _box(old)[3]
    x, y, w, h = at
    for k, v in (("x", _num(old, "x") + x * sx), ("y", _num(old, "y") + y * sy), ("width", w * sx), ("height", h * sy)):
        new.set(k, f"{v:.6g}")
    new.set("preserveAspectRatio", "none")
    new.tail = old.tail
    parent.remove(old)
    parent.insert(i, new)


def _box(el):
    return [float(x) for x in re.split(r"[\s,]+", el.get("viewBox").strip())]


def _corners(m, el):
    x, y, w, h = (_num(el, k) for k in ("x", "y", "width", "height"))
    return [(m[0] * px + m[2] * py + m[4], m[1] * px + m[3] * py + m[5]) for px in (x, x + w) for py in (y, y + h)]


def styled(host, svg, meta, work):
    """SVG der Zeichenfläche im gerade geltenden Bildstil. -> (Datei, Maße oder None); ohne Stil die gespeicherte Datei selbst."""
    style = PRE.active()
    if not style:
        return Path(svg), None
    ET.register_namespace("", SVG)
    ET.register_namespace("xlink", XLINK)
    records = host.tab.pages.prof.get("composition_assets", {})
    todo = [(records[r["key"]], _paths(ET.fromstring(r["svg"].encode("utf-8")))) for r in meta.get("assets", [])
            if r["kind"] == "profile" and r.get("svg")]
    k = None
    for _round in range(3):                                # breitere Ränder machen das Ganze breiter, den Faktor also kleiner
        root = ET.parse(svg).getroot()
        box = _box(root)
        unit = _num(root, "width") / box[2]                # Einheit der Zeichnung in pt
        w, h = (x * unit * CM for x in box[2:])
        k = k or PRE.scale_of(style, w, h)
        x0, y0, x1, y1 = box[0], box[1], box[0] + box[2], box[1] + box[3]
        facts, free = [], list(todo)
        for n, (parent, i, old, m) in enumerate(list(_nested(root))):
            hit = next((t for t in free if t[1] == _paths(old)), None)
            if hit is None or m is None or not old.get("viewBox"):
                continue
            free.remove(hit)
            _x, _y, vw, vh = _box(old)
            s = min(math.hypot(m[0], m[1]) * _num(old, "width") / vw, math.hypot(m[2], m[3]) * _num(old, "height") / vh) * unit
            new, at, got = redrawn(host, hit[0], style, k * s, work)
            _put(parent, i, old, new, at, f"s{n}_")
            for x, y in _corners(m, new):
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
            facts.append({q: got[q] * s for q in ("font", "font_max", "index", "line") if got.get(q)})
        w, h = (x1 - x0) * unit * CM, (y1 - y0) * unit * CM
        now = PRE.scale_of(style, w, h)
        if now > k * 0.995:
            break
        k = now
    root.set("viewBox", f"{x0:.6g} {y0:.6g} {x1 - x0:.6g} {y1 - y0:.6g}")
    root.set("width", f"{(x1 - x0) * unit:.6g}pt")
    root.set("height", f"{(y1 - y0) * unit:.6g}pt")
    out = Path(work) / (Path(svg).stem + "_style.svg")
    ET.ElementTree(root).write(out, encoding="utf-8", xml_declaration=True)
    small = [float(x) for x in re.findall(r'<s\b[^>]*\bsize="([\d.]+)"', Path(svg).with_suffix(".cdxml").read_text(encoding="utf-8"))]
    pixels = len(todo) < len(meta.get("assets", []))       # 3D-Ansichten sind Pixelbilder
    return out, {"w": w, "h": h, "font_max": max((f["font_max"] for f in facts if "font_max" in f), default=None),
                 **{q: min((f[q] for f in facts if q in f), default=None) for q in ("font", "index", "line")},
                 "struct": min(small, default=None), "pixels": pixels, "inner": False, "k": k}


def dpi(style, facts):
    """Auflösung des Pixelbilds vor dem Verkleinern: so fein, dass es danach die des Stils hat; nie gröber als bisher (300)."""
    if not style:
        return 300
    want = (style.get("dpi_mixed") or style.get("dpi_photo")) if facts["pixels"] else style.get("dpi_line")
    return max(300, math.ceil((want or 0) * facts["k"]))
