"""
elucida/app/removal.py - Daten entfernen, rückgängig machbar, samt Dateien (ein Weg für alle Tabs).

Entfernte Dateien der Verbindung wandern nach `.elucida/removed/<Schritt>/<bisheriger Pfad>`, zusammen mit ihren
Begleitdateien. Rückgängig holt sie zurück, bevor der Zustand gesetzt wird; Wiederholen nimmt sie wieder weg. Beim Schließen
(und beim nächsten Öffnen, falls das Programm vorher abbrach) vergleicht `settle` mit der gespeicherten Projektdatei: was sie
noch nennt, kommt zurück, der Rest in den Papierkorb. Endgültig gelöscht wird nie etwas.

Verschoben wird nur, was im Ordner der Verbindung unter `MANAGED` liegt und was kein anderer Eintrag mehr nennt. Dateien
außerhalb und an eigener Stelle im Ordner der Verbindung bleiben unberührt. Der Name einer entfernten Datei bleibt bis zum
Schließen vergeben (`stored`, `project._copy_unique`): Zwischenspeicher hängen am Pfad und zeigten sonst alte Daten.

Aufruf aus einem Tab:  RM.remove(self, [eintrag], aendern, name)       – Zustand wird an Ort und Stelle geändert
                       RM.remove_state(self.main, aendern, name)       – aendern(state) auf einer Kopie, Tabs neu aufgebaut
Beide geben False zurück, wenn nichts geändert wurde (z. B. Datei von einem anderen Programm geöffnet; schon gemeldet).
"""
from __future__ import annotations

import copy
import filecmp
import json
import os
import sys
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QFile, QTimer

WORK, STORE, INDEX = ".elucida", "removed", "index.json"
MANAGED = ("data", "structures", "images")                  # images/: Verbindungen von vor 2.1
SIBLINGS = {                                                 # Begleitdateien gleichen Namens (project.save/import_file)
    ".cdxml": (".svg", ".pdf", ".png", ".tif", ".tiff", ".cdx", ".emf", ".elucida-drawing.json"),
    ".out": (".xyz", ".inp", ".gjf", ".com"), ".log": (".xyz", ".inp", ".gjf", ".com"),
    ".dsc": (".dta", ".ygf", ".xml"), ".dta": (".dsc", ".ygf", ".xml"),
    ".par": (".spc",), ".spc": (".par",)}


def to_trash(path) -> bool:
    """In den Papierkorb (der Selbsttest ersetzt diese Funktion)."""
    return bool(QFile.moveToTrash(str(path)))


# -- Pfade im Zustand ---------------------------------------------------------------------------------------------
def _long(p) -> str:
    """Windows: auch Pfade über 260 Zeichen (der Ordner `removed/<Schritt>` verlängert sie)."""
    p = os.path.abspath(p)
    return "\\\\?\\" + p if sys.platform == "win32" and not p.startswith("\\\\") else p


def _key(rel) -> str:
    return os.path.normcase(os.path.normpath(str(rel)))


def _tool_dirs():
    from elucida.app import project as PRJ
    return {_key("data/" + s) for s in PRJ.DATA_SUB.values()}


def _roots(pdir):
    return {os.path.normcase(os.path.normpath(str(p))) + os.sep for p in (Path(pdir).absolute(), Path(pdir).resolve())}


def refs(state, pdir) -> Counter:
    """Jeder Pfad unter MANAGED irgendwo im Zustand (Werte und Schlüssel) mit seiner Anzahl: {Pfad: n}. Ohne Liste der
    Stellen: ein vergessener Verweis hält die Datei fest, statt dass sie verschwindet."""
    out, names, todo = Counter(), {}, [state]
    roots, tools = _roots(pdir), _tool_dirs()
    while todo:
        v = todo.pop()
        if isinstance(v, dict):
            todo.extend(v.values())
            todo.extend(k for k in v if isinstance(k, str))
        elif isinstance(v, (list, tuple)):
            todo.extend(x for x in v if isinstance(x, (str, dict, list, tuple)))
        elif isinstance(v, (str, os.PathLike)):
            v = str(v)
            if not 2 < len(v) < 2000 or not ("/" in v or "\\" in v) or "\n" in v:
                continue
            p = os.path.normpath(v)
            if os.path.isabs(p):
                low = os.path.normcase(p)
                root = next((r for r in roots if low.startswith(r)), None)
                if root is None:
                    continue
                p = p[len(root):]
            head = p.split(os.sep, 1)
            if len(head) < 2 or head[0].lower() not in MANAGED or _key(p) in tools:
                continue
            out[names.setdefault(_key(p), p)] += 1
    return out


