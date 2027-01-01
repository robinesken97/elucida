"""
elucida/tabs/nmr_compare.py - NMR-Vergleiche (Einzeln · Überlagert · Gestapelt) eigener 1D-Spektren, Achsenbereich aus
der SI-Zeile und eine NMR-Vorhersage als zusätzliche Spur (nur Ansicht).

Ein Vergleich je Kern: die angehakten eigenen 1D-Spektren (`st["cmp"]["members"]`, uids) desselben Kerns und
Lösungsmittels; die Temperatur darf je Spur abweichen. In die SI kommt jede Gruppe mit mindestens zwei Spuren, wenn der
Modus nicht „Einzeln“ ist und jede Spur Phase und Referenz bestätigt hat. Die Vorhersage steht nie im Zustand, in einer
Abbildung, der SI, Word, PPTX, dem Datenpaket oder der Zwischenablage: nur `NMRView` am Bildschirm zeichnet sie.
Für den Stapel über mehrere Verbindungen (Projekt, `app/nmr_stack.py`) rechnet `spectrum_curve` ohne Tab dieselbe Kurve.
"""
from __future__ import annotations

import hashlib
import html as _h
import json
import math
import re
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, QTimer, Signal

from elucida.app.i18n import T

MODES = ("single", "overlay", "stack")
DEFAULT = dict(mode="single", members=[], offset=100, caption="", heading="NMR Comparisons", labels={})
COLORS = ("#1f5fa8", "#2e7d32", "#6a3d9a", "#b15928", "#008b8b", "#7f7f00")   # weitere Spuren (erste = Spektrumfarbe)
PRED_COLOR = "#d06d00"                     # Vorhersage: eigener Farbton (Magenta glich im dunklen Canvas der aktiven Spur)
PRED_H = 0.6                               # Höhe der Vorhersage-Spur relativ zu einer gemessenen Spur
PRED_NUCLEI = ("1H", "13C")                # Kerne der Vorhersage (Lagen ohne Kopplung)
NOTICE = ("Contains information from nmrshiftdb2 (www.nmrshiftdb.org), which is made available here under the "
          "nmrshiftdb2 Database License.")  # Quellenangabe der Daten, wörtlich
AUTO = {"1H": (0.0, 9.0, 0.5, 1.0), "13C": (0.0, 200.0, 5.0, 10.0)}   # Vorgabe von, bis, Rand, Raster [ppm]
_SUB = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def state(st):
    """Zustand des Vergleichs im Tab-Zustand (Vorgaben ergänzt; nur uids, keine Pfade)."""
    c = st.setdefault("cmp", {})
    for k, v in DEFAULT.items():
        c.setdefault(k, type(v)() if isinstance(v, (list, dict)) else v)
    return c


# -- Bereich der Achse aus der SI-Zeile ------------------------------------------------------------------------------
def signal_spans(blocks, nuc):
    """Signale der SI-Zeile eines Kerns -> [(lo, hi, Text)] (Multiplettbereich oder einzelne Lage)."""
    from elucida.app.comparison import _shift_range
    out = []
    for b in blocks:
        if b.get("nucleus") != nuc:
            continue
        for s in b.get("signals") or ():
            r = _shift_range(str(s.get("shift") or ""))
            if r is not None:
                out.append((r[0], r[1], str(s["shift"])))
    return out


def auto_xlim(nuc, spans, data=None):
    """„auto“: ¹H 9…0, ¹³C 200…0 ppm, erweitert, bis jedes Signal der SI-Zeile mit Rand (¹H 0.5, ¹³C 5 ppm) innen liegt,
    auf ganze Raster (¹H 1, ¹³C 10 ppm) gerundet; andere Kerne das ganze Spektrum. data = (min, max) der Achse begrenzt.
    -> (links, rechts) absteigend wie die Achse."""
    if nuc not in AUTO:
        return (data[1], data[0]) if data else None
    lo, hi, pad, grid = AUTO[nuc]
    if spans:
        lo = min(lo, math.floor((min(s[0] for s in spans) - pad) / grid) * grid)
        hi = max(hi, math.ceil((max(s[1] for s in spans) + pad) / grid) * grid)
    if data:
        lo, hi = max(lo, data[0]), min(hi, data[1])
    return (float(hi), float(lo))


