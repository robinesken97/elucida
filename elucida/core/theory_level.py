"""elucida/core/theory_level.py - Rechenniveau einer Rechnung als Text („UPBE0-D3BJ/def2-TZVP(CPCM:THF)“), eine Stelle für alle Reiter.

Quelle: Eingabezeile, dazu, was die Ausgabe selbst druckt (weitere Basissätze, Hartree-Fock ohne Schlüsselwort, Lösungsmittel eines
Eingabeblocks). Wörter für Ablauf, Konvergenz und Ausgabe stehen nie im Text. Ist keine Methode bekannt, bleibt ein unbekanntes Wort
stehen, statt zu verschwinden; erfunden wird nichts."""
from __future__ import annotations

import re

# ORCA: Wörter der Eingabezeile, die keine Methode sind (Ablauf, Konvergenz, Gitter, Symmetrie, Ausgabe, Hilfsbasen)
_JOB = re.compile(r"(?i)^(\w*opt\w*|\w*freq|\w*scf|\w*pno|\w*conv|irc|sp|nmr|raman|nearir|hirshfeld|mbis|(no)?usesym|engrad|moread|\w*print\w*|"
                  r"(def|final)?grid\d*|nofinalgrid|pal\d+|ri|ri-?jcosx|rijk|rijonx|ri-jk|nori|nocosx|autoaux|keep\w*|no?autostart|autostart|no(pop|sym|mull|loew|"
                  r"mayer|propfile|iter|trah|soscf|diis|kdiis)|nbo\d*|npa|uno|uco|aim|esp|chelpg|allpop|nopop|decontract\w*|slowconv|neb\S*|zoom-neb\S*|"
                  r"md|qmmm|qm/\S+|goat\S*|docker|cpcmc?|smd|patom|pmodel|hueckel|hcore|kdiis|soscf|notrah|trah|(no)?damp|lshift|mullp|svdw-\S+|"
                  r"(no)?frozencore\S*|fc_\w+|bohrs|angs|\S+/(c|j|jk|cabs)|(loose|normal|tight)cutoff|numgrad|verytight\w*|extreme\w*|reorderbasis)$")
_SOLV = re.compile(r"(?i)^(smd|cpcm|cpcmc|alpb|ddcosmo|cosmors)\(([^)]*)\)$")
_DISP = re.compile(r"(?i)^(d2|d3(bj|zero|\(bj\)|\(0\))?|d4|nl|scnl|vv10)$")
_REL = re.compile(r"(?i)^(dkh2?|zora|x2c|iora)$")
_BASIS = re.compile(r"(?i)^((ma-|old-|zora-|dkh-|x2c-|sarc2?-|def2?-|aug-|jun-|jul-|may-|heavy-aug-|d-aug-|t-aug-|cc-p|pcj?-?\d|pcseg-|pcsseg-|sto-|epr-|iglo-|"
                    r"ano-|saug-|lanl|hw|crenb|stuttgart|minix|vdzp|cp\(ppp\)|partridge|w06|apr-|sapporo-).*|[346]-\d+\+{0,2}g.*|"
                    r"m6-31g\*?|sdd|svp?(\(p\))?|(t|q)?zvpp?d?(\(.*\))?|dz\w*|tz\w*|qz\w*|def2\w+|cbsb7|dgdzvp2?)$")
_DFT = re.compile(r"(?i)^(ri-|dlpno-)?(ro|u|r)?(b3\w*|b1\w*|blyp|bp(86)?|b9[78]\S*|b2\S*|bh\w*lyp|bhandh|bmk|cam-\S+|lc-\S+|lrc-\S+|m0[568]\S*|m11\S*|mn1[25]\S*|sogga\S*|"
                  r"(rev|r)?pbe\S*|pw(91|1pw|6b95|pb95|lda)\S*|mpw\S*|o3?lyp|x3lyp|xlyp|(rev)?tpss\S*|(w|ω)?r2scan\S*|(rev)?scan\S*|(w|ω)(b97|b2|pbe|pr)\S*|"
                  r"hse\S*|lda|lsda|svwn\d?\S*|vwn\d?|apf\S*|(tau-?)?hcth\S*|thcth\S*|t?hcth\w*|dsd-\S+|dod-\S+|revd\S+|pr2?scan\S*|kpr2scan\S*|rpw86\S*|gpw1|glyp|"
                  r"(wb97\S*)|n12\S*|xalpha|hfs)$")
_HF = re.compile(r"(?i)^(ro|u|r)?hf$")
_CORR = re.compile(r"(?i)^(ri-|dlpno-|lpno-|f12-|f12/ri-|u|ro|r)*((oo-|scs-|sos-)*(ri-)?mp[2345]\S*|\S*cc(sd|2|3)\S*|qcisd\S*|cisd\S*|cepa\S*|ncepa\S*|acpf\S*|aqcc\S*|"
                   r"nevpt2\S*|caspt2\S*|\S*adc2?\S*|cis(\(d\))?|hfld|g[1234]\S*|cbs-\S+|w1\S*)$")
