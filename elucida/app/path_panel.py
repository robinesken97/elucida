"""Offener Reaktionspfad in der neuen Oberfläche: eine Seite wie ein Tab. Das Diagramm (`tabs/profile_panel.ProfilePanel`) und die
3D-Ansicht der Rechnungen (`PathMolPanel`) liegen übereinander und teilen sich den Umschalter oben rechts. Eine Zeichenfläche
(`path_composition.CompositionEditor`) gibt es nur, wo schon eine gezeichnet ist oder der Nutzer eine anlegt: dann ist sie das Bild
des Pfads für Export und SI, und ihre Profile ziehen selbst nach."""
from pathlib import Path

import shutil
import uuid

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QMenu, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget

import elucida
from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import publication as PUB
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.app.reaction_paths import PathHost, PathWorkspace, import_entry


def drawn_canvas(prof):
    """Zeichenfläche des Pfads, auf der etwas gezeichnet ist (die unberührte Vorlage früherer Versionen zählt nicht)."""
    p = prof.get('composition')
    try:
        return bool(p) and Path(p).read_text(encoding='utf-8') != PRJ.EMPTY_CDXML
    except OSError:
        return False


class CanvasPage(QWidget):
    """Freie Zeichenfläche mit Werkzeugen links und dem Umschalter der Seiten rechts."""

    def __init__(self, ws):
        super().__init__()
        from elucida.app.path_composition import CompositionEditor
        self.editor = CompositionEditor(ws.host, ws)
        self.seg_page = P.Segment([''])
        self.seg_page.changed.connect(ws.pick)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, P.CARD_PAD - 4, 0, 0)
        v.setSpacing(0)
        h = QHBoxLayout()
        h.setContentsMargins(14, 0, 14, 12)
        h.addWidget(self.editor.tool_row)
        h.addStretch(1)
        h.addWidget(self.seg_page)
        v.addLayout(h)
        v.addWidget(self.editor, 1)

    def is_empty(self):
        return False


class StructurePage(QWidget):
    """Strukturzeichner für eine Stufe, als Seite statt als Fenster. Gezeichnet wird auf einer Kopie: „Abbrechen“ lässt die
    Struktur, wie sie war, und „Rückgängig“ holt nach dem Übernehmen die vorige zurück."""

    def __init__(self, ws):
        super().__init__()
        from elucida.app.drawing_editor import DrawingEditor
        self.ws, self.uid, self.path = ws, None, None
        v = QVBoxLayout(self)
        v.setContentsMargins(14, P.CARD_PAD - 4, 14, 14)
        v.setSpacing(12)
        h = QHBoxLayout()
        self.title = P.label('', 'text', strong=True)
        no, ok = QPushButton(T('cancel'), objectName='barBtn'), QPushButton(T('pf_struct_done'), objectName='barBtn')
        no.clicked.connect(lambda: self.finish(False))
        ok.clicked.connect(lambda: self.finish(True))
        h.addWidget(self.title, 1)
        h.addWidget(no)
        h.addWidget(ok)
        v.addLayout(h)
        self.editor = DrawingEditor(self, scheme_actions=False)
        self.editor.set_canvas_dark(ws.host.canvas_is_dark())
        self.editor.subject = lambda: (self.title.text(),)
        v.addWidget(self.editor, 1)

    def start(self, uid, path, name):
        self.uid = uid
        d = Path(self.ws.host.project_dir) / PRJ.STRUCTURES
        d.mkdir(parents=True, exist_ok=True)
        self.path = d / f'level_{uuid.uuid4().hex[:12]}.cdxml'
        if path and Path(path).suffix.lower() == '.cdxml' and Path(path).is_file():
            shutil.copy2(path, self.path)
        else:
            self.path.write_text(PRJ.EMPTY_CDXML, encoding='utf-8')
        self.title.setText(T('pf_struct_title', name=name))
        self.editor.open_path(self.path)

    def finish(self, take):
        if take:
            if self.editor.dirty and not self.editor.save_sync():
                return
            if PRJ.cdxml_has_content(self.path):
                self.ws.host.tab.pages.give_structure(self.uid, str(self.path))
        else:
            self.editor.dirty = False                        # Kopie, die niemand nennt
        self.uid = None
        self.ws.show_diagram()


