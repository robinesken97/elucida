"""
elucida/app/si_preview.py - schematische Vorschau der SI: Seiten in richtiger Reihenfolge, Größe und Aufteilung, Lage geschätzt.

`fill` gibt jedem Element Blöcke: die zuletzt erzeugten (`si_doc.real`), sonst Ersatz aus dem Zustand (vorhandenes Bild oder leerer
Rahmen, Text als graue Zeilen). Nichts wird dafür gezeichnet und kein Tab gebaut. Danach setzt `document.compile_single` die Blöcke wie
beim Export, `pages` verteilt sie auf Seiten, `Preview` malt sie.
"""
from __future__ import annotations

import contextlib
import html
import re
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImageReader, QPen, QTextDocument
from PySide6.QtWidgets import QScrollArea, QWidget

from elucida.app import outputs as C
from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.si import flow as FLOW
from elucida.si import items as ITEMS
from elucida.si import lines as SI

PAGE_W, PAGE_H = 21.0, 29.7                                # A4, cm
TOP, LEFT, BODY_W = 2.5, 2.5, 16.0
BODY_H = SI.PAGE_BODY_CM
COL_GAP = 1.0
ROW_H = 0.5                                                # Tabellenzeile
BLANK = "\u00a0"                                           # Text, dessen Wortlaut noch nicht bekannt ist: nur seine Länge zählt


# -- Blöcke für Elemente, die noch nicht erzeugt sind ---------------------------------------------------------------------------
def _png_cm(path, limit=BODY_W):
    """Größe [cm] einer eigenen PNG (Exporte und SI-Bilder haben 600 dpi), höchstens Satzspiegel; ein kleines Vorschaubild nennt nur
    das Seitenverhältnis."""
    s = QImageReader(str(path)).size()
    if not s.isValid() or not s.width():
        return None
    w = limit if "thumbs" in Path(path).parts else min(limit, s.width() / 600 * 2.54)
    return w, w * s.height() / s.width()


class Ctx:
    """Eine Verbindung für die Vorschau: ihr Zustand und Ordner. main: nur bei der offenen Verbindung (Unterschriften gebauter Tabs)."""

    def __init__(self, state, folder, settings, procedures=(), main=None):
        self.state, self.folder, self.settings, self.procedures, self.main = state, folder, settings, procedures, main
        self.title = ITEMS.title_of(state.get("syn"), state.get("compound"), folder)

    def st(self, key):
        return self.state.get(key) or {}


def pictures(ctx, tab_page=None):
    """{Verweis: [Bildpfad]} vorhandener Bilder einer Verbindung: SI-Bilder des letzten Exports, sonst Abbildungen aus figures/.
    tab_page: der Tab „Export“ der offenen Verbindung (kennt die Dateien seiner Karten)."""
    if not ctx.folder:
        return {}
    si = Path(ctx.folder) / PRJ.WORK / "si"
    here = {p.stem: p for p in si.glob("*.png")} if si.is_dir() else {}
    name = core.safe_name(ctx.title)
    state, out = ctx.state, {}
    ends = {"irms:main": ("irms",), "hrms:main": ("hrms", "hrms_report"), "overlay:spectra": ("overlay",), "cv:main": ("cv",),
            "uvkin:main": ("uvkin", "uvkin_titr", "uvkin_titr_trace"), "fluo:spectra": ("fluorescence",),
            "fluo:decay": ("fluorescence_decay",), "sec:main": ("sec",), "hcell:main": ("hcell",), "epr:spectra": ("epr",),
            "epr:hfc": ("epr_hfc",), "epr:spin": ("epr_spin",), "dft:profile": ("dft_profile",), "dft:irc": ("dft_IRC",),
            "dft:nics": ("dft_NICS", "dft_NICS3D"), "dft:acid": ("dft_ACID",)}
    for ref, es in ends.items():
        out[ref] = [here[f"{name}_{e}"] for e in es if f"{name}_{e}" in here]
    if (state.get("uvkin") or {}).get("view") == "titr":
        out["uvkin:main"] = [p for p in out["uvkin:main"] if "_titr" in p.stem] or out["uvkin:main"]
    else:
        out["uvkin:main"] = out["uvkin:main"][:1]
    series = list((state.get("eps") or {}).get("series") or {})
    for s in series:
        stem = f"{name}_epsilon" + (f"_{core.safe_name(s)}" if len(series) > 1 else "")
        out["eps:fig/" + s] = [here[stem]] if stem in here else []
    out["dft:orbitals"] = sorted(p for s, p in here.items() if s.startswith(f"{name}_dft_orbitals"))
    out["overlay:nto"] = sorted(p for s, p in here.items() if s.startswith(f"{name}_NTO_"))
    for e in (state.get("xray") or {}).get("entries") or []:
        f = core.safe_name(e.get("name") or e.get("block") or "")
        for what, end in (("structure", "xray"), ("packing", "packing"), ("pxrd", "pxrd")):
            out[f"xray:{what}/{e.get('uid')}"] = [here[f"{f}_{end}"]] if f"{f}_{end}" in here else []
    for e in (state.get("other") or {}).get("entries") or []:
        f = Path(e.get("file") or "")
        out[f"other:{e.get('uid')}"] = [f] if f.suffix.lower() == ".png" and f.exists() else []
    out["nmr:spectra"] = [f for f in (Path(s.get("file") or "") for s in (state.get("nmr") or {}).get("spectra") or [])]
    if tab_page is not None:                               # neueres Bild aus figures/ gewinnt
        for ref in [r for r in out if not r.startswith(("nmr:", "other:"))]:
            c = ITEMS.card(state, ref)
            if c is None:
                continue
            hit = next(((i, pred) for i, _l, _n, pred, pid in tab_page._items(c[0]) if pid == c[1]), None)
            path = tab_page.thumb(c[0], *hit) if hit else None
            if path is not None and (not out[ref] or path.stat().st_mtime > out[ref][0].stat().st_mtime) and len(out[ref]) < 2:
                out[ref] = [path]
    return out


