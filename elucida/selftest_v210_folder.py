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
    (root / "DFT/K3_tddft.out").write_text("".join(f" Excited State {k:3d}:      Singlet-A      {3.0 + 0.3 * k:.4f} eV  {1239.84 / (3.0 + 0.3 * k):.2f} nm  f=0.{k}234  <S**2>=0.000\n"
                                                   for k in range(1, 5)), encoding="utf-8")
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
                    "UV-Vis": None, "2026-05-03": None, "B3LYP_opt": None, "CD2Cl2": None, "1H NMR": None, "orca_h2o": None, "scan_C02": None, "casscf_nevpt2": None, "100 mVs": None, "3c_IR": "3c", "24h_K1": "K1", "3d": "3d", "5h_abs": None, "10K_EPR": None}.items():
        got = FN.folder_name(s)
        assert (got.label if got else None) == want or got and FN.runs(s)[0].label == want, (s, got)
    assert FN.contains("AB-12 x", ("ab12",)) and not FN.contains("AB-12 x", ("ab1",)) and not FN.contains("AB-1-2", ("ab1",))
    assert {n.label for n in FN.by_names(["3a_IR", "3b_IR", "3c_IR", "4d_IR"]).values()} == {"3a", "3b", "3c", "4d"}
    got = FN.by_names(["K1_a", "K1_b", "AB-11", "AB-12", "Q7", "Ferrocen CV", "Ferrocen UV", "einzeln", "Messung 1"])
    assert {i: n.label for i, n in got.items()} == {0: "K1", 1: "K1", 2: "AB-11", 3: "AB-12", 5: "Ferrocen", 6: "Ferrocen"}, got
    report.append("Folder import: compound names in file and folder names, method, date, solvent and unit words do not count: OK")


