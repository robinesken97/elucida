"""
elucida/tabs/base.py - Zusätzliche Tabs der GUI: Overlay (Messung + TD-DFT) und Fluoreszenz.
"""
from __future__ import annotations

import contextlib
import copy
import functools
import html
import math
import os
import re
import traceback
import uuid
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import yaml

from elucida.core import yamlio as YAMLIO
from matplotlib.backends.backend_agg import FigureCanvasAgg
from elucida.app.canvas_theme import register as register_canvas
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure as MplFigure
from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox,
                               QDoubleSpinBox, QFileDialog, QFontComboBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QScrollArea, QSpinBox,
                               QFrame, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget, QDialog, QDialogButtonBox, QListWidget, QMenu, QMessageBox, QPlainTextEdit, QTabWidget)

from elucida.core import color as COLOR
from elucida.core import energy_draw
from elucida.core import tables as TBL
from elucida.core import uvvis as core
from elucida.core import tddft as X
from elucida.core import figtexts as FT
from elucida.formats import calc as CALC
from elucida.core import images as IMG
from elucida.app import pace as PACE
from elucida.app import project as PRJ
from elucida.app import removal as RM
from elucida.app.i18n import T, get_lang
from elucida.app.i18n import TEXTS as TEXTS_
from elucida.app import style as STYLE
from elucida.app.style import HINT_CSS, WARN_CSS, align_forms, make_form
from elucida.si import presets as PRE
from elucida.tabs import curve_pick as CURVES
from elucida.tabs import td_texts as TD_TEXTS
from elucida.tabs import stated as SAID
from elucida.tabs.axis_ranges import OwnRanges
from elucida.tabs.layout_follow import LayoutFollow

PREVIEW_DPI = 90
PALETTE = ["#000000", "#e8231b", "#1764e8", "#1f9e4a", "#a35ce0", "#e08a00", "#00a0b0", "#8c564b"]
UNITS = [("mM", "mM"), ("uM", "µM"), ("mg/mL", "mg mL⁻¹"), ("M", "M")]     # (Schlüssel, Anzeige)


def parse_num(txt):
    txt = (txt or "").strip().replace(",", ".")
    if not txt:
        return None
    try:
        v = float(txt)
        return v if v > 0 else None
    except ValueError:
        return None


def _plain(label):
    """Achsenbeschriftung ohne Mathtext für CSV-Köpfe: 'cm$^{-1}$' -> 'cm^-1' (eine Form für alle: core.tables)."""
    return TBL.plain(label)


def error_file(ex):
    """Datei, an der ein Lesefehler hängt (`FigureTab.cache` merkt sie sich, OSError nennt sie), sonst None."""
    return getattr(ex, "elucida_file", None) or getattr(ex, "filename", None)


def write_curves_csv(path, curves, xlabel, ylabel):
    """Gezeichnete Kurven als CSV (core.tables: UTF-8 mit BOM, Komma): je Kurve ein x/y-Spaltenpaar, Werte ohne Stapelversatz
    ('val'). Lässt sich in Origin, Excel und MATLAB (readmatrix) öffnen."""
    curves = [c for c in curves if len(c["x"]) and not c.get("aux")]    # aux: Hilfslinien (z. B. Basislinien)
    cols, head = [], []
    for k, c in enumerate(curves):
        name = str(c.get("label") or c.get("tag") or f"curve {k + 1}").replace("\u200b", "")
        if c.get("names"):                                   # Punkte verschiedener Verbindungen: wem welcher gehört
            cols.append(list(c["names"]))
            head.append("name")
        cols += [np.asarray(c["x"], float), np.asarray(c.get("val", c["y"]), float)]
        head += [f"{name}: {_plain(c.get('x_csv', xlabel))}", f"{name}: {_plain(c.get('ylabel', ylabel))}"]   # eigene: Achse normiert, Werte nicht
    n = max((len(c) for c in cols), default=0)
    return TBL.write_csv(path, head, ([c[i] if i < len(c) else None for c in cols] for i in range(n)))


def table_sheets(tab):
    """Benannte Ergebnistabellen des Tabs (`STYLE.name_table`) mit Zeilen -> [(Tabelle, Blatt, Kopf, Zeilen)], genau
    wie angezeigt. Ein nie gezeigter Tab (Alles exportieren) zeichnet vorher."""
    if hasattr(tab, "ensure_rendered"):
        main = tab.main
        keep, main._restoring = getattr(main, "_restoring", False), True    # Zeichnen für die Datei: kein Rückgängig-Schritt
        try:
            tab.ensure_rendered()
        finally:
            main._restoring = keep
    out = []
    for g in tab.findChildren(STYLE.FitGrid):
        if g.export_name and g.rowCount() and not g.isHidden():
            head, rows = g.file_table()                # Kopf englisch, Zellen genau wie angezeigt
            out.append((g, g.sheet or g.export_name, head, rows))
    return out


# Kurven-CSVs eines Exports (Endung -> Blatt der Mappe): Abbildungsdaten, Abklingkurve, Linienspektrum, PXRD, NICS-Scan
CURVE_CSV = {"_data.csv": "data", "_decay.csv": "data decay", "_electrolysis.csv": "data electrolysis", "_sticks.csv": "data sticks",
             "_pxrd_calculated.csv": "data PXRD", "_NICS_scan.csv": "data NICS scan"}


def curve_csvs(files):
    """[(Blatt, Pfad)] der Kurven-CSVs unter `files` (Reihenfolge des Exports)."""
    out = []
    for p in map(Path, files):
        suf = next((s for s in CURVE_CSV if p.name.endswith(s) and not p.name.endswith("_crystal_data.csv")), None)
        if suf and p.is_file():
            out.append((CURVE_CSV[suf], p))
    return out


def table_files(tab, base, done=()):
    """Entscheidung 170: jede Ergebnistabelle hat eine Datei. Benannte Tabellen mit eigener CSV -> <base>_<Name>.csv
    (Rohwerte), alle zusammen -> <base>_tables.xlsx (Zahlen wie angezeigt), dazu die Kurven-CSVs als Blätter „data“
    (auch ohne Ergebnistabelle). Schreibt der Tab die Mappe selbst (`done` enthält sie: X-Ray), kommen die Kurven
    dort hinzu. -> neue Dateien"""
    base = Path(base)
    items, out = table_sheets(tab), []
    for g, _, _, _ in items:
        if g.csv:
            head, raw = g.file_table(raw=True)
            out.append(TBL.write_csv(base.with_name(f"{base.name}_{g.export_name}.csv"), head, raw))
    xl = base.with_name(base.name + "_tables.xlsx")
    curves = curve_csvs(done)
    own = next((Path(p) for p in done if Path(p).name == xl.name), None)
    from elucida.si import excel as XL
    if own is not None:
        if curves:
            from openpyxl import load_workbook
            wb = load_workbook(own, rich_text=True)       # sonst gingen Kursiv/Indizes der X-Ray-Blätter verloren
            XL.add_data_sheets(wb, curves)
            wb.save(own)
    elif items or curves:
        out.append(XL.write_tables(xl, [(s, h, r) for _, s, h, r in items], curves))
    return out


def reset_button(reset_layout, reset_defaults, clear=None, clear_tip=None):
    """Knopf „Zurücksetzen“ mit Menü: nur Layout (Lage von Labels/Inset/Bildern) oder alles auf Standard; clear: dazu
    „Tab leeren“ (nur im Hauptfenster, `MainWindow.clear_tab`). Ohne Abbildung (Synthese, NMR, Verbindung): beide None,
    nur „Tab leeren“; clear_tip: eigener Tooltip dafür."""
    b = QPushButton(STYLE.icon("reset"), T("btn_reset"))
    m = QMenu(b)
    tips = []
    if reset_layout is not None:
        m.addAction(T("btn_reset_layout"), reset_layout)
        a = m.addAction(T("btn_reset_defaults"), reset_defaults)
        a.setToolTip(T("btn_reset_defaults_tip"))
        tips.append(T("btn_reset_defaults_tip"))
    if clear is not None:
        a = m.addAction(T("btn_clear_tab"), clear)
        a.setToolTip(clear_tip or T("btn_clear_tab_tip"))
        tips.append(clear_tip or T("btn_reset_clear_tip"))
    tip = "\n".join(tips)
    m.setToolTipsVisible(True)
    b.setMenu(m)
    b.setToolTip(tip)
    return b


def color_button(color, on_pick, cell=False, small=False):
    """Farbfeld; cell: in einer Tabellenzelle mit gleichem Rand ringsum (mittig wie die übrigen Zellen); small: flaches
    Feld neben einem Buchstaben (ohne die Mindesthöhe der Knöpfe, bleibt in seiner Zeile)."""
    b = QPushButton()
    css = "margin: 6px 12px; min-height: 0px; padding: 0px; " if cell else ""   # passt in die Zeilenhöhe
    if small:
        css = "min-height: 0px; max-height: 16px; padding: 0px; border-radius: 4px; "
        b.setFixedSize(36, 18)
    elif not cell:
        b.setFixedSize(44, 22)
    b.setProperty("cellcss", css)
    b.setStyleSheet(STYLE.swatch_css(color, css))

    def pick():
        c = QColorDialog.getColor(QColor(b.property("color") or color))
        if c.isValid():
            b.setProperty("color", c.name())
            b.setStyleSheet(STYLE.swatch_css(c.name(), css))
            on_pick(c.name())
    b.setProperty("color", color)
    b.clicked.connect(pick)
    return b


ALL_TEXT_OPTS = ("fonts", "greek", "axis_sizes", "labels", "label_size", "axes_frame", "struct_frame")


def _label_line(s):
    """Text eines Labels in einer Tabellenzeile/Meldung: Zeilen mit „ · “, ohne Mathtext-Zeichen (nur Anzeige)."""
    plain = FT.to_plain(s) if "$" in str(s) else None       # Mathtext (Editor: hoch/tief, fett …): Klartext ohne ^ _ $
    if plain is not None:
        plain = re.sub(r"λ(?=(?:abs|em|ex|max)\b)", "λ_", plain)   # tiefgestellt wie im Bild (`STYLE.sci`)
        return " · ".join(" ".join(x.split()) for x in plain.splitlines() if x.strip())
    prev, s = None, str(s)
    while prev != s:                                         # \\mathit{E} (Editor, Labelstil) wie E
        prev, s = s, FT._FONT_CMD.sub(r"\1", s)
    s = _plain(s).replace("^-1", "⁻¹").replace("^2", "²").replace("\\tilde\\nu", "ṽ").replace("\\", "")
    # E$_{1/2}$, E$^{2}$$_{1/2}$ (CV, mehrere Paare): Unicode-Indizes, STYLE.sci setzt „E₁/₂“ ganz tief (sonst nur die 1)
    s = re.sub(r"\^(\d+)", lambda m: m.group(1).translate(str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")), s)
    s = re.sub(r"_1/2\b", "₁/₂", s)
    return " · ".join(" ".join(x.split()) for x in s.splitlines() if x.strip())


def label_number_notes(rows):
    """Hinweise für Labels mit Zahl, deren eigener Text vom automatischen abweicht: Tabelle, SI und Excel behalten die
    berechneten Werte (eine Zahl gehört überall gleich, hier steht im Bild bewusst etwas anderes)."""
    return [T("lab_num_differs", label=_label_line(r["auto"])) for r in rows
            if r["text"] is not None and r["text"] != r["auto"] and not r["hidden"] and re.search(r"\d", r["auto"])]


def card_rows(F):
    """Zeilen der Karte „Beschriftungen im Bild“: erst die Labels, dann die festen Texte (core.figtexts)."""
    return list(getattr(F, "label_rows", ())) + list(getattr(F, "text_rows", ())) if F is not None else []


def split_over(st, over):
    """Eintrag der Karte in den Zustand: Labels nach `label_over`, feste Texte nach `text_over` (leer = Schlüssel weg)."""
    over = over or {}
    for key, part in (("label_over", {k: v for k, v in over.items() if not FT.is_text_key(k)}),
                      ("text_over", {k: v for k, v in over.items() if FT.is_text_key(k)})):
        if part:
            st[key] = part
        else:
            st.pop(key, None)


_LABEL_EDIT = None


def _label_edit(done):
    """Feld „Eigener Text“ (mehrzeilig wie das Label): derselbe Editor wie die Vorschrift der Synthese (Nutzerwunsch
    1.5.0), gilt beim Verlassen des Felds."""
    global _LABEL_EDIT
    if _LABEL_EDIT is None:
        from elucida.tabs.synthesis import ProcEdit

        class _LabelEdit(ProcEdit):
            def __init__(self, done):
                super().__init__()
                self.done = done
                self.setAcceptRichText(True)
                self.setTabChangesFocus(True)
                STYLE.grow(self, 3 * self.fontMetrics().lineSpacing() + 18)

            def focusOutEvent(self, ev):
                super().focusOutEvent(ev)
                self.done()
        _LABEL_EDIT = _LabelEdit
    return _LABEL_EDIT(done)


def scale_bar_spin(value):
    """Zahlenfeld „Balkenlänge“ der Maßstabsbalken in µA (Stromdichte: mA cm⁻²); 0 = automatisch."""
    sp = QDoubleSpinBox(decimals=3, minimum=0.0, maximum=1e6, singleStep=1.0, value=value)
    sp.setSpecialValueText(T("auto"))
    sp.setToolTip(T("cv_scale_bar_v_tip"))
    return sp


def cap_mathtext(text):
    """Gespeicherter Text eines formatierten Unterschrift-Felds als Abbildungstext (Mathtext); altes Format
    „3b^{•+}“ (ohne $) wird gelesen."""
    text = str(text or "")
    return text if "$" in text else re.sub(r"\^\{([^}]*)\}", r"$^{\1}$", text)


def _cap_edit(done, text):
    """Feld der Bildunterschrift mit B, I, X₂, X² statt Syntax (EPR-Spezies, unslop #19): derselbe Editor wie
    „Eigener Text“, eine Zeile hoch. Liefert (Feld, Zeile mit Knöpfen); `text()` gibt den Abbildungstext."""
    from elucida.tabs import synthesis as SYN
    ed = _label_edit(done)
    ed.setFixedHeight(ed.fontMetrics().lineSpacing() + 18)
    h = FT.to_html(cap_mathtext(text)) if text else None
    if h is None:
        ed.setPlainText(text or "")
    else:
        ed.setHtml(SYN.simple_to_qt(h))
    ed.text = lambda: FT.from_html(SYN.doc_html(ed)).replace("\n", " ").strip()
    field = QWidget()
    fv = QVBoxLayout(field)
    fv.setContentsMargins(0, 0, 0, 0)
    row = QHBoxLayout()
    for b in SYN.format_buttons(ed):
        row.addWidget(b)
    row.addStretch(1)
    fv.addLayout(row)
    fv.addWidget(ed)
    return ed, field


def _row_kind(r):
    """Spalte „Element“ der Karte „Beschriftungen im Bild“: Label, eigenes Label oder die Stelle eines festen Texts
    (Rolle aus core.figtexts: 'x', 'inset.head', 'r.y', 'cbar.y', 'ax2.x' …); Einträge „nicht im Bild“ mit Zusatz."""
    if r.get("stale"):
        return T("lab_stale", el=_row_kind(dict(r, stale=False)))
    if r.get("extra"):
        return T("lab_kind_extra")
    role = r.get("role")
    if not role:
        return T("lab_kind_label")
    ax, _, part = role.rpartition(".")
    if ax.startswith("cbar"):
        return T("txt_ax_cbar")
    what = T("txt_part_" + part) if "txt_part_" + part in TEXTS_ else part
    if ax:
        m = re.fullmatch(r"ax(\d+)", ax)
        pre = T("txt_ax_n", n=int(m.group(1)) + 1) if m else T("txt_ax_" + ax) if "txt_ax_" + ax in TEXTS_ else ax
        what = f"{pre} {what}"
    return what[:1].upper() + what[1:]                       # Zellen groß wie „Label“ (ui-Prüfung „lower case cell“)


class LabelCard(QObject):
    """Karte „Beschriftungen im Bild“ (FigureTab mit LABEL_CARD, ε je Serie): Zeilen = Labels der gezeigten Abbildung
    (`F.label_rows`: Häkchen = im Bild, Text = eigener, sonst der automatische; eigener Text orange markiert). Darunter der eigene Text der gewählten
    Zeile (gilt kurz nach der letzten Änderung und beim Verlassen; leer oder wie automatisch = kein eigener Text), Zurücksetzen je Label und für alle,
    Rechtsklick auf ein Label im Bild öffnet `menu`. Zustand {Schlüssel: {"text": …, "hidden": True}} über
    get_over/set_over des Tabs (set_over zeichnet neu = ein Rückgängig-Schritt). Ausblenden betrifft nur das Bild, anders
    als „Bande im Bild“ (ε) und abgewählte IR-Banden, die auch die SI-Zeile ändern.
    Eigene Labels (Entscheidung 169): Rechtsklick auf eine freie Stelle → `popup_empty` → „Label hier einfügen“; Liste
    [{id, text, x, y, hidden}] in Achsenbruchteilen über get_extra/set_extra (Zeilen `xlab_<id>` mit "extra"); Text wie
    oben, Zurücksetzen entfernt das eigene Label, „Eigene Labels entfernen“ alle. Nie in Unterschrift oder Methodentext.
    Feste Texte (1.5.0, core.figtexts: Achsentitel, Legende, Inset …) stehen als weitere Zeilen darunter (Spalte
    „Element“). Jeder gespeicherte Eintrag merkt die Ansicht (`get_view`); Einträge dieser Ansicht, deren Text gerade nicht
    im Bild steht (Element aus, andere Daten, geänderter automatischer Text), bleiben als Zeile „nicht im Bild“ sichtbar:
    Übernehmen (auf das eine passende Element ohne eigenen Text) oder Zurücksetzen (verwerfen) – nie still verloren.
    Labels speichern die Ansicht ebenso (Robin 27.11.); alte Einträge ohne Ansicht gelten weiter, erscheinen in Tabs mit
    mehreren Ansichten aber nie als „nicht im Bild“ (unbekannt, wohin sie gehören)."""

    LIVE_MS = 600                                            # Pause nach dem Tippen, bis das Feld gilt
    hint = ""                                                # im Textfeld, solange keine Zeile gewählt ist
    compact = False                                          # schmale Karte: Knöpfe ohne Wirkung ausblenden statt grau

    def __init__(self, body, get_over, set_over, reveal=None, get_extra=None, set_extra=None, get_view=None):
        super().__init__(body)
        self.body, self.get_over, self.set_over, self.reveal = body, get_over, set_over, reveal
        self.get_view = get_view or (lambda: "")
        self.get_extra, self.set_extra = get_extra or (lambda: None), set_extra
        self.rows, self._loading = [], False
        self._ed_key = None                                  # Zeile, deren Text gerade im Feld steht
        self._ed_text = ""                                   # zuletzt ins Feld gesetzter Text: gleich = nichts getippt
        f = make_form(body)
        f.setContentsMargins(0, 0, 0, 0)
        self.table = STYLE.check_table([T("lab_col_text"), T("lab_col_what")])
        self.table.setItemDelegateForColumn(1, STYLE.RichDelegate(self.table, STYLE.sci))   # λ, ε kursiv wie überall
        hh = self.table.horizontalHeader()                   # „Element“ sichtbar vor dem Text, Spalte 1 bleibt der Text
        hh.moveSection(2, 1)
        hh.setSectionResizeMode(2, QHeaderView.Fixed)       # Breite nach allen Zeilen, auch zugeklappten (fill)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setFocusPolicy(Qt.StrongFocus)
        self.table.setToolTip(T("lab_table_tip") + "\n" + T("lab_hint"))   # Hinweis nur hier: Karte gleich hoch in DE/EN
        STYLE.empty_note(self.table, T("lab_empty"))
        STYLE.fit_check_table(self.table)
        self.table.itemChanged.connect(self._checked)
        self._open, self._grouped = {}, False               # Gruppen der Karte: auf/zu je Karte gemerkt
        self.table.cellClicked.connect(self._group_clicked)
        self.table.itemSelectionChanged.connect(self._show_row)
        f.addRow(self.table)
        from elucida.tabs import synthesis as SYN
        self._doc_html, self._qt_html = SYN.doc_html, SYN.simple_to_qt
        self.ed = _label_edit(self._commit)
        self.ed.setToolTip(T("lab_text_tip"))
        self.ed.setAccessibleName(T("lab_text"))
        field = QWidget()
        fv = QVBoxLayout(field)
        fv.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.fmt_buttons = SYN.format_buttons(self.ed)       # B, I, X₂, X² wie in der Vorschrift: keine Syntax nötig
        self.btn_sym = SYN.symbol_button(self.ed)
        for b in self.fmt_buttons + [self.btn_sym]:
            row.addWidget(b)
        # eine Regel (Windows-Bericht 1.5.0): was im Feld steht, gilt kurz nach der letzten Änderung (Tippen wie
        # Formatknöpfe; ein Rückgängig-Schritt je Pause) und beim Verlassen des Felds sofort
        self._live = QTimer(self, singleShot=True, interval=self.LIVE_MS)
        self._live.timeout.connect(self._commit)
        self.ed.textChanged.connect(self._live.start)
        row.addStretch(1)
        fv.addLayout(row)
        fv.addWidget(self.ed)
        f.addRow(T("lab_text"), field)
        self.lbl_info = STYLE.HintLabel()                    # Hinweis direkt unter dem Feld (ui.md)
        self.lbl_info.setStyleSheet(HINT_CSS)
        self.lbl_info.setWordWrap(True)
        f.addRow(self.lbl_info)
        row = QWidget()
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        self.btn_reset = QPushButton(STYLE.icon("reset"), T("lab_reset"))
        self.btn_reset.clicked.connect(lambda: self.reset(self.current()))
        self.btn_adopt = QPushButton(T("lab_adopt"))
        self.btn_adopt.clicked.connect(lambda: self.adopt(self.current()))
        self.btn_reset_all = QPushButton(T("lab_reset_all"))
        self.btn_reset_all.clicked.connect(self.reset_all)
        rl.addWidget(self.btn_reset)
        rl.addWidget(self.btn_adopt)
        rl.addWidget(self.btn_reset_all)
        f.addRow(row)
        self.btn_extra_off = QPushButton(STYLE.icon("trash"), T("lab_extra_off"))
        self.btn_extra_off.clicked.connect(lambda: self.set_extra([]))
        row = QWidget()                                      # eigene Reihe in voller Breite wie die darüber
        rl = QHBoxLayout(row)
        rl.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.btn_extra_off)
        f.addRow(row)
        row.setVisible(set_extra is not None)                # erst nach addRow: ohne Eltern würde es ein eigenes Fenster
        self.lbl_warn = STYLE.HintLabel()
        self.lbl_warn.setStyleSheet(STYLE.NOTE_CSS)
        self.lbl_warn.setWordWrap(True)
        f.addRow(self.lbl_warn)
        self._error = ""
        self.fill([])

    # -- Zustand ---------------------------------------------------------------
    def over(self):
        return copy.deepcopy(self.get_over() or {})

    def _store(self, key, **kw):
        """Teile des Eintrags setzen (Wert None = entfernen); leerer Eintrag fällt weg."""
        over = self.over()
        ident = next((r.get("id") for r in self.rows if r["key"] == key), None)
        old = over.get(key) or {}
        old = old if old.get("id", ident) == ident else {}            # gehörte einem entfernten Label (EPR)
        o = {k: v for k, v in dict(old, **kw).items() if v is not None and k not in ("id", "view")}
        if o:
            if self.get_view():                              # Ansicht des Eintrags: „nicht im Bild“ nur dort (ohne = '')
                o["view"] = self.get_view()
            over[key] = dict(o, id=ident) if ident is not None else o     # Kennung durchzählender Schlüssel (EPR)
        else:
            over.pop(key, None)
        if over != (self.get_over() or {}):
            self.set_over(over)

    def extra(self):
        return copy.deepcopy(self.get_extra() or [])

    def _store_extra(self, key, **kw):
        """Eigenes Label ändern (Wert None = entfernen); text=None löscht das Label."""
        ex = self.extra()
        for i, e in enumerate(ex):
            if f"xlab_{e['id']}" == key:
                if "text" in kw and kw["text"] is None:
                    del ex[i]
                else:
                    ex[i] = {k: v for k, v in dict(e, **kw).items() if v is not None}
                break
        if ex != (self.get_extra() or []):
            self.set_extra(ex)

    def add_at(self, xy):
        """„Label hier einfügen“ (Achsenbruchteile der Mausposition): ein Schritt, danach Text bearbeiten."""
        import uuid
        e = {"id": uuid.uuid4().hex[:8], "text": T("lab_new"), "x": round(float(xy[0]), 4), "y": round(float(xy[1]), 4)}
        self.set_extra(self.extra() + [e])
        QTimer.singleShot(0, lambda: self.edit(f"xlab_{e['id']}"))
        return e["id"]

    def current(self):
        r = self.table.currentRow()
        return self.rows[r]["key"] if 0 <= r < len(self.rows) and not self.rows[r].get("group") else None

    def row_of(self, key):
        return next((r for r in self.rows if r["key"] == key), None)

    # -- Anzeige ---------------------------------------------------------------
    GROUPS = ("labels", "axes", "inset")                     # Labels offen, der Rest zugeklappt (Nutzerwunsch Robin)

    @staticmethod
    def _group_of(r):
        role = r.get("role")
        if not role:
            return "labels"
        return "inset" if role.rpartition(".")[0] == "inset" else "axes"

    def _set_group(self, g, opened):
        """Gruppe auf-/zuklappen: Kopfzeile „▼/▶ Titel (n)“ wie die Karten (STYLE.Fold), Zeilen darunter ein/aus."""
        self._open[g] = opened
        for i, r in enumerate(self.rows):
            if r.get("group") == g:
                self.table.cellWidget(i, 0).setText(("▼  " if opened else "▶  ") + T("lab_grp_" + g) + f" ({r['n']})")
            elif r.get("group") is None and self._grouped and self._group_of(r) == g:
                self.table.setRowHidden(i, not opened)
        if self._grouped:                                    # Höhe nach sichtbaren Zeilen (wie fit_check_table)
            self.table.setFixedHeight(STYLE.rows_height(self.table, self.table.property("maxrows") or 6))

    def _group_clicked(self, row, col):
        if 0 <= row < len(self.rows) and self.rows[row].get("group"):
            g = self.rows[row]["group"]
            self._set_group(g, not self._open.get(g, g == "labels"))

    def _reveal_key(self, key):
        """Zeile wählen (Rechtsklick im Bild, „Text bearbeiten“): ihre Gruppe dafür aufklappen."""
        r = self.row_of(key)
        if r is not None and self._grouped and not self._open.get(self._group_of(r), False):
            self._set_group(self._group_of(r), True)

    def fill(self, rows):
        """Zeilen aus der gezeigten Abbildung (nach jedem Zeichnen); mehr als eine Art (Labels, Achsen und Legende,
        Inset): gruppiert, je Gruppe eine Kopfzeile zum Auf-/Zuklappen."""
        keep = self.current()
        rows = list(rows) + self._stale_rows(rows)
        by = {}
        for r in rows:
            by.setdefault(self._group_of(r), []).append(r)
        self._grouped = len(by) > 1
        self.rows = rows if not self._grouped else [
            x for g in self.GROUPS if g in by for x in [{"key": "grp:" + g, "group": g, "n": len(by[g]), "auto": "",
                                                        "text": None, "hidden": False, "role": None, "id": None}] + by[g]]
        self._loading = True
        self.table.blockSignals(True)
        self.table.clearSpans()
        self.table.setRowCount(0)
        for r in self.rows:
            if r.get("group"):
                i = self.table.rowCount()
                self.table.insertRow(i)
                lab = QLabel("")                             # Kopf über alle Spalten; Klick geht an die Tabelle
                lab.setAttribute(Qt.WA_TransparentForMouseEvents)
                lab.setToolTip(T("lab_grp_tip"))
                lab.setStyleSheet("font-weight: 600; padding-left: 10px;")
                lab.setLayoutDirection(Qt.LeftToRight)
                self.table.setCellWidget(i, 0, lab)
                self.table.setSpan(i, 0, 1, self.table.columnCount())   # über alle Spalten (auch die verschobene)
                continue
            STYLE.check_row(self.table, r["key"], [_label_line(r["text"] if r["text"] is not None else r["auto"]),
                                                   _row_kind(r)], checked=not r["hidden"])
            it = self.table.item(self.table.rowCount() - 1, 1)
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.table.item(self.table.rowCount() - 1, 2).setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)  # ganze Zeile grau
            if r.get("stale"):                               # nicht im Bild: Häkchen ohne Wirkung, Hinweis im Tooltip
                self.table.item(self.table.rowCount() - 1, 0).setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                it.setForeground(QColor("#8a8a8a"))
                it.setToolTip(T("lab_stale_tip"))
            elif r.get("extra"):
                it.setToolTip(T("lab_extra_tip"))
            elif r["text"] is not None:                      # eigener Text: markiert wie überschriebene Zellen im Vergleich
                it.setForeground(QColor(STYLE.colors()["note"]))
                it.setToolTip(T("lab_auto", t=_label_line(r["auto"])))
        STYLE.fit_check_table(self.table)
        self.table.resizeColumnToContents(2)                 # noch alle Zeilen sichtbar: Breite passt auch aufgeklappt
        for g in self.GROUPS:
            if g in by:
                self._set_group(g, self._open.get(g, g == "labels"))
        self.table.blockSignals(False)
        i = next((i for i, r in enumerate(self.rows) if r["key"] == keep), -1)
        if i >= 0:
            self.table.selectRow(i)
        self._loading = False
        any_ = bool(self._resettable())
        self.btn_reset_all.setEnabled(any_)
        self.btn_reset_all.setToolTip(T("lab_reset_all_tip") if any_ else T("lab_reset_none"))
        self.btn_extra_off.setEnabled(bool(self.get_extra()))
        self.btn_extra_off.setToolTip(T("lab_extra_off_tip") if self.get_extra() else T("lab_extra_none"))
        self.lbl_warn.setText(self._error)                   # Abweichung von Tabelle/SI: Hinweis unter der Vorschau
        self._show_row()

    def _resettable(self):
        """Schlüssel, die „Alle zurücksetzen“ leert: nur die der gezeigten Ansicht (Zeilen der Karte samt „nicht im
        Bild“); andere Ansichten und Seiten behalten ihre Texte (Robin 27.11.)."""
        mine = {r["key"] for r in self.rows}
        return {k for k in self.over() if k in mine}

    def reset_all(self):
        drop = self._resettable()
        if drop:
            self.set_over({k: o for k, o in self.over().items() if k not in drop})

    def _stale_rows(self, rows):
        """Gespeicherte Einträge dieser Ansicht, deren Text gerade nicht im Bild steht (Zeilen „nicht im Bild“)."""
        shown, view, out = {r["key"] for r in rows}, self.get_view(), []
        for k, o in (self.get_over() or {}).items():
            # Ansicht ohne Eintrag = '' (Tabs mit einer Ansicht, alte Projekte): alte Labels in Tabs mit mehreren
            # Ansichten erscheinen deshalb nie als „nicht im Bild“ (unbekannt, wo sie hingehörten)
            if k in shown or not isinstance(o, dict) or k.startswith("xlab_") or o.get("view", "") != view:
                continue
            role, auto = FT.key_auto(k) if FT.is_text_key(k) else (None, "")
            text = o.get("text") if isinstance(o.get("text"), str) else None
            out.append({"key": k, "auto": auto, "text": text, "hidden": bool(o.get("hidden")), "role": role,
                        "id": o.get("id"), "stale": True})
        return out

    def _adopt_target(self, r):
        """Das eine gezeigte Element derselben Art ohne eigenen Text (Achsentitel: dieselbe Rolle) oder None."""
        if not r or not r.get("stale") or not FT.is_text_key(r["key"]):   # Labels: welches, wäre geraten
            return None
        c = [x for x in self.rows if not x.get("stale") and not x.get("extra") and x.get("role") == r.get("role")
             and x["text"] is None and not x["hidden"]]
        return c[0] if len(c) == 1 else None

    def adopt(self, key):
        """„Übernehmen“: eigener Text/Ausblenden eines Eintrags „nicht im Bild“ auf das passende gezeigte Element."""
        r = self.row_of(key)
        t = self._adopt_target(r)
        if t is None:
            return
        over = self.over()
        o = {k: v for k, v in (over.pop(key, None) or {}).items() if k not in ("id", "view")}
        if self.get_view():
            o["view"] = self.get_view()
        over[t["key"]] = dict(o, id=t["id"]) if t.get("id") is not None else o
        self.set_over(over)

    def _show_row(self):
        key = self.current()
        r = self.row_of(key)
        own = bool(r and (r["text"] is not None or r["hidden"] or r.get("extra") or r.get("stale")))
        tgt = self._adopt_target(r)
        self.btn_adopt.setEnabled(tgt is not None)
        if self.compact:
            self.btn_adopt.setVisible(tgt is not None)
            self.btn_extra_off.setVisible(self.btn_extra_off.isEnabled())
        self.btn_adopt.setToolTip(T("lab_adopt_tip", el=_row_kind(tgt)) if tgt is not None else
                                  T("lab_adopt_none") if r and r.get("stale") else T("lab_adopt_only"))
        self.btn_reset.setEnabled(own)
        self.btn_reset.setToolTip(T("lab_stale_reset_tip") if r and r.get("stale") else
                                  T("lab_extra_reset_tip") if r and r.get("extra") else T("lab_reset_tip") if own
                                  else T("lab_reset_none" if r else "lab_pick_first"))
        for w_ in [self.ed, self.btn_sym] + self.fmt_buttons:   # Feld und Formatknöpfe zusammen
            w_.setEnabled(r is not None and not r.get("stale"))
        typed = self._value() != self._ed_text
        # Feld zeigt schon den gespeicherten Text (eben übernommen): nicht neu laden, sonst spränge beim Tippen der Cursor
        src = r.get("src") if r is not None and r.get("role") else None
        shown = r is not None and key == self._ed_key and ((r["text"] or "") == self._ed_text.rstrip()
                                                          or (src is not None and src == self._ed_src))
        if not self.ed.hasFocus() or key != self._ed_key or not (typed or shown):   # Getipptes nie überschreiben
            self._ed_key = key
            # ohne eigenen Text bleibt das Feld leer, der automatische Text steht lesbar als Platzhalter (keine
            # Mathtext-Quelle, ein unveränderter Vorschlag wird nie eigener Text)
            self.ed.blockSignals(True)
            # Achsentitel, Legende …: gesetzter Text zum Weiterbearbeiten. Labels mit Zahlen bleiben leer (ein eigener
            # Text fröre den Messwert ein)
            self._ed_src = src
            self._load_ed(src or ("" if r is None or r["text"] is None else r["text"]), exact=bool(src))
            self.ed.setPlaceholderText(self.hint if r is None else "" if r["text"] is not None else
                                       "\n".join(_label_line(x) for x in str(r["auto"]).splitlines() if x.strip()))
            self.ed.blockSignals(False)
        for b in self.fmt_buttons:                           # Quelltext (\frac …): Format bliebe ohne Wirkung
            b.setEnabled(r is not None and not r.get("stale") and not getattr(self, "_raw", False))
        self.lbl_info.setText(T("lab_stale_info", t=_label_line(r["auto"] or r["text"] or "")) if r and r.get("stale") else
                              T("lab_extra_tip") if r and r.get("extra") else
                              T("lab_auto", t=_label_line(r["auto"])) if r and r["text"] is not None else "")

    # -- Eingaben --------------------------------------------------------------
    def _checked(self, item):
        if self._loading or item.column() != 0 or not isinstance(item.data(Qt.UserRole), str):   # Gruppenkopf
            return
        key, hidden = item.data(Qt.UserRole), item.checkState() != Qt.Checked
        st = self._store_extra if key.startswith("xlab_") else self._store
        QTimer.singleShot(0, lambda: st(key, hidden=True if hidden else None))   # nach dem Klick neu zeichnen

    def _value(self):
        """Feldinhalt als Abbildungstext (Mathtext aus fett/kursiv/tief/hoch, sonst wörtlich). Alter Text, der nur als
        Quelltext im Feld steht (\\frac …), bleibt Quelltext: sein $…$ gilt weiter als Formel."""
        if getattr(self, "_raw", False):
            return self.ed.toPlainText()
        return FT.from_html(self._doc_html(self.ed), exact=self._exact)

    _ed_src = None
    _exact = False                                           # Feld war mit dem gesetzten Text vorausgefüllt

    def _load_ed(self, text, exact=False):
        """Text ins Feld: formatiert (alte $…$-Texte auch), was sich nicht zeigen lässt (\\frac …) als Quelltext.
        Merkt den Feldinhalt: unverändert übernommen ändert nichts (kein Rückgängig-Schritt, keine neue Schreibweise)."""
        from PySide6.QtGui import QTextCharFormat
        h = FT.to_html(text, sym=exact) if text else None
        self._exact = exact and h is not None
        self.ed.clear()
        self.ed.setCurrentCharFormat(QTextCharFormat())     # kein Tief/Kursiv vom vorigen Text am Cursor
        self._raw = bool(text) and h is None
        if h is None:
            self.ed.setPlainText(text or "")
        else:
            self.ed.setHtml(self._qt_html(h))
        self._ed_text = self._value()

    def _commit(self):
        self._live.stop()
        key = self._ed_key                                   # die Zeile, für die der Text im Feld steht
        r = self.row_of(key)
        val = self._value()
        if self._loading or r is None or val == self._ed_text:   # nichts getippt: alter Feldtext
            return                                           # darf nach Zurücksetzen nicht zurückkommen
        prev, self._ed_text = self._ed_text, val             # übernommen: nach Zurücksetzen nicht noch einmal
        text = val.rstrip()
        if r.get("extra"):                                   # eigenes Label: leer = entfernen
            text = text if text.strip() else None
            if text is not None and not core.label_text_ok(text):
                self._ed_text = prev                         # abgelehnt: Getipptes bleibt im Feld
                self._error = T("lab_bad_math")
                self.lbl_warn.setText(self._error)
                return
            self._error = ""
            if text != r["text"]:
                self._store_extra(key, text=text)
            return
        same = {r["auto"], FT.from_html(FT.to_html(r.get("auto_src") or "", sym=True) or "", exact=True)}
        text = None if not text.strip() or text in same else text
        if text is not None and not core.label_text_ok(text):
            self._ed_text = prev
            self._error = T("lab_bad_math")
            self.lbl_warn.setText(self._error)
            return
        self._error = ""
        if text != r["text"]:
            self._store(key, text=text)

    def reset(self, key):
        if key and key.startswith("xlab_"):
            self._store_extra(key, text=None)
        elif key:
            self._store(key, text=None, hidden=None)

    def edit(self, key):
        """„Text bearbeiten“: Karte zeigen, Zeile wählen, Feld fokussieren."""
        if self.ed.hasFocus():                               # Text der bisherigen Zeile erst übernehmen
            self._commit()
        i = next((i for i, r in enumerate(self.rows) if r["key"] == key), -1)
        if i < 0 or self.rows[i].get("group"):
            return
        self._reveal_key(key)
        if self.reveal is not None:
            self.reveal(self.body)
        self.table.selectRow(i)
        p = self.body.parentWidget()
        while p is not None and not isinstance(p, QScrollArea):
            p = p.parentWidget()
        if p is not None:                                    # linke Spalte bis zum Feld rollen
            p.ensureWidgetVisible(self.ed)
        self.ed.setFocus()
        self.ed.selectAll()

    def menu(self, key):
        """Kontextmenü eines Labels im Bild (ohne exec, damit der Selbsttest es prüfen kann)."""
        m = QMenu(self.body)
        r = self.row_of(key)
        m.addAction(T("lab_menu_edit"), lambda: self.edit(key))
        if key.startswith("xlab_"):
            m.addAction(T("lab_menu_hide"), lambda: self._store_extra(key, hidden=True))
            m.addAction(T("lab_menu_remove"), lambda: self.reset(key))
            return m
        m.addAction(T("lab_menu_hide"), lambda: self._store(key, hidden=True))
        a = m.addAction(T("lab_menu_reset"), lambda: self.reset(key))
        a.setEnabled(bool(r and (r["text"] is not None or r["hidden"])))
        return m

    def select(self, key):
        """Zeile des Schlüssels in der Karte wählen (Rechtsklick im Bild)."""
        i = next((i for i, r in enumerate(self.rows) if r["key"] == key), -1)
        if i >= 0 and not self.rows[i].get("group"):
            self._reveal_key(key)
            self.table.selectRow(i)

    def popup(self, key):
        from PySide6.QtGui import QCursor
        if self.row_of(key) is not None:
            self.select(key)
            self.menu(key).exec(QCursor.pos())

    def menu_empty(self, xy):
        m = QMenu(self.body)
        m.addAction(T("lab_menu_add"), lambda: self.add_at(xy))
        return m

    def popup_empty(self, xy):
        """Rechtsklick auf eine freie Stelle der Vorschau (xy in Achsenbruchteilen)."""
        from PySide6.QtGui import QCursor
        if self.set_extra is not None:
            self.menu_empty(xy).exec(QCursor.pos())


