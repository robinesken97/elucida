"""elucida/tabs/hplc.py - Tab „HPLC + TGA“: Chromatogramme (HPLC/GC), TGA und DSC, dazu Peaktabellen aus Berichten.

Jede Messung ist ein Eintrag (`st["entries"]`, Aufbau in core/lab_curves.py) mit eigener Auswertung; gezeigt wird die gewählte
(`current`). Achsen, Texte und Lagen gelten je Messung (`label_view`, `size_key`). Gerechnet wird in core/lab_curves.py; die
Bedienung steht in tabs/hplc_panel.py. Peaks, Grenzen, Basislinie, Bezugsmasse und exotherme Richtung wählt immer der Nutzer.
"""
from __future__ import annotations

import contextlib
import html
import json
import re
import uuid
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QFileDialog, QGroupBox, QPushButton, QVBoxLayout

from elucida.app import project as PRJ
from elucida.app import removal as RM
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import lab_curves as LC
from elucida.core import ocr as OCR
from elucida.core import tables as TBL
from elucida.core import tddft as X
from elucida.core import uvvis as core
from elucida.core.calc_common import sig
from elucida.formats import report_text as TXT
from elucida.tabs import base as TABS

GAP = 20                                                  # Abstand gestapelter Kurven in % der höchsten
AREA = "#1764e8"
SUB = {"chrom": "hplc", "report": "hplc", "tga": "thermal", "dsc": "thermal"}      # Unterordner von data/
FLOW_AX = {"W/g": "W g$^{-1}$", "mW": "mW"}


def unit_math(u):
    """„mAU“, „W/g“, „mW/mg“ -> Achseneinheit ohne Schrägstrich."""
    a, _, b = u.partition("/")
    return f"{a} {b}$^{{-1}}$" if b else a


_COLUMN = re.compile(r"\b(?:C(?:4|8|18|30)|[A-Z]{2,}-\d+)\b")     # Säulen: C18, IA-3, OD-3 sind weder Formel noch Hochzahl


def cond_html(text):
    """Messbedingungen als HTML: Formeln und Einheiten wie in der SI, Säulennamen bleiben, wie sie dastehen."""
    from elucida.si.lines import chem_html
    parts, at = [], 0
    for m in _COLUMN.finditer(text or ""):
        parts += [chem_html(text[at:m.start()]), m.group(0)]
        at = m.end()
    return "".join(parts) + chem_html((text or "")[at:])


class LabFigure(X.SimpleFigure):
    """SimpleFigure + Flächen über der Basislinie, Hilfslinien und Grenzen; alles selbst beschnitten (MuPDF kennt keine
    Clip-Pfade in SVG)."""

    def _line_mask(self, n, pad=3):
        """Labels stehen auch nicht auf den Hilfslinien (Stufe, Tangente, Basislinie)."""
        own = self.spectra
        self.spectra = list(own) + [{"x": x, "y": y} for x, y, _ls in self.cfg.get("aux_lines") or []]
        try:
            return super()._line_mask(n, pad)
        finally:
            self.spectra = own

    def _plot(self, sticks):
        super()._plot(sticks)
        cfg, ax = self.cfg, self.ax
        (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
        w = max(0.5, 0.8 * cfg.get("scale", 1.0))
        for x, y, b, color in cfg.get("fills") or []:
            m = (x >= min(x0, x1)) & (x <= max(x0, x1))
            if m.sum() > 1:
                ax.fill_between(x[m], np.clip(b[m], y0, y1), np.clip(y[m], y0, y1), color=color, alpha=0.28, lw=0, zorder=0.6)
        for x, y, ls in cfg.get("aux_lines") or []:
            cx, cy = core.clip_polyline(np.asarray(x, float), np.asarray(y, float), (x0, x1), (y0, y1))
            if len(cx):
                ax.plot(cx, cy, color="0.45", lw=w, ls=ls, zorder=1.5)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)


