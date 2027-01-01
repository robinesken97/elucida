"""
elucida/tabs/nmr_web.py - Auswertung eigener NMR-Spektren in der Oberfläche von openNMR (frontend/opennmr).

Die Seite zeichnet und nimmt Klicks entgegen, sonst nichts: Zustand, Rechnung, Bestätigung und SI-Zeile bleiben in
`NMRTab`. `Api.handle` beantwortet die Befehle der Seite (ohne Webfenster aufrufbar, so prüft ihn der Selbsttest), `Api.state`
ist alles, was sie zeigt. Nach jeder Änderung bekommt sie den ganzen Zustand neu; sie rechnet und behält nichts selbst.
"""
from __future__ import annotations

import base64
import functools
import inspect
import json
import threading
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, QFile, QIODevice, QObject, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QVBoxLayout, QWidget
from shiboken6 import isValid

from elucida import ROOT
from elucida.app import style as STYLE
from elucida.app.i18n import T, TEXTS, get_lang
from elucida.app import panel as PANEL
from elucida.core import nmr_look as LOOK
from elucida.core import nmr_nuclei as NN
from elucida.tabs import nmr as NMR
from elucida.tabs import nmr_defaults as OWN
from elucida.tabs.nmr_web2d import PlaneApi, is_plane
from elucida.tabs.base import PAGE_INSET, side_bar

ASSETS = ROOT / "assets" / "opennmr"
SETTING = "ui/nmr_web"
BASELINES = ("poly5lines", "poly5", "bernstein3", "off")
BASELINES_X = ("wide", "poly5lines", "background", "poly5", "bernstein3", "off")     # andere Kerne als ¹H/¹³C
PAGE_TEXTS = ("nmrw_", "nmr_def_", "nmr_xi15", "nmrx_digits", "auto")          # Textschlüssel, die die Seite bekommt


def enabled(settings):
    """Auswertung auf der openNMR-Seite? Gehört zur neuen Oberfläche der Tabs (`PANEL.enabled`); `ELUCIDA_NMRWEB=0` bzw. 1
    schaltet beim Entwickeln einzeln. Im Selbsttest (`PANEL.BY_SETTING`) entscheidet die eigene Einstellung."""
    import os
    env = os.environ.get("ELUCIDA_NMRWEB")
    if env in ("0", "1"):
        return env == "1"
    return settings.value(SETTING, False, type=bool) if PANEL.BY_SETTING else PANEL.enabled(settings)


def decimate(y, start, end, columns):
    """Kurve für die Zeichenfläche als float32-Paare (Punkt ab start, Wert): je Spalte kleinster und größter Wert in
    ihrer Reihenfolge, damit schmale Linien beim Verkleinern nie verschwinden."""
    y = np.asarray(y)[max(0, int(start)):max(0, int(end))]
    n, columns = y.size, max(1, int(columns))
    if n <= 2 * columns:
        out = np.empty((n, 2), np.float32)
        out[:, 0], out[:, 1] = np.arange(n), y
        return out.ravel()
    edge = np.arange(columns + 1) * n // columns
    a, b = edge[:-1], edge[1:]
    idx = np.minimum(a[:, None] + np.arange((b - a).max()), b[:, None] - 1)
    v, row = y[idx], np.arange(columns)
    lo, hi = idx[row, v.argmin(1)], idx[row, v.argmax(1)]
    first, second = np.minimum(lo, hi), np.maximum(lo, hi)
    return np.stack([first, y[first], second, y[second]], 1).astype(np.float32).ravel()


def to_page(phc0, phc1, pivot):
    """Phase wie procs (exp(−i·(PHC0 + PHC1·i/SI)), Drehpunkt links) -> openNMR (exp(+i·…), PH0 am Drehpunkt)."""
    return dict(p0=float((-(phc0 + phc1 * pivot) + 180) % 360 - 180), p1=0.0 - float(phc1), pivot=float(pivot))


def from_page(ph):
    p1 = -float(ph["p1"])
    return float((-float(ph["p0"]) - p1 * float(ph["pivot"]) + 180) % 360 - 180), p1


def signed(ds):
    """DEPT/APT: Vorzeichen zählt, keine Integrale und keine automatische Phase (wie die Knöpfe in `NMRTab`)."""
    return any(ds["kind"].startswith(x) for x in NMR.SIGNED_KINDS)


def baselines(nucleus, key=None):
    """Wählbare Basislinien je Kern; eine früher gewählte bleibt in der Liste."""
    out = BASELINES if nucleus in NN.TESTED else BASELINES_X
    return out if key is None or key in out else (key,) + out


def has_imag(ds):
    """TopSpins 1r ohne 1i: Phase nicht änderbar."""
    return bool(ds["own"] or np.any(ds["spec"].imag))


def whole(n, lo):
    """Kernzahl der Seite: ganze Zahl lo…99 wie die Felder in `NMRTab`, sonst Meldung."""
    if isinstance(n, bool) or float(n) != int(n) or not lo <= n <= 99:
        raise ValueError(T("nmrw_bad_number", lo=lo))
    return int(n)


def pick(index, n):
    """Zeile der Seite: 0…n−1, sonst Meldung (−1 träfe in Python still die letzte)."""
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < n:
        raise ValueError(T("nmrw_gone"))
    return index