class LateLabels:
    """Stellvertreter einer `LabelCard` in der neuen Oberfläche: merkt sich die Zeilen der Abbildung, Liste und Editor (45 Widgets)
    entstehen erst, wenn jemand sie braucht. make() -> LabelCard; danach reicht er alles an sie weiter."""
    body = None

    def __init__(self, make, get_over, get_view):
        self.make, self.get_over, self.get_view, self.card, self._shown = make, get_over, get_view, None, []

    def real(self):
        if self.card is None:
            self.card = self.make()
            self.card.fill(self._shown)
        return self.card

    def fill(self, rows):
        self._shown = list(rows)
        if self.card is not None:
            self.card.fill(rows)

    @property
    def rows(self):
        return self._shown + LabelCard._stale_rows(self, self._shown) if self.card is None else self.card.rows

    def popup(self, key):                                    # an die Abbildung gebunden: erst beim Rechtsklick bauen
        self.real().popup(key)

    def popup_empty(self, xy):
        self.real().popup_empty(xy)

    def __getattr__(self, name):
        return getattr(self.real(), name)


def move_extra_labels(extra, layout):
    """Gezogene eigene Labels (`xlab_<id>` im gemeldeten Layout): Lage in den Eintrag (Achsenbruchteile, gilt für jede
    Exportgröße) statt ins Layout je Größe; entfernt die Schlüssel aus layout. -> neue Liste oder None (keins bewegt)."""
    moved = {k[5:]: layout.pop(k) for k in [k for k in layout if k.startswith("xlab_")]}
    if not moved:
        return None
    return [dict(e, x=round(float(moved[e["id"]][0]), 4), y=round(float(moved[e["id"]][1]), 4)) if e["id"] in moved else e
            for e in extra or []]


class TextFormatCard(QWidget):
    """Inhalt der Karte „Schrift und Rahmen“ (Menü Format) am Ende des Schritts Darstellung; früher ein Dialog
    (Nutzerwunsch 2026-11-11: keine Popups). Zeigt nur, was der Tab im Bild hat (`opts` = TEXT_OPTS). Chip „Nur dieser
    Tab“ = eigenes Format (`main.tab_fmt[key]`), sonst der Standard aller Tabs (`main.text_fmt`). Jede Änderung gilt
    sofort (`main.update_text_format`: alle Tabs neu, ein Rückgängig-Schritt); Zahlenfelder gesammelt nach kurzer Pause.
    Die Karte selbst (`box`) baut der Tab: Klappkarte (QGroupBox + Fold) bzw. im ε-Tab eine Karte wie dort üblich."""

    def __init__(self, main, key, opts, tab=None):
        super().__init__()
        self.main, self.key, self.fold, self.box, self.tab = main, key, None, None, tab
        self._loading, self._pending = False, {}
        self.timer = PACE.RenderTimer(self, 350)
        self.timer.timeout.connect(self.flush)
        lk = f"tf_grp_labels_{key}"
        from elucida.app.i18n import TEXTS
        label_tip = T(lk if lk in TEXTS else "tf_grp_labels")
        f = make_form(self)
        f.setContentsMargins(0, 0, 0, 0)
        self.cb_own = QCheckBox(T("tf_own"))
        self.cb_own.toggled.connect(self._own_toggled)
        row = QHBoxLayout()
        row.addWidget(self.cb_own)
        row.addStretch(1)
        f.addRow(T("tf_scope"), row)
        hint = STYLE.HintLabel(T("tf_own_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet(STYLE.HINT_CSS)                # Hinweise grau wie überall
        f.addRow(hint)
        self.cmb_font = self.cmb_sym = self.cb_greek = self.sp_size = self.cb_bold = self.cb_italic = None
        self.btn_color = self.cb_axes = self.cb_struct = None
        if "fonts" in opts:
            self.cmb_font = QFontComboBox()
            self.cmb_font.currentFontChanged.connect(lambda fn: self._set("font", fn.family()))
            f.addRow(T("tf_font"), self.cmb_font)
            if "greek" in opts:
                self.cmb_sym = QFontComboBox()
                self.cmb_sym.currentFontChanged.connect(lambda fn: self._set("symbol_font", fn.family()))
                f.addRow(T("tf_symbol_font"), self.cmb_sym)
                self.cb_greek = QCheckBox(T("tf_greek_c"))
                self.cb_greek.setProperty("chip_here", True)      # gehört zur Symbolschrift darüber
                self.cb_greek.toggled.connect(lambda on: self._set("greek", on))
                f.addRow(self.cb_greek)
        self.sp_sizes = {}                                # Achsentitel, -zahlen, Legende (core.SIZE_KEYS), 0 = auto
        if "axis_sizes" in opts:
            for k_ in core.SIZE_KEYS:
                sp = QDoubleSpinBox(decimals=1, minimum=0, maximum=40, singleStep=0.5, suffix=" pt")
                sp.setSpecialValueText(T("tf_auto"))
                tk_ = f"tf_{k_}_tip_{key}"                # X-Ray/DFT: wo die Größen wirken (Achsen nur auf Seiten)
                sp.setToolTip(T(tk_ if tk_ in TEXTS else f"tf_{k_}_tip"))
                sp.valueChanged.connect(lambda v, k_=k_: self._set(k_, v))
                f.addRow(T(f"tf_{k_}"), sp)
                self.sp_sizes[k_] = sp
        if "labels" in opts:
            if "label_size" in opts:
                self.sp_size = QDoubleSpinBox(decimals=1, minimum=0, maximum=40, singleStep=0.5, suffix=" pt")
                self.sp_size.setSpecialValueText(T("tf_auto"))
                self.sp_size.setToolTip(label_tip)
                self.sp_size.valueChanged.connect(lambda v: self._set("label_pt", v))
                f.addRow(T("tf_label_size_row"), self.sp_size)
            self.cb_bold, self.cb_italic = QCheckBox(T("tf_bold")), QCheckBox(T("tf_italic"))
            row = QHBoxLayout()
            for k_, cb in (("bold", self.cb_bold), ("italic", self.cb_italic)):
                cb.setToolTip(label_tip)
                cb.toggled.connect(lambda on, k_=k_: self._set(k_, on))
                row.addWidget(cb)
            row.addStretch(1)
            f.addRow(T("tf_label_style"), row)
            self.btn_color = color_button(core.TEXT_DEFAULTS["color"], lambda c: self._set("color", c))
            self.btn_color.setToolTip(label_tip)
            row = QHBoxLayout()                               # Farbfeld in normaler Größe, nicht über die ganze Spalte
            row.addWidget(self.btn_color)
            row.addStretch(1)
            f.addRow(T("tf_label_color"), row)
        frames = [(k_, QCheckBox(T(t_))) for k_, t_ in (("axes_frame", "tf_axes_frame_c"),
                                                        ("struct_frame", "tf_struct_frame_c")) if k_ in opts]
        if frames:
            row = QHBoxLayout()
            for k_, cb in frames:
                cb.toggled.connect(lambda on, k_=k_: self._set(k_, on))
                row.addWidget(cb)
            row.addStretch(1)
            f.addRow(T("tf_grp_frames"), row)
            fr = dict(frames)
            self.cb_axes, self.cb_struct = fr.get("axes_frame"), fr.get("struct_frame")
        self.sp_line = self.sp_axis = None
        if tab is not None:                               # Linien (R8): wie die Schrift global oder „Nur dieser Tab“
            self.sp_line = QDoubleSpinBox(decimals=2, minimum=0.25, maximum=4.0, singleStep=0.25, suffix=" ×")
            self.sp_line.setToolTip(T("tf_line_w_tip"))
            self.sp_line.valueChanged.connect(lambda v: self._set("line_w", v))
            f.addRow(T("tf_line_w"), self.sp_line)
            self.sp_axis = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=3.0, singleStep=0.25, suffix=" pt")
            self.sp_axis.setSpecialValueText(T("tf_auto"))
            self.sp_axis.setToolTip(T("tf_axis_w_tip"))
            self.sp_axis.valueChanged.connect(lambda v: self._set("axis_w", v))
            f.addRow(T("tf_axis_w"), self.sp_axis)
        self.role_btns, self._role_rows = {}, []
        for k_, d_, lab_ in (getattr(tab, "COLOR_ROLES", ()) if tab is not None else ()):   # feste Farben des Tabs
            b_ = color_button(d_, lambda c, k_=k_, d_=d_: self._set_role(k_, d_, c))
            row = QHBoxLayout()                           # Farbfeld in normaler Größe, wie die Schriftfarbe
            row.addWidget(b_)
            row.addStretch(1)
            f.addRow(T(lab_), row)
            self.role_btns[k_] = (b_, d_)
            self._role_rows.append((f, row))
        b = QPushButton(T("tf_defaults"))
        b.clicked.connect(self.restore_defaults)
        b.setFixedWidth(STYLE.VALUE_W)                    # einzelner Knopf: ganze Wertespalte
        f.addRow("", b)
        self.load()

    def own(self):
        return self.key in self.main.tab_fmt

    def current(self):
        """Werte der bearbeiteten Ebene: eigenes Format des Tabs oder der Standard aller Tabs."""
        return self.main.text_format(self.key) if self.own() else {**core.TEXT_DEFAULTS, **self.main.text_fmt}

    def differs(self):
        """„(geändert)“ am Titel: eigenes Format, Abweichung vom Standard oder eigene Linien des Tabs."""
        return self.own() or self.main.text_format(self.key) != core.TEXT_DEFAULTS or \
            (self.tab is not None and any(k in self.tab.st for k in style_keys(self.tab)))   # Farben je Abbildung

    def load(self):
        """Zustand -> Felder (ohne Signale: Laden ist keine Änderung)."""
        if self._pending:
            return
        tf = self.current()
        self._loading = True
        try:
            self.cb_own.setChecked(self.own())
            for cmb, k_ in ((self.cmb_font, "font"), (self.cmb_sym, "symbol_font")):
                if cmb is not None:
                    cmb.setCurrentFont(QFont(tf[k_]))
            if self.cmb_sym is not None:
                self.cb_greek.setChecked(bool(tf["greek"]))
                self.cmb_sym.setEnabled(bool(tf["greek"]))
            if self.sp_size is not None:
                self.sp_size.setValue(tf["label_pt"] or 0)
            for k_, sp in self.sp_sizes.items():
                sp.setValue(tf.get(k_) or 0)
            for cb, k_ in ((self.cb_bold, "bold"), (self.cb_italic, "italic"), (self.cb_axes, "axes_frame"),
                           (self.cb_struct, "struct_frame")):
                if cb is not None:
                    cb.setChecked(bool(tf[k_]))
            if self.btn_color is not None:
                b = self.btn_color
                b.setProperty("color", tf["color"])
                b.setStyleSheet(STYLE.swatch_css(tf['color'], b.property('cellcss') or ''))
            for sp, k_ in ((self.sp_line, "line_w"), (self.sp_axis, "axis_w")):
                if sp is not None:
                    sp.setValue(float(tf.get(k_, LINE_DEFAULTS[k_])))
        finally:
            self._loading = False
        self.sync_roles()
        if self.fold is not None:
            self.fold.refresh()

    def sync_roles(self):
        """Farbknöpfe ohne Wirkung im gezeigten Bild (`roles_idle` des Tabs: Rolle -> Grund, z. B. H-Cell mit mehreren
        Messungen) bleiben sichtbar, aber ausgegraut und nicht drückbar; der Tooltip nennt den Grund (R8, Entscheidung 155)."""
        idle = getattr(self.tab, "_roles_shown_idle", None) or {}
        grey = QColor(STYLE.colors()["disabled"])
        for k_, (b_, d_) in self.role_btns.items():
            why, c_ = idle.get(k_), role_color(self.tab.st, k_, d_)
            b_.setProperty("color", c_)
            b_.setEnabled(not why)
            b_.setToolTip(T(why) if why else "")
            q_ = QColor(c_)                               # ausgegraut: 30 % Farbe im Grau deaktivierter Texte (hell und dunkel)
            show = QColor(*(round(0.3 * a + 0.7 * b) for a, b in zip(q_.getRgb()[:3], grey.getRgb()[:3]))).name() \
                if why else c_
            edge = STYLE.colors()["border_strong"] if why else "#777"
            b_.setStyleSheet(f"{b_.property('cellcss') or ''}background-color: {show}; border: 1px solid {edge};")

    def showEvent(self, ev):
        super().showEvent(ev)
        self.load()                                       # ein anderer Tab kann den Standard inzwischen geändert haben

    def _set(self, key, value):
        if self._loading:
            return
        if key == "greek" and self.cmb_sym is not None:
            self.cmb_sym.setEnabled(bool(value))
        self._pending[key] = value
        self.timer.start()

    def flush(self):
        """Gesammelte Änderungen übernehmen (Selbsttest ruft das direkt)."""
        self.timer.stop()
        changes, self._pending = self._pending, {}
        if changes:
            self.main.update_text_format(self.key if self.own() else None, changes)

    def _own_toggled(self, on):
        if self._loading:
            return
        self.flush()
        self.main.set_own_text_format(self.key, on)

    def _set_role(self, key, default, color):
        """Farbe einer Rolle (Stilkarte): gilt sofort; der Standard selbst = kein Schlüssel."""
        if self._loading or self.tab is None:
            return
        if color.lower() == default.lower():
            self.tab.st.pop(key, None)
        else:
            self.tab.st[key] = color
        self.tab.timer.start()
        if self.fold is not None:
            self.fold.refresh()

    def restore_defaults(self):
        self._pending = {}
        self.timer.stop()
        if self.tab is not None and any(k in self.tab.st for k in style_keys(self.tab)):
            for k in style_keys(self.tab):
                self.tab.st.pop(k, None)
            self.tab.timer.start()
            self.load()
        self.main.update_text_format(self.key if self.own() else None,
                                     dict(core.TEXT_DEFAULTS, **dict.fromkeys(core.SIZE_KEYS, 0.0)))


# ---------------------------------------------------------------------------- Anleitung im leeren Tab
README_URL = "https://github.com/robinesken97/elucida/blob/main/"
MANUAL = {"de": "docs/manual.de.md", "en": "docs/manual.en.md"}
# Handbuch-Abschnitt je Tab (Deutsch, Englisch) – Überschriften wie in docs/manual.*.md (Selbsttest prüft das)
GUIDE_HEAD = {"compound": ("Verbindung", "Compound"), "syn": ("Synthese-Tab", "Synthesis tab"), "nmr": ("NMR-Tab", "NMR tab"),
              "irms": ("IR + EA-Tab", "IR + EA tab"), "hrms": ("HRMS-Tab", "HRMS tab"), "hplc": ("HPLC + TGA-Tab", "HPLC + TGA tab"), "eps": ("UV-Vis-(ε)-Tab", "UV-Vis (ε) tab"),
              "overlay": ("TD-DFT-Tab", "TD-DFT tab"), "fluo": ("Fluoreszenz-Tab", "Fluorescence tab"),
              "uvkin": ("UV-Vis-Kinetik-Tab", "UV-Vis kinetics tab"),
              "cv": ("CV-Tab (Cyclovoltammetrie)", "CV tab (cyclic voltammetry)"),
              "sec": ("SEC-Tab (Spektroelektrochemie)", "SEC tab (spectroelectrochemistry)"),
              "hcell": ("H-Cell-Tab (Laden und Entladen)", "H-Cell tab (charge–discharge cycling)"),
              "epr": ("EPR-Tab (CW-EPR)", "EPR tab (CW EPR)"), "xray": ("X-Ray-Tab", "X-Ray tab"),
              "dft": ("DFT-Tab", "DFT tab"), "path": ("Reaktionspfad", "Reaction path"), "other": ("Weitere-Tab", "Other tab"),
              "compare": ("Vergleich (Projekt)", "Comparison (project)")}


def gh_anchor(heading):
    """Anker einer Markdown-Überschrift wie bei GitHub: klein, Satzzeichen weg, Leerzeichen -> „-“."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def guide_url(key):
    de = get_lang() == "de"
    return README_URL + MANUAL["de" if de else "en"] + "#" + gh_anchor(GUIDE_HEAD[key][0 if de else 1])


def guide_html(key, texts=None, panel=False):
    """Anleitung für einen leeren Tab: was herauskommt, welche Dateien, Schritte, Link zur README. texts: (Titel, Dateien,
    Schritte) statt der Texte zum Schlüssel. panel: Schritte mit den Namen der neuen Oberfläche, falls sie dort anders heißen."""
    steps = f"guide_{key}_pan" if panel and f"guide_{key}_pan" in TEXTS_ else f"guide_{key}_steps"
    title, files = (f"guide_{key}_pan_{k}" if panel and f"guide_{key}_pan_{k}" in TEXTS_ else f"guide_{key}_{k}"
                    for k in ("title", "files"))
    title, files, todo = texts or (T(title), T(files), T(steps))
    # Schritte als Tabelle: Nummer bündig mit Titel und Link, umbrochener Text bündig mit seiner ersten Zeile
    steps = "".join(f"<tr><td style='padding:0 6px 4px 0'>{i}.</td><td style='padding:0 0 4px 0'>{STYLE.sci(s)}</td></tr>"
                    for i, s in enumerate(todo.split("\n"), 1))
    body = (f"<p style='font-size:15px'><b>{STYLE.sci(title)}</b></p>"
            f"<p style='color:{STYLE.colors()['text2']}'>{STYLE.sci(files)}</p>"
            f"<table cellspacing='0' cellpadding='0' style='margin-top:8px'>{steps}</table>"
            f"<p><a href='{guide_url(key)}'>{html.escape(T('guide_more'))}</a></p>")
    return body


_BIG = ()          # Felder, die auf Ergebnisseiten mit der Höhe wachsen (gesetzt beim ersten Aufruf)


def _buttons_of(w):
    """Knopf -> [Knopf]; Container, der nur Knöpfe enthält -> diese Knöpfe; sonst None."""
    if isinstance(w, QPushButton):
        return [w]
    lay = w.layout() if w is not None else None
    if lay is None:
        return None
    ws = [STYLE.item_at(lay, j).widget() for j in range(lay.count()) if STYLE.item_at(lay, j).widget() is not None]
    return ws if ws and all(isinstance(x, QPushButton) for x in ws) else None


PAGE_INSET = (14, 0, 14, 14)        # rechte Seite: Rand um Abbildung, Anleitung und Ergebniskarten (Entwurf; oben 12 an der Seite)
PAGE_TOP = 12


def page_wrap(widget):
    """Seite der rechten Spalte mit den Rändern des Entwurfs (Anleitung, eigene Vorschau)."""
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(*PAGE_INSET)
    lay.addWidget(widget)
    return w


class _DotPlace(QObject):
    """Hält den Punkt von `mark_dot` oben rechts im Widget, auch nach Größenänderungen."""

    def __init__(self, dot, widget):
        super().__init__(dot)
        self.dot = dot
        widget.installEventFilter(self)
        self.place(widget)

    def place(self, widget):
        """Hinter dem Text (Abstand STYLE.MARK_GAP), auf Höhe der Oberlänge; ohne Text oben rechts."""
        fm, tw = widget.fontMetrics(), widget.fontMetrics().horizontalAdvance(getattr(widget, "text", lambda: "")())
        x = (widget.width() + tw) // 2 + STYLE.MARK_GAP if tw else widget.width() - STYLE.MARK_DOT - 5
        y = (widget.height() - fm.height()) // 2 + 2 if tw else 5
        self.dot.move(min(x, widget.width() - STYLE.MARK_DOT - 1), max(0, y))

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Resize, QEvent.Show):
            self.place(obj)
        return False


def si_elsewhere(form, cb, tab, key, label):
    """Haken „In die SI“ eines Tabs: der eine Ort für die SI-Auswahl ist die Pille „SI“ an der Karte im Tab „Export“
    (Entscheidungen 67/93). Der Haken bleibt verborgen als Träger des Zustands (Code und Schlüssel unverändert), an
    seiner Stelle ein Hinweis mit Link auf die Karte. Ohne Tab „Export“ (Vergleich, Pfad) bleibt der Haken."""
    main = getattr(tab, "main", None)
    if not getattr(main, "EXPORT_TAB", False):
        return None
    hint = QLabel(T("si_elsewhere"), wordWrap=True)
    hint.setStyleSheet(HINT_CSS)
    hint.setTextFormat(Qt.RichText)
    hint.setProperty("plaintext", True)
    hint.linkActivated.connect(lambda *_: main.show_export_card(key, label))
    STYLE.drop_taken(form.replaceWidget(cb, hint))
    cb.setParent(hint.parentWidget() or cb.parentWidget())
    cb.setProperty("nochip", True)
    cb.hide()
    return hint


def mark_dot(widget, on):
    """Markierung (Punkt) oben rechts in `widget`, ohne dessen Größe oder Text zu ändern (Tab-Knopf, „Mehr ▾“):
    „hier ist etwas neu, aber nicht angezeigt“ – bleibt, bis der Aufrufer sie beim Besuch wieder abnimmt."""
    dot = widget.findChild(QLabel, "markDot", Qt.FindDirectChildrenOnly)
    if not on:
        if dot is not None:
            dot.hide()
        return
    if dot is None:
        dot = QLabel(widget, objectName="markDot")
        dot.setAttribute(Qt.WA_TransparentForMouseEvents)
        dot.setFixedSize(STYLE.MARK_DOT, STYLE.MARK_DOT)
        dot._place = _DotPlace(dot, widget)
    dot.setStyleSheet(STYLE.mark_dot_css())
    dot._place.place(widget)
    dot.show()
    dot.raise_()


def view_state(tabs, scroll):
    """Ansicht eines Tabs, die nur im Widget lebt (Reiter rechts, Bildlauf links), für einen Neuaufbau merken."""
    try:
        i = tabs.currentIndex() if tabs is not None else -1
        return {"text": tabs.tabText(i) if i >= 0 else "", "index": i,
                "scroll": scroll.verticalScrollBar().value() if scroll is not None else 0}
    except RuntimeError:                                  # Widget schon gelöscht
        return None


def apply_view(tabs, scroll, view, tab=None):
    """Gemerkte Ansicht wieder setzen: Reiter nach Text (Sprachwechsel: nach Nummer), Bildlauf nach dem Layout.
    `tab` (neu gebauter FigureTab): dem Bildlauf erst ab seinem ersten Zeichnen 1,5 s lang folgen."""
    if not view:
        return
    if tabs is not None and view["index"] > 0:
        j = next((k for k in range(tabs.count()) if tabs.tabText(k) == view["text"]), -1)
        j = j if j >= 0 else view["index"] if view["index"] < tabs.count() else -1
        if j > 0:
            tabs.setCurrentIndex(j)
    if scroll is not None and view["scroll"]:
        sb, v = scroll.verticalScrollBar(), view["scroll"]
        sb.setValue(v)
        # der Bereich steht erst nach dem Layout (Design: neue Stylesheets) fest: bis dahin jeder neuen Größe folgen
        follow = lambda *_: sb.setValue(v)                   # noqa: E731
        sb.rangeChanged.connect(follow)

        def stop():
            try:
                sb.rangeChanged.disconnect(follow)
            except (RuntimeError, TypeError):
                pass

        def start():
            try:
                QTimer.singleShot(1500, sb, stop)
            except RuntimeError:                             # Spalte schon gelöscht
                pass
        # das erste Zeichnen füllt Karten links (Figure Labels) und verlängert die Spalte; auf langsamen Rechnern kam
        # es erst nach Ablauf der 1,5 s (CI: Bildlauf blieb am kürzeren Ende)
        if tab is not None and not getattr(tab, "_first_done", True):
            def settle():
                # Neue Höhe (Zeilen der Tabelle „Beschriftungen im Bild“, 30 px je Zeile) gleich hier einrichten statt in
                # späteren Runden der Ereignisschleife: dauerte das Zeichnen lange (CI unter Last), war die Spalte danach
                # noch kürzer und der Bildlauf blieb am kürzeren Ende. Je Durchgang rückt die Anfrage eine Ebene nach
                # oben (Qt stellt in einem Aufruf nichts zu, was währenddessen entsteht); 8 reichen (gemessen: 2).
                try:
                    for _ in range(8):
                        if sb.maximum() >= v:
                            break
                        QApplication.sendPostedEvents(None, QEvent.LayoutRequest)
                except RuntimeError:                         # Spalte schon gelöscht
                    return
                start()
            tab._after_first.append(settle)
        else:
            start()


class ResultTabs(STYLE.LeanTabs):
    """Reiterzeile der rechten Seite. Seiten ohne Daten (`set_empty`) erscheinen nicht als Reiter (außer der
    angewählten); passt die Zeile trotzdem nicht, wandern die hinteren Reiter in „Mehr ▾“ direkt hinter dem letzten
    sichtbaren – nie abgeschnitten, kein nackter Rollpfeil (DFT hatte bei 1200 px neun Reiter). Die Nummern der
    Seiten bleiben dabei unverändert (verborgen, nicht entfernt)."""

    def __init__(self):
        super().__init__(objectName="resultTabs")
        self.setDocumentMode(True)
        self.tabBar().setDrawBase(False)                     # sonst Linie über der Reiterzeile, sobald Kacheln daneben stehen
        self._empty, self.overflow, self._busy = [], [], False
        self.more = QPushButton(T("tabs_more"), self, objectName="tabMore")
        self.more.setToolTip(T("tabs_more_tip"))
        self.more.setFocusPolicy(Qt.NoFocus)
        self.more.hide()
        self.more.clicked.connect(self._menu)
        self._marked = []                                    # Seiten, die sich geändert haben, ohne angezeigt zu sein
        self.currentChanged.connect(lambda *_: self.mark(self.currentWidget(), False))
        self.currentChanged.connect(lambda *_: self.fit())

    after_fit = None                                         # neue Oberfläche: eigener Umschalter statt der Reiterzeile

    def mark(self, page, on=True):
        """Markierung (Punkt) am Reiter von `page`, bis er angezeigt wird (Nutzerwunsch: nichts wechselt von selbst,
        eine Karte links, die eine nicht gezeigte Seite ändert, markiert deren Reiter)."""
        i = self.indexOf(page)
        if i < 0 or (on and i == self.currentIndex()) or (page in self._marked) == bool(on):
            return
        if on:
            self._marked.append(page)
            dot = QLabel(self.tabBar(), objectName="markDot")    # über der Reiterzeile: ändert keine Reiterbreite
            dot.setAttribute(Qt.WA_TransparentForMouseEvents)
            dot.setFixedSize(STYLE.MARK_DOT, STYLE.MARK_DOT)
            dot.setStyleSheet(STYLE.mark_dot_css())
            dot.page = page
        else:
            self._marked = [x for x in self._marked if x is not page]
            for d in self.tabBar().findChildren(QLabel, "markDot"):
                if getattr(d, "page", None) is page:
                    d.hide()
                    d.deleteLater()
        self.fit()

    def is_marked(self, page):
        return page in self._marked

    def set_empty(self, widget, empty):
        if any(x is widget for x in self._empty) != bool(empty):
            self._empty = [x for x in self._empty if x is not widget] + ([widget] if empty else [])
            self.fit()

    def tabInserted(self, i):
        super().tabInserted(i)
        self.fit()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit()

    def showEvent(self, ev):
        super().showEvent(ev)
        self.fit()

    def fit(self):
        if self._busy:
            return
        self._busy = True
        try:
            cur, bar = self.currentIndex(), self.tabBar()
            keep = [i for i in range(self.count()) if i == cur or not any(x is self.widget(i) for x in self._empty)]
            for i in range(self.count()):
                if self.isTabVisible(i) != (i in keep):
                    self.setTabVisible(i, i in keep)
            over = []
            if self.isVisible() and self.width() > 200:
                avail = self.width() - PAGE_INSET[0] - 8          # 8: angewählter Reiter halbfett
                more_w = self.more.sizeHint().width() + 4
                drop = [i for i in reversed(keep) if i not in (0, cur)]
                while drop and bar.sizeHint().width() + (more_w if over else 0) > avail:
                    i = drop.pop(0)
                    self.setTabVisible(i, False)
                    over.append(i)
            self.overflow = sorted(over)
            self.more.setVisible(bool(over))
            mark_dot(self.more, any(self.widget(i) in self._marked for i in over))
            box = self.cornerWidget()
            if box is not None and hasattr(box, "refit"):
                box.refit()
        finally:
            self._busy = False
        if self.after_fit is not None:
            self.after_fit()
        if self.overflow:
            QTimer.singleShot(0, self, self._place)
        if self._marked:
            QTimer.singleShot(0, self, self._place_dots)

    def _place_dots(self):
        """Punkt oben rechts neben dem Text des markierten Reiters (wie am Schritt)."""
        bar = self.tabBar()
        for d in bar.findChildren(QLabel, "markDot"):
            i = self.indexOf(getattr(d, "page", None))
            if i < 0 or not self.isTabVisible(i):
                d.hide()
                continue
            r = bar.tabRect(i)
            tw = bar.fontMetrics().horizontalAdvance(self.tabText(i))
            d.move(r.center().x() + tw // 2 + STYLE.MARK_GAP, r.center().y() - 7)
            d.show()
            d.raise_()

    def _place(self):
        """„Mehr ▾“ direkt hinter den letzten sichtbaren Reiter, auf dessen Höhe."""
        bar = self.tabBar()
        vis = [i for i in range(self.count()) if self.isTabVisible(i)]
        if not vis or not self.overflow:
            return
        r = bar.tabRect(vis[-1])
        p = bar.mapTo(self, r.topRight())
        h = self.more.sizeHint().height()
        self.more.setGeometry(p.x() + 4, p.y() + max(0, (r.height() - h) // 2) - 6, self.more.sizeHint().width(), h)
        self.more.raise_()

    def _menu(self):
        from PySide6.QtWidgets import QMenu
        m = QMenu(self)
        for i in self.overflow:
            a = m.addAction(("• " if self.widget(i) in self._marked else "") + self.tabText(i))
            a.triggered.connect(lambda _=False, i=i: self.setCurrentIndex(i))
        m.exec(self.more.mapToGlobal(self.more.rect().bottomLeft()))


def result_tabs():
    """Reiter neben der Abbildung, in allen Tabs gleich (Abbildung | Ergebnisse | ...). Stil: QTabWidget#resultTabs."""
    return ResultTabs()


class _KpiBox(QWidget):
    def minimumSizeHint(self):                               # Kacheln machen das Fenster nie breiter
        return QSize(0, super().minimumSizeHint().height())

    def sizeHint(self):                                      # eingeklappt: QTabWidget hielt sonst die Breite der
        s = super().sizeHint()                               # Kacheln frei, die Reiterzeile rollte (DFT bei 1200 px)
        return QSize(0, s.height()) if self.maximumWidth() == 0 else s


class _KpiFit(QObject):
    """Schmales Fenster: Reiter gehen vor, Kacheln entfallen. Klasse auf Modulebene, nie in `kpi_corner`: PySide gibt eine
    dort angelegte Klasse nicht frei, und sie hielt über ihre Hülle den ganzen geschlossenen Tab samt Abbildungen fest."""
    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Resize, QEvent.Show):
            refit = getattr(self.parent(), "refit", None)
            if refit is not None:
                refit()
        return False


def kpi_corner(tabs):
    """Ergebnis auf einen Blick (Entwurf 2026-11): bis zu zwei Kacheln rechts in der Reiterzeile. Gibt das Widget
    zurück; `box.show_items([(Bezeichnung, Wert), …])` setzt den Inhalt, `box.labels` sind die Kacheln."""
    box = tabs._kpi_box = _KpiBox()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(0, 3, PAGE_INSET[2], 15)          # auf Höhe der Reiter (Reiter: 3 oben, 26 hoch, 13 unten + Rand)
    lay.setSpacing(8)
    box.labels = []

    def show_items(items):
        items = box.items = list(items)[:2]
        while len(box.labels) < len(items):
            lb = QLabel(objectName="kpi")
            lb.setTextFormat(Qt.RichText)
            lay.addWidget(lb)
            box.labels.append(lb)
        col = STYLE.colors()["text"]
        for i, lb in enumerate(box.labels):
            if i < len(items):
                a, b = items[i][:2]                          # drittes Element wahr: Wert in der Warnfarbe
                c = STYLE.WARN_COLOR if len(items[i]) > 2 and items[i][2] else col
                lb.setText(f"{STYLE.sci(a)} <span style='color:{c}; font-weight:600'>{STYLE.sci(b)}</span>"
                           if b not in ("", None) else STYLE.sci(a))
                lb.setToolTip(items[i][3] if len(items[i]) > 3 else "")     # viertes Element: was die Zahl bedeutet
            lb.setVisible(i < len(items))


    def fit():
        more = getattr(tabs, "more", None)                   # „Mehr ▾“ hinter den Reitern braucht seinen Platz
        need = tabs.tabBar().sizeHint().width() + sum(lb.sizeHint().width() + 8 for lb in box.labels
                                                       if not lb.isHidden()) + 2 * PAGE_INSET[2] \
            + (more.sizeHint().width() + 4 if more is not None and not more.isHidden() else 0)
        mw = 16777215 if tabs.width() >= need else 0
        if box.maximumWidth() != mw:
            box.setMaximumWidth(mw)
            box.updateGeometry()

    def show_fit(items):
        show_items(items)
        fit()
    box.show_items = show_fit
    box.refit = fit
    box._fit = _KpiFit(box)
    tabs.installEventFilter(box._fit)
    tabs.setCornerWidget(box, Qt.TopRightCorner)
    return box


def _natural(button):
    """Knopf der Ergebnisseite: natürliche Breite, rechts (tidy hatte ihn in der linken Spalte gedehnt)."""
    from PySide6.QtWidgets import QSizePolicy
    button.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
    button.setMinimumWidth(0)
    button.setMaximumWidth(16777215)


# ---------------------------------------------------------------------------- Rahmen eines Tabs (Entwurf 2026-11)
# Links, was man einstellt, in Schritten statt als Kartenstapel; rechts, was herauskommt. Fußleisten beider Seiten gleich
# hoch: links Zurücksetzen/Vorlagen/Weiter, rechts Bildunterschrift und der Hauptknopf.
STEP_LABELS = ("step_data", "step_eval", "step_display")
# Karten nach ihrem deutschen Titel; alles Übrige (Dateilisten, gewählter Eintrag, Verbindung) gehört zu Schritt 1
STEP_TITLES = {
    1: ("Rechenweg", "Auswertung", "Verarbeitung", "Referenzierung", "Diffusion und k⁰", "Elektronenzahl n", "Simulationen",
        "Intensität und Kinetik", "Normierung",
        "Elementaranalyse", "Ausgewählte Parameter", "Vergleich mit Rechnung", "Messen (Abstand, Winkel, Diederwinkel)",
        "NMR-Zeile (MNova-Multiplettbericht)", "Reagenzien (Mengen berechnen)", "Verbinder", "Größen",
        "Weitere Verbindungen", "Zellen und Anordnung", "Hyperfein-Zuordnung", "Lebensdauer", "TD-DFT-Tabelle",
        "Abstände in der Packung", "Pulverdiffraktogramm (PXRD)", "Aromatizität (HOMA)", "Übergangsorbitale (NTO)",
        "Fremdpeaks und Reagenzien", "Eigene Fremdpeaks", "Multireferenz", "Zusammengesetzte Energien"),
    2: ("Darstellung", "Weitere Darstellung", "Bildunterschrift (SI-Export)", "Achsen, Größe und Formate", "Achsen und Größe",
        "Größe und Formate", "Stapeln und Achsen", "Hervorheben und Labels", "Beschriftungen im Bild", "Bilder", "Atome und Fragmente",
        "Ausrichten", "Atomfarben", "Spektrum", "Stil des Diagramms", "Größe", "Schrift und Rahmen", "Schrift und Linien",
        "Schrift, Linien und Farben", "Anordnung der Felder",
        "Beschriftung", "Abschnitte", "Spindichte und Hyperfein", "NICS-Abbildung",
        "ACID-Abbildung", "ACID-Pfeile", "Packung", "PXRD-Abbildung", "NBO-Darstellung",
        "Beschriftungen: NICS-Scan", "Beschriftungen: PXRD", "Beschriftungen: Abklingkurve", "Beschriftungen: Elektrolyse",   # PageTexts (s3texte)
        "Beschriftungen: NTO", "NTO-Darstellung", "Orbitalübersicht",
        "Farben und Linien", "Ausschnitte", "2D-Darstellung", "Schrift"),
}
# Karten links, die eine Ergebnisseite rechts ändern (i18n-Schlüssel Karte -> Schlüssel der Reiter): die Karte nennt
# den Reiter, und eine Eingabe dort markiert ihn, solange er nicht angezeigt ist (`ResultTabs.mark`; nie selbst wechseln)
CARD_PAGES = {
    "orp_card": ("orp_page",),
    "dft_nics_card": ("dft_nics",), "dft_nics_display": ("dft_nics",), "acid_card": ("acid",),
    "acid_display": ("acid",), "acid_arrows_card": ("acid",), "nbo_card": ("nbo_tab",), "nbo_display": ("nbo_tab",),
    "homa_card": ("homa_page",), "xray_pack_contacts": ("xray_pack_page",), "pxrd_card": ("pxrd_page",),
    "pxrd_fig_card": ("pxrd_page",), "xr_calc": ("xr_tables",), "fluo_tau_data": ("fluo_tau_page",),
    "fluo_tau_fit": ("fluo_tau_page", "fluo_tau_props"), "epr_calc_box": ("epr_calc_tab_spin", "epr_calc_tab_hfc"),
    "epr_calc_assign": ("epr_calc_tab_hfc",), "epr_calc_display": ("epr_calc_tab_spin", "epr_calc_tab_hfc"),
    "nto_card": ("nto_page",), "nto_display": ("nto_page",), "mr_card": ("rp_multireference",),
    "lab_card_nics": ("dft_nics",), "lab_card_pxrd": ("pxrd_page",), "lab_card_decay": ("fluo_tau_page",), "lab_card_el": ("el_page",),
    "lab_card_nto": ("nto_page",), "cmp_card": ("cmp_page",),
}
BAR_MIN_H = STYLE.BAR_H + 21          # Fußleiste: Knopf + 2 × 10 Rand + Linie, auch wenn links kein Knopf steht