_SEMI = re.compile(r"(?i)^(xtb\d?|gfn\S*|native-\S*xtb\d?|pm[367]\S*|am1|mndo\S*|zindo\S*|hf-3c|\S+-3c|uff|amber\S*|dreiding\S*)$")
_DOUBLE = re.compile(r"(?i)(b2|dsd|dod|pwpb95|wb2|ωb2|revd)")
GAUSS_DISP = {"gd2": "D2", "gd3": "D3", "gd3bj": "D3BJ", "pfd": "PFD"}
# Gaussian: Wörter der Route, die keine Methode oder Basis sind (für Routen ohne „Methode/Basis“)
_G_JOB = frozenset("opt freq sp nmr td tda irc scan pop gfinput gfprint nosymm symm force stable polar volume test geom "
                   "guess scf int integral counterpoise density output cphf punch prop field scrf "
                   "empiricaldispersion temperature pressure sparse trackio archive symmetry".split())


def is_method(w):
    return any(r.match(w) for r in (_DFT, _HF, _CORR, _SEMI))


# ---------------------------------------------------------------------------- aus der Ausgabe
def read_orca(text) -> dict:
    """Was die Ausgabe eines Jobs über das Niveau hinaus druckt: {"basis": [Hauptbasis, weitere …], "elements": {Basis: [Element]},
    "hf": Hartree-Fock-Rechnung, "functional": Funktional aus %method, "rocis": ROCIS-Block in der Eingabe}."""
    i = text.find("INPUT FILE")
    j = text.find("END OF INPUT", i)
    inp = "\n".join(re.sub(r"#.*", "", m) for m in re.findall(r"(?m)^\|\s*\d+>\s?(.*)$", text[i:j])) if 0 <= i < j else ""
    out = {"basis": list(dict.fromkeys(m.strip() for m in re.findall(r"Your calculation utilizes the basis: *([^\n]+)", text))),
           "elements": {}, "hf": re.search(r"Method {2,}\.{4} Hartree-Fock\(GTOs\)", text) is not None,
           "functional": "", "rocis": re.search(r"(?im)^\s*%\s*rocis\b", inp) is not None}
    for el, name in re.findall(r"(?i)\bnewgto\s+([A-Z][a-z]?)\s+\"([^\"]+)\"", inp):
        out["elements"].setdefault(name.strip().lower(), []).append(el[:1].upper() + el[1:].lower())
    m = re.search(r"(?is)%method\b(.*)", inp)
    m = re.search(r"(?im)^\s*(?:functional|method)?\s*functional\s+(\S+)", m[1].partition("%")[0]) if m else None
    out["functional"] = m[1].strip("\"'") if m else ""
    return out


# ---------------------------------------------------------------------------- Teile
def _mix(th):
    """Weitere Basissätze neben dem ersten als Text: „EPR-III and CP(PPP) for selected atoms“, „SARC-DKH-TZVPP for Bk“."""
    more = (th.get("basis") or [])[1:]
    by, rest = th.get("elements") or {}, []
    parts = []
    for b in more:
        els = list(dict.fromkeys(by.get(b.lower(), [])))
        if els:
            parts.append(f"{b} for {', '.join(els)}")
        else:
            rest.append(b)
    if rest:
        parts.append(" and ".join([", ".join(rest[:-1])] * (len(rest) > 1) + rest[-1:]) + " for selected atoms")
    return ", ".join(parts)


def _spin(words, method):
    """UKS/ROKS gehören an das Funktional (UB3LYP), RKS ist die Voreinstellung; UHF vor einer Korrelationsmethode bleibt als Referenz."""
    ups = {w.upper() for w in words}
    lead = "U" if ups & {"UKS", "UHF"} else "RO" if ups & {"ROKS", "ROHF"} else ""
    if not lead or not method or _SEMI.match(method):
        return method
    if _CORR.match(method):
        return f"{lead}HF-{method}" if not re.match(r"(?i)^u", method) else method
    if re.match(r"(?i)^(ro|u)(?=[a-z]*(hf|b\d|blyp|pbe|tpss|m0|cam))", method):        # steht schon da (UB3LYP)
        return method
    head = re.match(r"(?i)^(ri-|dlpno-)?", method)[0]
    return head + (lead.lower() if method.islower() else lead) + method[len(head):]


