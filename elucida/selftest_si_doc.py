"""elucida/selftest_si_doc.py - Selbsttest-Gruppe „si_doc“: Elemente und Dokument der SI (si/items.py, si/document.py,
app/si_doc.py).

Wichtigste Prüfung: Der aufgeschriebene Vorgabeaufbau ergibt genau die Blöcke von `MainWindow.si_blocks` und
`publication_si.assemble`, für eine Verbindung und für das Projekt, im Beispielprojekt und in einem Fall mit allen Teilen.
Verglichen werden die Blöcke, die `write_docx` bekommt, Bilder über Name, Größe in Word und Prüfsumme der Pixel (`norm`).
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import json
import shutil
from pathlib import Path

import yaml

from elucida.app import project as PRJ
from elucida.app import publication as PUB
from elucida.app import si_doc as SIDOC
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.selftest_exports import until
from elucida.selftest_removal import differs, pump, state_of
from elucida.si import document as D
from elucida.si import flow as FLOW
from elucida.si import items as ITEMS
from elucida.si import lines as SI
from elucida.si import publication_si as PSI

ALL = [k for k, _, _ in PSI.SECTIONS]


# -- Vergleichsform --------------------------------------------------------------------------------------------------------
def norm(blocks):
    """Blöcke vergleichbar machen: Bilder als [Dateiname, Pixelgröße, Prüfsumme] + Größe in Word, sonst Werte wie im Block."""
    from PIL import Image

    def file(x):
        p = Path(x)
        out = [p.name]
        if p.suffix.lower() == ".png":
            with Image.open(p) as im:
                out += [list(im.size), hashlib.sha1(im.convert("RGBA").tobytes()).hexdigest()[:12]]
        return out
    res = []
    for b in blocks:
        if b[0] in ("image", "ole"):
            b = [b[0]] + [file(x) if isinstance(x, (str, Path)) and x else round(x, 4) if isinstance(x, float) else x
                          for x in b[1:]]
        res.append(json.loads(json.dumps(b, default=str)))
    return res


def same(a, b, what):
    """Zwei normierte Blocklisten gleich, sonst Fehler mit der ersten Abweichung."""
    if a != b:
        i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        raise AssertionError((what, len(a), len(b), i, str(a[i:i + 3])[:500], str(b[i:i + 3])[:500]))


@contextlib.contextmanager
def written():
    """Blöcke mitlesen, die in Word-Dateien gehen -> Liste normierter Blocklisten."""
    got, real = [], SI.write_docx

    def write(path, blocks, *a, **k):
        got.append(norm(blocks))
        return real(path, blocks, *a, **k)
    SI.write_docx = write
    try:
        yield got
    finally:
        SI.write_docx = real


# -- Fall mit allen Teilen ---------------------------------------------------------------------------------------------------
def _edit(path, fn):
    s = PRJ.read_yaml(path.read_text(encoding="utf-8"))
    fn(s)
    path.write_text(yaml.safe_dump(s, allow_unicode=True, sort_keys=False), encoding="utf-8")


def full_case(pub):
    """Beispielprojekt um alles ergänzen, was dort fehlt (erfunden): Packung, 2D-NMR, „Weitere“ in jedem Kapitel, allgemeine
    Vorschrift, Titrationsansicht, Ladungen, dritte Verbindung ohne Gruppe mit zwei ε-Reihen, Vergleiche, Einleitungen."""
    shutil.copytree(pub / "S2", pub / "S4", ignore=shutil.ignore_patterns(PRJ.WORK))

    def s3(s):
        for e in s["xray"]["entries"]:
            e["pack"].update(on=True, si=True)
        two = copy.deepcopy(next(x for x in s["nmr"]["spectra"] if x["file"].endswith(".svg")))
        two.update(uid="demo2d00", kind="HSQC", nuclei=["1H", "13C"])
        s["nmr"]["spectra"].append(two)
        o = s["other"]["entries"][0]
        for uid, ch in (("oth0irms", "irms"), ("oth00new", "new"), ("oth00dft", "dft"), ("oth0xray", "xray"), ("oth00nmr", "nmr")):
            src = pub / "S3" / o["file"]
            dst = src.with_name(f"extra_{uid}.png")
            shutil.copy2(src, dst)
            s["other"]["entries"].append(dict(o, uid=uid, file=dst.relative_to(pub / "S3").as_posix(), chapter=ch,
                                              caption=f"Invented figure {uid}.", heading="Thermal & more" if ch == "new" else ""))
        s["syn"]["gp"] = "A"
        s["uvkin"]["view"] = "titr"
        s["dft"]["entries"][0]["pop_si"] = True
    _edit(pub / "S3/project.elucida", s3)

    def s4(s):
        s["compound"]["name"] = "S4"
        s["syn"]["gp"] = "A"
        if "name" in s["syn"]:
            s["syn"]["name"] = "S4"
        csv = next((pub / "S3/data/uvvis").glob("*.csv"))
        shutil.copy2(csv, pub / "S4/data/uvvis" / csv.name)
        s["eps"]["files"].append("data/uvvis/" + csv.name)
        s["eps"]["series"]["S3"] = copy.deepcopy(s["eps"]["series"]["S2"])      # wie beim Speichern: jede Reihe steht dort
        s["export"] = {"si_off": ["cv", "hrms"]}
    _edit(pub / "S4/project.elucida", s4)

    def project(p):
        p["compounds"].append("S4")
        for c in p["comparisons"]:
            c["si"] = {"on": True}
        for uid, name, si in (("demo0sp0irms", "UV-Vis twice", {"on": True, "chapter": "irms"}),
                              ("demo0spthrm", "UV-Vis thermal", {"on": True, "chapter": "new", "heading": "Thermal & more"})):
            p["comparisons"].append(dict(copy.deepcopy(p["comparisons"][0]), uid=uid, name=name, si=si))
        p["procedures"] = [dict(key="A", title="Invented coupling", text="Invented general text.\n\nSecond paragraph.")]
        p.setdefault("si_texts", {}).update({k: f"Invented introduction of chapter {k}.\n\nSecond paragraph."
                                             for k in ("nmr", "uvvis", "xray", "dft", "char", "sec")})
    _edit(pub / PUB.PUB_FILE, project)
    return pub


# -- Prüfungen ohne Fenster ---------------------------------------------------------------------------------------------------
def _item(ref, chapter="figs", place="uvvis", paged=True, **kw):
    kw.setdefault("blocks", [("image", ref + ".png", 16.0, 11.0, None), ("figcap", "Caption " + ref)])
    return ITEMS.Item(ref, "figure", "Title " + ref, chapter, place, paged=paged, **kw)


def _refs(blocks):
    return [Path(str(b[1])).stem if b[0] == "image" else b[0] for b in blocks if b[0] in ("image", "columns", "heading")]


def check_document():
    a, b, c = _item("cv:main"), _item("sec:main"), _item("epr:spectra")
    tab = _item("dft:tables", "dft", "dft", False, blocks=[("tabcap", "Energies"), ("params", ["x"], [["1"]])])
    calc = _item("dft:calc", "dft", "dft", False, cols=2, lead=[("columns", 2)], blocks=[("heading", "opt"), ("text", "t")])
    tab.lead = [("columns", 1)]
    its = [a, b, c, calc, tab]
    doc = D.default_single(its, {"nmr", "figs", "methods", "xray", "dft"})
    before = json.dumps(doc, sort_keys=True)
    base, rep = D.compile_single(doc, its, "X")
    assert _refs(base) == ["heading", "cv:main", "sec:main", "epr:spectra", "columns", "heading", "columns"], base
    assert not (rep.missing or rep.new or rep.unplaced or rep.empty), rep
    # umordnen innerhalb und über Kapitel; Spalten folgen dem Element, nichts steht doppelt
    new = D.move(doc, its, "epr:spectra", "figs", 0)
    got, _ = D.compile_single(new, its, "X")
    assert _refs(got)[:4] == ["heading", "epr:spectra", "cv:main", "sec:main"], got
    new = D.move(doc, its, "dft:tables", "dft", 0)
    got, _ = D.compile_single(new, its, "X")
    assert _refs(got)[-2:] == ["columns", "heading"] and got[-3] == ("columns", 2), got[-6:]
    new = D.move(doc, its, "sec:main", "dft", 2)
    got, _ = D.compile_single(new, its, "X")
    assert _refs(got) == ["heading", "cv:main", "epr:spectra", "columns", "heading", "columns", "sec:main"], got
    new = D.move_chapter(doc, its, "dft", 0)
    got, _ = D.compile_single(new, its, "X")
    k = got.index(("figcap", "Caption cv:main"))
    assert _refs(got)[:4] == ["heading", "columns", "heading", "columns"] and ("pagebreak",) in got[:k], got
    # Breite im Seitenverhältnis, Zahl je Seite, eigene Unterschrift (mit Formel), eigener Text
    new = D.set_node(doc, its, "cv:main", width=8, caption="Own CO<sub>2</sub> &amp; text")
    got, rep = D.compile_single(new, its, "X")
    img = next(x for x in got if x[0] == "image")
    assert img[2:4] == (8.0, 5.5) and rep.sizes["cv:main"] == [(8.0, 5.5, 1.0)], (img, rep.sizes)
    assert ("figcap", "Own CO<sub>2</sub> &amp; text") in got, got
    new = D.set_node(doc, its, "cv:main", per_page=1)
    got, rep = D.compile_single(new, its, "X")
    i = got.index(("figcap", "Caption cv:main"))
    assert got[i + 1] == ("pagebreak",) and got[i + 2][0] == "image", got
    three = [_item("cv:" + n) for n in ("main", "two", "three")]                   # gesetzt: eine allein, die beiden anderen auf einer Seite
    lone = D.set_node(D.default_single(three, {"figs"}), three, "cv:main", per_page=1)
    laid = [b[0] for b in FLOW.layout(FLOW.single(D.compile_single(lone, three, "X")[0], own_order=True))]
    assert laid[laid.index("image"):] == ["image", "figcap", "pagebreak", "image", "figcap", "image", "figcap"], laid
    back = D.set_node(D.set_node(new, its, "cv:main", per_page=None), its, "cv:main", name="Title cv:main")
    assert D.compile_single(back, its, "X")[0] == base
    new, tid = D.add_text(doc, its, "figs", 1, "One H<sub>2</sub>O.<br><br>Two.")
    got, _ = D.compile_single(new, its, "X")
    i = got.index(("figcap", "Caption cv:main"))
    assert [x[0] for x in got[i + 1:i + 4]] == ["char", "char", "image"], got          # bleibt unter seiner Abbildung
    long, _ = D.add_text(doc, its, "figs", 1, "Long invented text. " * 220)
    got, _ = D.compile_single(long, its, "X")
    i = got.index(("figcap", "Caption cv:main"))
    assert got[i + 1][0] == "char", got
    assert all(b[3] >= SI.MIN_FIG_CM - 0.01 for b in FLOW.layout(FLOW.single(got, own_order=True)) if b[0] == "image")     # langer Text: Bilder nie zu klein
    got, _ = D.compile_single(new, its, "X")
    assert D.compile_single(D.remove(new, tid), its, "X")[0] == base
    new, tid = D.add_text(doc, its, "dft", 0, "Own <b>head</b> &amp; more", "heading")
    assert ("heading", "Own head & more") in D.compile_single(new, its, "X")[0]
    new, key = D.add_chapter(doc, "Extra & own", 0)
    new = D.move(new, its, "cv:main", key, 0)
    got, _ = D.compile_single(new, its, "X")
    assert ("heading", "Extra & own") in got and _refs(got)[1:3] == ["heading", "cv:main"], got
    # Tafel: noch nicht gezeichnet, ihre Abbildungen stehen einzeln in ihrer Reihenfolge und gelten als zugeordnet
    plate = D.opened(doc, its)
    figs = next(n for n in plate["nodes"] if n["key"] == "figs")
    figs["children"] = [{"kind": "plate", "id": "p1", "items": ["epr:spectra", "cv:main", "gone:main"], "cols": 2}, figs["children"][1]]
    got, rep = D.compile_single(plate, its, "X")
    assert _refs(got)[1:4] == ["epr:spectra", "cv:main", "sec:main"] and len(rep.plates) == 1, got
    assert rep.missing == ["gone:main"] and not rep.new, rep
    # aus: Element ohne eigenen Schalter und Kapitel
    got, _ = D.compile_single(D.set_node(doc, its, "dft:calc", on=False), its, "X")
    assert not any(x == ("heading", "opt") for x in got) and got[-3:-2] == [("columns", 1)], got
    assert _refs(D.compile_single(D.set_node(doc, its, "figs", on=False), its, "X")[0])[:2] == ["heading", "columns"]
    # neu, fehlt, wieder da; nichts geht still verloren
    d = _item("hcell:main")
    more = [a, b, d, c, calc, tab]
    chapters = D.resolve(doc, more)
    row = [(r.id, r.status) for r in next(x for x in chapters if x.key == "figs").rows]
    assert row == [("cv:main", ""), ("sec:main", ""), ("hcell:main", "new"), ("epr:spectra", "")], row
    got, rep = D.compile_single(doc, more, "X")
    assert rep.new == ["Title hcell:main"] and "hcell:main" in _refs(got), rep
    seen = D.opened(doc, more)
    assert not D.compile_single(seen, more, "X")[1].new
    got, rep = D.compile_single(doc, [a, c, calc, tab], "X")
    assert rep.missing == ["Title sec:main"] and "sec:main" not in _refs(got), rep
    assert D.compile_single(D.remove(doc, "sec:main", [a, c]), [a, c, calc, tab], "X")[1].missing == []
    # Elemente, deren Kapitel im Dokument fehlt, bekommen es am üblichen Platz zurück
    short = dict(doc, nodes=[n for n in doc["nodes"] if n["key"] != "figs"])
    got, rep = D.compile_single(short, its, "X")
    assert got == base and len(rep.new) == 3, (got, rep)
    assert json.dumps(doc, sort_keys=True) == before, "Bedienschritte ändern das übergebene Dokument"
    for bad in (dict(doc, v=2), {"nodes": 3}, [1]):
        try:
            D.compile_single(bad, its)
            raise AssertionError(bad)
        except D.UnknownVersion as ex:
            assert str(ex) == T("si_doc_version")
    for bad in (dict(width=0.5), dict(width=30), dict(per_page=7)):
        try:
            D.set_node(doc, its, "cv:main", **bad)
            raise AssertionError(bad)
        except ValueError:
            pass


def check_project_document():
    def comp(name, *its, **kw):
        return D.Compound(name, name, [ITEMS.Item("syn:text", "text", "Syn", "char", "char", blocks=[("synthesis", name)])]
                          + list(its), live=True, **kw)
    img = lambda n: [("image", n + ".png", 8.0, 5.0, None), ("figcap", n)]              # noqa: E731
    meta = {"si_texts": {}}
    comps = [comp("A1", _item("cv:main", place="cv", blocks=img("a1cv")), _item("other:u1", place="irms", blocks=img("a1oth"))),
             comp("B2", _item("cv:main", place="cv", blocks=img("b2cv")))]
    avail = D.project_items(meta, comps)
    doc = D.default_project()
    got, rep = D.compile_project(doc, avail, meta)
    assert [b[1] for b in got if b[0] == "section"] == ["1. Synthetic Procedures and Characterization Data", "2. Cyclic Voltammetry"]
    assert rep.unplaced == [("A1 · Title other:u1", "IR and Mass Spectra")], rep                 # K41
    # eine Verbindung umordnen, die andere entfernen und zurückholen
    new = D.move(doc, avail, "B2|cv:main", "cv", 0)
    assert _refs(D.compile_project(new, avail, meta)[0]) == ["b2cv", "a1cv"]
    new = D.set_node(new, avail, "B2|cv:main", width=4)
    only = D.project_items(meta, comps[:1])
    gone = SIDOC.removed(new, only)
    got, rep = D.compile_project(new, only, meta, removed=gone)
    assert gone == {"B2"} and not rep.missing and _refs(got) == ["a1cv"], (gone, rep, got)
    got, _ = D.compile_project(new, avail, meta)
    assert next(b for b in got if b[0] == "image")[2] == 4.0, got
    ren = D.rename_entry(new, "B2", "B2_2")
    assert D.entries(ren) == {"A1", "B2_2"} and D.entries(new) == {"A1", "B2"}
    # Aufbau der Verbindung gilt mit: Breite, eigener Text beim Element; unverändert gespeichert ändert nichts
    its = comps[0].items
    single = D.default_single(its)
    assert D.own_order(its, single) == its
    single, _ = D.add_text(D.set_node(single, its, "cv:main", width=6), its, "figs", 1, "Own words.")
    own = D.own_order(its, single)
    assert [i.ref.split(":")[0] for i in own] == ["syn", "cv", "text", "other"] and own[1].blocks[0][2] == 6.0, own
    assert not any(i.ref.startswith("text:") for i in D.own_order([its[0]], single)), "Text ohne sein Element"


def check_files(out):
    """si.elucida: entsteht erst bei der ersten Änderung, Verlauf, Umbenennen, Verschieben, Kopieren, neuere Fassung."""
    def pub(name, *comps):
        p = out / name
        shutil.rmtree(p, ignore_errors=True)
        for c in comps:
            (p / c).mkdir(parents=True)
            (p / c / PRJ.PROJECT_FILE).write_text(yaml.safe_dump({"compound": {"name": c}, "cv": {"files": [
                {"uid": "f1", "file": "data/x.dta"}]}}), encoding="utf-8")
        return PUB.create(p, name)
    a, b = pub("pub_a", "K1", "K2"), pub("pub_b", "K1")
    rows = SIDOC.project_rows(a, ALL)
    assert not SIDOC.path(a).exists() and not any(r.status for ch in rows for r in ch.rows), "Lesen legt nichts an"
    assert [r.id for ch in rows if ch.key == "cv" for r in ch.rows][-2:] == ["K1|cv:main", "K2|cv:main"] or \
        "K2|cv:main" in [r.id for ch in rows for r in ch.rows], rows
    avail = SIDOC.project_items(a)
    p = SIDOC.Project(a)
    doc = D.set_node(p.current(ALL), avail, "K2|cv:main", width=9.5)
    assert p.change(doc) and SIDOC.load(a) == doc and not p.change(doc)
    p.change(D.set_node(doc, avail, "K1|cv:main", on=False))
    assert p.undo() and SIDOC.load(a) == doc and p.undo() and not SIDOC.path(a).exists() and not p.undo()
    assert p.redo() and SIDOC.load(a) == doc and p.redo() and p.undo()
    # aus dem Index nehmen und zurückholen
    PUB.remove_compound(a, a / "K2")
    row = [r for ch in SIDOC.project_rows(a) for r in ch.rows if r.id == "K2|cv:main"]
    assert [r.status for r in row] == ["removed"], row
    PUB.add_compound(a, a / "K2")
    row = [r for ch in SIDOC.project_rows(a) for r in ch.rows if r.id == "K2|cv:main"]
    assert [(r.status, r.node.get("width")) for r in row] == [("", 9.5)], row
    # verschieben: Ziel ohne Datei bekommt keine, Ziel mit Datei übernimmt die Angaben unter dem neuen Eintrag
    dest = PUB.move_compound_to(a / "K2", b)
    assert dest.name == "K2" and not SIDOC.path(b).exists() and SIDOC.load(a) == doc
    q = SIDOC.Project(b)
    q.change(D.default_project(ALL))
    PUB.remove_compound(b, b / "K1")
    (b / "K1").rename(b / "K1_old")
    dest = PUB.move_compound_to(b / "K2", a)
    assert dest.name == "K2" and [r.node.get("width") for ch in SIDOC.project_rows(a) for r in ch.rows
                                  if r.id == "K2|cv:main"] == [9.5]
    (b / "K2").mkdir()                                     # Name im Ziel vergeben: neuer Eintrag „K2_2“
    dest = PUB.copy_compound_to(a / "K2", b)
    row = [(r.id, r.status, r.node.get("width")) for ch in SIDOC.project_rows(b) for r in ch.rows if r.id.endswith("cv:main")]
    assert dest.name == "K2_2" and ("K2_2|cv:main", "", 9.5) in row, row
    assert SIDOC.rename_entry(b, "K2_2", "K9") and "K9" in D.entries(SIDOC.load(b)) and not SIDOC.rename_entry(b, "K2_2", "K9")
    # neuere Fassung oder kaputte Datei: nie überschreiben
    for txt in ("v: 7\nnodes: []\n", "v: [1\n", ""):
        SIDOC.path(b).write_text(txt, encoding="utf-8")
        try:
            SIDOC.load(b)
            raise AssertionError(txt)
        except ValueError:
            pass
        PUB.move_compound_to(PUB.copy_compound_to(a / "K1", b), a)
        assert SIDOC.path(b).read_text(encoding="utf-8") == txt


# -- Prüfungen im Fenster --------------------------------------------------------------------------------------------------------
def changed(a, b):
    """Geänderte Dateien samt den ersten geänderten Zeilen."""
    import difflib
    lines = lambda d, k: (d.get(k) or b"").decode("utf-8", "replace").splitlines()       # noqa: E731
    return [(k, [x for x in difflib.unified_diff(lines(b, k), lines(a, k), lineterm="", n=0) if x[:1] in "+-"][2:14])
            for k in sorted({*a, *b}) if a.get(k) != b.get(k)]


def disk(pub):
    return {p.relative_to(pub).as_posix(): p.read_bytes() for p in sorted(Path(pub).rglob("*.elucida")) if p.is_file()}


def unchanged(pub, before):
    """Der Export ändert keinen Wert in den Projektdateien. Ergänzte Vorgaben eines geöffneten Tabs schreibt das Autosave, wenn der
    Rechner langsam ist (CLAUDE.md, „Alte Projekte beim Anschauen“). -> Stand der Dateien"""
    now = disk(pub)
    for k in {*now, *before}:
        if now.get(k) != before.get(k):
            a, b = (PRJ.read_yaml(d[k].decode("utf-8")) if k in d else None for d in (now, before))
            assert a and b and not added_only(b, a), ("Export ändert die Projektdateien", changed(now, before))
    return now


def added_only(a, b):
    """Unterschiede zweier Zustände, die mehr sind als beim Bauen eines Tabs ergänzte Vorgaben (CLAUDE.md, „Alte Projekte
    beim Anschauen“)."""
    return [x for x in differs(a, b) if ": None -> " not in x]


def check_single(w, d, note):
    """Eine Verbindung: Verweise aus Datei, Zustand und Elementen gleich; gespeicherter Vorgabeaufbau = heutige Blöcke."""
    w.open_project(d)
    pump(0.5)
    shut = [(i.ref, i.on) for i in ITEMS.items_from_state(PRJ.load(d), setup=SIDOC.setup_tabs(w))]
    live = [(i.ref, i.on) for i in SIDOC.known(w)]
    assert shut == live, (d.name, set(shut) ^ set(live))
    s0 = state_of(w)
    with written() as got:
        w.export_si_dialog()                               # ohne Dokument: der bisherige Weg
        s1 = state_of(w)
        assert SIDOC.KEY not in w.export_state, "Export legt kein Dokument an"
        assert not added_only(s0, s1), added_only(s0, s1)[:10]
        skips = list(w.last_skips)
        doc = SIDOC.current(w)
        SIDOC.store(w, doc)
        s2 = state_of(w)
        w.export_si_dialog()
        assert state_of(w) == s2, differs(s2, state_of(w))[:10]
        assert w.last_skips == skips and not w._si_report.new, (skips, w.last_skips, w._si_report.new)
        refs = [i.ref for i in SIDOC.known(w)]
        assert [r.id for ch in D.resolve(doc, SIDOC.known(w)) for r in ch.rows] == refs, refs
    assert len(got) == 2, len(got)
    same(got[0], got[1], d.name)
    note.append(f"{d.name}: {len(got[0])} blocks, {len(refs)} elements")
    SIDOC.store(w, None)


def check_series(w, d):
    """Mehrere ε-Reihen und abgewählte Tabs (S4) in der Einzel-SI: nur die Abbildungen, ohne die übrigen Tabs."""
    w.open_project(d)
    pump(0.5)
    assert [(i.ref, i.on) for i in ITEMS.items_from_state(PRJ.load(d), setup=SIDOC.setup_tabs(w))] == [(i.ref, i.on) for i in SIDOC.known(w)]
    skip = set(ITEMS.FIG_TABS) - {"eps", "irms", "hrms", "dft_figs"} | {"dft"}
    a = norm(w.si_blocks(["figs"], skip | w.si_figs_off())[0])
    SIDOC.store(w, SIDOC.current(w))
    b = norm(w.si_blocks(["figs"], skip | w.si_figs_off())[0])
    assert sum(x[0] == "image" for x in a) == 3, a         # IR, zwei Reihen; HRMS ist abgewählt
    same(a, b, d.name)
    SIDOC.store(w, None)


def run(section, report, out, w, demo_pub):
    out = Path(out) / "si_doc"
    out.mkdir(parents=True, exist_ok=True)
    with section:
        blocks = [("image", None, 1.23456, 2.0), ("figcap", "a"), ("image", None, 1.0, 2.0), ("figcap", "a")]
        from PIL import Image
        for k, col in ((0, "red"), (2, "blue")):
            f = out / str(k) / "same.png"
            f.parent.mkdir(exist_ok=True)
            Image.new("RGB", (4, 4), col).save(f)
            blocks[k] = ("image", str(f), 1.0, 2.0)
        assert norm(blocks) == norm(copy.deepcopy(blocks)) != norm(blocks[2:] + blocks[:2]), "vertauschte Bilder unbemerkt"
        check_document()
        check_project_document()
        report.append("SI document: default, reorder, chapters, own text, width and figures per page, new and missing elements: OK")
    with section:
        check_files(out)
        report.append("SI document of a project: own file only after the first change, undo, remove, move, copy, rename: OK")
    pub = {}
    with section:
        pub["full"] = full_case(demo_pub(w, out / "full"))
        w.settings.setValue("si_setup/cv", "Invented setup text for cyclic voltammetry.")
        w.settings.setValue("si_setup/epr", "Invented setup text for EPR.")
        w.close_project()
        note, before = [], disk(pub["full"])
        check_single(w, pub["full"] / "S3", note)
        check_series(w, pub["full"] / "S4")
        w.close_project()
        assert not any(p.name == SIDOC.FILE for p in pub["full"].rglob("*")) and set(disk(pub["full"])) == set(before)
        report.append("SI of a compound: written-down default gives the same blocks (" + "; ".join(note) + "): OK")
    args = {}
    with section:
        whole(w, pub["full"], out, report, args)
    with section:
        switches(w, pub["full"])
        report.append("SI document in the window: elements on and off through the existing switches, one undo step each: OK")
    with section:
        page(w, pub["full"], out)
        report.append("SI structure page: mouse and keyboard, undo, own text and width; the Word file has order, width, text and numbers "
                      "of the page: OK")
    with section:
        project_page(w, pub["full"], out)
        report.append("SI structure page of the project: no compound opened, compounds moved and switched, undo; the Word file has the "
                      "order, width, text and numbers of the page: OK")
    with section:
        structure(w, pub["full"], args)
        report.append("SI document of a compound also shapes the SI of the project; switched-off chapters are reported: OK")
    with section:
        refused(w, pub["full"])
        report.append("SI document of a newer version: no file written; switched-off chapter reported without a document too: OK")
    with section:
        few(w, pub["full"], out)
        report.append("SI of the project with kinetics as traces and a single figure of the tab Other: same blocks both ways: OK")
    w.close_project()
    for k in ("si_setup/cv", "si_setup/epr"):
        w.settings.remove(k)


def whole(w, pub, out, report, args):
    """Gesamt-SI zweier Verbindungen: ohne Dokument und Zeile für Zeile aufgeschrieben gleich, Dateien gleich. Mit denselben Teilen
    ohne neuen Export: „alles wie bisher“ (auto) und die Kapitel der Vorgabe (IR aus)."""
    dirs = [d for d in PUB.sync(pub)[0] if d.name != "S2"]     # S4 = S2 mit zweiter Reihe und Abwahl
    w.close_project()
    w.open_publication(pub)
    before = disk(pub)
    real = PSI.assemble, D.compile_project, D.project_items

    def keep(name, fn):
        def run_(*a, **k):
            args[name] = copy.deepcopy((a, k))
            return fn(*a, **k)
        return run_
    PSI.assemble, D.compile_project = keep("old", real[0]), keep("new", real[1])
    try:
        with written() as got:
            assert w.export_publication_si(pub, dirs, ALL, path=out / "full_0.docx")
            before = unchanged(pub, before)
            skips = list(w.last_skips)
            avail = SIDOC.project_items(pub, dirs, main=w)
            auto = D.default_project(ALL)
            SIDOC.save(pub, D.opened(auto, avail))
            assert not any(c.get("kind") == "auto" for n in SIDOC.load(pub)["nodes"] for c in [n] + (n.get("children") or []))
            doc = SIDOC.load(pub)
            rows = [r for ch in D.resolve(doc, avail) for r in ch.rows]
            assert not any(r.status for r in rows) and len(rows) == len(avail), [(r.id, r.status) for r in rows if r.status]
            before[SIDOC.FILE] = SIDOC.path(pub).read_bytes()
            D.project_items = keep("items", real[2])       # der letzte Aufruf hat die fertigen Teile
            assert w.export_publication_si(pub, dirs, [], path=out / "full_1.docx")       # das Dokument nennt die Kapitel
            before = unchanged(pub, before)
            assert w.last_skips == skips, (skips, w.last_skips)
    finally:
        PSI.assemble, D.compile_project, D.project_items = real
        SIDOC.save(pub, None)
    same(got[0], got[1], "aufgeschrieben")
    from zipfile import ZipFile
    xml = [ZipFile(out / f"full_{k}.docx").read("word/document.xml") for k in range(2)]
    assert xml[0] == xml[1], "Word-Dateien verschieden"
    (oa, ok), (na, nk) = args["old"], args["new"]
    usual = [k for k, _, on in PSI.SECTIONS if on]
    for sections in (ALL, usual, ["char", "nmr", "xray"], ["dft"]):
        cmps = [c for c in ok["comparisons"] if c[0].startswith("new:") or c[0] in sections or c[0] == "dft_figs" and "dft" in sections]
        parts = [(n, {k: v for k, v in p.items() if k.startswith(("new:", "_")) or k in sections or k.split("_")[-1] in sections
                      or k == "nmr_cmp" and "nmr" in sections or k == "crystal" and "xray" in sections
                      or k in ("dft_figs", "calc_tables") and "dft" in sections}) for n, p in oa[1]]
        a = PSI.assemble(oa[0], parts, sections, *oa[3:], **dict(ok, comparisons=cmps, reaction_paths=ok["reaction_paths"] if "dft" in sections else []))
        b, _rep = D.compile_project(D.default_project(sections), *na[1:], **nk)
        same(norm(a), norm(b), sections)
    report.append(f"SI of the project: written-down and automatic default give the same blocks ({len(got[0])} blocks, "
                  f"{len(avail)} elements, four choices of chapters) and leave all project files unchanged: OK")


def back(w):
    """Rückgängig, bis der Schritt abgeschlossen ist (danach gelten Änderungen wieder als eigener Schritt)."""
    w.undo()
    for _ in range(50):
        pump(0.2)
        if not w._restoring:
            return
    raise AssertionError("Rückgängig endet nicht")


def _open_s3(w, pub):
    """S3 frisch öffnen, ohne SI-Dokument."""
    w.close_project()
    w.open_project(pub / "S3")
    for _ in range(100):                                   # erst danach zählt eine Änderung als Rückgängig-Schritt
        pump(0.2)
        if not w._restoring:
            break
    pump(0.5)
    if w.export_state.pop(SIDOC.KEY, None):
        w.autosave(force=True)


def switches(w, pub):
    """An/Aus und Rückgängig am Fall mit allen Teilen."""
    _open_s3(w, pub)
    # An/Aus über die vorhandenen Schalter, je ein Rückgängig-Schritt, ohne ein Dokument anzulegen
    xr = ITEMS.items_from_state(w.get_state())
    pack = next(i.ref for i in xr if i.ref.startswith("xray:packing/"))
    for ref in ("cv:main", "fluo:decay", "overlay:nto", "overlay:tdt_table", "irms:irc_table", "dft:nics", pack, "other:oth00new"):
        n = len(w._undo)
        assert ITEMS.has_switch(w.get_state(), ref) and ITEMS.is_on(w.get_state(), ref), ref
        SIDOC.set_on(w, [ref], False)
        assert not ITEMS.is_on(w.get_state(), ref) and len(w._undo) == n + 1 and SIDOC.KEY not in w.export_state, (ref, n, len(w._undo))
        if ref in ("cv:main", "fluo:decay", "irms:irc_table", "other:oth00new"):       # die übrigen Teile dauern lange
            assert ref not in [i.ref for i in ITEMS.items(w, {ITEMS.origin(ref)})], ref
        back(w)
        assert ITEMS.is_on(w.get_state(), ref), ref
    SIDOC.set_on(w, ["dft:tables"], False)                 # ohne Schalter: steht im Dokument
    assert [r.on for ch in SIDOC.rows(w) for r in ch.rows if r.id == "dft:tables"] == [False]
    parts = w.si_parts_saved()
    w.set_si_parts(parts - {"nmr"})
    assert SIDOC.parts(w) == parts - {"nmr"} == w.si_parts_saved()
    back(w)
    back(w)
    assert SIDOC.KEY not in w.export_state


def kept(refs, shown):
    """Folge in der Datei: Kapitel nach Methode, darin die Folge der Liste (Röntgen und Rechnungen: nach Unterkapiteln)."""
    kind = lambda r: r.split("|")[-1].split(":")[0]        # noqa: E731
    assert set(refs) <= set(shown), set(refs) - set(shown)
    for k in {kind(r) for r in refs} - {"dft", "xray", "other"}:
        mine = [r for r in refs if kind(r) == k]
        assert mine == [x for x in shown if x in mine], (k, mine, shown)


def page(w, pub, out):
    """Seite „SI-Aufbau“ mit Maus und Tastatur bedienen; die Word-Datei enthält genau das."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QTextCursor
    from PySide6.QtTest import QTest
    own, hidden, size = w.settings.value("ui/panel_cv"), w.isHidden(), w.size()
    w.settings.setValue("ui/panel_cv", True)
    w.show()
    w.resize(1400, 900)
    try:
        _open_s3(w, pub)
        w.build_ui()                                       # Werkzeugleiste mit dem einen Exportknopf
        w.show_tab("export")
        pump(0.5)
        w._init_undo()
        s0, n0 = w._snap(), len(w._undo)
        t = w.export_tab
        assert not t.si_open and w.btn_export_top.isHidden()
        QTest.mouseClick(t.seg_page, Qt.LeftButton, pos=QPoint(t.seg_page.width() - 20, 18))
        pump(0.4)
        page_ = lambda: w.export_tab.si_page               # noqa: E731
        rows = lambda key: [x.id for x in page_().list.lines if x.key == key and x.kind != "chapter"]     # noqa: E731
        row = lambda id_: page_().list.rows[id_]           # noqa: E731
        assert t.si_open and not w.btn_export_top.isHidden() and w.btn_export_top.text() == T("act_si_short")
        assert w._snap() == s0 and len(w._undo) == n0 and SIDOC.KEY not in w.export_state, "Zeigen ändert den Zustand"
        t.seg_page.choose(0)
        w.show_tab("cv")
        pump(0.3)
        assert w.btn_export_top.text() == T("btn_export") and w.btn_export_top.isVisible()
        w.show_tab("export")
        pump(0.5)
        assert w.btn_export_top.isHidden(), "Seite „Dateien“ hat eigene Knöpfe"
        t.seg_page.choose(1)
        pump(0.2)
        w._init_undo()                                     # der CV-Tab ist jetzt gebaut
        known = SIDOC.known(w)
        assert rows("figs") == [i.ref for i in known if i.chapter == "figs"], rows("figs")
        assert not page_().list.current and page_().c_doc.isVisible() and not page_().back.isVisible()

        # Ziehen: SEC vor die erste Abbildung; Rückgängig, Wiederholen
        def drag(id_, to_y):
            r = row(id_)
            QTest.mousePress(r, Qt.LeftButton, pos=QPoint(150, 15))
            for y in (r.y() + 5, (r.y() + to_y) // 2, to_y):
                QTest.mouseMove(r, QPoint(150, y - r.y()))
                pump(0.05)
            assert page_().list.gap.isVisible()
            QTest.mouseRelease(r, Qt.LeftButton, pos=QPoint(150, to_y - r.y()))
            pump(0.3)
        first = rows("figs")[0]
        drag("sec:main", row(first).y() + 4)
        assert rows("figs")[:2] == ["sec:main", first] and len(w._undo) == n0 + 1, (rows("figs")[:3], len(w._undo))
        assert page_().list.current == "sec:main" and page_().c_item.isVisible() and page_().back.isVisible()
        back(w)
        assert w.export_tab.si_open and rows("figs")[0] == first and SIDOC.KEY not in w.export_state
        w.redo()
        while w._restoring:
            pump(0.2)
        assert rows("figs")[0] == "sec:main" and page_().list.current == "sec:main", "Ansicht nach Rückgängig"
        # Esc bricht das Ziehen ab
        r = row("cv:main")
        order = rows("figs")
        QTest.mousePress(r, Qt.LeftButton, pos=QPoint(150, 15))
        QTest.mouseMove(r, QPoint(150, -60))
        QTest.keyClick(page_().list, Qt.Key_Escape)
        QTest.mouseRelease(r, Qt.LeftButton, pos=QPoint(150, -60))
        assert rows("figs") == order and not page_().list.gap.isVisible()

        # Tastatur: Pfeile wählen, Strg+Pfeil verschiebt samt Fokus, Leertaste schaltet, auch über die Kapitelgrenze
        row("cv:main").setFocus()
        page_().list.pick("cv:main", focus=True)
        i = rows("figs").index("cv:main")
        QTest.keyClick(row("cv:main"), Qt.Key_Down, Qt.ControlModifier)
        assert rows("figs").index("cv:main") == i + 1 and w.focusWidget() is row("cv:main")
        QTest.keyClick(row("cv:main"), Qt.Key_Up, Qt.ControlModifier)
        assert rows("figs").index("cv:main") == i
        QTest.keyClick(row("cv:main"), Qt.Key_Up)
        assert page_().list.current == rows("figs")[i - 1] and w.focusWidget() is row(rows("figs")[i - 1])
        page_().list.pick("hcell:main", focus=True)
        n = len(w._undo)
        QTest.keyClick(row("hcell:main"), Qt.Key_Space)
        assert not ITEMS.is_on(w.get_state(), "hcell:main") and not row("hcell:main").box.isChecked() and len(w._undo) == n + 1
        page_().list.pick("xray", focus=True)
        QTest.keyClick(row("xray"), Qt.Key_Up, Qt.ControlModifier)
        heads = [x.id for x in page_().list.lines if x.kind == "chapter"]
        assert heads.index("xray") == heads.index("methods") - 1 and w.focusWidget() is row("xray"), heads
        QTest.mouseClick(row("methods").box, Qt.LeftButton, pos=QPoint(8, 12))
        pump(0.2)
        assert "methods" not in w.si_parts_saved() and not row("methods").box.isChecked()
        QTest.keyClick(row("methods"), Qt.Key_Left)
        assert not rows("methods") and "methods" in page_().view["folds"]

        # Breite, je Seite und Unterschrift in der Karte; von der Zeile sichtbar zurück zum Dokument
        page_().list.pick("cv:main", focus=True)
        QTest.keyClick(row("cv:main"), Qt.Key_Return)
        c = page_().t_item
        assert w.focusWidget() is c.cb and c.width_.isVisible() and c.per.isVisible()
        c.width_.spin.setFocus()
        c.width_.spin.selectAll()
        QTest.keyClicks(c.width_.spin.lineEdit(), "7")
        QTest.keyClick(c.width_.spin, Qt.Key_Return)
        assert D.find(SIDOC.stored(w), "cv:main")[0]["key"] == "figs" and c.row.node["width"] == 7.0, c.row.node
        page_().list.pick("epr:spectra")
        c.cap.ed.setFocus()
        c.cap.ed.setPlainText("Invented caption for the file.")
        QTest.mouseClick(page_().b_back, Qt.LeftButton)
        assert c.isVisible() is False and page_().c_doc.isVisible() and page_().list.current == ""
        assert next(r_ for ch in page_().chapters for r_ in ch.rows if r_.id == "epr:spectra").node["caption"] == "Invented caption for the file."
        # eigener Text mit Format, hinter der gewählten Zeile
        page_().list.pick("cv:main")
        page_().b_text.click()
        f = page_().t_text.text
        assert w.focusWidget() is f.ed and rows("figs").index("cv:main") == rows("figs").index(page_().list.current) - 1
        QTest.keyClicks(f.ed, "Invented remark on H2O.")
        cur = f.ed.textCursor()
        cur.setPosition(20)
        cur.setPosition(21, QTextCursor.KeepAnchor)
        f.ed.setTextCursor(cur)
        next(b for b in f.findChildren(type(w.btn_export_top)) if b.text() == "X₂").click()
        page_().list.pick("", focus=True)
        text = next(r_ for r_ in rows("figs") if r_.startswith("t"))
        assert D.find(SIDOC.stored(w), text)[0]["children"][rows("figs").index(text)]["html"] == "Invented remark on H<sub>2</sub>O."
        # ein Element verschwindet: Zeile bleibt mit Hinweis
        gone = next(e for e in w.other_state["entries"] if e["uid"] == "oth00new")
        w.other_state["entries"].remove(gone)
        w.replace_tab("other")
        w.push_undo()
        page_().refresh()
        assert next(x for x in page_().list.lines if x.id == "other:oth00new").status == "missing" and page_().t_doc.rows_[1].isVisible()

        r = row("other:oth00new")                          # Papierkorb in der Zeile, Rückgängig bringt sie zurück
        assert r.trash.isVisible() and not r.box.isVisible()
        QTest.mouseClick(r.trash, Qt.LeftButton)
        assert "other:oth00new" not in rows("figs")
        back(w)
        assert "other:oth00new" in rows("figs")
        # schmaleres Fenster: die Vorschau bleibt bei der gewählten Zeile
        page_().list.pick("cv:main")
        for width in (1200, 1400):
            w.resize(width, 900)
            pump(0.4)
            v = page_().preview

            def at():                                      # Seiten werden nach dem Ändern der Breite neu gesetzt: warten, bis es steht
                i_, box = v.paper.boxes("cv:main")[0]
                return v.paper.rect_of(i_, box).top() - v.verticalScrollBar().value()
            assert until(lambda: -2 <= at() < v.viewport().height()), (width, at(), v.viewport().height())

        # „SI (Word)“ in der Werkzeugleiste schreibt genau diesen Aufbau, bei dunklem Canvas dieselben hellen Bilder
        mode = w.settings.value("ui/canvas")
        w.set_canvas_mode("dark")
        pump(0.3)
        shown = [r_.id for ch in page_().chapters if ch.on for r_ in ch.rows if r_.on and r_.status != "missing"]
        with written() as got:
            real, seen = SI.write_docx, []

            def keep(path, blocks, *a, **k):
                seen.append(blocks)
                return real(path, blocks, *a, **k)
            SI.write_docx = keep
            try:
                QTest.mouseClick(w.btn_export_top, Qt.LeftButton)
            finally:
                SI.write_docx = real
        from PIL import Image
        for b in seen[0]:
            if b[0] == "image" and Path(b[1]).stem in ("S3_cv", "S3_sec", "S3_irms"):
                with Image.open(b[1]) as im:
                    assert min(im.convert("RGB").getpixel((3, 3))) > 250, (b[1], "dunkles Bild in Word")
        w.set_canvas_mode(mode or "system")
        assert len(got) == 1 and any(T("si_doc_missing") in x for x in w.last_skips), (len(got), w.last_skips)
        refs = list(dict.fromkeys(b[1].ref for b in seen[0] if len(b) > 1 and getattr(b[1], "ref", "")))
        kept(refs, shown)
        assert {"sec:main", "cv:main", text, "epr:spectra"} <= set(refs) and refs[refs.index(text) - 1] == "cv:main", (shown, refs)
        assert refs.index("sec:main") < refs.index("irms:main") and shown.index("sec:main") < shown.index("irms:main"), (shown, refs)
        assert "hcell:main" not in refs and not any(x.startswith("methods:") for x in refs)
        from zipfile import ZipFile
        with ZipFile(max((pub / "S3" / PRJ.SI_DIR).glob("*_SI.docx"), key=lambda p_: p_.stat().st_mtime)) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        k = xml.index("Invented remark on H")
        assert f'cx="{round(7 * 360000)}"' in xml[max(0, k - 9000):k], "Breite"
        assert xml.index("UV-Vis-SEC") < k < xml.index("Invented caption for the file.") and "Data processing and fitting" not in xml
        # Nummern der Seite = Nummern in Word (alles ist jetzt einmal erzeugt)
        from elucida.app.si_preview import numbers
        nums = numbers(seen[0])
        tags = {x.id: x.tag for x in page_().list.lines}
        assert tags["sec:main"] == f"S{nums['sec:main'][0][0]}" and tags["cv:main"] == f"S{nums['cv:main'][0][0]}", (tags, nums)
        assert numbers(page_().blocks) == nums and not page_().b_draw.isVisible(), "Vorschau und Datei verschieden nummeriert"
        # Vorgabe wählen: Karten stehen beim Dokument, Bezeichnung wirkt auf Nummern der Liste; zurück lässt sie stehen
        page_().list.pick("")
        cards = page_().topics
        assert list(cards) == ["style", "form", "rules", "check"] and all(c.isVisible() for c in page_().doc_cards)
        cards["form"].set(naming="supplementary")
        assert {x.id: x.tag for x in page_().list.lines}["sec:main"] == tags["sec:main"][1:] and page_().own
        page_().t_doc.b_reset.click()
        assert not page_().own and SIDOC.stored(w)["form"]["naming"] == "supplementary" and rows("figs")[0] == first
        back(w)
        back(w)
        assert "form" not in SIDOC.stored(w) and rows("figs")[0] == "sec:main"
        # zurück zum üblichen Aufbau, rückgängig zu machen
        page_().t_doc.b_reset.click()
        assert SIDOC.KEY not in w.export_state and not page_().t_doc.r_reset.isVisible() and T("si_reset_done") in w.last_notice[0]
        back(w)
        assert SIDOC.stored(w) is not None and rows("figs")[0] == "sec:main"
        # Hochstellung in der Liste; die Fläche der gewählten Zeile berührt keinen Nachbarn
        r_ = next(x for x in page_().list.lines if x.id == text)
        assert r_.rich == "Invented remark on H<sub>2</sub>O.", r_
        for id_ in (text, "cv:main", "syn:text"):
            page_().select(id_)
            clear(page_().preview.paper, id_)
        # Sprache und Design wechseln: Nummern bleiben, und die Seite liest beim Neuaufbau keine leeren Felder in den Zustand
        tags, glob = {x.id: x.tag for x in page_().list.lines if x.tag.startswith("S")}, dict(w.glob)
        assert "cv:main" in tags
        for change in lang_and_theme(w):
            change()
            pump(0.8)
            assert page_().isVisible() and w.glob == glob, differs(glob, w.glob)
            assert {x.id: x.tag for x in page_().list.lines if x.tag.startswith("S")} == tags
        while w._undo[1:]:
            back(w)
    finally:
        if own is None:
            w.settings.remove("ui/panel_cv")
        else:
            w.settings.setValue("ui/panel_cv", own)
        w.close_project()
        w.build_ui()
        w.resize(size)
        w.setHidden(hidden)


def lang_and_theme(w):
    """Andere Sprache, anderes Design und beides zurück."""
    from elucida.app.i18n import get_lang
    lang, dark, theme = get_lang(), STYLE._mode == "dark", w._theme_mode()
    return [lambda: w.switch_lang("en" if lang == "de" else "de"), lambda: w.switch_theme("light" if dark else "dark"),
            lambda: w.switch_lang(lang), lambda: w.switch_theme(theme)]


def clear(paper, ref):
    """Hervorgehobene Zeile der Vorschau: Luft ringsum, kein anderer Inhalt darunter."""
    s, n = paper.scale(), 0
    for i, pg in enumerate(paper.pages):
        for area in paper.marked(i, pg, s):
            n += 1
            for b in pg:
                solid = paper._solid(b, paper.rect_of(i, b), s)
                assert b.ref == ref or not area.intersects(solid), (ref, b.ref, b.kind, area, solid)
                assert b.ref != ref or not area.intersects(solid) or solid.top() - area.top() >= 2 and area.bottom() - solid.bottom() >= 2, (b, area, solid)
    assert n, ref


def project_page(w, pub, out):
    """Seite „SI-Aufbau“ des Projekts: Liste und Vorschau ohne eine Verbindung zu öffnen, Bedienung, geschriebene Datei."""
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    own, hidden, size = w.settings.value("ui/panel_cv"), w.isHidden(), w.size()
    keep = {k: w.settings.value(k) for k in ("pub_si_sections", "pub_si_toc", "pub_si_methods")}
    w.settings.setValue("ui/panel_cv", True)
    w.settings.setValue("pub_si_sections", ",".join(ALL))
    w.close_project()
    w.close_publication()
    w.__dict__.pop("_si_view_pub", None)
    w.show()
    w.resize(1400, 900)
    opened, real_open = [], w.open_project
    try:
        w.build_ui()
        w.__dict__.pop("pub_page", None)                   # Projektseite in der neuen Oberfläche
        w.open_publication(pub)
        before = disk(pub)
        pp = w.pub_page
        ex = pp.export_page
        pp.project_tabs.setCurrentWidget(ex)
        pump(0.5)
        assert type(ex).__name__ == "ProjectExport" and not pp.b_si.isVisible()
        w.open_project = lambda *a, **k: opened.append(a)
        QTest.mouseClick(ex.seg_page, Qt.LeftButton, pos=QPoint(ex.seg_page.width() - 20, 18))
        pump(0.5)
        pg = ex.si_page
        lines = lambda key: [x.id for x in pg.list.lines if x.key == key and x.kind != "chapter"]     # noqa: E731
        assert ex.si_open and pp.b_si.isVisible() and disk(pub) == before and not opened and not w.project_dir, "Zeigen ändert nichts"
        shown = [r.id for ch in pg.chapters for r in ch.rows]
        assert shown == [i.ref for i in SIDOC.project_items(pub, main=w)] and not any(r.status for ch in pg.chapters for r in ch.rows)
        assert lines("uvvis")[1:4] == ["uvvis//S2", "uvvis//S3", "uvvis//S4"] and not w.act_undo.isEnabled(), lines("uvvis")
        # Verbindung im Kapitel verschieben (Tastatur), aufklappen, Element verschieben (Maus)
        pg.list.pick("uvvis//S3", focus=True)
        QTest.keyClick(pg.list.rows["uvvis//S3"], Qt.Key_Up, Qt.ControlModifier)
        pump(0.2)
        assert lines("uvvis")[1:4] == ["uvvis//S3", "uvvis//S2", "uvvis//S4"] and SIDOC.path(pub).is_file(), lines("uvvis")
        assert w.focusWidget() is pg.list.rows["uvvis//S3"] and pg.c_group.isVisible()
        w.undo()
        assert lines("uvvis")[1:4] == ["uvvis//S2", "uvvis//S3", "uvvis//S4"] and not SIDOC.path(pub).exists() and disk(pub) == before
        w.redo()
        assert lines("uvvis")[1] == "uvvis//S3"
        pg.list.pick("uvvis//S3", focus=True)
        QTest.keyClick(pg.list.rows["uvvis//S3"], Qt.Key_Right)
        inner = [x for x in pg.list.lines if x.key == "uvvis" and x.depth]
        assert {"S3|eps:fig/S3", "S3|uvkin:main", "S3|other:" + next(e["uid"] for e in SIDOC.state_of(pub / "S3")[1]["other"]["entries"])} <= \
            {x.id for x in inner} and not any(x.title.startswith("S3 · ") for x in inner), inner
        assert len({x.box.x() for x in pg.list.rows.values()}) == 1, "check boxes in one column"
        assert pg.list.rows["S3|uvkin:main"]._room().x() > pg.list.rows["uvvis//S3"]._room().x() == pg.list.rows["uvvis"]._room().x()
        r = pg.list.rows["S3|uvkin:main"]
        to = pg.list.rows["S3|eps:fig/S3"].y() + 3
        QTest.mousePress(r, Qt.LeftButton, pos=QPoint(180, 15))
        for y in (r.y() - 6, (r.y() + to) // 2, to):
            QTest.mouseMove(r, QPoint(180, y - r.y()))
        QTest.mouseRelease(r, Qt.LeftButton, pos=QPoint(180, to - r.y()))
        pump(0.2)
        inner = lines("uvvis")
        assert inner.index("S3|uvkin:main") == inner.index("S3|eps:fig/S3") - 1, inner
        # Breite, eigener Text, abgewählt in der Verbindung nur zum Ansehen
        pg.select("S3|cv:main")
        c = pg.t_item
        assert c.isVisible() and c.b_tab.text() == T("si_open_comp", name="S3")
        c.width_.src.setValue(8.0)
        pg.b_text.click()
        pg.t_text.text.ed.setPlainText("Invented remark on the project.")
        pg.select("")
        text = next(x for x in lines("cv") if x.startswith("t"))
        lock = next(x for x in pg.list.lines if x.id.startswith("S4|cv:") or x.id == "irms//S4")
        assert next(r_ for ch in pg.chapters for r_ in ch.rows if r_.id == "S4|hrms:main").on is False and pg.src.locked(pg._find("S4|hrms:main")[1]), lock
        # Kapitel aus: dieselben Kästchen auf der Seite „Dateien“, in beide Richtungen
        for key in ("dft", "xray", "nmr"):
            QTest.mouseClick(pg.list.rows[key].box, Qt.LeftButton, pos=QPoint(8, 12))
        assert ex.si_card.sections() == [k for k in ALL if k not in ("dft", "xray", "nmr")]
        ex.si_card.cbs["char"].setChecked(False)
        pg.refresh()
        assert not next(ch for ch in pg.chapters if ch.key == "char").on and w.settings.value("pub_si_sections") == ",".join(ALL)
        # „Gesamt-SI“ oben rechts
        w.open_project = real_open
        want = [r_.id for ch in pg.chapters if ch.on for r_ in ch.rows if r_.on]
        real, seen = SI.write_docx, []

        def keep_(path, blocks, *a, **k):
            seen.append((path, blocks))
            return real(path, blocks, *a, **k)
        SI.write_docx = keep_
        try:
            QTest.mouseClick(pp.b_si, Qt.LeftButton)
        finally:
            SI.write_docx = real
        assert len(seen) == 1, w.last_skips
        pump(0.5)
        blocks = seen[0][1]
        refs = list(dict.fromkeys(b[1].ref for b in blocks if len(b) > 1 and getattr(b[1], "ref", "")))
        kept(refs, want)
        assert {"S3|cv:main", text, "S3|uvkin:main"} <= set(refs) and refs[refs.index(text) - 1] == "S3|cv:main", (want, refs)
        from zipfile import ZipFile
        done = [p for p in Path(pub).rglob(Path(seen[0][0]).name) if ".elucida" not in p.parts]      # erst fertig an seinen Platz
        assert len(done) == 1 and not Path(seen[0][0]).exists(), (done, seen[0][0])
        with ZipFile(done[0]) as z:
            xml = z.read("word/document.xml").decode("utf-8")
        k = xml.index("Invented remark on the project.")
        assert f'cx="{round(8 * 360000)}"' in xml[max(0, k - 9000):k] and "Computational Section" not in xml
        now = disk(pub)
        now.pop(SIDOC.FILE)
        assert now == before, ("Export ändert Projektdateien", [k for k in sorted({*now, *before}) if now.get(k) != before.get(k)])
        # danach echte Bilder und Nummern, ohne neu zu öffnen
        pg = w.pub_page.export_page.si_page
        assert w.pub_page.export_page.si_open and not w.project_dir
        from elucida.app.si_preview import numbers
        nums = numbers(blocks)
        assert numbers(pg.blocks) == nums and pg.preview.unsure is None, (pg.preview.unsure, len(nums))
        pg.select("S3|cv:main")
        assert next(x for x in pg.list.lines if x.id == "S3|cv:main").tag == f"S{nums['S3|cv:main'][0][0]}"
        clear(pg.preview.paper, "S3|cv:main")
        for change in lang_and_theme(w):                   # Sprache und Design: Seite offen, Nummern bleiben
            change()
            pump(0.8)
            pg = w.pub_page.export_page.si_page
            assert w.pub_page.export_page.si_open and numbers(pg.blocks) == nums and pg.preview.unsure is None, pg.preview.unsure
        # zurück zum üblichen Aufbau
        pg.select("")
        pg.t_doc.b_reset.click()
        assert not SIDOC.path(pub).exists() and not pg.own
        w.undo()
        assert SIDOC.path(pub).is_file() and pg.own
        while w.pub_page.export_page.can_undo(-1):
            w.undo()
        assert not SIDOC.path(pub).exists()
    finally:
        w.open_project = real_open
        for k, v in dict(keep, **{"ui/panel_cv": own}).items():
            if v is None:
                w.settings.remove(k)
            else:
                w.settings.setValue(k, v)
        SIDOC.path(pub).unlink(missing_ok=True)
        w.close_publication()
        w.build_ui()
        w.__dict__.pop("pub_page", None)
        w.resize(size)
        w.setHidden(hidden)


def structure(w, pub, args):
    """Eigener Aufbau einer Verbindung in der Gesamt-SI, K41. args: Teile der Gesamt-SI aus `whole` (nichts neu gezeichnet)."""
    s3 = pub / "S3"
    _open_s3(w, pub)
    its = SIDOC.known(w)
    doc = D.move(SIDOC.current(w), its, "sec:main", "figs", 0)
    doc = D.set_node(doc, its, "cv:main", width=7)
    at = next(k for k, c in enumerate(next(n for n in doc["nodes"] if n["key"] == "figs")["children"]) if c.get("ref") == "cv:main")
    doc, text = D.add_text(doc, its, "figs", at + 1, "Invented remark on S3 in H<sub>2</sub>O.")
    SIDOC.store(w, doc)
    w.autosave(force=True)
    w.close_project()
    assert SIDOC.has_own(s3) and not SIDOC.has_own(pub / "S4")
    usual = [k for k, _, on in PSI.SECTIONS if on]
    assert f"S3|text:{text}" in [i.ref for i in SIDOC.project_items(pub)]
    col = SIDOC.collector(w, pub, [s3, pub / "S4"], usual)       # der Export nimmt damit den Weg über das Dokument
    assert col.want["S3"] >= {"cv", "sec", "dft"} and "cmp" not in str(col.want) and "demo0sp0irms" not in col.cmp, (col.want, col.cmp)
    assert SIDOC.collector(w, pub, [pub / "S4"], usual) is None
    (meta, comps, *rest), kw = copy.deepcopy(args["items"])
    for c in comps:
        if c.entry == "S3":
            c.items = D.own_order(c.items, SIDOC.stored_in(s3))
    blocks, rep = D.compile_project(D.default_project(usual), D.project_items(meta, comps, *rest, **kw), meta)
    k = next(k for k, b in enumerate(blocks) if b[0] == "image" and Path(b[1]).stem == "S3_cv")
    assert blocks[k][2] == 7.0 and any("remark on S3" in str(b) for b in blocks[k:k + 5]), blocks[k:k + 5]
    off = [x for x in rep.unplaced if x[1] == "IR and Mass Spectra"]
    assert len(off) == 2, rep.unplaced                     # K41: Abbildung aus „Weitere“ und Vergleich
    w.open_project(s3)
    SIDOC.store(w, None)
    w.autosave(force=True)


def few(w, pub, out):
    """Gesamt-SI mit der Kinetik als Verlauf und nur einer Abbildung in „Weitere“ (`full_case`: Titration, sechs Abbildungen)."""
    from elucida.tabs.uvkin import UVKinTab
    chapter = []

    def edit(s):
        s["uvkin"]["view"] = "trace"
        s["other"]["entries"] = s["other"]["entries"][:1]
        chapter.append(s["other"]["entries"][0]["chapter"])
        s["export"] = {"si_off": [k for k in ITEMS.FIG_TABS if k not in ("uvkin", "other")]}
    w.close_project()
    _edit(pub / "S3/project.elucida", edit)
    sections = list(dict.fromkeys(["uvvis"] + [c for c in chapter if c in ALL]))
    views, orig = [], UVKinTab.si_figure
    UVKinTab.si_figure = lambda self, *a, **k: views.append(self.st.get("view")) or orig(self, *a, **k)
    try:
        with written() as got:
            assert w.export_publication_si(pub, [pub / "S3"], sections, path=out / "few_0.docx")
            SIDOC.save(pub, D.opened(D.default_project(sections), SIDOC.project_items(pub, [pub / "S3"], main=w)))
            assert w.export_publication_si(pub, [pub / "S3"], [], path=out / "few_1.docx")
    finally:
        UVKinTab.si_figure = orig
        SIDOC.save(pub, None)
    names = [Path(str(b[1][0])).stem for b in got[0] if b[0] == "image" and "comparison" not in str(b[1][0])]
    assert set(views) == {"trace"} and sum("uvkin" in n for n in names) == 1 and len(names) == 2, (views, names)
    same(got[0], got[1], "Verlauf, eine weitere Abbildung")


def refused(w, pub):
    """Neuere Fassung; Meldung über ein abgewähltes Kapitel ohne Dokument."""
    _open_s3(w, pub)
    # neuere Fassung: keine Datei mit anderem Aufbau
    w.export_state[SIDOC.KEY] = {"v": 99, "nodes": []}
    with written() as got:
        w.export_si_dialog()
    assert not got and w.si_parts_saved(), "neuere Fassung"
    w.export_state.pop(SIDOC.KEY)
    # ohne Dokument meldet auch der bisherige Weg, was wegen eines abgewählten Kapitels fehlt
    with w.collecting_skips():
        w.si_compound_parts(["uvvis"], False)
    want = T("si_doc_chapter_off", chapter="IR and Mass Spectra")
    assert any(want in x and "S3" in x for x in w.last_skips), w.last_skips
