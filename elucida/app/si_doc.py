"""
elucida/app/si_doc.py - SI-Dokument speichern und mit dem Fenster verbinden (Aufbau und Regeln: si/document.py, Elemente:
si/items.py). Grundlage der Seiten „SI-Aufbau“ (Verbindung und Projekt).

Verbindung: `export_state["si_doc"]`. Es steht damit in der Projektdatei, gehört zum Rückgängig-Verlauf und geht beim
Verschieben, Kopieren und Datenpaket mit. Projekt: eigene Datei `si.elucida` neben `publication.elucida` (`PUB.save` älterer
Versionen verwirft unbekannte Schlüssel), Verweise mit dem Eintrag der Verbindung davor. Beides entsteht erst mit der ersten
Änderung; Lesen legt nie etwas an. Ohne gespeichertes Dokument laufen die Exporte wie bisher (`MainWindow.si_blocks`,
`publication_si.assemble`).

Beim Laden ohne Qt; was das Fenster braucht, wird erst dort geholt.
"""
from __future__ import annotations

import contextlib
import copy
import json
from dataclasses import replace
from pathlib import Path

import yaml

from elucida.core import yamlio as YAMLIO
from elucida import replace_file
from elucida.app import project as PRJ
from elucida.app.i18n import T
from elucida.si import document as D
from elucida.si import items as ITEMS
from elucida.si import presets as PRE
from elucida.si import publication_si as PSI

KEY = "si_doc"
FILE = "si.elucida"
UNDO_MAX = 200


# -- Verbindung ------------------------------------------------------------------------------------------------------------
def stored(main):
    """Gespeichertes Dokument der offenen Verbindung oder None; neuere Fassung -> `D.UnknownVersion`."""
    return D.check(main.export_state.get(KEY))


def _setup(main):
    return [(k, str(main.settings.value(f"si_setup/{k}", "") or "").strip()) for k in PSI.SETUP_KEYS]


def setup_tabs(main):
    """Tabs, für deren Methode auf diesem Rechner ein Aufbau-Text hinterlegt ist."""
    return {D.SETUP_TAB.get(k, k) for k, txt in _setup(main) if txt}


def known(main):
    """Elemente der offenen Verbindung aus ihrem Zustand (ohne Blöcke, baut keinen Tab)."""
    return ITEMS.items_from_state(main.get_state(), setup=setup_tabs(main))


def current(main):
    """Dokument der offenen Verbindung: das gespeicherte, sonst der heutige Aufbau samt Teilen dieses Rechners."""
    return stored(main) or D.default_single(known(main), main.si_parts_saved())


def usual(main):
    """Der übliche Aufbau dieser Verbindung, als hätte sie kein Dokument (Teile wie auf diesem Rechner eingestellt)."""
    doc = main.export_state.pop(KEY, None)
    try:
        return D.default_single(known(main), main.si_parts_saved())
    finally:
        if doc is not None:
            main.export_state[KEY] = doc


def own_structure(main):
    """Weicht der gespeicherte Aufbau vom üblichen ab? (Nur eine gewählte Vorgabe, z. B. ein Bildstil, zählt nicht.)"""
    doc = stored(main)
    if doc is None:
        return False
    avail = known(main)
    look = lambda d: [(c.key, c.title, c.on, [(r.id, {k: v for k, v in r.node.items() if k != "name"}) for r in c.rows])      # noqa: E731
                      for c in D.resolve(d, avail)]
    return look(doc) != look(usual(main))


def reset(main):
    """Zurück zum üblichen Aufbau; gewählte Vorgaben (Bildstil, SI-Form, Datenregeln) bleiben."""
    keep = {k: v for k, v in (stored(main) or {}).items() if k in PRE.PARTS}
    store(main, dict(usual(main), **keep) if keep else None)


def rows(main):
    """Zeilen für die Liste: [D.Chapter] mit Stand „new“/„missing“."""
    return D.resolve(current(main), known(main))


