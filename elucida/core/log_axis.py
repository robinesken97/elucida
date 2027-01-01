"""elucida/core/log_axis.py - logarithmische y-Achse für Abbildungen, die linear rechnen (Platzsuche, Beschneiden): gezeichnet wird
log10(y), die Teilstriche stehen auf Zehnerpotenzen und heißen auch so."""
from __future__ import annotations

import math

import numpy as np


def log10(y):
    """log10(y); Werte ≤ 0 haben keinen Logarithmus und fehlen (NaN)."""
    y = np.asarray(y, float)
    out = np.full(y.shape, np.nan)
    ok = np.isfinite(y) & (y > 0)
    out[ok] = np.log10(y[ok])
    return out


def ticks(ax, ylim):
    """Teilstriche bei 10^n, kleine bei 2 … 9 · 10^n."""
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter
    lo, hi = sorted(ylim)
    n = range(math.floor(lo), math.ceil(hi) + 1)
    step = max(1, math.ceil((hi - lo) / 8))
    ax.yaxis.set_major_locator(FixedLocator([k for k in n if k % step == 0]))
    ax.yaxis.set_minor_locator(FixedLocator([k + math.log10(m) for k in n for m in range(2, 10)] if step == 1 else list(n)))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _p: f"$\\mathregular{{10^{{{v:.0f}}}}}$"))
    ax.yaxis.set_minor_formatter(NullFormatter())
