"""elucida/selftest_v202.py - Selbsttest-Gruppe „v202“: Speichern nach dem Bewegen der 3D-Ansichten, YAML mit numpy-Zahlen.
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
    finally:
        if b is not None:
            b.close()