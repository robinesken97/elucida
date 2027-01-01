"""elucida/core/band_position.py - Lage einer ε-Bande: gefunden auf der geglätteten Kurve (`uvvis.detect_peaks`), abgelesen am
Maximum der ungeglätteten Messung (seit 2.1; `cfg["band_pos"]` = „raw“). Ohne diesen Eintrag gilt für gespeicherte
Auswertungen weiter die Stelle auf der geglätteten Kurve („smooth“). Ohne Qt.
"""
from __future__ import annotations

import numpy as np

WINDOW_NM = 4            # so weit darf das Maximum neben der gefundenen Stelle liegen (das 7-nm-Mittel reicht 3 nm weit)
NOISE_FACTOR = 5.0       # nur ein Gewinn über das Fünffache des Rauschens verschiebt die Bande
NOISE_NM = 12            # Umgebung für das Rauschen (bei gröberem Messabstand sechs Punkte je Seite)


def noise(y):
    """Rauschen (1 σ) eines Stücks Spektrum aus den vierten Differenzen (glatte Banden fallen dabei weg), über den Median."""
    d = np.diff(np.asarray(y, float), 4)
    d = d[np.isfinite(d)]
    return float(np.median(np.abs(d)) / 0.6745 / np.sqrt(70.0)) if len(d) >= 5 else float("nan")


def _around(s, lam):
    """Messpunkte um λ für das Rauschen (Abstand mindestens 1 nm) -> (Abstand, Werte). Nie interpolierte Zwischenpunkte: auf
    einem feineren Raster als gemessen sähe das Rauschen viel kleiner aus."""
    x, o = np.asarray(s["x"], float), np.argsort(s["x"])
    x, y = x[o], np.asarray(s["y"], float)[o]
    gaps = np.diff(x)[np.diff(x) > 0]
    step = float(np.median(gaps)) if len(gaps) else 1.0
    k = max(1, int(round(1.0 / step)))                                # feiner gemessen: jeder k-te Punkt
    x, y, step = x[::k], y[::k], step * k
    near = np.abs(x - lam) <= max(NOISE_NM, 6 * step) + 1e-6
    return step, y[near]


def refine(lam, spectra, max_abs):
    """Gefundene Stelle -> (λ, „raw“ | „noise“ | „spike“ | „none“): Maximum der konzentriertesten Lösung, die im Fenster unter
    dem Cutoff bleibt. Es muss ein echtes Maximum im Fenster sein (nicht sein Rand), sich vom Rauschen abheben und mehr als
    einen Messpunkt breit sein, sonst bleibt die Stelle. „none“: keine Lösung geeignet oder kein Maximum im Fenster."""
    near = np.arange(lam - WINDOW_NM, lam + WINDOW_NM + 1.0)
    for s in sorted(spectra, key=lambda s: -s["c"]):
        part = np.interp(near, s["x"], s["y"], left=np.nan, right=np.nan)
        if not np.isfinite(part).all() or part.max() > max_abs:
            continue
        top = np.flatnonzero(part >= part.max())
        k = int(top[np.argmin(np.abs(top - WINDOW_NM))])              # gleich hohe Punkte (Anzeigestellen): der nächste
        if k == WINDOW_NM:
            return float(lam), "raw"
        if k in (0, len(part) - 1):
            return float(lam), "none"
        step, y = _around(s, lam)
        sig = noise(y)
        if not np.isfinite(sig) or part[k] - part[WINDOW_NM] <= NOISE_FACTOR * sig:
            return float(lam), "noise"
        h = np.interp(near[k] + step * np.arange(-2.0, 3.0), s["x"], s["y"])
        if h[0] - 2 * h[1] + h[2] > 0 and h[2] - 2 * h[3] + h[4] > 0:   # beidseits hohl: ein einzelner Punkt ragt heraus
            return float(lam), "spike"
        return float(near[k]), "raw"
    return float(lam), "none"


def place(found, spectra, cfg):
    """Gefundene Maxima nach `cfg["band_pos"]` -> (λ-Liste, Angaben für den Methodentext)."""
    info = {"mode": "raw" if cfg.get("band_pos") == "raw" else "smooth", "found": list(found), "at": {}, "how": {}}
    for p in found:
        lam, how = refine(p, spectra, cfg["max_abs_fit"]) if info["mode"] == "raw" else (p, "smooth")
        info["at"][p], info["how"][p] = lam, how
    return list(dict.fromkeys(info["at"].values())), info             # gleiches gemessenes Maximum (Plateau der Glättung): eine Bande


