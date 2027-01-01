"""Bausteine der neuen Tab-Oberfläche (Muster-Tab CV, Entwurf 4 „Ohne Leiste“ vom 22.12.2026): Messungen als Chips oben,
die Abbildung auf einer großen Fläche, unten eine Leiste mit Themen, rechts eine Karte mit dem gewählten Thema.

Die Felder sind **Spiegel**: jedes zeigt und ändert ein vorhandenes Bedienelement des Tabs (`src`), das verborgen weiter
den Zustand trägt. Rechnung, Zustandsschlüssel, Rückgängig und Export bleiben damit unverändert. `pull()` holt den Wert
des Trägers (auch nach Änderungen mit blockierten Signalen).

Farben kommen beim Zeichnen aus `STYLE.colors()`: der Wechsel hell/dunkel braucht keinen Neuaufbau."""
import html
import math
import os
import re

import numpy as np

from PySide6.QtCore import QEvent, QPoint, QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QFontMetricsF
from PySide6.QtGui import QColor, QFont, QFontMetrics, QGuiApplication, QPainter, QPen, QPixmap, QTextCursor, QTextDocument, QTextDocumentFragment
from PySide6.QtGui import QTextLayout, QTextOption
from PySide6.QtWidgets import (QBoxLayout, QAbstractButton, QAbstractSpinBox, QCheckBox, QComboBox, QDoubleSpinBox, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPlainTextEdit, QScrollArea, QScrollBar, QSizePolicy, QStyle, QStyleOptionComboBox, QStylePainter,
                               QTextEdit, QVBoxLayout, QWidget)
from shiboken6 import isValid

from elucida.app import style as STYLE
from elucida.app.i18n import T

CARD_W = 372                # Karte mit dem gewählten Thema
CARD_PAD = 18
CHIP_H = 34
DOCK_H = 52
HEAD_H = 44                                                  # Kopf der Karte: Titel mit 16 Luft oben und unten
FIELD_H = 32
# Ein Raster für alle Karten (Nutzerwunsch 2026-12-23): Zeilen FIELD_H hoch, dazwischen ROW_GAP; zwischen Blöcken aus mehreren
# Zeilen und vor Zwischenüberschriften BLOCK_GAP; nur Auswahllisten, deren Zeilen selbst eine Fläche haben, stehen dicht (DENSE)
ROW_PAD = 3, 4                                               # Luft über und unter dem Feld in der Zeile, dazu `ROW_GAP`: Raster 45
ROW_GAP, BLOCK_GAP, DENSE = 6, 16, 5
BLEED = 8                   # so weit reicht eine hinterlegte Fläche über den Text hinaus (Nutzerwunsch: nie bündig am Wort)
CTRL_W = 138                # Zahlenfeld mit − und + außerhalb einer Karte
WIDE_W = 200                # Wertespalte der Karte: Zahl, Auswahl und Text gleich breit (Nutzerwunsch), auch „von – bis“ zusammen
SWITCH_W = 34
_PIX = {}
BY_SETTING = False          # nur der Selbsttest: True = `ui/panel_cv` entscheidet, ohne Eintrag die frühere Oberfläche
# ohne Pfeile auch keinen Platz für sie: sonst steht die mittige Zahl links der Mitte
NO_ENDS = " QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { width: 0; border: none; }"


def enabled(settings):
    """Neue Oberfläche (Entwurf 4) an? Seit 2.0.0 immer; eine gespeicherte Einstellung aus der Probezeit zählt nicht mehr.
    `ELUCIDA_PANEL=0` zeigt beim Entwickeln die frühere, deren Code noch bis 2.1 bleibt."""
    env = os.environ.get("ELUCIDA_PANEL")
    if env in ("0", "1"):
        return env == "1"
    return not BY_SETTING or settings.value("ui/panel_cv", False, type=bool)


def tint(role, base="card", t=0.5):
    """Farbe zwischen zwei Rollen des Designs (t = Anteil von `role`)."""
    a, b = QColor(STYLE.colors()[base]), QColor(STYLE.colors()[role])
    return QColor(*(round(x + (y - x) * t) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3])))


def pix(name, color, size, ratio):
    """Symbol in fester Farbe, je Größe und Skalierung einmal gerechnet."""
    key = (name, QColor(color).name(), size, ratio)
    if key not in _PIX:
        p = QPixmap.fromImage(STYLE._render(name, key[1], round(size * ratio), stroke=1.7))
        p.setDevicePixelRatio(ratio)
        _PIX[key] = p
    return _PIX[key]


def draw_icon(p, w, name, color, rect, size=17):
    r = QRect(0, 0, size, size)
    r.moveCenter(rect.center())
    p.drawPixmap(r.topLeft(), pix(name, color, size, w.devicePixelRatioF()))


def _painter(w):
    p = QPainter(w)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    return p


def _focus_ring(_p, w, radius):
    """Eckenradius für den gemeinsamen Fokusring (`STYLE.FocusRing`); gezeichnet wird er dort, nicht im Widget."""
    w.focus_radius = radius


def floor_log10(v):
    return math.floor(math.log10(abs(v))) if v else 0


def elided(text, n):
    """Langer Dateiname: Mitte weg, Endung bleibt lesbar."""
    return text if len(text) <= n else text[:n - 9] + "…" + text[-8:]


def semibold(w, on=True):
    f = QFont(w.font())
    f.setWeight(QFont.DemiBold if on else QFont.Medium)
    w.setFont(f)
    return w


def on_canvas(color):
    """Kurvenfarbe, wie sie auf der Fläche steht (dunkler Canvas rechnet Farben um): Chip und Kurve gleich."""
    from elucida.app import canvas_theme as CANVAS
    c = QColor(color)
    if not CANVAS._dark or not c.isValid():
        return c
    return QColor(*(int(v) for v in CANVAS.dark_pixels(np.array([[c.red(), c.green(), c.blue()]], np.uint8))[0]))


def label(text="", role="text2", strong=False):
    """Beschriftung mit Formelsatz; Farbe als Rolle des Designs."""
    lb = STYLE.SciLabel(text)
    lb.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    lb.setProperty("strong", strong)
    ink(lb, role)
    return lb