class PathPanelWorkspace(PathWorkspace):
    FULL = True                                               # eingefügte Profile zeigen das Diagramm mit Strukturen und eigenen Texten

    def __init__(self, main, pdir, item):
        from elucida.tabs import profile_panel as PP
        QWidget.__init__(self, main)
        self.main, self.pdir, self.item, self._disposed = main, Path(pdir), item, False
        self.setWindowTitle(item['name'] + ' · ' + T('rp_reaction_path'))
        self.host = PathHost(main, pdir, item, tab_class=PP.PathMolPanel)
        self.host.restoring = True                            # Aufbau des Diagramms ist keine Änderung
        self.profile = PP.ProfilePanel(self.host, self.host.state['dft'])
        self.host.tab.pages.view = self.profile_page = self.profile
        self.host.tab.update_si()                             # Seiten ohne Zeichnen schon jetzt füllen (Ladungen, Summanden)
        self.host.tab.sync_result_tabs()
        self.profile.fill_conformers()                        # mit Zeichenfläche zeichnet das Diagramm erst später: leere Seite weg
        self.profile.sync_result_tabs()
        self.composition = self.composition_page = self.structure_page = self._structures = None
        self.stack = QStackedWidget()
        for w in (self.profile, self.host.tab):
            self.stack.addWidget(w)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(self.stack)
        self._toolbar()
        if elucida.drawing_enabled() and drawn_canvas(self.host.tab.pages.prof):
            self._add_canvas()
        self.host.settled()
        self._saved_cursor = self.host.cursor
        self.host.workspace = self
        self.host.changed.connect(self.tab_changed)
        self.stack.currentChanged.connect(self._page_changed)
        self.profile.sync_panel()
        if self.composition is not None:                      # wie bisher: das Bild dieses Pfads zuerst
            self.stack.setCurrentWidget(self.composition_page)

    def _toolbar(self):
        """Rückgängig und Wiederholen des Pfads in der Werkzeugleiste, an derselben Stelle wie bei einer Verbindung."""
        main = self.main
        corner = self.bar_widget = QWidget()
        row = QHBoxLayout(corner)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(main.toolbar.layout().spacing())
        size, self.step_buttons = main.toolbar.widgetForAction(main._tb_edit[0]).iconSize(), []
        for key, icon, d in (('act_undo', 'undo', -1), ('act_redo', 'redo', 1)):
            b = QToolButton(iconSize=size)
            b.setIcon(STYLE.icon(icon))
            b.setToolTip(T(key))
            b.setAccessibleName(T(key))
            b.clicked.connect(lambda _=False, d=d: self.undo(d))
            row.addWidget(b)
            self.step_buttons.append(b)
        self.bar_action = main.toolbar.insertWidget(main._tb_edit[0], corner)

    # -- Seiten ----------------------------------------------------------------------------------------------------
    def shown(self, tab):
        """[(Seite des Tabs, Name)] der Seiten eines Tabs, die einen Reiter haben."""
        rt = tab.right_tabs
        return [(i, rt.tabText(i)) for i in range(rt.count()) if rt.isTabVisible(i) or i in rt.overflow]

    def pages(self):
        """[(Widget im Stapel, Nummer seiner Seite, Name)]: Diagramm, 3D und Tabellen der Rechnungen, SI-Text."""
        mine, mol = self.shown(self.profile), self.shown(self.host.tab)
        out = [(self.profile, mine[0][0], T('pf_diagram'))]
        if self.composition is not None:
            out.append((self.composition_page, 0, T('pf_canvas')))
        if self.host.tab.entries():
            last = len(mol) - 1
            out += [(self.host.tab, i, T('pf_3d') if k == 0 else T('pf_each') if k == last else name) for k, (i, name) in enumerate(mol)]
        return out + [(self.profile, i, name) for i, name in mine[1:]]

    def current(self):
        """Nummer der gezeigten Seite in `pages()`."""
        w = self.stack.currentWidget()
        i = w.right_tabs.currentIndex() if hasattr(w, 'right_tabs') else 0
        return next((k for k, (x, j, _n) in enumerate(self.pages()) if x is w and j == i), 0)

    def groups(self):
        """Seiten für den Umschalter: [(Name, [Nummern])]; die Tabellen stehen zusammen unter einem Eintrag, sonst drückt der
        Umschalter bei 1200 Punkten die Stufen aus der Zeile."""
        ps, cur, out = self.pages(), self.current(), []
        plain = [k for k, (w, i, _n) in enumerate(ps) if w is not self.host.tab and (w is not self.profile or w.right_tabs.widget(i) in
                                                                                      (w.preview_stack, w.si_page))]
        plain += [k for k, (w, _i, _n) in enumerate(ps) if w is self.host.tab][:1]
        tables = [k for k in range(len(ps)) if k not in plain]
        for k, (_w, _i, name) in enumerate(ps):
            if k in plain:
                out.append((name, [k]))
            elif k == tables[0]:
                out.append(((ps[cur][2] if cur in tables else T('pf_tables')) + (' ▾' if len(tables) > 1 else ''), tables))
        return out

    def fill_segment(self, tab):
        if tab is not self.stack.currentWidget():
            return
        gs, cur = self.groups(), self.current()
        tab.seg_page.set_items([n for n, _ks in gs], next(i for i, (_n, ks) in enumerate(gs) if cur in ks))
        tab.seg_page.setVisible(len(gs) > 1 and not tab.is_empty())

    def pick(self, i):
        """Eintrag des Umschalters gewählt; bei den Tabellen fragt ein Menü, welche."""
        gs = self.groups()
        if not 0 <= i < len(gs):
            return
        name, ks = gs[i]
        if len(ks) == 1:
            return self.go(ks[0])
        tab, ps = self.stack.currentWidget(), self.pages()
        self.fill_segment(tab)                                # bis zur Wahl bleibt die gezeigte Seite markiert
        m, seg = QMenu(self), tab.seg_page
        m.setAttribute(Qt.WA_DeleteOnClose)
        for k in ks:
            a = m.addAction(ps[k][2], lambda k=k: self.go(k))
            a.setCheckable(True)
            a.setChecked(k == self.current())
        x = seg.parts[i].x() if i < len(seg.parts) else 0
        m.popup(seg.mapToGlobal(QPoint(x, seg.height() + 4)))

    def go(self, k):
        ps = self.pages()
        if 0 <= k < len(ps):
            w, i, _name = ps[k]
            if hasattr(w, 'right_tabs'):
                w.right_tabs.setCurrentIndex(i)
            self.stack.setCurrentWidget(w)
            if hasattr(w, 'sync_panel'):
                w.sync_panel()

    def tab_changed(self, *_):
        if self._disposed:
            return
        for b, on in zip(self.step_buttons, (self.host.cursor > 0, self.host.cursor < len(self.host.history) - 1)):
            b.setEnabled(on)
        self.main._update_undo_actions()

    def _page_changed(self, *_):
        self.tab_changed()
        if self.stack.currentWidget() is self.composition_page and self.composition is not None:
            self.fill_segment(self.composition_page)
            QTimer.singleShot(0, self, self.renew_canvas)

    def show_diagram(self):
        self.go(0)

    # -- Zeichenfläche und Strukturzeichner ------------------------------------------------------------------------------------
    def _add_canvas(self):
        self.composition_page = CanvasPage(self)
        self.composition = self.composition_page.editor
        self.stack.addWidget(self.composition_page)

    def make_canvas(self):
        """Frei zeichnen: Zeichenfläche mit dem Diagramm anlegen (oder die entfernte zurückholen) und zeigen."""
        prof = self.host.tab.pages.prof
        if self.composition is None:
            old = prof.pop('composition_off', None)
            if old and Path(old).exists():
                prof['composition'] = old
            self._add_canvas()
        self.stack.setCurrentWidget(self.composition_page)

    def drop_canvas(self):
        """Zeichenfläche weg: das Diagramm ist wieder das Bild des Pfads. Die Datei bleibt, „Frei zeichnen“ holt sie zurück."""
        if self.composition is None or not self.composition.save():
            return
        prof, page = self.host.tab.pages.prof, self.composition_page
        prof['composition_off'] = prof.pop('composition')
        self.composition = self.composition_page = None
        self.go(0)
        self.stack.removeWidget(page)
        page.deleteLater()
        self.host.save()
        self.profile.sync_panel()

    def renew_canvas(self):
        """Eingefügte Profile ziehen nach, sobald in dieser Sitzung etwas am Pfad geändert ist; Ansehen ändert einen alten Pfad nicht."""
        if self.composition is not None and self.host.cursor != self._saved_cursor and self.composition.sync_profiles():
            self._saved_cursor = self.host.cursor
        if self.composition is not None:                      # von selbst reicht; der Knopf nur für einen alten, veralteten Stand
            self.composition.actions[1].setVisible(self.composition.any_stale())

    def draw(self, uid, path, name):
        if not elucida.drawing_enabled():
            return self.profile.pick_structure()
        if self.structure_page is None:
            self.structure_page = StructurePage(self)
            self.stack.addWidget(self.structure_page)
        self.structure_page.start(uid, path, name)
        self.stack.setCurrentWidget(self.structure_page)

    def structures(self):
        """[(Verbindung, Datei)] der gezeichneten Strukturen im Projekt."""
        if self._structures is None:
            self._structures = [(n, p) for n, p, _d in self._compounds() if p and PRJ.has_structure(p)]
        return self._structures

    def view_now(self):
        """Ansicht über einen Neuaufbau (Sprache, Design) behalten."""
        return dict(page=self.current(), panel=self.host.__dict__.get('_panel_view'))

    def view_back(self, view):
        if view:
            for tab in (self.profile, self.host.tab):
                old = (view['panel'] or {}).get(tab.view_key())
                if old:
                    tab.pview.update(old)
                    tab._page = tab.page_key()
                    tab.show_topic(tab.pview['open'], save=False)
                    tab.sync_panel()
            self.go(view['page'])

    # -- Rückgängig, Rechnungen ------------------------------------------------------------------------------------------
    def undo(self, delta):
        page = self.stack.currentWidget()
        if self.composition is not None and self.composition.view_editor:
            return
        if page is self.composition_page or page is self.structure_page:
            ed = self.composition.editor if page is self.composition_page else self.structure_page.editor
            return ed.command('undo' if delta < 0 else 'redo')
        self.profile._late_run()
        self.host.restore(delta)
        self.tab_changed()

    def _compounds(self):
        """[(Name, Datei der Struktur oder None, Rechnungen)] der Verbindungen des Projekts."""
        out = []
        for d in PUB.sync(self.pdir)[0]:
            here = self.main.project_dir and Path(self.main.project_dir).resolve() == d.resolve()
            try:
                state = self.main.get_state() if here else PRJ.load(d)
            except Exception:                                 # unlesbare Verbindung: meldet das Projekt selbst
                continue
            c = state.get('compound') or {}
            out.append((c.get('name') or d.name, c.get('structure'), (state.get('dft') or {}).get('entries', [])))
        return out

    def candidates(self):
        """[(Verbindung, Eintrag, Struktur)] aller Rechnungen der Verbindungen des Projekts."""
        got = self._compounds()
        self._structures = [(n, p) for n, p, _e in got if p and PRJ.has_structure(p)]
        return [(n, e, p) for n, p, es in got for e in es]

    def import_calculations(self, chosen):
        """Alles oder nichts: sonst stünden Einträge außerhalb des Verlaufs. -> False bei einem Fehler"""
        dft = self.host.state['dft']
        entries, current, name, new = list(dft.get('entries', [])), dft.get('current'), '', []
        try:
            for name, e, p in chosen:
                new.append((import_entry(self.host, e, dict(compound=name, calculation=e.get('name') or Path(e['file']).stem)), p))
        except OSError as ex:
            dft['entries'], dft['current'] = entries, current
            self.main.error(T('rp_import_failed', name=name, error=ex))
            return False
        self._take_structures(new)
        self.host.tab.sync_widgets()
        self.host.push_undo()

    def _take_structures(self, new):
        """Struktur der Verbindung gleich an die Stufe, wenn die Rechnung genau dieses Molekül ist (gleiche Atome und Bindungen); ein
        Übergangszustand oder Zwischenprodukt derselben Verbindung bekommt nur einen Vorschlag in seiner Karte."""
        from elucida.tabs import profile_parts as PARTS
        prof = self.host.tab.pages.prof
        for e, p in new:
            if p and PRJ.has_structure(p) and PARTS.structure_match(self.host.tab, e, p) == 'same':
                if not any(d.get('structure') for d in prof['species'].values()):
                    prof.setdefault('struct_w', PARTS.STRUCT_W)
                prof['species'].setdefault(e['uid'], {})['structure'] = self.host.import_file(str(p), PRJ.STRUCTURES)

    def save(self):
        if not self._disposed:
            self.profile._late_run()
            self.renew_canvas()
        return super().save()

    def showEvent(self, ev):
        """Schrift des Projekts inzwischen anders: Diagramm und 3D neu zeichnen."""
        QWidget.showEvent(self, ev)
        fmt = self.main.text_format('dft')
        if not self._disposed and fmt != self.host._format:
            self.host._format = dict(fmt)
            self.host.rebuild_tabs()
            self.profile.redraw()

    DROPS = ('.out', '.log', '.xyz', '.cube', '.cub', '.molden', '.input')

    def drop_files(self, files):
        """Ins Fenster gezogene Rechnungen gehören dem offenen Pfad. -> übrige Dateien"""
        mine = [p for p in files if Path(p).is_file() and Path(p).suffix.lower() in self.DROPS]
        if mine:
            self.show_diagram()
            self.profile.add_calculations(mine)
        return [p for p in files if p not in mine]

    def on_3d(self):
        return self.stack.currentWidget() is self.host.tab

    def dispose(self):
        if not self._disposed:
            self.profile._late.stop()
            self.profile.timer.stop()
            for x in (self.profile.dragger, self.profile.hover, self.profile.linker):
                if x is not None:
                    x.disconnect()
            self.host.tab.pages.view = None                   # die Vorschau der Karte zeichnet der Rechenteil selbst
        super().dispose()