def store(main, doc):
    """Dokument der Verbindung ablegen (None: wieder wie ohne) – ein Rückgängig-Schritt."""
    if doc is None:
        main.export_state.pop(KEY, None)
    else:
        main.export_state[KEY] = copy.deepcopy(D.check(doc))
    main.push_undo()


# -- Bildstil, SI-Form, Datenregeln (si/presets.py) ------------------------------------------------------------------------------
def _doc_of(main):
    """SI-Dokument, dessen Wahlen für `main` gelten: das der offenen Verbindung; bei Vergleich und Reaktionspfad (kleine
    Gastgeber) das ihres Projekts. Nicht lesbar: keine Wahl (der Export der SI meldet es selbst)."""
    if hasattr(main, "export_state"):
        return _readable(main)
    pdir = getattr(getattr(main, "page", None), "pdir", None) or getattr(getattr(main, "owner", None), "publication_dir", None)
    try:
        return load(pdir) if pdir else None
    except (ValueError, OSError):
        return None


def chosen(main, part):
    """Gewählte Werte („style“, „form“, „rules“) oder None = wie bisher."""
    return PRE.chosen(_doc_of(main), part)


def styled(main, word=False):
    """Während dieses Blocks zeichnen Export und SI im gewählten Bildstil; ohne Wahl ändert sich nichts."""
    return PRE.drawing(chosen(main, "style"), word)


def rules_changed(main):
    """Nach einer Änderung der Datenregeln: die gebauten Tabs mit HRMS und Elementaranalyse neu zeichnen, der Rest bleibt."""
    for key in ("hrms", "irms"):
        if main._built(key):
            getattr(main, main._tab_spec(key)[0]).render()


def choose(main, part, vals):
    """Wahl der offenen Verbindung setzen (None: keine), ein Rückgängig-Schritt."""
    old = chosen(main, part)
    main.export_state[KEY] = D.set_choice(current(main), part, vals)
    if part == "rules" and old != chosen(main, part):
        rules_changed(main)
    main.push_undo()


def _fitted(its):
    """Elemente im Bildstil: was nicht neu gezeichnet wurde, verkleinert. Reaktionsschemata bleiben in ihrer Größe (100 % der
    Zeichenvorlage)."""
    style = PRE.active()
    return its if style is None else [i if i.chapter == "char" else replace(i, blocks=PRE.fit_blocks(i.blocks, style)) for i in its]


def _for_page(rep, style, want, make):
    """Abbildungen, die Word auf der Seite noch verkleinert und die dann zu dünne Linien oder zu kleine Schrift hätten, noch einmal
    und passend gezeichnet -> {Verweis: Element}. make(Herkunft) erzeugt Elemente im aktiven Stil."""
    need = PRE.page_need(rep.facts, style) if style else {}
    which = {o for o in want if o in need or o == "dft_figs" and "dft" in need or o == "calc" and {"overlay", "irms"} & set(need)}
    if not which:
        return {}
    with PRE.drawing(dict(style, page=need), word=True):
        return {i.ref: i for i in make(which)}


def style_line(style):
    """Zeile der Exportmeldung: „Bildstil ACS: Breite 84.7 mm“."""
    w = style.get("width")
    return T("pre_used_w", name=style["name"], w=f"{w:g}") if w else T("pre_used", name=style["name"])