def _card_title(w):
    """Titel einer Karte der linken Spalte ohne Klapp-Zeichen und „(geändert)“."""
    if isinstance(w, QGroupBox):
        f = next((c for c in w.children() if isinstance(c, STYLE.Fold)), None)
        return f.base if f is not None else w.title()
    t = w.findChild(QLabel, "cardTitle")
    return t.text() if t is not None else ""


class StepButton(QPushButton):
    """Schritt der linken Spalte: Nummer im Kreis, Name, Punkt = dort weicht etwas vom Standard ab. Einziger Schritt
    (`no` None, Tab Export): nur der Name links, keine Nummer, keine Wahlfläche (unslop #15, Nutzerwunsch 2026-11-27)."""

    def __init__(self, no, label):
        super().__init__(objectName="segBtn", checkable=True)
        self.no, self.label, self.changed = no, label, False
        self.setAccessibleName(label)
        self.setCursor(Qt.PointingHandCursor)

    def sizeHint(self):
        s = super().sizeHint()
        s.setWidth(self.fontMetrics().horizontalAdvance(self.label) + 18 + 7 + 13 + 20)
        return s

    def paintEvent(self, ev):
        from PySide6.QtCore import QRectF
        from PySide6.QtGui import QFont, QPainter, QPen
        from PySide6.QtWidgets import QStyle, QStyleOptionButton, QStylePainter
        if self.no is None:
            p = QPainter(self)
            f = QFont(self.font())
            f.setWeight(QFont.DemiBold)
            p.setFont(f)
            p.setPen(QColor(STYLE.colors()["text"]))
            p.drawText(self.rect().adjusted(12, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.label)
            return
        p = QStylePainter(self)
        o = QStyleOptionButton()
        self.initStyleOption(o)
        o.text = ""
        p.drawControl(QStyle.CE_PushButton, o)               # Fläche wie die anderen Segmentknöpfe
        c, on = STYLE.colors(), self.isChecked()
        f = QFont(self.font())
        f.setWeight(QFont.DemiBold if on else QFont.Medium)
        p.setFont(f)
        tw = p.fontMetrics().horizontalAdvance(self.label)
        x, cy = (self.width() - (18 + 7 + tw)) / 2, self.height() / 2      # Punkt zählt nicht mit: Text bleibt mittig
        p.setRenderHint(QPainter.Antialiasing)
        circle = QRectF(x, cy - 9, 18, 18)
        if on:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["accent"]))
        else:
            p.setPen(QPen(QColor(c["border_strong"]), 1))
            p.setBrush(Qt.NoBrush)
        p.drawEllipse(circle.adjusted(0.5, 0.5, -0.5, -0.5))
        nf = QFont(f)
        nf.setPixelSize(11)
        nf.setWeight(QFont.DemiBold)
        p.setFont(nf)
        p.setPen(QColor(c["on_accent"] if on else c["text2"]))
        p.drawText(circle, Qt.AlignCenter, str(self.no))
        p.setFont(f)
        p.setPen(QColor(c["text"] if on or self.underMouse() else c["text2"]))
        p.drawText(QRectF(x + 25, 0, tw + 2, self.height()), Qt.AlignVCenter | Qt.AlignLeft, self.label)
        if self.changed:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(STYLE.mark_color()))
            p.drawEllipse(QRectF(x + 25 + tw + 7, cy - 3, 6, 6))


@functools.lru_cache(maxsize=4)
def _step_titles(i):
    """Kartentitel je Schritt in der Sprache i (0 Deutsch, 1 Englisch); STEP_TITLES nennt die deutschen."""
    return {n: {pair[i] for pair in TEXTS_.values() if pair[0] in names} for n, names in STEP_TITLES.items()}


class NoSteps:
    """Ersatz für `StepColumn`, wenn die linke Spalte nur den Zustand trägt (neue Oberfläche): die Karten bleiben, wo sie sind,
    das Verteilen auf Seiten kostete je Tab bis zu 0,1 s. `reveal` setzt der Tab."""
    pages, buttons, bar, step = (), (), None, 0

    def set_step(self, k, remember=True):
        pass

    def refresh(self):
        pass

    def reveal(self, widget):
        pass


class StepColumn(QObject):
    """Linke Spalte in Schritten: verteilt die Karten von `content` (QVBoxLayout) nach STEP_TITLES auf bis zu drei
    Seiten und setzt die Schrittleiste fest über die Spalte (`column` = Layout aus Spalte und Fußleiste). Die Karten
    bleiben dieselben Objekte; ein Schritt ohne Karten entfällt. Die Leiste steht auch bei nur einem Schritt: Karten
    links und die Seite rechts beginnen in jedem Tab auf derselben Höhe."""

    def __init__(self, content, column, labels=STEP_LABELS, changed=None, settings=None, name="", next_button=None):
        super().__init__(content)
        from PySide6.QtWidgets import QButtonGroup
        titles = _step_titles(1 if get_lang() == "en" else 0)
        lay = content.layout()
        widgets = [x for x in (STYLE.item_at(lay, i).widget() for i in range(lay.count())) if x is not None]
        for w in widgets:
            # removeWidget löscht das alte Layout-Element; nach takeAt lebte es weiter, die Karte meldete Größenänderungen
            # dorthin statt an das neue Element und die Seite rechnete mit veralteten Höhen (Karten zusammengedrückt)
            lay.removeWidget(w)
        while lay.count():
            lay.takeAt(0)
        groups, pending, tail = [[], [], []], [], []
        for w in widgets:
            if isinstance(w, QLabel) and w.objectName() == "cardHint":
                pending.append(w)                            # „erst einen Eintrag wählen“: gehört zur Karte danach
            elif isinstance(w, QLabel):
                tail.append(w)                               # allgemeiner Hinweis: ans Ende des letzten Schritts
            else:
                t = _card_title(w)
                n = 2 if t in titles[2] else 1 if t in titles[1] else 0
                groups[n] += pending + [w]
                pending = []
        used = [n for n in range(3) if groups[n]] or [0]
        groups[used[-1]] += pending + tail
        self.content, self.changed, self.settings, self.name, self.next_button = content, changed, settings, name, next_button
        self.pages, self.buttons, self.bar, self.step = [], [], None, 0
        for n in used:
            page = QWidget()
            lay.addWidget(page)
            pl = QVBoxLayout(page)
            pl.setContentsMargins(0, 0, 0, 0)
            pl.setSpacing(10)
            for w in groups[n]:
                pl.addWidget(w)
            self.pages.append(page)
            if n == 2:
                self.display_page = page
        lay.addStretch(1)
        if used:
            seg = QFrame(objectName="seg")
            h = QHBoxLayout(seg)
            h.setContentsMargins(2, 2, 2, 2)
            h.setSpacing(0)
            grp = QButtonGroup(seg)
            for k, n in enumerate(used):
                b = StepButton(k + 1 if len(used) > 1 else None, T(labels[n]))
                grp.addButton(b, k)
                h.addWidget(b, 1)
                self.buttons.append(b)
            grp.idClicked.connect(self.set_step)
            self.bar = QWidget()
            r = QHBoxLayout(self.bar)
            r.setContentsMargins(STYLE.COL_PAD, PAGE_TOP, STYLE.COL_PAD, 0)
            r.addWidget(seg)
            column.insertWidget(0, self.bar)
            m = lay.contentsMargins()
            lay.setContentsMargins(m.left(), 10, m.right(), m.bottom())     # Abstand Leiste – erste Karte wie zwischen Karten
        if next_button is not None:
            next_button.clicked.connect(lambda: self.set_step(self.step + 1))
        start = 0
        if settings is not None and name:
            try:
                start = int(settings.value(f"step/{name}", 0))
            except (TypeError, ValueError):
                start = 0
        self.set_step(start, remember=False)

    def set_step(self, k, remember=True):
        k = max(0, min(int(k), len(self.pages) - 1))
        self.step = k
        page = getattr(self, "display_page", None)           # Schritt Darstellung: die Chips schalten Dinge im Bild
        for chips in page.findChildren(STYLE.ChipRow) if page is not None else ():
            form = next((fl for fl in page.findChildren(QFormLayout) if fl.indexOf(chips) >= 0), None)
            lab = form.labelForField(chips) if form is not None else None
            if isinstance(lab, QLabel) and lab.text() == T("chips_options"):
                lab.setText(T("chips_figure"))
        for i, page in enumerate(self.pages):
            page.setVisible(i == k)
        for i, b in enumerate(self.buttons):
            b.setChecked(i == k)
        if self.next_button is not None:
            more = k < len(self.pages) - 1
            self.next_button.setVisible(more)
            if more:
                self.next_button.setText(T("step_next", s=self.buttons[k + 1].label))
        if remember and self.settings is not None and self.name:
            self.settings.setValue(f"step/{self.name}", k)
        area = self.content.parentWidget().parentWidget() if self.content.parentWidget() is not None else None
        if remember and isinstance(area, QScrollArea):
            area.verticalScrollBar().setValue(0)

    def reveal(self, widget):
        """Den Schritt zeigen, in dem `widget` liegt (z. B. vor dem Fokussieren eines Felds)."""
        for i, page in enumerate(self.pages):
            if page.isAncestorOf(widget):
                self.set_step(i)
                return

    def refresh(self):
        """Punkt an den Schritten, in denen etwas vom Standard abweicht."""
        for page, b in zip(self.pages, self.buttons):
            on = bool(self.changed is not None and self.changed(page))
            if on != b.changed:
                b.changed = on
                b.setToolTip(T("step_changed_tip") if on else "")
                b.update()


class ShowHook(QObject):
    """Ruft `fn` (über die Ereignisschleife) auf, sobald `widget` sichtbar wird: Ergebnisseiten rechnen und zeichnen
    erst beim Anzeigen, nicht bei jedem Zeichnen des Tabs."""

    def __init__(self, widget, fn):
        super().__init__(widget)
        self.fn = fn
        widget.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show:
            QTimer.singleShot(0, self, self.fn)
        return False


class RowDrag(QObject):
    """Zeilen einer Liste mit der Maus umsortieren (Nutzerwunsch): Loslassen ruft `move_row(von, nach)` des Tabs.
    Qt verschiebt selbst nichts (Zellen mit Knöpfen und Auswahllisten gingen dabei verloren); die Liste baut der Tab
    wie bei den Pfeilknöpfen neu auf. Dateien aus dem Dateimanager gehen weiter an das Fenster."""
    MIME = "application/x-qabstractitemmodeldatalist"

    def __init__(self, view, move_row):
        super().__init__(view)
        self.view, self.move_row = view, move_row
        view.setDragDropMode(QAbstractItemView.InternalMove)
        view.setDragDropOverwriteMode(False)
        view.setDropIndicatorShown(True)
        view.viewport().installEventFilter(self)

    def target(self, pos):
        """Zeile, vor der losgelassen wurde (untere Hälfte einer Zeile = dahinter, unter der Liste = ans Ende)."""
        idx = self.view.indexAt(pos)
        if not idx.isValid():
            return self.view.model().rowCount()
        return idx.row() + (pos.y() > self.view.visualRect(idx).center().y())

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Drop and ev.source() in (None, self.view) and ev.mimeData().hasFormat(self.MIME):
            src, dst = self.view.currentIndex().row(), self.target(ev.position().toPoint())
            ev.setDropAction(Qt.IgnoreAction)              # sonst löscht Qt die gezogene Zeile
            ev.accept()
            dst -= dst > src                               # Ziel zählt ohne die gezogene Zeile
            if src >= 0 and dst != src:
                QTimer.singleShot(0, lambda: self.move_row(src, dst))   # erst nach dem Ende des Ziehens neu aufbauen
            return True
        return False


def move_item(items, src, dst):
    """Eintrag einer Liste von `src` nach `dst` setzen; False, wenn nichts zu tun ist."""
    if not (0 <= src < len(items) and 0 <= dst < len(items)) or src == dst:
        return False
    items.insert(dst, items.pop(src))
    return True


class CaptionLabel(QLabel):
    """Bildunterschrift in der Fußleiste: eine Zeile, am Ende gekürzt, ganz im Tooltip."""

    def __init__(self):
        super().__init__(objectName="recentSub")
        self._full, self._rich = "", None
        from PySide6.QtWidgets import QSizePolicy
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setMinimumWidth(40)

    def set_full(self, text, rich=None):
        """text: Klartext (Tooltip, `_full`); rich: dieselbe Unterschrift als HTML – dann gesetzt wie im Reiter SI-Text
        (kcal mol⁻¹, λ_exc, Fc⁰/⁺; Sichtung 1.4.0), auch gekürzt."""
        from elucida.si import lines as SI
        text = SI.chem_plain(text)                           # CH₂Cl₂ auch in der Fußleiste (reiner Text)
        self._full = text
        self._rich = None
        if rich:                                             # fett nur in der SI, die Fußleiste bleibt ruhig
            h = STYLE.si_display(re.sub(r"</?b>", "", rich))
            self._rich = re.sub(r"^<div[^>]*>|</div>$", "", h)
        self.setTextFormat(Qt.RichText if self._rich else Qt.PlainText)
        self.setToolTip(text)
        self._show()

    def _show(self):
        w = max(10, self.width())
        fm = self.fontMetrics()
        if self._rich is None:
            self.setText(fm.elidedText(self._full, Qt.ElideRight, w))
            return
        # gekürzt: Textstücke zwischen den Tags bis zur Breite, offene Tags schließen (hoch/tief gestellt misst schmaler)
        out, open_, used, budget = [], [], 0, w - fm.horizontalAdvance("…")
        for tok in re.split(r"(<[^>]+>)", self._rich):
            if tok.startswith("<"):
                out.append(tok)
                if tok.startswith("</"):
                    open_ = open_[:-1]
                elif not tok.endswith("/>") and not tok.startswith("<br"):
                    open_.append(re.match(r"<(\w+)", tok).group(1))
                continue
            txt = html.unescape(tok)
            for i, ch in enumerate(txt):
                used += fm.horizontalAdvance(ch)
                if used > budget:
                    out.append(html.escape(txt[:i], quote=False))
                    self.setText("".join(out) + "".join(f"</{t}>" for t in reversed(open_)) + "…")
                    return
            out.append(tok)
        self.setText(self._rich)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._show()


PLAIN_BARS = True                                         # False in der neuen Oberfläche (`MainWindow.build_ui`), siehe `side_bar`


def side_bar(*widgets, stretch_at=None):
    """Fußleiste einer Seite (links oder rechts), beide gleich hoch. stretch_at: Index, vor dem der Freiraum liegt. In der
    neuen Oberfläche entfällt eine Leiste, in der nur Bildunterschrift und „Exportieren“ stünden (Nutzerwunsch): der Knopf
    steht oben in der Werkzeugleiste, die Unterschrift bei den Texten."""
    row = QHBoxLayout()
    row.setContentsMargins(14, 10, 14, 10)
    row.setSpacing(8)
    for i, w in enumerate(widgets):
        if i == stretch_at:
            row.addStretch(1)
        row.addWidget(w, 1 if isinstance(w, CaptionLabel) else 0)
    if stretch_at is not None and stretch_at >= len(widgets):
        row.addStretch(1)
    bar = QFrame(objectName="bottomBar")
    bar.setLayout(row)
    bar.setMinimumHeight(BAR_MIN_H)
    if not PLAIN_BARS and all(isinstance(w, CaptionLabel) or w.property("exportButton") for w in widgets):
        bar.hide()
    return bar


def next_step_button():
    b = QPushButton(objectName="ghost")
    b.hide()
    return b


def result_page(group):
    """Ergebnisse als Reiter neben „Abbildung“, in allen Tabs gleich: Karte füllt die Seite, Tabellen/Texte wachsen
    mit der Höhe (statt fester kleiner Kästen), reine Knopfreihen stehen rechts unten, der erste Knopf der letzten
    Reihe ist der Hauptknopf (blau wie „Exportieren“). -> QScrollArea für addTab."""
    from PySide6.QtWidgets import QAbstractButton, QSizePolicy, QTextBrowser, QTextEdit
    big = (QTextBrowser, QTextEdit, QPlainTextEdit, QTableWidget, QListWidget)
    group.setParent(None)
    if STYLE.card_grids(group) and not any(b.property("tablecopy") for b in group.findChildren(QPushButton)):
        STYLE.table_copy_button(group)               # vor setTitle(""): die Titelzeile kommt mit dem Knopf zurück
    group.setTitle("")
    group.setObjectName("resultCard")
    v = group.layout()
    v.setContentsMargins(12, 12, 12, 12)                     # mit Padding 4 + Rahmen: ringsum 17
    v.setSpacing(10)
    actions = []
    for idx in range(v.count()):
        it = STYLE.item_at(v, idx)
        w, lay = it.widget(), it.layout()
        if isinstance(w, big):
            w.setMaximumHeight(16777215)
            w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            v.setStretch(idx, 1)
            if isinstance(w, QTableWidget):                  # Tabelle füllt die Karte: Spalten gleich verteilt, wenn
                hh = w.horizontalHeader()                    # der Tab keine dehnbare Spalte festgelegt hat
                if not hh.stretchLastSection() and not any(hh.sectionResizeMode(c) == hh.ResizeMode.Stretch
                                                           for c in range(w.columnCount())):
                    hh.setSectionResizeMode(hh.ResizeMode.Stretch)
        elif isinstance(w, QPushButton):                     # einzelner Knopf über die volle Breite -> rechts
            v.removeWidget(w)
            row = QHBoxLayout()
            row.addStretch(1)
            row.addWidget(w)
            _natural(w)
            v.insertLayout(idx, row)
            actions.append(row)
        elif isinstance(lay, QHBoxLayout):
            items = [STYLE.item_at(lay, j) for j in range(lay.count())]
            parts = [_buttons_of(i.widget()) for i in items if i.widget() is not None]
            if parts and all(p is not None for p in parts):  # nur Knöpfe (auch in Containern wie methods_button)
                while lay.count():
                    STYLE.drop_taken(lay.takeAt(0))
                lay.addStretch(1)
                for x in (b for p in parts for b in p):
                    lay.addWidget(x)
                    _natural(x)
                actions.append(lay)
    # Nur Tabellen in Zeilenhöhe (hug: Höchstmaß = Zeilen) und Texte/Knöpfe: Rest unten frei. Sonst verteilte Qt den Rest
    # auf Kopfzeile und Lücken, die Tabelle stand unten (UV-Vis, Sichtung 1.4.0); Bilder und offene Tabellen wachsen weiter.
    capped = lambda x: isinstance(x, QTableWidget) and (x.property("hug") or x.property("rows_fit"))   # noqa: E731
    ws = [(i, x) for i, x in ((i, STYLE.item_at(v, i).widget()) for i in range(v.count())) if x is not None]
    if any(capped(x) for _, x in ws) and all(capped(x) or isinstance(x, (QLabel, QAbstractButton)) and
                                             x.sizePolicy().verticalPolicy() != QSizePolicy.Expanding for _, x in ws):
        for i, x in ws:                                      # Tabellen zuerst bis zu ihren Zeilen (Kinetik: 12, H-Cell: 40),
            if capped(x):                                    # erst der Rest geht an den Abstand unten
                v.setStretch(i, 100)
        v.addStretch(1)
    if actions:
        last = actions[-1]
        b = next(STYLE.item_at(last, j).widget() for j in range(last.count()) if STYLE.item_at(last, j).widget() is not None)
        if b.icon().isNull():                       # blau bleibt „Exportieren“ (ein Hauptknopf je Ansicht)
            b.setIcon(STYLE.icon("copy"))
    page = QWidget()
    pv = QVBoxLayout(page)
    pv.setContentsMargins(*PAGE_INSET)
    if group.property("hug"):                                # kurzer Text (Bildunterschrift): Karte so hoch wie ihr Inhalt
        pv.addWidget(group)
        pv.addStretch(1)
    else:
        pv.addWidget(group, 1)
    sa = QScrollArea()
    sa.setWidget(page)
    sa.setWidgetResizable(True)
    sa.setFrameShape(QFrame.NoFrame)
    group.show()
    return sa


def footer(tab, left_scroll, clear=False, clear_tip=None):
    """Linke Spalte mit Fußleiste wie in den anderen Tabs (Synthese, NMR). Der Hauptknopf „Exportieren“ (hier:
    Word-Datei ins Projekt) entsteht hier als tab.btn_export und gehört in die Fußleiste rechts: `side_bar(tab.btn_export,
    stretch_at=0)` unter die Vorschau. clear: links „Zurücksetzen“ mit „Tab leeren“ (nur im Hauptfenster)."""
    from PySide6.QtWidgets import QPushButton, QVBoxLayout, QWidget
    b = QPushButton(STYLE.icon("export", "on_accent"), T("btn_export"))
    b.setProperty("accent", True)
    b.setToolTip(T("btn_export_word_tip"))
    from elucida.app import export_popup as POP
    new = POP.setup(b, tab.main, lambda: _export_word(tab))
    tab.btn_next = next_step_button()
    do_clear = getattr(tab.main, "clear_tab", None) if clear else None
    if do_clear is not None:
        tab.btn_reset = reset_button(None, None, lambda: do_clear(tab.main.tab_key_of(tab)), clear_tip)
        bar = side_bar(tab.btn_reset, tab.btn_next, stretch_at=1)
    else:
        bar = side_bar(tab.btn_next, stretch_at=0)
    col = QWidget()
    v = QVBoxLayout(col)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(0)
    v.addWidget(left_scroll, 1)
    v.addWidget(bar)
    tab.btn_export = b
    if not new and getattr(tab.main, "EXPORT_TAB", False):   # alte Oberfläche: Exportieren im Tab „Export“, Strg+E bleibt
        b.hide()
    tab._footer_parts = (left_scroll, bar, col)
    return col


def fit_footer_column(tab, split):
    """Spaltenbreite für Synthese/NMR wie in den anderen Tabs automatisch (STYLE.ColumnFit)."""
    ls, bar, col = tab._footer_parts
    ls.setMinimumWidth(0)
    STYLE.tidy(ls.widget())                               # Ränder der Spalte zuerst: die Schrittleiste setzt den oberen neu
    tab.steps = StepColumn(ls.widget(), col.layout(), getattr(tab, "STEP_LABELS", STEP_LABELS),
                           settings=tab.main.settings, name=type(tab).__name__, next_button=tab.btn_next)
    tab.column_fit = STYLE.fit_column(ls.widget(), ls, bar, col, split)


def _export_word(tab):
    with tab.main.collecting_skips():                     # Ausgelassenes (z. B. eigenes NMR nicht freigegeben) in die Meldung
        tab._extra_files = []
        path = tab.export_dialog()
        if path:
            extra = list(getattr(tab, "_extra_files", None) or [])      # NMR: Vergleichsabbildungen nach figures/
            tab.main.exported([Path(path).parent] + [Path(f).parent for f in extra], [path] + extra)


class EmptyGuide(QFrame):
    """Leerer Vorschaubereich mit Anleitung (guide_html) und optional einem Knopf für den ersten Schritt."""

    def __init__(self, key, action=None, extra=None, export=None):
        super().__init__(objectName="emptyDrop")
        self.btn, self.key, self.panel = None, key, False
        self.export = export                                # ohne Daten ist der Knopf der Anleitung der Hauptknopf
        self.setStyleSheet("#emptyDrop { border: 1px solid palette(midlight); border-radius: 12px; }")
        QTimer.singleShot(0, self, self._attach)
        v = QVBoxLayout(self)
        v.addStretch(1)
        self.label = QLabel(guide_html(key), wordWrap=True)
        self.label.setTextFormat(Qt.RichText)
        self.label.setOpenExternalLinks(True)
        self.label.setMinimumWidth(280)
        self.label.setMaximumWidth(560)
        # ohne Ausrichtungs-Flag einfügen (sonst rechnet Qt die Höhe des umbrochenen Texts falsch und schneidet ab),
        # zentriert über gleiche Dehnfelder links und rechts; Breite = längste Zeile (fit_width), sonst sitzt der
        # linksbündige Text links in einem zu breiten Feld
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.label, 100)
        row.addStretch(1)
        v.addLayout(row)
        if action is not None:
            b = QPushButton(STYLE.icon("open", "on_accent"), action[0])
            b.setProperty("accent", True)
            b.clicked.connect(action[1])
            v.addSpacing(6)
            v.addWidget(b, 0, Qt.AlignHCenter)
            self.btn = b
        if extra is not None:
            v.addWidget(extra, 0, Qt.AlignHCenter)
        v.addStretch(1)                                     # Block genau in der Mitte der Fläche

    def refill(self, panel=None):
        """Anleitung (wieder) zeigen; panel=True: ab jetzt mit den Namen der neuen Oberfläche."""
        if panel is not None:
            self.panel = panel
        self.label.setText(guide_html(self.key, panel=self.panel))
        if self.isVisible():                                 # sonst misst `showEvent`, mit der richtigen Schrift
            self.fit_width()

    WIDTHS = {}                                              # (Text, Schrift) -> Breite: ein Neuaufbau misst nicht noch einmal (15 ms)

    def fit_width(self):
        """Feld so breit wie die längste Zeile (höchstens 560 px) – mit der Schrift nach dem Stylesheet."""
        key = self.label.text(), self.label.font().key()
        if key not in self.WIDTHS:
            from PySide6.QtGui import QTextDocument
            doc = QTextDocument()
            doc.setDefaultFont(self.label.font())
            doc.setDocumentMargin(0)
            doc.setHtml(self.label.text())
            doc.setTextWidth(560)
            self.WIDTHS[key] = max(280, min(560, int(doc.idealWidth()) + 6))
        self.label.setMaximumWidth(self.WIDTHS[key])

    def showEvent(self, ev):
        self.fit_width()
        super().showEvent(ev)

    def _attach(self):
        """Blau folgt der sichtbaren Seite, auch wenn sie wechselt, während der Tab verborgen ist."""
        w = self
        while w is not None and not isinstance(w.parentWidget(), QStackedWidget):
            w = w.parentWidget()
        if w is None or self.export is None:
            return
        self._page, self._stack = w, w.parentWidget()
        self._stack.currentChanged.connect(self._sync_export)
        self._sync_export()

    def _sync_export(self, *_):
        b = getattr(self.export, "btn_export", self.export)      # Knopf oder Tab, dessen Fußleiste erst später entsteht
        if b is not None:
            STYLE.set_accent(b, self._stack.currentWidget() is not self._page, "export")


class CanvasHost(QWidget):
    """Fläche für die Vorschau: skaliert die Abbildung auf den verfügbaren Platz.
    Nur die Anzeige-dpi ändert sich – Positionen (Anteile) und Schriftgrößen (pt) bleiben, die
    Vorschau ist also weiterhin maßstabsgetreu zum Export."""

    def __init__(self, canvas, fig, margin=12, page=False):
        super().__init__()
        self.canvas, self.fig, self.margin = canvas, fig, margin
        # page: Abbildung eines Tabs – Karte mit den Rändern der rechten Seite, Innenrand 10 (Entwurf); sonst wie bisher
        self.card = PAGE_INSET if page else (4, 2, 8, 8)
        pad = 10 if page else 0
        self.inset = tuple(x + pad for x in self.card) if page else (margin,) * 4
        self.fit_timer = QTimer(self, singleShot=True, interval=0)
        self.fit_timer.timeout.connect(self.fit)
        self.fig_in = (8.0, 6.0)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(*(self.inset if page else (0, 0, 0, 0)))
        lay.addWidget(canvas, 0, Qt.AlignCenter)
        self.setMinimumSize(200, 150)
        # Abbildungen setzen beim Neuaufbau ihre Nenngröße (fig.set_size_inches); der Puffer wird dann eine Pixelzeile
        # kürzer als die Fläche, sobald deren Höhe aufgerundet wurde. Die unbedeckte Zeile zeigte die Hintergrundfarbe
        # des Designs – im dunklen Canvas eine helle Linie am unteren Rand, die beim Drehen flackerte. Deshalb vor
        # jedem Zeichnen angleichen.
        # Immer die Originale umhüllen, nie die Hülle eines früheren Gastgebers: der ε-Tab behält seine Fläche über
        # build_ui (Design/Sprache); die alte Hülle prüfte ihren gelöschten Gastgeber, ließ _draw_pending stehen und
        # die Fläche zeichnete bis zum Neustart nie wieder (Windows-Bericht 2026-11-20)
        orig = canvas.__dict__.setdefault("_host_orig", (canvas.draw, canvas._draw_idle))
        draw = orig[0]

        def matched(*a, **k):
            self.match_buffer()
            return draw(*a, **k)
        canvas.draw = matched
        idle = orig[1]

        def idle_after_fit():
            # Verborgen: erst beim Anzeigen zeichnen (paintEvent holt das ausstehende Zeichnen nach). Größe ändert sich
            # gleich (fit_timer läuft): nicht in der alten Größe zeichnen, fit() zeichnet danach ohnehin. Beim Öffnen
            # wurden Abbildungen sonst mehrfach gerechnet (Orbitale je ~0,4 s), auch auf verborgenen Seiten.
            # matplotlib ruft das über QTimer.singleShot ohne Empfänger: Fläche oder Gastgeber können inzwischen gelöscht
            # sein (Tab ersetzt) – dann nichts anfassen (Windows stürzte sonst mit access violation ab)
            from shiboken6 import isValid
            if not isValid(canvas) or not canvas.isVisible():
                return None
            if not (isValid(self) and isValid(self.fit_timer)):   # Gastgeber ersetzt, Fläche lebt (ε): zeichnen statt
                return idle()                                       # _draw_pending stehen zu lassen
            if self.fit_timer.isActive() and getattr(canvas, "_draw_pending", False):
                canvas._draw_pending = False
                return None
            return idle()
        canvas._draw_idle = idle_after_fit

    def set_figure_size(self, w_in, h_in):
        self.fig_in = (float(w_in), float(h_in))
        self.fit()

    def fit(self):
        w_in, h_in = self.fig_in
        aw = max(100, self.width() - self.inset[0] - self.inset[2])
        ah = max(80, self.height() - self.inset[1] - self.inset[3])
        dpi = max(30.0, min(aw / w_in, ah / h_in))
        ratio = getattr(self.canvas, "device_pixel_ratio", 1) or 1
        self.fig._original_dpi = dpi                       # Basis für HiDPI-Skalierung durch matplotlib
        self.fig._set_dpi(dpi * ratio, forward=False)
        width, height = int(round(w_in * dpi)), int(round(h_in * dpi))
        self.canvas.setFixedSize(width, height)
        self.match_buffer()
        self.canvas.draw_idle()

    def match_buffer(self):
        """Qt paints integer widget pixels; Agg truncates its floating dimensions. Match that buffer exactly, otherwise
        copy_from_bbox reads beyond its last column/row (strip of uninitialised pixels) or leaves one uncovered."""
        ratio = getattr(self.canvas, "device_pixel_ratio", 1) or 1
        dpi = self.fig.dpi
        self.fig.set_size_inches((math.ceil(self.canvas.width() * ratio) + 1e-7) / dpi,   # ceil: 125/150 % Skalierung
                                 (math.ceil(self.canvas.height() * ratio) + 1e-7) / dpi, forward=False)

    def paintEvent(self, ev):
        """Karte in Canvas-Farbe um die Vorschau: die Abbildung füllt sie optisch (nur Anzeige, nie im Export). Ohne eigenen
        Rand (Ergebnisseiten) die ganze Fläche: die Abbildung behält ihr Seitenverhältnis, daneben bleibt kein grauer Streifen."""
        from PySide6.QtGui import QColor, QPainter, QPen
        from elucida.app import canvas_theme as CANVAS
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#000000" if CANVAS._dark else "#ffffff"))
        if not self.margin:
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(self.rect(), 10, 10)
            return
        p.setPen(QPen(QColor(STYLE.colors()["border"]), 1))
        l_, t_, r_, b_ = self.card
        p.drawRoundedRect(self.rect().adjusted(l_, t_, -r_, -b_), 12, 12)

    def fill_card(self, group=None):
        """Die Fläche reicht bis an den Rahmen der Ergebniskarte `group`; Texte darunter behalten ihren Rand. Ohne group (Tabellen in
        derselben Karte) bleibt der Rand, die Abbildung wird nur mit dem Fenster wieder kleiner (`sizeHint`)."""
        self.fills, self.shrinks = group, True

    def sizeHint(self):
        """In der Karte nur das Mindestmaß: sonst hielte die Abbildung nach dem Verkleinern des Fensters die alte Höhe fest."""
        return self.minimumSize() if self.__dict__.get("shrinks") else super().sizeHint()

    def minimumSizeHint(self):
        return self.minimumSize() if self.__dict__.get("shrinks") else super().minimumSizeHint()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self.fit_timer.start()

    def showEvent(self, ev):
        """Wieder sichtbar (Reiter „Abbildung“, Anleitung -> Abbildung): Größe kann sich verborgen geändert haben."""
        super().showEvent(ev)
        if self.__dict__.get("fills"):                       # erst hier: der Aufbau des Tabs gleicht alle Kartenränder an
            v = self.fills.layout()
            v.setContentsMargins(0, 0, 0, 8 if v.count() > 1 else 0)
        self.fit_timer.start()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        if self.__dict__.get("fills"):                       # der Platzhaltertext derselben Karte hat wieder seinen Rand
            self.fills.layout().setContentsMargins(12, 12, 12, 12)


class TabDragger(core.Dragger):
    def __init__(self, F, cb, on_menu=None, on_empty=None):
        self.cb = cb
        super().__init__(F, None)
        if on_menu is not None:                       # Rechtsklick auf ein Label: Menü nach den Release-Handlern
            self.on_label_menu = lambda key: QTimer.singleShot(0, lambda: on_menu(key))
        if on_empty is not None:                      # Rechtsklick auf eine freie Stelle: „Label hier einfügen“
            self.on_empty_menu = lambda xy: QTimer.singleShot(0, lambda: on_empty(xy))

    def _report(self, lay0):
        QTimer.singleShot(0, lambda: self.cb(self.moved(lay0)))

    def release(self, ev):
        lay0, self._lay0 = self._lay0, None
        super().release(ev)
        if lay0 is not None:
            self._report(lay0)

    def scroll(self, ev):
        lay0 = self.F.current_layout()
        if super().scroll(ev):
            self._report(lay0)

    def key(self, ev):
        pass


# ----------------------------------------------------------------------------
SI_MAX_W_CM = 16.0                       # Abbildungen im SI-Export höchstens so breit wie der Satzspiegel


def export_pptx_extra(tab, base, out):
    """„Exportieren“ mit PPTX im Formate-Feld: Folie(n) wie die SI-Abbildung des Tabs (Bild + Unterschrift) als
    <base>.pptx dazu. Nur PPTX gewählt: die Abbildung, die der Export sonst als PDF schreibt, fällt weg (Zwischenordner)."""
    from elucida.si import pptx as PPTX
    name = (getattr(tab.main, "compound", None) or {}).get("name") or tab.main.export_name()
    work = PRJ.work_dir(tab.main.project_dir, "pptx")
    figs = PPTX.figures_from_blocks(tab.si_figure(work, name))
    if not figs:
        return out
    out = list(out) + [PPTX.write_pptx(PRJ.with_ext(base, ".pptx"), figs)]
    if not any(tab.fmt().get(e) for e in ("pdf", "svg", "png")):
        drop = PRJ.with_ext(Path(base).resolve(), ".pdf")
        for f in [f for f in out if Path(f).resolve() == drop]:
            Path(f).unlink(missing_ok=True)
            out.remove(f)
    return out


def si_image(F, svg, bonds=False):
    """Abbildung für den SI-Export: SVG (Vektor, Text als Pfade) + PNG-Ersatz -> ("image", PNG, b, h, SVG)."""
    from PIL import Image
    svg = Path(svg).resolve()
    F.cfg.update(output=str(svg), extra_formats=["png"], _base_dir=svg.parent, png_fast=True)
    F.export()
    png = svg.with_suffix(".png")
    PRE.remember(png, F, bonds=bonds)                                   # Schrift und Linien für die Prüfung der SI
    with Image.open(png) as im:
        w_cm, h_cm = (v / F.cfg["dpi"] * 2.54 for v in im.size)
    if w_cm > SI_MAX_W_CM:
        w_cm, h_cm = SI_MAX_W_CM, h_cm * SI_MAX_W_CM / w_cm
    return ("image", str(png), w_cm, h_cm, str(svg))


LINE_DEFAULTS = {k: core.TEXT_DEFAULTS[k] for k in ("line_w", "axis_w")}   # Teil des Textformats (R8: global/„Nur dieser Tab“)


def role_color(st, key, default):
    """Farbe einer Rolle der Stilkarte (feste Standardfarbe ohne Messungsliste, `COLOR_ROLES` des Tabs): eigene Wahl im
    Zustand des Tabs, sonst genau der bisherige Standard (Bilder pixelgleich). Farben je Messung gewinnen immer."""
    return (st or {}).get(key) or default


def style_keys(tab):
    """Farbrollen der Stilkarte im Zustand eines Tabs (Standard = Schlüssel fehlt); Linien stehen im Textformat."""
    return [k for k, _, _ in getattr(tab, "COLOR_ROLES", ())]


def apply_lines(fig, st):
    """Linienbreiten nach dem Zeichnen (vor Vorschau, Export und Word gleich) aus dem Textformat des Tabs
    (`main.text_format(key)`, global oder „Nur dieser Tab“ wie die Schrift): Kurven (Line2D, LineCollection) × `line_w`,
    Achsen und Striche absolut `axis_w`. Standard (1 ×, auto) fasst nichts an: Bilder pixelgleich. Mehrfach
    aufgerufen (build ruft super().build) wirkt es einmal: die gezeichnete Breite wird am Objekt gemerkt."""
    from matplotlib.collections import LineCollection
    f, a = float(st.get("line_w", 1.0) or 1.0), float(st.get("axis_w", 0.0) or 0.0)
    if f == 1.0 and not a:
        return
    for ax in fig.axes + [c for x in fig.axes for c in x.child_axes]:          # samt zweiter x-Achse (core.energy_draw)
        for ln in list(ax.lines) + [c for c in ax.collections if isinstance(c, LineCollection)]:
            w0 = ln.__dict__.setdefault("_lw0", np.asarray(ln.get_linewidth(), dtype=float))
            ln.set_linewidth(w0 * f)
        if a:
            for sp in ax.spines.values():
                sp.set_linewidth(a)
            ax.tick_params(which="major", width=a)
            ax.tick_params(which="minor", width=0.75 * a)          # Nebenstriche wie üblich etwas feiner


def own_texts(tab, F, fig):
    """Eigene Texte des Tabs (`st["text_over"]`, core.figtexts) in die gebaute Abbildung; Zeilen nach `F.text_rows`."""
    if F is not None and fig is not None:
        FT.apply_to(F, fig, (getattr(tab, "st", None) or {}).get("text_over"))


class PageTexts:
    """Karte „Beschriftungen im Bild“ nur mit den festen Texten einer Seite mit eigener Abbildung (Energieprofil/IRC,
    NICS, PXRD, Fluoreszenz-Lebensdauer …): derselbe Mechanismus wie in den Tabs (core.figtexts, `st["text_over"]` des
    Tabs), Einträge an die Ansicht `view()` gebunden; „Alle zurücksetzen“ betrifft nur diese Ansicht.
    Die Seite ruft nach dem Bauen `own_texts(tab, F, fig)` (auch Export/SI) und nach dem Zeichnen `fill(F)`."""

    def __init__(self, tab, view, redraw, title="lab_card"):
        self.tab, self.view, self.redraw = tab, view, redraw
        self.box = QGroupBox(T(title))
        self.box.setProperty("page_texts", True)          # neue Oberfläche: eigenes Thema der Seite (`add_page_figure`)
        def make():
            return LabelCard(self.box, self.get, self.set,
                             lambda w: tab.steps.reveal(w) if getattr(tab, "steps", None) else None, get_view=self.view)
        self.card = LateLabels(make, self.get, self.view) if getattr(tab, "RAW_COLUMN", False) else make()

    def get(self):
        return dict(self.tab.st.get("text_over") or {})

    def set(self, over):
        split_over(self.tab.st, dict(over or {}, **{k: o for k, o in (self.tab.st.get("label_over") or {}).items()}))
                                                           # Labels des Tabs bleiben unberührt
        self.redraw()
        self.tab.main.push_undo()

    def fill(self, F):
        self.card.fill(list(getattr(F, "text_rows", ())) if F is not None else [])


