"""Gemeinsames der Tabs mit einem 3D-Molekül (X-Ray, DFT) in der neuen Oberfläche: Atome im Bild wählen und messen, die
Ansicht drehen und ausrichten, Farben je Element. Rechnung und Zustand kommen aus `XRAY.MeasureAlign`."""
import re
from pathlib import Path

from PySide6.QtWidgets import QCheckBox, QComboBox, QGridLayout, QWidget

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import orbitals as ORB
from elucida.tabs import base as TABS
from elucida.tabs import xray as XRAY
from elucida.tabs.auto_panel import AutoPanelTab


class ElementColors(QWidget):
    """Farbfelder je Element, vier in einer Reihe. items() -> [(Element, Farbe)], pick(Element, Farbe)."""

    def __init__(self, items, pick):
        super().__init__()
        self.items, self.pick, self.sw = items, pick, {}
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setVerticalSpacing(8)
        for c in range(4):
            self.grid.setColumnStretch(c, 1)

    def pull(self, *_):
        now = self.items()
        if [e for e, _c in now] != list(self.sw):
            for _sw, box in self.sw.values():
                self.grid.removeWidget(box)
                box.hide()
                box.deleteLater()
            self.sw = {}
            for n, (el, _c) in enumerate(now):
                b = P.Swatch(f"{el}: {T('ov_color')}")
                b.clicked.connect(lambda _=False, el=el: self._ask(el))
                box = P.row(b, P.label(el, "text"), None, spacing=7)
                self.sw[el] = (b, box)
                self.grid.addWidget(box, n // 4, n % 4)
        for el, c in now:
            b = self.sw[el][0]
            if b.color != c:
                b.color = c
                b.update()
        self.setVisible(bool(now))

    def _ask(self, el):
        c = TABS.QColorDialog.getColor(P.QColor(self.sw[el][0].color), self)
        if c.isValid():
            self.pick(el, c.name())
            self.pull()


class MolPanel(AutoPanelTab):
    SKIP = ("axes", "curves", "texts")
    STAY = ("measure", "view", "atoms")                      # Themen, die selbst mit angeklickten Atomen arbeiten

    def __init__(self, main, state):
        self.swatches, self.file_lists = [], []
        super().__init__(main, state)
        for src in self._mirrors:                             # Seiten mit eigenem Bild zeichnen ohne den Tab: Karte nachziehen
            if isinstance(src, QComboBox):
                src.currentIndexChanged.connect(lambda *_: self.sync_soon())
            elif isinstance(src, QCheckBox):
                src.toggled.connect(lambda *_: self.sync_soon())

    def click_free(self):
        return False                                          # Klicks wählen Atome (`XrayMouse`)

    # -- Strukturen als Chips --------------------------------------------------------------------------------
    def name_of(self, e):
        return e.get("name") or e.get("block") or Path(e["file"]).stem

    def item_switched(self):
        """Andere Struktur gewählt (vor dem Zeichnen)."""

    def export_ahead(self, fig):
        """Orbital der Abbildung in der Auflösung des Exports rechnen, solange das Exportfenster offen ist."""
        art = getattr(self.F, "orb_art", None)
        if art is not None and art.gpu and getattr(self.canvas, "orb_background", False):
            F = self.copy_build(fig)
            if F is not None and F.orb_art is not None:
                ORB.save_ahead(F.orb_art, F.cfg["dpi"])

    def sync_item(self):
        """Bedienelemente nach dem Wechsel der Struktur."""
        self.sync_widgets()

    def chip_current(self):
        """Bei mehreren immer die gezeigte."""
        return self.items_current if len(self.entries()) > 1 else super().chip_current()

    def pick_item(self, i):
        same = i == self.items_current
        if not same:
            self.st["current"], self.sel = self.entries()[i]["uid"], []
            self.item_switched()
            self.sync_item()
            self.render()
        self.show_topic(None if same and self.pview["open"] == "item" else "item")

    def fill_chip_menu(self, m, i):
        m.addAction(STYLE.icon("trash"), T(self.REMOVE), lambda: self.remove_item(i))

    def remove_item(self, i):
        self.remove_entry(self.entries()[i])

    # -- Ergebnisseiten: ihre Karte steht auf der Abbildung unter „⋯“, auf der Seite selbst in der Leiste ------------------
    TOPIC_PAGES = {"homa": ("homa", "")}                     # auch neben der Hauptabbildung: dort zeigt HOMA seine Ringe

    def topic_pages(self, key):
        """Thema einer Seite, der noch die Daten fehlen: neben der Abbildung, sonst käme man nie an „Datei hinzufügen“."""
        ps = super().topic_pages(key)
        return ("",) if key in self.own_pages() and not self.page_there(key) else ps

    def topic_has(self, key):
        f = self.page_figs.get(key[6:]) if key.startswith("texts_") else None
        return f is None or bool(f.texts.card.rows)           # 3D-Bild: keine Texte

    def _homa_topic(self):
        t, h = self.topic("homa", T("homa_card")), self.homa
        self._add_dock("homa", "molecule", T("homa_card"))
        t.field(T("homa_var"), *self.at(P.Select(h.cmb_var)), tip=h.cmb_var.toolTip())
        self.add_switch(t, T("homa_fig"), h.cb_fig)
        t.add(P.Note(h.lbl_hint))

    # -- Auswahl: angeklickte Atome ------------------------------------------------------------------------
    def measure_topic(self):
        """Thema des Messens (im Packungsbild das der Abstände)."""
        return "measure"

    def atom_clicked(self, k):
        super().atom_clicked(k)
        if self.sel and self.pview["open"] not in self.STAY + (self.measure_topic(),):
            self.show_topic(self.measure_topic())             # angeklicktes Atom: Karte zeigt, was man damit tun kann

    def picked_text(self):
        """„C1–C2“ der gewählten Atome, sonst leer."""
        mol = getattr(self.F, "mol", None)
        return T("pan_picked", atoms=XRAY.param_name(mol, self.sel, sep=", ")) if mol is not None and self.sel else ""

    def value_head(self, t):
        """Messwert der gewählten Atome groß, darunter, was dazu zu sagen ist, und „Auswahl aufheben“."""
        def part(i):
            return self.lbl_meas.text().split("\n", 1)[i] if self.sel and "\n" * i in self.lbl_meas.text() else ""
        self.lb_value = t.add(P.label("", "text", strong=True))
        self.lb_value.setWordWrap(True)
        t.add(P.Note(lambda: T("pan_mol_pick") if not self.sel else part(1)))
        t.field(T("acc_atoms"), P.Line.on(self.sel_text, self.pick_atoms, P.WIDE_W), tip=T("acc_atoms_tip"))
        return part

    def sel_text(self):
        """Gewählte Atome als „C1, N2“ (Feld „Atome“)."""
        mol = getattr(self.F, "mol", None)
        return P.plain(XRAY.param_name(mol, self.sel, sep=", ")) if mol is not None and self.sel else ""

    def pick_atoms(self, text):
        """Atome nach ihrem Namen wählen (ohne Maus), in der eingegebenen Reihenfolge; leer hebt die Auswahl auf."""
        mol = getattr(self.F, "mol", None)
        if mol is None:
            return
        names = {}
        for i, a in enumerate(mol.atoms):
            names.setdefault(P.plain(XRAY.param_name(mol, [a["key"]])).casefold(), i)
        want = [w for w in re.split(r"[,;\s\-–]+", text) if w]
        bad = [w for w in want if w.casefold() not in names]
        if bad or len(want) > 4:
            self.tell(T("acc_atoms_bad", names=", ".join(bad)) if bad else T("acc_atoms_many"), ms=0)
            return self.sync_soon()
        for i in [mol.find_key(k) for k in list(self.sel)]:   # derselbe Weg wie ein Klick: an oder aus
            if i is not None:
                self.atom_clicked(i)
        for w in dict.fromkeys(w.casefold() for w in want):
            self.atom_clicked(names[w])
        self.sync_soon()

    def color_row(self, t, text, btn, tip=""):
        """Zeile mit dem Farbfeld eines Farbknopfs (`TABS.color_button`)."""
        sw = P.Swatch(tip or text)
        sw.src = btn
        sw.clicked.connect(lambda: (btn.click(), self.sync_soon()))
        self.swatches.append(sw)
        return t.field(text, *self.at(sw), tip=tip)

    def start_view(self, t, get, changed):
        """„Startansicht“ einer Seite mit eigenem 3D-Bild."""
        old = XRAY.view_reset_button(get, changed)
        old.setParent(self)
        old.hide()
        b = P.TextButton(T("xr_reset_view"), "reset")
        b.clicked.connect(old.click)
        t.line(b)

    def file_rows(self, t, table, remove, pick=None):
        """Dateien einer Seite: Name, Art, Papierkorb; mit `pick` ist genau eine gewählt."""
        def drop(i):
            name = table.item(i, 0).text()
            table.blockSignals(True)                          # nur die Zeile meinen, nicht vorher auf sie umschalten
            table.selectRow(i)
            table.blockSignals(False)
            remove()
            self.sync_soon()
            self.tell(T("pan_removed", name=name), links=[(T("act_undo"), self.main.undo)])

        def row(i):
            on, name, kind, off = P.Toggle(None, T("pan_visible")), P.NameLabel(), P.label("", "text2"), P.IconButton("trash", T("pan_remove"), danger=True)
            on.clicked.connect(lambda *_: (table.selectRow(i), self.sync_soon()))
            off.clicked.connect(lambda: drop(i))
            w = P.row(name, None, kind, off, on)
            w.on, w.name, w.kind = on, name, kind
            return w
        rows = t.add(P.RowList(row, 2, [("name", T("col_file"), True), ("kind", T("col_kind"))]))
        rows.table, rows.pick = table, pick
        self.file_lists.append(rows)
        return rows

    def add_button(self, t, text, fn, key, tip=""):
        b = P.TextButton(text, "add", soft=True, tip=tip)
        b.clicked.connect(lambda: (fn(), self.sync_result_tabs(), self.show_topic(key)))   # geladen: ihre Seite zeigen
        t.line(b)

    def build_view(self, t):
        """Zeilen des Themas „Ansicht“."""
        t.add(*self.at(P.Choice(self.cmb_step, [self.cmb_step.itemText(i) for i in range(self.cmb_step.count())]))).setToolTip(T("pan_step_tip"))
        for ax in "xyz":
            bs = [P.IconButton(ic, T("pan_turn_tip")) for ic in ("minus", "add")]
            for b, sg in zip(bs, (-1, 1)):
                b.clicked.connect(lambda _=False, ax=ax, sg=sg: self.rotate_view(ax, sg * self.cmb_step.currentData()))
            t.field(T("pan_turn_" + ax), *bs)
        t.head(T("pan_by_atoms"))
        t.add(P.Note(lambda: self.picked_text() or T("pan_align_pick")))
        self.b_dirs = []
        for d in ("left", "up", "down", "right"):
            b = P.IconButton("to_" + d, T("xr_align_bond_tip"))
            b.clicked.connect(lambda _=False, d=d: self.align_bond(d))
            self.b_dirs.append(b)
        self.row_dirs = t.field(T("xr_align_bond"), *self.b_dirs)
        self.b_plane = P.TextButton(T("pan_plane_front"), tip=T("xr_align_plane_tip"))
        self.b_plane.clicked.connect(self.align_plane)
        t.line(self.b_plane)
        t.head(T("pan_whole_view"))
        flip, tpl = P.TextButton(T("pan_from_behind"), tip=T("xr_flip_tip")), P.TextButton(T("pan_like_drawing"), tip=T("xr_template_tip"))
        flip.clicked.connect(lambda: self.rotate_view("y", 180))
        tpl.clicked.connect(lambda: self.align_template())
        t.line(flip, tpl)
        self.b_prev, start = P.TextButton(T("xr_prev_view"), "undo", tip=T("xr_prev_view_tip")), \
            P.TextButton(T("xr_reset_view"), "reset", tip=T("xr_reset_view_tip"))
        self.b_prev.clicked.connect(lambda: XRAY.previous_view(self))
        start.clicked.connect(self.reset_view)
        t.line(self.b_prev, start)
        t.add(P.Note(self.lbl_align))
        t.add(P.Note(lambda: T("pan_mouse_hint")))

    def sync_view(self):
        for b in self.b_dirs:
            b.setEnabled(len(self.sel) >= 2)
        self.b_plane.setEnabled(len(self.sel) >= 3)
        self.b_prev.setEnabled(any(h[0] is self.entry() for h in self.__dict__.get("_view_hist") or ()))

    def sync_topics(self):
        super().sync_topics()
        for sw in self.swatches:
            if sw.color != sw.src.property("color"):
                sw.color = sw.src.property("color")
                sw.update()
        for rows in self.file_lists:
            tb = rows.table
            for i, w in enumerate(rows.set_count(tb.rowCount())):
                full = tb.item(i, 0).text()
                kind = tb.item(i, tb.columnCount() - 1).text()
                w.kind.setText(kind if len(kind) < 23 else "")   # lange Aufzählung (NBO) nur im Tooltip
                w.name.setText(full)
                w.setToolTip(f"{full}\n{kind}")
                w.on.setVisible(rows.pick is not None and tb.rowCount() > 1)
                w.on.setChecked(rows.pick is not None and rows.pick() == i)
        text = self.lbl_meas.text().split("\n", 1)[0] if self.sel else ""
        self.lb_value.setText(text)
        self.lb_value.setVisible(bool(text))
        self.sync_view()

    def mol_label_rows(self, t):
        """Größe und Farbe der Atomlabels."""
        t.group(T("grp_show"))
        t.field(T("xr_label_size"), *self.at(P.Stepper(self.sp_lab, start=lambda: 10.0)), tip=self.sp_lab.toolTip())
        t.field(T("xr_label_color"), *self.at(P.Select(self.cmb_lcol)))
