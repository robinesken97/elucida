"""elucida/core/nmr_place.py - Lage der Beschriftung in NMR-Abbildungen, ohne Fenster und ohne matplotlib (Einheiten:
Bildpunkte, y nach oben). Regel überall: nichts überlappt; was nicht passt, fällt weg und wird gezählt."""
from __future__ import annotations

import heapq

import numpy as np


def clip_curve(x, y, x0, x1, y0, y1):
    """Kurve auf das Rechteck beschneiden: Schnittpunkte mit y0/y1 eingefügt, außerhalb NaN. Geometrisch, weil MuPDF
    (PNG, PDF, Word-Ersatzbild) Clip-Pfade von SVG ignoriert."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    m = (x >= min(x0, x1)) & (x <= max(x0, x1))
    x, y = x[m], y[m]
    if x.size < 2:
        return x, y
    xs, ys, at = [x], [y], [np.arange(x.size, dtype=float)]
    a, b = y[:-1], y[1:]
    for lim in (y0, y1):
        with np.errstate(invalid="ignore"):
            k = np.flatnonzero((a - lim) * (b - lim) < 0)
        f = (lim - a[k]) / (b[k] - a[k])
        xs.append(x[k] + f * (x[k + 1] - x[k]))
        ys.append(np.full(k.size, float(lim)))
        at.append(k + f)
    order = np.argsort(np.concatenate(at), kind="stable")
    x, y = np.concatenate(xs)[order], np.concatenate(ys)[order]
    tol = 1e-9 * max(abs(y1 - y0), 1e-300)
    with np.errstate(invalid="ignore"):
        return x, np.where((y >= y0 - tol) & (y <= y1 + tol), y, np.nan)


def thin(groups, room, fixed=()):
    """Mehr Labels als Plätze (room): die vollsten Gruppen (Multipletts) verlieren zuerst ihre mittleren Linien, erste und
    letzte bleiben (der Bereich der SI-Zeile); reicht das nicht, behält jede Gruppe eine, zuletzt fallen Gruppen weg.
    fixed: diese Nummern (Lösungsmittel) bleiben. Schnell auch bei Tausenden Peaks (Rauschen als Peakliste).
    -> Gruppen ohne die weggelassenen Nummern."""
    out, fixed = [list(g) for g in groups if len(g)], set(fixed)
    n, held = [len(g) for g in out], [sum(i in fixed for i in g) for g in out]
    over = sum(n) - room
    for keep in (2, 1):
        heap = [(-n[k], k) for k in range(len(out)) if n[k] > max(keep, held[k])]
        heapq.heapify(heap)
        while over > 0 and heap:
            _, k = heapq.heappop(heap)
            n[k] -= 1
            over -= 1
            if n[k] > max(keep, held[k]):
                heapq.heappush(heap, (-n[k], k))
    if over > 0:                                           # gleichmäßig über die Breite ganze Gruppen weglassen
        free = [k for k in range(len(out)) if not held[k]]
        stay = max(len(free) - over, 0)
        left = {free[int((i + 0.5) * len(free) / stay)] for i in range(stay)}
        n = [q if held[k] or k in left else 0 for k, q in enumerate(n)]

    def pick(g, c):
        if c >= len(g):
            return g
        own = [i for i in g if i in fixed]
        rest, c = [i for i in g if i not in fixed], c - len(own)
        some = [rest[len(rest) // 2]] if c == 1 else rest[:(c + 1) // 2] + rest[len(rest) - c // 2:]
        some = set(some if c > 0 else ()) | set(own)
        return [i for i in g if i in some]
    return [q for q in (pick(g, c) for g, c in zip(out, n)) if q]


def _hits(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def free_spot(env, boxes, w, h, side, below, top, own, start=0.0):
    """Freie Stelle für einen Ausschnitt (w × h). env: Höhe des Belegten je Bildpunktspalte ab der Achse, boxes:
    belegte Kästen (Struktur, andere Ausschnitte; samt Rand), side/below: was seitlich und unten über den Kasten
    hinausragt, top: Oberkante der Fläche, own: x-Mitte des vergrößerten Bereichs, start: links davon nur, wenn sonst
    nichts frei ist. -> (x, y) der unteren linken Ecke oder None."""
    env = np.asarray(env, float)
    best = None
    for x in np.append(np.arange(0.01 * env.size, env.size - w, 0.01 * env.size), max(env.size - 1 - w, 0.0)):
        a, b = x - side, x + w + side
        floor = float(env[max(int(a), 0):int(np.ceil(b)) + 1].max()) + below
        if floor + h > top + 1e-6:
            continue
        near = [q for q in boxes if a < q[2] and q[0] < b]
        want = min(max(floor - below + 0.57 * (top - floor + below) - h / 2, floor), top - h)
        ys = [want, floor, top - h] + [q[3] + below for q in near] + [q[1] - h for q in near]
        ys = [y for y in ys if floor - 1e-6 <= y <= top - h + 1e-6
              and not any(_hits((a, y - below, b, y + h), q) for q in near)]
        if not ys:
            continue
        y = min(ys, key=lambda v: abs(v - want))
        score = (x < start, round(abs(x + w / 2 - own) / env.size, 2), abs(y - want))
        if best is None or score < best[0]:
            best = (score, x, y)
    return None if best is None else best[1:]


def cross_labels(points, sizes, busy, area, gap, far=6):
    """Beschriftung von Kreuzsignalen: je Punkt der nächste freie Kasten ringsum (links oben zuerst wie MNova), nie auf
    einem anderen Label, einem Signal (busy) oder außerhalb der Fläche; auch der Zeiger kreuzt kein Label. Dichte
    Punkte zuerst. -> [(x, y) der unteren linken Ecke oder None]."""
    n, busy = len(points), np.asarray(busy, float).reshape(-1, 4)
    out, placed, lines = [None] * n, [], []
    crowd = [sum(abs(p[0] - q[0]) < 2 * s[0] and abs(p[1] - q[1]) < 4 * s[1] for q in points) for p, s in zip(points, sizes)]
    order = sorted(range(n), key=lambda i: (-crowd[i], points[i]))
    grow = lambda b, d: (b[0] - d, b[1] - d, b[2] + d, b[3] + d)                         # noqa: E731
    for i in order:
        (px, py), (w, h) = points[i], sizes[i]
        best = None
        for ring in range(1, far + 1):
            d = gap * ring
            for rank, (sx, sy) in enumerate(((-1, 1), (1, 1), (-1, -1), (1, -1), (-1, 0), (1, 0), (0, 1), (0, -1))):
                x = min(max(px - w / 2, area[0]), area[2] - w) if sx == 0 else px - d - w if sx < 0 else px + d
                y = py - h / 2 if sy == 0 else py + d if sy > 0 else py - d - h
                box = (x, y, x + w, y + h)
                tip = anchor(box, (px, py))
                if box[0] < area[0] or box[1] < area[1] or box[2] > area[2] or box[3] > area[3]:
                    continue
                if any(_hits(grow(box, 1.0), q) for q in placed) or bool(
                        np.any((busy[:, 0] < box[2]) & (busy[:, 2] > box[0]) & (busy[:, 1] < box[3]) & (busy[:, 3] > box[1]))):
                    continue
                if any(_cuts(tip, (px, py), q) for q in placed) or any(_cuts(*ln, box) for ln in lines):
                    continue
                if best is None or (ring, rank) < best[0]:
                    best = ((ring, rank), box, tip)
            if best:
                break
        if best:
            out[i] = best[1][:2]
            placed.append(best[1])
            lines.append((best[2], (px, py)))
    return out


def anchor(box, p):
    """Ansatz des Zeigers am Label: der Punkt des Kastens, der dem Signal am nächsten liegt."""
    return min(max(p[0], box[0]), box[2]), min(max(p[1], box[1]), box[3])


def _cuts(a, b, box):
    """Strecke a–b trifft den Kasten (an 12 Stellen geprüft, für Beschriftung genau genug)."""
    return any(box[0] < a[0] + (b[0] - a[0]) * t < box[2] and box[1] < a[1] + (b[1] - a[1]) * t < box[3]
               for t in np.linspace(0.04, 0.96, 12))


def cross_peaks(d, x, y, level, homo=False, near=(0.06, 0.06), floor=0.04):
    """Vorschlag für Kreuzsignale: örtliche Maxima des Betrags ab level, dichter als near (ppm in x, y) nur das höchste
    (Feinstruktur eines Signals), ohne Werte unter floor × höchstem Signal derselben Spalte oder Zeile (Streifen),
    homonuklear ohne die Diagonale, ohne Abschneide-Wellen (gleich hohe Paare links und rechts eines mehr als viermal
    höheren Signals derselben Zeile oder Spalte). -> [(x, y)] in ppm, stärkste zuerst. Bestätigen und Ausdünnen macht der Nutzer."""
    d = np.asarray(d, float)
    a = np.abs(d)
    if a.shape[0] < 3 or a.shape[1] < 3:
        return []
    c = a[1:-1, 1:-1]
    top = np.ones(c.shape, bool)
    for i in (-1, 0, 1):
        for j in (-1, 0, 1):
            if i or j:
                top &= c >= a[1 + i:a.shape[0] - 1 + i, 1 + j:a.shape[1] - 1 + j]
    r, k = np.nonzero(top & (c >= level))
    r, k = r + 1, k + 1
    out, high = [], []                                     # high: alle Maxima bisher (auch die Diagonale)

    def ripple(i, j):
        for u, v in high:
            if a[u, v] < 4 * a[i, j] or not (abs(u - i) <= 1 or abs(v - j) <= 1):
                continue
            m, n = 2 * u - i, 2 * v - j
            if 1 <= m < a.shape[0] - 1 and 1 <= n < a.shape[1] - 1:
                near_ = d[m - 1:m + 2, n - 1:n + 2] * np.sign(d[i, j])
                if 0.7 * a[i, j] < near_.max() < 1.4 * a[i, j]:
                    return True
        return False
    for q in np.argsort(-a[r, k]):
        i, j = r[q], k[q]
        p = (float(x[j]), float(y[i]))
        if ripple(i, j):
            continue
        if len(high) < 200:
            high.append((i, j))
        if homo and abs(p[0] - p[1]) < 3 * near[0]:
            continue
        cols, rows = np.abs(np.asarray(x) - p[0]) < near[0], np.abs(np.asarray(y) - p[1]) < near[1]
        if a[i, j] < floor * max(a[:, cols].max(), a[rows].max()):
            continue
        if any(abs(p[0] - o[0]) < 2 * near[0] and abs(p[1] - o[1]) < 2 * near[1] for o in out):
            continue
        out.append(p)
    return out