def outside(spans, rng):
    """Signale der SI-Zeile außerhalb des Bereichs (min, max) -> Texte der Lagen."""
    if rng is None:
        return []
    a, b = min(rng), max(rng)
    return [t for lo, hi, t in spans if lo < a - 1e-9 or hi > b + 1e-9]


# -- Gruppen, Freigabe, Unterschrift -----------------------------------------------------------------------------------
def own_1d(s):
    return s.get("source") == "bruker" and bool(s.get("proc")) and s.get("kind", "1D") == "1D"


def nucleus(s):
    return (s.get("nuclei") or [""])[0]


def solvent_key(s):
    return re.sub(r"[\s\-]", "", (s.get("solvent") or "").translate(_SUB)).lower()


def groups(spectra, cmp_):
    """Angehakte eigene 1D-Spektren je Kern (Reihenfolge der Liste) -> {Kern: [Spektren]}."""
    on = set(cmp_.get("members") or ())
    out = {}
    for s in spectra:
        if s["uid"] in on and own_1d(s):
            out.setdefault(nucleus(s), []).append(s)
    return out


def refusal(specs):
    """Warum eine Gruppe keine Vergleichsabbildung ergibt -> i18n-Schlüssel oder None."""
    if len(specs) < 2:
        return "nmr_cmp_few"
    if len({solvent_key(s) for s in specs}) > 1:
        return "nmr_cmp_solvent"
    if any(not (s.get("proc") or {}).get("phase_ok") or (s.get("proc") or {}).get("ref_status") != "confirmed"
           for s in specs):
        return "nmr_cmp_unconfirmed"
    return None


def same_nucleus(spectra, s):
    """Eigene 1D-Spektren vom Kern des Spektrums s: nur sie können mit ihm in einem Bild stehen."""
    return [x for x in spectra if own_1d(x) and nucleus(x) == nucleus(s)] if s is not None and own_1d(s) else []


def label_of(s, specs, cmp_):
    """Beschriftung einer Spur im Bild: eigener Text, sonst die Temperatur (wenn sie sich unterscheidet), sonst der
    Dateiname."""
    own = (cmp_.get("labels") or {}).get(s["uid"])
    if own:
        return own
    temps = {round(float(x.get("temp") or 298)) for x in specs}
    if len(temps) > 1:
        return f"{round(float(s.get('temp') or 298))} K"
    return Path(s.get("file") or s.get("bruker") or "").stem or s["uid"][:6]


def caption_head(specs, blocks):
    """Fester Teil der Unterschrift: „¹H NMR (500 MHz, CDCl₃, 193–298 K)“ als HTML (Temperatur als Bereich)."""
    from elucida.tabs import nmr as NMR
    from elucida.tabs import xray as XRAY
    nuc = nucleus(specs[0])
    freqs = [f for f in dict.fromkeys(NMR.spectrum_freqs(s, blocks).get(nuc) or "" for s in specs) if f]
    solv = next((s.get("solvent") for s in specs if s.get("solvent")), "")
    temps = sorted({round(float(s.get("temp") or 298)) for s in specs})
    tt = f"{temps[0]} K" if len(temps) == 1 else f"{temps[0]}–{temps[-1]} K"
    cond = ", ".join(x for x in ("/".join(freqs) + " MHz" if freqs else "", NMR.solvent_markup(solv), tt) if x)
    return f"{XRAY.to_html(NMR.nuc_markup(nuc) + ' NMR')} ({XRAY.to_html(cond)})"