def numbers(report):
    """Laborbuchnummern (erfunden): ganze Nummer samt Buch, Ansatz und Fraktion; was verschieden heißt, bleibt getrennt."""
    from elucida.app import folder_import as FI
    from elucida.app import folder_names as FN
    key = lambda s: next((n.key[0] for n in FN.runs(s) if n.code), None)  # noqa: E731
    for group in (("XQZ-123_UVVis", "XQZ-123_1H", "XQZ123_IR", "xqz_123_CV", "XQZ 123 UV", "20261103_XQZ123_UV", "261104_XQZ123_CV", "XQZ-123 CV 100 mVs", "XQZ-123-13C"),
                  ("XQZ-II-045_1H", "XQZ_II_045_IR", "XQZ II 045", "XQZ-II045_IR", "XQZ.II.045", "xqz_ii_045"), ("XQZ-2-045", "XQZ.2.045", "XQZ2-045"), ("XQZ.123", "XQZ-123"), ("MS-II-045_IR", "MS-II-045_1H"), ("EXP-26-AB1234_IR", "EXP-26-AB1234_1H"), ("XQZ20261103-1_IR", "XQZ20261103-1_CV")):
        assert len({key(s) for s in group}) == 1 and key(group[0]), [(s, key(s)) for s in group]
    apart = ["XQZ-123_IR", "XQZ-124_IR", "XQZ-123A_IR", "XQZ-123B_IR", "XQZ-123-F2_1H", "XQZ-123-2_1H", "XQZ-0123_HRMS", "XQZ-II-045_1H", "XQZ-III-045_1H", "RST-II-045_1H",
             "II-045_1H", "XQZ-2-045_IR", "XQZ-03-045-1_13C", "EXP-26-AB1234_IR", "EXP-26-AB1235_1H", "EXP-25-AB1234_IR", "XQZ20261103-1_IR", "XQZ20261103-2_IR", "XQZ-123 Fraktion 2 IR"]
    assert len({key(s) for s in apart}) == len(apart), [(s, key(s)) for s in apart]
    assert [FN.page_number(s) for s in ("1234_IR", "1234 CV", "0012_IR", "2026_IR", "3112_IR", "20261103_IR", "261103_IR", "785_Raman", "1064_Raman", "12_IR", "1h_0001")] == \
        ["1234", "1234"] + [""] * 9, "Zahl ohne Bedeutung"
    for s in ("DMSO 298K", "DMSO-298", "THF_500", "IMG_20260503", "DSC_0123", "Scan-100", "CV-100", "CDCl3 400", "TBAPF6-100", "MeCN 100 mV", "AV400", "CHI760", "EPR X 298K", "Part II 3", "Teil I 2",
              "Scan II 045", "CV-I-100", "Run II 3", "Phase I 12", "Serie V 12", "Plot-X-12", "IR II 12", "Ag I 120", "Cu II 120", "Spectrum II 12"):
        assert not any(n.strong for n in FN.runs(s)), (s, FN.runs(s))

    def plan(*files, root="C:/x/Mai"):
        """(Pfad, Art[, Text im Kopf]) -> Plan"""
        us = []
        for rel, kind, *words in files:
            at, name = rel.rpartition("/")[::2]
            us.append(FI.Unit([f"{root}/{rel}"], rel, name, kind, (), ("fi_head", {}), stem=name.rpartition(".")[0] or name, dirs=tuple(at.split("/")) if at else (), words=list(words)))
            us[-1].inside = [n for w in words for n in FN.runs(w)[:1] if n.strong]
        return FI.Plan(FI.Scan(root, us))

    def got(p):
        return {u.rel: p.group(u.gid).name if u.gid is not None else None for u in p.units}
    # Nummer im Kopf der Textdateien
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        for k, (ext, head) in enumerate(((".mpt", "EC-Lab ASCII FILE\nComments : XQZ-123 in MeCN\n"), (".DSC", "#DESC\t1.2\nTITL\t'XQZ-123 X-Band'\n"), (".txt", "Sample Name\tXQZ-123\n"),
                                         (".csv", '"Sample ID","XQZ-123"\n'), (".jdx", "##TITLE=XQZ-123\n"), (".asc", "Messung ohne Angabe\n"))):
            f = Path(tmp) / f"{k}{ext}"
            f.write_text(head, encoding="utf-8")
            assert [n.label for t in FI._fields(f) for n in FN.runs(t)[:1]] == ([] if ext == ".asc" else ["XQZ-123"]), (ext, FI._fields(f))
    # Nur Zahlen: erst, wenn verschiedene Messungen dieselbe tragen
    p = plan(("1234_IR.0", "ir"), ("1234_CV.DTA", "ec_cv"), ("1235_IR.0", "ir"), ("1240 a.DTA", "ec_cv"), ("1240 b.DTA", "ec_cv"))
    assert list(got(p).values()) == ["1234", "1234", None, None, None] and p.units[0].gwhy[0] == "fi_g_number", got(p)
    # Führende Nullen: getrennt und gesagt
    p = plan(("XQZ-0123_IR.0", "ir"), ("XQZ-123_CV.DTA", "ec_cv"))
    assert len(p.groups) == 2 and [h.why for h in p.hints.values()] == ["zeros"], p.hints
    # Nummer nur in der Datei; eine andere Nummer im Kopf als im Namen bleibt sichtbar; Fraktion steht im Grund
    p = plan(("10", "nmr_fid", "XQZ-123 1H CDCl3"), ("11", "nmr_fid", "XQZ-123 13C"), ("Run1.txt", "chrom", "RST-200"), ("XQZ-123_CV.DTA", "ec_cv", "XQZ-124 alt"), ("XQZ-123_b_IR.0", "ir"))
    assert list(got(p).values()) == ["XQZ-123", "XQZ-123", "RST-200", "XQZ-123", "XQZ-123"], got(p)
    assert p.units[0].gwhy[0] == "fi_g_content" and p.units[3].note[0] == "fi_inside" and p.units[4].gwhy == ("fi_g_name_rest", {"p": "XQZ-123", "r": "b"}), [(u.gwhy, u.note) for u in p.units]
    # Ordner heißt wie in der Arbeit, Dateien nach dem Laborbuch; zwei Nummern im Ordner einer dritten bleiben offen
    p = plan(("3a/XQZ-123_IR.0", "ir"), ("3a/XQZ-130_CV.DTA", "ec_cv"), ("XQZ-123_EPR.DSC", "epr"), ("XQZ-200/XQZ-201_IR.0", "ir"), ("XQZ-200/XQZ-200_CV.DTA", "ec_cv"))
    assert list(got(p).values()) == ["3a", "3a", "3a", None, "XQZ-200"] and p.units[2].gwhy[0] == "fi_g_nick" and p.units[3].gwhy[0] == "fi_g_conflict", got(p)
    assert p.groups[0].shown() == ["XQZ-123", "XQZ-130"], p.groups
    # Umbenannt und zusammengelegt: die Nummern bleiben
    p = plan(("XQZ-123_IR.0", "ir"), ("XQZ-130_CV.DTA", "ec_cv"), ("XQZ-140_CV.DTA", "ec_cv"))
    a, b, c = p.groups
    p.rename(a.gid, "3a")
    p.merge(b.gid, a.gid)
    assert a.numbers() == a.shown() == ["XQZ-123", "XQZ-130"] and len(p.groups) == 2
    p.move(p.of(c.gid), a.gid)
    assert a.numbers() == ["XQZ-123", "XQZ-130", "XQZ-140"]
    # Vorhandenes Projekt: Name oder Nummer; zwei Verbindungen mit derselben Nummer entscheidet der Nutzer
    p = plan(("XQZ-123_IR.0", "ir"), ("XQZ-123_CV.DTA", "ec_cv"), ("5_EPR.DSC", "epr"), ("3c EPR.DSC", "epr"), ("RST-77_CV.DTA", "ec_cv"), ("RST-300_CV.DTA", "ec_cv"), ("XQZ-0123_EPR.DSC", "epr"))
    K = FI.Known
    p.link([K("C:/p/3a", "3a", ["XQZ-123"], {"ir": "alt.0"}), K("C:/p/3c", "3c"), K("C:/p/4", "4", ["RST-300"]), K("C:/p/6", "6", ["RST-300"])])
    assert list(got(p).values()) == ["3a", "3a", None, "3c", "RST-77", None, "XQZ-0123"], (got(p), [u.gwhy for u in p.units])
    assert p.units[0].note == ("fi_full", {"p": "alt.0"}) and p.units[5].gwhy[0] == "fi_g_known_two" and [h.why for h in p.hints.values()] == ["zeros"], (p.units[0].note, p.hints)
    g = p.group(p.units[1].gid)
    assert g.known is not None and p.problem("3c", g.gid)[0] == "fi_name_twice" and p.rename(g.gid, "7") == () and g.known is None and p.units[0].state == "use"
    p.merge(g.gid, next(k for k in p.known if k.name == "6"))
    assert p.group(p.units[1].gid).known.name == "6" and p.group(p.units[1].gid).shown() == ["RST-300", "XQZ-123"]
    p.link([])
    assert got(p)["3c EPR.DSC"] is None and all(x.known is None for x in p.groups)
    # Ähnliche Nummern: nur ein Vorschlag mit Grund, bis zur Antwort getrennt
    def like(*stems, known=()):
        """{Gruppe: (Anzeichen, [ähnliche])}; „a*3“: dieselbe Nummer mit drei Messarten."""
        kinds, fs = ("ir", "ec_cv", "nmr_fid", "epr"), []
        for s in stems:
            s, _x, n = s.partition("*")
            fs += [(f"{s}_{k}.x", k) for k in (kinds[:int(n)] if n else ("hrms_raw",))]
        p = plan(*fs)
        if known:
            p.link(known)
        return p, {g.name: (h.why, [x.name for x in h.to]) for g in p.groups if (h := p.hint(g))}
    for stems, want in ((("XQZ-123*3", "XQY-123"), ("XQY-123", "letter", "XQZ-123")), (("XQZ-123*3", "XZ-123"), ("XZ-123", "letter", "XQZ-123")),
                        (("XQZ-123*3", "XQZZ-123"), ("XQZZ-123", "letter", "XQZ-123")), (("XQZ-123*3", "QXZ-123"), ("QXZ-123", "letter", "XQZ-123")),
                        (("XQZ-103*3", "XQZ-1O3"), ("XQZ-1O3", "glyph", "XQZ-103")), (("XQZ-130*3", "XQZ-13O"), ("XQZ-13O", "glyph", "XQZ-130")),
                        (("XQZ-123*3", "XQZ-I23"), ("XQZ-I23", "glyph", "XQZ-123")), (("XQZ-123*3", "XQZ-l23"), ("XQZ-l23", "glyph", "XQZ-123")),
                        (("XQZ-123*3", "XQZ-132"), ("XQZ-132", "swap", "XQZ-123")), (("XQZ-123*3", "XQZ-1223"), ("XQZ-1223", "digit", "XQZ-123")),
                        (("XQZ-123*3", "XQZ-13"), ("XQZ-13", "digit", "XQZ-123")), (("XQZ-123*3", "XQZ-0123"), ("XQZ-0123", "zeros", "XQZ-123")),
                        (("XQZ-II-045*3", "XQZ-2-045"), ("XQZ-2-045", "roman", "XQZ-II-045")), (("XQZ-II-045*3", "XQZ-045"), ("XQZ-045", "book", "XQZ-II-045"))):
        p, h = like(*stems)
        assert h == {want[0]: (want[1], [want[2]])} and len(p.groups) == 2 and all(u.state == "use" for u in p.units), (stems, h, [g.name for g in p.groups])
    for stems in (("XQZ-123*3", "XQZ-124"), ("XQZ-123*3", "XQZ-173"), ("XQZ-123*2", "XQZ-123A", "XQZ-123B", "XQZ-123-F2"), ("XQZ-2-045*2", "XQZ-3-045"), ("XQZ-2-045*2", "XQZ-045", "XQZ-046"),
                  ("XQZ-123*2", "RST-123"), ("XQZ-123*3", "XQY-123", "XQY-200"), ("XQZ-123*3", "XQZ-131", "XQZ-132", "XQZ-133"), ("MC-123", "DI-45", "XQZ-I-12"), ("EXP-26-AB1234", "EXP-26-AB1235")):
        p, h = like(*stems)
        assert not h and len(p.groups) == len(stems), (stems, h, [g.name for g in p.groups])
    # Ohne Trennzeichen: eindeutig dieselbe Nummer; mit „XQI“ als weiterer Person nur ein Vorschlag
    p, h = like("XQ-II-045*3", "XQII045")
    assert [g.name for g in p.groups] == ["XQ-II-045"] and not h, h
    p, h = like("XQ-II-045*3", "XQII045", "XQI-300")
    assert len(p.groups) == 3 and h == {"XQII045": ("joined", ["XQ-II-045"])}, h
    # Zwei gleich gute: beide nennen, nichts anbieten; Zusage behält die vertippte Nummer, Absage kommt nicht wieder
    p, h = like("XQZ-II-045*2", "XQZ-III-045*2", "XQZ-045")
    g = next(x for x in p.groups if x.name == "XQZ-045")
    assert h["XQZ-045"][0] == "book" and len(h["XQZ-045"][1]) == 2
    p.answer(g, True)
    assert len(p.groups) == 3
    p, h = like("XQZ-123*3", "XQY-123", "XQZ-0123")
    a = {g.name: g for g in p.groups}
    p.answer(a["XQY-123"], True)
    assert a["XQZ-123"].shown() == ["XQY-123"] and len(p.groups) == 2
    p.answer(a["XQZ-0123"], False)
    p.rename(a["XQZ-123"].gid, "3a")
    p.move(p.of(a["XQZ-0123"].gid)[:1], a["XQZ-0123"].gid)
    assert not p.hints and len(p.groups) == 2, p.hints
    p, h = like("XQY-123", known=[K("C:/p/3a", "3a", ["XQZ-123"])])
    assert h == {"XQY-123": ("letter", ["3a"])} and p.groups[0].known is None
    p.answer(p.groups[0], True)
    assert p.groups[0].known is not None and p.groups[0].shown() == ["XQZ-123", "XQY-123"]
    report.append("Folder import: lab notebook numbers group the files, batches, fractions, other books and leading zeros stay apart, numbers survive renaming and merging: OK")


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
            "Electrochemistry (old)/K3/K3_electrolysis.mpt": "ec_ca", "EPR/K3 X-Band 298K.DSC": "epr", "DFT/K1_opt.out": "dft", "HPLC/K2_purity.txt": "chrom",
            "DFT/K3_tddft.out": "tddft"}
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