def _para(chars):
    return ("char", BLANK * chars)


def stand_in(ctx, it, pics):
    """Ersatzblöcke eines Elements: richtige Art und ungefähre Größe, ohne erfundenen Inhalt."""
    ref, tab = it.ref, ITEMS.tab_of(it.ref)
    cap = ("figcap", _caption(ctx, ref, tab) or BLANK * 140)
    if it.kind == "figure" or ref.startswith("xray:structure/"):
        n = 1
        if ref == "nmr:spectra":
            n = max(1, len(ctx.st("nmr").get("spectra") or []))
        elif ref == "overlay:nto":
            n = max(1, len((ctx.st("overlay").get("nto") or {}).get("items") or []))
        have = list(pics.get(ref) or [])
        out = []
        for k in range(max(n, len(have)) if have else n):
            path = have[k] if k < len(have) else None
            if ref == "nmr:spectra":
                w, h = 16.0, 11.0
            elif tab == "other" and path is not None:
                from elucida.tabs.other import natural_cm
                w, h = natural_cm(path)
                w, h = min(w, BODY_W), h * min(1.0, BODY_W / w)
            else:
                w, h = (path is not None and _png_cm(path)) or (16.0, 11.0)
            if ref == "dft:orbitals" and path is not None:     # geteilte Tafel: Folgeteile tragen dieselbe Nummer
                out += [("image", str(path), w, h, None, None, True), ("figcont", BLANK * 30) if re.search(r"_part\d+$", Path(path).stem) else cap]
                continue
            out += [("image", str(path or ""), w, h, None), cap]
        if ref.startswith("xray:structure/"):
            out += [("tabcap", BLANK * 40, ""), ("params", [""] * 4, [[""] * 4] * 8)]
        return out
    if ref == "syn:text":
        proc = (ctx.st("syn").get("proc") or "").strip()
        return [("synthesis", ctx.title)] + ([("image", _scheme(ctx), 13.0, 3.4, None)] if ctx.st("syn").get("scheme") else []) + \
            ([("char", proc)] if proc else [])
    if tab == "setup":
        key = next((k for k, v in {"fluorescence": "fluo"}.items() if v == ref[6:]), ref[6:])
        return [("char", SI.chem_html(str(ctx.settings.value("si_setup/" + key, "") or "")))]
    if ref == "syn:gp":
        from elucida.si import publication_si as PSI
        return next((PSI.procedure_blocks(x) for x in ctx.procedures if x["key"] == ctx.st("syn").get("gp")), None) or [_para(700)]
    if ref == "compound:data":
        main = ctx.main
        if main is not None and all(main._built(k) for k in ("nmr", "irms", "hrms")):       # steht schon in den Tabs
            with contextlib.suppress(Exception):
                got = SI.join_lines([(a, b) for _k, a, b in main.si_char_parts(main.compound or {})[0]])[1]
                return [("char", got)] if got else [_para(200)]
        return [_para(900)]
    if tab == "methods" or tab == "syn":
        return [_para(700)]
    if ref == "xray:crystal":
        return [("tabcap", BLANK * 50, ""), ("crystal", ["", ""], [["", ""]] * 24)]
    if ref == "dft:calc":
        es = ctx.st("dft").get("entries") or []
        return [b for e in es for b in (("heading", e.get("name") or Path(e.get("file") or "").stem), ("mono", [""] * 34))]
    return [("tabcap", BLANK * 50, ""), ("params", [""] * 4, [[""] * 4] * 10)]


