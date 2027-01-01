"""
elucida/si/document.py - SI-Dokument: Reihenfolge, Kapitel, eigene Texte und Breiten der SI, für eine Verbindung und für das
ganze Projekt im selben Format.

    {v: 1, scope: single | project, nodes: [{kind: chapter, key, title?, on?, children: [
                      {kind: item, ref, name?, on?, width?, per_page?, caption?},
                      {kind: text, id, html, style?, on?},                      # style „heading“: Überschrift
                      {kind: plate, id, items: [ref], cols, letters, caption?},  # Tafel a/b/c, gezeichnet erst später
                      {kind: auto, of: „*“ | <Verbindung>}]},                    # alles hier wie bisher
                   {kind: auto, of: „chapters“}],                                # eigene Überschriften (Gesamt-SI)
     style: {…}, form: {…}, rules: {…}}                                          # kopierte Werte der Presets (si/presets.py)

Ohne Änderung des Nutzers gibt es kein Dokument; `default_single`/`default_project` beschreiben dann den heutigen Aufbau und
kompilieren zu genau den heutigen Blöcken (Selbsttest). Alle Funktionen sind ohne Qt und ändern ihre Eingaben nie; die
Bedienschritte (`move`, `set_node`, `add_text` …) geben ein neues Dokument zurück. Gespeichert und mit dem Fenster verbunden
wird in `app/si_doc.py`, die Elemente liefert `si/items.py`.

Abgleich (`resolve`) mit dem, was die Verbindung heute hat: „new“ = kam dazu (steht am üblichen Platz), „missing“ = steht im
Dokument, gibt es aber nicht mehr (bleibt stehen, wird gemeldet), „removed“ = Verbindung aus dem Projekt genommen (bleibt für
die Rückkehr stehen, keine Meldung). An/Aus eines Elements steht nur in seinem bisherigen Schalter (`items.is_on`); das
Dokument trägt `on` nur für Kapitel, Texte, Elemente ohne Schalter und, in der Gesamt-SI, für „hier zusätzlich weglassen“.
"""
from __future__ import annotations

import copy
import re
import uuid
from dataclasses import dataclass, field, replace

from elucida.app.i18n import T
from elucida.si import flow as FLOW
from elucida.si import items as ITEMS
from elucida.si import lines as SI
from elucida.si import presets as PRE
from elucida.si import publication_si as PSI

VERSION = 1
SINGLE = ("char", "nmr", "figs", "calc", "methods", "xray", "dft")       # Kapitel der Einzel-SI in heutiger Folge
SINGLE_PART = {"calc": "figs"}                                           # Kapitel -> Teil (`main_window.SI_PARTS`)
METHODS_HEAD = "Data processing and fitting"
SINGLE_LEAD = {"nmr": [("pagebreak",)], "figs": [("pagebreak",)], "methods": [("gap",), ("heading", METHODS_HEAD)],
               "dft": [("gap",)]}                        # („columns 2“ steht vor dem ersten Element, items.items)
WIDTH_RANGE = (2.0, 16.0)                                                # cm; 16 = Satzspiegel (tabs.base.SI_MAX_W_CM)
PER_PAGE = (1, 2, 3, 4)
PROPS = ("name", "on", "width", "per_page", "caption", "title", "html", "style", "cols", "letters", "items")
SEP = "|"                                                                # Gesamt-SI: „<Eintrag der Verbindung>|<Verweis>“


class UnknownVersion(ValueError):
    """Dokument eines neueren Programms: nicht raten, nicht überschreiben."""


def check(doc):
    """Dokument lesbar? None/leer -> None, neuere Fassung -> UnknownVersion."""
    if not doc:
        return None
    if not isinstance(doc, dict) or not isinstance(doc.get("nodes"), list) or doc.get("v") != VERSION:
        raise UnknownVersion(T("si_doc_version"))
    return doc


# -- Vorgabe -------------------------------------------------------------------------------------------------------------
def _item_node(it):
    return {"kind": "item", "ref": it.ref, "name": it.title}


def default_single(avail, parts=None):
    """Heutiger Aufbau der Einzel-SI aus den Elementen (`items_from_state`); parts: gewählte Teile (`si_parts_saved`)."""
    nodes = []
    for key in SINGLE:
        node = {"kind": "chapter", "key": key, "children": [_item_node(i) for i in avail if i.chapter == key]}
        if parts is not None and SINGLE_PART.get(key, key) not in parts:
            node["on"] = False
        nodes.append(node)
    return {"v": VERSION, "scope": "single", "nodes": nodes}


def default_project(sections=None):
    """Heutiger Aufbau der Gesamt-SI: je Kapitel „alles wie bisher“; sections: gewählte Kapitel (None = Vorgabe)."""
    nodes = []
    for key, _, on in PSI.SECTIONS:
        node = {"kind": "chapter", "key": key, "children": [{"kind": "auto", "of": "*"}]}
        if not (on if sections is None else key in sections):
            node["on"] = False
        nodes.append(node)
    return {"v": VERSION, "scope": "project", "nodes": nodes + [{"kind": "auto", "of": "chapters"}]}


def _own_sub(it):
    """NMR-Element mit eigenem Unterkapitel am Ende des Kapitels (Vergleich, qNMR, Evans, DOSY)?"""
    return it.place == "nmr" and bool(it.sub) and it.sub[0] == "nmr"


def captions(it):
    """Trägt das Element genau eine Unterschrift, die sich ersetzen lässt? (Auch ohne Blöcke; der Export prüft es genau.)"""
    if it.blocks is not None:
        return sum(b[0] == "figcap" for b in it.blocks) == 1
    return it.kind == "figure" and it.ref not in ("nmr:spectra", "nmr:compare", "dft:nics", "dft:orbitals", "overlay:nto")


