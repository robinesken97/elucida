"""elucida/selftest_removal.py - Selbsttest-Gruppe „removal“: Daten samt Dateien entfernen (app/removal.py).

Je Datenart: entfernen, Zustand/Dateien/Export/SI prüfen, Rückgängig, Wiederholen, Schließen und Öffnen. Der Papierkorb ist in
der ganzen Gruppe ein Ordner im Ausgabeordner, nie der echte.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import sys
import time
from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication

from elucida.app import project as PRJ
from elucida.app import removal as RM
from elucida.app.i18n import T


def fake_trash(folder):
    """Papierkorb-Attrappe: verschiebt nach `folder` (gleiche Namen nummeriert) und merkt sich den Ursprung."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    def trash(path):
        path = Path(path)
        k = len(trash.origin)
        os.rename(path, folder / f"{k:04d}_{path.name}")
        trash.origin.append(path)
        return True
    trash.origin = []
    return trash


def pump(sec=0.35):
    t0 = time.time()
    while time.time() - t0 < sec:
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        time.sleep(0.01)


def tree(pdir):
    """{Pfad: Größe} aller Dateien mit Inhalt, die einer Verbindung gehören (ohne .elucida und Exporte). Leere Zeichenvorlagen
    zählen nicht: das Entfernen einer Zeichnung legt eine als nächstes Ziel an (`remove_scheme`), sie bleibt liegen."""
    return {f.relative_to(pdir).as_posix(): f.stat().st_size for top in RM.MANAGED for f in (Path(pdir) / top).rglob("*")
            if f.is_file() and not RM._blank_drawing(f)}


def state_of(w):
    s = json.loads(w._snap())
    s.pop("tab", None)
    return s


