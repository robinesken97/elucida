"""elucida/selftest_v202.py - Selbsttest-Gruppe „v202“: Speichern nach dem Bewegen der 3D-Ansichten, YAML mit numpy-Zahlen,
Satz und Größe der Word-SI (Kapitel, Verzeichnis, Seiten, Tabellen, Bilder), Hinweise der Kennzahlen.
Erfundene Daten, eigenes Fenster mit der neuen Oberfläche. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import gc
from pathlib import Path

import numpy as np

from elucida.selftest_exports import Bench, pump


def odd_values(o, at=""):
    """Stellen im Zustand, die keine gewöhnlichen Python-Werte sind -> [(Pfad, Typ)]."""
    if isinstance(o, dict):
        return [x for k, v in o.items() for x in odd_values(v, f"{at}.{k}")]
    if isinstance(o, (list, tuple)):
        return [x for i, v in enumerate(o) for x in odd_values(v, f"{at}[{i}]")]
    return [] if o is None or type(o) in (str, int, float, bool) else [(at, type(o).__name__)]


def yaml_numpy(report, out):
    import yaml
    from elucida.app import project as PRJ
    from elucida.core import yamlio
    plain = {"a": 1.25, "b": [1, 2.5, None, True], "c": {"d": "x: y", "e": []}, "f": "5 °C, ε"}
    same = plain["b"]
    plain["g"] = same                                        # gleiche Liste zweimal: Verweis wie bisher
    for kw in ({}, dict(allow_unicode=True, sort_keys=False), dict(sort_keys=True)):
        assert yamlio.dump(plain, **kw) == yaml.safe_dump(plain, **kw)
    data = {"zoom": np.float64(0.8573), "n": np.int64(3), "on": np.bool_(True), "f32": np.float32(0.5), "s": np.str_("a"),
            "m": np.arange(4.0).reshape(2, 2), "pan": (np.float64(1.5), 2.0)}
    back = yaml.safe_load(yamlio.dump(data))
    assert back == {"zoom": 0.8573, "n": 3, "on": True, "f32": 0.5, "s": "a", "m": [[0.0, 1.0], [2.0, 3.0]], "pan": [1.5, 2.0]}, back
    d = Path(out) / "v202_yaml"
    PRJ.write(d, {"epr": {"calc": {"zoom": np.float64(0.8573)}}})
    assert PRJ.load(d)["epr"]["calc"]["zoom"] == 0.8573
    report.append("Project file: numpy numbers and arrays are written as plain numbers, everything else unchanged: OK")


def move_views(bench, report):
    """Jede 3D-Ansicht drehen, verschieben, zoomen: Zustand bleibt einfach, Speichern gelingt."""
    import shiboken6
    from matplotlib.backend_bases import MouseEvent
    from elucida.tabs import xray as XRAY
    w, seen = bench.win, []
    assert w.open_project(bench.prj, ask=False, recent=False)

    def mice():
        return [o for o in gc.get_objects() if isinstance(o, XRAY.XrayMouse) and not o.dead
                and shiboken6.isValid(o.F.fig.canvas)]

    def move(mouse, name):
        c = mouse.F.fig.canvas
        x, y = mouse.F.ax.bbox.x0 + 6, mouse.F.ax.bbox.y0 + 6

        def ev(kind, dx=0, dy=0, **kw):
            c.callbacks.process(kind, MouseEvent(kind, c, x + dx, y + dy, **kw))
        for button in (1, 3):
            ev("button_press_event", button=button)
            for i in (1, 2, 3):
                ev("motion_notify_event", 15 * i, 8 * i, button=button)
            ev("button_release_event", 45, 24, button=button)
            pump(0.4)
        ev("scroll_event", 60, 60, step=2, button="up")
        pump(0.8)
        assert odd_values(w.get_state()) == [], (name, odd_values(w.get_state()))
        assert w.autosave(force=True) is True, name
        seen.append(name)
    for key, tab in (("xray", "xray_tab"), ("dft", "dft_tab"), ("epr", "epr_tab")):
        w.show_tab(key)
        pump(0.5)
        t = getattr(w, tab)
        pages = ("spin", "hfc") if key == "epr" else ("", *t.own_pages())
        done = set()
        for page in pages:
            (t.calc_pages.show_page if key == "epr" else t.go_page)(page)
            pump(0.6)
            for m in mice():
                c = m.F.fig.canvas
                if shiboken6.isValid(c) and c.isVisible() and id(c) not in done:
                    done.add(id(c))
                    move(m, f"{key}/{page or 'main'}")
    z = w.epr_tab.calc_pages.calc["zoom"]
    assert type(z) is float and z > 1.0, z
    need = {"xray/main", "dft/main", "dft/nics", "dft/acid", "dft/nbo", "epr/spin", "epr/hfc"}
    assert need <= set(seen), need - set(seen)
    report.append(f"3D views: rotate, move and zoom leave plain numbers, saving works ({len(seen)} views): OK")


def pictures(report, out):
    """Bilder der Word-Datei: Diagramme bleiben Vektor (gleiches Bild, kleiner), 3D-Bilder werden Rasterbilder in Druckgröße."""
    import io
    import re
    import matplotlib.pyplot as plt
    import pymupdf
    from PIL import Image, ImageChops
    from elucida.si import pack
    d = Path(out) / "v202_pack"
    d.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(1)

    def figure(name, draw):
        fig = plt.figure(figsize=(6.3, 4.0))
        draw(fig.add_subplot())
        for e in ("svg", "png"):
            fig.savefig(d / f"{name}.{e}", dpi=600)
        plt.close(fig)
        return (d / f"{name}.png").read_bytes(), (d / f"{name}.svg").read_bytes()

    def lines(ax):
        x = np.linspace(250, 850, 900)
        for k in range(60):
            ax.plot(x, np.exp(-((x - 400 - k) / 60) ** 2) + rng.normal(0, 0.004, x.size), lw=0.8)

    def faces(ax):
        from matplotlib.collections import PolyCollection
        c = rng.random((3000, 1, 2)) + rng.normal(0, 0.03, (3000, 12, 2))
        ax.add_collection(PolyCollection(c, facecolors=rng.random((3000, 3))))
    raw, vec = figure("lines", lines)
    got, ext, small = pack.picture(raw, vec, 16.0)
    assert ext == ".png" and small and len(small) < 0.55 * len(vec) and len(got) < 0.4 * len(raw), (ext, len(small or b""), len(vec), len(got), len(raw))

    def pic(s):
        px = pymupdf.open(stream=s, filetype="svg")[0].get_pixmap(dpi=150)
        return Image.frombytes("RGB", (px.width, px.height), px.samples).convert("L")
    diff = ImageChops.difference(pic(vec), pic(small)).histogram()
    assert sum(diff[64:]) < 0.002 * sum(diff), sum(diff[64:]) / sum(diff)
    raw, vec = figure("faces", faces)
    got, ext, small = pack.picture(raw, vec, 12.0)
    im = Image.open(io.BytesIO(got))
    assert small is None and abs(im.width - 12.0 / 2.54 * pack.DPI) < 3 and len(got) < len(raw), (ext, im.size)
    foreign = b'<svg xmlns="http://www.w3.org/2000/svg"><path d="M1.23456 2.34567 L3 4"/></svg>'
    assert pack.svg(foreign) == foreign
    assert pack.picture(b"no picture", None, 5.0)[0] == b"no picture"
    # Linienzug: gerundete Punkte, Fehler summieren sich nicht auf
    pts = np.cumsum(rng.normal(0, 1.7, (500, 2)), axis=0) + 300
    path = "M " + " L ".join(f"{a:.6f} {b:.6f}" for a, b in pts)
    short = re.sub(r"[\s\S]+", pack._path, path)
    num = [float(v) for v in re.findall(r"-?(?:\d+\.?\d*|\.\d+)", short)]
    end = np.array(num).reshape(-1, 2).sum(axis=0)
    assert short.count("l") == 1 and np.abs(end - pts[-1]).max() < 0.02, (short[:80], end, pts[-1])
    report.append("Word pictures: plots stay vector graphics at less than half the size, 3D pictures become print-size images: OK")


def flow_lines(xyz):
    """Koordinaten, wie `flow._xyz` sie ausrichtet: dieselben Zeichen, nur andere Lücken."""
    from elucida.si import flow
    got = [ln for b in flow._xyz(xyz) if b[0] == "mono" for ln in b[1]]
    assert [ln.split() for ln in got] == [ln.split() for ln in xyz] and len({len(ln) for ln in got}) == 1
    return got


def typeset(report, out):
    """Kapitel, Verzeichnis, Seiten und Tabellen der SI einer Verbindung aus erfundenen Blöcken."""
    import re
    import zipfile
    from PIL import Image
    from elucida.si import document as D, flow, lines as SI
    d = Path(out) / "v202_si"
    d.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (800, 550), "white").save(d / "a.png")
    pic = lambda cap, h=11.0: [("image", str(d / "a.png"), 16.0, h, None), ("figcap", cap)]                    # noqa: E731
    table = lambda n: [("tabcap", "Values of", "X1"), ("params", ["Bond", "Order"], [[f"C{i}", "1.00"] for i in range(n)])]   # noqa: E731
    blocks = flow.tag([("synthesis", "X1"), ("char", "Text. " * 60)], "syn") + [("pagebreak",)] + flow.tag(pic("NMR"), "nmr")
    blocks += flow.tag(pic("IR"), "irms") + flow.tag(pic("CV"), "cv") + flow.tag(pic("own"), "other", "My chapter")
    blocks += flow.tag(table(5), "irms") + [("gap",), ("heading", "Data processing and fitting")]
    blocks += flow.tag([("char", "Fit. " * 120)], part="+cv", role="methods") + flow.tag([("char", "Short.")], part="+irms", role="methods")
    blocks += flow.tag([("heading", "NMR Comparisons")] + pic("stack"), "nmr")
    xyz = [f"{e}  {i:.6f}  -{i}.500000  0.000000" for i, e in enumerate(["C"] * 20 + ["Cl"] * 3)]
    calc = [("heading", "X1_opt"), ("image", str(d / "a.png"), 7.0, 4.0, None), ("fields", ["Charge: 0", "Multiplicity: 1"]), ("text", "Method."),
            ("mono", xyz)]
    text = flow.tag([("text", "<b>Energies.</b> " + "Sum. " * 120)], role="methods")
    blocks += [("columns", 2)] + flow.tag(calc, "dft", topic=flow.STRUCTURES) + [("columns", 1)] + flow.tag(text + table(3), "dft", topic=flow.ENERGIES)
    blocks += flow.tag(pic("profile"), "dft", topic=flow.PROFILES)
    one = flow.single(blocks)
    parts = [str(b[1]) for b in one if b[0] == "part"]
    assert one[0] == ("toc",) and parts == ["1. Synthetic Procedures and Characterization Data", "2. NMR Spectra", "3. IR and Mass Spectra",
                                            "4. Cyclic Voltammetry", "5. Computational Section", "6. My chapter"], parts
    subs = [str(b[1]) for b in one if b[0] == "subsection"]
    assert subs == ["2.1 Individual Spectra", "2.2 NMR Comparisons", "5.1 Calculated Structures", "5.2 Energies", "5.3 Energy Profiles"], subs
    at = lambda t: next(i for i, b in enumerate(one) if len(b) > 1 and str(b[1]).startswith(t))                  # noqa: E731
    assert one[at("4. ") + 1][1].startswith("Fit.") and one[at("4. ") + 2] == ("newpage",), "Methodentext, neue Seite, Daten"
    assert one[at("3. ") + 1][1] == "Short." and one[at("3. ") + 2][0] == "image", "ein Satz bekommt keine eigene Seite"
    assert one[at("5. ") + 1][0] == "char" and one[at("5. ") + 2] == ("newpage",)
    assert not any(b[0] == "columns" for b in one) and [ln for b in one if b[0] == "mono" for ln in b[1]] == flow_lines(xyz)
    mine = [(b[0], D.Mark(b[1])) + tuple(b[2:]) if len(b) > 1 and isinstance(b[1], str) else b for b in blocks]
    for b, m in zip(blocks, mine):
        if len(b) > 1 and isinstance(b[1], str):
            m[1].part, m[1].role, m[1].topic, m[1].moved = getattr(b[1], "part", ""), getattr(b[1], "role", ""), getattr(b[1], "topic", ""), True
    kept = [str(b[1]) for b in flow.single(mine) if b[0] == "subsection"][2:]
    assert kept == subs[2:], kept                            # umgeordnet: Folge des Nutzers (hier dieselbe)
    assert [b[0] for b in one].index("params") < [str(b[1]) if len(b) > 1 else "" for b in one].index("CV"), "Tabelle beim Kapitel"
    assert not any(b[0] in ("pagebreak", "gap", "heading") for b in one if b[0] != "heading" or b[1] != "X1_opt") and ("toc",) not in flow.single(blocks, toc=False)
    own = flow.single(list(reversed(flow.tag(pic("NMR"), "nmr")[:1] + flow.tag([("figcap", "CV")], "cv"))), own_order=True)
    assert [str(b[1]) for b in own if b[0] == "part"] == ["1. Cyclic Voltammetry", "2. NMR Spectra"], own
    laid = flow.layout(one)
    toc = laid[0][1]
    assert [e[0] for e in toc if e[2] == 1] == parts and [e[1] for e in toc] == sorted(e[1] for e in toc), toc
    pics = [b for b in laid if b[0] == "image"]
    pics = [b for b in pics if b[2] != 7.0]
    assert len(pics) == 6 and all(SI.MIN_FIG_CM - 0.01 <= b[3] <= 11.0 and abs(b[2] / b[3] - 16 / 11) < 0.01 for b in pics), pics
    assert toc[0][1] == 2 and len({e[1] for e in toc if e[2] == 1}) == len(parts), toc         # Verzeichnis allein, jedes Kapitel auf neuer Seite
    y, grid = 0.0, False
    for b in laid:                                           # keine Seite ist überfüllt
        grid = b[0] in ("grid", "next") or grid and b[0] != "endgrid"
        if not grid:
            y = 0.0 if b[0] in ("pagebreak", "part") else y + (b[3] + 0.21 if b[0] == "image" else 1.4 + 0.56 * len(b[1]) if b[0] == "toc" else flow.height(b))
        assert y <= flow.BODY + 0.05, (b, y)
    SI.set_template("group", page_numbers=True)
    try:
        SI.write_docx(d / "x.docx", laid)
    finally:
        SI.set_template("group")
    with zipfile.ZipFile(d / "x.docx") as z:
        doc, foot = z.read("word/document.xml").decode(), z.read("word/footer1.xml").decode()
    assert foot.count('w:sz w:val="18"') >= 5 and ">S<" in foot and " PAGE " in foot
    assert "PAGEREF _Toc1" in doc and 'w:name="_Toc1"' in doc and "TOC \\o" not in doc and doc.count('w:val="Heading1"') == len(parts)
    assert 'w:jc w:val="both"' in doc and "<w:keepNext/>" in doc
    assert doc.count("<w:tc>") == doc.count("</w:tc>") and doc.count("<w:tbl>") == doc.count("</w:tbl>") and doc.count("<w:sectPr>") == 1
    seq = re.findall(r"<w:r><w:rPr>(.*?)</w:rPr>(<w:instrText[^>]*> SEQ |<w:t>\d+</w:t>)", doc)
    assert len(seq) > 6 and all("<w:b/>" in p for p, _ in seq), "Nummer der Bild- und Tabellentitel fett wie ihr Wort"
    spill = flow.layout([("part", "1. A"), ("char", "Word. " * 530), ("newpage",), *pic("next"), ("part", "2. B"), ("char", "Word. " * 300), ("newpage",), *pic("own")])
    kinds = [b[0] for b in spill]
    assert kinds[:4] == ["part", "char", "gap", "image"] and "pagebreak" in kinds[kinds.index("part", 1):], kinds      # Rest des Texts nie allein
    # lange, schmale Tabellen stehen nebeneinander, kein Wert geht verloren
    head, rows, w, _size, _after, gaps = SI.params_shape(["Bond", "Order"], [[f"C{i}", "1.00"] for i in range(41)])
    assert len(gaps) == 2 and len(rows) == 14 and sum(w) <= SI.TEXT_W and {r[c] for r in rows for c in (0, 3, 6)} - {""} == {f"C{i}" for i in range(41)}
    assert not SI.params_shape(["Bond", "Order"], [["C1", "1.00"]] * 5)[5]
    w, size = SI.table_widths(["A"] * 7, [["-729.51284600"] * 7])
    assert sum(w) <= SI.TEXT_W and min(w) >= 13 * 5 * size, (w, size)
    report.append("SI of a compound: chapters on new pages, methods text first, numbered subchapters, contents, calculations side by side: OK")
    return laid


def as_pdf(laid, report, out):
    """PDF aus denselben Blöcken wie die Word-Datei: Texte, Nummern, Seiten im Verzeichnis, Sprünge, Vektorbilder."""
    import re
    import matplotlib.pyplot as plt
    import pymupdf
    from elucida.si import lines as SI, pdf as PDF
    d = Path(out) / "v202_pdf"
    d.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(6.3, 4.3))
    fig.add_subplot().plot(range(50))
    fig.savefig(d / "p.svg")
    fig.savefig(d / "p.png")
    plt.close(fig)
    laid = [b[:4] + (str(d / "p.svg"),) if b[0] == "image" else b for b in laid]
    laid += [("char", "Invented &lt;tag&gt; &amp; CO<sub>2</sub>, 5 cm<sup>-1</sup>, <i>E</i> = 1.")]
    laid = [("toc", [(t, p + 7, lv) for t, p, lv in b[1]]) if b[0] == "toc" else b for b in laid]      # falsch geschätzt: das PDF berichtigt
    SI.set_template("group", page_numbers=True)
    try:
        PDF.write_pdf(d / "X1_SI.pdf", laid)
    finally:
        SI.set_template("group")
    with pymupdf.open(d / "X1_SI.pdf") as pdf:
        text = [re.sub(r"\s+", " ", p.get_text()) for p in pdf]
        whole, heads = " ".join(text), pdf.get_toc()
        assert [h[1] for h in heads] == [e[0] for e in laid[0][1]], heads
        for lv, t, p in heads:
            assert t in text[p - 1] and re.search(re.escape(t) + r"\W*S%d\b" % p, text[0]), (t, p, text[0])
        assert all(f"S{i}" in t[-6:] or f"S{i}" in t for i, t in enumerate(text, 1)) and len(pdf[0].get_links()) == len(heads)
        n = {k: sum(b[0] == k for b in laid) for k in ("figcap", "tabcap")}
        assert [f"Figure S{i}" in whole for i in range(1, n["figcap"] + 2)] == [True] * n["figcap"] + [False]
        assert [f"Table S{i}" in whole for i in range(1, n["tabcap"] + 2)] == [True] * n["tabcap"] + [False]
        assert "Invented <tag> & CO2, 5 cm" in whole and "C22" not in whole, whole[-300:]
        assert not any(p.get_images() for p in pdf) and any(p.get_drawings() for p in pdf), "Diagramm als Vektorbild"
        left = min(b[0] for b in pdf[1].get_text("blocks"))
        assert abs(left - 25 / 25.4 * 72) < 3 and abs(pdf[1].rect.width - 595) < 2, left          # A4, 2.5 cm Rand
        assert pdf.metadata["title"] == "X1 SI" and not (pdf.metadata["producer"] or pdf.metadata["creator"] or pdf.metadata["creationDate"])
    # nicht lesbares EMF: gemeldet, alles andere bleibt
    (d / "x.emf").write_bytes(b"none")
    missed = []
    PDF.write_pdf(d / "e.pdf", [("image", str(d / "x.emf"), 8.0, 4.0), ("figcap", "Kept.")], missed=missed)
    with pymupdf.open(d / "e.pdf") as pdf:
        assert missed == ["x.emf"] and "Figure S1: Kept." in pdf[0].get_text()
    report.append("SI as PDF: same text and numbers as Word, printed pages in the contents, links, bookmarks, vector plots, no program name: OK")


def choose_files(bench, report):
    """Auswahl Word/PDF gilt für Verbindung und Projekt; scheitert nur das PDF, bleibt die Word-Datei."""
    from elucida.si import pdf as PDF
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("export")
    pump(0.3)
    sel = w.export_tab.cmb_si_files
    keep = w.si_files()
    si = lambda e: Path(w.project_dir) / "SI" / f"{w.export_name()}_SI{e}"                                      # noqa: E731
    real = PDF.write_pdf
    try:
        sel.picked.emit("pdf")
        assert w.si_files() == "pdf" == sel.currentData()
        for e in (".docx", ".pdf"):
            si(e).unlink(missing_ok=True)
        w.export_si(["char"])
        assert si(".pdf").is_file() and not si(".docx").exists()
        w.set_si_files("both")
        assert sel.currentData() == "both"
        si(".pdf").unlink()

        def broken(*_a, **_k):
            raise RuntimeError("invented")
        PDF.write_pdf = broken
        w.export_si(["char"])
        assert si(".docx").is_file() and not si(".pdf").exists() and any("PDF" in x and "invented" in x for x in w.last_skips), w.last_skips
    finally:
        PDF.write_pdf = real
        w.set_si_files(keep)
    report.append("SI: Word, PDF or both; a failing PDF keeps the Word file and names the reason: OK")


def kpi_hints(bench, report):
    """Kennzahlen erklären sich: Hinweis beim Überfahren, Klick auf „Eingabedateien“ zeigt die Energietabelle."""
    from elucida.app.i18n import T
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("hcell")
    pump(0.5)
    assert all(len(k) > 3 and k[3] for k in w.hcell_tab.kpis()), w.hcell_tab.kpis()
    assert w.hcell_tab.q_rows.head.toolTip() == T("hcell_qtheo_tip")
    w.show_tab("dft")
    pump(0.5)
    t = w.dft_tab
    ks = t.kpis()
    i = next(i for i, k in enumerate(ks) if k[0] == T("dft_si_kpi_input"))
    assert ks[i][3] and any(x.toolTip() == ks[i][3] for x in t.kpi_box.labels), ks
    t.go_page("")
    pump(0.2)
    t.kpi_box.clicked.emit(i)
    pump(0.4)
    assert t.tbl_si.isVisible()
    report.append("Key figures: explanation on hover, input files lead to the energy table: OK")


def uv_only_calc(bench, report):
    """CASSCF-Rechnung mit Banden nur unter 300 nm (erfunden): Spektrum trotz Normierungsbereich 330-420 nm, richtige
    Methode in Name, SI-Unterschrift und Tabelle."""
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("overlay")
    pump(0.5)
    t = w.ov_tab
    d = "-" * 90 + "\n"
    rows = "".join(f"  0-1A  ->  {i}-1A    {e:.6f}   {e * 8065.544:.1f}   {1239.842 / e:.1f}   {f:.9f}   0.1  0.1  0.1  0.1\n"
                   for i, (e, f) in enumerate(((4.63, 0.015), (5.10, 0.0)), 1))
    p = Path(bench.out) / "made_up_CASSCF.out"
    p.write_text("ORCA-CASSCF\n\n" + d + "CASSCF UV, CD spectra and dipole moments\n" + d + "\n" + d
                 + "   ABSORPTION SPECTRUM VIA TRANSITION ELECTRIC DIPOLE MOMENTS\n" + d
                 + "   Transition      Energy     Energy  Wavelength fosc(D2)      D2       DX       DY       DZ\n"
                 + "                    (eV)      (cm-1)    (nm)                 (au**2)   (au)     (au)     (au)\n"
                 + d + rows + "\n", encoding="utf-8")
    keep = list(t.st["entries"])
    t.st["entries"].clear()
    t.add_calc([str(p)])
    pump(1.0)
    t.ensure_rendered()
    e = t.st["entries"][0]
    assert t.F is not None and len(t.F.curves) == 1, t._notes
    assert abs(float(np.max(t.F.curves[0]["y"])) - 1.0) < 1e-6
    assert any("268" in n for n in t._notes), t._notes
    assert e["label"] == "made_up_CASSCF (CASSCF)", e["label"]
    assert t.si_caption("X").startswith("Calculated (CASSCF) UV-Vis spectra of <b>X</b>. "), t.si_caption("X")
    blocks = t.si_table_blocks("X")
    assert blocks and blocks[0][1] == "CASSCF excitations of", blocks[:1]
    assert t.entry_sub(e)[0] == "CASSCF" and t.table.item(0, 3).text() == "CASSCF", (t.entry_sub(e), t.table.item(0, 3).text())
    meas = [x for x in keep if x["kind"] == "exp"]
    assert meas, "demo project without a measurement in the overlay"
    t.st["entries"][:0] = meas[:1]                           # mit Messung: ausgelassen, Hinweis bleibt
    t.fill_table()
    t.render()
    assert all(c["label"] != e["label"] for c in t.F.curves), "calculation normalized to another band next to a measurement"
    report.append("Overlay: a calculation outside the normalization range is drawn when there is no measurement; "
                  "CASSCF is named as such: OK")


def update_notice(bench, report, out):
    """Update-Meldung: Markdown formatiert (ohne Download-Tabelle), groß und veränderbar, „Aktualisieren“ als Vorgabe."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from elucida.app.i18n import T
    w = bench.win
    body = ("### Highlights\r\n- **Something new:** a made-up change that is long enough to wrap in the window.\r\n\r\n"
            "All changes: [CHANGELOG.md](https://example.invalid/CHANGELOG.md)\r\n\r\n## Download\r\n\r\n| a | b |\r\n")
    news = {"version": "99.0.0", "url": "https://example.invalid", "asset": "", "assets": [], "notes": body}
    got = {}

    def look():
        box = QApplication.activeModalWidget()
        pump(0.3)
        got.update(plain=box.view.toPlainText(), size=(box.width(), box.height()),
                   default=[b.text() for b in box.buttons() if b.isDefault()], buttons=[b.text() for b in box.buttons()])
        box.grab().save(str(Path(out) / "v204_update.png"))
        box.reject()
    begun = []
    w.updates.offer, w.updates.start = lambda _i: None, begun.append
    try:
        QTimer.singleShot(100, look)
        w.show_update(news, True)
    finally:
        del w.updates.offer, w.updates.start
    assert "Something new" in got["plain"] and "**" not in got["plain"] and "###" not in got["plain"], got["plain"]
    assert "](" not in got["plain"] and "Download" not in got["plain"], got["plain"]
    assert got["size"][0] >= 700 and got["size"][1] >= 420, got["size"]
    assert got["default"] == [T("upd_now")] and got["buttons"][-1] == T("upd_now") and not begun, got
    assert w.settings.value("update_skip", "") != "99.0.0"
    report.append("Update notice: release notes as formatted text in a larger window, Update is the default button: OK")