def companions(path) -> list:
    """Begleitdateien neben einer Datei (gleicher Name, Endung nach SIBLINGS; Groß-/Kleinschreibung egal)."""
    p = Path(path)
    want = SIBLINGS.get(p.suffix.lower())
    if not want or not p.parent.is_dir():
        return []
    stem = p.stem.lower()
    names = {stem + s for s in want}
    return sorted(q for q in p.parent.iterdir() if q.name.lower() in names and q.name.lower() != p.name.lower())


def _closure(pdir, rels):
    """Schlüssel aller genannten Dateien und ihrer vorhandenen Begleitdateien."""
    out = set()
    for r in rels:
        out.add(_key(r))
        out.update(_key(os.path.join(os.path.dirname(r), c.name)) for c in companions(Path(pdir) / r))
    return out


def _hit(rel, need) -> bool:
    """rel wird gebraucht: selbst genannt, liegt in einem genannten Ordner oder enthält etwas Genanntes."""
    k = _key(rel)
    if k in need or any(n.startswith(k + os.sep) for n in need):
        return True
    up = os.path.dirname(k)
    while up and up != k:                                    # ein Laufwerk ist sein eigener Ordner
        if up in need:
            return True
        k, up = up, os.path.dirname(up)
    return False


# -- Ablage .elucida/removed ----------------------------------------------------------------------------------------
def store_dir(pdir) -> Path:
    return Path(pdir) / WORK / STORE


def steps(pdir) -> list:
    d = store_dir(pdir)
    return sorted((s for s in d.iterdir() if s.is_dir()), key=lambda s: s.name) if d.is_dir() else []


def _groups(step) -> list:
    """[[Datei, Begleitdatei …]] eines Schritts; ohne lesbares Verzeichnis jede Datei einzeln."""
    try:
        data = json.loads((step / INDEX).read_text(encoding="utf-8"))
        if isinstance(data, list) and all(isinstance(g, list) and all(isinstance(r, str) for r in g) for g in data):
            return data
    except (OSError, ValueError):
        pass
    return [[f.relative_to(step).as_posix()] for f in sorted(step.rglob("*")) if f.is_file() and f != step / INDEX]


def stored(target) -> Path | None:
    """Entfernte Datei (oder Ordner), die bis zum Schließen noch den Namen `target` belegt, sonst None."""
    target = Path(target)
    for pdir in target.parents:
        if store_dir(pdir).is_dir():
            rel = target.relative_to(pdir)
            return next((s / rel for s in reversed(steps(pdir)) if (s / rel).exists()), None)
        if (pdir / WORK).is_dir():
            return None
    return None


def _move(src, dst):
    Path(_long(Path(dst).parent)).mkdir(parents=True, exist_ok=True)
    os.rename(_long(src), _long(dst))                       # nie überschreibend unter Windows; Ziel vorher geprüft


def _drop_empty(step):
    """Leeren Schritt wegräumen (nur eigene leere Ordner und das eigene Verzeichnis)."""
    if any(f.is_file() and f != step / INDEX for f in step.rglob("*")):
        return
    if any((step / r).exists() for g in _groups(step) for r in g):   # verschobener leerer Ordner
        return
    try:
        (step / INDEX).unlink(missing_ok=True)
        for d in sorted((x for x in step.rglob("*") if x.is_dir()), key=lambda x: -len(x.parts)):
            d.rmdir()
        step.rmdir()
        if not any(step.parent.iterdir()):
            step.parent.rmdir()
    except OSError:
        pass                                                # leerer Ordner bleibt bis zum nächsten Mal


