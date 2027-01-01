"""elucida/app/compare_more.py - weitere Stände je Verbindung für die Vergleiche (`compare.json`), jeder mit eigenem Schlüssel `x_…`.

Die Einträge aus `comparison.ENTRY` bleiben unberührt: ein Projekt aus 2.0 hat diese Schlüssel nicht, seine Vergleiche bleiben
gültig und gleich; nur was die neuen Werte zeigt, meldet „fehlt“ und bietet „Aktualisieren“ an. Wie dort kommt jeder Wert als Text
genau so aus dem Tab, wie er ihn zeigt."""
from __future__ import annotations

from elucida.app import compare_traces as TR
from elucida.core import uvvis as core

MINUS = "−"
STATE = {"x_fluo": "fluo", "x_hcell": "hcell", "x_dft": "dft", "x_hplc": "hplc", "x_hrms": "hrms", "x_irms": "irms", "x_xray": "xray",
         "x_sec": "sec"}                                     # Stand -> Zustandsschlüssel des Tabs (zugleich Name des Tabs)
EXTRA = tuple(STATE)
PAYLOAD = {"x_fluo": ("phi", "tau", "traces"), "x_hcell": ("cells", "traces"), "x_dft": ("calcs",),
           **{k: ("traces",) for k in ("x_hplc", "x_hrms", "x_irms", "x_xray", "x_sec")}}
# Spalten der Eigenschaftstabelle: Stand -> Schlüssel; Köpfe englisch wie die Ausgabe
COLS = {"x_fluo": ("fx_phi", "fx_tau"), "x_hcell": ("hx_cycle", "hx_day", "hx_r2", "hx_fit"), "x_dft": ("dx_gap",)}
HEADS = {"fx_phi": "*Φ*", "fx_tau": "*τ*", "hx_cycle": "Capacity loss per cycle / %", "hx_day": "Capacity loss per day / %",
         "hx_r2": "*R*^{2} (capacity fit)", "hx_fit": "Capacity fit", "dx_gap": "*E*_{LUMO} − *E*_{HOMO} / eV"}
SOURCE = {k: src for src, keys in COLS.items() for k in keys}
MODEL = {"lin": "linear", "exp": "exponential"}


def _files(st, *keys):
    return [st.get(k) for k in keys if st.get(k)]


def _shown(st):
    return [e for e in st.get("entries") or [] if isinstance(e, dict) and e.get("visible", True)]


def has_data(key, st) -> bool:
    st = st or {}
    if key == "x_fluo":
        return bool(st.get("decay_file") or st.get("exc_file") or str(st.get("phi") or "").strip())
    if key == "x_hcell":
        return bool(_shown(st) or _shown(st.get("el") or {}))
    if key == "x_dft":
        return bool(st.get("entries"))
    if key == "x_hplc":
        return any(e.get("kind") in ("chrom", "tga", "dsc") for e in st.get("entries") or [])
    if key == "x_xray":
        return any((e.get("pxrd") or {}).get("file") for e in st.get("entries") or [])
    return bool(st.get({"x_hrms": "ms_raw", "x_irms": "ram_file", "x_sec": "spec_files"}.get(key)))


def raw_files(key, st) -> list:
    """Dateien, aus denen der Eintrag entsteht (fehlt eine, bleibt der letzte Stand)."""
    st = st or {}
    if key == "x_fluo":
        return _files(st, "decay_file", "irf_file", "exc_file")
    if key == "x_hcell":
        return [f for e in _shown(st) for f in [e.get("file")] + list(e.get("steps") or [])] \
            + [e.get(k) for e in _shown(st.get("el") or {}) for k in ("file", "blank")]
    if key == "x_dft":
        return [e.get("file") for e in _shown(st)]
    if key == "x_hplc":
        return [e.get("file") for e in st.get("entries") or [] if e.get("kind") in ("chrom", "tga", "dsc")]
    if key == "x_xray":
        return [f for e in st.get("entries") or [] if (e.get("pxrd") or {}).get("file") for f in (e.get("file"), e["pxrd"]["file"])]
    return list(st.get("spec_files") or []) + _files(st, "dta") if key == "x_sec" else _files(st, {"x_hrms": "ms_raw", "x_irms": "ram_file"}[key])


# ============================================================================ Einträge
def _fluo(main):
    """Φ und τ wie die Kennwerte des Tabs, τ mit der Einheit und der Art des Mittels von dort."""
    tab = main.fl_tab
    row, _head, kind, _phi = tab.tau.props()
    res = tab.tau.res
    return {"phi": str(row[3]), "tau": str(row[4]), "tau_unit": tab.tau.tau_unit() if row[4] else "", "tau_kind": kind if row[4] else None,
            "tau_bound": bool(row[4] and res and res["at_bound"]), "traces": TR.fluo(tab)}


def _hcell(main):
    """Kapazitätsverlust je Zyklus und je Tag wie die Zusammenfassung; nur, wenn im Tab ein Fit gewählt ist."""
    from elucida.tabs import hcell as HC
    tab, out = main.hcell_tab, []
    for r in tab.evaluate():
        c, f = {"uid": r[0]["uid"], "label": r[0].get("label", ""), "fade": None}, tab.fade_of(r)
        if f is not None and f["cycle"]:
            one = lambda v: {"t": HC.loss_text(v), "r2": core.r2_text(v["r2"]) if v["r2"] is not None else ""} if v else None      # noqa: E731
            c["fade"] = {"model": f["model"], "span": HC.span_text(f["cycles"]), "n": len(f["cycles"]), "cycle": one(f["cycle"]), "day": one(f["day"])}
        out.append(c)
    return {"cells": out, "traces": TR.hcell(tab)}


