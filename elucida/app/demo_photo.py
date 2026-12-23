"""elucida/app/demo_photo.py - erfundene Daten für Bindungskonstante, Eyring-Auswertung und Quantenausbeute (Beispielprojekt und
Selbsttest). Die wahren Werte stehen hier; der Selbsttest findet sie aus den geschriebenen Dateien wieder.

S2: Titration mit einem Halogenbrückendonor (1:1, Wirt auch in der Gastlösung) und ein Zerfall erster Ordnung bei sechs
Temperaturen. S3: zwei Verdünnungsreihen gegen einen erfundenen Standard."""
from __future__ import annotations

import datetime as dt
import math

import numpy as np

K_TRUE = 850.0                                  # M⁻¹
DH_TRUE, DS_TRUE = 88000.0, -20.0               # J mol⁻¹, J mol⁻¹ K⁻¹
PHI_TRUE, PHI_STD = 0.46, 0.60
BINDING = dict(V0=2.0, H=80.0, H_unit="uM", G=40.0, G_unit="mM", both="yes", guest="no", d=1.0, lams="284, 303")
EQUIV = (0, 1, 2, 4, 7, 11, 16, 23, 33, 48, 70, 100)
COMPLEX = [(303, 7900, 1450), (254, 9100, 1700), (212, 14000, 2200)]          # Banden von HG: λ, ε, σ
TEMPS = (288.15, 293.15, 298.15, 303.15, 308.15, 313.15)
STANDARD = dict(ex=372.0, corrected="yes", quantity="photons", std_name="standard A", phi=PHI_STD, u_phi=0.02,
                source="invented value for this example", n_x=1.41, n_s=1.36)


def bands(lam, items):
    """Σ a·exp(−(ν̃ − ν̃0)²/2σ²), items (λ0 [nm], a, σ [cm⁻¹])."""
    lam = np.asarray(lam, float)
    return sum(a * np.exp(-0.5 * ((1e7 / lam - 1e7 / m) / s) ** 2) for m, a, s in items)


def binding_spectra(host, seed=11):
    """[(Name, λ, A, None)] der Titration und die kumulierten Volumina [µL]. host: Banden des Wirts wie im ε-Tab."""
    from elucida.core import binding as BI
    from elucida.core import uvkin_eval as UE
    rng = np.random.default_rng(seed)
    lam = np.arange(400.0, 229.0, -1.0)
    V = [round(v, 1) for v in UE.volumes_from_eq(BINDING, EQUIV)]
    H, G = UE.concentrations(BINDING, V)
    c = BI.complex_conc(H, G, K_TRUE)
    free, cplx = bands(lam, host), bands(lam, COMPLEX)
    cols = [(f"S2_{q:g}eq", lam, free * (h - x) + cplx * x + rng.normal(0, 4e-4, lam.size), None) for q, h, x in zip(EQUIV, H, c)]
    return cols, V


def rate(T):
    """k(T) [s⁻¹] nach Eyring mit den wahren Werten."""
    return 1.380649e-23 * T / 6.62607015e-34 * math.exp(DS_TRUE / 8.314462618 - DH_TRUE / (8.314462618 * T))


def decay_spectra(host, T, seed=0):
    """Sechs Spektren einer Lösung bei der Temperatur T bis etwa 2.5 Halbwertszeiten, mit Aufnahmezeiten im Cary-Format."""
    rng = np.random.default_rng(int(T) + seed)
    lam, k = np.arange(400.0, 229.0, -1.0), rate(T)
    start, end = dt.datetime(2026, 3, 9, 9, 0, 0) + dt.timedelta(days=int(T - 288)), 2.5 * math.log(2) / k
    out = []
    for n in range(6):
        sec = round(end * n / 5)
        t = start + dt.timedelta(seconds=sec)
        us = f"{t.month}/{t.day}/{t.year} {(t.hour - 1) % 12 + 1}:{t:%M:%S} {'PM' if t.hour >= 12 else 'AM'}"
        A = bands(lam, host) * 80e-6 * math.exp(-k * sec) * rng.normal(1, 0.002) + rng.normal(0, 3e-4, lam.size)
        out.append((f"S2_{T:.0f}K_{n + 1}", lam, A, us))
    return out