def _undo_moves(done):
    for src, dst in reversed(done):
        os.rename(_long(dst), _long(src))


def take_out(pdir, groups):
    """Dateigruppen ablegen: alle oder keine. OSError, wenn eine gesperrt ist (alles liegt dann wieder wie vorher)."""
    pdir = Path(pdir)
    groups = [g for g in ([r for r in g if (pdir / r).exists()] for g in groups) if g]
    if not groups:
        return
    from elucida.app import project as PRJ
    d = PRJ.work_dir(pdir, STORE)
    n = max((int(s.name) for s in steps(pdir) if s.name.isdigit()), default=0) + 1
    step = d / f"{n:04d}"
    step.mkdir()
    (step / INDEX).write_text(json.dumps(groups, ensure_ascii=False, indent=1), encoding="utf-8")   # zuerst: Abbruch mittendrin
    done = []
    try:
        for r in (r for g in groups for r in g):
            _move(pdir / r, step / r)
            done.append((pdir / r, step / r))
    except OSError:
        _undo_moves(done)
        _drop_empty(step)
        raise


def _blank_drawing(p) -> bool:
    """Leere Zeichenvorlage, die das Programm am alten Platz neu angelegt hat (`project.ensure_templates`)."""
    from elucida.app import project as PRJ
    return p.suffix.lower() == ".cdxml" and p.is_file() and not PRJ.cdxml_has_content(p)


def bring_back(pdir, need) -> list:
    """Alles Abgelegte, das `need` (Schlüssel) nennt, samt Begleitdateien zurück an seinen Platz: alles oder nichts.
    -> [Gruppe]; OSError, wenn etwas gesperrt ist. Liegt am alten Platz inzwischen anderes, bleibt beides, wo es ist."""
    pdir, done, out = Path(pdir), [], []
    try:
        for step in reversed(steps(pdir)):
            for g in _groups(step):
                here = [r for r in g if (step / r).exists()]
                if not here or not any(_hit(r, need) for r in g):
                    continue
                moved = []
                for r in here:
                    if (pdir / r).exists():
                        if not _blank_drawing(pdir / r):
                            continue
                        (pdir / r).unlink()
                    _move(step / r, pdir / r)
                    done.append((step / r, pdir / r))
                    moved.append(r)
                if moved:
                    out.append(moved)
    except OSError:
        _undo_moves(done)
        raise
    for step in steps(pdir):
        _drop_empty(step)
    return out


def fetch(target):
    """Dieselbe Datei wird neu geladen: ihre abgelegte Gruppe zurückholen (`project._copy_unique`)."""
    for pdir in Path(target).parents:
        if store_dir(pdir).is_dir():
            bring_back(pdir, {_key(Path(target).relative_to(pdir))})
            return


def _same(a, b) -> bool:
    a, b = Path(a), Path(b)
    if a.is_dir() or b.is_dir():
        return a.is_dir() and b.is_dir() and [f.relative_to(a) for f in sorted(a.rglob("*"))] == \
            [f.relative_to(b) for f in sorted(b.rglob("*"))] and all(
                filecmp.cmp(f, b / f.relative_to(a), shallow=False) for f in a.rglob("*") if f.is_file())
    return filecmp.cmp(a, b, shallow=False)


