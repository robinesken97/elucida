"""elucida/selftest_presets.py - Selbsttest-Gruppe „presets“: Vorgaben der Verlage (si/presets.py), Prüfung der SI (si/checks.py)
und ihre Karten (app/si_cards.py).

Wichtigste Prüfungen: Export und SI im Bildstil lassen Zustand, Rückgängig-Verlauf, Fingerabdrücke und Projektdateien unverändert;
ohne Wahl entstehen pixelgleiche Bilder und dieselben Warnungen wie ohne dieses Modul.
"""
from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import publication as PUB
from elucida.app import si_cards as SC
from elucida.app import si_doc as SIDOC
from elucida.app.i18n import T
from elucida.selftest_removal import differs, pump, state_of
from elucida.selftest_si_doc import disk, norm, same, written
from elucida.si import checks as CHK
from elucida.si import document as D
from elucida.si import items as ITEMS
from elucida.si import lines as SI
from elucida.si import presets as PRE


class Settings(dict):
    """Einstellungen für die eigenen Presets, nur im Speicher."""

    def value(self, key, default=None):
        return self.get(key, default)

    def setValue(self, key, v):
        self[key] = v


# -- ohne Fenster ----------------------------------------------------------------------------------------------------------------------
def check_presets():
    for part in PRE.PARTS:
        ids = [p.id for p in PRE.BUILTIN[part]]
        assert len(set(ids)) == len(ids), ids
        for p in PRE.BUILTIN[part]:
            v = PRE.values(part, p)
            assert PRE.clean(part, json.loads(json.dumps(v))) == v and set(p.vals) <= set(PRE.KEYS[part]), p.id
            for k, x in p.vals.items():
                assert all(s in PRE.SOURCES for s in x.src.split(", ")) and x.must in ("must", "should", "said") \
                    and x.scope in ("main", "si", "both", "open"), (p.id, k)
                assert PRE.origin(part, v, k) == x and PRE.READ in PRE.source_tip(x) and "https://" in PRE.source_tip(x), (p.id, k)
                assert PRE.origin(part, {**v, k: "other"}, k) is None                # geändert = eigene Angabe
    names = " ".join(p.name for ps in PRE.BUILTIN.values() for p in ps)
    assert not any(n.split(" (")[0] in names for n in PRE.UNREAD), "nicht bestätigter Verlag mit Werten"
    assert not set(PRE.values("style", "angew")) & {"widths", "max_w", "font_min", "line_min"}, "unbestätigte Maße"
    # kaputte Angaben: der Wert fehlt, nichts wird geraten
    assert PRE.clean("style", {"id": "x", "name": "n", "max_w": "breit", "font_min": -1, "widths": [], "foo": 3}) == {"id": "x", "name": "n"}
    assert PRE.clean("rules", 7) is None and PRE.chosen({"rules": {"ea": 0.3}}, "rules")["ea"] == 0.3 and PRE.chosen(None, "rules") is None
    # eigene: anlegen, umbenennen, ändern, löschen; Kopien im Dokument bleiben
    s = Settings()
    p = PRE.add_own(s, "style", PRE.values("style", "acs"), "Mine")
    q = PRE.add_own(s, "style", PRE.values("style", "thieme"), "Mine")
    assert [x.name for x in PRE.own(s, "style")] == ["Mine", "Mine 2"] and p.id != q.id and not PRE.own(s, "form")
    doc = D.set_choice(D.default_project(), "style", PRE.values("style", p))
    assert PRE.rename_own(s, "style", q.id, "Mine") == "Mine 2" and PRE.rename_own(s, "style", q.id, " ") == "Mine 2"
    assert PRE.rename_own(s, "style", p.id, "Other") == "Other"
    PRE.change_own(s, "style", dict(PRE.values("style", p), line_min=0.7))
    now = PRE.find("style", p.id, PRE.own(s, "style"))
    assert now.name == "Other" and now.vals["line_min"].value == 0.7
    PRE.delete_own(s, "style", p.id)
    assert [x.id for x in PRE.own(s, "style")] == [q.id] and doc["style"]["name"] == "Mine" and doc["style"]["line_min"] == 0.5
    s["si_presets/style"] = "{kaputt"
    assert PRE.own(s, "style") == []