def caption_html(specs, blocks, name, cmp_):
    """„¹H NMR (500 MHz, CDCl₃, 193–298 K) of <b>X</b>. Freier Satz.“"""
    from elucida.si import lines as SI
    free = (cmp_.get("caption") or "").strip()
    free = " " + SI.chem_html(free if free.endswith((".", "!", "?")) else free + ".") if free else ""
    return f"{caption_head(specs, blocks)} of <b>{_h.escape(name)}</b>.{free}"


# -- Projekt: Spektren mehrerer Verbindungen ohne ihren Tab (app/nmr_stack.py) -------------------------------------------
KEEP = ("uid", "file", "nuclei", "kind", "temp", "temp_ok", "bruker", "procno", "params", "freqs", "solvent", "source", "proc", "si_use",
        "dec_head")                        # was Kurve, Beschriftung, Unterschrift und Methodentext brauchen


def entries(nmr, cdir):
    """1D-Spektren einer Verbindung aus ihrer Projektdatei (`state["nmr"]`) in der Reihenfolge der SI, Pfade aufgelöst;
    öffnet keine Messdatei."""
    if not isinstance(nmr, dict) or not nmr.get("spectra"):
        return []
    from elucida.tabs import nmr as NMR
    out = []
    for s in NMR.ordered(nmr):
        if s.get("kind", "1D") != "1D":
            continue
        d = {k: s[k] for k in KEEP if k in s}
        for k in ("file", "bruker"):
            if d.get(k) and not Path(d[k]).is_absolute():
                d[k] = str((Path(cdir) / d[k]).resolve())
        out.append(d)
    return out


def why_not(s):
    """Warum ein Spektrum nicht im Stapel stehen kann -> None, „open“ (Phase oder Referenz nicht bestätigt), „raw“ (FID da,
    im Tab aber nicht als Quelle gewählt) oder „image“ (nur ein MNova-Bild, keine Messpunkte)."""
    if own_1d(s):
        pr = s["proc"]
        return None if pr.get("phase_ok") and pr.get("ref_status") == "confirmed" else "open"
    return "raw" if s.get("bruker") else "image"


def spectrum_curve(s, cache):
    """Kurve eines eigenen 1D-Spektrums, wie der NMR-Tab sie rechnet (Phase, Basislinie und Referenz des Zustands) ->
    dict(x = δ, y, sigma, lines = [(δ, Höhe)], solvent = [(lo, hi)], item = `nmr.proc_item`). Je Experiment ein Stand in `cache`."""
    from elucida.core import nmr_analysis as NA
    from elucida.tabs import nmr as NMR
    ds, pr = NMR.raw_cached(s, cache), s["proc"]
    slot, key = ("nmrstack", s["bruker"], s.get("procno")), json.dumps([pr, s.get("solvent")], sort_keys=True, default=str)
    c = cache.get(slot)
    if c is None or c["ds"] is not ds or c["key"] != key:
        r, ref = NMR.real_spectrum(ds, pr), pr.get("ref") or 0.0
        out = NMR.solvent_ranges(s, ds)
        lines = NA.line_list(r["y"], ds["ax"], ds["sf"], r["sigma"], out, ds["aq"])
        c = cache[slot] = dict(ds=ds, key=key, x=np.asarray(ds["ax"], float) + ref, y=r["y"], sigma=r["sigma"],
                               lines=[(p[0] + ref, p[1]) for p in lines], solvent=[(a + ref, b + ref) for a, b in out],
                               item=NMR.proc_item(s, ds, r))
    return c


def stack_xlim(nuc, curves):
    """Gemeinsamer Bereich mehrerer Spektren -> (links, rechts), fallend: ¹H und ¹³C die übliche Achse, erweitert um jede Linie
    ab `RANGE_MIN` der höchsten ihres Spektrums; andere Kerne die Linien selbst."""
    from elucida.core import nmr_nuclei as NN
    ends = [(float(c["x"].min()), float(c["x"].max())) for c in curves]
    if nuc in AUTO:
        spans = [(p, p) for c in curves for p, h in c["lines"] if h >= NN.RANGE_MIN * max(q for _p, q in c["lines"])]
        return auto_xlim(nuc, spans, (min(a for a, _ in ends), max(b for _, b in ends)))
    got = [NN.first_range(e, c["lines"]) for e, c in zip(ends, curves)]
    return max(a for a, _ in got), min(b for _, b in got)


