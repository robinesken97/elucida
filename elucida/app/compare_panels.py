"""
elucida/app/compare_panels.py - Vergleichsart „Zusammenstellung“: mehrere Vergleiche (CV-Stapel, SWV, Spektren …) und
fertige Abbildungen als Felder a, b, c einer Abbildung.

Nichts wird neu ausgewertet und nichts verkleinert: jeder Vergleich wird mit seinem eigenen Tab in der Größe seines
Felds gezeichnet (gleiche Schriftgröße und Linien in allen Feldern) und als Vektorgrafik eingesetzt. Zwei Durchgänge:
der erste misst die Ränder der Achsen, der zweite setzt sie in jeder Spalte auf dieselbe Linie.
"""
from __future__ import annotations

import copy
import io
import json
import tempfile
import traceback
from pathlib import Path

import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure as MplFigure
from matplotlib.transforms import Bbox, BboxTransformTo, TransformedBbox
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog, QGroupBox,
                               QHBoxLayout, QHeaderView, QLineEdit, QMenu, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from elucida.app import comparison as CMP
from elucida.app import project as PRJ
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.app.style import HINT_CSS, make_form
from elucida.core import images as IMG
from elucida.core import uvvis as core
from elucida.si import presets as PRE
from elucida.tabs import base as TABS

LETTERS = {"(a)": "({})", "a)": "{})", "a": "{}", "A": "{}", "none": ""}   # Stil -> Muster; „A“ = Großbuchstaben
STD_W_CM = 8 * 2.54                                 # Breite, auf die sich die Schriftgrößen des Programms beziehen
PREVIEW_PX = 220                                    # dpi der Felder in der Vorschau (Export: dpi der Abbildung)
IMAGE_EXT = (".svg", ".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff")
NO_PANEL = (None, "table", "panels")                # Arten, die kein Feld sein können
OWN_X = ("hcell", "mo", "geo")                      # Arten ohne gemeinsame x-Größe (H-Zelle setzt ihre Achse selbst, Namen, Moleküle)


def rows_of(panels):
    """Felder in Zeilen: „neben dem vorigen“ setzt ein Feld in dieselbe Zeile."""
    rows = []
    for p in panels:
        if p.get("beside") and rows:
            rows[-1].append(p)
        else:
            rows.append([p])
    return rows


def slots(panels, width, gap):
    """-> ({Schlüssel: (x, y von oben, Breite, Höhe) in cm}, Gesamthöhe). Eine Zeile ist so hoch wie ihr höchstes Feld."""
    out, y = {}, 0.0
    for row in rows_of(panels):
        total = sum(float(p.get("share") or 1.0) for p in row)
        room, x = width - gap * (len(row) - 1), 0.0
        h = max(float(p.get("h") or 7.0) for p in row)
        for p in row:
            w = room * float(p.get("share") or 1.0) / total
            out[p["key"]] = (x, y, w, h)
            x += w + gap
        y += h + gap
    return out, max(y - gap, 1.0)


