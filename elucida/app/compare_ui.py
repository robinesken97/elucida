"""Neue Oberfläche der Vergleiche (Entwurf 4 wie im CV-Tab, `tabs/panel_tab.py`): Verbindungen als Chips, Leiste und Karte.
Rechnung, Zustand, Abbildung und Export kommen unverändert aus den Klassen in `comparison.py`/`compare_panels.py`;
`panel_class` setzt nur die Oberfläche davor. Nie gezeigte Seiten (Gesamt-SI, Felder der Zusammenstellung) bleiben ohne."""
import html
from functools import lru_cache

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QTextDocumentFragment
from PySide6.QtWidgets import QMenu
from matplotlib.transforms import Bbox

from elucida.app import comparison as CMP
from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.tabs.auto_panel import AutoPanelTab


class ComparePanel(AutoPanelTab):
    OPEN = "display"
    ADD_FILES = "cmp_compound"
    TAKE_OUT = "cmp_take_out"
    CARDS = ((("cmp_member",), "item", "", None, "item"),
             (("cv_display",), "display", "curve", "pan_curves", "eval"),
             (("cmp_compounds", "qc_files", "qc_add"), "members", "", None, "skip"),
             (("qc_unrec",), "unrec", "", None, "more"),
             (("pub_compare_tab",), "about", "", None, "more"))

    def view_key(self):
        return "comparison:" + str((self.page.item or {}).get("uid"))

    # -- Verbindungen als Chips: nur was im Bild ist; der Rest steht im Menü hinter „+ Verbindung“ ---------------------
    def chip_members(self):
        recs = self.page.records
        return [m for m in self.members() if m.get("on", True) and CMP.status(recs[m["dir"]], self.KIND, self.st) != "none"]

    def item_rows(self):
        out, cur, recs = [], -1, self.page.records
        for i, m in enumerate(self.chip_members()):
            lab = self.label_of(m)
            title = core.unit_html(lab) if self.ORDERED else html.escape(lab)
            plain = QTextDocumentFragment.fromHtml(title).toPlainText()
            stt = CMP.status(recs[m["dir"]], self.KIND, self.st)
            sub = [x for x in (self.measurement_of(m, recs[m["dir"]]), T("cmp_st_" + stt) if stt != "ok" else
                               T("cmp_st_oldrule") if CMP.by_old_rule(recs[m["dir"]], self.KIND, self.st) else "") if x]
            out.append({"title": title, "plain": plain, "tip": " · ".join([plain] + sub), "visible": stt != "missing",
                        "color": m["color"] if self.COLORED else None})
            if m["key"] == self.pview["sel"]:
                cur = i
        if cur >= 0:
            self._select(self.chip_members()[cur])
        return out, cur

    def _select(self, m):
        """Dieselbe Zeile in der verborgenen Liste wählen (ihre Felder zeigt die Karte)."""
        r = next((r for r, x in enumerate(self.members()) if x is m), -1)
        if r >= 0 and self.tbl.currentRow() != r:
            self.tbl.setCurrentCell(r, 1)

    def can_add(self):
        return bool(self.members())

    def pick_item(self, i):
        ms = self.chip_members()
        if not 0 <= i < len(ms) or (ms[i]["key"] == self.pview["sel"] and self.pview["open"] == "item"):
            self.pview["sel"] = None
        else:
            self.pview["sel"] = ms[i]["key"]
            self._select(ms[i])
        self.sync_panel()
        self.show_topic("item" if self.pview["sel"] else None)

    def curve_clicked(self, curve):
        i = next((i for i, m in enumerate(self.chip_members()) if m["key"] == curve.get("member")), -1)
        if i >= 0 and (self.pview["open"] != "item" or curve["member"] != self.pview["sel"]):
            self.pick_item(i)

    def move_item(self, src, dst):
        if not self.ORDERED:
            return self.sync_soon()
        shown, ms = self.chip_members(), self.members()
        self.move_row(ms.index(shown[src]), ms.index(shown[dst]))
        self.sync_soon()

    def color_item(self, i, c):
        self.chip_members()[i]["color"] = c
        self.fill_members()
        self.timer.start()

    def remove_item(self, i):
        """Aus dem Bild nehmen: eine von mehreren Messungen verschwindet, sonst bleibt die Verbindung im Menü."""
        m = self.chip_members()[i]
        if self.quick:
            return self.page.quick_remove(m)
        if self._dup(m):
            self.st["members"].remove(m)
        else:
            m["on"] = False
        self._after_members()

    def show_item(self, i, on):
        self.set_on(self.chip_members()[i], on)

    def set_on(self, m, on):
        m["on"] = bool(on)
        self._after_members()

    def _after_members(self):
        self.pview["sel"] = None
        self.fill_members()
        self.member_changed()
        self.timer.stop()
        self.render()                                        # sofort: ein Schritt für „Rückgängig“

    def more_measurement(self, m):
        self._select(m)
        self.add_measurement()
        self.pview["sel"] = self.current_member()["key"]
        self.sync_panel()
        self.show_topic("item")

    def fill_chip_menu(self, m, i):
        d = self.chip_members()[i]
        if self.COLORED:
            m.addAction(T("pan_color_tip"), lambda: self.ask_color(i))
        if self.ORDERED and not self.quick:
            m.addAction(T("cmp_more_meas"), lambda: self.more_measurement(d))
        if self.quick:
            m.addAction(T("pan_hide"), lambda: self.show_item(i, False))
        m.addSeparator()
        m.addAction(STYLE.icon("trash"), T("pan_remove_short") if self.quick or self._dup(d) else T(self.TAKE_OUT),
                    lambda: self.remove_item(i))

    def add_files(self):
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        self.fill_add_menu(m)
        m.popup(self.btn_files.mapToGlobal(QPoint(0, self.btn_files.height() + 6)))

    def fill_add_menu(self, m):
        if self.quick:
            m.addAction(T("qc_choose"), lambda: self.page.quick_choose(dirs=False))
            m.addAction(T("qc_choose_dir"), lambda: self.page.quick_choose(dirs=True))
            m.addSeparator()
        recs, empty = self.page.records, []
        for x in self.members():
            if CMP.status(recs[x["dir"]], self.KIND, self.st) == "none":
                empty.append(x)
            elif not x.get("on", True):
                m.addAction(core.si_units(self.label_of(x)), lambda x=x: self.set_on(x, True))
        if m.isEmpty():
            m.addAction(T("cmp_all_in")).setEnabled(False)
        if empty:
            m.addSeparator()
            for x in empty:
                m.addAction(f"{core.si_units(self.label_of(x))}  ({self.none_text(x)})").setEnabled(False)
                if x.get("on", True) and self.none_text(x) != T("cmp_st_none"):      # steht als Hinweis unter dem Bild
                    m.addAction(T("cmp_drop_note", name=core.si_units(self.label_of(x))), lambda x=x: self.set_on(x, False))

    # -- Karte der gewählten Verbindung ---------------------------------------------------------------------------
    def item_head(self, t):
        if self.ORDERED:
            self.ed_label = P.Line.on(lambda: self.label_of(self.current_member()) if self.current_member() else "",
                                      self._set_label)
            t.field(T("cmp_title"), self.ed_label, tip=T("cmp_title_tip"))
        if self.COLORED:
            self.sw_color = P.Swatch(T("pan_color_tip"))
            self.sw_color.clicked.connect(lambda: self.ask_color(self.items_current))
            t.field(T("ov_color"), self.sw_color)

    def _set_label(self, text):
        it = self.tbl.item(self.tbl.currentRow(), 2)
        if it is not None:
            it.setText(text)

    def item_foot(self, t):
        ws = []
        if self.ORDERED and not self.quick:
            b = P.TextButton(T("cmp_more_meas"), "add", tip=T("cmp_more_meas_tip"))
            b.clicked.connect(lambda: self.more_measurement(self.current_member()))
            ws.append(b)
        b = P.TextButton(T("pan_remove_short") if self.quick else T(self.TAKE_OUT), "trash")
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(*ws, b)

    # -- Kopfzeile, Fläche, Klicks -----------------------------------------------------------------------------------
    def head_buttons(self, h):
        self.btn_files.setToolTip(T("pan_add_tip" if self.quick else "cmp_add_compound_tip"))
        if self.quick:
            self.btn_files.setText(T("pan_add"))
            self.setAcceptDrops(True)
        self.b_refresh = P.TextButton(T("cmp_refresh"), "reset", soft=True)
        self.b_refresh.clicked.connect(self.page.refresh_snapshots)
        h.addWidget(self.b_refresh)

    def dragEnterEvent(self, ev):
        if self.quick and ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        paths = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        ev.acceptProposedAction()
        if paths:                                            # nach dem Ereignis: das Hinzufügen baut die Seite neu
            QTimer.singleShot(0, self.page, lambda: self.page.quick_add(paths))

    def element_field(self, key):
        cb = self.__dict__.get("cb") or {}
        if key.startswith("image_struktur_"):
            return cb.get("structures")
        return next((cb[k] for p, k in (("image_std", "std_struct"), ("image_ref", "std_struct"), ("arrow_scan", "arrow"),
                                        ("scale_bar", "scale_bar")) if key.startswith(p) and k in cb), None)

    # -- Abgleich ----------------------------------------------------------------------------------------------------
    def fill_members(self):
        super().fill_members()
        self.sync_soon()

    def show_member(self):
        super().show_member()
        self.sync_soon()

    def notes_show(self, error=None):
        """Was sonst neben der Verbindungsliste steht (frühere Regel, Streulicht), unter dem Bild nennen; „ohne aktuellen
        Stand“ nennt schon das Zeichnen."""
        stale = T("cmp_need_refresh", names="")
        self._notes = [x for x in self.lbl_status.text().split("\n") if x and not x.startswith(stale) and x not in self._notes
                       ] + self._notes
        super().notes_show(error)

    def sync_topics(self):
        super().sync_topics()
        cb = self.__dict__.get("cb") or {}                   # was zu den Strukturen gehört, nur mit Strukturen
        for w in (cb.get("struct_color"), self.__dict__.get("sp_struct_w")) if "structures" in cb else ():
            r = self.auto_rows.get(w)
            if r is not None and not cb["structures"].isChecked():
                r.widget.hide()
        i = self.items_current
        if i >= 0:
            d = self.chips.sig[i]
            self.topics["item"].title = d["title"]
            if self.COLORED:
                self.sw_color.color = d["color"]
                self.sw_color.update()
        self.b_refresh.setVisible(not self.btn_refresh.isHidden())
        self.b_refresh.setText(self.btn_refresh.text())        # „Aktualisieren“ oder „Neu auswerten“
        self.b_refresh.setToolTip(self.lbl_status.text() or T("cmp_refresh_tip"))
        if "unrec" in self.topics:
            self.topics["unrec"].info = str(len(self.page.quick_group().get("unrec") or []))