def check_limits():
    """Ohne Regel genau die bisherigen Grenzen; m/z statt ppm; nennt der Verlag keine Grenze, gilt die übliche Schwelle weiter;
    ausschalten kann sie nur der Nutzer."""
    from elucida.app.comparison import _ppm_bad
    from elucida.tabs.hrms import dev_ok
    old = lambda d: abs(float(f"{d:.1f}")) <= 5             # noqa: E731
    for d in (0, 4.96, -5.0, 5.03, 5.049, 5.051, 5.06, -7):
        assert dev_ok(d) == old(d) and PRE.hrms_ok(d) == old(d), d
    for d in (0.4, -0.4, 0.41, 0.39, 0.4 + 5e-10):
        assert PRE.ea_ok(d) == (abs(d) <= 0.4 + 1e-9), d
    f = {"C": "77.41", "H": "6.56", "N": "9.70"}
    a, b = SI.ea_check("C18H18N2O", "", f), SI.ea_check("C18H18N2O", "", f, None, PRE.values("rules", "joc"))
    assert a == b and [r[-1] for r in a] == [abs(r[5]) <= 0.4 + 1e-9 for r in a], a
    for pid in ("angew", "jacs", "acs"):
        assert SI.ea_check("C18H18N2O", "", f, None, PRE.values("rules", pid)) == a and PRE.usual(PRE.values("rules", pid), "ea"), pid
    for pid in ("jacs", "acs", "nature", "synthesis"):
        assert PRE.hrms_ok(5.06, rules=PRE.values("rules", pid)) is False and PRE.hrms_text(PRE.values("rules", pid)) == "5 ppm", pid
    off = dict(PRE.values("rules", "acs"), off=["ea"])
    assert PRE.clean("rules", off) == off and "off" not in PRE.clean("rules", dict(off, off=["ea", "x"]))
    assert [r[-1] for r in SI.ea_check("C18H18N2O", "", f, None, off)] == [None] * len(a) and SI.ea_line("C18H18N2O", "", f, None, off)[2] == []
    assert PRE.hrms_ok(5.06, rules=off) is False and PRE.hrms_ok(99, rules={"off": ["hrms"]}) is None and not PRE.usual(off, "ea")
    joc = PRE.values("rules", "joc")
    assert PRE.hrms_ok(10.0, 300.1030, 300.1000, joc) is True and PRE.hrms_ok(10.3, 300.1031, 300.1000, joc) is False
    assert PRE.hrms_ok(6.0, 1200.0072, 1200.0, joc) is False and PRE.hrms_text(joc, 1200.0) == "5 ppm" and PRE.usual(joc, "hrms", 1200.0)
    assert PRE.hrms_ok(5.06, rules=joc) is False and PRE.hrms_ok(4.9, rules=joc) is True      # Massen unbekannt: in ppm
    assert (PRE.hrms_text(), PRE.ea_text(), PRE.hrms_text(joc), PRE.hrms_text(PRE.values("rules", "acs"))) == ("5 ppm", "0.4 %", "0.003 m/z", "5 ppm")
    assert _ppm_bad("+5.1") and not _ppm_bad("−5.0") and not _ppm_bad("–") and not _ppm_bad("")
    assert _ppm_bad("+10.3", {"calc": "300.1000", "found": "300.1031"}, joc) and _ppm_bad("+10.3", {}, joc)


def check_sizes():
    acs, one = PRE.values("style", "acs"), dict(PRE.values("style", "acs"), width=84.7)
    assert PRE.size_cm(acs, 16, 11) == (16, 11) and PRE.size_cm(one, 16, 11) == (8.47, 5.82)
    assert PRE.size_cm(acs, 25, 18)[0] == 17.78 and PRE.size_cm(dict(acs, word=True), 25, 18)[0] == 16.0
    assert PRE.size_cm(acs, 9, 6)[0] == 8.47 and PRE.size_cm(acs, 10.2, 6)[0] == 10.58          # zwischen ein- und zweispaltig
    assert PRE.size_cm(acs, 10.6, 30)[1] == 23.28
    from elucida.core import uvvis as core
    for sid, lo, hi in (("nchem", 5, 7), ("elsevier", 7, None)):
        cfg = core.apply_text_format(core.apply_export_size(core.deep_merge(core.DEFAULTS, {}), 8.8, 6.6), {})
        PRE.fit_cfg(cfg, PRE.values("style", sid))
        pts = [core.axis_title_size(cfg), core.tick_size(cfg), core.legend_size(cfg), cfg["labels"]["font_size"], cfg["inset"]["font_size"],
               cfg["inset"]["table_font_size"], *core.inset_sizes(cfg)[:4]]
        assert min(pts) >= lo and (hi is None or max(pts) <= hi), (sid, pts)
    cfg = core.apply_text_format(core.apply_export_size(core.deep_merge(core.DEFAULTS, {}), 16, 11), {})
    before = copy.deepcopy(cfg)
    got = PRE.fit_cfg(cfg, acs)
    assert 4.5 <= got.pop("struct_pt") < before["font_size"] and got == before, "Größen in den Grenzen bleiben"
    # nur Verkleinertes: Schrift vorher so groß, dass sie danach passt
    cfg = core.apply_text_format(core.apply_export_size(core.deep_merge(core.DEFAULTS, {}), 16, 11), {"label_pt": 6.0})
    PRE.scaled_cfg(cfg, dict(one, word=False), 16, 11)
    k = PRE.scale_of(one, 16, 11)
    assert abs(k - 8.47 / 16) < 1e-9 and cfg["labels"]["font_size"] * k >= 4.4999 and "struct_pt" not in cfg and cfg["dpi"] * 1 >= 1200 * k, cfg["labels"]
    bl = [("image", "a.png", 16.0, 8.0, None), ("figcap", "x"), ("image", "b.png", 6.0, 4.0, None)]
    assert PRE.fit_blocks(bl, one) == [("image", "a.png", 16.0 * k, 8.0 * k, None), bl[1], bl[2]] and PRE.fit_blocks(None, one) is None
    assert PRE.active() is None
    with PRE.drawing(None):
        assert PRE.active() is None
    with PRE.drawing(acs, word=True):
        assert PRE.active()["word"] and not PRE.more_formats(PRE.active())
        with PRE.drawing(acs):
            assert PRE.more_formats(PRE.active()) == ["tif"]
        assert PRE.active()["word"]
    assert PRE.active() is None


