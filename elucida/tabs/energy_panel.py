"""Zeile „Zweite Achse“ in der Karte „Achsen“ der Tabs mit Wellenlänge unten (UV-Vis, TD-DFT, Fluoreszenz): Energie in eV oder
Wellenzahl oben am Bild (`core.energy_draw`). Zustand `st["axes"][Ansicht]["x2"]`, fehlt = keine."""
from elucida.app import panel as P
from elucida.app.i18n import T

UNITS = (("", "pan_x2_off"), ("eV", "pan_x2_ev"), ("kK", "pan_x2_kk"))


def second_axis_row(tab, t):
    sel = P.Select(None, P.WIDE_W)
    sel.set_items([(T(k), u) for u, k in UNITS])
    sel.setToolTip(T("pan_x2_tip"))
    sel.picked.connect(lambda u: tab.set_axis("x2", u or None))
    sel.pull = lambda *_: sel.show_data(tab.axes_own().get("x2") or "")
    tab._x2_row = t.field(T("pan_x2"), sel, tip=T("pan_x2_tip"))


def sync_second_axis(tab):
    """Nur bei der Abbildung des Tabs: auf einer Seite mit eigenem Bild blendet der Rahmen die Zeile aus, danach kommt sie wieder."""
    tab._x2_row.setVisible(tab.page_fig is None)
