"""Lange Exporte („Alles exportieren“, SI, Gesamt-SI, ein Tab mit 3D-Bildern): Fortschritt je Schritt, „Abbrechen“, und abgelegt
wird erst am Ende. Gezeichnet wird weiter im Hauptthread (matplotlib); das Fenster zeichnet sich zwischen den Schritten neu, der
modale Dialog lässt dabei nur sich selbst bedienen. Nach einem Abbruch liegen alle bisherigen Dateien unverändert da."""
import contextlib
import shutil
import time
from pathlib import Path

import matplotlib
from PySide6.QtCore import QEventLoop, Qt
from PySide6.QtWidgets import QApplication, QProgressDialog, QPushButton

from elucida.app import project as PRJ
from elucida.app.i18n import T
from elucida.core import progress
from elucida.core.progress import Cancelled

__all__ = ["Cancelled", "running", "Placing"]
PULSE = 0.08                    # s: so oft höchstens wird zwischen den Schritten gezeichnet


class Run:
    """Ein laufender Export. `step(Text)` beginnt einen Schritt, `progress.tick()` in den Exporten hält das Fenster lebendig."""

    def __init__(self, main, title, steps, cancel=True):
        self.main, self.n, self.i, self.last = main, max(1, steps), -1, 0.0
        self.stopped, self.inside = False, False
        self.prefix = ""                                      # Gesamt-SI: „Verbindung …“, davor jeder Teil (ohne eigenen Schritt)
        d = self.dialog = QProgressDialog(title, T("cancel"), 0, self.n if steps > 1 else 0, main)      # ein Schritt: laufender Balken
        d.setWindowTitle(title)
        d.setWindowModality(Qt.WindowModal)
        d.setMinimumDuration(400 if steps > 1 else 900)       # kurze Exporte blitzen nicht auf
        if not cancel:
            d.setCancelButton(None)
        d.setAutoClose(False)
        d.setAutoReset(False)
        d.setMinimumWidth(380)
        for b in d.findChildren(QPushButton):
            b.setAutoDefault(False)                           # „Abbrechen“ ist nicht der Hauptknopf; Esc geht weiter
            b.setDefault(False)
        d.setValue(0)

    def step(self, text, weight=1):
        self.i = min(self.i + weight, self.n - 1)
        self.dialog.setLabelText(text)
        self.dialog.setValue(self.i)
        self.pulse(True)

    def pulse(self, now=False):
        if self.inside:                                       # aus einem Ereignis heraus, das gerade hier bearbeitet wird
            return
        t = time.monotonic()
        if not now and t - self.last < PULSE:
            return
        kept = dict(matplotlib.rcParams)                      # was dabei sonst zeichnet, lässt die Schriften der Datei in Ruhe
        # erst der gezeigte Dialog sperrt das Fenster; bis dahin bleiben Klicks liegen und gelten danach
        self.inside = True
        try:
            QApplication.processEvents(QEventLoop.AllEvents if self.dialog.isVisible() else QEventLoop.ExcludeUserInputEvents)
        finally:
            self.inside = False
        if kept != matplotlib.rcParams:
            dict.update(matplotlib.rcParams, kept)
        self.last = time.monotonic()
        if self.dialog.wasCanceled() and not self.stopped:
            self.stopped = True                               # nur einmal: das Aufräumen danach läuft durch
            raise Cancelled

    def close(self):
        self.dialog.close()
        self.dialog.deleteLater()


@contextlib.contextmanager
def running(main, title, steps, cancel=True):
    """-> Run; läuft schon einer (SI innerhalb der Gesamt-SI), gilt er weiter. `Cancelled` geht an den Aufrufer."""
    run = main.__dict__.get("_export_run")
    if run is not None:
        yield run
        return
    run = main.__dict__["_export_run"] = Run(main, title, steps, cancel)
    old = progress.install(run.pulse)
    try:
        yield run
    finally:
        progress.install(old)
        main.__dict__.pop("_export_run", None)
        run.close()


def put(f, dst):
    """Fertige Datei an ihren Platz, auch auf ein anderes Laufwerk; eine Word-Datei mit ihren Zeichnungen."""
    from elucida import replace_file
    from elucida.formats import ole
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        replace_file(f, dst)
    except PermissionError:
        raise
    except OSError:
        tmp = dst.with_name(dst.name + ".tmp")
        shutil.copyfile(f, tmp)
        replace_file(tmp, dst)
    if dst.suffix.lower() == ".docx":
        if not ole.editable_directory(f).is_dir():
            ole._drop_own(ole.editable_directory(dst))        # nur unsere alten Zeichnungen, Eigenes im Ordner bleibt
        ole.copy_editable_companions(f, dst)


class Placing:
    """Exporte mehrerer Tabs zurückhalten: solange er gilt, zeigt `PRJ.export_dir` der Verbindung in einen Zwischenordner mit
    denselben drei Ordnern; `commit` legt alles zusammen ab. `later`: was erst danach geschehen darf (überholte Dateien in den
    Papierkorb)."""

    def __init__(self, project_dir):
        self.project = Path(project_dir)
        self.dir, self.tasks = PRJ.staging(project_dir, "together"), []
        PRJ.redirect(self.project, self.dir)

    def real(self, f):
        """Zielpfad einer Datei des Zwischenordners (andere unverändert)."""
        f = Path(f)
        return self.project / f.relative_to(self.dir) if f.is_relative_to(self.dir) else f

    def later(self, key, fn):
        self.tasks.append((key, fn))

    def commit(self, groups, locked):
        """groups: {Tab: Dateien}; je Tab alles oder nichts, locked(Tab, OSError) meldet offene Zieldateien. Dateien ohne Tab
        (Zusatzdateien, die keine Meldung nennt) kommen mit. -> Zeilen der Aufgaben der abgelegten Tabs"""
        PRJ.redirect(self.project, None)
        bad, done = set(), set()
        for key, files in groups.items():
            try:
                files = [f for f in dict.fromkeys(map(Path, files)) if f.is_file() and f.is_relative_to(self.dir)]
                PRJ.check_targets(self.real(f) for f in files)
                for f in files:
                    put(f, self.real(f))
            except OSError as ex:                             # auch kurz gesperrt (Virenscanner): die übrigen Tabs liegen trotzdem
                bad.add(key)
                locked(key, ex)
            done.update(files)
        for f in sorted(p for p in self.dir.rglob("*") if p.is_file() and p not in done):
            if f.parent.name.endswith("_structures"):         # kam mit seiner Word-Datei (`put`)
                continue
            try:
                put(f, self.real(f))
            except OSError as ex:
                locked(None, ex)
        self.drop()
        return [x for key, fn in self.tasks if key not in bad for x in fn()]

    def drop(self):
        PRJ.redirect(self.project, None)
        shutil.rmtree(self.dir, ignore_errors=True)