def resizable(it):
    """Lässt sich die Breite einstellen? Nur Abbildungen auf ganzer Seite (die Bilder der Rechnungen stehen zweispaltig);
    die Orbitalübersicht ist schon für die Seite angeordnet."""
    return it.kind == "figure" and it.ref.split(SEP)[-1] != "dft:orbitals" or it.ref.split(SEP)[-1].startswith("xray:structure/")


def chapter_title(key):
    """Überschrift eines Kapitels ohne eigenen Titel: in der Einzel-SI keine, in der Gesamt-SI wie bisher."""
    return key[4:] if key.startswith("new:") else next((t for k, t, _ in PSI.SECTIONS if k == key), "")


# -- Abgleich ---------------------------------------------------------------------------------------------------------------
@dataclass
class Row:
    kind: str                                              # item | text | plate
    node: dict
    id: str                                                # Verweis bzw. Kennung des Texts, eindeutig im Dokument
    title: str
    on: bool
    status: str = ""                                       # "" | new | missing | removed
    item: ITEMS.Item | None = None
    parts: list = field(default_factory=list)              # Tafel: ihre Elemente als Zeilen

    def wanted(self):
        """Verweise der Elemente, die diese Zeile in die Ausgabe bringt."""
        return [r.id for r in ([self] if self.kind == "item" else self.parts) if self.on and r.on and r.item is not None]


@dataclass
class Chapter:
    key: str
    title: str                                             # eigener Titel, sonst ""
    on: bool
    rows: list
    status: str = ""
    node: dict | None = None


def merge(known, got):
    """Elemente aus dem Zustand mit den erzeugten zusammenführen (Reihenfolge des Zustands). Erzeugte, die der Zustand
    nicht nennt, stehen hinter ihrem erzeugten Vorgänger."""
    by, out, prev = {i.ref: i for i in got}, [], None
    out = [by.get(i.ref, i) for i in known]
    have = {i.ref for i in known}
    for i in got:
        if i.ref not in have:
            at = next((k for k, x in enumerate(out) if x.ref == prev), None)
            out.insert(len(out) if at is None and prev else 0 if at is None else at + 1, i)
        prev = i.ref
    return out


def entry_of(ref):
    """Eintrag der Verbindung eines Verweises der Gesamt-SI („“ = Projekt), None in der Einzel-SI."""
    return ref.split(SEP, 1)[0] if SEP in ref else None


def resolve(doc, avail, removed=()):
    """Dokument mit den vorhandenen Elementen abgleichen -> [Chapter] mit allen Zeilen, auch abgeschalteten. avail in der
    üblichen Reihenfolge (Kapitel = `Item.chapter`). removed: aus dem Projekt genommene Verbindungen (Einträge)."""
    by = {i.ref: i for i in avail}
    listed = {r for n in doc["nodes"] for c in n.get("children") or [] for r in _refs(c)}
    chapters, autos = [], None
    for n in doc["nodes"]:
        if n.get("kind") == "auto":
            autos = len(chapters)
            continue
        ch = Chapter(n["key"], n.get("title") or "", n.get("on") is not False, [], node=n)
        for c in n.get("children") or []:
            if c.get("kind") == "auto":
                ch.rows += [_row(_item_node(i), i) for i in avail if i.chapter == ch.key and i.ref not in listed
                            and c.get("of") in ("*", entry_of(i.ref))]
            elif c.get("kind") == "item":
                ch.rows.append(_row(c, by.get(c["ref"]), removed))
            else:
                ch.rows.append(Row(c["kind"], c, c["id"], c.get("name") or plain(c.get("html") or c.get("caption") or ""),
                                   c.get("on") is not False,
                                   parts=[_row({"kind": "item", "ref": r}, by.get(r), removed) for r in _refs(c)]))
        chapters.append(ch)
    placed = {r.id for ch in chapters for r in ch.rows} | listed
    order = {i.ref: k for k, i in enumerate(avail)}
    fresh = []
    for it in avail:
        if it.ref in placed:
            continue
        ch = next((c for c in chapters + fresh if c.key == it.chapter), None)
        if ch is None:                                     # Kapitel fehlt im Dokument: an seinen üblichen Platz
            ch = Chapter(it.chapter, "", True, [], node=None)
            if it.chapter.startswith("new:"):
                ch.status = "" if autos is not None else "new"
                fresh.append(ch)
            else:
                ch.status = "new"
                seq = SINGLE if doc.get("scope") == "single" else [k for k, _, _ in PSI.SECTIONS]
                chapters.insert(_chapter_at(chapters, it.chapter, list(seq)), ch)
                autos = None if autos is None else autos + 1
        row = _row(_item_node(it), it)
        row.status = ch.status or ("" if ch in fresh else "new")
        ch.rows.insert(_place(ch.rows, order, order[it.ref]), row)
    at = len(chapters) if autos is None else autos
    return chapters[:at] + fresh + chapters[at:]


def _refs(node):
    return [node["ref"]] if node.get("kind") == "item" else list(node.get("items") or []) if node.get("kind") == "plate" else []


def plain(h):
    t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", h)).strip()
    return t if len(t) <= 60 else t[:59].rstrip() + "…"


def rich(h):
    """Wie `plain`, mit Hoch- und Tiefstellung; „“ ohne solche."""
    import html
    out, n = [], 0
    for x in re.split(r"(</?su[bp]\b[^>]*>)", h):
        if re.match(r"</?su[bp]\b", x):
            out.append(re.match(r"</?su[bp]", x)[0] + ">")
            continue
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", x)))
        out.append(html.escape(t[:59 - n] + "…" if n + len(t) > 60 else t))
        n += len(t)
        if n > 60:
            up = [y for y in out if y.startswith("<")]
            out += [up[-1].replace("<", "</")] if up and not up[-1].startswith("</") else []
            break
    return "".join(out).strip() if any(x.startswith("<") for x in out) else ""


