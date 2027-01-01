"""
elucida/core/evans.py - Evans-Methode: Suszeptibilität und µ_eff in Lösung aus der Verschiebung eines Referenzsignals.

Δν = ν(Referenz in der paramagnetischen Lösung) − ν(Referenz im reinen Lösungsmittel), koaxiale Röhrchen, ein Spektrum
(der Lock hebt sich heraus). Langer Zylinder, cgs-emu (Volumensuszeptibilität κ dimensionslos):
  Feld ∥ Röhrchenachse (supraleitender Magnet):   Δν/ν0 = +(4π/3)·Δκ  ->  χ = +3Δν/(4π·ν0·c)
  Feld ⟂ Röhrchenachse (Elektro-/Permanentmagnet): Δν/ν0 = −(2π/3)·Δκ  ->  χ = −3Δν/(2π·ν0·c)
Das Vorzeichen gilt auf der Frequenz- bzw. δ-Skala (Lorentz-Kugel 4π/3 minus Entmagnetisierung 0 bzw. 2π); Evans (J. Chem.
Soc. 1959, 2003) zählt die Verschiebung im Feld, daher dort umgekehrt. Faktoren und relatives Vorzeichen: Live & Chan, Anal.
Chem. 1970, 42, 791; Schubert, J. Chem. Educ. 1992, 69, 62.
Lösungsmittel (Massensuszeptibilität χ0, Dichten d0 rein, ds Lösung): χ_g = … + χ0 + χ0·(d0 − ds)/m. Beide Glieder heben
sich weitgehend auf (Grant, J. Chem. Educ. 1995, 72, 39): nur beide zusammen oder keines, nie nur das erste.
Gegenprobe: bei 60 MHz und ⟂ ist µ_eff = 2.522e-4·√(Δν·T/c) mit c in mol/cm³ (Loeliger & Scheffold, zitiert bei Grant 1995).
χ_para = χ_M − χ_dia (χ_dia < 0, eingegeben; Bain & Berry, J. Chem. Educ. 2008, 85, 532); µ_eff = √(3k_B/(N_A·µ_B²)·χ·T)
= 2.828·√(χ·T). Alles in cm³ mol⁻¹ (emu mol⁻¹); nichts ist vorbelegt.
"""
from __future__ import annotations

import math

from elucida.core import tables as TBL
from elucida.core.calc_common import K_B, MU_B, N_A, Refused, note, number, plain, pm, positive, propagate, sig, uncertainties

GEOMETRY = {"parallel": 3.0 / (4.0 * math.pi), "perpendicular": -3.0 / (2.0 * math.pi)}
MU_FACTOR = 3.0 * K_B * 1e7 / (N_A * (MU_B * 1e3) ** 2)          # 7.997 (cgs: erg K⁻¹, erg G⁻¹); √ = 2.828
BASIS = ("molar", "mass", "mass_fraction")
_WORD = {"dnu": "frequency shift", "c": "concentration", "T": "temperature", "chi_dia": "diamagnetic correction",
         "M": "molar mass", "chi0": "solvent susceptibility", "d0": "solvent density", "ds": "solution density"}


