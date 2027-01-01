"""elucida/selftest_u3.py - Selbsttest-Gruppe „u3“: Bindungskonstante und Eyring im Kinetik-Tab, Quantenausbeute im
Fluoreszenz-Tab, zweite x-Achse. Eigenes Fenster mit der neuen Oberfläche und eigener Kopie des Beispielprojekts; die wahren
Werte der erfundenen Daten stehen in `app/demo_photo.py`. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import copy
from pathlib import Path

import numpy as np

from elucida.app import demo_photo as DP
from elucida.app.i18n import T
from elucida.selftest_exports import Bench, pump, until

NEW_KEYS = ("binding", "eyring", "qy")


def pixels(tab):
    """Abbildung des Tabs frisch gebaut, als Bildpunkte."""
    from elucida.tabs import base as TABS
    fig = TABS.MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
    canvas = TABS.FigureCanvasAgg(fig)
    F = tab.build(fig)
    canvas.draw()
    return np.asarray(canvas.buffer_rgba()).copy(), F


def shown(bench, key, project):
    """Tab einer Verbindung des Beispiels, gezeichnet."""
    w = bench.win
    if w.project_dir is None or Path(w.project_dir) != bench.pub / project:
        assert w.open_project(bench.pub / project, ask=False, recent=False)
        pump(0.5)
    w.show_tab(key)
    pump(0.5)
    t = getattr(w, w._tab_spec(key)[0]) if key != "eps" else w.eps_panel
    if key != "eps":
        t.ensure_rendered()
    return t


def redraw(t):
    t.timer.stop()
    t.render()
    pump(0.1)


def number(entry, v):
    """Wie der Nutzer: Wert in ein Zahlenfeld der Karte."""
    entry.spin.setValue(v)


# ---------------------------------------------------------------------------------------------------- zweite x-Achse
def second_axis(bench, report):
    w = bench.win
    for key in ("overlay", "fluo"):
        t = shown(bench, key, "S3")
        before, F0 = pixels(t)
        st0 = copy.deepcopy(t.st)
        assert F0.sec_x is None and "x2" not in t.axes_own()
        for unit, word in (("eV", "photon energy (eV)"), ("kK", "wavenumber (10<sup>3</sup> cm<sup>-1</sup>)")):
            t.set_axis("x2", unit)
            redraw(t)
            img, F = pixels(t)
            assert F.sec_x is not None and not np.array_equal(img, before) and word in t.si_caption("X"), t.si_caption("X")
            labels = [x for x in F.sec_x.get_xticklabels() if x.get_text()]
            k = 1239.84198 if unit == "eV" else 1e4
            for x in labels:                                  # jeder Strich steht bei seiner Wellenlänge
                assert abs(F.sec_x.transData.transform((float(x.get_text()), 0))[0]
                           - F.ax.transData.transform((k / float(x.get_text()), 0))[0]) < 0.6, x.get_text()
            r = F.fig.canvas.get_renderer()
            boxes = sorted((x.get_window_extent(r) for x in labels), key=lambda b: b.x0)
            assert len(boxes) >= 2 and all(b.x0 - a.x1 > 1 for a, b in zip(boxes, boxes[1:])), "Zahlen beruehren sich"
            assert F.sec_x.get_tightbbox(r).y1 <= F.fig.bbox.y1 + 1, "zweite Achse abgeschnitten"
            assert any(x["role"] == "x2" for x in F.text_rows)
        if key == "overlay":                                   # andere Größe der y-Achse: eigener y-Bereich, zweite x-Achse bleibt
            mode = t.cmb_ymode.currentIndex()
            t.set_axis("y", [0, 2])
            redraw(t)
            t.cmb_ymode.setCurrentIndex(next(i for i in range(t.cmb_ymode.count()) if i != mode))
            redraw(t)
            assert t.axes_own() == {"x2": "kK"} and pixels(t)[1].sec_x is not None, t.axes_own()
            t.cmb_ymode.setCurrentIndex(mode)
            redraw(t)
            assert t.axes_own() == {"x2": "kK", "y": [0, 2]}, t.axes_own()
            t.set_axis("y", None)
        t.set_axis("x2", None)
        redraw(t)
        t.show_topic("axes")
        assert t._x2_row.isVisibleTo(t._x2_row.parentWidget())
        if key == "fluo":
            keep = t.st.pop("tau_n", None)                    # geleerter Zustand: keine Zeile setzt eine Vorgabe voraus
            for _rows, when in t._rules:
                when()
            t.st.update({} if keep is None else {"tau_n": keep})
        if key == "fluo":                                     # Seite mit eigenem Bild: dort keine zweite Achse, danach wieder
            t.go_page("qy")
            pump(0.4)
            t.show_topic("axes")
            assert not t._x2_row.isVisibleTo(t._x2_row.parentWidget())
            t.go_page("")
            pump(0.4)
            t.show_topic("axes")
            assert t._x2_row.isVisibleTo(t._x2_row.parentWidget())
        assert np.array_equal(pixels(t)[0], before) and t.st.get("axes") == st0.get("axes"), "aus = wie vorher"
    t = shown(bench, "eps", "S3")
    g = w.current
    t.set_axis("x2", "eV")
    w.render()
    assert w.F.sec_x is not None and "photon energy (eV)" in w.eps_caption(g, 1.0, "X")
    t.set_axis("x2", None)
    w.render()
    assert w.F.sec_x is None and "photon" not in w.eps_caption(g, 1.0, "X") and "axes" not in w.glob
    report.append("Second x axis (eV, 10^3 cm-1) for UV-Vis, TD-DFT and emission: ticks in place, in figure and caption; off = figure "
                  "unchanged: OK")


# ---------------------------------------------------------------------------------------------------- Bindungskonstante
def binding(bench, report):
    from elucida.core import uvkin_eval as UE
    w, t = bench.win, shown(bench, "uvkin", "S2")
    f = t.part
    r = f.bind["res"]
    assert t.view() == "binding" and r is not None, (t.view(), f.lacking, f.bind and f.bind["why"])
    assert r["ci"][0] < DP.K_TRUE < r["ci"][1] and abs(r["K"] / DP.K_TRUE - 1) < 0.02, (r["K"], r["ci"])
    from elucida.app.demo import COMPOUNDS
    want = [DP.bands([284.0, 303.0], b) for b in (COMPOUNDS["S2"]["uv"], DP.COMPLEX)]              # Zeilen: Wirt, Komplex
    assert np.allclose(r["coef"], want, rtol=0.02), (r["coef"], want)
    k = UE.k_text(f.bind)
    txt = t.methods_text()
    assert t.kpis()[0][1].startswith(k) and f"K = {k} M-1" in txt and "pooled for each solution" in txt and "C6F5I (40 mM)" in txt
    assert "also contained the host" in txt and "Elucida" not in txt and k in t.si_caption("X"), t.si_caption("X")
    assert f.t_bind.item(0, 0).text() == k and f.t_bpts.rowCount() == len(DP.EQUIV) and not f.t_eps.isHidden()
    lines = [c for c in t.F.curves if c["ls"] == "-"]
    assert len(lines) == 2 and all(np.isfinite(c["y"]).all() for c in lines)
    # Karte: Ergebnis steht dort, Volumenspalte je Zugabe oder insgesamt
    t.show_topic("list")
    pump(0.2)
    es = f.entries()
    v0 = [e["v_ul"] for e in es]
    assert len(t.spectra.rows) == len(DP.EQUIV) and t.volume_shown(3, es) == round(v0[3] - v0[2], 6)
    n = len(w._undo)
    t.put_volume(3, t.volume_shown(3, es) + 5.0)               # eine Zugabe größer: alle späteren verschieben sich
    until(lambda: len(w._undo) > n)                            # langsame Macs in CI: der Schritt kommt über einen Timer
    pump(0.3)                                                  # und es bleibt bei einem
    assert [round(e["v_ul"] - v, 6) for e, v in zip(f.entries(), v0)] == [0.0] * 3 + [5.0] * (len(v0) - 3), (v0, f.entries())
    assert len(w._undo) == n + 1, len(w._undo) - n
    assert T("uvb_eq_differs", name="", a="", b="")[:12] in " ".join(t._notes), t._notes      # Volumen passt nicht mehr zu den Äq.
    t.fill_from_eq()
    assert until(lambda: f.bind is not None and f.bind["res"] is not None and len(w._undo) > n + 1), (f.bind, len(w._undo) - n)
    assert np.allclose([e["v_ul"] for e in f.entries()], v0, atol=0.06)
    for k_left in (n + 1, n):
        w.undo()
        assert until(lambda: len(w._undo) == k_left and not w._restoring), (len(w._undo), k_left)
    pump(0.3)
    t = shown(bench, "uvkin", "S2")
    f = t.part
    assert [e["v_ul"] for e in f.entries()] == v0
    # fehlende Angabe: keine Zahl, sondern was fehlt; nie eine stille Vorgabe
    keep = dict(t.st["binding"])
    for key, name in UE.NEEDS:
        t._part_set("binding", key, None)
        redraw(t)
        assert f.bind is None and f.lacking == [T(name)] and T(name) in " ".join(t._notes) and not t.kpis(), (key, f.lacking)
        assert t.methods_text() == "" and t.F is not None
        t.st["binding"] = dict(keep)
    for key, name in (("H_unit", "uvb_host_unit"), ("G_unit", "uvb_guest_unit")):          # Einheit nie vorbelegt
        t._part_set("binding", key, None)
        redraw(t)
        assert f.bind is None and f.lacking == [T(name)], (key, f.lacking)
        t.st["binding"] = dict(keep)
    # alle Konzentrationen tausendmal größer: K genau tausendmal kleiner (Einheiten)
    t.st["binding"] = dict(keep, H_unit="mM", G_unit="M")
    redraw(t)
    assert abs(f.bind["res"]["K"] * 1000 / r["K"] - 1) < 1e-6
    # zu wenige Lösungen: kein K, sondern der Grund
    t.st["binding"] = dict(keep)
    for e in f.entries()[5:]:
        e["use"] = False
    redraw(t)
    assert f.bind["res"] is None and str(f.bind["why"]) in " ".join(t._notes) and not [c for c in t.F.curves if c["ls"] == "-"]
    for e in f.entries():
        e["use"] = True
    # eigene Wellenlängen und Bereich
    t._put_lams("260-330")
    redraw(t)
    assert f.bind["res"]["m"] == 71 and len(f.bind["shown"]) <= UE.MAX_SHOWN and abs(f.bind["res"]["K"] / DP.K_TRUE - 1) < 0.02
    t.st["binding"] = dict(keep)
    redraw(t)
    assert f.eq_of({"v_ul": v0[5]}) and abs(f.eq_of({"v_ul": v0[5]}) - DP.EQUIV[5]) < 0.05
    report.append(f"Titration: 1:1 binding constant found again (K = {float(k):.0f}, true 850 M-1), volumes per addition, fill in, missing "
                  "input and limit instead of a number: OK")


def steep_limit(bench, report):
    """Zu feste Bindung: erfundene Titration mit K = 3e7 als Dateien, im Tab nur eine Schranke."""
    from elucida.app.demo import cary_csv
    from elucida.core import binding as BI
    from elucida.core import uvkin_eval as UE
    w = bench.win
    d = bench.pub / "S7"
    w.create_project(d) if not d.exists() else w.open_project(d, ask=False, recent=False)
    pump(0.5)
    w.show_tab("uvkin")
    pump(0.4)
    t = w.uvkin_tab
    b = dict(V0=2.0, H=100.0, H_unit="uM", G=2.0, G_unit="mM", both="no", guest="no")
    eq = (0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.3, 1.7, 2.2)
    V = UE.volumes_from_eq(b, eq)
    H, G = UE.concentrations(b, V)
    c = BI.complex_conc(H, G, 3e7)
    x = np.arange(700.0, 299.0, -1.0)
    rng = np.random.default_rng(3)
    cols = [(f"sample_{q:g}eq", x, DP.bands(x, [(360, 9000, 1500)]) * (h - z) + DP.bands(x, [(450, 12000, 1500)]) * z
             + rng.normal(0, 3e-4, x.size), None) for q, h, z in zip(eq, H, c)]
    p = cary_csv(bench.out / "tight.csv", cols)
    t.load_files([str(p)])
    t.st["view"] = "titr"
    redraw(t)
    assert not any(k in t.st for k in NEW_KEYS) and not any("v_ul" in e for e in t.st["entries"]), "Ansehen aendert nichts"
    t.st["view"] = "binding"
    redraw(t)
    assert t.part.bind is None and len(t.part.lacking) == 6, t.part.lacking
    t.st["binding"] = dict(b)
    t.fill_from_eq()
    redraw(t)
    f = t.part
    assert f.bind["res"] is None and f.bind["why"].key in ("calc_k_tight", "calc_k_lower"), f.bind["why"]
    assert UE.limit(f.bind).startswith(">") and t.kpis()[0][1].startswith(">") and "above" in t.methods_text() or "lower limit" in t.methods_text()
    assert f.t_bind.item(0, 0).text().startswith(">") and len(f.bind["lam"]) == 2 and f.bind["auto"]
    # Eyring: k-Werte von Hand, erst ohne Einheit, dann mit; ab vier Temperaturen
    t.st["view"] = "eyring"
    t.st["eyring"] = {"src": "table", "rows": [{"T": T_, "k": DP.rate(T_)} for T_ in DP.TEMPS[:3]]}
    redraw(t)
    assert t.F is None and T("uve_need_unit") in " ".join(t._notes)
    t._part_set("eyring", "unit", "s-1")
    redraw(t)
    assert f.ey["res"] is None and f.ey["why"].key in ("calc_few_points", "calc_few_temps") and not t.kpis()
    t.add_k_row()
    assert until(lambda: len(t.ey_table.rows) > 3), len(t.ey_table.rows)
    t.ey_table.rows[3].n.setValue(DP.TEMPS[5] - 273.15)
    pump(0.2)
    ln = t.ey_table.rows[3].k
    ln.setText(f"{DP.rate(DP.TEMPS[5]):.5e}".replace(".", ","))
    ln.editingFinished.emit()
    until(lambda: f.ey is not None and f.ey["res"] is not None)   # gerechnet wird beim Zeichnen, das über einen Timer kommt
    r = f.ey and f.ey["res"]
    assert r is not None and abs(r["dH"] - DP.DH_TRUE) < 50 and abs(r["dS"] - DP.DS_TRUE) < 0.3, (r and r["dH"], t.st["eyring"])
    from elucida.tabs.uvkin_fits_panel import k_short
    assert [k_short(v) for v in (3.92e-4, 0.0123, 1.2345678e-7, None)] == ["3.92e-4", "0.0123", "1.2345678e-7", ""]
    n, steps = len(t.st["eyring"]["rows"]), len(w._undo)
    t.drop_k_row(3)
    assert until(lambda: len(t.st["eyring"]["rows"]) == n - 1 and len(w._undo) > steps), (len(t.st["eyring"]["rows"]), len(w._undo), steps)
    w.undo()
    assert until(lambda: len(w.uvkin_state["eyring"]["rows"]) == n and not w._restoring), len(w.uvkin_state["eyring"]["rows"])
    # Emissionsdatei auf einem anderen Tab abgelegt: sie kommt in den Fluoreszenz-Tab
    pe = DP.eclipse_csv(bench.out / "dropped_emission.csv", DP.yield_series("x")[1][:1], 372.0)
    w.show_tab("cv")
    pump(0.3)
    w._drop_spectra([str(pe)], "cv")
    pump(0.3)
    assert Path(w.fl_state["em_file"]).name == "dropped_emission.csv", w.fl_state.get("em_file")
    report.append("Titration: tight binding gives a lower limit with its reason; old titrations stay as they are; Eyring from entered k "
                  "values (unit asked, four temperatures, remove and undo): OK")


# ---------------------------------------------------------------------------------------------------- Eyring aus den Fits
def eyring(bench, report):
    t = shown(bench, "uvkin", "S2")
    t.seg_kind.set_current(0)
    t.seg_form.set_current(2)
    f = t.part
    until(lambda: t.view() == "eyring" and f.ey is not None and f.ey["res"] is not None)
    r = f.ey and f.ey["res"]
    assert t.view() == "eyring" and r is not None and r["nT"] == 6, (t.view(), f.points)
    assert r["ci_dH"][0] < DP.DH_TRUE < r["ci_dH"][1] and r["ci_dS"][0] < DP.DS_TRUE < r["ci_dS"][1], (r["ci_dH"], r["ci_dS"])
    assert all(abs(p[2] / DP.rate(p[1]) - 1) < 0.03 for p in f.points), f.points
    txt = t.methods_text()
    assert "First-order rate constants were obtained at each temperature" in txt and "284 nm" in txt and "(extrapolated)" not in txt
    assert t.kpis()[0][1].endswith("kJ mol⁻¹") and "284 nm" in txt and "Eyring plot" in t.si_caption("X")
    t._part_set("eyring", "T_dG", 353.15)
    redraw(t)
    assert "(extrapolated)" in t.methods_text() and T("uve_extrapolated") in f.t_ey.item(2, 5).text() and t._ey_note()
    t._part_set("eyring", "T_dG", 298.15)
    # ohne Temperatur fällt eine Reihe sichtbar heraus
    name = t.names()[0]
    t._put_series_T(name, -300.0)
    redraw(t)
    assert f.ey["res"]["nT"] == 5 and name in " ".join(t._notes) and T("uve_no_T") in " ".join(t._notes)
    t._put_series_T(name, DP.TEMPS[0] - 273.15)
    redraw(t)
    assert f.ey["res"]["nT"] == 6
    # Verlauf: SI und Export bringen die Eyring-Auswertung mit, die Ansicht bleibt
    t.seg_form.set_current(1)
    until(lambda: t.view() == "trace" and "Eyring equation" in t.methods_text())
    assert t.view() == "trace" and t.views() == ["trace", "eyring"] and "Eyring equation" in t.methods_text()
    blocks = t.si_figure(bench.out / "si", "S2")
    assert [b[0] for b in blocks] == ["image", "figcap"] * 2 and "Eyring" in blocks[3][1] and "against time" in blocks[1][1], blocks
    assert t.view() == "trace"
    t.seg_kind.set_current(1)
    until(lambda: t.methods_title() == "UV-Vis titration" and "association constant" in t.methods_text())
    assert t.methods_title() == "UV-Vis titration" and t.views() == ["titr", "titr_trace", "binding"] and "association constant" in t.methods_text()
    report.append(f"Eyring from the fits of six temperatures: dH = {r['dH'] / 1000:.1f} (true 88.0) kJ/mol, dS = {r['dS']:.0f} (true -20) "
                  "J/mol/K, extrapolated dG named, own figure in the SI: OK")


# ---------------------------------------------------------------------------------------------------- Quantenausbeute
def quantum_yield(bench, report):
    from elucida.core import qy_eval as QE
    w, t = bench.win, shown(bench, "fluo", "S3")
    p, r = t.qy, t.qy.res
    assert r is not None, (p.lacking, p.d and p.d["why"])
    assert abs(r["phi"] - DP.PHI_TRUE) < 2 * r["u"] and r["u"] < 0.03, (r["phi"], r["u"])
    assert list(~r["sample"]["used"]) == [False] * 5 + [True] and r["standard"]["used"].all()
    t.show_topic("qy")
    until(lambda: t.page_key() == "qy" and p.stack.currentIndex() == 1 and p.F is not None)
    assert t.page_key() == "qy" and t.kpis()[0][0] == "Φ" and p.stack.currentIndex() == 1 and p.host.isVisibleTo(p.stack)
    hollow = [ln for ln in p.F.ax.get_lines() if ln.get_markerfacecolor() == "none"]
    assert "not in fit" in p.F.legend.get_texts()[1].get_text() and p.F.legend.legend_handles[1].get_markerfacecolor() == "none"
    assert len(hollow) == 1 and p.t_pts.rowCount() == 11 and T("uvq_above") in [p.t_pts.item(i, 5).text() for i in range(11)]
    txt = t.methods_text()
    assert "relative to standard A (reference value: invented value for this example), Φ = 0.600" in txt and "390 and 700 nm" in txt \
        and "1 solution with A" in txt and "fluorescence decay" in txt, txt
    assert t.st["phi"] == "0.46" and t.methods_title() == "Fluorescence"
    keep = copy.deepcopy(t.st["qy"])
    for key, name in QE.NEEDS:                                # jede Pflichtangabe, auch die Quelle
        t._part_set("qy", key, None)
        redraw(t)
        assert p.res is None and T(name) in " ".join(p.notes()) and "quantum yield was determined" not in t.methods_text(), key
        t.st["qy"] = copy.deepcopy(keep)
    t._part_set("qy", "corrected", "no")
    redraw(t)
    assert p.res is None and p.d["why"].key == "calc_qy_uncorrected"
    t.st["qy"] = copy.deepcopy(keep)
    t._part_set("qy", "ex", 380.0)                            # widerspricht der Messdatei
    redraw(t)
    assert p.res is None and p.d["why"].key == "calc_qy_ex_file"
    t.st["qy"] = copy.deepcopy(keep)
    redraw(t)
    # Lösung entfernen und wiederholen, Absorption von Hand
    n = len(w._undo)
    row = p.rows("x")[0]
    assert p.remove("x", [row["uid"]], row["label"])
    until(lambda: len(w._undo) > n and p.res is not None and p.res["sample"]["n"] == 4)
    pump(0.3)                                                 # und es bleibt bei einem Schritt
    assert len(p.rows("x")) == 5 and len(w._undo) == n + 1 and p.res["sample"]["n"] == 4 and Path(row["em_file"]).exists()
    w.undo()
    until(lambda: len(w._undo) == n and not w._restoring)
    pump(0.3)
    t = shown(bench, "fluo", "S3")
    p = t.qy
    assert len(p.rows("x")) == 6
    # Reihe neu laden: Zuordnung der Absorption nach dem Namen, nicht nach der Reihenfolge
    ab, em = DP.yield_series("x", 77)
    from elucida.app.demo import cary_csv
    pe, pa = DP.eclipse_csv(bench.out / "em_new.csv", em, 372.0), cary_csv(bench.out / "abs_new.csv", ab[::-1])
    t.st["qy"] = {k: v for k, v in keep.items() if k not in ("x", "ex")}
    t.go_page("qy")
    pump(0.3)
    t.qy_seg.set_current(0)
    t.drop_yield([str(pe)])                                   # auf der Seite abgelegt: Emission in die offene Reihe
    assert t.st["qy"]["ex"] == 372.0 and all("abs_file" not in x for x in p.rows("x")) and p.res is None
    t.drop_yield([str(pa)])
    redraw(t)
    assert p.res is not None and abs(p.res["phi"] - DP.PHI_TRUE) < 2 * p.res["u"] and len(p.res["sample"]["A"]) == 6
    t.take_phi()
    until(lambda: t.st["phi"] == t._phi_text())
    assert t.st["phi"] == t._phi_text() and abs(float(t.st["phi"]) - DP.PHI_TRUE) < 0.05
    blocks = t.si_figure(bench.out / "si", "S3")
    assert len(blocks) == 6 and "quantum yield" in blocks[5][1] and "Φ" in blocks[5][1]
    t.st["qy"], t.st["phi"] = copy.deepcopy(keep), "0.46"
    redraw(t)
    report.append(f"Relative quantum yield found again (Phi = {r['phi']:.3f} +- {r['u']:.3f}, true 0.46), source required, point above A = 0.1 "
                  "shown but not used, absorption matched by name, remove and undo: OK")


# ---------------------------------------------------------------------------------------------------- Dateien
def exports(bench, report):
    files = 0
    bench.prj = bench.pub / "S2"
    try:
        for view in ("binding", "eyring"):
            t = shown(bench, "uvkin", "S2")
            t.st["view"] = view
            redraw(t)
            res = bench.tab("uvkin")
            bad = [f"{view} {v}: {m}" for v, (_, ms) in res.items() for m in ms]
            assert not bad, bad[:10]
            names = {Path(f).name for f in res["alles"][0]}
            want = ("_titr.svg", "_titr_trace.pptx", "_binding.csv") if view == "binding" else ("_trace.svg", "_eyring.csv")
            assert all(any(n.endswith(x) for n in names) or x.endswith(".pptx") for x in want), sorted(names)
            files += len(names)
    finally:
        bench.prj = bench.pub / "S3"
    t = shown(bench, "fluo", "S3")
    t.show_topic("qy")
    pump(0.4)
    fs, bad = bench.export("view", bench.prj)
    assert not bad and any(Path(f).name.endswith("_quantum_yield.svg") for f in fs), (bad, fs)
    files += len(fs)
    w = bench.win
    title, parts = w.si_compound_parts(["uvvis"])
    text = " ".join(str(b[1]) for b in parts["methods_uvvis"])
    assert "Fluorescence" in text and "quantum yield was determined" in text and "10<sup>" in text, text[:300]
    from elucida.si import items as IT
    its = {i.ref: i for i in IT.items(w)}
    plan = [i.ref for i in IT.items_from_state(w.get_state())]
    assert {"fluo:qy", "fluo:decay", "methods:fluo"} <= set(its) & set(plan), (sorted(its), plan)       # Elemente der einstellbaren SI
    assert IT.card(w.get_state(), "fluo:qy") == ("fluo", "qy") and "quantum yield" in its["fluo:qy"].blocks[1][1]
    caps = [b[1] for b in parts["uvvis"] if b[0] == "figcap"]
    assert any("Relative quantum yield" in c for c in caps), caps
    report.append(f"Binding, Eyring and quantum yield in every format and in the SI: {files} files read back: OK")


def run(section, report, out, pub=None):
    b = None
    try:
        with section:
            b = Bench(Path(out) / "u3", pub)
            report.append("u3: window with the example project: OK")
        for part in (second_axis, binding, eyring, steep_limit, quantum_yield, exports):
            with section:
                assert b is not None, "kein Fenster (voriger Abschnitt)"
                part(b, report)
    finally:
        if b is not None:
            b.close()