def execute(win, gen, log):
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
        "K3": lambda: (w.ov_tab.add_calc([str(r / "DFT/K3_tddft.out")]), w.uvkin_tab.load_files([str(r / "K3 stability.csv")]), w.nmr_tab.load_svg(str(r / "NMR/K3 13C.svg")), w.nmr_tab.load_svg(str(r / "NMR/K3_1H.svg")),
                       w.irms_tab.set_raman(str(r / "IR/K3_Raman.txt")), *(w.cv_tab.load_files([str(p)]) for p in sorted(r.glob("Unterordner*/*/*/*.DTA"))),
                       w.hcell_tab.load_files([str(r / "Electrochemistry (old)/K3/cell 1/K3_cycling.DTA")]),
                       w.hcell_tab.load_files([str(r / "Electrochemistry (old)/K3/K3_electrolysis.mpt")]),
                       w.hcell_tab.load_files([str(r / "Electrochemistry (old)/K3/K3_electrolysis_blank.mpt")]), w.epr_tab.load_exp([str(r / "EPR/K3 X-Band 298K.DSC")]))}
    for n, load in steps.items():
        assert w.new_compound_in_publication(n)
        FL._opened(w)
        load()
        FL._settle_tabs(w, {"K1": ("nmr", "dft", "irms", "cv"), "K2": ("compound", "hrms", "cv", "hplc"),
                            "K3": ("overlay", "uvkin", "nmr", "irms", "cv", "hcell", "epr")}[n])
        pump(0.3)
        w._flush_edits()
        w.save_project()
    w.close_project()
    return pub


