"""
elucida/tabs/nmr_web2d.py - eigene 2D-NMR-Spektren auf der Auswertungsseite (Teil von `nmr_web.Api`).

Zeigt genau, was die SI-Abbildung druckt (`nmr_view.NMR2DView`): dieselben Höhenlinien, Spuren, Kreuzsignale und Farben,
gespeichert in `s["view2d"]`. Kreuzsignale stehen dort auf den unkalibrierten Achsen, wie die Signale der 1D-Spektren.
"""
from __future__ import annotations

import numpy as np

from elucida.app.i18n import T
from elucida.core import nmr_place as PLACE
from elucida.tabs import nmr as NMR


def is_plane(s):
    return s is not None and s.get("source") == "bruker" and s.get("kind", "1D") != "1D"


def segments(d, levels):
    """Höhenlinien der Matrix als float32: je Höhe die Zahl der Werte, dann alle Strecken x0, y0, x1, y1 in Punkten."""
    import contourpy
    gen = contourpy.contour_generator(z=np.asarray(d, float), line_type=contourpy.LineType.ChunkCombinedOffset)
    out = []
    for lv in levels:
        (pts,), (off,) = gen.lines(float(lv))
        if pts is None or len(pts) < 2:
            out.append(np.zeros(0, np.float32))
            continue
        keep = np.ones(len(pts) - 1, bool)
        keep[np.asarray(off[1:-1], int) - 1] = False       # kein Strich von einer Linie zur nächsten
        out.append(np.hstack([pts[:-1][keep], pts[1:][keep]]).astype(np.float32).ravel())
    return np.concatenate([np.array([o.size for o in out], np.float32), *out])


