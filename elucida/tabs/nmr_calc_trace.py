"""elucida/tabs/nmr_calc_trace.py - Herkunft der Zahlen auf der Seite „Rechnungen“ (NMR-Tab): Formel, jede Eingabe mit Einheit und
Herkunft, jede Korrektur mit „angewendet“ oder „nicht angewendet“, jede Annahme beim Namen. Dieselbe Tabelle steht auf der
Seite, in der SI, in Excel und als CSV.

Herkunft „aus der Messdatei“ steht im Zustand (`from`: Liste der Schlüssel); wer den Wert ändert, macht ihn zu „eingetragen“
(`nmr_calc_panel.calc_put`)."""
from __future__ import annotations

from pathlib import Path

from elucida.app import style as STYLE
from elucida.core import dosy as DO
from elucida.core import nmr_calc_eval as NCE
from elucida.core import qnmr as QN
from elucida.core.calc_common import plain, pm, sig
from elucida.core.nmr_nuclei import sup

BASIS_UNIT = {"molar": "mmol L⁻¹", "mass": "mg mL⁻¹", "mass_fraction": "mg g⁻¹"}
GRADIENT_UNIT = {"Gcm": "G cm⁻¹", "Tm": "T m⁻¹", "pct": "%"}


class _Rows(list):
    """Zeilen [Größe, Wert, Herkunft oder Erläuterung]."""

    def __init__(self, part, t):
        super().__init__()
        self.part, self.t, self.read = part, t, set(part.get("from") or ())

    def origin(self, key):
        return self.t("nc_o_file" if key in self.read else "nc_o_typed")

    def val(self, name, key, unit="", u=None, origin=None, scale=1.0):
        v = self.part.get(key)
        if v is None:
            return
        err = self.part.get(u) if u else None
        text = pm(scale * v, err, n=12) if err else ("−" if scale * v < 0 else "") + plain(abs(v))
        self.append([name + (f" [{unit}]" if unit else ""), STYLE.num(text, float(scale * v)), origin or self.origin(key)])

    def say(self, item, state, text):
        """Korrektur oder Annahme: state yes | no | assumed | checked | unchecked."""
        self.append([self.t("nc_t_" + item), self.t("nc_is_" + state), text])


def evans(p, d, calc, t):
    R, r = _Rows(p, t), d["res"]
    if p.get("how", "lines") == "lines":
        for k in ("para", "ref"):
            n = calc.name_of(p.get(k + "_uid"))
            R.val(t("nc_q_" + k), k, "ppm", origin=t("nc_o_pick", n=n) if n else None)
    else:
        R.val("Δν", "dnu", "Hz", "u_dnu")
    R.val("ν_0", "nu0", "MHz")
    R.val("T", "T", "K", "u_T")
    R.val(t("nc_c"), "c", BASIS_UNIT[r["basis"]], "u_c")
    if r["basis"] != "molar" or p.get("solv") or p.get("source") == "estimate":
        _molar(R, p, calc, t)
    R.append([t("nc_q_geometry"), t("nc_" + r["geometry"]), t("nc_o_chosen") + ", " + t("nc_o_factor", f="3/(4π)" if r["geometry"] == "parallel" else "−3/(2π)")])
    src = p.get("source")
    if src in ("pascal", "ligand"):
        R.val("χ_dia", "chi", "10⁻⁶ cm³ mol⁻¹", "u_chi", origin=f"{t('nc_o_typed')}: {t('nc_s_' + src)}", scale=-1)
    elif src == "estimate":
        R.append(["χ_dia [10⁻⁶ cm³ mol⁻¹]", STYLE.num(plain(r["inputs"]["chi_dia"] * 1e6), r["inputs"]["chi_dia"] * 1e6), t("nc_s_estimate")])
    for k in ("dp", "dm"):
        if r["density"] or k == "dp" and r["basis"] == "mass_fraction":
            R.val(t("nc_" + k), k, "g cm⁻³")
    if r["solvent"]:
        R.val("χ_0", "chi0", "10⁻⁶ cm³ g⁻¹", scale=-1)
        R.val(t("nc_d0"), "d0", "g cm⁻³")
        R.val(t("nc_ds"), "ds", "g cm⁻³")
    R.append(["k_B, N_A, µ_B", "2.828", t("nc_o_const")])
    dia = "chi_dia" in r["inputs"]
    R.say("dia", "yes" if dia else "no", "χ_para = χ_M − χ_dia" if dia else t("nc_x_dia"))
    R.say("solv", "yes" if r["solvent"] else "no", t("nc_x_solv_yes" if r["solvent"] else "nc_x_solv_no"))
    R.say("dens", "yes" if r["density"] else "no", t("nc_x_dens_yes" if r["density"] else "nc_x_dens_no"))
    R.say("temp", "no", t("nc_x_temp"))
    R.say("tube", "assumed", t("nc_x_tube"))
    R.say("line", "assumed", t("nc_x_line"))
    R.say("curie", "no", t("nc_x_curie"))
    if d["n"] is not None:
        R.say("so", "assumed", t("nc_x_so"))
    return R