def check_document():
    its = [ITEMS.Item(r, "figure", "Title " + r, "figs", "cv", paged=True,
                      blocks=[("image", r + ".png", w, h, None), ("figcap", cap)]) for r, w, h, cap in
           (("cv:main", 16.0, 11.0, "Caption"), ("sec:main", 9.5, 7.0, " <b></b>"))]
    doc = D.default_single(its)
    for part, pid in (("style", "acs"), ("form", "nature"), ("rules", "ol")):
        doc = D.set_choice(doc, part, PRE.values(part, pid))
    kept = {k: doc[k] for k in PRE.PARTS}
    moved = D.set_node(D.move(doc, its, "sec:main", "figs", 0), its, "cv:main", width=9)
    text, tid = D.add_text(moved, its, "figs", 0, "See Figure S2, Figure S7 and Figure 9 of the article.")
    assert {k: text[k] for k in PRE.PARTS} == kept and {k: D.opened(text, its)[k] for k in PRE.PARTS} == kept, "Wahl geht verloren"
    gone = D.set_choice(doc, "style", None)
    assert "style" not in gone and gone["form"] == kept["form"] and doc["style"] == kept["style"]
    # Prüfung: Nummern, leere Unterschrift, fehlendes Element, Breite; fremde Bilder ohne Maße nicht prüfbar
    out, rep = D.compile_single(text, its)
    assert rep.count == (2, 0) and [f["caption"] for f in rep.facts["sec:main"]] == [" <b></b>"], rep
    lines = CHK.check(text, D.resolve(text, its), rep)
    by = {}
    for x in lines:
        by.setdefault((x.key, x.status), []).append(x)
    assert [x.ref for x in by["refs", "bad"]] == [tid] and "S7" in by["refs", "bad"][0].title, lines
    assert [x.ref for x in by["caption", "bad"]] == ["sec:main"] and by["caption", "bad"][0].tab == "sec", lines
    assert [x.ref for x in by["width", "bad"]] == ["cv:main", "sec:main"] or len(by["width", "bad"]) == 2, lines        # 90 und 95 mm
    assert by["font", "open"] and by["line", "open"] and ("missing", "ok") in by and by["height", "ok"], lines
    assert "must" == by["width", "bad"][0].must and "https://" in by["width", "bad"][0].tip, by["width", "bad"]
    miss = CHK.check(text, D.resolve(text, its[:1]), None)
    assert [x.ref for x in miss if x.key == "missing"] == ["sec:main"] and all(x.status == "open" for x in miss if x.key != "missing"), miss
    plain = CHK.check(D.default_single(its), D.resolve(D.default_single(its), its), rep)
    assert {x.key for x in plain} == {"missing", "caption", "refs"}, "ohne Wahl keine Verlagsprüfung"
    pre = D.rename_entry(D.set_choice(D.default_project(), "rules", PRE.values("rules", "joc")), "a", "b")
    assert pre["rules"]["ea"] == 0.4
    # Messwerte: Org. Lett. HRMS oder EA; ohne EA kein Mangel; keine Grenze = nicht prüfbar
    ea = SI.ea_check("C18H18N2O", "", {"C": "76.41"})
    bad_ms, good_ms = {"calc": 300.1, "found": 300.105, "dev": 16.7}, {"calc": 300.1, "found": 300.1003, "dev": 1.0}
    state = lambda pid, **kw: {x.key: x.status for x in CHK._data(PRE.values("rules", pid), {"name": "X", "hrms": None, "ea": None, **kw})}  # noqa: E731
    assert state("ol", hrms=bad_ms, ea=ea) == {"hrms": "bad", "ea": "bad"} and state("ol", hrms=good_ms, ea=ea) == {"hrms": "ok", "ea": "ok"}
    assert state("ol") == {} and state("joc", hrms=good_ms) == {"hrms": "ok"} and state("joc", hrms={}) == {"hrms": "open"}
    assert state("angew", hrms=bad_ms, ea=ea) == {"hrms": "bad", "ea": "bad"} and state("jacs", hrms=bad_ms) == {"hrms": "bad"}
    for pid, art in (("jacs", "hrms"), ("angew", "ea"), ("nature", "hrms")):
        x = next(x for x in CHK._data(PRE.values("rules", pid), {"hrms": bad_ms, "ea": ea}) if x.key == art)
        assert (x.status, x.source, x.must) == ("bad", T("pre_usual"), ""), x
    x = CHK._data({"id": "", "name": "", "off": ["ea"]}, {"hrms": None, "ea": ea})[0]
    assert (x.status, x.detail) == ("open", T("sic_off")), x


