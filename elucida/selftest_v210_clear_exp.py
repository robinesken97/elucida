"""elucida/selftest_v210_clear_exp.py - Selbsttest-Gruppe „v210_clear_exp“: Angaben, die weder Datei noch Nutzer gemacht haben
(Bezugselektrode, λex, Ionisierung), Zerfall mit Endwert und Hinweis bei Gang, Ausbeute je Produktmolekül, Lage der ε-Banden.
Erfundene Daten mit Gegenproben, eigenes Fenster. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from elucida.selftest_exports import Bench, pump

NO_EL = "reference electrode (not specified)"


# ---------------------------------------------------------------------------- ohne Fenster
def first_order(report):
    """Zerfall mit und ohne Endwert: bekannte Werte, Intervall trifft wie angegeben, Gang wird gemeldet, Rauschen nicht."""
    from elucida.core import first_order as FO
    from elucida.tabs.epr import fit_first_order
    t, rng = np.arange(0.0, 20.0, 1.0), np.random.default_rng(4)
    y = 0.3 + 0.7 * np.exp(-0.3 * t)
    f = FO.fit_with_end(t, y)
    assert abs(f["k"] - 0.3) < 1e-6 and abs(f["end"] - 0.3) < 1e-6 and abs(f["I0"] - 1) < 1e-6 and not f["trend"], f
    assert np.allclose(FO.curve(f, t), y, atol=1e-6)
    up = FO.fit_with_end(t, 1 - y)                                 # steigende Kurve: dieselbe Gleichung
    assert abs(up["k"] - 0.3) < 1e-6 and abs(up["end"] - 0.7) < 1e-6, up
    old = fit_first_order(t, y)
    assert old["k"] < 0.1 and old["trend"] and "end" not in old, old          # ohne Endwert: falsches k, aber gemeldet
    few = np.arange(6.0)                                           # wenige Punkte: die Vorzeichenfolge allein merkt es nicht
    assert fit_first_order(few, 0.3 + 0.7 * np.exp(-0.6 * few) + 0.004 * np.array([1, -1, 1, 1, -1, 1]))["trend"]
    false = sum(fit_first_order(few, np.exp(-0.3 * few) + rng.normal(0, 0.02, 6))["trend"] for _ in range(300))
    assert false <= 12, false
    good = fit_first_order(t, np.exp(-0.3 * t))
    assert abs(good["k"] - 0.3) < 1e-6 and not good["trend"], good
    for bad in ((t, 1 - 0.01 * t), (t, np.ones(len(t))), (t[:3], y[:3]), (np.zeros(5), y[:5])):
        assert FO.fit_with_end(*bad) is None, bad                  # Gerade, konstant, drei Punkte, eine Zeit: nichts geschätzt
    hit = false = 0
    for _ in range(200):
        noisy = FO.fit_with_end(t, y + rng.normal(0, 0.02, len(t)))
        hit += noisy["ci_k"][0] <= 0.3 <= noisy["ci_k"][1]
        false += fit_first_order(t, np.exp(-0.1 * t) + rng.normal(0, 0.02, len(t)))["trend"]
    assert 180 <= hit <= 198 and false <= 14, (hit, false)
    report.append("First-order fit with a final value, interval coverage, note on trends but not on noise: OK")


X = np.arange(250.0, 801.0)


def _band(left, right, at=450.0):
    return np.exp(-0.5 * ((X - at) / np.where(X < at, left, right)) ** 2)


def _evaluate(shape, mode, noise=0.0, seed=0, every=1, **cfg):
    from elucida.core import uvvis as core
    rng, x, shape = np.random.default_rng(seed), X[::every], shape[::every]
    sp = [dict(x=x, y=12000 * shape * c * 1e-6 + rng.normal(0, noise, len(x)), c=c, name=str(c)) for c in (20, 40, 60, 80)]
    quiet, core.LOG = core.LOG, lambda *a: None
    try:
        return core.prepare_series(core.deep_merge(core.DEFAULTS, dict(conc_unit="uM", band_pos=mode, **cfg)), sp)
    finally:
        core.LOG = quiet


def _near(res, at=450.0):
    return [(int(r["lam"]), round(r["eps"])) for r in res[2] if abs(r["lam"] - at) < 12]


def band_position(report):
    """Lage der Bande: unsymmetrisch richtig, symmetrisch gleich, im Rauschen keine zufällige Spitze; der Text sagt es."""
    from elucida.core import band_position as BPOS
    from elucida.core import uvvis as core
    from elucida.si import lines as SI
    assert _near(_evaluate(_band(6, 20), "smooth")) == [(452, 11940)] and _near(_evaluate(_band(6, 20), "raw")) == [(450, 12000)]
    for sides in ((20, 6), (3, 8), (10, 40), (15, 15), (40, 40)):
        assert _near(_evaluate(_band(*sides), "raw")) == [(450, 12000)], sides
    assert core.DEFAULTS["band_pos"] == "raw"
    for every, limit in ((1, 3), (2, 0)):                          # gemessen alle 1 nm und alle 2 nm (früher zu klein geschätzt)
        pos = {"smooth": [], "raw": []}
        for seed in range(60):                                     # breite flache Bande, A bis 1, Rauschen 0.003
            for mode, got in pos.items():
                got.append(_near(_evaluate(_band(40, 40), mode, 0.003, seed, every))[0])
        moved = sum(a != b for a, b in zip(pos["smooth"], pos["raw"]))
        assert moved <= limit, (every, moved)                      # die Spitze im Rauschen zieht die Bande nicht an
        assert abs(np.mean([e for _, e in pos["raw"]]) - np.mean([e for _, e in pos["smooth"]])) < 10
    assert _near(_evaluate(_band(6, 20), "raw", every=2)) == [(450, 12000)]
    naive = [max(range(-4, 5), key=lambda d, r=np.random.default_rng(s).normal(0, 0.003, 9): _band(40, 40)[200 + d] * 0.96 + r[d + 4])
             for s in range(60)]
    assert np.std(naive) > 1.5, np.std(naive)                      # Gegenprobe: ohne Rauschgrenze spränge sie
    spike = _band(40, 40).copy()
    spike[204] += 0.03                                             # ein einzelner Ausreißer in sonst glatter Bande ist kein Maximum
    res = _evaluate(spike, "raw")
    assert list(res[0]["_band_pos"]["how"].values()) == ["spike"] and abs(_near(res)[0][0] - 450) <= 1, (res[0]["_band_pos"], _near(res))
    assert "only a single data point exceeded it" in SI.eps_methods(res[0], res[2], res[1], "THF", False)
    assert BPOS.refine(450.0, [], 1.0) == (450.0, "none")
    texts = {}
    for key, res in (("raw", _evaluate(_band(6, 20), "raw")), ("smooth", _evaluate(_band(6, 20), "smooth")),
                     ("noise", _evaluate(_band(40, 40), "raw", 0.01)), ("manual", _evaluate(_band(6, 20), "raw", wavelengths_nm=[460.0]))):
        texts[key] = SI.eps_methods(res[0], res[2], res[1], "THF", False)
    assert "set to the maximum of the unsmoothed spectrum" in texts["raw"] and "times the noise" not in texts["raw"], texts["raw"]
    assert "positions on this curve were used" in texts["smooth"] and "unsmoothed" not in texts["smooth"], texts["smooth"]
    assert "5 times the noise" in texts["noise"], texts["noise"]
    assert "The wavelength 460 nm was chosen manually." in texts["manual"] and "located" not in texts["manual"], texts["manual"]
    assert not any("Elucida" in x for x in texts.values())
    st = {"layout": {"std": {"label_452": [0.1, 0.2], "inset": [0, 0, 1, 1]}}, "label_over": {"label_452": {"text": "x"}}, "band_cutoff": {"452": 0.8, "300": 1}, "band_hidden": [452]}
    BPOS.move_keys(st, {452.0: 450.0, 300.0: 300.0})
    assert st == {"layout": {"std": {"label_450": [0.1, 0.2], "inset": [0, 0, 1, 1]}}, "label_over": {"label_450": {"text": "x"}}, "band_cutoff": {"450": 0.8, "300": 1}, "band_hidden": [450]}, st
    flat = np.round(0.35 * _band(12, 30), 6)                        # Plateau der Glättung: früher zwei Stellen für eine Bande
    flat = np.where(np.abs(X - 450) < 1, 0.35, np.minimum(flat, 0.3496))
    two = {mode: _evaluate(flat, mode) for mode in ("smooth", "raw")}
    assert BPOS.place([451.0, 452.0], [dict(x=X, y=flat, c=80, name="")], {"band_pos": "raw", "max_abs_fit": 1.0})[0] == [450.0], two
    assert len(_near(two["raw"])) == 1, two
    st = {"layout": {"label_451": [0, 1], "label_452": [1, 1]}, "band_hidden": [452]}
    BPOS.move_keys(st, {451.0: 450.0, 452.0: 450.0})               # Label der ersten; sichtbar, solange eine sichtbar war
    assert st == {"layout": {"label_450": [0, 1]}, "band_hidden": []}, st
    report.append("Band position: maximum of the measured spectrum, symmetric bands unchanged, noise does not move it, methods text: OK")


def yields(report):
    """Ausbeute mit mehreren Bezugsmolekülen je Produktmolekül (Dimer)."""
    from elucida.tabs import synthesis as SYN
    row = dict(name="P", M="200", m_mg="200", role="product")
    assert abs(SYN.row_amounts(row, 2.0)["yld"] - 50) < 1e-9 and abs(SYN.row_amounts(row, 2.0, 2.0)["yld"] - 100) < 1e-9
    proc = ("<b>A1</b> (200 mg, 2.00 mmol, 1.0 eq.) was dissolved in MeOH (10 mL) to give <b>A2</b> (200 mg, 1.00 mmol, 100%).")
    tab = {"A1": {"M": 100.0}, "A2": {"M": 200.0}}
    levels = [[lv for lv, _ in SYN.check_amounts(SYN.parse_amounts(proc), tab, n)] for n in (1.0, 2.0)]
    assert "warn" in levels[0] and "warn" not in levels[1], levels
    report.append("Yield with several reference molecules per product molecule: OK")


def yield_field(bench, report):
    """Feld „Bezugsstoff je Produktmolekül“ steht sichtbar in der Karte; 2 verdoppelt die Ausbeute, 1 wird nicht gespeichert."""
    from elucida.app.i18n import T
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("syn")
    t = w.syn_tab
    pump(0.5)
    lab = t.f_per.label
    assert lab.isVisible() and lab.text() == T("syn_per") and "ref_per_product" not in w.syn_state
    row = next(i for i, r in enumerate(w.syn_state["reagents"]) if r.get("role") == "product")
    eq = next(c for c in range(t.tbl.columnCount()) if "%" in getattr(t.tbl.item(row, c), "text", str)())
    one = float(t.tbl.item(row, eq).text().strip(" %"))
    t.sp_per.setValue(2)
    t.sp_per.stepBy(-1)
    t.sp_per.stepBy(-1)
    t.sp_per.stepBy(-1)
    t.sp_per.stepBy(1)
    assert t.sp_per.value() == 1 and t.sp_per.text() == "1"        # die Knöpfe führen von 0.5 wieder auf 1
    t.sp_per.setValue(2)
    assert abs(float(t.tbl.item(row, eq).text().strip(" %")) - 2 * one) < 1.01 and w.syn_state["ref_per_product"] == 2.0
    t.sp_per.setValue(1)
    assert "ref_per_product" not in w.syn_state and float(t.tbl.item(row, eq).text().strip(" %")) == one
    report.append("Synthesis: reference molecules per product as a visible field: OK")


def charge_unit(report, out):
    """Ladung in einer anderen Einheit als C wird abgelehnt statt falsch gelesen."""
    from elucida.app import demo as DEMO
    from elucida.formats import gamry_cycling as GC
    d = Path(out) / "v210_clear_charge"
    d.mkdir(parents=True, exist_ok=True)
    DEMO.write_cycling(d, "cell", 5.0, 0.01, (1.0, 0.98), (0.99, 0.99))
    files = [p for p in sorted(d.rglob("*.DTA")) if GC.MAIN_TAG in p.read_text(encoding="latin-1")]
    assert files, list(d.rglob("*"))
    f = files[0]
    text = f.read_text(encoding="latin-1")
    GC.read_cycling(f)
    head = next(ln for ln in text.splitlines() if "\tC\t" in ln or ln.endswith("\tC"))
    f.write_text(text.replace(head, head.replace("\tC", "\tmAh", 1)), encoding="latin-1")
    try:
        GC.read_cycling(f)
    except ValueError as e:
        assert "mAh" in str(e), e
    else:
        raise AssertionError("charge in mAh read as C")
    report.append("H cell: charge in another unit than C is refused: OK")


def texts(report):
    """Methodentexte und Werte sagen, was gerechnet wurde, und nur, was angegeben ist (je mit Gegenprobe)."""
    from elucida.core import lifetime as LT
    from elucida.core import thermal as TH
    from elucida.si import lines as SI
    from elucida.tabs import ir_ea as IR
    from elucida.tabs import xray as XR
    assert "was retained" in SI.kept_text({"kept_slope": 0.1}) and "no contribution" in SI.kept_text({"kept_slope": 0.0})
    x = np.linspace(100, 200, 2001)
    area = TH.dsc_area(x, 0.5 + 1.5 * np.exp(-0.5 * ((x - 150) / 2) ** 2), 130, 170, "up", "W/g", rate_K_min=10)
    with_mass, without = TH.dsc_text(area, None, "N2", 4.25), TH.dsc_text(area, None, "N2")
    assert "sample mass of 4.25 mg" in with_mass and "sample mass" not in without and "largest deviation" in without, with_mass
    cif = {"_refine_ls_structure_factor_coef": "Fsqd", "_refine_ls_matrix_type": "full"}
    assert XR.crystal_values(cif)["method"] == "Full-matrix least-squares on *F*^{2}"
    assert XR.crystal_values({"_refine_ls_structure_factor_coef": "Fsqd"})["method"] == "Least-squares on *F*^{2}"
    assert XR.crystal_values({})["method"] == "" and XR.crystal_values({})["thr"] == ""
    assert IR.ms_line("C18H18N2O", "M+H", 279.1496, "")[0].startswith("HR-MS(+) calc.")
    assert IR.ms_line("C18H18N2O", "M+H", 279.1496, "ESI")[0].startswith("HR-MS-ESI(+) calc.")
    t = np.arange(0.0, 50.0, 0.1)
    y = np.round(1000 * np.exp(-t / 5.0) + 3)                     # ganze Zahlen, aber z. B. mV eines Oszilloskops
    auto, no = LT.fit_decay(t, y), LT.fit_decay(t, y, counts=False)
    assert auto["weighted"] and auto["chi2_red"] is not None and not no["weighted"] and no["chi2_red"] is None, (auto, no)
    report.append("Texts state mass, baseline rule, refinement and ionization only as given; lifetime data as counts or not: OK")


# ---------------------------------------------------------------------------- im Fenster
def electrode(bench, report):
    """Bezugselektrode: neue Daten ohne Annahme, alte mit Hinweis und Bestätigen; Umkehrung des Stroms wird gesagt."""
    from elucida.app.i18n import T
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    files = [dict(e) for e in w.cv_state["files"] if e["visible"]][:1]
    assert w.create_project(bench.out / "cv_new")
    w.show_tab("cv")
    w.cv_state.update(files=files, ref_mode="none")
    w.replace_tab("cv")
    t = w.cv_tab
    t.render()
    assert w.cv_state["ref_electrode"] == "" and NO_EL in t.F.cfg["xlabel"] and T("ec_ref_empty") in t.note, (t.F.cfg["xlabel"], t.note)
    assert " at " not in t.si_caption("X") and "Ag/" not in t.methods_text(), t.methods_text()
    t.ed_electrode.setText("Ag/AgCl")
    t.collect()
    t.render()
    assert "Ag/AgCl" in t.F.cfg["xlabel"] and T("ec_ref_empty") not in t.note and w.cv_state["ref_electrode_named"], t.note
    meth = t.methods_text()
    t.cb_invert.setChecked(True)
    t.collect()
    t.render()
    assert T("cv_invert_note") in t.note and "cathodic currents positive" in t.si_caption("X"), (t.note, t.si_caption("X"))
    assert t.methods_text() == meth                                # Darstellung ändert den Methodentext nie
    t.shown_convention = lambda metas: None                        # Konvention der Aufnahme nicht belegt
    assert "; current plotted with reversed sign" in t.si_caption("X"), t.si_caption("X")
    del t.shown_convention
    t.cb_invert.setChecked(False)
    t.collect()
    t.render()
    assert T("cv_invert_note") not in t.note and "cathodic currents" not in t.si_caption("X")
    # Projekt von früher: die Vorgabe steht im Zustand und ist als solche nicht zu erkennen -> bleibt, mit Hinweis
    w.cv_state.update(ref_electrode="Ag/AgNO₃")
    w.cv_state.pop("ref_electrode_named")
    w.replace_tab("cv")
    t = w.cv_tab
    t.render()
    note = T("ec_ref_unstated", axis="Ag/AgNO₃")
    assert "AgNO" in t.F.cfg["xlabel"] and note in t.note, t.note
    t.confirm_electrode()
    t.render()
    assert note not in t.note and w.cv_state["ref_electrode"] == "Ag/AgNO₃"
    report.append("CV: reference electrode only as stated, earlier default kept with a note, inverted current stated: OK")


def inverted(bench, report):
    """Strom umgekehrt gezeichnet: Tabelle, Ergebnisse und CSV bleiben gleich (Vorzeichen der Aufnahme), nur die Kurven drehen sich."""
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("cv")
    pump(0.3)
    got = []
    for on in (False, True):
        t = w.cv_tab
        t.cb_invert.setChecked(on)
        t.collect()
        t.render()
        files = t.export_to(bench.out / f"cv_sign{int(on)}")
        csv = next(f for f in files if f.name.endswith("_results.csv")).read_text(encoding="utf-8-sig")
        table = [[t.tbl_res.item(r, c).text() if t.tbl_res.item(r, c) else "" for c in range(t.tbl_res.columnCount())]
                 for r in range(t.tbl_res.rowCount())]
        got.append(([(r["ipa"], r["ipc"]) for r in t.results], table, csv, np.asarray(t.F.curves[0]["y"], float)))
    (a, b) = got
    assert a[0] and a[0] == b[0] and a[0][0][0] > 0 > a[0][0][1] and a[1] == b[1] and a[2] == b[2], (a[0], b[0])
    assert np.allclose(a[3], -b[3]), "curves not inverted"
    t.cb_invert.setChecked(False)
    t.collect()
    report.append("CV: inverted figure, table and results CSV keep the recorded sign: OK")


def sec_reference(bench, report):
    """SEC: ohne Angabe keine Elektrode, eingegebene Verschiebung mit Wert im Methodentext."""
    from elucida.app.i18n import T
    from elucida.tabs import stated as SAID
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("sec")
    w.sec_state.update(ref_from_cv=False, electrode="", e_shift=0.0, fc=False, mode="spectra")
    w.replace_tab("sec")
    t = w.sec_tab
    t.render()
    assert T("ec_ref_empty") in t.lbl_note.text() and not t.lbl_note.isHidden(), t.lbl_note.text()
    assert "Ag/" not in t.methods_text() and "Ag/" not in t.si_caption("X"), t.methods_text()
    text = SAID.entered_shift(0.45, "")
    assert NO_EL in text and "0.450 V" in text and "entered" in text, text
    st = {"k": "a"}                                                # Merker: nur eine geänderte Angabe gilt als vom Nutzer
    SAID.named(st, "k", "a")
    assert SAID.is_preset(st, "k", "a")
    SAID.named(st, "k", "b")
    assert not SAID.is_preset(st, "k", "b") and st["k_named"]
    report.append("SEC: reference electrode only as stated, entered shift given with its value: OK")


def new_data(bench, report):
    """Dateien ohne Angabe, abgelegt ohne dass ihr Tab je offen war, gespeichert und neu geöffnet: nie die frühere Vorgabe,
    nie ihr Hinweis. Bestätigt ist bestätigt, auch nach „Darstellung zurücksetzen“."""
    from elucida.app import quick_compare as QC
    from elucida.app.i18n import T
    w, data = bench.win, bench.prj / "data"
    em = bench.out / "input" / "em_new.csv"
    em.parent.mkdir(exist_ok=True)
    em.write_text("EM B,,\r\nWavelength (nm),Intensity (a.u.),\r\n" + "".join(
        f"{a:.1f},{500 * np.exp(-((a - 520) / 30) ** 2):.4f},\r\n" for a in np.arange(400.0, 701.0)), encoding="utf-8", newline="")
    prj = bench.out / "never_shown"
    w.close_project()
    assert w.create_project(prj) and w._tab_key not in ("cv", "sec", "fluo", "hrms")
    w.load_dropped([str(next((data / "cv").glob("*_100mVs.DTA")))])
    w.load_dropped([str(next((data / "hrms").glob("*.d")))])
    w.load_dropped([str(p) for p in sorted(x for x in (data / "sec").rglob("*") if x.is_file())])
    QC._load(w, "fluo_em", em)

    def check(when):
        st = {k: getattr(w, k + "_state") for k in ("cv", "sec", "fl", "hrms")}
        assert st["cv"]["files"] and st["sec"]["spec_files"] and st["fl"]["em_file"] and st["hrms"]["ms_raw"], (when, st)
        assert (st["cv"]["ref_electrode"], st["sec"]["electrode"], st["fl"]["ex"], st["hrms"]["ms_ionis"]) == ("", "", 0, ""), when
        for key, tab, want in (("cv", "cv_tab", "ec_ref_empty"), ("sec", "sec_tab", "ec_ref_empty"), ("fluo", "fl_tab", "fl_ex_missing")):
            w.show_tab(key)
            pump(0.3)
            t = getattr(w, tab)
            t.render()
            notes = "\n".join(t._notes)
            assert T("ec_ref_unstated", axis="Ag/AgNO₃") not in notes and T("fl_ex_preset") not in notes, (when, key, notes)
            if key != "sec" or t.has_potentials():
                assert T(want) in notes, (when, key, notes)
        w.show_tab("hrms")
        pump(0.3)
        assert w.hrms_tab.ionis_note != T("ms_pdf_ionis", ion="ESI"), when
    assert w.save_project()
    check("new")
    assert w.save_project()
    w.close_project()
    assert w.open_project(prj, ask=False, recent=False)
    check("opened again")
    for key, tab, st, k, old, ok in (("cv", "cv_tab", w.cv_state, "ref_electrode", "Ag/AgNO₃", "confirm_electrode"),
                                     ("fluo", "fl_tab", w.fl_state, "ex", 350.0, "confirm_ex")):
        st[k] = old                                                # Stand einer früheren Version
        st.pop(k + "_named", None)
        w.show_tab(key)
        w.replace_tab(key)
        getattr(w, tab).render()
        notes = lambda: "\n".join(getattr(w, tab)._notes)          # noqa: E731
        hint = T("ec_ref_unstated", axis="Ag/AgNO₃") if key == "cv" else T("fl_ex_preset")
        assert hint in notes(), (key, notes())
        getattr(getattr(w, tab), ok)()
        getattr(w, tab).reset_defaults()
        getattr(w, tab).render()
        assert st[k] == old and st[k + "_named"] and hint not in notes(), (key, notes())
    report.append("New data dropped on tabs never shown, saved and opened again: no earlier default, no note about it; confirmed stays: OK")


def epr_end(bench, report):
    """EPR-Zerfall auf einen Rest: ohne Endwert Hinweis, mit Endwert stimmt k; Tabelle, Unterschrift und Methodentext sagen es."""
    import re
    from elucida.app.i18n import T
    w = bench.win
    src = next(p for p in (bench.prj / "data" / "epr").iterdir() if p.suffix.lower() == ".dsc")
    assert w.open_project(bench.prj, ask=False, recent=False)
    d = bench.out / "input" / "epr"
    d.mkdir(parents=True, exist_ok=True)
    text = src.read_text("latin-1")
    raw = np.frombuffer(next(p for p in src.parent.iterdir() if p.stem == src.stem and p.suffix.lower() == ".dta").read_bytes(), "<f8")
    w.show_tab("epr")
    t, k, new = w.epr_tab, 2e-3, []
    keep = dict(w.epr_state)
    for i in range(9):
        y = raw * (0.3 + 0.7 * np.exp(-k * 120 * i))
        (d / f"end{i}.DTA").write_bytes(y.astype("<f8").tobytes())
        (d / f"end{i}.DSC").write_text(re.sub(r"(?m)^STMP", f"DATE\t01/15/26\nTIME\t12:{2 * i:02d}:15\nSTMP", text, count=1), "latin-1", newline="")
        new.append(t._new("exp", str(d / f"end{i}.DSC")))
    w.epr_state.update(entries=new, mode="intensity", int_x="time", int_method="pp", int_window="", kin_fit=True, kin_end=False,
                       kin_loss=100.0, normalize=True, bl_order=-1, smooth=0.0, exclude="")
    w.replace_tab("epr")
    t = w.epr_tab
    t.render()
    (r,) = t.iso_results
    assert "end" not in r["fit"] and r["fit"]["trend"] and T("kin_trend", what=f"{r['T']:.0f} K" if r["T"] else "data") in t.lbl_info.text(), (
        r, t.lbl_info.text())
    assert t.tbl_iso.isColumnHidden(6) and "final" not in t.methods_text(), t.methods_text()
    t.cb_end.setChecked(True)
    t.collect()
    t.render()
    (r,) = t.iso_results
    assert abs(r["fit"]["k"] / k - 1) < 0.01 and abs(r["fit"]["end"] - 0.3) < 0.005 and not r["fit"]["trend"], r
    assert not t.tbl_iso.isColumnHidden(6) and t.tbl_iso.item(0, 6).text() == "0.3", t.tbl_iso.item(0, 6).text()
    assert "I<sub>∞</sub> = 0.3," in t.si_caption("X") and "∞" in t.methods_text(), (t.si_caption("X"), t.methods_text())
    w.epr_state.clear()
    w.epr_state.update(keep)
    w.replace_tab("epr")
    report.append("EPR decay to a remainder: note without, right rate constant with a final value, table, caption and methods text: OK")


def excitation(bench, report):
    """λex: ohne Angabe keine Behauptung; alte Vorgabe bleibt mit Hinweis."""
    from elucida.app.i18n import T
    w = bench.win
    d = bench.out / "input"
    d.mkdir(exist_ok=True)
    f = d / "emission.csv"
    x = np.arange(400.0, 701.0)
    f.write_text("EM A,,\r\nWavelength (nm),Intensity (a.u.),\r\n" + "".join(
        f"{a:.1f},{500 * np.exp(-((a - 520) / 30) ** 2):.4f},\r\n" for a in x), encoding="utf-8", newline="")
    assert w.create_project(bench.out / "fl_new")
    w.show_tab("fluo")
    t = w.fl_tab
    assert t.st["ex"] == 0
    w.fl_state.update(em_file=w.import_file(str(f), "fluorescence"), em_sample="EM A")
    w.replace_tab("fluo")
    t = w.fl_tab
    t.render()
    assert T("fl_ex_missing") in t.lbl_note.text() and "ex</sub>" not in t.si_caption("X") and "350" not in t.si_caption("X"), (t.lbl_note.text(), t.si_caption("X"))
    t.sp_ex.setValue(380)
    t.collect()
    t.render()
    assert T("fl_ex_missing") not in t.lbl_note.text() and "= 380 nm" in t.si_caption("X"), t.si_caption("X")
    for k in ("ex", "ex_named"):                                   # Stand einer früheren Version: Schlüssel fehlt
        w.fl_state.pop(k)
    w.replace_tab("fluo")
    t = w.fl_tab
    t.render()
    assert t.st["ex"] == 350 and T("fl_ex_preset") in t.lbl_note.text() and "= 350 nm" in t.si_caption("X"), t.lbl_note.text()
    t.confirm_ex()
    t.render()
    assert T("fl_ex_preset") not in t.lbl_note.text() and t.st["ex"] == 350
    report.append("Fluorescence: excitation wavelength only as stated, earlier default kept with a note: OK")


def ionisation(bench, report):
    """HRMS: Rohdaten ohne Ionisierung -> nichts behauptet; gewählt steht sie in der Zeile; alte Daten behalten „ESI“."""
    from elucida.app.i18n import T
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("hrms")
    pump(0.3)
    t = w.hrms_tab
    assert t.ms_raw() is not None and not t.ms_raw().get("ionisation")
    keep = dict(w.hrms_state)
    if t.st["ms_file"]:                                            # der Bericht des Beispiels nennt sie
        assert t.ionisation(t.ms_report(), t.ms_raw())[0]
    w.hrms_state.update(ms_file=None, found="manual", found_manual=round(t._ms_vals[1], 4), ms_ionis="")
    w.replace_tab("hrms")
    t = w.hrms_tab
    t.render()
    assert t._ms_line[0].startswith("HR-MS(+)") and T("ms_ionis_none") in t.lbl_ms_warn.text(), (t._ms_line[0], t.lbl_ms_warn.text())
    assert t.ionis_note == T("ms_ionis_none")
    t.cmb_ionis.setCurrentIndex(t.cmb_ionis.findData("APCI"))
    assert t._ms_line[0].startswith("HR-MS-APCI(+)") and T("ms_ionis_none") not in t.lbl_ms_warn.text(), t._ms_line[0]
    cap = t.si_caption("X")
    assert "isotope pattern calculated for" in cap and "scan" in cap and cap.endswith("."), cap
    w.show_tab("cv")                                               # erster Export, Tab noch nie gezeichnet: dieselbe Unterschrift
    w.replace_tab("hrms")
    t = w.hrms_tab
    assert t.F is None and t.si_figure(bench.out, "X")[1][1] == cap, t.si_caption("X")
    w.show_tab("hrms")
    w.hrms_state.pop("ms_ionis")
    w.replace_tab("hrms")
    t = w.hrms_tab
    t.render()
    assert t._ms_line[0].startswith("HR-MS-ESI(+)") and T("ms_pdf_ionis", ion="ESI") in t.lbl_ms_warn.text(), t._ms_line[0]
    w.hrms_state.clear()
    w.hrms_state.update(keep)
    w.replace_tab("hrms")
    report.append("HRMS: ionization only as stated or chosen, caption says what is shown: OK")


def kinetics(bench, report):
    """UV-Vis-Kinetik im Tab: R² und Hinweis immer, Endwert nur eingeschaltet; die gespeicherte Rechnung bleibt ohne Haken."""
    import datetime as dt
    from elucida.app import demo as DEMO
    from elucida.app.i18n import T
    w = bench.win
    assert w.create_project(bench.out / "kin_new")
    d, wl = bench.out / "input", np.arange(350.0, 601.0)
    d.mkdir(exist_ok=True)
    band, t0, files = np.exp(-((wl - 450) / 30) ** 2), dt.datetime(2026, 4, 1, 9, 0, 0), []
    for i in range(9):
        a = 0.25 + 0.6 * np.exp(-0.4 * i)
        t = t0 + dt.timedelta(days=i)
        files.append(str(DEMO.cary_csv(d / f"kin{i}.csv", [("KIN-20uM", wl, a * band, f"{t:%d.%m.%Y %H:%M:%S}")])))
    w.show_tab("uvkin")
    t = w.uvkin_tab
    t.load_files(files)
    w.uvkin_state.update(view="trace", fit=True, lam=450.0)
    w.replace_tab("uvkin")
    t = w.uvkin_tab
    t.render()
    f = next(iter(t.fits.values()))
    assert "end" not in f and f["trend"] and T("kin_trend", what="20 µM") in t.lbl_note.text(), (f, t.lbl_note.text())
    assert "R" in t.methods_text() and "final absorbance" not in t.methods_text()
    t.cb_end.setChecked(True)
    t.collect()
    t.render()
    f = next(iter(t.fits.values()))
    assert abs(f["k"] * 86400 - 0.4) < 1e-3 or abs(f["k"] - 0.4) < 1e-3, f
    assert abs(f["end"] - 0.25) < 1e-3 and "approaching a final absorbance" in t.methods_text() and "⚠" not in t.lbl_note.text(), t.lbl_note.text()
    assert "final absorbance" in t.si_caption("X"), t.si_caption("X")
    report.append("UV-Vis kinetics: final value on request, R2 and a note on trends: OK")


def hcell(bench, report):
    """H-Zelle: Achse und Unterschrift sagen, worauf sich Prozent und Potential beziehen."""
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("hcell")
    pump(0.3)
    t = w.hcell_tab
    cap = t.si_caption("X")
    assert "Symmetric" not in cap and "ymmetric" not in t.methods_text(), cap
    if t.st["unit"] == "pct":
        assert "% of theoretical" in t.F.cfg["ylabel"] and "percent of the theoretical capacity" in cap, (t.F.cfg["ylabel"], cap)
    report.append("H cell: axis and caption say what the percentages refer to: OK")


def band_note(bench, report):
    """Schon ausgewertete Verbindung behält ihre Werte; der Hinweis nennt alt und neu, der Link bestimmt neu, Rückgängig geht.
    Ohne Unterschied kein Hinweis; neue Messungen gelten gleich nach der neuen Regel."""
    from elucida.app import comparison as CMP
    from elucida.app.i18n import T
    w, PRJ = bench.win, bench.PRJ

    def csv(name, left, right, top=1.0):                            # top: Faktor der konzentriertesten Lösung (gesättigt)
        rows = ["".join(f"Q {c}uM,," for c in (80, 60, 40, 20)), "Wavelength (nm),Abs," * 4]
        for i in range(len(X) - 1, -1, -1):
            rows.append("".join(f"{X[i]:.1f},{12000 * c * 1e-6 * _band(left, right)[i] * (top if c == 80 else 1):.6f}," for c in (80, 60, 40, 20)))
        f = bench.out / "input" / name
        f.parent.mkdir(exist_ok=True)
        f.write_text("\r\n".join(rows), encoding="utf-8", newline="")
        return f

    def shown():
        w.render()
        return [(int(r["lam"]), round(r["eps"])) for r in w._last[1]]

    def age(prj):                                                   # wie von einer früheren Version gespeichert
        w.close_project()
        st = PRJ.load(prj)
        assert st["eps"]["glob"].pop("band_pos") == "raw"
        PRJ.save(prj, st)
        assert w.open_project(prj, ask=False, recent=False)
        w.show_tab("eps")
        pump(0.5)
    prj = bench.out / "eps_old"
    assert w.create_project(prj) and w.open_files([csv("skew.csv", 6, 20)])
    w.show_tab("eps")
    assert shown() == [(450, 12000)] and w.lbl_eps_note.isHidden(), shown()
    g = next(iter(w.groups))
    w.series[g]["band_cutoff"] = {"450": 0.9}
    assert w.save_project()
    age(prj)
    w.series[g]["band_cutoff"] = {"452": 0.9}
    shown()
    w.layout_changed({"label_452": [0.61, 0.83]})                  # Label verschoben (wie nach dem Ziehen)
    old = shown()
    assert w.lbl_eps_note.isVisibleTo(w) and w.lbl_eps_note.width() > 200, "note not on screen"
    note = w.lbl_eps_note.text()
    assert old == [(452, 11940)] and T("band_pos_again") in note and "452 → 450 nm" in note and "11940" in note and "12000" in note, (old, note)
    assert "positions on this curve were used" in w.eps_methods_text()
    assert w.save_project() and "band_pos" not in PRJ.load(prj)["eps"]["glob"]            # Anschauen und Speichern ändert nichts
    assert CMP._eps_entry(w).get("band_old") is True
    pump(0.6)
    w.lbl_eps_note.linkActivated.emit("band_pos")
    pump(0.3)
    assert shown() == [(450, 12000)] and w.lbl_eps_note.isHidden() and w.series[g]["band_cutoff"] == {"450": 0.9}, (shown(), w.series[g])
    assert w.F.ann_items["label_450"].xyann == (0.61, 0.83) and "label_452" not in str(w.series[g]["layout"]), w.series[g]["layout"]
    assert "set to the maximum of the unsmoothed spectrum" in w.eps_methods_text() and "band_old" not in CMP._eps_entry(w)
    w.undo()
    pump(0.6)
    assert shown() == old and not w.lbl_eps_note.isHidden() and w.series[g]["band_cutoff"] == {"452": 0.9}
    w.redo()
    pump(0.6)
    assert shown() == [(450, 12000)] and w.lbl_eps_note.isHidden()
    prj = bench.out / "eps_cut"                                    # eigene Grenze 0.8 nimmt die gesättigte Lösung heraus
    assert w.create_project(prj) and w.open_files([csv("bent.csv", 6, 20, 0.9)]) and w.save_project()
    w.show_tab("eps")
    assert shown()[0][1] < 11500, shown()
    age(prj)
    g = next(iter(w.groups))
    w.series[g]["band_cutoff"] = {"452": 0.8}
    assert shown() == [(452, 11940)] and [r[3].split(" ")[0] for _g, _s, rows in w.band_changes() for r in rows] == ["12000"], w.band_changes()
    w.lbl_eps_note.linkActivated.emit("band_pos")                   # angekündigt = danach gezeigt
    assert shown() == [(450, 12000)] and w.series[g]["band_cutoff"] == {"450": 0.8}, (shown(), w.series[g])
    prj = bench.out / "eps_same"                                   # symmetrische Bande: nichts zu melden
    assert w.create_project(prj) and w.open_files([csv("even.csv", 15, 15)]) and w.save_project()
    age(prj)
    assert shown() == [(450, 12000)] and w.lbl_eps_note.isHidden() and "band_pos" not in w.glob
    assert w.open_files([csv("skew2.csv", 6, 20)]) and shown() == [(450, 12000)] and w.glob["band_pos"] == "raw"
    report.append("Band position: saved evaluation kept, note with old and new values, determine again, undo, none without a change: OK")


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        if b is None:
            b = Bench(Path(out) / "v210_clear_exp", pub)
        return b
    try:
        with section:
            # v210_clear_exp: Zerfall erster Ordnung mit Endwert
            first_order(report)
        with section:
            # v210_clear_exp: Lage der ε-Banden (Rechnung, Text)
            band_position(report)
        with section:
            # v210_clear_exp: Ausbeute je Produktmolekül
            yields(report)
        with section:
            # v210_clear_exp: Methodentexte nur mit Angaben
            texts(report)
        with section:
            # v210_clear_exp: Ladung in anderer Einheit
            charge_unit(report, out)
        with section:
            # v210_clear_exp: Bezugselektrode
            electrode(bench(), report)
        with section:
            # v210_clear_exp: umgekehrter Strom
            inverted(bench(), report)
        with section:
            # v210_clear_exp: SEC ohne Angabe der Elektrode
            sec_reference(bench(), report)
        with section:
            # v210_clear_exp: neue Daten, Tab nie gezeigt
            new_data(bench(), report)
        with section:
            # v210_clear_exp: EPR-Zerfall mit Endwert
            epr_end(bench(), report)
        with section:
            # v210_clear_exp: Anregungswellenlänge
            excitation(bench(), report)
        with section:
            # v210_clear_exp: Ionisierung
            ionisation(bench(), report)
        with section:
            # v210_clear_exp: UV-Vis-Kinetik im Tab
            kinetics(bench(), report)
        with section:
            # v210_clear_exp: H-Zelle
            hcell(bench(), report)
        with section:
            # v210_clear_exp: Synthese, Feld für die Ausbeute
            yield_field(bench(), report)
        with section:
            # v210_clear_exp: Lage der ε-Banden (Hinweis, Neu bestimmen)
            band_note(bench(), report)
    finally:
        if b is not None:
            b.close()
