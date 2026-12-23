"""
elucida/core/nmr_analysis.py - 1D-NMR auswerten (ohne Qt): Rauschen, Basislinie, Phasenvorschlag, Referenzvorschlag über
das Lösungsmittel-Restsignal, Peaks, Integrale, Multipletts erster Ordnung. Alles sind Vorschläge für den Nutzer; die
Zahlen der SI entstehen aus seinen Entscheidungen (Bereich, Klasse, J, Referenz, Normierung).

Prüfung außerhalb des Repos (Audit 1.3.0): Basislinie, Integrale und ¹³C-Peaks belastbar; automatische Phase,
Restsignal-Referenz und Multiplettklasse nicht, deshalb nur Vorschlag. Nie procs SF/SR als Referenz (TopSpins Kalibrierung
ist nicht die der gedruckten Werte): Achse unkalibriert, `axis_uncalibrated`.
Achsen: ppm fallend mit dem Index (wie TopSpins 1r), sf = Spektrometerfrequenz in MHz (ppm · MHz = Hz).
"""
from __future__ import annotations

import itertools
import math
import re

import numpy as np

from elucida.app.i18n import T
from elucida.core import nmr_impurities as IMP

# Parameter des Prototyps (vor der Prüfung eingefroren); ¹H-Restsignalfenster ±0.25 ppm (Spezifikation 1.3.0);
# BL_ITER … QUIET_MIN neu in 1.3.0 (Abnahmetests der Prüfung, nicht eingefroren)
GW_WIN_HZ = 12.0        # Golotvin–Williams: Fensterbreite
GW_NSIG = 8.0           # Basislinie, wenn max − min im Fenster ≤ GW_NSIG · σ
GW_DILATE_HZ = 3.0      # Signalbereiche verbreitern
BL_DEG = 5              # Polynomgrad (wie TopSpin ABSG 5)
BL_MODELS = {"poly5": None, "bernstein3": 3, "poly5lines": None, "wide": None, "background": None}   # Basislinie wählbar (Entscheidung 110): Bernstein 3 =
                        # Mnova „Advised“; poly5lines: Polynom 5 mit breiten Signalen in der Anpassung (`_broad_lines`);
                        # wide, background: Kerne mit großem Sweep (`baseline_wide`)
BL_BLOCKS = 128         # `baseline_wide`: Mediane der signalfreien Punkte in so vielen gleich breiten Abschnitten
BL_WIDE_NSIG = 4.0      # … Abschnitt gehört zur Basislinie: höchstens so viele σ der Mediane neben dem Polynom
BL_WIDE_GAPS = (0.12, 0.25)             # … Grad 5 nur bei Lücken unter 12 % des Spektrums, 3 unter 25 %, sonst 1
BL_HUMP_HZ, BL_HUMP_MIN = 2000.0, 0.002  # … bleibt darüber mehr als so breit etwas stehen: Hinweis (Signal oder Untergrund von Glas/Sonde)
BROAD_BLOCK_HZ = 25.0   # breite Signale: Mittel der Basispunkte je 25 Hz
BROAD_WIDTH_HZ = (20.0, 500.0)          # Halbwertsbreite; breiter ist sie nicht von Untergrund zu unterscheiden
BROAD_CORE = 1.0
BROAD_DCHI, BROAD_NMAX = 60.0, 6        # eine Linie mehr nur bei Δχ² ≥ 60 (3 Parameter), höchstens sechs
BL_ITER = 20            # Neuanpassungen ohne Punkte weit neben dem Polynom (Flanken breiter Linien)
BL_RES_NSIG = 3.0
BL_KEEP = 0.1           # in jedem Viertel des Spektrums bleiben ≥ 10 % Basispunkte
BL_WIDEN = 1.0          # danach jeden Signalbereich um seine eigene Breite je Seite verlängern
QUIET_FACTOR = 3.0      # Abschnitt signalfrei, wenn seine Std ≤ 3 × die kleinste
QUIET_MIN = 0.3         # Anteil signalfreier Abschnitte, darunter keine Basislinienkorrektur (σ nicht bestimmbar)
LINE_NSIG = 6.0         # ¹H-Linien: Höhe und Abheben ≥ 6σ (Rauschmaxima auf Flanken fallen weg)
LINE_PROM = 0.05        # … und Abheben ≥ 5 % der eigenen Höhe; FINE_PROM: nur angedeutete Aufspaltung (-> „m“)
FINE_PROM = 0.02
SHOULDER_HZ, SHOULDER_FRAC = 3.0, 0.3   # angedeutete Linie ≤ 3 Hz neben einer Musterlinie, ≥ 30 % ihrer Höhe
WIDTH_RATIO = 1.35      # freistehende Linien eines Musters sind gleich breit (sonst steckt eine kleine Kopplung darin)
GROUP_GAP_HZ = 18.0     # Linien eines Signals: Lücke höchstens so groß wie die größte übliche ¹H–¹H-Kopplung (trans, geminal)
J_MAX_HZ = 18.5         # dieselbe Grenze für das J selbst (dazu Lagefehler); ¹H–¹⁹F/³¹P größer: Bereich aufziehen
SPLIT_HZ, SPLIT_FAR_HZ = 9.0, 14.0      # kein Muster: teilen ab 9 Hz Lücke (> übliches vicinales J), wenn ein Teil eindeutig
                        # ist, ab 14 Hz immer; die Lücke muss 1.3-mal so groß sein wie jede andere
RIPPLE_X, RIPPLE_LINES = 1.5, 50   # Wellen des abgeschnittenen FID: 1.5-fache berechnete Höhe, von den 50 höchsten Linien
LINE_CUTS = (0.03, 0.06, 0.10, 0.15)    # Nebenlinien (Verunreinigung, Satelliten) unter diesem Anteil der stärksten weglassen
FOOT_FRAC = 0.10        # Linie unter 10 % der Höhe im Integralrand eines Signals: kein eigenes Signal
SIG_MARGIN_HZ = 12.0    # Rand des Integrals je Seite (Lorentzlinie 1 Hz breit: 97 % der Fläche, für alle Signale gleich)
SIG_MARGIN_FWHM = 6.0   # … breite Linien mindestens sechs Halbwertsbreiten (95 %)
AREA_MIN = 0.01         # Vorgabe der Untergrenze: 1 % der größten Fläche (¹³C-Satellit 0.55 %; 1 H neben 100 H)
SOLVENT_LINE_HZ = {"1H": 2.0, "13C": 6.0}   # Ausschluss je Lösungsmittellinie: ± so viel (dazu Halbbreite ohne Muster)
FOOT_HZ, FOOT_X = 100.0, 10.0   # ¹³C-Liste: Fuß einer ≥ 10-mal höheren Linie in ±100 Hz. An 29 öffentlichen Sätzen fehlt kein
                        # gedruckter Wert (481), Vorschläge 1122 -> 677
HOYE_WTOL = 0.35        # |Höhe/Einheit − Gewicht|
HOYE_PTOL_HZ = 0.25     # Linienlage (dazu 1.5 Punkte)
J_EQ_HZ = 0.25          # gleiche Kopplungen -> t/q/…
INT_MARGIN_HZ = 5.0     # Integrationsrand außerhalb eines Bereichs
PEAK_NSIG = 5.0         # Peaks (¹³C-Liste) ab 5σ
PEAK_NMS_HZ = 1.0       # ¹³C-Vorschlag bei bestätigter Phase (Entscheidung 113): nur das höchste Maximum in ±1 Hz.
                        # Abnahme 94 echte ¹³C-Sätze: kein SI-Wert verloren (1225 von 1225), Vorschläge −41 %; ohne Spielraum
                        # (±1.25 Hz verlor einen Wert), Prominenz-Filter verloren 3–43 Werte
PHASE_NSIG, PHASE_PAD_HZ = 6.0, 30.0    # Phase: Punkte mit |S| > 6 × Rauschen samt 30 Hz je Seite
PHASE_PHC1_MAX = 200.0  # |PHC1| (Grad über die Spektrenbreite): der Digitalfilter ist vorher herausgerechnet, es bleiben
                        # wenige Punkte Verzug; größere Werte falten nur Dispersion zu Scheinabsorption
PHASE_LIMITS_X = (0.0, 100.0, 200.0, 400.0, 800.0)   # andere Kerne: große Sweeps brauchen mehr (öffentliche Sätze bis −436°). Es
PHASE_SLACK, PHASE_FLOOR = 1.15, 2e-4           # gilt die kleinste Grenze, deren Rest R² ≤ 1.15 × dem besten ist
REF_WIN = {"1H": 0.25, "13C": 3.0}   # Suchfenster um den Tabellenwert auf der unkalibrierten Achse (ppm)
REF_CAND = 0.10         # Singulett-Lösungsmittel (¹H): Kandidaten ab 10 % des höchsten Singuletts im Fenster …
REF_ALONE_HZ, REF_ALONE = 12.0, 0.3     # … ohne Nachbarlinie ≥ 30 % der Höhe bis 12 Hz (sonst Teil eines Multipletts)
REF_RATIO = 2.5         # ¹³C-Muster: Höhen (durch ihr Gewicht) höchstens um diesen Faktor verschieden, jede Linie ≥ 5σ
REF_MIN = 0.02          # Muster-Lösungsmittel: stärkste Musterlinie ≥ 2 % der stärksten Linie im Fenster
HUMP_HZ = 20.0          # ab dieser Halbwertsbreite: Lage aus einer Parabel durch die Punkte über halber Höhe (`_hump`), …
HUMP_NOISE = 1.5        # … wenn darauf nur Rauschen liegt (Streuung um die geglättete Kurve ≤ 1.5σ), keine Linien
BROAD_HZ = 100.0        # Integral einer Linie mit größerer Halbwertsbreite: ±2 % nicht belegt (Hinweis)
FIT_PTOL_HZ = 0.5       # vorgegebenes Muster: jede Linie ein Maximum in ±max(FIT_PTOL_HZ, 2 Punkte)
FIT_HMIN = 0.25         # … jede Linie ≥ 25 % ihrer erwarteten Höhe (bezogen auf die stärkste Linie des Musters)
FIT_TOP = 0.15          # … stärkste Linie des Musters ≥ 15 % des stärksten Maximums im Bereich (Rippel, Wellen)
FIT_AMBIG = 0.5         # mehrdeutig: Lösung mit mehr weggelassenen J > 2 Hz daneben, stärkste Linie ≥ 50 %

LETTER_N = {"d": 1, "t": 2, "q": 3, "quint": 4, "p": 4, "sext": 5, "sept": 6, "hept": 6}
_NAME = {1: "d", 2: "t", 3: "q", 4: "p", 5: "sext", 6: "hept"}   # wie die Gruppen-SI („hept“, „dp“)

# Restsignal: Muster (Gewichte, J in Hz) und Halbbreite (Hz) für den Schwerpunkt, nur für die am Prototyp geprüften
# Lösungsmittel (Schlüssel wie nmr_impurities). J_HD/J_CD sind Lehrbuchwerte, nicht aus Fulmer (nicht doppelt
# abgeschrieben); andere Lösungsmittel: kein Vorschlag, der Nutzer setzt die Referenz.
SOLVENT_PATTERN = {("1H", "CD3CN"): ((1, 2, 3, 2, 1), 2.5), ("1H", "(CD3)2SO"): ((1, 2, 3, 2, 1), 1.9),
                   ("13C", "CDCl3"): ((1, 1, 1), 32.0), ("13C", "C6D6"): ((1, 1, 1), 24.3),
                   ("13C", "CD2Cl2"): ((1, 2, 3, 2, 1), 27.2), ("13C", "CD3CN"): ((1, 3, 6, 7, 6, 3, 1), 20.8),
                   ("13C", "(CD3)2SO"): ((1, 3, 6, 7, 6, 3, 1), 21.0)}