class PlaneApi:
    """Befehle für 2D. `self.tab` ist der NMR-Tab; Lesen über `ctx2`, Ändern über seine Methoden."""

    def ctx2(self, id=None):
        """-> (Spektrum, Matrix und Kerne, F2-Achse, F1-Achse, Hinweise zur Kalibrierung). id: das Spektrum, nach dem die
        Seite fragt (beim Wechsel kurz noch das vorige), sonst das gewählte."""
        s = self.tab.current() if id is None else next((x for x in self.tab.st["spectra"] if self._ids.get(x["uid"]) == id), None)
        if not is_plane(s):
            raise ValueError(T("nmrw_no_spectrum"))
        ds = self.tab.raw_2d_ds(s)
        return (s, ds, *self.tab.axes_2d(s, ds))

    @staticmethod
    def _level(s, ds):
        from elucida.tabs.nmr_view import base_level
        if "base" not in ds:                               # Median über die ganze Matrix: je Satz einmal
            ds["base"], ds["noise"] = base_level(ds["data"])
        return float((s.get("view2d") or {}).get("level") or ds["base"])

    def plane(self):
        """Das gewählte 2D als `Document2DInfo` der Seite, dazu `el`: Achsen, Darstellung, Freigabe."""
        from elucida.tabs.nmr_view import SHOW2D_DEFAULT
        tab = self.tab
        s, ds, ax2, ax1, cal = self.ctx2()
        v2, refs, level = s.get("view2d") or {}, tab.refs_2d(ds), self._level(s, ds)
        r2, r1 = (r or 0.0 for r in refs)
        show = v2.get("traces", SHOW2D_DEFAULT["traces"])
        lims = tab.range_2d(s, ds, ax2, ax1)
        sides = []
        for hit, nuc in zip(tab.sides_2d(ds) if show == "1d" else (None, None), (ds["nuc2"], ds["nuc1"])):
            if hit is None:
                sides.append(None)
                continue
            x, d1, c, ref = hit
            ax, lim = d1["ax"] + ref, lims[len(sides)]
            sides.append(dict(id=self._id(x["uid"]), name=self.name(x), firstPpm=float(ax[0]), deltaPpm=float(ax[1] - ax[0]),
                              points=int(ax.size), revision=self._facts(x, c)["n"], top=tab.trace_top(x, d1, c["y"], ax, lim)))
        why = tab.own2d_release(s)
        n = tab.spectra().index(s) + 1
        return dict(
            id=self._id(s["uid"]), name=self.name(s), path="", nuclei=[ds["nuc2"], ds["nuc1"]],
            solvent=NMR.solvent_text(s.get("solvent") or ""), frequenciesMhz=[float(ds["bf2"]), float(ds["bf1"])],
            points=[int(ax2.size), int(ax1.size)], firstPpm=[float(ax2[0]), float(ax1[0])],
            deltaPpm=[float(ax2[1] - ax2[0]), float(ax1[1] - ax1[0])], noise=float(ds["noise"]),
            max=float(np.abs(ds["data"]).max()), signed=bool(ds["data"].min() < -level),
            peaks=[dict(at=[p["x"] + r2, p["y"] + r1], atoms=[]) for p in v2.get("peaks") or ()],
            canUndo=len(tab.main._undo) > 1, canRedo=bool(tab.main._redo),
            el=dict(uid=s["uid"], kind=s.get("kind") or "2D", look=self.look(s), look_own=bool(s.get("look")), level=level,
                    level_own=bool(v2.get("level")), digits=[2 if x == "1H" else 1 for x in (ds["nuc2"], ds["nuc1"])],
                    traces=show, sides=sides, range=[[float(q) for q in lim] for lim in lims], range_own=bool(v2.get("xlim")),
                    axes=[dict(nucleus=nuc, ok=r is not None, text=t) for nuc, r, t in zip((ds["nuc2"], ds["nuc1"]), refs, cal)],
                    nominal=bool(v2.get("nominal_ok")), peaks_ok=bool(v2.get("peaks_ok")),
                    notes=[T("nmr_2d_own") if ds["own"] else T("nmr_2d_2rr"), *ds["notes"]],
                    caption=f"<b>Figure S{n}</b>: " + NMR.caption_html(s, tab.blocks(), tab.compound_name()),
                    use=bool(s.get("si_use")), released=why is None,
                    why="" if why is None else T({"nmr_own_not_chosen": "nmrw_need_use", "nmr_2d_uncal_held": "nmrw_2d_need_ref"}
                                                 .get(why, why))))

    # Zeichenfläche (Namen wie in openNMRs api.ts)
    def do_contours(self, id, levels):
        from elucida.tabs.nmr_web import Later
        d = self.ctx2(id)[1]["data"]
        if not isinstance(levels, list) or len(levels) > 40:
            raise ValueError(T("nmrw_bad_command", cmd="contours"))
        levels = [float(v) for v in levels]
        return Later(lambda: segments(d, levels).tobytes())

    def do_projection_2d(self, id, dim, start, end, columns):
        """Höchster Betrag je Spalte (F2) bzw. Zeile (F1), wie die Spur der Abbildung ohne eigenes 1D."""
        from elucida.tabs.nmr_web import decimate
        ds = self.ctx2(id)[1]
        y = ds.setdefault("proj", {})
        if dim not in y:
            y[dim] = np.abs(ds["data"]).max(0 if dim == 0 else 1)
        return decimate(y[dim], start, end, columns).tobytes()

    # Kreuzsignale
    def _cross(self):
        s, ds, *_ = self.ctx2()
        r2, r1 = (r or 0.0 for r in self.tab.refs_2d(ds))
        return [dict(x=p["x"] + r2, y=p["y"] + r1) for p in (s.get("view2d") or {}).get("peaks") or ()]

    def _set_cross(self, items):
        """Neue Liste, nach δ in F2 fallend wie eine NMR-Zeile."""
        self.tab.cross_changed(sorted(items, key=lambda p: (-p["x"], -p["y"])))

    def do_cross_suggest(self, view):
        """Vorschlag im gezeigten Ausschnitt; ersetzt die Liste (ein Schritt zurück holt sie wieder)."""
        from elucida.tabs.nmr_view import block_view, cross_near
        s, ds, ax2, ax1, _ = self.ctx2()
        v = block_view(ds["data"], ax2, ax1, *view)
        got = [] if v is None else PLACE.cross_peaks(*v, 1.5 * self._level(s, ds), ds["nuc1"] == ds["nuc2"],
                                                     cross_near(ds["nuc2"], ds["nuc1"]))
        if not got:
            return self.told_now(T("nmrw_2d_none_found"))
        self._set_cross([dict(x=x, y=y) for x, y in got])

    def do_cross_add(self, at, radius):
        """Klick: höchster Betrag in ±radius Punkten. Unter der untersten Höhenlinie steht nichts zum Anklicken, dort kommt
        ein Hinweis statt eines Kreuzsignals auf Rauschen; liegt schon eines da, passiert nichts."""
        s, ds, ax2, ax1, _ = self.ctx2()
        k = [int(np.clip(round((float(p) - ax[0]) / (ax[1] - ax[0])), 0, ax.size - 1)) for p, ax in zip(at, (ax2, ax1))]
        (a, b), (c, d) = [(max(0, i - max(1, int(r))), i + max(1, int(r)) + 1) for i, r in zip(k, radius)]
        box = np.abs(ds["data"][c:d, a:b])
        i, j = np.unravel_index(int(box.argmax()), box.shape)
        if box[i, j] < self._level(s, ds):
            return self.told_now(T("nmrw_2d_no_signal"))
        new, old = dict(x=float(ax2[a + j]), y=float(ax1[c + i])), self._cross()
        if not any(abs(p["x"] - new["x"]) < 1.5 * abs(ax2[1] - ax2[0]) and abs(p["y"] - new["y"]) < 1.5 * abs(ax1[1] - ax1[0])
                   for p in old):
            self._set_cross(old + [new])

    def do_cross_remove(self, index):
        from elucida.tabs.nmr_web import pick
        old = self._cross()
        old.pop(pick(index, len(old)))
        self.tab.cross_changed(old)

    def do_cross_clear(self):
        if self._cross():
            self.tab.cross_changed([])

    def do_cross_confirm(self):
        self.ctx2()
        self.tab.confirm_cross()

    # Darstellung
    def do_plane_level(self, level=None):
        """Unterste Höhenlinie; None: Vorgabe (6σ, mindestens 3 % des höchsten Signals)."""
        s, ds, *_ = self.ctx2()
        if level is None:
            if (s.get("view2d") or {}).pop("level", None) is not None:
                self.tab.changed()
            return
        self._level(s, ds)
        top = float(np.abs(ds["data"]).max())
        self.tab.level_2d_changed(min(max(float(level), 2 * ds["noise"]), top))
        self.tab.changed()

    def do_plane_range(self, view=None):
        """Ausschnitt der Abbildung; None: automatisch."""
        s = self.ctx2()[0]
        if view is None:
            v2 = s.get("view2d") or {}
            if [v2.pop(k, None) for k in ("xlim", "ylim")] != [None, None]:
                self.tab.changed()
            return
        lims = [sorted((float(a), float(b)), reverse=True) for a, b in view]
        if any(a - b <= 0 for a, b in lims):
            raise ValueError(T("nmrw_bad_command", cmd="range"))
        self.tab.zoom_2d_changed(*lims)
        self.tab.changed()

    def do_plane_traces(self, show):
        from elucida.tabs.nmr_view import TRACES_2D
        self.ctx2()
        if show not in TRACES_2D:
            raise ValueError(T("nmrw_bad_command", cmd=show))
        self.tab.set_2d("traces", show)

    def do_plane_nominal(self, on):
        s = self.ctx2()[0]
        if bool((s.get("view2d") or {}).get("nominal_ok")) != bool(on):
            s.setdefault("view2d", {})["nominal_ok"] = bool(on)
            self.tab.changed()

