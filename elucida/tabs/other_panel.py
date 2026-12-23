"""Tab „Weitere“ mit der neuen Oberfläche: jede Abbildung ein Chip, angeklickt groß im Bild; ihre Karte trägt Unterschrift und
Kapitel. Die Dateien bleiben unverändert, deshalb gibt es weder Achsen noch Schrift, Texte oder Größe."""
import html
from pathlib import Path

from PySide6.QtWidgets import QMenu

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.tabs.auto_panel import AutoPanelTab
from elucida.tabs.other import OtherTab


class OtherPanel(AutoPanelTab, OtherTab):
    OPEN = "item"
    REMOVE = "pan_remove_figure"
    SKIP = ("axes", "texts", "font", "size")
    MORE = ()
    WIDE = ("ed_cap",)
    ORDERED = True
    CARDS = ((("other_group",), "list", "", None, "skip"),    # Liste und ihre Knöpfe: Chips
             (("other_details",), "item", "", None, "item"))

    def head_buttons(self, h):
        self.btn_menu = P.IconButton("dots", T("pan_more"))
        self.btn_menu.clicked.connect(self._head_menu)
        h.addWidget(self.btn_menu)

    def _head_menu(self):
        m = QMenu(self)
        m.addAction(STYLE.icon("trash"), T("btn_clear_tab"), lambda: self.main.clear_tab(self.STATE_KEY)).setToolTip(T("btn_clear_tab_tip"))
        m.popup(self.btn_menu.mapToGlobal(P.QPoint(0, self.btn_menu.height() + 4)))

    def click_free(self):
        return False                                          # im Bild ist nichts einzustellen

    def _sync_pages(self):
        self.stage.bar = False                                # keine Themen, also keine Leiste
        super()._sync_pages()
        self.btn_menu.setVisible(not self.is_empty())

    def item_rows(self):
        cur = self.entry() or (self.entries()[0] if self.entries() else None)      # `render` zeigt ohne Wahl die erste
        out = []
        for e in self.entries():
            name = Path(e["file"]).name
            out.append({"title": html.escape(Path(name).stem), "plain": name, "tip": " · ".join(x for x in (name, e.get("caption")) if x),
                        "visible": True, "color": None})
        return out, next((i for i, e in enumerate(self.entries()) if e is cur), -1)

    def pick_item(self, i):
        same = i == self.items_current
        self.entry_selected(i)
        self.sync_panel()
        self.show_topic(None if same and self.pview["open"] == "item" else "item")

    def move_item(self, src, dst):
        self.move_row(src, dst)

    def fill_chip_menu(self, m, i):
        m.addAction(STYLE.icon("trash"), T(self.REMOVE), lambda: self.remove_item(i))

    def remove_item(self, i):
        self.remove(self.entries()[i])

    def item_foot(self, t):
        b = P.TextButton(T(self.REMOVE), "trash", tip=T("pan_remove"))
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(b)

    def sync_topics(self):
        super().sync_topics()
        if self.items_current >= 0:
            self.topics["item"].title = self.chips.sig[self.items_current]["title"]
        self.auto_rows[self.ed_head].widget.setVisible(self.cmb_chap.currentData() == "new")