def two_lines(t, fm, w):
    """Text auf zwei Zeilen der Breite `w` verteilt, möglichst nach einem Trennzeichen; passt er in eine, ist die zweite leer."""
    if fm.horizontalAdvance(t) <= w:
        return t, ""
    n = len(t)
    while n > 1 and fm.horizontalAdvance(t[:n]) > w:
        n -= 1
    n = max(t.rfind(x, n // 2, n) for x in " _-./") + 1 or n
    return t[:n].rstrip(), t[n:].lstrip()


class NameLabel(QLabel):
    """Name in einer Listenzeile (reiner Text): so breit wie der Platz, zu lang -> zweite Zeile, erst dann die Mitte weg."""

    def __init__(self, text="", role="text", right=False):
        super().__init__(text)
        self.role, self.right = role, right
        self.setTextFormat(Qt.PlainText)
        self.setMinimumWidth(40)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def _cut(self):
        """(erste, zweite) Zeile je Absatz, hintereinander."""
        return [x for t in self.text().split("\n") for x in two_lines(t, self.fontMetrics(), self.width())]

    def _fit(self):
        n = sum(bool(x) for x in self._cut())
        h = n * self.fontMetrics().lineSpacing() + 2 if n > 1 else 0
        if h != self.minimumHeight():
            self.setMinimumHeight(h)
            if self.isVisible():
                QTimer.singleShot(0, self, lambda: refit(self))

    def setText(self, text):
        super().setText(text)
        self._fit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit()

    def paintEvent(self, _ev):
        p, fm = QPainter(self), self.fontMetrics()
        p.setPen(QColor(STYLE.colors()[self.role]))
        t = "\n".join(fm.elidedText(x, Qt.ElideMiddle, self.width()) for x in self._cut() if x)
        p.drawText(self.rect(), (Qt.AlignRight if self.right else Qt.AlignLeft) | Qt.AlignVCenter, t)


def ink(lb, role):
    lb.setStyleSheet(f"color: {STYLE.colors()[role]}; background: transparent;"
                     + (" font-weight: 600;" if lb.property("strong") else ""))


# ---------------------------------------------------------------------------- Knöpfe
class Toggle(QAbstractButton):
    """Schalter an/aus; `src` = QCheckBox des Tabs (Spiegel) oder None."""

    def __init__(self, src=None, name="", parent=None):
        super().__init__(parent)
        self.src = src
        self.setCheckable(True)
        self.setFixedSize(SWITCH_W, 24)                       # Trefferfläche 24, gezeichnet 20 hoch
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(name or (src.text() if isinstance(src, QCheckBox) else ""))
        if src is not None:
            self.setToolTip(src.toolTip())
            self.toggled.connect(src.setChecked)
            src.toggled.connect(self.pull)
            self.pull()

    def setToolTip(self, tip):
        super().setToolTip(tip)
        if tip and not self.accessibleName():                 # Schalter in einer Liste: sein Hinweis ist sein Name
            self.setAccessibleName(tip)

    def pull(self, *_):
        if self.src is not None and self.isChecked() != self.src.isChecked():
            self.blockSignals(True)
            self.setChecked(self.src.isChecked())
            self.blockSignals(False)
            self.update()

    def sizeHint(self):
        return QSize(SWITCH_W, 24)

    def paintEvent(self, _ev):
        c, p, on = STYLE.colors(), _painter(self), self.isChecked()
        p.setOpacity(1.0 if self.isEnabled() else 0.45)
        p.setBrush(QColor(c["accent" if on else "control"]))
        p.drawRoundedRect(QRectF(0, 2, self.width(), 20), 10, 10)
        p.setBrush(QColor(c["on_accent"]))
        p.drawEllipse(QRectF(self.width() - 18 if on else 2, 4, 16, 16))
        _focus_ring(p, self, 10)


class Checks(QWidget):
    """Mehrere Möglichkeiten zum Ankreuzen (Kapitel, Formate, Nachweise): Kästchen in höchstens drei gleich breiten Spalten, so
    viele, wie der längste Text zulässt. Spiegel der Häkchen des Tabs; keine Pillen (Nutzerwunsch)."""

    def __init__(self, srcs, width=CARD_W - 2 * CARD_PAD):
        super().__init__()
        self.width_, self.boxes = width, []
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(12)
        self.grid.setVerticalSpacing(ROW_GAP)
        for src in srcs:
            cb = QCheckBox(src.text())
            cb.src = src
            cb.setToolTip(src.toolTip())
            cb.setCursor(Qt.PointingHandCursor)
            cb.setChecked(src.isChecked())
            cb.toggled.connect(src.setChecked)
            src.toggled.connect(cb.setChecked)
            self.boxes.append(cb)
        self.show_only(None)

    def show_only(self, when):
        """Nur Kästchen zeigen, für die when(Häkchen des Tabs) gilt; None = alle."""
        on = [cb for cb in self.boxes if when is None or when(cb.src)]
        for cb in self.boxes:
            self.grid.removeWidget(cb)
            cb.setParent(self)
            cb.setVisible(cb in on)
        wide = max((cb.sizeHint().width() for cb in on), default=1) + 6
        n = max(1, min(3, (self.width_ + 12) // (wide + 12)))
        for i in range(3):
            self.grid.setColumnStretch(i, 1 if i < n else 0)
        for i, cb in enumerate(on):
            self.grid.addWidget(cb, i // n, i % n)
        STYLE.set_shown(self, bool(on))


class IconButton(QAbstractButton):
    """Knopf nur aus einem Symbol; Fläche erst unter der Maus. danger: rot unter der Maus (löschen)."""

    def __init__(self, name, tip, danger=False, off_name=None, role="text2", parent=None):
        super().__init__(parent)
        self.name, self.off_name, self.danger, self.role = name, off_name, danger, role
        self.setFixedSize(30, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.set_tip(tip)
        self.setCheckable(off_name is not None)

    def set_tip(self, tip):
        self.setToolTip(tip)
        self.setAccessibleName(tip)

    def set_icon(self, name):
        self.name = name
        self.update()

    def sizeHint(self):
        return QSize(30, 30)

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), _painter(self)
        hot = self.isEnabled() and (self.underMouse() or self.isDown())
        color = QColor(c["text"] if hot else c[self.role] if self.isEnabled() else c["disabled"])
        if hot:
            red = QColor(c["warn"])
            if self.danger:
                color = red
                red.setAlpha(38)
            p.setBrush(red if self.danger else tint("sel", t=0.8))
            p.drawRoundedRect(QRectF(self.rect()), 8, 8)
        off = self.off_name is not None and not self.isChecked()
        draw_icon(p, self, self.off_name if off else self.name, c["disabled"] if off and not hot else color, self.rect())
        _focus_ring(p, self, 8)


class TextButton(QAbstractButton):
    """Symbol + Text. soft: getönte Fläche (hinzufügen), sonst nur Schrift in Akzentfarbe; mit Papierkorb (entfernen)
    grau, erst unter der Maus rot."""

    most = 0                                                  # Knopf mit einem Namen (Datei, Eintrag): ab hier zweite Zeile

    def __init__(self, text, icon=None, soft=False, tip="", parent=None):
        super().__init__(parent)
        self.icon_name, self.soft = icon, soft
        if icon == "open":                                    # zeigt nach der Wahl den Dateinamen
            self.most = WIDE_W - 22
        if icon == "trash":                                   # als Erstes: sonst bekäme der nächste Eintrag den getippten Namen
            self.clicked.connect(lambda: commit_field(self))
        self.setText(text)
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        semibold(self)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self):
        fm, a, b = self._lines()
        w = max(fm.horizontalAdvance(a), min(fm.horizontalAdvance(b), self.most)) + (22 if self.icon_name else 0)
        if b:
            return QSize(w + 4, 2 * fm.lineSpacing() + 6)
        return QSize(w + (22 if self.soft else 4), 30 if self.soft else 26)

    def _lines(self):
        fm, t = QFontMetrics(self.font()), self.text()
        return (fm, *(two_lines(t, fm, self.most) if self.most else (t, "")))

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), _painter(self)
        hot = self.underMouse() and self.isEnabled()
        dark = QColor(c["card"]).lightness() < 128
        color = QColor(c["disabled"]) if not self.isEnabled() else \
            tint("text", "accent", 0.45 if dark else 0.25 if self.soft else 0.0) if not hot or self.soft else QColor(c["text"])
        if self.icon_name == "trash" and self.isEnabled():
            color = QColor(c["warn" if hot else "text2"])
        r, x = self.rect(), -2 if self.icon_name else 0       # Symbol beginnt an der Kante der Beschriftungen (2 px Luft im Symbol)
        if self.soft:
            p.setBrush(tint("accent", t=0.26 if hot else 0.16))
            p.drawRoundedRect(QRectF(r), 8, 8)
            x = 9
        if self.icon_name:
            draw_icon(p, self, self.icon_name, color, QRect(x, 0, 16, r.height()), 16)
            x += 21
        p.setPen(color)
        p.setFont(self.font())
        fm, a, b = self._lines()
        p.drawText(QRect(x, 0, r.width() - x, r.height()), Qt.AlignVCenter | Qt.AlignLeft,
                   a + ("\n" + fm.elidedText(b, Qt.ElideMiddle, self.most) if b else ""))
        _focus_ring(p, self, 8)


class _Part(QAbstractButton):
    """Ein Teil eines Umschalters für Tastatur und Bildschirmleser: Optionsfeld mit Name und Zustand. Zeichnen und Maus
    bleiben beim Umschalter."""

    def __init__(self, owner, i):
        super().__init__(owner)
        self.owner, self.i = owner, i
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.clicked.connect(lambda: owner.choose(i))
        self.show()

    def sizeHint(self):
        return self.size()

    def paintEvent(self, _ev):
        pass

    def keyPressEvent(self, ev):
        n, i = len(self.owner.parts), self.owner.parts.index(self)
        to = {Qt.Key_Left: i - 1, Qt.Key_Up: i - 1, Qt.Key_Right: i + 1, Qt.Key_Down: i + 1, Qt.Key_Home: 0, Qt.Key_End: n - 1}.get(ev.key())
        if to is None:
            return super().keyPressEvent(ev)
        self.owner.choose(min(n - 1, max(0, to)))


class Parts:
    """Mischklasse eines gezeichneten Umschalters: `sync_parts` hält je Teil einen unsichtbaren Knopf bereit; nur der gewählte ist
    ein Halt der Tab-Taste, Pfeiltasten, Pos1 und Ende wechseln (`choose` des Umschalters)."""
    parts = ()

    def sync_parts(self, names, current, rects, radius=8):
        if len(self.parts) != len(names):
            for b in self.parts:
                b.hide()
                b.deleteLater()
            self.parts = [_Part(self, i) for i in range(len(names))]
        inside = any(b.hasFocus() for b in self.parts)
        for i, (b, name, r) in enumerate(zip(self.parts, names, rects)):
            b.focus_radius = radius
            if b.accessibleName() != name:
                b.setAccessibleName(name)
            if b.geometry() != r:
                b.setGeometry(r)
            b.setChecked(i == current)
        for i, b in enumerate(self.parts):                    # Qt verschiebt den Halt nur bei einem Klick mit
            b.setFocusPolicy(Qt.TabFocus if i == current else Qt.NoFocus)
        if 0 <= current < len(self.parts):
            self.setFocusProxy(self.parts[current])
            if inside and not self.parts[current].hasFocus():
                self.parts[current].setFocus(Qt.TabFocusReason)


class Segment(Parts, QWidget):
    """Umschalter über die ganze Breite, gleich breite Teile, nur Text; items = [Text]; changed(Nummer)."""
    changed = Signal(int)

    def __init__(self, items, parent=None):
        super().__init__(parent)
        self.items, self.current, self._hot, self.marks = items, 0, -1, set()
        self.setFixedHeight(36)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self._parts_now()

    def _parts_now(self):
        """Teile für Tastatur und Bildschirmleser; der blaue Punkt steht im Namen."""
        self.sync_parts([plain(t) + (f" ({T('acc_new')})" if i in self.marks else "") for i, t in enumerate(self.items)],
                        self.current, [self._cell(i).toRect() for i in range(len(self.items))], 7)

    def choose(self, i):
        self.set_current(i)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._parts_now()

    def set_items(self, items, current, marks=()):
        """Andere Texte (Ergebnisseiten); marks: Nummern mit blauem Punkt. Breite nach dem längsten Text."""
        if (items, current, set(marks)) != (self.items, self.current, self.marks):
            self.items, self.current, self.marks = items, current, set(marks)
            f = QFont(self.font())
            f.setWeight(QFont.DemiBold)
            ws = [QFontMetrics(f).horizontalAdvance(x) for x in items or [""]]
            self.cells = [w + 26 for w in ws] if len(ws) > 4 else [max(ws) + 30] * len(ws)   # viele Seiten: je nach Text
            self.setFixedWidth(sum(self.cells) + 6)
            self._parts_now()
            self.update()

    def set_current(self, i, tell=True):
        if i != self.current:
            self.current = i
            self._parts_now()
            self.update()
            if tell:
                self.changed.emit(i)

    cells = ()                                                # Breite je Teil, leer = gleich breit

    def _cell(self, i):
        ws = self.cells if len(self.cells) == len(self.items) else [(self.width() - 6) / len(self.items)] * len(self.items)
        return QRectF(3 + sum(ws[:i]), 3, ws[i], self.height() - 6)

    def _at(self, x):
        return next((i for i in range(len(self.items)) if x < self._cell(i).right()), len(self.items) - 1)

    def mousePressEvent(self, ev):
        self.set_current(self._at(ev.position().x()))

    def mouseMoveEvent(self, ev):
        self._hot = self._at(ev.position().x())
        self.update()

    def leaveEvent(self, _ev):
        self._hot = -1
        self.update()

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), _painter(self)
        p.setBrush(QColor(c["field"]))
        p.setPen(QPen(QColor(c["border"]), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
        for i, text in enumerate(self.items):
            on, r = i == self.current, self._cell(i)
            if on:
                p.setPen(QPen(QColor(c["border_strong"]), 1))
                p.setBrush(QColor(c["sel"]))
                p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 7, 7)
            f = QFont(self.font())
            f.setWeight(QFont.DemiBold if on else QFont.Medium)
            p.setFont(f)
            p.setPen(QColor(c["text"] if on or i == self._hot else c["text2"]))
            p.drawText(r, Qt.AlignCenter, text)
            if i in self.marks:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(c["accent"]))
                p.drawEllipse(QRectF(r.right() - 11, r.top() + 5, 6, 6))


class Choice(Segment):
    """Umschalter als Spiegel einer kurzen Auswahlliste `src`, mit eigenen kurzen Texten."""

    def __init__(self, src, texts):
        super().__init__(texts)
        self.src = src
        self.changed.connect(src.setCurrentIndex)
        src.currentIndexChanged.connect(self.pull)
        self.pull()

    def pull(self, *_):
        self.set_current(self.src.currentIndex(), tell=False)


# ---------------------------------------------------------------------------- Felder
def _quiet_wheel(w, ev):
    """Mausrad über einem Feld ohne Fokus rollt die Spalte, statt still einen Wert zu ändern."""
    if ev.type() == QEvent.Wheel and not w.hasFocus():
        ev.ignore()
        return True
    return False


def _twin(src):
    """Leeres Zahlenfeld derselben Art wie `src` (auch TrimSpin) mit seinen Grenzen, Stellen und Einheiten."""
    sp = type(src)()
    if hasattr(src, "decimals"):
        sp.setDecimals(src.decimals())
    sp.setRange(src.minimum(), src.maximum())
    sp.setSingleStep(src.singleStep())
    sp.setPrefix(src.prefix())
    sp.setSuffix(src.suffix())
    sp.setSpecialValueText(src.specialValueText())
    sp.setToolTip(src.toolTip())
    return sp


class Stepper(QWidget):
    """[ − | Wert | + ]. `src` = Zahlenfeld des Tabs. start: Funktion -> Wert, bei dem „+“ aus „auto“ heraus beginnt.
    ends=False: nur das Feld (Paare von–bis)."""

    def __init__(self, src, width=CTRL_W, start=None, ends=True, parent=None):
        super().__init__(parent)
        self.src, self.start = src, start
        self.setFixedSize(width, FIELD_H)
        sp = self.spin = self._make(src)
        sp.setButtonSymbols(QAbstractSpinBox.NoButtons)
        sp.setAlignment(Qt.AlignCenter)
        sp.setKeyboardTracking(False)                         # beim Tippen erst am Ende übernehmen
        sp.setFocusPolicy(Qt.StrongFocus)
        sp.setFrame(False)
        sp.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)   # ganze Feldhöhe anklickbar
        sp.setStyleSheet("QAbstractSpinBox { background: transparent; border: none; padding: 0; min-height: 0; font-weight: 600; }" + NO_ENDS)
        semibold(sp)
        sp.setProperty("mid", True)
        sp.setProperty("fieldw", width - (62 if ends else 2))
        lay = QHBoxLayout(self)
        lay.setContentsMargins(1, 1, 1, 1)
        lay.setSpacing(0)
        self.b_down, self.b_up = _StepEnd("minus", True), _StepEnd("add", False)
        self.b_down.clicked.connect(lambda: self.step(-self._times()))
        self.b_up.clicked.connect(lambda: self.step(self._times()))
        lay.addWidget(self.b_down)
        lay.addWidget(sp, 1)
        lay.addWidget(self.b_up)
        self.b_down.setVisible(ends)
        self.b_up.setVisible(ends)
        if src.specialValueText():
            STYLE.SpecialReset(sp)
        sp.installEventFilter(self)
        sp.valueChanged.connect(self._push)
        src.valueChanged.connect(self.pull)
        self.pull()

    def _make(self, src):
        return _twin(src)

    def _suffix(self):
        return self.src.suffix()

    @staticmethod
    def _times():
        """Umschalt-Klick: zehn Schritte (macOS-Vorgabe für Stepper)."""
        return 10 if QGuiApplication.keyboardModifiers() & Qt.ShiftModifier else 1

    def step(self, d):
        sp = self.spin
        if d > 0 and self.start is not None and sp.specialValueText() and sp.value() <= sp.minimum():
            sp.setValue(self.start())
        else:
            sp.stepBy(d)

    def _push(self, v):
        self.src.setValue(v)
        self._ends()

    def _ends(self):
        self.b_down.setEnabled(self.isEnabled() and self.spin.value() > self.spin.minimum())
        self.b_up.setEnabled(self.isEnabled() and self.spin.value() < self.spin.maximum())

    def pull(self, *_):
        sp, src = self.spin, self.src
        sp.blockSignals(True)
        if hasattr(src, "decimals") and sp.decimals() != src.decimals():      # sonst rundet das Feld die Grenzen (Isowert 1e-5 auf 0)
            sp.setDecimals(src.decimals())
        sp.setRange(src.minimum(), src.maximum())
        if sp.suffix() != self._suffix():                     # Einheit kommt erst mit den Daten
            sp.setSuffix(self._suffix())
        if sp.value() != src.value():
            sp.setValue(src.value())
        sp.blockSignals(False)
        if getattr(sp, "_special_reset", None) is not None:
            sp._special_reset.sync()
        self._ends()

    def eventFilter(self, w, ev):
        if _quiet_wheel(w, ev):
            return True
        if ev.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self.update()
        return False

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.EnabledChange and hasattr(self, "b_up"):
            self._ends()

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), _painter(self)
        p.setBrush(QColor(c["field"]))
        p.setPen(QPen(QColor(c["accent"] if self.spin.hasFocus() else c["control"]), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)


class _TrimBox(QDoubleSpinBox):
    """Zeigt nur die nötigen Stellen („1“, nicht „1.000“)."""

    def textFromValue(self, v):
        t = super().textFromValue(v)
        return t.rstrip("0").rstrip(".") if "." in t else t


class Entry(Stepper):
    """Messgröße zum Eintippen (Konzentration, Ladung …): kein − und +, Zahl links, Einheit grau rechts im Feld. Ohne
    Angabe steht grau `missing` darin (None = der Sondertext der Vorlage, etwa ein automatischer Wert). `src` ist ein
    Zahlenfeld oder ein Textfeld (ε, Φ, Molmasse: der Tab liest die Zahl selbst; `unit` nennt dann die Einheit). Gibt der
    Tab das Feld nicht frei, steht nur der Wert da, ohne Rahmen und rechtsbündig wie die Ergebnisse der Karte."""

    def __init__(self, src, missing=None, width=CTRL_W, trim=True, unit="", parent=None):
        self.unit, self.missing, self.trim, self.unit_text = None, missing, trim, unit   # trim=False: immer alle Stellen (m/z)
        self.is_text, self.locked = isinstance(src, QLineEdit), None
        if self.is_text:
            self._of_line(src, width, parent)
        else:
            super().__init__(src, width, ends=False, parent=parent)
            sp = self.spin
            if missing and sp.specialValueText():
                sp.setSpecialValueText(missing)
            sp.setAlignment(Qt.AlignLeft)
            r = getattr(sp, "_special_reset", None)
            if r is not None:
                sp.lineEdit().removeAction(r.act)             # Feld leeren genügt, ein Symbol daneben stört die Einheit
        self.unit = label("", "text2")
        self.layout().setContentsMargins(10, 1, 10, 1)
        self.layout().setSpacing(6)
        self.layout().addWidget(self.unit)
        self.pull()

    def _of_line(self, src, width, parent):
        """Rahmen um ein Textfeld (`Line`: schreibt nur Geändertes, beim Verlassen und mit Enter)."""
        QWidget.__init__(self, parent)
        self.src, self.start = src, None
        self.setFixedSize(width, FIELD_H)
        sp = self.spin = Line.of(src, grow=False)
        sp.setMinimumSize(0, 0)
        sp.setMaximumSize(16777215, 16777215)
        sp.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)
        sp.setFrame(False)
        sp.setPlaceholderText(self.missing or src.placeholderText())
        sp.installEventFilter(self)
        sp.textChanged.connect(self._ends)
        src.textChanged.connect(self.pull)
        QHBoxLayout(self).addWidget(sp, 1)

    def _make(self, src):
        sp = _TrimBox() if isinstance(src, QDoubleSpinBox) and self.trim else type(src)()
        if isinstance(src, QDoubleSpinBox):
            sp.setDecimals(src.decimals())
        sp.setRange(src.minimum(), src.maximum())
        sp.setSingleStep(src.singleStep())
        sp.setSpecialValueText(src.specialValueText())
        sp.setToolTip(src.toolTip())
        return sp

    def _suffix(self):
        return ""

    def pull(self, *_):
        if self.is_text:
            self.spin.pull()
            self._ends()
        else:
            super().pull()

    def step(self, d):
        if not self.is_text:
            super().step(d)

    def is_open(self):
        """Noch keine Angabe (leer bzw. Sondertext)?"""
        if self.is_text:
            return not self.spin.text()
        return bool(self.spin.specialValueText()) and self.spin.value() <= self.spin.minimum()

    def _ends(self, *_):
        if not self.is_text:
            super()._ends()
        if self.unit is not None:
            unit = self.unit_text or ("" if self.is_text else self.src.suffix().strip())
            self.unit.setText(unit)
            self.unit.setVisible(bool(unit) and (bool(self.missing) or not self.is_open()))
            want = "text2" if self.is_open() else "text"
            if self.spin.property("role") != want:
                self.spin.setProperty("role", want)
                semibold(self.spin, want == "text")
                self.spin.setStyleSheet("%s { background: transparent; border: none; padding: 0; min-height: 0; color: %s; font-weight: %d; }"
                                        % ("QLineEdit" if self.is_text else "QAbstractSpinBox", STYLE.colors()[want],
                                           600 if want == "text" else 500) + NO_ENDS)
            self._lock()

    def _lock(self):
        """Der Tab sperrt das Feld (Wert kommt von anderswo): nur zeigen, nicht wie ein Eingabefeld aussehen."""
        on = self.src.isReadOnly() or self.src.testAttribute(Qt.WA_ForceDisabled)
        if on != self.locked:
            self.locked = on
            self.spin.setReadOnly(on)
            self.spin.setFocusPolicy(Qt.NoFocus if on else Qt.StrongFocus)
            self.spin.setAttribute(Qt.WA_TransparentForMouseEvents, on)
            self.spin.setAlignment((Qt.AlignRight if on else Qt.AlignLeft) | Qt.AlignVCenter)
            self.layout().setContentsMargins(0 if on else 10, 1, 0 if on else 10, 1)
            self.update()

    def paintEvent(self, ev):
        if not self.locked:
            super().paintEvent(ev)

    def eventFilter(self, w, ev):
        if ev.type() == QEvent.FocusIn and self.is_open() and not self.is_text:
            QTimer.singleShot(0, w, w.selectAll)              # erste Ziffer ersetzt „eintragen“
        return super().eventFilter(w, ev)

    def mousePressEvent(self, ev):
        if not self.locked:
            self.spin.setFocus(Qt.MouseFocusReason)           # Klick auf die Einheit meint das Feld
        super().mousePressEvent(ev)


