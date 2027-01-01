"""elucida/selftest_nmrstack.py - Selbsttest-Gruppe „nmrstack“: 1D-NMR-Spektren mehrerer Verbindungen gestapelt (Projektseite
„Vergleich“). Erfundene Daten, eigenes Fenster mit der neuen Oberfläche. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.selftest_exports import Bench, pump


def add_13c(bench, project="S4", solvent="DMSO"):
    """Erfundenes ¹³C-Spektrum mit bestätigter Phase und Referenz in die Projektdatei einer Verbindung schreiben."""
    from elucida.formats import bruker_nmr as BN
    from elucida.tabs import nmr as NMR
    d = bench.pub / project
    exp = BN.make_test_1d(d / "data" / "nmr" / "1D" / "carbon", [(150.2, 0.6, 1.0), (128.4, 1.0, 1.0), (21.3, 0.8, 1.0)], nucleus="13C",
                          bf1=125.76, o1p=100.0, sw_ppm=240.0, td=16384, si=16384, solvent=solvent)
    ds = NMR.raw_dataset(exp)
    st = bench.PRJ.load(d)
    st["nmr"]["spectra"].append(dict(
        uid="carbon01", file=str(exp), bruker=str(exp), procno=1, nuclei=["13C"], kind="1D", temp=298.0, solvent=solvent,
        source="bruker", params=NMR.acq_params(exp),
        proc=dict(NMR.raw_proc_defaults(ds), phase_ok=True, ref=-0.2, ref_status="confirmed", ref_src="click", ref_target=128.2)))
    bench.PRJ.save(d, st)


def page(bench):
    """Vergleichsseite des Projekts, Verbindungen neu gelesen."""
    cp = bench._publication()
    cp.read_records()
    return cp


def fresh(bench):
    cp = page(bench)
    cp.add("nmr")
    pump(0.5)
    return cp, cp.tab


def same_as_tab(bench, report):
    """Ohne Tab gerechnet = im Tab gerechnet: Punkt für Punkt, Achse mit Referenz."""
    from elucida.app import comparison as CMP
    from elucida.tabs import nmr_compare as NC
    bench._publication()
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("nmr")
    pump(0.5)
    t = w.nmr_tab
    own = [s for s in t.spectra() if NC.own_1d(s)]
    assert len(own) == 3
    lines = {}
    for s in own:
        ds = t.raw_ds(s)
        lines[s["uid"]] = (np.asarray(ds["ax"]) + s["proc"]["ref"], t.raw_y(s, ds)["y"].copy(), t.solvent_ranges(s, ds))
    rec = CMP.read_compound(bench.prj)
    got = {s["uid"]: NC.spectrum_curve(s, {}) for s in CMP.nmr_specs(rec, "1H")}
    assert set(got) == set(lines)
    for u, (x, y, out) in lines.items():
        assert np.array_equal(got[u]["x"], x) and np.array_equal(got[u]["y"], y) and len(got[u]["solvent"]) == len(out), u
    assert [NC.why_not(s) for s in rec["nmr1d"]].count("open") == 1 and "raw" in [NC.why_not(s) for s in rec["nmr1d"]]
    x, y = lines[own[0]["uid"]][:2]
    a, b = NC.thin(x, y, (9.0, 0.0))
    at = (x <= 9.0) & (x >= 0.0)
    assert len(a) < 10000 < at.sum() and b.max() == y[at].max() and b.min() == y[at].min() and np.isin(a, x).all()
    report.append("NMR stack: curve computed without the tab equals the tab point by point, thinned display keeps every extreme: OK")


def stack(bench, report):
    """Neue Vergleichsart: Kern, Auswahl, Ordnen, Versatz, fallende Achse, Beschriftung; was fehlt, steht mit Grund da."""
    from elucida.app import comparison as CMP
    from elucida.tabs import nmr_compare as NC
    bench._publication()
    add_13c(bench)
    cp, t = fresh(bench)
    built = [k for k in ("nmr",) if bench.win._built(k)] if bench.win.project_dir is None else []
    assert not built, "NMR-Tab für den Vergleich gebaut"
    assert t.nuclei() == ["1H", "13C"] and t.st["nucleus"] == "1H" and CMP.default_chapter(cp.item) == "nmr"
    t.cb["scale"].setChecked(False)
    pump(0.5)
    rows, out, errors = t.rows()
    assert [r[1]["name"] for r in rows] == ["S3", "S4"] and out == {"cmp_nmr_image": ["S2"]} and not errors
    assert any("S2" in n and "MNova" in n for n in t._notes), t._notes
    s2 = next(m for m in t.members() if m["dir"] == "S2")
    assert t.none_text(s2) == T("cmp_nmr_none_image")
    ax = t.F.ax
    assert ax.xaxis_inverted() and ax.get_xlim()[1] <= 0.05 and ax.get_xlim()[0] >= 8.5
    assert "\\mathcal{" in ax.get_xlabel() and "mathtt" not in ax.get_xlabel(), ax.get_xlabel()      # delta steil
    lift = [float(np.median(c["y"] - c["val"])) for c in t.F.curves]
    top = max(float(r[3]["y"].max()) for r in rows)
    assert abs(lift[0] - t.st["stack_gap"] * top) < 1e-6 * top and lift[1] == 0
    assert all(len(c["x"]) < 10000 for c in t.F.curves)      # Bildschirm ausgedünnt
    # Hinweis abschaltbar: die Verbindung hat keinen Chip, also im Menü „+ Verbindung“
    from PySide6.QtWidgets import QMenu
    menu = QMenu()
    t.fill_add_menu(menu)
    act = [a for a in menu.actions() if a.text() == T("cmp_drop_note", name="S2")]
    assert len(act) == 1, [a.text() for a in menu.actions()]
    act[0].trigger()
    pump(0.3)
    assert not s2["on"] and not t.rows()[1] and not any("S2" in n for n in t._notes), t._notes
    t.set_on(s2, True)
    pump(0.3)
    # zweite Messung derselben Verbindung: das nächste bestätigte Spektrum, unterscheidbar beschriftet
    s3 = next(m for m in t.members() if m["dir"] == "S3")
    t.more_measurement(s3)
    pump(0.8)
    names = [r[1]["name"] for r in t.rows()[0]]
    assert len(names) == 3 and len(set(names)) == 3 and sum("K" in n for n in names) == 2, names
    t.move_item(0, 2)
    pump(0.6)
    assert [r[1]["name"] for r in t.rows()[0]] == names[1:] + names[:1]
    # das unbestätigte wird genannt, nie gezeigt
    m = t.members()[-1]
    open_ = next(s for s in cp.records["S3"]["nmr1d"] if NC.why_not(s) == "open")
    keep, m["nmr"] = m["nmr"], {"1H": open_["uid"]}
    t.render()
    assert len(t.F.curves) == 2 and any(T("cmp_nmr_open", names="").strip() in n for n in t._notes), t._notes
    m["nmr"] = keep
    # Beschriftung
    for k in ("solvent", "freq"):
        t.cb[k].setChecked(True)
    pump(0.6)
    ticks = [x.get_text() for x in t.F.ax2.get_yticklabels()]
    assert len(ticks) == 3 and all("CDCl$_{3}$" in x and "500 MHz" in x for x in ticks), ticks
    cap = t.si_caption("")
    assert "from top to bottom" in cap and "500 MHz" in cap and "CDCl<sub>3</sub>" in cap and "Elucida" not in cap, cap
    # eigener Bereich je Kern; nur Spektren dieses Kerns
    t.set_axis("x", [8.0, 6.0])
    pump(0.6)
    assert tuple(t.F.ax.get_xlim()) == (8.0, 6.0)
    t.cmb_nuc.setCurrentIndex(t.cmb_nuc.findData("13C"))
    pump(0.8)
    assert [r[1]["name"] for r in t.rows()[0]] == ["S4"] and t.F.ax.get_xlim()[0] > 150 and "13" in t.F.ax.get_xlabel().translate(
        str.maketrans("¹³", "13")), t.F.ax.get_xlabel()
    t.cmb_nuc.setCurrentIndex(t.cmb_nuc.findData("1H"))
    pump(0.8)
    assert tuple(t.F.ax.get_xlim()) == (8.0, 6.0)
    t.set_axis("x", None)
    t.sp_gap.setValue(0.0)
    pump(0.8)
    assert t.F.legend is not None and len({float(np.median(c["y"] - c["val"])) for c in t.F.curves}) == 1
    cp.save()
    report.append("NMR stack: nucleus, choice, order, offset, falling axis with its own range per nucleus, labels, refusals with reason: OK")


def scaling(bench, report):
    """Faktor je Spektrum: gezeigter oder eigener Bereich, ohne Lösungsmittel, eigener Faktor, aus; steht überall gleich."""
    cp, t = fresh(bench)
    assert t.st["scale"] and t.st["scale_skip"]
    parts, window, data, out = t.scaled(t.rows()[0])
    lim, = parts
    assert window == parts and len(data) == 2 and not out
    for d, c in zip(data, t.F.curves):
        x, y = d["c"]["x"], d["c"]["y"]
        at = (x >= lim[1]) & (x <= lim[0])
        for a, b in d["skip"]:
            at &= (x < a) | (x > b)
        assert d["skip"] and any(a < 7.26 < b for a, b in d["skip"])
        assert abs(d["f"] * np.abs(y[at]).max() - 1) < 1e-12
        off = np.median(c["y"] - c["val"] * d["f"])
        assert np.allclose(c["y"], c["val"] * d["f"] + off, atol=1e-9) and np.isin(c["val"], y).all()   # Messwerte unverändert
    # nur das Lösungsmittel im Bereich: ohne es bleibt Rauschen, daraus entsteht kein Faktor
    t.cb_sauto.setChecked(False)
    pump(0.3)
    assert (t.sp_sfrom.value(), t.sp_sto.value()) == tuple(round(v, 2) for v in lim)
    t.sp_sfrom.setValue(8.0)
    t.sp_sto.setValue(6.0)
    pump(0.8)
    own = t.scaled(t.rows()[0])
    assert own[1] == [[8.0, 6.0]] and own[2][0]["f"] > 1.5 * data[0]["f"], (own[1], own[2][0]["f"], data[0]["f"])
    assert "between 8.00 and 6.00 ppm, excluding the solvent signal (" in t.si_caption(""), t.si_caption("")
    assert t.F.ax.get_ylim()[1] >= own[2][0]["hi"]
    t.sp_sfrom.setValue(5.9)
    t.sp_sto.setValue(5.2)
    pump(0.8)
    assert t.F is None and any(T("cmp_nmr_empty", names="S3, S4") == n for n in t._notes), t._notes
    # eigener Faktor zusätzlich
    t.cb_sauto.setChecked(True)
    pump(0.8)
    t._select(next(m for m in t.members() if m["dir"] == "S4"))
    t.sp_factor.setValue(2.5)
    pump(0.8)
    more = t.scaled(t.rows()[0])[2]
    assert abs(more[1]["f"] - 2.5 * data[1]["f"]) < 1e-12 * more[1]["f"] and more[0]["f"] == data[0]["f"]
    cap, meth = t.si_caption(""), t.methods_text()
    assert "has the same height in each; in addition" in cap and "multiplied by 2.5 (<b>S4</b>)" in cap, cap
    assert "and multiplied by 2.5 (S4)" in meth and "Fourier transformed" in meth and "referenced to" in meth and "Elucida" not in meth, meth
    assert meth.split("\n\n")[0].startswith("\u00b9H NMR spectra of S3 and S4 (500 MHz, CDCl\u2083"), meth
    t.right_tabs.setCurrentWidget(t.si_page)
    pump(0.4)
    assert t.lbl_methods.text() and "multiplied by 2.5" in t.lbl_methods.text() and t._methods_actions[1].isHidden()
    t.right_tabs.setCurrentIndex(0)
    from elucida.app.nmr_stack import power
    assert all(power(d["f"]) in meth for d in more) and power(3.142e-9) == "3.142 × 10\u207b\u2079" and power(2.5) == "2.5"
    # aus: Intensität wie verarbeitet
    t.sp_factor.setValue(1.0)
    t.cb["scale"].setChecked(False)
    pump(0.8)
    assert all(d["f"] == 1.0 for d in t.scaled(t.rows()[0])[2]) and "not scaled" in t.si_caption("") and "not scaled" in t.methods_text()
    assert "factor" not in next(m for m in t.members() if m["dir"] == "S4")
    cp.save()
    report.append("NMR stack: scaling to the highest signal of the shown or an own range without the solvent, own factor, noise refused, text: OK")


def export(bench, report):
    """Alle Formate, CSV mit jedem Messpunkt und Faktor, Gesamt-SI, SI-Aufbau (Kapitel NMR) und Feld einer Zusammenstellung."""
    import csv
    from elucida.app import comparison as CMP
    from elucida.app import project as PRJ
    cp, t = fresh(bench)
    files, bad = bench.export("all", bench.pub)
    assert not bad, bad
    assert {".pdf", ".svg", ".png", ".pptx", ".csv", ".xlsx", ".docx"} <= {p.suffix for p in files}, files
    data = t.scaled(t.rows()[0])[2]
    path = next(p for p in files if p.name.endswith("_data.csv"))
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    assert len(rows) - 1 == len(data[0]["c"]["x"]) == 65536
    for k, d in enumerate(data):
        got = np.array([[float(r[2 * k]), float(r[2 * k + 1])] for r in rows[1:]])
        assert np.allclose(got[:, 0], d["c"]["x"], rtol=0, atol=1e-8) and np.allclose(got[:, 1], d["c"]["y"], rtol=1e-9)   # Rohwerte
        assert rows[0][2 * k].startswith(d["rec"]["name"] + ": ") and f"factor in the figure {d['f']:.6g})" in rows[0][2 * k + 1], rows[0]
    text = next(p for p in files if p.name.endswith("_methods.txt")).read_text(encoding="utf-8")
    assert "the resulting factors are" in text and "`" not in text, text
    # Gesamt-SI: Kapitel NMR, Bild und Unterschrift; das nicht gezeigte Spektrum steht in der Meldung
    cp.item["si"] = {"on": True}
    cp.save()
    w, told = bench.win, []
    keep = w.skip_part
    w.skip_part = lambda ex, *a, **k: told.append(str(ex))
    try:
        out = PRJ.work_dir(bench.pub, "si", "test_nmr")
        got = CMP.si_blocks(w, bench.pub, out, {"nmr"})
    finally:
        w.__dict__.pop("skip_part", None)
    assert w.skip_part == keep
    assert [k for k, _bl in got] == ["nmr"] and [b[0] for b in got[0][1]] == ["image", "figcap"], got
    assert "NMR spectra of <b>S3</b> and <b>S4</b>" in got[0][1][1][1] and any("S2" in x for x in told), (got[0][1][1], told)
    # SI-Aufbau: Zeile im Kapitel NMR, und das Dokument der Gesamt-SI enthält Bild und Unterschrift
    from elucida.app import si_doc as SIDOC
    ref = "|cmp:" + cp.item["uid"]
    assert [i.chapter for i in SIDOC.project_items(bench.pub, main=w) if i.ref == ref] == ["nmr"]
    assert [ch.key for ch in SIDOC.project_rows(bench.pub, {"nmr"}, w) if any(r.id == ref for r in ch.rows)] == ["nmr"]
    blocks, _rep = SIDOC.Collector(w, bench.pub, [], {"nmr"}).blocks()
    assert any(b[0] == "figcap" and "NMR spectra of <b>S3</b> and <b>S4</b>" in b[1] for b in blocks), blocks
    # Feld einer Zusammenstellung
    uid = cp.item["uid"]
    cp.add("panels")
    pump(0.5)
    cp.tab.add_panel(uid)
    pump(1.0)
    assert cp.tab.F is not None and len(cp.tab.F.boxes) == 1, cp.tab._notes
    cp.save()
    report.append("NMR stack: every format, CSV with all raw points and the factor, project SI in the NMR chapter, panel of a composite figure: OK")


def breaks(bench, report):
    """Unterbrochene Achse: Skala hin und zurück, keine Linie über der Lücke, Faktor nur aus den gezeigten Teilen, Texte, Export,
    Rückgängig; ohne Bereiche dasselbe Bild wie vorher."""
    import re
    from elucida.app import comparison as CMP
    from elucida.core import broken_axis as BRK
    from elucida.tabs import nmr_compare as NC
    cuts, lim = [{"lo": 4.0, "hi": 6.0}, {"lo": 7.6, "hi": 8.2}], (9.0, 1.0)
    fwd, inv = BRK.scale(cuts, lim)
    x = np.linspace(9.0, 1.0, 801)
    assert np.allclose(inv(fwd(x)), x, atol=1e-9) and (np.diff(fwd(x)) < 0).all()
    assert BRK.shown(cuts, lim) == [(1.0, 4.0), (6.0, 7.6), (8.2, 9.0)]
    a, b = (np.diff(fwd(np.array(p)))[0] / (p[1] - p[0]) for p in ((1.0, 4.0), (6.2, 7.0)))
    assert abs(a - b) < 1e-9                                 # ein Massstab
    cx, cy = BRK.clip(x, np.ones_like(x), cuts, lim, (0.0, 2.0))
    ok = np.isfinite(cy)
    assert BRK.inside(cx[ok], cuts).all() and not any(ok[k] and ok[k + 1] and abs(cx[k] - cx[k + 1]) > 0.1 for k in range(len(cx) - 1))
    assert NC.break_at((9.0, 0.0), [8.4, 7.2, 2.0]) == (2.0 + 0.15 * 5.2, 7.2 - 0.15 * 5.2) and NC.break_at((9.0, 0.0), [5.0]) == (3.0, 6.0)

    cp, t = fresh(bench)
    s3 = next(m for m in t.members() if m["dir"] == "S3")
    t.more_measurement(s3)
    pump(1.0)

    def picture():
        F = t.build(None)
        F.fig.canvas.draw()
        return np.asarray(F.fig.canvas.buffer_rgba()).copy()
    was, whole = picture(), t.scaled(t.rows()[0])[2]
    assert t.F.ax.get_xscale() == "linear" and not t.parts_own() and "broken" not in t.si_caption("") + t.methods_text()
    t.show_topic("axes")
    t.b_break.click()                                        # eine Unterbrechung im breitesten leeren Stück
    pump(1.0)
    parts = t.parts_own()
    assert len(parts) == 2 and parts[0][0] > parts[0][1] > parts[1][0] > parts[1][1], parts
    assert all(NC.within(np.array([p for p, _h in d["c"]["lines"] if parts[1][1] <= p <= parts[0][0]]), parts).all() for d in whole)
    assert len(t.parts_list.rows) == 2 and not t.can_range("x") and t.can_range("y")
    # Teile ohne das höchste Signal: der Faktor kommt nur aus dem Gezeigten
    row = t.parts_list.rows[1]
    row.hi.setValue(2.8)
    pump(1.0)
    parts = t.parts_own()
    assert parts[1][0] == 2.8
    got, window, data, out = t.scaled(t.rows()[0])
    assert got == window == parts and len(data) == 3 and not out
    for d, d0 in zip(data, whole):
        at = NC.within(d["c"]["x"], parts)
        for lo, hi in d["skip"]:
            at &= (d["c"]["x"] < lo) | (d["c"]["x"] > hi)
        assert abs(d["f"] * np.abs(d["c"]["y"][at]).max() - 1) < 1e-12 and d["f"] > 1.2 * d0["f"]
    ax = t.F.ax
    gap = (parts[1][0] + 1e-6, parts[0][1] - 1e-6)
    for ln in ax.lines:                                      # auch in den Dateien läuft nichts quer
        px, py = np.asarray(ln.get_xdata(), float), np.asarray(ln.get_ydata(), float)
        ok = np.isfinite(px) & np.isfinite(py)
        assert not ((px[ok] > gap[0]) & (px[ok] < gap[1])).any()
        assert not (ok[:-1] & ok[1:] & (np.minimum(px[:-1], px[1:]) <= gap[0]) & (np.maximum(px[:-1], px[1:]) >= gap[1])).any()
    for v in (8.43, 6.65, 2.34):                             # Bildschirmposition und zurück: echte ppm
        p = ax.transData.transform((v, 0))
        assert abs(ax.transData.inverted().transform(p)[0] - v) < 1e-9 and t.hover_text(v, None, "") == f"\u03b4 {v:.3f} ppm"
    assert t.hover_text(sum(gap) / 2, None, "") == ""
    ticks = [v for v in ax.xaxis.get_majorticklocs() if parts[1][1] <= v <= parts[0][0]]
    assert all(any(lo <= v <= hi for v in ticks) for hi, lo in parts) and BRK.inside(ticks, t.F.cfg["x_breaks"]).all(), ticks
    t.F.fig.canvas.draw()
    boxes = sorted((q.label1.get_window_extent() for q in ax.xaxis.get_major_ticks() if q.label1.get_text() and q.label1.get_visible()),
                   key=lambda q: q.x0)
    assert all(p.x1 < q.x0 for p, q in zip(boxes, boxes[1:]))
    shown = f"{parts[0][0]:.2f}\u2013{parts[0][1]:.2f} and {parts[1][0]:.2f}\u2013{parts[1][1]:.2f} ppm"
    cap, meth = t.si_caption(""), t.methods_text()
    assert f"Shown: {shown}; the axis is broken between these ranges" in cap and "highest signal in the ranges shown" in cap, cap
    assert f"the ranges {shown} at the same scale; the axis is broken" in meth, meth
    # Export: alle Punkte in der CSV, in der SVG kein Strich quer; Zusammenstellung und Gesamt-SI
    files, bad = bench.export("all", bench.pub)
    assert not bad, bad
    table = next(p for p in files if p.name.endswith("_data.csv")).read_text(encoding="utf-8-sig").splitlines()
    assert len(table) - 1 == 65536 and table[0].count("factor in the figure") == 3
    svg = next(p for p in files if p.suffix == ".svg").read_text(encoding="utf-8")
    long_ = [d for d in re.findall(r'<path d="([^"]+)"', svg) if d.count("L") > 60]
    assert len(long_) == 3, len(long_)
    for d in long_:
        runs = sorted((np.array(re.findall(r"(-?[\d.]+) (-?[\d.]+)", r), float) for r in d.split("M")[1:]), key=lambda r: r[0, 0])
        assert len(runs) == 2 and runs[1][:, 0].min() - runs[0][:, 0].max() > 2.0, [r[[0, -1]] for r in runs]     # Lücke in pt
    cp.item["si"] = {"on": True}
    cp.save()
    blocks = CMP.si_blocks(bench.win, bench.pub, bench.pub / "si_test", {"nmr"})      # samt den Vergleichen davor
    assert any(q[0] == "figcap" and "broken between" in q[1] for _k, bl in blocks for q in bl), blocks
    # überlappende Bereiche: zusammengefasst und gesagt; ein einzelner ist wieder der gewöhnliche Bereich
    told, keep = [], t.tell
    t.tell = lambda text, *a, **k: told.append(text)
    t._store_parts([(9.0, 6.0), (2.0, 0.0), (6.5, 5.0)])
    assert t.parts_own() == [(9.0, 5.0), (2.0, 0.0)] and told == [T("cmp_nmr_merged", r="9.00\u20135.00 and 2.00\u20130.00")], told
    t._part_in(0, (4.0, 5.0))                                # verkehrt herum: nicht übernommen, Grund genannt
    assert t.parts_own()[0] == (9.0, 5.0) and len(told) == 2
    t.tell = keep
    pump(1.0)
    cp.undo(-1)
    pump(1.0)
    t = cp.tab
    assert t.parts_own() == parts, t.parts_own()
    cp.undo(1)
    pump(1.0)
    t = cp.tab
    assert t.parts_own() == [(9.0, 5.0), (2.0, 0.0)]
    t.st["nucleus"] = "13C"                                  # je Kern getrennt
    assert not t.parts_own()
    t.st["nucleus"] = "1H"
    t._store_parts(t.parts_own()[:1])
    pump(1.0)
    assert not t.parts_own() and t.axes_own()["x"] == [9.0, 5.0] and t.F.ax.get_xscale() == "linear"
    t._store_parts([])
    pump(1.0)
    assert "axes" not in t.st and np.array_equal(picture(), was)     # wie vorher, Bildpunkt für Bildpunkt
    # Zusammenstellung: das Feld zeigt dieselben Bereiche
    # Struktur neben der eigenen Kurve: von oben nach unten wie die Spektren, Platz auch zwischen den Kurven
    t.cb["structures"].setChecked(True)
    pump(1.0)
    imgs = t.figure_spec()[0]["images"]
    ys = np.linspace(0.0, 0.9, 91)
    at = [ys[int(np.argmin([float(im["prefer"](0.7, v, 0.2, 0.1)) for v in ys]))] for im in imgs]
    assert len(imgs) == 2 and all(im["between"] for im in imgs) and at[0] - at[1] > 0.3, at
    t.cb["structures"].setChecked(False)
    t.set_parts([(9.0, 6.0), (3.5, 2.0)])
    pump(1.0)
    cp.save()
    uid = cp.item["uid"]
    cp.add("panels")
    pump(0.5)
    cp.tab.add_panel(uid)
    pump(1.0)
    assert len(cp.tab.F.boxes) == 1 and "broken between" in cp.tab.si_caption(""), cp.tab.si_caption("")
    report.append("NMR stack: broken axis, ppm to position and back, empty gap, factor from the shown ranges, texts, export, undo, no ranges = same picture: OK")


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "nmrstack", pub)
        return b
    try:
        with section:
            # nmrstack: Kurve ohne Tab
            same_as_tab(bench(), report)
        with section:
            # nmrstack: Vergleichsart gestapelt
            stack(bench(), report)
        with section:
            # nmrstack: Skalierung
            scaling(bench(), report)
        with section:
            # nmrstack: Export und SI
            export(bench(), report)
        with section:
            # nmrstack: unterbrochene Achse
            breaks(bench(), report)
    finally:
        if b is not None:
            b.close()
