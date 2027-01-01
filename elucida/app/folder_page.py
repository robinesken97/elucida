"""Seite „Projekt aus einem Ordner“ / „Mehrere Dateien laden“ (Platz 3 im Hauptfenster): lesen, Vorschlag prüfen, anlegen. Links
die Liste der Messungen nach Verbindungen, rechts Karten wie in den Tabs: Ziel, Auswahl, Hinweise. Was erkannt und wohin
zugeordnet wird, steht in `folder_import`, das Anlegen in `folder_load`; hier wird nichts geraten und nichts geladen."""
from __future__ import annotations

import html
import re
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QAbstractListModel, QItemSelection, QItemSelectionModel, QMimeData, QModelIndex, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPen
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QLabel, QListView, QProgressBar, QStackedWidget, QStyle,
                               QStyledItemDelegate, QVBoxLayout, QWidget)

from elucida.app import folder_import as FI
from elucida.app import folder_load as FL
from elucida.app import folder_names as FN
from elucida.app import jobs as JOBS
from elucida.app import outputs as C
from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import publication as PUB
from elucida.app import style as STYLE
from elucida.app import welcome as WEL
from elucida.app.i18n import T
from elucida.core import orbitals as ORB

IN = STYLE.COL_PAD
HEAD_H, ROW_H, ROW_2 = 36, 31, 50                              # Kopf einer Verbindung, Zeile, Zeile eines Vorschlags
W_BOX, W_KIND, W_TAB, WIDE = 44, 226, 96, 930                 # feste Spalten der Tabelle; ab WIDE ist Platz für den Ordner
UNIT = Qt.UserRole + 1
FIELD_W = P.WIDE_W
SIDE_BAR = 10                                                 # Platz für den Rollbalken neben den Karten
NEW = "new"


def say(pair):
    """(Schlüssel, Werte) -> Text."""
    return T(pair[0], **pair[1]) if pair else ""


def cap(text):
    return text[:1].upper() + text[1:]


def brk(text):
    """Lange Datei- und Ordnernamen dürfen nach einem Trennzeichen umbrechen."""
    return re.sub(r"(?<=[/\\_.\-])(?=\S)", "\u200b", text)


def count_text(k, n):
    if k == n:
        return T("fi_g_n1") if n == 1 else T("fi_g_n", n=n)
    return T("fi_g_of", k=k, n=n)


def tab_text(main, kind):
    key = FI.KINDS[kind][0]
    return T("tab_eps") if key == "eps" else T(main._tab_spec(key)[3])


def reason(u):
    """Zweite Zeile: was zu beachten oder zu klären ist, sonst warum diese Verbindung."""
    if u.state == "bad" or u.state == "ask" and not u.kind and u.gid is not None:
        return cap(say(u.why))
    return cap(say(u.note or u.gwhy or u.why))


HINTS = {"fi_g_conflict": "fi_x_or", "fi_g_two": "fi_x_or", "fi_g_known_two": "fi_x_or", "fi_dup": "fi_x_dup", "fi_dup_other": "fi_x_dup_other",
         "fi_slot": "fi_x_slot", "fi_eps_set": "fi_x_set", "fi_full": "fi_x_full", "fi_photo_eps": "fi_x_photo", "fi_eps_time": "fi_x_time",
         "fi_g_content": "fi_x_content", "fi_g_number": "fi_x_number", "fi_g_nick": "fi_x_nick", "fi_g_folder_more": "fi_x_more", "fi_g_none": "fi_pick_group"}


def remark(u):
    """Spalte „Hinweis“: kurz, was zu klären oder nicht am Namen zu sehen ist. Der ganze Satz steht im Tooltip und in der Karte „Auswahl“."""
    if u.state == "bad":
        return reason(u)
    for pair in (u.note, u.gwhy):
        if pair and pair[0] in HINTS:
            return T(HINTS[pair[0]], **pair[1])
    return T("fi_pick_group") if u.state == "ask" and u.gid is None else ""


def columns(w, folders, hints):
    """Spalten der Tabelle bei Breite w -> {Name: (x, Breite)}; der Kopf über der Liste nimmt dieselben. Ordner nur mit genug Platz."""
    room = w - W_BOX - W_KIND - W_TAB
    share = dict(name=1.3, **({"folder": 1.0} if folders and w >= WIDE else {}))
    if hints:
        share["hint"] = 1.0
    part = {k: round(room * x / sum(share.values())) for k, x in share.items()}
    out, x = {}, W_BOX
    for k, b in (("name", part["name"]), ("folder", part.get("folder")), ("kind", W_KIND), ("tab", W_TAB), ("hint", part.get("hint"))):
        if b:
            out[k] = (x, b)
            x += b
    return out


def missing(u):
    """Was der Nutzer noch wählen muss."""
    if not u.kind:
        return T("fi_pick_kind" if u.gid is not None else "fi_pick_both")
    return T("fi_pick_group") if u.gid is None else T("fi_pick_kind") if u.note and u.note[0] == "fi_eps_time" else ""


class Rows(QAbstractListModel):
    """Zeilen: ("group", Gruppe | None | "bad" | "have") und ("unit", Messung), ("have", Pfad)."""
    MIME = "application/x-elucida-units"

    def __init__(self, page):
        super().__init__(page)
        self.page, self.rows, self.closed, self.folders, self.hints = page, [], set(), False, False

    def rebuild(self, plan, show):
        rows, units = [], [u for u in plan.units if show == "all" or u.state == show]

        def part(key, us):
            if us or key not in (None, "bad", "have", "like") and show == "all":
                rows.append(("group", key))
                if getattr(key, "gid", key) not in self.closed:
                    rows.extend((key if key in ("have", "like") else "unit", u) for u in us)
        part("like", [g for g in plan.groups if plan.hint(g) is not None] if show == "all" else [])
        part(None, [u for u in units if u.gid is None and u.state != "bad"])
        for g in plan.groups:
            part(g, [u for u in units if u.gid == g.gid and u.state != "bad"])
        part("have", list(plan.scan.compounds) if show == "all" and plan.one is None else [])
        part("bad", [u for u in units if u.state == "bad"])
        self.beginResetModel()
        self.rows, self.folders = rows, any(u.dirs for u in plan.units)
        self.hints = any(remark(u) for u in plan.units if u.state != "bad") or any(g.shown() for g in plan.groups)
        self.endResetModel()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, ix, role=Qt.DisplayRole):
        if not ix.isValid():
            return None
        what, x = self.rows[ix.row()]
        if role == UNIT:
            return what, x
        if role in (Qt.DisplayRole, Qt.AccessibleTextRole):
            if what == "group":
                return self.page.head_text(x)
            if what == "have":
                return Path(x).name
            if what == "like":
                return self.page.like_text(x)
            return ", ".join(t for t in (u_name(x), T("sk_" + x.kind) if x.kind else missing(x), reason(x)) if t)
        if role == Qt.ToolTipRole and what == "unit":
            return f"{x.rel}\n{reason(x)}"
        if role == Qt.ToolTipRole and what == "like":
            return self.page.like_text(x)
        return None

    def flags(self, ix):
        if not ix.isValid():
            return Qt.ItemIsDropEnabled
        what, x = self.rows[ix.row()]
        if what == "unit":
            return Qt.ItemIsEnabled | Qt.ItemIsSelectable | Qt.ItemIsDragEnabled | Qt.ItemIsDropEnabled
        return Qt.ItemIsEnabled | Qt.ItemIsDropEnabled | (Qt.ItemIsSelectable if isinstance(x, FI.Group) and self.page.plan.one is None
                                                          else Qt.NoItemFlags)

    def mimeTypes(self):
        return [self.MIME]

    def mimeData(self, _ixs):
        m = QMimeData()
        m.setData(self.MIME, b"1")                            # es gilt die Auswahl der Liste
        return m

    def supportedDropActions(self):
        return Qt.MoveAction

    def target(self, ix):
        """Verbindung, auf der oder in der eine Zeile liegt (None: keine)."""
        if not ix.isValid():
            return None
        what, x = self.rows[ix.row()]
        return x if what == "group" and isinstance(x, FI.Group) else self.page.plan.group(x.gid) if what == "unit" else None

    def canDropMimeData(self, m, _action, _row, _col, parent):
        return m.hasFormat(self.MIME) and self.target(parent) is not None

    def dropMimeData(self, m, action, _row, _col, parent):
        g = self.target(parent)
        if not m.hasFormat(self.MIME) or g is None:
            return False
        units = self.page.picked_units()
        QTimer.singleShot(0, self.page, lambda: self.page.move(units, g.gid))
        return True