def _row(node, it, removed=()):
    if it is None:
        return Row("item", node, node["ref"], node.get("name") or node["ref"], node.get("on") is not False,
                   "removed" if entry_of(node["ref"]) in removed else "missing")
    return Row("item", node, it.ref, it.title or node.get("name") or it.ref, it.on and node.get("on") is not False, item=it)


def _place(rows, order, k):
    """Platz für ein neues Element: hinter dem nächsten üblichen Vorgänger, der hier steht, sonst vor dem Nachfolger."""
    here = [(order[r.id], n) for n, r in enumerate(rows) if r.id in order]
    before = [x for x in here if x[0] < k]
    after = [x for x in here if x[0] > k]
    return max(before)[1] + 1 if before else min(after)[1] if after else len(rows)


def _chapter_at(chapters, key, seq):
    """Üblicher Platz eines Kapitels, das im Dokument fehlt."""
    if key not in seq:
        return len(chapters)
    k = seq.index(key)
    before = [n for n, c in enumerate(chapters) if c.key in seq and seq.index(c.key) < k]
    after = [n for n, c in enumerate(chapters) if c.key in seq and seq.index(c.key) > k]
    return max(before) + 1 if before else min(after) if after else len(chapters)


# -- Kompilieren -----------------------------------------------------------------------------------------------------------
@dataclass
class Report:
    missing: list = field(default_factory=list)            # Titel der Zeilen, deren Element es nicht mehr gibt
    new: list = field(default_factory=list)                # Titel neu dazugekommener Elemente (sind in der Ausgabe)
    unplaced: list = field(default_factory=list)           # (Titel, Kapitel): erzeugt, aber ihr Kapitel ist aus (K41)
    empty: list = field(default_factory=list)              # Titel gewählter Elemente ohne Inhalt (Datei leer/nicht lesbar)
    captions: list = field(default_factory=list)           # Titel: eigene Unterschrift passt nicht (mehrere Abbildungen)
    plates: list = field(default_factory=list)             # Tafeln, die noch einzeln gesetzt sind
    sizes: dict = field(default_factory=dict)              # Verweis -> [(Breite, Höhe in cm, Faktor der Seitenaufteilung)]
    facts: dict = field(default_factory=dict)              # Verweis -> [Maße (`presets.facts`) samt „caption“]
    placed: list = field(default_factory=list)             # Abbildungen, deren gedruckte Größe noch fehlt (`_printed`)
    count: tuple = (0, 0)                                  # Abbildungen und Tabellen mit Nummer in der Ausgabe
    of: str = ""                                           # Ordner der Verbindung bzw. des Projekts
    style: dict | None = None                              # Bildstil, mit dem gezeichnet wurde
    data: list = field(default_factory=list)               # Gesamt-SI: HRMS und EA je Verbindung (`app/si_doc.facts`)

    def close(self, blocks):
        self.count = tuple(sum(b[0] == k for b in blocks) for k in ("figcap", "tabcap"))


@dataclass
class _Piece:
    ref: str
    blocks: list
    lead: list = field(default_factory=list)
    paged: bool | None = None                              # None (eigener Text): wie der Nachbar
    cols: int | None = None
    pos: int | None = None                                 # Platz in der üblichen Folge dieses Kapitels, sonst None
    per_page: int | None = None
    sub: tuple | None = None
    weak: bool = False


class Mark(str):
    """Text eines Blocks mit dem Verweis der Zeile, aus der er stammt (Vorschau, Nummern); sonst ein gewöhnlicher Text."""
    ref, after = "", False                                 # after: eigener Text, bleibt unter der Abbildung davor
    part, per_page = "", None                              # Kapitel der Datei und gewünschte Bilder je Seite (`si/flow.py`)
    role, topic, moved = "", "", False                     # Methodentext, Unterkapitel, umgeordnet (`flow.Tag`)


def marked(blocks, ref, after=False, part="", per_page=None, moved=False, plain=False):
    """Blöcke, deren erster Text weiß, zu welcher Zeile er gehört. Übersteht die Seitenaufteilung. plain: Methodentext, den der
    Nutzer in ein eigenes Kapitel gestellt hat – bleibt an seinem Platz."""
    out = []
    for b in blocks:
        if len(b) > 1 and isinstance(b[1], str):
            m = Mark(b[1])
            m.ref, m.after, m.part, m.per_page, m.moved = ref, after, part, per_page, moved
            m.role, m.topic = "" if plain else getattr(b[1], "role", ""), getattr(b[1], "topic", "")
            b = (b[0], m) + tuple(b[2:])
        out.append(b)
    return out


def text_blocks(node):
    """Eigener Text aus dem Formatfeld (kleines HTML wie die Vorschrift der Synthese, Absätze durch <br>) -> Blöcke, genau wie
    er im Feld steht; style „heading“: fette Überschrift ohne Auszeichnung."""
    if node.get("style") == "heading":
        t = _plain_full((node.get("html") or "").replace("<br>", " "))
        return [("heading", t)] if t else []
    return [("char", p) for p in (node.get("html") or "").split("<br>") if _plain_full(p)]


def _plain_full(h):
    import html
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h))).strip()


def _resized(blocks, width):
    """Breite aller Abbildungen eines Elements, Seitenverhältnis bleibt."""
    out = []
    for b in blocks:
        k = {"image": 2, "ole": 3}.get(b[0])
        if k and b[k] and not SI.is_fixed(b):
            w = min(max(float(width), WIDTH_RANGE[0]), WIDTH_RANGE[1])
            b = b[:k] + (w, b[k + 1] * w / b[k]) + b[k + 2:]
        out.append(b)
    return out