def facts(main):
    """HRMS und Elementaranalyse der offenen Verbindung für die Prüfung -> {name, hrms, ea}; baut keinen Tab. hrms: None (keine
    Angaben), {} (Tab noch nicht gebaut) oder {calc, found, dev}; ea: None oder die Zeilen von `lines.ea_check`."""
    from elucida.si import lines as SI
    c, ir, ms = main.compound or {}, main.irms_state or {}, main.hrms_state or {}
    hrms = ea = None
    if main._built("hrms"):
        tab = main.hrms_tab
        if getattr(tab, "_ms_vals", None) is None:         # gebaut, aber noch nicht gezeichnet (nach Rückgängig)
            from elucida.app.comparison import _quiet
            with contextlib.suppress(Exception):           # nicht lesbar: der Tab nennt den Grund
                _quiet(tab._update_ms)
        v = getattr(tab, "_ms_vals", None)
        if v and v[2] is not None:
            from elucida.tabs.hrms import ppm
            hrms = {"calc": v[1], "found": v[2], "dev": ppm(v[2], v[1])}
    elif any(ms.get(k) for k in ("ms_file", "ms_raw", "found_manual")):
        hrms = {}
    try:
        if c.get("formula") and ir.get("ea_found"):
            ea = SI.ea_check(c["formula"], ir.get("ea_solvate", ""), ir["ea_found"], ir.get("ea_found2") or None)
    except Exception:                                      # Formel oder Solvat nicht lesbar: der Tab nennt den Grund
        ea = []
    return {"name": c.get("name") or "", "hrms": hrms, "ea": ea}


def measure(main):
    """Abbildungen der SI einmal zeichnen, ohne eine Datei abzulegen: `main._si_report` mit den Maßen. Dauert so lange wie die SI."""
    keep = main.__dict__.get("_si_pre_used")
    try:
        with main.collecting_skips():
            single_blocks(main, current(main), main.si_parts_saved(), main.si_figs_off())
    finally:                                               # „neu im Aufbau“ gehört in die Meldung des nächsten Exports, nicht hierher
        main.__dict__.pop("_si_pre_used", None)
        if keep is not None:
            main._si_pre_used = keep
    return main._si_report


def set_on(main, refs, on):
    """Elemente der offenen Verbindung in die SI nehmen oder herausnehmen, ein Rückgängig-Schritt. Geschrieben wird der
    vorhandene Schalter (Karte im Tab „Export“, Schalter im Tab); nur was keinen hat, steht im Dokument."""
    from elucida.tabs import export as EX
    state, cards, touched, doc = main.get_state(), [], [], None
    for ref in refs:
        f, c = ITEMS.flag(state, ref), ITEMS.card(state, ref)
        if f is not None:
            at = ITEMS._walk(state, f[0], make=True)       # get_state gibt die Zustände der Tabs selbst, keine Kopien
            if at is not None and bool(at.get(f[0][-1], f[1])) != bool(on):
                at[f[0][-1]] = bool(on)
                touched.append(ITEMS.tab_of(ref))
        elif c is not None:
            cards.append((*c, bool(on)))
        else:
            doc = D.set_node(doc or current(main), known(main), ref, on=bool(on))
    if doc is not None:
        main.export_state[KEY] = doc
    if touched and not cards:                              # Rückgängig bleibt im Tab „Export“ (wie `tabs/export.set_on`)
        main.export_state["si_mark"] = main.export_state.get("si_mark", 0) + 1
    for key in dict.fromkeys(touched):
        if main._built(key):
            main.replace_tab(key)
    if not (cards and EX.set_on(main, cards)):             # setzt sonst selbst den Rückgängig-Schritt
        main.push_undo()


def _readable(main):
    """Gespeichertes Dokument für die Schalter der Oberfläche; ein neueres zählt dort nicht (der Export meldet es)."""
    try:
        return stored(main)
    except D.UnknownVersion:
        return None


def parts(main):
    """Teile (`main_window.SI_PARTS`), deren Kapitel im gespeicherten Dokument an sind; None ohne Dokument."""
    doc = _readable(main)
    return None if doc is None else {n["key"] for n in doc["nodes"] if n.get("key") in D.SINGLE and n["key"] != "calc"
                                     and n.get("on") is not False}


def set_parts(main, chosen):
    """Teile über die bisherigen Schalter wählen, wenn es ein Dokument gibt. -> True, wenn sie dort stehen."""
    doc = _readable(main)
    if doc is None:
        return False
    avail, new = known(main), doc
    for n in doc["nodes"]:
        k = n.get("key")
        part = D.SINGLE_PART.get(k, k)
        if part in D.SINGLE and (n.get("on") is not False) != (part in chosen):
            new = D.set_node(new, avail, k, on=part in chosen)
    if new is not doc:
        store(main, new)
    return True


