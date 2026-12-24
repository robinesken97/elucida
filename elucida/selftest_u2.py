"""elucida/selftest_u2.py - Selbsttest zu Tab „HPLC + TGA“, IR aus JCAMP-DX und Text, HRMS aus mzML und Berichten (Gruppe
„lab“). Alle Daten sind erfunden und werden hier gebaut."""
from __future__ import annotations

import json
import sys
import os
from pathlib import Path

import numpy as np

from elucida.selftest_readers import _grid, _jdx, _mzml, _pdf, _write

ONE_PEAK = 100.0 * 0.05 * np.sqrt(np.pi)                      # Fläche eines Gauß-Peaks, Höhe 100, exp(-((t-t0)/0.05)²)


def _chrom_file(p, factor=1.0, name="racemic"):
    """Chromeleon-Text mit zwei Gauß-Peaks (Flächen factor : 1) auf einer schrägen Grundlinie."""
    t = np.round(np.arange(0, 10.0001, 0.005), 6)
    y = 2 + 0.3 * t + 100 * factor * np.exp(-((t - 4) / 0.05) ** 2) + 100 * np.exp(-((t - 5) / 0.05) ** 2)
    return _write(p, f"Chromatogram Data Information:\nData Points\t{len(t)}\nDetector\tUV\nChannel\t{name}\n\nChromatogram Data:\n"
                  "Time (min)\tStep (s)\tValue (mAU)\n" + "\n".join(f"{a:.6f}\t0.30\t{b:.6f}" for a, b in zip(t, y)))


def _tga_file(p, step=8.0):
    """NETZSCH-Text: Stufe bei 90 °C, Zersetzung ab 350 °C, 10 K/min."""
    T = np.round(np.arange(30, 500.01, 0.5), 3)
    m = 100 - step / (1 + np.exp(-(T - 90) / 3)) - 60 / (1 + np.exp(-(T - 380) / 12))
    return _write(p, "#EXPORTTYPE:ALL\n#SAMPLE MASS /mg:5.20\n#SEPARATOR:SEMICOLON\n#DECIMAL:POINT\n##Temp./°C;Time/min;Mass/%\n"
                  + "\n".join(f"{a:.3f};{(a - 30) / 10:.4f};{b:.5f}" for a, b in zip(T, m)), "cp1252")


def _dsc_file(p, runs=1, unit="W/g"):
    """TRIOS-Text: Schmelzpeak bei 150 °C (50 J/g, endotherm nach unten), 10 K/min; runs = 2: Heizen, Kühlen, Heizen."""
    up = np.arange(40, 220.01, 0.1)
    T = np.concatenate([up, up[::-1][1:], up[1:]]) if runs == 2 else up
    s = 1.0
    peak = 50.0 / (s * np.sqrt(np.pi) * 6.0)                   # W/g: Fläche in °C · 6 s/K
    y = 0.05 - peak * np.exp(-((T - 150) / s) ** 2) * (1.0 if runs == 1 else np.concatenate([np.ones(len(up)), np.zeros(len(T) - len(up))]))
    t = np.arange(len(T)) * 0.01
    return _write(p, "Filename\tx\n[File Parameters]\nSample Mass\t4.0 mg\n[step]\nRamp\nTime\tTemperature\tHeat Flow (Normalized)\n"
                  f"min\t°C\t{unit}\n" + "\n".join(f"{a:.4f}\t{b:.4f}\t{c:.6f}" for a, b, c in zip(t, T, y)) + "\n")