def _pieces(ch, rep, single):
    """Gewählte Zeilen eines Kapitels als Stücke; meldet Fehlendes und Leeres."""
    out, heads = [], set()
    pos = [r.item.pos if r.item.chapter == ch.key else -1 for r in ch.rows if r.kind == "item" and r.on and r.item is not None
           and r.item.pos is not None]
    moved = pos != sorted(pos) or -1 in pos

    def item_piece(it, node):
        bl = list(it.blocks)
        if node.get("width"):
            bl = _resized(bl, node["width"])
        if node.get("caption"):
            caps = [i for i, b in enumerate(bl) if b[0] == "figcap"]
            if len(caps) == 1:
                bl[caps[0]] = ("figcap", node["caption"])
            else:
                rep.captions.append(it.title)
        if single and it.head and it.head not in heads:
            heads.add(it.head)
            bl = [("heading", it.head)] + bl
        flows = ch.key == "xray" and ITEMS.tab_of(it.ref.split(SEP, 1)[-1]) in ("other", "cmp")   # dort ohne Seitenaufteilung
        ref = it.ref.split(SEP)[-1]
        tab, text = ref[6:] if ref.startswith("setup:") else ITEMS.tab_of(ref), ref.startswith("methods:")     # Aufbau-Text: Kapitel seines Tabs
        part = "+" + it.place if text else FLOW.PART_OF.get(tab, "") if tab != "other" else it.place[4:] if it.place.startswith("new:") else it.place
        out.append(_Piece(it.ref, marked(bl, it.ref, not it.weak and ITEMS.tab_of(it.ref.split(SEP)[-1]) == "text",
                                         ch.title or ("+" if ch.key == "calc" else "") + part
                                         if single else "", node.get("per_page"), moved, bool(ch.title)),
                          list(it.lead), it.paged and not flows, it.cols, it.pos if it.chapter == ch.key else None,
                          node.get("per_page"), it.sub, it.weak))
    rows = []
    for r in ch.rows:                                      # Tafel: bis sie gezeichnet wird, ihre Abbildungen einzeln
        rows += r.parts if r.kind == "plate" and r.on else [r] if r.kind != "plate" else []
        if r.kind == "plate" and r.on:
            rep.plates.append(r.title)
    for r in rows:
        if r.status == "missing" and r.on:
            rep.missing.append(r.title)
        if not r.on or r.status in ("missing", "removed"):
            continue
        if r.kind == "text":
            bl = text_blocks(r.node)
            if bl:
                out.append(_Piece("text:" + r.id, marked(bl, r.id, True)))
        elif r.kind == "item":
            if r.status == "new":
                rep.new.append(r.title)
            if r.item.blocks:
                item_piece(r.item, r.node)
            elif r.item.blocks is not None or not r.item.weak:
                rep.empty.append(r.title)
    for k, p in enumerate(out):                            # eigener Text folgt dem Nachbarn (erst dem nächsten, sonst dem vorigen)
        if p.paged is None:
            near = next((q for q in out[k + 1:] if q.cols is not None and q.pos != -1), None) or \
                next((q for q in reversed(out[:k]) if q.cols is not None), None)
            p.paged, p.cols = (near.paged, near.cols) if near else (False, 1)
            p.per_page = near.per_page if near else None
            p.pos = -1                                     # nie „üblicher Vorgänger“
    return out


def _cols(blocks, cur):
    for b in blocks:
        if b[0] == "columns":
            cur = b[1]
    return cur


def _flow(pieces, cur, rep):
    """Stücke eines Kapitels -> (Blöcke, Spalten danach). Steht alles in der üblichen Folge, gelten die Satzanweisungen der
    Erzeuger wörtlich (genau die heutigen Blöcke), sonst nur, was der neue Platz braucht."""
    out, prev, k = [], None, 0
    here = sorted(p.pos for p in pieces if p.pos is not None and p.pos >= 0)

    def usual(p):
        """Steht vor p genau das, was üblicherweise davor steht (Abgewähltes übersprungen)?"""
        if p.pos is None or p.pos < 0:
            return False
        i = here.index(p.pos)
        return (prev is None and i == 0) or (prev is not None and prev.pos is not None and i > 0 and here[i - 1] == prev.pos)
    while k < len(pieces):
        p, was = pieces[k], usual(pieces[k])
        lead = p.lead if was else [b for b in p.lead if b[0] == "gap"][:1]
        if not p.paged:
            cur = _cols(lead, cur)
            out += lead + ([("columns", p.cols)] if cur != p.cols else []) + p.blocks
            cur = _cols(p.blocks, p.cols)
            _sizes(rep, [p], p.blocks, p.blocks)
            prev, k = p, k + 1
            continue
        run = [p]
        while k + len(run) < len(pieces) and pieces[k + len(run)].paged:
            run.append(pieces[k + len(run)])
        if cur != 1:
            out.append(("columns", 1))
            cur = 1
        if out and not was:                                # Abbildungen nach fließendem Text: neue Seite
            out.append(("pagebreak",))
        parts = []
        for q in run:                                      # je Seite gewünschte Zahl: aufeinanderfolgende gleiche zusammen
            n = q.per_page if q.per_page in PER_PAGE else 2
            if parts and parts[-1][0] == n:
                parts[-1][1].append(q)
            else:
                parts.append((n, [q]))
        for j, (_n, qs) in enumerate(parts):               # Größe und Seite je Bild setzt `flow.layout`
            raw = [b for q in qs for b in q.blocks]
            rep.placed += qs
            out += ([("pagebreak",)] if j else []) + raw
        prev, k = run[-1], k + len(run)
    return out, cur


def _printed(rep, laid):
    """Maße der Abbildungen, wie sie nach der Seitenaufteilung in der Datei stehen (`flow.layout`)."""
    at = {}
    for b in laid:
        if b[0] == "image":
            at.setdefault(str(b[1]), []).append(b)
    for p in rep.placed:
        raw = [b for b in p.blocks if b[0] == "image"]
        done = [at[str(b[1])].pop(0) if at.get(str(b[1])) else b for b in raw]
        _sizes(rep, [p], raw, done)
    rep.placed = []


