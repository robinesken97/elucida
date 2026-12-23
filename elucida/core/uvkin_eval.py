"""elucida/core/uvkin_eval.py - Bindungskonstante und Eyring-Auswertung für den Kinetik-Tab: von den Eingaben des Tabs zu den
Rechenkernen (`binding`, `eyring`) und zurück, ohne Qt.

Eingaben der Titration (`b`): V0 [mL], H und G mit H_unit/G_unit (mM, uM, M), both („yes“: der Wirt steht in der Gastlösung in
derselben Konzentration, „no“: gar nicht), guest („yes“/„no“: absorbiert der freie Gast bei diesen Wellenlängen?), d [cm] nur für
ε, lams (Text; leer = automatisch). Fehlt eine Angabe, gibt es keine Rechnung (`missing`), nie eine Vorgabe.
Volumina sind kumuliert (gesamtes zugegebenes Volumen) in µL: abgewählte Spektren verschieben sie nicht."""
from __future__ import annotations

import re

import numpy as np

from elucida.app import i18n
from elucida.core import binding as BI
from elucida.core import eyring as EY
from elucida.core import uvvis as core
from elucida.core.calc_common import KELVIN, Refused, sig

A_AUTO = 1.5                                    # automatische Wellenlängen nur, wo alle Spektren darunter liegen
MAX_SHOWN = 5                                   # so viele Wellenlängen zeigt das Bild höchstens
NEEDS = (("V0", "uvb_v0"), ("H", "uvb_host"), ("G", "uvb_guest"), ("both", "uvb_both"), ("guest", "uvb_absorbs"))


def english(ex):
    """Ablehnung (`Refused`) oder Hinweis (Schlüssel, Werte) auf Englisch, für Dateien und SI."""
    key, kw = (ex.key, ex.kw) if isinstance(ex, Refused) else ex
    return i18n.T_en(key, **{k: i18n.T_en(v) if isinstance(v, str) and v in i18n.TEXTS else v for k, v in kw.items()})


# ---------------------------------------------------------------------------- Titration
def missing(b):
    """Textschlüssel der fehlenden Angaben; eine Konzentration zählt erst mit gewählter Einheit (nie vorbelegt)."""
    b = b or {}
    return [t if not b.get(k) else t + "_unit" for k, t in NEEDS if not b.get(k) or k in "HG" and not b.get(k + "_unit")]


def conc(b, which):
    """Eingegebene Konzentration in mol/L."""
    return float(b[which]) * core.CONC_TO_M[b[which + "_unit"]]


def concentrations(b, v_ul):
    """Gesamtkonzentrationen (Wirt, Gast) [mol/L] nach Zugabe der kumulierten Volumina [µL]."""
    H0 = conc(b, "H")
    return BI.totals(b["V0"], np.asarray(v_ul, float) / 1000.0, H0, conc(b, "G"), H0 if b["both"] == "yes" else 0.0)


def volumes_from_eq(b, eq):
    """Kumulierte Volumina [µL] aus den Äquivalenten: G0·V = eq·(n(Wirt) nach der Zugabe). None: so nicht erreichbar."""
    H0, G0, V0 = conc(b, "H"), conc(b, "G"), float(b["V0"])
    out = []
    for q in eq:
        den = G0 - (q * H0 if b["both"] == "yes" else 0.0)
        out.append(None if den <= 0 else 1000.0 * q * H0 * V0 / den)
    return out


def parse_lams(text):
    """„372, 505“ -> [372, 505]; „340–600“ -> (340, 600); leer -> []. Sonst Ablehnung."""
    s = str(text or "").replace("nm", " ").strip()
    if not s:
        return []
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(?:-|–|…|\.\.\.?)\s*(\d+(?:\.\d+)?)", s)
    if m:
        a, b = sorted(map(float, m.groups()))
        if a < b:
            return a, b
    try:
        return sorted({float(x) for x in re.split(r"[;,\s]+", s) if x})
    except ValueError:
        raise Refused("lam_text", t=str(text)) from None


def _grid(rows):
    """Wellenlängen des ersten Spektrums im gemeinsamen Bereich aller."""
    xs = [np.asarray(r["x"], float) for r in rows]
    a, b = max(x.min() for x in xs), min(x.max() for x in xs)
    g = np.sort(xs[0])
    return g[(g >= a) & (g <= b)]