def _with_lines(build):
    """build(fig, …) eines Tabs mit dem Linien-Haken danach (FigureTab.__init_subclass__)."""
    if getattr(build, "_lines", False):
        return build

    def wrapped(self, fig, *a, **k):
        with self.drawing_style(fig) as style, \
                core.layout_dpi(fig if self.LINE_STYLE else None, build=True):   # Vorschau wie Export angeordnet (Moleküle regeln es selbst)
            res = build(self, fig, *a, **k)
            own_texts(self, res, fig)
        tf = getattr(self.main, "text_format", None)     # Vergleich/Pfad ohne Textformat: unverändert
        if self.LINE_STYLE and fig is not None and tf is not None:
            apply_lines(fig, tf(self.STATE_KEY))
        if style and res is not None:
            PRE.finish(fig, style)
            PRE.raster(res, style)
        if fig is not None and fig is getattr(self, "fig", None):   # nur die Vorschau (Export/Teilbilder nicht)
            self._roles_shown_idle = self.roles_idle
            if getattr(self, "tf_card", None) is not None:
                self.tf_card.sync_roles()                # Farbknöpfe nach dem, was das gezeigte Bild benutzt
        return res
    wrapped._lines = True
    wrapped.__doc__, wrapped.__name__ = build.__doc__, build.__name__
    return wrapped


def _unstyled(render):
    """Vorschau eines Tabs nie im Bildstil, auch wenn er erst während eines Exports gebaut oder neu gezeichnet wird."""
    if getattr(render, "_plain", False):
        return render

    @functools.wraps(render)
    def wrapped(self, *a, **k):
        with PRE.drawing(None):
            return render(self, *a, **k)
    wrapped._plain = True
    return wrapped


def fit_files(files, w_cm=None):
    """Fertige Bilder eines Exports, die nicht im Bildstil neu gezeichnet wurden (Moleküle, Energieprofil …), auf dessen Größe
    verkleinern; ohne Stil und für im Stil Gezeichnetes ändert sich nichts."""
    style = PRE.active()
    if style:
        from elucida.app.exporting import size_cm
        k = {}
        for f in sorted(map(Path, files), key=lambda p: p.suffix.lower() != ".svg"):
            if f.suffix.lower() in (".svg", ".pdf", ".png", ".tif") and f.is_file():
                if f.stem not in k:                        # je Abbildung ein Faktor, aus ihrer ersten lesbaren Datei
                    w, h = _pdf_cm(f) if f.suffix.lower() == ".pdf" else size_cm(f)
                    k[f.stem] = PRE.scale_of(style, w, h)
                if k[f.stem] < 0.995:
                    IMG.scale_file(f, k[f.stem])
    return files


def _pdf_cm(path):
    import pymupdf
    with pymupdf.open(str(path)) as doc:
        return doc[0].rect.width / 72 * 2.54, doc[0].rect.height / 72 * 2.54


def axes_to_cfg(own, cfg):
    """Eigene Achsenvorgaben (`FigureTab.axes_own`) in die Einstellungen der Abbildung."""
    for k in "xy":
        if own.get(k):
            cfg[k + "lim"] = [float(v) for v in own[k]]
        if own.get(k + "s"):
            cfg[k + "_step"] = float(own[k + "s"])
        if own.get(k + "n"):                                  # Zahlen: numbers | no_numbers | off (ganze Achse weg)
            cfg[k + "_axis"] = own[k + "n"]
    if own.get("x2"):                                         # zweite x-Achse: eV | kK (Schalter nur bei Spektren)
        cfg["energy_axis"] = own["x2"]


