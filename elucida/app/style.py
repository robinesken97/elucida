"""Erscheinungsbild: Qt-Stil Fusion mit eigener Palette (hell/dunkel), zentralem Stylesheet und Symbolen.

Fusion sieht auf Windows, macOS und Linux gleich aus. Die Abbildungen (matplotlib) sind davon nicht betroffen.
Symbole sind kleine SVGs (Strichzeichnungen), werden in der Textfarbe gerendert und als PNG für das Stylesheet
abgelegt (PNG braucht kein Qt-Bildformat-Plugin)."""
from __future__ import annotations
import elucida

from pathlib import Path
import functools
import math
import os
import re

import shiboken6
from PySide6.QtCore import QByteArray, QCoreApplication, QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QAccessible, QAccessibleAnnouncementEvent, QColor, QFont, QFontDatabase, QFontMetrics, QGuiApplication,
                           QIcon, QImage, QPainter, QPalette, QPen, QPixmap)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QComboBox, QDialog, QScrollBar, QFileDialog, QFormLayout, QFrame,
                               QGroupBox, QHeaderView,
                               QHBoxLayout, QLabel, QLineEdit, QMessageBox, QRadioButton, QScrollArea, QSizePolicy, QPushButton, QStyle,
                               QStyledItemDelegate, QStyleFactory, QStyleOptionViewItem, QPlainTextEdit, QTableWidget, QTextEdit, QVBoxLayout, QWidget, QTabWidget)

def _number_locale():
    """Dezimalpunkt in allen Zahlenfeldern (wissenschaftliche Konvention, Nutzerwunsch), ohne Tausendertrennzeichen –
    unabhängig von der Systemsprache; beim Import, also vor dem ersten Zahlenfeld."""
    from PySide6.QtCore import QLocale
    loc = QLocale(QLocale.C)
    loc.setNumberOptions(QLocale.OmitGroupSeparator | QLocale.RejectGroupSeparator)
    QLocale.setDefault(loc)


_number_locale()

COLORS = {
    # Abstufung wie im Entwurf: Seite < Karte, Felder etwas abgesetzt, warme Grautöne, dezente Ränder
    "light": dict(window="#F4F3EF", card="#FFFFFF", field="#FAF9F6", button="#FFFFFF", hover="#EFEEE9",
                  border="#CDCBC4", border_strong="#ADABA3", text="#1F1E1C", text2="#52514C",
                  disabled="#9F9D96", accent="#2E6BD6", accent_hover="#255BBB", on_accent="#FFFFFF",
                  alt="#F7F6F3", check_border="#8A8880", side="#ECEBE5", sel="#DDDBD3", ok="#1A7F52", on_ok="#FFFFFF",
                  muted="#6E6C66", control="#908E86", note="#96590A", warn="#C0392F", focus="#1F5FD0",
                  hair="#D0CEC7", head="#46453F", dim="#5E5C56"),
    "dark": dict(window="#141413", card="#1C1C1B", field="#111110", button="#232322", hover="#2B2B29",
                 border="#2D2D2B", border_strong="#4C4C48", text="#EDECE8", text2="#ABA9A2",
                 disabled="#696863", accent="#3672D6", accent_hover="#2D67C8", on_accent="#FFFFFF",
                 alt="#181817", check_border="#7A7872", side="#181817", sel="#2F2F2C", ok="#55C795", on_ok="#101010",
                 muted="#8E8C86", control="#6C6B65", note="#E09A3A", warn="#E8746F", focus="#7BA6F0",
                 hair="#424140", head="#C2C0B6", dim="#B1AFA7"),
    # Hoher Kontrast (Text und Ränder mindestens 7 : 1 auf allen Flächen): eigene Werte je Rolle, damit `_hex_map` zurückfindet
    "light-contrast": dict(window="#FDFDFD", card="#FFFFFF", field="#FEFEFE", button="#FFFFFF", hover="#E4E4E2",
                           border="#555554", border_strong="#404040", text="#050505", text2="#262625",
                           disabled="#6B6B6A", accent="#0A43A8", accent_hover="#08357F", on_accent="#FFFFFF",
                           alt="#F6F6F5", check_border="#303030", side="#F2F2F1", sel="#D2D2D0", ok="#0B5031", on_ok="#FFFFFF",
                           muted="#333332", control="#2F2F2F", note="#5E3600", warn="#8E130B", focus="#0A3FA0",
                           hair="#525251", head="#232322", dim="#313130"),
    "dark-contrast": dict(window="#010101", card="#060606", field="#030303", button="#070707", hover="#303030",
                          border="#A5A5A3", border_strong="#C0C0BF", text="#FEFEFE", text2="#E4E4E2",
                          disabled="#9A9A98", accent="#8CB8FF", accent_hover="#B0CFFF", on_accent="#020202",
                          alt="#0A0A0A", check_border="#D8D8D6", side="#080808", sel="#444443", ok="#6FE3B0", on_ok="#040404",
                          muted="#D0D0CE", control="#CFCFCD", note="#FFC061", warn="#FFA8A3", focus="#FFE14D",
                          hair="#A7A7A5", head="#EBEBE9", dim="#D7D7D5"),
}

_SVG = {
    "open": '<path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2h9A1.5 1.5 0 0 1 21 9.5v8a1.5 1.5 0 0 1-1.5 1.5h-15'
            'A1.5 1.5 0 0 1 3 17.5z"/>',
    "export": '<path d="M12 4v11M7.5 10.5 12 15l4.5-4.5M5 20h14"/>',
    "reveal": '<path d="M3 7.5A1.5 1.5 0 0 1 4.5 6h4l2 2h9A1.5 1.5 0 0 1 21 9.5v8a1.5 1.5 0 0 1-1.5 1.5h-15'
              'A1.5 1.5 0 0 1 3 17.5z"/><path d="M10 16l4.5-4.5M11.5 11.5h3v3"/>',
    "reset": '<path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3"/><path d="M4.5 4.5v4h4"/>',
    "compound": '<path d="M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z"/><circle cx="12" cy="12" r="3.6"/>',
    "new": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5M13 12v6M10 15h6"/>',
    "save": '<path d="M5 4h11l3 3v13H5z"/><path d="M8 4v5h7V4M8 20v-6h8v6"/>',
    "undo": '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    "redo": '<path d="m15 14 5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
    "add": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4 7h16M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    "move_up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "move_down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "up": '<path d="M7 14.5 12 9.5l5 5"/>',
    "down": '<path d="M7 9.5l5 5 5-5"/>',
    "check": '<path d="M6 12.5l4 4 8-9"/>',
    "dash": '<path d="M7 12h10"/>',
    "grid": '<path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"/>',
    "rows": '<path d="M4 6h16M4 12h16M4 18h16"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "open_check": '<path d="M21 12a9 9 0 1 1-9-9M8 12l3 3 8-9"/>',
    "flask": '<path d="M9 3h6M10 3v6L4.5 18.5A1.5 1.5 0 0 0 5.8 21h12.4a1.5 1.5 0 0 0 1.3-2.5L14 9V3M7.5 15h9"/>',
    "help": '<circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.6 2.2c-.8.4-1.1 1-1.1 1.8M12 17h.01"/>',
    "theme": '<circle cx="12" cy="12" r="9"/><path d="M12 3v18" /><path d="M12 7h6M12 12h9M12 17h6"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    "sun": '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.5M12 19v2.5M2.5 12H5M19 12h2.5M5.3 5.3l1.8 1.8M16.9 16.9l1.8 1.8'
           'M5.3 18.7l1.8-1.8M16.9 7.1l1.8-1.8"/>',
    "moon": '<path d="M20.5 13.2A8.6 8.6 0 1 1 10.8 3.5a6.8 6.8 0 0 0 9.7 9.7z"/>',
    "chevron": '<path d="m7 9.5 5 5 5-5"/>',
    "home": '<path d="M3.5 11.5 12 4l8.5 7.5M6 9.5V20h12V9.5"/>',
    "wand": '<path d="M5 19 15.5 8.5M14 4v3M12.5 5.500h3M19.5 9.500v3M18 11h3M8 4.500v2M7 5.500h2"/>',
    "type": '<path d="M5 7V5h14v2M12 5v14M9.5 19h5"/>',
    "fit": '<path d="M4 9V5.500A1.5 1.5 0 0 1 5.5 4H9M15 4h3.500A1.5 1.5 0 0 1 20 5.500V9M20 15v3.500a1.5 1.5 0 0 1-1.5 1.500H15'
           'M9 20H5.500A1.5 1.5 0 0 1 4 18.500V15"/>',
    "panel": '<path d="M5.5 4.500h13A1.5 1.5 0 0 1 20 6v12a1.5 1.5 0 0 1-1.5 1.500h-13A1.5 1.5 0 0 1 4 18V6a1.5 1.5 0 0 1 1.5-1.500z'
             'M14.5 4.500v15"/>',
    "more": '<path d="M6 12h.01M12 12h.01M18 12h.01" stroke-width="2.6"/>',
    "copy": '<rect x="8.5" y="8.5" width="11" height="11" rx="1.5"/>'
            '<path d="M15.5 8.5V6A1.5 1.5 0 0 0 14 4.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
}

# Hinweistexte und Platzhalter: `muted` des Designs (≥ 4,5:1 auf Karte und Feld, unslop #8; vorher „gray“ 3,9:1 bzw.
# Platzhalter `disabled` 2,2:1) über die Palette, damit der Designwechsel ihn nachzieht
HINT_CSS = "color: palette(placeholder-text);"
QTY = "\u200b"                      # hinter einem einzelnen Buchstaben: als Größe kursiv setzen (siehe _SCI)


def __getattr__(name):
    """Warnfarben sind Rollen des Designs (Kontrast >= 4.5 hell und dunkel): `WARN_COLOR`, `WARN_CSS` (Warnungen: fehlende
    Molmasse, Farbe unvollständig) und `NOTE_CSS` (beachten, aber kein Fehler) gelten immer für das aktuelle Design. Deshalb
    nie einzeln importieren, sondern als `STYLE.WARN_CSS` lesen."""
    c = colors()
    if name == "WARN_COLOR":
        return c["warn"]
    if name in ("WARN_CSS", "NOTE_CSS"):
        return f"color: {c['warn' if name == 'WARN_CSS' else 'note']};"
    raise AttributeError(name)


def make_form(parent=None):
    """QFormLayout mit gleichem Aussehen auf allen Systemen (macOS: sonst rechtsbündige Beschriftungen und
    Felder in Mindestbreite, dadurch abgeschnittene Platzhalter)."""
    f = QFormLayout(parent)
    f.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    f.setFormAlignment(Qt.AlignLeft | Qt.AlignTop)
    f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    f.setRowWrapPolicy(QFormLayout.DontWrapRows)
    return f


def align_forms(forms):
    """Beschriftungsspalte aller Formulare gleich breit machen."""
    labels = [item_at(f, i, QFormLayout.LabelRole).widget() for f in forms for i in range(f.rowCount())
              if item_at(f, i, QFormLayout.LabelRole) and item_at(f, i, QFormLayout.LabelRole).widget()]
    width = max((lb.sizeHint().width() for lb in labels), default=0)
    # höchstens ~32 Zeichen breit: längere Beschriftungen brechen um, statt die Spalte (und damit die Abbildung) zu
    # verbreitern – wichtig bei breiterer Schrift (Windows)
    if labels:
        width = min(width, labels[0].fontMetrics().averageCharWidth() * 32)
    for lb in labels:
        if isinstance(lb, QLabel):
            lb.setWordWrap(True)
        lb.setMinimumWidth(width)
        lb.setMaximumWidth(width)
        lb.setProperty("formlabel", True)


def compact(*spins):
    """Zahlenfelder nicht über die ganze Breite ziehen."""
    for sp in spins:
        sp.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        sp.setMinimumWidth(90)


_mode = "light"                      # hell oder dunkel: Bilder, Zeichenfläche, Symbole
_look = "light"                      # Schlüssel in COLORS: `_mode`, mit hohem Kontrast „-contrast“ dahinter
base_style = ""                      # Name des Qt-Stils (app.style() ist mit Stylesheet ein Proxy)


def colors():
    return COLORS[_look]


SWATCH_BORDER = {"light": "#777", "dark": "#B5B3AC", "light-contrast": "#333", "dark-contrast": "#DDD"}


def swatch_border():
    """Rand der Farbfelder (`color_button`): im Dunkeln hell, sonst wirkt ein schwarzes Feld auf der Karte leer."""
    return SWATCH_BORDER[_look]


def swatch_css(color, css="", pale=True):
    """Stylesheet eines Farbfelds; gesperrt (Karte oder Feld aus) blass wie die ausgegrauten Farbrollen (`sync_roles`:
    30 % Farbe im Grau deaktivierter Texte), sonst wirkte ein gesperrtes Feld bedienbar (Sichtung 1.4.0).
    pale=False: Feld zeigt gesperrt die Farbe im Bild (CV-Farbverlauf), nur der Rand wird grau."""
    q, grey = QColor(color), QColor(colors()["disabled"])
    pale = QColor(*(round(0.3 * a + 0.7 * b) for a, b in zip(q.getRgb()[:3], grey.getRgb()[:3]))).name() if pale \
        else color
    return (f"QPushButton {{ {css or ''}background-color: {color}; border: 1px solid {swatch_border()}; }} "
            f"QPushButton:disabled {{ background-color: {pale}; border-color: {colors()['border_strong']}; }}")


ICON_PX, BUTTON_ICON_PX = 16, 20       # Symbol; Feld des Symbols in Knöpfen (Stylesheet `icon-size`)
_ICON_SCALES = (1, 1.25, 1.5, 1.75, 2, 2.5, 3)
_LONE = set()                          # cacheKey der Symbole für Knöpfe ohne Text (Selbsttest)
_THEMED = {}                           # cacheKey -> (Name, Farbrolle, lone | Größe): Symbole in Palettenfarbe (retheme)


@functools.lru_cache(maxsize=4096)
def _render(name, color, px, stroke=1.8, box=None, left=False):
    """Symbol als Bild mit `px` Kantenlänge; `box`: größeres Feld, Symbol darin mittig bzw. `left` am linken Rand.
    Gemerkt (28 Bilder je Symbol, jeder Tab braucht Dutzende Symbole); das Bild nie ändern."""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" '
           f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{_SVG[name]}</svg>')
    box = box or px
    img = QImage(box, box, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    QSvgRenderer(QByteArray(svg.encode())).render(p, QRectF(0 if left else (box - px) // 2, (box - px) // 2, px, px))
    p.end()
    return img


def icon(name, color=None, lone=False):
    """QIcon in Textfarbe (oder `color`), scharf bei jeder Bildschirmskalierung. Qt setzt in Knöpfen fest 4 px zwischen
    Symbol und Text (QStyleSheetStyle, nicht einstellbar): breite Symbole klebten am Text (Nutzerhinweis 2026-11-13).
    Knöpfe fragen deshalb ein 20-px-Feld an (`QPushButton {icon-size}`), in dem das 16-px-Symbol links sitzt -> 8 px
    bis zum Text, der Rand links bleibt. `lone`: Knopf ohne Text, Symbol mittig. Menüs, Leisten und Listen (16/18 px)
    bekommen das Symbol unverändert; je Skalierung eigene Bilder, weil Qt sonst nur nach Pixelgröße wählt
    (16 px bei 125 % = 20 px)."""
    ic = QIcon()
    role = color or "text"                                  # Farbrolle (Schlüssel von COLORS) folgt dem Design
    color = colors().get(role, color)
    for sc in _ICON_SCALES:
        variants = [(px, None) for px in (ICON_PX, 18, 64)] + [(ICON_PX, BUTTON_ICON_PX)]
        for px, box in variants:
            pm = QPixmap.fromImage(_render(name, color, round(px * sc), box=box and round(box * sc), left=not lone))
            pm.setDevicePixelRatio(sc)
            ic.addPixmap(pm)
    if lone:
        _LONE.add(ic.cacheKey())
    if role in COLORS["light"]:
        _THEMED[ic.cacheKey()] = (name, role, lone)
    return ic


def pixmap(name, size=16, color=None):
    """Symbol als Bild; color: Farbrolle (Schlüssel von COLORS, folgt dem Design) oder feste Farbe."""
    ratio = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
    role = color or "text"
    pm = QPixmap.fromImage(_render(name, colors().get(role, color), int(round(size * ratio))))
    pm.setDevicePixelRatio(ratio)
    if role in COLORS["light"]:
        _THEMED[pm.cacheKey()] = (name, role, size)
    return pm


def set_accent(button, on, icon_name=None):
    """Hauptknopf (blau) an/aus: je Ansicht genau einer. icon_name: Symbol passend zur Fläche neu setzen."""
    button.setProperty("accent", bool(on))
    if icon_name:
        button.setIcon(icon(icon_name, "on_accent" if on else None))
    button.style().unpolish(button)
    button.style().polish(button)


def list_button(txt):
    """Knopf über einer Liste: ↑/↓ nur als Symbol (mit Tooltip), Entfernen mit Papierkorb,
    Hinzufügen („…“) mit Plus."""
    from elucida.app.i18n import T
    b = QPushButton(txt)
    if txt in ("↑", "↓"):
        b.setText("")
        b.setIcon(icon("move_up" if txt == "↑" else "move_down", lone=True))
        b.setToolTip(T("move_up" if txt == "↑" else "move_down"))
    elif txt == T("remove"):
        b.setIcon(icon("trash"))
    elif txt.endswith("…"):
        b.setIcon(icon("add"))
    return b


class _EmptyNote(QObject):
    """Grauer Platzhalter mitten in einer leeren Tabelle, Liste oder einem leeren Textfeld; verschwindet mit dem ersten
    Inhalt (grafische Sichtung 2026-11-11: leere Tabellen zeigten nur ihren Kopf)."""

    def __init__(self, view, text):
        super().__init__(view)
        from PySide6.QtWidgets import QAbstractItemView
        self.view = view
        self.label = QLabel(text, view.viewport())
        self.label.setWordWrap(True)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet(HINT_CSS + " font-size: 14px; background: transparent;")
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        view.viewport().installEventFilter(self)
        if isinstance(view, QAbstractItemView):
            m = view.model()
            self.empty = lambda: m.rowCount() == 0
            for sig in (m.rowsInserted, m.rowsRemoved, m.modelReset):
                sig.connect(self.sync)
        else:                                                # QTextEdit/QTextBrowser
            self.empty = lambda: view.document().isEmpty()
            view.textChanged.connect(self.sync)
        self.sync()

    def sync(self, *_):
        if not shiboken6.isValid(self.view):                 # Neuaufbau: gelöscht
            return
        self.label.setVisible(self.empty())
        self.label.setGeometry(self.view.viewport().rect().adjusted(12, 0, -12, 0))

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize:
            self.sync()
        return False


def empty_note(view, text):
    """Platzhalter für eine leere Tabelle/Liste/ein leeres Textfeld setzen (siehe _EmptyNote)."""
    view._empty_note = _EmptyNote(view, text)
    return view


def hide_when_empty(table):
    """Dateiliste ohne Einträge ausblenden (Leer-Zustand: die Anleitung rechts nennt Dateien und ersten Schritt); mit
    Einträgen so hoch wie ihre Zeilen (ui.md: Tabellen der linken Spalte), höchstens so hoch wie vorgesehen, darüber
    scrollen – vorher standen unter ein, zwei Dateien 90–120 px leer (Sichtung 1.4.0)."""
    def upd(*_):
        if not shiboken6.isValid(table):                     # Neuaufbau: gelöscht
            return
        n = table.model().rowCount()
        table.setVisible(n > 0)
        if not n:
            return
        rh, fw = table.verticalHeader().defaultSectionSize(), 2 * table.frameWidth()
        hdr = table.horizontalHeader().sizeHint().height() if not table.horizontalHeader().isHidden() else 0
        if getattr(table, "_hug_top", None) is None:         # vorgesehene Höhe: Höchstmaß, sonst Wunschgröße/Mindestmaß
            mx = table.maximumHeight()
            table._hug_top = max(mx if mx < 16777215 else table.sizeHint().height(), table.minimumHeight())
        h = hdr + min(n, max(1, (table._hug_top - hdr - fw) // rh)) * rh + fw
        table.setMinimumHeight(h)
        table.setMaximumHeight(h)
    table._hug_upd = upd                                     # tidy (whole_rows) und Anzeigen rechnen neu: Zeilenhöhe/Kopf
    _OnShow(table, upd)                                      # stehen erst nach Stylesheet und tidy fest
    m = table.model()
    for sig in (m.rowsInserted, m.rowsRemoved, m.modelReset):
        sig.connect(upd)
    upd()


class _OnShow(QObject):
    """Ruft `cb`, wenn `w` gezeigt wird oder Schrift/Stil wechselt."""

    def __init__(self, w, cb):
        super().__init__(w)
        self.cb = cb
        w.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Show, QEvent.FontChange, QEvent.StyleChange):
            self.cb()
        return False


def draw_switch(p, r, on, enabled=True):
    """Schalter an/aus wie `panel.Toggle`, 34 x 20."""
    c = colors()
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setOpacity(1.0 if enabled else 0.45)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(c["accent" if on else "control"]))
    p.drawRoundedRect(r, 10, 10)
    p.setBrush(QColor(c["on_accent"]))
    p.drawEllipse(QRectF(r.right() - 18 if on else r.x() + 2, r.y() + 2, 16, 16))
    p.restore()


SWITCH_COL_W = 56                      # Schalter 34 und ringsum 11: Platz für die schmale Bildlaufleiste


class _SideBar(QScrollBar):
    """Schmale Bildlaufleiste über dem rechten Rand einer Tabelle: die Spalten bleiben gleich breit, und in einer gespiegelten
    Tabelle (`switch_table`) steht sie trotzdem rechts."""

    def __init__(self, t):
        super().__init__(Qt.Vertical, t)
        self.t, bar = t, t.verticalScrollBar()
        t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.valueChanged.connect(bar.setValue)
        bar.valueChanged.connect(self.setValue)
        bar.rangeChanged.connect(self.follow)
        t.installEventFilter(self)
        self.follow()

    def follow(self, *_):
        bar, top = self.t.verticalScrollBar(), self.t.horizontalHeader().height()
        self.setRange(bar.minimum(), bar.maximum())
        self.setPageStep(bar.pageStep())
        self.setSingleStep(bar.singleStep())
        self.setValue(bar.value())
        self.setGeometry(self.t.width() - 10, top, 10, max(0, self.t.height() - top))
        self.setVisible(bar.maximum() > bar.minimum())
        self.raise_()

    def eventFilter(self, _obj, ev):
        if ev.type() in (QEvent.Resize, QEvent.Show):
            self.follow()
        return False


def rows_height(t, most):
    """Höhe einer Tabelle für Kopf und die ersten `most` sichtbaren Zeilen (eine Zeile kann höher sein, `wrap_rows`)."""
    hs = [t.rowHeight(i) for i in range(t.rowCount()) if not t.isRowHidden(i)][:most]
    return t.horizontalHeader().sizeHint().height() + sum(hs) + 2


def wrap_rows(t, col, most, lines=3):
    """Zeilen mit langem Text in Spalte `col` (`RichDelegate`) werden höher, der Text bricht um. -> etwas geändert?"""
    d, room, new = t.itemDelegateForColumn(col), t.columnWidth(col) - _CellDelegate.PAD, False
    for i in range(t.rowCount()):
        it = t.item(i, col)
        if it is None:
            continue
        o = QStyleOptionViewItem()
        o.font = t.font()
        doc = d.wrapped(o, t.model().index(i, col), room)
        one = QFontMetrics(t.font()).lineSpacing()
        h = CHECK_ROW_H if doc.size().height() < 1.6 * one else min(math.ceil(doc.size().height()), lines * one + 2) + 10
        if t.rowHeight(i) != h:
            t.setRowHeight(i, h)
            new = True
    h = rows_height(t, most)
    if t.rowCount() and t.height() != h:
        t.setFixedHeight(h)
        new = True
    return new


def switch_table(t, mirror=False):
    """Tabelle einer Karte: statt der Kästchen vorn Schalter am rechten Rand wie in den übrigen Zeilen (Nutzerwunsch 2026-12-24).
    mirror: Tabelle mit Zeilen über alle Spalten (Gruppenköpfe); Qt legt sie nur gespiegelt richtig, wenn Spalte 0 rechts steht."""
    from PySide6.QtWidgets import QHeaderView
    if t.property("switches"):
        return
    hh = t.horizontalHeader()
    t.setProperty("switches", True)
    _SideBar(t)
    hh.setSectionResizeMode(0, QHeaderView.Fixed)
    t.setColumnWidth(0, SWITCH_COL_W)
    if mirror:
        for i in range(hh.count()):
            hh.moveSection(hh.visualIndex(i), i)
        t.setLayoutDirection(Qt.RightToLeft)
    else:
        hh.moveSection(hh.visualIndex(0), hh.count() - 1)


class _CellDelegate(QStyledItemDelegate):
    """Tabellenzellen mittig wie die Spaltenüberschriften (Nutzerwunsch); Kästchen ohne Text mittig in der Zelle (Qt
    setzt es sonst an den linken Rand) – Zeichnen und Klicken über dasselbe Rechteck."""

    PAD = 12        # Luft links und rechts in jeder Zelle: Spalten nach Inhalt standen sonst Zahl an Zahl

    def initStyleOption(self, option, index):
        super().initStyleOption(option, index)
        left = option.widget.property("leftcol") if option.widget is not None else None
        # Listen mit Abschnitten (Tab „Export“): Namensspalte linksbündig, sonst mittig wie die Köpfe
        option.displayAlignment = (Qt.AlignLeft | Qt.AlignVCenter) if left is not None and index.column() == left \
            else Qt.AlignCenter
        option.direction = Qt.LeftToRight                    # Tabelle mit Schaltern rechts: Text bleibt links nach rechts

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width() + 2 * self.PAD, s.height())

    def _box(self, option, index):
        if index.data(Qt.DisplayRole) or index.data(Qt.CheckStateRole) is None:
            return None
        if option.widget is not None and option.widget.property("switches"):
            r = QRect(0, 0, 34, 20)
            r.moveCenter(option.rect.center())
            return r
        o = QStyleOptionViewItem(option)
        o.features |= QStyleOptionViewItem.HasCheckIndicator
        st = option.widget.style() if option.widget is not None else QApplication.style()
        r = st.subElementRect(QStyle.SE_ItemViewItemCheckIndicator, o, option.widget)
        r.moveCenter(option.rect.center())
        return r

    SEL_BAR = 3     # Akzentstrich links an der gewählten Zeile (unslop #3)
    SEL_GAP = 4     # gewählte Zeile einer Häkchen-Tabelle: Lücke zwischen den Zellen als Spaltentrenner (Nutzerwunsch)

    def paint(self, painter, option, index):
        painter.setLayoutDirection(Qt.LeftToRight)
        if option.state & QStyle.State_Selected:             # Auswahl selbst zeichnen: gleich auf allen Systemen
            painter.fillRect(option.rect, QColor(colors()["sel"]))   # (Windows: blaue Kästchen-Spalte, gerastertes
            o = QStyleOptionViewItem(option)                 # Blau unter Rich-Text, Bericht pre-1.5.0)
            o.state &= ~QStyle.State_Selected
            self._paint(painter, o, index)
        else:
            self._paint(painter, option, index)
        w = option.widget
        if option.state & QStyle.State_Selected and w is not None and w.property("selgap"):
            v, r, half = w.horizontalHeader().visualIndex(index.column()), option.rect, self.SEL_GAP // 2
            v = w.horizontalHeader().count() - 1 - v if w.isRightToLeft() else v
            col = QColor(colors()["field"])                  # Grund der Tabelle (Stylesheet)
            if v > 0:
                painter.fillRect(r.x(), r.y(), half, r.height(), col)
            if v < w.horizontalHeader().count() - 1:
                painter.fillRect(r.right() + 1 - half, r.y(), half, r.height(), col)
        hh = getattr(w, "horizontalHeader", None)            # Listen: eine Spalte
        if option.state & QStyle.State_Selected and w is not None \
                and index.column() == (hh().logicalIndexAt(0) if hh is not None else 0):
            r = option.rect                                  # gewählte Zeile: Akzentstrich links (Fläche leise, unslop #3)
            painter.fillRect(r.x(), r.y(), self.SEL_BAR, r.height() - 1, QColor(colors()["accent"]))
        painter.save()                                       # feine Linie unter jeder Zeile statt eines Gitters:
        painter.setPen(QColor(colors()["border"]))           # alle Tabellen sehen gleich aus (Nutzerwunsch)
        painter.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())
        painter.restore()

    def _paint(self, painter, option, index):
        r = self._box(option, index)
        if r is None:
            return super().paint(painter, option, index)
        st = option.widget.style() if option.widget is not None else QApplication.style()
        o = QStyleOptionViewItem(option)
        self.initStyleOption(o, index)
        o.features &= ~QStyleOptionViewItem.HasCheckIndicator      # nur Hintergrund/Auswahl der Zelle
        st.drawControl(QStyle.CE_ItemViewItem, o, painter, option.widget)
        if option.widget is not None and option.widget.property("switches"):
            return draw_switch(painter, QRectF(r), Qt.CheckState(index.data(Qt.CheckStateRole)) == Qt.Checked,
                               bool(index.flags() & Qt.ItemIsUserCheckable))
        c = QStyleOptionViewItem(option)
        c.rect = r
        cs = Qt.CheckState(index.data(Qt.CheckStateRole))
        c.state &= ~(QStyle.State_On | QStyle.State_Off | QStyle.State_NoChange)
        c.state |= {Qt.Checked: QStyle.State_On, Qt.PartiallyChecked: QStyle.State_NoChange}.get(cs, QStyle.State_Off)
        st.drawPrimitive(QStyle.PE_IndicatorItemViewItemCheck, c, painter, option.widget)

    def editorEvent(self, event, model, option, index):
        r = self._box(option, index)
        if r is not None and event.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                                              QEvent.MouseButtonDblClick):
            if event.button() != Qt.LeftButton or not r.contains(event.position().toPoint()):
                return False
            fl = index.flags()
            if event.type() == QEvent.MouseButtonRelease and fl & Qt.ItemIsUserCheckable and fl & Qt.ItemIsEnabled:
                cs = Qt.CheckState(index.data(Qt.CheckStateRole))
                model.setData(index, (Qt.Unchecked if cs == Qt.Checked else Qt.Checked).value, Qt.CheckStateRole)
            return True
        return super().editorEvent(event, model, option, index)


