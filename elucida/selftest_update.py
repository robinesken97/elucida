"""elucida/selftest_update.py - Update der gebauten App an sich selbst (`--selftest-update PAKET VERSION`, aufgerufen von
`tools/check_update.py` im Build). Läuft durch denselben Ablauf wie der Knopf „Aktualisieren“; ersetzt sind nur das Laden (das Paket liegt
schon da) und die Antworten auf die Fragen. Ob der Austausch gelang, prüft das Werkzeug von außen: diese App ist dann beendet."""
from __future__ import annotations

import hashlib
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from elucida.app import update as UPD


def args(argv):
    """Nimmt den Schalter samt Angaben aus `argv` (sonst öffnete die App das Paket) -> (Paket, Version) oder None"""
    if "--selftest-update" not in argv:
        return None
    i = argv.index("--selftest-update")
    got = argv[i + 1:i + 3]
    del argv[i:i + 3]
    return got if len(got) == 2 else sys.exit("--selftest-update PACKAGE VERSION")


def run(w, package, version):
    p, f = Path(package).resolve(), w.updates
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while data := fh.read(1 << 20):
            h.update(data)
    info = {"version": version, "url": UPD.RELEASES_URL, "assets": [{
        "name": p.name, "digest": "sha256:" + h.hexdigest(), "size": p.stat().st_size,
        "browser_download_url": f"https://github.com/{UPD.REPO}/releases/download/v{version}/{p.name}"}]}

    def stop(what):
        print("selftest-update:", ascii(str(what)), file=sys.stderr or sys.__stdout__, flush=True) if sys.stderr else None
        w.updates.data_dir.joinpath("update.log").open("a", encoding="utf-8").write(f"refused {what!r}\n")
        QApplication.exit(3)
    w.check_updates = lambda **_kw: None                      # keine Frage dazwischen
    f.fetch = lambda _asset, stage, _job: Path(shutil.copy2(p, Path(stage) / p.name))
    f.ask = lambda *_a, **_kw: True
    f.failed = lambda err, _info: stop(repr(err) + " " + str(getattr(err, "key", "")))
    f.warn = stop
    QTimer.singleShot(1500, lambda: f.start(info))