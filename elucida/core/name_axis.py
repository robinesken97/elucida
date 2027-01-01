"""elucida/core/name_axis.py - x-Achse mit Namen statt Zahlen: cfg["x_names"] = [(x, Text)]. Breitere Namen als ihr Platz werden am
Leerzeichen umgebrochen und notfalls kleiner gesetzt, nie abgeschnitten oder gedreht."""
from __future__ import annotations

from elucida.core import uvvis as core


def _wrapped(text, fits):
    """Text an Leerzeichen so umbrechen, dass jede Zeile passt (ein zu langes Wort bleibt ganz)."""
    lines = []
    for part in str(text).split("\n"):
        line = ""
        for w in part.split(" "):
            if line and not fits(line + " " + w):
                lines.append(line)
                line = w
            else:
                line = f"{line} {w}" if line else w
        lines.append(line)
    return "\n".join(lines)


def ticks(F):
    ax, cfg = F.ax, F.cfg
    xs, texts = zip(*cfg["x_names"])
    ax.minorticks_on()
    ax.xaxis.set_minor_locator(_null())
    ax.set_xticks(xs)
    ax.tick_params(axis="x", which="both", bottom=False)
    size = core.axis_title_size(cfg)
    x0, x1 = ax.get_xlim()
    gap = min((b - a for a, b in zip(sorted(xs), sorted(xs)[1:])), default=x1 - x0)
    room = 0.94 * gap / (x1 - x0) * ax.get_window_extent().width
    rend = F.fig.canvas.get_renderer()

    def width(text):
        t = ax.text(0, 0, core.fmt_text(text, cfg), fontsize=size)
        w = t.get_window_extent(rend).width
        t.remove()
        return w
    shown = [_wrapped(t, lambda s: width(s) <= room) for t in texts]
    wide = max(width(t) for t in shown)
    ax.set_xticklabels([core.fmt_text(t, cfg) for t in shown], fontsize=size * min(1.0, room / wide) if wide else size)


def _null():
    from matplotlib.ticker import NullLocator
    return NullLocator()
