"""Methodentext der eigenen 1D-NMR-Auswertung (Englisch, ohne Programmname): nur die benutzten Schritte mit den Werten aus
dem Zustand. Reine Funktionen ohne Fenster; der Tab liefert je Spektrum ein dict (`NMRTab.methods_items`)."""
from elucida.core import nmr_analysis as NA
from elucida.core import nmr_nuclei as NN

SUB = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def _nuc(n):
    """„13C“ -> „¹³C“."""
    k = len(n) - len(n.lstrip("0123456789"))
    return n[:k].translate(SUP) + n[k:]


def _deg(v):
    return f"{v + 0.0:.1f}°".replace("-", "−") if abs(v) >= 0.05 else "0.0°"


def _sub(s):
    """„85% H3PO4“ -> „85% H₃PO₄“: nur Ziffern hinter einem Buchstaben oder einer Klammer."""
    return "".join(c.translate(SUB) if i and (s[i - 1].isalpha() or s[i - 1] == ")") else c for i, c in enumerate(s))


def _ppm(v):
    return f"{v:.2f}".replace("-", "−")


def _join(parts):
    return ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1]


def processing(d):
    """Fenster, Nullfüllung, Phase, Basislinie. d: own, points, si, lb, phase, phc0, phc1, baseline, applied, broad."""
    m = []
    if d.get("dec"):
        m.append(f"{_nuc(d['dec'])} was decoupled during acquisition" + (" and during the relaxation delay" if d.get("noe") else "") + ".")
    if d["own"]:
        m.append("The free induction decay was " + (
            f"multiplied by an exponential window ({d['lb']:g} Hz line broadening), " if d["lb"] else "")
            + (f"zero-filled from {d['points']} to {d['si']} complex points" if d["si"] > d["points"]
               else f"used with {d['si']} complex points")
            + " and Fourier transformed; the group delay of the digital filter was removed.")
    else:
        m.append(f"The processed spectrum stored with the raw data ({d['si']} points) was used.")
    src = {"procs": "taken from the parameters stored with the data", "manual": "set manually",
           "auto": "determined by minimizing the sum of squares of the negative intensities in the signal regions",
           "acme": "determined by entropy minimization"}.get(d["phase"], "")
    val = f"zero order {_deg(d['phc0'])}, first order {_deg(d['phc1'])} over the spectral width, pivot at the high-frequency edge"
    if src and d["own"]:
        m.append(f"The phase was {src} ({val}).")
    elif src:
        m.append(f"An additional phase correction was {src} ({val}).")
    elif d["own"]:
        m.append("No phase correction was applied.")
    if d["baseline"] == "off":
        m.append("No baseline correction was applied.")
    elif not d["applied"]:
        m.append("No baseline correction was applied, because too few points were free of signals.")
    elif d["baseline"] == "wide":
        n = d.get("deg") or 1
        poly = "straight line" if n == 1 else f"{('second', 'third', 'fourth', 'fifth')[n - 2]}-order polynomial"
        m.append(f"The baseline was corrected by subtracting a {poly} fitted by least squares to the medians of the signal-free "
                 f"points (intensity range within {NA.GW_WIN_HZ:g} Hz of at most {NA.GW_NSIG:g} times the noise) in {NA.BL_BLOCKS} "
                 f"equal sections; sections deviating from the fit by more than {NA.BL_WIDE_NSIG:g} times the noise of the medians "
                 "or three times the robust standard deviation of the residuals, whichever is larger, were excluded together with "
                 "their neighbors iteratively. Broad features (signals, background of probe and sample tube) were not removed.")
    elif d["baseline"] == "background":
        m.append(f"The baseline including broad background was removed by subtracting the medians of the signal-free points "
                 f"(intensity range within {NA.GW_WIN_HZ:g} Hz of at most {NA.GW_NSIG:g} times the noise) in {NA.BL_BLOCKS} equal "
                 "sections, connected by straight lines; broad signals are removed with it.")
    else:
        poly = "third-order (Bernstein) polynomial" if d["baseline"] == "bernstein3" else "fifth-order polynomial"
        m.append(f"The baseline was corrected by subtracting a {poly} fitted by least squares to the signal-free points "
                 f"(intensity range within {NA.GW_WIN_HZ:g} Hz of at most {NA.GW_NSIG:g} times the noise; points deviating by more "
                 f"than {NA.BL_RES_NSIG:g} times the noise from the fit were removed iteratively, and signal regions were "
                 "extended by their own width where enough points remained)"
                 + (f"; {d['broad']} broad Lorentzian line{'s were' if d['broad'] > 1 else ' was'} included in the fit and "
                    "not subtracted" if d["broad"] else "") + ".")
    return m


