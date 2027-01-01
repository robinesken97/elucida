"""Tempo messen: Start, Klicks, Verbindungswechsel, hell/dunkel, Exporte. Beispielprojekt, erfundene Daten, offscreen.

    python tools/measure_speed.py AUSGABEORDNER [--runs 3] [--only start,clicks,pause,feel,big,all,si,pub] [--repo ORDNER] [--keep]
    python tools/measure_speed.py --table vorher/times.json nachher/times.json      # Vergleich als Markdown-Tabelle

Jeder Durchgang läuft in einem eigenen Prozess mit eigenen Einstellungen. --repo: anderer Quelltext (z. B. der Stand vor der
Änderung), gemessen mit demselben Skript; abwechselnd starten, wenn der Rechner nicht ruhig ist. Angegeben ist je Schritt der
Median aller Durchgänge (times.json behält jeden): „seen“ = von der Aktion, bis das Ergebnis dasteht (mit gewollten Wartezeiten),
„busy“ = Zeit, in der das Fenster nicht reagiert, „gap“ = davon das längste Stück am Stück, „cpu“ = Rechenzeit des Prozesses samt
Threads. --keep: geschriebene Dateien behalten (AUSGABE/<Teil>_files), ihr Inhalt lässt sich mit `tools/compare_exports.py`
vergleichen.

Der erste Start nach einer Änderung übersetzt den Quelltext (wie „erster Start nach Update“ nur ungefähr: die gebaute App
enthält fertigen Bytecode, dort prüft stattdessen das System die neuen Dateien). Nicht im PyInstaller-Build."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve()
PARTS = ("start", "clicks", "pause", "feel", "big", "all", "si", "pub")


# ---------------------------------------------------------------------------- im Messprozess
def _cycles():
    import ctypes
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = ctypes.c_void_p
    v = ctypes.c_ulonglong()
    k.QueryProcessCycleTime(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(v))
    return v.value


def _rate():
    """Takte je Sekunde: unter Windows zählt `process_time` je nach Rechner zu wenig (gemessen 0,3 s je gerechneter Sekunde)."""
    best_ = 0.0
    for _ in range(3):
        t, c, x = time.perf_counter(), _cycles(), 0
        while time.perf_counter() - t < 0.03:
            x += 1
        best_ = max(best_, (_cycles() - c) / (time.perf_counter() - t))
    return best_


RATE = _rate() if sys.platform == "win32" and "--child" in sys.argv else None


def cpu_time():
    return _cycles() / RATE if RATE else time.process_time()


class Clock:
    """Schritte messen: Aktion, danach Ereignisse, bis das Fenster zur Ruhe kommt."""

    def __init__(self):
        self.rows = {}

    def step(self, name, fn=lambda: None, quiet=0.45, most=60.0, canvas=None):
        """canvas: fertig ist das Ergebnis mit dem letzten Zeichnen dieser Fläche, sonst mit dem Ende der ersten Arbeit am Stück."""
        from PySide6.QtCore import QEvent
        from PySide6.QtWidgets import QApplication
        from elucida.core import orbitals as ORB
        drawn = []
        cid = canvas.mpl_connect("draw_event", lambda _ev: drawn.append(time.perf_counter())) if canvas is not None else None
        cpu0 = cpu_time()
        t0 = time.perf_counter()
        res = fn()
        busy = gap = time.perf_counter() - t0
        last, seen = time.perf_counter(), None
        while time.perf_counter() - last < quiet or ORB.busy():
            t = time.perf_counter()
            QApplication.processEvents()
            QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            d = time.perf_counter() - t
            if d > 0.004:                                     # darunter: Leerlauf
                busy, gap, last = busy + d, max(gap, d), time.perf_counter()
            elif seen is None and time.perf_counter() - last > 0.1 and not ORB.busy():
                seen = last
            if time.perf_counter() - t0 > most + gap:
                break
            time.sleep(0.002)
        if canvas is not None:
            canvas.mpl_disconnect(cid)
        seen = drawn[-1] if drawn else seen or last
        self.rows[name] = [round(x, 4) for x in (seen - t0, busy, gap, cpu_time() - cpu0)]
        return res


def window(work):
    """Hauptfenster mit eigenen Einstellungen, wie es `main()` baut."""
    from PySide6.QtWidgets import QApplication
    from elucida.app import main_window as MW
    from elucida.app import project as PRJ
    MW.SETTINGS_FILE = Path(work) / "settings.ini"
    PRJ.to_trash = lambda p: Path(p).unlink(missing_ok=True) or True          # nie den Papierkorb des Rechners füllen
    app = QApplication.instance() or QApplication(sys.argv[:1])
    QApplication.setApplicationVersion(MW.APP_VERSION)
    MW.GPU.force_off()
    w = MW.MainWindow()
    w.settings.setValue("update_auto", False)
    w.settings.setValue("si_files", "both")
    w.resize(1320, 900)
    return app, w


def as_app(w, ahead=False):
    """Was `main()` nach dem ersten Zeigen einschaltet (Hintergrundaufträge, Vorarbeit in Pausen), soweit der Quelltext es hat.
    ahead: Tabs in Pausen vorbauen; sonst gälte der erste Klick mal einem fertigen, mal einem leeren Tab."""
    from elucida.app import jobs as JOBS
    JOBS.ON = True
    try:
        from elucida.app import warm as WARM
    except ImportError:
        return
    WARM.PAUSE = WARM.PAUSE if ahead else 1e9
    WARM.begin(w)


def finish(w, clock, out):
    Path(out).write_text(json.dumps(clock.rows), encoding="utf-8")
    sys.stdout.flush()
    os._exit(0)                                               # Abbau der WebEngine gehört nicht zur Messung


def child(kind, work, out, t0):
    import_start = time.time()
    work = Path(work)
    if kind != "demo":
        import matplotlib
        matplotlib.rcParams["svg.hashsalt"] = "tempo"         # gleiche Kennungen in jedem Lauf: Dateien vergleichbar
    clock = Clock()
    if kind in ("start", "start_open"):
        from elucida.app import main_window as MW             # noqa: F401
        t_import = time.time()
        _, w = window(work)
        t_built = time.time()
        w.show()
        if kind == "start_open":
            w.open_start_args([str(work / "pub" / "S3")])
        from PySide6.QtCore import QEventLoop, QTimer
        loop = QEventLoop()
        QTimer.singleShot(0, lambda: QTimer.singleShot(0, loop.quit))
        loop.exec()
        t_ready = time.time()
        cpu = cpu_time()
        n = {"start": "start", "start_open": "start with compound"}[kind]
        one = lambda t: [t, t, t, 0]                         # noqa: E731
        clock.rows = {f"{n}: python": one(import_start - t0), f"{n}: imports": one(t_import - import_start),
                      f"{n}: window built": one(t_built - t_import), f"{n}: shown": one(t_ready - t_built),
                      f"{n}: total": [t_ready - t0] * 3 + [cpu]}
        mods = sorted(m for m in sys.modules if "." not in m or m.startswith("elucida."))
        (Path(out).parent / f"modules_{kind}.txt").write_text("\n".join(mods), encoding="utf-8")
        return finish(w, clock, out)
    app, w = window(work)
    w.show()
    clock.step("(settle)")
    if kind == "demo":
        w.open_demo_publication(work / "pub")
        return finish(w, clock, out)
    as_app(w, kind == "pause")
    clock.step("(settle)", quiet=2.0)
    {"clicks": clicks, "pause": pause, "feel": feel, "big": big}.get(kind, lambda *a: exports(*a, kind))(w, clock, work)
    finish(w, clock, out)


def clicks(w, clock, work):
    s3, s2 = work / "pub" / "S3", work / "pub" / "S2"
    clock.step("open project", lambda: w.open_publication(work / "pub"))
    clock.step("open compound (first)", lambda: w.open_project(s3))
    keys = [k for k in w._tab_keys]
    for k in keys:
        clock.step(f"tab {k}: first click", lambda k=k: w.show_tab(k))
    for k in keys:
        clock.step(f"tab {k}: again", lambda k=k: w.show_tab(k))
    for k in keys:
        tab = w.main_tabs.widget(w._tab_keys.index(k))
        topics = [t for t in getattr(tab, "topics", {}) if tab.topic_on(t) and t != "item"][:6]
        if topics:
            w.show_tab(k)
            clock.step("(settle)")
            clock.step(f"cards {k} (x{len(topics)})", lambda: [(tab.show_topic(t), _paint(w)) for t in topics], quiet=0.2)
    w.show_tab("cv")
    clock.step("(settle)")
    for name, mode in (("theme: to dark", "dark"), ("theme: to light", "light")):
        w.switch_theme("light" if mode == "dark" else "dark")
        for k in keys:                                        # alle Tabs gebaut wie nach längerer Arbeit
            w.show_tab(k)
            clock.step("(settle)", quiet=0.1)
        w.show_tab("cv")
        clock.step("(settle)")
        clock.step(name, lambda: w.switch_theme(mode))
    clock.step("switch compound", lambda: w.open_project(s2))
    clock.step("switch compound back", lambda: w.open_project(s3))
    clock.step("home", lambda: w.go_home())


def pause(w, clock, work):
    """Erster Klick auf jeden Tab, nachdem die Verbindung eine Weile offen war (Lesen der Abbildung im ersten Tab)."""
    w.open_publication(work / "pub")
    w.open_project(work / "pub" / "S3")
    end, warmer = time.perf_counter() + 20, getattr(w, "warmer", None)
    while time.perf_counter() < end or warmer is not None and warmer.isActive() and time.perf_counter() < end + 100:
        _paint(w)
        time.sleep(0.01)
    for k in list(w._tab_keys):
        clock.step(f"tab {k}: first click after a pause", lambda k=k: w.show_tab(k))


def feel(w, clock, work):
    """Was man beim Arbeiten spürt: Chip, Wert, Name, Ziehen, Rückgängig, Vergleich, Export einer Abbildung."""
    from matplotlib.backend_bases import MouseEvent
    from elucida.app import exporting as EXP
    w.open_publication(work / "pub")
    w.open_project(work / "pub" / "S3")
    clock.step("(settle)")
    for k in ("eps", "overlay", "irms", "nmr", "cv", "sec", "hcell", "epr", "fluo", "uvkin", "hplc", "xray", "dft"):
        w.show_tab(k)
        clock.step("(settle)")
        tab = w.main_tabs.widget(w._tab_keys.index(k))
        canvas = w.canvas if k == "eps" else getattr(tab, "canvas", None)
        chips = getattr(tab, "chips", None)
        if chips is not None and len(chips.chips) > 1:
            i = (tab.chip_current() + 1) % len(chips.chips)
            clock.step(f"{k}: chip", lambda: chips.picked.emit(i))
            clock.step(f"{k}: chip back", lambda: chips.picked.emit((i - 1) % len(chips.chips)))
        sp = w.sp_ymax if k == "eps" else getattr(tab, "sp_h", None)
        if sp is None or canvas is None:
            continue
        if k != "eps":
            tab.cmb_size.setCurrentIndex(tab.cmb_size.findData("custom"))
            clock.step("(settle)", quiet=1.0)
        v = sp.value()
        clock.step(f"{k}: typed value", lambda: sp.setValue(v + sp.singleStep()), canvas=canvas, quiet=1.3)
        clock.step(f"{k}: undo", lambda: w.undo(), quiet=1.0)
        if k in ("cv", "irms", "hcell", "epr", "fluo", "uvkin"):
            tab = w.main_tabs.widget(w._tab_keys.index(k))      # „Rückgängig“ hat ihn ersetzt
            lay = tab.F.current_layout()
            n = next((n for n, v in lay.items() if n != "legend" and len(v) == 2), None)
            if n is not None:
                clock.step(f"{k}: label moved", lambda: (tab.layout_changed({n: [lay[n][0], lay[n][1] * 0.9]}), tab.render()), canvas=tab.canvas, quiet=1.3)
                clock.step(f"{k}: undo of a moved label", lambda: w.undo(), quiet=1.0)
        if k in ("eps", "cv", "irms", "dft"):
            clock.step(f"{k}: export one figure (svg, pdf, png)", lambda: EXP.source(w).run(["svg", "pdf", "png"], "view"), most=200)
    w.show_tab("eps")
    clock.step("(settle)")
    F, c = w.F, w.canvas
    ann = next(iter(F.ann_items.values()))
    box = ann.get_window_extent()
    x, y = (box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2

    def ev(kind, dx, **kw):
        c.callbacks.process(kind, MouseEvent(kind, c, x + dx, y, **kw))
    clock.step("drag label: press", lambda: ev("button_press_event", 0, button=1), quiet=0.1)

    def drag():
        for dx in range(1, 21):
            ev("motion_notify_event", dx, button=1)
            _paint(w)
    clock.step("drag label: 20 moves", drag, quiet=0.1)
    clock.step("drag label: release", lambda: ev("button_release_event", 20, button=1), quiet=1.3)
    clock.step("compound name typed", lambda: w.set_compound({**w.compound, "name": "S3b"}), canvas=c, quiet=1.3)
    w.open_publication(work / "pub")
    clock.step("(settle)")
    page = w.pub_page
    clock.step("comparison page", lambda: page.project_tabs.setCurrentWidget(page.compare_page))
    for uid in ("demo0spectra", "demo00table"):
        clock.step(f"comparison {uid[5:]}", lambda uid=uid: page.compare_page.open(uid))


def big(w, clock, work):
    """Große Dateien (erfunden): viele Zustände, Cube, lange CV- und Ladereihen, 2D-NMR. Mit Hintergrundaufträgen wie in der App."""
    import numpy as np
    from elucida.app import demo as DEMO
    from elucida.core import orbitals as ORB
    from elucida.formats import bruker_nmr as BN
    w.open_publication(work / "pub")
    w.open_project(work / "pub" / "S2")
    d = work / "big"
    d.mkdir()
    rng = np.random.default_rng(1)
    for i in range(3):
        DEMO.tddft_out(d / f"td{i}.out", list(zip(np.linspace(620, 180, 600), rng.random(600) * 0.2)))
    cyc, t = DEMO.cv_cycles([(0.3, 20.0)], 100, -0.4, 1.0, cycles=40, step=0.0005)
    DEMO.write_dta(d / "long_cv.DTA", cyc, 100, times=t)
    cell = DEMO.write_cycling(d / "cell", "cell", 0.5, 0.002, 0.86 - 0.0005 * np.arange(150), np.full(150, 0.98), points=500)
    ORB.make_test_cube(d / "big.cube", 200)
    hsqc = BN.make_test_2d(d / "nmr2d" / "1", [(7.1 - 0.3 * i, 128 - 6 * i, 1) for i in range(12)], td2=2048, td1=256, si2=2048, si1=1024)
    for k, name, fn in (
            ("overlay", "TD-DFT, 3 x 600 states", lambda t: t.add_calc([str(d / f"td{i}.out") for i in range(3)])),
            ("cv", "CV, 40 cycles of 5600 points", lambda t: t.load_files([str(d / "long_cv.DTA")])),
            ("hcell", "cycling, 150 cycles of 500 points", lambda t: t.load_files([str(cell)])),
            ("dft", "cube, 200^3", lambda t: t.load_cube(str(d / "big.cube"))),
            ("nmr", "2D NMR, 2048 x 1024", lambda t: t.import_topspin(str(hsqc)))):
        w.show_tab(k)
        clock.step("(settle)")
        tab = w.main_tabs.widget(w._tab_keys.index(k))
        clock.step(f"big {k}: load ({name})", lambda: fn(tab), most=200, quiet=1.3)
        sp = getattr(tab, "sp_h", None)
        if sp is not None and getattr(tab, "canvas", None) is not None:
            tab.cmb_size.setCurrentIndex(tab.cmb_size.findData("custom"))
            clock.step("(settle)", quiet=1.0)
            clock.step(f"big {k}: typed value", lambda: sp.setValue(sp.value() + 0.5), canvas=tab.canvas, quiet=1.3)
        w.show_tab("compound")
        clock.step("(settle)")
        clock.step(f"big {k}: tab again", lambda: w.show_tab(k))
    w.save_project()
    clock.step("(settle)", quiet=1.0)
    w.open_project(work / "pub" / "S3")
    clock.step("(settle)")
    clock.step("big: open compound with large files", lambda: w.open_project(work / "pub" / "S2"), most=200)


def _paint(w):
    from PySide6.QtWidgets import QApplication
    QApplication.processEvents()


def exports(w, clock, work, kind):
    from elucida.app import publication as PUB
    from elucida.si import publication_si as PSI
    pub, s3 = work / "pub", work / "pub" / "S3"
    if kind == "pub":
        clock.step("open project", lambda: w.open_publication(pub))
        comps = PUB.sync(pub)[0]
        secs = [k for k, *_ in PSI.SECTIONS]
        for n in ("project SI", "project SI again"):
            if not clock.step(n, lambda: w.export_publication_si(pub, comps, secs), most=900):
                raise SystemExit(f"{n}: no file: {w.last_notice}")
        return
    clock.step("open compound", lambda: w.open_project(s3))
    if kind == "si":
        for n in ("compound SI", "compound SI again"):
            clock.step(n, lambda: w.export_si(), most=600)
        return
    clock.step("export all tabs", lambda: w.export_all_tabs(), most=600)
    clock.step("export all tabs again", lambda: w.export_all_tabs(), most=600)
    from elucida.app import exporting as EXP
    for k in ("eps", "cv", "xray"):
        w.show_tab(k)
        clock.step("(settle)")
        clock.step(f"popup export {k}, all formats", lambda: EXP.source(w).run(list(EXP.KINDS), "all"), most=300)


# ---------------------------------------------------------------------------- Steuerung
def spawn(repo, kind, work, out, env):
    t0 = time.time()
    r = subprocess.run([sys.executable, str(HERE), "--child", kind, str(work), str(out), repr(t0)], env=env, cwd=repo,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    if r.returncode or not Path(out).exists():
        sys.exit(f"{kind} failed ({r.returncode}):\n{r.stdout[-4000:]}")
    return json.loads(Path(out).read_text(encoding="utf-8"))


def add(rows, new):
    for k, v in new.items():
        rows.setdefault(k, []).append([round(x, 3) for x in v])


def median(runs):
    import statistics
    return [statistics.median(r[j] for r in runs) for j in range(4)]


def measure(a):
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    repo = Path(a.repo or HERE.parent.parent).resolve()
    env = {**os.environ, "PYTHONPATH": str(repo), "PYTHONUTF8": "1", "QT_QPA_PLATFORM": "offscreen", "PYTHONHASHSEED": "0",
           "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu-compositing", "SOURCE_DATE_EPOCH": "1700000000",
           "PYTHONPYCACHEPREFIX": str(out / "pyc")}
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    tmp = Path(tempfile.mkdtemp(prefix="elucida_tempo_"))
    rows, only = {}, a.only.split(",") if a.only else PARTS
    store = out / "times.json"
    if store.exists():
        rows = json.loads(store.read_text(encoding="utf-8"))
    try:
        demo = Path(a.demo).resolve() if a.demo else tmp / "demo"
        if not (demo / "pub").is_dir():
            demo.mkdir(parents=True, exist_ok=True)
            spawn(repo, "demo", demo, tmp / "r.json", env)
        if "start" in only and not rows:
            add(rows, {k.replace("start:", "first start (source compiled):"): v for k, v in
                        _one(repo, "start", demo, tmp, env).items() if k.endswith("total")})
        for i in range(a.runs):
            for kind in only:
                for k in (("start", "start_open") if kind == "start" else (kind,)):
                    add(rows, {n: v for n, v in _one(repo, k, demo, tmp, env, out if a.keep and i == 0 else None).items()
                                if not n.startswith("(")})
                    store.write_text(json.dumps(rows, indent=1), encoding="utf-8")
                    print(f"run {i + 1}: {k} done", flush=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    table([rows])


def _one(repo, kind, demo, tmp, env, keep=None):
    work = tmp / "work"
    shutil.rmtree(work, ignore_errors=True)
    shutil.copytree(demo, work)
    (work / "settings.ini").unlink(missing_ok=True)
    got = spawn(repo, kind, work, tmp / "r.json", env)
    for m in tmp.glob("modules_*.txt"):
        shutil.move(str(m), str(Path(env["PYTHONPYCACHEPREFIX"]).parent / m.name))
    if keep and kind in ("all", "si", "pub"):
        shutil.rmtree(keep / f"{kind}_files", ignore_errors=True)
        shutil.copytree(work / "pub", keep / f"{kind}_files")
    return got


def table(sets):
    sets = [{k: median(v) for k, v in s.items()} for s in sets]
    if len(sets) == 1:
        print("| step | seen s | busy s | longest s | cpu s |\n|---|---:|---:|---:|---:|")
        for k, v in sets[0].items():
            print(f"| {k} | " + " | ".join(f"{x:.2f}" for x in v) + " |")
        return
    a, b = sets
    print("| step | seen before | seen after | busy before | busy after | longest before | longest after | cpu before | cpu after |")
    print("|---" + "|---:" * 8 + "|")
    for k in [k for k in a if k in b] + [k for k in b if k not in a]:
        x, y = a.get(k), b[k]
        cells = [f"{u[j]:.2f}" if u else "–" for j in range(4) for u in (x, y)]
        print(f"| {k} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--child":
        sys.path[0] = os.environ["PYTHONPATH"]                # nicht tools/, sondern der gemessene Quelltext
        child(sys.argv[2], sys.argv[3], sys.argv[4], float(sys.argv[5]))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", nargs="?", default="tempo_out")
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--only", default="")
    ap.add_argument("--repo", default="")
    ap.add_argument("--demo", default="", help="Ordner für das fertige Beispielprojekt (wiederverwenden)")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--table", nargs=2, metavar=("VORHER", "NACHHER"))
    args = ap.parse_args()
    if args.table:
        sys.stdout.reconfigure(encoding="utf-8")
        table([json.loads(Path(p).read_text(encoding="utf-8")) for p in args.table])
    else:
        measure(args)
