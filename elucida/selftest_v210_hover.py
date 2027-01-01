"""elucida/selftest_v210_hover.py - Selbsttest-Gruppe „v210_hover“: Werte an der Maus (`tabs/curve_pick.py`) und gewählte Kurve
(`tabs/curve_panel.py`) in allen Tabs. Erfundene Daten, eigenes Fenster. Meldungen nur mit cp1252-Zeichen.

matplotlib rundet Mausereignisse auf ganze Pixel, Messpunkte liegen enger: geprüft wird, dass die nächste Kurve getroffen ist und
die Anzeige genau den getroffenen Messpunkt nennt, nie eine bestimmte Nummer."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np

from elucida.selftest_exports import Bench, pump


def _mouse(cv, q, kind, button=None, dbl=False):
    from matplotlib.backend_bases import MouseEvent
    ev = MouseEvent(kind, cv, int(q[0]), int(q[1]), button=button, dblclick=dbl)
    cv.callbacks.process(kind, ev)


def _click(cv, q):
    _mouse(cv, q, "motion_notify_event")
    _mouse(cv, q, "button_press_event", 1)
    _mouse(cv, q, "button_release_event", 1)


def _far(P, q):
    """Abstand des Pixels q von der gezeichneten Linie P."""
    a, d = P[:-1], np.diff(P, axis=0)
    L = (d * d).sum(axis=1)
    t = np.clip(((q - a) * d).sum(axis=1) / np.where(L > 0, L, 1), 0, 1)
    return float(np.nanmin(np.hypot(*(a + t[:, None] * d - q).T)))


def geometry(report):
    """Treffer in Bildpixeln: steile Flanken, Hin- und Rücklauf, wenige Punkte, fallende Achse, zweite Achse, Zoom, neue Größe."""
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
    from matplotlib.figure import Figure
    from PySide6.QtCore import QRect
    from PySide6.QtWidgets import QWidget
    from elucida.tabs import curve_pick as CP
    host = QWidget()
    host.resize(760, 520)
    fig = Figure(figsize=(7, 4.6), dpi=100)
    cv = FigureCanvasQTAgg(fig)
    cv.setParent(host)
    cv.setGeometry(10, 10, 700, 460)
    host.show()
    pump(0.1)
    ax = fig.add_subplot()
    ax2 = ax.twinx()
    x = np.linspace(300, 800, 5001)
    E = np.concatenate([np.linspace(320, 780, 900), np.linspace(780, 320, 900)])
    curves = [dict(x=x, y=np.exp(-((x - 450) / 6) ** 2), name="steep"),
              dict(x=x[::-1], y=0.2 + 0.6 * np.exp(-((x[::-1] - 600) / 30) ** 2), name="falling"),
              dict(x=E, y=0.5 + 0.1 * np.sin(E / 40) + np.r_[np.zeros(900), np.full(900, 0.12)], name="loop"),
              dict(x=np.array([310.0, 790.0]), y=np.array([0.05, 0.95]), name="two points"),
              dict(x=np.linspace(320, 780, 12), y=np.linspace(40, 90, 12), name="second", ax=ax2)]
    for c in curves:
        c["val"] = c["y"]
        (c.get("ax") or ax).plot(c["x"], c["y"])
    F = SimpleNamespace(fig=fig, ax=ax, ax2=ax2, axes_items={}, ann_items={}, legend=None, cfg={})
    said = []
    hv = CP.CurveHover(F, curves, said.append, lambda x, v, n: f"{x:.6f} {v if v is None else format(v, '.6f')} {n}")
    rng, tried = np.random.default_rng(3), 0
    for xlim, ylim, size in (((300, 800), (-0.05, 1.05), (700, 460)), ((800, 300), (-0.05, 1.05), (700, 460)),
                             ((430, 470), (0.3, 1.05), (700, 460)), ((300, 800), (-0.05, 1.05), (430, 300))):
        ax.set_xlim(*xlim)
        ax.set_ylim(*ylim)
        ax2.set_ylim(0, 100)
        cv.setGeometry(QRect(10, 10, *size))
        pump(0.1)
        cv.draw()
        pump(0.05)
        box, px = ax.bbox, [(c.get("ax") or ax).transData.transform(np.column_stack([c["x"], c["y"]])) for c in curves]
        for q in np.column_stack([rng.integers(int(box.x0) + 2, int(box.x1) - 2, 90), rng.integers(int(box.y0) + 2, int(box.y1) - 2, 90)]):
            _mouse(cv, q, "motion_notify_event")
            far = [_far(P, q) for P in px]
            r = CP.REACH * hv.ratio()
            if min(far) > r + 0.5:
                assert hv.hit is None and hv.text == "" and not hv.layer.label.isVisible(), (q, far, hv.text)
                continue
            if min(far) > r - 0.5:
                continue
            tried += 1
            assert hv.hit is not None, (xlim, q, far)
            c, i = hv.hit
            k = next(k for k, y in enumerate(curves) if y is c)
            assert far[k] <= min(far) + 1.6, (q, far, c["name"])                 # die nächste Kurve
            assert hv.text == f"{c['x'][i]:.6f} {c['val'][i]:.6f} {c['name']}".replace(" -", " −"), hv.text     # genau dieser Messpunkt
            seen = (px[k][:, 0] >= box.x0 - 1) & (px[k][:, 0] <= box.x1 + 1) & (px[k][:, 1] >= box.y0 - 1) & (px[k][:, 1] <= box.y1 + 1)
            d = np.hypot(*(px[k] - q).T)
            assert not seen.any() or d[i] <= d[seen].min() + 1e-6, (q, c["name"])   # kein näherer Messpunkt dieser Kurve im Bild
            b, lay = hv.layer.box, hv.layer
            assert lay.rect().contains(b.toAlignedRect()), (b, lay.rect())        # Wertefeld ganz in der Fläche …
            assert not seen[i] or not b.contains(lay.point(px[k][i])), (b, q)     # … und nicht auf dem Punkt
    assert tried > 120, tried
    report.append(f"Hover geometry: {tried} positions compared")
    # Ein Symbol zählt als Fläche: Messpunkt vor der Geraden, die knapp daneben durchläuft; zwischen den Punkten die Gerade
    sc = CP.Scene([dict(x=np.array([400.0, 600.0]), y=np.array([0.3, 0.7]), ls="none"), dict(x=np.array([300.0, 800.0]), y=np.array([0.105, 1.105]), ls="--")], ax, ())
    p = sc.px[0][0]
    assert sc.nearest(p[0], p[1] - 2, 12)[0] == 0 and sc.nearest(p[0] + 3, p[1], 12)[0] == 0 and sc.nearest(*((sc.px[0][0] + sc.px[0][1]) / 2), 12)[0] == 1
    hv.disconnect()
    assert hv.layer.isHidden() and said[-1] == ""
    host.close()
    host.deleteLater()
    report.append("Hover readout: nearest drawn curve within 12 px, value of exactly the measured point, box inside the figure and off the point "
                  "(steep, back and forth, reversed and second axis, zoom, resize): OK")


def sticks_and_notes(report):
    """Striche nennen ihre Spitze; Versatz im Stapel wird erkannt und gesagt."""
    from elucida.tabs import curve_pick as CP
    x = np.linspace(0, 10, 50)
    F = SimpleNamespace(curves=[dict(x=x, y=np.sin(x) + 2, val=np.sin(x), label="E$_{1}$"), dict(x=x, y=3 * np.sin(x), val=np.sin(x), label="b"),
                                dict(x=x, y=x, aux=True), dict(x=x, y=-x, fitted=True)], sticks=[dict(x=np.array([1.0, 2.0]), h=np.array([0.5, 1.5]), val=np.array([0.1, 0.3]), name="calc")])
    got = CP.curves_of(F)
    assert [c["name"] for c in got] == ["E₁", "b", "Fit", "calc"], got
    assert got[0]["note"](0) and not got[1]["note"](0)
    assert got[2]["note"](0) and CP._minus("A = -0.000, b = -0.10, c-1") == "A = 0.000, b = −0.10, c-1"
    s = got[3]
    assert s["stick"] and s["val"][1] == 0.1 and s["y"][4] == 1.5 and np.isnan(s["y"][2])
    report.append("Hover readout: names as plain text, stacked curves say that they are shifted, sticks carry the value of their tip: OK")


def origin(b, report):
    """Was nicht so in der Datei steht, sagt es: Gerechnetes heißt gerechnet, Umgerechnetes nennt den Wert der Datei."""
    from elucida.app.i18n import T
    w, n = b.win, 0
    note = lambda t, k, i=None: "; ".join(t.hover.notes((t.hover.curves[k], len(t.hover.curves[k]["x"]) // 2 if i is None else i)))          # noqa: E731
    t = _tab(w, "epr")
    e = next(e for e in t.st["entries"] if e["uid"] == t.hover.curves[0]["uid"])
    s, c = t.spectrum(e), t.hover.curves[0]
    f = max(1, int(np.ceil(len(s["B"]) / 6000)))
    for i in (0, 100, len(c["x"]) - 1):                       # der genannte Messpunkt ist einer der gemittelten
        j = i * f + (f - 1) // 2
        assert abs(s["B"][j] - c["x"][i]) <= f * np.abs(np.diff(s["B"])).max() and f"B = {s['B'][j]:.2f} mT" in note(t, 0, i), (i, note(t, 0, i))
        n += 1
    assert T("cp_h_mean", n=f) in note(t, 0) and T("cp_h_sim") in note(t, 1)
    t = _tab(w, "overlay")
    assert all(T("cp_h_calc") in note(t, k) for k, c in enumerate(t.hover.curves) if c["uid"] in [e["uid"] for e in t.st["entries"] if e["kind"] == "calc"])
    t = _tab(w, "irms")
    sp, old = t.spectrum(), {k: t.st.get(k) for k in ("ir_mode", "ram_view")}
    t.st["ram_view"] = "ir"
    for m in ("T", "A"):
        t.st["ir_mode"] = m
        t.render()
        pump(0.3)
        v = f"{float(sp['y'][len(sp['y']) // 2]):.4g}"
        assert (v in note(t, 0)) == (m != sp["kind"]), (m, note(t, 0))
        n += 1
    t.st.update(old)
    t.render()
    t = _tab(w, "cv")
    for plot in ("rs", "cv"):
        t.cmb_plot.setCurrentIndex(t.cmb_plot.findData(plot))
        pump(1.0)
        for k, c in enumerate(t.hover.curves):
            want = T("cp_h_fitted") if c.get("fitted") else T("cp_h_cv") if plot == "rs" else ""
            assert want in note(t, k, 0) and (plot == "cv" or bool(c.get("fitted")) == (c["ls"] == "--")), (plot, c["name"], note(t, k, 0))
            n += 1
    report.append(f"Hover readout: fits, simulations and calculations are named as such, converted values come with the value of the file ({n} cases): OK")


def _spot(t, k, fx):
    """Pixel eines sichtbaren Messpunkts der k-ten Kurve, auf den die Maus wirkt (nicht unter Labels oder Inset)."""
    hv = t.hover
    c = hv.curves[k]
    sc = hv.scene(None)
    n = next(i for i, x in enumerate(sc.curves) if x is c)
    P = sc.px[n][np.flatnonzero(sc.inside[n])]
    for j in np.argsort(np.abs(np.arange(len(P)) - fx * (len(P) - 1)))[:400]:
        q = np.round(P[j])
        hit = hv.nearest(*q)
        if hit is not None and hit[0] is c and t.dragger.label_key_at(SimpleNamespace(x=q[0], y=q[1], canvas=t.canvas, inaxes=t.F.ax)) is None \
                and not any(a.get_window_extent().contains(*q) for a in t.F.axes_items.values()):
            return q
    raise AssertionError(f"kein freier Messpunkt: {t.STATE_KEY if hasattr(t, 'STATE_KEY') else 'eps'} {k}")


def _free(t):
    """Stelle in der Achse ohne Kurve und ohne Element."""
    b = t.F.ax.bbox
    for fy in np.linspace(0.93, 0.07, 30):
        for fx in np.linspace(0.05, 0.95, 30):
            q = np.round([b.x0 + fx * b.width, b.y0 + fy * b.height])
            ev = SimpleNamespace(x=q[0], y=q[1], canvas=t.canvas, inaxes=t.F.ax)
            if t.hover.nearest(q[0], q[1], 30) is None and t.dragger.label_key_at(ev) is None and \
                    not (t.F.legend is not None and t.F.legend.get_window_extent().padded(6).contains(*q)) and \
                    not any(a.get_window_extent().padded(6).contains(*q) for a in t.F.axes_items.values()):
                return q
    raise AssertionError("keine freie Stelle")


def _tab(w, key):
    w.show_tab(key)
    pump(0.6)
    return w.eps_panel if key == "eps" else getattr(w, w._tab_spec(key)[0])


def _settle(w, n, sec=6.0):
    """Warten, bis ein weiterer Rückgängig-Schritt da ist, dann bis nichts mehr nachkommt."""
    import time
    t0 = time.time()
    while len(w._undo) <= n and time.time() - t0 < sec:
        pump(0.1)
    pump(0.5)
    return len(w._undo) - n


def _undo(w, before):
    """Ein Schritt zurück: derselbe Zustand wie vorher."""
    import time
    w.undo()
    t0 = time.time()
    while (w._restoring or w._snap() != before) and time.time() - t0 < 6:
        pump(0.05)
    pump(0.4)
    assert w._snap() == before


# Tab, Kurve, Stelle auf der Kurve, Textschlüssel des Befehls (None: keiner an dieser Stelle)
CASES = (("eps", 0, 0.4, "cp_band_add"), ("cv", 0, 0.9, "cp_cv_add"), ("fluo", 1, 0.3, "cp_fl_max"), ("irms", 1, 0.4, "cp_ir_add"), ("overlay", 0, 0.3, None),
         ("uvkin", 0, 0.5, "cp_uv_off"), ("hcell", "single", 0.0, "cp_hc_in"), ("epr", 0, 0.4, "cp_epr_g"), ("sec", -1, 0.3, "cp_sec_band"))


def select(b, report):
    """Klick wählt, Karte trägt Wert und Befehle; jeder Befehl ein Schritt; daneben oder Esc hebt auf; Karte bleibt bei Esc zuerst offen."""
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from elucida.app.i18n import T
    w, done = b.win, []
    w.resize(1400, 900)
    for key, k, fx, want in CASES:
        t = _tab(w, key)
        if k == "single":                                      # Zyklus außerhalb der Mittelwerte: eigene Kurve aus einem Punkt
            k = max(n for n, c in enumerate(t.hover.curves) if len(c["x"]) == 1)
        q, n0 = _spot(t, k, fx), len(w._undo)
        _click(t.canvas, q)
        pump(0.5)
        got, bar = t.picker.chosen(), t.picker.bar
        assert got is not None and bar.isVisible() and t.hover.chosen is not None, key
        assert not t.hover.layer.halo.isEmpty(), key
        assert bar.value.text().replace("\u00a0", " ").split() == t.hover.line(got, False).replace("\u00a0", " ").split(), (key, bar.value.text())
        assert len(w._undo) == n0, (key, "die Auswahl ist kein Rückgängig-Schritt")
        acts = t.picker.tools.get("acts") or []
        if want is not None:
            head = T(want).split("{")[0]
            n = next((n for n, a in enumerate(acts) if a[0].startswith(head)), None)
            assert n is not None, (key, [a[0] for a in acts])
            before, old = w._snap(), [a[0] for a in acts]
            t.picker.run("acts", n)
            assert _settle(w, n0) == 1, (key, old[n], len(w._undo) - n0)
            t = _tab(w, key)
            if key == "uvkin":                                 # dieser Punkt ist aus dem Verlauf genommen
                assert t.picker.chosen() is None, "still den Nachbarn gewählt"
            else:
                assert t.picker.chosen() is not None, (key, "Auswahl übersteht das Zeichnen")
                assert [a[0] for a in t.picker.tools["acts"]] != old, (key, old)
            _undo(w, before)
            t = _tab(w, key)
        if key in ("eps", "cv", "irms", "sec") and "color" in t.picker.tools:
            n0, before = len(w._undo), w._snap()
            t.picker.run("color", "#123456")
            assert _settle(w, n0) == 1, (key, "color")
            t = _tab(w, key)
            assert t.picker.chosen()[0]["color"] == "#123456", (key, t.picker.chosen()[0]["color"])
            _undo(w, before)
            t = _tab(w, key)
        if "width" in t.picker.tools:                           # eigene Breite je Kurve (sonst gilt das Feld für alle)
            n0, before, lw = len(w._undo), w._snap(), t.picker.tools["width"][0]
            t.picker.run("width", 3.5)
            assert _settle(w, n0) == 1 and abs(_tab(w, key).picker.tools["width"][0] - 3.5) < 1e-6 and abs(lw - 3.5) > 0.5, (key, "width", lw, _tab(w, key).picker.tools["width"][0])
            _undo(w, before)
            t = _tab(w, key)
            done.append("width")
        if key in ("eps", "cv"):
            n0, before, was, n_c = len(w._undo), w._snap(), t.picker.chosen()[0], len(t.hover.curves)
            t.picker.run("hide")
            assert _settle(w, n0) == 1, (key, "hide")
            t = _tab(w, key)
            assert t.picker.chosen() is None and was["name"] not in [c["name"] for c in t.hover.curves] and len(t.hover.curves) < n_c, (key, "hide")
            _undo(w, before)
            t = _tab(w, key)
        # Esc: zuerst die Auswahl, dann die Karte; ein Klick neben die Kurven hebt auch auf
        esc = lambda: t.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))      # noqa: B023, E731
        if t.picker.chosen() is None:
            _click(t.canvas, _spot(t, k, fx))
            pump(0.4)
        esc()
        pump(0.2)
        assert t.picker.chosen() is None and t.picker.bar.isHidden() and t.card.topic is not None, key
        esc()
        pump(0.2)
        assert t.card.topic is None, key
        _click(t.canvas, _spot(t, k, fx))
        pump(0.5)
        assert t.picker.chosen() is not None, key
        _click(t.canvas, _free(t))
        pump(0.3)
        assert t.picker.chosen() is None and t.hover.chosen is None, key
        done.append(key)
    report.append(f"Selected curve ({', '.join(done)}): value and actions in the card, every action one undo step, Esc and a click beside clear it: OK")


def untouched(b, report):
    """Texte anklicken, ziehen, Abbildung ausgeben: wie ohne Auswahl; die Hervorhebung steht in keiner Ausgabe."""
    from elucida.tabs.auto_panel import AutoPanelTab
    from elucida.tabs.panel_tab import PanelTab
    assert not hasattr(AutoPanelTab, "curve_tools") and not hasattr(PanelTab, "curve_tools")      # Vergleiche machen von selbst nicht mit
    w = b.win
    t = _tab(w, "cv")
    w.resize(1400, 900)
    pump(0.5)
    snap = lambda: np.asarray(t.canvas.buffer_rgba()).copy()                         # noqa: E731
    _click(t.canvas, _spot(t, 0, 0.5))
    pump(0.6)
    t.canvas.draw()
    with_sel, n = snap(), len(t.F.fig.findobj())
    pics = []
    for on in (True, False):
        if not on:
            t.picker.clear()
            pump(0.2)
            t.canvas.draw()
            assert np.array_equal(with_sel, snap()) and len(t.F.fig.findobj()) == n
        d = Path(b.out) / f"hover_{on}"
        d.mkdir()
        f = [p for p in t.export_to(d / "bild") if str(p).endswith(".png")][0]
        from PIL import Image
        pics.append(np.asarray(Image.open(f)))
    assert np.array_equal(*pics)
    # Label: Klick öffnet sein Feld, Ziehen bewegt es und lässt die Auswahl in Ruhe
    _click(t.canvas, _spot(t, 0, 0.5))
    pump(0.5)
    kept = dict(t.pview["curve"])
    key, art = next((k, a) for k, a in t.F.ann_items.items() if k.startswith("label") and a.get_visible())
    bb = art.get_window_extent(t.canvas.get_renderer())
    q = np.round([(bb.x0 + bb.x1) / 2, (bb.y0 + bb.y1) / 2])
    n0 = len(w._undo)
    _mouse(t.canvas, q, "motion_notify_event")
    _mouse(t.canvas, q, "button_press_event", 1)
    for s in (10, 25, 40):
        _mouse(t.canvas, q + (s, s), "motion_notify_event", 1)
        assert t.hover.hit is None, "beim Ziehen steht kein Wertefeld"
    _mouse(t.canvas, q + (40, 40), "button_release_event", 1)
    assert _settle(w, n0) == 1, "Ziehen: ein Schritt"
    assert t.pview.get("curve") == kept and key in t.layout(), t.layout()
    w.undo()
    pump(1.2)
    t = _tab(w, "cv")
    art = t.F.ann_items[key]
    bb = art.get_window_extent(t.canvas.get_renderer())
    _click(t.canvas, [(bb.x0 + bb.x1) / 2, (bb.y0 + bb.y1) / 2])
    pump(0.5)
    assert t.pview["open"] == "texts" and t.picker.chosen() is None, t.pview["open"]
    report.append("Selected curve: not in the figure, its export or its artists; dragging and clicking a label work as before: OK")


def rebuilt(b, report):
    """Oberfläche neu gebaut (Design) mit gewählter Kurve: kein Absturz, die Auswahl bleibt und wird wieder hervorgehoben."""
    w = b.win
    mode = str(w.settings.value("ui/theme", "auto"))
    for key in ("eps", "cv"):
        t = _tab(w, key)
        _click(t.canvas, _spot(t, 0, 0.5))
        pump(0.4)
        name = t.picker.chosen()[0]["name"]
        for theme in ("dark", "light"):
            w.switch_theme(theme)
            pump(1.0)
            t = _tab(w, key)
            got = t.picker.chosen()
            assert got is not None and got[0]["name"] == name and t.hover.layer.isVisible() and not t.hover.layer.halo.isEmpty(), (key, theme, got)
        t.picker.clear()
    w.switch_theme(mode)
    pump(0.5)
    report.append("Selected curve: kept and highlighted after the interface was rebuilt: OK")


def own_bands(b, report):
    """IR: gesetzte Bande steht in Liste und SI-Zeile, mit der Lage des Maximums; weg heißt wieder weg."""
    w = b.win
    t = _tab(w, "irms")
    sp = t.spectrum()
    have = [round(p["wn"]) for p in t.peaks()]
    from elucida.tabs.ir_ea import pick_peaks
    v = next(p["wn"] for p in pick_peaks(sp["wn"], sp["y"], sp["kind"], prominence=0.0) if all(abs(p["wn"] - h) > 20 for h in have))
    t.own_band("ir", v)
    got = [round(p["wn"]) for p in t.peaks()]
    assert sorted(got) == sorted(have + [round(v)]) and got == sorted(got, reverse=True), (v, got, have)
    pump(1.0)
    assert str(round(v)) in t._ir_line[0], t._ir_line
    t.own_band("ir", v, False)
    pump(1.0)
    assert [round(p["wn"]) for p in t.peaks()] == have and "ir_own" not in t.st
    report.append("IR: an own band joins the list and the SI line at its local maximum and can be removed again: OK")


def limits(b, report):
    """HPLC: zwei Klicks setzen die Grenzen eines Peaks, ein Schritt; der erste allein ändert nichts."""
    from elucida.app.i18n import T
    w = b.win
    t = _tab(w, "hplc")
    k = next(k for k, c in enumerate(t.hover.curves) if c.get("uid") == t.current_entry()["uid"])
    spans = [(s["a"], s["b"]) for s in t.list_peaks.items()]
    hi = max(b_ for _a, b_ in spans)
    c = t.hover.curves[k]
    x = np.asarray(c["x"], float)
    fx = [float(np.searchsorted(x, hi + d * (x[-1] - hi)) / len(x)) for d in (0.3, 0.7)]
    n0 = len(w._undo)
    _click(t.canvas, _spot(t, k, fx[0]))
    pump(0.5)
    x0 = round(float(t.picker.chosen()[0]["x"][t.picker.chosen()[1]]), 3)
    t.picker.run("acts", 0)
    pump(0.6)
    assert len(w._undo) == n0 and t.pview["limit"][1] == x0 and [a[0] for a in t.picker.tools["acts"]] == [T("cancel")]
    _click(t.canvas, _spot(t, k, fx[1]))
    pump(0.5)
    x1 = round(float(t.picker.chosen()[0]["x"][t.picker.chosen()[1]]), 3)
    t.picker.run("acts", 0)
    assert _settle(w, n0) == 1
    assert [(s["a"], s["b"]) for s in t.list_peaks.items()] == spans + [(x0, x1)] and "limit" not in t.pview
    w.undo()
    pump(1.0)
    report.append("HPLC: two points on the curve set the limits of a peak, one undo step: OK")


def run(section, report, out, pub=None):
    b = None

    def bench():
        nonlocal b
        if b is None:
            b = Bench(Path(out) / "v210_hover", pub)
            b.win.open_project(b.prj, ask=False, recent=False)
            pump(0.5)
        return b
    try:
        with section:
            # v210 hover: Treffer und Wertefeld
            geometry(report)
        with section:
            # v210 hover: Namen, Striche, Versatz
            sticks_and_notes(report)
        with section:
            # v210 hover: Herkunft der Werte
            origin(bench(), report)
        with section:
            # v210 hover: Kurve wählen in jedem Tab
            select(bench(), report)
        with section:
            # v210 hover: Ausgabe, Ziehen, Texte unverändert
            untouched(bench(), report)
        with section:
            # v210 hover: Neubau der Oberfläche
            rebuilt(bench(), report)
        with section:
            # v210 hover: eigene Bande im IR
            own_bands(bench(), report)
        with section:
            # v210 hover: Integrationsgrenzen
            limits(bench(), report)
    finally:
        if b is not None:
            b.close()
