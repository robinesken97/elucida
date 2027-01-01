"""elucida/app/compare_fit.py - Vergleichsart „Strukturen überlagert“: Kristallstruktur gegen Rechnung oder zwei Verbindungen,
mit RMSD.

Die Geometrien kommen unverändert aus CIF und Ausgabe (`compare_geo`), Zuordnung und Überlagerung rechnet `core/superpose.py`. Was nicht
eindeutig zugeordnet werden kann, wird nicht überlagert; der Hinweis nennt den Grund. Alle Strukturen liegen auf der ersten."""
from __future__ import annotations

import csv
import html
import uuid
from pathlib import Path

import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.lines import Line2D
from PySide6.QtWidgets import QCheckBox, QComboBox, QGroupBox, QPushButton, QWidget

from elucida.app import comparison as CMP
from elucida.app import curve_colors as CCOL
from elucida.app.i18n import T
from elucida.app.welcome import formula_text
from elucida.app.style import make_form
from elucida.core import superpose as SUP
from elucida.core import tables as TBL
from elucida.core import tddft as X
from elucida.core import uvvis as core
from elucida.tabs import base as TABS
from elucida.tabs import xray as XRAY

NEAR = 0.3                                                  # Å: so viel näher gilt jede weitere Struktur beim Verdecken
ROD, ROD_H = 0.2, 0.1                                     # Stabdicke in Å (Gerüst, Bindung zu H)
FADE = 0.45                                                 # so viel heller sind die hintersten Stäbe
TOP = 0.11                                                  # Streifen für die Legende (Anteil der Höhe)


def num(v, d=3):
    return f"{core.round_half_up(v, d):.{d}f}"


class OverlayFigure(X.SimpleFigure):
    """Stabmodelle in einer Farbe je Struktur, in der Tiefe sortiert, nach hinten heller. mols: [dict(xyz, bonds, els, color, label)]."""

    def __init__(self, plt, cfg, mols, view, layout, fig):
        self.mols, self.view, self.sticks = mols, XRAY.orthonormalize(view), []
        super().__init__(plt, cfg, [], [], layout, fig=fig)

    def _plot(self, _sticks):
        self.ax.set_axis_off()
        self.ax.set_position([0, 0, 1, 1])
        self.spectra = []
        self.turn(self.view)

    def _fit_axes(self, *_a, **_k):
        self._own_texts()

    def turn(self, view):
        """Ansicht setzen und die Stäbe neu zeichnen (auch beim Drehen mit der Maus)."""
        self.view = XRAY.orthonormalize(view)
        for a in self.sticks:
            a.remove()
        self.sticks = []
        allp = np.concatenate([m["xyz"] for m in self.mols])
        mid = allp.mean(axis=0)
        r = [(m["xyz"] - mid) @ self.view.T for m in self.mols]
        flat = np.concatenate(r)
        lo, hi = flat.min(axis=0), flat.max(axis=0)
        W, H = self.fig.get_size_inches()
        k = min(W / (hi[0] - lo[0] + 1.2), H * (1 - TOP) / (hi[1] - lo[1] + 1.2))      # Zoll je Å
        cx, cy = (lo[:2] + hi[:2]) / 2
        self.ax.set_xlim(cx - W / k / 2, cx + W / k / 2)
        y0 = cy - H * (1 - TOP) / k / 2
        self.ax.set_ylim(y0, y0 + H / k)
        depth = (hi[2] - lo[2]) or 1.0
        rods = []
        for n, (m, p) in enumerate(zip(self.mols, r)):       # je Struktur dünner und etwas nach vorn: deckungsgleiche bleiben beide sichtbar
            thin, lift = max(0.35, 1.0 - 0.42 * n), NEAR * n
            for a, b in m["bonds"]:
                h = m["els"][a] in SUP.H or m["els"][b] in SUP.H
                mitte = (p[a] + p[b]) / 2
                rods += [(float((p[i][2] + mitte[2]) / 2) + lift, p[i][:2], mitte[:2], (ROD_H if h else ROD) * thin, m["color"]) for i in (a, b)]
        rods.sort(key=lambda s: s[0])
        for n, (z, p, q, thick, color) in enumerate(rods):
            lw = thick * k * 72
            far = FADE * min(1.0, max(0.0, (hi[2] - z) / depth))
            c = tuple(v + (1 - v) * far for v in to_rgb(color))
            d = q - p
            cut = min(0.5, 0.12 / (float(np.hypot(*d)) or 1.0))
            for (u, v), w, col in (((p + cut * d, q), lw + 1.6, "white"), ((p, p + 1.02 * d), lw, c)):
                self.sticks.append(self.ax.add_line(Line2D([u[0], v[0]], [u[1], v[1]], lw=w, color=col, solid_capstyle="butt", zorder=1 + 1e-3 * n)))
            self.sticks.append(self.ax.add_line(Line2D([p[0]], [p[1]], ls="none", marker="o", ms=lw, mew=0, color=c, zorder=1 + 1e-3 * n)))      # Gelenk

    def _legend(self, scale=1.0):
        handles = [Line2D([], [], color=m["color"], lw=3.0 * self.cfg.get("scale", 1.0), label=m["label"]) for m in self.mols]
        loc = self.layout.get("legend")
        size = core.legend_size(self.cfg) * scale
        self.legend = self.ax.legend(handles=handles, loc=tuple(loc) if loc else "upper center", ncols=1 if len(handles) > 3 else len(handles),
                                     fontsize=size, frameon=False, handlelength=1.4, borderaxespad=0.3, columnspacing=1.4)
        room = 2.4 * core.axis_title_size(self.cfg) / 72 * self.fig.dpi if self.cfg.get("letter") else 0.0       # Buchstabe des Felds oben links
        w, full = self.legend.get_window_extent(self._renderer()).width, self.fig.bbox.width - 2 * room
        if w > 0.98 * full and len(handles) > 1 and self.legend._ncols > 1:      # zu breit nebeneinander: untereinander
            self.legend.remove()
            self.legend = self.ax.legend(handles=handles, loc=tuple(loc) if loc else "upper right" if room else "upper left", fontsize=size, frameon=False, handlelength=1.4,
                                         borderaxespad=0.3)
        self.legend.set_draggable(True, use_blit=True, update="loc")

    def _place_legend(self):
        """Steht über den Molekülen, wo `turn` Platz lässt; gezogen bleibt sie, wo sie liegt."""


