"""elucida/app/compare_traces.py - Kurven einer Verbindung für den Vergleich „Messkurven“, gelesen aus den Tabs.

Eine Kurve (`trace`) ist ein einfaches dict, für alle Messarten gleich:
  uid, what (welche Messung, Kurztext), x, y (Lücke: None), xl, yl (Achsentitel mit Einheit wie im Tab), unit (y, für den Balken),
  cond (Bedingungen als HTML wie in der Unterschrift des Tabs), same {Schlüssel: Wert} (muss gleich sein, sonst wird die Kurve nicht
  gezeigt), vary {Schlüssel: Wert} (darf verschieden sein, wird dann genannt), labels [[x, y, Text, Seite]], sticks (Strichspektrum),
  fit {x, y} (Fit des Tabs), how (Satz für den Methodentext: was vor dem Vergleich schon gerechnet ist).
x und y sind die Werte des Tabs: hier wird nichts normiert, verschoben oder in eine andere Einheit gebracht."""
from __future__ import annotations

import html
from pathlib import Path

import numpy as np

from elucida.core import uvvis as core

# Inhalt -> Stand, aus dem er kommt (Reihenfolge wie die Tabs)
SOURCE = {"chrom": "x_hplc", "tga": "x_hplc", "dsc": "x_hplc", "raman": "x_irms", "hrms": "x_hrms", "exc": "x_fluo", "decay": "x_fluo",
          "sec_e": "x_sec", "hcell_q": "x_hcell", "hcell_t": "x_hcell", "elys_i": "x_hcell", "elys_q": "x_hcell", "pxrd": "x_xray"}

CHAPTER = {"raman": "irms", "hrms": "irms", "exc": "uvvis", "decay": "uvvis", "sec_e": "sec", "hcell_q": "hcell", "hcell_t": "hcell",
           "elys_i": "hcell", "elys_q": "hcell", "pxrd": "xray"}        # Kapitel der Gesamt-SI; sonst eigene Überschrift


def traces(rec, content) -> list:
    """Kurven eines Inhalts im Stand einer Verbindung."""
    return ((rec["tabs"].get(SOURCE.get(content)) or {}).get("traces") or {}).get(content) or []


MAX_CYCLES = 10
POINTS = 800                                                 # je Kurve; die tiefsten und höchsten Werte bleiben immer
HALF_POINTS = 200                                            # glatte Potentialkurven: so viele Punkte je Halbzyklus genügen


def thin(x, y, n=None):
    from elucida.app import comparison as CMP
    return CMP._thin(x, y, n or POINTS)


def trace(uid, what, x, y, xl, yl, unit="", *, n=None, all_points=False, **more):
    """Eine Kurve; leere Angaben fallen weg."""
    from elucida.app.comparison import _num
    x, y = np.asarray(x, float), np.asarray(y, float)
    xs, ys = ([_num(v) for v in x], [_num(v) for v in y]) if all_points else thin(x, y, n)
    if not all_points and len(xs) < len(x):                # Zahl der Messpunkte: der Methodentext nennt die Auswahl
        more.setdefault("full", len(x))
    return dict(uid=str(uid), what=str(what), x=xs, y=ys, xl=xl, yl=yl, unit=unit, **{k: v for k, v in more.items() if v})


def nm(v):
    """Wellenlänge als Text, ganzzahlig wie überall („532 nm“), leer ohne Angabe."""
    return f"{core.round_half_up(float(v), 0):.0f} nm" if v else ""


# ============================================================================ je Tab
def fluo(tab):
    """Abklingkurve (Zähler, mit Fit) und Anregungsspektrum (Intensität wie gemessen)."""
    st, t, out = tab.st, tab.tau, {}
    if t.data is not None:
        d, r = t.data, t.res
        ex, em = (nm(st.get(k)) for k in ("tau_ex", "tau_em"))
        y = np.asarray(d["y"], float)
        counts = bool(r and r["weighted"])
        cond = ", ".join(x for x in (f"<i>λ</i><sub>ex</sub> = {ex}" if ex else "", f"<i>λ</i><sub>em</sub> = {em}" if em else "") if x)
        fit = None
        if r is not None:
            fx, fy = thin(r["t"], r["fit"])
            fit = {"x": fx, "y": fy, "model": "biexponential" if r["n_exp"] == 2 else "monoexponential"}
        out["decay"] = [trace("decay", Path(st["decay_file"]).stem, d["t"], y, "t [ns]", "counts" if counts else "intensity [arb. u.]",
                              "counts" if counts else "arb. u.", cond=cond, vary={"ex": ex, "em": em}, fit=fit)]
    exc = tab.sample(st["exc_file"], st.get("exc_sample")) if st.get("exc_file") else None
    if exc is not None:
        det = nm(st.get("exc_det"))
        out["exc"] = [trace("exc", exc["name"], exc["x"], exc["y"], "wavelength [nm]", "intensity [arb. u.]", "arb. u.",
                            cond=f"<i>λ</i><sub>em</sub> = {det}" if det else "", vary={"em": det})]
    return out