def check_page():
    """Verkleinert die Seite eine Abbildung, wird sie so gezeichnet, dass das Gedruckte passt."""
    acs = PRE.values("style", "acs")
    facts = {"sec:main": [dict(drawn=True, k=0.8, line=0.4, font=6.0)], "cv:main": [dict(drawn=True, k=0.8, line=0.5, font=4.5)],
             "S3|epr:spectra": [dict(drawn=True, k=0.9, line=0.6, font=4.4)], "nmr:x": [dict(drawn=True, k=1.0, line=0.1)]}
    need = PRE.page_need(facts, acs)
    assert need == {"sec": 0.8, "epr": 0.9}, need
    got = PRE.for_tab(dict(acs, page=need), "sec")
    assert got["line_min"] == 0.5 / 0.8 and got["font_min"] == 4.5 / 0.8 and PRE.for_tab(dict(acs, page=need), "cv")["line_min"] == 0.5
    assert PRE.for_tab(None, "cv") is None and PRE.for_tab(acs, "cv") is acs


def check_scaling(out):
    """Fertige Dateien verkleinern: Vektor bleibt Vektor, dieselben Pixel; Schrift einer Struktur aus ihrer Zeichnung."""
    import pymupdf
    from matplotlib.figure import Figure
    from PIL import Image
    from elucida.app.exporting import size_cm
    from elucida.core import images as IMG
    fig = Figure(figsize=(4, 3))
    fig.add_subplot().plot([0, 1], [0, 1])
    kw = dict(dpi=300, facecolor="white")
    fs = [out / f"scale.{e}" for e in ("svg", "pdf", "png", "tif")]
    for f in fs:
        IMG.save_paths(fig, f, **kw)
    with Image.open(fs[2]) as im:
        px = im.size
    for f in fs:
        IMG.scale_file(f, 0.5)
    with pymupdf.open(str(fs[1])) as d:
        assert abs(d[0].rect.width - 144) < 0.5 and d[0].get_drawings(), d[0].rect
    for f in (fs[0], fs[2], fs[3]):
        assert abs(size_cm(f)[0] - 5.08) < 0.03, (f.name, size_cm(f))
    with Image.open(fs[2]) as a, Image.open(fs[3]) as b:
        assert a.size == px == b.size and b.mode == "RGB" and b.info["compression"] == "tiff_lzw"
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="100pt" height="40pt" viewBox="0 0 100 40"><line x1="5" y1="20" x2="95" y2="20" ' \
          'stroke="black"/><text x="40" y="15" font-size="10" font-family="Arial">NN</text><text x="60" y="15" font-size="7" font-family="Arial">2</text></svg>'
    (out / "struct.svg").write_text(svg, encoding="utf-8")
    a = IMG.load_structure(out / "struct.svg")
    frac = IMG.structure_font(a)
    assert abs(frac * (a["clip"][2] - a["clip"][0]) - 10) < 0.2 and IMG.structure_font({"pdf": None}) is None, frac
    t = IMG.text_sizes(out / "struct.svg")
    assert abs(t["font_max"] - 10) < 0.2 and abs(t["w"] - 100 / 72 * 2.54) < 0.05, t


# -- im Fenster ----------------------------------------------------------------------------------------------------------------------------
def prints(w):
    """Fingerabdrücke aller Tabs, wie die Vergleiche sie bilden."""
    from elucida.app import comparison as CMP
    s = w.get_state()
    return {k: CMP.fingerprint(CMP.fp_part(s, k), w.project_dir, k) for k in s if isinstance(s[k], dict)}


def export_tabs(w, keys, kinds=("png", "svg")):
    """„Exportieren › Alles“ je Tab -> {Name: Inhalt} der Bilder."""
    from elucida.app import exporting as EXP
    out = {}
    for k in keys:
        for f in EXP.for_key(w, k).run(list(kinds), "all"):
            out[f.name] = f
    return out


def pixels(files):
    from PIL import Image
    out = {}
    for n, f in files.items():
        if f.suffix == ".png":
            with Image.open(f) as im:
                out[n] = (im.size, im.convert("RGBA").tobytes())
        elif f.suffix == ".svg":
            out[n] = f.stat().st_size
    return out