def _caption(ctx, ref, tab):
    """Unterschrift, die ohne Zeichnen feststeht: „Weitere“ aus dem Zustand, sonst aus einem schon gebauten Tab; „“ = unbekannt."""
    if tab == "other":
        return html.escape((ITEMS._entry(ctx.state, "other", ref[6:]) or {}).get("caption") or "")
    main = ctx.main
    if main is not None and ref.endswith((":main", ":spectra")) and tab not in ("nmr", "uvkin") and main._built(tab):
        t = getattr(main, main._tab_spec(tab)[0])
        if getattr(t, "F", None) is not None:
            with contextlib.suppress(Exception):           # nur Anzeige: der Export meldet, was fehlt
                return t.si_caption(ctx.title)
    return ""


def _scheme(ctx):
    f = Path(ctx.st("syn").get("scheme") or "")
    si = Path(ctx.folder or ".") / PRJ.WORK / "si"
    p = next((x for x in (si / f"{f.stem}_scheme.png", f.with_suffix(".png"), f.with_suffix(".svg")) if f.name and x.exists()), None)
    return str(p) if p else ""


def fill(ctx, avail, real, pics):
    """Elemente mit Blöcken für die Vorschau -> ([Item], Menge der Verweise mit echten Blöcken)."""
    out, known = [], set()
    for it in avail:
        r = real.get(it.ref)
        if r is not None:
            known.add(it.ref)
            out.append(replace(r, on=it.on, title=it.title))         # Name in der jetzigen Sprache
        else:
            out.append(replace(it, blocks=stand_in(ctx, it, pics) if it.on else None,
                               lead=[("columns", 2)] if it.ref == "dft:calc" else [("columns", 1)] if it.ref == "dft:tables" else []))
    have = {i.ref for i in out}                            # erzeugt, aber im Zustand nicht zu sehen (`document.merge`)
    return out + [i for r, i in real.items() if r not in have], known


# -- Seiten --------------------------------------------------------------------------------------------------------------------------------
@dataclass
class Box:
    kind: str                                              # image | text | head | cap | table
    x: float
    y: float
    w: float
    h: float
    ref: str
    text: str = ""
    path: str = ""
    n: int = 0                                             # Nummer der Abbildung bzw. Tabelle
    rows: int = 0
    table: bool = False                                    # Unterschrift einer Tabelle


