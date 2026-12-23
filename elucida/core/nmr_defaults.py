"""
elucida/core/nmr_defaults.py - Eigene Vorgaben für 1D-FIDs, die in TopSpin nie verarbeitet wurden (ohne Qt).

Erlaubnis des Nutzers vom 22.12.2026. Gerechnet wird genau wie mit TopSpins Parametern (`nmr_proc.process_1d`), nur stehen Fenster und
Größe hier statt in procs; was `nmr_proc.blockers` an der Aufnahme ablehnt (Digitalfilter, AQ_mod, NUS …), bleibt abgelehnt.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from elucida.app.i18n import T
from elucida.core import nmr_proc as NP
from elucida.formats import bruker_nmr as BN

# Verbreiterung in Hz. ¹H und ¹³C: Vorschlag, dem der Nutzer zugestimmt hat. ¹⁹F wie ¹H (schmale Linien, kleine Kopplungen
# J(FH)/J(FF); so auch in TopSpins Vorgabe-procs). Alle übrigen Kerne wie ¹³C: 1 Hz (³¹P: 10 von 15 öffentlichen Sätzen),
# nie mehr – ein zu schmales Fenster kostet nur Rauschen, ein zu breites Auflösung; breite Kerne (¹¹B, ¹⁷O) stellt der Nutzer ein.
LB = {"1H": 0.3, "19F": 0.3}
LB_OTHER = 1.0
LB_MAX = 1000.0
SI_MAX = 2 ** 21
# procs einer nur aufgenommenen Messung (31 öffentliche Sätze): alle diese Werte und kein 1r. SI, LB, SW_p, OFFSET darin
# stammen aus dem Parametersatz (SW_p passte nie zu SW_h) und werden nicht benutzt.
UNTOUCHED = {"FT_mod": 0, "PH_mod": 0, "STSI": 0, "STSR": 0, "PHC0": 0, "PHC1": 0, "TDeff": 0, "TDoff": 0, "ME_mod": 0,
             "REVERSE": "no", "NC_proc": 0}


def untouched(p, has_1r):
    """Nie gerechnet? p = procs oder None (keine Datei). Ein einziger anderer Wert heißt: TopSpins Einstellungen gelten."""
    return p is None or not has_1r and all(p.get(k) == v for k, v in UNTOUCHED.items())



def _pow2(n):
    return 1 << max(1, (int(n) - 1).bit_length())


def lb_default(nucleus):
    return LB.get(nucleus, LB_OTHER)


def si_default(a):
    """Nächste Zweierpotenz ≥ TD. TD zählt Real- und Imaginärteile, also mindestens doppelt so viele Punkte wie der FID."""
    return _pow2(a["TD"])


def si_choices(a):
    """Wählbare Größen: von „kein FID-Punkt fällt weg“ bis zum Vierfachen der Vorgabe."""
    lo, hi = _pow2(a["TD"] // 2), 4 * si_default(a)
    return [1 << k for k in range(lo.bit_length() - 1, hi.bit_length()) if 1 << k <= max(SI_MAX, si_default(a))]


def values(a, nucleus, own=None):
    """Benutzte Werte dict(lb, si): Vorgabe, darüber die des Nutzers (own aus dem Zustand). Unmögliche: ValueError."""
    v = dict(lb=lb_default(nucleus), si=si_default(a))
    v.update({k: own[k] for k in v if own and own.get(k) is not None})
    lb, si = v["lb"], v["si"]
    if isinstance(lb, bool) or not isinstance(lb, (int, float)) or not math.isfinite(lb) or not 0 <= lb <= LB_MAX:
        raise ValueError(T("nmr_def_bad", key="LB", v=lb))
    if isinstance(si, bool) or si not in si_choices(a):
        raise ValueError(T("nmr_def_bad", key="SI", v=si))
    return dict(lb=float(lb), si=int(si))


def params(a, v):
    """Parameter in der Form von procs für `blockers`, `process_1d` und die Achse; Breite aus acqus, Phase 0/0."""
    return dict(SI=v["si"], STSI=v["si"], STSR=0, SW_p=a.get("SW_h"), WDW=1, LB=v["lb"], PH_mod=1, FT_mod=6, BC_mod=0, ME_mod=0,
                TDeff=0, TDoff=0, REVERSE="no", PHC0=0.0, PHC1=0.0)


def refusal(a, p):
    """Gründe, warum auch mit eigenen Vorgaben nicht gerechnet wird (Aufnahme ungeprüft oder unvollständig), leer = erlaubt."""
    why = NP.blockers(a, p, plain=True)
    why += [T("b1nmr_why_missing", key=k) for k in ("BF1", "SFO1") if not NP._is_num(a.get(k))]
    sw = a.get("SW_h")
    if NP._is_num(sw) and not (math.isfinite(sw) and sw > 0):
        why.append(f"SW_h = {sw}")
    return why


def choose(expdir, a, procno, nucleus, own, name):
    """Gelten die eigenen Vorgaben? -> None (TopSpins procs gilt, auch wenn es fehlt und das ein Fehler ist) oder
    dict(p = Parameter, used = benutzte Werte, standard = Vorgabe, sizes = wählbare SI, late = inzwischen in TopSpin
    gerechnet). own: True = erlaubt, wenn nie gerechnet (auch unter keiner anderen Nummer, sonst Meldung);
    dict = im Zustand festgehaltene Werte (bleiben, auch wenn später ein procs dazukommt: bestätigte Signale rechnen nie still anders); None = nicht erlaubt (Zustand mit TopSpins Parametern)."""
    if own is None:
        return None
    d = Path(expdir)
    pdir = d / "pdata" / str(procno)
    p = BN.procs(pdir) if (pdir / "procs").is_file() else None
    fresh = untouched(p, (pdir / "1r").is_file())
    if own is True:
        if not fresh:
            return None
        other = [q.name for q in sorted((d / "pdata").glob("*"), key=lambda q: (len(q.name), q.name)) if q != pdir and (
            (q / "1r").is_file() or (q / "procs").is_file() and not untouched(BN.procs(q), False))]
        if other:                                          # gerechnet, nur unter anderer Nummer: nie daran vorbei
            raise ValueError(T("nmr_raw_other_procno", name=name, no=procno, other=", ".join(other)))
    td = a.get("TD")
    why = [] if nucleus else [T("b1nmr_why_missing", key="NUC1")]
    if isinstance(td, bool) or not isinstance(td, int) or td < 4:
        why.append(T("b1nmr_why_missing", key="TD") if td is None else f"TD = {td}")
    if why:
        raise ValueError(T("nmr_def_refused", name=name, why=", ".join(why)))
    v = values(a, nucleus, own if isinstance(own, dict) else None)
    q = params(a, v)
    why = refusal(a, q)
    if why:
        raise ValueError(T("nmr_def_refused", name=name, why=", ".join(why)))
    return dict(p=q, used=v, standard=values(a, nucleus), sizes=si_choices(a), late=not fresh)


def check_fid(fid, a, name):
    """ValueError bei leerem oder unlesbarem FID (Messung angelegt, nicht gelaufen)."""
    if not np.all(np.isfinite(fid)):
        raise ValueError(T("nmr_def_refused", name=name, why=T("nmr_def_nan")))
    g = NP.group_delay(a) or 0.0
    if fid.size <= 2 * g or not np.any(fid[int(math.ceil(g)):]):
        raise ValueError(T("nmr_def_refused", name=name, why=T("nmr_def_empty")))
