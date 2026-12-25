"""Satz der Word-SI: Kapitelüberschriften, Inhaltsverzeichnis und die Verteilung auf Seiten.

Die Erzeuger (Tabs, `si/document.py`) liefern Blöcke für `lines.write_docx`; hier entsteht daraus die Datei: `single` gliedert die
SI einer Verbindung in dieselben Kapitel wie die SI des Projekts, `layout` rechnet die Höhe aller Blöcke mit, füllt jede Seite mit
so vielen Abbildungen, wie lesbar daraufpassen, und merkt sich die Seiten für das Verzeichnis. Höhen sind geschätzt (eher zu groß):
wo eine Seite beginnt, steht deshalb ein fester Umbruch. Ohne Qt; Eingaben bleiben unverändert."""
from __future__ import annotations

import math
import re

from elucida.si import lines as SI

BODY = 24.6                                               # Höhe des Satzspiegels in cm (25.2) mit etwas Reserve
WIDTH = SI.TEXT_W / 567
# Kapitel eines Tabs; „fit“ gibt es nur in der SI einer Verbindung
PART_OF = {"syn": "char", "compound": "char", "char": "char", "nmr": "nmr", "irms": "irms", "hrms": "irms", "hplc": "hplc",
           "eps": "uvvis", "overlay": "uvvis", "uvkin": "uvvis", "fluo": "uvvis", "fluorescence": "uvvis", "epr": "epr",
           "cv": "cv", "sec": "sec", "hcell": "hcell", "methods": "fit", "xray": "xray", "dft": "dft"}
ORDER = ("char", "nmr", "irms", "hplc", "uvvis", "epr", "cv", "sec", "hcell", "xray", "dft", "fit")
FIT_TITLE = "Data Processing and Fitting"
METHODS_CM = 3.0                                          # kürzere Methodentexte (ein, zwei Sätze) stehen über den Daten
HEADS = ("part", "section", "subsection", "heading", "synthesis")
TABLES = ("params", "crystal", "coords", "energies")
# Unterkapitel in dieser Folge; Kapitel ohne Eintrag behalten die Folge ihrer Blöcke
STRUCTURES, ENERGIES, PROFILES, ORBITALS = "Calculated Structures", "Energies", "Energy Profiles", "Molecular Orbitals"
AROMATICITY, NBO, CHARGES = "Aromaticity", "NBO Analysis", "Population Analysis"
SPECTRA, PATHWAYS, FURTHER = "Calculated Spectra", "Reaction Pathways", "Further Figures"
CRYSTAL, POWDER = "Crystal Structure", "Powder X-Ray Diffraction"
TOPICS = {"dft": (STRUCTURES, ENERGIES, PROFILES, ORBITALS, AROMATICITY, NBO, CHARGES, SPECTRA, PATHWAYS, FURTHER),
          "xray": (CRYSTAL, POWDER)}
REST = {"dft": FURTHER, "xray": CRYSTAL}                  # Blöcke ohne eigenes Thema
FIRST = {"nmr": "Individual Spectra"}                     # was vor dem ersten Unterkapitel steht


def title_of(part):
    from elucida.si import publication_si as PSI
    return FIT_TITLE if part == "fit" else next((t for k, t, _ in PSI.SECTIONS if k == part), part)


class Tag(str):
    """Text eines Blocks, der sein Kapitel kennt (`document.Mark` trägt dieselben Angaben). role „methods“: Methodentext, steht
    am Anfang des Kapitels; topic: Unterkapitel. Blöcke ohne Text (Tabellen, Koordinaten) gehören zum Block davor."""
    part = role = topic = ""
    moved = False                                          # der Nutzer hat das Kapitel umgeordnet: seine Folge gilt


def tag(blocks, key="", part="", role="", topic=""):
    """Blöcke mit Kapitel, Aufgabe und Thema versehen (Text bleibt gleich; schon Gesetztes gewinnt)."""
    part, out = part or PART_OF.get(key, ""), []
    for b in blocks:
        if len(b) > 1 and (isinstance(b[1], str) or b[0] == "image"):
            t = Tag(b[1])
            for name, new in (("part", part), ("role", role), ("topic", topic)):
                setattr(t, name, getattr(b[1], name, "") or new)
            b = (b[0], t) + tuple(b[2:])
        out.append(b)
    return out


def _attr(b, name):
    return getattr(b[1], name, None) if len(b) > 1 else None


def _is(b, name, before):
    """Angabe eines Blocks; Blöcke ohne Text übernehmen die des Blocks davor."""
    return (_attr(b, name) or "") if len(b) > 1 and isinstance(b[1], str) else before