def _orca_parts(c):
    th, s = c.get("theory") or {}, c.get("solvation") or {}
    words = [w for w in " ".join(c.get("keywords") or []).replace("!", " ").split() if not w.startswith("%")]
    solv = basis = ""
    meth, disp, rel, other = [], [], [], []
    for w in words:
        if m := _SOLV.match(w):
            solv = (m[1].upper(), m[2])
        elif _REL.match(w):
            rel.append(w.upper())
        elif _DISP.match(w):
            disp.append(w.upper())
        elif re.match(r"(?i)^(abc)$", w) and disp:
            disp[-1] += "(ABC)"
        elif re.match(r"(?i)^gcp(\(.*\))?$", w):
            disp.append("gCP")
        elif re.match(r"(?i)^(u|r|ro)ks$", w):
            pass
        elif is_method(w):
            meth.append(w)
        elif _JOB.match(w):
            pass
        elif _BASIS.match(w):
            basis = basis or w
        else:
            other.append(w)
    hf = [w for w in meth if _HF.match(w)]
    main = [w for w in meth if not _HF.match(w)] or hf[:1]
    mr = bool(c.get("multireference") or c.get("mr_unread"))
    if not main and not mr:                              # nichts in der Zeile: der Eingabeblock bzw. die gedruckte Methode
        main = [th["functional"]] if th.get("functional") else ["ROCIS"] if th.get("rocis") else other or (["HF"] if th.get("hf") else [])
    method = "/".join(main)
    if main and (_DFT.match(method) or _CORR.match(method)):
        method = _spin(words, method)
    if (_CORR.match(method) or _DOUBLE.search(method)) and any(re.match(r"(?i)^nofrozencore$", w) for w in words):
        method += "(full)"
    method += "".join("-" + d for d in disp) if method else ""
    method = "-".join(rel[:1] + [method]) if method and rel else method
    if s:                                                # Modell und Lösungsmittel, wie gerechnet (auch aus %cpcm)
        name = solv[1] if solv else ""
        if not name:
            name = s.get("solvent") or ""
            if name.upper() == "CUSTOM" or not name:
                name = f"ε = {s['eps']}" if s.get("eps") else ""
            elif name.isupper() and name.isalpha() and len(name) > 4:      # die Ausgabe druckt „DIMETHYLSULFOXIDE“
                name = name.capitalize()
        solv = ("SMD" if s.get("model") == "SMD" else solv[0] if solv else s.get("model") or "CPCM", name)
    printed = th.get("basis") or []
    return dict(method=method, rel=rel[0] if rel else "", basis=basis or (printed[0] if printed else ""), mix=_mix(th), solv=solv or ("", ""))


def _route_option(route, key):
    """Wert einer Option der Route: „scrf=(iefpcm, solvent=thf)“ -> „iefpcm, solvent=thf“; None, wenn sie fehlt."""
    m = re.search(r"(?i)(?:^|\s)" + key + r"\s*(?:=\s*)?(\(([^)]*)\)|=?([^\s()]*))", route)
    return None if m is None else (m[2] if m[2] is not None else m[3] or "")


def _gaussian_parts(c):
    route = " ".join(c.get("keywords") or [])
    words = [re.sub(r"^#[pntPNT]?", "", x) for x in route.split()]
    # „#b3lyp/6-31g*“ (Methode direkt am #) und „ccsd(t)/…“ zählen, „iop(10/93=1)“ und andere Optionen mit „/“ nicht
    meth = [w for w in words if re.match(r"^[^/=()]+(\([^/=()]*\))?/", w)][:1]
    if not meth:                                         # „#p opt freq b3lyp def2svp …“: Methode und Basis getrennt
        rest = [w for w in words if w and "=" not in w and "(" not in w and w.lower() not in _G_JOB]
        meth = ["/".join(rest)] if len(rest) == 2 else []    # nur wenn genau zwei Wörter bleiben, sonst nichts raten
    if not meth:
        return None
    method, _, basis = meth[0].partition("/")
    d = (_route_option(route, "empiricaldispersion") or _route_option(route, "em") or "").lower()
    if d in GAUSS_DISP:
        method += "-" + GAUSS_DISP[d]
    scrf, solv = _route_option(route, "scrf"), ("", "")
    if scrf is not None:
        m = re.search(r"(?i)solvent\s*=\s*((?:n,n-)?[^\s,()]+)", scrf)
        solv = ("SMD" if re.search(r"(?i)\bsmd\b", scrf) else "CPCM" if re.search(r"(?i)\bcpcm\b", scrf) else "PCM", m[1] if m else "")
    return dict(method=method, rel="", basis=basis, mix="basis sets defined in the input" if re.match(r"(?i)^gen(ecp)?$", basis) else "", solv=solv)


def parts(c):
    """{"method", "rel", "basis", "mix", "solv": (Modell, Lösungsmittel)} einer Rechnung oder None."""
    return None if c is None else _gaussian_parts(c) if c.get("program") == "Gaussian" else _orca_parts(c)


def solvation_text(solv):
    return "" if not solv[0] else f"({solv[0]}:{solv[1]})" if solv[1] else f"({solv[0]})"


def level(c, method="") -> str:
    """Rechenniveau wie in Veröffentlichungen: „UPBE0-D3BJ/def2-TZVP[EPR-III for selected atoms](CPCM:THF)“, Schreibweise wie in der
    Eingabe. `method` ersetzt die Methode der Eingabezeile (Zustand einer Multireferenzrechnung: „CASSCF(4,4)“)."""
    p = parts(c)
    if p is None:
        return ""
    name = (f"{method}-{p['rel']}" if p["rel"] else method) if method else p["method"]
    out = "/".join(x for x in (name, p["basis"] + (f"[{p['mix']}]" if p["mix"] and p["basis"] else "")) if x)
    return out + solvation_text(p["solv"]) if out else ""