class PanelsPanel(ComparePanel):
    """„Zusammenstellung“: Chips sind die Felder (a), (b) …; Achsen und Texte gehören den gezeigten Vergleichen."""
    SKIP = ("axes", "texts", "font")
    ADD_FILES = "cmp_pn_add"
    CARDS = ((("cmp_pn_selected",), "item", "", None, "item"),
             (("cmp_pn_layout",), "display", "layout", "cmp_pn_layout", "eval"),
             (("cmp_pn_panels",), "members", "", None, "skip"),
             (("pub_compare_tab",), "about", "", None, "more"))

    def item_rows(self):
        out, cur = [], -1
        for i, p in enumerate(self.st["panels"]):
            name = f"{self.letter(i)} {self.name_of(p)}".strip()
            out.append({"title": html.escape(name), "plain": name, "tip": name, "visible": True, "color": None})
            if p["key"] == self.pview["sel"]:
                cur = i
        if cur >= 0 and self.tbl.currentRow() != cur:
            self.tbl.setCurrentCell(cur, 1)
        return out, cur

    def can_add(self):
        return True

    def pick_item(self, i):
        ps = self.st["panels"]
        if not 0 <= i < len(ps) or (ps[i]["key"] == self.pview["sel"] and self.pview["open"] == "item"):
            self.pview["sel"] = None
        else:
            self.pview["sel"] = ps[i]["key"]
            self.tbl.setCurrentCell(i, 1)
        self.sync_panel()
        self.show_topic("item" if self.pview["sel"] else None)

    def move_item(self, src, dst):
        self.move_row(src, dst)
        self.sync_soon()

    def remove_item(self, i):
        self.pview["sel"] = None
        self.tbl.setCurrentCell(i, 1)
        self.remove_panel()

    def fill_chip_menu(self, m, i):
        p = self.st["panels"][i]
        if p["kind"] == "cmp" and p.get("uid") in self.sources():
            m.addAction(T("cmp_pn_open"), lambda: self.page.open(p["uid"]))
            m.addSeparator()
        m.addAction(STYLE.icon("trash"), T("cmp_pn_take_out"), lambda: self.remove_item(i))

    def fill_add_menu(self, m):
        self._fill_menu()
        m.addActions(self.add_menu.actions())

    def item_head(self, t):
        pass

    def item_foot(self, t):
        b = P.TextButton(T("cmp_pn_take_out"), "trash", tip=T("cmp_pn_remove_tip"))
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(b)

    def head_buttons(self, h):
        super().head_buttons(h)
        self.btn_files.setToolTip(T("cmp_pn_add_tip"))

    def _size_topic(self):
        self.topic("size", T("formats"))
        self.fill_later("size", self.formats)                      # Breite und Höhe stehen in „Anordnung der Felder“

    def figure_clicked(self, ev):
        x, y = self.fig.transFigure.inverted().transform((ev.x, ev.y))
        for i, p in enumerate(self.st["panels"]):
            box = self.F.boxes.get(p["key"])
            if box is not None and box.contains(x, y):
                if p["key"] != self.pview["sel"] or self.pview["open"] != "item":
                    self.pick_item(i)
                return

    def _mark_box(self):
        box = self.F.boxes.get(self.pview["sel"]) if self.pview["open"] == "item" else None
        return Bbox(self.fig.transFigure.transform(box)) if box is not None else None

    def fill_panels(self, row=None):
        super().fill_panels(row)
        self.sync_soon()

    fill_members = fill_panels