class FigureTab(OwnRanges, QWidget):
    """Gemeinsame Basis: Vorschau, Größe/Formate, Ziehen, Export, Speichern/Laden."""

    LINE_STYLE = True                    # Linienbreiten je Tab (Stilkarte); Moleküle/fremde Bilder (X-Ray, DFT, Weitere): aus
    roles_idle = {}                      # Rolle -> T-Schlüssel des Grunds, wo die Farbe im Bild nicht wirkt (Knopf ausgegraut); nur neu zuweisen
    COLOR_ROLES = ()                     # Stilkarte: (Schlüssel, Standardfarbe, Text) für feste Farben ohne Messungsliste

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        if "build" in cls.__dict__:
            cls.build = _with_lines(cls.__dict__["build"])
        if "render" in cls.__dict__:
            cls.render = _unstyled(cls.__dict__["render"])

    DEFAULT_STATE: dict = {}
    OLD_DEFAULTS, OLD_DATA = {}, ()      # geänderte Vorgaben (früherer Wert) und die Schlüssel, die Daten bedeuten
    STATE_KEY = ""
    # Karte „Beschriftungen im Bild“ (eigener Text / ausblenden je Label über SimpleFigure._make_labels); Zustand
    # st["label_over"] steht bewusst nicht in DEFAULT_STATE: alte Projekte bleiben unverändert, „Standardwerte“ und
    # Vorlagen lassen eigene Texte in Ruhe (eingegebene Angaben wie die Bildunterschrift; je Label zurücksetzbar);
    # ebenso st["extra_labels"] (eigene Labels, Rechtsklick auf eine freie Stelle)
    LABEL_CARD = False
    # was der Tab im Bild hat (Menü Format zeigt nur das): Schriften, Symbolschrift für λ/ε, Labels, Labelgröße, Rahmen
    TEXT_OPTS = ("fonts", "axis_sizes", "labels", "label_size", "axes_frame")
    X_RANGE = (100, 3500, 0, 10)         # x-Achse: min, max, Nachkommastellen, Schritt (Spektren: nm)
    GUIDE = ""                           # Schlüssel der Anleitung im leeren Tab (guide_<GUIDE>_…), "" = nur Text
    GUIDE_ACTION = None                  # (Textschlüssel, Methode) für den Knopf in der Anleitung
    GUIDE_EXTRA = None                   # Methode -> weiteres Widget in der Anleitung (Overlay: „Aus Tabs ▾“)
    MAIN_SI = False                      # True: Hauptknopf (blau) ist „SI (Word)“ in der Leiste, nicht „Exportieren“
    STEP_LABELS = STEP_LABELS            # Namen der Schritte der linken Spalte (i18n-Schlüssel), je Tab änderbar
    XRANGE_TEXT = "xrange"
    panel = {}                           # Feld einer Zusammenstellung (app/compare_panels.py): scale, margins, xlim, inner
    _style = None                        # Bildstil der Abbildung, die gerade für SI oder Export entsteht (`drawing_style`)

    def __init__(self, main, state):
        super().__init__(getattr(main, "tab_parent", None))
        self.main = main
        self.st = state
        if any(self.st.get(k) for k in self.OLD_DATA):       # Daten von früher: gemeint war die frühere Vorgabe
            for k, v in self.OLD_DEFAULTS.items():
                self.st.setdefault(k, v)
        for k, v in self.DEFAULT_STATE.items():
            self.st.setdefault(k, copy.deepcopy(v))
        self.F = None
        self.dragger = None
        self.hover = None
        self._loading = False
        self.timer = PACE.RenderTimer(self, 350)
        self.timer.timeout.connect(self.render)
        self.fig = MplFigure(figsize=(8, 6), dpi=PREVIEW_DPI)
        self.canvas = register_canvas(FigureCanvasQTAgg(self.fig))
        # Rahmen von außen nach innen: jedes Umhängen poliert den ganzen Teilbaum neu (von innen nach außen gebaut bekam ein
        # Tab mit 1300 Widgets 16000 Stilwechsel, ~1 s)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self._split = split = QSplitter(Qt.Horizontal)
        lay.addWidget(split)
        left_col, right_col = QWidget(), QWidget()
        split.addWidget(left_col)
        split.addWidget(right_col)
        cv = QVBoxLayout(left_col)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        ls = QScrollArea()
        cv.addWidget(ls, 1)
        left = QWidget()
        ls.setWidget(left)
        raw = self.RAW_COLUMN                              # Spalte trägt nur den Zustand und ist nie zu sehen
        if raw:
            left.setProperty("tidied", True)
            STYLE.stays_hidden(left_col)
        self.lv = QVBoxLayout(left)
        self.build_controls()
        self.grp_common = self.common_box()
        self.lv.addWidget(self.grp_common)
        self.label_card = None
        if self.LABEL_CARD and raw:
            self.label_card = self.late_labels()
        elif self.LABEL_CARD:                              # Labels im Bild: eigener Text, ausblenden, zurücksetzen
            g = QGroupBox(T("lab_card"))
            self.label_card = LabelCard(g, self.label_over_all, self.set_label_over,
                                        lambda w: self.steps.reveal(w) if getattr(self, "steps", None) else None,
                                        self.extra_here, self.set_extra_labels, self.card_view)
            self.lv.addWidget(g)
        hint = QLabel(T(self.DRAG_HINT), alignment=Qt.AlignHCenter)      # Fußnote unter den Karten: mittig
        hint.setWordWrap(True)
        hint.setStyleSheet(HINT_CSS)
        hint.setContentsMargins(STYLE.CARD_PAD, 0, STYLE.CARD_PAD, 0)    # nicht breiter als der Karteninhalt
        self.lv.addWidget(hint)
        self.lv.addStretch(1)
        if not raw:
            align_forms(left.findChildren(QFormLayout))
        self.folds, self._to_right = [], []
        self.arrange()                                   # einklappen / Zeilen gruppieren / Ergebnisse nach rechts
        if raw and any(g.findChildren(QFormLayout) for g, _t in self._to_right):     # Formulare auf Ergebnisseiten sieht man
            align_forms(left.findChildren(QFormLayout))
        self.tf_card = None
        # Schrift und Rahmen: letzte Karte im Schritt Darstellung (nicht im Reaktionspfad: dort gilt das Format des Projekts)
        if self.TEXT_OPTS and hasattr(main, "update_text_format"):
            c_ = self.tf_card = TextFormatCard(main, self.STATE_KEY, self.TEXT_OPTS, self if self.LINE_STYLE else None)
            c_.box = QGroupBox(T("tf_title_colors" if self.COLOR_ROLES else "tf_title_lines" if self.LINE_STYLE
                                  else "tf_title"))
            QVBoxLayout(c_.box).addWidget(c_)
            last = self.grp_common if self.label_card is None or raw else self.label_card.body    # bleibt die letzte Karte
            self.lv.insertWidget(self.lv.indexOf(last) + 1, c_.box)
            c_.fold = STYLE.Fold(c_.box, f"{self.STATE_KEY}/text_format", main.settings, c_.differs)
            self.folds.append(c_.fold)
        self.chain_row = None
        if type(self).chain is not FigureTab.chain:      # Rechenweg: erste Karte im Schritt Auswertung
            g = QGroupBox(T("chain_title"))
            g.setToolTip(T("chain_tip"))
            self.chain_row = STYLE.ChainRow()
            QVBoxLayout(g).addWidget(self.chain_row)
            self.lv.insertWidget(0, g)
        cap = getattr(self, "grp_caption", None)         # Bildunterschrift steht rechts im Reiter „SI-Text“
        if cap is not None:
            self.lv.removeWidget(cap)
            cap.setParent(None)
        STYLE.tidy(left)
        det = getattr(self, "det", None)                 # Einstellungen des gewählten Eintrags: erst nach Auswahl
        if isinstance(det, QGroupBox):
            STYLE.hint_when_disabled(det, T("card_select_first", t=det.title()))
        if not raw:                                       # misst den ganzen Inhalt
            ls.setWidgetResizable(True)
        ls.setFrameShape(QFrame.NoFrame)
        ls.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Fußleisten bleiben sichtbar, auch wenn die Spalte gescrollt wird. Links: Zurücksetzen ▾ · Vorlagen ▾ … Weiter;
        # rechts unter der Abbildung: Bildunterschrift … Exportieren (Entwurf 2026-11)
        clear = getattr(self.main, "clear_tab", None)          # Vergleich/Pfad: ihr Zustand gehört dem Gastgeber
        b_reset = self.btn_reset = reset_button(self.reset_layout, self.reset_defaults,
                                                clear and (lambda: clear(self.main.tab_key_of(self))))
        b = QPushButton(T("tab_presets"))
        b.setToolTip(T("tab_presets_tip"))
        m = QMenu(b)
        for txt, fn, tip in ((T("tab_save"), self.save_setup, T("tab_save_tip")),
                             (T("tab_load"), self.load_setup, T("tab_load_tip"))):
            a = m.addAction(txt, fn)
            a.setToolTip(tip)
        m.setToolTipsVisible(True)
        b.setMenu(m)
        self.btn_presets = b
        self.btn_next = next_step_button()
        self.btn_export = QPushButton(STYLE.icon("export", "on_accent"), T("btn_export"))
        self.btn_export.setProperty("accent", True)
        self.btn_export.setToolTip(T("btn_export_tip"))
        self.btn_export.setDefault(True)
        from elucida.app import export_popup as POP
        if not POP.setup(self.btn_export, self.main, self.export_dialog) and getattr(self.main, "EXPORT_TAB", False):
            self.btn_export.hide()                        # alte Oberfläche: Exportieren im Tab „Export“, Strg+E bleibt
        bar = side_bar(b_reset, self.btn_presets, self.btn_next, stretch_at=2)
        cv.addWidget(bar)
        self.steps = NoSteps() if raw else StepColumn(
            left, cv, self.STEP_LABELS, settings=self.main.settings, name=self.STATE_KEY, next_button=self.btn_next,
            changed=lambda page: any(f.changed is not None and f.changed() for f in self.folds if page.isAncestorOf(f.group)))
        # so breit wie der Inhalt, sonst schneidet die Spalte rechts ab (macOS blendet die Leiste aus); nach dem ersten
        # Anzeigen neu bestimmt (fit_left), weil Qt vor dem Stylesheet andere (unter Windows größere) Breiten meldet
        self._left_parts = (left, bar, ls, left_col)
        if not raw:
            left_col.setMinimumWidth(self._left_width())
        self.host = CanvasHost(self.canvas, self.fig, page=True)
        # Leer-Zustand: Anleitung (was herauskommt, welche Dateien, Schritte) statt einer weißen Abbildung
        act = getattr(self, self.GUIDE_ACTION[1], None) if self.GUIDE_ACTION else None
        extra = getattr(self, self.GUIDE_EXTRA)() if self.GUIDE_EXTRA else None
        main_si = self.MAIN_SI and not self.btn_export.property("exportButton")
        if main_si:                                       # alte Oberfläche: Hauptknopf ist „SI (Word)“ in der Leiste
            STYLE.set_accent(self.btn_export, False, "export")
        empty = EmptyGuide(self.GUIDE, (T(self.GUIDE_ACTION[0]), act) if act else None, extra,
                           None if main_si else self.btn_export) if self.GUIDE else None
        if empty is None:
            empty = QLabel(T("tab_empty"), alignment=Qt.AlignCenter, wordWrap=True)
            empty.setStyleSheet(HINT_CSS + " font-size: 14px;")
        self.preview_stack = QStackedWidget()
        self.preview_stack.addWidget(page_wrap(empty))
        self.preview_stack.addWidget(self.host)
        self.empty_guide = empty if isinstance(empty, EmptyGuide) else None
        if self.MAIN_SI:
            self.preview_stack.currentChanged.connect(lambda *_: self.main.sync_main_button())
        # Hinweise beim Zeichnen (z. B. Kurve ausgelassen) hier im Tab, nicht nur im Protokoll
        self.lbl_note = STYLE.SciLabel()
        self.lbl_note.setWordWrap(True)
        self.lbl_note.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_note.setContentsMargins(PAGE_INSET[0], 0, PAGE_INSET[2], 10)
        self.lbl_note.hide()
        self.__dict__.setdefault("_notes", [])
        rv = QVBoxLayout(right_col)
        rv.setContentsMargins(0, PAGE_TOP, 0, 0)
        rv.setSpacing(0)
        # Reiterzeile in jedem Tab, auch nur mit „Abbildung“: Abbildung und Karten links beginnen auf derselben Höhe
        self.right_tabs = result_tabs()
        rv.addWidget(self.right_tabs, 1)
        self.right_tabs.addTab(self.preview_stack, T("tab_figure"))
        rv.addWidget(self.lbl_note)
        self.lbl_cap_bar = CaptionLabel()
        rv.addWidget(side_bar(self.lbl_cap_bar, self.btn_export))
        for g, title in self._to_right:                   # Ergebnisse als Reiter neben der Abbildung
            self.move_right(g, title)
        self._build_si_page()
        self._link_cards(left)
        self.kpi_box = kpi_corner(self.right_tabs)        # Ergebnis auf einen Blick, rechts in der Reiterzeile
        self.right_tabs.currentChanged.connect(lambda *_: self.refresh_summary())
        split.setSizes([left_col.minimumWidth(), 900])
        self.column_fit = None if raw else STYLE.fit_column(left, ls, bar, left_col, split)
        self._render_pending, self._first_done, self._after_first = False, False, []
        self.sync_caption_bar()
        self.steps.refresh()
        QTimer.singleShot(0, self, self._first_render)

    def sync_caption_bar(self):
        """Bildunterschrift der SI in der Fußleiste unter der Abbildung (eine Zeile, ganz im Tooltip)."""
        name = (getattr(self.main, "compound", None) or {}).get("name") or "X"
        try:                                              # ohne Abbildung keine Unterschrift (HRMS zeigte eine zur Anleitung)
            cap = self.si_caption(name) if getattr(self, "F", None) is not None else ""
        except Exception:
            cap = ""
        head = f"{html.escape(T('caption_bar'))} · Figure Sn: "
        text = html.unescape(re.sub(r"<[^>]+>", "", cap))
        self.lbl_cap_bar.set_full(f"{T('caption_bar')} · Figure Sn: {text}" if text else "", rich=head + cap if text else None)

    def _first_render(self):
        """Erstes Zeichnen nach dem Aufbau: sofort, wenn der Tab zu sehen ist, sonst beim ersten Anzeigen (beim
        Öffnen eines Projekts sind elf von zwölf Tabs verborgen – das Zeichnen aller Abbildungen kostete ~1 s)."""
        if self._first_done:                              # ein Export kam zuvor (`ensure_rendered`)
            return
        if self.isVisible():
            self._render_first()
        else:
            self._render_pending = True

    def _render_first(self):
        """Zeichnen aus `_first_render`/`showEvent`/`ensure_rendered`; danach die Rückrufe von `apply_view`."""
        try:
            self.render()
        finally:
            self._first_done = True
            fns, self._after_first = getattr(self, "_after_first", []), []
            for fn in fns:
                fn()

    def showEvent(self, ev):
        super().showEvent(ev)
        if getattr(self, "_render_pending", False):
            self._render_pending = False
            QTimer.singleShot(0, self, self._render_first)

    def ensure_rendered(self):
        """Abbildung jetzt zeichnen, falls sie wegen eines verborgenen Tabs noch aussteht (z. B. vor Zugriff auf F), auch bei einem
        eben erst gebauten Tab: sonst fehlten im Export Tabellen, die das Zeichnen füllt."""
        if getattr(self, "_render_pending", False) or not getattr(self, "_first_done", True):
            self._render_pending = False
            self._render_first()

    def compound_changed(self):
        """Verbindung des Projekts geändert (MainWindow.set_compound ruft das in jedem gebauten Tab): Abbildung und
        Unterschrift neu, verborgen erst beim Anzeigen. Tabs mit Feldern aus der Verbindung ergänzen das."""
        if self.isVisible():
            self.timer.start()
        else:
            self._render_pending = True

    # -- Bausteine ------------------------------------------------------------
    def build_controls(self):
        raise NotImplementedError

    def fmt(self):
        """Exportformate {pdf, svg, png, pptx}: im Hauptfenster die des Tabs „Export“ (für alle Abbildungen), im
        Vergleich/Pfad die eigenen (`st["fmt"]`, Karte „Achsen, Größe und Formate“); während „Exportieren“ überall die dort
        gewählten (`exporting.formats`)."""
        own = self.main.__dict__.get("_fmt_override")
        if own:
            return dict(own)
        f = getattr(self.main, "export_fmt", None)
        return f() if getattr(self.main, "EXPORT_TAB", False) and f is not None else self.st["fmt"]

    def common_box(self):
        own = not getattr(self.main, "EXPORT_TAB", False)  # Formate hier nur ohne Tab „Export“ (Vergleich, Pfad)
        g = QGroupBox(T("grp_export" if own else "grp_axes_size"))
        f = make_form(g)
        st = self.st
        row = QHBoxLayout()
        self.cb_xauto = QCheckBox(T("xrange_auto"))
        self.cb_xauto.setChecked(st["x_auto"])
        lo, hi, dec, step = self.X_RANGE
        self.sp_xmin = QDoubleSpinBox(decimals=dec, minimum=lo, maximum=hi, singleStep=step, value=st["x_min"])
        self.sp_xmax = QDoubleSpinBox(decimals=dec, minimum=lo, maximum=hi, singleStep=step, value=st["x_max"])
        for w in (self.cb_xauto, self.sp_xmin, QLabel("–"), self.sp_xmax):
            row.addWidget(w)
        f.addRow(T(self.XRANGE_TEXT), row)
        self.sp_ymax = QDoubleSpinBox(decimals=2, minimum=0, maximum=1e6, singleStep=0.1, value=st["ymax"])
        self.sp_ymax.setSpecialValueText(T("auto"))
        f.addRow(T("ymax"), self.sp_ymax)
        self.cmb_size = QComboBox()
        for key in ("half_a4", "custom", "std"):
            self.cmb_size.addItem(T({"half_a4": "size_half_a4", "custom": "size_custom", "std": "size_std"}[key]), key)
        self.cmb_size.setCurrentIndex(self.cmb_size.findData(st["size"]))
        f.addRow(T("size"), self.cmb_size)
        row = QHBoxLayout()
        self.sp_w = QDoubleSpinBox(decimals=1, minimum=4, maximum=40, singleStep=0.5, suffix=" cm", value=st["w_cm"])
        self.sp_h = QDoubleSpinBox(decimals=1, minimum=3, maximum=40, singleStep=0.5, suffix=" cm", value=st["h_cm"])
        row.addWidget(self.sp_w)
        row.addWidget(QLabel("×"))
        row.addWidget(self.sp_h)
        f.addRow(T("size_wh"), row)
        row = QHBoxLayout()
        self.cb_fmt = {}
        # PPTX: eine Folie mit Bild und Unterschrift (si/pptx.py); nur im Hauptfenster (Vergleich/Pfad exportieren selbst)
        for e in ("pdf", "svg", "png") + (("pptx",) if hasattr(self.main, "notify") else ()):
            cb = QCheckBox(e.upper())
            cb.setChecked(st["fmt"].get(e, e != "pptx"))
            self.cb_fmt[e] = cb
            if own:
                row.addWidget(cb)
            else:                                           # nur Träger von st["fmt"] (alte Verbindungen)
                cb.setParent(g)
                cb.hide()
        row.addStretch(1)
        if own:
            f.addRow(T("formats"), row)
        for w in (self.sp_xmin, self.sp_xmax, self.sp_ymax, self.sp_w, self.sp_h):
            w.valueChanged.connect(self.changed)
        self.cb_xauto.toggled.connect(self.changed)
        self.cmb_size.currentIndexChanged.connect(self.changed)
        for cb in self.cb_fmt.values():
            cb.toggled.connect(self.changed)
        self._sync_common()
        return g

    _size_scale = {}                                         # Bild -> Wert im Zustand je gezeichneter Breite (ein Foto statt zwei: 3)

    def size_spin(self, form, key, layout_key, lo=3.0, hi=90.0):
        """Größenfeld (% der Plotbreite) für ein Bild; Mausrad im Plot hält es aktuell."""
        sp = QDoubleSpinBox(decimals=1, minimum=lo, maximum=hi, singleStep=1, suffix=" %",
                            value=self.st.get(key, 20.0))
        self._size_spins = getattr(self, "_size_spins", {})
        self._size_spins[layout_key] = (sp, key)

        def changed(v):
            if self._loading:
                return
            s = round(v * self._size_scale.get(layout_key, 1.0), 1)
            self.st[key] = s + 0.01 if s == self.DEFAULT_STATE.get(key) else s   # genau die Vorgabe hieße „automatisch“
            lay = self.layout()
            if layout_key in lay and len(lay[layout_key]) == 4:
                x, y, w, h = lay[layout_key]
                nw = v / 100
                nh = h * nw / w
                lay[layout_key] = [min(max(x + (w - nw) / 2, 0), max(0, 1 - nw)),
                                   min(max(y + (h - nh) / 2, 0), max(0, 1 - nh)), nw, nh]
            self.timer.start()
        sp.valueChanged.connect(changed)
        form.addRow(T("img_size"), sp)
        return sp

    STRUCT_AIR = 0.03                                        # Struktur allein im Bild: Abstand zu Kurven und Text

    def struct_is_auto(self, layout_key="image_struktur"):
        """Größe der Struktur noch wie vorgegeben und sie selbst nicht verschoben: passend zur Schrift setzen."""
        return self.st.get("struct_w") == self.DEFAULT_STATE.get("struct_w") and layout_key not in self.layout()

    def struct_width(self, path, cfg):
        """Breite einer Struktur, die allein im Bild steht, in % der Plotbreite: Atomsymbole etwas kleiner als die Legende,
        mindestens die Vorgabe, höchstens gut ein Drittel breit und zwei Fünftel hoch. Eigene Größe geht vor."""
        w = self.st.get("struct_w", 20.0)
        if not self.struct_is_auto():
            return w
        rgba, size, rect = self.structure_asset(path)["rgba"], cfg["figsize_in"], cfg["axes_rect"]
        high = 40 * rgba.shape[1] / rgba.shape[0] * size[1] * rect[3] / (size[0] * rect[2])
        return max(w, min(high, self.struct_auto_w([path], cfg, w, cap=36.0)))

    def sync_sizes(self, layout, drawn=False):
        """Größenfelder nach dem Bild. drawn: nach dem Zeichnen; eine automatische Größe wird dann nur angezeigt."""
        grouped = getattr(self, "_struct_drawn", {})         # gemeinsamer Maßstab: die Größe kommt aus struct_w
        for lk, (sp, key) in getattr(self, "_size_spins", {}).items():
            auto = drawn and key == "struct_w" and self.struct_is_auto(lk)
            if lk in layout and len(layout[lk]) == 4 and (auto or lk not in grouped):
                v = round(layout[lk][2] * 100, 1)
                s = round(layout[lk][2] * 100 * self._size_scale.get(lk, 1.0), 1)
                if not auto and abs(s - self.st.get(key, 0.0)) > 0.05:
                    self.st[key] = s
                sp.blockSignals(True)
                sp.setValue(v)
                sp.blockSignals(False)

    def _sync_common(self):
        auto = self.cb_xauto.isChecked()
        self.sp_xmin.setEnabled(not auto)
        self.sp_xmax.setEnabled(not auto)
        if self.cmb_size.currentData() == "half_a4":
            for sp, v in ((self.sp_w, 16.0), (self.sp_h, 11.0)):
                sp.blockSignals(True)
                sp.setValue(v)
                sp.blockSignals(False)
        custom = self.cmb_size.currentData() == "custom"
        self.sp_w.setEnabled(custom)
        self.sp_h.setEnabled(custom)

    def collect_common(self):
        st = self.st
        st.update(x_auto=self.cb_xauto.isChecked(), x_min=self.sp_xmin.value(), x_max=self.sp_xmax.value(),
                  ymax=self.sp_ymax.value(), size=self.cmb_size.currentData(), w_cm=self.sp_w.value(),
                  h_cm=self.sp_h.value(), fmt={e: cb.isChecked() for e, cb in self.cb_fmt.items()
                                               if e != "pptx" or cb.isChecked()})   # aus = kein Schlüssel (Standard)

    def changed(self, *_):
        if self._loading:
            return
        self.collect_common()
        self._sync_common()
        self.collect()
        self.ranges_follow()
        self.timer.start()

    def collect(self):
        pass

    # -- Daten-Cache (im Hauptfenster, übersteht Sprachwechsel) ------------------
    def cache(self, key, fn):
        c = self.main.extra_cache
        if key not in c:
            try:
                c[key] = fn()
            except Exception as ex:          # Datei merken: Exporte nennen sie, wenn sie den Teil auslassen
                if error_file(ex) is None and isinstance(key, tuple):
                    ex.elucida_file = next((k for k in key if isinstance(k, str) and os.path.isfile(k)), None)
                raise
        return c[key]

    def samples(self, path):
        return self.cache(("samples", path), lambda: core.read_samples([path]))

    def sample(self, path, key):
        for s_ in self.samples(path):
            if s_["key"] == key:
                return s_
        return None

    def structure_asset(self, path, color=None):
        return self.cache(("struct", path, color), lambda: IMG.load_structure(path, color=color))

    def struct_auto_w(self, paths, cfg, default_w, cap=24.0):
        """Breite der breitesten Struktur in % der Plotbreite, bei der ihre Atomsymbole etwas kleiner als die Legende sind
        (Verhältnis Bindung : Schrift wie im ACS-Zeichenstil, 14.4 : 10 pt); höchstens `cap`. Ohne CDXML `default_w`."""
        units = max((u for u in map(IMG.structure_units, paths) if u), default=None)
        if not units:
            return default_w
        ax_w_pt = cfg["figsize_in"][0] * cfg["axes_rect"][2] * 72
        return min(cap, max(8.0, 100 * units * 1.44 * 0.85 * core.legend_size(cfg) / ax_w_pt))

    def structure_images(self, items, default_w=20.0, between=False, width=None):
        """Strukturen mehrerer Verbindungen oder Spektren in einem Bild: [(id, Pfad, Farbe oder None, prefer)] ->
        Bildeinträge im selben Zeichenmaßstab (gleiche Bindungslänge, `IMG.structure_units` aus der CDXML); die
        breiteste bekommt `struct_w` % der Plotbreite (Nutzerwunsch 2026-11-13: alle Moleküle gleich groß, eine Größe
        für alle). Ohne CDXML gibt es keinen Maßstab: volle Breite. Das Mausrad auf einer Struktur ändert `struct_w`
        (`layout_changed`); mehrere Strukturen schrumpfen bei Platzmangel nicht einzeln. between: Platz auch zwischen
        gestapelten Kurven suchen (nur nicht auf einer Linie)."""
        w = (width or self.st.get("struct_w") or default_w) / 100
        out, paths = [], [it[1] for it in items]
        for i, (id_, path, color, prefer) in enumerate(items):
            if path in paths[:i]:                             # dieselbe Verbindung noch einmal: eine Struktur für alle,
                continue                                      # schwarz (sie gehört zu keiner einzelnen Kurve)
            color = color if paths.count(path) == 1 else None
            try:
                asset = self.structure_asset(path, color)
            except Exception as ex:
                self.note_unreadable(path, ex)
                continue
            out.append({"file": path, "id": id_, "prefer": prefer, "_asset": asset, "_units": IMG.structure_units(path)})
        top = max((im["_units"] for im in out if im["_units"]), default=None)
        self._struct_drawn, self._struct_w0 = {}, w * 100
        for im in out:
            u = im.pop("_units")
            im["width"] = w * u / top if u and top else w
            im["fixed"] = len(out) > 1
            im["keep_width"] = True                       # eine gespeicherte Einzelgröße (ältere Stände) gilt nicht mehr
            im["between"] = between
            self._struct_drawn["image_" + im["id"]] = im["width"]
        return out

    def photo_asset(self, path, method):
        if method in ("auto", "isnet") and not self.main.ensure_model():
            method = "grabcut" if method == "isnet" else "auto"
        cdir = self.main.cache_dir(path)
        return self.cache(("photo", path, method), lambda: IMG.load_photo(path, method, cdir))

    # -- Abbildung ----------------------------------------------------------------
    @contextlib.contextmanager
    def drawing_style(self, fig):
        """Bildstil der SI (si/presets.py) für diese eine Abbildung, wenn gerade für SI oder Export gezeichnet wird: nie die
        Vorschau, nie Moleküle, fremde Bilder und Felder einer Zusammenstellung. Der Zustand des Tabs bleibt unberührt: die
        Lage der Labels kommt als Kopie (`layout`), Merker der Vorschau werden zurückgesetzt."""
        on = fig is not None and not isinstance(fig.canvas, QWidget) and self.LINE_STYLE and not self.panel \
            and type(self).size_key is FigureTab.size_key
        keep, self._style = self._style, PRE.for_tab(PRE.active(), self.style_key()) if on else None
        drawn = {k: self.__dict__.get(k) for k in ("_struct_drawn", "_struct_w0") if k in self.__dict__} if self._style else {}
        try:
            yield self._style
        finally:
            self._style = keep
            self.__dict__.update(drawn)

    def style_key(self):
        """Tab in den Verweisen der SI (`si/items.py`)."""
        return getattr(self.main, "tab_key_of", lambda _t: None)(self)

    def si_rules(self):
        """Gewählte Datenregeln (Grenzen für HRMS und EA) der Verbindung bzw. des Projekts; None = keine, alles wie bisher."""
        from elucida.app import si_doc as SIDOC
        return SIDOC.chosen(self.main, "rules")

    def drawn_size(self):
        """Größe der Abbildung in cm, die gerade entsteht."""
        st = self.st
        w, h = (core.DEFAULTS["figsize_in"][k] * 2.54 for k in (0, 1)) if st["size"] == "std" else (st["w_cm"], st["h_cm"])
        return PRE.size_cm(self._style, w, h) if self._style else (w, h)

    def base_cfg(self):
        self.ranges_follow()
        st = self.st
        cfg = core.deep_merge(core.DEFAULTS, {})
        cfg["_base_dir"] = Path.home()
        if self._style:
            core.apply_export_size(cfg, *self.drawn_size())
        elif st["size"] != "std":
            core.apply_export_size(cfg, st["w_cm"], st["h_cm"], self.panel.get("scale"))
        if self.panel:
            cfg["in_panel"] = True                           # Feld einer Zusammenstellung (langer y-Titel: umbrechen)
        if self.panel.get("margins"):
            cfg["min_margins"] = self.panel["margins"]
        core.apply_text_format(cfg, self.main.text_format(self.STATE_KEY))
        fmts = [e for e in ("pdf", "svg", "png") if self.fmt().get(e)] or ["pdf"]
        if self._style:                                   # Schrift in den Grenzen des Stils; TIFF als weitere Datei
            PRE.fit_cfg(cfg, self._style)
            fmts += PRE.more_formats(self._style)
        elif PRE.active():                                # wird nach dem Zeichnen verkleinert (`fit_files`, `presets.fit_blocks`)
            fmts += PRE.more_formats(PRE.active())
            if not self.panel:
                PRE.scaled_cfg(cfg, PRE.for_tab(PRE.active(), self.style_key()), *self.drawn_size())
        cfg["_main_fmt"], cfg["extra_formats"] = fmts[0], fmts[1:]
        if self.st.get("label_over"):                     # eigene Texte / ausgeblendete Labels (Karte „Beschriftungen im Bild“)
            cfg["label_over"] = self.st["label_over"]
        if self.st.get("text_over"):                      # eigene Achsentitel, Legende, Inset … (core.figtexts)
            cfg["text_over"] = self.st["text_over"]
        if self.extra_here():                             # eigene Labels (nur das Bild, nie Unterschrift/Methodentext)
            cfg["extra_labels"] = self.extra_here()
        return cfg

    def size_key(self):
        return "std" if self.st["size"] == "std" else f"{self.st['w_cm']:g}x{self.st['h_cm']:g}"

    def layout_key(self):
        """Größe, deren gespeicherte Lagen gelten. Im Bildstil: die gezeichnete, wenn es dort welche gibt, sonst die des Tabs
        (gleiches Seitenverhältnis, Lagen sind Anteile der Achse)."""
        if self._style:
            key = "{:g}x{:g}".format(*self.drawn_size())
            if self.st["layout"].get(key):
                return key
        return self.size_key()

    def layout(self):
        if self._style:                                   # nur zum Zeichnen: Kopie, nichts wird angelegt
            return copy.deepcopy(self.st["layout"].get(self.layout_key()) or {})
        return self.st["layout"].setdefault(self.size_key(), {})

    def figure_spec(self):
        """-> (cfg, curves, labels, sticks) oder None."""
        raise NotImplementedError

    def build(self, fig):
        with self.drawing_style(fig) as style:
            F = self._build(fig)
        if style and F is not None:
            PRE.finish(fig, style)
            PRE.raster(F, style)
        return F

    def _build(self, fig):
        quiet = core.LOG
        core.LOG = IMG.LOG = lambda *a: None      # Basislinien-Meldungen nicht bei jedem Neuzeichnen
        try:
            spec = self.figure_spec()
        finally:
            core.LOG = IMG.LOG = quiet
        if spec is None:
            return None
        cfg, curves, labels, sticks = spec
        self.axes_apply(cfg)
        core.setup_fonts(plt, cfg)
        F = X.SimpleFigure(plt, cfg, curves, labels, self.layout(), fig=fig, sticks=sticks)
        own_texts(self, F, fig)                           # Tabs ohne eigenes build (dort über _with_lines)
        return F

    def axes_apply(self, cfg):
        axes_to_cfg(self.axes_own(), cfg)
        if self.panel.get("xlim"):                            # Zusammenstellung: gemeinsame x-Achse mit dem Feld darunter
            cfg["xlim"] = list(self.panel["xlim"])
        if self.panel.get("inner"):
            cfg["x_axis"], cfg["xlabel"] = "no_numbers", ""

    def axes_to(self, view, ax_x, *ax_y):
        """Eigene Achsenvorgaben (`st["axes"][view]`) auf die fertige Abbildung einer Ergebnisseite anwenden (wie
        `axes_apply` bei der Abbildung des Tabs); ohne eigenen Wert bleibt sie unverändert. Mehrere y-Achsen: Bereich und
        Teilstriche gelten für die erste, die Zahlen für alle."""
        own = (self.st.get("axes") or {}).get(view) or {}
        for k, axs in (("x", (ax_x,)), ("y", ax_y)):
            if own.get(k):
                getattr(axs[0], f"set_{k}lim")([float(v) for v in own[k]])
            if core.ticks_fit(getattr(axs[0], f"get_{k}lim")(), own.get(k + "s")):
                from matplotlib.ticker import MultipleLocator
                getattr(axs[0], k + "axis").set_major_locator(MultipleLocator(float(own[k + "s"])))
            for ax in (getattr(a, k + "axis") for a in axs):
                if own.get(k + "n") == "off":
                    ax.set_visible(False)
                elif own.get(k + "n") == "no_numbers":
                    ax.set_tick_params(which="both", **{"labelbottom" if k == "x" else "labelleft": False})

    # -- linke Spalte ordnen ------------------------------------------------------
    def _left_width(self):
        left, bar, ls, _ = self._left_parts
        return (max(420, left.minimumSizeHint().width(), bar.minimumSizeHint().width())
                + ls.verticalScrollBar().sizeHint().width() + 4)

    def fit_left(self):
        """Linke Spalte auf ihre tatsächliche Mindestbreite (STYLE.ColumnFit, läuft auch von selbst bei Änderungen)."""
        if self.column_fit is not None:
            self.column_fit.fit()

    # -- linke Spalte ordnen (Karten) -------------------------------------------
    def group_titled(self, key):
        root = self.lv.parentWidget()                    # linke Spalte (hängt beim Ordnen noch nicht am Tab)
        return next(g for g in root.findChildren(QGroupBox) + self.findChildren(QGroupBox) if g.title() == T(key))

    def fold(self, group, name, keys=None, opened=False):
        """Karte einklappbar machen; keys: Zustandsschlüssel für „(geändert)“ (Vergleich mit DEFAULT_STATE)."""
        changed = (lambda: any(self.st.get(k) != self.DEFAULT_STATE.get(k) for k in keys)) if keys else None
        f = STYLE.Fold(group, f"{self.STATE_KEY}/{name}", self.main.settings, changed, opened)
        self.folds.append(f)
        return f

    def to_right(self, group, title):
        self._to_right.append((group, title))

    def arrange(self):
        """Standard: „Achsen, Größe und Formate“ eingeklappt; die Bildunterschrift steht rechts im Reiter „SI-Text“
        (`_build_si_page`). Tabs ergänzen (super())."""
        self.fold(self.grp_common, "common", ("x_auto", "ymax", "size", "w_cm", "h_cm")
                  + (() if getattr(self.main, "EXPORT_TAB", False) else ("fmt",)))

    # -- Rechenweg, Ergebnis-Kacheln, SI-Text (Entwurf 2026-11) --------------------------
    SI_PAGE = True                     # Reiter „SI-Text“ (Bildunterschrift, Methodentext) neben der Abbildung
    RAW_COLUMN = False                 # neue Oberfläche (tabs/auto_panel.py): die verborgene Spalte bleibt, wie sie ist
    DRAG_HINT = "drag_hint_tab"        # Fußnote unter den Karten; Tabs ohne Kurven: "drag_hint_plain"

    def chain(self):
        """Rechenweg dieses Tabs: [(Schritt, benutzt)] aus dem aktuellen Zustand; Tabs mit Auswertung überschreiben."""
        return []

    KPI_WITHOUT_FIGURE = False         # Kacheln auch ohne Abbildung (IR + EA: Elementaranalyse ohne IR-Spektrum)

    def kpis(self):
        """Ergebnis auf einen Blick: höchstens zwei (Bezeichnung, Wert) aus den aktuellen Ergebnissen."""
        return []

    SI_LINES = ()                      # ((Titel, Attribut mit (Text, HTML)), …): fertige Zeilen oben auf der Seite „SI-Text“

    def copy_si_line(self, attr):
        from elucida.tabs.ir_ea import copy_rich
        line = getattr(self, attr, ("", ""))
        if line[0]:
            copy_rich(*line)
            self.main.statusBar().showMessage(T("nmrw_copied"), 4000)

    def _show_si_lines(self):
        for g, lb, attr in getattr(self, "si_line_cards", ()):
            line = getattr(self, attr, None) or ("", "")
            lb.setText(line[1] if line[0] else "")
            STYLE.set_shown(g, bool(line[0]))

    def _build_si_page(self):
        """Reiter „SI-Text“: Bildunterschrift mit ihren Feldern und der Methodentext der Fits, je mit „Kopieren“."""
        self.si_page = self.lbl_methods = None
        if not self.SI_PAGE:                              # X-Ray, DFT: eigener Reiter für Bildunterschrift/SI
            return
        cap = getattr(self, "grp_caption", None)
        if cap is None:                                   # Tab ohne eigene Felder: nur die fertige Unterschrift
            cap = QGroupBox(T("cap_box"))
            f = make_form(cap)
            self.lbl_cap = STYLE.SiText()
            f.addRow(self.lbl_cap)
        if isinstance(self.lbl_cap, STYLE.SiText):        # ohne Abbildung: grauer Platzhalter statt einer leeren Karte
            self.lbl_cap.empty = T("si_caption_empty")
            self.lbl_cap.setText(self.lbl_cap.text())
        cap.setTitle(T("si_caption_title"))
        self.lbl_cap.setStyleSheet("")
        self.lbl_cap.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_cap.setProperty("plaintext", True)          # tidy: nicht mittig setzen
        b = STYLE.copy_button()
        b.clicked.connect(self.copy_caption)
        page = QWidget()
        v = QVBoxLayout(page)
        self.si_line_cards = []                            # fertige Zeilen für die SI (IR, EA, HRMS) zuerst
        for key, attr in self.SI_LINES:
            g = QGroupBox(T(key))
            lb = STYLE.SiText()
            QVBoxLayout(g).addWidget(lb)
            cb = STYLE.copy_button()
            cb.clicked.connect(lambda _=False, a=attr: self.copy_si_line(a))
            STYLE.card_actions(g, cb)
            g.hide()
            v.addWidget(g)
            self.si_line_cards.append((g, lb, attr))
        v.addWidget(cap)
        if type(self).methods_text is not FigureTab.methods_text:
            g = QGroupBox(T("si_methods_title"))
            gv = QVBoxLayout(g)
            self.lbl_methods = STYLE.SiText(empty=T("si_methods_none"), methods=True)
            gv.addWidget(self.lbl_methods)
            mb = self.methods_button()                       # Knöpfe auf die Titelzeile: Aufbau-Text, ganz rechts Kopieren
            copy_, setup_ = mb.findChildren(QPushButton)
            copy_.setIcon(STYLE.icon("copy"))
            copy_.setText(T("si_copy"))
            self._methods_actions = (g, setup_, copy_)
            mb.deleteLater()
            v.addWidget(g)
        v.addStretch(1)
        align_forms(page.findChildren(QFormLayout))
        STYLE.tidy(page)
        v.setContentsMargins(*PAGE_INSET)
        # Eingabefelder der Unterschrift (ed_cap ist bei den meisten Tabs ein dict Schlüssel -> Feld; „Weitere“ hat ein
        # einzelnes Feld in der linken Spalte, das nicht hierher gehört)
        fields = [e for e in self.ed_cap.values() if cap.isAncestorOf(e)] if isinstance(getattr(self, "ed_cap", None), dict) else []
        fl = cap.layout()                                 # fertige Unterschrift: linksbündig über die ganze Karte, in
        r, _role = fl.getWidgetPosition(self.lbl_cap)     # einem eigenen Rahmen (tidy setzt Hinweise sonst wieder mittig
        if r >= 0:                                        # unter die Wertespalte)
            lab, _w = STYLE.take_row(fl, r)
            if lab is not None:
                lab.hide()
                lab.deleteLater()
            holder = QWidget()
            hl = QVBoxLayout(holder)
            hl.setContentsMargins(0, 4, 0, 4)
            if fields:                                     # Karte mit Eingabefeldern: „Kopieren“ direkt über dem Text
                hl.addWidget(STYLE.text_head(T("si_caption_text"), b))
            hl.addWidget(self.lbl_cap)
            fl.insertRow(r, holder)
        if not fields:
            STYLE.card_actions(cap, b)                    # Karte ist nur der Text: „Kopieren“ auf der Titelzeile
        if fields:                                        # Felder bis zum Kartenrand wie Text und Knopf
            cap.setProperty("widefields", True)
            STYLE._wide_fields(cap)
        if getattr(self, "_methods_actions", None):
            STYLE.card_actions(*self._methods_actions)
        self.lbl_cap.setProperty("fieldw", None)
        self.lbl_cap.setProperty("centered", False)
        self.lbl_cap.setMinimumWidth(0)
        self.lbl_cap.setMaximumWidth(16777215)
        self.lbl_cap.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        sa = QScrollArea()
        sa.setWidget(page)
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        self.si_page = sa
        self.right_tabs.addTab(sa, T("tab_si_text"))

    def copy_caption(self):
        name = (getattr(self.main, "compound", None) or {}).get("name") or "X"
        try:
            text = html.unescape(re.sub(r"<[^>]+>", "", self.si_caption(name))) if self.F is not None else ""
        except Exception:
            text = ""
        if text:
            QApplication.clipboard().setText(text)
        self.main.statusBar().showMessage(T("si_caption_copied") if text else T("si_caption_none"), 6000)

    def result_empty(self):
        """[(Seite, leer)] der Ergebnisseiten: leere erscheinen nicht als Reiter (`ResultTabs.set_empty`)."""
        return []

    def sync_result_tabs(self):
        rt = getattr(self, "right_tabs", None)
        if not isinstance(rt, ResultTabs):
            return
        try:
            for page, empty in self.result_empty():
                j = rt.indexOf(page)
                if j < 0 and page.parentWidget() is not None:          # Karte steckt in result_page (Bildlauf)
                    j = next((k for k in range(rt.count()) if rt.widget(k).isAncestorOf(page)), -1)
                if j >= 0:
                    rt.set_empty(rt.widget(j), empty)
        except Exception:                                 # Zugabe: nie das Zeichnen stören
            self.main.log_signal.emit(traceback.format_exc())

    def refresh_summary(self):
        """Rechenweg, Kacheln und SI-Text nach dem Zeichnen auf den aktuellen Stand bringen."""
        self.sync_result_tabs()
        self._show_si_lines()
        if getattr(self, "kpi_box", None) is None:
            return
        try:
            if self.chain_row is not None:
                self.chain_row.set_items(self.chain())
            ks = list(self.kpis())[:2] if getattr(self, "F", None) is not None or self.KPI_WITHOUT_FIGURE else []
        except Exception:                                 # Kennwerte sind Zugabe: nie das Zeichnen stören
            ks = []
        self.kpi_box.show_items(ks)
        if self.lbl_methods is not None and self.right_tabs.currentWidget() is self.si_page:
            try:                                           # ohne Abbildung kein Text (CV schrieb sonst den Absatz zu
                txt = self.methods_text(marked=True) if getattr(self, "F", None) is not None else ""   # Messungen, die es nicht gibt)
            except Exception:
                txt = ""
            self.lbl_methods.setText(txt)

    def _link_cards(self, left):
        """Karten aus CARD_PAGES: Hinweis „Ergebnis im Reiter …“ in der Karte, Eingaben markieren den Reiter."""
        from PySide6.QtWidgets import QAbstractButton
        rt, titles = self.right_tabs, {T(k): k for k in CARD_PAGES}
        self.card_links = {}
        for g in dict.fromkeys(left.findChildren(QGroupBox)):
            key = titles.get(_card_title(g))
            if key is None or g in self.card_links:
                continue
            names = [T(k) for k in CARD_PAGES[key]]
            pages = [rt.widget(i) for i in range(rt.count()) if rt.tabText(i) in names]
            if not pages:
                continue
            self.card_links[g] = pages
            hint = STYLE.HintLabel()
            hint.setWordWrap(True)
            q = ("„", "“") if get_lang() == "de" else ("“", "”")
            hint.setText(T("card_acts_on", t=" · ".join(q[0] + rt.tabText(rt.indexOf(p_)) + q[1] for p_ in pages)))
            hint.setStyleSheet(HINT_CSS)
            fold = next((f_ for f_ in self.folds if f_.group is g), None)
            lay = fold.body.layout() if fold is not None else g.layout()   # Klappkarte: im eingeklappten Inhalt
            if isinstance(lay, QFormLayout):
                lay.addRow(hint)
            elif lay is not None:
                lay.addWidget(hint)

            def touched(*_, pages=pages):
                if self._loading or getattr(self.main, "_restoring", False) or not self.isVisible():
                    return                                # programmatisch (Öffnen, Rückgängig, verborgener Tab)
                for p_ in pages:
                    rt.mark(p_)
            for x in g.findChildren(QAbstractButton):
                x.clicked.connect(touched)
            for x in g.findChildren(QComboBox):
                x.activated.connect(touched)
            for x in g.findChildren(QDoubleSpinBox) + g.findChildren(QSpinBox):
                x.valueChanged.connect(touched)
            for x in g.findChildren(QLineEdit):
                if not isinstance(x.parentWidget(), (QComboBox, QDoubleSpinBox, QSpinBox)):
                    x.editingFinished.connect(touched)
            for x in g.findChildren(QAbstractItemView):
                x.clicked.connect(touched)

    def move_right(self, group, title):
        """Karte als Reiter neben „Abbildung“ (kostet nur die Reiterzeile, die Abbildung bleibt gleich groß –
        unter der Abbildung würde sie in der Höhe begrenzt und schrumpfen)."""
        # eigene Seite mit Spalte und Bild (Energiediagramm): ohne Ergebniskarte darum
        self.right_tabs.addTab(group if group.property("rawpage") else result_page(group), title)

    # -- Hinweise im Tab ----------------------------------------------------------
    def add_note(self, msg):
        """Hinweis beim Zeichnen: im Tab unter der Vorschau anzeigen und ins Protokoll schreiben."""
        msg = msg.strip()
        if msg not in self.__dict__.setdefault("_notes", []):   # auch schon beim Aufbau (unlesbare Datei im Zustand)
            self._notes.append(msg)
        self.main.log_signal.emit("  " + msg)

    def note_unreadable(self, path, ex):
        """Datei nicht lesbar, ihr Teil fehlt: Hinweis unter der Vorschau und Meldung im Export (`skip_part`)."""
        self.add_note(T("skip_item", f=Path(path).name, e=str(ex).removeprefix(Path(path).name + ": ")))
        self.main.skip_part(ex, path)

    def notes_begin(self):
        self._notes = []

    def notes_show(self, error=None):
        """Gesammelte Hinweise (orange) bzw. einen Fehler (rot) unter der Vorschau zeigen; „(geändert)“ an
        eingeklappten Karten aktualisieren."""
        for f in getattr(self, "folds", ()):
            f.refresh()
        if getattr(self, "steps", None) is not None:
            self.steps.refresh()
            self.sync_caption_bar()
            self.refresh_summary()
        if error is not None:
            self.lbl_note.setText(T("note_error", e=error))
            self.lbl_note.setStyleSheet(STYLE.WARN_CSS)
        else:
            self.lbl_note.setText("\n".join("⚠ " + n for n in self._notes))
            self.lbl_note.setStyleSheet(STYLE.NOTE_CSS)
        self.lbl_note.setVisible(error is not None or bool(self._notes))

    @_unstyled
    def render(self):
        self.notes_begin()
        try:
            if self.dragger:
                self.dragger.disconnect()
                self.dragger = None
            if self.hover:
                self.hover.disconnect()
                self.hover = None
            spec_cfg = self.base_cfg()
            before = self.follow_size()                    # neue Größe: verschobene Elemente bleiben an ihrem Platz
            self.host.set_figure_size(*spec_cfg["figsize_in"])
            self.F = self.build(self.fig)
            if before is not None:
                self.F = self._follow.settle(self.st["layout"], self.size_key(), self.F, before, self._again, self.put_layout)
            self.show_caption()
            self.preview_stack.setCurrentIndex(0 if self.F is None else 1)
            if self.F is None:
                self.fig.clear()
                self.fig.text(0.5, 0.5, T("tab_empty"), ha="center", va="center", color="gray")
            else:
                card = self.label_card
                self.dragger = TabDragger(self.F, self.layout_changed, card.popup if card is not None else None,
                                          card.popup_empty if card is not None and self.own_labels_allowed() else None)
                for n in label_number_notes(getattr(self.F, "label_rows", ())) if self.label_card is not None else ():
                    self.add_note(n)                       # eigener Text mit Zahl: weicht von Tabelle/SI ab
                self.hover = CURVES.CurveHover(self.F, CURVES.curves_of(self.F, self.hover_note), self.main.show_hover, self.hover_text)
                self.sync_sizes(self.F.current_layout(), drawn=True)
            self.canvas.draw_idle()
            self.notes_show()
            getattr(self.main, "notice_fixed", lambda: None)()
        except Exception as e:
            self.main.log_signal.emit(traceback.format_exc())
            self.main.statusBar().showMessage(f"{T('err_title')}: {e}", 8000)
            self.notes_show(error=e)
        if self.label_card is not None:
            self.label_card.fill(card_rows(self.F))
        self.main.push_undo()                          # auch wenn das Bild scheitert: Änderung speichern/rückgängig

    LAYOUT_ALSO = ()                     # weitere Zustandsschlüssel {Größe: …}, die zum Layout gehören

    def follow_size(self):
        """Lage verschobener Elemente für eine neue Größe übernehmen (`layout_follow`). -> frühere Überlappungen oder None"""
        if self.stale:
            return None
        f = self.__dict__.setdefault("_follow", LayoutFollow())
        return f.start(self.st["layout"], self.size_key(), self.F, [self.st[k] for k in self.LAYOUT_ALSO if self.st.get(k)])

    def put_layout(self, key, pos):
        self.layout()[key] = pos

    def _again(self):
        self.notes_begin()
        return self.build(self.fig)

    def label_view(self):
        """Ansicht, zu der eigene Labels gehören: '' = der Tab hat nur eine, None = Ansicht ohne eigene Labels (SEC-Heatmap).
        Tabs mit mehreren Ansichten (CV, SEC, H-Cell, EPR, IR/Raman) geben ihre Ansicht zurück."""
        return ""

    def own_labels_allowed(self):
        """Rechtsklick auf eine freie Stelle bietet „Label hier einfügen“ (nicht, wo die rechte Taste schon belegt ist)."""
        return self.label_view() is not None

    def extra_here(self):
        """Eigene Labels der gezeigten Ansicht (Eintrag "view"; ohne = '')."""
        v = self.label_view()
        return [] if v is None else [e for e in self.st.get("extra_labels") or [] if e.get("view", "") == v]

    def set_extra_labels(self, extra):
        """Eigene Labels der gezeigten Ansicht setzen (Liste, leer = keine; die anderer Ansichten bleiben), neu zeichnen
        (ein Rückgängig-Schritt)."""
        v = self.label_view() or ""
        extra = [e for e in self.st.get("extra_labels") or [] if e.get("view", "") != v] + \
            [dict(e, view=v) if v else e for e in extra]
        if extra:
            self.st["extra_labels"] = extra
        else:
            self.st.pop("extra_labels", None)
        self.render()

    def card_view(self):
        """Ansicht der Einträge in der Karte „Beschriftungen im Bild“ (auch ohne eigene Labels, SEC-Heatmap = '-')."""
        v = self.label_view()
        return "-" if v is None else v

    def label_over_all(self):
        """Labels (`label_over`) und feste Texte (`text_over`, Schlüssel txt:…) zusammen für die Karte."""
        return dict(self.st.get("label_over") or {}, **(self.st.get("text_over") or {}))

    def set_label_over(self, over):
        """Karte „Beschriftungen im Bild“: eigene Texte/ausgeblendete Labels setzen, neu zeichnen (ein Rückgängig-Schritt).
        Feste Texte (txt:…) kommen nach `text_over`; beide nur mit eigenem Wert im Zustand."""
        split_over(self.st, over)
        self.render()

    def hover_text(self, lam, val, name):
        if val is None:
            return T("hover_lam", lam=lam)
        return T("hover_y", lam=lam, y=val, name=name)

    def hover_note(self, c, i):
        """Wie der Wert an Punkt i der Kurve c aus der Messung entstand (normiert, Basislinie …), "" = unverändert gezeigt."""
        return c.get("how", "") if c.get("raw") is None or not c.get("how") else T("cp_raw", q=c.get("raw_q", "I"), v=f"{float(c['raw'][i]):.4g}{c.get('raw_u', '')}", how=c["how"])

    def layout_changed(self, layout):
        if not layout:                                 # nichts bewegt
            return
        ex = move_extra_labels(self.st.get("extra_labels"), layout)
        if ex is not None:                             # eigene Labels: Lage im Eintrag, nicht im Layout je Größe
            self.st["extra_labels"] = ex
        drawn = getattr(self, "_struct_drawn", {})
        for k in [k for k in layout if k in drawn]:    # Strukturen im gemeinsamen Maßstab: nur die Position merken;
            v = layout[k]                              # das Mausrad auf einer skaliert alle (struct_w)
            if len(v) == 4 and abs(v[2] / drawn[k] - 1) > 0.005:
                sp = getattr(self, "sp_struct_w", None)
                lo, hi = (sp.minimum(), sp.maximum()) if sp is not None else (3.0, 90.0)
                self.st["struct_w"] = round(min(hi, max(lo, self._struct_w0 * v[2] / drawn[k])), 1)
                if sp is not None:
                    sp.blockSignals(True)
                    sp.setValue(self.st["struct_w"])
                    sp.blockSignals(False)
                self.timer.start()
            layout[k] = list(v[:2])
        layout = self.st["layout"][self.size_key()] = dict(self.st["layout"].get(self.size_key()) or {}, **layout)
        self.sync_sizes(layout)
        self.main.push_undo()

    def only_figure(self, new):
        """Unterscheidet sich `new` vom Zustand nur in Lage und eigenen Texten der gezeigten Abbildung?"""
        old, key, views = self.st, self.size_key(), (self.card_view(), self.label_view())
        keys = {k for k in set(old) | set(new) if old.get(k) != new.get(k)}
        if not keys or keys - {"layout", "extra_labels", "label_over", "text_over", *self.LAYOUT_ALSO}:
            return False
        for k in ("layout", *self.LAYOUT_ALSO):            # Lagen anderer Größen: die Felder der Größe können mitgehen
            a, b = old.get(k) or {}, new.get(k) or {}
            if any(a.get(x) != b.get(x) for x in set(a) | set(b) if x != key):
                return False
        a, b = old.get("text_over") or {}, new.get("text_over") or {}      # Texte einer Ergebnisseite zeichnet deren Seite
        return all((v.get("view", "") if isinstance(v, dict) else "") in views
                   for k in set(a) | set(b) if a.get(k) != b.get(k) for v in (a.get(k), b.get(k)) if v is not None)

    def take_back(self, new):
        """Rückgängig ohne Neuaufbau, wenn `only_figure`: Zustand an Ort und Stelle ersetzen, weil Bedienelemente auf Einträge darin
        verweisen; was an der bisherigen Lage hängt, beginnt wie in einem neuen Tab. -> False: nichts getan, der Tab ist neu zu bauen"""
        if not self.only_figure(new):
            return False
        self.timer.stop()
        for k in ("layout", "extra_labels", "label_over", "text_over", *self.LAYOUT_ALSO):
            if k in new:
                self.st[k] = new[k]
            else:
                self.st.pop(k, None)
        self.__dict__.pop("_follow", None)
        mover = self.__dict__.get("mover")
        if mover is not None:
            mover.forget()
        self.render()
        return True

    def reset_layout(self):
        self.st["layout"][self.size_key()] = {}
        self.__dict__.setdefault("_follow", LayoutFollow()).cleared.add(self.size_key())
        self.render()

    # was „Darstellung zurücksetzen“ behält und Vorlagen nie tragen: Daten, Angaben zur Messung und alles
    # Wissenschaftliche (Schlüssel, deren Wert eine gedruckte Zahl, Tabelle, Kachel, den Methodentext, die SI oder die
    # eingehenden Daten ändert: Auswahl, Bereich, Basislinie, Fit, Schwellen der Auswertung). Darstellung = nur Bild
    # samt der Unterschrift, die es beschreibt. Exportgröße/-formate und Bildunterschriften (cap_*) bleiben immer.
    RESET_KEEP: tuple = ()
    # Darstellung außerhalb von DEFAULT_STATE ({Schlüssel: Standard}): Vorlagen tragen sie, Zurücksetzen setzt sie
    DISPLAY_EXTRA: dict = {}
    # Darstellungsteile von Daten-Dicts ({Schlüssel: (Teilschlüssel, …)}): nur diese Teile reisen in Vorlagen
    DISPLAY_PARTS: dict = {}

    def reset_defaults(self):
        """Darstellung des Tabs auf DEFAULT_STATE (alles außer RESET_KEEP), Layout neu. Rückgängig (Strg+Z) holt alles
        zurück."""
        keep = set(self.RESET_KEEP) | {"size", "w_cm", "h_cm", "fmt"}
        for k, v in self.DEFAULT_STATE.items():
            if k not in keep and not k.startswith("cap_"):
                self.st[k] = copy.deepcopy(v)
        for k in style_keys(self):                       # Linien und Farben (Stilkarte): Standard = kein Schlüssel
            self.st.pop(k, None)
        self.st.update(copy.deepcopy(self.DISPLAY_EXTRA))
        self.ranges_reset()
        key = self.main.tab_key_of(self)              # nur diesen Tab aus dem Zustand neu aufbauen
        self.main.replace_tab(key) if key else self.main.rebuild_tabs()
        self.main.push_undo()
        self.main.statusBar().showMessage(T("xr_reset_display_done"), 6000)

    def export_dialog(self):
        """Direkt ins Projekt: <Verbindung>_<Tab>.* nach figures/, tables/ und SI/ (wird überschrieben)."""
        if not self.main.ensure_project():
            return
        pdir = Path(self.main.project_dir)
        base = PRJ.staging(pdir, self.STATE_KEY) / PRJ.export_stem(self.main.export_name(), self.STATE_KEY)
        with self.main.collecting_skips():                 # unlesbare Teile auslassen und in der Meldung nennen
            try:
                out = fit_files(self.export_to(base))
                out = list(out) + table_files(self, base, out)
                if self.fmt().get("pptx"):
                    out = export_pptx_extra(self, base, out)
                out = self.main.place_exports(out)
            except PermissionError as e:
                return self.main.error(T("report_locked", p=getattr(e, "filename", "") or ""))
            except Exception as e:
                return self.main.error("\n\n".join(x for x in (str(e), self.main.skips_text()) if x))
            if getattr(self.main, "EXPORT_TAB", False):   # Hauptfenster: Formate und Sprung zur Karte in der Meldung
                links = [(T("export_change_formats"), self.show_formats)] if getattr(self, "grp_common", None) else []
                used = self.main.retire_exports(self.STATE_KEY, out)     # erst nach dem gelungenen Ablegen
                self.main.exported((p.parent for p in out), out, used, links)
            else:                                          # Vergleich/Pfad: deren Gastgeber kennt nur die Ordner
                self.main.exported([p.parent for p in out], out)
        return out

    def show_formats(self):
        """Klick aus der Exportmeldung: Karte mit den Formaten zeigen (Schritt, aufgeklappt, sichtbar)."""
        if getattr(self.main, "EXPORT_TAB", False):       # Hauptfenster: Formate stehen im Tab „Export“
            return self.main.show_eps_formats()
        g = self.grp_common
        key = self.main.tab_key_of(self)
        if key:
            self.main.show_tab(key)
        self.steps.reveal(g)
        f = next((f_ for f_ in self.folds if f_.group is g), None)
        if f is not None:
            f.set_open(True)
        area = self._left_parts[2]
        QTimer.singleShot(0, g, lambda: area.ensureWidgetVisible(g))

    def export_to(self, base: Path):
        base = Path(base).resolve()
        fig = MplFigure(figsize=(8, 6), dpi=PREVIEW_DPI)
        FigureCanvasAgg(fig)
        F = self.build(fig)
        if F is None:
            raise RuntimeError(T("tab_empty"))
        F.cfg["output"] = str(PRJ.with_ext(base, "." + F.cfg["_main_fmt"]))
        F.cfg["_base_dir"] = base.parent
        F.export()
        data = base.with_name(base.name + "_data.csv")
        write_curves_csv(data, F.curves, F.cfg.get("xlabel", "x"), F.cfg.get("ylabel", "y"))
        out = [PRJ.with_ext(base, "." + e) for e in [F.cfg["_main_fmt"]] + F.cfg["extra_formats"]] + [data]
        try:
            txt = self.methods_text()
        except Exception as ex:                          # Abbildung und Daten bleiben; der Text fehlt mit Meldung
            self.main.skip_part(ex, part=self.STATE_KEY)
            txt = ""
        if txt:
            out.append(base.with_name(base.name + "_methods.txt"))
            out[-1].write_text(txt + "\n", encoding="utf-8")
        return out

    def copy_figure(self, tmp):
        """Bearbeiten › Abbildung kopieren (SVG), Entscheidung 128: Abbildung der sichtbaren Seite rechts, gebaut wie im
        Export -> (SVG, PNG-Ersatz); ohne Abbildung der Grund (Text)."""
        cur = self.right_tabs.currentWidget()
        if cur is self.preview_stack:
            got = self.copy_built(tmp, self.copy_build)
        else:
            make = next((m for g, m in self.copy_pages() if cur is g or cur.isAncestorOf(g)), None)
            if make is None:
                return T("copy_fig_page")
            got = make(tmp)
        return got or T("copy_fig_none")

    def copy_build(self, fig):
        """Hauptabbildung zum Kopieren; Tabs mit Markierungen nur in der Vorschau bauen wie im Export."""
        return self.build(fig)

    def copy_pages(self):
        """[(Seite rechts, Kopierer(tmp) -> (SVG, PNG) | None)] der Seiten mit eigener Abbildung."""
        return []

    def copy_built(self, tmp, build):
        """`build(fig)` -> F wie im Export, gespeichert über `si_image` (dasselbe SVG wie Export und SI)."""
        fig = MplFigure(figsize=(8, 6), dpi=PREVIEW_DPI)
        FigureCanvasAgg(fig)
        F = build(fig)
        if F is None:
            return None
        img = si_image(F, Path(tmp) / f"{self.STATE_KEY}.svg")
        return img[4], img[1]

    # -- SI-Export (Word) ------------------------------------------------------------------
    SI_CAPTION = ""                      # englische Bildunterschrift, {name} = Name der Verbindung (fett)

    def si_figure(self, out_dir, name):
        """Abbildung des Tabs für den SI-Export -> [("image", …), ("figcap", …)], leer ohne Daten."""
        fig = MplFigure(figsize=(8, 6), dpi=PREVIEW_DPI)
        FigureCanvasAgg(fig)
        F = self.build(fig)
        if F is None:
            return []
        svg = Path(out_dir) / f"{core.safe_name(name)}_{self.STATE_KEY}.svg"
        return [si_image(F, svg), ("figcap", self.si_caption(name))]

    def si_caption(self, name):
        """Bildunterschrift (HTML) für den SI-Export; Tabs mit mehr Wissen (CV, SEC, EPR) überschreiben das."""
        return self.SI_CAPTION.format(name="<b>" + html.escape(name) + "</b>")

    CAP_FIELDS: tuple = ()               # Felder der Bildunterschrift -> st["cap_<Feld>"] (Konzentration, Lösungsmittel …)
    CAP_REMEMBER: tuple = ()             # Felder, die für neue Projekte gemerkt werden (Leitsalz)
    CAP_RICH: tuple = ()                 # Felder mit B, I, X₂, X² (gespeichert als Mathtext, siehe cap_mathtext)

    def caption_box(self):
        """Gruppe „Bildunterschrift (SI-Export)“: Freitextfelder + Vorschau der fertigen Unterschrift."""
        from elucida.app.i18n import TEXTS
        st = self.st
        g = QGroupBox(T("cap_box"))
        self.grp_caption = g
        g.setToolTip(T(f"{self.STATE_KEY}_cap_tip"))
        f = make_form(g)
        self.ed_cap = {}
        for key in self.CAP_FIELDS:
            if key in self.CAP_REMEMBER and not st.get("cap_" + key):
                st["cap_" + key] = str(self.main.settings.value(f"cap_{key}", "") or "")
            if key in self.CAP_RICH:
                ed, field = _cap_edit(self.cap_edited, st.get("cap_" + key, ""))
            else:
                ed = field = STYLE.ChemEdit(st.get("cap_" + key, ""))    # CH₂Cl₂ schon im Feld tiefgestellt
                ed.editingFinished.connect(self.cap_edited)
            ph = f"{self.STATE_KEY}_cap_{key}_ph"
            ed.setPlaceholderText(T(ph if ph in TEXTS else f"cap_{key}_ph"))
            self.ed_cap[key] = ed
            lab = f"{self.STATE_KEY}_cap_{key}"
            f.addRow(T(lab if lab in TEXTS else f"cap_{key}"), field)
        self.lbl_cap = STYLE.SiText()
        self.lbl_cap.setStyleSheet(HINT_CSS)
        f.addRow(self.lbl_cap)
        return g

    def cap_edited(self):
        for key, ed in self.ed_cap.items():
            self.st["cap_" + key] = ed.text().strip()
            if key in self.CAP_REMEMBER and self.st["cap_" + key]:
                self.main.settings.setValue(f"cap_{key}", self.st["cap_" + key])
        self.show_caption()
        self.main.push_undo()

    def has_caption(self):
        """Gibt es eine Abbildung, zu der eine Unterschrift gehört?"""
        return True

    def show_caption(self):
        if getattr(self, "lbl_cap", None) is not None:
            name = (getattr(self.main, "compound", None) or {}).get("name") or "X"
            try:
                self.lbl_cap.setText("<b>Figure Sn</b>: " + self.si_caption(name) if self.has_caption() else "")
            except Exception:
                self.lbl_cap.setText("")

    def si_setup_text(self):
        """Allgemeiner Aufbau-Absatz der Methode (Geräte, Elektroden …), vom Nutzer hinterlegt; steht nur in den
        lokalen Einstellungen, nicht im Projekt und nicht im Code."""
        return str(self.main.settings.value(f"si_setup/{self.STATE_KEY}", "") or "").strip()

    def edit_setup_text(self):
        dlg = QDialog(self)
        dlg.setWindowTitle(T("si_setup_title"))
        dlg.resize(640, 420)
        v = QVBoxLayout(dlg)
        lb = QLabel(T("si_setup_hint"))
        lb.setWordWrap(True)
        lb.setStyleSheet(HINT_CSS)
        v.addWidget(lb)
        ed = QPlainTextEdit(self.si_setup_text())
        v.addWidget(ed, 1)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() == QDialog.Accepted:
            self.main.settings.setValue(f"si_setup/{self.STATE_KEY}", " ".join(ed.toPlainText().split()))

    # -- SI-Text zu den Fits (englisch) -------------------------------------------------
    def methods_text(self) -> str:
        """Methodenabsatz für die SI zu allem, was dieser Tab fittet, dazu die Ergebnisse; leer = kein Fit."""
        return ""

    def methods_button(self):
        """Knopf „SI-Text kopieren“ (Zwischenablage); derselbe Text wird beim Export als _methods.txt geschrieben."""
        w = QWidget()
        row = QHBoxLayout(w)
        row.setContentsMargins(0, 0, 0, 0)
        b = QPushButton(T("si_copy_methods"))
        b.setToolTip(T("si_copy_methods_tip"))
        b.clicked.connect(self.copy_methods)
        b2 = QPushButton(T("si_setup_btn"))
        b2.setToolTip(T("si_setup_tip"))
        b2.clicked.connect(self.edit_setup_text)
        row.addWidget(b)
        row.addWidget(b2)
        row.addStretch(1)
        return w

    def copy_methods(self):
        txt = self.methods_text()
        if txt:
            QApplication.clipboard().setText(txt)
        self.main.statusBar().showMessage(T("si_methods_copied") if txt else T("si_methods_none"), 6000)

    def _is_data_key(self, k):
        """Daten, Auswertung, Angaben zur Messung, Bildunterschrift: nicht in Vorlagen (X-Ray/DFT: entries, current).
        Was nicht in DEFAULT_STATE steht (Overlay `nto`, EPR `calc`, DFT `nbo`, `homa_*` …), hängt an Dateien: Daten."""
        return (k in self.RESET_KEEP or k in ("entries", "current") or k.startswith("cap_")
                or k not in self.DEFAULT_STATE and k not in self.DISPLAY_EXTRA)

    def save_setup(self):
        p, _ = QFileDialog.getSaveFileName(self, T("tab_save"), self.STATE_KEY + ".yaml", "YAML (*.yaml)")
        if p:
            data = {k: v for k, v in self.st.items() if not self._is_data_key(k)}
            data.update({k: {s: v for s, v in self.st[k].items() if s in subs}
                         for k, subs in self.DISPLAY_PARTS.items() if isinstance(self.st.get(k), dict)})
            Path(p).write_text(YAMLIO.dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    def load_setup(self):
        p, _ = QFileDialog.getOpenFileName(self, T("tab_load"), "", "YAML (*.yaml)")
        if p:
            data = yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {}
            if not isinstance(data, dict):
                return self.main.error(f"YAML: {p}")
            keep = {k: v for k, v in self.st.items() if self._is_data_key(k)}
            self.st.clear()
            self.st.update(copy.deepcopy(self.DEFAULT_STATE))
            self.st.update({k: v for k, v in data.items() if not self._is_data_key(k)})
            self.st.update(keep)
            for k, subs in self.DISPLAY_PARTS.items():           # Dateien darin bleiben die der offenen Verbindung
                if isinstance(data.get(k), dict):
                    self.st.setdefault(k, {}).update({s: copy.deepcopy(v) for s, v in data[k].items() if s in subs})
            key = self.main.tab_key_of(self)
            self.main.replace_tab(key) if key else self.main.rebuild_tabs()


COMMON_DEFAULTS = {"x_auto": True, "x_min": 200.0, "x_max": 800.0, "size": "half_a4", "w_cm": 16.0,
                   "h_cm": 11.0, "fmt": {"pdf": True, "svg": True, "png": True}, "layout": {}}


# ----------------------------------------------------------------------------
FigureTab.build = _with_lines(FigureTab.build)


class OverlayTab(FigureTab):
    STATE_KEY = "overlay"
    LABEL_CARD = True                    # Karte „Beschriftungen im Bild“ (eigene Labels; Entscheidung 169: alle Tabs)
    GUIDE, GUIDE_ACTION, GUIDE_EXTRA = "overlay", ("guide_add", "add_exp"), "tabs_button"
    TEXT_OPTS = ("fonts", "greek", "axis_sizes", "labels", "label_size", "axes_frame", "struct_frame")
    RESET_KEEP = ("entries", "structure", "mode", "baseline",          # y-Größe und Basislinie: Rechenweg
                  "tdt_f_on", "tdt_f", "tdt_w", "tdt_range", "tdt_si",  # Auswahl der TD-DFT-Tabelle (SI)
                  "x_auto", "x_min", "x_max")           # mit „nur im Bereich“ (tdt_range) Zeilen der Tabelle

    def copy_pages(self):
        def nto(tmp):                                    # Bild des gewählten Zustands wie im Export
            got = self.nto.export_figure(Path(tmp) / "nto")
            return (got[1], got[0]) if got else None
        return [(self.nto.page, nto)]

    def si_caption(self, name):
        """Nach dem Inhalt (Robin 2026-11-14: „das passende klingt besser“): gemessen + gerechnet, nur gemessen, nur
        gerechnet. Aus den sichtbaren Einträgen, nie gespeichert: gilt auch für bestehende Projekte."""
        vis = [e for e in self.st["entries"] if e.get("visible", True)]
        meas = any(e["kind"] in ("exp", "sec", "secser") for e in vis)
        calcs = [e for e in vis if e["kind"] == "calc"]
        calc = (f"calculated ({' and '.join(self.calc_methods(calcs))})" if calcs else
                "calculated vibronic" if any(e["kind"] == "esd" for e in vis) else "")
        n = "<b>" + html.escape(name) + "</b>"
        if meas and calc:
            return f"Experimental and {calc} UV-Vis spectra of {n}." + TD_TEXTS.caption(self) + self.scaled_text() + energy_draw.caption(self.axes_own())
        if calc:
            return f"{calc[0].upper() + calc[1:]} UV-Vis spectra of {n}." + TD_TEXTS.caption(self) + self.scaled_text() + energy_draw.caption(self.axes_own())
        return f"UV-Vis spectra of {n}." + self.scaled_text() + energy_draw.caption(self.axes_own())

    @TBL.marks
    def methods_text(self):
        """Herkunft und Verbreiterung der gerechneten Spektren (Niveau, FWHM, Verschiebung, Gewichte)."""
        return TD_TEXTS.methods(self)

    def scaled_text(self) -> str:
        """Satz der Unterschrift: welche gezeichnete Kurve mit Faktor/Versatz steht, wenn die Achse ε bzw. Absorbanz zeigt
        (`_scaled` aus dem letzten Zeichnen; Einheit des Versatzes wie die Achse). Normiert: willkürliche Einheit, kein Satz."""
        from elucida.si.lines import chem_html
        rows = getattr(self, "_scaled", None) or []
        unit = " × 10³ M⁻¹ cm⁻¹" if self.st["mode"] == "eps" else ""
        parts = [f"{chem_html(lab)} (" + ", ".join(
            ([f"multiplied by {sc:g}"] if sc != 1 else [])
            + ([f"offset by {off:+g}{unit}".replace("-", "−")] if off else [])) + ")" for lab, sc, off in rows]
        return " Scaled or shifted for clarity: " + "; ".join(parts) + "." if parts else ""

    SCALED = ("", " (scaled)", " (offset)", " (scaled and offset)")   # ohne Komma: CSV-Kopf ohne Anführungszeichen

    def scaled_label(self, label):
        """Achsentitel mit „(scaled)“/„(offset)“ vor der Einheit, wenn eine gezeichnete Kurve nicht ihren eigenen Wert zeigt.
        Ein eigener Achsentitel des Nutzers bleibt dabei stehen (sein Schlüssel zieht mit), mit Hinweis."""
        sc, off = any(r[1] != 1 for r in self._scaled), any(r[2] for r in self._scaled)
        forms = [label.replace(" [", s + " [", 1) for s in self.SCALED]
        new = forms[sc + 2 * off]
        over = self.st.get("text_over") or {}
        keys = [f"{FT.PREFIX}y|{FT._text_id(FT._plain(f))}" for f in forms]
        k_new, k_old = keys[forms.index(new)], next((k for k in keys if k in over), None)
        if k_old and k_new not in over:
            over[k_new] = over.pop(k_old)
        if self._scaled and k_new in over:
            self.add_note(T("ov_scaled_own_title"))
        return new
    DEFAULT_STATE = dict(COMMON_DEFAULTS, entries=[], mode="norm", nlo=300.0, nhi=500.0, ymax=0.0,
                         baseline=True, sticks=True, stick_mode="band", structure=None, struct_w=20.0,
                         stack=False, stack_gap=1.0, y_axis="auto", curve_labels=False, zero_lines=False,
                         triplets=False, tdt_f_on=True, tdt_f=0.01, tdt_w=10.0, tdt_range=False, tdt_si=True)

    def arrange(self):
        super().arrange()
        self.fold(self.group_titled("ov_stack_grp"), "stack", ("stack", "stack_gap", "y_axis", "curve_labels", "zero_lines"))
        self.to_right(self.grp_tdt, T("tddft_tab_page"))
        self.to_right(self.nto.page, T("nto_page"))

    def result_empty(self):
        """Ohne TD-DFT-Kurve keine Seite „Anregungen“, ohne NTO-Datei keine Seite „NTO“."""
        calc = any(e.get("kind") == "calc" for e in self.st["entries"])
        return [(self.grp_tdt, not calc), (self.nto.page, not self.nto.st["items"])]

    def build_controls(self):
        st = self.st
        g = QGroupBox(T("ov_curves"))
        v = QVBoxLayout(g)
        btns = []
        for txt, fn in ((T("ov_add_exp"), self.add_exp), (T("ov_add_sec"), self.add_sec),
                        (T("ov_add_calc"), self.add_calc), (T("ov_add_esd"), self.add_esd),
                        (T("ov_combine"), self.combine_selected),
                        ("↑", lambda: self.move_selected(-1)), ("↓", lambda: self.move_selected(1)),
                        (T("remove"), self.remove_selected)):
            b = STYLE.list_button(txt)
            b.clicked.connect(fn)
            if fn == self.combine_selected:
                b.setToolTip(T("ov_combine_tip"))
                self.btn_combine = b
            elif fn == self.add_esd:
                b.setToolTip(T("ov_add_esd_tip"))
            btns.append(b)
        # Hinzufügen / Auswahl: zwei Reihen im selben Raster, beide bis zur Kante (Symmetrie)
        from PySide6.QtWidgets import QGridLayout
        grid = QGridLayout()
        grid.setSpacing(8)
        for c_ in range(8):
            grid.setColumnStretch(c_, 1)
        arrows = QHBoxLayout()
        arrows.setSpacing(8)
        arrows.addStretch(1)
        arrows.addWidget(btns[5])
        arrows.addWidget(btns[6])
        arrows.addStretch(1)
        # passen die vier Hinzufügen-Knöpfe nicht über die Knöpfe der zweiten Reihe (EN „Measurement …“, breitere Schrift
        # unter Windows), zwei Reihen zu je zwei statt einer breiteren Spalte (Spalte bleibt COLUMN_W)
        tabs_ = self.tabs_button(list_style=True)
        for b_ in btns + [tabs_]:
            b_.ensurePolished()
        wd_ = lambda b_: b_.sizeHint().width()                     # noqa: E731
        below_ = (wd_(btns[4]), 2 * 34 + arrows.spacing(), wd_(btns[7]), wd_(tabs_))   # Pfeile: 34 px (tidy)
        two_ = sum(max(wd_(a_), b_) for a_, b_ in zip(btns[:4], below_)) + 3 * grid.spacing() > STYLE.INNER_W
        for k_ in range(4):
            if two_:
                grid.addWidget(btns[k_], k_ // 2, 4 * (k_ % 2), 1, 4)
            else:
                grid.addWidget(btns[k_], 0, 2 * k_, 1, 2)
        r_ = 2 if two_ else 1
        grid.addWidget(btns[4], r_, 0, 1, 2)
        grid.addLayout(arrows, r_, 2, 1, 2)
        grid.addWidget(btns[7], r_, 4, 1, 2)
        grid.addWidget(tabs_, r_, 6, 1, 2)
        v.addLayout(grid)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["", T("ov_name"), T("ov_color"), T("ov_type")])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)    # Strg/Shift: mehrere fürs Kombinieren
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.table.setMinimumHeight(150)
        self.table.itemChanged.connect(self.table_edited)
        self.table.itemSelectionChanged.connect(self.show_details)
        self.table.itemSelectionChanged.connect(self.update_combine)
        QTimer.singleShot(0, self, self.update_combine)             # Anfangszustand (nichts markiert)
        v.addWidget(self.table)
        RowDrag(self.table, self.move_row)
        STYLE.hide_when_empty(self.table)
        # Verbindungen vergleicht das Projekt (Nutzerentscheid 1.2.0): hier nur Messung gegen Rechnung einer Verbindung
        f = make_form()      # kein Sprung zur Projektseite (Robin 2026-11-27): nur was der Tab selbst vergleicht
        self.lbl_cmp_old = STYLE.HintLabel("")          # alter Zustand mit Struktur je Spektrum: bleibt, nur Hinweis
        self.lbl_cmp_old.setWordWrap(True)
        self.lbl_cmp_old.setStyleSheet(HINT_CSS)
        f.addRow(self.lbl_cmp_old)
        v.addLayout(f)
        lay = self.lv
        lay.addWidget(g)

        # Details der gewählten Kurve
        self.det = QGroupBox(T("ov_details"))
        f = make_form(self.det)
        self.cb_own = QCheckBox(T("ov_own_norm"))
        self.cb_own.setProperty("auto_unchecked", True)    # tidy/AutoRange: ohne eigenes Fenster zeigen die Felder „auto“
        row = QHBoxLayout()
        self.sp_elo = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, value=300)
        self.sp_ehi = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, value=500)
        for w in (self.cb_own, self.sp_elo, QLabel("–"), self.sp_ehi):
            row.addWidget(w)
        f.addRow(T("ov_norm_window"), row)
        self.ed_conc = QLineEdit()
        self.cmb_unit = QComboBox()
        for key, label in UNITS:
            self.cmb_unit.addItem(label, key)
        row = QHBoxLayout()
        row.addWidget(self.ed_conc, 1)
        row.addWidget(self.cmb_unit)
        self.lbl_conc = QLabel(T("col_conc"))
        f.addRow(self.lbl_conc, row)
        self.ed_mw = QLineEdit()
        self.lbl_mw = QLabel(T("molar_mass"))
        f.addRow(self.lbl_mw, self.ed_mw)
        self.sp_d = QDoubleSpinBox(decimals=3, minimum=0.001, maximum=100, value=1.0, singleStep=0.1)
        self.lbl_d = QLabel(T("path_length"))
        f.addRow(self.lbl_d, self.sp_d)
        self.cmb_eps = QComboBox()                       # verknüpfte ε-Serie: welche Messung (Standard automatisch)
        self.cmb_eps.setToolTip(T("ov_eps_pick_tip"))
        self.lbl_eps = QLabel(T("ov_eps_pick"))
        f.addRow(self.lbl_eps, self.cmb_eps)
        self.cmb_eps.currentIndexChanged.connect(self.detail_changed)
        self.sp_fwhm = QDoubleSpinBox(decimals=2, minimum=0.02, maximum=3, singleStep=0.05, value=0.3, suffix=" eV")
        self.lbl_fwhm = QLabel(T("ov_fwhm"))
        f.addRow(self.lbl_fwhm, self.sp_fwhm)
        self.sp_shift = QDoubleSpinBox(decimals=2, minimum=-3, maximum=3, singleStep=0.05, value=0.0, suffix=" eV")
        self.lbl_shift = QLabel(T("ov_shift"))
        f.addRow(self.lbl_shift, self.sp_shift)
        self.cmb_esd_unit = QComboBox()                  # ESD: Einheit der Datei (steht nicht darin)
        for u in CALC.ESD_UNITS:
            self.cmb_esd_unit.addItem("cm⁻¹" if u == "cm-1" else u, u)
        self.cmb_esd_unit.setToolTip(T("ov_esd_unit_tip"))
        self.lbl_esd_unit = QLabel(T("ov_esd_unit"))
        f.addRow(self.lbl_esd_unit, self.cmb_esd_unit)
        self.cmb_esd_unit.currentIndexChanged.connect(self.detail_changed)
        self.cmb_soc = QComboBox()
        self.lbl_soc = QLabel(T("ov_soc"))
        f.addRow(self.lbl_soc, self.cmb_soc)
        self.ed_weights = QLineEdit()
        self.ed_weights.setToolTip(T("ov_weights_tip"))
        self.lbl_weights = QLabel(T("ov_weights"))
        f.addRow(self.lbl_weights, self.ed_weights)
        self.ed_weights.editingFinished.connect(self.detail_changed)
        # Farbe der Lösung aus dem gerechneten Spektrum (nur Anzeige, wie im ε-Tab): A = ε(λ)·c·d
        row = QHBoxLayout()
        self.sp_ccol_c = QDoubleSpinBox(decimals=4, minimum=0.0001, maximum=1e4, singleStep=0.1, value=1.0, suffix=" mM")
        self.sp_ccol_d = QDoubleSpinBox(decimals=2, minimum=0.01, maximum=100, singleStep=0.1, value=1.0, suffix=" cm")
        for w_ in (QLabel("c"), self.sp_ccol_c, QLabel("d"), self.sp_ccol_d):
            row.addWidget(w_)
        self.w_ccol = QWidget()
        self.w_ccol.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.lbl_ccol = QLabel(T("ov_calc_color"))
        self.lbl_ccol.setToolTip(T("ov_calc_color_tip"))
        f.addRow(self.lbl_ccol, self.w_ccol)
        self.sw_ccol = QLabel()
        self.sw_ccol.setFixedHeight(28)
        self.lbl_ccol_info = STYLE.HintLabel()
        self.lbl_ccol_info.setWordWrap(True)
        self.lbl_ccol_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        f.addRow("", self.sw_ccol)
        f.addRow("", self.lbl_ccol_info)
        self.calc_color_widgets = (self.lbl_ccol, self.w_ccol, self.sw_ccol, self.lbl_ccol_info)
        row = QHBoxLayout()
        self.sp_scale = QDoubleSpinBox(decimals=3, minimum=0.001, maximum=1000, singleStep=0.05, value=1.0)
        self.sp_offset = QDoubleSpinBox(decimals=3, minimum=-1000, maximum=1000, singleStep=0.05, value=0.0)
        row.addWidget(QLabel("×"))
        row.addWidget(self.sp_scale)
        row.addWidget(QLabel("+"))
        row.addWidget(self.sp_offset)
        f.addRow(T("ov_scale_offset"), row)
        row = QHBoxLayout()
        self.cmb_ls = QComboBox()
        for key in ("solid", "dashed", "dotted", "dashdot"):
            self.cmb_ls.addItem(T("ls_" + key), key)
        self.sp_lw = QDoubleSpinBox(decimals=1, minimum=0.0, maximum=6, singleStep=0.25, value=0.0, suffix=" pt")
        self.sp_lw.setSpecialValueText(T("auto"))
        row.addWidget(self.cmb_ls, 1)
        row.addWidget(self.sp_lw)
        f.addRow(T("ov_line"), row)
        self.cb_samelevel = QCheckBox(T("ov_same_level"))
        self.cb_samelevel.setToolTip(T("ov_same_level_tip"))
        self.cb_samelevel.toggled.connect(self.detail_changed)
        f.addRow(self.cb_samelevel)
        for w in (self.sp_elo, self.sp_ehi, self.sp_d, self.sp_fwhm, self.sp_shift, self.sp_scale,
                  self.sp_offset, self.sp_lw, self.sp_ccol_c, self.sp_ccol_d):
            w.valueChanged.connect(self.detail_changed)
        self.cmb_ls.currentIndexChanged.connect(self.detail_changed)
        self.cmb_soc.currentIndexChanged.connect(self.detail_changed)
        self.cb_own.toggled.connect(self.detail_changed)
        self.cmb_unit.currentIndexChanged.connect(self.detail_changed)
        self.ed_conc.editingFinished.connect(self.detail_changed)
        self.ed_mw.editingFinished.connect(self.detail_changed)
        lay.addWidget(self.det)

        # TD-DFT-Tabelle (Paket A 1.2.0): Auswahl der Zustände links, Tabelle rechts im Reiter „Anregungen“
        g = QGroupBox(T("tddft_tab_card"))
        g.setToolTip(T("tddft_tab_card_tip"))
        f = make_form(g)
        row = QHBoxLayout()
        self.cb_tdt_f = QCheckBox(T("tddft_tab_f"))
        self.cb_tdt_f.setChecked(st["tdt_f_on"])
        self.sp_tdt_f = QDoubleSpinBox(decimals=3, minimum=0.001, maximum=2.0, singleStep=0.005, value=st["tdt_f"])
        self.sp_tdt_f.setToolTip(T("tddft_tab_f_tip"))
        row.addWidget(self.cb_tdt_f)
        row.addWidget(self.sp_tdt_f)
        f.addRow(row)
        self.sp_tdt_w = QDoubleSpinBox(decimals=0, minimum=1, maximum=100, singleStep=5, value=st["tdt_w"], suffix=" %")
        self.sp_tdt_w.setToolTip(T("tddft_tab_w_tip"))
        f.addRow(T("tddft_tab_w"), self.sp_tdt_w)
        self.cb_tdt_range = QCheckBox(T("tddft_tab_range"))
        self.cb_tdt_range.setToolTip(T("tddft_tab_range_tip"))
        self.cb_tdt_range.setChecked(st["tdt_range"])
        self.cb_tdt_si = QCheckBox(T("tddft_tab_si"))
        self.cb_tdt_si.setToolTip(T("tddft_tab_si_tip"))
        self.cb_tdt_si.setChecked(st["tdt_si"])
        f.addRow(self.cb_tdt_range)
        f.addRow(self.cb_tdt_si)
        si_elsewhere(f, self.cb_tdt_si, self, "overlay", T("export_part_tdt"))
        for w in (self.cb_tdt_f, self.cb_tdt_range, self.cb_tdt_si):
            w.toggled.connect(self.changed)
        for w in (self.sp_tdt_f, self.sp_tdt_w):
            w.valueChanged.connect(self.changed)
        lay.addWidget(g)
        # Ergebnisseite (arrange -> to_right): Zustand, E, λ, f, Hauptanteile; darunter, wie gerechnet wurde
        self.grp_tdt = QGroupBox(T("tddft_tab_page"))
        self.grp_tdt.setProperty("hug", True)              # Tabelle so hoch wie ihre Zeilen, kein leerer Streifen
        v = QVBoxLayout(self.grp_tdt)
        # eine Zeile je Hauptanteil (Zustand, E, λ, f nur in der ersten): schmal, kein Querrollen, kein Umbruch in Zellen
        self.tbl_tdt = STYLE.summary_grid([T("tddft_tab_col_calc"), T("tddft_tab_col_state"), "E [eV]", "λ [nm]",
                                           "f" + STYLE.QTY, T("tddft_tab_col_trans"), T("tddft_tab_col_weight")])
        STYLE.name_table(self.tbl_tdt, "TDDFT", "TD-DFT transitions")   # CSV: _transitions.csv (alle Anteile)
        STYLE.rich_header(self.tbl_tdt)                   # vor dem ersten Ausblenden tauschen (wie UV-Vis-Kinetik)
        v.addWidget(self.tbl_tdt)
        self.lbl_tdt = STYLE.SciLabel(empty=T("tddft_tab_none"))
        self.lbl_tdt.setWordWrap(True)
        v.addWidget(self.lbl_tdt)
        lay.addWidget(self.grp_tdt)
        from elucida.tabs.nto import NtoView              # NTO-Bilder je Anregung (Paket B 1.2.0)
        self.nto = NtoView(self, lay)

        g = QGroupBox(T("ov_display"))
        f = make_form(g)
        self.cmb_ymode = QComboBox()                     # y-Größe passend zu den Daten (früher nur normiert/ε)
        for key in ("norm", "eps", "abs"):
            self.cmb_ymode.addItem(T("ov_y_" + key), key)
        self.cmb_ymode.setCurrentIndex(max(0, self.cmb_ymode.findData(st["mode"])))
        self.cmb_ymode.setToolTip(T("ov_ymode_tip"))
        f.addRow(T("ov_ymode"), self.cmb_ymode)
        row = QHBoxLayout()
        self.sp_nlo = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, value=st["nlo"])
        self.sp_nhi = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, value=st["nhi"])
        for w in (self.sp_nlo, QLabel("–"), self.sp_nhi):
            row.addWidget(w)
        f.addRow(T("ov_norm_window"), row)
        self.cb_base = QCheckBox(T("ov_baseline"))
        self.cb_base.setProperty("chip_here", True)      # gehört zum Feld darüber
        self.cb_base.setChecked(st["baseline"])
        self.cb_sticks = QCheckBox(T("ov_sticks"))
        self.cb_sticks.setChecked(st["sticks"])
        f.addRow(self.cb_base)
        f.addRow(self.cb_sticks)
        self.cb_trip = QCheckBox(T("ov_triplets"))
        self.cb_trip.setToolTip(T("ov_triplets_tip"))
        self.cb_trip.setChecked(st.get("triplets", False))
        self.cb_trip.toggled.connect(self.changed)
        f.addRow(self.cb_trip)
        self.cmb_stick = QComboBox()
        for key in ("band", "max", "faxis"):
            self.cmb_stick.addItem(T("stick_" + key), key)
        self.cmb_stick.setCurrentIndex(max(0, self.cmb_stick.findData(st.get("stick_mode", "band"))))
        self.cmb_stick.setToolTip(T("stick_mode_tip"))
        f.addRow(T("stick_mode"), self.cmb_stick)
        self.cmb_stick.currentIndexChanged.connect(self.changed)
        row = QHBoxLayout()
        self.lbl_struct = QLabel(Path(st["structure"]).name if st["structure"] else "–")
        b1 = QPushButton(T("choose"))
        b1.clicked.connect(self.choose_structure)
        b2 = QPushButton(T("remove"))
        b2.clicked.connect(lambda: self.set_structure(None))
        row.addWidget(self.lbl_struct, 1)
        row.addWidget(b1)
        row.addWidget(b2)
        f.addRow(T("structure"), row)
        self.sp_struct_w = self.size_spin(f, "struct_w", "image_struktur")
        self.sp_struct_w.setToolTip(T("struct_w_group_tip"))
        self.cmb_ymode.currentIndexChanged.connect(self.changed)
        self.cmb_ymode.currentIndexChanged.connect(self.mode_changed)
        for w in (self.sp_nlo, self.sp_nhi):
            w.valueChanged.connect(self.changed)
        for w in (self.cb_base, self.cb_sticks):
            w.toggled.connect(self.changed)
        lay.addWidget(g)

        g = QGroupBox(T("ov_stack_grp"))
        f = make_form(g)
        row = QHBoxLayout()
        self.cb_stack = QCheckBox(T("ov_stack"))
        self.cb_stack.setChecked(st["stack"])
        self.cb_stack.setToolTip(T("ov_stack_tip"))
        self.sp_gap = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=1000, singleStep=0.1, value=st["stack_gap"])
        self.sp_gap.setToolTip(T("ov_gap_tip"))
        row.addWidget(self.cb_stack)
        row.addWidget(QLabel(T("ov_gap")))
        row.addWidget(self.sp_gap)
        row.addStretch(1)
        f.addRow(row)
        self.cmb_yaxis = QComboBox()
        for key in ("auto", "numbers", "no_numbers", "off"):
            self.cmb_yaxis.addItem(T("yaxis_" + key), key)
        self.cmb_yaxis.setCurrentIndex(max(0, self.cmb_yaxis.findData(st["y_axis"])))
        f.addRow(T("ov_yaxis"), self.cmb_yaxis)
        self.cb_clabels = QCheckBox(T("ov_curve_labels"))
        self.cb_clabels.setChecked(st["curve_labels"])
        self.cb_zero = QCheckBox(T("ov_zero_lines"))
        self.cb_zero.setChecked(st["zero_lines"])
        f.addRow(self.cb_clabels)
        f.addRow(self.cb_zero)
        for w in (self.cb_stack, self.cb_clabels, self.cb_zero):
            w.toggled.connect(self.changed)
        self.sp_gap.valueChanged.connect(self.changed)
        self.cmb_yaxis.currentIndexChanged.connect(self.changed)
        lay.addWidget(g)
        self.fill_table()
        self.show_details()

    def y_kind(self):
        return "_" + self.st["mode"]                        # normiert, ε (10³) oder A

    def mode_changed(self, *_):
        """Normierungsbereich wirkt nur beim Normieren (Achsenbereich je Skala: `ranges_follow`)."""
        for w in (self.cb_own, self.sp_elo, self.sp_ehi):
            w.setEnabled(self.cmb_ymode.currentData() == "norm")

    # -- Kurvenliste ------------------------------------------------------------
    def next_look(self):
        """Farbe einer neuen Kurve, ab der neunten dazu eine Linienart (`CCOL.next_look`)."""
        from elucida.app import curve_colors as CCOL
        return CCOL.next_look(self.main, self.st["entries"])

    def add_exp(self, ps=None):
        """ps: Dateien (neue Oberfläche, ein Dialog für alle Arten); sonst fragt ein Dialog."""
        if not self.main.ensure_project():
            return
        if not ps:
            ps, _ = QFileDialog.getOpenFileNames(self, T("ov_add_exp"), self.main.settings.value("last_dir", ""),
                                                 f"{T('flt_csv')};;{T('flt_all')}")
        for p in ps:
            try:
                p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
                for s_ in self.samples(p):
                    self.st["entries"].append({
                        "kind": "exp", "file": p, "sample": s_["key"], "label": s_["name"],
                        **self.next_look(), "visible": True, "own_norm": False,
                        "nlo": self.st["nlo"], "nhi": self.st["nhi"], "conc": None, "unit": "mM",
                        "mw": None, "d": 1.0})
            except Exception as e:
                self.main.error(f"{Path(p).name}: {e}")
        self.fill_table()
        self.timer.start()

    def tabs_button(self, list_style=False):
        """„Aus Tabs ▾“: ε-Serien und TD-DFT-Rechnungen des DFT-Tabs übernehmen (abgehakt = schon im Overlay)."""
        b = STYLE.list_button(T("ov_from_tabs")) if list_style else QPushButton(T("ov_from_tabs"))
        b.setToolTip(T("ov_from_tabs_tip"))
        b.setMenu(QMenu(b))
        b.menu().aboutToShow.connect(lambda m=b.menu(): self.fill_tabs_menu(m))
        return b

    def tab_sources(self):
        """-> [(Art, Schlüssel, Anzeigename)]: Serien des ε-Tabs, Rechnungen des DFT-Tabs mit TD-DFT-Zuständen."""
        out = [("eps", g, g) for g in (getattr(self.main, "groups", None) or {})]
        for d in (getattr(self.main, "dft_state", None) or {}).get("entries") or []:
            p = d.get("file")
            if not p or Path(p).suffix.lower() not in (".out", ".log") or not Path(p).exists():
                continue
            try:
                self.cache(("tddft", p), lambda p=p: X.parse_tddft(p))
            except Exception:
                continue                                   # Optimierung/Frequenzen ohne Anregungen
            out.append(("calc", p, Path(p).stem))
        return out

    def linked_entry(self, kind, key):
        for e in self.st["entries"]:
            if (kind == "eps" and e.get("link") == "eps" and e.get("series") == key) or \
                    (kind == "calc" and e["kind"] == "calc" and not e.get("sources") and
                     Path(e["file"]).resolve() == Path(key).resolve()):
                return e
        return None

    def fill_tabs_menu(self, m):
        m.clear()
        src = self.tab_sources()
        for kind, key, name in src:
            a = m.addAction(f"{name} ({T('ov_eps_linked') if kind == 'eps' else 'TD-DFT'})")
            a.setCheckable(True)
            a.setChecked(self.linked_entry(kind, key) is not None)
            a.triggered.connect(lambda on, kind=kind, key=key, name=name: self.toggle_linked(kind, key, name, on))
        if not src:
            m.addAction(T("ov_from_tabs_none")).setEnabled(False)

    def toggle_linked(self, kind, key, name, on):
        """Eintrag hinzufügen bzw. (Haken weg) entfernen. ε: verknüpft (Messung, c, Einheit, d, M immer aus dem
        ε-Tab); TD-DFT: dieselbe Datei wie im DFT-Tab."""
        e = self.linked_entry(kind, key)
        if not on:
            return self._remove_entries([e]) if e is not None else None
        if e is None:
            base = {**self.next_look(), "visible": True, "own_norm": False, "nlo": self.st["nlo"],
                    "nhi": self.st["nhi"]}
            if kind == "eps":
                self.st["entries"].append(dict(base, kind="exp", link="eps", series=key, sample=None, label=name,
                                               conc=None, unit="mM", mw=None, d=1.0))
            else:
                method = self.calc_methods([{"file": key}])[0]
                self.st["entries"].append(dict(base, kind="calc", file=key, label=f"{name} ({method})", fwhm=0.3,
                                               shift=0.0))
        self.fill_table()
        self.show_details()                        # sonst schreibt die nächste Änderung alte Werte in den Nachbarn
        self.timer.start()

    def eps_series(self, e):
        return (getattr(self.main, "groups", None) or {}).get(e.get("series")) or []

    def eps_linked(self, e):
        """Verknüpfte ε-Serie -> (Spektrum {x, y} oder None, Eintrag mit c/Einheit/d/M aus dem ε-Tab). Messung:
        gewählte (e["sample"]) oder automatisch die höchste Konzentration, deren Maximum ab dem Beginn der Peaksuche
        (230 nm) den Cutoff des ε-Tabs nicht überschreitet (sonst die niedrigste)."""
        sp = self.eps_series(e)
        pick = next((s_ for s_ in sp if s_["name"] == e.get("sample")), None)
        if pick is None and sp:
            cut = (getattr(self.main, "glob", None) or {}).get("cutoff", 1.0)
            lo = core.DEFAULTS["peak_range_nm"][0]
            ok = [s_ for s_ in sp if np.nanmax(np.where(s_["x"] >= lo, s_["y"], -np.inf)) <= cut]
            pick = max(ok, key=lambda s_: s_["c"]) if ok else min(sp, key=lambda s_: s_["c"])
        if pick is None:
            return None, e
        mw = ((getattr(self.main, "series", None) or {}).get(e["series"]) or {}).get("mw")
        d = (getattr(self.main, "glob", None) or {}).get("path_length", 1.0)
        return {"x": pick["x"], "y": pick["y"]}, dict(e, conc=pick["c"], unit=pick["unit"], d=d, mw=mw)

    def add_sec(self):
        """Spektren aus dem SEC-Tab übernehmen, ausgewählt nach Potential. SEC-Kurven werden nur normiert
        gezeigt: Schichtdicke und umgesetzte Konzentration der Dünnschichtzelle sind nicht genau bekannt."""
        from elucida.tabs import cv as CV
        sec = self.main.sec_tab
        sec.collect()
        if sec.st["quantity"] == "raw":                  # Rohsignal ist keine Absorbanz
            self.main.error(T("ov_sec_raw"))
            return
        sp, E = sec.series()
        if not sp:
            self.main.error(T("ov_sec_none"))
            return
        off, ref = sec.e_offset()
        ref = "Fc⁰/⁺" if ref.startswith("Fc$") else ref
        dlg = QDialog(self)
        dlg.setWindowTitle(T("ov_add_sec"))
        v = QVBoxLayout(dlg)
        lb = QLabel(T("ov_sec_pick"), wordWrap=True)
        v.addWidget(lb)
        cmb = QComboBox()
        for key in ("all", "ends", "single"):
            cmb.addItem(T("ov_sec_mode_" + key), key)
        v.addWidget(cmb)
        lst = QListWidget()
        lst.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for i, s_ in enumerate(sp):
            e_txt = f"   {CV._fmt_e(E[i] - off)} V vs. {ref}" if E is not None else ""
            lst.addItem(f"{i + 1:>3}{e_txt}   ({s_['name']})")
        v.addWidget(lst)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        dlg.resize(460, 420)
        if dlg.exec() != QDialog.Accepted:
            return
        rows = sorted(ix.row() for ix in lst.selectedIndexes())
        if cmb.currentData() == "single":
            self.add_sec_entries(rows or [len(sp) - 1])
        else:                                   # Bereich: erstes bis letztes markiertes, sonst ganze Serie
            i0, i1 = (rows[0], rows[-1]) if len(rows) >= 2 else (0, len(sp) - 1)
            self.add_sec_series(i0, i1, ends_only=cmb.currentData() == "ends")

    def add_sec_series(self, i0, i1, ends_only=False):
        """SEC-Spektren i0…i1 als EINEN Eintrag: gemeinsamer Normierungsfaktor, damit Intensitätsverhältnisse
        und isosbestische Punkte erhalten bleiben (Einzelnormierung würde sie zerstören)."""
        from elucida.tabs import cv as CV
        from elucida.tabs import sec as SEC
        sec = self.main.sec_tab
        sp, E = sec.series()
        off, ref = sec.e_offset()
        ref = "Fc⁰/⁺" if ref.startswith("Fc$") else ref
        idx = list(range(i0, i1 + 1))
        Es = None if E is None else [float(E[i] - off) for i in idx]
        rng = f"{CV._fmt_e(Es[0], 2)} … {CV._fmt_e(Es[-1], 2)} V vs. {ref}" if Es else f"{len(idx)}"
        self.st["entries"].append({
            "kind": "secser", "files": [self._sec_file(sec, sp[i]) for i in idx], "E": Es, "ref": ref,
            "ends_only": ends_only, "label": T("ov_sec_series_label", rng=rng, n=len(idx)),
            "color": SEC.END_COLOR, "visible": True, "own_norm": False,
            "nlo": self.st["nlo"], "nhi": self.st["nhi"]})
        self.fill_table()
        self.timer.start()

    def sec_series_curves(self, e, lo, hi, bcfg=None, norm=True):
        """Kurven einer SEC-Serie, alle mit demselben Faktor normiert: auf das Startspektrum (Ausgangsverbindung,
        direkt vergleichbar mit dem isolierten UV-Vis-Spektrum); ohne Signal dort auf das Maximum der Serie.
        norm=False: Absorbanz wie gemessen."""
        from elucida.tabs import cv as CV
        from elucida.tabs import sec as SEC
        data = [self.sec_spectrum({"file": f}) for f in e["files"]]
        if not data or any(d is None for d in data):
            return None
        x0 = data[0]["x"]
        ys = []
        for d in data:
            y = np.interp(x0, d["x"], d["y"])
            if bcfg is not None:
                tmp = [{"x": x0, "y": y, "c": 1.0}]
                core.apply_baseline(tmp, bcfg)
                y = tmp[0]["y"]
            ys.append(y)
        win = (x0 >= min(lo, hi)) & (x0 <= max(lo, hi))
        if norm and not win.any():
            return None
        m = float(np.nanmax(ys[0][win])) if norm else 1.0
        if not m > 0:
            m = float(max(np.nanmax(y[win]) for y in ys))
        if not m > 0:
            return None
        n = len(ys)
        idx = [0, n - 1] if (e.get("ends_only") and n > 1) else list(range(n))
        out = []
        for i in idx:
            end = i in (0, n - 1)
            col = (SEC.START_COLOR if i == 0 else e["color"]) if end else "#b0b0b0"
            lab = None
            if end:
                lab = (f"SEC {CV._fmt_e(e['E'][i], 2)} V vs. {CV.axis_ref(e['ref'])}" if e.get("E")
                       else f"SEC {Path(e['files'][i]).stem}")
            out.append({"x": x0, "val": ys[i] / m, "color": col, "label": lab, "main": end,
                        "lw": None if end else 0.5})
        out.sort(key=lambda c: (c["main"], c["color"] != SEC.START_COLOR))   # grau unten, Ende oben
        return out

    def add_sec_entries(self, indices):
        """SEC-Spektren Nr. `indices` (0-basiert, Reihenfolge wie im SEC-Tab) als Einträge anlegen."""
        from elucida.tabs import cv as CV
        sec = self.main.sec_tab
        sp, E = sec.series()
        off, ref = sec.e_offset()
        ref = "Fc⁰/⁺" if ref.startswith("Fc$") else ref
        for i in indices:
            e_ax = None if E is None else float(E[i] - off)
            label = f"SEC {CV._fmt_e(e_ax, 2)} V vs. {ref}" if e_ax is not None else f"SEC {sp[i]['name']}"
            self.st["entries"].append({
                "kind": "sec", "file": self._sec_file(sec, sp[i]), "E": e_ax, "ref": ref, "label": label,
                **self.next_look(), "visible": True, "own_norm": False,
                "nlo": self.st["nlo"], "nhi": self.st["nhi"]})
        self.fill_table()
        self.timer.start()

    @staticmethod
    def _sec_file(sec, s_):
        """Datei eines SEC-Spektrums (eine BWSpec-Datei je Spektrum, schon im Projektordner)."""
        return next(p for p in sec.st["spec_files"] if Path(p).stem == s_["name"])

    def sec_spectrum(self, e):
        from elucida.tabs import sec as SEC
        if not Path(e["file"]).exists():
            return None
        s_ = self.cache(("bws", e["file"]), lambda: SEC.read_spectrum(e["file"]))
        if s_.get("merged"):
            return {"x": s_["lam"], "y": s_["A"]}
        win = (s_["lam"] >= SEC.LAM_RANGE[0]) & (s_["lam"] <= SEC.LAM_RANGE[1])   # verrauschte Ränder weg
        return {"x": s_["lam"][win], "y": s_["A"][win]}

    def add_calc(self, ps=None):
        if not self.main.ensure_project():
            return
        if not ps:
            ps, _ = QFileDialog.getOpenFileNames(self, T("ov_add_calc"), self.main.settings.value("last_dir", ""),
                                                 "ORCA / Gaussian (*.out *.log *.txt);;" + T("flt_all"))
        for p in ps:
            try:
                p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
                r = self.cache(("tddft", p), lambda p=p: X.parse_tddft(p))
                self.main.log_signal.emit(f"  {Path(p).name}: {r['program']}, {len(r['E'])} {T('ov_states')}")
                self.st["entries"].append({
                    "kind": "calc", "file": p, "label": f"{Path(p).stem} ({r.get('method') or 'TD-DFT'})", **self.next_look(),
                    "visible": True, "own_norm": False, "nlo": self.st["nlo"], "nhi": self.st["nhi"],
                    "fwhm": 0.3, "shift": 0.0})
            except Exception as e:
                self.main.error(str(e))
        self.fill_table()
        self.timer.start()

    def add_esd(self, ps=None):
        """ORCA-ESD-Spektrum (ESD(ABS), BASENAME.spectrum[.rootN]): fertig verbreitert, nur normiert vergleichbar.
        Einheit beim Hinzufügen bestimmen – die .inp/.out daneben wird nicht ins Projekt kopiert."""
        if not self.main.ensure_project():
            return
        if not ps:
            ps, _ = QFileDialog.getOpenFileNames(self, T("ov_add_esd"), self.main.settings.value("last_dir", ""),
                                                 "ORCA ESD (*.spectrum *.spectrum.root*);;" + T("flt_all"))
        for p in ps:
            try:
                r = CALC.read_esd_spectrum(p)
                self.main.log_signal.emit("  " + T("ov_esd_read", name=Path(p).name, unit=r["unit"],
                                                   src=T("ov_esd_src_" + r["unit_src"])))
                p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
                self.st["entries"].append({
                    "kind": "esd", "file": p, "label": f"{Path(p).name.split('.spectrum')[0]} (ESD)",
                    **self.next_look(), "visible": True, "own_norm": False, "nlo": self.st["nlo"],
                    "nhi": self.st["nhi"], "shift": 0.0, "unit": r["unit"]})
            except Exception as e:
                self.main.error(str(e))
        self.fill_table()
        self.timer.start()

    def esd_data(self, e):
        return self.cache(("esd", e["file"], e.get("unit")), lambda: CALC.read_esd_spectrum(e["file"], e.get("unit")))

    @staticmethod
    def sources(e):
        """Rechnungen eines TD-DFT-Eintrags: [dict(file, variant, weight)] (kombiniert: mehrere)."""
        return e.get("sources") or [{"file": e["file"], "variant": e.get("variant"), "weight": 1.0}]

    def export_to(self, base: Path):
        """Wie alle Tabs, dazu die TD-DFT-Übergänge maschinenlesbar (ACS Research Data Guidelines): je Rechnung
        Zustand, E [eV], λ [nm], f, Multiplizität wie gelesen (ohne Verschiebung und Gewicht der Abbildung)."""
        out = super().export_to(base)
        if self._scaled:                                 # Spalten tragen die echten Werte: Kopf ohne „(scaled)“
            for p in out:
                if p.name.endswith("_data.csv"):
                    txt = p.read_bytes()
                    for s in self.SCALED[1:]:
                        txt = txt.replace(f"{s} [".encode(), b" [")
                    p.write_bytes(txt)
        calcs = [e for e in self.st["entries"] if e["kind"] == "calc"]
        if calcs:
            path = Path(base).resolve().with_name(Path(base).name + "_transitions.csv")
            rows = []
            for e in calcs:
                for s_ in self.sources(e):
                    r = self.cache(("tddft", s_["file"], s_.get("variant")),
                                   lambda s_=s_: X.parse_tddft(s_["file"], s_.get("variant")))
                    mult = list(r.get("mult") or [None] * len(r["E"]))
                    pr = self.tdt_parts(s_)
                    parts = pr["parts"] if pr else [None] * len(r["E"])
                    for k, (E, f, m) in enumerate(zip(r["E"], r["f"], mult)):
                        # alle gedruckten Anteile ohne Schwelle, ASCII-Pfeil (maschinenlesbar)
                        con = "; ".join(f"{a} -> {b}: {wt:.4f}" for a, b, wt in parts[k] or ()).replace("\u2212", "-")
                        rows.append([e["label"], Path(s_["file"]).name, k + 1, E,
                                     1239.84198 / E if E > 0 else None, f, m or "",
                                     con, X.RULE_CSV[pr["rule"]] if pr and con else ""])
            out.append(TBL.write_csv(path, ["Entry", "File", "State", "E [eV]", "λ [nm]", "f", "Multiplicity",
                                            "Contributions (weight)", "Weight rule"], rows))
        try:                                              # NTO-Bilder je Zustand mit Datei (Paket B 1.2.0)
            out += self.nto.export_to(base)
        except Exception:
            self.main.log_signal.emit(traceback.format_exc())
        return out

    # -- TD-DFT-Tabelle (Paket A 1.2.0) ------------------------------------------------
    def tdt_parts(self, s_):
        """Hauptanteile einer Rechnung (`X.tddft_parts`, zwischengespeichert); None ohne Zusammensetzung oder bei Fehler."""
        try:
            return self.cache(("tdparts", s_["file"], s_.get("variant")),
                              lambda: X.tddft_parts(s_["file"], s_.get("variant")))
        except Exception:
            return None

    def tdt_rows(self):
        """Zeilen der Anregungstabelle aus den sichtbaren TD-DFT-Einträgen -> (Zeilen, Info). Zeile: dict(entry, state,
        E, lam, f, parts, rule). Werte wie gerechnet (ohne Verschiebung und Gewicht der Abbildung); gefiltert nach f-Schwelle,
        wahlweise nach dem λ-Bereich des Bildes (dort mit der Verschiebung, also was im Bild zu sehen ist); Tripletts mit
        f = 0 nur, wenn sie im Bild markiert sind."""
        st = self.st
        xlim = None
        if st.get("tdt_range") and getattr(self, "F", None) is not None:
            xlim = sorted(self.F.ax.get_xlim())
        rows, info = [], dict(total=0, rules=set(), missing=False, shifts=set(), multi=False)
        ents = [e for e in st["entries"] if e.get("kind") == "calc" and e.get("visible", True)]
        srcs = [(e, s_) for e in ents for s_ in self.sources(e)]
        info["multi"] = len(srcs) > 1
        for e, s_ in srcs:
            try:
                r = self.cache(("tddft", s_["file"], s_.get("variant")),
                               lambda s_=s_: X.parse_tddft(s_["file"], s_.get("variant")))
            except Exception:
                continue
            pr = self.tdt_parts(s_)
            if pr:
                info["rules"].add(pr["rule"])
            else:
                info["missing"] = True
            mult = list(r.get("mult") or [None] * len(r["E"]))
            count, shift = {}, float(e.get("shift", 0.0) or 0.0)
            name = X.bare_label(e["label"]) + (f" · {Path(s_['file']).stem}" if len(self.sources(e)) > 1 else "")
            for k, (E, f, m) in enumerate(zip(r["E"], r["f"], mult)):
                if E == 0:                               # Grundzustand auf sich selbst (ROCIS mit SOC): kein Übergang
                    continue
                count[m] = count.get(m, 0) + 1
                info["total"] += 1
                if m == 3 and f <= 0 and not st.get("triplets"):
                    continue
                if st.get("tdt_f_on") and f < st.get("tdt_f", 0.01):
                    continue
                if xlim is not None and not (E + shift > 0 and xlim[0] <= 1239.84198 / (E + shift) <= xlim[1]):
                    continue
                if shift:
                    info["shifts"].add(shift)
                rows.append(dict(entry=name, state={1: "S", 3: "T"}.get(m, "") + str(count[m] if m in (1, 3) else k + 1),
                                 E=float(E), lam=1239.84198 / E if E > 0 else float("nan"), f=float(f),
                                 parts=pr["parts"][k] if pr else None, rule=pr["rule"] if pr else None))
        return rows, info

    def tdt_table(self, si=False):
        """Anregungstabelle als Text -> (Zeilen, Info, Anteile da). Eine Zeile je Hauptanteil ab der Schwelle; Zustand,
        E (2 Nachkommastellen), λ (ganzzahlig wie überall), f (3) nur in der ersten Zeile des Zustands."""
        rows, info = self.tdt_rows()
        wmin = self.st.get("tdt_w", 10.0) / 100
        has_parts = any(r_["parts"] for r_ in rows)
        out = []
        for r_ in rows:
            head = [r_["entry"], r_["state"], f"{r_['E']:.2f}", core.fmt_lam(r_["lam"]) if r_["E"] > 0 else "–", f"{r_['f']:.3f}"]
            big = [(f"{a} → {b}", f"{w * 100:.0f}") for a, b, w in r_["parts"] or () if w >= wmin]
            if not has_parts:
                out.append(head + ["", ""])
                continue
            for k, (tr, wt) in enumerate(big or [("–", "–")]):
                out.append((head if k == 0 else [""] * 5) + [tr, wt])
        return out, info, has_parts

    def table_methods(self):
        """Methoden der Anregungstabelle für Überschriften: „TD-DFT“, „NEVPT2“, „CASSCF and TD-DFT“."""
        return " and ".join(self.calc_methods([e for e in self.st["entries"]
                                               if e["kind"] == "calc" and e.get("visible", True)]))

    def show_excitations(self):
        """Reiter „Anregungen“ nach jedem Zeichnen: Tabelle und darunter Anzahl, Rechenregel der Gewichte, Hinweise."""
        rows, info, has_parts = self.tdt_table()
        wmin = self.st.get("tdt_w", 10.0) / 100
        # Spalten neu setzen statt ausblenden: eine verborgene erste Spalte ließ im RichHeader ihre Breite als Lücke stehen
        keep = ([0] if info["multi"] else []) + [1, 2, 3, 4] + ([5, 6] if has_parts else [])
        heads = [T("tddft_tab_col_calc"), T("tddft_tab_col_state"), "E [eV]", "λ [nm]", "f" + STYLE.QTY,
                 T("tddft_tab_col_trans"), T("tddft_tab_col_weight")]
        self.tbl_tdt.setColumnCount(len(keep))
        self.tbl_tdt.setHorizontalHeaderLabels([heads[j] for j in keep])
        STYLE.fill_summary(self.tbl_tdt, [[r_[j] for j in keep] for r_ in rows])
        STYLE.name_table(self.tbl_tdt, "TDDFT", f"{self.table_methods()} transitions")
        notes = []
        if info["total"]:
            notes.append(T("tddft_tab_count", n=sum(1 for r_ in rows if r_[1]), m=info["total"]))
        for rule in sorted(info["rules"]):
            notes.append(T("tddft_tab_rule_" + rule, w=f"{wmin * 100:.0f}"))
        if info["missing"] and info["rules"]:
            notes.append(T("tddft_tab_noparts"))
        for s_ in sorted(info["shifts"]):
            notes.append(T("tddft_tab_shift", s=f"{s_:+.2f}".replace("-", "−")))
        self.lbl_tdt.setText("\n".join(notes), plain=bool(rows))

    def refresh_summary(self):
        super().refresh_summary()
        if getattr(self, "lbl_cmp_old", None) is not None:
            try:                                          # nach „Alles auf Standard“, Öffnen, Rückgängig
                self.sync_compare_hint()
            except Exception:
                self.main.log_signal.emit(traceback.format_exc())
        if getattr(self, "tbl_tdt", None) is not None:
            try:                                          # Zugabe zum Zeichnen: Fehler hier nie nach außen
                self.show_excitations()
            except Exception:
                self.main.log_signal.emit(traceback.format_exc())
        if getattr(self, "nto", None) is not None:
            try:                                          # NTO-Seite (Zugabe, nie störend)
                self.nto.refresh()
            except Exception:
                self.main.log_signal.emit(traceback.format_exc())

    def si_table_blocks(self, name):
        """Tabelle der Anregungen für den SI-Export (Word): „Table Sn: TD-DFT excitations of **X**.“, Kopf mit kursiven
        Größen, darunter Auswahl und Rechenregel der Gewichte (ohne Programmnamen). Leer ohne Zeilen oder ohne Haken."""
        if not self.st.get("tdt_si", True):
            return []
        self.ensure_rendered()
        if not self.tdt_rows()[0]:
            return []
        from elucida.tabs import xray as XRAY
        wmin = self.st.get("tdt_w", 10.0) / 100
        rows, info, has_parts = self.tdt_table()
        keep = ([0] if info["multi"] else []) + [1, 2, 3, 4] + ([5, 6] if has_parts else [])
        head = [["Calculation", "State", "*E* / eV", "*λ* / nm", "*f*", "Transition", "Weight / %"][j] for j in keep]
        body = [[XRAY.esc_markup(r_[j]) if j in (0, 5) else r_[j] for j in keep] for r_ in rows]
        sel = []
        if self.st.get("tdt_f_on"):
            sel.append(f"*f* ≥ {self.st.get('tdt_f', 0.01):g}")
        if self.st.get("tdt_range") and getattr(self, "F", None) is not None:
            lo, hi = sorted(self.F.ax.get_xlim())
            sel.append(f"between {core.fmt_lam(lo)} and {core.fmt_lam(hi)} nm")
        notes = [("States with " + " and ".join(sel) + ".") if sel else "All computed states."]
        for rule in sorted(info["rules"]):
            notes.append(X.RULE_SI[rule].format(w=f"{wmin * 100:.0f}"))
        if info["shifts"]:
            notes.append("Energies without the shift applied in the figure (" + ", ".join(
                f"{v:+.2f}".replace("-", "−") for v in sorted(info["shifts"])) + " eV).")
        return [("tabcap", f"{self.table_methods()} excitations of", name), ("params", head, body, {"fit": True}),
                ("note", " ".join(notes)), ("gap",)]

    def calc_methods(self, entries):
        """Rechenmethoden der Einträge in der Reihenfolge ihres Auftretens: „CASSCF“, „NEVPT2“, … aus der Ausgabe,
        sonst „TD-DFT“ (auch bei nicht lesbarer Datei: dann meldet das Zeichnen den Fehler)."""
        out = []
        for e in entries:
            for s_ in self.sources(e):
                try:
                    r = self.cache(("tddft", s_["file"], s_.get("variant")),
                                   lambda s_=s_: X.parse_tddft(s_["file"], s_.get("variant")))
                except Exception:
                    continue
                out.append(r.get("method") or "TD-DFT")
        return list(dict.fromkeys(out)) or ["TD-DFT"]

    def calc_data(self, e):
        """Übergänge aller Rechnungen des Eintrags zusammengeführt -> (E [eV], f·Gewicht, Multiplizität).
        Verbreitert wird erst danach (gemeinsame FWHM/Verschiebung)."""
        Es, fs, mult = [], [], []
        for s_ in self.sources(e):
            r = self.cache(("tddft", s_["file"], s_.get("variant")),
                           lambda s_=s_: X.parse_tddft(s_["file"], s_.get("variant")))
            Es.append(np.asarray(r["E"], float))
            fs.append(np.asarray(r["f"], float) * float(s_.get("weight", 1.0)))
            mult += list(r.get("mult") or [None] * len(r["E"]))
        E, f = np.concatenate(Es), np.concatenate(fs)
        ok = E > 0                                       # 0 eV (Grundzustand auf sich selbst) oder darunter: keine Wellenlänge
        return (E, f, mult) if ok.all() else (E[ok], f[ok], [m for m, k in zip(mult, ok) if k])

    @staticmethod
    def shared_states(a, b, tol_ev=0.002):
        """Anzahl erlaubter Zustände (f > 0), die in beiden Rechnungen mit gleicher Energie und Stärke
        vorkommen – Hinweis auf doppelt gerechnete Zustände."""
        (Ea, fa, _), (Eb, fb, _) = a, b
        return sum(1 for e, f in zip(Ea, fa)
                   if f > 0 and np.any((np.abs(Eb - e) < tol_ev) & (np.abs(fb - f) < 0.01 * f + 1e-4)))

    def update_combine(self):
        """„Kombinieren“ nur aktiv, wenn mindestens zwei TD-DFT-Einträge markiert sind."""
        rows = {i.row() for i in self.table.selectedIndexes()}
        ents = self.st.get("entries", [])                # Auswahlsignal kann vor dem Zustand kommen
        n = sum(1 for r in rows if 0 <= r < len(ents) and ents[r]["kind"] == "calc")
        self.btn_combine.setEnabled(n >= 2)

    def combine_selected(self):
        """Markierte TD-DFT-Einträge zu einem neuen Eintrag zusammenführen (Originale ausgeblendet)."""
        rows = sorted({i.row() for i in self.table.selectedIndexes()})
        ents = [self.st["entries"][r] for r in rows if self.st["entries"][r]["kind"] == "calc"]
        if len(ents) < 2:
            return self.main.error(T("ov_combine_need2"))
        srcs = [dict(s_) for e in ents for s_ in self.sources(e)]
        for s_ in srcs:
            s_["variant"] = s_.get("variant") or self.cache(
                ("tddft", s_["file"], None), lambda s_=s_: X.parse_tddft(s_["file"]))["variant"]
        # gleiche Zustände in zwei Rechnungen würden doppelt zählen -> warnen
        data = [self.calc_data({"sources": [s_]}) for s_ in srcs]
        for i in range(len(data)):
            for j in range(i + 1, len(data)):
                same = self.shared_states(data[i], data[j])
                if same:
                    msg = T("ov_combine_dup", a=Path(srcs[i]["file"]).name, b=Path(srcs[j]["file"]).name, n=same)
                    self.main.log_signal.emit("  " + msg)
                    QMessageBox.warning(self, T("ov_combine"), msg)     # nicht beim Zeichnen: sofort zeigen
        first = ents[0]
        for e in ents:
            e["visible"] = False
        self.st["entries"].append({
            "kind": "calc", "sources": srcs, "label": " + ".join(X.bare_label(e["label"]) for e in ents)
            + f" ({' and '.join(self.calc_methods(ents))})", **self.next_look(), "visible": True, "own_norm": first["own_norm"],
            "nlo": first["nlo"], "nhi": first["nhi"], "fwhm": first.get("fwhm", 0.3),
            "shift": first.get("shift", 0.0)})
        self.fill_table()
        self.table.selectRow(len(self.st["entries"]) - 1)
        self.timer.start()

    def chain(self):
        st = self.st
        ents = [e for e in st["entries"] if e.get("visible", True)]
        calc = [e for e in ents if e.get("kind") in ("calc", "esd")]
        return [(T("chain_baseline"), bool(st["baseline"])), (T("chain_norm"), st["mode"] == "norm"),
                (T("chain_broad"), any(e.get("kind") == "calc" for e in ents)),
                (T("chain_shift"), any(e.get("shift") for e in calc))]

    def move_selected(self, d):
        self.move_row(self.table.currentRow(), self.table.currentRow() + d)

    def move_row(self, src, dst):
        """Kurve an eine andere Stelle der Liste (Pfeilknöpfe, Ziehen mit der Maus)."""
        if move_item(self.st["entries"], src, dst):
            self.fill_table()
            self.table.selectRow(dst)
            self.timer.start()

    def remove_selected(self):
        """Markierte Kurven entfernen (sonst die gewählte)."""
        rows = {i.row() for i in self.table.selectedIndexes()} or {self.table.currentRow()}
        return self._remove_entries([e for r, e in enumerate(self.st["entries"]) if r in rows])

    def remove_data(self, uids):
        """Kurven (eine Kennung oder mehrere) samt Dateien entfernen."""
        uids = [uids] if isinstance(uids, str) else list(uids)
        return self._remove_entries([e for e in self.st["entries"] if e.get("uid") in uids])

    def _remove_entries(self, gone):
        """Mit den NTO-Dateien der Zustände, die es danach nicht mehr gibt."""
        from elucida.tabs import nto as NTOVIEW
        if not gone:
            return False
        rest = [e for e in self.st["entries"] if not any(e is g for g in gone)]
        items = (self.st.get("nto") or {}).get("items") or {}
        lost = NTOVIEW.orphans(items, [s_ for e in rest if e.get("kind") == "calc" for s_ in self.sources(e)])

        def drop():
            self.st["entries"][:] = rest
            for k in lost:
                items.pop(k, None)
            self.fill_table()
            self.show_details()                    # sonst schreibt die nächste Änderung alte Werte in den Nachbarn
            self.timer.start()
        return RM.remove(self, gone + [items[k] for k in lost], drop, ", ".join(core.si_units(e["label"]) for e in gone))

    def fill_table(self):
        for e in self.st["entries"]:
            e.setdefault("uid", uuid.uuid4().hex[:8])     # stabiler Schlüssel fürs Layout (Reihenfolge änderbar)
        self._loading = True
        self.table.setRowCount(len(self.st["entries"]))
        for i, e in enumerate(self.st["entries"]):
            it = QTableWidgetItem()
            it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            it.setCheckState(Qt.Checked if e["visible"] else Qt.Unchecked)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QTableWidgetItem(e["label"]))
            self.table.setCellWidget(i, 2, color_button(e["color"], lambda c, e=e: self._set_color(e, c), cell=True))
            it = QTableWidgetItem(T("ov_eps_linked") if e.get("link") == "eps" else
                                  {"exp": T("ov_exp"), "sec": "SEC", "secser": T("ov_sec_series"),
                                   "esd": "ESD"}.get(e["kind"]) or " and ".join(self.calc_methods([e])))
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 3, it)
        STYLE.fit_columns(self.table)
        self._loading = False
        self.update_combine()                             # Liste neu aufgebaut: Knopfzustand nachziehen
        self.sync_compare_hint()

    def _set_color(self, e, c):
        e["color"] = c
        self.timer.start()

    def table_edited(self, item):
        if self._loading:
            return
        e = self.st["entries"][item.row()]
        if item.column() == 0:
            e["visible"] = item.checkState() == Qt.Checked
        elif item.column() == 1:
            e["label"] = item.text()
        self.timer.start()

    def current_entry(self):
        r = self.table.currentRow()
        return self.st["entries"][r] if 0 <= r < len(self.st["entries"]) else None

    def show_details(self):
        e = self.current_entry()
        self.det.setEnabled(e is not None)
        self._loading = True
        for w in (self.cb_own, self.sp_elo, self.sp_ehi):
            w.setEnabled(self.cmb_ymode.currentData() == "norm")
        exp = e is not None and e["kind"] == "exp"
        calc = e is not None and e["kind"] == "calc"
        esd = e is not None and e["kind"] == "esd"
        linked = exp and e.get("link") == "eps"
        for w in (self.lbl_conc, self.ed_conc, self.cmb_unit, self.lbl_mw, self.ed_mw, self.lbl_d, self.sp_d):
            w.setVisible(exp or e is None)              # SEC: kein ε (Dünnschichtzelle)
            w.setEnabled(not linked)                    # verknüpft: Werte aus dem ε-Tab (dort ändern)
        for w in (self.lbl_eps, self.cmb_eps):
            w.setVisible(linked)
        combined = e is not None and bool(e.get("sources"))
        for w in (self.lbl_fwhm, self.sp_fwhm) + self.calc_color_widgets:
            w.setVisible(calc)
        for w in (self.lbl_shift, self.sp_shift):
            w.setVisible(calc or esd)
        for w in (self.lbl_esd_unit, self.cmb_esd_unit):
            w.setVisible(esd)
        for w in (self.lbl_soc, self.cmb_soc):
            w.setVisible(calc and not combined)
        for w in (self.lbl_weights, self.ed_weights):
            w.setVisible(combined)
        if e:
            self.cb_samelevel.setChecked(e.get("stack_with_prev", False))
            self.sp_scale.setValue(e.get("scale", 1.0))
            self.sp_offset.setValue(e.get("offset", 0.0))
            self.cmb_ls.setCurrentIndex(max(0, self.cmb_ls.findData(
                e.get("ls", "dashed" if e["kind"] in ("calc", "esd") else "solid"))))
            self.sp_lw.setValue(e.get("lw") or 0.0)
            self.cb_own.setChecked(e["own_norm"])
            self.show_norm_window(e if e["own_norm"] else None)  # ohne eigene: das geltende (globale) Fenster
            if linked:
                self.cmb_eps.clear()
                self.cmb_eps.addItem(T("ov_eps_auto"), None)
                for s_ in sorted(self.eps_series(e), key=lambda s_: s_["c"]):
                    self.cmb_eps.addItem(f"{s_['name']} ({s_['c']:g} {s_['unit']})", s_["name"])
                self.cmb_eps.setCurrentIndex(max(0, self.cmb_eps.findData(e.get("sample"))))
                e = self.eps_linked(e)[1]
            if exp:
                self.ed_conc.setText(f"{e['conc']:g}" if e.get("conc") else "")
                self.cmb_unit.setCurrentIndex(max(0, self.cmb_unit.findData(e.get("unit", "mM"))))
                self.ed_mw.setText(f"{e['mw']:.2f}" if e.get("mw") else "")
                self.sp_d.setValue(e.get("d", 1.0))
            elif esd:
                self.sp_shift.setValue(e.get("shift", 0.0))
                self.cmb_esd_unit.setCurrentIndex(max(0, self.cmb_esd_unit.findData(e.get("unit"))))
            elif calc:
                self.sp_fwhm.setValue(e.get("fwhm", 0.3))
                self.sp_shift.setValue(e.get("shift", 0.0))
                self.sp_ccol_c.setValue(e.get("color_c", 1.0))
                self.sp_ccol_d.setValue(e.get("color_d", 1.0))
                self.update_calc_color(e)
                self.cmb_soc.clear()
                if combined:
                    self.ed_weights.setText(", ".join(f"{s_.get('weight', 1.0):g}" for s_ in e["sources"]))
                    self._loading = False
                    return
                try:
                    variants = self.cache(("tdv", e["file"]), lambda: X.tddft_variants(e["file"]))
                except Exception:
                    variants = []
                for v in variants or ["nosoc"]:
                    self.cmb_soc.addItem(X.variant_label(v), v)
                cur = e.get("variant") or (variants[0] if variants else "nosoc")
                if any(v.startswith("mr:") for v in variants) and e.get("variant") not in variants:
                    cur = X.parse_tddft(e["file"], e.get("variant"))["variant"]
                self.cmb_soc.setCurrentIndex(max(0, self.cmb_soc.findData(cur)))
                self.cmb_soc.setEnabled(len(variants) > 1)
        self._loading = False

    def detail_changed(self, *_):
        e = self.current_entry()
        if self._loading or e is None:
            return
        e["stack_with_prev"] = self.cb_samelevel.isChecked()
        if self.sender() in (self.sp_elo, self.sp_ehi) and not self.cb_own.isChecked():
            self._loading = True                   # eigenen Bereich eingestellt = eigene Normierung
            self.cb_own.setChecked(True)
            self._loading = False
        elif self.sender() is self.cb_own:         # Felder zeigen das geltende Fenster: eigenes bzw. globales
            self.show_norm_window(e if self.cb_own.isChecked() else None)
        own = self.cb_own.isChecked()
        if own:                                    # ohne eigene bleiben die eigenen Grenzen gespeichert
            e.update(nlo=self.sp_elo.value(), nhi=self.sp_ehi.value())
        e.update(own_norm=own, scale=self.sp_scale.value(), offset=self.sp_offset.value(),
                 ls=self.cmb_ls.currentData(), lw=self.sp_lw.value() or None)
        if e.get("link") == "eps":
            e["sample"] = self.cmb_eps.currentData()
            self.show_details()                    # c/Einheit/d der gewählten Messung anzeigen
        elif e["kind"] == "exp":
            e.update(conc=parse_num(self.ed_conc.text()), unit=self.cmb_unit.currentData(),
                     mw=parse_num(self.ed_mw.text()), d=self.sp_d.value())
        elif e["kind"] == "esd":
            e.update(shift=self.sp_shift.value(), unit=self.cmb_esd_unit.currentData())
        elif e["kind"] == "calc":
            e.update(fwhm=self.sp_fwhm.value(), shift=self.sp_shift.value())
            if e.get("sources"):
                try:
                    # „0.7, 0.3“ (Anzeige) wie „0,7; 0,3“ oder „0,7 0,3“
                    ws = [float(x.replace(",", ".")) for x in re.split(r";\s*|,\s+|\s+", self.ed_weights.text().strip())
                          if x]
                except ValueError:
                    ws = []
                if len(ws) == len(e["sources"]) and all(w >= 0 for w in ws):
                    for s_, w in zip(e["sources"], ws):
                        s_["weight"] = w
                else:
                    self.ed_weights.setText(", ".join(f"{s_.get('weight', 1.0):g}" for s_ in e["sources"]))
            elif self.cmb_soc.currentData():
                e["variant"] = self.cmb_soc.currentData()
            e.update(color_c=self.sp_ccol_c.value(), color_d=self.sp_ccol_d.value())
            self.update_calc_color(e)
        self.timer.start()

    def calc_color(self, e):
        """Farbe einer Lösung aus dem TD-DFT-Spektrum: ε(λ) mit FWHM/Verschiebung des Eintrags verbreitert,
        A = ε·c·d (c in mM, Standard 1 mM in 1 cm) -> (Hex, außerhalb sRGB?)."""
        E, f, _ = self.calc_data(e)
        _, eps, _, _ = X.broaden(E, f, e.get("fwhm", 0.3), e.get("shift", 0.0), lam=COLOR.LAM)
        rgb, out_of_gamut = COLOR.absorbance_to_rgb(eps * e.get("color_c", 1.0) * 1e-3 * e.get("color_d", 1.0))
        return COLOR.to_hex(rgb), out_of_gamut

    def update_calc_color(self, e):
        try:
            hx, oog = self.calc_color(e)
        except Exception as ex:
            self.sw_ccol.setStyleSheet("")
            self.lbl_ccol_info.setText(f"{T('err_title')}: {ex}")
            return
        self.sw_ccol.setStyleSheet(f"background: {hx}; border: 1px solid #888; border-radius: 4px;")
        info = T("color_info", hex=hx, c=f"{e.get('color_c', 1.0):g}", unit="mM", d=f"{e.get('color_d', 1.0):g}")
        info += "\n" + T("ov_calc_color_hint")
        if oog:
            info += "\n" + T("color_gamut")
        self.lbl_ccol_info.setText(info)
        self.lbl_ccol_info.setStyleSheet(HINT_CSS)

    def collect(self):
        self.st.update(mode=self.cmb_ymode.currentData(), nlo=self.sp_nlo.value(), nhi=self.sp_nhi.value(),
                       baseline=self.cb_base.isChecked(), sticks=self.cb_sticks.isChecked(),
                       stick_mode=self.cmb_stick.currentData(), triplets=self.cb_trip.isChecked(), stack=self.cb_stack.isChecked(),
                       stack_gap=self.sp_gap.value(), y_axis=self.cmb_yaxis.currentData(),
                       curve_labels=self.cb_clabels.isChecked(), zero_lines=self.cb_zero.isChecked(),
                       tdt_f_on=self.cb_tdt_f.isChecked(), tdt_f=self.sp_tdt_f.value(), tdt_w=self.sp_tdt_w.value(),
                       tdt_range=self.cb_tdt_range.isChecked(), tdt_si=self.cb_tdt_si.isChecked())
        e = self.current_entry()
        if e is not None and not e["own_norm"]:    # geerbtes Fenster in den Detailfeldern nachziehen
            self.show_norm_window(None)

    def show_norm_window(self, e):
        """Detailfelder Normierungsfenster: eigenes des Eintrags e bzw. (None) das globale, ohne Änderungssignal."""
        src = e if e is not None else self.st
        old, self._loading = self._loading, True
        self.sp_elo.setValue(src["nlo"])
        self.sp_ehi.setValue(src["nhi"])
        self._loading = old

    # -- Vergleich verschiedener Verbindungen: liegt im Projekt (Projektseite › Vergleich) --------------------------
    @staticmethod
    def legacy_compare(st):
        """Hat ein älterer Zustand eine Struktur je Spektrum? Sie bleibt unverändert im Bild und im gespeicherten Zustand;
        einrichten lässt sie sich hier nicht mehr (Stapeln dagegen schon: Spektren derselben Verbindung)."""
        return any(e.get("structure") for e in st.get("entries") or ())

    def sync_compare_hint(self):
        self.lbl_cmp_old.setText(T("ov_cmp_old") if self.legacy_compare(self.st) else "")

    def choose_structure(self):
        if not self.main.ensure_project():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("dlg_structure"), self.main.settings.value("last_img_dir", ""),
                                           f"{T('flt_struct')};;{T('flt_all')}")
        if p:
            self.set_structure(self.main.import_file(p, PRJ.STRUCTURES))

    def set_structure(self, p):
        self.st["structure"] = p
        self.lbl_struct.setText(Path(p).name if p else "–")
        self.timer.start()

    def hover_text(self, lam, val, name):
        if val is not None and self.st["mode"] == "eps":
            return T("hover_eps", lam=lam, eps=val, name=name)
        return super().hover_text(lam, val, name)

    # -- Abbildung --------------------------------------------------------------
    @staticmethod
    def stack_levels(vis):
        """uid -> Stapelebene (0 = oben). „Gleiche Ebene wie darüber“ teilt die Ebene der Vorgängerkurve,
        z. B. Messung und TD-DFT derselben Verbindung."""
        out, lev = {}, -1
        for i, e in enumerate(vis):
            if i == 0 or not e.get("stack_with_prev"):
                lev += 1
            out[e["uid"]] = lev
        return out

    LS = {"solid": "-", "dashed": "--", "dotted": ":", "dashdot": "-."}

    def figure_spec(self):
        st = self.st
        self._scaled = []                        # [(Name, Faktor, Versatz)] gezeichneter Kurven bei ε bzw. Absorbanz
        vis = [e for e in st["entries"] if e["visible"]]
        if not vis:
            return None
        for e in vis:
            e.setdefault("uid", uuid.uuid4().hex[:8])
        cfg = self.base_cfg()
        eps_mode, abs_mode = st["mode"] == "eps", st["mode"] == "abs"
        mode = st.get("stick_mode", "max")
        stack = st.get("stack", False)
        if mode == "faxis" and (stack or any(e.get("offset") for e in vis)):   # f-Achse beginnt bei y = 0
            mode = "band"
            self.add_note(T("ov_faxis_stack"))
        levels = self.stack_levels(vis) if stack else {}
        n_lev = max(levels.values(), default=0) + 1
        gap = st.get("stack_gap", 1.0)

        def total_off(e):                        # oberster Eintrag der Liste = oberste Kurve
            return e.get("offset", 0.0) + ((n_lev - 1 - levels[e["uid"]]) * gap if stack else 0.0)
        curves, sticks, exp_x, calc_x, f_scales = [], [], [], [], []
        tagged = set()
        # ohne Messung gibt es nichts, was mit derselben Bande zu vergleichen wäre: eine Rechnung außerhalb des
        # Normierungsbereichs wird dann auf ihre stärkste Bande normiert statt ausgelassen (z. B. nur UV unter 300 nm)
        measured = any(e["kind"] in ("exp", "sec", "secser") for e in vis)
        for e in vis:
            lo, hi = (e["nlo"], e["nhi"]) if e["own_norm"] else (st["nlo"], st["nhi"])
            sc, off = e.get("scale", 1.0), total_off(e)
            ls = self.LS.get(e.get("ls") or ("dashed" if e["kind"] in ("calc", "esd") else "solid"), "-")
            if e["kind"] == "esd":
                if eps_mode or abs_mode:             # ESD-Intensität ohne Einheit: nur normiert
                    self.add_note(T("ov_esd_norm_only", name=e["label"]))
                    continue
                r = self.esd_data(e)
                x = CALC.esd_shift(r["nm"], e.get("shift", 0.0))
                win = (x >= min(lo, hi)) & (x <= max(lo, hi))
                # wie TD-DFT: nur Ausläufer im Fenster (< 1 % des Maximums) nicht hochskalieren
                ok = win.any() and r["total"][win].max() >= 0.01 * r["total"].max()
                y = X.normalize(x, r["total"], lo, hi) if ok else None
                if y is None and not measured and r["total"].max() > 0:
                    y = X.normalize(x, r["total"], float(x.min()), float(x.max()))
                    self.add_note(T("ov_strongest_band", name=e["label"], lo=lo, hi=hi,
                                    nm=core.fmt_lam(x[np.argmax(r["total"])])))
                if y is None:
                    self.add_note(T("ov_no_signal", name=e["label"], lo=lo, hi=hi))
                    continue
                band = x[y > 0.01 * np.nanmax(y)]          # Datei reicht weit ins UV (72 nm): x-Bereich nach Signal
                calc_x.append(np.array([band.min(), band.max()]) if band.size else x)
                c = {"x": x, "y": y * sc + off, "val": y * sc, "color": e["color"], "label": e["label"], "ls": ls, "uid": e["uid"]}
                if e.get("lw"):
                    c["lw"] = e["lw"]
                lev = levels.get(e["uid"], len(curves))
                if lev not in tagged:
                    c["tag"] = e["label"]
                    tagged.add(lev)
                curves.append(c)
                continue
            if e["kind"] == "secser":
                if eps_mode:                         # Dünnschichtzelle: Schichtdicke/Konzentration unbekannt
                    self.add_note(T("ov_sec_no_eps", name=e["label"]))
                    continue
                bcfg = dict(cfg, baseline_nm="auto", baseline_mode="simple", conc_unit="mM") if st["baseline"] else None
                ser = self.sec_series_curves(e, lo, hi, bcfg, norm=not abs_mode)
                if not ser:
                    self.add_note(T("ov_no_signal", name=e["label"], lo=lo, hi=hi))
                    continue
                for sc_c in ser:
                    c = {"x": sc_c["x"], "y": sc_c["val"] * sc + off, "val": sc_c["val"] * (1 if abs_mode else sc),
                         "color": sc_c["color"], "label": sc_c["label"], "ls": ls, "uid": e["uid"]}
                    if sc_c["main"] and e.get("lw"):
                        c["lw"] = e["lw"]
                    elif sc_c["lw"]:
                        c["lw"] = sc_c["lw"]
                    curves.append(c)
                exp_x.append(ser[0]["x"])
                if abs_mode and (sc != 1 or e.get("offset")):
                    self._scaled.append((e["label"], sc, e.get("offset", 0.0)))
                lev = levels.get(e["uid"], len(curves))
                if lev not in tagged:
                    curves[-1]["tag"] = e["label"]
                    tagged.add(lev)
                continue
            if e["kind"] in ("exp", "sec"):
                if e["kind"] == "sec":
                    if eps_mode:                     # Dünnschichtzelle: Schichtdicke/Konzentration unbekannt
                        self.add_note(T("ov_sec_no_eps", name=e["label"]))
                        continue
                    s_ = self.sec_spectrum(e)
                elif e.get("link") == "eps":
                    s_, e = self.eps_linked(e)
                    if s_ is None:
                        self.add_note(T("ov_eps_gone", name=e["label"]))
                        continue
                else:
                    s_ = self.sample(e["file"], e["sample"])
                if s_ is None:
                    continue
                x, y = s_["x"].copy(), s_["y"].copy()
                raw = s_["y"]
                if st["baseline"]:
                    tmp = [{"x": x, "y": y, "c": 1.0}]
                    bcfg = dict(cfg, baseline_nm="auto", baseline_mode="simple", conc_unit="mM")
                    core.apply_baseline(tmp, bcfg)
                    y = tmp[0]["y"]
                if eps_mode:
                    fac = (1 / e["mw"] if e.get("mw") else None) if e.get("unit") == "mg/mL" \
                        else core.CONC_TO_M.get(e.get("unit", "mM"))
                    if not (e.get("conc") and fac):
                        self.add_note(T("ov_need_conc", name=e["label"]))
                        continue
                    y = y / (e["conc"] * fac * e.get("d", 1.0)) / 1000.0
                elif not abs_mode:
                    y = X.normalize(x, y, lo, hi)
                    if y is None:
                        self.add_note(T("ov_no_signal", name=e["label"], lo=lo, hi=hi))
                        continue
                exp_x.append(x)
                lab = e["label"]
                if e["kind"] == "sec":                   # AgNO₃ -> Mathtext-Index (Glyphen fehlen oft)
                    from elucida.tabs import cv as CV
                    lab = CV.axis_ref(lab)
                # 'val' (CSV, Anzeige unter der Maus): bei ε/Absorbanz der echte Wert, ohne Faktor und Versatz
                c = {"x": x, "y": y * sc + off, "val": y * (1 if eps_mode or abs_mode else sc), "color": e["color"],
                     "label": lab, "ls": ls, "uid": e["uid"]}
                how = [T(k) for k, on in (("cp_h_base", st["baseline"]), ("cp_h_eps", eps_mode), ("cp_h_norm", not eps_mode and not abs_mode)) if on]
                how += [T("cp_h_factor", f=f"{sc:g}")] if sc != 1 else []
                if how:
                    c.update(raw=raw, raw_q="A", how=", ".join(how))
            else:
                if abs_mode:                             # Rechnung: Absorbanz nur mit c und d -> ε/normiert
                    self.add_note(T("ov_calc_no_abs", name=e["label"]))
                    continue
                E, f, mult = self.calc_data(e)
                lam, eps, sl, sh = X.broaden(E, f, e.get("fwhm", 0.3), e.get("shift", 0.0))
                trip = np.array([m == 3 for m in mult], bool)
                only_trip = st.get("triplets") and trip.any() and not (np.asarray(f) > 0).any()
                # Kurve und Striche immer mit DEMSELBEN Faktor: jeder Strich = Höhe seiner eigenen
                # Gaußbande, die Kurve ist deren Summe. Gewählt wird nur die Bezugsgröße.
                if eps_mode or only_trip:                # nur Tripletts (alle f = 0): Marken ohne Kurve
                    k = 1 / 1000.0                       # ε in 10³ M⁻¹ cm⁻¹
                else:
                    sel = (lam >= min(lo, hi)) & (lam <= max(lo, hi))
                    ssel = (sl >= min(lo, hi)) & (sl <= max(lo, hi))
                    if not sel.any() or not eps[sel].max() > 0 or not eps[sel].max() >= 0.01 * eps.max():
                        # nur Gauß-Ausläufer im Fenster (oder alle f = 0)
                        if measured or not eps.max() > 0:
                            self.add_note(T("ov_no_signal", name=e["label"], lo=lo, hi=hi))
                            continue
                        sel, ssel = np.ones(lam.shape, bool), np.ones(sl.shape, bool)
                        self.add_note(T("ov_strongest_band", name=e["label"], lo=lo, hi=hi,
                                        nm=core.fmt_lam(lam[np.argmax(eps)])))
                    band_max = eps[sel].max()
                    stick_max = sh[ssel].max() if ssel.any() and sh[ssel].max() > 0 else sh.max()
                    k = 1 / (stick_max if mode == "max" else band_max)
                y, h = eps * k, sh * k
                calc = [T("cp_h_calc")] + ([T("cp_h_shift", d=f"{e['shift']:+.2f}")] if e.get("shift") else [])
                c = {"x": lam, "y": y * sc + off, "val": y * (1 if eps_mode else sc), "color": e["color"],
                     "label": e["label"], "ls": ls, "uid": e["uid"],
                     "how": ", ".join(calc + ([] if eps_mode or only_trip else [T("cp_h_norm")])
                                      + ([T("cp_h_factor", f=f"{sc:g}")] if sc != 1 else []))}
                calc_x.append(sl if st.get("triplets") or trip.all() else sl[~trip])   # ohne ausgeblendete Tripletts
                if st["sticks"]:
                    sticks.append({"x": sl[~trip], "h": (h * sc)[~trip], "color": e["color"], "base": off, "uid": e["uid"],
                                   "name": e["label"], "val": np.asarray(f, float)[~trip], "fmt": CURVES.stick_f, "note": ", ".join(calc)})
                    fa, hs = np.asarray(f, float), h * sc
                    ok = ~trip & (fa > 0) & (hs > 0)
                    if mode == "faxis" and ok.any():
                        # f rechts nur als zweite Skala: Strich = Höhe seiner Bande (derselbe Faktor wie die
                        # Kurve), f/Höhe ist je Eintrag konstant (σ/C/k)
                        f_scales.append(float(np.median(fa[ok] / hs[ok])))
                if st.get("triplets") and trip.any():
                    # formal spinverboten (f = 0): gestrichelte Marken fester Höhe, kein Beitrag zur Kurve
                    ht = 0.15 * sc * (float(np.nanmax(y)) if eps_mode and np.nanmax(y) > 0 else 1.0)
                    sticks.append({"x": sl[trip], "h": np.full(int(trip.sum()), ht), "color": e["color"],
                                   "base": off, "ls": "dashed", "uid": e["uid"], "name": e["label"], "val": np.asarray(f, float)[trip],
                                   "fmt": CURVES.stick_f, "note": ", ".join(calc)})
            if (eps_mode or abs_mode) and (sc != 1 or e.get("offset")):
                self._scaled.append((e["label"], sc, e.get("offset", 0.0)))
            if e.get("lw"):
                c["lw"] = e["lw"]
            lev = levels.get(e["uid"], len(curves))
            if lev not in tagged:                # Name an der Kurve: nur die erste Kurve je Ebene
                c["tag"] = e["label"]
                tagged.add(lev)
            curves.append(c)
        if not curves:
            return None
        if f_scales:                             # eine f-Achse passt nur bei gleichem Maßstab aller Rechnungen
            if max(f_scales) <= min(f_scales) * (1 + 1e-3):           # 0,1 %: unter der Strichstärke
                cfg["f_axis"] = f_scales[0]
            else:
                self.add_note(T("ov_faxis_mixed"))
        y_axis = st.get("y_axis", "auto")
        cfg["y_axis"] = ("no_numbers" if stack else "numbers") if y_axis == "auto" else y_axis
        cfg["curve_labels"] = bool(st.get("curve_labels"))
        cfg["legend"] = not cfg["curve_labels"]
        if stack and st.get("zero_lines"):
            cfg["zero_lines"] = [lev * gap for lev in range(n_lev)]
        if st["x_auto"]:
            if exp_x:
                xs = np.concatenate(exp_x)
                cfg["xlim"] = [float(xs.min()), float(xs.max())]
            else:
                sx = np.concatenate(calc_x) if calc_x else np.array([300.0, 600.0])
                cfg["xlim"] = [max(150.0, sx.min() - 80), sx.max() + 120]
        else:
            cfg["xlim"] = [st["x_min"], st["x_max"]]
        lo_x, hi_x = cfg["xlim"]
        ymin = min(0.0, min(float(np.nanmin(c["y"][(c["x"] >= lo_x) & (c["x"] <= hi_x)], initial=0))
                            for c in curves))
        if st["ymax"] > 0:
            cfg["ylim"] = [ymin, st["ymax"]]
        elif eps_mode or abs_mode:
            mx = max(np.nanmax(c["y"][(c["x"] >= lo_x) & (c["x"] <= hi_x)], initial=0) for c in curves)
            cfg["ylim"] = [ymin, 1.1 * mx if mx > 0 else 1]
        else:                                    # normiert: Platz für skalierte/versetzte Kurven
            mx = max(np.nanmax(c["y"][(c["x"] >= lo_x) & (c["x"] <= hi_x)], initial=0) for c in curves)
            mx = max([mx] + [float(np.max(sk["h"][(sk["x"] >= lo_x) & (sk["x"] <= hi_x)] + sk.get("base", 0.0),
                                          initial=0)) for sk in sticks if not sk.get("axis2")])
            cfg["ylim"] = [ymin, max(1.1, 1.05 * mx,      # stärkere Banden ausserhalb des Normierungsbereichs
                                     max(1.1 * e.get("scale", 1.0) + total_off(e) for e in vis))]
        cfg["ylabel"] = (r"$\varepsilon$ [10$^3$ M$^{-1}$ cm$^{-1}$]" if eps_mode else
                         "absorbance [arb. u.]" if abs_mode else "normalized absorbance [arb. u.]")
        if eps_mode or abs_mode:
            cfg["ylabel"] = self.scaled_label(cfg["ylabel"])
        items = []
        if PRJ.has_structure(st.get("structure")):
            items.append(("struktur", st["structure"], None, "top"))
        for e in vis:                                   # Struktur pro Spektrum, optional in Kurvenfarbe
            p = e.get("structure")
            if PRJ.has_structure(p):
                items.append(("struktur_" + e.get("uid", "x"), p, e["color"] if e.get("struct_color", True) else None,
                              "top"))
        one = len({it[1] for it in items}) == 1             # alle im selben Maßstab, eine Größe; eine allein passend zur Schrift
        cfg["images"] = self.structure_images(items, width=self.struct_width(items[0][1], cfg) if one and items[0][0] == "struktur" else None)
        for im in cfg["images"] if one else ():
            im["air"] = self.STRUCT_AIR
        return cfg, curves, [], sticks