def _sizes(rep, pieces, raw, done):
    """Größe je Abbildung und wie stark die Seitenaufteilung sie verkleinert (für die Prüfung der gedruckten Schrift)."""
    pics = iter([b for b in done if b[0] == "image"])
    for p in pieces:
        got = [(x, b) for b in p.blocks if b[0] == "image" for x in (next(pics, None),) if x is not None]
        if got:
            rep.sizes[p.ref] = [(x[2], x[3], x[3] / b[3] if b[3] else 1.0) for x, b in got]
            rep.facts[p.ref] = [dict(PRE.facts(_in_column(x, p.cols)), caption=_caption(p.blocks, b)) for x, b in got]


def _in_column(block, cols):
    """Bild, wie `lines.write_docx` es setzt: höchstens so breit wie seine Spalte."""
    n = cols or 1
    w = (SI.TEXT_W - SI.COL_GAP * (n - 1)) / n / 567
    k = min(1.0, w / block[2]) if block[2] else 1.0
    return block[:2] + (block[2] * k, block[3] * k) + tuple(block[4:])


def _caption(blocks, pic):
    """Unterschrift (HTML) direkt unter einem Bild; None = keine vorgesehen (Schema, Struktur in den Kristalldaten)."""
    k = next(i for i, b in enumerate(blocks) if b is pic)
    return blocks[k + 1][1] if k + 1 < len(blocks) and blocks[k + 1][0] == "figcap" else None


def chain(avail):
    """Übliche Folge festhalten: Platz jedes erzeugten Elements in seinem Kapitel (Kopien, nur mit Blöcken)."""
    n, out = {}, []
    for i in avail:
        if i.blocks:
            n[i.chapter] = n.get(i.chapter, -1) + 1
            i = replace(i, pos=n[i.chapter])
        out.append(i)
    return out


def compile_single(doc, avail, title="", parts=None):
    """Einzel-SI -> (Blöcke für `lines.write_docx`, Report). avail: `merge(items_from_state, items)`. parts: nur diese Teile
    (`main_window.SI_PARTS`; eigene Kapitel immer)."""
    rep, out, cur = Report(), [], 1
    chapters = resolve(check(doc), chain(avail))

    def chosen(ch):
        part = SINGLE_PART.get(ch.key, ch.key)
        return ch.on and (parts is None or part in parts or part not in SINGLE)
    if title and not any(ch.key == "char" and chosen(ch) for ch in chapters):
        out.append(("heading", title))
    for ch in chapters:
        if not chosen(ch):
            continue
        pieces = _pieces(ch, rep, True)
        if not pieces:
            continue
        body, end = _flow(pieces, cur, rep)
        lead = list(SINGLE_LEAD.get(ch.key, ()))
        if ch.key not in SINGLE_LEAD and ch.key not in SINGLE and pieces[0].paged:
            lead = [("pagebreak",)]
        if ch.title:
            lead = [b for b in lead if b[0] != "heading"] + marked([("heading", ch.title)], "", part=ch.title)
        if not out:
            lead = [b for b in lead if b[0] == "heading"]
        if cur != 1 and pieces[0].cols == 1:               # nach zweispaltigem Teil: erst zurück, dann Überschrift
            lead, body = [("columns", 1)] + lead, body[1:] if body[:1] == [("columns", 1)] else body
        out += lead + body
        cur = end
    _printed(rep, FLOW.layout(FLOW.single(out, own_order=True)))
    rep.close(out)
    return out, rep


def compile_project(doc, avail, meta, toc=True, removed=()):
    """Gesamt-SI -> (Blöcke, Report). avail: `project_items`."""
    from elucida.app.publication import paper_title
    rep, out, cur, n, extra = Report(), [], 1, 0, False
    if paper_title(meta):                                  # Titelblatt wie die SI der Gruppe: Titel des Artikels
        out.append(("title", paper_title(meta), meta.get("authors", ""), meta.get("affiliation", "")))
    if toc:
        out.append(("toc",))
    for ch in resolve(check(doc), chain(avail), removed):
        if not ch.on:                                      # selbst zugeordnete Bilder und Vergleiche: nie still weg (K41)
            rep.unplaced += [(r.title, ch.title or chapter_title(ch.key)) for r in ch.rows if r.on and r.item is not None
                             and r.item.blocks != [] and ITEMS.tab_of(r.id.split(SEP, 1)[-1]) in ("other", "cmp")]
            continue
        pieces, sub = _pieces(ch, rep, False), None
        if all(p.weak for p in pieces):
            continue
        for p in pieces:
            if p.sub and p.sub != sub:
                sub, p.blocks = p.sub, [("subsection", p.sub[1])] + p.blocks
        # nach dem zweispaltigen Kapitel wieder einspaltig; vor den eigenen Überschriften am Ende wie bisher immer
        first_new, extra = ch.key.startswith("new:") and not extra, extra or ch.key.startswith("new:")
        if cur != 1 or first_new and any(b[0] == "columns" for b in out):
            out.append(("columns", 1))
            cur = 1
        body, cur = _flow(pieces, cur, rep)
        n += 1
        k = 0
        for i, b in enumerate(body):                       # Unterkapitel nummerieren: 2.1, 2.2 …
            if b[0] == "subsection":
                k += 1
                body[i] = ("subsection", f"{n}.{k} {b[1]}")
        out += [("section", f"{n}. {ch.title or chapter_title(ch.key)}")] + body
    _printed(rep, FLOW.layout(out))
    rep.close(out)
    return out, rep


# -- Elemente des Projekts --------------------------------------------------------------------------------------------------
@dataclass
class Compound:
    entry: str                                             # Eintrag im Projekt (`publication.entry_key`)
    name: str
    items: list                                            # `items(main, whole=True)`
    group: str | None = None
    gp: str | None = None                                  # allgemeine Vorschrift (Kürzel)
    live: bool = False                                     # geöffnet, Elemente mit Blöcken; sonst nur aus dem Zustand


