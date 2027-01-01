"""Free composition of data-backed energy diagrams and independent orbital views."""
from copy import deepcopy
import hashlib
import html
import io
import json
from pathlib import Path
import re
import shutil
import uuid
import xml.etree.ElementTree as ET

from PySide6.QtCore import Qt, QTimer
from shiboken6 import isValid
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QFrame, QDialog, QSizePolicy, QMenu, QLineEdit, QLabel, QComboBox, QStackedWidget, QDialogButtonBox
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
import numpy as np
from PIL import Image

from elucida.app import project as PRJ, style as STYLE
from elucida.app.drawing_editor import DrawingEditor, TOOLS, fingerprint, asset_references
from elucida.app.i18n import T
from elucida.tabs import profile_orbitals as PO
from elucida.tabs.dft_pages import blocking


def profile_stamp(host, mode, sections=True, full=False):
    """Hash plotted values/settings, independent of absolute paths after project copy. sections=False: form of stamps written
    before the section bars counted (records without `v`). full: the asset also shows structures and own texts (v3)."""
    pg = host.tab.pages
    if mode == 'levels':
        rows, paths, notes = pg.levels_spec()
        data = [{k: r[k] for k in ('uid', 'label', 'value', 'step', 'paths')} for r in rows]
        caption = pg.levels_caption('')
    else:
        curves, notes = pg.irc_data()
        data = [dict(uid=c['uid'], label=c['label'], s=c['s'].tolist(), E=c['E'].tolist(),
                     ts=c['ts'], method=c['method'],                # cols aus parse_irc sind Listen (tolist() warf)
                     cols={k: np.asarray(v, float).tolist() for k, v in c['cols'].items()}) for c in curves]
        caption = pg.irc_caption('')
    if not data:
        raise ValueError(T('dft_prof_empty'))
    # Missing/mixed calculations must never silently yield a partial final diagram.
    if blocking(notes):
        raise ValueError('\n'.join(blocking(notes)))
    options = {k: pg.prof.get(k) for k in ('y', 'irc_x', 'irc_ref', 'colors', 'size_cm')}
    options.update({k: pg.prof[k] for k in ('edges', 'layout', 'layout_irc', 'ref', 'composite')   # nur wenn gesetzt:
                    + (('sections',) if sections and mode == 'levels' else ()) if pg.prof.get(k)})
    # alte Stempel bleiben gültig
    own = pg.axes_own(mode)
    options.update({k: v for k, v in (('axes', own), ('barriers', pg.prof.get('barriers') if mode == 'levels' else None)) if v})
    if full:
        view = 'profile/' + mode
        options['images'] = [pg.prof.get('struct_w'), [{k: (Path(d[k]).name if k == 'structure' else d[k]) for k in
                             ('structure', 'structure_offset', 'structure_width') if d.get(k)} for _u, d in sorted(pg.prof['species'].items())],
                             [{k: v for k, v in a.items() if k != 'structure'} for a in pg.prof.get('annotations', []) if a['mode'] == mode]]
        options['texts'] = [{k: v for k, v in (host.tab.st.get('text_over') or {}).items() if v.get('view') == view},
                            [e for e in host.tab.st.get('extra_labels') or [] if e.get('view') == view]]
    # Daten, nicht Aussehen: das globale Textformat darf die Gesamt-SI nicht als „veraltet“ stoppen.
    raw = json.dumps([data, caption, options], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def profile_figure(host, mode, frame, layout, fig, full=False):
    pg = host.tab.pages
    if full:                                                # new pages: the diagram as shown, with structures and own texts
        from elucida.tabs import base as TABS, diagram_layout as DL
        F, notes = DL.build_levels(pg, fig, dict(layout or {}, frame=bool(frame)), images=True) if mode == 'levels' else pg.build(fig, mode)
        if F is None or blocking(notes):
            raise ValueError('\n'.join(blocking(notes)) or T('dft_prof_empty'))
        TABS.own_texts(host.tab, F, fig)
        return F, notes
    # Images are placed freely on the canvas; generate this object from the energy data only.
    old = host.tab.st['profile']
    clean = deepcopy(old)
    clean['annotations'] = []
    for spec in clean.get('species', {}).values():
        spec.pop('structure', None)
    host.tab.st['profile'] = clean
    try:
        from elucida.tabs import diagram_layout as DL
        if mode == 'levels':
            F, notes = DL.build_levels(pg, fig, dict(layout or {}, frame=bool(frame)))
        else:
            F, notes = pg.build(fig, mode)
            if F:
                for line in F.ax.lines:
                    if line.get_linestyle() != 'None':
                        line.set_linewidth(DL.number(layout, 'line_width', 1.2, .1, 10))
                        line.set_color(layout.get('color', 'black'))
                        # IRC: die Kurve sind die Daten, „keine Linie“ gilt nur für Verbinder
                        line.set_linestyle(layout.get('connector_style', '-').replace('none', '-'))
                lo, hi = F.cfg.get('label_range') or (0, 1000)   # Grenzen des Bildstils (SI und Export)
                fs = min(max(DL.number(layout, 'font_size', F.cfg['labels']['font_size'], 4, 40), lo), hi)
                for label in [*F.ax.texts, F.ax.xaxis.label, F.ax.yaxis.label,
                              *F.ax.get_xticklabels(), *F.ax.get_yticklabels()]:
                    label.set_fontsize(fs)
        if F is None or blocking(notes):
            raise ValueError('\n'.join(blocking(notes)) or T('dft_prof_empty'))
        return F, notes
    finally:
        host.tab.st['profile'] = old


def profile_asset(host, mode, frame=False, layout=None, full=False):
    pg = host.tab.pages
    stamp = profile_stamp(host, mode, full=full)
    layout = deepcopy(layout or {})
    fig = Figure(); FigureCanvasAgg(fig)
    F, _ = profile_figure(host, mode, frame, layout, fig, full)
    base = PRJ.work_dir(host.project_dir, 'composition') / ('profile_' + uuid.uuid4().hex)
    F.cfg.update(output=str(base.with_suffix('.svg')), extra_formats=['png'], dpi=180)
    F.export()
    width, height = F.fig.get_size_inches() * 72
    payload = dict(kind='profile', svg=base.with_suffix('.svg').read_text(encoding='utf-8'),
                   png=base.with_suffix('.png').read_bytes().hex(), width=float(width), height=float(height))
    record = dict(kind='profile', mode=mode, frame=frame, layout=layout, stamp=stamp, v=3 if full else 2,
                  caption=pg.levels_caption(host.item['name']) if mode == 'levels' else pg.irc_caption(host.item['name']))
    return payload, record


def orbital_asset(host, view):
    rgba = PO.asset(host.tab, view)['rgba']
    stream = io.BytesIO(); Image.fromarray(rgba).save(stream, format='PNG')
    return (dict(kind='orbital', png=stream.getvalue().hex(), width=140., height=140.*rgba.shape[0]/rgba.shape[1]),
            dict(kind='orbital', orbital=deepcopy(view)))


def stale(host, record):
    """Do the values or settings of an inserted profile differ from the current ones?"""
    v = record.get('v', 1)
    return record['stamp'] != profile_stamp(host, record['mode'], sections=v > 1, full=v > 2)


def composition_metadata(host, check_stamps=True):
    path = host.tab.pages.prof.get('composition')
    if not path: return None
    p = Path(path)
    meta_path = p.with_suffix('.elucida-drawing.json')
    if not p.exists() or not meta_path.exists(): return None  # not saved yet
    meta = json.loads(meta_path.read_text(encoding='utf-8'))
    if meta.get('source_sha') != fingerprint(p) or not p.with_suffix('.svg').is_file():
        raise ValueError(T('rp_composition_reopen'))
    meta['assets'] = asset_references(meta.get('assets', []))
    for ref in meta['assets']:
        record = host.tab.pages.prof.get('composition_assets', {}).get(ref['key'])
        if not record or record.get('kind') != ref['kind']:
            raise ValueError(T('rp_composition_missing_source'))
        if check_stamps and record['kind'] == 'profile' and stale(host, record):
            raise ValueError(T('rp_composition_stale'))
    return p, meta


def composition_blocks(host):
    info = composition_metadata(host)
    if not info: return None
    from elucida.tabs.other import word_image
    p, meta = info
    # A deliberately cleared canvas must not resurrect the old automatic plot.
    if not any(el.tag in ('n', 't', 'arrow', 'graphic', 'embeddedobject') for el in ET.parse(p).iter()): return []
    caption = composition_caption(host, meta)
    from elucida.app import path_style as PS
    from elucida.si import presets as PRE
    work = PRJ.work_dir(host.project_dir, 'composition')
    svg, facts = PS.styled(host, p.with_suffix('.svg'), meta, work)
    figure = word_image(svg, work, 'SI_composition')
    if facts: PRE.remember(figure[1], facts)                 # Schrift und Linien für die Prüfung der SI
    # Keep vector Word graphics and portable editable drawings side by side.
    cdx = p.with_suffix('.cdx')
    return [(*figure, str(cdx) if cdx.exists() else None), ('figcap', caption)]


def composition_caption(host, meta):
    """SI-Unterschrift der Komposition (HTML): eigene oder die der eingefügten Profile; dieselbe für SI und „Kopieren“."""
    captions = []
    for ref in meta.get('assets', []):
        rec = host.tab.pages.prof['composition_assets'][ref['key']]
        if rec.get('caption') and rec['caption'] not in captions: captions.append(rec['caption'])
    own = host.tab.pages.prof.get('composition_caption', '').strip()
    caption = html.escape(own) if own else ' '.join(captions) or html.escape(host.item['name'])
    if any(host.tab.pages.prof['composition_assets'][r['key']].get('layout', {}).get('mode') == 'schematic'
           and host.tab.pages.prof['composition_assets'][r['key']].get('mode') == 'levels' for r in meta.get('assets', [])):
        from elucida.tabs.diagram_layout import SCHEMATIC_NOTE
        caption += ' ' + SCHEMATIC_NOTE
    return caption


class CompositionDrawingEditor(DrawingEditor):
    """Fit the entire composition on load, including plots and orbital images."""
    backdrop = ('card', 8)                                  # sits in a card
    fit_view = True


class CompositionEditor(QWidget):
    def __init__(self, host, parent=None):
        super().__init__(parent)
        self.host = host
        self.workspace = parent                             # PathWorkspace: Seite „Rechendaten“ mit dem Energiediagramm
        self.view_editor = None
        from elucida.tabs.base import PAGE_INSET
        v = QVBoxLayout(self)                               # Seite wie rechts in den Tabs: Karte mit Zeichenfläche, darunter die Unterschrift
        v.setContentsMargins(*PAGE_INSET); v.setSpacing(STYLE.FORM_GAP)
        # Werkzeuge rechts neben den Reitern (PathWorkspace): die Höhe gehört dem Canvas (Nutzerwunsch), Hilfetext als Tooltip.
        self.tool_row = QWidget()
        row = QHBoxLayout(self.tool_row); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(4)
        self.actions = []
        insert = QPushButton(T('rp_insert'), objectName='barBtn')     # Leistenknöpfe BAR_H wie „Daten“ (ui.md)
        menu = QMenu(insert)
        menu.addAction(T('rp_insert_diagram'), self.insert_profile)
        self.act_orbital = menu.addAction(T('rp_insert_orbital'), self.add_orbital)
        menu.aboutToShow.connect(self.label_insert)          # P2-B7: der Menüpunkt nennt die gewählte 3D-Quelle
        insert.setMenu(menu); row.addWidget(insert); self.actions.append(insert)
        for key, fn, tip in [('rp_update_diagrams', self.update_profiles, None),
                             ('rp_edit_figure', self.edit_selected, 'rp_edit_selected_target')]:   # V9: Ziel nennen
            button = QPushButton(T(key), objectName='barBtn')
            if tip: button.setToolTip(T(tip))
            button.clicked.connect(fn); row.addWidget(button); self.actions.append(button)
        # 3D-Quelle als Menü statt Feld fester Breite (Entwurf): die Auswahl gilt für „3D-/Orbitalansicht einfügen“
        self.sources = QComboBox(self); self.sources.hide()
        source = QPushButton(T('rp_view_source'), objectName='barBtn'); source.setMenu(QMenu(source))
        source.menu().aboutToShow.connect(self.fill_sources); row.addWidget(source)
        insert.setToolTip(T('rp_composition_hint'))
        self.editor = CompositionDrawingEditor(self, scheme_actions=False)
        self.editor.subject = lambda: (T('draw_access_path'),)
        self.editor.set_canvas_dark(host.canvas_is_dark())
        self.editor.action_bar.hide()                       # Zeichenbefehle im Menü „⋯“ der Werkzeugzeile
        menu_ = self.editor.more_menu
        first = menu_.actions()[0]
        for cmd, key_, symbol in TOOLS:
            act = menu_.addAction(STYLE.icon(symbol), T(key_), lambda c=cmd: self.editor.command(c))
            menu_.removeAction(act)
            menu_.insertAction(first, act)
        self.frame = menu_.addAction(T('rp_show_diagram_frame')); self.frame.setCheckable(True)
        self.frame.triggered.connect(self.frame_clicked); menu_.aboutToShow.connect(self.show_frame)
        menu_.removeAction(self.frame); menu_.insertAction(first, self.frame)
        menu_.insertSeparator(first)
        more_ = QPushButton(objectName='barBtn'); more_.setIcon(STYLE.icon('more', lone=True)); more_.setMenu(menu_); row.addWidget(more_)
        # Meldungen als Einblendung (rules/ui.md), keine ständige Zeile unter dem Canvas
        self.editor.status.hide(); self.editor.status.changed.connect(self.notify)
        self.views = QStackedWidget(); self.views.addWidget(self.editor)
        card = QFrame(objectName='card')
        cv = QVBoxLayout(card); cv.setContentsMargins(*[STYLE.FORM_GAP] * 4); cv.addWidget(self.views)
        v.addWidget(card, 1)
        # SI-Unterschrift: Zeile an den Kanten der Karte, Beschriftung (LABEL_W) und Feld wie in den Formularen, daneben
        # „Kopieren“ der fertigen Unterschrift (eigene oder die der eingefügten Profile)
        cap_row = QWidget()
        row = QHBoxLayout(cap_row); row.setContentsMargins(0, 0, 0, 0); row.setSpacing(STYLE.FORM_GAP); v.addWidget(cap_row)
        label = QLabel(T('rp_composition_caption')); label.setProperty('formlabel', True); row.addWidget(label)
        label.setFixedWidth(STYLE.LABEL_W)
        # QLineEdit, nicht ChemEdit: die SI schreibt diesen Text unverändert (html.escape), H₂O im Feld wäre H2O in Word
        self.caption = QLineEdit(host.tab.pages.prof.get('composition_caption', ''))
        self.caption.setPlaceholderText(T('rp_caption_auto'))
        self.caption.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.caption.editingFinished.connect(self.save_caption); row.addWidget(self.caption, 1)
        label.setBuddy(self.caption)
        self.btn_copy = STYLE.copy_button(T('p13p_copy_caption_tip'))
        self.btn_copy.clicked.connect(self.copy_caption)
        row.addWidget(self.btn_copy)
        STYLE.field_heights(cap_row)                        # Feld und Knopf CONTROL_H, auch nach dem Umhängen (fieldh)
        path = host.tab.pages.prof.get('composition')
        self._auto_pending = False
        try:                                                # noch unberührte Vorlage (vor dem Einsetzen geschlossen): neu
            self._auto_pending = bool(path) and Path(path).read_text(encoding='utf-8') == PRJ.EMPTY_CDXML
        except OSError:
            pass
        if not path:
            path = str(host.project_dir / PRJ.STRUCTURES / 'reaction_path.cdxml')
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            # Do not overwrite an existing canvas after an interrupted state save.
            if not Path(path).exists():
                Path(path).write_text(PRJ.EMPTY_CDXML, encoding='utf-8')
                self._auto_pending = True                   # neue Zeichenfläche: Energieprofil von selbst einsetzen
            host.tab.pages.prof['composition'] = path
            host.save()
        self.editor.open_path(path)
        self.refresh_sources()
        self._auto_timer = QTimer(self, interval=300)
        self._auto_timer.timeout.connect(self.auto_profile)
        if self._auto_pending: self._auto_timer.start()

    def auto_profile(self):
        """Neue Zeichenfläche eines Pfads mit Rechendaten: das Energieprofil steht von selbst darauf (Nutzerhinweis
        2026-11-13: die leere Fläche des Beispielpfads wirkte wie ein Fehler). Ohne Daten bleibt sie leer und der
        Versuch offen, bis die Seite wieder gezeigt wird (PathWorkspace.tab_changed); nie auf einer Fläche, die es
        schon gab."""
        if not self._auto_pending or not isValid(self):
            return self._auto_timer.stop()
        if not (self.editor.ready and self.editor.path and self.isVisible()):
            return                                          # Editor lädt noch
        self._auto_timer.stop()
        try:
            payload, record = self.profile()
        except Exception:
            return                                          # noch keine Rechendaten: später erneut
        self._auto_pending = False
        self.put(payload, record)

    def notify(self, text):
        # Gespeichert/ungespeichert/speichert wechseln ständig (Autosave): nur Hinweise und Fehler einblenden
        if text and text not in (self.editor.saved_message, T('draw_unsaved'), T('draw_saving')):
            self.host.owner.statusBar().showMessage(text, 8000)

    def label_insert(self):
        self.refresh_sources()
        src = self.sources.currentText()
        self.act_orbital.setText(T('rp_insert_orbital_src', src=src) if src else T('rp_insert_orbital'))

    def fill_sources(self):
        self.refresh_sources()
        menu = self.sender(); menu.clear()
        for i in range(self.sources.count()):
            act = menu.addAction(self.sources.itemText(i), lambda i=i: self.sources.setCurrentIndex(i))
            act.setCheckable(True); act.setChecked(i == self.sources.currentIndex())
        if not self.sources.count():
            menu.addAction(T('rp_load_view_source')).setEnabled(False)

    def save_caption(self):
        if not self.caption.isModified(): return            # nur nach einer Eingabe speichern
        self.host.tab.pages.prof['composition_caption'] = self.caption.text()
        self.caption.setModified(False)
        self.host.save()

    def copy_caption(self):
        from PySide6.QtWidgets import QApplication
        self.save_caption()
        try:                                                # eigene Unterschrift hängt nicht vom Stand der Profile ab
            own = self.host.tab.pages.prof.get('composition_caption', '').strip()
            info = composition_metadata(self.host, check_stamps=not own)
            text = html.unescape(re.sub(r"<[^>]+>", "", composition_caption(self.host, info[1]))) if info else ""
        except Exception as ex:
            return self.host.error(str(ex))
        if text: QApplication.clipboard().setText(text)
        self.host.owner.statusBar().showMessage(T("si_caption_copied") if text else T("si_caption_none"), 6000)

    def put(self, payload, record, target=None):
        self._auto_pending = False                          # der Nutzer hat selbst etwas eingesetzt
        key = uuid.uuid4().hex
        # Immutable revisions: an older state of the file still finds the settings of its image.
        self.host.tab.pages.prof.setdefault('composition_assets', {})[key] = record
        if not self.host.save(): return
        payload['key'] = key
        shape = self.editor._js(f'window.elucida.putAsset({json.dumps(payload)}, {json.dumps(target) if target is not None else "undefined"})')
        if not self.editor.save_sync(): return
        if target is None: self.editor.command('zoom_fit')
        return shape

    def require_ready(self):
        if not self.editor.ready or not self.editor.path:
            raise ValueError(T('draw_loading'))

    def profile(self):
        """Das Profil, wie „Rechendaten“ es zeigt: Stil, Lage der Stufen und Labels. Früher ohne, erst „Profile
        aktualisieren“ holte sie nach, und nichts wies darauf hin."""
        pages = self.host.tab.pages
        full = getattr(getattr(self, 'workspace', None), 'FULL', False)        # neue Oberfläche: das Diagramm, wie seine Seite es zeigt
        frame, layout = pages.style_of(pages.prof['mode'], dict(frame=full or self.frame.isChecked()))
        return profile_asset(self.host, pages.prof['mode'], frame, layout, full)

    def show_frame(self):
        """Hat das Profil einen eigenen Stil, gilt dessen Rahmen: der Haken im Menü zeigt ihn."""
        pages = self.host.tab.pages
        self.frame.setChecked(pages.style_of(pages.prof['mode'], dict(frame=self.frame.isChecked()))[0])

    def frame_clicked(self, on):
        pages = self.host.tab.pages
        if 'frame' in (pages.prof.get(pages.layout_key()) or {}):
            pages.sync_style()
            pages.cb_frame.setChecked(on)                   # speichert wie auf der Seite Rechendaten

    def insert_profile(self):
        try:
            self.require_ready()
            self.put(*self.profile())
        except Exception as ex: self.host.error(str(ex))

    def update_profiles(self):
        try:
            self.require_ready()
            for ref in self.editor._js('window.elucida.assets()'):
                if ref['kind'] != 'profile': continue
                rec = self.host.tab.pages.prof.get('composition_assets', {}).get(ref['key'])
                if not rec: raise ValueError(T('rp_composition_missing_source'))
                self._renew(rec, ref)
        except Exception as ex: self.host.error(str(ex))

    def _renew(self, rec, ref):
        payload, record = profile_asset(self.host, rec['mode'], *self.host.tab.pages.style_of(rec['mode'], rec), rec.get('v', 1) > 2)
        self.put(payload, record, ref['shapeId'])

    def any_stale(self):
        try:
            recs = self.host.tab.pages.prof.get('composition_assets', {})
            return self.editor.ready and any(recs.get(r['key'], {}).get('kind') == 'profile' and stale(self.host, recs[r['key']])
                                             for r in self.editor._js('window.elucida.assets()'))
        except Exception:
            return False

    def sync_profiles(self):
        """Eingefügte Profile, deren Werte oder Stil sich geändert haben, neu zeichnen. -> alles auf dem Stand? (Der Editor lädt
        noch oder das Profil hat gerade keinen Wert: nein, der Export sagt dann warum)"""
        if self.view_editor or not (isValid(self) and self.editor.ready and self.editor.path):
            return False
        try:
            for ref in self.editor._js('window.elucida.assets()'):
                rec = self.host.tab.pages.prof.get('composition_assets', {}).get(ref['key'])
                if rec and rec['kind'] == 'profile' and stale(self.host, rec):
                    self._renew(rec, ref)
            return True
        except Exception:
            return False

    def add_orbital(self):
        try:
            self.require_ready()
            self.refresh_sources()
            source = self.sources.currentData()
            if not source: raise ValueError(T('rp_load_view_source'))
            uid, k = source
            e = next(e for e in self.host.tab.entries() if e['uid'] == uid)
            self.edit_view(PO.snapshot(self.host.tab, e, k))
        except Exception as ex: self.host.error(str(ex))

    def refresh_sources(self):
        selected = self.sources.currentData()
        self.sources.clear()
        for e in self.host.tab.entries():
            self.sources.addItem(f"{e.get('name', '')} · {T('rp_geometry_only')}", [e['uid'], None])
            for k, orb in enumerate(e.get('orbitals', [])):
                self.sources.addItem(f"{e.get('name', '')} · {self.host.tab.orb_name(e, orb)}", [e['uid'], k])
        idx = self.sources.findData(selected)
        if idx >= 0: self.sources.setCurrentIndex(idx)

    def edit_view(self, view, target=None):
        if self.view_editor: return
        dialog = PO.OrbitalViewDialog(self.host.tab, view)
        # Reuse the existing view controls as an embedded page, never as a window.
        dialog.setParent(self.views); dialog.setWindowFlags(Qt.Widget)
        self.view_editor, self.view_target = dialog, target
        dialog.buttons.button(QDialogButtonBox.Ok).setText(T('rp_apply_view'))
        ok_ = dialog.buttons.button(QDialogButtonBox.Ok)     # blau bleibt „Profil exportieren“ (ui.md); als Seite kein
        ok_.setAutoDefault(False); ok_.setDefault(False)     # Standardknopf eines Dialogs (das Stylesheet färbt ihn sonst)
        STYLE.set_accent(ok_, False)
        dialog.buttons.button(QDialogButtonBox.Cancel).setText(T('cancel'))
        # QDialogButtonBox macht beim Anzeigen den ersten Annehmen-Knopf zum Standardknopf (im Dialog blau), außer es gibt
        # schon einen: ein verborgener Standardknopf statt eines Python-Event-Filters (Windows-CI, CLAUDE.md)
        dummy_ = QPushButton(dialog); dummy_.setAutoDefault(False); dummy_.setDefault(True); dummy_.hide()
        dialog.finished.connect(self.finish_view)
        self.views.addWidget(dialog); self.views.setCurrentWidget(dialog)
        for button in self.actions: button.setEnabled(False)

    def finish_view(self, result):
        dialog = self.view_editor
        if dialog is None: return True
        if result == QDialog.Accepted:
            if not dialog.buttons.button(QDialogButtonBox.Ok).isEnabled(): return False
            try:
                if self.put(*orbital_asset(self.host, dialog.data), target=self.view_target) is None: return False
            except Exception as ex:
                dialog.error.setText(str(ex)); dialog.show(); return False
        if dialog.dragger: dialog.dragger.disconnect()
        self.view_editor = None
        self.views.setCurrentWidget(self.editor); self.views.removeWidget(dialog); dialog.deleteLater()
        for button in self.actions: button.setEnabled(True)
        return True

    def edit_selected(self):
        try:
            self.require_ready()
            ref = self.editor.selected_asset()
            if not ref: raise ValueError(T('rp_select_figure'))
            self.edit_asset(ref['key'], ref['shapeId'])
        except Exception as ex: self.host.error(str(ex))

    def edit_asset(self, key, shape_id):
        try:
            rec = self.host.tab.pages.prof.get('composition_assets', {}).get(key)
            if not rec: raise ValueError(T('rp_composition_missing_source'))
            if rec['kind'] == 'orbital': self.edit_view(rec['orbital'], shape_id)
            else:
                self.edit_diagram(rec, shape_id)
        except Exception as ex: self.host.error(str(ex))

    def edit_diagram(self, rec, target):
        """Lage, Breite und Farbe der Plateaus und der Stil gehören zum Profil: auf dessen Seite einstellen, dann
        „Profile aktualisieren“ (früher eigener Layout-Editor mit Übernehmen/Abbrechen)."""
        if self.view_editor: return
        if hasattr(self.workspace, 'show_diagram'):
            return self.workspace.show_diagram()
        self.workspace.tabs.setCurrentWidget(self.workspace.calc_page)
        self.host.owner.statusBar().showMessage(T('rp_edit_in_calc'), 8000)   # V9: der Wechsel nennt sein Ziel

    def save(self):
        if not self.finish_view(QDialog.Accepted): return False
        self.save_caption()
        return not self.editor.dirty or self.editor.save_sync()

    def export(self, place=True):
        if not self.save(): return []
        info = composition_metadata(self.host)
        if not info: raise ValueError(T('dft_prof_empty'))
        from elucida.core.images import open_mupdf
        p, meta = info
        from elucida.app import path_style as PS
        from elucida.core.uvvis import safe_name
        from elucida.si import presets as PRE
        base = PRJ.staging(self.host.project_dir, 'composition') / PRJ.no_device(PRJ.short_name(safe_name(self.host.item['name'])))
        # Formate wie in den Tabs aus „Größe und Formate“ des Pfads (fmt, Vorgabe alle drei = die bisherigen Dateien);
        # CDXML/CDX immer: die bearbeitbare Quelle der Komposition
        fmt = self.host.tab.fmt()
        fmts = [e for e in ('pdf', 'svg', 'png') if fmt.get(e)] or ['pdf']
        files = []
        # Im Bildstil der SI: Bild mit neu gezeichneten Diagrammen; CDXML/CDX bleiben die gespeicherte Zeichnung
        svg, facts = PS.styled(self.host, p.with_suffix('.svg'), meta, PRJ.work_dir(self.host.project_dir, 'composition'))
        for ext in ('.svg', '.cdxml', '.cdx'):
            if ext == '.svg' and 'svg' not in fmts: continue
            target = PRJ.with_ext(base, ext); shutil.copy2(svg if ext == '.svg' else p.with_suffix(ext), target); files.append(target)
        with open_mupdf(svg) as drawing:
            for ext in [e for e in fmts if e == 'png'] + PRE.more_formats(PRE.active()):
                target = PRJ.with_ext(base, '.' + ext)
                pix = drawing[0].get_pixmap(dpi=PS.dpi(PRE.active(), facts), alpha=False)
                if ext == 'png': pix.save(str(target))
                else:
                    Image.frombytes('RGB', (pix.width, pix.height), pix.samples).save(target, compression='tiff_lzw', dpi=(pix.xres, pix.yres))
                files.append(target)
            if 'pdf' in fmts:
                PRJ.with_ext(base, '.pdf').write_bytes(drawing.convert_to_pdf())
                files.append(PRJ.with_ext(base, '.pdf'))
        return self.host.place_exports(files) if place else files    # alle oder keine (offene Datei)
