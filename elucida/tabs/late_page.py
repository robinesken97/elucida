"""Ergebnisseiten, deren Bild und Tabellen erst beim Zeigen entstehen (DFT: NBO, NICS, Ladungen): beim Aufbau des Tabs, nach
„Rückgängig“ und beim Wechsel der Geometrie sieht man sie nicht.

Wer so einen Inhalt liest, ohne dass die Seite zu sehen ist (Export, Word, Excel, Selbsttest), bekommt ihn trotzdem: der Zugriff
über das Attribut (`Filled`) füllt zuerst, und `DFTTab.ensure_rendered` füllt alles, bevor jemand die Tabellen des Tabs sucht."""
import traceback

from PySide6.QtCore import QEvent, QObject

from elucida.si import presets as PRE


class _OnShow(QObject):
    """Wie `TABS.ShowHook`, aber noch im Ereignis: die Seite ist gefüllt, bevor sie zum ersten Mal gezeichnet wird."""

    def __init__(self, widget, fn):
        super().__init__(widget)
        self.fn = fn
        widget.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show:
            self.fn()
        return False


class Late:
    """Inhalt einer Seite: fill() füllt sie, look() ist ein Fingerabdruck der Einstellungen des Tabs, von denen er abhängt (ändern
    die sich, während die Seite verborgen ist, entsteht er beim nächsten Zeigen neu)."""

    def __init__(self, tab, page, fill, look=None):
        self.tab, self.page, self.fill, self.look = tab, page, fill, look or (lambda: None)
        self.open, self.seen = False, None
        _OnShow(page, self._shown)

    def due(self):
        """Daten geändert: jetzt füllen, wenn die Seite zu sehen ist, sonst beim Zeigen."""
        self.open = True
        if self.page.isVisible():
            self.now()

    def drop(self):
        """Keine Daten mehr: nichts zu füllen."""
        self.open, self.seen = False, None

    def now(self):
        if self.open:
            self.open = False                                 # zuerst: fill liest dieselben Attribute
            self.seen = self._look()
            with PRE.drawing(None):                           # auch beim ersten Lesen mitten in einem Export: nie in dessen Bildstil
                self.fill()

    def _look(self):
        with PRE.drawing(None):
            return self.look()

    def again(self):
        """Aussehen des Tabs geändert, während die Seite zu sehen ist oder verborgen war?"""
        if not self.open and self.seen is not None and self._look() != self.seen:
            self.due()

    def _shown(self):
        try:
            self.again()
            self.now()
        except Exception:                                     # noqa: BLE001 – im Ereignis: melden, nie das Zeigen abbrechen
            self.tab.main.log_signal.emit(traceback.format_exc())


class Filled:
    """Attribut mit Inhalt einer `Late`-Seite (self.late[key]): beim Lesen ist es gefüllt. Das Füllen selbst darf es benutzen."""

    def __init__(self, key):
        self.key = key

    def __set_name__(self, owner, name):
        self.slot = "_late_" + name

    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        late = obj.__dict__.get("late", {}).get(self.key)
        if late is not None:
            late.now()
        try:
            return obj.__dict__[self.slot]
        except KeyError:
            raise AttributeError(self.slot[6:]) from None

    def __set__(self, obj, value):
        obj.__dict__[self.slot] = value
