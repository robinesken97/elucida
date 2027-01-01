"""elucida/selftest_calc.py - Selbsttest-Gruppe „calc“: Rechenkerne ohne Oberfläche (elucida/core: cell_efficiency, qnmr, dosy,
evans, quantum_yield, binding, eyring, electrolysis, chromatography, thermal, energy_axis).

Je Modul ein Abschnitt: analytisch bekannte Fälle, verrauschte erfundene Daten mit bekannter Antwort, Grenz- und Fehlfälle; Fits
zusätzlich über einen zweiten, unabhängigen Rechenweg (steht je Prüfung dabei). Läuft ohne Fenster in wenigen Sekunden, auch
allein: python -m elucida.selftest_calc. Alle Daten sind erfunden; Meldungen nur cp1252.
"""
from __future__ import annotations

import math
import re

import numpy as np

from elucida.app import i18n
from elucida.core import binding as BI
from elucida.core import calc_texts as CT
from elucida.core import cell_efficiency as CE
from elucida.core import chromatography as CH
from elucida.core import dosy as DO
from elucida.core import electrolysis as EL
from elucida.core import energy_axis as AX
from elucida.core import evans as EV
from elucida.core import eyring as EY
from elucida.core import qnmr as QN
from elucida.core import quantum_yield as QY
from elucida.core import thermal as TH
from elucida.core.calc_common import (FARADAY, H_PLANCK, K_B, MU_B, N_A, R_GAS, Refused, levenberg, line_fit, note_text, pm,
                                      propagate, sig)


def near(a, b, rel=1e-9, abs_=0.0):
    assert abs(a - b) <= max(rel * abs(b), abs_), (a, b)


def refused(key, f, *a, **k):
    """f muss mit genau diesem Schlüssel ablehnen; der Text entsteht in beiden Sprachen und verschieden."""
    try:
        r = f(*a, **k)
    except Refused as ex:
        assert ex.key == "calc_" + key, (ex.key, key)
        old, out = i18n.get_lang(), []
        for lang in ("de", "en"):
            i18n.set_lang(lang)
            out.append(str(ex))
        i18n.set_lang(old)
        assert out[0] != out[1] and "calc_" not in "".join(out) and "{" not in "".join(out), out
        return out
    raise AssertionError(f"not refused ({key}): {r}")


def keys(r):
    out = [k.removeprefix("calc_") for k, _ in r["warnings"]]
    assert all("calc_" not in note_text(w) and "{" not in note_text(w) for w in r["warnings"])
    return out


def text_ok(t, *parts):
    """Methodentext: genannte Bausteine, kein Programmname, keine Markierung und keine leeren Werte."""
    assert "elucida" not in t.lower() and "`" not in t and "None" not in t and not re.search(r"\b(nan|inf)\b", t), t
    for p in parts:
        assert p in t, (p, t)
    return t


# ---------------------------------------------------------------------------- Unterbau
def check_common():
    # Gerade mit Kovarianz: gegen core.linfit (se) und Normalgleichungen (Kovarianz)
    from elucida.core import uvvis as core
    rng = np.random.default_rng(1)
    x = np.linspace(2, 9, 11)
    y = 3.0 - 0.7 * x + rng.normal(0, 0.05, len(x))
    f, g = line_fit(x, y), core.linfit(x, y)
    near(f["b"], g["slope"]), near(f["a"], g["intercept"]), near(math.sqrt(f["cov"][1, 1]), g["se_slope"], 1e-8)
    near(math.sqrt(f["cov"][0, 0]), g["se_intercept"], 1e-8), near(f["r2"], g["r2"])
    X = np.column_stack([np.ones_like(x), x])
    assert np.allclose(f["cov"], f["s2"] * np.linalg.inv(X.T @ X), rtol=1e-9)
    w = rng.uniform(0.5, 3, len(x))
    q = line_fit(x, y, w)
    c = np.linalg.solve(X.T @ (w[:, None] * X), X.T @ (w * y))
    near(q["a"], c[0], 1e-8), near(q["b"], c[1], 1e-8)
    r = levenberg(lambda p: p[0] + p[1] * x - y, [0.0, 0.0], [1.0, 1.0])            # LM auf derselben Geraden
    assert r["ok"] and np.allclose(r["p"], [f["a"], f["b"]], rtol=1e-8) and np.allclose(r["cov"], f["cov"], rtol=1e-6)
    bad = levenberg(lambda p: (p[0] + p[1]) * x - y, [1.0, 1.0])                    # entartet: keine Unsicherheit
    assert not bad["ok"]
    v, u, parts, miss = propagate(lambda d: d["a"] * d["b"] / d["c"], {"a": 2.0, "b": 3.0, "c": 4.0}, {"a": 0.02, "b": 0.06})
    near(v, 1.5), near(u, 1.5 * math.hypot(0.01, 0.02), 1e-6)
    assert set(parts) == {"a", "b"} and miss == ["c"] and propagate(lambda d: d["a"], {"a": 1.0}, {})[1] is None
    assert (sig(0.012345), sig(1234.5), sig(-2.5e-7), sig(0)) == ("0.0123", "1230", "−2.50 × 10^-7", "0")
    assert pm(1.2345, 0.041) == "1.23 ± 0.04" and pm(6.5e-10, 1.2e-11) == "(6.50 ± 0.12) × 10^-10", pm(6.5e-10, 1.2e-11)
    for k, v in CT.TEXTS.items():                                               # beide Sprachen, gleiche Platzhalter
        assert len(v) == 2 and all(v) and set(re.findall(r"{(\w+)}", v[0])) == set(re.findall(r"{(\w+)}", v[1])), k
        assert i18n.TEXTS[k] == v, k


# ---------------------------------------------------------------------------- 11 Achse
def check_axis():
    near(float(AX.convert(400.0, "nm", "eV")), 3.09960495, 1e-8)
    near(float(AX.convert(400.0, "nm", "kK")), 25.0)
    near(float(AX.convert(1.0, "eV", "kK")), 8.065544, 1e-6)                    # 1 eV = 8065.544 cm-1 (CODATA)
    x = np.linspace(200, 1100, 50)
    for u in AX.UNITS:
        for v in AX.UNITS:
            assert np.allclose(AX.convert(AX.convert(x, "nm", u), u, v), AX.convert(x, "nm", v), rtol=1e-12)
    assert np.isnan(AX.convert([0.0, -5.0], "nm", "eV")).all()
    refused("axis_unit", AX.convert, 1.0, "nm", "THz")
    refused("axis_range", AX.ticks, 0, 500, "nm", "eV")
    for lo, hi, u in ((250, 800, "eV"), (250, 800, "kK"), (380, 420, "eV"), (300, 1100, "kK")):
        v, pos = AX.ticks(lo, hi, "nm", u)
        assert 3 <= len(v) <= 6 and pos.min() >= lo - 1e-6 and pos.max() <= hi + 1e-6, (lo, hi, u, v)
    # am Bild: die zweite Achse liegt dort, wo die Umrechnung sie verlangt; die Kurve bleibt gleich
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    fig = Figure()
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    y = np.exp(-((x - 500) / 40) ** 2)
    line, = ax.plot(x, y)
    ax.set_xlim(300, 900)
    sec = ax.secondary_xaxis("top", functions=AX.axis_functions("nm", "eV"))
    fig.canvas.draw()
    for nm in (300, 450, 620, 900):                                            # Lage in Pixeln: E steht über seinem λ
        near(sec.transData.transform((float(AX.convert(nm, "nm", "eV")), 0))[0], ax.transData.transform((nm, 0))[0], abs_=0.01)
    assert np.array_equal(line.get_ydata(), y)
    text_ok(AX.methods_text("kK"), "wavenumber", "intensities were not rescaled")


# ---------------------------------------------------------------------------- 1 H-Zelle
def _half(cycle, kind, hours, I, E0, E1, n=400, noise=0.0, seed=0):
    """E linear von E0 nach E1 bei konstantem Strom: Q = I·t, Ē = (E0 + E1)/2 exakt."""
    t = np.linspace(0, hours * 3600, n) + cycle * 1e5
    E = np.linspace(E0, E1, n) + np.random.default_rng(seed).normal(0, noise, n)
    s = 1 if kind == "charge" else -1
    return {"cycle": cycle, "kind": kind, "t_s": t, "E": E, "I": np.full(n, s * I), "charge_C": I * hours * 3600}