def within(x, parts):
    """Welche Punkte liegen in einem der Bereiche?"""
    at = np.zeros(len(x), bool)
    for p in parts:
        at |= (x >= min(p)) & (x <= max(p))
    return at


def break_at(part, positions):
    """Wo eine Unterbrechung am meisten Platz spart: das breiteste Stück ohne Signal zwischen zwei Signalen von `part`, an beiden
    Enden mit etwas Grundlinie; ohne zwei Signale das mittlere Drittel -> (lo, hi)."""
    lo, hi = sorted(part)
    at = sorted(p for p in positions if lo <= p <= hi)
    a, b = max(zip(at, at[1:]), key=lambda q: q[1] - q[0], default=(lo, hi))
    if len(at) < 2 or b - a < 0.05 * (hi - lo):
        return lo + (hi - lo) / 3, hi - (hi - lo) / 3
    return a + 0.15 * (b - a), b - 0.15 * (b - a)


def height(c, parts, skip=()):
    """Höchster Betrag der Kurve `c` (`spectrum_curve`) in den Bereichen `parts` ohne die Bereiche `skip`; None, wenn dort nichts über
    dem Rauschen liegt (`nmr_analysis.LINE_NSIG` · σ)."""
    from elucida.core import nmr_analysis as NA
    at = within(c["x"], parts)
    for a, b in skip:
        at &= (c["x"] < a) | (c["x"] > b)
    h = float(np.abs(c["y"][at]).max()) if at.any() else 0.0
    return h if h > NA.LINE_NSIG * c["sigma"] else None


