"""elucida/selftest_v201.py - Selbsttest-Gruppe „v201“: Nachkommastellen der NMR-Zeile, Themenleiste mit nur einem Thema, Fade-Rate
der H-Zelle, Updater. Erfundene Daten, eigenes Fenster mit der neuen Oberfläche. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

from pathlib import Path

from elucida.app.i18n import T
from elucida.selftest_exports import Bench, pump
from elucida.selftest_u3 import shown


def nmr_digits(report):
    from elucida.tabs import nmr as NMR
    f = NMR.printed_shifts
    assert f(["141.25", "128.44", "128.36", "77.16", "20.05"]) == ["141.3", "128.44", "128.36", "77.2", "20.1"]
    assert f(["141.20", "141.2", "30"]) == ["141.2", "141.2", "30"]              # gleiche Signale bleiben gleich, nichts ergänzt
    assert f(["−113.25", "-62.34 – -62.31", "0.04", "-0.04"]) == ["−113.3", "-62.34 – -62.31", "0.04", "-0.04"]
    assert f(["30.05 – 29.81", "2.675"]) == ["30.1 – 29.8", "2.7"] and f(["12.3456", "12.3412"]) == ["12.35", "12.34"]
    assert f(["ca. 12.34 br"]) == ["ca. 12.34 br"]                               # nicht als Zahl gelesen: unverändert
    b = NMR.parse_mnova("13C NMR (126 MHz, CDCl3) δ 161.45 (d, J = 247.35 Hz, 2C), 77.16, 20.05 (CH3).")[0]
    text, html = NMR.nmr_line(b, {"13C|20.05": "Me"}, 1)
    assert "126 MHz" in text and "161.5 (d, J = 247.35 Hz, 2C), 77.2, 20.1 (Me)" in text and "247.35" in html, text
    assert "161.45" in NMR.nmr_line(b)[0]
    h = NMR.parse_mnova("1H NMR (500 MHz, CDCl3) δ 7.26 (s, 1H).")[0]
    assert "7.26" in NMR.nmr_line(h, digits=1)[0]
    report.append("NMR line: shifts of all nuclei but 1H with one decimal in the SI, J, frequency and nuclei untouched: OK")


def nmr_digits_tab(bench, report):
    w = bench.win
    w.settings.setValue("ui/nmr_web", True)                    # Vorgabe der App; im Selbsttest entscheidet die Einstellung
    w.build_ui()
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("nmr")
    pump(0.5)
    t = w.nmr_tab
    src = "1H NMR (500 MHz, CDCl3) δ 7.26 (s, 1H).\n19F NMR (471 MHz, CDCl3) δ −62.35, −113.24."
    t.st["text"] = src
    t.st.pop("si_digits", None)
    t.changed()
    pump(0.2)
    t.right_tabs.setCurrentWidget(t.page_si)
    t._sync_si()
    line = dict(t.nmr_lines_by_nucleus())["19F"][0]
    assert "−62.4, −113.2" in line and t.st["text"] == src, line
    assert not t.row_digits.isHidden() and t.seg_digits.current == 0
    word = str(w.si_compound_parts(["char", "nmr"])[1])
    assert "−62.4, −113.2" in word and "−113.24" not in word, word[:400]
    t.seg_digits.set_current(1)
    pump(0.2)
    assert "−62.35, −113.24" in dict(t.nmr_lines_by_nucleus())["19F"][0] and t.st["si_digits"] == "source"
    assert "−113.24" in str(w.si_compound_parts(["char", "nmr"])[1])
    w.undo()
    pump(0.3)
    t = w.nmr_tab
    assert t.si_digits() == 1 and t.st["text"] == src
    report.append("NMR tab: decimals in the SI as a choice, text unchanged, undo: OK")


def lone_topic(bench, report):
    """Jede Seite jedes Tabs: nie eine Leiste mit nur einem Thema; dort stehen die Befehle in der Karte, und zu heißt nicht weg."""
    from elucida.tabs.panel_tab import PanelTab
    w, found, pages = bench.win, [], 0
    assert w.open_project(bench.prj, ask=False, recent=False)
    for key in ("eps", "overlay", "uvkin", "fluo", "cv", "sec", "hcell", "epr", "xray", "dft", "ir_ea", "hrms", "nmr", "hplc"):
        try:
            t = w.eps_panel if key == "eps" else getattr(w, w._tab_spec(key)[0])
        except (KeyError, AttributeError, TypeError):
            continue
        if not isinstance(t, PanelTab):
            continue
        w.show_tab(key)
        pump(0.3)
        for i, text in enumerate(list(t.seg_page.items)):       # alle Seiten, auch ohne eigene Themen (Ergebnisse, SI-Text)
            t.seg_page.set_current(i)
            pump(0.15)
            page = t._page if t._page != "rest" else text
            t.sync_panel()
            pages += 1
            n = [k for k, b in t.dock.buttons.items() if not b.isHidden() and not b.icon_only]
            assert t.stage.foot.isHidden() or len(n) > 1, (key, page, n)
            assert (t.lone is not None) == (len(n) == 1 and not t.stage.empty), (key, page, n, t.lone)
            if t.lone is None:
                assert t.btn_card.isHidden() and t.card.tail.isHidden(), (key, page)
                continue
            found.append(f"{key}/{page}".encode("cp1252", "replace").decode("cp1252"))
            assert t.btn_card.isVisible() or t.card.topic is t.topics[t.lone], (key, page)
            lone = t.lone
            t.show_topic(lone)
            pump(0.05)
            want = [a.text() for a in t._more_menu().actions() if not a.isSeparator()]
            assert t.card.isVisible() and t.btn_card.isHidden() and [b.text() for b in t.card.tail.buttons] == want, (key, page)
            t.card.close_.click()
            pump(0.05)
            assert t.card.topic is None and t.btn_card.isVisible() and t.btn_card.accessibleName(), (key, page)
            t.btn_card.click()
            pump(0.05)
            assert t.card.topic is t.topics[lone] and t.btn_card.isHidden(), (key, page)
        t.go_page("")
    assert "dft/nbo" in found, found
    from PySide6.QtWidgets import QMenu
    t = w.dft_tab
    w.show_tab("dft")
    t.go_page("nbo")
    pump(0.2)
    b = next(b for b in t.card.tail.buttons if b.text() == T("btn_reset"))
    b.click()
    pump(0.1)
    menus = [m for m in t.findChildren(QMenu) if m.isVisible()]
    assert len(menus) == 1 and T("btn_reset_defaults") in [a.text() for a in menus[0].actions()], menus
    menus[0].close()
    pump(0.1)
    r = t.nbo.host.rect()                                       # Zeichenfläche: Canvas-Farbe bis zum Rand
    img = t.nbo.host.grab().toImage()
    k = img.devicePixelRatio()
    cols = {img.pixelColor(int(x * k), int(r.height() / 2 * k)).name() for x in (3, r.width() - 4)}
    from elucida.app import canvas_theme as CANVAS
    assert cols == {"#000000" if CANVAS._dark else "#ffffff"}, cols
    report.append(f"Pages with a single topic: no bar, commands in the card, way back when closed ({pages} pages, "
                  f"{', '.join(found)}): OK")


def fade_rate(report):
    """Bekannte Raten zurück, Standardfehler gegen numpy.polyfit (Kovarianz) und die numerische Ableitung."""
    from types import SimpleNamespace

    import numpy as np

    from elucida.core import fade as FADE

    def linregress(x, y):
        (b, a), cov = np.polyfit(x, y, 1, cov=True)
        return SimpleNamespace(slope=b, intercept=a, stderr=cov[0, 0] ** 0.5, rvalue=np.corrcoef(x, y)[0, 1])
    n = np.arange(1, 13)
    end = 7200.0 * n + 300.0                                    # 12 Zyklen je Tag
    q = 2.0 * (1 - 0.004 * (n - 1))
    pts = [(int(a), float(b), float(c)) for a, b, c in zip(n, q, end)]
    f = FADE.fit(pts, "lin")
    assert abs(f["cycle"]["loss"] - 0.4) < 1e-9 and abs(f["day"]["loss"] - 4.8) < 1e-8 and f["cycle"]["r2"] > 1 - 1e-9, f
    f = FADE.fit(pts, "lin", 5)                                  # Bezug: Fitwert am ersten gefitteten Zyklus (8)
    assert f["cycles"] == [8, 9, 10, 11, 12] and abs(f["cycle"]["loss"] - 100 * 0.008 / (2.0 * (1 - 0.028))) < 1e-9, f
    e = FADE.fit([(int(a), 2.0 * 0.995 ** a, float(t)) for a, t in zip(n, end)], "exp")
    assert abs(e["cycle"]["loss"] - 0.5) < 1e-9 and abs(e["day"]["loss"] - 100 * (1 - 0.995 ** 12)) < 1e-8, e
    noisy = q + 0.004 * np.array([1, -1, 0.5, 2, -1.5, 0, 1, -2, 0.7, -0.3, 1.1, -0.9])
    got = FADE.fit([(int(a), float(b), float(c)) for a, b, c in zip(n, noisy, end)], "lin")
    for key, x in (("cycle", n), ("day", end / 86400)):
        ref = linregress(x, noisy)
        q0 = ref.intercept + ref.slope * x[0]
        assert np.allclose([got[key]["loss"], got[key]["se"], got[key]["r2"]],
                           [-100 * ref.slope / q0, 100 * ref.stderr / q0, ref.rvalue ** 2], rtol=1e-7), key
    ex, ref = FADE.fit([(int(a), float(b), None) for a, b in zip(n, noisy)], "exp"), linregress(n, np.log(noisy))
    h = 1e-6
    d = (100 * (1 - np.exp(ref.slope + h)) - 100 * (1 - np.exp(ref.slope - h))) / (2 * h)
    assert ex["no_time"] and ex["day"] is None and abs(ex["cycle"]["se"] - abs(d) * ref.stderr) < 1e-7, ex
    assert FADE.fit(pts[:2], "lin")["why"] == "few" and FADE.fit(pts[:3] + [(4, 0.0, 9e9)], "exp")["why"] == "zero"
    assert FADE.fit([(a, 1.0, None) for a in (1, 2, 3)], "lin")["cycle"]["r2"] is None
    report.append("Fade rate: linear and exponential fit return the known loss per cycle and day, errors as numpy.polyfit: OK")


def fade_tab(bench, report):
    import csv

    from elucida.core import fade as FADE
    from elucida.tabs import hcell as HC
    t, w = shown(bench, "hcell", "S3"), bench.win
    e = t._results[0]
    pts = HC.fade_points(e[2], e[1]["halves"], e[3])
    assert t.st.get("fade") in (None, "") and "or fitting was applied" in t.methods_text() and t.tbl_sum.isColumnHidden(11)
    assert len(pts) > 3 and not {*HC.left_out(e[3])} & {p[0] for p in pts} and all(p[2] for p in pts), pts
    t.show_topic("cycles")
    t.seg_fade.set_current(1)
    t.sel_fade.picked.emit("all")
    t.sw_fade.setChecked(True)
    pump(0.6)
    f, want = t._fade[e[0]["uid"]], FADE.fit(pts, "lin")
    assert f["cycles"] == [p[0] for p in pts] and f["cycle"] == want["cycle"] and f["day"] == want["day"]
    text, loss = t.methods_text(), HC.loss_text(f["cycle"])
    assert f"{loss})% per cycle" in text and "first fitted cycle" in text and "No smoothing was applied" in text and "Elucida" not in text, text
    assert t.tbl_sum.item(0, 11).text() == loss and not t.tbl_sum.isColumnHidden(11) and loss in t._fade_note(), loss
    assert "Dashed line" in t.si_caption("X") and any(c.get("ls") == "--" for c in t.F.curves)
    w.grab().save(str(bench.out / "fade.png"))
    base = bench.out / "fade"
    base.mkdir()
    t.export_to(base / "X")
    with open(base / "X_fade.csv", encoding="utf-8-sig", newline="") as fh:
        row = next(csv.DictReader(fh))
    assert abs(float(row["capacity loss [%]"]) - f["cycle"]["loss"]) < 1e-6, row
    t.seg_fade.set_current(2)
    pump(0.5)
    assert t._fade[e[0]["uid"]]["model"] == "exp" and "1 − exp(slope)" in t.methods_text()
    t.sel_fade.picked.emit("last")
    t.num_fade.edited.emit(3.0)
    pump(0.5)
    assert len(t._fade[e[0]["uid"]]["cycles"]) == 3 and "the last 3 evaluated cycles" in t.methods_text(), t.methods_text()
    t.seg_fade.set_current(0)
    pump(0.5)
    assert not t._fade and "or fitting was applied" in t.methods_text()
    report.append("H-Cell tab: capacity loss the same in card, table, CSV and methods text, line and caption on request: OK")


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "v201", pub)
        return b
    try:
        with section:
            # v201: Nachkommastellen der NMR-Zeile, Rechnung
            nmr_digits(report)
        with section:
            # v201: Nachkommastellen der NMR-Zeile im Tab
            nmr_digits_tab(bench(), report)
        with section:
            # v201: Leiste mit nur einem Thema
            lone_topic(bench(), report)
        with section:
            # v201: Fade-Rate, Rechnung
            fade_rate(report)
        with section:
            # v201: Fade-Rate im Tab
            fade_tab(bench(), report)
    finally:
        if b is not None:
            b.close()
