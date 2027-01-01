"""Lebenszeichen langer Arbeiten im Hauptthread. `tick()` steht an Stellen, an denen ein Export sicher unterbrochen werden kann
(zwischen zwei Dateien, zwei Bildern); ohne laufenden Export tut es nichts. Was dabei geschieht (Fenster neu zeichnen, „Abbrechen“
prüfen), setzt `elucida.app.export_run` ein."""
import threading

_handler = None


class Cancelled(BaseException):
    """Abgebrochen. Kein `Exception`: die Exporte fangen Fehler einzelner Teile ab und machten sonst weiter."""


def install(fn):
    """fn() ab jetzt bei jedem `tick`; None: keins. -> das vorige"""
    global _handler
    old, _handler = _handler, fn
    return old


def active():
    return _handler is not None


def tick():
    if _handler is not None and threading.current_thread() is threading.main_thread():
        _handler()
