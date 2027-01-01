"""Wie lange eine Änderung wartet, bis gezeichnet wird. Beim Tippen und bei gedrückten Pfeiltasten soll nicht jede Ziffer ein
eigenes Bild und einen eigenen Rückgängig-Schritt ergeben; ein Klick auf Schalter, Chip, Auswahl oder Farbe ist dagegen fertig."""
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QAbstractSlider, QAbstractSpinBox, QApplication, QLineEdit, QPlainTextEdit, QTextEdit

CLICK_MS = 20             # mehrere Meldungen eines Klicks (Schalter und was er mitzieht) ergeben noch ein Bild


def typing():
    """Liegt der Fokus in einem Feld, dessen Wert sich gleich weiter ändern kann?"""
    w = QApplication.focusWidget()
    return isinstance(w, (QAbstractSpinBox, QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSlider))


class RenderTimer(QTimer):
    """Einmaliger Timer vor dem Zeichnen: `interval` beim Tippen, sonst `CLICK_MS`."""

    def __init__(self, parent, interval):
        super().__init__(parent, singleShot=True, interval=interval)
        self.pause = interval

    def start(self, *ms):
        super().start(*(ms or (self.pause if typing() else CLICK_MS,)))
