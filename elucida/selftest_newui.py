"""elucida/selftest_newui.py - Selbsttest-Gruppe „newui“: die Oberfläche, die Nutzer ohne jede Einstellung sehen.

Der Hauptteil des Selbsttests läuft in der früheren Oberfläche (`PANEL.BY_SETTING`), hier gilt die Vorgabe der App.
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication, QLabel

from elucida.app import panel as PANEL
from elucida.app.i18n import T


def pump(sec=0.1):
    t0 = time.time()
    while time.time() - t0 < sec:
        QApplication.processEvents()
        time.sleep(0.005)


class _Stored:
    """Einstellungen mit einem festen Wert für alles."""

    def __init__(self, v):
        self.v = v

    def value(self, _key, default=None, type=None):
        return default if self.v is None else self.v


def _switches(NW, report):
    """Neue Oberfläche und NMR-Seite sind Vorgabe; ein gespeichertes „aus“ zählt nicht, nur die Umgebungsvariablen schalten."""
    for v in (None, False, True):
        assert PANEL.enabled(_Stored(v)) and NW.enabled(_Stored(v)), v
    os.environ["ELUCIDA_PANEL"] = "0"
    assert not PANEL.enabled(_Stored(True)) and not NW.enabled(_Stored(True))
    os.environ["ELUCIDA_PANEL"] = "1"
    os.environ["ELUCIDA_NMRWEB"] = "0"
    assert PANEL.enabled(_Stored(False)) and not NW.enabled(_Stored(True))
    del os.environ["ELUCIDA_PANEL"], os.environ["ELUCIDA_NMRWEB"]
    PANEL.BY_SETTING = True                                   # so läuft der Hauptteil des Selbsttests
    assert not PANEL.enabled(_Stored(None)) and PANEL.enabled(_Stored(True)) and not NW.enabled(_Stored(None))
    PANEL.BY_SETTING = False
    report.append("new interface and NMR page are the default, a stored setting is ignored, ELUCIDA_PANEL=0 switches back: OK")


def _park_page(w):
    """Webfenster der Auswertung beiseite: der nächste NMR-Tab versucht ein neues. -> Webfenster oder None"""
    web = w.__dict__.pop("_nmr_web", None)
    if web is not None:
        web.tab = None
        web.hide()
        web.setParent(w)
    return web


def _no_page(w, NW, errors, report):
    """Ohne assets/opennmr oder ohne WebEngine: bisherige Ansicht mit dem Grund darunter, Bedienen und Wechseln ohne Fehler."""
    keep, web_core = NW.ASSETS, "PySide6.QtWebEngineCore"
    keep_mod = sys.modules.get(web_core)
    page = _park_page(w)
    for why, text in (("files", T("nmrw_build_missing")), ("engine", T("nmrw_no_web"))):
        w.show_tab("cv")
        try:
            if why == "files":
                NW.ASSETS = Path(keep) / "missing"
            else:
                sys.modules[web_core] = None                  # wie nicht installiert: ImportError
            w.replace_tab("nmr")
            w.show_tab("nmr")
            pump(0.3)
            t = w.nmr_tab
            assert t.web is None and t.old.isVisibleTo(t) and not t.front.isVisibleTo(t), why
            assert any(text in lb.text() and lb.isVisibleTo(t) for lb in t.findChildren(QLabel)), (why, "Meldung fehlt")
            for s in t.st["spectra"]:                         # jedes Spektrum zeigen
                t.st["current"] = s["uid"]
                t.sync_widgets()
                t.update_preview()
                pump(0.05)
            t.show_front("figure")
            t.show_front("web")                               # gibt es nicht: die bisherige Ansicht bleibt
            assert t.old.isVisibleTo(t) and not t.btn_web.isVisibleTo(t), why
            t.text_format_changed()
            w.show_tab("cv")
            w.show_tab("nmr")
            w.replace_tab("nmr")
            pump(0.3)
            assert not errors, errors[0]
        finally:
            NW.ASSETS = keep
            if keep_mod is not None:
                sys.modules[web_core] = keep_mod
            else:
                sys.modules.pop(web_core, None)
    if page is not None:
        w.__dict__["_nmr_web"] = page
    w.replace_tab("nmr")
    assert w.nmr_tab.web is not None and w.nmr_tab._ready
    report.append("NMR tab without its page files or without WebEngine: previous view with the reason below, no error: OK")


def _load_again(w, NW, report):
    """Verbindung gewechselt, während die Seite noch lud: sie lädt neu, sonst blieb sie ohne Texte und Spektrum."""
    def shown():
        t, got = w.nmr_tab, []
        own = next(s for s in t.spectra() if s.get("source") == "bruker" and s.get("kind", "1D") == "1D")
        t.st["current"] = own["uid"]
        t.show_front("web")
        t0 = time.time()
        while time.time() - t0 < 60 and not (got and NW.Api.name(own) in got[-1] and "nmrw_" not in got[-1]):
            t.web.page.runJavaScript("document.body.innerText", lambda r: got.append(str(r)))
            pump(0.2)
        assert got and NW.Api.name(own) in got[-1] and "nmrw_" not in got[-1], (got[-1:], t.web.ready)
    w.show_tab("nmr")
    shown()
    s3, web = w.project_dir, w.nmr_tab.web
    web.ready = False
    web.start()
    assert w.create_project(Path(s3).parent / "newui_leer")   # mitten im Laden
    pump(1.5)
    assert not web.ready                                      # so lange waren die Signale der Seite still
    assert w.open_project(s3, ask=False, recent=False)
    w.show_tab("nmr")
    shown()
    report.append("NMR page: connection changed while it was still loading, page loads again and shows the spectrum: OK")


def run(section, report, out: Path, w):
    from elucida.tabs import nmr_web as NW
    shown, size, was = w.isVisible(), w.size(), PANEL.BY_SETTING
    env = {k: os.environ.pop(k, None) for k in ("ELUCIDA_PANEL", "ELUCIDA_NMRWEB")}
    errors = []

    def log(m):
        if "Traceback" in str(m):
            errors.append(str(m))
    w.log_signal.connect(log)
    PANEL.BY_SETTING = False
    try:
        with section:
            _switches(NW, report)
        w.build_ui()
        w.resize(1400, 900)
        w.show()
        with section:
            assert w.open_demo(out / "newui_demo")
            pump(0.5)
            _no_page(w, NW, errors, report)
        with section:
            _load_again(w, NW, report)
    finally:
        w.log_signal.disconnect(log)
        PANEL.BY_SETTING = was
        os.environ.update({k: v for k, v in env.items() if v is not None})
        w.close_project()
        w.build_ui()
        w.setVisible(shown)
        w.resize(size)