def check_cell():
    h = [_half(1, "charge", 1.2, 0.01, 1.2, 1.6), _half(1, "discharge", 0.8, 0.01, 1.3, 0.9),
         _half(2, "charge", 1.0, 0.01, 1.2, 1.6), _half(2, "discharge", 0.95, 0.01, 1.3, 0.9),
         _half(3, "charge", 1.0, 0.01, 1.2, 1.6), _half(3, "discharge", 0.90, 0.01, 1.3, 0.9),
         _half(4, "charge", 1.0, 0.01, 1.2, 1.6)]
    rows = CE.cycle_efficiencies(h, "cell", skipped=[1])
    r = rows[1]
    near(r["ve"], 100 * 1.1 / 1.4), near(r["ce"], 95.0), near(r["ee"], 95.0 * 1.1 / 1.4)
    near(r["discharge"]["W"], 0.01 * 0.95 * 3600 * 1.1)
    for q in rows[:3]:
        near(q["ee"], q["ce"] * q["ve"] / 100, 1e-12)
    assert rows[3]["ee"] is None and rows[3]["why"][0] == "calc_half_missing" and not rows[0]["counted"]
    s = CE.summary(rows, "cell")
    assert s["cycles"] == [2, 3] and s["skipped"] == [1] and s["failed"] == [4], s
    near(s["ee"]["mean"], 92.5 * 1.1 / 1.4)
    # dieselben Zyklen und dieselbe Coulomb-Effizienz wie der Tab H-Cell (Rechnung aus der Kapazitätstabelle)
    from elucida.tabs import hcell as HC
    tab = HC.cycle_rows(h)
    ts = HC.summary(tab, [dict(x, end_s=1.0) for x in h], skip_first=True)
    assert [q["cycle"] for q in tab if q["ce"] is not None] == [q["cycle"] for q in rows if q["ce"] is not None]
    assert ts["skipped"] == 1 and np.allclose([q["ce"] for q in tab[:3]], [q["ce"] for q in rows[:3]], rtol=1e-9)
    near(ts["ce_mean"], s["ce"]["mean"])
    assert CE.last_aborted([1, 2, 3, 4], 7, 50) == 4 and CE.last_aborted([1, 2], 4, 2) is None and CE.last_aborted([], 0, 5) is None
    # verrauscht, gekrümmt, ungleiches Zeitraster: gegen das analytische Integral
    rng = np.random.default_rng(3)
    t = np.sort(rng.uniform(0, 3600, 3000))
    t[0], t[-1] = 0, 3600
    E = 1.2 + 0.4 * (t / 3600) ** 3
    q = CE.half_cycle(t, E + rng.normal(0, 0.002, len(t)), np.full(len(t), 0.02), 72.0)
    near(q["E_mean"], 1.3, abs_=2e-4), near(q["Q"], 72.0)
    text_ok(CE.methods_text(s), "energy efficiency", "Cycle 1 was not included", "Cycle 4 was excluded", "72.7%")
    # Potential gegen Referenz: keine Effizienz der Zelle, nur der Abstand
    rr = CE.cycle_efficiencies(h, "reference", skipped=[])
    assert rr[1]["ee"] is None and rr[1]["ve"] is None
    near(rr[1]["gap"], 0.3)
    t_ref = text_ok(CE.methods_text(CE.summary(rr, "reference")), "no voltage or energy efficiency", "0.300 V")
    assert "Mean energy" not in t_ref
    # Verschieben des Nullpunkts ändert das Verhältnis, nicht den Abstand: Grund für die Ablehnung
    refused("voltage_kind", CE.cycle_efficiencies, h, "", [])
    refused("no_current", CE.half_cycle, [0, 1, 2], [1, 1, 1], None)
    x = _half(1, "charge", 1.0, 0.01, 1.2, 1.6)
    refused("step_incomplete", CE.half_cycle, x["t_s"][:350], x["E"][:350], x["I"][:350], x["charge_C"])
    I = x["I"].copy()
    I[200:] *= -1
    refused("current_sign", CE.half_cycle, x["t_s"], x["E"], I)
    refused("not_rising", CE.half_cycle, x["t_s"][::-1], x["E"], x["I"])
    refused("not_finite", CE.half_cycle, x["t_s"], np.where(np.arange(400) == 5, np.nan, x["E"]), x["I"])
    refused("half_twice", CE.cycle_efficiencies, h + [h[0]], "cell", [])
    neg = CE.cycle_efficiencies([h[2], _half(2, "discharge", 0.95, 0.01, 0.2, -0.4)], "cell", [])
    assert neg[0]["ee"] is None and neg[0]["why"][0] == "calc_voltage_sign"
    same = CE.cycle_efficiencies([h[2], dict(h[3], I=-h[3]["I"])], "cell", [])
    assert same[0]["why"][0] == "calc_same_direction" and same[0]["ce"] is None


# ---------------------------------------------------------------------------- 2 qNMR
def check_qnmr():
    std = {"I": 3.0, "N": 3, "m_mg": 5.0, "M": 170.0, "P": 0.995}             # erfundene Einwaagen
    # Vorwärts: 10.00 mg Probe, M = 250, Reinheit 0.90 -> n_x = 0.036 mmol
    n_s, n_x = 5.0 * 0.995 / 170.0, 10.0 * 0.90 / 250.0
    sigs = [{"I": n_x / n_s * n, "N": n} for n in (1, 2, 6)]                       # Standard: Integral 1 je Kern
    r = QN.purity(sigs, std, 10.0, 250.0, repeat_s=30, t1_s=5)
    near(r["value"], 0.90, 1e-12)
    assert r["u"] is None and not keys(r) and np.allclose(r["each"], 0.90)
    y = QN.nmr_yield(sigs[:1], std, 0.040, u={"m_s": 0.02}, ratio=1)
    near(y["value"], 0.90), near(y["n_mmol"], 0.036), near(y["u"] / y["value"], 0.02 / 5.0, 1e-6)
    near(QN.nmr_yield(sigs[:1], std, 0.020, ratio=2)["value"], 0.90)
    assert keys(y) == ["relax_unknown"]
    assert keys(QN.purity(sigs, std, 10.0, 250.0, repeat_s=8, t1_s=5)) == ["relax_short"]
    # Pulswinkel: Bloch-Rekursion vieler Scans gegen die geschlossene Formel; 30° braucht weniger als 5·T1
    z, E = 1.0, math.exp(-8 / 5)
    for _ in range(200):
        z = 1 - (1 - z * math.cos(math.radians(30))) * E
    near(QN.recovery(8, 5, 30), z, 1e-12)
    assert keys(QN.purity(sigs, std, 10.0, 250.0, repeat_s=16, t1_s=5, pulse_deg=30)) == []
    assert keys(QN.purity(sigs, std, 10.0, 250.0, repeat_s=16, t1_s=5)) == ["relax_short"]
    text_ok(QN.methods_text(QN.purity(sigs, std, 10.0, 250.0, repeat_s=16, t1_s=5, pulse_deg=30)), "pulse angle was 30°", "3.2 times")
    assert "above_100" in keys(QN.purity(sigs, std, 8.0, 250.0))
    # Unsicherheit: lineare Fortpflanzung gegen Monte Carlo (gemeinsame Größen wirken gemeinsam auf alle Signale)
    u = {"I_s": 0.03, "m_s": 0.03, "m_x": 0.05, "P_s": 0.002}
    s2 = [dict(s, u_I=0.01 * s["I"]) for s in sigs]
    r = QN.purity(s2, std, 10.0, 250.0, u=u)
    rng = np.random.default_rng(5)
    mc = [np.mean([s["I"] * (1 + rng.normal(0, 0.01)) / s["N"] for s in sigs]) / (rng.normal(3, 0.03) / 3) * 250 / 170.0
          * rng.normal(5, 0.03) / rng.normal(10, 0.05) * rng.normal(0.995, 0.002) for _ in range(20000)]
    near(r["u"], np.std(mc), 0.03)
    assert set(r["missing"]) == {"M_s", "M_x"}
    text_ok(QN.methods_text(r, "compound A", "standard S1"), "purity (mass fraction)", "(90.0 ± ", "The mean of 3 signals",
            "other contributions are not included")
    t = text_ok(QN.methods_text(QN.purity(sigs[:1], std, 10.0, 250.0)), "Purity: 90.00%")
    assert "relaxation between the scans was not verified" in t and "uncertaint" not in t       # nichts behaupten, was nicht angegeben ist
    text_ok(QN.methods_text(y), "NMR yield: (90.0 ± 0.4)%", "limiting reagent")
    refused("need", QN.purity, sigs, dict(std, P=None), 10, 250)
    refused("purity_std_range", QN.purity, sigs, dict(std, P=99.5), 10, 250)
    refused("too_small", QN.purity, sigs, std, 0, 250)
    refused("too_small", QN.purity, [{"I": -1, "N": 1}], std, 10, 250)
    refused("whole", QN.purity, [{"I": 1, "N": 1.5}], std, 10, 250)
    refused("need", QN.purity, [], std, 10, 250)
    refused("bad_u", QN.purity, sigs, std, 10, 250, u={"m_x": -1})


