"""Reaktionspfad in der neuen Oberfläche: das Diagramm als Abbildung mit Chips (Stufen), Leiste und Karte wie in den Tabs.

`ProfileTab` ist die Abbildung (Energieprofil oder IRC). Rechnung, Zustand (`dft["profile"]`) und Zeichenwerk kommen aus
`DftPages` und `diagram_layout`; hier steht nur, was die Oberfläche braucht. `ProfilePanel` setzt Leiste und Karte davor,
`PathMolPanel` zeigt die Rechnungen des Pfads in 3D. Beide teilen sich den Umschalter der Seiten (`PathPages`), der Rahmen
steht in `app/path_panel.py`."""
import html
import re
from pathlib import Path

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QCheckBox, QFileDialog, QGroupBox, QLabel, QLineEdit, QMenu, QPushButton, QVBoxLayout
from matplotlib.transforms import Bbox

from elucida.app import panel as P
from elucida.app import panel_pages as PP
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import figtexts as FT
from elucida.formats.calc import read_text
from elucida.tabs import base as TABS
from elucida.tabs import dft_pages as PG
from elucida.tabs import diagram_layout as DL
from elucida.tabs import profile_parts as PARTS
from elucida.tabs.dft_panel import DftPanel
from elucida.tabs.hand_panel import HandPanelTab
from elucida.tabs.panel_tab import TitleEdit

WIDE = P.CARD_W - 2 * P.CARD_PAD


class ProfileTab(TABS.FigureTab):
    """Diagramm eines Reaktionspfads. `state` ist der DFT-Zustand des Pfads: eigene Texte, Achsenvorgaben und Formate stehen
    dort unter der Ansicht „profile/…“, alles andere in `state["profile"]`."""
    STATE_KEY = "profile"
    LINE_STYLE, TEXT_OPTS, LABEL_CARD = False, (), True
    GUIDE, GUIDE_ACTION, GUIDE_EXTRA = "path", ("pf_load", "load_calculations"), "guide_extra"
    DEFAULT_STATE = {}

    def __init__(self, main, state):
        self.mol, self.pages = main.tab, main.tab.pages       # Rechnungen und Rechenteil des Pfads
        self.linker = None
        super().__init__(main, state)

    @property
    def prof(self):
        return self.pages.prof

    @property
    def mode(self):
        return self.prof["mode"]

    def build_controls(self):
        """Nur die Bildunterschrift (Seite „SI-Text“): eigener Text oder die automatische."""
        g = self.grp_caption = QGroupBox(T("cap_box"))
        f = STYLE.make_form(g)
        ed = QLineEdit(self.prof.get("composition_caption", ""))
        ed.setPlaceholderText(T("pf_cap_auto"))
        ed.editingFinished.connect(self.cap_edited)
        self.ed_cap = {"own": ed}
        f.addRow(T("pf_cap_own"), ed)
        self.lbl_cap = STYLE.SiText()
        f.addRow(self.lbl_cap)

        self.conf_page = QGroupBox(T("pf_conf_table"))
        v = QVBoxLayout(self.conf_page)
        self.tbl_conf = STYLE.name_table(STYLE.summary_grid(
            [T("pf_col_level"), T("pf_col_conf"), f"G{STYLE.QTY} [Eh]", f"ΔG{STYLE.QTY} [kcal mol⁻¹]", f"g{STYLE.QTY}", T("pf_col_share")]),
            "conformers", "Conformers")
        self.tbl_conf.elide_col = 1
        v.addWidget(self.tbl_conf)
        self.lbl_conf = QLabel("")
        self.lbl_conf.setWordWrap(True)
        self.lbl_conf.setProperty("plaintext", True)
        v.addWidget(self.lbl_conf)

    def arrange(self):
        super().arrange()
        self.to_right(self.conf_page, T("pf_conf_table"))

    def result_empty(self):
        return [(self.conf_page, self.tbl_conf.rowCount() == 0)]

    def fill_conformers(self):
        """Tabelle der Konformere: G wie gerechnet, ΔG zum tiefsten, Anteil; dieselben Zahlen wie in der SI."""
        try:
            rows = PARTS.conf_table(self.pages) if self.mode == "levels" else []
        except Exception:                                     # Gründe stehen unter der Abbildung
            rows = []
        STYLE.fill_summary(self.tbl_conf, [
            [PG.label_plain(a), b, f"{g:.8f}".replace("-", "−") if g is not None else "–", PG.kcal(rel) if rel is not None else "–",
             str(deg), f"{100 * w:.1f} %" if w is not None else "–"] for a, b, g, rel, deg, w, _on in rows])
        self.lbl_conf.setText(PARTS.conf_sentence(self.pages).strip() if rows else "")

    def methods_text(self, marked=False):
        """Methodenabsatz (Klartext); `marked` verlangt die Seite „SI-Text“ mit Formelsatz."""
        h = PARTS.methods_html(self.pages) if self.mode == "levels" else ""
        return h if marked else html.unescape(re.sub(r"<[^>]+>", "", h))

    def cap_edited(self):
        t = self.ed_cap["own"].text().strip()
        if t != self.prof.get("composition_caption", ""):
            self.prof["composition_caption"] = t
            if not t:
                self.prof.pop("composition_caption")
            self.show_caption()
            self.main.push_undo()

    def guide_extra(self):
        b = QPushButton(T("pf_from"))
        b.clicked.connect(self.from_compounds)
        return b

    def collect_common(self):
        """Größe und Achsen dieses Tabs stehen im Profil; hier nur die Formate (die übrigen Felder gehören der 3D-Ansicht)."""
        self.st["fmt"] = {e: cb.isChecked() for e, cb in self.cb_fmt.items() if e != "pptx" or cb.isChecked()}

    # -- Abbildung ----------------------------------------------------------------------------------------------
    def base_cfg(self):
        return self.pages.cfg("levels" if self.mode == "levels" else "irc")

    def build(self, fig):
        F, notes = self.pages.build(fig)
        if fig is self.fig:
            for n in notes:
                self.add_note(n)
        return F

    def render(self):
        if self.linker is not None:
            self.linker.disconnect()
            self.linker = None
        self.fill_conformers()
        super().render()
        if self.F is None and not self.is_empty():            # Rechnungen da, aber kein Bild: der Grund statt der Anleitung
            self.why.setText("\n".join(self._notes) or T("dft_prof_empty"))
            self.preview_stack.setCurrentWidget(self.why_page)
            self.lbl_note.hide()
        if self.F is not None and self.mode == "levels" and self.dragger is not None:
            if self.hover is not None:
                self.hover.disconnect()                       # Stufen sind keine Messpunkte
                self.hover = None
            self.linker = DL.LinkMouse(self.F, self.F.profile_rows, self.pages.link, self.pages.level_moved,
                                       free_y=self.schematic())

    def redraw(self):
        """Aus `DftPages.refresh`: jede Änderung an Rechnungen, Werten oder Stil."""
        if self.isVisible():
            self.timer.stop()
            self.render()
        else:
            self._render_pending = True

    def schematic(self):
        return self.pages.style_of("levels")[1].get("mode", "scaled") == "schematic"

    def is_empty(self):
        return not self.pages.profile_entries() and not self.prof["irc"]

    def hover_text(self, x, val, name):
        return "" if val is None else T("hover_y", lam=x, y=val, name=name)

    # -- eigene Texte, Lage, Achsen: Ansicht „profile/levels“ bzw. „profile/irc“ ------------------------------------
    def label_view(self):
        return "profile/" + self.mode

    def axes_own(self):
        return self.pages.axes_own()

    def set_axis(self, key, value, view=None):
        super().set_axis(key, value, view or self.pages.axes_view(key[0]))

    def layout_changed(self, moved):
        if not moved:
            return
        ex = TABS.move_extra_labels(self.st.get("extra_labels"), moved)
        if ex is not None:
            self.st["extra_labels"] = ex
        if moved:
            self.pages.images_moved(self.F, moved)
        self.main.push_undo()

    def reset_layout(self):
        self.pages.reset_labels()

    def reset_defaults(self):
        """Stil und Achsen auf Standard; Werte, Verbinder, Abschnitte und Lage der Stufen bleiben."""
        axes = {v: o for v, o in (self.st.get("axes") or {}).items() if not v.startswith("profile/" + self.mode)}
        if axes:
            self.st["axes"] = axes
        else:
            self.st.pop("axes", None)
        self.pages.reset_style()

    # -- Unterschrift ---------------------------------------------------------------------------------------------
    def show_caption(self):
        ed, own = self.ed_cap["own"], self.prof.get("composition_caption", "")
        if not ed.hasFocus() and ed.text() != own:            # auch auf der Zeichenfläche oder über „Rückgängig“ geändert
            ed.setText(own)
        super().show_caption()

    def si_caption(self, _name=None):
        return self.pages.caption(self.main.export_name())

    # -- Rechnungen -----------------------------------------------------------------------------------------------
    def load_calculations(self):
        ps, _ = QFileDialog.getOpenFileNames(self, T("rp_load_calculation_files"), self.main.settings.value("last_dir", ""),
                                             f"{T('dft_flt')} (*.out *.log *.xyz *.cube *.cub *.molden *.input);;{T('flt_all')}")
        self.add_calculations(ps)

    def add_calculations(self, ps):
        """Ausgaben aus Dialog oder Ablegen; eine IRC erkennt ihre Tabelle in der Datei."""
        irc = [p for p in ps if Path(p).suffix.lower() == ".out" and "IRC PATH SUMMARY" in read_text(p)]
        for p in irc:
            self.pages.load_irc(p)
        self.mol.open_files([p for p in ps if p not in irc])
        self.pages.refresh()

    def from_compounds(self):
        """Rechnungen der Verbindungen des Projekts zur Auswahl (die neue Oberfläche zeigt sie in der Karte)."""