SOLVENT_HW = {("1H", "CDCl3"): 0.0, ("1H", "C6D6"): 1.0, ("1H", "CD2Cl2"): 1.0, ("1H", "CD3CN"): 5.0,
              ("1H", "(CD3)2SO"): 3.8, ("13C", "CDCl3"): 32.0, ("13C", "C6D6"): 24.0, ("13C", "CD2Cl2"): 54.0,
              ("13C", "CD3CN"): 63.0, ("13C", "(CD3)2SO"): 63.0}


# ---------------------------------------------------------------------------- Rauschen, Basislinie
def _segment_std(y):
    out = []
    for s in np.array_split(np.asarray(y, float), 64):
        x = np.arange(s.size)
        out.append(np.std(s - np.polyval(np.polyfit(x, s, 1), x)))
    return np.array(out)


def noise(y):
    """σ: 25. Perzentil der Standardabweichung von 64 linear entzerrten Abschnitten (Nullauffüllung und LB koppeln
    benachbarte Punkte, deshalb keine Differenzen)."""
    return float(np.percentile(_segment_std(y), 25))


def baseline_mask(y, hz_per_pt, sigma=None):
    """Golotvin & Williams, J. Magn. Reson. 2000, 146, 122: Punkt gehört zur Basislinie, wenn max − min im 12-Hz-Fenster
    ≤ 8σ; Signalbereiche um 3 Hz verbreitert. -> bool je Punkt (True = Basislinie)."""
    s = noise(y) if sigma is None else sigma
    w = max(3, int(round(GW_WIN_HZ / hz_per_pt)) | 1)
    v = np.lib.stride_tricks.sliding_window_view(np.pad(y, w // 2, mode="edge"), w)
    return ~_dilate((v.max(1) - v.min(1)) > GW_NSIG * s, int(round(GW_DILATE_HZ / hz_per_pt)))


def _dilate(m, d):
    return np.convolve(m.astype(float), np.ones(2 * d + 1), "same") > 0 if d else m


def bernstein_basis(x, n):
    """Bernstein-Basis vom Grad n auf x ∈ [−1, 1] -> Matrix (Punkte × n + 1): C(n, k) t^k (1 − t)^(n − k), t = (x + 1)/2."""
    t = (np.asarray(x, float) + 1) / 2
    return np.stack([math.comb(n, k) * t ** k * (1 - t) ** (n - k) for k in range(n + 1)], axis=1)


def baseline(y, hz_per_pt, ax=None, exclude=(), model="poly5"):
    """Basislinie = Polynom Grad 5 über die signalfreien Punkte (abweichend von Golotvin–Williams kein stückweises
    Modell, wie TopSpin ABSG 5). Punkte in `exclude` (Bereiche lo–hi in ppm auf `ax`, z. B. Integralbereiche) sind nie
    Basislinie. Danach bis zu BL_ITER-mal: Punkte, die mehr als BL_RES_NSIG · σ neben dem Polynom liegen (Flanken breiter
    Linien), samt 3 Hz Rand herausnehmen und neu anpassen; zuletzt jeden Signalbereich um seine eigene Breite verlängern.
    Beides nur, solange jedes Viertel des Spektrums ≥ BL_KEEP Basispunkte behält (sonst schwingt das Polynom).
    Grenze: sehr breite, flache Linien (200 Hz bei 25σ) verlieren einige Prozent Fläche, weil zerfaserte Flanken unter
    3σ Basislinie bleiben.
    model „poly5lines“: danach breite Signale (Lorentzlinien 20–500 Hz) gemeinsam mit dem Polynom 5 an die signalfreien
    Punkte angepasst und nur das Polynom abgezogen; ohne breite Signale dasselbe Ergebnis wie „poly5“ (zur letzten Stelle).
    model „bernstein3“: dieselben Punkte, Bernstein-Polynom 3. Grades (Mnovas Vorgabe „Advised“; als Kleinste-Quadrate-
    Anpassung dieselbe Kurve wie ein Polynom 3. Grades, Mnovas Punktwahl ist nicht nachgebaut).
    -> (korrigiertes y, σ, Maske, Meldungen). Ohne Korrektur (y unverändert, Meldung): weniger als QUIET_MIN der
    Abschnitte signalfrei (σ wäre sonst ein Signalwert und das Polynom zöge die Signale ab) oder < 50 Basispunkte."""
    if model in ("wide", "background"):
        return baseline_wide(y, hz_per_pt, model == "background")[:4]
    y = np.asarray(y, float)
    known = [] if model in BL_MODELS else [T("b2nmr_bl_unknown", m=model)]   # unbekannte Variante: Standard + Meldung
    sd = _segment_std(y)
    quiet = sd <= QUIET_FACTOR * sd.min()
    if quiet.mean() < QUIET_MIN:
        return y.copy(), float(np.median(sd[quiet])), np.zeros(y.size, bool), [T("b2nmr_bl_dense",
                                                                                   pct=round(100 * quiet.mean()))] + known
    s = float(np.percentile(sd, 25))
    m = baseline_mask(y, hz_per_pt, s)
    if ax is not None:
        ax = np.asarray(ax)
        for lo, hi in exclude:
            m &= ~((ax >= min(lo, hi)) & (ax <= max(lo, hi)))
    m0 = m
    x = np.linspace(-1, 1, y.size)
    d = int(round(GW_DILATE_HZ / hz_per_pt))
    bern = bernstein_basis(x, BL_MODELS[model]) if BL_MODELS.get(model) else None

    def fit(mask):
        idx = np.nonzero(mask)[0][::4]
        if idx.size < 50:
            return None
        if bern is not None:
            return y - bern @ np.linalg.lstsq(bern[idx], y[idx], rcond=None)[0]
        return y - np.polynomial.polynomial.polyval(x, np.polynomial.polynomial.polyfit(x[idx], y[idx], BL_DEG))

    def spread(mask):                                     # Polynom braucht Stützpunkte in jedem Viertel
        return min(q.mean() for q in np.array_split(mask, 4)) >= BL_KEEP
    r = fit(m)
    if r is None:
        return y.copy(), noise(y), m, [T("b2nmr_bl_few")] + known
    for _ in range(BL_ITER):
        out = m & (np.abs(r) > BL_RES_NSIG * s)
        new = m & ~_dilate(out, d)
        if not out.any() or not spread(new):
            break
        m, r = new, fit(new)
    # Flanken unter 3σ: jeden Signalbereich um BL_WIDEN seiner Breite verlängern, wenn genug Stützpunkte bleiben
    e = np.diff(np.concatenate([[1], m.astype(int), [1]]))
    wide = m.copy()
    for a, b in zip(np.nonzero(e == -1)[0], np.nonzero(e == 1)[0]):
        k = int(BL_WIDEN * (b - a))
        wide[max(0, a - k):min(y.size, b + k)] = False
    if spread(wide):
        m, r = wide, fit(wide)
    if model == "poly5lines":
        got = _broad_fit(y, x, hz_per_pt, s, _widened(m0, spread))
        if got is not None:
            r, m, n = got
            known = known + [T("b2nmr_bl_broad", n=n)]
    return r, noise(r), m, known


def baseline_wide(y, hz_per_pt, background=False):
    """Basislinie für Kerne mit großem Sweep (¹¹B, ¹⁹F, ²⁹Si …). Dort liegen breite echte Signale (Hunderte Hz bis kHz) und
    der Untergrund von Probenröhrchen und Sonde übereinander und sind aus dem Spektrum allein nicht zu trennen: beide
    bleiben stehen. Mediane der signalfreien Punkte (`baseline_mask`) in BL_BLOCKS Abschnitten, robuste Gerade (Median der
    Steigungen), Abschnitte mehr als BL_WIDE_NSIG · σ daneben samt Nachbarn verwerfen, neu anpassen; Grad 5 nur, wenn die
    verworfenen Bereiche klein sind (BL_WIDE_GAPS), sonst 3 oder 1.
    background (ausdrückliche Wahl): statt des Polynoms die Mediane selbst abziehen, unter schmalen Signalen gerade
    verbunden – nimmt den breiten Untergrund weg und mit ihm jedes breite Signal.
    -> (korrigiertes y, σ, Maske, Meldungen, Polynomgrad; 0 = Mediane, None = nicht korrigiert)."""
    y = np.asarray(y, float)
    poly, n, x = np.polynomial.polynomial, y.size, np.linspace(-1, 1, y.size)
    mask = baseline_mask(y, hz_per_pt, noise(y))
    if background:
        mask = _widened(mask, lambda m: True)
    b = n // BL_BLOCKS
    mm, yy = mask[:BL_BLOCKS * b].reshape(BL_BLOCKS, b), y[:BL_BLOCKS * b].reshape(BL_BLOCKS, b)
    ok = mm.sum(1) >= max(4, b // 4)
    if ok.sum() < BL_BLOCKS // 8:
        return y.copy(), noise(y), mask, [T("b2nmr_bl_few")], None
    v = np.array([np.median(q[k]) if g else 0.0 for q, k, g in zip(yy, mm, ok)])
    u = x[:BL_BLOCKS * b].reshape(BL_BLOCKS, b).mean(1)
    if background:
        r = y - np.interp(x, u[ok], v[ok])
        return r, noise(r), mask, [T("b2nmr_bl_background")], 0
    d = np.diff(v[ok])
    sb = 1.4826 * float(np.median(np.abs(d - np.median(d)))) / math.sqrt(2)      # Streuung der Mediane
    i = np.nonzero(ok)[0]
    p, q = np.triu_indices(i.size, 1)
    far = u[i[q]] - u[i[p]] > 0.2
    k = float(np.median(((v[i[q]] - v[i[p]]) / (u[i[q]] - u[i[p]]))[far])) if far.any() else 0.0
    c, use, deg = np.array([np.median(v[i] - k * u[i]), k]), ok, 1
    for it in range(30):
        r = np.where(ok, v - poly.polyval(u, c), 0.0)
        lim = max(BL_WIDE_NSIG * sb, 3 * 1.4826 * float(np.median(np.abs(r[use] - np.median(r[use])))))
        new = ok & (np.abs(r) <= lim)
        new &= ~_dilate(ok & ~new, 1)
        if new.sum() < BL_BLOCKS // 10:
            break
        j = np.nonzero(new)[0]
        gap = int(np.diff(np.concatenate([[-1], j, [BL_BLOCKS]])).max()) / BL_BLOCKS
        deg = min(1 + it // 3, 5 if gap < BL_WIDE_GAPS[0] else 3 if gap < BL_WIDE_GAPS[1] else 1)
        c, same, use = poly.polyfit(u[j], v[j], deg), np.array_equal(new, use), new
        if same and it > 14:
            break
    out = y - poly.polyval(x, c)
    # breite Erhebungen, die bleiben; unter BL_HUMP_MIN der höchsten Linie sind es deren Ausläufer (und im Bild unsichtbar)
    h = ok & (v - poly.polyval(u, c) > max(BL_WIDE_NSIG * sb, 0.5 * noise(out), BL_HUMP_MIN * float(out.max())))
    e = np.flatnonzero(np.diff(np.concatenate([[0], (h | ~ok).astype(int), [0]])))
    wide = max((int(s1 - s0) for s0, s1 in zip(e[::2], e[1::2]) if h[s0:s1].mean() > 0.5), default=0) * b * hz_per_pt
    notes = [T("b2nmr_bl_hump", khz=f"{wide / 1000:.0f}")] if wide >= BL_HUMP_HZ else []
    return out, noise(out), mask, notes, deg


def _widened(mask, ok):
    """Jeden Signalbereich der Maske um seine eigene Breite je Seite verlängern, wenn `ok` danach noch gilt."""
    e = np.diff(np.concatenate([[1], mask.astype(int), [1]]))
    out = mask.copy()
    for a, b in zip(np.nonzero(e == -1)[0], np.nonzero(e == 1)[0]):
        out[max(0, a - (b - a)):b + (b - a)] = False
    return out if ok(out) else mask


def _broad_fit(y, x, hzpt, sigma, mask):
    """Polynom 5 und breite Lorentzlinien gemeinsam an die Basispunkte `mask`: Linien einzeln dazu (Raster Lage × Breite,
    dann Simplex) an Mitteln je 25 Hz, solange χ² um ≥ BROAD_DCHI fällt; eine Linie an der Breitengrenze, flacher als σ oder
    am Rand des Spektrums ist Untergrund: Ende. Abgezogen wird nur das Polynom. -> (y, Maske, Zahl der Linien) oder None."""
    n, b = y.size, max(8, int(round(BROAD_BLOCK_HZ / hzpt)))
    nb, vander = y.size // b, np.polynomial.polynomial.polyvander
    mm = mask[:nb * b].reshape(nb, b)
    cnt = mm.sum(1)
    use = cnt >= max(4, b // 3)
    if use.sum() < 40:
        return None
    v = ((y[:nb * b].reshape(nb, b) * mm).sum(1) / np.maximum(cnt, 1))[use]
    pos = ((np.arange(nb) + 0.5) * b * hzpt)[use]
    poly, d = vander(2 * pos / (n * hzpt) - 1, BL_DEG), np.diff(v)
    sb = 1.4826 * np.median(np.abs(d - np.median(d))) / math.sqrt(2)      # Rauschen der Mittel aus Nachbardifferenzen
    if not sb > 0:
        return None

    def shape(h, line):
        return 1 / (1 + ((h - line[0]) / (line[1] / 2)) ** 2)

    def solve(ls):
        a = np.column_stack([poly] + [shape(pos, q) for q in ls])
        c = np.linalg.lstsq(a, v, rcond=None)[0]
        return c, float(np.sum((v - a @ c) ** 2)) / sb ** 2
    lines, chi = [], solve([])[1]
    while len(lines) < BROAD_NMAX:
        best = (0.0, None)
        for w in (40.0, 90.0, 200.0, 400.0):
            for c0 in pos[::max(1, int(w / 3 / BROAD_BLOCK_HZ))]:
                if pos[0] + w / 2 < c0 < pos[-1] - w / 2:
                    c, q = solve(lines + [(c0, w)])
                    if c[-1] > 0 and chi - q > best[0]:
                        best = (chi - q, (c0, w))
        if best[0] < BROAD_DCHI:
            break

        def cost(p):
            if not BROAD_WIDTH_HZ[0] <= p[1] <= BROAD_WIDTH_HZ[1]:
                return 1e99
            c, q = solve(lines + [tuple(p)])
            return q if c[-1] > 0 else 1e99
        w = best[1][1]
        p, _ = _simplex(cost, best[1], [(w / 3, 0), (0, w / 3)], 80)
        c, q = solve(lines + [tuple(p)])
        if p[1] > 0.95 * BROAD_WIDTH_HZ[1] or c[-1] < sigma or not pos[0] + p[1] / 2 < p[0] < pos[-1] - p[1] / 2:
            break
        lines.append((float(p[0]), float(p[1])))
        chi = q
    if not lines:
        return None
    # Endanpassung ohne den Kern jeder breiten Linie (± eine Halbwertsbreite): nur ihre Ausläufer stehen neben dem Polynom,
    # ihre Höhe ist frei. So hängt das Ergebnis nicht daran, dass das Signal wirklich eine Lorentzlinie ist
    h, core = np.arange(n) * hzpt, mask.copy()
    for c0, w in lines:
        core &= np.abs(h - c0) > w * BROAD_CORE
    if min(q.mean() for q in np.array_split(core, 4)) < BL_KEEP:
        return None
    idx, keep = np.nonzero(core)[0][::4], list(lines)
    while True:                                           # negative Ausläufer gibt es nicht: Linie nur ausschließen
        a = np.column_stack([vander(x[idx], BL_DEG)] + [shape(h[idx], q) for q in keep])
        c = np.linalg.lstsq(a, y[idx], rcond=None)[0]
        neg = [i for i, q in enumerate(c[BL_DEG + 1:]) if q < 0]
        if not neg:
            break
        keep = [q for i, q in enumerate(keep) if i not in neg]
    return y - np.polynomial.polynomial.polyval(x, c[:BL_DEG + 1]), core, len(lines)


# ---------------------------------------------------------------------------- Phase (nur Vorschlag)
def _simplex(f, x0, step, it=150):
    """Nelder–Mead (Reflexion, Expansion, Kontraktion, Schrumpfen)."""
    pts = [np.array(x0, float)] + [np.array(x0, float) + s for s in step]
    val = [f(p) for p in pts]
    for _ in range(it):
        o = np.argsort(val)
        pts, val = [pts[k] for k in o], [val[k] for k in o]
        c = np.mean(pts[:-1], axis=0)
        xr = c + (c - pts[-1])
        fr = f(xr)
        if fr < val[0]:
            xe = c + 2 * (c - pts[-1])
            fe = f(xe)
            pts[-1], val[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < val[-2]:
            pts[-1], val[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c)
            fc = f(xc)
            if fc < val[-1]:
                pts[-1], val[-1] = xc, fc
            else:
                pts = [pts[0] + 0.5 * (p - pts[0]) for p in pts]
                val = [f(p) for p in pts]
        if max(abs(v - val[0]) for v in val) < 1e-9:
            break
    k = int(np.argmin(val))
    return pts[k], val[k]


def phase_limits(nucleus):
    """Grenzen für |PHC1| beim Phasenvorschlag: ¹H und ¹³C wie bisher, andere Kerne bis 800° (große Sweeps)."""
    return (PHASE_PHC1_MAX,) if nucleus in REF_WIN else PHASE_LIMITS_X


def autophase(spec, hz_per_pt=None, limits=(PHASE_PHC1_MAX,)):
    """Phasenvorschlag auf dem komplexen Spektrum ohne Phase (`process_1d` mit PHC0 = PHC1 = 0) -> (PHC0, PHC1) in Grad wie
    procs (Phase PHC0 + PHC1 · i/SI). Gesucht ist die kleinste Summe R² der negativen Punkte, nur an Signalen (|S| > 6 ×
    Rauschen samt Umgebung, so verschiebt weder Rauschen noch Untergrund die Phase), |PHC1| ≤ limits (`phase_limits`): bei
    mehreren die kleinste Grenze, deren Rest höchstens PHASE_SLACK-mal so groß ist wie der beste (oder unter PHASE_FLOOR der
    Signale), damit eine Linie allein keine erste Ordnung erfindet. Raster 15°/20° (Drehpunkt Mitte), Simplex von den vier
    besten Punkten. Setzt voraus, dass alle Signale positiv sind."""
    s = np.asarray(spec)
    mag = np.abs(s)
    x = np.arange(s.size) / s.size - 0.5
    level = np.percentile(mag, 30) / 0.845                 # 30. Perzentil des Betrags von Rauschen = 0.845 σ (Rayleigh)
    pad = 30 if hz_per_pt is None else max(1, int(round(PHASE_PAD_HZ / hz_per_pt)))
    keep = mag > PHASE_NSIG * level
    if keep.sum() < 20:
        keep = mag > PHASE_NSIG / 2 * level
    keep = _dilate(keep, pad)
    if not keep.any():
        return 0.0, 0.0
    z, u = s[keep] / mag.max(), x[keep]

    def best(top):
        def cost(v):
            r = (z * np.exp(-1j * np.deg2rad(v[0] + v[1] * u))).real
            return float(np.sum(np.minimum(r, 0.0) ** 2)) + 1e9 * (abs(v[1]) > top)
        grid, edge = [], max(0.0, 20.0 * math.floor((top - 1) / 20))
        for b in np.arange(-edge, edge + 1, 20.0):
            t = z * np.exp(-1j * np.deg2rad(b) * u)
            for a in np.arange(0, 360, 15.0):
                r = t.real * np.cos(np.deg2rad(a)) + t.imag * np.sin(np.deg2rad(a))
                grid.append((float(np.sum(np.minimum(r, 0.0) ** 2)), a, b))
        grid.sort()
        return min((_simplex(cost, (a, b), [(8, 0), (0, 15)]) for _, a, b in grid[:4]), key=lambda r: r[1])
    got = [best(top) for top in limits]
    ok = max(PHASE_SLACK * min(c for _, c in got), PHASE_FLOOR * float(np.sum(np.abs(z) ** 2)) if len(got) > 1 else 0.0)
    a, b = next(p for p, c in got if c <= ok)
    return float((a - b / 2) % 360), float(b)


def suggest_phase(spec, procs=None):
    """Phasenvorschlag nur, wenn procs keine Phase hat (PHC0/PHC1 fehlen); sonst None (TopSpins Phase gilt, der Leser
    reproduziert 1r). Immer bestätigen lassen."""
    if procs is not None and all(isinstance(procs.get(k), (int, float)) for k in ("PHC0", "PHC1")):
        return None
    return autophase(spec)


# ---------------------------------------------------------------------------- Achse, Referenz
def axis_uncalibrated(acqus, procs):
    """ppm ohne TopSpin-Kalibrierung (SR = 0, SF = BF1): Trägerfrequenz SFO1 aus acqus, Breite SW_p und SI aus procs."""
    bf, sw, si = acqus["BF1"], procs["SW_p"], procs["SI"]
    off = (acqus["SFO1"] / bf - 1) * 1e6 + 0.5 * sw / bf
    return off - np.arange(si) * sw / (bf * si)


def residual(nucleus, solvent):
    """Tabellenwert des Restsignals (Fulmer 2010, erster gedruckter Wert der Lösungsmittelzeile) -> ppm, sonst None."""
    key = IMP.solvent_key(solvent)
    table, row = {"1H": (IMP.H1, IMP.SOLVENT_ROW["1"]), "13C": (IMP.C13, IMP.SOLVENT_ROW["2"])}.get(nucleus, ((), ""))
    return next((float(r["shift"]) for r in table if r["compound"] == row and r["solvent"] == key), None)


def _maxima(y, i0, i1):
    i0, i1 = max(i0, 1), min(i1, y.size - 2)
    k = np.arange(i0, i1 + 1)
    return k[(y[k] >= y[k - 1]) & (y[k] >= y[k + 1])]


def _strongest(y, ax, sel, sf, n=4, apart=10.0):
    """Die n höchsten Maxima im Bereich `sel`, die ≥ `apart` Hz auseinander liegen -> [ppm] (stärkste zuerst)."""
    out = []
    for k in sorted(_maxima(y, sel[0], sel[-1]), key=lambda k: -y[k]):
        if len(out) == n or out and y[k] < REF_CAND * y[out[0]]:
            break
        if all(abs(ax[k] - ax[q]) * sf >= apart for q in out):
            out.append(k)
    return [float(ax[k]) for k in out]


def suggest_reference(y, ax, nucleus, solvent, sf):
    """Restsignal im Fenster ±0.25 ppm (¹H) / ±3 ppm (¹³C) um den Tabellenwert suchen (`ax` unkalibriert).
    -> dict(found = ppm auf `ax`, ref = Tabellenwert, shift = ref − found, warnings, candidates = [ppm auf `ax`], die auch
    das Restsignal sein könnten) oder dict(found=None, warnings=[Grund], candidates). Muster-Lösungsmittel über die Linien
    des Musters; Singulett-Lösungsmittel: Singulett nächst dem Tabellenwert, das ≥ REF_CAND der Höhe des höchsten hat und
    allein steht (REF_ALONE_HZ); steht keines allein oder ein kleineres näher am Tabellenwert, nur Kandidaten. Lage = Schwerpunkt. Lösungsmittel mit
    Tabellenwert ohne geprüftes Muster: nur Kandidaten (stärkste Linien im Fenster). Liegt das Restsignal in einem Signal
    der Verbindung, ist der Vorschlag verschoben; das erkennt nur der Nutzer."""
    key = IMP.solvent_key(solvent)
    ref = residual(nucleus, solvent)
    if ref is None or (nucleus, key) not in SOLVENT_HW:
        cand = []
        if ref is not None and nucleus in REF_WIN:
            y, ax = np.asarray(y, float), np.asarray(ax, float)
            sel = np.nonzero(np.abs(ax - ref) <= REF_WIN[nucleus])[0]
            cand = _strongest(y, ax, sel, sf) if sel.size >= 5 and y[sel].max() > 10 * noise(y) else []
        return dict(found=None, ref=ref, candidates=cand,
                    warnings=[T("b2nmr_ref_unchecked", solvent=solvent or "–", nuc=nucleus)])
    y, ax = np.asarray(y, float), np.asarray(ax, float)
    step = abs(ax[1] - ax[0])
    sel = np.nonzero(np.abs(ax - ref) <= REF_WIN[nucleus])[0]
    if sel.size < 5:
        return dict(found=None, ref=ref, candidates=[], warnings=[T("b2nmr_ref_outside", ref=ref)])
    pat, cand = SOLVENT_PATTERN.get((nucleus, key)), []
    if pat is None:
        # singulettartig: ≤ 3 Maxima ≥ 20 % in ±1.5 Hz, nichts ≥ 20 % bei 1.5–4 Hz; ≥ 2 % des Fenstermaximums
        mx = [k for k in _maxima(y, sel[0], sel[-1]) if y[k] >= 0.02 * y[sel].max()]
        allmx = _maxima(y, sel[0] - 200, sel[-1] + 200)
        good = []
        for k in mx:
            dhz = np.abs(allmx - k) * step * sf
            ring = allmx[(dhz > 1.5) & (dhz <= 4.0)]
            if np.sum((dhz <= 1.5) & (y[allmx] >= 0.2 * y[k])) <= 3 and not np.any(y[ring] >= 0.2 * y[k]):
                good.append(k)
        alone = [k for k in good if not np.any(y[allmx[(np.abs(allmx - k) * step * sf > 1.5) & (
            np.abs(allmx - k) * step * sf <= REF_ALONE_HZ)]] >= REF_ALONE * y[k])]
        good = [k for k in good if y[k] >= REF_CAND * y[good].max()]
        lone = [k for k in alone if k in good]
        if not lone:                                       # nennen auch, was allein steht, aber für einen Vorschlag zu klein ist
            return dict(found=None, ref=ref, warnings=[T("b2nmr_ref_crowded", ref=ref)],
                        candidates=[float(ax[k]) for k in sorted({*alone, *good}, key=lambda k: abs(ax[k] - ref))]
                        or _strongest(y, ax, sel, sf))
        k0 = min(lone, key=lambda k: abs(ax[k] - ref))
        # allein stehende kleinere Linie näher am Tabellenwert: Restsignal neben einem Signal der Verbindung oder Verunreinigung
        # neben dem Restsignal, das Spektrum entscheidet es nicht -> kein Vorschlag
        near = []
        for k in sorted(alone, key=lambda k: abs(ax[k] - ref)):
            if k not in lone and abs(ax[k] - ref) < abs(ax[k0] - ref) and all(abs(ax[k] - ax[q]) * sf > 2 for q in near + [k0]):
                near.append(k)
        if near:
            return dict(found=None, ref=ref, warnings=[T("b2nmr_ref_ambiguous", ref=ref)],
                        candidates=[float(ax[k]) for k in near + sorted(lone, key=lambda k: abs(ax[k] - ref))])
        for k in sorted(lone, key=lambda k: -y[k]):        # Rauschmaxima derselben Spitze nicht doppelt
            if all(abs(ax[k] - c_) * sf > 2 for c_ in cand + [float(ax[k0])]):
                cand.append(float(ax[k]))
    else:
        w, jhz = pat
        tol = max(2, int(0.15 * jhz / sf / step))
        best, cut = (-np.inf, sel[np.argmax(y[sel])]), np.inf
        for k in sorted(_maxima(y, sel[0], sel[-1]), key=lambda k: -y[k])[:200]:
            sc = np.inf
            for n, wk in enumerate(w):
                j = k + int(round((n - (len(w) - 1) / 2) * jhz / sf / step))
                if j - tol < 0 or j + tol >= y.size:          # Musterlinie hinter dem Spektrumrand
                    sc = -np.inf
                    cut = min(cut, abs(ax[k] - ref))
                    break
                sc = min(sc, y[j - tol:j + tol + 1].max() / wk)
            if sc > best[0]:
                best = (sc, k)
        # abgeschnittenes Muster näher am Tabellenwert als der Gewinner: das Restsignal liegt am Rand, der Gewinner ist
        # etwas anderes (z. B. Wasser) -> kein Vorschlag. (Täler zwischen den Linien zu verlangen geht nicht: echte
        # DMSO-d5-Quintetts sind oft unaufgelöst.)
        if best[0] == -np.inf or cut < abs(ax[best[1]] - ref):
            return dict(found=None, ref=ref, candidates=[], warnings=[T("b2nmr_ref_outside", ref=ref)])
        if best[0] * max(w) < REF_MIN * y[sel].max():                # nur Rauschen/Flanken passen zum Muster
            return dict(found=None, ref=ref, candidates=[], warnings=[T("b2nmr_ref_weak", ref=ref)])
        k0 = best[1]
        if nucleus == "13C":                               # DEPT, Rauschen: die Linien haben nicht die Höhen des Musters
            q = [y[max(0, j - tol):j + tol + 1].max() / wk for wk, j in
                 ((wk, k0 + int(round((n - (len(w) - 1) / 2) * jhz / sf / step))) for n, wk in enumerate(w))]
            if min(q) * REF_RATIO < max(q) or min(q) < PEAK_NSIG * noise(y):
                return dict(found=None, ref=ref, candidates=[], warnings=[T("b2nmr_ref_weak", ref=ref)])
    c = float(ax[k0])
    hw = (SOLVENT_HW[(nucleus, key)] + (1.5 if nucleus == "1H" else 5.0)) / sf
    for _ in range(3):
        m = np.abs(ax - c) <= hw
        wt = np.clip(y[m], 0, None)
        if wt.sum() <= 0:
            break
        c = float(np.sum(ax[m] * wt) / wt.sum())
    return dict(found=c, ref=ref, shift=ref - c, candidates=cand,
                warnings=[T("b2nmr_ref_several", n=len(cand))] if cand else [])


# ---------------------------------------------------------------------------- Peaks, Integrale
def _vertex(y, i):
    a, b, c = y[i - 1], y[i], y[i + 1]
    den = a - 2 * b + c
    d = 0.5 * (a - c) / den if den else 0.0
    return i + d, b - 0.25 * (a - c) * d


def _ppm(ax, q):
    return float(np.interp(q, np.arange(len(ax)), ax))


def peaks(y, ax, thr, exclude=(), nms=0):
    """Lokale Maxima über `thr` (z. B. PEAK_NSIG · σ), Lage als Parabelscheitel -> [(ppm, Höhe)] in Achsenreihenfolge;
    `exclude` = [(lo, hi)] ppm (z. B. Lösungsmittel). nms > 0: nur Maxima, die in ±nms Punkten die höchsten sind."""
    y = np.asarray(y, float)
    i = np.nonzero((y[1:-1] > y[:-2]) & (y[1:-1] >= y[2:]) & (y[1:-1] > thr))[0] + 1
    if nms > 0 and len(i):
        i = i[[y[k] >= y[max(0, k - nms):k + nms + 1].max() for k in i]]
    out = []
    for k in i:
        q, h = _vertex(y, k)
        x = _ppm(ax, q)
        if not any(lo <= x <= hi for lo, hi in exclude):
            out.append((x, float(h)))
    return out


def _hump(y, k, hz, sigma, cum=None):
    """Breite Linie (Halbwertsbreite ≥ HUMP_HZ) um das Maximum k, auf der nur Rauschen liegt: ihr höchster Punkt ist ein
    Rauschmaximum, das weit neben der Mitte liegen kann. Breite aus der über ihre halbe Breite geglätteten Kurve,
    Lage = Scheitel der Parabel durch die Punkte über halber Höhe (kleinste Quadrate). -> (Lage in Punkten, Höhe, Breite in
    Punkten, geglättete Kurve) oder None: schmale Linie, Linien darauf, Flanke einer anderen."""
    n, size = int(round(HUMP_HZ / hz / 2)), y.size
    if n < 4 or not n < k < size - n - 1:
        return None
    cum = np.concatenate([[0.0], np.cumsum(y)]) if cum is None else cum

    def mean(i, w):                                         # Mittel über w Punkte um i (Feld oder Zahl)
        a, b = np.maximum(i - w // 2, 0), np.minimum(i + w // 2 + 1, size)
        return (cum[b] - cum[a]) / (b - a)
    top, near = mean(k, n // 2 | 1), sorted(mean(i, n // 2 | 1) for i in (k - n, k + n))
    if near[0] < 0.4 * top or near[1] > 1.5 * top:         # schmal oder Flanke: gleich erledigt
        return None
    i = np.arange(-(n // 2), n // 2 + 1)
    if np.std(y[k + i] - np.polyval(np.polyfit(i, y[k + i], 2), i)) > 2 * HUMP_NOISE * sigma:
        return None                                        # Linien darauf

    def width(c, w):                                        # -> (höchste Stelle bei c, linker und rechter Rand halber Höhe)
        v = mean(np.arange(size), w)
        a = max(0, c - w)
        c = a + int(np.argmax(v[a:c + w + 1]))
        low = v <= v[c] / 2
        left, right = np.nonzero(low[:c])[0], np.nonzero(low[c:])[0]
        return (v, c, left[-1], c + right[0]) if left.size and right.size else None
    w, c = n | 1, int(k)
    for _ in range(20):
        got = width(c, w)
        if got is None:
            return None
        _v, c, a, b = got
        if (b - a) // 2 | 1 <= w:
            break
        w = (b - a) // 2 | 1
    got = width(c, (b - a) // 4 | 1)
    if got is None or (got[3] - got[2]) * hz < HUMP_HZ:
        return None
    i = np.arange(got[2], got[3] + 1)
    if np.std(y[i] - mean(i, n // 2 | 1)) > HUMP_NOISE * sigma:       # gegen 5 Hz geglättet: Linien darauf fallen auf
        return None
    v, c, a, b = got
    m, fw = float(c), b - a
    for _ in range(5):                                     # Fenster auf die gefundene Lage nachziehen
        i = np.arange(max(0, int(round(m)) - fw // 2), min(size, int(round(m)) + fw // 2 + 1))
        q2, q1, q0 = np.polyfit(i - m, y[i], 2)
        if q2 >= 0 or abs(q1 / q2 / 2) > fw / 4:
            return None
        m -= q1 / q2 / 2
    return (m, float(q0 - q1 ** 2 / (4 * q2)), int(fw), v) if abs(m - k) <= fw / 2 else None


def _on_humps(y, k, hz, sigma):
    """Linien k mit den breiten (`_hump`): Maxima auf derselben breiten Linie (bis 1.5 Halbwertsbreiten), die ihre geglättete
    Kurve um höchstens 5σ + 3 % ihrer Höhe überragen (das Glätten senkt die Spitze um 2 %), sind deren Rauschen; das höchste
    davon bleibt für sie stehen. Was höher ragt, ist eine eigene Linie. -> (Indizes, {Index: `_hump`})."""
    found, out, cum = {}, set(), np.concatenate([[0.0], np.cumsum(y)])
    for i in k[np.argsort(-y[k])]:
        q = None if i in out else _hump(y, i, hz, sigma, cum)
        low = None if q is None else y[k] - q[3][k] <= 5 * sigma + 0.03 * q[1]
        if q and low[k == i][0]:
            found[int(i)] = q
            out |= {j for j in k[(np.abs(k - q[0]) <= 1.5 * q[2]) & low] if j != i}
    return np.array([i for i in k if i not in out], int), {i: q for i, q in found.items() if i not in out}


def integral_ranges(ranges, sf, margin_hz=INT_MARGIN_HZ):
    """Bereiche (lo, hi) ppm um `margin_hz` erweitern; überlappende Ränder an der Mitte der Lücke teilen.
    -> [(lo, hi)] in derselben Reihenfolge."""
    mg = margin_hz / sf
    ranges = [sorted(r) for r in ranges]
    rr = [[lo - mg, hi + mg, lo, hi] for lo, hi in ranges]
    o = sorted(range(len(rr)), key=lambda k: rr[k][2])
    for a, b in zip(o[:-1], o[1:]):
        if rr[a][1] > rr[b][0]:
            mid = 0.5 * (rr[a][3] + rr[b][2])
            rr[a][1], rr[b][0] = mid, mid
    if any(r[0] >= r[1] for r in rr):                         # verschachtelt oder überlappend
        raise ValueError(T("b2nmr_int_overlap"))
    return [(r[0], r[1]) for r in rr]


def integrate(y, ax, ranges):
    """Summe der Punkte je Bereich (lo, hi) ppm × Punktabstand -> numpy-Feld (Einheit: Intensität · ppm)."""
    ax = np.asarray(ax)
    step = abs(ax[1] - ax[0])
    return np.array([float(np.asarray(y)[(ax >= min(lo, hi)) & (ax <= max(lo, hi))].sum() * step) for lo, hi in ranges])


def integral_notes(y, ax, ranges, sf):
    """Hinweise je Integralbereich: stärkste Linie breiter als BROAD_HZ (Halbwertsbreite) -> Genauigkeit ±2 % nicht
    belegt (Basislinie nimmt flache Flanken mit). -> [Text oder ""] in der Reihenfolge der Bereiche."""
    y, ax = np.asarray(y, float), np.asarray(ax, float)
    hzpt = abs(ax[1] - ax[0]) * sf
    out = []
    for lo, hi in ranges:
        i0, i1 = sorted(int(np.argmin(np.abs(ax - v))) for v in (lo, hi))
        k = i0 + int(np.argmax(y[i0:i1 + 1]))
        wide = i1 > i0 and _fwhm_hz(y, k, 0, y.size - 1, hzpt) > BROAD_HZ
        out.append(T("b2nmr_int_broad", hz=f"{BROAD_HZ:g}") if wide else "")
    return out


def normalise(integrals, k, n_h):
    """Integrale so skalieren, dass Bereich k n_h Kerne hat (Normierung durch den Nutzer)."""
    integrals = np.asarray(integrals, float)
    if not np.isfinite(integrals[k]) or integrals[k] <= 0:
        raise ValueError(T("b2nmr_norm_zero"))
    return integrals * (n_h / integrals[k])


# ---------------------------------------------------------------------------- Multipletts
def hoye(pos_hz, h, ptol):
    """Erste Ordnung nach Hoye, Hanson, Vyvyan, J. Org. Chem. 1994, 59, 4096: ganzzahlige Liniengewichte mit Summe 2ⁿ,
    J-Baum von der ersten Linie. -> (Klasse, J absteigend, Linien in Hz) oder None."""
    pos_hz, h = np.asarray(pos_hz, float), np.asarray(h, float)
    o = np.argsort(pos_hz)
    pos_hz, h = pos_hz[o], h[o]
    if pos_hz.size == 1:
        return "s", [], pos_hz
    for n in range(1, 9):
        u = h.sum() / 2 ** n
        w = np.round(h / u).astype(int)
        if w.min() < 1 or w.sum() != 2 ** n or np.max(np.abs(h / u - w)) > HOYE_WTOL:
            continue
        comp = np.repeat(pos_hz, w)
        expl, js = comp[:1].copy(), []
        while expl.size < comp.size:
            rem = list(comp)
            for e in expl:                                    # Multimengen-Differenz comp − expl
                k = int(np.argmin(np.abs(np.array(rem) - e)))
                if abs(rem[k] - e) > ptol:
                    break
                rem.pop(k)
            else:
                jj = min(rem) - comp[0]
                if jj <= ptol:
                    break
                js.append(jj)
                expl = np.sort(np.concatenate([expl, expl + jj]))
                continue
            break
        if expl.size != comp.size or np.max(np.abs(np.sort(expl) - comp)) > ptol:
            continue
        groups = []
        for jj in sorted(js, reverse=True):
            if groups and abs(groups[-1][0] - jj) <= J_EQ_HZ:
                groups[-1][1].append(jj)
            else:
                groups.append([jj, [jj]])
        if any(len(g[1]) > 6 for g in groups):
            return None
        name = "".join(_NAME[len(g[1])] for g in groups)
        if class_letters(name) is None:                   # „dsext“, „thept“ …: im Bericht nicht druckbar -> „m“
            return None
        return name, [float(np.mean(g[1])) for g in groups], pos_hz
    return None


def _tops(y):
    """Lokale Maxima und ihr Fußpunkt: höheres der beiden Täler bis zum nächsten höheren Maximum (Rand: bis zum Ende)."""
    d = np.diff(y)
    k = np.nonzero(np.concatenate([[True], d > 0]) & np.concatenate([d <= 0, [True]]))[0]
    lows = np.minimum.reduceat(y, k)                      # Tal hinter jedem Maximum bis vor das nächste

    def side(h, valley):
        out, stack = np.empty(h.size), []                 # Stapel: (Höhe, tiefster Punkt davor bis zum höheren)
        for i, hi in enumerate(h):
            low = valley[i]
            while stack and stack[-1][0] <= hi:
                low = min(low, stack.pop()[1])
            out[i] = low
            stack.append((hi, low))
        return out
    left = side(y[k], np.concatenate([[y[:k[0] + 1].min()], lows[:-1]]))
    right = side(y[k][::-1], lows[::-1])[::-1]
    return k, np.maximum(left, right)


def signal_lines(y, thr, prom=0.0, rise=None):
    """Linien = lokale Maxima über `thr`, die sich um ≥ max(rise, prom · Höhe) aus ihrer Umgebung heben (`rise` = None:
    wie `thr`). Rauschmaxima auf Flanken fallen so weg. -> Indizes."""
    return _signal_lines(y, thr, prom, rise)[0]


def _signal_lines(y, thr, prom, rise=None):
    """`signal_lines` mit dem Betrag, um den sich jede Linie abhebt -> (Indizes, Abheben)."""
    k, foot = _tops(np.asarray(y, float))
    h = y[k]
    ok = (h > thr) & (h - foot >= np.maximum(thr if rise is None else rise, prom * h)) & (k > 0) & (k < y.size - 1)
    return k[ok], (h - foot)[ok]


def _half_width(y, k, rise):
    """Halbwertsbreite in Punkten = 2 × die schmalere Seite (interpoliert); steigt eine Seite vorher um mehr als `rise`
    wieder an, zählt sie nicht; beide nicht: 0."""
    half, sides = y[k] / 2, []
    for st in (-1, 1):
        j, low = k, y[k]
        while 0 < j < y.size - 1 and y[j] > half:
            j += st
            low = min(low, y[j])
            if y[j] > low + rise:
                break
        else:
            a, b = y[j - st], y[j]
            sides.append(abs(j - k) - ((half - b) / (a - b) if a != b else 0.0))
    return 2 * min(sides) if sides else 0.0


def _no_ripple(y, k, up, rise, hz, sigma, aq, src=None):
    """Linien k, die sich um up ≥ rise abheben, ohne die Wellen, die das Abschneiden des FID nach `aq` Sekunden neben hohen schmalen Linien
    erzeugt: eine Lorentzlinie (Höhe H, Halbwertsbreite f) hat im Abstand d die Welle H · exp(−π f aq) · f/(2 d). Quellen:
    die RIPPLE_LINES höchsten aus `src` (sonst k)."""
    src = k if src is None else src
    if not aq or not k.size or not src.size:
        return k
    big = src[np.argsort(-y[src])[:RIPPLE_LINES]]
    fw = np.array([_half_width(y, i, max(3 * sigma, 0.01 * y[i])) * hz for i in big])
    fw[fw == 0] = fw[fw > 0].min() if np.any(fw > 0) else 1 / aq
    d = np.abs(k[:, None] - big[None, :]) * hz
    amp = np.where((y[big][None, :] > y[k][:, None]) & (d > 0),
                   y[big] * np.exp(-np.pi * fw * aq) * fw / 2 / np.maximum(d, 1e-9), 0.0)
    return k[up > rise + 2 * RIPPLE_X * amp.sum(1)]


class _Lines:
    """Linien eines ¹H-Spektrums (fallende Lage) und ihre Zerlegung in Signale (`multiplets`)."""

    def __init__(self, y, ax, sf, sigma, exclude=(), aq=None):
        self.y, self.ax, self.sf, self.s = y, ax, sf, sigma
        self.hz = abs(ax[1] - ax[0]) * sf
        self.ptol = HOYE_PTOL_HZ + 1.5 * self.hz
        thr = LINE_NSIG * sigma
        k, fine = (_no_ripple(y, *_signal_lines(y, thr, p), thr, self.hz, sigma, aq) for p in (LINE_PROM, FINE_PROM))
        for lo, hi in exclude:
            k, fine = (q[(ax[q] < lo) | (ax[q] > hi)] for q in (k, fine))
        self.k, self.hump = k, humps = _on_humps(y, k, self.hz, sigma)
        for q in humps.values():                          # angedeutete Linien auf breiten sind Rauschen
            fine = fine[np.abs(fine - q[0]) > q[2] / 2]
        k = self.k
        v = [humps[i][:2] if i in humps else _vertex(y, i) for i in k]
        self.pos, self.h = np.array([_ppm(ax, q) * sf for q, _ in v]), np.array([x for _, x in v])
        fine = np.setdiff1d(fine, k)                      # angedeutete Linien: Schultern, nicht aufgelöste Kopplungen
        self.fpos, self.fh = ax[fine] * sf, y[fine]
        self.out = []

    def classify(self, g):
        """Klasse erster Ordnung der Linien g oder None. Eindeutig nur, wenn alle J ≤ J_MAX_HZ sind, eine schwächere
        Außenlinie (q neben d: ein Drittel) sichtbar wäre, keine Linie eine angedeutete Aufspaltung trägt und freistehende
        Linien gleich breit sind."""
        pos, h = self.pos[g], self.h[g]
        r = hoye(pos, h, self.ptol)
        if r is None or r[1] and max(r[1]) > J_MAX_HZ or g.size > 1 and h[[0, -1]].min() / 3 < 3 * self.s:
            return None
        if self.fpos.size:
            j = np.argmin(np.abs(self.fpos[:, None] - pos[None, :]), axis=1)
            if np.any((np.abs(self.fpos - pos[j]) <= SHOULDER_HZ) & (self.fh > SHOULDER_FRAC * h[j])):
                return None
        widths = []
        for i in g:
            if self.h[i] >= 20 * self.s:
                w = _half_width(self.y, self.k[i], max(3 * self.s, 0.01 * self.h[i])) * self.hz
                d = np.abs(pos - self.pos[i])
                if w and not np.any((d > 0) & (d <= 2 * w)):
                    widths.append(w)
        return r if len(widths) < 2 or max(widths) <= WIDTH_RATIO * min(widths) + 0.5 * self.hz else None

    def groups(self, g):
        """An Lücken > GROUP_GAP_HZ teilen."""
        return np.split(g, np.nonzero(-np.diff(self.pos[g]) > GROUP_GAP_HZ)[0] + 1) if g.size else []

    def _mirrored(self, g):
        """Ist das ganze Muster g spiegelbildlich (an einer Linie oder zwischen zweien)? Dann ist es ein Signal, auch wenn
        eine Linie unter der Schwelle blieb."""
        if g.size < 3:
            return False
        step = abs(self.ax[1] - self.ax[0])
        for c in {float(p + q) for p in self.pos[g] for q in self.pos[g]}:
            at = (self.ax[0] - (c - self.pos[g]) / self.sf) / step
            w = int(math.ceil(self.ptol / self.hz))
            if all(0 <= i < self.y.size and self.y[max(0, int(i) - w):int(i) + w + 2].max() >= 0.6 * h - 2 * self.s
                   for i, h in zip(at, self.h[g])):
                return True
        return False

    def _paired(self, g, rest):
        """Liegen weggelassene schwache Linien spiegelbildlich um g? Dann gehören sie dazu (AB-System mit Dacheffekt)."""
        if g.size < 2 or rest.size < 2:
            return False
        p, h = self.pos[rest], self.h[rest]
        s, q = np.abs(p[:, None] + p[None, :] - self.pos[g][0] - self.pos[g][-1]) <= 2 * self.ptol, h[:, None] / h[None, :]
        return bool(np.any(np.triu(s & (q > 0.5) & (q < 2), 1)))

    def _edge(self, i, st):
        """Rand des Signals: von der äußersten Linie i nach außen, bis 10 % ihrer Höhe (oder 3σ) erreicht sind oder y
        wieder steigt; höchstens SIG_MARGIN_HZ bzw. zwei Halbwertsbreiten."""
        j, n = self.k[i], int(max(SIG_MARGIN_HZ, 2 * self._outer_width(i, st)) / self.hz)
        y = self.y
        if j in self.hump:                                 # breite Linie: geglättet, sonst endete sie am nächsten Rauschen
            m, _h, fw, y = self.hump[j]
            j = int(round(m))
            q = i + st                                     # nächste Linie außerhalb der halben Höhe: dort beginnt ihr Signal
            while 0 <= q < self.k.size and st * (self.k[q] - j) <= fw / 2:
                q += st
            if 0 <= q < self.k.size:
                other = self.k[q] in self.hump
                end = (self.k[q] + j) // 2 if other else int(round((self.ax[0] - self._edge(q, -st)) / abs(self.ax[1] - self.ax[0])))
                n = min(n, max(1, st * (end - j)))
        stop, low = max(3 * self.s, 0.1 * self.h[i]), y[j]
        for q in range(1, n + 1):
            if not 0 < j + st * q < self.y.size - 1:
                break
            v = y[j + st * q]
            low = min(low, v)
            if v <= stop or v > low + 3 * self.s:
                break
        return float(self.ax[min(max(j + st * q, 0), self.y.size - 1)])

    def _reach(self, i):
        """Bereich (lo, hi in ppm) um die breite Linie i, bis die geglättete Kurve klar unter null fällt (3σ des Mittels):
        dahinter ist es verbogene Basislinie, kein Signal."""
        m, _h, fw, v = self.hump[self.k[i]]
        c, low = int(round(m)), np.nonzero(v < -3 * self.s / math.sqrt(fw // 4 | 1))[0]
        a, b = low[low < c], low[low > c]
        return float(self.ax[b[0] if b.size else -1]), float(self.ax[a[-1] if a.size else 0])

    def _ground(self, g):
        """Untergrund des Signals g (Flanke eines hohen Nachbarn): höheres der beiden Täler bis zur nächsten höheren
        Stelle, frei stehend null."""
        a, b, top = self.k[g].min(), self.k[g].max(), self.h[g].max()
        left, right = self.y[:a + 1], self.y[b:]
        i, j = np.nonzero(left > 1.01 * top)[0], np.nonzero(right > 1.01 * top)[0]
        return max(0.0, min(left[i[-1]:].min() if i.size else 0.0, self.y[a]),
                   min(right[:j[0] + 1].min() if j.size else 0.0, self.y[b]))

    def _outer_width(self, i, st, ground=0.0):
        """Halbwertsbreite (Hz) der äußersten Linie i = 2 × Abstand bis zur halben Höhe (über `ground`) auf der Außenseite."""
        if self.k[i] in self.hump:
            return self.hump[self.k[i]][2] * self.hz
        j = k = self.k[i]
        while 0 < k < self.y.size - 1 and self.y[k] > (self.y[j] + ground) / 2:
            k += st
        return 2 * abs(k - j) * self.hz

    def emit(self, g, r, dropped=0):
        hi, lo = self._edge(g[0], -1), self._edge(g[-1], 1)
        if r:
            name, js, lines = r
            shift = float((lines.min() + lines.max()) / 2 / self.sf)   # Mitte des Musters (äußere Linien)
        else:
            name, js, lines, shift = "m", [], self.pos[g], (lo + hi) / 2
        b = self._ground(g)
        self.out.append(dict(lo=lo, hi=hi, shift=shift, mult=name, J=js, lines=sorted(float(p / self.sf) for p in lines),
                             height=float(self.h[g].max()), dropped=dropped,
                             margin=max(SIG_MARGIN_HZ, SIG_MARGIN_FWHM * self._outer_width(g[0], -1, b),
                                        SIG_MARGIN_FWHM * self._outer_width(g[-1], 1, b))))
        if g.size == 1 and self.k[g[0]] in self.hump:
            self.out[-1].update(wide=True, reach=self._reach(g[0]))

    def _rest(self, g, used, depth):
        """Weggelassene schwache Linien außerhalb des Musters: eigene Signale; am Fuß (≤ SIG_MARGIN_HZ, < FOOT_FRAC der
        Höhe) nicht. -> Zahl der Linien am Fuß und zwischen den Musterlinien (stehen als Hinweis am Signal)."""
        r = np.setdiff1d(g, used)
        if not r.size:
            return 0
        far = np.abs(self.pos[r][:, None] - self.pos[used][None, :]).min(1) > SIG_MARGIN_HZ
        own = (far | (self.h[r] >= FOOT_FRAC * self.h[used].max())) & ((r < used.min()) | (r > used.max()))
        for side in (r[own & (r < used.min())], r[own & (r > used.max())]):
            for q in self.groups(side):
                self.run(q, depth + 1)
        return int((~own).sum())

    def run(self, g, depth=0):
        top, tried = self.h[g].max(), []
        for cut in LINE_CUTS:                              # erst alle Linien, dann ohne immer stärkere Nebenlinien
            u = g[self.h[g] >= cut * top]
            parts = self.groups(u)
            if len(parts) > 1:                             # die Kette hing nur an schwachen Linien
                for q in parts + self.groups(np.setdiff1d(g, u)):
                    self.run(q, depth + 1)
                return
            if not tried or u.size < tried[-1].size:
                tried.append(u)
                r = None if self._paired(u, np.setdiff1d(g, u)) else self.classify(u)
                if r:
                    return self.emit(u, r, self._rest(g, u, depth))
        u = tried[min(1, len(tried) - 1)]
        if self._paired(u, np.setdiff1d(g, u)):            # schwache Außenlinien eines AB-Systems gehören zum „m“
            u = tried[0]
        if u.size > 1 and depth < 12:                      # kein Muster: an einer deutlich größten Lücke teilen
            d = -np.diff(self.pos[u])
            i = int(np.argmax(d))
            if d[i] >= SPLIT_HZ and not np.any(np.delete(d, i) * 1.3 > d[i]) and not self._mirrored(u) and (
                    d[i] >= SPLIT_FAR_HZ or self.classify(u[:i + 1]) or self.classify(u[i + 1:])):
                mid = self.pos[u][i:i + 2].mean()
                self.run(g[self.pos[g] > mid], depth + 1)
                self.run(g[self.pos[g] < mid], depth + 1)
                return
        self.emit(u, None, self._rest(g, u, depth))


def line_list(y, ax, sf, sigma=None, exclude=(), aq=None):
    """Linien eines Spektrums ohne Annahme über Kopplungen (Peakvorschlag anderer Kerne): dieselbe Liniensuche wie
    `multiplets` (≥ 6σ, Abheben ≥ max(6σ, 5 % der Höhe), breite Linie = eine Linie, keine Abschneide-Wellen), aber ohne
    Gruppen und Klassen. -> [(ppm, Höhe)] nach fallender Lage. Alle Maxima ab 5σ (`carbon_peaks`) wären bei hohem S/N
    Hunderte auf den Füßen der Linien."""
    y, ax = np.asarray(y, float), np.asarray(ax, float)
    q = _Lines(y, ax, sf, noise(y) if sigma is None else sigma, exclude, aq)
    return sorted(((float(p / sf), float(h)) for p, h in zip(q.pos, q.h)), reverse=True)


def signal_ranges(y, ax, sf, ms, exclude=()):
    """Integralbereich je Signal: lo–hi, je Seite um m["margin"] (Hz, sonst SIG_MARGIN_HZ) erweitert, höchstens bis zur
    Mitte der Lücke zum Nachbarn, bis m["reach"] (breite Linie) und bis zu den Bereichen `exclude` (ppm, Lösungsmittel).
    Setzt int_lo, int_hi und area = Fläche über der Sehne (Intensität · ppm; die Sehne nimmt einem kleinen Signal die Flanke
    des großen Nachbarn). -> Liste nach fallender Lage."""
    ms = sorted(ms, key=lambda m: -(m["hi"] + m["lo"]))
    for i, m in enumerate(ms):
        mg = m.get("margin", SIG_MARGIN_HZ) / sf
        hi, lo = m["hi"] + mg, m["lo"] - mg
        for q in ms[:i]:                                   # alle, nicht nur der nächste: Linie auf einer breiten Linie
            hi = min(hi, max(m["hi"], (q["lo"] + m["hi"]) / 2))
        for q in ms[i + 1:]:
            lo = max(lo, min(m["lo"], (q["hi"] + m["lo"]) / 2))
        lo, hi = max(lo, float(ax[-1])), min(hi, float(ax[0]))
        if m.get("reach"):
            lo, hi = max(lo, min(m["reach"][0], m["lo"])), min(hi, max(m["reach"][1], m["hi"]))
        for a, b in exclude:
            lo, hi = (max(lo, b) if b <= m["lo"] else lo), (min(hi, a) if a >= m["hi"] else hi)
        seg = y[(ax >= lo) & (ax <= hi)]
        chord = max(0.0, min(seg[0], seg[-1])) if seg.size else 0.0
        m.update(int_lo=float(lo), int_hi=float(hi), area=float((seg - chord).sum() * abs(ax[1] - ax[0])))
    return ms


def multiplets(y, ax, sf, sigma=None, exclude=(), aq=None):
    """Automatische ¹H-Signale (Vorschlag): Linien ≥ 6σ, die sich um ≥ max(6σ, 5 % ihrer Höhe) abheben, ohne die Bereiche
    `exclude` (ppm, Lösungsmittel); Gruppen mit Lücken ≤ 18 Hz; Klasse erster Ordnung nach Hoye, notfalls ohne Nebenlinien
    bis 15 % der stärksten Linie; sonst an einer deutlich größten Lücke teilen, sonst „m“. -> [dict(lo, hi, shift, mult, J,
    lines, height, dropped, int_lo, int_hi, area)] nach fallender Lage; shift = Mitte des Musters bzw. Bereichsmitte bei
    „m“; J in Hz absteigend; dropped = Nebenlinien am Signal, die nicht im Muster sind; wide = breite Linie, Lage aus
    `_hump`. aq (Dauer des FID in s): Wellen eines abgeschnittenen FID sind keine Linien."""
    y, ax = np.asarray(y, float), np.asarray(ax, float)
    q = _Lines(y, ax, sf, noise(y) if sigma is None else sigma, exclude, aq)
    for g in q.groups(np.arange(q.pos.size)):
        q.run(g)
    return signal_ranges(y, ax, sf, q.out, exclude)


def area_floor(ms, frac=AREA_MIN):
    """Signale unter `frac` der größten Fläche weglassen -> (übrige, Zahl der weggelassenen)."""
    top = max((m["area"] for m in ms), default=0.0)
    keep = [m for m in ms if m["area"] >= frac * top]
    return keep, len(ms) - len(keep)


def _lines_in(y, ax, lo, hi, thr, rise, ripple=None):
    """Linien im Bereich lo–hi ppm über `thr`, die sich um `rise` (und FINE_PROM) abheben; der Bereichsrand zählt als Null.
    ripple = (hz je Punkt, σ, aq, hohe Linien): ohne die Wellen eines abgeschnittenen FID."""
    sel = np.nonzero((ax >= lo) & (ax <= hi))[0]
    if sel.size < 3:
        return sel[:0]
    k, up = _signal_lines(np.concatenate([[0.0], y[sel], [0.0]]), thr, FINE_PROM, rise)
    ok = (k > 1) & (k < sel.size)
    k, up = k[ok] - 1 + sel[0], up[ok]
    return k if ripple is None else _no_ripple(y, k, up, rise, *ripple)


def pattern_in_range(y, ax, lo, hi, sf, thr, sigma=None, aq=None):
    """Bereich lo–hi (ppm) und Schwelle vom Nutzer: Linien darin über `thr` als ein Muster erster Ordnung; zuerst nur
    Linien, die sich um 6σ abheben, ohne Muster auch flacher getrennte (4σ, 3σ). -> dict(lo, hi, shift, mult, J, lines);
    nichts Eindeutiges: „m“ über den Bereich mit den Linien ab 6σ; None ohne Linie. aq wie `multiplets`."""
    y, ax = np.asarray(y, float), np.asarray(ax, float)
    lo, hi = sorted((lo, hi))
    s, first = noise(y) if sigma is None else sigma, None
    rip = (abs(ax[1] - ax[0]) * sf, s, aq, signal_lines(y, LINE_NSIG * s, LINE_PROM)) if aq else None
    for q in (LINE_NSIG, 4.0, 3.0):
        k = _lines_in(y, ax, lo, hi, max(float(thr), q * s), q * s, rip)
        if not k.size:
            continue
        k, humps = _on_humps(y, k, abs(ax[1] - ax[0]) * sf, s)
        v = [humps[i][:2] if i in humps else _vertex(y, i) for i in k]
        pos = np.array([_ppm(ax, i) * sf for i, _ in v])
        first = pos if first is None else first
        r = hoye(pos, [h for _, h in v], HOYE_PTOL_HZ + 1.5 * abs(ax[1] - ax[0]) * sf)
        if r is not None:
            return dict(lo=lo, hi=hi, shift=float((r[2].min() + r[2].max()) / 2 / sf), mult=r[0], J=r[1],
                        lines=sorted(float(p / sf) for p in r[2]), wide=k.size == 1 and bool(humps))
    if first is None:
        return None
    return dict(lo=lo, hi=hi, shift=(lo + hi) / 2, mult="m", J=[], lines=sorted(float(p / sf) for p in first))


def solvent_windows(nucleus, solvent, sf, found):
    """Bereiche (ppm) um die einzelnen Linien des Restsignals bei `found` (Mitte des Musters) und der weiteren Zeilen der
    Tabelle; [] ohne geprüftes Muster. Nur die Linien, nicht das ganze Muster: ein Signal der Verbindung dazwischen bleibt."""
    key = IMP.solvent_key(solvent)
    if found is None or (nucleus, key) not in SOLVENT_HW:
        return []
    w = SOLVENT_LINE_HZ[nucleus]
    weights, j = SOLVENT_PATTERN.get((nucleus, key), ((1,), 0.0))
    n = len(weights)
    if n == 1:
        w += SOLVENT_HW[(nucleus, key)]
    return [(found + ((i - (n - 1) / 2) * j - w) / sf, found + ((i - (n - 1) / 2) * j + w) / sf) for i in range(n)]


def carbon_peaks(y, ax, sf, sigma, windows=(), clean=True):
    """Peakliste (¹³C u. a.) ab 5σ ohne die Linien des Lösungsmittels. clean: nur das höchste Maximum in ±PEAK_NMS_HZ und am
    Fuß einer Linie (in ±FOOT_HZ eine ≥ FOOT_X-mal höhere) nur, was sich um 5σ abhebt; der Rest ist meist Rauschen auf der
    Flanke. -> ([(ppm, Höhe)], Zahl der so weggelassenen Maxima, Zahl der Maxima im Lösungsmittel)."""
    y, hz = np.asarray(y, float), abs(ax[1] - ax[0]) * sf
    thr = PEAK_NSIG * sigma
    every = peaks(y, ax, thr)
    free = [p for p in every if not any(lo <= p[0] <= hi for lo, hi in windows)]
    if not clean:
        return free, 0, len(every) - len(free)
    out = peaks(y, ax, thr, exclude=windows, nms=max(1, int(round(PEAK_NMS_HZ / hz))))
    up, w, keep = signal_lines(y, thr, 0.0, thr), int(round(FOOT_HZ / hz)), []
    for x, h in out:
        i = int(round((ax[0] - x) / abs(ax[1] - ax[0])))
        if np.any(np.abs(up - i) <= 1) or y[max(0, i - w):i + w + 1].max() < FOOT_X * h:
            keep.append((x, h))
    return keep, len(free) - len(keep), len(every) - len(free)


def class_letters(mult):
    """„dt“ -> [d, t]; „p“/„hept“ -> [p]/[hept]; s/m/unbekannt -> None. Gemischte Klassen nur aus d/t/q/p, höchstens fünf
    Buchstaben (Vokabular des Berichts, `nmr_report`)."""
    if mult in LETTER_N:
        return [mult]
    return list(mult) if re.fullmatch(r"[dtqp]{1,5}", mult or "") else None


def _pattern_sets(lets, js):
    """Linien erster Ordnung (Hz relativ zur Mitte, Gewichte) je Zuordnung J ↔ Buchstabe; Linien < 0.5 Hz auseinander
    zusammengelegt (Gewichte addiert). -> [(Lagen, Gewichte)]."""
    out = []
    for perm in set(itertools.permutations(range(len(lets)))):
        pos, w = np.zeros(1), np.ones(1)
        for let, k in zip(lets, perm):
            n = LETTER_N[let]
            pos = (pos[:, None] + ((np.arange(n + 1) - n / 2) * js[k])[None, :]).ravel()
            w = (w[:, None] * np.array([math.comb(n, i) for i in range(n + 1)], float)[None, :]).ravel()
        o = np.argsort(pos)
        pos, w = pos[o], w[o]
        cut = np.nonzero(np.diff(pos) > 0.5)[0] + 1
        mp = np.array([g.mean() for g in np.split(pos, cut)])
        mw = np.array([g.sum() for g in np.split(w, cut)])
        if not any(len(mp) == len(q) and np.allclose(mp, q) for q, _ in out):
            out.append((mp, mw))
    return out


def pattern_lines(mult, js):
    """Linienlagen erster Ordnung (Hz relativ zur Mitte) für jede Zuordnung J ↔ Buchstabe (dt/td … ist im Text nicht
    festgelegt); zusammenfallende Linien (< 0.5 Hz) zusammengelegt. -> [numpy-Feld]."""
    lets = class_letters(mult)
    if not lets or len(lets) != len(js):
        return []
    return [p for p, _ in _pattern_sets(lets, list(js))]


def _fwhm_hz(y, k, i0, i1, hzpt, rise=np.inf):
    """Halbwertsbreite (Hz) des Maximums k, nur innerhalb i0…i1 gesucht. Steigt y auf dem Weg nach außen vor der halben
    Höhe wieder um mehr als `rise` an (Tal zu einer Nachbarlinie, Welle), ist die Breite nicht bestimmbar: 0."""
    half = y[k] / 2
    width = 0
    for step in (-1, 1):
        i, low = k, y[k]
        while i0 < i < i1 and y[i] > half:
            i += step
            low = min(low, y[i])
            if y[i] > low + rise:
                return 0.0
        width += abs(i - k)
    return width * hzpt


def _match(obs, hgt, sets, lo_hz, hi_hz, tol, top):
    """Alle Lagen eines Musters im Bereich: jede Linie ein Maximum in ±tol, Höhen passen zu den Gewichten (jede
    ≥ FIT_HMIN × erwartet, gemessen an der stärksten Linie des Musters), stärkste Linie ≥ FIT_TOP × stärkstes Maximum im
    Bereich (sonst Rippel/Basislinienwellen). -> [(Höhe der stärksten Linie, Abweichung², Indizes der Linien)]."""
    sols = []
    for pos, w in sets:
        if len(pos) > len(obs):
            continue
        for c in np.arange(lo_hz - pos.min(), hi_hz - pos.max() + 1e-9, 0.1):
            d = np.abs((c + pos)[:, None] - obs[None, :])
            j = d.argmin(1)
            dm = d[np.arange(len(pos)), j]
            if not (dm <= tol).all() or len(set(j)) != len(pos):
                continue
            h = hgt[j]
            r = int(np.argmax(h))
            if h[r] < FIT_TOP * top or np.any(h / h[r] < FIT_HMIN * w / w[r]):
                continue
            sols.append((float(h[r]), float((dm ** 2).sum()), tuple(sorted(j))))
    return sols


def fit_pattern(y, ax, lo, hi, sf, mult, js, thr, sigma=None):
    """Vorgegebenes Muster (Klasse + J in Hz, Nutzerentscheidung) im Bereich lo–hi ppm suchen: Mitte im Raster 0.1 Hz,
    jede Linie braucht ein Maximum > thr in ±max(0.5 Hz, 2 Punkte), Höhen wie erster Ordnung (`_match`), alle Linien im
    Bereich; „s“ = genau eine Linie. Zusätzlich Durchläufe, in denen die kleinsten J (Linien nicht trennbar) weggelassen
    sind; δ dann aus den äußeren aufgelösten Linien, diese J stehen in `unmeasured`
    („eingegeben, nicht gemessen“). Ein J darf nur weg, wenn es nicht größer als die Halbwertsbreite jeder Musterlinie
    ist. Es gewinnt die Lösung mit den wenigsten weggelassenen J, darunter die mit der stärksten Linie. Mehrdeutig: eine
    andere Lösung > 2 Hz daneben mit gleich vielen weggelassenen J (unabhängig von der Höhe) oder mit mehr weggelassenen J
    und ≥ FIT_AMBIG der Höhe. -> (dict(shift = Mitte des Musters, lines, unmeasured, notes, dazu die Eingabe lo, hi,
    mult, J für `nmr_report.signal_of`), None) oder (None, Grund). Das Ergebnis ist ein Vorschlag (Status im Signal).
    sigma: Rauschen, damit „s“ auch eine breite Linie mit Rauschmaxima darauf ist (`_hump`)."""
    js = [float(j) for j in js]
    y, ax = np.asarray(y, float), np.asarray(ax, float)
    lo, hi = sorted((lo, hi))
    if mult == "s" and not js:                             # Singulett: genau eine Linie ≥ FIT_TOP der stärksten
        k = _lines_in(y, ax, lo, hi, thr, thr)
        k = k[y[k] >= FIT_TOP * y[k].max()] if k.size else k
        k, humps = _on_humps(y, k, abs(ax[1] - ax[0]) * sf, sigma) if sigma else (k, {})
        if k.size != 1:
            return None, T("b2nmr_fit_lines") if not k.size else T("b2nmr_fit_ambiguous", mult=mult)
        x = _ppm(ax, humps[int(k[0])][0] if humps else _vertex(y, int(k[0]))[0])
        return dict(shift=x, lines=[x], unmeasured=[], notes=[], lo=lo, hi=hi, mult=mult, J=js, wide=bool(humps)), None
    lets = class_letters(mult)
    if not lets or len(lets) != len(js):
        return None, T("b2nmr_fit_class", mult=mult or "–", n=len(js))
    i0, i1 = sorted(int(np.argmin(np.abs(ax - v))) for v in (lo, hi))
    mx = _maxima(y, i0, i1)
    mx = mx[y[mx] > thr]
    if not mx.size:
        return None, T("b2nmr_fit_lines")
    obs = np.array([_ppm(ax, _vertex(y, k)[0]) for k in mx]) * sf
    hgt = y[mx]
    hzpt = abs(ax[1] - ax[0]) * sf
    tol0 = max(FIT_PTOL_HZ, 2 * hzpt)
    fw = np.array([_fwhm_hz(y, int(k), i0, i1, hzpt, thr) for k in mx])   # Halbwertsbreite je Maximum
    order = sorted(range(len(js)), key=lambda i: js[i])
    sols = []                                             # alle Durchläufe sammeln, dann vergleichen
    for nd in range(len(js) + 1):
        drop = order[:nd]
        keep = [i for i in range(len(js)) if i not in drop]
        sets = _pattern_sets([lets[i] for i in keep], [js[i] for i in keep]) if keep else [(np.zeros(1), np.ones(1))]
        tol = tol0 + 0.5 * sum(LETTER_N[lets[i]] * js[i] for i in drop)
        for h, q, idx in _match(obs, hgt, sets, lo * sf, hi * sf, tol, hgt.max()):
            if nd and js[drop[-1]] > fw[list(idx)].min():   # weggelassenes J muss in jeder Musterlinie verschwinden
                continue
            sols.append((h, nd, q, idx))
    if sols:
        mid = lambda o: (obs[list(o[3])].min() + obs[list(o[3])].max()) / 2   # noqa: E731
        nd0 = min(o[1] for o in sols)                     # weniger weggelassene J werden nie überstimmt
        best = min((o for o in sols if o[1] == nd0), key=lambda o: (-o[0], o[2]))
        if any(abs(mid(o) - mid(best)) > 2 and (o[1] == nd0 or o[0] >= FIT_AMBIG * best[0]) for o in sols):
            return None, T("b2nmr_fit_ambiguous", mult=mult)
        lines = obs[list(best[3])]
        keep = order[best[1]:]
        # gemessen ist ein J nur, wenn seine Linien im Muster getrennt geblieben sind: legt `_pattern_sets` sie zusammen
        # (< 0.5 Hz), hat das Muster ohne dieses J nicht weniger Linien -> nicht gemessen (unabhängig von der Breite)
        merged = [i for i in keep if min(len(p) for p, _ in _pattern_sets([lets[j] for j in keep],
                                                                           [js[j] for j in keep]))
                  <= max((len(p) for p, _ in _pattern_sets([lets[j] for j in keep if j != i],
                                                           [js[j] for j in keep if j != i]))
                         if len(keep) > 1 else [1])]
        un = sorted((js[i] for i in order[:best[1]] + merged), reverse=True)
        notes = [T("b2nmr_fit_unresolved", j=", ".join(f"{j:g}" for j in un))] if un else []
        return dict(shift=float(mid(best) / sf), lines=sorted(float(v / sf) for v in lines), unmeasured=un,
                    notes=notes, lo=lo, hi=hi, mult=mult, J=js), None
    return None, T("b2nmr_fit_none", mult=mult)


def first_order_width(mult, js):
    """Breite eines Musters erster Ordnung in Hz (Σ nₖ·Jₖ); unbekannte Klasse: Σ J."""
    lets = class_letters(mult)
    if lets and len(lets) == len(js):
        return float(sum(LETTER_N[k] * j for k, j in zip(lets, js)))
    return float(sum(js))


def round_h(x):
    """nH auf ganze Kerne (Integral × Normierung)."""
    if not np.isfinite(x):
        raise ValueError(T("b2nmr_norm_zero"))
    return int(math.floor(x + 0.5))


# ---------------------------------------------------------------------------- Unified Scale (X-Kerne)
# Ξ in % und Bezugssubstanz: Harris et al., Pure Appl. Chem. 2001, 73, 1795 (Tab. 1, 2, 4) und 2008, 80, 59 (Anhang 1),
# beide maschinell gelesen und zeichengleich; nur solche Werte stehen hier.
XI = {"1H": 100.000000, "2H": 15.350609, "6Li": 14.716086, "7Li": 38.863797, "11B": 32.083974, "13C": 25.145020,
      "15N": 10.136767, "17O": 13.556457, "19F": 94.094011, "23Na": 26.451900, "27Al": 26.056859, "29Si": 19.867187,
      "31P": 40.480742, "51V": 26.302948, "77Se": 19.071513, "103Rh": 3.186447, "113Cd": 22.193175, "117Sn": 35.632259,
      "119Sn": 37.290632, "125Te": 31.549769, "195Pt": 21.496784, "199Hg": 17.910822, "207Pb": 20.920599}
XI_REF = {"1H": "Me4Si", "2H": "(CD3)4Si", "6Li": "LiCl (D2O)", "7Li": "LiCl (D2O)", "11B": "BF3·Et2O (CDCl3)", "13C": "Me4Si",
          "15N": "MeNO2", "17O": "D2O", "19F": "CCl3F", "23Na": "NaCl (D2O)", "27Al": "Al(NO3)3 (D2O)", "29Si": "Me4Si",
          "31P": "85% H3PO4", "51V": "VOCl3", "77Se": "Me2Se", "103Rh": "Rh(acac)3", "113Cd": "Me2Cd", "117Sn": "Me4Sn",
          "119Sn": "Me4Sn", "125Te": "Me2Te", "195Pt": "Na2PtCl6 (D2O)", "199Hg": "Me2Hg", "207Pb": "Me4Pb"}
XI_15N_NH3 = 10.132912           # ¹⁵N auf der NH3-Skala (flüssig, extern; Tab. 4), Wahl des Nutzers
XI_SCALES = {"15N": {"NH3": (XI_15N_NH3, "liquid NH3"), "MeNO2": (XI["15N"], "MeNO2")}}   # Kerne mit zwei üblichen Skalen
XI_RATIO_TOL = 2e-5              # BF1_X/BF1_H muss Ξ/100 auf 2e-5 treffen (gleicher Magnet; 4/9 echte Paare scheiterten)


def xi_of(nucleus, scale=None):
    """-> (Ξ in %, Bezugssubstanz) der Skala; (None, "") ohne belegten Wert oder solange bei zwei üblichen Skalen (¹⁵N)
    keine gewählt ist."""
    if nucleus in XI_SCALES:
        return XI_SCALES[nucleus].get(scale, (None, ""))
    return XI.get(nucleus), XI_REF.get(nucleus, "")


def unified_shift(nucleus, bf_x, bf_h, ref_h, xi=None, at=0.0):
    """Verschiebung der unkalibrierten X-Achse (SF = BF1_X) auf die Unified Scale über ein referenziertes ¹H desselben
    Magneten: ν(TMS) = BF1_H·(1 − ref_H·1e-6) (ref_H = bestätigte Verschiebung der ¹H-Achse), ν_ref(X) = Ξ/100·ν(TMS),
    δ(x) = x·BF1_X/ν_ref + (BF1_X/ν_ref − 1)·1e6 für eine Stelle x der unkalibrierten Achse. Die Achse wird nur verschoben:
    genau ist die Verschiebung bei x = at; daneben fehlt (x − at)·(BF1_X/ν_ref − 1), unter 0.001 ppm außer bei ¹⁵N gegen
    MeNO2 (BF1 steht dort auf der NH3-Skala: 0.04 ppm je 100 ppm).
    ValueError mit Meldung, wenn Ξ nicht doppelt belegt ist oder BF1_X/BF1_H zu keiner Skala des Kerns passt (anderer
    Magnet). Der Magnet wird an allen Skalen geprüft: BF1 folgt der des Geräts, nicht der gewählten."""
    xi = XI.get(nucleus) if xi is None else xi
    if xi is None:
        raise ValueError(T("nmr_xi_none", nuc=nucleus))
    known = {xi, XI.get(nucleus, xi)} | {v for v, _ in XI_SCALES.get(nucleus, {}).values()}
    if min(abs(bf_x / bf_h - v / 100) for v in known) > XI_RATIO_TOL:
        raise ValueError(T("nmr_xi_ratio", r=f"{bf_x / bf_h:.7f}", xi=f"{xi / 100:.7f}"))
    k = bf_x / (xi / 100 * bf_h * (1 - ref_h * 1e-6)) - 1
    return k * 1e6 + at * k
