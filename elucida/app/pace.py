"""Wie lange eine Änderung wartet, bis gezeichnet wird. Beim Tippen und bei gedrückten Pfeiltasten soll nicht jede Ziffer ein
eigenes Bild und einen eigenen Rückgängig-Schritt ergeben; ein Klick auf Schalter, Chip, Auswahl oder Farbe ist dagegen fertig."""
import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QAbstractSlider, QAbstractSpinBox, QApplication, QLineEdit, QPlainTextEdit, QTextEdit

from elucida.core import progress

CLICK_MS = 20             # mehrere Meldungen eines Klicks (Schalter und was er mitzieht) ergeben noch ein Bild


def typing():
    """Liegt der Fokus in einem Feld, dessen Wert sich gleich weiter ändern kann?"""
    w = QApplication.focusWidget()
    return isinstance(w, (QAbstractSpinBox, QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSlider))


class RenderTimer(QTimer):
    """Einmaliger Timer vor dem Zeichnen: `interval` beim Tippen und während einer Folge von Änderungen (Ziehen, Mausrad, schnelle
    Klicks), sonst `CLICK_MS`."""

    def __init__(self, parent, interval):
        super().__init__(parent, singleShot=True, interval=interval)
        self.pause, self.began, self.last = interval, 0.0, 0.0

    def start(self, *ms):
        now = time.monotonic()
        if now - self.last > self.pause / 1000:
            self.began = now                                    # eine neue Folge; ihr erster Klick meldet sich oft mehrfach
        self.last = now
        super().start(*(ms or (CLICK_MS if now - self.began < 2 * CLICK_MS / 1000 and not typing() else self.pause,)))

    def timerEvent(self, ev):
        """Während eines Exports zeichnet keine Vorschau: sie setzte mitten in einer Datei andere Schriften."""
        if progress.active():
            super().start(self.pause)
        else:
            super().timerEvent(ev)

    def later(self):
        """Mausrad und Ähnliches: nie mitten in der Bewegung zeichnen."""
        self.start(self.pause)