def closed(w, p):
    """Während des Ladens: Eingaben gehen nur an die Seite des Imports, danach wieder überallhin (`_Gate`, am Fenster)."""
    from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
    from PySide6.QtGui import QAction, QKeyEvent, QKeySequence, QMouseEvent, QShortcutEvent
    from PySide6.QtWidgets import QApplication
    g, win, ran = p.runner.gate, w.windowHandle(), []

    def stopped(at):
        ev = QMouseEvent(QEvent.MouseButtonPress, QPointF(at), QPointF(at), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
        return g.eventFilter(win, ev)
    assert stopped(QPoint(2, 2)) and not stopped(p.b_close.mapTo(w, p.b_close.rect().center())), "Klick"
    tops = w.menuBar().actions()
    assert tops and not any(a.isEnabled() for a in tops), "Menueleiste"
    act, hits = next(a for a in w.findChildren(QAction) if a.shortcut() == QKeySequence(QKeySequence.New)), []
    act.triggered.disconnect()
    act.triggered.connect(lambda *_: hits.append(1))
    press = lambda: QApplication.sendEvent(act, QShortcutEvent(act.shortcut(), 0))      # noqa: E731
    press()
    assert not hits, "Tastenkuerzel"
    p.b_close.setFocus()
    key = QKeyEvent(QEvent.KeyPress, Qt.Key_Space, Qt.NoModifier, " ")
    assert w.focusWidget() is not p.b_close or not g.eventFilter(win, key), "Taste in der Seite"

    def after(*_):
        assert all(a.isEnabled() for a in tops)
        press()
        act.triggered.disconnect()
        act.triggered.connect(w.new_project)
        assert hits == [1], "Tastenkuerzel danach"
        ran.append(1)
    p.runner.finished.connect(after)
    return ran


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
            got = execute(w, gen(), log)
            assert isinstance(got[1], FL.Stop if how == "cancel" else OSError), (how, got)
            assert not any(d.iterdir()), (how, list(d.iterdir()))
            assert not w.project_dir and not w.__dict__.get("_folder_busy") and w.settings.value("recent_projects") == recent, how
        log, p = FL.Log(), plan_of(root)
        (to, ex) = execute(w, FL.create(w, p, log, place=d, name="Mai"), log)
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


def stopped(gen, when, how):
    """Denselben Ablauf an der Stelle `when(Texte)` abbrechen ("cancel") oder scheitern lassen ("disk")."""
    from elucida.app import folder_load as FL
    said, val = [], None
    try:
        while True:
            say = gen.send(val)
            said += [say.text] if say.text else []
            if say.text and when(said):
                gen.throw(FL.Stop() if how == "cancel" else OSError(28, "No space left on device"))
            val = yield say
    except StopIteration as ex:
        return ex.value


def into_project(b, root, report):
    """Ins vorhandene Projekt: gleicher Name oder gemerkte Nummer -> in die vorhandene Verbindung, umbenannt -> eine neue; Abbruch
    lässt Ordner und Projektdateien Byte für Byte, wie sie waren."""
    from elucida.app import folder_import as FI
    from elucida.app import folder_load as FL
    from elucida.app import project as PRJ
    from elucida.app import publication as PUB
    w = b.win
    state = lambda n: PRJ.load(b.pub / n)  # noqa: E731
    small = b.out / "Nachschub"
    _cv(small / "S3/S3 CV.DTA", seed=3)
    _cv(small / "XQZ-123_CV.DTA", seed=5)
    _cv(small / "N1/N1 CV.DTA", seed=4)
    shutil.copytree(b.out / "Ziel/Mai/K2", small / "K2")      # fertige Verbindung: kommt ganz mit, wird nicht neu gelesen
    w.open_publication(b.pub)
    was = digest(b.pub)
    own, curves = {k: v for k, v in was.items() if PRJ.WORK not in Path(k).parts}, len(state("S3")["cv"].get("entries") or state("S3")["cv"].get("files") or [])
    for how in ("cancel", "disk", None):
        p, log = FI.Plan(FI.read_all(small)), FL.Log()
        p.taken = {c.name.casefold() for c in PUB.sync(b.pub)[0]}
        assert p.rename(next(g.gid for g in p.groups if g.name == "XQZ-123"), "3a") == ()
        p.link(FL.compounds(b.pub))
        assert [(g.name, g.known is not None, p.renamed(g)) for g in p.groups] == [("N1", False, None), ("S3", True, None), ("3a", False, None)] and len(p.scan.compounds) == 1, p.groups
        gen, steps = FL.create(w, p, log, add=b.pub), []

        def late(said):                                       # mitten im Laden in die vorhandene Verbindung
            steps[:] = said
            return said[-1] == "S3 CV.DTA"
        with no_windows() as seen:
            to, ex = execute(w, stopped(gen, late, how) if how else gen, log)
        assert not seen, seen
        if how:
            assert steps[-1] == "S3 CV.DTA" and ex is not None, (steps, ex)
            now = {k: v for k, v in digest(b.pub).items() if PRJ.WORK not in Path(k).parts}
            assert now == own, (how, ex, [k for k in now.keys() | own.keys() if now.get(k) != own.get(k)])
            assert w.publication_dir and Path(w.publication_dir).resolve() == b.pub.resolve(), w.publication_dir
    assert ex is None and not log.bad, (ex, log.bad)
    got = {c.name for c in PUB.sync(b.pub)[0]}
    assert {"S3", "3a", "N1", "K2"} <= got and "S3_2" not in got and not any(x.name.startswith(FL.STAGE) for x in b.pub.iterdir()), got
    now = digest(b.pub)
    index = Path("S3", PRJ.PROJECT_FILE)
    assert all(now[k] == v for k, v in own.items() if k != PUB.PUB_FILE and Path(k) != index), "vorhandene Dateien verändert"
    cv = state("S3")["cv"]
    assert len(cv.get("entries") or cv.get("files")) == curves + 1 and state("3a")["compound"]["labbook"] == "XQZ-123" and not state("N1")["compound"].get("labbook"), cv
    # Später noch eine Datei mit derselben Nummer: sie gehört „3a“
    more = b.out / "Nachschub 2"
    _epr(more / "XQZ-123 EPR")
    p, log = FI.Plan(FI.read_all(more)), FL.Log()
    p.link(FL.compounds(b.pub))
    assert [(g.name, g.known is not None) for g in p.groups] == [("3a", True)], p.groups
    to, ex = execute(w, FL.create(w, p, log, add=b.pub), log)
    assert ex is None and not log.bad and state("3a")["epr"]["entries"] and state("3a")["compound"]["labbook"] == "XQZ-123", (ex, log.bad)
    # Vorhandene Auswertung bekommt eine neue Nummer dazu: Text im Feld und eigene Molmasse der Serie bleiben, Abbruch wie vorher
    assert w.open_project(b.pub / "S3", ask=False) is not False
    FL._opened(w)
    w.compound = {**w.compound, "labbook": "RST-9; siehe Ordner 4"}
    mw = (w.compound.get("mw") or 300.0) + 10.0                # bewusst anders als die Verbindung
    assert w.series
    for st in w.series.values():
        st["mw"] = mw
    w.save_project()
    w.close_project()
    w.open_publication(b.pub)
    was = {k: v for k, v in digest(b.pub).items() if PRJ.WORK not in Path(k).parts}
    eps = state("S3")["eps"]
    last = b.out / "Nachschub 3"
    _cv(last / "XQZ-700_CV.DTA", seed=8)
    for how in ("cancel", None):
        p, log = FI.Plan(FI.read_all(last)), FL.Log()
        p.link(FL.compounds(b.pub))
        p.merge(p.groups[0].gid, next(k for k in p.known if k.name == "S3"))
        gen = FL.create(w, p, log, add=b.pub)
        to, ex = execute(w, stopped(gen, lambda said: said[-1] == "XQZ-700_CV.DTA", how) if how else gen, log)
        if how:
            assert ex is not None and {k: v for k, v in digest(b.pub).items() if PRJ.WORK not in Path(k).parts} == was
    assert ex is None and not log.bad, (ex, log.bad)
    assert state("S3")["compound"]["labbook"] == "RST-9; siehe Ordner 4, XQZ-700", state("S3")["compound"]["labbook"]
    d = differences(state("S3")["eps"], eps)
    assert not d and all(x["mw"] == mw for x in state("S3")["eps"]["series"].values()), d[:6]
    report.append("Folder import into an open project: known names and lab notebook numbers go to their compound, renamed ones are new, cancel restores every file: OK")


def one_step(b, root, report):
    """Mehrere Dateien in die offene Verbindung: jede in ihren Tab, ein Schritt für Rückgängig; Abbruch = vorher."""
    from elucida.app import folder_import as FI
    from elucida.app import folder_load as FL
    w = b.win
    assert w.open_project(b.pub / "N1", ask=False) is not False
    FL._opened(w)
    pdir, r = Path(w.project_dir), Path(root)
    picks = [r / x for x in ("K1/UV-Vis/K1 Verdünnungsreihe THF.csv", "K1/Zyklovoltammetrie/K1 CV 200 mVs.DTA", "IR/K1.0", "IR/K3_Raman.txt", "EPR/K3 X-Band 298K.DSC",
                              "EPR/K3 X-Band 298K.DTA", "K2 Messungen/K2.cdxml", "NMR/K3_1H.svg", "DFT/K1_opt.out", "kaputt.cif")]
    for key in ("compound", "nmr", "irms", "cv", "epr", "dft"):       # Vorgaben kommen beim ersten Zeigen dazu, nicht erst jetzt
        getattr(w, w._tab_spec(key)[0])
    FL._settle_tabs(w, ("compound", "nmr", "irms", "cv", "epr", "dft"))
    pump(0.5)
    w._flush_edits()
    w.save_project()
    w.push_undo()                                             # erste Vorgaben der Tabs (bekannt: ohne eigenen Schritt entstanden)
    before, n, files = w._snap(), len(w._undo), files_of(pdir)
    for how in ("cancel", "disk", None):
        p, log = FI.Plan(FI.read_all(r, paths=picks), one="N1", full=FL.occupied(w)), FL.Log()
        assert p.counts() == {"use": 8, "bad": 1}, [(u.rel, u.state, u.why, u.note) for u in p.units]
        gen = FL.add_to_open(w, p.of(0, "use"), log)
        with no_windows() as seen:
            _v, ex = execute(w, stopped(gen, lambda said: len(said) == 6, how) if how else gen, log)
        assert not seen, seen
        pump(0.5)
        if how:
            assert ex is not None and not differences(json.loads(w._snap()), json.loads(before)), (how, differences(json.loads(w._snap()), json.loads(before))[:8])
            assert files_of(pdir) == files and len(w._undo) == n, \
                (how, set(files_of(pdir)) ^ set(files), len(w._undo), n, [differences(json.loads(x), json.loads(y))[:6] for x, y in zip(w._undo, w._undo[1:])])
    assert ex is None and not log.bad and len(log.loaded) == 8, (ex, log.bad)
    assert len(w._undo) == n + 1, (len(w._undo), n)
    after = json.loads(w._snap())
    w.undo()
    pump(0.6)
    d = differences(json.loads(w._snap()), json.loads(before))
    assert not d, d[:8]
    w.redo()
    pump(0.6)
    d = differences(json.loads(w._snap()), after)
    assert not d, d[:8]
    # Was es nur einmal gibt, wird nicht still ersetzt
    p = FI.Plan(FI.read_all(r, paths=[r / "K2 Messungen/K2.cdxml", r / "IR/K1.0"]), one="N1", full=FL.occupied(w))
    assert all(u.state == "off" and u.note[0] == "fi_full" for u in p.units), [(u.rel, u.note) for u in p.units]
    report.append("Several files into one compound: eight tabs filled, one undo and one redo step, cancel and a full disk restore state and files: OK")


# ------------------------------------------------------------------------------------------------- Oberfläche
def drop_on(w, paths):
    """Ablegen wie aus dem Explorer."""
    from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
    from PySide6.QtGui import QDropEvent
    m = QMimeData()
    m.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    w.dropEvent(QDropEvent(QPointF(5, 5), Qt.CopyAction, m, Qt.LeftButton, Qt.NoModifier))


def other_tab(b, root, report):
    """Ist „Weitere“ offen, gehören abgelegte PDF, SVG und PNG diesem Tab; sonst wie bisher."""
    from PIL import Image
    w = b.win
    assert w.open_project(b.pub / "N1", ask=False) is not False
    d = b.out / "Bilder"
    d.mkdir()
    Image.new("RGB", (80, 60), (40, 90, 160)).save(d / "a.png")
    (d / "b.pdf").write_bytes(_pdf_text("Fertige Abbildung"))
    shutil.copy(Path(root) / "NMR/K3_1H.svg", d / "c.svg")    # MNova-Export: auf „Weitere“ trotzdem eine Abbildung
    w.show_tab("other")
    was = [(w.compound or {}).get("structure"), len((w.nmr_state or {}).get("spectra") or []), [s.get("photo") for s in w.series.values()]]
    n = len(w.other_tab.st.get("files") or w.other_tab.st.get("entries") or [])
    drop_on(w, [d / "a.png", d / "b.pdf", d / "c.svg"])
    pump(0.3)
    assert not w.__dict__.get("_folder_job")
    now = len(w.other_tab.st.get("files") or w.other_tab.st.get("entries") or [])
    assert now == n + 3, (n, now)
    assert was == [(w.compound or {}).get("structure"), len((w.nmr_state or {}).get("spectra") or []), [s.get("photo") for s in w.series.values()]]
    w.show_tab("cv")
    drop_on(w, [d / "c.svg"])
    pump(0.3)
    assert len((w.nmr_state or {}).get("spectra") or []) == was[1] + 1, "auf einem anderen Tab wie bisher: NMR"
    assert len(w.other_tab.st.get("files") or w.other_tab.st.get("entries") or []) == now
    report.append("Dropping PDF, SVG and PNG while the tab Other is open adds them there, on other tabs nothing changed: OK")


def rules(b, root, report):
    """Wann Ablegen zuerst die Vorschau zeigt."""
    from elucida.app import folder_page as FP
    from elucida.app import project as PRJ
    w, r, keep = b.win, Path(root), PRJ.is_temporary
    PRJ.is_temporary = lambda p: False                        # der Testordner liegt selbst im Temp-Ordner
    cv = [r / "K1/Zyklovoltammetrie" / f"K1 CV {k} mVs.DTA" for k in (100, 200)]
    try:
        w.show_tab("cv")
        for files, want in (([cv[0]], False), (cv, False), ([cv[0], r / "IR/K1.0"], True), ([r], True), ([r / "K1/NMR/K1-1H"], False), ([r / "K1/NMR/K1-1H/10"], False),
                            ([b.pub], False), ([b.pub / "S3"], False), ([r / "kaputt.cif", r / "leer.csv"], False), ([cv[0], r / "Spektrum.csv"], True), ([], False)):
            assert FP.wants_preview(w, [str(p) for p in files]) is want, (files, want)
        PRJ.is_temporary = lambda p: True
        assert not FP.wants_preview(w, [str(r)]), "Temp-Ordner sofort laden"
    finally:
        PRJ.is_temporary = keep
    report.append("Dropping: preview only for mixed folders and files of several tabs, everything else loads directly as before: OK")


def look_alikes(root):
    """Erfundener Ordner mit Laborbuchnummern und Tippfehlern."""
    root = Path(root)
    for k, s in enumerate(("XQZ-123_CV 100", "XQZ-123_CV 200", "XQY-123_CV 50", "XQZ-II-045_CV 100", "XQZ-II-045_CV 200", "XQZ-2-045_CV", "XQZ-130_CV", "XQZ-131_CV")):
        _cv(root / f"{s}.DTA", seed=20 + k)
    _epr(root / "XQZ-123A_EPR")
    return root


def similar(b):
    """Vorschlag in der Zeile: ein Klick legt zusammen oder lässt getrennt, ohne Fenster; Anlegen geht auch ohne Antwort."""
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from elucida.app import folder_page as FP
    w = b.win
    p = FP.open_page(w, look_alikes(b.out / "Laborbuch"), target="new")
    pump(0.2)
    g = {x.name: x for x in p.plan.groups}
    assert {n for n, x in g.items() if p.hint(x)} == {"XQY-123", "XQZ-2-045"} and p.b_go.isEnabled(), [(n, p.hint(x)) for n, x in g.items()]

    def press(x, yes):
        ix = p.model.index(next(i for i, (_k, y) in enumerate(p.model.rows) if y is x))
        p.list.scrollTo(ix)
        box = next(q for q, y, _t in p.list.itemDelegate().actions(p.list, p.list.visualRect(ix), x) if y is yes)
        QTest.mouseClick(p.list.viewport(), Qt.LeftButton, Qt.NoModifier, box.center())
    with no_windows() as seen:
        press(g["XQY-123"], True)
        press(g["XQZ-2-045"], False)
    assert not seen and not p.plan.hints and g["XQZ-123"].shown() == ["XQY-123"] and g["XQZ-2-045"] in p.plan.groups and g["XQY-123"] not in p.plan.groups
    assert not any(k == "like" for k, _x in p.model.rows), "beantwortete Vorschläge verschwinden"
    assert "XQY-123" in p.head(g["XQZ-123"])[1]
    p.set_target("add")                                       # Auswahl „Zusammenlegen mit“ nennt auch die Verbindungen des Projekts
    i = next(i for i, (_k, y) in enumerate(p.model.rows) if y is g["XQZ-130"])
    p.list.setCurrentIndex(p.model.index(i))
    k = p.sel_merge.findText("S3")
    assert p.picked_group() is g["XQZ-130"] and k >= 0 and p.sel_merge.findText("XQZ-131") >= 0
    p.sel_merge.setCurrentIndex(k)
    p.sel_merge.activated.emit(k)
    s3 = next(x for x in p.plan.groups if x.name == "S3")
    assert s3.known is not None and s3.shown()[-1] == "XQZ-130" and "siehe Ordner 4" not in s3.shown() and g["XQZ-130"] not in p.plan.groups, p.plan.groups
    p.close_page()
    pump(0.1)


def page(b, root, report):
    from PySide6.QtCore import QItemSelectionModel, QPoint, Qt
    from PySide6.QtTest import QTest
    from elucida.app import folder_import as FI
    from elucida.app import folder_page as FP
    from elucida.app.i18n import T
    w = b.win
    w.close_project()
    w.open_publication(b.pub)
    w.resize(1200, 800)
    p = FP.open_page(w, root)
    pump(0.2)
    assert w.center.currentWidget() is p and p.target == "add" and w.width() == 1200, (p.target, w.width())
    p.set_target("new")
    lst, rows = p.list, lambda: p.model.rows

    def at(x):
        return next(i for i, (_k, y) in enumerate(rows()) if y is x)

    def click(x, dx=120, mod=Qt.NoModifier):
        ix = p.model.index(at(x))
        lst.scrollTo(ix)
        r_ = lst.visualRect(ix)
        QTest.mouseClick(lst.viewport(), Qt.LeftButton, mod, QPoint(r_.x() + dx, r_.center().y()))
    u, g = by_name(p.scan), {x.name: x for x in p.plan.groups}
    k1 = u["K1/Zyklovoltammetrie/K1 CV 100 mVs.DTA"]
    box = FP.W_BOX // 2
    click(k1, box)
    assert k1.state == "off" and u["2026-05-03/Messung 7.DTA"].state in ("ask", "off"), (k1.state, k1.note)
    click(k1, box)
    assert k1.state == "use"
    wrong, spec = u["K2 Messungen/K1_CV_falsch abgelegt.DTA"], u["Spektrum.csv"]
    click(wrong)
    assert p.picked_units() == [wrong] and not p.row_group.isHidden() and p.row_kind.isHidden() and p.row_use.isHidden()
    m = p.model.mimeData([])                                  # auf die Überschrift von K1 ziehen
    assert p.model.dropMimeData(m, Qt.MoveAction, -1, -1, p.model.index(at(g["K1"])))
    pump(0.05)
    assert wrong.gid == g["K1"].gid and wrong.state == "use"
    click(spec)
    p.sel_kind.picked.emit("uvkin")
    assert spec.kind == "uvkin" and spec.state == "ask"
    p.sel_group.picked.emit(FP.NEW)
    p.ed_new.setText("K1")
    p.b_new.click()
    assert not p.lbl_wrong.isHidden() and spec.gid is None
    p.ed_new.setText("K9")
    p.b_new.click()
    k9 = p.plan.group(spec.gid)
    assert k9.name == "K9" and spec.state == "use" and p.picked_units() == [spec]
    click(k9)
    assert p.picked_group() is k9 and p.ed_group.text() == "K9"
    p.ed_group.setText("K9 roh")
    p.ed_group.editingFinished.emit()
    assert k9.name == "K9 roh"
    p.sel_merge.picked.emit(g["K3"].gid)
    assert spec.gid == g["K3"].gid and k9 not in p.plan.groups
    click(k1)
    click(u["K1/Zyklovoltammetrie/K1 CV 200 mVs.DTA"], mod=Qt.ControlModifier)
    assert len(p.picked_units()) == 2
    QTest.keyClick(lst, Qt.Key_Space)
    assert k1.state == "off" and len(p.picked_units()) == 2
    QTest.keyClick(lst, Qt.Key_Space)
    for show in ("ask", "off", "bad", "all"):
        p.filter(show)
        assert show == "all" or all(x.state == show for k, x in rows() if k == "unit"), show
    click(g["K1"], 24)
    assert not any(x is k1 for _k, x in rows())
    click(g["K1"], 24)
    # Tabelle: lückenlose Spalten bei jeder Breite, der Ordner nur mit genug Platz; ganzer Satz im Tooltip; leere Filter fehlen
    for wide in (lst.viewport().width(), 1100):
        col = list(p.columns(wide).items())
        assert col[0][1][0] == FP.W_BOX and all(a[0] + a[1] == b_[0] for (_k, a), (_l, b_) in zip(col, col[1:])) and abs(sum(col[-1][1]) - wide) <= 2, (wide, col)
        assert ("folder" in dict(col)) == (wide >= FP.WIDE) and dict(col)["name"][1] > 150 and "hint" in dict(col), (wide, col)
    scan3 = u["2026-05-03/scan 3.DTA"]
    assert FP.remark(scan3) == T("fi_x_content") and FP.reason(scan3) in p.model.data(p.model.index(at(scan3)), Qt.ToolTipRole)
    assert not FP.remark(u["K1/Zyklovoltammetrie/K1 CV 200 mVs.DTA"])
    assert p.filters == [k for k in ("all", "ask", "off", "bad") if k == "all" or p.plan.counts()[k]], p.filters
    lst.verticalScrollBar().setValue(300)                     # Ändern weit unten: die Liste springt nicht
    p.set_use([k1], True)
    assert lst.verticalScrollBar().value() == 300
    # Ziel: ungültige Orte sperren den Knopf und nennen den Grund
    for name, place, why in (("", p.place, "fi_t_name"), ("X", str(root), "fi_t_inside"), ("X", str(b.out / "fehlt"), "fi_t_place"), ("Projekt", str(b.out), "fi_t_exists")):
        p.name, p.place = name, place
        p.sync_target()
        assert not p.b_go.isEnabled() and p.lbl_bad.text() and p.problem()[0] == why, (name, p.problem())
    p.close_page()
    similar(b)
    w.close_project()
    w.open_publication(b.pub)
    p = FP.open_page(w, root)
    pump(0.2)
    p.set_target("new")
    # Sprache wechseln: dieselbe Seite, derselbe Stand
    (b.out / "Neu").mkdir()
    p.name, p.place = "Sprache", str(b.out / "Neu")
    w.switch_lang("en")
    pump(0.2)
    q = w._folder_job
    assert q is not p and w.center.currentWidget() is q and q.plan is p.plan and q.name == "Sprache" and q.b_go.text() == T("fi_go_new") == "Create project"
    w.switch_lang("de")
    pump(0.2)
    p = w._folder_job
    # Design wechseln und die verworfene Projektseite in einer Pause neu bauen: die Vorschau bleibt vorn
    for mode in ("dark", "light"):
        w.switch_theme(mode)
        w.pub_page                                            # noqa: B018
        pump(0.1)
        p = w._folder_job
        assert w.center.currentWidget() is p and w.center.count() == 4 and p.name == "Sprache" and p.plan is q.plan, mode
    w.switch_theme("system")
    p = w._folder_job
    with no_windows() as seen:
        p.go()
    pump(0.3)
    assert not seen and Path(w.publication_dir) == b.out / "Neu/Sprache", (seen, w.publication_dir)
    if w.__dict__.get("_folder_job"):
        assert p.stack.currentIndex() == 2 and not p.log.bad, p.log.bad
        p.b_go.click()
    pump(0.2)
    assert not w.__dict__.get("_folder_job") and w.center.currentIndex() == 2 and w.center.count() == 3
    # Anderes geöffnet, während die Vorschau offen ist: sie schließt sich
    p = FP.open_page(w, root)
    w.open_publication(b.pub)
    pump(0.2)
    assert not w.__dict__.get("_folder_job") and w.center.count() == 3 and w.center.currentIndex() == 2
    report.append("Preview page: check boxes, selection, drag, rename, merge, split, filters, target, language and creating by mouse and keyboard: OK")
    # Viele Messungen
    s = FI.Scan(str(root), [FI.Unit([f"C:/x/M{k % 40}/M{k % 40}_{k}.DTA"], f"M{k % 40}/M{k % 40}_{k}.DTA", f"M{k % 40}_{k}.DTA", "ec_cv", (), ("fi_head", {}), stem=f"M{k % 40}_{k}",
                                    dirs=(f"M{k % 40}",)) for k in range(800)])
    p = FP.FolderPage(w, root, None, "new")
    p.scan = s
    p._make_plan()
    p.show_page()
    p._show(1)
    t0 = time.perf_counter()
    p.sync_all()
    p.list.viewport().repaint()
    dt = time.perf_counter() - t0
    assert len(p.plan.groups) == 40 and dt < 1.0, (len(p.plan.groups), dt)
    p.close_page()
    pump(0.1)
    report.append(f"Preview page with 800 measurements in 40 compounds: one change in {dt * 1000:.0f} ms: OK")


def in_background(b, root, report):
    """Wie im Programm mit Threads und Uhr: Abbrechen beim Lesen und beim Anlegen, danach ein voller Lauf."""
    from elucida.app import folder_page as FP
    from elucida.app import jobs as JOBS
    w, d, keep = b.win, b.out / "Hintergrund", JOBS.ON
    d.mkdir()

    def until(f, sec=90):
        t0 = time.time()
        while not f():
            assert time.time() - t0 < sec, "zu lange"
            pump(0.02)
    JOBS.ON = True
    try:
        w.go_home()
        p = FP.open_page(w, root)
        assert p.plan is None
        p.b_close.click()
        pump(0.5)
        assert not w.__dict__.get("_folder_job")
        with no_windows() as seen:
            for stop in (True, False):
                p = FP.open_page(w, root)
                until(lambda: p.plan is not None)
                p.name, p.place = "Lauf", str(d)
                p.sync_target()
                texts = []
                p.go()
                assert w._folder_busy and not w.close(), "Fenster schließt mitten im Anlegen"
                ran = closed(w, p)
                p.runner.said.connect(lambda t, _x: texts.append(t))
                if stop:
                    until(lambda: len(texts) > 6)
                    p.b_close.click()
                    until(lambda: p.runner is None)
                    assert not any(d.iterdir()) and p.stack.currentIndex() == 1 and w._folder_job is p, list(d.iterdir())
                    p.close_page()
                else:
                    until(lambda: p.runner is None, 200)
                assert ran == [1]
        assert not seen and p.result and not p.log.bad, (seen, p.log.bad)
        assert [x.name for x in d.iterdir()] == ["Lauf"]
        if w.__dict__.get("_folder_job"):
            p.leave()
        pump(0.3)
        assert not w._folder_busy and Path(w.publication_dir) == d / "Lauf"
    finally:
        JOBS.ON = keep
    report.append("Folder import in the background: cancel while reading and while creating, the window stays open until it is done: OK")


def run(section, report, out, pub=None):
    from elucida.app import jobs as JOBS  # noqa: F401
    b, root = None, None
    here = Path(out) / "v210_folder_logic"
    shutil.rmtree(here, ignore_errors=True)
    here.mkdir(parents=True)

    def bench():
        nonlocal b, root
        if b is None:
            b = Bench(Path(out) / "v210_folder", pub)
            root = messy(b.out / "Projekt Mai (roh)")
        return b
    try:
        with section:
            # v210 Ordner: Namen
            names(report)
        with section:
            # v210 Ordner: Laborbuchnummern
            numbers(report)
        with section:
            # v210 Ordner: erkennen und zuordnen
            recognise(here, report)
        with section:
            # v210 Ordner: neues Projekt
            create(bench(), root, report)
        with section:
            # v210 Ordner: in ein vorhandenes Projekt
            into_project(bench(), root, report)
        with section:
            # v210 Ordner: mehrere Dateien in eine Verbindung
            one_step(bench(), root, report)
        with section:
            # v210 Ordner: Tab „Weitere“
            other_tab(bench(), root, report)
        with section:
            # v210 Ordner: wann die Vorschau kommt
            rules(bench(), root, report)
        with section:
            # v210 Ordner: Seite
            page(bench(), root, report)
        with section:
            # v210 Ordner: im Hintergrund
            in_background(bench(), root, report)
    finally:
        if b is not None:
            b.close()
