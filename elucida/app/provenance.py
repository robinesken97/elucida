"""elucida/app/provenance.py - woher ein verglichener Wert kommt: Verfahren, genaue Bedeutung und die Bedingungen, unter denen er entstand.

Nur, was im Stand der Verbindung steht (Felder und Kopfdaten der Tabs); was dort fehlt, wird nicht ergänzt. Die Texte kommen in
Unterschrift, Methodentext und Fußnoten (englisch, ohne Namen des Programms); weichen Bedingungen ab, sagt es ein Hinweis unter dem Bild."""
from __future__ import annotations

import html
import re

from elucida.app import comparison as CMP
from elucida.app.i18n import T

# Art der Angabe -> Text davor (englisch). Reihenfolge = Reihenfolge im Satz
LEAD = {"level": "calculated at ", "program": "", "kind": "", "ref": "vs. ", "fit": "", "ion": "", "conc": "", "solvent": "in ", "el": "", "temp": "", "rate": "", "ex": "*λ*_{ex} = ",
        "em": "*λ*_{em} = ", "lam": "*λ* = ", "reagent": "reagent: "}
CHEM = ("solvent", "el", "reagent")                          # Formeln mit tiefgestellten Zahlen
PULSE = {"": "cyclic voltammetry", "DPV": "differential pulse voltammetry", "SWV": "square-wave voltammetry"}
MEAN = {"amp": "amplitude-weighted average of a biexponential fit", "int": "intensity-weighted average of a biexponential fit"}


def origin(key):
    """(Verfahren, was die Zahl ist) eines Tab-Werts als Markup (englisch)."""
    m = re.fullmatch(r"cv\d+_(e12|epa|epc|dep)", key)
    if m:
        return "voltammetry", {"e12": "mean of anodic and cathodic peak potential", "epa": "anodic peak potential", "epc": "cathodic peak potential",
                               "dep": "separation of anodic and cathodic peak potential"}[m.group(1)]
    if key.startswith("xr:"):
        return "single-crystal X-ray diffraction", ""
    return {"mw": ("calculated from the molecular formula", ""), "mp": ("melting point", ""), "uv_lam": ("UV–Vis absorption", "band maximum"),
            "uv_eps": ("UV–Vis absorption", "molar absorption coefficient at the band maximum"), "fl_abs": ("UV–Vis absorption", "band maximum"),
            "fl_em": ("photoluminescence", "emission maximum"), "fl_stokes": ("photoluminescence", "difference of absorption and emission maximum"),
            "fx_phi": ("photoluminescence", "quantum yield as entered"), "fx_tau": ("photoluminescence decay", ""),
            "epr_g": ("EPR spectroscopy", ""), "epr_D": ("EPR spectroscopy", ""), "epr_ED": ("EPR spectroscopy", ""),
            "dft_eel": ("quantum-chemical calculation", "electronic energy"), "dft_g": ("quantum-chemical calculation", "Gibbs energy"), "dft_homo": ("quantum-chemical calculation", "orbital energy"),
            "dft_lumo": ("quantum-chemical calculation", "orbital energy"), "dx_gap": ("quantum-chemical calculation", "difference of the orbital energies, not an excitation energy"),
            "syn_yield": ("synthesis", ""), "hrms_calc": ("HRMS", "calculated"), "hrms_found": ("HRMS", "measured"), "hrms_dev": ("HRMS", "deviation"),
            "td_lam": ("calculated absorption spectrum", "strongest transition"), "td_f": ("calculated absorption spectrum", "strongest transition"), "td_E": ("calculated absorption spectrum", "strongest transition"),
            "uk_lam": ("UV–Vis kinetics", "wavelength evaluated"), "uk_rest": ("UV–Vis kinetics", ""), "uk_half": ("UV–Vis kinetics", "from the first-order fit"),
            "sec_e12": ("spectroelectrochemistry", "apparent potential"), "hx_cycle": ("cell cycling", ""), "hx_day": ("cell cycling", ""),
            "hx_r2": ("cell cycling", ""), **{k: ("cell cycling", "") for k in ("hc_q", "hc_first", "hc_last", "hc_ret", "hc_ce", "hc_n", "hc_h")}}.get(key, ("", ""))