class _StepEnd(QAbstractButton):
    """„−“ bzw. „+“ am Rand eines Steppers; gedrückt halten zählt weiter."""

    def __init__(self, name, left, parent=None):
        super().__init__(parent)
        self.name, self.left = name, left
        self.setFixedWidth(30)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setAutoRepeat(True)
        self.setAutoRepeatDelay(350)

    def sizeHint(self):
        return QSize(30, 30)

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), _painter(self)
        if self.underMouse() and self.isEnabled():
            p.setBrush(tint("sel", t=0.8))
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2, 2, -2, -2), 5, 5)
        draw_icon(p, self, self.name, c["text" if self.underMouse() else "text2"] if self.isEnabled() else c["disabled"],
                  self.rect(), 14)


class Select(QComboBox):
    """Auswahlliste als Spiegel von `src`; texts: eigene kurze Texte {Daten: Text}. Ohne `src`: gewöhnliche Liste, die
    `picked(Daten)` meldet und mit `set_items`/`show_data` gefüllt wird."""
    picked = Signal(object)

    def __init__(self, src=None, width=CTRL_W, texts=None, parent=None):
        super().__init__(parent)
        self.src, self.texts = src, texts or {}
        self.setFixedSize(width, FIELD_H)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.setFocusPolicy(Qt.StrongFocus)
        self.activated.connect(self._push)
        self.currentTextChanged.connect(self.room)
        if src is not None:
            self.setToolTip(src.toolTip())
            src.currentIndexChanged.connect(self.pull)
            self.pull()

    def _push(self, i):
        if self.src is not None:
            self.src.setCurrentIndex(i)
            self.src.activated.emit(i)                        # Listen, die nur auf die Wahl des Nutzers hören
            self.pull()
        self.picked.emit(self.itemData(i))

    def set_items(self, items):
        """[(Text, Daten)]; die Liste wird nur neu gefüllt, wenn sie sich geändert hat."""
        if items != [(self.itemText(i), self.itemData(i)) for i in range(self.count())]:
            self.blockSignals(True)
            self.clear()
            for t, d in items:
                self.addItem(t, d)
            self.blockSignals(False)
            self.view().setMinimumWidth(max([QFontMetrics(self.font()).horizontalAdvance(t) for t, _ in items] + [0]) + 40)

            self.room()

    def show_data(self, data):
        self.setCurrentIndex(next((i for i in range(self.count()) if self.itemData(i) == data), -1))

    def room(self, *_):
        """Langer Eintrag: die Beschriftung rückt über das Feld, das dann die ganze Zeile nimmt (Nutzerwunsch 2026-12-24)."""
        w = self.parentWidget()
        if not getattr(w, "side", False):
            return
        opt = QStyleOptionComboBox()
        QComboBox.initStyleOption(self, opt)
        free = self.style().subControlRect(QStyle.CC_ComboBox, opt, QStyle.SC_ComboBoxEditField, self).width() - 4 + WIDE_W - self.width()
        lay, long = QWidget.layout(w), QFontMetrics(self.font()).horizontalAdvance(self.currentText()) > free
        if long != (lay.direction() == QBoxLayout.TopToBottom):
            lay.setDirection(QBoxLayout.TopToBottom if long else QBoxLayout.LeftToRight)
            lay.setSpacing(ROW_GAP if long else 8)
            self.setFixedWidth(CARD_W - 2 * CARD_PAD if long else WIDE_W)
            QTimer.singleShot(0, self, lambda: refit(self))

    def pull(self, *_):
        s = self.src
        if s is None:
            return
        self.set_items([(self.texts.get(s.itemData(i), s.itemText(i)), s.itemData(i)) for i in range(s.count())])
        if self.currentIndex() != s.currentIndex():
            self.setCurrentIndex(s.currentIndex())

    def wheelEvent(self, ev):
        if not _quiet_wheel(self, ev):
            super().wheelEvent(ev)

    def initStyleOption(self, opt):
        """Zu langer Eintrag endet mit „…“ statt mitten im Buchstaben; der ganze Text steht in der Liste und im Tooltip."""
        super().initStyleOption(opt)
        if self.currentIndex() < 0:
            opt.currentText = self.placeholderText()
        r = self.style().subControlRect(QStyle.CC_ComboBox, opt, QStyle.SC_ComboBoxEditField, self)
        opt.currentText = QFontMetrics(self.font()).elidedText(opt.currentText, Qt.ElideRight, max(20, r.width() - 4))

    def paintEvent(self, _ev):
        opt, p = QStyleOptionComboBox(), QStylePainter(self)
        self.initStyleOption(opt)
        p.drawComplexControl(QStyle.CC_ComboBox, opt)
        p.drawControl(QStyle.CE_ComboBoxLabel, opt)


def commit_field(near):
    """Offene Eingabe im Fenster von `near` übernehmen, bevor die Auswahl wechselt: Chips und Zeichenfläche nehmen beim Klick
    keinen Fokus, der getippte Name ginge sonst an den neu gewählten Eintrag."""
    w = near.window().focusWidget()
    if w is not None and isinstance(w, (QLineEdit, QPlainTextEdit, QTextEdit, QAbstractSpinBox)):
        w.clearFocus()


