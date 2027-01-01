"""
elucida/app/si_list.py - Liste des SI-Aufbaus: Kapitel mit ihren Zeilen, Häkchen, Ziehen und Tastatur.

Die Liste zeigt nur, was `set_rows` bekommt, und meldet, was der Nutzer will; ändern tut die Seite (`tabs/si_panel.py`).
Tastatur: Pfeile, Pos1, Ende wählen, Leertaste setzt das Häkchen, Strg+Pfeil verschiebt, Links/Rechts klappt ein Kapitel zu und auf,
Eingabe geht in die Einstellungen, Entf nimmt eigenen Text heraus. Immer genau eine Zeile ist ein Halt der Tab-Taste.
"""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QFontMetricsF, QPainterPath, QPen, QTextCursor, QTextDocument, QTextLine
from PySide6.QtWidgets import QCheckBox, QScrollArea, QWidget

from elucida.app import outputs as C
from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T

DRAG_PX = 6
# Spalten wie in einer Tabelle: Griff | Häkchen | Pfeil, Farbpunkt oder Textzeichen | Name | Nummer. Häkchen stehen immer
# untereinander; was zu einer Verbindung gehört, rückt ab dem Zeichen um INDENT ein.
BOX_X, SIGN_X, NAME_X, INDENT, RIGHT = 20, 58, 72, 22, 14
GAP, RADIUS = 10, 10                                       # zwischen den Kapiteln; Ecken eines Kapitels


@dataclass
class Line:
    """Was eine Zeile zeigt. key: Kapitel, zu dem sie gehört; id: Verweis, Kennung des Texts oder Schlüssel des Kapitels."""
    id: str
    key: str
    kind: str                                              # chapter | group (Verbindung im Kapitel) | item | text
    title: str
    on: bool = True
    status: str = ""                                       # "" | new | missing
    tag: str = ""                                          # rechts: „S3“, „Tab. S1“
    color: str = ""                                        # Farbpunkt des Tabs
    pale: bool = False                                     # Kapitel ist aus
    folded: bool = False
    count: int = 0                                         # Kapitel: Zahl der Zeilen
    checkable: bool = True
    locked: bool = False                                   # Häkchen nur zum Ansehen (in der Verbindung abgewählt)
    depth: int = 0                                         # Zeile unter einer Verbindung
    words: bool = False                                    # Text statt Abbildung oder Tabelle
    rich: str = ""                                         # Titel mit Hoch- und Tiefstellung, falls er welche hat


