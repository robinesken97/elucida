"""TD-DFT-Tab (Overlay) in der neuen Oberfläche: jede Kurve ein Chip. Die Karte einer Rechnung beginnt mit Verschiebung und
Bandenbreite (die Kurve lässt sich dann auch im Bild ziehen), die einer Messung nennt nur bei ε Konzentration und Schichtdicke.
„Anregungen“ und „NTO“ haben eigene Themen. Rechnung, Zustand, Abbildung und Export kommen unverändert aus `OverlayTab`."""
from pathlib import Path

import numpy as np
from matplotlib.transforms import Bbox
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QFileDialog, QMenu, QWidget

from elucida.app import panel as P
from elucida.app import panel_pages as PP
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.tabs import base as TABS
from elucida.tabs.base import OverlayTab
from elucida.tabs.energy_panel import second_axis_row, sync_second_axis
from elucida.tabs.entry_panel import EntryPanelTab
from elucida.tabs.hand_panel import HandPanelTab
from elucida.tabs.panel_tab import PageFigure

EV_NM = 1239.84198


class _Ghost(QWidget):
    """Kurve während des Ziehens (gestrichelt), bis die Abbildung neu gezeichnet ist."""

    def __init__(self, host):
        super().__init__(host)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.points = QPolygonF()
        self.hide()

    def paintEvent(self, _ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(STYLE.colors()["accent"]), 2, Qt.DashLine))
        p.drawPolyline(self.points)