def _height(b, cols):
    """Geschätzte Höhe eines Blocks [cm] wie bei der Seitenaufteilung (`lines._text_cm`)."""
    k, x = b[0], b[1] if len(b) > 1 else ""
    if k == "gap":
        return SI.LINE_CM
    if k in FLOW.HEADS + FLOW.TABLES + SI.CAPS + ("char", "text", "tabcap", "note", "mono") and not (k == "tabcap" and len(b) < 2):
        return FLOW.height(b, cols)
    if k in ("heading", "synthesis", "section", "subsection"):
        return SI.HEADING_CM * (0.7 if cols > 1 else 1.0)
    if k in ("params", "crystal", "coords", "energies"):
        return (len(b[2]) + 1) * ROW_H * (0.75 if cols > 1 else 1.0) + 0.4
    if k == "mono":
        return max(1, len(x)) * 0.3
    if k == "fields":
        return 0.6
    size = 0.62 if cols > 1 or k == "note" else 1.0
    plain = re.sub(r"<[^>]+>", "", x if isinstance(x, str) else "")
    per = max(20, int(SI.TEXT_W / 567 / SI.CHAR_CM / cols / (size if size < 1 else 1.0)))
    return -(-(len(plain) + (12 if k in ("figcap", "figcont", "tabcap") else 0)) // per) * SI.LINE_CM * size + (0.63 if k in SI.CAPS else 0.35)


KIND = {"figcap": "cap", "figcont": "cap", "tabcap": "cap", "heading": "head", "synthesis": "head", "part": "head", "section": "head", "subsection": "head", "params": "table", "crystal": "table",
        "coords": "table", "energies": "table", "mono": "text", "fields": "text"}


def pages(blocks):
    """Blöcke auf Seiten verteilen -> [[Box]] (cm, Ursprung = Seitenecke)."""
    out, cur, y, ref, nf, nt, i = [[]], 1, 0.0, "", 0, 0, 0

    def new():
        out.append([])
        return 0.0
    n = len(blocks)
    while i < n:
        b = blocks[i]
        k = b[0]
        if len(b) > 1 and getattr(b[1], "ref", ""):
            ref = b[1].ref
        if k == "columns":
            cur = b[1]
            i += 1
            if cur > 1:                                    # zweispaltiger Teil: bis zum nächsten Wechsel sammeln und ausgleichen
                j = next((j for j in range(i, n) if blocks[j][0] == "columns"), n)
                y, ref = _two_columns(out, blocks[i:j], y, ref)
                i = j
                if i < n:
                    cur = blocks[i][1]
            continue
        if k == "pagebreak":
            y = new() if y else y
            i += 1
            continue
        if k == "image":
            w, h = min(b[2] or 16.0, BODY_W), b[3] or 11.0
            h = h * w / (b[2] or 16.0)
            cap = blocks[i + 1] if i + 1 < n and blocks[i + 1][0] in SI.CAPS else None
            need = h + (_height(cap, 1) if cap else 0.3)
            if y and y + need > BODY_H + 0.05:
                y = new()
            out[-1].append(Box("image", LEFT + (BODY_W - w) / 2, TOP + y, w, h, ref, path=str(b[1])))
            y += h + 0.21
            i += 1
            continue
        if k == "gap":
            y += SI.LINE_CM if y else 0.0
            i += 1
            continue
        if k == "toc" and any(x[0] == "part" for x in blocks):       # SI einer Verbindung: der Text folgt auf derselben Seite
            es = b[1] if len(b) > 1 else []
            out[-1].append(Box("head", LEFT, TOP, BODY_W, 1.0, "", "Table of Contents"))
            out[-1] += [Box("text", LEFT, TOP + 1.4 + 0.63 * j, BODY_W, 0.6, "", f"{t} … S{p}") for j, (t, p, _l) in enumerate(es)]
            y = 1.4 + 0.63 * len(es)
            i += 1
            continue
        if k in ("title", "toc"):                          # Titelseite, Inhaltsverzeichnis: je eine Seite
            y = new() if out[-1] else y
            if k == "title":
                out[-1].append(Box("head", LEFT, TOP + 5.0, BODY_W, 1.6, "", b[1]))
                out[-1].append(Box("text", LEFT, TOP + 7.0, BODY_W, 1.4, "", b[2] or BLANK * 80))
            else:
                out[-1].append(Box("head", LEFT, TOP, BODY_W, 1.4, "", "Table of Contents"))
                out[-1].append(Box("text", LEFT, TOP + 1.8, BODY_W, 9.0, "", BLANK))
            y = new()
            i += 1
            continue
        if k == "section" and out[-1]:                     # jedes Kapitel beginnt auf einer neuen Seite
            y = new()
        h = _height(b, 1)
        num = 0
        if k == "figcap":
            nf += 1
            num = nf
        elif k == "figcont":
            num = nf
        elif k == "tabcap":
            nt += 1
            num = nt
        if k in ("part", "section", "subsection"):
            ref = ""                                       # Überschrift gehört keiner Zeile
        keep = h + (1.5 if k in ("part", "heading", "synthesis", "tabcap") else 0.0)       # Überschrift nie allein am Seitenende
        if y and y + min(keep, 2.0) > BODY_H:
            y = new()
        text = b[1] if isinstance(b[1] if len(b) > 1 else None, str) else ""
        text = "Synthesis of " + text if k == "synthesis" else text          # wie `lines.write_docx`
        rows = len(b[2]) + 1 if KIND.get(k) == "table" else 0
        while h > 0:                                       # Text und Tabellen laufen über die Seite weiter
            part = min(h, BODY_H - y)
            out[-1].append(Box(KIND.get(k, "text"), LEFT, TOP + y, BODY_W, part, ref, text, n=num, table=k == "tabcap",
                               rows=rows and max(1, round(rows * part / h))))
            y, h = y + part, h - part
            if h > 0.05:
                y, text = new(), ""
            else:
                break
        i += 1
    return [p for p in out if p] or [[]]


def _two_columns(out, blocks, y, ref):
    """Zweispaltiger Teil: Höhe auf beide Spalten verteilt, wie Word am Abschnittsende ausgleicht. -> (y danach, Verweis)"""
    w = (BODY_W - COL_GAP) / 2
    todo = []
    for b in blocks:
        if len(b) > 1 and getattr(b[1], "ref", ""):
            ref = b[1].ref
        if b[0] in ("pagebreak", "columns"):
            continue
        h = min(b[2] or w, w) * (b[3] or 1) / (b[2] or 1) + 0.2 if b[0] == "image" else _height(b, 2)
        todo.append([b, h, ref])
    while todo:
        room, total = BODY_H - y, sum(h for _b, h, _r in todo)
        if room < 2.0:
            out.append([])
            y = 0.0
            continue
        lim, low = min(room, total / 2 + 0.5), y
        for c in range(2):
            yy = 0.0
            while todo:
                b, h, r = todo[0]
                part = h
                if yy + h > lim:
                    if b[0] == "image" and yy or lim - yy < 0.6:
                        break
                    part = min(h, lim - yy) if b[0] != "image" else h
                x = LEFT + c * (w + COL_GAP)
                text = b[1] if len(b) > 1 and isinstance(b[1], str) else ""
                out[-1].append(Box("image" if b[0] == "image" else KIND.get(b[0], "text"), x, TOP + y + yy, w, part - (0.2 if b[0] == "image" else 0),
                                   r, text, path=text if b[0] == "image" else "", rows=len(b[2]) + 1 if KIND.get(b[0]) == "table" else 0))
                yy += part
                if h - part > 0.05:
                    todo[0][1] = h - part
                    break
                todo.pop(0)
            low = max(low, y + yy)
        if todo:
            out.append([])
            y = 0.0
        else:
            y = low + 0.3
    return y, ref


def labels_of(doc):
    """(Abbildung, Tabelle) vor der Nummer, wie sie die SI-Form des Dokuments vorgibt."""
    return SI.NAMINGS.get((doc.get("form") or {}).get("naming"), SI.labels())


def numbers(blocks):
    """{Verweis: ([Nummern der Abbildungen], [der Tabellen])} in der Reihenfolge der Datei."""
    out, nf, nt, ref = {}, 0, 0, ""
    for b in blocks:
        if len(b) > 1 and getattr(b[1], "ref", ""):
            ref = b[1].ref
        if b[0] == "figcap":
            nf += 1
            out.setdefault(ref, ([], []))[0].append(nf)
        elif b[0] == "tabcap":
            nt += 1
            out.setdefault(ref, ([], []))[1].append(nt)
    return out


def paper(role, over=None, t=1.0):
    """Farbe auf der Seite: immer die des hellen Designs, denn Word schreibt auf weißes Papier (dunkler Canvas ist nur Anzeige)."""
    a = QColor("#FFFFFF" if over is None else STYLE.COLORS["light"][over])
    b = QColor(STYLE.COLORS["light"][role])
    return QColor(*(round(x + (y - x) * t) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


# -- Zeichnen -----------------------------------------------------------------------------------------------------------------------------------
_IMAGES = {}                                               # (Pfad, Änderungszeit, Breitenstufe) -> QImage


class _Paper(QWidget):
    """Alle Seiten untereinander."""
    GAP = 16

    def __init__(self, view):
        super().__init__()
        self.view, self.pages, self.sel, self.want, self.at = view, [], "", [], None
        self.setMouseTracking(True)
        self.timer = QTimer(self, singleShot=True, interval=0, timeout=self._load)
        self.setAccessibleName(T("si_prev"))

    def scale(self):
        return (self.width() - 2 * P.BLEED) / PAGE_W

    def heightForWidth(self, w):
        s = (w - 2 * P.BLEED) / PAGE_W
        return round(len(self.pages) * (PAGE_H * s + self.GAP))

    def fit(self):
        self.setFixedHeight(max(10, self.heightForWidth(self.width())))

    def resizeEvent(self, ev):
        """Andere Breite: dieselbe Stelle bleibt oben stehen."""
        super().resizeEvent(ev)
        old, new = ev.oldSize().width(), ev.size().width()
        if old != new:
            sb = self.view.verticalScrollBar()
            if self.at is None:                            # mehrere Größen nacheinander: es zählt die Stelle vor der ersten
                self.at = sb.value() / max(1, self.heightForWidth(old)) if old > 2 * P.BLEED else 0.0
                QTimer.singleShot(0, self, self._back)
            self.fit()

    def _back(self):
        at, self.at = self.at, None
        self.view.verticalScrollBar().setValue(round(at * self.height()))
        self.view.select(self.sel)                         # die gewählte Zeile gewinnt
        self.view.moved.emit(self.view.page())

    def top(self, i):
        return i * (PAGE_H * self.scale() + self.GAP)

    def rect_of(self, i, b):
        s = self.scale()
        return QRectF(P.BLEED + b.x * s, self.top(i) + b.y * s, b.w * s, b.h * s)

    def boxes(self, ref):
        return [(i, b) for i, p in enumerate(self.pages) for b in p if b.ref == ref]

    def hit(self, pos):
        return next((b for i, p in enumerate(self.pages) for b in p if b.ref and self.rect_of(i, b).adjusted(-4, -3, 4, 3).contains(pos)), None)

    def mousePressEvent(self, ev):
        b = self.hit(ev.position()) if ev.button() == Qt.LeftButton else None
        self.view.picked.emit(b.ref if b else "")

    def mouseMoveEvent(self, ev):
        b = self.hit(ev.position())
        self.setCursor(Qt.PointingHandCursor if b else Qt.ArrowCursor)

    # -- Bilder einzeln laden: große PNG brauchen bis zu 100 ms
    def image(self, path, w):
        try:
            key = (path, Path(path).stat().st_mtime_ns, max(1, round(w / 160)))
        except OSError:
            return None
        if key not in _IMAGES and key not in self.want:
            self.want.append(key)
            self.timer.start()
        return _IMAGES.get(key)

    def _load(self):
        if not self.want:
            return
        key = self.want.pop(0)
        if len(_IMAGES) > 150:
            _IMAGES.clear()
        r = QImageReader(key[0])
        s = r.size()
        if s.isValid() and s.width():
            w = round(key[2] * 160 * self.devicePixelRatioF() * 1.3)
            if w < s.width() or r.format() == b"svg":
                r.setScaledSize(QSize(w, max(1, round(s.height() * w / s.width()))))
        im = r.read()
        _IMAGES[key] = None if im.isNull() else im
        self.update()
        if self.want:
            self.timer.start()

    def paintEvent(self, ev):
        c, p, s = STYLE.colors(), P._painter(self), self.scale()
        ink = paper("text")
        area = QRectF(ev.rect())
        for i, page in enumerate(self.pages):
            sheet = QRectF(P.BLEED, self.top(i), PAGE_W * s, PAGE_H * s)
            if not sheet.adjusted(-8, -8, 8, 8).intersects(area):
                continue
            p.setPen(QPen(QColor(c["border_strong"]), 1))
            p.setBrush(QColor("#FFFFFF"))
            p.drawRoundedRect(sheet.adjusted(0.5, 0.5, -0.5, -0.5), 3, 3)
            p.setPen(paper("text2"))
            p.setFont(C.font(self, 11))
            p.drawText(sheet.adjusted(0, 0, -10, -6), Qt.AlignRight | Qt.AlignBottom, str(i + 1))
            for r in self.marked(i, page, s):              # gewählte Zeile: Fläche ringsum größer als ihr Inhalt
                p.setPen(Qt.NoPen)
                p.setBrush(paper("accent", t=0.18))
                p.drawRoundedRect(r, 7, 7)
            for b in page:
                r = self.rect_of(i, b)
                if r.adjusted(-8, -8, 8, 8).intersects(area):
                    getattr(self, "_" + b.kind)(p, b, r, s, ink)

    def marked(self, i, page, s):
        """Flächen der gewählten Zeile: um das, was wirklich zu sehen ist (die Kästen enthalten den Absatzabstand), und nie bis an den Nachbarn."""
        mine = [self.rect_of(i, b) for b in page if b.ref and b.ref == self.sel]
        if not mine:
            return []
        body = [(b.ref == self.sel, self.rect_of(i, b), self._solid(b, self.rect_of(i, b), s)) for b in page]
        out = []
        for g in _joined(mine):
            r = QRectF()
            for own, box, solid in body:
                r = r.united(solid) if own and g.contains(box.center()) else r
            near = [x for own, _box, x in body if not own and x.left() < r.right() and x.right() > r.left()]
            up = min([r.top() - x.bottom() for x in near if x.center().y() < r.top()], default=99)
            low = min([x.top() - r.bottom() for x in near if x.center().y() > r.bottom()], default=99)
            out.append(r.adjusted(-P.BLEED, -max(0.0, min(7.0, 0.55 * up)), P.BLEED, max(0.0, min(7.0, 0.55 * low))))
        return out

    def _solid(self, b, r, s):
        """Der sichtbare Inhalt eines Kastens."""
        if b.kind == "head":
            h = QFontMetricsF(self.word(max(8, 0.39 * s), True)).height()
            return QRectF(r.x(), r.center().y() - h / 2, r.width(), h)
        if b.kind in ("text", "cap"):
            if 0.39 * s >= 7.5 and b.text.strip(BLANK + " "):
                h = self._doc(self._numbered(b) if b.kind == "cap" else b.text, r.width(), s).size().height()
                return QRectF(r.x(), r.y() + 0.12 * s, r.width(), min(h, r.height() + 0.23 * s))
            y, h = r.y() + 0.1 * s, r.height() - 0.1 * s   # graue Zeilen (`_bars`)
            step = h / max(1, round(h / max(4.0, SI.LINE_CM * s)))
            top = y if b.kind == "cap" else y + 0.32 * step
            return QRectF(r.x(), top, r.width(), r.y() + r.height() - 0.68 * step + 0.2 * s - top)
        return r

    def _doc(self, text, width, s, color="#000000"):
        d = QTextDocument()
        d.setDocumentMargin(0)
        d.setDefaultFont(self.word(0.39 * s))              # 11 pt
        d.setHtml(f"<p style='color:{color}; line-height:128%; margin:0'>{text}</p>")
        d.setTextWidth(width)
        return d

    def _number(self, b):
        """„Figure S3:“; die Nummer nur, wenn alles davor schon einmal erzeugt ist."""
        return self.view.labels[1 if b.table else 0] + (str(b.n) if b.n and self.view.sure(b) else "…") + ":"

    def _numbered(self, b):
        return f"<b>{html.escape(self._number(b))}</b> {b.text}"

    def word(self, px, bold=False):
        """Schrift, die auch in der Word-Datei steht (Karte „Ganzes Dokument“)."""
        f = QFont(self.view.family)
        f.setPixelSize(max(1, round(px)))
        f.setBold(bold)
        return f

    def _image(self, p, b, r, _s, _ink):
        im = self.image(b.path, r.width()) if b.path else None
        if im is not None:
            pm = C.scaled(im, max(1, round(r.width())), max(1, round(r.height())), self.devicePixelRatioF(), False)
            z = pm.deviceIndependentSize()
            p.save()                                       # Bildgrund wie Papier: eine Hervorhebung daneben bleibt ganz
            p.setCompositionMode(p.CompositionMode.CompositionMode_Multiply)
            p.drawPixmap(round(r.x() + (r.width() - z.width()) / 2), round(r.y() + (r.height() - z.height()) / 2), pm)
            p.restore()
            return
        pen = QPen(paper("control"), 1, Qt.DashLine)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 6, 6)
        p.setPen(paper("text2"))
        p.setFont(C.font(self, 12))
        p.drawText(r.adjusted(8, 4, -8, -4), Qt.AlignCenter | Qt.TextWordWrap, self.view.name_of(b.ref))

    def _bars(self, p, r, s, first=0.0):
        """Text, dessen Wortlaut hier nicht zu lesen ist: graue Zeilen."""
        c, line = paper("border_strong", t=0.62), max(4.0, SI.LINE_CM * s)
        n = max(1, round(r.height() / line))
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for k in range(n):
            y = r.y() + (k + 0.32) * r.height() / n
            x0 = first if k == 0 else 0.0
            w = r.width() * (0.62 if k == n - 1 and n > 1 else 1.0) - x0
            p.drawRoundedRect(QRectF(r.x() + x0, y, max(6.0, w), max(1.6, 0.2 * s)), 1, 1)

    def _text(self, p, b, r, s, ink):
        if 0.39 * s < 7.5 or not b.text.strip(BLANK + " "):
            return self._bars(p, r.adjusted(0, 0.1 * s, 0, 0), s)
        d = self._doc(b.text, r.width(), s, ink.name())
        p.save()
        p.setClipRect(r.adjusted(-2, 0, 2, 0.35 * s))
        p.translate(r.x(), r.y() + 0.12 * s)
        d.drawContents(p)
        p.restore()

    def _head(self, p, b, r, s, ink):
        f = self.word(max(8, 0.39 * s), True)
        p.setFont(f)
        p.setPen(ink)
        text = html.unescape(re.sub(r"<[^>]+>", "", b.text))
        text = p.fontMetrics().elidedText(text, Qt.ElideRight, round(r.width()))
        p.drawText(r, Qt.AlignLeft | Qt.AlignVCenter, text)

    def _cap(self, p, b, r, s, ink):
        """„Figure S3:“ fett, danach der Text."""
        head = self._number(b)
        if b.text.strip(BLANK + " ") and 0.39 * s >= 7.5:
            return self._text(p, replace(b, text=self._numbered(b)), r, s, ink)
        p.setFont(self.word(max(8, 0.39 * s), True))
        p.setPen(ink)
        w = p.fontMetrics().horizontalAdvance(head) + 6
        p.drawText(QRectF(r.x(), r.y() + 0.1 * s, w + 20, min(r.height(), SI.LINE_CM * s)), Qt.AlignLeft | Qt.AlignVCenter, head)
        self._bars(p, r.adjusted(0, 0.1 * s, 0, 0), s, w)

    def _table(self, p, b, r, s, _ink):
        c = paper("border_strong", t=0.62)
        n = max(1, b.rows)
        h = min(r.height() / (n + 0.4), 0.6 * s)
        for k in range(n + 1):
            y = r.y() + k * h
            p.setPen(QPen(c, 1.4 if k in (0, 1, n) else 0.5))
            p.drawLine(QRectF(r.x(), y, r.width(), 0).topLeft(), QRectF(r.x(), y, r.width(), 0).topRight())
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for k in range(n):
            for j in range(4):
                p.drawRoundedRect(QRectF(r.x() + r.width() * (0.02 + 0.25 * j), r.y() + (k + 0.36) * h, r.width() * 0.13, max(1.4, 0.16 * s)), 1, 1)


def _joined(rects):
    """Untereinanderliegende Rechtecke einer Zeile zu einer Fläche zusammenfassen."""
    out = []
    for r in rects:
        if out and abs(out[-1].center().x() - r.center().x()) < 0.35 * max(out[-1].width(), r.width()) and r.top() - out[-1].bottom() < 26:
            out[-1] = out[-1].united(r)
        else:
            out.append(QRectF(r))
    return out


class Preview(QScrollArea):
    """Rollende Vorschau; ein Klick wählt die Zeile des Elements (`picked`, „“ = daneben)."""
    picked = Signal(str)
    moved = Signal(int)                                    # oberste sichtbare Seite

    def __init__(self):
        super().__init__()
        self.paper, self.names, self.unsure, self.labels, self.family = _Paper(self), {}, None, SI.labels(), "Arial"
        self.setWidget(self.paper)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.viewport().setAutoFillBackground(False)
        self.paper.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.NoFocus)
        self.verticalScrollBar().valueChanged.connect(lambda *_: self.moved.emit(self.page()))

    def show_blocks(self, blocks, known, names):
        """known: Verweise mit echten Blöcken; ab dem ersten ohne sind die Nummern unsicher."""
        self.names = names
        self.paper.pages = pages(blocks)
        nums = [(n, ref) for ref, (figs, _tabs) in numbers(blocks).items() for n in figs if ref not in known]
        self.unsure = min(nums)[0] if nums else None
        self.paper.fit()
        self.paper.update()
        self.moved.emit(self.page())

    def sure(self, box):
        """Nummer sicher? Tabellen erst, wenn alles erzeugt ist."""
        return self.unsure is None or not box.table and box.n < self.unsure

    def name_of(self, ref):
        return self.names.get(ref, "")

    def count(self):
        return len(self.paper.pages)

    def page(self):
        step = PAGE_H * self.paper.scale() + self.paper.GAP
        y = self.verticalScrollBar().value() + self.viewport().height() * 0.4
        return max(1, min(self.count(), int(y // step) + 1)) if step > 0 else 1

    def select(self, ref, reveal=True, show=""):
        """Zeile hervorheben und zeigen; show: statt ihrer ein anderes Element zeigen (Kapitel: sein erstes)."""
        self.paper.sel = ref or ""
        self.paper.update()
        hit = self.paper.boxes(show or ref)[:1] if ref and reveal else []
        for i, b in hit:
            r = self.paper.rect_of(i, b).toRect()
            v = QRect(0, self.verticalScrollBar().value(), 10, self.viewport().height())
            if r.top() < v.top() or r.bottom() > v.bottom():
                self.verticalScrollBar().setValue(max(0, r.top() - 40))