def evans(dnu_Hz, nu0_MHz, T_K, conc, basis, geometry, chi_dia=None, M=None, solvent=None, density=None, u=None):
    """basis: „molar“ (conc in mmol/L), „mass“ (mg je mL Lösung) oder „mass_fraction“ (mg je g Lösung, braucht ds in `density`
    oder `solvent`). geometry: „parallel“/„perpendicular“ (Feld zur Röhrchenachse), nie vorbelegt. M [g/mol] für die
    Massenformen und die Lösungsmittelkorrektur. solvent: {"chi0" [cm³/g], "d0", "ds" [g/cm³]} (alle drei) oder None.
    density: {"measured" [g/cm³], "prepared"}: Dichte bei Mess- und Ansatztemperatur (die Konzentration folgt der Dichte)
    oder None. chi_dia [cm³/mol] < 0 oder None (nicht korrigiert). u: Standardunsicherheiten zu „dnu, c, T, chi_dia, M,
    chi0, d0, ds“ in den Einheiten der Eingaben."""
    if geometry not in GEOMETRY:
        raise Refused("geometry")
    if basis not in BASIS:
        raise Refused("basis")
    vals = {"dnu": number("shift", dnu_Hz), "c": positive("conc", conc), "T": positive("temp", T_K)}
    nu0 = positive("freq", nu0_MHz) * 1e6
    if vals["dnu"] == 0:
        raise Refused("shift_zero")
    if vals["dnu"] * GEOMETRY[geometry] < 0:                          # Vorzeichen passt nicht: vertauscht oder diamagnetisch
        raise Refused("shift_sign", g="calc_geo_" + geometry)
    if chi_dia is not None:
        vals["chi_dia"] = number("chi_dia", chi_dia)
        if vals["chi_dia"] >= 0:
            raise Refused("chi_dia_sign")
    if solvent is not None:
        if any(solvent.get(k) is None for k in ("chi0", "d0", "ds")):
            raise Refused("solvent_partial")
        vals.update(chi0=number("chi0", solvent["chi0"]), d0=positive("density", solvent["d0"]),
                    ds=positive("density", solvent["ds"]))
        if vals["chi0"] >= 0:
            raise Refused("chi0_sign")
    elif basis == "mass_fraction":
        vals["ds"] = positive("density", (density or {}).get("prepared"))
    if basis != "molar" or solvent is not None:
        vals["M"] = positive("molar", M)
    dens = 1.0
    if density is not None and density.get("measured") is not None:
        dens = positive("density", density["measured"]) / positive("density", density.get("prepared"))

    def molar(d):                                                     # mol/cm³ bei Messtemperatur
        c = d["c"] * 1e-6 if basis == "molar" else d["c"] * 1e-3 / d["M"] * (d["ds"] if basis == "mass_fraction" else 1.0)
        return c * dens

    def chi_m(d):
        chi = GEOMETRY[geometry] * d["dnu"] / (nu0 * molar(d))
        if solvent is not None:                                       # molare Form: χ0·M + χ0·(d0 − ds)/c
            chi += d["chi0"] * d["M"] + d["chi0"] * (d["d0"] - d["ds"]) / molar(d)
        return chi

    def chi_p(d):
        return chi_m(d) - d.get("chi_dia", 0.0)

    def mu(d):
        return math.sqrt(max(MU_FACTOR * chi_p(d) * d["T"], 0.0))
    if not chi_p(vals) > 0:
        raise Refused("not_para")
    cm, ucm, _, _ = propagate(chi_m, vals, u)
    cp, ucp, _, _ = propagate(chi_p, vals, u)
    m, um, parts, missing = propagate(mu, vals, u)
    warn = []
    if chi_dia is None:
        warn.append(note("no_chi_dia"))
    if density is None or density.get("measured") is None:
        warn.append(note("density_temp"))
    return {"chi_M": cm, "u_chi_M": ucm, "chi_para": cp, "u_chi_para": ucp, "chiT": cp * vals["T"], "mu_eff": m,
            "u_mu": um, "parts": parts, "missing": missing, "inputs": vals, "nu0_MHz": nu0 / 1e6, "basis": basis,
            "geometry": geometry, "solvent": solvent is not None, "density": density if (density or {}).get("measured") is not None else None,
            "c_mol_L": molar(vals) * 1e3, "warnings": warn}


def spin_only(n):
    """µ_so = √(n(n + 2)) für n ungepaarte Elektronen (Vergleichswert, g = 2, ohne Bahnbeitrag)."""
    if n < 0 or n != int(n):
        raise Refused("whole", q="calc_q_unpaired")
    return math.sqrt(n * (n + 2))


