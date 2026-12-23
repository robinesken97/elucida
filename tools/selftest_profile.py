"""tools/selftest_profile.py - Zeitprofil des Selbsttests je Abschnitt (run_selftest.py --profile; auch am vollen Lauf).

Je Abschnitt: Wandzeit, Prozessorzeit, Warten (time.sleep) und die Zeit in ausgewählten Funktionen der App samt Zahl der
Aufrufe. Zeiten sind einschließlich: „save_project“ enthält das Zeichnen darin, die Spalten sind also nicht addierbar.
Dazu Speicher und Zahl der Widgets/Fenster/Abbildungen nach dem Abschnitt. Ergebnis profile.tsv im Ausgabeordner.
samples.txt: Stichproben des Hauptfadens alle 10 ms (fast ohne Einfluss auf das Tempo), je Abschnitt ab 3 s die Zeilen des
Selbsttests und die Funktionen, in denen die Zeit steckt (einschließlich Aufgerufenem) bzw. in denen sie endet (selbst).
Achtung: die Prozessorzeit (cpu) misst Windows bei vielen Prozessen deutlich zu klein.
hits.txt: wie oft jede Zeile jedes Abschnitts lief. Grün heißt noch nicht, dass gleich viel geprüft wurde (Schleifen über
gebaute Tabs, Tabellen, Meldungen): der Vergleich zweier Läufe desselben Standes nennt jede Prüfung, die seltener lief.

Voller Lauf am Stück mit Profil: python tools/selftest_profile.py ORDNER [GRUPPE]
Vergleich:                       python tools/selftest_profile.py --hits ORDNER_VORHER ORDNER_NACHHER
"""
from __future__ import annotations

import ast
import functools
import json
import os
import sys
import time
from pathlib import Path

# (Spalte, Modul, Klasse oder "", Name)
TARGETS = [
    ("window", "elucida.app.main_window", "MainWindow", "__init__"),
    ("open", "elucida.app.main_window", "MainWindow", "open_project"),
    ("create", "elucida.app.main_window", "MainWindow", "create_project"),
    ("save", "elucida.app.main_window", "MainWindow", "save_project"),
    ("replace_tab", "elucida.app.main_window", "MainWindow", "replace_tab"),
    ("lang", "elucida.app.main_window", "MainWindow", "switch_lang"),
    ("theme", "elucida.app.main_window", "MainWindow", "apply_theme"),
    ("open_pub", "elucida.app.main_window", "MainWindow", "open_publication"),
    ("si", "elucida.app.main_window", "MainWindow", "export_si"),
    ("si_blocks", "elucida.app.main_window", "MainWindow", "si_blocks"),
    ("pub_si", "elucida.app.main_window", "MainWindow", "export_publication_si"),
    ("exp_all", "elucida.app.main_window", "MainWindow", "export_all_tabs"),
    ("exp_key", "elucida.app.main_window", "MainWindow", "export_key"),
    ("undo", "elucida.app.main_window", "MainWindow", "_restore"),
    ("demo", "elucida.app.demo", "", "open_demo"),
    ("docx", "elucida.si.lines", "", "write_docx"),
    ("xlsx", "elucida.si.excel", "", "write_report"),
    ("pptx", "elucida.si.pptx", "", "write_pptx"),
    ("tab_render", "elucida.tabs.base", "FigureTab", "render"),
    ("agg_draw", "matplotlib.backends.backend_agg", "FigureCanvasAgg", "draw"),
    ("savefig", "matplotlib.figure", "Figure", "savefig"),
    ("layout", "matplotlib.figure", "Figure", "draw"),
    ("orbital", "elucida.core.orbitals", "", "render"),
    ("editor", "elucida.app.drawing_editor", "", "wait_ready"),
    ("copytree", "shutil", "", "copytree"),
    ("sleep", "time", "", "sleep"),
]


class Sampler:
    """Wo steht der Hauptfaden? -> Zähler je Selbsttest-Zeile, je Funktion (enthalten) und je letzter Funktion."""
    STEP = 0.01

    def __init__(self, path):
        import threading
        from collections import Counter
        self.new, self.main, self.on = Counter, threading.get_ident(), True
        self.file = open(path, "w", encoding="utf-8")
        self.reset()
        threading.Thread(target=self.run, daemon=True).start()

    def reset(self):
        self.lines, self.incl, self.leaf, self.n, self.t0 = self.new(), self.new(), self.new(), 0, time.perf_counter()

    def run(self):
        while self.on:
            real_sleep(self.STEP)
            f = sys._current_frames().get(self.main)
            names, first, where = set(), None, None
            while f is not None:
                c = f.f_code
                n = f"{os.path.basename(c.co_filename)}:{c.co_qualname}"
                first = first or n
                names.add(n)
                if c.co_name.startswith(("_g_", "_panels_")):
                    where = where or f.f_lineno
                f = f.f_back
            self.n += 1
            self.leaf[first] += 1
            self.incl.update(names)
            if where:
                self.lines[where] += 1

    def section(self, line, title, dt):
        if dt >= 3 and self.n:
            k = dt / self.n
            self.file.write(f"\n=== {line} {dt:.1f} s {title}\n")
            for head, cnt, top in (("line", self.lines, 14), ("incl", self.incl, 45), ("self", self.leaf, 12)):
                self.file.write(head + ": " + "; ".join(f"{n} {c * k:.1f}" for n, c in cnt.most_common(top) if c * k > .3) + "\n")
            self.file.flush()
        self.reset()