def _wanted(chapters, chosen=lambda ch: ch.on):
    """Was erzeugt werden muss: Herkunft aller Zeilen, die in die Ausgabe kommen."""
    return {ITEMS.origin(ref) for ch in chapters if chosen(ch) for r in ch.rows for ref in r.wanted()} - {None}


def single_blocks(main, doc, parts=None, skip_figs=None):
    """Einzel-SI nach dem Dokument -> (Blöcke, fehlende Teile) wie `MainWindow.si_blocks`; Fehlendes steht in der Meldung."""
    avail = known(main)
    if parts is not None:                                  # Teile ohne Daten fehlen in der Auswahl: ihre eigenen Texte bleiben
        parts = set(parts) | {k for k, ok in main.si_available().items() if not ok}
    want = _wanted(D.resolve(doc, avail), lambda ch: ch.on and (
        parts is None or ch.key not in D.SINGLE or D.SINGLE_PART.get(ch.key, ch.key) in parts))
    make = lambda which: _fitted(ITEMS.items(main, which, skip_figs=skip_figs))              # noqa: E731
    with styled(main, word=True):
        got = remember(main, make(want), avail, want)
    done = lambda its: D.compile_single(doc, D.merge(avail, its), ITEMS.compound_title(main), parts)      # noqa: E731
    blocks, rep = done(got)
    more = _for_page(rep, PRE.chosen(doc, "style"), want, make)
    if more:
        remember(main, list(more.values()))                 # Vorschau: die Bilder, die in der Datei stehen
        blocks, rep = done([more.get(i.ref, i) for i in got])
    report(main, rep, style=PRE.chosen(doc, "style"))
    if rep.new:
        main.__dict__.setdefault("_si_pre_used", []).append(T("si_doc_new", items=", ".join(rep.new)))
    if rep.empty:                                          # gewählt, aber ohne Ergebnis: fehlt in der Datei, nie ohne Hinweis
        main.__dict__.setdefault("_si_pre_used", []).append(T("si_doc_empty", items=", ".join(dict.fromkeys(rep.empty))))
    return blocks, main._si_missing


def _stand(main):
    """Fingerabdruck je Tab: gleiche Angaben, gleiche Abbildungen."""
    st = main.get_state()
    both = json.dumps([st.get("compound"), st.get("text"), st.get("text_tabs"), st.get("colors"), chosen(main, "style")],
                      sort_keys=True, default=str)
    return {k: hash(both + json.dumps(v, sort_keys=True, default=str)) for k, v in st.items() if isinstance(v, dict)}


def remember(main, got, avail=(), want=()):
    """Erzeugte Elemente für die Vorschau behalten (nur im Fenster) -> got. avail, want: gewählte Elemente dieser Teile, die nichts
    ergaben, merkt sie sich als leer."""
    old = main.__dict__.get("_si_real")
    if old is None or old["dir"] != main.project_dir:
        old = main.__dict__["_si_real"] = {"dir": main.project_dir, "items": {}}
    stand = _stand(main)
    have = {i.ref for i in got}
    none = [replace(i, blocks=[]) for i in avail if i.on and i.ref not in have and ITEMS.origin(i.ref) in want]
    for i in got + none:
        tab = i.ref.split(":", 1)
        tab = tab[1] if tab[0] in ("methods", "setup") else tab[0]
        old["items"][i.ref] = (tab, stand.get(tab), i)
    return got


def real(main):
    """{Verweis: Element mit Blöcken} der zuletzt erzeugten, soweit ihr Tab seitdem unverändert ist und die Bilder da sind."""
    old = main.__dict__.get("_si_real")
    if old is None or old["dir"] != main.project_dir:
        return {}
    stand = _stand(main)
    return {ref: i for ref, (tab, was, i) in old["items"].items() if was == stand.get(tab)
            and all(Path(str(b[1])).exists() for b in i.blocks or [] if b[0] == "image")}