def check_layer(w, d, report):
    """SI und Export mit Bildstil: Bilder im Stil, alles andere wie vorher; danach ohne Wahl wieder genau die alten Bilder."""
    from PIL import Image
    w.open_project(d)
    pump(0.5)
    curves = [k for k in ("irms", "hrms", "eps", "cv", "sec", "epr", "fluo", "overlay", "uvkin", "hcell") if k in w.export_keys()]
    keys = [k for k in ("hrms", "eps", "cv", "hcell", "xray") if k in w.export_keys()]      # auch einzeln exportiert; die SI zeichnet alle
    export_tabs(w, keys)                                   # baut die Tabs, ergänzt einmal ihre Vorgaben (bekannt, notiz sidok)
    with written() as got:
        w.export_si_dialog()
        w.push_undo()
        w.autosave(force=True)
        w.export_si_dialog()
        plain, skips, files0 = got[-1], list(w.last_skips), pixels(export_tabs(w, keys))
        same(got[0], plain, "zweiter Export ohne Wahl")
        assert "_si_report" not in w.__dict__ or w._si_report.style is None
        SIDOC.choose(w, "style", dict(PRE.values("style", "acs"), width=84.7))
        w.autosave(force=True)
        before = (state_of(w), len(w._undo), prints(w), disk(d))
        w.export_si_dialog()
        styled, rep, skipped = got[-1], w._si_report, list(w.last_skips)
        files = export_tabs(w, keys)
        after = (state_of(w), len(w._undo), prints(w), disk(d))
        assert before[0] == after[0], differs(before[0], after[0])[:8]
        assert before[1:3] == after[1:3] and before[3] == after[3], "Export im Bildstil hat etwas verändert"
        w.autosave(force=True)
        assert disk(d) == before[3], "Projektdatei nach dem Export"
        # Bilder: Breite, Schrift, Linien, Auflösung, TIFF
        figs = {r: f for r, fs in rep.facts.items() for f in fs if f.get("drawn")}
        mine = {r: f for r, f in figs.items() if ITEMS.tab_of(r) in curves and r.endswith((":main", ":spectra")) or r.startswith("eps:")}
        # (gedruckte Größe aus ganzen Pixeln des Bilds: die dritte Stelle weicht ab)
        assert len(mine) >= len(curves) and all(abs(f["w"] - 8.47) < 0.02 for f in mine.values()), {r: f["w"] for r, f in mine.items()}
        assert all(f["line"] >= 0.499 for f in mine.values()), {r: f["line"] for r, f in mine.items()}
        for r in {"fluo:decay", "fluo:qy", "hcell:el"} & set(rep.facts):      # Bilder der Ergebnisseiten: derselbe Stil, geprüft
            f = figs.get(r) or {}
            assert abs(f.get("w", 0) - 8.47) < 0.02 and f["line"] >= 0.499 and f["font"] >= 4.499, (r, f)
        assert {"fluo:qy", "hcell:el"} <= set(rep.facts), sorted(rep.facts)
        flow = lambda bl: [b[0] for b in bl if b[0] not in ("pagebreak", "gap")]        # noqa: E731  (schmalere Bilder: andere Umbrüche)
        assert flow(styled) == flow(plain) != [] and styled != plain
        wide = {r: f["w"] for r, fs in rep.facts.items() for f in fs if f["w"] > 8.5 and r != "syn:text"}
        SIDOC.choose(w, "style", PRE.values("style", "acs"))      # volle Breite: die Seite verkleinert, das Gedruckte passt trotzdem
        full = SIDOC.measure(w)
        shrunk = [r for r, fs in full.facts.items() for f in fs if r in mine and f.get("k", 1) < 0.99]
        low = {r: (f["line"], f["font"]) for r, fs in full.facts.items() for f in fs if r in mine
               and (round(float(f["line"]), 2) < 0.5 or round(float(f["font"]), 1) < 4.5)}
        assert shrunk and not low, (shrunk, low)
        SIDOC.choose(w, "style", dict(PRE.values("style", "acs"), width=84.7))
        assert not wide, wide                              # auch Moleküle, NMR, Energieprofil, NTO, eingefügte Bilder
        assert sum(bool(f.get("drawn")) for fs in rep.facts.values() for f in fs) >= 0.7 * sum(map(len, rep.facts.values())), rep.facts
        for r, f in figs.items():                          # Struktur im Bild: Atomsymbole nicht kleiner als erlaubt
            assert not f.get("struct") or round(float(f["struct"]), 1) >= 4.5, (r, f["struct"])
        assert any(f.get("struct") for f in figs.values())
        tif = [f for f in d.glob("figures/*.tif")]
        assert len(tif) >= len(keys), tif
        for f in tif:
            with Image.open(f) as im:
                assert im.mode == "RGB" and im.info["compression"] == "tiff_lzw" and round(im.info["dpi"][0]) >= 600, (f.name, im.info)
                assert im.width / im.info["dpi"][0] * 2.54 < 8.5, (f.name, im.size)
        with Image.open(d / "figures" / "S3_CV.tif") as im:
            assert round(im.info["dpi"][0]) == 1200, im.info
        assert set(files) >= set(files0)
        lines = CHK.check(SIDOC.current(w), SIDOC.rows(w), rep, SIDOC.facts(w))
        eps = next(f for r, f in mine.items() if r.startswith("eps:"))
        assert round(float(eps["font"]), 1) >= 4.5 and any(T("pre_table_off") in x for x in skipped), (eps, skipped)
        assert not [x for x in lines if x.key in ("width", "line", "font") and x.status == "bad" and x.ref in mine], [x for x in lines if x.status == "bad"]
        # Wahl zurücknehmen: Blöcke, Bilder und Warnungen wie zuvor
        SIDOC.choose(w, "style", None)
        w.export_si_dialog()
        same(plain, got[-1], "ohne Wahl")
        assert w.last_skips == skips, (skips, w.last_skips)
        files1 = pixels(export_tabs(w, keys))
        assert files1 == files0, ("ohne Wahl andere Bilder", [k for k in {**files0, **files1} if files0.get(k) != files1.get(k)])
    report.append(f"Figure style for SI and export: state, undo, fingerprints and project files unchanged ({len(mine)} figures at 84.7 mm, "
                  f"{len(tif)} TIFF), without a choice the same pixels and warnings: OK")