def _curves(d):
    """Rechenweg ohne Oberfläche: ohne Angabe keine Zahl, mit Angaben die bekannte Zahl."""
    from elucida.core import lab_curves as LC
    f = _chrom_file(d / "chrom_3zu1.txt", 3.0)
    assert LC.detect(f) == "chrom" and LC.detect(_tga_file(d / "tga.txt")) == "thermal" and LC.detect(_write(d / "x.txt", "a;b\n1;2\n")) is None
    e = {"uid": "a", "kind": "chrom", "file": str(f), "label": "a"}
    D = LC.read(e)
    r = LC.evaluate(e, D)
    assert r["res"] is None and not r["rows"] and not LC.methods(e, r)                      # keine Peaks: keine Zahl
    e["peaks"] = [{"id": "p2", "a": 4.7, "b": 5.3}, {"id": "p1", "a": 3.7, "b": 4.3, "name": "R"}]
    r = LC.evaluate(e, D)
    assert r["res"] is None and r["todo"] and "calc_" not in r["todo"][0]                   # Basislinie nie vorbelegt
    e["base"] = "each"
    r = LC.evaluate(e, D)
    assert [x["id"] for x in r["rows"]] == ["p1", "p2"] and abs(r["rows"][0]["percent"] - 75) < 0.01 and r["ee"] is None and r["dr"] is None
    assert abs(r["rows"][1]["area"] / ONE_PEAK - 1) < 1e-3 and not r["todo"]
    e["ee"] = ["p2", "p1"]
    e["dr"] = ["p1", "p2"]
    r = LC.evaluate(e, D)
    assert abs(r["ee"]["ee"] - 50) < 0.02 and r["dr"] is None and len(r["todo"]) == 1        # dr erst mit Empfindlichkeit
    e["response"] = "own"
    assert LC.evaluate(e, D)["dr"] is None
    e["response"] = 1.5
    r = LC.evaluate(e, D)
    assert abs(r["dr"]["ratio"] - 2) < 1e-3
    txt = LC.methods(e, r)
    assert "area%" in txt and "ee = 50.0%" in txt and "dr = 67:33" in txt and "do not represent mass" in txt and "`" not in txt, txt
    e["ee"] = ["p1", "weg"]
    assert LC.evaluate(e, D)["ee"] is None                                                  # Verweis auf entfernten Peak
    arw = _write(d / "w.arw", '"SampleName"\t"Channel"\n"x"\t"A"\n' + "\n".join(f"{a:.3f}\t{b:.4f}" for a, b in zip(np.arange(0, 2, 0.01), np.arange(200))))
    e2 = {"uid": "b", "kind": "chrom", "file": str(arw), "label": "b", "peaks": [{"id": "q", "a": 0.5, "b": 1}], "base": "zero"}
    r = LC.evaluate(e2, LC.read(e2))
    assert r["res"] is None and r["curve"]["asks"] == ["t_unit", "y_unit"] and r["todo"]     # Zeiteinheit fehlt: fragen
    assert LC.evaluate(dict(e2, t_unit="s"), LC.read(e2))["rows"][0]["area"] > 0
    # TGA
    e = {"uid": "t", "kind": "tga", "file": str(d / "tga.txt"), "label": "t", "steps": [{"id": "s", "a": 50, "b": 200, "solvate": "0.5 CH2Cl2"}]}
    D = LC.read(e)
    assert LC.thermal_kinds(D) == ["tga"]
    r = LC.evaluate(e, D, "C20H20")
    assert r["rows"][0]["res"] is None and r["todo"]                                        # Bezugsmasse nie vorbelegt
    e["reference"] = "limit"
    r = LC.evaluate(e, D, "C20H20")
    x = r["rows"][0]
    assert abs(x["res"]["loss"] - 8.0) < 0.02 and abs(x["calc"] - 100 * 42.465 / (260.38 + 42.465)) < 0.02, x
    e["steps"].append({"id": "u", "a": 300, "b": 480, "solvate": ""})
    r = LC.evaluate(e, D, "C20H20")
    txt = LC.methods(e, r)
    assert txt.count("mass loss ") == 4 and "300–480 °C: mass loss" in txt and txt.count("\n\n") == 1 and "calc. for 0.5 CH2Cl2" in txt, txt
    assert LC.evaluate(e, D, "")["rows"][0]["calc"] is None                                 # ohne Formel kein Vergleich
    # DSC: Einheiten, Richtung, Abschnitt
    e = {"uid": "d", "kind": "dsc", "file": str(_dsc_file(d / "dsc.txt")), "label": "d", "peaks": [{"id": "p", "a": 140, "b": 160}]}
    D = LC.read(e)
    r = LC.evaluate(e, D)
    assert not r["rows"] and r["todo"]                                                      # Richtung nie geraten
    e["exo"] = "up"
    r = LC.evaluate(e, D, "", 200.0)
    a = r["rows"][0]["area"]
    assert abs(a["dh"] - 50) < 0.1 and a["endo"] and abs(a["dH_kJ_mol"] - 10) < 0.02 and r["rows"][0]["onset"] is None
    e["exo"] = "down"
    assert abs(LC.evaluate(e, D)["rows"][0]["area"]["dh"] + 50) < 0.1
    e["exo"], e["peaks"][0]["base"] = "up", [100, 140]
    r = LC.evaluate(e, D, "", 200.0)
    assert 147 < r["rows"][0]["onset"]["T_onset"] < 149.5
    txt = LC.methods(e, r, 200.0)
    assert "endothermic" in txt and "M = 200.00 g mol-1" in txt and "T_onset = " in txt and "`M`" in LC.methods(e, r, 200.0, marked=True), txt
    mg = LC.evaluate(e, LC.read(dict(e, file=str(_dsc_file(d / "dsc_mwg.txt", unit="mW/mg")))))
    assert abs(mg["rows"][0]["area"]["dh"] - 50) < 0.1
    two = dict(e, file=str(_dsc_file(d / "dsc2.txt", 2)), peaks=[{"id": "p", "a": 140, "b": 160}])
    D2 = LC.read(two)
    r = LC.evaluate(two, D2)
    assert len(r["curve"]["runs"]) == 3 and not r["rows"] and r["todo"]                      # drei Läufe: Abschnitt wählen
    assert abs(LC.evaluate(dict(two, piece=0), D2)["rows"][0]["area"]["dh"] - 50) < 0.1
    volt = {"source": "", "curves": [{"label": "", "segment": None, "q": {"T": {"v": np.arange(50.0), "unit": "°C", "head": ""},
                                                                          "hf": {"v": np.arange(50.0), "unit": "µV", "head": ""}}}],
            "sample_mass": "", "exo": "", "warnings": []}
    assert not LC.evaluate(e, volt)["rows"] and LC.evaluate(e, volt)["todo"]
    assert LC.sample_mg("4,20 mg") == 4.2 and LC.sample_mg("1,234 mg") is None and LC.sample_mg("0.0052 g") == 5.2
    json.dumps([e, e2, two])
    # freie Textdateien: Art aus den Köpfen, Spalten nur nach Wahl
    f = _write(d / "gc frei.csv", "time;signal\n" + "\n".join(f"{k * 0.1:.1f};{(k - 30) ** 2}".replace(".", ",") for k in range(60)))
    assert LC.detect(f) is None and LC.free_kind(f) == "chrom"
    cols = LC.column_args("chrom", {"columns": {"t": 0, "y": 1}, "units": {"t": "min", "y": "a.u."}, "table": None, "dec": None})
    r = LC.evaluate({"uid": "f", "kind": "chrom", "file": str(f), "cols": json.loads(json.dumps(cols))}, LC.read({"kind": "chrom", "file": str(f), "cols": cols}))
    assert r["curve"]["t_unit"] == "min" and r["curve"]["asks"] == [] and len(r["curve"]["t"]) == 60
    f = _write(d / "tg frei.txt", "Temperature (°C)\tMass (mg)\n" + "\n".join(f"{30 + k}\t{5 - 0.01 * k:.3f}" for k in range(60)))
    assert LC.free_kind(f) == "thermal" and LC.free_kind(_write(d / "ab.txt", "a;b\n1;2\n3;4\n")) is None
    cols = LC.column_args("thermal", {"columns": {"T": 0, "mass": 1}, "units": {"T": "°C", "mass": "mg"}, "table": None, "dec": None})
    e = {"uid": "g", "kind": "tga", "file": str(f), "cols": cols, "reference": "limit", "steps": [{"id": "1", "a": 40, "b": 60}]}
    assert abs(LC.evaluate(e, LC.read(e))["rows"][0]["res"]["loss"] - 100 * 0.2 / 4.9) < 1e-6


# ---------------------------------------------------------------------------- mit Fenster
def _pump(sec=0.3):
    from elucida.selftest_removal import pump
    pump(sec)


def _open(w, d, name):
    """Leere Verbindung mit Formel, neue Oberfläche."""
    import shutil
    from elucida.app import publication as PUB
    pub = d / f"pub_{name}"
    shutil.rmtree(pub, ignore_errors=True)
    pub.mkdir(parents=True)
    PUB.create(pub)
    w.close_project()
    assert w.open_publication(pub) and w.new_compound_in_publication(name)
    w.set_compound({"name": name, "formula": "C20H20", "mw": 260.38})
    w.build_ui()                                             # Tabs mit der neuen Oberfläche
    _pump()
    return Path(w.project_dir)


def _pick(sel, data):
    """Auswahl wie mit der Maus: Eintrag muss es geben."""
    i = next(i for i in range(sel.count()) if sel.itemData(i) == data)
    sel.setCurrentIndex(i)
    sel._push(i)


def _select(t, data):
    """Auswahl einer Karte, die `data` anbietet (HplcPanel.pick_field)."""
    return next(s for s in t._picks if hasattr(s, "itemData") and any(s.itemData(i) == data for i in range(s.count())))


def _clear_of(F, ann):
    """Label liegt in der Achse, mit Abstand zum Rand, und auf keiner Kurve oder Hilfslinie."""
    F.fig.canvas.draw()
    b, ax = ann.get_window_extent(F.fig.canvas.get_renderer()), F.ax
    assert ax.bbox.x0 < b.x0 and b.x1 < ax.bbox.x1 and ax.bbox.y0 + 2 < b.y0 and b.y1 < ax.bbox.y1 - 2, (ann.get_text(), b, ax.bbox)
    for ln in ax.lines:
        if len(ln.get_xdata()) < 2:
            continue
        p = ax.transData.transform(np.column_stack([np.asarray(v, float) for v in ln.get_data()]))
        p = np.vstack([np.linspace(u, v, 200) for u, v in zip(p[:-1], p[1:])]) if len(p) < 50 else p
        assert not ((p[:, 0] > b.x0) & (p[:, 0] < b.x1) & (p[:, 1] > b.y0) & (p[:, 1] < b.y1)).any(), (ann.get_text(), "auf einer Linie")


