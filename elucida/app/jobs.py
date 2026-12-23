"""Große Dateien im Hintergrund (Fenster bleibt bedienbar): Lesen und Rechnen im eigenen Thread, unten eine Leiste mit
Fortschritt und „Abbrechen“. Der Thread rechnet nur (keine Qt-Objekte, kein Zustand); übernommen wird im Hauptthread, und
nur, wenn dieselbe Verbindung noch offen ist. Tabs dürfen inzwischen ersetzt sein: `done` holt sich den heutigen Tab."""
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QProgressBar

from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import orbitals as ORB

ON = False                      # schaltet `main_window.main()` ein; Selbsttest, Beispielprojekt und Werkzeuge rechnen sofort
BIG = 1_500_000                 # Bytes: ab hier lädt eine Datei im Hintergrund (darunter unter etwa 0,3 s)


class Job:
    """Ein Auftrag. Der Thread meldet nur Zahlen und Text (`step`), gelesen werden sie im Hauptthread."""

    def __init__(self, key, name, text, done, project, stopped):
        self.key, self.name, self.text, self.done, self.project, self.stopped = key, name, text, done, project, stopped
        self.part = None                                      # Anteil 0..1, None = unbekannt

    def run(self, work, cancel):
        def step(part=None, text=None):
            cancel()
            self.part = part
            if text:
                self.text = text
        step()
        return work(step)


