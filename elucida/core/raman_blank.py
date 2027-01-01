"""
elucida/core/raman_blank.py - Leerwert eines Raman-Spektrums (Wasser, Küvette, Fenster): zeigen, abziehen, gleiche Banden nennen.

Abgezogen wird I = I_Probe − f·I_Leerwert auf dem Raster der Probe. f ist 1, eingetippt oder aus einem Bereich bestimmt, in dem nur
der Leerwert eine Bande hat: kleinste Quadrate I_Probe = f·I_Leerwert + a + b·ν̃ über alle Punkte des Bereichs (a + b·ν̃: ebener
Untergrund). Das Ergebnis darf negativ werden und wird nie abgeschnitten, geglättet oder skaliert; die Rohdaten bleiben.
Gleiches Raster (alle Stellen auf ein Hundertstel des Punktabstands gleich): Punkt für Punkt. Sonst nur auf ausdrücklichen Wunsch
linear interpoliert und nur im gemeinsamen Bereich, nie darüber hinaus. Verschiedene Anregungswellenlängen: kein Abzug (Fluoreszenz,
ν⁴-Faktor und Resonanz ändern die Intensitäten verschieden).
Eine Bande der Probe gilt als „auch im Leerwert“, wenn ihr Maximum höchstens ein Zehntel der Halbwertsbreite (mindestens 4 cm⁻¹, der
Mindestabstand der Peaksuche) neben einem Maximum des Leerwerts liegt (gleiche Schwelle der Peaksuche). Das sagt nur, dass dort auch der Leerwert streut, nicht, woher die Bande kommt.

Zustand `irms["ram_bg"]`, nur nach dem Laden vorhanden: file, exc [nm], show, sub, how „one“|„hand“|„range“, factor, lo, hi, interp.
"""
from __future__ import annotations

import numpy as np

from elucida.core import tables as TBL
from elucida.core.calc_common import Refused, note, plain, positive, sig

SAME_GRID = 0.01                                              # größte Abweichung der Stellen, Anteil des Punktabstands
SAME_EXC = 0.5                                                # nm: darunter gelten zwei Anregungen als gleich (785 und 785.2)
LEAST = 8                                                     # Punkte im Bereich für den Faktor
NEAR = 4.0                                                    # cm⁻¹: so dicht beieinander gelten zwei Maxima als dieselbe Stelle
WEAK = 0.9                                                    # erklärter Anteil, darunter Hinweis


