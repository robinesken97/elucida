"""Tabs des Hauptfensters mit der neuen Oberfläche (Entwurf 4): Einträge der Liste als Chips, Karten als Themen der Leiste.
Rechnung, Zustand, Abbildung, Export und SI kommen unverändert aus dem Tab; hier steht nur, wo seine Karten liegen."""
from importlib import import_module

from PySide6.QtGui import QTextDocumentFragment

from elucida.app import panel as P
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.tabs.auto_panel import AutoPanelTab

_TABS = {"cv": ("cv_panel", "CVPanelTab"), "uvkin": ("uvkin_panel", "UVKinPanel"), "hcell": ("hcell_panel", "HCellPanel"),
         "other": ("other_panel", "OtherPanel"), "xray": ("xray_panel", "XrayPanel"),
         "dft": ("dft_panel", "DftPanel"), "compound": ("draw_panel", "CompoundPanel"),
         "syn": ("draw_panel", "SynthPanel"), "fluo": ("fluo_panel", "FluoPanel"),
         "overlay": ("overlay_panel", "OverlayPanel"), "irms": ("irms_panel", "IRMSPanel"), "sec": ("sec_panel", "SECPanel"),
         "epr": ("epr_panel", "EPRPanel"), "hrms": ("hrms_panel", "HRMSPanel"), "hplc": ("hplc_panel", "HplcPanel")}


def panel_tab(key):
    """Klasse des Tabs `key` mit der neuen Oberfläche oder None (noch nicht umgestellt)."""
    if key not in _TABS:
        return None
    mod, name = _TABS[key]
    return getattr(import_module("elucida.tabs." + mod), name)


class EntryPanelTab(AutoPanelTab):
    """Tab mit einer Liste von Messungen (`self.table`, Zustand `st[LIST]`): jede Messung ein Chip."""
    LIST, SHOW = "entries", "visible"
    LABEL_COL = 1                                             # Spalte der Liste mit dem Namen
    ORDERED = True
    DISPLAY_EXTRA = {"axes": {}}                              # eigene Achsenvorgaben: Vorlagen tragen sie, Zurücksetzen leert

    # -- Messungen ------------------------------------------------------------------------------------
    def listed(self):
        return self.st[self.LIST]

    def entry_color(self, e):
        """Farbe, wie sie im Bild steht; None = Punkt am Chip entfällt."""
        return e.get("color")

    def entry_sub(self, e):
        """Zusätze für den Tooltip des Chips."""
        return []

    def chosen(self):
        i = self.items_current
        return self.listed()[i] if 0 <= i < len(self.listed()) else None

    def item_rows(self):
        out, cur = [], -1
        for i, e in enumerate(self.listed()):
            html = core.unit_html(e["label"])
            plain = QTextDocumentFragment.fromHtml(html).toPlainText()
            on = bool(e.get(self.SHOW, True))
            sub = [x for x in self.entry_sub(e) + ([] if on else [T("pan_hidden")]) if x]
            out.append({"title": html, "plain": plain, "tip": " · ".join([plain] + sub), "visible": on, "color": self.entry_color(e)})
            if e["uid"] == self.pview["sel"]:
                cur = i
        if cur >= 0 and self.table.currentRow() != cur:       # Tab neu gebaut (Rückgängig): Auswahl wieder setzen
            self.table.setCurrentCell(cur, self.LABEL_COL)
        return out, cur

    def pick_item(self, i):
        es = self.listed()
        if not 0 <= i < len(es) or (es[i]["uid"] == self.pview["sel"] and self.pview["open"] == "item"):
            self.pview["sel"] = None
        else:
            self.pview["sel"] = es[i]["uid"]
            self.table.setCurrentCell(i, self.LABEL_COL)
        self.sync_panel()
        self.show_topic("item" if self.pview["sel"] else None)

    def curve_clicked(self, curve):
        i = next((i for i, e in enumerate(self.listed()) if e["uid"] == curve.get("uid")), -1)
        if i >= 0 and (self.pview["open"] != "item" or self.listed()[i]["uid"] != self.pview["sel"]):
            self.pick_item(i)

    def curve_tools(self, c, i):
        """Gewählte Kurve (`tabs/curve_panel.py`): dieselben Funktionen wie Chip und Karte ihrer Messung."""
        k = next((k for k, e in enumerate(self.listed()) if e["uid"] == c.get("uid")), -1)
        if k < 0:
            return {}
        out = {"hide": (T("pan_hide"), lambda: self.show_item(k, False)), "acts": self.point_acts(self.listed()[k], c, i)}
        if self.entry_color(self.listed()[k]) is not None:
            out["color"] = lambda color: self.color_item(k, color)
        return out

    def point_acts(self, e, c, i):
        """Befehle des Tabs für Messpunkt i der Kurve c dieser Messung (`curve_panel`: acts)."""
        return []

    def show_item(self, i, on):
        self.listed()[i][self.SHOW] = bool(on)
        self.fill_table()
        self.timer.start()

    def move_item(self, src, dst):
        self.move_row(src, dst)
        self.pview["sel"] = self.listed()[dst]["uid"] if self.pview["sel"] else None
        self.sync_soon()

    def color_item(self, i, c):
        self.listed()[i]["color"] = c
        self.fill_table()
        self.timer.start()

    def remove_item(self, i):
        """Messung aus dem Tab nehmen: ein Rückgängig-Schritt."""
        if self.remove(self.listed()[i]):                     # meldet selbst, mit „Rückgängig“ (app/removal.py)
            self.pview["sel"] = None
            self.sync_soon()

    def item_head(self, t):
        self.ed_name = P.Line.on(lambda: (self.chosen() or {}).get("label", ""), self._set_name)
        t.field(T("ov_name"), self.ed_name)
        self.sw_color, self.sw_vis = P.Swatch(T("pan_color_tip")), P.Toggle(None, T("pan_visible"))
        self.sw_color.clicked.connect(lambda: self.ask_color(self.items_current))
        self.sw_vis.toggled.connect(lambda on: self.items_current >= 0 and self.show_item(self.items_current, on))
        self.row_color = t.field(T("ov_color"), self.sw_color)
        t.field(T("pan_visible"), self.sw_vis)
        t.add(P.Note(lambda: self.item_info(self.chosen()) if self.chosen() else ""))

    def item_info(self, e):
        """Kurze Angabe zur Messung in ihrer Karte (Umfang, Kennwerte)."""
        return ""

    def _set_name(self, text):
        it = self.table.item(self.table.currentRow(), self.LABEL_COL)
        if it is not None:
            it.setText(text)

    def item_foot(self, t):
        b = P.TextButton(T(self.REMOVE), "trash", tip=T("pan_remove"))
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(b)

    def fill_table(self):
        super().fill_table()
        self.sync_soon()

    def sync_topics(self):
        super().sync_topics()
        i = self.items_current
        if i >= 0 and self.__dict__.get("sw_color") is not None:
            d = self.chips.sig[i]
            self.topics["item"].title = d["title"]
            self.row_color.setVisible(d["color"] is not None)
            if d["color"] is not None:
                self.sw_color.color = d["color"]
                self.sw_color.update()
            self._quiet(self.sw_vis, d["visible"])


class ListPanelTab(EntryPanelTab):
    """Tab mit vielen Zeilen (Spektren einer Reihe): die Liste bleibt eine Tabelle und ist ein eigenes Thema."""

    def is_empty(self):
        return not self.listed()

    def item_rows(self):
        return [], -1

    def item_head(self, t):
        pass

    item_foot = item_head

