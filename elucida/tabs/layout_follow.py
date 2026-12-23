"""Neue Bildgröße: die Lage verschobener Elemente (Legende, Labels, Struktur, Inset …) mitnehmen.

Gespeichert ist die Lage je Größe (`layout[size_key]`). Gibt es für die neue Größe noch keine, gilt die der zuletzt gezeigten
weiter (Lagen sind Achsenbruchteile). Die Schrift schrumpft nicht immer im selben Maß wie das Bild: was dadurch neu
überlappt, rückt an die nächste freie Stelle. Nur bei einem Wechsel in der laufenden Sitzung, nie beim Öffnen."""
import copy

import numpy as np

from elucida.core import uvvis as core

TOL_PX = 2                                                # wie `Figure.check_overlaps`


def boxes(F, rend):
    """{Schlüssel: Rechteck in Pixeln} aller Elemente, die sich verschieben lassen."""
    out = {}
    for k, a in F.axes_items.items():
        fr = getattr(a, "_frame", None)
        out[k] = fr.get_window_extent(rend) if fr is not None else a.get_tightbbox(rend)
    out.update({k: a.get_window_extent(rend) for k, a in F.ann_items.items() if a.get_visible()})
    if F.legend is not None:
        out["legend"] = F.legend.get_window_extent(rend)
    return out


def _fixed(F, rend):
    """{Name: Rechteck}: was sich nicht verschieben lässt (Zahlen und Titel der Achsen, Kurvennamen, einzelne Punkte)."""
    from matplotlib.transforms import Bbox
    axes = [("~x", F.ax.xaxis), ("~y", F.ax.yaxis)] + ([("~y2", F.ax2.yaxis)] if getattr(F, "ax2", None) is not None else [])
    out = {n: a.get_tightbbox(rend) for n, a in axes}
    out.update({f"~b{i}": Bbox.from_bounds(x, y, w, h).transformed(F.ax.transAxes) for i, (x, y, w, h) in enumerate(F._extra_blocks(rend))})
    return {n: b for n, b in out.items() if b is not None}


def _lines(F, n, pad):
    """Raster der Kurvenlinien; reine Punktbilder (H-Zelle) haben keine, dort zählen die Punkte (`_extra_blocks`)."""
    return np.zeros((n, n), bool) if F.cfg.get("scatter") else F._line_mask(n, pad=pad)


def _meet(a, b):
    return min(a.x1, b.x1) - max(a.x0, b.x0) > TOL_PX and min(a.y1, b.y1) - max(a.y0, b.y0) > TOL_PX


def hits(F):
    """Menge der Überlappungen: Element mit Element, mit Achsenzahlen, mit einer Kurve oder über den Bildrand hinaus."""
    if F is None or not hasattr(F, "_line_mask"):
        return set()
    with core.layout_dpi(F.fig):
        rend = F._renderer()
        el, out = boxes(F, rend), set()
        keys, fixed, page = list(el), _fixed(F, rend), F.fig.bbox
        lines = _lines(F, 240, 0)
        for i, k in enumerate(keys):
            b = el[k]
            out |= {frozenset((k, o)) for o in keys[i + 1:] if _meet(b, el[o])}
            out |= {frozenset((k, o)) for o, r in fixed.items() if _meet(b, r)}
            if min(b.x0, b.y0, page.x1 - b.x1, page.y1 - b.y1) < -TOL_PX:
                out.add(frozenset((k, "~page")))
            x, y, w, h = F._measure_af(b)
            i0, i1, j0, j1 = (int(np.clip(v * 240, 0, 240)) for v in (x, x + w, y, y + h))
            if lines[j0:j1, i0:i1].any():
                out.add(frozenset((k, "~curve")))
        return out


def _nearest(F, rend, key, others, over_curves):
    """Verschiebung (dx, dy) in Achsenbruchteilen zur nächsten freien Stelle oder None."""
    x, y, w, h = F._measure_af(boxes(F, rend)[key])
    fs = core.FreeSpace()
    for bx, by, bw, bh in (F._measure_af(b) for b in others):
        if bx + bw > 0 and by + bh > 0:                   # Achsenzahlen liegen außerhalb: `block_rect` sperrte sonst alles
            fs.block_rect(bx, by, bw, bh)
    hit = fs.find(w, h, lambda X, Y, _w, _h: np.hypot(X - x, Y - y), over_curves=over_curves, curves=_lines(F, fs.n, 2))
    return None if hit is None else (hit[0] - x, hit[1] - y)


