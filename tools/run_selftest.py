"""tools/run_selftest.py - Selbsttest in mehreren kurzlebigen Prozessen, ein gemeinsames Ergebnis.

    python tools/run_selftest.py                              alles (erst die Stufe ohne Fenster, dann der Rest)
    python tools/run_selftest.py --group lanes,ui             eine oder mehrere Gruppen
    python tools/run_selftest.py --only "Etappe 1 (K05)"      Abschnitte, deren Name/Meldung/Zeile das enthält
    python tools/run_selftest.py --core                       nur Rechenkern und Leser (ohne Fenster)
    python tools/run_selftest.py --list [--group …]           Abschnitte mit Dauer und Abhängigkeiten zeigen

Weitere Schalter: --out ORDNER (selftest_out), --jobs N (höchstens so viele Prozesse), --free GB (so viel Speicher bleibt
frei, 7), --isnet, --keep (Ausgaben der Prozesse behalten, z. B. für compare_figures.py), --part 2/4 (ein Viertel, für CI;
--merge ORDNER… prüft danach, dass zusammen jeder Abschnitt genau einmal lief), --alone (jeder Abschnitt im eigenen
Prozess), --learn (Dauer, Speicher und „läuft allein“ in selftest_parts.json schreiben; mit --alone --new nur für
Abschnitte ohne Eintrag), --profile, --compare TSV, --states PROFILE.TSV (Anfangszustände aus einem Lauf am Stück),
--root ORDNER (Selbsttest eines anderen Arbeitsbaums mit diesem Läufer).

Ergebnis im Ausgabeordner: selftest_report.txt, sections.tsv (Reihenfolge des Quelltexts), failed_*.png, logs/. Rot (Exit 1)
bei jedem FAILED, bei einem Abschnitt ohne oder mit doppelter Zeile, Absturz, Stillstand oder gescheiterter Vorbereitung,
und wenn eine gebaute Oberfläche (Zeichner, NMR-Seite) älter ist als ihre Quellen.
Der volle Lauf in einem Prozess bleibt: python Elucida.py --selftest ORDNER.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

if "--root" in sys.argv[:-1]:                                   # vor dem Import: PARTS.ROOT
    os.environ["ELUCIDA_ROOT"] = str(Path(sys.argv[sys.argv.index("--root") + 1]).resolve())
sys.path.insert(0, str(Path(__file__).resolve().parent))
import selftest_parts as PARTS  # noqa: E402

ROOT = PARTS.ROOT
SMOKE = ROOT / "elucida" / "selftest_smoke.py"
START_S, GROW = 12.0, 1.35      # Start eines Prozesses (Importe, Qt); Zuschlag auf den gemessenen Speicher
DEFAULT_MB, CORE_MB = 2600, 1100   # Speicher eines Prozesses, solange nichts gemessen ist; ohne Fenster
STALL_S, IDLE_S = 900, 300      # hängt: kein Abschnitt fertig so lange (ein Abschnitt braucht höchstens etwa 200 s), oder
                                # so lange unter 1 s Rechenzeit (samt Kindprozessen); beendet und FAILED


# ---------------------------------------------------------------------------- Speicher
def free_gb():
    """Verfügbarer Arbeitsspeicher in GB, unter Windows höchstens so viel wie noch zugesagt werden kann. None = unbekannt."""
    if os.name == "nt":
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (n, ctypes.c_ulonglong) for n in ("total", "free", "page_total", "page_free", "virt", "virt_free", "ext")]
        s = Status()
        s.size = ctypes.sizeof(s)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s))
        return min(s.free, s.page_free) / 2 ** 30
    try:
        import psutil
        return psutil.virtual_memory().available / 2 ** 30
    except ImportError:
        pass
    try:
        m = re.search(r"MemAvailable:\s+(\d+)", Path("/proc/meminfo").read_text())
        return int(m.group(1)) / 2 ** 20 if m else None
    except OSError:
        return None


def tree(pid):
    """(Speicher in MB, Rechenzeit in s) eines Prozesses samt Kindern (venv-Starter, WebEngine). None = unbekannt oder beendet."""
    try:
        import psutil
        p = psutil.Process(pid)
        tot = cpu = 0
        for x in [p, *p.children(recursive=True)]:
            try:
                i, c = x.memory_info(), x.cpu_times()
                tot += getattr(i, "private", i.rss)
                cpu += c.user + c.system
            except psutil.Error:
                pass
        return tot / 2 ** 20, cpu
    except Exception:                                          # noqa: BLE001 - psutil fehlt oder Prozess weg
        return None


def kill(p):
    try:
        import psutil
        for x in psutil.Process(p.pid).children(recursive=True):
            try:
                x.kill()
            except psutil.Error:
                pass
    except Exception:                                          # noqa: BLE001
        pass
    p.kill()
    p.wait()


class Job:
    """Windows: Kinder enden mit dem Läufer (auch wenn er abgebrochen wird); sonst ohne Wirkung."""

    def __init__(self):
        self.h = None
        if os.name != "nt":
            return
        import ctypes
        import ctypes.wintypes as W
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateJobObjectW.restype = W.HANDLE
        k.SetInformationJobObject.argtypes = [W.HANDLE, ctypes.c_int, ctypes.c_void_p, W.DWORD]
        k.AssignProcessToJobObject.argtypes = [W.HANDLE, W.HANDLE]
        self.h = k.CreateJobObjectW(None, None)
        info = (ctypes.c_byte * (144 if sys.maxsize > 2 ** 32 else 112))()    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        ctypes.c_ulong.from_buffer(info, 16).value = 0x2000                     # LimitFlags: KILL_ON_JOB_CLOSE
        k.SetInformationJobObject(self.h, 9, info, len(info))

    def add(self, p):
        if self.h:
            self.k.AssignProcessToJobObject(self.h, int(p._handle))


# ---------------------------------------------------------------------------- Pakete
class Pack:
    """Was ein Prozess ausführt: run = zählende Einheiten, prep = still vorher."""

    def __init__(self, units, run, smoke=False):
        self.units, self.run, self.smoke = units, sorted(run), smoke
        prep = set()
        for i in self.run:
            prep |= PARTS.closure(units, i)
        self.prep = sorted(k for k in prep - set(self.run) if units[k].lines)
        self.core = not smoke and all(units[i].bare for i in self.run + self.prep)
        self.tries, self.name = 0, ""

    def want(self):
        """{(Datei, Zeile): darf mehrfach}, was dieser Prozess melden muss."""
        if self.smoke:
            return {(SMOKE.name, k): False for k in smoke_lines()}
        return {k: loop for i in self.run for k, loop in self.units[i].rows.items()}

    @property
    def lines(self):
        return [k for i in self.run for k in self.units[i].lines]

    @property
    def seconds(self):
        if self.smoke:
            return 90.0
        return START_S + sum(self.units[i].seconds for i in self.run + self.prep)

    @property
    def mb(self):
        known = [self.units[i].mb for i in self.run if self.units[i].mb]
        return max(known) * GROW if known and not self.smoke else CORE_MB if self.core else DEFAULT_MB


def packs(units, chosen, jobs, alone=False):
    """Gewählte Einheiten auf Prozesse verteilen: was sich über teure Vorbereitungen berührt, bleibt zusammen; billige
    Vorbereitungen (bis 25 s) werden lieber wiederholt als dass sie zwei lange Teile aneinanderketten."""
    own = [Pack(units, [i]) for i in chosen]
    if alone:
        return own
    need = {i: {k for k in PARTS.closure(units, i) if units[k].lines} for i in chosen}
    cost = {i: sum(units[k].seconds for k in need[i]) for i in chosen}
    total = sum(units[i].seconds for i in chosen)
    size = min(240.0, max(60.0, total / (jobs * 3)))          # Zielgröße: genug Pakete zum Ausgleichen
    first = next(i for i, u in enumerate(units) if u.lines)
    group = {i: i for i in chosen}

    def root(i):
        while group[i] != i:
            i = group[i]
        return i
    for i in chosen:
        if cost[i] > 25:
            for k in need[i] - {first}:
                if k in group:
                    group[root(i)] = root(k)
    # ohne gewählte Vorgänger, aber mit derselben teuren Vorbereitung (z. B. --group): auch zusammen
    seen = {}
    for i in chosen:
        for k in need[i] - {first}:
            if units[k].seconds > 25 and k not in group:
                group[root(i)] = root(seen.setdefault(k, i))
    parts = {}
    for i in chosen:
        parts.setdefault(root(i), []).append(i)
    out, before, after = [], {}, {}
    lines = [i for i, u in enumerate(units) if u.lines]
    for x, y in zip(lines, lines[1:]):
        if units[x].group == units[y].group:
            before[y], after[x] = x, y
    for core in (True, False):
        todo = [p for p in (Pack(units, v) for v in parts.values()) if p.core == core]
        bins = []
        for p in sorted(todo, key=lambda p: -p.seconds):
            for b in bins:                                     # erstes Paket mit Platz
                t = Pack(units, b.run + p.run)
                # Nachbarn der Gruppe nie in einen Prozess (außer über Abhängigkeiten): braucht ein Abschnitt unerkannt
                # den Zustand des vorigen, fällt das immer auf und nicht nur bei manchen Verteilungen
                near = {k for i in p.run for k in (before.get(i), after.get(i))} & set(b.run + b.prep)
                solo = any(units[i].solo for i in b.run + p.run)
                if t.seconds <= size + START_S and not near and not solo:
                    bins[bins.index(b)] = t
                    break
            else:
                bins.append(p)
        out += bins
    return out


def demo_cache():
    """Gebautes Beispielprojekt über Läufe hinweg (nur für --group/--only): je Quellstand ein Ordner im Temp-Ordner."""
    h = hashlib.sha256(f"2 {sys.version}".encode())                    # 2 = Aufbau der Vorlagen in _DemoPub
    for p in sorted((ROOT / "elucida").rglob("*.py")):
        if not p.name.startswith("selftest"):
            h.update(p.read_bytes())
    for p in sorted((ROOT / "assets").rglob("*")):
        if p.is_file():
            h.update(f"{p.name} {p.stat().st_size}".encode())
    root = Path(tempfile.gettempdir()) / "elucida_selftest_demo"
    root.mkdir(exist_ok=True)
    for old in root.iterdir():                                  # alte Stände nach zwei Tagen weg
        if time.time() - old.stat().st_mtime > 2 * 86400:
            shutil.rmtree(old, ignore_errors=True)
    d = root / h.hexdigest()[:16]
    d.mkdir(exist_ok=True)
    os.utime(d)
    return d


def stale():
    """Gebaute Oberflächen (assets/reshiki, assets/opennmr; nicht im Repo), die nicht zu ihren Quellen passen: Abschnitte
    mit Zeichenfläche oder NMR-Seite prüften dann eine alte Fassung. -> Meldungen; der Lauf gilt damit als rot."""
    import importlib.util
    res = []
    for name in ("build_drawing", "build_nmr"):
        f = ROOT / "tools" / f"{name}.py"
        if not f.exists():
            continue
        spec = importlib.util.spec_from_file_location(name, f)
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        mark, text = m.TARGET / "BUILD", lambda p: p.read_bytes().replace(b"\r\n", b"\n")
        good = mark.is_file() and mark.read_text(encoding="utf-8").strip() == m.stamp()
        if not good and name == "build_drawing" and mark.is_file():     # Quellen einzeln kopiert, Stempel alt: Inhalt zählt
            pack = m.TARGET / "editor" / "package.json"
            good = pack.is_file() and json.loads(pack.read_text(encoding="utf-8"))["version"] == m.VERSION and all(
                (m.TARGET / p.name).is_file() and text(m.TARGET / p.name) == text(p) for p in m.SOURCE.iterdir())
        if not good:
            res.append(f"assets/{m.TARGET.name} is {'older than its sources' if mark.is_file() else 'missing'}: "
                       f"run tools/{name}.py (sections with this page do not count as proof)")
    return res


# ---------------------------------------------------------------------------- Lauf
class Run:
    def __init__(self, a, units, needs, code):
        self.a, self.units, self.needs, self.out = a, units, needs, Path(a.out).resolve()
        self.logs = self.out / "logs"
        self.code = self.out / "parts.bin"
        self.code.write_bytes(code)
        # voller Lauf: Beispielprojekt in diesem Lauf einmal bauen; Teilläufe nehmen das des letzten gleichen Standes
        self.demo = demo_cache() if a.group or a.only or a.alone else self.out / "demo"
        self.job, self.live, self.done, self.peak = Job(), [], [], {}
        self.t0 = time.perf_counter()

    def say(self, text):
        print(f"[{time.perf_counter() - self.t0:6.0f} s] {text}".encode("ascii", "replace").decode(), flush=True)

    def start(self, p):
        d = p.dir = self.out / p.name
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        lines = {k for i in p.prep for k in self.units[i].lines}
        groups = {self.units[i].group for i in p.run + p.prep} | {"start"}
        (d / "spec.json").write_text(json.dumps(dict(
            out=str(d), code=str(self.code), run=p.lines, prep=sorted(lines), groups=sorted(groups), smoke=p.smoke,
            shown=[k for i in p.run + p.prep if self.units[i].shown for k in self.units[i].lines],
            open=[self.units[i].lines[0] for i in p.run + p.prep if self.units[i].demo],
            whole={self.units[i].group: self.units[i].lines[0] for i in p.run + p.prep if self.units[i].whole},
            states={self.units[i].lines[0]: self.units[i].state for i in p.run + p.prep if self.units[i].state},
            isnet=self.a.isnet, profile=self.a.profile, demo=str(self.demo))), encoding="utf-8")
        env = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1", PYTHONFAULTHANDLER="1")
        env.setdefault("QT_QPA_PLATFORM", "offscreen")
        p.log = open(self.logs / f"{p.name}.log", "wb")
        flags = dict(creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS) if os.name == "nt" else {}
        p.proc = subprocess.Popen([sys.executable, str(Path(PARTS.__file__)), str(d / "spec.json")], cwd=ROOT, env=env,
                                  stdin=subprocess.DEVNULL, stdout=p.log, stderr=subprocess.STDOUT, **flags)
        self.job.add(p.proc)
        p.t0 = p.seen = p.busy = time.perf_counter()
        p.cpu = 0.0
        p.mark, p.used, p.max, p.why = "", 0.0, 0.0, ""
        self.live.append(p)
        self.say(f"start {p.name}: {'smoke' if p.smoke else str(len(p.run)) + ' section(s)'}"
                 f"{', no window' if p.core else ''}, about {p.seconds:.0f} s ({len(self.live)} running)")

    def room(self, p):
        """Passt p in den Speicher? Laufende Prozesse wachsen noch bis zu ihrem Bedarf."""
        if len(self.live) >= self.a.jobs:
            return False
        f = free_gb()
        if f is None:
            return True
        if not self.live:                                      # der erste: so viel muss beim Start frei sein
            return f >= self.a.free
        grow = sum(max(0.0, q.mb - q.used) for q in self.live) / 1024
        return f - grow - p.mb / 1024 >= self.a.free

    def watch(self, p):
        now = time.perf_counter()
        load = tree(p.proc.pid)
        if load is None:
            p.used, p.busy = 0.0, now
        else:
            p.used = load[0]
            if abs(load[1] - p.cpu) >= 1:                      # auch kleiner: ein Kindprozess ist fertig
                p.cpu, p.busy = load[1], now
        p.max = max(p.max, p.used)
        try:
            mark = (p.dir / "now.txt").read_text() + f" ({len(rows_of(p.dir))} sections done)"
        except OSError:
            mark = ""
        if mark != p.mark:
            p.mark, p.seen = mark, now
        if now - p.seen > STALL_S or now - p.busy > IDLE_S:
            p.why = f"FAILED: hung, stopped after {now - p.seen:.0f} s without a finished section, {now - p.busy:.0f} s " \
                    f"without computing, at line {p.mark or '?'}"
            kill(p.proc)

    def finish(self, p):
        self.live.remove(p)
        p.log.close()
        p.wall = time.perf_counter() - p.t0
        if p.why == "memory" and p.tries < 3:
            return False
        self.done.append(p)
        if self.a.learn:                                       # sofort: ein abgebrochener Messlauf verliert nichts
            learn([p], self.units, self.a.alone)
        rows = rows_of(p.dir)
        bad = sum(r[4] == "FAILED" for r in rows)
        self.say(f"done  {p.name}: {len(rows)} line(s), {bad} FAILED, {p.wall:.0f} s, {p.max / 1024:.1f} GB, "
                 f"exit {p.proc.returncode}{' ' + p.why if p.why else ''}")
        return True

    def go(self, todo):
        todo = sorted(todo, key=lambda p: (not p.core, -p.seconds))       # Stufe ohne Fenster zuerst, sonst lange zuerst
        for n, p in enumerate(todo):
            p.name = f"p{n + 1:03d}"
        waited = 0
        while todo or self.live:
            for p in list(self.live):
                if p.proc.poll() is None:
                    self.watch(p)
                if p.proc.poll() is not None and not self.finish(p):
                    todo.insert(0, p)
            f = free_gb()
            if f is not None and f < 1.8 and len(self.live) > 1:           # Notbremse: jüngster Prozess später noch einmal
                p = max(self.live, key=lambda q: q.t0)
                p.why, p.tries = "memory", p.tries + 1
                self.say(f"memory low ({f:.1f} GB free): {p.name} stopped, runs again later")
                kill(p.proc)
                continue
            nxt = next((p for p in todo if self.room(p)), None)
            if nxt is not None:
                todo.remove(nxt)
                self.start(nxt)
                waited = 0
                time.sleep(0.5)
                continue
            if todo and not self.live:
                waited += 1
                if waited % 60 == 1:
                    self.say(f"waiting for memory: {f or 0:.1f} GB free, {self.a.free:g} GB stay free, "
                             f"{todo[0].mb / 1024:.1f} GB needed")
            time.sleep(1.0)


def rows_of(folder):
    """Ergebniszeilen eines Prozesses: [Datei, Zeile, Titel, Sekunden, Stand]"""
    try:
        t = (folder / "rows.tsv").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [r for r in (x.split("\t") for x in t) if len(r) == 5 and r[1] != "0"]


def smoke_lines():
    return [n.lineno for n in ast.walk(ast.parse(SMOKE.read_text(encoding="utf-8"))) if PARTS._is_section(n)]


def order(src):
    """Reihenfolge der Dateien im Bericht: Rauchtest, selftest.py, dann die eigenen Dateien der Gruppen."""
    return 0 if src == SMOKE.name else 1 if src == PARTS.SOURCE.name else 2


def silent(log):
    """Erster Fehler in einer von Qt gerufenen Methode (`paintEvent`, `eventFilter` …) in einem Protokoll, sonst None."""
    try:
        text = log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    i = text.find("Error calling Python override of ")
    if i < 0:
        return None
    last = next((x for x in text[i:].splitlines()[1:] if re.match(r"[A-Za-z_.]*(Error|Exception)\b", x)), "")
    return f"{text[i + 33:].split('(', 1)[0]}: {last}"[:300]


def judge(packed, units):
    """-> (Zeilen in Quelltextreihenfolge, Fehlerliste)."""
    rows, bad, per = [], [], {}
    for p in packed:
        got = rows_of(p.dir)
        try:
            res = json.loads((p.dir / "worker.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            res = None
        for r in got:
            rows.append(((order(r[0]), r[0]), int(r[1]), r[2], float(r[3]), r[4], p.name))
            per.setdefault((r[0], int(r[1])), []).append(p.name)
        if res is None:
            now = (p.dir / "now.txt").read_text() if (p.dir / "now.txt").exists() else "start"
            bad.append(f"{p.name}: process ended without a result (exit {p.proc.returncode}{', ' + p.why if p.why else ''}), "
                       f"last section line {now}; log {p.name}.log")
        else:
            bad += [f"{p.name}: preparation failed: {t}" for t in res["prep_failed"]]
            if res["end"]:
                bad.append(f"{p.name}: end of process: {res['end']}")
            if res["code"] and not any(r[4] == "FAILED" for r in got):
                bad.append(f"{p.name}: exit {res['code']} without a FAILED section; see {p.name}.log")
            elif p.proc.returncode not in (0, res["code"], 3):
                bad.append(f"{p.name}: crash while quitting (exit {p.proc.returncode})")
        quiet = silent(p.dir.parent / "logs" / f"{p.name}.log")
        if quiet:                                          # Fehler beim Zeichnen: Qt meldet sie nur, das Bild fehlt oder die App stürzt ab
            bad.append(f"{p.name}: error inside a Qt callback, see {p.name}.log: {quiet}")
        want = p.want()
        for key, loop in want.items():
            n = per.get(key, []).count(p.name)
            if n == 0:
                bad.append(f"{p.name}: section at {key[0]}:{key[1]} did not run")
            elif n > 1 and not loop:
                bad.append(f"{p.name}: section at {key[0]}:{key[1]} ran {n} times")
        open_ = [units[i].key for i in p.run if units[i].whole and not units[i].ext]   # Gruppe, deren Abschnitte unbekannt sind
        extra = [r for r in got if (r[0], int(r[1])) not in want]
        if open_ and not extra:
            bad.append(f"{p.name}: {', '.join(open_)} reported no section")
        for r in extra if not open_ else ():
            bad.append(f"{p.name}: {r[0]}:{r[1]} was not planned here")
    for key, names in per.items():
        if len(set(names)) > 1:
            bad.append(f"{key[0]}:{key[1]} ran in {', '.join(sorted(set(names)))}")
    bad += [f"FAILED {r[0][1]}:{r[1]} ({r[5]}): {r[2]}" for r in sorted(rows) if r[4] == "FAILED"]
    return sorted(rows), bad


def main(argv=None):
    ap = argparse.ArgumentParser(description="Selbsttest in mehreren Prozessen", allow_abbrev=False)
    ap.add_argument("--out", default="selftest_out")
    ap.add_argument("--group")
    ap.add_argument("--only", action="append")
    ap.add_argument("--jobs", type=int, default=0)
    ap.add_argument("--free", type=float, default=7.0)
    ap.add_argument("--part")
    ap.add_argument("--merge", nargs="+")
    ap.add_argument("--compare")
    ap.add_argument("--states")
    ap.add_argument("--root")
    for n in ("core", "list", "isnet", "keep", "alone", "learn", "profile", "new"):
        ap.add_argument(f"--{n}", action="store_true")
    a = ap.parse_args(argv)
    if a.merge:
        return merge(a)
    if a.states:
        return states(Path(a.states))
    a.jobs = a.jobs or max(1, (os.cpu_count() or 2) // 2)
    units, needs, tree = PARTS.analyse(trust=a.learn)
    chosen = [i for i, u in enumerate(units) if u.lines]
    smoke = True
    if a.group:
        g = set(a.group.split(","))
        names = {u.group for u in units} | {"smoke"}
        if not g <= names:
            print(f"unknown group(s) {', '.join(sorted(g - names))}; groups: {', '.join(sorted(names))}")
            return 2
        chosen, smoke = [i for i in chosen if units[i].group in g], "smoke" in g
    if a.only:
        text = PARTS.SOURCE.read_text(encoding="utf-8").split("\n")
        chosen = [i for i in chosen if any(
            o in units[i].key or (o.isdigit() and units[i].line <= int(o) <= units[i].end)
            or o in "\n".join(text[units[i].line - 1:units[i].end])
            or any(o.startswith(f) or o in (ROOT / "elucida" / f).read_text(encoding="utf-8") for f, _ in units[i].ext)   # eigene Datei
            for o in a.only)]
        smoke = False
    if a.new:
        chosen, smoke = [i for i in chosen if not units[i].sure], False
    if a.core:
        chosen, smoke = [i for i in chosen if Pack(units, [i]).core and units[i].seconds < 60], False   # schnelle Rückmeldung
    if a.list:
        for i in chosen:
            u = units[i]
            pre = [str(units[k].line) for k in sorted(PARTS.closure(units, i)) if units[k].lines]
            print(f"{u.line:6d} {u.seconds:6.1f} s {'ok ' if u.known else '?  '}{u.key}" + (f"   <- {' '.join(pre)}" if pre else ""))
        print(f"{len(chosen)} units, {sum(units[i].seconds for i in chosen):.0f} s")
        return 0
    todo = packs(units, chosen, a.jobs, a.alone) + ([Pack(units, [], smoke=True)] if smoke else [])
    if a.part:                                                  # n-ter Teil, gleichmäßig nach Dauer (in jedem Lauf gleich)
        n, m = map(int, a.part.split("/"))
        load = [[0.0, []] for _ in range(m)]
        for p in sorted(todo, key=lambda p: (-p.seconds, p.run)):
            b = min(load, key=lambda x: x[0])
            b[0] += p.seconds
            b[1].append(p)
        todo = load[n - 1][1]
    if not todo:
        print("no section matches")
        return 2
    out = Path(a.out).resolve()
    if out.exists() and any(out.iterdir()) and not (out / "sections.tsv").exists() and not (out / "parts.bin").exists():
        print(f"{out} is not an output folder of the selftest")
        return 2
    shutil.rmtree(out, ignore_errors=True)
    (out / "logs").mkdir(parents=True)
    run = Run(a, units, needs, PARTS.compiled(tree))
    old = PARTS.missing(units) + ([] if a.core else stale())
    for x in old:
        run.say(x)
    # neu im Quelltext und noch nicht gemessen: läuft nach dem vorigen Abschnitt seiner Gruppe, wird aber genannt
    fresh = [f"line {units[i].line}: {units[i].key}" for p in todo for i in p.run if not units[i].sure or units[i].window and not units[i].state]
    if fresh:
        run.say(f"{len(fresh)} section(s) without a measured starting state (new or changed first comment), see the report; "
                "measure them with a run in one process (tools/selftest_profile.py) and --states, --learn --alone --new")
    run.say(f"{sum(len(p.run) for p in todo)} section(s){' + smoke' if smoke else ''} in {len(todo)} process(es), at most "
            f"{a.jobs} at a time, {a.free:g} GB stay free; sum of measured times {sum(p.seconds for p in todo):.0f} s")
    try:
        run.go(list(todo))
    except KeyboardInterrupt:
        for p in list(run.live):
            kill(p.proc)
        print("stopped")
        return 130
    rows, bad = judge(run.done, units)
    bad = old + bad
    wall = time.perf_counter() - run.t0
    report(out, rows, bad, wall, run.done, fresh)
    (out / "plan.json").write_text(json.dumps(dict(
        lines=sorted(k for p in run.done for k in p.want()),
        all=sorted([k for u in units for k in u.rows] + [(SMOKE.name, k) for k in smoke_lines()]))), encoding="utf-8")
    for p in run.done:
        for f in p.dir.glob("failed_*.png"):
            shutil.copy2(f, out / f"failed_{p.name}_{f.name[7:]}")
        for n in ("profile.tsv", "samples.txt", "hits.txt", "demo_pub.tsv", "selftest_report.txt"):
            if (p.dir / n).exists():
                shutil.copy2(p.dir / n, run.logs / f"{p.name}_{n}")
        if not a.keep:                                          # ein voller Lauf schreibt sonst rund 6 GB
            shutil.rmtree(p.dir, ignore_errors=True)
    run.code.unlink(missing_ok=True)
    if a.compare:
        bad += compare(Path(a.compare), out / "sections.tsv")
    print(f"{'OK' if not bad else 'FAILED'}: {len(rows)} section(s), {wall:.0f} s, report {out / 'selftest_report.txt'}")
    return 1 if bad else 0


def report(out, rows, bad, wall, done, fresh=()):
    (out / "sections.tsv").write_text("line\ttitle\tseconds\tstatus\n" + "".join(
        f"{r[1]}\t{r[2]}\t{r[3]:.1f}\t{r[4]}\n" for r in rows), encoding="utf-8")
    text = ["Elucida selftest in parts", f"{len(rows)} section(s), {sum(r[4] == 'FAILED' for r in rows)} FAILED, wall {wall:.0f} s, "
            f"sum of sections {sum(r[3] for r in rows):.0f} s, {len(done)} process(es)"]
    text += (["== Problems =="] + bad) if bad else ["no FAILED section"]
    text += (["== Sections without a measured starting state =="] + sorted(fresh)) if fresh else []
    text += ["10 slowest sections:"] + [f"  {r[3]:7.1f} s  {r[0][1]}:{r[1]} {r[4]} {r[2]}" for r in sorted(rows, key=lambda r: -r[3])[:10]]
    red = {r[5] for r in rows if r[4] == "FAILED"}
    for p in (p for p in done if p.name in red):                # ganze Rückverfolgungen aus den Berichten der Prozesse
        try:
            t = (p.dir / "selftest_report.txt").read_text(encoding="utf-8")
            text += [f"-- {p.name} --"] + ["FAILED\n" + x for x in t.split("\nFAILED\n")[1:]]
            for x in re.findall(r"^Traceback \(most recent.*?(?=\n\n|\Z)", t, re.M | re.S):    # auch ins Protokoll der CI
                print(f"-- {p.name} --\n{x[-3000:]}".encode("ascii", "replace").decode())
        except OSError:
            pass
    text += [f"{r[4]}  {r[2]}" for r in rows] + ["OK" if not bad else f"FAILED: {len(bad)} problem(s), see above"]
    (out / "selftest_report.txt").write_text("\n".join(text), encoding="utf-8")
    for p in (p for p in done if p.why):                        # beendet: die letzten Zeilen seines Logs nennen die Stelle
        t = Path(p.log.name).read_text(encoding="utf-8", errors="replace").splitlines()[-60:]
        print("\n".join([f"-- {p.name}, end of log --"] + t).encode("ascii", "replace").decode())
    for b in bad:
        print(b.encode("ascii", "replace").decode())


def learn(done, units, alone):
    """Messwerte in die Tabelle: Dauer und Speicher immer; was ein Abschnitt vorher braucht, nur aus Einzelprozessen:
    [] = nichts außer seinen Namen und Dateien, "window" = das Hauptfenster, "demo" = darin irgendein offenes Projekt
    (dann das Beispiel S3), "prev" = der vorige Abschnitt der Gruppe,
    "group" = alles Frühere der Gruppe; sonst Namen von Abschnitten (von Hand). Ohne "s" = noch nicht bestätigt.
    "solo" = im gemeinsamen Prozess gescheitert (andere Reihenfolge am selben Hauptfenster): bekommt einen eigenen."""
    tab = json.loads(PARTS.TABLE.read_text(encoding="utf-8")) if PARTS.TABLE.exists() else {}
    first = next(i for i, u in enumerate(units) if u.lines)
    for p in done:
        if p.smoke or p.why:
            continue
        rows = rows_of(p.dir)
        try:
            failed = json.loads((p.dir / "worker.json").read_text(encoding="utf-8"))["prep_failed"]
        except (OSError, ValueError):
            continue
        broken = {int(re.search(r"\d+", x)[0]) for x in failed}     # gescheiterte Vorbereitung: gilt für ihre Abschnitte
        for i in p.run:
            u, mine = units[i], [r for r in rows if (r[0], int(r[1])) in units[i].rows]
            good = mine and not any(r[4] == "FAILED" for r in mine) \
                and not broken & {k for n in PARTS.closure(units, i) for k in units[n].lines}
            before = next((k for k in range(i - 1, -1, -1) if units[k].lines and units[k].group == u.group), None)
            lone = alone or before not in {*p.run, *p.prep} - PARTS.closure(units, i)      # der vorige lief nicht mit
            if lone and good and not u.known:
                tab.setdefault(u.key, {})["after"] = []
            elif alone and not good and not u.sure:                # --learn --alone --new prüft danach die nächste Stufe
                e = tab.setdefault(u.key, {})
                step = [[], ["window"], ["demo"], ["prev"], ["group"]]
                now = step.index(e["after"]) if e.get("after") in step else 0
                e["after"] = step[min(max(now, 1 if first in p.prep else 0) + 1, 4)]
            elif not alone and not good:                         # allein prüfen: gestört durch die anderen im Prozess?
                e = tab.setdefault(u.key, {})
                e["solo"] = True
                e.pop("s", None)
            if good:
                e = tab.setdefault(u.key, {})
                e["s"] = round(sum(float(r[3]) for r in mine), 1)
                if len(p.run) == 1:
                    e["mb"] = round(p.max)
    keys = {u.key for u in units}
    save({k: v for k, v in tab.items() if k in keys})


def save(tab):
    PARTS.TABLE.write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(tab[k], ensure_ascii=False)}"
                                              for k in sorted(tab)) + "\n}\n", encoding="utf-8", newline="\n")


def states(path):
    """Anfangszustände aus dem Profil eines Laufs am Stück (tools/selftest_profile.py) in die Tabelle übernehmen."""
    tab, n = json.loads(PARTS.TABLE.read_text(encoding="utf-8")) if PARTS.TABLE.exists() else {}, 0
    head, *rows = [r.split("\t") for r in path.read_text(encoding="utf-8").splitlines()]
    hits = [json.loads(x) for x in path.with_name(path.name.replace("profile.tsv", "hits.txt")).read_text(encoding="utf-8").splitlines()]
    assert len(rows) == len(hits), "profile.tsv and hits.txt differ in length"
    by = {}
    for r, h in zip(rows, hits):                               # hits.txt nennt die Datei zur Zeile; der erste Durchlauf gilt
        by.setdefault((h[0], h[1]), r[head.index("state")])
    for u in PARTS.analyse()[0]:
        s = next((by[k] for k in sorted(u.rows) if k in by), None) if u.lines and u.window else None
        if s:
            s = json.loads(s)
            tab.setdefault(u.key, {})["state"] = f"{int(s['shown'])} {s['size'][0]}x{s['size'][1]} {s['tab'] or '-'} {s['project'] or '-'}"
            n += 1
    save(tab)
    print(f"{n} starting states")
    return 0


def _plain(title):
    """Meldung ohne Messzeiten (Sekunden, Tempo, Speicher); alle anderen Zahlen müssen gleich sein."""
    return re.sub(r"\d+(\.\d+)?(?=\s?(s|ms|MB|kB)\b)", "#", title)


def compare(ref, new):
    """Dieselben Abschnitte und Meldungen wie ein anderer Lauf desselben Standes (z. B. des vollen in einem Prozess)?"""
    a, b = [Counter((_plain(r[1]), r[3]) for r in (x.split("\t") for x in p.read_text(encoding="utf-8").splitlines()[1:])
                    if len(r) == 4 and r[0] != "0") for p in (ref, new)]
    n, m = sum(a.values()), sum(b.values())
    miss = sorted((a - b).elements())
    if m < n / 2:                                               # Teillauf: nur, was hier anders ist
        miss = []
    bad = [f"compare: only in {ref}: {x}" for x in miss] + [f"compare: only here: {x}" for x in sorted((b - a).elements())]
    print(f"compare with {ref}: {n} and {m} section(s), {len(bad)} difference(s)")
    for x in bad:
        print("  " + x.encode("ascii", "replace").decode())
    return bad


def merge(a):
    """Teile (--part) zusammen: jede Zeile genau einmal und kein FAILED."""
    bad, seen, whole = [], {}, None
    for d in map(Path, a.merge):
        try:
            plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
            last = (d / "selftest_report.txt").read_text(encoding="utf-8").splitlines()[-1]
        except (OSError, ValueError, IndexError) as ex:
            bad.append(f"{d}: no result ({ex})")
            continue
        whole = whole or plan["all"]
        if plan["all"] != whole:
            bad.append(f"{d}: other source state")
        for k in plan["lines"]:
            seen.setdefault(tuple(k), []).append(str(d))
        if last != "OK":
            bad.append(f"{d}: {last}")
    for k in whole or []:
        n = len(seen.get(tuple(k), []))
        if n != 1:
            bad.append(f"section at {k[0]}:{k[1]} ran {n} times")
    print("\n".join(bad) or f"OK: {len(whole or [])} section(s), each once")
    return 1 if bad or not whole else 0


if __name__ == "__main__":
    sys.exit(main())