def check_qnmr_ranges():
    assert QN.overlap([(1.0, 2.0), (1.9, 3.0), (5.0, 4.0)], [(4.4, 4.5)]) == ([(0, 1)], [2])
    assert QN.overlap([(1.0, 2.0), (2.0, 3.0)]) == ([], [])


# ---------------------------------------------------------------------------- 4 Evans
def check_evans():
    # Vorwärts unabhängig in SI: Curie-Gesetz mit µ0, Verschiebung Δν/ν0 = κ_SI/3 (Zylinder ∥ Feld) bzw. −κ_SI/6 (⟂)
    T, c, nu0, mu = 298.15, 10.0, 500.0, EV.spin_only(2)                        # K, mmol/L = mol/m³, MHz
    chi_si = 4e-7 * math.pi * N_A * (mu * MU_B) ** 2 / (3 * K_B * T)              # m³/mol (µ0 = 4π·1e-7)
    chi_dia = -200e-6                                                          # cm³/mol, cgs
    kap = c * (chi_si + chi_dia * 4 * math.pi * 1e-6)
    r = EV.evans(kap / 3 * nu0 * 1e6, nu0, T, c, "molar", "parallel", chi_dia=chi_dia)
    near(r["mu_eff"], mu, 1e-6), near(r["chi_para"], chi_si * 1e6 / (4 * math.pi), 1e-6)
    near(math.sqrt(EV.MU_FACTOR), 2.8279, 1e-4), near(EV.spin_only(5), 5.9161, 1e-4)
    p = EV.evans(-kap / 6 * nu0 * 1e6, nu0, T, c, "molar", "perpendicular", chi_dia=chi_dia)
    near(p["mu_eff"], mu, 1e-6)
    # Massenform = molare Form; Massenanteil über die Dichte
    dnu = kap / 3 * nu0 * 1e6
    near(EV.evans(dnu, nu0, T, c * 400 * 1e-3, "mass", "parallel", chi_dia, M=400)["mu_eff"], mu, 1e-6)
    near(EV.evans(dnu, nu0, T, c * 400 * 1e-3 / 0.89, "mass_fraction", "parallel", chi_dia, M=400,
                  density={"prepared": 0.89})["mu_eff"], mu, 1e-6)
    # Lösungsmittelglieder: beide zusammen heben sich im Grenzfall ds = d0 + m auf (Grant 1995, Fall 1)
    m = c * 1e-6 * 400                                                         # g/cm³
    s = EV.evans(dnu, nu0, T, c, "molar", "parallel", chi_dia, M=400, solvent={"chi0": -7e-7, "d0": 0.88, "ds": 0.88 + m})
    near(s["chi_M"], r["chi_M"], 1e-9)
    s2 = EV.evans(dnu, nu0, T, c, "molar", "parallel", chi_dia, M=400, solvent={"chi0": -7e-7, "d0": 0.88, "ds": 0.88})
    near(s2["chi_M"] - r["chi_M"], -7e-7 * 400, 1e-6)
    # Dichte: 5 % dichtere (kältere) Lösung ist 5 % konzentrierter
    d = EV.evans(dnu * 1.05, nu0, T, c, "molar", "parallel", density={"prepared": 0.90, "measured": 0.945})
    near(d["chi_M"], r["chi_M"], 1e-9)
    assert keys(d) == ["no_chi_dia"] and keys(r) == ["density_temp"]
    # Unsicherheit: µ ~ √(Δν·T/c)
    u = EV.evans(dnu, nu0, T, c, "molar", "parallel", u={"dnu": 0.02 * dnu, "c": 0.03 * c})
    near(u["u_mu"] / u["mu_eff"], math.hypot(0.01, 0.015), 1e-6)
    text_ok(EV.methods_text(u), "3Δν/(4π·ν_0·c)", "parallel", "solvent terms were neglected", "No diamagnetic correction", "± ")
    text_ok(EV.methods_text(p), "−3Δν/(2π·ν_0·c)", "perpendicular", "2.83 µ_B")
    text_ok(EV.methods_text(s), "both solvent terms")
    # Literatur: µ = 2.522e-4·√(Δν·T/c) bei 60 MHz, Feld ⟂ Röhrchen, c in mol/cm³ (Loeliger & Scheffold, nach Grant 1995)
    lit = EV.evans(-25.0, 60.0, 303.0, 40.0, "molar", "perpendicular")
    near(lit["mu_eff"], 2.522e-4 * math.sqrt(25.0 * 303.0 / 40e-6), 5e-4)
    near(EV.estimated_chi_dia(400.0), -2e-4, 1e-12)
    text_ok(EV.methods_text(r, "pascal", 2), "(from Pascal's constants)", "spin-only value for 2 unpaired electrons: 2.83 µ_B")
    text_ok(EV.methods_text(r, "estimate"), "(estimated as −M/2 × 10^-6 cm3 mol-1)")
    assert "spin-only" not in EV.methods_text(r)
    refused("geometry", EV.evans, dnu, nu0, T, c, "molar", None)
    refused("basis", EV.evans, dnu, nu0, T, c, None, "parallel")
    assert "parallel" in refused("shift_sign", EV.evans, -dnu, nu0, T, c, "molar", "parallel")[0]
    refused("shift_zero", EV.evans, 0, nu0, T, c, "molar", "parallel")
    refused("chi_dia_sign", EV.evans, dnu, nu0, T, c, "molar", "parallel", 200e-6)
    refused("solvent_partial", EV.evans, dnu, nu0, T, c, "molar", "parallel", M=400, solvent={"chi0": -7e-7})
    refused("need", EV.evans, dnu, nu0, T, c, "mass", "parallel")
    refused("not_para", EV.evans, 1e-3, nu0, T, c, "molar", "parallel", M=400, solvent={"chi0": -7e-7, "d0": 0.88, "ds": 0.88})


