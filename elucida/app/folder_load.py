"""Aus dem bestätigten Plan (`folder_import.Plan`) Verbindungen machen oder Dateien in die offene laden. Gelesen und kopiert
wird ausschließlich mit den Ladern der Tabs, wie beim Ablegen von Hand: dasselbe Ergebnis, dieselben Meldungen.

Jeder Weg ist ein Generator: er gibt zwischen zwei Dateien die Kontrolle ab (Fortschritt, „Abbrechen“) und sagt, worauf er
wartet. Ganz oder gar nicht: neue Verbindungen entstehen in einem versteckten Ordner neben dem Ziel und rücken erst am Ende an
ihren Platz; in der offenen Verbindung stellt ein Abbruch Zustand und Dateien von vorher wieder her."""
from __future__ import annotations

import json
import os
import re
import shutil
import traceback
import uuid
from contextlib import contextmanager, suppress
from pathlib import Path

import yaml
from PySide6.QtCore import QEvent, QObject, QTimer, Signal
from PySide6.QtGui import QAction, QShortcut
from PySide6.QtWidgets import QApplication, QWidget
from shiboken6 import isValid

from elucida.app import folder_names as FN
from elucida.app import project as PRJ
from elucida.app import publication as PUB
from elucida.app.i18n import T

STAGE = ".elucida-import-"
KEEP = ("recent_projects", "last_dir", "last_project_dir", "last_img_dir")      # Einstellungen, die das Anlegen je Verbindung verstellt
LONGEST = 250                                                 # Zeichen eines Pfads, den alle Programme unter Windows öffnen


class Stop(Exception):
    """Abgebrochen vom Nutzer."""


class Say:
    """Zwischenstand: Text und Anteil; `until`: erst weiter, wenn until() gilt; `work`: im Hintergrund rechnen, Ergebnis kommt
    als Wert von `yield` zurück."""

    def __init__(self, text="", part=None, until=None, work=None):
        self.text, self.part, self.until, self.work = text, part, until, work


class Log:
    """Was nicht geladen wurde, und Hinweise der Tabs: [(Verbindung, Datei, Text)]."""

    def __init__(self):
        self.bad, self.hints, self.loaded = [], [], []
        self.where, self.unit = "", None

    def error(self, text):
        self.bad.append((self.where, self.unit.name if self.unit else "", str(text)))

    def hint(self, text):
        self.hints.append((self.where, self.unit.name if self.unit else "", str(text)))


@contextmanager
def _quiet(main, log):
    """Meldungen und Rückfragen der Tabs sammeln statt Fenster zu öffnen; nichts davon wird beantwortet oder verschluckt."""
    from elucida.app import column_dialog as CD
    from elucida.core import images as IMG

    def notify(msg, links=(), ms=15000, log_=None, brief=None, **kw):
        log.hint(brief if isinstance(brief, str) and brief else msg)
        main.log_signal.emit(str(msg))

    def error(msg):
        main.log_signal.emit(f"{T('err_title')}: {msg}")
        log.error(msg)

    def ask(name, kinds):
        log.error(T("fi_asks"))

    def choose(*a, **kw):
        log.error(T("fi_columns"))
    own = dict(notify=notify, error=error, _ask_kind=ask, ensure_model=lambda: bool(IMG.model_path(existing_only=True)))
    old, main._drop_targets, old_choose = main.__dict__.get("_drop_targets"), [], CD.choose
    before = {k: main.__dict__[k] for k in own if k in main.__dict__}
    main.__dict__.update(own)
    CD.choose = choose
    try:
        yield
    finally:
        CD.choose, main._drop_targets = old_choose, old
        for k in own:
            main.__dict__.pop(k, None)
        main.__dict__.update(before)


def _idle(main) -> bool:
    """Keine Datei mehr im Hintergrund: große Rechnungen, MNova, Strukturen und Fotos."""
    from elucida.core import orbitals as ORB
    bar = main.__dict__.get("job_bar")
    return not (bar is not None and bar.jobs or main.__dict__.get("_mnova_jobs") or main._tasks or ORB.busy())


