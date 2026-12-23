"""Energieprofil als CDXML: Linien, Pfeile, Texte und Strukturen als einzelne, bearbeitbare Objekte an ihrer Stelle im Bild.

Geschrieben wird, was in der fertigen Abbildung steht (`diagram_layout.build_levels`), in Punkt auf einer Seite in der Größe der
Abbildung. Strukturen kommen aus ihrer CDXML (Atome und Bindungen bleiben Chemie), ohne CDXML fehlen sie und werden gemeldet."""
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
from matplotlib.colors import to_rgb

from elucida.app import project as PRJ
from elucida.core import figtexts as FT

_REFS = ("id", "B", "E", "SupersededBy", "BondOrdering", "BondCircularOrdering", "ConnectionOrder", "BracketedObjectIDs", "Attachments")
_POINTS = ("p", "Head3D", "Tail3D", "Center3D", "MajorAxisEnd3D", "MinorAxisEnd3D")


class Page:
    """Sammelt die Objekte einer Seite; Farben und Schriften stehen in den Tabellen des Dokuments."""

    def __init__(self, w, h):
        self.root = ET.fromstring(PRJ.EMPTY_CDXML.split("?>", 1)[1].split(">", 1)[1])
        self.page = self.root.find("page")
        box = f"0 0 {w:.2f} {h:.2f}"
        self.root.set("BoundingBox", box)
        self.page.set("BoundingBox", box)
        self.h, self.n, self.colors, self.fonts = h, 10, {}, {"Arial": "3"}

    def add(self, tag, **kw):
        self.n += 1
        return ET.SubElement(self.page, tag, dict({"id": str(self.n)}, **{k: str(v) for k, v in kw.items()}))

    def color(self, c):
        """Nummer in der Farbtabelle (0 = Schwarz, 2 aufwärts: Einträge der Tabelle)."""
        rgb = tuple(round(float(v), 4) for v in to_rgb(c))
        if rgb == (0, 0, 0):
            return "0"
        if rgb not in self.colors:
            t = self.root.find("colortable")
            ET.SubElement(t, "color", dict(zip("rgb", map(str, rgb))))
            self.colors[rgb] = str(len(t) + 1)               # 0 und 1 sind fest, die Tabelle zählt ab 2
        return self.colors[rgb]

    def font(self, name):
        if name not in self.fonts:
            i = str(100 + len(self.fonts))
            ET.SubElement(self.root.find("fonttable"), "font", dict(id=i, charset="utf-8", name=name))
            self.fonts[name] = i
        return self.fonts[name]

    # -- Objekte; Koordinaten in pt von oben links
    def line(self, p, color, lw, ls="-"):
        """Strecke oder (ab drei Punkten) weiche Kurve durch die Punkte."""
        p = np.asarray(p, float)
        kw = dict(color=self.color(color), LineWidth=f"{lw:.2f}")
        dash = {"--": "Dashed", ":": "Dashed"}.get(ls) or ("Dashed" if isinstance(ls, tuple) else None)
        if len(p) == 2:
            if dash:
                kw["LineType"] = dash
            return self.add("graphic", GraphicType="Line", BoundingBox=f"{p[1][0]:.2f} {p[1][1]:.2f} {p[0][0]:.2f} {p[0][1]:.2f}", **kw)
        p = p[np.unique(np.linspace(0, len(p) - 1, min(len(p), 61)).round().astype(int))]
        t = np.gradient(p, axis=0) / 3                       # Bézierkurve durch die Punkte, Tangente aus den Nachbarn
        pts = np.stack([p - t, p, p + t], axis=1).reshape(-1, 2)
        if dash:
            kw["LineType"] = dash
        return self.add("curve", CurvePoints=" ".join(f"{x:.2f} {y:.2f}" for x, y in pts), **kw)

    def arrow(self, tail, head, color, lw, both=False):
        kw = dict(ArrowheadType="Solid", ArrowheadHead="Full", HeadSize="1000", ArrowheadCenterSize="875", ArrowheadWidth="250")
        if both:
            kw["ArrowheadTail"] = "Full"
        box = f"{min(tail[0], head[0]):.2f} {min(tail[1], head[1]):.2f} {max(tail[0], head[0]):.2f} {max(tail[1], head[1]):.2f}"
        return self.add("arrow", BoundingBox=box, Head3D=f"{head[0]:.2f} {head[1]:.2f} 0", Tail3D=f"{tail[0]:.2f} {tail[1]:.2f} 0",
                        color=self.color(color), LineWidth=f"{lw:.2f}", **kw)

    def text(self, text, box, size, color, ha="center", bold=False, italic=False, angle=0, font="Arial"):
        """Text an der Stelle seines Rahmens (x0, y0, x1, y1); hoch, tief, kursiv und fett bleiben Formate."""
        x0, y0, x1, y1 = box
        lines = text.split("\n")
        x = {"left": x0, "right": x1}.get(ha, (x0 + x1) / 2)
        y = y0 + .78 * size if len(lines) > 1 else y1 - .24 * size                       # Grundlinie der ersten Zeile
        kw = dict(Justification={"left": "Left", "right": "Right"}.get(ha, "Center"), InterpretChemically="no")
        if angle:                                            # gedrehter Achsentitel: um seine Mitte
            x, y = (x0 + x1) / 2 + .3 * size, (y0 + y1) / 2
            kw["RotationAngle"] = str(int(-angle % 360 * 65536))
        t = self.add("t", p=f"{x:.2f} {y:.2f}", BoundingBox=" ".join(f"{v:.2f}" for v in box), **kw)
        runs = FT.text_runs(text, sym=True) if "$" in text else [(text, frozenset())]
        for part, f in runs if runs is not None else [(FT.to_plain(text) or text, frozenset())]:
            face = (1 if bold or "b" in f else 0) | (2 if italic or "i" in f else 0) | (32 if "sub" in f else 0) | (64 if "sup" in f else 0)
            s = ET.SubElement(t, "s", dict(font=self.font(font), size=f"{size:.2f}", color=self.color(color), face=str(face)))
            s.text = part
        return t

    def structure(self, path, box):
        """Fragmente einer CDXML, gleichmäßig skaliert und mittig in den Rahmen gelegt. -> gefunden?"""
        from elucida.core.chem import cdxml_text
        text = re.sub(r"<!DOCTYPE[^>]*>", "", cdxml_text(path))
        src = ET.fromstring(text.encode("utf-8"))
        objs = [el for page in src.iter("page") for el in page if el.tag in ("fragment", "group", "graphic", "t", "arrow", "curve")]
        xy = [tuple(map(float, el.get("p").split()[:2])) for o in objs for el in o.iter() if el.get("p")]
        if not xy or not any(o.tag in ("fragment", "group") for o in objs):
            return False
        size = float(src.get("LabelSize") or 10)          # RDKit schreibt leere Maße (BondLength="")
        lo, hi = np.min(xy, axis=0) - .4 * size, np.max(xy, axis=0) + .4 * size
        x0, y0, x1, y1 = box
        k = min((x1 - x0) / max(hi[0] - lo[0], 1e-6), (y1 - y0) / max(hi[1] - lo[1], 1e-6))
        shift = np.array([(x0 + x1) / 2, (y0 + y1) / 2]) - k * (lo + hi) / 2
        fonts = {f.get("id"): f.get("name") for f in src.iter("font")}
        base = self.n + 1

        def move(v):
            n = [float(t) for t in v.split()]
            return " ".join(f"{(k * t + shift[i % 2]):.2f}" for i, t in enumerate(n))
        ids = {}
        for o in objs:
            for el in o.iter():
                if el.get("id"):
                    ids.setdefault(el.get("id"), str(base + len(ids)))
        self.n = base + len(ids)
        for o in objs:
            for el in o.iter():
                for a in _REFS:
                    if el.get(a):
                        el.set(a, " ".join(ids.get(i, i) for i in el.get(a).split()))
                for a in _POINTS:
                    if el.get(a):
                        head = el.get(a).split()
                        el.set(a, " ".join([move(" ".join(head[:2]))] + head[2:]))
                for a in ("BoundingBox", "CurvePoints"):
                    if el.get(a):
                        el.set(a, move(el.get(a)))
                for a in ("color", "bgcolor"):               # Farbtabelle der Quelle gilt hier nicht: schwarz wie im Bild
                    el.attrib.pop(a, None)
                for a in ("size", "LabelSize", "CaptionSize", "LineWidth", "BoldWidth", "BondLength", "HashSpacing", "MarginWidth", "LabelLineHeight"):
                    if el.get(a) and re.fullmatch(r"[\d.]+", el.get(a)):
                        el.set(a, f"{k * float(el.get(a)):.3f}")
                if el.tag == "s" and el.get("font"):
                    el.set("font", self.font(fonts.get(el.get("font"), "Arial")))
            for a, v in (("LineWidth", .6), ("BoldWidth", 2.), ("HashSpacing", 2.5), ("BondLength", 14.4), ("LabelSize", 10.), ("MarginWidth", 1.6)):
                if o.tag in ("fragment", "group") and not o.get(a):   # Maße des Dokuments, mit skaliert
                    o.set(a, f"{k * float(src.get(a) or v):.3f}")
            self.page.append(o)
        return True

    def write(self, path):
        head = '<?xml version="1.0" encoding="UTF-8" ?>\n<!DOCTYPE CDXML SYSTEM "http://www.cambridgesoft.com/xml/cdxml.dtd" >\n'
        Path(path).write_text(head + ET.tostring(self.root, encoding="unicode") + "\n", encoding="utf-8")
        return Path(path)