def _molar(R, p, calc, t):
    if p.get("M"):
        R.val(t("nc_M"), "M", "g mol⁻¹")
    elif calc.M():
        R.append([t("nc_M") + " [g mol⁻¹]", STYLE.num(plain(calc.M()), float(calc.M())), t("nc_o_comp")])


def qnmr(p, d, calc, t):
    R, r, raw = _Rows(p, t), d["res"], bool(p.get("uid"))
    R.append([t("nc_ints"), t("nc_x_areas", n=1 + len(p["sig"])), t("nc_o_areas", n=calc.name_of(p.get("uid")) or "–") if raw else t("nc_o_typed")])
    if raw and calc.spectrum(p["uid"]) is not None:
        x = calc.spectrum(p["uid"])["proc"]
        if x["own"]:
            R.append(["LB [Hz]", plain(x["lb"]) if x["lb"] else "0", t("nc_o_spec")])
        if x["phase"]:
            R.append(["PHC0, PHC1 [°]", f"{x['phc0']:.1f}, {x['phc1']:.1f}".replace("-", "−"), t("nc_o_spec")])
        off = x["baseline"] == "off" or not x["applied"]
        R.say("base", "no" if off else "yes", t("nc_base_none" if off else "nc_base_of"))
    if p.get("u_I"):
        R.val(t("nc_u_I"), "u_I", "%")
    for s, n in zip(p["sig"], range(1, 99)):
        R.append([f"{t('nc_N')}, {s.get('name') or t('nc_signal_n', n=n)}", f"{s['N']:g}", t("nc_o_eval" if s.get("nf") else "nc_o_typed")])
    name = p.get("s_name") or t("nc_standard")
    for key, label, unit, u in (("s_N", "nc_N", "", None), ("s_m", "nc_m", "mg", "u_sm"), ("s_M", "nc_M", "g mol⁻¹", None), ("s_P", "nc_s_P", "%", "u_sP")):
        R.val(f"{t(label)}, {name}", key, unit, u, origin=t("nc_o_eval") if key == "s_N" and key in R.read else None)
    if r["kind"] == "purity":
        R.val(f"{t('nc_m')}, {t('nc_sample')}", "m", "mg", "u_m")
        _molar(R, p, calc, t)
    else:
        R.val(t("nc_n_lim"), "n_lim", "mmol", "u_lim")
        R.append([t("nc_ratio") + " ν", plain(r["ratio"]), t("nc_o_typed" if p.get("ratio") else "nc_o_default")])
    rep, t1, ang = r["relax"]
    if rep is not None:
        R.append([t("nc_repeat") + " [s]", STYLE.num(plain(round(rep, 4)), float(rep)), t("nc_o_typed") if p.get("repeat") else t("nc_o_aqd1")])
    R.val(t("nc_t1"), "t1", "s")
    if ang is not None or rep is not None and t1 is not None:
        R.append([t("nc_pulse") + " [°]", plain(ang if ang is not None else 90), t("nc_o_typed" if ang is not None else "nc_o_default")])
    ok = rep is not None and t1 is not None
    R.say("relax", "no", t("nc_x_relax", f=sig(rep / t1, 2), p=sig(100 * QN.recovery(rep, t1, 90.0 if ang is None else ang))) if ok else t("nc_x_relax_open"))
    R.say("overlap", "checked" if raw else "unchecked", t("nc_x_overlap" if raw else "nc_x_overlap_open"))
    R.say("equal", "assumed", t("nc_x_equal"))
    if r["u"] is not None:
        R.say("unc", "yes", t("nc_x_unc"))
    else:
        R.say("unc", "no", t("nc_x_unc_open"))
    return R


