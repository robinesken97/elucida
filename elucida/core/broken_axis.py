"""elucida/core/broken_axis.py - unterbrochene x-Achse: Skala ohne die ausgeblendeten Bereiche, Teilstriche, Bruchzeichen.

Gemeinsam für den NMR-Tab (`tabs/nmr_view.py`) und die Abbildungen der Vergleiche (`core.tddft.SimpleFigure`, `cfg["x_breaks"]`).
Die Daten behalten ihre echten x-Werte; nur die Skala der Achse staucht jeden Schnitt auf eine schmale Lücke. Alle Teile haben
denselben Maßstab. Schnitte: [{"lo", "hi"}], die Teile dazwischen: [(lo, hi)], beide aufsteigend.
"""
from __future__ import annotations

import math

import numpy as np
from matplotlib.ticker import MaxNLocator

GAP = 0.012                          # Breite einer Lücke als Anteil der Achse (`SimpleFigure`)


def merge_ranges(items):
    """Überlappende Bereiche zusammenfassen (Schnitte) -> neue Liste, aufsteigend."""
    out = []
    for r in sorted(({"lo": float(r["lo"]), "hi": float(r["hi"])} for r in items), key=lambda r: r["lo"]):
        if out and r["lo"] <= out[-1]["hi"]:
            out[-1]["hi"] = max(out[-1]["hi"], r["hi"])
        else:
            out.append(r)
    return out


def cut_functions(cuts, lo, hi, gap=None):
    """Skala ohne die ausgeblendeten Bereiche (Mnova „Cut“): jeder Schnitt schrumpft auf eine schmale Lücke (gap in
    ppm). -> (vor, zurück) für matplotlibs FunctionScale, streng monoton (auch weit außerhalb der Daten linear)."""
    span = max(hi - lo, 1e-9)
    gap, far = (0.004 * span if gap is None else gap), 1e3 * span
    xs, us, shift = [lo - far], [lo - far], 0.0
    for c in merge_ranges(cuts):
        a, b = max(c["lo"], lo), min(c["hi"], hi)
        if b <= a:
            continue
        xs += [a, b]
        us += [a - shift, a - shift + gap]
        shift += (b - a) - gap
    xs.append(hi + far)
    us.append(hi + far - shift)
    xs, us = np.array(xs), np.array(us)
    return (lambda v: np.interp(v, xs, us)), (lambda u: np.interp(u, us, xs))