class Api(PlaneApi, QObject):
    """Befehle der Seite an einen `NMRTab`. Rückgabe: JSON-Wert, `bytes` (float32-Feld) oder `Later`."""

    def __init__(self, tab):
        super().__init__(tab)
        self.tab, self.told = tab, ""
        # am Fenster, nicht am Tab: Rückgängig baut den Tab neu, die Seite behält ihre Kurven je (id, revision)
        self._rev, self._ids = tab.main.__dict__.setdefault("_nmr_web_seen", ({}, {}))

    # -- Lesen ----------------------------------------------------------------------------------------------------
    def ctx(self):
        ctx = self.tab._raw_ctx()
        if ctx is None:
            raise ValueError(T("nmrw_no_spectrum"))
        return ctx

    def doc(self, id):
        """Wie `ctx`, aber das Spektrum, nach dem die Seite fragt: beim Wechsel ist das kurz noch das vorige."""
        s = next((x for x in self.tab.st["spectra"] if self._ids.get(x["uid"]) == id), None)
        if s is None or s.get("source") != "bruker" or not s.get("proc"):
            raise ValueError(T("nmrw_no_spectrum"))
        ds = self.tab.raw_ds(s)
        return s, ds, self.tab.raw_y(s, ds), s["proc"].get("ref") or 0.0

    def _id(self, uid):
        return self._ids.setdefault(uid, len(self._ids) + 1)

    def _facts(self, s, c):
        """Was nur von der Kurve abhängt: laufende Nummer, kleinster/größter Wert, höchste Stelle."""
        old = self._rev.get(s["uid"])
        if old is None or old["key"] != c["key"]:
            y = c["y"]
            old = self._rev[s["uid"]] = dict(key=c["key"], n=(old or {}).get("n", 0) + 1, min=float(y.min()),
                                             max=float(y.max()), top=float(np.abs(c["z"]).argmax()) / y.size)
        return old

    @staticmethod
    def _width_hz(y, ax, lo, hi, sf):
        """Halbwertsbreite der höchsten Linie im Bereich (nur für die gezeichnete Musterlinie)."""
        i = np.flatnonzero((ax >= lo) & (ax <= hi))
        if i.size < 3:
            return 1.0
        k = i[y[i].argmax()]
        a = b = k
        while a > i[0] and y[a] > y[k] / 2:
            a -= 1
        while b < i[-1] and y[b] > y[k] / 2:
            b += 1
        return float(max(0.3, (b - a) * abs(ax[1] - ax[0]) * sf))

    def spectrum(self, mol=None):
        """Das gewählte Spektrum als `DocumentInfo` der Seite, dazu `el`: Bestätigungen, Hinweise, Signale."""
        from elucida.core import nmr_analysis as NA
        tab = self.tab
        s, ds, c, ref = self.ctx()
        pr, a, y, ax = s["proc"], tab.ana(s), c["y"], ds["ax"]
        f, sigs = self._facts(s, c), a["signals"]
        nuc = tab.nucleus_info(s)
        d = nuc["digits"]
        k = tab.norm_factor(s, c, ds)
        ranges = [tab.int_range(g) for g in sigs] + [(i["lo"], i["hi"]) for i in a["integrals"]]
        areas = [float(v) for v in NA.integrate(y, ax, ranges)] if ranges else []
        own = areas[len(sigs):] or areas
        k0 = k or next((1.0 / v for v in own if v > 0), None)   # ohne Maßstab wie MNova: erstes Integral = 1
        vals = [None if k0 is None else v * k0 for v in areas]
        mults, infos, rows = [], [], []
        for g, area in zip(sigs, vals):
            n_h = tab.signal_nh(g, k, c, ds)
            st = tab.sig_status(g)
            ppm = (g["shift"] if g.get("shift") is not None else (g["lo"] + g["hi"]) / 2) + ref
            mults.append({"from": g["hi"] + ref, "to": g["lo"] + ref, "nuclei": n_h, "uid": g["uid"],
                          "ok": st in ("confirmed", "taken"), "atoms": self._atoms(g, mol)})
            infos.append(dict(ppm=ppm, kind=g.get("mult") or "m", jsHz=[float(j) for j in g.get("J") or ()],
                              lines=len(g.get("lines") or ()), value=area, explained=None,
                              widthHz=self._width_hz(y, ax, g["lo"], g["hi"], ds["sf"])))
            rows.append(dict(uid=g["uid"], hi=g["hi"] + ref, lo=g["lo"] + ref, status=st, area=area,
                             pos=(f"{ppm:.{d}f}" if g.get("shift") is not None else f"{g['hi'] + ref:.{d}f} – {g['lo'] + ref:.{d}f}")
                             .replace("-", "−"), kind=NN.signal_class(g), js=", ".join(f"{j:.1f}" for j in g.get("J") or ()),
                             nh=n_h, nh_own=g.get("nH"), assign=g.get("assign") or "", atoms=self._atoms(g, mol),
                             state=T("nmr_sigst_" + st), notes=" ".join(g.get("notes") or ()),
                             unmeasured=bool(g.get("unmeasured") and not g.get("j_accepted")),
                             why=", ".join(T("nmr_check_" + x) for x in g.get("check") or ())))
        peaks = [p["x"] + ref for p in a["peaks"]]
        at = lambda x: int(np.clip(round((x - ref - ax[0]) / (ax[1] - ax[0])), 0, ax.size - 1))   # noqa: E731
        imag, sign = has_imag(ds), signed(ds)
        return dict(
            id=self._id(s["uid"]), name=self.name(s), path="", nucleus=ds["nucleus"],
            solvent=NMR.solvent_text(s.get("solvent") or ds["solvent"]), frequencyMhz=float(ds["sf"]), points=int(ax.size),
            firstPpm=float(ax[0] + ref), deltaPpm=float(ax[1] - ax[0]), min=f["min"], max=f["max"],
            noise=float(c["sigma"]), revision=f["n"],
            operations=[dict(op="phase", **to_page(pr["phc0"], pr["phc1"], f["top"]))],
            analysis=dict(integrals=[[hi + ref, lo + ref] for lo, hi in ranges], reference=None, peaks=peaks,
                          labels=[""] * len(peaks), multiplets=mults),   # leer: nie von selbst als Lösungsmittel benannt
            integralValues=vals, peakIntensities=[float(y[at(x)]) for x in peaks], peakWidths=[0.0] * len(peaks),
            multipletInfo=infos, canUndo=len(tab.main._undo) > 1, canRedo=bool(tab.main._redo),
            references=self.references(s, ds), marks=self.marks(s, sigs, ref),
            el=dict(look=self.look(s), look_own=bool(s.get("look")), uid=s["uid"], signals=rows, digits=d, proton=ds["nucleus"] == "1H",
                    symbol=nuc["symbol"], digits_own=tab.ana(s).get("digits", -1), integrals=nuc["integrals"], range=None if ds["nucleus"] in NN.TESTED else list(nuc["range"]),
                    scaled=k is not None, signed=sign, window=self.window(ds),
                    phase=dict(text=tab.lbl_phase.text(), ok=bool(pr.get("phase_ok")), can=imag, auto=imag and not sign,
                               p0=round(pr["phc0"], 1), p1=round(pr["phc1"], 1), busy=bool(getattr(tab, "_acme", None))),
                    baseline=dict(key=NMR.baseline_key(pr), note=self.baseline_note(ds),
                                  items=[[b, T("nmrw_bl_" + b)] for b in baselines(ds["nucleus"], NMR.baseline_key(pr))]),
                    ref=dict(text=tab.lbl_ref.text(), note=tab.lbl_ref_note.text(), ok=pr.get("ref_status") == "confirmed",
                             can=tab.btn_ref_ok.isEnabled(), unified=ds["nucleus"] != "1H",
                             can_unified=nuc["reference"]["unified"], why=nuc["reference"]["why"],
                             scale=nuc["reference"]["scale"], scales=nuc["reference"]["scales"]),
                    peaks_ok=bool(a.get("peaks_ok")), note=tab.lbl_ana.text().replace(T("nmr_norm_none"), "").strip(),
                    can_suggest=not nuc["suggest"]["multiplets"], no_suggest=nuc["suggest"]["multiplets"],
                    facts=nuc["notes"]))

    @staticmethod
    def window(ds):
        """Fenster und Punktzahl eines nie in TopSpin verarbeiteten FID; None: TopSpins Parameter gelten."""
        mine = ds["defaults"]
        return mine and dict(lb=float(mine["used"]["lb"]), si=int(mine["used"]["si"]), sizes=[int(n) for n in mine["sizes"]],
                             std=int(mine["standard"]["si"]), own=mine["used"] != mine["standard"], note=" ".join(OWN.notes(mine)))

    def baseline_note(self, ds):
        """Hinweise zur Verarbeitung ohne die Sätze, die schon bei „Fenster und Punkte“ stehen."""
        text = self.tab.lbl_proc.text()
        for x in OWN.notes(ds["defaults"]) if ds["defaults"] else ():
            text = text.replace(x, "")
        return text.strip()

    @staticmethod
    def look(s):
        """Farben des Spektrums, auf dunklem Grund aufgehellt; `set` sind die gespeicherten (für die Auswahl)."""
        own = LOOK.look(s)
        dark = STYLE._mode == "dark"
        return dict(shown={k: LOOK.on_dark(v) if dark else v for k, v in own.items()}, set=own, default=dict(LOOK.LOOK))

    @staticmethod
    def marks(s, sigs, ref):
        """Beschriftung wie in MNova: jede Linie der Signale, das Restsignal des Lösungsmittels mit Namen."""
        out = []
        for g in sigs:
            lines = [float(x) for x in g.get("lines") or ()]
            if not 0 < len(lines) <= 16:
                lines = [g["shift"]] if g.get("shift") is not None else [(g["lo"] + g["hi"]) / 2]
            out += [dict(ppm=x + ref) for x in lines]
        pr = s["proc"]
        if pr.get("ref_target") is not None and pr.get("ref_found") is not None and pr.get("ref_status") != "none":
            out.append(dict(ppm=pr["ref_found"] + ref, name=NMR.solvent_text(s.get("solvent") or "")))
        return out

    def _own(self):
        s = self.tab.current()
        if s is None or s.get("source") != "bruker":
            raise ValueError(T("nmrw_no_spectrum"))
        return s

    def do_look(self, name, color=None, everywhere=False):
        """Farbe setzen (None: Vorgabe; name None: alle auf Vorgabe). everywhere: für alle eigenen Spektren der Verbindung."""
        s = self._own()
        try:                                               # an einer Kopie: Unbekanntes ändert nichts
            LOOK.set_color({}, name or "curve", color)
        except (TypeError, ValueError):
            raise ValueError(T("nmrw_bad_command", cmd=f"{name}: {color}")) from None
        if not name and color is not None:                 # ohne Namen nur zurück zur Vorgabe
            raise ValueError(T("nmrw_bad_command", cmd=color))
        some = [x for x in self.tab.st["spectra"] if x.get("source") == "bruker"] if everywhere else [s]
        if [LOOK.set_color(x, n, color) for x in some for n in ([name] if name else LOOK.LOOK)].count(True):
            self.tab.changed()

    def do_look_all(self):
        """Farben dieses Spektrums für alle eigenen Spektren der Verbindung."""
        own = LOOK.look(self._own())
        some = [x for x in self.tab.st["spectra"] if x.get("source") == "bruker"]
        if [LOOK.set_color(x, n, c) for x in some for n, c in own.items()].count(True):
            self.tab.changed()

    @staticmethod
    def references(s, ds):
        """Werte, die eine angeklickte Linie bekommen kann: Lösungsmittel der Tabelle (Fulmer 2010) für diesen Kern, das
        der Probe zuerst, und TMS."""
        from elucida.core import nmr_impurities as IMP
        table = {"1H": (IMP.H1, IMP.SOLVENT_ROW["1"]), "13C": (IMP.C13, IMP.SOLVENT_ROW["2"])}.get(ds["nucleus"])
        if table is None:                                  # andere Kerne: Bezugssubstanz ihrer Skala = 0 ppm
            sub = NN.scale_text(ds["nucleus"], (s.get("proc") or {}).get("ref_scale"))
            return [dict(name=sub, shift=0.0, mine=False)] if sub else []
        mine = IMP.solvent_key(s.get("solvent") or ds["solvent"])
        out = [dict(name=NMR.solvent_text(r["solvent"]), shift=float(r["shift"]), mine=r["solvent"] == mine)
               for r in table[0] if r["compound"] == table[1]]
        order = {k: i for i, k in enumerate(IMP.SOLVENTS)}
        names = {NMR.solvent_text(k): i for k, i in order.items()}
        out.sort(key=lambda r: (not r["mine"], names.get(r["name"], 99)))
        return out + [dict(name="TMS", shift=0.0, mine=False)]

    @staticmethod
    def name(s):
        return Path(s.get("bruker") or s.get("file") or "").name if not s.get("mnova_doc") else Path(s["file"]).stem

    @staticmethod
    def _atoms(g, mol):
        """Zugeordnete Atome eines Signals. Gespeichert je Zeichnung (`mol["key"]`): in einer anderen zeigten die Nummern
        auf andere Atome; kommt die frühere Zeichnung zurück, sind ihre Zuordnungen wieder da."""
        return list((g.get("atoms") or {}).get(mol["key"]) or ()) if mol else []

    def molecule(self):
        """Struktur der Verbindung aus dem Strukturzeichner, wie gezeichnet; None ohne lesbare CDXML (`unread`: warum)."""
        from elucida.core import chem
        self.unread = ""
        p = self.tab.structure_path()
        if not p or Path(p).suffix.lower() != ".cdxml":
            return None
        try:
            return chem.drawn_molecule(p)
        except Exception as ex:                            # unlesbare Zeichnung: Auswertung geht ohne Struktur
            self.unread = str(ex)
            return None

    def line(self, s):
        """SI-Zeile genau wie gedruckt (`raw_line`), offene Vorschläge und warum sie (noch) nicht in der SI steht."""
        b = NMR.own_block(s, lambda g: self.tab._nh(s, g))
        why = NMR.own_release(s)
        return dict(html=b["line"][1] if b["line"] else "", plain=b["line"][0] if b["line"] else "",
                    errs=list(b["errs"]), open=b["open"], use=bool(s.get("si_use")), released=why is None,
                    why="" if why is None else T({"nmr_own_phase": "nmrw_need_phase", "nmr_own_ref": "nmrw_need_ref"}
                                                 .get(why, "nmrw_need_use")))

    def rows(self):
        """Liste links: alle Spektren der Verbindung; `own` = hier auswertbar, die übrigen öffnen die SI-Ansicht."""
        cur = self.tab.current()
        out = []
        for s in self.tab.spectra():
            own = s.get("source") == "bruker"
            p = s.get("proc") or {}
            out.append(dict(uid=s["uid"], name=self.name(s), nucleus=NMR.sup_nuclei("/".join(s.get("nuclei") or ["?"])),
                            kind=s.get("kind") or "1D", solvent=NMR.solvent_text(s.get("solvent") or ""), own=own,
                            current=s is cur, si=bool(s.get("si_use")),
                            ready=is_plane(s) and self.tab.own2d_release(s) is None
                            or bool(p.get("phase_ok")) and p.get("ref_status") == "confirmed"))
        return out

    def state(self):
        tab = self.tab
        told, self.told = self.told, ""
        s, mol = tab.raw_current(), self.molecule()
        out = dict(rows=self.rows(), doc=None, plane=None, line=None, molecule=mol, told=told,
                   drawn=bool(tab.structure_path()), unread=self.unread, compound=tab.compound_name() or "")
        plane = is_plane(tab.current())
        if plane or s is not None and s.get("kind", "1D") == "1D":
            try:
                out.update(dict(plane=self.plane()) if plane else dict(doc=self.spectrum(mol), line=self.line(s)))
            except (OSError, ValueError) as ex:            # Rohdaten verschwunden: Grund statt Spektrum
                out["error"] = str(ex)
        return out

    def boot(self):
        """Texte und Farben; neu nach Sprach- oder Designwechsel."""
        c = STYLE.colors()
        i = 0 if get_lang() == "de" else 1
        font = QApplication.font().family()
        return dict(lang=get_lang(), dark=STYLE._mode == "dark", pages=self.tab.web_pages(),
                    texts={k: v[i] for k, v in TEXTS.items() if k.startswith(PAGE_TEXTS)},
                    colors={"--bg": c["card"], "--panel": c["window"], "--border": c["border"], "--fg": c["text"],
                            "--muted": c["text2"], "--accent": c["accent"], "--live": c["accent"],
                            "--seg": c["field"], "--seg-on": c["sel"], "--seg-edge": c["border_strong"], "--ok": c["ok"],
                            "--warn": c["note"], "--on-accent": c["on_accent"], "--font": f"'{font}', sans-serif"})

    # -- Befehle --------------------------------------------------------------------------------------------------
    def handle(self, cmd, a=None):
        """Befehl ausführen. ValueError mit Meldung bei unbekanntem Befehl, falschen Argumenten, NaN/unendlich."""
        f = getattr(self, "do_" + str(cmd), None)
        if f is None:
            raise ValueError(T("nmrw_bad_command", cmd=cmd))
        try:
            json.dumps(a, allow_nan=False)                 # JSON der Seite darf 1e999 und NaN enthalten, der Zustand nie
            args = {("from_" if k == "from" else k): v for k, v in (a or {}).items()}
            inspect.signature(f).bind(**args)
        except (TypeError, ValueError, AttributeError):
            raise ValueError(T("nmrw_bad_command", cmd=cmd)) from None
        return f(**args)

    def answer(self, cmd, raw):
        """Antwort für die Seite: JSON {v}, {b} (Bytes, base64) oder {e} (Meldung), bzw. `Later`. Wirft nie."""
        try:
            if len(raw) > 200000:
                raise ValueError("Message too large")
            out = self.handle(cmd, json.loads(raw))
            return out if isinstance(out, Later) else pack(out)
        except Exception as ex:                            # Grund auf der Seite nennen, nie still
            return failure(ex, cmd)

    def do_boot(self):
        return self.boot()

    def do_state(self):
        return self.state()

    # Zeichenfläche (Namen wie in openNMRs api.ts)
    def do_trace(self, id, start, end, columns):
        return decimate(self.doc(id)[2]["y"], start, end, columns).tobytes()

    def do_phase_trace(self, id, phase, start, end, columns):
        _s, ds, c, _ref = self.doc(id)
        z = NMR.phased(ds["spec"], *from_page(phase))      # Basislinie vom letzten Stand, wie beim Ziehen bisher
        return decimate(z.real - c["base"], start, end, columns).tobytes()

    def do_integral_curve(self, id, from_, to, samples):
        _s, ds, c, ref = self.doc(id)
        ax = ds["ax"] + ref
        i = np.flatnonzero((ax <= max(from_, to)) & (ax >= min(from_, to)))
        if not i.size:
            return b""
        run = np.cumsum(c["y"][i]) * abs(ax[1] - ax[0])
        k = np.unique(np.linspace(0, i.size - 1, max(2, min(int(samples), i.size))).astype(int))
        return np.stack([ax[i][k], run[k]], 1).astype(np.float32).tobytes()

    def do_largest_peak(self, id):
        s, _ds, c, _ref = self.doc(id)
        return self._facts(s, c)["top"]

    def do_auto_phase(self, id, current):
        """„Automatisch“ in der Phasenleiste: nur ein Vorschlag für das Ziehen, übernommen wird mit „Anwenden“."""
        from elucida.core import nmr_analysis as NA
        _s, ds, _c, _ref = self.doc(id)
        self._can_phase(ds, auto=True)
        pivot = float(current["pivot"])

        def run():
            p = NA.autophase(ds["spec"], ds["hzpt"], NA.phase_limits(ds["nucleus"]))
            return to_page(p[0], p[1], pivot)
        return Later(run)

    # Auswahl und Ansicht
    def do_select(self, uid):
        self.tab.pick_spectrum(uid)

    def do_zoomed(self, from_, to, id=None):
        if id is None or id == self._id(self.ctx()[0]["uid"]):   # nie der Ausschnitt des vorigen Spektrums
            self.tab.view_zoomed((max(from_, to), min(from_, to)))

    def do_undo(self):
        QTimer.singleShot(0, self.tab.main, self.tab.main.undo)      # ersetzt den Tab: erst nach dieser Antwort

    def do_redo(self):
        QTimer.singleShot(0, self.tab.main, self.tab.main.redo)

    def do_figure(self, page="figure"):
        def go():
            self.tab.show_front(page if page in ("si", "calc") else "figure")
            if page == "spectra":                              # Karte mit dem Schalter „In die SI“
                self.tab.show_topic("spectra")
        QTimer.singleShot(0, self.tab, go)

    def do_draw_structure(self):
        QTimer.singleShot(0, self.tab.main, lambda: self.tab.main.show_tab("compound"))

    def do_add(self, kind):
        QTimer.singleShot(0, self.tab, {"topspin": self.tab.add_topspin, "mnova": self.tab.add_mnova}[kind])

    # Verarbeitung
    @staticmethod
    def _can_phase(ds, auto=False):
        if not has_imag(ds):
            raise ValueError(T("nmr_no_1i"))
        if auto and signed(ds):
            raise ValueError(T("nmr_signed_note"))

    def do_phase(self, phase):
        s, ds, _c, _ref = self.ctx()
        self._can_phase(ds)
        pr, (p0, p1) = s["proc"], from_page(phase)
        if abs((p0 - pr["phc0"] + 180) % 360 - 180) < 1e-6 and abs(p1 - pr["phc1"]) < 1e-6:
            return self.tab.confirm_phase()                # nichts verstellt: Phase bestätigt, Signale bleiben es auch
        pr["phc0"], pr["phc1"] = p0, p1
        pr.update(phase="manual", phase_ok=True)           # von Hand gesetzt = Entscheidung des Nutzers
        NMR.mark_check(s, "phase")
        self.tab.refresh_ref(s)
        self.tab.changed()

    def do_suggest_phase(self):
        self._can_phase(self.ctx()[1], auto=True)
        self.tab.acme_phase()
        self.tab.push_web()

    def do_confirm_phase(self):
        self.tab.confirm_phase()

    def do_baseline(self, key):
        s, ds, _c, _ref = self.ctx()
        if key not in baselines(ds["nucleus"], NMR.baseline_key(s["proc"])):
            raise ValueError(T("nmrw_bad_command", cmd=key))
        self.tab.baseline_changed(key)

    def do_window(self, lb=None, si=None, reset=False):
        """LB [Hz] oder SI eines nie verarbeiteten FID ändern oder auf die Vorgabe zurück."""
        from elucida.core import nmr_defaults as ND
        mine = self.ctx()[1]["defaults"]
        if not mine or lb is not None and not 0 <= float(lb) <= ND.LB_MAX or si is not None and si not in mine["sizes"]:
            raise ValueError(T("nmrw_bad_command", cmd=f"window {lb} {si}"))
        OWN.change(self.tab, lb=None if lb is None else float(lb), si=si, reset=bool(reset))

    def do_digits(self, n):
        if n not in (-1, 0, 1, 2, 3):
            raise ValueError(T("nmrw_bad_command", cmd=f"digits {n}"))
        self.tab.digits_changed(n)

    def do_ref_scale(self, key):
        if key and key not in [k for k, _ in self.tab.nucleus_info(self.ctx()[0])["reference"]["scales"]]:
            raise ValueError(T("nmrw_bad_command", cmd=key))
        self.tab.scale_changed(key)

    def do_reference(self, from_, to):
        self.ctx()
        self.tab.reference_clicked(float(from_), float(to))

    def do_confirm_ref(self):
        self.tab.confirm_ref()

    def do_unified_ref(self):
        x, why, _xi, _sub = self.tab.unified_source(self.ctx()[0])
        if x is None:
            return self.told_now(why)
        QTimer.singleShot(0, self.tab, self.tab.unified_ref)      # Meldungsfenster nie während einer Antwort an die Seite

    # Signale
    def _pick(self, uid):
        s = self.ctx()[0]
        g = next((x for x in self.tab.ana(s)["signals"] if x["uid"] == uid), None)
        if g is None:
            raise ValueError(T("nmrw_gone"))
        self.tab._sel_uid = uid
        return s, g

    def _can_integrate(self):
        if signed(self.ctx()[1]):
            raise ValueError(T("nmr_signed_note"))

    def do_suggest(self, kind):
        if kind == "multiplets":
            self._can_integrate()
            why = self.tab.nucleus_info(self.ctx()[0])["suggest"]["multiplets"]
            if why:
                raise ValueError(why)
        {"multiplets": self.tab.suggest_multiplets, "peaks": self.tab.suggest_peaks}[kind]()

    def do_range(self, tool, from_, to, threshold):
        lo, hi = sorted((float(from_), float(to)))
        s, _ds, _c, ref = self.ctx()
        if tool == "multiplet":
            self.tab.multiplet_requested(lo, hi, float(threshold))
        elif tool == "peaks":
            self.tab.peak_pick_requested(lo, hi, float(threshold))
        elif tool != "integral":
            raise ValueError(T("nmrw_bad_command", cmd=tool))
        else:
            self._can_integrate()
            a = self.tab.ana(s)
            a["integrals"] = NMR.plain_data(sorted(a["integrals"] + [dict(lo=lo - ref, hi=hi - ref)], key=lambda i: -i["hi"]))
            self.tab.changed()

    def do_peak(self, ppm, exact, radius):
        """Einzelner Peak: höchster Punkt in ±radius Punkten, mit gedrückter Umschalttaste genau die Stelle."""
        s, ds, c, ref = self.ctx()
        ax, x = ds["ax"], float(ppm) - ref
        if not exact:
            k = int(np.clip(round((x - ax[0]) / (ax[1] - ax[0])), 0, ax.size - 1))
            a, b = max(0, k - int(radius)), min(ax.size, k + int(radius) + 1)
            x = float(ax[a + int(c["y"][a:b].argmax())])
        old = [dict(x=p["x"] + ref) for p in self.tab.ana(s)["peaks"]]
        if not any(abs(p["x"] - ref - x) < abs(ax[1] - ax[0]) for p in old):
            self.tab.view_peaks_changed(old + [dict(x=x + ref)])

    def _items(self, kind, s, ref):
        a = self.tab.ana(s)
        if kind == "peak":
            return [dict(x=p["x"] + ref) for p in a["peaks"]]
        return [dict(lo=g["lo"] + ref, hi=g["hi"] + ref, uid=g.get("uid")) for g in
                a["signals" if kind == "multiplet" else "integrals"]]

    def do_move(self, kind, index, from_, to):
        """Grenze gezogen. Signal: wieder ein Vorschlag (`view_multiplets_changed`); Integral eines Signals: eigener
        Integralbereich, das bestätigte Signal steht auf „prüfen“, weil sich seine Kernzahl ändern kann."""
        s, _ds, _c, ref = self.ctx()
        lo, hi = sorted((float(from_), float(to)))
        n = len(self.tab.ana(s)["signals"])
        if kind == "integral" and pick(index, n + len(self.tab.ana(s)["integrals"])) < n:
            g = self.tab.ana(s)["signals"][index]
            g["int"] = [lo - ref, hi - ref]
            if g.get("confirmed"):
                g.update(confirmed=False, check=[x for x in g.get("check") or () if x != "norm"] + ["norm"])
            return self.tab.changed()
        if kind == "integral":
            index -= n
        items = self._items(kind, s, ref)
        if kind == "peak":                                 # ein Peak hat keine Grenzen
            raise ValueError(T("nmrw_bad_command", cmd=kind))
        items[pick(index, len(items))].update(lo=lo, hi=hi)
        self._changed_by(kind)(items)

    def do_remove(self, kind, index):
        s, _ds, _c, ref = self.ctx()
        n = len(self.tab.ana(s)["signals"])
        if kind == "integral" and pick(index, n + len(self.tab.ana(s)["integrals"])) < n:
            return self.told_now(T("nmrw_int_of_signal"))  # das Integral eines Signals gehört zu ihm
        items = self._items(kind, s, ref)
        items.pop(pick(index - n if kind == "integral" else index, len(items)))
        self._changed_by(kind)(items)

    def told_now(self, text):
        self.told = text
        self.tab.push_web()

    def _changed_by(self, kind):
        return {"multiplet": self.tab.view_multiplets_changed, "integral": self.tab.view_integrals_changed,
                "peak": self.tab.view_peaks_changed}[kind]

    def do_clear(self, kind):
        self.ctx()
        self._changed_by(kind)([])

    def do_fit(self, uid, kind, js):
        self._pick(uid)
        self.tab.ed_cls.setText(str(kind))
        self.tab.ed_j.setText(str(js))
        why = self.tab.fit_selected()
        if why:
            self.told_now(why)

    def do_confirm(self, uid):
        self._pick(uid)
        self.tab.confirm_signal()

    def do_take_j(self, uid):
        self._pick(uid)
        self.tab.take_j()

    def do_drop_j(self, uid):
        self._pick(uid)
        self.tab.drop_j()
        if self.tab.selected_signal()[1].get("unmeasured"):       # ohne dieses J passt nichts: Grund nennen
            self.told_now(self.tab.lbl_ana.text())

    def do_nuclei(self, uid, n):
        _s, g = self._pick(uid)
        n = None if n is None or n == 0 else float(whole(n, 1))
        if g.get("nH") != n:
            g["nH"] = n
            self.tab.changed()

    def do_assign(self, uid, text):
        _s, g = self._pick(uid)
        text = str(text or "").strip()
        if (g.get("assign") or "") != text:
            g["assign"] = text
            self.tab.changed()

    def do_atoms(self, uid, atoms):
        """Atome der Zeichnung an ein Signal; ein H gehört nur zu einem Signal. Erneut dieselben: wieder lösen."""
        s, g = self._pick(uid)
        mol = self.molecule()
        if mol is None:
            return
        new = {pick(i, len(mol["atoms"])) for i in atoms}
        if not new:
            return
        off = new <= set(self._atoms(g, mol))
        for x in self.tab.ana(s)["signals"]:
            left = set(self._atoms(x, mol)) - new
            x["atoms"] = {**(x.get("atoms") or {}), mol["key"]: sorted(left if off or x is not g else left | new)}
            if not x["atoms"][mol["key"]]:
                del x["atoms"][mol["key"]]
            if not x["atoms"]:
                del x["atoms"]
        self.tab.changed()

    def do_scale(self, index, n):
        """Maßstab: dieses Integral (Signal oder eigener Bereich) hat n Kerne."""
        s = self.ctx()[0]
        self._can_integrate()
        a = self.tab.ana(s)
        k = len(a["signals"])
        n, index = whole(n, 1), pick(index, k + len(a["integrals"]))
        rng = self.tab.int_range(a["signals"][index]) if index < k else tuple(a["integrals"][index - k][x] for x in ("lo", "hi"))
        self.tab.set_norm(rng, float(n))

    def do_confirm_peaks(self):
        self.tab.confirm_peaks()

    # SI
    def do_use(self, on):
        self._own()
        self.tab.si_use_toggled(bool(on))

    def do_copy(self):
        s = self.ctx()[0]
        ln = self.line(s)
        why = "nmrw_need_phase" if not s["proc"].get("phase_ok") else "nmrw_need_ref" \
            if s["proc"].get("ref_status") != "confirmed" else "nmrw_line_empty" if not ln["plain"] else None
        if why:                                            # δ ohne bestätigte Phase und Referenz nie aus dem Haus geben
            return self.told_now(T(why))
        from PySide6.QtCore import QMimeData
        m = QMimeData()
        m.setText(ln["plain"])
        m.setHtml(ln["html"])
        QApplication.clipboard().setMimeData(m)
        self.told_now(T("nmrw_copied"))