def report(main, rep, of=None, style=None):
    """Was das Dokument nennt und in der Datei fehlt, in die Meldung des Exports (`skip_part`). of, style: Ordner und Bildstil."""
    rep.of, rep.style = str(of or main.project_dir or ""), style
    for title in rep.missing:
        main.skip_part(T("si_doc_missing"), part=title)
    for title, chapter in rep.unplaced:
        main.skip_part(T("si_doc_chapter_off", chapter=chapter), part=title)
    for title in rep.captions:
        main.skip_part(T("si_doc_caption"), part=title)
    main._si_report = rep                                  # letzter Abgleich (Größen je Abbildung, Leeres) für die Seite


# -- Projekt: Datei ----------------------------------------------------------------------------------------------------------
def path(pdir) -> Path:
    return Path(pdir) / FILE


def load(pdir):
    """Dokument des Projekts oder None (keine Datei). Nicht lesbar oder neuer: Ausnahme, nie überschreiben."""
    p = path(pdir)
    if not p.is_file():
        return None
    try:
        raw = PRJ.read_yaml(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as ex:
        raise ValueError(f"{p.name}: {ex}") from ex
    return D.check(raw or {"v": None})


def save(pdir, doc):
    """Dokument atomar schreiben; None nimmt die Datei weg (Stand vor der ersten Änderung, nur aus `Project`)."""
    p = path(pdir)
    if doc is None:
        p.unlink(missing_ok=True)
        return
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(YAMLIO.dump(D.check(doc), allow_unicode=True, sort_keys=False), encoding="utf-8")
    replace_file(tmp, p)


class Project:
    """SI-Dokument eines Projekts mit eigenem Verlauf (wie `ComparePage`; das Rückgängig des Fensters gilt der Verbindung)."""

    def __init__(self, pdir):
        self.pdir = Path(pdir)
        self.reload()

    def current(self, sections=None):
        """Gespeichertes Dokument, sonst der heutige Aufbau mit den gewählten Kapiteln (Einstellung dieses Rechners)."""
        return self.doc or D.default_project(sections)

    def change(self, doc):
        """Neues Dokument übernehmen und speichern; None: wieder wie ohne."""
        if doc == self.doc:
            return False
        save(self.pdir, doc)
        self._undo = (self._undo + [self.doc])[-UNDO_MAX:]
        self._redo, self.doc = [], copy.deepcopy(doc)
        self.seen = self._stamp()
        return True

    def can(self, d):
        return bool(self._undo if d < 0 else self._redo)

    def _step(self, src, dst):
        if not src:
            return False
        save(self.pdir, src[-1])
        dst.append(self.doc)
        self.doc = src.pop()
        self.seen = self._stamp()
        return True

    def undo(self):
        return self._step(self._undo, self._redo)

    def redo(self):
        return self._step(self._redo, self._undo)

    def sync(self):
        """Datei von anderswo geändert (Verbindung umgezogen, anderer Rechner): neu lesen."""
        if self._stamp() != self.seen:
            self.reload()

    def _stamp(self):
        p = path(self.pdir)
        return p.stat().st_mtime_ns if p.is_file() else None

    def reload(self):
        """Datei neu lesen, nachdem eine Verbindung verschoben oder umbenannt wurde; der Verlauf nennt alte Verweise."""
        self.doc, self._undo, self._redo = load(self.pdir), [], []
        self.seen = self._stamp()


def of(main, pdir):
    """`Project` des Fensters: Sprach- und Designwechsel bauen die Projektseite neu, der Verlauf bleibt."""
    old = main.__dict__.get("_si_project")
    if old is not None and old.pdir == Path(pdir):
        old.sync()
        return old
    main.__dict__["_si_project"] = new = Project(pdir)
    return new


# -- Projekt: Verbindungen umbenennen, verschieben, kopieren --------------------------------------------------------------------
def rename_entry(pdir, old, new):
    """Eintrag einer Verbindung im Index geändert (Ordner umbenannt): Verweise nachziehen. -> True, wenn geändert."""
    doc = load(pdir)
    if doc is None or old == new or old not in D.entries(doc):
        return False
    save(pdir, D.rename_entry(doc, old, new))
    return True


def carry(src, old, dst, new):
    """Verbindung in ein anderes Projekt verschoben oder kopiert: ihre Angaben (Breite, Unterschrift, abgewählt …) ins
    Dokument des Zielprojekts übernehmen, falls es eins hat; sonst gilt dort der übliche Aufbau und keine Datei entsteht. Im
    alten Projekt bleiben die Verweise stehen (Rückkehr), melden aber nichts. -> Zahl der übernommenen Elemente."""
    a, b = load(src), load(dst)
    if a is None or b is None:
        return 0
    b, n = copy.deepcopy(b), 0
    have = {r for c in b["nodes"] for x in c.get("children") or [] for r in D._refs(x)}
    for ch in D.rename_entry(a, old, new)["nodes"]:
        to = next((c for c in b["nodes"] if c.get("kind") == "chapter" and c.get("key") == ch.get("key")), None)
        for node in ch.get("children") or []:
            if to is not None and node.get("kind") == "item" and D.entry_of(node["ref"]) == new and node["ref"] not in have \
                    and set(node) - {"kind", "ref", "name"}:
                to["children"].append(dict(node))
                n += 1
    if n:
        save(dst, b)
    return n


# -- Projekt: Elemente und Blöcke ---------------------------------------------------------------------------------------------
_STATES = {}                                               # Ordner -> (Änderungszeit, Zustand)


def state_of(cdir):
    """(Änderungszeit der Projektdatei, gespeicherter Zustand) einer Verbindung; nur neu gelesen, wenn sich die Datei geändert hat.
    Der Zustand ist zum Lesen da und wird nie geändert."""
    f = PRJ.project_file(cdir)
    stamp = f.stat().st_mtime_ns
    if _STATES.get(str(cdir), (None,))[0] != stamp:
        if len(_STATES) > 80:
            _STATES.clear()
        _STATES[str(cdir)] = (stamp, PRJ.load(cdir))
    return _STATES[str(cdir)]


def has_own(cdir):
    """Hat die gespeicherte Verbindung ein eigenes SI-Dokument? (ohne die Datei zu zerlegen)"""
    try:
        return f"\n  {KEY}:" in PRJ.project_file(cdir).read_text(encoding="utf-8")
    except OSError:
        return False


def stored_in(cdir):
    """Eigenes Dokument einer gespeicherten Verbindung oder None."""
    return D.check((PRJ.load(cdir).get("export") or {}).get(KEY))


def _own_doc(state, main=None, name=""):
    """Eigenes Dokument einer Verbindung; ein neueres gilt hier nicht und wird gemeldet."""
    try:
        return D.check((state.get("export") or {}).get(KEY))
    except D.UnknownVersion as ex:
        if main is not None:
            main.skip_part(str(ex), part=name)
        return None


def _compound(pdir, cdir, state, meta, name, got=None, main=None):
    from elucida.app import publication as PUB
    its = ITEMS.whole(ITEMS.items_from_state(state))
    its, doc = its if got is None else D.merge(its, got), _own_doc(state, main, name)
    order = D.own_order(its, doc)
    if main is not None and doc:                           # eigener Text ohne Element daneben hat hier keinen Platz
        have = {i.ref for i in order}
        for c in (c for n in doc["nodes"] for c in n.get("children") or [] if c.get("kind") == "text" and c.get("on") is not False):
            if "text:" + c["id"] not in have:
                main.skip_part(T("si_doc_text_loose"), part=c.get("name") or D.plain(c.get("html") or ""), who=name)
    return D.Compound(PUB.entry_key(pdir, cdir, meta), name, order,
                      PUB.group_name(pdir, cdir, meta), (state.get("syn") or {}).get("gp") or None, live=got is not None)


def _comparisons(meta, built=None):
    """[(Kapitel, Blöcke, uid, Name)] der Vergleiche mit „In die Gesamt-SI“; built {uid: Blöcke}, sonst nicht erzeugt."""
    from elucida.app import comparison as CMP
    out = []
    for it in CMP.si_items(meta):
        key = CMP.si_key(it)
        out.append(("dft_figs" if key == "dft" else key, None if built is None else built.get(it["uid"], []), it["uid"],
                    it["name"]))
    return out


def project_items(pdir, compounds=None, main=None, methods=True):
    """Elemente der Gesamt-SI aus den gespeicherten Verbindungen, ohne eine zu öffnen (Blöcke None). main: für die
    Aufbau-Texte dieses Rechners. Nicht lesbare Verbindungen fehlen (die Projektseite nennt sie)."""
    from elucida.app import publication as PUB
    meta, comps = PUB.load(pdir), []
    for d in PUB.sync(pdir)[0] if compounds is None else compounds:
        try:
            state = state_of(d)[1]
        except Exception:
            continue
        name = ((state.get("syn") or {}).get("name") or (state.get("compound") or {}).get("name") or Path(d).name)
        comps.append(_compound(pdir, d, state, meta, name))
    return D.project_items(meta, comps, _setup(main) if main is not None else (), methods, _comparisons(meta), None)


def removed(doc, avail):
    """Verbindungen, die das Dokument nennt, die aber nicht (mehr) dabei sind: ihre Zeilen bleiben stehen, ohne Meldung."""
    return D.entries(doc) - {e for i in avail for e in i.path}


def project_rows(pdir, sections=None, main=None):
    """Zeilen für die Liste der Gesamt-SI: [D.Chapter]."""
    avail = project_items(pdir, main=main)
    doc = load(pdir) or D.default_project(sections)
    return D.resolve(doc, avail, removed(doc, avail))


def collector(main, pdir, compounds, sections, methods=True, always=False):
    """Gesamt-SI nach dem Dokument bauen, wenn das Projekt oder eine der Verbindungen eins hat -> `Collector`, sonst None. always:
    auch ohne (Seite „SI-Aufbau“: gleiche Datei, danach zeigt die Vorschau echte Bilder und Nummern).
    Nicht lesbares Dokument: Meldung und False (keine Datei mit anderem Aufbau schreiben)."""
    if not (always or path(pdir).is_file() or any(has_own(d) for d in compounds)):
        return None
    try:
        return Collector(main, pdir, compounds, sections, methods)
    except ValueError as ex:
        main.error(f"{FILE}: {ex}")
        return False


class Collector:
    """Gesamt-SI nach dem Dokument: sammelt je geöffneter Verbindung nur, was die Ausgabe braucht, und setzt zusammen."""

    def __init__(self, main, pdir, compounds, sections, methods=True):
        from elucida.app import publication as PUB
        self.main, self.pdir, self.methods = main, Path(pdir), methods
        self.meta, self.comps, self.data, self.got = PUB.load(pdir), [], [], {}
        self.doc = load(pdir) or D.default_project(sections)
        avail = project_items(pdir, compounds, main, methods)
        refs = [x for ch in D.resolve(self.doc, avail, removed(self.doc, avail)) if ch.on for r in ch.rows for x in r.wanted()]
        self.want, self.cmp, self.paths = {}, set(), False
        for entry, ref in (x.split(D.SEP, 1) for x in refs):
            if not entry:
                self.cmp |= {ref[4:]} if ref.startswith("cmp:") else set()
                self.paths |= ref == "paths"
            elif ITEMS.origin(ref):
                self.want.setdefault(entry, set()).add(ITEMS.origin(ref))

    def add(self, cdir):
        """Elemente der gerade geöffneten Verbindung holen."""
        from elucida.app import publication as PUB
        from elucida.tabs import export as EX
        main, entry = self.main, PUB.entry_key(self.pdir, cdir, self.meta)
        names = EX.off_names(main)                         # abgewählte Karten in die Meldung, wie `si_compound_parts`
        if names:
            main.__dict__.setdefault("_pub_si_off", []).append(((main.compound or {}).get("name") or Path(cdir).name, names))
        name = ITEMS.compound_title(main)
        with PRE.drawing(PRE.chosen(self.doc, "style") or chosen(main, "style"), word=True):     # Stil des Projekts, sonst ihr eigener
            make = lambda which: _fitted(ITEMS.items(main, which, whole=True))               # noqa: E731
            got = make(self.want.get(entry, ()))
        style = PRE.chosen(self.doc, "style") or chosen(main, "style")
        if style:                                          # Seitenaufteilung mit den Nachbarn steht erst am Ende fest: hier allein
            rep = D.compile_project(self.doc, D.project_items(self.meta, [_compound(self.pdir, cdir, main.get_state(), self.meta, name, got)]), self.meta)[1]
            more = _for_page(rep, style, self.want.get(entry, ()), make)
            got = [more.get(i.ref, i) for i in got]
        have, want = {i.ref for i in got}, self.want.get(entry, ())        # Gewähltes ohne Ergebnis: für die Vorschau leer (wie `remember`)
        none = [replace(i, blocks=[]) for i in ITEMS.whole(ITEMS.items_from_state(main.get_state()))
                if i.on and i.ref not in have and ITEMS.origin(i.ref) in want]
        self.got[entry] = (PRJ.project_file(cdir).stat().st_mtime_ns, got + none)
        self.comps.append(_compound(self.pdir, cdir, main.get_state(), self.meta, name, got, main))
        self.data.append(dict(facts(main), name=name, entry=entry))

    def sections(self):
        """Eingeschaltete Kapitel (für die Meldung)."""
        return [n["key"] for n in self.doc["nodes"] if n.get("key") and n.get("on") is not False]

    def blocks(self, toc=True):
        """-> Blöcke für `lines.write_docx`; Fehlendes über `skip_part`."""
        from elucida.app import comparison as CMP
        main, built, paths = self.main, {}, []
        try:
            its = [i for i in CMP.si_items(self.meta) if i["uid"] in self.cmp]
            with PRE.drawing(PRE.chosen(self.doc, "style"), word=True):
                built = {it["uid"]: PRE.fit_blocks(bl, PRE.active()) if PRE.active() else bl for _, bl, it in CMP.si_built(main, self.pdir, PRJ.work_dir(self.pdir, "si", "comparisons"), its)}
        except Exception as ex:
            main.skip_part(ex, part=T("pub_compare_tab"))
        off = {i["uid"] for i in CMP.si_items(self.meta)} - self.cmp        # Kapitel aus: gemeldet, nicht gezeichnet
        cmps = [(k, None if u in off else bl, u, n) for k, bl, u, n in _comparisons(self.meta, built)]
        if self.paths:
            from elucida.app.reaction_paths import si_blocks
            try:
                with PRE.drawing(PRE.chosen(self.doc, "style"), word=True):      # Bildstil wie bei den Vergleichen
                    paths = si_blocks(main, self.pdir)
                    paths = PRE.fit_blocks(paths, PRE.active()) if PRE.active() else paths
            except Exception as ex:                        # Meldung nennt Pfad und Datei; die übrige Gesamt-SI bleibt
                main.skip_part(ex, part=T("rp_computational_chemistry"))
        avail = D.project_items(self.meta, self.comps, _setup(main), self.methods, cmps, paths)
        out, rep = D.compile_project(self.doc, avail, self.meta, toc, removed(self.doc, avail))
        main.__dict__["_si_real_pub"] = {"pdir": str(self.pdir), "comps": self.got, "cmp": built, "paths": paths}      # für die Vorschau
        rep.data = self.data
        report(main, rep, self.pdir, PRE.chosen(self.doc, "style"))
        return out, rep