def facts(key, rec, m) -> dict:
    """{Art der Angabe: Text} des Werts dieser Verbindung, Reihenfolge wie LEAD; leere Angaben fehlen."""
    t, out = rec["tabs"], {}
    get = lambda src: t.get(src) or {}                       # noqa: E731
    src = CMP.col_source(key)
    if src == "cv":
        f, cap = CMP.cv_file(rec, m) or {}, get("cv").get("cap") or {}
        out = {"ref": f.get("ref"), "kind": PULSE.get(f.get("pulse") or "", "pulse voltammetry"), "conc": cap.get("conc"), "solvent": cap.get("solvent"),
               "el": cap.get("el"), "temp": cap.get("temp"), "rate": f"{f['rate']:g} mV s-1" if f.get("rate") and not f.get("pulse") else ""}
    elif src == "sec":
        out = {"ref": get("sec").get("ref") if key == "sec_e12" else "", "solvent": (get("sec").get("cap") or {}).get("solvent")}
    elif src == "eps":
        out = {"solvent": (CMP.eps_series(rec, m) or {}).get("solvent")}
    elif src in ("fluo", "x_fluo"):
        f = get("fluo")
        out = {"solvent": f.get("solvent")}
        if key == "fx_tau":
            vary = next((x.get("vary") or {} for x in (get("x_fluo").get("traces") or {}).get("decay") or []), {})
            out.update(kind=MEAN.get(get("x_fluo").get("tau_kind"), "monoexponential fit"), ex=vary.get("ex"), em=vary.get("em"))
        elif key in ("fl_em", "fl_stokes") and f.get("ex"):
            out["ex"] = f"{f['ex']:.0f} nm"
    elif src in ("dft", "x_dft"):
        c = CMP.MORE.calc(rec, m) or {}
        out = {"level": c.get("level") or CMP.auto_value("dft_method", rec, m).lstrip("! "), "program": c.get("prog")}
    elif src in ("hcell", "x_hcell"):
        cap = get("hcell").get("cap") or {}
        out = {"fit": CMP.auto_value("hx_fit", rec, m) and "fit: " + CMP.auto_value("hx_fit", rec, m) if src == "x_hcell" else "", "conc": cap.get("cap_conc"),
               "solvent": cap.get("cap_solvent")}
    elif src == "uvkin":
        cap, lam = get("uvkin").get("cap") or {}, get("uvkin").get("lam")
        out = {"conc": cap.get("conc"), "solvent": cap.get("solvent"), "reagent": cap.get("reagent"), "lam": f"{lam} nm" if lam and key != "uk_lam" else ""}
    elif src == "hrms":
        out = {"ion": get("hrms").get("ion")}
    elif src == "overlay":
        out = {"kind": (CMP.td_calc(rec, m) or {}).get("label")}
    return {k: str(out[k]).strip() for k in LEAD if str(out.get(k) or "").strip()}


def markup(kind, text):
    """Angabe als Markup der Tabellen (*kursiv*, _{tief}, ^{hoch})."""
    from elucida.si.lines import chem_html
    if kind == "ref":
        return LEAD[kind] + re.sub(r"\$\^\{(.*?)\}\$", r"^{\1}", text)
    if kind not in CHEM and kind != "rate":
        return LEAD[kind] + CMP._esc(text)
    h = CMP._esc(text)
    h = re.sub(r"<(sub|sup)>(.*?)</\1>", lambda x: ("_{" if x[1] == "sub" else "^{") + x[2].replace("-", "−") + "}", chem_html(h))
    return LEAD[kind] + html.unescape(h)


def said(cond):
    """Nennen die Bedingungen das Verfahren schon?"""
    return "voltammetry" in cond or "calculated at" in cond


def phrase(key, rows, skip=()) -> str:
    """Bedingungen einer Größe über alle Verbindungen (Markup): gleiche einmal, abweichende je Verbindung.
    rows: [(Name als Markup, Stand, Mitglied)]."""
    got = [(n, facts(key, rec, m)) for n, rec, m in rows]
    out = []
    for k in LEAD:
        if k in skip:
            continue
        vals = [(n, f.get(k, "")) for n, f in got]
        if not any(v for _n, v in vals):
            continue
        groups = {}
        for n, v in vals:
            groups.setdefault(v, []).append(n)
        out.append(next(markup(k, v) for v in groups) if len(groups) == 1 else
                   ", ".join(f"{markup(k, v) if v else ('electrolyte' if k == 'el' else NAME.get(k, k)) + ' not given'} ({', '.join(ns)})" for v, ns in groups.items()))
    return ", ".join(out).replace("in , ", "")


NAME = {"level": "level of theory", "ref": "reference", "conc": "concentration", "temp": "temperature", "rate": "scan rate", "ex": "excitation", "em": "detection", "lam": "wavelength"}


def differ(keys, rows, label=str) -> list:
    """Hinweise (Sprache der Oberfläche), mit dem Namen der Größe (label: Schlüssel -> Text): Größen, deren Werte unter verschiedenen Bedingungen entstanden. rows wie bei `phrase`, Namen als Text."""
    out = []
    for key in keys:
        got = [(n, facts(key, rec, m)) for n, rec, m in rows]
        for k in LEAD:
            vals = [(f.get(k, ""), n) for n, f in got]
            if k != "ion" and len({v for v, _n in vals}) > 1:
                out.append(label(key) + ": " + T("cmp_cv_vary", what=T("cmp_prov_" + k), vals=", ".join(f"{CMP.ref_plain(v) or T('cmp_cv_unknown')} ({n})" for v, n in vals)))
    return list(dict.fromkeys(out))


def table_notes(cols, rows, typed) -> list:
    """Fußnoten „Herkunft und Bedingungen“ (englisch, Markup). cols: [(Schlüssel, Kopf ohne Einheit)], rows: [(Name, Stand, Mitglied,
    {unveränderte Schlüssel})], typed: von Hand eingetragene Werte als Text."""
    groups = {}
    for key, head in cols:
        mine = [(n, r, m) for n, r, m, own in rows if key in own and CMP.auto_value(key, r, m)]
        skip = () if key == "fx_phi" else {"x_fluo": ("kind",), "x_hcell": ("fit",), "x_dft": ("level", "program")}.get(CMP.MORE.SOURCE.get(key), ())
        cond = phrase(key, mine, skip) if mine else ""       # skip: steht schon in den Fußnoten aus `compare_more.notes`
        if not mine or skip and not cond:
            continue
        src, what = origin(key)
        groups.setdefault(", ".join(x for x in ("" if said(cond) else src, cond) if x), []).append(head + (f" ({what})" if what else ""))
    out = [f"{', '.join(hs)}: {text}." for text, hs in groups.items() if text]
    return out + ([f"Entered by hand: {'; '.join(typed)}."] if typed else [])