def font_cache(report, out):
    """Dauerhafter Schrift-Cache der gebauten App: gleicher Ordner beim nächsten Start, neu nach Schrift oder Version."""
    import os
    from elucida import mplcache
    root, fonts, env = Path(out) / "v204_mpl", Path(out) / "v204_fonts", {}
    fonts.mkdir(parents=True, exist_ok=True)
    (root / "1.0.0-old").mkdir(parents=True, exist_ok=True)
    a = mplcache.use(root, [fonts], env)
    assert a.is_dir() and env["MPLCONFIGDIR"] == str(a) and not (root / "1.0.0-old").exists()
    (a / "fontlist.json").write_text("{}")
    assert mplcache.use(root, [fonts], env) == a and (a / "fontlist.json").is_file()
    st = os.stat(fonts)
    os.utime(fonts, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000_000))
    b = mplcache.use(root, [fonts], env)
    assert b != a and not a.exists()
    blocked = Path(out) / "v204_file"
    blocked.write_text("x")
    env.clear()
    assert mplcache.use(blocked / "below", [fonts], env) is None and env == {}
    report.append("Font cache: kept between starts, rebuilt after a new version or font: OK")


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "v202", pub)
        return b
    try:
        with section:
            # v202: Projektdatei mit numpy-Zahlen
            yaml_numpy(report, out)
        with section:
            # v202: 3D-Ansichten bewegen und speichern
            move_views(bench(), report)
        with section:
            # v202: Bilder der Word-SI klein und scharf
            pictures(report, out)
        with section:
            # v202: Satz der Word-SI
            laid = typeset(report, out)
        with section:
            # v202: SI als PDF
            as_pdf(laid, report, out)
        with section:
            # v202: Auswahl Word oder PDF
            choose_files(bench(), report)
        with section:
            # v202: Hinweise der Kennzahlen
            kpi_hints(bench(), report)
        with section:
            # v202: Rechnung nur im UV
            uv_only_calc(bench(), report)
        with section:
            # v202: Update-Meldung
            update_notice(bench(), report, out)
        with section:
            # v202: Schrift-Cache
            font_cache(report, out)
    finally:
        if b is not None:
            b.close()