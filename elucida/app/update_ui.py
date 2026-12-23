"""elucida/app/update_ui.py - Oberfläche des Updaters: Meldung mit Änderungen, Laden mit „Abbrechen“, „Neu starten“ (Logik: `updater.py`).

Geht der Austausch hier nicht (Quelltext, keine Schreibrechte, fremde Dateien im Ordner …), bleibt es beim Link zur Release-Seite und
die Meldung nennt den Grund. Nie während eines Exports oder laufender Hintergrundarbeit, vorher wird gespeichert."""
from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QMessageBox, QProgressDialog

from elucida import APP_VERSION
from elucida.app import updater as U
from elucida.app.i18n import T


class UpdateFlow(QObject):
    """Ein Update je Fenster: `offer` (geht es?), `start` (laden), `restart` (speichern, Helfer, beenden)."""
    KEEP_MS = 60_000                                             # so lange läuft die neue Version, bevor die alte entfernt wird

    def __init__(self, main, data_dir):
        super().__init__(main)
        self.main, self.data_dir = main, data_dir
        self.job, self.dlg, self.ready = None, None, None       # ready: fertig entpackt, wartet auf den Neustart
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self._poll)

    # -- Fragen, die der Selbsttest ersetzt ------------------------------------------------------------------
    def find_target(self):
        return U.find_target()

    def ask(self, text, yes, icon=QMessageBox.Information):
        box = QMessageBox(icon, T("upd_title"), text, parent=self.main)
        b = box.addButton(yes, QMessageBox.AcceptRole)
        box.addButton(T("upd_later"), QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is b

    def warn(self, text):
        QMessageBox.warning(self.main, T("upd_title"), text)

    # -- Ablauf ---------------------------------------------------------------------------------------------
    def busy(self):
        """Export, SI, Beispielaufbau, Hintergrundarbeit oder ein offenes Fenster: jetzt nichts anzeigen und nicht beenden."""
        m = self.main
        return bool(m.__dict__.get("_si_progress") or m.__dict__.get("_demo_building") or m.job_bar.jobs or QApplication.overrideCursor()
                    or any(t.isRunning() for t in list(m._tasks)) or QApplication.activeModalWidget() is not None)

    def offer(self, info):
        """-> (Ziel, Paket) oder `U.Refused`"""
        target = self.find_target()
        asset = U.pick_asset(info.get("assets"), target["kind"])
        U.free_space(target, asset)
        return target, asset

    def start(self, info):
        """Paket laden und entpacken (Thread), Fortschritt mit „Abbrechen“; danach die Frage nach dem Neustart."""
        if self.job is not None:
            return
        if self.ready is not None and self.ready["version"] == info["version"]:
            return self.ask_restart()
        self.drop()
        try:
            target, asset = self.offer(info)
            U.clean_stages(target)
            stage = U.new_stage(target)
        except (U.Refused, OSError) as e:
            return self.failed(e, info)
        job = self.job = {"info": info, "target": target, "stage": stage, "n": 0, "size": asset["size"], "cancel": False, "step": "load"}

        def work():
            try:
                p = self.fetch(asset, stage, job)
                job["step"] = "unpack"
                new = U.unpack(p, stage, target["kind"])
                if target["kind"] != "appimage":
                    p.unlink(missing_ok=True)
                if job["cancel"]:
                    raise U.Cancelled
                job["new"] = new
            except BaseException as e:                         # alles an die Oberfläche, der Thread endet still
                job["err"] = e
                U.drop_stage(stage)
            job["done"] = True
        dlg = self.dlg = QProgressDialog(T("upd_loading", v=info["version"]), T("cancel"), 0, 100, self.main)
        dlg.setWindowTitle(T("upd_title"))
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setAutoClose(False)
        dlg.setAutoReset(False)
        dlg.canceled.connect(lambda: job.update(cancel=True))
        dlg.show()
        threading.Thread(target=work, daemon=True).start()
        self.timer.start()

    def fetch(self, asset, stage, job):
        return U.download(asset, stage, APP_VERSION, lambda n, _m: job.update(n=n), lambda: job["cancel"])

    def _poll(self):
        job, dlg = self.job, self.dlg
        if dlg.wasCanceled():
            job["cancel"] = True
        if not job.get("done"):
            if not job["cancel"]:
                mb = 1024 * 1024
                dlg.setLabelText(T("upd_unpacking") if job["step"] == "unpack" else
                                 T("upd_loading", v=job["info"]["version"]) + f"\n{job['n'] // mb} / {job['size'] // mb} MB")
                dlg.setValue(min(99, 100 * job["n"] // job["size"]))
            return
        self.timer.stop()
        self.job = self.dlg = None
        dlg.blockSignals(True)                                 # Schließen meldet sonst „abgebrochen“
        dlg.close()
        dlg.deleteLater()
        if job["cancel"] and "new" in job:                     # im letzten Augenblick abgebrochen
            return U.drop_stage(job["stage"])
        if "err" in job:
            return None if isinstance(job["err"], U.Cancelled) else self.failed(job["err"], job["info"])
        self.ready = {"version": job["info"]["version"], "target": job["target"], "stage": job["stage"], "new": job["new"], "info": job["info"]}
        self.ask_restart()

    def failed(self, err, info):
        why = reason(err)
        self.main.log_signal.emit(f"  update: {type(err).__name__}: {err}")
        if self.ask(T("upd_install_failed", why=why), T("upd_open"), QMessageBox.Warning):
            QDesktopServices.openUrl(QUrl(info["url"]))

    def ask_restart(self):
        if self.ask(T("upd_ready", v=self.ready["version"]), T("upd_restart")):
            self.restart()

    def restart(self):
        """Speichern, Helfer starten, beenden. Bleibt das Fenster offen, wird der Helfer abgebrochen und nichts ist geändert."""
        r, m = self.ready, self.main
        if self.busy():
            return self.warn(T("upd_busy"))
        if (m.project_dir or m.publication_dir) and m.save_project() is False or not m.maybe_save():
            return self.warn(T("upd_not_saved"))
        try:
            h = U.start_helper(r["target"], r["new"], r["stage"], r["version"], APP_VERSION, self.data_dir)
        except (U.Refused, OSError) as e:
            return self.failed(e, r["info"])
        self.ready = None                                      # ab jetzt räumt der Helfer auf
        if not m.close():
            h.cancel()
            self.ready = r
            return self.warn(T("upd_not_saved"))
        QApplication.quit()

    def drop(self):
        """Fertig geladenes, nicht benutztes Update löschen (Fenster geht zu, andere Version)."""
        if self.job is not None:
            self.job["cancel"] = True
        if self.ready is not None:
            U.drop_stage(self.ready["stage"])
            self.ready = None

    def report_started(self):
        """Erster Durchlauf der Ereignisschleife: Dem Helfer melden, dass die App läuft, und sagen, was geschehen ist."""
        got = U.confirm_started(self.data_dir, APP_VERSION)
        if got is not None and got["ok"]:
            U.note_backup(self.data_dir, got["backup"])
        if got is None or got["ok"]:                            # erst löschen, wenn die neue Version eine Minute lang läuft
            QTimer.singleShot(self.KEEP_MS, self, self.drop_backup)
        if got is None:
            return
        if got["ok"]:
            self.main.notify(T("upd_done", v=got["version"]), ms=0)
        else:
            self.main.notify(T("upd_rolled_back", v=got["version"], cur=APP_VERSION), ms=0)

    def drop_backup(self):
        """Alte Version entfernen (Nutzerwunsch: ersetzen), im Hintergrund: viele Dateien."""
        try:
            target = self.find_target()
        except U.Refused:
            return
        threading.Thread(target=U.drop_backup, args=(target, self.data_dir), daemon=True).start()


def reason(err):
    """Satz zum Grund, warum das Update nicht installiert wird."""
    return T("updr_" + err.key, **err.kw) if isinstance(err, U.Refused) else T("updr_error", err=f"{type(err).__name__}: {err}")