# -- Rechnungen: Bild und Angaben nebeneinander ------------------------------------------------------------------------
def _xyz(lines, k_max=3):
    """Koordinaten in Blöcken nebeneinander, die Atome eines Blocks fortlaufend (lassen sich so am Stück kopieren)."""
    rows = [ln.split() for ln in lines]
    if rows and all(len(r) == 4 for r in rows):
        w = max(len(x) for r in rows for x in r[1:])
        lines = [r[0].ljust(3) + "".join(x.rjust(w + 2) for x in r[1:]) for r in rows]
    long_ = max((len(ln) for ln in lines), default=1)
    k = max(1, min(k_max, int(WIDTH / (long_ * 0.138 + 0.3)), -(-len(lines) // 6)))
    out = []
    for i in range(0, len(lines), 60 * k):                 # höchstens eine Seite je Stück
        part = lines[i:i + 60 * k]
        n = -(-len(part) // k)
        cells = [[("mono", part[j * n:(j + 1) * n])] for j in range(k)]
        out += _grid(cells)
    return out


def _grid(cells):
    out = [("grid", len(cells))]
    for j, c in enumerate(cells):
        out += ([("next",)] if j else []) + c
    return out + [("endgrid",)]


def uncolumn(blocks):
    """Zweispaltige Teile (Rechnungen) einspaltig setzen: je Rechnung links die Struktur, rechts ihre Angaben, darunter die
    Koordinaten in Blöcken, die Energien und die Orbitale zu zweit. Word gleicht Spalten sonst über Seiten hinweg aus."""
    out, two, group = [], False, []

    def flush():
        nonlocal group
        g, group = group, []
        if not g:
            return
        while g and g[0][0] in HEADS:
            out.append(g.pop(0))
        if len(g) > 1 and g[0][0] == "image" and g[1][0] == "fields":
            k = next((i for i, b in enumerate(g) if i > 1 and b[0] not in ("text", "coords")), len(g))
            out.extend(_grid([g[:2], g[2:k]]) if k > 2 else g[:2])
            g = g[k:]
        pics = []
        for i, b in enumerate(g):
            if b[0] == "image" and i + 1 < len(g) and g[i + 1][0] == "text":
                pics.append([b, g[i + 1]])
            elif b[0] == "text" and i and g[i - 1][0] == "image":
                continue
            elif b[0] == "mono":
                out.extend(_xyz(b[1]))
            else:
                out.append(b)
        for i in range(0, len(pics), 2):
            out.extend(_grid((pics[i:i + 2] + [[]])[:2]))
    for b in blocks:
        if b[0] == "columns":
            flush()
            two = b[1] > 1
        elif two and b[0] not in ("gap", "pagebreak"):
            if b[0] in HEADS and group and group[-1][0] not in HEADS:
                flush()
            group.append(b)
        elif not two:
            out.append(b)
    flush()
    return out


# -- Kapitel ------------------------------------------------------------------------------------------------------------
def chapter(blocks, part, n):
    """Ein Kapitel ordnen: Methodentexte zuerst, danach auf einer neuen Seite die Daten, nach Themen in Unterkapitel geteilt
    („10.2 Powder X-Ray Diffraction“)."""
    methods, data, role = [], [], ""
    for b in uncolumn(blocks):
        if b[0] in ("gap", "pagebreak"):
            continue
        role = _is(b, "role", role)
        if role != "methods":
            data.append(b)
        elif b[0] not in HEADS and ("char", b[1]) not in methods:      # derselbe Text zweier Messungen steht einmal
            methods.append(("char", b[1]))
    if part in TOPICS:
        by, topic = {}, ""
        for b in data:
            topic = _is(b, "topic", topic)
            by.setdefault(topic or REST[part], []).append(b)
        rank = {k: i for i, k in enumerate(TOPICS[part])}
        if next(iter(by), "") == PATHWAYS:                 # Reaktionspfade zuerst: Einstellung des Projekts
            rank[PATHWAYS] = -1
        keys = list(by) if any(_attr(b, "moved") for b in data) else sorted(by, key=lambda k: rank.get(k, len(rank)))
        data = [b for k in keys for b in ([("subsection", k)] if len(keys) > 1 or k not in (CRYSTAL, FURTHER) else []) +
                [b for b in by[k] if not (b[0] == "heading" and b[1].casefold() == k.casefold())]]
    elif part not in ("char", "dft"):
        data = [("subsection",) + tuple(b[1:]) if b[0] == "heading" else b for b in data]
        if part in FIRST and data and data[0][0] != "subsection" and any(b[0] == "subsection" for b in data):
            data.insert(0, ("subsection", FIRST[part]))
    k = 0
    for i, b in enumerate(data):
        if b[0] == "subsection":
            k += 1
            data[i] = ("subsection", f"{n}.{k} " + re.sub(r"^\d+\.\d+ ", "", b[1]))
    alone = data and part not in ("nmr", "char") and sum(height(b) for b in methods) >= METHODS_CM
    return methods + ([("newpage",)] if alone else []) + data


def single(blocks, toc=True, own_order=False):
    """SI einer Verbindung: Kapitel mit Überschrift, davor das Verzeichnis -> Blöcke. own_order: die Folge hat der Nutzer
    festgelegt, sonst die der Kapitel (Abbildungen einer Methode stehen bei ihren Tabellen). Was der Nutzer in ein anderes
    Kapitel gezogen hat, bleibt dort; jede Überschrift steht einmal. „+irms“: Tabellen einer Rechnung und Methodentexte, die
    zu ihrem Kapitel gehören, wenn es dieses gibt."""
    items, cols, part = [], 1, ""
    for i, b in enumerate(blocks):
        if b[0] == "columns":
            cols = b[1]
            continue
        if b[0] in ("pagebreak", "gap"):
            continue
        if b[0] == "heading" and b[1].casefold() == FIT_TITLE.casefold():
            nxt = blocks[i + 1] if i + 1 < len(blocks) else ("",)
            if _attr(nxt, "role") == "methods":            # die Texte stehen in ihren Kapiteln
                continue
            part = "fit"
        part = _attr(b, "part") or part
        items.append((part, cols, b))
    at = {}
    for p, c, b in items:
        at.setdefault(p.lstrip("+"), []).append((c, b))
    if not own_order:
        rank = {k: ORDER.index(k) if k in ORDER else len(ORDER) - 1.5 if k else -1 for k in at}    # eigene vor „fit“
        at = {k: at[k] for k in sorted(at, key=rank.get)}
    out, n = [("toc",)] if toc else [], 0
    for p, bl in at.items():
        title, cur, seq = title_of(p) if p else "", 1, []
        for c, b in bl:
            if b[0] == "heading" and b[1].casefold() == title.casefold():
                continue
            if c != cur:
                seq.append(("columns", c))
                cur = c
            seq.append(b)
        n += bool(title)
        bl = chapter(seq, p, n)
        if bl:
            out += ([("part", f"{n}. {title}")] if title else []) + bl
    return out


def project(blocks):
    """SI des Projekts: jedes Kapitel wie in der SI einer Verbindung geordnet (`chapter`)."""
    from elucida.si import publication_si as PSI
    keys, out, i = {t: k for k, t, _ in PSI.SECTIONS}, [], 0
    while i < len(blocks):
        out.append(blocks[i])
        i += 1
        if out[-1][0] != "section":
            continue
        j = next((j for j in range(i, len(blocks)) if blocks[j][0] == "section"), len(blocks))
        num, _, title = out[-1][1].partition(". ")
        seq = blocks[i:j]
        while seq and seq[-1][0] == "columns":
            seq = seq[:-1]
        out += chapter(seq, keys.get(title, title), num)
        i = j
    return out


# -- Höhen -------------------------------------------------------------------------------------------------------------
def _lines(text, per_line):
    plain = re.sub(r"<[^>]+>", "", str(text or ""))
    return max(1, math.ceil(len(plain) / per_line))


def height(b, cols=1):
    """Geschätzte Höhe eines Blocks in cm, wie `lines.write_docx` ihn setzt."""
    k, t = b[0], b[1] if len(b) > 1 else ""
    if k == "char":
        return 0.35 + _lines(t, 86) * 0.67
    if k == "text":
        return 0.11 + (_lines(t, 48) * 0.366 if cols > 1 else _lines(t, 86) * 0.515)
    if k in SI.CAPS:
        return 0.42 + _lines("Figure S10: " + t, 86) * 0.67
    if k == "tabcap":
        return 0.64 + _lines(f"Table S10: {t} {b[2] if len(b) > 2 else ''}", 86) * 0.67
    if k == "note":
        return 0.29 + _lines(SI._plain(t), 104) * 0.366
    if k == "part":
        return 1.0
    if k in ("heading", "synthesis", "subsection"):
        return 1.3
    if k == "section":
        return 1.2
    if k in TABLES:
        return SI.table_cm(b, cols)
    if k == "mono":
        return (0.27 if cols > 2 else 0.33) * len(t)
    if k == "fields":
        return 0.6
    if k == "ole":
        return b[4] + 0.21
    if k == "gap":
        return 0.3
    return 0.0


def _picture(b, cols=1):
    """(Breite, Höhe) eines Bilds, höchstens so breit wie der Satzspiegel bzw. seine Spalte."""
    room = WIDTH if cols == 1 else (WIDTH - 0.75 * (cols - 1)) / cols
    w = min(b[2], room)
    return w, b[3] * w / b[2]


def _share(want, room):
    """Höhen, die zusammen in `room` passen: die kleinen behalten ihre, die großen teilen sich den Rest gleich."""
    out, left = [0.0] * len(want), room
    for n, i in enumerate(sorted(range(len(want)), key=want.__getitem__)):
        out[i] = min(want[i], max(0.0, left) / (len(want) - n))
        left -= out[i]
    return out


def grid_cm(cells):
    """Höhe einer Reihe nebeneinander stehender Zellen (`_grid`)."""
    n = len(cells)
    return 0.2 + max(sum(_picture(b, n)[1] + 0.21 if b[0] == "image" else height(b, n) for b in c) for c in cells)


def cells_of(blocks, i):
    """Zellen des Gitters, das bei i beginnt -> ([Blöcke je Zelle], Stelle danach)."""
    cells, i = [[]], i + 1
    while blocks[i][0] != "endgrid":
        if blocks[i][0] == "next":
            cells.append([])
        else:
            cells[-1].append(blocks[i])
        i += 1
    return cells, i + 1


# -- Seiten ------------------------------------------------------------------------------------------------------------
def layout(blocks):
    """Blöcke auf Seiten verteilen -> Blöcke mit festen Umbrüchen, Bildgrößen und Seiten im Verzeichnis."""
    if any(b[0] == "section" for b in blocks):
        blocks = project(blocks)
    out, entries, i = [], [], 0
    y, page = 0.0, 1
    held = {"page": 0, "n": 0, "most": 9}                  # Abbildungen auf der laufenden Seite und wie viele dort stehen dürfen
    numbered = any(b[0] == "part" for b in blocks)

    def new(mark=True):
        nonlocal y, page
        if y > 0:
            y, page = 0.0, page + 1
            if mark:
                out.append(("pagebreak",))

    def add(h):
        """Höhe, die über das Seitenende weiterlaufen darf."""
        nonlocal y, page
        y += h
        while y > BODY:
            y, page = y - BODY, page + 1

    def heads(bs):
        for h in bs:
            lvl = {"part": 1, "section": 1, "subsection": 2, "synthesis": 2 if numbered else 0}.get(h[0], 0)
            if lvl:
                entries.append(("Synthesis of " + h[1] if h[0] == "synthesis" else str(h[1]), page, lvl))
            out.append(h)
    while i < len(blocks):
        b = blocks[i]
        k = b[0]
        if k in ("pagebreak", "gap"):
            i += 1
            continue
        if k == "title":
            out.append(b)
            y = BODY
            i += 1
            continue
        if k == "toc":
            if y > 0:
                y, page = 0.0, page + 1                    # beginnt selbst auf einer neuen Seite
            out.append(("toc", entries))                   # allein auf seinen Seiten
            n = sum(b[0] in ("part", "section", "subsection") or b[0] == "synthesis" and numbered for b in blocks)
            add(1.4 + (0.56 if numbered else 0.74) * n)
            y = y or BODY
            i += 1
            continue
        if k == "newpage":
            if y > METHODS_CM:                             # wenige Zeilen des Methodentexts bleiben nie allein auf einer Seite
                new()
            i += 1
            continue
        if k == "columns":                                 # nur noch in Dateien ohne Kapitel
            out.append(b)
            i += 1
            continue
        pre = []                                           # Überschriften gehören zu dem, was folgt
        while i < len(blocks) and blocks[i][0] in HEADS:
            if blocks[i][0] in ("part", "section"):        # jedes Kapitel beginnt auf einer neuen Seite
                if pre:
                    heads(pre)
                    pre = []
                if y > 0:
                    y, page = 0.0, page + 1
            pre.append(blocks[i])
            i += 1
        h_pre = sum(height(x) for x in pre)
        if i >= len(blocks) or blocks[i][0] in ("pagebreak", "gap", "columns", "toc", "title", "newpage"):
            if pre:
                if BODY - y < h_pre + 3.0 and y > 0:
                    new()
                heads(pre)
                add(h_pre)
            continue
        b = blocks[i]
        if b[0] == "grid":
            cells, j = cells_of(blocks, i)
            h = h_pre + grid_cm(cells)
            if h > BODY - y and y > 0:
                new()
            heads(pre)
            out.extend(blocks[i:j])
            add(min(h, BODY))
            i = j
            continue
        if b[0] == "image":
            if y > 0 and out and out[-1][0] in TABLES + ("note", "char", "text"):
                out.append(("gap",))                       # Abbildung nicht direkt an Tabelle oder Text darüber
                add(0.3)
            i = _figures(blocks, i, pre, h_pre, out, heads, new, add, lambda: BODY - y, lambda: page, held)
            continue
        if b[0] == "tabcap" or b[0] in TABLES:
            j = i + 1
            while j < len(blocks) and blocks[j][0] in TABLES + ("note",) and not (blocks[j][0] in TABLES and blocks[j - 1][0] in TABLES + ("note",)):
                j += 1
            group = blocks[i:j]
            h = h_pre + sum(height(x) for x in group)
            tab = next((x for x in group if x[0] in TABLES), None)
            rows = len(tab[2]) if tab else 0
            room = BODY - y
            if y > 0 and h > room and (rows <= SI.KEEP_ROWS and h <= BODY or room < h_pre + 5.0):
                new()
            heads(pre)
            out.extend(group)
            add(h)
            i = j
            continue
        h = height(b)                                      # Text: läuft weiter, mindestens drei Zeilen vor dem Seitenende
        if BODY - y < h_pre + min(h, 2.4) and y > 0:
            new()
        heads(pre)
        out.append(b)
        add(h_pre + h)
        i += 1
    return out


def _figures(blocks, i, pre, h_pre, out, heads, new, add, room, page, held):
    """Folge von Abbildungen ab i: so viele auf die Seite, wie lesbar bleiben (`MIN_FIG_CM`) -> Stelle danach. held: was auf der
    Seite schon steht (die gewünschte Zahl je Seite gilt auch, wenn Text oder Tabellen dazwischen stehen)."""
    run, j, h0 = [], i, h_pre
    while j < len(blocks) and len(run) < 6:
        p = list(pre) if not run else []
        while run and j < len(blocks) and blocks[j][0] in HEADS and blocks[j][0] not in ("part", "section"):
            p.append(blocks[j])
            j += 1
        if j >= len(blocks) or blocks[j][0] != "image":
            break
        cap = blocks[j + 1] if j + 1 < len(blocks) and blocks[j + 1][0] in SI.CAPS else None
        w, h = _picture(blocks[j])
        most = (_attr(cap, "per_page") if cap else None) or 0
        if most and not SI.is_fixed(blocks[j]):            # gewünschte Zahl je Seite: jedes Bild höchstens sein Anteil
            top = max(2.0, BODY / most - 0.21 - height(cap) - (h0 if not run else 0.0) / most)
            w, h = w * min(1.0, top / h), min(h, top)
        run.append(dict(pre=p, img=blocks[j], cap=cap, w=w, h=h, end=j + (2 if cap else 1),
                        over=(h0 if not run else sum(height(x) for x in p)) + 0.21 + (height(cap) if cap else 0.0),
                        fixed=SI.is_fixed(blocks[j]), most=most or 9))
        j = run[-1]["end"]

    if held["page"] == page() and held["n"] >= min(held["most"], run[0]["most"]):
        new()
    if held["page"] != page():
        held.update(page=page(), n=0, most=9)

    def fit(space):
        best = None
        for n in range(1, len(run) + 1):
            part = run[:n]
            if held["n"] + n > min([held["most"]] + [f["most"] for f in part]):
                break
            free = space - sum(f["over"] for f in part)
            keep = sum(f["h"] for f in part if f["fixed"])
            hs = iter(_share([f["h"] for f in part if not f["fixed"]], free - keep))
            got = [f["h"] if f["fixed"] else next(hs) for f in part]
            if keep > free or any(g < min(f["h"], SI.MIN_FIG_CM) - 0.01 for g, f in zip(got, part)):
                break
            best = got
        return best
    got = fit(room())
    if got is None:
        new()
        held.update(page=page(), n=0, most=9)
        got = fit(room())
        if got is None:                                    # allein zu hoch: so groß, wie die Seite erlaubt
            got = [max(3.0, min(run[0]["h"], room() - run[0]["over"]))]
    held.update(n=held["n"] + len(got), most=min([held["most"]] + [f["most"] for f in run[:len(got)]]))
    for h, f in zip(got, run):
        heads(f["pre"])
        img = f["img"]
        out.append((img[0], img[1], f["w"] * h / f["h"], h) + tuple(img[4:]))
        if f["cap"]:
            out.append(f["cap"])
        add(h + f["over"])
    return run[len(got) - 1]["end"]