def estimated_chi_dia(M):
    """Grobe Schätzung χ_dia ≈ −M/2 · 10⁻⁶ cm³/mol (Bain & Berry 2008): nur auf ausdrücklichen Wunsch, der Text nennt sie."""
    return -positive("molar", M) / 2 * 1e-6


SOURCES = {"pascal": "from Pascal's constants", "estimate": "estimated as −`M`/2 × 10^-6 cm3 mol-1",
           "ligand": "measured on a diamagnetic reference compound"}


@TBL.marks
def methods_text(r, source=None, n=None):
    """Englischer Methodentext aus den benutzten Angaben (cgs-emu). source: Herkunft der diamagnetischen Korrektur (Schlüssel
    aus SOURCES oder eigener Text), n: ungepaarte Elektronen für den Vergleich mit dem Spin-only-Wert."""
    d = r["inputs"]
    par = r["geometry"] == "parallel"
    fac = "3Δν/(4π·ν_0·`c`)" if par else "−3Δν/(2π·ν_0·`c`)"
    m = ["The magnetic susceptibility in solution was determined by the Evans method with coaxial tubes from the frequency "
         f"shift Δν = {plain(d['dnu'])} Hz of the reference signal between the paramagnetic solution and the pure solvent "
         f"(ν_0 = {plain(r['nu0_MHz'])} MHz, `T` = {plain(d['T'])} K, `c` = {pm(r['c_mol_L'] * 1e3, None, n=4)} mmol L-1).",
         f"The molar susceptibility was calculated as χ_M = {fac} (cgs-emu; field "
         + ("parallel" if par else "perpendicular") + " to the tube axis)"
         + ("" if not r["solvent"] else ", including both solvent terms χ_0·`M` + χ_0·`M`·(d_0 − d_s)/`m` with "
            f"χ_0 = {plain(d['chi0'])} cm3 g-1, d_0 = {plain(d['d0'])} g cm-3 and d_s = {plain(d['ds'])} g cm-3 (`M`: molar mass, `m`: mass of the compound per mL of solution)") + "."]
    if not r["solvent"]:
        m.append("The solvent terms were neglected.")
    if r["density"]:
        m.append("The concentration was corrected for the density of the solution at the measurement temperature "
                 f"({plain(r['density']['measured'])} g cm-3; {plain(r['density']['prepared'])} g cm-3 as prepared).")
    m.append(f"A diamagnetic correction of {plain(d['chi_dia'])} cm3 mol-1"
             + (f" ({SOURCES.get(source, source)})" if source else "") + " was applied." if "chi_dia" in d else
             "No diamagnetic correction was applied.")
    if not r["density"]:
        m.append("The concentration was not corrected for the density at the measurement temperature.")
    m.append("Long coaxial tubes were assumed.")
    m.append("The effective magnetic moment was obtained as µ_eff = (3·k_B·χ·`T`/(N_A·µ_B²))1/2 = 2.828(χ`T`)1/2; it refers to the measurement temperature, no Weiss constant was considered.")
    if r["u_mu"] is not None:
        m.append(f"The standard uncertainty was propagated from the {uncertainties(_WORD[k] for k in r['parts'])}"
                 + (", assumed to be independent" if len(r["parts"]) > 1 else "") + "; other contributions are not included.")
    lab = "χ_para" if "chi_dia" in d else "χ_M"
    return (" ".join(m) + f"\n\n{lab} = {pm(r['chi_para'], r['u_chi_para'], 'cm3 mol-1')}, "
            f"χ`T` = {pm(r['chiT'], None, 'cm3 K mol-1')}, µ_eff = {pm(r['mu_eff'], r['u_mu'], 'µ_B')} at {plain(d['T'])} K"
            + (f" (spin-only value for {n:g} unpaired electron{'' if n == 1 else 's'}: {sig(spin_only(n))} µ_B)" if n is not None else "") + ".")