def clean(sp):
    """Endliche Punkte, aufsteigend, jede Stelle einmal."""
    x, y = np.asarray(sp["wn"], float), np.asarray(sp["y"], float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, i = np.unique(x[ok], return_index=True)
    return x, y[ok][i]


def on_grid(sample, blank, interp=False):
    """Leerwert auf dem Raster der Probe -> (x, Probe, Leerwert, interpoliert?, weggefallene Punkte). Andere Raster ohne interp: Ablehnung."""
    (x, y), (bx, by) = clean(sample), clean(blank)
    if len(x) < LEAST or len(bx) < LEAST:
        raise Refused("rb_short", n=LEAST)
    step = float(np.median(np.diff(x)))
    lo, hi = max(x[0], bx[0]), min(x[-1], bx[-1])
    sel, bsel = (x >= lo - SAME_GRID * step) & (x <= hi + SAME_GRID * step), (bx >= lo - SAME_GRID * step) & (bx <= hi + SAME_GRID * step)
    if sel.sum() < LEAST:
        raise Refused("rb_apart")
    if sel.sum() == bsel.sum() and np.abs(x[sel] - bx[bsel]).max() <= SAME_GRID * step:
        return x[sel], y[sel], by[bsel], False, int((~sel).sum())
    if not interp:
        raise Refused("rb_grid")
    return x[sel], y[sel], np.interp(x[sel], bx, by), True, int((~sel).sum())


def factor_in_range(x, y, b, lo, hi):
    """f aus I_Probe = f·I_Leerwert + a + b·ν̃ im Bereich -> (f, Anteil der Streuung um die Gerade, den der Leerwert erklärt)."""
    lo, hi = sorted((float(lo), float(hi)))
    s = (x >= lo) & (x <= hi)
    if s.sum() < LEAST:
        raise Refused("rb_range_short", n=LEAST)
    line = np.column_stack([np.ones(s.sum()), (x[s] - x[s].mean()) / (np.ptp(x[s]) or 1.0)])
    flat = lambda v: v - line @ np.linalg.lstsq(line, v, rcond=None)[0]                                         # noqa: E731
    ry, rb = flat(y[s]), flat(b[s])                           # beide ohne Gerade: die Steigung ist dieselbe wie in der gemeinsamen Anpassung
    if not rb @ rb > 0 or not ry @ ry > 0:
        raise Refused("rb_range_flat")
    f = float(rb @ ry / (rb @ rb))
    if not f > 0:
        raise Refused("rb_range_negative")
    return f, 1.0 - float(np.sum((ry - f * rb) ** 2) / (ry @ ry))


def subtract(sample, blank, opts, exc=None):
    """-> dict(wn, y, sample, blank, factor, share, interp, cut, warnings); Ablehnung (`Refused`), wenn kein Abzug zulässig ist."""
    o, warn = opts or {}, []
    be = o.get("exc")
    if exc and be and abs(float(exc) - float(be)) > SAME_EXC:
        raise Refused("rb_laser", a=plain(exc), b=plain(be))
    if not exc or not be:
        warn.append(note("rb_laser_open"))
    x, y, b, interp, cut = on_grid(sample, blank, bool(o.get("interp")))
    how, share = o.get("how") or "one", None
    if how == "range":
        if o.get("lo") is None or o.get("hi") is None:
            raise Refused("rb_range_open")
        f, share = factor_in_range(x, y, b, o["lo"], o["hi"])
        if share < WEAK:
            warn.append(note("rb_weak", p=f"{100 * share:.0f}"))
    elif how == "hand":
        if o.get("factor") is None:
            raise Refused("rb_factor_open")
        f = positive("rb_factor", o["factor"])
    else:
        f = 1.0
    return dict(wn=x, y=y - f * b, sample=y, blank=b, factor=f, share=share, interp=interp, cut=cut, how=how, warnings=warn,
                span=(float(x[0]), float(x[-1])), exc=be)


def shared(peaks, blank_peaks):
    """Gerundete Lagen der Banden, deren Maximum mit einem des Leerwerts zusammenfällt."""
    return {round(p["wn"]) for p in peaks if any(abs(p["wn"] - q["wn"]) <= max(NEAR, q["width"] / 10) for q in blank_peaks)}


def factor_text(r):
    return "1" if r["how"] == "one" else plain(r["factor"]) if r["how"] == "hand" else sig(r["factor"], 4)


@TBL.marks
def methods_text(r, opts, exc=None):
    """Englischer Methodentext zum Abzug mit den benutzten Werten."""
    f = factor_text(r)
    t = [f"The Raman spectrum of a blank was subtracted from that of the sample (`I` = `I`_sample − `f`·`I`_blank, `f` = {f}"
         + (", fixed" if r["how"] == "one" else ", set by hand" if r["how"] == "hand" else "") + ")."]
    a, b = exc, opts.get("exc")
    t.append(f"Both spectra were recorded with excitation at {plain(a)} nm." if a and b else
             "Whether both spectra were recorded with the same excitation wavelength was not verified.")
    if r["how"] == "range":
        lo, hi = sorted((opts["lo"], opts["hi"]))
        t.append(f"The factor was determined by linear least squares between {plain(lo)} and {plain(hi)} cm-1, a range chosen because only the blank has a band there, "
                 "with the intensity of the sample described as `f` times that of the blank plus a straight line.")
    if r["interp"]:
        t.append("The blank was interpolated linearly onto the wavenumber grid of the sample.")
    if r["cut"]:
        t.append(f"Only the common range of both spectra ({plain(round(r['span'][0], 1))}–{plain(round(r['span'][1], 1))} cm-1) is used.")
    t.append("No other baseline correction, smoothing or clipping was applied; negative values were kept.")
    return " ".join(t)


def caption_part(r, opts):
    """Zusatz der Bildunterschrift (HTML)."""
    t = f"a blank was subtracted (factor {factor_text(r)}"
    if r["how"] == "range":
        lo, hi = sorted((opts["lo"], opts["hi"]))
        t += f", determined between {plain(lo)} and {plain(hi)} cm<sup>−1</sup>"
    return t + (", interpolated linearly onto the grid of the sample" if r["interp"] else "") + ")"