# ---------------------------------------------------------------------------- 5 Quantenausbeute
def check_qy():
    A = np.array([0.02, 0.04, 0.06, 0.08, 0.095])
    f = lambda a: 1 - 10 ** -np.asarray(a)                                        # noqa: E731
    phi_x, phi_s, nx, ns = 0.31, 0.62, 1.42, 1.35
    Fx, Fs = 1e6 * phi_x * f(A) / nx ** 2, 1e6 * phi_s * f(A * 0.9) / ns ** 2
    r = QY.relative((A, Fx), (A * 0.9, Fs), phi_s, nx, ns, 350, 350, True)
    near(r["phi"], phi_x, 1e-9)
    assert not r["warnings"], r["warnings"]
    near(QY.relative((A, Fx), (A * 0.9, Fs), phi_s, nx, ns, 350, 350, True, origin=True)["phi"], phi_x, 1e-9)
    # gegen A statt f: bei verschiedenen Bereichen ein Fehler von mehreren Prozent, mit Hinweis
    q = QY.relative((A, Fx), (A * 0.4, 1e6 * phi_s * f(A * 0.4) / ns ** 2), phi_s, nx, ns, 350, 350, True, xaxis="absorbance")
    assert "qy_ranges" in keys(q) and 0.02 < 1 - q["phi"] / phi_x < 0.12, q["phi"]
    # verrauscht: Unsicherheit gegen Monte Carlo (n - 2 = 3 Freiheitsgrade, daher Mittel der u²)
    rng = np.random.default_rng(7)
    got, us = [], []
    for _ in range(600):
        s = QY.relative((A, Fx + rng.normal(0, 0.01 * Fx.max(), 5)), (A * 0.9, Fs + rng.normal(0, 0.01 * Fs.max(), 5)), phi_s, nx,
                        ns, 350, 350, True)
        got.append(s["phi"])
        us.append(s["u"])
    near(np.mean(got), phi_x, 0.003), near(math.sqrt(np.mean(np.square(us))), np.std(got), 0.08)
    # Punkte ab A = 0.1 fallen sichtbar weg (Innenfilter: Emission dort zu klein)
    A2 = np.append(A, [0.2, 0.4])
    F2 = 1e6 * phi_x * f(A2) / nx ** 2 * np.where(A2 > 0.1, 0.8, 1)
    s = QY.relative((A2, F2), (A, 1e6 * phi_s * f(A) / ns ** 2), phi_s, nx, ns, 350, 350, True, u_phi=0.02, u_n=(0.001, 0.001))
    near(s["phi"], phi_x, 1e-9)
    assert "qy_dropped" in keys(s) and s["sample"]["n"] == 5
    near(s["u"] / s["phi"], math.sqrt((0.02 / phi_s) ** 2 + (0.002 / nx) ** 2 + (0.002 / ns) ** 2), 1e-3)
    text_ok(QY.methods_text(s, "dye R1"), "absorption factor f = 1 − 10^(−A)", "2 solutions with A ≥ 0.1 were not",
            "uncertainties of the quantum yield of the standard and refractive indices", "excitation at 350 nm", "Φ = 0.310 ± 0.0")
    text_ok(QY.methods_text(r), "reference quantum yield is not included")
    assert "qy_intercept" in keys(QY.relative((A, Fx + 0.1 * Fx.max()), (A, Fs), phi_s, nx, ns, 350, 350, True))
    # Integral: Strahlungsleistung je nm ergibt nach λ-Wichtung dasselbe wie Photonen
    lam = np.linspace(400, 700, 601)
    ph = np.exp(-((lam - 520) / 30) ** 2)
    a, b = (QY.integrate_emission(lam, v, 420, 650, k) for v, k in ((ph, "photons"), (ph / lam * 1000, "energy")))
    near(a, b, 1e-12), near(a, 30 * math.sqrt(math.pi) * (math.erf(130 / 30) + math.erf(100 / 30)) / 2, 1e-5)
    refused("photon_scale", QY.integrate_emission, lam, ph, 420, 650, None)
    refused("outside", QY.integrate_emission, lam, ph, 300, 650, "photons")
    refused("qy_uncorrected", QY.relative, (A, Fx), (A, Fs), phi_s, nx, ns, 350, 350, None)
    refused("qy_excitation", QY.relative, (A, Fx), (A, Fs), phi_s, nx, ns, 350, 365, True)
    refused("qy_few", QY.relative, (A[:3], Fx[:3]), (A, Fs), phi_s, nx, ns, 350, 350, True)
    refused("qy_slope", QY.relative, (A, Fx[::-1]), (A, Fs), phi_s, nx, ns, 350, 350, True)
    refused("phi_range", QY.relative, (A, Fx), (A, Fs), 54, nx, ns, 350, 350, True)
    refused("need", QY.relative, (A, Fx), (A, Fs), phi_s, None, ns, 350, 350, True)


# ---------------------------------------------------------------------------- 7 Eyring
def check_eyring():
    H, S = 85.0e3, -35.0
    k_of = lambda T: K_B * T / H_PLANCK * np.exp(S / R_GAS - H / (R_GAS * T))         # noqa: E731
    T = np.array([283.15, 293.15, 303.15, 313.15, 323.15])
    r = EY.fit(T, k_of(T), "s-1")
    near(r["dH"], H, 1e-8), near(r["dS"], S, 1e-8), near(EY.gibbs(r, 298.15)["dG"], H - 298.15 * S, 1e-8)
    near(EY.fit(T, k_of(T) * 3600, "h-1")["dS"], S, 1e-8)
    assert np.allclose(EY.rate(r, T), k_of(T), rtol=1e-8)
    # zweiter Weg: direkter nichtlinearer Fit mit relativen Gewichten; dritter: Arrhenius, ΔH = Ea - R·T (EPR-Modul)
    from elucida.tabs.epr import fit_arrhenius
    rng = np.random.default_rng(11)
    k = k_of(T) * np.exp(rng.normal(0, 0.03, len(T)))
    r = EY.fit(T, k, "s-1")
    Tm = 1 / np.mean(1 / T)
    # Parameter (ΔG bei Tm, ΔH) statt (ΔS, ΔH): kaum korreliert, unabhängig von der zentrierten Geraden
    q = levenberg(lambda p: (K_B * T / H_PLANCK * np.exp(-((p[0] - p[1]) * T / Tm + p[1]) * 1e3 / (R_GAS * T))) / k - 1,
                  [95.0, 80.0], [1.0, 1.0])
    near(q["p"][1] * 1e3, r["dH"], 0.004), near((q["p"][1] - q["p"][0]) * 1e3 / Tm, r["dS"], abs_=1.0)
    near(q["se"][1] * 1e3, r["se_dH"], 0.1), near(q["se"][0] * 1e3, EY.gibbs(r, Tm)["se"], 0.1)
    near(fit_arrhenius(T, k)["Ea"] - R_GAS * Tm, r["dH"], 2e-3)
    # ΔG in der Mitte des Bereichs viel genauer als ΔH; ohne Kovarianz wäre u(ΔG) ein Vielfaches
    g = EY.gibbs(r, Tm)
    assert g["se"] < 0.05 * r["se_dH"] and math.hypot(r["se_dH"], Tm * r["se_dS"]) > 20 * g["se"]
    assert EY.gibbs(r, 373.15)["extrapolated"] and not g["extrapolated"]
    hit = np.zeros(3)                                                          # Überdeckung der 95-%-Intervalle
    for _ in range(1500):
        q = EY.fit(T, k_of(T) * np.exp(rng.normal(0, 0.03, len(T))), "s-1")
        c = EY.gibbs(q, 298.15)["ci"]
        hit += [q["ci_dH"][0] < H < q["ci_dH"][1], q["ci_dS"][0] < S < q["ci_dS"][1], c[0] < H - 298.15 * S < c[1]]
    assert np.all(np.abs(hit / 1500 - 0.95) < 0.02), hit / 1500
    # gewichtet: ein ungenauer Ausreißer zählt kaum
    kb = k_of(T) * np.array([1, 1.001, 0.999, 1.001, 1.5])
    w = EY.fit(T, kb, "s-1", u_k=kb * np.array([0.01, 0.01, 0.01, 0.01, 0.6]))
    assert abs(w["dH"] - H) < 0.1 * abs(EY.fit(T, kb, "s-1")["dH"] - H)
    text_ok(EY.methods_text(r, [298.15]), "unweighted", "full covariance", "ΔG‡(298.15 K)", "t(0.975; 3) = 3.18", "kJ mol-1")
    text_ok(EY.methods_text(EY.fit(T, k, "M-1 s-1", u_k=0.02 * k)), "standard state of 1 mol L-1", "weights")
    refused("few_temps", EY.fit, [290, 290, 300, 310], [1, 1, 2, 3], "s-1")
    refused("few_points", EY.fit, T[:3], k[:3], "s-1")
    refused("rate_unit", EY.fit, T, k, "1/s?")
    refused("rate_positive", EY.fit, T, -k, "s-1")
    assert "narrow_T" in keys(EY.fit([300, 303, 306, 309], k_of(np.array([300, 303, 306, 309])) * [1, 1.02, 0.99, 1.01], "s-1"))