def half_cycles(tab, e, cycles):
    """[(Zyklus, t [h] seit Beginn des Schritts, Ladung [mAh] oder None, E [V])] aus den Schrittdateien, Laden und Entladen mit Lücke."""
    steps, out = tab.steps_of(e), []
    for n in cycles:
        parts = []
        for kind in ("charge", "discharge"):
            p = steps.get((kind, n))
            if p is None or not Path(p).exists():
                parts = []
                break
            s = tab.step(p)
            t = np.asarray(s["t_s"], float)
            q = None
            if s["I"] is not None:
                i = np.abs(np.asarray(s["I"], float))
                q = np.concatenate([[0.0], np.cumsum((i[1:] + i[:-1]) / 2 * np.diff(t))]) / 3.6
            parts.append(((t - t[0]) / 3600.0, q, np.asarray(s["E"], float)))
        if parts:                                          # nur vollständige Zyklen: ein halber sähe wie ein Abbruch aus
            out.append((n, parts))
    return out


def joined(parts, k):
    """Laden und Entladen als eine Kurve mit Lücke, je höchstens HALF_POINTS Punkte -> (x, y)."""
    xs, ys = [], []
    for p in parts:
        x, y = thin(p[k], p[2], HALF_POINTS)
        xs += ([x[0]] if xs else []) + x
        ys += ([np.nan] if ys else []) + y
    return xs, [np.nan if v is None else v for v in ys]


def hcell(tab):
    """Lade- und Entladekurven einzelner Zyklen (gegen Kapazität und Zeit) und Strom/Ladung der Elektrolysen."""
    from elucida.si.lines import chem_html
    from elucida.tabs import hcell as HC
    from elucida.tabs import hcell_elys as HE
    st, out = tab.st, {}
    yl = f"E [V vs. {HC.ref_axis(st['ref'])}]" if st.get("ref") else "E [V]"
    cond = " in ".join(x for x in ((chem_html(st.get("cap_conc") or "")), chem_html(st.get("cap_solvent") or "")) if x)
    shown = [e for e in st.get("entries") or [] if e.get("visible", True)]
    many = len(shown) > 1
    for e in shown:
        have = sorted({n for _k, n in tab.steps_of(e)})
        if not have:
            continue
        own = HC.parse_cycles(st["cycles"])[0] if st.get("cycles") else []      # die des Tabs zuerst, dann seine Vorgabe
        want = [n for n in dict.fromkeys([*own, *HC.auto_cycles(max(have))]) if n in have]
        want = sorted(want[:MAX_CYCLES])
        for n, parts in half_cycles(tab, e, want):
            uid = f"{e['uid']}:{n}"
            what = (f"{e.get('label', '')}, " if many else "") + f"cycle {n}"
            x, y = joined(parts, 0)
            n_all = sum(len(p[0]) for p in parts)
            full = n_all if n_all > sum(min(len(p[0]), HALF_POINTS) for p in parts) else None
            out.setdefault("hcell_t", []).append(trace(uid, what, x, y, "t [h]", yl, "V", all_points=True, cond=cond, full=full,
                                                       how="The time of each half-cycle starts at zero."))
            if all(p[1] is not None for p in parts):
                x, y = joined(parts, 1)
                out.setdefault("hcell_q", []).append(trace(uid, what, x, y, "Q [mAh]", yl, "V", all_points=True, cond=cond, full=full, how=(
                    "The capacity of each half-cycle was obtained by integrating the recorded current over time (trapezoidal rule), starting at zero.")))
    for r in tab.el.results:
        e = r["e"]
        E = "" if r["E_V"] is None else f"{r['E_V']:g} V".replace("-", "−") + (f" vs. {chem_html(tab.el.st['ref'])}" if tab.el.st.get("ref") else "")
        more = dict(cond=E, vary={"E": html.unescape(E)}, fam="I")
        out.setdefault("elys_i", []).append(trace(e["uid"], e["label"], r["t"], r["I"], "t [s]", "I [A]", "A", **more))
        if r["q"] is not None:
            t, q = HE.running(r["t"], r["I"], r["t0"], r["t1"])
            out.setdefault("elys_q", []).append(trace(e["uid"], e["label"], t, q, "t [s]", "Q [C]", "C", **dict(more, fam="Q", how=(
                "The charge was obtained by integrating the recorded current over time (trapezoidal rule), without subtraction of a blank."))))
    return out


