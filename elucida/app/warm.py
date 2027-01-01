"""Vorarbeit, solange niemand etwas tut: schwere Pakete nach dem Start in einem Thread laden und die Tabs mit Daten der offenen
Verbindung in Pausen aufbauen und zeichnen, je Pause einen. Der erste Klick auf einen Tab zeigt ihn dann nur noch.

Nur in der laufenden App (`main_window.main()` setzt `ON`); Selbsttest und Werkzeuge bauen Tabs wie bisher erst beim Zeigen.
Ein Aufbau dauert 0,2-1 s (DFT 2-3 s) und lässt sich nicht unterbrechen, deshalb nur nach einer echten Pause und nie, während etwas läuft."""
import contextlib
import copy
import gc
import importlib
import json
import os
import sys
import threading
import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QApplication

from elucida.core import memory

ON = False
PAUSE = 1.5                     # Sekunden ohne Maus und Tastatur vor dem ersten Schritt
LONG = 4.0                      # Sekunden Pause vor einem Tab, der am Stück länger braucht (DFT: 2-3 s)
BREAK = 0.5                     # und zwischen zwei Schritten (jede Eingabe beginnt die Pause neu)
PACKAGES = ("pymupdf", "PIL.Image", "cv2", "onnxruntime", "rdkit.Chem", "rdkit.Chem.AllChem", "docx", "openpyxl")
_INPUT = {QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.Wheel, QEvent.KeyPress, QEvent.KeyRelease,
          QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.Resize}


def begin(main):
    """Nach dem ersten Zeigen des Fensters. Pythons Speicherbereinigung durchläuft sonst mitten im Zeichnen alle Objekte (je Lauf
    60-90 ms): was nach dem Start da ist, prüft sie nicht mehr, der große Lauf kommt seltener und in einer Pause."""
    global ON
    ON = True
    gc.set_threshold(700, 10, 60)
    main.warmer.rest.start()
    main.warmer.start()
    QTimer.singleShot(300, load_packages)
    load_modules(main)


def load_packages():
    """Was fehlt oder nicht lädt, meldet wie bisher die Stelle, die es braucht."""
    def work():
        for name in PACKAGES:
            try:
                importlib.import_module(name)
            except Exception:                                   # noqa: BLE001
                pass
        gc.freeze()
    threading.Thread(target=work, name="packages", daemon=True).start()


def load_modules(main):
    """Die Module der Tabs, die beim Start fehlen (`main_window.TAB_MODULES`): einzeln im Hauptthread, solange niemand etwas tut. Nicht
    im Thread daneben: sie laden sich gegenseitig, und zwei Ladevorgänge zugleich sähen halb geladene Module."""
    from elucida.app import main_window as MW
    from elucida.tabs import entry_panel as EP
    names = ["elucida.tabs." + n for n in (*MW.TAB_MODULES, *dict.fromkeys(m for m, _c in EP._TABS.values()))]
    timer = QTimer(main, interval=60)

    def one():
        if main.warmer.input.recent(0.4):
            return
        while names and names[0] in sys.modules:
            names.pop(0)
        if names:
            importlib.import_module(names.pop(0))
        else:
            timer.stop()
            timer.deleteLater()
    timer.timeout.connect(one)
    timer.start()


def _stamp(key):
    out = []
    for p in key if isinstance(key, tuple) else ():
        if isinstance(p, str):
            with contextlib.suppress(OSError, ValueError):
                s = os.stat(p)
                out.append((p, s.st_mtime_ns, s.st_size))
    return out


class Input(QObject):
    """Letzte Eingabe im Hauptfenster; hängt am Fenster (QWindow), nicht an der App: dort liefe jedes Ereignis durch Python."""

    def __init__(self, main):
        super().__init__(main)
        self.main, self.window, self.last = main, None, time.monotonic()

    def attach(self):
        win = self.main.windowHandle()
        if win is not None and win is not self.window:          # Qt kann das Fenster neu anlegen (WebEngine, macOS)
            self.window = win
            win.installEventFilter(self)

    def recent(self, seconds):
        self.attach()
        return time.monotonic() - self.last < seconds

    def eventFilter(self, obj, ev):
        if ev.type() in _INPUT:
            self.last = time.monotonic()
        return False


