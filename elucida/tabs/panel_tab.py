"""Neue Oberfläche für Tabs mit einer Abbildung (Entwurf 4 „Ohne Leiste“, Muster: `tabs/cv_panel.py`): oben die Messungen
als Chips, darunter die Abbildung auf einer großen Fläche, unten eine Leiste mit Themen, rechts die Karte mit dem
gewählten Thema (Bausteine in `app/panel.py`).

`PanelTab` kommt **vor** die Tab-Klasse (`class CVPanelTab(PanelTab, CVTab)`). Der Tab baut seine bisherige Spalte wie
gewohnt; sie bleibt verborgen und trägt weiter den Zustand. Achsen, Texte, Schrift, Größe, Zurücksetzen und Vorlagen sind
für alle Tabs gleich, der Tab ergänzt nur, was es bei ihm gibt.

Ergebnisseiten mit eigenen Themen (Abklingkurve, NTO, Pulverdiffraktogramm …): `own_pages` nennt sie, `TOPIC_PAGES` sagt, auf
welchen Seiten ein Thema gilt ("" = Abbildung, "rest" = Seiten ohne eigene Themen; ohne Eintrag beide, `LOOK` nur die
Abbildung). Leiste und Karte zeigen nur, was zur gezeigten Seite gehört, das offene Thema merkt sich jede Seite. Was auch in
`MORE` steht, liegt auf der Abbildung unter „⋯“ und hat seinen Knopf erst auf seiner Seite. `topic_has` verbirgt, wozu es
keine Daten gibt. Hat eine Seite eine eigene Abbildung, stellt `PageFigure` ihre Achsen und Texte mit denselben Themen."""
from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QColorDialog, QHBoxLayout, QMenu, QVBoxLayout, QWidget
from shiboken6 import isValid

from elucida.app import panel as P
from elucida.app import panel_pages as PP
from elucida.app import places as PLACES
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import figtexts as FT
from elucida.core import uvvis as core
from elucida.tabs import base as TABS
from elucida.tabs import curve_panel as CP
from elucida.tabs import panel_move as PM


class TitleEdit(QWidget):
    """Text eines festen Bildtexts (Achsentitel) zum Schreiben wie im Bild: Feld mit dem gezeigten Text samt Format,
    darunter fett, kursiv, tief, hoch, Sonderzeichen und „Automatisch“. row() -> Zeile aus `F.text_rows` oder None."""

    def __init__(self, row, store):
        from elucida.tabs import synthesis as SYN
        super().__init__()
        self.row, self.store, self._src, self._loaded = row, store, None, None
        self._html, self._qt = SYN.doc_html, SYN.simple_to_qt
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(P.ROW_GAP)
        v.addWidget(P.Head(T("pan_title"), 11, 2))
        self.ed = TABS._label_edit(self.commit)
        self.ed.setAccessibleName(T("pan_title"))
        STYLE.grow(self.ed, self.ed.fontMetrics().lineSpacing() + 20)
        self.ed.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(self.ed)
        h = QHBoxLayout()
        h.setSpacing(6)
        self.buttons = SYN.format_buttons(self.ed) + [SYN.symbol_button(self.ed)]
        for b in self.buttons:
            b.setFixedSize(34, 28)
            b.setStyleSheet("QPushButton { padding: 0; min-height: 26px; max-height: 26px; }")
            h.addWidget(b)
        h.addStretch(1)
        self.b_auto = P.TextButton(T("pan_auto"), "reset", tip=T("pan_title_auto"))
        self.b_auto.clicked.connect(self.reset)
        h.addWidget(self.b_auto)
        v.addLayout(h)
        self._live = QTimer(self, singleShot=True, interval=TABS.LabelCard.LIVE_MS)
        self._live.timeout.connect(self.commit)
        self.ed.textChanged.connect(self._live.start)

    def value(self):
        return FT.from_html(self._html(self.ed), exact=True).replace("\n", " ").strip()

    def pull(self, *_):
        r = self.row()
        self.setEnabled(r is not None)
        self.b_auto.setVisible(bool(r and r["text"]))
        src = r.get("src") if r else None
        if src == self._src or (self.ed.hasFocus() and self.value() != self._loaded):
            return
        self._src = src
        h = FT.to_html(src, sym=True) if src else ""
        self.ed.blockSignals(True)
        self.ed.setReadOnly(h is None)                        # Formelquelltext (\\frac …): nur in „Texte“ änderbar
        self.ed.setHtml(self._qt(h)) if h is not None else self.ed.setPlainText(r["text"] or r["auto"])
        self.ed.blockSignals(False)
        self._loaded = self.value()

    def commit(self):
        self._live.stop()
        r, val = self.row(), self.value()
        if r is None or val == self._loaded or self.ed.isReadOnly():
            return
        auto = FT.from_html(FT.to_html(r.get("auto_src") or "", sym=True) or "", exact=True)
        text = None if val in ("", auto, r["auto"]) else val
        if text is not None and not core.label_text_ok(text):
            return
        self._loaded = val
        if not val:
            self._src = None                                  # geleert: der automatische Text kommt zurück ins Feld
        if text != r["text"]:
            self.store(r["key"], text)

    def reset(self):
        r = self.row()
        self._live.stop()
        self._src = self._loaded = None
        if r is not None:
            self.ed.clearFocus()
            self.store(r["key"], None)


class PageFigure:
    """Eigene Abbildung einer Ergebnisseite für „Achsen“, „Texte“ und Klicks ins Bild. texts: `TABS.PageTexts` der Seite,
    fig() -> Figure, axes() -> (Achse für x, Achse für y) oder None, view: Schlüssel in `st["axes"]`, roles: Rollen der
    Achsentitel in `core.figtexts`, ticks: Achsen mit wählbaren Teilstrichen. Die Seite wendet die Vorgaben beim Zeichnen
    mit `FigureTab.axes_to` an."""

    def __init__(self, canvas, fig, texts, axes=None, view="", roles=None, ticks="xy"):
        self.canvas, self.fig, self.texts, self.view, self.ticks = canvas, fig, texts, view, ticks
        self.axes, self.roles = axes or (lambda: None), roles or {}

    def axis(self, k):
        a = self.axes()
        return None if a is None else a["xy".index(k)]

    def row(self, k):
        return next((r for r in self.texts.card.rows if k in self.roles and r.get("role") == self.roles[k]), None)