# ---------------------------------------------------------------------------- 8 Elektrolyse
def check_electrolysis():
    t = np.concatenate([[0.0], np.geomspace(0.01, 7200, 4000)])
    a, i0 = -2e-3, -1e-4                                                       # Cottrell + Untergrund (reduktiv, negativ)
    y = np.empty_like(t)
    y[1:] = a / np.sqrt(t[1:] + 1.0) + i0                                       # Verschiebung 1 s: endlicher Anfangsstrom
    y[0] = a + i0
    exact = lambda s: 2 * a * (math.sqrt(s + 1) - 1) + i0 * s                       # noqa: E731
    q = EL.net_charge(t, y)
    near(q["Q"], exact(7200), 1e-5)
    near(EL.net_charge(t, y, t0=0, t1=1234.5)["Q"], exact(1234.5), 1e-4)              # Grenze zwischen zwei Punkten
    tb = np.linspace(0, 8000, 161)                                              # Blindkurve auf anderem Raster
    b = EL.net_charge(t, y, blank=(tb, np.full(161, i0)), E_V=-1.5, E_blank_V=-1.5)
    near(b["Q"], 2 * a * (math.sqrt(7201) - 1), 1e-5), near(b["Q_blank"], i0 * 7200)
    # zweiter Weg: feine Mittelpunktsumme der interpolierten Kurve
    g = np.linspace(0, 7200, 2_000_001)
    near(q["Q"], float(np.sum(np.interp((g[1:] + g[:-1]) / 2, t, y)) * (g[1] - g[0])), 1e-5)
    n = 0.8 * abs(b["Q"]) / (2 * FARADAY)
    f = EL.faradaic(b, n, 2, u_n=0.05 * n, n_substrate_mol=abs(b["Q"]) / FARADAY / 2.5)
    near(f["fe"], 0.8), near(f["u"], 0.04, 1e-6), near(f["F_per_mol"], 2.5)
    assert not keys(f) and keys(EL.faradaic(q, n, 2)) == ["no_blank"] and "fe_above" in keys(EL.faradaic(b, 2 * n, 2))
    text_ok(EL.methods_text(b, f, "H2"), "blank electrolysis", "at −1.5 V", "(80 ± 4)%", "2.50 F mol-1", "2 electrons per molecule of H2")
    text_ok(EL.methods_text(q), "No background correction")
    both = EL.charge(t, np.where(t < 100, -0.2, 1.0) * y)
    assert "current_both" in keys(both)
    assert "late_start" in keys(EL.charge(t[1:], y[1:]))
    refused("blank_potential", EL.net_charge, t, y, (tb, tb * 0 + i0), None, None, -1.5, -1.4)
    refused("blank_short", EL.net_charge, t, y, (tb[:50], tb[:50] * 0 + i0))
    refused("blank_larger", EL.net_charge, t, y, (tb, tb * 0 + 10 * i0 - 1e-3))
    refused("whole", EL.faradaic, q, n, 1.5)
    refused("need", EL.faradaic, q, None, 2)
    refused("not_rising", EL.charge, [0, 1, 1, 2], [1, 1, 1, 1])
    refused("charge_zero", EL.charge, [0, 1, 2], [0, 0, 0])


# ---------------------------------------------------------------------------- 9 HPLC/GC
def check_chromatography():
    t = np.linspace(0, 20, 6001)
    gauss = lambda A, m, s: A / (s * math.sqrt(2 * math.pi)) * np.exp(-0.5 * ((t - m) / s) ** 2)          # noqa: E731
    base = 2.0 + 0.1 * t
    y = gauss(30, 6, 0.1) + gauss(10, 9, 0.12) + base
    for kind, extra in (("each", {}), ("common", {}), ("points", {"points": [4, 7.5, 11]})):
        r = CH.integrate(t, y, [(5.2, 6.8), (8.2, 9.8)], kind, **extra)
        p = r["peaks"]
        near(p[0]["area"], 30, 1e-6), near(p[1]["area"], 10, 1e-6), near(p[0]["percent"], 75, 1e-6), near(p[0]["t_R"], 6, 1e-3)
        assert not keys(r), (kind, r["warnings"])
    e = CH.enantiomeric_excess(p[0]["area"], p[1]["area"])
    near(e["ee"], 50, 1e-6)
    assert e["major"] == 1 and CH.enantiomeric_excess(2, 2)["major"] == 0
    near(CH.diastereomeric_ratio(30, 10, 1.5)["ratio"], 2.0), near(CH.diastereomeric_ratio(30, 10, "equal")["dr"][0], 75.0)
    # verrauscht: Fläche gegen Anpassung zweier Gauß-Kurven + Gerade (zweiter Weg)
    yn = y + np.random.default_rng(2).normal(0, 0.05, len(t))
    r = CH.integrate(t, yn, [(5.2, 6.8), (8.2, 9.8)], "common", half=0.1)
    m = (t > 4) & (t < 11)
    fit = levenberg(lambda q: (gauss(q[0], q[1], q[2]) + gauss(q[3], q[4], q[5]) + q[6] + q[7] * t - yn)[m],
                    [25, 6.02, 0.12, 8, 9.02, 0.1, 1, 0], [30, 0.1, 0.1, 10, 0.1, 0.1, 1, 0.1])
    assert fit["ok"]
    near(r["peaks"][0]["area"], fit["p"][0], 0.005), near(r["peaks"][1]["area"], fit["p"][3], 0.01)
    text_ok(CH.methods_text(r, ee=e, detection="UV detection at 254 nm"), "one straight baseline", "do not represent mass", "area%",
            "ee = 50.0%", "±0.1 min")
    assert "area%" not in CH.methods_text(CH.integrate(t, y, [(5.2, 6.8)], "each"))           # ein Peak: keine „100 %“
    text_ok(CH.methods_text(r, dr=CH.diastereomeric_ratio(30, 10, "equal")), "assuming equal detector response", "dr = 75:25")
    # überlappt: Lot nur mit Hinweis; gleich breite Peaks teilen sich symmetrisch
    z = gauss(10, 6, 0.1) + gauss(10, 6.4, 0.1)
    r = CH.integrate(t, z, [(5.2, 6.2), (6.2, 7.2)], "common")
    near(r["peaks"][0]["percent"], 50, 1e-6)
    assert keys(r) == ["not_resolved"] and "not_resolved" in keys(CH.integrate(t, z, [(5.2, 6.2), (6.2, 7.2)], "each"))
    assert "peak_at_edge" in keys(CH.integrate(t, z, [(6.0, 6.2)], "zero"))
    refused("base_kind", CH.integrate, t, y, [(5, 7)], None)
    refused("peaks_overlap", CH.integrate, t, y, [(5, 7), (6.5, 10)], "each")
    refused("area_negative", CH.integrate, t, 100 - y, [(5.2, 6.8)], "each")
    refused("outside", CH.integrate, t, y, [(5, 25)], "each")
    refused("base_points", CH.integrate, t, y, [(5, 7)], "points", [5.5, 8])
    refused("no_peaks", CH.integrate, t, y, [], "each")
    refused("dr_response", CH.diastereomeric_ratio, 1, 2)
    refused("too_small", CH.enantiomeric_excess, 1, 0)


