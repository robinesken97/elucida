"""elucida/core/composite.py - Zusammengesetzte Energien: eine Gleichung, je Spezies ihre Rechnungen und Handwerte.

    G(Lösung) = E(Einzelpunkt) + [G − E_el](Opt/Freq) + [E(Lösung) − E(Gasphase)] + eigene Summanden

Gleichung (`eq`): dict(template, kind, extra, std). `terms(eq)` macht daraus die Summanden: id, factor (Text), src („calc“ =
gelesener Wert, „hand“ = eingetragene Zahl, „std“ = Standardzustand), qty (`QUANTITIES`), role (welche Rechnung der Spezies),
group („solv“: Lösung minus Gasphase). Ohne Qt und ohne Leser: Rechnungen kommen als `source`-Dicts (Zahlen als Text wie
gedruckt), Meldungen gehen als Code mit Angaben zurück, die Oberfläche macht daraus Sätze.

Regeln:
- Fehlt ein Summand oder passt eine Rechnung nicht zur Spezies, gibt es keinen Wert, nie eine Teilsumme.
- Gerechnet wird mit `Decimal` auf den gedruckten Ziffern; umgerechnet nur Handwerte und das Ergebnis.
- Handwerte sind als solche markiert (`addend["hand"]`) und brauchen eine Herkunft.
- Der dielektrische CPCM-Beitrag ist keine Quelle: ΔG_solv nur als Differenz zweier Rechnungen.
- Standardzustand 1 atm → 1 M nur als eigener Summand: RT ln(RT/p · 1 mol/L), T und p aus der Frequenzrechnung."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, localcontext

import numpy as np

KCAL = Decimal("627.5094740631")                  # kcal/mol je Hartree (CODATA 2018), wie `dft_pages.HARTREE_KCAL`
PER_HARTREE = {"Eh": Decimal(1), "kcal": KCAL, "kJ": KCAL * Decimal("4.184"), "eV": Decimal("27.211386245988")}
R_GAS = Decimal("8.31446261815324")               # J/(mol K), exakt (SI 2019)
ATM = Decimal(101325)                             # Pa
GEOM_TOL = 0.02                                   # Å, wie die Zuordnung der Einzelpunkte im Energieprofil
KINDS = ("G", "H", "E")
TEMPLATES = ("sp", "solv", "own")                 # Einzelpunkt + Korrektur | dazu Lösung minus Gasphase | nur eigene Summanden
# Gelesene Größe -> (Schlüssel der Thermochemie, enthält die elektronische Energie). E ist die Endenergie der Rechnung.
QUANTITIES = {"E": ((), True), "G-E": (("G", "E_el"), False), "H-E": (("H", "E_el"), False), "ZPE": (("ZPE",), False),
              "H": (("H",), True), "G": (("G",), True)}
OWN = "own"                                       # Zuordnung „die Opt/Freq-Rechnung der Spezies selbst“


def new_equation(template="sp", kind="G"):
    return dict(template=template, kind=kind, extra=[], std=False)


def terms(eq):
    """Gleichung -> Summanden in fester Reihenfolge."""
    kind, out = eq.get("kind", "G"), []
    if eq.get("template") in ("sp", "solv"):
        out.append(dict(id="sp", factor="1", src="calc", qty="E", role="sp"))
        if kind != "E":
            out.append(dict(id="corr", factor="1", src="calc", qty=f"{kind}-E", role="freq"))
    if eq.get("template") == "solv":
        out += [dict(id="sol", factor="1", src="calc", qty="E", role="sol", group="solv"),
                dict(id="gas", factor="-1", src="calc", qty="E", role="gas", group="solv")]
    for t in eq.get("extra") or []:
        out.append(dict(dict(factor="1", unit="kcal", qty="E", name="", origin=""), **t, role=t["id"]))
    if eq.get("std") and kind == "G":
        out.append(dict(id="std", factor="1", src="std", role="freq"))
    return out


def roles(eq):
    """Rollen, denen je Spezies eine Datei zugeordnet wird (ohne „freq“: das ist die Rechnung der Spezies)."""
    return list(dict.fromkeys(t["role"] for t in terms(eq) if t["src"] == "calc" and t["role"] != "freq"))


def number(text):
    """Text -> Decimal; Komma und echtes Minus erlaubt, sonst None (leer, kein Zahlwort, nicht endlich)."""
    try:
        v = Decimal(str(text).strip().replace("−", "-").replace(",", ".").replace("D", "E").replace("d", "e"))
    except InvalidOperation:
        return None
    return v if v.is_finite() else None


def decimals(text):
    """Gedruckte Nachkommastellen."""
    v = number(text)
    return max(0, -v.as_tuple().exponent) if v is not None else 0


def convert(v, unit, to="Eh"):
    with localcontext() as c:
        c.prec = 40
        return v / PER_HARTREE[unit] * PER_HARTREE[to]


def standard_state(T, p="1"):
    """RT ln(RT/p · 1 mol/L) in Hartree: ideales Gas vom Druck p [atm] auf 1 mol/L (298.15 K, 1 atm: 1.89 kcal/mol)."""
    with localcontext() as c:
        c.prec = 30
        T, p = Decimal(T), Decimal(p)
        conc = p * ATM / (R_GAS * T) / 1000                 # mol/L
        return convert(-R_GAS * T * conc.ln() / 1000, "kJ")


def issue(code, level="error", **kw):
    """Meldung: „error“ = kein Wert für die Spezies, „warn“ = Wert steht, der Nutzer muss es wissen."""
    return dict(code=code, level=level, **kw)


# ---------------------------------------------------------------------------- Prüfungen
def same_atoms(a, b):
    return sorted(a["els"]) == sorted(b["els"])


def _distances(s):
    """Abstände aller Atompaare; bleiben an der Quelle (jede Datei wird mit jeder Spezies verglichen)."""
    if "_dist" not in s:
        x = np.asarray(s["xyz"], float)
        s["_dist"] = np.linalg.norm(x[:, None] - x[None], axis=2)
    return s["_dist"]


def geometry_shift(a, b):
    """Größte Änderung eines Atomabstands [Å], unabhängig von der Aufstellung (Gaussian dreht in die Standardorientierung);
    None = andere Reihenfolge der Atome, nicht vergleichbar."""
    if list(a["els"]) != list(b["els"]):
        return None
    return float(np.abs(_distances(a) - _distances(b)).max())


def same_geometry(a, b):
    s = geometry_shift(a, b)
    return s is not None and s < GEOM_TOL


def same_level(a, b):
    """Gleiche Methode ohne Lösungsmittel, unabhängig von Schreibweise und Reihenfolge der Wörter."""
    key = lambda s: sorted(s["base"].lower().replace("-", "/").split("/"))      # noqa: E731
    return bool(a["base"]) and key(a) == key(b)


def _missing(t, src):
    """Größe des Summanden in dieser Rechnung: fehlende Schlüssel."""
    if t["qty"] == "E":
        return [] if src.get("energy") else ["E"]
    return [k for k in QUANTITIES[t["qty"]][0] if not (src.get("thermo") or {}).get(k)]


def _printed(t, src):
    """Gedruckte Zahlen, aus denen der Summand entsteht (Text): eine oder Minuend und Subtrahend."""
    if t["qty"] == "E":
        return [src["energy"]]
    return [src["thermo"][k] for k in QUANTITIES[t["qty"]][0]]


def _check_source(t, src, ref):
    """Passt die Rechnung eines Summanden zur Spezies (`ref` = ihre Opt/Freq-Rechnung)?"""
    kw = dict(role=t["role"], file=src["file"])
    if src.get("mr"):                                         # die Endenergie bezeichnet keinen Zustand
        return [issue("mr", **kw)]
    out = []
    if not src.get("normal"):
        out.append(issue("aborted", **kw))
    if _missing(t, src):
        out.append(issue("quantity", qty=t["qty"], **kw))
    if src.get("excited") and QUANTITIES[t["qty"]][1]:         # E(SCF) + Anregung; in G − E_el hebt sie sich auf
        out.append(issue("excited", "warn", state=src["excited"], **kw))
    if src is not ref:
        if not same_atoms(src, ref):
            out.append(issue("atoms", **kw))
        else:
            s = geometry_shift(src, ref)
            if s is None:
                out.append(issue("order", "warn", **kw))
            elif s >= GEOM_TOL:
                out.append(issue("geometry", "warn", shift=s, **kw))
        for k in ("charge", "mult"):
            if src.get(k) is None or ref.get(k) is None:
                out.append(issue("unknown_" + k, "warn", **kw))
            elif src[k] != ref[k]:
                out.append(issue(k, a=src[k], b=ref[k], **kw))
        if (src.get("ms") or "") != (ref.get("ms") or ""):    # Broken Symmetry neben High-Spin: üblich, aber zu nennen
            out.append(issue("ms", "warn", **kw))
    if t["role"] == "sol" and not src.get("solv"):
        out.append(issue("no_solvent", **kw))
    if t["role"] == "sol" and (src.get("solv") or ("",))[0] == "MOIST":
        out.append(issue("solv_unread", **kw))                # Modell unbekannt: der Text könnte die Differenz nicht benennen
    if t["role"] == "gas" and src.get("solv"):
        out.append(issue("solvent_in_gas", solv=src["solv"], **kw))
    if t["role"] == "freq" and src.get("opt_ok") is False:
        out.append(issue("not_converged", "warn", **kw))
    return out


def _check_solvent(ts, used, ref):
    """Lösungsmittel in der Summe: die elektronischen Energien dürfen es zusammen höchstens einmal enthalten."""
    n, full = Decimal(0), 0
    for t in ts:
        if t["src"] == "calc" and t["id"] in used and QUANTITIES[t["qty"]][1]:
            full += 1
            n += (number(t["factor"]) or 0) * bool(used[t["id"]].get("solv"))
    hand = [t["name"] for t in ts if t["src"] == "hand" and re.search(r"solv|lösung", t["name"], re.I)]
    if n > 1:
        return [issue("double_solvent")]
    if n == 1 and hand:
        return [issue("double_solvent_hand", "warn", name=hand[0])]
    if n == 0 and not hand and full and ref is not None and ref.get("solv"):
        return [issue("solvent_lost", "warn", solv=ref["solv"])]
    return []


def evaluate(eq, sp):
    """Eine Spezies: sp = dict(uid, name, files={Rolle: source | None}, hand={Summand: Zahl als Text}); files["freq"] ist
    ihre Opt/Freq-Rechnung (Bezug aller Prüfungen). -> dict(uid, name, value [Eh, Decimal] oder None, digits, addends,
    issues, solv). addend = dict(id, src, text, unit, eh, hand, file, role)."""
    ts, files, hand = terms(eq), sp.get("files") or {}, sp.get("hand") or {}
    ref = files.get("freq")
    out, issues, used, digits = [], [], {}, []
    for t in ts:
        f = number(t["factor"])
        a = dict(id=t["id"], src=t["src"], role=t["role"], text="", unit="Eh", eh=None, hand=t["src"] == "hand", file="")
        out.append(a)
        if f is None:
            issues.append(issue("factor", name=t.get("name", "")))
            continue
        if t["src"] == "hand":
            v = number(hand.get(t["id"], ""))
            a["unit"] = t["unit"]
            if not t["name"].strip():
                issues.append(issue("hand_name"))
            if not t["origin"].strip():
                issues.append(issue("origin", name=t["name"]))
            if v is None:
                issues.append(issue("hand_missing", name=t["name"]))
                continue
            a.update(text=str(hand[t["id"]]).strip().replace("−", "-").replace(",", "."), eh=convert(v, t["unit"]) * f)
            continue
        src = files.get(t["role"])
        if src is None:
            issues.append(issue("missing", role=t["role"], name=t.get("name", "")))
            continue
        a["file"] = src["file"]
        if t["src"] == "std":
            th = src.get("thermo") or {}
            T, p = number(th.get("T", "")), number(th.get("P", ""))
            if not T or not p or T <= 0:
                issues.append(issue("no_temperature", role=t["role"], file=src["file"]))
            elif p != 1:
                issues.append(issue("pressure", p=th["P"], role=t["role"], file=src["file"]))
            else:
                a.update(eh=standard_state(T, p) * f, unit="kcal")
                a["text"] = f"{convert(a['eh'], 'Eh', 'kcal'):.2f}"
            continue
        bad = _check_source(t, src, ref if ref is not None else src)
        issues += [b for b in bad if b not in issues]
        if any(b["level"] == "error" for b in bad):
            continue
        nums = _printed(t, src)
        vs = [number(x) for x in nums]
        if None in vs:
            issues.append(issue("quantity", qty=t["qty"], role=t["role"], file=src["file"]))
            continue
        with localcontext() as c:
            c.prec = 40
            v = vs[0] - vs[1] if len(vs) == 2 else vs[0]
            a.update(eh=v * f, text=nums[0] if len(vs) == 1 else format(v, "f"))
        digits += [decimals(x) for x in nums]
        used[t["id"]] = src
    issues += _check_solvent(ts, used, ref)
    ok = bool(ts) and all(a["eh"] is not None for a in out) and not any(i["level"] == "error" for i in issues)
    with localcontext() as c:
        c.prec = 40
        total = sum((a["eh"] for a in out), Decimal(0)) if ok else None
        pair = [a["eh"] for a, t in zip(out, ts) if t.get("group") == "solv"]
        solv = sum(pair, Decimal(0)) if ok and pair else None
    return dict(uid=sp.get("uid"), name=sp.get("name", ""), value=total, digits=min(digits, default=6), addends=out,
                issues=issues, solv=solv)


def total_text(r):
    """Summe in Hartree mit so vielen Nachkommastellen wie der gröbste gedruckte Summand (nie mehr Ziffern als belegt)."""
    return "" if r["value"] is None else f"{r['value']:.{r['digits']}f}"


def full_solvation(species):
    """Darf „Lösung minus Gasphase“ ΔG_solv heißen? Nur mit SMD in allen Lösungsrechnungen; CPCM/PCM allein enthält
    keine Beiträge für Kavität und Dispersion."""
    got = [s["files"].get("sol") for s in species if (s.get("files") or {}).get("sol")]
    return bool(got) and all((s.get("solv") or ("",))[0] == "SMD" for s in got)


def levels(eq, species):
    """[(Rolle, [verschiedene Methoden in der Reihenfolge der Spezies])] der benutzten Rechnungen."""
    out = []
    for r in dict.fromkeys(t["role"] for t in terms(eq) if t["src"] == "calc"):
        out.append((r, list(dict.fromkeys(s["files"][r]["level"] for s in species if (s.get("files") or {}).get(r)))))
    return out


def check_all(eq, species):
    """Prüfungen über alle Spezies: gleiche Methode je Rolle, gleiche Bedingungen, Lösung und Gasphase mit derselben
    Methode, gleiches Lösungsmittel. Nur Warnungen: die Werte je Spezies stimmen, der Vergleich nicht."""
    out = []
    for role, lev in levels(eq, species):
        if len(lev) > 1:
            out.append(issue("levels", "warn", role=role, levels=lev))
        elif lev == [""]:
            out.append(issue("no_level", "warn", role=role))
    full = [[bool(s["files"][t["role"]].get("excited")) for t in terms(eq) if t["src"] == "calc" and QUANTITIES[t["qty"]][1]
             and (s.get("files") or {}).get(t["role"])] for s in species]
    if len({x for xs in full for x in xs}) > 1:               # Grund- und angeregte Zustände in einem Vergleich
        out.append(issue("excited_mixed", "warn"))
    for s in species:
        a, b = ((s.get("files") or {}).get(k) for k in ("sol", "gas"))
        if eq.get("template") == "solv" and a and b and not same_level(a, b):
            out.append(issue("pair_level", "warn", name=s["name"], a=a["level"], b=b["level"]))
    cond = {tuple((s["files"]["freq"].get("thermo") or {}).get(k, "") for k in ("T", "P")) for s in species
            if (s.get("files") or {}).get("freq")}
    if any(t["src"] == "std" or t.get("qty") in ("G", "H", "G-E", "H-E") for t in terms(eq)) and \
            len({tuple(number(x) for x in c) for c in cond}) > 1:
        out.append(issue("conditions", "warn", T=sorted({c[0] or "?" for c in cond}), p=sorted({c[1] or "?" for c in cond})))
    qrrho = {(s["files"]["freq"].get("thermo") or {}).get("qrrho") for s in species if (s.get("files") or {}).get("freq")}
    if eq.get("kind") == "G" and {True, False} <= qrrho:      # Entropie kleiner Moden verschieden behandelt
        out.append(issue("qrrho", "warn"))
    return out


# ---------------------------------------------------------------------------- Dateien zuordnen
def assign(eq, ref, pool):
    """Rechnungen `pool` (sources) den Rollen einer Spezies zuordnen, nur aus ihrem Inhalt, nie nach Namen: gleiche
    Geometrie wie `ref`; mit Lösungsmittel -> Lösung; ohne und dieselbe Methode wie diese -> Gasphase; die übrige ->
    Einzelpunkt. Was nicht eindeutig ist, bleibt offen. -> {Rolle: source}"""
    want, out = roles(eq), {}
    fit = [s for s in pool if s is not ref and not s.get("mr") and same_geometry(s, ref)
           and all(s.get(k) == ref.get(k) for k in ("charge", "mult"))]
    if "sol" in want:
        sol = [s for s in fit if s.get("solv")]
        pairs = [(a, b) for a in sol for b in fit if not b.get("solv") and same_level(a, b)]
        if not pairs and not ref.get("solv"):                 # Gasphasen-Optimierung mit derselben Methode: ihre Energie
            pairs = [(a, ref) for a in sol if same_level(a, ref)]
        if len(pairs) == 1:
            out["sol"], out["gas"] = pairs[0]
        elif len(sol) == 1:
            out["sol"] = sol[0]
        fit = [s for s in fit if not s.get("solv") and s is not out.get("gas")]
    if "sp" in want:
        if len(fit) == 1:
            out["sp"] = fit[0]
    return out


# ---------------------------------------------------------------------------- Texte (englisch, Markup *kursiv* _{tief})
QTY_MARKUP = {"E": "*E*", "G": "*G*", "H": "*H*", "G-E": "*G* − *E*_{el}", "H-E": "*H* − *E*_{el}", "ZPE": "ZPE"}
ROLE_TEXT = {"sp": "single point", "freq": "opt/freq", "sol": "solution", "gas": "gas phase"}
UNIT_MARKUP = {"Eh": "*E*_{h}", "kcal": "kcal mol^{−1}", "kJ": "kJ mol^{−1}", "eV": "eV"}


def _esc(text):
    return re.sub(r"([*_^~\\])", r"\\\1", str(text))


def term_markup(t, role_text=None, std="Δ*G*_{1 atm→1 M}"):
    """Ein Summand ohne Vorzeichen."""
    if t["src"] == "std":
        return std
    if t["src"] == "hand":
        return _esc(t["name"].strip() or "?")
    q = QTY_MARKUP[t["qty"]]
    where = _esc(t.get("name", "").strip()) or (role_text or ROLE_TEXT).get(t["role"], "?")
    return f"[{q}]({where})" if " − " in q else f"{q}({where})"


def result_markup(eq):
    """Linke Seite: G, H oder E, mit Lösungsterm „(solution)“."""
    s = {"G": "*G*", "H": "*H*", "E": "*E*"}[eq.get("kind", "G")]
    return s + ("(solution)" if eq.get("template") == "solv" else "")


def equation_markup(eq, role_text=None, left=None, std="Δ*G*_{1 atm→1 M}"):
    parts, ts, k = [], terms(eq), 0
    while k < len(ts):
        t = ts[k]
        f = number(t["factor"])
        body = term_markup(t, role_text, std)
        if t.get("group") == "solv":                          # Lösung minus Gasphase in einer Klammer
            body = f"[{body} − {term_markup(ts[k + 1], role_text)}]"
            k += 1
        neg = f is not None and f < 0
        num = "" if f is None or abs(f) == 1 else format(abs(f).normalize(), "f") + " "
        parts.append(("− " if neg else "+ ") + num + body)
        k += 1
    right = " ".join(parts)
    right = right[2:] if right.startswith("+ ") else "−" + right[2:] if right else "…"
    return f"{left or result_markup(eq)} = {right}"
