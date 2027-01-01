"""elucida/selftest_v210_folder.py - Selbsttest-Gruppe „v210_folder“: Projekt aus einem Ordner, mehrere Dateien auf einmal.
Erfundene Daten in einem absichtlich unordentlichen Ordner, eigenes Fenster. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from elucida.selftest_exports import Bench, pump

BANDS = ((420.0, 21000.0, 18.0), (310.0, 15000.0, 14.0))
CDXML_ONE = "c1ccccc1C#Cc1ccncc1"


def _epr(p):
    from elucida.formats import epr as FEPR  # noqa: F401  (Format: `read_bes3t`)
    B = np.linspace(3280.0, 3430.0, 1501)
    y = np.gradient(np.exp(-((B - 3352.0) / 3.0) ** 2))
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.with_suffix(".DSC").write_text("\n".join(
        ["#DESC\t1.2", "DSRC\tEXP", "BSEQ\tLIT", "IKKF\tREAL", "XTYP\tIDX", "YTYP\tNODATA", "IRFMT\tD", f"XPTS\t{len(B)}", f"XMIN\t{B[0]}",
         f"XWID\t{B[-1] - B[0]}", "XUNI\t'G'", "#SPL\t1.2", "MWFQ\t9.400000e9", "STMP\t298", "#DSL\t1.0"]), encoding="latin-1")
    y.astype("<f8").tofile(p.with_suffix(".DTA"))


def _cv(p, rate=100.0, seed=0, title=None):
    from elucida.app import demo as DEMO
    Path(p).parent.mkdir(parents=True, exist_ok=True)
    cycles, t = DEMO.cv_cycles([(0.35, 8.0)], rate, -0.2, 0.9, seed=seed)
    DEMO.write_dta(p, cycles, rate, times=t)
    if title:
        raw = Path(p).read_bytes()
        Path(p).write_bytes(raw.replace(b"DATE\tLABEL", f"TITLE\tLABEL\t{title}\tTest &Identifier\r\nDATE\tLABEL".encode("latin-1"), 1))


def messy(root):
    """Erfundener Ordner eines Projekts: drei Verbindungen K1, K2, K3, deutsche und englische Namen, Leerzeichen, Umlaute,
    doppelte, leere, beschädigte und fremde Dateien, Messordner, Systemdateien."""
    from PIL import Image
    from rdkit import Chem
    from elucida.app import demo as DEMO
    from elucida.formats import bruker_nmr as BN
    from elucida.tabs import dft as DFT
    from elucida.tabs import nmr as NMR
    from elucida.selftest_u2 import _chrom_file
    root = Path(root)
    for d in ("K1/UV-Vis", "K1/NMR", "K1/Zyklovoltammetrie", "K2 Messungen", "NMR", "IR", "Electrochemistry (old)/K3", "EPR", "2026-05-03", "DFT",
              "HPLC", "leerer Ordner"):
        (root / d).mkdir(parents=True, exist_ok=True)
    DEMO.uvvis_csv(root / "K1/UV-Vis/K1 Verdünnungsreihe THF.csv", "K1", BANDS, (5, 10, 20, 40, 80))
    BN.make_test_1d(root / "K1/NMR/K1-1H/10", [(7.3, 2.0, 1.5), (2.1, 3.0, 1.5)], td=8192, si=8192)
    BN.make_test_1d(root / "K1/NMR/K1-1H/11", [(7.3, 2.0, 1.5), (2.1, 3.0, 1.5)], td=8192, si=8192, seed=8)
    _cv(root / "K1/Zyklovoltammetrie/K1 CV 100 mVs.DTA")
    _cv(root / "K1/Zyklovoltammetrie/K1 CV 200 mVs.DTA", 200.0, 1)
    shutil.copy(root / "K1/Zyklovoltammetrie/K1 CV 100 mVs.DTA", root / "2026-05-03/Messung 7.DTA")           # Kopie unter anderem Namen
    DEMO.make_ms_report(root / "K2 Messungen/K2_HRMS Bericht.docx", "K2", "C13H9N")
    DEMO.make_ms_pdf(root / "K2 Messungen/MS final.pdf", "C13H9N")
    (root / "K2 Messungen/K2.cdxml").write_text(DEMO.acs_cdxml(DEMO.mol_cdxml(Chem.MolFromSmiles(CDXML_ONE))), encoding="utf-8")
    (root / "K2 Messungen/K2.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg' width='10' height='10'><path d='M0 0L9 9'/></svg>", encoding="utf-8")
    Image.new("RGB", (60, 80), (30, 120, 60)).save(root / "K2 Messungen/Küvette grün.jpg")
    _cv(root / "K2 Messungen/K1_CV_falsch abgelegt.DTA", 50.0, 2)                                           # Ordner K2, Name K1
    NMR.make_test_svg(root / "NMR/K3_1H.svg")
    NMR.make_test_svg(root / "NMR/K3 13C.svg", nuclei=("13C",))
    DEMO.make_opus(root / "IR/K1.0")
    DEMO.make_raman(root / "IR/K3_Raman.txt", [(1600.0, 40.0), (1100.0, 20.0)])
    DEMO.write_cycling(root / "Electrochemistry (old)/K3/cell 1", "K3_cycling", 1.0, 0.002, (0.9, 0.85), (0.97, 0.96), points=12)
    DEMO.demo_electrolysis(root / "Electrochemistry (old)/K3", "K3")
    _epr(root / "EPR/K3 X-Band 298K")
    DEMO.cary_csv(root / "K3 stability.csv", [(f"K3 {k} h", np.arange(700.0, 300.0, -2.0), np.exp(-((np.arange(700.0, 300.0, -2.0) - 420) / 20) ** 2) * (1 - 0.1 * k),
                                              f"5/3/2026 {8 + k}:00:00 AM") for k in range(4)])
    DFT.make_test_orca(root / "DFT/K1_opt.out")
    (root / "DFT/K1_opt.inp").write_text("! B3LYP def2-SVP Opt\n", encoding="utf-8")
    (root / "DFT/K1_opt.gbw").write_bytes(b"\0\1\2" * 50)
    _chrom_file(root / "HPLC/K2_purity.txt")
    _cv(root / "2026-05-03/scan 3.DTA", 20.0, 3, title="K2 in MeCN")                                        # Verbindung steht nur in der Datei
    (root / "Spektrum.csv").write_text("\n".join(f"{400 + k},{0.01 * k:.3f}" for k in range(60)) + "\n", encoding="utf-8")
    (root / "leer.csv").write_bytes(b"")
    (root / "kaputt.cif").write_text("das ist keine CIF\n", encoding="utf-8")
    (root / "Notizen.txt").write_text("Morgen K1 noch einmal messen, K2 umkristallisieren.\n", encoding="utf-8")
    (root / "Übersicht.pdf").write_bytes(_pdf_text("Besprechung"))
    (root / "Angebot.zip").write_bytes(b"PK\5\6" + b"\0" * 18)
    for n in ("Thumbs.db", "desktop.ini", ".DS_Store", "~$K2_HRMS Bericht.docx", "K1.tmp"):
        (root / n).write_bytes(b"x")
    deep = root.joinpath(*[f"Unterordner {k} {'alte Messungen ' * 3}".strip() for k in range(3)])
    deep.mkdir(parents=True)
    _cv(deep / "K3 CV 100 mVs, zweite Messung mit frischem Elektrolyten.DTA", 100.0, 4)
    return root


def _pdf_text(text):
    import pymupdf
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 90), text)
        return doc.tobytes()


def digest(d):
    from elucida.app import project as PRJ
    return {p.relative_to(d).as_posix(): PRJ._digest(p) if p.is_file() else None for p in sorted(Path(d).rglob("*"))}


def by_name(scan_):
    return {u.rel: u for u in scan_.units}


@contextmanager
def no_windows():
    """Jedes Fenster, das fragt oder meldet, zählt als Fehler: im echten Programm bliebe der Import daran stehen."""
    from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox
    from elucida.app.main_window import MainWindow
    seen, old = [], []

    def trap(owner, name, value=None):
        old.append((owner, name, owner.__dict__.get(name)))
        setattr(owner, name, lambda *a, **k: seen.append(f"{owner.__name__}.{name}") or value)
    for n in ("critical", "warning", "information", "question", "exec"):
        trap(QMessageBox, n)
    for n in ("getText", "getItem", "getDouble", "getInt"):
        trap(QInputDialog, n, ("", False))
    for n in ("getOpenFileName", "getOpenFileNames", "getSaveFileName", "getExistingDirectory"):
        trap(QFileDialog, n, ("", ""))
    trap(QDialog, "exec")
    trap(MainWindow, "_ask_kind")
    try:
        yield seen
    finally:
        for owner, name, v in old:
            delattr(owner, name) if v is None else setattr(owner, name, v)


# ------------------------------------------------------------------------------------------------- Erkennen und Zuordnen
def names(report):
    from elucida.app import folder_names as FN
    for s, want in {"AB-12_UV-Vis_THF": "AB-12", "2026-05-03 AB-12 CV 100 mVs": "AB-12", "260503_K1-13C": "K1", "3a_UV": "3a", "Ferrocen CV": "Ferrocen",
                    "Probe 3 NMR": "Probe 3", "AB-1-234_IR": "AB-1-234", "10mM_K3_abs": "K3", "Messung 3": None, "CV2": None, "Scan1": None,
                    "UV-Vis": None, "2026-05-03": None, "B3LYP_opt": None, "CD2Cl2": None, "1H NMR": None, "100 mVs": None}.items():
        got = FN.folder_name(s)
        assert (got.label if got else None) == want or got and FN.runs(s)[0].label == want, (s, got)
    assert FN.contains("AB-12 x", ("ab12",)) and not FN.contains("AB-12 x", ("ab1",)) and not FN.contains("AB-1-2", ("ab1",))
    got = FN.by_names(["K1_a", "K1_b", "AB-11", "AB-12", "Q7", "Ferrocen CV", "Ferrocen UV", "einzeln", "Messung 1"])
    assert {i: n.label for i, n in got.items()} == {0: "K1", 1: "K1", 2: "AB-11", 3: "AB-12", 5: "Ferrocen", 6: "Ferrocen"}, got
    report.append("Folder import: compound names in file and folder names, method, date, solvent and unit words do not count: OK")


def recognise(d, report):
    from elucida.app import folder_import as FI
    root = messy(d / "Projekt Mai (roh)")
    was = digest(root)
    s = FI.read_all(root)
    u = by_name(s)
    kinds = {k: (v.kind, v.options[:2] if not v.kind else ()) for k, v in u.items()}
    want = {"K1/UV-Vis/K1 Verdünnungsreihe THF.csv": "eps", "K1/NMR/K1-1H/10": "nmr_fid", "K1/Zyklovoltammetrie/K1 CV 100 mVs.DTA": "ec_cv",
            "K2 Messungen/K2_HRMS Bericht.docx": "hrms_report", "K2 Messungen/MS final.pdf": "hrms_report", "K2 Messungen/K2.cdxml": "structure",
            "NMR/K3_1H.svg": "nmr_svg", "IR/K1.0": "ir", "IR/K3_Raman.txt": "raman", "Electrochemistry (old)/K3/cell 1/K3_cycling.DTA": "hcell",
            "Electrochemistry (old)/K3/K3_electrolysis.mpt": "ec_ca", "EPR/K3 X-Band 298K.DSC": "epr", "DFT/K1_opt.out": "dft", "HPLC/K2_purity.txt": "chrom"}
    for k, v in want.items():
        assert kinds[k][0] == v, (k, kinds[k], u[k].why)
    assert kinds["K3 stability.csv"][1] == ("eps", "uvkin") and kinds["Spektrum.csv"][1] == ("eps", "uvkin"), kinds
    assert kinds["K2 Messungen/Küvette grün.jpg"] == (None, ("photo", "hplc_report")) and "other" in u["Übersicht.pdf"].options
    for k, why in {"leer.csv": "fi_empty", "kaputt.cif": "fi_cif_none", "Angebot.zip": "fi_unknown"}.items():
        assert u[k].kind is None and not u[k].options and u[k].why[0] == why, (k, u[k].why)
    assert u["Notizen.txt"].kind is None and not u["Notizen.txt"].options, u["Notizen.txt"].why
    # Begleitdateien: eine Messung, nichts doppelt
    assert [Path(p).name for p in u["K2 Messungen/K2.cdxml"].parts] == ["K2.svg"] and "K2 Messungen/K2.svg" not in u
    assert [Path(p).name for p in u["DFT/K1_opt.out"].parts] == ["K1_opt.inp"] and [Path(p).name for p in u["DFT/K1_opt.out"].left] == ["K1_opt.gbw"]
    assert len(u["Electrochemistry (old)/K3/cell 1/K3_cycling.DTA"].parts) == 4 and not any("CHARGE_#" in k for k in u)
    assert [Path(p).name for p in u["EPR/K3 X-Band 298K.DSC"].parts] == ["K3 X-Band 298K.DTA"] and s.skipped == 5
    p = FI.Plan(s)
    assert [g.name for g in p.groups] == ["K1", "K2 Messungen", "K3"] or [g.name for g in p.groups] == ["K1", "K2", "K3"], [g.name for g in p.groups]
    where = {k: p.group(v.gid).name if v.gid is not None else None for k, v in u.items()}
    assert where["IR/K1.0"] == "K1" and where["K3 stability.csv"] == "K3" and where["DFT/K1_opt.out"] == "K1" and where["HPLC/K2_purity.txt"] == "K2"
    assert where["2026-05-03/scan 3.DTA"] == "K2" and u["2026-05-03/scan 3.DTA"].gwhy[0] == "fi_g_content"
    bad = u["K2 Messungen/K1_CV_falsch abgelegt.DTA"]
    assert bad.gid is None and bad.state == "ask" and bad.gwhy[0] == "fi_g_conflict", bad
    assert [where[k] for k in where if k.startswith("Unterordner")] == ["K3"]
    dup = u["2026-05-03/Messung 7.DTA"]
    assert dup.state == "off" and dup.note[0] == "fi_dup" and where["Spektrum.csv"] is None
    assert all(v.gwhy for v in u.values()), "Zuordnung ohne Grund"
    assert {"use", "ask", "off", "bad"} == set(p.counts())
    # Platz, den es nur einmal gibt: der zweite Bericht ist sichtbar ausgelassen, die Wahl des Nutzers gilt
    a, b = u["K2 Messungen/K2_HRMS Bericht.docx"], u["K2 Messungen/MS final.pdf"]
    assert sorted((a.state, b.state)) == ["off", "use"] and (a if a.state == "off" else b).note[0] == "fi_slot"
    off = a if a.state == "off" else b
    p.set_use([off], True)
    assert off.state == "use" and (b if off is a else a).state == "off"
    # Bearbeiten: umbenennen, verschieben, teilen, zusammenlegen, ausschließen
    k1, k2, k3 = (g.gid for g in p.groups)
    assert p.rename(k1, "K2")[0] == "fi_name_twice" and p.rename(k1, " ")[0] == "fi_name_empty" and p.rename(k1, "CON")[0] == "fi_name_bad"
    assert p.rename(k1, "K1 neu") == () and p.group(k1).name == "K1 neu"
    p.move([bad], k1)
    assert bad.state == "use" and bad.gwhy[0] == "fi_g_user"
    assert p.split([bad], "K4") == () and p.group(bad.gid).name == "K4" and len(p.groups) == 4
    p.merge(bad.gid, k1)
    assert bad.gid == k1 and len(p.groups) == 3
    p.set_use([bad], False)
    assert bad.state == "off" and bad not in [x for _g, us in p.todo() for x in us]
    spec = u["Spektrum.csv"]
    p.set_kind([spec], "uvkin")
    p.move([spec], k3)
    assert spec.state == "use" and spec.kind == "uvkin"
    assert digest(root) == was, "Scannen hat den Ordner verändert"
    # Ordner mit einer Verbindung ohne jeden Hinweis, Grenzen, gesperrter Ordner, vorhandene Verbindung
    one = d / "Zorbanol"
    for n in ("CV 100.DTA", "CV 200.DTA"):
        _cv(one / n, seed=len(n))
    q = FI.Plan(FI.read_all(one))
    assert [g.name for g in q.groups] == ["Zorbanol"] and q.groups and q.units[0].gwhy[0] == "fi_g_root"
    who = d / "Gruppe"                                        # Ordner nach Personen: die Dateinamen nennen die Verbindung
    for n in ("Mira/Q1_CV.DTA", "Mira/Q1_b.DTA", "Mira/Q2_CV.DTA", "Mira/Q2_b.DTA", "Zorbanol/c1.DTA", "Zorbanol/c2.DTA"):
        _cv(who / n, seed=len(n) + ord(n[-5]))
    q = FI.Plan(FI.read_all(who))
    assert [(g.name, len(q.of(g.gid))) for g in q.groups] == [("Q1", 2), ("Q2", 2), ("Zorbanol", 2)], [(g.name, len(q.of(g.gid))) for g in q.groups]
    few = FI.read_all(root, most=5)
    assert len(few.units) == 5 and ("fi_note_most", {"n": 5}) in few.notes
    flat = FI.read_all(root, depth=2)
    assert any(k == "fi_note_depth" for k, _v in flat.notes) and len(flat.units) < len(s.units)
    real = os.scandir

    def locked(p_=".", *a):
        if str(p_).endswith("EPR"):
            raise PermissionError(13, "Access denied", str(p_))
        return real(p_, *a)
    os.scandir = locked
    try:
        assert any(k == "fi_note_denied" and v["d"] == "EPR" for k, v in FI.read_all(root).notes)
    finally:
        os.scandir = real
    import builtins
    keep = builtins.open

    def shut(f, *a, **k):
        if str(f).endswith("K1.0"):
            raise PermissionError(13, "Permission denied", str(f))
        return keep(f, *a, **k)
    builtins.open = shut
    try:
        got = FI.recognize(root / "IR/K1.0")
    finally:
        builtins.open = keep
    assert got[0] is None and got[2][0] == "fi_unreadable", got

    def stop(**kw):
        if kw.get("part"):
            raise FI.Cancelled
    try:
        FI.scan(root, stop)
        raise AssertionError("Abbruch ohne Wirkung")
    except FI.Cancelled:
        pass
    report.append(f"Folder import: {len(s.units)} measurements of a messy folder recognised by content, every assignment with a reason, unclear files stay open: OK")
    return root


# ------------------------------------------------------------------------------------------------- Anlegen
def clean(state, root):
    """Zustand ohne Zufall (Kennungen, Zeiten) und mit Pfaden ab dem Verbindungsordner, zum Vergleichen."""
    roots = sorted({str(Path(root)), Path(root).as_posix(), str(Path(root).resolve()), Path(root).resolve().as_posix()}, key=len, reverse=True)
    text = json.dumps(state, ensure_ascii=False, sort_keys=True, default=str)
    for r_ in roots:
        text = text.replace(json.dumps(r_)[1:-1], "<P>")
    ids = {}
    text = re.sub(r'(?<=[":_/])([0-9a-f]{32}|[0-9a-f]{8})(?=[":_/])', lambda m: 'id%d' % ids.setdefault(m[1], len(ids)), text.replace("\\\\", "/"))
    return json.loads(text)


def differences(a, b, at=""):
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted(set(a) | set(b)) for d in differences(a.get(k), b.get(k), f"{at}/{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{at}/{i}")]
    return [] if a == b else [f"{at}: {str(a)[:80]} | {str(b)[:80]}"]


def files_of(pdir):
    return {k: v for k, v in digest(pdir).items() if v and not k.startswith(".elucida") and ".uvvis_cache" not in k and not k.endswith(".elucida")
            and not k.startswith("exports")}


def run(win, gen, log):
    """Generator wie im Programm ausführen, ohne Uhr -> (Ergebnis, Fehler)."""
    from PySide6.QtWidgets import QWidget
    from elucida.app import folder_load as FL
    page = QWidget()
    got = FL.Runner(win, page, log).start(gen, sync=True)
    page.deleteLater()
    return got


def plan_of(root):
    """Vorschlag für den unordentlichen Ordner und die Antworten, die ein Nutzer auf die offenen Fragen gäbe."""
    from elucida.app import folder_import as FI
    p = FI.Plan(FI.read_all(root))
    u = by_name(p.scan)
    gid = {g.name: g.gid for g in p.groups}
    p.set_kind([u["K3 stability.csv"]], "uvkin")
    p.move([u["K2 Messungen/K1_CV_falsch abgelegt.DTA"]], gid["K1"])
    return p


def by_hand(w, place, root):
    """Dieselben Dateien von Hand: je Verbindung die Lader der Tabs, Datei für Datei."""
    from elucida.app import folder_load as FL
    from elucida.app import publication as PUB
    r = Path(root)
    pub = Path(place) / "von Hand"
    pub.mkdir()
    PUB.create(pub, title="Mai")
    w.open_publication(pub)
    cv = r / "K1/Zyklovoltammetrie"
    steps = {
        "K1": lambda: (w.open_files([str(r / "K1/UV-Vis/K1 Verdünnungsreihe THF.csv")]), w.nmr_tab.import_topspin(r / "K1/NMR/K1-1H/10"),
                       w.nmr_tab.import_topspin(r / "K1/NMR/K1-1H/11"), w.dft_tab.open_files([str(r / "DFT/K1_opt.out")]), w.irms_tab.load_ir(str(r / "IR/K1.0")),
                       w.cv_tab.load_files([str(cv / "K1 CV 100 mVs.DTA")]), w.cv_tab.load_files([str(cv / "K1 CV 200 mVs.DTA")]),
                       w.cv_tab.load_files([str(r / "K2 Messungen/K1_CV_falsch abgelegt.DTA")])),
        "K2": lambda: (w.comp_tab.set_structure(str(r / "K2 Messungen/K2.cdxml")), w.hrms_tab.load_ms(str(r / "K2 Messungen/K2_HRMS Bericht.docx")),
                       w.cv_tab.load_files([str(r / "2026-05-03/scan 3.DTA")]), w.hplc_tab.load_files([str(r / "HPLC/K2_purity.txt")])),
        "K3": lambda: (w.uvkin_tab.load_files([str(r / "K3 stability.csv")]), w.nmr_tab.load_svg(str(r / "NMR/K3 13C.svg")), w.nmr_tab.load_svg(str(r / "NMR/K3_1H.svg")),
                       w.irms_tab.set_raman(str(r / "IR/K3_Raman.txt")), *(w.cv_tab.load_files([str(p)]) for p in sorted(r.glob("Unterordner*/*/*/*.DTA"))),
                       w.hcell_tab.load_files([str(r / "Electrochemistry (old)/K3/cell 1/K3_cycling.DTA")]),
                       w.hcell_tab.load_files([str(r / "Electrochemistry (old)/K3/K3_electrolysis.mpt")]),
                       w.hcell_tab.load_files([str(r / "Electrochemistry (old)/K3/K3_electrolysis_blank.mpt")]), w.epr_tab.load_exp([str(r / "EPR/K3 X-Band 298K.DSC")]))}
    for n, load in steps.items():
        assert w.new_compound_in_publication(n)
        FL._opened(w)
        load()
        FL._settle_tabs(w, {"K1": ("nmr", "dft", "irms", "cv"), "K2": ("compound", "hrms", "cv", "hplc"),
                            "K3": ("uvkin", "nmr", "irms", "cv", "hcell", "epr")}[n])
        pump(0.3)
        w._flush_edits()
        w.save_project()
    w.close_project()
    return pub


def create(b, root, report):
    from elucida.app import folder_load as FL
    from elucida.app import project as PRJ
    from elucida.app import publication as PUB
    w, d = b.win, b.out / "Ziel"
    d.mkdir()
    was, here = digest(root), digest(b.pub)
    w.go_home() if w.project_dir or w.publication_dir else None
    recent = w.settings.value("recent_projects")
    with no_windows() as seen:
        # Abbruch mitten in der zweiten Verbindung und ein Fehler beim Speichern: nichts bleibt
        for how in ("cancel", "disk"):
            log, p, n = FL.Log(), plan_of(root), []

            def gen(how=how, p=p, log=log, n=n):
                inner, val = FL.create(w, p, log, place=d, name="Mai"), None
                try:
                    while True:
                        say = inner.send(val)
                        n.append(say.text)
                        if say.text and len([x for x in n if x and x.startswith("K2")]) == 2:
                            inner.throw(FL.Stop() if how == "cancel" else OSError(28, "No space left on device"))
                        val = yield say
                except StopIteration as ex:
                    return ex.value
            got = run(w, gen(), log)
            assert isinstance(got[1], FL.Stop if how == "cancel" else OSError), (how, got)
            assert not any(d.iterdir()), (how, list(d.iterdir()))
            assert not w.project_dir and not w.__dict__.get("_folder_busy") and w.settings.value("recent_projects") == recent, how
        log, p = FL.Log(), plan_of(root)
        (to, ex) = run(w, FL.create(w, p, log, place=d, name="Mai"), log)
        assert ex is None, ex
        assert not seen, seen
    assert Path(to) == d / "Mai" and [x.name for x in d.iterdir()] == ["Mai"], list(d.iterdir())
    assert not log.bad, log.bad
    assert len(log.loaded) == sum(len(us) for _g, us in p.todo()), "nicht alles geladen"
    assert digest(root) == was and digest(b.pub) == here, "Quelle oder anderes Projekt verändert"
    assert sorted(c.name for c in PUB.sync(to)[0]) == ["K1", "K2", "K3"]
    for c in ("K1", "K2", "K3"):
        text = (Path(to) / c / PRJ.PROJECT_FILE).read_text(encoding="utf-8")
        assert FL.STAGE not in text and str(root) not in text and Path(root).as_posix() not in text, c
    report.append("Folder import: cancel and a full disk in the middle leave nothing behind, the source folder is unchanged, no window asks: OK")
    hand = by_hand(w, d, root)
    for c in ("K1", "K2", "K3"):
        a, h = files_of(to / c), files_of(hand / c)
        assert a == h, (c, sorted(set(a.items()) ^ set(h.items())))
        x, y = clean(PRJ.load(to / c), to / c), clean(PRJ.load(hand / c), hand / c)
        used = {u.tab for g, us in p.todo() if g.name == c for u in us} | {"compound"}
        for s in (x, y):                                      # Vorgaben nur angesehener Tabs hängen davon ab, was vorher offen war
            for k in ["tab"] + [k for k in w._TAB_ORDER if k not in used]:
                s.pop(k, None)
        assert not differences(x, y), (c, differences(x, y)[:12])
    report.append("Folder import: the project equals the one built by loading the same files tab by tab: OK")
    return Path(to)