def text(info, cutoff, used):
    """Satz für den Methodentext (englisch): wie die Lage der benutzten automatischen Banden bestimmt wurde; used: ihre λ."""
    from elucida.core.uvvis import fmt_lam
    if not info:
        return ""
    used = {float(v) for v in used}
    auto = [p for p in info["found"] if info["at"][p] in used]
    shoulders = [v for v in info.get("shoulders") or [] if v in used]
    out = []
    curve = (f"combined spectrum (at each wavelength `A`/`c` of the most concentrated solution with `A` ≤ {cutoff:g}) after smoothing "
             "with a 7 nm moving average")
    if auto and info["mode"] == "raw":
        s = (f"Absorption maxima were located on the {curve}; each was then set to the maximum of the unsmoothed spectrum of the most "
             f"concentrated solution with `A` ≤ {cutoff:g} within ±{WINDOW_NM} nm")
        why = {"noise": f"the absorbance nowhere exceeded it by more than {NOISE_FACTOR:g} times the noise",
               "spike": "only a single data point exceeded it",
               "none": f"there is no such maximum with `A` ≤ {cutoff:g}"}
        for how, reason in why.items():
            kept = list(dict.fromkeys(fmt_lam(info["at"][p]) for p in auto if info["how"][p] == how))
            if kept:
                s += f"; at {_list(kept)} nm the position on the smoothed curve was kept, because {reason}"
        out.append(s + ".")
    elif auto:
        out.append(f"Absorption maxima were located on the {curve}, and their positions on this curve were used.")
    if shoulders:
        out.append(f"Shoulders and weak bands ({_list([fmt_lam(v) for v in shoulders])} nm) were taken from minima of the second derivative of "
                   + ("this curve." if auto else f"the {curve}."))
    own = sorted(used - {info["at"][p] for p in info["found"]} - set(info.get("shoulders") or []))
    if own:
        out.append(f"The wavelength{'s' if len(own) > 1 else ''} {_list([fmt_lam(v) for v in own])} nm "
                   f"{'were' if len(own) > 1 else 'was'} chosen manually.")
    return " ".join(out)


def _list(xs):
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def changes(old, new, show):
    """Zwei Auswertungen derselben Serie (cfg, Ergebnisse), früher und neu -> [(λ alt, ε alt, λ neu, ε neu)] als Text, nur wo
    sich eine angezeigte Zahl ändert; show(r) -> ε-Text einer Zeile."""
    from elucida.core.uvvis import fmt_lam
    at, rows = (new[0].get("_band_pos") or {}).get("at") or {}, {float(r["lam"]): r for r in new[1]}
    out = []
    for r in old[1]:
        lam = float(r["lam"])
        r2 = rows.get(float(at.get(lam, lam)))
        a = (fmt_lam(lam), show(r))
        b = (fmt_lam(r2["lam"]), show(r2)) if r2 is not None else ("–", "–")
        if a != b:
            out.append((*a, *b))
    return out


def move_keys(st, at):
    """Einstellungen einer Serie, die an der Lage einer Bande hängen (Platz und Text des Labels, Grenze, ausgeblendet), an
    die neue Lage mitnehmen. at: {alt: neu}."""
    pairs = {p: q for p, q in at.items() if p != q}
    if not pairs:
        return
    first = {q: p for p, q in reversed(at.items())}           # zwei alte Lagen derselben Bande: das Label der ersten zählt
    twice = {f"label_{p:g}" for p, q in at.items() if first[q] != p}
    names = {f"label_{p:g}": f"label_{q:g}" for p, q in pairs.items()}
    nums = {str(int(round(p))): str(int(round(q))) for p, q in pairs.items()}
    def moved(d):                                             # Lagen: je Bildgröße ein Eintrag (ganz alte: flach)
        return {names.get(k, k): moved(v) if isinstance(v, dict) else v for k, v in d.items() if k not in twice}
    for key in ("layout", "label_over"):
        if st.get(key):
            st[key] = moved(st[key])
    if st.get("band_cutoff"):
        st["band_cutoff"] = {nums.get(str(k), str(k)): v for k, v in st["band_cutoff"].items()}
    if st.get("band_hidden"):
        hid = {int(k) for k in st["band_hidden"]}             # ausgeblendet bleibt sie nur, wenn es alle alten Lagen waren
        shown = {int(round(q)) for p, q in at.items() if int(round(p)) not in hid}
        st["band_hidden"] = sorted({int(nums.get(str(k), k)) for k in hid} - shown)