class FitTab(CMP.CompareTab):
    KIND = "geo"
    SI_PAGE = True
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, ymax=0.0, members=[], ready=False, with_h=False, show_h=False, mirror=False, rmsd=True, view=None)
    RESET_KEEP = CMP.CompareTab.RESET_KEEP + ("ready", "with_h", "mirror")
    CHECKS = ("with_h", "show_h", "mirror", "rmsd")
    _screen = False

    # -- Karten ----------------------------------------------------------------------------------------------------------
    def build_controls(self):
        if not self.st["ready"] and self.members():
            self._first_pair()
        super().build_controls()
        self._turn = None
        for name, fn in (("button_press_event", self.turn_press), ("motion_notify_event", self.turn_drag), ("button_release_event", self.turn_release)):
            self.canvas.mpl_connect(name, fn)

    def _first_pair(self):
        """Neuer Vergleich: Kristall gegen Rechnung der ersten Verbindung, die beides hat, sonst die ersten beiden mit einer Struktur."""
        self.st["ready"] = True
        ms = self.members()
        have = {m["key"]: self.sources(m) for m in ms}
        pairs = [m for m in ms if {s["kind"] for s in have[m["key"]]} == {"xray", "dft"}]
        both = next((m for m in pairs if not self._single_point(m, have[m["key"]])), pairs[0] if pairs else None) if len(pairs) > 1 else (pairs or [None])[0]
        if both is None:
            pair = [m for m in ms if have[m["key"]]][:2]
            for m in ms:
                m["on"] = m in pair
            return
        new = {k: v for k, v in both.items() if k not in ("key", "color", "ls", "title")}
        new.update(CCOL.next_look(self.main, self.st["members"]), key=uuid.uuid4().hex[:8], on=True)
        both["geo"] = next(s["id"] for s in have[both["key"]] if s["kind"] == "xray")
        new["geo"] = next(s["id"] for s in have[both["key"]] if s["kind"] == "dft")
        for m in ms:
            m["on"] = m is both
        self.st["members"].insert(self.st["members"].index(both) + 1, new)

    def _single_point(self, m, srcs):
        """Ist die erste Rechnung der Verbindung nur ein Einzelpunkt auf ihrer Kristallgeometrie (RMSD 0)? Dann lieber die nächste Verbindung zeigen."""
        from elucida.app import compare_geo as GEO
        try:
            geos = [GEO.geometry(self.main, self.page.records[m["dir"]], next(s for s in srcs if s["kind"] == k)) for k in ("xray", "dft")]
            a, b = (GEO.particle(g, 0) for g in geos)
            return SUP.superpose(a, b, False, False)["heavy_rmsd"] < XRAY.CALC_SAME_GEOM
        except Exception:
            return True                                                                # nicht überlagerbar: auch keine gute Vorgabe

    def kind_controls(self):
        self.det = QGroupBox(T("cmp_member"))
        f = make_form(self.det)
        self.cmb_geo, self.cmb_part = QComboBox(), QComboBox()
        self.cmb_part.setToolTip(T("cmp_geo_part_tip"))
        for w, key in ((self.cmb_geo, "cmp_geo_source"), (self.cmb_part, "cmp_geo_part")):
            w.currentIndexChanged.connect(self.detail_changed)
            f.addRow(T(key), w)
        self.form_det = f
        self.lv.addWidget(self.det)
        g = QGroupBox(T("cv_display"))
        f = make_form(g)
        self.cb = {}
        for k in self.CHECKS:
            cb = self.cb[k] = QCheckBox(T("cmp_geo_" + k))
            cb.setChecked(bool(self.st[k]))
            cb.setToolTip(T(f"cmp_geo_{k}_tip"))
            cb.toggled.connect(self.changed)
            f.addRow(cb)
        self.btn_view = QPushButton(T("cmp_geo_view"))
        self.btn_view.setToolTip(T("cmp_geo_view_tip"))
        self.btn_view.clicked.connect(self.reset_view)
        f.addRow(self.btn_view)
        self.form = f
        self.lv.addWidget(g)

    def collect(self):
        self.st.update({k: cb.isChecked() for k, cb in self.cb.items()})

    def reset_view(self):
        self.st["view"] = None
        self.render()

    # -- Drehen mit der Maus ------------------------------------------------------------------------------------------------
    def turn_press(self, ev):
        self._turn = None
        if ev.button != 1 or not isinstance(self.F, OverlayFigure) or ev.x is None:
            return
        leg = self.F.legend
        if (leg is not None and leg.contains(ev)[0]) or any(a.contains(ev)[0] for a in self.F.ann_items.values()):
            return
        self._turn = ev.x, ev.y, self.F.view.copy(), False

    def turn_drag(self, ev):
        if self._turn is None or ev.x is None:
            return
        x, y, start, _moved = self._turn
        s = 2.2 / max(1.0, min(self.F.fig.bbox.width, self.F.fig.bbox.height))
        a, b = (ev.x - x) * s, -(ev.y - y) * s
        Ry = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
        Rx = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
        self.F.turn(Rx @ Ry @ start)
        self._turn = x, y, start, True
        self.canvas.draw_idle()

    def turn_release(self, _ev):
        turn, self._turn = self._turn, None
        if turn is not None and turn[3]:
            self.st["view"] = [round(float(v), 6) for v in self.F.view.ravel()]
            self.main.push_undo()

    # -- Werte -------------------------------------------------------------------------------------------------------------
    def sources(self, m):
        from elucida.app import compare_geo as GEO
        return GEO.sources(self.main, self.page.records[m["dir"]])

    def source_of(self, m):
        ss = self.sources(m)
        return next((s for s in ss if s["id"] == m.get("geo")), ss[0] if ss else None)

    def label_of(self, m, rec=None):
        """„S3 (X-ray)“, „S3 (calc.)“: die Herkunft steht dabei, sobald nicht alle gezeigten aus derselben Quelle sind oder eine Verbindung
        mehrfach vorkommt; zwei Rechnungen einer Verbindung unterscheidet ihr Name."""
        rec = rec or self.page.records[m["dir"]]
        src = self.source_of(m)
        if m.get("title") or src is None:
            return m.get("title") or rec["name"]
        shown = [(x, self.source_of(x)) for x in self.drawn()]
        mine = [s for x, s in shown if x is not m and x["dir"] == m["dir"] and s]
        if not mine and len({s["kind"] for _x, s in shown if s} | {src["kind"]}) < 2:
            return rec["name"]
        kind = "X-ray" if src["kind"] == "xray" else "calc."
        return f"{rec['name']} ({kind}" + (f", {src['name']}" if any(s["kind"] == src["kind"] for s in mine) else "") + ")"

    def data(self):
        """-> dict(mols=[dict(m, rec, src, geo, part, name, fit oder None)], skipped, told); die erste ist die Vorlage."""
        from elucida.app import compare_geo as GEO
        st, mols, skipped, told, got = self.st, [], [], [], []
        for m in self.drawn():
            rec, src = self.rec(m), self.source_of(m)
            if src is None:
                skipped.append(T("cmp_geo_none", names=rec["name"]))
                continue
            got.append((m, rec, src))
        for m, rec, src in got:
            name = rec["name"]
            try:
                geo = GEO.geometry(self.main, rec, src)
            except Exception as ex:
                skipped.append(T("skip_item", f=name, e=str(ex)))
                continue
            if geo["truncated"] or not geo["parts"]:
                skipped.append(T("cmp_geo_polymer" if geo["truncated"] else "cmp_geo_small", names=name))
                continue
            k = min(int(m.get("part") or 0), len(geo["parts"]) - 1)
            d = dict(m=m, rec=rec, src=src, geo=geo, k=k, name=name, fit=None, P=GEO.particle(geo, k))
            if mols:
                try:
                    d["fit"] = f = self.fit(mols[0], d)
                except SUP.Refused as ex:
                    skipped.append(T("cmp_geo_no_" + ex.why, a=name, b=mols[0]["name"], n=ex.info.get("n", "")))
                    continue
                if not f["same"]:
                    told.append(T("cmp_geo_common", a=name, b=mols[0]["name"], n=f["heavy"], na=f["full"][1], nb=f["full"][0]))
                if f["other"] < min(0.5 * f["heavy_rmsd"], f["heavy_rmsd"] - SUP.MIRROR_GAIN):
                    told.append(T("cmp_geo_mirrored" if not st["mirror"] else "cmp_geo_unmirrored", a=name, r=num(f["heavy_rmsd"]), o=num(f["other"])))
                if {src["kind"], mols[0]["src"]["kind"]} == {"xray", "dft"} and f["heavy_rmsd"] < XRAY.CALC_SAME_GEOM:
                    told.append(T("cmp_geo_same", a=name, r=num(f["heavy_rmsd"])))
            if d["P"]["disorder"]:
                told.append(T("cmp_geo_disorder", names=name))
            if len(geo["parts"]) > 1:
                told.append(T("cmp_geo_parts", names=name, k=k + 1, n=len(geo["parts"])))
            mols.append(d)
        if mols and len(mols) < 2:
            told.append(T("cmp_geo_one"))
        return dict(mols=mols, skipped=list(dict.fromkeys(skipped)), told=list(dict.fromkeys(told)))

    def fit(self, a, b):
        """Überlagerung von b auf a (im Speicher der Seite, damit Drehen und Texte sie nicht neu rechnen)."""
        cache = self.page.__dict__.setdefault("_fit_cache", {})
        key = tuple((str(x["rec"]["dir"]), x["src"]["id"], x["k"], x["P"]["xyz"].tobytes()) for x in (a, b)) + (self.st["with_h"], self.st["mirror"])
        if key not in cache:
            try:
                cache[key] = SUP.superpose(a["P"], b["P"], self.st["with_h"], self.st["mirror"])
            except SUP.Refused as ex:
                cache[key] = ex
        if isinstance(cache[key], Exception):
            raise cache[key]
        return cache[key]

    def first_view(self, d):
        """Gespeicherte Ansicht, sonst die des Tabs der ersten Struktur (ihre Koordinaten gelten für alle), sonst die mit der geringsten
        Überdeckung."""
        if self.st["view"]:
            return np.array(self.st["view"], float).reshape(3, 3)
        if d["geo"]["view"] is not None:
            return d["geo"]["view"]
        return XRAY.default_view(d["geo"]["mol"], use=[k for k in d["geo"]["parts"][d["k"]] if d["geo"]["mol"].atoms[k]["el"] not in SUP.H])

    def build(self, fig):
        self._screen = fig is not None and isinstance(fig.canvas, QWidget)
        d = self.data()
        for text in d["skipped"]:
            self.add_note(text)
            if not self._screen:
                self.main.skip_part(text, part=T("cmp_kind_geo"), withheld=True)
        for text in d["told"]:
            self.add_note(text)
        if len(d["mols"]) < 2:
            return None
        cfg = self.base_cfg()
        core.setup_fonts(TABS.plt, cfg)
        cfg.update(xlabel="", ylabel="", legend=True, images=[], letter=bool(self.panel.get("letter")))
        show_h = self.st["show_h"] or self.st["with_h"]
        mols = []
        for x in d["mols"]:
            P, f = x["P"], x["fit"]
            xyz = P["xyz"] if f is None else (P["xyz"] - f["cB"]) @ f["R"].T + f["cA"]
            keep = [k for k, e in enumerate(P["els"]) if show_h or e not in SUP.H]
            pos = {k: i for i, k in enumerate(keep)}
            label = x["name"] + (f", RMSD {num(f['rmsd'])} Å" if f and self.st["rmsd"] else "")
            mols.append(dict(xyz=xyz[keep], els=[P["els"][k] for k in keep], bonds=[(pos[a], pos[b]) for a, b in P["bonds"] if a in pos and b in pos],
                             color=x["m"]["color"], label=core.fmt_text(label, cfg)))
        return OverlayFigure(TABS.plt, cfg, mols, self.first_view(d["mols"][0]), self.layout(), fig)

    # -- Struktur je Zeile --------------------------------------------------------------------------------------------------
    def measurement_of(self, m, rec):
        ss = self.sources(m)
        s = self.source_of(m)
        return f"{T('cmp_geo_' + s['kind'])} {s['name']}" if s and len(ss) > 1 else ""

    def show_member(self):
        if not hasattr(self, "cmb_geo"):
            return
        from elucida.app import compare_geo as GEO
        m = self.current_member()
        keep, self._loading = self._loading, True
        self.cmb_geo.clear()
        self.cmb_part.clear()
        src = None
        if m is not None:
            for s in self.sources(m):
                self.cmb_geo.addItem(f"{T('cmp_geo_' + s['kind'])}: {s['name']}", s["id"])
            src = self.source_of(m)
            self.cmb_geo.setCurrentIndex(max(0, self.cmb_geo.findData((src or {}).get("id"))))
        if src is not None:
            try:
                geo = GEO.geometry(self.main, self.page.records[m["dir"]], src)
                for k, idx in enumerate(geo["parts"]):
                    frag = geo["mol"].fragments[geo["mol"].atoms[idx[0]]["frag"]]
                    self.cmb_part.addItem(f"{k + 1}: {formula_text(frag['formula'])}", k)
                self.cmb_part.setCurrentIndex(min(int(m.get("part") or 0), self.cmb_part.count() - 1))
            except Exception:                                # den Grund nennt der Hinweis unter dem Bild
                pass
        self.form_det.setRowVisible(self.cmb_part, self.cmb_part.count() > 1)
        self.det.setEnabled(src is not None)
        self._loading = keep

    def detail_changed(self, *_):
        m = self.current_member()
        if self._loading or m is None or not self.cmb_geo.currentData():
            return
        new = self.cmb_geo.currentData()
        if new != (self.source_of(m) or {}).get("id"):
            m["geo"] = new
            m.pop("part", None)
            self.show_member()
        elif self.cmb_part.currentData():
            m["part"] = self.cmb_part.currentData()
        else:
            m.pop("part", None)
        m.setdefault("geo", new)
        self.fill_members()
        self.timer.start()

    # -- Texte --------------------------------------------------------------------------------------------------------------
    def what(self, x):
        src = "crystal structure" if x["src"]["kind"] == "xray" else "calculated geometry" + (
            f", {html.escape(x['geo']['level'])}" if x["geo"]["level"] else "")
        name = x["m"].get("title") or self.page.records[x["m"]["dir"]]["name"]
        return f"<b>{html.escape(name)}</b> ({src})"

    def used(self, f):
        t = f"{f['heavy']} non-hydrogen atoms" if f["same"] else \
            f"{f['heavy']} non-hydrogen atoms of the largest common fragment ({f['full'][0]} and {f['full'][1]} in total)"
        return t + (f" and {f['n_h']} hydrogen atoms" if f["n_h"] else "")

    def si_caption(self, name):
        mols = CMP._quiet(self.data)["mols"]
        if len(mols) < 2:
            return ""
        a = mols[0]
        out = []
        for x in mols[1:]:
            f = x["fit"]
            out.append(f"{'the mirror image of ' if self.st['mirror'] else ''}{self.what(x)}, superposed on {self.used(f)}, RMSD {num(f['rmsd'])} Å")
        h = f"Overlay of {self.what(a)} with " + "; ".join(out) + "."
        if not self.st["with_h"]:
            h += " Hydrogen atoms were not used for the superposition" + ("." if self.st["show_h"] else " and are omitted.")
        dis = [x["name"] for x in mols if x["P"]["disorder"]]
        if dis:
            h += f" Only the major component of the disorder is shown ({html.escape(', '.join(dict.fromkeys(dis)))})."
        return h

    @TBL.marks
    def methods_text(self):
        mols = CMP._quiet(self.data)["mols"]
        if len(mols) < 2:
            return ""
        t = ("Atoms were assigned by element and connectivity, without bond orders. The structures were superposed by an unweighted least-squares fit of the "
             "assigned atoms (Kabsch algorithm, " + ("rotation, translation and inversion" if self.st["mirror"] else "rotation and translation only") + ").")
        for x in mols[1:]:
            f = x["fit"]
            la, lb = mols[0]["P"]["labels"][f["far"][1][0]], x["P"]["labels"][f["far"][1][1]]
            t += f" {x['name']} on {mols[0]['name']}: {self.used(f)}, RMSD {num(f['rmsd'])} Å, largest distance {num(f['far'][0])} Å ({la}/{lb})"
            t += f"; of the {f['n_maps']} assignments allowed by the connectivity the one with the smallest RMSD was used." if f["n_maps"] > 1 else "."
        if self.st["with_h"] and any(x["src"]["kind"] == "xray" for x in mols):
            t += " X–H distances from X-ray diffraction are systematically shorter than calculated ones."
        return t

    def export_to(self, base: Path):
        """Abbildung; dazu die zugeordneten Atompaare mit ihrem Abstand nach der Überlagerung als CSV."""
        out = [p for p in super().export_to(base) if not p.name.endswith("_data.csv")]
        base = Path(base).resolve()
        f = base.with_name(base.name + "_data.csv")
        mols = CMP._quiet(self.data)["mols"]
        with open(f, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["reference", "atom", "structure", "atom", "distance / Å"])
            for x in mols[1:]:
                for (i, j), dist in zip(x["fit"]["pairs"], x["fit"]["dist"]):
                    w.writerow([mols[0]["name"], mols[0]["P"]["labels"][i], x["name"], x["P"]["labels"][j], f"{dist:.4f}"])
        return out + [f]

    def _build_si_page(self):
        super()._build_si_page()
        self._methods_actions[1].hide()