def _dialog(path, kind, picks):
    """Spaltenwahl wie ask_columns, ohne exec: nichts vorgewählt, erst mit allen Angaben geht „Übernehmen“. -> Argumente für read_columns"""
    from elucida.app import column_dialog as CD
    from elucida.app.i18n import T
    from elucida.core import lab_curves as LC
    mod = LC.MODULE[kind]
    dlg = CD.ColumnDialog(None, path, [CD.Quantity(k, T(x), u) for k, x, u in LC.COLUMNS[kind]], mod.inspect,
                          lambda c: mod.read_columns(path, **LC.column_args(kind, c)), LC.NEED[kind], "Grund")
    assert not dlg.ok.isEnabled() and dlg.choice()["columns"] == {}, dlg.choice()
    dlg.take_proposal()
    for k, (col, unit) in picks.items():
        dlg.col[k].show_data(col)
        dlg._col_picked(k)
        if dlg.unit[k].currentData() is None:
            assert not dlg.ok.isEnabled(), dlg.missing()       # Einheit fehlt noch
            dlg.unit[k].show_data(unit)
            dlg.sync()
    assert dlg.ok.isEnabled(), dlg.missing()
    dlg.accept()
    assert dlg.result() == 1 and not dlg.error, dlg.error
    out = LC.column_args(kind, dlg.choice())
    dlg.deleteLater()
    return out


def _tab_chrom(w, d, errors):
    from elucida.app.i18n import T
    from elucida.selftest_removal import round_trip
    pdir = _open(w, d, "K1")
    w.show_tab("hplc")
    _pump()
    t = w.hplc_tab
    assert type(t).__name__ == "HplcPanel" and t.is_empty() and t.F is None
    from elucida.app.i18n import get_lang                       # Leiste bei 1200 Punkten: auch ohne Struktur, längster erster Tab
    lang, size, comp = get_lang(), w.size(), dict(w.compound)
    for la in ("en", "de"):
        w.switch_lang(la)
        w.set_compound({"name": "K1"})
        w.resize(1200, 800)
        _pump()
        need = w.nav_scroll.widget().sizeHint().width()
        assert T("compound_tab_empty") in w.nav_buttons[0].text() and (need <= 1200 or sys.platform != "win32"), (la, need, w.nav_scroll._tight)
    w.set_compound(comp)
    w.switch_lang(lang)
    w.resize(size)
    _pump()
    w.show_tab("hplc")
    t = w.hplc_tab
    f = _chrom_file(d / "racemat ä.txt", 3.0)
    before = f.read_bytes()
    e, = t.load_files([str(f)])
    _pump(0.6)
    assert t.F is not None and t.pview["open"] == "peaks" and not e.get("peaks") and not e.get("base"), t.pview
    assert Path(e["file"]).resolve().is_relative_to(pdir.resolve() / "data" / "hplc") and f.read_bytes() == before
    assert t.tbl_peaks.rowCount() == 0 and t.kpis() == [] and t.methods_text() == ""
    t.pick_span("peaks", t.list_peaks.add)                  # aufziehen, auch von rechts nach links
    t._span_pick[1](4.3, 3.7)
    _pump(0.5)
    t.list_peaks.new()                                      # und eintippen: gilt erst mit beiden Grenzen
    n = t.list_peaks.rows[-1].nums
    n[0].setValue(4.7)
    _pump(0.5)
    assert len(t.current_entry()["peaks"]) == 1
    n[1].setValue(5.3)
    _pump(0.6)
    ps = t.current_entry()["peaks"]
    assert [(p["a"], p["b"]) for p in ps] == [(3.7, 4.3), (4.7, 5.3)] and t.tbl_peaks.rowCount() == 0 and T("calc_base_kind") in t.todo_note()
    base = _select(t, "common")
    assert base.currentData() is None
    _pick(base, "each")
    _pump(0.6)
    assert t.tbl_peaks.rowCount() == 2 and t.tbl_peaks.item(0, 7).text() == "75.0" and not t.todo_note()
    assert [a.get_text() for a in t.F.ann_items.values()] == ["4.00", "5.00"], [a.get_text() for a in t.F.ann_items.values()]
    assert len(t.F.cfg["fills"]) == 2 and t.tbl_ratio.rowCount() == 0
    ed = t.list_peaks.rows[0].ed                            # Name eines Peaks: eintippen, bleibt, wieder leeren
    ed.setText("Product")
    ed._push()
    _pump(0.5)
    assert t.current_entry()["peaks"][0]["name"] == "Product" == t.list_peaks.rows[0].ed.text()
    ed.setText("")
    ed._push()
    _pump(0.5)
    assert not t.current_entry()["peaks"][0].get("name")
    for k in (0, 1):
        s = t.pairs["ee"][0][k]
        assert s.currentData() is None                       # zwei Peaks, trotzdem nichts vorgewählt
        _pick(s, ps[k]["id"])
        _pump(0.5)
    assert t.kpis()[0] == ("ee", "50.0 %") and t.tbl_ratio.rowCount() == 1, t.kpis()
    for k in (0, 1):
        _pick(t.pairs["dr"][0][k], ps[k]["id"])
        _pump(0.5)
    assert t.tbl_ratio.rowCount() == 1 and T("calc_dr_response") in t.todo_note()
    _pick(t.sel_resp, "equal")
    _pump(0.6)
    assert t.tbl_ratio.rowCount() == 2 and "assuming equal detector response" in t.methods_text()
    assert "Chromatogram of <b>K1</b>" in t.si_caption("K1")
    from elucida.tabs.hplc import cond_html                 # Säulennamen sind weder Formel noch Hochzahl
    assert cond_html("IA-3, C18, MeCN/H2O 80:20, 1 mL min-1") == "IA-3, C18, MeCN/H<sub>2</sub>O 80:20, 1 mL min<sup>-1</sup>"
    snap = json.dumps(t.st, sort_keys=True)
    t.drop_span("peaks", ps[0]["id"])                       # Peak weg: ee und dr auch
    _pump(0.6)
    assert "ee" not in t.current_entry() and "dr" not in t.current_entry() and len(t.current_entry()["peaks"]) == 1
    w.undo()
    _pump(0.6)
    t = w.hplc_tab
    assert json.dumps(t.st, sort_keys=True) == snap and t.tbl_ratio.rowCount() == 2
    e2, = t.load_files([str(_chrom_file(d / "ee.txt", 9.0, "chiral"))])
    _pump(0.6)
    assert t.current_entry()["uid"] == e2["uid"] and len(t.chips.chips) == 2 and t.tbl_peaks.rowCount() == 2      # Tabelle: alle Messungen
    t.set_range("x", (3.0, 6.0))                            # eigene Achse gilt je Messung
    _pump(0.6)
    assert tuple(t.F.ax.get_xlim()) == (3.0, 6.0)
    t.pick_item(0)
    _pump(0.6)
    assert t.F.ax.get_xlim()[1] > 9 and t.shown_range("x")[2] is False
    round_trip(w, "chromatogram", lambda: w.hplc_tab.remove_item(1), [e2["file"]])
    w.save_project()
    st = json.loads(json.dumps(w.hplc_state))
    w.open_project(pdir)
    _pump(0.6)
    t = w.hplc_tab
    assert t.st["entries"][0]["peaks"] == st["entries"][0]["peaks"] and Path(t.entries()[0]["file"]).exists()
    assert t.load_files([str(_write(d / "frei.txt", "a;b\n1;2\n"))]) == [] and errors and "frei.txt" in errors.pop()
    # freie Textdateien über die Spaltenwahl
    f = _write(d / "gc.csv", "time;signal\n" + "\n".join(f"{k * 0.1:.1f};{(k - 30) ** 2}".replace(".", ",") for k in range(60)))
    cols = _dialog(f, "chrom", {"t": (0, "min"), "y": (1, "a.u.")})
    g = _write(d / "tg.txt", "Temperature (°C)\tMass (mg)\n" + "\n".join(f"{30 + k}\t{5 - 0.01 * k:.3f}" for k in range(60)))
    cols2 = _dialog(g, "thermal", {"T": (0, "°C"), "mass": (1, "mg")})
    got = {str(f): ("chrom", cols), str(g): ("thermal", cols2)}
    t.ask_columns = lambda p, memo=None: got[p]
    new = t.load_files([str(f), str(g)])
    del t.ask_columns
    _pump(0.6)
    assert [e["kind"] for e in new] == ["chrom", "tga"] and t.F is not None and t.F.cfg["xlabel"] == "retention time [min]", new
    assert not errors, errors