def settle(pdir, state):
    """Aufräumen beim Schließen und Öffnen nach dem gespeicherten Zustand: noch Genanntes zurück an seinen Platz (Abbruch
    vor dem Speichern), der Rest in den Papierkorb, von seinem alten Platz aus („Wiederherstellen“ legt ihn dorthin).
    -> (zurück, Papierkorb, geblieben) als Pfadlisten; was gesperrt ist oder keinen Papierkorb hat, bleibt abgelegt."""
    pdir = Path(pdir)
    if not steps(pdir):
        return [], [], []
    need = {_key(r) for r in refs(state, pdir)}
    back, gone, left = [], [], []
    try:
        for g in bring_back(pdir, need):
            back += g
    except OSError:
        pass                                                # die betroffenen Gruppen stehen unten als „geblieben“
    for step in steps(pdir):
        for g in _groups(step):
            wanted = any(_hit(r, need) for r in g)
            for r in g:
                src, dst = step / r, pdir / r
                if not src.exists():
                    continue
                try:
                    if wanted and not (dst.exists() and _same(src, dst)):
                        ok = False                          # wird noch gebraucht, Platz anders belegt: nichts anfassen
                    elif dst.exists():
                        ok = to_trash(src)
                    else:
                        _move(src, dst)
                        ok = to_trash(dst)
                        if not ok:
                            _move(dst, src)
                except OSError:
                    ok = False
                (gone if ok else left).append(r)
        _drop_empty(step)
    return back, gone, left


