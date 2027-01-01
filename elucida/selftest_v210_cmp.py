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
    assert all(not x for x in got["S2"].values()), got["S2"]
    foot = t.foot_notes()
    assert len(foot) == 3 and "biexponential" in foot[0] and "standard errors" in foot[1] and "B3LYP" in foot[2] and not t.lbl_foot.isHidden(), foot
    files, bad = bench.export("all", bench.pub)
    assert not bad, bad
    doc = words(next(f for f in files if f.suffix == ".docx"))
    assert "difference of the calculated orbital energies" in doc and "standard errors from the fit" in doc, doc
    # von Hand überschrieben: nicht mehr der Wert des Tabs, also auch keine Fußnote dazu
    k3 = next(m["key"] for m in t.members() if t.rec(m)["name"] == "S3")
    k4 = next(m["key"] for m in t.members() if t.rec(m)["name"] == "S4")
    t.tb["cells"].update({f"{k3}|c8": "3.1", f"{k4}|c8": "3.1"})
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
    finally:
        if b is not None:
            b.close()
