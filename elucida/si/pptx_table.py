"""elucida/si/pptx_table.py - echte, in PowerPoint bearbeitbare Tabellen (a:tbl) für `si/pptx.py`: Dreilinien-Tabelle wie in
der SI, Überschrift darüber, Zellen als Läufe (fett, kursiv, hoch, tief). Was nicht auf eine Folie passt, verteilt sich:
erst kleinere Schrift, dann umbrochene Zellen, dann mehrere Folien (Zeilen mit wiederholtem Kopf, Spalten mit wiederholter erster
Spalte). Ohne Tabellenformat aus tableStyles.xml: die Linien stehen an den Zellen."""
from __future__ import annotations

import html as _html
import re

from elucida.si.lines import html_runs

EMU_PT = 12700
SIZES = (14, 13, 12, 11, 10, 9)              # pt; kleiner ist auf einer Folie nicht mehr zu lesen
MIN_SPLIT_PT = 11                            # mehrere Folien, bevor die Schrift kleiner als das wird
PAD_X, PAD_Y = 6.0, 2.5                      # pt Rand in der Zelle (links = rechts, oben = unten)
LINE = 1.2                                   # Zeilenhöhe in em
MAX_CHARS = 60                               # längste Zeile einer Zelle, danach Umbruch
_W = {**dict.fromkeys("iljI.,:;'|!/()[] \u00a0\u2009·", 0.31), **dict.fromkeys("frt-°", 0.36),
      **dict.fromkeys("mMW%@", 0.89), **dict.fromkeys("ABCDEFGHJKLNOPQRSTUVXYZ=+<>−×±ΔΦ", 0.70)}   # Arial, em
_XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
_TABLE_URI = "http://schemas.openxmlformats.org/drawingml/2006/table"


def _lines(cell):
    """Zelle (HTML) -> [[(Text, Stile)] je Zeile]."""
    out = [[]]
    for t, st in html_runs(cell):
        if "br" in st:
            out.append([])
            continue
        for k, part in enumerate(t.split("\n")):
            if k:
                out.append([])
            if part:
                out[-1].append((part, st))
    return out


def _em(text, st=(), bold=False):
    """Breite in em (Arial, geschätzt): hoch/tief 2/3, fett 8 % breiter."""
    w = sum(_W.get(c, 0.56) for c in text)
    return w * (0.67 if "sub" in st or "sup" in st else 1.0) * (1.08 if bold or "b" in st else 1.0)


def _measure(cell, bold=False):
    """(längste Zeile, längstes Wort) in em."""
    longest = word = 0.0
    for line in _lines(cell):
        cur = tot = 0.0                                  # ein Wort kann über mehrere Läufe gehen (E + _pa)
        for t, st in line:
            for part in re.split(r"( )", t):
                w = _em(part, st, bold)
                tot += w
                cur = 0.0 if part == " " else cur + w
                word = max(word, cur)
        longest = max(longest, tot)
    return longest, word


def _wrapped(cell, width_em, bold=False):
    """Zeilen, die die Zelle bei dieser Breite braucht (Umbruch an Leerzeichen, zu lange Wörter im Wort)."""
    n = 0
    for line in _lines(cell):
        x, k, text = 0.0, 1, [(p, st) for t, st in line for p in re.split(r"( )", t) if p]
        for p, st in text:
            w = _em(p, st, bold)
            if x + w > width_em and x > 0 and p != " ":
                k, x = k + 1, 0.0
            if w > width_em:
                k, w = k + int(w / width_em), w % width_em
            x += w
        n += k
    return max(1, n)