def _tab_with(w, d, errors):
    """Racemat über der Probe: gestapelt, übereinander, normiert; Zahlen bleiben die der einzelnen Messung."""
    from elucida.app import demo_lab as DEMO
    from elucida.app.i18n import T
    from elucida.selftest_removal import round_trip
    from elucida.si import items as ITEMS
    from elucida.tabs import base as TABS
    _open(w, d, "K7")
    w.show_tab("hplc")
    _pump()
    t = w.hplc_tab
    table = lambda tb: [[tb.item(r, c).text() for c in range(tb.columnCount())] for r in range(tb.rowCount())]      # noqa: E731
    a, b = t.load_files([str(DEMO.make_chromatogram(d / f"{n}.txt", [(4.0, h1, 0.06), (5.5, h2, 0.07)])) for n, h1, h2 in
                         (("Probe", 20.0, 380.0), ("Racemat", 700.0, 640.0))])
    for e in (a, b):
        e.update(base="each", peaks=[{"id": "p1", "a": 3.7, "b": 4.35}, {"id": "p2", "a": 5.15, "b": 6.0}], ee=["p1", "p2"])
    t.render()
    _pump(0.6)
    assert t.topic_has("with") and len(t.F.curves) == 1 and t.F.legend is None and len(t.figure_items()) == 2
    nums, ylim = table(t.tbl_peaks) + table(t.tbl_ratio), t.F.ax.get_ylim()
    assert [r[4] for r in table(t.tbl_peaks)] == ["3.70\u20134.35", "5.15\u20136.00"] * 2                   # gleiche Nachkommastellen
    assert t.tbl_peaks.horizontalHeaderItem(4).text() == T("lab_col_range") + " [min]"
    t.show_topic("with")
    assert [r.box.isChecked() for r in t.list_with.rows] == [False]                                          # nichts vorgewählt
    t.list_with.rows[0].box.click()
    _pump(0.6)
    top, low = t.F.curves                                                                                     # Reihenfolge wie im Bild
    assert (low["uid"], top["uid"]) == (a["uid"], b["uid"]) and low["color"].lower() != top["color"].lower()
    high = max(np.ptp(low["val"]), np.ptp(top["val"]))
    assert abs(top["y"].min() - low["y"].max() - 0.2 * high) < 1e-6 * high and np.allclose(low["y"], low["val"])     # Versatz 20 %
    assert t.F.cfg["y_axis"] == "no_numbers" and [x.get_text() for x in t.F.legend.get_texts()] == ["Racemat", "Probe"]
    assert table(t.tbl_peaks) + table(t.tbl_ratio) == nums                                                    # Zahlen nur aus der eigenen Messung
    assert len(t.F.ann_items) == 4 and len(t.F.cfg["fills"]) == 4
    for x in t.F.ann_items.values():
        _clear_of(t.F, x)
    assert "from bottom to top: Probe, Racemat" in t.si_caption("K7") and "offset vertically" in t.si_caption("K7") and "divided" not in t.methods_text()
    t.num_gap.set_value(-50.0)
    t.num_gap.edited.emit(-50.0)
    _pump(0.6)
    top, low = t.F.curves
    assert abs(top["y"].min() - low["y"].max() + 0.5 * high) < 1e-6 * high
    _pick(t.sel_place, "over")
    _pump(0.6)
    low, top = t.F.curves
    assert np.allclose(top["y"], top["val"]) and t.F.cfg.get("y_axis", "numbers") != "no_numbers" and not t.row_gap.isVisibleTo(t.topics["with"])
    # Normieren: nur sichtbar geschaltet, nur im Bild, steht im Methodentext; CSV behält die Werte der Datei
    t.sw_norm.click()
    _pump(0.6)
    low, top = t.F.curves
    assert t.normed(t.current_entry())
    assert abs(low["y"].max() - 1) < 1e-9 and abs(top["y"].max() - 1) < 1e-9 and t.F.cfg["ylabel"] == "normalized absorbance"
    txt = t.methods_text()
    assert txt.count("were each divided by their highest signal.") == 1 and "Probe and Racemat" in txt and "divided by its highest signal" in t.si_caption("K7")
    assert table(t.tbl_peaks) + table(t.tbl_ratio) == nums
    p = TABS.write_curves_csv(d / "kurven.csv", t.F.curves, t.F.cfg["xlabel"], t.F.cfg["ylabel"])
    head, first = Path(p or d / "kurven.csv").read_text(encoding="utf-8-sig").splitlines()[:2]
    assert "normalized" not in head and "absorbance [mAU]" in head and abs(float(first.split(",")[1]) - low["val"][0]) < 1e-6, head
    t.set_range("x", (3.0, 5.0))                            # höchster Wert im gezeigten Bereich
    _pump(0.6)
    assert "between 3 and 5 min" in t.methods_text() and "between 3 and 5 min" in t.si_caption("K7") and abs(t._top(a, low["x"], t.F.curves[0]["y"]) - 1) < 1e-6
    # SI: eine Abbildung mit festem Verweis, die zweite Messung hat keine eigene
    ref = f"hplc:fig/{a['uid']}"
    known = [i.ref for i in ITEMS.items_from_state(w.get_state()) if i.ref.startswith(("hplc", "methods"))]
    got = {i.ref: i for i in ITEMS.items(w, {"hplc", "methods"})}
    assert known == [ref, "methods:hplc"] and set(got) == set(known), (known, list(got))
    assert got[ref].place == got["methods:hplc"].place == "hplc" and [x[0] for x in got[ref].blocks] == ["image", "figcap"]
    t.pick_item(1)
    _pump(0.6)
    assert len(t.F.curves) == 1 and T("lab_with_host", name="Probe") == t._host_note()
    t.pick_item(0)
    _pump(0.6)
    # andere Zeiteinheit: umgerechnet; andere Signaleinheit: nur normiert, sonst mit Grund abgelehnt
    f = _write(d / "gc s.csv", "time;signal\n" + "\n".join(f"{6 * k};{(50 if 40 < k < 45 else 1)}" for k in range(120)))
    c, = t.load_curve(str(f), "chrom", {"t": 0, "y": 1, "t_unit": "s", "y_unit": "mV", "table": None, "dec": None})
    t.set_with(a, [b["uid"], c["uid"]])
    t.render()
    _pump(0.6)
    x = next(q for q in t.F.curves if q["uid"] == c["uid"])["x"]
    assert abs(x[1] - 0.1) < 1e-9 and not t._with_note()
    t.sw_norm.click()
    _pump(0.6)
    for _ in range(50):                                      # langsame Macs in CI
        if t.F is not None and len(t.F.curves) == 2:
            break
        _pump(0.2)
    assert len(t.F.curves) == 2 and T("lab_with_yunit") in t._with_note(), (len(t.F.curves), t.current_entry().get("norm"), t._with_note())
    skipped, real = [], type(w).skip_part
    type(w).skip_part = lambda self, ex, **k: skipped.append(str(ex))
    try:
        assert len(t.si_figure(d, "K7")) == 2 and any("gc s" in s for s in skipped), skipped                 # abgelehnt: der Export nennt es
    finally:
        type(w).skip_part = real
    k = [e["uid"] for e in t.entries()].index(b["uid"])
    round_trip(w, "overlaid chromatogram", lambda: w.hplc_tab.remove_item(k), [b["file"]])
    t = w.hplc_tab
    t.remove_item(k)
    _pump(0.6)
    assert t.entries()[0]["with"] == [c["uid"]]
    # TGA ebenso; DSC mit anderer exothermer Richtung nicht
    g = t.load_files([str(DEMO.make_tga(d / "tg a.txt", 0.7)), str(DEMO.make_tga(d / "tg b.txt", 6.0))])
    for e in g:
        e.update(reference="limit", steps=[{"id": "s", "a": 35.0, "b": 150.0}])
    t.set_with(g[0], [g[1]["uid"]])
    t.render()
    _pump(0.6)
    assert len(t.F.curves) == 2 and t.F.cfg["y_axis"] == "no_numbers" and len(t.F.ann_items) == 2 and "Thermogravimetric analysis of" in t.si_caption("K7")
    g = t.load_files([str(DEMO.make_dsc(d / "ds a.txt", 120.0, 90.0)), str(DEMO.make_dsc(d / "ds b.txt", 122.0, 80.0))])
    g[0].update(exo="up")
    g[1].update(exo="down")
    t.set_with(g[0], [g[1]["uid"]])
    t.render()
    _pump(0.6)
    assert len(t.F.curves) == 1 and T("lab_with_axis") in t._with_note()
    g[1]["exo"] = "up"
    t.render()
    _pump(0.6)
    assert len(t.F.curves) == 2 and not t._with_note()
    # An/Aus je Abbildung ueber die Karten im Tab Export
    from elucida.app import si_doc as SIDOC
    refs = [i.ref for i in ITEMS.items_from_state(w.get_state()) if i.ref.startswith("hplc:")]
    assert len(refs) == 3 and all(ITEMS.has_switch(w.get_state(), x) and ITEMS.is_on(w.get_state(), x) for x in refs), refs
    SIDOC.set_on(w, [refs[1]], False)
    _pump(0.4)
    assert [i.ref for i in ITEMS.items(w, {"hplc"})] == [refs[0], refs[2]], refs
    assert not errors, errors


