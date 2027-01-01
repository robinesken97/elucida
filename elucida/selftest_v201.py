"""elucida/selftest_v201.py - Selbsttest-Gruppe „v201“: Nachkommastellen der NMR-Zeile, Themenleiste mit nur einem Thema, Fade-Rate
der H-Zelle, Updater. Erfundene Daten, eigenes Fenster mit der neuen Oberfläche. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import sys
from pathlib import Path

from elucida.app.i18n import T
from elucida.selftest_exports import Bench, pump, until
from elucida.selftest_u3 import shown


def nmr_digits(report):
    from elucida.tabs import nmr as NMR
    f = NMR.printed_shifts
    assert f(["141.25", "128.44", "128.36", "77.16", "20.05"]) == ["141.3", "128.44", "128.36", "77.2", "20.1"]
    assert f(["141.20", "141.2", "30"]) == ["141.2", "141.2", "30"]              # gleiche Signale bleiben gleich, nichts ergänzt
    assert f(["−113.25", "-62.34 – -62.31", "0.04", "-0.04"]) == ["−113.3", "-62.34 – -62.31", "0.04", "-0.04"]
    assert f(["30.05 – 29.81", "2.675"]) == ["30.1 – 29.8", "2.7"] and f(["12.3456", "12.3412"]) == ["12.35", "12.34"]
    assert f(["ca. 12.34 br"]) == ["ca. 12.34 br"]                               # nicht als Zahl gelesen: unverändert
    b = NMR.parse_mnova("13C NMR (126 MHz, CDCl3) δ 161.45 (d, J = 247.35 Hz, 2C), 77.16, 20.05 (CH3).")[0]
    text, html = NMR.nmr_line(b, {"13C|20.05": "Me"}, 1)
    assert "126 MHz" in text and "161.5 (d, J = 247.35 Hz, 2C), 77.2, 20.1 (Me)" in text and "247.35" in html, text
    assert "161.45" in NMR.nmr_line(b)[0]
    h = NMR.parse_mnova("1H NMR (500 MHz, CDCl3) δ 7.26 (s, 1H).")[0]
    assert "7.26" in NMR.nmr_line(h, digits=1)[0]
    report.append("NMR line: shifts of all nuclei but 1H with one decimal in the SI, J, frequency and nuclei untouched: OK")


def nmr_digits_tab(bench, report):
    w = bench.win
    w.settings.setValue("ui/nmr_web", True)                    # Vorgabe der App; im Selbsttest entscheidet die Einstellung
    w.build_ui()
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("nmr")
    pump(0.5)
    t = w.nmr_tab
    src = "1H NMR (500 MHz, CDCl3) δ 7.26 (s, 1H).\n19F NMR (471 MHz, CDCl3) δ −62.35, −113.24."
    t.st["text"] = src
    t.st.pop("si_digits", None)
    t.changed()
    pump(0.2)
    t.right_tabs.setCurrentWidget(t.page_si)
    t._sync_si()
    line = dict(t.nmr_lines_by_nucleus())["19F"][0]
    assert "−62.4, −113.2" in line and t.st["text"] == src, line
    assert not t.row_digits.isHidden() and t.seg_digits.current == 0
    word = str(w.si_compound_parts(["char", "nmr"])[1])
    assert "−62.4, −113.2" in word and "−113.24" not in word, word[:400]
    t.seg_digits.set_current(1)
    pump(0.2)
    assert "−62.35, −113.24" in dict(t.nmr_lines_by_nucleus())["19F"][0] and t.st["si_digits"] == "source"
    assert "−113.24" in str(w.si_compound_parts(["char", "nmr"])[1])
    w.undo()
    pump(0.3)
    t = w.nmr_tab
    assert t.si_digits() == 1 and t.st["text"] == src
    report.append("NMR tab: decimals in the SI as a choice, text unchanged, undo: OK")


def lone_topic(bench, report):
    """Jede Seite jedes Tabs: nie eine Leiste mit nur einem Thema; dort stehen die Befehle in der Karte, und zu heißt nicht weg."""
    from elucida.tabs.panel_tab import PanelTab
    w, found, pages = bench.win, [], 0
    assert w.open_project(bench.prj, ask=False, recent=False)
    for key in ("eps", "overlay", "uvkin", "fluo", "cv", "sec", "hcell", "epr", "xray", "dft", "ir_ea", "hrms", "nmr", "hplc"):
        try:
            t = w.eps_panel if key == "eps" else getattr(w, w._tab_spec(key)[0])
        except (KeyError, AttributeError, TypeError):
            continue
        if not isinstance(t, PanelTab):
            continue
        w.show_tab(key)
        pump(0.3)
        for i, text in enumerate(list(t.seg_page.items)):       # alle Seiten, auch ohne eigene Themen (Ergebnisse, SI-Text)
            t.seg_page.set_current(i)
            pump(0.15)
            page = t._page if t._page != "rest" else text
            t.sync_panel()
            pages += 1
            n = [k for k, b in t.dock.buttons.items() if not b.isHidden() and not b.icon_only]
            assert t.stage.foot.isHidden() or len(n) > 1, (key, page, n)
            assert (t.lone is not None) == (len(n) == 1 and not t.stage.empty), (key, page, n, t.lone)
            if t.lone is None:
                assert t.btn_card.isHidden() and t.card.tail.isHidden(), (key, page)
                continue
            found.append(f"{key}/{page}".encode("cp1252", "replace").decode("cp1252"))
            assert t.btn_card.isVisible() or t.card.topic is t.topics[t.lone], (key, page)
            lone = t.lone
            t.show_topic(lone)
            pump(0.05)
            want = [a.text() for a in t._more_menu().actions() if not a.isSeparator()]
            assert t.card.isVisible() and t.btn_card.isHidden() and [b.text() for b in t.card.tail.buttons] == want, (key, page)
            t.card.close_.click()
            pump(0.05)
            assert t.card.topic is None and t.btn_card.isVisible() and t.btn_card.accessibleName(), (key, page)
            t.btn_card.click()
            pump(0.05)
            assert t.card.topic is t.topics[lone] and t.btn_card.isHidden(), (key, page)
        t.go_page("")
    assert "dft/nbo" in found, found
    from PySide6.QtWidgets import QMenu
    t = w.dft_tab
    w.show_tab("dft")
    t.go_page("nbo")
    pump(0.2)
    b = next(b for b in t.card.tail.buttons if b.text() == T("btn_reset"))
    b.click()
    pump(0.1)
    menus = [m for m in t.findChildren(QMenu) if m.isVisible()]
    assert len(menus) == 1 and T("btn_reset_defaults") in [a.text() for a in menus[0].actions()], menus
    menus[0].close()
    pump(0.1)
    r = t.nbo.host.rect()                                       # Zeichenfläche: Canvas-Farbe bis zum Rand
    img = t.nbo.host.grab().toImage()
    k = img.devicePixelRatio()
    cols = {img.pixelColor(int(x * k), int(r.height() / 2 * k)).name() for x in (3, r.width() - 4)}
    from elucida.app import canvas_theme as CANVAS
    assert cols == {"#000000" if CANVAS._dark else "#ffffff"}, cols
    report.append(f"Pages with a single topic: no bar, commands in the card, way back when closed ({pages} pages, "
                  f"{', '.join(found)}): OK")


def fade_rate(report):
    """Bekannte Raten zurück, Standardfehler gegen numpy.polyfit (Kovarianz) und die numerische Ableitung."""
    from types import SimpleNamespace

    import numpy as np

    from elucida.core import fade as FADE

    def linregress(x, y):
        (b, a), cov = np.polyfit(x, y, 1, cov=True)
        return SimpleNamespace(slope=b, intercept=a, stderr=cov[0, 0] ** 0.5, rvalue=np.corrcoef(x, y)[0, 1])
    n = np.arange(1, 13)
    end = 7200.0 * n + 300.0                                    # 12 Zyklen je Tag
    q = 2.0 * (1 - 0.004 * (n - 1))
    pts = [(int(a), float(b), float(c)) for a, b, c in zip(n, q, end)]
    f = FADE.fit(pts, "lin")
    assert abs(f["cycle"]["loss"] - 0.4) < 1e-9 and abs(f["day"]["loss"] - 4.8) < 1e-8 and f["cycle"]["r2"] > 1 - 1e-9, f
    f = FADE.fit(pts, "lin", 5)                                  # Bezug: Fitwert am ersten gefitteten Zyklus (8)
    assert f["cycles"] == [8, 9, 10, 11, 12] and abs(f["cycle"]["loss"] - 100 * 0.008 / (2.0 * (1 - 0.028))) < 1e-9, f
    e = FADE.fit([(int(a), 2.0 * 0.995 ** a, float(t)) for a, t in zip(n, end)], "exp")
    assert abs(e["cycle"]["loss"] - 0.5) < 1e-9 and abs(e["day"]["loss"] - 100 * (1 - 0.995 ** 12)) < 1e-8, e
    noisy = q + 0.004 * np.array([1, -1, 0.5, 2, -1.5, 0, 1, -2, 0.7, -0.3, 1.1, -0.9])
    got = FADE.fit([(int(a), float(b), float(c)) for a, b, c in zip(n, noisy, end)], "lin")
    for key, x in (("cycle", n), ("day", end / 86400)):
        ref = linregress(x, noisy)
        q0 = ref.intercept + ref.slope * x[0]
        assert np.allclose([got[key]["loss"], got[key]["se"], got[key]["r2"]],
                           [-100 * ref.slope / q0, 100 * ref.stderr / q0, ref.rvalue ** 2], rtol=1e-7), key
    ex, ref = FADE.fit([(int(a), float(b), None) for a, b in zip(n, noisy)], "exp"), linregress(n, np.log(noisy))
    h = 1e-6
    d = (100 * (1 - np.exp(ref.slope + h)) - 100 * (1 - np.exp(ref.slope - h))) / (2 * h)
    assert ex["no_time"] and ex["day"] is None and abs(ex["cycle"]["se"] - abs(d) * ref.stderr) < 1e-7, ex
    assert FADE.fit(pts[:2], "lin")["why"] == "few" and FADE.fit(pts[:3] + [(4, 0.0, 9e9)], "exp")["why"] == "zero"
    assert FADE.fit([(a, 1.0, None) for a in (1, 2, 3)], "lin")["cycle"]["r2"] is None
    report.append("Fade rate: linear and exponential fit return the known loss per cycle and day, errors as numpy.polyfit: OK")


def fade_tab(bench, report):
    import csv

    from elucida.core import fade as FADE
    from elucida.tabs import hcell as HC
    t, w = shown(bench, "hcell", "S3"), bench.win
    e = t._results[0]
    pts = HC.fade_points(e[2], e[1]["halves"], e[3])
    assert t.st.get("fade") in (None, "") and "or fitting was applied" in t.methods_text() and t.tbl_sum.isColumnHidden(11)
    assert len(pts) > 3 and not {*HC.left_out(e[3])} & {p[0] for p in pts} and all(p[2] for p in pts), pts
    t.show_topic("cycles")
    t.seg_fade.set_current(1)
    t.sel_fade.picked.emit("all")
    t.sw_fade.setChecked(True)
    uid = e[0]["uid"]                                           # gerechnet wird verzögert beim Zeichnen: darauf warten, nicht auf eine Zeit
    fit = lambda: t._fade.get(uid) or {"cycles": [], "model": ""}   # noqa: E731
    assert until(lambda: fit()["cycles"] == [p[0] for p in pts] and any(c.get("ls") == "--" for c in t.F.curves)), t._fade
    f, want = t._fade[uid], FADE.fit(pts, "lin")
    assert f["cycles"] == [p[0] for p in pts] and f["cycle"] == want["cycle"] and f["day"] == want["day"]
    text, loss = t.methods_text(), HC.loss_text(f["cycle"])
    assert f"{loss})% per cycle" in text and "first fitted cycle" in text and "No smoothing was applied" in text and "Elucida" not in text, text
    assert t.tbl_sum.item(0, 11).text() == loss and not t.tbl_sum.isColumnHidden(11) and loss in t._fade_note(), loss
    assert "Dashed line" in t.si_caption("X") and any(c.get("ls") == "--" for c in t.F.curves)
    w.grab().save(str(bench.out / "fade.png"))
    base = bench.out / "fade"
    base.mkdir()
    t.export_to(base / "X")
    with open(base / "X_fade.csv", encoding="utf-8-sig", newline="") as fh:
        row = next(csv.DictReader(fh))
    assert abs(float(row["capacity loss [%]"]) - f["cycle"]["loss"]) < 1e-6, row
    t.seg_fade.set_current(2)
    assert until(lambda: fit()["model"] == "exp"), t._fade
    assert "1 − exp(slope)" in t.methods_text()
    t.sel_fade.picked.emit("last")
    t.num_fade.edited.emit(3.0)
    assert until(lambda: len(fit()["cycles"]) == 3), t._fade
    assert "the last 3 evaluated cycles" in t.methods_text(), t.methods_text()
    t.seg_fade.set_current(0)
    assert until(lambda: not t._fade), t._fade
    assert "or fitting was applied" in t.methods_text()
    report.append("H-Cell tab: capacity loss the same in card, table, CSV and methods text, line and caption on request: OK")


def _refused(fn, *a, **kw):
    from elucida.app import updater as U
    try:
        fn(*a, **kw)
    except U.Refused as e:
        return e.key
    raise AssertionError(f"nicht abgelehnt: {fn.__name__} {a}")


def updater_download(report, out):
    """Paketwahl, Adressen, Laden vom Testserver (Fortschritt, Abbruch, Prüfsumme), sicheres Entpacken."""
    import hashlib
    import io
    import shutil
    import tarfile
    import threading
    import urllib.request
    import zipfile
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    from elucida.app import update as UPD
    from elucida.app import updater as U
    base = f"https://github.com/{UPD.REPO}/releases/download/v9.0.0/"
    digest = "sha256:" + "a" * 64

    def asset(name, **kw):
        return dict({"name": name, "digest": digest, "size": 10, "browser_download_url": base + name}, **kw)
    al = [asset("Elucida-linux-x64.AppImage"), asset("Elucida-linux-x64.tar.gz"), asset("Elucida-windows-x64.zip")]
    assert U.pick_asset(al, "appimage", "linux-x64")["name"].endswith(".AppImage") and U.pick_asset(al, "folder", "linux-x64")["name"].endswith(".tar.gz")
    assert U.pick_asset(al, "windows", "windows-x64")["sha256"] == "a" * 64
    assert _refused(U.pick_asset, al, "macos", "macos-arm64") == "no_asset"
    for bad in (None, "", "md5:" + "a" * 32, "sha256:" + "a" * 63, "a" * 64):
        assert _refused(U.pick_asset, [asset("Elucida-windows-x64.zip", digest=bad)], "windows", "windows-x64") == "no_digest", bad
    for bad in (base.replace("https", "http"), base.replace("github.com", "github.com.example.org"), base.replace("github.com", "x@github.com"),
                "https://github.com/other/elucida/releases/download/v9/", base + "../../../../other/", "file:///C:/"):
        assert _refused(U.check_url, bad + "a.zip") == "url", bad

    body = b"Elucida" * 100000

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/umleitung":
                self.send_response(302)
                self.send_header("Location", "/paket.zip")
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body[:1000] if self.path == "/kurz.zip" else body)

        def log_message(self, *_a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    d = Path(out) / "updater"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    try:
        url = f"http://127.0.0.1:{srv.server_port}/"
        a = {"name": "paket.zip", "url": url + "paket.zip", "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}
        test = dict(check=lambda u: u, opener=urllib.request.build_opener(urllib.request.ProxyHandler({})))
        seen = []
        assert _refused(U.download, a, d, "1") == "url"                          # http ohne Testschalter nie
        p = U.download(a, d, "1", lambda n, m: seen.append((n, m)), **test)
        assert p.read_bytes() == body and seen[-1] == (len(body), len(body)) and len(seen) > 1
        p.unlink()
        assert _refused(U.download, dict(a, sha256="0" * 64), d, "1", **test) == "checksum"
        assert _refused(U.download, dict(a, url=url + "kurz.zip"), d, "1", **test) == "checksum"
        assert _refused(U.download, dict(a, size=1000), d, "1", **test) == "checksum"
        strict = urllib.request.build_opener(urllib.request.ProxyHandler({}), U._Redirects)
        assert _refused(U.download, dict(a, url=url + "umleitung"), d, "1", check=lambda u: u, opener=strict) == "url"
        try:
            U.download(a, d, "1", cancelled=lambda: True, **test)
            raise AssertionError("nicht abgebrochen")
        except U.Cancelled:
            pass
        assert not list(d.iterdir()), list(d.iterdir())
    finally:
        srv.shutdown()
        srv.server_close()

    def zipped(name, entries, links=()):
        with zipfile.ZipFile(d / name, "w") as z:
            for n in entries:
                z.writestr(n, "x")
            for n, to in links:
                i = zipfile.ZipInfo(n)
                i.external_attr = 0o120777 << 16
                z.writestr(i, to)
        return d / name
    good = ["Elucida/Elucida.exe", "Elucida/_internal/a/b.txt"]
    (d / "gut").mkdir()
    new = U.unpack(zipped("gut.zip", good), d / "gut", "windows")
    assert new == d / "gut" / "Elucida" and (new / "_internal" / "a" / "b.txt").read_text() == "x"
    for k, bad in enumerate((["../weg.txt"], ["Elucida/../../weg.txt"], ["/weg.txt"], ["C:/weg.txt"], ["Anderes/x.txt"], ["Elucida/a:b"])):
        (d / f"b{k}").mkdir()
        assert _refused(U.unpack, zipped(f"b{k}.zip", good + bad), d / f"b{k}", "windows") == "archive", bad
        assert not list((d / f"b{k}").iterdir()), bad
    assert _refused(U.unpack, zipped("ohne.zip", ["Elucida/x.txt"]), d / "b0", "windows") == "archive"
    mac = ["Elucida.app/Contents/MacOS/Elucida"]

    def ditto(cmd, check):                                       # nur Attrappe: `ditto` gibt es hier nicht
        with zipfile.ZipFile(cmd[3]) as z:
            z.extractall(cmd[4])
    (d / "mac").mkdir()
    ok = zipped("mac.zip", mac, [("Elucida.app/Contents/Frameworks/Q", "Versions/A/Q")])
    assert U.unpack(ok, d / "mac", "macos", run=ditto).name == "Elucida.app"
    for k, to in enumerate(("/etc/passwd", "../../../weg", "../../..")):
        assert _refused(U.unpack, zipped(f"m{k}.zip", mac, [("Elucida.app/Contents/l", to)]), d / "mac", "macos", run=ditto) == "archive", to

    def tarred(name, extra=None):
        with tarfile.open(d / name, "w:gz") as t:
            for n, mode in (("Elucida/Elucida", 0o755), ("Elucida/_internal/a.txt", 0o644)):
                i = tarfile.TarInfo(n)
                i.size, i.mode = 1, mode
                t.addfile(i, io.BytesIO(b"x"))
            if extra:
                i = tarfile.TarInfo(extra[0])
                i.type, i.linkname = (tarfile.SYMTYPE, extra[1]) if extra[1] else (tarfile.REGTYPE, "")
                t.addfile(i)
        return d / name
    (d / "tar").mkdir()
    new = U.unpack(tarred("gut.tar.gz"), d / "tar", "folder")
    assert (new / "Elucida").is_file() and (sys.platform.startswith("win") or (new / "Elucida").stat().st_mode & 0o100)
    for k, bad in enumerate((("../weg", ""), ("Elucida/l", "/etc"), ("Elucida/l", "../../weg"))):
        assert _refused(U.unpack, tarred(f"t{k}.tar.gz", bad), d / "b1", "folder") == "archive", bad

    app = d / "Programme" / "Elucida"                            # wo läuft die App, darf sie sich ersetzen?
    (app / "_internal").mkdir(parents=True)
    (app / "Elucida.exe").write_text("x")
    find = dict(frozen=True, exe=app / "Elucida.exe", platform="win32", env={})
    t = U.find_target(**find)
    assert t == {"kind": "windows", "path": app} and _refused(U.find_target) == "source"
    (app / "Messung.csv").write_text("x")
    assert _refused(U.find_target, **find) == "foreign"
    (app / "Messung.csv").unlink()
    moved = d / "AppTranslocation" / "1" / "d" / "Elucida.app" / "Contents" / "MacOS" / "Elucida"
    moved.parent.mkdir(parents=True)
    moved.write_text("x")
    assert _refused(U.find_target, frozen=True, exe=moved, platform="darwin", env={}) == "translocated"
    ai = d / "Elucida.AppImage"
    ai.write_text("x")
    assert U.find_target(frozen=True, exe=app / "Elucida.exe", platform="linux", env={"APPIMAGE": str(ai)})["kind"] == "appimage"
    s = U.new_stage(t)
    other = app.parent / (U.STAGE_PREFIX + "fremd")
    other.mkdir()
    U.clean_stages(t, older=-1)
    assert not s.exists() and other.exists()                     # ohne Merkdatei gehört der Ordner nicht uns
    env = U.clean_env({"_PYI_ARCHIVE_FILE": "x", "QT_PLUGIN_PATH": str(app / "_internal"), "QT_QPA_PLATFORM": "offscreen", "PATH": "p"}, app)
    assert env == {"QT_QPA_PLATFORM": "offscreen", "PATH": "p", "PYINSTALLER_RESET_ENVIRONMENT": "1"}, env
    report.append("Updater: package choice, https and own repository only, checksum, cancel, safe unpacking, reasons to refuse: OK")


def updater_swap(report, out):
    """Echter Helfer dieses Systems mit Attrappen: Austausch mit Sicherung, Zurücktauschen, Abbruch, App endet nicht."""
    import json
    import shutil
    import subprocess
    import tempfile
    import time

    from elucida.app import updater as U
    win = sys.platform.startswith("win")
    d = Path(out) / "updater swap \u00e4"                         # Leerzeichen und Umlaut wie in Benutzerordnern
    shutil.rmtree(d, ignore_errors=True)
    kind, exe = ("windows", "Elucida.cmd") if win else ("folder", "Elucida")

    def app(folder, name, healthy, pending):
        """Attrappe: schreibt ihren Namen in started.txt, eine gesunde löscht die Merkdatei."""
        folder.mkdir(parents=True)
        (folder / "name.txt").write_text(name)
        f = folder / exe
        if win:
            f.write_text(f'@echo off\r\necho {name}>>"%~dp0..\\started.txt"\r\n' + ('del "%ELU_PENDING%"\r\n' if healthy else ""), newline="")
        else:
            f.write_text(f'#!/bin/sh\necho {name} >> "$(dirname "$0")/../started.txt"\n' + ('rm -f "$ELU_PENDING"\n' if healthy else ""))
            f.chmod(0o755)

    def case(name, healthy=True, sleep=25.0, wait=30, cancel=False, want=()):
        base = d / name
        data = base / "data"
        data.mkdir(parents=True)
        pend = U.pending_file(data)
        app(base / "Elucida", "alt", False, pend)
        t = {"kind": kind, "path": base / "Elucida"}
        stage = U.new_stage(t)
        app(stage / "Elucida", "neu", healthy, pend)
        stop = base / "stop"                                     # „alte App“ läuft, bis der Test sie beendet: der Helfer braucht
        old = subprocess.Popen([sys.executable, "-c", "import os, sys, time\nt = time.time()\n"      # auf langsamen Rechnern Sekunden
                                "while time.time() - t < float(sys.argv[2]) and not os.path.exists(sys.argv[1]):\n    time.sleep(0.05)",
                                str(stop), str(sleep)])
        try:
            h = U.start_helper(t, stage / "Elucida", stage, "9.0.0", "2.0.0", data, pid=old.pid, wait=wait, exe=exe)
            if cancel:
                h.cancel()
            old_done = old.poll()
            assert old_done is None and (base / "Elucida" / "name.txt").read_text() == "alt", name
            if cancel or sleep > wait:
                h.proc.wait(60)
            else:
                stop.write_text("")
                old.wait()                                       # unter Unix sonst ein Zombie, `kill -0` träfe ihn noch
                h.proc.wait(120)
        finally:
            old.kill()
            old.wait()
        t0 = time.monotonic()                                    # die zuletzt gestartete Attrappe schreibt erst nach dem Helfer
        while (started := (base / "started.txt").read_text().split() if (base / "started.txt").exists() else []) != list(want) \
                and time.monotonic() - t0 < 10:
            time.sleep(0.1)
        log = (data / "update.log").read_text(encoding="utf-8", errors="replace") if (data / "update.log").exists() else ""
        return base, (base / "Elucida" / "name.txt").read_text(), started, stage, pend, log

    base, now, started, stage, pend, log = case("gut", want=("neu",))
    assert (now, started) == ("neu", ["neu"]) and not pend.exists() and not stage.exists(), (now, started, log)
    assert (base / "Elucida-backup-2.0.0" / "name.txt").read_text() == "alt", log
    base, now, started, stage, pend, log = case("kaputt", healthy=False, want=("neu", "alt"))
    assert now == "alt" and started == ["neu", "alt"] and not (base / "Elucida-backup-2.0.0").exists() and not stage.exists(), (now, started, log)
    got = U.confirm_started(pend.parent, "2.0.0")                # die alte Version erfährt, dass es nicht geklappt hat
    assert got and not got["ok"] and got["version"] == "9.0.0" and U.confirm_started(pend.parent, "2.0.0") is None
    base, now, started, stage, pend, log = case("offen", sleep=20, wait=2)
    assert now == "alt" and not started and not pend.exists() and stage.exists(), (now, started, log)
    base, now, started, stage, pend, log = case("abbruch", sleep=20, cancel=True)
    assert now == "alt" and not started and not pend.exists() and stage.exists(), (now, started, log)
    U.pending_file(d).write_text(json.dumps({"version": "9.0.0", "backup": "x"}), encoding="utf-8")
    assert U.confirm_started(d, "9.0.0") == {"ok": True, "version": "9.0.0", "backup": "x"}
    for name, inner, gone in (("Elucida-backup-2.0.0", ("_internal", "Elucida"), True), ("Elucida-backup-2.0.0-2", ("Elucida",), True),
                              ("Elucida-backup-2.0.0", ("Elucida", "messung.csv"), False), ("Anderes", ("Elucida",), False)):
        place = Path(tempfile.mkdtemp(dir=d))                    # alte Version entfernen: nur die eigene, nie mit fremden Dateien darin
        for q in (place / "Elucida", place / name):
            q.mkdir()
        for q in inner:
            (place / name / q).write_text("x")
        U.note_backup(place, place / name)
        assert U.drop_backup({"kind": "folder", "path": place / "Elucida"}, place) == gone, (name, inner)
        assert (place / name).exists() != gone and (place / "Elucida").exists() and not list(place.glob(U.STAGE_PREFIX + "*")), (name, inner)
        assert not (place / "update_backup.json").exists() and not U.drop_backup({"kind": "folder", "path": place / "Elucida"}, place)
    report.append(f"Updater: real helper ({'PowerShell' if win else 'sh'}) swaps dummies, keeps a backup, swaps back, waits and cancels: OK")


def updater_ui(bench, report):
    """Ablauf im Fenster mit Attrappen: Laden, Abbrechen, Fehler, Neustart nur gespeichert und nie bei laufendem Export."""
    import time

    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication, QPushButton

    from elucida.app import update_ui as UI
    from elucida.app import updater as U
    from elucida.app.i18n import TEXTS
    w, f = bench.win, bench.win.updates
    for key in ("source", "place", "translocated", "foreign", "rights", "space", "no_asset", "no_digest", "size", "url", "checksum", "archive", "helper"):
        assert UI.reason(U.Refused(key, path="p")) and all(TEXTS["updr_" + key]), key
    assert _refused(f.offer, {"assets": []}) == "source"           # aus dem Quelltext bleibt es beim Link
    news = {"version": "99.0.0", "url": "https://example.invalid", "asset": "", "assets": [], "notes": "Neues"}

    def message(info, press):
        """Update-Meldung wirklich öffnen und den Knopf drücken -> (Text, Knöpfe)"""
        got = []

        def look():
            box = QApplication.activeModalWidget()
            got.extend([box.text(), [b.text() for b in box.buttons()], box.detailedText()])
            next(b for b in box.buttons() if b.text() == press).click()
        QTimer.singleShot(100, look)
        w.show_update(info, True)
        return got
    text, buttons, notes = message(news, T("upd_later"))
    assert T("updr_source") in text and T("upd_now") not in buttons and T("upd_open") in buttons and notes == "Neues", (text, buttons)
    begun = []
    f.offer, f.start = lambda _i: None, begun.append
    try:
        text, buttons, _n = message(news, T("upd_later"))
        assert T("upd_now") in buttons and T("upd_open") in buttons and "99.0.0" in text and not begun, (text, buttons)
        message(news, T("upd_now"))
        assert begun == [news]
        w.show_update(dict(news, version="0.1.0"), False)              # ältere Version: keine Meldung
    finally:
        del f.offer, f.start
    app = bench.out / "app" / "Elucida"
    (app / "_internal").mkdir(parents=True)
    (app / "Elucida.exe").write_text("x")
    info = {"version": "9.0.0", "url": "https://example.invalid", "assets": []}
    asked, helped, closed = [], [], []
    keep = {k: getattr(f, k) for k in ("find_target", "offer", "ask", "warn", "fetch")}, U.unpack, U.start_helper
    t = {"kind": "windows", "path": app}

    def fetch(asset, stage, job):
        while job.get("wait") or f.hold:
            if job["cancel"]:
                raise U.Cancelled
            time.sleep(0.01)
        if f.bad:
            raise U.Refused("checksum")
        p = stage / "p.zip"
        p.write_text("x")
        return p

    def unpack(p, stage, _kind):
        (stage / "Elucida").mkdir()
        return stage / "Elucida"

    class Fake:
        def cancel(self):
            helped.append("abgebrochen")
    stages = lambda: list(app.parent.glob(U.STAGE_PREFIX + "*"))     # noqa: E731

    def wait():
        t0 = time.monotonic()
        while f.job is not None and time.monotonic() - t0 < 10:
            pump(0.05)
        assert f.job is None and f.dlg is None
    try:
        f.offer, f.ask, f.warn = lambda _i: (t, {"size": 10}), lambda text, yes, *_a: asked.append(yes) or f.answer, lambda text: asked.append(text)
        f.fetch, f.hold, f.bad, f.answer = fetch, True, False, False
        U.unpack, U.start_helper = unpack, lambda *a, **k: helped.append(a) or Fake()
        f.start(info)
        pump(0.3)
        assert f.dlg.isVisible() and f.dlg.windowModality() == Qt.WindowModal and f.busy() and len(stages()) == 1
        f.dlg.findChild(QPushButton).click()
        wait()
        assert not asked and not stages() and f.ready is None        # abgebrochen: keine Meldung, nichts übrig
        f.hold, f.bad = False, True
        f.start(info)
        wait()
        assert asked == [T("upd_open")] and not stages() and f.ready is None
        f.bad = False
        asked.clear()
        f.start(info)
        wait()
        assert asked == [T("upd_restart")] and f.ready["new"].is_dir() and not helped       # „Später“: bereit, nichts geändert
        asked.clear()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        f.restart()
        QApplication.restoreOverrideCursor()
        assert asked == [T("upd_busy")] and not helped and f.ready
        asked.clear()
        order = []
        w.save_project, w.close = lambda: order.append("speichern") or False, lambda: order.append("zu") or closed.append(1) or False
        f.restart()
        assert order == ["speichern"] and asked == [T("upd_not_saved")] and not helped
        w.save_project = lambda: order.append("speichern") or True
        f.restart()                                                  # Fenster bleibt offen: Helfer abbrechen
        assert order[1:] == ["speichern", "zu"] and helped[0][3] == "9.0.0" and helped[1] == "abgebrochen" and f.ready
        f.drop()
        assert not stages() and f.ready is None
    finally:
        for k in ("save_project", "close"):
            w.__dict__.pop(k, None)
        for k in keep[0]:
            f.__dict__.pop(k, None)
        U.unpack, U.start_helper = keep[1:]
    report.append("Updater: window with progress, cancel, checksum error, later, restart only when saved and nothing is running: OK")


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "v201", pub)
        return b
    try:
        with section:
            # v201: Nachkommastellen der NMR-Zeile, Rechnung
            nmr_digits(report)
        with section:
            # v201: Nachkommastellen der NMR-Zeile im Tab
            nmr_digits_tab(bench(), report)
        with section:
            # v201: Leiste mit nur einem Thema
            lone_topic(bench(), report)
        with section:
            # v201: Fade-Rate, Rechnung
            fade_rate(report)
        with section:
            # v201: Fade-Rate im Tab
            fade_tab(bench(), report)
        with section:
            # v201: Updater, Laden und Entpacken
            updater_download(report, out)
        with section:
            # v201: Updater, Austausch
            updater_swap(report, out)
        with section:
            # v201: Updater, Ablauf im Fenster
            updater_ui(bench(), report)
    finally:
        if b is not None:
            b.close()