class PanelFigure(core.Figure):
    """Fertige Felder an festen Stellen, dazu die Buchstaben (ziehbar). `panels`: [dict(key, rgba, pdf, clip, rect)]."""

    def __init__(self, cfg, panels, letters, layout, fig):
        self.cfg, self.layout, self.fig = cfg, layout or {}, fig
        self.parts = [p["measure"] for p in panels if p.get("measure")]      # Schrift der Felder für die Prüfung der SI
        self.results, self.curves, self.spectra, self.curve_texts = [], [], [], []
        self.axes_items, self.ann_items, self.tight_off = {}, {}, {}
        self.legend = self.ax2 = self._inset_table = None
        self._inset_beside = False
        fig.clear()
        fig.set_size_inches(cfg["figsize_in"], forward=False)
        self.ax = fig.add_axes([0, 0, 1, 1])
        self.ax.set_axis_off()
        self.ax.set(xlim=(0, 1), ylim=(0, 1))
        W, H = (v * 2.54 for v in cfg["figsize_in"])
        self.panel_axes, self.boxes = {}, {}
        for p in panels:
            x, y, w, h = p["rect"]
            box = Bbox.from_bounds(x / W, 1 - (y + h) / H, w / W, h / H)
            self.boxes[p["key"]] = box
            if p.get("rgba") is None:
                continue
            rh, rw = p["rgba"].shape[:2]
            pos = box
            if p.get("fit"):                                  # fremde Abbildung: Seitenverhältnis bleibt, mittig
                strip = min(0.3 * h, 1.5 * core.axis_title_size(cfg) / 72 * 2.54) if letters else 0.0   # Platz für den Buchstaben
                k = min(w / rw, (h - strip) / rh)
                bw, bh = rw * k / W, rh * k / H
                pos = Bbox.from_bounds(box.x0 + (box.width - bw) / 2, box.y0 + ((h - strip) / H - bh) / 2, bw, bh)
            a = fig.add_axes(pos, zorder=1)
            a.imshow(p["rgba"], interpolation="antialiased", interpolation_stage="rgba", aspect="auto")
            a.set_axis_off()
            a._vector = (p["pdf"], p["clip"]) if p.get("pdf") else None
            self.panel_axes[p["key"]] = a
        self.ax.set_zorder(2)                                 # Buchstaben über den Feldern
        self.ax.patch.set_alpha(0)
        for key, text in letters:
            tr = BboxTransformTo(TransformedBbox(self.boxes[key], fig.transFigure))   # Lage im eigenen Feld
            pos = self.layout.get(f"letter_{key}") or (0.0, 1.0)
            self.ann_items[f"letter_{key}"] = self.ax.annotate(
                text, xy=tuple(pos), xycoords=tr, textcoords=tr, xytext=tuple(pos), ha="left", va="top",
                annotation_clip=False, fontsize=core.axis_title_size(cfg), fontweight="bold", zorder=5)

    def export(self):
        self.axes_items = self.panel_axes                     # nur beim Speichern: Felder sind nicht ziehbar
        try:
            super().export()
        finally:
            self.axes_items = {}