def _report_png(d):
    """Bild aus einem PDF-Bericht: Druckgröße stimmt, mindestens 600 dpi, die Bildpunkte bleiben unverändert."""
    from PIL import Image
    from elucida.app import demo as DEMO
    from elucida.formats import ms_report as MSR
    pdf = DEMO.make_ms_pdf(d / "bericht_ms.pdf", "C20H20")
    im = MSR.read_ms_pdf(pdf)["images"][0]
    with Image.open(MSR.pdf_image_png(pdf, im["xref"], d / "roh.png")) as a, Image.open(MSR.pdf_image_png(pdf, im["xref"], d / "druck.png", 16.0)) as b:
        k = b.width // a.width
        assert b.info["dpi"][0] >= 599.9 and abs(b.width / b.info["dpi"][0] * 2.54 - 16.0) < 0.01 and b.size == (a.width * k, a.height * k)
        assert np.array_equal(np.asarray(b)[::k, ::k], np.asarray(a)) and np.array_equal(np.asarray(b)[k - 1::k, k - 1::k], np.asarray(a))


def _tab_thermal(w, d, errors):
    from elucida.app.i18n import T
    _open(w, d, "K2")
    w.show_tab("hplc")
    _pump()
    t = w.hplc_tab
    e, = t.load_files([str(_tga_file(d / "tga2.txt"))])
    _pump(0.6)
    assert e["kind"] == "tga" and t.pview["open"] == "steps" and Path(e["file"]).parent.name == "thermal"
    t.list_steps.add(50, 200)
    _pump(0.6)
    assert t.tbl_tga.rowCount() == 0 and T("calc_mass_reference") in t.todo_note()
    _pick(_select(t, "limit"), "limit")
    row_ = t.list_steps.rows[0]
    row_.ed.setText("0.5 CH2Cl2")
    row_.ed._push()
    _pump(0.6)
    row = [t.tbl_tga.item(0, c).text() for c in range(1, 7)]
    assert row == ["50", "200", "8.00", "0.5 CH₂Cl₂", "14.02", "\u22126.02"], row
    assert "14.02" in row_.calc.text() and len(t.F.ann_items) == 1
    _clear_of(t.F, t.F.ann_items["label_st_" + t.current_entry()["steps"][0]["id"]])
    row_.nums[1].setValue(40)                               # verkehrte Grenzen: nicht übernommen, Feld markiert
    assert t.current_entry()["steps"][0]["b"] == 200 and row_.nums[1].bad
    # DSC mit drei Läufen
    e, = t.load_files([str(_dsc_file(d / "dsc3.txt", 2))])
    _pump(0.6)
    assert t.pview["open"] == "item" and T("lab_ask_piece") in t.todo_note() and len(t.result_now()["curve"]["runs"]) == 3
    t.put(exo="up")
    t.list_heat.add(140, 160)
    _pump(0.6)
    assert t.tbl_dsc.rowCount() == 0 and t.todo_note()       # Abschnitt fehlt
    t.show_topic("item")
    assert t.row_piece.isVisibleTo(t.topics["item"]) and t.sel_piece.count() == 4
    _pick(t.sel_piece, 0)
    _pump(0.6)
    t._set_base(t.current_entry()["peaks"][0]["id"], 140, 100)
    _pump(0.6)
    assert t.current_entry()["peaks"][0]["base"] == [100, 140] and t.tbl_dsc.rowCount() == 1
    assert t.tbl_dsc.item(0, 5).text() == "50.0" and t.tbl_dsc.item(0, 6).text() == "13.0" and t.tbl_dsc.item(0, 3).text().startswith("14")
    assert "exothermic signals point up" in t.si_caption("K2")
    _clear_of(t.F, next(iter(t.F.ann_items.values())))
    # Einheiten fehlen (Pyris): Karte der Messung fragt, vorher keine Zahl
    rows = "\n".join(f"\t{k}\t{5 - 0.4 * (a > 200):.4f}\t0\t0\t{a:.2f}\t{a:.2f}" for k, a in enumerate(np.linspace(30, 600, 60)))
    e, = t.load_files([str(_write(d / "pyris3.txt", "Filename:\tx\nSample Weight:\t5.000 mg\nTotal Points in Run:\t60\n1) TGA Scan\n\tTime\tUnsubtracted"
                                  "\tBaseline\tCalc\tProgram\tSample\n\t\tWeight\tWeight\tWeight\tTemperature\tTemperature\n" + rows + "\n"))])
    _pump(0.6)
    assert t.pview["open"] == "item" and t.unit_rows["T"][0].isVisibleTo(t.topics["item"]) and T("lab_ask_units") in t.todo_note()
    t.put(reference="limit")
    t.list_steps.add(100, 300)
    _pump(0.6)
    assert t.tbl_tga.rowCount() == 1
    for q, u in (("T", "°C"), ("mass", "mg"), ("t", "min")):
        _pick(t.unit_rows[q][1], u)
        _pump(0.5)
    assert t.tbl_tga.rowCount() == 2 and t.tbl_tga.item(1, 3).text() == "8.00"
    assert not errors, errors