def _at(rows, lam):
    """Absorbanzen (Lösungen × λ), linear zwischen den Messpunkten."""
    out = []
    for r in rows:
        x, y = np.asarray(r["x"], float), np.asarray(r["y"], float)
        o = np.argsort(x)
        out.append(np.interp(lam, x[o], y[o]))
    return np.array(out)


def auto_lams(rows, lo=None, hi=None):
    """Stärkste Zu- und Abnahme zwischen erstem und letztem Spektrum (lo…hi: gezeigter Bereich), wo alle A ≤ `A_AUTO`; die
    schwächere Seite nur, wenn sie mindestens ein Fünftel der stärkeren hat."""
    g = _grid(rows)
    if lo is not None:
        g = g[(g >= lo) & (g <= hi)]
    if len(g) < 2:
        return []
    Y = _at(rows, g)
    ok = Y.max(axis=0) <= A_AUTO
    d = np.where(ok if ok.any() else True, Y[-1] - Y[0], 0.0)
    i, j = int(np.argmax(d)), int(np.argmin(d))
    top = max(d[i], -d[j])
    return sorted({float(round(g[k])) for k, v in ((i, d[i]), (j, -d[j])) if v > 0 and v >= 0.2 * top})


def shown_lams(lam, Y):
    """Welche Wellenlängen das Bild zeigt: alle, sonst die mit der größten Änderung, mit Abstand zueinander."""
    lam = np.asarray(lam, float)
    if len(lam) <= MAX_SHOWN:
        return list(range(len(lam)))
    d, gap, out = np.ptp(Y, axis=0), np.ptp(lam) / (MAX_SHOWN + 1), []
    for k in np.argsort(-d):
        if all(abs(lam[k] - lam[j]) >= gap for j in out):
            out.append(int(k))
        if len(out) == MAX_SHOWN:
            break
    return sorted(out)


def bind(rows, b, lo=None, hi=None):
    """rows: [dict(x, y, v (µL kumuliert), …)] der benutzten Spektren mit Volumen. -> dict(rows nach Volumen, V, H, G, eq, lam, Y,
    res oder None, why (Refused) oder None)."""
    rows = sorted(rows, key=lambda r: r["v"])
    out = {"rows": rows, "V": np.array([r["v"] for r in rows], float), "res": None, "why": None, "lam": [], "b": dict(b)}
    try:
        lam = parse_lams(b.get("lams"))
        g = _grid(rows)
        if isinstance(lam, tuple):
            lam = [float(v) for v in g[(g >= lam[0]) & (g <= lam[1])]]
        out["auto"] = not lam
        lam = lam or auto_lams(rows, lo, hi)
        if not len(g) or not lam or min(lam) < g[0] or max(lam) > g[-1]:
            raise Refused("lam_out", a=core.fmt_lam(g[0]) if len(g) else "–", b=core.fmt_lam(g[-1]) if len(g) else "–")
        out["lam"], out["Y"] = list(lam), _at(rows, lam)
        out["H"], out["G"] = concentrations(b, out["V"])
        out["eq"] = out["G"] / out["H"]
        out["shown"] = shown_lams(lam, out["Y"])
        out["res"] = BI.fit(out["H"], out["G"], out["Y"], lam, "absorbance", b["guest"] == "yes", float(b.get("d") or 1.0))
    except Refused as ex:
        out["why"] = ex
    return out


def model(d, k, n=200):
    """Fitkurve bei der k-ten Wellenlänge: (Äquivalente, A) über die zugegebenen Volumina, mit Verdünnung."""
    r = d["res"]
    H, G = concentrations(d["b"], np.linspace(d["V"].min(), d["V"].max(), n))
    c = BI.complex_conc(H, G, r["K"])
    a = r["coef"][:, k] * r["path"]
    y = a[0] * (H - c) + a[1] * c + (a[2] * (G - c) if r["guest"] else 0.0)
    return G / H, y


LIMITS = {"calc_k_lower": "> {k}", "calc_k_tight": "> {k}", "calc_k_upper": "< {k}", "calc_k_wide": "{a} … {b}", "calc_k_model": "{a} … {b}"}