def repair(F, lay, before):
    """Übernommene Lagen, die jetzt neu überlappen: {Schlüssel: neue Lage oder None (= automatisch)}."""
    new = hits(F) - before
    bad = [k for k in lay if any(k in h for h in new)]
    out = {}
    with core.layout_dpi(F.fig):
        rend = F._renderer()
        el = boxes(F, rend)
        free = {k: b for k, b in el.items() if k not in bad}
        for k in [k for k in bad if k in el]:
            pos = F.current_layout().get(k) or lay[k]
            if k == "legend" and lay[k][0] >= 1:          # neben der Achse: dort bleiben, Abstand wie automatisch
                ab = F.ax.get_window_extent(rend)
                over = max(a.get_tightbbox(rend, bbox_extra_artists=[]).x1 for a in (F.ax, F.ax2) if a is not None) - ab.x1
                x = 1 + (over + 0.08 * F.fig.dpi) / ab.width
                out[k] = None if abs(x - lay[k][0]) < 1e-3 else [round(float(x), 4), lay[k][1]]
                continue
            d = _nearest(F, rend, k, [*free.values(), *_fixed(F, rend).values()], frozenset((k, "~curve")) in before)
            out[k] = None if d is None else [round(float(pos[0] + d[0]), 4), round(float(pos[1] + d[1]), 4), *lay[k][2:]]
            if d is not None:                             # der neue Platz ist für die nächsten belegt
                b, a = el[k], F.ax.bbox
                free[k] = b.translated(d[0] * a.width, d[1] * a.height)
    return out


class LayoutFollow:
    """Gedächtnis eines Bildes: zuletzt gezeigte Größe und woher deren Lage stammt."""

    def __init__(self):
        self.last, self.src, self.cleared = None, {}, set()

    def start(self, layouts, key, F, also=(), scale=None):
        """Vor dem Zeichnen (F zeigt noch die alte Größe). layouts: {Größe: {Schlüssel: Lage}}; also: weitere Ablagen je
        Größe, die mitgehen; scale(alt, neu): Faktor, wo Lagen Punkte statt Bruchteile sind. -> frühere Überlappungen,
        wenn eine Lage übernommen wurde, sonst None."""
        last, self.last = self.last, key
        if last is None or last == key:
            return None
        origin, lay = last, layouts.get(last)
        if last in self.src and lay == self.src[last][1]:     # selbst nur übernommen, dort nichts verschoben: nicht aufheben
            origin = self.src.pop(last)[0]
            layouts.pop(last)
            for d in also:
                d.pop(last, None)
            lay = layouts.get(origin) or lay
        if not lay or layouts.get(key) or key in self.cleared:
            return None
        lay = copy.deepcopy(lay)
        if scale is not None:
            f = scale(origin, key)
            lay = {k: [round(v * f, 1) for v in p] for k, p in lay.items()}
        before = hits(F)
        layouts[key] = lay
        for d in also:
            if d.get(origin):
                d[key] = copy.deepcopy(d[origin])
        self.src[key] = (origin, copy.deepcopy(lay))
        return before

    def settle(self, layouts, key, F, before, build, put=None):
        """Nach dem Zeichnen: neue Überlappungen lösen, höchstens drei weitere Durchgänge. -> gezeigte Abbildung"""
        for n in range(3):
            if F is None or not layouts.get(key):
                break
            moves = repair(F, layouts[key], before)
            if not moves:
                break
            for k, pos in moves.items():
                if pos is None or n == 2:                     # kein freier Platz: wieder automatisch
                    layouts[key].pop(k, None)
                elif put is None:
                    layouts[key][k] = pos
                else:
                    put(k, pos)
            F = build()
        if key in self.src:
            self.src[key] = (self.src[key][0], copy.deepcopy(layouts.get(key)))
        return F


def _text_scale(key):
    """Verkleinerung der Schrift bei dieser Größe (`core.apply_export_size`)."""
    if key == "std":
        return 1.0
    w, h = (float(v) / 2.54 for v in key.split("x"))
    return min(w / 8.0, h / 6.0)


def follow_entries(tab):
    """X-Ray und DFT: je Eintrag eigene Lagen, als Versatz in Punkten zum Atom; er wächst und schrumpft mit der Schrift."""
    if tab.stale:
        return
    memo = tab.__dict__.setdefault("_follow_entries", {})
    for e in tab.st.get("entries") or []:
        memo.setdefault(e.get("uid") or e.get("file"), LayoutFollow()).start(
            e.setdefault("layout", {}), tab.size_key(), None, scale=lambda a, b: _text_scale(b) / _text_scale(a))
