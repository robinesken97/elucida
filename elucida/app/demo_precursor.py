"""elucida/app/demo_precursor.py - Beispielprojekt: erfundene Daten der Vorstufe S2 für die Tabs, die nur das Produkt S3 hatte.

- TD-DFT (Overlay): Messung und Rechnung, starke Übergänge bei den gemessenen Banden.
- CV: irreversible Oxidation mit eigener Ferrocen-Messung, das Gegenstück zur reversiblen von S3 und bewusst der Warnfall der Ansicht:
  Ohne Rückwelle steht die Zeile rot in der Ergebnistabelle, ihr E½ gilt nirgends (Bild, SI, Vergleich).
- DFT: Opt/Freq und vier Orbitale (HOMO−1 bis LUMO+1) für die Seite „Orbitalübersicht“.
Fluoreszenz, SEC und H-Zelle bleiben leer: Die Vorstufe fluoresziert nicht und wird nicht reversibel oxidiert, erfundene Daten wären
dort falsch. Nichts ist gemessen oder gerechnet."""
from __future__ import annotations

import numpy as np

E_IRR = 1.29                                       # Peakpotential der Oxidation bei 100 mV/s, V gegen Ag/AgNO₃ (+1.20 V gegen Fc)
STATES = [(277.8, 0.131), (261.0, 0.004), (242.6, 0.221), (213.9, 0.512)]
PARTS = [[(30, 31, 0.884), (29, 32, 0.071)], [(28, 31, 0.913)], [(29, 31, 0.655), (30, 32, 0.262)], [(29, 32, 0.571), (30, 33, 0.298)]]


def irreversible_cv(ep, a, rate, lo, hi, cycles=1, step=0.002, seed=0, alpha=0.5):
    """CV eines irreversiblen Ein-Elektronen-Schritts: i = a·κ(E)·θ mit κ ~ exp(αF(E − E₀)/RT) und dem Oberflächenanteil
    θ = 1 − m/a (m: Halbintegral des Stroms, Grünwald–Letnikov); a = nFAc√D in µA s^½, rate in mV/s, ep: Peakpotential.
    -> ([(E, I in µA) je Zyklus], Zeiten in s) wie `demo.cv_cycles`."""
    from elucida.tabs import sec as SEC
    up = np.arange(lo, hi + step / 2, step)
    one = np.concatenate([up, up[-2:0:-1]])
    E = np.concatenate([one] * cycles + [up[:1]])
    n, h = len(E), step / (rate / 1000.0)
    w = np.cumprod(np.r_[1.0, 1.0 - 0.5 / np.arange(1, n)])
    f = alpha * SEC.F_RT
    # Am Peak gilt κ/√(αFv/RT) = e^0.78 (Nicholson und Shain, E_p = E⁰ − RT/αF·[0.78 − ln …])
    kappa = np.sqrt(f * rate / 1000.0) * np.exp(np.clip(0.78 + f * (E - ep), -60, 60))
    i = np.zeros(n)
    for k in range(n):
        past = np.dot(w[1:k + 1], i[k - 1::-1][:k]) if k else 0.0
        i[k] = a * kappa[k] * (1.0 - np.sqrt(h) * past / a) / (1.0 + kappa[k] * np.sqrt(h))
    i += np.where(np.r_[True, np.diff(E) > 0], 1.0, -1.0) * 1.4e-3 * rate + 0.4 * (E - lo)
    i += np.random.default_rng(seed).normal(0, 0.02, n)
    cut = [k * len(one) for k in range(1, cycles)]
    return list(zip(np.split(E, cut), np.split(i, cut))), np.arange(n) * h


