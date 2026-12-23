"""
elucida/tabs/nmr_defaults.py - Eigene Vorgaben für nie verarbeitete 1D-FIDs im NMR-Tab (Rechnung: core/nmr_defaults).

Zustand: `proc["own"]` = dict(lb, si) mit den benutzten Werten, nur bei solchen Spektren. Sie stehen immer darin, auch
unverändert: eine spätere Programmversion mit anderer Vorgabe rechnet ein gespeichertes Spektrum nie still neu.
"""
from __future__ import annotations

from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QHBoxLayout, QPushButton

from elucida.app.i18n import T
from elucida.core import nmr_defaults as ND


def wanted(s):
    """`own` für `raw_dataset`: neues Spektrum = erlaubt; sonst, was im Zustand steht (None: TopSpins Parameter)."""
    pr = s.get("proc")
    return pr.get("own") if pr else True


def cached(cache, key, own, read):
    """Rohdaten aus dem Zwischenspeicher oder über `read()`; je Experiment nur ein Stand mit eigenen Vorgaben (beim Verstellen
    von LB blieben sonst viele große Felder liegen)."""
    k = key + (own["lb"], own["si"]) if isinstance(own, dict) else key
    if k not in cache:
        ds = read()
        if ds["defaults"]:
            for old in [x for x in cache if isinstance(x, tuple) and len(x) == len(key) + 2 and x[:3] == key[:3]]:
                del cache[old]
            u = ds["defaults"]["used"]
            k = key + (u["lb"], u["si"])
        cache[k] = ds
    return cache[k]


def notes(mine):
    """Sichtbarer Hinweis: eigene Vorgaben (oder vom Nutzer geändert), nicht aus TopSpin."""
    u = mine["used"]
    out = [T("nmr_def_note" if u == mine["standard"] else "nmr_def_note_own", lb=f"{u['lb']:g}", si=u["si"])]
    return out + ([T("nmr_def_late")] if mine["late"] else [])


def first(ds):
    """Anfangszustand der Verarbeitung (über `raw_proc_defaults`): benutzte Werte, Phase als unbestätigter Vorschlag. DEPT/APT: keine
    (der Vorschlag setzt positive Signale voraus), der Nutzer stellt sie ein. Mit TopSpins Parametern: leer."""
    from elucida.tabs.nmr import SIGNED_KINDS
    if not ds["defaults"]:
        return {}
    out = dict(own=dict(ds["defaults"]["used"]), phase="none")
    if not any(ds["kind"].startswith(k) for k in SIGNED_KINDS):
        from elucida.core import nmr_analysis as NA
        p0, p1 = NA.autophase(ds["spec"], ds["hzpt"], NA.phase_limits(ds["nucleus"]))
        out.update(phc0=float((p0 + 180) % 360 - 180), phc1=float(p1), phase="auto")
    return out


def build(tab, form):
    """Zeilen „Fenster“ und „Punkte (SI)“ der Karte Verarbeitung (nur bei eigenen Vorgaben sichtbar)."""
    tab.sp_lb = QDoubleSpinBox(decimals=2, minimum=0, maximum=ND.LB_MAX, singleStep=0.1, suffix=" Hz", keyboardTracking=False)
    tab.sp_lb.setToolTip(T("nmr_def_lb_tip"))
    tab.sp_lb.valueChanged.connect(lambda v: change(tab, lb=float(v)))
    tab.cmb_si = QComboBox()
    tab.cmb_si.setToolTip(T("nmr_def_si_tip"))
    tab.cmb_si.currentIndexChanged.connect(lambda _i: change(tab, si=tab.cmb_si.currentData()))
    tab.btn_def = QPushButton(T("nmr_def_reset"))
    tab.btn_def.setToolTip(T("nmr_def_reset_tip"))
    tab.btn_def.clicked.connect(lambda: change(tab, reset=True))
    row = QHBoxLayout()
    row.addWidget(tab.btn_def)
    form.addRow(T("nmr_def_lb"), tab.sp_lb)
    form.addRow(T("nmr_def_si"), tab.cmb_si)
    form.addRow("", row)
    tab._def_form, tab._def_rows = form, (tab.sp_lb, tab.cmb_si, row)
    for r in tab._def_rows:
        form.setRowVisible(r, False)


def fill(tab, ds):
    """Felder zum gewählten Spektrum; ds None oder mit TopSpins Parametern: Zeilen verborgen."""
    mine = ds["defaults"] if ds else None
    for r in tab._def_rows:
        tab._def_form.setRowVisible(r, bool(mine))
    if not mine:
        return
    for w in (tab.sp_lb, tab.cmb_si):
        w.blockSignals(True)
    tab.sp_lb.setValue(mine["used"]["lb"])
    tab.cmb_si.clear()
    for n in mine["sizes"]:
        tab.cmb_si.addItem(T("nmr_def_si_std", n=n) if n == mine["standard"]["si"] else str(n), n)
    tab.cmb_si.setCurrentIndex(tab.cmb_si.findData(mine["used"]["si"]))
    for w in (tab.sp_lb, tab.cmb_si):
        w.blockSignals(False)
    tab.btn_def.setEnabled(mine["used"] != mine["standard"])


def change(tab, lb=None, si=None, reset=False):
    """LB oder SI ändern bzw. zurück zur Vorgabe: ein Rückgängig-Schritt; Bestätigtes steht danach auf „prüfen“. Die Phase bleibt
    (sie zählt über die Spektrenbreite, unabhängig von SI)."""
    from elucida.tabs.nmr import mark_check
    s = tab.raw_current()
    if tab._loading or s is None or not s["proc"].get("own"):
        return
    pr = s["proc"]
    new = dict(tab.raw_ds(s)["defaults"]["standard"]) if reset else dict(pr["own"])
    if lb is not None:
        new["lb"] = round(lb, 2)
    if si is not None:
        new["si"] = int(si)
    if new == pr["own"]:
        return
    pr["own"] = new
    mark_check(s, "window")
    tab.refresh_ref(s)
    tab.changed()