def _tab_reports(w, d, errors):
    from elucida.app.i18n import T
    from elucida.core import ocr as OCR
    from elucida.selftest_removal import round_trip
    from elucida.tabs import report_pick as RP
    _open(w, d, "K3")
    t = w.hplc_tab
    w.show_tab("hplc")
    f = _pdf(d / "bericht.pdf", _grid(60, 80, [0, 60, 140, 240, 340], [
        ["Nr.", "Ret.Zeit", "Fläche", "Höhe", "Fläche %"], ["1", "3,21", "10,5", "1,2", "25,0"], ["2", "5,43", "1.234", "3,6", "75,0"]]))
    e, = t.load_files([str(f)])
    _pump(0.6)
    assert e["kind"] == "report" and t.F is None and t.pview["open"] == "rows" and len(t._cands) == 2 and e["rows"] == []
    rows = t.list_rows.rows
    assert not any(r.box.isChecked() for r in rows) and all(not r.pic.pixmap().isNull() for r in rows) and t.tbl_peaks.rowCount() == 0
    rows[0].box.click()
    _pump(0.6)
    assert t.tbl_peaks.rowCount() == 1 and t.current_entry()["rows"][0]["t_R"] == 3.21 and t.current_entry()["rows"][0]["percent"] == 25.0
    rows[1].box.click()
    _pump(0.6)
    r = t.current_entry()["rows"][1]
    assert "area" not in r and r["percent"] == 75.0          # „1.234“ neben Dezimalkommas: keine Fläche, bis eine Lesart gewählt ist
    _pick(rows[1].sels["area"][1], 1234.0)
    _pump(0.6)
    assert t.current_entry()["rows"][1]["area"] == 1234.0
    assert t.methods_text() == "" and T("lab_ask_tunit") in t.todo_note()      # „Ret.Zeit“ ohne Einheit: nicht „min“ raten
    t.put(t_unit="min")
    _pump(0.6)
    assert not t.todo_note() and t.tbl_peaks.horizontalHeaderItem(3).text() == "t_R [min]"
    assert "taken from the report" in t.methods_text() and t.si_caption("K3") == ""
    rows[0].box.click()
    _pump(0.6)
    assert [x["id"] for x in t.current_entry()["rows"]] == ["0.1"]
    # Elementaranalyse
    f = _pdf(d / "ea bericht.pdf", _grid(60, 110, [0, 90, 170, 250], [
        ["", "C [%]", "H [%]", "N [%]"], ["berechnet", "92,26", "7,74", "0,10"], ["gefunden 1", "92,10", "7,81", "0,05"], ["gefunden 2", "92,31", "7,70", "0,06"]]))
    ir = w.irms_tab
    w.show_tab("irms")
    ir.load_ea_doc(str(f))
    _pump(0.6)
    ir.show_topic("ea")
    _pump(0.3)
    assert ir.st["ea_doc"] and not ir.st["ea_found"] and [c["value"] for c in ir._ea_cands] == ["92.10", "7.81", "0.05", "92.31", "7.70", "0.06"]
    assert ir._ea_hidden == 3 and not any(r.box.isChecked() for r in ir.list_ea.rows)
    assert ir.take_ea("ea_found") is False and not ir.st["ea_found"]
    for k in (0, 1, 3):
        ir.list_ea.rows[k].box.click()
    ir.take_ea("ea_found")                                  # C zweimal angekreuzt
    assert errors and "C" in errors.pop() and not ir.st["ea_found"]
    ir.list_ea.rows[3].box.click()
    assert ir.take_ea("ea_found") is True
    _pump(0.6)
    assert ir.st["ea_found"] == {"C": "92.10", "H": "7.81"} and "ea bericht" in ir._ea_origin(), ir.st["ea_found"]
    ir.ea_found_ed["C"].setText("92.2")
    ir.ea_found_ed["C"].editingFinished.emit()
    _pump(0.6)
    assert ir._ea_origin().endswith("H")                    # von Hand geändert: nicht mehr aus dem Bericht
    round_trip(w, "EA report", lambda: w.irms_tab.remove_data("ea_doc"), [w.irms_state["ea_doc"]])
    round_trip(w, "HPLC report", lambda: w.hplc_tab.remove_item(0), [w.hplc_state["entries"][0]["file"]])
    ir = w.irms_tab
    assert ir.remove_data("ea_doc")
    _pump(0.6)
    ir = w.irms_tab
    assert not w.irms_state.get("ea_doc") and w.irms_state["ea_found"]["H"] == "7.81"
    # Texterkennung: das Ergebnis kommt im Hintergrund, der Tab wird neu gezeichnet
    real_run, real_av = OCR.run, OCR.available
    words = OCR.text_items(str(f))
    OCR.run = lambda p: {"items": words}
    try:
        from PIL import Image
        Image.fromarray(OCR.page_images(f)[0]).save(d / "scan.png")
        ir.load_ea_doc(str(d / "scan.png"))
        for _ in range(60):
            _pump(0.1)
            if ir._ea_cands:
                break
        assert ir._ea_cands and RP.state_text(ir._ea_state) == "", ir._ea_state
        ir.remove_data("ea_doc")
        _pump(0.5)
    finally:
        OCR.run, OCR.available = real_run, real_av
    assert not errors, errors