def differs(a, b, at=""):
    """Unterschiedliche Stellen zweier Zustände (für lesbare Fehlermeldungen)."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [x for k in sorted(set(a) | set(b)) for x in differs(a.get(k), b.get(k), f"{at}/{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (p, q) in enumerate(zip(a, b)) for x in differs(p, q, f"{at}[{i}]")]
    return [] if a == b else [f"{at}: {str(a)[:80]} -> {str(b)[:80]}"]


def round_trip(w, what, act, gone=(), kept=()):
    """act() entfernt; gone: Dateien, die danach weg sind; kept: Dateien, die bleiben müssen. Danach steht alles wie vorher."""
    pdir = Path(w.project_dir).resolve()
    w._flush_edits()
    pump()
    w.push_undo()
    s0, t0, n0 = state_of(w), tree(pdir), len(w._undo)
    gone = [Path(p).resolve().relative_to(pdir).as_posix() for p in gone]
    in_tree = lambda t, p: any(f == p or f.startswith(p + "/") for f in t)      # noqa: E731
    assert all(in_tree(t0, p) for p in gone), (what, gone)
    assert act() is not False, what
    pump()
    s1, t1 = state_of(w), tree(pdir)
    assert len(w._undo) == n0 + 1, (what, "ein Rueckgaengig-Schritt", len(w._undo) - n0, differs(json.loads(w._undo[-2]), json.loads(w._undo[-1]))[:8])
    assert s1 != s0, what
    assert not [p for p in gone if in_tree(t1, p)], (what, "noch da", [p for p in gone if in_tree(t1, p)])
    names = {Path(r).as_posix().lower() for r in RM.refs(s1, pdir)}
    assert not [p for p in gone if p.lower() in names], (what, "noch genannt")
    lost = [f for f in t0 if f not in t1 and not any(f == p or f.startswith(p + "/") for p in gone)]
    keep = [Path(p).resolve().relative_to(pdir).as_posix() for p in kept]
    assert all(in_tree(t1, p) for p in keep), (what, "fehlt", keep)
    assert T("act_undo") in w.last_notice[1], (what, w.last_notice)
    w.undo()
    pump()
    assert not differs(s0, state_of(w)), (what, "Rueckgaengig", differs(s0, state_of(w))[:8])
    assert tree(pdir) == t0, (what, sorted(set(tree(pdir)) ^ set(t0)))
    w.redo()
    pump()
    assert not differs(s1, state_of(w)), (what, "Wiederholen", differs(s1, state_of(w))[:8])
    assert tree(pdir) == t1, (what, sorted(set(tree(pdir)) ^ set(t1)))
    w.undo()
    pump()
    assert not differs(s0, state_of(w)) and tree(pdir) == t0, what
    return s1, lost                                              # lost: mitgenommene Begleitdateien


def run(section, report, out: Path, w):
    d = out / "removal"
    d.mkdir(parents=True, exist_ok=True)
    real, RM.to_trash = RM.to_trash, fake_trash(d / "_trash")
    try:
        with section:
            _store(d, report)
        with section:
            _eps(w, d, report)
        _tabs(section, w, d, report)
    finally:
        RM.to_trash = real


def _row(table, i):
    table.setCurrentCell(i, 0)
    table.selectRow(i)


def _tabs(section, w, d, report):
    """Beispielverbindung mit Daten in jedem Tab: jede Datenart einzeln entfernen."""
    with section:
        assert w.open_demo(d / "tabs_demo")
        pump()
    p = Path(w.project_dir).resolve()
    f = lambda rel: str(p / rel)                                  # noqa: E731
    trip = lambda what, act, gone=(), kept=(): round_trip(w, what, act, [f(x) for x in gone], [f(x) for x in kept])   # noqa: E731
    with section:
        _electro(w, d, f, trip)
        report.append("Remove data, CV / H-Cell / UV-Vis kinetics / other figures (reference, shared file, series): OK")
    with section:
        _molecules(w, d, f, trip)
        report.append("Remove data, X-Ray and DFT (calculation, PXRD, orbitals, Molden, NICS, NBO, ACID, old profile): OK")
    with section:
        _spectra(w, f, trip)
        report.append("Remove data, overlay / fluorescence / SEC / EPR / HRMS / IR and Raman: OK")
    with section:
        _nmr(w, f, trip)
        report.append("Remove data, NMR (spectrum, raw folder, MNova document, lines, running export): OK")
    with section:
        _drawings(w, f, trip)
        report.append("Remove data, structure, scheme, photo (calculated values, new drawing, locked file): OK")
    with section:
        _export(w, d, f)
        report.append("Remove data, then export, SI, save, close, open: OK")


def _electro(w, d, f, trip):
    t = w.cv_tab
    uid = {e["label"]: e["uid"] for e in t.st["files"]}
    s, _ = trip("cv", lambda: w.cv_tab.remove_data(uid["100 mV s-1"]), ["data/cv/S3_CV_100mVs.DTA"], ["data/cv/S3_CV_Fc.DTA"])
    assert s["cv"]["ref_uid"] == uid["Fc"]
    s, _ = trip("cv reference", lambda: w.cv_tab.remove_data(uid["Fc"]), ["data/cv/S3_CV_Fc.DTA"])
    assert s["cv"]["ref_uid"] is None and len(s["cv"]["files"]) == 3
    # zwei Eintraege teilen eine Datei: sie bleibt, bis der zweite geht, und das steht in der Meldung
    t = w.cv_tab
    t.st["files"].append(dict(copy.deepcopy(t.st["files"][0]), uid="twice", label="twice"))
    t.fill_table()
    w.push_undo()
    one = t.st["files"][0]["uid"]
    trip("cv shared", lambda: w.cv_tab.remove_data(one), [], ["data/cv/S3_CV_50mVs.DTA"])
    assert w.cv_tab.remove_data(one) and T("rm_shared") in w.last_notice[0], w.last_notice
    pump()
    trip("cv shared, second", lambda: w.cv_tab.remove_data("twice"), ["data/cv/S3_CV_50mVs.DTA"])
    w.undo()
    pump()
    trip("hcell", lambda: (_row(w.hcell_tab.table, 0), w.hcell_tab.remove())[1], ["data/hcell/S3_cycling"])
    k = w.uvkin_tab
    days = [f"data/uvvis-kinetics/S3_stability_day{n}.csv" for n in (0, 1, 2, 3, 5, 7)]
    of = lambda s: [e for e in w.uvkin_tab.st["entries"] if e["series"] == s]      # noqa: E731
    a, b = sorted({e["series"] for e in k.st["entries"]} - {""})
    k.st["series_colors"] = {a: "#112233", b: "#445566"}
    w.push_undo()
    s, _ = trip("kinetics series", lambda: w.uvkin_tab.remove_data(of(a)), [], days)
    assert s["uvkin"]["series_colors"] == {b: "#445566"}, s["uvkin"]["series_colors"]
    assert w.uvkin_tab.remove_data(of(a))
    pump()
    trip("kinetics second series", lambda: w.uvkin_tab.remove_data(of(b)), days, ["data/uvvis-kinetics/S3_titration_NOSbF6.csv"])
    w.undo()
    pump()
    trip("other", lambda: (w.other_tab.st.update(current=w.other_tab.entries()[0]["uid"]), w.other_tab.remove())[1],
         ["data/other/S3_Lippert-Mataga.png"])


def _molecules(w, d, f, trip):
    trip("pxrd", lambda: w.xray_tab.set_pxrd_file(None), ["data/xray/S3_PXRD.xy"], ["data/xray/S3.cif"])
    src = d / "calc_own.out"
    shutil.copy(f("data/dft/S3_opt_freq.out"), src)
    w.xray_tab.load_calc_file(w.xray_tab.entry(), str(src))
    pump()
    s, _ = trip("xray calculation", lambda: w.xray_tab.remove_calc(), ["data/xray/calc_own.out"], ["data/dft/S3_opt_freq.out"])
    assert "calc" not in s["xray"]["entries"][0] and src.exists()
    trip("xray", lambda: w.xray_tab.remove_entry(), ["data/xray/S3.cif", "data/xray/S3_PXRD.xy", "data/xray/calc_own.out"])
    q = w.dft_tab
    assert len(q.entry()["orbitals"]) == 2 and q.orb_index(q.entry()) == 1
    s, _ = trip("orbital not shown", lambda: w.dft_tab.drop_orbital(w.dft_tab.entry(), 0, 0), ["data/dft/S3_opt_freq.mo63a.cube"],
                ["data/dft/S3_opt_freq.mo62a.cube"])
    assert s["dft"]["entries"][0]["orb_cur"] == 0
    trip("orbital shown", lambda: w.dft_tab.remove_orbital(), ["data/dft/S3_opt_freq.mo62a.cube"])
    _, more = trip("dft geometry", lambda: w.dft_tab.remove_entry(), ["data/dft/S3_opt_freq.out", "data/dft/S3_opt_freq.mo62a.cube",
                                                                      "data/dft/S3_opt_freq.mo63a.cube"], ["data/dft/S3_NBO.out"])
    assert more == ["data/dft/S3_opt_freq.inp"], more              # Eingabedatei gleichen Namens geht mit
    sp = Path(w.dft_state["composite"]["files"][0]).relative_to(Path(f("."))).as_posix()      # Einzelpunkt der zusammengesetzten Energie
    s, _ = trip("composite single point", lambda: w.dft_tab.composite.remove_file(f(sp)), [sp], ["data/dft/S3_opt_freq.out"])
    assert f(sp) not in json.dumps(s["dft"]["composite"]), s["dft"]["composite"]
    from elucida.core import orbitals as ORB
    e = w.dft_tab.load_molden(str(ORB.make_test_molden(d / "h2.molden")))
    n = len(w.dft_tab.entries())
    pump()
    assert e and e["molden"] and len(e["orbitals"]) >= 1
    s, _ = trip("molden", lambda: w.dft_tab.remove_molden(), [], [])
    assert len(s["dft"]["entries"]) == n and s["dft"]["entries"][-1]["orbitals"] == [] and not s["dft"]["entries"][-1]["molden"]
    w.undo()                                                       # gleich nach Rueckgaengig entfernen: wirkt, ein Schritt
    w.redo()
    n0 = len(w._undo)
    assert w._restoring and w.dft_tab.remove_entry() and len(w._undo) == n0 + 1, "Entfernen gleich nach Wiederholen"
    w.undo()
    pump()
    assert Path(w.dft_tab.entries()[-1]["file"]).exists() and len(w.dft_tab.entries()) == n
    s, _ = trip("geometry not shown", lambda: w.dft_tab.remove_entry(w.dft_tab.entries()[0]), ["data/dft/S3_opt_freq.out"])
    assert s["dft"]["current"] == s["dft"]["entries"][-1]["uid"], "gezeigte Geometrie hat gewechselt"
    trip("geometry from molden", lambda: w.dft_tab.remove_entry(), ["data/dft/h2.molden"])
    trip("nics", lambda: (_row(w.dft_tab.pages.tbl_nics_files, 0), w.dft_tab.pages.remove_nics())[1],
         [Path(w.dft_state["nics"]["files"][0]).relative_to(f(".")).as_posix()])
    nbo = [Path(x["file"]).name for x in w.dft_state["nbo"]["files"]]
    s, _ = trip("nbo", lambda: (_row(w.dft_tab.nbo.tbl_files, nbo.index("S3_NBO.out")), w.dft_tab.nbo.remove())[1],
                ["data/dft/S3_NBO.out", "data/dft/S3_NBO-nrt.cml"], ["data/dft/S3_radical_cation_NBO.out"])
    assert s["dft"]["nbo"]["current"] and "S3_NBO.out" not in s["dft"]["nbo"]["current"]
    trip("acid", lambda: (_row(w.dft_tab.acid_page.tbl, 0), w.dft_tab.acid_page.remove())[1])
    # gespeichertes Energieprofil einer frueheren Version: ohne Reiter, aber entfernbar
    assert not w.dft_tab.has_old_profile()
    sp = d / "single_point.out"
    shutil.copy(f("data/dft/S3_opt_freq.out"), sp)
    w.dft_state["profile"]["sp"] = [w.import_file(str(sp), "data/dft")]
    w.push_undo()
    assert w.dft_tab.has_old_profile()
    trip("old profile", lambda: w.dft_tab.remove_profile(), ["data/dft/single_point.out"])
    w.dft_state["profile"]["sp"] = [f("data/dft/S3_opt_freq.inp")]          # unlesbar: der Tab laesst sich trotzdem aufbauen
    w.replace_tab("dft")
    w.push_undo()
    assert w.dft_tab.remove_profile() and not w.dft_tab.has_old_profile()
    pump()
    w.undo()
    pump()
    w.undo()
    pump()


def _spectra(w, f, trip):
    ov = {e["label"]: e["uid"] for e in w.ov_state["entries"]}
    nto = ["data/overlay/S3_TD-DFT.s1.mo62a.cube", "data/overlay/S3_TD-DFT.s1.mo63a.cube"]
    s, _ = trip("overlay calculation", lambda: w.ov_tab.remove_data(ov["TD-DFT"]), ["data/overlay/S3_TD-DFT.out"] + nto)
    assert not s["overlay"]["nto"]["items"] and [e["label"] for e in s["overlay"]["entries"]] == ["exp."]
    trip("overlay measurement (file shared with fluorescence)", lambda: w.ov_tab.remove_data(ov["exp."]), [],
         ["data/overlay/S3_UV-Vis.csv"])
    trip("overlay, all", lambda: w.ov_tab.remove_data(list(ov.values())), ["data/overlay/S3_TD-DFT.out"] + nto)
    for key, gone in (("em_file", ["data/fluorescence/S3_emission.csv"]), ("exc_file", ["data/fluorescence/S3_excitation.csv"]),
                      ("decay_file", ["data/fluorescence/S3_TCSPC_decay.txt"]), ("irf_file", ["data/fluorescence/S3_TCSPC_irf.txt"]),
                      ("photo_uv", ["structures/S3_cuvette_UV.png"]), ("photo_day", []), ("abs_file", []), ("structure", [])):
        kept = {"photo_day": ["structures/S3_cuvette.png"], "abs_file": ["data/overlay/S3_UV-Vis.csv"],
                "structure": ["structures/S3_structure.cdxml"]}.get(key, ())
        s, _ = trip("fluorescence " + key, lambda: w.fl_tab.remove_data(key), gone, kept)
        assert s["fluo"][key] is None and s["fluo"].get(key.replace("_file", "_sample")) is None, key
    # ein Foto allein behält seine Größe, so oft auch gezeichnet wird (sie schrumpfte jedes Mal auf ein Drittel)
    assert w.fl_tab.remove_data("photo_uv") is not False
    pump()
    seen = []
    for _ in range(3):
        w.fl_tab.render()
        seen.append((w.fl_tab.st["photo_w"], round(w.fl_tab.F.current_layout()["image_fotos"][2], 3)))
    assert len(set(seen)) == 1 and abs(seen[0][0] / 300 - seen[0][1]) < 2e-3, seen
    w.undo()
    pump()
    assert w.fl_tab.remove_data("esd_file") is False                # nichts geladen
    sec = [f"data/sec/S3_SEC_{i:03d}.txt" for i in range(70)]
    trip("sec potential", lambda: w.sec_tab.remove_data("dta"), ["data/sec/S3_SEC.DTA"], sec)
    s, _ = trip("sec spectrum", lambda: w.sec_tab.remove_data(w.sec_state["spec_files"][3]), sec[3:4], sec[:3] + sec[4:])
    assert len(s["sec"]["spec_files"]) == 69
    trip("sec spectra", lambda: w.sec_tab.remove_data("spectra"), sec, ["data/sec/S3_SEC.DTA"])
    epr = {e["label"]: e["uid"] for e in w.epr_state["entries"]}
    iso = next(e for e in w.epr_state["entries"] if e["kind"] == "iso")
    w.epr_state["calib_uid"] = iso["uid"]
    w.epr_state["entries"][2]["dark"] = epr["S3_EPR"]
    w.epr_tab.fill_table()
    w.push_undo()
    s, _ = trip("epr", lambda: w.epr_tab.remove_data(epr["S3_EPR"]), ["data/epr/S3_EPR.DTA", "data/epr/S3_EPR.dsc"])
    assert all(not e.get("dark") and not e.get("fit_to") for e in s["epr"]["entries"]) and s["epr"]["calib_uid"] == iso["uid"]
    s, _ = trip("epr reference", lambda: w.epr_tab.remove_data(iso["uid"]))
    assert s["epr"]["calib_uid"] is None
    trip("epr orbital file", lambda: w.epr_tab.calc_pages.remove_orb(), ["data/epr/S3_radical_cation_spin.cube"],
         ["data/epr/S3_radical_cation_epr.log"])
    trip("epr calculation", lambda: w.epr_tab.calc_pages.remove(), ["data/epr/S3_radical_cation_spin.cube",
                                                                   "data/epr/S3_radical_cation_epr.log"])
    trip("hrms report", lambda: w.hrms_tab.remove_data("ms_file"), ["data/hrms/S3_HRMS.docx"], ["data/hrms/S3_HRMS.d"])
    trip("hrms raw data", lambda: w.hrms_tab.clear_raw(), ["data/hrms/S3_HRMS.d"], ["data/hrms/S3_HRMS.docx"])
    s, _ = trip("ir spectrum", lambda: w.irms_tab.clear_ir(), ["data/ir/S3_IR.0"], ["data/ir/S3_Raman.txt", "data/ir/S3_freq.out"])
    assert s["irms"]["irc_pairs"] == [] and s["irms"]["ram_view"] == "raman", s["irms"]["ram_view"]
    s, more = trip("ir calculation", lambda: w.irms_tab.remove_data("irc_file"), ["data/ir/S3_freq.out"])
    assert more == ["data/ir/S3_freq.inp"] and s["irms"]["ram_view"] == "stack", more
    s, _ = trip("raman", lambda: w.irms_tab.remove_data("ram_file"), ["data/ir/S3_Raman.txt"])
    assert s["irms"]["ram_view"] == "ir"


def _nmr(w, f, trip):
    t = w.nmr_tab
    sp = {Path(s["file"]).name: s["uid"] for s in t.st["spectra"]}
    s, _ = trip("nmr picture", lambda: w.nmr_tab.remove_data([sp["S3-1H.svg"]]), ["data/nmr/S3-1H.svg"], ["data/nmr/1H/S3_10"])
    assert s["nmr"]["text"] == t.st["text"]                       # eigene Zeilen bleiben
    s, _ = trip("nmr spectrum in comparison", lambda: w.nmr_tab.remove_data([sp["S3_11"]]), [], ["data/nmr/1H/S3_11"])
    assert s["nmr"]["cmp"]["members"] == [sp["S3_12"]]
    s, _ = trip("nmr raw folder of a picture", lambda: w.nmr_tab.remove_source(f("data/nmr/1H/S3_10")), ["data/nmr/1H/S3_10"],
                ["data/nmr/S3-1H.svg"])
    assert not next(x for x in s["nmr"]["spectra"] if x["uid"] == sp["S3-1H.svg"])["bruker"] and len(s["nmr"]["spectra"]) == len(sp)
    s, _ = trip("nmr raw folder with spectrum", lambda: w.nmr_tab.remove_source(f("data/nmr/1H/S3_11")), ["data/nmr/1H/S3_11"])
    assert sp["S3_11"] not in [x["uid"] for x in s["nmr"]["spectra"]]
    trip("nmr structure", lambda: w.nmr_tab.remove_structure(), [], ["structures/S3_structure.cdxml"])
    # MNova-Dokument (nachgestellt): zwei exportierte Seiten, ein nachgebauter FID, ein eigenes SVG mit FID daraus
    doc, pages, fid = Path(f("data/nmr/mnova/doc.mnova")), Path(f("data/nmr/mnova/doc")), Path(f("data/nmr/1H/doc_1"))
    pages.mkdir(parents=True)
    doc.write_bytes(b"not a real document")
    shutil.copy(f("data/nmr/S3-1H.svg"), pages / "doc_1.svg")
    shutil.copy(f("data/nmr/S3-13C.svg"), pages / "doc_2.svg")
    (pages / "manifest.json").write_text("{}", encoding="utf-8")
    shutil.copytree(f("data/nmr/1H/S3_10"), fid)
    by = {x["uid"]: x for x in w.nmr_state["spectra"]}
    h, c = by[sp["S3-1H.svg"]], by[sp["S3-13C.svg"]]
    own, h1, c13 = "19F NMR (470 MHz, CDCl3) \u03b4 -120.1 (s, 1F).", "1H NMR (500 MHz, CDCl3) \u03b4 1.11 (s, 3H).", \
        "13C NMR (126 MHz, CDCl3) \u03b4 11.1."
    w.nmr_state["spectra"] += [
        dict(copy.deepcopy(h), uid="mx1", file=str(pages / "doc_1.svg"), bruker=str(fid), mnova_doc=str(doc), mnova_key="k1",
             mx=dict(page=1, doc="doc.mnova", mult=h1, use="mult")),
        dict(copy.deepcopy(c), uid="mx2", file=str(pages / "doc_2.svg"), mnova_doc=str(doc), mx=dict(page=2, doc="doc.mnova", mult=c13, use="mult"))]
    c.update(bruker=str(fid), mnova_doc=str(doc), mnova_key="k1")
    w.nmr_state.update(mnova=[str(doc)], text="\n".join([h1, c13, own]), mx_auto="\n".join([h1, c13, own]))
    w.nmr_tab.changed()
    s, _ = trip("mnova page", lambda: w.nmr_tab.remove_data(["mx1"]), ["data/nmr/mnova/doc/doc_1.svg"],
                ["data/nmr/mnova/doc/doc_2.svg", "data/nmr/mnova/doc.mnova", "data/nmr/1H/doc_1"])
    assert s["nmr"]["text"].splitlines() == [c13, own], s["nmr"]["text"]
    jobs = w.__dict__.setdefault("_mnova_jobs", [])
    jobs += [dict(dst=str(doc), pdir=w.project_dir, t0=1.0), dict(dst=str(doc), pdir=w.project_dir)]
    s, _ = trip("mnova document", lambda: w.nmr_tab.remove_source(str(doc)), ["data/nmr/mnova/doc", "data/nmr/mnova/doc.mnova", "data/nmr/1H/doc_1"],
                ["data/nmr/S3-13C.svg"])
    assert s["nmr"]["text"] == own and s["nmr"]["mnova"] == [] and len(s["nmr"]["spectra"]) == len(sp)
    c = next(x for x in s["nmr"]["spectra"] if x["uid"] == sp["S3-13C.svg"])
    assert not c["bruker"] and not c["mnova_doc"] and "mnova_key" not in c
    assert len(jobs) == 1 and jobs[0]["dropped"], jobs              # wartender Export weg, laufender wird verworfen
    from elucida.tabs import nmr as NMR
    assert w.nmr_tab.remove_source(str(doc))
    pump()
    kill, NMR._mx_kill = NMR._mx_kill, lambda job: None
    try:
        s = state_of(w)
        NMR._mx_done(w, jobs[0], m={"pages": []})
        assert state_of(w) == s and not jobs
    finally:
        NMR._mx_kill = kill
    # von Hand geaenderte Zeile bleibt stehen
    w.undo()
    pump()
    w.nmr_state["text"] = "\n".join([h1.replace("3H", "2H"), c13, own])
    w.nmr_tab.changed()
    s, _ = trip("mnova document, edited line", lambda: w.nmr_tab.remove_source(str(doc)))
    assert s["nmr"]["text"].splitlines() == [h1.replace("3H", "2H"), own], s["nmr"]["text"]
    assert w.nmr_tab.remove_source(str(doc))
    pump()


def _drawings(w, f, trip):
    trip("photo (shared with fluorescence)", lambda: w.remove_photo(), [], ["structures/S3_cuvette.png"])
    s, _ = trip("scheme", lambda: w.syn_tab.remove_scheme(), ["structures/S3_reaction.cdxml"])
    assert s["syn"]["scheme"] is None and s["syn"].get("rows") == w.syn_state.get("rows")
    s0 = state_of(w)
    assert s0["compound"]["formula"] and s0["compound"]["mw"]
    s, _ = trip("structure", lambda: w.comp_tab.remove_structure(), ["structures/S3_structure.cdxml"])
    c = s["compound"]
    assert not c.get("formula") and not c.get("mw") and c["mp"] == s0["compound"]["mp"] and c["name"] == s0["compound"]["name"], c
    assert not s["fluo"]["structure"] and not s["nmr"]["structure"] and not any(x["structure"] for x in s["eps"]["series"].values())
    comp = dict(w.compound, formula="C99H99")                      # eingetragene Werte bleiben
    w.set_compound(comp)
    pump()
    s, _ = trip("structure, own formula", lambda: w.comp_tab.remove_structure(), ["structures/S3_structure.cdxml"])
    assert s["compound"]["formula"] == "C99H99" and not s["compound"].get("mw")
    w.undo()
    pump()
    if sys.platform == "win32":
        s0, t0, errs, err = state_of(w), tree(w.project_dir), [], w.error
        w.error = errs.append
        try:
            with open(f("structures/S3_structure.cdxml"), "rb"):
                assert w.comp_tab.remove_structure() is False
        finally:
            w.error = err
        assert errs == [T("rm_locked", name="S3_structure.cdxml")] and state_of(w) == s0 and tree(w.project_dir) == t0, errs
    w.watch_chemdraw()                                              # wie nach dem Oeffnen; das Beispiel setzt die Struktur erst danach
    assert str(w.chemdraw_file("structure").resolve()) in w.cd_watch.files()
    assert w.comp_tab.remove_structure()
    pump()
    new = w.chemdraw_file("structure")
    assert not PRJ.cdxml_has_content(new) and new.name != "S3_structure.cdxml", new
    w.undo()
    pump()
    assert w.chemdraw_file("structure").name == "S3_structure.cdxml"
    for _ in range(60):                                             # macOS meldet das Loeschen erst jetzt, danach haengt sich die App neu an
        if str(w.chemdraw_file("structure").resolve()) in w.cd_watch.files():
            break
        pump()
    assert str(w.chemdraw_file("structure").resolve()) in w.cd_watch.files()     # wieder ueberwacht


def _export(w, d, f):
    """Nach dem Entfernen: Export und SI ohne die entfernten Daten; gespeichert und wieder geoeffnet derselbe Stand."""
    cv = {e["label"]: e["uid"] for e in w.cv_state["files"]}
    gone = ["S3_CV_200mVs.DTA", "S3_IR.0", "S3_PXRD.xy", "S3_HRMS.docx", "S3_NBO.out", "S3_reaction.cdxml", "S3_TD-DFT.out"]
    nbo = [Path(x["file"]).name for x in w.dft_state["nbo"]["files"]]
    for act in (lambda: w.cv_tab.remove_data(cv["200 mV s-1"]), lambda: w.irms_tab.clear_ir(), lambda: w.xray_tab.set_pxrd_file(None),
                lambda: w.hrms_tab.remove_data("ms_file"), lambda: (_row(w.dft_tab.nbo.tbl_files, nbo.index("S3_NBO.out")), w.dft_tab.nbo.remove())[1],
                lambda: w.syn_tab.remove_scheme(),
                lambda: w.ov_tab.remove_data([e["uid"] for e in w.ov_state["entries"] if e["kind"] == "calc"])):
        assert act() is not False                                # ohne Pause: kurz nacheinander entfernt
    pump()
    assert not [x for x in tree(w.project_dir) if Path(x).name in gone]
    errs, err = [], w.error
    w.error = errs.append
    try:
        w.export_all_tabs()
        pump()
        w.export_si()
    finally:
        w.error = err
    assert not errs, errs
    si = next((Path(w.project_dir)).rglob("*_SI.docx"))
    import zipfile
    text = zipfile.ZipFile(si).read("word/document.xml").decode("utf-8")
    assert "IR (" not in text and "S3_NBO.out" not in text and len(text) > 5000
    s1, pdir, n = state_of(w), Path(w.project_dir), len(RM.to_trash.origin)
    assert w.save_project() and w.close_project() is not False
    pump()
    names = [x.name for x in RM.to_trash.origin[n:]]
    assert all(x in names for x in gone) and not RM.store_dir(pdir).exists(), names
    assert w.open_project(pdir, ask=False)
    pump()
    diff = [x for x in differs(s1, state_of(w)) if "layout" not in x]
    assert not diff and len(w._undo) == 1, diff[:8]
    w.close_project()
    pump()
    assert w.open_project(pdir, ask=False)                       # ohne Pause: gleich nach dem Oeffnen entfernt
    n = len(w.cv_state["files"])
    assert w._restoring and w.cv_tab.remove_data(w.cv_state["files"][0]["uid"]), "Entfernen gleich nach dem Oeffnen"
    pump()
    assert len(w._undo) == 2 and len(w.cv_state["files"]) == n - 1, len(w._undo)
    w.undo()
    pump()
    assert len(w.cv_state["files"]) == n and Path(w.cv_state["files"][0]["file"]).exists()
    w.close_project()
    pump()


def _store(d, report):
    """Ablage ohne Oberfläche: Verweise, Begleitdateien, geteilte Dateien, Namen, Abbruch, Papierkorb."""
    p = PRJ.create(d / "store")
    for f in ("data/cv/a.DTA", "data/dft/x.out", "data/dft/x.xyz", "data/dft/x.inp", "data/nmr/1H/s_10/fid", "structures/m.cdxml",
              "structures/m.svg", "structures/m.elucida-drawing.json", "own.csv"):
        (p / f).parent.mkdir(parents=True, exist_ok=True)
        (p / f).write_text(f, encoding="utf-8")
    out_ = d / "store_original.csv"
    out_.write_text("outside", encoding="utf-8")
    st = {"cv": {"files": [{"file": str(p / "data/cv/a.DTA")}, {"file": str(p / "data" / "cv" / "a.DTA")}]},
          "eps": {"files": [str(out_), str(p / "own.csv")]}, "nmr": {"raw": [{"path": "data/nmr/1H/s_10"}]},
          "dft": {"entries": [{"file": "data/dft/x.out"}]}, "x": {"text": "a/b\nc", "sub": "data/cv"}}
    r = RM.refs(st, p)
    assert {Path(k).as_posix(): n for k, n in r.items()} == {"data/cv/a.DTA": 2, "data/nmr/1H/s_10": 1, "data/dft/x.out": 1}, r
    assert [c.name for c in RM.companions(p / "structures/m.cdxml")] == ["m.elucida-drawing.json", "m.svg"]
    t0 = tree(p)
    RM.take_out(p, [["data/dft/x.out", "data/dft/x.inp", "data/dft/x.xyz"], ["data/nmr/1H/s_10"]])
    assert set(t0) - set(tree(p)) == {"data/dft/x.out", "data/dft/x.xyz", "data/dft/x.inp", "data/nmr/1H/s_10/fid"}
    # der Name bleibt vergeben: eine andere Datei gleichen Namens heißt anders, dieselbe kommt samt Begleitdateien zurück
    new = d / "in" / "x.out"
    new.parent.mkdir(exist_ok=True)
    new.write_text("another calculation", encoding="utf-8")
    assert Path(PRJ.import_file(p, new, "data/dft")).name == "x_2.out" and not (p / "data/dft/x.out").exists()
    new.write_text("data/dft/x.out", encoding="utf-8")
    assert Path(PRJ.import_file(p, new, "data/dft")).name == "x.out" and (p / "data/dft/x.xyz").exists()
    (p / "data/dft/x_2.out").unlink()
    # Abbruch vor dem Speichern: die Projektdatei nennt das Experiment noch -> zurück, nichts im Papierkorb
    back, gone, left = RM.settle(p, st)
    assert [Path(x).as_posix() for x in back] == ["data/nmr/1H/s_10"] and not gone and not left and tree(p) == t0
    assert not RM.store_dir(p).exists() and out_.exists() and (p / "own.csv").exists()
    # Abbruch mitten im Verschieben: Verzeichnis geschrieben, erst eine von drei Dateien verschoben
    RM.take_out(p, [["data/dft/x.out", "data/dft/x.inp", "data/dft/x.xyz"]])
    s = RM.steps(p)[0]
    os.rename(s / "data/dft/x.xyz", p / "data/dft/x.xyz")
    assert len(RM.settle(p, st)[0]) == 2 and tree(p) == t0
    # nicht mehr genannt: Papierkorb, von seinem alten Platz aus; ohne Verzeichnis (beschädigt) ebenso, einzeln
    RM.take_out(p, [["data/cv/a.DTA"]])
    RM.take_out(p, [["structures/m.cdxml", "structures/m.svg", "structures/m.elucida-drawing.json"]])
    (RM.steps(p)[1] / RM.INDEX).write_text("[", encoding="utf-8")
    n = len(RM.to_trash.origin)
    back, gone, left = RM.settle(p, {})
    assert not back and not left and len(gone) == 4 and not RM.store_dir(p).exists(), (back, gone, left)
    assert RM.to_trash.origin[n] == p / "data/cv/a.DTA", RM.to_trash.origin[n:]
    # kein Papierkorb (Netzlaufwerk): bleibt abgelegt, nichts wird gelöscht
    keep, RM.to_trash = RM.to_trash, lambda _p: False
    try:
        RM.take_out(p, [["data/dft/x.out"]])
        back, gone, left = RM.settle(p, {})
        assert not gone and left == ["data/dft/x.out"] and RM.stored(p / "data/dft/x.out").exists()
        # Platz anders belegt und noch genannt: beide bleiben
        (p / "data/dft/x.out").write_text("someone else", encoding="utf-8")
        back, gone, left = RM.settle(p, st)
        assert not back and not gone and left and (p / "data/dft/x.out").read_text(encoding="utf-8") == "someone else"
        assert RM.stored(p / "data/dft/x.out").read_text(encoding="utf-8") == "data/dft/x.out"
    finally:
        RM.to_trash = keep
    if sys.platform == "win32":                                  # gesperrt: alles oder nichts
        t0 = tree(p)
        with open(p / "data/dft/x.xyz", encoding="utf-8"):
            try:
                RM.take_out(p, [["data/dft/x.inp", "data/dft/x.xyz"]])
                raise AssertionError("locked file moved")
            except PermissionError:
                pass
        assert tree(p) == t0 and len(RM.steps(p)) == 1
    report.append("Remove data, file store (shared and companion files, names, interruption, trash): OK")


def _csv(path, names, seed=0):
    """Erfundene Cary-CSV: je Probe zwei Banden, Höhe nach der Konzentration im Namen bzw. der Reihenfolge."""
    import numpy as np
    wl = np.arange(700.0, 249.0, -1.0)
    ys = [(0.9 / (k + 1)) * (np.exp(-0.5 * ((wl - 420 - seed) / 22) ** 2) + 0.6 * np.exp(-0.5 * ((wl - 310) / 18) ** 2)) for k in range(len(names))]
    lines = ["".join(f"{n},," for n in names), "Wavelength (nm),Abs," * len(names)]
    lines += ["".join(f"{x:.1f},{y[i]:.6f}," for y in ys) for i, x in enumerate(wl)]
    Path(path).write_text("\r\n".join(lines), encoding="utf-8", newline="")
    return Path(path)


def _eps(w, d, report):
    """ε: einzelne Messdatei; Angaben der übrigen bleiben, gesperrte und fehlende Datei, Speichern und Schließen."""
    p = d / "eps_compound"
    assert w.create_project(p)
    pump()
    src = d / "in"
    a = _csv(src / "first.csv", ["RM-A-1mgml_THF", "RM-A-0p5mgml_THF", "RM-A-0p25mgml_THF", "RM-A-0p125mgml_THF"])
    b = _csv(src / "second.csv", ["c1", "c2", "c3"], seed=60)
    c = _csv(src / "third.csv", ["RM-C-1mgml_THF", "RM-C-0p5mgml_THF", "RM-C-0p25mgml_THF"], seed=30)
    assert w.open_files([a, b, c], ask=False) and set(w.groups) == {"RM-A", "RM-C"}, w.groups
    w.conc.update({f"second: c{k + 1}": {"conc": 0.8 / 2 ** k, "unit": "mM"} for k in range(3)})
    w.conc["third: RM-C-0p25mgml_THF"] = {"off": True}
    assert w.rebuild_groups() and set(w.groups) == {"RM-A", "RM-C", "first"}, w.groups    # Vorgabe: Name der ersten Datei
    w.series["RM-A"]["mw"], w.series["RM-C"]["mw"], w.series["first"]["solvent"] = 100.0, 200.0, "THF"
    w.current = "RM-C"
    w.render()
    files = {Path(x).name: x for x in w.eps_files()}
    ref = {g: [(s["name"].split(": ")[-1], s["c"]) for s in ss] for g, ss in w.groups.items()}
    s1, _ = round_trip(w, "eps first", lambda: w.remove_eps_file(files["first.csv"]), [files["first.csv"]],
                       [files["second.csv"], files["third.csv"]])
    assert set(s1["eps"]["series"]) == {"RM-C", "first"} and s1["eps"]["series"]["RM-C"]["mw"] == 200.0, s1["eps"]["series"]
    assert all(o["series"] == "first" for k, o in s1["eps"]["conc"].items() if k.startswith("second")), s1["eps"]["conc"]
    if sys.platform == "win32":                                  # gesperrte Datei: Meldung, nichts geändert
        s0, t0, n0, errs, err = state_of(w), tree(p), len(w._undo), [], w.error
        w.error = errs.append
        try:
            with open(files["second.csv"], encoding="utf-8"):
                assert w.remove_eps_file(files["second.csv"]) is False
        finally:
            w.error = err
        assert errs == [T("rm_locked", name="second.csv")] and state_of(w) == s0 and tree(p) == t0 and len(w._undo) == n0, errs
    # bis auf eine: die Schlüssel verlieren den Dateinamen, Konzentrationen und abgewählte Proben gelten weiter
    assert w.remove_eps_file(files["first.csv"]) and w.remove_eps_file(files["second.csv"])
    pump()
    assert w.conc == {"RM-C-0p25mgml_THF": {"off": True}} and set(w.groups) == {"RM-C"} and len(w.groups["RM-C"]) == 2, w.conc
    assert w.F is not None and w.current == "RM-C" and w.table.rowCount() > 0 and w.lbl_file.text() == "third.csv"
    names_ = [f.name for f in w.export_all(d / "eps_export")]
    assert names_ and not any("RM-A" in n for n in names_), names_
    w.undo()
    pump()
    w.undo()
    pump()
    assert {g: [(s["name"].split(": ")[-1], s["c"]) for s in ss] for g, ss in w.groups.items()} == ref and len(w.eps_files()) == 3
    # ein neuer Schritt nach dem Rückgängig: nichts zu wiederholen, die Datei bleibt
    w.glob["d_cm"] = 2.0
    w.push_undo()
    assert not w._redo and not w.removal.back
    # entfernt, gespeichert, geschlossen: Papierkorb vom alten Platz aus, Projekt öffnet ohne die Datei
    assert w.remove_eps_file(files["first.csv"])
    pump()
    n = len(RM.to_trash.origin)
    assert w.save_project() and RM.store_dir(p).exists()
    assert w.close_project() is not False
    pump()
    assert [x.name for x in RM.to_trash.origin[n:]] == ["first.csv"] and not RM.store_dir(p).exists(), RM.to_trash.origin[n:]
    assert RM.to_trash.origin[-1].parent == (p / "data/uvvis").resolve() and a.exists()        # Original unberührt
    assert not any("first.csv" in str(k) for k in w.extra_cache)
    assert w.open_project(p, ask=False)
    pump()
    assert set(w.groups) == {"RM-C", "first"} and len(w._undo) == 1, w.groups
    # eine Datei fehlt beim Öffnen (die Auswertung ruht): die fehlende entfernen genügt
    third = Path(next(x for x in w.eps_files() if x.endswith("third.csv")))
    assert w.close_project() is not False
    os.rename(third, d / "third_moved.csv")
    assert w.open_project(p, ask=False)
    pump()
    assert not w.csv_paths and len(w.eps_files()) == 2 and "third.csv" in w.lbl_file.text()
    assert w.remove_eps_file(str(third)) and w.eps_files() == w.csv_paths and set(w.groups) == {"first"}, (w.eps_files(), w.conc)
    pump()
    assert len(w.groups["first"]) == 3
    # letzte Datei: leerer Tab; Absturz vor dem Speichern -> beim nächsten Öffnen ist die Datei wieder da
    w.save_project()
    saved = (p / PRJ.PROJECT_FILE).read_text(encoding="utf-8")
    assert w.remove_eps_file(w.eps_files()[0]) and w.F is None and not w.samples and w.lbl_file.text() == T("no_file")
    pump()
    w.autosave_timer.stop()
    crash = d / "eps_crashed"
    shutil.copytree(p, crash)
    (crash / PRJ.PROJECT_FILE).write_text(saved, encoding="utf-8")
    w.close_project()
    n = len(RM.to_trash.origin)
    assert w.open_project(crash, ask=False)
    pump()
    assert set(w.groups) == {"first"} and len(RM.to_trash.origin) == n and not RM.store_dir(crash).exists(), w.groups
    w.close_project()
    pump()
    report.append("Remove data, UV-Vis files (concentrations kept, locked and missing file, undo, close, crash): OK")