class PathPages:
    """Mischklasse: der Umschalter oben rechts nennt die Seiten beider Tabs des Pfads (`path_panel.PathPanelWorkspace`)."""

    def _build_frame(self):
        super()._build_frame()
        self.seg_page.changed.disconnect()
        self.seg_page.changed.connect(self._go)

    def _go(self, i):
        ws = self.main.__dict__.get("workspace")
        self.right_tabs.setCurrentIndex(self._pages[i]) if ws is None else ws.pick(i)

    def _sync_pages(self):
        super()._sync_pages()
        ws = self.main.__dict__.get("workspace")
        if ws is not None:
            ws.fill_segment(self)


class PathMolPanel(PathPages, DftPanel):
    """3D-Ansicht der Rechnungen eines Pfads; was zu einer einzelnen Verbindung gehört (Orbitalübersicht, NICS, ACID, NBO, Multireferenz, HOMA),
    gibt es hier nicht (ui.md), die zusammengesetzten Energien stehen beim Diagramm."""
    ADD_FILES = "pf_calcs"
    MORE = ("size",)
    NOT_HERE = ("orbpanel", "nics", "acid", "nbo", "mr", "homa", "composite", "texts_nics")

    def __init__(self, main, state):
        super().__init__(main, state)
        self.orbpanel.enabled = self.pages.nics_enabled = self.acid_page.enabled = self.nbo.enabled = self.mr_page.enabled = False
        self.orbpanel.sync()
        self.pages.sync_nics()
        self.acid_page.sync()
        self.nbo.sync()

    def topic_has(self, key):
        return key not in self.NOT_HERE and super().topic_has(key)

    def result_empty(self):
        gone = {self.orbpanel.group, self.pages.nics_group, self.acid_page.group, self.homa.page, self.nbo.page, self.mr_page}
        return [(w, True if w in gone else e) for w, e in super().result_empty()]

    def render(self, push=True):
        """Verborgen erst beim Zeigen zeichnen: jede geladene Rechnung käme sonst einzeln in 3D."""
        if self.isVisible() or self.__dict__.get("_now"):
            return super().render(push)
        self._render_pending = True
        self.update_si()
        self.sync_result_tabs()
        if push:
            self.main.push_undo()


    def _render_first(self):
        self._now = True                                      # verlangt (`ensure_rendered`), auch wenn die Seite verborgen ist
        try:
            super()._render_first()
        finally:
            self._now = False


class NameEdit(TitleEdit):
    """Beschriftung im Bild (Stufe, Verbinder) mit tief und hoch: „H₂O“, „TS1‡“. Ungeformter Text bleibt, wie er ist."""

    def __init__(self, title, row, store):
        super().__init__(row, store)
        STYLE.item_at(self.layout(), 0).widget().setText(title)
        self.ed.setAccessibleName(title)

    def value(self):
        return FT.from_html(self._html(self.ed)).replace("\n", " ").strip()


def _row(key, own, auto):
    return dict(key=key, text=own or None, src=own or auto, auto=auto, auto_src=auto)