class TablePanel(ComparePanel):
    """Eigenschaftstabelle: keine Abbildung, also nur die Themen der Tabelle."""
    SKIP = ("axes", "texts", "font", "size")
    MORE = ()
    OPEN = "columns"
    TAKE_OUT = "cmp_take_out_table"
    CARDS = ((("cmp_member",), "item", "", None, "item"),
             (("cmp_columns",), "columns", "table", "cmp_columns", "eval"),
             (("cmp_rows",), "rows", "add", "cmp_rows_short", "eval"),
             (("cmp_cells",), "cells", "layout", "cmp_cells", "eval"),
             (("cmp_compounds", "qc_files", "qc_add"), "members", "", None, "skip"),
             (("qc_unrec",), "unrec", "", None, "more"),
             (("pub_compare_tab",), "about", "", None, "more"))

    def kind_controls(self):
        super().kind_controls()
        self.tbl_cols.setProperty("fieldcols", [1, 2])        # Einheit und Gruppenkopf: Felder unter der Liste


@lru_cache(None)
def panel_class(cls):
    """Klasse des Vergleichs mit der neuen Oberfläche; ohne Art (noch nichts gewählt) unverändert."""
    if cls.KIND is None:
        return cls
    base = {"panels": PanelsPanel, "table": TablePanel}.get(cls.KIND, ComparePanel)
    if cls.KIND == "nmr":
        from elucida.app.nmr_stack_panel import NMRStackPanel as base
    elif cls.KIND == "curves":
        from elucida.app.compare_curves_panel import CurvesPanel as base
    elif cls.KIND in ("mo", "geo"):
        from elucida.app.compare_curves_panel import MoleculesPanel, PicturePanel
        base = MoleculesPanel if cls.KIND == "geo" else PicturePanel
    return type(cls.__name__ + "Ui", (base, cls), {"DISPLAY_EXTRA": {**cls.DISPLAY_EXTRA, "axes": {}}})