def _wait(main):
    return Say(until=lambda: _idle(main))


def _stop_jobs(main):
    bar = main.__dict__.get("job_bar")
    if bar is not None and bar.jobs:
        bar.drop(list(bar.jobs), quiet=True)
        bar.tick()
    from elucida.tabs import nmr as NMR
    for job in list(main.__dict__.get("_mnova_jobs") or []):
        if job.get("timer"):
            job["timer"].stop()
        NMR._mx_kill(job)
        if job.get("tmp"):
            shutil.rmtree(job["tmp"], ignore_errors=True)
        main._mnova_jobs.remove(job)


# ------------------------------------------------------------------------------------------------- Dateien in die offene Verbindung
def batches(units):
    """Messungen einer Verbindung -> [(Art, [Messungen])]: was ein Tab zusammen bekommt, kommt zusammen (alle ε-Dateien sind ein
    Datensatz, IR-Spektrum und IR-Bericht gehören zueinander), sonst jede für sich."""
    from elucida.app.folder_import import ORDER
    out, groups = [], {}
    for u in sorted(units, key=lambda u: ORDER.index(u.kind)):
        key = {"ir_pdf": "ir"}.get(u.kind, u.kind)
        if key in ("eps", "ir"):
            if key not in groups:
                groups[key] = []
                out.append((key, groups[key]))
            groups[key].append(u)
        else:
            out.append((u.kind, [u]))
    return out


def load(main, kind, units, svgs=False):
    """Messungen mit dem Lader ihres Tabs lesen. svgs: dieselbe Verbindung bekommt auch SVG aus MNova (dann liefert ein
    MNova-Dokument nur Rohdaten dazu, wie beim gemeinsamen Ablegen)."""
    paths = [p for u in units for p in u.paths]
    p = paths[0]
    if kind == "structure":
        main.comp_tab.set_structure(p)
    elif kind == "scheme":
        main.syn_tab.set_scheme(p)
    elif kind == "eps":
        main.open_files(paths)
    elif kind.startswith("fluo_"):
        main.fl_tab.load_slot(kind[5:] + "_file", p)
    elif kind in ("sec", "sec_abs", "sec_raw"):
        tab = main.sec_tab
        tab._ask_quantity = lambda: kind[4:] or None          # hat der Nutzer in der Vorschau bestimmt
        try:
            tab.load_spectra(paths)
        finally:
            tab.__dict__.pop("_ask_quantity", None)
    elif kind == "cif":
        main.xray_tab.load_cif(p)
    elif kind == "nmr_svg":
        main.nmr_tab.load_svg(p)
    elif kind == "nmr_mnova":
        main.nmr_tab.add_mnova_file(p, export=not svgs)
    elif kind == "nmr_fid":
        main.nmr_tab.import_topspin(p)
    elif kind == "dft":
        main.dft_tab.open_files(paths)
    elif kind == "tddft":
        main.ov_tab.add_calc(paths)
    elif kind == "hrms_report":
        main.hrms_tab.load_ms(p)
    elif kind == "hrms_raw":
        main.hrms_tab.load_raw(p)
    elif kind in ("ir", "ir_pdf"):
        main.irms_tab.load_ir_files(paths)
    elif kind == "raman":
        main.irms_tab.set_raman(p)
    elif kind == "ea_doc":
        main.irms_tab.load_ea_doc(p)
    elif kind == "ec_cv":
        main.cv_tab.load_files(paths)
    elif kind in ("hcell", "ec_ca"):
        main.hcell_tab.load_files(paths)
    elif kind == "epr":
        main.epr_tab.load_exp(paths)
    elif kind in ("chrom", "thermal", "hplc_report"):
        main.hplc_tab.load_files(paths)
    elif kind == "uvkin":
        main.uvkin_tab.load_files(paths)
    elif kind == "other":
        main.other_tab.load_files(paths)
    elif kind == "photo":
        main.set_photo(p, sync=True)
    else:
        raise ValueError(kind)