def _usual(it):
    """Platz in der üblichen Folge der Einzel-SI."""
    o = ITEMS.origin(it.ref)
    return SINGLE.index(it.chapter) if it.chapter in SINGLE else len(SINGLE), ITEMS.ORIGINS.index(o) if o else -1


def own_order(items, doc):
    """Eigenes SI-Dokument einer Verbindung auf ihre Elemente in der Gesamt-SI anwenden: Abgewähltes weg, Breite und
    Unterschrift übernommen, Reihenfolge innerhalb eines Kapitels wie dort, sobald sie geändert ist, eigene Texte neben dem
    Element, bei dem sie stehen. Kapitelschalter und Kapitel der Einzel-SI gelten nur dort. -> [Item] (Texte als Element
    „text:<id>“)."""
    if not doc:
        return list(items)
    usual = sorted(items, key=_usual)
    rank = {i.ref: k for k, i in enumerate(usual)}
    chapters = resolve(check(doc), usual)
    at, notes = {}, {}                                     # Verweis -> (Platz, Knoten); Verweis -> [(davor?, Text)]
    for ch in chapters:
        rows = [r for r in ch.rows if r.status not in ("missing", "removed")]
        for k, r in enumerate(rows):
            if r.kind == "item":
                at[r.id] = (len(at), r.node, r.node.get("on") is not False)
            elif r.on and r.kind == "text":
                near = next((q for q in reversed(rows[:k]) if q.kind == "item" and q.on), None)
                ahead = next((q for q in rows[k + 1:] if q.kind == "item" and q.on), None)
                if near or ahead:
                    notes.setdefault((near or ahead).id, []).append((near is None, r.node))
    out = []
    for it in items:
        pos, node, on = at.get(it.ref, (len(at), {}, True))
        if on:
            out.append((pos, replace(it, blocks=_own(it, node)), node))
    # nur Elemente mit demselben Kapitel tauschen untereinander; Methodentexte bleiben vor den Abbildungen
    slot = {}
    for k, (pos, it, node) in enumerate(out):
        slot.setdefault((it.place, it.ref.startswith("methods:"), ITEMS.origin(it.ref) in ("calc", "dft")), []).append(k)
    seq = list(out)
    for ks in slot.values():
        by_doc = sorted((out[k] for k in ks), key=lambda x: x[0])
        if [x[1].ref for x in by_doc] == sorted((x[1].ref for x in by_doc), key=rank.get):
            continue                                       # nicht umgeordnet: Folge der Gesamt-SI bleibt
        for k, x in zip(ks, by_doc):
            seq[k] = x
    res = []
    for _, it, node in seq:
        txt = [(before, replace(it, ref="text:" + n["id"], kind="text", title=n.get("name") or plain(n.get("html") or ""),
                                blocks=text_blocks(n), lead=[], head="")) for before, n in notes.get(it.ref, [])]
        res += [t for before, t in txt if before] + [it] + [t for before, t in txt if not before]
    return res


def _own(it, node):
    if it.blocks is None:
        return None
    bl = list(it.blocks)
    if node.get("width"):
        bl = _resized(bl, node["width"])
    if node.get("caption") and sum(b[0] == "figcap" for b in bl) == 1:
        bl = [("figcap", node["caption"]) if b[0] == "figcap" else b for b in bl]
    return bl


