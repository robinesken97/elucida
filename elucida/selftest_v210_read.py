"""elucida/selftest_v210_read.py - Selbsttest-Gruppe „v210_read“: CASSCF aus ORCA 5.0 und 7.0, NBO aus ORCA 7.0, Ausgaben ohne
Kopfzeile, Textberichte von ChemStation und Elementaranalysator, Hyperfeinkopplungen ohne Spinpopulationen, STARe auf Deutsch, XRDML,
WinEPR.
Alle Dateien und Zahlen erfunden, eigenes Fenster. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from elucida.selftest_exports import Bench, pump

HEAD = {"5.0": "5.0.4", "7.0": "7.0.0"}


def refused(f, *a, word=""):
    """ValueError mit einer Meldung, die `word` nennt."""
    try:
        f(*a)
    except ValueError as ex:
        assert word in str(ex), str(ex)
        return str(ex)
    raise AssertionError(f"{f.__name__}: nicht abgelehnt")


# ---------------------------------------------------------------------------- ORCA
def casscf(version, more="", mult7=None, end=True):
    """Gemitteltes CASSCF (ein Triplett, zwei Singuletts) im Layout von 5.0 bzw. 7.0; Mittel der Energien -10.2."""
    new = version == "7.0"
    L = [f"                         Program Version {HEAD[version]} -  RELEASE  -", "| 12> %casscf nel 2", "ORCA-CASSCF",
         "Number of active electrons          ...    2", "Number of active orbitals           ...    2", "Max. number of iterations           ...   75",
         "  Active       3 -    4 (   2 orbitals)", "Active Orbitals                     ... canonical",
         "BLOCK  1 WEIGHT=   0.5000", "  ROOT=  0 WEIGHT=    0.500000", "BLOCK  2 WEIGHT=   0.5000", "  ROOT=  0 WEIGHT=    0.250000",
         "  ROOT=  1 WEIGHT=    0.250000", "  ROOT   0:  E=     -99.0000000000 Eh",
         "                 ---- THE CAS-SCF GRADIENT HAS CONVERGED ----", "CASSCF RESULTS", "Final CASSCF energy       : -10.200000000 Eh",
         "ORBITAL ENERGIES", "  NO   OCC          E(Eh)            E(eV)", "   2   2.0000      -1.000000       -27.2114", "   3   1.2500      -0.300000        -8.1634",
         "   4   0.7500       0.100000         2.7211", ""]
    for block, mult, states in ((1, 3, [("-10.4000000001", "11")]), (2, 1, [("-10.1000000002", "20"), ("-9.9000000003", "02")])):
        L += ["---------------------------------------------", f"CAS-SCF STATES FOR BLOCK  {block} MULT= {mult} NROOTS= {len(states)}",
              "---------------------------------------------", ""]
        for k, (e, occ) in enumerate(states):
            m = mult7 if mult7 and block == 2 else mult
            L += [f"STATE   {k} MULT {m}: E= {e}0 [Eh]    0.0000 [eV]      0.0 [cm**-1]", f"      0.9500 : {occ}", "      0.0400 : 11"] if new else \
                 [f"ROOT   {k}:  E= {e} Eh", f"      0.9500 [     {k}]: {occ}", "      0.0400 [     2]: 11"]
            L.append("")
    return "\n".join(L + more.splitlines() + (["                             ****ORCA TERMINATED NORMALLY****"] if end else [])) + "\n"


def orca_casscf(report):
    from elucida.app.i18n import T
    from elucida.formats import calc, multireference as MR
    from elucida.tabs import dft as DFT
    for v in ("5.0", "7.0"):
        r, = MR.parse_orca_mr(casscf(v))
        z = "0" if v == "7.0" else ""
        assert [(s["multiplicity"], s["root"], s["energy"]) for s in r["states"]] == [
            (3, 0, "-10.4000000001" + z), (1, 0, "-10.1000000002" + z), (1, 1, "-9.9000000003" + z)], r["states"]
        assert [s["configurations"][0]["occupation"] for s in r["states"]] == ["11", "20", "02"]
        assert not r["warnings"] and r["convergence"] == "converged" and (r["active_electrons"], r["active_orbitals"]) == (2, 2)
        text = "\n".join(MR.report_lines(r))
        assert "-10.200000000" not in text and "-99.0" not in text and "-10.2000" not in text        # Mittelwert und Startwert sind keine Zustände
        assert r["occupations"][0]["scope"] == "state-averaged over 3 roots" and "state-averaged over 3 roots" in text
        assert MR.luno_indicator(r) is None                  # Besetzung des Mittels: kein Diradikalindex
        cut = casscf(v, end=False).partition("-9.9000000003")[0]
        r, = MR.parse_orca_mr(cut)                           # abgeschnitten: gemeldet, nie vollständig
        assert any("Incomplete" in w for w in r["warnings"]) and len(r["states"]) == 2
        c = calc.parse_orca(casscf(v))
        assert c["multireference"] and not c["mr_unread"]
        # NEVPT2 dieser Version ist an keiner Datei belegt: Kopf nennt es, Werte kommen nicht an das CASSCF-Ergebnis
        pt2 = "NEVPT2 Results\nMULT 3, ROOT 0\nTotal Energy (E0+dE) : E = -11.500000000000\n"
        r = MR.parse_orca_mr(casscf(v, pt2))
        assert [x["method"] for x in r] == ["CASSCF"] and "-11.5" not in repr(r) and MR.unread(casscf(v, pt2)) == ["NEVPT2"]
        c = calc.parse_orca(casscf(v, pt2))
        assert c["mr_unread"] and T("o7_w_mr_part", v=HEAD[v]) in "\n".join(str(x) for x in DFT.calc_warnings(c)), DFT.calc_warnings(c)
    r, = MR.parse_orca_mr(casscf("7.0", mult7=5))            # Zeile widerspricht ihrem Block
    assert [s["multiplicity"] for s in r["states"]] == [3] and any("Incomplete" in w for w in r["warnings"])
    for v in ("5.1", "7.1", "4.2"):
        assert MR.parse_orca_mr(casscf("7.0").replace("7.0.0", v + ".0")) == [], v
    report.append("CASSCF of ORCA 5.0 and 7.0: states, averaged occupations marked, truncated and unproven parts reported: OK")


def orca_release(report, d):
    from elucida.app import demo as DEMO
    from elucida.formats import calc, nbo
    for v in ("5.0.3", "6.0.1", "7.0.0", "12.10.3"):
        for line in (f"                         Program Version {v}  -   RELEASE  -", f"Program Version {v} -  RELEASE  -"):
            assert calc.is_orca("leer\n" + line + "\n"), line
    for bad in ("Program Version 7.0.0", "We used Program Version 7.0.0 - RELEASE - of it", "Program Version 7 - RELEASE -", "Entering Gaussian System"):
        assert not calc.is_orca(bad), bad
    m, P = DEMO.mol_3d(DEMO.COMPOUNDS["S3"]["smiles"], DEMO.COMPOUNDS["S3"].get("twist"))
    s = calc.read_text(DEMO.make_nbo(d / "nbo.out", "nbo", m, P))
    a = nbo.parse_nbo(s)
    b = nbo.parse_nbo(s.replace("Program Version 6.0.0", "Program Version 7.0.0"))       # gleicher NBO-Teil, belegt für 7.0
    assert (a["version"], b["version"]) == ("6.0.0", "7.0.0") and a["npa"] == b["npa"] and a["nbos"] == b["nbos"] and a["e2"] == b["e2"]
    for v in ("7.1.0", "5.0.4", "70.0.0"):
        refused(nbo.parse_nbo, s.replace("Program Version 6.0.0", "Program Version " + v), word=v)
    report.append("ORCA outputs are recognised by the release line, NBO of ORCA 7.0 is read, other versions refused: OK")


# ---------------------------------------------------------------------------- Textberichte
SIGNALS = (("DAD1 A, Sig=254,4 Ref=off", [(2.005, "BV", 0.1, "150.00000", "12.50000", "1.4778"), (7.501, "VB", 0.2, "1.00000e4", "800.00000", "98.5222")],
            "1.01500e4", "812.50000"),
           ("DAD1 B, Sig=280,4 Ref=off", [(7.502, "BBA", 0.2, "25.50000", "5.12500e-1", "100.0000")], "25.50000", "5.12500e-1"))


def area_report(path, signals=SIGNALS, enc="utf-16", change=lambda s: s):
    """Erfundener „Area Percent Report“ der ChemStation."""
    bar = "=" * 69
    L = ["Data File C:\\CHEM32\\1\\DATA\\TEST.D", "Sample Name: probe", "", bar, "Acq. Operator   : operator7                      Seq. Line :   1", bar, "                         Area Percent Report                         ", bar,
         "", "Sorted By             :      Signal", "Multiplier:                   :      1.0000", "", ""]
    for i, (name, rows, area, height) in enumerate(signals, 1):
        L += [f"Signal {i}: {name}", "", "Peak RetTime Type  Width     Area      Height     Area  ", "  #   [min]        [min]   [mAU*s]     [mAU]        %",
              "----|-------|----|-------|----------|----------|--------|"]
        L += [f"{k:4d} {t:7.3f} {q:<4s} {w:7.4f} {a:>10s} {h:>10s} {p:>8s}" for k, (t, q, w, a, h, p) in enumerate(rows, 1)]
        L += [f"Totals :                 {area:>10s} {height:>10s}", "", ""]
    L += [bar, "                          *** End of Report ***", ""]
    with open(path, "w", encoding=enc, newline="") as fh:
        fh.write(change("\r\n".join(L)))
    return Path(path)


def ea_text(path, change=lambda s: s):
    """Erfundener Textexport eines Elementaranalysators."""
    L = ["Weight  [mg]: 2.000", "Name: probe-1", "Method: Standard", "C  [%]: 60.12", "H  [%]: 5.125", "N  [%]: 7.5", "S/IR  [%]: 0", "S/TCD  [%]: 0.25",
         "Info: ok", "C  Factor: 1.0100", "H  Factor: 0.9900", "C  Blank: 31", "H  Blank: 17", "C  Area: 20110", "H  Area: 15000", "Date: 2030-01-02", "Time: 10:00:00"]
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(change("\n".join(L)))
    return Path(path)


def text_reports(report, d):
    from elucida.formats import report_tables as RT, report_text as TXT, spectra_kind as SK
    for enc in ("utf-16", "utf-8"):
        f = area_report(d / f"flaeche_{enc}.txt", enc=enc)
        assert TXT.kind(f) == "peaks" == SK.device_kind(f) and not RT.needs_ocr(f)
        a, b = RT.read_peaks(f)["tables"]
        assert (a["detector"], a["wavelength"], a["signal"], b["detector"], b["wavelength"]) == ("DAD1 A", 254.0, SIGNALS[0][0], "DAD1 B", 280.0)
        got = {k: (c["text"], c["value"], c["unit"]) for k, c in a["rows"][1]["cells"].items()}
        assert got == {"number": ("2", 2.0, ""), "rt": ("7.501", 7.501, "min"), "type": ("VB", None, ""), "area": ("1.00000e4", 10000.0, "mAU*s"),
                       "height": ("800.00000", 800.0, "mAU"), "area_pct": ("98.5222", 98.5222, "%")}, got
        assert abs(a["area_pct_sum"] - 100) < 1e-9 and b["rows"][0]["cells"]["height"]["value"] == 0.5125
        assert [c["why"] for c in a["rows"][0]["unassigned"]] == ["Width"] and a["rows"][0]["crop"] is None
    f = d / "flaeche_x.txt"
    for change in (lambda s: s[:s.index("Totals")],                                      # abgeschnitten
                   lambda s: s.replace("150.00000", "151.00000", 1),                     # Summe passt nicht
                   lambda s: s.replace("   1   2.005", "   1  12.005x"),                 # Zeichen auf der Trennstelle
                   lambda s: s.replace("   2   7.501", "   3   7.501"),                  # Zeile fehlt
                   lambda s: s.replace("150.00000", "   n.a.   "[:9])):
        refused(RT.read_peaks, area_report(f, change=change), word=f.name)
    assert RT.read_peaks(area_report(f, signals=()))["tables"] == []
    refused(RT.read_peaks, ea_text(f))                                                   # anderer Bericht
    f = ea_text(d / "ea.txt")
    assert TXT.kind(f) == "ea" == SK.device_kind(f)
    r = RT.read_ea(f)
    assert [(c["element"], c["text"], c["value"], c["role"], c["crop"]) for c in r["values"]] == [
        ("C", "60.12", 60.12, None, None), ("H", "5.125", 5.125, None, None), ("N", "7.5", 7.5, None, None)]
    assert [(c["element"], c["why"], c["text"]) for c in r["unlabelled"]] == [(None, "S/IR", "0"), (None, "S/TCD", "0.25")] and r["sample"] == "probe-1"
    r = RT.read_ea(ea_text(d / "ea_de.txt", lambda s: s.replace(".", ",")))
    assert [(c["value"], c["ambiguous"]) for c in r["values"]] == [(60.12, False), (5.125, True), (7.5, False)], r["values"]
    with open(d / "ea_zeile.txt", "w", encoding="utf-8", newline="") as fh:
        fh.write("1\tprobe-1\tx1\t02.01.2030\t10:00\tUNK\t2.000\t7.51\t5.12\t60.11\t5.13")
    assert TXT.kind(d / "ea_zeile.txt") is None
    refused(RT.read_ea, d / "ea_zeile.txt", word="ea_zeile.txt")
    refused(RT.read_ea, ea_text(d / "ea_zwei.txt", lambda s: s + "\n" + s), word="ea_zwei.txt")
    refused(RT.read_ea, ea_text(d / "ea_ohne.txt", lambda s: s.replace("[%]", "Gehalt")))
    (d / "bin.txt").write_bytes(b"\0\1\2" * 50)
    assert TXT.kind(d / "bin.txt") is None
    refused(RT.read_ea, d / "bin.txt")
    report.append("Text reports of ChemStation and elemental analysers: columns by the ruler, totals checked, factors, blanks and areas never offered: OK")


def report_cards(bench, report, d):
    """Bestätigen in den Karten, Ablegen im Fenster, Signalwechsel."""
    from elucida.app.i18n import T
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    errors = []
    w.error = lambda m: errors.append(str(m))
    try:
        w.show_tab("hplc")
        t = w.hplc_tab
        f, ea = area_report(d / "bericht.txt"), ea_text(d / "analyse.txt")
        assert w._drop_devices([str(f), str(ea)], "hplc") == []
        pump(0.8)
        e = t.current_entry()
        assert e["kind"] == "report" and t.pview["open"] == "rows" and e["rows"] == [] and len(t._cands) == 2, (e, t._cands)
        assert t.row_rep_signal.isVisibleTo(t.topics["rows"]) and t.sel_rep_signal.count() == 2 and t.sel_rep_signal.currentData() == 0
        rows = t.list_rows.rows
        assert not any(r.box.isChecked() for r in rows) and rows[1].name.text() == "7.501 min · 1.00000e4 · 98.5222 %", rows[1].name.text()
        shown = t.tbl_peaks.rowCount()
        rows[1].box.click()
        pump(0.6)
        e = t.current_entry()
        assert (e["rows"][0]["t_R"], e["rows"][0]["area"], e["lam"], e["t_unit"]) == (7.501, 10000.0, 254.0, "min") and t.tbl_peaks.rowCount() == shown + 1
        assert "98.5 area%" in t.methods_text()
        t.sel_rep_signal.setCurrentIndex(1)
        t.sel_rep_signal._push(1)
        pump(0.6)
        e = t.current_entry()
        assert not e.get("rows") and not e.get("lam") and len(t._cands) == 1, e
        t.list_rows.rows[0].box.click()
        pump(0.6)
        assert t.current_entry()["lam"] == 280.0 and t.current_entry()["rows"][0]["id"] == "1.0"
        n = len(t.entries())
        assert t.load_files([str(area_report(d / "halb.txt", change=lambda s: s[:s.index("Totals")]))]) == [] and len(t.entries()) == n
        assert len(errors) == 1 and errors[0].count("halb.txt") == 1, errors
        errors.clear()
        # Elementaranalyse
        w.show_tab("irms")
        ir = w.irms_tab
        before = dict(ir.st.get("ea_found") or {})
        assert Path(ir.st["ea_doc"]).name == "analyse.txt"
        ir.show_topic("ea")
        pump(0.8)
        names = [r.name.text() for r in ir.list_ea.rows]
        assert names == ["C 60.12", "H 5.125", "N 7.5", "? 0 (S/IR)", "? 0.25 (S/TCD)"], names
        assert not any(r.box.isChecked() for r in ir.list_ea.rows) and ir._ea_sample == "probe-1" and (ir.st.get("ea_found") or {}) == before
        for i in (0, 1):
            ir.list_ea.rows[i].box.click()
        assert ir.take_ea("ea_found") and {k: ir.st["ea_found"][k] for k in "CH"} == {"C": "60.12", "H": "5.125"}
        ir.list_ea.rows[3].box.click()
        assert not ir.take_ea("ea_found") and errors == [T("eax_no_el", t="0")], errors       # Detektorwert: erst das Element wählen
        errors.clear()
        doc = ir.st["ea_doc"]
        (d / "ea_zeile.txt").write_text("1\tprobe-1\t60.11\t5.13", encoding="utf-8")
        ir.load_ea_doc(str(d / "ea_zeile.txt"))
        assert ir.st["ea_doc"] == doc and errors == [T("rd_ea_txt_head", name="ea_zeile.txt")], errors
    finally:
        del w.error
    report.append("Text reports in the HPLC tab and the elemental analysis card: nothing preselected, one signal at a time, drag and drop: OK")


# ---------------------------------------------------------------------------- EPR
def nopop(path):
    """Erfundene Ausgabe mit „NoPop“: ohne Populationen, mit Hyperfeinblock."""
    import re
    from elucida.tabs import epr_calc as EC
    s = EC.make_test_orca_epr(path).read_text(encoding="utf-8")
    s = re.sub(r"-+\nMULLIKEN ATOMIC.*?(?=\n\nFINAL SINGLE)", "", s, flags=re.S).replace("TightSCF", "TightSCF NoPop", 1)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(s)
    return Path(path)


def epr_nopop(bench, report, d):
    from elucida.app.i18n import T
    from elucida.formats import calc
    f = nopop(d / "nopop.out")
    s = f.read_text(encoding="utf-8")
    r = calc.parse_orca_epr(s)
    assert r["spin"] is None and r["els"] == ["C", "C", "H", "H", "H", "H"] and r["fermi"][2][:2] == ("1H", -40.0)
    refused(calc.parse_orca_epr, s.replace(" NoPop", ""), word=T("epr_calc_no_spin"))
    cut = s[:s.index("ELECTRIC AND MAGNETIC")] + "****ORCA TERMINATED NORMALLY****\n"
    refused(calc.parse_orca_epr, cut.replace("%eprnmr", "%scf"), word=T("epr_calc_nopop"))
    w = bench.win
    w.show_tab("epr")
    t = w.epr_tab
    cp = t.calc_pages
    t.st["hfc_dipole"] = False
    cp.calc.update(file=str(f), orb="", assign={}, view=None)
    cp.sync()
    cp.changed()
    assert cp.figures() == ["hfc"], cp.figures()
    for page in ("hfc", "spin"):
        cp.show_page(page)
        pump(0.8)
    assert T("epr_calc_nopop") in cp.hints["spin"].text() and cp.tables["spin"].rowCount() == 0 and cp.tables["hfc"].rowCount() == 6
    cp.copy_table("spin")                                    # leere Tabelle: nichts zu kopieren, kein Fehler
    for lang in ("en", "de"):
        bench.win.switch_lang(lang)                          # baut die Seiten neu
        pump(0.5)
    t, cp = w.epr_tab, w.epr_tab.calc_pages
    cp.show_page("hfc")
    pump(0.8)
    cp.hover("hfc", 2)
    assert cp.hints["hfc"].text().startswith("H3") and "%" not in cp.hints["hfc"].text(), cp.hints["hfc"].text()
    m = cp.methods_text()
    assert m.startswith("Isotropic hyperfine coupling constants") and "population" not in m
    from elucida.app import exporting as EXP
    for scope in ("view", "all"):                            # Ansicht und Tab, alle Formate samt Excel und Word
        src = EXP.source(w)
        if scope == "all" or src.view():
            made, bad = bench.export(scope, f"nopop_{scope}")
            assert made and not bad and not any("_spin." in str(x) for x in made), (scope, bad, made)
    assert [x[0] for x in cp.si_figures(d, "P")] == ["image", "figcap"]
    files = [Path(x).name for x in cp.export_to(d / "nopop_x")]
    assert any("_hfc" in x for x in files) and not any("_spin" in x for x in files), files
    report.append("EPR calculation with NoPop: couplings shown, no spin populations invented, reason given: OK")


# ---------------------------------------------------------------------------- STARe, XRDML, WinEPR
def stare_de(path):
    """Erfundener deutscher STARe-Export einer DSC (Latin-1, Dezimalkomma)."""
    L = ["Kurvenname:", "  Probe 1, 02.01.2030 10:00:00", "  Durchgeführt am02.01.2030 10:00:00", "Kurvenwerte:",
         "       Index           t          Ts          Tr        Wert", "                           [s]           [°C]           [°C]           [mW]"]
    L += [f"{k:15d}{k:15d}{20 + k / 2 + 0.01:15.3f}{20 + k / 2:15.3f}{-0.5 - k / 100:15.6g}".replace(".", ",") for k in range(40)]
    with open(path, "w", encoding="latin-1", newline="") as fh:
        fh.write("\r\n".join(L + ["", "Methode:", "  10K", ""]))
    return Path(path)


def xrdml(path, change=lambda s: s):
    """Erfundenes Diffraktogramm im Schema 1.6."""
    s = """<?xml version="1.0" encoding="UTF-8"?>