class Hits:
    """Zeilen des Selbsttests zählen (sys.monitoring, nur der Code der Abschnitte; Vorbereitungen zählen nicht)."""

    def __init__(self, mod, path):
        self.n, self.on, self.file = {}, False, open(path, "w", encoding="utf-8")
        mon = sys.monitoring
        mon.use_tool_id(4, "selftest")
        mon.register_callback(4, mon.events.LINE, self.hit)
        import importlib
        own = [importlib.import_module(f"elucida.{f.stem}") for f in sorted(Path(elucida_dir()).glob("*.py"))
               if f.stem.startswith("selftest_") or f.stem == "export_checks"]     # Gruppen in eigenen Dateien
        todo = [f.__code__ for m in (mod, *own) for x in vars(m).values()
                for f in (vars(x).values() if isinstance(x, type) and x.__module__ == m.__name__ and m is not mod else [x])
                if hasattr(f, "__code__") and f.__module__ == m.__name__ and (m is not mod or f.__name__.startswith(("_g_", "_panels_")))]
        while todo:
            c = todo.pop()
            mon.set_local_events(4, c, mon.events.LINE)
            todo += [k for k in c.co_consts if hasattr(k, "co_code")]

    def hit(self, code, line):
        if self.on:
            k = f"{os.path.basename(code.co_filename)}:{line}"
            self.n[k] = self.n.get(k, 0) + 1

    def start(self):
        self.n, self.on = {}, True

    def stop(self, sec):
        self.on = False
        self.file.write(json.dumps([sec.src, sec.line, sec.rows[-1][3], self.n]) + "\n")
        self.file.flush()


def elucida_dir():
    return Path(os.environ.get("ELUCIDA_ROOT") or Path(__file__).resolve().parent.parent) / "elucida"


def compare_hits(a, b):
    """Prüfungen (assert), die in b seltener liefen als in a, und Zeilen, die gar nicht mehr liefen. -> Zahl"""
    def read(d):
        res = {}
        for f in sorted(Path(d).glob("**/*hits.txt")):
            for x in f.read_text(encoding="utf-8").splitlines():
                src, line, state, n = json.loads(x)
                e = res.setdefault((src, line), [state, {}])
                for k, v in n.items():
                    k = k if ":" in k else f"{src if src == 'selftest_smoke.py' else 'selftest.py'}:{k}"
                    e[1][k] = e[1].get(k, 0) + v
        return res
    text = {f.name: f.read_text(encoding="utf-8").split("\n") for f in elucida_dir().glob("*.py")
            if f.stem.startswith("selftest") or f.stem == "export_checks"}
    checks = {f"{n}:{x.lineno}" for n, t in text.items() for x in ast.walk(ast.parse("\n".join(t))) if isinstance(x, ast.Assert)}
    A, B = read(a), read(b)
    bad = same = 0
    for key in sorted(A):
        src, line = key
        if key not in B:
            print(f"{src}:{line} did not run")
            bad += 1
            continue
        (sa, na), (sb, nb) = A[key], B[key]
        if "FAILED" in (sa, sb):
            print(f"{src}:{line} {sa} -> {sb} (not compared)")
            continue
        less = [(k, v, nb.get(k, 0)) for k, v in sorted(na.items()) if nb.get(k, 0) < v and (k in checks or k not in nb)]
        same += not less
        for k, v, w in less:
            bad += 1
            f, at = k.split(":")
            print(f"{src}:{line} line {k}: {v} -> {w}  {text[f][int(at) - 1].strip()[:110]}")
    print(f"{len(A)} sections, {same} with every check at least as often, {bad} line(s) less")
    return bad


real_sleep = time.sleep