def frontier(m, n=2):
    """Atome des π-Systems und Koeffizienten von HOMO−n+1 … LUMO+n−1 (Hückel, wie `demo.huckel_frontier`), nur fürs Aussehen."""
    pi = [a.GetIdx() for a in m.GetAtoms() if a.GetAtomicNum() in (6, 7)
          and (a.GetIsAromatic() or any(b.GetBondTypeAsDouble() == 3 for b in a.GetBonds()))]
    pos = {i: k for k, i in enumerate(pi)}
    H = np.diag([0.5 if m.GetAtomWithIdx(i).GetAtomicNum() == 7 else 0.0 for i in pi])
    for b in m.GetBonds():
        i, j = b.GetBeginAtomIdx(), b.GetEndAtomIdx()
        if i in pos and j in pos:
            H[pos[i], pos[j]] = H[pos[j], pos[i]] = 1.0
    x, C = np.linalg.eigh(H)
    order, occ = np.argsort(-x), len(pi) // 2
    return pi, [C[:, order[k]] for k in range(occ - n, occ + n)]


def load(w, inp, name, samples, m3, P):
    """Overlay, CV und DFT von S2 füllen. samples: Proben der Verdünnungsreihe, m3/P: Molekül und Geometrie wie im Kristall."""
    from elucida.app import demo as D
    c = D.COMPOUNDS[name]
    lam0 = c["uv"][0][0]
    calc = D.tddft_out(inp / f"{name}_TD-DFT.out", STATES, parts=PARTS, n_occ=31)
    win = dict(nlo=lam0 - 14, nhi=lam0 + 26)
    w.ov_state.update(entries=[
        dict(win, kind="exp", file=str(inp / f"{name}_UV-Vis.csv"), sample=samples[2], label="exp.", color="#000000", visible=True,
             own_norm=False, conc=c["concs"][2], unit="uM", mw=c["mw"], d=1.0),
        dict(win, kind="calc", file=str(calc), label="TD-DFT", color="#1764e8", visible=True, own_norm=False, fwhm=0.35, shift=0.0)],
        mode="norm", sticks=True, stick_mode="band", x_auto=False, x_min=230.0, x_max=400.0, **win)
    d = inp / "cv"
    d.mkdir(parents=True, exist_ok=True)
    files = []
    for stem, (cyc, t), rate in ((f"{name}_CV_100mVs", irreversible_cv(E_IRR, 21.7, 100, 0.20, 1.50, cycles=2, seed=4), 100),
                                 (f"{name}_CV_Fc", D.cv_cycles([(D.E_FC, 17.4)], 200, D.E_FC - 0.40, D.E_FC + 0.40, cycles=2, seed=5), 200)):
        D.write_dta(d / f"{stem}.DTA", cyc, rate, cycle_col=True, times=t, ircomp=False)
        files.append(str(d / f"{stem}.DTA"))
    w.cv_state["files"] = [dict(file=files[0], uid="cv0", visible=True, color="#000000", label="100 mV s-1"),
                           dict(file=files[1], uid="cvref", visible=False, color="#000000", label="Fc")]
    w.cv_state.update(couples=[[E_IRR - 0.70, E_IRR + 0.2]], ref_mode="internal", ref_uid="cvref", ref_lo=D.E_FC - 0.2,
                      ref_hi=D.E_FC + 0.2, ref_compound="fc", ref_value=0.0, cycle=1, cap_conc="1 mM", cap_solvent="CH2Cl2",
                      cap_el="0.1 M n-Bu4NPF6", acs_we="glassy carbon (3 mm)", acs_ce="Pt wire", acs_gas="argon",
                      acs_device="Example Instruments P-100 potentiostat")
    w.dft_tab.load_xyz(str(D.make_orca(inp / "dft" / f"{name}_opt_freq.out", f"{name}_opt_freq", m3, P, -363.284617,
                                       homo_lumo=(-6.87, -1.21))))
    atoms, coefs = frontier(m3)
    for no, coef in sorted(zip(range(29, 33), coefs), key=lambda x: x[0] == 30):      # HOMO zuletzt: die Einzelansicht zeigt ihn
        w.dft_tab.load_cube(str(D.orbital_cube(inp / "dft" / f"{name}_opt_freq.mo{no}a.cube", m3, P, atoms, coef)))
    w.dft_tab.entry()["orbpanel"] = dict(on=True, below=1, above=1, cols=2)