class ProfilePanel(PathPages, HandPanelTab, ProfileTab):
    OPEN = "energy"
    ADD_FILES = "pf_calcs"
    REMOVE = "pf_remove"
    SKIP = ("curves", "font")
    MORE = ("composite", "sections", "size")
    LOOK = ("edges", "barriers", "axes", "style", "texts", "sections", "size")
    TOPIC_PAGES = {"import": ("",), "si": ("si",)}

    def __init__(self, main, state):
        self._pick, self._late_fn = {"edges": 0, "sections": 0, "barriers": 0}, None
        self._hints = {}                                      # Vorschläge für Strukturen je Stufe
        super().__init__(main, state)
        self.btn_presets = None                               # eigene Stilvorlagen statt Dateien
        self.lbl_methods.methods = False                      # der Methodentext kommt schon gesetzt (HTML)
        self._methods_actions[1].hide()                       # „Aufbau-Text“ beschreibt Geräte, hier gibt es keine
        self._late = QTimer(self, singleShot=True, interval=250)
        self._late.timeout.connect(self._late_run)
        self.why_page, self.why = QLabel(), None
        self.why = STYLE.SciLabel("", T("dft_prof_empty"))
        self.why.setWordWrap(True)
        self.why_page = TABS.page_wrap(self.why)
        self.preview_stack.addWidget(self.why_page)
        self.right_tabs.setTabText(self.right_tabs.indexOf(self.preview_stack), T("pf_diagram"))

    def own_pages(self):
        return {"si": self.si_page}

    def is_empty(self):
        return super().is_empty() and self.pview["open"] != "import"

    # -- Felder des Rechenteils, die erst mit „fertig“ gelten ---------------------------------------------------------
    def _late_run(self):
        fn, self._late_fn = self._late_fn, None
        if fn is not None:
            fn()

    def soon(self, fn):
        """Kurz nach dem letzten Schritt übernehmen (− und + gehalten: ein Neuzeichnen, ein Rückgängig-Schritt)."""
        if self._late_fn is not None and self._late_fn != fn:
            self._late_run()
        self._late_fn = fn
        self._late.start()

    def num(self, t, text, src, tip="", **kw):
        s = P.Stepper(src, **kw)
        s.spin.valueChanged.connect(lambda *_: self.soon(src.editingFinished.emit))
        return t.field(text, *self.at(s), tip=tip or src.toolTip())

    # -- Stufen (bzw. IRC-Kurven) als Chips -----------------------------------------------------------------------------
    def listed(self):
        """[(Kennung, Zeile)] in der Reihenfolge des Bilds."""
        if self.mode == "irc":
            return [(c["uid"], c) for c in self.prof["irc"]]
        es = [(e, self.pages.spec(e, i)) for i, e in enumerate(self.pages.profile_entries())]
        return [(e["uid"], dict(d, entry=e)) for e, d in sorted(es, key=lambda x: int(x[1]["step"]))]

    def chosen(self):
        i, rows = self.items_current, self.listed()
        return rows[i] if 0 <= i < len(rows) else (None, None)

    def item_rows(self):
        out, cur, levels = [], -1, self.mode == "levels"
        rows, paths, _notes = self.pages.levels_spec() if levels else ([], [], [])
        shown = {r["uid"]: r for r in rows}
        for i, (uid, d) in enumerate(self.listed()):
            r = shown.get(uid)
            lab = d["label"] if levels else d.get("label") or Path(d["file"]).stem
            name, plain = PG.label_html(lab), PG.label_plain(lab)
            on = not levels or d["on"]
            tip, color = [plain], None
            if levels:
                tip.append(self.pages.sum_text(uid) or self.pages.calc_name(uid))
                if r is not None:
                    color = ((self.prof.get("layout") or {}).get("nodes") or {}).get(uid, {}).get("color") or \
                        self.pages._level_auto_color(r, paths)
                    tip.append(self.value_text(r))
                elif on:
                    name = PP.warned(name)
                    tip.append(T("pf_no_value"))
            out.append(dict(title=name, plain=plain, tip="\n".join(tip + ([] if on else [T("pan_hidden")])), visible=on,
                            color=color or ("#000000" if levels else None)))
            if uid == self.pview["sel"]:
                cur = i
        self.uids = [u for u, _d in self.listed()]
        if cur >= 0 and levels:
            self.pages.select_level(self.pview["sel"])
        return out, cur

    def value_text(self, r):
        return f"{PG.KINDS[self.prof['y']][0]} = {PG.energy_text(r['value'], self.pages.unit())} " \
               f"{ {'kcal': 'kcal mol⁻¹', 'kJ': 'kJ mol⁻¹', 'eV': 'eV'}[self.pages.unit()]}" + r.get("mark", "")

    def pick_item(self, i):
        rows = self.listed()
        uid = rows[i][0] if 0 <= i < len(rows) else None
        self.pview["sel"] = None if uid is None or (uid == self.pview["sel"] and self.pview["open"] == "item") else uid
        if self.pview["sel"] and self.mode == "levels":
            self.st["current"] = uid                          # dieselbe Rechnung in 3D und bei ihren Summanden
        self.sync_panel()
        self.show_topic("item" if self.pview["sel"] else None)

    def pick_uid(self, uid):
        if uid in self.uids and (uid != self.pview["sel"] or self.pview["open"] != "item"):
            self.pick_item(self.uids.index(uid))

    def show_item(self, i, on):
        if self.mode == "levels":
            self.pages.set_spec(self.uids[i], "on", bool(on))

    def move_item(self, src, dst):
        """Andere Reihenfolge: die Schritte bleiben, die Stufen tauschen sie (Verzweigungen behalten ihre Form)."""
        if self.mode == "irc":
            return self.pages.move_irc(src, dst)
        rows = self.listed()
        order = [u for u, _d in rows]
        order.insert(dst, order.pop(src))
        self.pages.set_steps(dict(zip(order, [int(d["step"]) for _u, d in rows])))

    def color_item(self, i, c):
        self.pages.select_level(self.uids[i])
        self.pages._level_set("color", c)

    def fill_chip_menu(self, m, i):
        if self.mode == "levels":
            return super().fill_chip_menu(m, i)
        m.addAction(STYLE.icon("trash"), T("rp_remove_irc_curve"), lambda: self.remove_item(i))

    def remove_item(self, i):
        """Rechnung (samt Stufe) bzw. IRC-Kurve aus dem Pfad nehmen; rückgängig machbar, die Datei bleibt."""
        self.pview["sel"] = None
        if self.mode == "irc":
            self.pages.irc_list.selectRow(i)
            return self.pages.remove_irc()
        uid = self.uids[i]
        for key in ("barriers", "edges"):                     # Pfeile und Verbinder dieser Stufe gehen mit
            if self.prof.get(key):
                self.prof[key] = [x for x in self.prof[key] if uid not in (x["a"], x["b"])]
        if self.prof.get("barriers") == []:
            self.prof.pop("barriers")
        self.mol.remove_entry(next(e for e in self.mol.entries() if e["uid"] == uid))
        self.main.push_undo()

    # -- Hinzufügen --------------------------------------------------------------------------------------------------
    def add_files(self):
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        m.addAction(STYLE.icon("open"), T("pf_load"), self.load_calculations)
        m.addAction(T("pf_from"), self.from_compounds)
        gone = [e for e in self.pages.calc_entries() if e["uid"] in self.prof.get("removed_species", [])]
        if gone:                                              # in früheren Versionen beiseite gelegte Stufen
            m.addSeparator()
            for e in gone:
                m.addAction(T("pf_restore", name=e.get("name") or Path(e["file"]).stem), lambda u=e["uid"]: self.pages.restore_uid(u))
        m.popup(self.btn_files.mapToGlobal(QPoint(0, self.btn_files.height() + 6)))

    def from_compounds(self):
        self.candidates = self.main.workspace.candidates()
        if not self.candidates:
            return self.main.error(T("rp_no_dft_calculations_have_been_loaded_in_the_compounds_yet"))
        for w in self.import_rows.set_count(0) or ():
            w.deleteLater()
        self.pview["open"] = "import"
        self.sync_panel()
        self.show_topic("import")

    def _import_topic(self):
        t = self.topic("import", T("rp_import_calculations"))
        t.add(P.Note(lambda: T("pf_import_hint")))
        self.candidates = []
        self.import_rows = t.add(P.RowList(self._import_row, 2, [("name", T("col_calc"), True), ("src", T("col_source"))]))
        ok, no = P.TextButton(T("pf_import_ok"), "add", soft=True), P.TextButton(T("cancel"))
        ok.clicked.connect(self._import)
        no.clicked.connect(lambda: self._import_done(None))
        t.line(ok, no)

    def _import_row(self, _i):
        on, name, src = QCheckBox(), P.label("", "text"), P.label("", "text2")
        w = P.row(on, name, None, src)
        w.on, w.name, w.src = on, name, src
        return w

    def _import(self):
        got = [c for c, w in zip(self.candidates, self.import_rows.rows) if w.on.isChecked()]
        if got and self.main.workspace.import_calculations(got) is not False:
            self._import_done(True)

    def _import_done(self, _ok):
        self.candidates = []
        self.pview["open"] = None
        self.show_topic(None)
        self.pages.refresh()
        self.sync_panel()

    # -- Karte einer Stufe -----------------------------------------------------------------------------------------------
    def build_item(self, t):
        pg = self.pages
        lv = self.part_level = t.add(P.Topic())
        self.ed_label = lv.add(NameEdit(T("pf_label"), self._label_row, lambda key, text: pg.set_label(key, text)))
        lv.add(P.Note(self._level_note))
        lv.head(T("pf_calc"))
        self.part_rows = lv.add(P.RowList(self._part_row))
        b = self.b_part = P.TextButton(T("pf_part_add"), "add", soft=True, tip=T("rp_part_tip"))
        b.clicked.connect(self._part_menu)
        lv.line(b)
        self.row_mr = lv.field(T("rp_level_mr"), *self.at(P.Select(pg.cmb_level_mr, P.WIDE_W)), tip=T("rp_level_mr_tip"))
        self.row_root = lv.field(T("rp_level_root"), *self.at(P.Select(pg.cmb_level_root, P.WIDE_W)), tip=T("rp_level_root_tip"))
        self._conf_rows(lv)
        self._image_rows(lv)
        self.sw_vis = P.Toggle(None, T("pan_visible"))
        self.sw_vis.toggled.connect(lambda on: self.items_current >= 0 and self.show_item(self.items_current, on))
        lv.field(T("pan_visible"), self.sw_vis)
        x = self.extra(lv, "level")
        self.n_step = P.Number(decimals=0, lo=-1000, hi=1000, step=1, width=P.WIDE_W, tip=T("pf_step_tip"))
        self.n_step.edited.connect(lambda v: self.chosen()[0] and pg.set_spec(self.chosen()[0], "step", int(v)))
        x.field(T("dft_prof_step"), self.n_step, tip=T("pf_step_tip"))
        x.field(T("dft_prof_paths"), P.Line.on(lambda: str((self.chosen()[1] or {}).get("paths", "")), self._set_paths, P.WIDE_W),
                tip=T("pf_paths_tip"))
        self.num(x, T("rp_layout_x"), pg.level_spins["x"])
        self.num(x, T("rp_plateau_width"), pg.level_spins["width"])
        self.row_y = self.num(x, T("rp_layout_height"), pg.level_spins["y"])
        self.row_break = self.add_switch(x, T("rp_break_after"), pg.cb_level_break)
        self.sw_color = P.Swatch(T("pan_color_tip"))
        self.sw_color.clicked.connect(lambda: self.ask_color(self.items_current))
        x.field(T("rp_plateau_color"), self.sw_color)
        self.b_auto = P.TextButton(T("rp_auto_level"), "reset", tip=T("rp_auto_level_tip"))
        self.b_auto.clicked.connect(pg.level_auto)
        self.row_auto = x.line(self.b_auto)
        ic = self.part_irc = t.add(P.Topic())
        ic.field(T("ov_name"), P.Line.on(lambda: (self.chosen()[1] or {}).get("label", "") if self.mode == "irc" else "",
                                         lambda v: self.chosen()[0] and pg.set_irc_label(self.chosen()[0], v), P.WIDE_W))
        b = self.b_remove = P.TextButton(T(self.REMOVE), "trash", tip=T("pf_remove_tip"))
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(b)

    # Konformere der Stufe
    def _conf_rows(self, lv):
        c = self.conf_box = lv.add(P.Topic())
        c.head(T("pf_conf")).setToolTip(T("pf_conf_tip"))
        self.seg_conf = c.add(P.Segment([T("pf_conf_lowest"), T("pf_conf_boltzmann")]))
        self.seg_conf.setToolTip(T("pf_conf_tip"))
        self.seg_conf.changed.connect(lambda i: self.pages.set_conformers(self.chosen()[0], mode=PARTS.CONF.MODES[i]))
        self.conf_rows = c.add(P.RowList(self._conf_row, heads=[("name", T("col_conf"), True), ("share", T("col_share")), ("g", "<i>g</i>")]))
        c.add(P.Note(self._conf_note))
        b = self.b_conf = P.TextButton(T("pf_conf_add"), "add", soft=True, tip=T("pf_conf_add_tip"))
        b.clicked.connect(lambda: self._calc_menu(self.b_conf, {m["uid"] for m in self._members()},
                                                  lambda u: self.pages.add_conformer(self.chosen()[0], u)))
        lv.line(b)

    def _members(self):
        """Konformere der gewählten Stufe: [dict(uid, name, g, share, best)]; ohne weitere nur sie selbst."""
        uid, d = self.chosen()
        if uid is None or self.mode != "levels":
            return []
        if not d.get("conformers"):
            return [dict(uid=uid, name=self.pages.calc_name(uid), g=1, share=None)]
        it = next((i for i in self.pages.items() if i["uid"] == uid), None)
        ms = it["conf"]["members"] if it is not None else self.pages.conf_of(uid, [])["members"]
        try:
            w = PARTS.conf_result(it)["weights"] if it is not None else []
        except Exception:
            w = []
        return [dict(uid=m["uid"], name=m["name"], g=m["g"], share=float(w[k]) if w else None) for k, m in enumerate(ms)]

    def _conf_row(self, _i):
        name, share = P.label("", "text"), P.label("", "text2")
        g, off = P.Number(decimals=0, lo=1, hi=999, step=1, width=46, tip=T("pf_conf_g_tip")), P.IconButton("trash", T("pf_conf_off"), danger=True)
        w = P.row(name, None, share, g, off)
        w.name, w.share, w.g, w.off, w.uid = name, share, g, off, None
        g.edited.connect(lambda v: self.pages.set_conformers(self.chosen()[0], member=w.uid, g=v))
        off.clicked.connect(lambda: self.pages.remove_conformer(self.chosen()[0], w.uid))
        return w

    def _conf_note(self):
        d = self.chosen()[1] or {}
        return T("pf_conf_g_tip") if self.mode == "levels" and d.get("conformers") and d.get("conf_mode") == "boltzmann" else ""

    # Struktur und 3D-Ansichten an der Stufe
    def _image_rows(self, lv):
        lv.head(T("pf_struct"))
        self.b_draw, self.b_struct, off = P.TextButton(T("pf_struct_draw"), "edit", soft=True), \
            P.TextButton(T("pf_struct_pick"), "molecule", soft=True), P.IconButton("trash", T("pf_struct_off"), danger=True)
        self.b_draw.clicked.connect(self.draw_structure)
        self.b_struct.clicked.connect(self._struct_menu)
        off.clicked.connect(lambda: self.pages.remove_structure(self.chosen()[0]))
        self.b_struct_off = off
        lv.line(self.b_draw, self.b_struct, off)
        self.note_struct = lv.add(P.Note(lambda: self._hint()[1]))
        self.b_take = P.TextButton("", "add")
        self.b_take.clicked.connect(lambda: self.pages.give_structure(self.chosen()[0], self._hint()[2]))
        self.row_take = lv.line(self.b_take)
        self.view_rows = lv.add(P.RowList(self._view_row, 2))
        self.b_view = P.TextButton(T("pf_view_add"), "turn", tip=T("pf_view_add_tip"))
        self.b_view.clicked.connect(self.add_view)
        lv.line(self.b_view)

    def _hint(self):
        """(Verbindung, Satz, Datei) der Struktur, die zu dieser Rechnung passt, solange die Stufe keine hat; nie von selbst gesetzt."""
        uid, d = self.chosen()
        if uid is None or self.mode != "levels" or d.get("structure") or self.main.__dict__.get("workspace") is None:
            return "", "", ""
        if uid not in self._hints:
            got = {}
            for name, path in self.main.workspace.structures():
                m = PARTS.structure_match(self.mol, d["entry"], path)
                if m is not None:
                    got.setdefault(m, (name, T("pf_struct_" + m, name=name), path))
            self._hints[uid] = got.get("same") or got.get("formula") or ("", "", "")
        return self._hints[uid]

    def _struct_menu(self):
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        uid = self.chosen()[0]
        for name, path in self.main.workspace.structures():
            m.addAction(T("pf_struct_from", name=name), lambda p=path: self.pages.give_structure(uid, p))
        m.addSeparator()
        m.addAction(STYLE.icon("open"), T("pf_struct_file"), self.pick_structure)
        m.popup(self.b_struct.mapToGlobal(QPoint(0, self.b_struct.height() + 4)))

    def pick_structure(self):
        s = self.main.settings
        p, _ = QFileDialog.getOpenFileName(self, T("dlg_structure"), s.value("last_img_dir", ""), f"{T('flt_struct')};;{T('flt_all')}")
        if p:
            self.pages.give_structure(self.chosen()[0], p)

    def draw_structure(self):
        uid, d = self.chosen()
        if uid is not None:
            self.main.workspace.draw(uid, d.get("structure"), PG.label_plain(d["label"]))

    def _view_row(self, _i):
        name, off = P.label("", "text"), P.IconButton("trash", T("pf_view_off"), danger=True)
        w = P.row(name, None, off)
        w.name, w.uid = name, None
        off.clicked.connect(lambda: self.pages.remove_view(w.uid))
        return w

    def _views(self):
        uid = self.chosen()[0]
        return [a for a in self.prof.get("annotations", []) if a.get("mode") == "levels" and a["anchor"].get("species") == uid] if uid else []

    def add_view(self):
        """Molekül oder Orbital der Rechnung, wie es in der 3D-Ansicht steht, als Bild an die Stufe."""
        uid, d = self.chosen()
        try:
            self.pages.add_view(uid, self.mol.orb_index(d["entry"]))
        except Exception as ex:
            self.main.error(str(ex))

    def _label_row(self):
        uid, d = self.chosen()
        if uid is None or self.mode != "levels":
            return None
        own = (self.prof["species"].get(uid) or {}).get("label")
        auto = self.pages.calc_name(uid)
        return _row(uid, own if own != auto else None, auto)

    def _set_paths(self, v):
        uid = self.chosen()[0]
        if uid:
            self.pages.set_spec(uid, "paths", ",".join(s.strip().upper() for s in v.replace(";", ",").split(",") if s.strip()) or "A")

    def _level_note(self):
        uid, d = self.chosen()
        if uid is None or self.mode != "levels":
            return ""
        r = next((r for r in self.pages.levels_spec()[0] if r["uid"] == uid), None)
        if r is None:
            return T("pf_no_value") if d["on"] else T("pf_hidden")
        return re.sub(r"([GHE]) =", rf"\1{STYLE.QTY} =", self.value_text(r))      # Größe kursiv

    # Rechnungen der Stufe: sie selbst und weitere (A + B, 2 H2O)
    def _sum_parts(self):
        uid, d = self.chosen()
        if uid is None or self.mode != "levels":
            return []
        return [(uid, d.get("n", 1))] + [(p["uid"], p["n"]) for p in d.get("parts") or []]

    def _part_row(self, i):
        n = P.Number(decimals=0, lo=1, hi=99, step=1, width=46, tip=T("rp_count"))
        name, off = P.label("", "text"), P.IconButton("trash", T("pf_part_off"), danger=True)
        w = P.row(n, P.label("×", "text2"), name, None, off)
        w.n, w.name, w.off, w.uid = n, name, off, None
        n.edited.connect(lambda v: self.pages.set_count(self.chosen()[0], w.uid, int(v)))
        off.clicked.connect(lambda: self.pages.set_count(self.chosen()[0], w.uid, 0))
        return w

    def _part_menu(self):
        self._calc_menu(self.b_part, {u for u, _n in self._sum_parts()}, lambda u: self.pages.set_count(self.chosen()[0], u, 1))

    def _calc_menu(self, button, have, take):
        """Übrige Rechnungen des Pfads zur Auswahl."""
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        for e in self.pages.calc_entries():
            if e["uid"] not in have:
                m.addAction(e.get("name") or Path(e["file"]).stem, lambda u=e["uid"]: take(u))
        if m.isEmpty():
            m.addAction(T("pf_part_none")).setEnabled(False)
        m.popup(button.mapToGlobal(QPoint(0, button.height() + 4)))

    # -- Themen: Energie, Verbinder ----------------------------------------------------------------------------------------
    def build_eval(self):
        pg = self.pages
        t = self.topic("energy", T("pf_energy"))
        self._add_dock("energy", "chart", T("pf_energy"))
        self.row_mode = t.add(*self.at(P.Choice(pg.cmb_mode, [T("pf_levels"), "IRC"])))
        lv = self.en_levels = t.add(P.Topic())
        lv.field(T("dft_prof_y"), *self.at(P.Select(pg.cmb_y, P.WIDE_W)), tip=T("dft_prof_y_tip"))
        lv.field(T("rp_ref"), *self.at(P.Select(pg.cmb_ref, P.WIDE_W)), tip=T("rp_ref_tip"))
        t.field(T("dft_prof_unit"), *self.at(P.Select(pg.cmb_unit, P.WIDE_W)), tip=T("dft_prof_unit_tip"))
        sp = self.en_sp = t.add(P.Topic())
        sp.head(T("pf_sp")).setToolTip(T("dft_prof_y_tip"))
        sp.add(P.Note(lambda: "" if self.prof["sp"] else T("pf_sp_none")))
        self.sp_rows = sp.add(P.RowList(self._sp_row, 2))
        b = P.TextButton(T("pf_sp_add"), "add", soft=True, tip=T("dft_prof_sp_add"))
        b.clicked.connect(pg.add_sp)
        sp.line(b)
        b = P.TextButton(T("pf_composite"), "right", tip=T("cmp_tpl_tip"))
        b.clicked.connect(lambda: self.show_topic("composite"))
        self.row_comp = t.line(b)
        ic = self.en_irc = t.add(P.Topic())
        ic.field(T("dft_irc_x"), *self.at(P.Select(pg.cmb_irc_x, P.WIDE_W)))
        ic.field(T("dft_irc_ref"), *self.at(P.Select(pg.cmb_irc_ref, P.WIDE_W)))
        b = P.TextButton(T("dft_irc_add"), "add", soft=True, tip=T("dft_irc_tip"))
        b.clicked.connect(pg.add_irc)
        ic.line(b)

        t = self.topic("edges", T("dft_prof_card_edges"))
        self._add_dock("edges", "redox", T("dft_prof_card_edges"))
        self.edge_head = self._picker(t, "edges", self._edge_items, lambda i: self._edge_do(pg.remove_edge), T("pf_edge_off"))
        d = self.edge_rows = t.add(P.Topic())
        d.field(T("dft_prof_edge_line"), *self.at(P.Select(pg.cmb_edge_line, P.WIDE_W)))
        self.sw_edge = P.Swatch(T("ov_color"))
        self.sw_edge.clicked.connect(self._edge_color)
        d.field(T("ov_color"), self.sw_edge)
        self.add_switch(d, T("dft_prof_edge_arrow"), pg.cb_edge_arrow)
        d.add(NameEdit(T("pf_edge_text"), self._edge_label, lambda _k, text: pg._edge_set(self._pick["edges"], "label", text or "")))
        t.head(T("pf_edge_new"))
        a, b = self.at(P.Select(pg.cmb_edge_a, P.WIDE_W)), self.at(P.Select(pg.cmb_edge_b, P.WIDE_W))
        t.field(T("dft_prof_edge_from"), *a)
        t.field(T("dft_prof_edge_to"), *b)
        b = P.TextButton(T("dft_prof_edge_add"), "add", soft=True)
        b.clicked.connect(self._edge_add)
        t.line(b)
        t.add(P.Note(lambda: T("pf_edge_hint")))
        self.b_edges = P.TextButton(T("dft_prof_edge_reset"), "reset", tip=T("dft_prof_edge_reset_tip"))
        self.b_edges.clicked.connect(pg.reset_edges)
        self.row_edges = t.line(self.b_edges)
        self._barrier_topic()
        self._import_topic()

    def _barrier_topic(self):
        pg = self.pages
        t = self.topic("barriers", T("pf_barriers"))
        self._add_dock("barriers", "to_up", T("pf_barriers"))
        self.bar_head = self._picker(t, "barriers", self._bar_items, pg.remove_barrier, T("pf_barrier_off"))
        d = self.bar_rows = t.add(P.Topic())
        self.bar_a, self.bar_b, self.bar_sym = (P.Select(None, P.WIDE_W) for _ in "abc")
        self.bar_a.picked.connect(lambda u: pg.set_barrier(self._pick["barriers"], "a", u))
        self.bar_b.picked.connect(lambda u: pg.set_barrier(self._pick["barriers"], "b", u))
        self.bar_sym.picked.connect(lambda s: pg.set_barrier(self._pick["barriers"], "sym", s))
        d.field(T("dft_prof_edge_from"), self.bar_a)
        d.field(T("dft_prof_edge_to"), self.bar_b)
        d.field(T("pf_barrier_sym"), self.bar_sym, tip=T("pf_barrier_sym_tip"))
        self.sw_both, self.sw_bar = P.Toggle(None, T("pf_barrier_both")), P.Swatch(T("ov_color"))
        self.sw_both.toggled.connect(lambda on: pg.set_barrier(self._pick["barriers"], "both", True if on else None))
        d.field(T("pf_barrier_both"), self.sw_both)
        self.sw_bar.clicked.connect(self._bar_color)
        d.field(T("ov_color"), self.sw_bar)
        self.bar_x = P.Number(decimals=2, lo=-1000, hi=1000, step=0.05, width=P.WIDE_W, tip=T("pf_barrier_x_tip"))
        self.bar_x.edited.connect(lambda v: pg.set_barrier(self._pick["barriers"], "x", round(float(v), 2)))
        d.field(T("pf_barrier_x"), self.bar_x, tip=T("pf_barrier_x_tip"))
        b = P.TextButton(T("pan_auto"), "reset", tip=T("pf_barrier_x_tip"))
        b.clicked.connect(lambda: pg.set_barrier(self._pick["barriers"], "x", None))
        self.row_bar_auto = d.line(b)
        t.add(P.Note(lambda: "" if self.prof.get("barriers") else T("pf_barrier_none")))
        b = P.TextButton(T("pf_barrier_add"), "add", soft=True)
        b.clicked.connect(self._bar_add)
        t.line(b)

    def _levels(self):
        return [(PG.label_plain(r["label"]), r["uid"]) for r in self.pages.levels_spec()[0]] if self.mode == "levels" else []

    def _bar_items(self):
        names = {u: n for n, u in self._levels()}
        return [f"{names.get(b['a'], '?')} → {names.get(b['b'], '?')}" for b in (self.prof.get("barriers") or []) if names]

    def _bar(self):
        bs, i = self.prof.get("barriers") or [], self._pick["barriers"]
        return bs[i] if 0 <= i < len(bs) else None

    def _bar_add(self):
        """Neuer Pfeil: vom gewählten bzw. ersten zum nächsten Paar ohne Pfeil; von und nach wählt der Nutzer."""
        us, have = [u for _n, u in self._levels()], {(b["a"], b["b"]) for b in self.prof.get("barriers") or []}
        pairs = [(a, b) for i, a in enumerate(us) for b in us[i + 1:i + 2] if (a, b) not in have] or \
            [(a, b) for a in us for b in us if a != b and (a, b) not in have]
        if pairs:
            self._pick["barriers"] = len(self.prof.get("barriers") or [])
            self.pages.add_barrier(*pairs[0])

    def _bar_color(self):
        c = TABS.QColorDialog.getColor(P.QColor(self.sw_bar.color), self)
        if c.isValid():
            self.pages.set_barrier(self._pick["barriers"], "color", c.name())

    def _sp_row(self, _i):
        name, of, off = P.label("", "text"), P.label("", "text2"), P.IconButton("trash", T("pf_sp_off"), danger=True)
        w = P.row(name, None, of, off)
        w.name, w.of, w.path = name, of, None
        off.clicked.connect(lambda: self.pages.remove_sp(w.path))
        return w

    def _picker(self, t, key, items, remove, tip):
        """Auswahl über den Feldern eines Themas („A → B“) mit Papierkorb. items() -> [Text]"""
        sel, off = P.Select(None, WIDE - 38), P.IconButton("trash", tip, danger=True)

        def pick(i):
            self._pick[key] = i
            self.sync_soon()
            self.place_mark()
        sel.picked.connect(pick)
        off.clicked.connect(lambda: remove(self._pick[key]))
        w = t.add(P.row(sel, off))
        w.sel, w.items, w.key = sel, items, key
        return w

    def _sync_picker(self, w):
        names = w.items()
        self._pick[w.key] = i = min(max(0, self._pick[w.key]), len(names) - 1)
        w.sel.set_items([(n, k) for k, n in enumerate(names)])
        w.sel.show_data(i)
        w.setVisible(bool(names))
        return i

    def _edge_items(self):
        names = {r["uid"]: PG.label_plain(r["label"]) for r in self.pages.levels_spec()[0]} if self.mode == "levels" else {}
        return [f"{names.get(e['a'], '?')} → {names.get(e['b'], '?')}" for e in (self.pages.edges() if names else [])]

    def _edge(self):
        es = self.pages.edges() if self.mode == "levels" else []
        i = self._pick["edges"]
        return es[i] if 0 <= i < len(es) else None

    def _edge_label(self):
        e = self._edge()
        return _row("edge", e.get("label"), "") if e is not None else None

    def _edge_do(self, fn):
        self.pages.tbl_edges.selectRow(self._pick["edges"])
        fn()

    def _edge_add(self):
        n = len(self._edge_items())
        self.pages.add_edge(self.pages.cmb_edge_a.currentData(), self.pages.cmb_edge_b.currentData())
        if len(self._edge_items()) > n:
            self._pick["edges"] = n
        self.sync_soon()

    def _edge_color(self):
        c = TABS.QColorDialog.getColor(P.QColor(self.sw_edge.color), self)
        if c.isValid():
            self.pages._edge_set(self._pick["edges"], "color", c.name())

    # -- Aussehen -------------------------------------------------------------------------------------------------------------
    def look_axis(self, k, topic):
        if k == "y":                                          # ohne Rahmen steht der Titel neben dem Pfeil: Feld des Stils
            ed = self.pages.ed_axis_title
            self.row_axis_title = topic.below(T("dft_prof_axis_title"), *self.at(P.Line.of(ed, WIDE)), tip=ed.toolTip())

    def build_look(self):
        pg = self.pages
        t = self.topic("style", T("pf_style"))
        self._add_dock("style", "brush", T("pf_style"))
        t.field(T("dft_prof_preset"), *self.at(P.Select(pg.cmb_preset, P.WIDE_W)), tip=T("dft_prof_preset_tip"))
        self.add_switch(t, T("rp_show_diagram_frame"), pg.cb_frame)
        self.st_rows = [self.add_switch(t, T("dft_prof_scaled"), pg.cb_scaled)]
        t.field(T("rp_connector_style"), *self.at(P.Select(pg.cmb_connector, P.WIDE_W)))
        lv = t.add(P.Topic())
        self.st_rows.append(lv)
        lv.head(T("dft_prof_card_labels"))
        lv.field(T("dft_prof_label_pos"), *self.at(P.Select(pg.cmb_label_pos, P.WIDE_W)))
        lv.field(T("dft_prof_label_font"), *self.at(P.Select(pg.cmb_label_font, P.WIDE_W)))
        self.add_switch(lv, T("dft_prof_signed"), pg.cb_signed)
        self.num(t, T("pf_font_size"), pg.style_spins["font_size"])
        self.row_path_colors = self.add_switch(t, T("dft_prof_path_colors"), pg.cb_path_colors)
        self.path_rows = t.add(P.RowList(self._path_row))
        self.n_struct = P.Number(decimals=0, lo=4, hi=60, step=1, width=P.WIDE_W, tip=T("pf_struct_w_tip"))
        self.n_struct.edited.connect(lambda v: (self.prof.update(struct_w=float(v)), self.pages.changed()))
        self.row_struct = t.field(T("pf_struct_w"), self.n_struct, tip=T("pf_struct_w_tip"))
        x = self.extra(t, "style")
        self.num(x, T("dft_prof_w_level"), pg.style_spins["line_width"])
        self.st_rows += [self.num(x, T("dft_prof_w_connector"), pg.style_spins["connector_width"]),
                         self.num(x, T("dft_prof_level_width"), pg.sp_level_width)]

        t = self.topic("sections", T("dft_prof_card_sections"))
        self.sec_head = self._picker(t, "sections", self._sec_items, self._sec_drop, T("pf_section_off"))
        d = self.sec_rows = t.add(P.Topic())
        d.field(T("dft_prof_section_text"), P.Line.on(lambda: (self._sec() or {}).get("text", ""), lambda v: self._sec_put("text", v.strip()), P.WIDE_W))
        self.sec_a, self.sec_b = (P.Number(decimals=2, step=0.05, width=82, tip=T("dft_prof_sections_tip"), trim=True) for _ in "ab")
        self.sec_a.edited.connect(lambda v: self._sec_put("a", v))
        self.sec_b.edited.connect(lambda v: self._sec_put("b", v))
        d.field(T("pan_range"), self.sec_a, "–", self.sec_b, tip=T("dft_prof_sections_tip"))
        self.sw_sec = P.Swatch(T("ov_color"))
        self.sw_sec.clicked.connect(self._sec_color)
        d.field(T("ov_color"), self.sw_sec)
        t.add(P.Note(lambda: "" if self._sec_items() else T("pf_sections_none")))
        b = P.TextButton(T("pf_section_add"), "add", soft=True, tip=T("dft_prof_sections_tip"))
        b.clicked.connect(self._sec_add)
        t.line(b)

        t = self.topic("si", T("pf_si"))
        self._add_dock("si", "letter", T("pf_si"))
        self.si_boxes = {}
        for key in PARTS.SI_KEYS:
            sw = self.si_boxes[key] = P.Toggle(None, T("pf_si_" + key))
            sw.toggled.connect(lambda on, key=key: self._si_set(key, on))
            t.field(T("pf_si_" + key), sw)
        t.add(P.Note(lambda: T("pf_si_note" if self.main.__dict__.get("workspace") is None or self.main.workspace.composition is None
                               else "pf_si_note_canvas")))

        t = self.topic("composite", T("cmp_card"))
        t.add(self.mol.composite.body)                        # Karte des Rechenteils, gilt für die gewählte Stufe

    def _si_set(self, key, on):
        self.prof.setdefault("si", {})[key] = bool(on)
        self.main.push_undo()

    def _path_row(self, i):
        name, sw = P.label("", "text"), P.Swatch(T("ov_color"))
        w = P.row(name, None, sw)
        w.name, w.sw, w.path = name, sw, ""

        def ask():
            c = TABS.QColorDialog.getColor(P.QColor(sw.color), self)
            if c.isValid():
                self.prof["colors"][w.path] = c.name()
                self.pages.changed()
        sw.clicked.connect(ask)
        return w

    def _sec_items(self):
        return [PG.label_plain(s.get("text") or "") or f"{s['a']:g} – {s['b']:g}" for s in self.prof.get("sections") or []] \
            if self.mode == "levels" else []

    def _sec(self):
        s, i = self.prof.get("sections") or [], self._pick["sections"]
        return s[i] if 0 <= i < len(s) else None

    def _sec_put(self, key, v):
        if self._sec() is not None:
            self.pages.section_set(self._pick["sections"], key, v if key == "text" else round(float(v), 2))

    def _sec_add(self):
        self._pick["sections"] = len(self.prof.get("sections") or [])
        self.pages.section_add()

    def _sec_drop(self, i):
        self.pages.tbl_sections.selectRow(i)
        self.pages.section_remove()

    def _sec_color(self):
        c = TABS.QColorDialog.getColor(P.QColor(self.sw_sec.color), self)
        if c.isValid():
            self.pages.section_set(self._pick["sections"], "color", c.name())

    def _size_topic(self):
        t = self.topic("size", T("size"))
        self.num(t, T("pan_width"), self.pages.profile_width)
        self.num(t, T("pan_height"), self.pages.profile_height)

    # -- Achsen: Stufen haben keine Zahlen an x, ohne Rahmen gibt es auch an y keine -----------------------------------------
    def can_range(self, k):
        return not (k == "y" and self.mode == "levels" and self.schematic())

    def _sync_axis(self, k):
        super()._sync_axis(k)
        t, levels = self.axis_topics["xy".index(k)], self.mode == "levels"
        plain = levels and (k == "x" or self.schematic() or not self.pages.style_of("levels", dict(frame=True))[0])
        for w in (t.ticks, t.nums, t.whole):
            w.setVisible(w.isVisibleTo(t) and not plain)
        if k == "y":
            lay = self.prof.get("layout") or {}
            self.row_axis_title.setVisible(levels and (not lay.get("frame", True) or bool(lay.get("axis_title"))))

    # -- Klick ins Bild ----------------------------------------------------------------------------------------------------------
    def figure_clicked(self, ev):
        """Stufe, Verbinder, Beschriftung, Abschnitt oder Achse: die Karte zeigt, was sie einstellt."""
        if self.mode != "levels":
            return super().figure_clicked(ev)
        key = next((k for k, a in self.F.ann_items.items() if a.get_visible() and a.contains(ev)[0]), None)
        if key is not None and self.open_key(key):
            return
        a = self.dragger._axes_at(ev) if self.dragger is not None else None
        key = next((k for k, x in self.F.axes_items.items() if x is a), None) if a is not None else None
        if key is not None and self.open_key(key):
            return
        r = self.linker.row_at(ev, 8) if self.linker is not None else None
        if r is not None:
            return self.pick_uid(r["uid"])
        bar = self.barrier_at(ev)
        if bar is not None:
            return self.pick_barrier(bar)
        e = self.edge_at(ev)
        if e is not None:
            return self.pick_edge(*e)
        sec = self.section_at(ev)
        if sec is not None:
            self._pick["sections"] = sec
            self.sync_soon()
            return self.open_row("sections")
        super().figure_clicked(ev)

    def open_key(self, key):
        """Karte zu einer Beschriftung oder einem Bild des Diagramms. -> gefunden?"""
        kind, _, rest = key.partition("_")
        if kind in ("energy", "label"):
            self.pick_uid(rest)
            if self.pview["sel"] == rest and kind == "label":
                self.ed_label.ed.setFocus()
            return True
        if kind == "edge":
            self.pick_edge(*rest.split("_"))
            return True
        if kind == "barrier":
            return self.pick_barrier(rest)
        if key.startswith("image_profile_"):
            self.pick_uid(key[len("image_profile_"):])
            self.card.show_widget(self.b_draw)
            return True
        if key.startswith("image_annotation_"):
            a = next((a for a in self.prof.get("annotations", []) if a["uid"] == key[len("image_annotation_"):]), None)
            if a is not None and "species" in a["anchor"]:
                self.pick_uid(a["anchor"]["species"])
                self.card.show_widget(self.b_view)
                return True
        return False

    def pick_barrier(self, bid):
        i = next((i for i, b in enumerate(self.prof.get("barriers") or []) if b["id"] == bid), None)
        if i is None:
            return False
        self._pick["barriers"] = i
        self.sync_panel()
        self.open_row("barriers")
        return True

    def barrier_at(self, ev, tol=6):
        """Kennung des Pfeils unter der Maus."""
        to_px = self.F.ax.transData.transform
        for it, x, y0, y1, _h, _s in self.F.barrier_lines:
            (px, a), (_x, b) = to_px((x, y0)), to_px((x, y1))
            if abs(ev.x - px) <= tol and min(a, b) - 3 <= ev.y <= max(a, b) + 3:
                return it["b"]["id"]
        return None

    def open_element(self, key):
        if not self.open_key(key):
            super().open_element(key)

    def pick_edge(self, a, b):
        i = next((i for i, e in enumerate(self.pages.edges()) if (e["a"], e["b"]) == (a, b)), None)
        if i is not None:
            self._pick["edges"] = i
            self.sync_panel()
            self.open_row("edges")

    def edge_at(self, ev, tol=6):
        """(a, b) des Verbinders unter der Maus: nächster Abstand zur gezeichneten Linie."""
        import numpy as np
        best, hit, to_px = tol, None, self.F.ax.transData.transform
        for c in self.F.curves:
            if c.get("edge") is None:
                continue
            p = to_px(np.column_stack([np.asarray(c["x"], float), np.asarray(c["y"], float)])) - (ev.x, ev.y)
            a, d = p[:-1], np.diff(p, axis=0)
            f = np.clip(-(a * d).sum(1) / np.maximum((d * d).sum(1), 1e-9), 0, 1)[:, None]
            m = float(np.hypot(*(a + f * d).T).min()) if len(d) else 1e9
            if m < best:
                best, hit = m, c["edge"]
        return hit

    def section_at(self, ev):
        x, y = self.F.ax.transAxes.inverted().transform((ev.x, ev.y))
        xd = self.F.ax.transData.inverted().transform((ev.x, ev.y))[0]
        return next((i for i, s in enumerate(self.prof.get("sections") or []) if s["a"] <= xd <= s["b"] and .0 <= y <= .095), None)

    def _mark_box(self):
        """Rahmen um Stufe (mit Wert und Name) oder Verbinder, solange ihre Karte offen ist."""
        F, rend, open_ = self.F, self.canvas.get_renderer(), self.pview["open"]
        if self.mode != "levels" or open_ not in ("item", "edges", "sections", "barriers"):
            return super()._mark_box()
        to_px = F.ax.transData.transform
        if open_ == "item":
            r = next((r for r in F.profile_rows if r["uid"] == self.pview["sel"]), None)
            if r is None:
                return None
            pts = to_px([(r["x"] - r["width"] / 2, r["plot_y"]), (r["x"] + r["width"] / 2, r["plot_y"])])
            own = [F.ann_items[k].get_window_extent(rend) for k in ("energy_" + r["uid"], "label_" + r["uid"]) if k in F.ann_items]
            return Bbox.union([Bbox(pts)] + own)
        if open_ == "edges":
            e = self._edge()
            cs = [c for c in F.curves if e is not None and c.get("edge") == (e["a"], e["b"])]
            return Bbox.union([Bbox([p.min(0), p.max(0)]) for p in (to_px(list(zip(c["x"], c["y"]))) for c in cs)]) if cs else None
        if open_ == "barriers":
            b = self._bar()
            got = next((v for v in F.barrier_lines if b is not None and v[0]["b"]["id"] == b["id"]), None)
            if got is None:
                return None
            box = Bbox(to_px([(got[1], min(got[2:4])), (got[1], max(got[2:4]))])).padded(3)
            text = F.ann_items.get("barrier_" + b["id"])
            return Bbox.union([box] + ([text.get_window_extent(rend)] if text is not None else []))
        s = self._sec()
        if s is None:
            return None
        x0, x1 = to_px([(s["a"], 0), (s["b"], 0)])[:, 0]
        y = F.ax.transAxes.transform([(0, 0), (0, .09)])[:, 1]
        return Bbox([(x0, y[0]), (x1, y[1])])

    # -- Lage von Hand (Tastatur, Zahlenfelder) ------------------------------------------------------------------------------------
    def layout_here(self):
        """Elemente mit eigener Lage."""
        out = {}
        for uid, n in ((self.prof.get("layout") or {}).get("nodes") or {}).items():
            out.update({f"{k}_{uid}": 1 for k in ("energy", "label") if k + "_dx" in n or k + "_dy" in n})
        out.update({f"barrier_{b['id']}": 1 for b in self.prof.get("barriers") or [] if "label_dx" in b or "label_dy" in b})
        out.update({f"image_profile_{u}": 1 for u, d in self.prof["species"].items() if d.get("structure_offset")})
        out.update({f"edge_{e['a']}_{e['b']}": 1 for e in self.prof.get("edges") or [] if "label_dx" in e or "label_dy" in e})
        return out

    def drop_place(self, key):
        self.pages.reset_label(key)

    # -- Abgleich ------------------------------------------------------------------------------------------------------------------
    def kpis(self):
        return []

    def notes_show(self, error=None):
        super().notes_show(error)
        self.sync_soon()

    def _more_menu(self):
        """Dazu die freie Zeichenfläche: ein Bild daneben, auf dem man zum Diagramm alles zeichnen kann."""
        import elucida
        m, ws = super()._more_menu(), self.main.__dict__.get("workspace")
        if ws is not None and elucida.drawing_enabled() and self._page == "":
            m.addSeparator()
            m.addAction(STYLE.icon("edit"), T("pf_canvas_make"), ws.make_canvas).setToolTip(T("pf_canvas_tip"))
            if ws.composition is not None:
                m.addAction(STYLE.icon("trash"), T("pf_canvas_off"), ws.drop_canvas).setToolTip(T("pf_canvas_off_tip"))
        return m

    def _more_topics(self):
        return [k for k in super()._more_topics() if not (k == "sections" and self.mode != "levels")]

    def topic_has(self, key):
        if not (self.pages.profile_entries() or self.prof["irc"]):
            return key == "import"                            # noch leer: nichts einzustellen
        return self.mode == "levels" if key in ("edges", "barriers", "sections", "composite") else super().topic_has(key)

    def sync_topics(self):
        super().sync_topics()
        pg, levels = self.pages, self.mode == "levels"
        uid, d = self.chosen()
        self.part_level.setVisible(levels)
        self.part_irc.setVisible(not levels)
        self.b_remove.setText(T(self.REMOVE if levels else "rp_remove_irc_curve"))
        self.b_remove.updateGeometry()
        if uid is not None:
            self.topics["item"].title = self.chips.sig[self.items_current]["title"]
        if uid is not None and levels:
            parts = self._sum_parts()
            for w, (u, n) in zip(self.part_rows.set_count(len(parts), [uid + u for u, _n in parts]), parts):
                w.uid = u
                w.name.setText(html.escape(P.elided(pg.calc_name(u), 26)))
                w.setToolTip(pg.calc_tip(u))
                w.off.setVisible(u != uid)
                if not w.n.hasFocus():
                    w.n.set_value(n, True)
            ms = self._members()
            more = len(ms) > 1
            self.conf_box.setVisible(more)
            boltz = d.get("conf_mode") == "boltzmann"
            self.seg_conf.set_current(int(boltz), tell=False)
            for w, m in zip(self.conf_rows.set_count(len(ms) if more else 0, [uid + m["uid"] for m in ms]), ms):
                w.uid = m["uid"]
                w.name.setText(html.escape(P.elided(m["name"], 22)))
                w.setToolTip(pg.calc_tip(m["uid"]))
                w.share.setText("" if m["share"] is None else "< 1 %" if m["share"] < .005 else f"{100 * m['share']:.0f} %")
                w.g.setVisible(boltz)
                w.off.setVisible(m["uid"] != uid)
                if not w.g.hasFocus():
                    w.g.set_value(m["g"], m["g"] != 1)
            has = bool(d.get("structure"))
            self.b_draw.setText(T("pf_struct_edit" if has else "pf_struct_draw"))
            self.b_draw.updateGeometry()
            self.b_struct_off.setVisible(has)
            name, _text, path = self._hint()
            self.row_take.setVisible(bool(path))
            self.b_take.setText(T("pf_struct_from", name=name))
            self.b_take.updateGeometry()
            vs = self._views()
            for w, a in zip(self.view_rows.set_count(len(vs), [a["uid"] for a in vs]), vs):
                w.uid = a["uid"]
                w.name.setText(html.escape(P.elided(T("pf_view") + ": " + a.get("label", ""), 34)))
            mr = pg._level_mr_calc(uid) is not None
            self.row_mr.setVisible(mr)
            self.row_root.setVisible(mr)
            self._quiet(self.sw_vis, d["on"])
            if not self.n_step.hasFocus():
                self.n_step.set_value(int(d["step"]), True)
            self.sw_color.color = self.chips.sig[self.items_current]["color"]
            self.sw_color.update()
            self.row_y.setVisible(self.schematic())
            self.row_break.setVisible(self.schematic())
            self.row_auto.setVisible(pg.btn_level_auto.isEnabled())

        self.row_mode.setVisible(bool(self.prof["irc"]) or not levels)
        self.en_levels.setVisible(levels)
        self.en_irc.setVisible(not levels)
        plain = levels and not self.prof.get("composite")
        self.en_sp.setVisible(plain)
        self.row_comp.setVisible(levels)
        fits = pg.sp_owners() if plain else {}
        for w, p in zip(self.sp_rows.set_count(len(self.prof["sp"]) if plain else 0, self.prof["sp"]), self.prof["sp"]):
            w.path = p
            w.name.setText(html.escape(P.elided(Path(p).name, 24)))
            w.of.setText(PG.label_html(fits[p]) if fits.get(p) else T("pf_sp_free"))
            w.setToolTip(Path(p).name + ("" if fits.get(p) else "\n" + T("pf_sp_free_tip")))

        i = self._sync_picker(self.edge_head)
        self.edge_rows.setVisible(i >= 0)
        if i >= 0:
            if pg.tbl_edges.currentRow() != i:
                pg.tbl_edges.selectRow(i)
            e = self._edge() or {}
            now = next((c["color"] for c in getattr(self.F, "curves", ()) if c.get("edge") == (e.get("a"), e.get("b"))), "#000000")
            self.sw_edge.color = e.get("color") or now        # ohne eigene die Farbe des Pfads, wie im Bild
            self.sw_edge.update()
        self.row_edges.setVisible(self.prof.get("edges") is not None)

        i = self._sync_picker(self.bar_head)
        self.bar_rows.setVisible(i >= 0)
        if i >= 0:
            b, lv = self._bar(), self._levels()
            for w, k in ((self.bar_a, "a"), (self.bar_b, "b")):
                w.set_items(lv)
                w.show_data(b[k])
            k = PG.KINDS[self.prof["y"]][0]
            self.bar_sym.set_items([(f"{k}‡", "act"), (f"Δ{k}‡", "ddact"), (k, "diff"), (f"Δ{k}", "ddiff"), (T("pf_barrier_num"), "none")])
            self.bar_sym.show_data(b.get("sym", "act"))
            self._quiet(self.sw_both, bool(b.get("both")))
            self.sw_bar.color = b.get("color") or "#000000"
            self.sw_bar.update()
            got = next((v for v in getattr(self.F, "barrier_lines", ()) if v[0]["b"]["id"] == b["id"]), None) if self.F is not None else None
            if got is not None and not self.bar_x.hasFocus():
                self.bar_x.set_value(got[1], "x" in b)
            self.row_bar_auto.setVisible("x" in b)

        i = self._sync_picker(self.sec_head)
        self.sec_rows.setVisible(i >= 0)
        if i >= 0:
            s = self._sec()
            for w, k in ((self.sec_a, "a"), (self.sec_b, "b")):
                if not w.hasFocus():
                    w.set_value(s[k], True)
            self.sw_sec.color = s.get("color") or "#000000"
            self.sw_sec.update()

        for w in self.st_rows:
            w.setVisible(levels)
        self.row_struct.setVisible(levels and bool(self.prof.get("struct_w")) and any(s.get("structure") for s in self.prof["species"].values()))
        if not self.n_struct.hasFocus():
            self.n_struct.set_value(self.prof.get("struct_w") or PARTS.STRUCT_W, True)
        for key, sw in self.si_boxes.items():
            self._quiet(sw, PARTS.si_on(pg, key))
        paths = pg.levels_spec()[1] if levels else []
        many = len(paths) > 1
        self.row_path_colors.setVisible(many)
        for w, (k, p) in zip(self.path_rows.set_count(len(paths) if many else 0, paths), enumerate(paths)):
            w.path = p
            w.name.setText(T("pf_path", p=p))
            w.sw.color = pg.path_color(p, k)
            w.sw.update()

        cs = self.candidates
        for w, (name, e) in zip(self.import_rows.set_count(len(cs), [c[1]["uid"] for c in cs]), [(c[0], c[1]) for c in cs]):
            w.name.setText(html.escape(P.elided(e.get("name") or Path(e["file"]).stem, 24)))
            w.src.setText(html.escape(P.elided(name, 14)))
            w.setToolTip(f"{name}: {Path(e['file']).name}")