def _tab_ir(w, d, errors):
    from elucida.app.i18n import T
    _open(w, d, "K4")
    w.show_tab("irms")
    _pump()
    t = w.irms_tab
    y = [int(v) for v in np.round(900 - 600 * np.exp(-((np.arange(1700) - 800) / 8.0) ** 2))]
    two = ("##TITLE=beide\n##JCAMP-DX=4.24\n##DATA TYPE=LINK\n##BLOCKS=2\n" + _jdx(y, "dif", title="eins")
           + _jdx([1000 - v for v in y], "sqz", unit="ABSORBANCE", title="zwei") + "##END=\n")
    t.load_ir_files([str(_write(d / "zwei.jdx", two))])
    _pump(0.6)
    assert t.st["ir_file"] and t.spectrum() is None and t.F is None and t._ir_ask_text() == T("irx_ask_block")
    t.pick_slot("ir")
    _row, sel = t._ir_asks["block"]
    assert [sel.itemText(i) for i in range(sel.count())][1:] == ["eins", "zwei"] and sel.currentData() is None
    _pick(sel, 1)
    _pump(0.6)
    assert t.spectrum()["kind"] == "A" and t.F is not None
    _pick(sel, 0)
    _pump(0.6)
    assert t.spectrum()["kind"] == "T" and t.spectrum()["scaled"] and t.peaks() and abs(t.peaks()[0]["wn"] - 2400) < 3
    rows = "\n".join(f"{4000 - 2 * i};{v / 10}" for i, v in enumerate(y))
    t.load_ir_files([str(_write(d / "ohne kopf.csv", rows))])
    _pump(0.6)
    assert t.spectrum() is None and "ir_opts" not in t.st and t._ir_ask_text() == T("irx_ask_kind")
    _pick(t._ir_asks["kind"][1], "T")
    _pump(0.6)
    assert t.spectrum()["kind"] == "T" and not t.spectrum()["scaled"] and t.F is not None
    old = t.st["ir_file"]
    t.load_ir_files([str(_write(d / "nmr.dx", "##TITLE=x\n##DATA TYPE=NMR SPECTRUM\n##NTUPLES=NMR SPECTRUM\n##END=\n"))])
    assert errors and errors.pop().count("nmr.dx") == 1 and t.st["ir_file"] == old
    t.clear_ir()
    _pump(0.6)
    assert "ir_opts" not in w.irms_state and not w.irms_state["ir_file"]
    assert not errors, errors


def _tab_mzml(w, d, errors):
    from elucida.tabs import ir_ea as IRMS
    _open(w, d, "K5")
    w.show_tab("hrms")
    _pump()
    t = w.hrms_tab
    m = IRMS.ion("C20H20", "M+H")[2]
    scans = [dict(rt=0.1 * k, mz=[100.0, m + 0.0003, m + 1.0037], y=[50.0, 1e4 * np.exp(-((k - 10) / 3) ** 2) + 1, 2e3 * np.exp(-((k - 10) / 3) ** 2) + 1],
                  pol="+", kind="centroid", size=64, zip=True) for k in range(20)]
    t.load_raw(str(_write(d / "messung.mzML", _mzml(scans))))
    _pump(0.8)
    assert t.ms_raw() is not None and len(t.ms_raw()["spectra"]) == 20 and abs(t._lc["mz"] - m - 0.0003) < 1e-4 and t.F is not None
    t.open_file("raw")
    assert "20" in t.scans_note() and t.set_scans("8-13")
    _pump(0.8)
    assert len(t.ms_raw()["spectra"]) == 6 and t.st["ms_scans"] == "8-13"
    for bad in ("0-3", "5-2", "18-40", "x"):
        assert not t.set_scans(bad) and errors.pop() and t.st["ms_scans"] == "8-13"
    assert t.set_scans("") and "ms_scans" not in t.st
    t.load_raw(str(_write(d / "profil.mzML", _mzml([dict(s, kind="profile") for s in scans]))))
    assert errors and "profil.mzML" in errors.pop() and Path(t.st["ms_raw"]).name == "messung.mzML"
    assert not errors, errors