class Later:
    """Antwort, die in einem Thread entsteht; die Brücke liefert sie nach."""
    def __init__(self, run):
        self.run = run


def pack(value):
    return json.dumps({"b": base64.b64encode(value).decode()} if isinstance(value, bytes) else {"v": value}, allow_nan=False)


def failure(ex, cmd):
    """Fehler -> {e}: Meldungen (ValueError, OSError) wörtlich, alles andere mit dem Befehl davor."""
    return json.dumps({"e": str(ex) if isinstance(ex, (ValueError, OSError)) and str(ex)
                       else f"{T('nmrw_bad_command', cmd=cmd)} ({type(ex).__name__}: {ex})"})


class Bridge(QObject):
    state = Signal(str)
    boot = Signal(str)
    reply = Signal(int, str)

    def __init__(self, page):
        super().__init__(page)
        self.page = page

    @Slot(int, str, str, result=str)
    def call(self, job, cmd, raw):
        """-> JSON {v} oder {b} (Bytes, base64) oder {e} (Meldung); „“ = Antwort folgt über `reply`."""
        tab = self.page.tab
        if tab is None or not isValid(tab):
            return json.dumps({"e": ""})
        out = tab.api.answer(cmd, raw)
        if not isinstance(out, Later):
            return out

        def run():
            try:
                res = pack(out.run())
            except Exception as ex:
                res = failure(ex, cmd)
            try:
                self.reply.emit(job, res)
            except RuntimeError:                           # Fenster inzwischen zu
                pass
        threading.Thread(target=run, daemon=True).start()
        return ""