def referencing(d):
    """Referenz. d: nucleus, solvent, ref_src, ref_target, ref_xi (Ξ in % oder None), scale (Bezugssubstanz oder "")."""
    src, t = d["ref_src"], d["ref_target"]
    tab = NA.residual(d["nucleus"], d["solvent"]) if d["solvent"] else None
    if src in ("fulmer", "click"):
        solv = tab is not None and t is not None and abs(t - tab) < 5e-4
        what = (("the residual solvent signal" if d["nucleus"] == "1H" else "the solvent signal")
                + f" ({d['solvent'].translate(SUB)}, δ {_ppm(t)})" if solv else f"a selected signal set to δ {_ppm(t)}")
        return [f"The chemical shift axis was referenced to {what}"
                + (f" relative to {_sub(d['scale'])}" if src == "click" and d.get("scale") else "")
                + ("; the position of the line was taken as its intensity-weighted center." if src == "fulmer" else ".")]
    if src == "unified":
        return ["The chemical shift axis was referenced on the unified scale to the referenced ¹H spectrum of the same sample"
                + (f" (Ξ = {d['ref_xi']:.6f}%" + (f", {_nuc(d['nucleus'])} relative to {_sub(d['scale'])}" if d.get("scale") else "")
                   + ")" if d.get("ref_xi") else "") + "."]
    if src == "mnova":
        return ["The referencing stored with the spectrum was used for the chemical shift axis."]
    if src == "nominal":
        return ["The chemical shift axis was not referenced; the nominal axis of the spectrometer was used."]
    return []


