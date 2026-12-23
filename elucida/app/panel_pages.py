"""Ergänzungen zu `app/panel.py` für Tabs mit mehreren Seiten und Dateiplätzen: Leiste und Fläche, die nur zeigen, was zur
gezeigten Seite gehört, seltene Zeilen hinter „Mehr“."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from elucida.app import panel as P
from elucida.app import style as STYLE


class PageDock(P.Dock):
    """Leiste, die Themen anderer Seiten verbirgt; ein Strich nur zwischen zwei gezeigten Gruppen."""

    def __init__(self, parent=None):
        self.order = []
        super().__init__(parent)

    def add(self, key, icon, text, tip=""):
        b = super().add(key, icon, text, tip)
        self.order.append(b)
        return b

    def add_line(self):
        super().add_line()
        self.order.append(self.lines[-1])

    def set_shown(self, keys):
        on = {b for k, b in self.buttons.items() if k in keys}
        for i, w in enumerate(self.order):
            if w in self.lines and any(x in on for x in self.order[:i]) and any(x in on and not x.icon_only for x in self.order[i + 1:]):
                on.add(w)
        if any(w.isHidden() == (w in on) for w in self.order):
            for w in self.order:
                w.setVisible(w in on)
            self.fit()


class PageStage(P.Stage):
    """Fläche, deren Leiste nur erscheint, wo es etwas zu wählen gibt: „⋯“ allein genügt nicht, ein einziges Thema steht schon
    in der Karte (`PanelTab.lone`)."""

    def fit_foot(self):
        n = sum(not b.isHidden() and not b.icon_only for b in self.dock.buttons.values())
        self.foot.setVisible(not self.empty and self.bar and n > 1)

    def set_mode(self, figure, empty):
        super().set_mode(figure, empty)
        self.fit_foot()


class Tail(QWidget):
    """Befehle von „⋯“ am Ende der Karte, wenn die Leiste fehlt: Untermenüs nebeneinander, einzelne Befehle je in einer Zeile.
    picked(Text, Knopf); die Befehle selbst baut der Tab beim Klick neu (`PanelTab._more_menu`)."""
    picked = Signal(str, QWidget)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.shown, self.buttons, self.box = None, [], None
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(P.BLEED, 2, P.CARD_PAD - 6, 0)
        self.hide()

    def set_items(self, items):
        """items = [(Text, Untermenü?)]"""
        if items != self.shown:
            self.shown, self.buttons, old = items, [], self.box
            if old is not None:
                self.v.removeWidget(old)
                old.hide()
                old.deleteLater()
            self.box = QWidget()
            v, row = QVBoxLayout(self.box), QHBoxLayout()
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(2)
            row.setSpacing(16)
            for text, sub in items:
                b = P.TextButton(text, "chevron" if sub else None)
                b.clicked.connect(lambda _=False, text=text, b=b: self.picked.emit(text, b))
                self.buttons.append(b)
                (row if sub else v).addWidget(b)
            row.addStretch(1)
            v.addLayout(row)
            self.v.addWidget(self.box)
        self.setVisible(bool(items))


class Extra(QWidget):
    """„Mehr …“ einer Karte: Textknopf, aufgeklappt stehen die Zeilen darüber. Ohne sichtbare Zeile verschwindet er."""
    toggled = Signal(bool)

    def __init__(self, text, less, opened=False, parent=None):
        super().__init__(parent)
        self.texts, self.topic, self.button = (text, less), P.Topic(), P.TextButton(text, "chevron")
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        v.addWidget(self.topic)
        v.addWidget(self.button)
        self.button.clicked.connect(lambda: self.set_open(not self.opened))
        self.opened = None
        self.set_open(opened)

    def set_open(self, on):
        if on != self.opened:
            self.opened = on
            self.topic.setVisible(on)
            self.button.icon_name = "up" if on else "chevron"
            self.button.setText(self.texts[on])
            self.button.updateGeometry()
            self.toggled.emit(on)

    def fit_rows(self):
        f = self.topic.form
        self.setVisible(any(not STYLE.item_at(f, i).widget().isHidden() for i in range(f.count())))


def warned(html):
    """Name eines Chips mit dem Punkt „hier ist etwas zu beachten“ (Grund im Tooltip und in der Karte)."""
    return f"{html} <span style='color:{STYLE.mark_color()}'>●</span>"
