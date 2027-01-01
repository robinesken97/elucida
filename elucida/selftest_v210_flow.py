"""elucida/selftest_v210_flow.py - Selbsttest-Gruppe „v210_flow“: die ersten Schritte wie ein neuer Nutzer. Erstes Projekt, leere Übersicht,
Dateien ablegen (Struktur, Schema, Potential, TD-DFT, Absorption), Zeilen für die SI und das zuerst offene Thema. Meldungen nur
mit cp1252-Zeichen."""
from __future__ import annotations

import shutil
from pathlib import Path

from elucida.selftest_exports import Bench, pump


def raw(b, pub):
    """Messdateien des Beispielprojekts ohne Projektdatei."""
    d = b.out / "roh"
    if d.exists():
        return d
    pub = pub(b.win, b.out / "Vorlage")
    b.win.close_project()
    shutil.copytree(Path(pub) / "S3" / "data", d)
    for p in (Path(pub) / "S3" / "structures").iterdir():
        if p.is_file():
            shutil.copy(p, d)
    return d


def first_steps(b, report):
    """Leere Übersicht mit drei Karten; Projekt und Verbindung entstehen in einem Fenster."""
    from elucida.app import publication as PUB
    from elucida.app.first_project import FirstProject
    from elucida.app.i18n import T
    w, home = b.win, b.out / "Ablage"
    home.mkdir(exist_ok=True)
    w.fill_recent_list()
    assert w._nothing_yet and all(c.isVisibleTo(c.parentWidget()) for c in w.start_cards) and len(w.start_cards) == 3
    assert not w.lbl_recent_empty.isVisibleTo(w) and w.lbl_recent_sub.text() == T("start_sub")
    dlg = FirstProject(w)
    dlg.where = home
    dlg.sync()
    assert not dlg.btn_ok.isEnabled() and not dlg.lbl_state.text()              # ohne Namen geht nichts
    dlg.ed_project.setText("Farbstoffe: 1")
    assert not dlg.btn_ok.isEnabled()                                           # Verbindung fehlt noch
    dlg.ed_compound.setText("AB-101")
    assert dlg.btn_ok.isEnabled() and dlg.folder == home / "Farbstoffe_ 1" and "AB-101" in dlg.lbl_state.text().replace("\u200b", "")
    assert not any(home.iterdir())                                              # bis „Anlegen“ entsteht nichts
    assert w.first_project(dlg=dlg) is True and Path(w.project_dir) == home / "Farbstoffe_ 1" / "AB-101"
    assert w.compound["name"] == "AB-101" and PUB.is_publication(home / "Farbstoffe_ 1") and PUB.load(home / "Farbstoffe_ 1")["title"] == "Farbstoffe: 1"
    w.close_project()
    assert len(w.pub_page.rows) == 1, len(w.pub_page.rows)                      # die neue Verbindung steht gleich auf der Projektseite
    w.close_publication()
    assert not w._nothing_yet and not any(c.isVisibleTo(w) for c in w.start_cards) and w.lbl_recent_sub.text() == T("welcome_count_1")
    dlg = FirstProject(w)
    dlg.where = home / "Farbstoffe_ 1"
    dlg.ed_project.setText("AB-101")                                            # Ordner ist schon eine Verbindung
    dlg.ed_compound.setText("x")
    assert not dlg.btn_ok.isEnabled() and dlg.lbl_state.text() == T("fp_is_compound")
    (home / "alt").mkdir()
    (home / "alt" / "messung.txt").write_text("1", encoding="utf-8")
    dlg.where = home
    dlg.ed_project.setText("alt")
    assert dlg.btn_ok.isEnabled() and dlg.lbl_state.text() == T("fp_exists")
    assert Path(dlg.create()) == home / "alt" and (home / "alt" / "messung.txt").read_text(encoding="utf-8") == "1"
    report.append("First steps: start page with three ways in, project and compound in one window, existing folders kept: OK")


def drops(b, d, report):
    """Was auf einem Tab abgelegt wird, landet dort, wo es hingehört; die erste Struktur gilt für die Verbindung."""
    from elucida.app.i18n import T
    w = b.win
    w.create_project(b.out / "Ablage" / "AB-102")
    w.set_compound({**w.compound, "name": "AB-102"})
    errors, keep = [], w.error
    w.error = errors.append
    try:
        struct = next(p for p in d.glob("*_structure.cdxml"))
        w.load_dropped([str(struct)])
        pump(0.5)
        assert not errors and w.compound.get("structure") and w.compound["name"] == "AB-102" and w.compound.get("formula"), (errors, w.compound)
        photo = next(d.glob("*cuvette*.png"))
        w.load_dropped([str(photo)])
        assert errors == [T("drop_photo_first", name=photo.name)], errors
        errors.clear()
        w.show_tab("syn")
        w.load_dropped([str(next(d.glob("*_reaction.cdxml")))])
        pump(0.5)
        assert w.syn_tab.has_content() and w.compound["structure"].endswith(struct.name), w.compound["structure"]
        # SEC: eine Gamry-Datei auf dem Tab ist das Potential, sonst eine CV
        dta = next((d / "sec").glob("*.DTA"))
        w.show_tab("sec")
        w.load_dropped([str(dta)])
        assert w.sec_tab.st["dta"] and not w.cv_state.get("files"), (w.sec_tab.st["dta"], w.cv_state.get("files"))
        w.show_tab("cv")
        w.load_dropped([str(dta)])
        assert len(w.cv_tab.st["files"]) == 1
        # TD-DFT: Messung und Rechnung bleiben auf dem Tab
        w.show_tab("overlay")
        pump(0.2)
        out, csv = next((d / "overlay").glob("*TD-DFT*.out")), next((d / "uvvis").glob("*.csv"))
        w.load_dropped([str(out), str(csv)])
        pump(0.5)
        kinds = [e["kind"] for e in w.ov_tab.st["entries"]]
        assert kinds.count("calc") == 1 and "exp" in kinds and not w.groups and not errors, (kinds, errors)
        # Fluoreszenz: nennt die Datei ihre Messart nicht, wird gefragt (ohne Fenster: nichts geladen), nie eine Fehlermeldung
        w.show_tab("fluo")
        asked, was = [], w._ask_kind
        w._ask_kind = lambda name, kinds: asked.append(kinds) or kinds[0]
        try:
            w.load_dropped([str(csv)])
        finally:
            w._ask_kind = was
        pump(0.5)
        assert w.fl_tab.st["abs_file"] and not errors and (not asked or asked == [("fluo_abs", "fluo_em")]), (asked, errors)
        # Kristallstruktur: heißt wie die Verbindung, die zweite wie ihre Datei
        cif = next((d / "xray").glob("*.cif"))
        w.show_tab("xray")
        w.load_dropped([str(cif)])
        w.load_dropped([str(cif)])
        assert [e["name"] for e in w.xray_tab.entries()][0] == "AB-102" and w.xray_tab.entries()[1]["name"] == cif.stem, w.xray_tab.entries()
    finally:
        w.error = keep
    report.append("Dropped files: structure for the compound, scheme, SEC potential, TD-DFT, absorption, crystal name: OK")