def hplc(main):
    """Chromatogramme, TGA und DSC mit den Beschriftungen des Tabs."""
    from elucida.tabs import hplc as HP
    tab, out = main.hplc_tab, {}
    tab._results = tab.evaluate_all()
    for e in tab.entries():
        r = tab._results.get(e["uid"])
        if e["kind"] == "report" or r is None or isinstance(r, Exception):
            continue
        spec = tab.entry_spec(e, r)
        if spec is None:
            continue
        cfg, (c, *_), labels = spec
        y = np.asarray(c["y"], float)
        unit = {"chrom": lambda: r["curve"]["y_unit"], "tga": lambda: "%" if cfg["ylabel"].endswith("[%]") else r["curve"]["unit"],
                "dsc": lambda: r["curve"]["unit"]}[e["kind"]]()
        vary = {"rate": f"{e['rate']:g} K/min" if e.get("rate") else "", "gas": e.get("gas") or ""}
        if e["kind"] == "chrom":
            vary = {"det": nm(r["curve"].get("wavelength") or e.get("lam"))}
        labs = [[float(q["lam"]), float(q["y"]), q["text"], q.get("side", "above")] for q in labels]
        how = "The mass is given relative to the first data point." if e["kind"] == "tga" and unit == "%" and r["curve"]["unit"] == "mg" else ""
        out.setdefault(e["kind"], []).append(trace(
            e["uid"], e["label"], c["x"], y, cfg["xlabel"], cfg["ylabel"], HP.unit_math(unit) if unit else "", cond="; ".join(tab._conditions(e)),
            same={"exo": e.get("exo") or "?"} if e["kind"] == "dsc" else {}, vary=vary, labels=labs, how=how,
            lab={"tga": "mass loss of each step", "chrom": {"t": "retention times in min"}.get(tab.st["peak_labels"], "")}.get(e["kind"], "") if labs else ""))
    return out


def hrms(main):
    """Gemitteltes Massenspektrum und berechnetes Isotopenmuster im Bereich des Tabs (relativ zum höchsten Peak dort)."""
    tab = main.hrms_tab
    spec = tab.figure_spec()
    if spec is None:
        return {}
    cfg, _curves, labels, sticks = spec
    lo, hi = cfg["xlim"]
    ion = tab._ion
    from elucida.tabs import ir_ea as HR
    same, head = {"pol": tab.polarity()}, HR.adduct_ui(tab.adduct())
    yl = "relative intensity [%]"
    how = f"Relative to the highest peak between <i>m</i>/<i>z</i> {lo:.2f} and {hi:.2f}."
    out = [trace("meas", head, sticks[0]["x"], sticks[0]["h"], cfg["xlabel"], yl, "%", all_points=True, sticks=True, same=same, cond=html.escape(head),
                 labels=[[float(q["lam"]), float(q["y"]), q["text"], "above"] for q in labels if q["y"] >= 0], range=[lo, hi], how=how, lab="<i>m</i>/<i>z</i>")]
    pat = tab.pattern() if ion else []
    if pat:
        out.append(trace("calc", f"{head}, calc.", [m for m, _ in pat], [v for _, v in pat], cfg["xlabel"], yl, "%", all_points=True, sticks=True,
                         same=same, cond=f"calculated for {html.escape(head)}", range=[lo, hi]))
    return {"hrms": out}