class OverlayPanel(HandPanelTab, EntryPanelTab, OverlayTab):
    OPEN = "scale"
    REMOVE = "pan_curve_remove"
    GUIDE_ACTION = ("guide_add", "add_files")
    LOOK = HandPanelTab.LOOK + ("scale", "sticks", "struct")
    TOPIC_PAGES = {"tdt": ("tdt",), "nto": ("nto",), "texts_nto": ("nto",)}

    def prepare(self):
        super().prepare()
        self.done(self.table, self.cmb_yaxis)                 # Chips; „Zahlen zeigen“ der y-Achse
        self.sp_d.setSuffix(" cm")                            # Einheit steht im Feld statt in der Beschriftung

    # -- Hinzufügen: ein Dialog, die Art folgt aus der Datei ------------------------------------------------------
    def head_buttons(self, h):
        self.btn_tabs = P.TextButton(T("ov_from_tabs"), "add", tip=T("ov_from_tabs_tip"))
        self.btn_tabs.clicked.connect(self._tabs_menu)
        h.addWidget(self.btn_tabs)

    def _tabs_menu(self):
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        self.fill_tabs_menu(m)
        m.popup(self.btn_tabs.mapToGlobal(QPoint(0, self.btn_tabs.height() + 6)))

    def fill_tabs_menu(self, m):
        super().fill_tabs_menu(m)
        m.addSeparator()
        m.addAction(T("ov_add_sec"), self.add_sec)

    def _sync_pages(self):
        super()._sync_pages()
        self.btn_tabs.setVisible(not self.btn_files.isHidden())

    def add_files(self, *_):
        if not self.main.ensure_project():
            return
        ps, _f = QFileDialog.getOpenFileNames(self, T("guide_add"), self.main.settings.value("last_dir", ""), T("flt_all"))
        self.add_paths(ps)

    def add_paths(self, ps):
        kinds = {"exp": [], "calc": [], "esd": []}
        for p in ps:
            kinds[self.kind_of(p)].append(p)
        n = len(self.st["entries"])
        for kind, add in (("exp", self.add_exp), ("calc", self.add_calc), ("esd", self.add_esd)):
            if kinds[kind]:
                add(kinds[kind])
        if len(self.st["entries"]) == n + 1:                  # genau eine: gleich ihre Karte
            self.pick_item(n)

    @staticmethod
    def kind_of(p):
        """Messung, Rechnung oder ESD-Spektrum? .txt gibt es als beides: entscheidend ist, ob Anregungen darin stehen."""
        name, ext = Path(p).name.lower(), Path(p).suffix.lower()
        if ".spectrum" in name:
            return "esd"
        if ext in (".out", ".log"):
            return "calc"
        if ext == ".txt":
            try:
                TABS.X.parse_tddft(p)
                return "calc"
            except Exception:
                return "exp"
        return "exp"

    # -- Kurven ------------------------------------------------------------------------------------------------
    def kind(self):
        return (self.chosen() or {}).get("kind")

    def entry_sub(self, e):
        return [T("ov_eps_linked") if e.get("link") == "eps" else
                {"exp": T("ov_exp"), "sec": "SEC", "secser": T("ov_sec_series"), "esd": "ESD"}.get(e["kind"]) or " and ".join(self.calc_methods([e])),
                self.why_missing(e)]

    def why_missing(self, e):
        """Eingeblendet und doch nicht im Bild: warum."""
        if not e.get("visible", True) or e.get("uid") in {c.get("uid") for c in getattr(self.F, "curves", None) or ()}:
            return ""
        if self.st["mode"] == "eps" and e["kind"] == "exp" and e.get("link") != "eps" and not e.get("conc"):
            return T("pan_need_conc")
        return next((n for n in self._notes if e["label"] in n), T("pan_not_drawn"))

    def item_rows(self):
        rows, cur = super().item_rows()
        for d, e in zip(rows, self.listed()):
            if self.why_missing(e):
                d["title"] = PP.warned(d["title"])
        return rows, cur

    def pick_item(self, i):
        super().pick_item(i)
        self.show_details()

    def remove(self, e=None):
        return self.remove_data(e["uid"]) if e else self.remove_selected()

    def others(self):
        """Weitere Rechnungen, mit denen sich die gewählte zusammenführen lässt."""
        e = self.chosen()
        return [x for x in self.listed() if x is not e and x["kind"] == "calc"] if e is not None and e["kind"] == "calc" else []

    def _combine_menu(self):
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        for x in self.others():
            m.addAction(core.si_units(x["label"]), lambda x=x: self.combine_with(x))
        m.popup(self.b_combine.mapToGlobal(QPoint(0, self.b_combine.height() + 4)))

    def combine_with(self, x):
        rows = [i for i, e in enumerate(self.listed()) if e is x or e is self.chosen()]
        self.table.clearSelection()
        for i in rows:
            for c in range(self.table.columnCount()):
                self.table.item(i, c) is not None and self.table.item(i, c).setSelected(True)
        self.combine_selected()
        self.pview["sel"] = self.listed()[-1]["uid"]
        self.sync_soon()

    def build_item(self, t):
        eps = lambda: self.st["mode"] == "eps"                                           # noqa: E731
        exp = lambda: self.kind() == "exp" and self.chosen().get("link") != "eps" and eps()   # noqa: E731
        linked = lambda: self.kind() == "exp" and self.chosen().get("link") == "eps"     # noqa: E731
        calc = lambda: self.kind() == "calc"                                             # noqa: E731
        self.item_head(t)
        self.only(self.number(t, T("ov_shift"), self.sp_shift, T("pan_shift_tip")), lambda: self.kind() in ("calc", "esd"))
        t.add(P.Note(lambda: T("pan_shift_drag") if self.kind() in ("calc", "esd") and self._page == "" else ""))
        self.only(self.number(t, T("ov_fwhm"), self.sp_fwhm), calc)
        self.only(self.choice(t, T("ov_soc"), self.cmb_soc),
                  lambda: calc() and not self.chosen().get("sources") and self.cmb_soc.count() > 1)
        self.only(t.field(T("ov_weights"), *self.at(P.Line.of(self.ed_weights)), tip=self.ed_weights.toolTip()),
                  lambda: calc() and bool(self.chosen().get("sources")))
        self.only(self.choice(t, T("pan_unit"), self.cmb_esd_unit), lambda: self.kind() == "esd")
        self.only([t.head(T("pan_for_eps")),
                   t.field(T("col_conc"), *self.at(P.Entry(self.ed_conc, T("pan_enter"), 90), P.Select(self.cmb_unit, 110)))], exp)
        self.only(self.entry(t, T("pan_mw"), self.ed_mw, "g mol⁻¹"),
                  lambda: exp() and self.cmb_unit.currentData() == "mg/mL")
        self.only(self.entry(t, T("pan_thick"), self.sp_d), exp)
        self.only(self.choice(t, T("ov_eps_pick"), self.cmb_eps), linked)
        t.add(P.Note(lambda: T("pan_from_eps") if linked() and eps() else ""))
        t.add(P.Note(lambda: self.why_missing(self.chosen()) if self.chosen() else "", css=STYLE.NOTE_CSS))
        x = self.extra(t, "ov_item")
        norm = lambda: self.st["mode"] == "norm"                                         # noqa: E731
        self.only(self.add_switch(x, T("pan_own_band"), self.cb_own, T("pan_norm_band_tip")), norm)
        self.only(self.span(x, T("pan_norm_band"), self.sp_elo, self.sp_ehi, "nm"), lambda: norm() and self.cb_own.isChecked())
        self.number(x, T("pan_factor"), self.sp_scale)
        self.number(x, T("pan_offset"), self.sp_offset)
        self.only(self.add_switch(x, T("pan_level"), self.cb_samelevel), lambda: self.st["stack"] and self.items_current > 0)
        self.choice(x, T("pan_line"), self.cmb_ls)
        self.number(x, T("pan_line_w"), self.sp_lw)
        self.only([x.head(T("pan_solution")), self.entry(x, T("col_conc"), self.sp_ccol_c, tip=T("ov_calc_color_tip")),
                   self.entry(x, T("pan_thick"), self.sp_ccol_d, tip=T("ov_calc_color_tip"))], calc)
        self.sw_solution = QWidget()
        self.sw_solution.setFixedHeight(26)
        x.add(self.sw_solution)
        n = x.add(P.Note(lambda: self.lbl_ccol_info.text() if calc() else ""))
        self.only(self.sw_solution, lambda: calc() and bool(n.text()))
        self.b_combine = P.TextButton(T("pan_combine") + " …", "add", tip=T("pan_combine_tip"))
        self.b_combine.clicked.connect(self._combine_menu)
        self.only(t.line(self.b_combine), lambda: bool(self.others()))
        self.item_foot(t)

    # -- Themen --------------------------------------------------------------------------------------------------
    def build_eval(self):
        n = self.nto
        t = self.topic("scale", T("pan_scale"))
        self.segment(t, self.cmb_ymode, {k: T("pan_y_" + k) for k in ("norm", "eps", "abs")})
        self.only(self.span(t, T("pan_norm_band"), self.sp_nlo, self.sp_nhi, "nm", T("pan_norm_band_tip")),
                  lambda: self.st["mode"] == "norm")
        self.add_switch(t, T("pan_base_off"), self.cb_base)
        t.add(P.Note(self._missing_text, css=STYLE.NOTE_CSS))
        self._add_dock("scale", "baseline", T("pan_scale"))
        t = self.topic("sticks", T("pan_trans"))
        self.add_switch(t, T("pan_sticks"), self.cb_sticks)
        self.only(self.choice(t, T("pan_stick_ref"), self.cmb_stick, {k: T("pan_stick_" + k) for k in ("band", "max", "faxis")}),
                  self.cb_sticks.isChecked)
        self.only(self.add_switch(t, T("ov_triplets"), self.cb_trip), lambda: self.has_triplets() or self.cb_trip.isChecked())
        self._add_dock("sticks", "chart", T("pan_trans"))
        t = self.topic("tdt", T("pan_select"))
        self.add_switch(t, T("pan_f_only"), self.cb_tdt_f)
        self.only(self.number(t, T("pan_f_from"), self.sp_tdt_f), self.cb_tdt_f.isChecked)
        self.number(t, T("pan_parts"), self.sp_tdt_w)
        self.add_switch(t, T("pan_in_range"), self.cb_tdt_range)
        self.add_switch(t, T("pan_in_si"), self.cb_tdt_si)
        self._add_dock("tdt", "table", T("pan_select"))
        t = self.topic("nto", "NTO")
        self.choice(t, T("nto_state"), n.cmb_state)
        self.b_nto = [P.TextButton(T(k), "open", tip=T(k + "_tip")) for k in ("nto_molden", "nto_cubes")]
        off = P.IconButton("trash", T("pan_file_off"), danger=True)
        for b, src in zip(self.b_nto + [off], (n.btn_molden, n.btn_cubes, n.btn_remove)):
            b.clicked.connect(src.click)
            b.clicked.connect(self.sync_soon)
        self.lb_nto = P.NameLabel()
        self.only(t.field(T("nto_file"), self.lb_nto, off), lambda: n.item() is not None)
        self.only(t.field(T("nto_file"), *self.b_nto), lambda: n.item() is None and n.current() is not None)
        t.add(P.Note(n.lbl_file))
        self.only(self.entry(t, T("nto_weight"), n.sp_w), n.sp_w.isEnabled)
        self.only(self.number(t, T("nto_wmin"), n.sp_wmin), lambda: (n.item() or {}).get("kind") == "molden")
        self.only(self.number(t, T("nto_iso"), n.sp_iso, start=lambda: 0.03), lambda: n.item() is not None)
        self.only(self.add_switch(t, T("pan_in_si"), n.cb_si), lambda: bool(n.st["items"]))
        b = P.TextButton(T("pan_view_reset"), "reset", tip=T("nto_view_reset_tip"))
        b.clicked.connect(n.btn_view.click)
        b.clicked.connect(self.sync_soon)
        self.only(t.line(b), lambda: (n.item() or {}).get("view") is not None)
        for sig in (n.cmb_state.currentIndexChanged, n.sp_w.valueChanged, n.sp_wmin.valueChanged):
            sig.connect(self.sync_soon)
        self._add_dock("nto", "curve", "NTO")

    def _missing_text(self):
        """Welche Kurven die gewählte Skala nicht zeigen kann."""
        out = [w if e["label"] in w else core.si_units(e["label"]) + ": " + w
               for e in self.listed() for w in [self.why_missing(e)] if w]
        return "\n".join(out)

    def has_triplets(self):
        for e in self.listed():
            if e["kind"] == "calc" and e.get("visible", True):
                try:
                    if any(m == 3 for m in self.calc_data(e)[2]):
                        return True
                except Exception:                            # unlesbare Ausgabe meldet das Bild
                    pass
        return False

    def build_look(self):
        t = self.topic("curves", T("pan_curves"))
        self.seg_stack = t.add(P.Segment([T("cmp_overlaid"), T("cmp_stacked")]))
        self.seg_stack.src = self.cb_stack
        self.at(self.seg_stack)
        self.seg_stack.setToolTip(T("ov_stack_tip"))
        self.seg_stack.changed.connect(lambda i: self.cb_stack.setChecked(bool(i)))
        self.only([self.number(t, T("pan_gap"), self.sp_gap), self.add_switch(t, T("pan_zero"), self.cb_zero, T("ov_zero_lines_long"))],
                  self.cb_stack.isChecked)
        self.add_switch(t, T("pan_names_at"), self.cb_clabels, T("ov_curve_labels_long"))
        self.number(t, T("pan_line_w"), self.tf_card.sp_line)
        self._add_dock("curves", "curve", T("pan_curves"))
        t = self.topic("struct", T("pan_struct"))
        self.file_row(t, T("pan_file"), self.lbl_struct)
        self.only(self.number(t, T("pan_struct_w"), self.sp_struct_w),
                  lambda: bool(self.st["structure"]) or self.legacy_compare(self.st))
        t.add(P.Note(self.lbl_cmp_old))
        self._add_dock("struct", "image", T("pan_struct"))

    def look_axis(self, k, t):
        if k == "x":
            second_axis_row(self, t)

    def build_pages(self):
        self.add_page_figure("nto", PageFigure(self.nto.canvas, lambda: self.nto.fig, self.nto.texts))

    # -- Seiten --------------------------------------------------------------------------------------------------
    def curve_tools(self, c, i):
        """Hier hat jede Messung ihre eigene Linienbreite (Feld der Karte)."""
        out = super().curve_tools(c, i)
        if out and not c.get("stick"):
            out["width"] = float(c.get("lw") or self.F.cfg["line_width"] * 1.3), lambda w: self._set_width(c["uid"], w)
        return out

    def _set_width(self, uid, w):
        k = next((k for k, e in enumerate(self.listed()) if e["uid"] == uid), -1)
        if k >= 0 and k == self.table.currentRow():
            return self.sp_lw.setValue(w)
        if k >= 0:
            self.listed()[k]["lw"] = w
            self.timer.start()

    def own_pages(self):
        return {"tdt": self.grp_tdt, "nto": self.nto.page}

    def result_empty(self):
        """NTO-Dateien lädt jetzt die Seite selbst: sie ist da, sobald es Anregungen gibt."""
        calc = any(e.get("kind") == "calc" for e in self.st["entries"])
        return [(self.grp_tdt, not calc), (self.nto.page, not calc)]

    def topic_has(self, key):
        if key == "sticks":
            return any(e["kind"] == "calc" for e in self.listed())
        if key == "texts_nto":
            return self.nto.item() is not None
        return key not in self.LOOK or self.F is not None

    def set_numbers(self, k, mode):
        """y-Zahlen stehen wie bisher in `y_axis`; was ohnehin automatisch gälte, bleibt automatisch."""
        if k == "y":
            auto = "no_numbers" if self.st["stack"] else "numbers"
            return self.cmb_yaxis.setCurrentIndex(self.cmb_yaxis.findData("auto" if mode == auto else mode))
        super().set_numbers(k, mode)

    def second_axis_clicked(self):
        self.open_row("sticks")                               # Oszillatorstärke

    def element_field(self, key):
        return self.lbl_struct if key.startswith("image_struktur") else None

    # -- Bild ----------------------------------------------------------------------------------------------------
    def _band(self):
        """(von, bis, Rahmen im Bild?) der Bande, auf die gerade normiert wird."""
        e = self.chosen() if self.pview["open"] == "item" else None
        if self._page != "" or self.st["mode"] != "norm":
            return None
        if e is not None and e.get("own_norm") and "ov_item" in self.pview["folds"]:
            return e["nlo"], e["nhi"]
        return (self.st["nlo"], self.st["nhi"]) if self.pview["open"] == "scale" else None

    def _mark_box(self):
        band = self._band()
        if band is None:
            return super()._mark_box()
        box, tr = self.F.ax.bbox, self.F.ax.transData
        x0, x1 = (min(max(tr.transform((v, 0))[0], box.x0), box.x1) for v in sorted(band))
        return Bbox.from_extents(x0, box.y0, x1, box.y1) if x1 > x0 else None

    def _pull_curve(self, ev):
        """Kurve der offenen Karte (Rechnung) unter der Maus, wenn dort nichts anderes liegt."""
        e = self.chosen()
        if self.F is None or self.pview["open"] != "item" or e is None or e["kind"] not in ("calc", "esd") or \
                not self.F.ax.bbox.contains(ev.x, ev.y) or self.hover is None or self.hover._blocked_click(ev) or \
                self.dragger is not None and self.dragger.label_key_at(ev) is not None:
            return None
        hit = self.hover.nearest(ev.x, ev.y)
        c = None if hit is None or hit[0].get("extra") else self.curve_of(next(i for i, c in enumerate(self.hover.curves) if c is hit[0]))
        return c if c is not None and c.get("uid") == e["uid"] else None

    def _nm_at(self, x):
        return float(self.F.ax.transData.inverted().transform((x, 0))[0])

    def _pressed(self, ev):
        super()._pressed(ev)
        c = self._pull_curve(ev) if self._press is not None and self._page == "" else None
        self._pull = (c, self._nm_at(ev.x)) if c is not None else None
        if self._pull is not None and self.__dict__.get("ghost") is None:
            self.ghost = _Ghost(self.host)
            self.canvas.mpl_connect("motion_notify_event", self._pulled)

    _pull = None

    def _pull_ev(self, x):
        """Weg der Maus als Energie [eV]."""
        l0, l1 = self._pull[1], self._nm_at(x)
        return EV_NM / l1 - EV_NM / l0 if l1 > 0 else 0.0

    def _pulled(self, ev):
        if self._pull is None or self._press is None or ev.x is None or abs(ev.x - self._press[0]) <= self.CLICK_PX:
            return
        c, ax, q, o = self._pull[0], self.F.ax, self.canvas.device_pixel_ratio, self.canvas.pos()
        E = EV_NM / np.asarray(c["x"], float) + self._pull_ev(ev.x)
        ok = E > 0
        pts = ax.transData.transform(np.column_stack([EV_NM / E[ok], np.asarray(c["y"], float)[ok]]))
        pts = pts[(pts[:, 0] >= ax.bbox.x0) & (pts[:, 0] <= ax.bbox.x1)]
        self.ghost.points = QPolygonF([QPointF(o.x() + x / q, o.y() + self.canvas.height() - y / q) for x, y in pts])
        self.ghost.setGeometry(self.host.rect())
        self.ghost.show()
        self.ghost.raise_()
        self.ghost.update()

    def _released(self, ev):
        pull, press = self._pull, self._press
        if pull is not None:
            self.ghost.hide()
        if pull is not None and press is not None and ev.x is not None and abs(ev.x - press[0]) > self.CLICK_PX:
            self.sp_shift.setValue(self.sp_shift.value() + self._pull_ev(ev.x))
        self._pull = None
        super()._released(ev)

    def sync_topics(self):
        self.nto.btn_view.sync()
        super().sync_topics()
        sync_second_axis(self)
        if self.chosen() is not None:
            self.topics["item"].title = core.unit_html(self.chosen()["label"])   # ohne den Punkt des Chips
        self.seg_stack.set_current(int(self.cb_stack.isChecked()), tell=False)
        names = self.nto.lbl_names.text()
        self.lb_nto.setText("\n".join(x.strip() for x in names.replace("\n", ",").split(",")))
        self.lb_nto.setToolTip(names)
        if self.sw_solution.styleSheet() != self.sw_ccol.styleSheet():
            self.sw_solution.setAttribute(Qt.WA_StyledBackground)
            self.sw_solution.setStyleSheet(self.sw_ccol.styleSheet())
