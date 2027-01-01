"""elucida/selftest_v210_calc.py - Selbsttest-Gruppe „v210_calc“: Rechnungen im NMR-Tab (qNMR, Evans-Methode, DOSY samt Pseudo-2D-
Messung) und Leerwert der Raman-Spektren. Erfundene Daten, eigenes Fenster. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import csv
import math
import shutil
import time
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt

from elucida.selftest_exports import Bench, pump


def refused(f, key):
    from elucida.core.calc_common import Refused
    try:
        f()
    except Refused as ex:
        assert ex.key == "calc_" + key, ex.key
        assert str(ex) and "{" not in str(ex), str(ex)
        return
    raise AssertionError(f"nicht abgelehnt: {key}")


def until(cond, what, sec=10.0):
    """Warten, bis die verzögerte Anzeige nachgezogen ist (langsame Rechner)."""
    t0 = time.monotonic()
    while not cond():
        assert time.monotonic() - t0 < sec, what
        pump(0.05)


def band(x, at, width, height):
    return height * np.exp(-4 * math.log(2) * ((x - at) / width) ** 2)


def raman_core(report):
    from elucida.core import raman_blank as RB
    x = np.arange(200.0, 4000.0, 2.0)
    own = band(x, 1005, 12, 900) + band(x, 1600, 16, 700)
    blank = band(x, 1640, 90, 300) + band(x, 3420, 380, 2500) + 120
    b, s = {"wn": x, "y": blank}, {"wn": x, "y": own + 1.15 * blank + 40 + 0.01 * x}
    keep = s["y"].copy(), b["y"].copy()
    r = RB.subtract(s, b, {}, None)
    assert r["factor"] == 1 and not r["interp"] and np.array_equal(r["y"], s["y"] - b["y"]) and [n[0] for n in r["warnings"]] == ["calc_rb_laser_open"]
    o = dict(how="range", lo=3650, hi=3000, exc=532.0)
    r = RB.subtract(s, b, o, 532.0)
    assert abs(r["factor"] - 1.15) < 1e-6 and r["share"] > 0.999999 and not r["warnings"], r["factor"]
    t = RB.methods_text(r, o)
    from elucida.si.lines import methods_html
    assert "_" not in methods_html(t) and "<sub>sample</sub>" in methods_html(t), methods_html(t)
    assert "f = 1.150" in t.replace("`", "") and "between 3000 and 3650 cm-1" in t and "negative values were kept" in t, t
    r = RB.subtract(s, b, dict(how="hand", factor=3.0, exc=532), 532.0)
    assert r["y"].min() < -4000 and np.array_equal(r["y"], s["y"] - 3.0 * b["y"])          # nicht abgeschnitten
    assert np.array_equal(keep[0], s["y"]) and np.array_equal(keep[1], b["y"])
    refused(lambda: RB.subtract(s, b, dict(exc=785.0), 532.0), "rb_laser")
    refused(lambda: RB.subtract(s, b, dict(how="range"), None), "rb_range_open")
    refused(lambda: RB.subtract(s, b, dict(how="hand"), None), "rb_factor_open")
    refused(lambda: RB.subtract({"wn": x, "y": -blank}, b, dict(how="range", lo=3000, hi=3650), None), "rb_range_negative")
    x2 = np.arange(301.0, 3500.0, 3.0)
    b2 = {"wn": x2, "y": np.interp(x2, x, blank)}
    refused(lambda: RB.subtract(s, b2, {}, None), "rb_grid")
    r = RB.subtract(s, b2, dict(interp=True), None)
    assert r["interp"] and r["wn"][0] >= x2[0] - 0.1 and r["wn"][-1] <= x2[-1] + 0.1 and r["cut"] > 200
    t = RB.methods_text(r, {})
    assert "interpolated linearly" in t and "common range" in t, t
    refused(lambda: RB.subtract(s, {"wn": x + 9000, "y": blank}, dict(interp=True), None), "rb_apart")
    holes = blank.copy()
    holes[[0, -1]] = np.nan                                  # fehlende Randwerte: nur der gemeinsame Bereich
    r = RB.subtract(s, {"wn": x, "y": holes}, {}, None)
    assert np.isfinite(r["y"]).all() and r["cut"] == 2 and not r["interp"]
    got = RB.shared([{"wn": 1600.2}, {"wn": 1643.0}, {"wn": 3430.0}], [{"wn": 1640.0, "width": 90.0}, {"wn": 3420.0, "width": 380.0}])
    assert got == {1643, 3430}, got
    report.append("Raman blank: same grid only, interpolation on request and stated, factor from a range, nothing clipped, laser check: OK")


def pseudo_2d(report, out):
    from elucida.core import nmr_calc_eval as NCE
    from elucida.formats import bruker_dosy as BD
    d = BD.make_test(Path(out) / "v210_ser" / "D" / "12", [(7.3, 2, 1.5), (3.7, 3, 2.0)], np.linspace(2, 50, 16), [5e-10, 2e-9])
    p = BD.parameters(BD.folder(d / "ser"))
    assert p == dict(unit="Gcm", gradient="effective", shape="smooth", seq="bipolar", delta=3.0, Delta=60.0, nucleus="1H", T=298.2, d16=0.2), p
    r = BD.spectra(d)
    rs = BD.signals(r)
    part = dict(p, ser=str(d), ranges=rs, proc=r["proc"])
    assert NCE.dosy(part, BD.intensities(part))["lacking"] == ["nc_l_tau"]      # steht in keinem Parameter: nie ergänzt
    part["tau"] = 0.2
    fits = NCE.dosy(part, BD.intensities(part))["res"]["fits"]
    assert len(fits) == 2 and all(abs(f["D"] / D - 1) < 3e-3 for f, D in zip(fits, (5e-10, 2e-9))), [f["D"] for f in fits]
    t = NCE.methods("dosy", part, NCE.dosy(part, BD.intensities(part)))
    assert "LB = 0.3 Hz" in t and "areas over" in t and "0.02" in t, t
    text = (d / "acqus").read_text(encoding="latin-1")
    (d / "acqus").write_text(text.replace("SMSQ10.100", "Unbekannt"), encoding="latin-1")
    assert BD.parameters(d)["shape"] is None
    (d / "acqus").write_text(text.replace("ledbpgp2s", "fremd"), encoding="latin-1")
    refused(lambda: BD.parameters(d), "dosy_program")
    (d / "acqus").write_text(text, encoding="latin-1")
    lst = (d / "difflist").read_text()
    (d / "difflist").write_text(lst + "60.0\n")
    refused(lambda: BD.gradients(d, 16), "nc_ser_difflist")
    (d / "difflist").unlink()
    refused(lambda: BD.folder(d), "nc_ser_list")
    (d / "difflist").write_text(lst)
    refused(lambda: BD.folder(Path(out)), "nc_ser_kind")
    report.append("Pseudo-2D diffusion data: times, gradients and areas from the folder, D recovered, unknown variants refused: OK")


def from_state(report):
    from elucida.core import nmr_calc_eval as NCE
    assert NCE.present({}) == [] and NCE.present({"qnmr": {"si": False}}) == []
    e = dict(how="hz", dnu=50.0, nu0=400.0, T=298.15, c=2.0)
    assert NCE.evans(e, 500.0)["lacking"] == ["nc_l_basis", "nc_l_geometry"], NCE.evans(e, 500.0)["lacking"]
    e.update(basis="molar", geometry="parallel")
    r = NCE.evans(e, None)
    assert "calc_no_chi_dia" in [n[0] for n in r["notes"]]         # ohne Angabe nicht korrigiert, mit Hinweis
    r = r["res"]
    chi = 3 * 50.0 / (4 * math.pi * 400e6 * 2e-6)
    assert abs(r["chi_M"] / chi - 1) < 1e-12 and abs(r["mu_eff"] - 2.8279 * math.sqrt(chi * 298.15)) < 2e-3
    e.update(source="pascal", chi=300.0)
    assert abs(NCE.evans(e, None)["res"]["chi_para"] - chi - 3e-4) < 1e-12
    q = dict(sig=[dict(I=50.0, N=2)], s_I=100.0, s_N=3, s_m=10.0, s_M=150.0, s_P=100.0, m=20.0)
    assert NCE.qnmr(q, None, None)["lacking"] == ["nc_l_M"]
    from elucida.core import qnmr as QN
    std, far = dict(I=1.0, N=3, m_mg=10.0, M=150.0, P=1.0), lambda b: [n[0] for n in QN.purity([dict(I=1.0, N=3), dict(I=b, N=3)], std, 10.0, 150.0)["warnings"]]
    assert "calc_spread" in far(0.8) and "calc_spread" not in far(0.99)   # Signale widersprechen sich: sagen, das ± enthält es nicht
    r = NCE.qnmr(q, 300.0, None)["res"]
    assert abs(r["value"] - 0.5 * 3 / 2 * 2 * 0.5) < 1e-12, r["value"]
    q.update(mode="yield", n_lim=0.1)
    assert abs(NCE.qnmr(q, None, None)["res"]["value"] - 0.5 * 1.5 * (10 / 150) / 0.1) < 1e-12
    g, cols, names = NCE.parse_table("g\tA b\tB\n1,5\t10\t20\n3\t5\t8\n")
    assert list(g) == [1.5, 3.0] and [list(c) for c in cols] == [[10, 5], [20, 8]] and names == ["A b", "B"]
    refused(lambda: NCE.parse_table("1\t2\n2\tx\n"), "nc_table_row")
    report.append("NMR calculations from the saved state: nothing preset, missing entries named, values as calculated by hand: OK")


def no_new_keys(bench, report):
    """Ein vorhandenes Projekt bekommt beim Öffnen, Anschauen und Speichern keinen der neuen Einträge."""
    from elucida.app import project as PRJ
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    for tab in (w.nmr_tab, w.irms_tab):
        w.main_tabs.setCurrentWidget(tab)
        pump(0.5)
    w.nmr_tab.calc_start("dosy")
    pump(0.4)
    w.save_project()
    st = PRJ.load(bench.prj)
    assert not {"qnmr", "evans", "dosy"} & set(st["nmr"]) and "ram_bg" not in st["irms"]
    assert w.nmr_tab.calc.methods_text() == "" and w.irms_tab.methods_text() == ""
    report.append("Existing projects: looking at the new pages adds nothing to the project file: OK")


def trace(t):
    """Jede Eingabe mit Herkunft; ein geänderter Wert ist „eingetragen“, ohne Angabe im Zustand (alte Datei) ebenso."""
    from elucida.app.i18n import T_en
    rows = lambda k: {r[0]: r[1:] for r in t.calc.tables(k, T_en)[-1][3]}                                       # noqa: E731
    r = rows("evans")
    assert r["ν_0 [MHz]"][1] == "read from the data file" and "clicked" in r["Paramagnetic solution δ [ppm]"][1], r
    assert r["Diamagnetic correction"][0] == "applied" and r["Susceptibility of the solvent"][0] == "not applied", r
    assert "ν_0" in t.methods_text().replace("`", "") and "read from the acquisition parameters" in t.methods_text()
    t.calc_put("evans", nu0=500.13)
    assert rows("evans")["ν_0 [MHz]"][1] == "entered" and "read from the acquisition parameters. " not in t.calc.methods("evans")
    t.calc_put("evans", source=None)
    assert rows("evans")["Diamagnetic correction"][0] == "not applied"
    t.calc_put("evans", source="estimate")
    assert rows("evans")["χ_dia [10⁻⁶ cm³ mol⁻¹]"][0] == "−225.25" or float(rows("evans")["χ_dia [10⁻⁶ cm³ mol⁻¹]"][0].raw) == -225.25
    r = rows("qnmr")
    assert "LB [Hz]" in r and "Baseline" in r, r
    assert r["Molar mass [g mol⁻¹]"][1] == "from the compound" and r["Relaxation correction"][0] == "not applied" and "raw areas" in r["Integrals"][1], r
    # Kernzahlen aus der Auswertung, Wiederholzeit aus der Messdatei; überschrieben gelten sie als eingetragen
    was, s = dict(t.st["qnmr"]), t.calc.find(t.st["qnmr"]["uid"])
    prm = dict(s.get("params") or {})
    t.qnmr_take("2.41 ppm (3)", 2.38, 2.44, 3.0)
    t.qnmr_take("6.10 ppm (3)", 6.0, 6.2, 3.0, std=True)
    s["params"] = dict(prm, aq=3.0, d1=27.0)
    t.calc_put("qnmr", t1=4.0)
    r = rows("qnmr")
    assert r["Nuclei, 2.41 ppm"][1] == r["Nuclei, Standard"][1] == "from the evaluation", r
    assert r["Repetition time [s]"] == ["30", "from the data file: AQ + D1"] and r["Pulse angle [°]"][1] == "default", r
    t.calc_put("qnmr", s_N=3.0, repeat=40.0)
    t.qnmr_sig(len(t.st["qnmr"]["sig"]) - 1, N=3.0)
    r = rows("qnmr")
    assert r["Nuclei, 2.41 ppm"][1] == r["Nuclei, Standard"][1] == r["Repetition time [s]"][1] == "entered", r
    s["params"] = prm
    t.st["qnmr"] = was
    t.calc_put("dosy", nucleus="19F")
    assert "Ξ" in next(v for k, v in rows("dosy").items() if "¹⁹F" in k)[1]
    t.calc_put("dosy", read=("nucleus",), nucleus="1H")
    r = rows("dosy")
    assert r["Gradient calibration"][0] == "not applied" and r["Particle for r_H"][0] == "assumed" and "source not stated" in r["η [mPa s]"][1], r
    assert r["Pulse sequence"][1] == "read from the data file" and r["Gradient values are"][1].startswith("difflist"), r
    t.calc_put("dosy", eta_src="own measurement")
    assert rows("dosy")["η [mPa s]"][1] == "entered: own measurement" and "mPa s (own measurement)" in t.calc.methods("dosy")
    old = dict(t.st["dosy"])
    t.st["dosy"].pop("from")
    assert rows("dosy")["Pulse sequence"][1] == "entered" and "read from" not in t.calc.methods("dosy")
    t.st["dosy"] = old


def nmr_tab(bench, report, out):
    from elucida.formats import bruker_dosy as BD, bruker_nmr as BN
    from elucida.app import exporting as EXP
    import openpyxl
    w, out = bench.win, Path(out)
    raw = out / "v210_raw" / "D"
    shutil.rmtree(raw.parent, ignore_errors=True)
    d1 = BN.make_test_1d(raw / "10", [(7.26, 0.3, 1.2), (6.1, 3, 1.5), (3.78, 9, 1.5), (2.41, 40, 1.5), (2.09, 60, 1.2)])
    ser = BD.make_test(raw / "12", [(7.3, 2, 1.5), (3.7, 3, 2.0)], np.linspace(2, 50, 16), [5e-10, 2e-9])
    prj = out / "v210_calc_prj"
    for p in (prj, out / "v210_calc_moved"):
        shutil.rmtree(p, ignore_errors=True)
    assert w.create_project(prj)
    w.compound.update(name="D1", mw=450.5)
    w.main_tabs.setCurrentWidget(w.nmr_tab)
    pump(0.5)
    t, errs = w.nmr_tab, []
    keep, w.error = w.error, errs.append
    try:
        assert len(t.add_raw_path(str(d1))) == 1
        s = t.current()
        # Evans: zwei Klicks ins Spektrum, knapp neben die Linien
        t.pick_line("para")
        pump(0.5)
        h = t.hits(s)
        ax, ay, aw, ah = h["axes"]
        left, right = t.si_xlim(s, t.raw_ds(s), s["proc"].get("ref") or 0)
        at = lambda ppm: ax + (left - ppm) / (left - right) * aw                                                # noqa: E731
        t.figure_clicked_at(at(2.43), ay + ah / 2)
        assert t._line_pick == "ref"
        t.figure_clicked_at(at(2.07), ay + ah / 2)
        pump(0.3)
        e = t.st["evans"]
        assert t._line_pick is None and t.page_key() == "calc" and abs(e["para"] - 2.41) < 5e-4 and abs(e["ref"] - 2.09) < 5e-4, e
        assert e["nu0"] == 500.13 and "nu0" in e["from"] and "basis" not in e and "geometry" not in e and "source" not in e
        t.calc_put("evans", c=4.2, basis="molar", geometry="parallel", source="estimate", n=2)
        # qNMR aus den Flächen des Spektrums
        t.qnmr_source(s["uid"])
        t.calc_put("qnmr", sig=[dict(lo=3.7, hi=3.86, N=3)], s_lo=6.0, s_hi=6.2, s_N=1, s_m=10.0, s_M=100.0, s_P=100.0, m=60.0)
        want = 3.0 / 3 * 450.5 / 100 * 10 / 60
        got = t.calc.result("qnmr")["res"]["value"]
        assert abs(got / want - 1) < 0.01, (got, want)
        assert t.dosy_read(ser) and t.st["dosy"]["ser"] == str(prj.resolve() / "data" / "nmr" / "DOSY" / "D_12"), t.st["dosy"]["ser"]
        t.calc_put("dosy", tau=0.2, T=298.15, eta=0.5)
        trace(t)
        for k in ("qnmr", "evans", "dosy"):
            t.show_topic(k)
            n = len(t.calc.tables(k)[0][3])
            until(lambda: t.calc.trace.rowCount() == len(t.calc.tables(k)[-1][3]) and t.calc.formula.text() and t.calc.said.text(), f"inputs of {k}")
            until(lambda: t.calc.grids[k].isVisibleTo(t.page_calc) and t.calc.grids[k].rowCount() == n, f"page shows {k}")
        assert t.calc.lbl.textFormat() == Qt.RichText and "\n" not in t.calc.lbl.text()       # mehrere Hinweise: keine rohen Tags
        # Überschriften der Karten: Linie, Wort, Linie; das Wort mittig über der Karte, der Titel bleibt als Zugangsname
        from elucida.app import style as STYLE
        w.resize(1200, 800)
        pump(0.2)
        for g_ in (t.calc.g_res, t.calc.g_in):
            lb = g_._rule
            assert g_.title() and lb.text() == g_.title() and lb.isVisible() and lb.width() == g_.width() - 2 * STYLE.CARD_PAD
            assert abs(lb.word_x() + lb.word_width() / 2 - lb.width() / 2) <= 1 and lb.word_x() > 40, (lb.word_x(), lb.word_width())
        lb = STYLE.RuleTitle("Peaks")                         # mit Knopf rechts daneben mittig über der ganzen Zeile, eng: im freien Teil
        lb.resize(400, 22)
        lb.fit(extra=100)
        assert abs(lb.word_x() + lb.word_width() / 2 - 250) <= 1
        lb.resize(lb.word_width() + 30, 22)
        assert 0 <= lb.word_x() <= 15
        # Zeile direkt unter dem Titel mittig; Schalter der Titelzeile: die ganze Fläche schaltet
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtTest import QTest
        from PySide6.QtWidgets import QLabel
        lead = [x for x in t.calc.g_in.findChildren(QLabel) if x.isVisible() and not isinstance(x, STYLE.RuleTitle)][0]
        assert lead.alignment() & Qt.AlignHCenter, lead.text()
        sw = STYLE.HeadSwitch("In die SI")
        sw.resize(sw.sizeHint())
        for at in (QPoint(4, 4), QPoint(sw.width() - 20, 14)):
            was = sw.isChecked()
            QTest.mouseClick(sw, Qt.LeftButton, Qt.NoModifier, at)
            assert sw.isChecked() != was and sw.height() == STYLE.HEAD_BTN_H, at
        # SI und Methodentext, einzeln abschaltbar
        heads = [b[1] for b in t.docx_blocks(out / "v210_img") if b[0] == "heading"]
        assert [h for h in heads if "NMR" in h or "Evans" in h][-3:] == list(__import__("elucida.core.nmr_calc_eval", fromlist=["HEADS"]).HEADS.values()), heads
        inputs = lambda: [b for b in t.docx_blocks(out / "v210_img") if "Inputs, corrections and assumptions" in repr(b)]     # noqa: E731
        assert not inputs()                                            # Eingaben-Tabelle nur auf Wunsch, je Rechnung
        for k in ("qnmr", "evans", "dosy"):
            t.calc_put(k, si_in=True)
        assert len(inputs()) == 3 and "read from the data file" in repr(t.docx_blocks(out / "v210_img")), len(inputs())
        full = t.methods_text()
        assert "line broadening" in full or "processed spectrum stored" in full, full               # Verarbeitung hinter den Flächen
        for k, word in (("qnmr", "internal standard"), ("evans", "Evans method"), ("dosy", "Stokes")):
            assert word in full
            t.calc_put(k, si=False)
            assert len(inputs()) == 2
            assert word not in t.methods_text() and k not in t.calc.si_keys() and t.calc.result(k)["res"] is not None
            t.calc_put(k, si=None)
        assert t.methods_text() == full
        from elucida.si import items as ITEMS
        for its in (ITEMS.items_from_state(w.collect_state()) if hasattr(w, "collect_state") else (), ITEMS.items(w)):
            refs = [i.ref for i in its]
            assert not refs or {"nmr:qnmr", "nmr:evans", "nmr:dosy"} <= set(refs), refs
        # Dateien: CSV mit Rohwerten, Excel mit den Zahlen der Tabelle
        files = {p.name: p for p in map(Path, EXP.source(w).run(EXP.KINDS, "all"))}
        rows = list(csv.reader(files["D1_NMR_Evans.csv"].open(encoding="utf-8-sig", newline="")))
        mu = next(r for r in rows if r[0].startswith("µ_eff"))
        raw_mu = t.calc.result("evans")["res"]["mu_eff"]
        assert math.isclose(float(mu[1]), raw_mu, rel_tol=1e-9), (mu, raw_mu)
        book = openpyxl.load_workbook(files["D1_NMR_tables.xlsx"])
        for k in ("Evans", "qNMR", "DOSY"):
            inp = list(csv.reader(files[f"D1_NMR_{k}_inputs.csv"].open(encoding="utf-8-sig", newline="")))
            assert k + " inputs" in book.sheetnames and any("not applied" in r for r in inp) and any("entered" in r[2] for r in inp[1:]), inp
        cell = next(r for r in book["Evans"].iter_rows(values_only=True) if str(r[1]).startswith("µ_eff"))             # Tabelle ab Spalte B
        shown = next(r for r in t.calc.tables("evans")[0][3] if r[0].startswith("µ_eff"))
        assert cell[2] == float(str(shown[1])), (cell, shown)
        assert "D1_NMR_DOSY.svg" in files and "D1_NMR_DOSY_points.csv" in files and "D1_NMR.docx" in files, sorted(files)
        # Speichern, Ordner verschieben, öffnen: gleiche Ergebnisse
        was = [t.calc.headline(k) for k in ("qnmr", "evans", "dosy")]
        w.save_project()
        w.close_project()
        shutil.move(str(prj), str(out / "v210_calc_moved"))
        shutil.rmtree(raw.parent)
        assert w.open_project(str(out / "v210_calc_moved"), ask=False, recent=False)
        pump(0.5)
        t = w.nmr_tab
        assert [t.calc.headline(k) for k in ("qnmr", "evans", "dosy")] == was and all(was), was
        w.main_tabs.setCurrentWidget(t)
        t.calc_clear("dosy")
        pump(0.3)
        assert "dosy" not in t.st and not (out / "v210_calc_moved" / "data" / "nmr" / "DOSY" / "D_12").exists()
        w.undo()
        pump(0.8)
        assert w.nmr_tab.calc.headline("dosy") == was[2] and (out / "v210_calc_moved" / "data" / "nmr" / "DOSY" / "D_12" / "ser").exists()
        assert not errs, errs
    finally:
        w.error = keep
    report.append("NMR tab: qNMR, Evans (two clicks) and DOSY in table, SI, methods text, Excel and CSV, each can be left out of the SI, undo, moved folder: OK")


def raman_tab(bench, report, out):
    from elucida.core import raman_blank as RB
    w, out = bench.win, Path(out)
    prj = out / "v210_raman_prj"
    shutil.rmtree(prj, ignore_errors=True)
    assert w.create_project(prj)
    w.compound.update(name="D1")
    w.main_tabs.setCurrentWidget(w.irms_tab)
    pump(0.4)
    t = w.irms_tab
    x = np.arange(200.0, 4000.0, 2.0)
    blank = band(x, 1640, 90, 300) + band(x, 3420, 380, 2500) + 120
    sample = band(x, 1005, 12, 900) + band(x, 1600, 16, 700) + 1.15 * blank
    for name, y in (("sample", sample), ("blank", blank), ("other", blank[::3])):
        with (out / f"v210_{name}.txt").open("w", newline="") as f:
            f.write("\n".join(f"{a:.1f}\t{v:.6f}" for a, v in zip(x[:: 3 if name == "other" else 1], y)))
    t.set_raman(str(out / "v210_sample.txt"))
    pump(0.4)
    line, cap, csvs = t._ram_line, t.si_caption("D1"), t.blank_csv(out / "v210_x")
    assert csvs == [] and t.methods_text() == ""
    t.set_blank(str(out / "v210_blank.txt"))
    pump(0.6)
    assert {c["uid"] for c in t.F.curves} == {"raman", "blank"} and t.methods_text() == ""       # geladen heißt nicht abgezogen
    assert np.array_equal(t.raman_shown()["y"], t.raman_spectrum()["y"]) and "not subtracted" in t.si_caption("D1")
    assert "3420*, 1600, 1005 cm-1 (*also in blank)" in t._ram_line[0], t._ram_line[0]       # 1600 liegt auf der Flanke, nicht auf dem Maximum
    t.st["ram_exc"] = 532.0
    t.blank_put(sub=True, how="range", lo=3000.0, hi=3700.0, exc=532.0)
    pump(0.6)
    r = t.blank_result()
    assert abs(r["factor"] - 1.15) < 1e-4 and np.allclose(t.F.curves[0]["y"], sample - r["factor"] * blank, atol=1e-5)
    said = " ".join(t.blank_trace())
    assert "1.150" in said and "3000" in said and "3700" in said, said
    assert "factor 1.150" in t.si_caption("D1") and "f = 1.150" in t.methods_text() and "3420" not in t._ram_line[0], t.si_caption("D1")
    assert any("Raman" in title and "1.150" in txt for _k, title, txt in w.si_methods_items())
    rows = list(csv.reader(t.blank_csv(out / "v210_x")[0].open(encoding="utf-8-sig", newline="")))
    k = 800
    assert [float(v) for v in rows[k][:3]] == [x[k - 1], t.raman_spectrum()["y"][k - 1], t.blank_spectrum()["y"][k - 1]] and len(rows[0]) == 4
    t.blank_put(exc=785.0)                                       # andere Anregung: kein Abzug, sondern Rohdaten und Grund
    pump(0.5)
    assert not isinstance(t.blank_result(), dict) and t.methods_text() == "" and t.blank_notes() and np.array_equal(t.raman_shown()["y"], t.raman_spectrum()["y"])
    t.set_blank(str(out / "v210_other.txt"))
    t.blank_put(sub=True)
    assert t.blank_result().key == "calc_rb_grid" and t._blank_grid()
    t.blank_put(interp=True)
    assert "interpolated linearly" in t.methods_text() and RB.factor_text(t.blank_result()) == "1"
    w.save_project()
    from elucida.app import project as PRJ
    assert Path(PRJ.load(prj)["irms"]["ram_bg"]["file"]).resolve().parent == (prj / PRJ.data_sub("irms")).resolve()
    t.remove_data("ram_bg")
    t.st["ram_exc"] = None
    t.timer.start()
    pump(0.6)
    assert "ram_bg" not in t.st and t._ram_line == line and t.si_caption("D1") == cap and len(t.F.curves) == 1
    report.append("Raman tab: blank shown, subtracted with stated factor, marked bands, refused for another laser, removed without a trace: OK")


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        if b is None:
            b = Bench(Path(out) / "v210_calc", pub)
            from elucida.tabs import nmr_web as NW
            b.win.settings.setValue(NW.SETTING, True)         # im Selbsttest entscheidet die eigene Einstellung
            b.win.replace_tab("nmr")
        return b
    try:
        with section:
            # v210_calc: Rechnung des Raman-Leerwerts
            raman_core(report)
        with section:
            # v210_calc: Pseudo-2D-Messung lesen
            pseudo_2d(report, out)
        with section:
            # v210_calc: Rechnungen aus dem Zustand
            from_state(report)
        with section:
            # v210_calc: vorhandene Projekte bleiben gleich
            no_new_keys(bench(), report)
        with section:
            # v210_calc: Seite Rechnungen im NMR-Tab
            nmr_tab(bench(), report, out)
        with section:
            # v210_calc: Leerwert im Tab IR + EA
            raman_tab(bench(), report, out)
    finally:
        if b is not None:
            b.close()
