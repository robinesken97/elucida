"""elucida/core/energy_draw.py - zweite x-Achse oben (Energie oder Wellenzahl) in Abbildungen mit Wellenlänge unten.

cfg["energy_axis"]: „eV“ oder „kK“ (10³ cm⁻¹), fehlt = keine. Rechnung und Teilstriche aus `energy_axis`; umgerechnet wird nur
die Teilung, nie die Intensität. Gezeichnet, bevor die Achsen eingepasst werden (`Figure._fit_axes` misst sie mit)."""
from __future__ import annotations

TITLE = {"eV": "photon energy [eV]", "kK": "wavenumber [10$^{3}$ cm$^{-1}$]"}


def _marks(ax, dst, size_pt):
    """Teilstriche, deren Zahlen sich nicht berühren: im UV liegen gleiche Energieschritte dichter beisammen."""
    from elucida.core import energy_axis as AX
    lo, hi = ax.get_xlim()
    for n in range(7, 1, -1):
        vals, pos = AX.ticks(lo, hi, "nm", dst, n)
        text = [f"{v:g}" for v in vals]
        px = sorted(zip(ax.transData.transform([(p, 0) for p in pos])[:, 0] if len(pos) else (), text))
        w = size_pt * ax.figure.dpi / 72
        if all(b[0] - a[0] > (0.3 * (len(a[1]) + len(b[1])) + 0.7) * w for a, b in zip(px, px[1:])):
            break
    return vals, text


def draw(F):
    """Zweite Achse an `F.ax` hängen (`F.sec_x`); ohne Vorgabe oder ohne Wellenlängen über null nichts."""
    F.sec_x = None
    cfg, ax = F.cfg, F.ax
    dst = cfg.get("energy_axis")
    if dst not in TITLE or min(ax.get_xlim()) <= 0:
        return
    from elucida.core import energy_axis as AX
    from elucida.core import uvvis as core
    size, sc = core.tick_size(cfg), cfg.get("scale", 1.0)
    vals, text = _marks(ax, dst, size)
    sec = F.sec_x = ax.secondary_xaxis("top", functions=AX.axis_functions("nm", dst))
    sec.set_xlim(*AX.convert(ax.get_xlim(), "nm", dst))       # sonst erst beim Zeichnen: das Einpassen mäße leere Striche
    sec.set_xticks(vals, text)
    sec.minorticks_off()
    sec.tick_params(axis="x", which="major", direction=cfg["tick_direction"], length=6 * sc, width=max(0.6, sc), labelsize=size)
    sec.set_xlabel(core.fmt_text(TITLE[dst], cfg), fontsize=core.axis_title_size(cfg))


def caption(own):
    """Satz für die Bildunterschrift (HTML) aus den Achsenvorgaben der Ansicht (FigureTab.axes_own); ohne zweite Achse ""."""
    dst = (own or {}).get("x2")
    if dst not in TITLE:
        return ""
    from elucida.core import energy_axis as AX
    from elucida.si.lines import methods_html
    return " " + methods_html(AX.methods_text(dst).replace("with E = hc/", "with `E` = `h``c`/"))