class CutLocator(MaxNLocator):
    """Teilstriche wie in der Vorlage (Dichte über nbins), aber keine in einem Schnitt oder direkt an seinen Rändern
    (Beschriftungen stießen dort zusammen). minor: Zwischenstriche auf halber Teilung. char_px: Breite einer Ziffer –
    passen die Zahlen nicht zwischen ihre Striche (z. B. „7.525“ bei feiner Teilung), wird die Teilung gröber; Haupt- und
    Zwischenstriche rechnen gleich und bleiben deckungsgleich. sep_px: Mindestabstand zweier Zahlen über einen Bruch."""

    def __init__(self, cuts, near_px, nbins, minor=False, sep_px=0.0, char_px=0.0):
        super().__init__(nbins=max(2, math.ceil(nbins)), steps=[1, 2, 2.5, 5, 10])
        self.cuts, self.near, self.minor, self.base_nb = cuts, near_px, minor, max(2.0, nbins)
        self.sep, self.char = sep_px, char_px              # sep: Luft zwischen zwei Zahlen über einen Bruch

    def _w(self, txt):
        """Breite einer Zahl in px (Arial: Ziffer 0.556 em, Punkt 0.278, Minus 0.584; char = Ziffernbreite)."""
        return sum(0.278 if c == "." else 0.584 if c in "-−" else 0.556 for c in txt) * self.char / 0.556

    def _px(self):
        ax = self.axis.axes
        return lambda v: ax.transData.transform((v, 0))[0]

    def _fits(self, t):
        """Zahlen zwischen benachbarten Strichen ohne Bruch dazwischen nicht breiter als ihr Abstand."""
        st = abs(t[1] - t[0])
        dec = next((d for d in range(7) if abs(round(st, d) - st) <= 1e-9 * max(1.0, st)), 6)
        vmin, vmax = sorted(self.axis.get_view_interval())
        vis = [v for v in t if vmin <= v <= vmax and not any(c["lo"] < v < c["hi"] for c in self.cuts)]
        if len(vis) < 2:
            return True
        need = max(self._w(f"{v:.{dec}f}") for v in vis) + 0.5 * self.char   # halbe Ziffer Luft
        px = self._px()
        return all(abs(px(b) - px(a)) >= need for a, b in zip(vis, vis[1:])
                   if not any(min(a, b) < c["lo"] < max(a, b) for c in self.cuts))

    def __call__(self):
        nb = self.base_nb
        if self.cuts:                                      # Dichte nach der sichtbaren Breite, nicht über die Lücken
            vmin, vmax = sorted(self.axis.get_view_interval())
            cut = sum(max(0.0, min(c["hi"], vmax) - max(c["lo"], vmin)) for c in self.cuts)
            nb = self.base_nb * (vmax - vmin) / max(vmax - vmin - cut, 1e-9)
        for _ in range(12):
            self.set_params(nbins=max(2, math.ceil(nb)))
            t = list(super().__call__())
            if not self.char or len(t) < 2 or nb <= 2 or self._fits(t):
                break
            nb /= 1.25
        if self.minor and len(t) > 1:
            st = t[1] - t[0]
            t = [v + st / 2 for v in [t[0] - st] + t]
        if not self.cuts:
            return t
        px = self._px()
        gaps = [px((c["lo"] + c["hi"]) / 2) for c in self.cuts]
        t = [v for v in t if not any(c["lo"] < v < c["hi"] for c in self.cuts)
             and not any(abs(px(v) - g) < self.near for g in gaps)]
        if self.sep and len(t) > 1:                        # Zahlen links und rechts eines Bruchs liefen ineinander
            bb = self.axis.axes.bbox                       # („7.487.40“): die am Bruch auf der schmaleren Seite fällt weg
            st = abs(t[1] - t[0])
            dec = next((d for d in range(7) if abs(round(st, d) - st) <= 1e-9 * max(1.0, st)), 6)
            wid = lambda v: self._w(f"{v:.{dec}f}")              # noqa: E731
            edges = [bb.x0] + sorted(gaps) + [bb.x1]
            for k, g in enumerate(edges[1:-1], 1):
                left = [v for v in t if edges[k - 1] <= px(v) < g]
                right = [v for v in t if g < px(v) <= edges[k + 1]]
                if left and right:
                    a, b = max(left, key=px), min(right, key=px)
                    if px(b) - px(a) < (wid(a) + wid(b)) / 2 + self.sep:
                        t.remove(a if g - edges[k - 1] < edges[k + 1] - g else b)
        return t


def slashes(x, y, d):
    """Bruchzeichen: zwei Schrägstriche je d × d nebeneinander, mittig auf (x, y) -> [([x0, x1], [y0, y1])]."""
    return [([x0, x0 + d], [y - d / 2, y + d / 2]) for x0 in (x - d, x)]


# -- Abbildungen der Vergleiche ---------------------------------------------------------------------------------------------
def shown(cuts, xlim):
    """Gezeigte Teile des Bereichs xlim -> [(lo, hi)]."""
    lo, hi = sorted(map(float, xlim))
    out = []
    for c in merge_ranges(cuts):
        if c["lo"] > lo:
            out.append((lo, min(c["lo"], hi)))
        lo = max(lo, c["hi"])
    return out + ([(lo, hi)] if lo < hi else [])


def scale(cuts, xlim):
    """Skala mit Lücken fester Breite (`GAP`) -> (vor, zurück)."""
    lo, hi = sorted(map(float, xlim))
    parts = shown(cuts, xlim)
    n = len(parts) - 1
    return cut_functions(cuts, lo, hi, sum(b - a for a, b in parts) * GAP / (1 - n * GAP))


def inside(x, cuts):
    """Liegt x in keinem Schnitt?"""
    x = np.asarray(x, float)
    ok = np.ones(x.shape, bool)
    for c in cuts:
        ok &= (x <= c["lo"]) | (x >= c["hi"])
    return ok


def straight(x, cuts, xlim):
    """x-Werte, die linear zwischen den Enden der Achse genau dort liegen, wo die Achse sie zeigt (für die Platzsuche);
    Ausgeblendetes NaN."""
    x, fwd = np.asarray(x, float), scale(cuts, xlim)[0]
    a, b = (float(fwd(v)) for v in xlim)
    return np.where(inside(x, cuts), xlim[0] + (fwd(x) - a) / (b - a) * (xlim[1] - xlim[0]), np.nan)


def clip(x, y, cuts, xlim, ylim):
    """Linienzug je Teil beschneiden, dazwischen NaN: keine Linie läuft über eine Lücke."""
    from elucida.core.uvvis import clip_polyline
    out_x, out_y = [], []
    for part in shown(cuts, xlim):
        cx, cy = clip_polyline(x, y, part, ylim)
        out_x += [cx, [np.nan]]
        out_y += [cy, [np.nan]]
    return np.concatenate(out_x), np.concatenate(out_y)