class PanelsTab(CMP.CompareTab):
    KIND = "panels"
    SI_PAGE = True
    GUIDE = "panels"
    COLORED = ORDERED = False
    LABEL_CARD = False
    TEXT_OPTS = ()
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, ymax=0.0, panels=[], width=16.0, gap=0.3, letters="(a)", font=100.0,
                         align=True, shared_x=True)
    RESET_KEEP = ("members", "panels")

    def __init__(self, main, state):
        self._info = {}
        super().__init__(main, state)
        self.canvas.mpl_connect("button_press_event", self._pick)

    # -- Karten -----------------------------------------------------------------------
    def common_box(self):
        g = super().common_box()                              # Breite und Höhe kommen aus der Anordnung: nur Formate
        for i in range(5):
            g.layout().setRowVisible(i, False)
        return g

    def _members_card(self):
        g = QGroupBox(T("cmp_pn_panels"))
        v = QVBoxLayout(g)
        row = QHBoxLayout()
        for txt, d in (("↑", -1), ("↓", 1)):
            b = STYLE.list_button(txt)
            b.clicked.connect(lambda _=False, d=d: self.move_row(self.tbl.currentRow(), self.tbl.currentRow() + d))
            row.addWidget(b)
        self.btn_add = QPushButton(STYLE.icon("add"), T("cmp_pn_add"))
        self.btn_add.setToolTip(T("cmp_pn_add_tip"))
        self.add_menu = QMenu(self.btn_add)
        self.add_menu.aboutToShow.connect(self._fill_menu)
        self.btn_add.setMenu(self.add_menu)
        row.addWidget(self.btn_add, 1)
        b = STYLE.list_button("−")
        b.setToolTip(T("cmp_pn_remove_tip"))
        b.clicked.connect(self.remove_panel)
        row.addWidget(b)
        v.addLayout(row)
        self.tbl = QTableWidget(0, 2)
        self.tbl.setHorizontalHeaderLabels([T("cmp_pn_panel"), T("cmp_pn_content")])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tbl.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        STYLE.empty_note(self.tbl, T("cmp_pn_empty"))
        self.tbl.currentCellChanged.connect(lambda *_: self.show_member())
        self.tbl.cellDoubleClicked.connect(lambda *_: self.open_panel())
        v.addWidget(self.tbl)
        TABS.RowDrag(self.tbl, self.move_row)
        self.btn_refresh = QPushButton(STYLE.icon("reset"), T("cmp_refresh"))
        self.btn_refresh.setToolTip(T("cmp_refresh_tip"))
        self.btn_refresh.clicked.connect(self.page.refresh_snapshots)
        v.addWidget(self.btn_refresh)
        self.lbl_status = STYLE.HintLabel("")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setStyleSheet(HINT_CSS)
        v.addWidget(self.lbl_status)
        self.lv.addWidget(g)

    def kind_controls(self):
        st = self.st
        self.det = QGroupBox(T("cmp_pn_selected"))
        f = make_form(self.det)
        self.cmb_src = QComboBox()
        self.cmb_src.currentIndexChanged.connect(self.detail_changed)
        f.addRow(T("cmp_pn_content"), self.cmb_src)
        self.sp_height = QDoubleSpinBox(decimals=1, minimum=2.0, maximum=30.0, singleStep=0.5, suffix=" cm")
        self.sp_height.valueChanged.connect(self.detail_changed)
        f.addRow(T("cmp_pn_height"), self.sp_height)
        self.cb_beside = QCheckBox(T("cmp_pn_beside"))
        self.cb_beside.toggled.connect(self.detail_changed)
        f.addRow(self.cb_beside)
        self.sp_share = QDoubleSpinBox(decimals=1, minimum=0.2, maximum=5.0, singleStep=0.1, prefix="× ")
        self.sp_share.setToolTip(T("cmp_pn_share_tip"))
        self.sp_share.valueChanged.connect(self.detail_changed)
        f.addRow(T("cmp_pn_share"), self.sp_share)
        self.ed_text = QLineEdit()
        self.ed_text.setPlaceholderText(T("cmp_pn_caption_ph"))
        self.ed_text.editingFinished.connect(self.detail_changed)
        f.addRow(T("cmp_pn_caption"), self.ed_text)
        self.btn_open = QPushButton(T("cmp_pn_open"))
        self.btn_open.clicked.connect(self.open_panel)
        f.addRow(self.btn_open)
        self.form_det = f
        self.lv.addWidget(self.det)

        g = QGroupBox(T("cmp_pn_layout"))
        f = make_form(g)
        self.sp_width = QDoubleSpinBox(decimals=1, minimum=5.0, maximum=40.0, singleStep=0.5, suffix=" cm",
                                       value=st["width"])
        f.addRow(T("cmp_pn_width"), self.sp_width)
        self.sp_gap = QDoubleSpinBox(decimals=1, minimum=0.0, maximum=5.0, singleStep=0.1, suffix=" cm", value=st["gap"])
        f.addRow(T("cmp_pn_gap"), self.sp_gap)
        self.sp_font = QDoubleSpinBox(decimals=0, minimum=50, maximum=200, singleStep=5, suffix=" %", value=st["font"])
        self.sp_font.setToolTip(T("cmp_pn_font_tip"))
        f.addRow(T("cmp_pn_font"), self.sp_font)
        self.cmb_letters = QComboBox()
        for k in LETTERS:
            self.cmb_letters.addItem(T("cmp_pn_no_letters") if k == "none" else k, k)
        self.cmb_letters.setCurrentIndex(max(0, self.cmb_letters.findData(st["letters"])))
        f.addRow(T("cmp_pn_letters"), self.cmb_letters)
        self.cb_align = QCheckBox(T("cmp_pn_align"))
        self.cb_align.setToolTip(T("cmp_pn_align_tip"))
        self.cb_align.setChecked(st["align"])
        f.addRow(self.cb_align)
        self.cb_shared = QCheckBox(T("cmp_pn_shared"))
        self.cb_shared.setToolTip(T("cmp_pn_shared_tip"))
        self.cb_shared.setChecked(st["shared_x"])
        f.addRow(self.cb_shared)
        for w in (self.sp_width, self.sp_gap, self.sp_font):
            w.valueChanged.connect(self.changed)
        self.cmb_letters.currentIndexChanged.connect(self.changed)
        for w in (self.cb_align, self.cb_shared):
            w.toggled.connect(self.changed)
        self.lv.addWidget(g)
        self.fill_panels()

    def collect(self):
        self.st.update(width=self.sp_width.value(), gap=self.sp_gap.value(), font=self.sp_font.value(),
                       letters=self.cmb_letters.currentData(), align=self.cb_align.isChecked(),
                       shared_x=self.cb_shared.isChecked())

    # -- Felder -----------------------------------------------------------------------
    def sources(self):
        """Andere Vergleiche des Projekts, die ein Feld füllen können: {uid: Eintrag}."""
        return {it["uid"]: it for it in self.page.items() if it.get("kind") not in NO_PANEL}

    def file_path(self, p):
        f = Path(p.get("file") or "")
        return f if f.is_absolute() else Path(self.page.pdir) / f

    def name_of(self, p):
        if p["kind"] == "file":
            return self.file_path(p).name
        it = self.sources().get(p.get("uid"))
        return it["name"] if it else T("cmp_pn_gone")

    def letter(self, i):
        style = self.st["letters"]
        ch = chr(ord("a") + i % 26)
        return LETTERS.get(style, "({})").format(ch.upper() if style == "A" else ch)

    def _fill_menu(self):
        self.add_menu.clear()
        for uid, it in self.sources().items():
            self.add_menu.addAction(f"{it['name']} ({T('cmp_kind_' + it['kind'])})", lambda u=uid: self.add_panel(uid=u))
        if self.add_menu.isEmpty():
            self.add_menu.addAction(T("cmp_pn_none")).setEnabled(False)
        self.add_menu.addSeparator()
        self.add_menu.addAction(T("cmp_pn_file"), self.choose_file)

    def add_panel(self, uid=None, file=None):
        import uuid
        p = {"key": uuid.uuid4().hex[:8], "kind": "file" if file else "cmp", "h": 7.0}
        p.update({"file": file} if file else {"uid": uid})
        self.st["panels"].append(p)
        self.fill_panels(len(self.st["panels"]) - 1)
        self.render()

    def choose_file(self):
        """Fertige Abbildung (z. B. aus `figures` einer Verbindung); von außerhalb wird sie ins Projekt kopiert."""
        path, _ = QFileDialog.getOpenFileName(self, T("cmp_pn_file"), str(self.page.pdir),
                                              T("cmp_pn_file_filter") + " (" + " ".join("*" + e for e in IMAGE_EXT) + ")")
        if path:
            self.add_file(path)

    def add_file(self, path):
        root, path = Path(self.page.pdir).resolve(), Path(path).resolve()
        if root not in path.parents:
            path = Path(PRJ.import_file(root, path, "comparisons/images")).resolve()
        self.add_panel(file=path.relative_to(root).as_posix() if root in path.parents else str(path))

    def current_panel(self):
        r = self.tbl.currentRow()
        return self.st["panels"][r] if 0 <= r < len(self.st["panels"]) else None

    def remove_panel(self):
        p = self.current_panel()
        if p is None:
            return
        r = self.tbl.currentRow()
        self.st["panels"].remove(p)
        self.fill_panels(min(r, len(self.st["panels"]) - 1))
        self.render()

    def move_row(self, src, dst):
        ps = self.st["panels"]
        if not (0 <= src < len(ps) and 0 <= dst < len(ps)) or src == dst:
            return
        ps.insert(dst, ps.pop(src))
        self.fill_panels(dst)
        self.render()

    def open_panel(self):
        p = self.current_panel()
        if p is not None and p["kind"] == "cmp" and p.get("uid") in self.sources():
            self.page.open(p["uid"])

    def fill_panels(self, row=None):
        self._loading = True
        ps = self.st["panels"]
        row = self.tbl.currentRow() if row is None else row
        self.tbl.setRowCount(len(ps))
        for i, p in enumerate(ps):
            for c, txt in enumerate((self.letter(i) or str(i + 1), self.name_of(p))):
                self.tbl.setItem(i, c, QTableWidgetItem(txt))
        if ps:
            self.tbl.setCurrentCell(min(max(row, 0), len(ps) - 1), 1)
        STYLE.fit_columns(self.tbl)
        STYLE.fit_check_table(self.tbl, 8)
        self._loading = False
        self.show_member()
        self.sync_status()

    fill_members = fill_panels

    def refresh_kinds(self):
        """[(Art, Zustand)] der gezeigten Vergleiche: danach richtet sich „Aktualisieren“."""
        src = self.sources()
        return [(src[p["uid"]]["kind"], src[p["uid"]].get("st") or {}) for p in self.st["panels"]
                if p["kind"] == "cmp" and p.get("uid") in src]

    def names_where(self, *tests):
        out, src = [[] for _ in tests], self.sources()
        for it in (src.get(p.get("uid")) for p in self.st["panels"] if p["kind"] == "cmp"):
            st = (it or {}).get("st") or {}
            for m in st.get("members") or []:                 # nur die im gezeigten Vergleich angehakten Verbindungen
                r = self.page.records.get(m["dir"]) if m.get("on", True) else None
                for names, t in zip(out, tests):
                    if r is not None and t(r, it["kind"], st) and r["name"] not in names:
                        names.append(r["name"])
        return out

    def sync_status(self):
        bad, old, kept = self.names_where(CMP.outdated, CMP.by_old_rule, CMP.by_kept_rule)
        self.lbl_status.setText("\n".join(([T("cmp_need_refresh", names=", ".join(bad))] if bad else [])
                                          + ([T("cmp_old_rule", names=", ".join(old))] if old else [])
                                          + ([T("cmp_kept_rule", names=", ".join(kept))] if kept else [])))
        self.lbl_status.setVisible(bool(bad or old or kept))
        self.btn_refresh.setText(T("cmp_refresh" if bad or not old else "cmp_reevaluate"))
        self.btn_refresh.setVisible(bool(bad or old))

    def show_member(self):
        if not hasattr(self, "sp_height") or self._loading:
            return
        p = self.current_panel()
        self._loading = True
        cmp_ = p is not None and p["kind"] == "cmp"
        self.cmb_src.clear()
        if cmp_:
            for uid, it in self.sources().items():
                self.cmb_src.addItem(it["name"], uid)
            if p.get("uid") not in self.sources():
                self.cmb_src.addItem(T("cmp_pn_gone"), p.get("uid"))
            self.cmb_src.setCurrentIndex(max(0, self.cmb_src.findData(p.get("uid"))))
        elif p is not None:
            self.cmb_src.addItem(self.name_of(p), None)
        self.cmb_src.setEnabled(cmp_)
        if p is not None:
            self.sp_height.setValue(float(p.get("h") or 7.0))
            self.cb_beside.setChecked(bool(p.get("beside")))
            self.sp_share.setValue(float(p.get("share") or 1.0))
            self.ed_text.setText(p.get("caption") or "")
            self.ed_text.setPlaceholderText(T("cmp_pn_caption_ph" if cmp_ else "cmp_pn_caption_file"))
        self.cb_beside.setEnabled(self.tbl.currentRow() > 0)
        self.form_det.setRowVisible(self.sp_share, p is not None and any(
            p in r and len(r) > 1 for r in rows_of(self.st["panels"])))
        self.form_det.setRowVisible(self.btn_open, cmp_)
        self.det.setEnabled(p is not None)
        self._loading = False

    def detail_changed(self, *_):
        p = self.current_panel()
        if self._loading or p is None:
            return
        if p["kind"] == "cmp" and self.cmb_src.currentData():
            p["uid"] = self.cmb_src.currentData()
        p["h"] = self.sp_height.value()
        for k, v, auto in (("beside", self.cb_beside.isChecked(), False), ("share", self.sp_share.value(), 1.0),
                           ("caption", self.ed_text.text().strip(), "")):
            if v != auto:
                p[k] = v
            else:
                p.pop(k, None)
        self.fill_panels()
        self.timer.start()

    def _pick(self, ev):
        """Klick auf ein Feld im Bild wählt es in der Liste, Doppelklick öffnet seinen Vergleich."""
        if self.F is None or ev.x is None or ev.button != 1:
            return
        x, y = self.fig.transFigure.inverted().transform((ev.x, ev.y))
        for i, p in enumerate(self.st["panels"]):
            box = self.F.boxes.get(p["key"])
            if box is not None and box.contains(x, y):
                self.tbl.setCurrentCell(i, 1)
                if ev.dblclick:
                    self.open_panel()
                return

    # -- Abbildung --------------------------------------------------------------------
    def size_key(self):
        return "panels"

    def scale(self):
        return self.st["width"] / STD_W_CM * self.st["font"] / 100.0

    def base_cfg(self):
        _s, h = slots(self.st["panels"], self.st["width"], self.st["gap"])
        keep = {k: self.st[k] for k in ("size", "w_cm", "h_cm")}
        self.panel = {"scale": self.scale()}
        self.st.update(size="custom", w_cm=self.st["width"], h_cm=h)
        try:
            return super().base_cfg()
        finally:
            self.st.update(keep)

    def build(self, fig):
        return self.compose(fig, PREVIEW_PX if fig is self.fig else None)

    def compose(self, fig, dpi):
        st = self.st
        cfg = self.base_cfg()
        core.setup_fonts(TABS.plt, cfg)
        rects, _h = slots(st["panels"], st["width"], st["gap"])
        done = self.draw_panels(rects, dpi or cfg["dpi"])
        self._info = done
        if not any(d.get("rgba") is not None for d in done.values()):
            return None
        letters = [(p["key"], self.letter(i)) for i, p in enumerate(st["panels"]) if st["letters"] != "none"]
        return PanelFigure(cfg, [dict(done[k], key=k, rect=r) for k, r in rects.items()], letters, self.layout(), fig)

    def draw_panels(self, rects, dpi):
        """{Schlüssel: dict(rgba, pdf, clip, caption, curves, fit)}. Gezeichnet wird nur, was sich geändert hat: Messung
        (Ränder, x-Achse) und fertiges Feld liegen getrennt im Speicher der Seite, der Schlüssel enthält alles, was das
        Bild bestimmt."""
        st, src, out, work = self.st, self.sources(), {}, []
        for i, p in enumerate(st["panels"]):
            it = src.get(p.get("uid")) if p["kind"] == "cmp" else None
            if p["kind"] == "file":
                out[p["key"]] = self.file_panel(p)
            elif it is None:
                self.add_note(T("cmp_pn_gone_note"))
                out[p["key"]] = {}
            else:
                on = {m["dir"] for m in (it.get("st") or {}).get("members") or []}
                key = json.dumps([it, rects[p["key"]][2:], self.scale(), self.letter(i), self.main.text_format(it["kind"]),
                                  [[d, r["name"], r["structure"], {k: e.get("fp") for k, e in r["tabs"].items()}]
                                   + ([r["nmr1d"]] if it["kind"] == "nmr" else [])
                                   for d, r in self.page.records.items() if d in on]], sort_keys=True, default=str)
                work.append((p, it, i, key))
        cache = self.page.__dict__.setdefault("_panel_cache", {})
        pages = {}

        def tab_of(p, it):
            if p["key"] not in pages:
                pages[p["key"]] = self._sub_page(it, rects[p["key"]])
            return pages[p["key"]].tab
        try:
            for p, it, i, key in work:                        # Durchgang 1: Feld für sich, Ränder messen
                if ("m", key) not in cache:
                    cache["m", key] = self._measure(tab_of(p, it), it, i)
            looks = self._looks({p["key"]: cache["m", key] for p, _it, _i, key in work})
            for p, it, i, key in work:                        # Durchgang 2: Achsen auf einer Linie
                m, k = cache["m", key], p["key"]
                if m.get("x") is None:
                    out[k] = {"notes": m["notes"]}
                    continue
                full = ("p", key, dpi, json.dumps(looks[k], sort_keys=True, default=float))
                if full not in cache:
                    tab = tab_of(p, it)
                    tab.panel = looks[k]
                    F, _fig = self._figure(tab)
                    cache[full] = dict(self._picture(F, dpi), caption=tab.si_caption(""), notes=m["notes"],
                                       curves=(F.curves, F.cfg.get("xlabel") or m["x"][0] or "x", F.cfg.get("ylabel", "y")),
                                       axes=tuple(map(float, F.ax.get_position().bounds)), xlim=tuple(map(float, F.ax.get_xlim())))
                out[k] = cache.pop(full)
                cache[full] = out[k]                          # zuletzt Benutztes nach hinten
        finally:
            for page in pages.values():
                page.item = None
                page.dispose()
        for old in list(cache)[:max(0, len(cache) - 40)]:
            del cache[old]
        for d in out.values():
            for n in d.get("notes") or ():
                self.add_note(n)
        return out

    def file_panel(self, p):
        path = self.file_path(p)
        try:
            if path.suffix.lower() in IMG.VECTOR_EXT:
                a = IMG.load_structure(path)
                return {"rgba": a["rgba"], "pdf": a.get("pdf"), "clip": a.get("clip"), "fit": True}
            return {"rgba": np.asarray(IMG.open_any_image(path)), "fit": True}
        except Exception as ex:
            self.note_unreadable(str(path), ex)
            return {}

    def _sub_page(self, it, rect):
        """Nie gezeigte Seite mit dem Vergleich in der Größe des Felds (wie für die Gesamt-SI)."""
        page = CMP.ComparePage(self.page.pub)
        page.pdir, page._restoring, page.records = self.page.pdir, True, self.page.records
        item = page.item = copy.deepcopy(it)
        page.sync_members(item)
        sub, (_x, _y, w, h) = item["st"], rect
        old = "std" if sub.get("size", "half_a4") == "std" else f"{sub.get('w_cm', 16.0):g}x{sub.get('h_cm', 11.0):g}"
        lay = copy.deepcopy((sub.get("layout") or {}).get(old) or {})   # von Hand Gezogenes bleibt
        sub.update(size="custom", w_cm=w, h_cm=h, layout={f"{w:g}x{h:g}": lay})
        page.build()
        page.tab.panel = {"scale": self.scale(), "letter": bool(self.letter(0))}
        return page

    def _measure(self, tab, it, i):
        """Ränder der Achse (Zoll), Text und Bereich der x-Achse, Hinweise; „x“ None = nichts zu zeigen."""
        try:
            tab.notes_begin()
            F, fig = self._figure(tab)
        except Exception as ex:
            self.main.log_signal.emit(traceback.format_exc())
            return {"x": None, "notes": [f"{it['name']}: {ex}"]}
        notes = [f"{it['name']}: {n}" for n in tab._notes]
        if F is None:
            return {"x": None, "notes": notes or [T("cmp_pn_no_data", name=it["name"])]}
        b, fw = F.ax.get_position(), fig.get_size_inches()[0]
        return {"notes": notes, "kind": it["kind"], "x": (F.cfg.get("xlabel"), tuple(map(float, F.ax.get_xlim()))), "breaks": F.cfg.get("x_breaks") or [],
                "margins": (float(b.x0 * fw + self._letter_room(F, i)), float(max(0.03, (1 - b.x1) * fw)))}

    def _looks(self, got):
        """{Schlüssel: Vorgaben des Felds}: Achsen einer Spalte auf derselben Linie; gleiche x-Größe untereinander:
        gleicher Bereich, Zahlen und Titel nur unter dem untersten."""
        place = {p["key"]: (r, c, len(row)) for r, row in enumerate(rows_of(self.st["panels"])) for c, p in enumerate(row)}
        ok = {k: m for k, m in got.items() if m.get("x") is not None}
        cols, out = {}, {}
        for k in ok:
            cols.setdefault(place[k][1:], []).append(k)
        for keys in cols.values():
            keys.sort(key=lambda k: place[k][0])
            for i, k in enumerate(keys):
                pn = out[k] = {"scale": self.scale(), "letter": bool(self.letter(0)), "margins": ok[k]["margins"]}
                if self.st["align"] and len(keys) > 1:
                    pn["margins"] = tuple(max(ok[q]["margins"][s] for q in keys) for s in (0, 1))
                # nur dieselbe Größe (Text der Achse samt Referenz); die H-Zelle setzt ihre Achse selbst
                same = [q for q in keys if ok[q]["x"][0] == ok[k]["x"][0] and ok[q]["kind"] not in OWN_X and ok[q]["breaks"] == ok[k]["breaks"]
                        and (not ok[k]["breaks"] or ok[q]["x"] == ok[k]["x"])]     # unterbrochene Achse: nur mit genau derselben
                if self.st["shared_x"] and k in same and len(same) > 1:
                    lims = [ok[q]["x"][1] for q in same]
                    lo, hi = min(min(v) for v in lims), max(max(v) for v in lims)
                    pn["xlim"] = [hi, lo] if lims[0][0] > lims[0][1] else [lo, hi]
                    nxt = keys[i + 1] if i + 1 < len(keys) else None
                    pn["inner"] = nxt in same and place[nxt][0] == place[k][0] + 1
        return out

    def _letter_room(self, F, i):
        """So viel (Zoll) muss die Achse nach rechts, damit der Buchstabe oben links weder die Zahlen noch den Titel der
        y-Achse berührt."""
        text = self.letter(i)
        if not text:
            return 0.0
        rend, dpi, cfg = F._renderer(), F.fig.dpi, F.cfg
        probe = F.fig.text(0, 1, text, fontsize=core.axis_title_size(cfg), fontweight="bold", va="top")
        box, pad = probe.get_window_extent(rend), 0.05 * dpi
        probe.remove()
        need = 0.0
        for a in [F.ax.yaxis.label] + F.ax.get_yticklabels():
            if a.get_visible() and a.get_text():
                b = a.get_window_extent(rend)
                if b.y1 > box.y0 - pad and b.y0 < F.fig.bbox.height:
                    need = max(need, box.x1 + pad - b.x0)
        return need / dpi

    @staticmethod
    def _figure(tab):
        fig = MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
        FigureCanvasAgg(fig)
        return tab.build(fig), fig

    @staticmethod
    def _picture(F, dpi):
        """Feld als Pixelbild und als PDF-Seite ohne Hintergrund, beide genau in der Größe des Felds."""
        size = PRE.measure(F)
        F.fig.savefig(buf := io.BytesIO(), format="rgba", dpi=dpi, facecolor="white")
        w, h = (int(v * dpi) for v in F.fig.get_size_inches())
        data = np.frombuffer(buf.getvalue(), np.uint8)
        if data.size != w * h * 4:                            # Rundung der Pixelzahl
            h = round(data.size / 4 / w)
        with tempfile.TemporaryDirectory() as tmp:
            F.cfg.update(output=str(Path(tmp) / "panel.pdf"), extra_formats=[], facecolor="none")
            for a in F.fig.axes:
                if a not in F.axes_items.values():
                    a.patch.set_alpha(0)
            F.export()
            pdf = (Path(tmp) / "panel.pdf").read_bytes()
        import pymupdf
        with pymupdf.open("pdf", pdf) as doc:
            clip = tuple(doc[0].rect)
        return {"rgba": data.reshape(h, w, 4), "pdf": pdf, "clip": clip, "measure": size}

    # -- Unterschrift, Export ---------------------------------------------------------
    def si_caption(self, name):
        """„(a) Cyclic voltammograms of … (b) Square-wave voltammograms of …“ aus den Unterschriften der Felder."""
        out = []
        for i, p in enumerate(self.st["panels"]):
            txt = CMP._esc(p["caption"]) if p.get("caption") else (self._info.get(p["key"]) or {}).get("caption") or ""
            if txt:
                out.append(f"<b>({chr(ord('a') + i % 26)})</b> " + (txt if txt.endswith(".") else txt + "."))
        return " ".join(out)

    def export_to(self, base: Path):
        """Abbildung; dazu je Feld seine gezeichneten Kurven als CSV (`…_a_data.csv`)."""
        out = [p for p in super().export_to(base) if not p.name.endswith("_data.csv")]
        base = Path(base).resolve()
        base.with_name(base.name + "_data.csv").unlink(missing_ok=True)     # eigene, leere Datei von eben
        for i, p in enumerate(self.st["panels"]):
            got = (self._info.get(p["key"]) or {}).get("curves")
            if got and got[0]:
                f = base.with_name(f"{base.name}_{chr(ord('a') + i % 26)}_data.csv")
                TABS.write_curves_csv(f, *got)
                out.append(f)
        return out


TABS.GUIDE_HEAD.setdefault("panels", TABS.GUIDE_HEAD["compare"])        # Hilfe-Link: Abschnitt „Vergleich“ des Handbuchs