class TabWarmer(QTimer):
    """Baut verborgene Tabs mit Daten vor. `start()` nach jedem Öffnen; hört von selbst auf, wenn keiner mehr fehlt."""

    def __init__(self, main):
        super().__init__(main, interval=300)
        self.main, self.input, self.skip, self.project = main, Input(main), set(), None
        self.ready = None                                       # Verbindung, deren Rechnungen gelesen sind
        self.timeout.connect(self.step)
        self.rest = QTimer(self, interval=5000)
        self.rest.timeout.connect(self.tidy)

    def tidy(self):
        """Der große Lauf der Speicherbereinigung, wenn ohnehin niemand wartet."""
        if gc.get_count()[2] >= 5 and self.quiet():
            gc.collect()

    def quiet(self, pause=None):
        w, app = self.main, QApplication
        self.input.attach()
        if time.monotonic() - self.input.last < (pause or PAUSE) or app.mouseButtons() != Qt.NoButton:
            return False
        if not w.isActiveWindow() or app.activeModalWidget() is not None or app.activePopupWidget() is not None:
            return False
        tab = w.main_tabs.currentWidget()
        timers = (w.timer, w.autosave_timer, w.extras_timer, w.removal.end, w.removal.loaded, getattr(tab, "timer", None))
        return not (w._restoring or w.removal.busy or w.job_bar.jobs or any(t is not None and t.isActive() for t in timers))

    def missing(self):
        """Nächster Tab mit Daten (Punkt am Tab-Knopf), der noch Platzhalter ist; auf der Startseite die Projektseite."""
        w = self.main
        if not w.project_dir:
            return None if "pub_page" in w.__dict__ else "pub_page"
        for i, key in enumerate(w._tab_keys):
            b = w.nav_buttons.get(i)
            if key in w._lazy and key not in self.skip and key not in ("compound", "export", "syn") and getattr(b, "has_data", False):
                return key
        return None

    def undrawn(self):
        """Nächster gebauter Tab, dessen erste Abbildung noch aussteht."""
        w = self.main
        if not w.project_dir:
            return None
        return next((t for k in w._tab_keys if k not in ("eps", "export") and k not in w._lazy and k not in self.skip
                     and (t := w.__dict__.get(w._tab_spec(k)[0])) is not None and getattr(t, "_render_pending", False)), None)

    def step(self):
        w = self.main
        if w.project_dir != self.project:
            self.project, self.skip, self.ready = w.project_dir, set(), None
        key = self.missing()
        tab = self.undrawn()
        eps = w._eps_wait is not None or bool(w.project_dir and w.csv_paths) and "eps_panel" not in w.__dict__
        if key is None and tab is None and not eps:
            return self.stop()
        if not self.quiet() or not memory.roomy():              # alle Tabs zusammen belegen mehrere Hundert MB
            return
        if eps:
            if "eps_panel" not in w.__dict__:                   # zuerst die Karten, das Bild im nächsten Schritt
                self.silent(lambda: w.eps_panel)
            else:
                w.eps_drawn()
            self.input.last = time.monotonic() - PAUSE + BREAK
            return
        long = key == "dft" and self.ready == w.project_dir if tab is None else tab.STATE_KEY == "dft"
        if long and not self.quiet(max(PAUSE, LONG)):
            return
        if tab is not None:
            self.draw(tab)
            self.input.last = time.monotonic() - PAUSE + BREAK
            return
        if key == "dft" and self.read(key):
            return
        if key == "pub_page":
            w.pub_page                                          # noqa: B018 – baut sie an ihren Platz
        else:
            self.build(key)
        self.input.last = time.monotonic() - PAUSE + BREAK

    def read(self, key):
        """Rechnungen zuerst im Thread lesen; gebaut wird danach. -> True: läuft"""
        from elucida.core import orbitals as ORB
        from elucida.tabs import dft as DFT
        w, project = self.main, self.main.project_dir
        if self.ready == project:
            return False
        self.skip.add(key)                                      # bis gelesen ist
        state, stamps = copy.deepcopy(w.dft_state), {}

        class Reader(DFT.FileReader):
            def cache(self, k, fn):
                stamps.setdefault(k, _stamp(k))
                return super().cache(k, fn)
        r = Reader(w.extra_cache)

        def work(cancel):
            DFT.read_ahead(r, state, lambda *a, **k: cancel())

        def done(res):
            if not isinstance(res, Exception) and res is not ORB.Cancelled and w.project_dir == project:
                for k, v in r.got.items():
                    if stamps[k] == _stamp(k):                  # inzwischen geänderte Dateien liest der Tab selbst
                        w.extra_cache.setdefault(k, v)
                self.ready = project
                self.skip.discard(key)
                self.start()
        ORB.background(self, work, done)
        return True

    def draw(self, tab):
        """Erste Abbildung eines gebauten, verborgenen Tabs, wie beim Speichern der Vorschaubilder."""
        w = self.main
        keep, w._restoring = w._restoring, True                 # kein Rückgängig-Schritt
        try:
            self.silent(tab.ensure_rendered)
        except Exception as ex:                                 # noqa: BLE001 – gemeldet beim Öffnen des Tabs
            w.log_signal.emit(f"{tab.STATE_KEY}: {ex}")
        finally:
            w._restoring = keep

    def build(self, key):
        self.silent(lambda: self.main._build_tab(key), key)

    def silent(self, fn, key=None):
        """Ein Tab trägt beim Aufbau und beim ersten Zeichnen fehlende Vorgaben in seinen Zustand ein; das ist keine Änderung des
        Nutzers, also weder ein Schritt für „Rückgängig“ noch ungespeichert."""
        w = self.main
        before = w._snap()
        try:
            fn()
        except Exception as ex:                                 # noqa: BLE001 – gemeldet beim Öffnen des Tabs
            if key is None:
                raise
            self.skip.add(key)
            w.log_signal.emit(f"{key}: {ex}")
            return
        after = w._snap()
        if after == before:
            return
        a, b = json.loads(after), json.loads(before)
        new = [k for k in a if a[k] != b.get(k)]

        def same(snap):                                         # auch ältere Stände: sonst baute „Rückgängig“ den Tab neu auf
            d = json.loads(snap)
            hit = [k for k in new if d.get(k) == b.get(k)]
            return json.dumps(dict(d, **{k: a[k] for k in hit}), sort_keys=True, default=str) if hit else snap
        w._undo[:], w._redo[:] = map(same, w._undo), map(same, w._redo)
        if w._saved_snap:
            w._saved_snap = same(w._saved_snap)