def _settle_tabs(main, keys=()):
    """Ausstehendes Zeichnen jetzt: erste Vorgaben der Tabs gehören zum selben Schritt."""
    for key in keys:
        tab = main.__dict__.get(main._tab_spec(key)[0]) if key != "eps" else None
        if hasattr(tab, "ensure_rendered"):
            tab.ensure_rendered()
    main._flush_edits()


def fill(main, units, log, base=0.0, share=1.0):
    """Generator: Messungen in die offene Verbindung laden. Ein Lesefehler betrifft nur seine Datei; fehlt Platz oder Zugriff,
    endet alles (OSError)."""
    todo = batches(units)
    svgs, touched = any(u.kind == "nmr_svg" for u in units), []
    for i, (kind, us) in enumerate(todo):
        log.unit = us[0]
        yield Say(us[0].name if len(us) == 1 else f"{us[0].name} + {len(us) - 1}", base + share * i / len(todo))
        missing = [p for u in us for p in u.paths if not os.path.exists(p)]
        if missing:
            log.error(T("fi_gone"))
            continue
        before, n_bad = main._snap(), len(log.bad)
        try:
            load(main, kind, us, svgs)
            yield _wait(main)
        except OSError:
            raise
        except Exception as ex:                               # eine Datei bringt den Lader zu Fall: nennen, weiter
            main.log_signal.emit(traceback.format_exc())
            log.error(f"{type(ex).__name__}: {ex}")
        tab = us[0].tab
        if tab not in touched:
            touched.append(tab)
        if len(log.bad) == n_bad:
            if main._snap() == before:
                log.error(T("fi_not_taken"))
            else:
                log.loaded += us
    log.unit = None
    _settle_tabs(main, touched)
    yield _wait(main)
    _settle_tabs(main)


def occupied(main) -> dict:
    """{Platz: Dateiname}: davon hat die offene Verbindung schon eine, Laden würde sie ersetzen."""
    return slots(main.get_state())


def slots(state) -> dict:
    """Dasselbe aus einem Zustand, auch einer nicht geöffneten Verbindung."""
    st = lambda key: state.get(key) or {}  # noqa: E731
    fl, ms, ir, eps = st("fluo"), st("hrms"), st("irms"), st("eps")
    got = dict(structure=st("compound").get("structure"), scheme=st("syn").get("scheme"), eps=next(iter(eps.get("files") or ()), None),
               sec=(st("sec").get("spec_files") or [None])[0], hrms_report=ms.get("ms_file"), hrms_raw=ms.get("ms_raw"),
               ir=ir.get("ir_file"), ir_pdf=ir.get("ir_pdf") or ir.get("ir_doc"), raman=ir.get("ram_file"), ea_doc=ir.get("ea_doc"),
               photo=next((s["photo"] for s in (eps.get("series") or {}).values() if s.get("photo")), None),
               **{f"fluo_{k}": fl.get(f"{k}_file") for k in ("em", "exc", "decay", "irf")})
    return {k: Path(v).name for k, v in got.items() if v}


def _numbers(text) -> list:
    """Nummern im Feld „Laborbuch-Nr.“; freier Text dazwischen („siehe Ordner 4“) ordnet nichts zu."""
    return [x.strip() for x in re.split(r"[,;\n]", text) if FN.notebook(x.strip())]


def compounds(pub) -> list:
    """Verbindungen eines Projekts für `Plan.link`: Name, Laborbuchnummern, belegte Plätze. Unlesbare fehlen."""
    from elucida.app.folder_import import Known
    out = []
    for c in PUB.sync(pub)[0]:
        try:
            st = PRJ.load(c)
            book = str((st.get("compound") or {}).get("labbook") or "")
            out.append(Known(str(c), PUB.compound_name(c), _numbers(book), slots(st)))
        except (OSError, ValueError, AttributeError, yaml.YAMLError):
            continue
    return out