def project_items(meta, compounds, setup=(), methods=True, comparisons=(), paths=()):
    """Alle Elemente der Gesamt-SI in der heutigen Reihenfolge (`publication_si.assemble`), Kapitel in `Item.chapter`.
    setup: [(Tab, Aufbau-Text)]; comparisons: [(Kapitel, Blöcke, uid, Name)]; paths: Blöcke der Reaktionspfade. Blöcke None:
    vorhanden, aber nicht erzeugt (Aufbau zeigen, ohne eine Verbindung zu öffnen)."""
    out = []
    groups_on = meta.get("group_headings") is not False and any(c.group for c in compounds)
    procs = {p["key"]: p for p in meta.get("procedures") or []}
    texts = meta.get("si_texts") or {}

    def mine(c, it, chapter, **kw):
        kw.setdefault("sub", None)
        return replace(it, ref=c.entry + SEP + it.ref, title=f"{c.name} · {it.title}", chapter=chapter, path=(c.entry,), **kw)

    def own(ref, title, blocks, chapter, kind="text", **kw):
        out.append(ITEMS.Item(SEP + ref, kind, title, chapter, chapter, blocks=None if blocks is None else list(blocks), **kw))

    def intro(key, paged):
        if key == "cv" and meta.get("cv_setup"):           # Messaufbau des Projekts: einmal, als erster Absatz des Kapitels
            from elucida.tabs.cv import setup_text
            own("cv_setup", T("si_item_cv_setup"), FLOW.tag(PSI.text_blocks(setup_text(meta["cv_setup"])), role="methods"), key, weak=True, paged=paged)
        bl = FLOW.tag(PSI.text_blocks(texts.get(key, "")), role="methods")
        if bl:
            own("text:" + key, T("si_item_intro"), bl, key, weak=True, paged=paged)

    def compared(key, chapter, paged=True):
        for ch, bl, uid, name in comparisons:
            if ch == key and bl != []:
                own("cmp:" + uid, T("si_item_cmp", name=name), bl, chapter, kind="mixed", paged=paged)
    for key, _, _ in PSI.SECTIONS:
        if key == "methods":
            bl = PSI.text_blocks(texts.get("methods", ""))
            if bl:
                own("text:methods", chapter_title("methods"), bl, key)
            else:
                for tab, txt in setup:
                    if str(txt or "").strip():
                        own("setup:" + tab, T("si_item_setup", tab=T("tab_" + SETUP_TAB.get(tab, tab))), [("char", SI.chem_html(txt))], key)
            continue
        if key in ("char", "nmr"):                         # je Gruppe des Projekts ein Unterkapitel
            sub = lambda c: ("group", c.group or "Further compounds") if groups_on else None       # noqa: E731
        else:
            sub = lambda c: None                           # noqa: E731
        intro(key, key in PSI.FIGURE_SECTIONS)
        if key == "char":
            seen = set()
            for c in compounds:
                bl = [i for i in c.items if i.place == "char"]
                if any(i.blocks or not c.live for i in bl) and c.gp in procs and c.gp not in seen:    # einmal, direkt vor der ersten Verbindung, die sie benutzt
                    seen.add(c.gp)
                    own("proc:" + c.gp, T("si_item_gp", key=c.gp), PSI.procedure_blocks(procs[c.gp]), key, sub=sub(c))
                out += [mine(c, i, key, sub=sub(c)) for i in bl]
        elif key in PSI.FIGURE_SECTIONS:
            for c in compounds:
                its = [i for i in c.items if i.place == key and not _own_sub(i)]
                out += [mine(c, i, key, sub=sub(c), paged=True) for i in its if methods and i.ref.startswith("methods:")] + \
                    [mine(c, i, key, sub=sub(c), paged=True) for i in its if not i.ref.startswith("methods:")]
            if key == "nmr":                               # Vergleiche der Spektren: je Überschrift ein Unterkapitel am Ende
                pairs = [(c, i) for c in compounds for i in c.items if _own_sub(i)]
                for head in dict.fromkeys(i.sub[1] for _, i in pairs):
                    out += [mine(c, i, key, sub=i.sub) for c, i in pairs if i.sub[1] == head]
            compared(key, key)
        elif key == "xray":
            tables = []
            crystal = [(c, i) for c in compounds for i in c.items if i.ref == "xray:crystal"]
            for c in compounds:
                out += [mine(c, i, key) for i in c.items if i.place == "xray" and i.ref != "xray:crystal"]
            tables = [b[1:3] for _, i in crystal for b in i.blocks or [] if b[0] == "crystal"]
            if crystal and not tables:
                own("crystal", T("si_item_crystal"), None, key, kind="table")
            if tables:                                     # Kristalldaten aller Verbindungen in gemeinsamen Tabellen
                from elucida.tabs.xray import to_plain
                bl = []
                for head, rows in PSI.merge_crystal(tables):
                    bl += [("gap",), ("tabcap", "Crystal data and structure refinement for",
                                      ", ".join(to_plain(h) for h in head[1:])), ("crystal", head, rows)]
                own("crystal", T("si_item_crystal"), bl[1:], key, kind="table", lead=bl[:1])
            compared(key, key, paged=False)
        elif key == "dft":
            route = None if paths is None else FLOW.tag([("heading", "Reaction pathways")] + list(paths), topic=FLOW.PATHWAYS)
            where = (meta.get("reaction_paths_si") or {})
            show = bool(meta.get("reaction_paths") if paths is None else paths) and where.get("include") is not False
            add_paths = lambda: own("paths", T("si_item_paths"), route, key, kind="mixed", lead=[("columns", 1)])      # noqa: E731
            if show and where.get("position") != "after":
                add_paths()
            its = [(c, i) for c in compounds for i in c.items if i.place == "dft"]
            flows = lambda i: ITEMS.origin(i.ref) == "dft"                                # noqa: E731
            calc = lambda i: ITEMS.origin(i.ref) == "calc"                                # noqa: E731
            out += [mine(c, i, key, paged=True) for c, i in its if not flows(i) and not calc(i)]
            compared("dft_figs", key)
            out += [mine(c, i, key) for c, i in its if calc(i)]
            body = [mine(c, i, key) for c, i in its if flows(i)]
            if body:
                body[0] = replace(body[0], lead=[("columns", 2)] + body[0].lead)
            out += body
            if show and where.get("position") == "after":
                add_paths()
    news = [i.place for c in compounds for i in c.items if i.place.startswith("new:")] + \
        [k for k, *_ in comparisons if k.startswith("new:")]
    for key in dict.fromkeys(news):                        # Tab „Weitere“, Vergleiche: eigene Überschriften als Kapitel am Ende
        out += [mine(c, i, key, paged=True) for c in compounds for i in c.items if i.place == key]
        compared(key, key)
    return out


SETUP_TAB = {"fluorescence": "fluo"}                       # Schlüssel der Aufbau-Texte (STATE_KEY) -> Tab


# -- Bedienschritte ------------------------------------------------------------------------------------------------------------
def _node_id(node):
    return node.get("ref") or node.get("id")


def find(doc, node_id):
    """(Kapitelknoten, Platz) eines Elements, Texts oder einer Tafel, sonst (None, None)."""
    for n in doc["nodes"]:
        for k, c in enumerate(n.get("children") or []):
            if _node_id(c) == node_id:
                return n, k
    return None, None


def _chapter_node(doc, key):
    return next((n for n in doc["nodes"] if n.get("key") == key), None)


def opened(doc, avail, *keys, removed=()):
    """Dokument, in dem diese Kapitel Zeile für Zeile aufgeschrieben sind (statt „auto“), Neues darin übernommen; ohne
    keys alle („Neu“ ist damit gesehen). Grundlage jedes Bedienschritts."""
    out = copy.deepcopy(check(doc))
    chapters = resolve(out, avail, removed)
    nodes = []
    for ch in chapters:
        node = ch.node or {"kind": "chapter", "key": ch.key, "children": []}
        if not keys or ch.key in keys:
            node["children"] = [dict(r.node, **({"name": r.title} if r.kind == "item" else {})) for r in ch.rows]
        elif ch.node is None:
            continue                                       # neues Kapitel, um das es nicht geht: bleibt „neu“
        nodes.append(node)
    auto = next((k for k, n in enumerate(out["nodes"]) if n.get("kind") == "auto"), None)
    if auto is not None and keys:
        before = [n.get("key") for n in out["nodes"][:auto]]
        k = max([i + 1 for i, n in enumerate(nodes) if n["key"] in before], default=0)
        nodes.insert(k, out["nodes"][auto])
    out["nodes"] = nodes
    return out


