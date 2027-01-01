"""elucida/formats/bruker_dosy.py - Pseudo-2D-Diffusionsmessung (TopSpin): `ser` mit einem FID je Gradientenstufe und `difflist`.

`difflist` enthält je Zeile den wirksamen Gradienten (σ·g, G/cm), siehe `core.dosy`. Gelesen wird nur, was eindeutig ist: Zahl der
Gradienten = TD(F1), bekanntes Pulsprogramm (`core.dosy.PROGRAMS`), bekannte Gradientenform; alles andere wird mit Grund abgelehnt.
Zeiten: D20 = Δ, P30 = δ bzw. δ/2 (bipolar). Die Pause τ nennt das Handbuch nicht als Parameter: sie bleibt offen, D16 steht im Hinweis.
Jeder FID wird gleich verarbeitet (LB, Nullfüllung, Phase der ersten Stufe, Polynom-Basislinie 5. Grades je Stufe); die Werte stehen
im Zustand (`proc`) und im Methodentext."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from elucida.core import dosy as DO
from elucida.core.calc_common import Refused
from elucida.formats import bruker_nmr as BN
from elucida.formats.topspin import read_jcamp_params

_CACHE = {}                                                    # Ordner, Stand, Verarbeitung -> gerechnete Stufen (die letzten zwei)


def folder(path):
    """Gewählter Ordner (oder eine Datei darin) -> Experimentordner mit ser und difflist, sonst Ablehnung."""
    d = Path(path)
    d = d if d.is_dir() else d.parent
    if not (d / "ser").is_file() or not (d / "acqus").is_file() or not (d / "acqu2s").is_file():
        raise Refused("nc_ser_kind", p=d.name)
    if not (d / "difflist").is_file():
        raise Refused("nc_ser_list", p=d.name)
    return d


def gradients(d, n):
    """Zahlen aus difflist (G/cm); ihre Zahl muss zu den aufgenommenen Stufen passen."""
    try:
        g = [float(x) for x in (Path(d) / "difflist").read_text(encoding="utf-8", errors="replace").split()]
    except ValueError:
        raise Refused("nc_ser_numbers") from None
    if len(g) != n:
        raise Refused("nc_ser_difflist", n=len(g), m=n)
    if not np.all(np.isfinite(g)) or min(g) < 0:
        raise Refused("nc_ser_numbers")
    return np.array(g)


def parameters(d):
    """Angaben der Messung für den Zustand (`nmr_calc_eval.dosy`): dict(unit, gradient, shape, seq, delta, Delta, nucleus, T, d16),
    d16 [ms] nur für den Hinweis auf die Pause. Unbekanntes Programm: Ablehnung; unbekannte Form: bleibt offen (shape None)."""
    a = read_jcamp_params(Path(d) / "acqus")
    bip = DO.program(a.get("PULPROG"))
    try:
        shape = DO.shape_name((a.get("GPNAM") or [""] * 7)[6])
    except Refused:
        shape = None
    at = lambda key, k: float((a.get(key) or [])[k])                                                            # noqa: E731
    try:
        delta, Delta, d16 = at("P", 30) * 1e-3 * (2 if bip else 1), at("D", 20) * 1e3, at("D", 16) * 1e3
        T = float(a.get("TE") or 0)
    except (IndexError, ValueError, TypeError):
        raise Refused("nc_ser_times") from None
    if not (delta > 0 and Delta > 0):
        raise Refused("nc_ser_times")
    return dict(unit="Gcm", gradient="effective", shape=shape, seq="bipolar" if bip else "monopolar", delta=round(delta, 6),
                Delta=round(Delta, 6), nucleus=str(a.get("NUC1") or "").strip("<>"), T=round(T, 2) if T > 100 else None, d16=round(d16, 6))


def spectra(d, proc=None):
    """Alle Stufen verarbeitet -> dict(ax [ppm, unkalibriert], rows [Stufen × Punkte], g [G/cm], proc = dict(lb, si, ph), sf, nucleus,
    solvent). proc: benutzte Werte aus dem Zustand; ohne sie die Vorgaben und die Phase der ersten Stufe."""
    from elucida.core import nmr_analysis as NA, nmr_defaults as ND, nmr_proc as NP      # hier: core importiert formats
    d = Path(d)
    key = str(d), tuple((d / n).stat().st_mtime_ns for n in ("ser", "difflist", "acqus")), repr(proc)
    if key in _CACHE:
        return _CACHE[key]
    fids, a, a2 = BN.read_ser(d)
    g = gradients(d, len(fids))
    nuc = str(a.get("NUC1") or "").strip("<>")
    v = ND.values(a, nuc, proc)
    p = ND.params(a, v)
    why = ND.refusal(a, p)
    if why:
        raise ValueError(", ".join(why))
    raw = [NP.process_1d(f, a, p, d.name) for f in fids]
    hz = p["SW_p"] / v["si"]
    first = raw[int(np.argmin(g))]                                # kleinster Gradient = stärkstes Signal
    ph = (proc or {}).get("ph") or [round(float(x), 2) for x in NA.autophase(first, hz, NA.phase_limits(nuc))]
    turn = np.exp(-1j * np.deg2rad(ph[0] + ph[1] * np.arange(v["si"]) / v["si"]))
    ax = NA.axis_uncalibrated(a, p)
    rows = np.array([NA.baseline((s * turn).real, hz, ax)[0] for s in raw])
    r = dict(ax=ax, rows=rows, aq=a["TD"] / 2 / a["SW_h"], g=g, proc=dict(lb=v["lb"], si=v["si"], ph=list(ph)), sf=float(a["BF1"]), nucleus=nuc,
             solvent=str(a.get("SOLVENT") or "").strip("<>"), first=int(np.argmin(g)))
    while len(_CACHE) > 1:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = r
    return r


def signals(r):
    """Vorschlag der Bereiche [(lo, hi)] (unkalibriert) aus der Stufe mit dem kleinsten Gradienten."""
    from elucida.core import nmr_analysis as NA
    y = r["rows"][r["first"]]
    ms = NA.multiplets(y, r["ax"], r["sf"], aq=r["aq"])
    least = 0.01 * max((m["area"] for m in ms), default=0.0)         # unter 1 % der größten Fläche: kein brauchbarer Abfall
    return [[round(m["int_lo"], 4), round(m["int_hi"], 4)] for m in ms if m["area"] >= least]


def shift(r):
    """Referenzierung (ppm) über das Restsignal des Lösungsmittels, 0 wenn es nicht sicher zu finden ist."""
    from elucida.core import nmr_analysis as NA
    f = NA.suggest_reference(r["rows"][r["first"]], r["ax"], r["nucleus"], r["solvent"], r["sf"])
    return round(f["ref"] - f["found"], 4) if f.get("found") is not None else 0.0


def intensities(part):
    """(Gradienten, [Flächen je Bereich], [Name]) für `nmr_calc_eval.dosy`; part: ser, ranges, proc, ref."""
    from elucida.core import nmr_analysis as NA
    r, ref = spectra(part["ser"], part.get("proc")), part.get("ref") or 0.0
    rs = part.get("ranges") or []
    areas = np.array([NA.integrate(y, r["ax"], rs) for y in r["rows"]]) if rs else np.empty((len(r["rows"]), 0))
    return r["g"], [areas[:, k] for k in range(len(rs))], [f"{(lo + hi) / 2 + ref:.2f} ppm" for lo, hi in rs]


def make_test(d, lines, g, D, td=8192, bf1=500.13, sw_ppm=12.0, o1p=5.0, grpdly=68.0, delta=3.0, Delta=60.0, tau=0.2, pulprog="ledbpgp2s",
              shape="SMSQ10.100", noise=2e-4, seed=11):
    """Erfundene Pseudo-2D-Messung: lines [(δ, Fläche, Breite Hz)], g [G/cm], D je Linie [m² s⁻¹]. Keine Messdaten. -> Ordner"""
    d = Path(d)
    sfo1, n = bf1 * (1 + o1p * 1e-6), td // 2
    sw = sw_ppm * sfo1
    k = np.arange(n) - grpdly
    b = DO.b_values(np.asarray(g) * 0.01, delta * 1e-3, Delta * 1e-3, DO.program(pulprog), DO.shape_name(shape), "effective", tau * 1e-3)
    each = [A * np.exp(2j * np.pi * (x - o1p) * bf1 * k / sw - np.pi * w * np.maximum(k, 0) / sw + 1j * np.pi * grpdly) * (k >= 0) for x, A, w in lines]
    rng = np.random.default_rng(seed)
    rows = np.array([sum(e * np.exp(-Di * bi) for e, Di in zip(each, D)) for bi in b])
    rows = rows + noise * np.abs(rows).max() * (rng.normal(size=rows.shape) + 1j * rng.normal(size=rows.shape))
    DD, P, names = [0.0] * 64, [0.0] * 64, [""] * 32
    DD[16], DD[20], P[30], names[6] = tau * 1e-3, Delta * 1e-3, delta * 1e3 / (2 if DO.program(pulprog) else 1), shape
    acq = dict(TD=td, DTYPA=2, BYTORDA=0, SW_h=sw, SW=sw_ppm, SFO1=sfo1, BF1=bf1, GRPDLY=grpdly, NBL=1, FnTYPE=0, AQ_mod=3, DIGMOD=1,
               PULPROG=f"<{pulprog}>", NUC1="<1H>", SOLVENT="<CDCl3>", TE=298.2)
    BN._write_par(d / "acqus", acq)
    BN._write_par(d / "acqu2s", dict(TD=len(b), SFO1=sfo1, BF1=bf1, NUC1="<1H>"))
    text = (d / "acqus").read_text(encoding="latin-1").replace("##END=", "")
    for key, vals in (("D", DD), ("P", P)):
        text += f"##${key}= (0..63)\n" + " ".join(f"{x:g}" for x in vals) + "\n"
    text += "##$GPNAM= (0..31)\n" + " ".join(f"<{x}>" for x in names) + "\n##END=\n"
    (d / "acqus").write_text(text, encoding="latin-1")
    (d / "difflist").write_text("\n".join(f"{x:.3f}" for x in g) + "\n", encoding="ascii")
    raw = np.empty((len(rows), td))
    raw[:, 0::2], raw[:, 1::2] = rows.real * 1e5, rows.imag * 1e5
    raw.astype("<f8").tofile(d / "ser")
    return d