# ---------------------------------------------------------------------------- 10 TGA/DSC
def check_thermal():
    c = TH.solvate_from_formula("C18H18N2O", "0.5 CH2Cl2")
    M, Ms = 278.355, 84.927                                                    # von Hand: C 12.011, H 1.008, N 14.007, O 15.999, Cl 35.45
    near(c["percent"], 100 * 0.5 * Ms / (M + 0.5 * Ms), 1e-4)
    T = np.linspace(30, 400, 3701)
    step = lambda x, m, w: 1 / (1 + np.exp(-(x - m) / w))                            # noqa: E731
    mass = 8.0 * (1 - c["percent"] / 100 * step(T, 110, 3)) - 3.0 * step(T, 330, 6)
    r = TH.mass_loss(T, mass + np.random.default_rng(4).normal(0, 0.002, len(T)), 50, 200, "limit", half_K=2)
    near(r["loss"], c["percent"], abs_=0.02)
    near(TH.solvate_number(c["percent"], M, Ms), 0.5, 1e-4)
    near(TH.solvate_number(TH.solvate_content(M, [(1.3, 18.015)]), M, 18.015), 1.3)
    near(TH.mass_loss(T, mass * 12.5, 50, 200, "start")["loss"], TH.mass_loss(T, mass, 50, 200, "start")["loss"])   # mg oder %
    text_ok(TH.tga_text(r, c["percent"], "0.5 CH2Cl2", "N2", 10), "calc. for 0.5 CH2Cl2: 13.24%", "10 K min-1", "mean within ±2 K")
    refused("mass_reference", TH.mass_loss, T, mass, 50, 200, None)
    refused("mass_gain", TH.mass_loss, T, mass[::-1], 50, 350, "limit")
    refused("outside", TH.mass_loss, T, mass, 20, 200, "limit")
    refused("limits", TH.mass_loss, T, mass, 200, 50, "limit")
    refused("not_heating", TH.mass_loss, np.concatenate([T, T[::-1]]), np.concatenate([mass, mass]), 50, 200, "limit")
    refused("formula", TH.solvate_from_formula, "??", "H2O")
    refused("solvate_none", TH.solvate_content, 300, [])
    refused("loss_range", TH.solvate_number, 100, 300, 18)
    # DSC: Gauß-Peak (Fläche bekannt) auf schräger Basislinie, 10 K/min
    x = np.linspace(100, 200, 5001)
    flow = -(0.2 + 0.001 * x) - 1.5 * np.exp(-0.5 * ((x - 150) / 2) ** 2)              # exotherm nach oben: Schmelzen nach unten
    J = 1.5 * 2 * math.sqrt(2 * math.pi) * 6.0                                    # W/g·K · 6 s/K
    a = TH.dsc_area(x, flow, 130, 170, "up", "W/g", rate_K_min=10, M=300)
    near(a["dh"], J, 1e-6), near(a["dH_kJ_mol"], J * 0.3, 1e-6), near(a["T_peak"], 150, 1e-4)
    near(TH.dsc_area(x, flow * 4, 130, 170, "up", "mW", mass_mg=4, t_s=(x - 100) * 6)["dh"], J, 1e-6)
    near(TH.dsc_area(x, flow, 130, 170, "down", "W/g", rate_K_min=10)["dh"], -J, 1e-6)          # andere Richtung: exotherm
    g = np.linspace(130, 170, 400_001)                                          # zweiter Weg: Mittelpunktsumme
    near(a["dh"], float(np.sum(1.5 * np.exp(-0.5 * (((g[1:] + g[:-1]) / 2 - 150) / 2) ** 2)) * 1e-4 * 6), 1e-6)
    # Onset: Dreieck mit Fuß bei 150 °C auf schräger Basislinie -> genau 150; Gauß: Wendetangente bei m - 2σ
    tri = 0.5 + 0.002 * x + np.clip(np.where(x < 155, (x - 150) * 0.8, 4 - (x - 155) * 2), 0, None)
    o = TH.dsc_onset(x, tri, (110, 140), 155, "down")
    near(o["T_onset"], 150, 1e-6)
    near(TH.dsc_onset(x, flow, (110, 135), 150, "up", window_K=0.2)["T_onset"], 150 - 2 * 2, abs_=0.02)
    rng = np.random.default_rng(8)
    near(TH.dsc_onset(x, tri + rng.normal(0, 0.01, len(x)), (110, 140), 155, "down", window_K=2)["T_onset"], 150, abs_=0.2)
    text_ok(TH.dsc_text(a, o, "N2"), "straight baseline drawn between 130 and 170 °C", "constant heating rate of 10 K min-1",
            "Tonset = 150.0 °C", "endothermic", "steepest slope")
    refused("exo", TH.dsc_area, x, flow, 130, 170, None, "W/g", rate_K_min=10)
    refused("flow_unit", TH.dsc_area, x, flow, 130, 170, "up", "V", rate_K_min=10)
    refused("dsc_time", TH.dsc_area, x, flow, 130, 170, "up", "W/g")
    refused("need", TH.dsc_area, x, flow, 130, 170, "up", "mW", rate_K_min=10)
    refused("dsc_mixed", TH.dsc_area, x, np.sin((x - 130) / 40 * 2 * math.pi), 130, 170, "up", "W/g", rate_K_min=10)
    refused("onset_base", TH.dsc_onset, x, tri, (110, 160), 155, "down")
    refused("onset_none", TH.dsc_onset, x, 0.5 + rng.normal(0, 0.01, len(x)), (110, 140), 155, "down")


# ---------------------------------------------------------------------------- 6 Bindungskonstante
def _balance(H, G, K):
    """[HG] über Halbierung der Massenbilanz (zweiter Weg zur quadratischen Formel)."""
    out = []
    for h, g in zip(np.broadcast_to(H, np.shape(G)), G):
        lo, hi = 0.0, min(h, g)
        for _ in range(200):
            c = (lo + hi) / 2
            lo, hi = (c, hi) if K * (h - c) * (g - c) > c else (lo, c)
        out.append((lo + hi) / 2)
    return np.array(out)