def write(F, prof, path, font="Arial"):
    """Fertige Abbildung `F` des Stufenbilds als CDXML. -> (Pfad, [Dateien der Strukturen, die sich nicht übernehmen ließen])"""
    fig, ax = F.fig, F.ax
    W, H = fig.get_size_inches() * 72
    rend, px = fig.canvas.get_renderer(), fig.dpi / 72
    pg, missing = Page(W, H), []

    def pt(p):
        p = np.atleast_2d(np.asarray(p, float)) / px
        return np.column_stack([p[:, 0], H - p[:, 1]])

    def box(b):
        return b.x0 / px, H - b.y1 / px, b.x1 / px, H - b.y0 / px
    for line in ax.lines:                                     # Verbinder, Stufen, Balken der Abschnitte, Hilfslinien
        x, y = np.asarray(line.get_xdata(), float), np.asarray(line.get_ydata(), float)
        if len(x) < 2 or line.get_linestyle() in ("None", "none", "") or to_rgb(line.get_color()) == to_rgb(ax.get_facecolor()):
            continue                                          # Lücken einer unterbrochenen Linie sind weiß übermalt
        pg.line(pt(line.get_transform().transform(np.column_stack([x, y]))), line.get_color(), line.get_linewidth(), line.get_linestyle())
    for name, sp in ax.spines.items():
        if sp.get_visible():
            b = ax.get_window_extent(rend)
            ends = {"left": ((b.x0, b.y0), (b.x0, b.y1)), "right": ((b.x1, b.y0), (b.x1, b.y1)), "top": ((b.x0, b.y1), (b.x1, b.y1)),
                    "bottom": ((b.x0, b.y0), (b.x1, b.y0))}[name]
            pg.line(pt(ends), sp.get_edgecolor(), sp.get_linewidth())
    for tick in ax.yaxis.get_major_ticks():
        lb, y = tick.label1, tick.get_loc()
        if lb.get_visible() and lb.get_text() and ax.get_ylim()[0] <= y <= ax.get_ylim()[1] and ax.spines["left"].get_visible():
            x0, y0 = ax.transAxes.transform((0, 0))[0], ax.transData.transform((0, y))[1]
            pg.line(pt([(x0, y0), (x0 + 6 * px, y0)]), "black", .8)
            pg.text(lb.get_text(), box(lb.get_window_extent(rend)), lb.get_fontsize(), lb.get_color(), "right", font=font)
    texts = [t for t in [*ax.texts, *fig.texts, ax.xaxis.label, ax.yaxis.label] if t.get_visible() and t.get_text().strip()]
    for t in texts:
        pg.text(t.get_text(), box(t.get_window_extent(rend)), t.get_fontsize(), t.get_color(), t.get_ha() if not t.get_rotation() else "center",
                t.get_fontweight() in ("bold", 700), t.get_fontstyle() == "italic", t.get_rotation(), font)
    for a in ax.texts:                                        # Pfeile sind Anmerkungen ohne Text
        arr = getattr(a, "arrow_patch", None)
        if arr is None or not a.get_visible():
            continue
        tr = {"data": ax.transData, "axes fraction": ax.transAxes}.get(a.xycoords)
        tt = {"data": ax.transData, "axes fraction": ax.transAxes}.get(a.anncoords)
        if tr is not None and tt is not None:
            tail, head = pt(tt.transform(a.xyann))[0], pt(tr.transform(a.xy))[0]
            pg.arrow(tail, head, arr.get_edgecolor(), arr.get_linewidth(), both="<|" in str(a.arrowprops.get("arrowstyle", "")))
    for uid, d in prof["species"].items():
        a = F.axes_items.get("image_profile_" + uid)
        if a is None or not d.get("structure"):
            continue
        p = Path(d["structure"])
        try:
            ok = p.suffix.lower() == ".cdxml" and pg.structure(p, box(a.get_window_extent(rend)))
        except (ET.ParseError, ValueError, OSError):
            ok = False
        if not ok:
            missing.append(p.name)
    missing += [k for k in F.axes_items if k.startswith("image_annotation_")][:1] and ["3D"]
    return pg.write(path), missing
