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
        for page in ["", *(p for p in t.own_pages() if t.page_there(p))]:
            t.go_page(page)
            pump(0.15)
            t.sync_panel()
            pages += 1
            n = [k for k, b in t.dock.buttons.items() if not b.isHidden() and not b.icon_only]
            assert t.stage.foot.isHidden() or len(n) > 1, (key, page, n)
            assert (t.lone is not None) == (len(n) == 1 and not t.stage.empty), (key, page, n, t.lone)
            if t.lone is None:
                assert t.btn_card.isHidden() and t.card.tail.isHidden(), (key, page)
                continue
            found.append(f"{key}/{page}")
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
    finally:
        if b is not None:
            b.close()