def fresh(w):
    """Ohne Dokument beginnen, auch wenn ein früherer Abschnitt scheiterte."""
    if w.export_state.pop(SIDOC.KEY, None) is not None:
        SIDOC.rules_changed(w)
    w.__dict__.pop("_si_report", None)
    w.push_undo()


def check_rules(w):
    """Datenregeln wirken auf HRMS und EA im Tab, nur auf das Urteil; Rückgängig nimmt sie zurück."""
    fresh(w)
    w.show_tab("hrms")
    pump(0.4)
    w.show_tab("irms")
    pump(0.4)
    def read():
        for key in ("hrms", "irms"):                       # nach Rückgängig neu gebaut; das Testfenster ist verborgen, deshalb
            w.show_tab(key)                                # zeichnet kein showEvent
            pump(0.2)
            getattr(w, key + "_tab").ensure_rendered()
        return _read()
    def ms():
        """Status der HRMS-Tabelle; nach einem Neuaufbau erst, wenn der Tab gezeichnet ist."""
        for _ in range(50):
            w.hrms_tab.ensure_rendered()
            it = w.hrms_tab.tbl_ms.item(0, 4)
            if it is not None:
                return it.text()
            pump(0.1)
        h = w.hrms_tab
        raise AssertionError((h._ms_vals, h.st.get("found"), h.st.get("ms_file"), h.st.get("ms_raw"), h.formula(), h.lbl_ms_warn.text(),
                              h.lbl_ms_info.text(), h.tbl_ms.rowCount(), h.tbl_ms.columnCount(), h.isVisible(), h.F is None))
    _read = lambda: (ms(), w.irms_tab.tbl_ea.item(0, 4).text() if w.irms_tab.tbl_ea.rowCount() else "",   # noqa: E731
                    w.hrms_tab._ms_line[0], w.irms_tab._ea_line[0])
    was, n = read(), len(w._undo)
    assert was[0].endswith("5 ppm") and SIDOC.facts(w)["hrms"]["found"], was
    SIDOC.choose(w, "rules", PRE.values("rules", "joc"))
    now = _read()                                          # auch der verborgene Tab gleich
    assert now[0].endswith("0.003 m/z") and now[2:] == was[2:] and len(w._undo) == n + 1, (was, now, len(w._undo) - n)
    SIDOC.choose(w, "rules", PRE.values("rules", "acs"))
    pump(0.3)
    assert read() == was, "Verlag ohne Grenze: übliche Schwelle gilt weiter"
    SIDOC.choose(w, "rules", dict(PRE.values("rules", "acs"), off=["hrms", "ea"]))
    assert read()[:2] == (T("pre_no_limit"), T("pre_no_limit")), read()
    w.undo()
    pump(0.4)
    w.undo()
    pump(0.4)
    assert read()[0].endswith("0.003 m/z"), read()
    w.undo()
    pump(0.4)
    assert read() == was and SIDOC.chosen(w, "rules") is None, (read(), was)


class Stage(QWidget):
    """Kleines Testfenster: die vier Karten nebeneinander, wie eine Seite sie zeigt."""

    def __init__(self, access):
        super().__init__()
        self.cards, self.topics = [], SC.cards(access)
        self.setObjectName("stage")
        from PySide6.QtWidgets import QHBoxLayout
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 16, 16, 16)
        h.setSpacing(16)
        for t in self.topics.values():
            box = QVBoxLayout()
            c = P.Card("")
            c.add(t)
            c.show_topic(t)
            box.addWidget(c)
            box.addStretch(1)
            h.addLayout(box)
            self.cards.append(c)
        from elucida.app import style as STYLE
        self.setAttribute(Qt.WA_StyledBackground)
        self.setStyleSheet(f"QWidget#stage {{ background: {STYLE.colors()['window']}; }}")
        self.resize(4 * P.CARD_W + 5 * 16, 1000)