# ------------------------------------------------------------------------------------------------- neue Verbindungen
def _save(main):
    if not main.save_project():
        raise OSError(T("fi_save_failed", n=Path(main.project_dir or "").name))


def _opened(main):
    """Neue Verbindung steht gleich bereit (sonst erst nach 200 ms: bis dahin gälte nichts als Änderung)."""
    if main.removal.loaded.isActive():
        main._flush_edits()
        main.removal.loaded.stop()
        main._after_load()


def _forget(main, root):
    """Zwischenspeicher mit Pfaden des Zwischenordners leeren: nach dem Umbenennen gibt es sie nicht mehr."""
    from elucida.app.removal import _key, _names
    k0 = {_key(Path(root).resolve())}
    for k in [k for k in main.extra_cache if _names(k, k0)]:
        del main.extra_cache[k]


def _book(main, g):
    """Laborbuchnummern der Dateien zur Verbindung (Feld „Laborbuch-Nr.“, nur intern): später gehören neue Dateien wieder ihr."""
    have = str(main.compound.get("labbook") or "").strip()
    known = {FN.key_of(x) for x in _numbers(have)}
    new = [c for c in g.numbers() if FN.key_of(c) not in known]
    if new:                                                   # was dort steht, bleibt wörtlich
        main.compound = {**main.compound, "labbook": ", ".join([have] * bool(have) + new)}
        if main._built("compound"):                           # nicht `set_compound`: das zöge Molmasse und Struktur der ε-Serien nach
            main.comp_tab.sync_widgets()


class _Before:
    """Vorhandene Verbindung, in die geladen wird: Projektdatei und Dateiliste von vorher, für den Abbruch."""

    def __init__(self, path, units):
        self.path, self.units, self.files = Path(path), units, _tree(path)
        self.index = {n: f.read_bytes() for n in (PRJ.PROJECT_FILE, *PRJ.OLD_PROJECT_FILES) if (f := self.path / n).is_file()}

    def back(self):
        names = (PRJ.PROJECT_FILE, *PRJ.OLD_PROJECT_FILES)
        _drop_copies({p for p in _tree(self.path) - self.files if Path(p).name not in names}, self.units)
        for n in names:
            f = self.path / n
            if n not in self.index:
                f.unlink(missing_ok=True)
            elif not f.is_file() or f.read_bytes() != self.index[n]:
                f.write_bytes(self.index[n])
        _drop_empty(self.path)


def target_problem(plan, place, name, add) -> tuple:
    """Warum das Projekt dort nicht angelegt werden kann, sonst ()."""
    from elucida.core.uvvis import safe_name
    src = Path(plan.scan.root).resolve()
    if add:
        dst = Path(add).resolve()
    else:
        if not (name or "").strip() or not safe_name(name).strip(" ._"):
            return "fi_t_name", {}
        if not place or not Path(place).is_dir():
            return "fi_t_place", {}
        dst = Path(place).resolve() / safe_name(name.strip())
        if dst.exists():
            return "fi_t_exists", {"n": dst.name}
    if dst == src or src in dst.parents:
        return "fi_t_inside", {}
    longest = max((len(g.name) + len(Path(p).name) for g, us in plan.todo() for u in us for p in u.paths), default=0)
    if os.name == "nt" and len(str(dst)) + longest + 40 > LONGEST:
        return "fi_t_long", {}
    return ()