class Row(QWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner, self.d, self.selected, self._press = owner, None, False, None
        self.box = QCheckBox(self)
        self.box.setFocusPolicy(Qt.NoFocus)                # die Zeile ist der Halt, Leertaste setzt das Häkchen
        self.box.setCursor(Qt.PointingHandCursor)
        self.box.clicked.connect(lambda _on: (self.owner.pick(self.d.id), self.owner.toggled.emit(self.d.id)))
        self.trash = P.IconButton("trash", T("si_row_del"), danger=True, parent=self)      # statt des Häkchens, wenn es das Element nicht mehr gibt
        self.trash.setFocusPolicy(Qt.NoFocus)              # Tastatur: Entf
        self.trash.setFixedSize(26, 26)
        self.trash.clicked.connect(lambda: self.owner.removed.emit(self.d.id))
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.NoFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.focus_radius = 9

    def show_line(self, d, selected):
        self.d, self.selected = d, selected
        self.box.blockSignals(True)
        self.box.setChecked(d.on)
        self.box.blockSignals(False)
        self.box.setVisible(d.checkable)
        self.box.setEnabled(not d.locked)
        self.setFixedHeight(36 if d.kind == "chapter" else 34)
        self.box.setGeometry(BOX_X, (self.height() - 24) // 2, 24, 24)
        self.trash.setVisible(d.status == "missing")
        self.trash.move(BOX_X - 4, (self.height() - 26) // 2)
        state = T("si_acc_missing") if d.status == "missing" else T("si_acc_on" if d.on else "si_acc_off")
        self.setAccessibleName(", ".join(x for x in (P.plain(d.title), state, T("si_new") if d.status == "new" else "", d.tag) if x))
        self.setToolTip(P.plain(d.title) if self._cut() else "")
        self.update()

    def _fold_x(self):
        """Mitte des Pfeils zum Zuklappen oder None."""
        return SIGN_X if self.d.kind in ("chapter", "group") else None

    def sizeHint(self):
        return QSize(300, 34)

    def _font(self):
        f = C.font(self, 13, QFont.DemiBold if self.d.kind in ("chapter", "group") else QFont.Medium)
        f.setItalic(self.d.kind == "text")
        return f

    def _tag(self):
        d = self.d
        return (T("si_missing_tag"), "warn") if d.status == "missing" else (T("si_new"), "accent") if d.status == "new" else \
            ((T("si_n_parts", n=d.count) if d.count != 1 else T("si_one_part")) if d.kind in ("chapter", "group") and d.folded and d.count else d.tag, "text2")

    def _room(self):
        t = self._tag()[0]
        w = QFontMetrics(C.font(self, 12, QFont.DemiBold)).horizontalAdvance(t) + RIGHT + 18 if t else RIGHT
        x = NAME_X + INDENT * self.d.depth
        return QRect(x, 0, self.width() - x - w, self.height())

    def _cut(self):
        w = self._doc(self._font()).idealWidth() if self.d.rich else QFontMetrics(self._font()).horizontalAdvance(P.plain(self.d.title))
        return w > self._room().width()

    def paintEvent(self, _ev):
        c, p, d = STYLE.colors(), P._painter(self), self.d
        r = QRectF(self.rect()).adjusted(3.5, 2.5, -3.5, -2.5)
        hot = self.underMouse()
        if self.selected:
            p.setPen(QPen(QColor(c["border_strong"]), 1))
            p.setBrush(QColor(c["sel"]))
            p.drawRoundedRect(r, 7, 7)
        elif hot:
            p.setBrush(QColor(c["hover"]))
            p.drawRoundedRect(r, 7, 7)
        p.setPen(Qt.NoPen)
        if hot or self.selected:                           # Griff: hier fassen (die ganze Zeile lässt sich ziehen)
            p.setBrush(QColor(c["text2"]))
            for k in range(6):
                p.drawEllipse(QRectF(9 + 5 * (k % 2), self.height() / 2 - 7 + 5.5 * (k // 2), 2.6, 2.6))
        if self._fold_x() is not None:
            p.save()
            p.translate(self._fold_x(), self.height() / 2)
            p.rotate(-90 if d.folded else 0)
            P.draw_icon(p, self, "chevron", c["text2"], QRect(-8, -8, 16, 16), 16)
            p.restore()
        faint = not d.on or d.pale or d.status == "missing"
        room = self._room()
        x = SIGN_X + INDENT * d.depth
        p.setOpacity(0.4 if faint else 1.0)
        if d.words:                                        # Text: Zeichen statt Farbpunkt
            P.draw_icon(p, self, "type", c["text2"], QRect(x - 8, self.height() // 2 - 8, 16, 16), 14)
        elif d.color:
            p.setBrush(QColor(d.color))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QRectF(x - 4, self.height() / 2 - 4, 8, 8))
        p.setOpacity(1.0)
        f = self._font()
        p.setFont(f)
        p.setPen(QColor(c["text2" if faint else "text"]))
        if d.rich:
            self._rich(p, f, room, c["text2" if faint else "text"])
        else:
            p.drawText(room, Qt.AlignLeft | Qt.AlignVCenter, QFontMetrics(f).elidedText(P.plain(d.title), Qt.ElideRight, room.width()))
        tag, role = self._tag()
        if tag:
            p.setFont(C.font(self, 12, QFont.DemiBold))
            p.setPen(P.tint("text", "accent", 0.45 if QColor(c["card"]).lightness() < 128 else 0.0) if role == "accent" else QColor(c[role]))
            p.drawText(QRect(0, 0, self.width() - RIGHT, self.height()), Qt.AlignRight | Qt.AlignVCenter, tag)

    def _doc(self, f, color="#000000"):
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(f)
        doc.setHtml(f"<span style='color:{color}'>{self.d.rich}</span>")
        return doc

    def _rich(self, p, f, room, color):
        """Titel mit Hoch- und Tiefstellung, auf derselben Grundlinie und ebenso gekürzt wie die übrigen Zeilen."""
        doc, m = self._doc(f, color), QFontMetricsF(f)
        if doc.idealWidth() > room.width():
            cur = QTextCursor(doc)
            doc.size()                                     # legt die Zeile
            at = doc.firstBlock().layout().lineAt(0).xToCursor(room.width() - m.horizontalAdvance("…") - 4, QTextLine.CursorBetweenCharacters)
            cur.setPosition(max(0, at if isinstance(at, int) else at[0]))
            cur.movePosition(QTextCursor.End, QTextCursor.KeepAnchor)
            cur.insertText("…")
        doc.size()
        base = doc.firstBlock().layout().lineAt(0).ascent()
        p.save()
        p.setClipRect(room)
        p.translate(room.x(), (room.height() - m.height()) / 2 + m.ascent() - base)
        doc.drawContents(p)
        p.restore()

    # -- Maus: Klick wählt, Ziehen verschiebt, der Pfeil klappt
    def mousePressEvent(self, ev):
        if ev.button() != Qt.LeftButton:
            return
        self._press = ev.position().toPoint()
        self.setFocus(Qt.MouseFocusReason)
        if self._fold_x() is not None and abs(self._press.x() - self._fold_x()) <= 12:
            self._press = None
            return self.owner.fold(self.d.id)
        self.owner.pick(self.d.id)

    def mouseMoveEvent(self, ev):
        if self._press is not None and (self.owner.dragging or (ev.position().toPoint() - self._press).manhattanLength() > DRAG_PX):
            self.owner.drag(self, self.mapTo(self.owner, ev.position().toPoint()).y())

    def mouseReleaseEvent(self, _ev):
        self._press = None
        self.owner.drop()

    def mouseDoubleClickEvent(self, _ev):
        if self._fold_x() is not None:
            return self.owner.fold(self.d.id)
        self.owner.opened.emit(self.d.id)

    def contextMenuEvent(self, ev):
        self.owner.pick(self.d.id)
        self.owner.menu.emit(self.d.id, ev.globalPos())

    def keyPressEvent(self, ev):
        if not self.owner.key(self.d, ev):
            super().keyPressEvent(ev)


class _Gap(QWidget):
    """Strich, wohin die gezogene Zeile kommt."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _ev):
        p = P._painter(self)
        p.setBrush(QColor(STYLE.colors()["accent"]))
        p.drawRoundedRect(QRectF(0, 2, self.width(), 3), 1.5, 1.5)


class SiList(QWidget):
    picked = Signal(str)                                   # „“ = nichts gewählt
    toggled = Signal(str)
    opened = Signal(str)                                   # Doppelklick: im Tab öffnen
    entered = Signal(str)                                  # Eingabe: in die Einstellungen
    removed = Signal(str)
    folded = Signal(str)
    moved = Signal(str, str)                               # Zeile (oder Verbindung im Kapitel) -> unter diese Zeile
    chapter_moved = Signal(str, str)                       # Kapitel -> vor dieses Kapitel, „“ = ans Ende
    nudged = Signal(str, int)
    menu = Signal(str, QPoint)

    def __init__(self):
        super().__init__()
        self.rows, self.lines, self.current, self.dragging, self.goal = {}, [], "", None, None
        self.gap = _Gap(self)
        self.setAccessibleName(T("si_build"))
        self._roll = QTimer(self, interval=30, timeout=self._autoscroll)
        self._y = 0

    # -- Aufbau
    def set_rows(self, lines, current):
        """lines: alle sichtbaren Zeilen in Reihenfolge. Vorhandene Zeilen behalten ihr Widget und damit den Fokus."""
        have = self.rows
        self.lines, self.current = lines, current if any(x.id == current for x in lines) else ""
        self.rows = {}
        for d in lines:
            self.rows[d.id] = have.pop(d.id, None) or Row(self)
        for w in have.values():
            w.hide()
            w.deleteLater()
        y = 0
        for d in lines:
            w = self.rows[d.id]
            w.resize(self.width(), w.height())             # erst die Breite: danach richtet sich der Tooltip langer Namen
            w.show_line(d, d.id == self.current)
            y += GAP if d.kind == "chapter" and y else 0
            w.setGeometry(0, y, self.width(), w.height())
            y += w.height()
            w.show()
        self.setFixedHeight(y + 12)
        self._stops()
        self.update()

    def paintEvent(self, _ev):
        """Unter den Zeilen: je Kapitel ein Block mit abgesetztem Kopf wie eine Tabelle der App, Linien zwischen den Zeilen."""
        c, p = STYLE.colors(), P._painter(self)
        heads = [i for i, d in enumerate(self.lines) if d.kind == "chapter"]
        line = QPen(QColor(c["border"]), 1)
        for a, b in zip(heads, heads[1:] + [len(self.lines)]):
            rows = [self.rows[d.id] for d in self.lines[a:b]]
            area = QRectF(0.5, rows[0].y() + 0.5, self.width() - 1, rows[-1].geometry().bottom() - rows[0].y())
            shape = QPainterPath()
            shape.addRoundedRect(area, RADIUS, RADIUS)
            p.save()
            p.setClipPath(shape)
            p.fillRect(rows[0].geometry(), QColor(STYLE.head_color(c)))
            p.restore()
            p.setPen(line)
            for d, w in zip(self.lines[a + 1:b], rows[1:]):
                x = 1 if w is rows[1] else SIGN_X - 8 + INDENT * d.depth       # unter dem Kopf ganz, in einer Verbindung eingerückt
                p.drawLine(x, w.y(), self.width() - 2, w.y())
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        for w in self.rows.values():
            w.resize(self.width(), w.height())

    def _stops(self):
        """Ein Halt für die Tab-Taste: die gewählte, sonst die erste Zeile. Qt-Reihenfolge = Reihenfolge der Liste."""
        stop = self.current or (self.lines[0].id if self.lines else "")
        for k, w in self.rows.items():
            w.setFocusPolicy(Qt.TabFocus if k == stop else Qt.ClickFocus)

    def pick(self, id_, focus=False):
        if id_ != self.current:
            self.current = id_
            for k, w in self.rows.items():
                if w.selected != (k == id_):
                    w.selected = k == id_
                    w.update()
            self._stops()
            self.picked.emit(id_)
        if focus and id_ in self.rows:
            self.rows[id_].setFocus(Qt.TabFocusReason)
        self.reveal(id_)

    def reveal(self, id_):
        area = self.parentWidget().parentWidget() if self.parentWidget() else None
        if id_ in self.rows and isinstance(area, QScrollArea):
            area.ensureWidgetVisible(self.rows[id_], 0, 30)

    def fold(self, id_):
        self.folded.emit(id_)

    # -- Tastatur
    def key(self, d, ev):
        k, ids = ev.key(), [x.id for x in self.lines]
        i, mod = ids.index(d.id), ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier)
        if mod and k in (Qt.Key_Up, Qt.Key_Down):
            self.nudged.emit(d.id, -1 if k == Qt.Key_Up else 1)
            return True
        if mod:
            return False
        to = {Qt.Key_Up: i - 1, Qt.Key_Down: i + 1, Qt.Key_Home: 0, Qt.Key_End: len(ids) - 1}.get(k)
        if to is not None:
            self.pick(ids[max(0, min(len(ids) - 1, to))], focus=True)
        elif k in (Qt.Key_Left, Qt.Key_Right):
            up = next((x for x in reversed(self.lines[:i]) if x.kind == "chapter" or x.kind == "group" and d.depth), None)
            if d.kind in ("chapter", "group") and d.folded == (k == Qt.Key_Right):
                self.fold(d.id)
            elif k == Qt.Key_Left and d.kind != "chapter" and up is not None:
                self.pick(up.id, focus=True)
        elif k == Qt.Key_Space:
            if d.checkable and not d.locked:
                self.toggled.emit(d.id)
        elif k in (Qt.Key_Return, Qt.Key_Enter):
            self.pick(d.id)
            self.entered.emit(d.id)
        elif k in (Qt.Key_Delete, Qt.Key_Backspace):
            self.removed.emit(d.id)
        elif k == Qt.Key_Escape and self.dragging is not None:
            self.cancel()
        elif k == Qt.Key_Escape and self.current:
            self.pick("")
        else:
            return False
        return True

    # -- Ziehen
    def drag(self, row, y):
        if self.dragging is None:
            self.dragging = row
            row.raise_()
            self.grabKeyboard()                            # Esc bricht ab, auch wenn der Fokus woanders steht
            self.setCursor(Qt.ClosedHandCursor)
        self._y = y
        self._roll.start()
        self._aim(y)

    def _aim(self, y):
        """Lücke unter der Maus -> Ziel; der Strich zeigt sie."""
        d, vis = self.dragging.d, self.lines
        if d.kind == "chapter":
            heads = [i for i, x in enumerate(vis) if x.kind == "chapter"]
            ends = heads[1:] + [len(vis)]
            spots = [(self.rows[vis[a].id].y(), vis[a].id) for a in heads] + \
                [(self._bottom(ends[-1] - 1), "")]
            at, before = min(spots, key=lambda s: abs(s[0] - y))
            self.goal = ("chapter", before)
        else:
            i = sum(1 for x in vis if y > self.rows[x.id].y() + self.rows[x.id].height() / 2)
            i = max(1, i)                                  # nie vor das erste Kapitel
            at = self._bottom(i - 1)
            self.goal = ("row", vis[i - 1].id)
        self.gap.setGeometry(24 if d.kind != "chapter" else 4, int(at) - 3, self.width() - 34, 8)
        self.gap.show()
        self.gap.raise_()

    def _bottom(self, i):
        w = self.rows[self.lines[i].id]
        return w.y() + w.height()

    def _autoscroll(self):
        area = self.parentWidget().parentWidget() if self.parentWidget() else None
        if self.dragging is None or not isinstance(area, QScrollArea):
            return self._roll.stop()
        y, sb = self._y - area.verticalScrollBar().value(), area.verticalScrollBar()
        d = -12 if y < 24 else 12 if y > area.viewport().height() - 24 else 0
        if d:
            old = sb.value()
            sb.setValue(old + d)
            self._y += sb.value() - old
            self._aim(self._y)

    def _end(self):
        self._roll.stop()
        self.gap.hide()
        self.releaseKeyboard()
        self.unsetCursor()
        row, goal, self.dragging, self.goal = self.dragging, self.goal, None, None
        return row, goal

    def cancel(self):
        if self.dragging is not None:
            self.dragging._press = None
            self._end()

    def drop(self):
        if self.dragging is None:
            return
        row, goal = self._end()
        d = row.d
        if goal[0] == "chapter":
            heads = [x.id for x in self.lines if x.kind == "chapter"]
            i = heads.index(d.id)
            if goal[1] != d.id and goal[1] != (heads[i + 1] if i + 1 < len(heads) else ""):
                self.chapter_moved.emit(d.id, goal[1])
        else:
            above = self.lines[[x.id for x in self.lines].index(d.id) - 1].id
            if goal[1] not in (d.id, above):
                self.moved.emit(d.id, goal[1])

    def keyPressEvent(self, ev):                           # nur während des Ziehens
        if ev.key() == Qt.Key_Escape:
            return self.cancel()
        super().keyPressEvent(ev)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            self.pick("")                                  # neben die Zeilen: ganzes Dokument

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.PaletteChange:
            self.update()