def check_cards(w, out):
    """Karten über einen Zugang zur offenen Verbindung bedienen; Rückgängig, eigene Vorgabe, Zählung, Zeigen."""
    s = w.settings
    keep = {k: s.value("si_presets/" + k) for k in PRE.PARTS}
    fresh(w)
    st = Stage(SC.CompoundAccess(w))
    try:
        st.show()
        pump(0.2)
        t, seen = st.topics, []
        n = len(w._undo)
        assert SIDOC.KEY not in w.export_state and not t["style"].b_del.isVisibleTo(st) and t["check"].bad == 0
        items = [(t["style"].sel.itemText(i), t["style"].sel.model().item(i).isEnabled()) for i in range(t["style"].sel.count())]
        assert [x for x, on in items if not on] == [T("pre_unread", name=x) for x in PRE.UNREAD], items
        t["style"].changed.connect(lambda: seen.append(1))
        t["style"]._picked("acs")
        assert w.export_state[SIDOC.KEY]["style"] == PRE.values("style", "acs") and len(w._undo) == n + 1 and seen == [1]
        t["style"].sel_w.picked.emit(84.7)
        assert SIDOC.chosen(w, "style")["width"] == 84.7 and len(w._undo) == n + 2
        t["style"].tiff.setChecked(False)
        assert SIDOC.chosen(w, "style")["tiff"] is False
        for _ in range(3):
            w.undo()
        pump(0.2)
        t["style"].refresh()
        assert SIDOC.KEY not in w.export_state and t["style"].sel.currentData() is None and len(seen) == 3
        # eigene Vorgabe: Werte ändern, umbenennen, löschen und zurückholen
        t["style"]._picked("thieme")
        t["style"].add_own()
        own = t["style"].own()
        assert own is not None and own.name.startswith("Thieme") and t["style"].r_name.isVisibleTo(st), own
        t["style"].edit[0].src.setValue(100.0)
        v = SIDOC.chosen(w, "style")
        assert v["width"] == 100.0 and v["widths"] == [100.0] and t["style"].own().vals["width"].value == 100.0, v
        t["style"].name.setText("Group style")
        t["style"].name.editingFinished.emit()
        assert SIDOC.chosen(w, "style")["name"] == "Group style" == t["style"].own().name
        t["style"].delete_own()
        assert t["style"].own() is None and SIDOC.chosen(w, "style")["name"] == "Group style" and t["style"].sel.currentText() == "Group style"
        assert T("act_undo") in w.last_notice[1], w.last_notice
        dict(w._notice[1])[T("act_undo")]()
        assert t["style"].own() is not None and t["style"].own().name == "Group style"
        # Form und Regeln
        t["form"]._picked("nature")
        assert SIDOC.chosen(w, "form")["naming"] == "supplementary" and t["form"].tog["toc"].isVisibleTo(st)
        assert t["form"].tog["pages"].isChecked(), "Seitenzahlen sind die Vorgabe"
        for on in (False, True):
            t["form"].tog["pages"].setChecked(on)
            assert SIDOC.chosen(w, "form")["pages"] is on
        t["rules"]._picked("ol")
        t["rules"].add_own()
        t["rules"].unit.picked.emit("mz")
        t["rules"].ea.src.setValue(0.3)
        t["rules"].warn["ea"].setChecked(False)            # Warnung ausschalten: nur hier, ausdrücklich
        assert SIDOC.chosen(w, "rules")["off"] == ["ea"]
        t["rules"].warn["ea"].setChecked(True)
        r = SIDOC.chosen(w, "rules")
        assert "off" not in r and r["ea"] == 0.3 and set(r["hrms"]) <= {"ppm", "mz"}, r
        with written() as got:                             # SI-Form wirkt in der Word-Datei
            w.export_si_dialog()
        assert got and SI.labels() == ("Figure S", "Table S"), "Bezeichner nur für diese Datei"
        from zipfile import ZipFile
        with ZipFile(Path(w.project_dir) / "SI" / "S3_SI.docx") as z:
            xml = z.read("word/document.xml").decode("utf-8")
            assert "Supplementary Figure " in xml and "word/footer1.xml" in z.namelist()
        # Prüfung: gezählt, sortiert, „Zeigen“
        c, told, shown = t["check"], [], []
        c.counted.connect(told.append)
        c.show_item.connect(lambda *a: shown.append(a))
        doc = SIDOC.current(w)
        figs = next(x for x in doc["nodes"] if x["key"] == "figs")
        if not figs.get("children"):
            doc = D.opened(doc, SIDOC.known(w))
            figs = next(x for x in doc["nodes"] if x["key"] == "figs")
        figs["children"].append({"kind": "item", "ref": "cv:gone", "name": "Gone"})
        w.export_state[SIDOC.KEY] = doc
        c.refresh()
        assert told[-1] == c.bad >= 1 and [x.status for x in c.lines] == sorted((x.status for x in c.lines), key=("bad", "open", "ok").index)
        row = next(r for r in c.list.rows if r.line.ref == "cv:gone")
        assert row.b.isVisibleTo(st)
        row.b.click()
        assert shown == [("", "cv", "cv:gone")], shown
        c.measure()
        assert w._si_report.of == str(w.project_dir) and any(x.key == "width" and x.status != "open" for x in c.lines), c.lines
        pump(0.2)
        for x in st.cards:                                 # nichts ragt aus der Karte
            for lb in x.topic.findChildren(QWidget):
                if lb.isVisibleTo(x) and lb.parentWidget() is x.topic:
                    assert lb.x() + lb.width() <= x.topic.width() + 1, (x.topic.title, lb)
        st.grab().save(str(out / "cards.png"))
        w.export_state[SIDOC.KEY] = {"v": 99, "nodes": []}   # neuere Fassung: nur ansehen
        for x in t.values():
            x.refresh()
        assert not t["style"].sel.isEnabled() and c.lines[0].key == "version"
    finally:
        st.close()
        st.deleteLater()
        w.export_state.pop(SIDOC.KEY, None)
        for k, v in keep.items():
            s.remove("si_presets/" + k) if v is None else s.setValue("si_presets/" + k, v)
        pump(0.1)