# ----------------------------------------------------------------------------
INNER_FILTER_A = 0.1          # darüber verzerrt der Innenfiltereffekt Emissionsspektren und Quantenausbeuten


def stokes_cm(lam_abs, lam_em):
    """Stokes-Verschiebung Δν̃ = 1/λabs − 1/λem in cm⁻¹ (λ in nm)."""
    if not (lam_abs and lam_em):
        return None
    return 1e7 / lam_abs - 1e7 / lam_em


def fmt_stokes(v):
    """Auf 10 cm⁻¹ runden: Peaklagen aus Spektren mit ~1 nm Raster sind nicht genauer."""
    return f"{round(v, -1):.0f}".replace("-", "\u2212")


def color_name(c) -> str:
    """Grober englischer Farbname für Bildunterschriften („blue“, „red“ …) aus einer Matplotlib-Farbe."""
    import colorsys
    from matplotlib.colors import to_rgb
    try:
        r, g, b = to_rgb(c)
    except ValueError:
        return str(c)
    h, l, s_ = colorsys.rgb_to_hls(r, g, b)
    if s_ < 0.2 or l < 0.12 or l > 0.92:
        return "black" if l < 0.3 else "grey" if l < 0.85 else "white"
    hue = h * 360
    for lim, name in ((15, "red"), (45, "orange"), (70, "yellow"), (160, "green"), (195, "cyan"), (255, "blue"),
                      (290, "purple"), (335, "magenta"), (360, "red")):
        if hue < lim:
            return name
    return "red"