def thin(x, y, lim, n=3000):
    """Anzeige großer Spektren: Punkte im Bereich `lim`, je Abschnitt der tiefste und der höchste (kein Signal geht verloren).
    Nur für den Bildschirm; Export und SI zeichnen alle Punkte."""
    at = np.flatnonzero((x >= min(lim)) & (x <= max(lim)))
    if len(at) <= 2 * n:
        return x[at], y[at]
    k = len(at) // n
    cut = at[:len(at) // k * k].reshape(-1, k)
    rows = np.arange(len(cut))
    keep = np.unique(np.concatenate([cut[rows, y[cut].argmin(1)], cut[rows, y[cut].argmax(1)], at[[0, -1]], at[len(cut) * k:]]))
    return x[keep], y[keep]


# -- Vorhersage --------------------------------------------------------------------------------------------------------
def pred_solvent(solvent):
    """Lösungsmittel der Vorhersage, wenn es das gemessene ist, sonst None (Hinweis: Werte gelten für CDCl₃)."""
    return "CDCl₃" if re.sub(r"[\s\-]", "", (solvent or "").translate(_SUB)).lower() == "cdcl3" else None


def table_version():
    """Version der Vorhersagedaten = Stand des gebauten Zeichners."""
    import elucida
    p = Path(elucida.ROOT) / "assets" / "reshiki" / "BUILD"
    return p.read_text(encoding="utf-8") if p.is_file() else ""


def lorentz(lines, lo, hi):
    """Linienform h·w²/((x−δ)²+w²) auf eigenem Raster mit jeder Linienmitte und ihren Flanken (das Messraster träfe
    schmale ¹³C-Linien in zufälliger Höhe) -> (x absteigend, y)."""
    xs = [np.linspace(lo, hi, 40000)]
    for l_ in lines:
        xs.append(l_["ppm"] + l_["w"] * np.concatenate([np.linspace(-40, 40, 161), [0.0]]))
    x = np.unique(np.concatenate(xs))
    y = np.zeros_like(x)
    for l_ in lines:
        y += l_["h"] * l_["w"] ** 2 / ((x - l_["ppm"]) ** 2 + l_["w"] ** 2)
    return x[::-1], y[::-1]


class Predictor(QObject):
    """Vorhersage über einen verborgenen Zeichner ohne Zeichenfläche: Struktur laden, `window.elucida.predict` starten; die Antwort
    kommt über die Brücke (`Bridge.call` „prediction“ -> `DrawingEditor.predicted`). Zwischenspeicher je Graph der
    Struktur + Kern + Lösungsmittel + Entkopplung + MHz + Tabellenversion; (Datei, Stand) -> Graph merkt sich, welcher
    Graph zu einer Datei gehört, damit ein zweiter Klick ohne Zeichner antwortet."""
    done = Signal(object, object)                       # Anfrage, Ergebnis (dict) oder Fehlertext

    def __init__(self, parent=None, store=None):
        super().__init__(parent)
        store = {} if store is None else store             # Zwischenspeicher überlebt den Neuaufbau des Tabs (Fenster)
        self.cache, self.graphs = store.setdefault("cache", {}), store.setdefault("graphs", {})
        self.editor, self.pending, self._token, self._parent = None, {}, 0, parent

    @staticmethod
    def key_of(graph, req):
        g = hashlib.sha1(json.dumps(graph, sort_keys=True).encode()).hexdigest()
        return (g, req["nucleus"], req["solvent"] or "", bool(req["decouple"]), int(req["mhz"]), table_version())

    def cached(self, req):
        p = Path(req["structure"])
        try:
            g = self.graphs.get((str(p), p.stat().st_mtime_ns))
        except OSError:
            return None
        return self.cache.get((g,) + self.key_of(None, req)[1:]) if g else None

    def request(self, req):
        """req: dict(structure, nucleus, solvent, decouple, mhz). Antwort über `done` (auch sofort aus dem Speicher)."""
        hit = self.cached(req)
        if hit is not None:
            return QTimer.singleShot(0, self, lambda: self.done.emit(req, hit))
        from elucida.app.drawing_editor import DrawingEditor
        if self.editor is None:
            self.editor = DrawingEditor(self._parent, scheme_actions=False, convert=True)   # nie gezeigt, stirbt mit dem Tab
            self.editor.hide()
            self.editor.resize(900, 600)
            self.editor.predicted.connect(self._answer)
        self._token += 1
        self.pending[self._token] = req
        self._start(self._token, 0)

    def _start(self, token, tries):
        ed, req = self.editor, self.pending.get(token)
        if ed is None or req is None:
            return
        if not ed.ready or ed.path is None or ed.path != Path(req["structure"]).resolve():
            if tries == 0:                                  # nicht bereit: der Zeichner öffnet sie, sobald er es ist
                ed.open_path(req["structure"])
            if tries > 600:                                 # 60 s ohne Zeichner
                self.pending.pop(token, None)
                return self.done.emit(req, T("nmr_pred_failed", e=T("draw_load_error")))
            return QTimer.singleShot(100, self, lambda: self._start(token, tries + 1))
        args = ", ".join(json.dumps(v) for v in (token, req["nucleus"], int(req["mhz"])))
        ed.page.runJavaScript(f"window.elucida.predict({args})")

    def _answer(self, data):
        req = self.pending.pop(int(data.get("token") or 0), None)
        if req is None:
            return
        if data.get("error") or not isinstance(data.get("value"), dict):
            return self.done.emit(req, T("nmr_pred_failed", e=data.get("error") or "?"))
        v = data["value"]
        try:
            p = Path(req["structure"])
            g = self.key_of(v.get("graph"), req)
            self.graphs[(str(p), p.stat().st_mtime_ns)] = g[0]
            self.cache[g] = v
        except OSError:
            pass
        self.done.emit(req, v)

    def close(self):
        if self.editor is not None:
            self.editor.deleteLater()
            self.editor = None
