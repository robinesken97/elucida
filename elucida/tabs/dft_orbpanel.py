"""elucida/tabs/dft_orbpanel.py - Seite „Orbitalübersicht“ des DFT-Tabs: alle Orbitale eines Bereichs in der Ansicht, Größe,
Isofläche und Farbe der Einzelansicht, als eine Tafel. Auswahl, Beschriftung und Lagen rechnet `core/orbpanel.py`; hier stehen
Einstellungen, Rechnung im Hintergrund, Bild und Unterschrift. Zustand je Geometrie in e["orbpanel"] (fehlt: keine Übersicht).

Rechnung in zwei Schritten: 1) Gitter, Isowert und Ausdehnung jedes Orbitals, 2) im gemeinsamen Ausschnitt das Molekül einmal
(matplotlib, Hauptthread) und jedes Orbital darüber (nur numpy, Hintergrund). Behalten werden nur die fertigen Kacheln: die
Gitter eines großen Moleküls belegten zusammen mehrere GB (`orbitals.trim_volumes`)."""
from __future__ import annotations

import functools
import glob
import html
import io
import math
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure as MplFigure
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QGroupBox, QLabel, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from elucida.app import jobs as JOBS
from elucida.app.canvas_theme import ScreenColors, own_colors
from elucida.app.canvas_theme import register as register_canvas
from elucida.app.i18n import T
from elucida.app.style import HINT_CSS
from elucida.core import orbitals as ORB
from elucida.core import orbpanel as OP
from elucida.si import lines as SI
from elucida.si import presets as PRE
from elucida.tabs import base as TABS
from elucida.tabs import xray as XRAY

WIDTHS = (650, 1000, 1900)                               # Breite einer Kachel in Pixeln: ab drei, zwei, eine Spalte (300 dpi)
KEEP_MB = 300                                            # fertige Kacheln im Zwischenspeicher
MAX_H_CM = 23.0                                          # höher passt die Tafel auf keine Seite


class PanelFigure:
    """Fertige Tafel mit der Schnittstelle, die Export und SI brauchen (cfg, fig, export)."""
    export = XRAY.XrayFigure.export

    def __init__(self, cfg, fig, bg):
        self.cfg, self.fig, self.curves = cfg, fig, []
        self.bg_face, self.bg_transparent, show = XRAY.bg_parts(bg)
        fig.set_facecolor(show)


class _Screen:
    """Dunkler Canvas (`canvas_theme.own_colors`): Schrift umgekehrt, die Kacheln kommen in dunklem Licht."""

    def __init__(self, page):
        self.page, self.colors = page, None

    def screen(self, dark):
        if self.colors is not None and not dark:
            self.colors.restore()
            self.colors = None
        if dark:
            self.colors = self.colors or ScreenColors()
            self.colors.rest(self.page.fig)
        if self.page.F is not None and dark != self.page.shown_dark:
            self.page.again.start()                       # Canvas umgeschaltet: Kacheln im anderen Licht
        return True


def _spin(lo, hi, step=1.0, digits=None, suffix=""):
    s = QSpinBox() if digits is None else QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(int(step) if digits is None else step)
    if digits is not None:
        s.setDecimals(digits)
    s.setSuffix(suffix)
    return s