class HplcTab(TABS.FigureTab):
    LABEL_CARD = True
    STATE_KEY = "hplc"
    GUIDE, GUIDE_ACTION = "hplc", ("guide_add", "add_files")
    COLOR_ROLES = (("col_area", AREA, "lab_col_area"),)
    RESET_KEEP = ("entries", "current")
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, x_min=0.0, x_max=100.0, ymax=0.0, entries=[], current=None, show_area=True,
                         peak_labels="t", show_limits=True)
    X_RANGE = (-300.0, 10000.0, 2, 1.0)
    _now = None                                               # Eintrag, der gerade gezeichnet wird (Export aller Messungen)

    # -- Einträge -------------------------------------------------------------------------------------------
    def entries(self):
        return self.st.get("entries") or []

    def current_entry(self):
        """Gezeigte Messung (gewählt, sonst die erste) oder None."""
        es = self.entries()
        return self._now or next((e for e in es if e["uid"] == self.st.get("current")), es[0] if es else None)

    @contextlib.contextmanager
    def showing(self, e):
        old, self._now = self._now, e
        try:
            yield
        finally:
            self._now = old

    def data(self, e):
        """Gelesene Datei (Bericht: None); unlesbar: Ausnahme mit Grund."""
        if e["kind"] == "report":
            return None
        key = ("lab", e["file"], json.dumps(e.get("cols"), sort_keys=True), "chrom" if e["kind"] == "chrom" else "thermal")
        return self.cache(key, lambda: LC.read(e))

    def result(self, e):
        """Auswertung eines Eintrags (core/lab_curves.evaluate); Ausnahme, wenn die Datei fehlt oder unlesbar ist."""
        c = getattr(self.main, "compound", None) or {}
        return LC.evaluate(e, self.data(e), c.get("formula") or "", self.molar_mass())

    def molar_mass(self):
        from elucida.tabs.compound import formula_mass
        c = getattr(self.main, "compound", None) or {}
        try:
            return float(c.get("mw") or 0) or (formula_mass(c["formula"]) if c.get("formula") else None)
        except (TypeError, ValueError):
            return None

    # -- Dateien --------------------------------------------------------------------------------------------
    def add_files(self):
        if not self.main.ensure_project():
            return
        ps, _ = QFileDialog.getOpenFileNames(
            self, T("lab_add_title"), self.main.settings.value("last_dir", ""),
            f"{T('lab_flt')} (*.txt *.csv *.arw *.asc *.dat *.pdf {' '.join('*' + x for x in OCR.IMAGE_EXT)});;{T('flt_all')}")
        self.load_files(ps)

    def load_files(self, ps):
        """Messdateien am Inhalt erkennen, PDF und Bilder als Bericht laden. -> neue Einträge"""
        new, memo = [], {} if len(ps) > 1 else None
        for p in map(str, ps):
            ext = Path(p).suffix.lower()
            if ext == ".pdf" or ext in OCR.IMAGE_EXT or TXT.kind(p) == "peaks":
                new += self.load_report(p)
                continue
            try:
                kind = LC.detect(p)
            except OSError as ex:
                self.main.error(f"{Path(p).name}: {ex}")
                continue
            cols = None
            if kind is None:
                kind, cols = self.ask_columns(p, memo)
                if kind is None:
                    continue
            new += self.load_curve(p, kind, cols)
        if new:
            self.st["current"] = new[0]["uid"]
            self.loaded(new)
            self.timer.start()
        return new

    def ask_columns(self, p, memo=None):
        """Freie Textdatei: Spalten und Einheiten wählt der Nutzer (app/column_dialog.py). -> („chrom“ | „thermal“ | None, Argumente
        für `read_columns`)"""
        from elucida.app import column_dialog as CD
        reason, name = T("lab_unknown", name=Path(p).name), Path(p).name
        try:
            kind = LC.free_kind(p) or self.main._ask_kind(name, ("chrom", "thermal"))
            if kind is None:
                raise ValueError(reason)
            qs = [CD.Quantity(k, T(text), units) for k, text, units in LC.COLUMNS[kind]]
            ch = CD.choose(self, p, qs, LC.MODULE[kind].inspect, lambda c: LC.MODULE[kind].read_columns(p, **LC.column_args(kind, c)),
                           LC.NEED[kind], reason, memo)
        except ValueError as ex:
            self.main.error(str(ex))
            return None, None
        return (None, None) if ch is None else (kind, LC.column_args(kind, ch))

    def load_curve(self, p, kind, cols=None):
        e = {"kind": "chrom" if kind == "chrom" else "tga", "file": p, **({"cols": cols} if cols else {})}
        try:
            d = LC.read(e)
            kinds = ["chrom"] if kind == "chrom" else LC.thermal_kinds(d)
        except (OSError, ValueError) as ex:
            self.main.error(str(ex))
            return []
        f = self.main.import_file(p, PRJ.data_sub(SUB[e["kind"]]))
        out = []
        for k in kinds:
            label = Path(p).stem.replace("_", " ") + (f" {k.upper()}" if len(kinds) > 1 else "")
            out.append(dict(e, uid=uuid.uuid4().hex[:8], kind=k, file=f, label=label))
        self.st["entries"] = self.entries() + out
        return out

    def load_report(self, p):
        """Bericht (PDF, Bild, Text): nur Kandidaten, bestätigt wird in der Karte."""
        try:
            from elucida.formats import report_tables as RT
            RT.read_peaks(p) if RT.is_text(p) else RT.needs_ocr(p)
            if Path(p).suffix.lower() in OCR.IMAGE_EXT:
                from PIL import Image
                with Image.open(p) as im:
                    im.verify()
        except Exception as ex:                                # beschädigtes PDF oder Bild, unvollständiger Textbericht
            self.main.error(str(ex) if Path(p).name in str(ex) else f"{Path(p).name}: {ex}")
            return []
        e = {"uid": uuid.uuid4().hex[:8], "kind": "report", "file": self.main.import_file(p, PRJ.data_sub("hplc")),
             "label": Path(p).stem.replace("_", " "), "rows": []}
        self.st["entries"] = self.entries() + [e]
        return [e]

    def loaded(self, new):
        """Nach dem Laden (neue Oberfläche: Karte mit der ersten offenen Frage)."""

    def remove(self, e):
        def drop():
            self.st["entries"] = [x for x in self.entries() if x is not e]
            if self.st.get("current") == e["uid"]:
                self.st["current"] = None
            uid = e["uid"]                                       # was nur zu dieser Messung gehört: Achsen, Texte, Lagen
            for x in self.entries():
                if uid in (x.get("with") or []):
                    self.set_with(x, [u for u in x["with"] if u != uid])
            if self.st.get("axes"):
                self.st["axes"] = {k: v for k, v in self.st["axes"].items() if k.partition(":")[0] != uid}
            if self.st.get("extra_labels"):
                self.st["extra_labels"] = [x for x in self.st["extra_labels"] if x.get("view") != uid]
            if self.st.get("text_over"):
                self.st["text_over"] = {k: v for k, v in self.st["text_over"].items() if not isinstance(v, dict) or v.get("view") != uid}
            self.st["layout"] = {k: v for k, v in (self.st.get("layout") or {}).items() if ":" + uid not in k}
            self.timer.start()
        return RM.remove(self, [e], drop, e["label"])

    def update_entry(self, e, **kw):
        """Angaben ändern; None = Angabe zurücknehmen."""
        for k, v in kw.items():
            if v is None:
                e.pop(k, None)
            else:
                e[k] = v
        self.timer.start()

    # -- Oberfläche (die bisherige Spalte bleibt leer: bedient wird in tabs/hplc_panel.py) ------------------------
    def build_controls(self):
        self._results = {}
        g = QGroupBox(T("lab_files"))
        self.btn_add = QPushButton(T("guide_add"))
        self.btn_add.clicked.connect(self.add_files)
        v = QVBoxLayout(g)
        v.addWidget(self.btn_add)
        v.addWidget(STYLE.HintLabel(T("lab_old_ui")))
        self.lv.addWidget(g)
        name, grid = STYLE.name_table, STYLE.summary_grid
        m = T("hcell_meas")
        self.tbl_peaks = name(grid([m, "#", T("ov_name"), T("lab_col_t"), T("lab_col_range"), T("lab_col_height"), T("lab_col_area"),
                                    T("lab_col_pct")]), "peaks", "Peaks", csv=True)
        self.tbl_ratio = name(grid([m, T("lab_col_quantity"), "Peaks", T("lab_col_value")]), "ratios", "ee and dr", csv=True)
        self.tbl_tga = name(grid([m, T("lab_col_from"), T("lab_col_to"), T("lab_col_loss"), T("lab_col_solvate"), T("lab_col_calc"), "Δ [%]"]),
                            "TGA_steps", "TGA", csv=True)
        self.tbl_dsc = name(grid([m, T("lab_col_from"), T("lab_col_to"), T("lab_col_onset"), T("lab_col_max"), "Δh [J g⁻¹]", "ΔH [kJ mol⁻¹]",
                                  T("lab_col_kind")]), "DSC_peaks", "DSC", csv=True)
        self.page_res = QGroupBox(T("tab_results"))
        v = QVBoxLayout(self.page_res)
        self._heads = [(STYLE.table_head(T(k), t), t) for k, t in (("lab_tbl_peaks", self.tbl_peaks), ("lab_tbl_ratio", self.tbl_ratio),
                                                                    ("lab_tbl_tga", self.tbl_tga), ("lab_tbl_dsc", self.tbl_dsc))]
        for head, t in self._heads:
            v.addWidget(head)
            v.addWidget(t)
        v.addStretch(1)

    def arrange(self):
        super().arrange()
        self.to_right(self.page_res, T("tab_results"))

    def result_empty(self):
        for head, t in self._heads:
            head.setVisible(t.rowCount() > 0)
            t.setVisible(t.rowCount() > 0)
        return [(self.page_res, not any(t.rowCount() for _h, t in self._heads))]

    def sync_widgets(self):
        """Texterkennung fertig (core/ocr.start): die Karte zeigt die Kandidaten beim nächsten Abgleich."""

    # -- Ansicht je Messung -----------------------------------------------------------------------------------
    def label_view(self):
        e = self.current_entry()
        return e["uid"] if e else ""

    def size_key(self):
        e = self.current_entry()
        return super().size_key() + (f":{e['uid']}{self.y_kind()}" if e else "")

    def layout(self):
        """Nur ansehen trägt nichts ein: hier gibt es je Messung einen eigenen Platz, sonst wüchse die Datei mit jeder gezeigten."""
        if not self._style and self.size_key() not in self.st["layout"]:
            return {}
        return super().layout()

    def put_layout(self, key, pos):
        self.st["layout"].setdefault(self.size_key(), {})[key] = pos

    def y_kind(self):
        """Mit weiteren Messungen trägt die y-Achse etwas anderes (Versatz, normiert): eigener Bereich, eigene Lagen der Labels."""
        e = self.current_entry()
        if not e or not e.get("with"):
            return ""
        return (":over" if e.get("place") == "over" else ":stack") + ("n" if self.normed(e) else "")

    def reset_defaults(self):
        self.st.pop("axes", None)
        super().reset_defaults()

    # -- Abbildung ----------------------------------------------------------------------------------------------
    def evaluate_all(self):
        """{uid: Ergebnis | Ausnahme} aller Messungen, wie es in Tabelle, Bild und Text steht."""
        out = {}
        for e in self.entries():
            try:
                if not Path(e["file"]).exists() and e["kind"] != "report":
                    raise ValueError(T("hcell_gone", f=Path(e["file"]).name))
                out[e["uid"]] = self.result(e)
            except (OSError, ValueError) as ex:
                out[e["uid"]] = ex
        return out

    def figure_spec(self):
        e = self.current_entry()
        self._results = self.evaluate_all()
        self.show_results()
        if e is None or e["kind"] == "report":
            return None
        r = self._results[e["uid"]]
        if isinstance(r, Exception):
            self.note_unreadable(e["file"], r)
            return None
        for n in dict.fromkeys(r["notes"]):
            self.add_note(n)
        self.roles_idle = {} if e["kind"] != "tga" else {"col_area": "lab_idle_area"}
        spec = self.entry_spec(e, r)
        if spec is None:
            return None
        cfg, curves, labels = spec
        more, skipped = self.others(e, spec)
        for g, why in skipped:
            self.add_note(T("lab_with_skip", name=g["label"], why=why))
        if more:
            cfg, curves, labels = self.together(e, spec, more)
        else:
            low, top = cfg["pads"]
            cfg["ylim"] = self._ylim(self._seen(curves[0]["x"], curves[0]["y"]), top, low)
        return cfg, curves, labels, []

    def entry_spec(self, e, r):
        """Bild einer Messung für sich -> (cfg mit `pads` = Luft unten und oben, Kurven, Labels) oder None."""
        cfg = self.base_cfg()
        cfg["legend"] = False
        spec = {"chrom": self.chrom_spec, "tga": self.tga_spec, "dsc": self.dsc_spec}[e["kind"]](cfg, e, r)
        return spec and spec[:3]

    # -- mehrere Messungen in einem Bild -------------------------------------------------------------------------
    @staticmethod
    def normed(e):
        return e["kind"] == "chrom" and bool(e.get("norm")) and bool(e.get("with"))

    def set_with(self, e, uids):
        """Weitere Messungen im Bild von e (Reihenfolge der Chips); gleiche Farben werden verschieden."""
        order = [x["uid"] for x in self.entries()]
        e["with"] = sorted(set(uids), key=order.index)
        if not e["with"]:
            e.pop("with")
            return
        used = [self.color_of(e).lower()]
        for x in self.entries():
            if x["uid"] in e["with"]:
                if self.color_of(x).lower() in used:
                    x["color"] = next((c for c in TABS.PALETTE if c.lower() not in used), self.color_of(x))
                used.append(self.color_of(x).lower())

    def _top(self, e, x, y):
        """Höchster Wert im gezeigten Bereich der x-Achse des Bilds von e."""
        own = self.own_x(e)
        m = (x >= min(own)) & (x <= max(own)) if own else np.ones(len(x), bool)
        return float(np.nanmax(y[m])) if m.any() else 0.0

    def own_x(self, e):
        return ((self.st.get("axes") or {}).get(e["uid"]) or {}).get("x")

    def others(self, e, spec=None):
        """Weitere Messungen im Bild von e -> ([(Eintrag, spec, Faktor für x)], [(Eintrag, Grund, warum nicht)]). Gleiche Achsen sind
        Pflicht: umgerechnet wird nur die Zeiteinheit."""
        out, bad = [], []
        gs = [g for g in self.entries() if g["uid"] in (e.get("with") or []) and g["kind"] == e["kind"] and g is not e]
        r = self._results.get(e["uid"])
        if not gs or r is None or isinstance(r, Exception):
            return out, bad
        spec = spec or self.entry_spec(e, r)
        if spec is None:
            return out, bad
        norm = self.normed(e)
        for g in gs:
            q, why, fx, sp = self._results.get(g["uid"]), "", 1.0, None
            if q is None or isinstance(q, Exception):
                why = T("lab_unreadable")
            elif e["kind"] == "chrom":
                a, b = q["curve"]["t_unit"], r["curve"]["t_unit"]
                fx = 1.0 if a == b else {("s", "min"): 1 / 60, ("min", "s"): 60.0}.get((a, b))
                why = T("lab_ask_tunit") if not a or not b or fx is None else "" if norm or q["curve"]["y_unit"] == r["curve"]["y_unit"] else T("lab_with_yunit")
            elif q["curve"]["T"] is None:
                why = " ".join(q["todo"])
            if not why:
                sp = self.entry_spec(dict(g, in_pct=e.get("in_pct")), q)
                if e["kind"] != "chrom" and (sp[0]["xlabel"], sp[0]["ylabel"]) != (spec[0]["xlabel"], spec[0]["ylabel"]):
                    why = T("lab_with_axis")
                elif norm and min(self._top(e, spec[1][0]["x"], spec[1][0]["y"]), self._top(e, sp[1][0]["x"] * fx, sp[1][0]["y"])) <= 0:
                    why = T("lab_with_nomax")
            out.append((g, sp, fx)) if not why else bad.append((g, why))
        return out, bad

    def together(self, e, spec, more):
        """Bild von e mit weiteren Messungen: e unten, die anderen in der Reihenfolge der Chips darüber oder auf derselben Nulllinie.
        Jede Messung ist fertig ausgewertet (Flächen, Grenzen, Labels); sie wird nur als Ganzes verschoben und auf Wunsch durch ihren
        höchsten Wert geteilt. `val` behält die Werte der Datei (CSV)."""
        cfg, own, parts = dict(spec[0]), self.own_x(e), []
        norm, stack = self.normed(e), e.get("place") != "over"
        for x, (c, curves, labels), fx in [(e, spec, 1.0)] + more:
            cx, cy = curves[0]["x"] * fx, curves[0]["y"]
            f = 1.0 / self._top(e, cx, cy) if norm else 1.0
            m = (cx >= min(own)) & (cx <= max(own)) if own else np.ones(len(cx), bool)
            seen = cy[m] * f if m.any() else cy * f
            parts.append((x, c, curves[0], labels, fx, f, float(np.nanmin(seen)), float(np.nanmax(seen))))
        high = max(q[7] - q[6] for q in parts) or 1.0
        gap, top = float(e.get("gap", GAP)) / 100 * high, None
        out, labs, lows, tops = [], [], [], []
        cfg["fills"], cfg["aux_lines"] = [], []
        for x, c, curve, labels, fx, f, lo, hi in parts:
            off = 0.0 if top is None or not stack else top + gap - lo
            top = hi + off
            color = curve["color"]
            own_c = {} if x is e else {"color": color}
            out.append(dict(curve, x=curve["x"] * fx, y=curve["y"] * f + off, val=curve["y"], ylabel=c["ylabel"],
                            moved=", ".join([T("cp_h_norm"), T("cp_up")][:1 + (off != 0.0)]) if f != 1.0 else ""))
            cfg["fills"] += [(a * fx, y * f + off, b * f + off, col if x is e else color) for a, y, b, col in c.get("fills") or []]
            cfg["aux_lines"] += [(np.asarray(a, float) * fx, np.asarray(y, float) * f + off, ls) for a, y, ls in c.get("aux_lines") or []]
            labs += [dict(q, key=q["key"] if x is e else f"label_{x['uid']}_{q['key'][6:]}", lam=q["lam"] * fx, y=q["y"] * f + off, off_lines=True, **own_c)
                     for q in labels]
            lows.append(lo + off - c["pads"][0] * high)
            tops.append(hi + off + c["pads"][1] * high)
        xs = [v for q in parts for v in (q[4] * q[1]["xlim"][0], q[4] * q[1]["xlim"][1])]
        cfg.update(xlim=[min(xs), max(xs)], ylim=[min(lows), max(tops)], legend=True, legend_beside=True, many=True)
        if norm:
            cfg["ylabel"] = "normalized " + ("absorbance" if all(q[1]["ylabel"].startswith("absorbance") for q in parts) else "signal")
        if stack:
            cfg["y_axis"] = "no_numbers"                       # mit Versatz wären Zahlen falsch
        return cfg, out[::-1] if stack else out, labs          # Legende von oben nach unten wie im Bild

    def color_of(self, e):
        return e.get("color") or "#000000"

    def area_color(self):
        return TABS.role_color(self.st, "col_area", AREA)

    @staticmethod
    def _ylim(y, top=0.2, low=0.06):
        lo, hi = float(np.nanmin(y)), float(np.nanmax(y))
        span = (hi - lo) or abs(hi) or 1.0
        return [lo - low * span, hi + top * span]

    def _seen(self, x, y):
        """y im gezeigten Bereich der x-Achse (eigener Bereich: die y-Achse passt sich an)."""
        own = self.axes_own().get("x")
        if own:
            m = (x >= min(own)) & (x <= max(own))
            return y[m] if m.any() else y
        return y

    def chrom_spec(self, cfg, e, r):
        c, st = r["curve"], self.st
        t, y = c["t"], c["y"]
        cfg["xlabel"] = "retention time" + (f" [{c['t_unit']}]" if c["t_unit"] else "")
        cfg["ylabel"] = ("absorbance" if c["y_unit"] in ("mAU", "AU") else "signal") + (f" [{unit_math(c['y_unit'])}]" if c["y_unit"] else "")
        cfg["xlim"], cfg["pads"] = [float(t[0]), float(t[-1])], (0.06, 0.2)
        cfg["fills"], cfg["aux_lines"], labels = [], [], []
        if r["res"] is not None:
            base = LC.CHR.baseline(t, y, [(x["a"], x["b"]) for x in r["rows"]], r["res"]["kind"], r["res"]["points"], r["res"]["half"])
            for i, x in enumerate(r["rows"]):
                m = (t > x["a"]) & (t < x["b"])
                tt = np.concatenate([[x["a"]], t[m], [x["b"]]])
                yy, bb = np.interp(tt, t, y), base(tt, i)
                if st["show_area"]:
                    cfg["fills"].append((tt, yy, bb, self.area_color()))
                    cfg["aux_lines"].append((tt, bb, "-"))
                text = self.peak_label(x)
                if text:
                    labels.append({"key": f"label_pk_{x['id']}", "lam": x["t_R"], "y": float(np.interp(x["t_R"], t, y)), "text": text, "near": True})
        curve = {"x": t, "y": y, "color": self.color_of(e), "label": e["label"], "uid": e["uid"], "ls": "-"}
        return cfg, [curve], labels, []

    def peak_label(self, x):
        """Beschriftung eines Peaks nach der Wahl unter „Texte“; ein eigener Name steht davor."""
        how, t = self.st["peak_labels"], f"{core.round_half_up(x['t_R'], 2):.2f}"
        out = {"t": t, "pct": f"{core.round_half_up(x['percent'], 1):.1f}%", "both": f"{t}\n{core.round_half_up(x['percent'], 1):.1f}%",
               "name": x["name"] or str(x["n"])}.get(how, "")
        return f"{x['name']}\n{out}" if out and x["name"] and how != "name" else out

    @staticmethod
    def _t_axis(c):
        return "T" + (f" [{c['T_unit']}]" if c["T_unit"] else "")         # Einheit nur, wenn sie feststeht

    def tga_spec(self, cfg, e, r):
        c = r["curve"]
        if c["T"] is None:
            for n in r["todo"]:
                self.add_note(n)
            return None
        x, y = c["T"], c["y"]
        pct = c["unit"] == "%" or e.get("in_pct") and c["unit"] == "mg"
        if pct and c["unit"] == "mg":
            y = 100.0 * y / y[0]
        cfg["xlabel"], cfg["ylabel"] = self._t_axis(c), "mass" + (" [%]" if pct else f" [{c['unit']}]" if c["unit"] else "")
        cfg["xlim"], cfg["pads"] = [float(np.nanmin(x)), float(np.nanmax(x))], (0.06, 0.08)
        cfg["aux_lines"], labels = [], []
        for s in r["rows"]:
            if s["res"] is None:
                continue
            ya, yb = (float(np.interp(v, x, y)) for v in (s["a"], s["b"]))
            if self.st["show_limits"]:
                cfg["aux_lines"] += [([s["a"], s["b"]], [ya, ya], (0, (3, 3))), ([s["b"], s["b"]], [ya, yb], "-")]
            labels.append({"key": f"label_st_{s['id']}", "lam": s["b"], "y": (ya + yb) / 2, "text": f"−{core.round_half_up(s['res']['loss'], 2):.2f}%",
                           "off_lines": True})
        curve = {"x": x, "y": y, "color": self.color_of(e), "label": e["label"], "uid": e["uid"], "ls": "-",
                 **({"raw": c["y"], "raw_q": "m", "raw_u": " mg", "how": T("cp_h_start")} if y is not c["y"] else {})}
        return cfg, [curve], labels, []

    def dsc_spec(self, cfg, e, r):
        c = r["curve"]
        if c["T"] is None:
            for n in r["todo"]:
                self.add_note(n)
            return None
        x, y = c["T"], c["y"]
        exo = f" (exo {e['exo']})" if e.get("exo") else ""
        cfg["xlabel"], cfg["ylabel"] = self._t_axis(c), "heat flow" + (f" [{unit_math(c['unit'])}]" if c["unit"] else "") + exo
        cfg["xlim"] = [float(np.nanmin(x)), float(np.nanmax(x))]
        cfg["fills"], cfg["aux_lines"], labels = [], [], []
        order = np.argsort(x, kind="stable")
        xs, ys = x[order], y[order]
        for p in r["rows"]:
            if p["area"] is None:
                continue
            a = p["area"]
            f = 1.0 if e["exo"] == "down" else -1.0             # Kern rechnet endotherm positiv: zurück in die Rohdaten
            mass = 1.0 if c["unit"] == "W/g" else r["mass"]
            m = (xs > p["a"]) & (xs < p["b"])
            tt = np.concatenate([[p["a"]], xs[m], [p["b"]]])
            bb = np.interp(tt, [p["a"], p["b"]], [v * f * mass for v in a["base"]])
            yy = np.interp(tt, xs, ys)
            if self.st["show_area"]:
                cfg["fills"].append((tt, yy, bb, self.area_color()))
                cfg["aux_lines"].append((tt, bb, "-"))
            o, lines = p["onset"], []
            if o is not None:
                k = f * mass
                g = lambda v: (o["baseline"][0] + o["baseline"][1] * v) * k                                # noqa: E731
                if self.st["show_limits"]:                      # Basislinie davor und Tangente bis auf Peakhöhe
                    rise = abs(float(np.interp(a["T_peak"], xs, ys)) - g(a["T_peak"])) / (abs(o["slope"]) * mass or 1.0)
                    top = min(a["T_peak"], o["T_onset"] + rise)
                    end = o["T_onset"] + 0.15 * (top - o["T_onset"])
                    cfg["aux_lines"] += [([o["base"][0], end], [g(o["base"][0]), g(end)], (0, (3, 3))),
                                         ([o["T_onset"], top], [g(o["T_onset"]), g(top) + o["slope"] * k * (top - o["T_onset"])], (0, (3, 3)))]
                lines.append(f"$T_{{\\mathrm{{onset}}}}$ = {core.round_half_up(o['T_onset'], 1):.1f} °C")
            lines.append(f"$T_{{\\mathrm{{peak}}}}$ = {core.round_half_up(a['T_peak'], 1):.1f} °C")
            lines.append(f"$\\Delta H$ = {sig(a['dH_kJ_mol'])} kJ mol$^{{-1}}$" if a["dH_kJ_mol"] is not None else f"$\\Delta h$ = {sig(a['dh'])} J g$^{{-1}}$")
            yp = float(np.interp(a["T_peak"], xs, ys))
            labels.append({"key": f"label_dsc_{p['id']}", "lam": a["T_peak"], "y": yp, "text": "\n".join(lines), "off_lines": True,
                           "side": "above" if yp >= float(np.interp(a["T_peak"], tt, bb)) else "below"})
        sides = {x["side"] for x in labels}                    # Platz für die Labels auf der Seite der Peaks
        cfg["pads"] = (0.24 if "below" in sides else 0.06, 0.24 if "above" in sides or not sides else 0.08)
        curve = {"x": x, "y": y, "color": self.color_of(e), "label": e["label"], "uid": e["uid"], "ls": "-"}
        return cfg, [curve], labels, []

    def build(self, fig):
        quiet = core.LOG
        core.LOG = lambda *a: None
        try:
            spec = self.figure_spec()
        finally:
            core.LOG = quiet
        if spec is None:
            return None
        cfg, curves, labels, sticks = spec
        self.axes_apply(cfg)
        core.setup_fonts(TABS.plt, cfg)
        return LabFigure(TABS.plt, cfg, curves, labels, self.layout(), fig=fig, sticks=sticks, legend=bool(cfg["legend"]))

    def hover_text(self, x, val, name):
        e = self.current_entry()
        q, u = ("t", self.F.cfg["xlabel"].partition("[")[2].rstrip("]")) if e and e["kind"] == "chrom" else ("T", "°C")
        if val is None:
            return f"{q} = {x:.2f} {u}"
        from elucida.core import figtexts as FT
        ylab = next((c["ylabel"] for c in self.F.curves if c.get("ylabel") and c.get("label") == name), self.F.cfg["ylabel"])
        unit = (FT.to_plain(ylab) or "").partition("[")[2].partition("]")[0]      # Werte immer wie in der Datei, auch normiert gezeichnet
        sym = {"tga": "m", "dsc": "Φ"}.get(e["kind"] if e else "", "A" if unit in ("mAU", "AU") else "I")
        return f"{q} = {x:.2f} {u}    {sym} = {val:.5g} {unit}".rstrip() + f"    {name}"

    def hover_note(self, c, i):
        return "; ".join(x for x in (super().hover_note(c, i), c.get("moved", "")) if x)

    # -- Ergebnisse ---------------------------------------------------------------------------------------------
    def shown_results(self):
        """[(Eintrag, Ergebnis)] der lesbaren Messungen."""
        return [(e, r) for e in self.entries() if not isinstance(r := self._results.get(e["uid"]), (Exception, type(None)))]

    def show_results(self):
        from elucida.si.lines import chem_plain
        N, R = STYLE.num, core.round_half_up
        num = lambda v, d: "–" if v is None else N(f"{R(v, d):.{d}f}", v)                                  # noqa: E731
        g4 = lambda v: "–" if v is None else N(sig(v, 4), v)                                              # noqa: E731
        many, peaks, ratios, tga, dsc = len(self.entries()) > 1, [], [], [], []
        def units(e, r):
            """(Zeit, Höhe, Fläche) einer Messung; Bericht: nur die Zeit steht fest."""
            c = r["curve"] or {"t_unit": e.get("t_unit") or "", "y_unit": ""}
            return c["t_unit"], c["y_unit"], f"{c['y_unit']}·{c['t_unit']}" if c["y_unit"] and c["t_unit"] else ""
        def places(vals, least=0):
            """Nachkommastellen, mit denen alle Grenzen einer Spalte vollständig dastehen (eingegeben: höchstens drei)."""
            return max([least] + [len(f"{v:.3f}".rstrip("0").partition(".")[2]) for v in vals])
        rows_of = lambda *kinds: [x for e, r in self.shown_results() if e["kind"] in kinds for x in r["rows"] if x.get("a") is not None]   # noqa: E731
        dp, dt, dd = places([v for x in rows_of("chrom") for v in (x["a"], x["b"])], 2), *(places([v for x in rows_of(k) for v in (x["a"], x["b"])]) for k in ("tga", "dsc"))
        us = [units(e, r) for e, r in self.shown_results() if e["kind"] in ("chrom", "report") and r["rows"]]
        same = [len({u[k] for u in us}) < 2 for k in range(3)]
        for k, col, key in ((0, 3, "lab_col_t"), (0, 4, "lab_col_range"), (1, 5, "lab_col_height"), (2, 6, "lab_col_area")):
            u = us[0][k] if us and same[k] else ""
            self.tbl_peaks.horizontalHeaderItem(col).setText(T(key) + (f" [{u}]" if u else ""))
        for e, r in self.shown_results():
            if e["kind"] in ("chrom", "report"):
                name = e["label"]
                if us and not all(same) and r["rows"]:           # verschiedene Einheiten: sie stehen bei der Messung
                    name += f" ({', '.join(u for u, s in zip(units(e, r), same) if u and not s) or T('lab_no_unit')})"
                for x in r["rows"]:
                    rng = f"{x['a']:.{dp}f}–{x['b']:.{dp}f}" if x.get("a") is not None else "–"
                    peaks.append([name, str(x["n"]), x.get("name") or "–", num(x["t_R"], 2), rng, g4(x.get("height")), g4(x.get("area")),
                                  num(x.get("percent"), 1)])
                for k in ("ee", "dr"):
                    if r[k]:
                        v = num(r["ee"]["ee"], 1) + " %" if k == "ee" else ":".join(f"{R(q, 0):.0f}" for q in r["dr"]["dr"])
                        ratios.append([e["label"], k, " / ".join(map(str, r[k]["peaks"])), N(v, r["ee"]["ee"]) if k == "ee" else v])
            elif e["kind"] == "tga":
                for x in r["rows"]:
                    if x["res"]:
                        loss = x["res"]["loss"]
                        d = None if x["calc"] is None else R(loss, 2) - R(x["calc"], 2)
                        tga.append([e["label"], f"{x['a']:.{dt}f}", f"{x['b']:.{dt}f}", num(loss, 2), chem_plain(x["solvate"] or "–"), num(x["calc"], 2),
                                    "–" if d is None else N(core.fmt_num(d, 2, sign=True), d)])
            else:
                for x in r["rows"]:
                    if x["area"]:
                        a = x["area"]
                        dsc.append([e["label"], f"{x['a']:.{dd}f}", f"{x['b']:.{dd}f}", num(x["onset"]["T_onset"] if x["onset"] else None, 1), num(a["T_peak"], 1),
                                    N(sig(a["dh"]), a["dh"]), "–" if a["dH_kJ_mol"] is None else N(sig(a["dH_kJ_mol"]), a["dH_kJ_mol"]),
                                    T("lab_endo" if a["endo"] else "lab_exo")])
        for t, rows in ((self.tbl_peaks, peaks), (self.tbl_ratio, ratios), (self.tbl_tga, tga), (self.tbl_dsc, dsc)):
            STYLE.fill_summary(t, rows, hidden=() if many else (0,))
        for head, t in self._heads:
            head.setVisible(t.rowCount() > 0)

    KPI_WITHOUT_FIGURE = True

    def kpis(self):
        e = self.current_entry()
        r = self._results.get(e["uid"]) if e else None
        if r is None or isinstance(r, Exception):
            return []
        R = core.round_half_up
        if e["kind"] in ("chrom", "report"):
            out = ([("ee", f"{R(r['ee']['ee'], 1):.1f} %")] if r["ee"] else []) + \
                ([("dr", ":".join(f"{R(v, 0):.0f}" for v in r["dr"]["dr"]))] if r["dr"] else [])
            ps = [x for x in r["rows"] if x.get("percent") is not None]
            if not out and len(ps) > 1:
                x = max(ps, key=lambda x: x["percent"])
                out = [(T("lab_kpi_area", n=x["n"]), f"{R(x['percent'], 1):.1f} %")]
            return out
        if e["kind"] == "tga":
            x = next((x for x in r["rows"] if x["res"]), None)
            return [] if x is None else [(T("lab_kpi_loss"), f"{R(x['res']['loss'], 2):.2f} %")] + (
                [(T("ea_calc"), f"{R(x['calc'], 2):.2f} %")] if x["calc"] is not None else [])
        x = next((x for x in r["rows"] if x["area"]), None)
        if x is None:
            return []
        a = x["area"]
        return ([("T_onset", f"{R(x['onset']['T_onset'], 1):.1f} °C")] if x["onset"] else [("T_peak", f"{R(a['T_peak'], 1):.1f} °C")]) + [
            ("ΔH", f"{sig(a['dH_kJ_mol'])} kJ mol⁻¹") if a["dH_kJ_mol"] is not None else ("Δh", f"{sig(a['dh'])} J g⁻¹")]

    # -- Text ------------------------------------------------------------------------------------------------------
    @TBL.marks
    def methods_text(self):
        from elucida.si.lines import chem_plain

        def formulas(e, r):
            """Gas und Solvat mit tiefgestellten Ziffern."""
            r = dict(r, rows=[dict(x, solvate=chem_plain(x["solvate"])) if x.get("solvate") else x for x in r["rows"]])
            return dict(e, gas=chem_plain(e["gas"])) if e.get("gas") else e, r
        res = [(e, LC.methods(*formulas(e, r), self.molar_mass(), marked=True)) for e, r in self.shown_results()]
        res = [(e, t) for e, t in res if t]
        title = {"chrom": "Chromatogram", "report": "Chromatography report", "tga": "Thermogravimetric analysis", "dsc": "Differential scanning calorimetry"}
        out = []
        for e, t in res:
            twin = sum(x["kind"] == e["kind"] for x, _t in res) > 1
            out.append((f"{title[e['kind']]}{' (' + e['label'] + ')' if twin else ''}: " if len(res) > 1 else "") + t)
        for e, _sfx in self.figure_items():                    # Normieren gilt nur für das Bild und steht deshalb für sich
            more = self.others(e)[0] if self.normed(e) else []
            if more:
                names = [x["label"] for x in [e] + [g for g, _s, _f in more]]
                out.append(f"For the figure, the chromatograms {', '.join(names[:-1])} and {names[-1]} were each divided by their highest signal"
                           f"{self._norm_range(e)}. Areas, area percentages and ratios refer to the data as recorded.")
        return "\n\n".join(out)

    def _norm_range(self, e):
        own, r = self.own_x(e), self._results.get(e["uid"])
        return f" between {min(own):g} and {max(own):g} {r['curve']['t_unit']}" if own else ""

    def _conditions(self, e):
        """Angaben in der Klammer der Unterschrift."""
        from elucida.si.lines import chem_html
        r, cond = self._results.get(e["uid"]), (e.get("cond") or "").strip()
        parts = [cond_html(cond)] if cond else []
        if e["kind"] == "chrom":
            lam = None if r is None or isinstance(r, Exception) else r["curve"]["wavelength"] or e.get("lam")
            return parts + ([f"detection at {core.round_half_up(lam, 0):.0f} nm"] if lam and "nm" not in cond else [])
        if e.get("rate"):
            parts.append(f"{e['rate']:g} K min<sup>-1</sup>")
        if e.get("gas"):
            parts.append(chem_html(e["gas"]))
        if e["kind"] == "dsc" and e.get("exo"):
            parts.append(f"exothermic signals point {e['exo']}")
        return parts

    def caption_of(self, e, name):
        b, st = f"<b>{html.escape(name)}</b>", self.st
        more = [g for g, _s, _f in self.others(e)[0]]
        es = [e] + more
        conds = ["; ".join(self._conditions(x)) for x in es]
        paren = lambda t: f" ({t})" if t else ""                                                          # noqa: E731
        kind = {"chrom": "Chromatograms" if more else "Chromatogram", "tga": "Thermogravimetric analysis", "dsc": "Differential scanning calorimetry"}[e["kind"]]
        if more:
            same = len(set(conds)) == 1                        # gleiche Bedingungen stehen einmal
            stack = e.get("place") != "over"
            h = f"{kind} of {b}{paren(conds[0]) if same else ''}{', from bottom to top' if stack else ''}: " + ", ".join(
                html.escape(x["label"]) + ("" if same else paren(c)) for x, c in zip(es, conds)) + "."
            if self.normed(e):
                h += f" Each chromatogram is divided by its highest signal{self._norm_range(e)}."
            if stack:
                h += " Curves are offset vertically."
        else:
            h = f"{kind} of {b}{paren(conds[0])}."
        rs = [r for x in es if not isinstance(r := self._results.get(x["uid"]), (Exception, type(None)))]
        if e["kind"] == "chrom":
            shown = any(r["res"] is not None for r in rs)
            if shown and st["show_area"]:
                h += " Shaded: integrated areas."
            what = {"t": "retention times", "pct": "area percentages", "both": "retention times and area percentages"}.get(st["peak_labels"])
            return h + (f" Labels: {what}." if shown and what else "")
        if e["kind"] == "tga" and e.get("in_pct"):
            h += " Mass relative to the first data point shown."
        if e["kind"] == "dsc" and st["show_area"] and any(x["area"] for r in rs for x in r["rows"]):
            h += " Shaded: integrated peak" + ("s." if more else ".")
        return h

    def si_caption(self, name):
        e = self.current_entry()
        return self.caption_of(e, name) if e and e["kind"] != "report" else ""

    # -- Export ------------------------------------------------------------------------------------------------------
    def figure_items(self):
        """[(Eintrag, Namensteil)] der Abbildungen für SI und Export (core/lab_curves.figure_items)."""
        return LC.figure_items(self.entries())

    def figure_suffix(self):
        """Namensteil der gezeigten Abbildung (app/exporting.py)."""
        e = self.current_entry()
        return next((s for x, s in self.figure_items() if x is e), "") or (f"{LC.SUFFIX[e['kind']]}_{core.safe_name(e['label']).replace(' ', '_')}"
                                                                            if e else "")       # steht sonst in einer anderen Abbildung

    def caption_for(self, name, rest):
        """Unterschrift zu einer Exportdatei nach ihrem Namensteil."""
        e = next((x for x, s in self.figure_items() if s == rest), None)
        if e is None and rest and rest == self.figure_suffix():
            e = self.current_entry()
        return self.caption_of(e, name) if e else ""

    def draw_entry(self, fig, e):
        with self.showing(e):
            return self.build(fig)

    def figures(self):
        """(Eintrag, Namensteil, Abbildung) aller Messungen, nacheinander gebaut."""
        for e, sfx in self.figure_items():
            fig = TABS.MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
            TABS.FigureCanvasAgg(fig)
            F = self.draw_entry(fig, e)
            for g, why in self.others(e)[1]:                   # hat keine eigene Abbildung: nie still weglassen
                self.main.skip_part(T("lab_with_skip", name=g["label"], why=why), part=T("tab_hplc"))
            if F is not None:
                yield e, sfx, F

    def export_to(self, base: Path):
        from elucida.app.exporting import save_figure
        base, out = Path(base).resolve(), []
        for _e, sfx, F in self.figures():
            out += save_figure(F, base.with_name(base.name + sfx))
        try:
            txt = self.methods_text()
        except Exception as ex:                                # Bilder und Daten bleiben; der Text fehlt mit Meldung
            self.main.skip_part(ex, part=self.STATE_KEY)
            txt = ""
        if not out and not txt:
            raise RuntimeError(T("tab_empty"))
        if txt:
            out.append(base.with_name(base.name + "_methods.txt"))
            out[-1].write_text(txt + "\n", encoding="utf-8")
        return out

    def si_figure(self, out_dir, name):
        out = []
        for e, sfx, F in self.figures():
            svg = Path(out_dir) / f"{core.safe_name(name)}_{self.STATE_KEY}{sfx}.svg"
            out += [TABS.si_image(F, svg), ("figcap", self.caption_of(e, name))]
        return out