def widths(header, rows, size, avail):
    """Spaltenbreiten in pt für die Schrift `size` oder None, wenn nicht einmal die längsten Wörter passen."""
    n = len(header)
    nat, low = [], []
    for j in range(n):
        ms = [_measure(header[j], True)] + [_measure(r[j]) for r in rows if j < len(r)]
        nat.append(min(max(m[0] for m in ms), MAX_CHARS * 0.56) * size + 2 * PAD_X + 2)
        low.append(min(max(m[1] for m in ms), 30 * 0.56) * size + 2 * PAD_X + 2)
    if sum(nat) <= avail:                                # Luft gleichmäßig, aber nie auseinandergezogen
        extra = min(avail - sum(nat), 0.35 * sum(nat)) / n
        return [w + extra for w in nat]
    low = [min(a, b) for a, b in zip(low, nat)]
    if sum(low) > avail:
        return None
    k = (avail - sum(low)) / max(1e-9, sum(nat) - sum(low))
    return [a + (b - a) * k for a, b in zip(low, nat)]


def _heights(header, rows, ws, size):
    h = lambda r, bold=False: max(_wrapped(c, (ws[j] - 2 * PAD_X) / size, bold) for j, c in enumerate(r)) * size * LINE \
        + 2 * PAD_Y                                       # noqa: E731
    return h(header, True), [h(r) for r in rows]


def _row_pages(hh, hs, avail):
    """Zeilen auf Folien verteilen: [(von, bis)]; letzte Folie nie mit einer einzelnen Zeile."""
    out, a, y = [], 0, hh
    for i, h in enumerate(hs):
        if y + h > avail and i > a:
            out.append([a, i])
            a, y = i, hh
        y += h
    out.append([a, len(hs)])
    if len(out) > 1 and out[-1][1] - out[-1][0] == 1 and out[-2][1] - out[-2][0] > 2:
        out[-2][1] -= 1
        out[-1][0] -= 1
    return [tuple(p) for p in out]