class PanelTab:
    """Mischklasse: baut nach dem Tab die neue Oberfläche und hält sie mit dem Zustand gleich."""

    LOOK = ("axes", "curves", "texts", "font", "size")       # Themen, die nur die Abbildung betreffen
    CLICK_PX = 3                                             # weniger bewegt = Klick, mehr = Ziehen
    ADD_FILES = "pan_add"
    REMOVE = "pan_remove_short"                              # Text von „… entfernen“: nennt, was die Einträge sind
    MORE = ("size",)                                         # Themen unter „⋯“, der Tab stellt seine davor
    CAN_MOVE = True                                          # Reihenfolge der Chips wählbar?
    SKIP = ()                                                # was es hier nicht gibt: axes, texts, font, size
    OPEN = "axes"                                            # Thema, das beim ersten Mal offen ist
    RAW_COLUMN = True                                        # die bisherige Spalte bleibt verborgen und ungestaltet (`FigureTab`)
    TOPIC_PAGES = {}                                         # Thema -> Seiten, auf denen es gilt (ohne Eintrag: `topic_pages`)
    mover = fig_stop = None                                  # Tastatur in der Abbildung (`panel_move`), entsteht mit dem Rahmen

    def __init__(self, main, state):
        super().__init__(main, state)
        STYLE.tidy(self._split.widget(1))                    # Karte und Leiste ordnen sich selbst
        self.setProperty("tidied", True)
        self.prepare()
        self.topics, self._places, self._topic, self._el, self._page, self.page_figs = {}, [], None, None, "", {}
        self._mirrors, self._parts, self._fills, self._styled = {}, [], {}, set()
        self.btn_next.hide()
        if getattr(self, "empty_guide", None) is not None:
            self.empty_guide.refill(panel=True)
        left, bar, scroll, left_col = self._left_parts
        self.card = P.Card(T("pan_close"))
        self.card.closed.connect(lambda: self.show_topic(None))
        self._add_tail()
        self.dock = PP.PageDock()
        self.dock.picked.connect(self._dock_picked)
        self._build_stage()
        self.build_item(self.topic("item", ""))
        self.build_eval()
        if self.dock.buttons and not {"axes", "texts", "font"} <= set(self.SKIP):
            self.dock.add_line()
        if "axes" not in self.SKIP:
            self._axes_topic()
            self._add_dock("axes", "axes", T("pan_axes"))
        self.build_look()
        if "curves" not in self.topics and "curves" not in self.SKIP and self.tf_card is not None:
            self._curves_topic()
        self.build_pages()
        if "texts" not in self.SKIP:
            self._texts_topic()
            self._add_dock("texts", "letter", T("pan_texts_short"))
        if "font" not in self.SKIP and self.tf_card is not None:
            self._font_topic()
            self._add_dock("font", "font", T("pan_font_short"))
        if "size" not in self.SKIP:
            self._size_topic()
        self.build_rest()
        STYLE.center_cells(self)                             # auch Tabellen, die in eine Karte umgezogen sind
        self.dock.add("more", "dots", T("pan_more")).icon_only = True
        self._build_frame()
        left_col.hide()
        for i in range(self._split.count()):
            self._split.handle(i).setEnabled(False)
            self._split.handle(i).setCursor(Qt.ArrowCursor)
        self._left_parts = (left, bar, self.card.scroll, left_col)
        self.steps.reveal = self.reveal                      # „zeige dieses Feld“ meint jetzt die Karte
        self.btn_export.setVisible(True)                     # genau diese Abbildung; der Tab „Export“ sammelt alle
        self.mark = P.RegionMark(self.host)
        self.mark.follow(self.canvas, self.place_mark)
        self.fig_stop, self.mover = PM.FigureStop(self), self.__dict__.get("mover") or PM.Mover(self)
        self._press, self.picker = None, CP.Picker(self)
        for name, fn in (("button_press_event", self._pressed), ("button_release_event", self._released),
                         ("draw_event", lambda _ev: self._canvas_drawn())):
            self.canvas.mpl_connect(name, fn)
        STYLE.sci_widgets(self.stage)
        self._sync_timer = QTimer(self, singleShot=True, interval=0)
        self._sync_timer.timeout.connect(self.sync_panel)
        if "axes" in self.topics:
            self.seg_axis.changed.connect(self._axis_picked)
        self.build_topic(self._stored(""), sync=False)       # das offene Thema steht gleich da
        self.right_tabs.currentChanged.connect(lambda *_: self._page_shown())
        self._enter("")                                      # der Neuaufbau beginnt immer auf der Abbildung
        self._first_show(self.pview["open"], fresh=False)    # gestaltet vor dem Abgleich: einer genügt
        self.sync_panel()
        self.show_topic(self.pview["open"], save=False)
        for w in (left_col, *(t for t in self.topics.values() if t is not self.card.topic)):
            STYLE.unpolished(w)

    # -- Rahmen: Chips und Ergebnisse oben, Fläche, Fußleiste -------------------------------------------------
    def _build_stage(self):
        """Fläche mit Seiten, Karte und Leiste, noch ohne Themen: jedes Umhängen gestaltet den ganzen Inhalt neu, eine gefüllte
        Karte kostete dabei ~1300 Stilwechsel."""
        from elucida.app import canvas_theme as CANVAS
        rv, rt = self._split.widget(1).layout(), self.right_tabs
        rv.removeWidget(rt)
        mid = QWidget()                                      # Fläche mit Rand zu den Fensterseiten
        QVBoxLayout(mid).setContentsMargins(14, 0, 14, 12)
        rv.insertWidget(0, mid, 1)
        self.stage = PP.PageStage(rt, self.card, self.dock, lambda: CANVAS._dark, mid)
        mid.layout().addWidget(self.stage)

    def _build_frame(self):
        rv, rt = self._split.widget(1).layout(), self.right_tabs
        top = QWidget()
        h = QHBoxLayout(top)
        h.setContentsMargins(14, 0, 14, 12)
        h.setSpacing(12)
        self.chips = P.Chips()
        self.chips.picked.connect(self.pick_item)
        self.chips.moved.connect(self.move_item)
        self.chips.menu.connect(self._chip_menu)
        for keys, d in (("Ctrl+Left", -1), ("Ctrl+Right", 1)):
            QShortcut(QKeySequence(keys), self.chips, context=Qt.WidgetWithChildrenShortcut).activated.connect(
                lambda d=d: self.nudge_item(d))
        self.btn_files = P.TextButton(T(self.ADD_FILES), "add", tip=T("pan_add_tip"))
        self.btn_files.clicked.connect(lambda: self.add_files())
        h.addWidget(self.chips)
        h.addWidget(self.btn_files)
        self.head_buttons(h)
        h.addStretch(1)
        self.kpi_box = P.Kpis()                              # statt der Kacheln in der (verborgenen) Reiterzeile
        self.kpi_box.link = hasattr(self, "kpi_clicked")     # Klick führt zur Seite mit der Zahl (DFT: Tabelle der Rechnungen)
        self.kpi_box.clicked.connect(lambda i: self.kpi_clicked(i))
        h.addWidget(self.kpi_box)
        self.btn_card = P.IconButton("dots", T("pan_card_open", t=""), role="accent")   # Karte zu und keine Leiste: der Weg zurück
        self.btn_card.clicked.connect(lambda: self.show_topic(self.lone))
        self.btn_card.hide()
        h.addWidget(self.btn_card)
        self.seg_page = P.Segment([T("tab_figure")])
        self.seg_page.changed.connect(lambda i: rt.setCurrentIndex(self._pages[i]))
        h.addWidget(self.seg_page)
        rv.insertWidget(0, top)
        rv.setContentsMargins(0, P.CARD_PAD - 4, 0, 0)
        rv.setSpacing(0)                                     # Fläche beginnt in jedem Tab gleich hoch
        self.stage.setContentsMargins(0, 0, 0, 0)
        rt.setCornerWidget(QWidget(), Qt.TopRightCorner)
        STYLE.hide_bar(rt)
        self._page_timer = QTimer(self, singleShot=True, interval=0)
        self._page_timer.timeout.connect(self._page_tick)
        rt.after_fit = self._pages_soon
        self.host.margin = 0                                 # die Fläche zeichnet `Stage`
        self.host.inset = (18, 18, 10, 6)
        self.host.layout().setContentsMargins(*self.host.inset)
        self.preview_stack.currentChanged.connect(lambda *_: self._sync_pages())
        rows = [r for t in self.topics.values() for r in P.rows_of(t)]   # nach dem Auge: Tabellen sind aus der alten Spalte umgezogen
        STYLE.focus_order(self, top, rt, self.card, *rows, self.card.tail, self.dock)
        self._sync_pages()

    def _pages_soon(self):
        """Erst nach dem Ereignis: die Reiterzeile passt sich auch beim Vergrößern, Zeigen und Abbauen ein; sofort würde das
        Umbauen der Fläche in halb gelöschte Layouts greifen (Absturz beim nächsten Zeichnen)."""
        if isValid(self._page_timer):
            self._page_timer.start()

    def _page_tick(self):
        """Ein ersetzter Tab wartet noch auf seine Löschung, sein Zustand gehört schon der nächsten Verbindung (ohne Vorgaben)."""
        if all(k in self.st for k in getattr(self, "DEFAULT_STATE", ())):
            self._sync_pages()

    def head_buttons(self, h):
        """Weitere Knöpfe neben „Dateien“."""

    def tell(self, *a, **kw):
        """Einblendung unten rechts, auch im Vergleich (dort hat der Gastgeber keine eigene)."""
        (getattr(self.main, "notify", None) or self.main.owner.notify)(*a, **kw)

    def _sync_pages(self):
        """Umschalter Abbildung | Ergebnisse | SI-Text nach den Reitern der rechten Seite."""
        rt = self.right_tabs
        cur = rt.currentIndex()
        self._pages = [i for i in range(rt.count()) if rt.isTabVisible(i) or i in rt.overflow]
        self.seg_page.set_items([rt.tabText(i) for i in self._pages], self._pages.index(cur) if cur in self._pages else 0,
                                [k for k, i in enumerate(self._pages) if rt.is_marked(rt.widget(i))])
        none = self.is_empty()
        if none and rt.currentWidget() is not self.preview_stack and self.preview_stack.currentWidget() is not self.host:
            return rt.setCurrentWidget(self.preview_stack)    # letzte Datei weg: Anleitung statt leerer Ergebnisseite
        self.seg_page.setVisible(not none)
        self.btn_files.setVisible(not none or self.can_add())   # leer: der große Knopf der Startseite genügt
        self.kpi_box.setVisible(not none)
        self.stage.set_mode(rt.currentWidget() is self.preview_stack and self.preview_stack.currentWidget() is self.host, none)

    # -- Ansicht (offenes Thema, Achse, gewählte Messung): im Fenster gemerkt, weil Rückgängig den Tab neu baut -------
    @property
    def pview(self):
        views = self.main.__dict__.setdefault("_panel_view", {})
        return views.setdefault(self.view_key(), {"open": self.OPEN, "axis": 0, "sel": None, "page": "", "opens": {}, "sels": {},
                                                  "folds": set()})

    def view_key(self):
        return self.STATE_KEY

    def is_empty(self):
        """Noch keine Daten: Anleitung statt Leiste und Karte."""
        return not self.item_rows()[0]

    def can_add(self):
        """„Dateien“ auch ohne Eintrag in der Reihe zeigen (Vergleich: alle abgewählt)."""
        return False

    # -- Seiten der rechten Seite: welches Thema gilt wo ------------------------------------------------------
    def own_pages(self):
        """{Name: Karte oder Widget} der Ergebnisseiten mit eigenen Themen."""
        return {}

    def page_key(self):
        """Name der gezeigten Seite; "" = Abbildung, "rest" = Seite ohne eigene Themen (SI-Text …)."""
        cur = self.right_tabs.currentWidget()
        return "" if self.on_figure() else next(
            (k for k, w in self.own_pages().items() if cur is not None and (w is cur or cur.isAncestorOf(w))), "rest")

    def topic_pages(self, key):
        """Seiten, auf denen ein Thema gilt; None = überall (Karte einer Messung: ihr Chip steht immer oben)."""
        return self.TOPIC_PAGES.get(key, None if key == "item" else ("",) if key in self.LOOK else ("", "rest"))

    def topic_has(self, key):
        """Gibt es zu diesem Thema gerade etwas einzustellen (nach Daten und Ansicht, gleich auf welcher Seite)? Für den Tab."""
        return True

    def topic_on(self, key):
        """Gilt das Thema auf der gezeigten Seite?"""
        ps = self.topic_pages(key)
        return self.topic_has(key) and (ps is None or self._page in ps)

    def page_there(self, page):
        """Hat die Seite gerade einen Reiter (sonst fehlen ihr die Daten)?"""
        rt, i = self.right_tabs, self._page_index(page)
        return i >= 0 and (rt.isTabVisible(i) or i in rt.overflow)

    def _page_index(self, page):
        rt, w = self.right_tabs, self.preview_stack if page == "" else self.own_pages()[page]
        return next((i for i in range(rt.count()) if rt.widget(i) is w or rt.widget(i).isAncestorOf(w)), -1)

    def _in_dock(self, key):
        """Hat das Thema auf der gezeigten Seite einen Knopf in der Leiste? Themen von „⋯“ nur auf ihrer eigenen Seite."""
        return key in self.dock.buttons and self.topic_on(key) and not (self._page == "" and key in self.MORE)

    @property
    def page_fig(self):
        """`PageFigure` der gezeigten Seite oder None (Abbildung des Tabs)."""
        return self.page_figs.get(self._page)

    def go_page(self, page):
        """Seite nach Namen zeigen, auch wenn ihr Reiter mangels Daten noch fehlt."""
        rt, i = self.right_tabs, self._page_index(page)
        if i >= 0 and i != rt.currentIndex():
            rt.setTabVisible(i, True)
            rt.setCurrentIndex(i)

    def _stored(self, page):
        """Offenes Thema einer Seite, beim ersten Mal ihr erstes eigenes ("rest": keins)."""
        first = self.OPEN if page == "" else None if page == "rest" else next((k for k in self.topics if page in (self.topic_pages(k) or ())), None)
        key = self.pview["opens"].get(page, first)
        ps = self.topic_pages(key) if key in self.topics else None
        return key if ps is None or page in ps else first    # stand auf der Abbildung, bis seine Seite Daten bekam

    def _page_shown(self):
        """Andere Seite: Leiste und Karte wechseln mit, jede Seite hat ihr eigenes offenes Thema."""
        page = self.page_key()
        if page != self._page:
            self._enter(page)
            self.sync_panel()
            self.show_topic(self.pview["open"], save=False)
            self._sync_timer.start()                          # noch einmal, wenn die Seite ihre Größe hat

    def _enter(self, page):
        """Ansicht auf eine Seite umstellen: offenes Thema und gewählter Chip wie zuletzt auf ihr."""
        v = self.pview
        if v["page"] != page:
            v["sels"][v["page"]] = v["sel"]
            v["sel"], v["page"] = v["sels"].get(page), page
        self._page, v["open"] = page, self._stored(page)

    def _sync_dock(self):
        keys = [k for k in self.dock.buttons if k != "more" and self._in_dock(k)]
        self.lone = keys[0] if len(keys) == 1 and self.stage.bar and not self.stage.empty else None
        self.dock.set_shown({"more", *keys})
        self.stage.fit_foot()
        self._sync_lone()

    def _add_tail(self):
        """Seite mit nur einem Thema (`lone`): ohne Leiste, ihre Befehle stehen in der Karte."""
        self.lone, tail = None, PP.Tail()
        tail.picked.connect(self._tail_picked)
        self.card.set_tail(tail)

    def _sync_lone(self):
        """Seite mit nur einem Thema: Befehle von „⋯“ unten in der Karte, Knopf am Seitenumschalter, solange das Thema zu ist."""
        items = []
        if self.lone is not None:
            m = self._more_menu()
            items = [(a.text(), a.menu() is not None) for a in m.actions() if not a.isSeparator()]
            m.deleteLater()
        self.card.tail.set_items(items)
        shown = self.lone is not None and self.card.topic is not self.topics[self.lone]
        if shown:
            self.btn_card.set_icon(self.dock.buttons[self.lone].icon_name)
            self.btn_card.set_tip(T("pan_card_open", t=P.plain(self.topics[self.lone].title)))
        self.btn_card.setVisible(shown)

    def _tail_picked(self, text, button):
        m = self._more_menu()
        a = next((a for a in m.actions() if a.text() == text), None)
        if a is not None and a.menu() is not None:
            a.menu().aboutToHide.connect(m.deleteLater)       # das Untermenü gehört `m`
            return a.menu().popup(button.mapToGlobal(QPoint(0, button.height() + 4)))
        if a is not None:
            a.trigger()
        m.deleteLater()

    def on_figure(self):
        """Abbildung vorn? Tabs ohne Abbildung (Tabelle) haben nur diese eine Ansicht."""
        rt, i = self.right_tabs, self.right_tabs.indexOf(self.preview_stack)
        return rt.currentIndex() == i or i < 0 or not (rt.isTabVisible(i) or i in rt.overflow)

    def show_topic(self, key, save=True):
        """Thema in der Karte zeigen (None = Karte zu); gilt es auf einer anderen Seite, kommt sie dazu nach vorn."""
        key = key if key in self.topics else None
        if key == "item" and self.items_current < 0:
            key = None
        self._el = None
        if save:
            if key is not None and not self.topic_on(key):
                self.go_page((self.topic_pages(key) or ("",))[0])
            self.pview["open"] = self.pview["opens"][self._page] = key
        elif key is not None and not self.topic_on(key):
            key = None
        self._first_show(key)
        self.card.show_topic(self.topics.get(key))
        self._sync_lone()
        self.stage.fit_side()
        self._mark_dock(key)
        self.chips.set_current(self.chip_current())
        self.place_mark()

    def _mark_dock(self, key):
        """Knopf des offenen Themas; „⋯“ nennt, was daraus offen ist."""
        more = key in self.MORE and self.topic_on(key) and not self._in_dock(key)
        self.dock.buttons["more"].setText(self.topics[key].title if more else T("pan_more"))
        self.dock.set_current("more" if more else key if key in self.dock.buttons else None)

    def _dock_picked(self, key):
        if key == "more":
            self._mark_dock(self.pview["open"])
            return self._popup(self._more_menu(), self.dock.buttons["more"])
        self.show_topic(None if self.pview["open"] == key and self.topic_on(key) else key)

    def _axis_picked(self, i):
        self.pview["axis"] = i
        for k, t in enumerate(self.axis_topics):
            t.setVisible(k == i)
        self.card.refresh()
        self.place_mark()

    def open_row(self, key):
        """Thema zeigen; „x“ und „y“ meinen die Achse."""
        if key in ("x", "y"):
            self.seg_axis.set_current("xy".index(key))
            key = "axes"
        self.show_topic(key)

    def reveal(self, widget):
        """Thema öffnen, das `widget` zeigt (altes Bedienelement oder Teil der Karte)."""
        self.build_topics()                                  # erst die Zeilen wissen, welches alte Feld wo steht
        for key, t in self.topics.items():
            if t is widget or t.isAncestorOf(widget):
                self.open_row(key)
                self.card.show_widget(widget)
                row = widget if isinstance(widget, P.FieldRow) else widget.parentWidget()
                return row.flash() if isinstance(row, P.FieldRow) else None
        hits = [(src, key) for src, key in self._places if src is widget or widget.isAncestorOf(src)]
        if hits:                                              # Karte der alten Spalte: das Thema mit den meisten ihrer Felder
            keys = [k for _s, k in hits]
            src, key = max(hits, key=lambda h: keys.count(h[1]))
            self.open_row(key)
            m = self._mirrors.get(src)
            if m is not None and isValid(m):
                for seg, ts in self._parts:
                    i = next((i for i, t in enumerate(ts) if t.isAncestorOf(m)), None)
                    if i is not None:
                        seg.set_current(i)
                self.card.show_widget(m)
                row = m.parentWidget()
                if isinstance(row, P.FieldRow):
                    row.flash()

    # -- Aufbau der Themen ----------------------------------------------------------------------------
    def topic(self, key, title):
        t = self.topics[key] = P.Topic(title)
        self.card.add(t)
        self._topic = key
        return t

    def fill_later(self, key, fill):
        """Was im Thema `key` jetzt noch fehlt, baut fill(Thema), sobald es jemand öffnet (oder `build_topic`)."""
        self._fills[key] = fill

    def build_topic(self, key, sync=True):
        """Aufgeschobene Zeilen eines Themas jetzt bauen. -> gab es welche?"""
        fill = self._fills.pop(key, None)
        if fill is None:
            return False
        t, was, self._topic = self.topics[key], self._topic, key
        try:
            fill(t)
        finally:
            self._topic = was
        STYLE.center_cells(t)
        STYLE.sci_widgets(t)
        STYLE.focus_before(self.dock, *P.rows_of(t))
        if sync:
            self._fresh(t)
        return True

    def _fresh(self, t):
        self._sync_topic(t)
        self.sync_topics()
        self._fit_topic(self.card)                           # `sync_topics` fasst alle Themen an

    def build_topics(self):
        """Alle Themen ganz bauen (Suche nach einem Feld, Selbsttest)."""
        for key in list(self._fills):
            self.build_topic(key)

    def _first_show(self, key, fresh=True):
        """Thema zum ersten Mal: bauen und gestalten, dann noch einmal abgleichen (Breiten hängen an der Schrift)."""
        if key not in self.topics or key in self._styled:
            return
        self._styled.add(key)
        self.build_topic(key, sync=False)
        t = self.topics[key]
        for w in t.findChildren(QWidget):
            w.ensurePolished()
        if fresh:
            self._fresh(t)
        STYLE.keyboard(t)

    def _add_dock(self, key, icon, text, tip=""):
        return self.dock.add(key, icon, text, tip)

    def at(self, *mirrors):
        """Merken, in welchem Thema ein altes Bedienelement jetzt steht (`reveal`). -> die Spiegel"""
        mine = [m for m in mirrors if getattr(m, "src", None) is not None]
        self._places += [(m.src, self._topic) for m in mine]
        self._mirrors.update((m.src, m) for m in mine)
        return mirrors

    def prepare(self):
        """Vor dem Bau der Themen (die verborgene Spalte steht noch, wie der Tab sie gebaut hat)."""

    def build_rest(self):
        """Nach allen Themen: was noch keinen Platz hat (`auto_panel.HandPanelTab`)."""

    def build_pages(self):
        """Seiten mit eigener Abbildung anmelden (`add_page_figure`)."""

    def add_page_figure(self, page, figure):
        """Ihre Texte werden ein Thema (in der Leiste an der Stelle von „Texte“), ein Klick auf einen Text öffnet es; „Achsen“
        stellt ihre Achsen, wenn `TOPIC_PAGES["axes"]` die Seite nennt."""
        self.page_figs[page], key = figure, "texts_" + page
        self.topic(key, T("pan_texts_short"))
        late = figure.texts.card

        def fill(t):
            body = QWidget()
            figure.texts.card = late.card = self._text_list(TABS.LabelCard(
                body, figure.texts.get, lambda over: (figure.texts.set(over), self.sync_soon()), lambda _w: None,
                get_view=figure.texts.view))
            late.card.fill(late._shown)
            t.add(body)

        def make():
            self.build_topic(key)
            return late.card
        late.make = make
        self.fill_later(key, fill)
        self._add_dock(key, "letter", T("pan_texts_short"))
        figure.canvas.mpl_connect("button_press_event", self._pressed)
        figure.canvas.mpl_connect("button_release_event", lambda ev: self._page_released(page, ev))

    def _page_released(self, page, ev):
        p, self._press = self._press, None
        if p is None or ev.x is None or max(abs(ev.x - p[0]), abs(ev.y - p[1])) > self.CLICK_PX:
            return
        f = self.page_figs[page]
        key = FT.key_at(f.fig(), None, ev)
        k = next((k for k in "xy" if key is not None and (f.row(k) or {}).get("key") == key), None)
        if k is not None and page in (self.topic_pages("axes") or ()):
            self.open_row(k)
        elif key is not None:
            self.open_row("texts_" + page)
            f.texts.card.select(key)

    @staticmethod
    def _text_list(card):
        """Liste und Editor der Texte für die schmale Karte."""
        card.compact, card.hint = True, T("pan_pick_row")
        f = card.body.layout()
        f.setRowWrapPolicy(f.RowWrapPolicy.WrapAllRows)
        STYLE.switch_table(card.table, mirror=True)
        card.table.setProperty("maxrows", 8)
        STYLE.fit_check_table(card.table)
        wrap = QTimer(card.table, singleShot=True, interval=0)
        wrap.timeout.connect(lambda t=card.table: t.isVisible() and STYLE.wrap_rows(t, 1, 8) and P.refit(t))
        card.table.horizontalHeader().sectionResized.connect(lambda *_: wrap.start())
        card.table.model().rowsInserted.connect(lambda *_: wrap.start())
        r = f.getWidgetPosition(card.ed.parentWidget())[0]   # „Eigener Text“ als Überschrift wie „Alle Texte“
        lb, field = STYLE.take_row(f, r)
        lb.hide()
        lb.deleteLater()
        f.insertRow(r, field)
        f.insertRow(r, P.Head(T("lab_text"), 11, 2))
        STYLE.field_heights(card.body)
        card._show_row()                                      # auch ohne Texte im Bild nur die Knöpfe der schmalen Karte
        return card

    def extra(self, topic, name):
        """„Mehr“ am Ende einer Karte (`PP.Extra`), auf oder zu wie zuletzt. -> Thema für die seltenen Zeilen"""
        x = topic.add(PP.Extra(T("pan_extra"), T("pan_extra_less"), name in self.pview["folds"]))

        def keep(on):
            (self.pview["folds"].add if on else self.pview["folds"].discard)(name)
            self.card.refresh()
        x.toggled.connect(keep)
        return x.topic

    def parts(self, topic, names, key):
        """Thema in Teile gliedern, umschaltbar wie x | y bei den Achsen; der gewählte Teil bleibt gemerkt (`key`).
        -> ein `P.Topic` je Name"""
        seg = topic.add(P.Segment(names))
        ts = [topic.add(P.Topic()) for _ in names]

        def show(i):
            self.pview[key] = i
            for k, t in enumerate(ts):
                t.setVisible(k == i)
            self.card.refresh()
        now = min(self.pview.get(key, 0), len(ts) - 1)
        for k, t in enumerate(ts):
            t.setVisible(k == now)
        seg.set_current(now, tell=False)
        seg.changed.connect(show)
        self._parts.append((seg, ts))
        return ts

    def add_switch(self, topic, text, cb, tip=""):
        s, = self.at(P.Toggle(cb, text))
        w = topic.field(text, s, tip=tip or cb.toolTip())
        w.switch = s
        return w

    # -- Messungen --------------------------------------------------------------------------------------
    items_current = -1
    axis_topics = role_swatches = ()
    sw_text = None                                           # „Textfarbe“ in „Schrift“, sobald das Thema gebaut ist

    def chip_current(self):
        """Hervorgehobener Chip: die Messung, deren Karte offen ist."""
        return self.items_current if self.pview["open"] == "item" else -1

    def _chip_menu(self, i, pos):
        m = QMenu(self)
        m.setAttribute(Qt.WA_DeleteOnClose)
        self.fill_chip_menu(m, i)
        files = self.item_files(i)
        if files:
            m.addSeparator()
            m.addAction(STYLE.icon("reveal"), T("recent_reveal"), lambda: PLACES.show_file(files[0]))
        n = len(self.chips.chips)
        if self.can_move() and n > 1:                           # dasselbe wie Ziehen und Strg+Pfeil
            m.addSeparator()
            for key, icon, d in (("acc_move_left", "to_left", -1), ("acc_move_right", "to_right", 1)):
                m.addAction(STYLE.icon(icon), T(key), lambda d=d: self.nudge_item(d, i)).setEnabled(0 <= i + d < n)
        m.popup(pos)

    def item_data(self, i):
        """Was der Chip i im Zustand ist: Eintrag, Liste von Einträgen oder Dateien (`item_files` liest die Pfade daraus)."""
        rows = self.listed() if hasattr(self, "listed") else self.entries() if hasattr(self, "entries") else ()
        return rows[i] if 0 <= i < len(rows) else None

    def item_files(self, i):
        """Vorhandene Dateien hinter dem Chip i, die Messung zuerst."""
        return PLACES.files_of(self.item_data(i))

    def fill_chip_menu(self, m, i):
        d = self.chips.sig[i]
        m.addAction(T("pan_color_tip"), lambda: self.ask_color(i))
        m.addAction(T("pan_hide" if d["visible"] else "pan_show"), lambda: self.show_item(i, not d["visible"]))
        m.addSeparator()
        m.addAction(STYLE.icon("trash"), T(self.REMOVE), lambda: self.remove_item(i))

    @staticmethod
    def _popup(menu, button):
        menu.setAttribute(Qt.WA_DeleteOnClose)
        h = menu.sizeHint().height()
        menu.popup(button.mapToGlobal(QPoint(0, -h - 6)))        # die Leiste liegt unten: Menü nach oben

    def can_move(self):
        return self.CAN_MOVE and getattr(self, "ORDERED", True)

    def nudge_item(self, d, i=None):
        """Messung eine Stelle weiter (Strg+Pfeil: der Chip mit Fokus, sonst der gewählte); der Fokus geht mit."""
        if i is None:
            at = self.chips.focused()
            i = self.items_current if at is None else at
        if self.can_move() and 0 <= i and 0 <= i + d < len(self.chips.chips):
            self.chips.chips[i].setFocus(Qt.TabFocusReason)
            self.chips.keep = i + d
            self.move_item(i, i + d)

    def keyPressEvent(self, ev):
        """Esc hebt erst die gewählte Kurve auf und schließt dann die Karte; der Fokus geht auf den Knopf ihres Themas."""
        if ev.key() == Qt.Key_Escape and self.picker.clear():
            return
        if ev.key() != Qt.Key_Escape or self.card.topic is None:
            return super().keyPressEvent(ev)
        key, inside = self.pview["open"], self.card.isAncestorOf(self.focusWidget() or self)
        self.show_topic(None)
        if inside:
            b = self.btn_card if self.lone is not None else self.dock.buttons.get(key) if self._in_dock(key) else self.dock.buttons["more"]
            chips = self.chips.chips
            (chips[self.items_current] if key == "item" and 0 <= self.items_current < len(chips) else b).setFocus(Qt.TabFocusReason)

    def ask_color(self, i):
        c = QColorDialog.getColor(P.QColor(self.chips.sig[i]["color"]), self)
        if c.isValid():
            self.color_item(i, c.name())

    # vom Tab: item_rows, build_item, build_eval, build_look, pick_item, show_item, remove_item, move_item, color_item

    # -- Aussehen (für alle Tabs gleich) ------------------------------------------------------------------
    def build_look(self):
        pass

    def look_first(self, topic):
        """Was im Thema „Achsen“ über dem Umschalter x | y steht (Auftragung …)."""

    def look_axis(self, k, topic):
        """Eigene Zeilen des Tabs für eine Achse."""

    def look_texts(self, topic):
        """Eigene Zeilen des Tabs im Thema „Texte“ (Beschriftungen an Kurven)."""

    def _more_topics(self):
        """Themen im Menü „⋯“: auf der Abbildung auch die der Ergebnisseiten (ihre Seite kommt mit), auf einer Seite nur ihre
        eigenen, soweit sie nicht schon in der Leiste stehen."""
        return [k for k in self.MORE if self.topic_has(k) and (self._page == "" or self.topic_on(k) and not self._in_dock(k))]

    def _more_menu(self):
        m = QMenu(self)
        m.setToolTipsVisible(True)
        for key in self._more_topics():
            t = self.topics[key]
            m.addAction(t.title + (f"  ({t.info})" if t.info else ""), lambda key=key: self.show_topic(key))
        if self.btn_presets is not None and self.btn_presets.isHidden():   # Tabelle: kein Bild, also nichts zurückzusetzen
            return m
        m.addSeparator()
        if self.btn_presets is not None:
            sub = m.addMenu(T("tab_presets"))
            sub.setToolTipsVisible(True)
            sub.addAction(T("tab_save"), self.save_setup).setToolTip(T("tab_save_tip"))
            sub.addAction(T("tab_load"), self.load_setup).setToolTip(T("tab_load_tip"))
        sub = m.addMenu(T("btn_reset"))
        sub.setToolTipsVisible(True)
        if self._page == "":
            sub.addAction(T("btn_reset_layout"), self.reset_layout)
        sub.addAction(T("btn_reset_defaults"), self.reset_defaults).setToolTip(T("btn_reset_defaults_tip"))
        if hasattr(self.main, "clear_tab"):                  # Vergleich und Pfad: ihr Zustand gehört dem Gastgeber
            sub.addAction(STYLE.icon("trash"), T("btn_clear_tab"),
                          lambda: self.main.clear_tab(self.main.tab_key_of(self))).setToolTip(T("btn_clear_tab_tip"))
        return m

    def _axes_topic(self):
        t = self.topic("axes", T("pan_axes"))
        self.look_first(t)
        self.seg_axis, self.axis_topics = t.add(P.Segment([T("pan_axis_x"), T("pan_axis_y")])), []
        for k in "xy":
            a = t.add(P.Topic())
            a.setVisible("xy".index(k) == self.pview["axis"])
            a.own = P.Topic(parent=a)                        # Zeilen des Tabs: schon da, sie ziehen mit um (`_axes_rows`)
            a.own.low_before = True
            a.own.hide()
            self.look_axis(k, a.own)
            self.axis_topics.append(a)
        self.seg_axis.set_current(self.pview["axis"], tell=False)
        self.fill_later("axes", self._axes_rows)

    def _axes_rows(self, _t):
        for k, a in zip("xy", self.axis_topics):
            title = a.add(TitleEdit(lambda k=k: self._title_row(k), self._store_title))
            lo, hi = (P.Number(step=0.05, width=82, tip=T("pan_range_tip")) for _ in "ab")
            lo.edited.connect(lambda v, k=k, hi=hi: self._range_in(k, (v, hi.value())))
            hi.edited.connect(lambda v, k=k, lo=lo: self._range_in(k, (lo.value(), v)))
            a.group(T("grp_scale"))
            a.range = a.field(T("pan_range"), lo, "–", hi)
            step = P.Number(lo=0.0, step=0.1, width=82, tip=T("pan_ticks_tip"), trim=True)
            step.setSpecialValueText(T("auto"))
            STYLE.SpecialReset(step)
            step.edited.connect(lambda v, k=k: self._step_in(k, v))
            a.ticks = a.field(T("pan_ticks"), step)
            a.add(P.Note(lambda k=k: self._step_note(k), css=STYLE.NOTE_CSS))
            back = P.TextButton(T("pan_auto_again"), "reset")
            back.clicked.connect(lambda _=False, k=k: self._range_in(k, None))
            row_back = a.line(back)
            a.group(T("grp_show"))
            nums, whole = P.Toggle(None, T("pan_numbers_show")), P.Toggle(None, T("pan_axis_show"))
            nums.toggled.connect(lambda on, k=k: self._numbers_in(k, "numbers" if on else "no_numbers"))
            whole.toggled.connect(lambda on, k=k: self._numbers_in(k, "numbers" if on else "off"))
            a.nums = a.field(T("pan_numbers_show"), nums)
            a.whole = a.field(T("pan_axis_show"), whole)
            a.tab_rows = [STYLE.item_at(a.own.form, i).widget() for i in range(a.own.form.count())]   # gelten nur für die Abbildung des Tabs
            for w in a.tab_rows:
                a.own.form.removeWidget(w)
                a.form.addWidget(w)
            a.own.deleteLater()
            a.axis = {"lo": lo, "hi": hi, "step": step, "title": title, "back": row_back, "nums": nums, "whole": whole}

    def _title_row(self, k):
        if self.page_fig is not None:
            return self.page_fig.row(k)
        return next((r for r in getattr(self.F, "text_rows", ()) if r["role"] == k), None)

    def _store_title(self, key, text):
        (self.page_fig.texts.card if self.page_fig is not None else self.label_card)._store(key, text=text)

    def _curves_topic(self):
        """Linienbreite und feste Farben, wo der Tab kein eigenes Thema „Kurven“ baut."""
        self.look_curves(self.topic("curves", T("pan_curves")))
        self.fill_later("curves", self._curves_rows)
        self._add_dock("curves", "curve", T("pan_curves"))

    def _curves_rows(self, t):
        c = self.tf_card
        if c.sp_line is not None:
            t.field(T("pan_line_w"), *self.at(P.Stepper(c.sp_line)), tip=c.sp_line.toolTip())
        self.role_rows(t)

    def look_curves(self, topic):
        """Eigene Zeilen des Tabs im Thema „Kurven“."""

    def role_rows(self, t):
        """Feste Farben der Abbildung (`COLOR_ROLES`): je eine Zeile; ohne Wirkung im gezeigten Bild ausgegraut mit Grund."""
        self.role_swatches = []                              # noch nicht gebaut: () der Klasse
        labels = {k: lab for k, _d, lab in getattr(self, "COLOR_ROLES", ())}
        for k, (b, _d) in self.tf_card.role_btns.items():
            sw = P.Swatch(T(labels[k]))
            sw.src = b
            sw.clicked.connect(b.click)
            self.role_swatches.append((sw, t.field(T(labels[k]), *self.at(sw))))

    def _texts_topic(self):
        t = self.topic("texts", T("pan_texts_short"))
        self.look_texts(t)
        self.mover = PM.Mover(self)
        if self.label_card is None:
            return self.mover.build(t)
        self.fill_later("texts", self._texts_rows) if isinstance(self.label_card, TABS.LateLabels) else self._texts_rows(t)

    def late_labels(self):
        """Statt der Karte „Beschriftungen im Bild“ der früheren Spalte (`FigureTab`)."""
        def make():
            self.build_topic("texts")
            return self.label_card
        return TABS.LateLabels(make, self.label_over_all, self.card_view)

    def _texts_rows(self, t):
        late = self.label_card if isinstance(self.label_card, TABS.LateLabels) else None
        t.head(T("pan_all_texts")).setToolTip(T("lab_table_tip"))
        body = QWidget()
        self.label_card = self._text_list(TABS.LabelCard(
            body, self.label_over_all, self.set_label_over, lambda _w: self.open_row("texts"), self.extra_here,
            self.set_extra_labels, self.card_view))
        if late is not None:
            late.card = self.label_card
            late.card.fill(late._shown)
        t.add(body)
        self.b_text = P.TextButton(T("acc_text_add"), "add", tip=T("acc_text_add_tip"))
        self.b_text.clicked.connect(self.add_text)
        self.text_row = t.line(self.b_text)
        self.mover.build(t)
        t.add(P.Note(lambda: T("pan_drag_hint")))

    def add_text(self):
        """Eigener Text ohne Klick ins Bild: oben links, jeder weitere darunter; danach steht der Cursor im Feld."""
        n = len(self.label_card.extra())
        key = "xlab_" + self.label_card.add_at((0.05, max(0.05, 0.9 - 0.08 * (n % 10))))
        QTimer.singleShot(0, self, lambda: P.isValid(self) and self._mark_element(key))   # nach dem Öffnen des Felds

    def figure_area(self):
        """Platz der gezeigten Abbildung in `host`, None ohne Abbildung."""
        return self.canvas.geometry() if self.F is not None and not self.canvas.isHidden() else None

    def figure_caption(self):
        lb = self.__dict__.get("lbl_cap")
        return lb.text() if lb is not None else ""

    def layout_here(self):
        """Gespeicherte Lagen der gezeigten Größe {Schlüssel: Lage}."""
        return (self.st.get("layout") or {}).get(self.size_key()) or {}

    def drop_place(self, key):
        """Gespeicherte Lage eines Elements vergessen (wieder automatisch)."""
        lay = self.layout_here()
        if key in lay:
            self.st["layout"][self.size_key()] = {k: v for k, v in lay.items() if k != key}
            self.render()

    def _font_topic(self):
        self.topic("font", T("pan_font_short"))
        self.fill_later("font", self._font_rows)

    def _font_rows(self, t):
        c = self.tf_card
        if c is None:
            return
        self.add_switch(t, T("tf_own"), c.cb_own)
        t.add(P.Note(lambda: T("pan_font_all") if not c.cb_own.isChecked() else ""))
        t.group(T("grp_font"))
        if c.cmb_font is not None:
            t.field(T("tf_font"), *self.at(P.Select(c.cmb_font, P.WIDE_W)))
        if c.cmb_sym is not None:
            t.field(T("tf_symbol_font"), *self.at(P.Select(c.cmb_sym, P.WIDE_W)))
            self.add_switch(t, T("tf_greek_c"), c.cb_greek)
        t.group(T("grp_fsize"))
        for k, sp in c.sp_sizes.items():
            t.field(T(f"tf_{k}"), *self.at(P.Stepper(sp, start=lambda: 10.0)), tip=sp.toolTip())
        if c.sp_size is not None:
            t.field(T("tf_label_size_row"), *self.at(P.Stepper(c.sp_size, start=lambda: 10.0)))
        t.group(T("grp_style"))
        for cb, key in ((c.cb_bold, "pan_bold"), (c.cb_italic, "pan_italic")):
            if cb is not None:
                self.add_switch(t, T(key), cb)
        if c.btn_color is not None:
            self.sw_text = P.Swatch(T("tf_label_color"))
            self.sw_text.clicked.connect(c.btn_color.click)
            t.field(T("tf_label_color"), self.sw_text)
        t.group(T("grp_lines"))
        for cb, key in ((c.cb_axes, "tf_axes_frame_c"), (c.cb_struct, "pan_struct_frame")):
            if cb is not None:
                self.add_switch(t, T(key), cb)
        if c.sp_axis is not None:
            t.field(T("tf_axis_w"), *self.at(P.Stepper(c.sp_axis, start=lambda: 1.0)), tip=c.sp_axis.toolTip())
        b = P.TextButton(T("tf_defaults"), "reset")
        b.clicked.connect(c.restore_defaults)
        t.line(b)

    def _size_topic(self):
        self.topic("size", T("size"))
        self.fill_later("size", self._size_rows)

    def _size_rows(self, t):
        short = {"half_a4": T("pan_size_half"), "custom": T("pan_size_own"), "std": T("pan_size_tight")}
        t.field(T("size"), *self.at(P.Select(self.cmb_size, P.WIDE_W, short)))
        w, h = self.at(P.Stepper(self.sp_w), P.Stepper(self.sp_h))
        t.size_rows = (t.field(T("pan_width"), w), t.field(T("pan_height"), h))
        t.add(P.Note(lambda: T("pan_size_note") if self.cmb_size.currentData() != "custom" else ""))
        self.formats(t)

    def formats(self, t):
        """Dateiformate, wo es keinen Tab „Export“ dafür gibt (Vergleich, Reaktionspfad)."""
        if not getattr(self.main, "EXPORT_TAB", False):
            t.head(T("formats"))
            for cb in self.cb_fmt.values():
                self.add_switch(t, cb.text(), cb)

    # -- Achsen: Abbildung des Tabs oder die eigene Abbildung der gezeigten Seite (`PageFigure`) ----------------------
    def set_axis(self, key, value):
        if self.page_fig is None:
            super().set_axis(key, value)
        else:
            super().set_axis(key, value, view=self.page_fig.view)

    def _own_of(self):
        return self.axes_own() if self.page_fig is None else (self.st.get("axes") or {}).get(self.page_fig.view) or {}

    def _range_in(self, k, lim):
        if self.page_fig is None:
            return self.set_range(k, lim)
        lo, hi, _own = self._range_of(k)
        if self._range_ok(lim, lo > hi):
            self.set_axis(k, None if lim is None else [round(float(v), 6) for v in lim])

    _step_bad = {}                                            # Achse -> (abgelehnter Schritt, von, bis, geltender Schritt)

    def _step_in(self, k, v):
        """Schritt der Teilstriche aus dem Feld; zu viele Striche: nicht übernehmen, der Grund steht darunter."""
        lo, hi, _own = self._range_of(k)
        bad = bool(v) and not core.ticks_fit((lo, hi), v)
        self._step_bad = {n: b for n, b in self._step_bad.items() if n != k} | ({k: (v, lo, hi, self._own_of().get(k + "s"))} if bad else {})
        if bad:
            return self._sync_timer.start()                   # Feld zeigt wieder, was gilt
        self.set_axis(k + "s", v or None)

    def _step_note(self, k):
        """Warum ein Schritt nicht gilt: gerade abgelehnt oder gespeichert und für den jetzigen Bereich zu klein."""
        if self.F is None and self.page_fig is None or self.page_fig is None and not self.can_range(k):
            return ""
        lo, hi, _own = self._range_of(k)
        v, *then = self._step_bad.get(k) or (None,)
        key = "pan_ticks_refused" if v and then == [lo, hi, self._own_of().get(k + "s")] else "pan_ticks_idle"   # bis sich etwas ändert
        if key == "pan_ticks_idle":
            v = self._own_of().get(k + "s")
            if not v or lo == hi or core.ticks_fit((lo, hi), v):
                return ""
        n = abs(hi - lo) / v
        return T(key, step=f"{v:g}", n=f"{n:.0f}" if n < 1e4 else "> 10000", max=core.MAX_TICKS, least=f"{core.least_step((lo, hi)):g}")

    def _range_of(self, k):
        if self.page_fig is None:
            return self.shown_range(k)
        a = self.page_fig.axis(k)
        lim = (0.0, 1.0) if a is None else a.get_xlim() if k == "x" else a.get_ylim()
        return float(lim[0]), float(lim[1]), bool(self._own_of().get(k))

    def _numbers_in(self, k, mode):
        return self.set_numbers(k, mode) if self.page_fig is None else self.set_axis(k + "n", mode)

    def _range_ok(self, lim, falling):
        """Brauchbar? von ≥ bis gilt nicht und wird zurückgenommen (bei fallender Achse umgekehrt)."""
        ok = lim is None or (lim[0] > lim[1] if falling else lim[0] < lim[1])
        t = self.axis_topics[self.pview["axis"]] if self.axis_topics else None
        for n in (t.axis["lo"], t.axis["hi"]) if hasattr(t, "axis") else ():
            n.set_bad(not ok)
        if not ok:
            self.tell(T("acc_range_bad_down" if falling else "acc_range_bad", axis=self.seg_axis.items[self.pview["axis"]],
                        a=f"{lim[0]:g}", b=f"{lim[1]:g}"), ms=0)
            self._sync_timer.start()
        return ok

    def shown_range(self, k):
        """(von, bis, eigener Wert?) der Achse, wie sie im Bild steht."""
        own = self.axes_own().get(k)
        if own:
            return own[0], own[1], True
        ax = getattr(self.F, "ax", None)
        lim = (ax.get_xlim() if k == "x" else ax.get_ylim()) if ax is not None else (0.0, 1.0)
        return float(lim[0]), float(lim[1]), False

    def falling(self, k):
        """Achse fällt nach rechts bzw. oben (IR, NMR, g): „von“ ist dann der größere Wert, wie im Bild."""
        ax = getattr(self.F, "ax", None)
        return ax is not None and bool(ax.xaxis_inverted() if k == "x" else ax.yaxis_inverted())

    def can_range(self, k):
        """Bereich und Teilstriche dieser Achse frei wählbar? (nicht bei gestauchten Achsen)"""
        return True

    def set_range(self, k, lim):
        """Bereich setzen (None = automatisch)."""
        if self._range_ok(lim, self.falling(k)):
            self.set_axis(k, None if lim is None else [round(float(v), 6) for v in lim])

    def shown_numbers(self, k):
        """numbers | no_numbers | off, wie im Bild."""
        return (getattr(self.F, "cfg", None) or {}).get(k + "_axis", "numbers")

    def set_numbers(self, k, mode):
        self.set_axis(k + "n", mode)

    # -- Klick in die Abbildung ----------------------------------------------------------------------------
    def _pressed(self, ev):
        self._press = (ev.x, ev.y) if ev.button == 1 and not ev.dblclick else None

    def _released(self, ev):
        p, self._press = self._press, None
        if not isValid(self.card):                            # ε: die Zeichenfläche überlebt den Neuaufbau, diese Karte nicht
            return
        if p is None or ev.x is None or max(abs(ev.x - p[0]), abs(ev.y - p[1])) > self.CLICK_PX:
            return
        if self.F is not None and self.click_free():
            P.commit_field(self)
            self._picked = None
            self.figure_clicked(ev)
            self.picker.take(self._picked)

    def click_free(self):
        """Tab wartet nicht selbst auf Klicks (z. B. „Referenz setzen“)."""
        return True

    def figure_clicked(self, ev):
        """Element im Bild angeklickt: die Karte zeigt, was es einstellt, im Bild steht ein Rahmen darum. Reihenfolge wie
        gezeichnet: Texte und Legende, Pfeil und Balken, Bilder, Achsen, Kurven."""
        key = self.dragger.label_key_at(ev) if self.dragger else None
        roles = {r["key"]: r["role"] for r in getattr(self.F, "text_rows", ())}
        if roles.get(key) in ("x", "y"):
            return self.open_row(roles[key])
        if key is None and self.F.legend is not None and self.F.legend.contains(ev)[0]:   # Strich oder Rand der Legende
            key = next((k for k, r in roles.items() if r.startswith("legend")), None)
        if key is not None and self.label_card is not None:
            return self._open_text(key)
        hit = next((k for k, a in self.F.ann_items.items() if a.get_visible() and a.contains(ev)[0]), None)
        if hit is None:                                       # Pfeil und Balken sind 1 px dünn: knapp daneben zählt auch
            rend = self.canvas.get_renderer()
            hit = next((k for k, a in self.F.ann_items.items() if a.get_visible() and not getattr(a, "get_text", str)().strip()
                        and a.get_window_extent(rend).padded(2).contains(ev.x, ev.y)), None)
        if hit is None and self.dragger is not None:
            a = self.dragger._axes_at(ev)
            hit = next((k for k, x in self.F.axes_items.items() if x is a), None)
        if hit is not None:
            w = self.element_field(hit)
            if w is not None:
                self.reveal(w)
                self._mark_element(hit)
            return
        if not self.axis_topics:
            return
        box = self.F.ax.bbox
        edge = self.hover is not None and hasattr(self.hover, "in_axes") and self.hover.in_axes(ev.x, ev.y)     # Kurve genau auf der Achse
        edge = edge and not box.contains(ev.x, ev.y) and self.hover.nearest(ev.x, ev.y) is not None
        if not edge and box.x0 <= ev.x <= box.x1 and ev.y < box.y0:
            return self.open_row("x")
        if not edge and box.y0 <= ev.y <= box.y1 and ev.x < box.x0:
            return self.open_row("y")
        if not edge and self._second_axis_box(ev):
            self.second_axis_clicked()
            return self._mark_element("ax2")
        if (edge or box.contains(ev.x, ev.y)) and self.hover is not None and not self.hover._blocked_click(ev):
            hit = self.hover.nearest(ev.x, ev.y)
            if hit is not None:
                self._picked = hit
                self._hit_point = hit[1] if self.hover.at_point(hit, ev.x, ev.y) else None
                if hit[0].get("extra"):                       # Strich der zweiten Achse: gehört zu einer Messung
                    return self.curve_clicked(hit[0])
                return self.curve_clicked(self.curve_of(next(i for i, c in enumerate(self.hover.curves) if c is hit[0])))
            self._hit_point = None                            # Linie mit wenigen Punkten (Gerade): zwischen ihnen angeklickt
            c = next((c for c, ln in zip(getattr(self.F, "curves", ()), self.F.ax.get_lines())
                      if not c.get("aux") and len(c["x"]) > 1 and c.get("ls", "-") not in ("none", "None") and ln.contains(ev)[0]), None)
            if c is not None:
                self.curve_clicked(c)

    _picked = None                                            # Kurve und Messpunkt des Klicks (`curve_panel.Picker`)
    _hit_point = None                                         # Nummer des angeklickten Messpunkts (None: Linie dazwischen)

    def _second_axis_box(self, ev=None):
        """Rechteck der Zahlen der zweiten Achse; mit ev: nur, wenn sie angeklickt sind."""
        ax2 = getattr(self.F, "ax2", None)
        b = ax2.yaxis.get_tightbbox(self.canvas.get_renderer()) if ax2 is not None else None
        return b if b is not None and (ev is None or ev.x > self.F.ax.bbox.x1 and b.contains(ev.x, ev.y)) else None

    def second_axis_clicked(self):
        """Zahlen der zweiten Achse angeklickt: Thema, das sie einstellt."""
        if "curves" in self.topics and self.topic_on("curves"):
            self.open_row("curves")

    def _open_text(self, key):
        self.open_row("texts")
        self.label_card.select(key)
        QTimer.singleShot(0, self.label_card.ed, lambda: self.card.show_widget(self.label_card.ed))   # Höhe steht erst dann
        self._mark_element(key)

    def open_element(self, key):
        """Karte zu einem Element im Bild (Enter auf der Abbildung, wie ein Klick darauf)."""
        roles = {r["key"]: r["role"] for r in getattr(self.F, "text_rows", ())}
        text = next((k for k, r in roles.items() if r.startswith("legend")), None) if key == "legend" else key
        if self.label_card is not None and (text in roles or any(r["key"] == text for r in getattr(self.F, "label_rows", ()))):
            self._open_text(text)
            return self._mark_element(key)
        w = self.element_field(key)
        if w is not None:
            self.reveal(w)
        self._mark_element(key)

    def curve_of(self, i):
        """Kurve der Abbildung zur i-ten Kurve unter der Maus."""
        return [c for c in self.F.curves if not c.get("aux")][i]

    def curve_clicked(self, curve):
        """Kurve angeklickt; ohne eigene Karte je Kurve: Thema „Kurven“."""
        if "curves" in self.topics and self.topic_on("curves"):
            self.open_row("curves")

    def element_field(self, key):
        """Feld der Karte zu einem Element im Bild (Pfeil, Balken, Struktur …) nach seinem Schlüssel oder None."""

    def _mark_element(self, key):
        self._el = key
        self.place_mark()
        self.mover.sync()

    def _mark_box(self):
        """Rechteck (Pixel der Abbildung) des angeklickten Elements bzw. der Achse, die gerade eingestellt wird."""
        rend, F = self.canvas.get_renderer(), self.F
        if self._el == "ax2":
            return self._second_axis_box()
        a = F.ann_items.get(self._el) or getattr(F, "axes_items", {}).get(self._el) or (F.legend if self._el == "legend" else None)
        if a is not None:
            return a.get_window_extent(rend)
        if self.pview["open"] != "axes" or not self.axis_topics:
            return None
        return (F.ax.yaxis if self.pview["axis"] else F.ax.xaxis).get_tightbbox(rend)

    def _canvas_drawn(self):
        self.place_mark()
        if P.isValid(self):                                   # neue Größe: das Layout rückt die Fläche erst nach dem Zeichnen
            QTimer.singleShot(0, self, self.place_mark)

    def place_mark(self):
        """Blauer Rahmen um das, was gerade eingestellt wird."""
        mark = self.__dict__.get("mark")
        if mark is None or not P.isValid(mark):               # Fenster wird gerade geschlossen
            return
        self.fig_stop.follow()
        if self.F is None or not self.canvas.isVisible():
            return mark.hide()
        try:
            b = self._mark_box()
        except Exception:
            b = None
        if b is None:
            return mark.hide()
        q, o = self.canvas.device_pixel_ratio, self.canvas.pos()
        r = P.QRect(round(o.x() + b.x0 / q) - 5, round(o.y() + self.canvas.height() - b.y1 / q) - 4,
                    round(b.width / q) + 10, round(b.height / q) + 8)
        mark.setGeometry(r.intersected(self.host.rect()))
        mark.show()
        mark.raise_()

    # -- Abgleich -----------------------------------------------------------------------------------------
    def sync_soon(self):
        t = self.__dict__.get("_sync_timer")
        if t is not None:
            t.start()

    def render(self, *a, **kw):
        if "mover" in self.__dict__:
            self.mover.flush(drawing=True)
        super().render(*a, **kw)
        if "_sync_timer" in self.__dict__:
            self._sync_timer.stop()
            self.sync_panel()

    def changed(self, *a):
        super().changed(*a)
        self.sync_soon()

    def sync_panel(self):
        """Chips, Leiste und Karte nach dem Zustand des Tabs."""
        rows, self.items_current = self.item_rows()
        self.chips.set_items(rows, self.chip_current())
        self.chips.setVisible(bool(rows))                     # sonst rückt „Dateien“ ein
        self._sync_pages()
        self._sync_topic(self.card)
        self.sync_topics()
        self._fit_topic(self.card)
        self._sync_dock()
        more, miss = self.dock.buttons["more"], [f"{self.topics[k].title}: {self.topics[k].info}" for k in self._more_topics()
                                                 if self.topics[k].info]
        more.marked = bool(miss)
        more.setToolTip("\n".join([T("pan_more")] + miss))
        more.update()
        open_ = self.pview["open"]
        if open_ == "item" and self.items_current < 0:
            self.show_topic(None)
        elif (self.card.topic is None) != (open_ is None or not self.topic_on(open_)):
            self.show_topic(open_, save=False)               # Thema gilt nicht mehr bzw. wieder (Datei weg, Bild leer)
        self.dock.fit()
        if self.fig_stop is not None:
            self.fig_stop.describe()
        if "picker" in self.__dict__:
            self.picker.sync()
        self.card.refresh()
        self.place_mark()

    def _sync_topic(self, root):
        """Spiegel in `root` (ein Thema oder die ganze Karte) auf den Stand des Tabs bringen, soweit sie schon gebaut sind."""
        for w in root.findChildren(QWidget):
            if hasattr(w, "pull"):
                w.pull()
        for k, a in zip("xy", self.axis_topics):
            if hasattr(a, "axis"):
                self._sync_axis(k)
        if self.sw_text is not None:
            self.sw_text.color = self.tf_card.btn_color.property("color")
            self.sw_text.update()
        for sw, line in self.role_swatches:
            sw.color, sw.pale = sw.src.property("color"), not sw.src.isEnabled()
            sw.setEnabled(not sw.pale)
            line.setToolTip(sw.src.toolTip())
            sw.update()
        for w in getattr(self.topics.get("size"), "size_rows", ()):
            w.setVisible(self.cmb_size.currentData() == "custom")
        if self.mover is not None:
            self.mover.sync()
        if "text_row" in self.__dict__:
            self.text_row.setVisible(self.own_labels_allowed() and self.F is not None)

    @staticmethod
    def _fit_topic(root):
        """Nach dem Ein- und Ausblenden der Zeilen: leere Gruppen, „Mehr“, Zugangsnamen der Listenzeilen."""
        for x in root.findChildren(PP.Extra):
            x.fit_rows()
        for x in [root] * isinstance(root, P.Topic) + root.findChildren(P.Topic):
            x.fit_groups()
        P.name_rows(root)

    def sync_topics(self):
        pass

    @staticmethod
    def _quiet(toggle, on):
        toggle.blockSignals(True)
        toggle.setChecked(on)
        toggle.blockSignals(False)
        toggle.update()

    def _sync_axis(self, k):
        t = self.axis_topics["xy".index(k)]
        a = t.axis
        pf, (lo, hi, own) = self.page_fig, self._range_of(k)
        d = max(0, min(4, 2 - int(P.floor_log10(abs(hi - lo))))) if hi != lo else 2
        for n, v in ((a["lo"], lo), (a["hi"], hi)):
            if n.decimals() != d and not n.hasFocus():
                n.blockSignals(True)
                n.setDecimals(d)
                n.setSingleStep(10.0 ** -max(0, d - 1))
                n.blockSignals(False)
            if not n.hasFocus():
                n.set_value(v, own)
        step = self._own_of().get(k + "s") or 0.0
        if a["step"].decimals() != d + 2:                     # sonst würde ein kleiner Schritt still zu 0 = automatisch
            a["step"].blockSignals(True)
            a["step"].setDecimals(d + 2)
            a["step"].blockSignals(False)
        if not a["step"].hasFocus():
            a["step"].set_value(step, bool(step))
        a["back"].setVisible(own)
        t.range.setVisible(pf is not None or self.can_range(k))
        t.ticks.setVisible(k in pf.ticks if pf is not None else self.can_range(k))
        for row in t.tab_rows if pf is not None else ():
            row.hide()
        mode = self.shown_numbers(k) if pf is None else self._own_of().get(k + "n", "numbers")
        self._quiet(a["nums"], mode == "numbers")
        self._quiet(a["whole"], mode != "off")
        t.nums.setVisible(mode != "off")
