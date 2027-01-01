"""
elucida/app/main_window.py - Grafische Oberfläche der UV-Vis-Auswertung (Windows / macOS / Linux).

Start:      python Elucida.py   (oder python -m elucida)
Selbsttest: python Elucida.py --selftest AUSGABEORDNER [--selftest-isnet]
"""
from __future__ import annotations
import elucida

import contextlib
import importlib
import copy
import json
import os
import shutil
import sys
import html
import re
import traceback
import tempfile
import time
import logging
import locale
from pathlib import Path

from elucida import APP_NAME, APP_VERSION, ROOT  # noqa: F401  (Versionsnummer nur in elucida/__init__.py)
OLD_APP_NAMES = ("Spectravolt", "UVVisTool")   # 1.16–1.25 bzw. bis 1.15: Einstellungen beim ersten Start übernehmen
SI_PARTS = ("char", "nmr", "figs", "methods", "xray", "dft")   # Teile des SI-Exports (Auswahl im Dialog)
WELCOME_FILTERS = ("all", "recent", "incomplete", "sample")   # Verbindungsliste des Startbildschirms (FB-2)
SI_FILES = "both"         # SI als Word-Datei („docx“), „pdf“ oder beides, solange der Nutzer nichts gewählt hat
SETTINGS_FILE = None      # Selbsttest: eigene INI-Datei statt der echten Benutzereinstellungen

if "--selftest" in sys.argv:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402
import shiboken6  # noqa: E402
import yaml  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("QtAgg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_agg import FigureCanvasAgg  # noqa: E402
from elucida.app.canvas_theme import register as register_canvas
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg  # noqa: E402
from matplotlib.figure import Figure as MplFigure  # noqa: E402
from PySide6.QtCore import QEvent, QFileSystemWatcher, QObject, QSettings, QSize, Qt, QThread, QTimer, Signal  # noqa: E402
from PySide6.QtCore import QEventLoop, QProcess, QProcessEnvironment, QUrl  # noqa: E402
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QIcon, QImage,  # noqa: E402
                           QGuiApplication, QKeyEvent, QKeySequence, QPixmap, QTextCursor)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QComboBox,  # noqa: E402
                               QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog,
                               QFrame, QGroupBox, QHBoxLayout, QInputDialog,
                               QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QPlainTextEdit, QProgressDialog, QPushButton, QScrollArea, QSizePolicy,
                               QSpinBox, QSplitter, QStackedWidget, QStatusBar, QTableWidget, QTableWidgetItem, QTextBrowser,
                               QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget)

from elucida.core import uvvis as core  # noqa: E402
from elucida.core import images as IMG  # noqa: E402
from elucida.core import gpu3d as GPU  # noqa: E402
from elucida.app.i18n import T, get_lang, set_lang  # noqa: E402
from elucida.tabs import base as TABS  # noqa: E402
from elucida.tabs import curve_pick as CURVES  # noqa: E402
from elucida.app import export_run as EXPRUN
from elucida.app import pace as PACE
from elucida.app import warm as WARM
from elucida.app import panel as PANEL  # noqa: E402
from elucida.app import places as PLACES  # noqa: E402
from elucida.app import curve_colors as CCOL  # noqa: E402
from elucida.app import jobs as JOBS  # noqa: E402
from elucida.app import project as PRJ  # noqa: E402
from elucida.app import removal as RM  # noqa: E402
from elucida.app import update as UPD  # noqa: E402
from elucida.app import update_ui as UPDUI  # noqa: E402
from elucida.core import color as COLOR  # noqa: E402
from elucida.tabs import compound as COMP  # noqa: E402
from elucida.tabs import export as EXPORTTAB  # noqa: E402
from elucida.tabs import ir_ea as IRMS  # noqa: E402
from elucida.si import flow as FLOW  # noqa: E402
from elucida.si import lines as SI  # noqa: E402
from elucida.si import presets as PRE  # noqa: E402
from elucida.app import si_doc as SIDOC  # noqa: E402
from elucida.app import style as STYLE  # noqa: E402
from elucida.app import macos as MAC  # noqa: E402
from elucida.app.style import HINT_CSS, align_forms, compact, make_form  # noqa: E402


class _Later:
    """Modul eines Tabs, geladen beim ersten Gebrauch: zusammen kosteten sie beim Start rund 0,2 s."""

    def __init__(self, name):
        self._name = "elucida.tabs." + name

    def __getattr__(self, k):
        return getattr(importlib.import_module(self._name), k)


TAB_MODULES = ("cv", "sec", "hcell", "hplc", "epr", "hrms", "xray", "dft", "other", "nmr", "synthesis", "uvkin")
DFT, HRMS, NMR, SECMOD, XRAY = (_Later(n) for n in ("dft", "hrms", "nmr", "sec", "xray"))

PREVIEW_DPI = 90
FIGSIZE = (8.0, 6.0)
EXTRAS_MS = 2500          # Pause nach dem letzten Speichern bis zu Vorschaubildern und Vergleichsstand (`save_extras`)


def resource_path(rel):
    base = Path(getattr(sys, "_MEIPASS", ROOT))
    return base / rel


def rgba_to_pixmap(arr, max_h=110):
    arr = np.ascontiguousarray(arr)
    h, w = arr.shape[:2]
    img = QImage(arr.data, w, h, 4 * w, QImage.Format_RGBA8888).copy()
    return QPixmap.fromImage(img).scaledToHeight(max_h, Qt.SmoothTransformation)


def parse_float(txt):
    txt = (txt or "").strip().replace(",", ".")
    if not txt:
        return None
    v = float(txt)
    if v <= 0:
        raise ValueError
    return v


class Task(QThread):
    """Funktion im Hintergrund ausführen (Freistellung, CDXML), GUI bleibt bedienbar."""
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except Exception as e:
            self.failed.emit(f"{type(e).__name__}: {e}")


class GuiDragger(core.Dragger):
    """Wie core.Dragger, meldet aber jede Änderung (Ziehen von Inset/Bild/Label, Mausrad)
    an die GUI, damit Vorschau, Serienwechsel und Export dasselbe Layout verwenden."""

    def __init__(self, F, on_change, on_menu=None, on_empty=None):
        self.on_change = on_change
        super().__init__(F, None)
        if on_menu is not None:                       # Rechtsklick auf ein Label: Menü nach den Release-Handlern
            self.on_label_menu = lambda key: QTimer.singleShot(0, lambda: on_menu(key))
        if on_empty is not None:                      # Rechtsklick auf eine freie Stelle: „Label hier einfügen“
            self.on_empty_menu = lambda xy: QTimer.singleShot(0, lambda: on_empty(xy))

    def _report(self, lay0):
        # erst nach allen anderen Release-Handlern auslesen (Label-Drag von matplotlib)
        QTimer.singleShot(0, lambda: self.on_change(self.moved(lay0)))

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


class TrimSpin(QDoubleSpinBox):
    """Zahlenfeld, das nur die nötigen Nachkommastellen zeigt (Nutzerwunsch: „c braucht nicht so viele“); die
    Genauigkeit der Eingabe bleibt (decimals)."""

    def textFromValue(self, value):
        return f"{value:.{self.decimals()}f}".rstrip("0").rstrip(".")


DEFAULT_GLOB = {"path_length": 1.0, "cutoff": 1.0, "min_points": 3, "bands": "",
                "baseline": "series", "bl_a": 1050.0, "bl_b": 1100.0, "ymax": 1.0,
                "r2": "legend", "show_err": False, "table": True,
                "size": "half_a4", "w_cm": 16.0, "h_cm": 11.0,
                "fmt_pdf": True, "fmt_svg": True, "fmt_png": True,
                "x_auto": True, "x_min": 200.0, "x_max": 1100.0,
                "bands_add": True, "shoulders": False, "show_excl": False, "inset": True,
                "mark_sh": False, "label_index": False, "conc_colors": False, "conc_legend": False, "min_r2": 0.98, "r2_digits": 2,
                "color_show": False, "color_d": 1.0,
                "band_pos": "raw"}                # Lage gefundener Banden (core/band_position); fehlt er: frühere Auswertung
# „Darstellung zurücksetzen“ im ε-Tab behält: Schichtdicke, Export und alles, was die Auswertung ändert (Cutoff, Banden,
# Basislinie, Fitgrenzen, R²-Stellen; der x-Bereich begrenzt die Peaksuche)
SERIES_DATA_KEYS = ("layout", "band_cutoff", "band_hidden", "label_over")   # hängen an den Banden der Messdaten (open_files)
EPS_RESET_KEEP = ("path_length", "size", "w_cm", "h_cm", "fmt_pdf", "fmt_svg", "fmt_png",
                  "cutoff", "min_points", "bands", "bands_add", "shoulders", "baseline", "bl_a", "bl_b",
                  "band_pos", "min_r2", "r2_digits", "x_auto", "x_min", "x_max",
                  "r2", "show_err", "label_index")   # welche Größe im Bild steht (R², ± σ, ε-Index)

UNITS = [("mM", "mM"), ("uM", "µM"), ("mg/mL", "mg mL⁻¹"), ("M", "M")]     # (Schlüssel, Anzeige)

UI_SCALES = (100, 110, 125, 150)   # Oberflächengröße in % (Entscheidung 173), je Rechner in QSettings, nie im Projekt


def ui_scale(settings):
    """Gespeicherte Oberflächengröße in % (unbekannte Werte = 100)."""
    try:
        v = int(settings.value("ui/scale", 100))
    except (TypeError, ValueError):
        return 100
    return v if v in UI_SCALES else 100


def apply_ui_scale(settings, env):
    """Oberflächengröße als QT_SCALE_FACTOR, vor QApplication (gilt ab Neustart); eine schon gesetzte Variable gewinnt.
    Selbsttest und Bildschirmfotos laufen nicht über main() und bleiben bei 100 %."""
    v = ui_scale(settings)
    if v != 100 and "QT_SCALE_FACTOR" not in env:
        env["QT_SCALE_FACTOR"] = str(v / 100)
    return v


_OWN_SCALE = False     # QT_SCALE_FACTOR kam von apply_ui_scale (main), nicht vom Nutzer: ein Neustart erbt sie nicht


def restart_command(project_dir=None, tab=None, frozen=None, executable=None, env=None, own_scale=None):
    """„Jetzt neu starten“: (Befehl, Umgebung) für ein neues Elucida mit derselben Verbindung und demselben Tab
    (Startargumente: Ordner der Verbindung, `--tab KEY`, siehe `parse_open_args`; Projektseite: Ordner des Projekts).
    Gebaut die App selbst (AppImage: die Datei $APPIMAGE, der eingehängte Ordner verschwindet mit diesem Prozess), sonst
    Python mit Elucida.py. Eine selbst gesetzte QT_SCALE_FACTOR erbt der neue Prozess nicht (die neue Größe gälte sonst
    nicht); PyInstaller: unabhängige neue Instanz (PYINSTALLER_RESET_ENVIRONMENT)."""
    env = dict(os.environ if env is None else env)
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    exe = executable or sys.executable
    cmd = [env.get("APPIMAGE") or exe] if frozen else [exe, str(elucida.ROOT / "Elucida.py")]
    if project_dir:
        cmd.append(str(project_dir))
        if tab:
            cmd += ["--tab", tab]
    if _OWN_SCALE if own_scale is None else own_scale:
        env.pop("QT_SCALE_FACTOR", None)
    if frozen:
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return cmd, env


def parse_open_args(argv):
    """Startargumente ohne Programm -> (erster Pfad oder None, Tab nach `--tab` oder None); andere Optionen zählen nicht
    (macOS hängt z. B. -psn_… an)."""
    path, tab, it = None, None, iter(argv)
    for a in it:
        if a == "--tab":
            tab = next(it, None)
        elif not a.startswith("-") and path is None:
            path = a
    return path, tab


def spawn_detached(cmd, env):
    """Neuen Prozess unabhängig von diesem starten (überlebt das Beenden). -> gestartet?"""
    p = QProcess()
    p.setProgram(cmd[0])
    p.setArguments(cmd[1:])
    pe = QProcessEnvironment()
    for k, v in env.items():
        pe.insert(k, v)
    p.setProcessEnvironment(pe)
    r = p.startDetached()                          # PySide 6.12: bool (Stub: (bool, pid))
    return bool(r[0] if isinstance(r, tuple) else r)


def migrate_settings(old, new):
    """Einstellungen des alten Programmnamens (zuletzt geöffnet, Sprache, Theme …) einmalig übernehmen,
    solange unter dem neuen Namen noch nichts gespeichert ist. Das Alte bleibt (Rückkehr zur alten Version)."""
    if new.allKeys() or not old.allKeys():
        return False
    for k in old.allKeys():
        new.setValue(k, old.value(k))
    new.sync()
    return True


class Section(QWidget):
    """Aufklappbarer Bereich für seltener gebrauchte Optionen. Weicht ein Wert vom Standard ab, steht
    „(geändert)“ im Titel – eingeklappte Einstellungen wirken sich sonst unbemerkt aus."""

    def __init__(self, title, key, settings):
        super().__init__()
        self.title, self.key, self.settings = title, key, settings
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.btn = QToolButton(checkable=True, autoRaise=True)
        self.btn.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn.setStyleSheet("QToolButton { border: none; padding: 2px 0; }")
        self.btn.setFont(QApplication.font())         # macOS: Werkzeugknöpfe sonst mit kleinerer Schrift
        self.body = QWidget()
        self.form = make_form(self.body)
        self.form.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.btn)
        lay.addWidget(self.body)
        self.btn.toggled.connect(self._toggled)
        self.btn.setChecked(settings.value(f"ui/section_{key}", False, type=bool))
        self._toggled(self.btn.isChecked())
        self.set_changed(False)

    def _toggled(self, on):
        self.btn.setArrowType(Qt.DownArrow if on else Qt.RightArrow)
        self.body.setVisible(on)
        self.settings.setValue(f"ui/section_{self.key}", on)

    def set_changed(self, changed):
        self.changed = changed
        self.btn.setText(f"{self.title} ({T('adv_changed')})" if changed else self.title)
        f = self.btn.font()
        f.setBold(changed)
        self.btn.setFont(f)


def compound_from_structure(p):
    """Formel und Molmasse aus einer CDXML (oder der gleichnamigen CDXML neben SVG/PDF/PNG)."""
    p = Path(p)
    src = p if p.suffix.lower() == ".cdxml" else p.with_suffix(".cdxml")
    if not src.exists() or not PRJ.cdxml_has_content(src):
        return {}
    try:
        from elucida.core import chem as CHEM
        c = CHEM.load_cdxml(src, render=False)
        # Molmasse überall mit 2 Nachkommastellen (Nutzerwunsch; nur die exakte Masse der HRMS hat mehr): gerundet
        # speichern, damit Rechnung, Feld, Methodentext und Excel dieselbe Zahl benutzen
        return {"formula": c.get("formula"), "mw": round(c["mw"], 2) if c.get("mw") else None}
    except Exception:
        logging.getLogger('elucida.drawing').exception('Could not calculate compound properties from CDXML')
        return {}



def fit_rect(g, avail, title=0):
    """Fensterrechteck (ohne Rahmen) so verkleinern/verschieben, dass es samt Titelleiste (`title` px) in `avail` liegt."""
    from PySide6.QtCore import QRect
    w, h = min(g.width(), avail.width()), min(g.height(), avail.height() - title)
    x = min(max(g.x(), avail.left()), avail.left() + avail.width() - w)
    y = min(max(g.y(), avail.top() + title), avail.top() + avail.height() - h)
    return QRect(x, y, w, h)


def _restore_in_place(cur, old):
    """`cur` wieder gleich `old` machen, ohne Dicts/Listen zu ersetzen: Tabs halten Verweise auf Einträge darin."""
    if isinstance(cur, dict):
        for k in [k for k in cur if k not in old]:
            del cur[k]
        for k, v in old.items():
            if k in cur and type(cur[k]) is type(v) and isinstance(v, (dict, list)):
                _restore_in_place(cur[k], v)
            elif k not in cur or cur[k] != v:
                cur[k] = v
    elif len(cur) == len(old):
        for i, v in enumerate(old):
            if type(cur[i]) is type(v) and isinstance(v, (dict, list)):
                _restore_in_place(cur[i], v)
            elif cur[i] != v:
                cur[i] = v
    else:
        cur[:] = old


class _EpsStyle:
    """ε-Tab für die Stilkarte (TextFormatCard erwartet .st und .timer eines Tabs): Linienfelder zeigen; Linien im
    Textformat, Farbrollen hat der ε-Tab keine (Farben je Messung in der Liste)."""

    def __init__(self, main):
        self.main = main

    @property
    def st(self):
        return self.main.glob

    @property
    def timer(self):
        return self.main.timer

def _drawn(name):
    def get(self):
        if self._eps_wait is not None:
            self.eps_drawn()
        return self.__dict__[name]
    return property(get, lambda self, value: self.__dict__.__setitem__(name, value))


class MainWindow(QMainWindow):
    log_signal = Signal(str)

    def __init__(self):
        # QApplication adopts the system's numeric locale. Native CDXML readers
        # expect decimal points; a German comma locale collapses RDKit coordinates
        # and makes its preview fail. Set this once before loading data/workers;
        # localized Qt widgets and Elucida's comma-aware input remain unchanged.
        # https://doc.qt.io/qt-6/qcoreapplication.html#locale-settings
        locale.setlocale(locale.LC_NUMERIC, 'C')
        super().__init__()
        self.settings = (QSettings(str(SETTINGS_FILE), QSettings.IniFormat) if SETTINGS_FILE
                         else QSettings(APP_NAME, APP_NAME))
        if not SETTINGS_FILE:
            for old in OLD_APP_NAMES:
                if migrate_settings(QSettings(old, old), self.settings):
                    break
        set_lang(self.settings.value("lang", "de"))
        SI.set_font(self.settings.value("si_font", "Arial"))
        self.csv_path = None
        self.groups, self.units = {}, {}
        self.samples, self.conc, self.csv_paths = [], {}, []          # Rohproben und Konzentrations-Overrides
        self._eps_held = {}            # beim Öffnen fehlende Dateien/Serien: unverändert weiter speichern
        self._eps_error = None         # (Datei, Ausnahme): gespeicherte Messdatei, die der Leser ablehnt
        self.series = {}               # je Serie: mw, structure, photo, bg, layout, assets
        self.current = None
        self._eps_wait = None          # Auswertung, deren Bild noch aussteht (`render`, `eps_drawn`)
        self.F = None
        self.dragger = None
        self.hover = None
        self._tasks = []
        self._loading = False
        self.glob = dict(DEFAULT_GLOB)
        self.extra_cache = {}
        self._skips = None                             # ausgelassene Teile eines laufenden Exports (skip_part)
        self._held = []                                # davon von einer Freigabe zurückgehalten (withheld=True)
        self.last_skips = []
        self.ov_state, self.fl_state, self.cv_state, self.sec_state, self.epr_state = {}, {}, {}, {}, {}
        self.hcell_state = {}  # leer
        self.hplc_state = {}
        self.irms_state = {}
        self.uvkin_state = {}
        self.hrms_state = {}
        self.xray_state = {}
        self.dft_state = {}
        self.other_state = {}
        self.export_state = {}                            # Tab „Export“: Formate aller Abbildungen (`fmt`)
        self.nmr_state = {}
        self.syn_state = {}
        self.compound = {}                  # Verbindung des Projekts: name, structure, formula, mw
        self.text_fmt = dict(core.TEXT_DEFAULTS)
        self.curve_colors = {}                         # Kurvenfarben der Verbindung (`CCOL`), leer = wie bisher
        self.tab_fmt = {}                                # eigenes Textformat je Tab (Schlüssel = STATE_KEY / epsilon)
        self._tab_key = "syn"                            # offener Tab (Name, nicht Position)
        self.project_dir = None
        self.publication_dir = None                      # Publikation (übergeordneter Ordner), falls bekannt
        self._undo, self._redo = [], []
        self._restoring = False
        self._saved_snap = None
        self._save_failed = None                         # letztes Speichern gescheitert: "error" oder "conflict"
        self._save_note = None                           # die bleibende Meldung dazu
        self._eps_fixes = {}                             # Lesefehler früherer Versionen in den ε-Daten: Art -> new/seen
        self._disk_seen = (None, None)                   # (Verbindung, Prüfsumme ihrer Projektdatei beim Öffnen)
        self.removal = RM.Removal(self)                  # Entfernen mit Dateien, rückgängig (app/removal.py)

        self.fig = MplFigure(figsize=FIGSIZE, dpi=PREVIEW_DPI)
        self.canvas = register_canvas(FigureCanvasQTAgg(self.fig))
        self.canvas.setFixedSize(int(FIGSIZE[0] * PREVIEW_DPI), int(FIGSIZE[1] * PREVIEW_DPI))
        self.timer = PACE.RenderTimer(self, 400)
        self.timer.timeout.connect(self.render)
        self.autosave_timer = QTimer(self, singleShot=True, interval=800)
        self.autosave_timer.timeout.connect(lambda: self.autosave(later=True))
        self.extras_timer = QTimer(self, singleShot=True, interval=EXTRAS_MS)     # Vorschaubilder und Vergleichsstand nach dem
        self.extras_timer.timeout.connect(lambda: self.save_extras(step=True))    # Speichern, in einer Pause (`save_extras`)
        self._extras = None
        # ChemDraw: Struktur/Schema der Verbindung überwachen; gespeichert -> automatisch übernehmen
        self.cd_watch = QFileSystemWatcher(self)
        self.cd_watch.fileChanged.connect(self._cd_changed)
        self._cd_kinds = {}                              # Pfad -> "structure" | "scheme"
        self._fresh_draw = {}                            # nach „Tab leeren“: leere CDXML statt der Vorlage zum Zeichnen
        self._cd_pending = set()
        self._drawn, self._taken = {}, None              # je Strukturdatei: Formel/Molmasse der Zeichnung; zuletzt übernommen
        self.cd_timer = QTimer(self, singleShot=True, interval=800)   # ChemDraw schreibt in mehreren Schritten
        self.cd_timer.timeout.connect(self._cd_apply_pending)

        # Meldungen als Einblendung unten über dem Fenster statt Statusleiste: die Leiste bliebe nach der ersten
        # Meldung als leerer Streifen unter den Fußleisten stehen (Knöpfe nicht mittig), Ein-/Ausblenden ließe die
        # Abbildung bei jedem Autosave springen
        self._status = QStatusBar()                      # nur Nachrichtenträger (showMessage mit Zeitlimit), unsichtbar
        self._toast = QLabel(self, objectName="toast", alignment=Qt.AlignCenter)
        self._toast.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._toast.hide()
        self._toast.linkActivated.connect(self._notice_clicked)
        self._toast.installEventFilter(self)             # unter der Maus oder mit Fokus läuft die Zeit nicht ab
        self._notice_back, self._failed, self._silent = None, False, False   # Fokus davor (F6); Fehler; ohne Ansage
        self._notice, self.last_notice = None, None       # Einblendung mit Klick-Zielen (notify)
        self.warmer = WARM.TabWarmer(self)
        self.job_bar = JOBS.JobBar(self)                  # große Dateien im Hintergrund: Fortschritt und „Abbrechen“
        self._notice_timer = QTimer(self, singleShot=True)
        self._notice_timer.timeout.connect(self._notice_done)
        self._marked_tabs, self._views = {}, {}           # Punkt am Tab-Knopf (Tab -> Verbindung); Ansicht je Tab
        self._status.messageChanged.connect(self._status_changed)
        self.log_signal.connect(self._append_log)
        core.LOG = IMG.LOG = GPU.LOG = lambda m="": self.log_signal.emit(str(m))
        GPU.configure(self.settings)                     # 3D über die Grafikkarte: Einstellung, Absturzmarker
        self.apply_theme()
        self._hints = QGuiApplication.styleHints()
        self._hints.colorSchemeChanged.connect(self._system_scheme_changed)
        self._hints.accessibility().contrastPreferenceChanged.connect(self._system_scheme_changed)
        self._mac_title = MAC.enabled()
        MAC.prepare(self)                                # macOS: keine Titelleiste, Ampelknöpfe auf der Werkzeugleiste
        self._title_h = None                             # Höhe der Titelleiste (px) nach dem ersten Anzeigen
        self.windowTitleChanged.connect(lambda _: QTimer.singleShot(0, self._hide_native_title))
        self.build_ui()
        self.setAcceptDrops(True)
        QTimer.singleShot(0, self._init_undo)
        self.updates = UPDUI.UpdateFlow(self, IMG.app_data_dir())
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(3000, lambda: self.check_updates(manual=False))
        geo = self.settings.value("geometry")
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1320, 900)
        self._fit_to_screen()

    def _fit_to_screen(self):
        """Startfenster ganz auf dem Bildschirm: gespeicherte Lage einer anderen Skalierung lag bei 150 % mit der
        Titelleiste über dem oberen Rand (Windows-Bericht 2). Nicht offscreen (dort 800 × 800: Selbsttest/Screenshots)."""
        if QGuiApplication.platformName() == "offscreen" or self.windowState() & (Qt.WindowMaximized | Qt.WindowFullScreen):
            return
        scr = QGuiApplication.screenAt(self.geometry().center()) or QGuiApplication.primaryScreen()
        if scr is None:
            return
        from PySide6.QtWidgets import QStyle
        # vor dem Anzeigen gehört der Rahmen nicht zu geometry(): Titelleiste als Abstand oben einrechnen
        r = fit_rect(self.geometry(), scr.availableGeometry(), self.style().pixelMetric(QStyle.PM_TitleBarHeight))
        if r != self.geometry():
            self.setGeometry(r)

    # ------------------------------------------------------------------ UI
    def build_ui(self):
        if not self.save_drawings():
            return
        TABS.PLAIN_BARS = not PANEL.enabled(self.settings)
        # Ansicht, die nur in den Widgets lebt (Reiter rechts, Bildlauf links), über Sprach-/Designwechsel behalten
        self._views, eps_view, path_view = self.__dict__.pop("_captured", None) or self._capture_views()
        old_pub = self.__dict__.get('pub_page')
        old_path = old_pub.path_workspace.item.copy() if old_pub and old_pub.path_workspace else None
        cp_ = old_pub.compare_page if old_pub else None       # offener Vergleich: nach dem Neuaufbau wieder öffnen
        old_cmp = cp_.item["uid"] if cp_ is not None and cp_.opened and cp_.item is not None else None
        if old_cmp:
            cp_.save()
        old_pub_tab = old_pub.project_tabs.currentIndex() if old_pub else self.__dict__.get("_pub_tab", 0)
        # nach switch_theme verworfene Seite: wäre dem offenen Projekt gefolgt (set_publication)
        old_pdir = old_pub.pdir if old_pub else self.publication_dir if self.__dict__.pop("_pub_tab", None) is not None else None
        if old_pub and not old_pub.close_path(): return
        self.update_title()
        self._fields_new = True                            # bis `apply_globals` (siehe `collect_globals`)
        mb = self.menuBar()
        mb.clear()
        m = mb.addMenu(T("menu_file"))
        act_new = QAction(STYLE.icon("new"), T("act_new_project"), self, shortcut=QKeySequence.New,
                          triggered=self.new_project)
        act_open_prj = QAction(STYLE.icon("open"), T("act_open_project"), self, shortcut=QKeySequence.Open,
                               triggered=self.open_project_dialog)
        act_save = QAction(STYLE.icon("save"), T("act_save_project"), self, shortcut=QKeySequence.Save,
                           triggered=self.save_project)
        m.addAction(act_new)
        m.addAction(act_open_prj)
        m.addAction(QAction(T("act_new_publication"), self, triggered=self.new_publication))
        m.addAction(QAction(T("fi_act_folder"), self, toolTip=T("fi_act_new_tip"), triggered=lambda: self.folder_import()))
        self.act_files = QAction(T("fi_act_files"), self, toolTip=T("fi_act_files_tip"), triggered=lambda: self.folder_import(files=True))
        self.act_files.setEnabled(bool(self.project_dir))
        m.addAction(self.act_files)
        self.act_to_pub = QAction(T("act_to_publication"), self, shortcut=QKeySequence("Ctrl+Shift+P"),
                                  triggered=self.go_publication)
        self.act_home = QAction(T("act_to_overview"), self, shortcut=QKeySequence("Ctrl+Shift+H"),
                                triggered=self.go_home)
        self.act_home.setEnabled(bool(self.project_dir or self.publication_dir))
        m.addAction(self.act_home)
        self.act_to_pub.setEnabled(bool(self.publication_dir and self.project_dir))
        m.addAction(self.act_to_pub)
        self.recent_menu = m.addMenu(T("act_recent"))
        self.fill_recent_menu()
        m.addAction(act_save)
        m.addAction(QAction(T("act_save_copy"), self, shortcut=QKeySequence("Ctrl+Shift+S"),
                            triggered=self.save_project_copy))
        self.act_folder = QAction(STYLE.icon("reveal"), T("act_show_folder"), self, triggered=self.show_project_folder)
        self.act_folder.setEnabled(bool(self.project_dir))
        m.addAction(self.act_folder)
        m.addSeparator()
        # nur für den Tab UV-Vis (ε): eigenes Untermenü, damit klar ist, wofür die Befehle gelten
        m_eps = m.addMenu(T("menu_eps"))
        m_eps.addAction(QAction(T("act_open"), self, shortcut=QKeySequence("Ctrl+Shift+O"), triggered=self.choose_csv))
        m_eps.addAction(QAction(T("act_conc"), self, triggered=self.edit_concentrations))
        m_eps.addAction(QAction(T("act_restart"), self, triggered=self.restart_file))
        self._menu_eps = m_eps.menuAction()             # sichtbar nur im Tab UV-Vis (ε): _sync_eps_menu
        m.addSeparator()
        act_export = QAction(STYLE.icon("export"), T("act_export"), self, shortcut="Ctrl+E",
                             triggered=self.export_open)
        m.addAction(act_export)
        self.act_export = act_export                 # Sichtbarkeit je Ebene: _update_crumbs (Projektseite: nichts Falsches)
        self.act_export_si = QAction(T("act_export_si"), self, triggered=self.export_si_dialog)
        self.act_datapack = QAction(T("act_datapack"), self, triggered=self.export_datapack)
        m.addAction(self.act_export_si)
        m.addAction(self.act_datapack)
        m.addSeparator()
        m.addAction(QAction(T("act_quit"), self, shortcut=QKeySequence.Quit, triggered=self.close))
        me = mb.addMenu(T("menu_edit"))
        me.addAction(QAction(T("act_search"), self, shortcut=QKeySequence.Find, triggered=self.focus_search))
        self.act_undo = QAction(STYLE.icon("undo"), T("act_undo"), self, triggered=self.undo)
        self.act_undo.setShortcuts([QKeySequence.Undo])
        self.act_redo = QAction(STYLE.icon("redo"), T("act_redo"), self, triggered=self.redo)
        self.act_redo.setShortcuts([QKeySequence.Redo, QKeySequence("Ctrl+Shift+Z")])
        me.addAction(self.act_undo)
        me.addAction(self.act_redo)
        me.addAction(QAction(T("act_to_notice"), self, shortcut=QKeySequence(Qt.Key_F6), triggered=self.focus_notice))
        me.addSeparator()                               # macOS: ⌘⇧C (der Zeichner nutzt nur Umschalt+C)
        me.addAction(QAction(T("act_copy_figure"), self, shortcut=QKeySequence("Ctrl+Shift+C"),
                             triggered=self.copy_figure))
        self._update_undo_actions()
        # Werkzeugleiste: Projekt, Rückgängig/Wiederholen (dieselben Aktionen wie im Menü; Exportieren steht
        # in jedem Tab unten fest sichtbar)
        if getattr(self, "toolbar", None):
            self.toolbar.setParent(None)                # sofort lösen, gelöscht wird später
            self.toolbar.deleteLater()
        self.toolbar = QToolBar(T("toolbar"))           # im Layout neben der Seitenleiste (die reicht bis zum Fensterrand)
        self.toolbar.setObjectName("mainToolbar")
        self.toolbar.setMovable(False)
        self.toolbar.setIconSize(QSize(18, 18))
        if self._mac_title:                              # Platz für die Ampelknöpfe, freie Stellen ziehen das Fenster
            inset = QWidget(objectName="titleInset")
            inset.setFixedWidth(MAC.INSET)
            self._title_inset = self.toolbar.addWidget(inset)      # QAction: sie steuert die Sichtbarkeit
            self.toolbar.installEventFilter(MAC.TitleDrag(self))
            self._fit_title_bar()
        # Eine Leiste für alles: Übersicht/Projekt = Suche, Ansicht, Öffnen, Neu (welcome_page); Verbindung/Pfad = Pfadleiste
        # (nav_bar) links, Bearbeiten rechts. Sichtbarkeit: _update_crumbs
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._tb_left = self.toolbar.addWidget(spacer)
        self._tb_edit = []
        for act in (self.act_undo, self.act_redo, self.act_folder):
            keys = act.shortcut().toString(QKeySequence.NativeText)
            act.setToolTip(f"{act.text().rstrip('…')} ({keys})" if keys else act.text())
            tb = QToolButton(iconSize=QSize(18, 18))        # eigene Knöpfe: ausgeblendet bleibt das Tastenkürzel im Menü aktiv
            tb.setDefaultAction(act)
            if act is self.act_folder:                     # Klick: Ordner der Verbindung, Pfeil: gleich der richtige Unterordner
                m_ = QMenu(tb)
                m_.setToolTipsVisible(True)
                m_.aboutToShow.connect(lambda m_=m_: PLACES.fill_menu(m_, self))
                tb.setMenu(m_)
                tb.setPopupMode(QToolButton.MenuButtonPopup)
                self.btn_folder = tb
            self._tb_edit.append(self.toolbar.addWidget(tb))
        # Erscheinungsbild umschalten (Nutzerwunsch): Symbol = aktueller Zustand (Mond dunkel, Sonne hell)
        dark = STYLE._mode == "dark"
        self.act_theme = QAction(STYLE.icon("moon" if dark else "sun"), T("theme_now_dark" if dark else "theme_now_light"),
                                 self, triggered=lambda: self.switch_theme("light" if STYLE._mode == "dark" else "dark"))
        tb = QToolButton(iconSize=QSize(18, 18))
        tb.setDefaultAction(self.act_theme)
        self._tb_theme = self.toolbar.addWidget(tb)     # auch bei offenem Reaktionspfad sichtbar (_update_crumbs)
        # Name des Dateimanagers je System (Finder, Explorer, sonst Standard-Dateimanager, z. B. Dolphin/Nautilus)
        fm = {"darwin": "fm_finder", "win32": "fm_explorer"}.get(sys.platform, "fm_linux")
        self.act_folder.setToolTip(T("act_show_folder_tip", fm=T(fm)))
        self._sep_compound = self.toolbar.addSeparator()   # Name und Summenformel stehen am Tab „Verbindung“ (NameTab)
        self.act_si = QAction(STYLE.icon("export"), T("act_si_short"), self, triggered=self.export_si_dialog)
        self.act_si.setToolTip(T("act_si_tip"))         # nicht mehr in der Leiste (Entscheidung 64ff.): Menü Datei
        mf = mb.addMenu(T("menu_format"))
        self.act_text_format = QAction(T("act_text_format"), self, triggered=self.edit_text_format)
        mf.addAction(self.act_text_format)
        CCOL.menu(self, mf)
        mt = mf.addMenu(T("menu_theme"))
        grp_t = QActionGroup(self)
        self.theme_actions = {}                       # Haken folgt switch_theme (Leiste, Seitenleiste)
        for code in ("system", "light", "dark", "contrast"):
            act = self.theme_actions[code] = QAction(T(f"theme_{code}"), self, checkable=True,
                                                     checked=self._theme_mode() == code)
            act.triggered.connect(lambda _=False, c=code: self.switch_theme(c))
            grp_t.addAction(act)
            mt.addAction(act)
        if elucida.drawing_enabled():
            canvas = mf.addMenu(T("draw_canvas"))
            group = QActionGroup(self)
            self.canvas_mode_actions = {}
            for code in ("system", "light", "dark"):
                a = QAction(T("draw_follow_theme") if code == "system" else T("theme_" + code), self,
                            checkable=True, checked=self.settings.value("ui/canvas", "system") == code)
                a.triggered.connect(lambda checked=False, c=code: self.set_canvas_mode(c))
                group.addAction(a)
                canvas.addAction(a)
                self.canvas_mode_actions[code] = a
            self.canvas_toggle = QAction(self, triggered=lambda: self.set_canvas_mode(
                "light" if self.canvas_is_dark() else "dark"))
            self.toolbar.addAction(self.canvas_toggle)
            tb = self.toolbar.widgetForAction(self.canvas_toggle)
            tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            tb.setFocusPolicy(Qt.TabFocus)
            self._sync_canvas_toggle()
        self.btn_export_top = None
        if PANEL.enabled(self.settings):                # ein Exportknopf für alle Ansichten statt einer Leiste unten in jedem Tab
            from elucida.app import export_popup as POP
            b_x = self.btn_export_top = QPushButton(STYLE.icon("export", "#FFFFFF"), T("btn_export"), objectName="barBtn")
            b_x.setProperty("accent", True)
            POP.setup(b_x, self, self.export_open)
            keep = b_x.sizePolicy()
            keep.setRetainSizeWhenHidden(True)          # im Tab „Export“ verborgen: die Knöpfe daneben springen nicht
            b_x.setSizePolicy(keep)
            gap = QWidget()
            gap.setFixedWidth(8)
            box = QWidget()                              # QToolBar zeigt ihre Widgets bei jedem Neuordnen wieder: verborgen wird darin
            QHBoxLayout(box).setContentsMargins(0, 0, 0, 0)
            box.layout().addWidget(b_x)
            self._act_export_top = [self.toolbar.addWidget(gap), self.toolbar.addWidget(box)]
        msc = mf.addMenu(T("menu_ui_scale"))
        grp_s = QActionGroup(self)
        for v in UI_SCALES:
            act = QAction(T("ui_scale_value", v=v), self, checkable=True, checked=ui_scale(self.settings) == v)
            act.triggered.connect(lambda _=False, v=v: self.set_ui_scale(v))
            grp_s.addAction(act)
            msc.addAction(act)
        msc.addSeparator()
        msc.addAction(QAction(T("ui_scale_note"), self, enabled=False))
        self.act_gpu = QAction(T("act_gpu"), self, checkable=True, checked=GPU.setting_on())
        self.act_gpu.setToolTip(T("act_gpu_tip"))
        self.act_gpu.toggled.connect(GPU.set_setting)
        mf.addAction(self.act_gpu)
        ml = mb.addMenu(T("menu_lang"))
        grp = QActionGroup(self)
        for code, name in (("de", "Deutsch"), ("en", "English")):
            act = QAction(name, self, checkable=True, checked=get_lang() == code)
            act.triggered.connect(lambda _=False, c=code: self.switch_lang(c))
            grp.addAction(act)
            ml.addAction(act)
        mh = mb.addMenu(T("menu_help"))
        mh.addAction(QAction(T("act_guide_tab"), self, shortcut=QKeySequence.HelpContents, triggered=self.show_tab_guide))
        mh.addAction(QAction(T("act_quickstart"), self, triggered=self.show_quickstart))
        mh.addAction(QAction(T("act_shortcuts"), self, triggered=self.show_shortcuts))
        mh.addAction(QAction(T("act_demo"), self, triggered=self.open_demo))
        mh.addAction(QAction(T("act_demo_pub"), self, triggered=self.open_demo_publication))
        mh.addSeparator()
        mh.addAction(QAction(T("act_log"), self, triggered=self.show_log))
        mh.addSeparator()
        mh.addAction(QAction(T("act_check_updates"), self, triggered=lambda: self.check_updates(manual=True)))
        act = QAction(T("act_auto_updates"), self, checkable=True, checked=self._auto_updates())
        act.toggled.connect(lambda on: self.settings.setValue("update_auto", on))
        mh.addAction(act)
        mh.addSeparator()
        mh.addAction(QAction(T("act_about"), self, triggered=lambda: QMessageBox.about(
            self, T("act_about"), T("about", v=APP_VERSION))))

        # ---- linke Spalte
        # Rahmen von außen nach innen bauen: jedes Umhängen poliert den ganzen Teilbaum neu (27000 Stilwechsel beim Start)
        shell, center, nav_page = QWidget(self), QStackedWidget(), QWidget()
        sh = QHBoxLayout(shell)
        sh.setContentsMargins(0, 0, 0, 0)
        sh.setSpacing(0)
        right_ = QVBoxLayout()
        right_.setContentsMargins(0, 0, 0, 0)
        right_.setSpacing(0)
        self.side = self.sidebar()                          # nur Übersicht und Projektseite; Tabs behalten die volle Breite
        sh.addWidget(self.side)
        sh.addLayout(right_, 1)
        right_.addWidget(center, 1)
        center.addWidget(nav_page)
        main_tabs = STYLE.LeanTabs()
        QVBoxLayout(nav_page).addWidget(main_tabs, 1)
        self.tab_parent = main_tabs.findChild(QStackedWidget)     # hier hinein bauen sich die Tabs (`FigureTab.__init__`)
        split = QSplitter(Qt.Horizontal)
        left_col, right = QWidget(), QWidget()
        split.addWidget(left_col)
        split.addWidget(right)
        cv = QVBoxLayout(left_col)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)
        lscroll = QScrollArea()
        cv.addWidget(lscroll, 1)
        left = QWidget()
        lscroll.setWidget(left)
        lv = QVBoxLayout(left)
        lv.setContentsMargins(STYLE.COL_PAD, STYLE.COL_PAD, 0, STYLE.COL_PAD)   # wie STYLE.tidy in den übrigen Tabs
        lv.setSpacing(10)

        forms = []
        g, body = STYLE.card(T("grp_data"))
        f = make_form(body)
        f.setContentsMargins(0, 0, 0, 0)
        forms.append(f)
        row = QHBoxLayout()
        self.btn_open = QPushButton(STYLE.icon("open"), T("act_open"))
        self.btn_open.clicked.connect(self.choose_csv)
        self.btn_open.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)      # natürliche Breite
        row.addWidget(self.btn_open)
        self.lbl_file = QLabel("")
        self.lbl_file.setWordWrap(True)
        row.addWidget(self.lbl_file, 1)
        self.btn_file_off = QPushButton(STYLE.icon("trash", lone=True), "")
        self.btn_file_off.setToolTip(T("rm_file_tip"))
        self.btn_file_off.clicked.connect(self._eps_file_menu)
        row.addWidget(self.btn_file_off)
        self._sync_files()
        f.addRow(row)
        self.cmb_series = QComboBox()
        self.fill_series_combo(self.groups)
        self.cmb_series.currentIndexChanged.connect(lambda _i: self.series_changed(self.cmb_series.currentData()))
        f.addRow(T("series"), self.cmb_series)
        self.lst_conc = STYLE.check_table((T("conc_col"), T("conc_col_unit"), T("conc_col_color")))
        self.lst_conc.setToolTip(T("conc_list_tip"))
        self.lst_conc.itemChanged.connect(self.conc_toggled)
        f.addRow(T("conc_list"), self.lst_conc)
        self.btn_conc_colors = QPushButton(T("conc_colors_reset"), objectName="ghost")   # nur mit eigenen Farben
        self.btn_conc_colors.clicked.connect(self.conc_colors_reset)
        f.addRow("", self.btn_conc_colors)
        # Konzentrationen eintragen (bis 2.7.1 ein Dialog; Nutzerwunsch: keine Popups): gilt sofort, sobald eine
        # Einheit gewählt ist. Klappt von selbst auf, wenn die Probennamen keine Konzentration nennen.
        self.sec_conc = Section(T("conc_title"), "conc", self.settings)
        fc = self.sec_conc.form
        forms.append(fc)
        self.lbl_conc_intro = STYLE.HintLabel("")
        self.lbl_conc_intro.setWordWrap(True)
        fc.addRow(self.lbl_conc_intro)
        self.cmb_unit = QComboBox()
        self.cmb_unit.addItem(T("unit_choose"), None)       # keine stille Vorbelegung (führte früher zu falschem ε)
        for key, label in UNITS:
            self.cmb_unit.addItem(label, key)
        self.cmb_unit.currentIndexChanged.connect(self.conc_unit_changed)
        fc.addRow(T("unit"), self.cmb_unit)
        self.tbl_conc = QTableWidget(0, 4)                  # Einheit je Zeile nur sichtbar, wenn die Serien abweichen
        self.tbl_conc.setHorizontalHeaderLabels([T("col_sample"), T("col_series"), T("col_conc"), T("unit")])
        self.tbl_conc.setColumnHidden(3, True)
        self.tbl_conc.verticalHeader().setVisible(False)
        self.tbl_conc.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl_conc.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.tbl_conc.itemChanged.connect(self.conc_apply)
        fc.addRow(self.tbl_conc)
        self.sp_dil_start = QDoubleSpinBox(decimals=4, minimum=0.0, maximum=1e6, value=0.0)
        fc.addRow(T("dil_start"), self.sp_dil_start)
        self.sp_dil_fac = QDoubleSpinBox(decimals=3, minimum=1.0, maximum=1000, value=2.0)
        fc.addRow(T("dil_factor"), self.sp_dil_fac)
        b = QPushButton(T("dil_fill"))
        b.setToolTip(T("dil_hint"))
        b.clicked.connect(self.conc_fill_dilution)
        fc.addRow(b)
        self.lbl_conc_warn = STYLE.HintLabel("")
        self.lbl_conc_warn.setStyleSheet(STYLE.WARN_CSS)
        fc.addRow(self.lbl_conc_warn)
        f.addRow(self.sec_conc)
        lv.addWidget(g)

        g, body = STYLE.card(T("grp_compound"))
        f = make_form(body)
        f.setContentsMargins(0, 0, 0, 0)
        forms.append(f)
        # Summenformel und Molmasse stehen hier nur noch als Angabe: sie kommen aus der Verbindung (Nutzerwunsch
        # 2026-11-10: im Tab nichts mehr eingeben). ed_mw/lbl_struct bleiben verborgen als Träger der Werte der Serie.
        self.ed_mw = QLineEdit(body)
        self.ed_mw.editingFinished.connect(self.mw_edited)
        self.ed_mw.hide()
        self.lbl_struct = QLabel("–", body)
        self.lbl_struct.hide()
        self.lbl_formula = QLabel("–", objectName="valueStrong")
        f.addRow(T("compound_formula"), self.lbl_formula)
        row = QHBoxLayout()
        self.lbl_mw = QLabel("–", objectName="valueStrong")
        b1 = QPushButton(T("compound_edit"))
        b1.setProperty("chooselike", True)                  # Breite und Kante wie „Wählen …“ + Papierkorb darunter
        b1.setToolTip(T("compound_tip"))
        b1.clicked.connect(self.edit_compound)
        row.addWidget(self.lbl_mw, 1)
        row.addWidget(b1)
        f.addRow(T("molar_mass_short"), row)
        self.lbl_chem = STYLE.HintLabel("")
        self.lbl_chem.setWordWrap(True)
        f.addRow(self.lbl_chem)
        self.cb_structure = QCheckBox(T("ir_struct"))       # Struktur der Verbindung im Bild (je Serie abwählbar)
        self.cb_structure.toggled.connect(self.structure_toggled)
        f.addRow("", self.cb_structure)
        row = QHBoxLayout()
        self.lbl_photo = QLabel("–")
        b1 = QPushButton(T("choose"))
        b1.clicked.connect(self.choose_photo)
        b2 = QPushButton(T("remove"))
        b2.clicked.connect(self.remove_photo)
        row.addWidget(self.lbl_photo, 1)
        row.addWidget(b1)
        row.addWidget(b2)
        f.addRow(T("photo"), row)
        self.sec_images = Section(T("adv_images"), "images", self.settings)
        fa = self.sec_images.form
        forms.append(fa)
        self.sp_struct_w = QDoubleSpinBox(decimals=1, minimum=3, maximum=90, singleStep=1, suffix=" %")
        self.sp_struct_w.valueChanged.connect(lambda v: self.image_size_changed("struktur", v))
        fa.addRow(T("img_size_struct"), self.sp_struct_w)
        self.sp_photo_w = QDoubleSpinBox(decimals=1, minimum=2, maximum=60, singleStep=0.5, suffix=" %")
        self.sp_photo_w.valueChanged.connect(lambda v: self.image_size_changed("kuevette", v))
        fa.addRow(T("img_size_photo"), self.sp_photo_w)
        compact(self.sp_struct_w, self.sp_photo_w)
        self.cmb_bg = QComboBox()
        for key in ("auto", "isnet", "grabcut", "border", "none"):
            self.cmb_bg.addItem(T({"auto": "bg_auto", "isnet": "bg_isnet", "grabcut": "bg_grabcut",
                                   "border": "bg_border", "none": "bg_off"}[key]), key)
        self.cmb_bg.currentIndexChanged.connect(self.bg_changed)
        self.cmb_bg.currentIndexChanged.connect(self._update_sections)
        fa.addRow(T("bg_method"), self.cmb_bg)
        f.addRow(self.sec_images)
        # Farbe der Lösung aus dem Spektrum (nur Anzeige, nie in der Abbildung)
        self.cb_color = QCheckBox(T("color_show"))
        self.cb_color.setToolTip(T("color_tip"))
        self.cb_color.toggled.connect(self.color_settings_changed)
        f.addRow(self.cb_color)                             # Chip in der Zeile „Optionen“ (STYLE._chips)
        self.sp_color_c = TrimSpin(decimals=4, minimum=0.0001, maximum=1e6, singleStep=0.1)   # „100 µM“, nicht „100.0000“
        self.sp_color_d = QDoubleSpinBox(decimals=2, minimum=0.01, maximum=100, singleStep=0.1, suffix=" cm")
        self._color_form = f                               # c und d als Felder im Raster (grafische Sichtung 2026-11-11)
        for sp in (self.sp_color_c, self.sp_color_d):       # gehören zum Chip „Farbe in Lösung“: unter der Zeile „Optionen“
            sp.setProperty("below_chips", True)
        f.addRow("c", self.sp_color_c)
        f.addRow("d", self.sp_color_d)
        for sp in (self.sp_color_c, self.sp_color_d):
            sp.valueChanged.connect(self.color_settings_changed)
        self.lbl_color = QLabel()
        self.lbl_color.setFixedHeight(36)
        self.lbl_color_info = STYLE.SciLabel()               # „c = …, d = …“: Größen kursiv bei jedem Text
        self.lbl_color_info.setWordWrap(True)
        self.lbl_color_info.setAlignment(Qt.AlignHCenter)            # mittig unter dem Farbfeld
        self.lbl_color_info.setTextInteractionFlags(Qt.TextSelectableByMouse)
        f.addRow(self.lbl_color)
        f.addRow(self.lbl_color_info)                       # mittig über die ganze Karte
        self._color_spectra = None
        lv.addWidget(g)

        g, body = STYLE.card(T("chain_title"))             # Rechenweg: erste Karte im Schritt Auswertung
        g.setToolTip(T("chain_tip"))
        self.chain_row = STYLE.ChainRow()
        cl_ = QVBoxLayout(body)
        cl_.setContentsMargins(0, 0, 0, 0)
        cl_.addWidget(self.chain_row)
        lv.addWidget(g)
        g, body = STYLE.card(T("grp_eval"))
        f = make_form(body)
        f.setContentsMargins(0, 0, 0, 0)
        forms.append(f)
        self.sp_d = QDoubleSpinBox(decimals=3, minimum=0.001, maximum=100, singleStep=0.1, suffix=" cm")
        f.addRow(T("path_length_short"), self.sp_d)
        self.ed_solvent = STYLE.ChemEdit()                    # je Serie; für SI-Zeile und Bildunterschrift
        self.ed_solvent.setPlaceholderText(T("si_solvent_ph"))
        self.ed_solvent.editingFinished.connect(self.solvent_changed)
        f.addRow(T("si_solvent"), self.ed_solvent)
        self.sp_cut = QDoubleSpinBox(decimals=2, minimum=0.05, maximum=5, singleStep=0.1)
        self.sp_cut.setToolTip(T("cutoff_tip"))
        f.addRow(T("cutoff"), self.sp_cut)
        self.ed_bands = QLineEdit()
        self.ed_bands.setPlaceholderText(T("wavelengths_ph"))
        f.addRow(T("wavelengths"), self.ed_bands)
        self.cb_bands_add = QCheckBox(T("bands_add"))
        self.cb_bands_add.setProperty("chip_here", True)     # gehört zum Feld „Banden“ darüber
        f.addRow(self.cb_bands_add)
        self.cmb_bl = QComboBox()
        for key in ("series", "simple", "manual", "off"):
            self.cmb_bl.addItem(T({"series": "bl_series", "simple": "bl_simple", "manual": "bl_manual",
                                   "off": "bl_off"}[key]), key)
        self.cmb_bl.setToolTip(T("baseline_tip"))
        f.addRow(T("baseline"), self.cmb_bl)
        row = QHBoxLayout()
        self.sp_bla = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, suffix=" nm")
        self.sp_blb = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, suffix=" nm")
        row.addWidget(self.sp_bla)
        row.addWidget(QLabel("–"))
        row.addWidget(self.sp_blb)
        row.addStretch(1)
        f.addRow("", row)
        self.sec_eval = Section(T("adv_eval"), "eval", self.settings)
        fa = self.sec_eval.form
        forms.append(fa)
        self.sp_min = QSpinBox(minimum=2, maximum=20)
        fa.addRow(T("min_points"), self.sp_min)
        self.sp_r2 = QDoubleSpinBox(decimals=3, minimum=0.0, maximum=1.0, singleStep=0.005)
        self.sp_r2.setToolTip(T("min_r2_tip"))
        fa.addRow(T("min_r2"), self.sp_r2)
        self.sp_r2d = QSpinBox(minimum=1, maximum=6)       # Nutzerwunsch 2026-11-11: wählbar, Standard 2
        self.sp_r2d.setToolTip(T("r2_digits_tip"))
        fa.addRow(T("r2_digits"), self.sp_r2d)
        self.cb_shoulders = QCheckBox(T("find_shoulders"))
        fa.addRow(self.cb_shoulders)
        f.addRow(self.sec_eval)
        compact(self.sp_d, self.sp_cut, self.sp_min, self.sp_r2, self.sp_r2d)
        lv.addWidget(g)

        g, body = STYLE.card(T("grp_plot"))
        f = make_form(body)
        f.setContentsMargins(0, 0, 0, 0)
        forms.append(f)
        self.sp_ymax = QDoubleSpinBox(decimals=2, minimum=0.05, maximum=10, singleStep=0.1)
        compact(self.sp_ymax)
        f.addRow(T("ymax"), self.sp_ymax)
        row = QHBoxLayout()
        self.cb_xauto = QCheckBox(T("xrange_auto"))
        self.sp_xmin = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, singleStep=10)
        self.sp_xmax = QDoubleSpinBox(decimals=0, minimum=100, maximum=3500, singleStep=10)
        row.addWidget(self.cb_xauto)
        row.addWidget(self.sp_xmin)
        row.addWidget(QLabel("–"))
        row.addWidget(self.sp_xmax)
        f.addRow(T("xrange"), row)
        self.cmb_size = QComboBox()
        for key in ("half_a4", "custom", "std"):
            self.cmb_size.addItem(T({"half_a4": "size_half_a4", "custom": "size_custom",
                                     "std": "size_std"}[key]), key)
        f.addRow(T("size"), self.cmb_size)
        row = QHBoxLayout()
        self.sp_w = QDoubleSpinBox(decimals=1, minimum=4, maximum=40, singleStep=0.5, suffix=" cm")
        self.sp_h = QDoubleSpinBox(decimals=1, minimum=3, maximum=40, singleStep=0.5, suffix=" cm")
        row.addWidget(self.sp_w)
        row.addWidget(QLabel("×"))
        row.addWidget(self.sp_h)
        row.addStretch(1)
        f.addRow(T("size_wh"), row)
        self.sec_plot = Section(T("adv_plot"), "plot", self.settings)
        fa = self.sec_plot.form
        forms.append(fa)
        self.cmb_r2 = QComboBox()
        for key in ("legend", "label", "off"):
            self.cmb_r2.addItem(T({"legend": "r2_legend", "label": "r2_label", "off": "r2_off"}[key]), key)
        fa.addRow(T("r2_mode"), self.cmb_r2)
        self.cb_err = QCheckBox(T("show_err"))
        self.cb_marksh = QCheckBox(T("mark_sh"))
        self.cb_lidx = QCheckBox(T("label_index"))
        self.cb_lidx.setToolTip(T("label_index_tip"))
        self.cb_inset = QCheckBox(T("inset_show"))
        self.cb_tab = QCheckBox(T("inset_table"))
        self.cb_excl = QCheckBox(T("show_excl"))
        self.cb_conc_colors = QCheckBox(T("conc_colors"))
        self.cb_conc_legend = QCheckBox(T("conc_legend"))   # Legende der Konzentrationen: Standard aus (Nutzerwunsch)
        self.cb_conc_legend.setToolTip(T("conc_legend_tip"))
        self.cb_conc_colors.toggled.connect(lambda *_: self.fill_conc_list())   # Farbfelder der Liste folgen dem Verlauf
        for cb in (self.cb_err, self.cb_marksh, self.cb_lidx, self.cb_inset, self.cb_tab, self.cb_excl, self.cb_conc_colors,
                   self.cb_conc_legend):
            fa.addRow(cb)
        self.cb_pdf, self.cb_svg, self.cb_png = QCheckBox("PDF"), QCheckBox("SVG"), QCheckBox("PNG")
        self.cb_pptx = QCheckBox("PPTX")                    # Folie je Serie (si/pptx.py); aus = kein Schlüssel in glob
        for cb in (self.cb_pdf, self.cb_svg, self.cb_png, self.cb_pptx):   # nur Träger (glob): Formate im Tab „Export“
            cb.setParent(g)
            cb.hide()
        f.addRow(self.sec_plot)
        lv.addWidget(g)
        g, body = STYLE.card(T("lab_card"))                # Labels im Bild: eigener Text, ausblenden (je Serie)
        self.label_card = TABS.LabelCard(body, lambda: dict((self.series.get(self.current) or {}).get("label_over") or {},
                                                            **((self.series.get(self.current) or {}).get("text_over") or {})),
                                         self.set_label_over, lambda w: self.steps.reveal(w),
                                         lambda: (self.series.get(self.current) or {}).get("extra_labels"),
                                         self.set_extra_labels)
        lv.addWidget(g)
        self.tf_card = TABS.TextFormatCard(self, "epsilon", TABS.ALL_TEXT_OPTS, _EpsStyle(self))   # Schrift und Linien
        self.tf_card.box, body = STYLE.card(T("tf_title_lines"))   # Karte wie die übrigen des ε-Tabs (QFrame#card)
        bl_ = QVBoxLayout(body)
        bl_.setContentsMargins(0, 0, 0, 0)
        bl_.addWidget(self.tf_card)
        lv.addWidget(self.tf_card.box)

        hint = QLabel(T("drag_hint"))
        hint.setWordWrap(True)
        hint.setStyleSheet(HINT_CSS)
        lv.addWidget(hint)
        lv.addStretch(1)
        align_forms(forms)

        lscroll.setWidgetResizable(True)
        lscroll.setFrameShape(QFrame.NoFrame)
        # Fußleisten wie in allen Tabs (Entwurf 2026-11): links Zurücksetzen … Weiter, rechts SI-Text und Exportieren
        self.btn_export = QPushButton(STYLE.icon("export", "on_accent"), T("btn_export"))
        self.btn_export.setProperty("accent", True)
        self.btn_export.setToolTip(T("btn_export_tip"))
        self.btn_export.setDefault(True)
        from elucida.app import export_popup as POP
        if not POP.setup(self.btn_export, self, self.export_dialog):
            self.btn_export.hide()                      # alte Oberfläche: Exportieren im Tab „Export“, Strg+E bleibt
        self.btn_next = TABS.next_step_button()
        bar = TABS.side_bar(TABS.reset_button(self.reset_layout, self.reset_defaults, lambda: self.clear_tab("eps")),
                            self.btn_next, stretch_at=1)
        cv.addWidget(bar)
        self.steps = TABS.StepColumn(left, cv, settings=self.settings, name="eps", next_button=self.btn_next,
                                     changed=lambda page: any(s_.changed for s_ in page.findChildren(Section)))
        # so breit wie der Inhalt, sonst schneidet die Spalte rechts ab (macOS blendet die Leiste aus)
        lscroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left_col.setMinimumWidth(max(380, left.minimumSizeHint().width()
                                     + lscroll.verticalScrollBar().sizeHint().width() + 4))

        # ---- rechte Seite
        self.canvas_host = TABS.CanvasHost(self.canvas, self.fig, page=True)
        self.tabs = TABS.result_tabs()                # wie die anderen Tabs: Abbildung | Ergebnisse | SI-Zeile
        # Kästchen (Bande im Bild) in eigener Spalte 0 ohne Text; λ steht in Spalte 7, die gleich dahinter angezeigt wird
        # (n, ε, b, R², Cutoff, Hinweise behalten ihre Nummern 1–6)
        self.table = STYLE.FitGrid(0, 8)              # über die ganze Seite wie alle Ergebnistabellen
        self.table.setProperty("hug", True)           # so hoch wie die Zeilen, kein leerer Streifen darunter
        self.table.setHorizontalHeaderLabels(["", T("col_n"), T("col_coeff"), T("col_intercept") + " [cm⁻¹]", T("col_r2"),
                                              T("col_cut"), T("col_warn"), T("col_lam")])
        hh_ = self.table.horizontalHeader()
        hh_.moveSection(7, 1)
        for c_ in (1, 2, 3, 4, 5, 7):                 # Spaltenköpfe nicht abschneiden („Achsenabschnitt“)
            hh_.setSectionResizeMode(c_, QHeaderView.ResizeToContents)
        STYLE.check_columns(self.table)
        hh_.setSectionResizeMode(6, QHeaderView.Stretch)
        self.table.setShowGrid(False)                     # ruhige Zeilen wie die Auswahllisten links
        self.table.verticalHeader().setDefaultSectionSize(STYLE.CHECK_ROW_H + 4)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.DoubleClicked | QTableWidget.EditKeyPressed
                                   | QTableWidget.SelectedClicked)
        self.table.setToolTip(T("cut_tip"))
        STYLE.empty_note(self.table, T("tbl_empty_results"))
        self.table.itemChanged.connect(self.cutoff_edited)
        self._row_keys = []
        old_log = self.log.toPlainText() if hasattr(self, "log") else ""
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setPlainText(old_log)
        g_res = QGroupBox(T("tab_results"))              # Titelzeile mit „Kopieren“ oben rechts wie in den anderen Tabs
        QVBoxLayout(g_res).addWidget(self.table)
        # Reiter „SI-Text“ wie in den anderen Tabs: je Text eine Karte mit „Kopieren“ (SI-Zeile, Bildunterschrift,
        # Methodentext) statt eines großen leeren Textfelds
        si_w = QWidget()
        si_l = QVBoxLayout(si_w)

        def si_card(title, copy, tip="", methods=False):
            g_, body_ = STYLE.card(title)                    # Karten des ε-Tabs sind QFrame#card (keine QGroupBox)
            gv_ = QVBoxLayout(body_)
            gv_.setContentsMargins(0, 0, 0, 0)
            lb_ = STYLE.SiText(methods=methods)           # Blocksatz, Formelzeichen wie im Satz
            b_ = STYLE.copy_button(tip)
            b_.clicked.connect(copy)
            gv_.addWidget(lb_)
            STYLE.card_actions(g_, b_)                    # „Kopieren“ oben rechts auf der Titelzeile, wie in jeder Karte
            si_l.addWidget(g_)
            return lb_
        self.txt_si = si_card(T("si_uv_title"), lambda: IRMS.copy_rich(*self._uv_line), T("si_uv_hint"))
        self.lbl_eps_cap = si_card(T("si_caption_title"), self.copy_eps_caption)
        self.lbl_eps_methods = si_card(T("si_methods_title"), self.copy_eps_methods, T("si_copy_methods_tip"), methods=True)
        si_l.addStretch(1)
        self._uv_line = ("", "")
        self.lbl_cap_bar = TABS.CaptionLabel()            # Fußleiste rechts wie in den anderen Tabs
        # Protokoll: Hilfe → Protokoll (eigenes Fenster), kein Reiter mehr
        # Leer-Zustand: Anleitung (was herauskommt, welche Dateien, Schritte) statt weißer Fläche
        empty = TABS.EmptyGuide("eps", (T("act_open"), self.choose_csv), export=self.btn_export)
        self.preview_stack = QStackedWidget()
        self.preview_stack.addWidget(TABS.page_wrap(empty))
        self.preview_stack.addWidget(self.canvas_host)
        self.preview_stack.setCurrentIndex(1 if self.current and self.current in self.groups else 0)
        self.tabs.addTab(self.preview_stack, T("tab_figure"))
        self.tabs.addTab(TABS.result_page(g_res), T("tab_results"))
        STYLE.tidy(si_w)
        si_l.setContentsMargins(*TABS.PAGE_INSET)
        si_sa = QScrollArea()
        si_sa.setWidget(si_w)
        si_sa.setWidgetResizable(True)
        si_sa.setFrameShape(QFrame.NoFrame)
        self.tabs.addTab(si_sa, T("tab_si_text"))
        self.kpi_box = TABS.kpi_corner(self.tabs)     # Ergebnis auf einen Blick: die ersten beiden Banden mit Fit
        rl_ = QVBoxLayout(right)                      # Rand oben wie in den anderen Tabs
        rl_.setContentsMargins(0, TABS.PAGE_TOP, 0, 0)
        rl_.setSpacing(0)
        rl_.addWidget(self.tabs)
        self.lbl_eps_note = QLabel(wordWrap=True)          # Hinweise unter der Vorschau wie in den anderen Tabs
        self.lbl_eps_note.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self.lbl_eps_note.linkActivated.connect(self._eps_note_link)
        self.lbl_eps_note.setContentsMargins(TABS.PAGE_INSET[0], 0, TABS.PAGE_INSET[2], 10)
        self.lbl_eps_note.setStyleSheet(STYLE.NOTE_CSS)
        self.lbl_eps_note.hide()
        rl_.addWidget(self.lbl_eps_note)
        rl_.addWidget(TABS.side_bar(self.lbl_cap_bar, self.btn_export))
        split.setSizes([left_col.minimumWidth(), 920])
        self.column_fit = STYLE.fit_column(left, lscroll, bar, left_col, split)   # nie abgeschnitten
        self._eps_scroll, self._eps_view = lscroll, None
        if PANEL.enabled(self.settings):                # Leiste und Karten erst beim ersten Zeigen (`_build_eps`)
            self._eps_parts = (left, bar, lscroll, left_col, split)
            self.eps_sections = (self.sec_conc, self.sec_images, self.sec_eval, self.sec_plot)
            self.__dict__.pop("eps_panel", None)
            self.eps_page = QWidget()
            split.hide()
            split.setParent(self.eps_page)
        else:
            self.__dict__.pop("_eps_parts", None)
            self.eps_page, self.eps_panel = split, None
        # Tabs erst bei Bedarf bauen (sichtbar oder Zugriff auf self.<x>_tab, siehe __getattr__): beim Öffnen nur
        # der angezeigte; die übrigen sind Platzhalter
        self._lazy = set()
        for key in self._TAB_BUILD_ORDER:
            self.__dict__.pop(self._tab_spec(key)[0], None)
        # Reihenfolge wie die SI: Synthese, Charakterisierung, Spektroskopie, Elektrochemie, Struktur, Rechnung
        self.main_tabs = main_tabs
        self._tab_keys = []
        for key in self._TAB_ORDER:
            if key == "eps":
                page, label = self.eps_page, "tab_eps"
            else:
                page, label = QWidget(), self._tab_spec(key)[3]
                self._lazy.add(key)
            self.main_tabs.addTab(page, T(label))
            self._tab_keys.append(key)
        if self._tab_key in self._lazy and self.project_dir:    # ohne Verbindung zu sehen: nichts (gebaut in `update_title`)
            self._build_tab(self._tab_key)
        elif self._tab_key == "eps" and self.project_dir and "eps_panel" not in self.__dict__:
            self._build_eps()
        self.main_tabs.setCurrentIndex(self._tab_keys.index(self._tab_key) if self._tab_key in self._tab_keys else 0)
        self.main_tabs.currentChanged.connect(self._tab_shown)
        self.main_tabs.currentChanged.connect(lambda i: setattr(self, "_tab_key", self._tab_keys[i]))
        self.main_tabs.currentChanged.connect(lambda _i: self._sync_export_top())
        self.main_tabs.currentChanged.connect(                    # Vorlagen (CIF aus X-Ray) aktuell halten
            lambda i: self.dft_tab.fill_refs() if self._tab_keys[i] == "dft" and self._built("dft") else None)
        for i in range(self.main_tabs.count()):
            if self.main_tabs.widget(i) is not self.eps_page or "eps_panel" in self.__dict__:      # sonst nach dem Bau (`_build_eps`)
                STYLE.tidy(self.main_tabs.widget(i))
        self.center = center
        self.center.insertWidget(0, self.welcome_page())    # 0: ohne Projekt
        self.nav_bar(nav_page)                              # 1: Tabs
        if old_pdir or self.publication_dir:                # 2: Publikation (Verbindungen, Exporte)
            self.pub_page = self._pub_page_class()(self)
            self.pub_page.set_publication(self.publication_dir)
            self.center.addWidget(self.pub_page)
        else:                                               # Startseite: erst mit einem Projekt oder in einer Pause
            self.__dict__.pop("pub_page", None)
            self.center.addWidget(QWidget())
        if self.__dict__.get("_folder_job"):                # 3: Vorschau „Dateien aus einem Ordner“, nur solange sie offen ist
            self._folder_job = self._folder_job.again()
        right_.insertWidget(0, self.toolbar)
        self.setCentralWidget(shell)
        STYLE.focus_order(self, self.side, self.toolbar, center.widget(0), self.nav_scroll)
        self.center.setCurrentIndex(self._center_index())
        if old_pdir and str(old_pdir) == self.publication_dir:
            self.pub_page.project_tabs.setCurrentIndex(old_pub_tab)
            if old_path: self.pub_page.open_path(old_path)
            ws_ = self.pub_page.path_workspace if old_path else None
            if ws_ is not None:
                ws_.view_back(path_view)
            if old_cmp and not old_path:
                self.pub_page.compare_page.open(old_cmp)

        self.apply_globals()
        self._fields_new = False
        self.apply_series_widgets()
        for w in (self.sp_d, self.sp_cut, self.sp_ymax, self.sp_bla, self.sp_blb, self.sp_w, self.sp_h,
                  self.sp_xmin, self.sp_xmax):
            w.valueChanged.connect(self.changed)
        self.cb_xauto.toggled.connect(self._xauto_toggled)
        self.cmb_size.currentIndexChanged.connect(self._size_changed)
        for cb in (self.cb_pdf, self.cb_svg, self.cb_png, self.cb_pptx):
            cb.toggled.connect(lambda *_: self.collect_globals())
        self.sp_min.valueChanged.connect(self.changed)
        self.sp_r2.valueChanged.connect(self.changed)
        self.sp_r2d.valueChanged.connect(self._r2_digits_changed)
        self.ed_bands.editingFinished.connect(self.changed)
        for w in (self.cmb_bl, self.cmb_r2):
            w.currentIndexChanged.connect(self.changed)
        for w in (self.cb_err, self.cb_tab, self.cb_bands_add, self.cb_shoulders, self.cb_excl, self.cb_inset,
                  self.cb_marksh, self.cb_lidx, self.cb_conc_colors, self.cb_conc_legend):
            w.toggled.connect(self.changed)
        for w in (self.sp_min, self.sp_r2, self.sp_r2d):
            w.valueChanged.connect(self._update_sections)
        self.cmb_r2.currentIndexChanged.connect(self._update_sections)
        for w in (self.cb_shoulders, self.cb_err, self.cb_marksh, self.cb_lidx, self.cb_inset, self.cb_tab,
                  self.cb_excl, self.cb_conc_colors, self.cb_conc_legend, self.cb_pdf, self.cb_svg, self.cb_png,
                  self.cb_pptx):
            w.toggled.connect(self._update_sections)
        self._update_sections()
        if "eps_panel" in self.__dict__:
            TABS.apply_view(self.tabs, self._eps_scroll, eps_view)
        else:
            self._eps_view = eps_view

    def _capture_views(self):
        """-> ({Tab: Ansicht} der gebauten Tabs, Ansicht von ε) vor einem Neuaufbau."""
        views = {k: v for k in self._TAB_BUILD_ORDER if k not in self.__dict__.get("_lazy", set()) and (v := self._tab_view(k))}
        tabs = self.__dict__.get("tabs")
        pub = self.__dict__.get("pub_page")
        ws = pub.path_workspace if pub is not None else None    # Pfad: Reiter und Bildlauf der Spalte
        eps = self.__dict__.get("_eps_view") if "eps_panel" not in self.__dict__ else \
            TABS.view_state(tabs, self.__dict__.get("_eps_scroll")) if tabs is not None else None
        return (views, eps,
                ws.view_now() if ws else None)

    def _tab_view(self, key):
        """Ansicht eines gebauten Tabs (Reiter rechts, Bildlauf links) oder None."""
        tab = self.__dict__.get(self._tab_spec(key)[0])
        parts = getattr(tab, "_left_parts", None) if tab is not None else None
        return TABS.view_state(getattr(tab, "right_tabs", None), parts[2]) if parts else None

    def _apply_tab_view(self, tab, view):
        parts = getattr(tab, "_left_parts", None)
        if parts and view:
            TABS.apply_view(getattr(tab, "right_tabs", None), parts[2], view, tab)

    # Tabs: Schlüssel im Zustand -> (Attribut, Klasse, Attribut des Zustands, Textschlüssel); ε ist Teil des Fensters
    _TAB_ORDER = ("compound", "syn", "nmr", "irms", "hrms", "hplc", "eps", "overlay", "uvkin", "fluo", "cv", "sec", "hcell", "epr", "xray", "dft", "other", "export")
    _TAB_BUILD_ORDER = ("compound", "overlay", "uvkin", "fluo", "cv", "sec", "hcell", "epr", "hrms", "irms", "hplc", "xray", "syn", "nmr", "dft", "other", "export")
    EXPORT_TAB = True       # Tabs ohne eigenen „Exportieren“-Knopf und Formate: beides im Tab „Export“ (Vergleich/Pfad nicht)

    def _export_class(self):
        if PANEL.enabled(self.settings):                # nicht in `entry_panel._TABS`: keine Abbildung, keine Messungen
            from elucida.tabs.export_panel import ExportPanel
            return ExportPanel
        return EXPORTTAB.ExportTab

    def _pub_page_class(self):
        """Projektseite: in beiden Oberflächen dieselbe (der Neuentwurf vom Dezember 2026 war dem Nutzer schlechter)."""
        from elucida.app.publication_view import PublicationPage
        return PublicationPage

    def _nmr_class(self):
        """NMR-Tab: Auswertung auf der openNMR-Seite, dazu die zweite Ansicht (`nmr_panel`) der neuen Oberfläche."""
        from elucida.tabs import nmr_web as NW
        if not NW.enabled(self.settings):
            return NMR.NMRTab
        if PANEL.enabled(self.settings):
            from elucida.tabs.nmr_panel import NMRPanel
            return NMRPanel
        return NW.NMRWebTab

    # Tab -> (Attribut, Modul und Klasse in elucida.tabs, Zustand, Name)
    _TABS = {"compound": ("comp_tab", "compound:CompoundTab", "compound", "tab_compound"),      # Zustand = self.compound
             "overlay": ("ov_tab", "base:OverlayTab", "ov_state", "tab_overlay"),
             "fluo": ("fl_tab", "base:FluoTab", "fl_state", "tab_fluo"),
             "uvkin": ("uvkin_tab", "uvkin:UVKinTab", "uvkin_state", "tab_uvkin"),
             "cv": ("cv_tab", "cv:CVTab", "cv_state", "tab_cv"),
             "sec": ("sec_tab", "sec:SECTab", "sec_state", "tab_sec"),
             "hcell": ("hcell_tab", "hcell:HCellTab", "hcell_state", "tab_hcell"),
             "epr": ("epr_tab", "epr:EPRTab", "epr_state", "tab_epr"),
             "hrms": ("hrms_tab", "hrms:HRMSTab", "hrms_state", "tab_hrms"),
             "irms": ("irms_tab", "ir_ea:IRMSTab", "irms_state", "tab_irms"),
             "hplc": ("hplc_tab", "hplc:HplcTab", "hplc_state", "tab_hplc"),
             "xray": ("xray_tab", "xray:XrayTab", "xray_state", "tab_xray"),
             "syn": ("syn_tab", "synthesis:SynthTab", "syn_state", "tab_syn"),
             "nmr": ("nmr_tab", "", "nmr_state", "tab_nmr"),
             "dft": ("dft_tab", "dft:DFTTab", "dft_state", "tab_dft"),
             "other": ("other_tab", "other:OtherTab", "other_state", "tab_other"),
             "export": ("export_tab", "", "export_state", "tab_export")}

    def _tab_spec(self, key):
        """(Attribut, -, Zustand, Name); die Klasse lädt erst `_tab_class`."""
        return self._TABS[key]

    def _tab_class(self, key):
        """Klasse des Tabs: mit der neuen Oberfläche (Entwurf 4); hat er keine, der bisherige."""
        if key == "nmr":
            return self._nmr_class()
        if key == "export":
            return self._export_class()
        if PANEL.enabled(self.settings):
            from elucida.tabs.entry_panel import panel_tab
            cls = panel_tab(key)
            if cls:
                return cls
        mod, name = self._TABS[key][1].split(":")
        return getattr(importlib.import_module("elucida.tabs." + mod), name)

    def tab_key_of(self, tab):
        """Schlüssel (cv, xray …) eines Tab-Objekts, None für Unbekanntes (baut keine Tabs)."""
        if tab is not None and tab is self.__dict__.get("eps_panel"):
            return "eps"
        return next((k for k in self._TAB_BUILD_ORDER if self.__dict__.get(self._tab_spec(k)[0]) is tab), None)

    def _built(self, key):
        """Ist der Tab schon gebaut? (hasattr würde ihn über __getattr__ bauen)"""
        return self._tab_spec(key)[0] in self.__dict__

    def __getattr__(self, name):
        """Noch nicht gebauter Tab (self.cv_tab …): jetzt bauen und an seinen Platz setzen."""
        lazy = self.__dict__.get("_lazy") or ()
        for key in lazy:
            if self._tab_spec(key)[0] == name:
                return self._build_tab(key)
        if name == "eps_panel" and "_eps_parts" in self.__dict__:
            return self._build_eps()
        if name == "pub_page" and "center" in self.__dict__:    # nach einem Designwechsel verworfen (switch_theme)
            page = self.__dict__["pub_page"] = self._pub_page_class()(self)
            page.project_tabs.setCurrentIndex(self.__dict__.pop("_pub_tab", 0))
            cur, old = self.center.currentIndex(), self.center.widget(2)
            self.center.insertWidget(2, page)
            self.center.removeWidget(old)
            old.deleteLater()
            self.center.setCurrentIndex(cur)
            page.set_publication(self.publication_dir)       # erst im Stapel: sichtbarer Vergleich lädt sofort
            return page
        raise AttributeError(name)

    def mark_tab(self, key, on=True):
        """Punkt am Tab-Knopf: dort ist etwas Neues, das noch nicht angesehen wurde (bis zum Besuch)."""
        if on and self._tab_keys[self.main_tabs.currentIndex()] == key:
            return
        if on:
            self._marked_tabs[key] = self.project_dir
        else:
            self._marked_tabs.pop(key, None)
        b = getattr(self, "nav_buttons", {}).get(self._tab_keys.index(key))
        if b is not None:
            TABS.mark_dot(b, on)

    # Bild der ε-Serie samt Maus: ein noch ausstehendes entsteht, sobald es jemand liest
    F = _drawn("_eps_F")
    dragger = _drawn("_eps_dragger")
    hover = _drawn("_eps_hover")

    def _go(self, i):
        """Klick in der Leiste: erst den gewählten Knopf zeigen, dann bauen; sonst wirkt der Klick, bis der Tab steht, wie verschluckt."""
        if i != self.main_tabs.currentIndex() and self._tab_keys[i] in self._lazy:
            self.nav_scroll.repaint()
            QApplication.setOverrideCursor(Qt.BusyCursor)
            try:
                return self.main_tabs.setCurrentIndex(i)
            finally:
                QApplication.restoreOverrideCursor()
        self.main_tabs.setCurrentIndex(i)

    def show_tab(self, key):
        i = self._tab_keys.index(key)
        if i == self.main_tabs.currentIndex() and (key in self._lazy or key == "eps" and "eps_panel" not in self.__dict__):
            self._tab_shown(i)                         # nach dem Schließen einer Verbindung noch nicht gebaut
        self.main_tabs.setCurrentIndex(i)

    def loaded_in(self, key, n):
        """Nach Ablegen/Öffnen im Tab bleiben (Nutzerwunsch: nichts wechselt von selbst); die Einblendung nennt den Tab
        mit „anzeigen“, der Tab-Knopf bekommt einen Punkt bis zum Besuch."""
        if self._tab_keys[self.main_tabs.currentIndex()] == key:
            return
        self.mark_tab(key)
        if self.__dict__.get("_drop_targets") is not None:      # Ablegen: eine Meldung für alle Ziel-Tabs (dropEvent)
            self._drop_targets.append((key, n))
        else:
            self._notify_loaded([(key, n)])

    def _notify_loaded(self, targets):
        """„2 Dateien in „HRMS“ und 1 Datei in „IR + EA“ geladen.“ mit je einem Klick-Ziel."""
        if not targets:
            return
        name = lambda k: T("tab_eps") if k == "eps" else T(self._tab_spec(k)[3])      # noqa: E731
        parts = [T("drop_part_1" if n == 1 else "drop_part_n", n=n, tab=name(k)) for k, n in targets]
        text = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + T("drop_and") + parts[-1]
        links = [(T("notice_show") if len(targets) == 1 else T("notice_show_tab", tab=name(k)),
                  lambda k=k: self.show_tab(k)) for k, _ in targets]
        self.notify(T("drop_loaded2", parts=text), links)

    def read_first(self, st, key, name, then):
        """Große Rechnungen eines DFT-Zustands erst im Hintergrund lesen (Anzeige, „Abbrechen“), danach then() im
        Hauptthread; bis dahin ändert sich nichts. Verworfen wird das Gelesene bei Abbruch und wenn inzwischen ein anderer
        Tab oder eine andere Verbindung gewählt ist. -> False: nichts zu lesen, der Aufrufer macht gleich weiter."""
        bar = JOBS.of(self)
        from elucida.tabs import dft as DFTMOD
        files = DFTMOD.unread_files(st, self.extra_cache) if bar is not None else []
        if not files:
            return False
        self.drop_reading()

        def work(step):
            r = DFTMOD.FileReader()
            for p in files:
                step(text=T("job_read", f=Path(p).name))
                DFTMOD.read_all(r, p, step)
            return r.got

        def done(res):
            if not isinstance(res, Exception):         # abgelehnte Datei: der Tab meldet sie beim Aufbau wie bisher
                self.extra_cache.update(res)
            then()
        bar.start(("open", *key), name, T("job_read", f=Path(files[0]).name), work, done)
        return True

    def drop_reading(self):
        """Lesen vor dem Öffnen (`read_first`) aufgeben: etwas anderes ist gewählt."""
        bar = self.__dict__.get("job_bar")
        if bar is not None:
            bar.drop([j for j in bar.jobs if j.key[0] == "open"], quiet=True)

    def open_later(self, path, then=None, **kw):
        """Verbindung öffnen (Klick, Menü, Ablegen). Zeigt sie den DFT-Tab mit großen Dateien, bleibt die alte Ansicht
        bedienbar, bis alles gelesen ist; dann erst wird gewechselt. then(): nach dem Öffnen."""
        def go():
            if self.open_project(path, **kw) and then:
                then()
        self.drop_reading()
        pdir = PRJ.is_project(path) if JOBS.of(self) is not None else None
        try:
            state = PRJ.load(pdir) if pdir is not None else {}
        except Exception:                              # Meldung beim Öffnen selbst
            state = {}
        if state.get("tab") != "dft" or not self.read_first(state.get("dft"), (str(pdir),), Path(pdir).name, go):
            go()

    def _tab_shown(self, i):
        if not self.__dict__.get("_tab_back"):
            self.drop_reading()                        # anderer Tab gewählt: das Lesen für den DFT-Tab gilt nicht mehr
        if 0 <= i < len(self._tab_keys) and self._tab_keys[i] == "dft" and "dft" in self._lazy and not self._restoring:
            prev = self._tab_key
            if prev != "dft" and self.read_first(self.dft_state, ("dft",), T("tab_dft"), lambda: self.show_tab("dft")):
                QTimer.singleShot(0, self, lambda: self._stay_on(prev))     # bis dahin bleibt der bisherige Tab
                return
        if 0 <= i < len(self._tab_keys) and self._tab_keys[i] in self._marked_tabs:
            self.mark_tab(self._tab_keys[i], False)
        if 0 <= i < len(self._tab_keys) and self._tab_keys[i] == "export":
            # zeigt die Vorschaubilder; in der laufenden App kommen ausstehende einzeln nach, sobald die Seite steht
            self.extras_timer.start(0) if WARM.ON and self._extras else self.save_extras()
        if 0 <= i < len(self._tab_keys) and self._tab_keys[i] in self._lazy:
            if not self.__dict__.get("_closing"):      # Verbindung schließt: den Tab sähe niemand (`close_project`)
                self._build_tab(self._tab_keys[i])
        elif 0 <= i < len(self._tab_keys) and self._tab_keys[i] == "eps" and self.__dict__.get("_closing"):
            pass
        elif 0 <= i < len(self._tab_keys) and self._tab_keys[i] == "eps" and self.__dict__.pop("_eps_stale", False):
            self.eps_panel                             # noqa: B018 – baut ihn beim ersten Zeigen
            self.render()                              # Design gewechselt, während ε verborgen war (switch_theme)
        elif 0 <= i < len(self._tab_keys) and self._tab_keys[i] == "eps":
            self.eps_panel                             # noqa: B018
            self.eps_drawn()
        elif 0 <= i < len(self._tab_keys) and self._tab_keys[i] == "overlay" and \
                any(e.get("link") for e in self.ov_state.get("entries") or []):
            self.ov_tab.show_details()                # verknüpfte ε-Serien: Änderungen im ε-Tab übernehmen
            self.ov_tab.timer.start()
        self.sync_main_button()
        self._sync_eps_menu()

    def _stay_on(self, key):
        self._tab_back = True
        try:
            self.show_tab(key)
        finally:
            self._tab_back = False

    def _sync_eps_menu(self):
        """Untermenü „UV-Vis (ε)“ im Datei-Menü nur im offenen Tab UV-Vis (ε) einer Verbindung (Windows-Bericht 1.4.0:
        im NMR-Tab stand es noch da)."""
        act = getattr(self, "_menu_eps", None)
        tabs = getattr(self, "main_tabs", None)
        if act is None or tabs is None:
            return
        i = tabs.currentIndex()
        act.setVisible(bool(self.project_dir) and 0 <= i < len(self._tab_keys) and self._tab_keys[i] == "eps")

    def sync_main_button(self, *_):
        """Ein Hauptknopf (blau) je Ansicht: in Tabs, deren Ergebnis nur in die SI geht (`MAIN_SI`: HRMS, Weitere), ist es
        „SI (Word)“ in der Leiste statt „Exportieren“ (Nutzerwunsch)."""
        b = self.toolbar.widgetForAction(self.act_si) if getattr(self, "act_si", None) is not None else None
        if b is None:
            return
        i = self.main_tabs.currentIndex()
        built = 0 <= i < len(self._tab_keys) and self._tab_keys[i] not in self._lazy
        tab = self.main_tabs.widget(i) if built else None
        nav = getattr(self, "nav_buttons", {}).get(i)
        on = bool(getattr(tab, "MAIN_SI", False)                  # Abbildung zu sehen oder Daten gespeichert (HR-MS-Zeile)
                  and (tab.preview_stack.currentIndex() == 1 or getattr(nav, "has_data", False)))
        if bool(b.property("accent")) != on:
            self.act_si.setIcon(STYLE.icon("export", "on_accent" if on else None))
            STYLE.set_accent(b, on)
        guide = getattr(getattr(tab, "empty_guide", None), "btn", None)
        if getattr(tab, "MAIN_SI", False) and guide is not None and bool(guide.property("accent")) == on:
            STYLE.set_accent(guide, not on, "open")           # mit Daten ist „Dateien hinzufügen“ nicht mehr der Hauptknopf

    def _build_tab(self, key):
        """Tab aus seinem Zustand bauen und den Platzhalter ersetzen."""
        self._lazy.discard(key)
        attr, _cls, st_attr, label = self._tab_spec(key)
        try:
            tab = self._tab_class(key)(self, getattr(self, st_attr))
        except Exception:
            self._lazy.add(key)            # Platzhalter bleibt: sonst fehlte der Tab bis zum Neustart (AttributeError)
            for w in self.tab_parent.children():     # halb gebaut, schon im Stapel, aber keine Seite
                if w.isWidgetType() and self.tab_parent.indexOf(w) < 0:
                    w.deleteLater()
            raise
        self.__dict__[attr] = tab
        i = self._tab_keys.index(key)
        old = self.main_tabs.widget(i)
        cur = self.main_tabs.currentIndex()
        self.main_tabs.blockSignals(True)
        self.main_tabs.removeTab(i)
        self.main_tabs.insertTab(i, tab, T(label))
        self.main_tabs.setCurrentIndex(cur)
        self.main_tabs.blockSignals(False)
        STYLE.tidy(tab)
        self._apply_tab_view(tab, self._views.pop(key, None))    # Neuaufbau (Sprache, Design): Reiter und Bildlauf
        if old is not None:
            old.setParent(None)
            old.deleteLater()
        return tab

    def _build_eps(self):
        """Neue Oberfläche des ε-Tabs (Leiste, Karten) beim ersten Zeigen: sie übernimmt die Bedienelemente des Hauptfensters."""
        from elucida.tabs.eps_panel import EpsPanel
        old, self.eps_panel = self.eps_page, None             # None: nicht noch einmal, wenn der Bau selbst danach fragt
        i, cur = self._tab_keys.index("eps"), self.main_tabs.currentIndex()
        try:
            self._eps_parts[4].show()
            self.eps_page = self.eps_panel = tab = EpsPanel(self, self.glob)
        except Exception:
            self.__dict__.pop("eps_panel", None)
            raise
        self.main_tabs.blockSignals(True)
        self.main_tabs.removeTab(i)
        self.main_tabs.insertTab(i, tab, T("tab_eps"))
        self.main_tabs.setCurrentIndex(cur)
        self.main_tabs.blockSignals(False)
        STYLE.tidy(tab)
        self._eps_scroll = tab.card.scroll
        TABS.apply_view(self.tabs, self._eps_scroll, self._eps_view)
        old.setParent(None)
        old.deleteLater()
        if self._eps_wait is None and self.__dict__.get("_eps_F") is not None:      # schon gezeichnet (Export): Beschriftungen und Maus
            self.label_card.fill(TABS.card_rows(self.F))                            # gehören jetzt zur neuen Karte
            self._eps_mouse()
        return tab

    def replace_tab(self, key):
        """Einen Tab aus seinem Zustand neu aufbauen und an derselben Stelle einsetzen (Rückgängig: nur was sich
        geändert hat statt der ganzen Oberfläche, ~0,05 s statt ~1,2 s)."""
        if key in self._lazy:                          # noch nicht gebaut: entsteht später aus dem neuen Zustand
            return None
        attr, _cls, st_attr, label = self._tab_spec(key)
        old = getattr(self, attr)
        old.stale = True                               # teilt den Zustand mit dem neuen, bis Qt ihn löscht
        fw = QApplication.focusWidget()                # Feld mit Fokus meldet beim Entfernen editingFinished: still
        if fw is not None and old.isAncestorOf(fw):
            fw.blockSignals(True)
        view = None
        if getattr(self, "_relazy", False) and key != self._tab_key:
            # andere Verbindung geöffnet: verborgene Tabs wieder als Platzhalter, gebaut erst beim Anzeigen (wie beim
            # ersten Öffnen; alle gebauten Tabs neu aufzubauen kostete im Beispielprojekt ~3 s)
            new = QWidget()
            self.__dict__.pop(attr, None)
            self._lazy.add(key)
            for c in old.findChildren(QObject):        # der alte Tab meldet beim Löschen nichts mehr (sein Zustand
                c.blockSignals(True)                   # gehört schon der neuen Verbindung, ohne Vorgaben des Tabs)
            self._views.pop(key, None)
        else:
            # Standardwerte, Vorlage, Rückgängig: Reiter und Bildlauf bleiben (andere Verbindung: neu beginnen)
            view = None if getattr(self, "_relazy", False) else self._tab_view(key)
            new = self._tab_class(key)(self, getattr(self, st_attr))
            setattr(self, attr, new)
        i = self._tab_keys.index(key)
        cur = self.main_tabs.currentIndex()
        self.main_tabs.blockSignals(True)
        self.main_tabs.removeTab(i)
        self.main_tabs.insertTab(i, new, T(label))
        self.main_tabs.setCurrentIndex(cur)
        self.main_tabs.blockSignals(False)
        STYLE.tidy(new)
        self._apply_tab_view(new, view)
        # Eltern behalten: ohne sie gehört das Objekt Python, und die Speicherbereinigung könnte den Tab samt WebEngine
        # mitten in anderem Code zerstören. deleteLater räumt in der Ereignisschleife auf.
        old.hide()
        old.deleteLater()
        return None if key in self._lazy else new

    def _replace_or_drop(self, key, shown):
        """Rückgängig: der Tab, der danach zu sehen ist, entsteht gleich neu, die übrigen erst beim Anzeigen (oder in einer Pause);
        alle auf einmal kosteten bei geänderter Verbindung oder Schrift mehrere Sekunden."""
        if getattr(self, "_relazy", False) or key == shown or not self._built(key):
            return self.replace_tab(key)
        view, self._relazy = self._tab_view(key), True
        try:
            self.replace_tab(key)
        finally:
            self._relazy = False
        self._views[key] = view                                # Reiter und Bildlauf, wenn er wieder gebaut wird

    def open_tabs(self):
        return {self.main_tabs.widget(i) for i in range(self.main_tabs.count())}

    def open_in_turn(self, d, keep):
        """Verbindung in einer Schleife über mehrere öffnen und die ersetzten Tabs sofort löschen (deleteLater wartet auf die
        Ereignisschleife: ~0,5 GB je Verbindung). keep: beim Start offene Tabs, der Klick kann aus einem davon kommen."""
        from shiboken6 import isValid
        old = self.open_tabs()
        for t in old - keep:                             # wartendes singleShot(0) hielte den gelöschten Tab fest (auch
            for o in (t, *t.findChildren(QObject)):      # verworfen): ausführen, solange der Zustand zum Tab gehört
                if isValid(o):
                    QApplication.sendPostedEvents(o, QEvent.MetaCall)
        ok = self.open_project(d, recent=False)
        for t in old - self.open_tabs() - keep:
            QApplication.sendPostedEvents(t, QEvent.DeferredDelete)
        return ok

    def _update_sections(self, *_):
        """Eingeklappte Bereiche markieren, wenn dort etwas vom Standard abweicht."""
        d = DEFAULT_GLOB
        self.sec_images.set_changed(self.cmb_bg.currentData() not in (None, "auto"))
        self.sec_eval.set_changed(self.sp_min.value() != d["min_points"]
                                  or abs(self.sp_r2.value() - d["min_r2"]) > 1e-9
                                  or self.sp_r2d.value() != d["r2_digits"]
                                  or self.cb_shoulders.isChecked() != d["shoulders"])
        self.sec_plot.set_changed(self.cmb_r2.currentData() != d["r2"] or any(
            cb.isChecked() != d[k] for cb, k in (
                (self.cb_err, "show_err"), (self.cb_marksh, "mark_sh"), (self.cb_lidx, "label_index"),
                (self.cb_inset, "inset"),
                (self.cb_tab, "table"), (self.cb_excl, "show_excl"), (self.cb_conc_colors, "conc_colors"),
                (self.cb_conc_legend, "conc_legend"))))         # Formate: Tab „Export“
        if getattr(self, "steps", None) is not None:
            self.steps.refresh()                           # Punkt am Schritt, in dem etwas vom Standard abweicht

    def apply_globals(self):
        self._loading = True
        gl = self.glob
        self.sp_d.setValue(gl["path_length"])
        self.sp_cut.setValue(gl["cutoff"])
        self.sp_min.setValue(gl["min_points"])
        self.sp_r2.setValue(gl.get("min_r2", 0.98))
        self.sp_r2d.setValue(int(gl.get("r2_digits", 2)))
        core.R2_DIGITS = self.sp_r2d.value()
        self.ed_bands.setText(gl["bands"])
        self.cmb_bl.setCurrentIndex(self.cmb_bl.findData(gl["baseline"]))
        self.sp_bla.setValue(gl["bl_a"])
        self.sp_blb.setValue(gl["bl_b"])
        self.sp_ymax.setValue(gl["ymax"])
        self.cmb_r2.setCurrentIndex(self.cmb_r2.findData(gl["r2"]))
        self.cb_err.setChecked(gl["show_err"])
        self.cb_tab.setChecked(gl["table"])
        self.cmb_size.setCurrentIndex(max(0, self.cmb_size.findData(gl["size"])))
        self.sp_w.setValue(gl["w_cm"])
        self.sp_h.setValue(gl["h_cm"])
        self.cb_pdf.setChecked(gl["fmt_pdf"])
        self.cb_svg.setChecked(gl["fmt_svg"])
        self.cb_png.setChecked(gl["fmt_png"])
        self.cb_pptx.setChecked(bool(gl.get("fmt_pptx")))
        self.cb_xauto.setChecked(gl["x_auto"])
        self.cb_bands_add.setChecked(gl.get("bands_add", True))
        self.cb_shoulders.setChecked(gl.get("shoulders", False))
        self.cb_excl.setChecked(gl.get("show_excl", False))
        self.cb_conc_colors.setChecked(gl.get("conc_colors", False))
        self.cb_conc_legend.setChecked(gl.get("conc_legend", False))
        self.cb_inset.setChecked(gl.get("inset", True))
        self.cb_marksh.setChecked(gl.get("mark_sh", False))
        self.cb_lidx.setChecked(gl.get("label_index", False))
        self.cb_tab.setEnabled(gl.get("inset", True))
        self.sp_xmin.setValue(gl["x_min"])
        self.sp_xmax.setValue(gl["x_max"])
        self.sp_xmin.setEnabled(not gl["x_auto"])
        self.sp_xmax.setEnabled(not gl["x_auto"])
        self._update_size_widgets()
        manual = gl["baseline"] == "manual"
        self.sp_bla.setEnabled(manual)
        self.sp_blb.setEnabled(manual)
        self.cb_color.setChecked(gl.get("color_show", False))
        self.sp_color_d.setValue(gl.get("color_d", 1.0))
        self._loading = False
        self.update_color()

    def collect_globals(self):
        if self.__dict__.get("_fields_new"):                # Neuaufbau: die Felder zeigen noch ihre Anfangswerte (Seite „SI-Aufbau“
            return                                         # liest den Zustand schon beim Bauen)
        core.R2_DIGITS = self.sp_r2d.value()
        manual = self.glob.get("baseline") == "manual"
        self.glob.update(path_length=self.sp_d.value(), cutoff=self.sp_cut.value(), r2_digits=self.sp_r2d.value(),
                         min_points=self.sp_min.value(), min_r2=self.sp_r2.value(), bands=self.ed_bands.text().strip(),
                         baseline=self.cmb_bl.currentData(), bl_a=self.sp_bla.value(),
                         bl_b=self.sp_blb.value(), ymax=self.sp_ymax.value(),
                         r2=self.cmb_r2.currentData(), show_err=self.cb_err.isChecked(),
                         table=self.cb_tab.isChecked(), size=self.cmb_size.currentData(),
                         w_cm=self.sp_w.value(), h_cm=self.sp_h.value(),
                         fmt_pdf=self.cb_pdf.isChecked(), fmt_svg=self.cb_svg.isChecked(),
                         fmt_png=self.cb_png.isChecked(), x_auto=self.cb_xauto.isChecked(),
                         bands_add=self.cb_bands_add.isChecked(), shoulders=self.cb_shoulders.isChecked(),
                         show_excl=self.cb_excl.isChecked(), conc_colors=self.cb_conc_colors.isChecked(),
                         conc_legend=self.cb_conc_legend.isChecked(), inset=self.cb_inset.isChecked(),
                         mark_sh=self.cb_marksh.isChecked(), label_index=self.cb_lidx.isChecked(),
                         x_min=self.sp_xmin.value(), x_max=self.sp_xmax.value())
        if self.glob["baseline"] != "manual":
            self.glob.pop("bl_rule", None)
        elif not manual:                                 # manuelles Fenster neu gewählt: neue Regel (E4); ohne Schlüssel gilt
            self.glob["bl_rule"] = 2                     # die frühere, bis „Neu auswerten“ geklickt wird (E3)
        if self.cb_pptx.isChecked():
            self.glob["fmt_pptx"] = True
        else:
            self.glob.pop("fmt_pptx", None)

    def _update_size_widgets(self):
        key = self.cmb_size.currentData()
        if key == "half_a4":
            self.sp_w.blockSignals(True)
            self.sp_h.blockSignals(True)
            self.sp_w.setValue(16.0)
            self.sp_h.setValue(11.0)
            self.sp_w.blockSignals(False)
            self.sp_h.blockSignals(False)
        custom = key == "custom"
        self.sp_w.setEnabled(custom)
        self.sp_h.setEnabled(custom)

    def fill_conc_list(self):
        """Messungen der Serie zum Ab- und Anwählen, auch die abgewählten (die fehlen in self.groups)."""
        self.lst_conc.blockSignals(True)
        self.lst_conc.setRowCount(0)
        if self.samples:
            on = {k: {a: v for a, v in o.items() if a != "off"} for k, o in self.conc.items()}
            try:
                every = core.group_samples(self.samples, on, Path(self.csv_path).stem)[0].get(self.current, [])
            except ValueError:                             # gemischte Einheiten: den Hinweis zeigt fill_conc_table
                every = []
            ramp = core.conc_ramp([s_["c"] for s_ in self.groups.get(self.current, [])]) \
                if self.cb_conc_colors.isChecked() else {}
            for s_ in sorted(every, key=lambda s_: -s_["c"]):
                o_ = self.conc.get(s_["name"]) or {}
                STYLE.check_row(self.lst_conc, s_["name"], (f"{s_['c']:g}", core.unit_text(s_["unit"]), ""),
                                not o_.get("off"))
                # eigene Farbe, sonst die des Bildes (Farbverlauf bzw. Linienfarbe)
                shown = o_.get("color") or ramp.get(s_["c"]) or core.DEFAULTS["line_color"]
                self.lst_conc.setCellWidget(self.lst_conc.rowCount() - 1, 3, TABS.color_button(
                    shown, lambda c, k=s_["name"]: self.conc_color_picked(k, c), cell=True))
        STYLE.fit_check_table(self.lst_conc)
        self.lst_conc.setVisible(self.lst_conc.rowCount() > 0)
        self.btn_conc_colors.setVisible(any(o.get("color") for o in self.conc.values()))
        self.lst_conc.blockSignals(False)
        self.fill_conc_table()

    def conc_color_picked(self, key, color):
        """Eigene Farbe einer Messung (ersetzt für sie den Farbverlauf bzw. die Linienfarbe)."""
        self.conc.setdefault(key, {})["color"] = color
        self.rebuild_groups()
        self.btn_conc_colors.setVisible(True)
        self.render()
        self.push_undo()
        QTimer.singleShot(0, self.fill_conc_list)        # nicht sofort: der Farbknopf, der gerade meldet, würde gelöscht

    def conc_colors_reset(self):
        for k in [k for k, o in self.conc.items() if o.pop("color", None) and not o]:
            del self.conc[k]
        self.rebuild_groups()
        self.fill_conc_list()
        self.render()
        self.push_undo()

    # -- Konzentrationen eintragen (Klappbereich der Karte Daten, früher ein Dialog) ----------------------
    def fill_conc_table(self):
        """Proben aller Serien mit Serie und Konzentration (aus dem Namen oder eingetragen)."""
        self._conc_loading = True
        t = self.tbl_conc
        t.setRowCount(len(self.samples or []))
        units, missing = [], False
        default = Path(self.csv_path).stem if self.csv_path else ""
        for i, s_ in enumerate(self.samples or []):
            o = self.conc.get(s_["key"]) or {}
            unit = o.get("unit", "mM") if o.get("conc") else s_["parsed"][2] if s_["parsed"] and not o.get("skip") else None
            units += [unit] if unit else []
            it = QTableWidgetItem(s_["key"])
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            it.setToolTip(s_["key"])
            t.setItem(i, 0, it)
            t.setItem(i, 1, QTableWidgetItem(o.get("series") or (s_["parsed"][0] if s_["parsed"] else default)))
            c = o.get("conc") or (s_["parsed"][1] if s_["parsed"] and not o.get("skip") else None)
            missing = missing or not (c or o.get("skip"))
            it = QTableWidgetItem(f"{c:g}" if c else "")
            it.setData(Qt.UserRole, unit)                    # jede Zeile behält ihre Einheit (conc_apply)
            t.setItem(i, 2, it)
            it = QTableWidgetItem(core.unit_text(unit) if unit else "")
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            t.setItem(i, 3, it)
        differ = len(set(units)) > 1
        unit0 = self.units.get(self.current) or (units[0] if units else None)
        t.setColumnHidden(3, not differ)
        t.setFixedHeight(t.horizontalHeader().sizeHint().height() + min(max(t.rowCount(), 1), 8) * STYLE.CHECK_ROW_H + 2)
        for r in range(t.rowCount()):
            t.setRowHeight(r, STYLE.CHECK_ROW_H)
        files = tuple(self.csv_paths or ())
        if unit0 or files != getattr(self, "_conc_files", None):   # Einheit aus den Daten zeigen, nie eine erfinden:
            self._conc_files = files                         # andere Messdateien beginnen wieder ohne Einheit
            self.cmb_unit.setCurrentIndex(max(0, self.cmb_unit.findData(unit0)) if unit0 else 0)
        self.lbl_conc_intro.setText(T("conc_intro") if missing else T("conc_units_differ") if len(set(self.units.values())) > 1 else "")
        self.sec_conc.setVisible(bool(self.samples))
        mixed = self.conc_error(self.conc)
        self.lbl_conc_warn.setText(mixed or self.conc_converted(self.conc))
        if missing or mixed:                                 # ohne Konzentrationen gibt es nichts auszuwerten: aufklappen
            self.sec_conc.btn.setChecked(True)
        self._conc_loading = False

    def conc_error(self, conc):
        """Gemischte Einheiten in einer Serie mit diesen Konzentrationen (Hinweistext) oder ''."""
        if not self.samples:
            return ""
        try:
            core.group_samples(self.samples, conc, Path(self.csv_path).stem)
        except ValueError as e:
            return f"{e}. " + T("conc_mixed_hint")
        return ""

    def conc_converted(self, conc):
        """Hinweis auf umgerechnete Konzentrationen (verschiedene molare Einheiten in einer Serie) oder ''."""
        try:
            done = core.converted(core.group_samples(self.samples, conc, Path(self.csv_path).stem)[0]) if self.samples else []
        except ValueError:
            done = []
        return T("conc_converted", v=", ".join(done)) if done else ""

    def conc_fill_dilution(self):
        if self.sp_dil_start.value() <= 0:
            self.lbl_conc_warn.setText(T("start_missing"))
            return
        t = self.tbl_conc
        rows = sorted({i.row() for i in t.selectedIndexes()}) or list(range(t.rowCount()))
        c = self.sp_dil_start.value()
        self._conc_loading = True
        for r in rows:
            t.item(r, 2).setText(f"{c:.6g}")
            c /= self.sp_dil_fac.value()
        self._conc_loading = False
        self.conc_apply()

    def conc_unit_changed(self, *_):
        """Einheit gewählt: für alle Proben; haben die Serien verschiedene Einheiten, nur für die Serie der markierten Zeilen
        (ohne Markierung die angezeigte). Eine geänderte Konzentration ändert nie eine Einheit."""
        if getattr(self, "_conc_loading", False) or not self.samples:
            return
        t, unit = self.tbl_conc, self.cmb_unit.currentData()
        if unit is not None:
            rows, series = range(t.rowCount()), lambda r: (t.item(r, 1).text() or "").strip()
            if len({t.item(r, 2).data(Qt.UserRole) for r in rows if t.item(r, 2).text().strip()} - {None}) > 1:
                names = {series(i.row()) for i in t.selectedIndexes()} or {self.current} & set(self.groups)
                rows = [r for r in rows if not names or series(r) in names]
            self._conc_loading = True
            for r in rows:
                t.item(r, 2).setData(Qt.UserRole, unit)
            self._conc_loading = False
        self.conc_apply()

    def conc_apply(self, *_):
        """Tabelle -> Konzentrationen (wie früher OK im Dialog): gilt sofort, mit Werten aber erst mit einer Einheit."""
        if getattr(self, "_conc_loading", False) or not self.samples:
            return
        t, new, of_series = self.tbl_conc, {}, {}
        for i in range(len(self.samples)):                   # Zeile ohne eigene Einheit: die ihrer Serie, sonst die gewählte
            if t.item(i, 2).text().strip() and t.item(i, 2).data(Qt.UserRole):
                of_series.setdefault((t.item(i, 1).text() or "").strip(), t.item(i, 2).data(Qt.UserRole))
        for i, s_ in enumerate(self.samples):
            unit = t.item(i, 2).data(Qt.UserRole) or of_series.get((t.item(i, 1).text() or "").strip()) \
                or self.cmb_unit.currentData()
            try:
                c = parse_float(t.item(i, 2).text())
            except ValueError:
                c = None
            o = {"conc": c, "unit": unit, "series": (t.item(i, 1).text() or "").strip()} if c else {"skip": True}
            old = self.conc.get(s_["key"]) or {}
            o.update({k: old[k] for k in ("off", "color") if old.get(k)})
            new[s_["key"]] = o
        if any(o.get("conc") and not o["unit"] for o in new.values()):
            self.lbl_conc_warn.setText(T("unit_missing"))
            return
        mixed = self.conc_error(new)
        self.lbl_conc_warn.setText(mixed or self.conc_converted(new))
        if mixed or new == self.conc:                        # gemischte Einheiten: der gültige Stand bleibt
            return
        self.conc = new
        if self.rebuild_groups():
            self.apply_compound_defaults(only_empty=True)
        self.apply_series_widgets()
        self.render()
        self.push_undo()

    def conc_toggled(self, it):
        key, on = it.data(Qt.UserRole), it.checkState() == Qt.Checked
        if not on and len(self.groups.get(self.current, [])) < 2:
            self.lst_conc.blockSignals(True)           # ganz ohne Messung gäbe es die Serie nicht mehr
            it.setCheckState(Qt.Checked)
            self.lst_conc.blockSignals(False)
            self.statusBar().showMessage(T("conc_last"), 5000)
            return
        if on:                                         # wieder angewählt mit anderer Einheit als die Serie: ablehnen
            mixed = self.conc_error({**self.conc, key: {k: v for k, v in self.conc.get(key, {}).items() if k != "off"}})
            if mixed:
                self.lst_conc.blockSignals(True)
                it.setCheckState(Qt.Unchecked)
                self.lst_conc.blockSignals(False)
                return self.error(mixed)
        o = self.conc.setdefault(key, {})
        if on:
            o.pop("off", None)
            if not o:
                del self.conc[key]
        else:
            o["off"] = True
        self.rebuild_groups()
        self.render()

    def apply_series_widgets(self):
        self.fill_conc_list()
        self._loading = True
        st = self.series.get(self.current)
        self.ed_mw.setText(f"{st['mw']:.2f}" if st and st["mw"] else "")
        self.lbl_struct.setText(Path(st["structure"]).name if st and st["structure"] else "–")
        from elucida.app.welcome import formula_text
        c = self.compound
        used = st["mw"] if st else c.get("mw")              # gezeigt wird die Zahl, mit der die Serie rechnet
        self.lbl_formula.setText(formula_text(c["formula"]) if c.get("formula") else "–")
        self.lbl_mw.setText(f"{used:.2f} g mol⁻¹" if used else "–")
        self.cb_structure.setChecked(bool(st and st["structure"]))
        self.cb_structure.setEnabled(bool(st and (st["structure"] or c.get("structure"))))
        self.lbl_photo.setText(Path(st["photo"]).name if st and st["photo"] else "–")
        self.cmb_bg.setCurrentIndex(self.cmb_bg.findData(st["bg"] if st else "auto"))
        info = ""                                     # Hinweise zur Struktur zeigt die Karte nicht mehr (Nutzerwunsch)
        unit = self.units.get(self.current) if st else None
        if unit and unit != "mg/mL":
            info = (info + "\n" if info else "") + T("mw_unused", u="µM" if unit == "uM" else unit)
        mw_missing = unit == "mg/mL" and not (st and st["mw"])
        if mw_missing:
            info = (info + "\n" if info else "") + T("mw_needed")
        differs = bool(st and st["mw"] and c.get("mw") and abs(st["mw"] - c["mw"]) >= 0.005)
        if differs:                                   # gespeicherte Serie mit eigenem Wert: folgt erst nach dem Ändern
            info = (info + "\n" if info else "") + T("mw_differs", m=f"{c['mw']:.2f}")
        self.lbl_chem.setText(info)                   # HintLabel: ohne Text keine Zeile, mittig
        self.lbl_chem.setStyleSheet(STYLE.WARN_CSS if mw_missing else STYLE.NOTE_CSS if differs else "")   # fehlende Molmasse = Fehler (rot)
        self.sp_struct_w.setValue(st.get("struct_w", 17.0) if st else 17.0)
        self.sp_photo_w.setValue(st.get("photo_w", 9.0) if st else 9.0)
        self.sp_struct_w.setEnabled(bool(st and st["structure"]))
        self.sp_photo_w.setEnabled(bool(st and st["photo"]))
        self._loading = False
        self._eps_synced()

    def _xauto_toggled(self, on):
        if self._loading:
            return
        self.sp_xmin.setEnabled(not on)
        self.sp_xmax.setEnabled(not on)
        if not on and self.current in self.groups:       # mit dem Datenbereich vorbelegen
            xs = np.concatenate([s_["x"] for s_ in self.groups[self.current]])
            self._loading = True
            if self.sp_xmin.value() <= xs.min() or self.sp_xmin.value() >= xs.max():
                self.sp_xmin.setValue(float(np.floor(xs.min())))
            if self.sp_xmax.value() >= xs.max() or self.sp_xmax.value() <= self.sp_xmin.value():
                self.sp_xmax.setValue(float(np.ceil(xs.max())))
            self._loading = False
        self.changed()

    def _size_changed(self, *_):
        if self._loading:
            return
        self._update_size_widgets()
        self.changed()

    def canvas_is_dark(self):
        mode = self.settings.value("ui/canvas", "system")
        return (STYLE._mode if mode == "system" else mode) == "dark"

    def _sync_canvas_toggle(self):
        """Knopf der Leiste: Symbol und Text nennen den aktuellen Zustand der Zeichenfläche (Mond dunkel, Sonne hell)."""
        if getattr(self, "canvas_toggle", None) is None:
            return
        dark = self.canvas_is_dark()
        self.canvas_toggle.setIcon(STYLE.icon("moon" if dark else "sun", "text2"))
        self.canvas_toggle.setText(T("canvas_now_dark" if dark else "canvas_now_light"))
        self.canvas_toggle.setToolTip(T("canvas_toggle_tip"))

    def set_canvas_mode(self, mode):
        self.settings.setValue("ui/canvas", mode)
        from elucida.app.canvas_theme import configure
        configure(self.canvas_is_dark())
        from elucida.app.drawing_editor import DrawingEditor
        for editor in self.findChildren(DrawingEditor):
            editor.set_canvas_dark(self.canvas_is_dark())
        self._sync_canvas_toggle()
        for host in self.findChildren(TABS.CanvasHost):
            host.update()
        self.fill_recent_list()                        # Strukturbilder: Hintergrund folgt dem Canvas
        if self.__dict__.get("pub_page") is not None and self.publication_dir and not self.project_dir:
            self.pub_page.refresh()
        for code, action in getattr(self, 'canvas_mode_actions', {}).items():
            action.setChecked(code == mode)

    def _theme_mode(self):
        return self.settings.value("ui/theme", "system") or "system"

    def apply_theme(self):
        STYLE.apply(self._theme_mode(), IMG.app_data_dir() / "theme")
        from elucida.app.canvas_theme import configure
        configure(self.canvas_is_dark())
        icon = self.app_icon()                           # Fenster-/Dock-Symbol folgt dem Theme
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))

    @staticmethod
    def app_icon():
        """Helles oder dunkles App-Symbol passend zum aktuellen Theme (Paket-Icons: .ico hell, .icns dunkel)."""
        return resource_path("assets/icon-dark.png" if STYLE._mode == "dark" else "assets/icon.png")

    def set_ui_scale(self, v):
        """Oberflächengröße merken (nur dieser Rechner); wirkt erst nach dem Neustart."""
        self.settings.setValue("ui/scale", int(v))
        self.notify(T("ui_scale_restart", v=v), [(T("restart_now"), self.restart_now)])

    def restart_now(self, spawn=None):
        """Knopf „Jetzt neu starten“ der Meldung zur Oberflächengröße: speichern, ein neues Elucida mit derselben
        Verbindung und demselben Tab starten (Projektseite: dasselbe Projekt, Übersicht: ohne Argument), dieses beenden.
        Ein offener Vergleich oder Reaktionspfad der Projektseite kommt nicht wieder. spawn(Befehl, Umgebung):
        Selbsttest, startet und beendet nichts."""
        if not self.maybe_save():
            return False
        if self.autosave(force=True) is False:
            return False
        self.settings.sync()
        cmd, env = restart_command(self.project_dir or self.publication_dir, self._tab_key if self.project_dir else None)
        if spawn is not None:
            return spawn(cmd, env)
        if not self.close():
            return False
        self.settings.sync()                           # Fenstergröße schreibt erst closeEvent
        if not spawn_detached(cmd, env):
            self.show()
            return self.error(T("restart_failed"))
        QApplication.quit()
        return True

    def open_start_args(self, argv):
        """Startargumente: Ordner einer Verbindung (Neustart, mit `--tab KEY`), eines Projekts (Neustart auf der
        Projektseite) oder Datei bzw. Messordner (Doppelklick / Ziehen auf das Programmsymbol)."""
        from elucida.app import publication as PUB
        path, tab = parse_open_args(argv)
        if path and PRJ.is_project(path):
            self.open_later(path, lambda: self.show_tab(tab) if tab in self._tab_keys else None)
        elif path and PUB.is_publication(path):
            self.open_publication(path)
        elif path and Path(path).exists():
            self.load_dropped([path])                      # jede Dateiart wie beim Ablegen erkennen

    def switch_theme(self, mode):
        """Design an Ort umstellen (Entscheidung 191, < 1 s statt ~4 s Neuaufbau): verborgene gebaute Tabs werden wieder
        Platzhalter (bauen beim Anzeigen im neuen Design), der Rest bekommt Palette, Stylesheet und Symbole neu
        (`STYLE.retheme`). Das Stylesheet kostet ~0,4 ms je Widget, deshalb erst nach dem Löschen der verborgenen Tabs."""
        if self.__dict__.get("_theme_busy") or not self.save_drawings():   # Doppelklick; Zeichner speichert vorher
            return
        self._theme_busy = True
        try:
            self.collect_globals()
            self.settings.setValue("ui/theme", mode)
            if mode in getattr(self, "theme_actions", {}):
                self.theme_actions[mode].setChecked(True)
            views = self._capture_views()[0]
            pages = []
            self._relazy = True
            try:
                for k in self._TAB_BUILD_ORDER:
                    if k != self._tab_key and self._built(k):
                        pages.append(self.__dict__[self._tab_spec(k)[0]])
                        self.replace_tab(k)
            finally:
                self._relazy = False
            self._views.update(views)                  # Reiter und Bildlauf, wenn der Tab wieder gebaut wird
            pub = self.__dict__.get("pub_page")        # verborgene Projektseite (~550 Widgets): neu beim Anzeigen
            if pub is not None and self._center_index() == 1 and not pub.path_workspace \
                    and not pub.compare_page.opened:
                self.center.insertWidget(self.center.indexOf(pub), QWidget())
                self.center.removeWidget(pub)
                same = bool(pub.pdir and self.publication_dir) and \
                    Path(pub.pdir).resolve() == Path(self.publication_dir).resolve()   # wie build_ui: nur dasselbe Projekt
                self._pub_tab = pub.project_tabs.currentIndex() if same else 0
                del self.pub_page
                pub.deleteLater()
                pages.append(pub)
            for page in pages:                         # jetzt löschen, sonst poliert das Stylesheet sie noch mit
                QApplication.sendPostedEvents(page, QEvent.DeferredDelete)
            old = STYLE._look
            self.setUpdatesEnabled(False)
            try:
                self.apply_theme()
                if STYLE._look != old:
                    self._retheme(old)
            finally:
                self.setUpdatesEnabled(True)
            if self._tab_key == "eps":                 # wie zuvor nach dem Neuaufbau; verborgen erst beim Anzeigen
                self.render()
            else:
                self._eps_stale = True
        finally:
            self._theme_busy = False

    def _retheme(self, old):
        """Nach dem Stylesheet: was beim Bau den Modus festgehalten hat."""
        STYLE.retheme(self, old)
        dark = STYLE._mode == "dark"
        self.act_theme.setIcon(STYLE.icon("moon" if dark else "sun"))
        self.act_theme.setText(T("theme_now_dark" if dark else "theme_now_light"))
        side = self.__dict__.get("_side_theme")
        if side is not None:
            side.set_text(T("welcome_theme_light" if dark else "welcome_theme_dark"))
        if self.__dict__.get("_side_logo") is not None:
            self._side_logo.setPixmap(QIcon(str(self.app_icon())).pixmap(26, 26))
        self._sync_canvas_toggle()
        from elucida.app.drawing_editor import DrawingEditor
        for editor in self.findChildren(DrawingEditor):
            editor.set_canvas_dark(self.canvas_is_dark())
        # Vorschaubilder (dunkler Canvas) und Kacheln: nur die sichtbare Seite, die übrigen füllen sich beim Anzeigen neu
        if self._tab_key == "export" and self._built("export"):
            self.export_tab.refresh()
        if self._center_index() == 0:
            self.fill_recent_list()
        elif self._center_index() == 2 and self.__dict__.get("pub_page") is not None:
            self.pub_page.refresh()
        elif self.__dict__.get("pub_page") is not None:
            self._pub_stale = True                     # verborgene Projektseite: beim nächsten Zeigen (update_title)

    def _system_scheme_changed(self, *_):
        if self._theme_mode() == "system" and STYLE.look_of("system") != STYLE._look and not self.__dict__.get("_folder_busy"):
            self.switch_theme("system")

    def switch_lang(self, code):
        self.collect_globals()
        set_lang(code)
        self.settings.setValue("lang", code)
        # Hinweise zur Struktur werden beim Laden übersetzt und gespeichert -> in der neuen Sprache neu laden
        for g, st in self.series.items():
            if PRJ.has_structure(st.get("structure")):
                self.set_structure(st["structure"], g, render=False, sync=True, autofill_mw=False)
        self.build_ui()
        self.render()

    NAV_GROUPS = (("nav_grp_compound", ("compound",)), ("nav_grp_syn", ("syn", "nmr", "irms", "hrms", "hplc")), ("nav_grp_uv", ("eps", "overlay", "uvkin", "fluo")),
                  ("nav_grp_ec", ("cv", "sec", "hcell", "epr")), ("nav_grp_struct", ("xray", "dft", "other")),
                  ("nav_grp_out", ("export",)))
    NAV_SHORT = {"overlay": "nav_tab_overlay", "uvkin": "nav_tab_uvkin"}   # Beschriftung in der Leiste

    NAV_HEAD_H = 700                      # niedriger (Notebook mit 150 %): Gruppentitel weg, die Höhe gehört der Abbildung

    def nav_bar(self, holder):
        """Tabs in vier Gruppen wie die SI (Leiste oben statt Reiter): kostet Höhe statt Breite – die Abbildung
        ist in der Breite begrenzt, eine Seitenleiste würde sie um ~20 % verkleinern."""
        from PySide6.QtWidgets import QButtonGroup
        from elucida.app.welcome import NameTab, NavScroll, NavTab
        bar = QFrame(objectName="navBar")
        inner = QWidget()                                   # Inhalt der Leiste; darf breiter sein als das Fenster (NavScroll)
        hb = QHBoxLayout(inner)
        hb.setContentsMargins(8, 8, 8, 8)                   # 17 Tabs passen so bei 1200 px in beiden Sprachen
        hb.setSpacing(4)
        # Pfadleiste: ⌂ Übersicht › Projekt › Verbindung ▾ (jede Stufe anklickbar, Verbindungen des Projekts im Menü);
        # sitzt in der Werkzeugleiste, damit die Tab-Leiste schmaler wird (Mindestbreite des Fensters)
        # Haus als Symbol: das Zeichen ⌂ kommt aus einer Ersatzschrift und hob die Grundlinie um 1 px
        self.btn_home = QPushButton(STYLE.icon("home", "text2"), T("nav_home"), objectName="crumb")
        self.btn_home.setIconSize(self.toolbar.iconSize())      # wie Sonne/Mond und die übrigen Leistensymbole
        self.btn_home.setToolTip(T("act_to_overview"))
        self.btn_home.clicked.connect(self.go_home)
        self.btn_pub = QPushButton(objectName="crumb")      # Projekt (nur bei Verbindungen darin)
        self.btn_pub.setToolTip(T("act_to_publication"))
        self.btn_pub.clicked.connect(self._crumb_pub)
        self.btn_comp = QPushButton(objectName="crumbNow")     # andere Verbindungen des Projekts
        self.btn_comp.setToolTip(T("nav_switch_tip"))
        self.comp_menu = QMenu(self.btn_comp)
        self.comp_menu.aboutToShow.connect(self._fill_comp_menu)
        self.btn_comp.setMenu(self.comp_menu)
        self.crumb_seps = [QLabel("›", objectName="crumbSep", alignment=Qt.AlignCenter),
                           QLabel("›", objectName="crumbSep", alignment=Qt.AlignCenter)]
        cw = QWidget()
        crumbs = QHBoxLayout(cw)
        crumbs.setContentsMargins(0, 0, 0, 0)
        crumbs.setSpacing(2)
        for w_ in (self.btn_home, self.crumb_seps[0], self.btn_pub, self.crumb_seps[1], self.btn_comp):
            crumbs.addWidget(w_, 0, Qt.AlignVCenter)
        self.act_crumbs = self.toolbar.insertWidget(self._tb_left, cw)
        grp = QButtonGroup(bar)
        self.nav_buttons, self._dots_dir = {}, None
        self._nav_heads = []
        for gi, (head, keys) in enumerate(self.NAV_GROUPS):
            if gi:
                sep = QFrame(objectName="navSep")
                sep.setFixedWidth(1)
                hb.addSpacing(5)
                hb.addWidget(sep)
                hb.addSpacing(5)
            col = QVBoxLayout()
            col.setSpacing(5)                                   # Abstand Gruppenüberschrift – Tabs
            self._nav_heads.append(QLabel(T(head).upper(), objectName="navGroup", visible=self.height() >= self.NAV_HEAD_H))
            col.addWidget(self._nav_heads[-1], 0, Qt.AlignHCenter)   # mittig über der Gruppe
            row = QHBoxLayout()
            row.setSpacing(2)
            for k in keys:
                i = self._tab_keys.index(k)
                # kurzer Name, wo die Gruppenüberschrift den Zusammenhang nennt (Nutzerwunsch: „Kinetik“ statt
                # „UV-Vis-Kinetik“); der volle Name bleibt im Tooltip und überall sonst
                short = self.NAV_SHORT.get(k)
                b = NameTab() if k == "compound" else NavTab(T(short) if short else self.main_tabs.tabText(i))
                if short:
                    b.setToolTip(self.main_tabs.tabText(i))
                b.clicked.connect(lambda _=False, i=i: self._go(i))
                grp.addButton(b)
                row.addWidget(b)
                self.nav_buttons[i] = b
                if k in self._marked_tabs:                  # Markierung übersteht Sprach-/Designwechsel
                    TABS.mark_dot(b, True)
            col.addLayout(row)
            hb.addLayout(col)
        hb.addStretch(1)
        self.nav_scroll = NavScroll(inner)
        outer = QHBoxLayout(bar)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self.nav_scroll)

        def stop(i):                                        # ein Halt für die Leiste: der offene Tab; Pfeiltasten wechseln
            for k, b in self.nav_buttons.items():
                b.setFocusPolicy(Qt.StrongFocus if k == i else Qt.ClickFocus)
            self.nav_buttons[i].setChecked(True)
        self.main_tabs.currentChanged.connect(stop)
        self.main_tabs.currentChanged.connect(lambda i: self.nav_scroll.reveal(self.nav_buttons[i]))
        stop(self.main_tabs.currentIndex())
        self._update_crumbs()
        STYLE.hide_bar(self.main_tabs)
        self.main_tabs.setDocumentMode(True)
        v = holder.layout()
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        v.insertWidget(0, bar)

    def _append_log(self, msg):
        self.log.appendPlainText(msg)

    def show_log(self):
        """Protokoll aller Tabs (Meldungen, Warnungen, Fehlerdetails) in einem eigenen Fenster."""
        dlg = QDialog(self)
        dlg.setWindowTitle(T("log_title"))
        dlg.resize(820, 520)
        v = QVBoxLayout(dlg)
        txt = QPlainTextEdit(readOnly=True)
        txt.setPlainText(self.log.toPlainText())
        txt.moveCursor(QTextCursor.End)
        v.addWidget(txt)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        dlg.exec()

    # ------------------------------------------------------------ Daten
    def choose_csv(self):
        if not self.ensure_project():
            return
        start = self.settings.value("last_dir", str(Path.home()))
        ps, _ = QFileDialog.getOpenFileNames(self, T("dlg_open_csv"), start,
                                             f"{T('flt_csv')};;{T('flt_all')}")
        if ps and self.open_files(ps):
            self.loaded_in("eps", len(ps))

    def open_csv(self, path, ask=True):
        return self.open_files([path], ask)

    def _sync_files(self):
        self.lbl_file.setText(self.files_label())
        self.btn_file_off.setVisible(bool(self.eps_files()))

    def files_label(self):
        names = [Path(p).name for p in self.csv_paths or self.eps_files()]
        if not names:
            return T("no_file")
        if len(names) == 1:
            return names[0]
        short = ", ".join(names[:3]) + (", …" if len(names) > 3 else "")
        return T("files_loaded", n=len(names), names=short)

    def open_files(self, paths, ask=True):
        """Eine oder mehrere Messdateien (CSV/TXT/DSW/BSW) gemeinsam öffnen,
        z. B. wenn jede Konzentration einzeln gemessen wurde."""
        if not self.ensure_project():
            return False
        try:
            paths = sorted(self.import_file(p, PRJ.data_sub("eps")) for p in paths)   # Kopie ins Projekt
        except OSError as e:
            self.error(str(e))
            return False
        path = paths[0]
        try:
            samples = core.read_samples(paths)
        except Exception as e:
            self.error(f"{type(e).__name__}: {e}")
            return False
        if not samples:
            self.error(T("conc_none"))
            return False
        try:                                             # vor dem Zuweisen prüfen: scheitert das Laden, bleibt der alte Stand
            _, _, missing = core.group_samples(samples, {}, Path(path).stem)
        except ValueError as e:
            self.error(T("load_kept", e=e))
            return False
        if not set(paths) & set(self.eps_files()):       # lauter neue Messungen: nichts Ausgewertetes zu bewahren
            self.glob["band_pos"] = "raw"
        self.csv_path, self.csv_paths, self.samples = path, paths, samples
        self._eps_held, self._eps_error = {}, None
        self._eps_fixes = dict.fromkeys(self._reading_changed(), "seen")      # gleich richtig gelesen: kein Hinweis
        self.settings.setValue("last_dir", str(Path(path).parent))
        # Einstellungen je Serie (Foto, Lösungsmittel, Hintergrund, Farbe, Struktur im Bild …) gelten weiter, wenn die
        # Serie in den neuen Daten wieder vorkommt; was an den alten Banden hing (Layout, Cutoff je Bande) nicht
        self._series_kept = {g: {k: v for k, v in st.items() if k not in SERIES_DATA_KEYS}
                             for g, st in self.series.items()}
        self.groups, self.units, self.series, self.conc = {}, {}, {}, {}
        if not self.rebuild_groups():
            self._sync_files()
            self.apply_series_widgets()
            self.render()                                    # ohne Serie: Tabelle, SI-Zeile, Methodentext der alten Datei leeren
            self.push_undo()                                 # ε ist schon ersetzt: Rückgängig muss das erreichen
            if missing and self._tab_keys[self.main_tabs.currentIndex()] != "eps":
                self.mark_tab("eps")                         # aus einem anderen Tab: dort bleiben, Ziel nur nennen;
                self.steps.reveal(self.sec_conc)             # der Klappbereich im (verborgenen) ε-Tab geht trotzdem auf
                self.sec_conc.btn.setChecked(True)
                self.notify(T("conc_enter_elsewhere"), [(T("conc_enter_link"), self.edit_concentrations)])
            elif missing:                                    # Konzentrationen fehlen: im Tab eintragen statt Fehlermeldung
                self.edit_concentrations()
                self.statusBar().showMessage(T("conc_enter"), 10000)
            else:
                self.error(T("conc_none"))
            return False
        self._sync_files()
        self.apply_compound_defaults(only_empty=True)   # Messdaten geladen (auch beim Öffnen): nur leere Serien füllen
        self.apply_globals()
        self.apply_series_widgets()
        self.render()
        return True

    def _reading_changed(self):
        """Was bis 1.5.1 in diesen Messdaten falsch gelesen wurde: „names“ (Probennamen), „comma“ (Dezimalkomma)."""
        return [k for k, hit in (
            ("names", any(s_["parsed"] != core.parse_sample_name_v1(s_["name"]) for s_ in self.samples)),
            ("comma", any(s_.get("quoted_comma") for s_ in self.samples))) if hit]

    def _check_reading(self, series):
        """Gespeicherte Verbindung einer früheren Version: Lesefehler gilt sofort als korrigiert, mit bleibendem Hinweis im
        Tab (`_eps_notes`). Ist der Name nicht eindeutig, bleibt der bisherige Wert als Eintrag stehen. series: gespeicherte
        Einstellungen je Serie; heißt die Serie jetzt anders („S“ -> „S 1mm cell“), gelten sie auch dort."""
        for kind in self._reading_changed():
            if kind in self._eps_fixes:
                continue
            old = {s_["key"]: core.parse_sample_name_v1(s_["name"]) for s_ in self.samples
                   if not {"conc", "skip"} & set(self.conc.get(s_["key"]) or {})}
            now = {s_["key"]: s_["parsed"] for s_ in self.samples}
            hit = [k for k, v in old.items() if v != now[k]]
            if kind == "names":
                for k in hit:
                    if now[k] is None:
                        g, c, u = old[k]
                        self.conc[k] = dict(self.conc.get(k) or {}, conc=c, unit=u, series=g)
                    elif old[k] and old[k][0] in series:
                        series.setdefault(now[k][0], {a: v for a, v in series[old[k][0]].items() if a not in SERIES_DATA_KEYS})
            self._eps_fixes[kind] = "new" if kind == "comma" or hit else "seen"

    def _eps_notes(self):
        """Bleibende Hinweise zu gespeicherten Auswertungen -> [(Text, Klick-Ziel, Linktext)]."""
        out = []
        if self._eps_fixes.get("names") == "new":
            fixed, kept = [], []
            for s_ in self.samples:
                o, v1 = self.conc.get(s_["key"]) or {}, core.parse_sample_name_v1(s_["name"])
                if s_["parsed"] == v1 or o.get("skip"):
                    continue
                if s_["parsed"] and not o.get("conc"):
                    fixed.append(f"{s_['key']} = {s_['parsed'][1]:g} {core.unit_text(s_['parsed'][2])}")
                elif v1 and (o.get("conc"), o.get("unit")) == v1[1:]:
                    kept.append(f"{s_['key']} = {v1[1]:g} {core.unit_text(v1[2])}")
            for key, names in (("eps_fixed_names", fixed), ("eps_kept_names", kept)):
                if names:
                    out.append((T(key, l="; ".join(names[:6]) + (" …" if len(names) > 6 else "")), "seen", T("eps_fixed_seen")))
        if self._eps_fixes.get("comma") == "new":
            out.append((T("eps_fixed_comma"), "seen", T("eps_fixed_seen")))
        if self.glob.get("baseline") == "manual" and self.glob.get("bl_rule") != 2:
            out.append((T("rule_old_bl"), "bl_rule", T("rule_again")))
        if self.glob.get("band_pos") != "raw":
            what = [f"{g + ': ' if len(self.groups) > 1 else ''}λ {a} → {c} nm, {sym} {b} → {d}"
                    for g, sym, rows in self.band_changes() for a, b, c, d in rows]
            if what:                                     # nur wenn sich eine angezeigte Zahl ändern würde
                out.append((T("band_pos_old", what="; ".join(what[:8]) + (" …" if len(what) > 8 else "")), "band_pos", T("band_pos_again")))
        return out

    def band_changes(self, move=False):
        """Was „Neu bestimmen“ an den Bandenlagen ändern würde -> [(Serie, ε oder a, [(λ alt, ε alt, λ neu, ε neu)])]; move:
        dabei die Einstellungen der verschobenen Banden mitnehmen."""
        from elucida.core import band_position as BPOS
        own = ("band_cutoff", "band_hidden", "mw")
        key = json.dumps([self.csv_paths, self.glob, self.conc, self.compound, {g: [st.get(k) for k in own] for g, st in self.series.items()}],
                         sort_keys=True, default=str)
        hit = self.__dict__.get("_band_changes")
        if hit and hit[0] == key and not move:
            return hit[1]
        out, quiet = [], core.LOG
        core.LOG = lambda *a: None
        try:
            for g, spectra in self.groups.items():
                try:
                    cfg = self.make_cfg(g)
                    show = lambda r, c=cfg: " ± ".join(x for x in core.fmt_ve(r["eps"], r["eps_err"], max_decimals=core.eps_max_decimals(c))
                                                       if x) if r["fit"] else "–"       # noqa: E731
                    old, new = (core.prepare_series(dict(cfg, band_pos=k), spectra, g) for k in ("smooth", "raw"))
                    own_ = {k: copy.deepcopy(cfg[k]) for k in ("band_cutoff", "band_hidden") if cfg.get(k)}
                    if own_:                                 # eigene Grenze einer Bande wandert mit: gleich so rechnen
                        BPOS.move_keys(own_, (new[0].get("_band_pos") or {}).get("at") or {})
                        if "band_cutoff" in own_:
                            own_["band_cutoff"] = {int(k): v for k, v in own_["band_cutoff"].items()}
                        new = core.prepare_series(dict(cfg, band_pos="raw", **own_), spectra, g)
                    rows = BPOS.changes((old[0], old[2]), (new[0], new[2]), show)
                    if rows:
                        out.append((g, "ε" if core.conc_factor(cfg) else "a", rows))
                    if move:
                        BPOS.move_keys(self.series[g], (new[0].get("_band_pos") or {}).get("at") or {})
                except Exception:                                  # eine Serie ohne Auswertung: ihre Meldung steht schon im Tab
                    self.log_signal.emit(traceback.format_exc())
        finally:
            core.LOG = quiet
        self._band_changes = (key, out)
        return out

    def _eps_note_link(self, href):
        if href == "bl_rule":                            # neue Rechenregel erst auf Klick (E3), rückgängig wie jede Änderung
            self.glob["bl_rule"] = 2
        elif href == "band_pos":                         # Werte stehen im Hinweis; ein Rückgängig-Schritt
            self.band_changes(move=True)
            self.glob["band_pos"] = "raw"
        elif href == "seen":
            self._eps_fixes = dict.fromkeys(self._eps_fixes, "seen")
        self.render()

    def eps_files(self):
        """Messdateien des ε-Tabs, auch die beim Öffnen fehlenden oder abgelehnten (`_eps_held`)."""
        return self.csv_paths + [p for p in self._eps_held.get("files", []) if p not in self.csv_paths]

    def _eps_file_menu(self):
        """Papierkorb neben den Dateinamen: eine Datei sofort, sonst Auswahl."""
        RM.pick_menu(self.btn_file_off, [(Path(p).name, lambda p=p: self.remove_eps_file(p)) for p in self.eps_files()])

    def remove_eps_file(self, path):
        """Eine Messdatei aus der ε-Auswertung nehmen: ihre Proben, Konzentrationen und Serien ohne weitere Proben gehen mit.
        Die Proben der übrigen Dateien behalten ihre Angaben, auch wenn sich ihr Schlüssel ändert (bei mehreren Dateien
        trägt er den Dateinamen)."""
        samples = list(self.samples)

        def drop(state):
            eps = state["eps"]
            files, conc, series = eps["files"], eps.get("conc") or {}, eps.get("series") or {}
            if path not in files:
                return False
            rest = [p for p in files if p != path]
            by_file = {p: [s_["key"] for s_ in samples if Path(s_["file"]) == Path(p)] for p in files}
            stem = Path(files[0]).stem                    # Vorgabe der Serie (`core.group_samples`): Name der ersten Datei
            try:
                new = core.read_samples(rest) if rest else []
            except Exception:                              # übrige fehlt oder ist unlesbar: Schlüssel bleiben, wie sie sind
                new = None
            if new is None:
                gone = set(by_file[path])
                conc = {k: o for k, o in conc.items() if k not in gone and not k.startswith(Path(path).stem + ": ")}
            else:
                left, out = {p: list(ks) for p, ks in by_file.items()}, {}
                for s_ in new:
                    p = next(x for x in rest if Path(x) == Path(s_["file"]))
                    old = left[p].pop(0) if left[p] else f"{Path(p).stem}: {s_['name']}" if len(files) > 1 else s_["key"]
                    if old in conc:
                        o = dict(conc[old])
                        if o.get("conc") and not o.get("series"):
                            o["series"] = stem
                        out[s_["key"]] = o
                conc = out
                try:
                    groups = core.group_samples(new, conc, stem)[0]
                    series = {g: st for g, st in series.items() if g in groups or samples and g not in self.groups}
                except ValueError:                         # Einheiten der übrigen noch gemischt: ihre Serien bleiben
                    pass
            eps.update(files=rest, conc=conc, series=series if rest else {})
            if not rest:
                eps["current"] = None
        return RM.remove_state(self, drop, Path(path).name)

    def edit_concentrations(self):
        """Klappbereich „Konzentrationen eingeben“ in der Karte Daten zeigen (bis 2.7.1 ein Dialog)."""
        if not self.samples:
            self.error(T("load_first"))
            return False
        self.main_tabs.setCurrentIndex(self._tab_keys.index("eps"))
        self.steps.reveal(self.sec_conc)
        self.sec_conc.btn.setChecked(True)
        return True

    def rebuild_groups(self):
        """Serien aus Proben + Konzentrationen neu bilden; Einstellungen je Serie bleiben."""
        try:
            groups, units, missing = core.group_samples(self.samples, self.conc, Path(self.csv_path).stem)
        except ValueError as e:
            self.error(str(e))
            return False
        for k in missing:
            self.log_signal.emit("  " + T("no_conc_in_name", name=k))
        self.groups, self.units = groups, units
        kept = self.__dict__.get("_series_kept") or {}
        for g in groups:
            self.series.setdefault(g, {"mw": None, "structure": None, "photo": None, "bg": "auto",
                                       "layout": {}, "structure_asset": None, "photo_asset": None,
                                       "chem_info": "", "chem_warn": False,
                                       "struct_w": 17.0, "photo_w": 9.0, "band_cutoff": {},
                                       "band_hidden": [], **kept.get(g, {})})
        if groups:                                     # übernommen (auch erst nach dem Eintragen der Konzentrationen)
            self._series_kept = None
        if self.current not in groups:
            self.current = next(iter(groups), None)
        self.cmb_series.blockSignals(True)
        self.fill_series_combo(groups)
        self.cmb_series.blockSignals(False)
        log_names = ", ".join(groups) or "–"
        self.log_signal.emit(T("cary_series", name=Path(self.csv_path).name, s=log_names))
        return bool(groups)

    def restart_file(self):
        """Eingaben zu den aktuellen Messdateien verwerfen (Konzentrationen, Serien-Einstellungen)."""
        if not self.csv_path:
            return self.error(T("load_first"))
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            ans = QMessageBox.question(self, T("act_restart").rstrip("…"),
                                       T("restart_q", name=self.files_label()))
            if ans != QMessageBox.Yes:
                return False
        paths = list(self.csv_paths)
        self.glob = dict(DEFAULT_GLOB)
        self.series, self.conc, self.current = {}, {}, None
        return self.open_files(paths)

    # ------------------------------------------------------------ Projekt
    def get_state(self):
        """Gesamter Zustand aller Tabs (serialisierbar) – für Projektdatei und Undo."""
        if hasattr(self, "sp_d"):
            self.collect_globals()
        keys = ("mw", "structure", "photo", "bg", "layout", "struct_w", "photo_w", "band_cutoff", "band_hidden",
                "color_c", "solvent", "no_structure")
        held = self._eps_held
        out = {"eps": {"files": list(self.csv_paths) + [p for p in held.get("files", []) if p not in self.csv_paths],
                        "glob": dict(self.glob), "conc": self.conc,
                        "series": dict(held.get("series", {}),
                                       **{g: dict({k: st.get(k) for k in keys},   # eigene Labeltexte nur, wenn gesetzt
                                                  **{k: st[k] for k in ("label_over", "text_over", "extra_labels") if st.get(k)})
                                          for g, st in self.series.items()}),
                        "current": self.current,
                        **({"fixes": dict(self._eps_fixes)} if self._eps_fixes else {})},
                "overlay": self.ov_state, "uvkin": self.uvkin_state, "fluo": self.fl_state, "cv": self.cv_state, "sec": self.sec_state, "hcell": self.hcell_state, "epr": self.epr_state,
                "irms": self.irms_state, "hrms": self.hrms_state, "hplc": self.hplc_state, "xray": self.xray_state,
                "dft": self.dft_state, "other": self.other_state, "nmr": self.nmr_state, "syn": self.syn_state,
                "export": self.export_state, "compound": dict(self.compound),
                "tab": self._tab_key,
                "text": dict(self.text_fmt), "text_tabs": {k: dict(v) for k, v in self.tab_fmt.items()},
                **({"colors": dict(self.curve_colors)} if self.curve_colors else {})}
        for st in out.values():                        # Linien standen kurz (Zwischenstand vor 1.3.0) im Tab: verwaist
            if isinstance(st, dict) and st is not out["text"]:
                for k in TABS.LINE_DEFAULTS:
                    st.pop(k, None)
        return out

    def _changed_parts(self, state):
        """Teile des Zustands (eps, cv, xray, tab …), die sich gegenüber der Oberfläche unterscheiden. Verbindung oder
        Textformat wirken auf alle Tabs und ε: dann gelten alle als geändert (ohne das Fenster neu zu bauen)."""
        prev = json.loads(self._snap())
        dump = lambda v: json.dumps(v, sort_keys=True, default=str)       # noqa: E731
        changed = {k for k in set(prev) | set(state) if dump(prev.get(k)) != dump(state.get(k))}
        if changed & {"compound", "text", "colors"}:
            changed |= set(self._TAB_BUILD_ORDER) | {"eps"}
        elif "text_tabs" in changed:                     # eigenes Textformat einzelner Tabs: nur diese
            a, b = prev.get("text_tabs") or {}, state.get("text_tabs") or {}
            own = {k for k in {*a, *b} if dump(a.get(k)) != dump(b.get(k))}
            changed |= {"eps"} if "epsilon" in own else set()
            changed |= {k for k in self._TAB_BUILD_ORDER if self._built(k) and getattr(self.__dict__[self._tab_spec(k)[0]], "STATE_KEY", None) in own}
        rules = lambda s: PRE.chosen((s.get("export") or {}).get(SIDOC.KEY), "rules")     # noqa: E731
        if "export" in changed and rules(prev) != rules(state):      # Datenregeln der SI: Grenzen in HRMS und EA
            changed |= {"hrms", "irms"}
        return changed

    # Tabs, die manches ohne Neuaufbau zurücknehmen (`take_back`): Lage und Text im Bild, im DFT-Tab auch Ansicht und Darstellung
    _TAKES_BACK = frozenset(("overlay", "fluo", "uvkin", "cv", "sec", "hcell", "epr", "hrms", "irms", "hplc", "dft"))

    def _taken_back(self, state, changed):
        """Rückgängig/Wiederholen im offenen Tab, das dieser selbst übernimmt und zeichnet. Sonst wird er neu gebaut: Felder lesen
        ihren Wert nur beim Aufbau, ein veraltetes Feld überschriebe den Zustand bei der nächsten Eingabe."""
        key = self._tab_keys[self.main_tabs.currentIndex()] if changed and self._restoring else None
        if key not in self._TAKES_BACK or changed != {key} or key in self._lazy or state.get("tab") != key or getattr(self, "_relazy", False):
            return False
        tab = self.__dict__[self._tab_spec(key)[0]]
        return tab.isVisible() and tab.F is not None and not tab.stale and tab.take_back(state.get(key) or {})

    def set_state(self, state, partial=False):
        """Zustand übernehmen (Projekt laden, Undo/Redo). partial (Rückgängig/Wiederholen): nur geänderte Tabs neu
        aufbauen, ε nur nachziehen, statt der ganzen Oberfläche (build_ui, ~1,2 s im Beispielprojekt)."""
        if not self.save_drawings():
            return
        state = json.loads(json.dumps(state))          # entkoppeln
        if state.get("hrms") is None:                  # Projekte vor 1.21: MS-Teil stand im Tab IR + MS
            ir = state.get("irms") or {}
            state["hrms"] = {k: ir[k] for k in ("ms_file", "ms_raw", "ms_rt", "adduct", "found") if k in ir}
        changed = self._changed_parts(state) if partial and getattr(self, "main_tabs", None) is not None else None
        eps_changed = changed is None or "eps" in changed
        eps = state.get("eps") or {}
        old_series = self.series
        if eps_changed:
            self._eps_wait = None                     # Bild der bisherigen Serie: wird nicht mehr gebraucht
            self.glob = dict(DEFAULT_GLOB, **(eps.get("glob") or {}))
            if eps.get("files") and "band_pos" not in (eps.get("glob") or {}):
                self.glob.pop("band_pos")                  # ausgewertet, bevor es die Angabe gab: Werte bleiben, Hinweis im Tab
            self.conc = eps.get("conc") or {}
            self._eps_fixes = dict(eps.get("fixes") or {})
            files = list(eps.get("files") or [])
            # alle oder keine: bei mehreren Dateien tragen die Probenschlüssel (Konzentrationen) den Dateinamen
            self.csv_paths = files if all(Path(p).exists() for p in files) else []
            self.csv_path = self.csv_paths[0] if self.csv_paths else None
            self._eps_held = {"files": [p for p in files if p not in self.csv_paths]}
            self.groups, self.units, self.series, self.samples = {}, {}, {}, []
        if self._taken_back(state, changed):
            return
        for key in self._TAB_BUILD_ORDER:
            # unveränderte Tabs behalten ihre Objekte (nicht neu gebaute Tabs halten Verweise)
            if changed is None or key in changed:
                if self.__dict__.get(self._tab_spec(key)[0]) is not None:
                    self.__dict__[self._tab_spec(key)[0]].stale = True   # zeichnet er noch einmal, rechnet er nichts um
                st_ = getattr(self, self._tab_spec(key)[2])
                st_.clear()
                st_.update(state.get(key) or {})
        self.compound = dict(state.get("compound") or {})
        self.text_fmt = dict(core.TEXT_DEFAULTS, **(state.get("text") or {}))
        self.tab_fmt = {k: dict(v) for k, v in (state.get("text_tabs") or {}).items()}
        self.curve_colors = dict(state.get("colors") or {})
        if changed is not None:
            self.sync_text_cards()                     # ε-Karte bleibt beim Rückgängig stehen, die anderen werden neu gebaut
        tab = state.get("tab", "syn")
        if isinstance(tab, int):                         # bis 1.23 gespeichert als Position (alte Reihenfolge)
            old = ("eps", "overlay", "fluo", "cv", "sec", "epr", "hrms", "irms", "xray", "dft")
            tab = old[tab] if 0 <= tab < len(old) else "syn"
        self._tab_key = tab
        if changed is None:
            self.current = eps.get("current")
            self.build_ui()
        else:
            for key in self._TAB_BUILD_ORDER:          # feste Reihenfolge wie beim Aufbau (DFT liest X-Ray)
                if key in changed:
                    self._replace_or_drop(key, tab)
            if "tab" in changed and tab in self._tab_keys:
                self.main_tabs.setCurrentIndex(self._tab_keys.index(tab))
            if not eps_changed:
                return
            self.current = eps.get("current")
            self.cmb_series.blockSignals(True)
            self.cmb_series.clear()
            self.cmb_series.blockSignals(False)
            self._sync_files()
        self._eps_error = None
        key = ("samples_multi", tuple(self.csv_paths))
        if self.csv_paths and key not in self.extra_cache:
            try:
                self.extra_cache[key] = core.read_samples(self.csv_paths)
            except Exception as ex:   # gespeicherte Datei, die der Leser ablehnt: wie fehlende Dateien unverändert behalten
                self._eps_error = (self.csv_paths[0] if len(self.csv_paths) == 1 else None, ex)
                self._eps_held["files"] = list(eps.get("files") or [])
                self.csv_paths, self.csv_path = [], None
                self.log_signal.emit(f"{T('err_title')}: {ex}")
                self.statusBar().showMessage(f"{T('err_title')}: {ex}", 12000)
        if self.csv_paths:
            self.samples = self.extra_cache[key]
            self._check_reading(eps.setdefault("series", {}))
            self.rebuild_groups()
            for g, sd in (eps.get("series") or {}).items():
                if g not in self.series:
                    continue
                st = self.series[g]
                for k, v in sd.items():
                    if v is not None and k not in ("structure", "photo"):
                        st[k] = v
                st["layout"] = st.get("layout") or {}
                if st.get("no_structure"):                  # „Struktur im Bild“ abgewählt: Vorgabe der Verbindung zurücknehmen
                    st.update(structure=None, structure_asset=None)
                old = old_series.get(g) or {}
                for kind, setter in (("structure", self.set_structure), ("photo", self.set_photo)):
                    p = sd.get(kind)
                    if p and Path(p).exists() and (kind == "photo" or PRJ.has_structure(p)):
                        if old.get(kind) == p and old.get(kind + "_asset") is not None:
                            st[kind], st[kind + "_asset"] = p, old[kind + "_asset"]   # wiederverwenden
                            if kind == "structure":
                                st["chem_info"], st["chem_warn"] = old.get("chem_info", ""), old.get("chem_warn")
                        elif kind == "structure":
                            setter(p, g, render=False, sync=True, autofill_mw=False)
                        else:
                            setter(p, g, render=False, sync=True)
            if self.current not in self.groups:
                self.current = next(iter(self.groups), None)
            self.cmb_series.blockSignals(True)
            self.cmb_series.setCurrentIndex(self.cmb_series.findData(self.current))
            self.cmb_series.blockSignals(False)
            self._sync_files()
        self._eps_held["series"] = {g: sd for g, sd in (eps.get("series") or {}).items() if g not in self.series}
        self.apply_globals()
        self.apply_series_widgets()
        if changed is not None:                        # ohne Neuaufbau: Anleitung/Abbildung selbst umschalten
            self.preview_stack.setCurrentIndex(1 if self.current and self.current in self.groups else 0)
            self._update_sections()
        if self.csv_paths:
            self.render()
        else:
            self.fig.clear()
            self.canvas.draw_idle()
            self.clear_results()                           # nichts von der zuvor geöffneten Verbindung stehen lassen

    def _snap(self):
        return json.dumps(self.get_state(), sort_keys=True, default=str)

    def _init_undo(self):
        self._undo, self._redo = [self._snap()], []
        self._saved_snap = self._undo[0]
        self._update_undo_actions()
        self.update_title()

    def push_undo(self):
        if self._restoring or self.removal.busy or not self._undo:
            return
        snap = self._snap()
        if snap != self._undo[-1]:
            no_tab = lambda s: dict(json.loads(s), tab=None)       # noqa: E731
            if no_tab(snap) == no_tab(self._undo[-1]):         # nur der offene Tab anders: kein eigener Schritt
                self._undo[-1] = snap
            else:
                self._undo.append(snap)
                del self._undo[:-200]
                self._redo.clear()
                self.removal.reset()                       # nichts mehr zu wiederholen
            self._update_undo_actions()
            self.update_title()
            if self.project_dir:
                self.autosave_timer.start()

    def _restore(self, snap):
        self._restoring = True
        self._series_kept = None
        state = json.loads(snap)
        # im offenen Tab bleiben; betrifft die Änderung nur andere Tabs, deren ersten zeigen (Nutzerwunsch P9 R1)
        ch = self._changed_parts(state)
        state["tab"] = next((k for k in self._TAB_ORDER if k in ch), self._tab_key) \
            if self._tab_key not in ch else self._tab_key
        self.set_state(state, partial=True)
        self.removal.end.start()                        # _end_restore erst nach dem Neuzeichnen aller Tabs

    def _end_restore(self):
        self._restoring = False
        if self._undo:
            self._undo[-1] = self._snap()              # tatsächlichen Zustand übernehmen
        self._update_undo_actions()
        self.update_title()
        if self.project_dir:
            if WARM.ON:
                self.warmer.start()                    # verborgene Tabs, die jetzt wieder Platzhalter sind
            self.autosave_timer.start()                # Undo/Redo-Stand ebenfalls speichern

    def _load_state_into_ui(self, state, relazy=False):
        """Projekt/neues Projekt: Zustand setzen, Undo-Verlauf nach dem Neuzeichnen neu beginnen. relazy: andere oder
        keine Verbindung -> verborgene Tabs als Platzhalter (replace_tab), statt jeden gebauten Tab neu aufzubauen."""
        self._series_kept = None                       # Serien-Einstellungen gehörten den vorigen Messdaten
        self._restoring = True
        self._relazy = relazy
        try:
            self.set_state(state, partial=True)        # Fenster bleibt, nur Tabs und ε (statt build_ui)
        finally:
            self._relazy = False
        self.removal.loaded.start()                    # _after_load

    def _after_load(self):
        if self.__dict__.get("_demo_building"):       # Bau des Beispielprojekts verarbeitet Ereignisse: Undo und
            return self.removal.loaded.start()        # Autosave erst danach, wie ohne Zwischenschritte
        self._restoring = False
        self._init_undo()
        self._save_late()

    def _save_late(self):
        """Dateien, die noch während des Öffnens ins Projekt kamen (gleich nach dem Anlegen abgelegt), stehen schon im ersten
        Schnappschuss und gelten nie als Änderung: hier ausdrücklich speichern, sonst fehlten sie nach dem Schließen."""
        if self._late_import and self._late_import == self.project_dir:
            self.autosave(force=True)
        self._late_import = None

    def undo(self):
        if self.__dict__.get("_folder_job"): return         # Vorschau offen: die Verbindung darunter ist nicht zu sehen
        path = self.active_reaction_path()
        if path: return path.undo(-1)
        cmp_ = self.active_comparison() or self.active_si_structure()
        if cmp_: return cmp_.undo(-1)
        tabs = (self.__dict__.get(self._tab_spec(k)[0]) for k in self._TAB_BUILD_ORDER)
        if any(hasattr(t, "timer") and t.timer.isActive() for t in tabs):
            self.push_undo()                           # Änderung, deren Vorschau noch aussteht: sonst ein Schritt zu weit
        if len(self._undo) > 1 and self.removal.before_restore(self._undo[-2]):
            self._redo.append(self._undo.pop())
            self._restore(self._undo[-1])

    def redo(self):
        if self.__dict__.get("_folder_job"): return
        path = self.active_reaction_path()
        if path: return path.undo(1)
        cmp_ = self.active_comparison() or self.active_si_structure()
        if cmp_: return cmp_.undo(1)
        if self._redo and self.removal.before_restore(self._redo[-1], redo=True):
            self._undo.append(self._redo.pop())
            self._restore(self._undo[-1])

    def active_reaction_path(self):
        page = self.__dict__.get('pub_page')
        center = self.__dict__.get('center')
        if page and center and center.currentWidget() is page and page.project_tabs.currentWidget() is page.paths_page:
            return page.path_workspace
        return None

    def active_comparison(self):
        """Offener Vergleich auf der Projektseite: Rückgängig/Wiederholen gelten dann ihm (nie den Verbindungen)."""
        page = self.__dict__.get('pub_page')
        center = self.__dict__.get('center')
        if page and center and center.currentWidget() is page and page.project_tabs.currentWidget() is page.compare_page \
                and page.compare_page.item is not None:
            return page.compare_page
        return None

    def active_si_structure(self):
        """Seite „SI-Aufbau“ des Projekts: Rückgängig/Wiederholen gelten dann dem Aufbau (nie den Verbindungen)."""
        page = self.__dict__.get('pub_page')
        center = self.__dict__.get('center')
        exp = page.__dict__.get("export_page") if page else None
        return exp if exp is not None and center and center.currentWidget() is page and page.project_tabs.currentWidget() is exp \
            and getattr(exp, "si_open", False) else None

    def _update_undo_actions(self):
        from elucida.tabs import xray as XRAY
        XRAY.sync_view_buttons()                       # „Startansicht“ grau, wenn schon automatisch (1.5.0)
        if hasattr(self, "act_undo"):
            path = bool(self.active_reaction_path())
            cmp_ = self.active_comparison() or self.active_si_structure()
            self.act_undo.setEnabled(path or (cmp_.can_undo(-1) if cmp_ else len(self._undo) > 1))
            self.act_redo.setEnabled(path or (cmp_.can_undo(1) if cmp_ else bool(self._redo)))

    def is_dirty(self):
        if self._restoring:
            return False
        return bool(self._undo) and self._undo[-1] != self._saved_snap

    _recent_filter, _recent_limit, _search_pub = "all", 20, None

    def _set_filter(self, b):
        self._recent_filter, self._recent_limit = b.property("filter"), 20
        if self.publication_dir:                        # Seitenleiste auf der Projektseite: zurück zur Übersicht
            self.go_home()
        else:
            self.fill_recent_list()

    def _more_recent(self):
        self._recent_limit += 20
        self.fill_recent_list()

    def _set_view(self, view):
        self.settings.setValue("welcome/view", view)
        self._sync_view_buttons(view)
        self.fill_recent_list()

    def _sync_view_buttons(self, view):
        for k, b in self.view_buttons.items():
            b.setChecked(k == view)

    def compound_infos(self, flt, index=None):
        """Verbindungen für die Liste des Startbildschirms, neueste zuerst: all = alle bekannten Projekte + zuletzt
        geöffnete, recent = zuletzt geöffnete, incomplete = Checkliste offen, sample = Substanz übrig."""
        from elucida.app import welcome as WEL
        from elucida.app import publication as PUB
        if flt == "recent":
            infos = [i for i in (WEL.project_info(p) for p in self.recent()) if i is not None]
            for info in infos:
                pub = PUB.publication_of(info["path"])
                if pub is not None:
                    info["publication"] = re.sub(r"<[^>]+>", "", PUB.paper_title(PUB.load(pub))) or pub.name
            return infos
        infos = sorted(self.search_index() if index is None else index, key=lambda i: i["modified"], reverse=True)
        if flt == "incomplete":
            infos = [i for i in infos if i["check"]["missing"]]
        elif flt == "sample":
            infos = [i for i in infos if i.get("sample")]
        return infos

    def sidebar(self):
        """Linke Spalte von Übersicht und Projektseite: Filter der Verbindungen, Projekte, Hilfe, Erscheinungsbild."""
        from PySide6.QtWidgets import QButtonGroup
        from elucida.app import welcome as WEL
        side = QFrame(objectName="sideBar")
        side.setFixedWidth(WEL.SIDE_W)
        v = QVBoxLayout(side)
        # macOS: Ampelknöpfe liegen darüber. Windows/Linux: Marke ganz oben links auf der Höhe der Werkzeugleiste
        # (dort, wo unter macOS die Ampelknöpfe sitzen; Nutzerwunsch)
        v.setContentsMargins(10, 44 if self._mac_title else (STYLE.TOOLBAR_H - 26) // 2, 10, 12)
        v.setSpacing(2)
        if self._mac_title:
            side.installEventFilter(MAC.TitleDrag(self))
        brand = QHBoxLayout()
        brand.setContentsMargins(8, 0, 0, 0)
        brand.setSpacing(10)
        icon = self.app_icon()
        if icon.exists():
            lb = self._side_logo = QLabel()
            lb.setPixmap(QIcon(str(icon)).pixmap(26, 26))
            brand.addWidget(lb)
        brand.addWidget(QLabel(APP_NAME, objectName="sideBrand"), 1)
        v.addLayout(brand)
        v.addSpacing(14)
        v.addWidget(QLabel(T("side_library"), objectName="sideCap"))
        self.grp_filter = QButtonGroup(self)
        self.grp_filter.setExclusive(False)               # keine Auswahl, wenn ein Projekt offen ist (_sync_side)
        for k, ic in zip(WELCOME_FILTERS, ("grid", "clock", "open_check", "flask")):
            b = WEL.SideRow(T("welcome_f_" + k), icon=ic)
            b.setProperty("filter", k)
            self.grp_filter.addButton(b)
            v.addWidget(b)
        self.grp_filter.buttonClicked.connect(self._set_filter)
        v.addSpacing(14)
        self.lbl_side_pubs = QLabel(T("welcome_publications"), objectName="sideCap")
        v.addWidget(self.lbl_side_pubs)
        inner = QWidget()
        self.side_pubs = QVBoxLayout(inner)
        self.side_pubs.setContentsMargins(0, 0, 0, 0)
        self.side_pubs.setSpacing(2)
        self.side_pubs.setAlignment(Qt.AlignTop)
        sa = QScrollArea()
        sa.setWidget(inner)
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setFocusPolicy(Qt.NoFocus)                       # Halte sind die Einträge
        v.addWidget(sa, 1)
        dark = STYLE._mode == "dark"
        for text, ic, slot in ((T("side_quickstart"), "help", self.show_quickstart),
                               (T("side_demo"), "flask", self.open_demo_publication),
                               (T("welcome_theme_light" if dark else "welcome_theme_dark"), "theme",
                                lambda: self.switch_theme("light" if STYLE._mode == "dark" else "dark"))):
            b = WEL.SideRow(text, icon=ic, checkable=False)
            b.clicked.connect(lambda _=False, f=slot: f())
            v.addWidget(b)
        self._side_theme = b                            # Text nennt das andere Design (switch_theme an Ort)
        return side

    def welcome_page(self):
        """Übersicht: Verbindungen als Galerie oder Matrix (zuletzt geänderte zuerst, Rechtsklick-Menü). Suche, Ansicht,
        Öffnen und Neu sitzen in der Werkzeugleiste, Filter und Projekte in der Seitenleiste."""
        from PySide6.QtWidgets import QButtonGroup
        from elucida.app import welcome as WEL
        from elucida.app.publication_view import add_card
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(28, 24, 28, 12)
        v.setSpacing(2)
        self.lbl_recent = QLabel(objectName="pageTitle")
        v.addWidget(self.lbl_recent)
        self.lbl_recent_sub = QLabel(objectName="pageSub")
        v.addWidget(self.lbl_recent_sub)
        v.addSpacing(14)
        self.recent_box = WEL.Gallery()
        self.list_head = WEL.MatrixHeader()
        inner = QWidget()
        iv = QVBoxLayout(inner)
        iv.setContentsMargins(0, 0, 0, 0)
        iv.addWidget(self.recent_box)
        self.btn_more = QPushButton(T("welcome_more"))
        self.btn_more.clicked.connect(self._more_recent)
        iv.addWidget(self.btn_more, 0, Qt.AlignHCenter)
        iv.addStretch(1)
        sa = QScrollArea()
        sa.setWidget(inner)
        sa.setWidgetResizable(True)
        sa.setFrameShape(QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sa.setFocusPolicy(Qt.NoFocus)                       # Halte sind die Einträge
        v.addWidget(sa, 1)
        self.lbl_recent_empty = QLabel(T("recent_none"), wordWrap=True, alignment=Qt.AlignCenter)
        self.lbl_recent_empty.setStyleSheet(HINT_CSS + " padding: 24px;")
        v.addWidget(self.lbl_recent_empty)
        self.add_compound = add_card(T("pub_new_compound"), T("welcome_add_hint"), WEL.CARD_H)
        self.add_compound.clicked.connect(lambda: self.new_project())
        self.add_compound.hide()
        self.start_cards = []                                # leere Übersicht: die drei Wege hinein
        for key, ic, fn in (("new", "add", self.new_project), ("folder", "open", lambda: self.folder_import("new")),
                            ("demo", "flask", self.open_demo_publication)):
            b = add_card(T("pub_new_compound" if key == "new" else f"start_{key}"), T(f"start_{key}_hint"), WEL.CARD_H, ic)
            b.clicked.connect(lambda _=False, f=fn: f())
            b.hide()
            self.start_cards.append(b)
        # Werkzeugleiste
        self.ed_recent = QLineEdit(objectName="searchField", accessibleName=T("acc_search"))   # Suche über alle Verbindungen aller bekannten Projekte
        self.ed_recent.setPlaceholderText(T("welcome_search_ph"))
        self.ed_recent.setToolTip(T("recent_search_ph"))
        self.ed_recent.setClearButtonEnabled(True)
        self.ed_recent.setMinimumWidth(200)
        self.ed_recent.setFixedHeight(30)
        self.ed_recent.setMaximumWidth(420)
        self.ed_recent.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        lupe = QLabel(self.ed_recent)                       # eigenes Symbol: genau mittig in der Höhe
        lupe.setPixmap(STYLE.pixmap("search", 16, "text2"))
        lupe.setFixedSize(16, 16)
        lupe.move(10, 7)
        lupe.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.ed_recent.setTextMargins(22, 0, 0, 0)
        self.ed_recent.textChanged.connect(self._filter_recent)
        self._act_search = self.toolbar.insertWidget(self._tb_left, self.ed_recent)
        seg = QFrame(objectName="seg")
        seg.setFixedHeight(30)
        sg = QHBoxLayout(seg)
        sg.setContentsMargins(2, 2, 2, 2)
        sg.setSpacing(0)
        view = self.settings.value("welcome/view", "gallery")
        self.view_buttons = {}
        grp = QButtonGroup(seg)
        for k, key in (("gallery", "welcome_gallery"), ("list", "welcome_list")):
            b = QPushButton(T(key), objectName="segBtn", checkable=True)
            b.setFixedHeight(24)
            b.clicked.connect(lambda _=False, k=k: self._set_view(k))
            grp.addButton(b)
            sg.addWidget(b)
            self.view_buttons[k] = b
        self._sync_view_buttons(view)
        anchor = self._tb_edit[0]
        self._act_view = self.toolbar.insertWidget(anchor, seg)
        b_open = QPushButton(T("act_open_project"), objectName="barBtn")
        b_open.setFixedHeight(30)
        b_open.clicked.connect(self.open_project_dialog)
        self._act_open = self.toolbar.insertWidget(anchor, b_open)
        self.btn_new = QPushButton(T("welcome_new"), objectName="newBtn")
        self.btn_new.setFixedHeight(30)
        self.btn_new.setProperty("accent", True)
        m = QMenu(self.btn_new)
        m.setToolTipsVisible(True)
        for key, tip, fn in (("act_new_publication", "act_new_publication_tip", self.new_publication),
                             ("fi_act_new", "fi_act_new_tip", lambda: self.folder_import("new")),
                             ("act_new_project", None, self.new_project), ("act_quick", "act_quick_tip", self.quick_evaluation),
                             ("qc_new", "qc_new_tip", self.quick_compare)):        # 1.5.0: Schnellvergleich
            a = m.addAction(T(key), lambda f=fn: f())
            if tip:
                a.setToolTip(T(tip))
        self.btn_new.setMenu(m)
        self._act_new = self.toolbar.insertWidget(anchor, self.btn_new)
        self.recent_rows = []
        self.pub_rows = []
        self.fill_recent_list()
        return page

    def _sync_side(self):
        """Markierung der Seitenleiste: der Filter oder das offene Projekt."""
        cur = Path(self.publication_dir).resolve() if self.publication_dir else None
        for b in self.grp_filter.buttons():
            b.setChecked(cur is None and b.property("filter") == self._recent_filter)
        for r in self.pub_rows:
            r.setChecked(cur is not None and Path(r.info["path"]).resolve() == cur)

    def _show_recent(self, infos, add=True):
        """Karten bzw. Zeilen der Verbindungen zeigen; add: dahinter die Karte „Neue Verbindung“."""
        from elucida.app import welcome as WEL
        for r in self.recent_rows:
            r.hide()                                    # sonst erschiene eine eben erst eingefügte Karte als eigenes Fenster
            r.setParent(None)
            r.deleteLater()
        gallery = self.settings.value("welcome/view", "gallery") == "gallery"
        self.recent_rows = []
        for info in infos:
            row = (WEL.CompoundCard if gallery else WEL.RecentRow)(info)
            row.opened.connect(lambda p: self.open_later(p))
            row.setContextMenuPolicy(Qt.CustomContextMenu)
            row.customContextMenuRequested.connect(lambda pos, r=row: self._recent_menu(r, pos))
            self.recent_rows.append(row)
        add = add and gallery
        table = not gallery and bool(infos)
        self.recent_box.set_single(table)
        STYLE.set_shown(self.list_head, table)
        start = self.start_cards if add and self._nothing_yet else []
        for b in self.start_cards:
            STYLE.set_shown(b, bool(start))
        add = add and not start
        STYLE.set_shown(self.add_compound, add)
        self.recent_box.set_items(([self.list_head] if table else []) + self.recent_rows + start + ([self.add_compound] if add else []))

    def fill_recent_list(self):
        """Übersicht neu füllen: Projekte und Zähler der Seitenleiste, Verbindungen des gewählten Filters."""
        if getattr(self, "recent_box", None) is None:
            return
        self._search_cache = None                       # Suche neu aufbauen (Liste hat sich geändert)
        self.lbl_recent_empty.setText(T("recent_none"))
        from elucida.app import welcome as WEL
        from elucida.app.publication_view import PublicationTile, publication_info
        for r in self.pub_rows:
            r.hide()
            r.setParent(None)
            r.deleteLater()
        self.pub_rows = []
        pubs, seen = [], set()
        self._side_known = self.recent_publications()
        for p in self._side_known:                    # jeder Ordner einmal
            try:
                info = publication_info(p)
                key = Path(p).resolve()                # macOS: /var und /private/var sind derselbe Ordner
            except Exception:
                info = None
            if info is not None and key not in seen:
                seen.add(key)
                pubs.append(info)
        for info in pubs:
            row = PublicationTile(info)
            row.opened.connect(lambda p: self.open_publication(p))
            row.setContextMenuPolicy(Qt.CustomContextMenu)
            row.customContextMenuRequested.connect(lambda pos, r=row: self._pub_menu(r, pos))
            self.side_pubs.addWidget(row)
            self.pub_rows.append(row)
        self.lbl_side_pubs.setVisible(bool(pubs))
        index = self.search_index()
        counts = dict(all=len(index), incomplete=sum(1 for i in index if i["check"]["missing"]),
                      sample=sum(1 for i in index if i.get("sample")),
                      recent=sum(1 for p in self.recent() if WEL.PRJ.is_project(p) is not None))
        for b in self.grp_filter.buttons():
            b.count.setText(str(counts[b.property("filter")]))
        self._sync_side()
        infos = self.compound_infos(self._recent_filter, index)
        self._nothing_yet = not self.pub_rows and not any(counts.values())
        self._show_recent(infos[:self._recent_limit])
        self.btn_more.setVisible(len(infos) > self._recent_limit)
        self.lbl_recent.setText(T("welcome_f_" + self._recent_filter))
        self.lbl_recent_sub.setText(T("welcome_count" if len(infos) != 1 else "welcome_count_1", n=len(infos)) if infos else T("start_sub") if self._nothing_yet else "")
        self.lbl_recent_empty.setVisible(not infos and not self._nothing_yet)
        self._filter_recent(self.ed_recent.text())

    def focus_search(self):
        """Strg+F: in einem Projekt dessen Filter, sonst die Suche der Übersicht (offene Verbindung wird geschlossen
        – gespeichert ist sie ohnehin)."""
        if self.project_dir and self.publication_dir:
            self.go_publication()                       # Filter des Projekts (dieselbe Suche der Werkzeugleiste)
        elif self.project_dir:
            self.go_home()
        self.ed_recent.setFocus()
        self.ed_recent.selectAll()

    def search_index(self):
        """Alle Verbindungen der bekannten Projekte und die zuletzt geöffneten (ohne doppelte) für die Suche."""
        from elucida.app import welcome as WEL
        from elucida.app import publication as PUB
        out, seen = [], set()

        def add(path, pub_title=""):
            try:
                key = Path(path).resolve()
            except OSError:
                return
            if key in seen:
                return
            info = WEL.project_info(path)
            if info is None:
                return
            seen.add(key)
            if not pub_title:
                pp = PUB.publication_of(path)
                pub_title = (re.sub(r"<[^>]+>", "", PUB.paper_title(PUB.load(pp))) or pp.name) if pp else ""
            if pub_title:
                info["publication"] = pub_title
            out.append(info)
        for pub in self.recent_publications():
            if PUB.is_publication(pub) is None:
                continue
            title = re.sub(r"<[^>]+>", "", PUB.paper_title(PUB.load(pub))) or Path(pub).name
            data_ = PUB.load(pub)
            for d in PUB.sync(pub)[0]:
                add(d, title)
                g_ = PUB.group_name(pub, d, data_)
                if g_ and out and Path(out[-1]["path"]).resolve() == d.resolve():
                    out[-1]["group"] = g_
        for r in self.recent():
            add(r)
        return out

    def _filter_recent(self, text):
        """Leer: Übersicht wie immer. Sonst Treffer aus allen Verbindungen aller bekannten Projekte (+ Projekte, deren
        Titel passt) statt der Listen."""
        from elucida.app import welcome as WEL
        if self.publication_dir and not self.project_dir and getattr(self, "pub_page", None) is not None:
            self.pub_page.ed_filter.setText(text)       # Projektseite: dieselbe Suche filtert die Verbindungen
            return
        t = text.strip()
        if not t:
            if getattr(self, "_searching", False):
                self._searching = False
                self._search_cache = None
                self.fill_recent_list()
            return
        if not getattr(self, "_searching", False) or getattr(self, "_search_cache", None) is None:
            self._search_cache = self.search_index()
        self._searching = True
        for r in self.pub_rows:
            r.setVisible(r.matches(t))
        self.lbl_side_pubs.setVisible(any(r.matches(t) for r in self.pub_rows))
        hits = [i for i in self._search_cache if WEL.info_matches(i, t)][:60]
        self._show_recent(hits, add=False)
        self.btn_more.setVisible(False)
        self.lbl_recent.setText(T("search_hits"))
        self.lbl_recent_sub.setText(str(len(hits)))
        self.lbl_recent_empty.setText(T("search_none"))
        self.lbl_recent_empty.setVisible(not hits)

    def _recent_menu(self, row, pos):
        p = row.info["path"]
        m = QMenu(self)
        m.addAction(T("act_open_project"), lambda: self.open_later(p))
        m.addAction(T("recent_reveal"), lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(p)))
        m.addSeparator()
        if row.info.get("publication"):
            m.addAction(T("move_title"), lambda: self.move_compound(p))
            m.addAction(T("move_copy_title"), lambda: self.move_compound(p, copy=True))
        else:
            m.addAction(T("assign_title"), lambda: self.move_compound(p))
        m.addSeparator()
        m.addAction(T("recent_remove"), lambda: self.remove_recent(p))
        m.addAction(STYLE.icon("trash"), T("recent_trash"), lambda: self.trash_folder(p, publication=False))
        m.exec(row.mapToGlobal(pos))

    def _pub_menu(self, row, pos):
        p = row.info["path"]
        m = QMenu(self)
        m.addAction(T("act_open_project"), lambda: self.open_publication(p))
        m.addAction(T("recent_reveal"), lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(p)))
        m.addSeparator()
        m.addAction(T("recent_remove"), lambda: self.remove_recent_publication(p))
        m.addAction(STYLE.icon("trash"), T("recent_trash"), lambda: self.trash_folder(p, publication=True))
        m.exec(row.mapToGlobal(pos))

    def remove_recent_publication(self, pdir):
        """Projekt aus der Liste nehmen (der Ordner bleibt unberührt)."""
        self.settings.setValue("recent_publications",
                               json.dumps([r for r in self.recent_publications() if r != str(pdir)]))
        self.fill_recent_list()

    @staticmethod
    def folder_stats(path):
        """-> (Dateien, Bytes) eines Ordners (für die Nachfrage vor dem Löschen)."""
        n = size = 0
        for f in Path(path).rglob("*"):
            if f.is_file():
                n += 1
                try:
                    size += f.stat().st_size
                except OSError:
                    pass
        return n, size

    def trash_folder(self, path, publication=False, confirm=True):
        """Verbindungs- oder Projektordner in den Papierkorb (nie endgültig löschen: Rohdaten). Vorher nachfragen
        (Ordner, Dateien, Größe; beim Projekt die Verbindungen darin – Verbindungen außerhalb bleiben). Offene
        Verbindung/offenes Projekt vorher schließen. -> True, wenn verschoben."""
        from PySide6.QtCore import QFile
        from elucida.app import publication as PUB
        p = Path(path)
        if not p.is_dir():
            self.remove_recent_publication(p) if publication else self.remove_recent(p)
            return False
        n, size = self.folder_stats(p)
        mb = f"{size / 1e6:.1f} MB"
        if publication:
            inside = [d for d in PUB.sync(p)[0] if p.resolve() in d.resolve().parents]
            names = ", ".join(PUB.compound_name(d) for d in inside) or "–"
            msg = T("trash_pub_q", p=str(p), n=n, size=mb, k=len(inside), names=names)
        else:
            msg = T("trash_q", p=str(p), n=n, size=mb)
        if confirm and QMessageBox.question(self, T("recent_trash"), msg, QMessageBox.Yes | QMessageBox.No,
                                            QMessageBox.No) != QMessageBox.Yes:
            return False
        cur = Path(self.project_dir).resolve() if self.project_dir else None
        if cur is not None and (cur == p.resolve() or p.resolve() in cur.parents):
            if self.close_project() is False:
                return False
        if self.publication_dir and Path(self.publication_dir).resolve() == p.resolve():
            self.close_publication()
        if not QFile.moveToTrash(str(p)):
            self.error(T("trash_failed", p=str(p)))
            return False
        if publication:
            self.remove_recent_publication(p)
        self.settings.setValue("recent_projects", json.dumps(
            [r for r in self.recent() if Path(r).resolve() != p.resolve() and p.resolve() not in Path(r).resolve().parents]))
        self.fill_recent_menu()
        self.fill_recent_list()
        self.log_signal.emit(T("trashed", p=str(p)))
        return True

    def thumb_structure(self):
        """Struktur fürs Vorschaubild: Verbindung des Projekts, sonst eine ε-Serie, sonst die des NMR-Tabs."""
        cands = [(self.compound or {}).get("structure")]
        cands += [st.get("structure") for st in self.series.values()]
        cands += [self.nmr_state.get("structure")]
        return next((p for p in cands if PRJ.has_structure(p)), None)

    def remove_recent(self, pdir):
        """Projekt aus der Liste nehmen (der Ordner bleibt unberührt)."""
        self.settings.setValue("recent_projects", json.dumps([r for r in self.recent() if r != str(pdir)]))
        self.fill_recent_menu()
        self.fill_recent_list()

    def open_demo_publication(self, folder=None):
        """Beispielpublikation mit zwei Verbindungen (künstliche Daten) anlegen und ihre Seite zeigen."""
        from elucida.app import demo as DEMO
        if not self.maybe_save():
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            d = DEMO.open_demo_publication(self, folder)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            self.log_signal.emit(traceback.format_exc())
            # ersetzt die Fortschrittsmeldung (ohne Zeitlimit), sonst stand dort weiter „… 96 %“
            self.statusBar().showMessage(T("demo_pub_failed", e=str(e)), 15000)
            return self.error(str(e))
        QApplication.restoreOverrideCursor()
        if d:                                         # ohne folder: frische Kopie, eigene Änderungen gehen beim nächsten Öffnen verloren
            self.statusBar().showMessage(T("demo_pub_done", p=str(d)) + ("" if folder else " " + T("demo_pub_fresh")),
                                         10000 if folder else 15000)
        return d

    def demo_progress(self, pct):
        """Erster Bau des Beispielprojekts (einmal je Version): Fortschritt zeigen und Ereignisse verarbeiten, damit das
        Fenster nie „Keine Rückmeldung“ zeigt; Eingaben warten bis zum Ende (wie „Alles exportieren“)."""
        self.quiet_status(T("demo_building", p=pct))
        QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)

    def open_demo(self, folder=None):
        """Beispielprojekt mit künstlichen Daten (alle Tabs) anlegen und öffnen."""
        from elucida.app import demo as DEMO
        if not self.maybe_save():
            return False
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            d = DEMO.open_demo(self, folder)
        except Exception as e:
            QApplication.restoreOverrideCursor()
            self.log_signal.emit(traceback.format_exc())
            return self.error(str(e))
        QApplication.restoreOverrideCursor()
        self.statusBar().showMessage(T("demo_done", p=str(d)), 10000)
        return d

    def show_tab_guide(self):
        key = self._tab_keys[self.main_tabs.currentIndex()]
        QDesktopServices.openUrl(QUrl(TABS.guide_url(key)))

    # Maus im offenen Tab (dieselben Texte wie unter den Tabs); Synthese/NMR ohne Mausaktionen im Bild
    _MOUSE_HINTS = {"eps": ("drag_hint",), "hrms": ("ms_pick_hint", "drag_hint_tab"), "syn": (), "nmr": (),
                    "xray": ("xr_mouse_hint", "drag_hint_plain"), "dft": ("dft_mouse_hint", "drag_hint_plain"),
                    "other": ("drag_hint_plain",)}

    def shortcuts_html(self):
        """Hilfe → Maus und Tastenkürzel: Maus im offenen Tab + alle Kürzel aus den Menüaktionen (nie doppelt gepflegt)."""
        import html
        key = self._tab_keys[self.main_tabs.currentIndex()] if self.project_dir and self._tab_keys else None
        mouse = [T(k) for k in self._MOUSE_HINTS.get(key, ("drag_hint_tab",))] if key else []
        rows = []
        scope = getattr(QApplication.instance(), "_drawing_shortcut_scope", None)      # Fokus im Zeichner: Kürzel ruhen dort
        resting = {id(a): keys[0] for a, keys in (scope and scope.saved) or []}
        for m in self.menuBar().actions():
            for a in (m.menu().actions() if m.menu() else []):
                key_ = resting.get(id(a)) or a.shortcut()
                if not key_.isEmpty():
                    rows.append(f"<tr><td><b>{html.escape(key_.toString(QKeySequence.NativeText))}</b>"
                                f"&nbsp;&nbsp;</td><td>{html.escape(a.text().replace('&', ''))}</td></tr>")
        if elucida.drawing_enabled():                    # Tasten des Strukturzeichners sind keine Menüaktionen
            rows += [f"<tr><td><b>{html.escape(keys)}</b>&nbsp;&nbsp;</td><td>{html.escape(T(text))}</td></tr>"
                     for keys, text in (("F6", "draw_key_leave"), (T("draw_key_bars_combo"), "draw_key_bars"))]
        out = ""
        if mouse:
            out += f"<h4>{T('shortcuts_mouse')}</h4>" + "".join(f"<p>{html.escape(x)}</p>" for x in mouse)
        rows += [f"<tr><td><b>{html.escape(QKeySequence(k).toString(QKeySequence.NativeText))}</b>&nbsp;&nbsp;</td>"
                 f"<td>{html.escape(T(t))}</td></tr>"
                 for k, t in (("Ctrl+Left", "acc_keys_chip"), ("Ctrl+Right", "acc_keys_chip"), ("Esc", "acc_keys_esc"),
                              ("PgDown", "acc_keys_el"), ("Left", "acc_keys_move"), ("Shift+Left", "acc_keys_far"))
                 if key and PANEL.enabled(self.settings)]
        return out + f"<h4>{T('shortcuts_keys')}</h4><table>{''.join(rows)}</table>"

    def show_shortcuts(self):
        box = QMessageBox(QMessageBox.Information, T("act_shortcuts").rstrip("…"), self.shortcuts_html(), parent=self)
        box.setTextFormat(Qt.RichText)
        box.exec()

    def show_quickstart(self):
        url = (TABS.README_URL + TABS.MANUAL[get_lang()] + "#"
               + TABS.gh_anchor(T("readme_quickstart")))
        QDesktopServices.openUrl(QUrl(url))

    def _center_index(self):
        if self.__dict__.get("_demo_building"):         # erster Bau des Beispielprojekts: Startseite bleibt bis zur
            return 0                                     # Projektseite stehen (vorher sprang die Ansicht von S3 dorthin)
        if self.__dict__.get("_folder_job") and self._folder_job.stays():   # Dateien aus einem Ordner: Vorschau und Anlegen
            return 3
        return 1 if self.project_dir else 2 if self.publication_dir else 0

    def showEvent(self, ev):
        super().showEvent(ev)
        if self._mac_title and self._title_h is None:
            self._title_h = MAC.finish(self)
            self._fit_title_bar()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.WindowStateChange and getattr(self, "_mac_title", False):
            self._fit_title_bar()

    def event(self, ev):
        # Der erste Zeicheneditor lässt Qt das native Fenster neu anlegen: Titelleiste neu einrichten, sonst fehlt sie.
        if ev.type() == QEvent.WinIdChange and getattr(self, "_mac_title", False) and self._title_h is not None:
            QTimer.singleShot(0, self._restore_title_bar)
        if ev.type() == QEvent.WindowActivate and self.__dict__.get("project_dir") and self._built("nmr"):
            QTimer.singleShot(0, lambda: self._built("nmr") and self.nmr_tab.check_mnova())   # zurück aus MNova: geändert?
        return super().event(ev)

    def _restore_title_bar(self):
        self._title_h = MAC.finish(self)
        self._fit_title_bar()

    def _fit_toolbar(self):
        """Eine Höhe auf allen Ebenen (macOS: Titelleiste, dort liegen die Ampelknöpfe). Qt nimmt den Innenrand für alle
        Seiten: so gewählt, dass die 30 px hohen Elemente genau mittig zwischen Fensterrand und Linie sitzen."""
        full = bool(self.windowState() & Qt.WindowFullScreen)
        h = self._title_h if self._mac_title and self._title_h and not full else STYLE.TOOLBAR_H
        # Knöpfe BAR_H hoch wie im Entwurf; die kompakte macOS-Titelleiste ist niedriger als dessen Leiste (die hohe
        # wäre 66 px): dort so hoch, dass oben und unten 4 px bleiben
        ch = min(STYLE.BAR_H, h - 8)
        ch -= (h - ch) % 2                                 # gerade Differenz: oben und unten gleich
        self.toolbar.setFixedHeight(h)
        self.toolbar.setStyleSheet(
            f"QToolBar {{ padding: {(h - ch) // 2 - 1}px; }} QToolButton#barTool, QPushButton#barBtn, QPushButton#newBtn, "
            f"QLineEdit#searchField {{ min-height: {ch - 2}px; max-height: {ch - 2}px; }} "
            f"QPushButton#segBtn {{ min-height: {ch - 6}px; max-height: {ch - 6}px; }}")

    def _fit_title_bar(self):
        """macOS: Werkzeugleiste so hoch wie die Titelleiste. Einzug auch im Vollbild: Fährt dort die Menüleiste ein,
        erscheinen die Ampelknöpfe über der Werkzeugleiste."""
        inset = getattr(self, "_title_inset", None)
        if inset is None or self._title_h is None:
            return
        full = bool(self.windowState() & Qt.WindowFullScreen)
        on = bool(self._title_h) and not full
        if self._title_h:
            MAC.set_toolbar_visible(self, not full)
        side = self.__dict__.get("side")                 # Seitenleiste sichtbar: Ampelknöpfe liegen auf ihr
        inset.setVisible(bool(self._title_h) and (side is None or side.isHidden()))
        # Genau die Titelleistenhöhe: macOS zentriert die Ampelknöpfe darin, sonst sitzen sie zu hoch.
        self._fit_toolbar()
        self._hide_native_title()

    def _hide_native_title(self):
        if self._mac_title and self._title_h:
            MAC.hide_title(self)

    def _where(self):
        """Welche Verbindung, welcher Vergleich, welcher Reaktionspfad gerade offen ist (Exportmeldung gilt nur dort)."""
        page = self.__dict__.get("pub_page")
        cp = getattr(page, "compare_page", None)
        ws = getattr(page, "path_workspace", None)
        return (self.project_dir, None if self.project_dir else
                (self.publication_dir, ws.item["uid"] if ws is not None else None,
                 cp.item["uid"] if cp is not None and cp.opened and cp.item is not None else None))

    def drop_old_notice(self):
        """Exportmeldung schließen, sobald eine andere Verbindung, ein anderer Vergleich oder Pfad offen ist."""
        if self.__dict__.get("_notice") and self.__dict__.get("_notice_place") not in (None, self._where()):
            self._notice_done()

    def update_title(self):
        self.drop_old_notice()
        if getattr(self, "center", None) is not None:
            if self._center_index() == 1 and self._tab_key in self._lazy:
                self._build_tab(self._tab_key)
            elif self._center_index() == 1 and self._tab_key == "eps":
                self.eps_panel                               # noqa: B018 – baut ihn beim ersten Zeigen
            elif self._center_index() == 2 and "pub_page" not in self.__dict__:
                self.pub_page                                # noqa: B018 – baut die Projektseite an ihren Platz
            self.center.setCurrentIndex(self._center_index())
            if self._center_index() == 0 and not self.__dict__.get("_demo_building"):   # Liste nur lesen, wenn sie
                self.fill_recent_list()                                                  # zu sehen ist (nicht je Bauschritt)
            elif self._center_index() == 2:              # Projektseite: Seitenleiste nur bei neuen Projekten neu aufbauen
                if self.__dict__.pop("_pub_stale", False):   # Design gewechselt, während sie verborgen war
                    self.pub_page.refresh()
                    self.fill_recent_list()
                elif self.recent_publications() != getattr(self, "_side_known", None):
                    self.fill_recent_list()
                self._sync_side()
        if getattr(self, "act_folder", None) is not None:
            self.act_folder.setEnabled(bool(self.project_dir))
            self.act_files.setEnabled(bool(self.project_dir))
        if getattr(self, "act_to_pub", None) is not None:
            self.act_to_pub.setEnabled(bool(self.publication_dir and self.project_dir))
        if getattr(self, "act_home", None) is not None:
            self.act_home.setEnabled(bool(self.project_dir or self.publication_dir))
        self._update_crumbs()
        if self.publication_dir and not self.project_dir:
            self.setWindowTitle(f"{self.publication_title()} – {T('app_title')} {APP_VERSION}")
            return
        name = Path(self.project_dir).name if self.project_dir else T("no_project_title")
        if self.compound.get("name"):
            name = f"{self.compound['name']} · {name}"
        if self.compound.get("note"):                  # Notiz zur Verbindung (z. B. „Radikalkation“)
            name = f"{name} ({self.compound['note']})"
        if self.publication_dir:                         # Teil einer Publikation
            name = f"{name} – {self.publication_title()}"
        self.setWindowTitle(f"{name} – {T('app_title')} {APP_VERSION}")

    # -- Verbindung des Projekts (Vorgabe für alle Tabs) ------------------------------------
    def edit_compound(self):
        """Tab „Verbindung“ zeigen (bis 2.7.1 ein Dialog; Nutzerwunsch: keine Popups)."""
        if not self.ensure_project():
            return
        self.main_tabs.setCurrentIndex(self._tab_keys.index("compound"))

    # -- ChemDraw: leere Vorlagen, bearbeiten, beim Speichern übernehmen ---------------------------------------
    def watch_chemdraw(self):
        """Vorlagen anlegen und Struktur/Schema der offenen Verbindung überwachen (auch außerhalb von Elucida
        bearbeitete CDXML werden übernommen)."""
        if self.cd_watch.files():
            self.cd_watch.removePaths(self.cd_watch.files())
        self._cd_kinds, self._fresh_draw = {}, {}
        if not self.project_dir:
            return
        try:
            s_t, sch_t = PRJ.ensure_templates(self.project_dir)
        except OSError as e:
            self.log_signal.emit(f"ChemDraw: {e}")
            return
        cur_s = self.compound.get("structure")
        cur_sch = self.syn_state.get("scheme")
        for p, kind in ((s_t, "structure"), (sch_t, "scheme"), (cur_s, "structure"), (cur_sch, "scheme")):
            if p and Path(p).suffix.lower() == ".cdxml" and Path(p).exists():
                self._cd_kinds[str(Path(p).resolve())] = kind
                self.cd_watch.addPath(str(Path(p).resolve()))

    def chemdraw_file(self, kind):
        """CDXML zum Bearbeiten: die der Verbindung bzw. des Schemas, sonst die leere Vorlage."""
        s_t, sch_t = PRJ.ensure_templates(self.project_dir)
        cur = self.compound.get("structure") if kind == "structure" else self.syn_state.get("scheme")
        if cur and Path(cur).suffix.lower() == ".cdxml" and Path(cur).exists():
            return Path(cur)
        fresh = self._fresh_draw.get(kind)
        if fresh and fresh.exists():
            return fresh
        return s_t if kind == "structure" else sch_t

    def save_drawings(self):
        for attr in ("comp_tab", "syn_tab"):
            editor = getattr(self.__dict__.get(attr), "drawing_editor", None)
            if editor is not None and editor.dirty and not editor.save_sync(): return False
        page = self.__dict__.get('pub_page')
        return page is None or page.save_paths()

    def edit_in_chemdraw(self, kind):
        """CDXML in ChemDraw (Standardprogramm für .cdxml) öffnen; beim Speichern übernimmt Elucida sie selbst."""
        if not self.ensure_project():
            return None
        p = self.chemdraw_file(kind)
        key = str(p.resolve())
        self._cd_kinds[key] = kind
        if key not in self.cd_watch.files():
            self.cd_watch.addPath(key)
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(key)):
                self.error(T("chemdraw_open_failed", p=key))
                return None
        self.statusBar().showMessage(T("chemdraw_opened", name=p.name), 8000)
        return p

    def _cd_changed(self, path):
        self._cd_pending.add(path)
        self.cd_timer.start()

    def _cd_apply_pending(self):
        for p in list(self._cd_pending):
            self._cd_pending.discard(p)
            self.chemdraw_saved(p)

    def chemdraw_saved(self, path, quiet=False):
        """In ChemDraw oder im Zeichner gespeichert: Struktur (Formel, Molmasse, Bilder) bzw. Schema neu übernehmen. Leere
        Vorlagen zählen nicht. ChemDraw ersetzt die Datei beim Speichern – dann wieder überwachen. Summenformel und
        Molmasse folgen der Zeichnung, eingetragene bleiben (`follow_drawing`, wie im Tab „Verbindung“).
        quiet: ohne Einblendung (der Zeichner meldet das Speichern selbst)."""
        key = str(Path(path).resolve())
        if Path(key).exists() and key not in self.cd_watch.files():
            self.cd_watch.addPath(key)
        if not self.project_dir or not PRJ.cdxml_has_content(key):
            return False
        kind = self._cd_kinds.get(key, "structure")
        if kind == "scheme":
            self.syn_tab.set_scheme(key)
        else:
            stamp = Path(key).stat().st_mtime_ns          # Zeichner und Dateiüberwachung melden dasselbe Speichern
            if self._taken == (key, stamp):
                return True
            self._taken = (key, stamp)
            comp = dict(self.compound)
            comp["structure"] = key
            from elucida.tabs.compound import follow_drawing
            new = compound_from_structure(key)
            dropped = follow_drawing(comp, self._drawn.get(key), new)
            self._drawn[key] = new
            self.set_compound(comp)
            if not quiet and not new.get("formula"):       # Werte fehlen oder stammen nicht aus der Zeichnung: sagen
                kept = comp.get("formula") or comp.get("mw")
                if kept or dropped:
                    msg = T("comp_struct_kept" if kept else "comp_struct_none", name=Path(key).name)
                    self.statusBar().showMessage(msg, 10000)
                    self.log_signal.emit(msg)
                    return True
        if not quiet:
            self.statusBar().showMessage(T("chemdraw_taken", name=Path(key).name), 6000)
            self.log_signal.emit(T("chemdraw_taken", name=Path(key).name))
        return True

    def set_compound(self, comp):
        """Verbindung übernehmen und als Vorgabe eintragen, wo noch nichts gewählt ist."""
        comp = dict(comp)
        if comp.get("structure") and self.project_dir:
            comp["structure"] = self.import_file(comp["structure"], PRJ.STRUCTURES)
        old, self.compound = self.compound, comp
        paths = {old.get("structure"), comp.get("structure")} - {None}
        for k in [k for k in self.extra_cache if isinstance(k, tuple) and paths.intersection(k)]:
            del self.extra_cache[k]                    # Zeichnung am selben Pfad geändert: Tabs laden sie neu
        replaced = self.apply_compound_defaults(old)
        self.apply_series_widgets()
        if replaced:                                    # nichts still überschreiben: ε der Serie ändert sich damit
            g, was, now = replaced[0]
            self.statusBar().showMessage(T("compound_mw_replaced", s=g, old=f"{was:.2f}", new=f"{now:.2f}",
                                           more=T("compound_mw_more", n=len(replaced) - 1) if len(replaced) > 1 else ""), 10000)
        self.update_title()
        for key in self._TAB_BUILD_ORDER:              # ungebaute Tabs lesen die Verbindung beim Bauen
            if self._built(key):
                getattr(self, self._tab_spec(key)[0]).compound_changed()
        self.render()
        self.push_undo()

    def apply_compound_defaults(self, old=None, only_empty=False):
        """ε-Serien und der Fluoreszenz-Tab folgen **immer** der Verbindung (Nutzerwunsch 2026-11-10): Molmasse und
        Struktur der Verbindung ersetzen, was dort steht, auch eigene oder von Hand eingetragene Werte. Ohne Molmasse
        gilt die ihrer Summenformel, die der Zeichnung nur ohne Formel; nennt die Verbindung nichts, bleibt der Wert des
        Tabs (Hinweis im Tab „Verbindung“). only_empty (Messdaten laden, damit auch das Öffnen einer
        gespeicherten Verbindung): nur leere Werte füllen – gespeicherte Auswertungen ändern sich erst, wenn die
        Verbindung geändert wird. -> ersetzte abweichende Molmassen [(Serie, alt, neu)]."""
        from elucida.tabs.compound import compound_mass
        c = self.compound
        p, mw = c.get("structure"), compound_mass(c)
        usable = PRJ.has_structure(p)
        replaced = []
        for g, st in self.series.items():
            if mw and not (only_empty and st.get("mw")):
                if st.get("mw") and abs(st["mw"] - mw) >= 0.005:
                    replaced.append((g, st["mw"], mw))
                st["mw"] = mw
            if usable and not (only_empty and st.get("structure")) and not st.get("no_structure"):   # Molmasse der Verbindung gilt vor der Zeichnung
                self.set_structure(p, g, render=g == self.current,
                                   autofill_mw=not st.get("mw") and not c.get("formula"))
            elif p and not usable and st.get("structure") == p:      # Zeichnung der Verbindung geleert: auch hier weg
                st.update(structure=None, structure_asset=None, chem_info="", chem_warn=False)
        if usable and not (only_empty and self.fl_state.get("structure")):
            self.fl_state["structure"] = p
            if self._built("fluo"):
                self.fl_tab.lbl_struct.setText(Path(p).name)
                self.fl_tab.timer.start()
        elif p and not usable and self.fl_state.get("structure") == p:
            self.fl_state["structure"] = None
            if self._built("fluo"):
                self.fl_tab.lbl_struct.setText("–")              # wie „Entfernen“ der Karte
                self.fl_tab.timer.start()
        return replaced

    # -- Projektordner zuerst: Dateien werden beim Laden kopiert, Änderungen automatisch gespeichert
    def ensure_project(self):
        if self.project_dir:
            return True
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return False
        if QMessageBox.question(self, T("app_title"), T("need_project_q")) != QMessageBox.Yes:
            return False
        return self.new_project()                      # jede Verbindung gehört zu einem Projekt

    def create_project(self, d):
        try:
            pdir = PRJ.create(d)
        except OSError as e:
            self.error(str(e))
            return False
        self.removal.settle(self.project_dir)          # bisher offene Verbindung
        self.project_dir = str(pdir)
        self._disk_seen = (self.project_dir, PRJ.signature(pdir))
        self._save_done()
        from elucida.app import publication as PUB
        pub = PUB.publication_of(pdir)
        self.publication_dir = str(pub) if pub else None
        self.settings.setValue("last_project_dir", str(pdir.parent))
        self._load_state_into_ui({"tab": "compound", "colors": CCOL.start_state(self.settings)}, relazy=True)   # neue Verbindung: zuerst benennen und zeichnen
        self.watch_chemdraw()                          # leere ChemDraw-Dateien für Struktur und Schema
        self.update_title()
        self.add_recent(pdir)
        self.log_signal.emit(T("project_created", p=pdir))
        return True

    def export_name(self):
        """Name in Exportdateien: Verbindung des Projekts, sonst der Projektordner."""
        return self.compound.get("name") or Path(self.project_dir or ".").resolve().name

    def cache_dir(self, path):
        """Cache für freigestellte Fotos: im Projekt .elucida/cache, sonst neben der Datei (wie bis 2.0)."""
        if self.project_dir:
            return PRJ.work_dir(self.project_dir, "cache")
        return Path(path).parent / ".uvvis_cache"

    _late_import = None                                 # Verbindung, in die während `_restoring` eine Datei kam (`_save_late`)

    def import_file(self, path, sub, name=None):
        if not self.project_dir:
            return str(Path(path).resolve())
        new = PRJ.import_file(self.project_dir, path, sub, name)
        if self._restoring and Path(new) != Path(path).resolve():
            self._late_import = self.project_dir
        self.log_import(path, new)
        return new

    def log_import(self, path, new):
        if Path(new) != Path(path).resolve():          # new ist aufgelöst: Verbindung evtl. über einen Symlink geöffnet
            self.log_signal.emit("  " + T("file_imported", src=Path(path).name, dst=Path(new).relative_to(
                Path(self.project_dir).resolve()).as_posix()))

    def _flush_edits(self):
        """Laufende Eingabe übernehmen (Strg+S/Schließen verschieben den Fokus nicht): verzögerte Texte (Vorschrift,
        NMR-Text) zuerst – Feld-Handler ziehen Bedienelemente aus dem Zustand nach –, dann das Feld mit Fokus (Fokus
        weg: editingFinished, Tabelleneditor übernimmt), dann ausstehendes Neuzeichnen (legt den Undo-Schritt an)."""
        tabs = {k: self.__dict__.get(self._tab_spec(k)[0]) for k in self._TAB_BUILD_ORDER}
        for key, timer, slot in (("syn", "timer", "proc_changed"), ("nmr", "text_timer", "text_changed")):
            if tabs[key] is not None and getattr(tabs[key], timer).isActive():
                getattr(tabs[key], timer).stop()
                getattr(tabs[key], slot)()
        w = QApplication.focusWidget()
        if isinstance(w, (QLineEdit, QPlainTextEdit)) and w.window() is self:
            w.clearFocus()
            if w.isVisible():                          # Cursor bleibt im Feld (Tabelleneditor ist danach zu)
                w.setFocus()
        for tab in [self] + [t for k, t in tabs.items() if t is not None and k != "syn"]:
            t = getattr(tab, "timer", None)
            if isinstance(t, QTimer) and t.isActive():
                t.stop()
                tab.render()

    def maybe_save(self):
        """Vor Neu/Öffnen/Schließen: ausstehendes automatisches Speichern sofort ausführen. False: nicht gespeichert,
        die Verbindung muss offen bleiben (sonst ginge der Stand verloren)."""
        if not self.save_drawings():
            return False
        self.removal.finish()
        self._flush_edits()
        self._save_late()
        if not self.autosave_timer.isActive() and not self._save_failed:
            self.save_extras()                         # gespeichert, nur die Vorschaubilder stehen noch aus
        else:
            self.autosave_timer.stop()
            while self.autosave() is False:
                conflict = self._save_failed == "conflict"
                answer = self._ask_unsaved(conflict)
                if answer == "save" and (not conflict or self.save_mine()):
                    continue                           # Fehler: noch einmal; Konflikt: gespeichert, autosave bestätigt
                if answer == "discard" and (not conflict or self._keep_mine()):
                    self._save_done()
                    return True
                return False
        return True

    def _ask_unsaved(self, conflict):
        """Rückfrage vor dem Schließen, wenn das Speichern scheitert -> "save", "discard" oder "cancel"."""
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return "cancel"
        box = QMessageBox(QMessageBox.Warning, T("app_title"), self._save_note[0] if self._save_note else "",
                          QMessageBox.NoButton, self)
        save = box.addButton(T("save_mine" if conflict else "save_retry"), QMessageBox.AcceptRole)
        drop = box.addButton(T("save_keep_theirs" if conflict else "save_discard"), QMessageBox.DestructiveRole)
        box.setDefaultButton(box.addButton(T("cancel"), QMessageBox.RejectRole))
        box.exec()
        return {save: "save", drop: "discard"}.get(box.clickedButton(), "cancel")

    def _save_problem(self, kind, msg, links):
        """Nicht gespeichert: bleibende Meldung (nicht bei jedem weiteren Versuch neu), `maybe_save` hält das Schließen auf."""
        self._save_failed = kind
        if self._notice is None or self._notice is not self._save_note or self._save_note[0] != msg:
            self.notify(msg, links, ms=0)
            self._save_note = self._notice
        return False

    def _save_done(self):
        note, self._save_failed, self._save_note = self._save_note, None, None
        if note is not None and self._notice is not None and self._notice[0] == note[0]:   # auch aufgeklappt
            self._notice_done()

    def save_mine(self):
        """Projektdatei wurde von außen geändert: den offenen Stand speichern, die andere Fassung bleibt in .elucida/."""
        try:
            sig = PRJ.signature(self.project_dir)
            if sig is not None:
                keep = PRJ.side_file(self.project_dir)
                shutil.copy2(PRJ.project_file(self.project_dir), keep)
                self.log_signal.emit(T("save_kept_as", p=keep))
        except OSError as e:
            return self._save_problem("conflict", T("save_failed", e=e), self._conflict_links())
        self._disk_seen = (self.project_dir, sig)
        return self.autosave(force=True) is not False

    def _keep_mine(self):
        """Den offenen Stand neben die Projektdatei legen (.elucida/), die Projektdatei bleibt, wie sie ist."""
        try:
            keep = PRJ.side_file(self.project_dir)
            PRJ.save(self.project_dir, self.get_state(), side=keep)
        except Exception as e:
            return self._save_problem("conflict", T("save_failed", e=e), self._conflict_links())
        self.log_signal.emit(T("save_kept_as", p=keep))
        return True

    def load_theirs(self):
        """Projektdatei wurde von außen geändert: diese Fassung öffnen, der offene Stand bleibt in .elucida/."""
        self._flush_edits()
        self.autosave_timer.stop()
        if not self._keep_mine():
            return False
        self._save_done()
        if self.open_project(self.project_dir, ask=False, recent=False):
            return True
        self._save_failed = "conflict"                 # nicht lesbar: der offene Stand bleibt ungespeichert
        return False

    def _conflict_links(self):
        return [(T("save_mine"), self.save_mine), (T("save_theirs"), self.load_theirs)]

    def autosave(self, force=False, later=False):
        """Projekt speichern. Automatisch nicht während eines Ladevorgangs (_restoring: halb gesetzter Zustand);
        force (ausdrückliches Speichern, Beispielprojekt): Zustand ist vollständig gesetzt, immer speichern.
        later: Vorschaubilder und Vergleichsstand erst in der nächsten Pause (`save_extras`), nicht zwischen zwei Eingaben.
        -> True gespeichert, False gescheitert (Meldung bleibt stehen), None nichts zu tun."""
        if not self.project_dir or (self._restoring and not force):
            return None
        try:
            if PRJ.changed_outside(self.project_dir, self._disk_seen[1] if self._disk_seen[0] == self.project_dir else None):
                return self._save_problem("conflict", T("save_conflict"), self._conflict_links())
            saved = PRJ.write(self.project_dir, self.get_state())
            self._disk_seen = (self.project_dir, None)     # ab jetzt gilt nur noch die eigene Fassung (PRJ.WRITTEN)
        except Exception as e:
            self.log_signal.emit(traceback.format_exc())
            return self._save_problem("error", T("save_failed", e=e), [(T("save_retry"), lambda: self.autosave(force=True))])
        self._saved_snap = self._undo[-1] if self._undo else None
        self._save_done()
        self._extras = (self.project_dir, self._extra_steps(saved))
        if later:
            self.extras_timer.start(EXTRAS_MS)
        else:
            self.save_extras()
        try:
            self._update_nav_dots()
            self.statusBar().showMessage(T("autosaved"), 2000)
        except Exception as e:
            self.log_signal.emit(f"{T('err_title')}: {e}")
        return True

    def _extra_steps(self, saved):
        """Beiwerk zum gespeicherten Stand `saved`, ein Schritt je `next`."""
        from elucida.app import comparison as CMP
        from elucida.app import welcome as WEL           # Strukturbild für den Startbildschirm (nur wenn neuer)
        WEL.write_thumb(self.project_dir, self.thumb_structure(), self.log_signal.emit)
        yield
        for key in ("eps", *(k for k in self._TAB_BUILD_ORDER if k != "export")):
            if self._export_thumb(key):                  # Vorschaubilder der Karten im Tab „Export“
                yield
        try:                                              # Stand für den Vergleich im Projekt: nie das Speichern stören
            CMP.write_snapshot(self, saved)
        except Exception:
            self.log_signal.emit(T("cmp_snapshot_failed") + "\n" + traceback.format_exc())

    def save_extras(self, step=False):
        """Ausstehendes Beiwerk des letzten Speicherns (`_extra_steps`): alles, bevor es jemand liest (andere Verbindung, Projekt,
        Tab „Export“, Schließen), oder ein Schritt je Pause. Es kostet je Tab 0,1–0,4 s, das Speichern selbst 0,05 s."""
        self.extras_timer.stop()
        if self._extras is None or self._extras[0] != self.project_dir or not os.path.isdir(self.project_dir):
            self._extras = None
            return
        if step and (self._restoring or self.autosave_timer.isActive() or "_export_run" in self.__dict__):     # Tabs werden ersetzt, neuer Stand folgt gleich
            return self.extras_timer.start(EXTRAS_MS)
        if step and WARM.ON and (QApplication.mouseButtons() != Qt.NoButton or self.warmer.input.recent(0.5)):
            return self.extras_timer.start(300)           # nie mitten in einer Bewegung (Label ziehen, Mausrad, Tippen)
        steps = self._extras[1]
        try:
            for _ in steps:
                if step:
                    return self.extras_timer.start(50)
        except Exception as e:
            self.log_signal.emit(f"{T('err_title')}: {e}")
        if self._extras is not None and self._extras[1] is steps:
            self._extras = None
        if step and self._built("export") and self.export_tab.isVisible():
            self.export_tab.new_thumbs()

    def new_project(self):
        """Neue Verbindung – immer in einem Projekt (Nutzerwunsch): im offenen Projekt, sonst Projekt wählen/anlegen; beim
        allerersten Mal Projekt und Verbindung zusammen (`first_project`)."""
        from elucida.app import publication as PUB
        if not self.maybe_save():
            return False
        if not self.publication_dir:
            if not any(PUB.is_publication(p) is not None for p in self.recent_publications()):
                return self.first_project()
            pub = self.choose_publication(T("choose_pub_new"))
            if pub is None:
                return False
            self.open_publication(pub)
        return self.new_compound_in_publication()

    def first_project(self, compound=True, dlg=None):
        """Projekt und (compound) erste Verbindung in einem Fenster anlegen. dlg: schon ausgefüllt (Selbsttest). -> angelegt?"""
        if dlg is None:
            from elucida.app.first_project import FirstProject
            dlg = FirstProject(self, compound)
            if dlg.exec() != QDialog.Accepted:
                return False
        try:
            d = dlg.create()
        except (OSError, ValueError) as e:
            self.error(str(e))
            return False
        if self.open_publication(d) is False:
            return False
        return self.new_compound_in_publication(dlg.compound) if compound else True

    def choose_publication(self, title, exclude=None):
        """Projekt wählen: zuletzt geöffnete, „Anderes Projekt öffnen …“ oder „Neues Projekt …“. -> Ordner oder None."""
        from elucida.app import publication as PUB
        dlg = QDialog(self)
        dlg.setWindowTitle(title)
        dlg.resize(560, 380)
        v = QVBoxLayout(dlg)
        v.addWidget(QLabel(T("choose_pub_hint"), wordWrap=True))
        lst = QListWidget()
        ex = Path(exclude).resolve() if exclude else None
        for p in self.recent_publications():
            if PUB.is_publication(p) is None or (ex is not None and Path(p).resolve() == ex):
                continue
            title_ = re.sub(r"<[^>]+>", "", PUB.paper_title(PUB.load(p))) or Path(p).name
            it = QListWidgetItem(f"{title_}\n{p}")
            it.setData(Qt.UserRole, p)
            lst.addItem(it)
        lst.itemDoubleClicked.connect(lambda *_: dlg.accept())
        if lst.count():
            lst.setCurrentRow(0)
        v.addWidget(lst, 1)
        chosen = {}

        def other(new):
            d = QFileDialog.getExistingDirectory(dlg, T("act_new_publication") if new else T("act_open_project"),
                                                 self.settings.value("last_project_dir", str(Path.home())))
            if not d:
                return
            if new:
                if PRJ.is_project(d):
                    return self.error(T("pub_is_project"))
                PUB.create(d)
            elif PUB.is_publication(d) is None:
                return self.error(T("no_project", p=d))
            chosen["p"] = d
            dlg.accept()
        row = QHBoxLayout()
        b_open = QPushButton(STYLE.icon("open"), T("choose_pub_other"))
        b_open.clicked.connect(lambda: other(False))
        b_new = QPushButton(STYLE.icon("new"), T("act_new_publication"))
        b_new.clicked.connect(lambda: other(True))
        row.addWidget(b_open)
        row.addWidget(b_new)
        row.addStretch(1)
        v.addLayout(row)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(dlg.accept)
        bb.rejected.connect(dlg.reject)
        v.addWidget(bb)
        if dlg.exec() != QDialog.Accepted:
            return None
        if "p" in chosen:
            return Path(chosen["p"])
        it = lst.currentItem()
        return Path(it.data(Qt.UserRole)) if it is not None else None

    def move_compound(self, cdir=None, copy=False, target=None):
        """Verbindung in ein anderes Projekt verschieben oder dorthin kopieren (dieselbe Verbindung in zwei Papern; die
        Kopie ist danach unabhängig). Ohne Projekt: einem Projekt zuordnen. -> neuer Ordner oder None."""
        from elucida.app import publication as PUB
        cdir = Path(cdir or self.project_dir or "")
        if PRJ.is_project(cdir) is None:
            return None
        src = PUB.publication_of(cdir)
        if target is None:
            title = T("move_copy_title" if copy else ("move_title" if src else "assign_title"))
            target = self.choose_publication(title, exclude=None if copy else src)
            if target is None:
                return None
        was_open = bool(self.project_dir) and Path(self.project_dir).resolve() == cdir.resolve()
        if was_open and not copy:
            if self.close_project() is False:
                return False
        else:
            if not self.maybe_save():
                return False
        try:
            new = PUB.copy_compound_to(cdir, target) if copy else PUB.move_compound_to(cdir, target)
        except OSError as e:
            self.error(f"{type(e).__name__}: {e}")
            if was_open and not copy:
                self.open_project(cdir, ask=False)
            return None
        if not copy:                                   # Listen auf den neuen Ort umstellen
            self.settings.setValue("recent_projects", json.dumps(
                [str(new) if Path(r).resolve() == cdir.resolve() else r for r in self.recent()]))
        self.add_recent_publication(target)
        self.log_signal.emit(T("compound_copied" if copy else "compound_moved", src=str(cdir), dst=str(new)))
        if was_open and not copy:
            self.open_project(new, ask=False)
        if self.publication_dir and not self.project_dir:
            self.pub_page.refresh()
        self.fill_recent_menu()
        self.fill_recent_list()
        self.update_title()
        return new

    def open_project_dialog(self):
        if not self.maybe_save():
            return False
        d = QFileDialog.getExistingDirectory(self, T("act_open_project"),
                                             self.settings.value("last_project_dir", str(Path.home())))
        if not d:
            return
        from elucida.app import publication as PUB
        if PRJ.is_project(d):
            self.open_project(d, ask=False)
        elif PUB.is_publication(d):
            self.open_publication(d)
        elif QMessageBox.question(self, T("app_title"), T("make_project_q", p=d)) == QMessageBox.Yes:
            self.create_project(d)

    def open_project(self, path, ask=True, recent=True):
        pdir = PRJ.is_project(path)
        if pdir is None:
            self.error(T("no_project", p=path))
            return False
        if not self.maybe_save():
            return False
        try:
            PRJ.backup(pdir)                           # Sicherung: .elucida/project.elucida.bak
            sig = PRJ.signature(pdir)                  # vor dem Lesen: eine Änderung dazwischen fällt beim Speichern auf
            state = PRJ.load(pdir)
        except Exception as e:
            self.error(f"{type(e).__name__}: {e}")
            return False
        self.removal.settle(self.project_dir)          # bisher offene Verbindung; danach Reste eines Abbruchs in dieser
        self.removal.settle(pdir, state)
        for m in PRJ.missing_files(state):
            self.log_signal.emit("  " + T("missing_file", p=m))
        ex = state.setdefault("export", {}) if isinstance(state.get("export", {}), dict) else {}
        old_off = self.legacy_si_off()                  # frühere Abwahl dieses Rechners, nur ohne eigene Auswahl (auch
        if "si_off" not in ex and old_off:              # leere): im Speicher, landet mit dem nächsten Speichern (N5, B2)
            ex["si_off"] = sorted(old_off)
        self.project_dir = str(pdir)
        self._disk_seen = (self.project_dir, sig)
        from elucida.app import publication as PUB
        pub = PUB.publication_of(pdir)
        self.publication_dir = str(pub) if pub else None
        self._views = {}                               # gemerkte Ansichten gehörten der vorigen Verbindung
        self._load_state_into_ui(state, relazy=True)   # andere Verbindung: verborgene Tabs als Platzhalter
        self.watch_chemdraw()
        if "new" in self._eps_fixes.values():
            self.notify(T("eps_fixed_toast"), [(T("notice_show"), lambda: self.show_tab("eps"))], ms=0)
        if recent:
            self.add_recent(pdir)
            self.settings.setValue("last_project_dir", str(pdir.parent))
        self.update_title()
        from elucida.app import demo_folder as DEMO
        if pub is None and ask and recent and not DEMO.is_demo(pdir) and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(0, self._ask_assign)     # jede Verbindung gehört zu einem Projekt (Nutzerwunsch)
        return True

    def _ask_assign(self):
        if self.project_dir and not self.publication_dir and \
                QMessageBox.question(self, T("app_title"), T("orphan_q")) == QMessageBox.Yes:
            self.move_compound()

    def save_project(self):
        if not self.project_dir and self.publication_dir:
            return self.save_drawings()
        if not self.project_dir:
            return self.ensure_project()
        if not self.save_drawings():
            return False
        self._flush_edits()
        self.autosave_timer.stop()
        return self.autosave(force=True) is not False  # force: auch direkt nach dem Laden (Beispielprojekt), sonst leer

    def save_project_copy(self):
        """Projekt (inkl. aller Dateien) als Kopie in einen neuen Ordner schreiben, z. B. als Zwischenstand."""
        if not self.project_dir:
            return self.error(T("load_first"))
        d = QFileDialog.getExistingDirectory(self, T("act_save_copy"), str(Path(self.project_dir).parent))
        if d:
            from elucida.app import publication as PUB
            if PRJ.is_project(d) or PUB.is_publication(d):    # nie über Verbindung/Projekt
                return self.error(T("copy_target_used", p=d))
            return self._write_project(Path(d), switch=False)
        return False

    def _write_project(self, pdir: Path, switch=True):
        try:
            abs_state = PRJ.save(pdir, self.get_state())
        except Exception as e:
            self.error(f"{type(e).__name__}: {e}")
            return False
        if switch:
            self.project_dir = str(pdir)
            self._load_state_into_ui(abs_state)
            self.add_recent(pdir)
        self.log_signal.emit(T("project_saved", p=pdir))
        return True

    def show_project_folder(self):
        if self.project_dir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.project_dir))

    def add_recent(self, pdir):
        from elucida.app import demo_folder as DEMO
        if DEMO.is_demo(pdir):                         # Beispiele nach dem Ansehen nicht in der Übersicht
            return
        rec = [str(pdir)] + [r for r in self.recent() if r != str(pdir)]
        self.settings.setValue("recent_projects", json.dumps(rec[:20]))
        self.fill_recent_menu()

    # -- Publikation (elucida/app/publication.py) ------------------------------------------
    def publication_title(self):
        from elucida.app import publication as PUB
        if not self.publication_dir:
            return ""
        return re.sub(r"<[^>]+>", "", PUB.paper_title(PUB.load(self.publication_dir))) or \
            Path(self.publication_dir).name

    def recent_publications(self):
        from elucida.app import demo_folder as DEMO
        try:
            rec = list(json.loads(self.settings.value("recent_publications", "[]") or "[]"))
        except Exception:
            return []
        return [r for r in rec if not DEMO.is_demo(r)]

    def add_recent_publication(self, pdir):
        from elucida.app import demo_folder as DEMO
        if DEMO.is_demo(pdir):
            return
        rec = [str(pdir)] + [r for r in self.recent_publications() if r != str(pdir)]
        self.settings.setValue("recent_publications", json.dumps(rec[:10]))

    def new_publication(self):
        """Name und Speicherort eingeben oder einen vorhandenen Ordner (auch mit Verbindungen) zum Projekt machen."""
        if not self.first_project(compound=False):
            return False
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            self.pub_page.edit_info()
        return True

    def open_publication(self, path):
        from elucida.app import publication as PUB
        pdir = PUB.is_publication(path)
        if pdir is None:
            self.error(T("no_project", p=path))
            return False
        if not self.maybe_save(): return False
        if self.project_dir:
            if self.close_project() is False:
                return False
        if not self.pub_page.set_publication(pdir): return False
        self.publication_dir = str(pdir)
        self.add_recent_publication(pdir)
        self.update_title()
        return True

    def close_project(self):
        """Verbindung schließen (gespeichert wird automatisch) – zurück zur Publikation bzw. zum Startbildschirm."""
        if not self.maybe_save():
            return False
        self.removal.settle(self.project_dir)          # entfernte Dateien in den Papierkorb
        self.project_dir, self._closing = None, True
        try:
            self._load_state_into_ui({}, relazy=True)
        finally:
            self._closing = False
        self.watch_chemdraw()                          # nichts mehr überwachen
        if self.publication_dir:                       # Karten und Zähler des Projekts auf den Stand dieser Verbindung
            self.pub_page.refresh()
        self.update_title()

    def close_publication(self):
        page = self.__dict__.get("pub_page")
        if page is not None and not page.close_path(): return False
        self.publication_dir = None
        if page is not None:
            page.set_publication(None)
        self.update_title()

    def _crumb_pub(self):
        if self.pub_page.path_workspace:
            self.pub_page.close_path()
        elif self.pub_page.compare_page.opened and not self.project_dir:
            self.pub_page.compare_page.close()         # offener Vergleich: zurück zu den Karten
        elif self.publication_dir:
            self.go_publication()
        else:
            self.move_compound()                       # „⚠ ohne Projekt“: einem Projekt zuordnen

    def _update_crumbs(self):
        """Werkzeugleiste und Seitenleiste je Ebene: Übersicht/Projekt oder Arbeit (Verbindung, offener Pfad)."""
        if getattr(self, "btn_home", None) is None:
            return
        # erster Bau des Beispielprojekts: Leisten wie auf der Startseite, die bis zur Projektseite stehen bleibt
        folder = bool(self.__dict__.get("_folder_job"))      # Vorschau „Dateien aus einem Ordner“: eigene Seite, ohne Seitenleiste
        prj_ = None if self.__dict__.get("_demo_building") or folder else self.project_dir
        page = None if folder else self.__dict__.get("pub_page")
        path = page.path_workspace if page is not None else None
        cmp_ = page.compare_page if page is not None and page.compare_page.opened and not prj_ else None
        work = bool(prj_ or path or cmp_)
        self.act_crumbs.setVisible(work)
        for a_ in self._tb_edit + [self._sep_compound]:
            a_.setVisible(bool(prj_))
        self.act_si.setVisible(bool(prj_))
        self._sync_eps_menu()
        # Übersicht/Projektseite: Befehle einer Verbindung wirkten dort auf einen verborgenen Tab (oder fragten nach einer
        # neuen Verbindung); im offenen Vergleich exportiert Strg+E den Vergleich
        self.act_export.setEnabled(bool(prj_ or cmp_))
        for a_ in (self.act_export_si, self.act_datapack, self.act_text_format):
            a_.setEnabled(bool(prj_))
        if getattr(self, "canvas_toggle", None) is not None:
            self.canvas_toggle.setVisible(work)
        self._tb_theme.setVisible(work)
        self._sync_export_top(work)
        for a_ in (self._act_search, self._act_open, self._act_new):
            a_.setVisible(not work and not folder)
        self._act_view.setVisible(not work and not folder and not self.publication_dir)
        STYLE.set_shown(self.side, not work and not folder)
        if not self._mac_title:                                   # die Leiste wäre leer
            STYLE.set_shown(self.toolbar, not folder)
        self._fit_title_bar()
        self._fit_toolbar()
        if self.publication_dir != self._search_pub:              # neue Seite: Suche beginnt leer
            self._search_pub = self.publication_dir
            if self.ed_recent.text():
                self.ed_recent.setText("")
            if page is not None:
                page.ed_filter.setText("")
        if self.project_dir != self._dots_dir and self.project_dir:
            self._update_nav_dots()
        from elucida.app import demo_folder as DEMO
        on = bool(self.publication_dir and self.project_dir)
        orphan = bool(self.project_dir and not self.publication_dir and not DEMO.is_demo(self.project_dir))
        self.crumb_seps[0].setVisible(on or orphan or bool(path or cmp_))
        self.btn_pub.setVisible(on or orphan or bool(path or cmp_))
        for w_ in (self.crumb_seps[1], self.btn_comp):
            w_.setVisible(on or bool(path or cmp_))
        if orphan:
            self.btn_pub.setText("⚠ " + T("nav_no_project"))
            self.btn_pub.setToolTip(T("assign_title"))
        if on or path or cmp_:
            t_ = self.publication_title()
            self.btn_pub.setText(t_ if len(t_) <= 44 else t_[:42] + " …")      # erst kürzen, wenn es wirklich lang ist
            self.btn_pub.setToolTip(T("act_to_publication") + ": " + t_)
            self.btn_comp.setText(path.item["name"] if path and not on else
                                  cmp_.item["name"] if cmp_ else self.export_name())
        if self.project_dir:                                # Tab „Verbindung“: Nummer (SI, sonst Laborbuch) · Summenformel
            c_ = self.compound
            self.nav_buttons[self._tab_keys.index("compound")].set_compound(
                c_.get("name") or c_.get("labbook") or self.export_name(), c_.get("formula"))

    def _sync_export_top(self, work=None):
        """„Exportieren“ in der Werkzeugleiste: überall, wo eine Ansicht offen ist; der Tab „Export“ hat eigene Knöpfe."""
        if self.__dict__.get("btn_export_top") is None:
            return
        self._work = self.__dict__.get("_work", False) if work is None else work
        for a_ in self._act_export_top:
            a_.setVisible(bool(self._work))
        exp = bool(self.project_dir and self._tab_key == "export")
        si = exp and bool(getattr(self.__dict__.get("export_tab"), "si_open", False))       # Seite „SI-Aufbau“: die Word-Datei
        if si or not exp:                                # verborgen nichts ändern: ein neuer Text ließe die Leiste ihn wieder zeigen
            b = self.btn_export_top
            b.setMinimumWidth(max(b.minimumWidth(), b.sizeHint().width()))      # gleich breit: nichts daneben springt
            b.setText(T("act_si_short" if si else "btn_export"))
            b.setToolTip(T("act_si_tip" if si else "exp_tip", k=QKeySequence("Ctrl+E").toString(QKeySequence.NativeText)))
        self.btn_export_top.setVisible(bool(self._work) and (si or not exp))

    def _update_nav_dots(self):
        """Punkt am Tab, wenn dort Daten liegen (aus der gespeicherten Projektdatei)."""
        from elucida.app import welcome as WEL
        self._dots_dir = self.project_dir
        info = WEL.project_info(self.project_dir) if self.project_dir else None
        for k, d in list(self._marked_tabs.items()):      # andere Verbindung: Markierungen gehörten der vorigen
            if d != self.project_dir:
                self.mark_tab(k, False)
        have = {WEL.TAB_OF[k] for k in info["badges"]} if info else set()
        if info:                                          # ohne Abzeichen auf der Projektseite
            have |= {k for k, st in (("overlay", self.ov_state), ("other", self.other_state), ("hplc", self.hplc_state)) if st.get("entries")}
        for i, b in self.nav_buttons.items():
            if self._tab_keys[i] != "compound":           # NameTab: hell, sobald es eine Summenformel gibt
                b.set_data(self._tab_keys[i] in have or self._tab_keys[i] == "export")
        if self._built("export"):                         # Zeilen je Abbildung folgen den Punkten
            self.export_tab.refresh()
        self.sync_main_button()
        if WARM.ON and self.project_dir:
            self.warmer.start()                           # Tabs mit Daten in Pausen vorbauen

    def _fill_comp_menu(self):
        """Verbindungen des Projekts zum direkten Wechseln (die offene abgehakt); offener Pfad: die Pfade."""
        from elucida.app import publication as PUB
        self.comp_menu.clear()
        if not self.publication_dir:
            return
        if self.pub_page.path_workspace:
            cur_ = self.pub_page.path_workspace.item["uid"]
            for it in PUB.load(self.publication_dir).get("reaction_paths", []):
                act = self.comp_menu.addAction(it["name"])
                act.setCheckable(True)
                act.setChecked(it["uid"] == cur_)
                act.triggered.connect(lambda _=False, it=it: self.pub_page.open_path(it))
            return
        cp_ = self.pub_page.compare_page
        if cp_.opened and not self.project_dir:               # offener Vergleich: die Vergleiche des Projekts
            for it in cp_.items():
                act = self.comp_menu.addAction(it["name"])
                act.setCheckable(True)
                act.setChecked(it["uid"] == cp_.item["uid"])
                act.triggered.connect(lambda _=False, u=it["uid"]: cp_.open(u))
            return
        cur = Path(self.project_dir).resolve() if self.project_dir else None
        for d in PUB.sync(self.publication_dir)[0]:
            act = self.comp_menu.addAction(PUB.compound_name(d))
            act.setCheckable(True)
            act.setChecked(d.resolve() == cur)
            act.triggered.connect(lambda _=False, d=d: d.resolve() != cur and self.open_later(d))
        self.comp_menu.addSeparator()
        self.comp_menu.addAction(T("pub_new_compound") + " …", self.new_compound_in_publication)
        self.comp_menu.addAction(T("move_title"), lambda: self.move_compound())
        self.comp_menu.addAction(T("move_copy_title"), lambda: self.move_compound(copy=True))

    def go_home(self):
        """Zur Übersicht (Startbildschirm): offene Verbindung und Projekt schließen (gespeichert wird automatisch)."""
        if self.project_dir:
            if self.close_project() is False:
                return False
        if self.publication_dir:
            if self.close_publication() is False: return False
        self.update_title()

    def go_publication(self):
        if self.publication_dir:
            self.open_publication(self.publication_dir)

    def new_compound_in_publication(self, name=None):
        """Neue Verbindung als Unterordner der Publikation; Name = Ordner und Verbindung des Projekts."""
        from elucida.app import publication as PUB
        if not self.publication_dir:
            return False
        if not isinstance(name, str):   # Qt-Signale übergeben sonst checked (bool) als Namen
            name, ok = QInputDialog.getText(self, T("pub_new_compound"), T("pub_new_compound_q"))
            if not ok:
                return False
        name = name.strip()
        if not name:
            return False
        d = Path(self.publication_dir) / core.safe_name(name)
        if PRJ.is_project(d):
            return self.open_project(d)
        if not self.create_project(d):
            return False
        PUB.add_compound(self.publication_dir, d)
        self.set_compound({**self.compound, "name": name})
        self.save_project()
        return True

    def export_publication_si(self, *args, **kw):
        """Gesamt-SI (elucida/si/publication_si.py): jede Verbindung kurz öffnen, ihre Blöcke je Kapitel sammeln,
        danach die vorher offene Verbindung wiederherstellen. -> Pfad der Word-Datei. Unlesbare Teile fehlen nur selbst
        und stehen in der Meldung (`collecting_skips`)."""
        n = len(args[1]) if len(args) > 1 else len(kw.get("compounds") or ())
        with self.collecting_skips():
            try:
                with EXPRUN.running(self, T("pub_si_writing"), n + 4):
                    return self._export_publication_si(*args, **kw)
            except EXPRUN.Cancelled:
                self.notify(T("export_cancelled"), ms=8000)
                return None

    def _export_publication_si(self, pdir, compounds, sections, toc=True, methods=True, path=None, template="group", structure=False):
        from elucida.app import publication as PUB
        from elucida.si import publication_si as PSI
        if not self.maybe_save():
            return False
        self.__dict__.pop("_pub_si_off", None)
        prev = self.project_dir
        comps, form = [], {}
        col = SIDOC.collector(self, pdir, compounds, sections, methods, structure)      # eigener Aufbau, sonst None
        if col is False:
            return None
        run = self._export_run
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            keep = self.open_tabs()
            for i, d in enumerate(compounds):
                run.prefix = T("pub_si_compound", name=PUB.compound_name(d))
                run.step(run.prefix)
                if not self.open_in_turn(d, keep):
                    continue
                try:
                    if col is not None:
                        col.add(d)
                        continue
                    name_, parts_ = self.si_compound_parts(sections, methods)
                    parts_["_group"] = PUB.group_name(pdir, d)     # Unterkapitel je Gruppe
                    parts_["_gp"] = self.syn_tab.st.get("gp") or None  # allgemeine Vorschrift (einmal vor der ersten)
                    comps.append((name_, parts_))
                except Exception as ex:
                    self.skip_part(ex, part=PUB.compound_name(d))
        finally:
            if prev:
                self.open_project(prev, recent=False)
            else:
                self.close_project()
                self.open_publication(pdir)
            QApplication.restoreOverrideCursor()
            run.prefix = ""
        meta = PUB.load(pdir)
        run.step(T("pub_compare_tab"))
        try:                                            # Vergleiche mit „In die Gesamt-SI“ (wie auf der Projektseite)
            from elucida.app import comparison as CMP
            cmps = CMP.si_blocks(self, pdir, PRJ.work_dir(pdir, "si", "comparisons"), sections) if col is None else []
        except Exception as ex:
            self.skip_part(ex, part=T("pub_compare_tab"))
            cmps = []
        setup = [str(self.settings.value(f"si_setup/{k}", "") or "").strip() for k in PSI.SETUP_KEYS]
        paths = []
        if col is None and "dft" in sections and meta.get("reaction_paths") and (meta.get("reaction_paths_si") or {}).get("include") is not False:
            from elucida.app.reaction_paths import si_blocks
            try:
                paths = si_blocks(self, pdir)
            except Exception as ex:                     # Meldung nennt Pfad und Datei; die übrige Gesamt-SI bleibt
                self.skip_part(ex, part=T("rp_computational_chemistry"))
        if col is None:
            blocks = PSI.assemble(meta, comps, sections, setup, toc=toc, methods=methods, reaction_paths=paths,
                                  comparisons=cmps)
        else:                                           # nach dem SI-Dokument
            form = PRE.chosen(col.doc, "form") or {}
            toc, template = form.get("toc", toc), form.get("template") or template
            blocks, rep = col.blocks(toc)
            if form.get("title_page") is False:
                blocks = [b for b in blocks if b[0] != "title"]
            comps, sections = col.comps, col.sections()
        name = core.safe_name(Path(pdir).name)
        path = Path(path) if path else Path(pdir) / PUB.SI_DIR / f"{name}_SI.docx"
        SI.set_template(template, page_numbers=form.get("pages", True),    # nur für diese Datei
                        naming=form.get("naming") or meta.get("si_naming", ""))   # Bezeichner des Projekts (Nature: „Supplementary Figure 1“)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self._si_progress = True
        try:
            files = self.write_si(path, FLOW.layout(blocks))
        except PermissionError as ex:
            self.error(T("report_locked", p=str(ex.filename or path)))
            return None
        except Exception as ex:                          # nur PDF gewählt und nicht druckbar
            self.log_signal.emit(traceback.format_exc())
            self.error(str(ex))
            return None
        finally:
            SI.set_template("group")
            self.__dict__.pop("_si_progress", None)
            self.statusBar().clearMessage()
            QApplication.restoreOverrideCursor()
        used = [T("pub_si_used", n=len(comps), parts=", ".join(t_ for k_, t_, _ in PSI.SECTIONS if k_ in sections))]
        if col is not None and rep.new:
            used.append(T("si_doc_new", items=", ".join(rep.new)))
        if col is not None and rep.empty:               # gewählt, aber ohne Ergebnis
            used.append(T("si_doc_empty", items=", ".join(dict.fromkeys(rep.empty))))
        off = self.__dict__.pop("_pub_si_off", [])      # abgewählte Abbildungen je Verbindung (Spalte „SI“)
        if off:
            used.append(T("pub_si_figs_off", items="; ".join(f"{n}: {', '.join(t)}" for n, t in off if t)))
        links = [(T("pub_si_change"), self.pub_page.show_export)] if self.publication_dir and self.pub_page.pdir else []
        self.exported([path.parent], files, used, links)
        return files[0]

    def recent(self):
        from elucida.app import demo_folder as DEMO
        try:
            return [r for r in json.loads(self.settings.value("recent_projects", "[]") or "[]") if not DEMO.is_demo(r)]
        except Exception:
            return []

    def fill_recent_menu(self):
        if not hasattr(self, "recent_menu"):
            return
        self.recent_menu.clear()
        rec = [r for r in self.recent() if PRJ.is_project(r)]
        for r in rec:
            act = QAction(f"{Path(r).name}  –  {Path(r).parent}", self)
            act.triggered.connect(lambda _=False, r=r: self.open_later(r))
            self.recent_menu.addAction(act)
        self.recent_menu.setEnabled(bool(rec))

    def fill_series_combo(self, groups):
        """Reihen als Einträge (Anzeigename, Schlüssel): der Standardschlüssel „probe“ erscheint übersetzt."""
        self.cmb_series.clear()
        for g in groups:
            self.cmb_series.addItem(core.series_label(g), g)
        if self.current:
            self.cmb_series.setCurrentIndex(self.cmb_series.findData(self.current))

    def series_changed(self, g):
        if not g or g not in self.series:
            return
        self.current = g
        self.apply_series_widgets()
        self.render()

    def changed(self, *_):
        if self._loading:
            return
        self.collect_globals()
        manual = self.glob["baseline"] == "manual"
        self.sp_bla.setEnabled(manual)
        self.sp_blb.setEnabled(manual)
        self.cb_tab.setEnabled(self.glob.get("inset", True))
        self._eps_synced()
        self.timer.start()

    def mw_edited(self):
        if self._loading or not self.current:
            return
        try:
            self.series[self.current]["mw"] = parse_float(self.ed_mw.text())
        except ValueError:
            self.ed_mw.setText("")
            self.series[self.current]["mw"] = None
        self.apply_series_widgets()                 # Warnung zur Molmasse sofort aktualisieren
        self.timer.start()

    # ------------------------------------------------------- Struktur/Foto
    def structure_toggled(self, on):
        """„Struktur im Bild“: Struktur der Verbindung in dieser Serie zeigen oder weglassen (bleibt abgewählt, auch wenn
        die Verbindung später geändert wird)."""
        if self._loading or not self.current:
            return
        st = self.series[self.current]
        st["no_structure"] = not on
        p = self.compound.get("structure") or st.get("structure")
        self.set_structure(p if on and PRJ.has_structure(p) else None)

    def choose_structure(self):
        if not self.current:
            return self.error(T("load_first"))
        p, _ = QFileDialog.getOpenFileName(self, T("dlg_structure"), self.settings.value("last_img_dir", ""),
                                           f"{T('flt_struct')};;{T('flt_all')}")
        if p:
            self.settings.setValue("last_img_dir", str(Path(p).parent))
            self.set_structure(p)

    def set_structure(self, path, g=None, render=True, sync=False, autofill_mw=True):
        g = g or self.current
        st = self.series[g]
        if path is not None and self.project_dir:
            path = self.import_file(path, PRJ.STRUCTURES)
        if path is None:
            st.update(structure=None, structure_asset=None, chem_info="", chem_warn=False)
            self.apply_series_widgets()
            return self.render()

        def work():
            asset = IMG.load_structure(path)
            p = Path(path)
            if asset["mw"] is None and p.suffix.lower() != ".cdxml":
                sib = p.with_suffix(".cdxml")            # gleichnamige CDXML neben SVG/PDF
                if sib.exists():
                    from elucida.core import chem as CHEM
                    chem = CHEM.load_cdxml(sib)
                    asset.update(mw=chem["mw"], formula=chem["formula"], warnings=chem["warnings"])
            return asset

        def done(asset):
            if st.get("no_structure"):                    # inzwischen abgewählt (z. B. gespeicherter Zustand geladen)
                return
            st["structure"], st["structure_asset"] = str(path), asset
            info = []
            if asset.get("formula") and asset.get("mw"):
                info.append(T("mw_formula", f=asset["formula"], mw=asset["mw"]))
                if autofill_mw:
                    st["mw"] = round(asset["mw"], 2)
            if asset.get("drawing_from"):
                info.append(T("drawing_from", name=asset["drawing_from"]))
            info += asset.get("warnings") or []
            st["chem_info"] = "\n".join(info)
            st["chem_warn"] = bool(asset.get("warnings"))
            if g == self.current:
                self.apply_series_widgets()
            if render:
                self.render()

        self.run(work, done, sync)

    def choose_photo(self):
        if not self.current:
            return self.error(T("load_first"))
        p, _ = QFileDialog.getOpenFileName(self, T("dlg_photo"), self.settings.value("last_img_dir", ""),
                                           f"{T('flt_photo')};;{T('flt_all')}")
        if p:
            self.settings.setValue("last_img_dir", str(Path(p).parent))
            self.set_photo(p)

    def remove_photo(self, *_):
        """Foto der gewählten Serie samt Datei entfernen."""
        p = (self.series.get(self.current) or {}).get("photo")
        return self.removal.remove([p], lambda: self.set_photo(None), T("rm_photo")) if p else False

    def bg_changed(self):
        if self._loading or not self.current:
            return
        st = self.series[self.current]
        st["bg"] = self.cmb_bg.currentData()
        if st["photo"]:
            self.set_photo(st["photo"])

    def ensure_model(self):
        """Fragt nach dem Modell-Download. True = ISNet nutzbar."""
        if IMG.model_path(existing_only=True):
            return True
        try:
            import onnxruntime  # noqa: F401
        except ImportError:
            return False
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen" and not getattr(self, "_allow_download", False):
            return False
        if not getattr(self, "_allow_download", False):
            ans = QMessageBox.question(self, T("model_q_title"), T("model_q", mb=IMG.MODEL_SIZE_MB))
            if ans != QMessageBox.Yes:
                return False
        dlg = QProgressDialog(T("downloading"), T("cancel"), 0, 100, self)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.show()

        def prog(done, total):
            dlg.setValue(int(100 * done / max(total, 1)))
            QApplication.processEvents()
            return not dlg.wasCanceled()
        try:
            IMG.download_model(prog)
            return True
        except Exception as e:
            self.log_signal.emit(str(e))
            print(f"ISNet download failed: {type(e).__name__}: {e}", flush=True)
            return False
        finally:
            dlg.close()

    def set_photo(self, path, g=None, render=True, sync=False):
        g = g or self.current
        st = self.series[g]
        if path is not None and self.project_dir:
            path = self.import_file(path, PRJ.STRUCTURES)
        if path is None:
            st.update(photo=None, photo_asset=None)
            self.apply_series_widgets()
            return self.render()
        method = st["bg"]
        if method in ("auto", "isnet") and not self.ensure_model():
            method = "grabcut" if method == "isnet" else "auto"
        cache = self.cache_dir(self.csv_path) if self.csv_path else None

        def done(asset):
            st["photo"], st["photo_asset"] = str(path), asset
            self.log_signal.emit(f"  {Path(path).name}: {asset.get('bg_method')}")
            if g == self.current:
                self.apply_series_widgets()
            if render:
                self.render()

        self.run(lambda: IMG.load_photo(path, method, cache), done, sync)

    def run(self, fn, done, sync=False):
        if sync:
            try:
                done(fn())
            except Exception as e:
                self.error(str(e))
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        self.statusBar().showMessage(T("working"))
        t = Task(fn, self)
        self._tasks.append(t)

        def fin():
            QApplication.restoreOverrideCursor()
            self.statusBar().clearMessage()
            self._tasks.remove(t)
        t.done.connect(done)
        t.failed.connect(self.error)
        t.finished.connect(fin)
        t.start()

    # ------------------------------------------------------------ Plot
    def make_cfg(self, g):
        self.eps_drawn()                               # die Bildgrößen im Zustand stehen erst nach dem Zeichnen fest
        gl = self.glob
        st = self.series[g]
        cfg = core.deep_merge(core.DEFAULTS, {})
        cfg["_base_dir"] = Path(self.csv_path).parent
        cfg["conc_unit"] = self.units[g]
        cfg["molar_mass_g_mol"] = st["mw"]
        cfg["path_length_cm"] = gl["path_length"]
        cfg["max_abs_fit"] = gl["cutoff"]
        cfg["min_fit_points"] = gl["min_points"]
        cfg["min_r2"] = gl.get("min_r2", 0.98)
        try:
            bands = [float(x) for x in gl["bands"].replace(";", ",").split(",") if x.strip()]
        except ValueError:
            bands = []
        cfg["wavelengths_nm"] = bands or "auto"
        cfg["bands_add_auto"] = gl.get("bands_add", True)
        cfg["band_pos"] = gl.get("band_pos") or "smooth"
        cfg["find_shoulders"] = gl.get("shoulders", False)
        cfg["inset"]["show_excluded"] = gl.get("show_excl", False)
        cfg["conc_colors"] = gl.get("conc_colors", False)
        cfg["conc_legend"] = gl.get("conc_legend", False)
        cfg["inset"]["show"] = gl.get("inset", True)
        cfg["labels"]["mark_shoulders"] = gl.get("mark_sh", False)
        cfg["labels"]["index"] = gl.get("label_index", False)
        cfg["band_cutoff"] = {int(k): float(v) for k, v in (st.get("band_cutoff") or {}).items()}
        cfg["band_hidden"] = [int(k) for k in (st.get("band_hidden") or [])]
        if st.get("label_over"):                          # eigene Texte / im Bild ausgeblendete Labels (nur die Abbildung)
            cfg["label_over"] = st["label_over"]
        if st.get("text_over"):                           # eigene Achsentitel, Legende, Inset (core.figtexts)
            cfg["text_over"] = st["text_over"]
        if st.get("extra_labels"):                        # eigene Labels (nur die Abbildung)
            cfg["extra_labels"] = st["extra_labels"]
        if gl["baseline"] == "off":
            cfg["baseline_nm"] = None
        elif gl["baseline"] == "manual":
            cfg["baseline_nm"] = [gl["bl_a"], gl["bl_b"]]
            cfg["baseline_mode"] = "window" if gl.get("bl_rule") == 2 else "series"
        else:
            cfg["baseline_nm"] = "auto"
            cfg["baseline_mode"] = gl["baseline"]
        cfg["ylim"] = [0, gl["ymax"]]
        if not gl["x_auto"] and gl["x_max"] > gl["x_min"]:
            cfg["xlim"] = [gl["x_min"], gl["x_max"]]
        own = (gl.get("axes") or {}).get("main") or {}
        TABS.axes_to_cfg(own, cfg)
        cfg["ylim_own"] = bool(own.get("y"))
        cfg["r2_mode"] = gl["r2"]
        cfg["labels"]["show_error"] = gl["show_err"]
        cfg["inset"]["table"] = gl["table"]
        cfg["figsize_in"] = list(FIGSIZE)
        if gl["size"] != "std":
            core.apply_export_size(cfg, gl["w_cm"], gl["h_cm"])
        ef = self.export_fmt()
        fmts = [e for e in ("pdf", "svg", "png") if ef.get(e)]
        cfg["extra_formats"] = fmts[1:]
        cfg["_main_fmt"] = fmts[0] if fmts else "pdf"
        imgs = []
        if st["structure_asset"]:
            imgs.append({"file": st["structure"], "id": "struktur", "width": st.get("struct_w", 17) / 100,
                         "prefer": "top",
                         "_asset": st["structure_asset"]})
        if st["photo_asset"]:
            imgs.append({"file": st["photo"], "id": "kuevette", "width": st.get("photo_w", 9) / 100,
                         "prefer": "right",
                         "_asset": st["photo_asset"]})
        cfg["images"] = imgs
        core.apply_text_format(cfg, self.text_format("epsilon"))
        return cfg

    # ------------------------------------------------------------ Farbe der Lösung
    def color_settings_changed(self, *_):
        if self._loading:
            return
        self.glob.update(color_show=self.cb_color.isChecked(), color_d=self.sp_color_d.value())
        st = self.series.get(self.current)
        if st is not None and self.sender() is self.sp_color_c:    # nur echte Eingabe merken
            st["color_c"] = self.sp_color_c.value()
        self.update_color()
        self.push_undo()

    def update_color(self):
        """Farbfeld aktualisieren: c (Serieneinheit) und d frei wählbar, Standard = höchste gemessene
        Konzentration in 1 cm."""
        on = bool(self.glob.get("color_show"))
        for w_ in (self.lbl_color, self.lbl_color_info):
            w_.setVisible(on)
        for sp in (self.sp_color_c, self.sp_color_d):       # Feld samt Beschriftung
            self._color_form.setRowVisible(sp, on)
        if not on or not self._color_spectra or self.current not in self.series:
            return
        spectra, cfg = self._color_spectra
        if not spectra:
            return
        st = self.series[self.current]
        unit = core.unit_text(cfg["conc_unit"])
        c = st.get("color_c") or max(s_["c"] for s_ in spectra)
        d = self.glob.get("color_d", 1.0)
        loading, self._loading = self._loading, True
        self.sp_color_c.setSuffix(f" {unit}")
        self.sp_color_c.setValue(c)
        self.sp_color_d.setValue(d)
        self._loading = loading
        a, covered = COLOR.solution_absorbance(spectra, c, d, cfg["path_length_cm"], cfg["max_abs_fit"])
        rgb, out_of_gamut = COLOR.absorbance_to_rgb(a)
        hx = COLOR.to_hex(rgb)
        self.lbl_color.setStyleSheet(f"background: {hx}; border: 1px solid #888; border-radius: 4px;")
        info = T("color_info", hex=hx, c=f"{c:g}", unit=unit, d=f"{d:g}")
        if covered < 0.95:
            info += "\n" + T("color_partial", p=round(100 * covered))
        if out_of_gamut:
            info += "\n" + T("color_gamut")
        self.lbl_color_info.setText(info)
        self.lbl_color_info.setStyleSheet(STYLE.WARN_CSS if covered < 0.95 else HINT_CSS)

    def show_hover(self, txt):
        if txt:
            self.quiet_status(txt)
        else:
            self.statusBar().clearMessage()

    def quiet_status(self, txt):
        """Text, der sich laufend ändert (Wert unter der Maus, Fortschritt): nur zeigen, nicht ansagen."""
        self._silent = True
        try:
            self.statusBar().showMessage(txt)
        finally:
            self._silent = False

    @staticmethod
    def hover_text(lam, val, name):
        return T("hover_abs", lam=lam, a=val, name=name) if val is not None else T("hover_lam", lam=lam)

    def pick_band(self, lam):
        """Doppelklick aufs Spektrum: λ als Bande hinzufügen bzw. (±2 nm) wieder entfernen."""
        try:
            bands = [float(x) for x in self.glob["bands"].replace(";", ",").split(",") if x.strip()]
        except ValueError:
            bands = []
        lam = round(lam)
        near = [b for b in bands if abs(b - lam) <= 2]
        if near:
            bands = [b for b in bands if b not in near]
            msg = T("band_removed", lam=f"{near[0]:g}")
        else:
            bands.append(lam)
            msg = T("band_added", lam=f"{lam:g}")
        self.ed_bands.setText(", ".join(f"{b:g}" for b in sorted(bands)))
        self.changed()
        QTimer.singleShot(0, lambda: self.statusBar().showMessage(msg, 6000))

    def text_format(self, key):
        """Textformat eines Tabs: eigenes Format (Menü Format, „nur dieser Tab“), sonst das für alle Tabs."""
        own = self.tab_fmt.get(key)
        if not own:
            return {**core.TEXT_DEFAULTS, **self.text_fmt}
        # eigenes Format ohne Linien (vor der Stilkarte gespeichert): Standard, nicht die globalen Linien
        return {**core.TEXT_DEFAULTS, **self.text_fmt, **TABS.LINE_DEFAULTS, **dict.fromkeys(core.SIZE_KEYS, 0.0),
                **own}

    def text_tab(self):
        """Offener Tab -> (Schlüssel für das Textformat oder None, Name, Optionen, die der Tab im Bild hat)."""
        w_ = self.main_tabs.currentWidget()
        name = self.main_tabs.tabText(self.main_tabs.currentIndex())
        if w_ is self.eps_page:
            return "epsilon", name, TABS.ALL_TEXT_OPTS
        if isinstance(w_, TABS.FigureTab) and w_.TEXT_OPTS:
            return w_.STATE_KEY, name, w_.TEXT_OPTS
        if getattr(w_, "STATE_KEY", None) == "nmr":        # eigene Spektren: nur die Schrift
            return "nmr", name, ("fonts",)
        return None, name, ()

    def edit_text_format(self):
        """Menü Format → Schrift und Rahmen: zeigt die Karte im offenen Tab (früher ein Dialog, Nutzerwunsch: keine
        Popups). Tabs ohne Textformat (Synthese, Verbindung, Weitere) melden das nur."""
        key, name, _ = self.text_tab()
        tab = self.main_tabs.currentWidget()
        card = self.tf_card if key == "epsilon" else getattr(tab, "tf_card", None) if key else None
        if card is None:
            self.statusBar().showMessage(T("tf_no_text", tab=name), 8000)
            return
        (self.steps if key == "epsilon" else tab.steps).reveal(card)
        if card.fold is not None:
            card.fold.set_open(True)
        area = card.parentWidget()
        while area is not None and not isinstance(area, QScrollArea):
            area = area.parentWidget()
        if area is not None:
            QTimer.singleShot(0, lambda: area.ensureWidgetVisible(card.box or card))
        if card.cmb_font is not None:
            card.cmb_font.setFocus()

    def update_text_format(self, key, changes):
        """Textformat ändern: key None = Standard aller Tabs, sonst das eigene Format dieses Tabs."""
        if key is None:
            self.text_fmt = {**self.text_fmt, **changes}
        else:
            self.tab_fmt[key] = {**self.text_format(key), **changes}
        for tf in [self.text_fmt] + ([self.tab_fmt[key]] if key is not None else []):
            for k in core.SIZE_KEYS:                   # Achsen-Schriftgrößen: auto = kein Schlüssel (alte Projekte)
                if not tf.get(k, 1):
                    tf.pop(k)
        self.text_format_changed()

    def set_own_text_format(self, key, on):
        """„Nur dieser Tab“: eigenes Format beginnt als Kopie des Standards; abgewählt gilt wieder der Standard."""
        if on:
            self.tab_fmt[key] = {**core.TEXT_DEFAULTS, **self.text_fmt}
        else:
            self.tab_fmt.pop(key, None)
        self.text_format_changed()

    def text_format_changed(self):
        """Nach jeder Änderung des Textformats: fehlende Schriften melden, alle gebauten Tabs neu zeichnen, Karten
        nachziehen, ein Rückgängig-Schritt."""
        for tf in [self.text_fmt] + list(self.tab_fmt.values()):
            for k_ in ("font", "symbol_font"):
                if tf.get(k_) and core.first_font([tf[k_]], None) is None:
                    self.log_signal.emit("  " + T("tf_missing", name=tf[k_]))
        self.render()
        for key in ("overlay", "uvkin", "fluo", "cv", "sec", "hcell", "epr", "irms", "hrms", "hplc", "xray", "dft"):
            if self._built(key):                       # ungebaute zeichnen beim Bauen mit dem neuen Format
                getattr(self, self._tab_spec(key)[0]).render()
        if self._built("nmr"):
            self.nmr_tab.text_format_changed()
        self.sync_text_cards()
        self.push_undo()

    def sync_text_cards(self):
        """Karten „Schrift und Rahmen“ aller gebauten Tabs zeigen den aktuellen Stand (auch nach Rückgängig)."""
        for card in self.findChildren(TABS.TextFormatCard):
            card.load()

    def _r2_digits_changed(self, *_):
        """Stellenzahl von R² gilt für alle Tabs der Verbindung: die anderen mit Fit neu zeichnen."""
        if self._loading:
            return
        self.changed()
        for key in ("cv", "sec", "epr"):
            if self._built(key):
                getattr(self, self._tab_spec(key)[0]).render()

    def clear_results(self):
        """Ohne Messdaten: Ergebnistabelle, Kacheln, SI-Zeile, Bildunterschrift und Methodentext leeren. Sonst blieben in
        einer neuen oder leeren Verbindung die Zahlen der zuvor geöffneten stehen (grafische Sichtung 2026-11-11)."""
        self._eps_wait = None
        if self.dragger:
            self.dragger.disconnect()
            self.dragger = None
        if self.hover:
            self.hover.disconnect()
            self.hover = None
        self.F = None
        self._last = None
        self._color_spectra = None
        self._row_keys = []
        self._uv_line = ("", "")
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        self.table.blockSignals(False)
        self.kpi_box.show_items([])
        self.txt_si.setText("")
        self.lbl_eps_cap.setText("")
        self.lbl_eps_methods.setText("")
        self.lbl_cap_bar.set_full("")
        self.label_card.fill([])
        self.lbl_eps_note.hide()
        try:
            self.update_color()
        except Exception:                                # die Farbe der Lösung ist Zugabe
            pass

    def render(self):
        """ε-Serie auswerten (Tabelle, SI-Zeile, Farbe) und zeichnen. Ist ein anderer Tab offen, wartet das Bild, bis es jemand
        braucht (`_drawn`): beim Öffnen einer Verbindung kostete es 0,2–0,6 s, ohne dass man es sah."""
        self._eps_wait = None
        has_data = bool(self.current and self.current in self.groups)
        self.preview_stack.setCurrentIndex(1 if has_data else 0)
        if not has_data:
            self.clear_results()
            return self._eps_synced()
        g = self.current
        try:
            cfg = self.make_cfg(g)
            core.setup_fonts(plt, cfg)
            cfg2, spectra, results = core.prepare_series(cfg, self.groups[g], g)
            args = (g, cfg2, spectra, results)
            if self._tab_keys[self.main_tabs.currentIndex()] == "eps":
                self._draw_eps(*args)
            self.fill_table(results, cfg2)
            self.update_si_line(results, cfg2)
            self._color_spectra = (spectra, cfg2)
            self.update_color()
            self._last = (cfg2, results)
            if self._tab_keys[self.main_tabs.currentIndex()] != "eps":
                self._eps_wait = args
        except Exception as e:
            self._eps_failed(e)
        self.push_undo()                               # auch wenn das Bild scheitert: Änderung speichern/rückgängig
        self._eps_synced()

    def _eps_failed(self, e):
        self.log_signal.emit(traceback.format_exc())
        self.statusBar().showMessage(f"{T('err_title')}: {e}", 8000)

    def _draw_eps(self, g, cfg2, spectra, results):
        core.setup_fonts(plt, cfg2)
        if self.dragger:
            self.dragger.disconnect()
            self.dragger = None
        if self.hover:
            self.hover.disconnect()
            self.hover = None
        before = self.follow_size(g)                   # neue Größe: verschobene Elemente bleiben an ihrem Platz
        self.canvas_host.set_figure_size(*cfg2["figsize_in"])
        self.F = self.eps_figure(cfg2, spectra, results, g, self.fig)
        if before is not None:
            self.F = self.follow_of(g).settle(self.series[g]["layout"], self.size_key(), self.F, before,
                                              lambda: self.eps_figure(cfg2, spectra, results, g, self.fig))
        self._eps_mouse()
        rows = getattr(self.F, "label_rows", [])
        self.label_card.fill(TABS.card_rows(self.F))
        notes = TABS.label_number_notes(rows)          # eigener Text mit Zahl: weicht von Tabelle/SI ab
        acts = self._eps_notes()                       # nach früherer Regel ausgewertet, korrigiert gelesen
        acc = STYLE.colors()["accent"]
        self.lbl_eps_note.setText("\n".join("⚠ " + n for n in notes) if not acts else "<br>".join(
            ["⚠ " + html.escape(n) for n in notes] +
            [f'⚠ {html.escape(n)} <a href="{h}" style="color:{acc}; text-decoration:none">{html.escape(ln)}</a>'
             for n, h, ln in acts]))
        self.lbl_eps_note.setVisible(bool(notes or acts))
        curves = CURVES.eps_curves(self.F, cfg2, spectra, results, self.groups[g])
        self.hover = CURVES.CurveHover(self.F, curves, self.show_hover, self.hover_text, self.pick_band)
        self.sync_image_sizes(self.F.current_layout())
        self.canvas.draw_idle()
        self.notice_fixed()

    def _eps_mouse(self):
        """Ziehen und Rechtsklick im Bild; die Menüs gehören zur Karte „Beschriftungen im Bild“."""
        if self.dragger:
            self.dragger.disconnect()
        self.dragger = GuiDragger(self.F, self.layout_changed, self.label_card.popup, self.label_card.popup_empty)

    def eps_drawn(self):
        """Das ausstehende Bild der ε-Serie jetzt zeichnen; was dabei an Vorgaben dazukommt, ist keine Änderung des Nutzers."""
        args, self._eps_wait = self._eps_wait, None
        if args is None or args[0] not in self.series or args[0] not in self.groups:
            return

        def draw():
            try:
                self._draw_eps(*args)
            except Exception as e:
                self._eps_failed(e)
        self.warmer.silent(draw)
        self._eps_synced()

    @staticmethod
    def glob_default(key):
        return DEFAULT_GLOB[key]

    def _eps_synced(self):
        """Neue Oberfläche des ε-Tabs nach dem Zustand richten."""
        p = self.__dict__.get("eps_panel")
        if p is not None and self._eps_wait is None:   # sonst nach dem Zeichnen (`eps_drawn`)
            p.sync_soon()

    def set_extra_labels(self, extra):
        """Eigene Labels der gewählten Serie (bleiben bei neuen Messdaten: Achsenbruchteile, an keiner Bande)."""
        st = self.series.get(self.current)
        if st is None:
            return
        if extra:
            st["extra_labels"] = extra
        else:
            st.pop("extra_labels", None)
        self.render()

    def set_label_over(self, over):
        """Karte „Beschriftungen im Bild“ (gewählte Serie): eigene Texte/ausgeblendete Labels, neu zeichnen (ein
        Rückgängig-Schritt). Hängt an den Banden der Messdaten (SERIES_DATA_KEYS) und bleibt bei „Standardwerte“."""
        st = self.series.get(self.current)
        if st is None:
            return
        TABS.split_over(st, over)                          # feste Texte (txt:…) nach text_over: bleiben bei neuen Messdaten
        self.render()

    def size_key(self):
        gl = self.glob
        return "std" if gl["size"] == "std" else f"{gl['w_cm']:g}x{gl['h_cm']:g}"

    def get_layout(self, g):
        lay = self.series[g]["layout"] or {}
        if lay and not all(isinstance(v, dict) for v in lay.values()):
            lay = {"std": lay}                       # altes Format (eine Größe)
            self.series[g]["layout"] = lay
        return lay.setdefault(self.size_key(), {})

    def follow_size(self, g):
        """Lage verschobener Elemente für eine neue Größe übernehmen (`layout_follow`), auch in den nicht gezeigten Serien
        (die Größe gilt für alle). -> frühere Überlappungen im Bild von g oder None"""
        out = {}
        for k in self.groups:
            self.get_layout(k)                         # altes Format (eine Größe) zuerst umstellen
            out[k] = self.follow_of(k).start(self.series[k]["layout"], self.size_key(), self.F if k == g else None)
        return out.get(g)

    def follow_of(self, g):
        """Gedächtnis der Größe je Serie; Öffnen und Rückgängig legen die Serie neu an: dann ein neues."""
        memo, st = self.__dict__.setdefault("_follow", {}), self.series[g]
        if g not in memo or memo[g][0] is not st:
            memo[g] = st, TABS.LayoutFollow()
        return memo[g][1]

    def layout_changed(self, layout):
        if not self.current or self.F is None:
            return
        if not layout:                                 # nichts bewegt
            return
        ex = TABS.move_extra_labels(self.series[self.current].get("extra_labels"), layout)
        if ex is not None:                             # eigene Labels: Lage im Eintrag, nicht im Layout je Größe
            self.series[self.current]["extra_labels"] = ex
        stored = self.get_layout(self.current)
        layout = dict(stored, **layout)
        if layout != stored:
            self.series[self.current]["layout"][self.size_key()] = layout
        self.sync_image_sizes(layout)
        self.push_undo()

    def sync_image_sizes(self, layout):
        """Größenfelder an die tatsächliche Bildgröße anpassen (Mausrad, automatisches Verkleinern)."""
        st = self.series.get(self.current)
        if not st:
            return
        self._loading = True
        for key, field, spin in (("image_struktur", "struct_w", self.sp_struct_w),
                                 ("image_kuevette", "photo_w", self.sp_photo_w)):
            if key in layout and len(layout[key]) == 4:
                st[field] = round(layout[key][2] * 100, 1)
                spin.setValue(st[field])
        self._loading = False

    def image_size_changed(self, iid, value):
        """Größe aus dem Zahlenfeld: Breite setzen, Mittelpunkt und Seitenverhältnis behalten."""
        if self._loading or not self.current:
            return
        st = self.series[self.current]
        st["struct_w" if iid == "struktur" else "photo_w"] = value
        lay = self.get_layout(self.current)
        key = f"image_{iid}"
        if key in lay and len(lay[key]) == 4:
            x, y, w, h = lay[key]
            nw = value / 100
            nh = h * nw / w
            nx = min(max(x + (w - nw) / 2, 0.0), max(0.0, 1 - nw))     # in der Achse halten
            ny = min(max(y + (h - nh) / 2, 0.0), max(0.0, 1 - nh))
            lay[key] = [nx, ny, nw, nh]
        self.timer.start()

    def reset_layout(self):
        if self.current:
            self.get_layout(self.current)
            self.series[self.current]["layout"][self.size_key()] = {}
            self.follow_of(self.current).cleared.add(self.size_key())
            self.render()

    def eps_styled(self, cfg, g):
        """Bildstil der SI für eine ε-Abbildung (nur SI und Export, wie `FigureTab.drawing_style`): Größe, Schrift, TIFF und eine
        Kopie der Lagen; Auswertung und Zustand bleiben."""
        style, gl = PRE.for_tab(PRE.active(), "eps"), self.glob
        if style is None:
            return cfg
        w, h = (v * 2.54 for v in FIGSIZE) if gl["size"] == "std" else (gl["w_cm"], gl["h_cm"])
        w, h = PRE.size_cm(style, w, h)
        core.apply_export_size(cfg, w, h)
        core.apply_text_format(cfg, self.text_format("epsilon"))
        PRE.fit_cfg(cfg, style)
        lay = self.series[g].get("layout") or {}
        if not all(isinstance(v, dict) for v in lay.values()):
            lay = {"std": lay}                       # altes Format (eine Größe)
        cfg.update(_style=style, _layout=copy.deepcopy(lay.get(f"{w:g}x{h:g}") or lay.get(self.size_key()) or {}))
        cfg["extra_formats"] = cfg["extra_formats"] + PRE.more_formats(style)
        return cfg

    def eps_figure(self, cfg2, spectra, results, g, fig):
        """Abbildung einer ε-Serie (Vorschau, Export, SI, Folien gleich) samt Linienbreiten der Stilkarte (glob)."""
        style = cfg2.get("_style")
        with core.layout_dpi(fig, build=True):                         # Vorschau wie Export angeordnet
            F = core.build_figure(plt, cfg2, spectra, results, cfg2["_layout"] if style else self.get_layout(g), fig=fig)
            TABS.apply_lines(F.fig, self.text_format("epsilon"))
            TABS.FT.apply_to(F, F.fig, (self.series.get(g) or {}).get("text_over"))   # eigene feste Texte (core.figtexts)
            if style and F.fit_inset():
                self.skip_part(T("pre_table_off"), part="UV-Vis")
        if style:
            PRE.finish(F.fig, style)
            PRE.raster(F, style)
        return F

    def reset_defaults(self):
        """ε-Tab: Darstellung auf DEFAULT_GLOB (außer EPS_RESET_KEEP), für die gewählte Serie das Layout. Auswertung
        (auch Cutoff/Ausblenden je Bande), Schichtdicke, Export, Molmasse, Struktur, Foto, Lösungsmittel und
        Konzentrationen bleiben. Rückgängig holt alles zurück."""
        self.glob.update({k: v for k, v in DEFAULT_GLOB.items() if k not in EPS_RESET_KEEP})
        self.glob.pop("axes", None)                      # y-Bereich, Teilstriche, Zahlen (x steht in x_min/x_max)
        st = self.series.get(self.current)
        if st is not None:
            st["layout"] = {}
        self.apply_globals()
        self.apply_series_widgets()
        self.render()
        self.push_undo()
        self.statusBar().showMessage(T("xr_reset_display_done"), 6000)

    def clear_tab(self, key):
        """„Tab leeren“ (Nutzerwunsch): Zustand des Tabs wie frisch gebaut – geladene Dateien vergessen, Einstellungen
        und eigenes Textformat auf Standard. Dateien im Ordner der Verbindung bleiben. Ohne Rückfrage, ein
        Rückgängig-Schritt: wie Rückgängig über set_state, Vorgaben beim ersten Zeichnen erst danach erfassen.
        Verbindung: alles außer dem Namen; wie jede Änderung der Verbindung erreicht das alle Tabs (ε-Serien behalten
        ihre Molmasse: die Verbindung nennt keine mehr). Zeigt der Zeichner (Struktur/Schema) etwas, öffnet er danach
        eine neue leere CDXML wie `remove_scheme`; die bisherige Datei bleibt unverändert."""
        if not key or self._restoring:
            return
        if not self.save_drawings():                   # Zeichnung zuerst speichern: ihre Übernahme gehört vor den Schnappschuss
            return
        self._flush_edits()                            # laufende Eingabe (Feld mit Fokus, Vorschrift) vorher übernehmen
        kind = {"compound": "structure", "syn": "scheme"}.get(key)
        if kind and self.project_dir and PRJ.cdxml_has_content(self.chemdraw_file(kind)):
            # Zeichner leeren wie remove_scheme: neue leere CDXML; die alte Datei bleibt unberührt, Rückgängig zeigt sie wieder
            import uuid
            fresh = Path(self.project_dir) / PRJ.STRUCTURES / f"{kind}-{uuid.uuid4().hex[:8]}.cdxml"
            fresh.write_text(PRJ.EMPTY_CDXML, encoding="utf-8")
            self._fresh_draw[kind] = fresh
        state = json.loads(self._snap())
        name = (state.get("compound") or {}).get("name")
        state[key] = {"name": name} if key == "compound" and name else {}     # Verbindung: der Name bleibt
        (state.get("text_tabs") or {}).pop("epsilon" if key == "eps" else self._tab_class(key).STATE_KEY, None)
        self._restoring = True
        self._series_kept = None                       # ε: Serien-Einstellungen gehörten den vergessenen Messdaten
        self.set_state(state, partial=True)
        rt = getattr(self.__dict__.get(self._tab_spec(key)[0]) if key != "eps" else None, "right_tabs", None)
        if rt is not None:                             # wie ein neuer Tab: Abbildung mit Anleitung, kein leeres Ergebnis
            rt.setCurrentIndex(0)
        QTimer.singleShot(200, self._end_clear)
        self.statusBar().showMessage(T("tab_cleared"), 6000)

    def _end_clear(self):
        self._restoring = False
        self.push_undo()
        self.sync_main_button()

    def update_si_line(self, results, cfg):
        st = self.series.get(self.current) or {}
        self.ed_solvent.setText(st.get("solvent", ""))
        self._uv_line = SI.uvvis_line(results, cfg, st.get("solvent", ""))
        self.txt_si.setText(self._uv_line[1] or T("si_uv_none"))
        cap = "<b>Figure Sn</b>: " + self.eps_caption(self.current, cfg["path_length_cm"], self.export_name())
        self.lbl_eps_cap.setText(cap)
        self.lbl_cap_bar.set_full(T("caption_bar") + " · " + html.unescape(re.sub(r"<[^>]+>", "", cap)),
                                  rich=html.escape(T("caption_bar")) + " · " + cap)
        try:
            txt = self.eps_methods_text(marked=True)        # Anzeige wie Word (Größen kursiv), kopiert wird Klartext
        except Exception:                                    # der Text ist Zugabe: nie das Zeichnen stören
            txt = ""
        self.lbl_eps_methods.setText(txt or T("si_methods_none"))

    def eps_caption(self, g, path_cm, name):
        """Bildunterschrift der Serie für die SI (HTML): Lösungsmittel aus der Serie, Schichtdicke aus dem Bild."""
        solv = (self.series.get(g) or {}).get("solvent", "").strip()
        return (f"UV-Vis spectra of <b>{html.escape(name)}</b>" + (f" in {SI.chem_html(solv)}" if solv else "")
                + f", measured in {path_cm:g} cm quartz cuvettes."
                + core.energy_draw.caption((self.glob.get("axes") or {}).get("main")))

    def copy_eps_caption(self):
        cap = self.lbl_eps_cap.text()
        IRMS.copy_rich(html.unescape(re.sub(r"<[^>]+>", "", cap)), cap)
        self.statusBar().showMessage(T("si_caption_copied") if cap else T("si_caption_none"), 6000)

    def solvent_changed(self):
        st = self.series.get(self.current)
        if st is not None and self.ed_solvent.text().strip() != st.get("solvent", ""):
            st["solvent"] = self.ed_solvent.text().strip()
            self.render()

    def uvvis_si_parts(self):
        """UV-Vis-Zeile je Serie mit Ergebnissen (für den SI-Export)."""
        return [line for _, line in self.uvvis_si_parts_by_series()]

    def uvvis_si_parts_by_series(self):
        """[(Serie, (Klartext, HTML))] in derselben Reihenfolge (Austauschdatei: Zeile ↔ Serie)."""
        out = []
        for g in self.groups:
            try:
                cfg2, _, results = core.prepare_series(self.make_cfg(g), self.groups[g], g)
            except Exception as ex:                    # fehlt sonst unbemerkt in der SI
                self.log_signal.emit(T("si_series_failed", name=g, error=ex))
                self.say_error(T("si_series_failed", name=g, error=ex))
                continue
            line = SI.uvvis_line(results, cfg2, (self.series.get(g) or {}).get("solvent", ""))
            if line[0]:
                out.append((g, line))
        return out

    @staticmethod
    def _eps_methods(cfg, results, spectra, solvent, with_results=True, marked=False):
        """`SI.eps_methods`; bei einem manuellen Basislinienfenster mit dem Satz, der genau diese Rechnung nennt (dort
        steht immer „range of lowest absorbance“)."""
        bl = cfg.get("_baseline_info")
        if not bl or not isinstance(cfg.get("baseline_nm"), (list, tuple)):
            return SI.eps_methods(cfg, results, spectra, solvent, with_results, marked=marked)
        txt = SI.eps_methods(dict(cfg, _baseline_info=None), results, spectra, solvent, with_results, marked=marked)
        a, b = bl["window"]
        if cfg.get("baseline_mode") == "window":
            s = (f"Each spectrum was baseline-corrected by subtracting its mean absorbance between {a:.0f} and {b:.0f} nm "
                 "(window chosen manually).")
        else:
            s = (f"Each spectrum was baseline-corrected by its median absorbance between {a:.0f} and {b:.0f} nm (window chosen "
                 "manually)")
            if len(spectra) >= 3:
                s += SI.kept_text(bl)
            s += "."
        return txt.replace("At each band, ", (s if marked else s.replace("`", "")) + " At each band, ", 1)

    def eps_methods_text(self, groups=None, with_results=True, marked=False):
        """SI-Text zur ε-Bestimmung je Serie (englisch, si.lines.eps_methods; marked: Größen `x` für Word)."""
        out = []
        for g in (groups or list(self.groups)):
            try:
                cfg2, spectra, results = core.prepare_series(self.make_cfg(g), self.groups[g], g)
            except Exception as ex:
                self.log_signal.emit(T("si_series_failed", name=g, error=ex))
                self.say_error(T("si_series_failed", name=g, error=ex))
                continue
            txt = self._eps_methods(cfg2, results, spectra, (self.series.get(g) or {}).get("solvent", ""),
                                    with_results, marked=marked)
            if txt:
                out.append((f"Series {'sample' if g == core.DEFAULT_SERIES else g}: "   # englischer Text: nie „probe“
                            if len(self.groups) > 1 and g else "") + txt)
        return "\n\n".join(out)

    def copy_eps_methods(self):
        self.collect_globals()
        txt = self.eps_methods_text()
        if txt:
            QApplication.clipboard().setText(txt)
        self.statusBar().showMessage(T("si_methods_copied") if txt else T("si_methods_none"), 6000)

    def si_available(self):
        """Teile der SI, für die Daten da sind."""
        xt = self.xray_tab
        return dict(char=True, nmr=self.nmr_tab.has_si(),
                    figs=bool(self.groups) or any(t.F is not None or getattr(getattr(t, "qy", None), "res", None) for t in self.figure_tabs()),
                    methods=bool(self.si_methods_blocks()),
                    xray=any(xt.structure(e) is not None for e in xt.entries()),
                    dft=self.dft_has_data())

    def dft_has_data(self) -> bool:
        """Hat der DFT-Tab etwas für die SI? Eine Bedingung für Einzel- und Gesamt-SI: lesbare Rechnungen (samt
        Ladungen/HOMA), IRC, Orbitalübersicht, NICS (Scan oder Gitter), ACID (Cube oder AICD-Ausgabe), lesbare NBO-Ausgabe."""
        ds = self.dft_state
        acid = ds.get("acid") or {}
        if (ds.get("profile") or {}).get("irc") or (ds.get("nics") or {}).get("files") or acid.get("cube") \
                or acid.get("inc"):
            return True
        if not (ds.get("entries") or (ds.get("nbo") or {}).get("files")):
            return False                                # ohne Einträge den Tab nicht bauen
        dt = self.dft_tab
        return any(dt.calc_of(e) is not None for e in dt.entries()) or dt.nbo.has_data() \
            or any((e.get("orbpanel") or {}).get("on") for e in dt.entries())

    def si_figure_choices(self):
        """[(Schlüssel, Titel)] der Tabs mit Abbildung für die Auswahl im SI-Dialog (Reihenfolge wie die SI)."""
        out = [("eps", T("tab_eps"))] if self.groups else []
        for t in self.figure_tabs():
            t.ensure_rendered()
            if t.F is not None:
                k = self.tab_key_of(t)
                out.append((k, T(self._tab_spec(k)[3])))
        if self.dft_has_data():
            out.append(("dft", T("tab_dft")))
        return out

    def si_parts_saved(self):
        """Gewählte Teile des SI-Exports (QSettings `si_parts`, Karte „SI-Export“ im Tab Verbindung). Abbildungen und
        Methodentexte, neu in 1.24/1.24.1, einmalig mit ausgewählt. Hat die Verbindung einen eigenen Aufbau, gilt der."""
        own = SIDOC.parts(self)
        if own is not None:
            return own
        saved = self.settings.value("si_parts", "char,nmr,figs,methods,xray,dft")
        saved = set(str(saved).split(",")) if saved else set()
        if not self.settings.value("si_parts_figs"):
            saved |= {"nmr", "figs"}
            self.settings.setValue("si_parts_figs", 1)
        if not self.settings.value("si_parts_methods"):
            saved |= {"methods"}
            self.settings.setValue("si_parts_methods", 1)
        return saved & set(SI_PARTS)

    def set_si_parts(self, parts):
        if SIDOC.set_parts(self, parts):
            return
        self.settings.setValue("si_parts", ",".join(k for k in SI_PARTS if k in parts))

    def export_pptx_slides(self, keys=None, cards=False):
        """„PPTX“ im Tab „Export“: die Abbildungen der gewählten Tabs (`keys`, sonst alle) wie in der SI (Bild +
        Unterschrift), eine Folie je Abbildung, als <Verbindung>_slides.pptx nach figures/. cards: nur die Abbildungen
        gewählter Karten (gespeicherte Auswahl, Entscheidung 182)."""
        from elucida.app import slides_more as SLIDES
        keep = (lambda k, b: EXPORTTAB.si_keep(self, k, b)) if cards else (lambda k, b: b)       # noqa: E731
        from elucida.si import pptx as PPTX
        if not self.ensure_project():
            return None
        pdir = Path(self.project_dir)
        off = set() if keys is None else ({"eps", "xray", "dft"} | set(COMP.SI_FIG_KEYS)) - set(keys)
        name = (self.compound or {}).get("name") or self.export_name()
        work = PRJ.work_dir(pdir, "pptx")
        with self.collecting_skips(), SIDOC.styled(self):
            blocks, used, eps_done = [], [], False
            for t in self.figure_tabs():                  # Reihenfolge der Tabs: IR + EA, HRMS vor ε (Entscheidung 99)
                k = self.tab_key_of(t)
                if k not in ("irms", "hrms", "hplc") and not eps_done:
                    eps_done = True
                    if "eps" not in off and self.groups:
                        blocks += keep("eps", self.si_part("eps", lambda: self.si_eps_figures(work, name)))
                if k not in off:
                    blocks += keep(k, self.si_part(k, lambda t=t: t.si_figure(work, name)))
                    if k == "overlay":
                        blocks += self.si_part(k, lambda: SLIDES.nto(self, work, name))
            if "xray" not in off and any(self.xray_tab.structure(e) is not None for e in self.xray_tab.entries()):
                blocks += self.si_part("xray", lambda: SLIDES.xray(self, cards))
            if "dft" not in off and self.dft_has_data():
                blocks += self.si_part("dft", lambda: SLIDES.orbitals(self, work, cards))
                blocks += keep("dft", self.si_part("dft", lambda: self.dft_tab.pages.si_figures(work, name, page=False)))
            figs = PPTX.figures_from_blocks(blocks)
            if not figs:
                return self.notify(T("pptx_none"))
            try:
                p = PPTX.write_pptx(PRJ.staging(pdir, "pptx") / (PRJ.export_stem(self.export_name(), "slides")
                                                                  + ".pptx"), figs)
                p = self.place_exports([p])[0]
            except PermissionError as e:
                return self.error(T("report_locked", p=getattr(e, "filename", "") or ""))
            data = set(self.export_keys())               # nur Tabs mit Daten nennen
            sel = [T("tab_eps") if k == "eps" else T(self._tab_spec(k)[3]) for k in sorted(off) if k in data] \
                if not cards else EXPORTTAB.off_names(self, "pptx")
            used = [T("pptx_used", n=len(figs))] + ([T("si_used_figs_off", tabs=", ".join(sel))] if sel else [])
            self.exported([p.parent], [p], used)
        return p

    def copy_figure(self):
        """Bearbeiten › Abbildung kopieren (SVG), Strg+Umschalt+C (Entscheidung 128): Abbildung des offenen Tabs (sichtbare
        Seite) genau wie im Export als SVG + PNG-Ersatz in die Zwischenablage; ohne Abbildung eine Einblendung."""
        try:
            with tempfile.TemporaryDirectory() as tmp:
                res = self.figure_for_copy(tmp)
                if isinstance(res, str):
                    return self.notify(res, ms=6000)
                svg, png = (Path(p).read_bytes() for p in res)
            from elucida.app.drawing_clipboard import copy_picture
            copy_picture(svg, png)
        except Exception as ex:                           # Zwischenablage oder Abbildung: melden, nie abstürzen
            self.log_signal.emit("".join(traceback.format_exception(ex)))
            return self.notify(T("copy_fig_failed", e=str(ex) or type(ex).__name__), ms=8000)
        self.notify(T("copy_fig_done"), ms=4000)

    def figure_for_copy(self, tmp):
        """(SVG, PNG) der Abbildung des offenen Tabs in tmp, sonst der Grund (Text). Baut keinen Tab."""
        tabs = getattr(self, "main_tabs", None)          # Übersicht, Projektseite: keine Verbindung sichtbar
        if not self.project_dir or tabs is None or not tabs.isVisibleTo(self):
            return T("copy_fig_none")
        i = tabs.currentIndex()
        key = self._tab_keys[i] if 0 <= i < len(self._tab_keys) else None
        if key == "eps":
            figs = self.si_eps_figures(tmp, self.export_name()) if self.groups else []   # derselbe Weg wie die SI
            imgs = [b for b in figs if b[0] == "image"]
            gs = list(self.groups)
            if not imgs:
                return T("copy_fig_none")
            img = imgs[gs.index(self.current) if self.current in gs else 0]
            return img[4], img[1]
        tab = self.__dict__.get(self._tab_spec(key)[0]) if key and key not in ("eps", "compound", "export") else None
        if tab is None or not hasattr(tab, "copy_figure"):
            return T("copy_fig_none")
        return tab.copy_figure(tmp)

    def legacy_si_off(self):
        """Frühere Abwahl dieses Rechners (QSettings `si_figs_off`, bleibt stehen) für Verbindungen ohne eigene Auswahl."""
        return set(str(self.settings.value("si_figs_off", "") or "").split(",")) - {""}

    def si_figs_off(self):
        """Tabs, deren Abbildung nicht in die SI soll: Auswahl der Verbindung (Tab „Export“, Spalte „SI“; gilt für
        „SI (Word)“ und die Gesamt-SI, Entscheidung 67). Die frühere Abwahl dieses Rechners (QSettings `si_figs_off`)
        übernimmt `open_project` einmal in Verbindungen ohne eigene Auswahl; danach gilt nur die Verbindung."""
        return set(self.export_state.get("si_off") or ()) - {""}

    def set_si_figs_off(self, off):
        self.export_state["si_off"] = sorted(set(off) - {""})
        self.push_undo()

    def export_si_dialog(self):
        """„SI (Word)“: exportiert direkt mit der Auswahl der Karte „SI-Export“ im Tab Verbindung (früher ein Dialog,
        Nutzerwunsch: keine Popups). Gewählte Teile ohne Daten fallen weg und werden gemeldet; die Auswahl bleibt."""
        if not self.ensure_project():
            return
        avail = self.si_available()
        saved = self.si_parts_saved()
        parts = [k for k in SI_PARTS if k in saved and avail[k]]
        empty = [T("si_chip_" + k) for k in SI_PARTS if k in saved and not avail[k]]
        if not parts:
            self.notify(T("si_nothing_selected"), [(T("si_card_link"), self.show_si_card)])
            return
        self._si_pre_used = [T("si_parts_without_data", parts=", ".join(empty))] if empty else []   # in die Meldung
        try:
            self.export_si(parts, self.si_figs_off())
        finally:
            self.__dict__.pop("_si_pre_used", None)

    def show_si_card(self):
        """Klick aus der Meldung: Auswahl der SI (Karte „SI (Word)“ und Spalte „SI“) im Tab „Export“ zeigen."""
        self.show_tab("export")
        card = self.export_tab.grp_si
        self.export_tab.steps.reveal(card)
        area = self.export_tab._footer_parts[0]
        QTimer.singleShot(0, card, lambda: area.ensureWidgetVisible(card))

    def export_si(self, parts=SI_PARTS, skip_figs=()):
        """SI-Abschnitt der Verbindung als Word-Datei: Charakterisierungsabsatz (m.p.; IR; HR-MS; UV-Vis;
        Elementaranalyse), Kristalldaten, ausgewählte Parameter und Bildunterschriften aus dem X-Ray-Tab, DFT-Rechnungen
        (zweispaltig) – je nach Auswahl."""
        if not self.ensure_project():
            return
        pdir = Path(self.project_dir)
        name = core.safe_name(self.export_name())
        steps = 6 + (len([k for k in self.export_keys() if k not in skip_figs]) if "figs" in parts else 0)
        with self.collecting_skips(), EXPRUN.running(self, T("export_running"), steps):    # unlesbare Teile auslassen und in der Meldung nennen
            self._si_progress = True
            try:
                PRJ.check_targets(PRJ.export_dir(pdir, PRJ.SI_DIR) / f"{name}_SI{e}" for e in (".docx", ".pdf")
                                  if self.si_files() in ("both", e[1:]))           # offen in Word: gleich sagen, nicht nach einer Minute
                blocks, missing = self.si_blocks(parts, skip_figs)
                self.si_step("Word")
                form = SIDOC.chosen(self, "form") or {}
                SI.set_template("group", page_numbers=form.get("pages", True), naming=form.get("naming", ""))
                blocks = FLOW.layout(FLOW.single(blocks, form.get("toc", True), bool(SIDOC.own_structure(self))))
                try:
                    files = self.write_si(PRJ.export_dir(pdir, PRJ.SI_DIR) / f"{name}_SI.docx", blocks)
                finally:
                    SI.set_template("group")
                files = self.place_exports(files) or files if self.is_quick() else files     # Schnellauswertung: Zielordner
                p = Path(files[0])
            except EXPRUN.Cancelled:
                return self.notify(T("export_cancelled"), ms=8000)
            except PermissionError as e:
                return self.error(T("report_locked", p=getattr(e, "filename", "")))
            except Exception as e:
                self.log_signal.emit(traceback.format_exc())
                return self.error(str(e))
            finally:
                self.__dict__.pop("_si_progress", None)
                self.statusBar().clearMessage()
            style = SIDOC.chosen(self, "style")
            used = self.__dict__.pop("_si_pre_used", []) + ([SIDOC.style_line(style)] if style else []) + self.si_used(parts, skip_figs) + \
                ([T("si_missing", parts=", ".join(missing))] if missing else [])
            links = [(T("si_card_link"), self.show_si_card)] + \
                [(T(self._tab_spec(k)[3]), lambda k=k: self.show_tab(k)) for k in dict.fromkeys(k for k, _ in self._si_tables)]
            rel = p.relative_to(pdir) if p.is_relative_to(pdir) else p      # Einblendung: kurz, ohne Benutzerpfad
            self.exported([p.parent], files, used, links, head=T("si_written", p=str(rel)))

    def si_files(self):
        """Dateien der SI: „docx“, „pdf“ oder „both“ (gilt für Verbindung und Projekt, auf diesem Rechner)."""
        v = str(self.settings.value("si_files", SI_FILES) or "")
        return v if v in ("docx", "pdf", "both") else SI_FILES

    def set_si_files(self, v):
        self.settings.setValue("si_files", v)
        from elucida.app import si_cards as SC
        SC.sync_files(self)

    def write_si(self, path, blocks):
        """Fertig gesetzte SI schreiben -> [Dateien]. Geht nur das PDF nicht, bleibt die Word-Datei und die Meldung nennt den Grund.
        Word-Datei und PDF entstehen im Zwischenordner und ersetzen die alten erst zusammen."""
        stage = PRJ.staging(self.project_dir or self.publication_dir, "si_file")
        try:
            made = self._write_si(stage / Path(path).name, blocks)
            out = [Path(path).with_name(f.name) for f in made]
            PRJ.check_targets(out)
            for f, dst in zip(made, out):
                EXPRUN.put(f, dst)
            return out
        finally:
            shutil.rmtree(stage, ignore_errors=True)

    def _write_si(self, path, blocks):
        want, out = self.si_files(), []
        if want != "pdf":
            out.append(SI.write_docx(path, blocks))
        if want != "docx":
            from elucida.si import pdf as PDF
            self.si_step("PDF")
            missed = []
            try:
                out.append(PDF.write_pdf(Path(path).with_suffix(".pdf"), blocks, missed=missed))
            except Exception as ex:
                if not out:
                    raise
                self.skip_part(ex, part="PDF")
            for name in missed:
                self.skip_part(T("si_pdf_emf"), part=name)
        return out

    def si_step(self, part):
        """SI (Word) läuft (≈ 30–60 s): Teil in der Fußleiste nennen und neu zeichnen, damit das Fenster nicht als „Keine
        Rückmeldung“ gilt; Eingaben warten wie bei „Alles exportieren“. Nur aus export_si (Gesamt-SI hat ihren Dialog)."""
        run = self.__dict__.get("_export_run")
        if run is not None and run.prefix:                     # Gesamt-SI: Teil hinter der Verbindung
            run.step(f"{run.prefix} {part}", 0)
        elif self.__dict__.get("_si_progress"):
            self.quiet_status(T("si_progress", part=part))     # wie demo_progress: keine Meldung, kein Protokoll
            if run is not None:
                run.step(T("si_progress", part=part))
            else:
                QApplication.processEvents(QEventLoop.ExcludeUserInputEvents)

    def si_used(self, parts, skip_figs):
        """Zeilen der Exportmeldung: benutzte Teile, abgewählte Abbildungen (Karte „SI-Export“), Tabellen mit eigenem
        „In die SI“ (stehen in ihrem Tab, nicht in der Karte)."""
        out = [T("si_used_parts", parts=", ".join(T("si_chip_" + k) for k in SI_PARTS if k in parts))]
        if "figs" in parts:
            data = set(self.export_keys())                # Tabs mit Daten, ohne sie zu bauen oder zu zeichnen
            off = [T("tab_eps") if k == "eps" else T(self._tab_spec(k)[3]) for k in COMP.SI_FIG_KEYS
                   if k in skip_figs and k in data] if set(skip_figs) != self.si_figs_off() else EXPORTTAB.off_names(self)
            if off:
                out.append(T("si_used_figs_off", tabs=", ".join(off)))
        if self._si_tables:
            out.append(T("si_used_tables", t=", ".join(f"{lab} ({T(self._tab_spec(k)[3])})" for k, lab in self._si_tables)))
        return out

    def si_part(self, key, fn, default=None):
        """Ein Teil der SI-Sammlung: fn(); Fehler -> nur diesen Teil auslassen und melden (`skip_part`; `key` = Tab,
        benennt den Teil, wenn der Fehler keine Datei nennt)."""
        try:
            return fn()
        except Exception as ex:
            self.skip_part(ex, part=T(self._tab_spec(key)[3]) if key in self._TAB_BUILD_ORDER else "UV-Vis")
            return [] if default is None else default

    def si_blocks(self, parts=SI_PARTS, skip_figs=()):
        """-> (Blöcke für SI.write_docx, fehlende Teile). skip_figs: Tabs (Schlüssel wie si_figure_choices) ohne
        Abbildung; ihre Zeilen im Charakterisierungsabsatz bleiben."""
        doc = SIDOC.stored(self)                        # eigener Aufbau der Verbindung (si/document.py)
        if doc is not None:
            return SIDOC.single_blocks(self, doc, parts, skip_figs)
        self.__dict__.pop("_si_report", None)           # Maße eines früheren Aufbaus gelten nicht mehr
        comp = self.compound or {}
        title = self.syn_tab.st.get("name") or comp.get("name") or Path(self.project_dir or ".").name
        self.skip_eps_error()
        self._si_tables = []                            # Tabellen mit eigenem „In die SI“ (Exportmeldung)
        blocks, missing, plain = [], [], ""
        if "char" in parts:
            self.si_step(T("si_chip_char"))
            blocks, missing, plain = self.si_part("syn", lambda: self.si_char_blocks(comp, title),
                                                  ([("synthesis", title)], [], ""))
            blocks = FLOW.tag(self.si_part("syn", self.syn_tab.gp_blocks, []) + blocks, "syn")     # Einzel-SI: allgemeine Vorschrift davor
        elif title:
            blocks = [("heading", title)]
        self._si_plain = plain
        if "nmr" in parts and self.nmr_tab.has_si() and self.project_dir:
            self.si_step(T("tab_nmr"))
            blocks += [("pagebreak",)] + FLOW.tag(self.si_part(
                "nmr", self.si_nmr_blocks), "nmr")
        if "figs" in parts and self.project_dir:
            figs = self.si_figure_blocks(PRJ.work_dir(self.project_dir, "si"), title, skip_figs)
            if figs:
                blocks += [("pagebreak",)] + figs
            blocks += self.si_calc_tables(title)    # Tabellen Rechnung gegen Messung (IR, TD-DFT)
        if "methods" in parts:
            mb = self.si_methods_blocks()
            if mb:
                blocks += [("gap",)] + mb
        if "xray" in parts:
            self.si_step(T("tab_xray"))
            blocks += FLOW.tag(self.si_part("xray", self.si_xray_part, []), "xray")
        if "dft" in parts and self.project_dir and self.dft_has_data():
            self.si_step(T("tab_dft"))
            db = self.si_part("dft", lambda: self.dft_tab.docx_blocks(PRJ.work_dir(self.project_dir, "si")), [])
            if "dft" in skip_figs:                     # Chip „DFT“ unter „Abbildungen“ ab: auch Orbital-/NBO-Bilder weg
                db = self.drop_captioned_images(db)
            db = EXPORTTAB.si_keep(self, "dft", db)    # abgewählte Karten (Orbitale, Bericht): ihre Bilder weg
            if any(b[0] != "columns" for b in db):      # nur NICS/ACID: deren Abbildungen stehen bei den Abbildungen
                blocks += [("gap",), ("columns", 2)] + FLOW.tag(db, "dft")
        return blocks, missing

    @staticmethod
    def drop_captioned_images(blocks):
        """Abbildungen mit Unterschrift aus DFT-Blöcken nehmen (NBO, Resonanzstrukturen: „figcap“; Orbitale: „text“
        direkt nach dem Bild). Das Bild der Geometrie (danach „fields“) und alle Tabellen bleiben."""
        out, skip = [], False
        for k, b in enumerate(blocks):
            if skip:
                skip = False
                continue
            nxt = blocks[k + 1][0] if k + 1 < len(blocks) else None
            if b[0] == "image" and nxt in ("figcap", "text"):
                skip = True
                continue
            out.append(b)
        return out

    def skip_eps_error(self):
        """Gespeicherte ε-Messdatei nicht lesbar: Abbildung, UV-Vis-Zeile und Methodentext fehlen – in der Meldung nennen."""
        if self._eps_error:
            self.skip_part(self._eps_error[1], self._eps_error[0], "UV-Vis")

    def si_xray_part(self):
        xt = self.xray_tab
        es = [e for e in xt.entries() if xt.structure(e) is not None]
        return self.si_xray_blocks(es) if es else []

    def si_methods_items(self):
        """Methodentexte der Tabs, die fitten -> [(Kapitel der Gesamt-SI, Titel, Text mit Größen-Markierung `x`, nur
        für methods_html)] (Text leer ohne Fit)."""
        self.collect_globals()
        items = [("uvvis", "UV-Vis absorption spectroscopy",          # Word: ohne Bandenliste (steht in Zeile/Bild)
                  self.eps_methods_text(with_results=False, marked=True) if self.groups else "")]
        try:                                                          # nur freigegebene eigene Spektren
            items.insert(0, ("nmr", "NMR spectroscopy", self.nmr_tab.methods_text(marked=True)))
        except Exception as ex:
            self.skip_part(ex, part="NMR spectroscopy")
        for key, title, t in (("irms", "Raman spectroscopy", self.irms_tab), ("hplc", "Chromatography and thermal analysis", self.hplc_tab), ("uvvis", "UV-Vis kinetics", self.uvkin_tab),
                              ("uvvis", "Calculated absorption spectra", self.ov_tab), ("uvvis", "Time-resolved fluorescence", self.fl_tab), ("cv", "Cyclic voltammetry", self.cv_tab),
                              ("sec", "UV-Vis spectroelectrochemistry", self.sec_tab),
                              ("hcell", "H-cell charge–discharge cycling", self.hcell_tab),
                              ("epr", "EPR spectroscopy", self.epr_tab)):
            try:
                drawn = t.figure_spec() is not None                    # Ergebnisse/Fits aktuell
                # Lebensdauer auch ohne Spektren; EPR-Rechnung ohne Messung: gleiche Bedingung wie ihre Abbildungen
                calc = t is self.epr_tab and bool(t.calc_pages.figures())
                txt = t.methods_text(marked=True) if drawn or calc or t in (self.fl_tab, self.hcell_tab, self.hplc_tab, self.irms_tab) else ""   # Word: Größen kursiv
            except Exception as ex:
                self.skip_part(ex, part=title)
                txt = ""
            items.append((key, t.methods_title() if hasattr(t, "methods_title") else title, txt))
        return items

    @staticmethod
    def _methods_paras(title, txt):
        paras = []
        for p in (p.strip() for p in (txt or "").split("\n\n")):
            if p and paras and len(p) < 320 and not p.endswith(":"):       # Ergebniszeile: gehört zum Absatz davor
                paras[-1] += " " + p
            elif p:
                paras.append(p)
        return FLOW.tag([("char", (f"<b>{title}.</b> " if k == 0 else "") + SI.methods_html(p)) for k, p in enumerate(paras)],
                        role="methods")

    def si_methods_blocks(self):
        """Abschnitt „Data processing and fitting“: dieselben Methodentexte wie „SI-Text kopieren“ (nur benutzte
        Schritte, aktuelle Parameter, dann Ergebnisse) für alle Tabs, die fitten; je Technik ein Absatz mit fettem
        Titel. Leer, wenn nirgends gefittet wurde. In der Datei steht jeder am Anfang seines Kapitels (`flow.chapter`)."""
        blocks = []
        for key, title, txt in self.si_methods_items():
            blocks += FLOW.tag(self._methods_paras(title, txt), part="+" + key)
        return [("heading", "Data processing and fitting")] + blocks if blocks else []

    def si_compound_parts(self, sections, methods=True):
        """Gesamt-SI (elucida/si/publication_si.py): Blöcke der geöffneten Verbindung je Kapitel. Abbildungen ohne
        Seitenaufteilung (macht die Gesamt-SI), Aufbau-Texte stehen dort in „Materials and Methods“."""
        comp = self.compound or {}
        title = self.syn_tab.st.get("name") or comp.get("name") or Path(self.project_dir or ".").name
        out_dir = PRJ.work_dir(self.project_dir, "si")
        parts = {}
        self.skip_eps_error()
        off = self.si_figs_off()                          # Auswahl der Verbindung gilt auch hier (Entscheidungen 67, 182)
        names = EXPORTTAB.off_names(self)                 # nur Karten mit Daten nennen
        if names:
            self.__dict__.setdefault("_pub_si_off", []).append((comp.get("name") or Path(self.project_dir).name, names))

        def figs(tabs):
            res = []
            for t in tabs:
                if self.tab_key_of(t) in off:
                    continue
                try:
                    res += EXPORTTAB.si_keep(self, self.tab_key_of(t), t.si_figure(out_dir, title))
                except Exception as ex:
                    self.skip_part(ex, part=T(self._tab_spec(self.tab_key_of(t))[3]))
            return res
        if "char" in sections:
            char = self.si_part("syn", lambda: self.si_char_blocks(comp, title)[0], [("synthesis", title)])
            if char != [("synthesis", title)]:           # ohne Vorschrift und Daten keine leere „Synthesis of X“
                parts["char"] = char
        if "nmr" in sections and self.nmr_tab.has_si():
            parts["nmr"] = self.si_part("nmr", lambda: self.nmr_tab.docx_blocks(out_dir, cmp=False))
            cb = self.si_part("nmr", lambda: self.nmr_tab.cmp_blocks(out_dir))     # Vergleiche: eigenes Unterkapitel
            if cb:
                parts["nmr_cmp"] = [(self.nmr_tab.cmp_heading(), cb)]
            parts["nmr_cmp"] = (parts.get("nmr_cmp") or []) + [(h, b) for _k, h, b in self.si_part("nmr", lambda: self.nmr_tab.calc.si_parts(out_dir), [])]
        if "irms" in sections:
            parts["irms"] = figs([self.irms_tab, self.hrms_tab])
        if "hplc" in sections:
            parts["hplc"] = figs([self.hplc_tab])
        if "uvvis" in sections:
            parts["uvvis"] = (EXPORTTAB.si_keep(self, "eps", self.si_part("eps", lambda: self.si_eps_figures(out_dir, title)))
                              if "eps" not in off else []) + \
                figs([self.ov_tab, self.uvkin_tab, self.fl_tab])
        for key, tab in (("epr", self.epr_tab), ("cv", self.cv_tab), ("sec", self.sec_tab), ("hcell", self.hcell_tab)):
            if key in sections:
                parts[key] = figs([tab])
        if methods:
            for key, mtitle, txt in self.si_methods_items():
                if key in sections and txt:
                    parts["methods_" + key] = (parts.get("methods_" + key) or []) + \
                        self._methods_paras(f"{mtitle} ({title})", txt)   # UV-Vis: ε und Kinetik
        if "xray" in sections:
            self.si_part("xray", lambda: self._xray_parts(parts))
        dt = self.dft_tab
        if "dft" in sections and self.dft_has_data():
            parts["dft"] = self.si_part("dft", lambda: dt.docx_blocks(out_dir))
            if "dft" in off:                              # alle DFT-Karten abgewählt: Bilder mit Unterschrift weg (B3)
                parts["dft"] = self.drop_captioned_images(parts["dft"])
            parts["dft"] = EXPORTTAB.si_keep(self, "dft", parts["dft"])
        if "dft" in sections:                   # IR- und TD-DFT-Tabellen im Kapitel Rechnungen
            parts["calc_tables"] = self.si_calc_tables(title)
        if "dft" in sections and self.dft_has_data() and "dft" not in off:
            parts["dft_figs"] = EXPORTTAB.si_keep(self, "dft", self.si_part(            # Energieprofil, IRC, NICS (F4)
                "dft", lambda: dt.pages.si_figures(out_dir, title)))
        try:                                    # Tab „Weitere“: ins gewählte Kapitel oder eigenes Kapitel am Ende
            for key, bl in (self.other_tab.chapter_blocks(out_dir, title) if "other" not in off else []):
                key, bl = "dft_figs" if key == "dft" else key, EXPORTTAB.si_keep(self, "other", bl)
                if not bl:
                    continue
                if key.startswith("new:") or key in sections or (key == "dft_figs" and "dft" in sections):
                    parts[key] = (parts.get(key) or []) + bl
                else:                                   # Kapitel nicht gewählt: nie still weglassen (K41)
                    self.skip_part(T("si_doc_chapter_off", chapter=SIDOC.D.chapter_title("dft" if key == "dft_figs" else key)),
                                   part=SIDOC.D.plain(bl[-1][1]).rstrip(".") or T("tab_other"), who=title)
        except Exception as ex:
            self.skip_part(ex, part=T("tab_other"))
        return title, parts

    def _xray_parts(self, parts):
        """Gesamt-SI: Abbildungen/Parameter der Strukturen und die Kristalldaten (gemeinsame Tabellen) in `parts`."""
        xt = self.xray_tab
        es = [e for e in xt.entries() if xt.structure(e) is not None]
        if es:
            blocks = self.si_xray_blocks(es)
            k = next((i for i, b in enumerate(blocks) if b[0] == "tabcap" and b[1].startswith("Crystal data")), None)
            parts["xray"] = blocks[:k] if k is not None else blocks       # Kristalldaten: gemeinsame Tabellen
            h_, r_ = xt.crystal_table()
            parts["crystal"] = (h_, [[c_.replace(", ", "\n") if row_[0] == "Index ranges" else c_ for c_ in row_]
                                     for row_ in r_])

    def si_calc_tables(self, title):
        """Tabellen Rechnung gegen Messung für die SI (1.2.0): zugeordnete IR-Banden, TD-DFT-Anregungen (je mit Haken
        „In die SI“ im Tab); nur gebaute Zustände mit Daten, Fehler über `si_part` gemeldet."""
        out = []
        for st, key in ((self.irms_state, "irms"), (self.ov_state, "overlay")):
            if not (st.get("irc_file") or st.get("entries")):
                continue
            got = self.si_part(key, lambda key=key: getattr(self, self._tab_spec(key)[0]).si_table_blocks(title))
            if got:
                self.__dict__.setdefault("_si_tables", []).append((key, T("ir_calc_page" if key == "irms" else "tddft_tab_page")))
            out += FLOW.tag(got, key, topic=FLOW.SPECTRA)
        if self.ov_state.get("nto", {}).get("items") and self.project_dir:
            got = self.si_part("overlay", lambda: self.ov_tab.nto.si_blocks(   # NTO-Bilder (Paket B 1.2.0, „In die SI“)
                PRJ.work_dir(self.project_dir, "si"), title))
            if got:
                self.__dict__.setdefault("_si_tables", []).append(("overlay", T("nto_page")))
            out += FLOW.tag(got, "overlay", topic=FLOW.SPECTRA)
        return out

    def figure_tabs(self):
        """Tabs mit Abbildung in der Reihenfolge der SI (Charakterisierung, dann Spektroskopie, Elektrochemie)."""
        return [self.irms_tab, self.hrms_tab, self.hplc_tab, self.ov_tab, self.uvkin_tab, self.fl_tab, self.cv_tab, self.sec_tab, self.hcell_tab,
                self.epr_tab, self.other_tab]

    def si_nmr_blocks(self):
        """NMR-Teil der SI, Abbildungen in voller Größe (`flow.layout` setzt sie auf Seiten)."""
        with SI.unpaged():
            return self.nmr_tab.docx_blocks(PRJ.work_dir(self.project_dir, "si"))

    def si_figure_blocks(self, out_dir, name, skip=()):
        """Abbildungen aller Tabs mit Daten (ε je Serie, IR, HR-MS, Overlay, Fluoreszenz, CV, SEC, EPR) in voller Größe,
        jede mit „Figure Sn: …“; Seiten und Größen macht `flow.layout`."""
        figs, eps_done = [], False
        eps = lambda: EXPORTTAB.si_keep(self, "eps", self.si_part(                                              # noqa: E731
            "eps", lambda: FLOW.tag(self.si_eps_figures(out_dir, name), "eps"))) if "eps" not in skip else []
        for t in self.figure_tabs():                      # Reihenfolge der Tabs (Entscheidung 99): IR + EA, HRMS vor ε
            if self.tab_key_of(t) not in ("irms", "hrms", "hplc") and not eps_done:
                self.si_step(T("tab_eps"))
                figs, eps_done = figs + eps(), True
            if self.tab_key_of(t) in skip:
                continue
            self.si_step(T(self._tab_spec(self.tab_key_of(t))[3]))
            try:
                fb = EXPORTTAB.si_keep(self, self.tab_key_of(t), t.si_figure(out_dir, name))   # Auswahl je Karte
                if fb and t.si_setup_text():                 # Aufbau-Absatz der Methode (lokal hinterlegt)
                    fb = [("char", SI.chem_html(t.si_setup_text()))] + fb
                figs += FLOW.tag(fb, self.tab_key_of(t))
            except Exception as ex:
                self.skip_part(ex, part=T(self._tab_spec(self.tab_key_of(t))[3]))
        if not eps_done:
            figs += eps()
        if "dft" not in skip and self.dft_has_data():         # Energieprofil, IRC, Orbitalübersicht, NICS, ACID (NBO/Orbitale: si_blocks)
            self.si_step(T("tab_dft"))
            figs += FLOW.tag(EXPORTTAB.si_keep(self, "dft", self.si_part("dft", lambda: self.dft_tab.pages.si_figures(out_dir, name))), "dft")
        return figs

    def si_eps_figures(self, out_dir, name):
        """ε-Abbildung je Serie wie beim Export (Größe aus dem Tab) + Unterschrift."""
        if not self.groups:
            return []
        self.collect_globals()
        out = []
        for g in self.groups:
            cfg = self.eps_styled(self.make_cfg(g), g)
            core.setup_fonts(plt, cfg)
            cfg2, spectra, results = core.prepare_series(cfg, self.groups[g], g)
            fig = MplFigure(figsize=cfg2["figsize_in"], dpi=PREVIEW_DPI)
            FigureCanvasAgg(fig)
            F = self.eps_figure(cfg2, spectra, results, g, fig)
            sfx = f"_{core.safe_name(g)}" if len(self.groups) > 1 else ""
            img = TABS.si_image(F, Path(out_dir) / f"{core.safe_name(name)}_epsilon{sfx}.svg")
            solv = (self.series.get(g) or {}).get("solvent", "").strip()
            cap = self.eps_caption(g, cfg2["path_length_cm"], name)
            if not solv:
                self.log_signal.emit(T("si_uv_no_solvent", g=g))
            out += [img, ("figcap", cap)]
        return out

    def si_char_parts(self, comp):
        """Zeilen des Charakterisierungsabsatzes in SI-Reihenfolge -> ([(Art, Klartext, HTML)], fehlende Teile).
        Art: mp, nmr_<Kern>, ir, hrms, uvvis, ea."""
        parts, missing = [], []
        if comp.get("oil"):                                # Öl: Schmelzpunkt unter Raumtemperatur
            parts.append(("mp", "m.p. <25 °C", "<b>m.p.</b> &lt;25 °C"))
        elif comp.get("mp"):
            mp = SI.mp_text(comp["mp"])                    # nur Zahl/Bereich: „°C“ ergänzen
            parts.append(("mp", "m.p. " + mp, "<b>m.p.</b> " + html.escape(mp)))   # wie in der SI: „m.p.“ fett
        else:
            missing.append("m.p.")
        nmr = self.nmr_tab.nmr_lines_by_nucleus()        # wie in der SI: m.p.; ¹H NMR …; ¹³C NMR …; IR …
        if not nmr:
            missing.append(T("si_nmr_open") if self.nmr_tab.spectra() else "NMR")
        parts += [("nmr_" + nuc, *line) for nuc, line in nmr]
        ir_ms_ea = self.irms_tab.si_parts() + self.hrms_tab.si_parts()
        kinds = [p_[0].split(" ")[0] for p_ in ir_ms_ea]
        uv = self.uvvis_si_parts()
        for key, lab in (("IR", "IR"), ("HR-MS", "HR-MS")):   # Elementaranalyse immer optional (Nutzerwunsch)
            if not any(k_.startswith(key) for k_ in kinds):
                missing.append(lab)
        if not uv:
            missing.append("UV-Vis")
        parts += [("ir", *p_) for p_ in ir_ms_ea if p_[0].startswith(("IR", "Raman"))] + \
            [("hrms", *p_) for p_ in ir_ms_ea if p_[0].startswith("HR-MS")] + [("uvvis", *p_) for p_ in uv] + \
            [("ea", *p_) for p_ in ir_ms_ea if p_[0].startswith("Elemental")]
        return parts, missing

    def si_char_blocks(self, comp, title):
        """„Synthesis of Name“ + Charakterisierungsabsatz -> (Blöcke, fehlende Teile, Klartext)."""
        parts, missing = self.si_char_parts(comp)
        plain, para = SI.join_lines([(p_, h_) for _, p_, h_ in parts])
        pur_p, pur_h = SI.purity_line(comp.get("purity"), comp.get("purity_other", ""))   # nur, was eingetragen ist
        if pur_p:
            plain, para = (plain + " " + pur_p).strip(), (para + " " + pur_h).strip()
        blocks = [("synthesis", title)]
        if self.syn_tab.has_content() and self.project_dir:      # Überschrift, Schema, Vorschrift aus dem Tab
            blocks = self.syn_tab.si_blocks(PRJ.work_dir(self.project_dir, "si"))
        if para:
            blocks.append(("char", para))
        return blocks, missing, plain

    def si_xray_blocks(self, es):
        """Abbildungen, Unterschriften, ausgewählte Parameter und Kristalldaten aus dem X-Ray-Tab."""
        xt, blocks = self.xray_tab, []
        if es:
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            from matplotlib.figure import Figure as MplFigure
            out_dir = PRJ.work_dir(self.project_dir, "si") if self.project_dir else None
            blocks.append(("gap",))
            for e in es:
                fname = e.get("name") or e["block"]
                if out_dir is not None:                   # Abbildung wie im X-Ray-Tab, 300 dpi
                    fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
                    FigureCanvasAgg(fig)
                    F = xt.build(fig, e, interactive=False)
                    if F is not None:                     # wie in der SI eng um das Molekül beschnitten
                        svg = out_dir / f"{core.safe_name(fname)}_xray.svg"
                        blocks.append(("image",) + XRAY.save_tight(F, svg))
                blocks.append(("figcap", xt.caption(e)[1]))
                p_tabs = xt.param_tables(e)
                for t_title, t_name, t_head, t_rows in p_tabs:
                    blocks += [("tabcap", t_title, t_name),
                               ("params", t_head, t_rows) + (({"fit": True},) if xt.calc_on(e) else ())]
                    if any("^{a}" in c_ for r_ in t_rows for c_ in r_):
                        blocks.append(("note", "^{a} " + XRAY.CALC_NOTE))
                    blocks.append(("gap",))
                if p_tabs and xt.sym_note(e):              # Symmetriecodes nur in den Parametertabellen (Regel)
                    blocks[-1:-1] = [("note", xt.sym_note(e))]
                if p_tabs:                                 # Rechnung: Geometrie, Methode, RMSD (einmal, nach der letzten)
                    blocks[-1:-1] = [("note", n_) for n_ in xt.calc_notes(e)]
                try:                                      # Packungsbild (Haken „In die SI“ der Karte Packung)
                    blocks += xt.pack_si_blocks(e, out_dir)
                except Exception:
                    self.log_signal.emit(traceback.format_exc())
                try:                                      # Pulverdiffraktogramm (Haken „In die SI“ der Karte PXRD-Abbildung)
                    blocks += xt.pxrd_si_blocks(e, out_dir)
                except Exception:
                    self.log_signal.emit(traceback.format_exc())
                try:                                      # HOMA je Ring (Haken „In die SI“ der Karte HOMA)
                    blocks += xt.homa.si_blocks(e, fname)
                except Exception:
                    self.log_signal.emit(traceback.format_exc())
            h_, r_ = xt.crystal_table()
            r_ = [[c_.replace(", ", "\n") if row_[0] == "Index ranges" else c_ for c_ in row_] for row_ in r_]
            names = [e.get("name") or e["block"] for e in es]
            blocks += [("tabcap", "Crystal data and structure refinement for", ", ".join(names)), ("crystal", h_, r_)]
        return blocks

    def fill_table(self, results, cfg):
        sym = "ε [M⁻¹ cm⁻¹]" if core.conc_factor(cfg) else "a [L g⁻¹ cm⁻¹]"
        self.table.blockSignals(True)
        self.table.setHorizontalHeaderLabels(["", T("col_n"), sym, T("col_intercept") + " [cm⁻¹]",   # A/d: cm⁻¹
                                              T("col_r2"), T("col_cut"), T("col_warn"), T("col_lam")])
        self.table.setRowCount(len(results))
        self._row_keys = []
        sym_ = "ε" if core.conc_factor(cfg) else "a"         # Kacheln neben den Reitern und Rechenweg
        fits_ = [r for r in results if r["fit"]][:2]
        self.kpi_box.show_items(
            [(core.fmt_lam(r["lam"]) + " nm", f"{sym_} = " + " ± ".join(x for x in core.fmt_ve(
                r["eps"], r["eps_err"], max_decimals=core.eps_max_decimals(cfg)) if x)) for r in fits_])
        self.chain_row.set_items([(T("chain_baseline"), self.cmb_bl.currentData() != "off"), (T("chain_bands"), True),
                                  ("A/d = " + sym_ + "·c + b", True), (T("chain_ci"), True)])
        for i, r in enumerate(results):
            ft = r["fit"]
            lam = core.fmt_lam(r["lam"]) + (" (sh)" if r.get("shoulder") else "")
            cut = r.get("cutoff", cfg["max_abs_fit"])
            if ft:
                v, e = core.fmt_ve(r["eps"], r["eps_err"], max_decimals=core.eps_max_decimals(cfg))
                b, be = core.fmt_ve(ft["intercept"], ft["se_intercept"])
                cells = [lam, str(ft["n"]), f"{v} ± {e}" if e else v,
                         f"{b} ± {be}" if be else b, core.r2_text(ft['r2']), f"{cut:g}", "; ".join(r["warnings"])]
            else:
                cells = [lam, str(len(r["used"])), "–", "–", "–", f"{cut:g}",
                         r.get("no_fit") or T("no_fit", n=len(r["used"]), cut=cut, min=cfg["min_fit_points"])]
            it = QTableWidgetItem()                          # Häkchen = im Bild anzeigen
            it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsSelectable)
            it.setCheckState(Qt.Unchecked if int(round(r["lam_requested"])) in set(cfg.get("band_hidden") or [])
                             else Qt.Checked)
            self.table.setItem(i, 0, it)
            for j, c in enumerate(cells):
                it = QTableWidgetItem(c)
                if j < 6:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if j != 5:
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    if j == 4 and ft and ft["r2"] < cfg["min_r2"]:   # unter R²-Schwelle -> nicht im Bild
                        it.setBackground(QColor("#f4cccc"))
                        it.setForeground(QColor("#000000"))
                        it.setToolTip(T("r2_below", min=cfg["min_r2"]))
                elif abs(cut - cfg["max_abs_fit"]) > 1e-9:
                    it.setBackground(QColor("#fff2cc"))
                    it.setForeground(QColor("#000000"))
                self.table.setItem(i, j or 7, it)            # λ (j = 0) steht in Spalte 7
            self._row_keys.append(int(round(r["lam_requested"])))
        self.table.blockSignals(False)
        self.table.fit()

    def cutoff_edited(self, item):
        """Cutoff pro Bande aus der Ergebnistabelle (leer = globaler Cutoff); Häkchen in Spalte 0
        = Bande im Bild anzeigen."""
        if not self.current or item.row() >= len(self._row_keys):
            return
        if item.column() == 0:
            st = self.series[self.current]
            hid = set(st.get("band_hidden") or [])
            k = self._row_keys[item.row()]
            hid.discard(k) if item.checkState() == Qt.Checked else hid.add(k)
            st["band_hidden"] = sorted(hid)
            QTimer.singleShot(0, self.render)
            return
        if item.column() != 5:
            return
        key = str(self._row_keys[item.row()])
        st = self.series[self.current]
        bc = st.setdefault("band_cutoff", {})
        try:
            v = parse_float(item.text())
        except ValueError:
            v = None
        if v is None or abs(v - self.glob["cutoff"]) < 1e-9:
            bc.pop(key, None)
        else:
            bc[key] = v
        QTimer.singleShot(0, self.render)

    # ------------------------------------------------------------ Export
    def export_dialog(self):
        if not self.csv_path:
            return self.error(str(self._eps_error[1]) if self._eps_error else T("load_first"))
        if not self.ensure_project():
            return
        self._eps_partial = False
        try:
            out = self.export_all()
        except PermissionError as e:
            return self.error(T("report_locked", p=getattr(e, "filename", "") or ""))
        used = [T("export_eps_series", n=len(self.groups))] if len(self.groups) > 1 else []
        if not self._eps_partial:                      # Report gesperrt: unvollständig, nichts als veraltet ansehen
            used += self.retire_exports("eps", out)
        self.exported((p.parent for p in out), out, used, [(T("export_change_formats"), self.show_eps_formats)])

    def show_export_card(self, key, label=None):
        """Link „In die SI“ in einem Tab: Karte im Tab „Export“ zeigen (dort ist die Pille „SI“ der eine Ort)."""
        self.show_tab("export")
        QTimer.singleShot(0, self, lambda: self.export_tab.show_card(key, label))   # nach dem Auffüllen beim Zeigen

    def show_eps_formats(self):
        """Klick aus der Exportmeldung: Formate zeigen (gelten seit dem Tab „Export“ für alle Abbildungen)."""
        self.show_tab("export")

    # ------------------------------------------------------------ Tab „Export“ (Entscheidung 64–66)
    def export_fmt(self):
        """Formate aller Abbildungen der Verbindung {pdf, svg, png, pptx}. Ohne eigene Wahl (Verbindungen vor dem Tab
        „Export“): die gespeicherten Formate des ersten Tabs mit Daten als Vorgabe; baut keine Tabs."""
        if self.__dict__.get("_fmt_override"):              # Vorschaubilder der Teile: nur PNG
            return dict(self._fmt_override)
        f = self.export_state.get("fmt")
        if f:                                           # PPTX je Bild entfällt (v3: „Folien aus Auswahl“)
            return dict(f, pptx=False)
        for k in self.export_keys():
            if k == "eps":
                g = self.glob
                return {"pdf": bool(g.get("fmt_pdf", True)), "svg": bool(g.get("fmt_svg", True)),
                        "png": bool(g.get("fmt_png", True)), "pptx": False}
            st = getattr(self, self._tab_spec(k)[2])
            if isinstance(st, dict) and st.get("fmt"):
                return dict(st["fmt"], pptx=False)
        return {"pdf": True, "svg": True, "png": True, "pptx": False}

    def set_export_fmt(self, fmt):
        self.export_state["fmt"] = {e: bool(fmt.get(e)) for e in ("pdf", "svg", "png")}
        self.push_undo()

    def _export_thumb(self, only=None):
        """Vorschaubilder der Karten im Tab „Export“ (.elucida/thumbs/<Tab>.png) beim Speichern: für jeden gebauten Tab (only: nur
        diesen; -> True, wenn neu gezeichnet)
        mit Abbildung, dessen Zustand sich seit dem letzten Bild geändert hat oder dessen Bild fehlt (frische Verbindung:
        keine Platzhalter). Verborgene Tabs zeichnen dafür einmal (`ensure_rendered`); ungebaute Tabs bleiben ungebaut.
        Ein Fehler stört das Speichern nie."""
        fps = self.__dict__.setdefault("_thumb_fp", {})
        out = PRJ.work_dir(self.project_dir, "thumbs")
        fmt = json.dumps([self.text_fmt, self.tab_fmt], sort_keys=True, default=str)
        tabs = [("eps", self if self.groups else None)] + \
            [(k, self.__dict__.get(self._tab_spec(k)[0])) for k in self._TAB_BUILD_ORDER if k != "export"]
        new = False
        for key, tab in tabs:
            try:
                if only not in (None, key):
                    continue
                if tab is None or (tab is not self and not isinstance(tab, TABS.FigureTab)):
                    continue
                st = self.get_state()["eps"] if tab is self else getattr(self, self._tab_spec(key)[2])
                fp = (str(self.project_dir), json.dumps(st, sort_keys=True, default=str) + fmt)
                path = out / f"{key}.png"
                if fps.get(key) == fp and path.exists():
                    continue
                if tab is not self and tab.F is None and hasattr(tab, "ensure_rendered"):
                    keep_r, self._restoring = self._restoring, True     # Zeichnen fürs Bild: kein Rückgängig-Schritt
                    try:
                        tab.ensure_rendered()
                    finally:
                        self._restoring = keep_r
                if tab.F is None:
                    continue
                hide = tab.preview_only() if hasattr(tab, "preview_only") else []    # nur Vorschau (HRMS-Marker)
                for a in hide:
                    a.set_visible(False)
                try:
                    tab.fig.savefig(path, dpi=36, facecolor="white")
                finally:
                    for a in hide:
                        a.set_visible(True)
                fps[key] = fp
                new = True
            except Exception:
                pass
        return new

    def render_part_thumbs(self, key):
        """Vorschaubilder der Teile eines GEBAUTEN Tabs (Hyperfein, Packung, Orbitale …) für den Tab „Export“: einmal
        der Export des Tabs als PNG in einen Zwischenordner, je Teil das passende Bild verkleinert nach
        .elucida/thumbs/<Tab>_<Teil>.png; nur wenn eines fehlt oder sich der Tab geändert hat. Baut keinen Tab, schreibt
        nichts in die Ordner der Verbindung; ein Fehler stört nichts (-> False). -> True, wenn Bilder neu sind."""
        import shutil
        from PySide6.QtGui import QImage
        tab = self.__dict__.get(self._tab_spec(key)[0]) if key in self._TAB_BUILD_ORDER else None
        if not isinstance(tab, TABS.FigureTab) or not self.project_dir:
            return False
        if self.__dict__.get("_part_cost", {}).get(key, EXPORTTAB.PART_COST_MAX) >= EXPORTTAB.PART_COST_MAX:
            return self.render_quick_parts(key, tab)     # Export teuer oder unbekannt: nur billige Teile direkt (132)
        ps = [(i, pred) for i, (_, pred, _pid) in enumerate(EXPORTTAB.parts(self, key)) if pred is not None]
        out = PRJ.work_dir(self.project_dir, "thumbs")
        fp = json.dumps(getattr(self, self._tab_spec(key)[2]), sort_keys=True, default=str)
        fps = self.__dict__.setdefault("_thumb_fp_parts", {})
        old_fp, made = fps.get(key, (None, ()))          # Teile ohne PNG (Tabellen) zählen nicht als fehlend
        if not ps or (old_fp == fp and all((out / f"{key}_{i}.png").exists() for i in made)):
            return False
        tmp = Path(tempfile.mkdtemp(dir=PRJ.work_dir(self.project_dir)))
        self._fmt_override, keep_r, self._restoring = {"png": True}, self._restoring, True
        st = getattr(self, self._tab_spec(key)[2])
        keep_st = copy.deepcopy(st)                       # Export legt z. B. Platzierungen ab: Vorschau ändert nichts
        sb = self.statusBar()
        keep_msg, blocked = sb.currentMessage(), self.blockSignals(True)   # keine Zeilen „gespeichert“ im Protokoll
        try:
            t0 = time.perf_counter()
            with self.collecting_skips():
                files = tab.export_to(tmp / PRJ.export_stem(self.export_name(), tab.STATE_KEY))
            self.__dict__.setdefault("_part_cost", {})[key] = time.perf_counter() - t0   # teuer -> künftig nicht mehr
            made = []
            for i, pred in ps:
                hits = sorted((Path(f) for f in files if Path(f).suffix.lower() == ".png" and pred(Path(f).name)),
                              key=lambda p: len(p.name))
                if hits:
                    img = QImage(str(hits[0]))
                    if not img.isNull():
                        img.scaledToWidth(min(img.width(), 4 * STYLE.TILE_W), Qt.SmoothTransformation).save(
                            str(out / f"{key}_{i}.png"))
                        made.append(i)
            fps[key] = (fp, made)
            return bool(made)
        except Exception:
            return False
        finally:
            self.__dict__.pop("_fmt_override", None)
            self._restoring = keep_r
            self.blockSignals(blocked)
            if isinstance(st, dict) and st != keep_st:
                _restore_in_place(st, keep_st)
            if sb.currentMessage() != keep_msg:
                sb.clearMessage()
            shutil.rmtree(tmp, ignore_errors=True)

    def quick_parts(self, key, tab=None):
        """Teilbilder, die ohne Export billig direkt zu zeichnen sind (~0,1 s, Entscheidung 132): {Index der Kachel:
        zeichnen(fig)}. Abklingkurve (Fluoreszenz), PXRD (X-Ray), NICS (DFT); Packung, Orbitale, Spindichte, NTO sind teuer
        (0,3–14 s) und kommen erst aus einem Export. Baut keinen Tab."""
        tab = tab or (self.__dict__.get(self._tab_spec(key)[0]) if key in ("fluo", "hcell", "hplc", "xray", "dft") else None)
        if tab is None:
            return {}
        labs = [lab for lab, *_ in EXPORTTAB.parts(self, key)]
        if key == "fluo" and T("export_part_decay") in labs:
            return {labs.index(T("export_part_decay")): tab.tau.draw}
        if key == "hcell" and T("el_page") in labs and tab.el.results:
            return {labs.index(T("el_page")): tab.el.draw}
        if key == "hplc" and len(labs) > 1:
            return {i: lambda fig, e=e: tab.draw_entry(fig, e) for i, (e, _s) in enumerate(tab.figure_items())}
        if key == "xray" and "PXRD" in labs:
            es = [e for e in tab.entries() if (e.get("pxrd") or {}).get("file") and tab.structure(e) is not None]
            return {labs.index("PXRD"): lambda fig, e=es[0]: tab.build_pxrd(fig, e)} if es else {}
        if key == "dft" and "NICS" in labs:
            return {labs.index("NICS"): tab.pages.build_nics}
        return {}

    def render_quick_parts(self, key, tab):
        """Billige Teilbilder (quick_parts) direkt in eine eigene Abbildung zeichnen und klein nach thumbs/ legen; wie
        render_part_thumbs ohne Nebenwirkung (Zustand, Protokoll, Rückgängig) und nur bei Änderung. -> True, wenn neu."""
        quick = self.quick_parts(key, tab)
        out = PRJ.work_dir(self.project_dir, "thumbs")
        fp = json.dumps(getattr(self, self._tab_spec(key)[2]), sort_keys=True, default=str)
        fps = self.__dict__.setdefault("_thumb_fp_parts", {})
        if not quick or (fps.get(key + "#quick") == fp and all((out / f"{key}_{i}.png").exists() for i in quick)):
            return False
        keep_r, self._restoring = self._restoring, True
        st = getattr(self, self._tab_spec(key)[2])
        keep_st = copy.deepcopy(st)
        blocked = self.blockSignals(True)
        made = False
        try:
            for i, draw in quick.items():
                fig = MplFigure(figsize=(8, 6), dpi=PREVIEW_DPI)
                FigureCanvasAgg(fig)
                try:
                    res = draw(fig)
                    if not fig.axes or (isinstance(res, tuple) and res[0] is None):   # nichts gezeichnet: Symbol bleibt
                        (out / f"{key}_{i}.png").unlink(missing_ok=True)   # nur eigener Vorschau-Cache, kein altes Bild
                        continue
                    fig.savefig(str(out / f"{key}_{i}.png"), dpi=40, facecolor="white")   # Kachelgröße, nicht Export
                    made = True
                except Exception:                         # Vorschau ist nur Anzeige
                    pass
            fps[key + "#quick"] = fp
            return made
        finally:
            self._restoring = keep_r
            self.blockSignals(blocked)
            if isinstance(st, dict) and st != keep_st:
                _restore_in_place(st, keep_st)

    def export_keys(self):
        """Tabs mit Daten in der Reihenfolge der Leiste (Punkte der gespeicherten Datei, ε aus den Serien); baut nichts."""
        nav = getattr(self, "nav_buttons", {})
        have = {self._tab_keys[i] for i, b in nav.items() if getattr(b, "has_data", False)}
        if self.groups:
            have.add("eps")
        return [k for k in self._TAB_ORDER if k in have and k not in ("compound", "export")]

    def export_key(self, key, only=None):
        """Export eines Tabs wie Strg+E dort (Tab wird dafür gebaut); „export“ = alles. only(Dateiname) -> bool: nur
        diese Dateien ablegen (Zeile je Abbildung/Bericht im Tab „Export“, `place_exports`)."""
        if key == "export":                              # Strg+E im Tab „Export“ = sein Hauptknopf (Auswahl, sonst alles)
            return self.export_tab.run() if self._built("export") else self.export_all_tabs()
        self._export_only = only
        t0 = time.perf_counter()
        try:
            # Synthese und NMR schreiben gleich an ihren Platz: dort kein „Abbrechen“ mitten in den Dateien
            with SIDOC.styled(self), EXPRUN.running(self, T("export_running"), 1, cancel=key not in ("syn", "nmr")):     # gewählter Bildstil der SI
                if key == "eps":
                    return self.export_dialog()
                tab = getattr(self, self._tab_spec(key)[0])
                if getattr(tab, "_footer_parts", None) is not None:      # Synthese/NMR: Word-Datei mit derselben Meldung
                    return TABS._export_word(tab)
                return tab.export_dialog()
        except EXPRUN.Cancelled:
            if self.__dict__.get("_batch") is not None:
                raise
            return self.notify(T("export_cancelled"), ms=8000)
        finally:
            self._export_only = None
            if key in self._TAB_BUILD_ORDER:             # Dauer des Exports: entscheidet über Teilbilder beim Zeigen
                self.__dict__.setdefault("_part_cost", {})[key] = time.perf_counter() - t0

    def export_all_tabs(self, items=None):
        """„Alles exportieren“: jeder Tab mit Daten wie sein eigener Export, eine Meldung für alle (nicht exportierte
        Tabs werden genannt, ein Fehler hält die übrigen nicht auf). items: [(Tab, Test auf den Dateinamen | None)] =
        nur diese Zeilen (Auswahl im Reiter „Bilder“)."""
        if not self.ensure_project():
            return None
        name = lambda k: T("tab_eps") if k == "eps" else T(self._tab_spec(k)[3])      # noqa: E731
        items = list(items) if items else [(k, None) for k in self.export_keys()]
        keys, done, batch = [k for k, _ in items], [], []
        if not keys or self.__dict__.get("_batch") is not None:
            return self.notify(T("export_all_none")) if not keys else None
        n_undo, tab0 = len(self._undo), self.main_tabs.currentIndex()
        et = self.export_tab if self._built("export") else None
        if et is not None:
            et.btn_all.setEnabled(False)
        stage = None if self.is_quick() else EXPRUN.Placing(self.project_dir)      # abgelegt wird erst, wenn alles fertig ist
        with self.collecting_skips():
            self._batch, self._placing = batch, stage
            groups, lines = {}, []
            try:
                with EXPRUN.running(self, T("export_running"), len(items) + 1) as run:
                    for i, (k, only) in enumerate(items, 1):
                        self.notify(T("export_all_progress", i=i, n=len(keys), tab=name(k)), ms=0, log="")
                        run.step(T("export_all_progress", i=i, n=len(keys), tab=name(k)))
                        n0 = len(batch)
                        try:
                            self.export_key(k, only=only)
                        except Exception as ex:
                            self.log_signal.emit(traceback.format_exc())
                            self.skip_part(ex, part=name(k))
                        if len(batch) > n0:
                            groups.setdefault(k, []).extend(f for b in batch[n0:] for f in b[1])
                            if k not in done:
                                done.append(k)
                    run.step(T("export_placing"))
                if stage is not None:
                    def locked(k, ex):
                        if k in done:
                            done.remove(k)
                        self.skip_part(T("report_locked", p=getattr(ex, "filename", "") or ""), part=name(k) if k else "")
                    lines = stage.commit(groups, locked)
                    gone = {str(f) for k, fs in groups.items() if k not in done for f in fs}
                    batch[:] = [(sorted({str(stage.real(d)) for d in b[0]}), [stage.real(f) for f in b[1]], b[2])
                                for b in batch if not any(str(f) in gone for f in b[1])]
            except EXPRUN.Cancelled:
                self.notify(T("export_cancelled" if stage is not None else "export_cancelled_quick"), ms=8000)
                return []
            finally:
                if stage is not None:
                    stage.drop()
                self._batch = self._placing = None
                self.__dict__.pop("_quick_dir", None)
                if et is not None:
                    et.btn_all.setEnabled(True)
                if self.main_tabs.currentIndex() != tab0:  # Ansicht bleibt (Bauen der Tabs wechselt nichts)
                    self.main_tabs.setCurrentIndex(tab0)
                if len(self._undo) > n_undo > 0:        # Bauen der Tabs ergänzt Vorgaben: kein eigener Schritt
                    self._undo[n_undo - 1] = self._undo[-1]
                    del self._undo[n_undo:]
                    self._update_undo_actions()
            files = [f for b in batch for f in b[1]]
            missing = [name(k) for k in dict.fromkeys(keys) if k not in done]
            used = ([T("export_all_used", tabs=", ".join(name(k) for k in done))] if done else []) + \
                ([T("export_all_missing", tabs=", ".join(missing))] if missing else []) + \
                list(dict.fromkeys([u for b in batch for u in b[2]] + lines))     # je Tab: z. B. Dateien in den Papierkorb
            self.exported([f for b in batch for f in b[0]], files, used,
                          [(T("export_change_formats"), self.show_eps_formats)])
        return files

    def eps_stems(self):
        """{Serie: Dateiname ohne Endung} der ε-Exporte; Serien, deren Namen als Datei gleich wären, mit _2, _3 …"""
        out, used = {}, set()
        for g in self.groups:
            first, k = PRJ.export_stem(g, "eps"), 2
            name = first
            while name.casefold() in used:
                name, k = f"{first}_{k}", k + 1
            used.add(name.casefold())
            out[g] = name
        return out

    def export_all(self, folder: Path = None, place=True, groups=None):
        """Alle Serien exportieren: Abbildungen, Ergebnis-CSV und Excel-Report.
        Ohne Ordnerangabe ins Projekt: <Serie>_UV-Vis.* nach figures/, tables/, SI/ (wird überschrieben). place=False: nur
        in den Zwischenordner (`exporting`); groups: nur diese Serien."""
        self.collect_globals()
        stem = Path(self.csv_path).stem
        written, stems = [], self.eps_stems()
        for n_, g in enumerate(self.groups):
            if groups is not None and g not in groups:
                continue
            if folder is None:
                gdir = PRJ.staging(self.project_dir, f"eps_{n_}")
                name = stems[g]
            else:
                gdir = Path(folder)
                name = f"{stem}_{g}" if len(self.groups) > 1 else stem
            cfg = self.eps_styled(self.make_cfg(g), g)
            core.setup_fonts(plt, cfg)
            cfg2, spectra, results = core.prepare_series(cfg, self.groups[g], g)
            folder_g = gdir
            cfg2["output"] = str(folder_g / f"{name}.{cfg2['_main_fmt']}")
            fig = MplFigure(figsize=cfg2["figsize_in"], dpi=PREVIEW_DPI)
            FigureCanvasAgg(fig)
            F = self.eps_figure(cfg2, spectra, results, g, fig)
            F.export()
            core.write_results(results, folder_g / f"{name}_results.csv", cfg2)
            written += [folder_g / f"{name}.{e}" for e in [cfg2["_main_fmt"]] + cfg2["extra_formats"]]
            written.append(folder_g / f"{name}_results.csv")
            meth = self._eps_methods(cfg2, results, spectra, (self.series.get(g) or {}).get("solvent", ""))
            if meth:
                written.append(folder_g / f"{name}_methods.txt")
                written[-1].write_text(meth + "\n", encoding="utf-8")
            try:
                from elucida.si import excel as REPORT    # openpyxl: 0,5 s, nicht beim Start
                rep = REPORT.write_report(folder_g / f"{name}_report.xlsx", cfg2, self.groups[g], spectra,
                                          results, g, files=self.csv_paths, version=APP_VERSION)
                written.append(Path(rep))
            except PermissionError:
                self._eps_partial = True
                self.error(T("report_locked", p=folder_g / f"{name}_report.xlsx"))
        if folder is None and place and self.export_fmt().get("pptx"):
            written = self._eps_pptx(written)
        if folder is None and place:
            written = self.place_exports(written)
        return written

    def _eps_pptx(self, written):
        """PPTX im Formate-Feld: je Serie eine Folie wie die SI-Abbildung (<Serie>_UV-Vis.pptx); nur PPTX gewählt: die
        Abbildung, die sonst als PDF entstünde, fällt weg (Zwischenordner)."""
        from elucida.si import pptx as PPTX
        name = (self.compound or {}).get("name") or self.export_name()
        figs = PPTX.figures_from_blocks(self.si_eps_figures(PRJ.work_dir(self.project_dir, "pptx"), name))
        only = not any(self.export_fmt().get(k) for k in ("pdf", "svg", "png"))
        for g, fig in zip(self.groups, figs):              # gleiche Reihenfolge wie si_eps_figures
            stem = self.eps_stems()[g]
            pdf = next((f for f in written if Path(f).name == stem + ".pdf"), None)
            folder_g = Path(next(f for f in written if Path(f).name.startswith(stem))).parent
            written.append(PPTX.write_pptx(folder_g / (stem + ".pptx"), [fig]))
            if only and pdf is not None:
                Path(pdf).unlink(missing_ok=True)
                written.remove(pdf)
        return written

    # ------------------------------------------------------------ Schnellauswertung (FB-3)
    def quick_dir(self) -> Path:
        """Internes Projekt für Einzelauswertungen (normales Projekt im Datenordner, erscheint im Startbildschirm)."""
        return IMG.app_data_dir() / PRJ.QUICK_NAME

    def is_quick(self) -> bool:
        try:
            return bool(self.project_dir) and Path(self.project_dir).parent.resolve() == self.quick_dir().resolve()
        except OSError:
            return False

    def quick_evaluation(self):
        """Startbildschirm „Schnellauswertung“: neue Verbindung „Auswertung JJJJ-MM-TT“ im internen Projekt."""
        from elucida.app import publication as PUB
        import datetime as _dt
        q = self.quick_dir()
        if PUB.is_publication(q) is None:
            q.mkdir(parents=True, exist_ok=True)
            PUB.create(q, T("quick_title"))
        name = PUB.unique_dest(q, core.safe_name(T("quick_name", date=_dt.date.today().isoformat()))).name
        if not self.open_publication(q):
            return False
        self.add_recent_publication(q)
        return self.new_compound_in_publication(name)

    def quick_compare(self):
        """Schnellvergleich (1.5.0): Dateien ablegen und sofort vergleichen (elucida/app/quick_compare.py)."""
        from elucida.app import quick_compare as QC
        return QC.new_quick(self)

    def retire_exports(self, key, out, scope=None):
        """Nach einem Export des Tabs `key`: was der vorige Export schrieb und dieser nicht mehr, in den Papierkorb
        (PRJ.retire_stale, Entscheidung 170) – nur nach einem vollständigen Export ins Projekt: nicht bei Auswahl
        einzelner Dateien (Tab „Export“), nicht in der Schnellauswertung, nicht mit ausgelassenen oder zurückgehaltenen
        Teilen. Ein Fehler hier stört den Export nie. -> Zeilen für die Exportmeldung"""
        if (self.__dict__.get("_export_only") is not None or self.is_quick() or not self.project_dir
                or self._skips or self._held):
            return []
        if self.__dict__.get("_placing") is not None:    # „Alles exportieren“: erst, wenn die neuen Dateien liegen
            stage = self._placing
            stage.later(key, lambda: self._retire(key, [stage.real(f) for f in out], scope))
            return []
        return self._retire(key, out, scope)

    def _retire(self, key, out, scope=None):
        try:
            gone, failed = PRJ.retire_stale(self.project_dir, key, out, scope)
        except Exception:                                # Manifest nicht schreibbar: nichts verschieben, nur Protokoll
            self.log_signal.emit(traceback.format_exc())
            return []
        names = lambda ps: ", ".join(sorted(p.name for p in ps))         # noqa: E731
        return (([T("export_retired", f=names(gone))] if gone else [])
                + ([T("export_retired_failed", f=names(failed))] if failed else []))

    def place_exports(self, files):
        """Exporte ablegen: im Projekt nach figures/, tables/, SI/ – in einer Schnellauswertung in einen gewählten
        Ordner (zuletzt gewählter in QSettings „quick_export_dir“); abgebrochen -> wie sonst ins Projekt."""
        only = self.__dict__.get("_export_only")
        if only is not None:                            # Zeile im Tab „Export“: übrige Dateien des Tabs nicht ablegen
            files = [Path(f) for f in files]
            for f in [f for f in files if not only(f.name)]:
                f.unlink(missing_ok=True)               # nur Zwischendateien des Exports (staging)
            files = [f for f in files if only(f.name)]
        if not self.is_quick():
            return PRJ.place_exports(self.project_dir, files)
        d = self.__dict__.get("_quick_dir")              # „Alles exportieren“: einmal je Export fragen (N3)
        if d is None:
            d = QFileDialog.getExistingDirectory(self, T("quick_export"), str(self.settings.value("quick_export_dir", "")
                                                                                or Path.home()))
            if self.__dict__.get("_batch") is not None:
                self._quick_dir = d
        if not d:
            return PRJ.place_exports(self.project_dir, files)
        self.settings.setValue("quick_export_dir", d)
        out = []
        for f in map(Path, files):
            if f.exists():
                dst = Path(d) / f.name
                if f.resolve() == dst.resolve():
                    out.append(dst)
                    continue
                n = 2                                           # fremder Ordner: gleichnamige Datei in den Papierkorb,
                if dst.exists() and (dst.is_dir() or not PRJ.to_trash(dst)):      # geht das nicht: freier Name
                    while dst.exists():
                        dst = Path(d) / f"{f.stem}_{n}{f.suffix}"
                        n += 1
                shutil.move(str(f), str(dst))                   # auch über Laufwerke hinweg
                from elucida.formats.ole import copy_editable_companions
                copy_editable_companions(f, dst)                # erst nach der Word-Datei (gesperrt = keine halbe Ablage)
                out.append(dst)
        return out

    # ------------------------------------------------------------ Drag & Drop
    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        """Ablegen nur annehmen und danach laden: der Explorer wartet auf das Ende dieses Aufrufs („Der Server ist
        ausgelastet“). Dateien aus dem Temp-Ordner sofort: Packprogramme und Outlook löschen sie nach dem Ablegen."""
        files = [u.toLocalFile() for u in ev.mimeData().urls()]
        if self.__dict__.get("_folder_job"):                # Vorschau offen: erst sie abschließen
            return
        if self._drop_preview(files):
            return
        if JOBS.ON and not any(PRJ.is_temporary(p) for p in files):
            QTimer.singleShot(0, self, lambda: self.load_dropped(files))
        else:
            self.load_dropped(files)

    def _drop_preview(self, files):
        """Ordner mit gemischten Dateien oder Dateien für mehrere Tabs: erst die Vorschau (`folder_page.wants_preview`)."""
        from elucida.app import folder_page as FP
        if not FP.wants_preview(self, files):
            return False
        one = len(files) == 1 and Path(files[0]).is_dir()
        QTimer.singleShot(0, self, lambda: FP.open_page(self, *((files[0], None) if one else (None, files))))
        return True

    def folder_import(self, target=None, files=False):
        """Messdaten aus einem Ordner (oder mehrere Dateien): Vorschau, dann Verbindungen anlegen bzw. in die offene laden."""
        from elucida.app import folder_page as FP
        return FP.choose_files(self) if files else FP.choose_folder(self, target)

    def load_dropped(self, files):
        """Dateien/Ordner (abgelegt oder als Startargument) am Inhalt erkennen und laden, eine Meldung für alle."""
        self._drop_targets = []
        try:
            self._drop(files)
        finally:
            targets, self._drop_targets = self._drop_targets, None
            self._notify_loaded(targets)

    def gbw_hint(self, p):
        """ORCA-Wellenfunktion (.gbw, binär): nicht lesbar, dafür der fertige Befehl für die Molden-Datei."""
        name = Path(p).name
        stem = Path(p).stem
        cmd = f"orca_2mkl {chr(34) + stem + chr(34) if ' ' in stem else stem} -molden"
        self.notify(T("gbw_hint", f=name, c=cmd, m=stem + ".molden.input"),
                    [(T("gbw_copy"), lambda: QApplication.clipboard().setText(cmd))], ms=0)

    def _drop(self, files):
        from elucida.app import publication as PUB
        for p in files:
            if PRJ.is_project(p):
                self.open_later(p)
                return
            if PUB.is_publication(p):
                self.open_publication(p)
                return
        path = self.active_reaction_path()                   # offener Reaktionspfad: Rechnungen gehören ihm
        if path is not None and hasattr(path, "drop_files"):
            files = path.drop_files(files)
            if not files:
                return
        # Tab „Weitere“: fertige Abbildungen gehören ihm, auch eine SVG aus MNova (sonst würden sie Struktur, Foto oder Spektrum)
        if self._tab_keys[self.main_tabs.currentIndex()] == "other":
            from elucida.tabs.other import EXTS as FIGS
            figs = [p for p in files if Path(p).suffix.lower() in FIGS and Path(p).is_file()]
            if figs and self.ensure_project():
                self.other_tab.load_files(figs)
                files = [p for p in files if p not in figs]
                if not files:
                    return
        here = self._tab_keys[self.main_tabs.currentIndex()]
        secs = [p for p in files if Path(p).is_file() and (SECMOD.is_bwspec(p) or SECMOD.is_merged(p))]
        # Tab „TD-DFT“: Messung und Rechnung gehören in seine Abbildung, auch wenn ein anderer Tab sie ebenfalls lesen kann
        if here == "overlay" and hasattr(self.ov_tab, "add_paths"):
            mine = [p for p in files if p not in secs and Path(p).is_file() and not DFT.is_cube(p) and not DFT.is_molden(p)
                    and (".spectrum" in Path(p).name.lower() or Path(p).suffix.lower() in {".csv", ".txt", ".out", ".log"} | core.BINARY_EXT)]
            if mine and self.ensure_project():
                n_ = len(self.ov_tab.st["entries"])
                self.ov_tab.add_paths(mine)
                n_ = len(self.ov_tab.st["entries"]) - n_
                if n_:
                    self.loaded_in("overlay", n_)
                files = [p for p in files if p not in mine]
                if not files:
                    return
        # Tab „SEC“: eine Gamry-Datei ist das Potential zur Serie, keine CV-Messung
        if here == "sec":
            from elucida.formats.gamry import gamry_tag
            dta = [p for p in files if Path(p).suffix.lower() == ".dta" and Path(p).is_file() and not (gamry_tag(p) or "PWR800").startswith("PWR800")]
            if len(dta) == 1 and self.ensure_project():
                self.sec_tab._set("dta", self.import_file(dta[0], PRJ.data_sub("sec")))
                files = [p for p in files if p not in dta]
                if not files:
                    return self.loaded_in("sec", 1)
        # SEC: Spektren haben kein eigenes Dateiformat-Kennzeichen außer der ersten Zeile
        if secs and self.ensure_project():
            self.sec_tab.load_spectra(secs)
            self.loaded_in("sec", len(secs))
            files = [p for p in files if p not in secs]
            if not files:
                return
        # X-Ray: CIF-Dateien (jeder data_-Block mit Atomen wird ein Eintrag)
        cifs = [p for p in files if XRAY.is_cif(p)]
        if cifs and self.ensure_project():
            for p in cifs:
                self.xray_tab.load_cif(p)
            self.loaded_in("xray", len(cifs))
            files = [p for p in files if p not in cifs]
            if not files:
                return
        # NMR: SVG-Exporte aus MestReNova, Mnova-Dokumente; TopSpin-Ordner (Experiment, Datensatz, mehrere Datensätze)
        # kommen als Rohdaten ins Projekt und werden passenden Spektren zugeordnet
        svgs = [p for p in files if NMR.is_nmr_svg(p)
                or (Path(p).suffix.lower() in (".svg", ".emf") and self.main_tabs.currentWidget() is self.nmr_tab)]
        mnovas = [p for p in files if Path(p).suffix.lower() == ".mnova"]
        exps = [p for p in files if NMR.find_experiments(p)]          # auch fid/acqus/pdata wie MNova
        if (svgs or exps or mnovas) and self.ensure_project():
            for p in svgs:
                self.nmr_tab.load_svg(p)
            for p in mnovas:                     # mit SVGs zusammen: nur Rohdaten (FIDs an die Spektren), kein Export
                self.nmr_tab.add_mnova_file(p, export=not svgs)
            for p in exps:
                self.nmr_tab.import_topspin(p)
            self.loaded_in("nmr", len(svgs) + len(mnovas) + len(exps))
            files = [p for p in files if p not in svgs and p not in exps and p not in mnovas]
            if not files:
                return
        gbws = [p for p in files if Path(p).suffix.lower() == ".gbw"]
        if gbws:
            self.gbw_hint(gbws[0])
            files = [p for p in files if p not in gbws]
            if not files:
                return
        # DFT: xyz-Geometrien und Ausgaben von ORCA/Gaussian
        xyzs = [p for p in files if DFT.is_xyz(p) or DFT.is_calc(p) or DFT.is_cube(p) or DFT.is_molden(p)]
        if xyzs and self.ensure_project():
            n_ = self.dft_tab.open_files(xyzs)                # große laden im Hintergrund und melden sich selbst
            if n_:
                self.loaded_in("dft", n_)
            files = [p for p in files if p not in xyzs]
            if not files:
                return
        # HRMS: MS-Berichte (docx, PDF nur auf dem Tab HRMS) und Bruker-.d-Ordner; IR + EA: OPUS-Dateien, PDF nur auf
        # dem Tab IR + EA
        on_hrms = self.main_tabs.currentWidget() is self.__dict__.get("hrms_tab")       # nicht bauen, nur vergleichen
        ms = [p for p in files if IRMS.is_bruker_d(p) or Path(p).suffix.lower() == ".docx"
              or (on_hrms and Path(p).suffix.lower() == ".pdf")]
        irms = [p for p in files if p not in ms and (IRMS.is_opus(p)
                or (Path(p).suffix.lower() == ".pdf" and self.main_tabs.currentWidget() is self.irms_tab))]
        if (ms or irms) and self.ensure_project():
            for p in ms:
                (self.hrms_tab.load_raw if IRMS.is_bruker_d(p) else self.hrms_tab.load_ms)(p)
            if irms:
                self.irms_tab.load_ir_files(irms)
            if ms:
                self.loaded_in("hrms", len(ms))
            if irms:
                self.loaded_in("irms", len(irms))
            files = [p for p in files if p not in ms and p not in irms]
            if not files:
                return
        # .DTA: Gamry (Text ab „EXPLAIN“) -> CV, Lade-/Entladedateien (TAG PWR800_…) -> H-Cell; Bruker BES3T (.DTA/.DSC,
        # binär, gleiche Endung) -> EPR. Nur am Inhalt erkannt, nie an der Endung
        from elucida.formats.epr import is_esp
        from elucida.formats.gamry import gamry_tag
        tags = {p: gamry_tag(p) for p in files if Path(p).suffix.lower() == ".dta" and Path(p).is_file()}
        # U1: Chronoamperometrie -> H-Cell, Seite „Elektrolyse“; mit Zeit und Strom, aber unbekanntem Verfahren: fragen
        from elucida.formats.echem_any import gamry_kind
        cas = [p for p, t in tags.items() if t is not None and gamry_kind(p) in ("ca", None)]
        if cas:
            self._drop_spectra(cas, self._tab_keys[self.main_tabs.currentIndex()])
            tags, files = {p: t for p, t in tags.items() if p not in cas}, [p for p in files if p not in cas]
            if not files:
                return
        cvs = [p for p, t in tags.items() if t is not None and not t.startswith("PWR800")]
        cells = [p for p, t in tags.items() if t is not None and t.startswith("PWR800")]
        bes = [p for p in files if Path(p).is_file() and ((Path(p).suffix.lower() == ".dta" and tags.get(p) is None)
                                                          or Path(p).suffix.lower() == ".dsc" or is_esp(p))]
        if (cvs or cells or bes) and self.ensure_project():
            for key, ps, tab, load in (("cv", cvs, "cv_tab", "load_files"), ("hcell", cells, "hcell_tab", "load_files"),
                                       ("epr", bes, "epr_tab", "load_exp")):
                if ps:
                    t_ = getattr(self, tab)
                    n_ = len(t_.st.get("files", t_.st.get("entries", [])))
                    getattr(t_, load)(ps)                     # Unlesbares meldet der Tab selbst
                    n_ = len(t_.st.get("files", t_.st.get("entries", []))) - n_
                    if n_:
                        self.loaded_in(key, n_)
            files = [p for p in files if p not in cvs and p not in cells and p not in bes]
            if not files:
                return
        files = self._drop_devices(files, here)
        if not files:
            return
        data = [p for p in files if Path(p).suffix.lower() in {".csv", ".txt", ".mpt"} | core.BINARY_EXT]
        if here == "uvkin":                           # U1: Elektrochemie erkennt sich selbst, nie als Spektrum laden
            from elucida.formats.echem_any import drop_kinds
            ec = [p for p in data if drop_kinds(p)]
            if ec:
                self._drop_spectra(ec, here)
                files, data = [p for p in files if p not in ec], [p for p in data if p not in ec]
        if data and here == "uvkin":                  # Messdaten gehören in den Tab, auf dem sie abgelegt wurden
            if self.ensure_project():
                self.uvkin_tab.load_files(data)
                self.loaded_in("uvkin", len(data))
        elif data and here == "fluo" and getattr(self.fl_tab, "_page", "") == "qy" and self.ensure_project():     # Seite „Quantenausbeute“
            self.fl_tab.drop_yield(data)
        elif data:
            self._drop_spectra(data, here)
        for p in files:
            ext = Path(p).suffix.lower()
            if p in data:
                continue
            if here == "syn" and ext == ".cdxml":     # Reaktionsschema
                if self.ensure_project():
                    self.syn_tab.set_scheme(p)
                    self.loaded_in("syn", 1)
            elif ext in IMG.CHEM_EXT | IMG.VECTOR_EXT and (not self.current or not self.compound.get("structure")):
                if self.ensure_project():             # noch keine Struktur: sie gehört der Verbindung und gilt in jedem Tab
                    self.comp_tab.set_structure(p)
                    self.loaded_in("compound", 1)
            elif ext in IMG.CHEM_EXT | IMG.VECTOR_EXT:
                self.set_structure(p)
                self.loaded_in("eps", 1)
            elif ext in IMG.RASTER_EXT and not self.current:
                self.error(T("drop_photo_first", name=Path(p).name))
            elif ext in IMG.RASTER_EXT:
                self.set_photo(p)
                self.loaded_in("eps", 1)
            else:                                     # nie still fallen lassen
                self.error(T("drop_unknown", name=Path(p).name))

    def _drop_devices(self, files, here):
        """HPLC/GC, TGA/DSC, JCAMP-DX und mzML am Kopf der Datei erkannt, in ihren Tab laden; auf dem Tab „HPLC + TGA“ gehört ihm
        auch jeder Bericht (PDF, Bild) und jede Textdatei. -> übrige Dateien"""
        from elucida.formats.spectra_kind import device_kind
        kind = {p: device_kind(p) for p in files}
        mine = {".pdf", ".csv", ".txt", ".arw", ".asc", ".dat"} | IMG.RASTER_EXT if here == "hplc" else set()
        lab = [p for p, k in kind.items() if k in ("chrom", "thermal", "peaks") or k is None and Path(p).suffix.lower() in mine]
        jdx, mz, ea = ([p for p, k in kind.items() if k == x] for x in ("jcamp", "mzml", "ea"))
        if (lab or jdx or mz or ea) and self.ensure_project():
            n = len({e["file"] for e in self.hplc_tab.load_files(lab)}) if lab else 0
            if n:
                self.loaded_in("hplc", n)
            for key, ps, load in (("irms", jdx, lambda: self.irms_tab.load_ir_files(jdx)), ("hrms", mz, lambda: self.hrms_tab.load_raw(mz[-1])),
                                  ("irms", ea, lambda: self.irms_tab.load_ea_doc(ea[-1]))):
                if ps:                                        # abgelehnte Datei: kein „geladen“
                    tab = getattr(self, self._tab_spec(key)[0])
                    before = json.dumps(tab.st, sort_keys=True, default=str)
                    load()
                    if json.dumps(tab.st, sort_keys=True, default=str) != before:
                        self.loaded_in(key, 1)
        return [p for p in files if p not in lab + jdx + mz + ea]

    def _drop_spectra(self, data, here):
        """Abgelegte Textdateien mit Zahlenspalten in den Tab ihrer Messart; was die Datei nicht eindeutig sagt, wählt der
        Nutzer (formats/spectra_kind)."""
        from elucida.app import quick_compare as QC
        from elucida.formats import spectra_kind as SK
        groups, ask = {}, []
        for p in data:
            ks = SK.kinds(p)
            own = {"cv": "ec_cv", "hcell": "ec_ca"}.get(here)     # U1: Elektrochemie, die Datei nennt das Verfahren nicht
            if own in ks:
                ks = (own,)                                       # im passenden Tab abgelegt
            elif own and ks == ("eps",) and not SK.says_absorption(p):
                ks = (own, "eps")
            if here == "fluo" and "eps" in ks:                # Absorption oder Emission? nicht raten, nie still nach ε
                k = "fluo_abs" if SK.says_absorption(p) else self._ask_kind(Path(p).name, ("fluo_abs", "fluo_em"))
                if k:
                    groups.setdefault(k, []).append(p)
                continue
            (groups.setdefault(ks[0], []).append(p) if len(ks) == 1 else ask.append((p, ks)))
        eps = groups.pop("eps", [])                           # mehrere Messdateien = ein Datensatz oder eine Zeitreihe
        together = SK.kinds_together(eps) if len(eps) > 1 else ("eps",)
        kind = together[0] if len(together) == 1 else self._ask_kind(f"{Path(eps[0]).name} … ({len(eps)})", together)
        if eps and kind:
            groups.setdefault(kind, [])[:0] = eps
        for p, ks in ask:
            kind = self._ask_kind(Path(p).name, ks)
            if kind:
                groups.setdefault(kind, []).append(p)
        for kind, ps in groups.items():
            if kind == "eps":
                if self.open_files(ps):
                    self.loaded_in("eps", len(ps))
            elif self.ensure_project():
                tab, key = {"raman": ("irms_tab", "irms"), "irms_text": ("irms_tab", "irms"), "uvkin": ("uvkin_tab", "uvkin"), "epr": ("epr_tab", "epr"),
                            "ec_cv": ("cv_tab", "cv"), "ec_ca": ("hcell_tab", "hcell")}.get(
                    kind, ("fl_tab", "fluo"))
                before = json.dumps(getattr(self, tab).st, sort_keys=True, default=str)
                if kind in ("uvkin", "ec_cv", "ec_ca"):
                    getattr(self, tab).load_files(ps)
                else:
                    for p in ps:
                        QC._load(self, kind, Path(p))
                if json.dumps(getattr(self, tab).st, sort_keys=True, default=str) != before:
                    self.loaded_in(key, len(ps))

    def _ask_kind(self, name, kinds):
        """Welche Messung ist das? -> Messart oder None (abgebrochen). Im Selbsttest ohne Fenster: None."""
        if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
            return None
        texts = [T("sk_" + k) for k in kinds]
        text, ok = QInputDialog.getItem(self, T("sk_title"), T("sk_question", name=name), texts, 0, False)
        return kinds[texts.index(text)] if ok else None

    # ------------------------------------------------------------ Diverses
    def error(self, msg):
        self.log_signal.emit(f"{T('err_title')}: {msg}")
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QMessageBox.critical(self, T("err_title"), str(msg))

    def skip_part(self, ex, path=None, part="", withheld=False, who=""):
        """Teil eines Exports/einer SI-Sammlung nicht lesbar (z. B. gespeicherte Datei, die ein strengerer Leser jetzt
        ablehnt): nur diesen Teil auslassen und am Ende mit Datei und Grund melden (`skips_text`), nie still und nie den
        ganzen Export abbrechen. ex: Ausnahme oder Fehlertext. Außerhalb eines Exports nichts (der Tab zeigt den Fehler).
        withheld: lesbar, aber von einer Freigabe zurückgehalten (eigenes NMR) -> „Zurückgehalten“ + „Details“, nie
        unter „Nicht lesbar“ (ein Mechanismus für Strg+E, Alles exportieren, SI (Word), Gesamt-SI). who: Verbindung vor
        dem Namen (Gesamt-SI: gleiche Ordnernamen in zwei Verbindungen sind zwei Einträge, B3)."""
        if self._skips is None:
            return
        path = path or TABS.error_file(ex)
        name = Path(path).name if path else part
        reason = str(ex).strip().replace(str(path), name) if path else str(ex).strip()   # ganzer Pfad -> Dateiname
        if name and reason.startswith(name):              # Leser nennen die Datei oft selbst
            reason = reason[len(name):].lstrip(" :")
        item = T("skip_item", f=(f"{who} · " if who else "") + (name or "?"), e=reason or type(ex).__name__)
        if item in self._skips + self._held:
            return
        (self._held if withheld else self._skips).append(item)
        if isinstance(ex, Exception):                     # immer mit Traceback: auch ein Programmierfehler kann ValueError sein
            self.log_signal.emit("".join(traceback.format_exception(ex)))
        self.log_signal.emit("  " + item)

    @contextlib.contextmanager
    def collecting_skips(self):
        """Export/SI-Sammlung: ausgelassene Teile sammeln (verschachtelt: der äußere sammelt); danach in `last_skips`."""
        outer = self._skips is not None
        if not outer:
            self._skips, self._held = [], []
        try:
            yield
        finally:
            if not outer:
                self.last_skips, self._skips = self._skips + self._held, None
                self._held = []

    def held_text(self):
        """Zurückgehaltene Teile des laufenden Exports (Freigabe fehlt; '' ohne) – Text hinter „Details“."""
        held = self._held if self._skips is not None else []
        return T("nmr_held_head") + "\n" + "\n".join(held) if held else ""

    def skips_text(self):
        """Meldung der bisher ausgelassenen Teile des laufenden Exports ('' ohne)."""
        return T("parts_skipped", items="\n".join(self._skips)) if self._skips else ""

    def rebuild_tabs(self):
        self.build_ui()
        self.render()

    def export_open(self):
        """Strg+E: in der neuen Oberfläche das Popover am Exportknopf der Ansicht, sonst (und im Tab „Export“) sofort."""
        tab = self._tab_keys[self.main_tabs.currentIndex()] if self.project_dir else ""
        if not PANEL.enabled(self.settings) or tab == "export":
            return self.export_current()
        from elucida.app import export_popup as POP
        return POP.toggle(self)

    def export_current(self):
        page = self.__dict__.get("pub_page")
        if not self.project_dir and page is not None and page.compare_page.opened and page.compare_page.tab is not None:
            return page.compare_page.tab.export_dialog()    # offener Vergleich: Strg+E wie sein „Exportieren“
        if not self.project_dir:
            return None
        return self.export_key(self._tab_keys[self.main_tabs.currentIndex()])

    def info(self, msg):
        self.log_signal.emit(msg)
        if os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QMessageBox.information(self, T("app_title"), msg)

    def export_datapack(self):
        """Datenpaket (Zip) dieser Verbindung (elucida/exchange/datapack.py): Knopf im Tab „Export“ und Menü Datei,
        ohne Dialog mit der gespeicherten Auswahl (Entscheidung 68); „Auswahl ändern …“ in der Meldung."""
        if not self.ensure_project():
            return None
        if not self.maybe_save():
            return False
        from elucida.app.datapack_dialog import export_compound
        return export_compound(self)

    def export_datapack_selection(self):
        """Auswahl der Dateien dieser Verbindung (bis zur Karte auf der Projektseite, Teil c: der bisherige Dialog)."""
        if not self.ensure_project():
            return None
        from elucida.app.datapack_dialog import DatapackDialog
        dlg = DatapackDialog(self)

        def used():
            on, rep = [i for i in dlg.items if i.on], dlg.report or {}
            return ([T("dp_used", n=rep.get("files", len(on)), sel=len(on), total=len(dlg.items))]
                    + ([T("dp_used_text")] if dlg.cb_text.isChecked() else []),
                    [(T("dp_change"), self.export_datapack_selection)])
        self._export_extra = used
        try:
            dlg.exec()
        finally:
            self.__dict__.pop("_export_extra", None)
        return dlg.report

    def exported(self, folders, files=(), used=(), links=(), head=None):
        """Meldung nach jedem Export (ein Mechanismus für Exportieren, SI (Word), Gesamt-SI, Datenpakete; Einblendung,
        kein Dialog): Ziel, Formate der geschriebenen Dateien (`files`), was benutzt wurde (`used`: Zeilen) und
        Klick-Ziele zum Ort der Auswahl (`links`: [(Text, Funktion)]) samt „Ordner öffnen“. head: erste Zeile statt
        „Exportiert nach“ (SI)."""
        if self.__dict__.get("_batch") is not None:     # „Alles exportieren“: eine Meldung am Ende
            return self._batch.append(([str(f) for f in folders], list(files), list(used)))
        folders = sorted({str(f) for f in folders})
        from elucida.app import folder_readme           # SI und Datenpakete gehen nicht über `PRJ.place_exports`
        for f in folders:
            folder_readme.update(f)
        if not folders and self.skips_text():            # nichts geschrieben, weil der einzige Teil unlesbar war
            return self.error(self.skips_text())
        extra = self.__dict__.pop("_export_extra", None)  # Dialoge (Datenpaket), die die Meldung selbst auslösen
        if extra is not None:
            u_, l_ = extra()
            used, links = list(used) + list(u_), list(links) + list(l_)
        base = self.project_dir or self.publication_dir  # Einblendung: Ordner relativ zur Verbindung, Protokoll: ganz

        def short(f):
            try:
                return str(Path(f).relative_to(base)) if base else f
            except ValueError:
                return f
        lines = [head or T("exported_to", p="\n".join(folders))]
        shown = [head or T("exported_to", p=", ".join(map(short, folders)))]
        fmts = list(dict.fromkeys(Path(f).suffix[1:].upper() for f in files if Path(f).suffix))
        if fmts:
            lines.append(T("export_formats", f=", ".join(fmts)))
        per = {}                                          # Dateien je Ordner (Entscheidung 170: wo liegt was)
        for f in files:
            per[Path(f).parent] = per.get(Path(f).parent, 0) + 1
        if per:
            lines.append(T("export_counts", c=" · ".join(f"{d.name}/ {n}" for d, n in sorted(per.items(),
                                                                                         key=lambda x: str(x[0])))))
            if any(Path(f).suffix.lower() == ".csv" for f in files):   # deutsches Excel liest Komma-CSV als eine Spalte
                lines.append(T("tbl_excel_hint"))
        lines += [u for u in used if u]
        held = list(self._held) if self._skips is not None else []
        if held:                                          # zurückgehalten (Freigabe fehlt): eine Zeile + „Details“
            lines.append(T("nmr_held_line", n=len(held)))
            links = [(T("nmr_details"), lambda h=self.held_text(): self.notify(h, ms=0))] + list(links)
        msg, view = "\n".join(lines), "\n".join(shown + lines[1:])
        if self.skips_text():                            # ausgelassene Teile in derselben Meldung
            msg += "\n\n" + self.skips_text()
            view += "\n\n" + self.skips_text()
        self.last_export = folders
        tables = sorted({str(d) for d in per if d.name == PRJ.TABLES})
        if tables:                                        # Tabellen liegen nie in folders[0] (= SI/): eigener Sprung
            links = list(links) + [(T("open_tables"), lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(tables[0])))]
        if folders:                                       # mehrere Ordner: die Verbindung (gemeinsamer Elternordner)
            top = folders[0] if len(folders) == 1 else os.path.commonpath(folders)
            links = list(links) + [(T("open_folder"), lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(top)))]
        n = len(self._skips or ())                       # ausgelassene Teile: zugeklappt eine Zeile (Entscheidung 57)
        brief = T("notice_hints_1" if n == 1 else "notice_hints", n=n,
                  head=T("notice_si_saved" if head else "notice_exported")) if n else None
        self.notify(view, links, ms=0 if n else 30000, log=msg, brief=brief)

    # ------------------------------------------------------------ Updates
    def _auto_updates(self):
        return str(self.settings.value("update_auto", True)).lower() not in ("false", "0")

    def check_updates(self, manual=False):
        """Neuestes Release auf GitHub abfragen. Automatisch höchstens einmal pro Tag und still bei
        Fehlern (z. B. offline); über das Hilfe-Menü mit Rückmeldung."""
        import time
        if not manual:
            if not self._auto_updates() or time.time() - float(self.settings.value("update_last", 0) or 0) < 86400:
                return
        # Daemon-Thread statt QThread: beim Beenden während der Abfrage (Netz langsam, DNS ohne Timeout) zerstörte
        # Qt sonst den laufenden QThread -> qFatal/abort -> macOS meldete einen Absturz. Ergebnis per Polling holen.
        import threading
        box = {}

        def work():
            try:
                box["info"] = UPD.fetch_latest(APP_VERSION)
            except Exception as e:
                box["err"] = f"{type(e).__name__}: {e}"

        def poll():
            if not box or self.updates.busy():                 # nie mitten in einen Export fragen
                return
            timer.stop()
            timer.deleteLater()
            if "info" in box:
                self.settings.setValue("update_last", time.time())
                self.show_update(box["info"], manual)
            elif manual:
                QMessageBox.warning(self, T("upd_title"), T("upd_failed", err=box["err"]))
        timer = QTimer(self)
        timer.setInterval(200)
        timer.timeout.connect(poll)
        threading.Thread(target=work, daemon=True).start()
        timer.start()

    def update_text(self, info, manual):
        """Meldungstext oder None (nichts anzeigen). Übersprungene Versionen nur bei manueller Prüfung."""
        if not UPD.is_newer(info["version"], APP_VERSION):
            return T("upd_current", cur=APP_VERSION) if manual else None
        if not manual and self.settings.value("update_skip", "") == info["version"]:
            return None
        return T("upd_available", new=info["version"], cur=APP_VERSION,
                 file=info["asset"] or T("upd_no_asset"))

    def show_update(self, info, manual):
        txt = self.update_text(info, manual)
        if txt is None:
            return
        if not UPD.is_newer(info["version"], APP_VERSION):
            QMessageBox.information(self, T("upd_title"), txt)
            return
        why = ""
        try:
            self.updates.offer(info)
            txt = T("upd_available_here", new=info["version"], cur=APP_VERSION)
        except (UPDUI.U.Refused, OSError) as e:                # bleibt beim Link; der Grund steht dabei
            why = UPDUI.reason(e)
        buttons = [("open", T("upd_open")), ("skip", T("upd_skip")), ("later", T("upd_later"))]
        if not why:
            buttons.append(("now", T("upd_now")))
        box = UPDUI.UpdateNotice(self, txt + (f"\n\n{why}" if why else ""), info.get("notes") or "", buttons,
                                 primary="open" if why else "now", right=1 if why else 2)
        box.exec()
        key = box.key()
        if key == "now":
            self.updates.start(info)
        elif key == "open":
            QDesktopServices.openUrl(QUrl(info["url"]))
        elif key == "skip":
            self.settings.setValue("update_skip", info["version"])
        box.deleteLater()

    def statusBar(self):
        return self._status

    def _status_changed(self, msg):
        """Fehler aus der Statuszeile bleiben stehen, bis man sie schließt oder das Bild wieder entsteht; alles andere wie bisher.
        Beides wird angesagt."""
        if msg and msg.startswith(T("err_title") + ":"):
            if not (self._notice and self._notice[0] == msg):
                self.notify(msg, ms=0)
                self._failed = True
            return
        if msg and not self._silent:
            STYLE.announce(self, msg)
        self._place_toast(msg)

    def say_error(self, msg):
        """Fehlermeldung einer Eingabe oder Datei: bleibt stehen, bis man sie schließt."""
        self.notify(msg, ms=0)

    def notice_fixed(self):
        """Das Bild ist wieder entstanden: die Fehlermeldung dazu hat sich erledigt."""
        if self._failed:
            self._notice_done()

    def focus_notice(self):
        """F6: zur Meldung (Tab wählt das Klick-Ziel, Enter führt aus), noch einmal F6 zurück ins Feld davor."""
        t, now = self._toast, QApplication.focusWidget()
        if now is t:
            return self._leave_notice()
        if self._notice is None or not t.isVisible():
            return STYLE.announce(self, T("notice_none"))
        self._notice_back = now
        self.setAttribute(Qt.WA_KeyboardFocusChange)
        t.setFocus(Qt.TabFocusReason)
        QApplication.sendEvent(t, QKeyEvent(QEvent.KeyPress, Qt.Key_Tab, Qt.NoModifier))   # gleich auf das erste Klick-Ziel

    def _leave_notice(self):
        w, self._notice_back = self._notice_back, None
        if w is not None and shiboken6.isValid(w) and w.isVisible():
            w.setFocus(Qt.OtherFocusReason)

    def focusNextPrevChild(self, next_):
        """Tab-Taste: alle Halte des Fensters in Leserichtung (`STYLE.tab_stops`)."""
        return STYLE.next_stop(self, next_)

    def notify(self, msg, links=(), ms=15000, log=None, brief=None):
        """Einblendung mit Klick-Zielen (Ablegen, Exportmeldung; Nutzerwunsch: nichts wechselt von selbst, die Ansicht
        ändert sich nur auf einen Klick, der sein Ziel nennt): links = [(Text, Funktion)], ein Klick führt aus und
        schließt. Bleibt `ms` lang stehen, gewöhnliche Meldungen erscheinen darunter. brief: zugeklappt nur diese eine
        Zeile mit „Details“ (klappt `msg` mit den Links auf) und „Schließen“ (Entscheidung 57)."""
        links = list(links) + [(T("notice_close"), lambda: None)]   # schließen; gibt die Abbildung darunter frei
        self._notice, self._notice_place, self._failed = (str(msg), links, brief), None, False
        self.last_notice = (str(msg), [t_ for t_, _ in links[:-1]])
        self.log_signal.emit(str(log or msg))
        self._toast.setProperty("held", False)
        if ms:
            self._notice_timer.start(ms)
        else:                                           # bleibt bis zum Schließen (Meldung über ausgelassene Teile)
            self._notice_timer.stop()
        STYLE.announce(self, str(msg) + (" " + T("notice_keys") if len(links) > 1 else ""))
        self._place_toast()

    def eventFilter(self, obj, ev):
        if obj is self.__dict__.get("_toast") and self.__dict__.get("_notice"):
            if ev.type() in (QEvent.Enter, QEvent.FocusIn) and self._notice_timer.isActive():
                self._notice_timer.stop()
                self._toast.setProperty("held", True)
            elif ev.type() in (QEvent.Leave, QEvent.FocusOut) and self._toast.property("held") \
                    and not self._toast.underMouse() and not self._toast.hasFocus():
                self._toast.setProperty("held", False)
                self._notice_timer.start(8000)
            elif ev.type() == QEvent.KeyPress and ev.key() == Qt.Key_Escape:
                self._notice_done()
                return True
        return super().eventFilter(obj, ev)

    def _notice_clicked(self, href):
        note = self._notice
        if note and href == "details":                   # aufklappen: dieselbe Meldung wie ohne `brief`, nichts neu melden
            self._notice = (note[0], note[1], False)    # False: vom Nutzer aufgeklappt (darf über die Fußleiste wachsen)
            return self._place_toast()
        self._notice_done()
        if note and href.isdigit() and int(href) < len(note[1]):
            note[1][int(href)][1]()

    def _notice_done(self):
        if self._toast.hasFocus():
            self._leave_notice()
        self._notice, self._failed = None, False
        self._notice_timer.stop()
        self._place_toast()

    def _place_toast(self, msg=None):
        """Meldung in der rechten Fußleiste anstelle der Bildunterschrift (nimmt keinen Platz im Layout ein)."""
        t = self._toast
        msg = self._status.currentMessage() if msg is None else msg
        note = self.__dict__.get("_notice")
        if not msg and not note:
            t.hide()
            return
        t.setTextInteractionFlags(Qt.LinksAccessibleByMouse | (Qt.LinksAccessibleByKeyboard if note else Qt.NoTextInteraction))
        t.setFocusPolicy(Qt.StrongFocus if note else Qt.NoFocus)
        slot = self._toast_slot()
        inline = auto = False
        if note and note[2] is None and slot is not None:   # Fußleiste: eine Zeile, nie über Inhalt (Sichtung r2); passt
            fm = t.fontMetrics()                         # sie nicht, zugeklappt mit „Details“ (Aufklappen wächst nach oben)
            if "\n" in note[0] or fm.horizontalAdvance(note[0] + "   " + " · ".join(x for x, _ in note[1])) \
                    > slot.width() - 8:
                one = note[0].split("\n")                    # „Exportiert nach:“ nennt den Ordner in der zweiten Zeile
                note, auto = (note[0], note[1], " ".join(one[:2 if one[0].endswith(":") else 1])), True
            else:
                inline = True
        brief = bool(note and note[2])
        if note:                                         # Einblendung mit Klick-Zielen, mehrzeilig, anklickbar
            acc = STYLE.colors()["accent"]
            link = lambda i, txt: (f'<a href="{i}" style="color:{acc}; text-decoration:none">'     # noqa: E731
                                   f'{html.escape(txt)}</a>')
            if note[2]:                                  # zugeklappt: eine Zeile, Links dahinter
                keep = list(enumerate(note[1])) if auto else [(len(note[1]) - 1, note[1][-1])]   # auto: alle Klick-Ziele
                text = note[2]
                if slot is not None:                     # in der Fußleiste: Text kürzen, die Links bleiben ganz
                    fm = t.fontMetrics()

                    def room_left():
                        return slot.width() - 8 - fm.horizontalAdvance(
                            "   " + " · ".join([T("notice_details")] + [x for _, (x, _f) in keep]))
                    if room_left() < fm.horizontalAdvance(text) and keep[-1][1][0] == T("notice_close"):
                        # erst „Schließen“ als ×, dann den Kern kürzen (breitere Schrift, Windows-CI: „SI gespeichert – 2 …“)
                        keep[-1] = (keep[-1][0], ("×", keep[-1][1][1]))
                    room = room_left()
                    text = fm.elidedText(text, Qt.TextElideMode.ElideRight, max(40, room))
                body = (html.escape(text) + "&nbsp;&nbsp;&nbsp;" + link("details", T("notice_details"))
                        + "".join(" · " + link(i, x) for i, (x, _f) in keep))
                t.setTextFormat(Qt.RichText)
                t.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                t.setAttribute(Qt.WA_TransparentForMouseEvents, False)
                t.setContentsMargins(12, 6, 12, 6)
                t.setWordWrap(False)
                t.setText(body)
                t.ensurePolished()
                w, h = min(t.sizeHint().width() + 8, self.width() - 40), t.sizeHint().height()
                note = None
        if note:
            body = html.escape(note[0]).replace("\n", "<br>")
            if note[1]:
                body += ("&nbsp;&nbsp;&nbsp;" if inline else "<br>") + " · ".join(link(i, txt) for i, (txt, _) in enumerate(note[1]))
            t.setTextFormat(Qt.RichText)
            t.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            t.setAttribute(Qt.WA_TransparentForMouseEvents, False)
            t.setContentsMargins(12, 6, 12, 6)
            t.setWordWrap(False)
            t.setText(body)
            t.ensurePolished()
            w = min(t.sizeHint().width() + 8, 560, self.width() - 40)   # so breit wie nötig, lange Texte brechen um
            t.setWordWrap(True)
            h = t.heightForWidth(w)
            if h <= 0:
                h = t.sizeHint().height()
        elif not brief:
            t.setTextFormat(Qt.AutoText)
            t.setWordWrap(False)
            t.setAlignment(Qt.AlignCenter)
            t.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            t.setContentsMargins(0, 0, 0, 0)
            t.setText(msg)
            t.ensurePolished()
            w = min(t.fontMetrics().horizontalAdvance(msg) + 32, self.width() - 40)
            h = t.fontMetrics().height() + 14
        if t.property("bar") != (slot is not None):
            t.setProperty("bar", slot is not None)
            t.style().unpolish(t)
            t.style().polish(t)
        if slot is None:                                 # ohne Fußleiste (Startbildschirm): unten rechts im Fenster
            from PySide6.QtCore import QPoint
            x, y = self.width() - w - 24, self.height() - h - 24
            for d in self.findChildren(PANEL.Dock):      # neue Oberfläche: nie über den Knöpfen der Leiste
                o = d.mapTo(self, QPoint(0, 0))
                if d.isVisible() and o.x() + d.width() > x - 8 and o.y() < y + h:
                    y = o.y() - h - 10
            t.setGeometry(x, y, w, h)
        else:                                            # in der Fußleiste anstelle der Bildunterschrift, nie über
            t.setContentsMargins(0, 0, 0, 0)             # Inhalt (Entscheidung Sichtung 2026-11-21)
            t.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            if t.textFormat() != Qt.RichText:
                t.setText(t.fontMetrics().elidedText(msg, Qt.TextElideMode.ElideRight, slot.width()))
                t.setToolTip(msg if t.text() != msg else "")
            w = slot.width()
            if t.textFormat() == Qt.RichText and t.sizeHint().width() > w:
                t.setWordWrap(True)                      # Klick-Ziele lassen sich nicht kürzen: umbrechen
            if t.wordWrap():                             # aufgeklappte Meldung: so hoch wie nötig, ab der Fußleiste
                t.setContentsMargins(0, 6, 0, 6)
                h = max(t.heightForWidth(w), t.sizeHint().height() if not t.text() else 0)
            if h <= slot.height():
                t.setGeometry(slot.x(), slot.center().y() - h // 2, w, h)
            else:                                        # länger als eine Zeile (nur nach Klick auf „Details“ oder bei
                t.setGeometry(slot.x(), slot.bottom() - h, w, h)   # Meldungen mit Klick-Zielen): wächst nach oben
        bar = self.__dict__.get("job_bar")
        if bar is not None and bar.isVisible():          # dort steht gerade der Fortschritt: Meldung darüber
            t.setProperty("bar", False)
            t.style().unpolish(t)
            t.style().polish(t)
            w = min(t.width(), t.sizeHint().width() + 24)
            t.setAlignment(Qt.AlignCenter)
            t.setGeometry(t.x(), bar.y() - t.height() - 10, w, t.height())
        links = bool(self.__dict__.get("_notice"))        # Klick-Ziele auch mit der Tastatur (Tab, Eingabetaste)
        t.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard if links else Qt.NoTextInteraction)
        t.setFocusPolicy(Qt.StrongFocus if links else Qt.NoFocus)
        t.show()
        t.raise_()

    def _toast_slot(self):
        """Platz für Meldungen: rechte Fußleiste der sichtbaren Seite, links der Knöpfe (dort steht sonst die
        Bildunterschrift); None ohne Fußleiste."""
        from PySide6.QtCore import QPoint, QRect
        bars = [b for b in self.findChildren(QFrame, "bottomBar") if b.isVisible() and b.width() > 0]
        if not bars:
            return None
        bar = max(bars, key=lambda b: b.mapTo(self, QPoint(0, 0)).x())
        m = bar.layout().contentsMargins()
        btns = [b.mapTo(bar, QPoint(0, 0)).x() for b in bar.findChildren(QPushButton) if b.isVisible()]
        right = min(btns) - 12 if btns else bar.width() - m.right()
        o = bar.mapTo(self, QPoint(0, 0))
        return QRect(o.x() + m.left(), o.y() + 1, max(40, right - m.left()), bar.height() - 1)

    def resizeEvent(self, ev):
        side = self.__dict__.get("side")                 # schmale Fenster: Seitenleiste schmaler, Inhalt behält Platz
        if side is not None:
            side.setFixedWidth(240 if self.width() >= 1180 else 204)
        tall = self.height() >= self.NAV_HEAD_H
        heads = [lb for lb in self.__dict__.get("_nav_heads", ()) if shiboken6.isValid(lb) and lb.isHidden() == tall]
        for lb in heads:
            lb.setVisible(tall)
        if heads:
            self.nav_scroll.widget().layout().activate()
            self.nav_scroll.updateGeometry()
        super().resizeEvent(ev)
        if self.__dict__.get("job_bar") is not None and self.job_bar.isVisible():
            self.job_bar.place()
        self._place_toast()

    def closeEvent(self, ev):
        if self.__dict__.get("_demo_building") or self.__dict__.get("_si_progress") or self.__dict__.get("_folder_busy") or not self.maybe_save():
            ev.ignore()
            return
        self.settings.setValue("geometry", self.saveGeometry())
        self.updates.drop()
        self.job_bar.drop(list(self.job_bar.jobs), quiet=True)
        for t in list(self._tasks):                      # laufende Hintergrundarbeit (Freistellung, CDXML) abwarten:
            t.wait()                                     # zerstörter laufender QThread = abort beim Beenden
        self.removal.settle(self.project_dir)            # entfernte Dateien in den Papierkorb
        super().closeEvent(ev)


# ----------------------------------------------------------------------------
def install_crash_handler():
    def hook(t, v, tb):
        msg = "".join(traceback.format_exception(t, v, tb))
        try:
            (IMG.app_data_dir() / "crash.log").write_text(msg, encoding="utf-8")
        except Exception:
            pass
        if QApplication.instance() and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QMessageBox.critical(None, "Error", msg[-2000:])
        sys.__excepthook__(t, v, tb)
    sys.excepthook = hook


def release_widgets(app):
    """Alle Fenster löschen, solange die QApplication lebt (Qt löscht Kinder mit). Sonst baut PySide beim
    Interpreter-Ende (atexit, destroyQCoreApplication) die übrigen Widgets in beliebiger Reihenfolge ab –
    macOS-Absturz 2.3.7: pure virtual in ~QObject einer QCheckBox. Liste jedes Mal neu von Qt holen."""
    import shiboken6
    GPU.release()                                        # verborgenes Fenster der 3D-Bilder (gpu3d)
    if "elucida.app.drawing_editor" in sys.modules:
        sys.modules["elucida.app.drawing_editor"].release_pages(app)
    for _ in range(10000):
        top = [x for x in app.topLevelWidgets() if x.parentWidget() is None]
        if not top:
            break
        shiboken6.delete(top[0])


def main():
    if "--selftest" in sys.argv:
        i = sys.argv.index("--selftest")
        outdir = sys.argv[i + 1] if len(sys.argv) > i + 1 and not sys.argv[i + 1].startswith("--") \
            else "selftest_out"
        group = None                                      # --selftest-group NAME[,NAME…]: nur diese Gruppen (Rauchtest: smoke)
        if "--selftest-group" in sys.argv:
            j = sys.argv.index("--selftest-group")
            group = sys.argv[j + 1] if len(sys.argv) > j + 1 else ""
        from elucida.selftest import selftest
        sys.exit(selftest(outdir, "--selftest-isnet" in sys.argv, group))
    if "--gpu-probe" in sys.argv:                         # versteckt: GPU-Test (Windows-PC), Ergebnis als Datei
        i = sys.argv.index("--gpu-probe")
        folder = sys.argv[i + 1] if len(sys.argv) > i + 1 and not sys.argv[i + 1].startswith("--") else "gpu_probe"
        app = QApplication(sys.argv[:1])
        rc = GPU.probe(folder)
        release_widgets(app)
        sys.exit(rc)
    from elucida import selftest_update
    update = selftest_update.args(sys.argv)              # nur im Build: die gebaute App aktualisiert sich selbst
    global _OWN_SCALE
    had_scale = "QT_SCALE_FACTOR" in os.environ
    apply_ui_scale(QSettings(str(SETTINGS_FILE), QSettings.IniFormat) if SETTINGS_FILE
                   else QSettings(APP_NAME, APP_NAME), os.environ)
    _OWN_SCALE = not had_scale and "QT_SCALE_FACTOR" in os.environ
    install_crash_handler()
    JOBS.ON = True                                       # große Dateien im Hintergrund (Selbsttest und Werkzeuge: sofort)
    QApplication.setApplicationName(APP_NAME)
    QApplication.setApplicationVersion(APP_VERSION)
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    WARM.begin(w)
    if getattr(sys, "frozen", False):                    # nach einem Update: dem Helfer melden, dass diese Version läuft
        QTimer.singleShot(0, w.updates.report_started)
    w.open_start_args(sys.argv[1:])
    if update:
        selftest_update.run(w, *update)
    rc = app.exec()
    release_widgets(app)
    sys.exit(rc)


if __name__ == "__main__":
    main()
