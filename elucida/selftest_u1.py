"""elucida/selftest_u1.py - Selbsttest-Gruppe „echem_files“: Elektrochemie-Textdateien im CV-Tab, „Spalten wählen“, Spannungs- und
Energieeffizienz der H-Zelle, Elektrolyse. Alle Daten sind erfunden. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import numpy as np

from elucida.app import demo as DEMO
from elucida.app import project as PRJ
from elucida.app.i18n import T
from elucida.formats import echem_any as ANY
from elucida.formats import echem_text as ET

F = 96485.33212


def _write(p: Path, text, enc="utf-8"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.replace("\n", "\r\n").encode(enc))
    return p


def _refused(fn, *a, want=""):
    try:
        fn(*a)
    except ValueError as ex:
        assert str(ex) and "ec_" not in str(ex) and "rd_" not in str(ex) and want in str(ex), str(ex)
        return str(ex)
    raise AssertionError(f"not refused: {a}")


def _book(p):
    """Aller Text einer Excel-Mappe (Zellen, Blattnamen); Zahlen wie in Excel gezeigt (90.1 steht als 90.09999999999999 in der Datei)."""
    import html
    import re
    import zipfile
    with zipfile.ZipFile(p) as z:
        t = html.unescape(" ".join(z.read(n).decode("utf-8") for n in z.namelist() if n.endswith(".xml")))
    return re.sub(r"<v>([-+.\deE]+)</v>", lambda m: f"<v>{float(m[1]):.10g}</v>", t)


def curves(cycles=2, rate=100, seed=3):
    """Reversible Welle bei 0.40 V: ([(E [V], I [µA]) je Zyklus], Zeiten [s])."""
    return DEMO.cv_cycles([(0.40, 20.0)], rate, 0.0, 0.8, cycles=cycles, seed=seed)


def cv_mpt(p, rate=100, seed=3):
    """EC-Lab-Datei eines CV mit zwei Zyklen, Strom in mA, Dezimalkomma."""
    cyc, t = curves(rate=rate, seed=seed)
    head = ["EC-Lab ASCII FILE", "", "", "Cyclic Voltammetry", "", "Reference electrode : Ag/AgCl", f"{'dE/dt':<20}{rate},000",
            f"{'dE/dt unit':<20}mV/s", "mode\ttime/s\tEwe/V\t<I>/mA\tcycle number\t"]
    head[1] = f"Nb header lines : {len(head)}"
    body, k = [], 0
    for n, (E, i) in enumerate(cyc, 1):
        for a, b in zip(E, i):
            body.append(f"2\t{t[k]:.5E}\t{a:.6E}\t{b * 1e-3:.6E}\t{n}.0\t".replace(".", ","))
            k += 1
    return _write(p, "\n".join(head + body) + "\n", "cp1252")


def chi(p, cycles=1, sign=-1.0, stated=None, cut=0):
    """CH-Instruments-Datei: ein Stück, die Datei nennt weder Zyklen noch Vorzeichen; hier Oxidation negativ. stated: Zahl der
    Durchläufe im Kopf (Vorgabe: die wahre), cut: so viele Durchläufe am Ende weglassen."""
    cyc, _t = curves(cycles)
    E, i = (np.concatenate([c[k] for c in cyc])[:-400 * cut or None] for k in (0, 1))
    head = ("Jan. 2, 2026   10:11:12\nCyclic Voltammetry\nInstrument Model:  CHI600E\n\nInit E (V) = 0\nHigh E (V) = 0.8\nLow E (V) = 0\n"
            f"Init P/N = P\nSegment = {stated or 2 * cycles - cut}\nScan Rate (V/s) = 0.1\n\nPotential/V, Current/A\n\n")
    return _write(p, head + "\n".join(f"{a:.4f}, {sign * b * 1e-6:.5e}" for a, b in zip(E, i)) + "\n")


def free(p, heads=("Spannung/mV", "Kanal 1"), f=1000.0):
    """Tabelle ohne Gerätekopf: zweite Spalte ohne Einheit."""
    E, i = curves(1)[0][0]
    return _write(p, "\t".join(heads) + "\n" + "\n".join(f"{a * f:.4f}\t{b:.5f}" for a, b in zip(E, i)) + "\n")


def gamry_it(p, tag):
    """Gamry-Datei mit Zeit, Potential und Strom (Tabelle wie eine öffentliche Chronoamperometrie-Datei, Zahlen erfunden)."""
    return _write(p, "\n".join(["EXPLAIN", f"TAG\t{tag}", "CONVENTION\tIQUANT\t1\tCurrent Convention", "CURVE\tTABLE\t40",
                                "\tPt\tT\tVf\tIm\tVu", "\t#\ts\tV vs. Ref.\tA\tV"]
                               + [f"\t{k}\t{k * 0.5:.2f}\t0.5\t{1e-3 * np.exp(-k / 20):.5E}\t0" for k in range(40)]) + "\n", "latin-1")


def _files(d):
    m, c = cv_mpt(d / "cv.mpt"), chi(d / "chi.txt")
    el, blank = DEMO.demo_electrolysis(d, "X")
    assert ANY.kind_of(ANY.read_any(m)) == "cv" and ANY.kind_of(ANY.read_any(el)) == "ca"
    assert ANY.drop_kinds(m) == ("ec_cv",) and ANY.drop_kinds(c) == ("ec_cv",) and ANY.drop_kinds(el) == ("ec_ca",)
    assert len(ANY.read_cv(m)["cycles"]) == 2 and ANY.sign_of(ANY.read_any(m)["meta"]) == ("anodic+", "ec_sign_doc")
    assert ANY.sign_of(ANY.read_any(c)["meta"]) == (None, "ec_sign_none")
    _refused(ANY.read_cv, el)
    _refused(ANY.read_ca, m)
    # freie Tabelle: ohne Einheit keine Zuordnung, Stromdichte nie als Strom
    f = free(d / "frei.txt")
    assert not ANY.known(f) and ANY.needs_choice(f) == T("rd_ec_unknown", name="frei.txt") and ANY.needs_choice(m) is None
    # erkannt, aber beschädigt: abgelehnt, nie über die Spaltenwahl gekürzt gelesen; umbenannte Spalten dürfen gewählt werden
    txt = m.read_bytes().decode("cp1252")
    _refused(ANY.needs_choice, _write(d / "ab.mpt", txt.replace("\r\n", "\n").rstrip("\n").rsplit("\t", 4)[0], "cp1252"))
    _refused(ANY.needs_choice, _write(d / "leer.mpt", txt.split("cycle number")[0] + "cycle number\t\r\n", "cp1252"))
    assert "Spannung/V" in ANY.needs_choice(_write(d / "um.mpt", txt.replace("\r\n", "\n").replace("Ewe/V", "Spannung/V"), "cp1252"))
    ch = {"columns": {"E": 0, "I": 1}, "units": {"E": "mV", "I": "µA"}}
    assert np.allclose(ANY.read_cv(f, ch)["cycles"][0]["I"], curves(1)[0][0][1] * 1e-6, atol=1e-11)
    _refused(ANY.read_cv, f, {"columns": {"E": 0, "I": 1}, "units": {"E": "mV", "I": "µA/cm2"}}, want=T("ec_density", name="frei.txt"))
    # Spaltenköpfe mit Strom und Potential: Elektrochemie; Zeit dazu = Verfahren offen; alles andere bleibt, wie es war
    E, i = curves(1)[0][0]
    tab = lambda h, *c: _write(d / "kopf.txt", h + "\n" + "\n".join("\t".join(f"{v:.5f}" for v in r) for r in zip(*c)) + "\n")   # noqa: E731
    assert ANY.drop_kinds(tab("Potential (V)\tCurrent (µA)", E, i)) == ("ec_cv",)
    assert ANY.drop_kinds(tab("Time (s)\tPotential (V)\tCurrent (µA)", np.arange(len(E)), E, i)) == ("ec_cv", "ec_ca")
    assert ANY.drop_kinds(tab("Time (s)\tCurrent (µA)", np.arange(len(E)), i)) == ("ec_ca",)
    assert ANY.drop_kinds(tab("Wavelength (nm)\tAbs", E, i)) == () and ANY.drop_kinds(tab("Time (ns)\tCounts", E, i)) == ()
    # CH Instruments: teilen nur, wenn Zahl und Lage der Umkehrpunkte zum Kopf passen
    r = ANY.read_cv(chi(d / "sechs.txt", 3))
    whole = ANY.read_cv(chi(d / "falsch.txt", 3, stated=8))
    assert [c["cycle"] for c in r["cycles"]] == [1, 2, 3] and r["meta"]["split"] and r["meta"]["segments"] == 6
    assert np.array_equal(np.concatenate([c["I"] for c in r["cycles"]]), whole["cycles"][0]["I"]) and all(c["E"][0] == 0 for c in r["cycles"])
    assert len(whole["cycles"]) == 1 and "split" not in whole["meta"]
    r = ANY.read_cv(chi(d / "fuenf.txt", 3, cut=1))
    assert [bool(c.get("half")) for c in r["cycles"]] == [False, False, True], [len(c["E"]) for c in r["cycles"]]
    txt = (d / "sechs.txt").read_text(encoding="utf-8")
    assert len(ANY.read_cv(_write(d / "grenze.txt", txt.replace("High E (V) = 0.8", "High E (V) = 0.9")))["cycles"]) == 1
    # Gamry: nur belegte Verfahren, sonst offen
    g = lambda tag: gamry_it(d / f"{tag or 'ohne'}.DTA", tag)                                         # noqa: E731
    assert ANY.gamry_kind(g("CHRONOA")) == "ca" and ANY.drop_kinds(g("CHRONOP")) == ("ec_cv", "ec_ca") and ANY.gamry_kind(g("")) is None
    assert ANY.read_ca(g("CHRONOP"))["t"][-1] == 19.5
    # Durchläufe: Rauschen zählt nicht, mehrere Zyklen am Stück schon
    noisy = np.concatenate([np.linspace(0, 1, 200), np.linspace(1, 0, 200)]) + np.random.default_rng(1).normal(0, 0.01, 400)
    assert ANY.passes(noisy) == 2 and ANY.passes(np.tile(noisy, 3)) == 6 and ANY.passes(np.zeros(9)) == 0


def _dialog(d):
    from elucida.app import column_dialog as CD
    f = free(d / "wahl.txt")
    read = lambda c: ANY.read_cv(f, c)                                                                    # noqa: E731
    dlg = CD.ColumnDialog(None, f, CD.echem("E", "I", "T", "cycle"), ET.inspect, read, (("E",), ("I",)), "Grund")
    try:
        assert not dlg.ok.isEnabled() and dlg.choice()["columns"] == {} and dlg.view.rowCount() == CD.ROWS          # nichts vorgewählt
        dlg.take_proposal()                                                                    # nur, was der Kopf eindeutig nennt
        assert dlg.choice()["columns"] == {"E": 0} and dlg.choice()["units"] == {"E": "mV"} and not dlg.unit["E"].isEnabled()
        dlg.col["I"].show_data(1)
        dlg._col_picked("I")
        assert not dlg.ok.isEnabled() and T("ec_q_I") in dlg.missing_text() and dlg.unit["I"].isEnabled()       # Einheit fehlt noch
        dlg.unit["I"].show_data("µA")
        dlg.sync()
        assert dlg.ok.isEnabled() and not dlg.missing()
        dlg.col["T"].show_data(1)                                                              # dieselbe Spalte zweimal
        dlg._col_picked("T")
        assert not dlg.ok.isEnabled()
        dlg.col["T"].show_data(None)
        dlg._col_picked("T")
        dlg.accept()
        assert dlg.result() == dlg.DialogCode.Accepted
        assert np.isfinite(read(dlg.choice())["cycles"][0]["I"]).all()
    finally:
        dlg.deleteLater()
    # „1,234“ überall: erst das Dezimalzeichen, dann die Spalten
    g = _write(d / "komma.txt", "Potential/V\tStrom/mA\n" + "\n".join(f"1,{100 + k}\t2,{100 + k}" for k in range(20)) + "\n")
    dlg = CD.ColumnDialog(None, g, CD.echem("E", "I"), ET.inspect, None, (("E",), ("I",)))
    try:
        assert dlg.info is None and T("cd_decimal") in dlg.missing() and not dlg.ok.isEnabled()
        dlg._dec_picked("1000")
        assert T("cd_no_thousand") == dlg.miss.text() and dlg.info is None
        dlg._dec_picked(",")
        dlg.take_proposal()
        assert dlg.ok.isEnabled() and dlg.choice()["dec"] == ",", dlg.missing()
        assert abs(ET.read_columns(g, **{k: dlg.choice()[k] for k in ("columns", "units", "table", "dec")})["cycles"][0]["E"][0] - 1.1) < 1e-9
    finally:
        dlg.deleteLater()
    # zwei Tabellen: der Nutzer wählt; HPLC und TGA benutzen denselben Dialog
    two = "Zeit/min\tSignal/mV\n" + "\n".join(f"{k}.5\t{k}.25" for k in range(8)) + "\n"
    h = _write(d / "zwei.txt", two + "\nTeil 2\n" + two)
    from elucida.formats import chrom_text as CT
    dlg = CD.ColumnDialog(None, h, [CD.Quantity("t", "Zeit", ("min", "s")), CD.Quantity("y", "Signal", ("mV", "mAU"))], CT.inspect)
    try:
        dlg.take_proposal()
        assert dlg.several and T("cd_table") in dlg.missing()
        dlg._table_picked(1)
        dlg.take_proposal()
        assert dlg.ok.isEnabled() and dlg.choice() == {"columns": {"t": 0, "y": 1}, "units": {"t": "min", "y": "mV"}, "table": 1, "dec": None}, dlg.choice()
    finally:
        dlg.deleteLater()


def _cv(d, w, pump):
    st, t = w.cv_state, w.cv_tab
    fs = [cv_mpt(d / "a_100.mpt", 100), cv_mpt(d / "b_200.mpt", 200, 4), chi(d / "c_chi.txt")]
    t.load_files([str(p) for p in fs])
    assert [e["label"] for e in st["files"]] == ["100 mV s-1", "200 mV s-1", "100 mV s-1"] and len(st["couples"]) == 1, st["files"]
    assert all(Path(e["file"]).parent == Path(w.project_dir) / "data" / "cv" for e in st["files"])
    t.render()
    assert st["ref_electrode"] == "Ag/AgCl" and t.ed_electrode.text() == "Ag/AgCl" and "Ag/AgCl" in t.F.cfg["xlabel"]      # aus der Datei
    assert T("ec_ref_unstated", axis="Ag/AgCl") not in t.note
    st["ref_electrode"] = "SCE"
    assert t.electrode_notes(st["files"][:1]) == [T("ec_ref_differs", name="100 mV s-1", ref="Ag/AgCl", axis="SCE")]
    st["ref_electrode"] = t.DEFAULT_STATE["ref_electrode"]
    assert t.electrode_notes(st["files"][2:]) == [T("ec_ref_unstated", axis=st["ref_electrode"])]
    st["ref_electrode"] = "Ag/AgCl"
    assert ANY.reference_of({"reference": "SCE Saturated Calomel Electrode (0.241 V)"}) == "SCE Saturated Calomel Electrode"
    assert ANY.reference_of({"reference": "unspecified"}) == ANY.reference_of({}) == ""
    good = [r for r in t.results if not r["invalid"]]
    assert {r["uid"] for r in good} >= {e["uid"] for e in st["files"][:2]} and all(abs(r["e12"] - 0.40) < 0.01 for r in good[:2]), good
    e = st["files"][2]
    raw = np.array(t.data(e["file"])["cycles"][0]["I"])
    anod = lambda: [r for r in t.results if r["uid"] == e["uid"] and not r["invalid"] and r["ipa_raw"] > 0]           # noqa: E731
    before = len(anod())
    # Vorzeichen: kein Leser dreht; der Nutzer kehrt es je Messung um, Rohwerte bleiben, der Text nennt es
    assert "reversed" not in t.methods_text() and t.shown_convention([{}]) is None
    e["flip"] = True
    t.render()
    assert np.array_equal(t.data(e["file"])["cycles"][0]["I"], raw) and np.array_equal(t.cycle_of(e)["I"], -raw)
    assert len(anod()) == 1 and before == 0, (before, t.results)
    assert "The sign of the recorded current was reversed for" in t.methods_text()
    c = next(c for c in t.F.curves if c.get("uid") == e["uid"])
    assert abs(float(c["y"].max()) - 1e6 * float((-raw).max())) < 1e-6
    # mehrere Zyklen am Stück: Kurve ja, Peakwerte nein, der Hinweis sagt warum
    t.load_files([str(chi(d / "multi.txt", 3, stated=8))])
    t.render()
    m = st["files"][-1]
    assert not [r for r in t.results if r["uid"] == m["uid"]] and T("ec_segments", n=6, m=8) in t.lbl_note.text(), t.lbl_note.text()     # sichtbar unter dem Bild
    # passt der Kopf, ist jeder Zyklus wählbar und steht im Text; ein einzelner letzter Durchlauf bekommt keine Werte
    t.load_files([str(chi(d / "fuenf_t.txt", 3, sign=1.0, cut=1))])
    m, e12 = st["files"][-1], []
    for n in (1, 2, 3):
        t.sp_cycle.setValue(n)
        t.changed()
        t.render()
        got = [r for r in t.results if r["uid"] == m["uid"] and not r["invalid"]]
        e12 += [r["e12"] for r in got]
        assert len(got) == (n < 3) and f"(5 scans, cycle {n} shown)" in t.methods_text() and f"of cycle {n};" in t.methods_text(), (n, got)
        assert (T("ec_half", n=3) in t.note) == (n == 3)
    assert all(abs(v - 0.40) < 0.01 for v in e12), e12
    t.sp_cycle.setValue(1)
    t.changed()
    t.render()
    # unbekannte Datei: ohne Wahl nichts geladen, mit Wahl wie jede andere; die Wahl steht im Projekt
    n = len(st["files"])
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":                 # sonst öffnete sich der Dialog
        t.load_files([str(free(d / "frei2.txt"))])
        assert len(st["files"]) == n
    t.load_files([str(free(d / "frei2.txt"))], cols={"columns": {"E": 0, "I": 1}, "units": {"E": "mV", "I": "µA"}, "table": None, "dec": None})
    t.render()
    x = st["files"][-1]
    assert len(st["files"]) == n + 1 and x["cols"]["units"]["I"] == "µA" and any(r["uid"] == x["uid"] for r in t.results)
    t.load_files([str(DEMO.demo_electrolysis(d, "Y")[0])])                                                # keine Voltammetrie
    assert len(st["files"]) == n + 1
    keep = json.loads(json.dumps(st["files"]))                # letzte Messung weg: ihre Bezugselektrode gilt nicht für die nächste
    st["files"][:] = st["files"][:1]
    t.fill_table()
    w.push_undo()
    assert t.remove_data(st["files"][0]["uid"]) and not st["files"] and st["ref_electrode"] == t.DEFAULT_STATE["ref_electrode"]
    pump(0.6)
    w.undo()
    pump(0.6)
    st, t = w.cv_state, w.cv_tab
    assert len(st["files"]) == 1 and st["ref_electrode"] == "Ag/AgCl" and Path(st["files"][0]["file"]).exists()
    st["files"][:] = keep
    t.fill_table()
    t.render()
    out = t.export_to(d / "cv_out")
    assert all(p.is_file() for p in out)
    w.save_project()
    w.open_project(w.project_dir)
    st, t = w.cv_state, w.cv_tab
    t.render()
    assert st["files"][2]["flip"] is True and any(r["uid"] == st["files"][-1]["uid"] for r in t.results)   # Spaltenwahl nach dem Öffnen
    # Vergleich: dieselben Werte mit umgekehrtem Strom
    from elucida.app import comparison as CMP
    f = next(f for f in CMP._cv_entry(w)["files"] if f["uid"] == st["files"][2]["uid"])
    assert abs(max(f["y"]) - 1e6 * float((-raw).max())) < 0.05 * 1e6 * float(np.ptp(raw))


def _cells(d, w, pump):
    st, t = w.hcell_state, w.hcell_tab
    k = dict(e12=1.20, cuts=(1.5, 0.8), points=200, over=0.05)
    p = DEMO.write_cycling(d / "zelle", "zelle", 0.8, 0.002, [0.9, 0.88, 0.86, 0.84], [0.97, 0.98, 0.98, 0.98], **k)
    t.load_files([str(p)])
    t.render()
    e = st["entries"][0]
    csv0 = next(f for f in t.export_to(d / "ohne") if f.name.endswith("_cycles.csv")).read_text(encoding="utf-8-sig")
    txt0 = t.methods_text()
    from elucida.tabs import base as TABS
    book = lambda n: next(Path(f) for f in TABS.table_files(t, d / n, t.export_to(d / n)) if Path(f).suffix == ".xlsx")     # noqa: E731
    assert not any(h in _book(book("ohne")) for h in ("VE [%]", "EE [%]", "\u0394E [V]")) and not any(
        "VE" in h or "EE" in h for g in (t.tbl_res, t.tbl_sum) for h in g.file_table()[0])       # alte Projekte: Mappe wie bisher
    # ohne Angabe keine Zahl, nirgends
    assert t._eff == {} and "efficiency [%]" in csv0 and "voltage efficiency" not in csv0 + txt0 and t.tbl_res.isColumnHidden(6)
    e["volt"] = "cell"
    t.render()
    eff = t._eff[e["uid"]]
    steps = {q: t.step(q) for q in e["steps"]}
    from elucida.formats.gamry_cycling import step_key
    for n in (2, 3, 4):                                     # zweiter Rechenweg: Mittel bei konstantem Strom über die Ladung
        c, x = (next(v for q, v in steps.items() if step_key(q) == (kind, n)) for kind in ("charge", "discharge"))
        mean = [float(np.sum((s["E"][1:] + s["E"][:-1]) / 2 * np.diff(s["t_s"])) / np.ptp(s["t_s"])) for s in (c, x)]
        assert abs(eff["rows"][n]["ve"] - 100 * mean[1] / mean[0]) < 1e-6, (n, eff["rows"][n])
        assert abs(eff["rows"][n]["ee"] - eff["rows"][n]["ve"] * eff["rows"][n]["ce"] / 100) < 1e-6
    assert eff["sum"]["skipped"] == [1] and eff["sum"]["cycles"] == [2, 3, 4]                          # wie die Coulomb-Effizienz
    assert not t.tbl_res.isColumnHidden(6) and t.tbl_res.isColumnHidden(8)
    assert t.tbl_res.item(1, 6).text() == f"{eff['rows'][2]['ve']:.1f}"
    b = _book(book("mit"))                                    # Mappe = Bildschirm
    assert "VE [%]" in b and "EE [%]" in b and "\u0394E [V]" not in b and f"<v>{float(t.tbl_res.item(1, 7).text()):g}</v>" in b
    assert t.tbl_sum.item(0, 9).text() == f"{eff['sum']['ee']['mean']:.1f}" and t.tbl_sum.isColumnHidden(10)
    txt = t.methods_text()
    assert f"mean energy efficiency {eff['sum']['ee']['mean']:.1f}%" in txt and "charge-averaged cell voltages" in txt and "`" not in txt, txt
    st.update(show_ve=True, show_ee=True)
    t.render()
    labs = [c.get("label") for c in t.F.curves]
    assert "voltage efficiency" in labs and "energy efficiency" in labs and "voltage efficiency (cycle 1, not evaluated)" in [
        c.get("tag") for c in t.F.curves]
    rows = list(csv.reader(next(f for f in t.export_to(d / "mit") if f.name.endswith("_cycles.csv")).read_text(encoding="utf-8-sig").splitlines()))
    assert abs(float(rows[2][rows[0].index("energy efficiency [%]")]) - eff["rows"][2]["ee"]) < 1e-9
    # Referenzelektrode: keine Effizienz der Zelle, nur der Abstand
    e["volt"] = "reference"
    t.render()
    eff = t._eff[e["uid"]]
    assert all(r["ve"] is None and r["ee"] is None for r in eff["rows"].values()) and 0.09 < eff["sum"]["gap"]["mean"] < 0.13, eff["sum"]
    assert t.tbl_res.isColumnHidden(6) and not t.tbl_res.isColumnHidden(8) and "energy efficiency" not in [c.get("label") for c in t.F.curves]
    assert "no voltage or energy efficiency of the cell is given" in t.methods_text()
    # fehlende Schrittdatei: dieser Zyklus ohne Wert, mit Grund
    gone = next(q for q in e["steps"] if step_key(q) == ("discharge", 3))
    Path(gone).rename(Path(gone).with_suffix(".weg"))
    t.render()
    assert t._eff[e["uid"]]["rows"][3]["gap"] is None and any(", 3:" in n or " 3:" in n for n in t._notes), t._notes
    Path(gone).with_suffix(".weg").rename(gone)


def _elys(d, w, pump):
    st, t = w.hcell_state, w.hcell_tab
    n0 = len(st["entries"])
    main_, blank = DEMO.demo_electrolysis(d / "el", "Z")
    t.load_files([str(main_)])
    e = st["el"]["entries"][0]
    assert len(st["entries"]) == n0 and Path(e["file"]).parent.name == "electrolysis"
    t.render()
    r = t.el.results[0]
    d_ = ANY.read_ca(main_)
    q = float(np.trapezoid(d_["I"], d_["t"]) if hasattr(np, "trapezoid") else np.trapz(d_["I"], d_["t"]))
    assert abs(r["q"]["Q"] - q) < 1e-12 and r["fe"] is None and r["E_V"] == 0.75 and r["from_file"]        # ohne n und z keine Ausbeute
    assert T("calc_no_blank") not in t.el.lbl.text() and T("calc_q_z") in t.el.lbl.text(), t.el.lbl.text()
    assert "faradaic" not in t.methods_text()
    assert t.el.set_blank(e, str(blank))
    e.update(n=18.9, u_n=0.4, z=1, n_sub=20.0, product="Z+")
    t.render()
    r = t.el.results[0]
    b = ANY.read_ca(blank)
    qb = float(np.sum((b["I"][1:] + b["I"][:-1]) / 2 * np.diff(b["t"])))
    assert abs(r["q"]["Q"] - (q - qb)) < 1e-9 and abs(r["fe"]["fe"] - 18.9e-6 * F / (q - qb)) < 1e-9 and 0.8 < r["fe"]["fe"] < 1.1
    assert abs(r["fe"]["u"] - r["fe"]["fe"] * 0.4 / 18.9) < 1e-6
    t.el.st["ref"] = "Ag/AgCl"
    txt = t.methods_text()
    assert "at 0.75 V vs. Ag/AgCl from 0 to 3600 s" in txt and "blank electrolysis" in txt and "faradaic yield" in txt, txt
    # Zeitfenster gilt auch für die Blindkurve; Fenster außerhalb: keine Zahl, aber der Grund
    e["t1"] = 1800.0
    t.render()
    assert t.el.results[0]["q"]["Q"] < r["q"]["Q"] and t.el.results[0]["q"]["t1"] == 1800.0
    e["t1"] = 9999.0
    t.render()
    assert t.el.results[0]["q"] is None and t.el.lbl.text() and t.el.tbl.rowCount() == 1
    del e["t1"]
    e["flip"] = True                                          # Vorzeichen: Ladung negativ, Ausbeute gleich
    t.render()
    assert abs(t.el.results[0]["q"]["Q"] + r["q"]["Q"]) < 1e-12 and abs(t.el.results[0]["fe"]["fe"] - r["fe"]["fe"]) < 1e-12
    assert "sign of the recorded current was reversed" in t.methods_text()
    del e["flip"]
    t.render()
    # Export und SI: eigene Abbildung neben der der Zyklen, Zahlen wie die Tabelle
    from elucida.tabs import base as TABS
    fs = t.export_to(d / "aus" / "X_H-Cell") if (d / "aus").mkdir(exist_ok=True) is None else []
    names = {Path(f).name for f in fs}
    assert {"X_H-Cell_electrolysis.svg", "X_H-Cell_electrolysis.csv"} <= names and all(Path(f).is_file() for f in fs), names
    tabs = {Path(f).name: Path(f) for f in TABS.table_files(t, d / "aus" / "X_H-Cell", fs)}
    rows = list(csv.reader(tabs["X_H-Cell_electrolysis_results.csv"].read_text(encoding="utf-8-sig").splitlines()))
    r = t.el.results[0]                                       # CSV roh, Mappe wie angezeigt
    assert abs(float(rows[1][[h.startswith("Q_net") for h in rows[0]].index(True)]) - r["q"]["Q"]) < 1e-12, rows
    b, shown = _book(tabs["X_H-Cell_tables.xlsx"]), [t.el.tbl.item(0, c).text() for c in range(1, 8)]
    assert "Electrolysis" in b and all(x in b for x in shown) and shown[5] == t.el.percent(r["fe"]), shown
    si = t.si_figure(d / "si", "X")
    assert [k[0] for k in si] == (["image", "figcap"] * (2 if n0 else 1)) and "electrolysis of <b>X</b>" in si[-1][1], si
    # Projektdatei: Pfade der Messung und der Blindkurve wandern mit
    slots = PRJ._path_slots({"hcell": st})
    assert sum(k in ("file", "blank") and c is e for c, k, _ in slots) == 2
    from elucida.exchange import datapack as DP
    assert sum("H-Cell/electrolysis/" in i.arc for i in DP.collect({"hcell": st}, d, [])) == 2
    # nur Elektrolysen, ohne Zyklen
    keep = json.loads(json.dumps(st))
    st["entries"] = []
    w.replace_tab("hcell")
    t = w.hcell_tab
    t.render()
    pump(0.4)
    assert t.F is None and t.el.results and "faradaic yield" in t.methods_text() and len(t.si_figure(d / "si2", "X")) == 2
    assert {Path(f).name for f in t.export_to(d / "aus" / "Y")} >= {"Y_electrolysis.svg", "Y_methods.txt"}
    if hasattr(t, "el_mode"):
        assert t._page == "el" and len(t.chips.chips) == 1                # die Seite mit den Daten liegt vorn
    from elucida.si import items as ITEMS                     # fester Verweis: ohne und mit Zyklen derselbe
    assert [i.ref for i in ITEMS.items(w, ("hcell", "methods")) if "hcell" in i.ref] == ["hcell:el", "methods:hcell"]
    assert ITEMS.card(w.get_state(), "hcell:el") == ("hcell", "")
    assert any(title == "H-cell charge\u2013discharge cycling" and "faradaic" in txt for _k, title, txt in w.si_methods_items())
    st.clear()
    st.update(keep)
    w.replace_tab("hcell")
    t = w.hcell_tab
    t.render()
    state = w.get_state()
    assert [i.ref for i in ITEMS.items_from_state(state) if "hcell" in i.ref] == ["hcell:main", "hcell:el", "methods:hcell"]
    assert [i.ref for i in ITEMS.items(w, ("hcell", "methods")) if "hcell" in i.ref] == ["hcell:main", "hcell:el", "methods:hcell"]
    w.export_state["si_off"] = ["hcell:el"]                   # nur diese Abbildung abgewählt
    assert [i.ref for i in ITEMS.items(w, ("hcell",))] == ["hcell:main"] and not ITEMS.is_on(w.get_state(), "hcell:el")
    w.export_state.pop("si_off")
    # entfernen mit Blindkurve, ein Schritt zurück
    w._init_undo()
    e = st["el"]["entries"][0]
    files = [Path(e["file"]), Path(e["blank"])]
    assert t.el.remove(e)
    pump(0.6)
    assert not t.el.entries and not any(f.exists() for f in files)
    w.undo()
    pump(0.6)
    t = w.hcell_tab
    assert len(t.el.entries) == 1 and all(f.exists() for f in files)


def _drops(d, w, pump):
    cv, ca = w.cv_state, w.hcell_state
    n, m = len(cv["files"]), len(ca["el"]["entries"])
    w.show_tab("compound")
    w.load_dropped([str(cv_mpt(d / "drop.mpt", 50)), str(DEMO.demo_electrolysis(d / "dr", "D")[0])])
    pump(0.4)
    assert len(cv["files"]) == n + 1 and len(ca["el"]["entries"]) == m + 1, (len(cv["files"]), n, len(ca["el"]["entries"]), m)
    # Gamry-Chronoamperometrie ist kein CV; ein unbekanntes Verfahren fragt, im Tab H-Cell oder CV entscheidet der Ort
    g, u = gamry_it(d / "ca.DTA", "CHRONOA"), gamry_it(d / "cp.DTA", "CHRONOP")
    w.load_dropped([str(g)])
    pump(0.4)
    assert len(cv["files"]) == n + 1 and len(ca["el"]["entries"]) == m + 2
    asked = []
    w._ask_kind = lambda name, kinds: asked.append(kinds)              # abgebrochen: nichts geladen
    try:
        w.load_dropped([str(u)])
        assert asked == [("ec_cv", "ec_ca")] and len(ca["el"]["entries"]) == m + 2
        w.show_tab("cv")                                              # Datei ohne jeden Hinweis fragt, ein Spektrum nicht
        w.load_dropped([str(_write(d / "nackt.csv", "\n".join(f"{k},{k * 0.1:.2f}" for k in range(30)) + "\n"))])
        assert asked[1:] == [("ec_cv", "eps")], asked
    finally:
        del w._ask_kind
    from elucida.formats import spectra_kind as SK
    assert SK.says_absorption(_write(d / "abs.csv", "x,\nWavelength (nm),Abs\n" + "\n".join(f"{400 + k},0.1" for k in range(30)) + "\n"))
    w.show_tab("hcell")
    w.load_dropped([str(u)])
    assert len(asked) == 2 and len(ca["el"]["entries"]) == m + 3 and len(cv["files"]) == n + 1
    from elucida.app import quick_compare as QC
    assert QC.detect(u)[:2] == (None, "qc_why_kinds")
    assert QC.detect(d / "drop.mpt")[0] == "ec_cv" and QC.detect(g)[:2] == (None, "qc_why_nocompare")


def _panel(d, w, pump):
    """Neue Oberfläche: jede Seite hat ihre Messungen, die Fragen stehen in der Karte."""
    own = w.settings.value("ui/panel_cv")
    w.settings.setValue("ui/panel_cv", True)
    try:
        for k in ("cv", "hcell"):
            w.replace_tab(k)
        w.show_tab("hcell")
        t, st = w.hcell_tab, w.hcell_state
        t.render()
        pump(0.4)
        assert not t.lost(), t.lost()
        e = st["entries"][0]
        e.pop("volt", None)
        t.render()
        t.show_topic("cycles")
        assert t._volt_note() == T("hcell_volt_ask") and t.v_rows.rows[0].sel.currentData() is None     # fragt, wählt nichts vor
        t._set_volt(e["uid"], "cell")
        t.render()
        assert T("hcell_show_ee") in t._volt_note() and next(row for k, _s, row in t.row_eff if k == "ee").isVisibleTo(t)
        n = len(st["el"]["entries"])
        t.go_page("el")
        pump(0.3)
        assert len(t.chips.chips) == n and "elys" in t.dock.buttons and t.topic_on("elys") and not t.topic_on("cycles")
        t.pick_item(0)
        x = t.chosen_el()
        assert t.pview["open"] == "item" and x is st["el"]["entries"][0] and t.el_part.isVisibleTo(t) and not t.cyc_part.isVisibleTo(t)
        sp, ent, none = t._el_nums["n"]
        assert abs(ent.spin.value() - x["n"]) < 1e-9
        sp.setValue(none)                                             # Feld geleert: keine Angabe, nicht 0
        assert "n" not in x
        sp.setValue(12.5)
        assert x["n"] == 12.5 and t._el_nums["t0"][0].specialValueText() == T("el_file_value", v="0")
        t.show_item(0, False)
        t.render()
        assert len(t.el.results) == n - 1 or n == 1
        t.show_item(0, True)
        t.render()
        t.move_item(0, n - 1)
        assert st["el"]["entries"][-1] is x
        t.go_page("")
        pump(0.3)
        assert len(t.chips.chips) == len(st["entries"])
        w.show_tab("cv")
        c = w.cv_tab
        c.render()
        pump(0.3)
        i = next(i for i, y in enumerate(w.cv_state["files"]) if y["file"].endswith("c_chi.txt"))
        c.pick_item(i)
        assert c.sign_note() == T("ec_sign_none") and c.sw_flip.isChecked()
        c.sw_flip.click()
        assert "flip" not in w.cv_state["files"][i]
        c.sw_flip.click()
        assert w.cv_state["files"][i]["flip"] is True
    finally:
        w.settings.remove("ui/panel_cv")
        if own is not None:
            w.settings.setValue("ui/panel_cv", own)
        for k in ("cv", "hcell"):
            w.replace_tab(k)


def _notes(w, pump):
    """Hinweise zur Auswertung (Fläche, Referenz, Zyklen, Basislinie …) stehen in der neuen Oberfläche unter dem Bild."""
    own, st = w.settings.value("ui/panel_cv"), w.cv_state
    keep = json.loads(json.dumps(st))
    w.settings.setValue("ui/panel_cv", True)

    def shown(**change):
        st.clear()
        st.update(json.loads(json.dumps(keep)), **change)
        w.replace_tab("cv")
        w.show_tab("cv")
        t = w.cv_tab
        t.render()
        pump(0.2)
        assert t.lbl_note.isVisibleTo(t) == bool(t.lbl_note.text())
        return t, t.lbl_note.text()
    try:
        t, text = shown(density=True, rs_area=0.0)
        no_area = [e["label"] for e in st["files"] if e["visible"] and not t.data(e["file"])["meta"]["area"]]
        assert no_area and T("cv_area_missing", files=", ".join(no_area)) in text and "⚠ ⚠" not in text, text
        assert T("cv_area_missing", files=", ".join(no_area)) not in shown(density=False)[1]
        assert T("cv_ref_missing") in shown(ref_mode="internal", ref_uid="weg")[1]
        t, text = shown(cycle=99)
        assert text.count(T("cv_cycle_missing", files="", n=99).split(":")[-1].strip()) == 1, text   # nicht doppelt
        t, text = shown(plot="rs", couples=[])
        assert t.F is None and T("cv_rates_needed") in text, text
        t, text = shown()
        for k, lb in t.warn_lbls.items():                             # Warnung der Ergebnistabelle: Text unter dem Bild, Grund als Tooltip
            lb.setText("⚠ " + T("cv_w_" + k, n=2))
            lb.setToolTip("Grund " + k)
        t.notes_begin()
        t.notes_show()
        assert all(T("cv_w_" + k, n=2) in t.lbl_note.text() and "Grund " + k in t.lbl_note.toolTip() for k in t.WARN_KINDS)
        t.note, t.ref_lines = "Referenz A\nReferenz B  ⚠ Rand\nFläche", {"Referenz A", "Referenz B  ⚠ Rand"}
        assert t.eval_notes()[:2] == ["Referenz B  ⚠ Rand", "Fläche"]  # die Referenz allein ist kein Hinweis
        for e in st["files"]:
            e["visible"] = False
        assert t.eval_notes() == []
    finally:
        st.clear()
        st.update(keep)
        w.settings.remove("ui/panel_cv") if own is None else w.settings.setValue("ui/panel_cv", own)
        w.replace_tab("cv")


def run(section, report, out, w, pump):
    d = Path(out) / "input" / "echem_prüfung"
    with section:                                              # Dateien erkennen und lesen
        _files(d)
        report.append("electrochemistry files: kind and sign only as stated, density and other techniques refused, passes counted: OK")
    with section:                                              # Spalten wählen
        _dialog(d)
        report.append("column dialog: nothing preselected, unit and decimal sign asked, several tables, shared with other readers: OK")
    with section:                                              # CV-Tab
        assert w.create_project(Path(out) / "echem_projekt")
        _cv(d, w, pump)
        report.append("CV from EC-Lab, CHI and own columns: evaluation, reversed sign per measurement, several cycles in one piece, reopened: OK")
    with section:                                              # Spannungs- und Energieeffizienz
        _cells(d, w, pump)
        report.append("H-Cell: voltage and energy efficiency only after the question, same cycles as CE, reference electrode gives the gap: OK")
    with section:                                              # Elektrolyse
        _elys(d, w, pump)
        report.append("electrolysis: charge, blank, faradaic yield, window, export, SI, remove and undo: OK")
    with section:                                              # Hineinziehen
        _drops(d, w, pump)
        report.append("dropped electrochemistry files go to CV or electrolysis by their content: OK")
    with section:                                              # neue Oberfläche
        _panel(d, w, pump)
        report.append("new interface: pages of the H-Cell with their own measurements, question per measurement, reversed sign: OK")
    with section:                                              # Hinweise zur Auswertung
        _notes(w, pump)
        report.append("new interface, CV: notes on area, reference, cycles, scan rates and baselines stand below the figure: OK")