def create(main, plan, log, place=None, name=None, add=None):
    """Generator: Verbindungen anlegen, als neues Projekt `place/name` oder im vorhandenen Projekt `add`; was dort schon eine
    Verbindung hat (`Group.known`), wird in sie geladen. -> Projektordner."""
    from elucida.core.uvvis import safe_name
    groups, have = [x for x in plan.todo() if x[0].known is None], list(plan.scan.compounds)
    olds = [x for x in plan.todo() if x[0].known is not None]
    keep = {k: main.settings.value(k) for k in KEEP}
    if not main.maybe_save() or main.project_dir and main.close_project() is False:
        raise Stop
    was = main.publication_dir
    final = Path(add) if add else Path(place) / safe_name(name.strip())
    outer = (final if add else Path(place)) / (STAGE + uuid.uuid4().hex[:8])
    stage = outer / ("neu" if add else final.name)
    index = (final / PUB.PUB_FILE).read_bytes() if add else None
    moved, before, done = [], [], False
    try:
        stage.mkdir(parents=True)
        PRJ._hide(outer)
        PUB.create(stage, title="" if add else name.strip())
        main.publication_dir = str(stage)
        n = len(groups) + len(have) + len(olds)
        for i, (g, us) in enumerate(groups):
            title = (plan.renamed(g) if add else None) or g.name
            log.where, log.unit = title, None
            yield Say(T("fi_making", n=title), i / n)
            if not main.new_compound_in_publication(title):
                raise OSError(T("fi_make_failed", n=title))
            _opened(main)
            _book(main, g)
            yield from fill(main, us, log, i / n, 1 / n)
            _save(main)
        if main.project_dir and main.close_project() is False:
            raise OSError(T("fi_save_failed", n=log.where))
        _opened(main)
        log.where = ""
        for i, c in enumerate(have):
            yield Say(T("fi_copying", n=Path(c).name), (len(groups) + i) / n, work=lambda c=c: PUB.copy_compound_to(c, stage))
        for i, (g, us) in enumerate(olds, len(groups) + len(have)):   # zuletzt: bis hier ist nichts Vorhandenes angefasst
            log.where = g.name
            yield Say(T("fi_filling", n=g.name), i / n)
            before.append(_Before(g.known.path, us))
            if main.open_project(g.known.path, ask=False, recent=False) is False:
                raise OSError(T("fi_open_failed", n=g.name))
            _opened(main)
            _book(main, g)
            yield from fill(main, us, log, i / n, 1 / n)
            _save(main)
        if olds:
            if main.close_project() is False:
                raise OSError(T("fi_save_failed", n=log.where))
            _opened(main)
        log.where = ""
        main.publication_dir = None
        _forget(main, outer)
        if add:
            order, _ = PUB.sync(stage)
            for d in order:
                dst = PUB.unique_dest(final, d.name)
                PRJ.move_folder(d, dst)
                moved.append(dst)
            for dst in moved:
                PUB.add_compound(final, dst)
        else:
            PRJ.move_folder(stage, final)
        done = True
    finally:
        _stop_jobs(main)
        if not done:
            _close_stage(main, outer, [b.path for b in before])
            for b in before:
                with suppress(OSError):
                    b.back()
            for dst in moved:                                 # eben erst dorthin verschoben, noch nie geöffnet
                shutil.rmtree(dst, ignore_errors=True)
            if index is not None:
                with suppress(OSError):
                    if (final / PUB.PUB_FILE).read_bytes() != index:
                        (final / PUB.PUB_FILE).write_bytes(index)
        shutil.rmtree(outer, ignore_errors=True)
        for k, v in keep.items():
            main.settings.remove(k) if v is None else main.settings.setValue(k, v)
        main.fill_recent_menu()
        if not done:
            main.publication_dir = None
            if was and PUB.is_publication(was):
                main.open_publication(was)
            main.update_title()
    return final


def _close_stage(main, outer, olds=()):
    """Angefangene Verbindung ohne Speichern schließen: ihr Ordner wird gelöscht oder auf den Stand von vorher gebracht."""
    here = Path(main.project_dir).resolve() if main.project_dir else None
    if here and (Path(outer).resolve() in here.parents or here in [Path(p).resolve() for p in olds]):
        main.autosave_timer.stop()
        main._save_done()
        main.project_dir = None
        main.removal.reset()
        main._load_state_into_ui({}, relazy=True)
        main.watch_chemdraw()
        _opened(main)
        _forget(main, outer)
    main.publication_dir = None