def check_binding():
    add = np.array([0, 10, 20, 30, 40, 50, 60, 80, 100, 130, 170, 220, 300, 400]) * 1e-3                  # mL
    H, G = BI.totals(2.0, add, 5e-5, 2e-3)
    near(H[-1], 5e-5 * 2 / 2.4), near(G[-1], 2e-3 * 0.4 / 2.4)
    assert np.allclose(BI.totals(2.0, add, 5e-5, 2e-3, H_in_titrant_M=5e-5)[0], 5e-5)          # Wirt im Titranten: konstant
    for K in (1e1, 3e4, 1e9):
        assert np.allclose(BI.complex_conc(H, G, K), _balance(H, G, K), rtol=1e-8, atol=1e-18), K
    lam = np.arange(300, 501, 10.0)
    eH, eHG, eG = (e * np.exp(-0.5 * ((lam - m) / w) ** 2) for e, m, w in ((12000, 360, 25), (15000, 410, 30), (3000, 310, 15)))
    K = 3e4
    c = BI.complex_conc(H, G, K)
    Y0 = np.outer(H - c, eH) + np.outer(c, eHG)
    r = BI.fit(H, G, Y0, lam, "absorbance", guest_signal=False)
    near(r["K"], K, 1e-6)
    assert np.allclose(r["coef"][0], eH, atol=0.01) and np.allclose(r["coef"][1], eHG, atol=0.01) and not keys(r), r["warnings"]
    r2 = BI.fit(H, G, (Y0 + np.outer(G - c, eG)) * 0.5, lam, "absorbance", guest_signal=True, path_cm=0.5)
    near(r2["K"], K, 1e-5)
    assert np.allclose(r2["coef"][2], eG, atol=0.05)
    # Verdünnung zählt: ohne sie (H konstant angenommen) wird K falsch
    assert abs(BI.fit(np.full(len(H), 5e-5), G, Y0, lam, "absorbance", False)["K"] / K - 1) > 0.05
    # verrauscht: zweiter Weg = gewöhnlicher Fit aller Parameter (K und 2·3 ε) auf der Massenbilanz ohne Projektion
    rng = np.random.default_rng(12)
    j = [6, 11, 14]
    Yn = Y0[:, j] + rng.normal(0, 0.002, (len(H), 3))
    a = BI.fit(H, G, Yn, lam[j], "absorbance", False)

    def res(p):
        d = _balance(H, G, 10 ** p[0])
        return (np.outer(H - d, p[1:4]) * 1e4 + np.outer(d, p[4:7]) * 1e4 - Yn).ravel()
    q = levenberg(res, np.concatenate([[4.2], eH[j] / 1e4 * 1.1, eHG[j] / 1e4 * 0.9]), np.ones(7))
    assert q["ok"]
    near(a["logK"], q["p"][0], abs_=1e-5), near(a["se_independent"], q["se"][0], 1e-3)
    assert np.allclose(a["coef"].ravel() / 1e4, q["p"][1:], rtol=1e-4)
    from elucida.core.uvvis import t_quantile
    lo, hi = np.log10(a["ci_independent"])                                     # Profil = symmetrisches Intervall bei gutem K
    near((hi - lo) / 2, t_quantile(0.975, a["dof"]) * a["se_independent"], 0.03)
    # Sandwich-Schätzer (CR3) unabhängig nachgerechnet: volle Jacobi-Matrix, Residuen mit (1 - H_ii)^-1 je Lösung
    J = np.array([(res(q["p"] + d) - res(q["p"] - d)) / 2e-5 for d in np.eye(7) * 1e-5]).T.reshape(len(H), 3, 7)
    B = np.linalg.inv(np.einsum("ijk,ijl->kl", J, J))
    r0 = res(q["p"]).reshape(len(H), 3)
    s = np.array([j_.T @ np.linalg.solve(np.eye(3) - j_ @ B @ j_.T, r_) for j_, r_ in zip(J, r0)])
    near(a["se_logK"], math.sqrt((B @ (s.T @ s) @ B)[0, 0] * (len(H) - 1) / len(H)), 1e-3)
    # Überdeckung: unabhängiges Rauschen und Fehler der Gastmenge je Lösung (dort versagt das übliche Intervall)
    def cover(noise, guest):
        out = np.zeros(2)
        for _ in range(100):
            d = BI.complex_conc(H, G * (1 + rng.normal(0, guest, len(H))), K)
            f = BI.fit(H, G, np.outer(H - d, eH) + np.outer(d, eHG) + rng.normal(0, noise, Y0.shape), lam, "absorbance", False)
            out += [f["ci"][0] < K < f["ci"][1], f["ci_independent"][0] < K < f["ci_independent"][1]]
        return out / 100
    even, pip = cover(0.002, 0.0), cover(1e-4, 0.02)
    assert min(even) > 0.86 and pip[0] > 0.86 and pip[1] < 0.7, (even, pip)
    # Zweiter Schritt HG + G -> HG2 (Anteil K2·[G] des Komplexes): stark -> kein K, schwach -> Hinweis auf systematische Residuen
    c = BI.complex_conc(H, G, K)
    for K2, key in ((3e4, "k_model"), (200.0, None)):
        f2 = K2 * (G - c)
        Y12 = np.outer(H - c, eH) + np.outer(c / (1 + f2), eHG) + np.outer(c * f2 / (1 + f2), 2 * eH) + rng.normal(0, 1e-4, Y0.shape)
        if key:
            refused(key, BI.fit, H, G, Y12, lam, "absorbance", False)
        else:
            assert "resid_trend" in keys(BI.fit(H, G, Y12, lam, "absorbance", False))
    em = BI.fit(H, G, Y0[:, j] * 1e5, lam[j], "emission", False)
    assert "inner_filter" in keys(em) and "inner_filter" not in keys(BI.fit(H, G, Y0[:, j], lam[j], "emission", False, A_ex_max=0.05))
    text_ok(BI.methods_text(a, "receptor", "chloride"), "exact 1:1 binding model", "global", "at 360, 410, 440 nm", "95% interval", "pooled for each solution", "t(0.975; 11)",
            "corrected for the dilution", "without assuming an excess of chloride")
    text_ok(BI.methods_text(em), "No correction for inner-filter effects")
    # K nicht bestimmbar: nur Schranken, keine Zahl
    c = BI.complex_conc(H, G, 1e10)
    refused("k_lower", BI.fit, H, G, np.outer(H - c, eH[j]) + np.outer(c, eHG[j]) + rng.normal(0, 0.005, (len(H), 3)), lam[j],
            "absorbance", False)
    for K_, key in ((1.0, {"calc_k_unknown"}),     # 0.03 % gebunden: nie eine Zahl
                    (150.0, {"calc_k_upper", "calc_k_wide"})):                    # 5 %: fast nur Schranken
        c, why = BI.complex_conc(H, G, K_), []
        for _ in range(25):
            try:
                why.append(BI.fit(H, G, np.outer(H - c, eH[j]) + np.outer(c, eHG[j]) + rng.normal(0, 0.002, (len(H), 3)), lam[j],
                                  "absorbance", False)["K"])
            except Refused as ex:
                why.append(ex.key)
        assert sum(isinstance(q_, float) for q_ in why) <= 2 and key & set(map(str, why)), (K_, why)
    # Feste Bindung mit 1 % Fehler der Gastmenge: nie eine Zahl weit neben K
    for _ in range(15):
        c = BI.complex_conc(H, G * (1 + rng.normal(0, 0.01, len(H))), 1e9)
        try:
            K_ = BI.fit(H, G, np.outer(H - c, eH[j]) + np.outer(c, eHG[j]) + rng.normal(0, 0.002, (len(H), 3)), lam[j],
                        "absorbance", False)["K"]
            raise AssertionError(f"tight binding gave K = {K_:.3g}")
        except Refused as ex:
            assert ex.key in ("calc_k_tight", "calc_k_lower", "calc_k_wide"), ex.key
    refused("signal_kind", BI.fit, H, G, Yn, lam[j], None, False)
    refused("signal_kind", BI.fit, H, G, Yn, lam[j], "absorbance", None)
    refused("lengths", BI.fit, H, G, Yn[:-1], lam[j], "absorbance", False)
    refused("few_points", BI.fit, H[:4], G[:4], Yn[:4], lam[j], "absorbance", False)
    refused("few_ratios", BI.fit, H[:8], np.array([0, 0, 0, 0, 1, 1, 2, 3]) * 1e-5, Yn[:8], lam[j], "absorbance", False)
    refused("volumes", BI.totals, 2.0, [0.1, 0.05], 1e-5, 1e-3)
    near(BI.runs_p([1, 1, 1, 1, 0, 0, 0, 0]), 2 / 70), near(BI.runs_p([1, 0] * 4), 1.0)


# ---------------------------------------------------------------------------- 3 DOSY
def _b_numeric(shape, delta, Delta, bipolar, tau, g, n=200_000):
    """b = γ²∫(∫g dt')² dt über den Gradientenverlauf der Sequenz, numerisch (Pulse mit wirksamem Vorzeichen)."""
    T = Delta + delta + (tau or 0)
    t = (np.arange(n) + 0.5) * T / n
    G = np.zeros(n)
    pulses = ([(0, delta / 2, 1), (delta / 2 + tau, delta / 2, 1)] if bipolar else [(0, delta, 1)])
    pulses += [(t0 + Delta, d, -1) for t0, d, _ in pulses]
    for t0, d, s in pulses:
        e = (t - t0) / d
        m = (e >= 0) & (e < 1)
        G[m] += s * shape(e[m])
    F = (np.cumsum(G) - G / 2) * T / n
    return (DO.GAMMA_H * g) ** 2 * float(np.sum(F * F)) * T / n