_SERVER = None


def _url():
    global _SERVER
    from elucida.app import drawing_editor as DE
    if not (ASSETS / "embedded.html").is_file():
        raise RuntimeError(T("nmrw_build_missing"))
    if _SERVER is None:
        _SERVER = DE._AssetServer(("127.0.0.1", 0), functools.partial(DE._Assets, directory=str(ASSETS)))
        threading.Thread(target=_SERVER.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{_SERVER.server_port}/embedded.html"


class WebPage(QWidget):
    """Webfenster der Auswertung. Eines je Hauptfenster: es zieht beim Ersetzen des Tabs (Rückgängig) um, statt neu zu
    laden, sonst gingen Zoom und Werkzeug verloren. Die WebEngine beginnt erst mit dem ersten Zeigen (`view`, `page`): sie lässt Qt
    das Fenster neu anlegen, und wer nur MNova-Bilder hat, braucht sie nie. Ob sie da ist, prüft schon der Aufbau."""

    def __init__(self):
        super().__init__()
        self.tab, self.ready, self._boot = None, False, None
        self._view = self._page = None
        QVBoxLayout(self).setContentsMargins(0, 0, 0, 0)
        from PySide6.QtWebChannel import QWebChannel              # noqa: F401 – ImportError: bisherige Ansicht
        from PySide6.QtWebEngineCore import QWebEngineProfile     # noqa: F401
        from PySide6.QtWebEngineWidgets import QWebEngineView     # noqa: F401
        _url()
        res = QFile(":/qtwebchannel/qwebchannel.js")
        if not res.open(QIODevice.ReadOnly):
            raise RuntimeError("Qt WebChannel script is missing")
        self._script = bytes(res.readAll()).decode()

    def showEvent(self, ev):
        super().showEvent(ev)
        if self._view is None:
            QTimer.singleShot(0, self, lambda: self.isVisible() and self.view)      # nicht mitten im Zeigen

    @property
    def view(self):
        if self._view is None:
            self._make()
        return self._view

    @property
    def page(self):
        if self._page is None:
            self._make()
        return self._page

    def _make(self):
        from elucida.app import drawing_editor as DE
        from PySide6.QtWebChannel import QWebChannel
        from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineScript
        from PySide6.QtWebEngineWidgets import QWebEngineView
        port = QUrl(_url()).port()
        LocalOnly, Page = DE._web_classes()
        self.profile = QWebEngineProfile(self)
        self.interceptor = LocalOnly(port, self.profile)
        self.profile.setUrlRequestInterceptor(self.interceptor)
        self._view = QWebEngineView(self)
        self.view.setFocusPolicy(Qt.StrongFocus)
        self.view.setContextMenuPolicy(Qt.NoContextMenu)
        self._page = Page(port, self.profile, self.view)
        self.view.setPage(self.page)
        self.profile.setParent(self.view)                  # Kinder sterben in Reihenfolge: Seite vor ihrem Profil
        self.bridge = Bridge(self)
        self.channel = QWebChannel(self.page)
        self.channel.registerObject("elucida", self.bridge)
        self.page.setWebChannel(self.channel)
        script = QWebEngineScript()
        script.setName("Elucida WebChannel")
        script.setInjectionPoint(QWebEngineScript.DocumentCreation)
        script.setWorldId(QWebEngineScript.MainWorld)
        script.setSourceCode(self._script)
        self.page.scripts().insert(script)
        app = QApplication.instance()                      # Tasten Z, I, J, K … gehen an die Seite, nicht an Menüs
        scope = getattr(app, "_drawing_shortcut_scope", None)
        if scope is None:
            scope = app._drawing_shortcut_scope = DE.DrawingShortcutScope(app)
        scope.register(self.view)
        self.layout().addWidget(self.view)
        self.page.setBackgroundColor(STYLE.colors()["card"])
        self.page.loadFinished.connect(lambda ok: setattr(self, "ready", bool(ok)))
        self.start()

    def start(self):
        """Seite (neu) laden; der Zustand folgt, sobald sie danach fragt."""
        self._boot = None
        if self._view is not None:
            self._view.setUrl(QUrl(_url()))

    def push(self):
        if self._page is None or self.tab is None or not isValid(self.tab):      # ohne Seite: sie fragt selbst, sobald sie steht
            return
        boot = json.dumps(self.tab.api.boot())
        if boot != self._boot:                             # Sprache oder Design gewechselt
            self._boot = boot
            self.page.setBackgroundColor(STYLE.colors()["card"])
            self.bridge.boot.emit(boot)
        self.bridge.state.emit(json.dumps(self.tab.api.state()))


class NMRWebTab(NMR.NMRTab):
    """NMR-Tab mit der Auswertung in der openNMR-Oberfläche; Abbildung, Vergleich und SI bleiben auf der zweiten Ansicht
    („Abbildung und SI“). Eigene Spektren öffnen die Auswertung, alles andere die zweite Ansicht."""

    def __init__(self, main, state):
        self.api, self.web = None, None
        super().__init__(main, state)
        self.api = Api(self)
        self._push = QTimer(self, singleShot=True, interval=0)
        self._push.timeout.connect(self._push_now)
        lay, self.old = self.layout(), QWidget()             # bisherige Ansicht, darüber der Weg zurück zur Auswertung
        rows = QVBoxLayout(self.old)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(0)
        self.btn_web = QPushButton("← " + T("nmrw_back"), objectName="ghost")
        self.btn_web.clicked.connect(lambda: self.show_front("web"))
        rows.addWidget(self.btn_web, 0, Qt.AlignLeft)
        full = [STYLE.item_at(lay, i).widget() for i in range(lay.count())]
        lay.addWidget(self.old, 1)                         # leer an seinen Platz: jedes Umhängen gestaltet den ganzen Inhalt neu
        for x in full:
            rows.addWidget(x, 1)
        web = main.__dict__.get("_nmr_web")
        if web is None or not isValid(web):
            try:
                web = main.__dict__["_nmr_web"] = WebPage()
            except (ImportError, RuntimeError, OSError) as ex:   # ohne WebEngine bleibt die bisherige Ansicht
                web = None
                main.log_signal.emit(f"  NMR: {type(ex).__name__}: {ex}")
                why = QLabel("⚠ " + (T("nmrw_no_web") if isinstance(ex, ImportError) else str(ex)), wordWrap=True)
                why.setStyleSheet(STYLE.NOTE_CSS)
                why.setContentsMargins(PAGE_INSET[0], 0, PAGE_INSET[2], 10)
                self.layout().addWidget(why)
        elif not web.ready:                                    # Tab ersetzt, während sie lud: deren Signale waren still, der
            web.start()                                        # Kontakt zur App kam nie zustande
        self.web = web
        if web is not None:
            web.tab = self
            for c in (web, *web.findChildren(QObject)):    # `replace_tab` stellt das Feld mit Fokus still, es gehört hier
                c.blockSignals(False)                      # aber zum weiter benutzten Webfenster
        self.front = QWidget()                             # Seite und darunter die Fußleiste wie in allen Tabs
        col = QVBoxLayout(self.front)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        if web is not None:
            col.addWidget(web, 1)
            web.show()                                     # `deleteLater` hat es verborgen aufgehoben
        self.btn_export_web = QPushButton(self.btn_export.text())
        STYLE.set_accent(self.btn_export_web, False, "export")
        self.btn_export_web.setProperty("exportButton", self.btn_export.property("exportButton"))   # `side_bar`: Knopf steht oben
        self.btn_export_web.clicked.connect(self.btn_export.click)
        col.addWidget(side_bar(self.btn_export_web, stretch_at=0))
        lay.addWidget(self.front, 1)
        self.show_front()

    def mine(self):
        """Gehört das gemeinsame Webfenster noch diesem Tab? Ein ersetzter Tab (verspäteter Zeitgeber) rührt es nicht an."""
        return self.web is not None and isValid(self.web) and self.web.tab is self

    def deleteLater(self):
        """`replace_tab` ohne Nachfolger (andere Verbindung, Designwechsel: Platzhalter) nähme das Webfenster mit und hat
        dessen Signale schon abgeschaltet: verborgen am Hauptfenster aufheben, bis der Tab wieder gebaut wird."""
        if self.mine():
            self.web.tab = None
            self.web.hide()
            self.web.setParent(self.main)
        super().deleteLater()

    # -- Welche Ansicht vorn ist (je Fenster gemerkt, nie im Zustand) ---------------------------------------------
    def workable(self):
        """Eigenes Spektrum gewählt (1D mit Verarbeitung oder 2D)?"""
        s = self.raw_current()
        return is_plane(self.current()) or s is not None and s.get("kind", "1D") == "1D"

    def web_pages(self):
        """Umschalter oben rechts in der Seite: [[Befehl, Text]], der erste ist die Auswertung; leer: der Knopf zur Abbildung."""
        return []

    def web_on(self):
        return self.mine() and self.workable() and self.main.__dict__.get("_nmr_front", "web") == "web"

    def show_front(self, front=None):
        if front:
            self.main.__dict__["_nmr_front"] = front
        on = self.web_on()
        self.front.setVisible(on)
        self.old.setVisible(not on)
        self._way_back()
        if on:
            self.push_web()
        else:
            super().update_preview()

    def _way_back(self):
        self.btn_web.setVisible(self.mine() and self.workable())   # zurück nur, wo es etwas auszuwerten gibt

    def pick_spectrum(self, uid):
        """Spektrum aus der Liste der Seite. MNova-Bilder öffnen die zweite Ansicht."""
        s = next((x for x in self.st["spectra"] if x["uid"] == uid), None)
        if s is None or self.st.get("current") == uid:
            return
        self.st["current"], self._sel_uid = uid, None
        self.sync_widgets()
        self.show_front()

    def push_web(self):
        if self.api is not None:
            self._push.start()

    def _push_now(self):
        if self.web_on():
            self.web.push()

    def update_preview(self, xy=None):
        if self.api is None:                               # noch im Aufbau: `show_front` zeichnet
            return
        if self.web is not None and not self.mine():       # schon ersetzt
            return
        on = self.web_on()
        if self.front.isVisibleTo(self) != on:
            return self.show_front()
        self._way_back()
        return self.push_web() if on else super().update_preview(xy)

    def focus_view(self):
        if self.web_on() and self.isVisible():
            self.web.view.setFocus(Qt.OtherFocusReason)
            return True
        return super().focus_view()

    def changeEvent(self, ev):
        super().changeEvent(ev)
        if ev.type() == QEvent.PaletteChange:
            self.push_web()