# ------------------------------------------------------------------------------------------------- in die offene Verbindung
def _tree(d):
    return {os.path.join(r, f) for r, ds, fs in os.walk(d) for f in fs if PRJ.WORK not in Path(r).relative_to(d).parts}


def add_to_open(main, units, log):
    """Generator: Messungen in die offene Verbindung, ein Schritt für Rückgängig."""
    _opened(main)
    if not main.removal._ready():
        raise Stop
    pdir = Path(main.project_dir)
    before, files, n_undo = main._snap(), _tree(pdir), len(main._undo)
    main.autosave_timer.stop()
    done = False
    main.removal.busy = True                                  # `push_undo` ruht: alles zusammen wird ein Schritt
    try:
        log.where = main.compound.get("name") or pdir.name
        yield from fill(main, units, log)
        done = True
    finally:
        _stop_jobs(main)
        main.removal.busy = False
        if done:
            main.push_undo()
            del main._undo[n_undo + 1:]
            main._undo[-1] = main._snap()
            main._update_undo_actions()
            main.autosave_timer.start()
        else:
            main._restoring, main._series_kept = True, None
            main.set_state(json.loads(before), partial=True)
            main.removal.end.start()                          # wie nach „Rückgängig“: `_end_restore` nach dem Neuzeichnen
            _drop_copies(_tree(pdir) - files, units)
            _drop_empty(pdir)


def _drop_empty(pdir):
    for r, _ds, _fs in sorted(os.walk(pdir), reverse=True):
        if r != str(pdir) and not os.listdir(r) and PRJ.WORK not in Path(r).parts:
            with suppress(OSError):
                os.rmdir(r)


def _drop_copies(new, units):
    """Dateien, die seit Beginn dazukamen: Kopien der Auswahl gehen ganz, alles andere (z. B. gerade aus ChemDraw gespeichert)
    höchstens in den Papierkorb."""
    src = {}
    for p in [p for u in units for p in u.paths + u.parts]:
        for f in ([p] if os.path.isfile(p) else [os.path.join(r, x) for r, _d, fs in os.walk(p) for x in fs]):
            with suppress(OSError):
                src.setdefault(os.path.getsize(f), []).append(f)
    for p in new:
        with suppress(OSError):
            mine = src.get(os.path.getsize(p)) and PRJ._digest(Path(p)) in {PRJ._digest(Path(f)) for f in src[os.path.getsize(p)]}
            os.unlink(p) if mine else PRJ.to_trash(p)


# ------------------------------------------------------------------------------------------------- Ablauf
class _Gate(QObject):
    """Solange geladen wird, bekommt nur die Seite des Imports Eingaben: das Hauptfenster wechselt darunter die Verbindung.
    Hängt am Fenster (QWindow) und an den Tastenkürzeln, nie an der ganzen Anwendung: dort liefe jedes Ereignis jedes inneren
    Elements durch Python, und PySide stürzt dabei ab (Linux, macOS)."""
    PLACED = {QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.Wheel, QEvent.ContextMenu, QEvent.DragEnter, QEvent.DragMove,
              QEvent.Drop}

    def __init__(self, main, page):
        super().__init__(page)
        self.main, self.page = main, page
        self.win = main.windowHandle()
        bar = main.menuBar()
        self.menus = [a for a in bar.actions() if a.isEnabled()]     # grau: auch die Menüleiste von macOS, die Kürzel selbst auslöst
        self.keys = [bar, *(a for a in main.findChildren(QAction) if not a.shortcut().isEmpty()), *main.findChildren(QShortcut)]
        for a in self.menus:
            a.setEnabled(False)
        for x in (self.win, *self.keys):
            if x is not None:
                x.installEventFilter(self)

    def open(self):
        for x in (self.win, *self.keys):
            if x is not None and isValid(x):
                x.removeEventFilter(self)
        for a in self.menus:
            if isValid(a):
                a.setEnabled(True)

    def _inside(self, w):
        return w is not None and (w is self.page or self.page.isAncestorOf(w))

    def eventFilter(self, obj, ev):
        kind = ev.type()
        if kind == QEvent.Shortcut:
            return obj is not self.win
        if obj is not self.win or QApplication.activePopupWidget() is not None:      # offene Liste der Seite: Klick daneben schließt sie
            return False
        if kind in self.PLACED:
            at = ev.pos() if kind == QEvent.ContextMenu else ev.position().toPoint()
            if self._inside(self.main.childAt(at)):
                return False
            ev.setAccepted(False)
            return True
        return kind == QEvent.KeyPress and not self._inside(self.main.focusWidget())