class JobBar(QFrame):
    """Laufende Aufträge des Hauptfensters und ihre Leiste."""

    def __init__(self, main):
        super().__init__(main, objectName="jobBar")
        self.main, self.jobs = main, []
        lay = QHBoxLayout(self)
        lay.setContentsMargins(12, 4, 8, 4)
        lay.setSpacing(12)
        self.label = QLabel()
        self.bar = QProgressBar(objectName="jobProgress", textVisible=False)
        self.bar.setFixedSize(140, 6)
        self.stop = QLabel()
        self.stop.linkActivated.connect(lambda _: self.cancel())
        for w in (self.label, self.bar, self.stop):
            lay.addWidget(w)
        self.hide()
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.tick)
        self.wait = QTimer(self, singleShot=True, interval=400)      # kurze Aufträge blitzen nicht auf
        self.wait.timeout.connect(self.tick)

    # -- Aufträge ------------------------------------------------------------------------------
    def start(self, key, name, text, work, done, stopped=None):
        """work(step) im Hintergrund -> done(Ergebnis oder Exception) im Hauptthread; stopped(): abgebrochen.
        Derselbe Schlüssel läuft nur einmal. step(Anteil, Text) meldet und bricht ab, sobald niemand mehr wartet."""
        if self.find(key):
            return
        job = Job(key, name, text, done, self.main.project_dir, stopped)
        self.jobs.append(job)
        ORB.background(job, lambda cancel: job.run(work, cancel), lambda res: self.finish(job, res), pool="load")
        if not self.timer.isActive():
            self.timer.start()
            self.wait.start()

    def find(self, key):
        return next((j for j in self.jobs if j.key == key), None)

    def finish(self, job, res):
        if job not in self.jobs:
            return
        if self.main.project_dir != job.project:
            return self.tick()                                # Verbindung gewechselt: `tick` räumt auf und meldet
        if self.main_busy():                                  # Dialog, Export, Design-/Tabwechsel oder Ziehen: gleich danach
            QTimer.singleShot(150, self, lambda: self.finish(job, res))
            return
        self.jobs.remove(job)
        self.tick()
        job.done(res)

    def main_busy(self):
        m = self.main.__dict__
        return bool(QApplication.activeModalWidget() or QApplication.activePopupWidget() or QApplication.mouseButtons()
                    or m.get("_si_progress") or m.get("_demo_building") or m.get("_theme_busy") or m.get("_restoring"))

    def drop(self, jobs, quiet=False):
        for j in jobs:
            ORB.drop(j)
            self.jobs.remove(j)
            if j.stopped and not quiet:
                j.stopped()

    def cancel(self):
        """„Abbrechen“: alle Aufträge; ein laufender hört bei seiner nächsten Meldung auf, sein Ergebnis zählt nicht."""
        names = [j.name for j in self.jobs]
        self.drop(list(self.jobs))
        self.tick()
        if names:
            self.main.statusBar().showMessage(T("job_stopped", f=", ".join(dict.fromkeys(names))), 6000)

    # -- Leiste --------------------------------------------------------------------------------
    def tick(self):
        gone = [j for j in self.jobs if j.project != self.main.project_dir]
        if gone:
            files, name = [j.name for j in gone if j.key[0] == "load"], Path(gone[0].project or "").name
            self.drop(gone)
            if files:                                         # nie still verlieren: die Datei wurde nicht geladen
                self.main.notify(T("job_left", f=", ".join(dict.fromkeys(files)), c=name))
        if not self.jobs:
            self.timer.stop()
            self.wait.stop()
            if self.isVisible():
                self.hide()
                self.main._place_toast()
            return
        if self.wait.isActive():
            return
        j = self.jobs[0]
        more = len(self.jobs) - 1
        self.full = j.text + (T("job_more", n=more) if more else "")
        # Ohne bekannten Anteil kein Balken: ein laufender („unbestimmter“) zeichnet ständig neu, und der Thread
        # kommt kaum zum Zug (gemessen 2026-12-22: Basisprüfung 75 s statt 1,6 s)
        self.bar.setVisible(j.part is not None)
        self.bar.setValue(int(100 * (j.part or 0)))
        new = not self.isVisible()
        self.place()
        if new:
            self.show()
            self.raise_()
            self.main._place_toast()

    def place(self):
        """In der rechten Fußleiste anstelle der Bildunterschrift (verdeckt keine Abbildung), sonst unten in der Mitte."""
        self.stop.setText(f'<a href="stop" style="color:{STYLE.colors()["accent"]}; text-decoration:none">{T("cancel")}</a>')
        slot = self.main._toast_slot()
        room = (slot.width() if slot is not None else self.main.width() - 80)
        fixed = (0 if self.bar.isHidden() else self.bar.width()) + self.stop.sizeHint().width() + 60
        fm = self.label.fontMetrics()
        self.label.setText(fm.elidedText(self.full, Qt.ElideMiddle, max(60, room - fixed)))
        self.setToolTip(self.full)
        w, h = min(room, self.sizeHint().width()), self.sizeHint().height()
        if slot is not None:
            self.setGeometry(slot.x(), slot.y() + max(0, (slot.height() - h) // 2), w, h)
        else:
            self.setGeometry((self.main.width() - w) // 2, self.main.height() - h - 24, w, h)


SMALL_GRID = 400_000            # Gitterpunkte: darunter ist eine Isofläche sofort vorbereitet


def iso_now(main, owner, name, vol, want, calc, again, note):
    """Isowert, den die Vorschau jetzt zeigen kann: der gewünschte, wenn seine Fläche vorbereitet ist, sonst der zuletzt
    gezeigte dieses Orbitals oder None. Fehlendes rechnet der Hintergrund, danach again(); mehrere schnelle Änderungen: nur
    die letzte. owner: Schlüssel des Orbitals, want: Schlüssel des Wunschs, calc(): sein Isowert (nur Zahlen, eigener
    Thread), note(Text): Hinweis nach „Abbrechen“ oder einem Fehler."""
    c, bar = main.extra_cache, of(main)
    if bar is None or vol.data.size <= SMALL_GRID:
        return calc()
    val, stop, shown, key = ("isoval", owner, want), ("isostop", owner, want), ("isoshown", owner), ("iso", owner, want)
    iso = c.get(val)
    if iso is not None and ORB.surface_ready(vol, iso):
        bar.drop([j for j in bar.jobs if j.key[:2] == key[:2]], quiet=True)      # inzwischen überholt
        c[shown] = iso
        return iso
    if stop in c:
        note(c[stop])
    elif not bar.find(key):
        bar.drop([j for j in bar.jobs if j.key[:2] == key[:2]], quiet=True)

        def work(step):
            res = calc() if iso is None else iso
            ORB.prepare_surface(vol, res, step)
            return res

        def done(res):
            if isinstance(res, Exception):
                c[stop] = T("iso_failed", e=res)
            else:
                c[val] = res
            again()

        def stopped():
            c[stop] = T("iso_stopped")
            again()
        bar.start(key, name, T("job_iso", n=name), work, done, stopped)
    old = c.get(shown)
    return old if old is not None and ORB.surface_ready(vol, old) else None


def iso_again(main, owner):
    """Orbital neu gewählt: ein früherer Abbruch gilt nicht mehr."""
    for k in [k for k in main.extra_cache if isinstance(k, tuple) and k[:2] == ("isostop", owner)]:
        main.extra_cache.pop(k)


def of(main):
    """Leiste des Hauptfensters, wenn im Hintergrund gearbeitet wird, sonst None (Selbsttest; Reaktionspfad und Vergleich
    zeigen dieselben Tabs ohne Hauptfenster und rechnen sofort)."""
    return main.__dict__.get("job_bar") if ON and hasattr(main, "__dict__") else None