def check_dosy():
    rect, sine = (lambda e: np.ones_like(e)), (lambda e: np.sin(math.pi * e))
    trap = lambda e: np.clip(np.minimum(e, 1 - e) / 0.1, 0, 1)                        # noqa: E731
    pts = lambda f: f((np.arange(1000) + 0.5) / 1000)                             # noqa: E731
    for name, f, val in (("rect", rect, "rect"), ("sine", sine, "sine"), ("trapezoid", trap, pts(trap) / pts(trap).max())):
        for bip, tau in ((False, None), (True, 1.2e-3)):
            b = DO.b_values([0.3, 0.3], 4e-3, 20e-3, bip, val, "peak", tau)[0]
            near(b, _b_numeric(f, 4e-3, 20e-3, bip, tau, 0.3), 3e-4)
    s, lam, kap = DO.shape_factors(pts(sine) / pts(sine).max())
    near(s, 2 / math.pi, 1e-5), near(lam, 0.5, 1e-6), near(kap, 0.375, 1e-5)
    # Rechteck: bekannte Grenzformeln Δ - δ/3 und Δ - δ/3 - τ/2 (Bruker-Handbuch)
    g2 = (DO.GAMMA_H * 0.3 * 4e-3) ** 2
    near(DO.b_values([0, 0.3], 4e-3, 0.1, False, "rect", "peak")[1], g2 * (0.1 - 4e-3 / 3), 1e-12)
    near(DO.b_values([0, 0.3], 4e-3, 0.1, True, "rect", "peak", 2e-4)[1], g2 * (0.1 - 4e-3 / 3 - 1e-4), 1e-12)
    near(DO.b_values([0, 0.3], 4e-3, 0.1, False, "sine", "peak")[1], g2 * 4 / math.pi ** 2 * (0.1 - 1e-3), 1e-12)
    near(DO.b_values([0, 0.3 * 2 / math.pi], 4e-3, 0.1, True, "sine", "effective", 2e-4)[1],
         DO.b_values([0, 0.3], 4e-3, 0.1, True, "sine", "peak", 2e-4)[1], 1e-12)
    assert DO.program("<ledbpgp2s>") and not DO.program("stegp1s") and DO.shape_name("SINE.100") == "sine"
    g = np.linspace(0.01, 0.32, 16)
    b = DO.b_values(g, 3e-3, 0.08, True, "sine", "peak", 2e-4)
    D = 6.2e-10
    r = DO.fit(b, 1e6 * np.exp(-D * b))
    near(r["D"], D, 1e-8)
    assert not r["curved"]
    # verrauscht: zweiter Weg = Gauß-Newton auf ln I mit Gewichten I² (iterativ), dazu Überdeckung und Fehlalarme
    rng = np.random.default_rng(21)
    y = 1e6 * np.exp(-D * b) + rng.normal(0, 5e3, len(b))
    r = DO.fit(b, y)
    a1, d1 = 1e6, D * 1.2
    for _ in range(50):
        m = a1 * np.exp(-d1 * b)
        q = line_fit(b, np.log(a1) - d1 * b + (y - m) / m, m * m)
        a1, d1 = math.exp(q["a"]), -q["b"]
    near(r["D"], d1, 1e-6), near(r["se"], math.sqrt(q["cov"][1, 1]), 1e-3)
    hit = curved = 0
    for _ in range(400):
        f = DO.fit(b, 1e6 * np.exp(-D * b) + rng.normal(0, 5e3, len(b)))
        hit += f["ci"][0] < D < f["ci"][1]
        curved += f["curved"]
    assert 0.92 < hit / 400 < 0.98 and curved / 400 < 0.03, (hit, curved)
    mix = DO.fit(b, 5e5 * (np.exp(-3e-10 * b) + np.exp(-1.6e-9 * b)) + rng.normal(0, 2e3, len(b)))
    assert mix["curved"] and mix["curve_sign"] > 0 and "dosy_curved_up" in keys(mix)
    con = DO.fit(b, 1e6 * np.exp(-D * b) * np.cos(math.pi / 2.2 * g / g.max()) + rng.normal(0, 2e3, len(b)))
    assert con["curve_sign"] < 0 and "dosy_curved_down" in keys(con)
    assert "dosy_little" in keys(DO.fit(b * 0.1, 1e6 * np.exp(-D * b * 0.1) + rng.normal(0, 1e3, len(b))))
    t = text_ok(DO.methods_text([r, mix], 3e-3, 0.08, True, "sine", "peak", 2e-4, (0.01, 0.32), ["7.26 ppm", "3.49 ppm"]),
                "Δ' = Δ − τ/2 − 0.313δ", "half-sine-shaped", "1 of 2 signals", "3.49 ppm: D = ", "(apparent)", "× 10^-10", "σ²δ²")
    assert "SMSQ" not in t
    assert "σ²" not in text_ok(DO.methods_text([r], 3e-3, 0.08, False, "rect", "effective"), "effective gradient", "− δ/3")
    near(DO.gamma_of("19F") / 2.51815e8, 1, 1e-3)                               # γ(19F) aus Harris 2001: 25.18148e7
    refused("dosy_program", DO.program, "dstegp3s")
    refused("dosy_shape", DO.shape_name, "GAUSS.100")
    # geglättetes Rechteck: nur mit effektiver Gradientenstärke; die Trapezform mit 10 % Rampen liegt innerhalb der genannten Schranke
    assert DO.shape_name("SMSQ10.100") == "smooth"
    refused("dosy_smooth_peak", DO.b_values, g, 3e-3, 0.08, True, "smooth", "peak", 2e-4)
    st = DO.shape_factors(pts(trap) / pts(trap).max())[0]
    for bip, tau, part in ((False, None, 12), (True, 2e-4, 48)):
        true = _b_numeric(trap, 4e-3, 20e-3, bip, tau, 0.3)
        b0 = DO.b_values([0.3 * st] * 2, 4e-3, 20e-3, bip, "smooth", "effective", tau)[0]
        assert -1e-4 < 1 - b0 / true < 4e-3 / part / 0.018 + 1e-4, (b0, true)
    text_ok(DO.methods_text([r], 3e-3, 0.08, True, "smooth", "effective", 2e-4), "smoothed rectangular", "at most 0.079%")
    # Stokes-Einstein gegen einen Literaturwert: Wasser bei 25 °C, D = 2.299e-9 (Mills 1973), η = 0.890 mPa s -> 1.07 Å
    near(DO.hydrodynamic_radius(2.299e-9, 298.15, 0.890)[0] * 1e10, 1.067, 1e-3)
    rh, du = DO.hydrodynamic_radius(6.0e-10, 298.15, 0.890, (5.9e-10, 6.1e-10))
    near(du / rh, 1 / 60, 1e-3)
    text_ok(DO.methods_text([r], 3e-3, 0.08, False, "sine", "peak", T_K=298.15, eta_mPas=0.89), "Stokes–Einstein", "η = 0.89 mPa s", "r_H = ", " Å")
    refused("need", DO.hydrodynamic_radius, 1e-9, 298, None)
    refused("dosy_shape", DO.b_values, g, 3e-3, 0.08, False, "gauss", "peak")
    refused("dosy_gradient", DO.b_values, g, 3e-3, 0.08, False, "rect", None)
    refused("need", DO.b_values, g, 3e-3, 0.08, True, "rect", "peak")                # bipolar ohne τ
    refused("dosy_times", DO.b_values, g, 0.09, 0.08, False, "rect", "peak")
    refused("dosy_points", DO.shape_factors, np.full(20, 0.5))
    refused("dosy_nucleus", DO.gamma_of, "235U")                    # ohne belegtes Ξ (⁷Li hat inzwischen eines)
    refused("few_points", DO.fit, b[:5], y[:5])
    refused("dosy_no_decay", DO.fit, b, 1e6 + rng.normal(0, 5e3, len(b)))
    refused("dosy_no_decay", DO.fit, b, 1e6 * np.exp(D * b / 5))
    refused("dosy_start", DO.fit, b, -y)


CHECKS = (
    (check_common, "calculation kernels, base (line and LM covariance, propagation, texts DE/EN)"),
    (check_cell, "H-Cell voltage and energy efficiency (EE = CE x VE, same cycles as CE, reference potential, incomplete steps)"),
    (check_qnmr, "qNMR purity and yield (forward case, Monte Carlo uncertainty, relaxation, refusals)"),
    (check_qnmr_ranges, "qNMR ranges (overlap, residual solvent)"),
    (check_dosy, "DOSY (b against numerical sequence integral, fit two ways, coverage, curvature, unknown programs refused)"),
    (check_evans, "Evans method (SI forward model, both geometries, solvent terms, density, sign)"),
    (check_qy, "relative quantum yield (slopes, absorption factor, Monte Carlo, A < 0.1, refusals)"),
    (check_binding, "1:1 binding (exact model, dilution, global fit two ways, interval per solution, limits instead of numbers)"),
    (check_eyring, "Eyring (linear, direct and Arrhenius route, covariance of dG, coverage, refusals)"),
    (check_electrolysis, "electrolysis charge (Cottrell integral, blank, faradaic yield, refusals)"),
    (check_chromatography, "HPLC/GC areas (baselines, Gaussian fit as second route, area%, ee, dr)"),
    (check_thermal, "TGA mass loss and solvate, DSC area and onset (known shapes, refusals)"),
    (check_axis, "second axis nm/eV/10^3 cm-1 (values, matplotlib axis, intensities unchanged)"),
)


def run(section, report):
    """Je Prüfung ein Abschnitt; `section`/`report` wie in selftest.selftest."""
    for f, title in CHECKS:
        with section:
            f()
            report.append(f"{title}: OK")


if __name__ == "__main__":
    import time
    import traceback
    bad_ = 0
    for f_, title_ in CHECKS:
        t0_ = time.perf_counter()
        try:
            f_()
            print(f"{title_}: OK ({time.perf_counter() - t0_:.1f} s)")
        except Exception:
            bad_ += 1
            print(f"FAILED {title_}\n{traceback.format_exc()}")
    raise SystemExit(bad_)