class Runner(QObject):
    """Führt einen der Generatoren aus, zwischen den Schritten läuft die Oberfläche weiter."""
    said = Signal(str, object)                                # Text, Anteil
    finished = Signal(object, object)                         # Ergebnis, Fehler (None, Stop oder Exception)

    def __init__(self, main, page, log):
        super().__init__(page)
        self.main, self.page, self.log = main, page, log
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.step)
        self.gen = self.until = None
        self.cancelled = self.running = self.hold = False
        self.value, self.fail = None, None

    def start(self, gen, sync=False):
        self.gen, self.running = gen, True
        self.main._folder_busy = True
        self.quiet = _quiet(self.main, self.log)
        self.quiet.__enter__()
        self.gate = _Gate(self.main, self.page)
        if not sync:
            self.timer.start(0)
            return None
        while self.running:                                   # Selbsttest
            self.step()
            if self.running:
                QApplication.processEvents()
        return self.result

    def cancel(self):
        self.cancelled = True

    def step(self):
        if not self.running:
            return
        try:
            if self.cancelled and not (self.hold and not self.until()):       # laufendes Kopieren erst zu Ende
                self.gen.throw(Stop())
                raise Stop                                    # der Generator hat nicht geendet
            if self.until is not None:
                if not self.until():
                    self.timer.start(40)
                    return
                self.until, self.hold = None, False
            value, self.value, fail, self.fail = self.value, None, self.fail, None
            say = self.gen.throw(fail) if fail is not None else self.gen.send(value)
        except StopIteration as ex:
            return self.end(ex.value, None)
        except Stop as ex:
            return self.end(None, ex)
        except Exception as ex:                               # noqa: BLE001 – gemeldet, alles ist zurückgenommen
            self.main.log_signal.emit(traceback.format_exc())
            return self.end(None, ex)
        if say.text:
            self.said.emit(say.text, say.part)
        if say.work is not None:
            self._work(say.work)
        elif say.until is not None:
            self.until = say.until
        self.timer.start(0)

    def _work(self, fn):
        """Kopieren im eigenen Thread; ein Abbruch gilt, sobald die Datei fertig ist."""
        from elucida.app import jobs as JOBS
        if not JOBS.ON:
            try:
                self.value = fn()
            except Exception as ex:                           # noqa: BLE001
                self.fail = ex
            return
        from elucida.core import orbitals as ORB
        got = []

        def done(res):
            got.append(res)
            if isinstance(res, Exception):
                self.fail = res
            else:
                self.value = res
        ORB.background(self, lambda cancel: fn(), done, pool="load")
        self.until, self.hold = (lambda: bool(got)), True

    def end(self, value, ex):
        self.running, self.result = False, (value, ex)
        self.timer.stop()
        self.gate.open()
        self.quiet.__exit__(None, None, None)
        self.main._folder_busy = False
        self.finished.emit(value, ex)
        self.main._system_scheme_changed()                    # Design des Systems inzwischen gewechselt