def move(doc, avail, node_id, key, index, removed=()):
    """Element oder Text an Platz `index` des Kapitels `key` (Platz gezählt ohne das bewegte selbst). node_id: auch eine Liste,
    die zusammen und in ihrer Reihenfolge umzieht (alle Zeilen einer Verbindung)."""
    ids = [node_id] if isinstance(node_id, str) else list(node_id)
    home = {r.id: ch.key for ch in resolve(doc, avail, removed) for r in ch.rows}
    if not ids or any(i not in home for i in ids):
        raise KeyError(node_id)
    out = opened(doc, avail, key, *{home[i] for i in ids}, removed=removed)
    nodes = []
    for i in ids:
        src, k = find(out, i)
        nodes.append(src["children"].pop(k))
    to = _chapter_node(out, key)["children"]
    at = max(0, min(len(to), index))
    to[at:at] = nodes
    return out


def move_chapter(doc, avail, key, index, removed=()):
    out = opened(doc, avail, key, removed=removed)
    nodes = out["nodes"]
    node = nodes.pop(nodes.index(_chapter_node(out, key)))
    nodes.insert(max(0, min(len(nodes), index)), node)
    return out


def set_node(doc, avail, node_id, removed=(), **props):
    """Eigenschaften eines Elements, Texts oder Kapitels (Schlüssel) setzen; None nimmt die eigene Angabe zurück. An/Aus
    eines Elements mit eigenem Schalter setzt `app/si_doc.set_on`, nie das Dokument der Verbindung."""
    bad = set(props) - set(PROPS)
    if bad:
        raise KeyError(", ".join(sorted(bad)))
    w, n = props.get("width"), props.get("per_page")
    if w is not None and not WIDTH_RANGE[0] <= float(w) <= WIDTH_RANGE[1]:
        raise ValueError(T("si_doc_width", lo=f"{WIDTH_RANGE[0]:g}", hi=f"{WIDTH_RANGE[1]:g}"))
    if n is not None and n not in PER_PAGE:
        raise ValueError(f"per_page {n!r}")
    chapters = resolve(doc, avail, removed)
    key = next((ch.key for ch in chapters if ch.key == node_id), None)
    if key is None:
        key = next((ch.key for ch in chapters for r in ch.rows if r.id == node_id), None)
        if key is None:
            raise KeyError(node_id)
        out = opened(doc, avail, key, removed=removed)
        ch, k = find(out, node_id)
        node = ch["children"][k]
    else:                                                  # Kapitel: seine Zeilen bleiben, wie sie sind (auch „auto“)
        out = copy.deepcopy(doc)
        node = _chapter_node(out, key)
        if node is None:
            out = opened(doc, avail, key, removed=removed)
            node = _chapter_node(out, key)
    for k, v in props.items():
        if v is None or k == "on" and v:
            node.pop(k, None)
        else:
            node[k] = v
    return out


def set_choice(doc, part, vals):
    """Bildstil, SI-Form oder Datenregeln („style“, „form“, „rules“) in das Dokument kopieren; None: keine Wahl."""
    if part not in PRE.PARTS:
        raise KeyError(part)
    out = copy.deepcopy(check(doc))
    if vals is None:
        out.pop(part, None)
    else:
        out[part] = PRE.clean(part, vals)
    return out


def add_text(doc, avail, key, index, html="", style="", removed=()):
    """Eigenen Text (oder Überschrift) einfügen -> (Dokument, Kennung)."""
    out = opened(doc, avail, key, removed=removed)
    node = {"kind": "text", "id": "t" + uuid.uuid4().hex[:8], "html": html, **({"style": style} if style else {})}
    to = _chapter_node(out, key)["children"]
    to.insert(max(0, min(len(to), index)), node)
    return out, node["id"]


def add_chapter(doc, title, index=None):
    """Eigenes Kapitel -> (Dokument, Schlüssel)."""
    out = copy.deepcopy(check(doc))
    key = "own:" + uuid.uuid4().hex[:8]
    k = len(out["nodes"]) if index is None else max(0, min(len(out["nodes"]), index))
    out["nodes"].insert(k, {"kind": "chapter", "key": key, "title": title, "children": []})
    return out, key


def remove(doc, node_id, avail=()):
    """Text, Tafel oder ein Element, das es nicht mehr gibt, aus dem Dokument nehmen; leeres eigenes Kapitel ebenso.
    Vorhandene Elemente werden abgewählt, nie entfernt (sie kämen als „neu“ zurück)."""
    if any(i.ref == node_id for i in avail):
        raise ValueError(node_id)
    out = copy.deepcopy(check(doc))
    ch, k = find(out, node_id)
    if ch is not None:
        del ch["children"][k]
        return out
    node = _chapter_node(out, node_id)
    if node is None or not node_id.startswith("own:") or node.get("children"):
        raise KeyError(node_id)
    out["nodes"].remove(node)
    return out


def rename_entry(doc, old, new):
    """Gesamt-SI: Verweise einer Verbindung auf ihren neuen Eintrag im Projekt umstellen -> neues Dokument."""
    out = copy.deepcopy(doc)
    fix = lambda r: new + r[len(old):] if r.startswith(old + SEP) else r                  # noqa: E731
    for n in out["nodes"]:
        for c in n.get("children") or []:
            if c.get("kind") == "item":
                c["ref"] = fix(c["ref"])
            elif c.get("kind") == "plate":
                c["items"] = [fix(r) for r in c.get("items") or []]
            elif c.get("kind") == "auto" and c.get("of") == old:
                c["of"] = new
    return out


def entries(doc):
    """Einträge der Verbindungen, die das Dokument nennt."""
    return {e for n in doc["nodes"] for c in n.get("children") or []
            for e in ([entry_of(r) for r in _refs(c)] + ([c["of"]] if c.get("kind") == "auto" and c.get("of") != "*" else [])) if e}