def si_lines(b, d, report):
    """Seite „SI-Text“ von IR + EA und HRMS zeigt die fertige Zeile; ohne Abbildung keine Unterschrift; erstes Thema passt."""
    from elucida.app.i18n import T
    w = b.win
    w.show_tab("irms")
    t = w.irms_tab
    pump(0.3)
    assert t.pview["open"] == "ea" and t.lbl_cap.text() == "" or t.F is None, t.pview["open"]
    w.load_dropped([str(next(p for p in (d / "ir").iterdir() if p.suffix == ".0"))])
    pump(1.0)
    assert t.pview["open"] == "bands", t.pview["open"]
    t.ensure_rendered()
    t.right_tabs.setCurrentWidget(t.si_page)
    pump(0.3)
    cards = {a: (g, lb) for g, lb, a in t.si_line_cards}
    assert cards["_ir_line"][0].isVisibleTo(t.si_page) and "IR" in cards["_ir_line"][1].text() and not cards["_ea_line"][0].isVisibleTo(t.si_page)
    w.show_tab("hrms")
    t = w.hrms_tab
    w.load_dropped([str(next((d / "hrms").glob("*.docx")))])
    pump(0.8)
    t.right_tabs.setCurrentWidget(t.si_page)
    pump(0.3)
    assert "found" in t.si_line_cards[0][1].text() and t.si_line_cards[0][0].isVisibleTo(t.si_page), t.si_line_cards[0][1].text()
    assert t.F is not None or t.lbl_cap.text() == "", t.lbl_cap.text()
    w.show_tab("cv")
    t = w.cv_tab
    t.ensure_rendered()
    pump(0.5)
    assert t.OPEN == "couples" and T("ec_ref_empty") in "\n".join(t._notes) and T("ec_ref_empty") not in t.lbl_res.text()       # einmal genügt
    # NMR geladen, aber nicht bestätigt: die Meldung nach dem SI-Export sagt genau das
    assert "NMR" in w.si_char_parts(w.compound)[1]
    w.show_tab("nmr")
    w.nmr_tab.import_topspin(str(next(p for p in (d / "nmr").rglob("acqus")).parent))
    pump(0.5)
    miss = w.si_char_parts(w.compound)[1]
    assert T("si_nmr_open") in miss and "NMR" not in miss, miss
    report.append("SI text pages show the finished line, no caption without a figure, useful first topic, open NMR named as such: OK")


def formulas(report):
    """Summenformeln im Methodentext stehen tief, Methodennamen, Atomnamen und Formelzeichen bleiben."""
    from elucida.si import lines as SI
    h = SI.methods_html("C6F5I in CH2Cl2 under N2, n-Bu4NPF6, Al2O3, S3+ and n")
    for x in ("C<sub>6</sub>F<sub>5</sub>I", "CH<sub>2</sub>Cl<sub>2</sub>", "under N<sub>2</sub>", "n-Bu<sub>4</sub>NPF<sub>6</sub>", "S3<sup>+</sup> and"):
        assert x in h, (x, h)
    keep = "B3LYP-D4/def2-TZVP, B3PW91, BP86, CC2, NBO7, ring C2, N2, C16, S1, NICS(1)zz, 6-311+G(d), HR-MS-ESI(+), [M+H]+"
    assert SI.methods_html(keep) == keep, SI.methods_html(keep)
    assert SI.chem_html("BP86 and B3PW91") == "BP86 and B3PW91"
    report.append("Formulas in methods texts as in the captions, names of methods and atoms unchanged: OK")


def run(section, report, out, pub):
    out = Path(out) / "v210_flow"
    b = Bench(out, pub=lambda w, d: d)
    try:
        with section:
            # v210_flow: erste Schritte
            first_steps(b, report)
        with section:
            # v210_flow: Formeln im Methodentext
            formulas(report)
        with section:
            # v210_flow: Dateien ablegen
            drops(b, raw(b, pub), report)
        with section:
            # v210_flow: Zeilen für die SI
            si_lines(b, raw(b, pub), report)
    finally:
        b.close()