class OrbitalPanelPage:
    """Karte und Reiter „Orbitalübersicht“ eines DFT-Tabs."""

    def __init__(self, tab):
        self.tab, self.enabled, self._loading = tab, True, False
        self.F, self.shown_dark, self._notes = None, False, []
        self._cards()
        self.group = self._page()
        self.again = QTimer(self.group, singleShot=True, interval=0)
        self.again.timeout.connect(self._draw)
        self._screen = _Screen(self)
        own_colors(self.canvas, self._screen)
        TABS.ShowHook(self.group, self._draw)             # die Ansicht kann sich seitdem gedreht haben

    # -- Zustand -----------------------------------------------------------------------------------------
    @staticmethod
    def st(e):
        return {**OP.DEFAULT, **((e or {}).get("orbpanel") or {})}

    def on(self, e):
        return self.enabled and bool(e) and self.st(e)["on"] and self.tab.geometry(e) is not None

    def put(self, **kw):
        e = self.tab.entry()
        if self._loading or e is None:
            return
        e.setdefault("orbpanel", {}).update(kw)
        self.sync()
        self.tab.main.push_undo()

    def create(self):
        """Knopf „Orbitalübersicht“: HOMO−3 bis LUMO+3; ohne HOMO (gebrochene Besetzung) der aktive Raum, sonst die Nummern der
        geladenen Orbitale."""
        e = self.tab.entry()
        rows = self.rows(e)
        if not rows:
            return False
        kw = dict(on=True)
        if "orbpanel" not in e and not any(r["front"] for r in rows):
            have = {self.tab.orb_owner(it) for it in e.get("orbitals") or []}
            nos = [r["no"] for r in rows if r["no"] is not None and self.tab.orb_owner(r["item"]) in have]
            kw.update(self.active_state(e) or dict(mode="abs", lo=min(nos, default=0), hi=max(nos, default=0), occ=True))
        self.retry(e)
        self.put(**kw)
        return True

    def active(self, e):
        """Aktiver Raum der Geometrie (`OP.active_space`) oder None."""
        try:
            calc = self.tab.calc_of(e)
        except Exception:                                 # keine lesbare Ausgabe: es bleiben die Besetzungen der Datei
            calc = None
        return OP.active_space(self.rows(e), (calc or {}).get("multireference") or ())

    def active_state(self, e):
        a = self.active(e)
        return a and dict(mode="abs", lo=a["lo"], hi=a["hi"], off=[], occ=True, energy=False)

    def show_active(self):
        """Knopf „Aktiver Raum“: genau seine Orbitale mit ihrer Besetzung."""
        kw = self.active_state(self.tab.entry())
        if kw:
            self.put(on=True, **kw)

    def discard(self):
        e = self.tab.entry()
        if e is not None and e.pop("orbpanel", None) is not None:
            self.sync()
            self.tab.main.push_undo()

    def toggle(self, key, rid):
        """Orbital ausschließen bzw. sein Vorzeichen umkehren (`off`, `flip`)."""
        now = list(self.st(self.tab.entry())[key])
        now.remove(rid) if rid in now else now.append(rid)
        self.put(**{key: now})

    # -- Daten -------------------------------------------------------------------------------------------
    def rows(self, e):
        """Alle Orbitale der Geometrie: die der Molden-Datei, sonst die geladenen Cubes (Energie aus der Rechnung)."""
        t = self.tab
        if not e:
            return []
        p = e.get("molden")
        if p and Path(p).exists():
            m = t.molden_of(p)
            if "_panel" not in m:
                table, items, count = ORB.molden_table(m), {}, {}
                for i, mo in enumerate(m["mos"]):
                    spin = mo["spin"] if "" not in table else ""
                    k = count[spin] = count.get(spin, -1) + 1
                    items[table[spin][k][0], spin] = dict(file=p, mo=i)
                names = {} if ORB.active_mos(m) else {s: ORB.frontier_names(s, table) for s in table}
                m["_panel"] = OP.rows_of(table, names, items, natural=m.get("natural"))
            return m["_panel"]
        out, table = [], t.orb_table(e)
        for item in e.get("orbitals") or []:
            if "mo" in item or not Path(item["file"]).exists():
                continue
            c = t.cube_of(item["file"])
            idx = item.get("idx", 0)
            no, spin = ORB.cube_mo(item["file"], c) if len(c["data"]) == 1 else (c["mos"][idx], "")
            nat = ORB.natural_file(item["file"])           # Tabelle der Ausgabe: kanonische Orbitale, nicht diese
            own = [] if nat else table.get(spin) or table.get("") or []
            rid = f"{no}{spin}" if no is not None else f"{Path(item['file']).name}#{idx}"
            if all(r["id"] != rid for r in out):
                out.append(dict(id=rid, no=no, spin=spin, occ=next((o for n, o, _ in own if n == no), None),
                                ev=ORB.orbital_energy(no, spin, table) if no is not None and not nat else None,
                                front=ORB.frontier_name(no, spin, table) if no is not None and not nat else None,
                                item=dict(item, label=Path(item["file"]).stem)))
        return out

    def chosen(self, e):
        """-> ([(Spin, [Orbital …])], Grund, warum nichts zu zeigen ist)."""
        rows, st = self.rows(e), self.st(e)
        got = OP.blocks(rows, st)
        n = sum(len(b) for _, b in got)
        if n > OP.MAX:
            return [], T("orp_many", n=n, m=OP.MAX)
        if n:
            return got, ""
        if not rows:
            return [], T("orp_none")
        if st["mode"] == "rel" and not any(r["front"] for r in rows):
            return [], T("orp_no_homo")
        return [], T("orp_empty")

    def want(self):
        s = self.tab.st
        return (("abs", float(s.get("orb_abs", ORB.ISO_ABS))) if s.get("orb_iso_mode", "frac") == "abs"
                else ("frac", float(s.get("orb_frac", ORB.ISO_FRACTION))))

    def reader(self, items):
        """Leser für den Hintergrund mit allem, was von diesen Orbitalen schon gerechnet ist."""
        from elucida.tabs.dft import FileReader
        files = {it["file"] for it in items}
        seed = {k: v for k, v in self.tab.main.extra_cache.items() if isinstance(k, tuple) and len(k) > 1 and k[1] in files
                and k[0] in ("molden", "basis", "cube", "orbvol", "orbiso")}
        s = self.tab.st
        return FileReader(seed, **{k: s[k] for k in ("orb_iso_mode", "orb_frac", "orb_abs") if k in s})

    # -- Schritt 1: Gitter, Isowert, Ausdehnung ----------------------------------------------------------
    def _hull_key(self, item):
        return ("orbhull", self.tab.orb_owner(item), self.want())

    def _measure(self, items, bonds):
        """-> Funktion(step) -> neue Einträge des Zwischenspeichers."""
        r, keys = self.reader(items), [self._hull_key(it) for it in items]

        def work(step):
            out = {}
            n = len(items) + bool(bonds)
            for i, (item, key) in enumerate(zip(items, keys)):
                step(i / n)
                vol = r.orb_volume(item, step=lambda part, i=i: step((i + 0.9 * part) / n))
                P = np.argwhere(np.abs(vol.data) > r.orb_iso(item, vol))
                out[key] = OP.hull(vol.origin + P @ vol.axes)
                vols = [k for k, v in r.got.items() if isinstance(v, ORB.Volume)]
                while len(vols) > 1 and sum(r.got[k].nbytes() for k in vols) > ORB.VOLUMES_MB * 2 ** 20 / 2:
                    r.got.pop(vols.pop(0))                # rechnet Schritt 2 im Hintergrund noch einmal
            if bonds:
                step(len(items) / n)
                out["bondorders", bonds] = ORB.iao_bond_orders(r.basis_of(bonds))
            return {**r.got, **out}
        return work

    # -- Schritt 2: Molekül und Orbitale im gemeinsamen Ausschnitt ---------------------------------------
    def _figure(self, e, dark, **view):
        """XrayFigure des Moleküls wie mit einem Orbital der Einzelansicht, aber mit leerem Gitter."""
        t = self.tab
        mol = t.molecule(e, False)
        o = t.opts(e, interactive=False, orb=None)
        o.update(style="iboview", labels=False, label_on={}, bg="transparent",
                 orbital=dict(vol=ORB.Volume(np.zeros((2, 2, 2)), np.zeros(3), np.eye(3)), iso=1.0, plus=(0, 0, 0),
                              minus=(0, 0, 0), alpha=0.0))
        bo = t.bond_orders(e)
        if bo is not None:
            mol.bonds = sorted(bo)
            mol._fragments()
            o["bond_orders"] = bo
        cfg = t.base_cfg()
        TABS.core.setup_fonts(TABS.plt, cfg)
        fig = MplFigure(figsize=cfg["figsize_in"], dpi=100)
        FigureCanvasAgg(fig)
        F = XRAY.XrayFigure(cfg, mol, t.view_of(e, mol), o, {}, fig, **view)
        if dark:
            F.screen(True)
        return F

    def _frame(self, e, items, dark, px):
        """Gemeinsamer Ausschnitt aller Orbitale und das Molekül darin -> dict(base, occ, R, center, zoff, xl, yl, key).
        Ist die Einzelansicht vergrößert oder verschoben, gilt ihr Fenster, sonst Moleküle und Lappen ganz."""
        t, cache = self.tab, self.tab.main.extra_cache
        F = self._figure(e, dark)
        atoms = F.view_ext()

        def box(keys):
            S = [(cache[k] - F.center) @ F.R.T for k in keys if len(cache[k])]
            at = [(it["x"] + s * it["w"] / 2, it["y"] + s * it["h"] / 2) for it in F.scene["atoms"] for s in (-1, 1)]
            P = np.concatenate([np.array(at).reshape(-1, 2)] + [s[:, :2] for s in S])
            return P.min(axis=0), P.max(axis=0)
        lo, hi = box([self._hull_key(it) for it in items])
        need = [max(a, abs(float(lo[i])) + 0.6, abs(float(hi[i])) + 0.6) for i, a in enumerate(atoms)]
        zoom, pan = float(e.get("zoom", 1.0) or 1.0), e.get("pan") or (0.0, 0.0)
        own = abs(zoom - 1) > 1e-6 or any(abs(v) > 1e-9 for v in pan)
        if own:                                           # Maßstab der Einzelansicht: Atome und ihr eines Orbital
            k = t.orb_index(e)
            cur = self._hull_key(e["orbitals"][k]) if k is not None else None
            a, b = box([cur] if cur in cache else [])
            ext = [max(v, abs(float(a[i])) + 0.6, abs(float(b[i])) + 0.6) for i, v in enumerate(atoms)]
            fix = e.get("ext")
            if fix and len(fix) == 2:
                grow = max(1.0, F._scale((ext[0] - 0.6, ext[1] - 0.6)) / F._scale(fix))
                ext = [fix[0] * grow, fix[1] * grow] if grow == 1.0 else [v * F._scale(ext) / F._scale(fix) for v in fix]
            F = self._figure(e, dark, ext=ext, zoom=zoom, pan=pan)
        else:
            F = self._figure(e, dark, ext=need)
        (x0, x1), (y0, y1) = F.ax.get_xlim(), F.ax.get_ylim()
        cut = [max(x0, lo[0] - 0.25), min(x1, hi[0] + 0.25), max(y0, lo[1] - 0.25), min(y1, hi[1] + 0.25)]
        if cut[1] - cut[0] < 0.5 or cut[3] - cut[2] < 0.5:      # ganz aus dem Fenster geschoben
            cut = [x0, x1, y0, y1]
        w_in = F.cfg["figsize_in"][0]
        dpi = min(1200.0, px * (x1 - x0) / (cut[1] - cut[0]) / w_in)
        buf = io.BytesIO()
        with ORB.collecting([]):                          # das leere Orbital nicht rechnen
            F.fig.savefig(buf, format="png", transparent=True, dpi=dpi)
        from PIL import Image
        img = np.asarray(Image.open(buf).convert("RGBA"))
        H, W = img.shape[:2]
        a = (x1 - x0) / W, (y1 - y0) / H
        i0, i1 = max(0, round((cut[0] - x0) / a[0])), min(W, round((cut[1] - x0) / a[0]))
        j0, j1 = max(0, round((cut[2] - y0) / a[1])), min(H, round((cut[3] - y0) / a[1]))
        xl, yl = (x0 + i0 * a[0], x0 + i1 * a[0]), (y0 + j0 * a[1], y0 + j1 * a[1])
        base = img[H - j1:H - j0, i0:i1].copy()
        spheres, rods, zoff = F.occluders()
        n = base.shape[:2]
        occ = [functools.partial(ORB.occluder_depth, spheres, rods, xl, yl, k * n[1], k * n[0], zoff) for k in (1, 2)]
        return dict(base=base, occ=occ, R=F.R.copy(), center=np.array(F.center), zoff=zoff, xl=xl, yl=yl, dark=dark)

    def _paint(self, frame, todo, colors):
        """todo: [(Schlüssel, item, umgekehrt)] -> Funktion(step) -> {Schlüssel: Kachel}."""
        plus, minus, alpha = colors
        r = self.reader([it for _, it, _ in todo])
        had = {id(v) for v in r.seed.values() if isinstance(v, ORB.Volume) and v._grad is not None}

        def work(step):
            f, out = frame, {}
            H, W = f["base"].shape[:2]
            occ = [o() for o in f["occ"]]
            for i, (key, item, flip) in enumerate(todo):
                part = i / len(todo)
                step(part)
                vol = r.orb_volume(item, step=lambda p, part=part: step(part))
                a, b = (minus, plus) if flip else (plus, minus)
                try:
                    img = ORB.render(vol, r.orb_iso(item, vol), f["R"], f["center"], f["zoff"], f["xl"], f["yl"], W, H, a, b,
                                     alpha=alpha, occ=occ[0], occ2=occ[1], cancel=lambda part=part: step(part),
                                     **({"fog_to": 0.0} if f["dark"] else {}))
                finally:
                    if id(vol) not in had:                # Gradient braucht das Dreifache des Gitters (auch nach Abbrechen)
                        vol._grad = None
                out[key] = OP.over(img, f["base"])
                for k in [k for k, v in r.got.items() if isinstance(v, ORB.Volume)]:
                    r.got.pop(k)
            return out
        return work

    # -- Kacheln -----------------------------------------------------------------------------------------
    def colors(self, e):
        """Farben und Deckkraft des gezeigten Orbitals, für alle gleich."""
        s = self.tab.st
        plus, minus, alpha = ORB.orbital_colors(self.tab.orb_index(e) or 0, s.get("orb_scheme", "hue"))
        return plus, minus, min(1.0, float(s.get("orb_alpha", ORB.ORB_ALPHA)) * alpha / ORB.ORB_ALPHA)

    def _tile_px(self, e, got):
        st = self.st(e)
        cols = max(1, min(st["cols"], max(len(b) for _, b in got)))
        need = st["w"] / 2.54 / cols * ORB.ORB_MAX_DPI
        return next((w for w in WIDTHS if w >= need), WIDTHS[-1])

    def _scene_key(self, e, items, dark, px):
        """Alles, wovon Ausschnitt und Molekül abhängen."""
        t = self.tab
        g = t.geometry(e)
        st = {k: v for k, v in t.st.items() if k in ("show_h", "radius", "bond_w", "orb_labels", "size", "w_cm", "h_cm")}
        zoomed = t.orb_index(e) if abs((e.get("zoom", 1.0) or 1.0) - 1) > 1e-6 or any(e.get("pan") or ()) else None
        return ORB.fingerprint((list(g[1]), np.asarray(g[2]), e.get("view"), e.get("zoom"), e.get("pan"), e.get("ext"), zoomed, st,
                                sorted(repr(t.orb_owner(it)) for it in items), self.want(), dark, px,
                                sorted(t.bond_orders(e) or ()) if self._bonds_known(e) else None))

    def _bonds_known(self, e):
        mp = e.get("molden")
        return not mp or not Path(mp).exists() or ("bondorders", mp) in self.tab.main.extra_cache

    def tiles(self, e, got, dark=False, wait=False):
        """{id: RGBA} aller gezeigten Orbitale; None, solange der Hintergrund rechnet (nur mit wait) oder nach „Abbrechen“."""
        t, cache = self.tab, self.tab.main.extra_cache
        everything = [r["item"] for r in OP.in_range(self.rows(e), self.st(e))]      # auch Ausgeschlossene: Maßstab bleibt
        if len(everything) > 2 * OP.MAX:
            everything = [r["item"] for _, b in got for r in b]
        k = t.orb_index(e)
        extra = [e["orbitals"][k]] if k is not None and Path(e["orbitals"][k]["file"]).exists() else []
        todo = [it for it in everything + extra if self._hull_key(it) not in cache]
        bonds = None if self._bonds_known(e) else e["molden"]
        if todo or bonds:
            fresh = self._run(("fields",), self._measure(todo, bonds), T("orp_job_fields"), e, wait)
            if fresh is None:
                return None
            for key, v in fresh.items():
                cache[key] = v
                if isinstance(v, ORB.Volume):
                    ORB.trim_volumes(cache, key)
        px, colors, flip = self._tile_px(e, got), self.colors(e), set(self.st(e)["flip"])
        lights = (False, True) if dark else (False,)       # hell für Export und SI, dazu das Licht des dunklen Canvas
        for d in lights:
            scene = self._scene_key(e, everything, d, px)
            keys = {r["id"]: ("orbtile", scene, t.orb_owner(r["item"]), r["id"] in flip, repr(colors)) for _, b in got for r in b}
            miss = [(keys[r["id"]], r["item"], r["id"] in flip) for _, b in got for r in b if keys[r["id"]] not in cache]
            if miss:
                frame = self._frame(e, everything, d, px)
                fresh = self._run(("paint", d), self._paint(frame, miss, colors), T("orp_job_paint"), e, wait)
                if fresh is None:
                    return None
                cache.update(fresh)
            for key in keys.values():                     # gerade gebraucht: steht hinten
                cache[key] = cache.pop(key)
        self._trim(cache, len(keys) * len(lights))
        return {i: cache[key] for i, key in keys.items()}      # zuletzt das verlangte Licht

    @staticmethod
    def _trim(cache, used):
        own = [k for k in cache if isinstance(k, tuple) and k[0] == "orbtile"]
        size = sum(cache[k].nbytes for k in own)
        for k in own[:-used]:
            if size <= KEEP_MB * 2 ** 20:
                break
            size -= cache.pop(k).nbytes

    # -- Hintergrund -------------------------------------------------------------------------------------
    def _run(self, what, work, text, e, wait):
        """Sofort rechnen (Export, Selbsttest) oder im Hintergrund mit Anzeige und „Abbrechen“ -> Ergebnis oder None."""
        main, bar = self.tab.main, JOBS.of(self.tab.main)
        if not wait or bar is None:
            return work(lambda *a, **kw: None)
        stop = ("orbpanelstop", self._request(e))
        if stop in main.extra_cache:
            return None
        key = ("orbpanel", *what, stop[1])
        if bar.find(key):
            return None
        bar.drop([j for j in bar.jobs if j.key[0] == "orbpanel"], quiet=True)       # Bereich oder Ansicht seitdem geändert

        def show():
            tab = main.dft_tab if main._built("dft") else None
            if tab is not None and hasattr(tab, "orbpanel"):
                tab.orbpanel.sync()

        def done(res):
            if isinstance(res, Exception):
                main.extra_cache[stop] = T("orp_failed", e=res)
            else:
                for k, v in res.items():
                    main.extra_cache[k] = v
                    if isinstance(v, ORB.Volume):
                        ORB.trim_volumes(main.extra_cache, k)
            show()

        def stopped():
            main.extra_cache[stop] = T("orp_stopped")
            show()
        bar.start(key, T("orp_page"), text, work, done, stopped)
        return None

    def _request(self, e):
        """Kennung dessen, was gerade gezeigt werden soll: ein Abbruch gilt nur dafür."""
        return ORB.fingerprint(repr((e.get("molden"), e.get("file"), {k: v for k, v in self.st(e).items() if k not in ("order", "pt")},
                                     e.get("view"), e.get("zoom"), e.get("pan"), self.want(), self.colors(e))))

    def why_stopped(self, e):
        return self.tab.main.extra_cache.get(("orbpanelstop", self._request(e)), "") if e else ""

    def retry(self, e=None):
        cache = self.tab.main.extra_cache
        for k in [k for k in cache if isinstance(k, tuple) and k[0] == "orbpanelstop"]:
            cache.pop(k)
        if e is None:
            self.sync()

    # -- Bild --------------------------------------------------------------------------------------------
    @staticmethod
    def _texts(rows, st, room, spin=False):
        """Beschriftungen für Kacheln der Breite room (Zoll) -> ({id: Zeilen}, Schriftgröße, passt nicht)."""
        from matplotlib.text import Text
        fig = MplFigure(dpi=72)
        renderer = FigureCanvasAgg(fig).get_renderer()
        pt = float(st["pt"])

        def width(text):
            x = Text(0, 0, text, fontsize=pt)
            x.set_figure(fig)
            return x.get_window_extent(renderer).width / 72
        text = {r["id"]: OP.lines(r, st, width, room, spin) for r in rows}
        wide = max((width(s) for ls in text.values() for s in ls), default=0)
        small = max(min(pt, OP.MIN_PT), pt * room / wide) if wide > room else pt
        return text, small, wide * small / pt > room * 1.001

    @staticmethod
    def _heights(text, pt):
        """Zoll: Zeile, Beschriftung einer Kachel, Überschrift eines Blocks."""
        line = 1.28 * pt / 72
        return line, max(len(ls) for ls in text.values()) * line + 0.03, 1.5 * line

    def draw(self, fig, e, got, tiles, one=None, page=None):
        """Tafel in fig: je Orbital ein eingebettetes Bild, darunter seine Beschriftung als Text. -> PanelFigure
        one: nur dieses Orbital, so groß wie eine Kachel und mit derselben Schrift und Zeilenzahl wie alle anderen.
        page: Teil einer Word-Seite, dict(st=cols, w, pt; got=alle Orbitale) aus `si_blocks`."""
        t, st = self.tab, self.st(e)
        cfg = t.base_cfg()
        TABS.core.setup_fonts(TABS.plt, cfg)
        style = PRE.active()
        if page is not None:
            st = {**st, **page["st"]}
        elif style:                                         # wird nach dem Zeichnen auf die Breite des Stils verkleinert
            k = PRE.scale_of(style, st["w"], st["w"] / 2)
            st = {**st, "pt": min(max(st["pt"], (style.get("font_min") or 0) / k), (style.get("font_max") or 99) / k)}
        fig.clear()
        F = PanelFigure(cfg, fig, t.st.get("bg", "white"))
        rows = [r for _, b in (page["got"] if page else got) for r in b]
        h, w = tiles[rows[0]["id"]].shape[:2]
        spins, W, counts = any(s for s, _ in got), st["w"] / 2.54, [len(b) for _, b in got]
        tw = OP.layout(counts, st["cols"], W, h / w, 0, 0, page is not None)["tile"][0]
        text, pt, F.tight = self._texts(rows, st, tw * 0.98, one is not None and spins)
        line, label, head = self._heights(text, pt)
        if one is not None:
            got, spins, W, counts = [("", [one])], False, tw, [1]
        at = OP.layout(counts, st["cols"], W, h / w, label, head if spins else 0, page is not None)
        H = at["size"][1]
        fig.set_size_inches(W, H, forward=False)
        cfg["figsize_in"] = [W, H]
        tw, th = at["tile"]
        F.tiles, F.labels, F.pt, F.h_cm = [], [], pt, H * 2.54
        for bi, (spin, b) in enumerate(got):
            if spins:
                fig.text(0.0, 1 - at["heads"][bi] / H, f"{OP.SPINS.get(spin, '')} orbitals", fontsize=pt, ha="left", va="top",
                         fontweight="bold")
            for r, (x, y) in zip(b, at["tiles"][bi]):
                ax = fig.add_axes([x / W, 1 - (y + th) / H, tw / W, th / H])
                ax.set_axis_off()
                ax.imshow(tiles[r["id"]], interpolation="lanczos", aspect="auto")
                F.tiles.append(ax)
                for i, s in enumerate(text[r["id"]]):
                    F.labels.append(fig.text((x + tw / 2) / W, 1 - (y + th + 0.03 + (i + 0.5) * line) / H, s, fontsize=pt,
                                             ha="center", va="center"))
        return F

    def build(self, fig, e=None):
        """Tafel einer Geometrie für Export, SI und Kopie (rechnet Fehlendes sofort)."""
        e = e or self.tab.entry()
        got = self.chosen(e)[0] if self.on(e) else []
        return self.draw(fig, e, got, self.tiles(e, got)) if got else None

    # -- Unterschrift, Export ----------------------------------------------------------------------------
    def si_blocks(self, key, out_dir, name):
        """Tafel für Word: neu angeordnet nach Satzbreite und Seitenhöhe (`OP.page_plan`), Schrift nie verkleinert; was nicht auf
        eine Seite passt, folgt als „Figure Sn (continued)“. Spalten und Breite des Tabs gelten nur für seinen eigenen Export."""
        e = dict(self.on_entries())[key]
        cap = next(c for k, _, c in self.figures() if k == key)(name)
        got = self.chosen(e)[0]
        tiles, rows = self.tiles(e, got), [r for _, b in got for r in b]
        TABS.core.setup_fonts(TABS.plt, self.tab.base_cfg())
        style, spins = PRE.active() or {}, any(s for s, _ in got)
        st = self.st(e)
        st["pt"] = min(max(st["pt"], style.get("font_min") or 0, OP.MIN_PT), style.get("font_max") or 99)

        def fit(w):
            text, pt, _ = self._texts(rows, st, (w or w_max) * 0.98)
            if w is not None and pt < st["pt"]:
                return None
            _, label, head = self._heights(text, pt)
            return label, head if spins else 0
        w_max = min(SI.TEXT_W / 1440, (style.get("width") or style.get("max_w") or 1e3) / 25.4)
        room = SI.figure_room_cm(cap)                       # die Grenze des Stils gilt samt Unterschrift
        h_max = min(room, (style.get("max_h") or 1e3) / 10 - (SI.PAGE_BODY_CM - SI.HEADING_CM - room)) / 2.54
        lo = (style.get("between") or (0, 0))[0] if not style.get("width") else 0
        h, w = tiles[rows[0]["id"]].shape[:2]
        plan = OP.page_plan([len(b) for _, b in got], h / w, w_max, h_max, fit, (min(style.get("widths") or [0]) / 25.4, lo / 25.4))
        base = f"{TABS.core.safe_name(name)}_dft_{key}"
        for old in Path(out_dir).glob(f"{glob.escape(base)}_part*.*"):       # eigene Zwischendateien eines längeren Laufs
            old.unlink(missing_ok=True)
        out = []
        for k, part in enumerate(plan["parts"]):
            fig = MplFigure(figsize=(6, 6), dpi=TABS.PREVIEW_DPI)
            FigureCanvasAgg(fig)
            some = [(got[b][0], got[b][1][i:j]) for b, i, j in part]
            F = self.draw(fig, e, some, tiles, page=dict(st=dict(cols=plan["cols"], w=plan["w"] * 2.54, pt=st["pt"]), got=got))
            img = TABS.si_image(F, Path(out_dir) / (base + (f"_part{k + 1}" if k else "") + ".svg"), bonds=True)
            out += [img + (None, True), ("figcont", html.escape(self.range_text(some)) + ".") if k else ("figcap", cap)]
        return out

    def single_files(self, base, entry=None):
        """Auf Wunsch jedes Orbital als eigene SVG `<base>_<Kürzel>_MO22_HOMO.svg`: alle gleich groß, samt Beschriftung."""
        files = []
        if not self.tab.fmt().get("svg"):
            return files
        for key, e in self.on_entries():
            if not self.st(e)["single"] or entry not in (None, e):
                continue
            got = self.chosen(e)[0]
            tiles = self.tiles(e, got)
            for r in [r for _, b in got for r in b]:
                fig = MplFigure(figsize=(4, 4), dpi=TABS.PREVIEW_DPI)
                FigureCanvasAgg(fig)
                F = self.draw(fig, e, got, tiles, one=r)
                name = f"MO{r['no']}{r['spin']}" if r["no"] is not None else TABS.core.safe_name(r["item"].get("label", "orbital"))
                name += "_" + OP.front_of(r).replace("\u2212", "-") if OP.front_of(r) else ""
                out = Path(base).with_name(f"{Path(base).name}_{key}_{name}.svg").resolve()
                F.cfg.update(output=str(out), extra_formats=[], _base_dir=out.parent)
                F.export()
                files.append(out)
        return files

    def on_entries(self):
        """[(Kürzel, Geometrie)] mit Übersicht; bei mehreren Geometrien mit ihrem Namen wie im Export."""
        from elucida.tabs.dft import export_names
        es = [e for e in self.tab.entries() if self.tab.geometry(e) is not None]
        names = export_names([e.get("name") or Path(e["file"]).stem for e in es])
        return [("orbitals" if len(es) == 1 else f"orbitals_{nm}", e) for e, nm in zip(es, names) if self.on(e) and self._ready(e)]

    def _ready(self, e):
        """Gibt es etwas zu zeigen? Eine fehlende oder unlesbare Datei lässt nur diese Tafel aus, der Export nennt sie."""
        p = e.get("molden")
        try:
            if p and not Path(p).exists():
                raise FileNotFoundError(T("orp_none"))
            return bool(self.chosen(e)[0])
        except Exception as ex:
            self.tab.main.skip_part(ex, path=p, part=T("orp_page"))
            return False

    def key_of(self, e):
        return next((k for k, x in self.on_entries() if x is e), "orbitals")

    def figures(self):
        """[(Kürzel, Bauer, Unterschrift)] wie `DftPages.figures`."""
        many = len(self.tab.entries()) > 1
        return [(k, lambda fig, e=e: self.build(fig, e),
                 lambda name, e=e: self.caption(e, e.get("name") or name if many else name)) for k, e in self.on_entries()]

    def range_text(self, got):
        """„HOMO−3 to LUMO+3“ bzw. „MO 12 to MO 18“; mit Lücken jede Kennung einzeln."""
        out = []
        for spin, b in got:
            b = sorted(b, key=lambda r: (r["no"] is None, r["no"] or 0))
            nos = [r["no"] for r in b]
            solid = None not in nos and nos == list(range(nos[0], nos[0] + len(nos)))
            names = [OP.front_of(r) or (f"MO {r['no']}" if r["no"] is not None else r["item"].get("label", "")) for r in b]
            text = names[0] if len(b) == 1 else f"{names[0]} to {names[-1]}" if solid and len(b) > 2 else \
                ", ".join(names[:-1]) + f" and {names[-1]}"
            out.append(f"{text} ({OP.SPINS[spin]})" if spin else text)
        return "; ".join(out)

    def level(self, e):
        """Methode/Basis der Rechnung; "" ohne Ausgabe und bei CASSCF (die Stichwortzeile nennt dort nur die Basis)."""
        from elucida.tabs import dft_pages as PAGES
        try:
            c = self.tab.calc_of(e)
            return "" if (c or {}).get("multireference") else PAGES.level_of_theory(c)
        except Exception:                                 # nur Molden oder Cube geladen: keine Rechnung dazu
            return ""

    def caption(self, e, name):
        got = self.chosen(e)[0]
        if not got:
            return ""
        st, n = self.st(e), sum(len(b) for _, b in got)
        kind, x = self.want()
        iso = f"isovalue ±{x:g} a.u." if kind == "abs" else f"isosurfaces enclosing {x:g}% of the respective orbital density"
        lev = self.level(e)
        shown = [r for _, b in got for r in b]
        a = self.active(e)
        whole = a is not None and sorted(r["no"] for r in shown) == list(range(a["lo"], a["hi"] + 1))
        nat = all(r.get("natural") for r in shown)
        what = "Active orbitals" if whole else f"{'Natural' if nat else 'Molecular'} orbital{'s' if n > 1 else ''}"
        more = f" ({OP.active_text(a)})" if whole else ""
        if a is not None and a["result"] and not whole:
            iso_of = f", calculated with {OP.active_text(a)}"
        else:
            iso_of = f", calculated at the {html.escape(lev)} level of theory" if lev else ""
        given = [w for w, on in (("orbital energies", st["energy"] and any(r["ev"] is not None for r in shown)),
                                 ("occupation numbers", (st["occ"] or nat) and any(r["occ"] is not None for r in shown))) if on]
        return (f"{what} of <b>{html.escape(name)}</b>{more}: {html.escape(self.range_text(got))}"
                + iso_of + f"; {iso}" + (f"; {' and '.join(given)} are given below the orbitals" if given else "") + ".")

    # -- Karte (verborgen, gespiegelt in `dft_panel`) ----------------------------------------------------
    def _cards(self):
        from elucida.app import style as STYLE
        g = QGroupBox(T("orp_card"))
        f = STYLE.make_form(g)
        self.cmb_mode, self.cmb_order = QComboBox(), QComboBox()
        for cmb, items in ((self.cmb_mode, (("rel", "orp_rel"), ("abs", "orp_abs"))),
                           (self.cmb_order, (("asc", "orp_asc"), ("desc", "orp_desc")))):
            for data, key in items:
                cmb.addItem(T(key), data)
        self.cmb_mode.currentIndexChanged.connect(self._mode_changed)
        self.cmb_order.currentIndexChanged.connect(lambda *_: self.put(order=self.cmb_order.currentData()))
        self.spins = dict(below=_spin(0, 99), above=_spin(0, 99), lo=_spin(0, 99999), hi=_spin(0, 99999), cols=_spin(1, 10),
                          w=_spin(4.0, 40.0, 0.5, 1, " cm"), pt=_spin(6.0, 20.0, 0.5, 1, " pt"))
        self.checks = {k: QCheckBox(T("orp_" + k)) for k in ("name", "number", "energy", "occ", "single")}
        for key, w in self.spins.items():
            w.valueChanged.connect(lambda v, key=key: self.put(**{key: v}))
        for key, w in self.checks.items():
            w.toggled.connect(lambda v, key=key: self.put(**{key: v}))
        for w in (self.cmb_mode, *(self.spins[k] for k in ("below", "above", "lo", "hi")), self.cmb_order, self.spins["cols"],
                  self.spins["w"], self.spins["pt"], *self.checks.values()):
            f.addRow(w)
        self.card = g

    def _mode_changed(self, *_):
        """Nach Nummern: beginnt mit dem Bereich, der gerade gezeigt wird."""
        e, mode = self.tab.entry(), self.cmb_mode.currentData()
        kw = dict(mode=mode)
        if not self._loading and mode == "abs" and e is not None:
            nos = [r["no"] for r in OP.in_range(self.rows(e), {**self.st(e), "mode": "rel"}) if r["no"] is not None]
            if nos and not self.st(e)["hi"]:
                kw.update(lo=min(nos), hi=max(nos))
        self.put(**kw)

    def _page(self):
        from elucida.app import style as STYLE
        g = QGroupBox(T("orp_page"))
        v = QVBoxLayout(g)
        self.lbl_none = STYLE.SciLabel("", T("orp_start"))
        self.lbl_none.setWordWrap(True)
        content = QWidget()
        cv = QVBoxLayout(content)
        cv.setContentsMargins(0, 0, 0, 0)
        self.fig = MplFigure(figsize=(6.3, 4.3), dpi=TABS.PREVIEW_DPI)
        self.canvas = register_canvas(FigureCanvasQTAgg(self.fig))
        self.host = TABS.CanvasHost(self.canvas, self.fig, margin=0)
        self.host.setMinimumHeight(280)
        self.host.fill_card(g)
        cv.addWidget(self.host, 1)
        self.lbl_notes = QLabel("")
        self.lbl_notes.setWordWrap(True)
        self.lbl_notes.setStyleSheet(HINT_CSS)
        self.lbl_notes.setContentsMargins(17, 0, 17, 8)
        self.lbl_notes.hide()
        cv.addWidget(self.lbl_notes)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.lbl_none)
        self.stack.addWidget(content)
        v.addWidget(self.stack, 1)
        return g

    def sync(self):
        e = self.tab.entry()
        st, self._loading = self.st(e), True
        for cmb, key in ((self.cmb_mode, "mode"), (self.cmb_order, "order")):
            cmb.setCurrentIndex(max(0, cmb.findData(st[key])))
        for key, w in self.spins.items():
            w.setValue(type(w.value())(st[key]))
        for key, w in self.checks.items():
            w.setChecked(bool(st[key]))
        self._loading = False
        self.card.setVisible(self.enabled)
        self.stack.setCurrentIndex(1 if self.on(e) else 0)
        if not self.on(e):                                # entfernt: eine neue Übersicht zeigt nie das alte Bild
            self.F = None
        if self.group.isVisible():
            self._draw()

    def _message(self, text):
        self.F = None
        self._screen.colors = None                        # gehörten zum gelöschten Inhalt
        self.fig.clear()
        self.fig.set_facecolor("white")
        self.fig.text(0.5, 0.5, text, ha="center", va="center", color="gray", wrap=True)

    def _draw(self):
        """Gezeigte Seite nach dem Stand der Einzelansicht zeichnen; bis alles gerechnet ist, bleibt das bisherige Bild."""
        e = self.tab.entry()
        if not self.on(e) or not self.group.isVisible():
            return
        notes, dark = [], self.dark
        try:
            got, why = self.chosen(e)
            tiles = self.tiles(e, got, dark, wait=True) if got else None
            if why:
                self._message(why)
            elif tiles is None:
                late = self.why_stopped(e)
                if late:
                    notes.append(late)
                if self.F is None or getattr(self.F, "entry", None) is not e:
                    self._message(late or T("surf_busy"))
            else:
                if self._screen.colors is not None:       # helle Farben zurück, bevor der Inhalt geht
                    self._screen.colors.restore()
                    self._screen.colors = None
                self.F = self.draw(self.fig, e, got, tiles)
                self.F.entry, self.shown_dark = e, dark
                if self.F.tight:
                    notes.append(T("orp_tight"))
                if self.F.h_cm > MAX_H_CM:
                    notes.append(T("orp_high", h=f"{self.F.h_cm:.0f}"))
        except Exception as ex:                           # Datei fehlt oder ist unlesbar
            self._message(str(ex))
            notes = [str(ex)]
        self._notes = notes
        self.lbl_notes.setText("\n".join("⚠ " + n for n in notes))
        self.lbl_notes.setVisible(bool(notes))
        self.host.set_figure_size(*self.fig.get_size_inches())
        self.canvas.draw_idle()
        self.tab.sync_soon() if hasattr(self.tab, "sync_soon") else None

    @property
    def dark(self):
        ef = getattr(self.canvas, "_canvas_invert", None)
        return ef is not None and ef.isEnabled()