def frontier(table):
    """(E_HOMO, E_LUMO) in eV ungerundet; nur geschlossenschalig mit ganzen Besetzungen (wie `comparison._frontier`), sonst None."""
    rows = table.get("")
    if not rows or "a" in table or any(min(abs(o - k) for k in (0, 1, 2)) > 1e-3 for _, o, _ in rows):
        return None
    homo, by = max((n for n, o, _ in rows if o > 0.5), default=None), {n: e for n, _, e in rows}
    a, b = by.get(homo), by.get(homo + 1) if homo is not None else None
    return (a, b) if a is not None and b is not None and a == a and b == b else None


def _dft(main):
    """Abstand der Grenzorbitale aus den Energien der Ausgabe (der Tab zeigt ihn nicht), dazu Methode und Basis."""
    from elucida.tabs import dft_pages as PG
    tab, out = main.dft_tab, []
    for e in tab.st.get("entries") or []:
        c = tab.calc_of(e)
        if c is None:
            continue
        table = tab.orb_table(e)
        fr = frontier(table)
        out.append({"uid": e.get("uid") or e["file"], "name": e.get("name") or "", "level": PG.level_of_theory(c),
                    "gap": f"{core.round_half_up(fr[1] - fr[0], 2):.2f}".replace("-", MINUS) if fr else "",
                    "prog": c.get("program") or "", "mo": [round(v, 4) for v in fr] if fr else None, "table": bool(table)})
    return {"calcs": out}


ENTRY = {"x_fluo": _fluo, "x_hcell": _hcell, "x_dft": _dft, **{k: (lambda main, k=k: {"traces": TR.READ[k](main)}) for k in TR.READ}}


# ============================================================================ Eigenschaftstabelle
def cell(rec, member):
    """Messung der H-Zelle dieser Zeile (Wahl wie bei den übrigen Werten der H-Zelle)."""
    cs = (rec["tabs"].get("x_hcell") or {}).get("cells") or []
    return next((c for c in cs if c["uid"] == (member or {}).get("hc_cell")), cs[0] if cs else None)


def calc(rec, member):
    cs = (rec["tabs"].get("x_dft") or {}).get("calcs") or []
    return next((c for c in cs if c["uid"] == (member or {}).get("dft_calc")), cs[0] if cs else None)


def fit_text(f):
    return f"{MODEL[f['model']]}, cycles {f['span']}"


def value(key, rec, member) -> str:
    """Wert einer neuen Spalte als Text (leer: gibt es nicht)."""
    if key in COLS["x_fluo"]:
        f = rec["tabs"].get("x_fluo") or {}
        if key == "fx_phi":
            return f.get("phi", "")
        return f"{f['tau']} {f['tau_unit']}" if f.get("tau") else ""
    if key in COLS["x_dft"]:
        return (calc(rec, member) or {}).get("gap", "")
    f = (cell(rec, member) or {}).get("fade")
    if not f:
        return ""
    if key == "hx_fit":
        return fit_text(f)
    if key == "hx_r2":
        return f["cycle"]["r2"]
    return (f[key[3:]] or {}).get("t", "")


def _names(groups):
    """{Aussage: [Namen]} -> „A (X, Y); B (Z)“, bei einer Aussage für alle nur sie."""
    return "; ".join(f"{k} ({', '.join(v)})" for k, v in groups.items()) if len(groups) > 1 else next(iter(groups), "")


def notes(cols, rows) -> list:
    """Fußnoten der Tabelle (englisch, Markup): was zu den Zahlen der neuen Spalten gesagt werden muss.
    cols: Schlüssel der Tab-Spalten; rows: [(Name, Stand, Mitglied, {Schlüssel mit unverändertem Tab-Wert})]."""
    out = []
    if "fx_tau" in cols:
        kinds, bound = {}, []
        for name, rec, _m, keys in rows:
            f = rec["tabs"].get("x_fluo") or {}
            if "fx_tau" not in keys or not f.get("tau"):
                continue
            kinds.setdefault({"amp": "amplitude-weighted average of a biexponential fit", "int": "intensity-weighted average of a biexponential fit"}.get(
                f["tau_kind"], "monoexponential fit"), []).append(name)
            bound += [name] if f.get("tau_bound") else []
        if kinds:
            out.append(f"*τ*: {_names(kinds)}." + (f" A fit parameter lies at its limit: {', '.join(bound)}." if bound else ""))
    if any(c in cols for c in ("hx_cycle", "hx_day")):
        fits = {}
        for name, rec, m, keys in rows:
            f = (cell(rec, m) or {}).get("fade")
            if f and {"hx_cycle", "hx_day"} & set(keys):
                fits.setdefault(f"{MODEL[f['model']]} fit of the discharge capacity of cycles {f['span']}", []).append(name)
        if fits:
            out.append(f"Capacity loss: {_names(fits)}; errors are standard errors from the fit.")
    if "dx_gap" in cols:
        lv = {}
        for name, rec, m, keys in rows:
            c = calc(rec, m)
            if "dx_gap" in keys and c and c["gap"]:
                lv.setdefault(c["level"] or "method not recognized", []).append(name)
        if lv:
            out.append("*E*_{LUMO} − *E*_{HOMO}: difference of the calculated orbital energies, rounded after subtraction; " + _names(lv) + ".")
    return out