def u_name(u):
    return u.name


class Painter(QStyledItemDelegate):
    """Zeilen wie in den Tabellen der App (`STYLE._CellDelegate`): Zellen mittig, feine Linie darunter, gewählt grau mit Akzentstrich."""
    BOX = 18

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    def sizeHint(self, _opt, ix):
        return QSize(200, {"group": HEAD_H, "like": ROW_2}.get(ix.data(UNIT)[0], ROW_H))

    def paint(self, p, opt, ix):
        c, r = STYLE.colors(), opt.rect
        what, x = ix.data(UNIT)
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        on, hot = bool(opt.state & QStyle.State_Selected), bool(opt.state & QStyle.State_MouseOver)
        if on or what == "group" or hot and what == "unit":
            p.fillRect(r, QColor(c["sel"]) if on else P.tint("note", t=0.2) if what == "group" and x in (None, "like") else
                       QColor(c["hover"]) if what == "unit" else P.tint("text", t=0.12 if hot else 0.085))
        p.fillRect(QRect(r.x(), r.bottom(), r.width(), 1), QColor(c["border"]))
        if on:
            p.fillRect(QRect(r.x(), r.y(), STYLE._CellDelegate.SEL_BAR, r.height()), QColor(c["accent"]))
        if opt.state & QStyle.State_HasFocus and self.parent().list.property("keys"):
            p.setPen(QPen(QColor(c["focus"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(r).adjusted(2, 2, -2, -3), 5, 5)
        {"group": self.group, "have": self.have, "like": self.like, "unit": self.unit}[what](p, opt.widget, r, x, c)
        p.restore()

    def cells(self, r):
        return {k: QRect(r.x() + x + 6, r.y(), w - 12, r.height()) for k, (x, w) in self.page.columns(r.width()).items()}

    def text(self, p, w, rect, text, px, role, weight=QFont.Normal, mode=Qt.ElideRight):
        p.setFont(C.font(w, px, weight))
        p.setPen(QColor(STYLE.colors()[role]))
        p.drawText(rect, Qt.AlignCenter, p.fontMetrics().elidedText(text, mode, rect.width()))

    def group(self, p, w, r, x, c):
        """Kopf einer Verbindung in denselben Spalten: Name unter „Datei“, Anzahl unter „Messung“."""
        shut, cell = getattr(x, "gid", x) in self.page.model.closed, self.cells(r)
        P.draw_icon(p, w, "right" if shut else "chevron", QColor(c["text2"]), QRect(r.x() + (W_BOX - 16) // 2, r.y(), 16, r.height()), 14)
        name, known, more, n = self.page.head_parts(x)
        role = "note" if x in (None, "like") else "text"
        self.text(p, w, cell["name"], name, 14, role, QFont.Bold)
        self.text(p, w, cell["kind"], n, 13, "text", QFont.Medium)
        self.text(p, w, cell.get("hint") or cell["tab"], " · ".join(t for t in (known, more) if t), 13, "text", QFont.Medium)

    def like(self, p, w, r, g, c):
        """Vorschlag: zwei ähnliche Nummern, darunter der Unterschied, rechts die Antworten."""
        acts = self.actions(w, r, g)
        room = QRect(r.x() + W_BOX, r.y(), acts[0][0].x() - 12 - r.x() - W_BOX, r.height())
        pair, why = self.page.like_pair(g)
        self.text(p, w, QRect(room.x(), r.y() + 6, room.width(), 19), pair, 13, "text", QFont.Medium)
        self.text(p, w, QRect(room.x(), r.y() + 25, room.width(), 17), why, 12, "text2")
        for box, yes, text in acts:
            hot = box.contains(w.mapFromGlobal(w.cursor().pos())) if w is not None else False
            p.setPen(Qt.NoPen if yes else QPen(QColor(c["border"]), 1))
            p.setBrush(P.tint("accent", t=0.34 if hot else 0.22) if yes else QColor(c["hover"] if hot else c["card"]))
            p.drawRoundedRect(QRectF(box).adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
            p.setFont(C.font(w, 12, QFont.Medium))            # Schriftfarbe wie `P.TextButton`
            p.setPen(P.tint("text", "accent", 0.45 if QColor(c["card"]).lightness() < 128 else 0.25) if yes else QColor(c["text"]))
            p.drawText(box, Qt.AlignCenter, text)

    def actions(self, w, r, x):
        """Antworten auf einen Vorschlag rechts in der Zeile: [(Fläche, zusammenlegen, Text)], in jeder Zeile an derselben Stelle."""
        h = self.page.hint(x)
        if h is None:
            return []
        fm, out, right = QFontMetrics(C.font(w, 12, QFont.Medium)), [], r.right() - 14
        for yes, key in ((False, "fi_like_no"), (True, "fi_like_yes")):
            wide = fm.horizontalAdvance(T(key)) + 24
            if not yes or len(h.to) == 1:
                out.insert(0, (QRect(right - wide, r.y() + (r.height() - 28) // 2, wide, 28), yes, T(key)))
            right -= wide + 8
        return out

    def have(self, p, w, r, x, c):
        cell = self.cells(r)
        self.text(p, w, cell["name"], Path(x).name, 13, "text")
        rest = cell["name"].right() + 9
        self.text(p, w, QRect(rest, r.y(), r.right() - rest - 8, r.height()), self.page.rel(x), 12, "text2", mode=Qt.ElideMiddle)

    def unit(self, p, w, r, u, c):
        cell, dim = self.cells(r), u.state in ("off", "bad")
        self.text(p, w, cell["name"], u.name, 13, "text2" if dim else "text", mode=Qt.ElideMiddle)
        if u.dirs and "folder" in cell:
            self.text(p, w, cell["folder"], "/".join(u.dirs), 13, "text2", mode=Qt.ElideMiddle)
        if u.state == "bad":                                  # ohne Messung: der Grund nimmt den Platz
            at = cell["kind"].x()
            return self.text(p, w, QRect(at, r.y(), r.right() - at - 8, r.height()), remark(u), 13, "text2")
        b = QRect(r.x() + (W_BOX - self.BOX) // 2, r.y() + (r.height() - self.BOX) // 2, self.BOX, self.BOX)
        full, ask = u.state == "use", u.state == "ask"
        p.setPen(Qt.NoPen if full else QPen(QColor(c["note" if ask else "check_border"]), 1.4))
        p.setBrush(QColor(c["accent"]) if full else QColor(c["field"]))
        p.drawRoundedRect(QRectF(b).adjusted(0.7, 0.7, -0.7, -0.7), 5, 5)
        if full:
            P.draw_icon(p, w, "check", QColor(c["on_accent"]), b, 14)
        elif ask:
            self.text(p, w, b, "?", 12, "note", QFont.DemiBold)
        pick = ask and (not u.kind or u.gid is not None)
        self.text(p, w, cell["kind"], T("fi_pick_kind") if pick else T("sk_" + u.kind), 13, "note" if pick else "text2" if dim else "text")
        if u.kind:
            self.text(p, w, cell["tab"], tab_text(self.page.main, u.kind), 13, "text2" if dim else "text")
        if "hint" in cell:
            self.text(p, w, cell["hint"], remark(u), 13, "note" if ask else "text2")
        return None


class List(QListView):
    def __init__(self, page):
        super().__init__()
        self.page = page
        self.setModel(page.model)
        self.setItemDelegate(Painter(page))
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setDropIndicatorShown(False)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.setAutoScroll(True)
        self.setProperty("keys", False)
        self.setAccessibleName(T("fi_c_sel"))
        self.setStyleSheet("QListView { background: transparent; border: none; outline: none; padding: 0; }")

    def mousePressEvent(self, ev):
        self.setProperty("keys", False)
        ix = self.indexAt(ev.position().toPoint())
        if ev.button() == Qt.LeftButton and ix.isValid():
            what, x = ix.data(UNIT)
            at = ev.position().x() - self.visualRect(ix).x()
            if what == "like":
                yes = next((y for box, y, _t in self.itemDelegate().actions(self, self.visualRect(ix), x) if box.contains(ev.position().toPoint())), None)
                if yes is not None:
                    return self.page.answer(x, yes)
                return self.page.pick(x)
            if what == "group" and (at < W_BOX or not ix.flags() & Qt.ItemIsSelectable):
                return self.page.fold(x)
            if what == "unit" and at < W_BOX and x.state in ("use", "off") and x.kind:
                mine = self.page.picked_units()
                return self.page.set_use(mine if x in mine else [x], x.state != "use")
        super().mousePressEvent(ev)

    def mouseMoveEvent(self, ev):
        ix, at = self.indexAt(ev.position().toPoint()), ev.position().toPoint()
        what, x = ix.data(UNIT) if ix.isValid() else ("", None)
        on = what == "like" and any(box.contains(at) for box, _y, _t in self.itemDelegate().actions(self, self.visualRect(ix), x))
        self.viewport().setCursor(Qt.PointingHandCursor if on else Qt.ArrowCursor)
        if what == "like":
            self.viewport().update(self.visualRect(ix))
        super().mouseMoveEvent(ev)

    def mouseDoubleClickEvent(self, ev):
        ix = self.indexAt(ev.position().toPoint())
        if ix.isValid() and ix.data(UNIT)[0] == "group":
            return self.page.fold(ix.data(UNIT)[1])
        super().mouseDoubleClickEvent(ev)

    def keyPressEvent(self, ev):
        self.setProperty("keys", True)
        ix = self.currentIndex()
        if ev.key() == Qt.Key_Space and ix.isValid():
            what, x = ix.data(UNIT)
            if what == "group":
                return self.page.fold(x)
            us = [u for u in self.page.picked_units() if u.kind and u.state in ("use", "off")]
            if us:
                self.page.set_use(us, not all(u.state == "use" for u in us))
            return None
        if ev.key() in (Qt.Key_Left, Qt.Key_Right) and ix.isValid() and ix.data(UNIT)[0] == "group":
            x = ix.data(UNIT)[1]
            if (getattr(x, "gid", x) in self.page.model.closed) != (ev.key() == Qt.Key_Left):
                self.page.fold(x)
            return None
        return super().keyPressEvent(ev)


class Box(C.Sheet):
    """Karte mit Titel; `row` = Beschriftung links, Feld rechts (gleich breit), `line` = Text."""

    def __init__(self, title):
        super().__init__()
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(P.CARD_PAD, 14, P.CARD_PAD, 16)
        self.v.setSpacing(10)
        self.head = P.label(title, "text", strong=True)
        self.head.setFont(C.font(self.head, 14, QFont.DemiBold))
        self.v.addWidget(self.head)

    def row(self, text, w):
        box = QWidget()
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        lb = P.label(text, "text2")
        h.addWidget(lb, 1)
        h.addWidget(w, 0, Qt.AlignRight)
        w.setAccessibleName(text)
        self.v.addWidget(box)
        box.caption = lb
        return box

    def line(self, role="text2"):
        lb = QLabel(wordWrap=True)
        lb.setTextFormat(Qt.PlainText)
        P.ink(lb, role)
        self.v.addWidget(lb)
        return lb

    @staticmethod
    def put(lb, text):
        lb.setText(brk(text))
        STYLE.set_shown(lb, bool(text))


class FolderPage(QWidget):
    def __init__(self, main, root=None, paths=None, target=None):
        super().__init__()
        self.main, self.paths = main, [str(p) for p in paths] if paths else None
        self.root = Path(root) if root else Path(paths[0]).parent
        self.home = (main.project_dir, main.publication_dir)
        self.targets = [t for t, on in (("new", True), ("add", main.publication_dir), ("one", main.project_dir)) if on]
        self.target = target if target in self.targets else self.targets[-1]
        self.scan = self.plan = self.runner = None
        self.show_only, self.log, self.result, self.open_name = "all", None, None, False
        self.name, self.place = self._default_place()
        self.model = Rows(self)
        self.stack = QStackedWidget()
        for w in (self._progress_view(), self._preview(), self._result_view()):
            self.stack.addWidget(w)
        v = QVBoxLayout(self)
        v.setContentsMargins(IN, 18, IN, 12)
        v.setSpacing(12)
        v.addLayout(self._header())
        v.addWidget(self.stack, 1)
        self.pulse = QTimer(self, interval=120)
        self.pulse.timeout.connect(self._tell)
        self._said, self._text = {}, ""

    # -- Aufbau ----------------------------------------------------------------------------------------------
    def _header(self):
        h = QHBoxLayout()
        h.setSpacing(12)
        h.setContentsMargins(0, 0, SIDE_BAR, 0)               # Knöpfe enden an der Kante der Karten
        t = QVBoxLayout()
        t.setSpacing(3)
        self.lbl_title = QLabel(objectName="pageTitle")
        self.lbl_from = WEL.ElidedLabel("")
        P.ink(self.lbl_from, "text2")
        self.lbl_from.set_full(T("fi_from_files", n=len(self.paths)) if self.paths and len(self.paths) > 1 else str(self.paths[0] if self.paths else self.root))
        t.addWidget(self.lbl_title)
        self.lbl_sum = QLabel()
        P.ink(self.lbl_sum, "text")
        line = QHBoxLayout()
        line.setSpacing(0)
        line.addWidget(self.lbl_sum)
        line.addWidget(self.lbl_from, 1)
        t.addLayout(line)
        h.addLayout(t, 1)
        self.b_close, self.b_go = C.Button(T("fi_back")), C.Button(T("fi_go_new"), main=True)
        self.b_close.clicked.connect(self.cancel)
        self.b_go.clicked.connect(lambda: self.go())
        h.addWidget(self.b_close, 0, Qt.AlignVCenter)
        h.addWidget(self.b_go, 0, Qt.AlignVCenter)
        return h

    def _progress_view(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.addStretch(2)
        self.lbl_work, self.lbl_step = P.label("", "text", strong=True), WEL.ElidedLabel("")
        self.lbl_work.setFont(C.font(self.lbl_work, 15, QFont.DemiBold))
        P.ink(self.lbl_step, "text2")
        self.bar = QProgressBar(objectName="jobProgress", textVisible=False)
        self.bar.setFixedHeight(6)
        box = QWidget()
        box.setFixedWidth(460)
        b = QVBoxLayout(box)
        b.setSpacing(10)
        for x in (self.lbl_work, self.bar, self.lbl_step):
            b.addWidget(x)
        v.addWidget(box, 0, Qt.AlignHCenter)
        v.addStretch(3)
        return w

    def _preview(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(12)
        self.seg, self.filters = P.Segment([""]), ["all"]
        self.seg.changed.connect(lambda i: self.filter(self.filters[i]))
        v.addWidget(self.seg, 0, Qt.AlignLeft)
        h = QHBoxLayout()
        h.setSpacing(14)
        v.addLayout(h, 1)
        self.list = List(self)
        self.none = P.label("", "text2")
        self.none.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.none.setContentsMargins(0, 80, 0, 0)
        self.sheet = ListSheet(self.list, self.none)
        h.addWidget(self.sheet, 1)
        side = QWidget()
        side.setMaximumWidth(P.CARD_W)
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 8)
        sv.setSpacing(12)
        for box in (self._target_box(), self._pick_box(), self._note_box()):
            sv.addWidget(box)
        sv.addStretch(1)
        self.side = C.scroll(side)
        self.side.setFixedWidth(P.CARD_W + SIDE_BAR)
        h.addWidget(self.side)
        self.list.selectionModel().selectionChanged.connect(lambda *_: self.sync_pick())
        return w

    def _target_box(self):
        b = self.box_target = Box(T("fi_c_target"))
        self.sel_target = P.Select(None, FIELD_W)
        self.sel_target.set_items([(T("fi_t_" + t), t) for t in self.targets])
        self.sel_target.show_data(self.target)
        self.sel_target.picked.connect(self.set_target)
        self.row_target = b.row(T("fi_into"), self.sel_target)
        self.ed_name = P.Line.on(lambda: self.name, self._set_name, FIELD_W, grow=False)
        self.ed_name.textEdited.connect(self._set_name)
        self.row_name = b.row(T("fi_name"), self.ed_name)
        self.b_place = P.TextButton(T("fi_place_pick"), "open", soft=True)
        self.b_place.setFixedWidth(FIELD_W)
        self.b_place.clicked.connect(self.choose_place)
        self.row_place = b.row(T("fi_place"), self.b_place)
        self.lbl_place, self.lbl_bad, self.lbl_copy = b.line(), b.line("warn"), b.line()
        b.put(self.lbl_copy, T("fi_copy_note"))
        return b

    def _pick_box(self):
        b = self.box_pick = Box(T("fi_c_sel"))
        self.lbl_hint = b.line()
        self.ed_group = P.Line.on(self._group_name, self._rename, FIELD_W, grow=False)
        self.row_rename = b.row(T("fi_name"), self.ed_group)
        self.lbl_like = b.line("text")
        self.row_like = QWidget()
        h = QHBoxLayout(self.row_like)
        h.setContentsMargins(0, 0, 0, 0)
        self.b_like, self.b_unlike = P.TextButton(T("fi_like_yes"), soft=True), P.TextButton(T("fi_like_no"))
        for w, yes in ((self.b_like, True), (self.b_unlike, False)):
            w.clicked.connect(lambda _on=False, yes=yes: self.answer(self.picked_group(), yes))
            h.addWidget(w)
        h.addStretch(1)
        b.v.addWidget(self.row_like)
        self.sel_merge = P.Select(None, FIELD_W)
        self.sel_merge.setPlaceholderText(T("fi_merge_pick"))
        self.sel_merge.picked.connect(self._merge)
        self.row_merge = b.row(T("fi_merge"), self.sel_merge)
        self.sel_kind = P.Select(None, FIELD_W)
        self.sel_kind.setPlaceholderText(T("fi_pick_kind"))
        self.sel_kind.picked.connect(lambda k: self.set_kind(k))
        self.row_kind = b.row(T("fi_kind"), self.sel_kind)
        self.sel_group = P.Select(None, FIELD_W)
        self.sel_group.picked.connect(self._pick_group)
        self.row_group = b.row(T("fi_group"), self.sel_group)
        self.ed_new = P.Line.on(lambda: "", lambda _t: None, FIELD_W, grow=False)
        self.ed_new.returnPressed.connect(self._make_group)
        self.row_new = b.row(T("fi_new_name"), self.ed_new)
        self.b_new = P.TextButton(T("fi_new_make"), "add", soft=True)
        self.b_new.clicked.connect(self._make_group)
        b.v.addWidget(self.b_new, 0, Qt.AlignRight)
        self.sw_use = P.Toggle(None, T("fi_use"))
        self.sw_use.clicked.connect(lambda on: self.set_use(self.picked_units(), on))
        self.row_use = b.row(T("fi_use"), self.sw_use)
        self.lbl_wrong, self.lbl_book = b.line("warn"), b.line()
        self.details = [b.line() for _ in range(6)]
        return b

    def _note_box(self):
        b = self.box_note = Box(T("fi_c_notes"))
        self.lbl_notes = b.line()
        return b

    def _result_view(self):
        inner = QWidget()
        v = QVBoxLayout(inner)
        v.setContentsMargins(0, 0, 8, 16)
        v.setSpacing(12)
        self.box_bad, self.box_hint = Box(T("fi_r_bad")), Box(T("fi_r_hint"))
        self.lbl_r_bad, self.lbl_r_hint = self.box_bad.line("text"), self.box_hint.line("text")
        for b in (self.box_bad, self.box_hint):
            b.setMaximumWidth(860)
            v.addWidget(b)
        v.addStretch(1)
        return C.scroll(inner)

    # -- Ziel ------------------------------------------------------------------------------------------------
    def _default_place(self):
        root = self.root.resolve()
        place = Path(str(self.main.settings.value("last_project_dir", "") or root.parent))
        if not place.is_dir() or place.resolve() == root or root in place.resolve().parents:
            place = root.parent
        name, k = root.name or "Elucida", 2
        if (place / name).exists():
            name = f"{name} (Elucida)"
        base = name
        while (place / name).exists():
            name, k = f"{base} {k}", k + 1
        return name, str(place)

    def _set_name(self, text):
        self.name = text
        self.sync_go()

    def choose_place(self):
        d = QFileDialog.getExistingDirectory(self, T("fi_place_pick"), self.place)
        if d:
            self.place = d
            self.sync_target()

    def set_target(self, t):
        if t == self.target or t not in self.targets:
            return
        keep = self.plan.one is None and t != "one"
        self.target = t
        if not keep or not self.plan.edited:
            self._make_plan()
        self._names_there()
        self.sync_all()

    def _names_there(self):
        """Verbindungen des Zielprojekts: bekannte Namen und Nummern gehören ihnen; belegte Ordnernamen."""
        add = self.target == "add"
        self.plan.taken = {c.name.casefold() for c in Path(self.home[1]).iterdir() if c.is_dir()} if add else set()
        if self.plan.one is None:
            self.plan.link(FL.compounds(self.home[1]) if add else [])

    def _make_plan(self):
        one = None
        if self.target == "one":
            one = (self.main.compound or {}).get("name") or Path(self.home[0]).name
        self.plan = FI.Plan(self.scan, one=one, full=FL.occupied(self.main) if one is not None else None)

    # -- Lesen -----------------------------------------------------------------------------------------------
    def read(self):
        """Ordner im Hintergrund lesen; PDF danach hier, eine je Schritt."""
        self._show(0)
        self.lbl_work.setText(T("fi_scan"))
        self.bar.setRange(0, 0)
        root, paths, said = self.root, self.paths, self._said
        if not JOBS.ON:
            self._read(FI.scan(root, None, paths=paths))
            while self.pdfs:
                self._pdf()
            return

        def work(cancel):
            def step(**kw):
                cancel()
                said.update(kw)
            return FI.scan(root, step, paths=paths)
        self.pulse.start()
        ORB.background(self, work, self._read, pool="load")

    def _tell(self):
        s = self._said
        if s.get("part") is not None:
            self.bar.setRange(0, 1000)
            self.bar.setValue(round(900 * s["part"]))
            self.lbl_step.set_full(f"{T('fi_scan_part', i=round(s['part'] * s['n']) + 1, n=s['n'])} · {s.get('text', '')}")
        elif s:
            self.lbl_step.set_full(f"{T('fi_scan_n', n=s.get('n', 0))} · {s.get('text', '')}")

    def _read(self, got):
        self.pulse.stop()
        if isinstance(got, Exception):
            self.main.error(f"{type(got).__name__}: {got}")
            return self.close_page()
        if not isinstance(got, FI.Scan):
            return None
        self.scan, self.pdfs, self.n_pdf = got, list(got.pdfs), len(got.pdfs)
        if JOBS.ON:
            QTimer.singleShot(0, self, self._pdf)
        elif not self.pdfs:
            self._pdf()
        return None

    def _pdf(self):
        if self.pdfs:
            u = self.pdfs.pop(0)
            self.bar.setRange(0, 1000)
            self.bar.setValue(900 + round(100 * (self.n_pdf - len(self.pdfs)) / self.n_pdf))
            self.lbl_step.set_full(f"{T('fi_scan_pdf', i=self.n_pdf - len(self.pdfs), n=self.n_pdf)} · {u.name}")
            FI.finish(self.scan, u)
            if self.pdfs or JOBS.ON:
                if JOBS.ON:
                    QTimer.singleShot(0, self, self._pdf)
                return
        FI.absorb(self.scan)
        self._make_plan()
        self._names_there()
        self._show(1)
        self.sync_all()
        self.list.setFocus()

    # -- Anzeigen --------------------------------------------------------------------------------------------
    def _show(self, i):
        self.stack.setCurrentIndex(i)
        self.lbl_title.setText(T("fi_title_" + self.target))
        self.b_go.setVisible(i != 0)
        self.lbl_sum.setVisible(i == 1)
        self.b_close.setText(T("fi_back"))

    def rel(self, p):
        try:
            return Path(p).relative_to(self.root).as_posix()
        except ValueError:
            return str(p)

    def head(self, x):
        """Überschrift in der Liste -> (Name, dahinter)."""
        plan = self.plan
        if x is None:
            return T("fi_h_open"), count_text(n := sum(u.gid is None and u.state != "bad" for u in plan.units), n)
        if x == "like":
            return T("fi_h_like"), str(sum(plan.hint(g) is not None for g in plan.groups))
        if x == "bad":
            return T("fi_h_bad"), str(sum(u.state == "bad" for u in plan.units))
        if x == "have":
            return T("fi_h_have"), T("fi_h_have_sub")
        mine = [u for u in plan.of(x.gid) if u.state != "bad"]
        n = count_text(sum(u.state == "use" for u in mine), len(mine))
        parts = ([T("fi_h_known")] if x.known is not None else []) + ([", ".join(x.shown())] if x.shown() else []) + [n]
        return x.name, " · ".join(parts)

    def head_parts(self, x):
        """Kopf einer Verbindung -> (Name, „vorhanden“, weitere Nummern, Anzahl)."""
        name, sub = self.head(x)
        if not isinstance(x, FI.Group):
            return name, "", "", sub
        return name, T("fi_h_known") if x.known is not None else "", ", ".join(x.shown()), sub.split(" · ")[-1]

    def columns(self, w):
        return columns(w, self.model.folders, self.model.hints)

    def head_text(self, x):
        return ", ".join(t for t in (*self.head(x), self.like_text(x) if isinstance(x, FI.Group) else "") if t)

    def hint(self, x):
        return self.plan.hint(x) if isinstance(x, FI.Group) else None

    def like_text(self, x):
        """Vorschlag zu einer ähnlichen Nummer als Satz, sonst ""."""
        h = self.hint(x)
        if h is None:
            return ""
        names = self._like_names(h)
        return T("fi_like" if len(names) == 1 else "fi_like_two", n=names[0], m=names[-1], w=T("fi_like_" + h.why))

    @staticmethod
    def _like_names(h):
        return [t.name if FN.key_of(t.name) == k else T("fi_like_name", n=t.name, k=k[0].upper()) for t, k in zip(h.to, h.keys)]

    def like_pair(self, g):
        """Vorschlag als Zeile -> (beide Nummern, Unterschied)."""
        h = self.hint(g)
        names = self._like_names(h)
        return T("fi_like_pair" if len(names) == 1 else "fi_like_pair2", a=g.name, n=names[0], m=names[-1]), cap(T("fi_like_" + h.why))

    def pick(self, g):
        """Verbindung in der Liste zeigen und wählen."""
        i = next((i for i, (what, x) in enumerate(self.model.rows) if what == "group" and x is g), None)
        if i is not None:
            self.list.setCurrentIndex(self.model.index(i))
            self.list.scrollTo(self.model.index(i))

    def answer(self, g, yes):
        self.plan.answer(g, yes)
        self.sync_all()

    def sync_all(self):
        """Alles neu nach einer Änderung am Plan; Auswahl und Rollstand bleiben."""
        units, group = self.picked_units(), self.picked_group()
        at = self.list.verticalScrollBar().value()
        cur = self.list.currentIndex()
        cur = self.model.rows[cur.row()][1] if cur.isValid() and cur.row() < len(self.model.rows) else None
        self.list.selectionModel().blockSignals(True)
        self.model.rebuild(self.plan, self.show_only)
        sel, ids = QItemSelection(), {id(u) for u in units}
        for i, (what, x) in enumerate(self.model.rows):
            if what == "unit" and id(x) in ids or what == "group" and group is not None and x is group:
                sel.select(self.model.index(i), self.model.index(i))
            if x is cur and cur is not None:
                self.list.selectionModel().setCurrentIndex(self.model.index(i), QItemSelectionModel.NoUpdate)
        self.list.selectionModel().select(sel, QItemSelectionModel.ClearAndSelect)
        self.list.selectionModel().blockSignals(False)
        self.list.doItemsLayout()                             # sonst gilt noch der Bereich der alten Zeilen
        self.list.verticalScrollBar().setValue(at)
        self.list.viewport().update()
        n = self.plan.counts()
        keys = self.filters = [k for k in ("all", "ask", "off", "bad") if k in ("all", self.show_only) or n[k]]     # leere Filter fehlen
        self.seg.set_items([T("fi_f_" + k, n=len(self.plan.units) if k == "all" else n[k]) for k in keys], keys.index(self.show_only),
                           (1,) if n["ask"] else ())
        STYLE.set_shown(self.seg, len(keys) > 1)
        text = "" if self.model.rows else T("fi_nothing" if self.show_only == "all" else "fi_empty_filter")
        self.none.setText(text)
        self.sheet.show_none(bool(text))
        self.lbl_title.setText(T("fi_title_" + self.target))
        self.sync_target()
        self.sync_pick()

    def sync_target(self):
        b, new = self.box_target, self.target == "new"
        self.sel_target.show_data(self.target)
        STYLE.set_shown(self.row_target, len(self.targets) > 1)
        for w in (self.row_name, self.row_place):
            STYLE.set_shown(w, new)
        self.ed_name.pull()
        b.put(self.lbl_place, self.place if new else T("fi_in_add", n=Path(self.home[1]).name) if self.target == "add" and self.home[1] else
              T("fi_in_one", n=self.plan.one) if self.plan.one else "")
        ren = [T("fi_note_renamed", a=g.name, b=self.plan.renamed(g)) for g in self.plan.groups if self.plan.renamed(g)]
        skip = self.scan.skipped
        notes = ren + [say(n) for n in self.scan.notes] + ([T("fi_note_skip_1") if skip == 1 else T("fi_note_skip", n=skip)] if skip else [])
        self.lbl_notes.setText(brk("\n\n".join(notes)))
        STYLE.set_shown(self.box_note, bool(notes))
        self.box_note.fit()
        self.sync_go()

    def problem(self):
        if self.target == "one":
            return ()
        return FL.target_problem(self.plan, self.place, self.name, self.home[1] if self.target == "add" else None)

    def sync_go(self):
        if self.plan is None:
            return
        bad, todo, n = self.problem(), self.plan.todo(), self.plan.counts()
        m, have = sum(len(us) for _g, us in todo), len(self.plan.scan.compounds) if self.plan.one is None else 0
        self.box_target.put(self.lbl_bad, say(bad))
        self.box_target.fit()
        c = len(todo)
        if self.plan.one is not None:
            parts = [T("fi_sum_one_1") if m == 1 else T("fi_sum_one", m=m)] if m else []
        else:
            parts = [T("fi_sum_11") if m == c == 1 else T("fi_sum_c1", m=m) if c == 1 else T("fi_sum", m=m, c=c)] if m else []
        if have:
            parts.append(T("fi_sum_have_1") if have == 1 else T("fi_sum_have", n=have))
        text = " · ".join(parts) or T("fi_sum_0")
        self.lbl_sum.setText(text + (f" · {T('fi_sum_ask_1') if n['ask'] == 1 else T('fi_sum_ask', n=n['ask'])}" if n["ask"] else "") + " · ")
        self.b_go.setText(T("fi_go_" + self.target))
        self.b_go.updateGeometry()
        self.b_go.setEnabled(bool(m or have) and not bad)
        self.b_go.setToolTip(say(bad))

    # -- Auswahl ---------------------------------------------------------------------------------------------
    def _picked(self):
        return [self.model.rows[i.row()] for i in sorted(self.list.selectionModel().selectedRows(), key=lambda i: i.row())
                if i.row() < len(self.model.rows)] if self.plan is not None else []

    def picked_group(self):
        """Genau eine Verbindung gewählt (ihre Überschrift), sonst None."""
        rows = self._picked()
        return rows[0][1] if len(rows) == 1 and rows[0][0] == "group" else None

    def picked_units(self):
        rows = self._picked()
        if len(rows) == 1 and rows[0][0] == "group":
            return []
        heads = [x.gid for what, x in rows if what == "group"]
        out = [x for what, x in rows if what == "unit"]
        return out + [u for u in self.plan.units if u.gid in heads and u.state != "bad" and u not in out] if heads else out

    def sync_pick(self):
        if self.plan is None:
            return
        b, g, us, plan = self.box_pick, self.picked_group(), self.picked_units(), self.plan
        b.head.setText(brk(g.name if g else us[0].name if len(us) == 1 else T("fi_sel_n", n=len(us)) if us else T("fi_c_sel")))
        b.head.setWordWrap(True)
        b.put(self.lbl_hint, "" if g or us else T("fi_sel_none_one" if plan.one is not None else "fi_sel_none"))
        self.lbl_wrong.setText("")
        STYLE.set_shown(self.lbl_wrong, False)
        for w in (self.row_rename, self.row_merge):
            STYLE.set_shown(w, bool(g))
        if g:
            self.ed_group.setText(g.name)
            self.ed_group.setCursorPosition(0)
            others = [(x.name, x.gid if isinstance(x, FI.Group) else x) for x in plan.others(g)]
            self.sel_merge.set_items(others)
            self.sel_merge.setCurrentIndex(-1)
            STYLE.set_shown(self.row_merge, bool(others))
        h = self.hint(g)
        b.put(self.lbl_like, f"{self.like_text(g)} {T('fi_like_ask')}" if h is not None else "")
        STYLE.set_shown(self.row_like, h is not None)
        STYLE.set_shown(self.b_like, h is not None and len(h.to) == 1)
        b.put(self.lbl_book, "\n\n".join(([T("fi_known_say")] if g.known is not None else [])
                                         + ([T("fi_book", t=", ".join(g.numbers()))] if g.numbers() else [])) if g and plan.one is None else "")
        ks = [k for k in plan.choices(us[0]) if all(k in plan.choices(u) for u in us)] if us else []
        STYLE.set_shown(self.row_kind, bool(ks))
        if ks:
            self.sel_kind.set_items([(T("sk_" + k), k) for k in ks])
            now = {u.kind for u in us}
            self.sel_kind.show_data(now.pop() if len(now) == 1 else None)
        can = us and plan.one is None and all(u.state != "bad" for u in us)
        STYLE.set_shown(self.row_group, bool(can))
        if can:
            self.sel_group.set_items([(x.name, x.gid if isinstance(x, FI.Group) else x) for x in plan.others()] + [(T("fi_new_group"), NEW)])
            at = {u.gid for u in us}
            self.sel_group.setPlaceholderText(T("fi_mixed" if len(at) > 1 else "fi_pick_group"))
            self.sel_group.show_data(at.pop() if len(at) == 1 else -1)
        self._ask_name(False)
        ready = [u for u in us if u.kind and (u.gid is not None or u.state == "off")]
        STYLE.set_shown(self.row_use, bool(ready) and len(ready) == len(us) and all(u.state in ("use", "off") for u in us))
        self.sw_use.setChecked(bool(us) and all(u.state == "use" for u in us))
        texts = self._about(us[0]) if len(us) == 1 else []
        for i, lb in enumerate(self.details):
            b.put(lb, texts[i] if i < len(texts) else "")
        b.fit()

    def _about(self, u):
        names = lambda ps: ", ".join(Path(p).name for p in ps) if len(ps) <= 3 else T("fi_more", t=", ".join(Path(p).name for p in ps[:2]), n=len(ps) - 2)  # noqa: E731
        out = [T("fi_d_place", t=u.rel)]
        if u.why:
            out.append(T("fi_d_kind", t=say(u.why)) if u.kind and not u.options else cap(say(u.why)))
        if u.gwhy and u.state != "bad":
            out.append(T("fi_d_group", t=say(u.gwhy)))
        if u.note and u.state != "bad":
            out.append(cap(say(u.note)))
        more = [p for p in u.paths[1:]] + list(u.parts)
        if more:
            out.append(T("fi_d_parts", t=names(more)))
        if u.left:
            out.append(T("fi_d_left", t=names(u.left)))
        return out

    def _ask_name(self, on):
        self.open_name = on
        for w in (self.row_new, self.b_new):
            STYLE.set_shown(w, on)

    def wrong(self, pair):
        self.box_pick.put(self.lbl_wrong, say(pair))
        self.box_pick.fit()

    # -- Ändern ----------------------------------------------------------------------------------------------
    def fold(self, x):
        self.model.closed ^= {getattr(x, "gid", x)}
        self.sync_all()

    def filter(self, show):
        self.show_only = show
        self.sync_all()

    def set_use(self, units, on):
        self.plan.set_use(units, on)
        self.sync_all()

    def set_kind(self, kind):
        self.plan.set_kind(self.picked_units(), kind)
        self.sync_all()

    def move(self, units, gid):
        self.plan.move([u for u in units if u.state != "bad"], gid)
        self.sync_all()

    def _pick_group(self, gid):
        if gid != NEW:
            return self.move(self.picked_units(), gid)
        self._ask_name(True)
        self.ed_new.setText(self.plan.suggest(self.picked_units()))
        self.ed_new.setFocus()
        self.ed_new.selectAll()
        return self.box_pick.fit()

    def _make_group(self):
        if not self.open_name:
            return
        bad = self.plan.split(self.picked_units(), self.ed_new.text())
        if bad:
            return self.wrong(bad)
        self.sync_all()

    def _group_name(self):
        g = self.picked_group() if self.plan is not None else None
        return g.name if g else ""

    def _rename(self, text):
        g = self.picked_group()
        if g is None:
            return
        bad = self.plan.rename(g.gid, text)
        if bad:
            return self.wrong(bad)
        self.sync_all()

    def _merge(self, gid):
        g = self.picked_group()
        if g is not None and gid is not None:
            self.plan.merge(g.gid, gid)
            self.sync_all()

    # -- Anlegen ---------------------------------------------------------------------------------------------
    def go(self):
        if self.result is not None:
            return self.leave()
        if self.plan is None or self.runner is not None:
            return None
        f = self.focusWidget()                                # angefangener Name gilt vor dem Anlegen
        if f is not None:
            f.clearFocus()
        self.sync_go()
        if not self.b_go.isEnabled():
            return None
        self.log, one = FL.Log(), self.target == "one"
        self._show(0)
        self.lbl_work.setText(T("fi_work_one" if one else "fi_work_new"))
        self.lbl_step.set_full("")
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        gen = FL.add_to_open(self.main, self.plan.of(0, "use"), self.log) if one else \
            FL.create(self.main, self.plan, self.log, self.place, self.name, self.home[1] if self.target == "add" else None)
        self.runner = FL.Runner(self.main, self, self.log)
        self.runner.said.connect(self._working)
        self.runner.finished.connect(self._ended)
        self.runner.start(gen, sync=not JOBS.ON)
        return None

    def _working(self, text, part):
        self.lbl_step.set_full(text)
        if part is not None:
            self.bar.setValue(round(1000 * part))

    def _ended(self, value, ex):
        self.runner = None
        one, log = self.target == "one", self.log
        self.b_close.setEnabled(True)
        self.main.update_title()
        if ex is not None:                                    # alles ist zurückgenommen: die Vorschau bleibt stehen
            self._show(1)
            self.sync_all()
            if isinstance(ex, FL.Stop):
                self.main.notify(T("fi_undone_one" if one else "fi_undone"))
            else:
                self.main.notify(T("fi_failed_one" if one else "fi_failed", e=getattr(ex, "strerror", None) or str(ex) or type(ex).__name__), ms=0)
            return
        self.result = (value, Counter(u.tab for u in log.loaded))
        if not log.bad and not log.hints:
            return self.leave()
        text = lambda rows: "<br>".join(dict.fromkeys(  # noqa: E731
            f"<p style='margin:0 0 8px 0'><b>{html.escape(brk(' · '.join(x for x in ((w if not one else ''), f) if x)))}</b><br>"
            f"{html.escape(brk(re.sub(r'<[^>]+>', '', t)))}</p>" for w, f, t in rows)).replace("</p><br>", "</p>")
        for box, lb, rows in ((self.box_bad, self.lbl_r_bad, log.bad), (self.box_hint, self.lbl_r_hint, log.hints)):
            lb.setTextFormat(Qt.RichText)
            lb.setText(text(rows))
            STYLE.set_shown(box, bool(rows))
        self._show(2)
        for box in (self.box_bad, self.box_hint):
            box.fit()
        self.lbl_title.setText(T("fi_done_title" if log.bad else "fi_done_hints"))
        self.b_close.hide()
        self.b_go.setText(T("fi_r_show_one" if one else "fi_r_show"))
        self.b_go.setEnabled(True)
        self.b_go.updateGeometry()

    def leave(self):
        """Fertig: Seite zu, Ergebnis zeigen."""
        (to, tabs), m, one = self.result, self.main, self.target == "one"
        self.close_page()
        if not one:
            m.open_publication(to)
            n = sum(tabs.values())
            if n:
                m.notify(T("fi_done_1") if n == 1 else T("fi_done", m=n))
            return
        m._drop_targets = []
        for key in m._TAB_ORDER:
            if tabs[key]:
                m.loaded_in(key, tabs[key])
        targets, m._drop_targets = m._drop_targets, None
        m._notify_loaded(targets)

    def cancel(self):
        if self.runner is not None:
            self.runner.cancel()
            self.b_close.setEnabled(False)
            self.lbl_work.setText(T("fi_stopping"))
            return
        self.close_page()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape and self.stack.currentIndex() == 0:
            return self.cancel()
        return super().keyPressEvent(ev)

    def close_page(self):
        m = self.main
        ORB.drop(self)
        self.pulse.stop()
        if m.__dict__.get("_folder_job") is self:
            m._folder_job = None
        m.center.removeWidget(self)
        self.hide()
        self.deleteLater()
        m.update_title()

    def stays(self):
        """Gehört die Seite noch zu dem, was offen ist? Wurde inzwischen etwas anderes geöffnet, schließt sie sich."""
        m = self.main
        if m.__dict__.get("_folder_busy") or self.runner is not None or (m.project_dir, m.publication_dir) == self.home:
            return True
        m._folder_job = None
        QTimer.singleShot(0, self, self.close_page)
        return False

    def again(self):
        """Nach einem Neuaufbau der Oberfläche (Sprache): dieselbe Seite mit demselben Stand."""
        p = FolderPage(self.main, self.root, self.paths, self.target)
        p.name, p.place, p.show_only = self.name, self.place, self.show_only
        ORB.drop(self)
        p.show_page()
        if self.plan is None:
            p.read()
        else:
            p.scan, p.plan = self.scan, self.plan
            p._show(1)
            p.sync_all()
        return p

    def show_page(self):
        m = self.main
        m._folder_job = self
        m.center.insertWidget(3, self)
        m.update_title()


class ListSheet(QWidget):
    """Weiße Karte um die Liste, oben der Kopf wie bei den übrigen Tabellen."""
    TOP = 34

    def __init__(self, lst, none):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(1, self.TOP + 1, 1, 10)
        self.lst, self.none = lst, none
        v.addWidget(lst, 1)
        v.addWidget(none, 1)
        none.hide()
        lst.verticalScrollBar().rangeChanged.connect(lambda *_: self.update())     # Rollbalken da oder weg: die Spalten rücken

    def show_none(self, on):
        STYLE.set_shown(self.none, on)
        STYLE.set_shown(self.lst, not on)
        self.update()

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), P._painter(self)
        p.setPen(QPen(QColor(c["border"]), 1))
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 14, 14)
        if self.lst.isHidden():
            return
        p.save()                                              # Kopf auf eigener Fläche, oben mit den Ecken der Karte
        p.setClipRect(QRect(1, 1, self.width() - 2, self.TOP - 1))
        p.setPen(Qt.NoPen)
        p.setBrush(P.tint("text", t=0.17))
        p.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.TOP + 30), 13, 13)
        p.restore()
        p.fillRect(QRect(1, self.TOP, self.width() - 2, 1), QColor(c["control"]))
        p.setFont(C.font(self, 13, QFont.Bold))
        p.setPen(QColor(c["text"]))
        for k, (x, w) in self.lst.page.columns(self.lst.viewport().width()).items():
            p.drawText(QRect(1 + x, 1, w, self.TOP), Qt.AlignCenter, T("fi_col_" + k))


# ------------------------------------------------------------------------------------------------- Wege hierher
def open_page(main, root=None, paths=None, target=None):
    """Seite öffnen und lesen. Ordner, die schon eine Verbindung oder ein Projekt sind, werden geöffnet statt gelesen."""
    if main.__dict__.get("_folder_busy"):
        return None
    if root is not None:
        if PRJ.is_project(root):
            return main.open_project(root)
        if PUB.is_publication(root):
            return main.open_publication(root)
    if not main.maybe_save():
        return None
    old = main.__dict__.get("_folder_job")
    if old is not None:
        old.close_page()
    page = FolderPage(main, root, paths, target)
    page.show_page()
    page.read()
    return page


def choose_folder(main, target=None):
    d = QFileDialog.getExistingDirectory(main, T("fi_act_new").rstrip(" …"), str(main.settings.value("last_dir", "") or Path.home()))
    return open_page(main, d, target=target) if d else None


def choose_files(main):
    ps, _ = QFileDialog.getOpenFileNames(main, T("fi_act_files").rstrip(" …"), str(main.settings.value("last_dir", "") or Path.home()),
                                         f"{T('fi_all_files')} (*)")
    return open_page(main, paths=ps, target="one") if ps else None


def wants_preview(main, files) -> bool:
    """Abgelegt: erst zeigen, was wohin geht? Nur wenn mehr als ein Ziel in Frage kommt: ein Ordner mit gemischten Dateien oder
    mehrere Dateien für verschiedene Tabs. Eine Datei, mehrere für denselben Tab, ein Messordner, eine Verbindung oder ein
    Projekt gehen wie bisher direkt; ebenso alles aus dem Temp-Ordner (Packprogramme löschen es nach dem Ablegen)."""
    from elucida.tabs import nmr as NMR
    from elucida.tabs.other import EXTS
    files = [Path(p) for p in files if p and Path(p).exists()]
    if not files or any(PRJ.is_temporary(p) or PRJ.is_project(p) or PUB.is_publication(p) for p in files) or main.active_reaction_path() is not None:
        return False
    plain = [p for p in files if p.is_dir() and not FI.experiment(p) and p.suffix.lower() not in FI.VENDOR_DIRS]
    if plain:
        return any(not _only_nmr(p, NMR) for p in plain)
    if len(files) < 2 or main.project_dir and main._tab_keys[main.main_tabs.currentIndex()] == "other" and all(p.suffix.lower() in EXTS for p in files):
        return False
    if len(files) > 40:
        return True
    try:
        units = FI.scan(files[0].parent, paths=files).units
    except Exception:                                         # noqa: BLE001 – wie bisher, der Tab nennt den Grund
        return False
    known = {u.tab for u in units if u.kind}
    return len(known) > 1 or bool(known) and any(not u.kind and u.options for u in units)


def _only_nmr(d, NMR):
    """Ordner nur mit Messungen eines NMR-Geräts (Datensatz, mehrere Datensätze): ein Ziel wie bisher."""
    if not NMR.find_experiments(d):
        return False
    return all(FI.experiment(c) or c.is_dir() and NMR.find_experiments(c) or FI._ignored(c.name, c.is_dir()) for c in d.iterdir())