SCATTER_NM = 12.0             # Streulicht: so nah an λex bzw. 2·λex (auch die Breite von „Streulicht ausblenden“)


def scatter_at(lam, ex, tol=SCATTER_NM):
    """„λex“ bzw. „2·λex“ (zweite Ordnung des Gitters), wenn λ dort liegt, sonst „“."""
    return next((n for n, c in (("λex", ex), ("2·λex", 2 * ex)) if lam and ex and abs(lam - c) <= tol), "")


class FluoTab(FigureTab):
    LABEL_CARD = True                    # Karte „Beschriftungen im Bild“
    STATE_KEY = "fluorescence"
    GUIDE, GUIDE_ACTION = "fluo", None
    TEXT_OPTS = ("fonts", "greek", "axis_sizes", "labels", "label_size", "axes_frame", "struct_frame")
    SI_CAPTION = "Fluorescence spectra of {name}."
    CAP_FIELDS = ("solvent", "conc", "cuvette")
    RESET_KEEP = ("abs_file", "abs_sample", "em_file", "em_sample", "ex", "eps", "structure", "photo_day", "photo_uv",
                  "esd_file", "esd_unit", "esd_shift", "exc_file", "exc_sample", "exc_det", "decay_file", "irf_file",
                  "tau_unit", "tau_ex", "tau_em", "phi",
                  "alo", "ahi", "mask", "tau_n", "tau_start", "tau_avg", "tau_counts",   # λabs-Bereich, Streulicht, Fit: Auswertung
                  "em_auto", "elo", "ehi")   # eigener Emissionsbereich: nur dann im Zustand (nicht in DEFAULT_STATE)
    DEFAULT_STATE = dict(COMMON_DEFAULTS, abs_file=None, abs_sample=None, em_file=None, em_sample=None,
                         ex=0.0, alo=300.0, ahi=500.0, eps="", mask=False, c_abs="#1f9bff",
                         c_em="#e8231b", structure=None, photo_day=None, bg_day="auto", photo_uv=None,
                         bg_uv="none", ymax=1.2, struct_w=20.0, photo_w=30.0, stokes_label=False,
                         esd_file=None, esd_unit=None, esd_shift=0.0,    # berechnete Emission (ORCA ESD(FLUOR))
                         exc_file=None, exc_sample=None, exc_det=0.0, c_exc="#1f9e4a",     # Anregungsspektrum
                         decay_file=None, irf_file=None, tau_unit="ns", tau_ex=0.0, tau_em=0.0,   # Lebensdauer
                         tau_n=1, tau_start=0.0, tau_avg="amp", phi="")      # (tabs/fluo_tau.py)
    OLD_DEFAULTS, OLD_DATA = {"ex": 350.0}, ("em_file", "abs_file", "exc_file", "decay_file", "photo_uv", "esd_file")


    def arrange(self):
        super().arrange()
        self.fold(self.group_titled("fl_images"), "images")
        for g, title in self.tau.build_pages():       # Abklingkurve und Kennwerte als Reiter rechts
            self.to_right(g, title)

    def result_empty(self):
        """Ohne Abklingkurve (und ohne Lesefehler) keine Seite „Abklingkurve“, ohne Kennwerte keine Seite „Kennwerte“."""
        return [(self.tau.stack.parentWidget(), self.tau.res is None and not self.tau.err),
                (self.tau.tbl_props.parentWidget(), not any(self.tau.props()[0]))]

    def build_controls(self):
        st = self.st
        g = QGroupBox(T("fl_data"))
        f = make_form(g)
        self.w_abs = self._file_row(f, T("fl_abs"), "abs")
        self.w_em = self._file_row(f, T("fl_em"), "em")
        self.w_exc = self._file_row(f, T("fluo_tau_exc"), "exc")
        self.sp_exc_det = QDoubleSpinBox(decimals=0, minimum=0, maximum=1500, suffix=" nm", value=st["exc_det"])
        self.sp_exc_det.setSpecialValueText(T("fluo_tau_none"))
        self.sp_exc_det.setToolTip(T("fluo_tau_exc_det_tip"))
        f.addRow(T("fluo_tau_exc_det"), self.sp_exc_det)
        self.lbl_esd = self._esd_row(f)
        self.sp_ex = QDoubleSpinBox(decimals=0, minimum=0, maximum=1500, value=st["ex"], suffix=" nm")
        self.sp_ex.setSpecialValueText(T("fluo_tau_none"))          # 0 = nicht angegeben
        self.sp_ex.setToolTip(T("fl_ex_tip"))
        f.addRow(T("fl_ex"), self.sp_ex)
        self.cb_mask = QCheckBox(T("fl_mask"))
        self.cb_mask.setProperty("chip_here", True)      # gehört zum Feld darüber
        self.cb_mask.setChecked(st["mask"])
        f.addRow(self.cb_mask)
        row = QHBoxLayout()
        self.sp_alo = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, value=st["alo"])
        self.sp_ahi = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, value=st["ahi"])
        for w in (self.sp_alo, QLabel("–"), self.sp_ahi):
            row.addWidget(w)
            w.setToolTip(T("fl_abs_window_tip"))
        f.addRow(T("fl_abs_window"), row)
        row = QHBoxLayout()                              # ohne eigenen Bereich zeigen beide Felder „auto“ (STYLE.AutoRange)
        self.cb_em_auto = QCheckBox(T("auto"))
        self.cb_em_auto.setChecked(st.get("em_auto", True))
        self.sp_elo = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, value=st.get("elo", 400.0))
        self.sp_ehi = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, value=st.get("ehi", 700.0))
        for w in (self.cb_em_auto, self.sp_elo, QLabel("–"), self.sp_ehi):
            row.addWidget(w)
            w.setToolTip(T("fl_em_window_tip"))
        f.addRow(T("fl_em_window"), row)
        self.ed_eps = QLineEdit(st["eps"])
        self.ed_eps.setPlaceholderText(T("fl_eps_ph"))
        self.ed_eps.setToolTip(T("fl_eps_tip"))
        f.addRow("ε [M⁻¹ cm⁻¹]", self.ed_eps)
        row = QHBoxLayout()
        row.addWidget(QLabel(T("fluo_tau_c_abs")))               # drei Farben: kurze Namen (sonst abgeschnitten)
        row.addWidget(color_button(st["c_abs"], lambda c: self._set("c_abs", c), small=True))
        row.addWidget(QLabel(T("fluo_tau_c_em")))
        row.addWidget(color_button(st["c_em"], lambda c: self._set("c_em", c), small=True))
        row.addWidget(QLabel(T("fluo_tau_exc_short")))
        row.addWidget(color_button(st["c_exc"], lambda c: self._set("c_exc", c), small=True))
        row.addStretch(1)
        f.addRow(T("ov_color"), row)
        self.cb_stokes = QCheckBox(T("fl_stokes_label"))
        self.cb_stokes.setChecked(st.get("stokes_label", False))
        self.cb_stokes.toggled.connect(self.changed)
        f.addRow(self.cb_stokes)
        self.lbl_info = STYLE.HintLabel("")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        f.addRow(self.lbl_info)                              # mittig über die ganze Karte
        self.info = {}
        self.lv.addWidget(g)
        from elucida.tabs.fluo_tau import TauPart
        self.tau = TauPart(self)
        self.tau.build_cards(self.lv)                    # Abklingkurve (Daten), Lebensdauer (Auswertung)

        g = QGroupBox(T("fl_images"))
        f = make_form(g)
        self.lbl_struct = self._img_row(f, T("structure"), "structure", T("flt_struct"))
        self.size_spin(f, "struct_w", "image_struktur")
        self.lbl_day = self._img_row(f, T("fl_photo_day"), "photo_day", T("flt_photo"))
        self.cmb_bg_day = self._bg_combo(f, "bg_day")
        self.lbl_uv = self._img_row(f, T("fl_photo_uv"), "photo_uv", T("flt_photo"))
        self.cmb_bg_uv = self._bg_combo(f, "bg_uv")
        self.size_spin(f, "photo_w", "image_fotos")
        self.lv.addWidget(g)
        self.lv.addWidget(self.caption_box())            # Bildunterschrift für den SI-Export
        for w in (self.sp_ex, self.sp_alo, self.sp_ahi, self.sp_exc_det, self.sp_elo, self.sp_ehi):
            w.valueChanged.connect(self.changed)
        self.cb_mask.toggled.connect(self.changed)
        self.cb_em_auto.toggled.connect(self.changed)
        self.ed_eps.editingFinished.connect(self.changed)

    def _set(self, k, v):
        self.st[k] = v
        self.timer.start()

    def _file_row(self, form, label, which):
        row = QHBoxLayout()
        lbl = QLabel(Path(self.st[f"{which}_file"]).name if self.st[f"{which}_file"] else "–")
        b, b2 = QPushButton(T("choose")), QPushButton(T("remove"))
        b2.clicked.connect(lambda: self.remove_data(f"{which}_file"))
        cmb = QComboBox()
        row.addWidget(lbl, 1)
        row.addWidget(b)
        row.addWidget(b2)
        form.addRow(label, row)
        form.addRow("", cmb)

        def fill():
            cmb.blockSignals(True)
            cmb.clear()
            p = self.st[f"{which}_file"]
            try:
                ss = self.samples(p) if p and Path(p).exists() else None
            except Exception:       # gespeicherte Datei, die der Leser ablehnt: Tab bleibt bedienbar, Zeichnen meldet sie
                ss = None
            if ss is not None:
                for s_ in ss:
                    cmb.addItem(s_["name"], s_["key"])
                i = cmb.findData(self.st[f"{which}_sample"])
                cmb.setCurrentIndex(max(0, i))
                self.st[f"{which}_sample"] = cmb.currentData()
            cmb.blockSignals(False)

        def choose():
            if not self.main.ensure_project():
                return
            p, _ = QFileDialog.getOpenFileName(self, label, self.main.settings.value("last_dir", ""),
                                               f"{T('flt_csv')};;{T('flt_all')}")
            take(p)

        def take(p):                                         # auch abgelegte Dateien (`load_slot`)
            if p:
                try:
                    p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
                    self.samples(p)
                except Exception as e:
                    return self.main.error(f"{Path(p).name}: {e}")
                self.st[f"{which}_file"], self.st[f"{which}_sample"] = p, None
                lbl.setText(Path(p).name)
                fill()
                self._auto_ex(which)
                self.timer.start()

        def picked(_):
            self.st[f"{which}_sample"] = cmb.currentData()
            self._auto_ex(which)
            self.timer.start()
        def shown():                                         # nach `remove_data`
            p = self.st.get(f"{which}_file")
            lbl.setText(Path(p).name if p else "–")
            fill()
        self.__dict__.setdefault("_file_sync", {})[f"{which}_file"] = shown
        self.__dict__.setdefault("_file_take", {})[f"{which}_file"] = take
        b.clicked.connect(choose)
        cmb.currentIndexChanged.connect(picked)
        fill()
        return lbl, cmb

    def load_slot(self, key, p):
        """Abgelegte Datei auf ihren Platz (em_file, exc_file, decay_file, irf_file). Ein belegter Platz wird nie still
        ersetzt. -> geladen?"""
        if self.st.get(key):
            self.main.error(T("fl_slot_full", name=Path(p).name, slot=T("sk_fluo_" + key[:-5])))
            return False
        self._file_take[key](str(p))
        return bool(self.st.get(key))

    def remove_data(self, key):
        """Eine Datei des Tabs entfernen: abs_file, em_file, exc_file, esd_file, decay_file, irf_file, structure, photo_day,
        photo_uv. Die Struktur der Verbindung kommt mit der nächsten Änderung der Verbindung wieder."""
        p = self.st.get(key)
        if not p:
            return False

        def drop():
            self.st[key] = None
            if key in ("abs_file", "em_file", "exc_file"):
                self.st[key.replace("_file", "_sample")] = None
            sync = self.__dict__.get("_file_sync", {}).get(key)
            if sync:
                sync()
            self.timer.start()
        return RM.remove(self, [p], drop, Path(p).name)

    def _esd_row(self, form):
        """Berechnete Emission (ORCA ESD(FLUOR), .spectrum): Datei, Verschiebung in eV, Einheit der Datei."""
        row = QHBoxLayout()
        lbl = QLabel(Path(self.st["esd_file"]).name if self.st.get("esd_file") else "–")
        b1, b2 = QPushButton(T("choose")), QPushButton(T("remove"))
        row.addWidget(lbl, 1)
        row.addWidget(b1)
        row.addWidget(b2)
        form.addRow(T("fl_esd"), row)
        row2 = QHBoxLayout()
        sp = QDoubleSpinBox(decimals=2, minimum=-3, maximum=3, singleStep=0.05, value=self.st.get("esd_shift", 0.0),
                            suffix=" eV")
        sp.setToolTip(T("fl_esd_shift_tip"))
        cmb = QComboBox()
        for u in CALC.ESD_UNITS:
            cmb.addItem("cm⁻¹" if u == "cm-1" else u, u)
        cmb.setToolTip(T("ov_esd_unit_tip"))
        cmb.setCurrentIndex(max(0, cmb.findData(self.st.get("esd_unit"))))
        row2.addWidget(sp, 1)
        row2.addWidget(cmb)
        form.addRow(T("ov_shift"), row2)
        self.esd_widgets = (sp, cmb)

        def enable():
            for w_ in (sp, cmb):
                w_.setEnabled(bool(self.st.get("esd_file")))

        def choose():
            if not self.main.ensure_project():
                return
            p, _ = QFileDialog.getOpenFileName(self, T("fl_esd"), self.main.settings.value("last_dir", ""),
                                               "ORCA ESD (*.spectrum *.spectrum.root*);;" + T("flt_all"))
            if not p:
                return
            try:
                r = CALC.read_esd_spectrum(p)            # Einheit hier: die .inp/.out daneben wird nicht kopiert
                p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
            except Exception as e:
                return self.main.error(f"{Path(p).name}: {e}")
            self.main.log_signal.emit("  " + T("ov_esd_read", name=Path(p).name, unit=r["unit"],
                                               src=T("ov_esd_src_" + r["unit_src"])))
            self.st.update(esd_file=p, esd_unit=r["unit"])
            lbl.setText(Path(p).name)
            cmb.blockSignals(True)
            cmb.setCurrentIndex(max(0, cmb.findData(r["unit"])))
            cmb.blockSignals(False)
            enable()
            self.timer.start()

        def shown():
            lbl.setText(Path(self.st["esd_file"]).name if self.st.get("esd_file") else "–")
            enable()
        self.__dict__.setdefault("_file_sync", {})["esd_file"] = shown
        b1.clicked.connect(choose)
        b2.clicked.connect(lambda: self.remove_data("esd_file"))
        sp.valueChanged.connect(lambda v: self._set("esd_shift", v))
        cmb.currentIndexChanged.connect(lambda _: self._set("esd_unit", cmb.currentData()))
        enable()
        return lbl

    def esd_curve(self):
        """Berechnete Emission -> (nm, auf 1 normiert) oder None."""
        p = self.st.get("esd_file")
        if not p or not Path(p).exists():
            return None
        r = self.cache(("esd", p, self.st.get("esd_unit")), lambda: CALC.read_esd_spectrum(p, self.st.get("esd_unit")))
        m = np.nanmax(r["total"])
        return (CALC.esd_shift(r["nm"], self.st.get("esd_shift", 0.0)), r["total"] / m) if m > 0 else None

    def _auto_ex(self, which):
        """λex aus den Gerätemetadaten der Emissionsmessung übernehmen (Eclipse CSV/FBSW)."""
        if which != "em" or not self.st.get("em_file"):
            return
        s_ = self.sample(self.st["em_file"], self.st["em_sample"])
        if s_ and s_.get("ex") and hasattr(self, "sp_ex"):
            self.st.update(ex=float(s_["ex"]), ex_named=True)      # steht in der Datei
            self.sp_ex.blockSignals(True)
            self.sp_ex.setValue(self.st["ex"])
            self.sp_ex.blockSignals(False)

    def _img_row(self, form, label, key, flt):
        row = QHBoxLayout()
        lbl = QLabel(Path(self.st[key]).name if self.st[key] else "–")
        b1, b2 = QPushButton(T("choose")), QPushButton(T("remove"))

        def choose():
            if not self.main.ensure_project():
                return
            p, _ = QFileDialog.getOpenFileName(self, label, self.main.settings.value("last_img_dir", ""),
                                               f"{flt};;{T('flt_all')}")
            if p:
                self.main.settings.setValue("last_img_dir", str(Path(p).parent))
                p = self.main.import_file(p, PRJ.STRUCTURES)
                self.st[key] = p
                lbl.setText(Path(p).name)
                self.timer.start()

        self.__dict__.setdefault("_file_sync", {})[key] = lambda: lbl.setText(Path(self.st[key]).name if self.st.get(key) else "–")
        b1.clicked.connect(choose)
        b2.clicked.connect(lambda: self.remove_data(key))
        row.addWidget(lbl, 1)
        row.addWidget(b1)
        row.addWidget(b2)
        form.addRow(label, row)
        return lbl

    def _bg_combo(self, form, key):
        cmb = QComboBox()
        for k in ("auto", "isnet", "grabcut", "border", "none"):
            cmb.addItem(T({"auto": "bg_auto", "isnet": "bg_isnet", "grabcut": "bg_grabcut",
                           "border": "bg_border", "none": "bg_off"}[k]), k)
        cmb.setCurrentIndex(cmb.findData(self.st[key]))
        cmb.currentIndexChanged.connect(lambda _: self._set(key, cmb.currentData()))
        form.addRow(T("bg_method"), cmb)
        return cmb

    def collect(self):
        SAID.named(self.st, "ex", self.sp_ex.value())
        self.st.update(mask=self.cb_mask.isChecked(), alo=self.sp_alo.value(),
                       ahi=self.sp_ahi.value(), eps=self.ed_eps.text().strip(),
                       stokes_label=self.cb_stokes.isChecked(), exc_det=self.sp_exc_det.value())
        if not self.cb_em_auto.isChecked():              # nur ein eigener Bereich steht im Zustand (alte Projekte unverändert)
            self.st.update(em_auto=False, elo=self.sp_elo.value(), ehi=self.sp_ehi.value())
        elif "em_auto" in self.st:
            self.st["em_auto"] = True
        self.tau.collect()

    def ex_note(self):
        """Hinweis zu λex: fehlt sie, oder steht noch die frühere Vorgabe 350 nm da, die keine Datei nennt?"""
        st = self.st
        if not st.get("em_file"):
            return ""
        if not st["ex"]:
            return T("fl_ex_missing")
        s = self.sample(st["em_file"], st["em_sample"])
        return T("fl_ex_preset") if SAID.is_preset(st, "ex", 350.0) and not (s and s.get("ex") == 350.0) else ""

    def confirm_ex(self):
        """Die frühere Vorgabe stimmt: ab jetzt eine Angabe des Nutzers."""
        self.st["ex_named"] = True
        self.timer.start()

    def em_window(self):
        """Eigener Emissionsbereich (von, bis) oder None = ganzes Spektrum: dort liegt λem, dort ist das Maximum 1."""
        if self.st.get("em_auto", True):
            return None
        a, b = float(self.st.get("elo", 400.0)), float(self.st.get("ehi", 700.0))
        return min(a, b), max(a, b)

    def scatter_note(self, x, y, pe):
        """Liegt λem am Streulicht (λex, zweite Ordnung 2·λex), Hinweis mit der höchsten Bande daneben – sonst „“. Der
        Wert bleibt: ob dort Streulicht oder eine Bande liegt, entscheidet der Nutzer (Bereich, Ausblenden)."""
        ex = float(self.st["ex"])
        tol = SCATTER_NM + (3 if self.st["mask"] else 0)  # ausgeblendet bleibt die Flanke am Rand der Lücke
        what = scatter_at(pe, ex, tol)
        if not what:
            return ""
        x, y = np.asarray(x, float), np.asarray(y, float)
        o = np.argsort(x)
        x, y = x[o], y[o]
        out = np.array([scatter_at(v, ex, tol) == "" for v in x]) & np.isfinite(y)
        msg = T("fl_scatter", lam=core.fmt_lam(pe), what=what, ex=ex)
        if out.any():
            i = int(np.argmax(np.where(out, y, -np.inf)))
            if 0 < i < len(x) - 1 and out[i - 1] and out[i + 1] and y[i] > 0:   # Bande, nicht die Flanke des Streulichts
                msg += " " + T("fl_scatter_other", lam=core.fmt_lam(float(x[i])))
        return msg

    def si_caption(self, name):
        """Vergleich Absorption/Emission wie in der SI üblich: „Normalized UV-Vis absorption (blue) and fluorescence
        emission spectra (red; λex = 350 nm) of X in THF, measured in 1 cm quartz cuvettes.“ Farben aus dem Bild,
        Küvette aus dem Feld (leer = 1 cm, übliche Fluoreszenzküvette)."""
        from elucida.si.lines import chem_html
        st = self.st
        n = "<b>" + html.escape(name) + "</b>"
        ab, em = bool(st.get("abs_file")), bool(st.get("em_file")) and not getattr(self, "_em_gone", False)
        ex = f"<i>λ</i><sub>ex</sub> = {st['ex']:g} nm" if st["ex"] else ""
        if ab and em:
            h = (f"Normalized UV-Vis absorption ({color_name(st['c_abs'])}) and fluorescence emission spectra "
                 f"({color_name(st['c_em'])}" + (f"; {ex}" if ex else "") + f") of {n}")
        elif em:
            h = "Normalized fluorescence emission spectrum" + (f" ({ex})" if ex else "") + f" of {n}"
        else:
            h = f"Normalized UV-Vis absorption spectrum of {n}"
        if st.get("exc_file") and self.sample(st["exc_file"], st.get("exc_sample")) is not None:
            det = f"; <i>λ</i><sub>em</sub> = {st['exc_det']:.0f} nm" if st.get("exc_det") else ""
            h = h.replace(f" of {n}", f" and excitation spectrum ({color_name(st['c_exc'])}{det}) of {n}", 1)
        if st.get("cap_solvent"):
            h += " in " + chem_html(st["cap_solvent"])
        if st.get("cap_conc"):
            h += f" ({chem_html(st['cap_conc'])})"
        cuv = (st.get("cap_cuvette") or "1 cm").strip()
        h += ", measured in " + chem_html(cuv) + " quartz cuvettes."
        cut = getattr(self, "_abs_cut", None) if ab else None
        if cut:                                          # außerhalb des Bereichs ist die Absorption höher als 1
            h += f" The absorption spectrum is normalized to its maximum between {cut[0]:.0f} and {cut[1]:.0f} nm."
        win = self.em_window() if em else None
        if win:
            h += f" The emission spectrum is normalized to its maximum between {win[0]:.0f} and {win[1]:.0f} nm."
        if em and getattr(self, "_masked", None):
            h += (" Scattered light is omitted from the emission spectrum (" + " and ".join(f"{c:g}" for c in self._masked)
                  + f" ± {SCATTER_NM:g} nm).")
        if st.get("esd_file"):
            sh = st.get("esd_shift", 0.0)
            h += (" Dashed: calculated vibronic emission spectrum"
                  + (f", shifted by {sh:+.2f} eV".replace("-", "−") if sh else "") + ".")
        return h + energy_draw.caption(self.axes_own())

    def kpis(self):
        i = getattr(self, "info", None) or {}
        out = [("λem", f"{core.fmt_lam(i['lam_em'])} nm")] if i.get("lam_em") else []
        tau, kind = self.tau.tau_used()
        if tau:                                          # Lebensdauer wichtiger als die Stokes-Verschiebung
            out.append(({"amp": "τ_amp", "int": "τ_int"}.get(kind, "τ"),            # Einheit wie die Tabellen (µs ab 1000 ns)
                        f"{self.tau.fmt_tau(tau, self.tau.us())} {self.tau.tau_unit()}"))
        elif i.get("stokes_cm") is not None:
            out.append(("Stokes", f"{fmt_stokes(i['stokes_cm'])} cm⁻¹"))
        return out

    def show_caption(self):
        """Reiter SI-Text: dazu die Unterschrift der Abklingkurve (zweite Abbildung im SI-Export)."""
        super().show_caption()
        if getattr(self, "lbl_cap", None) is not None and self.tau.res is not None:
            name = (getattr(self.main, "compound", None) or {}).get("name") or "X"
            first = getattr(self.lbl_cap, "_plain", "") if self.F is not None else ""
            self.lbl_cap.setText((first + "<br><br>" if first else "") + "<b>Figure Sn</b>: " + self.tau.caption(name))

    def show_info(self, pa, pe, a_ex):
        """Kennwerte unter den Daten: λabs, λem, Stokes-Verschiebung, A(λex) mit Innenfilter-Hinweis."""
        self.info = {"lam_abs": pa, "lam_em": pe, "a_ex": a_ex,
                     "stokes_cm": stokes_cm(pa, pe), "stokes_nm": (pe - pa) if pa and pe else None}
        lines, warn = [], False
        if getattr(self, "_scatter", ""):
            lines.append(self._scatter)
            warn = True
        if self.info["stokes_cm"] is not None:
            lines.append(T("fl_stokes", cm=fmt_stokes(self.info["stokes_cm"]), nm=self.info["stokes_nm"]))
        if a_ex is not None:
            lines.append(T("fl_a_ex", ex=self.st["ex"], a=a_ex))
            if a_ex > INNER_FILTER_A:
                lines.append(T("fl_inner_filter", lim=INNER_FILTER_A))
                warn = True
        if hasattr(self, "lbl_info"):
            self.lbl_info.setText("  ·  ".join(lines))
            self.lbl_info.setStyleSheet(STYLE.WARN_CSS if warn else HINT_CSS)

    def figure_spec(self):
        self._abs_cut, self._masked = None, []           # für die Unterschrift: was die Abbildung wirklich tut
        self.info, self._scatter, self._em_gone = {}, "", False   # _em_gone: nichts im eigenen Emissionsbereich
        spec = self.spectra_spec()
        self.tau.update()                                # Lebensdauer: nach den Spektren (Kennwerte brauchen λ)
        return spec

    def si_figure(self, out_dir, name):
        return super().si_figure(out_dir, name) + self.tau.si_figures(out_dir, name)

    def copy_pages(self):
        return [(self.tau.stack.parentWidget(), self.tau.copy_figure)]

    def export_to(self, base: Path):
        if self.F is None and self.tau.res is not None:   # nur Abklingkurve: kein Spektrenbild
            return self.tau.export_to(Path(base).resolve())
        return super().export_to(base) + self.tau.export_to(Path(base).resolve())

    def methods_text(self, marked=False):
        return self.tau.methods_text(marked=marked)

    def spectra_spec(self):
        st = self.st
        a = self.sample(st["abs_file"], st["abs_sample"]) if st["abs_file"] else None
        em = self.sample(st["em_file"], st["em_sample"]) if st["em_file"] else None
        exc = self.sample(st["exc_file"], st["exc_sample"]) if st.get("exc_file") else None
        esd = self.esd_curve()
        if a is None and em is None and esd is None and exc is None:
            return None
        cfg = self.base_cfg()
        curves, labels = [], []
        pa = pe = a_ex = None
        if a is not None:
            ya = X.normalize(a["x"], a["y"], st["alo"], st["ahi"])
            if ya is None:
                self.add_note(T("ov_no_signal", name=a["name"], lo=st["alo"], hi=st["ahi"]))
                a = None
        if a is not None:
            curves.append({"x": a["x"], "y": ya, "color": st["c_abs"], "label": None, "uid": "abs", "hover_name": T("cp_abs"),
                           "raw": np.asarray(a["y"], float), "raw_q": "A", "how": "" if ya is a["y"] else T("cp_h_norm")})
            pa = X.peak_in(a["x"], ya, st["alo"], st["ahi"])
            if float(np.nanmax(ya)) > 1.005:
                self._abs_cut = sorted((st["alo"], st["ahi"]))
            xa = np.asarray(a["x"], float)
            if xa.min() <= st["ex"] <= xa.max():         # Rohabsorbanz bei λex (vor dem Normieren)
                o = np.argsort(xa)
                a_ex = float(np.interp(st["ex"], xa[o], np.asarray(a["y"], float)[o]))
            if pa:
                txt = f"λ$_{{\\mathrm{{abs}}}}$ =  {core.fmt_lam(pa)} nm"      # λ und ε wie die Kennwerte (kaufmännisch)
                eps = parse_num(st["eps"])
                if eps:
                    txt += f"\nε =  {core.round_half_up(eps):.0f} cm$^{{-1}}$ M$^{{-1}}$"
                labels.append({"key": "label_abs", "text": txt, "lam": pa, "near": True})
        if em is not None:
            y = em["y"].astype(float).copy()
            if st["mask"]:
                for c in (st["ex"], 2 * st["ex"]) if st["ex"] else ():
                    hit = np.abs(em["x"] - c) <= SCATTER_NM
                    y[hit] = np.nan
                    self._masked += [c] if hit.any() else []
            win = self.em_window()
            e_lo, e_hi = win or (float(np.nanmin(em["x"])), float(np.nanmax(em["x"])))
            ye = X.normalize(em["x"], y, e_lo, e_hi)
            if ye is None and win:
                self.add_note(T("ov_no_signal", name=em["name"], lo=e_lo, hi=e_hi))
                em, self._em_gone = None, True
            elif ye is None:
                ye = y
        if em is not None:
            curves.append({"x": em["x"], "y": ye, "color": st["c_em"], "label": None, "role": "em", "uid": "em", "hover_name": T("cp_em"),
                           "raw": np.asarray(em["y"], float), "how": T("cp_h_norm")})
            pe = X.peak_in(em["x"], ye, e_lo, e_hi)
            if pe:
                self._scatter = self.scatter_note(em["x"], ye, pe)
                if self._scatter:
                    self.add_note(self._scatter)
                txt = f"λ$_{{\\mathrm{{em}}}}$ =  {core.fmt_lam(pe)} nm"
                if st.get("stokes_label") and pa:
                    txt += f"\nΔ$\\tilde{{\\nu}}$ =  {fmt_stokes(stokes_cm(pa, pe))} cm$^{{-1}}$"
                labels.append({"key": "label_em", "text": txt, "lam": pe, "near": True})
        if exc is not None:                              # Anregungsspektrum: auf 1 normiert, strichpunktiert
            yx = X.normalize(exc["x"], exc["y"], float(np.nanmin(exc["x"])), float(np.nanmax(exc["x"])))
            curves.append({"x": exc["x"], "y": exc["y"] if yx is None else yx, "color": st["c_exc"], "label": None,
                           "ls": "-.", "uid": "exc", "hover_name": T("cp_exc"), "raw": np.asarray(exc["y"], float), "how": T("cp_h_norm") if yx is not None else ""})
        self.show_info(pa, pe, a_ex)
        if em is not None and self.ex_note():
            self.add_note(self.ex_note())
        if esd is not None:                              # gestrichelt in der Emissionsfarbe; x-Bereich nach Messung
            band = esd[0][esd[1] > 0.01]
            curves.append({"x": esd[0], "y": esd[1], "color": st["c_em"], "label": None, "ls": "--", "uid": "esd", "hover_name": "ESD",
                           "how": T("cp_h_calc") + ", " + T("cp_h_norm"),
                           "_xr": np.array([band.min(), band.max()]) if band.size else esd[0]})
        if not curves:                                   # nichts im gewählten Bereich (Hinweis steht schon da)
            return None
        xs = np.concatenate([c["x"] for c in curves if "_xr" not in c] or [c["_xr"] for c in curves])
        cfg["xlim"] = [float(xs.min()), float(xs.max())] if st["x_auto"] else [st["x_min"], st["x_max"]]
        cfg["ylim"] = [0, st["ymax"] if st["ymax"] > 0 else 1.2]
        cfg["ylabel"] = "normalized intensity [arb. u.]"
        imgs = []
        if PRJ.has_structure(st.get("structure")):
            imgs.append({"file": st["structure"], "id": "struktur", "width": self.struct_width(st["structure"], cfg) / 100,
                         "prefer": "top", "air": self.STRUCT_AIR, "_asset": self.structure_asset(st["structure"])})
        day = self.photo_asset(st["photo_day"], st["bg_day"]) if st.get("photo_day") else None
        uv = self.photo_asset(st["photo_uv"], st["bg_uv"]) if st.get("photo_uv") else None
        self._size_scale = {"image_fotos": 1.0 if day and uv else 3.0}   # photo_w gilt für beide Fotos mit Pfeil
        if day and uv:
            pair, photo = X.compose_photo_pair(day["rgba"], uv["rgba"], f"{st['ex']:g} nm" if st["ex"] else "")
            imgs.append({"file": "pair", "id": "fotos", "width": st.get("photo_w", 30) / 100, "prefer": "bottom-right",
                         "_asset": {"rgba": pair, "pdf": None, "clip": None, "photo": photo}})
        elif day or uv:
            one = day or uv
            imgs.append({"file": "photo", "id": "fotos", "width": st.get("photo_w", 30) / 300, "prefer": "bottom-right",
                         "_asset": {"rgba": one["rgba"], "pdf": None, "clip": None, "photo": True}})
        cfg["images"] = imgs
        return cfg, curves, labels, []
