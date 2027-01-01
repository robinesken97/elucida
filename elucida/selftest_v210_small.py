"""elucida/selftest_v210_small.py - Selbsttest-Gruppe „v210s“: Reaktionsschema als ChemDraw-Objekt in Word und PowerPoint.
Erfundene Daten, eigenes Fenster mit der neuen Oberfläche. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

import zipfile
from pathlib import Path

from elucida.selftest_exports import Bench, pump, until

TLC = ('<tlcplate id="9001" BoundingBox="300 120 360 200" TopLeft="300 120" TopRight="360 120" BottomLeft="300 200" '
       'BottomRight="360 200" OriginFraction="0.1" SolventFrontFraction="0.1"><tlclane id="9002"><tlcspot id="9003" Rf="0.5"/>'
       '</tlclane></tlcplate></page>')


def _embedded(path, part):
    """CONTENTS des einzigen eingebetteten Objekts einer Office-Datei, sonst None."""
    import io

    import olefile
    with zipfile.ZipFile(path) as z:
        names = [n for n in z.namelist() if n.startswith(part + "/embeddings/")]
        if not names:
            return None
        assert len(names) == 1, names
        ole = olefile.OleFileIO(io.BytesIO(z.read(names[0])))
        assert ole.root.clsid == "41BA6D21-A02E-11CE-8FD9-0020AFD1F20C", ole.root.clsid
        return ole.openstream("CONTENTS").read()


def scheme_object(bench, report):
    from elucida.app import exporting as EXP
    from elucida.si import lines as SI
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("syn")
    t = w.syn_tab
    if t.drawing_editor is None or t.drawing_editor.view is None:
        report.append("Scheme as a ChemDraw object: no drawing editor here, skipped")
        return
    src = Path(t.st["scheme"]).read_text(encoding="utf-8")
    good, bad = bench.out / "fremd.cdxml", bench.out / "mit_dc.cdxml"
    good.write_text(src, encoding="utf-8", newline="")
    bad.write_text(src.replace("</page>", TLC), encoding="utf-8", newline="")
    for f, editable in ((good, True), (bad, False)):
        t.set_scheme(str(f))
        t = w.syn_tab
        p = Path(t.st["scheme"])
        assert until(lambda: t.drawing_editor.ready and t.drawing_editor.path == p.resolve(), 30), t.drawing_editor.status.text()
        before = {q.name: q.read_bytes() for q in p.parent.glob(p.stem + "*")}
        assert set(before) == {p.name}, sorted(before)          # nie im Zeicheneditor gespeichert, keine .cdx daneben
        work = bench.out / f.stem
        blocks = t.si_blocks(work)
        b = blocks[1]
        assert b[0] == ("ole" if editable else "image"), (f.name, b, t.drawing_editor.lossy)
        docx = work / "schema.docx"
        SI.write_docx(docx, blocks)
        data = _embedded(docx, "word")
        assert (data is not None and data.startswith(b"VjCD0100")) == editable, f.name
        if editable:
            assert b[6] and Path(b[6]).suffix == ".svg" and (docx.with_name("schema_structures") / "drawing_001.cdxml").read_bytes() == good.read_bytes()
        files = EXP.source(w).run(["pptx"], "all")
        deck = [x for x in files if x.suffix == ".pptx"]
        assert len(deck) == 1, files
        got = _embedded(deck[0], "ppt")
        assert got == data, (f.name, got and got[:8])            # in PowerPoint dieselbe Zeichnung wie in Word
        with zipfile.ZipFile(deck[0]) as z:
            xml = z.read("ppt/slides/slide1.xml").decode("utf-8")
            assert ("<p:oleObj " in xml) == editable and 'r:embed="rId2"' in xml and "svgBlip" in xml, xml[:900]
            assert ("oleObject1.bin" in z.read("ppt/slides/_rels/slide1.xml.rels").decode()) == editable
        assert {q.name: q.read_bytes() for q in p.parent.glob(p.stem + "*")} == before, "Datei des Nutzers angefasst"
    report.append("Scheme from a ChemDraw file without .cdx: editable object in Word and PowerPoint, picture when the editor would lose "
                  "something, the file itself untouched: OK")


def run(section, report, out, pub):
    """Aufruf am Ende von `selftest.selftest`. pub: Funktion (Fenster, Ordner) -> Projektordner."""
    b = None

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "v210s", pub)
        return b
    try:
        with section:
            # v210s: Reaktionsschema als ChemDraw-Objekt
            scheme_object(bench(), report)
    finally:
        if b is not None:
            b.close()
    pump(0.1)