class Line(QLineEdit):
    """Textfeld als Spiegel eines Textfelds oder über get/set; gilt beim Verlassen und mit Enter."""

    GROW = 100                                                # ab dieser Breite bricht das Feld um und wächst (`LongLine`)

    @staticmethod
    def of(src, width=WIDE_W, grow=None):
        chem = isinstance(src, STYLE.ChemEdit)
        w = LongLine(chem) if (width >= Line.GROW if grow is None else grow) else _chem_line() if chem else Line()
        w._setup(src.text, lambda t: (src.setText(t), src.editingFinished.emit()), width, src.placeholderText())
        w.src = src
        w.setToolTip(src.toolTip())
        return w

    @staticmethod
    def on(get, put, width=WIDE_W, hint="", grow=None):
        w = LongLine() if (width >= Line.GROW if grow is None else grow) else Line()
        w._setup(get, put, width, hint)
        return w

    def _setup(self, get, put, width, hint):
        self.get, self.put = get, put
        self.setFixedSize(width, FIELD_H)
        self.setPlaceholderText(hint)
        self.editingFinished.connect(self._push)
        self.pull()

    def _push(self):
        if self.text() != self.get():
            self.put(self.text())

    def pull(self, *_):
        if not self.hasFocus() and self.text() != self.get():
            self.setText(self.get())
            self.setCursorPosition(0)


def _chem_line():
    class ChemLine(STYLE.ChemEdit):
        _setup, _push, pull = Line._setup, Line._push, Line.pull
    return ChemLine("")