# -- Schritt im Hauptfenster --------------------------------------------------------------------------------------------
class Removal:
    """Entfernen als ein Rückgängig-Schritt mit Dateien; gehört dem Hauptfenster (`main.removal`)."""

    def __init__(self, main):
        self.main, self.busy, self.back = main, False, []   # back: zurückgeholte Gruppen, die „Wiederholen“ wieder wegnimmt
        self.end = QTimer(main, singleShot=True, interval=200)   # Vorgaben beim ersten Zeichnen gehören zum selben Schritt
        self.end.timeout.connect(main._end_restore)
        self.loaded = QTimer(main, singleShot=True, interval=200)   # ebenso nach dem Öffnen einer Verbindung
        self.loaded.timeout.connect(main._after_load)

    @property
    def pdir(self):
        return Path(self.main.project_dir).resolve() if self.main.project_dir else None

    def reset(self):
        """Andere Verbindung oder neuer Schritt nach Rückgängig: es gibt nichts mehr zu wiederholen."""
        self.back = []

    def finish(self):
        """Ausstehenden Abschluss eines Schritts sofort ausführen (Schließen, nächstes Entfernen): solange speichert nichts."""
        if self.end.isActive():
            self.end.stop()
            self.main._end_restore()

    def _failed(self, ex):
        from elucida.app.i18n import T
        name = Path(str(getattr(ex, "filename", None) or "").replace("\\\\?\\", "")).name
        locked = isinstance(ex, PermissionError)
        self.main.error(T("rm_locked", name=name) if locked else T("rm_failed", name=name, e=ex.strerror or ex))
        return False

    def _plan(self, before: Counter, after: Counter):
        """Dateigruppen, die `after` nicht mehr nennt; was dort gebraucht wird (auch als Begleitdatei), bleibt."""
        pdir = self.pdir
        if pdir is None:
            return []
        need = _closure(pdir, after)
        lost = sorted((r for r in before if not after.get(r)), key=lambda r: (r.count(os.sep), r))
        out, seen = [], set()
        for r in lost:
            if _hit(r, need) or _hit(r, seen):
                continue
            g = [r] + [os.path.join(os.path.dirname(r), c.name) for c in companions(pdir / r)]
            g = [x for x in g if x == r or not _hit(x, need) and not _hit(x, seen)]
            seen.update(_key(x) for x in g)
            out.append(g)
        return self._whole_folders(out, need)

    def _whole_folders(self, groups, need):
        """Exportierte Seiten eines MNova-Dokuments liegen mit `manifest.json` in einem eigenen Ordner: braucht den niemand mehr,
        geht er als Ganzes."""
        out, done = [], set()
        for g in groups:
            d = os.path.dirname(g[0])
            if (self.pdir / d / "manifest.json").is_file() and not _hit(d, need):
                if d not in done:
                    out.append([d])
                done.add(d)
            else:
                out.append(g)
        return out

    def _ready(self):
        """Laufende Eingaben gehören vor den Schritt. False: gerade nicht möglich."""
        m = self.main
        if self.end.isActive():                             # gleich nach Rückgängig oder einem anderen Entfernen
            m._flush_edits()                                # ausstehendes Zeichnen gehört noch zu jenem Schritt
            self.finish()
        if self.loaded.isActive() and not m.__dict__.get("_demo_building"):      # gleich nach dem Öffnen
            m._flush_edits()
            self.loaded.stop()
            m._after_load()
        if m._restoring or self.busy or not m.save_drawings():
            return False
        m._flush_edits()
        m.push_undo()
        return True

    def _done(self, name, tell, shared=()):
        """Meldung mit „Rückgängig“; shared: Dateien, die ein anderer Eintrag noch braucht."""
        from elucida.app.i18n import T
        if tell:
            text = tell if isinstance(tell, str) else T("pan_removed", name=name)
            if shared:
                text += " " + T("rm_shared")
            self.main.notify(text, [(T("act_undo"), self.main.undo)])
        return True

    def remove(self, gone, change, name="", tell=True):
        """gone: Einträge (oder Pfade), die aus dem Zustand verschwinden; change() ändert Zustand und Oberfläche. Die Dateien
        gehen zuerst: ist eine gesperrt, wird gar nichts geändert."""
        m = self.main
        if self.busy:                                       # Teil eines anderen Schritts
            change()
            return True
        if not self._ready():
            return False
        before = refs(m.get_state(), self.pdir) if self.pdir else Counter()
        mine = refs(gone, self.pdir) if self.pdir else Counter()
        try:
            if self.pdir:
                take_out(self.pdir, self._plan(before, before - mine))
        except OSError as ex:
            return self._failed(ex)
        self.busy = True
        try:
            change()
            for key in (None,) + m._TAB_BUILD_ORDER:          # ausstehendes Zeichnen gehört zu diesem Schritt
                t = m if key is None else m.__dict__.get(m._tab_spec(key)[0])
                timer = getattr(t, "timer", None) if t is not None and key != "syn" else None
                if hasattr(timer, "isActive") and timer.isActive():
                    timer.stop()
                    t.render()
        finally:
            self.busy = False
            if self.pdir:
                self._check(before)
        m.push_undo()
        shared = [r for r in mine if self.pdir and (self.pdir / r).exists()]
        return self._done(name, tell, shared)

    def _check(self, before):
        """Nach der Änderung gilt der Zustand selbst: was er doch noch nennt, kommt zurück; was mit weggefallen ist
        (Verweise, die `gone` nicht kannte), geht auch."""
        now = refs(self.main.get_state(), self.pdir)
        try:
            bring_back(self.pdir, {_key(r) for r in now})
            take_out(self.pdir, self._plan(before, now))
        except OSError as ex:                               # Datei bleibt liegen, der Eintrag ist weg: nur vermerken
            self.main.log_signal.emit(f"  {ex}")

    def remove_state(self, change, name="", tell=True, ready=None):
        """Wie `remove`, aber change(state) ändert eine Kopie des Zustands; betroffene Tabs werden wie beim Rückgängig neu
        aufgebaut. Für alles ohne eigenen Weg in der Oberfläche. ready(): nach dem Verschieben, vor dem Neuaufbau."""
        m = self.main
        if not self._ready():
            return False
        state = json.loads(m._snap())
        new = copy.deepcopy(state)
        if change(new) is False or new == state:
            return False
        if self.pdir:
            try:
                take_out(self.pdir, self._plan(refs(state, self.pdir), refs(new, self.pdir)))
            except OSError as ex:
                return self._failed(ex)
        if ready:
            ready()
        m._restoring, m._series_kept = True, None
        try:
            m.set_state(new, partial=True)
        finally:
            m._restoring = False
        m.push_undo()
        m._restoring = True
        self.end.start()
        return self._done(name, tell)

    def before_restore(self, snap, redo=False):
        """Vor `set_state` beim Rückgängig/Wiederholen: gebrauchte Dateien zurück, beim Wiederholen die entfernten wieder
        weg. False: gesperrt, nichts geändert (gemeldet)."""
        pdir = self.pdir
        if pdir is None or not (steps(pdir) or redo and self.back):
            return True
        if not self.main.save_drawings():
            return False
        after = refs(json.loads(snap), pdir)
        need = {_key(r) for r in after}
        try:
            back = bring_back(pdir, need)
        except OSError as ex:
            return self._failed(ex)
        if redo:
            full = _closure(pdir, after)
            again = [g for g in ([r for r in g if not _hit(r, full)] for g in self.back) if g]
            try:
                take_out(pdir, again)
            except OSError as ex:
                try:
                    take_out(pdir, back)
                except OSError:
                    pass
                return self._failed(ex)
            self.back = [g for g in self.back if any(_hit(r, full) for r in g)]
        self.back += [g for g in back if g not in self.back]
        for r in after:                                     # nie still: der Eintrag käme ohne seine Datei wieder
            if not (pdir / r).exists():
                from elucida.app.i18n import T
                self.main.log_signal.emit("  " + T("missing_file", p=str(pdir / r)))
        for key in self.main._cd_kinds:                     # zurückgeholte Zeichnung wieder überwachen
            if Path(key).exists() and key not in self.main.cd_watch.files():
                self.main.cd_watch.addPath(key)
        return True

    def settle(self, pdir, state=None):
        """Verbindung geschlossen oder geöffnet: Ablage nach der gespeicherten Projektdatei aufräumen."""
        from elucida.app import project as PRJ
        from elucida.app.i18n import T
        self.reset()
        if not pdir or not steps(pdir):
            return
        try:
            back, gone, left = settle(pdir, PRJ.load(pdir) if state is None else state)
        except Exception as ex:                             # Projektdatei nicht lesbar: nichts anfassen
            self.main.log_signal.emit(f"{T('err_title')}: {ex}")
            return
        if back or gone:
            cache, paths = self.main.extra_cache, {_key(Path(pdir).resolve() / r) for r in back + gone}
            for k in [k for k in cache if _names(k, paths)]:
                del cache[k]
        for key, items in (("rm_back", back), ("rm_trashed", gone), ("rm_left", left)):
            if items:
                self.main.log_signal.emit("  " + T(key, names=", ".join(sorted(Path(r).name for r in items))))