def raman(main):
    tab = main.irms_tab
    sp = tab.raman_spectrum()
    if sp is None:
        return {}
    from elucida.tabs import ir_ea as IR
    exc = f"{IR.exc_text(tab.st['ram_exc'])} nm" if tab.st.get("ram_exc") else ""
    labs = []
    if tab.st.get("ir_labels"):
        labs = [[float(p["wn"]), float(np.interp(p["wn"], sp["wn"], sp["y"])), IR.wn_text(p["wn"]), "above"] for p in tab.raman_used()]
    return {"raman": [trace("raman", Path(tab.st["ram_file"]).stem, sp["wn"], sp["y"], "Raman shift [cm$^{-1}$]", "intensity [arb. u.]", "arb. u.",
                            cond=f"<i>λ</i><sub>exc</sub> = {exc}" if exc else "", vary={"laser": exc}, labels=labs, lab="band positions in cm<sup>−1</sup>" if labs else "")]}


def pxrd(main):
    """Gemessenes Pulverdiffraktogramm (Zählrate wie in der Datei) und das berechnete der Struktur mit den Einstellungen des Tabs."""
    from elucida.core import pxrd as PX
    tab, out = main.xray_tab, []
    many = sum(bool((e.get("pxrd") or {}).get("file")) for e in tab.entries()) > 1
    for e in tab.entries():
        px, name = e.get("pxrd") or {}, e.get("name") or e["block"]
        m = tab.pxrd_measured(e) if px.get("file") else None
        if m is None:
            continue
        same = {"anode": f"{px['anode']} Kα"}
        out.append(trace(f"{e['uid']}:m", f"{name}, measured" if many else "measured", m["x"], m["y"], "2θ [°]", "intensity [arb. u.]", "arb. u.", same=same,
                         cond=f"{px['anode']} K<i>α</i>"))
        spec = tab.pxrd_spec(e)
        if spec is None:
            continue
        c = spec[1][-1]
        tk = PX.temperature(tab.structure(e).block)
        zero = float(px.get("zero") or 0.0)
        out.append(trace(f"{e['uid']}:c", f"{name}, calculated" if many else "calculated", c["x"], c["y"], "2θ [°]", "intensity [arb. u.]", "arb. u.", same=same,
                         cond=f"{px['anode']} K<i>α</i>",
                         how="Calculated from the single-crystal structure" + (f" determined at {tk:.0f} K" if tk is not None else "")
                             + f", pseudo-Voigt profile (FWHM {px['fwhm']:.2f}° in 2<i>θ</i>, <i>η</i> = {px['eta']:.2f})"
                             + (f", shifted by {zero:+.3f}° in 2<i>θ</i>".replace("-", "−") if abs(zero) > 1e-9 else "") + "."))
    return {"pxrd": out} if out else {}


def sec(main):
    """Absorbanz bei den Wellenlängen des Tabs gegen das Potential seiner Achse (Basislinie wie dort); ohne Potentiale keine."""
    from elucida.tabs import cv as CV
    tab = main.sec_tab
    st = tab.st
    sp, E = tab.series()
    if not sp or E is None:
        return {}
    sel = tab.selection(len(sp))
    off, ref = tab.e_offset()
    lam0 = sp[sel[0]]["lam"]
    bl = (lam0 >= 780) & (lam0 <= 820)
    use = st["baseline"] and bl.any()

    def on_grid(s):
        y = np.interp(lam0, s["lam"], s["A"])
        return y - float(np.mean(y[bl])) if use else y
    ys = [on_grid(sp[i]) for i in sel]
    lams = tab._read({"trace_lams": "nm"}, lam0)["trace_lams"]
    if not lams:
        if st["trace_lams"].strip():                         # eingegeben, aber alle abgelehnt: nie still eine andere
            return {}
        lams = [float(lam0[np.argmax(np.abs(ys[-1] - ys[0]))])]
    raw = st["quantity"] == "raw"
    how = ("The absorbance was read" if not raw else "The detector signal was read") + " from the spectra at the wavelength given" \
        + (", after subtracting the mean between 780 and 820 nm." if use else ".")
    x = E[sel] - off
    return {"sec_e": [trace(f"{lam:g}", f"{lam:.0f} nm", x, [float(np.interp(lam, lam0, y)) for y in ys], f"E [V vs. {CV.axis_ref(ref)}]",
                            ("raw signal" if raw else "A") + " [arb. u.]", "" if raw else "arb. u.", all_points=True, marker=True, how=how,
                            cond=f"<i>λ</i> = {lam:.0f} nm", vary={"lam": f"{lam:.0f} nm"}) for lam in lams[:6]]}


READ = {"x_hplc": hplc, "x_hrms": hrms, "x_irms": raman, "x_xray": pxrd, "x_sec": sec}