class LongLine(QPlainTextEdit):
    """Textfeld wie `Line`, das bei langem Text umbricht und Zeilen dazugewinnt (Nutzerwunsch 2026-12-24). Es bleibt ein
    einzeiliger Text: Enter übernimmt, eingefügte Umbrüche werden Leerzeichen. chem: Ziffern wie in `STYLE.ChemEdit`."""
    editingFinished, returnPressed = Signal(), Signal()
    PAD = 10

    def __init__(self, chem=False):
        super().__init__()
        self.chem, self._busy = chem, False
        c = STYLE.colors()
        self.setStyleSheet(
            f"QPlainTextEdit {{ background: {c['field']}; border: 1px solid {c['control']}; border-radius: {STYLE.FIELD_RADIUS}px; padding: 0; }}"
            f" QPlainTextEdit:focus {{ border-color: {c['accent']}; }}"
            f" QPlainTextEdit:disabled {{ color: {c['disabled']}; background: {c['alt']}; }}")
        self.document().setDocumentMargin(0)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self.setTabChangesFocus(True)
        self.textChanged.connect(self._changed)

    _setup, _push, pull = Line._setup, Line._push, Line.pull

    def text(self):
        t = self.toPlainText().replace("\n", " ")
        return t.translate(STYLE._PLAIN_DIGITS) if self.chem else t

    def setText(self, text):
        text = " ".join(str(text or "").splitlines())
        self.setPlainText(STYLE.ChemEdit._shown(text) if self.chem else text)

    def setPlaceholderText(self, text):
        super().setPlaceholderText(re.sub(r"(?<=[A-Za-z])-1\b", "⁻¹", STYLE.ChemEdit._shown(text)) if self.chem else text)
        self.fit()

    def setCursorPosition(self, n):
        c = self.textCursor()
        c.setPosition(min(n, len(self.toPlainText())))
        self.setTextCursor(c)

    def cursorPosition(self):
        return self.textCursor().position()

    def setAlignment(self, a):
        o = self.document().defaultTextOption()
        o.setAlignment(a & Qt.AlignHorizontal_Mask)
        self.document().setDefaultTextOption(o)

    def alignment(self):
        return self.document().defaultTextOption().alignment() | Qt.AlignVCenter

    def _changed(self):
        if self._busy:
            return
        if self.chem and self.hasFocus():
            now = self.toPlainText()
            new = STYLE.ChemEdit._shown(now)
            if new != now and len(new) == len(now):          # nur Ziffern wechseln ihre Form, der Cursor bleibt
                self._busy = True
                c = QTextCursor(self.document())
                c.joinPreviousEditBlock()
                for i, (a, b) in enumerate(zip(now, new)):
                    if a != b:
                        c.setPosition(i)
                        c.setPosition(i + 1, QTextCursor.KeepAnchor)
                        c.insertText(b)
                c.endEditBlock()
                self._busy = False
        self.fit()

    def lines(self):
        """Zeilen, die der Text (leer: das Beispiel) bei der jetzigen Breite braucht."""
        lay = QTextLayout(self.toPlainText() or self.placeholderText(), self.font())
        lay.setTextOption(QTextOption(self.document().defaultTextOption()))
        lay.beginLayout()
        n = 0
        while True:
            ln = lay.createLine()
            if not ln.isValid():
                break
            ln.setLineWidth(max(20, self.width() - 2 * self.PAD))
            n += 1
        lay.endLayout()
        return max(1, n)

    def fit(self):
        ls, n = math.ceil(QFontMetricsF(self.font()).lineSpacing()), self.lines()
        top = max(0, (FIELD_H - 2 - ls) // 2)
        self.setViewportMargins(self.PAD - 1, top, self.PAD - 1, max(0, FIELD_H - 3 - ls - top))    # 1 px mehr: rollt nie
        h = FIELD_H + (n - 1) * ls
        if h != self.height() or self.minimumHeight() != h:
            self.setFixedHeight(h)
            QTimer.singleShot(0, self, lambda: refit(self))   # auch verborgen: sonst behielte die Zeile ihre alte Höhe

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.size().width() != ev.oldSize().width():
            self.fit()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.FontChange:
            self.fit()

    def keyPressEvent(self, ev):
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.returnPressed.emit()
            self.editingFinished.emit()
            return
        super().keyPressEvent(ev)

    def insertFromMimeData(self, src):
        self.textCursor().insertText(" ".join(src.text().split("\n")).replace("\r", "").strip("\t"))

    def wheelEvent(self, ev):
        ev.ignore()                                          # das Rad rollt die Karte

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        if ev.reason() != Qt.PopupFocusReason:
            self.editingFinished.emit()


class Number(QDoubleSpinBox):
    """Zahl ohne Pfeile, mittig. set_value zeigt einen Wert ohne Meldung; `own` = eigener Wert (volle Textfarbe),
    sonst der automatisch gewählte in Grau. edited(Wert) nur nach einer Eingabe."""
    edited = Signal(float)

    def __init__(self, decimals=2, lo=-1e9, hi=1e9, step=0.05, width=92, tip="", trim=False, parent=None):
        super().__init__(parent)
        self.trim = trim                                     # nur die nötigen Stellen zeigen („2.5“, nicht „2.5000“)
        self.setDecimals(decimals)
        self.setRange(lo, hi)
        self.setSingleStep(step)
        self.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.setAlignment(Qt.AlignCenter)
        self.setKeyboardTracking(False)
        self.setFixedSize(width, FIELD_H)
        self.setProperty("fieldw", width)                    # Breite bleibt (STYLE.tidy, _WheelGuard)
        self.setProperty("mid", True)
        self.setToolTip(tip)
        self.setFocusPolicy(Qt.StrongFocus)
        self._own = None
        self.valueChanged.connect(self.edited)
        self.set_value(0.0, True)

    def textFromValue(self, v):
        t = super().textFromValue(v)
        return t.rstrip("0").rstrip(".") if self.trim and "." in t else t

    pad, unit = "2px 4px", None

    def set_unit(self, text):
        """Einheit grau rechts im Feld, die Zahl links (wie `Entry`): so bleibt das Feld so breit wie die übrigen."""
        self.unit = label(text, "text2")
        self.unit.setParent(self)
        self.unit.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.pad, own = f"2px {self.unit.sizeHint().width() + 14}px 2px 9px", self._own
        self._own = None
        self.set_value(self.value(), own)
        self._place_unit()

    def _place_unit(self):
        n = self.unit.sizeHint().width()
        self.unit.setGeometry(self.width() - n - 11, 1, n, self.height() - 2)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.unit is not None:
            self._place_unit()

    bad = False                                              # Eingabe nicht übernommen: Rand in der Warnfarbe

    def set_bad(self, on):
        if on != self.bad:
            self.bad, own = on, self._own
            self._own = None
            self.set_value(self.value(), own)

    def set_value(self, v, own=True):
        self.blockSignals(True)
        self.setValue(v)
        self.blockSignals(False)
        if getattr(self, "_special_reset", None) is not None:
            self._special_reset.sync()
        if own != self._own:
            self._own = own
            self.setStyleSheet("QAbstractSpinBox { padding: %s; color: %s; %s}"
                               % (self.pad, STYLE.colors()["text" if own else "text2"],
                                  "border-color: %s; " % STYLE.colors()["warn"] if self.bad else "") + NO_ENDS)

    def wheelEvent(self, ev):
        if not _quiet_wheel(self, ev):
            super().wheelEvent(ev)


_ABBR = {"vs", "ca", "bzw", "vgl", "evtl", "ggf", "inkl", "incl", "approx", "resp", "al", "Abb", "Fig", "Nr", "No", "Ref", "etc", "max", "min"}


def note_items(text):
    """Aussagen eines Hinweises: je Zeile, in langen Texten je Satz. Auszeichnung (<i>, <sub> …) bleibt ganz."""
    out = []
    long = len(plain(text)) > Note.LONG
    for ln in re.split(r"\n|<br\s*/?>", text or ""):
        start = 0
        for m in re.finditer(r"\.\s+(?=[A-ZÄÖÜ„“<]|k⁰)", ln) if long else ():
            part = ln[start:m.start() + 1]
            word = re.split(r"[\s(]", plain(part)[:-1])[-1]
            if word in _ABBR or re.fullmatch(r"\w|\d+", word) or \
                    any(part.count(f"<{t}>") != part.count(f"</{t}>") for t in ("i", "b", "sub", "sup", "span", "a")):
                continue
            out.append(part)
            start = m.end()
        out.append(ln[start:])
    return [x.strip() for x in out if x.strip()]


class Note(STYLE.HintLabel):
    """Hinweis als Spiegel eines Hinweises im Tab; leer = keine Zeile. Ein kurzer steht als schlichte Zeile da; mehrere
    Aussagen werden Absätze mit Luft und einer Linie links, „Bezeichnung: Wert“ hebt den Wert ab (Nutzerwunsch 2026-12-24).
    boxed: Text für die SI, gerahmt wie die SI-Zeilen."""
    LONG = 100                                                # Zeichen, etwa zwei Zeilen der Karte

    def __init__(self, src, css=None, parent=None, boxed=False):
        super().__init__("", parent)
        self.src, self._css, self._live = src, None, css is None and isinstance(src, QLabel)
        self.boxed, self._block = boxed, False
        self.setWordWrap(True)
        self._paint_css(css or STYLE.HINT_CSS)
        self.sync_align()
        self.pull()

    def _paint_css(self, css):
        if css != self._css:
            self._css = css
            self._dress()

    def _dress(self):
        c = STYLE.colors()
        if self.boxed:
            return self.setStyleSheet(f"QLabel {{ color: {c['text']}; background: {c['field']}; border: 1px solid {c['control']};"
                                      " border-radius: 7px; padding: 8px 10px; }")
        own = re.search(r"#[0-9a-fA-F]{6}", self._css)
        self.setStyleSheet(self._css + (f" border: none; border-left: 2px solid {own[0] if own else c['control']}; padding-left: 10px;"
                                        if self._block else ""))

    def setText(self, text):
        super().setText(text)
        if self.boxed and text:
            self._sci = True
            self.setTextFormat(Qt.RichText)
            h = STYLE.si_display(text)
            QLabel.setText(self, "<p style='margin:0; line-height:130%'>" + re.sub(r"^<div align='justify'>|</div>$", "", h) + "</p>")
        items = [] if self.boxed else note_items(text)
        block = len(items) > 1 or len(plain(text)) > self.LONG and bool(items)
        if block:
            tone = STYLE.colors()["text"]
            sci = STYLE.sci_html if re.search(r"<\w|&\w+;", text) else STYLE.sci
            rows = []
            for i, x in enumerate(items):
                m = re.match(r"([^:<>]{2,26}): (?=\S)", x)
                if m and len(m[1].split()) <= 2 and self._css == STYLE.HINT_CSS:
                    x = f"{sci(m[1])}: <span style='color:{tone}'>{sci(x[m.end():])}</span>"
                else:
                    x = sci(x)
                rows.append(f"<p style='margin:{6 if i else 0}px 0 0 0; line-height:120%'>{x}</p>")
            self._sci = True                                  # `_set_sci` stellt die Textart beim nächsten Mal zurück
            self.setTextFormat(Qt.RichText)
            QLabel.setText(self, "".join(rows))
        if block != self._block:
            self._block = block
            self._dress()

    def sync_align(self):
        """In der Karte linksbündig wie die Beschriftungen darüber."""
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

    def pull(self, *_):
        t = self.src.text() if hasattr(self.src, "text") else self.src()
        if self.text() != t:
            self.setText(t)
        if self._live:                                        # Hinweis im Tab wechselt zwischen Hinweis und Warnung
            own = self.src.styleSheet()
            self._paint_css(own if own in (STYLE.WARN_CSS, STYLE.NOTE_CSS) else STYLE.HINT_CSS)
        STYLE.set_shown(self, bool(t))


# ---------------------------------------------------------------------------- Karte mit dem gewählten Thema
class FieldRow(QWidget):
    """Zeile einer Karte; `flash` lässt sie kurz aufleuchten (Element im Bild angeklickt)."""

    def flash(self):
        p = self.parentWidget()
        while p is not None and not isinstance(p, Card):
            p = p.parentWidget()
        if p is not None:
            p.glow.show_on(self)


class Glow(QWidget):
    """Kurz aufleuchtende Fläche hinter einer Zeile, ringsum größer als ihr Inhalt."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.row, self.v = None, 0.0
        self.anim = QVariantAnimation(self, startValue=1.0, endValue=0.0, duration=1400)
        self.anim.valueChanged.connect(self._step)
        self.hide()

    def show_on(self, row):
        self.row = row
        row.destroyed.connect(self.hide)
        self.anim.stop()
        if STYLE.calm():                                      # weniger Bewegung gewünscht: feste Fläche statt Verblassen
            self._step(1.0)
            return QTimer.singleShot(self.anim.duration(), self, lambda: self._step(0.0))
        self.anim.start()

    def _step(self, v):
        self.v = float(v)
        if self.v <= 0 or not isValid(self.row) or not self.row.isVisible():
            return self.hide()
        o = self.row.mapTo(self.parentWidget(), QPoint(0, 0))
        self.setGeometry(QRect(o, self.row.size()).adjusted(-BLEED, -4, BLEED, 4))
        self.lower()
        self.show()
        self.update()

    def paintEvent(self, _ev):
        p = _painter(self)
        p.setBrush(tint("accent", t=0.35 * self.v))
        p.drawRoundedRect(QRectF(self.rect()), 10, 10)


def set_width(w, n):
    """Feste Breite eines Felds, auch gegenüber den Wächtern aus `STYLE`."""
    w.setFixedWidth(n)
    if isinstance(w, Entry):                                  # Zahl nimmt, was die Einheit frei lässt
        w.spin.setProperty("fieldw", None)
    elif isinstance(w, Stepper):
        w.spin.setProperty("fieldw", n - (2 if w.b_up.isHidden() else 62))
    elif isinstance(w, Number):
        w.setProperty("fieldw", n)


def share_column(widgets, gap):
    """Felder einer Zeile füllen zusammen genau die Wertespalte (`WIDE_W`), im Verhältnis ihrer bisherigen Breiten. Stehen dort
    nur Farbfelder, füllen sie die Spalte ebenso (Nutzerwunsch: so breit wie das Feld darüber); neben einer Zahl bleiben sie klein."""
    if widgets and all(isinstance(w, Swatch) for w in widgets):
        room = WIDE_W - gap * (len(widgets) - 1)
        for i, w in enumerate(widgets):                       # Rest der Teilung auf die ersten: Summe genau WIDE_W
            w.setFixedSize(room // len(widgets) + (i < room % len(widgets)), Swatch.SIDE)
        return
    fields = [w for w in widgets if isinstance(w, (Stepper, Select, Line, LongLine, Number))]
    if not fields:
        return
    room = WIDE_W - gap * (len(widgets) - 1) - sum(w.sizeHint().width() for w in widgets if w not in fields)
    tot = sum(w.width() for w in fields)
    for w in fields[:-1]:
        n = max(56, room * w.width() // tot)
        set_width(w, n)
        room, tot = room - n, sum(x.width() for x in fields[fields.index(w) + 1:])
    set_width(fields[-1], max(56, room))


def plain(text):
    """Text ohne Auszeichnung (Zugangsnamen, Beschreibungen)."""
    return html.unescape(re.sub(r"<[^>]*>", "", text or "")).replace(STYLE.QTY, "").strip()


def acts(w):
    """Bedienelement, das die Tab-Taste erreicht?"""
    return bool(w.focusPolicy() & Qt.TabFocus) and not isinstance(w, (QLabel, QScrollArea))


def name_rows(root):
    """Felder einer Listenzeile nennen ihren Eintrag dazu („S3 50 µM: Konzentration“); er steht als Beschriftung `name` in der
    Zeile, sonst zählt ihre Nummer. Nach jedem Abgleich, denn dieselbe Zeile zeigt nacheinander verschiedene Einträge."""
    for lst in root.findChildren(RowList):
        for i, r in enumerate(lst.rows):
            nm = getattr(r, "name", None)
            entry = plain(nm.text()) if hasattr(nm, "text") else ""
            entry = entry or T("acc_entry", n=i + 1)
            for x in r.findChildren(QWidget):
                if not acts(x) or x is nm:
                    continue
                own = x.property("acc_own")
                if own is None or x.accessibleName() != x.property("acc_set"):
                    own = x.accessibleName() or plain(x.toolTip().split("\n")[0])
                    pair = [n for n in r.findChildren(Number) if acts(n)]
                    if x in pair and len(pair) == 2 and any(lb.text() == "–" for lb in r.findChildren(QLabel)):
                        own = T("acc_from" if x is pair[0] else "acc_to")
                    x.setProperty("acc_own", own)
                name = f"{entry}: {own}" if own and own != entry else entry
                if x.accessibleName() != name:
                    x.setAccessibleName(name)
                x.setProperty("acc_set", name)
    for t in [root] * isinstance(root, Topic) + root.findChildren(Topic):   # Übriges: erste Zeile des Tooltips, sonst der Name des Themas
        for x in t.findChildren(QWidget):
            if acts(x) and not x.accessibleName() and not isinstance(x, _Part) and not (isinstance(x, (QAbstractButton, QCheckBox)) and x.text()):
                x.setAccessibleName(plain(x.toolTip().split("\n")[0]) or plain(t.title))


def name_fields(text, widgets):
    """Zugangsname der Felder = ihre Beschriftung (Bildschirmleser); „−“ und „+“ nennen ihr Feld, zwei Felder um einen Strich
    heißen „von“ und „bis“."""
    text, widgets = plain(text), list(widgets)
    pair = [w for w in widgets if isinstance(w, (Stepper, Number))] if any(
        isinstance(w, QLabel) and w.text() == "–" for w in widgets) else ()
    if len(pair) == 2:
        for w, k in zip(pair, ("acc_from", "acc_to")):
            (w.spin if isinstance(w, Stepper) else w).setAccessibleName(f"{text}: {T(k)}")
        return
    for w in widgets:
        if isinstance(w, Stepper):
            w.spin.setAccessibleName(text)
            if getattr(w, "b_down", None) is not None:        # `Entry` um ein Textfeld hat keine
                w.b_down.setAccessibleName(f"{text} −")
                w.b_up.setAccessibleName(f"{text} +")
        elif not isinstance(w, QLabel) and not w.accessibleName():
            w.setAccessibleName(text)


class Head(STYLE.SciLabel):
    """Zwischenüberschrift: Linie, Wort, Linie über die volle Breite, die Linien auf der Mitte der Versalien. Eine Anzahl steht
    gedämpft daneben (`show_count`). top/bottom: Luft über und unter dem Wort."""
    AIR = 12

    def __init__(self, text="", top=0, bottom=0):
        super().__init__(text)
        self.word = text
        self.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        self.setContentsMargins(0, top, 0, bottom)
        self.setStyleSheet(f"color: {STYLE.colors()['head']}; background: transparent; font-weight: 600;")

    def show_count(self, n):
        self.setText(f"{self.word}&nbsp; <span style='color:{STYLE.colors()['dim']}; font-weight:400'>{n}</span>")

    def paintEvent(self, ev):
        super().paintEvent(ev)
        r = self.contentsRect()
        m = self.contentsMargins()
        wide = min(self.sizeHint().width() - m.left() - m.right(), r.width()) if self.text() else 0
        side = (r.width() - wide) // 2 - self.AIR
        if side < 8:
            return
        fm = QFontMetricsF(self.font())
        p, y = QPainter(self), round(r.bottom() + 1 - fm.descent() - fm.capHeight() / 2)
        c = QColor(STYLE.colors()["hair"])
        p.fillRect(QRect(r.left(), y, side, 1), c)
        p.fillRect(QRect(r.right() + 1 - side, y, side, 1), c)


def leaves(w):
    """Sichtbare Zeilen eines Themas von oben nach unten, auch die aus Gruppen und Listen."""
    lay = QWidget.layout(w)
    for x in (STYLE.item_at(lay, i).widget() for i in range(lay.count())):
        if x is not None and x.isVisible():
            if isinstance(x, (Topic, RowList)):
                yield from leaves(x)
            else:
                yield x


def hairlines(w):
    """Haarlinie mitten zwischen zwei Zeilen einer Gruppe: nie unter der Überschrift, nie nach der letzten Zeile."""
    p, c, last = QPainter(w), QColor(STYLE.colors()["hair"]), None
    for x in leaves(w):
        if last is not None and getattr(x, "ruled", False) and getattr(last, "ruled", False) and not getattr(x, "joined", False):
            a, b = last.mapTo(w, QPoint(0, last.height() - last.pad[1])).y(), x.mapTo(w, QPoint(0, x.pad[0])).y()
            p.fillRect(QRect(0, (a + b) // 2, w.width(), 1), c)
        last = x


def ruled(w, dense=False):
    """Zeile im Raster mit Haarlinien: Feld, 6 Luft, Linie, 6 Luft, Feld (mit `ROW_GAP` dazwischen). dense: Zeile einer dichten
    Liste, ohne eigene Luft. Gehört eine Zeile zu der darüber, hat sie `joined` (keine Linie dazwischen)."""
    if not getattr(w, "ruled", False) and not getattr(w, "is_head", False):
        w.ruled, w.pad = True, (0, 0) if dense else ROW_PAD
        if dense:
            return w
        m = w.layout().contentsMargins()
        w.layout().setContentsMargins(m.left(), m.top() + ROW_PAD[0], m.right(), m.bottom() + ROW_PAD[1])
        if isinstance(w.layout(), QHBoxLayout):              # Strebe statt `setMinimumHeight`: das ersetzt die Höhe des Inhalts,
            w.layout().addStrut(FIELD_H)                     # und eine Karte ohne Platz staucht Zeilen mit umbrochenem Text
    return w


class Heads(QWidget):
    """Spaltenköpfe einer Liste, von selbst über ihren Spalten: cols = [(Name des Felds in der Zeile oder Funktion, Text
    oder Funktion, links?)].
    Mitte des Kopfs = Mitte der Spalte; links = Kopf beginnt mit dem Text darunter (Namen), über Eingabefeldern nie."""

    def __init__(self, rows, cols):
        super().__init__()
        self.rows, self.cols = rows, [(c + (False,))[:3] for c in cols]
        self.setFixedHeight(18)
        self.setAccessibleName(", ".join(QTextDocumentFragment.fromHtml(t).toPlainText() for _c, t, _l in self.cols if not callable(t)))

    def soon(self):
        """Nach dem Auffrischen der Zeilen: die Spalten können anders breit sein."""
        QTimer.singleShot(0, self, self.update)

    def paintEvent(self, _ev):
        p, c, f = QPainter(self), STYLE.colors(), QFont(self.font())
        f.setPixelSize(13)
        for get, text, left in self.cols:
            xs = [get(r) if callable(get) else getattr(r, get) for r in self.rows() if r.isVisible()]
            xs = [x for x in xs if x is not None and x.isVisible()]
            if not xs or all(isinstance(x, QLabel) and not x.text() for x in xs):   # leere Spalte: kein Kopf
                continue
            at = [x.mapToGlobal(QPoint(0, 0)).x() - self.mapToGlobal(QPoint(0, 0)).x() for x in xs]
            a, b = min(at), max(q + x.width() for q, x in zip(at, xs))
            doc = QTextDocument()
            doc.setDefaultFont(f)
            doc.setDocumentMargin(0)
            doc.setHtml(f"<span style='color:{c['dim']}'>{text() if callable(text) else text}</span>")
            n = doc.idealWidth()
            p.save()
            p.translate(max(0, min(a if left and not isinstance(xs[0], (QLineEdit, LongLine)) else (a + b - n) / 2, self.width() - n)), (self.height() - doc.size().height()) / 2)
            doc.drawContents(p)
            p.restore()


class Topic(QWidget):
    """Inhalt eines Themas: Zeilen „Beschriftung … Feld(er)“. `title` steht im Kopf der Karte, `info` rechts daneben."""

    def __init__(self, title="", parent=None):
        super().__init__(parent)
        self.title, self.info = title, ""
        self.form = QVBoxLayout(self)
        self.form.setContentsMargins(0, 0, 0, 0)
        self.form.setSpacing(ROW_GAP)
        self.low_before = False                              # Zeile davor endet niedrig (Schalter), auch wenn sie erst später kommt
        self._switch = False                                 # zuletzt kam ein Umschalter: seine Seiten beginnen mit etwas Luft

    def field(self, text, *widgets, tip="", unit=""):
        """Zeile „Beschriftung … Feld(er)“; -> Widget der Zeile (zum Ein- und Ausblenden)."""
        w = FieldRow(self)                                   # gleich am Platz: jedes Umhängen gestaltet die Zeile samt Feldern neu
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        lb = label(text, "text")
        lb.setWordWrap(True)
        lb.setToolTip(tip)
        w.label = lb
        h.addWidget(lb, 1)
        if unit and len(widgets) == 1 and type(widgets[0]) is Number:
            widgets[0].set_unit(unit)
            unit = ""
        row = [label(x, "text2") if isinstance(x, str) else x for x in widgets + ((unit,) if unit else ())]
        for x in row:
            h.addWidget(x)
        share_column(row, h.spacing())
        name_fields(text, row)
        w.low = isinstance(row[-1], Toggle)
        w.side = len(row) == 1 and isinstance(row[0], Select) and row[0].width() == WIDE_W
        if w.side:
            row[0].room()
        self.form.addWidget(ruled(w))
        return w

    def paintEvent(self, ev):
        super().paintEvent(ev)
        if not isinstance(self.parentWidget(), Topic):       # das Thema zeichnet für seine Gruppen mit
            hairlines(self)

    def below(self, text, widget, tip=""):
        """Lange Texte: Beschriftung oben, darunter das Feld in voller Breite; -> Widget der Zeile."""
        w = FieldRow(self)
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(ROW_GAP)
        w.label = label(text, "text")
        w.label.setToolTip(tip)
        v.addWidget(w.label)
        v.addWidget(widget)
        name_fields(text, [widget])
        self.form.addWidget(ruled(w))
        return w

    def head(self, text):
        """Zwischenüberschrift."""
        last = STYLE.item_at(self.form, self.form.count() - 1).widget() if self.form.count() else None
        low = getattr(last, "low", False) if last is not None else self.low_before
        lb = Head(text, 5 if low else 11, 2)      # 24 zur Zeile darüber, 14 zur nächsten (Tinte)
        self.form.addWidget(lb)
        return lb

    def group(self, text):
        """Überschrift einer Gruppe von Zeilen in einer langen Karte; ist keine davon zu sehen, fehlt auch sie (`fit_groups`)."""
        lb = self.head(text)
        lb.group = True
        return lb

    def fit_groups(self):
        head, any_ = None, False
        for w in [STYLE.item_at(self.form, i).widget() for i in range(self.form.count())] + [None]:
            if w is None or isinstance(w, Head):
                if head is not None and head.isHidden() == any_:
                    head.setVisible(any_)
                head, any_ = w if getattr(w, "group", False) else None, False
            elif (isinstance(w, (FieldRow, RowList)) or getattr(w, "boxed", False)) and not w.isHidden():
                any_ = True

    def add(self, w):
        if isinstance(w, Topic):
            if self._switch:
                w.form.setContentsMargins(0, ROW_PAD[0], 0, 0)
        else:
            self._switch = isinstance(w, Segment)
        if isinstance(w, FieldRow):
            ruled(w)
        self.form.addWidget(w)
        return w

    def line(self, *widgets):
        """Zeile ohne Beschriftung, linksbündig (Textknöpfe)."""
        w = QWidget()
        h = QHBoxLayout(w)
        h.addStrut(FIELD_H)                                  # mindestens so hoch; ein Name auf zwei Zeilen darf mehr nehmen
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(12)
        for x in widgets:
            h.addWidget(x)
        h.addStretch(1)
        self.form.addWidget(w)
        return w


def rows_of(w):
    """Alle Zeilen eines Themas von oben nach unten, auch verborgene und die seiner Teile (Folge der Tab-Taste)."""
    lay = QWidget.layout(w)
    for x in [STYLE.item_at(lay, i).widget() for i in range(lay.count())] if lay is not None else ():
        if x is not None:
            yield from rows_of(x) if isinstance(x, Topic) or x.findChild(Topic) is not None else (x,)


def refit(w):
    """Inhalt eines Themas ist gewachsen oder geschrumpft: die Karte bekommt gleich ihre neue Höhe (sonst rechnet sie mit den
    alten Maßen der inneren Layouts und staucht die Zeilen bis zum nächsten Ereignis)."""
    while w is not None and not isinstance(w, Card):
        lay = QWidget.layout(w)                               # X-Ray/DFT nennen ihre gespeicherten Lagen auch `layout`
        if lay is not None:
            lay.invalidate()
        w.updateGeometry()
        w = w.parentWidget()
    if w is not None:
        w.refresh()


class RowList(QWidget):
    """Liste gleich gebauter Zeilen: make(i) baut die i-te, `set_count` ergänzt oder entfernt am Ende. Die Zeilen bleiben
    beim Auffrischen dieselben Widgets, ein Feld verliert dabei nie den Fokus."""

    def __init__(self, make, spacing=ROW_GAP, heads=()):
        super().__init__()
        self.dense = spacing <= DENSE                        # dichte Liste (Dateien, Orbitale)
        spacing = max(spacing, DENSE)
        self.make, self.rows = make, []
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(spacing)
        self.head = Heads(lambda: self.rows, heads) if heads else None
        if self.head is not None:
            v.addWidget(self.head)

    @staticmethod
    def _release(w):
        """Eingabe abbrechen: die Zeile zeigt gleich einen anderen Eintrag, ein offenes Feld darf nichts in ihn schreiben."""
        f = w.focusWidget()
        if f is not None and f.hasFocus():
            f.blockSignals(True)
            f.clearFocus()
            f.blockSignals(False)

    def set_count(self, n, keys=None):
        """keys: Kennung des Eintrags je Zeile; wechselt sie, gibt ein Feld mit Fokus seine Eingabe auf."""
        had = len(self.rows)
        while len(self.rows) > n:
            w = self.rows.pop()
            self._release(w)
            self.layout().removeWidget(w)
            w.hide()
            w.deleteLater()
        while len(self.rows) < n:
            w = self.make(len(self.rows))
            for x in w.findChildren(QLineEdit) + w.findChildren(LongLine):               # Tabelleninhalte stehen mittig (Nutzerwunsch)
                if not isinstance(x.parentWidget(), (QAbstractSpinBox, QComboBox)):
                    x.setAlignment(Qt.AlignCenter)
            if self.dense or isinstance(w, FieldRow):
                ruled(w, self.dense)
            self.layout().addWidget(w)
            self.rows.append(w)
        for w, k in zip(self.rows, keys or ()):
            if getattr(w, "key", k) != k:
                self._release(w)
            w.key = k
        self.setVisible(n > 0)
        if self.head is not None:
            self.head.soon()
        if had != n:
            refit(self)
        return self.rows


def row(*widgets, spacing=8, head=False):
    """Zeile einer Liste ohne Rand; None = dehnbarer Platz. head: Spaltenköpfe, ohne Haarlinie darunter."""
    w = FieldRow()
    w.is_head = head
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(spacing)
    for x in widgets:
        h.addStretch(1) if x is None else h.addWidget(x)
        if isinstance(x, QCheckBox):
            x.setMinimumHeight(24)                            # Trefferfläche
    return w


class _HugScroll(QScrollArea):
    """So hoch wie der Inhalt; erst wenn der Platz nicht reicht, mit Bildlaufleiste."""

    def __init__(self, inner):
        super().__init__()
        self.setWidget(inner)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # eigene Leiste im rechten Rand: der Inhalt rückt nie
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Maximum)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.bar, own = QScrollBar(Qt.Vertical, self), self.verticalScrollBar()
        self.bar.hide()
        own.rangeChanged.connect(self._range)
        own.valueChanged.connect(self.bar.setValue)
        self.bar.valueChanged.connect(own.setValue)
        self.setFocusPolicy(Qt.NoFocus)                      # kein leerer Halt: ein Feld mit Fokus rollt sich selbst ins Bild
        self.edges = _Edges(self)
        own.valueChanged.connect(self.edges.update)
        self.viewport().setAutoFillBackground(False)
        inner.setAutoFillBackground(False)
        inner.installEventFilter(self)

    def _range(self, lo, hi):
        self.bar.setRange(lo, hi)
        self.bar.setPageStep(self.verticalScrollBar().pageStep())
        self.bar.setSingleStep(20)
        self.bar.setVisible(hi > lo)
        self.edges.setVisible(hi > lo)
        self.bar.raise_()
        self.edges.update()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.bar.setGeometry(self.width() - 10, 0, 10, self.height())
        self.edges.setGeometry(0, 0, self.width() - 10, self.height())

    def _high(self):
        w, inner = CARD_W - (CARD_PAD - BLEED) - 6, self.widget()
        lay = inner.layout()
        return (lay.totalHeightForWidth(w) if lay.hasHeightForWidth() else lay.totalSizeHint().height()) + 1

    def sizeHint(self):
        return QSize(CARD_W, self._high())

    def minimumSizeHint(self):
        return QSize(100, min(80, self._high()))

    def eventFilter(self, w, ev):
        if ev.type() == QEvent.LayoutRequest:
            self.updateGeometry()
        return False


class _Edges(QWidget):
    """Kante oben und unten, wo der Inhalt der Karte weitergeht: eine Zeile steht ganz da oder ist erkennbar angeschnitten
    (Linie, daneben die Bildlaufleiste). Ein Verlauf ließ halbe Zeilen wie abgeschaltete Felder aussehen."""

    def __init__(self, scroll):
        super().__init__(scroll)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _ev):
        sb, p = self.parentWidget().verticalScrollBar(), QPainter(self)
        for on, y in ((sb.value() > sb.minimum(), 0), (sb.value() < sb.maximum(), self.height() - 1)):
            if on:
                p.fillRect(QRect(0, y, self.width(), 1), QColor(STYLE.colors()["border_strong"]))


class Card(QWidget):
    """Schwebende Karte: im Kopf Titel, Kurztext und Schließen, unter der Linie ein Thema (die anderen verborgen)."""
    closed = Signal()

    def __init__(self, close_tip, parent=None):
        super().__init__(parent)
        self.topic = None
        self.setFixedWidth(CARD_W)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Maximum)
        v = QVBoxLayout(self)
        v.setContentsMargins(CARD_PAD - BLEED, 0, 6, 9)
        v.setSpacing(0)
        self.head = QWidget()
        self.head.setFixedHeight(HEAD_H)
        h = QHBoxLayout(self.head)
        h.setContentsMargins(BLEED, 0, 0, 0)
        h.setSpacing(8)
        self.title, self.info = label("", "text", strong=True), label("", "text2")
        self.title.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        f = QFont(self.title.font())
        f.setPixelSize(16)
        self.title.setFont(f)
        self.close_ = IconButton("close", close_tip)
        self.close_.setFixedSize(32, 32)
        self.close_.clicked.connect(self.closed)
        h.addWidget(self.title, 1)
        h.addWidget(self.info)
        h.addWidget(self.close_)
        v.addWidget(self.head)
        self.inner = QWidget()
        self.stack = QVBoxLayout(self.inner)
        self.stack.setContentsMargins(BLEED, 10, CARD_PAD - 6, 3)
        self.stack.setSpacing(0)
        self.stack.addStretch(1)                              # nimmt den einen Punkt Reserve von `_high`, sonst wächst eine Zeile
        self.glow = Glow(self.inner)
        self.scroll = _HugScroll(self.inner)
        v.addWidget(self.scroll)
        self.tail = None                                     # Befehle unter dem Thema, wenn die Leiste fehlt (`set_tail`)

    def set_tail(self, w):
        self.tail = w
        self.layout().addWidget(w)

    def add(self, topic):
        self.stack.insertWidget(self.stack.count() - 1, topic)
        STYLE.stays_hidden(topic)

    def show_topic(self, topic):
        if topic is not self.topic:
            if self.topic is not None:
                self.topic.hide()
            self.topic = topic
            if topic is not None:
                topic.show()
                self.scroll.verticalScrollBar().setValue(0)
        self.refresh()
        self.setVisible(topic is not None)
        self.settle()

    def settle(self):
        """Höhe gleich nach dem Wechsel richtig (sonst steht kurz ein niedriges Thema in der hohen Karte des vorigen)."""
        for w in (self.topic, self.inner, self, self.parentWidget()):
            if w is not None and w.layout() is not None:
                w.layout().invalidate()
                w.layout().activate()

    def refresh(self):
        if self.topic is not None:
            if "<" in self.topic.title:                      # Name einer Messung mit hoch/tief
                QLabel.setText(self.title, self.topic.title)
            else:
                self.title.setText(self.topic.title)
            self.info.setText(self.topic.info)
            self.scroll.updateGeometry()
            self._settle()

    def _settle(self):
        """Höhen von innen nach außen sofort neu rechnen: sonst braucht jede Ebene einen eigenen Durchlauf, und dazwischen stehen
        die Zeilen gestaucht in der alten Höhe."""
        w = self.scroll.widget()
        if w is None:
            return
        for x in reversed([w, *w.findChildren(QWidget)]):
            lay = QWidget.layout(x)                           # X-Ray/DFT nennen ihre gespeicherten Lagen auch `layout`
            if lay is not None:
                lay.invalidate()
                x.updateGeometry()
        lay = QWidget.layout(w)
        if lay is not None:
            h = lay.totalHeightForWidth(w.width()) if lay.hasHeightForWidth() else lay.totalMinimumSize().height()
            w.resize(w.width(), max(h, self.scroll.viewport().height()))
            lay.activate()

    def show_widget(self, w):
        self.scroll.ensureWidgetVisible(w, 0, 20)

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), _painter(self)
        p.setPen(QPen(QColor(c["border_strong"]), 1))
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        if self.topic is not None:
            p.fillRect(QRectF(1, self.head.geometry().bottom(), self.width() - 2, 1), QColor(c["hair"]))


# ---------------------------------------------------------------------------- Leiste mit den Themen
class DockButton(QAbstractButton):
    """Symbol + Text; gewählt blau. `compact`: nur das Symbol (schmales Fenster), außer beim gewählten."""

    def __init__(self, icon, text, tip="", parent=None):
        super().__init__(parent)
        self.icon_name, self.compact, self.marked, self.icon_only = icon, False, False, False
        self.setText(text)
        self.setToolTip(tip or text)
        self.setAccessibleName(text)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        semibold(self, False)
        self.setFixedHeight(DOCK_H - 14)

    def shown_text(self):
        return "" if (self.icon_only or self.compact) and not self.isChecked() else self.text()

    def sizeHint(self):
        t = self.shown_text()
        f = QFont(self.font())
        f.setWeight(QFont.DemiBold)
        return QSize((QFontMetrics(f).horizontalAdvance(t) + 8 if t else 0) + 18 + 24, DOCK_H - 14)

    minimumSizeHint = sizeHint

    def paintEvent(self, _ev):
        c, p, on = STYLE.colors(), _painter(self), self.isChecked()
        hot = self.underMouse() and self.isEnabled()
        if on or hot:
            p.setBrush(QColor(c["accent"]) if on else tint("sel", t=0.9))
            p.drawRoundedRect(QRectF(self.rect()), 11, 11)
        color = QColor(c["on_accent"] if on else c["text"] if self.isEnabled() else c["disabled"])
        t = self.shown_text()
        x = 12 if t else (self.width() - 18) // 2
        draw_icon(p, self, self.icon_name, color, QRect(x, 0, 18, self.height()), 18)
        if t:
            f = QFont(self.font())
            f.setWeight(QFont.DemiBold if on else QFont.Medium)
            p.setFont(f)
            p.setPen(color)
            p.drawText(QRect(x + 26, 0, self.width(), self.height()), Qt.AlignVCenter | Qt.AlignLeft, t)
        if self.marked:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(STYLE.mark_color()))
            p.drawEllipse(QRectF(self.width() - 13, 9, 6, 6))
        _focus_ring(p, self, 11)


class Dock(QWidget):
    """Leiste am unteren Rand: Gruppen von Themen, eins gewählt (noch ein Klick schließt es). picked(Schlüssel)."""
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.buttons, self.lines = {}, []
        self.setFixedHeight(DOCK_H)
        self.h = QHBoxLayout(self)
        self.h.setContentsMargins(7, 0, 7, 0)
        self.h.setSpacing(6)
        self.h.setSizeConstraint(QHBoxLayout.SizeConstraint.SetNoConstraint)

    def add(self, key, icon, text, tip=""):
        b = self.buttons[key] = DockButton(icon, text, tip)
        b.clicked.connect(lambda: self.picked.emit(key))
        self.h.addWidget(b)
        return b

    def add_line(self):
        w = QWidget()
        w.setFixedWidth(13)
        self.lines.append(w)
        self.h.addWidget(w)

    def set_current(self, key):
        for k, b in self.buttons.items():
            b.setChecked(k == key)
            b.updateGeometry()
        self.fit()

    def wide(self):
        """Breite mit allen Texten."""
        old = [(b, b.compact) for b in self.buttons.values() if not b.isHidden()]
        for b, _ in old:
            b.compact = False
        w = sum(b.sizeHint().width() + 6 for b, _ in old) + 19 * sum(not w.isHidden() for w in self.lines) + 14
        for b, c in old:
            b.compact = c
        return w

    def minimumSizeHint(self):
        """Schmal genug für Laptops: nur Symbole; die Texte kommen zurück, sobald Platz ist (`fit`)."""
        n, k = (sum(not w.isHidden() for w in ws) for ws in (self.buttons.values(), self.lines))
        return QSize(min(n * 48 + 19 * k + 120, self.sizeHint().width()), DOCK_H)

    def sizeHint(self):
        """So breit wie die gezeigten Knöpfe (nach dem Verbergen sofort, nicht erst mit dem nächsten Layout)."""
        ws = [b.sizeHint().width() for b in self.buttons.values() if not b.isHidden()]
        ks = sum(not w.isHidden() for w in self.lines)
        return QSize(sum(ws) + 13 * ks + 6 * max(0, len(ws) + ks - 1) + 14, DOCK_H)

    def fit(self, room=None):
        self.room = room if room is not None else getattr(self, "room", 10000)
        on = self.wide() > self.room
        for b in self.buttons.values():
            if b.compact != on:
                b.compact = on
                b.updateGeometry()
                b.update()
        self.updateGeometry()

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), _painter(self)
        p.setPen(QPen(QColor(c["border_strong"]), 1))
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["border_strong"]))
        for w in (x for x in self.lines if not x.isHidden()):
            p.drawRect(QRectF(w.x() + 6, 15, 1, self.height() - 30))


class Stage(QWidget):
    """Große Fläche unter den Chips: links Abbildung bzw. Ergebnisseite, rechts der feste Platz der Karte, unten die Leiste.
    Der Platz der Karte bleibt frei, auch wenn sie zu ist: die Abbildung springt nie."""
    bar = True                                                # False: Tab ohne Themen, also ohne Leiste

    def __init__(self, tabs, card, dock, dark, parent=None):
        super().__init__(parent)
        self.dark, self.figure, self.empty, self.dock, self.card, self.side = dark, True, False, dock, card, QWidget()
        v = QVBoxLayout(self)
        v.setContentsMargins(1, 1, 1, 1)
        v.setSpacing(0)
        h = self.h = QHBoxLayout()
        h.setContentsMargins(0, 0, 16, 0)
        h.setSpacing(4)
        v.addLayout(h, 1)                                     # zuerst der Rahmen: jedes Umhängen poliert den ganzen Inhalt neu
        h.addWidget(tabs, 1)
        h.addWidget(self.side)
        sv = QVBoxLayout(self.side)
        sv.setContentsMargins(0, 16, 0, 0)
        sv.addWidget(card)
        sv.addStretch(1)
        self.side.setFixedWidth(CARD_W)
        self.foot = QWidget()
        f = QHBoxLayout(self.foot)
        f.setContentsMargins(14, 8, 14, 14)                    # links siehe `set_mode`: die Leiste bleibt am Platz
        f.addStretch(1)
        f.addWidget(dock)
        f.addStretch(1)
        v.addWidget(self.foot)

    def set_mode(self, figure, empty):
        """figure: Abbildung zu sehen (Fläche in Canvas-Farbe); empty: noch keine Daten (ohne Leiste und Karte)."""
        self.empty = empty
        self.fit_foot()
        self.figure = figure and not empty
        self.fit_side()
        self.update()

    def fit_foot(self):
        self.foot.setVisible(not self.empty and self.bar)

    def fit_side(self):
        """Neben der Abbildung bleibt der Platz der Karte frei (nichts springt), eine Ergebnisseite nutzt ihn mit."""
        side = not self.empty and (self.figure or self.card.topic is not None)
        self.side.setVisible(side)
        # auf der Abbildung schwebt die Karte mit etwas Luft, neben einer Ergebnisseite steht sie auf deren Höhe (mehr Platz)
        self.side.layout().setContentsMargins(0, 16 if self.figure else 0, 0, 0)
        a, b = 14 if self.figure else 0, 14 if side else 0    # andere Seiten bringen ihren Rand selbst mit
        self.h.setContentsMargins(0, 0, 16 if side else 0, 0)
        self.parentWidget().layout().setContentsMargins(a, 0, b, 12)
        self.foot.layout().setContentsMargins(28 - a, 8, 28 - b, 14)   # die Leiste bleibt am Platz

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.dock.fit(self.width() - 28)

    def paintEvent(self, _ev):
        if not self.figure:
            return
        p = _painter(self)
        p.setPen(QPen(QColor(STYLE.colors()["border"]), 1))
        p.setBrush(QColor("#000000" if self.dark() else "#ffffff"))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)


# ---------------------------------------------------------------------------- Messungen als Chips
class Chip(QAbstractButton):
    """Messung: Farbpunkt + Name. Gewählt = Fläche mit Rand, ausgeblendet = blass mit leerem Punkt. Ziehen ordnet um."""
    MAX_W = 230

    def __init__(self, owner, i, d):
        super().__init__(owner.inner)
        self.owner, self.i, self.d, self._press = owner, i, d, None
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip(d["tip"])
        self.setAccessibleName(d["plain"])
        self.doc = QTextDocument(self)
        f = QFont(self.font())
        f.setWeight(QFont.DemiBold)
        self.doc.setDefaultFont(f)
        self.doc.setDocumentMargin(0)
        self.html = d["title"]
        self._set_html("text")
        if self.doc.idealWidth() > self.MAX_W - 58:
            self.html = QFontMetrics(f).elidedText(d["plain"], Qt.ElideMiddle, self.MAX_W - 58)
        self.setFixedHeight(CHIP_H)

    def _set_html(self, role):
        self.doc.setHtml(f"<span style='color:{STYLE.colors()[role]}'>{self.html}</span>")

    def sizeHint(self):
        return QSize(int(self.doc.idealWidth()) + (48 if self.d["color"] else 30) + (20 if self.d.get("ref") else 0), CHIP_H)

    minimumSizeHint = sizeHint

    def paintEvent(self, _ev):
        c, p, on, vis = STYLE.colors(), _painter(self), self.isChecked(), self.d["visible"]
        p.setPen(QPen(QColor(c["control" if on else "border"]), 1))
        p.setBrush(QColor(c["sel"]) if on else QColor(c["hover"]) if self.underMouse() else QColor(c["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 8, 8)
        dot = QRectF(14, CHIP_H / 2 - 6, 12, 12)
        if not self.d["color"]:                              # Tabelle, Feld: keine Farbe
            dot = QRectF()
        elif vis:
            p.setPen(QPen(QColor(STYLE.swatch_border()), 0.6))
            p.setBrush(on_canvas(self.d["color"]))
        else:
            p.setPen(QPen(on_canvas(self.d["color"]), 1.6))
            p.setBrush(Qt.NoBrush)
            dot = dot.adjusted(1, 1, -1, -1)
        if not dot.isNull():
            p.drawEllipse(dot)
        self._set_html("text" if vis else "muted")
        p.translate(34 if self.d["color"] else 15, (CHIP_H - self.doc.size().height()) / 2)
        self.doc.drawContents(p)
        p.resetTransform()
        if self.d.get("ref"):
            draw_icon(p, self, "target", c["text2"], QRect(self.width() - 32, 0, 18, CHIP_H), 15)
        _focus_ring(p, self, 8)

    def mousePressEvent(self, ev):
        super().mousePressEvent(ev)
        self._press = ev.position().toPoint() if ev.button() == Qt.LeftButton else None

    def mouseMoveEvent(self, ev):
        if self._press is not None and abs(ev.position().x() - self._press.x()) > 8:
            self.owner.drag_to(self.mapTo(self.owner.inner, ev.position().toPoint()).x())
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev):
        moved = self._press is not None and self.owner.drop(self.i)
        self._press = None
        if moved:
            self.setDown(False)
            return
        super().mouseReleaseEvent(ev)

    def contextMenuEvent(self, ev):
        commit_field(self.owner)
        self.owner.menu.emit(self.i, ev.globalPos())


class Chips(QScrollArea):
    """Reihe der Messungen; passt sie nicht, stehen nur ganze Chips da und an den Enden Pfeile (auch Mausrad). Signale mit der
    Nummer der Messung."""
    picked, moved, menu = Signal(int), Signal(int, int), Signal(int, QPoint)
    ARROW = 34

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sig, self.chips, self._target, self.keep = None, [], None, None   # keep: Eintrag, der nach dem Umordnen den Fokus hat
        self.inner = QWidget()
        self.h = QHBoxLayout(self.inner)
        self.h.setContentsMargins(0, 0, 0, 0)
        self.h.setSpacing(8)
        self.setWidget(self.inner)
        self.setWidgetResizable(True)
        self.setFrameShape(QScrollArea.NoFrame)
        self.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.viewport().setAutoFillBackground(False)
        self.inner.setAutoFillBackground(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.NoFocus)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
        self.setFixedHeight(CHIP_H)
        self.h.addStretch(1)
        self.mark = _Insert(self.inner)
        self.first, self.current, self._room = 0, -1, None
        self.back, self.fwd = IconButton("left", T("chips_back"), parent=self), IconButton("right", T("chips_on"), parent=self)
        for b, d in ((self.back, -1), (self.fwd, 1)):
            b.hide()
            b.clicked.connect(lambda _=False, d=d: self.step(d))

    def sizeHint(self):
        return QSize(sum(c.sizeHint().width() + 8 for c in self.chips), CHIP_H)

    def minimumSizeHint(self):
        return QSize(60 + 2 * self.ARROW if len(self.chips) > 1 else 60 if self.chips else 0, CHIP_H)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self.width() != self._room:                       # Qt meldet hier auch die eigenen Ränder (`setViewportMargins`)
            self._room = self.width()
            self.fit(self.current)

    def step(self, d):
        self.first = max(0, min(self.first + d, len(self.chips) - 1))
        self.fit()

    def fit(self, show=None):
        """Ganze Chips ab `first`, soweit der Platz reicht; `show` (Nummer) ist in jedem Fall dabei."""
        ws, n, room = [c.sizeHint().width() for c in self.chips], len(self.chips), self.width()
        many = n > 1 and sum(ws) + 8 * (n - 1) > room
        a, b, used = 0, n, room
        if many:
            room -= 2 * self.ARROW

            def run(a):
                b, used = a + 1, ws[a]
                while b < n and used + 8 + ws[b] <= room:
                    b, used = b + 1, used + 8 + ws[b]
                return b, used
            a = min(self.first, n - 1)
            if show is not None and 0 <= show < n:
                a = min(a, show)
                while run(a)[0] <= show:
                    a += 1
            while a > 0 and run(a - 1)[0] == n:               # am Ende keine Lücke
                a -= 1
            b, used = run(a)
        self.first = a
        for i, c in enumerate(self.chips):
            c.setVisible(a <= i < b)
        side = self.ARROW if many else 0
        self.setViewportMargins(side, 0, max(side, self.width() - side - used) if many else 0, 0)
        for w, x, on in ((self.back, 0, a > 0), (self.fwd, side + used + 4, b < n)):
            w.setVisible(many)
            w.setEnabled(on)
            w.move(min(x, self.width() - 30), (CHIP_H - 30) // 2)
        self.inner.resize(self.viewport().size())            # beim ersten Zeigen sonst noch schmaler: die Namen blieben abgeschnitten
        self.h.invalidate()
        self.h.activate()

    def set_items(self, items, current):
        """items: [dict(title (HTML), plain, tip, color, visible, ref)]; baut nur bei Änderungen neu."""
        if items != self.sig:
            at = self.focused()
            at, self.keep = (at if self.keep is None or at is None else self.keep), None
            self.sig = items
            for c in self.chips:
                self.h.removeWidget(c)
                c.hide()
                c.deleteLater()
            self.chips = [Chip(self, i, d) for i, d in enumerate(items)]
            for i, c in enumerate(self.chips):
                self.h.insertWidget(i, c)
                c.clicked.connect(lambda _=False, i=i: (commit_field(self), self.picked.emit(i)))
            self.updateGeometry()
            self.fit(current if at is None else min(at, len(self.chips) - 1))
            if at is not None and self.chips:
                self.chips[min(at, len(self.chips) - 1)].setFocus(Qt.TabFocusReason)
        self.set_current(current)

    def focused(self):
        """Eintrag mit dem Fokus des Fensters (auch wenn gerade ein anderes Fenster vorn ist), sonst None."""
        w = self.window().focusWidget()
        return next((i for i, c in enumerate(self.chips) if c is w), None)

    def set_current(self, current):
        for i, c in enumerate(self.chips):
            c.setChecked(i == current)
        if current != self.current:                          # nur beim Wechsel: wer mit den Pfeilen blättert, bleibt dort
            self.current = current
            self.fit(current)

    def wheelEvent(self, ev):
        d = ev.angleDelta().y() or ev.angleDelta().x()
        if d and not self.fwd.isHidden():
            self.step(-1 if d > 0 else 1)
        ev.accept()

    def drag_to(self, x):
        seen = [i for i, c in enumerate(self.chips) if not c.isHidden()]
        k = sum(1 for i in seen if x > self.chips[i].x() + self.chips[i].width() / 2)
        self._target = seen[0] + k
        xs = [self.chips[i].x() for i in seen] + [self.chips[seen[-1]].x() + self.chips[seen[-1]].width() + 8]
        self.mark.setGeometry(max(0, xs[k] - 6), 3, 3, CHIP_H - 6)
        self.mark.show()
        self.mark.raise_()

    def drop(self, i):
        self.mark.hide()
        k, self._target = self._target, None
        if k is None:
            return False
        dst = k - 1 if k > i else k
        if dst != i:
            self.moved.emit(i, dst)
        return True


class _Insert(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self, _ev):
        p = _painter(self)
        p.setBrush(QColor(STYLE.colors()["accent"]))
        p.drawRoundedRect(QRectF(self.rect()), 1.5, 1.5)


class Kpis(QWidget):
    """Bis zu zwei Ergebnisse als Text rechts oben; `show_items` wie `kpi_corner`. Ein Klick meldet `clicked(Nummer)`, wenn das
    Ergebnis eine Erklärung hat (viertes Element) und der Tab dazu eine Seite nennt (`link`)."""
    clicked = Signal(int)
    link = False

    def mouseReleaseEvent(self, ev):
        i = next((k for k, lb in enumerate(self.labels) if lb.isVisible() and lb.geometry().contains(ev.position().toPoint())), -1)
        if self.link and ev.button() == Qt.LeftButton and i >= 0 and len(self.items[i]) > 3:
            self.clicked.emit(i)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.labels = [STYLE.SciLabel(""), STYLE.SciLabel("")]
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(18)
        for lb in self.labels:
            lb.setTextFormat(Qt.RichText)
            lb.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            h.addWidget(lb, 0, Qt.AlignVCenter)

    items = ()

    def changeEvent(self, ev):                               # hell/dunkel: Farben stehen im Text
        super().changeEvent(ev)
        if ev.type() in (QEvent.PaletteChange, QEvent.StyleChange) and self.items:
            self.show_items(self.items)

    def show_items(self, items):
        self.items, c = items, STYLE.colors()
        for i, lb in enumerate(self.labels):
            if i < len(items):
                a, b = items[i][:2]
                bad = len(items[i]) > 2 and items[i][2]       # Warnung: Farbe und Zeichen
                col, b = c["warn" if bad else "text"], ("⚠ " if bad and "⚠" not in str(b) else "") + str(b or "")
                QLabel.setText(lb, f"<span style='color:{c['text2']}'>{STYLE.sci(a)}</span>&nbsp; "
                                   f"<span style='color:{col}; font-weight:600'>{STYLE.sci(b)}</span>")
                tip = items[i][3] if len(items[i]) > 3 else ""
                lb.setToolTip(tip)
                lb.setCursor(Qt.PointingHandCursor if tip and self.link else Qt.ArrowCursor)
            lb.setVisible(i < len(items))


class Swatch(QAbstractButton):
    """Farbfeld; ein Klick öffnet die Farbwahl. In Listen und neben einer Zahl quadratisch, allein in einer Zeile so breit wie
    die Wertespalte (`share_column`)."""
    SIDE = 24

    def __init__(self, tip, parent=None):
        super().__init__(parent)
        self.color, self.pale = "#000000", False
        self.setFixedSize(self.SIDE, self.SIDE)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setToolTip(tip)
        self.setAccessibleName(tip)

    def paintEvent(self, _ev):
        p = _painter(self)
        p.setOpacity(0.45 if self.pale else 1.0)
        _focus_ring(p, self, 8)
        p.setPen(QPen(QColor(STYLE.swatch_border()), 1))
        p.setBrush(on_canvas(self.color))
        side = self.width() == self.height()                  # breit: Kanten bündig mit den Feldern darüber
        p.drawRoundedRect(QRectF(self.rect()).adjusted(*((1.5, 1.5, -1.5, -1.5) if side else (0.5, 0.5, -0.5, -0.5))), 7, 7)


class RegionMark(QWidget):
    """Rahmen über einem Teil der Abbildung (Achse, die gerade eingestellt wird). Eigenes Widget über der Zeichenfläche:
    nie Teil der Abbildung, nie im Export."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide()

    def follow(self, canvas, place):
        """Rückt mit der Zeichenfläche: sie wird nach dem Zeichnen noch verschoben, der Rahmen säße sonst daneben."""
        self._place = QTimer(self, singleShot=True, interval=0)
        self._place.timeout.connect(place)
        canvas.installEventFilter(self)

    def eventFilter(self, _obj, ev):
        if ev.type() in (QEvent.Move, QEvent.Resize):
            self._place.start()
        return False

    def paintEvent(self, _ev):
        p, c = _painter(self), QColor(STYLE.colors()["accent"])
        p.setPen(QPen(c, 1.6))
        c = QColor(c)
        c.setAlpha(22)
        p.setBrush(c)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 7, 7)