def _tab_out(w, d, errors):
    from elucida.app import exporting as EX
    from elucida.app.i18n import T
    pdir = _open(w, d, "K6")
    w.show_tab("cv")
    _pump()
    y = [int(v) for v in np.round(900 - 600 * np.exp(-((np.arange(1700) - 800) / 8.0) ** 2))]
    w.load_dropped([str(_chrom_file(d / "a.txt", 3.0)), str(_tga_file(d / "b.txt")), str(_dsc_file(d / "c.txt")),
                    str(_write(d / "ir.jdx", _jdx(y, "sqz")))])
    _pump(0.6)
    assert [e["kind"] for e in w.hplc_state["entries"]] == ["chrom", "tga", "dsc"] and w.irms_state["ir_file"].endswith(".jdx")
    assert w._tab_keys[w.main_tabs.currentIndex()] == "cv" and {"hplc", "irms"} <= set(w._marked_tabs)     # Tab bleibt, Punkt am Ziel
    from elucida.app import quick_compare as QC                   # Schnellvergleich: IR und HRMS ja, HPLC und TGA haben keinen
    from elucida.tabs import ir_ea as IRMS
    m = IRMS.ion("C20H20", "M+H")[2]
    mz = _write(d / "lauf.mzML", _mzml([dict(rt=0.1 * k, mz=[100.0, m], y=[50.0, 1e4 * np.exp(-((k - 10) / 3) ** 2) + 1], pol="+", kind="centroid",
                                             size=64, zip=True) for k in range(20)]))
    assert [QC.detect(d / n)[:2] for n in ("a.txt", "b.txt", "c.txt", "ir.jdx", "lauf.mzML")] == [(None, "qc_why_nocompare")] * 3 + [("irms", ""), ("hrms", "")]
    w.load_dropped([str(mz)])
    _pump(0.6)
    assert Path(w.hrms_state["ms_raw"]).name == "lauf.mzML" and "hrms" in w._marked_tabs
    marks, old = dict(w._marked_tabs), w.irms_state["ir_file"]
    w._marked_tabs.clear()
    w.load_dropped([str(_write(d / "nmr.dx", "##TITLE=x\n##DATA TYPE=NMR SPECTRUM\n##NTUPLES=NMR SPECTRUM\n##END=\n"))])
    _pump(0.4)
    assert errors and "nmr.dx" in errors.pop() and w.irms_state["ir_file"] == old and "irms" not in w._marked_tabs   # abgelehnt: kein „geladen“
    w._marked_tabs.update(marks)
    w.show_tab("hplc")
    w.load_dropped([str(_pdf(d / "abgelegt.pdf", _grid(60, 80, [0, 60, 140], [["Peak", "RetTime [min]", "Area %"], ["1", "3.21", "25.0"], ["2", "5.43", "75.0"]])))])
    _pump(0.6)
    assert [e["kind"] for e in w.hplc_state["entries"]] == ["chrom", "tga", "dsc", "report"]      # auf diesem Tab ist ein PDF ein Bericht
    w.hplc_tab.remove_item(3)
    _pump(0.4)
    a, b, c = w.hplc_state["entries"]
    a.update(base="each", peaks=[{"id": "1", "a": 3.7, "b": 4.3}, {"id": "2", "a": 4.7, "b": 5.3}])
    b.update(reference="limit", steps=[{"id": "1", "a": 50, "b": 200, "solvate": "0.5 CH2Cl2"}])
    c.update(exo="up", peaks=[{"id": "1", "a": 140, "b": 160, "base": [100, 140]}])
    w.show_tab("hplc")
    t = w.hplc_tab
    t.render()
    _pump(0.6)
    src = EX.source(w)
    assert src.view()[0] == "figure" and not src.missing()
    out = [Path(p).name for p in src.run({"svg", "png", "pdf", "pptx", "csv", "xlsx", "docx"}, "view")]
    assert errors == [] and "K6_Analysis_chromatogram.svg" in out and any(n.endswith(".csv") for n in out) and not any("TGA" in n for n in out), out
    out = {Path(p).name for p in src.run({"svg", "png", "csv", "xlsx", "docx", "pptx"}, "all")}
    for k in ("chromatogram", "TGA", "DSC"):
        assert {f"K6_Analysis_{k}.svg", f"K6_Analysis_{k}.png", f"K6_Analysis_{k}_data.csv"} <= out, sorted(out)
    assert {"K6_Analysis_peaks.csv", "K6_Analysis_TGA_steps.csv", "K6_Analysis_DSC_peaks.csv", "K6_Analysis_tables.xlsx"} <= out, sorted(out)
    svg = next(pdir.rglob("K6_Analysis_chromatogram.svg")).read_text(encoding="utf-8")
    assert "<text" not in svg
    _title, parts = w.si_compound_parts({"hplc"})
    caps = [b[1] for b in parts["hplc"] if b[0] == "figcap"]
    assert len(caps) == 3 and caps[0].startswith("Chromatogram of") and "Thermogravimetric analysis of" in caps[1], caps
    m = " ".join(b[1] for b in parts["methods_hplc"])
    assert "<i>t</i><sub>R</sub>" in m and "<i>T</i><sub>onset</sub>" in m and "calc. for" in m, m
    assert "hplc" in [k for k, *_ in w.si_methods_items()] and T("tab_hplc") == "HPLC + TGA"
    import zipfile
    from elucida.exchange import datapack as DP
    w.hplc_state["entries"].append({"uid": "r", "kind": "report", "file": str(_pdf(d / "bericht6.pdf", [(60, 60, "Operator")])), "label": "r", "rows": []})
    items = DP.collect(w.get_state(), w.project_dir)              # Datenpaket: Kurven ja, Berichte (Namen im Kopf) nein
    DP.write_zip([i for i in items if i.group in ("hplc", "thermal")], d / "paket.zip", "K6")
    names = sorted(zipfile.ZipFile(d / "paket.zip").namelist())
    assert sum("/HPLC/" in n for n in names) == 1 and sum("/TGA-DSC/" in n for n in names) == 2 and not any("bericht6" in n for n in names), names
    w.hplc_state["entries"].pop()
    assert not errors, errors


def run(section, report, out: Path, w=None):
    d = Path(out) / "hplc_prüfung"
    d.mkdir(parents=True, exist_ok=True)
    with section:                                          # HPLC + TGA: Auswertung ohne Oberfläche
        _curves(d)
        report.append("HPLC + TGA evaluation (nothing preselected, units asked, areas, ee, dr, mass loss, enthalpy, onset): OK")
    if w is None:
        return
    own, shown, size = w.settings.value("ui/panel_cv"), w.isVisible(), w.size()
    w.resize(1400, 900)
    w.show()                                               # verborgen zeichnet nach dem Rückgängig niemand
    w.settings.setValue("ui/panel_cv", True)
    errors, real = [], w.__dict__.get("error")
    w.error = lambda m: errors.append(str(m))              # am Fenster: frühere Abschnitte legen dort eine eigene ab
    try:
        with section:                                      # neuer Tab: laden, Grenzen, Basislinie, ee, Rückgängig
            _tab_chrom(w, d, errors)
            report.append("HPLC + TGA tab: chromatogram (limits by hand, baseline asked, ee and dr, labels, undo, removal): OK")
        errors.clear()
        with section:                                      # mehrere Messungen in einem Bild
            _tab_with(w, d, errors)
            report.append("HPLC + TGA tab: racemate above sample (stacked, superimposed, normalised only on request), own numbers, one SI figure: OK")
        errors.clear()
        with section:                                      # HRMS-Bild aus dem Bericht
            _report_png(d)
            report.append("HRMS report image: print size, at least 600 dpi, pixels unchanged: OK")
        with section:                                      # TGA und DSC in der Karte
            _tab_thermal(w, d, errors)
            report.append("HPLC + TGA tab: TGA steps with solvate, DSC peak with onset, sections, missing units asked: OK")
        errors.clear()
        with section:                                      # Berichte: Kandidaten, nichts vorgewählt
            _tab_reports(w, d, errors)
            report.append("Reports: HPLC peak table and elemental analysis, nothing ticked, only confirmed numbers used: OK")
        errors.clear()
        with section:                                      # IR aus JCAMP-DX und Text
            _tab_ir(w, d, errors)
            report.append("IR: JCAMP-DX with several spectra and text without quantity ask before drawing: OK")
        errors.clear()
        with section:                                      # HRMS aus mzML
            _tab_mzml(w, d, errors)
            report.append("HRMS: mzML raw data, choice of scans, profile spectra refused: OK")
        errors.clear()
        with section:                                      # Ablegen, Export, SI
            _tab_out(w, d, errors)
            report.append("HPLC + TGA: dropped files recognised, export per view and as a whole, SI section: OK")
    finally:
        w.__dict__.pop("error", None)
        if real is not None:
            w.error = real
        w.settings.remove("ui/panel_cv") if own is None else w.settings.setValue("ui/panel_cv", own)
        w.close_project()
        w.setVisible(shown)
        w.resize(size)


if __name__ == "__main__":                                 # nur der Teil ohne Fenster: python -m elucida.selftest_u2
    import contextlib
    import tempfile
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    lines = []
    with tempfile.TemporaryDirectory() as tmp:
        run(contextlib.nullcontext(), lines, Path(tmp))
    print("\n".join(lines))