def yield_series(which, seed=21):
    """Verdünnungsreihe („x“ Probe, „s“ Standard): (Absorption [(Name, λ, A, None)], Emission [(Name, λ, I)]). Die Emission folgt
    dem Absorptionsgrad 1 − 10^(−A); die konzentrierteste Lösung der Probe liegt über A = 0.1 und leuchtet zu schwach (Innenfilter)."""
    rng = np.random.default_rng(seed + (which == "s"))
    la, le = np.arange(500.0, 299.0, -1.0), np.arange(390.0, 701.0, 1.0)
    name, ab, em, A0, phi, n = {
        "x": ("S3", [(372, 1.0, 2300)], [(454, 1.0, 1250), (488, 0.28, 1400)], (0.020, 0.036, 0.053, 0.070, 0.088, 0.160), PHI_TRUE,
              STANDARD["n_x"]),
        "s": ("standardA", [(366, 1.0, 1900)], [(440, 1.0, 1500), (472, 0.35, 1500)], (0.018, 0.035, 0.052, 0.069, 0.086), PHI_STD,
              STANDARD["n_s"])}[which]
    a, e = bands(la, ab), bands(le, em)
    a, e = a / np.interp(372, la[::-1], a[::-1]), e / np.sum((e[1:] + e[:-1]) / 2)
    absorption, emission = [], []
    for A in A0:
        label = f"{name}-{100 * A / 2.8:.2f}uM".replace(".", "p")
        absorption.append((label, la, a * A + rng.normal(0, 8e-5, la.size), None))
        F = 4.0e5 * phi / n ** 2 * (1 - 10 ** -A) * rng.normal(1, 0.004) * (0.8 if A > 0.1 else 1.0)
        emission.append((label, le, F * e + rng.normal(0, 0.05, le.size)))
    return absorption, emission


def eclipse_csv(path, cols, ex):
    """Emissionsspektren wie der CSV-Export eines Cary Eclipse, λex in den Metadaten jeder Probe."""
    lines = ["".join(f"{c[0]},," for c in cols), "".join("Wavelength (nm),Intensity (a.u.)," for _ in cols)]
    lines += ["".join(f"{c[1][i]:.1f},{c[2][i]:.4f}," for c in cols) for i in range(len(cols[0][1]))]
    for c in cols:
        lines += ["", c[0], "Scan mode                            Emission", f"Ex. Wavelength (nm)                  {ex:.2f}"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\r\n".join(lines) + "\r\n", encoding="utf-8", newline="")
    return path


def load_binding(w, inp):
    """Kinetik-Tab von S2: Titration mit Volumina, dazu die Zeitreihen bei sechs Temperaturen."""
    from elucida.app import project as PRJ
    from elucida.app.demo import COMPOUNDS, cary_csv
    host, sub = COMPOUNDS["S2"]["uv"], PRJ.data_sub("uvkin")
    cols, V = binding_spectra(host)
    p = w.import_file(str(cary_csv(inp / "uvkin" / "S2_titration_C6F5I.csv", cols)), sub)
    entries = [{"uid": f"bind{k}", "file": p, "idx": k, "label": c[0], "series": "", "use": True, "eq": float(q), "v_ul": v}
               for k, (c, q, v) in enumerate(zip(cols, EQUIV, V))]
    for T in TEMPS:
        cols = decay_spectra(host, T)
        p = w.import_file(str(cary_csv(inp / "uvkin" / f"S2_decay_{T:.0f}K.csv", cols)), sub)
        entries += [{"uid": f"ey{T:.0f}_{k}", "file": p, "idx": k, "label": c[0], "series": f"{T:.0f} K", "use": True, "T_K": T}
                    for k, c in enumerate(cols)]
    w.uvkin_state.update(entries=entries, view="binding", binding=dict(BINDING), eyring={"src": "fits", "T_dG": 298.15},
                         lam=284.0, fit=True, cap_solvent="cyclohexane", cap_reagent="C6F5I")


def load_yield(w, inp):
    """Fluoreszenz-Tab von S3: Quantenausbeute gegen „standard A“ (Φ = 0.46 wie die Angabe im Tab)."""
    from elucida.app import project as PRJ
    from elucida.app.demo import cary_csv
    sub, q = PRJ.data_sub("fluorescence"), dict(STANDARD)
    for which, stem in (("x", "S3_QY"), ("s", "standardA_QY")):
        ab, em = yield_series(which)
        pa = w.import_file(str(cary_csv(inp / f"{stem}_absorption.csv", ab)), sub)
        pe = w.import_file(str(eclipse_csv(inp / f"{stem}_emission.csv", em, STANDARD["ex"])), sub)
        q[which] = [{"uid": f"qy{which}{k}", "label": c[0], "em_file": pe, "em_sample": c[0], "abs_file": pa, "abs_sample": c[0]}
                    for k, c in enumerate(em)]
    w.fl_state["qy"] = q