def check_project(w, pub):
    """Gesamt-SI: Stil und Form des Projekts, Prüfung mit Messwerten je Verbindung, eigener Verlauf; Dateien der Verbindungen gleich."""
    w.close_project()
    w.open_publication(pub)
    pro = SIDOC.Project(pub)
    acc = SC.ProjectAccess(w, pro, lambda: ["cv", "irms"])
    t = SC.cards(acc)
    try:
        t["style"]._picked("nchem")
        t["style"].sel_w.picked.emit(None)
        t["rules"]._picked("angew")
        t["form"]._picked("angew")
        assert SIDOC.load(pub)["style"]["id"] == "nchem" and t["form"].tog["toc"].isChecked()
        t["form"].tog["title_page"].setChecked(False)
        before = disk(pub)
        with written() as got:
            assert w.export_publication_si(pub, PUB.sync(pub)[0], ["cv", "irms"], toc=False)
        assert disk(pub) == before and w._si_report.of == str(pub), "Export ändert die Projektdateien"
        assert got[-1][0][0] == "toc", got[-1][:3]
        fonts = [f["font_max"] for r, fs in w._si_report.facts.items() if r.endswith("|cv:main") for f in fs]
        assert fonts and max(fonts) <= 7.01, fonts
        for x in t.values():
            x.refresh()
        keys = {(x.key, x.status) for x in t["check"].lines}
        assert any(k == "hrms" for k, _s in keys) and not t["check"].row_b.isVisibleTo(t["check"]), keys
        entries = {x.entry for x in t["check"].lines if x.key == "hrms"}
        assert entries and all(entries), entries
        while pro.undo():
            pass
        assert not SIDOC.path(pub).exists()
    finally:
        for x in t.values():
            x.deleteLater()
        SIDOC.save(pub, None)


def run(section, report, out, w, demo_pub):
    own = w.settings.value("ui/panel_cv")
    w.settings.setValue("ui/panel_cv", True)               # Quantenausbeute gibt es nur in der neuen Oberfläche
    try:
        _run(section, report, Path(out) / "presets", w, demo_pub)
    finally:
        w.settings.setValue("ui/panel_cv", own) if own is not None else w.settings.remove("ui/panel_cv")


def _run(section, report, out, w, demo_pub):
    out.mkdir(parents=True, exist_ok=True)
    with section:
        check_presets()
        report.append("Publisher presets: every value names a read source, unconfirmed publishers without numbers, own presets: OK")
    with section:
        check_limits()
        check_sizes()
        check_scaling(out)
        check_page()
        report.append("Data rules and figure style: earlier limits without a choice, usual limits where the publisher states none, m/z "
                      "limits, sizes, fonts, scaling of finished files: OK")
    with section:
        check_document()
        report.append("Check of the SI: numbers, captions, missing elements, widths, HRMS or EA; choices survive editing: OK")
    pub = Path(shutil.copytree(demo_pub(w, out / "demo"), out / "pub", ignore=shutil.ignore_patterns(PRJ.WORK)))
    with section:
        check_layer(w, pub / "S3", report)
    with section:
        check_rules(w)
        report.append("Data rules in HRMS and EA: only the verdict changes, undo: OK")
    with section:
        check_cards(w, out)
        report.append("Cards figure style, SI format, data rules, check: choose, own presets, undo, count, show: OK")
    with section:
        w.autosave(force=True)
        check_project(w, pub)
        report.append("SI of the project: figure style, format and data rules from its own document, own undo: OK")
    w.close_project()
