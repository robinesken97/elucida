"""Selbsttest zu 2.1 (Teile, die zu keinem eigenen Modul gehören)."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

from elucida.app.i18n import T
from elucida.selftest_exports import Bench, pump


def _items(t):
    return [d.get("plain", "") for d in t.item_rows()[0]]


def name_on_switch(bench, report):
    """Name getippt, Feld nicht verlassen, anderer Eintrag angeklickt: der Name gehört zum alten Eintrag, der neue behält
    seinen; jeder Tab mit Chips und Namensfeld."""
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.activateWindow()
    seen = []
    for key in list(w._tab_keys):
        w.show_tab(key)
        pump(0.4)
        t = getattr(w, w._tab_spec(key)[0], None) if key != "eps" else None
        if not hasattr(t, "chips") or not hasattr(t, "item_rows") or len(t.chips.chips) < 2 or getattr(t, "ed_name", None) is None:
            continue
        QTest.mouseClick(t.chips.chips[0], Qt.LeftButton)
        pump(0.3)
        if t.items_current != 0 or not t.ed_name.isVisible():
            continue
        before = _items(t)
        ed = t.ed_name
        ed.setFocus()
        ed.selectAll()
        QTest.keyClicks(ed, "Made up name")
        assert ed.hasFocus(), key
        QTest.mouseClick(t.chips.chips[1], Qt.LeftButton)
        pump(0.5)
        after = _items(t)
        assert t.items_current == 1, (key, t.items_current)
        assert "Made up name" in after[0], (key, before, after)
        assert after[1:] == before[1:] and "Made up name" not in t.ed_name.text(), (key, before, after, t.ed_name.text())
        QTest.mouseClick(t.chips.chips[0], Qt.LeftButton)    # Fokus weg, zurück, wieder hin: nichts wandert nach
        pump(0.2)
        assert _items(t) == after, (key, after, _items(t))
        seen.append(key)
    assert "overlay" in seen, seen
    report.append(f"Name typed, then another entry clicked: the name stays with its entry ({', '.join(seen)}): OK")


def ways_to_files(bench, report):
    """Jeder Chip mit Datei zeigt sie im Ordner; der Ordner-Knopf nennt nur Ordner, die es gibt."""
    from elucida.app import places as PL
    w, hits, opened = bench.win, [], []
    assert w.open_project(bench.prj, ask=False, recent=False)
    show, PL.show_file = PL.show_file, opened.append
    try:
        for key in list(w._tab_keys):
            w.show_tab(key)
            pump(0.3)
            t = getattr(w, w._tab_spec(key)[0], None) if key != "eps" else None
            chips = t.spectra() if key == "nmr" else getattr(getattr(t, "chips", None), "chips", [])   # NMR: Zeilen statt Chips
            for i in range(len(chips)):
                fs = t.item_files(i)
                assert all(Path(f).exists() for f in fs), (key, fs)
                if not fs:
                    continue
                assert Path(bench.prj) in Path(fs[0]).parents, (key, fs[0])
                opened.clear()
                t._chip_menu(i, t.mapToGlobal(t.rect().center()))
                m = next(x for x in t.findChildren(QMenu) if x.isVisible())
                next(a for a in m.actions() if a.text() == T("recent_reveal")).trigger()
                m.close()
                assert opened == [fs[0]], (key, opened, fs[0])
                hits.append(key)
            m = w.btn_folder.menu()
            PL.fill_menu(m, w)
            dirs = [Path(a.toolTip()) for a in m.actions() if not a.isSeparator()]
            assert dirs[0] == Path(w.project_dir) and all(d.is_dir() for d in dirs), (key, dirs)
    finally:
        PL.show_file = show
    for key in ("cv", "overlay", "sec", "nmr", "epr", "hcell", "uvkin", "hrms", "irms", "xray", "dft", "other", "hplc", "fluo"):
        assert key in hits, (key, sorted(set(hits)))
    PL.fill_menu(w.btn_folder.menu(), w)
    report.append("Chips show their file in its folder, folder menu lists existing folders: OK")


def folder_readme(bench, report):
    """Export legt README.txt im Projekt an, frischt die eigene auf und lässt fremde, geänderte und gelöschte in Ruhe."""
    from elucida.app import folder_readme as FR
    from elucida.app import publication as PUB
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("cv")
    pump(0.3)
    f = bench.pub / FR.NAME
    f.unlink(missing_ok=True)
    (bench.pub / ".elucida" / FR.MARK).unlink(missing_ok=True)
    made = w.place_exports([_made(w.project_dir)])
    assert made and f.is_file(), made
    text = f.read_text(encoding="utf-8")
    meta = PUB.load(bench.pub)
    for x in meta.get("reaction_paths") or []:
        assert x["uid"] in text and x["name"] in text, text
    assert "data/" in text and "EACH COMPOUND" in text and text.isascii(), text
    assert ("datapack/" in text) == (bench.pub / "datapack").is_dir()
    new = bench.pub / "comparisons"
    assert not new.exists() and "comparisons/" not in text
    new.mkdir()                                                  # neuer Ordner: die eigene Fassung wächst mit
    assert FR.update(made[0]) == f and "comparisons/" in f.read_text(encoding="utf-8")
    assert FR.update(made[0]) is None                            # nichts Neues, nichts geschrieben
    f.write_text("my notes", encoding="utf-8")
    assert FR.update(made[0]) is None and f.read_text(encoding="utf-8") == "my notes"
    f.unlink()
    assert FR.update(made[0]) is None and not f.exists()         # gelöscht bleibt gelöscht
    (bench.pub / ".elucida" / FR.MARK).unlink()
    f.write_text("somebody else", encoding="utf-8")
    assert FR.update(made[0]) is None and f.read_text(encoding="utf-8") == "somebody else"
    alone = bench.out / "alone"                                  # Verbindung ohne Projekt: nichts
    alone.mkdir()
    assert FR.update(alone) is None and not (alone / FR.NAME).exists()
    f.unlink()
    new.rmdir()
    report.append("README.txt in the project folder: created, refreshed, never over a foreign, edited or deleted one: OK")


def path_card(bench, report):
    """Karte eines Reaktionspfads: „Im Ordner zeigen“ öffnet den Ordner genau dieses Pfads."""
    from elucida.app import publication as PUB
    from elucida.app import publication_view as PV
    from elucida.app import reaction_paths as RP
    w, opened = bench.win, []

    class Desk:
        openUrl = staticmethod(lambda u: opened.append(Path(u.toLocalFile())) or True)
    w.open_publication(bench.pub)
    pump(0.5)
    items = PUB.load(bench.pub)["reaction_paths"]
    cards = w.pub_page.path_cards
    assert items and [c.item["uid"] for c in cards] == [x["uid"] for x in items]
    desk, PV.QDesktopServices = PV.QDesktopServices, Desk
    run_menu, PV.QMenu = PV.QMenu, type("Menu", (QMenu,), {"exec": lambda m, *a: next(
        x for x in m.actions() if x.text() == T("recent_reveal")).trigger()})
    try:
        for c in cards:
            w.pub_page._path_menu(c, c.rect().center())
    finally:
        PV.QDesktopServices, PV.QMenu = desk, run_menu
    assert opened == [RP.directory(bench.pub, x["uid"]) for x in items] and all(d.is_dir() for d in opened), opened
    report.append("Reaction path card shows the folder of its path: OK")


def _made(pdir):
    from elucida.app import project as PRJ
    p = PRJ.staging(pdir, "v210") / "made_up_values.csv"
    p.write_text("a,b\n1,2\n", encoding="utf-8")
    return p


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        if b is None:
            b = Bench(Path(out) / "v210", pub)
            b.win.settings.setValue("ui/nmr_web", True)        # Vorgabe der App; im Selbsttest entscheidet die Einstellung
        return b
    try:
        with section:
            # v210: Name bleibt beim Eintrag
            name_on_switch(bench(), report)
        with section:
            # v210: Wege zu den Dateien
            ways_to_files(bench(), report)
        with section:
            # v210: README.txt im Projektordner
            folder_readme(bench(), report)
        with section:
            # v210: Pfadkarte zeigt ihren Ordner
            path_card(bench(), report)
    finally:
        if b is not None:
            b.close()
