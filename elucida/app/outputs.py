"""Karte mit den Ausgaben (Export-Tab der Verbindung, Reiter „Export“ des Projekts): je Ausgabe ein Abschnitt mit Name, was
geschrieben wird, Einstellungen und Knopf."""
from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPen, QPixmap
from PySide6.QtWidgets import QAbstractButton, QFrame, QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout, QWidget

from elucida.app import canvas_theme as CANVAS
from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T


GAP = 14                                # Abstand der Kacheln
_SCALED = {}


def font(w, px, weight=QFont.Normal):
    f = QFont(w.font())
    f.setPixelSize(px)
    f.setWeight(weight)
    return f


def paper():
    """Grund der Strukturbilder: Weiß wie in ChemDraw, bei dunklem Canvas die Kartenfläche mit hellen Linien."""
    dark = STYLE._mode == "dark" and CANVAS._dark
    return dark, QColor(STYLE.colors()["field"] if dark else "#FFFFFF")


def scaled(image, w, h, ratio, dark):
    """Strukturbild eingepasst, je Größe und Ansicht einmal gerechnet (nie größer als das Bild selbst)."""
    key = (image.cacheKey(), w, h, ratio, dark)
    if key not in _SCALED:
        if len(_SCALED) > 600:
            _SCALED.clear()
        im = image.scaled(round(w * ratio), round(h * ratio), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        im.setDevicePixelRatio(1.0)
        pm = QPixmap.fromImage(CANVAS.dark_image(im.copy()) if dark else im)
        pm.setDevicePixelRatio(ratio)
        _SCALED[key] = pm
    return _SCALED[key]


class Board(QWidget):
    """Kacheln im Raster (gleich breit, so viele Spalten wie passen), in Abschnitten mit Überschrift."""

    def __init__(self, min_w, parent=None):
        super().__init__(parent)
        self.sections, self.min_w = [], min_w
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_sections(self, sections):
        """sections: [(Überschrift | None, Gruppe, [Kacheln])]. Nicht mehr genannte Kacheln verbirgt der Aufrufer."""
        self.sections = sections
        for h, _g, ws in sections:
            for w in ([h] if h is not None else []) + ws:
                if w.parentWidget() is not self:
                    w.setParent(self)
                w.show()
        self.arrange()

    def cols(self):
        return max(1, (self.width() + GAP) // (self.min_w + GAP))

    def arrange(self):
        y, n = 0, self.cols()
        cw = (self.width() - GAP * (n - 1)) / n
        for i, (h, _g, ws) in enumerate(self.sections):
            if h is not None:
                y += 8 if i else 0
                h.setGeometry(0, y, self.width(), h.height())
                y += h.height() + 6
            for j, t in enumerate(ws):
                a, b = round((j % n) * (cw + GAP)), round((j % n) * (cw + GAP) + cw)
                t.setGeometry(a, y + (j // n) * (t.height() + GAP), b - a, t.height())
            if ws:
                y += -(-len(ws) // n) * (ws[0].height() + GAP)
        self.setFixedHeight(max(1, y - GAP + 2 if self.sections else 1))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.oldSize().width() != ev.size().width():
            self.arrange()


class Button(QAbstractButton):
    """Knopf mit Fläche: blau (eine Hauptsache je Ansicht) oder Karte mit Rand; `arrow` = öffnet ein Menü."""

    def __init__(self, text, icon=None, main=False, tip="", arrow=False, parent=None):
        super().__init__(parent)
        self.icon_name, self.main, self.arrow = icon, main, arrow
        self.setText(text)
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        P.semibold(self)
        self.setFixedHeight(34)
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)

    def _wide(self):
        return QFontMetrics(self.font()).horizontalAdvance(self.text()) + (23 if self.icon_name else 0) + (18 if self.arrow else 0)

    def sizeHint(self):
        return QSize(self._wide() + 28, 34)

    minimumSizeHint = sizeHint

    def paintEvent(self, _ev):
        c, p, on = STYLE.colors(), P._painter(self), self.isEnabled()
        hot = on and (self.underMouse() or self.isDown())
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if self.main and on:
            p.setBrush(QColor(c["accent_hover" if hot else "accent"]))
        else:
            p.setPen(QPen(QColor(c["control" if on else "border"]), 1))
            p.setBrush(QColor(c["hover" if hot else "card"]))
        p.drawRoundedRect(r, 9, 9)
        col = QColor(c["on_accent" if self.main and on else "text" if on else "disabled"])
        x = (self.width() - self._wide()) // 2
        if self.icon_name:
            P.draw_icon(p, self, self.icon_name, col, QRect(x, 0, 17, self.height()), 17)
            x += 23
        p.setPen(col)
        p.setFont(self.font())
        p.drawText(QRect(x, 0, self.width() - x, self.height()), Qt.AlignLeft | Qt.AlignVCenter, self.text())
        if self.arrow:
            P.draw_icon(p, self, "chevron", col, QRect(self.width() - 28 if self._wide() + 28 >= self.width() else
                                                       x + self._wide() - (41 if self.icon_name else 18) + 3, 0, 16, self.height()), 15)
        if self.hasFocus():
            p.setPen(QPen(QColor(c["on_accent" if self.main else "accent"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r.adjusted(2, 2, -2, -2), 7, 7)


def scroll(inner):
    """Senkrecht rollender Bereich ohne Rahmen auf dem Grund der Seite."""
    sa = QScrollArea()
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    sa.setStyleSheet("QScrollArea { background: transparent; border: none; }")
    inner.setAutoFillBackground(False)
    sa.setWidget(inner)
    sa.viewport().setAutoFillBackground(False)
    return sa


class Output(QWidget):
    """Abschnitt der Karte: Name, was wohin geschrieben wird, Einstellungen, Knopf."""

    def __init__(self, title, slot, first=False, main=False):
        super().__init__()
        self.first = first
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(P.CARD_PAD, 14, P.CARD_PAD, 14)
        self.v.setSpacing(9)
        h = QHBoxLayout()
        h.setSpacing(10)
        t = QVBoxLayout()
        t.setSpacing(1)
        self.head, self.what = P.label(title, "text", strong=True), P.label("", "text2")
        self.head.setFont(font(self.head, 14, QFont.DemiBold))
        self.what.setWordWrap(True)
        t.addWidget(self.head)
        t.addWidget(self.what)
        h.addLayout(t, 1)
        self.b = Button(T("export_row"), "export", main=main)
        self.b.setAccessibleName(f"{title}: {self.b.text()}")
        self.b.clicked.connect(lambda: slot())
        h.addWidget(self.b, 0, Qt.AlignTop)
        self.v.addLayout(h)

    def paintEvent(self, _ev):
        if not self.first:
            p = P._painter(self)
            p.setPen(QPen(QColor(STYLE.colors()["border"]), 1))
            p.drawLine(P.CARD_PAD, 0, self.width() - P.CARD_PAD, 0)


class Sheet(QWidget):
    """Weiße Karte; so hoch, wie ihre umbrochenen Zeilen bei dieser Breite brauchen."""

    def fit(self):
        self.layout().invalidate()
        self.setFixedHeight(self.layout().totalHeightForWidth(self.width()))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.oldSize().width() != ev.size().width():
            self.fit()

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), P._painter(self)
        p.setPen(QPen(QColor(c["border"]), 1))
        p.setBrush(QColor(c["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 16, 16)