class _RoundFrame(QWidget):
    """Runde Ecken einer Tabelle/Liste (Nutzerwunsch 2026-11-21: oben und unten rund wie die Felder): Kopf, Zeilen und
    Auswahl malen eckig bis an den Rahmen. Diese Schicht über der ganzen Tabelle füllt außerhalb des runden Rahmens mit
    der Farbe dahinter und zieht den Rahmen nach (geglättet, auch HiDPI); Maus und Ziehen gehen durch."""

    def __init__(self, view):
        super().__init__(view)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.view = view
        view.installEventFilter(self)
        self.setGeometry(view.rect())
        self.raise_()
        self.show()                                          # Kind einer schon sichtbaren Tabelle bliebe sonst verborgen

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Resize, QEvent.Show):
            self.setGeometry(self.view.rect())
            self.raise_()
        elif ev.type() in (QEvent.ChildAdded, QEvent.LayoutRequest):   # neue Kinder, Bildlaufleiste erscheint: danach obenauf
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self, self.raise_)
        return False

    def _behind(self):
        p = self.view.parentWidget()
        while p is not None:
            name = p.objectName()
            if isinstance(p, QGroupBox) or name in ("card", "matrixPanel", "recentRow"):
                return colors()["card"]
            if name == "sideBar":
                return colors()["side"]
            if p.isWindow():
                break
            p = p.parentWidget()
        return colors()["window"]

    def paintEvent(self, ev):
        from PySide6.QtGui import QPainterPath, QPen
        r, rad = QRectF(self.rect()), FIELD_RADIUS
        inner = QPainterPath()
        inner.addRoundedRect(r, rad, rad)
        outside = QPainterPath()
        outside.addRect(r)
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(outside.subtracted(inner), QColor(self._behind()))
        p.setPen(QPen(QColor(colors()["border"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), rad - 0.5, rad - 0.5)
        p.end()


def round_frame(view):
    """Tabelle/Liste mit Rahmen rund abschließen (einmal je Tabelle; tidy, Tabellen-Helfer, Dialoge)."""
    if view.frameShape() != QFrame.NoFrame and not isinstance(view.__dict__.get("_round"), _RoundFrame):
        view._round = _RoundFrame(view)
    return view


def round_frames(root):
    """round_frame für alle Tabellen, Listen und Bäume unter root (nicht Kopfzeilen oder Listen von Auswahlfeldern)."""
    from PySide6.QtWidgets import QAbstractItemView, QListWidget, QTableView, QTreeWidget
    for v in root.findChildren(QAbstractItemView):
        if isinstance(v, (QTableView, QListWidget, QTreeWidget)):
            round_frame(v)


CHECK_ROW_H = 30


class _ListDelegate(_CellDelegate):
    """Zeilen einer Liste wie Tabellenzeilen."""

    def sizeHint(self, option, index):
        return QSize(super().sizeHint(option, index).width(), CHECK_ROW_H)

CHECK_COL_W = 44          # Spalte nur für das Kästchen: genug Fläche zum Treffen, überall gleich


def check_columns(table):
    """Kästchen stehen in einer eigenen schmalen Spalte ohne Kopftext, nie mit Text in einer Zelle (Nutzerwunsch
    2026-11-11): jede Spalte ohne Kopftext bekommt die feste Breite CHECK_COL_W."""
    from PySide6.QtWidgets import QHeaderView
    hh = table.horizontalHeader()
    for i in range(table.columnCount()):
        it = table.horizontalHeaderItem(i)
        if it is not None and not it.text():
            hh.setSectionResizeMode(i, QHeaderView.Fixed)
            hh.resizeSection(i, SWITCH_COL_W if table.property("switches") else CHECK_COL_W)


def fit_columns(table):
    """Spalten nach Inhalt (Kopf und Zellen, mit Luft); freier Platz verteilt sich gleichmäßig auf alle Textspalten, die
    dehnbare Spalte nimmt den Rest. Vorher blieben die Nebenspalten bei Qts 100 px bzw. ohne Luft: der Name war
    abgeschnitten, während „T [K]“ leer stand, oder Zahl stand an Zahl neben einer halb leeren Namensspalte
    (Nutzerwunsch 2026-11-13: keine Spalte viel zu breit, keine ohne Platz)."""
    from PySide6.QtWidgets import QHeaderView
    hh = table.horizontalHeader()
    need, fixed, raw = {}, 0, {}
    for c in range(table.columnCount()):
        head = table.horizontalHeaderItem(c)
        if table.isColumnHidden(c):
            continue
        if head is None or not head.text():                   # Kästchenspalten: check_columns
            fixed += SWITCH_COL_W if table.property("switches") else CHECK_COL_W
            continue
        w = hh.fontMetrics().horizontalAdvance(head.text())
        for r in range(table.rowCount()):
            cell, it = table.cellWidget(r, c), table.item(r, c)
            if cell is not None:
                w = max(w, cell.sizeHint().width() - 2 * _CellDelegate.PAD, 76)   # Farbfeld: 76 px wie bisher
            elif it is not None:
                w = max(w, table.fontMetrics().horizontalAdvance(it.text()))
        need[c], raw[c] = max(56, w + 2 * _CellDelegate.PAD), w
    avail = table.viewport().width() if table.isVisible() else INNER_W - 2     # linke Spalte: Karteninhalt ohne Rahmen
    names = table.property("stretch_cols") or [c for c in need if hh.sectionResizeMode(c) == QHeaderView.Stretch]
    table.setProperty("stretch_cols", names)
    names = [c for c in names if c in need]
    if names and avail - fixed - sum(need.values()) < 0:      # Namen vor Luft (Sichtung): Nebenspalten mit 6 px je Seite
        for c in need:
            if c not in names:
                need[c] = raw[c] + 12
    extra = max(0, min(40, (avail - fixed - sum(need.values())) // max(1, len(need))))
    for c, w in need.items():
        if c not in names:
            hh.resizeSection(c, w + extra)
    if len(names) > 1:                  # mehrere dehnbare Spalten: Platz nach Bedarf statt halbe-halbe (Qt), die letzte
        last = max(names, key=hh.visualIndex)                 # nimmt den Rest
        room = avail - fixed - sum(hh.sectionSize(c) for c in need if c not in names)
        tot = sum(need[c] for c in names)
        for c in names:
            if c != last:
                hh.setSectionResizeMode(c, QHeaderView.Interactive)
                hh.resizeSection(c, max(ELIDE_MIN_W // 2, min(need[c], room * need[c] // tot) if room < tot else need[c]
                                        + (room - tot) * need[c] // tot))
    check_columns(table)


ELIDE_MIN_W = 90                       # schmalste Namensspalte, bevor eine FitGrid-Tabelle doch quer rollt


class FitGrid(QTableWidget):
    """Ergebnistabelle über die ganze Seite, nie abgeschnitten: gleich breite Spalten, solange die breiteste hineinpasst;
    sonst Breiten nach Inhalt, der freie Platz gleichmäßig verteilt; sonst kürzt die Namensspalte `elide_col` (falls
    gesetzt, Tooltip mit dem vollen Text); dann beides mit weniger Luft in den Zellen; passt auch das nicht, nach
    Inhalt mit Bildlaufleiste."""
    elide_col = None

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        rich_header(self, force=True)    # gleich hier: ein späterer Tausch (zweizeilige Köpfe in fit) ließ gehaltene Köpfe tot
        round_frame(self)

    def setColumnHidden(self, col, hide):
        self.__dict__.setdefault("_auto_hidden", set()).discard(col)    # der Tab entscheidet: nicht mehr automatisch
        super().setColumnHidden(col, hide)

    def _hide_empty(self):
        """Ergebnisspalten ohne Inhalt in allen Zeilen verbergen (Entscheidung Sichtung: „Hinweise“ ohne Hinweis);
        Eingabespalten (bearbeitbare Zellen) nie, CSV/Excel behalten sie (`screen_table`)."""
        auto = self.__dict__.setdefault("_auto_hidden", set())
        if not self.rowCount():
            empty_cols = set()
        else:
            edit = self.editTriggers() != QAbstractItemView.NoEditTriggers   # dann nur Spalten ohne Eingabezellen (ε „Hinweise“)

            def blank(r, c):
                it = self.item(r, c)
                if edit and (it is None or it.flags() & Qt.ItemIsEditable):
                    return False
                return self.cellWidget(r, c) is None and (it is None or not (it.text() or it.data(Qt.CheckStateRole)
                                                                             is not None or it.data(Qt.DecorationRole)))
            empty_cols = {c for c in range(self.columnCount())
                          if self.horizontalHeaderItem(c) is not None and self.horizontalHeaderItem(c).text()
                          and (not self.isColumnHidden(c) or c in auto)
                          and all(blank(r, c) for r in range(self.rowCount()))}
        for c in auto - empty_cols:
            super().setColumnHidden(c, False)
        for c in empty_cols - auto:
            super().setColumnHidden(c, True)
        self._auto_hidden = empty_cols

    def fit(self):
        rich_header(self)             # Köpfe, die erst nach `tidy` gesetzt werden („t [d]“): Größen trotzdem kursiv
        self._hide_empty()
        hh = self.horizontalHeader()
        if getattr(hh, "wrap", False):                   # jedes Mal erst einzeilig versuchen (Fenster breiter)
            hh.wrap = False
            hh.headerDataChanged(Qt.Horizontal, 0, hh.count() - 1)   # Größen neu messen
        hh.setHighlightSections(False)                   # nie fetter Kopf bei Auswahl (Nutzerwunsch, alle Ergebnistabellen)
        head = lambda i: self.horizontalHeaderItem(i).text() if self.horizontalHeaderItem(i) else ""   # noqa: E731
        shown = [i for i in range(self.columnCount()) if not self.isColumnHidden(i)]
        # Kästchenspalten (ohne Kopf) behalten ihre feste Breite; ohne Kopfzeile (Vergleichstabelle) zählen alle Spalten
        cols = shown if hh.isHidden() else [i for i in shown if head(i)]
        if not cols:
            return hh.setSectionResizeMode(QHeaderView.Interactive)
        width = self.viewport().width() - CHECK_COL_W * (len(shown) - len(cols))

        def place(hh):
            """Breiten setzen; False, wenn auch die engste Stufe nicht passt. -> (ok, Summe)"""
            need = {i: max(hh.sectionSizeHint(i), self.sizeHintForColumn(i)) for i in cols}   # gilt auch unsichtbar
            if max(need.values()) * len(cols) <= width:
                hh.setSectionResizeMode(QHeaderView.Stretch)
                return True, sum(need.values())
            # Passt es mit voller Luft nicht (auch nicht mit gekürztem Namen), dann mit weniger Luft in den Zellen, bevor
            # die Tabelle quer rollt: unter Linux (DejaVu Sans, breiter) rollten die CV-Ergebnisse bei 1200 px sonst quer.
            # Zellen mit Widget (Farbfeld) werden nie enger; je Seite bleiben 7 px (RichDelegate schneidet bei 6).
            def tight(i, head_w, cut=_CellDelegate.PAD - 2):
                d = self.itemDelegateForColumn(i) or self.itemDelegate()
                if not isinstance(d, _CellDelegate) or any(self.cellWidget(r, i) for r in range(self.rowCount())):
                    return max(head_w, self.sizeHintForColumn(i))
                if isinstance(d, RichDelegate):          # schneidet bei 6 px je Seite ab: nie enger als die 6-px-Stufe
                    cut = min(cut, _CellDelegate.PAD)
                return max(head_w, self.sizeHintForColumn(i) - cut)
            # Qt bemisst jeden Kopf in fetter Schrift (der Kopf der Spalte mit gewählter Zelle wird fett), gezeichnet wird
            # er normal: als letzte Stufe Köpfe in normaler Schrift (fett bei Auswahl ist oben für alle abgeschaltet).
            # Unter Linux ist DejaVu Sans Bold ~11 % breiter als normal: „Steigung [µA (V s⁻¹)^-½]“ 174 statt 156 px.
            bold = hh.font()
            bold.setBold(True)
            fb, fr = QFontMetrics(bold), hh.fontMetrics()
            plain = lambda i: max(hh.minimumSectionSize(), hh.sectionSizeHint(i) - fb.horizontalAdvance(head(i))   # noqa: E731
                                  + fr.horizontalAdvance(head(i)))
            if getattr(hh, "wrap", False):               # zweizeilig misst RichHeader selbst (normale Schrift)
                plain = hh.sectionSizeHint                # noqa: E731
            steps = (need, {i: tight(i, hh.sectionSizeHint(i)) for i in cols}, {i: tight(i, plain(i)) for i in cols},
                     {i: tight(i, plain(i), _CellDelegate.PAD) for i in cols},   # 6 px je Seite (Ziel 1200 px)
                     {i: tight(i, plain(i), _CellDelegate.PAD + 4) for i in cols})   # zuletzt 4 px (H-Cell EN, zweizeilige Köpfe)
            # Namensspalte vor Luft in den Zahlenspalten (Entscheidung Sichtung): erst alle Stufen ungekürzt, dann kürzt
            # die Namensspalte (`elide_col`) auf der engsten Stufe
            for nd, cut in [(nd, False) for nd in steps] + [(steps[-1], True)]:
                total = sum(nd.values())
                if not cut and total <= width:
                    hh.setSectionResizeMode(QHeaderView.Fixed)
                    extra, rest = divmod(width - total, len(cols))
                    for k, i in enumerate(cols):
                        hh.resizeSection(i, nd[i] + extra + (k < rest))
                    return True, total
                if cut and self.elide_col in cols and total - nd[self.elide_col] + ELIDE_MIN_W <= width:
                    # Namensspalte (Eigenschaft `elide_col`) gibt nach: gekürzt mit „…“, voller Name im Tooltip der
                    # Zelle, statt die ganze Tabelle quer rollen zu lassen (Zahlen werden nie gekürzt)
                    hh.setSectionResizeMode(QHeaderView.Fixed)
                    for i in cols:
                        hh.resizeSection(i, nd[i] if i != self.elide_col else width - (total - nd[i]))
                    return True, width
            return False, total

        ok, total = place(hh)
        if not ok and not hh.isHidden() and isinstance(hh, RichHeader):   # dann Köpfe zweizeilig, bevor die Tabelle
            hh.wrap = True                                                 # quer rollt (Sichtung: Ziel 1200 px, Kinetik/H-Cell)
            hh.headerDataChanged(Qt.Horizontal, 0, hh.count() - 1)
            ok, total = place(hh)
        if not ok:
            hh.setSectionResizeMode(QHeaderView.ResizeToContents)
        elif getattr(self, "lead_peer", None) is not None and len(cols) > 1:
            self._lead_align(hh, cols, width)
        f_ = getattr(self, "lead_follower", None)            # führende Tabelle: die folgende neu ausrichten
        if f_ is not None and shiboken6.isValid(f_) and not f_.isHidden():
            f_.fit()
        if hh.length() != sum(hh.sectionSize(i) for i in range(hh.count())):   # Qt: verborgene Spalte behielt ihre Breite
            for i in range(hh.count()):                  # als Lücke (DFT HOMA nach zweizeiligem Kopf, Sichtung): neu verbergen
                if hh.isSectionHidden(i):
                    hh.showSection(i)
                    hh.hideSection(i)
        if len(cols) < len(shown):
            check_columns(self)
        if self.property("hug"):                           # Messwerte über einer zweiten Tabelle: nie höher als ihre
            over = sum(hh.sectionSize(i) for i in shown) > self.viewport().width()   # Zeilen (Entscheidung Sichtung)
            rows = sum(self.rowHeight(r) for r in range(self.rowCount()) if not self.isRowHidden(r)) or CHECK_ROW_H
            hug = hh.sizeHint().height() + rows + 2 * self.frameWidth() \
                + (self.horizontalScrollBar().sizeHint().height() if over else 0)
            self.setMinimumHeight(min(self.minimumHeight(), hug))
            self.setMaximumHeight(hug)
        rows_h = getattr(self, "_rows_h", None)            # summary_grid: so hoch wie die Zeilen, dazu die Laufleiste,
        if rows_h is not None:                             # wenn die Spalten nicht passen (sonst verdeckt sie die letzte Zeile)
            rows_h = self._rows_h = hh.sizeHint().height() + self.rowCount() * CHECK_ROW_H + 2   # Kopf ggf. zweizeilig
            over = total > width
            self.setFixedHeight(rows_h + (self.horizontalScrollBar().sizeHint().height() if over else 0))

    def _lead_align(self, hh, cols, width):
        """Zwei Tabellen untereinander (DFT-Energietabelle): diese Tabelle übernimmt die Breite der ersten Spalte der
        führenden (`lead_peer`), die übrigen Spalten teilen sich den Rest – sonst fluchtete „Struktur“ nicht (Sichtung
        1.4.0). Nur wenn die übrigen Spalten ungekürzt passen, sonst bleibt die eigene Verteilung."""
        p = self.lead_peer
        if not shiboken6.isValid(p) or p.isHidden():
            return
        p0 = next((i for i in range(p.columnCount()) if not p.isColumnHidden(i)), None)
        if p0 is None:
            return
        w0 = p.columnWidth(p0)
        need = {i: max(hh.sectionSizeHint(i), self.sizeHintForColumn(i)) for i in cols}
        rest = cols[1:]
        if w0 < need[cols[0]] and self.elide_col != cols[0] or sum(need[i] for i in rest) > width - w0:
            return
        hh.setSectionResizeMode(QHeaderView.Fixed)
        hh.resizeSection(cols[0], w0)
        even = max(need[i] for i in rest) * len(rest) <= width - w0      # gleich breit wie bei Stretch, sonst nach Inhalt
        extra, left = divmod(width - w0 - (0 if even else sum(need[i] for i in rest)), len(rest))
        for k, i in enumerate(rest):
            hh.resizeSection(i, (0 if even else need[i]) + extra + (k < left))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()

    # -- Tabelle als Datei und in der Zwischenablage (Entscheidung 170): eine Quelle für Kopieren und _tables.xlsx
    export_name = None        # Teil des Dateinamens (<Verbindung>_<Tab>_<export_name>.csv), None = nur Kopieren
    sheet = ""                # Blattname in _tables.xlsx
    csv = False               # eigene CSV (sonst steht sie schon mit Rohwerten in einer anderen Datei des Tabs)

    def screen_table(self, raw=False):
        """Kopf und Zeilen in der Reihenfolge der Anzeige, genau die angezeigten Texte (raw: Rohwert der Zelle aus
        Qt.UserRole, sonst der Text). Ohne verborgene Spalten und Spalten ohne Kopf (Kästchen, Farbfelder)."""
        hh = self.horizontalHeader()
        cols = [hh.logicalIndex(v) for v in range(self.columnCount())]
        head = lambda c: self.horizontalHeaderItem(c).text() if self.horizontalHeaderItem(c) else ""   # noqa: E731
        auto = self.__dict__.get("_auto_hidden", set())
        cols = [c for c in cols if (not self.isColumnHidden(c) or c in auto) and head(c)]
        rows = []
        for r in range(self.rowCount()):
            if self.isRowHidden(r):
                continue
            row = []
            for c in cols:
                it = self.item(r, c)
                v = it.data(Qt.UserRole) if (raw and it is not None) else None
                row.append(v if v is not None else (it.text() if it is not None else ""))
            rows.append(row)
        return [head(c) for c in cols], rows

    def file_table(self, raw=False):
        """Wie `screen_table`, für Dateien: Kopf englisch (CSV/Excel sind immer englisch), mit raw auch Hinweistexte."""
        from elucida.app.i18n import to_en
        head, rows = self.screen_table(raw)
        if raw:
            rows = [[to_en(v) if isinstance(v, str) else v for v in r] for r in rows]
        return [to_en(h) for h in head], rows

    def contextMenuEvent(self, ev):
        from PySide6.QtWidgets import QMenu
        from elucida.app.i18n import T
        m = QMenu(self)
        m.addAction(icon("copy"), T("tbl_copy_one"), lambda: copy_tables([self]))
        m.exec(ev.globalPos())

    def keyPressEvent(self, ev):
        from PySide6.QtGui import QKeySequence
        if ev.matches(QKeySequence.Copy):
            return copy_tables([self])
        super().keyPressEvent(ev)


def name_table(t, name, sheet, csv=False):
    """Ergebnistabelle für den Export benennen: Blatt `sheet` in <Tab>_tables.xlsx, mit csv=True zusätzlich
    <Tab>_<name>.csv (Rohwerte aus Qt.UserRole, siehe fill_summary)."""
    t.export_name, t.sheet, t.csv = name, sheet, csv
    return t


def table_html(head, rows):
    """Tabelle für Word: Kopf fett mit Linie, echtes Minus (U+2212) vor Zahlen, Zellen mittig."""
    import html as _h
    import re as _re

    def cell(s):
        return _h.escape(_re.sub(r"(?<![\w.])-(?=[\d.])", "−", str(s)))
    css = "border-collapse:collapse;font-family:Arial;font-size:10pt"
    th = "".join(f"<th style='border-top:1px solid black;border-bottom:1px solid black;padding:2px 8px'>{cell(h)}</th>"
                 for h in head)
    tr = "".join("<tr>" + "".join(f"<td style='padding:2px 8px;text-align:center'>{cell(c)}</td>" for c in r) + "</tr>"
                 for r in rows)
    return f"<table style='{css}'><tr>{th}</tr>{tr}<tr>" + "".join(
        "<td style='border-top:1px solid black'></td>" for _ in head) + "</tr></table>"


def table_tsv(head, rows):
    """Dieselbe Tabelle für Excel: Tabulatoren, ASCII-Minus, Dezimalpunkt (die Anzeige hat ihn schon)."""
    from elucida.core import tables as TBL
    return "\n".join("\t".join(TBL.plain(c) for c in r) for r in [head] + rows) + "\n"


def clip_mime():
    """Leere QMimeData für die Zwischenablage, von Qt (C++) angelegt: eine in Python angelegte bleibt dort als
    Python-Unterklasse liegen, Qt löscht sie erst nach dem Ende von Python und das Programm stürzt beim Beenden ab
    (EXC_BAD_ACCESS in ~QMimeDataWrapper, exit 139)."""
    from PySide6.QtGui import QStandardItem, QStandardItemModel
    model = QStandardItemModel(1, 1)
    model.setItem(0, 0, QStandardItem())
    md = model.mimeData([model.index(0, 0)])
    for f in md.formats():
        md.removeFormat(f)
    return md


def copy_tables(grids):
    """„Kopieren“ einer Ergebnistabelle: HTML (Word) und TSV (Excel) in EINEM Zwischenablage-Eintrag; mehrere
    Tabellen einer Karte untereinander. -> Anzahl kopierter Tabellen."""
    parts = [g.screen_table() for g in grids if not g.isHidden() and g.rowCount()]
    if not parts:
        return 0
    md = clip_mime()
    md.setHtml("<br>".join(table_html(h, r) for h, r in parts))
    md.setText("\n".join(table_tsv(h, r) for h, r in parts))
    QApplication.clipboard().setMimeData(md)
    return len(parts)


def card_grids(card):
    """Ergebnistabellen einer Karte (FitGrid), auch in Stapeln und Unterseiten."""
    return [g for g in card.findChildren(FitGrid)]


def table_copy_button(card):
    """Ein „Kopieren“ je Karte mit Ergebnistabellen (oben rechts auf der Titelzeile, wie alle Karten): kopiert alle
    sichtbaren Tabellen der Karte. Hat die Karte schon Aktionen, kommt der Knopf ans Ende."""
    from elucida.app.i18n import T
    b = copy_button(T("tbl_copy_tip"))
    b.setProperty("tablecopy", True)
    b.clicked.connect(lambda: copy_tables(card_grids(card)))
    for g in card_grids(card):
        g._copy_btn = b
    acts = getattr(card, "_actions", None)
    if acts is not None:
        _head_button(b)
        acts.box.layout().addWidget(b)
        acts.place()
    elif not card.title() and hasattr(card.layout(), "insertWidget"):   # Karte ohne Titel (NBO-Unterreiter): eigene
        card.layout().insertWidget(0, text_head("", b))                  # Kopfzeile, sonst läge der Knopf auf der Tabelle
    else:
        card_actions(card, b)
    return b


def table_head(label, grid):
    """Kopfzeile mit „Kopieren“ direkt über einer Ergebnistabelle, die nur ein Teil ihrer Karte ist (HRMS-, EA-Prüfung
    zwischen Eingaben; wie `text_head` über Textfeldern)."""
    from elucida.app.i18n import T
    b = copy_button(T("tbl_copy_tip"))
    b.setProperty("tablecopy", True)
    b.clicked.connect(lambda: copy_tables([grid]))
    grid._copy_btn = b
    return text_head(label, b)


def summary_grid(headers, rich=()):
    """Zweite Tabelle einer Ergebnisseite (Zusammenfassung je Reihe/Paar/Messung) im Stil aller Tabellen: so hoch wie
    ihre Zeilen, ohne Zeilen unsichtbar. Vorher standen diese Angaben als Textzeilen unter der Tabelle (Nutzerwunsch
    2026-11-13: alles Tabellarische als einheitliche Tabelle). `rich`: Spalten mit Formelzeichen (i_pa, 10^-5)."""
    from PySide6.QtWidgets import QAbstractItemView
    t = FitGrid(0, len(headers))
    t.setHorizontalHeaderLabels(list(headers))
    for c in rich:
        t.setItemDelegateForColumn(c, RichDelegate(t, sci))
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setProperty("rows_fit", True)                          # result_page: wächst nie mit der Karte
    t.hide()
    return t


class num(str):
    """Zelltext mit Rohwert: verhält sich überall wie der angezeigte Text, `fill_summary` legt `raw` für die CSV in
    Qt.UserRole (Entscheidung 170: CSV mit vollen Rohwerten, Bildschirm/Excel/Kopieren mit den angezeigten Zahlen)."""

    def __new__(cls, text, raw):
        o = super().__new__(cls, text)
        o.raw = raw
        return o


def fill_summary(t, rows, hidden=()):
    """Zeilen (Listen von Texten) setzen; `hidden`: Spalten, die diesmal entfallen. Zellen vom Typ `num` tragen ihren
    Rohwert für die CSV (Qt.UserRole); angezeigt und kopiert wird der Text."""
    from PySide6.QtWidgets import QTableWidgetItem
    t.setRowCount(len(rows))
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            raw = getattr(v, "raw", None)
            it = QTableWidgetItem(str(v))
            if raw is not None:
                it.setData(Qt.UserRole, raw)
            t.setItem(i, j, it)
    for c in range(t.columnCount()):
        t.setColumnHidden(c, c in hidden)
    t._rows_h = t.horizontalHeader().sizeHint().height() + len(rows) * CHECK_ROW_H + 2
    t.setFixedHeight(t._rows_h)
    t.setVisible(bool(rows))
    t.fit()


def center_corner(tabs):
    """Knöpfe neben den Reitern auf derselben Mittellinie wie die Reiter."""
    corner = tabs.cornerWidget(Qt.TopRightCorner)
    if corner is None:
        return
    corner.layout().setContentsMargins(0, 0, 0, 0)
    corner.layout().setAlignment(Qt.AlignVCenter)
    tabs.tabBar().ensurePolished()
    corner.setFixedHeight(tabs.tabBar().sizeHint().height())


class RichDelegate(_CellDelegate):
    """Zelle als Rich-Text gezeichnet (`fmt`: Text -> HTML, z. B. Formeln mit tiefgestellten Zahlen, kursive
    Lokanten); bearbeitet wird weiter der reine Text. Kein Umbruch: was nicht passt, wird am Rand abgeschnitten
    (ganzer Text im Tooltip der Zelle)."""

    def __init__(self, parent, fmt):
        super().__init__(parent)
        self.fmt = fmt

    def _doc(self, option, index, color=None):
        from PySide6.QtGui import QTextDocument
        doc = QTextDocument()
        doc.setDefaultFont(option.font)
        doc.setDocumentMargin(0)
        h = self.fmt(str(index.data(Qt.DisplayRole) or ""))
        doc.setHtml(f"<span style='color:{color}'>{h}</span>" if color else h)
        return doc

    def wrapped(self, option, index, room, color=None):
        """Text auf `room` umbrochen (Namen ohne Leerzeichen an beliebiger Stelle), mittig."""
        from PySide6.QtGui import QTextCursor, QTextOption
        doc, how = self._doc(option, index, color), QTextOption(Qt.AlignHCenter)
        text = doc.toPlainText()                             # Zahl und Einheit bleiben zusammen, auch „[arb. u.]“ und „= 372“
        c = QTextCursor(doc)
        for m in re.finditer(r"(?<=[\d=⁻¹.]) (?=[^·\s])|(?<=\S) (?==)", text):
            c.setPosition(m.start())
            c.setPosition(m.end(), QTextCursor.KeepAnchor)
            c.insertText("\u00a0")
        how.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(how)
        doc.setTextWidth(max(20, room))
        return doc

    def sizeHint(self, option, index):
        o = QStyleOptionViewItem(option)
        self.initStyleOption(o, index)
        s = super().sizeHint(option, index)
        return QSize(int(self._doc(o, index).idealWidth()) + 2 * self.PAD, s.height())

    def _paint(self, painter, option, index):
        o = QStyleOptionViewItem(option)
        self.initStyleOption(o, index)
        o.text = ""
        st = option.widget.style() if option.widget is not None else QApplication.style()
        st.drawControl(QStyle.CE_ItemViewItem, o, painter, option.widget)     # Hintergrund, Auswahl
        fg = index.data(Qt.ForegroundRole)
        col = (o.palette.highlightedText().color() if o.state & QStyle.State_Selected
               else fg.color() if fg is not None else o.palette.text().color())
        doc = self._doc(o, index, col.name())
        w, h = doc.idealWidth(), doc.size().height()
        r = option.rect
        if w > r.width() - self.PAD and r.height() > CHECK_ROW_H:                # höhere Zeile (`wrap_rows`): umbrochen
            doc = self.wrapped(o, index, r.width() - self.PAD, col.name())
            painter.save()
            painter.setClipRect(r)
            painter.translate(r.x() + self.PAD / 2, r.y() + max(2, (r.height() - doc.size().height()) / 2))
            doc.drawContents(painter)
            return painter.restore()
        if w > r.width() - self.PAD:          # gekürzte Spalte (`elide_col`): Text mit „…“ statt hart abgeschnitten
            painter.save()
            painter.setPen(col)
            text = str(index.data(Qt.DisplayRole) or "")
            if _sci_changes(text) is not None and r.width() > 60:       # Formelzeichen bleiben gesetzt, „…“ dahinter
                room = r.adjusted(self.PAD // 2, 0, -self.PAD // 2, 0)
                painter.drawText(room, Qt.AlignRight | Qt.AlignVCenter, "…")
                painter.setClipRect(room.adjusted(0, 0, -o.fontMetrics.horizontalAdvance("…") - 1, 0))
                painter.translate(room.x(), r.y() + (r.height() - h) / 2)
                doc.drawContents(painter)
                return painter.restore()
            painter.drawText(r.adjusted(self.PAD // 2, 0, -self.PAD // 2, 0), Qt.AlignLeft | Qt.AlignVCenter,
                             o.fontMetrics.elidedText(str(index.data(Qt.DisplayRole) or ""), Qt.ElideRight,
                                                      r.width() - self.PAD))
            return painter.restore()
        painter.save()
        painter.setClipRect(r.adjusted(self.PAD // 2, 0, -self.PAD // 2, 0))
        painter.translate(r.x() + max(self.PAD // 2, (r.width() - w) / 2), r.y() + (r.height() - h) / 2)
        doc.drawContents(painter)
        painter.restore()


def check_table(headers):
    """Auswahl mit Häkchen, überall gleich: Häkchen vorn, Zellen mittig, Datenspalten gleich breit, nichts markierbar."""
    from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableWidget
    t = QTableWidget(0, len(headers) + 1)
    t.setHorizontalHeaderLabels([""] + list(headers))
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(CHECK_ROW_H)
    t.setShowGrid(False)
    t.setSelectionMode(QAbstractItemView.NoSelection)
    t.setFocusPolicy(Qt.NoFocus)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
    t.setColumnWidth(0, CHECK_COL_W)
    t.setItemDelegate(_CellDelegate(t))
    t.setProperty("selgap", True)                    # erlaubt eine Tabelle Auswahl (Labels): Zellen mit Lücke markiert
    return round_frame(t)


def check_row(table, data, texts, checked=True):
    """Zeile anhängen: Häkchen (Qt.UserRole = data) in Spalte 0, danach die Texte. Spalte 0 ist auswählbar: in Tabellen
    mit Auswahl wird die ganze Zeile markiert, auch die Häkchen-Spalte (ohne Auswahl ändert das nichts)."""
    from PySide6.QtWidgets import QTableWidgetItem
    r = table.rowCount()
    table.insertRow(r)
    it = QTableWidgetItem()
    it.setData(Qt.UserRole, data)
    it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
    it.setCheckState(Qt.Checked if checked else Qt.Unchecked)
    table.setItem(r, 0, it)
    for c, text in enumerate(texts, 1):
        x = QTableWidgetItem(text)
        x.setFlags(Qt.ItemIsEnabled)
        table.setItem(r, c, x)
    return it


def fit_check_table(table, rows=6):
    """Höhe passend zum Inhalt, ab `rows` Zeilen scrollen; leer mit Platzhalter (`empty_note`) eine Zeile hoch, sonst
    stünde nur der Kopf da (Sichtung 2026-11-21)."""
    n = min(table.rowCount(), table.property("maxrows") or rows) or (1 if table.__dict__.get("_empty_note") is not None else 0)
    table.setFixedHeight(table.horizontalHeader().sizeHint().height() + n * CHECK_ROW_H + 2)


class HintLabel(QLabel):
    """Hinweiszeile, die ohne Text samt Zeilenabstand verschwindet (keine Leerzeile im Formular)."""

    def setText(self, text):
        _set_sci(self, text)                                 # Formelzeichen wie im Satz (λ, ε, R², E₁/₂ …)
        self.sync()

    def text(self):                                          # wer den Text liest (Kacheln, Tests), bekommt ihn ohne HTML
        return getattr(self, "_plain", QLabel.text(self))

    def sync_align(self):
        """Hinweise mittig, auch mehrzeilige (Nutzerwunsch)."""
        self.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)

    def _has_text(self):
        return bool(self.text())

    def sync(self):
        p = self.parentWidget()
        if p is None:
            return
        vis = self._has_text()
        if self.property("centered"):
            self.sync_align()
        form = next((fl for fl in p.findChildren(QFormLayout) if fl.indexOf(self) >= 0), None)
        if form is not None:
            form.setRowVisible(self, vis)
        else:
            self.setVisible(vis)


def sci_html(h):
    """Wie sci(), aber für HTML: Formelzeichen nur in den Textstücken zwischen den Tags setzen."""
    import re as _re
    return "".join(p if p.startswith("<") else sci(p, escape=False) for p in _re.split(r"(<[^>]+>)", str(h)))


def si_display(text, methods=False):
    """SI-Text für die Anzeige (Nutzerwunsch 2026-11-11): Blocksatz, Formelzeichen wie im Satz (Größen kursiv, Exponenten
    hochgestellt). HTML bleibt HTML; kopiert und exportiert wird weiter der gesetzte Text. methods: Methodentext mit
    Größen-Markierung (`k`) – gesetzt mit denselben Regeln wie Word (si.lines.methods_html), nur Minus statt Bindestrich."""
    import re as _re
    t = str(text or "")
    if not t:
        return ""
    if methods:
        from elucida.si import lines as SI
        h = SI.methods_html(t).replace("<sup>-", "<sup>−").replace("\n", "<br>")
    elif "<" in t or "&" in t:
        h = sci_html(t)
    else:
        h = sci(t).replace("\n", "<br>")
        h = _re.sub(r"\bE1/2", "<i>E</i><sub>1/2</sub>", h).replace("Fc0/+", "Fc<sup>0/+</sup>")   # Schreibweise der Methodentexte
    h = _re.sub(r"\b(cm|M|s|mL|L|mol|g|K|min|mm)-(\d)\b", r"\1<sup>−\2</sup>", h)
    # hoch-/tiefgestellte Stücke nie umbrechen („Fc⁰/⁺“ trennte Qt nach dem Schrägstrich): Wortverbinder dahinter
    h = _re.sub(r"<(su[bp])>([^<]*)</\1>", lambda m: f"<{m.group(1)}>" + m.group(2).replace("/", "/\u2060") + f"</{m.group(1)}>", h)
    return f"<div align='justify'>{h}</div>"


class SiText(HintLabel):
    """SI-Text zum Lesen und Kopieren (Bildunterschrift, Methodentext, SI-Zeile): in der Anzeige Blocksatz und
    Formelzeichen wie im Satz; text() gibt den gesetzten Text zurück."""

    def __init__(self, text="", empty="", methods=False):
        super().__init__()
        self.empty = empty                                   # grauer Platzhalter, solange es keinen Text gibt
        self.methods = methods                               # Methodentext: Markierung `k` setzen, text() ohne sie
        self.setWordWrap(True)
        self.setTextFormat(Qt.RichText)
        self.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.setProperty("plaintext", True)                  # tidy: nicht mittig setzen
        self.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.setText(text)                                   # auch ohne Text: der Platzhalter steht von Anfang an da

    def _has_text(self):
        return bool(getattr(self, "_plain", "") or self.empty)

    def setText(self, text):
        import html as _html
        from elucida.core.tables import unmark
        self._plain = unmark(text) if getattr(self, "methods", False) else text or ""
        hold = bool(self.empty) and not self._plain             # Platzhalter: grau, etwas größer, mittig in der Karte
        QLabel.setText(self, f"<span style='color:gray; font-size:14px'>{_html.escape(self.empty)}</span>" if hold
                       else si_display(text, getattr(self, "methods", False)))
        if hold != getattr(self, "_hold", None):
            self._hold = hold
            self.setAlignment(Qt.AlignCenter if hold else Qt.AlignLeft | Qt.AlignTop)
        self._fit_height()
        self.sync()

    def _fit_height(self):
        """QFormLayout gab der Zeile mit dem Text weniger Höhe als heightForWidth (CV Messbedingungen DE: letzte Zeile
        fehlte ohne Rollleiste, Sichtung 1.4.0): Mindesthöhe über minimumSizeHint, neu bei geänderter Umbruchhöhe."""
        h = self.heightForWidth(self.width()) if self.width() > 0 and self._plain and not self._hold else 0
        if h != getattr(self, "_hfw", 0):
            self._hfw = h
            self.updateGeometry()

    def minimumSizeHint(self):                               # ein gesetztes Mindestmaß (NMR 56 px) bleibt vorrangig
        s = super().minimumSizeHint()
        s.setHeight(max(s.height(), getattr(self, "_hfw", 0)))
        return s

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._fit_height()


_SUB_DIGITS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
_PLAIN_DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


class ChemEdit(QLineEdit):
    """Eingabefeld für Formeln, Lösungsmittel und Texte der Bildunterschrift: die Ziffern einer Formel stehen schon beim
    Tippen tiefgestellt (CH₂Cl₂, n-Bu₄NPF₆; Nutzerwunsch 2026-11-11). Nur Anzeige: text() gibt die Schreibweise mit
    normalen Ziffern zurück, gespeichert wird wie bisher."""

    def __init__(self, text=""):
        super().__init__()
        self.textEdited.connect(self._typed)
        if text:
            self.setText(text)

    @staticmethod
    def _shown(text):
        from elucida.si import lines as SI
        plain = str(text or "").translate(_PLAIN_DIGITS)
        shown = SI.chem_plain(plain)
        return shown if shown.translate(_PLAIN_DIGITS) == plain else plain       # nur Ziffern dürfen sich ändern

    def _typed(self, _text):
        t = QLineEdit.text(self)
        new = self._shown(t)
        if new != t:
            pos = self.cursorPosition()
            QLineEdit.setText(self, new)
            self.setCursorPosition(pos)
            self.setModified(True)                           # setText setzt „geändert“ zurück: es wurde aber getippt

    def setText(self, text):
        QLineEdit.setText(self, self._shown(text))

    def setPlaceholderText(self, text):
        import re as _re                                     # auch das Beispiel im leeren Feld: CH₂Cl₂, mg mL⁻¹
        QLineEdit.setPlaceholderText(self, _re.sub(r"(?<=[A-Za-z])-1\b", "⁻¹", self._shown(text)))

    def text(self):
        return QLineEdit.text(self).translate(_PLAIN_DIGITS)


class _CardActions(QObject):
    """Hält die Knöpfe einer Karte oben rechts auf der Titelzeile (siehe card_actions)."""

    def __init__(self, card, box):
        super().__init__(box)
        self.card, self.box, self.title = card, box, None
        self.title_text = card.title() if hasattr(card, "title") else ""       # Titel beim Anlegen (siehe place)
        card.installEventFilter(self)
        self.place()

    def place(self):
        from PySide6.QtWidgets import QGroupBox
        self.box.adjustSize()
        self.box.move(self.card.width() - CARD_PAD - self.box.width(), 6)      # Mitte der Titelzeile (12 + halbe Zeile)
        self.box.raise_()
        if self.card.objectName() == "card":                     # `card()`: Titel steht im Layout
            for t in self.card.findChildren(RuleTitle, "cardTitle", Qt.FindDirectChildrenOnly)[:1]:
                t.fit(taken=self.box.width() + RuleTitle.AIR)
        lay = self.card.layout()
        if isinstance(self.card, QGroupBox) and lay is not None:
            center_lead(self.card)
            # Ergebnisseiten nehmen ihrer Karte den Titel (der Reiter nennt ihn schon). Mit Knöpfen bekommt sie die
            # Titelzeile zurück – sonst stünden die Knöpfe im Inhalt –, und der Inhalt beginnt wie in allen Karten darunter.
            bare = not self.card.title() and bool(self.title_text)
            if bare and self.title is None:
                self.title = RuleTitle(self.title_text, self.card)
                self.top0 = lay.contentsMargins().top()
            if self.title is not None:
                self.title.setVisible(bare)
                self.title.setGeometry(CARD_PAD, 9, self.card.width() - 2 * CARD_PAD, 22)
                self.title.fit(taken=self.box.width() + RuleTitle.AIR)
                m = lay.contentsMargins()
                want = self.top0 + (22 if bare else 0)           # Inhalt 39 unter der Kartenkante wie mit Titel
                if m.top() != want:
                    lay.setContentsMargins(m.left(), want, m.right(), m.bottom())

    def eventFilter(self, w, ev):
        if ev.type() in (QEvent.Resize, QEvent.Show, QEvent.LayoutRequest):
            try:
                self.place()
            except RuntimeError:                             # Karte wird gerade gelöscht
                pass
        return False


def card_actions(card, *buttons):
    """Aktionen einer Karte („Kopieren“) kompakt oben rechts auf der Titelzeile, in jeder Karte an derselben Stelle
    (Nutzerwunsch 2026-11-11: die Knöpfe standen je Tab woanders). Der Inhalt nutzt die ganze Kartenbreite; der Knopf
    für das Kopieren steht als letzter ganz rechts. Für QGroupBox und `card()`."""
    box = QWidget(card)
    h = QHBoxLayout(box)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(6)
    for b in buttons:
        _head_button(b)
        h.addWidget(b)
    box.show()
    card._actions = _CardActions(card, box)
    return box


HEAD_BTN_H = 28           # Knöpfe auf Titel- und Kopfzeilen: genug Höhe für Unterlängen („Kopieren“, „Word speichern …“)


class HeadSwitch(QCheckBox):
    """Ein/Aus auf der Titelzeile einer Ergebnisseite („In die SI“): Rahmen und Höhe wie „Kopieren“ daneben, darin Text und
    Schiebeschalter. Ein loses Kästchen über der Tabelle war kaum zu sehen und gehörte zu nichts (Nutzerwunsch 2027-01-01).
    Bleibt eine QCheckBox: Zustand, Signale und Tastatur wie bisher."""
    SW, SH, PAD, AIR = 30, 18, 12, 8

    def __init__(self, text, tip="", parent=None, row=False):
        """row: steht in einem Formular (SI-Text), dort sammelt `tidy` die Schalter in der Zeile „Optionen“."""
        super().__init__(text, parent)
        if not row:
            self.setProperty("nochip", True)
        self.setToolTip(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.focus_radius = 8
        # Höhe im Stylesheet selbst (siehe _head_button); das Kästchen zeichnet der Schalter selbst
        self.setStyleSheet(f"QCheckBox {{ min-height: {HEAD_BTN_H}px; max-height: {HEAD_BTN_H}px; padding: 0px; }} "
                           "QCheckBox::indicator { width: 0px; }")

    def _font(self):
        f = QFont(self.font())
        f.setWeight(QFont.Medium)
        return f

    def sizeHint(self):
        w = QFontMetrics(self._font()).horizontalAdvance(self.text())
        return QSize(w + self.SW + self.AIR + 2 * self.PAD, HEAD_BTN_H)

    minimumSizeHint = sizeHint

    def hitButton(self, pos):                                # die ganze Fläche schaltet, nicht nur das Kästchen
        return self.rect().contains(pos)

    def paintEvent(self, _ev):
        c, on, p = colors(), self.isChecked(), QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        hot = self.underMouse() and self.isEnabled()
        p.setPen(QPen(QColor(c["check_border" if hot else "border_strong" if self.isEnabled() else "border"]), 1))
        p.setBrush(QColor(c["hover" if hot else "button"]) if self.isEnabled() else Qt.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 8, 8)
        p.setFont(self._font())
        p.setPen(QColor(c["text" if self.isEnabled() else "disabled"]))
        p.drawText(self.rect().adjusted(self.PAD, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        p.setOpacity(1.0 if self.isEnabled() else 0.45)
        x, y = self.width() - self.PAD - self.SW, (self.height() - self.SH) / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(c["accent" if on else "control"]))
        p.drawRoundedRect(QRectF(x, y, self.SW, self.SH), self.SH / 2, self.SH / 2)
        p.setBrush(QColor(c["on_accent"]))
        d = self.SH - 4
        p.drawEllipse(QRectF(x + (self.SW - d - 2 if on else 2), y + 2, d, d))
        p.end()


def _head_button(b):
    if isinstance(b, HeadSwitch):                            # zeichnet sich selbst
        b.setFixedHeight(HEAD_BTN_H)
        return
    b.setProperty("cellcss", "head")                         # tidy: nicht auf die Feldhöhe setzen
    # Höhe im Stylesheet selbst: dessen min-/max-height überstimmt setFixedHeight (die Knöpfe waren sonst nur 18 hoch)
    b.setStyleSheet(f"min-height: {HEAD_BTN_H - 2}px; max-height: {HEAD_BTN_H - 2}px; padding: 0px 12px; "
                    "border-radius: 8px;")
    b.setCursor(Qt.PointingHandCursor)


def text_head(label, *buttons):
    """Kopfzeile direkt über einem Textfeld: links, was darin steht („IR-Zeile“), rechts die Aktionen dazu („Kopieren“).
    Für Karten, in denen das Textfeld nur ein Teil ist (Nutzerwunsch 2026-11-11: „Kopieren“ auf der Titelzeile der ganzen
    Karte war dort irreführend)."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 4, 0, 0)
    h.setSpacing(6)
    lb = RuleTitle(label)
    h.addWidget(lb, 1)
    for b in buttons:
        _head_button(b)
        h.addWidget(b)
    lb.fit(extra=sum(b.sizeHint().width() + h.spacing() for b in buttons))
    return w


def copy_button(tip=""):
    """Der eine Knopf „Kopieren“ für alle Karten: Symbol + kurzes Wort, Langform im Tooltip."""
    from elucida.app.i18n import T
    b = QPushButton(icon("copy"), T("si_copy"))
    b.setToolTip(tip)
    return b


def card(title):
    """Gruppe als Karte, Titel und Ränder wie QGroupBox in den übrigen Tabs. Gibt (Karte, Inhalts-Widget) zurück."""
    frame = QFrame(objectName="card")
    v = QVBoxLayout(frame)
    v.setContentsMargins(CARD_PAD - 1, 12, CARD_PAD - 1, 12)   # Inhalt bündig mit QGroupBox (Rahmen 1 + Innenrand 16)
    v.setSpacing(10)                                         # Titel – Inhalt wie in QGroupBox
    head = QHBoxLayout()
    head.addWidget(RuleTitle(title), 1)
    v.addLayout(head)
    body = QWidget()
    v.addWidget(body)
    return frame, body


FIELD_W = 120                     # einheitliche Breite der Zahlenfelder (Raster der linken Spalte)
CONTROL_H = 32                     # Höhe aller Felder und Knöpfe in den Spalten
FIELD_RADIUS = 7                   # Eckenradius der Felder und Tabellen (Nutzerwunsch: Tabellen rund wie die Felder)
TOOLBAR_H = 52                     # Werkzeugleiste (Entwurf: 9 + 34 + 9), unter macOS = Titelleiste
BAR_H = 34                         # Knöpfe in Leisten (Werkzeugleiste, Fußleiste, Seitenkopf), Maß des Entwurfs
LABEL_W = 128                      # Beschriftungsspalte in allen Tabs gleich: Texte und Felder stehen überall gleich
FORM_GAP = 8                       # Abstand Beschriftung – Feld
COL_PAD = 14                       # Rand der Spalte um die Karten (rechts liegt darin die Bildlaufleiste)
CARD_PAD = 17                      # Kartenrand bis zum Inhalt: Rahmen 1 + Innenrand 16
GAP_W = 24                         # Lücke zwischen Feld A und B (Platz für „–“/„×“)
WIDE_W = 2 * FIELD_W + GAP_W       # Wertespalte: Listen, Textfelder, „[a] – [b]“ enden an einer Kante (Nutzerwunsch)
COLUMN_W = 538                    # linke Spalte in allen Tabs gleich breit, samt Bildlaufleiste (breiter nur, wenn Inhalt sonst abgeschnitten)
CARD_MARGINS = (12, 8, 12, 12)     # Layout-Rand in der Karte (dazu Rahmen 1 + Padding 4 seitlich, oben CARD_TITLE_H aus dem Stylesheet)
CARD_TITLE_H = 30                  # Titelzone: 12 oben + Titelzeile; Inhalt beginnt 39 unter der Kartenkante wie im Entwurf
ROW_GAP = 6                        # senkrechter Abstand zwischen Zeilen einer Karte (Entwurf: Zeilenraster 38 bei 32 hohen Feldern)
EXPORT_CARD_W, EXPORT_CARD_H, EXPORT_THUMB_H = 190, 168, 122   # Karten der Galerie im Tab „Export“ (Entwurf v3)
# Kachelraster der Export-Tabs (Entscheidungen 96–97): Mindestbreite, Höhen, Abstände
TILE_W, TILE_THUMB_H, TILE_CAP_H, TILE_H, TILE_GAP_X, TILE_GAP_Y = 118, 74, 17, 112, 10, 4
RESULT_TAB_MT, RESULT_TAB_MB = 3, 13   # Außenabstand oben/unten der Reiter in resultTabs (Zahl im Segment mittig)
TILE_SEL, TILE_SLOT_H = 3, 5        # Auswahlrahmen 3 px außen um die Vorschau; Farbstreifen der Projektkacheln (100)
# Farbe je Datenart (Marken der Kacheln, Entscheidung 99): Farbverlauf in der Reihenfolge der Tabs, damit das Raster von
# oben links nach unten rechts fließt; hell und dunkel gleich. Vorschaufläche: 14 % davon über der Kartenfarbe.
METHOD_COLORS = {"syn": "#BD6062", "nmr": "#BB6546", "irms": "#B36D2A", "hrms": "#A57710", "hplc": "#9B7C11", "eps": "#918112",
                 "overlay": "#778A2D", "uvkin": "#57914A", "fluo": "#2B9667", "cv": "#009783", "sec": "#00959C",
                 "hcell": "#0090B1", "epr": "#2B88C0", "xray": "#5480C7", "dft": "#7377C6", "other": "#8C6EBD"}
def method_color(key):
    return METHOD_COLORS.get(key, METHOD_COLORS["other"])


INNER_W = COLUMN_W - 2 * COL_PAD - 2 * CARD_PAD     # Karteninhalt: Beschriftung + Abstand + Wertespalte
VALUE_W = INNER_W - LABEL_W - FORM_GAP              # Wertespalte bei fester Beschriftungsspalte
CHECKS_IN_FIELD_COLUMN = True     # Häkchen-Zeilen in der Wertespalte (eine Kante für alle Bedienelemente)


def _release_item(it):
    if it is not None and it.layout() is None:
        shiboken6.invalidate(it)


def drop_taken(it):
    """Ein mit takeAt/takeRow entnommenes Layout-Element löschen, **bevor** sein Widget wieder eingefügt wird; gibt das
    Widget (oder Unter-Layout, sonst None) zurück. PySide gibt entnommene Elemente nicht frei: das alte bleibt am Widget
    eingetragen, das neue erfährt Größenänderungen nicht mehr und meldet veraltete Höhen (heightForWidth-Cache) – Karten
    wurden zusammengedrückt, Hinweise lagen über Tabellen."""
    if it is None:
        return None
    w = it.widget()
    if w is None:
        return it.layout()
    shiboken6.delete(it)
    return w


def take_row(fl, r):
    """fl.takeRow(r) als (Beschriftung, Feld), beides Widget/Layout/None, alte Elemente gelöscht (siehe drop_taken)."""
    res = fl.takeRow(r)
    return drop_taken(res.labelItem), drop_taken(res.fieldItem)


class _Item:
    """What callers read from a layout item (widget, sub-layout, spacer or not), without holding the item."""

    def __init__(self, it):
        self._widget, self._layout, self._spacer = it.widget(), it.layout(), it.spacerItem() is not None
        _release_item(it)

    def widget(self):
        return self._widget

    def layout(self):
        return self._layout

    def spacerItem(self):
        return self if self._spacer else None


def item_at(layout, *pos):
    """layout.itemAt(...), always instead of it. The layout keeps PySide's wrapper of the item alive, and Qt deletes the
    item without telling PySide (e.g. when its widget goes). The dead entry stays in PySide's address table, and a Python
    Qt object created later at that address segfaults (SignalManager::retrieveMetaObject). Selftest: 'layout items'."""
    it = layout.itemAt(*pos)
    return None if it is None else _Item(it)


def _cell(x, w):
    """Feld fest auf eine Rasterbreite setzen (Zahlenfelder setzt _WheelGuard nach dem Stylesheet erneut)."""
    x.setProperty("fieldw", w)
    x.setFixedWidth(w)


def _pairs(lay, ws, width, gap):
    """„C [■] H [■] …“ / „Absorption [■] Emission [■]“: Paare aus Beschriftung + Farbfeld gleichmäßig über width."""
    from PySide6.QtWidgets import QLineEdit
    swatch = lambda x: isinstance(x, QPushButton) and not x.text()
    val = lambda x: swatch(x) or isinstance(x, (QAbstractSpinBox, QComboBox, QLineEdit))
    if len(ws) < 4 or len(ws) % 2 or not all(isinstance(ws[i], QLabel) and val(ws[i + 1])
                                              for i in range(0, len(ws), 2)):
        return False
    n = len(ws) // 2
    cell = (width - gap * (n - 1)) // n
    lay.setSpacing(8)
    _strip_stretch(lay)
    for i in range(0, len(ws), 2):
        lb, x = ws[i], ws[i + 1]
        lb.setMinimumWidth(0)
        if swatch(x):                                     # „Absorption [■]“: Farbfeld rechts, Text füllt
            x.setFixedWidth(34)
            lb.setFixedWidth(max(16, cell - 34 - 8))
        else:                                             # „c [1 mM]“: kurze Beschriftung, Feld füllt
            lb.setFixedWidth(lb.sizeHint().width())
            _cell(x, max(40, cell - lb.sizeHint().width() - 8))
        if i:
            lay.insertSpacing(lay.indexOf(lb), gap - 8)
    return True


def _strip_stretch(lay):
    for i in reversed(range(lay.count())):
        if item_at(lay, i).spacerItem() is not None:
            lay.takeAt(i)


def _check_edge(root):
    """Kästchen in der Wertespalte minimal eingerückt: optisch bündig mit der Feldkante."""
    from PySide6.QtWidgets import QCheckBox
    for fl in root.findChildren(QFormLayout):
        for r in range(fl.rowCount()):
            for role in (QFormLayout.FieldRole, QFormLayout.SpanningRole):
                it = item_at(fl, r, role)
                if it is None:
                    continue
                lay = it.layout()
                ws = [it.widget()] if it.widget() is not None else \
                    [item_at(lay, i).widget() for i in range(lay.count())] if lay is not None else []
                inset = lay is not None and lay.contentsMargins().left() > 0
                for x in ws:
                    if isinstance(x, QCheckBox) and "indicator" not in x.styleSheet() and (
                            role == QFormLayout.FieldRole or inset or "margin-left" in x.styleSheet()):
                        x.setStyleSheet(x.styleSheet() + " QCheckBox::indicator { margin-left: 3px; }")


def _first_text(root):
    """Text am Kartenanfang (Hinweis, Erklärung): seine erste Zeile steht dort, wo der Text eines Felds stünde. Felder
    sind CONTROL_H hoch, eine Textzeile nur etwa halb so hoch – ohne Ausgleich klebte sie an der Überschrift und der
    Abstand zur nächsten Zeile war kleiner als zwischen Feldern (Nutzerwunsch 2026-11-11, senkrechtes Raster)."""
    from PySide6.QtWidgets import QGroupBox
    for g in root.findChildren(QGroupBox):
        w = g
        for _ in range(3):                                   # Karte -> ggf. Klappkörper/Halter -> erstes Widget
            lay = w.layout()
            if lay is None or not lay.count():
                w = None
                break
            it = item_at(lay, 0)
            w = it.widget() if it is not None else None
            if w is None or isinstance(w, QLabel) or type(w) is not QWidget:
                break
        if isinstance(w, QLabel) and w.wordWrap() and not w.property("formlabel") and not w.property("firsttext"):
            fl = w.parentWidget().layout()
            if isinstance(fl, QFormLayout) and fl.getWidgetPosition(w)[1] == QFormLayout.LabelRole:
                continue                                     # Beschriftung einer Feldzeile
            w.setProperty("firsttext", True)
            m = w.contentsMargins()
            w.setContentsMargins(m.left(), m.top() + 7, m.right(), m.bottom() + 3)


def _choose_rows(root):
    """Dateizeilen: „Wählen …“ in einer Spalte; ohne Papierkorb reicht der Knopf bis zu dessen rechter Kante. Der Name
    davor (Text oder Feld) füllt den Rest der Wertespalte: ein fest breites Feld vor dem verbreiterten Knopf zog sonst die
    ganze Spalte breiter (EPR „Rechnung (DFT)“, Windows-Bericht 2026-11-20)."""
    from PySide6.QtWidgets import QLineEdit
    from elucida.app.i18n import T
    rows = []
    for lay in root.findChildren(QHBoxLayout):
        ws = [item_at(lay, i).widget() for i in range(lay.count()) if item_at(lay, i).widget() is not None]
        for i, b in enumerate(ws):
            if isinstance(b, QPushButton) and (b.text() == T("choose") or b.property("chooselike")):
                t = ws[i + 1] if i + 1 < len(ws) and isinstance(ws[i + 1], QPushButton) and not ws[i + 1].text() else None
                rows.append((lay, b, t, ws[i - 1] if i and isinstance(ws[i - 1], (QLabel, QLineEdit)) else None))
    if not rows:
        return
    bw = max(84, *(b.sizeHint().width() for _, b, _t, _l in rows))
    tw = max([t.width() if t.maximumWidth() < 10000 else t.sizeHint().width() for _, _b, t, _l in rows if t is not None], default=34)
    for lay, b, t, name in rows:
        lay.setSpacing(8)
        if t is not None:
            t.setFixedWidth(tw)
        b.setFixedWidth(bw if t is not None else bw + 8 + tw)
        if name is not None and isinstance(lay.parent(), QFormLayout):      # jede Zeile genau so breit wie die Wertespalte
            name.setFixedWidth(VALUE_W - 8 - bw - 8 - tw)


def _field_edge(root):
    """Zwei-Spalten-Raster der Wertespalte (Nutzerwunsch Symmetrie): Feld A = FIELD_W, Lücke GAP_W, Feld B = FIELD_W,
    zusammen WIDE_W. Einzelwert über die ganze Wertespalte; „[a] – [b]“, „[a] × [b]“, Auswahl + Wert und Wert + Häkchen in A und B; Listen,
    Textfelder und Dateizeilen genau bis zur Kante. Zwei Werte mit langer Zwischenbeschriftung („[a] Ränder [b]“)
    und „☑ gesamt [a] – [b]“ bekommen eine zweite Zeile. Feste Breiten statt Formularrand (der zöge die Spalte mit)."""
    from PySide6.QtWidgets import QAbstractItemView, QAbstractScrollArea, QCheckBox, QLineEdit
    from elucida.app.i18n import T, long_form
    G = GAP_W
    value = (QAbstractSpinBox, QComboBox, QLineEdit)
    for fl in [fl for fl in root.findChildren(QFormLayout) if fl.parentWidget() is not None]:
        fl.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        for r in range(1, fl.rowCount()):                     # Hinweis zu Feldern: mittig unter die Wertespalte, nicht
            it = item_at(fl, r, QFormLayout.SpanningRole)     # unter die ganze Karte (Nutzerwunsch)
            w = it.widget() if it is not None else None
            if (isinstance(w, QLabel) and (isinstance(w, HintLabel) or HINT_CSS in (w.styleSheet() or ""))
                    and item_at(fl, r - 1, QFormLayout.FieldRole) is not None
                    and item_at(fl, r - 1, QFormLayout.SpanningRole) is None):
                take_row(fl, r)
                fl.insertRow(r, "", w)
        # Wertespalte bis zum Kartenrand (Nutzerwunsch: Breite gleichmäßig nutzen): Spalte − Ränder − Beschriftungen
        labs = [item_at(fl, r, QFormLayout.LabelRole).widget() for r in range(fl.rowCount())
                if item_at(fl, r, QFormLayout.LabelRole) is not None and item_at(fl, r, QFormLayout.LabelRole).widget()]
        for x in labs:                                        # überall dieselbe Beschriftungsspalte (Nutzerwunsch Symmetrie)
            if isinstance(x, QLabel):
                x.ensurePolished()                            # Schrift des Stylesheets, sonst misst Qt zu schmal
                x.setWordWrap(x.fontMetrics().horizontalAdvance(x.text()) > LABEL_W)
                x.setFixedWidth(LABEL_W)
                if not x.toolTip() and long_form(x.text()):   # gekürzte Beschriftung: Langform im Tooltip
                    x.setToolTip(long_form(x.text()))
        lab = LABEL_W
        span_all = INNER_W                                    # ganze Kartenbreite innen
        W = max(WIDE_W, span_all - lab - fl.horizontalSpacing())
        U = (W - G) // 2
        W = 2 * U + G
        for sp in [item_at(fl, r, QFormLayout.FieldRole).widget() for r in range(fl.rowCount())
                   if item_at(fl, r, QFormLayout.FieldRole) is not None]:
            if isinstance(sp, QAbstractSpinBox):               # Einzelwert bis zur Kante wie die Auswahlfelder (Nutzerwunsch)
                _cell(sp, W)
        span = max(span_all, W)                               # ganze Breite (Beschriftung + Wertespalte)
        for r in reversed(range(fl.rowCount())):            # Häkchenreihen (≥ 3) zu zweit in Feld A und B
            it = item_at(fl, r, QFormLayout.SpanningRole)
            if it is not None and isinstance(it.widget(), QAbstractScrollArea):
                _cell(it.widget(), span)                      # Listen/Textfelder über die ganze Breite
                continue
            lay = it.layout() if it is not None else None
            if not isinstance(lay, QHBoxLayout):
                continue
            cbs = [item_at(lay, i).widget() for i in range(lay.count()) if item_at(lay, i).widget() is not None]
            if not lay.property("grid") and _pairs(lay, cbs, span, G):
                lay.setProperty("grid", True)
                continue
            if 2 <= len(cbs) <= 4 and all(isinstance(x, QPushButton) and x.text() for x in cbs) and \
                    not any(x.property("accent") for x in cbs):   # Knopfreihe: gleich breit über die ganze Breite
                _strip_stretch(lay)
                lay.setSpacing(8)
                # Listenknöpfe (mit „Entfernen“) über die ganze Karte wie in Karten ohne Formular (Sichtung), andere
                # in der Wertespalte wie die Häkchen darüber
                wide = span if any(x.text() == T("remove") for x in cbs) else W
                lay.setContentsMargins(max(0, span - wide), 0, 0, 0)
                for x in cbs:
                    x.setFixedWidth((wide - 8 * (len(cbs) - 1)) // len(cbs))
                    x.setStyleSheet("padding-left: 2px; padding-right: 2px;")   # langer Text wird nicht abgeschnitten
                continue
            if len(cbs) == 3 and isinstance(cbs[0], QCheckBox) and isinstance(cbs[1], QLabel) and \
                    isinstance(cbs[2], QAbstractSpinBox):             # „☐ Gestapelt  Abstand [1,20]“: Wert eigene Zeile
                lay.removeWidget(cbs[1])
                lay.removeWidget(cbs[2])
                cbs[1].setProperty("formlabel", True)
                cbs[1].setMinimumHeight(cbs[2].sizeHint().height())
                if labs and labs[0].maximumWidth() < 10000:
                    cbs[1].setFixedWidth(labs[0].maximumWidth())
                _cell(cbs[2], U)
                fl.insertRow(r + 1, cbs[1], cbs[2])
                continue
            if len(cbs) < 3 or not all(isinstance(x, QCheckBox) for x in cbs):
                continue
            for x in cbs:
                lay.removeWidget(x)
            fl.removeRow(r)                                   # leeres Layout weg (Widgets sind schon herausgenommen)
            for k in reversed(range(0, len(cbs), 2)):
                h = QHBoxLayout()
                h.setSpacing(0)
                h.setProperty("grid", True)
                cbs[k].setFixedWidth(U + G)
                h.addWidget(cbs[k])
                if k + 1 < len(cbs):
                    h.addWidget(cbs[k + 1])
                h.addStretch(1)
                fl.insertRow(r, "", h)
        for r in range(fl.rowCount()):                        # feste Werte fluchten mit dem Text in den Feldern, gleiche Zeilenhöhe
            it = item_at(fl, r, QFormLayout.FieldRole)
            if it is None or item_at(fl, r, QFormLayout.SpanningRole) is not None:
                continue
            x = it.widget() or next((item_at(it.layout(), i).widget() for i in range(it.layout().count())
                                     if item_at(it.layout(), i).widget() is not None), None) if it.layout() or it.widget() else None
            if isinstance(x, QLabel) and not isinstance(x, HintLabel) and HINT_CSS not in (x.styleSheet() or "") \
                    and not (x.wordWrap() and x.alignment() & Qt.AlignHCenter):
                x.setIndent(13)
                x.setMinimumHeight(CONTROL_H)
                if x.wordWrap() and it.widget() is x:         # Fließwert: ganze Wertespalte, Umbruch nur, wenn er nicht
                    _cell(x, W)                               # passt (Breite nach sizeHint brach schon kurze Werte um)
                lab = item_at(fl, r, QFormLayout.LabelRole)   # Beschriftung auf dieselbe Höhe (sonst 3 px höher)
                if lab is not None and isinstance(lab.widget(), QLabel):
                    lab.widget().setMinimumHeight(CONTROL_H)
                    lab.widget().setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for r in reversed(range(fl.rowCount())):
            it = item_at(fl, r, QFormLayout.FieldRole)
            if it is None or item_at(fl, r, QFormLayout.SpanningRole) is not None:   # ganze Breite: oben erledigt
                continue
            w, lay = it.widget(), it.layout()
            if w is not None:
                if isinstance(w, QAbstractItemView):
                    lw, _ = take_row(fl, r)                   # Tabelle: Beschriftung darüber, Tabelle volle Breite
                    fl.insertRow(r, w)
                    if lw is not None and (not isinstance(lw, QLabel) or lw.text()):
                        fl.insertRow(r, lw)
                    _cell(w, max(span_all, W))
                elif isinstance(w, (QLineEdit, QComboBox, QAbstractSpinBox, QAbstractScrollArea)) and w.maximumWidth() != U:
                    _cell(w, W)
                elif isinstance(w, QPushButton) and not w.text() and w.icon().isNull():
                    pass                                      # Farbfeld allein: normale Größe wie neben Feldern (ui.md)
                elif isinstance(w, QLabel) and (isinstance(w, HintLabel) or HINT_CSS in (w.styleSheet() or "")
                                                or (w.wordWrap() and w.alignment() & Qt.AlignHCenter)):
                    w.setWordWrap(True)                       # Hinweis zu den Feldern darüber: mittig unter der ganzen Wertespalte
                    w.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
                    _cell(w, W)
                elif type(w) in (QWidget, QFrame) or (type(w) is QLabel and not w.text()):   # Sammelfeld, Farbfeld
                    _cell(w, W)
                    il = w.layout()
                    if isinstance(il, QHBoxLayout):
                        _pairs(il, [item_at(il, i).widget() for i in range(il.count()) if item_at(il, i).widget()], W, G)
                continue
            if isinstance(lay, QVBoxLayout) and any(isinstance(item_at(lay, i).widget(), QAbstractScrollArea)
                                                    for i in range(lay.count())):
                lw, _ = take_row(fl, r)                       # Tabelle mit Beschriftung: Beschriftung darüber,
                                                              # Tabelle über die ganze Breite
                fl.insertRow(r, lay)
                if lw is not None:
                    fl.insertRow(r, lw)
                for i in range(lay.count()):
                    if isinstance(item_at(lay, i).widget(), QAbstractScrollArea):
                        _cell(item_at(lay, i).widget(), max(span_all, W))
                continue
            if not isinstance(lay, QHBoxLayout) or lay.property("grid"):
                continue
            lay.setProperty("grid", True)
            lw_ = item_at(fl, r, QFormLayout.LabelRole)
            lw_ = lw_.widget() if lw_ is not None else None
            bts = [item_at(lay, i).widget() for i in range(lay.count()) if item_at(lay, i).widget() is not None]
            if bts and all(isinstance(x, QPushButton) for x in bts) and (lw_ is None or (isinstance(lw_, QLabel)
                                                                                         and not lw_.text())):
                _strip_stretch(lay)                           # Knopfreihe ohne Beschriftung: Wertespalte, gleich breit
                lay.setSpacing(8)
                for x in bts:
                    x.setFixedWidth((W - 8 * (len(bts) - 1)) // len(bts))
                    x.setStyleSheet("padding-left: 2px; padding-right: 2px;")   # langer Text wird nicht abgeschnitten
                continue
            ws = [item_at(lay, i).widget() for i in range(lay.count()) if item_at(lay, i).widget() is not None]
            if len(ws) >= 3 and isinstance(ws[0], QCheckBox) and isinstance(ws[1], value):
                lay.removeWidget(ws[0])                        # „☑ gesamt“/„☑ einsetzen“ unter die Werte
                fl.insertRow(r + 1, "", ws[0])
                ws = ws[1:]
            if len(ws) == 3 and isinstance(ws[0], value) and isinstance(ws[1], QLabel) and isinstance(ws[2], value):
                a, mid, b = ws
                _cell(a, U)
                _cell(b, U)
                if len(mid.text().strip()) > 1:               # lange Zwischenbeschriftung: eigene Zeile
                    lay.removeWidget(mid)
                    lay.removeWidget(b)
                    _cell(a, W)                               # beide stehen jetzt allein: ganze Wertespalte wie alle
                    _cell(b, W)                               # Einzelfelder (Nutzerwunsch 2026-11-10)
                    _strip_stretch(lay)
                    lab = item_at(fl, r, QFormLayout.LabelRole)
                    lab = lab.widget() if lab is not None else None
                    mid.setWordWrap(True)
                    mid.setProperty("formlabel", True)
                    if lab is not None and lab.maximumWidth() < 10000:
                        mid.setMinimumWidth(lab.minimumWidth())
                        mid.setMaximumWidth(lab.maximumWidth())
                    mid.setMinimumHeight(b.sizeHint().height())
                    mid.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                    mid.style().unpolish(mid)
                    mid.style().polish(mid)
                    fl.insertRow(r + 1, mid, b)
                else:
                    lay.setSpacing(0)
                    mid.setMinimumWidth(G)
                    mid.setMaximumWidth(G)
                    mid.setAlignment(Qt.AlignCenter)
                _strip_stretch(lay)
                continue
            if len(ws) == 1 and isinstance(ws[0], value):     # Einzelfeld: immer die ganze Wertespalte (Nutzerwunsch
                _cell(ws[0], W)                               # 2026-11-10: alle Felder gleich breit)
                _strip_stretch(lay)
                continue
            if len(ws) == 2 and isinstance(ws[0], value) and isinstance(ws[1], (QCheckBox,) + value):
                _cell(ws[0], U)
                if isinstance(ws[1], value):
                    _cell(ws[1], U)
                lay.setSpacing(G)
                _strip_stretch(lay)
                continue
            if 2 <= len(ws) <= 4 and all(isinstance(x, QCheckBox) for x in ws):   # PDF SVG PNG: gleich verteilt
                lay.setSpacing(0)
                _strip_stretch(lay)
                for x in ws:
                    x.setFixedWidth(W // len(ws))
                continue
            if _pairs(lay, ws, W, G):
                continue
            # Datei-, Einheits- und Auswahl+Knopf-Zeilen: das dehnbare Element füllt bis zur Kante
            fill = [x for x in ws if (isinstance(x, QLabel) and lay.stretch(lay.indexOf(x)) > 0)
                    or (isinstance(x, (QLineEdit, QComboBox)) and x.maximumWidth() != U)]
            if not fill:
                continue
            for x in ws:
                if isinstance(x, QPushButton) and x.text() == T("remove") and len(ws) > 2:
                    x.setToolTip(T("remove"))                 # Dateizeilen: Papierkorb statt Text (Platz für den Namen)
                    x.setText("")
                    x.setIcon(icon("trash", lone=True))
                    x.setFixedWidth(34)
            others = sum(x.minimumWidth() if x.minimumWidth() == x.maximumWidth() else x.sizeHint().width()
                         for x in ws if x is not fill[0]) + 8 * (len(ws) - 1)
            if W - others < 60:                               # passt nicht ins Raster: Zeile bleibt, wie sie ist
                continue
            lay.setSpacing(8)
            _strip_stretch(lay)
            fill[0].setMinimumWidth(0)
            fill[0].setFixedWidth(W - others)


def field_heights(root, buttons=True):
    """Alle Felder (und Knöpfe) CONTROL_H hoch (Nutzerwunsch); auch für Seiten ohne tidy (Cluster-Karte)."""
    from PySide6.QtWidgets import QLineEdit
    guard = getattr(QApplication.instance(), "_wheel_guard", None) if elucida.drawing_enabled() else None   # wie guard_fields
    for x in root.findChildren(QAbstractSpinBox) + root.findChildren(QComboBox) + root.findChildren(QLineEdit) + \
            (root.findChildren(QPushButton) if buttons else []):
        if not isinstance(x.parentWidget(), (QAbstractSpinBox, QComboBox)) and not x.property("cellcss") and \
                x.objectName() != "segBtn" and \
                x.parentWidget().objectName() != "bottomBar":   # Fußleiste, Schrittleiste: eigene Höhe (Stylesheet)
            x.setFixedHeight(CONTROL_H)
            x.setProperty("fieldh", True)                     # Umhängen setzt die Mindesthöhe zurück: _WheelGuard hält sie
            if guard is not None:
                x.installEventFilter(guard)
    round_frames(root)                                        # Tabellen rund wie die Felder (auch Seiten ohne tidy)
    for t in root.findChildren(QTableWidget):
        whole_rows(t)


def whole_rows(t):
    """Tabelle in der Höhe (Höchstmaß, sonst sizeHint: Qt 192 px) auf ganze Zeilen kürzen, keine halbe Zeile am unteren
    Rand (Sichtung 2026-11-21); Tabellen mit fester Höhe, Ergebnisseite oder so hoch wie die Zeilen bleiben."""
    if getattr(t, "_hug_upd", None) is not None:             # Dateiliste (hide_when_empty): so hoch wie ihre Zeilen
        t._hug_upd()
        return
    if t.minimumHeight() == t.maximumHeight() or t.property("rows_snapped") or getattr(t, "_rows_h", None) is not None \
            or t.property("hug"):
        return
    p = t.parentWidget()
    while p is not None:                                     # Ergebnisseite: Tabelle füllt die Karte
        if p.objectName() == "resultCard":
            return
        p = p.parentWidget()
    t.setProperty("rows_snapped", True)
    rh, fw = t.verticalHeader().defaultSectionSize(), 2 * t.frameWidth()
    hdr = t.horizontalHeader().sizeHint().height() if not t.horizontalHeader().isHidden() else 0
    top = t.maximumHeight() if t.maximumHeight() < 16777215 else max(t.minimumHeight(), t.sizeHint().height())
    n = max(1, (top - hdr - fw) // rh)
    while hdr + n * rh + fw < t.minimumHeight():
        n += 1
    t.setMaximumHeight(hdr + n * rh + fw)


def guard_fields(root):
    """Wheel guard per field: an application-wide Python event filter wraps WebEngine's private QObjects while they
    are built (native crash, PySide 6.12/macOS). Typed searches never wrap the other children."""
    guard = getattr(QApplication.instance(), "_wheel_guard", None)
    if guard is None or not elucida.drawing_enabled():
        return
    for field in root.findChildren(QAbstractSpinBox) + root.findChildren(QComboBox):
        field.installEventFilter(guard)
        guard.eventFilter(field, QEvent(QEvent.Polish))


def center_cells(root):
    """Zellen und Kästchen mittig in allen Tabellen (Nutzerwunsch); eigene Delegates bleiben."""
    for t in root.findChildren(QTableWidget) + ([root] if isinstance(root, QTableWidget) else []):
        if not isinstance(t.itemDelegate(), _CellDelegate):
            t.setItemDelegate(_CellDelegate(t))


def _guard_dialog(*_):
    win = QApplication.activeWindow()
    if isinstance(win, QDialog):                               # Dialoge laufen nicht durch tidy
        guard_fields(win)
        round_frames(win)
        center_cells(win)
        QApplication.instance()._wheel_guard.eventFilter(win, QEvent(QEvent.Polish))   # Dialogränder


def _watch(obj, name, fn):
    """`fn()` nach jedem Aufruf von obj.<name>(…) aus Python (z. B. setChecked mit blockierten Signalen)."""
    orig = getattr(obj, name)

    def wrapped(*a, **k):
        out = orig(*a, **k)
        fn()
        return out
    setattr(obj, name, wrapped)


class SpecialReset(QObject):
    """Zahlenfeld, dessen unterster Wert „auto“ oder „aus“ heißt (Nutzerwunsch 2026-11-12: „schwer, wieder auf auto
    zu stellen“): ein Symbol im Feld stellt mit einem Klick zurück – sichtbar nur, solange ein eigener Wert gilt –, und
    ein geleertes Feld gilt beim Verlassen oder mit Enter ebenfalls als „auto“/„aus“ (Qt holte sonst still den alten
    Wert zurück). `tidy` hängt es an jedes Zahlenfeld mit Sondertext; AutoRange übergibt Zustand und Rücksetzen selbst."""

    def __init__(self, spin, is_special=None, reset=None, name=None):
        super().__init__(spin)
        from elucida.app.i18n import T
        self.spin = spin
        self.is_special = is_special or (lambda: spin.value() <= spin.minimum() + 1e-9)
        self.reset = reset or (lambda: spin.setValue(spin.minimum()))
        self.act = spin.lineEdit().addAction(icon("reset", "text2"), QLineEdit.TrailingPosition)
        self.act.setToolTip(T("reset_special_tip", what=name or spin.specialValueText() or T("auto")))
        self.act.triggered.connect(self.clicked)
        spin.valueChanged.connect(self.sync)
        spin.installEventFilter(self)                          # Fokus und Tasten gehen an das Zahlenfeld, nicht an sein Textfeld
        spin._special_reset = self
        self.sync()

    def clicked(self, *_):
        self.reset()
        self.sync()

    def sync(self, *_):
        self.act.setVisible(not self.is_special())

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t == QEvent.FocusOut or (t == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter)):
            if not self.spin.lineEdit().text().replace(self.spin.suffix(), "").replace(self.spin.prefix(), "").strip() \
                    and not self.is_special():
                self.clicked()                                 # Feld geleert: wieder „auto“/„aus“
        return False


def special_resets(root):
    """Jedes Zahlenfeld mit Sondertext („auto“, „aus“) bekommt das Rücksetz-Symbol (`SpecialReset`), einmal."""
    for sp in root.findChildren(QAbstractSpinBox):
        if sp.specialValueText() and getattr(sp, "_special_reset", None) is None and hasattr(sp, "minimum"):
            SpecialReset(sp)


class AutoRange(QObject):
    """Bereich ohne Kästchen „gesamt/auto“ (Nutzerwunsch 2026-11-10): ist der Bereich automatisch, zeigen beide Felder
    „auto“; ein Klick hinein schaltet auf eigene Grenzen (die zuletzt benutzten Werte), ein geleertes Feld zurück auf
    automatisch. Das Kästchen bleibt verborgen als Träger des Zustands: Signale, Speichern und Code der Tabs wie bisher.
    Kästchen mit Eigenschaft `auto_unchecked` (z. B. „eigener Bereich“) heißen umgekehrt: aus = „auto“."""

    def __init__(self, cb, spins):
        super().__init__(cb)
        from elucida.app.i18n import T
        self.cb, self.spins, self.ghosts = cb, list(spins), []
        self.inv = bool(cb.property("auto_unchecked"))
        cb.setProperty("nochip", True)
        cb.hide()
        for sp in self.spins:
            holder = QWidget(sp)                              # liegt über dem Zahlenfeld, solange „auto“ gilt; das Feld
            hl = QHBoxLayout(holder)                          # nicht direkt im Zahlenfeld: Qt zeichnete es dort ohne Fläche
            hl.setContentsMargins(0, 0, 0, 0)
            g = QLineEdit(holder)
            hl.addWidget(g)
            g.setReadOnly(True)
            g.setPlaceholderText(T("auto"))
            g.setToolTip(T("auto_range_tip"))
            g.installEventFilter(self)
            self.ghosts.append(g)
            sp.setToolTip((sp.toolTip() + "\n" if sp.toolTip() else "") + T("auto_range_clear_tip"))
            sp.installEventFilter(self)
            sp.lineEdit().installEventFilter(self)
            SpecialReset(sp, self.auto, lambda: self.set_auto(True), T("auto"))   # ein Klick zurück auf „auto“
        cb.toggled.connect(self.sync)
        _watch(cb, "setChecked", self.sync)
        self.sync()

    def auto(self):
        return self.cb.isChecked() != self.inv

    def set_auto(self, on):
        self.cb.setChecked(on != self.inv)

    def sync(self, *_):
        auto = self.auto()
        for g, sp in zip(self.ghosts, self.spins):
            # Tab sperrt den ganzen Bereich (auch das Kästchen, z. B. Überlagerung außerhalb „normiert“): gesperrt lassen
            if auto and not sp.isEnabled() and not self.cb.testAttribute(Qt.WA_ForceDisabled):
                sp.setEnabled(True)                           # der Tab sperrt die Felder bei „auto“: hier ersetzt das die Anzeige
            g.parentWidget().setGeometry(sp.rect())
            g.parentWidget().setVisible(auto)
            g.parentWidget().raise_()
            if getattr(sp, "_special_reset", None) is not None:
                sp._special_reset.sync()

    def eventFilter(self, obj, ev):
        t = ev.type()
        if obj in self.ghosts:
            if t == QEvent.MouseButtonPress or (t == QEvent.KeyPress and (ev.text().strip() or ev.key() in (
                    Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space))):
                sp = self.spins[self.ghosts.index(obj)]
                self.set_auto(False)
                sp.setFocus()
                sp.selectAll()
                return True
        elif obj in self.spins:
            if t in (QEvent.Resize, QEvent.EnabledChange, QEvent.Show):
                self.sync()
        elif t == QEvent.FocusOut or (t == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter)):
            sp = next((x for x in self.spins if x.lineEdit() is obj), None)
            if sp is not None and not sp.cleanText().strip() and not self.auto():
                self.set_auto(True)                           # Feld geleert: wieder automatisch
        return False


def off_spin(cb, spin):
    """Schalter `cb` und sein Wert `spin` stehen in getrennten Zeilen: `tidy` macht daraus ein Feld mit „aus“ (OffSpin)."""
    cb._off_spin = spin


def _make_off_spin(cb, spin):
    """Ein Feld statt Kästchen + Zahlenfeld (Nutzerwunsch 2026-11-10): der unterste Wert zeigt „aus“. Kästchen und
    Zahlenfeld des Tabs bleiben verborgen als Träger des Zustands (Signale, Speichern, Code der Tabs wie bisher); der
    Wert bleibt erhalten, während „aus“ gilt."""
    from PySide6.QtWidgets import QDoubleSpinBox
    from elucida.app.i18n import T

    class OffSpin(QDoubleSpinBox):
        def stepBy(self, steps):
            if self.value() <= self.minimum() + 1e-9:         # aus → ein: der zuletzt benutzte Wert
                if steps > 0:
                    cb.setChecked(True)
                return
            super().stepBy(steps)

    f = OffSpin(spin.parentWidget())
    step = spin.singleStep()
    f.setDecimals(spin.decimals() if hasattr(spin, "decimals") else 0)
    f.setSingleStep(step)
    f.setRange(spin.minimum() - step, spin.maximum())
    f.setSuffix(spin.suffix())
    f.setPrefix(spin.prefix())
    f.setSpecialValueText(T("off"))
    f.setToolTip("\n".join(t for t in (cb.toolTip(), spin.toolTip()) if t))
    cb.setProperty("nochip", True)
    cb.hide()
    spin.hide()

    def sync(*_):
        f.blockSignals(True)
        f.setValue(spin.value() if cb.isChecked() else f.minimum())
        f.blockSignals(False)

    def to_model(v):
        if v <= f.minimum() + 1e-9:
            cb.setChecked(False)
        else:
            spin.setValue(v if hasattr(spin, "decimals") else int(round(v)))
            cb.setChecked(True)

    f.valueChanged.connect(to_model)
    cb.toggled.connect(sync)
    spin.valueChanged.connect(sync)
    _watch(cb, "setChecked", sync)
    _watch(spin, "setValue", sync)
    sync()
    f.model = (cb, spin)
    return f


def _make_off_combo(cb, combo):
    """Eine Auswahlliste statt Kästchen + Auswahlliste: erster Eintrag „aus“. Die Widgets des Tabs bleiben verborgen als
    Träger des Zustands (wie OffSpin)."""
    from elucida.app.i18n import T
    f = QComboBox(combo.parentWidget())
    f.addItem(T("off"))
    for i in range(combo.count()):
        f.addItem(combo.itemText(i))
    f.setToolTip("\n".join(t for t in (cb.toolTip(), combo.toolTip()) if t))
    cb.setProperty("nochip", True)
    cb.hide()
    combo.hide()

    def sync(*_):
        f.blockSignals(True)
        f.setCurrentIndex(combo.currentIndex() + 1 if cb.isChecked() else 0)
        f.blockSignals(False)

    def to_model(i):
        if i <= 0:
            cb.setChecked(False)
        else:
            combo.setCurrentIndex(i - 1)
            cb.setChecked(True)

    f.currentIndexChanged.connect(to_model)
    cb.toggled.connect(sync)
    combo.currentIndexChanged.connect(sync)
    _watch(cb, "setChecked", sync)
    _watch(combo, "setCurrentIndex", sync)
    sync()
    f.model = (cb, combo)
    return f


def _flow(widgets, width, apply, gap=6, vgap=None):
    """Widgets nebeneinander setzen, Umbruch am Rand; verborgene belegen keinen Platz. Gibt die Höhe zurück."""
    x, y, h = 0, 0, 0
    for b in widgets:
        if b.isHidden():
            continue
        b.ensurePolished()
        sz = b.sizeHint()
        if x > 0 and x + sz.width() > width:
            x, y, h = 0, y + h + (gap if vgap is None else vgap), 0
        if apply:
            b.setGeometry(x, y, min(sz.width(), max(width, 1)), sz.height())
        x += sz.width() + gap
        h = max(h, sz.height())
    return y + h


# Formelzeichen wie im Satz (Nutzerwunsch 2026-11-11): Größen kursiv, Indizes tief, Einheiten steil. Nur für Texte, die
# ein QLabel als Rich-Text zeigt (Rechenweg, Kacheln, Beschriftungen); Tabellenköpfe und Auswahllisten können das nicht.
_SCI = [(r"⁰/⁺", "<sup>0/+</sup>"),                            # Fc⁰/⁺: auch der Schrägstrich hoch, wie an der Achse
        (r"χ²_red\b", "<i>χ</i>²<sub>red</sub>"),                 # Fluoreszenz (tabs/fluo_tau.py): τ_1, λ_abs, k_r
        (r"(?<![A-Za-z>])([λτΦνχµ])_([A-Za-z0-9]+)", r"<i>\1</i><sub>\2</sub>"), (r"\bχT\b", "<i>χT</i>"), (r"(?<![A-Za-z>])([τΦ])(?![a-zäöü_<])", r"<i>\1</i>"),
        (r"(Δ?)E([⁰¹²³⁴⁵⁶⁷⁸⁹]*)(?:½|₁/₂)", r"\1<i>E</i>\2<sub>1/2</sub>"),   # E₁/₂, E²₁/₂ (Paar 2): Labels im Bild (CV)
        (r"NICS\((\d)\)zz", r"NICS(\1)<sub>zz</sub>"),                    # HOMA-Tabelle (DFT)
        (r"ΔE[pP]\b", "Δ<i>E</i><sub>p</sub>"), (r"\bE(pa|pc|p)\b", r"<i>E</i><sub>\1</sub>"),
        (r"\bip,([rfac])\b", r"<i>i</i><sub>p,\1</sub>"),      # Nicholson: i_p,r / i_p,f – Index samt Komma tief
        (r"\bi(pa|pc|p)\b", r"<i>i</i><sub>\1</sub>"), (r"λ(max|em|ex)\b", r"<i>λ</i><sub>\1</sub>"),
        (r"R²", "<i>R</i>²"), (r"\bm/z\b", "<i>m</i>/<i>z</i>"), (r"ε(?![a-zäöü])", "<i>ε</i>"), (r"λ(?![a-zäöü<])", "<i>λ</i>"),
        (r"\bA/d\b", "<i>A</i>/<i>d</i>"), (r"\bE°", "<i>E</i>°"), (r"ṽ", "<i>ṽ</i>"), (r"ν(?![a-zäöü])", "<i>ν</i>"),
        (r"θ(?![a-zäöü])", "<i>θ</i>"), (r"η(?![a-zäöü])", "<i>η</i>"),                      # PXRD: 2θ, Lorentz-Anteil η
        (r"(?<![A-Za-z>])k⁰", "<i>k</i>⁰"), (r"^α(?= \()", "<i>α</i>"),                    # CV: k⁰, α (Klingler–Kochi)
        # Größe vor ihrer Einheit „E [V]“, „m [mg]“, „ρ [g mL⁻¹]“ (nicht S: „S [%]“ ist Schwefel) und vor „=“/„≤“
        (r"(?<![A-Za-zäöüÄÖÜß>])([EMTJnjcdgvBVmhItiaAfkUDQρδ])(?= \[|-Bereich| range|-Korrektur| correction)", r"<i>\1</i>"),
        # nicht nach „_“: „E_a = …“ gehört der Indexregel am Ende (sonst blieb der Unterstrich stehen)
        (r"(?<![A-Za-zäöüÄÖÜß>_])([EMTJnjcdgvBSDaAkIt])(?= = | ≤ | ≥ | &gt; | &lt; )", r"<i>\1</i>"),
        # Kinetik (EPR-Zerfälle, Arrhenius): t½, 1/T, ln k, I0, I(t), Ea, 10^-4
        (r"\bt½", "<i>t</i><sub>1/2</sub>"), (r"\b1/T\b", "1/<i>T</i>"), (r"(?<=ln )([kA])\b", r"<i>\1</i>"),
        (r"(?<=ln\()A\b", "<i>A</i>"), (r"\bI0\b", "<i>I</i><sub>0</sub>"), (r"\bI(?=\([tT]\))", "<i>I</i>"),
        (r"\bA0\b", "<i>A</i><sub>0</sub>"), (r"\bA(?=\(t\))", "<i>A</i>"),                    # UV-Vis-Kinetik
        (r"\(([tT])\)", r"(<i>\1</i>)"), (r"·t\b", "·<i>t</i>"), (r"\bEa\b", "<i>E</i><sub>a</sub>"),
        (r"10\^([-−]?)(\d+)", lambda m: "10<sup>" + ("−" if m.group(1) else "") + m.group(2) + "</sup>"),
        (r"/RT\b", "/<i>RT</i>"), (r"β(?= = )", "<i>β</i>"), (r"(?<= of )k\b", "<i>k</i>"),
        (r"\bcm2\b", "cm²"), (r"(?<![A-Za-zäöüÄÖÜß>_])D(?= = )", "<i>D</i>"),                         # D = … cm2 s-1
        (r"(?<=Cutoff )A\b", "<i>A</i>"), (r"\b([BWH]) × (H)\b", r"<i>\1</i> × <i>\2</i>"),            # B × H
        (r"\((Δ?)A\)", r"(\1<i>A</i>)"), (r"%T\b", "%<i>T</i>"), (r"\|([A-Za-z])\|", r"|<i>\1</i>|"),   # (ΔA), %T, |E|
        (r"\bD(?= (?:und|and) \|)", "<i>D</i>"), (r"(?<=× )T\b", "<i>T</i>"), (r"(?<=/)T$", "<i>T</i>"),
        (r"(?<=[a-zäöüß] )([jfnAc])$", r"<i>\1</i>"),                                                    # „Stromdichte j“
        (r"(?<=gegen )(√?)([EvνT])\b", r"\1<i>\2</i>"), (r"(?<=against )(√?)([EvνTc])\b", r"\1<i>\2</i>"),
        (r"(?<=log )([vi])\b", r"<i>\1</i>"), (r"√([vν])", r"√<i>\1</i>"),
        (r"·c\b", "·<i>c</i>"), (r"(?<=\+ )b\b", "<i>b</i>"), (r"\bk(?=·)", "<i>k</i>"),               # A/d = ε·c + b
        (r"\(g, a, ", "(<i>g</i>, <i>a</i>, "), (r"\ba(?=/mT)", "<i>a</i>"), (r"^([TD])(?= aus | from )", r"<i>\1</i>"),
        (r"^([xyz])(?=[+−]$)", r"<i>\1</i>"), (r"^([cdgn])$", r"<i>\1</i>"), (r"^Δ([A-Z])$", r"Δ<i>\1</i>"),
        (r"ΔH(?= \[kJ)", "Δ<i>H</i>"),                                            # DSC-Tabelle (HPLC + TGA)
        (r"^([cAk])(?= \()", r"<i>\1</i>"),                                      # „c (bekannt)“, „A (372 nm)“
        (r"\bA(?= bei | at )", "<i>A</i>"), (r"\bM(?= / )", "<i>M</i>"), (r"\bn/n\(", "<i>n</i>/<i>n</i>("),
        (r"\b([xy])(?=-Achse|-Größe|-Bereich| axis| range)", r"<i>\1</i>"),              # E [V], M = …, E-Bereich, y-Achse
        (r"(?<![A-Za-zäöüÄÖÜß>])([AEc])(?= gegen | vs\. | against |\()", r"<i>\1</i>"),    # A gegen E, E(Fc⁺/Fc)
        # Größe ohne Zusammenhang (Tabellenkopf „H“, „G“ der Energietabelle; „H“ allein ist sonst die H-Zahl im NMR):
        # der Text trägt hinter dem Zeichen ein Leerzeichen ohne Breite (U+200B, `STYLE.QTY`), das hier verschwindet
        (r"([A-Za-zγδΔ])\u200b", r"<i>\1</i>"), (r"−TS\b", "−<i>TS</i>"),
        (r"ΔB(?:pp\b|ₚₚ)", "Δ<i>B</i><sub>pp</sub>"), (r"\bisp\b", "<i>i</i><sub>sp</sub>"),                     # Methodentexte
        (r"\bv1/2\b", "<i>v</i><sup>1/2</sup>"), (r"\)0(?=[/\s,.;)])", ")<sub>0</sub>"),                 # v1/2, (i_sp)0
        (r"\^-½", "<sup>−½</sup>"), (r"\b(mV|V|mA|µA|mg|g) (s|mL|L|mol)-1\b", r"\1 \2<sup>−1</sup>"),    # mV s-1
        (r"(Δ?)([Ei])(?=[ₐₑₒₓₚ₁₂])", r"\1<i>\2</i>"),                                                 # ΔEₚ mit Unicode-Index
        # g_lit, n_app, A_red, i_p,r – nicht in Dateinamen („6d_IR.0“: Ziffer davor bzw. Endung dahinter)
        (r"(?<![A-Za-z0-9äöüÄÖÜß>])([A-Za-zνΔ])_([A-Za-z0-9]+(?:,[A-Za-z0-9]+)*)(?![A-Za-z0-9_-]*\.[A-Za-z0-9])",
         r"<i>\1</i><sub>\2</sub>")]


def _sci_changes(text):
    """HTML, wenn `text` Formelzeichen enthält, sonst None."""
    h = sci(text)
    return h if h != str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") else None


class _SciItems(QStyledItemDelegate):
    """Einträge einer Auswahlliste mit Formelzeichen wie im Satz (kursive Größen, tiefe Indizes)."""

    def paint(self, painter, option, index):
        from PySide6.QtGui import QTextDocument
        h = _sci_changes(str(index.data(Qt.DisplayRole) or ""))
        if h is None:
            return super().paint(painter, option, index)
        o = QStyleOptionViewItem(option)
        self.initStyleOption(o, index)
        st = o.widget.style() if o.widget is not None else QApplication.style()
        r = st.subElementRect(QStyle.SE_ItemViewItemText, o, o.widget)
        o.text = ""
        st.drawControl(QStyle.CE_ItemViewItem, o, painter, o.widget)
        col = (o.palette.highlightedText() if o.state & QStyle.State_Selected else o.palette.text()).color()
        doc = QTextDocument()
        doc.setDefaultFont(o.font)
        doc.setDocumentMargin(0)
        doc.setHtml(f"<span style='color:{col.name()}'>{h}</span>")
        painter.save()
        painter.setClipRect(r)
        painter.translate(r.x() + st.pixelMetric(QStyle.PM_FocusFrameHMargin, None, o.widget) + 1,
                          r.center().y() + 1 - doc.size().height() / 2)
        doc.drawContents(painter)
        painter.restore()


class _SciPaint(QObject):
    """Knöpfe, Chips und Auswahllisten zeichnen nur reinen Text. Enthält ihr Text Formelzeichen, zeichnet dieser Filter
    die Fläche über den Stil ohne Text und den Text selbst als Rich-Text: Größen kursiv, Indizes tief wie in den
    Beschriftungen (Nutzerwunsch 2026-11-11, „überall“). Der Text des Widgets bleibt der reine Text."""

    def eventFilter(self, w, ev):
        if ev.type() != QEvent.Paint:
            return False
        try:
            return self._paint(w)
        except RuntimeError:                                 # Widget wird gerade gelöscht
            return False

    @staticmethod
    def _paint(w):
        from PySide6.QtGui import QPalette, QTextDocument
        from PySide6.QtWidgets import QStyleOptionButton, QStyleOptionComboBox, QStylePainter
        combo = isinstance(w, QComboBox)
        h = _sci_changes(w.currentText() if combo else w.text())
        if h is None or (not combo and not w.icon().isNull()) or (combo and w.isEditable()):
            return False
        c = colors()
        p = QStylePainter(w)
        if combo:
            if not isinstance(w.itemDelegate(), _SciItems):
                w.setItemDelegate(_SciItems(w))
            o = QStyleOptionComboBox()
            w.initStyleOption(o)
            o.currentText = ""
            p.drawComplexControl(QStyle.CC_ComboBox, o)
            r = w.style().subControlRect(QStyle.CC_ComboBox, o, QStyle.SC_ComboBoxEditField, w)
        else:
            o = QStyleOptionButton()
            w.initStyleOption(o)
            o.text = ""
            p.drawControl(QStyle.CE_CheckBox if isinstance(w, QCheckBox) else QStyle.CE_PushButton, o)
            r = w.rect()
        if not w.isEnabled():
            col = c["disabled"]
        else:                                                # Farbe des Stylesheets steht in der Palette des Widgets
            col = w.palette().color(QPalette.Active, QPalette.Text if combo else QPalette.ButtonText).name()
        doc = QTextDocument()
        doc.setDefaultFont(w.font())
        doc.setDocumentMargin(0)
        doc.setHtml(f"<span style='color:{col}'>{h}</span>")
        x = r.x() if combo else w.style().subElementRect(QStyle.SE_CheckBoxContents, o, w).x() if isinstance(w, QCheckBox) \
            else r.x() + (r.width() - doc.idealWidth()) / 2
        p.setClipRect(r)
        p.translate(x, r.y() + (r.height() - doc.size().height()) / 2)
        doc.drawContents(p)
        return True


_sci_paint = None


def sci_widgets(root):
    """Knöpfe, Chips und Auswahllisten unter `root` zeichnen Formelzeichen wie im Satz (siehe _SciPaint)."""
    global _sci_paint
    if _sci_paint is None:
        _sci_paint = _SciPaint(QApplication.instance())
    for w in root.findChildren(QPushButton) + root.findChildren(QCheckBox) + root.findChildren(QComboBox):
        if not w.property("scipaint"):
            w.setProperty("scipaint", True)
            w.installEventFilter(_sci_paint)
        if isinstance(w, QComboBox) and not isinstance(w.itemDelegate(), _SciItems) and \
                any(_sci_changes(w.itemText(i)) for i in range(w.count())):
            w.setItemDelegate(_SciItems(w))


def sci_label(lb):
    """Beschriftung als Rich-Text setzen, wenn sie Formelzeichen enthält (sonst bleibt sie, wie sie ist)."""
    t = lb.text()
    if not t or "<" in t or lb.textFormat() == Qt.RichText:
        return
    h = sci(t)
    if h != t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"):
        lb.setTextFormat(Qt.RichText)
        lb._sci = True                                       # von hier gesetzt: beim nächsten Text wieder aufheben
        QLabel.setText(lb, h.replace("\n", "<br>"))


def _set_sci(lb, text):
    """setText für Texte, die sich ändern (Hinweise, Ergebniszeilen): Formelzeichen jedes Mal neu setzen."""
    if getattr(lb, "_sci", False):
        lb._sci = False
        lb.setTextFormat(Qt.AutoText)
    lb._plain = text                                         # text() gibt weiter den gesetzten Text zurück, nicht das HTML
    QLabel.setText(lb, text)
    sci_label(lb)


class SciLabel(QLabel):
    """Ergebnis- oder Infotext mit Formelzeichen wie im Satz (E₁/₂, ΔEₚ, R² …), bei jedem setText. `empty`: Text,
    solange es nichts zu zeigen gibt (sonst stünde auf der Ergebnisseite eine leere Karte)."""

    def __init__(self, text="", empty=""):
        super().__init__()
        self.empty = empty
        self.setText(text)

    def setText(self, text, plain=False):
        """plain: Text unter einer Tabelle, auch kurz als normale Zeile oben links."""
        shown = text or self.empty
        # Platzhalter und kurze Hinweise einer Ergebnisseite stehen groß in der Mitte der Karte (Nutzerwunsch 2026-11-11:
        # oben links wirkten sie verloren); mehrzeilige Ergebnisse wie bisher oben links
        short = bool(self.empty) and not plain and (("\n" not in shown and len(shown) <= 180)
                                                    or shown.startswith(self.empty + "\n"))   # Platzhalter + Hinweis (SEC)
        if short != getattr(self, "_short", None):
            self._short = short
            self.setAlignment(Qt.AlignCenter if short else Qt.AlignLeft | Qt.AlignTop)
            self.setStyleSheet("font-size: 15px; " + HINT_CSS if short else "")
            if self.empty:
                self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Expanding)
        _set_sci(self, shown)

    def text(self):
        return getattr(self, "_plain", QLabel.text(self))


class FullLabel(SciLabel):
    """Umbrechender Hinweis zwischen Bild und Tabelle: bekommt immer seine ganze Höhe, das Bild gibt nach (sonst fehlten ihm
    bei kleinem Fenster Zeilen)."""

    def minimumSizeHint(self):
        s = super().minimumSizeHint()
        if self.width() > 0 and QLabel.text(self):
            s.setHeight(max(s.height(), self.heightForWidth(self.width())))
        return s

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.oldSize().width() != ev.size().width():
            self.updateGeometry()


class RuleTitle(SciLabel):
    """Überschrift einer Karte oder Tabelle: Linie, Wort, Linie, überall wie die Zwischenüberschriften der Karten rechts
    (`panel.Head`, Nutzerwunsch 2027-01-01). Das Wort steht mittig über der ganzen Zeile, auch wenn rechts Knöpfe sitzen;
    wird es eng, mittig im freien Teil. taken: Breite der Knöpfe innerhalb des Felds, extra: rechts daneben."""
    AIR = 12

    def __init__(self, text="", parent=None):
        self.taken, self.extra, self._doc = 0, 0, None
        super().__init__(text)
        self.setObjectName("cardTitle")
        if parent is not None:
            self.setParent(parent)

    def setText(self, text, plain=False):
        self._doc = None
        super().setText(text, plain)
        self.updateGeometry()

    def fit(self, taken=None, extra=None):
        self.taken = self.taken if taken is None else taken
        self.extra = self.extra if extra is None else extra
        self.update()

    def doc(self):
        """Der gesetzte Text; selbst gezeichnet, weil `QLabel` seine Breite zwischenspeichert."""
        from PySide6.QtGui import QTextDocument
        if self._doc is None:
            self._doc = QTextDocument(self)
            self._doc.setDocumentMargin(0)
            self._doc.setDefaultFont(self.font())
            self._doc.setHtml(f"<span style='color:{colors()['head']}'>{sci(self.text()) if '<' not in self.text() else self.text()}</span>")
        return self._doc

    def word_width(self):
        return int(self.doc().idealWidth() + 0.99) if self.text() else 0

    def word_x(self):
        free, word = self.width() - self.taken, self.word_width()
        x = (self.width() + self.extra - word) // 2
        return max(x if x + word + self.AIR + 16 <= free else (free - word) // 2, 0)

    def sizeHint(self):
        return QSize(self.word_width(), self.fontMetrics().height() + 4)

    def minimumSizeHint(self):
        return QSize(min(self.word_width(), 40), self.sizeHint().height())

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() in (QEvent.FontChange, QEvent.StyleChange):
            self._doc = None
            self.updateGeometry()

    def paintEvent(self, _ev):
        if not self.text():
            return
        p, d, x, word = QPainter(self), self.doc(), self.word_x(), self.word_width()
        y, c, end = self.height() // 2, QColor(colors()["hair"]), self.width() - self.taken
        p.save()
        p.translate(x, (self.height() - d.size().height()) / 2)
        d.drawContents(p)
        p.restore()
        if x - self.AIR >= 8:
            p.fillRect(QRect(0, y, x - self.AIR, 1), c)
        if end - x - word - self.AIR >= 8:
            p.fillRect(QRect(x + word + self.AIR, y, end - x - word - self.AIR, 1), c)


def center_lead(card):
    """Die Zeile direkt unter der Überschrift (Formel, Erklärung zur Tabelle) steht mittig wie die Überschrift (Nutzerwunsch
    2027-01-01), aber nur über einer Tabelle oder Abbildung: Texte für die SI bleiben Absätze."""
    from PySide6.QtWidgets import QTableWidget
    lay = card.layout()
    if lay is None or isinstance(lay, QFormLayout):
        return
    ws = [w for w in (item_at(lay, i).widget() for i in range(lay.count())) if w is not None and not w.isHidden() and not isinstance(w, RuleTitle)]
    lead = ws[0] if len(ws) > 1 and isinstance(ws[0], QLabel) else None
    if lead is not None and lead.text() and (isinstance(ws[1], QTableWidget) or type(ws[1]).__name__ == "CanvasHost"):
        if not lead.alignment() & Qt.AlignHCenter:
            lead.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)


class _GroupTitles(QObject):
    """Titel der Karten (QGroupBox) als `RuleTitle`: liegt auf der Titelzeile, der Titel selbst bleibt (Zugangsname,
    `title()`), das Stylesheet zeichnet ihn durchsichtig. Ein Filter für alle Karten, angelegt erst beim ersten Zeigen."""

    def eventFilter(self, g, ev):
        if ev.type() in (QEvent.Show, QEvent.Resize, QEvent.LayoutRequest):
            try:
                self.place(g)
            except RuntimeError:                             # Karte wird gerade gelöscht
                pass
        return False

    @staticmethod
    def place(g):
        lb, text = g.__dict__.get("_rule"), g.title()
        if lb is None:
            if not text or not g.isVisible():
                return
            lb = g._rule = RuleTitle(text, g)
            lb.setAttribute(Qt.WA_TransparentForMouseEvents)
        if lb.text() != text:
            lb.setText(text)
        acts = g.__dict__.get("_actions")
        lb.setVisible(bool(text))
        lb.setGeometry(CARD_PAD, 9, g.width() - 2 * CARD_PAD, 22)        # Mitte der Titelzeile wie die Knöpfe rechts
        lb.fit(taken=acts.box.width() + RuleTitle.AIR if acts is not None else 0)
        center_lead(g)


_group_titles = None


def rule_titles(root):
    """Alle Karten mit Titel unter `root`: Titel mittig zwischen zwei Linien. Einklappbare behalten Pfeil und Wort links."""
    global _group_titles
    from PySide6.QtWidgets import QGroupBox
    if _group_titles is None:
        _group_titles = _GroupTitles(QApplication.instance())
    for g in ([root] if isinstance(root, QGroupBox) else []) + root.findChildren(QGroupBox):
        if g.title() and not g.isCheckable() and not g.property("lined") and not any(isinstance(f, Fold) and f.group is g for f in g.children()):
            g.setProperty("lined", True)
            g.installEventFilter(_group_titles)
            _group_titles.place(g)


class RichHeader(QHeaderView):
    """Tabellenkopf, der Formelzeichen wie im Satz zeichnet (kursive Größen, tiefgestellte Indizes: Eₚₐ [V], R²).
    Köpfe ohne solche Zeichen zeichnet Qt wie immer. `wrap`: Köpfe zweizeilig (FitGrid, wenn die Tabelle sonst quer rollte)."""
    wrap = False

    _widths = {}                     # (Text, Schrift) -> Breite; für alle Köpfe

    def _doc(self, h, width=None):
        from PySide6.QtGui import QTextDocument, QTextOption
        doc = QTextDocument()
        doc.setDefaultFont(self.font())
        doc.setDocumentMargin(0)
        o = doc.defaultTextOption()
        o.setAlignment(Qt.AlignHCenter)
        o.setWrapMode(QTextOption.WordWrap)
        doc.setDefaultTextOption(o)
        doc.setHtml(f"<span style='color:{colors()['text']}'>{h}</span>")
        if width is not None:
            doc.setTextWidth(width)
        return doc

    def _two_lines(self, h):
        """Schmalste Breite, in der der Kopf in höchstens zwei Zeilen steht -> Dokument."""
        doc = self._doc(h)
        w = doc.idealWidth()
        lo = max([self.fontMetrics().horizontalAdvance(x) for x in self._plain(h).split()] or [0])
        for tw in range(int(max(lo, w / 2)), int(w) + 2, 2):
            doc.setTextWidth(tw)
            if doc.documentLayout().documentSize().height() <= 2.5 * self.fontMetrics().height():
                break
        doc.setTextWidth(doc.idealWidth())
        return doc

    @staticmethod
    def _plain(h):
        import re as _re
        return _re.sub(r"<[^>]+>", "", h).replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")

    def paintSection(self, painter, rect, index):
        from PySide6.QtWidgets import QStyleOptionHeader
        text = str(self.model().headerData(index, self.orientation(), Qt.DisplayRole) or "")
        h = sci(text)
        if h == text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") and not self.wrap:
            return super().paintSection(painter, rect, index)
        opt = QStyleOptionHeader()
        self.initStyleOption(opt)
        opt.rect, opt.section, opt.text = rect, index, ""
        painter.save()
        self.style().drawControl(QStyle.CE_Header, opt, painter, self)       # Hintergrund und Linien wie die anderen
        doc = self._doc(h, rect.width() - 8 if self.wrap else None)
        x = rect.x() + (4 if self.wrap else (rect.width() - doc.idealWidth()) / 2)
        painter.translate(x, rect.y() + (rect.height() - doc.size().height()) / 2)
        doc.drawContents(painter)
        painter.restore()

    def sectionSizeFromContents(self, index):
        """Breite des gesetzten Kopfes: Qt maß den Rohtext („ΔE_p [mV]“ mit Unterstrich, Indizes in voller Größe) und
        die Spalten wurden breiter als nötig (CV-Ergebnistabelle rollte bei 1200 px quer)."""
        s = super().sectionSizeFromContents(index)
        text = str(self.model().headerData(index, self.orientation(), Qt.DisplayRole) or "")
        h = sci(text)
        if self.wrap:
            doc = self._two_lines(h)
            lines = self.fontMetrics().height()
            return QSize(8 + int(doc.idealWidth()) + 1, s.height() + lines + 1)   # 4 px je Seite wie beim Zeichnen
        if h == text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"):
            return s
        key = h, self.font().key()                                           # Qt fragt beim Aufbau je Spalte vielfach
        if key not in self._widths:
            from PySide6.QtGui import QTextDocument
            doc = QTextDocument()
            doc.setDefaultFont(self.font())
            doc.setDocumentMargin(0)
            doc.setHtml(h)
            self._widths[key] = int(doc.idealWidth())
        pad = s.width() - self.fontMetrics().horizontalAdvance(text)          # Rand und Sortierpfeil wie bei Qt
        return QSize(min(s.width(), pad + self._widths[key] + 1), s.height())


def rich_header(t, force=False):
    """Kopf der Tabelle gegen einen RichHeader tauschen, wenn seine Texte Formelzeichen enthalten (force: immer);
    Breiten, Modi und verborgene Spalten bleiben."""
    old = t.horizontalHeader()
    n = old.count()
    texts = [str(t.model().headerData(i, Qt.Horizontal, Qt.DisplayRole) or "") for i in range(n)]
    if isinstance(old, RichHeader) or not force and not any(sci(x) != x.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                                              for x in texts):
        return
    modes = [old.sectionResizeMode(i) for i in range(n)]
    sizes = [old.sectionSize(i) for i in range(n)]
    hidden = [old.isSectionHidden(i) for i in range(n)]
    order = sorted(range(n), key=old.visualIndex)            # verschobene Spalten (Kästchen vorn) bleiben, wo sie sind
    new = RichHeader(Qt.Horizontal, t)
    new.setStretchLastSection(old.stretchLastSection())
    new.setMinimumSectionSize(old.minimumSectionSize())
    new.setDefaultSectionSize(old.defaultSectionSize())
    new.setDefaultAlignment(old.defaultAlignment())
    new.setSectionsClickable(old.sectionsClickable())
    new.setHighlightSections(old.highlightSections())
    vis = not old.isHidden()
    t.setHorizontalHeader(new)
    for i in range(n):
        new.setSectionResizeMode(i, modes[i])
        if modes[i] in (QHeaderView.Fixed, QHeaderView.Interactive):
            new.resizeSection(i, sizes[i])
        new.setSectionHidden(i, hidden[i])
    for v, i in enumerate(order):
        new.moveSection(new.visualIndex(i), v)
    new.setVisible(vis)                                      # den alten Kopf löscht Qt beim Tausch selbst


def sci(text, escape=True):
    """Text -> HTML mit Formelzeichen im wissenschaftlichen Satz (siehe _SCI). escape=False: `text` ist schon ein
    Textstück aus HTML (zwischen zwei Tags)."""
    return _sci_text(str(text), bool(escape))


@functools.lru_cache(maxsize=8192)
def _sci_text(text, escape):
    """Gemerkt: Tabellenköpfe fragen beim Bau eines Tabs tausendfach nach denselben Texten."""
    import html as _html
    out = _html.escape(text, quote=False) if escape else text
    for pat, rep in _SCI:
        out = re.sub(pat, rep, out)
    return out


class ChainRow(QWidget):
    """Rechenweg eines Tabs (Entwurf 2026-11): die Schritte der Auswertung als Kette, benutzte hervorgehoben. Nur
    Anzeige – geschaltet wird in den Feldern darunter. Ein Pfeil bleibt beim Umbruch vor seinem Schritt."""
    GAP = 6

    def __init__(self, parent=None):
        super().__init__(parent)
        self.units, self.items, self.gap = [], None, self.GAP   # je Schritt (Pfeil oder None, Beschriftung)

    def set_items(self, items):
        items = [(str(t), bool(on)) for t, on in items]
        if items == self.items:
            return
        self.items = items
        for arrow, lb in self.units:
            for x in (arrow, lb):
                if x is not None:
                    x.hide()
                    x.deleteLater()
        self.units = []
        for i, (text, on) in enumerate(items):
            arrow = QLabel("→", self, objectName="chainArrow") if i else None
            lb = QLabel(sci(text), self, objectName="chainStep")
            lb.setTextFormat(Qt.RichText)
            lb.setProperty("on", on)
            for x in (arrow, lb):
                if x is not None:
                    x.show()
            self.units.append((arrow, lb))
        self.updateGeometry()
        self._place(self.width(), True)

    def _fit(self, width):
        """Passt die Kette nicht in eine Zeile, rückt sie zusammen (schmalere Pillen, kleinere Abstände); erst wenn das
        nicht reicht, bricht sie um."""
        for tight in ("", "1", "2"):                         # normal, enger, enger mit kleinerer Schrift
            self.gap = {"": self.GAP, "1": 3, "2": 2}[tight]
            for _a, lb in self.units:
                if (lb.property("tight") or "") != tight:
                    lb.setProperty("tight", tight)
                    lb.style().unpolish(lb)
                    lb.style().polish(lb)
                    self.updateGeometry()                    # Höhe der Karte folgt (eine Zeile statt zwei)
            need = sum(lb.sizeHint().width() + self.gap + (a.sizeHint().width() + self.gap if a is not None else 0)
                       for a, lb in self.units) - self.gap
            if need <= width:
                return

    def _place(self, width, apply):
        if apply:
            self._fit(width)
        x, y, h = 0, 0, 0
        for arrow, lb in self.units:
            lb.ensurePolished()
            sz = lb.sizeHint()
            aw = arrow.sizeHint().width() + self.gap if arrow is not None else 0
            if x > 0 and x + aw + sz.width() > width:
                x, y, h = 0, y + h + self.GAP, 0
            if arrow is not None:
                if apply:
                    arrow.setGeometry(x, y, aw - self.gap, sz.height())
                x += aw
            if apply:
                lb.setGeometry(x, y, min(sz.width(), max(width - x, 1)), sz.height())
            x += sz.width() + self.gap
            h = max(h, sz.height())
        return y + h

    def sizeHint(self):
        return QSize(INNER_W, self._place(self.width() if self.width() > 50 else INNER_W, False))

    def minimumSizeHint(self):
        return QSize(max((lb.sizeHint().width() for _a, lb in self.units), default=0) + 30, self.sizeHint().height())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place(self.width(), True)


def long_tip(b):
    """Gekürzter Text eines Kästchens: seine Langform in den Tooltip."""
    from elucida.app.i18n import long_form
    long = long_form(b.text())
    if long and long not in (b.toolTip() or ""):
        b.setToolTip(long + ("\n" + b.toolTip() if b.toolTip() else ""))


class ChipRow(QWidget):
    """Zeile aus Kästchen mit Text (bis 2026-12-22 Pillen, vom Nutzer verworfen), nebeneinander mit Umbruch am
    Rand. Es sind weiter die QCheckBox-Objekte der Tabs: Zustand, Signale und Sichtbarkeit wie bisher. Ohne
    sichtbaren Chip entfällt die Zeile. Ohne QLayout: die Chips werden selbst gesetzt (ein eigenes Layout hielte
    Qt-eigene Elemente in Python fest, siehe item_at)."""
    GAP, VGAP = 14, 4

    def __init__(self, boxes, parent=None):
        super().__init__(parent)
        self.setObjectName("chips")
        self.boxes = list(boxes)
        for b in self.boxes:
            b.setProperty("chip", True)
            if "margin-left" in (b.styleSheet() or ""):
                b.setStyleSheet("")
            b.setCursor(Qt.PointingHandCursor)
            long_tip(b)
            hidden = b.isHidden()
            b.setParent(self)
            b.setVisible(not hidden)
            b.installEventFilter(self)

    def _place(self, width, apply):
        return _flow(self.boxes, width, apply, self.GAP, self.VGAP)

    def _widest(self):
        return max((b.sizeHint().width() for b in self.boxes if not b.isHidden()), default=0)

    def sizeHint(self):
        # Formulare geben Feldern ihre Wunschgröße: Breite der Wertespalte, Höhe nach dem Umbruch bei dieser Breite
        w = max(VALUE_W, self._widest())
        return QSize(w, self._place(w, False))

    def minimumSizeHint(self):
        return QSize(self._widest(), self.sizeHint().height())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._place(self.width(), True)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.ShowToParent, QEvent.HideToParent):
            self.sync()
        elif t in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseButtonDblClick) \
                and ev.button() == Qt.LeftButton:
            # die ganze Fläche schaltet (Qt nimmt bei Kästchen nur Klicks auf Text und Kästchen an, nicht auf den Rand)
            if t == QEvent.MouseButtonRelease and obj.rect().contains(ev.position().toPoint()):
                obj.click()
            return True
        return False

    def sync(self):
        p = self.parentWidget()
        if p is None:
            return
        self.updateGeometry()
        self._place(self.width(), True)
        vis = any(not b.isHidden() for b in self.boxes)
        form = next((fl for fl in p.findChildren(QFormLayout) if fl.indexOf(self) >= 0), None)
        if form is not None:
            form.setRowVisible(self, vis)
        else:
            self.setVisible(vis)


def _discard(w):
    """Widget entfernen; sofort verbergen, weil das Löschen erst mit der Ereignisschleife geschieht."""
    w.hide()
    w.deleteLater()


def _flabel(text):
    """Beschriftung einer Formularzeile, Farbe wie die übrigen (align_forms lief schon)."""
    lb = QLabel(text)
    lb.setProperty("formlabel", True)
    return lb


def _chips(root):
    """Vorlauf von `tidy`: Zeilen, die nur aus Kästchen bestehen, werden Chips. Unbeschriftete Kästchen einer Karte
    kommen gesammelt in eine Zeile hinter die Felder (vor Tabellen, Texte und Knopfreihen am Kartenende), beschriftete
    Zeilen (Formate) bleiben an ihrem Platz, ebenso Kästchen mit der Eigenschaft `chip_here` (gehört zum Feld direkt
    darüber). Ausnahme je Kästchen: Eigenschaft `nochip`. Beschriftung der Sammelzeile:
    Eigenschaft `chips_label` an der Karte, sonst „Optionen“."""
    from PySide6.QtWidgets import QAbstractScrollArea, QCheckBox
    from elucida.app.i18n import T

    def boxes(it):
        if it is None:
            return None, None
        w, lay = it.widget(), it.layout()
        if isinstance(w, QCheckBox):
            ws = [w]
        elif isinstance(lay, QHBoxLayout):
            ws = [x for x in (item_at(lay, i).widget() for i in range(lay.count())) if x is not None]
        else:
            return None, None
        ok = ws and all(isinstance(x, QCheckBox) and not x.property("nochip") and not x.property("chip") for x in ws)
        return (ws, lay) if ok else (None, None)

    def trailing(fl, r):
        it = item_at(fl, r, QFormLayout.SpanningRole) or item_at(fl, r, QFormLayout.FieldRole)
        if it is None:
            return True
        w, lay = it.widget(), it.layout()
        if w is not None and w.property("below_chips"):       # Feld gehört zu einem Chip der Zeile „Optionen“: bleibt darunter
            return True
        if w is not None:                                     # Tabelle, Text, Knopf, Hinweis, Unterbereich über die ganze Breite
            return isinstance(w, (QAbstractScrollArea, QPushButton)) or (
                item_at(fl, r, QFormLayout.SpanningRole) is not None
                and not isinstance(w, (QAbstractSpinBox, QComboBox, QLineEdit, ChipRow)))
        ws = [x for x in (item_at(lay, i).widget() for i in range(lay.count())) if x is not None] if lay is not None else []
        return bool(ws) and all(isinstance(x, QPushButton) for x in ws)

    for lay in root.findChildren(QHBoxLayout):                # ☑ gesamt [von] – [bis]: Felder zeigen „auto“, kein Kästchen
        ws = [x for x in (item_at(lay, i).widget() for i in range(lay.count())) if x is not None]
        if (len(ws) == 4 and isinstance(ws[0], QCheckBox) and isinstance(ws[1], QAbstractSpinBox)
                and isinstance(ws[2], QLabel) and isinstance(ws[3], QAbstractSpinBox)):
            lay.removeWidget(ws[0])
            AutoRange(ws[0], (ws[1], ws[3]))
    for fl in root.findChildren(QFormLayout):                 # ☑ Schalter [Wert]: ein Feld mit „aus“
        for r in reversed(range(fl.rowCount())):
            it = item_at(fl, r, QFormLayout.SpanningRole) or item_at(fl, r, QFormLayout.FieldRole)
            lay = it.layout() if it is not None else None
            ws = [x for x in (item_at(lay, i).widget() for i in range(lay.count())) if x is not None] \
                if isinstance(lay, QHBoxLayout) else [it.widget()] if it is not None and it.widget() is not None else []
            if not ws or not isinstance(ws[0], QCheckBox) or ws[0].property("off_done"):
                continue
            cb, rest = ws[0], ws[1:]
            if rest and isinstance(rest[0], QLabel) and len(rest) > 1 and isinstance(rest[1], QAbstractSpinBox):
                _discard(rest[0])                         # „Abstand“: steht jetzt als Beschriftung der Zeile
                rest = rest[1:]
            spin = rest[0] if rest and isinstance(rest[0], QAbstractSpinBox) else getattr(cb, "_off_spin", None)
            if spin is None or not all(isinstance(x, QCheckBox) for x in rest[1:]):
                continue
            cb.setProperty("off_done", True)
            label = _flabel(cb.text())
            if rest:                                          # alles in einer Zeile
                for x in ws:
                    lay.removeWidget(x)
                take_row(fl, r)
                shiboken6.delete(lay)
                at = r
            else:                                             # Wert in eigener Zeile (off_spin): Kästchen-Zeile entfällt
                take_row(fl, r)
                at, _ = fl.getWidgetPosition(spin)
                if at < 0:
                    continue
                old, _f = take_row(fl, at)
                if old is not None:
                    _discard(old)
            for x in (cb, spin):
                x.setParent(fl.parentWidget())
            fl.insertRow(at, label, _make_off_spin(cb, spin))
            extra = [x for x in rest[1:]]
            if extra:                                         # z. B. „im Bild zeigen“: gehört zu diesem Feld
                for x in extra:
                    x.setProperty("chip_here", True)
                fl.insertRow(at + 1, extra[0] if len(extra) == 1 else None)
    for fl in root.findChildren(QFormLayout):                 # [Feld] ☐ Zusatz in einer Zeile: Chip unter das Feld;
        for r in reversed(range(fl.rowCount())):              # ☑ Schalter [Auswahlliste]: Liste mit „aus“
            it = item_at(fl, r, QFormLayout.SpanningRole) or item_at(fl, r, QFormLayout.FieldRole)
            lay = it.layout() if it is not None else None
            if not isinstance(lay, QHBoxLayout):
                continue
            ws = [x for x in (item_at(lay, i).widget() for i in range(lay.count())) if x is not None]
            if len(ws) < 2:
                continue
            a, b = ws[0], ws[-1]
            if isinstance(b, QCheckBox) and not b.property("nochip") and not b.property("chip") and all(
                    isinstance(x, (QAbstractSpinBox, QComboBox, QLineEdit, QLabel)) for x in ws[:-1]) and any(
                    not isinstance(x, QLabel) for x in ws[:-1]):
                lay.removeWidget(b)
                b.setProperty("chip_here", True)
                fl.insertRow(r + 1, "", ChipRow([b]))
            elif len(ws) == 2 and isinstance(a, QCheckBox) and isinstance(b, QComboBox) and not a.property("off_done"):
                a.setProperty("off_done", True)
                for x in ws:
                    lay.removeWidget(x)
                lw, _ = take_row(fl, r)
                if lw is not None:
                    _discard(lw)
                shiboken6.delete(lay)
                for x in ws:
                    x.setParent(fl.parentWidget())
                fl.insertRow(r, _flabel(a.text()), _make_off_combo(a, b))
    for box in root.findChildren(QVBoxLayout):                # Kästchen direkt in einer Karte ohne Formular: Chip an ihrem Platz
        i = 0
        while i < box.count():
            x = item_at(box, i).widget()
            if isinstance(x, QCheckBox) and not x.property("nochip") and not x.property("chip") \
                    and not isinstance(x.parentWidget(), ChipRow):
                box.removeWidget(x)
                box.insertWidget(i, ChipRow([x]))
            i += 1
    for fl in root.findChildren(QFormLayout):
        found = []
        for r in range(fl.rowCount()):
            lab = item_at(fl, r, QFormLayout.LabelRole)
            lw = lab.widget() if lab is not None else None
            it = item_at(fl, r, QFormLayout.SpanningRole) or item_at(fl, r, QFormLayout.FieldRole)
            ws, lay = boxes(it)
            if ws:
                found.append((r, ws, lay, lw))
        loose = []
        for r, ws, lay, lw in reversed(found):
            for x in ws if lay is not None else []:
                lay.removeWidget(x)
            taken_label, _ = take_row(fl, r)
            if lay is not None:
                shiboken6.delete(lay)
            if isinstance(lw, QLabel) and lw.text().strip():   # beschriftete Zeile (Formate): an ihrem Platz
                fl.insertRow(r, lw, ChipRow(ws))
            elif any(x.property("chip_here") for x in ws):    # gehört zum Feld darüber: bleibt darunter
                if taken_label is not None:
                    _discard(taken_label)
                fl.insertRow(r, "", ChipRow(ws))
            else:
                loose[:0] = ws
                if taken_label is not None:
                    _discard(taken_label)
        if loose:
            end = fl.rowCount()
            while end > 0 and trailing(fl, end - 1):
                end -= 1
            p, label = fl.parentWidget(), None
            while p is not None and label is None:
                label, p = p.property("chips_label"), p.parentWidget()
            fl.insertRow(end, _flabel(label or T("chips_options")), ChipRow(loose))


def _wide_fields(root):
    """Karten über die ganze Seitenbreite (Bildunterschrift im Reiter „SI-Text“, Eigenschaft `widefields`): Textfelder
    reichen bis zum Kartenrand wie Text und Knopf darunter, nicht nur bis zur Rasterbreite der linken Spalte. Als letzter
    Schritt von tidy, weil _field_edge die Felder bei jedem Durchlauf wieder festsetzt."""
    from PySide6.QtWidgets import QLineEdit, QPlainTextEdit, QSizePolicy, QTextEdit
    for card in [w for w in [root] + root.findChildren(QWidget) if w.property("widefields")]:
        fl = card.layout()
        if not isinstance(fl, QFormLayout):
            continue
        fl.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        for r in range(fl.rowCount()):
            it = item_at(fl, r, QFormLayout.FieldRole)
            w = it.widget() if it is not None else None
            if isinstance(w, (QLineEdit, QComboBox, QPlainTextEdit, QTextEdit)):
                w.setProperty("fieldw", None)
                w.setMinimumWidth(0)
                w.setMaximumWidth(16777215)
                w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)


def set_shown(w, on):
    """setVisible für Elemente, die noch keinen Platz im Fenster haben: Qt zeigte sie sonst kurz als eigenes Fenster (Aufblitzen
    unter Windows). Ohne Elternteil genügt es, nicht ausdrücklich verborgen zu sein, sie erscheinen dann mit ihm."""
    if on and w.parentWidget() is None:
        w.setAttribute(Qt.WA_WState_ExplicitShowHide, False)
    else:
        w.setVisible(on)


class LeanTabs(QTabWidget):
    """Reiter, deren verborgene Reiterzeile (`hide_bar`) auch keine Höhe verlangt: Qt rechnet sie sonst in die Mindestgröße ein,
    auf kleinen Bildschirmen ragte das Fenster dadurch über den Rand."""

    def minimumSizeHint(self):
        s = super().minimumSizeHint()
        return QSize(s.width(), s.height() - self.tabBar().minimumSizeHint().height()) if self.tabBar().isHidden() else s


def hide_bar(tabs):
    """Reiterzeile verbergen (ein eigener Umschalter wählt die Seite). Der Fokus darf dann nicht mehr an sie gehen: Qt reicht
    ihn sonst an die unsichtbare Leiste weiter und die Tab-Taste bleibt dort hängen."""
    tabs.tabBar().hide()
    tabs.setFocusPolicy(Qt.NoFocus)
    tabs.tabBar().setFocusPolicy(Qt.NoFocus)


def _focus_stop(w):
    """Halt der Tab-Taste, auch ein Knopf oder Zahlenfeld, das es gerade nicht ist (nicht gewählter Teil eines Umschalters, „Auto“)."""
    return w.focusPolicy() != Qt.NoFocus or (isinstance(w, (QAbstractButton, QAbstractSpinBox)) and w.focusProxy() is None
                                             and not w.objectName().startswith("qt_"))


def _link_focus(fields):
    """Felder in dieser Folge hintereinander; Qt übergeht dabei, was gerade kein Halt ist, deshalb gilt es kurz als einer."""
    off = [w for w in fields if w.focusPolicy() == Qt.NoFocus]
    for w in off:
        w.setFocusPolicy(Qt.TabFocus)
    for a, b in zip(fields, fields[1:]):
        QWidget.setTabOrder(a, b)
    for w in off:
        w.setFocusPolicy(Qt.NoFocus)


def focus_order(window, *parts):
    """Die Tab-Taste geht durch `parts` in dieser Folge (ein Teil kann in einem anderen liegen), das erste Feld bleibt, wo es ist:
    sonst gilt die Folge, in der die Teile eingehängt wurden."""
    rank, mine, w = {p: i for i, p in enumerate(parts)}, [[] for _ in parts], window.nextInFocusChain()
    while w is not None and w is not window:
        if _focus_stop(w):
            p = w
            while p is not None and p is not window and p not in rank:
                p = p.parentWidget()
            if p in rank:
                mine[rank[p]].append(w)
        w = w.nextInFocusChain()
    _link_focus([w for ws in mine for w in ws])


def focus_before(part, *new):
    """Felder in `new` (eben erst gebaut) vor das erste Feld von `part` setzen. Geht nur von dort zurück: die Folge des ganzen
    Fensters hat bei offenen Tabs ~17 000 Widgets (50 ms)."""
    win = part.window()                                       # die Liste eines Auswahlfelds ist ein eigenes Fenster
    fields = [w for x in new for w in [x] + x.findChildren(QWidget) if _focus_stop(w) and w.window() is win]
    first = next((w for w in part.findChildren(QWidget) if _focus_stop(w)), None)
    if first is None or not fields:
        return
    mine, prev = set(fields), first.previousInFocusChain()
    while prev is not first and (prev in mine or not _focus_stop(prev)):
        prev = prev.previousInFocusChain()
    if prev is not first:
        _link_focus([prev] + fields)


def keyboard(root):
    """Die Tab-Taste verlässt jedes Feld: Tabellen mit den Pfeiltasten durchlaufen (Eingabetabellen: `EntryTable`), in
    mehrzeiligen Textfeldern ist Tab kein Zeichen."""
    from elucida.app.i18n import T
    for v in root.findChildren(QAbstractItemView):
        if not isinstance(v, EntryTable) and v.tabKeyNavigation():
            v.setTabKeyNavigation(False)
        if not isinstance(v, EntryTable):
            v.setAccessibleName(v.accessibleName() or _near_title(v) or T("acc_table"))
    for e in root.findChildren(QLineEdit) + root.findChildren(QComboBox):     # Feld ohne Beschriftung daneben: sein Platzhalter
        text = (e.placeholderText() or e.toolTip().split("\n")[0]).strip()
        if text and not e.accessibleName() and not isinstance(e.parentWidget(), (QAbstractSpinBox, QComboBox)):
            i = QAccessible.queryAccessibleInterface(e)
            if i is not None and not i.text(QAccessible.Name).strip():
                e.setAccessibleName(text)
    for sa in root.findChildren(QScrollArea):                 # kein leerer Halt: Elemente mit Fokus rollen sich selbst ins Bild
        if any(x.focusPolicy() & Qt.TabFocus for x in sa.widget().findChildren(QWidget)) if sa.widget() is not None else True:
            sa.setFocusPolicy(Qt.NoFocus)
        else:                                                 # nur Text: bleibt ein Halt, sonst rollte er nur mit der Maus
            sa.setAccessibleName(sa.accessibleName() or _near_title(sa) or T("acc_text"))
    for e in root.findChildren(QTextEdit) + root.findChildren(QPlainTextEdit):
        e.setTabChangesFocus(True)
        e.setAccessibleName(e.accessibleName() or _near_title(e) or T("acc_text"))


def grow(ed, lo, hi=None):
    """Mehrzeiliges Feld wächst mit seinem Text: mindestens lo, höchstens hi Pixel hoch (None: beliebig), danach rollt es."""
    from PySide6.QtCore import QTimer

    def fit(*_):
        doc, plain = ed.document(), isinstance(ed, QPlainTextEdit)
        n = doc.size().height() * (ed.fontMetrics().lineSpacing() if plain else 1) + (2 * doc.documentMargin() if plain else 0)
        h = max(ed.grow_lo, int(n) + 13)
        h = h if hi is None else min(h, hi)
        if h != ed.height() or ed.minimumHeight() != h:
            ed.setFixedHeight(h)
            if ed.isVisible():
                from elucida.app import panel as P
                QTimer.singleShot(0, ed, lambda: P.refit(ed))
    first = not hasattr(ed, "grow_lo")
    ed.grow_lo = lo
    ed.setFixedHeight(lo)
    if first:
        ed.document().documentLayout().documentSizeChanged.connect(fit)
    fit()


def _in_rows(ws, at):
    """Widgets wie gelesen: von oben nach unten, nebeneinander Liegendes von links nach rechts."""
    left, out = sorted(ws, key=lambda w: (at(w).y(), at(w).x())), []
    while left:
        a = at(left[0])
        row = [w for w in left if w is left[0] or min(at(w).bottom(), a.bottom()) - max(at(w).y(), a.y()) >= min(at(w).height(), a.height()) / 2]
        out += sorted(row, key=lambda w: at(w).x())
        left = [w for w in left if w not in row]
    return out


def tab_stops(root):
    """Halte der Tab-Taste in Leserichtung, aus der Lage der Behälter: gilt auch für Zeilen, die erst später entstehen (Qt hängt
    sie sonst hinten an)."""
    every = QGuiApplication.styleHints().tabFocusBehavior() == Qt.TabFocusAllControls
    want, out = Qt.TabFocus if every else Qt.StrongFocus, []

    def walk(w):
        web = w.metaObject().className().startswith("QWebEngineView")
        # Webseite erst, wenn sie ihr eigenes Eingabefeld hat (geladen): vorher stürzt setFocus unter Linux ab
        if (w.focusPolicy() & want) == want and w.isEnabled() and web == (w.focusProxy() is not None) and w.width() > 1 and w.height() > 1:
            out.append(w)
        if web or isinstance(w, (QAbstractSpinBox, QComboBox)):
            return
        kids = [x for x in w.children() if isinstance(x, QWidget) and x.isVisible() and not x.isWindow()]
        for x in _in_rows(kids, QWidget.geometry) if len(kids) > 1 else kids:
            walk(x)
    walk(root)
    return out


def next_stop(win, forward):
    """Fokus auf den nächsten bzw. vorigen Halt des Fensters, ringsum. -> ob es einen gibt"""
    stops, w = [x for x in tab_stops(win) if x is not win], win.focusWidget()
    if not stops:
        return False
    i = None
    while w is not None and w is not win and i is None:
        i = stops.index(w) if w in stops else None
        w = w.parentWidget()
    x = stops[(0 if forward else -1) if i is None else (i + (1 if forward else -1)) % len(stops)]
    win.setAttribute(Qt.WA_KeyboardFocusChange)
    x.setFocus(Qt.TabFocusReason if forward else Qt.BacktabFocusReason)
    p = x.parentWidget()
    while p is not None:                                      # ins Bild rollen, auch wenn der Fokus von außen kommt
        if isinstance(p, QScrollArea) and p.widget() is not None and p.widget().isAncestorOf(x):
            p.ensureWidgetVisible(x, 12, 24)
        p = p.parentWidget()
    return True


def announce(w, text):
    """Bildschirmleser sagt den Text an (Meldungen, Fehler), ohne dass der Fokus wandert."""
    if text and QAccessible.isActive():
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(w, text))


def calm():
    """Weniger Bewegung im System eingestellt? (Offscreen nein: der Selbsttest hängt nicht am Rechner)"""
    if QGuiApplication.platformName() == "offscreen":
        return False
    hints = QGuiApplication.styleHints()                     # festhalten: ihm gehört das Ergebnis von `accessibility`
    return hints.accessibility().motionPreference() == Qt.MotionPreference.ReducedMotion


def _near_title(w):
    """Titel der Karte, in der ein Feld steht (Zugangsname), sonst ''."""
    while (w := w.parentWidget()) is not None:
        if isinstance(w, QGroupBox) and w.title():
            return w.title()
        if w.objectName() == "card" and w.findChild(QLabel, "cardTitle") is not None:
            return w.findChild(QLabel, "cardTitle").text()
    return ""


class FocusRing(QWidget):
    """Ein Fokusring für alle Bedienelemente: 2 px mit Abstand um das Element (auch um blaue Knöpfe zu sehen). Nur wenn der Fokus
    über die Tastatur kam: nach einem Mausklick ändert sich nichts am Aussehen. Er liegt über der Seite und ändert kein Layout.
    Elternteil ist der gerollte Inhalt bzw. das Fenster, sonst schnitte die Zeile den Ring ab; wo auch dort kein Platz ist
    (Reihe der Messungen), steht er innen."""
    GAP = 4                                                   # Abstand der Außenkante vom Element

    @staticmethod
    def watch(app):
        app.focusChanged.connect(FocusRing.moved)

    @staticmethod
    def moved(_old, new):
        app = QApplication.instance()
        ring = getattr(app, "_focus_ring", None)
        if ring is not None and not shiboken6.isValid(ring):  # mit seiner Seite gelöscht
            ring = app._focus_ring = None
        if new is not None and QGuiApplication.mouseButtons() != Qt.NoButton:
            new.window().setAttribute(Qt.WA_KeyboardFocusChange, False)
        if new is None or not new.window().testAttribute(Qt.WA_KeyboardFocusChange) or new.isWindow() \
                or new.window().windowType() == Qt.Popup or type(new).__name__.startswith(("QWebEngine", "RenderWidget", "QQuick")):
            return ring.follow(None) if ring is not None else None
        if ring is None:
            ring = app._focus_ring = FocusRing()
        ring.follow(new)

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(Qt.NoFocus)
        self.w, self.chain, self.radius = None, [], 8
        self.hide()

    def follow(self, w):
        for x in self.chain:
            if shiboken6.isValid(x):
                x.removeEventFilter(self)
        self.w, self.chain = w, []
        if w is None:
            return self.hide()
        self.radius = getattr(w, "focus_radius", 6 if isinstance(w, (QCheckBox, QRadioButton)) else 8)
        p = w
        while True:
            self.chain.append(p)
            p, was = p.parentWidget(), p
            if p.isWindow() or (isinstance(p.parentWidget(), QScrollArea) and p.parentWidget().widget() is was):
                p = p if p.isWindow() else was if was is not w else p
                break
        if self.parentWidget() is not p:
            self.setParent(p)
        for x in self.chain:
            x.installEventFilter(self)
        self.place()

    def place(self):
        if self.w is None or not shiboken6.isValid(self.w) or not self.w.isVisible():
            return self.hide()
        r = QRect(self.w.mapTo(self.parentWidget(), QPoint(0, 0)), self.w.size())
        self.setGeometry(r.adjusted(-self.GAP, -self.GAP, self.GAP, self.GAP))
        self.show()
        self.raise_()
        self.update()

    def eventFilter(self, _obj, ev):
        if ev.type() in (QEvent.Move, QEvent.Resize, QEvent.Show, QEvent.Hide):
            self.place()
        return False

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(colors()["focus"]), 2))
        inner = self.visibleRegion().boundingRect() != self.rect()
        d, k = (self.GAP + 1, -1) if inner else (1, self.GAP - 1)
        rad = min(self.radius + k, (self.height() - 2 * d) / 2)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(d, d, -d, -d), rad, rad)


class EntryTable(QTableWidget):
    """Tabelle zum Ausfüllen: Tab geht von Zelle zu Zelle und nach der letzten (Umschalt+Tab: vor der ersten) weiter zum
    nächsten Feld, auch aus einer offenen Eingabe heraus."""

    def _last(self, next_):
        """Steht die gewählte Zelle am Ende (bzw. Anfang) der sichtbaren Zellen?"""
        hh, vh, i = self.horizontalHeader(), self.verticalHeader(), self.currentIndex()
        cols = [c for c in range(self.columnCount()) if not self.isColumnHidden(c)]
        rows = [r for r in range(self.rowCount()) if not self.isRowHidden(r)]
        if not i.isValid() or not cols or not rows:
            return not cols or not rows or not next_
        end = max if next_ else min
        return i.row() == end(rows, key=vh.visualIndex) and i.column() == end(cols, key=hh.visualIndex)

    def focusNextPrevChild(self, next_):
        inner = self.focusWidget()                           # Knopf in einer Zelle: weiter zum nächsten Element, nicht zur Zelle
        if not self._last(next_) and inner in (None, self, self.viewport()):
            return super().focusNextPrevChild(next_)
        self.setTabKeyNavigation(False)
        try:
            return super().focusNextPrevChild(next_)
        finally:
            self.setTabKeyNavigation(True)

    def closeEditor(self, editor, hint):
        from PySide6.QtWidgets import QAbstractItemDelegate as D
        step = {D.EndEditHint.EditNextItem: True, D.EndEditHint.EditPreviousItem: False}.get(hint)
        if step is None or not self._last(step):
            return super().closeEditor(editor, hint)
        super().closeEditor(editor, D.EndEditHint.NoHint)
        self.focusNextPrevChild(step)


def stays_hidden(w):
    """Behälter, der vorerst (Thema der Karte) oder immer (frühere Spalte) verborgen ist, vor dem Füllen aufrufen: er ist leer
    schon gestaltet, damit endet hier der Abstieg, mit dem Qt beim ersten Zeigen alle Kinder gestaltet (~0,5 ms je Widget)."""
    w.hide()
    w.ensurePolished()


def unpolished(w):
    """Nach dem Füllen eines verborgenen Behälters: jedes neue Widget hat bei Qt seine Gestaltung bestellt, auch verborgen. Die
    Bestellungen entfallen; was später gezeigt wird, gestaltet Qt dabei von selbst."""
    for x in w.findChildren(QWidget):
        QCoreApplication.removePostedEvents(x, QEvent.PolishRequest)


def tidy(root):
    """Linke Spalte ruhiger: Zeilenabstand 8 px, einzelne Knöpfe in Formularen in natürlicher Breite statt als
    Balken über die ganze Karte, reine Symbol-Knöpfe (↑/↓) quadratisch. Vor dem Bestimmen der Spaltenbreite aufrufen."""
    keyboard(root)
    if root.property("tidied"):                              # neue Oberfläche (tabs/panel_tab.py): ordnet ihre Felder selbst
        return
    from PySide6.QtWidgets import QGroupBox
    guard_fields(root)
    _chips(root)
    special_resets(root)                                      # nach _chips: die „aus“-Felder entstehen dort
    guard_fields(root)                                        # … und brauchen Einzug/Mausrad-Schutz wie alle Felder
    # (ohne das klebte die Zahl eines erst hier erzeugten Felds am linken Rand: Vergleich, „Gestapelt“)
    top = root.layout()
    if isinstance(top, QVBoxLayout):                          # Spalte: gleicher Rand und Abstand zwischen Karten
        top.setContentsMargins(COL_PAD, COL_PAD, 0, COL_PAD)   # rechts: Bildlaufleiste (ColumnFit), zusammen COL_PAD
        top.setSpacing(10)
    rule_titles(root)
    for g in root.findChildren(QGroupBox):                    # Karten: gleicher Innenrand (oben sitzt der Titel)
        if g.layout() is not None and not g.property("flat") and not any(isinstance(f, Fold) and f.group is g for f in g.children()):
            g.layout().setContentsMargins(*((12, 12, 12, 12) if g.objectName() == "resultCard" else CARD_MARGINS))
        if isinstance(g.layout(), QVBoxLayout) and g.objectName() != "resultCard":
            g.layout().setSpacing(ROW_GAP)                    # Knopfreihe, Liste, Hinweis: derselbe Abstand wie Formularzeilen
    for v_ in root.findChildren(QVBoxLayout):                 # geschachtelte Spalten in Karten ebenso
        if isinstance(v_.parentWidget(), QGroupBox) and v_.parentWidget().objectName() != "resultCard" and v_.spacing() != 0:
            v_.setSpacing(ROW_GAP)
    for fl in root.findChildren(QFormLayout):
        fl.setVerticalSpacing(ROW_GAP)
        fl.setHorizontalSpacing(FORM_GAP)
        for r in range(fl.rowCount()):
            it = item_at(fl, r, QFormLayout.SpanningRole)
            if it is not None and isinstance(it.widget(), QPushButton):
                it.widget().setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
    from elucida.app.i18n import T
    for lay in root.findChildren(QHBoxLayout):                # Listenknöpfe in allen Tabs gleich wie list_button:
        ws = [item_at(lay, i).widget() for i in range(lay.count())]   # Plus, Pfeile als Symbol, Papierkorb
        ws = [x for x in ws if x is not None]
        if not all(isinstance(x, QPushButton) for x in ws) or not any(x.text() == T("remove") for x in ws):
            continue                                          # nur reine Knopfreihen über Listen, keine Dateizeilen
        if any(x.text() in ("↑", "↓") or (not x.text() and not x.icon().isNull()) for x in ws) and not lay.property("grid"):
            _strip_stretch(lay)                               # mit Pfeilen: Textknöpfe teilen sich die Breite, Pfeile quadratisch
            lay.setSpacing(8)
            for x in ws:
                if x.text() not in ("", "↑", "↓"):
                    x.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                    lay.setStretchFactor(x, 1)
        ws = [x for x in ws if x.icon().isNull()]
        for x in ws:
            if x.text() in ("↑", "↓"):
                key = "move_up" if x.text() == "↑" else "move_down"
                x.setText("")
                x.setIcon(icon(key, lone=True))
                x.setToolTip(x.toolTip() or T(key))
            elif x.text() == T("remove"):
                x.setIcon(icon("trash"))
            elif x.text().rstrip().endswith(("…", "...")):
                x.setIcon(icon("add"))
    for b in root.findChildren(QPushButton):
        if not b.text() and not b.icon().isNull():
            b.setFixedWidth(34)
    for x in root.findChildren(QAbstractSpinBox) + root.findChildren(QComboBox):
        x.setFocusPolicy(Qt.StrongFocus)                        # siehe _WheelGuard
    # Raster je Karte: alle Zahlenfelder gleich breit (FIELD_W), zweite Werte einer Zeile („[5] Ränder [5 %]“) in einer
    # gemeinsamen Spalte (Beschriftungen davor je Formular gleich breit), Text/Listen bis zum rechten Rand.
    from PySide6.QtWidgets import QCheckBox
    for sp in root.findChildren(QAbstractSpinBox):
        if type(sp.property("fieldw")) is int:                # schon im Raster (zweiter Aufruf von tidy): bleibt
            continue
        sp.setProperty("fieldw", True)                       # _WheelGuard setzt die Breite nach dem Stylesheet erneut
        sp.setFixedWidth(FIELD_W)
    # Auswahllisten dürfen schmaler sein als ihr längster Eintrag (Text wird gekürzt, die aufgeklappte Liste zeigt alles):
    # sonst bestimmt der längste Eintrag die Spaltenbreite – unter Windows (breitere Schrift) bis 470 px, Abbildung −35 %
    for cb in root.findChildren(QComboBox):
        cb.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        cb.setMinimumContentsLength(10)
    for fl in root.findChildren(QFormLayout):
        inner = []                                           # Beschriftungen zwischen zwei Werten
        for r in range(fl.rowCount()):
            it = item_at(fl, r, QFormLayout.FieldRole) or item_at(fl, r, QFormLayout.SpanningRole)
            lay = it.layout() if it is not None else None
            if not isinstance(lay, QHBoxLayout):
                continue
            ws = [item_at(lay, i).widget() for i in range(lay.count()) if item_at(lay, i).widget() is not None]
            if not any(isinstance(x, QAbstractSpinBox) for x in ws):
                continue
            for i, x in enumerate(ws):
                if 0 < i < len(ws) - 1 and isinstance(x, QLabel) and len(x.text().strip()) > 2:
                    inner.append((x, ws[i + 1]))
                    if isinstance(ws[i - 1], QComboBox):     # „[keine ▾] g_lit [2,0055]“: Auswahl so breit wie ein Wert
                        ws[i - 1].setProperty("fieldw", True)
                        ws[i - 1].setFixedWidth(FIELD_W)
        if inner:
            wmax = max(x.sizeHint().width() for x, _ in inner)
            for x, nxt in inner:
                grow = wmax - x.maximumWidth()                # fest gesetzte (_pairs), schmalere Beschriftung: das Feld
                x.setMinimumWidth(wmax)                       # dahinter gibt die Differenz ab, sonst ragt die Zeile über
                if 0 < grow < wmax and nxt.property("fieldw") and nxt.minimumWidth() == nxt.maximumWidth():   # die Kante
                    x.setMaximumWidth(wmax)
                    _cell(nxt, nxt.maximumWidth() - grow)
        # „☑ Basislinie [0,15 V]“ (Zeile über die ganze Breite): Häkchen so breit wie die Beschriftungsspalte, damit
        # der Wert in der Wertespalte steht
        labels = [item_at(fl, r, QFormLayout.LabelRole).widget() for r in range(fl.rowCount())
                  if item_at(fl, r, QFormLayout.LabelRole) is not None]
        lab_w = max((lb.minimumWidth() or lb.sizeHint().width() for lb in labels if lb is not None), default=0)
        for r in range(fl.rowCount()):
            it = item_at(fl, r, QFormLayout.SpanningRole)
            lay = it.layout() if it is not None else None
            if not isinstance(lay, QHBoxLayout) or not lab_w or lay.count() < 2:
                continue
            first, second = item_at(lay, 0).widget(), item_at(lay, 1).widget()
            if isinstance(first, QCheckBox) and isinstance(second, QAbstractSpinBox):
                lay.setSpacing(8)                             # -1 (Stil-Standard) verschob den Wert um 1 px
                first.setMinimumWidth(LABEL_W + fl.horizontalSpacing() - lay.spacing())
                if lay.count() > 2 and not lay.property("grid"):   # drittes Element in Feld B
                    lay.setProperty("grid", True)
                    lay.insertSpacing(2, GAP_W - lay.spacing())
        # Beschriftung so hoch wie ihr Feld, Text darin mittig: Qt setzt Beschriftungen sonst mit einem festen Versatz,
        # der bei den höheren Feldern 2–3 px zu hoch liegt
        for r in range(fl.rowCount()):
            li, fi = item_at(fl, r, QFormLayout.LabelRole), item_at(fl, r, QFormLayout.FieldRole)
            if li is None or fi is None or not isinstance(li.widget(), QLabel):
                continue
            fw = fi.widget()
            parts = [fw] if fw is not None else [item_at(fi.layout(), i).widget() for i in range(fi.layout().count())]
            parts = [x for x in parts if x is not None]
            for x in parts:
                x.ensurePolished()
            h = max((x.sizeHint().height() for x in parts), default=0)
            if 0 < h <= 48:                                   # Tabellen/Textfelder: Beschriftung bleibt oben
                li.widget().setMinimumHeight(h)
                li.widget().setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        # Häkchen-Zeilen in die Wertespalte einrücken: alle Bedienelemente beginnen an derselben Kante
        # (nur wenn die Zeile eingerückt in die vorhandene Breite passt – die Spalte darf nicht breiter werden, sonst
        # schrumpft die Abbildung; gemessen −7 % im X-Ray-Tab bei der langen Häkchen-Zeile)
        if lab_w and CHECKS_IN_FIELD_COLUMN:
            indent = LABEL_W + fl.horizontalSpacing()          # dieselbe Kante wie alle Felder (feste Beschriftungsspalte)
            room = INNER_W                                     # ganze Kartenbreite innen
            for r in range(fl.rowCount()):
                it = item_at(fl, r, QFormLayout.SpanningRole)
                if it is None:
                    continue
                if isinstance(it.widget(), QCheckBox):
                    if it.widget().sizeHint().width() + indent <= room:
                        it.widget().setStyleSheet(f"QCheckBox {{ margin-left: {indent}px; }}")
                elif isinstance(it.layout(), QHBoxLayout) and it.layout().count() > 1:
                    lay = it.layout()
                    first, second = item_at(lay, 0).widget(), item_at(lay, 1).widget()
                    if (isinstance(first, QCheckBox) and not isinstance(second, QAbstractSpinBox)
                            and lay.sizeHint().width() + indent <= room):
                        lay.setContentsMargins(indent, 0, 0, 0)
    _field_edge(root)
    _check_edge(root)
    field_heights(root)
    from PySide6.QtWidgets import QListWidget
    for lst in root.findChildren(QListWidget):               # verbliebene Listen (DFT: IRC, NICS-Dateien): Zeilen wie in
        if not isinstance(lst.itemDelegate(), _CellDelegate):   # den Tabellen (Höhe, Linie, mittig)
            lst.setItemDelegate(_ListDelegate(lst))
    for t in root.findChildren(QTableWidget):                # Zellen und Kästchen mittig (alle Tabellen)
        if not isinstance(t.itemDelegate(), _CellDelegate):
            t.setItemDelegate(_CellDelegate(t))
        if not t.property("narrowcols"):                      # (Tabellen mit einem schmalen Streifen als Spalte ausgenommen)
            t.horizontalHeader().setMinimumSectionSize(44)    # Luft um die Häkchen, in allen Tabellen gleich
        t.setShowGrid(False)                                  # Zeilenlinien zeichnet _CellDelegate
        t.setWordWrap(False)                                  # eine Zeile je Eintrag: zu lange Texte enden mit „…“
        rich_header(t)                                        # Köpfe mit Formelzeichen (Eₚₐ [V], R²) wie im Satz
        check_columns(t)
        t.verticalHeader().setDefaultSectionSize(CHECK_ROW_H)
    _choose_rows(root)
    _first_text(root)
    sci_widgets(root)                                         # auch in Knöpfen, Chips und Auswahllisten
    _wide_fields(root)
    for fl in root.findChildren(QFormLayout):                 # Beschriftungen aller Formulare gedämpft (überall gleich)
        for r in range(fl.rowCount()):
            it = item_at(fl, r, QFormLayout.LabelRole)
            lb = it.widget() if it is not None else None
            if isinstance(lb, QLabel) and not lb.property("formlabel"):
                lb.setProperty("formlabel", True)
                lb.style().unpolish(lb)
                lb.style().polish(lb)
    for lb in root.findChildren(QLabel):                      # Beschriftungen: Größen kursiv, Indizes tief
        if lb.objectName() not in ("chainStep", "chainArrow", "kpi", "cardTitle") and not lb.property("plaintext"):
            sci_label(lb)
    for h in root.findChildren(HintLabel):                    # leere Hinweise ohne Zeile
        h.sync()
    from PySide6.QtWidgets import QGroupBox as _GB
    for lb in root.findChildren(QLabel):                      # Erklärtexte mittig (Nutzerwunsch), auch verborgene
        if lb.property("plaintext"):                          # Text zum Lesen und Kopieren (SI-Text): linksbündig
            continue
        if isinstance(lb, HintLabel):
            lb.setProperty("centered", True)
            lb.sync_align()
        elif lb.objectName() == "cardHint" or HINT_CSS in (lb.styleSheet() or ""):
            lb.setAlignment(Qt.AlignHCenter | Qt.AlignVCenter)
    for lay in root.findChildren(QHBoxLayout):                # Knopfreihen in Karten: gleich breit über die Karte
        pw = lay.parentWidget()
        ws = [item_at(lay, i).widget() for i in range(lay.count()) if item_at(lay, i).widget() is not None]
        if (isinstance(pw, _GB) and pw.objectName() != "resultCard"       # Ergebnisseite: Knöpfe rechts, natürliche Breite
                and 2 <= len(ws) <= 4 and all(isinstance(x, QPushButton) and x.text() for x in ws)
                and not any(x.property("accent") for x in ws) and not lay.property("grid")):
            _strip_stretch(lay)
            for x in ws:
                x.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
                lay.setStretchFactor(x, 1)
    for lay in root.findChildren(QHBoxLayout):
        items = [item_at(lay, i) for i in range(lay.count())]
        if not lay.property("grid") and any(isinstance(it.widget(), (QLabel, QCheckBox)) for it in items[1:]):   # Beschriftung nicht ankleben
            lay.setSpacing(max(lay.spacing(), 8))
        ws = [it.widget() for it in items if it.widget() is not None]
        # nur feste Elemente: links zusammenhalten statt über die Breite verteilen
        if (ws and any(isinstance(x, QAbstractSpinBox) for x in ws) and not any(it.spacerItem() for it in items)
                and all(isinstance(x, (QAbstractSpinBox, QLabel, QCheckBox))
                        or (isinstance(x, QComboBox) and x.maximumWidth() == FIELD_W) for x in ws)):
            lay.addStretch(1)


class _WheelGuard(QObject):
    """Mausrad über Zahlenfeldern und Auswahllisten in einer scrollbaren Spalte: ohne Fokus scrollt die Spalte weiter,
    statt beim Darüberfahren den Wert zu verstellen. Erst nach Anklicken (Fokus) ändert das Mausrad den Wert.
    Dazu einheitliche Dialogränder (16 px wie die Karten). Einmal für die ganze Anwendung (apply)."""

    def eventFilter(self, obj, ev):
        t, done = ev.type(), False
        if t in (QEvent.StyleChange, QEvent.Polish) and obj.property("fieldh"):   # tidy vor dem Einhängen (ε-Tab, Vergleich):
            if t == QEvent.Polish:                              # das Stylesheet setzt beim Umhängen und beim ersten Zeigen
                done = True                                     # min-height neu, Felder wurden 28–30 px. Polish wirkt erst
                obj.event(ev)                                   # nach dem Filter: hier zustellen, dann die Höhe setzen
            obj.setFixedHeight(CONTROL_H)
        if t == QEvent.Polish and isinstance(obj, (QAbstractSpinBox, QComboBox)):
            obj.setFocusPolicy(Qt.StrongFocus)                  # Mausrad gibt keinen Fokus (Qt-Standard: doch)
            if isinstance(obj, QAbstractSpinBox) and not obj.property("mid"):   # linksbündig wie Text- und Auswahlfelder
                obj.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                obj.lineEdit().setTextMargins(11, 0, 0, 0)      # Stylesheet-Padding gilt nicht für das innere Feld
            fw = obj.property("fieldw")
            if fw:                                              # Rasterbreite nach dem Stylesheet erneut festsetzen
                obj.setFixedWidth(fw if isinstance(fw, int) and not isinstance(fw, bool) else FIELD_W)
        elif (t == QEvent.Polish and isinstance(obj, QDialog) and not isinstance(obj, (QMessageBox, QFileDialog))
              and obj.layout() is not None):
            obj.layout().setContentsMargins(16, 16, 16, 16)
            for fl in obj.findChildren(QFormLayout):            # Zeilenabstände wie in den Spalten (gleichmäßig, Nutzerwunsch)
                fl.setVerticalSpacing(ROW_GAP)
                fl.setHorizontalSpacing(FORM_GAP)
        elif t == QEvent.Wheel and self._inner_scroll(obj, ev):
            return True
        elif t == QEvent.Wheel and isinstance(obj, (QAbstractSpinBox, QComboBox)) and not obj.hasFocus():
            p = obj.parentWidget()
            while p is not None and not isinstance(p, QScrollArea):
                p = p.parentWidget()
            if p is not None:
                QApplication.sendEvent(p.verticalScrollBar(), ev)
                return True
        return done


def _inner_scroll(self, obj, ev):
    """Mausrad über einer Tabelle, Liste oder einem Textfeld in einer scrollbaren Spalte: das Feld scrollt, und an seinem
    Ende bleibt die Spalte stehen (Nutzerwunsch 2026-11-11; Qt reicht das Rad sonst an die Spalte weiter). Felder ohne
    eigene Bildlaufleiste lassen die Spalte wie bisher scrollen."""
    from PySide6.QtWidgets import QAbstractScrollArea
    area = obj.parentWidget() if isinstance(obj, QWidget) else None
    if not isinstance(area, QAbstractScrollArea) or isinstance(area, QScrollArea) or area.viewport() is not obj:
        return False
    bar = area.verticalScrollBar() if abs(ev.angleDelta().y()) >= abs(ev.angleDelta().x()) else area.horizontalScrollBar()
    if bar.maximum() <= bar.minimum():
        return False
    p = area.parentWidget()
    while p is not None and not isinstance(p, QScrollArea):
        p = p.parentWidget()
    if p is None:
        return False
    QApplication.sendEvent(bar, ev)
    return True


_WheelGuard._inner_scroll = _inner_scroll


class _DisabledHint(QObject):
    """Karte, die ohne Auswahl ausgegraut wäre: stattdessen ausblenden und einen Satz zeigen, was zu tun ist."""

    def __init__(self, group, text):
        super().__init__(group)
        self.group = group
        self.label = QLabel(text, objectName="cardHint", wordWrap=True)
        lay = group.parentWidget().layout()
        lay.insertWidget(lay.indexOf(group), self.label)
        group.installEventFilter(self)
        self.update()

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.EnabledChange:
            self.update()
        return False

    def update(self):
        off = self.group.testAttribute(Qt.WA_ForceDisabled)          # selbst abgeschaltet, nicht über den Tab
        self.group.setVisible(not off)
        self.label.setVisible(off)


def hint_when_disabled(group, text):
    return _DisabledHint(group, text)


class DashedFrame(QWidget):
    """Gestrichelter Rahmen mit runden Ecken über einem Widget (Ablageflächen, „Neue Verbindung“): selbst gezeichnet,
    weil Qt-Stylesheets gestrichelte runde Ränder an Ecken und Kanten unregelmäßig zeichnen (Windows, Bericht pre-1.5.0).
    Farbe `color` aus COLORS beim Zeichnen: folgt dem Designwechsel."""

    def __init__(self, host, radius, color="border_strong", width=1):
        super().__init__(host)
        self.radius, self.color, self.pen_w = radius, color, width
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        host.installEventFilter(self)
        self.setGeometry(host.rect())

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Resize:
            self.setGeometry(obj.rect())
            self.raise_()
        return False

    def paintEvent(self, _ev):
        from PySide6.QtGui import QPen
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(colors()[self.color]), self.pen_w)
        pen.setDashPattern([4, 3])
        p.setPen(pen)
        h = self.pen_w / 2
        p.drawRoundedRect(QRectF(self.rect()).adjusted(h, h, -h, -h), self.radius, self.radius)


class ColumnFit(QObject):
    """Linke Spalte fest COLUMN_W breit (alle Tabs gleich, Trennlinie nicht verschiebbar, Nutzerwunsch); breiter nur,
    wenn der Inhalt sonst abgeschnitten würde – nie waagerecht scrollen, der Rest geht an die Abbildung. Beobachtet den
    Inhalt (Stylesheet, aufgeklappte Karten, eingeblendete Zeilen, Sprache)."""

    def __init__(self, content, scroll, bar, column, splitter):
        super().__init__(column)
        self.content, self.scroll, self.bar, self.column, self.split = content, scroll, bar, column, splitter
        self.floor, self._pending = COLUMN_W, False
        content.installEventFilter(self)
        column.installEventFilter(self)
        splitter.handle(1).setEnabled(False)
        splitter.handle(1).setCursor(Qt.ArrowCursor)
        splitter.setHandleWidth(1)                            # Trennlinie zwischen Eingaben und Ergebnis (Entwurf)
        splitter.setObjectName("tabSplit")
        self.fit()

    def needed(self):
        gutter = self.scroll.verticalScrollBar().sizeHint().width() + 4
        w = max(self.floor - gutter, self.content.minimumSizeHint().width(),
                (self.bar.minimumSizeHint().width() - gutter) if self.bar is not None else 0)
        return w + gutter

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.LayoutRequest, QEvent.Show, QEvent.FontChange, QEvent.StyleChange) and not self._pending:
            self._pending = True
            from PySide6.QtCore import QTimer
            QTimer.singleShot(0, self, self.fit)                # Kontext: verfällt mit der Spalte
        return False

    def alive(self):
        """Nach einem Neuaufbau der Tabs (Projekt öffnen, Sprache) können Spalte/Inhalt schon gelöscht sein."""
        return all(shiboken6.isValid(o) for o in (self, self.content, self.scroll, self.column, self.split)
                   if o is not None) and (self.bar is None or shiboken6.isValid(self.bar))

    def fit(self):
        self._pending = False
        if not self.alive():
            return
        need = self.needed()
        self.column.setFixedWidth(need)
        # Inhalt immer gleich breit: mit und ohne Bildlaufleiste steht die rechte Kante in allen Tabs gleich (Nutzerwunsch)
        self.content.setFixedWidth(need - self.scroll.verticalScrollBar().sizeHint().width() - 4)


def fit_column(content, scroll, bar, column, splitter):
    return ColumnFit(content, scroll, bar, column, splitter)


# ---------------------------------------------------------------------------- Karten einklappen / Zeilen verschieben
def _row_of(form, w):
    """Zeile eines QFormLayout, deren Feld das Widget w ist oder enthält (Feld als Layout) -> Index oder -1."""
    for r in range(form.rowCount()):
        for role in (QFormLayout.FieldRole, QFormLayout.SpanningRole):
            it = item_at(form, r, role)
            if it is None:
                continue
            if it.widget() is w:
                return r
            lay = it.layout()
            if lay is not None and any(item_at(lay, i).widget() is w for i in range(lay.count())):
                return r
    return -1


def _move_row(src, r, dst):
    """Zeile r aus dem QFormLayout src ans Ende von dst (Beschriftung und Feld bleiben dieselben Objekte)."""
    lw, fw = take_row(src, r)
    if lw is not None and fw is not None:
        dst.addRow(lw, fw)
    elif fw is not None:
        dst.addRow(fw)
    elif lw is not None:
        dst.addRow(lw)


def split_group(group, first, last, title, n=None):
    """Zeilen von `first` bis `last` (Feld-Widgets; oder `n` Zeilen ab `first`) aus der Karte `group` in eine neue
    Karte direkt darunter verschieben (z. B. „Referenzierung“ aus „Auswertung“). -> neue QGroupBox."""
    from PySide6.QtWidgets import QGroupBox
    src = group.layout()
    r0 = _row_of(src, first)
    r1 = r0 + n - 1 if n else _row_of(src, last)
    assert 0 <= r0 <= r1, (title, r0, r1)
    new = QGroupBox(title)
    dst = make_form(new)
    for _ in range(r1 - r0 + 1):
        _move_row(src, r0, dst)
    lay = group.parentWidget().layout()
    lay.insertWidget(lay.indexOf(group) + 1, new)
    return new


class Fold(QObject):
    """Karte (QGroupBox) zum Einklappen: Klick auf den Titel klappt auf/zu, „▸/▾“ davor, „(geändert)“ dahinter,
    wenn `changed()` meldet, dass darin etwas vom Standard abweicht. Zustand je Karte in QSettings gemerkt.
    Der Inhalt wandert in ein eigenes Widget (dieselben Objekte, nur umgehängt)."""

    def __init__(self, group, name, settings=None, changed=None, opened=False):
        super().__init__(group)
        self.group, self.name, self.settings, self.changed = group, name, settings, changed
        self.base = group.title()
        lay = group.layout()
        self.body = QWidget()
        if isinstance(lay, QFormLayout):
            nf = make_form(self.body)
            nf.setContentsMargins(0, 0, 0, 0)
            while lay.rowCount():
                _move_row(lay, 0, nf)
            lay.addRow(self.body)
        else:
            nl = QVBoxLayout(self.body)
            nl.setContentsMargins(0, 0, 0, 0)
            nl.setSpacing(lay.spacing())
            while lay.count():
                it = lay.takeAt(0)
                if it.widget() is not None:
                    nl.addWidget(drop_taken(it))
                elif it.layout() is not None:
                    nl.addLayout(it.layout())
                else:
                    nl.addItem(it)
            lay.addWidget(self.body)
        group.installEventFilter(self)
        if settings is not None:
            opened = str(settings.value(f"fold/{name}", opened)).lower() in ("true", "1")
        self.set_open(opened, remember=False)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.MouseButtonRelease and ev.position().y() < 36:
            self.set_open(not self.opened)
            return True
        return False

    def set_open(self, on, remember=True):
        self.opened = bool(on)
        self.body.setVisible(self.opened)
        lay = self.group.layout()                             # zugeklappt: nur die Titelzeile, kein leerer Innenrand
        l_, t_, r_, b_ = CARD_MARGINS
        lay.setContentsMargins(l_, t_ if self.opened else 0, r_, b_ if self.opened else 0)
        if self.opened:
            self.group.setMinimumHeight(0)
            self.group.setMaximumHeight(16777215)
        else:
            self.group.setFixedHeight(self.group.fontMetrics().height() + 26)
        self.group.setCursor(Qt.ArrowCursor if self.opened else Qt.PointingHandCursor)
        if remember and self.settings is not None:
            self.settings.setValue(f"fold/{self.name}", self.opened)
        self.refresh()

    def refresh(self):
        from elucida.app.i18n import T
        mark = f" ({T('adv_changed')})" if self.changed is not None and self.changed() else ""
        self.group.setTitle(("▼  " if self.opened else "▶  ") + self.base + mark)


def look_of(mode):
    """Schlüssel in COLORS. „contrast“: hoher Kontrast, hell oder dunkel wie das System; „system“ folgt auch dessen Kontrastwunsch."""
    more = mode == "contrast"
    if mode == "system" and QGuiApplication.platformName() != "offscreen":
        hints = QGuiApplication.styleHints()
        more = hints.accessibility().contrastPreference() == Qt.ContrastPreference.HighContrast
    return resolve(mode) + ("-contrast" if more else "")


def resolve(mode):
    """'system' | 'light' | 'dark' | 'contrast' -> 'light' | 'dark'."""
    if mode in ("light", "dark"):
        return mode
    hints = QGuiApplication.styleHints()
    return "dark" if hints.colorScheme() == Qt.ColorScheme.Dark else "light"


UI_FONT, UI_PX = "Inter", 13             # Schrift der Oberfläche (OFL, assets/fonts), auf allen Systemen gleich


def load_font(app):
    """Inter laden und als Schrift der Oberfläche setzen. Die Systemschrift von Windows kennt keine Stärke zwischen normal und
    halbfett: Knöpfe und Reiter (500) zeichnete sie normal, alles wirkte dünn.
    Fehlt die Schrift, bleibt die des Systems. Abbildungen und SI haben ihre eigene Schrift."""
    for f in sorted((elucida.ROOT / "assets" / "fonts").glob("*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    if UI_FONT in QFontDatabase.families():
        f = QFont(UI_FONT)
        f.setPixelSize(UI_PX)
        app.setFont(f)


def _scroll_back(app):
    """Stellung aller Bildlaufleisten merken -> Funktion, die sie wiederherstellt: ohne Stylesheet ist der Inhalt kurz niedriger."""
    from shiboken6 import isValid
    bars = [(x, x.value()) for x in app.allWidgets() if isinstance(x, QScrollBar) and x.value() != x.minimum()]

    def back():
        for bar, v in bars:
            if isValid(bar) and bar.value() != v:
                bar.setValue(v)
    return back


def apply(mode, cache_dir: Path):
    """Fusion, Palette und Stylesheet für die ganze Anwendung setzen."""
    global _mode, _look, base_style
    app = QApplication.instance()
    if getattr(app, "_wheel_guard", None) is None:
        app._wheel_guard = _WheelGuard(app)
        FocusRing.watch(app)
        if elucida.drawing_enabled():
            app.focusWindowChanged.connect(_guard_dialog)
        else:
            app.installEventFilter(app._wheel_guard)
    hints = QGuiApplication.styleHints()
    # Fensterrahmen/Titelleiste passend; "system" folgt wieder dem Betriebssystem
    hints.setColorScheme({"light": Qt.ColorScheme.Light, "dark": Qt.ColorScheme.Dark}.get(
        mode, Qt.ColorScheme.Unknown))
    _mode, _look = resolve(mode), look_of(mode)
    c = colors()
    if not base_style:                                     # einmal: setStyle poliert alle Widgets neu (~0,3 s je Wechsel)
        style = QStyleFactory.create("Fusion")
        base_style = style.name().lower()
        app.setStyle(style)
        load_font(app)
    pal = QPalette()
    for role, key in ((QPalette.Window, "window"), (QPalette.WindowText, "text"), (QPalette.Base, "field"),
                      (QPalette.AlternateBase, "alt"), (QPalette.Text, "text"), (QPalette.Button, "button"),
                      (QPalette.ButtonText, "text"), (QPalette.Highlight, "accent"),
                      (QPalette.HighlightedText, "on_accent"), (QPalette.PlaceholderText, "muted"),
                      (QPalette.ToolTipBase, "card"), (QPalette.ToolTipText, "text"), (QPalette.Link, "accent"),
                      (QPalette.Mid, "border_strong"), (QPalette.Midlight, "border"), (QPalette.Dark, "border_strong"),
                      (QPalette.Light, "card"), (QPalette.Shadow, "border_strong"), (QPalette.BrightText, "on_accent")):
        pal.setColor(role, QColor(c[key]))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(c["disabled"]))
    app.setPalette(pal)
    cache_dir.mkdir(parents=True, exist_ok=True)
    arrows = {}
    for name in ("up", "down"):
        for state, col in (("", c["text2"]), ("_dis", c["disabled"])):
            p = cache_dir / f"{name}{state}_{_look}.png"
            _render(name, col, 48, stroke=2.6).save(str(p))   # kräftiger, weil klein
            arrows[name + state] = p.as_posix()
    for state, col in (("", c["on_accent"]), ("_dis", c["card"])):      # Haken auf Akzent- bzw. Grau-Fläche
        p = cache_dir / f"check{state}_{_look}.png"
        _render("check", col, 48, stroke=3.2).save(str(p))
        arrows["check" + state] = p.as_posix()
        p = cache_dir / f"dash{state}_{_look}.png"                          # teilweise (Gruppe in Bäumen)
        _render("dash", col, 48, stroke=3.2).save(str(p))
        arrows["dash" + state] = p.as_posix()
    p = cache_dir / f"down_on_{_look}.png"                   # Pfeil auf dem blauen Hauptknopf
    _render("down", c["on_accent"], 48, stroke=2.6).save(str(p))
    arrows["down_on"] = p.as_posix()
    own = ""
    if app.font().family() == UI_FONT:                     # Windows gibt Tabellen, Menüs und Hinweisen sonst eine eigene Schrift
        own = (f"QAbstractItemView, QHeaderView, QMenuBar, QMenu, QToolTip {{ font-family: '{UI_FONT}'; font-size: {UI_PX}px; }}\n")
    css = own + stylesheet(c, arrows)
    if app.styleSheet() != css:                            # poliert jedes Widget neu (~0,7 ms je Widget): weiteres
        back = None                                        # Fenster oder Sprachwechsel im selben Design braucht es nicht.
        if app.styleSheet():                               # Erst leeren: ein Wechsel von Text zu Text poliert jedes Widget samt
            back = _scroll_back(app)                       # allen Kindern, also bei 16 Ebenen vielfach (5,6 statt 2,5 s)
            app.setStyleSheet("")
        app.setStyleSheet(css)
        if back is not None:
            back()
            QTimer.singleShot(0, back)                     # was erst mit dem neuen Layout wieder so weit rollt
    return _mode


_HEX = re.compile(r"#[0-9A-Fa-f]{3}(?:[0-9A-Fa-f]{3})?(?![0-9A-Fa-f])")


def _hex_map(old, new):
    """Hex old -> new mode for colours baked into widget stylesheets and rich text: palette roles whose old value is
    unique (light card/button/on_accent share #FFFFFF), swatch border, step dot."""
    o, n = COLORS[old], COLORS[new]
    vals = [v.lower() for v in o.values()]
    m = {o[k].lower(): n[k] for k in o if vals.count(o[k].lower()) == 1}
    m[SWATCH_BORDER[old].lower()] = SWATCH_BORDER[new]
    m[MARK_COLORS[old].lower()] = MARK_COLORS[new]
    return {k: v for k, v in m.items() if k != v.lower()}


def retheme(root, old):
    """Designwechsel an Ort (statt Neuaufbau, Entscheidung 191): Symbole in Palettenfarbe neu zeichnen (`_THEMED`) und
    Palettenfarben in eigenen Stylesheets und Rich-Text-Labels auf den neuen Modus umstellen. Gemalte Widgets lesen
    `colors()` beim Zeichnen selbst. -> Zahl der geänderten Objekte."""
    from PySide6.QtGui import QAction
    m = _hex_map(old, _look)
    n = 0

    def sub(text, keep=None):
        return _HEX.sub(lambda x: x.group(0) if x.group(0).lower() == keep else m.get(x.group(0).lower(), x.group(0)),
                        text)
    widgets = [root] + root.findChildren(QWidget)
    for w in widgets:
        css = w.styleSheet()
        if css and "#" in css:
            c = w.property("color")                       # Farbfeld: die gewählte Farbe bleibt, nur der Rand folgt
            new = sub(css, c.lower() if isinstance(c, str) else None)
            if new != css:
                w.setStyleSheet(new)
                n += 1
        if isinstance(w, QLabel):
            t = w.text()
            if "color" in t and "#" in t:
                new = sub(t)
                if new != t:
                    w.setText(new)
                    n += 1
            pm = w.pixmap()
            spec = None if pm.isNull() else _THEMED.get(pm.cacheKey())
            if spec:
                w.setPixmap(pixmap(spec[0], spec[2], spec[1]))
                n += 1
        elif isinstance(w, QAbstractButton):
            spec = _THEMED.get(w.icon().cacheKey())
            if spec:
                w.setIcon(icon(*spec))
                n += 1
        elif isinstance(w, QTableWidget):                  # Warnfarben einzelner Zellen
            for r in range(w.rowCount()):
                for k in range(w.columnCount()):
                    it = w.item(r, k)
                    fg = it.data(Qt.ForegroundRole) if it is not None else None
                    new = m.get(fg.color().name().lower()) if fg is not None else None
                    if new:
                        was = w.blockSignals(True)
                        it.setForeground(QColor(new))
                        w.blockSignals(was)
                        n += 1
        elif isinstance(w, QTextEdit) and w.isReadOnly():  # Anzeige (Tabellen im Stil der App); Eingaben nie anfassen
            h = w.toHtml()
            new = sub(h)
            if new != h:
                bars = [(b, b.value()) for b in (w.verticalScrollBar(), w.horizontalScrollBar())]
                w.setHtml(new)
                for b, v in bars:
                    b.setValue(v)
                n += 1
    for a in root.findChildren(QAction):
        spec = _THEMED.get(a.icon().cacheKey())
        if spec:
            a.setIcon(icon(*spec))
            n += 1
    return n


def _mix(a, b, t):
    """Farbe a mit Anteil t über b (Hex)."""
    ca, cb = QColor(a), QColor(b)
    return QColor(*(round(x * t + y * (1 - t)) for x, y in ((ca.red(), cb.red()), (ca.green(), cb.green()),
                                                             (ca.blue(), cb.blue())))).name()


def head_color(c):
    """Grund der Tabellenköpfe: grau abgesetzt wie die Köpfe der Ordnerseite (Nutzerwunsch 2027-01-01: „die Header müssen
    sich stärker von den Inhalten abheben“), dazu Schrift 600 in Textfarbe."""
    return _mix(c["text"], c["card"], 0.085)


def stylesheet(c, a):
    return f"""
QFrame#card {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QLabel#cardTitle {{ font-weight: 600; color: {c['head']}; background: transparent; }}
QLabel[formlabel="true"] {{ color: {c['text2']}; }}
QLabel#valueStrong {{ font-weight: 600; }}                     /* Angabe aus der Verbindung (Summenformel, Molmasse): gut sichtbar */
QGroupBox QLabel#valueStrong {{ font-weight: 600; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {c['field']}; border: 1px solid {c['control']}; border-radius: {FIELD_RADIUS}px;
    padding: 3px 10px; min-height: 18px; selection-background-color: {c['accent']}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {c['accent']}; }}
QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled {{
    color: {c['disabled']}; background: {c['alt']}; }}
QSpinBox, QDoubleSpinBox {{ padding-top: 2px; padding-bottom: 1px; padding-right: 24px; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
    width: 24px; border: none; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right;
    width: 24px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{a['up']}"); width: 11px; height: 11px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{a['down']}"); width: 11px; height: 11px; }}
QSpinBox::up-arrow:disabled, QDoubleSpinBox::up-arrow:disabled {{ image: url("{a['up_dis']}"); }}
QSpinBox::down-arrow:disabled, QDoubleSpinBox::down-arrow:disabled {{ image: url("{a['down_dis']}"); }}
QComboBox {{ padding-left: 12px; }}
QComboBox::drop-down {{ subcontrol-origin: border; subcontrol-position: center right; width: 24px; border: none; }}
QComboBox::down-arrow {{ image: url("{a['down']}"); width: 11px; height: 11px; }}
QComboBox::down-arrow:disabled {{ image: url("{a['down_dis']}"); }}
QComboBox QAbstractItemView {{ background: {c['card']}; border: 1px solid {c['border']};
    selection-background-color: {c['accent']}; selection-color: {c['on_accent']}; }}
QPushButton {{ background: {c['button']}; border: 1px solid {c['border_strong']}; border-radius: 8px;
    padding: 5px 13px; min-height: 18px; font-weight: 500; }}
QPushButton {{ icon-size: {BUTTON_ICON_PX}px; }}             /* Symbol links im 20-px-Feld: 8 px bis zum Text (icon) */
QPushButton#crumb {{ icon-size: 18px; }}
QPushButton, QToolButton, QCheckBox, QRadioButton {{ outline: none; }}     /* den Fokus zeigt `FocusRing` */
QPushButton:hover {{ background: {c['hover']}; border-color: {c['check_border']}; }}
QPushButton:pressed {{ background: {c['border']}; }}
QPushButton:disabled {{ color: {c['disabled']}; background: transparent; border-color: {c['border']}; }}   /* flach: klar „aus“ */
QPushButton[accent="true"] {{ background: {c['accent']}; color: {c['on_accent']}; border-color: {c['accent']};
    font-weight: 600; }}
QPushButton[accent="true"]:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; }}
QDialog QPushButton:default:enabled {{ background: {c['accent']}; color: {c['on_accent']}; border-color: {c['accent']};
    font-weight: 600; }}
QDialog QPushButton:default:enabled:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; }}
QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: 12px; background: {c['window']}; top: -1px; }}
QTabWidget#resultTabs::pane, QTabWidget#projectTabs::pane {{ border: none; top: 0; }}
QTabWidget#resultTabs::tab-bar, QTabWidget#projectTabs::tab-bar {{ left: 14px; }}
/* Reiter mittig auf der Höhe der Schrittleiste links (34 hoch) und Seite darunter auf der Höhe der ersten Karte */
QTabWidget#resultTabs > QTabBar::tab {{ margin: {RESULT_TAB_MT}px 2px {RESULT_TAB_MB}px 0; }}
QTabBar::tab {{ background: transparent; color: {c['text2']}; border: 1px solid transparent; border-radius: 6px;
    padding: 0 12px; margin: 3px 1px; min-height: 26px; max-height: 26px; font-weight: 500; }}
QTabBar::tab:selected {{ background: {c['sel']}; color: {c['text']}; font-weight: 600; }}
QTabBar::tab:hover:!selected {{ background: {c['hover']}; color: {c['text']}; }}
QPushButton#tabMore {{ background: transparent; color: {c['text2']}; border: 1px solid transparent; border-radius: 6px;
    padding: 0 12px; min-height: 26px; max-height: 26px; font-weight: 500; }}   /* wie ein Reiter (ResultTabs) */
QPushButton#tabMore:hover {{ background: {c['hover']}; color: {c['text']}; }}
QTableWidget, QTableView, QListWidget, QTreeWidget, QPlainTextEdit, QTextEdit {{
    background: {c['field']}; border: 1px solid {c['border']}; border-radius: {FIELD_RADIUS}px; gridline-color: {c['border']};
    selection-background-color: {c['accent']}; selection-color: {c['on_accent']}; }}
QHeaderView::section {{ background: {head_color(c)}; color: {c['text']}; border: none;
    border-bottom: 1px solid {c['border']}; padding: 4px 6px; }}        /* kein Gitter, auch nicht im Kopf */
QHeaderView {{ background: {head_color(c)}; font-weight: 600; }}                     /* Fläche rechts der letzten Spalte wie der Kopf */
QTableCornerButton::section {{ background: {head_color(c)}; border: none; border-bottom: 1px solid {c['border']}; }}
QPlainTextEdit, QTextEdit {{ padding: 2px 8px; border-color: {c['control']}; }}   /* Rahmen wie Felder (Windows hell) */             /* Text 13 px vom Rand wie in den einzeiligen Feldern */
QGroupBox {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px;
    margin-top: 0; padding: 2.1em 4px 4px 4px; }}
QGroupBox::title {{ subcontrol-origin: padding; subcontrol-position: top left; left: 12px; top: 9px;
    font-weight: bold; }}
QGroupBox[lined="true"]::title, QGroupBox[lined="true"]::title:disabled {{ color: transparent; }}
QGroupBox::title:disabled {{ color: {c['disabled']}; }}
QCheckBox::indicator, QAbstractItemView::indicator, QGroupBox::indicator {{ width: 16px; height: 16px;
    border: 1px solid {c['check_border']}; border-radius: 5px; background: {c['field']}; }}
QCheckBox::indicator:hover, QAbstractItemView::indicator:hover {{ border-color: {c['accent']}; }}
QRadioButton {{ spacing: 7px; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid {c['check_border']};
    background: {c['field']}; }}
QRadioButton::indicator:hover {{ border-color: {c['accent']}; }}
QRadioButton::indicator:checked {{ width: 6px; height: 6px; border: 5px solid {c['accent']}; background: {c['field']}; }}
QCheckBox::indicator:checked, QAbstractItemView::indicator:checked, QGroupBox::indicator:checked {{
    background: {c['accent']}; border-color: {c['accent']}; image: url("{a['check']}"); }}
QCheckBox::indicator:indeterminate, QAbstractItemView::indicator:indeterminate {{
    background: {c['accent']}; border-color: {c['accent']}; image: url("{a['dash']}"); }}
/* gewählte Zeile leise (unslop #3, Nutzerwunsch 2026-11-27): graue Fläche wie ein gewählter Reiter, Text bleibt Textfarbe,
   3-px-Akzentstrich links (_CellDelegate.paint); Blau bleibt nur für die Textauswahl in Feldern */
QTableWidget, QTableView, QListWidget, QTreeWidget {{ selection-background-color: {c['sel']}; selection-color: {c['text']}; }}
QCheckBox::indicator:disabled, QAbstractItemView::indicator:disabled {{ background: {c['alt']};
    border-color: {c['border_strong']}; }}
QCheckBox::indicator:checked:disabled, QAbstractItemView::indicator:checked:disabled {{
    background: {c['disabled']}; border-color: {c['disabled']}; image: url("{a['check_dis']}"); }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {c['border_strong']}; border-radius: 3px; }}
QScrollBar::handle:vertical {{ min-height: 32px; }}
QScrollBar::handle:horizontal {{ min-width: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QSplitter::handle {{ background: transparent; }}
QSplitter#tabSplit::handle {{ background: {c['border']}; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px; }}
QToolBar {{ background: {c['window']}; border: none; border-bottom: 1px solid {c['border']};
    padding: 9px 14px; spacing: 6px; }}
QToolBar QToolButton {{ border: 1px solid transparent; border-radius: 7px; padding: 0 9px; min-height: 30px; max-height: 30px;
    min-width: 12px; font-size: 13px; font-weight: 500; color: {c['text2']}; }}
QToolBar QToolButton:hover {{ color: {c['text']}; }}
QToolBar QToolButton#barTool {{ background: {c['button']}; border-color: {c['border']}; border-radius: 8px; padding: 0 13px;
    min-height: {BAR_H - 2}px; max-height: {BAR_H - 2}px; color: {c['text']}; }}
QPushButton#crumb {{ background: transparent; border: none; border-radius: 7px; padding: 0 8px; color: {c['text2']}; min-height: 30px; max-height: 30px; }}
QPushButton#crumb:hover {{ background: {c['hover']}; color: {c['text']}; }}
QPushButton#crumbNow {{ background: transparent; border: none; border-radius: 7px; padding: 0 8px; font-weight: 600; min-height: 30px; max-height: 30px; }}
QLabel#crumbSep {{ color: {c['text2']}; font-size: 13px; min-height: 30px; max-height: 30px; }}
QToolBar QToolButton:hover {{ background: {c['hover']}; border-color: {c['border']}; }}
QToolBar QToolButton:pressed {{ background: {c['border']}; }}
QToolBar QToolButton[popupMode="1"] {{ padding-right: 20px; }}
QToolBar QToolButton::menu-button {{ border: none; background: transparent; width: 18px; }}
QToolBar::separator {{ background: {c['border']}; width: 1px; margin: 5px 6px; }}
QLabel#toast {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; border-radius: 8px; }}
QLabel#toast[bar="true"] {{ background: {c['window']}; border: none; border-radius: 0; }}
QFrame#jobBar {{ background: {c['window']}; border: none; }}
QFrame#jobBar QLabel {{ background: transparent; color: {c['text']}; }}
QProgressBar#jobProgress {{ background: {c['border']}; border: none; border-radius: 3px; }}
QProgressBar#jobProgress::chunk {{ background: {c['accent']}; border-radius: 3px; }}
QWidget#recentRow {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QWidget#recentRow:hover {{ border-color: {c['border_strong']}; }}
QLabel#recentMono {{ background: {c['alt']}; color: {c['text2']}; border: 1px solid {c['border']}; border-radius: 8px;
    font-weight: bold; font-size: 18px; }}
QLabel#recentThumb, QFrame#recentThumb {{ background: #ffffff; border: 1px solid #dddddd; border-radius: 8px; }}
QLabel#recentTitle {{ font-size: 15px; font-weight: bold; background: transparent; }}
QLabel#recentNote {{ color: {c['text2']}; font-size: 14px; font-style: italic; background: transparent; }}
QLabel#recentSub, QLabel#recentWhen {{ color: {c['text2']}; background: transparent; }}
QLabel#recentBadge {{ color: {c['text2']}; background: {c['hover']}; border-radius: 5px; padding: 0 6px; font-size: 11px; }}
QLabel#recentHead {{ font-size: 14px; }}
QFrame#bottomBar {{ background: {c['window']}; border-top: 1px solid {c['border']}; }}
QFrame#bottomBar QPushButton {{ min-height: {BAR_H - 2}px; max-height: {BAR_H - 2}px; padding: 0 13px; }}
QFrame#bottomBar QPushButton#ghost {{ min-height: {BAR_H}px; max-height: {BAR_H}px; padding: 0 10px; }}   /* ohne Rahmen: volle Höhe */
QGroupBox {{ font-weight: 600; padding: {CARD_TITLE_H}px 4px 0 4px; }}
QGroupBox::title {{ left: 14px; top: 12px; }}                 /* bündig mit dem Karteninhalt (CARD_PAD) */
QGroupBox#resultCard {{ padding: 4px; }}                    /* mit Layout-Rand 12: ringsum 17 */
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPushButton {{ min-height: 20px; }}   /* Knopf frei: 20 + 2·5 + 2 = CONTROL_H */
QDialog QLineEdit, QDialog QComboBox {{ min-height: 24px; }}    /* Dialoge laufen nicht durch tidy: Felder so hoch wie Knöpfe */
QDialog QSpinBox, QDialog QDoubleSpinBox {{ min-height: 27px; }}
QGroupBox QWidget {{ font-weight: normal; }}
QGroupBox QPushButton {{ font-weight: 500; }}
QGroupBox QHeaderView {{ font-weight: 600; }}
QGroupBox QPushButton[accent="true"] {{ font-weight: 600; }}
QGroupBox QGroupBox {{ font-weight: 600; }}
QLabel#cardHint {{ color: {c['text2']}; background: {c['card']}; border: 1px solid {c['border']};
    border-radius: 12px; padding: 10px 14px; }}
QToolButton[accent="true"], QToolBar QToolButton#barTool[accent="true"] {{ background: {c['accent']}; color: {c['on_accent']};
    border-color: {c['accent']}; font-weight: 600; }}
QToolBar QToolButton#barTool[accent="true"]:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; }}
QToolButton[accent="true"]:hover {{ background: {c['accent_hover']}; border-color: {c['accent_hover']}; }}
QFrame#navBar {{ background: {c['window']}; border-bottom: 1px solid {c['border']}; }}
QLabel#navGroup {{ color: {c['text2']}; font-size: 10px; font-weight: 600; padding: 0 3px; }}
QPushButton#navTab {{ background: transparent; border: 1px solid transparent; border-radius: 7px; padding: 0 9px;
    color: {c['text2']}; min-height: 28px; max-height: 28px; font-weight: 500; }}
QPushButton#navTab[tight="1"] {{ padding: 0 6px; }}              /* schmales Fenster: erst enger, dann schieben (NavScroll._fit) */
QPushButton#navTab[tight="2"] {{ padding: 0 4px; }}
QPushButton#navTab[tight="3"] {{ padding: 0 2px; }}
QPushButton#navTab[hasData="true"] {{ color: {c['text']}; }}
QPushButton#navTab:hover {{ background: {c['hover']}; color: {c['text']}; }}
QPushButton#navTab:checked {{ background: {c['sel']}; color: {c['text']}; font-weight: 600; }}
QFrame#navSep {{ background: {c['border']}; }}
QScrollArea#navScroll, QWidget#navInner {{ background: transparent; border: none; }}
QPushButton#navMore {{ background: {c['window']}; border: none; border-radius: 0; color: {c['text2']}; font-size: 18px;
    padding: 0 0 3px 0; }}
QPushButton#navMore:hover {{ color: {c['text']}; background: {c['hover']}; }}
QFrame#sideBar {{ background: {c['side']}; border: none; border-right: 1px solid {c['border']}; }}
QLabel#sideCap {{ color: {c['text2']}; font-size: 11px; font-weight: bold; padding: 0 10px 3px 10px; background: transparent; }}
QLabel#sideBrand {{ font-size: 15px; font-weight: bold; background: transparent; }}
QPushButton#sideItem {{ background: transparent; border: none; border-radius: 7px; padding: 0; min-height: 34px; }}
QPushButton#sideItem:hover {{ background: {c['hover']}; }}
QPushButton#sideItem:checked {{ background: {c['sel']}; }}
QPushButton#sideItem QLabel {{ background: transparent; }}
QLabel#sideCount {{ color: {c['text2']}; }}
QLabel#pageTitle {{ font-size: 26px; font-weight: bold; }}
QLabel#pageSub {{ color: {c['text2']}; font-size: 14px; }}
QFrame#seg {{ background: {c['field']}; border: 1px solid {c['border']}; border-radius: 8px; }}
QPushButton#segBtn {{ background: transparent; border: none; border-radius: 6px; padding: 0 12px; color: {c['text2']}; min-height: 28px; max-height: 28px; }}
QPushButton#segBtn:checked {{ background: {c['hover']}; color: {c['text']}; font-weight: 600; }}
QCheckBox::indicator {{ background: {c['button']}; border: 1px solid {c['check_border']}; }}
QCheckBox[chip="true"] {{ spacing: 7px; padding: 0; min-height: 24px; max-height: 24px; min-width: 20px; }}   /* Kästchen, keine Pille (Nutzerwunsch 2026-12-22) */
QLabel#chainStep {{ padding: 0 10px; min-height: 24px; max-height: 24px; border-radius: 6px;
    border: 1px solid {c['border']}; color: {c['disabled']}; background: transparent; }}
QLabel#chainStep[on="true"] {{ border-color: {c['border_strong']}; color: {c['text']}; background: {c['alt']}; }}
QLabel#chainStep[tight="1"] {{ padding: 0 6px; }}
QLabel#chainStep[tight="2"] {{ padding: 0 5px; font-size: 11px; }}
QLabel#chainArrow {{ color: {c['text2']}; min-height: 24px; max-height: 24px; }}
QLabel#kpi {{ padding: 0 10px; min-height: 24px; max-height: 24px; border-radius: 8px; border: 1px solid {c['border']};
    background: {c['card']}; color: {c['text2']}; }}
QLineEdit#searchField {{ min-height: {BAR_H - 2}px; max-height: {BAR_H - 2}px; padding: 0 12px; border-radius: 8px; }}
QPushButton#barBtn {{ min-height: {BAR_H - 2}px; max-height: {BAR_H - 2}px; padding: 0 13px; border-radius: 8px; font-weight: 500; }}
QPushButton#newBtn {{ min-height: {BAR_H - 2}px; max-height: {BAR_H - 2}px; padding: 0 28px 0 13px; border-radius: 8px; font-weight: 600; }}
QPushButton#newBtn::menu-indicator {{ image: url("{a['down']}"); subcontrol-origin: padding; subcontrol-position: center right; right: 9px; width: 11px; height: 11px; }}
QPushButton#newBtn[accent="true"]::menu-indicator {{ image: url("{a['down_on']}"); }}
QFrame#panelHead {{ border: none; border-bottom: 1px solid {c['border']}; border-radius: 0; background: transparent; }}
QFrame#panelFoot {{ border: none; border-top: 1px solid {c['border']}; border-radius: 0; background: transparent; }}
QFrame#jobRow {{ border: none; border-bottom: 1px solid {c['border']}; background: transparent; }}
QPushButton#ghost {{ background: transparent; border: none; border-radius: 7px; color: {c['text2']}; padding: 0 10px; min-height: 30px; max-height: 30px; }}
QPushButton#ghost:hover {{ background: {c['hover']}; color: {c['text']}; }}
QPushButton#addCard {{ background: transparent; border: none; border-radius: 12px; color: {c['text2']}; }}   /* Rand: DashedFrame */
QPushButton#addCard:hover {{ background: {c['card']}; color: {c['text']}; }}
QPushButton#addCard QLabel {{ background: transparent; }}
QWidget#matrixHead {{ background: {head_color(c)}; border: none; border-bottom: 1px solid {c['border']};
    border-top-left-radius: 11px; border-top-right-radius: 11px; }}
QWidget#matrixHead QLabel {{ color: {c['text']}; font-weight: 600; }}
QWidget#matrixPanel, QFrame#matrixPanel {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QWidget#matrixRow {{ background: transparent; border: none; border-top: 1px solid {c['border']}; border-radius: 0; }}
QWidget#matrixRow:hover {{ background: {c['hover']}; }}
QLabel#cardThumb {{ background: #ffffff; border: none; border-bottom: 1px solid #dddddd;
    border-top-left-radius: 11px; border-top-right-radius: 11px; }}
QLabel#cardName {{ font-size: 15px; font-weight: bold; background: transparent; }}
QWidget#recentRow[selected="true"] {{ border: 2px solid {c['accent']}; }}
QWidget#recentRow[current="true"] {{ border-color: {c['accent_hover']}; }}
QLabel#cardThumb[placeholder="true"] {{ background: {c['alt']}; border-bottom: 1px solid {c['border']}; }}
QLabel#exportSec {{ color: {c['text2']}; font-size: 12px; font-weight: 600; background: transparent; padding-top: 8px; }}
QLabel#exportName {{ font-size: 13px; background: transparent; }}
QWidget#tile {{ background: transparent; border: none; padding: 0; }}
QFrame#tileSel {{ background: transparent; border: 2px solid transparent; border-radius: 8px; }}
QFrame#tileSel[current="true"] {{ border-color: {c['border_strong']}; }}
QLabel#tileThumb {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 6px; }}
QLabel#tileThumb[placeholder="true"] {{ background: {c['card']}; }}
QLabel#tileCap {{ font-size: 10.5px; font-weight: 600; color: {c['text2']}; background: transparent; }}
QLabel#tileDot {{ border-radius: 2px; }}
QLabel#tileLegend {{ font-size: 10.5px; color: {c['text2']}; background: transparent; }}
QLabel#tileName {{ font-size: 11.5px; background: transparent; }}
QLabel#tileGroupLinks {{ font-size: 11px; background: transparent; border: none; }}
QLabel#tileGroup {{ font-size: 12px; font-weight: 600; background: transparent; border: none;
    border-bottom: 1px solid {c['border']}; padding: 8px 0 3px 0; }}
QLabel#tileCount {{ min-height: 18px; max-height: 18px; padding: 0 9px; border-radius: 9px; font-size: 11px;
    font-weight: 600; background: {c['sel']}; color: {c['text2']}; }}             /* Zählmarken grau (unslop #1) */
QLabel#segCount {{ min-height: 16px; max-height: 16px; padding: 0 6px; border-radius: 8px; font-size: 10px;
    font-weight: 600; background: {c['sel']}; color: {c['text2']}; }}
QPushButton#siPill {{ min-height: 18px; max-height: 18px; padding: 0 9px; border-radius: 9px; border: none;
    font-size: 11px; font-weight: 600; background: {c['sel']}; color: {c['text2']}; }}
QPushButton#siPill:checked {{ background: {c['text2']}; color: {c['card']}; }}
QPushButton#siPill:disabled {{ background: {c['sel']}; color: {c['disabled']}; }}
QLabel#statusOk {{ color: {c['ok']}; font-size: 12px; font-weight: bold; background: transparent; }}
QLabel#statusOpen, QLabel#recentHint {{ color: {c['text2']}; font-size: 12px; background: transparent; }}
QProgressBar#pubProgress {{ background: {c['border']}; border: none; border-radius: 3px; }}
QProgressBar#pubProgress::chunk {{ background: {c['ok']}; border-radius: 3px; }}
"""


# Interaktive NMR-Ansicht (tabs/nmr_view.py, 1.3.0): Symbole der Modusleiste, Tastenzeichen im Symbolknopf, Gitter im Bild
_SVG.update({
    "nmrv_pointer": '<path d="M6 3.5l12 8.2-5.6 1.2-2.9 5.6z"/>',
    "nmrv_zoom_h": '<circle cx="10" cy="10" r="6.5"/><path d="M15 15l5.5 5.5M7 10h6M7 10l1.8-1.8M7 10l1.8 1.8'
                   'M13 10l-1.8-1.8M13 10l-1.8 1.8"/>',
    "nmrv_zoom_v": '<circle cx="10" cy="10" r="6.5"/><path d="M15 15l5.5 5.5M10 7v6M10 7l-1.8 1.8M10 7l1.8 1.8'
                   'M10 13l-1.8-1.8M10 13l1.8-1.8"/>',
    "nmrv_zoom_box": '<circle cx="10" cy="10" r="6.5"/><path d="M15 15l5.5 5.5"/><rect x="7.3" y="7.3" width="5.4" '
                     'height="5.4"/>',
    "nmrv_zoom_out": '<circle cx="10" cy="10" r="6.5"/><path d="M15 15l5.5 5.5M7 10h6"/>',
    "nmrv_full": '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
    "nmrv_highest": '<path d="M3 20h18M5 20c3 0 4.5-14 7-14s4 14 7 14M6 4h12"/>',
    "nmrv_pan_free": '<path d="M12 3v18M3 12h18M12 3l-2.5 2.5M12 3l2.5 2.5M12 21l-2.5-2.5M12 21l2.5-2.5'
                     'M3 12l2.5-2.5M3 12l2.5 2.5M21 12l-2.5-2.5M21 12l-2.5 2.5"/>',
    "nmrv_pan_h": '<path d="M3 12h18M3 12l3-3M3 12l3 3M21 12l-3-3M21 12l-3 3"/>',
    "nmrv_pan_v": '<path d="M12 3v18M12 3l-3 3M12 3l3 3M12 21l-3-3M12 21l3-3"/>',
    "nmrv_prev": '<path d="M14.5 6l-6 6 6 6"/>',
    "nmrv_next": '<path d="M9.5 6l6 6-6 6"/>',
    "nmrv_integral": '<path d="M3 19h3c3 0 4-3 5-7s2-7 5-7h5"/>',
    "nmrv_peaks": '<path d="M3 20h18M5 20c2 0 2.5-8 4-8s2 8 4 8M11 20c2 0 2.5-13 4-13s2 13 4 13M15 3v2"/>',
    "nmrv_multiplet": '<path d="M3 20h18M7.5 20v-6M12 20v-11M16.5 20v-6M6 5h12"/>',
    "nmrv_reference": '<circle cx="12" cy="12" r="5"/><path d="M12 3v4M12 17v4M3 12h4M17 12h4"/>',
    "nmrv_cursor": '<path d="M12 3v18M3 12h18"/><circle cx="12" cy="12" r="2"/>',
    "nmrv_cut": '<circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="18" r="2.5"/><path d="M8.3 16.2 17 4'
                'M15.7 16.2 7 4"/>',
    "nmrv_inset": '<rect x="3" y="4" width="18" height="16" rx="1.5"/><rect x="12" y="7" width="6" height="5"/>',
    "nmrv_phase": '<path d="M3 12c2.5-7 6.5-7 9 0s6.5 7 9 0"/>',
    "nmrv_mark": '<path d="M12 4v9M8.1 6.2l7.8 4.6M15.9 6.2l-7.8 4.6M3 20h18"/>',
})
# Neue linke Spalte (app/panel.py): Auge, Umschalter „Auswertung | Aussehen“, Stepper, zugeklappte Zeile
_SVG.update({
    "eye": '<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="2.8"/>',
    "eyeoff": '<path d="M4 4l16 16M9.5 5.9A9 9 0 0 1 12 5.5c6 0 9.500 6.5 9.5 6.5a17 17 0 0 1-3 3.7M6 7.7A16 16 0 0 0 2.5 12'
              'S6 18.5 12 18.5a9 9 0 0 0 3.8-.8"/>',
    "minus": '<path d="M6 12h12"/>',
    "right": '<path d="m9.500 7 5 5-5 5"/>',
    "left": '<path d="m14.500 7-5 5 5 5"/>',
    "edit": '<path d="M5 19l1-4L16 5l3 3L9 18z"/>',
    "layout": '<path d="M4 4h16v7H4zM4 14h7v6H4zM14 14h6v6h-6z"/>',
    "table": '<path d="M4 5h16v14H4zM4 10h16M4 14.500h16M10 5v14"/>',
    "dots": '<path d="M6 12h.01M12 12h.01M18 12h.01" stroke-width="2.6"/>',
    "close": '<path d="M7 7l10 10M17 7 7 17"/>',
    "alert": '<path d="M12 4.500 21 19.500H3z"/><path d="M12 10v4.500M12 17v.01"/>',
    "cycle": '<path d="M19 8.5A8 8 0 1 0 20 12"/><path d="M19.500 4.500v4.500H15"/>',
    "traces": '<path d="M3 10.500h4l2.500-6 2.500 6h9"/><path d="M3 19.500h9.500l2.500-6 2.500 6h3.500"/>',
    "baseline": '<path d="M4 15c4 0 4.500-9 8-9s4 9 8 9" /><path d="M3 19.500h2.500M8 19.500h2.500M13 19.500h2.500M18 19.500h2.500"/>',
    "redox": '<path d="M3 12c2 0 3-7 5.500-7S12 12 12 12s1.500 7 4 7 3-7 5-7"/>',
    "ruler": '<path d="M3 8.500h18v7H3z"/><path d="M7 8.500v3M11 8.500v4M15 8.500v3M19 8.500v3"/>',
    "turn": '<path d="M4 12c0-2.500 3.500-4.500 8-4.500s8 2 8 4.500-3.500 4.500-8 4.500"/><path d="M14.500 13.500 11.500 16.500l3 3"/>',
    "molecule": '<circle cx="6.500" cy="16" r="3"/><circle cx="17" cy="17.500" r="2.500"/><circle cx="12.500" cy="6.500" r="3"/>'
                '<path d="M7.900 13.300 11 9.200M13.700 9.300 16 15.200"/>',
    "cell": '<path d="M4 8l8-4 8 4v8l-8 4-8-4z"/><path d="M4 8l8 4 8-4M12 12v8"/>',
    "tag": '<path d="M4 5h9l7 7-7 7H4z"/><circle cx="8" cy="12" r="1"/>',
    "orbital": '<path d="M12 12C8 9 7 3 12 3s4 6 0 9zM12 12c-4 3-5 9 0 9s4-6 0-9z"/>',
    "number": '<path d="M4.500 8 7.500 6v12M13 9a3 3 0 1 1 5.300 2L13 18h6"/>',
    "to_up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "to_down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "to_left": '<path d="M19 12H5M11 6l-6 6 6 6"/>',
    "to_right": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "target": '<circle cx="12" cy="12" r="6"/><path d="M12 3v5M12 16v5M3 12h5M16 12h5"/>',
    "image": '<path d="M4 5h16v14H4zM4 16l4.500-4.500 3.500 3.500 3-3 5 5"/><circle cx="15.5" cy="9" r="1.2"/>',
    "axes": '<path d="M5 4v15h15"/><path d="M5 8h3M5 12h3M9.500 19v-3M14 19v-3"/>',
    "curve": '<path d="M3 17c4.500 0 4.500-10 9-10s4.500 10 9 10"/>',
    "letter": '<path d="M5 7V5h14v2M12 5v14M9.500 19h5"/>',
    "font": '<path d="M3 18 7.500 6 12 18M4.500 14h6"/><circle cx="17" cy="14.500" r="3.300"/><path d="M20.300 11v7"/>',
    "chart": '<path d="M4 4v16h16"/><path d="M7.5 15c3 0 3-8 5.5-8s2 6 6.5 6"/>',
    "brush": '<circle cx="12" cy="12" r="9"/><circle cx="8.5" cy="10" r=".8"/><circle cx="12" cy="7.8" r=".8"/>'
             '<circle cx="15.5" cy="10" r=".8"/><path d="M12 21c-2-1.500 0-3.5-1-5 1.5-1.5 4 .5 6-1"/>',
})
MODE_BADGE_PX = 9                  # Tastenzeichen unten rechts im Symbolknopf der Modusleiste
MODE_BADGE_INSET = 3               # Symbol um so viel nach links oben, Zeichen so weit vom Rand
FIG_GRID_COLOR = "#d9d9d9"         # Gitterlinien in Abbildungen, die nur angezeigt werden
# Punkte neben einem Text: eine Form, ein Abstand zum Text (Spur A 1.3.0), zwei Bedeutungen in zwei Farben
# (Entscheidung 56): Schritt = „weicht vom Standard ab“ (orange), Tab-Knopf/Ergebnisreiter/„Mehr ▾“ = „geladen oder
# geändert, noch nicht angesehen“ (Akzentfarbe)
MARK_COLORS = {"light": "#9A5C0B", "dark": "#E5AC62", "light-contrast": "#5E3601", "dark-contrast": "#FFC062"}
MARK_NEW_COLORS = {m: COLORS[m]["accent"] for m in COLORS}
MARK_DOT = 6                         # Durchmesser in px
MARK_GAP = 4                         # Abstand zum letzten Buchstaben in px


def mark_color():
    """Schritt-Punkt (weicht vom Standard ab)."""
    return MARK_COLORS[_look]


def mark_new_color():
    """Punkt am Tab-Knopf und Ergebnisreiter (noch nicht angesehen)."""
    return MARK_NEW_COLORS[_look]


def mark_dot_css():
    return f"background: {mark_new_color()}; border-radius: {MARK_DOT // 2}px;"