def limit(d):
    """Schranke statt einer Zahl („> 1.2 × 10^5“) oder „“."""
    ex = d.get("why")
    return LIMITS[ex.key].format(**ex.kw) if ex is not None and ex.key in LIMITS else ""


def k_text(d):
    """K, wie es überall steht (drei gültige Stellen), oder die Schranke."""
    return sig(d["res"]["K"]) if d.get("res") else limit(d)


_WHY = {"calc_k_lower": "Only a lower limit was obtained, `K` > {k} M-1 (95% confidence, profile of the sum of squares).",
        "calc_k_upper": "Only an upper limit was obtained, `K` < {k} M-1 (95% confidence, profile of the sum of squares).",
        "calc_k_tight": "Binding was too tight for the concentrations used (`K`·[host] = {c}); `K` lies above about {k} M-1.",
        "calc_k_wide": "The data define `K` only poorly ({a} to {b} M-1); no value is given.",
        "calc_k_model": "The residuals are systematic, so the 1:1 model does not describe the data; no value is given.",
        "calc_k_unknown": "The data do not define an association constant."}


def binding_methods(d, guest="", marked=False):
    """Methodentext der Titration: Zugabe, Ablesung, Fit bzw. warum es keine Zahl gibt."""
    if not d or d["res"] is None and (d["why"] is None or d["why"].key not in _WHY):
        return ""
    b, g = d["b"], guest or "guest"
    unit = lambda k: f"{b[k]:g} {core.unit_text(b[k + '_unit'])}"               # noqa: E731
    both = "that also contained the host at the same concentration " if b["both"] == "yes" else ""
    m = (f"Aliquots of a solution of {g} ({unit('G')}) {both}were added to {b['V0']:g} mL of a solution of the host ({unit('H')}); "
         f"additive volumes were assumed. Absorbances were used as measured (linear interpolation between data points). ")
    if d["res"] is not None:
        t = BI.methods_text(d["res"], "host", g, marked=True)
    else:
        lam = [core.fmt_lam(v) for v in d["lam"]]
        t = (f"The absorbances at {', '.join(lam) if len(lam) <= 6 else f'{len(lam)} wavelengths between {lam[0]} and {lam[-1]}'} nm "
             f"of {len(d['V'])} solutions were fitted globally with the exact 1:1 binding model.\n\n"
             + _WHY[d["why"].key].format(**d["why"].kw))
    from elucida.core import tables as TBL
    return m + t if marked else TBL.unmark(m + t)


# ---------------------------------------------------------------------------- Eyring
def eyring(points, unit, T_dG=None):
    """points: [(T [K], k, u oder None)]; unit wie `eyring.UNITS`. Mit u(k) bei jedem Punkt gewichtet, sonst ungewichtet.
    -> dict(res, why, dG)."""
    out = {"res": None, "why": None, "dG": None}
    try:
        if not unit:
            raise Refused("need", q="calc_q_k_unit")
        u = [p[2] for p in points]
        out["res"] = EY.fit([p[0] for p in points], [p[1] for p in points], unit, u if points and all(u) else None)
        if T_dG:
            out["dG"] = EY.gibbs(out["res"], T_dG)
    except Refused as ex:
        out["why"] = ex
    return out


def pm_parts(r, T_dG=None):
    """[(Name, Wert, halbe Breite des 95-%-Intervalls, Einheit, extrapoliert?)] in kJ mol⁻¹ bzw. J mol⁻¹ K⁻¹."""
    out = [("H", r["dH"] / 1000, r["t"] * r["se_dH"] / 1000, "kJ mol⁻¹", False), ("S", r["dS"], r["t"] * r["se_dS"], "J mol⁻¹ K⁻¹", False)]
    if T_dG:
        g = EY.gibbs(r, T_dG)
        out.append(("G", g["dG"] / 1000, r["t"] * g["se"] / 1000, "kJ mol⁻¹", g["extrapolated"]))
    return out


def celsius(T_K):
    return round(float(T_K) - KELVIN, 6)


def kelvin(v, unit):
    return round(float(v) + (KELVIN if unit == "C" else 0.0), 6)