def signals(d):
    """Auswertung der gedruckten Signale. d: sigs = [dict(mult, J, src, int, wide, nH, unmeasured, by_int)], floor (Anteil oder
    None), solvent_out (Lösungsmittellinien ausgenommen), norm = (δ, n) oder None, peaks (Zahl), peaks_auto, integrals (Zahl der Integrale im Bild)."""
    m, sg = [], d["sigs"]
    if any(g["src"] == "auto" for g in sg) and d["floor"] is not None:
        m.append(f"Signals were located as maxima above {NA.LINE_NSIG:g} times the noise that rise above the adjacent minima "
                 f"by at least {NA.LINE_NSIG:g} times the noise and {100 * NA.LINE_PROM:g}% of their height, and each signal was "
                 "checked individually.")
        out = ["lines of the solvent"] if d["solvent_out"] else []
        out += ["ripples expected from the truncation of the free induction decay"] if d["own"] else []
        out += [f"signals with less than {100 * d['floor']:g}% of the largest area"] if d["floor"] else []
        if out:
            t = _join(out)
            m.append(t[0].upper() + t[1:] + " were omitted.")
    if any(g["mult"] != "m" for g in sg):
        m.append("Chemical shifts are the centers of the line patterns."
                 + (f" For lines at least {NA.HUMP_HZ:g} Hz wide at half height without resolved structure, the position is the "
                    "vertex of a parabola fitted by least squares to the data points within half a line width on either side." if any(g.get("wide") for g in sg if g["mult"] != "m") else ""))
    if any(g["J"] and g["src"] != "fit" for g in sg):
        m.append("Coupling constants `J` were obtained by first-order analysis of the line positions (maxima interpolated by a "
                 "parabola).")
    if any(g["J"] and g["src"] == "fit" and len(g["unmeasured"]) < len(g["J"]) for g in sg):
        m.append("For signals with a specified multiplicity, the entered coupling constants were verified against the line "
                 "positions and heights of the first-order pattern.")
    if any(g["unmeasured"] for g in sg):
        js = sorted({f"{j:.1f}" for g in sg for j in g["unmeasured"]}, key=float)
        m.append(f"The coupling constant{'s' if len(js) > 1 else ''} `J` = {', '.join(js)} Hz {'were' if len(js) > 1 else 'was'} "
                 "entered and not resolved in the spectrum.")
    if any(g["mult"] == "m" for g in sg):
        m.append("Signals without a first-order pattern are given as ranges (m).")
    by = [g for g in sg if g["by_int"]]
    if by or d["integrals"]:
        wide = any(g["int"] for g in by)
        exact = d["integrals"] or any(not g["int"] for g in by)
        rng = (f"over the signal ranges extended on each side by {NA.SIG_MARGIN_HZ:g} Hz or, for broad lines, "
               f"{NA.SIG_MARGIN_FWHM:g} line widths, but not beyond the midpoint to the next signal"
               + (" or, for broad lines, the point where the intensity averaged over a quarter of the line width (n points) "
                  "falls below −3σ/√n (σ, noise)"
                  if any(g.get("wide") for g in by) else "") if wide else "")
        rng += (" (manually set ranges without extension)" if wide and exact else "over the selected ranges" if exact else "")
        t = f"Integrals were obtained by summation {rng}"
        if d["norm"]:
            t += f" and normalized to {d['norm'][1]:g} {NN.symbol(d['nucleus'])} for the signal at δ {_ppm(d['norm'][0])}"
        elif d["integrals"]:
            t += " and normalized to the first integral"
        m.append(t + ("; numbers of nuclei were rounded to integers." if by else "."))
        if d.get("noe"):
            m.append("Integrals were not corrected for the nuclear Overhauser effect.")
    if any(g["nH"] is not None for g in sg):
        n = sum(g["nH"] is not None for g in sg)
        m.append("The number of nuclei was " + ("assigned manually." if n == len(sg)
                                                else f"assigned manually for {n} signal{'s' if n > 1 else ''}."))
    if d["peaks"] and d.get("peak_floor") is not None:     # Linienliste (`nmr_analysis.line_list`)
        m.append(f"Peak positions are the local maxima (interpolated by a parabola) above {NA.LINE_NSIG:g} times the noise that "
                 f"rise above the adjacent minima by at least {NA.LINE_NSIG:g} times the noise and {100 * NA.LINE_PROM:g}% of their "
                 f"height; for lines at least {NA.HUMP_HZ:g} Hz wide at half height without resolved structure, the vertex of a "
                 f"parabola fitted by least squares was used. Lines below {100 * d['peak_floor']:g}% of the highest line were omitted.")
    elif d["peaks"]:
        m.append("Peak positions are the local maxima (interpolated by a parabola)"
                 + (f" above {NA.PEAK_NSIG:g} times the noise" if d["peaks_auto"] else "")
                 + (f"; next to a line at least {NA.FOOT_X:g} times higher (within {NA.FOOT_HZ:g} Hz), only maxima rising by at "
                    f"least {NA.PEAK_NSIG:g} times the noise were kept" if d["peaks_auto"] and d["nucleus"] == "13C" else "") + ".")
    return m


NOISE = ("The noise is the 25th percentile of the standard deviations of 64 equal sections of the spectrum after removal of a "
         "linear trend.")


def methods_text(items):
    """[dict(freq, …)] -> Text, je Spektrum ein Absatz (Größen mit `x` markiert wie in den anderen Tabs)."""
    out = []
    for d in items:
        head = f"{_nuc(d['nucleus'])} NMR (" + ", ".join(
            x for x in (f"{d['freq']} MHz" if d["freq"] else "", (d["solvent"] or "").translate(SUB)) if x) + "): "
        out.append(head.replace(" ()", "") + " ".join(processing(d) + referencing(d) + signals(d)))
        if "times the noise" in out[-1]:
            out[-1] += " " + NOISE
    return "\n\n".join(out)