class Profile:
    def __init__(self, mod, out):
        import importlib
        import threading
        self.mod, self.main, self.data, self.depth = mod, threading.get_ident(), {}, {}
        self.cols = []
        self.file = open(Path(out) / "profile.tsv", "w", encoding="utf-8")
        for col, m, cls, name in TARGETS:
            try:
                holder = importlib.import_module(m)
                if cls:
                    holder = getattr(holder, cls)
                fn = getattr(holder, name)
            except Exception:                                  # noqa: BLE001 - in anderem Stand nicht vorhanden
                continue
            setattr(holder, name, self.timed(col, fn))
            self.cols.append(col)
        try:                                                    # Zeichner: Klasse ohne festen Namen
            from elucida.app import drawing_editor as DE
            for c in vars(DE).values():
                if isinstance(c, type) and "wait_ready" in vars(c):
                    c.wait_ready = self.timed("editor", c.wait_ready)
                    self.cols.append("editor")
        except Exception:                                      # noqa: BLE001
            pass
        self.shown = ""
        self.file.write("line\ttitle\twall\tcpu\tmb\twidgets\twindows\tfigures\tstate\t" + "\t".join(
            f"{c}_s\t{c}_n" for c in self.cols) + "\n")
        self.samples = Sampler(Path(out) / "samples.txt")
        self.hits = Hits(mod, Path(out) / "hits.txt")
        enter, exit_ = mod._Section.__enter__, mod._Section.__exit__

        def on_enter(sec):
            r = enter(sec)
            f = sys._getframe(1)                                # Zeile des Abschnitts, nicht dieser Hülle
            sec.line, sec.file, sec.src = f.f_lineno, f.f_code.co_filename, os.path.basename(f.f_code.co_filename)
            if sec.out is not None or sec is getattr(mod, "_quiet", None):
                self.data = {}
                self.samples.reset()
                sec.cpu0 = time.process_time()
                if sec.out is not None:
                    self.shown = self.state(f.f_locals.get("w"))
                    self.hits.start()
            return r

        def on_exit(sec, *a):
            cpu = time.process_time() - getattr(sec, "cpu0", 0)
            w = sys._getframe(1).f_locals.get("w")               # noqa: F841 - __exit__ liest das Fenster aus diesem Rahmen
            r = exit_(sec, *a)
            if sec.out is not None and hasattr(sec, "cpu0"):
                self.hits.stop(sec)
                line, title, dt = sec.rows[-1][:3]
                self.row(line, title, dt, cpu)
                self.samples.section(line, title, dt)
            return r
        mod._Section.__enter__, mod._Section.__exit__ = on_enter, on_exit

    def state(self, w):
        """Womit der Abschnitt anfängt: Hauptfenster sichtbar, Größe, Seite, Tab, Projekt, gebaute Tabs, Sprache."""
        if not isinstance(w, self.mod.MainWindow):
            return ""
        d = w.__dict__
        return json.dumps(dict(
            shown=w.isVisible(), size=[w.width(), w.height()], page=w._center_index(), tab=d.get("_tab_key"),
            project=os.path.basename(str(d.get("project_dir") or "")), pub=os.path.basename(str(d.get("publication_dir") or "")),
            built=[k for k in w._TAB_BUILD_ORDER if w._built(k)], lang=self.mod.get_lang(), theme=self.mod.STYLE._mode))

    def timed(self, col, fn):
        import threading

        @functools.wraps(fn)
        def run(*a, **k):
            if threading.get_ident() != self.main:
                return fn(*a, **k)
            d = self.data.setdefault(col, [0.0, 0])
            d[1] += 1
            if self.depth.get(col):                            # verschachtelt: Zeit nur einmal
                return fn(*a, **k)
            self.depth[col] = 1
            t = time.perf_counter()
            try:
                return fn(*a, **k)
            finally:
                self.depth[col] = 0
                d[0] += time.perf_counter() - t
        return run

    def row(self, line, title, dt, cpu):
        from PySide6.QtWidgets import QApplication, QMainWindow
        import matplotlib.pyplot as plt
        try:
            import psutil
            me = psutil.Process()
            mb = sum(p.memory_info().private if os.name == "nt" else p.memory_info().rss
                     for p in [me, *me.children(recursive=True)]) >> 20
        except Exception:                                      # noqa: BLE001 - ohne psutil keine Speicherspalte
            mb = 0
        wins = [x for x in QApplication.topLevelWidgets() if isinstance(x, QMainWindow)]
        vals = [self.data.get(c, [0.0, 0]) for c in self.cols]
        self.file.write(f"{line}\t{title}\t{dt:.1f}\t{cpu:.1f}\t{mb}\t{len(QApplication.allWidgets())}\t{len(wins)}\t"
                        f"{len(plt.get_fignums())}\t{self.shown}\t" + "\t".join(f"{s:.2f}\t{n}" for s, n in vals) + "\n")
        self.file.flush()

    def close(self):
        self.hits.file.close()
        self.samples.on = False
        self.file.close()


def install(mod, out):
    return Profile(mod, out)


def main(args):
    """Der gewöhnliche volle Lauf (`selftest()` unverändert), nur mit Profil."""
    if args[0] == "--hits":
        return 1 if compare_hits(*args[1:3]) else 0
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root))
    os.chdir(root)
    out = Path(args[0]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    from elucida import selftest as mod
    prof = install(mod, out)
    code = mod.selftest(str(out), False, args[1] if len(args) > 1 else None)
    prof.close()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