def _col_groups(header, rows, size, avail):
    """Spalten auf Folien verteilen, die erste (Name) steht auf jeder."""
    groups, cur = [], [0]
    for j in range(1, len(header)):
        idx = cur + [j]
        if len(cur) > 1 and widths([header[k] for k in idx], [[r[k] for k in idx] for r in rows], size, avail) is None:
            groups.append(cur)
            cur = [0, j]
        else:
            cur = idx
    groups.append(cur)
    n = len(groups)                                      # gleich volle Folien statt einer fast leeren letzten
    k = -(-(len(header) - 1) // n)
    even = [[0] + list(range(1 + i * k, min(1 + (i + 1) * k, len(header)))) for i in range(n)]
    ok = all(widths([header[j] for j in g], [[r[j] for j in g] for r in rows], size, avail) for g in even)
    return even if ok else groups


def pages(header, rows, width_pt, height_pt):
    """Tabelle auf Folien verteilt -> [dict(header, rows, widths [pt], heights [pt], size)]. Leere Spalten bleiben (der
    Aufrufer entscheidet, was in die Tabelle gehört)."""
    n = max([len(header)] + [len(r) for r in rows])
    header = [str(h) for h in header] + [""] * (n - len(header))
    rows = [[str(c) for c in r] + [""] * (n - len(r)) for r in rows]
    fits = []
    for size in SIZES:
        ws = widths(header, rows, size, width_pt)
        if ws is None:
            continue
        hh, hs = _heights(header, rows, ws, size)
        fits.append((size, ws, hh, hs, _row_pages(hh, hs, height_pt)))
        if len(fits[-1][4]) == 1:
            break
    if fits:                                             # so wenige Folien wie möglich, aber dafür nie unter MIN_SPLIT_PT
        big = [f for f in fits if f[0] >= MIN_SPLIT_PT] or fits[:1]
        size, ws, hh, hs, pg = min(big, key=lambda f: (len(f[4]), -f[0]))
        return [dict(header=header, rows=rows[a:b], widths=ws, heights=[hh] + hs[a:b], size=size) for a, b in pg]
    out = []                                             # zu viele Spalten auch bei der kleinsten Schrift
    groups = _col_groups(header, rows, MIN_SPLIT_PT, width_pt)
    if len(groups) == 1:                                 # ein einziges überlanges Wort: Spalte schneidet es um
        ws = [width_pt / n] * n
        hh, hs = _heights(header, rows, ws, SIZES[-1])
        return [dict(header=header, rows=rows[a:b], widths=ws, heights=[hh] + hs[a:b], size=SIZES[-1])
                for a, b in _row_pages(hh, hs, height_pt)]
    for g in groups:
        out += pages([header[k] for k in g], [[r[k] for k in g] for r in rows], width_pt, height_pt)
    return out


def runs_xml(cell, size, bold=False):
    """Inhalt einer Zelle bzw. eines Absatzes als Läufe."""
    out = []
    for k, line in enumerate(_lines(cell)):
        if k:
            out.append(f'<a:br><a:rPr lang="en-US" sz="{size * 100}"/></a:br>')
        for t, st in line:
            a = f' sz="{size * 100}"' + (' b="1"' if bold or "b" in st else "") + (' i="1"' if "i" in st else "")
            a += ' baseline="-25000"' if "sub" in st else ' baseline="30000"' if "sup" in st else ""
            out.append(f'<a:r><a:rPr lang="en-US"{a} dirty="0"><a:latin typeface="Arial"/><a:cs typeface="Arial"/></a:rPr>'
                       f'<a:t>{_html.escape(t, quote=False)}</a:t></a:r>')
    return "".join(out)


def _edge(tag, w):
    return (f'<a:{tag} w="{w}" cap="flat" cmpd="sng" algn="ctr"><a:solidFill><a:schemeClr val="tx1"/></a:solidFill>'
            f'<a:prstDash val="solid"/></a:{tag}>') if w else f'<a:{tag} w="0"><a:noFill/></a:{tag}>'


def _cell_xml(cell, size, bold, left, top, bottom):
    runs = runs_xml(cell, size, bold)
    px, py = int(PAD_X * EMU_PT), int(PAD_Y * EMU_PT)
    return (f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="{"l" if left else "ctr"}"/>{runs}'
            + ("" if runs else f'<a:endParaRPr lang="en-US" sz="{size * 100}"/>') +
            f'</a:p></a:txBody><a:tcPr marL="{px}" marR="{px}" marT="{py}" marB="{py}" anchor="ctr">'
            + _edge("lnL", 0) + _edge("lnR", 0) + _edge("lnT", top) + _edge("lnB", bottom) + '<a:noFill/></a:tcPr></a:tc>')


def table_xml(page, name, x, y):
    """a:tbl einer Folie als graphicFrame an (x, y) in EMU."""
    ws, hs, size = [int(w * EMU_PT) for w in page["widths"]], [int(h * EMU_PT) for h in page["heights"]], page["size"]
    n = len(page["rows"])

    def row(cells, h, bold, top, bottom):
        return f'<a:tr h="{h}">' + "".join(_cell_xml(c, size, bold, j == 0, top, bottom) for j, c in enumerate(cells)) + "</a:tr>"
    body = row(page["header"], hs[0], True, 12700, 9525) + "".join(
        row(r, hs[i + 1], False, 9525 if i == 0 else 0, 12700 if i == n - 1 else 0) for i, r in enumerate(page["rows"]))
    grid = "".join(f'<a:gridCol w="{w}"/>' for w in ws)
    return (f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="2" name="{_html.escape(name)}"/><p:cNvGraphicFramePr>'
            '<a:graphicFrameLocks noGrp="1"/></p:cNvGraphicFramePr><p:nvPr/></p:nvGraphicFramePr>'
            f'<p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{sum(ws)}" cy="{sum(hs)}"/></p:xfrm>'
            f'<a:graphic><a:graphicData uri="{_TABLE_URI}"><a:tbl><a:tblPr firstRow="1"/><a:tblGrid>{grid}</a:tblGrid>{body}'
            '</a:tbl></a:graphicData></a:graphic></p:graphicFrame>')