<xrdMeasurements xmlns="http://www.xrdml.com/XRDMeasurement/1.6" status="Completed">
 <xrdMeasurement measurementType="Scan" status="Completed"><incidentBeamPath><xRayTube><anodeMaterial>Co</anodeMaterial></xRayTube></incidentBeamPath>
  <scan appendNumber="0" mode="Continuous" scanAxis="Gonio" status="Completed"><header><author><name>operator7</name></author></header><dataPoints>
   <positions axis="2Theta" unit="deg"><startPosition>10.0</startPosition><endPosition>20.0</endPosition></positions>
   <positions axis="Omega" unit="deg"><startPosition>5.0</startPosition><endPosition>10.0</endPosition></positions>
   <intensities unit="counts">""" + " ".join(str(100 + 7 * (k % 9)) for k in range(101)) + """</intensities>
  </dataPoints></scan></xrdMeasurement></xrdMeasurements>"""
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(change(s))
    return Path(path)


def winepr(path, n=200, change=lambda s: s):
    """Erfundene WinEPR-Messung (.par mit CR, .spc float32); -> .par"""
    p, x = Path(path), np.linspace(-6, 6, n)
    y = (-x * np.exp(-x * x / 2) * 1000).astype("<f4")
    y.tofile(p.with_suffix(".spc"))
    L = ["DOS  Format", f"ANZ {n}", f"MIN {y.min():.6f}", f"MAX {y.max():.6f}", "JSS 0", "GST 3200.000000", "GSI 300.000000", "JUN G", "JON operator7",
         "JDA 02.Jan.2030", "JTM 10:00", "JEX field-sweep", "JSD 2", "HCF 3350.000000", "HSW 300.000000", "RCT 40.960000", "RMA 2.000000", "MF  9.400000", "MP  1.000e+000"]
    with open(p, "w", encoding="latin-1", newline="") as fh:
        fh.write(change("\r".join(L) + "\r"))
    return p


def more_formats(bench, report, d):
    from elucida.core import lab_curves as LC
    from elucida.exchange import datapack as DP
    from elucida.formats import epr as EPR, thermal_text as TT, xrdml as X
    f = stare_de(d / "stare.txt")
    c, = TT.read_mettler(f)["curves"]
    assert LC.detect(f) == "thermal" and c["label"].startswith("Probe 1") and c["q"]["hf"]["unit"] == "mW" and c["q"]["hf"]["v"][10] == -0.6
    assert c["q"]["T"]["v"][10] == 25.01 and len(c["q"]["t"]["v"]) == 40
    f = xrdml(d / "pulver.xrdml")
    r = X.read_powder(f)
    assert r["anode"] == "Co" and len(r["x"]) == 101 and abs(r["x"][37] - 13.7) < 1e-9 and r["y"][1] == 107
    g = d / "pulver_x.xrdml"
    for a, b in (('status="Completed"><header>', 'status="Aborted"><header>'), ('"Gonio"', '"Phi"'), ('unit="counts"', 'unit="cps"'),
                 ("<intensities", "<beamAttenuationFactors>1 1</beamAttenuationFactors><intensities"), ("</dataPoints></scan>", "</dataPoints></scan><scan/>"),
                 ("<startPosition>10.0</startPosition><endPosition>20.0</endPosition>", "<listPositions>10 20</listPositions>"), ("</xrdMeasurements>", "")):
        assert a in f.read_text(encoding="utf-8")
        refused(X.read_powder, xrdml(g, lambda s: s.replace(a, b)), word=g.name)
    f = winepr(d / "messung.par")
    for p in (f, f.with_suffix(".spc")):
        r, = EPR.read_any(p)
        m = r["meta"]
        assert EPR.is_esp(p) and (r["B"][0], r["B"][-1]) == (320.0, 350.0) and (m["mw_GHz"], m["mod_mT"], m["power_mW"], m["n_scans"]) == (9.4, 0.2, 1.0, 2)
    for a, b in (("DOS  Format", "ASCII"), ("JSS 0", "JSS 2"), ("JUN G", "JUN MHz"), ("field-sweep", "time-sweep"), ("MAX ", "MAX 9"), ("HCF 3350", "HCF 3400"),
                 ("ANZ 200", "ANZ 400")):
        refused(EPR.read_any, winepr(d / "x.par", change=lambda s: s.replace(a, b)), word="x.par")
    (d / "allein.spc").write_bytes(b"\0" * 800)
    assert not EPR.is_esp(d / "allein.spc")
    refused(EPR.read_any, d / "allein.spc")
    texts = [x.read_text(encoding="latin-1") for x in (d / "pulver.xrdml", f)] + [area_report(d / "flaeche_n.txt").read_text(encoding="utf-16")]
    assert [DP.find_users([x]) for x in texts] == [[], ["operator7"], ["operator7"]]
    import zipfile
    for group, src in (("pxrd", d / "pulver.xrdml"), ("epr", f)):            # einzeln: jede Datei muss ihren Namen selbst verlieren
        DP.write_zip([DP.Item(group, src, f"{group}/{src.name}")], d / "paket.zip", "P", {}, {})
        with zipfile.ZipFile(d / "paket.zip") as z:
            packed = [z.read(n).decode("latin-1") for n in z.namelist() if n.endswith(src.name)]
        assert len(packed) == 1 and "operator7" not in packed[0] and "user" in packed[0], (group, packed)
    assert X.read_powder(f.with_name("pulver.xrdml"))["y"][1] == 107 and "2030" not in DP.scrub_text(texts[1], {}, True)
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    errors = []
    w.error = lambda m: errors.append(str(m))
    try:
        t = w.epr_tab
        n = len(t.st["entries"])
        w._drop([str(f), str(f.with_suffix(".spc"))])                                     # beide Dateien: eine Messung
        pump(0.8)
        e = t.st["entries"][-1]
        assert len(t.st["entries"]) == n + 1 and Path(e["file"]).with_suffix(".spc").exists() and bench.prj in Path(e["file"]).parents and not errors, errors
        w.show_tab("epr")
        pump(0.8)
        assert t.F is not None
        xr = w.xray_tab
        w.show_tab("xray")
        pump(0.8)
        en = xr.entry()
        xr.set_pxrd_file(str(d / "pulver.xrdml"))
        pump(0.8)
        assert xr.pxrd(en)["anode"] == "Co" and len(xr.pxrd_measured(en)["x"]) == 101 and not errors, errors
        xr.set_pxrd_file(str(g))
        assert len(errors) == 1 and Path(xr.pxrd(en)["file"]).name == "pulver.xrdml", errors
    finally:
        del w.error
    report.append("German STARe export, XRDML diffractograms and WinEPR pairs: read as written, unknown variants refused, names removed from data packages: OK")


# ---------------------------------------------------------------------------- Endenergie einer TD-DFT-Rechnung
def td_block(scf, de, root=1, kind="td"):
    """Block vor der Endenergie im Layout von ORCA 5.0 bis 7.0, Zahlen erfunden."""
    if kind == "soc":
        rows = [f"    E(SCF)        =   {scf} Eh", f"    E(SOC CIS)    =      {de} Eh (SOC Root  {root})"]
    else:
        rows = [f"    E(SCF)  =   {scf} Eh", f"    DE(CIS) =      {de} Eh (Root  {root})"]
    head = "SOC CIS/TD-DFT TOTAL ENERGY" if kind == "soc" else "CIS/TD-DFT TOTAL ENERGY"
    line = "-" * len(head)
    return "\n".join((["(SPIN-FLIP GROUND STATE)", ""] if kind == "sf" else []) + [line, head, line, ""] + rows
                     + ["    ----------------------------- ---------", "    E(tot)  =   (sum)", "", ""])


def excited_parse(report, d):
    from elucida.app import demo as DEMO
    from elucida.app.i18n import T
    from elucida.formats import calc
    from elucida.tabs import dft as DFT
    from elucida.tabs import excited as EXC
    xyz = [(0.0, 0.0, 0.0), (0.0, 0.0, 1.2), (0.0, 0.9, -0.6), (0.0, -0.9, -0.6)]
    f = DEMO.make_orca_sp(d / "sp.out", "sp", ["C", "O", "H", "H"], xyz, -99.85, "B3LYP def2-SVP")
    s = f.read_text(encoding="utf-8")
    mark = "-------------------------   --------------------\nFINAL SINGLE"

    def job(block):
        assert s.count(mark) == 1
        return s.replace(mark, block + mark)
    plain = calc.parse_orca(s)
    assert "excited" not in plain and not EXC.warning(plain) and EXC.sentence(plain) == "" and EXC.named("A", plain) == "A"
    for kind in ("td", "soc", "sf"):
        c = calc.parse_orca(job(td_block("-100.000000000", "0.150000000", 2, kind)))
        assert c["excited"] == dict(root="2", de="0.150000000", e_scf="-100.000000000", kind=kind, clear=True), c["excited"]
        assert c["energy"] == plain["energy"] == "-99.850000000000"                       # kein Wert geändert
        assert T("exc_w_" + kind, n="2", e="\u2212100.000000000") == DFT.calc_warnings(c)[0], DFT.calc_warnings(c)
        t = DFT.si_plain(DFT.si_parts(c, "A", ["C 0 0 0"]))
        assert "E_el refers to " in t and "\u2212100.000000000 Eh" in t and ("not to the ground state" in t) == (kind != "sf"), t
        assert "ground state" not in DFT.si_plain(DFT.si_parts(plain, "A", ["C 0 0 0"]))
    td = job(td_block("-100.000000000", "0.150000000"))
    disp = "Dispersion correction           -0.020000000\n"
    same = lambda a: (lambda c: c.get("excited") and c["excited"]["clear"])(calc.parse_orca(a))                   # noqa: E731
    assert same(job(td_block("-99.980000000", "0.150000000") + disp)) is True               # Dispersion zählt, wenn die Summe aufgeht
    assert same(job(td_block("-99.980000000", "0.150000000"))) is False                     # Summe geht nicht auf: unklar, nicht geraten
    assert same(job(td_block("-99.850000000", "0.150000000"))) is None                      # Endenergie = SCF-Energie
    assert same(job(td_block("-100.000000000", "0.15").replace("DE(CIS)", "DE(NEW)"))) is False
    unclear = calc.parse_orca(job(td_block("-99.980000000", "0.150000000")))
    assert EXC.warning(unclear) == T("exc_w_unclear", m="TD-DFT/CIS") and "could not be identified" in EXC.sentence(unclear)
    # es zählt der Block vor der LETZTEN Endenergie; mehrere Jobs: der gelesene Job
    last = td.replace("****ORCA TERMINATED", "FINAL SINGLE POINT ENERGY     -100.000000000000\n\n****ORCA TERMINATED")
    assert "excited" not in calc.parse_orca(last) and calc.parse_orca(last)["energy"] == "-100.000000000000"
    assert "excited" not in calc.parse_orca(td + s) and calc.parse_orca(s + td)["excited"]["root"] == "1"
    c = calc.parse_orca(td)
    c["thermo"].update(H="-99.8", G="-99.9")
    note = DFT.si_table_note([DFT.si_table_row("A*", c)], "ORCA", [("A*", c), ("B", plain)])
    assert "*E*_{el}, *H* and *G* of A\\* refer to excited state 1" in note and "of B" not in note, note
    assert DFT.si_table_note([DFT.si_table_row("B", plain)], "ORCA", [("B", plain)]) == DFT.si_table_note([DFT.si_table_row("B", plain)], "ORCA")
    fr = dict(lines=["C 0 0 0"], els=["C"])
    assert "E_el = -1 Eh (excited state 1)" in DFT.collection_text([("A", fr, [0], "-1", EXC.tag_en(c["excited"]))])
    assert DFT.collection_text([("A", fr, [0], "-1")]) == DFT.collection_text([("A", fr, [0], "-1", "")])
    report.append("ORCA TD-DFT total energies: state of the final energy from the printed numbers, last energy only, unclear cases said, plain single points unmarked: OK")


def hessian_job(f, final="-78.512345678901", move="0.011111", calc_e="", tail=""):
    """Ausgabe mit Frequenzen (erfunden), danach eine weitere Geometrie mit eigener Endenergie (Calc_Hess ohne Freq am Ende)."""
    s = f.read_text(encoding="utf-8")
    head = "---------------------------------\nCARTESIAN COORDINATES (ANGSTROEM)"
    a = s.rindex(head)
    b = s.index("\n\n", a) + 2
    rows = s[a:b].splitlines()
    k = next(i for i, ln in enumerate(rows) if len(ln.split()) == 4 and "." in ln)
    el, *_ = rows[k].split()
    if move:
        rows[k] = f"  {el:<2s}   {move}    0.022222    0.033333"
    line = "-------------------------   --------------------\n"
    end = s.index("****ORCA TERMINATED")
    end = s.rindex("\n", 0, end) + 1
    return s[:end] + "\n".join(rows) + "\n\n" + f"{line}FINAL SINGLE POINT ENERGY     {final}\n{line}\n" + tail + s[end:]


def early_hessian(report, d):
    """Frequenzen und Thermochemie nur, wenn sie zur Endgeometrie gehören."""
    from rdkit import Chem
    from rdkit.Chem import AllChem
    from elucida.app import demo as DEMO
    from elucida.app.i18n import T
    from elucida.formats import calc
    from elucida.tabs import dft as DFT
    from elucida.tabs import dft_pages as PG
    m = Chem.AddHs(Chem.MolFromSmiles("C=C"))
    AllChem.EmbedMolecule(m, randomSeed=7)
    f = DEMO.make_orca(d / "eth.out", "eth", m, m.GetConformer().GetPositions(), -78.5)
    full = calc.parse_orca(f.read_text(encoding="utf-8"))
    assert full["freqs"] and full["thermo"]["G"] and not full.get("early_hessian")
    early = calc.parse_orca(hessian_job(f))
    assert early["early_hessian"] and early["freqs"] is None and early["thermo"] == {} and early["energy"] == "-78.512345678901", early["thermo"]
    assert T("dft_w_early_hess") in DFT.calc_warnings(early) and T("dft_w_no_freq") not in DFT.calc_warnings(early)
    row = DFT.si_table_row("A", early)
    assert row[1] == DFT.DASH and row[2] == "\u221278.512345678901" and row[4] == row[5] == DFT.DASH, row
    txt = DFT.si_plain(DFT.si_parts(early, "A", ["C 0 0 0"]))
    assert "requency calculation" not in txt and "G [Eh]" not in txt and "\u221278.512345678901" in txt, txt
    assert PG.species_energies(early) == {"E": -78.512345678901}
    # Gegenproben: dieselben Koordinaten noch einmal (Eigenschaften, Einzelpunkt) und letzter Recalc_Hess-Schritt mit derselben Energie
    same = calc.parse_orca(hessian_job(f, move=""))
    near = calc.parse_orca(hessian_job(f, final=full["thermo"]["E_el"] + "0001"))
    for c in (same, near):
        assert c["freqs"] == full["freqs"] and c["thermo"] == full["thermo"] and not c.get("early_hessian")
    p = d / "early.out"
    p.write_text(hessian_job(f), encoding="utf-8", newline="")
    assert refused(calc.read_ir_modes, p, word=T("ir_calc_early_hess"))
    report.append("ORCA frequencies and thermochemistry of an earlier geometry (Calc_Hess) not combined with the final one, same geometry or energy kept: OK")


def broken_symmetry(bench, report, d):
    """<S²> offenschaliger Rechnungen und Broken Symmetry (Layout wie ORCA 7.0, Zahlen erfunden)."""
    from elucida.app import demo as DEMO
    from elucida.app.i18n import T
    from elucida.core import composite as CP
    from elucida.formats import calc
    from elucida.tabs import dft as DFT
    from elucida.tabs import excited as EXC
    xyz = [(0.0, 0.0, 0.0), (0.0, 0.0, 1.2), (0.0, 0.9, -0.6), (0.0, -0.9, -0.6)]
    f = DEMO.make_orca_sp(d / "hs.out", "hs", ["C", "O", "H", "H"], xyz, -99.85, "UKS B3LYP def2-SVP")
    s = f.read_text(encoding="utf-8").replace("Mult            ....    1", "Mult            ....    3")
    mark = "-------------------------   --------------------\nFINAL SINGLE"
    assert s.count(mark) == 1 and "....    3" in s

    def spin(v, S, ideal):
        return ("----------------------\nUHF SPIN CONTAMINATION\n----------------------\n\n"
                f"Expectation value of <S**2>     :     {v}\nIdeal value S*(S+1) for S={S}   :     {ideal}\nDeviation                       :     0.000000\n\n")
    hs, bs = spin("2.011000", "1.0", "2.000000"), spin("1.022000", "0.0", "0.000000")
    head = "                           Broken Symmetry SCF calculation\n                                   MS(BS) =   0.0\n"
    plain, high = calc.parse_orca(s), calc.parse_orca(s.replace(mark, hs + mark))
    block = lambda c: DFT.si_plain(DFT.si_parts(c, "A", ["C 0 0 0"]))                  # noqa: E731
    assert not plain.get("s2") and "<S²>" not in block(plain) and "Multiplicity: 3" in block(plain)
    assert "Multiplicity: 3" in block(high) and "<S²> = 2.011000 (ideal value for S = 1: 2.000000)." in block(high) and not EXC.broken(high), block(high)
    other = calc.parse_orca(s.replace(mark, hs + bs + mark))                          # ohne die Überschrift: nur die gedruckten Zahlen, keine Deutung
    assert not EXC.broken(other) and "<S²> = 1.022000 (ideal value for S = 0: 0.000000)." in block(other) and "roken" not in block(other), block(other)
    for text in (hs + head + bs,):
        c = calc.parse_orca(s.replace(mark, text + mark))
        t = block(c)
        assert EXC.broken(c) == "0" and c["energy"] == plain["energy"] and "Multiplicity: 3" not in t and "Broken symmetry" in t, t
        assert "Broken-symmetry solution with MS = 0 (multiplicity of the high-spin start: 3); <S²> = 1.022000." in t, t
        assert T("bs_note", ms="0", m=3) in DFT.calc_notes(c) and not DFT.calc_notes(high)
        assert EXC.named("A", c) == T("exc_row", name="A", tag=T("bs_tag", ms="0")) and EXC.label_en(c) == "broken symmetry, Ms = 0"
        note = DFT.si_table_note([DFT.si_table_row("A", c)], "ORCA", [("A", c), ("B", high)])
        assert "Broken-symmetry solutions: A (*M*_{S} = 0, <*S*^{2}> = 1.022000)." in note, note
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("dft")
    t = w.dft_tab
    keep = list(t.st["entries"])
    t.st["entries"] = []
    for name, text in (("hs", hs), ("bs", hs + head + bs)):
        p = d / f"{name}.out"
        p.write_text(s.replace(mark, text + mark), encoding="utf-8", newline="")
        t.load_xyz(str(p))
    t.update_si()
    pump(0.3)
    assert [t.tbl_si.item(k, 0).text() for k in range(2)] == ["hs", f"bs ({T('bs_tag', ms='0')})"]
    import zipfile
    t.save_docx(d / "bs.docx")
    with zipfile.ZipFile(d / "bs.docx") as z:
        x = z.read("word/document.xml").decode("utf-8")
    assert "= 1.022000" in x and "Broken symmetry" in x and x.count("&lt;") >= 3, x.count("&lt;")      # Block und Energietabelle
    from elucida.tabs import dft_composite as DC
    a, b = (DC.source(t, e["file"]) for e in t.st["entries"])
    codes = lambda x, y: [i["code"] for i in CP._check_source(dict(role="sp", qty="E"), x, y)]      # noqa: E731
    assert "ms" in codes(b, a) and "ms" not in codes(dict(a), a)
    t.st["entries"] = keep
    report.append("ORCA open-shell calculations: <S2> as printed, broken symmetry named with Ms instead of the input multiplicity: OK")


def state_table(rows):
    """Absorptionstabelle im Layout von ORCA 5.0."""
    line = "-" * 77
    return "\n".join([line, "         ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS", line,
                      "State   Energy  Wavelength   fosc         T2         TX        TY        TZ  ",
                      "        (cm-1)    (nm)                  (au**2)     (au)      (au)      (au) ", line]
                     + [f"{k:4d} {1e7 / nm:9.1f} {nm:8.1f}   {f:.9f}   0.10000   0.30000   0.00000   0.00000" for k, (nm, f) in enumerate(rows, 1)] + ["", ""])


def method_names(bench, report, d):
    """Methode der berechneten Spektren in Name, Unterschrift und Tabelle."""
    from elucida.app import demo as DEMO
    from elucida.core import tddft as X
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("overlay")
    t = w.ov_tab
    keep = list(t.st["entries"])
    s = DEMO.make_orca_sp(d / "x.out", "x", ["C", "O"], [(0.0, 0.0, 0.0), (0.0, 0.0, 1.2)], -99.85, "def2-SVP").read_text(encoding="utf-8")
    end = s.rindex("\n", 0, s.index("****ORCA TERMINATED")) + 1
    eom = "----------------------\nEOM-CCSD RESULTS (RHS)\n----------------------\n"
    steom = "------------------\nSTEOM-CCSD RESULTS\n------------------\n"
    td = "-----------------------------------\nTD-DFT/TDA EXCITED STATES (SINGLETS)\n-----------------------------------\n"
    cases = {"eom": (eom, "EOM-CCSD"), "steom": (eom + steom, "STEOM-CCSD"), "dlpno": ("            RHF EOM-DLPNO-CCSD CALCULATION\n" + eom + steom, "STEOM-DLPNO-CCSD"),
             "adc": ("ADC(2) RESULTS (RHS)\n", "ADC(2)"), "rocis": ("                          ORCA ROCIS CALCULATION\n", "ROCIS"),
             "qd": ("QD-NEVPT2 UV, CD spectra and dipole moments\n", "QD-NEVPT2"), "td": (td, "TD-DFT"), "later": (eom + td, "TD-DFT")}
    for name, (head, method) in cases.items():
        p = d / f"{name}.out"
        p.write_text(s[:end] + head + state_table([(400.0, 0.2), (310.0, 0.05)]) + s[end:], encoding="utf-8", newline="")
        t.st["entries"] = []
        t.add_calc([str(p)])
        pump(0.1)
        e = t.st["entries"][0]
        assert e["label"] == f"{name} ({method})" and X.bare_label(e["label"]) == name, e["label"]
        assert t.calc_methods([e]) == [method] and t.table_methods() == method and f"Calculated ({method}) UV" in t.si_caption("A"), t.si_caption("A")
        r = X.parse_tddft(e["file"])
        assert np.allclose(1239.84198 / r["E"], [400.0, 310.0], atol=0.1) and list(r["f"]) == [0.2, 0.05]
    # alte Projekte: gespeicherte Wahl „nosoc“ einer QD-NEVPT2-Ausgabe zeigt weiter dieselbe Tabelle
    assert X.parse_tddft(d / "qd.out", "nosoc")["method"] == "QD-NEVPT2"
    t.st["entries"] = keep
    report.append("Calculated spectra of EOM-CCSD, STEOM-CCSD, STEOM-DLPNO-CCSD, ADC(2), ROCIS and QD-NEVPT2 named by their method, TD-DFT as before: OK")


def natural_orbitals(bench, report, d):
    """Natürliche Orbitale (.uno, .unso): nur Besetzung, keine Energie, kein HOMO/LUMO; Gegenprobe dieselbe Datei ohne den Namen."""
    from elucida.app.i18n import T
    from elucida.core import orbitals as ORB
    from elucida.selftest_orbpanel import make_molden
    assert [ORB.natural_file(n) for n in ("a.uno.molden.input", "a.unso.molden", "a.UNO", "sulfonat.molden", "a.uno2.molden", "uno.molden", "x.molden.input")] == \
        [True, True, True, False, False, False, False]
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("dft")
    t = w.dft_tab
    keep = list(t.st["entries"])
    for name, nat in (("bsp.uno.molden.input", True), ("bsp.molden.input", False)):
        t.st["entries"] = []
        e = t.load_molden(str(make_molden(d / name, occ={22: 1.9, 23: 0.1})))
        m = t.molden_of(e["molden"])
        labels = [t.mo_label(m, i) for i in range(len(m["mos"]))]
        assert all((" eV" in s) != nat for s in labels) and not any("HOMO" in s or "LUMO" in s for s in labels), labels[20:24]
        assert not nat or labels[21:23] == ["MO 22 (n = 1.90)", "MO 23 (n = 0.10)"], labels[20:24]
        cap = t.orbital_caption(e, e["orbitals"][0], "X")
        assert cap.startswith("Natural orbital MO 2") == nat and (" eV" in cap) != nat, cap
        g = t.orbpanel
        assert g.create()
        g.put(energy=True, occ=False, mode="abs", lo=21, hi=24)
        pump(0.3)
        assert (g.active(e) is None) == nat and (t._active_note() == T("orp_natural")) == nat, t._active_note()
        cap = g.caption(e, "X")
        assert ("Natural orbitals" in cap) == nat and ("orbital energies" in cap) != nat and ("occupation numbers" in cap) == nat, cap
    t.st["entries"] = keep
    report.append("Natural orbitals (.uno, .unso): occupation only, no orbital energy and no HOMO/LUMO, other files unchanged: OK")


def excited_methods(report, d):
    """ADC(2), EOM-CCSD, STEOM-CCSD, STEOM-DLPNO-CCSD, ROCIS: Layout wie ORCA 5.0/6.0, Zahlen erfunden."""
    from elucida.app import demo as DEMO
    from elucida.app.i18n import T
    from elucida.formats import calc
    from elucida.tabs import dft as DFT
    from elucida.tabs import excited as EXC
    xyz = [(0.0, 0.0, 0.0), (0.0, 0.0, 1.2), (0.0, 0.9, -0.6), (0.0, -0.9, -0.6)]
    s = DEMO.make_orca_sp(d / "cc.out", "cc", ["C", "O", "H", "H"], xyz, -99.85, "STEOM-CCSD def2-SVP").read_text(encoding="utf-8")
    mark = "-------------------------   --------------------\nFINAL SINGLE"
    read = lambda block: calc.parse_orca(s.replace(mark, block + mark))      # noqa: E731

    def states(title, roots):
        out = ["", "-" * len(title), title, "-" * len(title), ""]
        for k, de in enumerate(roots, 1):
            out += [f"IROOT={k:3d}:  {de} au     4.000 eV   32262.0 cm**-1", "  Amplitude    Excitation", "   0.690000    31 ->  36",
                    "  Ground state amplitude: -0.000001", ""]
        return "\n".join(out + [title.split()[0] + " done (    1.0 sec)", ""])
    ccsd = lambda e: f"E(0)                                       ...    -99.000000000\nE(TOT)                                     ...    {e}\n"      # noqa: E731
    mp2 = "Second-order corrected state energy     ...   -100.000000300\n"
    eom = states("EOM-CCSD RESULTS (RHS)", ["0.210000", "0.260000"])
    dlpno = "            RHF EOM-DLPNO-CCSD CALCULATION\n"
    for block, method, root, ref in (
            (mp2 + states("ADC(2) RESULTS (RHS)", ["0.150000", "0.250000"]), "ADC(2)", "1", "mp2"),
            (ccsd("-100.000000300") + states("EOM-CCSD RESULTS (RHS)", ["0.120000", "0.150000"]), "EOM-CCSD", "2", "ccsd"),
            (ccsd("-100.000000300") + eom + states("STEOM-CCSD RESULTS", ["0.150000", "0.250000"]), "STEOM-CCSD", "1", "ccsd"),
            (ccsd("-100.000000300") + dlpno + eom + states("STEOM-CCSD RESULTS (SINGLETS) ", ["0.150000", "0.250000"]), "STEOM-DLPNO-CCSD", "1", "ccsd")):
        c = read(block)
        x = c["excited"]
        assert (x["method"], x["root"], x["ref"], x["clear"], x["e_scf"]) == (method, root, ref, True, "-100.000000300"), x
        assert c["energy"] == "-99.850000000000" and "TD-DFT" not in EXC.warning(c) + EXC.sentence(c) + EXC.tag(x)
        assert f"to excited state {root} of {'an' if method[0] in 'AE' else 'a'} {method} calculation, not to the ground state" in EXC.sentence(c), EXC.sentence(c)
        assert method in EXC.warning(c) and "\u2212100.000000300" in EXC.warning(c) and DFT.calc_warnings(c)[0] == EXC.warning(c)
    # Gegenprobe: Endenergie = CCSD-Grundzustand (wie ORCA 6.0 bei EOM- und STEOM-CCSD), CCSD ohne angeregte Zustände: keine Marke
    assert "excited" not in read(ccsd("-99.850000000") + eom) and "excited" not in read(ccsd("-99.900000000"))
    x = read(ccsd("-100.100000000") + eom)
    assert x["excited"]["clear"] is False and EXC.warning(x) == T("exc_w_unclear", m="EOM-CCSD") and "EOM-CCSD states" in EXC.sentence(x)
    rocis = lambda e: ("Total Energy       :          -99.70000000 Eh           -2712.97 eV\n                          ORCA ROCIS CALCULATION\n"      # noqa: E731
                       f"    E[ 0] =   {e} (change=  {e})\n    E[ 0] =   -90.0000000000 (change=  -90.0000000000)\n")
    c = read(rocis("-99.8500000000"))
    assert c["excited"]["clear"] and "printed by the ROCIS step" in EXC.sentence(c) and "\u221299.70000000" in EXC.warning(c), c["excited"]
    assert read(rocis("-99.8400000000"))["excited"]["clear"] is False
    report.append("ORCA ADC(2), EOM-CCSD, STEOM-CCSD, STEOM-DLPNO-CCSD and ROCIS: state of the final energy from the printed numbers, ground-state energies unmarked: OK")


def excited_views(bench, report, d):
    """DFT-Tab mit Export, zusammengesetzte Energien, Energieprofil und Vergleichstabelle."""
    from rdkit import Chem
    from rdkit.Chem import AllChem
    from elucida.app import demo as DEMO
    from elucida.app.i18n import T
    from elucida.tabs import dft_pages as PG
    from elucida.tabs import profile_parts as PP
    from elucida.app import reaction_paths as RP
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    m = Chem.AddHs(Chem.MolFromSmiles("C=C"))
    AllChem.EmbedMolecule(m, randomSeed=7)
    P, els = m.GetConformer().GetPositions(), [a.GetSymbol() for a in m.GetAtoms()]
    ground = DEMO.make_orca(d / "eth.out", "eth", m, P, -78.5)
    P2 = P.copy()
    P2[2:] *= 1.05
    other = DEMO.make_orca(d / "eth2.out", "eth2", m, P2, -78.4)
    mark = "-------------------------   --------------------\nFINAL SINGLE"

    def sp(name, pos, E, td):
        f = DEMO.make_orca_sp(d / f"{name}.out", name, els, pos, E, "B3LYP def2-SVP")
        if td:
            s = f.read_text(encoding="utf-8")
            f.write_text(s.replace(mark, td_block(f"{E - 0.15:.9f}", "0.150000000") + mark), encoding="utf-8")
        return str(f)
    exc, sp1, sp2 = sp("td", P, -78.3, True), sp("td_a", P, -78.3, True), sp("gs_b", P2, -78.45, False)
    w.show_tab("dft")
    pump(0.5)
    t = w.dft_tab
    keep = list(t.st["entries"])
    t.st["entries"] = []
    t.load_xyz(exc)
    t.load_xyz(str(ground))
    t.update_si()
    pump(0.5)
    tag = T("exc_tag_td", n="1")
    assert [t.tbl_si.item(k, 0).text() for k in range(2)] == [f"td ({tag})", "eth"], [t.tbl_si.item(k, 0).text() for k in range(2)]
    made = t.export_to(d / "x" / "P")
    csv = next(Path(x) for x in made if str(x).endswith("_energies.csv")).read_text(encoding="utf-8-sig").splitlines()
    assert csv[0].endswith("State") and csv[1].endswith("excited state 1") and "excited" not in csv[2], csv
    txt = next(Path(x) for x in made if str(x).endswith("_SI.txt")).read_text(encoding="utf-8")
    assert txt.count("refers to excited state 1") == 1 and txt.count("78.450000000") == 1, txt[:600]
    import zipfile
    with zipfile.ZipFile(next(x for x in made if str(x).endswith("_SI.docx"))) as z:
        assert z.read("word/document.xml").decode("utf-8").count("excited state 1") == 2          # Block und Energietabelle
    # zusammengesetzte Energie: Einzelpunkt im angeregten Zustand, Wert bleibt
    t.st["entries"] = t.st["entries"][1:]
    comp = t.composite
    comp.set_template("sp")
    comp.load_files([sp1])
    rows, common, _ = comp.results()
    assert rows[0][2]["value"] is not None and [i["code"] for i in rows[0][2]["issues"]].count("excited") == 1 and not common, (rows[0][2]["issues"], common)
    assert tag in comp.lbl.text() and "TD-DFT/CIS calculations for eth (excited state 1)" in comp.methods_html(rows)
    t.load_xyz(str(other))
    comp.load_files([sp2])
    assert "excited_mixed" in [i["code"] for i in comp.results()[1]]
    t.st.pop("composite", None)
    # Vergleichstabelle
    t.st["entries"] = keep
    t.load_xyz(exc)
    t.st["entries"] = t.st["entries"][-1:] + keep
    w.save_project()
    # Energieprofil eines Reaktionspfads: gemischt, nur Hinweis
    host = RP.PathHost(w, bench.pub, RP.create(bench.pub, "Zustand"))
    try:
        th = host.tab
        th.load_xyz(str(ground))
        th.load_xyz(str(other))
        pg = th.pages
        value = [r["value"] for r in pg.levels_spec()[0]]
        assert not any("TD-DFT" in n for n in pg.levels_spec()[2])
        pg.prof["sp"] += [sp1, sp2]
        got, _p, notes = pg.levels_spec()
        said = [n for n in notes if "TD-DFT" in n]
        assert len(got) == 2 and said == [T("exc_profile", names=f"eth ({tag})", m="TD-DFT/CIS") + " " + T("exc_mixed")] and isinstance(said[0], PG.Hint), notes
        assert "excited-state calculations with TD-DFT/CIS (eth: excited state 1)" in PP.methods_html(pg) and got[1]["value"] != value[1]
        pg.prof["sp"] = [sp("gs_a", P, -78.45, False), sp2]
        assert not any("TD-DFT" in n for n in pg.levels_spec()[2]) and "TD-DFT" not in PP.methods_html(pg)
        early = d / "early_ts.out"                         # Calc_Hess ohne Freq am Ende: kein G, der Hinweis sagt warum
        early.write_text(hessian_job(ground), encoding="utf-8", newline="")
        th.load_xyz(str(early))
        pg.prof["sp"], pg.prof["y"] = [], "G"
        said = T("dft_si_early_hess", names="early_ts")
        assert said in pg.levels_spec()[2] and len(pg.levels_spec()[0]) == 2, pg.levels_spec()[2]
        pg.prof["y"] = "E"
        assert said not in pg.levels_spec()[2] and len(pg.levels_spec()[0]) == 3
    finally:
        host.dispose()
    w.open_publication(bench.pub)
    pump(0.5)
    cp = w.pub_page.compare_page
    w.pub_page.project_tabs.setCurrentWidget(cp)
    pump(0.5)
    cp.add("table")
    tn = cp.tab
    tn.add_auto("dft_eel")
    pump(0.3)
    tips = [tn.grid.item(i, j).toolTip() for i in range(tn.grid.rowCount()) for j in range(tn.grid.columnCount()) if tn.grid.item(i, j)]
    assert tips.count(T("exc_cmp_tip", tag=tag)) == 1, tips
    blocks = tn.si_blocks(None, tn.page.item)
    assert blocks[-1][0] == "note" and "S3 (excited state 1)" in blocks[-1][1], blocks[-1]
    made = tn.export_to(d / "x" / "table")
    assert all(Path(x).exists() for x in made)
    report.append("ORCA TD-DFT total energies: marked in the energy table, Word, CSV, composite energies, energy profile and comparison table, values unchanged: OK")


def diatomics(bench, report, d):
    """Zweiatomiges Molekül längs z (übliche Lage) und Blick genau längs einer Bindung: Abbildung statt „float division by zero“."""
    from elucida.tabs import xray as XRAY
    import numpy as np
    from types import SimpleNamespace
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("dft")
    t = w.dft_tab
    keep, was, t.st["entries"] = t.st["entries"], t.st.get("style"), []

    def load(name, els, xyz):
        """Einzelpunkt im Layout von ORCA 6 (erfunden)."""
        t.st["entries"] = []
        f, line = d / f"{name}.out", "-" * 33
        f.write_text("\n".join(["                                 *****************", "                                 * O   R   C   A *",
                                "                                 *****************", "                         Program Version 6.1.1  -  RELEASE  -", "",
                                "|  1> ! HF def2-SVP", "|  2> * xyz 0 1", "", line, "CARTESIAN COORDINATES (ANGSTROEM)", line]
                               + [f"  {el:<2s}  {x:12.6f}{y:12.6f}{z:12.6f}" for el, (x, y, z) in zip(els, xyz)]
                               + ["", "-------------------------   --------------------", "FINAL SINGLE POINT ENERGY       -99.500000000000",
                                  "-------------------------   --------------------", "", "                             ****ORCA TERMINATED NORMALLY****", ""]),
                     encoding="utf-8", newline="")
        t.load_xyz(str(f))
        pump(0.3)
        return t.entry()
    far = lambda: np.hypot(*(np.array([t.F.scene["by_k"][1][k] - t.F.scene["by_k"][0][k] for k in "xy"])))      # noqa: E731
    pic = None
    for style in [s for s in XRAY.DFT_STYLES if isinstance(s, str)]:
        t.st["style"] = style
        load("zwei", ("Cl", "H"), [[0, 0, 0], [0, 0, 1.3]])
        t.render()
        assert t.F is not None and t.F is not pic and len(t.F.mol.atoms) == 2 and abs(far() - 1.3) < 1e-6, (style, far())
        pic = t.F
        e = load("drei", ("O", "H", "H"), [[0, 0, 0], [0, 0, 0.96], [0.93, 0, -0.24]])
        e["view"] = np.eye(3).ravel().tolist()                    # von Hand genau längs der ersten Bindung gedreht
        t.render()
        assert t.F is not pic and len(t.F.mol.atoms) == 3 and far() < 1e-9, (style, far())
        pic = t.F
    mol = lambda *xyz: SimpleNamespace(atoms=[dict(el="O", xyz=np.array(p, float), frag=0) for p in xyz])      # noqa: E731
    for m in (mol([0, 0, 0], [1, 0, 1]), mol([0, 0, 0])):                          # Gegenprobe: sichtbare Bindung wie bisher, ein Atom
        R = XRAY.default_view(m, use=list(range(len(m.atoms))))
        assert abs(np.linalg.det(R) - 1) < 1e-9 and (len(m.atoms) == 1 or np.array_equal(R, np.eye(3))), R
    assert np.linalg.det(XRAY.default_view(mol([0, 0, 0], [0, 0, 1]), use=[0, 1])) > 0
    t.st["entries"], t.st["style"] = keep, was or "mercury"
    report.append("Diatomic molecules along z and a view exactly along a bond: figure drawn in every style, no division by zero: OK")


def compound_from_ms(bench, report, d):
    """„Verbindung übernehmen“ aus dem MS-Bericht: Laborbuchnummer, Notiz und alles andere der Verbindung bleiben."""
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("hrms")
    t = w.hrms_tab
    before = dict(w.compound, labbook="ABC-01-002", note="erfundene Notiz", mp="101-102")
    w.compound = dict(before)
    t.ms_report = lambda: dict(formula="C2H6O", sample="probe", structure=dict(formula="C2H6O", mw=46.069, n_fragments=1, cdxml=None))
    try:
        t.take_compound()
    finally:
        del t.ms_report
    assert w.compound["formula"] == "C2H6O" and w.compound["mw"] == 46.07, w.compound
    assert {k: v for k, v in w.compound.items() if k not in ("formula", "mw")} == {k: v for k, v in before.items() if k not in ("formula", "mw")}, w.compound
    w.undo()
    report.append("Compound taken from the MS report: notebook number, note and all other entries kept: OK")


def run(section, report, out, pub=None):
    b, d = None, Path(out) / "v210_read"
    d.mkdir(parents=True, exist_ok=True)

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "v210_read_win", pub)
        return b
    try:
        with section:
            # v210: CASSCF aus ORCA 5.0 und 7.0
            orca_casscf(report)
        with section:
            # v210: ORCA an der Versionszeile erkannt
            orca_release(report, d)
        with section:
            # v210: Textberichte ChemStation und Elementaranalyse
            text_reports(report, d)
        with section:
            # v210: Textberichte bestätigen
            report_cards(bench(), report, d)
        with section:
            # v210: EPR-Rechnung ohne Populationen
            epr_nopop(bench(), report, d)
        with section:
            # v210: STARe deutsch, XRDML, WinEPR
            more_formats(bench(), report, d)
        with section:
            # v210: Endenergie einer TD-DFT-Rechnung, Leser und Sätze
            excited_parse(report, d)
        with section:
            # v210: Frequenzen einer früheren Geometrie (Calc_Hess)
            early_hessian(report, d)
        with section:
            # v210: Broken Symmetry und <S2>
            broken_symmetry(bench(), report, d)
        with section:
            # v210: Methode der berechneten Spektren
            method_names(bench(), report, d)
        with section:
            # v210: natürliche Orbitale ohne Energie
            natural_orbitals(bench(), report, d)
        with section:
            # v210: Endenergie bei ADC(2), EOM-CCSD, STEOM-CCSD und ROCIS
            excited_methods(report, d)
        with section:
            # v210: Endenergie einer TD-DFT-Rechnung in den Ansichten
            excited_views(bench(), report, d)
        with section:
            # v210: zweiatomige Moleküle längs z
            diatomics(bench(), report, d)
        with section:
            # v210: Verbindung aus dem MS-Bericht behält Nummer und Notiz
            compound_from_ms(bench(), report, d)
    finally:
        if b is not None:
            b.close()