def dosy(p, d, calc, t):
    R, r = _Rows(p, t), d["res"]
    ser = p.get("ser")
    R.append([t("nc_table"), t("nc_x_steps", n=len(r["g"]), m=len(d["fits"])), Path(ser).name if ser else t("nc_o_typed")])
    R.append([t("nc_kind"), t("nc_" + p["gradient"]) + f" [{GRADIENT_UNIT[p['unit']]}]", t("nc_o_difflist") if "gradient" in R.read else t("nc_o_typed")])
    R.val(t("nc_gmax"), "gmax", "G cm⁻¹")
    R.append([t("nc_seq"), t("nc_short_" + p["seq"]), R.origin("seq")])
    R.append([t("nc_shape"), t("nc_sh_" + p["shape"]), R.origin("shape")])
    R.val(t("nc_delta"), "delta", "ms")
    R.val(t("nc_Delta"), "Delta", "ms")
    if r["bipolar"]:
        R.val(t("nc_tau"), "tau", "ms")
    g = DO.gamma_of(r["nucleus"])
    R.append([f"γ\u200b({sup(r['nucleus'])}) [10⁷ rad s⁻¹ T⁻¹]", STYLE.num(f"{g / 1e7:.4f}", g / 1e7), t("nc_o_const" if r["nucleus"] == "1H" else "nc_o_gamma")])
    if ser and p.get("ref"):
        R.append([t("nc_axis") + " [ppm]", STYLE.num(plain(p["ref"]), float(p["ref"])), t("nc_o_names")])
    if ser and p.get("proc"):
        R.append(["LB [Hz]", plain(p["proc"]["lb"]), t("nc_o_default")])
        R.append(["PHC0, PHC1 [°]", ", ".join(plain(x) for x in p["proc"]["ph"]), t("nc_o_phase")])
    radius = any(f.get("rh") for f in r["fits"])
    R.val("T", "T", "K")
    if p.get("eta"):
        R.val("η", "eta", "mPa s", origin=f"{t('nc_o_typed')}: {p['eta_src']}" if p.get("eta_src") else t("nc_o_nosource"))
    if radius:
        R.append(["k_B", "1.380649 × 10⁻²³ J K⁻¹", t("nc_o_const")])
    R.say("shape", "yes", t("nc_x_shape_" + ("eff" if p["gradient"] == "effective" else "peak")))
    if ser:
        R.say("base", "yes", t("nc_x_base"))
    R.say("grad", "no", t("nc_x_grad"))
    R.say("conv", "no", t("nc_x_conv"))
    R.say("temp", "no", t("nc_x_temp" if p.get("T") else "nc_x_temp_open"))
    R.say("mono", "assumed", t("nc_x_mono"))
    if radius:
        R.say("sphere", "assumed", t("nc_x_sphere"))
    return R


ROWS = {"evans": evans, "qnmr": qnmr, "dosy": dosy}


def table(key, p, d, calc, t):
    """(Name der Datei, Blatt, Kopf, Zeilen) der Eingaben, Korrekturen und Annahmen zu einem Ergebnis."""
    name = {"evans": "Evans", "qnmr": "qNMR", "dosy": "DOSY"}[key]
    return name + "_inputs", name + " inputs", [t("nc_col_in"), t("nc_col_v"), t("nc_col_origin")], list(ROWS[key](p, d, calc, t))


def formula(key, p, d, t):
    """Benutzte Formeln mit Größen-Markierung wie im Methodentext."""
    r = d["res"]
    if key == "evans":
        chi = "3Δν/(4π·ν_0·`c`)" if r["geometry"] == "parallel" else "−3Δν/(2π·ν_0·`c`)"
        dia = "chi_dia" in r["inputs"]
        return [f"χ_M = {chi}" + (" + χ_0·`M` + χ_0·`M`·(d_0 − d_s)/`m`" if r["solvent"] else "")] + (["χ_para = χ_M − χ_dia"] if dia else []) + \
            [f"µ_eff = 2.828·({'χ_para' if dia else 'χ_M'}·`T`)1/2"]
    if key == "qnmr":
        return ["P_x = (I_x/I_std)·(N_std/N_x)·(M_x/M_std)·(m_std/m_x)·P_std"] if r["kind"] == "purity" else \
            ["n_x = (I_x/I_std)·(N_std/N_x)·m_std·P_std/M_std", t("nc_yield") + " = n_x/(ν·n_lim)"]
    k, bip = DO.shape_factors(p["shape"]), r["bipolar"]
    red = DO.reduced_text(p["shape"], k, bip)
    out = [f"`I` = I_0·exp(−`D`·`γ`²·`g`²·{'' if p['gradient'] == 'effective' else '`σ`²·'}`δ`²·`Δ`')", red]
    return out + (["r_H = k_B`T`/(6π`η``D`)"] if any(f.get("rh") for f in r["fits"]) else [])


def meaning(key, d, t):
    """Was das Ergebnis genau bedeutet, samt Bedeutung von ±."""
    r = d["res"]
    if key == "dosy":
        return t("nc_m_dosy") + (" " + t("nc_m_radius") if any(f.get("rh") for f in r["fits"]) else "")
    m = t("nc_m_evans" if key == "evans" else "nc_m_" + r["kind"])
    return m + (" " + t("nc_m_u") if r["u_mu" if key == "evans" else "u"] else "")


assert set(ROWS) == set(NCE.PARTS)