def _names(key, paths):
    """Nennt ein Schlüssel des Zwischenspeichers eine dieser Dateien (oder etwas in einem dieser Ordner)?"""
    if isinstance(key, (tuple, list)):
        return any(_names(k, paths) for k in key)
    return isinstance(key, str) and ("/" in key or "\\" in key) and _hit(key, paths)


def remove(tab, gone, change, name="", tell=True):
    """Entfernen aus einem Tab. Ohne Hauptfenster (Vergleich, Reaktionspfad) nur die Änderung, ihr Verlauf ist ein eigener."""
    r = getattr(tab.main, "removal", None)
    if r is None:
        from elucida.app.i18n import T
        change()
        timer = getattr(tab, "timer", None)
        if timer is not None and timer.isActive():          # sofort: ein Schritt für „Rückgängig“
            timer.stop()
            tab.render()
        if tell and hasattr(tab, "tell"):                    # die bisherige Spalte sagt dort nichts
            tab.tell(tell if isinstance(tell, str) else T("pan_removed", name=name), links=[(T("act_undo"), tab.main.undo)])
        return True
    return r.remove(gone, change, name, tell)


def remove_state(main, change, name="", tell=True, ready=None):
    r = getattr(main, "removal", None)
    return bool(r) and r.remove_state(change, name, tell, ready)


def pick_menu(button, items, every=None):
    """Knopf „Entfernen“ für mehrere Dateien: eine sofort, sonst Menü. items: [(Name, Funktion)], every: alle zusammen."""
    from PySide6.QtWidgets import QMenu
    from elucida.app import style as STYLE
    from elucida.app.i18n import T
    if len(items) == 1:
        return items[0][1]()
    m = QMenu(button)
    for name, fn in items:
        m.addAction(STYLE.icon("trash"), T("rm_file_named", name=name), fn)
    if every and items:
        m.addSeparator()
        m.addAction(STYLE.icon("trash"), T("rm_all_files"), every)
    if items:
        m.popup(button.mapToGlobal(button.rect().bottomLeft()))
