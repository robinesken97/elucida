"""Strukturbilder der internen CV-Standards (assets/standards/*.svg) aus eigenen Koordinaten zeichnen.

Sandwich-Darstellung mit gestaffelten Cp-Ringen (Vorderkante fett), Maße wie ACS 1996 (Bindung 14,4 pt, Linie 0,6 pt,
Schrift 10 pt). Schwarz als #000000: `images.recolor_svg` färbt es um. Aufruf nach Änderungen: python tools/make_standards.py
"""
import math
from pathlib import Path

from matplotlib.font_manager import FontProperties
from matplotlib.textpath import TextPath

OUT = Path(__file__).resolve().parent.parent / "assets" / "standards"
BOND = 14.4                     # pt, wie `tabs/cv.REF_BOND_PT`
LW, BOLD = 0.6, 2.0             # Linienbreite, Breite der Vorderkante
R, FLAT = 13.7, 0.40            # Ring: Radius und Stauchung in der Perspektive
TOP, BOTTOM = -15.9, 16.3       # Mitten der Ringe, Fe bei 0
SIZE = 10.0                     # Schriftgröße
INK = "#000000"


class Drawing:
    def __init__(self):
        self.out, self.pts = [], []

    def poly(self, *pts):
        self.pts.extend(pts)
        self.out.append('<path d="M%sZ" fill="%s"/>' % ("L".join("%.2f %.2f" % p for p in pts), INK))

    def line(self, a, b, wa=LW, wb=LW):
        """Gefüllte Linie von a nach b; verschiedene Breiten ergeben die keilförmige Ringkante."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        d = math.hypot(dx, dy)
        nx, ny = -dy / d / 2, dx / d / 2
        self.poly((a[0] + nx * wa, a[1] + ny * wa), (b[0] + nx * wb, b[1] + ny * wb),
                  (b[0] - nx * wb, b[1] - ny * wb), (a[0] - nx * wa, a[1] - ny * wa))

    def ellipse(self, cy, rx, ry):
        self.pts += [(-rx - LW, cy - ry - LW), (rx + LW, cy + ry + LW)]
        self.out.append('<ellipse cx="0" cy="%.2f" rx="%.2f" ry="%.2f" fill="none" stroke="%s" stroke-width="%s"/>'
                        % (cy, rx, ry, INK, LW))

    def text(self, label, x, y):
        """Beschriftung als Pfad (DejaVu Sans), Tintenmitte bei (x, y)."""
        path = TextPath((0, 0), label, size=SIZE, prop=FontProperties(family="DejaVu Sans"))
        box = path.get_extents()
        ox, oy = x - (box.x0 + box.x1) / 2, y + (box.y0 + box.y1) / 2
        d = []
        for v, code in path.iter_segments():
            if code == path.CLOSEPOLY:
                d.append("Z")
                continue
            d.append({path.MOVETO: "M", path.LINETO: "L", path.CURVE3: "Q", path.CURVE4: "C"}[code]
                     + " ".join("%.2f %.2f" % (ox + v[i], oy - v[i + 1]) for i in range(0, len(v), 2)))
        self.pts += [(ox + box.x0, oy - box.y1), (ox + box.x1, oy - box.y0)]
        self.out.append('<path d="%s" fill="%s"/>' % ("".join(d), INK))

    def svg(self):
        xs, ys = [p[0] for p in self.pts], [p[1] for p in self.pts]
        x0, y0, w, h = min(xs) - 0.3, min(ys) - 0.3, max(xs) - min(xs) + 0.6, max(ys) - min(ys) + 0.6
        return ('<svg xmlns="http://www.w3.org/2000/svg" width="%.2fpt" height="%.2fpt" viewBox="%.2f %.2f %.2f %.2f">\n%s\n'
                '</svg>\n' % (w, h, x0, y0, w, h, "\n".join(self.out)))


def ring(cy, angles):
    return [(R * math.cos(math.radians(a)), cy + R * FLAT * math.sin(math.radians(a))) for a in angles]


def step(p, angle, length=BOND):
    return p[0] + length * math.cos(math.radians(angle)), p[1] + length * math.sin(math.radians(angle))


def shorten(a, b, at_a=0.0, at_b=0.0):
    d = math.dist(a, b)
    return (a[0] + (b[0] - a[0]) * at_a / d, a[1] + (b[1] - a[1]) * at_a / d), \
           (b[0] + (a[0] - b[0]) * at_b / d, b[1] + (a[1] - b[1]) * at_b / d)


def ferrocene(acetyl=False):
    g = Drawing()
    # oberer Ring: Spitze hinten, Vorderkante unten
    a0, a1, a2, a3, a4 = ring(TOP, (-90, -18, 54, 126, 198))
    g.line(a4, a0), g.line(a0, a1)
    g.line(a1, a2, LW, BOLD), g.line(a2, a3, BOLD, BOLD), g.line(a3, a4, BOLD, LW)
    g.ellipse(TOP, R * 0.5, R * FLAT * 0.55)
    # unterer Ring (gestaffelt): Spitze vorn, hintere Kante mit Lücke für die Bindung zum Eisen
    b0, b1, b2, b3, b4 = ring(BOTTOM, (90, 162, 234, 306, 18))
    g.line(b1, b2), g.line(b3, b4)
    g.line(b2, (-2.0, b2[1])), g.line((2.0, b3[1]), b3)
    g.line(b1, b0, LW, BOLD), g.line(b0, b4, BOLD, LW)
    g.ellipse(BOTTOM, R * 0.5, R * FLAT * 0.55)
    # Fe und die Bindungen zu den Ringmitten; oben verschwindet sie hinter der Vorderkante
    g.text("Fe", 0.6, 0.0)
    g.line((0, TOP + 0.5), (0, TOP + 2.5))
    g.line((0, a2[1] + 2.0), (0, -5.6))
    g.line((0, 5.6), (0, BOTTOM - 0.5))
    if acetyl:
        for start, up in ((a1, -1), (b4, 1)):
            c = step(start, 52 * up)
            me = step(c, 112 * up if up < 0 else -7)
            o = step(c, 7 * up if up < 0 else 113)
            g.line(start, c), g.line(c, me)
            p, q = shorten(c, o, at_b=5.0)
            nx, ny = -(q[1] - p[1]) / math.dist(p, q), (q[0] - p[0]) / math.dist(p, q)
            for k in (-1.3, 1.3):                        # C=O: zwei Linien mittig
                g.line((p[0] + nx * k, p[1] + ny * k), (q[0] + nx * k, q[1] + ny * k))
            g.text("O", *o)
    return g.svg()


if __name__ == "__main__":
    for name, acetyl in (("ferrocene", False), ("diacetylferrocene", True)):
        (OUT / f"{name}.svg").write_text(ferrocene(acetyl), encoding="utf-8", newline="\n")
        print(name, ferrocene(acetyl).split(">")[0])