class FigureLocator(CutLocator):
    """Teilstriche einer Abbildung, deren Größe und Auflösung sich noch ändern: Maße erst beim Zeichnen. Ein Teil ohne Zahl
    bekommt die rundeste, die hineinpasst, sonst wäre er nicht zu lesen."""

    def __init__(self, cuts, minor=False):
        super().__init__(cuts, 0.0, 9)
        self.fine = minor

    def __call__(self):
        ax = self.axis.axes
        pt = ax.figure.dpi / 72
        font = self.axis.get_major_ticks(1)[0].label1.get_fontsize()
        self.char, self.near = 0.556 * font * pt, 2.0 * pt
        self.sep = 0.5 * self.char
        self.base_nb = min(9.0, max(2.0, ax.bbox.width / pt / (2.7 * font)))
        t = sorted(super().__call__())
        vmin, vmax = sorted(self.axis.get_view_interval())
        if not self.fine:
            return self._every_part([v for v in t if vmin - 1e-9 <= v <= vmax + 1e-9], shown(self.cuts, (vmin, vmax)))
        if len(t) < 2:
            return []
        st = min(b - a for a, b in zip(t, t[1:]))
        st /= 5 if any(abs(m - round(m)) < 1e-6 for m in (math.log10(st), math.log10(st / 5), math.log10(st / 2.5))) else 4
        px, at = self._px(), np.arange(math.ceil(vmin / st - 1e-9), math.floor(vmax / st + 1e-9) + 1) * st
        gaps = [px((c["lo"] + c["hi"]) / 2) for c in self.cuts]
        return [v for v in at if inside(v, self.cuts) and all(abs(px(v) - g) >= self.near for g in gaps)]

    def _every_part(self, t, parts):
        px = self._px()
        for lo, hi in parts:
            if any(lo <= v <= hi for v in t):
                continue
            for st in (s * 10.0 ** e for e in range(3, -4, -1) for s in (5, 2, 1)):
                at = [v for v in np.arange(math.ceil(lo / st), math.floor(hi / st) + 1) * st
                      if min(abs(px(v) - px(lo)), abs(px(v) - px(hi))) >= self.near]
                if at:
                    new = sorted(t + [float(min(at, key=lambda v: abs(v - (lo + hi) / 2)))])
                    dec = next((d for d in range(7) if all(abs(round(v, d) - v) < 1e-9 for v in new)), 6)
                    w = [self._w(f"{v:.{dec}f}") for v in new]
                    if all(abs(px(b) - px(a)) >= (wa + wb) / 2 + self.sep for a, b, wa, wb in zip(new, new[1:], w, w[1:])):
                        t = new
                    break
        return t


def finish(ax, cuts, xlim, width, size=4.0):
    """Teilstriche, Achsenlinien mit Lücke und Bruchzeichen (Strichbreite `width`, Größe `size` in pt) auf den gezeigten
    waagerechten Rahmenlinien. Die Lücke gehört zur Rahmenlinie selbst: Farbe und Breite stellt weiter, wer den Rahmen stellt."""
    from matplotlib.patches import PathPatch
    from matplotlib.path import Path
    from matplotlib.transforms import Affine2D, ScaledTranslation
    ax.xaxis.set_major_locator(FigureLocator(cuts))
    ax.xaxis.set_minor_locator(FigureLocator(cuts, minor=True))
    parts, fwd = shown(cuts, xlim), scale(cuts, xlim)[0]
    a, b = (float(fwd(v)) for v in xlim)
    fig = ax.figure
    for side, y in (("bottom", 0.0), ("top", 1.0)):
        sp = ax.spines[side]
        if not sp.get_visible():
            continue
        sp._path = Path([(v, y) for p in parts for v in p], [Path.MOVETO, Path.LINETO] * len(parts))
        sp._adjust_location = lambda: None                   # sonst zieht matplotlib die Linie wieder durch
        for p, q in zip(parts, parts[1:]):
            at = ((float(fwd(p[1])) + float(fwd(q[0]))) / 2 - a) / (b - a)
            pts = [v for xs, ys in slashes(0.0, 0.0, size / 72) for v in zip(xs, ys)]
            ax.add_artist(PathPatch(Path(pts, [Path.MOVETO, Path.LINETO] * 2), fill=False, lw=width, edgecolor=sp.get_edgecolor(),
                                    transform=Affine2D() + fig.dpi_scale_trans + ScaledTranslation(at, y, ax.transAxes),
                                    clip_on=False, zorder=7))
