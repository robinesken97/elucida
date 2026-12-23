"""Bühne über einer Zeichenfläche, nur solange auf der Grafikkarte gedreht wird: zeigt deren Bild unmittelbar, ohne Umweg über
den Puffer von matplotlib und ohne den Effekt des dunklen Canvas (die Karte liefert schon Bildschirmfarben). Die Maus geht
durch zur Zeichenfläche. Nach dem Loslassen bleibt das letzte Bild stehen, bis die Zeichenfläche fertig gezeichnet ist."""
from __future__ import annotations

import time

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QWidget


class DragStage(QWidget):
    HOLD_MS = 6000                               # spätestens danach ist die Zeichenfläche wieder zu sehen

    def __init__(self, canvas):
        super().__init__(canvas.parentWidget())
        self.canvas, self.items, self.fill, self.base = canvas, [], QColor("white"), None
        self._cid = None
        self.paint_s = 0.0                       # Dauer des letzten Malens (ohne das Warten auf den Bildschirm)
        for a in (Qt.WA_TransparentForMouseEvents, Qt.WA_OpaquePaintEvent, Qt.WA_NoSystemBackground):
            self.setAttribute(a)
        self.timer = QTimer(self, singleShot=True, interval=self.HOLD_MS)
        self.timer.timeout.connect(self.leave)
        self.hide()

    @classmethod
    def of(cls, canvas):
        """Bühne dieser Zeichenfläche (eine je Fläche; neu, wenn die Fläche umgezogen ist)."""
        from shiboken6 import isValid
        s = canvas.__dict__.get("_drag_stage")
        if s is None or not isValid(s) or s.parentWidget() is not canvas.parentWidget():
            s = canvas.__dict__["_drag_stage"] = cls(canvas)
        return s

    def show_frame(self, items, fill, base=None):
        """items: [(x, y, w, h in Gerätepixeln, QImage)], gemalt in dieser Reihenfolge über fill (RGB 0..1) bzw. base
        (QPixmap der ganzen Fläche)."""
        self._stay()
        self.items, self.fill, self.base = items, QColor.fromRgbF(*(float(v) for v in fill[:3])), base
        if self.geometry() != self.canvas.geometry():
            self.setGeometry(self.canvas.geometry())
        if not self.isVisible():
            self.raise_()
            self.show()
        self.repaint()

    def paintEvent(self, ev):
        t0 = time.perf_counter()
        p = QPainter(self)
        if self.base is not None:
            p.drawPixmap(0, 0, self.base)
        else:
            p.fillRect(self.rect(), self.fill)
        r = self.devicePixelRatioF()             # wie matplotlib malen (sonst bei 150 % um ein Pixel versetzt)
        for x, y, w, h, img in self.items:
            if (img.width(), img.height()) == (w, h):
                img.setDevicePixelRatio(r)
                p.drawImage(QPointF(x / r, y / r), img)
            else:
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                p.drawImage(QRectF(x / r, y / r, w / r, h / r), img)
        p.end()
        self.paint_s = time.perf_counter() - t0

    def _stay(self):
        self.timer.stop()
        if self._cid is not None:
            self.canvas.mpl_disconnect(self._cid)
            self._cid = None

    def settle(self):
        """Bewegung zu Ende: verschwinden, sobald die Zeichenfläche das fertige Bild hat."""
        if not self.isVisible():
            return
        self._stay()
        self._cid = self.canvas.mpl_connect("draw_event", self._drawn)
        self.timer.start()

    def _drawn(self, _ev):
        ims = [im for ax in self.canvas.figure.axes for im in ax.images]
        if all(getattr(im, "_want", None) is None for im in ims):      # keine Fläche mehr im Hintergrund unterwegs
            QTimer.singleShot(0, self, lambda: self._cid is not None and self.leave())   # nicht, wenn schon wieder gedreht wird

    def leave(self):
        self._stay()
        self.items, self.base = [], None
        self.hide()


def label_image(rgba):
    """Ausschnitt mit Deckkraft (H×W×4, uint8) als QImage."""
    a = np.ascontiguousarray(rgba).copy()
    return QImage(a.data, a.shape[1], a.shape[0], 4 * a.shape[1], QImage.Format.Format_RGBA8888).copy() \
        .convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)