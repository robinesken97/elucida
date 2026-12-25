"""elucida/selftest_orbpanel.py - Selbsttest-Gruppe „orbpanel“: Orbitalübersicht des DFT-Tabs. Alle Orbitale sind erfunden: eine
erweiterte Hückel-Rechnung an all-trans-Hexatrien mit idealisierter Geometrie. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import math
import time
import zipfile
from pathlib import Path

import numpy as np

from elucida.app.exporting import new_fig, size_cm
from elucida.app.i18n import T
from elucida.core import orbitals as ORB
from elucida.core import orbpanel as OP
from elucida.selftest_exports import Bench, pump

_S1 = {"C": ([71.6168370, 13.0450960, 3.5305122], [0.15432897, 0.53532814, 0.44463454]),
       "H": ([3.42525091, 0.62391373, 0.16885540], [0.15432897, 0.53532814, 0.44463454])}
_C2 = ([2.9412494, 0.6834831, 0.2222899], [-0.09996723, 0.39951283, 0.70011547], [0.15591627, 0.60768372, 0.39195739])


def hexatriene():
    """(Elemente, Lagen in Å), eben, idealisiert."""
    xy, a = [(0.0, 0.0)], math.radians(30)
    for k in range(5):
        r = 1.35 if k % 2 == 0 else 1.45
        xy.append((xy[-1][0] + r * math.cos(a), xy[-1][1] + (1 if k % 2 == 0 else -1) * r * math.sin(a)))
    els, X = ["C"] * 6, [np.array([x, y, 0.0]) for x, y in xy]
    for k in range(6):
        up = -1 if k % 2 == 0 else 1
        els.append("H")
        X.append(X[k] + np.array([0.0, up * 1.09, 0.0]))
        if k in (0, 5):
            els.append("H")
            X.append(X[k] + 1.09 * np.array([math.cos(a) * (-1 if k == 0 else 1), -up * math.sin(a), 0.0]))
    return els, np.array(X)


def make_molden(path, spins=False, occ=None):
    """Molden-Datei (erfunden): 38 Orbitale, HOMO = MO 22; p-Funktionen der Ebene tiefer, damit MO 21 bis 24 alle pi sind. spins: α und β (Radikalkation, β-HOMO = MO 21); occ:
    {Nummer: Besetzung} gebrochen besetzter Orbitale."""
    els, X = hexatriene()
    L = ["[Molden Format]", "[Title]", " invented example (extended Hueckel)", "[Atoms] AU"]
    L += [f"{e} {i + 1} {6 if e == 'C' else 1} " + " ".join(f"{v / ORB.BOHR:.8f}" for v in p) for i, (e, p) in enumerate(zip(els, X))]
    L += ["[GTO]"]
    shells, h = [], []
    for i, e in enumerate(els):
        L.append(f" {i + 1} 0")
        for t, l, (ex, co) in [("s", 0, _S1[e])] + ([("s", 0, _C2[:2]), ("p", 1, (_C2[0], _C2[2]))] if e == "C" else []):
            L.append(f" {t} {len(ex)} 1.00")
            L += [f" {a:.8E} {c:.8E}" for a, c in zip(ex, co)]
            shells.append((i, l, ex, co))
        L.append("")
        h += [-300.0, -21.4, -14.5, -14.5, -11.4] if e == "C" else [-13.6]
    n = len(h)
    b = ORB.Basis(dict(els=els, xyz=X / ORB.BOHR, shells=shells, pure={}, mos=[dict(c=c, spin="a") for c in np.eye(n)]))
    b.setup()
    H = 1.75 * b.S * (np.add.outer(h, h) / 2)
    H[np.diag_indices(n)] = h
    x, U = np.linalg.eigh(b.S)
    S12 = U @ np.diag(x ** -0.5) @ U.T
    E, V = np.linalg.eigh(S12 @ H @ S12)
    C = S12 @ V
    L.append("[MO]")
    for spin, last, shift in (("Alpha", 22, 0.0), ("Beta", 21, 0.4)) if spins else (("Alpha", 22, 0.0),):
        for k in range(n):
            o = (1.0 if spins else 2.0) if k < last else 0.0
            L += [" Sym= A", f" Ene= {(E[k] + shift) / ORB.HARTREE_EV:.8f}", f" Spin= {spin}", f" Occup= {(occ or {}).get(k + 1, o):.6f}"]
            L += [f" {j + 1} {C[j, k]:.10f}" for j in range(n)]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(L) + "\n", encoding="utf-8")
    return Path(path)


# ---------------------------------------------------------------------------- Abschnitte
def choice(report):
    """Auswahl, Beschriftung, Ausschnitt und Lagen ohne Oberfläche."""
    def rows(table):
        names = {s: ORB.frontier_names(s, table) for s in table}
        return OP.rows_of(table, names, {(no, s): dict(file="x", mo=no) for s in table for no, _, _ in table[s]})
    one = {"": [(k, 2.0 if k <= 10 else 0.0, -20.0 + k) for k in range(1, 21)]}
    st = dict(OP.DEFAULT)
    ids = lambda s, r=None: [x["id"] for _, b in OP.blocks(r or rows(one), {**st, **s}) for x in b]      # noqa: E731
    assert ids({}) == [str(k) for k in range(7, 15)]                             # HOMO−3 bis LUMO+3
    assert ids(dict(below=0, above=0, order="desc")) == ["11", "10"]
    assert ids(dict(mode="abs", lo=12, hi=9, off=["11"])) == ["9", "10", "12"]
    assert ids(dict(below=99, above=99)) == [str(k) for k in range(1, 21)]
    two = {"a": [(k, 1.0 if k <= 5 else 0.0, -9.0 + k) for k in range(1, 9)], "b": [(k, 1.0 if k <= 4 else 0.0, -8.0 + k) for k in range(1, 9)]}
    got = OP.blocks(rows(two), {**st, "below": 0, "above": 0})
    assert [(s, [r["no"] for r in b]) for s, b in got] == [("a", [5, 6]), ("b", [4, 5])]
    r = got[0][1][0]
    assert OP.parts(r, st) == [["HOMO", "MO 5"], ["\u22124.00 eV"]] and OP.parts(r, {**st, "occ": True}, True)[0][0] == "HOMO α"
    assert OP.lines(r, {**st, "occ": True}, len, 99) == ["HOMO (MO 5)", "\u22124.00 eV, $n$ = 1.00"]
    assert OP.lines(r, {**st, "occ": True}, len, 10) == ["HOMO", "MO 5", "\u22124.00 eV", "$n$ = 1.00"]
    assert OP.parts(r, {**st, "name": False, "number": False})[0] == ["MO 5"]      # nie ganz ohne Kennung
    zero = rows({"": [(1, 2.0, 0.0), (2, 0.0, 0.0)]})
    assert all(x["ev"] is None for x in zero)                                    # Datei ohne Energien: keine erfinden
    frac = {"": [(1, 2.0, -9.0), (2, 1.2, -5.0), (3, 0.8, -1.0)]}
    assert not OP.blocks(rows(frac), st) and len(ids(dict(mode="abs", lo=2, hi=3), rows(frac))) == 2
    # aktiver Raum: nur ein eindeutiger Block, die Ausgabe geht vor
    def space(occ, results=()):
        a = OP.active_space(rows({"": [(k, o, -1.0) for k, o in enumerate(occ)]}), results)
        return a and (a["lo"], a["hi"], a["electrons"])
    res = dict(method="CASSCF", active_electrons=4, active_orbitals=4, active_start=1, states=[], expected_roots={})
    assert space([2, 2, 1.9, 0.1, 0, 0]) == (2, 3, 2) and space([2, 2, 1.9, 0.1, 0, 0], [res]) == (1, 4, 4)
    assert space([2, 2, 1.9, 0.1, 0, 0], [{**res, "active_electrons": 6}]) == (2, 3, 2)          # andere Rechnung: nicht verwenden
    assert not space([2, 1, 0]) and not space([2, 2, 0]) and not space([1.99, 1.95, 0.05, 0.01])  # ROHF, HF, korrelierte Rechnung
    assert not space([2, 1.9, 2, 0.1, 0]) and not space([2, 1.9, 0.3, 0])
    P = np.random.default_rng(1).normal(size=(4000, 3)) * (3.0, 1.0, 0.5)
    Q = OP.hull(P)
    for a in np.random.default_rng(2).normal(size=(30, 3)):
        a = a / np.linalg.norm(a)
        assert len(Q) < 600 and 0 <= (P @ a).max() - (Q @ a).max() < 0.1
    at = OP.layout([5, 2], 4, 6.0, 0.5, 0.3, 0.2)
    xs = [x + at["tile"][0] for b in at["tiles"] for x, _ in b]
    assert max(xs) < 6.0 + 1e-9 and len(at["heads"]) == 2 and at["tiles"][1][0][1] > at["tiles"][0][4][1] + at["tile"][1] + 0.3
    base, top = np.zeros((2, 2, 4), np.uint8), np.zeros((2, 2, 4), np.float32)
    base[0, 0], top[1, 0] = (255, 0, 0, 255), (0, 0, 1, 0.5)                      # oben links; Zeile 0 des Orbitals ist unten
    out = OP.over(top, base)
    assert tuple(out[0, 0]) == (128, 0, 128, 255) and not out[1].any()
    report.append("Orbital overview: range by HOMO/LUMO or number, alpha/beta blocks, labels, common frame, layout: OK")


def _open(bench, name, **kw):
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("dft")
    pump(0.2)
    t = w.dft_tab
    e = t.load_molden(str(make_molden(bench.out / "in" / name, **kw)))
    assert e is not None and t.entry() is e, w.last_notice
    for x in t.entries():                                      # Übersichten der Abschnitte davor (auch derselben Geometrie)
        x.pop("orbpanel", None)
    t.sync_widgets()
    pump(0.2)
    return w, t, e


def page(bench, report):
    """Knopf → Seite; Kacheln gleich groß und gleich ausgerichtet wie die Einzelansicht; Export und Rückgängig."""
    w, t, e = _open(bench, "overview.molden")
    assert "orbpanel" not in e and not t.page_there("orbpanel")
    before = [k for k, _, _ in t.pages.figures()]
    assert not any(k.startswith("orbitals") for k in before)
    e["view"] = [float(v) for v in (np.array([[0.9, 0.1, 0.42], [-0.2, 0.96, 0.2], [-0.4, -0.26, 0.88]])).ravel()]
    t.render()
    t.show_topic("orbitals")
    pump(0.1)
    assert t.b_orp.isVisible()
    t.b_orp.click()
    pump(0.3)
    g = t.orbpanel
    assert t._page == "orbpanel" and t.page_there("orbpanel") and e["orbpanel"] == {"on": True}, (t._page, e["orbpanel"])
    F = g.F
    ids = [r["id"] for _, b in g.chosen(e)[0] for r in b]
    assert ids == [str(k) for k in range(19, 27)] and len(F.tiles) == 8, (ids, g._notes)
    boxes = [ax.get_position().bounds for ax in F.tiles]
    assert max(abs(b[2] - boxes[0][2]) + abs(b[3] - boxes[0][3]) for b in boxes) < 1e-9
    assert [x.get_text() for x in F.labels[:2]][0].startswith("HOMO\u22123") and any("LUMO+3" in x.get_text() for x in F.labels)
    r = F.fig.canvas.get_renderer()
    ext = [x.get_window_extent(r) for x in F.labels]
    assert not any(a.overlaps(b) for i, a in enumerate(ext) for b in ext[i + 1:]), "Beschriftungen überlappen"
    assert not any(a.overlaps(ax.bbox) for a in ext for ax in F.tiles), "Beschriftung im Bild"
    got = g.chosen(e)[0]
    imgs = g.tiles(e, got)
    assert len({im.shape for im in imgs.values()}) == 1
    a, b = imgs["22"], imgs["23"]
    side = a[..., 3] > 250                                                        # Atome decken: überall dieselben Stellen
    assert side.sum() > 200 and (a[..., 3] > 0).sum() > side.sum() and not np.array_equal(a, b)
    # Bild wie die Einzelansicht: dieselbe Drehung, derselbe Isowert, dieselben Farben
    one = t.build(new_fig(), e, interactive=False)
    frame = g._frame(e, [x["item"] for _, bb in got for x in bb], False, 400)
    assert np.allclose(one.R, frame["R"]) and (one.orb["plus"], one.orb["minus"]) == g.colors(e)[:2]
    g.toggle("flip", "22")
    pump(0.1)
    f = g.tiles(e, g.chosen(e)[0])["22"]
    assert np.array_equal(f[..., 3], a[..., 3]) and not np.array_equal(f, a)
    g.toggle("off", "19")
    pump(0.1)
    assert len(g.F.tiles) == 7 and np.array_equal(g.tiles(e, g.chosen(e)[0])["22"], f), "Ausschließen ändert den Maßstab"
    n = len(t.orp_rows.rows)
    t.sync_panel()
    assert n == 8 and not t.orp_rows.rows[0].on.isChecked() and t.orp_rows.rows[1].on.isChecked()
    w.undo()
    pump(0.3)
    t = w.dft_tab
    e, g = t.entry(), t.orbpanel
    assert not e["orbpanel"].get("off") and e["orbpanel"]["flip"] == ["22"], e["orbpanel"]
    # nur einmal gerechnet: Spalten und Reihenfolge ordnen fertige Kacheln neu
    keep = ORB.render
    try:
        ORB.render = None
        g.put(order="desc")
        g.put(cols=5)
    finally:
        ORB.render = keep
    pump(0.1)
    assert g.F is not None and g.F.labels[0].get_text().startswith("LUMO+3") and len(g.F.tiles) == 8, g._notes
    key = g.key_of(e)
    cap = next(c for k, _, c in t.pages.figures() if k == key)("X")
    assert "HOMO\u22123 to LUMO+3" in cap and "80% of the respective orbital density" in cap and "Elucida" not in cap, cap
    assert not bench.twice(t)
    files, bad = bench.export("view", bench.out / "exp")
    assert not bad and {f.suffix for f in files} >= {".svg", ".pdf", ".png", ".pptx"}, (bad, files)
    svg = next(f for f in files if f.suffix == ".svg").read_text(encoding="utf-8")
    assert svg.count("<image") == 8 and "orbitals" in next(f for f in files if f.suffix == ".svg").stem, svg.count("<image")
    # Stufe 2: jedes Orbital als eigene, gleich große SVG, nur mit SVG-Export und nie als eigene Folie
    g.put(single=True)
    pump(0.1)
    one, bad = bench.export("view", bench.out / "exp1")
    svgs = sorted(f for f in one if f.suffix == ".svg" and "_MO" in f.stem)
    sizes = {tuple(round(v, 3) for v in size_cm(f)) for f in svgs}
    assert not bad and len(svgs) == 8 and len(sizes) == 1 and any(f.stem.endswith("_MO21_HOMO-1") for f in svgs), (bad, one, sizes)
    assert all(f.read_text(encoding="utf-8").count("<image") == 1 for f in svgs) and len(one) == len(files) + 8
    with zipfile.ZipFile(next(f for f in one if f.suffix == ".pptx")) as z:
        assert sum(n.startswith("ppt/slides/slide") for n in z.namelist()) == 1
    g.put(single=False)
    # relativ -> Nummern beginnt mit demselben Bereich
    g.cmb_mode.setCurrentIndex(1)
    pump(0.1)
    assert (e["orbpanel"]["lo"], e["orbpanel"]["hi"]) == (19, 26) and t.orp_abs[0].isVisible() and not t.orp_rel[0].isVisible()
    g.put(lo=1, hi=0)
    pump(0.1)
    assert g.F is not None or g.fig.texts, "leere Seite"
    g.put(lo=22, hi=22, cols=4)
    pump(0.1)
    assert len(g.F.tiles) == 1 and "Molecular orbital of" in g.caption(e, "X")
    t._drop_orbpanel()
    pump(0.2)
    assert "orbpanel" not in e and t._page == "" and not t.page_there("orbpanel")
    assert [k for k, _, _ in t.pages.figures()] == before
    report.append("Orbital overview page: button, equal tiles in the current view, exclude, invert, order, undo, export: OK")


def open_shell(bench, report):
    """α und β in getrennten Blöcken; Cubes ohne Molden-Datei; gebrochene Besetzung ohne HOMO."""
    w, t, e = _open(bench, "cation.molden", spins=True)
    g = t.orbpanel
    assert g.create()
    t.show_topic("orbpanel")
    pump(0.2)
    got = g.chosen(e)[0]
    assert [(s, b[0]["no"], b[-1]["no"]) for s, b in got] == [("a", 19, 26), ("b", 18, 25)]
    heads = [x.get_text() for x in g.F.fig.texts if x not in g.F.labels]
    assert heads == ["α orbitals", "β orbitals"] and len(g.F.tiles) == 16, heads
    assert "(α)" in g.caption(e, "X") and "(β)" in g.caption(e, "X")
    # nur Cubes (Beispielprojekt): HOMO und LUMO, Energien nur, wenn die Rechnung sie nennt
    e2 = next(x for x in t.entries() if not x.get("molden") and len(x.get("orbitals") or []) == 2)
    t.st["current"] = e2.get("uid") or e2["file"]
    if t.entry() is not e2:
        t.tbl.selectRow(t.entries().index(e2))
    pump(0.2)
    assert t.entry() is e2
    rows = g.rows(e2)
    assert len(rows) == 2 and all(r["no"] is not None for r in rows), rows
    assert g.create()
    pump(0.2)
    assert len(g.chosen(e2)[0][0][1]) == 2, (g.st(e2), rows)
    report.append("Orbital overview: alpha and beta in separate blocks, cube files without a Molden file: OK")


def active(bench, report):
    """Multireferenz (erfunden, ungeprüft an echten Dateien): aktiver Raum mit einem Klick, Besetzung unter jedem Orbital."""
    w, t, e = _open(bench, "cas.molden", occ={21: 1.95, 22: 1.88, 23: 0.13, 24: 0.04})
    g = t.orbpanel
    t.show_topic("orbitals")
    pump(0.1)
    t.b_orp.click()
    pump(0.3)
    ids = [r["id"] for _, b in g.chosen(e)[0] for r in b]
    assert ids == ["21", "22", "23", "24"] and t._page == "orbpanel", ids
    text = [x.get_text() for x in g.F.labels]
    assert text == ["MO 21", "$n$ = 1.95", "MO 22", "$n$ = 1.88", "MO 23", "$n$ = 0.13", "MO 24", "$n$ = 0.04"], text
    cap = g.caption(e, "X")
    assert "Active orbitals of <b>X</b> (4 electrons in 4 orbitals): MO 21 to MO 24" in cap and "occupation numbers are given" in cap, cap
    assert "averaged" not in cap and t._active_note() == T("orp_active_occ")
    g.put(hi=22)
    assert "Active orbitals" not in g.caption(e, "X")
    t.sync_panel()
    assert t.row_orp_active.isVisible()
    assert "$" not in t.orp_rows.rows[0].val.text() and "1.95" in t.orp_rows.rows[0].val.text(), t.orp_rows.rows[0].val.text()
    t.orp_active.click()
    pump(0.1)
    assert (g.st(e)["lo"], g.st(e)["hi"]) == (21, 24)
    # mit der Ausgabe derselben Geometrie: Zustände, soweit die Datei sie nennt; Gewichte nie
    res = dict(method="CASSCF", active_electrons=4, active_orbitals=4, active_start=21, expected_roots={"1": 3, "2": 2},
               states=[dict(multiplicity=m) for m in (1, 1, 1, 3, 3)])
    keep = t.calc_of
    try:
        t.calc_of = lambda _e: dict(multireference=[res], keywords=[])
        assert "(CASSCF(4,4), 3 singlet and 2 triplet roots)" in g.caption(e, "X"), g.caption(e, "X")
        assert t._active_note() == ""
        res["states"].pop()                                    # unvollständige Zustandstabelle: nichts behaupten
        assert "(CASSCF(4,4))" in g.caption(e, "X"), g.caption(e, "X")
    finally:
        t.calc_of = keep
    report.append("Orbital overview: active space with occupations from the file (invented data), states only if printed: OK")


def si(bench, report):
    """SI, SI-Aufbau und Karte im Tab „Export“: Tafel mit Unterschrift, die Isowert und Methode nennt."""
    from elucida.si import items as ITEMS
    from elucida.tabs import export as EXPORT
    w, t, e = _open(bench, "si.molden")
    g, out = t.orbpanel, bench.out / "si"
    out.mkdir(exist_ok=True)
    refs = lambda: [i.ref for i in ITEMS.items_from_state(w.get_state())]      # noqa: E731
    assert "dft:orbitals" not in refs()
    assert g.create()
    pump(0.2)
    assert refs().count("dft:orbitals") == 1 and ITEMS.card(w.get_state(), "dft:orbitals") == ("dft", "orbpanel")
    its = [i for i in ITEMS.items(w, want=("dft_figs",)) if i.ref == "dft:orbitals"]
    assert len(its) == 1 and [b[0] for b in its[0].blocks][:2] == ["image", "figcap"], its
    w.dft_state.update(orb_iso_mode="abs", orb_abs=0.03)
    keep = t.calc_of
    try:
        t.calc_of = lambda _e: dict(program="ORCA", keywords=["! B3LYP D4 def2-TZVP"])
        cap = g.caption(e, "X")
    finally:
        t.calc_of = keep
    assert "isovalue ±0.03 a.u." in cap and "at the B3LYP-D4/def2-TZVP level of theory" in cap, cap
    got = t.pages.si_figures(out, "X")
    k = next(i for i, b in enumerate(got) if b[0] == "image" and "_dft_orbitals" in str(b[1]))
    assert got[k + 1][0] == "figcap" and "HOMO" in got[k + 1][1] and got[k][2] <= 16.01
    pid = EXPORT.si_pid(w, "dft", Path(str(got[k][1])).stem)
    assert pid == "orbpanel" and any(p[2] == pid for p in EXPORT.parts(w, "dft"))
    assert len(EXPORT.si_keep(w, "dft", got)) == len(got)
    figs = [x for x in w.si_part("dft", lambda: t.pages.si_figures(out, "X"), []) if x[0] == "figcap"]
    assert sum("isovalue ±0.03" in x[1] for x in figs) == 1
    w.dft_state.update(orb_iso_mode="frac")
    # Datei verschoben oder unlesbar: nur die Tafel fehlt, der Export nennt sie; alles andere läuft weiter
    p, bad = e["molden"], bench.out / "in" / "broken.molden"
    bad.write_text("[Molden Format]\n[Atoms] AU\nX\n", encoding="utf-8")
    n = len(t.pages.figures())
    for q in (str(bench.out / "gone.molden"), str(bad)):
        e["molden"] = q
        assert w.dft_has_data() and w.si_available()["dft"] and len(t.pages.figures()) == n - 1
        with w.collecting_skips():
            its = ITEMS.items(w, want=("dft_figs",))
            assert Path(q).name in w.skips_text(), w.skips_text()
        assert all(i.ref != "dft:orbitals" for i in its)
        t.sync_widgets()
        pump(0.1)
    e["molden"] = p
    t.sync_widgets()
    t._drop_orbpanel()
    assert all(p[2] != "orbpanel" for p in EXPORT.parts(w, "dft"))
    report.append("Orbital overview in the SI: caption with isovalue and method, own item and export card: OK")


def si_page(bench, report):
    """SI auf A4: neu angeordnet, nie breiter als der Satz oder höher als eine Seite, Schrift nie verkleinert, geteilt nur
    zwischen ganzen Zeilen; jedes Orbital genau einmal. Bildmaße aus der Word-Datei."""
    import re

    from elucida.si import lines as SI
    from elucida.si import presets as PRE
    w, t, e = _open(bench, "a4.molden", spins=True)
    g, out = t.orbpanel, bench.out / "si_a4"
    out.mkdir(exist_ok=True)
    draw, tiles, seen = g.draw, g.tiles, []

    def spy(fig, e_, got, tl, **kw):
        F = draw(fig, e_, got, tl, **kw)
        seen.append(([r["id"] for _, b in got for r in b], F, [s for s, b in got if b]))
        return F
    flat = np.full((60, 100, 4), 200, np.uint8)
    styles = [None] + [PRE.values("style", p.id) for p in PRE.STYLES] + [dict(PRE.values("style", "acs"), width=84.7)]
    assert g.create()
    try:
        g.draw = spy
        g.tiles = lambda e_, got, *a, **k: {r["id"]: flat for _, b in got for r in b}         # nur die Anordnung zählt
        rows = g.rows(e)
        one = [r["id"] for r in rows if r["spin"] == "b"]
        for n, spins, aspect in ((1, 0, 0.6), (4, 0, 0.6), (12, 0, 0.6), (38, 0, 0.6), (40, 1, 0.6), (8, 1, 0.6), (12, 0, 2.2)):
            flat = np.full((int(100 * aspect), 100, 4), 200, np.uint8)
            hi = n // 2 if spins else n
            g.put(mode="abs", lo=1, hi=hi, off=[] if spins else one, cols=2, w=18.0, pt=8.0, energy=True, occ=False)
            want = [r["id"] for _, b in g.chosen(e)[0] for r in b]
            assert len(want) == n, (n, len(want))
            for style in styles if n < 12 else (None, styles[-1]):                    # viele Bilder: nur ohne Stil und der engste
                seen.clear()
                with PRE.drawing(style, word=True):
                    got = PRE.fit_blocks(g.si_blocks(g.key_of(e), out, "X"), style or {})
                other = ("image", got[0][1], 16.0, 11.0, None)
                blocks = SI.two_per_page([other, ("figcap", "Something else.")] + got + [other, ("figcap", "The last one.")])
                doc = out / f"a4_{n}_{spins}.docx"
                SI.write_docx(doc, blocks)
                with zipfile.ZipFile(doc) as z:
                    xml = z.read("word/document.xml").decode()
                size = [(int(a) / 360000, int(b) / 360000) for a, b in re.findall(r'<wp:extent cx="(\d+)" cy="(\d+)"', xml)]
                assert len(size) == len(seen) + 2 and [i for ids, _, _ in seen for i in ids] == want, (n, size)
                assert xml.count("(continued)") == len(seen) - 1 == xml.count("SEQ Figure \\c") and xml.count("SEQ Figure") == len(size)
                w_max = min(SI.TEXT_W / 567, ((style or {}).get("width") or 1e3) / 10) + 0.01
                lo, up = (style or {}).get("font_min") or 0, (style or {}).get("font_max") or 99
                caps = [b[1] for b in got if b[0] in SI.CAPS]
                for (cw, ch), (ids, F, heads), cap in zip(size[1:-1], seen, caps):
                    kept = cw / 2.54 / F.fig.get_size_inches()[0]                 # Verkleinerung nach dem Zeichnen: keine
                    assert cw <= w_max and ch + 0.63 + SI._text_cm(cap, prefix=12) <= SI.PAGE_BODY_CM, (n, cw, ch)
                    assert kept > 0.99 and lo <= F.pt <= up and F.pt >= min(OP.MIN_PT, up) and not F.tight, (n, kept, F.pt)
                    tw, th = [v * 2.54 for v in (F.tiles[0].get_position().width * F.fig.get_size_inches()[0],
                                                 F.tiles[0].get_position().height * F.fig.get_size_inches()[1])]
                    assert max(tw, th) >= 3.4 or w_max < 9, (n, tw, th)
                    assert max(tw, th) < (5.4 if aspect < 1 else 9), (n, tw, th)
                    same = {tuple(round(v * s, 2) for v, s in zip((a.get_position().width, a.get_position().height), f.fig.get_size_inches()))
                            for _, f, _ in seen for a in f.tiles}
                    assert len(same) == 1, (n, same)
                    assert all(x.get_position()[1] > 0 for x in F.labels)
                if style is None:
                    cols = [len({round(a.get_position().x0, 3) for a in F.tiles}) for _, F, _ in seen]
                    assert aspect > 1 or cols[0] == {1: 1, 4: 4, 12: 4, 38: 4, 40: 4, 8: 4}[n], cols
                    assert (len(seen) > 1) == (n > 30), (n, len(seen))
                    assert all(len(ids) % cols[0] == 0 for ids, _, _ in seen[:-1]), "nur zwischen ganzen Zeilen geteilt"
                    if n == 1:
                        assert size[1][0] < 6
        # ganzer Weg der Einzel-SI mit geteilter Tafel (Elemente, SI-Aufbau, Seiten)
        from elucida.app import si_doc as SIDOC
        g.put(lo=1, hi=38, off=one)
        seen.clear()
        from elucida.si import flow as FLOW
        whole, _ = SIDOC.single_blocks(w, SIDOC.current(w), parts=("figs",))
        whole = FLOW.layout(FLOW.single(whole))
        k = [i for i, b in enumerate(whole) if b[0] == "image" and "_dft_orbitals" in str(b[1])]
        assert len(k) == len(seen) > 1 and [whole[i + 1][0] for i in k] == ["figcap"] + ["figcont"] * (len(k) - 1)
        for i, (_, F, _) in zip(k, seen):
            assert abs(whole[i][2] / 2.54 / F.fig.get_size_inches()[0] - 1) < 0.01 and whole[i][3] < SI.PAGE_BODY_CM
        assert whole[k[1] - 1][0] == "pagebreak"
        assert (g.st(e)["cols"], g.st(e)["w"]) == (2, 18.0)                       # die Einstellung im Tab bleibt
        # im SI-Aufbau keine Breite, die die Schrift verkleinert; Vorschau zählt den zweiten Teil nicht als neue Abbildung
        from elucida.app import si_preview as SIP
        from elucida.si import document as DOC
        from elucida.si import items as ITEMS
        it = next(i for i in ITEMS.items_from_state(w.get_state()) if i.ref == "dft:orbitals")
        assert not DOC.resizable(it) and DOC._resized(got[:1], 5.0) == got[:1]
        two = [("image", "", 10.0, 12.0, None, None, True), ("figcap", "a"), ("image", "", 10.0, 9.0, None, None, True), ("figcont", "b"),
               ("image", "", 10.0, 9.0, None), ("figcap", "c")]
        assert [b.n for pg in SIP.pages(two) for b in pg if b.kind == "cap"] == [1, 1, 2]
    finally:
        g.draw, g.tiles = draw, tiles
    t._drop_orbpanel()
    report.append("Orbital overview in the SI: arranged for A4 (1, 4, 12, 38 orbitals, alpha/beta 40), all styles, split between rows: OK")


def background(bench, report):
    """Im Hintergrund mit Anzeige; „Abbrechen“ lässt das Bild stehen, „Neu berechnen“ holt es nach."""
    from elucida.app import jobs as JOBS
    w, t, e = _open(bench, "jobs.molden")
    g, keep = t.orbpanel, JOBS.ON
    # langsam genug zum Abbrechen
    draw, calls = ORB.render, []

    def slow(*a, cancel=None, **kw):
        for _ in range(20):
            time.sleep(0.01)
            if cancel is not None:
                cancel()
        calls.append(1)
        return draw(*a, cancel=cancel, **kw)

    def wait(ok, s=60):
        t0 = time.time()
        while not ok() and time.time() - t0 < s:
            pump(0.05)
        assert ok(), (g._notes, [j.key[:2] for j in w.job_bar.jobs])
    try:
        JOBS.ON, ORB.render = True, slow
        assert g.create()
        t.show_topic("orbpanel")
        wait(lambda: any(j.key[1] == "paint" for j in w.job_bar.jobs))
        assert g.F is None and g.fig.texts[0].get_text() == T("surf_busy")
        wait(lambda: len(calls) >= 1)
        w.job_bar.cancel()
        pump(0.3)
        n = len(calls)
        assert g.F is None and T("orp_stopped") in g._notes and t.row_orp_again.isVisible(), g._notes
        pump(0.6)
        assert len(calls) <= n + 1 and not w.job_bar.jobs, "rechnet nach dem Abbrechen weiter"
        t.orp_again.click()
        wait(lambda: g.F is not None and not w.job_bar.jobs)
        assert len(g.F.tiles) == 8 and not t.row_orp_again.isVisible() and not g._notes
        first = g.F
        g.put(above=5)                                        # neuer Bereich: das bisherige Bild bleibt bis zum Ergebnis
        assert g.F is first
        wait(lambda: g.F is not first and not w.job_bar.jobs)
        assert len(g.F.tiles) == 10
        big = [k for k, v in w.extra_cache.items() if isinstance(v, ORB.Volume) and v._grad is not None and k[1] == e["molden"]]
        assert len(big) <= 1, "Gradienten der Übersicht bleiben im Speicher"
    finally:
        JOBS.ON, ORB.render = keep, draw
        w.job_bar.cancel()
        pump(0.3)
    report.append("Orbital overview in the background: progress, cancel, calculate again, previous figure stays: OK")


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "orbpanel", pub)
        return b
    try:
        with section:
            # orbpanel: Auswahl, Beschriftung, Lagen
            choice(report)
        with section:
            # orbpanel: Seite, Export, Rückgängig
            page(bench(), report)
        with section:
            # orbpanel: offenschalig, Cubes
            open_shell(bench(), report)
        with section:
            # orbpanel: aktiver Raum
            active(bench(), report)
        with section:
            # orbpanel: SI und Exportkarte
            si(bench(), report)
        with section:
            # orbpanel: SI auf A4
            si_page(bench(), report)
        with section:
            # orbpanel: Hintergrund und Abbrechen
            background(bench(), report)
    finally:
        if b is not None:
            b.close()
