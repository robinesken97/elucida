"""elucida/selftest_v210_cmp.py - Selbsttest-Gruppe „v210_cmp“: weitere Vergleiche (Spalten der Eigenschaftstabelle, Kurven aller
Messarten, Größe gegen Größe, Energieschema, Strukturüberlagerung). Erfundene Daten, eigenes Fenster mit der neuen Oberfläche.
Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

from elucida.selftest_exports import Bench, pump


def page(bench):
    """Vergleichsseite des Projekts (S2, S3, S4), Verbindungen neu gelesen."""
    cp = bench._publication()
    cp.read_records()
    return cp


def fresh(bench, kind, **st):
    """Neuer Vergleich mit aktuellem Stand aller Verbindungen."""
    cp = page(bench)
    cp.add(kind)
    pump(0.4)
    if st:
        for k, v in st.items():
            cp.item["st"][k] = v
        cp.build()
        pump(0.4)
    if not cp.tab.btn_refresh.isHidden():
        cp.refresh_snapshots()
        pump(0.6)
    return cp, cp.tab


def words(docx):
    """Text einer Word-Datei am Stück."""
    import html
    import zipfile
    with zipfile.ZipFile(docx) as z:
        return html.unescape("".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", z.read("word/document.xml").decode("utf-8"))))


def table(*keys):
    return {"cols": [{"id": f"c{i}", "kind": "auto", "key": k, "group": ""} for i, k in enumerate(keys)], "rows": [], "cells": {}, "transpose": False}


def columns(bench, report):
    """Quantenausbeute, Lebensdauer, Kapazitätsverlust, HOMO-LUMO-Abstand: Text wie im Tab, nachgerechnet; alte Projekte unverändert."""
    from elucida.app import comparison as CMP
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.hcell_state.update(fade="lin", fade_last=0)
    for k in ("hcell", "fluo", "dft"):
        w.show_tab(k)
        pump(0.5)
    w.save_project()
    row, head, _kind, _phi = w.fl_tab.tau.props()
    h = w.hcell_tab
    sums = [[h.tbl_sum.item(r, c).text() for c in range(h.tbl_sum.columnCount())] for r in range(h.tbl_sum.rowCount())]
    r0 = h.evaluate()[0]
    ends = {x["cycle"]: x["end_s"] for x in r0[1]["halves"] if x["kind"] == "discharge"}
    out_ = {r0[3]["skipped"], r0[3]["aborted"]}
    pts = [(x["cycle"], x["q_dis"]) for x in r0[2] if x["cycle"] not in out_ and x["q_dis"] is not None]
    dft = [e for e in w.dft_state["entries"]]
    text = Path(dft[0]["file"]).read_text(encoding="utf-8", errors="replace")
    keys = ("fx_phi", "fx_tau", "hx_cycle", "hx_day", "hx_r2", "hx_fit", "dft_homo", "dft_lumo", "dx_gap")
    cp, t = fresh(bench, "table", table=table(*keys))
    got = {n: dict(zip(keys, [v[0] for v in vals])) for _k, n, vals in t.logical()[2]}
    v = got["S3"]
    assert v["fx_phi"] == str(row[3]) and v["fx_tau"] == f"{row[4]} ns" and "ns" in head, (v, row, head)
    assert v["hx_cycle"] in sums[0] and v["hx_day"] in sums[0] and v["hx_r2"] in sums[0], (v, sums)
    # unabhängig: numpy-Regression gegen die Zyklusnummer und gegen die Zeit, Bezug = Fitwert am ersten Zyklus
    for key, x in (("hx_cycle", [p[0] for p in pts]), ("hx_day", [ends[p[0]] / 86400 for p in pts])):
        (b, a), cov = np.polyfit(x, [p[1] for p in pts], 1, cov=True)
        ref = a + b * x[0]
        loss, se = (float(s) for s in v[key].split(" ± "))
        dec = len(v[key].split("± ")[1].split(".")[1])
        assert abs(loss + 100 * b / ref) <= 0.51 * 10 ** -dec and abs(se - 100 * np.sqrt(cov[0][0]) / ref) <= 0.51 * 10 ** -dec, (key, v[key], b, ref)
    assert v["hx_fit"] == f"linear, cycles {pts[0][0]}–{pts[-1][0]}", v
    # Abstand aus der Ausgabe selbst: letzter Block „ORBITAL ENERGIES“
    rows = re.findall(r"^\s*(\d+)\s+([012]\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s*$", text[text.rfind("ORBITAL ENERGIES"):], re.M)
    occ = [float(r[3]) for r in rows if float(r[1]) > 1]
    vir = [float(r[3]) for r in rows if float(r[1]) == 0]
    assert abs(float(v["dx_gap"]) - (min(vir) - max(occ))) <= 0.00501, (v["dx_gap"], min(vir), max(occ))
    assert {k for k, x in got["S2"].items() if x} == {"dft_homo", "dft_lumo", "dx_gap"}, got["S2"]      # S2: nur eine Rechnung, Rest leer
    foot = t.foot_notes()
    assert len(foot) == 3 and "biexponential" in foot[0] and "standard errors" in foot[1] and "B3LYP" in foot[2] and not t.lbl_foot.isHidden(), foot
    files, bad = bench.export("all", bench.pub)
    assert not bad, bad
    doc = words(next(f for f in files if f.suffix == ".docx"))
    assert "difference of the calculated orbital energies" in doc and "standard errors from the fit" in doc, doc
    # von Hand überschrieben: nicht mehr der Wert des Tabs, also auch keine Fußnote dazu
    k3 = next(m["key"] for m in t.members() if t.rec(m)["name"] == "S3")
    k4 = next(m["key"] for m in t.members() if t.rec(m)["name"] == "S4")
    k2 = next(m["key"] for m in t.members() if t.rec(m)["name"] == "S2")
    t.tb["cells"].update({f"{k}|c8": "3.1" for k in (k2, k3, k4)})
    assert len(t.foot_notes()) == 2
    # Projekt aus 2.0 (Stand ohne die neuen Schlüssel): bisherige Spalten gültig, die neuen melden „fehlt“ statt leer zu bleiben
    p = CMP.snapshot_path(bench.prj)
    full = p.read_text(encoding="utf-8")
    old = json.loads(full)
    old["tabs"] = {k: e for k, e in old["tabs"].items() if k in CMP.SOURCES}
    p.write_text(json.dumps(old), encoding="utf-8")
    rec = CMP.read_compound(bench.prj)
    col = lambda *ks: {"table": table(*ks)}                                                          # noqa: E731
    assert CMP.status(rec, "table", col("uv_lam", "dft_homo", "hc_ret")) == "ok" and CMP.status(rec, "table") == "ok" and not rec["stale"]
    assert CMP.status(rec, "table", col("uv_lam", "dx_gap")) == "missing" and CMP.status(rec, "hcell", {}) == "ok"
    p.write_text(full, encoding="utf-8")
    # ohne gewählten Fit im Tab: leer, nie für die Tabelle gerechnet
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.hcell_state["fade"] = ""
    w.show_tab("hcell")
    pump(0.5)
    w.save_project()
    rec = CMP.read_compound(bench.prj)
    assert CMP.auto_value("hx_cycle", rec, {}) == "" and CMP.auto_value("fx_phi", rec, {}) == str(row[3])
    w.hcell_state.update(fade="lin", fade_last=0)
    w.hcell_tab.render()
    w.save_project()
    report.append("Comparison table: quantum yield, lifetime, capacity loss and orbital gap as in the tabs, recalculated, footnotes, older snapshots untouched: OK")


def pick(t, name, n=1, off=()):
    """Nur die Verbindung `name` (mit n Messungen) und die übrigen außer `off` zeigen."""
    for m in t.members():
        m["on"] = t.page.records[m["dir"]]["name"] not in off
    row = lambda: next(i for i, m in enumerate(t.members()) if t.page.records[m["dir"]]["name"] == name)     # noqa: E731
    for _ in range(n - 1):
        t.tbl.setCurrentCell(row(), 1)
        t.add_measurement()
    t.fill_members()
    t.render()
    pump(0.3)
    return [m for m in t.drawn() if t.page.records[m["dir"]]["name"] == name]


def curves(bench, report):
    """Messkurven: jede Messart zeigt die Werte ihres Tabs, gleiche Regler, Unpassendes bleibt draußen, Unterschrift nennt jede Änderung."""
    from elucida.app import comparison as CMP
    from elucida.app import compare_traces as TR
    w = bench.win
    page(bench)                                              # legt S4 an (Kopie von S3)
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("hcell")
    pump(0.5)
    h = w.hcell_tab
    table_q = {r["cycle"]: r["q_dis"] for r in h.evaluate()[0][2]}      # mAh aus der Kapazitätstabelle der Datei
    el = {r["e"]["uid"]: r for r in h.el.results}
    w.show_tab("hplc")
    pump(0.3)
    tab = w.hplc_tab
    chrom = {e["uid"]: (tab.result(e)["curve"], e["label"]) for e in tab.entries() if e["kind"] == "chrom"}
    w.save_project()
    # zweite Verbindung mit anderen Bedingungen: andere Referenz, andere Zählrichtung, anderer Laser
    assert w.open_project(Path(bench.pub) / "S4", ask=False, recent=False)
    w.hcell_state["ref"] = "Ag/AgCl"
    next(e for e in w.hplc_state["entries"] if e["kind"] == "dsc")["exo"] = "down"
    w.irms_state["ram_exc"] = 532.0
    w.save_project()
    cp, t = fresh(bench, "curves")
    recs = {r["name"]: r for r in cp.records.values()}
    have = [c for c in TR.SOURCE if TR.traces(recs["S3"], c)]
    assert have == list(TR.SOURCE) and [t.cmb_content.itemData(i) for i in range(t.cmb_content.count())] == have, have
    # Kapazität unabhängig: Ladung aus I(t) gegen die Kapazitätstabelle der Messdatei
    for tr in TR.traces(recs["S3"], "hcell_q"):
        x, y = np.array(tr["x"], float), np.array([np.nan if v is None else v for v in tr["y"]], float)
        gap = int(np.flatnonzero(np.isnan(y))[0])
        n = int(tr["uid"].split(":")[1])
        assert abs(x[gap + 1:].max() - table_q[n]) <= 0.01 * table_q[n] and x[0] == x[gap + 1] == 0, (n, x[gap + 1:].max(), table_q[n])
    for tr in TR.traces(recs["S3"], "elys_q"):
        r = el[tr["uid"]]
        assert abs(tr["y"][-1] - r["q"]["Q_total"]) < 2e-5 * abs(r["q"]["Q_total"]), (tr["y"][-1], r["q"])
    for tr in TR.traces(recs["S3"], "chrom"):
        c, label = chrom[tr["uid"]]
        assert tr.get("full") == (len(c["y"]) if len(c["y"]) > len(tr["x"]) else None), (tr.get("full"), len(c["y"]))
        y = np.interp(tr["x"], np.asarray(c["t"]), np.asarray(c["y"]))
        assert tr["what"] == label and np.allclose(tr["y"], y, atol=0.03) and abs(max(tr["y"]) - max(c["y"])) < 1e-3, label

    def show(c):
        t = cp.tab
        i = t.cmb_content.findData(c)
        if i != t.cmb_content.currentIndex():
            t.cmb_content.setCurrentIndex(i)
        pump(0.3)
        t.render()
        return t
    names = lambda t: [c["label"] or c.get("tag") for c in t.F.curves if c.get("member") and not c.get("aux")]     # noqa: E731
    # was nicht zusammenpasst: nicht gezeigt (Referenz, exotherme Richtung, Massenbereich) oder genannt (Laser)
    t = show("hcell_q")
    assert names(t) == ["S3"] and any("Ag/AgCl" in n and "S4" in n for n in t._notes), (names(t), t._notes)
    t = show("dsc")
    assert names(t) == ["S2", "S3"] and any("S4" in n for n in t._notes), (names(t), t._notes)
    t = show("raman")
    assert names(t) == ["S3", "S4"] and any("785 nm (S3)" in n and "532 nm (S4)" in n for n in t._notes), t._notes
    t = show("hrms")
    assert names(t) == ["S2"] and any("m/z" in n and "S3, S4" in n for n in t._notes), (names(t), t._notes)
    for c in have:                                           # jede Messart zeichnet und hat Unterschrift und Methodentext
        t = show(c)
        assert ("points shown" in t.methods_text()) == any(r["t"].get("full") for r in t.data()["rows"]), c
        cap = t.si_caption("")
        assert t.F is not None and cap.endswith(".") and t.methods_text() and "**" not in cap and "$" not in cap, (c, cap)
    # Normierung, Faktor, Versatz: nachgerechnet; die CSV behält die Messwerte
    t = show("raman")
    assert t.on("stack") and t.on("normalize")
    m3 = pick(t, "S3", off=("S2", "S4"))[0]
    t.tbl.setCurrentCell(t.members().index(m3), 1)
    t.sp_factor.setValue(2.0)
    t.sp_shift.setValue(0.5)
    t.set_axis("x", [1000.0, 1800.0])
    t.timer.stop()
    t.render()
    c = next(c for c in t.F.curves if c.get("member") == m3["key"])
    x, v = np.asarray(c["x"]), np.asarray(c["val"])
    at = (x >= 1000) & (x <= 1800)
    want = 2.0 * (v - v[at].min()) / (v[at].max() - v[at].min())
    assert np.allclose(c["y"], want + 0.5 * np.ptp(want[at])) and np.allclose(v, TR.traces(recs["S3"], "raman")[0]["y"]), m3
    cap = t.si_caption("")
    assert "between 1000 and 1800 cm" in cap and "multiplied by 2" in cap and "offset vertically" in cap and "lowest value" in cap, cap
    assert t.F.cfg["y_axis"] == "no_numbers" and "2" in t.methods_text()
    # andere Messart: Faktor und Versatz gehörten zur alten Größe; zurück auf die Vorgaben dieser Messart
    t = show("decay")
    assert "factor" not in m3 and "shift" not in m3 and t.on("log") and not t.on("stack") and t.st["stack"] is None
    c = next(c for c in t.F.curves if c.get("member") == m3["key"])
    v = np.asarray(c["val"])
    ok = v > 0
    assert np.allclose(np.asarray(c["y"])[ok], np.log10(v[ok] / v.max())) and np.isnan(np.asarray(c["y"])[~ok]).all()
    assert t.F.ax.yaxis.get_major_formatter()(-2.0, 0) == "$\\mathregular{10^{-2}}$"
    t.set_axis("y", [0.01, 2.0])
    t.timer.stop()
    t.render()
    assert np.allclose(t.F.ax.get_ylim(), [-2.0, np.log10(2.0)]), t.F.ax.get_ylim()
    t.cb["log"].setChecked(False)
    t.timer.stop()
    t.render()
    assert t.st["log"] is False and np.allclose(t.F.ax.get_ylim(), [0.01, 2.0]) and t.F.cfg["y_axis"] == "numbers"
    # mehrere Messungen einer Verbindung: jede Zeile eine andere, festgeschrieben, Umordnen vertauscht nichts
    t = show("hcell_q")
    ms = pick(t, "S3", 3, off=("S2", "S4"))
    uids = [m["trace"]["hcell_q"] for m in ms]
    assert len(set(uids)) == 3 and [n.split(" · ")[1] for n in names(t)] == ["cycle " + u.split(":")[1] for u in uids], (uids, names(t))
    t.move_row(0, 2)
    assert [m["trace"]["hcell_q"] for m in ms] == uids
    t.cb["scale_bar"].setChecked(True)
    t.cmb_stack.setCurrentIndex(0)
    t.timer.stop()
    t.render()
    assert t.st["stack"] is True and t.F.cfg["scale_bars"][0][2].endswith(" V") and t.F.cfg["y_axis"] == "no_numbers"
    cp.save()
    uid = cp.item["uid"]
    st = json.loads(json.dumps(cp.item["st"]))
    files, bad = bench.export("all", bench.pub)
    assert not bad, bad
    assert {".svg", ".pdf", ".png", ".csv", ".xlsx", ".pptx", ".docx"} <= {f.suffix for f in files}, files
    head = next(f for f in files if f.suffix == ".csv").read_text(encoding="utf-8-sig").splitlines()[0]
    assert "Q [mAh]" in head and "E [V vs. Ag^0/+]" in head and "S3 · cycle" in head, head
    assert "trapezoidal rule" in words(next(f for f in files if f.suffix == ".docx"))
    # in der Zusammenstellung neben einem anderen Vergleich
    cp.add("panels")
    pump(0.4)
    other = next(x["uid"] for x in cp.items() if x["kind"] == "spectra")
    for u in (uid, other):
        cp.tab.add_panel(u)
        pump(0.5)
    cap = cp.tab.si_caption("")
    assert len(cp.tab.F.boxes) == 2 and "Charge" in cap and "trapezoidal" in cap and not any("curves" in n for n in cp.tab._notes), (cap, cp.tab._notes)
    cp.open(uid)
    pump(0.4)
    assert json.loads(json.dumps(cp.item["st"])) == st      # Anschauen ändert nichts
    assert CMP.default_chapter(cp.item) == "hcell"
    report.append("Comparison of measured curves: values of the tabs, charge recalculated, normalization, factor, shift, log axis, mismatches left out or named, several "
                  "cycles of one compound, all exports, composite figure: OK")


def quantities(bench, report):
    """Größe gegen Größe: Punkte = angezeigte Werte, eigene Werte, Gerade nachgerechnet, Unvergleichbares bleibt draußen."""
    from elucida.app import comparison as CMP
    from elucida.app import compare_xy as XY
    assert XY.numbers("0.23 ± 0.02") == [(0.23, "", "0.23 ± 0.02")] and XY.numbers("−1.5")[0][0] == -1.5 and XY.numbers("+0.38")[0][0] == 0.38 and XY.numbers("372 (sh), 290")[1][0] == 290
    assert XY.numbers("12.3 min")[0][:2] == (12.3, "min") and XY.numbers("142–143") is None and XY.numbers("<25 °C") is None and XY.numbers("1.234(5)")[0][0] == 1.234
    assert XY.math("*E*_{1/2}") == "$\\mathit{E}$$_{\\mathrm{1/2}}$" and XY.math("*σ*") == "$\\mathtt{σ}$" and XY.math("*ε*") == "ε"
    cp, t = fresh(bench, "xy")
    t.render()
    assert t.st["x"]["kind"] == t.st["y"]["kind"] == "auto" and t.F is not None, t.st    # sinnvolle Vorgabe aus den vorhandenen Werten
    t.cmb_q["x"].setCurrentIndex(0)
    t.ed_head["x"].setText("σ")
    t.cmb_q["y"].setCurrentIndex(t.cmb_q["y"].findData("mw"))
    t.axis_changed()
    t.timer.stop()
    t.render()
    assert t.F is None and any("S2, S3, S4" in n for n in t._notes), t._notes                   # noch keine eigenen Werte
    ms = {t.page.records[m["dir"]]["name"]: m for m in t.members()}
    sigma = {"S2": "-0.17", "S3": "0,23", "S4": "0.78"}
    for n, m in ms.items():
        t.tbl.setCurrentCell(t.members().index(m), 1)
        t.ed_val["x"].setText(sigma[n])
        t.detail_changed()
    t.cmb_fit.setCurrentIndex(1)
    t.timer.stop()
    t.render()
    pts = next(c for c in t.F.curves if c.get("names"))
    x, y = np.array([-0.17, 0.23, 0.78]), np.array([float(CMP.auto_value("mw", t.rec(ms[n]), ms[n])) for n in ("S2", "S3", "S4")])
    assert pts["names"] == ["S2", "S3", "S4"] and np.allclose(pts["x"], x) and np.allclose(pts["y"], y), pts
    (b, a), cov = np.polyfit(x, y, 1, cov=True)
    r2 = np.corrcoef(x, y)[0, 1] ** 2
    f = t.data()["fit"]
    assert np.allclose([f["b"], f["a"], f["se"], f["r2"]], [b, a, np.sqrt(cov[0][0]), r2]), (f, a, b)
    cap = t.si_caption("")
    sa = f["se"] * np.sqrt(np.mean(x ** 2))
    assert np.isclose(sa, np.sqrt(cov[1][1])) and "intercept " + " ± ".join(core_fmt(a, sa)) in cap, (sa, cov, cap)
    assert "<i>n</i> = 3" in cap and "unweighted" in cap and "values entered by hand" in cap and "molecular formula" in cap and "±" in cap and "<i>σ</i>" in cap and "<i>M</i>" in cap and "least-squares" in cap and core_r2(r2) in cap, cap
    line = next(c for c in t.F.curves if c.get("tag") == "linear fit")
    assert list(line["x"]) == [-0.17, 0.78]                                                     # nie über die Punkte hinaus
    files, bad = bench.export("all", bench.pub)
    assert not bad, bad
    rows = next(f_ for f_ in files if f_.suffix == ".csv").read_text(encoding="utf-8-sig").splitlines()
    assert rows[0].startswith("name,") and rows[1].startswith("S2,-0.17,"), rows[:2]
    assert "least-squares" in words(next(f_ for f_ in files if f_.suffix == ".docx"))
    # zwei Punkte: keine Gerade
    ms["S4"]["on"] = False
    t.render()
    assert t.data()["fit"] is None and len(t.data()["pts"]) == 2 and "least" not in t.si_caption("") and any("3" in n for n in t._notes), t._notes
    ms["S4"]["on"] = True
    # Potentiale auf verschiedenen Skalen, verschiedene Methoden, mehrere Werte
    for k_, a_ in (("cv1_e12", "y"), ("dft_homo", "x")):
        t.cmb_q[a_].setCurrentIndex(t.cmb_q[a_].findData(k_))
    t.timer.stop()
    d = t.data()
    assert [p["rec"]["name"] for p in d["pts"]] == ["S3", "S4"] and any("S2" in n for n in d["skipped"]), d["skipped"]
    assert "vs. Fc" in d["ax"]["y"][2] and "[eV]" in d["ax"]["x"][2].replace("$", ""), d["ax"]
    rec = next(r for r in cp.records.values() if r["name"] == "S4")
    keep = json.dumps(rec["tabs"]["cv"]), json.dumps(rec["tabs"]["x_dft"])
    for c in rec["tabs"]["x_dft"]["calcs"]:
        c["level"] = "HF/STO-3G"
    d = t.data()
    assert len(d["pts"]) == 2 and any("HF/STO-3G (S4)" in n for n in d["told"]) and "HF/STO-3G" in t.si_caption(""), d["told"]
    for f_ in rec["tabs"]["cv"]["files"]:
        f_["ref"] = "Ag/AgCl"
    d = t.data()
    assert [p["rec"]["name"] for p in d["pts"]] == ["S3"] and any("Ag/AgCl" in n and "S4" in n for n in d["skipped"]), d["skipped"]
    rec["tabs"]["cv"], rec["tabs"]["x_dft"] = (json.loads(v) for v in keep)
    # andere Bedingungen: Hinweis und Unterschrift nennen beide, gleiche stehen nur einmal da
    assert not any("S4" in n for n in t.data()["told"]) and "mean of anodic and cathodic" in t.methods_text() and "mathtt" not in rows[0], (t.data()["told"], rows[0])
    rec["tabs"]["cv"]["cap"]["solvent"] = "MeCN"
    d, cap = t.data(), plain(t.si_caption(""))
    assert any("MeCN (S4)" in n and "CH2Cl2 (S3)" in n for n in d["told"]) and "in CH2Cl2 (S3), in MeCN (S4)" in cap and cap.count("0.1 M") == 1, (d["told"], cap)
    rec["tabs"]["cv"] = json.loads(keep[0])
    facts(cp, rec)
    cp, t = page(bench), None
    cp.open(next(x["uid"] for x in cp.items()[::-1] if x["kind"] == "xy"))
    pump(0.4)
    t, rec = cp.tab, next(r for r in cp.records.values() if r["name"] == "S4")
    ms = {t.page.records[m["dir"]]["name"]: m for m in t.members()}
    t.cmb_q["x"].setCurrentIndex(t.cmb_q["x"].findData("uv_lam"))
    t.timer.stop()
    many = [n for n, m in ms.items() if len(XY.numbers(CMP.auto_value("uv_lam", t.rec(m), m)) or ()) > 1]
    assert many and any(many[0] in s for s in t.data()["skipped"])
    t.cmb_q["y"].setCurrentIndex(t.cmb_q["y"].findData("mw"))
    t.tbl.setCurrentCell(t.members().index(ms[many[0]]), 1)
    t.cmb_pick["x"].setCurrentIndex(2)
    t.timer.stop()
    want = XY.numbers(CMP.auto_value("uv_lam", t.rec(ms[many[0]]), ms[many[0]]))[1][0]
    assert next(p for p in t.data()["pts"] if p["rec"]["name"] == many[0])["x"] == want
    cp.save()
    report.append("Comparison quantity vs. quantity: displayed values, own values, line with standard error and R2 recalculated, other scales left out, methods named, exports: OK")


def facts(cp, rec):
    """Eigenschaftstabelle: Fußnote mit Verfahren, Bedingungen und von Hand Eingetragenem; alte Tabellen nur mit Hinweis am Bildschirm."""
    sc = json.dumps(rec["tabs"]["cv"]["cap"])
    cp.add("table")
    pump(0.3)
    assert cp.item["st"]["table"]["facts"] is True
    st = dict(table("cv1_e12", "uv_eps", "dft_homo"), facts=True)
    st["cols"].append({"id": "own", "kind": "free", "head": "IR (CN)", "unit": "cm-1", "group": ""})
    st["cells"][cp.tab.members()[0]["key"] + "|own"] = "2100"
    cp.item["st"]["table"] = st
    cp.build()
    pump(0.3)
    t = cp.tab
    foot = plain(" ".join(CMP_html(n) for n in t.foot_notes()))
    assert all(w in foot for w in ("cyclic voltammetry", "vs. Fc", "mV s", "molar absorption coefficient", "calculated at B3LYP", "Entered by hand: IR (CN)")), foot
    assert not t.differences(), t.differences()
    next(r for r in cp.records.values() if r["name"] == "S4")["tabs"]["cv"]["cap"]["solvent"] = "MeCN"
    t.table_changed()
    assert any("MeCN (S4)" in n and n.startswith("CV") for n in t.differences()) and "MeCN" in t.lbl_foot.text() and "in MeCN (S4)" in plain(" ".join(CMP_html(n) for n in t.foot_notes()))
    t.cb_facts.setChecked(False)
    assert t.foot_notes() == [] and "MeCN" in t.lbl_foot.text() and "MeCN" not in t.table_html()
    next(r for r in cp.records.values() if r["name"] == "S4")["tabs"]["cv"]["cap"] = json.loads(sc)


def CMP_html(n):
    from elucida.app import comparison as CMP
    return CMP._html(n)


def core_fmt(v, e):
    from elucida.core import uvvis as core
    return core.fmt_ve(v, e)


def orbitals(bench, report):
    """HOMO/LUMO-Vergleich: Energien und Abstand aus der Ausgabe selbst nachgelesen, Bilder, Warnung bei anderer Methode, offene Schale."""
    import re
    page(bench)
    cp, t = fresh(bench, "mo", pics=True)
    assert [r["name"] for _m, r, _c in t.data()["rows"]] == ["S2", "S3", "S4"], t._notes
    pick(t, "S3", off=("S2",))
    t = cp.tab
    t.render()
    rows = t.data()["rows"]
    assert [r["name"] for _m, r, _c in rows] == ["S3", "S4"], t._notes
    for _m, rec, c in rows:                                                                     # unabhängig vom Leser der App
        text = next((Path(rec["dir"]) / "data" / "dft").glob("*opt_freq*.out")).read_text(encoding="utf-8")
        lines = re.findall(r"^\s*\d+\s+(\d\.\d{4})\s+-?\d+\.\d+\s+(-?\d+\.\d+)\s*$", text[text.rindex("ORBITAL ENERGIES"):], re.M)
        homo = max(float(e) for o, e in lines if float(o) > 1)
        lumo = min(float(e) for o, e in lines if float(o) < 1)
        assert np.allclose(c["mo"], [homo, lumo], atol=1e-3) and abs(float(c["gap"]) - (lumo - homo)) <= 0.0051, (c, homo, lumo)
        shown = [CMP_text(a) for k, a in t.F.ann_items.items() if k.endswith(_m["key"])]
        assert any(f"{abs(homo):.2f}" in s for s in shown) and any(f"{abs(lumo):.2f}" in s for s in shown) and c["gap"] + " eV" in shown, shown
    assert sum(k.startswith("image_homo") or k.startswith("image_lumo") for k in t.F.axes_items) == 4
    assert [x.get_text() for x in t.F.ax.get_xticklabels()] == ["S3", "S4"]
    cap = t.si_caption("")
    assert "HOMO" in cap and "B3LYP" in cap and "of the orbital density" in cap and "unrounded" in t.methods_text(), cap
    files, bad = bench.export("all", bench.pub)
    assert not bad, bad
    csv_ = next(f for f in files if f.suffix == ".csv").read_text(encoding="utf-8-sig")
    assert "S3 HOMO" in csv_ and "S4 LUMO" in csv_, csv_[:300]
    c = rows[1][2]
    keep = dict(c)
    c["level"] = "PBE0/def2-SVP"
    t.render()
    assert any("PBE0/def2-SVP" in n for n in t._notes) and "PBE0" in t.si_caption("") and "not directly comparable" in t.methods_text()
    c.update(keep, prog="Gaussian")                                                             # B3LYP ist je Programm anders definiert
    t.render()
    assert any("[Gaussian]" in n for n in t._notes) and "[Gaussian]" in t.si_caption("")
    c.update(keep, mo=None, gap="")
    t.render()
    assert len(t.data()["rows"]) == 1 and any("S4" in n for n in t._notes)
    c.update(keep)
    cp.save()
    report.append("Comparison HOMO/LUMO: energies and gap read from the output, pictures, other methods and programs flagged, open shells left out, exports: OK")


def superposition(report):
    """`core.superpose` gegen RDKit (`GetBestRMS`): erfundene Konformere mit vertauschter Atomfolge; Mehrdeutiges wird abgelehnt."""
    from rdkit import Chem
    from rdkit.Chem import AllChem, rdMolAlign
    from elucida.core import superpose as SUP
    rng = np.random.default_rng(3)

    def mol(smiles, seed=1, mix=False):
        m = Chem.AddHs(Chem.MolFromSmiles(smiles))
        assert AllChem.EmbedMolecule(m, randomSeed=seed) == 0
        if mix:
            m = Chem.RenumberAtoms(m, [int(i) for i in rng.permutation(m.GetNumAtoms())])
        return m, dict(els=[a.GetSymbol() for a in m.GetAtoms()], xyz=m.GetConformer().GetPositions(),
                       bonds=[(b.GetBeginAtomIdx(), b.GetEndAtomIdx()) for b in m.GetBonds()])
    for smiles in ("CCOc1ccc(C#N)cc1", "CC(C)(C)c1ccccc1C(F)(F)F", "C[C@H](N)C(=O)OCC", "CC(C)c1cccc(C(C)C)c1N"):
        (ma, A), (mb, B) = mol(smiles), mol(smiles, 2, True)
        f = SUP.superpose(A, B)
        want = rdMolAlign.GetBestRMS(Chem.RemoveHs(mb), Chem.RemoveHs(ma))
        assert abs(f["rmsd"] - want) < 1e-3 and np.linalg.det(f["R"]) > 0.999 and f["same"], (smiles, f["rmsd"], want)
        ha, hb = SUP.heavy(A), SUP.heavy(B)                                                     # Weg für sehr viele Zuordnungen: dasselbe Ergebnis
        maps = SUP._terminal_maps(A, B, SUP.graph(A, ha), SUP.graph(B, hb), ha, hb, False)
        assert abs(SUP._rmsds(A["xyz"][ha], B["xyz"][hb], maps, False).min() - want) < 1e-3, smiles
        h = SUP.superpose(A, B, with_h=True)
        assert h["n_h"] == A["els"].count("H") and len({j for _i, j in h["pairs"]}) == len(A["els"])
        d = [A["xyz"][i] - ((B["xyz"][j] - h["cB"]) @ h["R"].T + h["cA"]) for i, j in h["pairs"]]
        assert abs(np.sqrt(np.mean(np.sum(np.square(d), axis=1))) - h["rmsd"]) < 1e-9
    A = mol("C[C@H](N)C(=O)OCC")[1]                                                             # Spiegelbild: nur auf Wunsch
    B = dict(A, xyz=A["xyz"] * [1, 1, -1])
    plain = SUP.superpose(A, B)
    assert plain["rmsd"] > 0.2 and plain["other"] < 1e-6 and SUP.superpose(A, B, mirror=True)["rmsd"] < 1e-6
    f = SUP.superpose(mol("CCOc1ccc(C#N)cc1")[1], mol("CCOc1ccc(N)cc1", 2)[1])                  # gemeinsamer Teil
    assert not f["same"] and f["heavy"] == 9 and f["full"] == (11, 10)
    for a, b, why in (("Cc1ccc(CC)cc1", "Cc1ccccc1", "ambiguous"), ("CCCCO", "c1ccncc1", "none"), ("CCO", "CCO", "small")):
        try:
            SUP.superpose(mol(a)[1], mol(b)[1])
        except SUP.Refused as ex:
            assert ex.why == why, (a, b, ex.why)
        else:
            raise AssertionError((a, b))
    report.append("Superposition of structures: RMSD equals RDKit's best RMS, H atoms, mirror image only on request, ambiguous matches refused: OK")


def overlays(bench, report):
    """Überlagerung: Vorgabe Kristall gegen Rechnung, RMSD aus den Koordinaten der CSV-Paare nachgerechnet, Ansicht, Ablehnung, Export."""
    import csv
    from types import SimpleNamespace as NS
    from elucida.app import compare_geo as GEO
    cp, t = fresh(bench, "geo")
    t.render()
    mols = t.data()["mols"]
    assert [x["src"]["kind"] for x in mols] == ["xray", "dft"] and [x["name"] for x in mols] == ["S3 (X-ray)", "S3 (calc.)"], t._notes
    f = mols[1]["fit"]
    assert f["heavy"] == 18 and 0.01 < f["rmsd"] < 0.5 and f["same"], f["rmsd"]
    assert f"RMSD {f['rmsd']:.3f} Å" in t.si_caption("") and "18 non-hydrogen atoms" in t.si_caption("") and "crystal structure" in t.si_caption("")
    assert "Hydrogen atoms were not used" in t.si_caption("") and "assignments" in t.methods_text()
    files, bad = bench.export("all", bench.pub)
    assert not bad, bad
    rows = list(csv.reader(next(p for p in files if p.suffix == ".csv").read_text(encoding="utf-8-sig").splitlines()))[1:]
    assert len(rows) == 18 and abs(np.sqrt(np.mean([float(r[4]) ** 2 for r in rows])) - f["rmsd"]) < 1e-3
    assert all(r[1][0] == r[3][0] for r in rows)
    # Drehen mit der Maus ändert nur die Ansicht
    view, box = t.F.view.copy(), t.F.fig.bbox
    at = lambda x, y: NS(x=x * box.width, y=y * box.height, button=1, canvas=t.canvas, guiEvent=None, inaxes=t.F.ax, name="")     # noqa: E731
    t.turn_press(at(0.5, 0.4))
    t.turn_drag(at(0.7, 0.5))
    t.turn_release(at(0.7, 0.5))
    assert t.st["view"] and not np.allclose(t.F.view, view) and t.data()["mols"][1]["fit"]["rmsd"] == f["rmsd"]
    t.render()
    assert np.allclose(t.F.view.ravel(), t.st["view"], atol=1e-5)
    t.btn_view.click()
    assert t.st["view"] is None and np.allclose(t.F.view, view)
    # mit H-Atomen
    t.cb["with_h"].setChecked(True)
    t.timer.stop()
    t.render()
    g = t.data()["mols"][1]["fit"]
    assert g["n_h"] == sum(e == "H" for e in mols[0]["P"]["els"]) and "hydrogen atoms, RMSD" in t.si_caption("") and "systematically shorter" in t.methods_text()
    t.cb["with_h"].setChecked(False)
    # zwei Verbindungen: nur der gemeinsame Teil oder mit Grund gar nicht
    for m in t.members():
        m["on"] = t.page.records[m["dir"]]["name"] == "S2" or m is t.members()[1]
    t.timer.stop()
    t.render()
    d = t.data()
    assert (len(d["mols"]) == 2 and not d["mols"][1]["fit"]["same"] and any("S2" in n for n in d["told"])) or any("S2" in n for n in d["skipped"]), d
    rec = t.page.records[t.members()[1]["dir"]]
    assert len(GEO.sources(t.main, rec)) >= 2 and CMP_status(rec) == "ok"
    cp.save()
    report.append("Comparison overlay of structures: crystal against calculation, RMSD recalculated from the exported pairs, rotation, H atoms, other compounds, exports: OK")


def together(bench, report):
    """Die neuen Arten als Felder a, b, c, d einer Zusammenstellung und in der Gesamt-SI, je mit eigener Unterschrift."""
    from elucida.app import comparison as CMP
    made = {}
    for kind, st in (("curves", dict(content="hcell_q")), ("xy", dict(x={"kind": "auto", "key": "dft_homo"}, y={"kind": "auto", "key": "cv1_e12"})), ("mo", {}), ("geo", {})):
        cp, _t = fresh(bench, kind, **st)
        made[kind] = (cp.item["uid"], cp.tab.si_caption(""))
        assert made[kind][1] and cp.tab.F is not None, kind
    cp.add("panels")
    pump(0.4)
    for u, _cap in made.values():
        cp.tab.add_panel(u)
        pump(0.5)
    cap = plain(cp.tab.si_caption(""))
    assert len(cp.tab.F.boxes) == 4 and not any("x-Ach" in n for n in cp.tab._notes), cp.tab._notes
    for kind, (_u, own) in made.items():                     # jede Unterschrift steht ganz in der gemeinsamen
        first = plain(own).split(",")[0].strip(" .")
        assert first[:40].lower() in cap.lower(), (kind, first, cap)
    assert "RMSD" in cap and "HOMO" in cap, cap
    files, bad = bench.export("all", bench.pub)
    assert not bad and {".svg", ".pdf", ".png", ".pptx", ".docx"} <= {f.suffix for f in files}, (bad, files)
    items = [x for x in cp.items() if x["uid"] in {u for u, _ in made.values()} | {cp.item["uid"]}]
    # dieselbe RMSD wie die Spalten „calc.“ im X-Ray-Tab (eigene Zuordnung dort)
    from elucida.tabs import xray as XRAY
    from elucida.app import compare_geo as GEO
    cp.open(made["geo"][0])
    pump(0.4)
    t = cp.tab
    (ra, sa), (rb, sb) = ((r, next(s for s in GEO.sources(t.main, r) if s["id"] == m["geo"])) for m in t.drawn() for r in [t.rec(m)])
    ga, gb = GEO.geometry(t.main, ra, sa), GEO.geometry(t.main, rb, sb)
    mol = ga["mol"]
    got = XRAY.match_calc(mol, mol.atoms[sorted(ga["parts"][0])[0]]["frag"], [a["el"] for a in gb["mol"].atoms], [a["xyz"] for a in gb["mol"].atoms])
    assert not got["mirror"] and got["n_heavy"] == 18 and abs(got["rmsd"] - t.data()["mols"][1]["fit"]["rmsd"]) < 1e-4, got["rmsd"]
    cp.save()
    out = bench.pub / ".elucida" / "v210_si"
    out.mkdir(parents=True, exist_ok=True)
    built = CMP.si_built(bench.win, bench.pub, out, items)
    assert len(built) == 5, [x[2]["kind"] for x in built]
    for _key, blocks, it in built:
        kinds = [b[0] for b in blocks]
        assert "image" in kinds and "figcap" in kinds, (it["kind"], kinds)
        if it["kind"] != "panels":
            assert made[it["kind"]][1] in next(b[1] for b in blocks if b[0] == "figcap"), it["kind"]
    # Gesamt-SI wie vom Nutzer: eingeschaltete Vergleiche stehen im Word-Dokument, Messkurven im Kapitel ihrer Messart
    from elucida.app import publication as PUB
    from elucida.si import publication_si as PSI
    data = PUB.load(bench.pub)
    for x in data["comparisons"]:
        x["si"] = {"on": x["uid"] in {u for u, _ in made.values()}}
    PUB.save(bench.pub, data)
    cp._dirty = True
    keys = [k for k, _, _ in PSI.SECTIONS]
    from elucida.app import si_doc as SIDOC
    listed = {u: k for k, _b, u, _n in SIDOC._comparisons(PUB.load(bench.pub))}
    assert {listed[made[k][0]] for k in ("xy", "mo", "geo")} == {"new:" + x["name"] for x in items if x["kind"] in ("xy", "mo", "geo")} and listed[made["curves"][0]] == "hcell", listed
    path = bench.win.export_publication_si(bench.pub, PUB.sync(bench.pub)[0], keys, path=Path(bench.out) / "v210.docx")
    text = re.sub(r"\s+", "", words(path))
    for kind, (_u, own) in made.items():
        assert re.sub(r"\s+", "", plain(own))[:60] in text, (kind, plain(own))
    report.append("New comparisons together: four panels with their own captions, exports, SI of the whole project: OK")


def plain(html):
    import html as H
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", html)))


def slides(bench, report):
    """„Folien aus Auswahl“: Packung, PXRD, Orbitale, NTO und „Weitere“ kommen auf Folien, abgewählte Karten nicht."""
    import re
    import zipfile
    w = bench.win
    assert w.open_project(bench.pub / "S3", ask=False, recent=False)
    w.show_tab("export")
    pump(0.5)
    t = w.export_tab
    pdir = Path(w.project_dir)

    def made(*pick):
        """Karten wählen, Folien schreiben -> [Unterschrift je Folie]"""
        t.select_all(False)
        for c in list(t.cards):
            if c.cid in pick:
                t.toggle(c)
        pump(0.1)
        assert t.btn_slides.isEnabled(), pick
        t.run_slides()
        with zipfile.ZipFile(pdir / "figures" / "S3_slides.pptx") as z:
            names = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.search(r"\d+", n).group()))
            return ["".join(re.findall(r"<a:t>([^<]*)</a:t>", z.read(n).decode("utf-8"))) for n in names]
    cids = {c.cid: c for c in t.cards}
    orb = next(c for c in cids if c.startswith("dft:orb:"))
    want = {"xray:pxrd": "iffraction", orb: "orbital density", "overlay:nto": "atural transition", "other": ""}
    want = {k: v for k, v in want.items() if k in cids}
    assert {"xray:pxrd", orb} <= set(want), sorted(cids)
    for cid, word in want.items():
        got = made(cid)
        assert got and all(word in g for g in got), (cid, got)
        if cid == "other":
            assert len(got) == sum(Path(e["file"]).exists() for e in w.other_tab.entries()), got
    if "xray:packing" in cids:
        got = made("xray:packing")
        assert len(got) == 1 and any(k in got[0].lower() for k in ("pack", "crystal")), got
    both = made("xray:structure", "xray:pxrd")
    assert len(both) == 2 and len(made("xray:structure")) == 1, both
    for c, b in cids.items():
        assert "pptx" not in b.feeds or c.split(":")[0] not in ("syn", "nmr")
    t.select_all(True)
    report.append("Slides from the selection: " + ", ".join(k.split(":")[0] + ":" + k.split(":")[1] if ":" in k else k for k in want) + ", packing, each only when selected: OK")


def CMP_status(rec):
    from elucida.app import comparison as CMP
    return CMP.status(rec, "geo", {})


def CMP_text(ann):
    return ann.get_text().replace("\u2212", "-").replace("$", "")


def core_r2(v):
    from elucida.core import uvvis as core
    return core.r2_text(v)


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "v210_cmp", pub)
        return b
    try:
        with section:
            # v210_cmp: neue Spalten der Eigenschaftstabelle
            columns(bench(), report)
        with section:
            # v210_cmp: Messkurven aller Messarten in einem Bild
            curves(bench(), report)
        with section:
            # v210_cmp: Größe gegen Größe mit Gerade
            quantities(bench(), report)
        with section:
            # v210_cmp: HOMO und LUMO mehrerer Verbindungen
            orbitals(bench(), report)
        with section:
            # v210_cmp: Überlagerung zweier Moleküle gegen RDKit
            superposition(report)
        with section:
            # v210_cmp: Strukturen überlagert
            overlays(bench(), report)
        with section:
            # v210_cmp: neue Vergleiche zusammen in Zusammenstellung und Gesamt-SI
            together(bench(), report)
        with section:
            # v210_cmp: Folien aus Auswahl mit Packung, PXRD, Orbitalen, NTO und Weiteren
            slides(bench(), report)
    finally:
        if b is not None:
            b.close()
