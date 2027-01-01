"""Host of the drawing editor (ReShiki, frontend/reshiki). Files and clipboard are owned by Qt, never by arbitrary JS paths."""
from __future__ import annotations

import base64
import functools
import hashlib
import http.server
import json
import math
import os
import re
from pathlib import Path
import shutil
import sys
import threading
import time
import uuid
import weakref
import xml.etree.ElementTree as ET

from PySide6.QtCore import QObject, Signal, Slot, QUrl, QTimer, QEventLoop, QEvent, Qt, QFile, QIODevice
from shiboken6 import delete, isValid
from PySide6.QtGui import QAction, QColor, QKeyEvent, QKeySequence
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QMessageBox, QDialog, QApplication, QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox, QMenu, QFileDialog, QMainWindow, QScrollArea
from elucida import ROOT, replace_file
from elucida.app import style as STYLE
from elucida.app.i18n import T

MAX_BYTES = 32 * 1024 * 1024
BACKUP_DIR, BACKUP_KEEP, BACKUP_GAP_S = '.editor-backups', 20, 300
EDITOR = 'reshiki'  # sidecar: which editor wrote the file
DRAWING_VERSION = 3  # Regenerate old SI previews: filtered drawing and positioned text runs.
_SERVER = None
# Objects of a CDXML file that a drawing must keep; anything fewer after reading protects the original.
_KEPT = ('n', 'b', 'arrow', 'embeddedobject', 'curve', 'stoichiometrygrid', 'spectrum', 'tlcplate', 'table', 'bracketedgroup')
# The converter's remarks about chemistry it kept but cannot analyse; every other remark means something was changed.
_REMARKS = ('Attachment targets retained', 'Drawing imported; chemical assignments need review')
# Keys of the editor that open, save or close drawings: files belong to Elucida, a second drawing in the editor would be
# saved over the first. The command search offers the same, so it stays closed as well.
_FILE_KEYS = {(Qt.ControlModifier, k) for k in (Qt.Key_N, Qt.Key_O, Qt.Key_W, Qt.Key_T, Qt.Key_K, Qt.Key_P)} | {
    (Qt.ControlModifier | Qt.ShiftModifier, k) for k in (Qt.Key_N, Qt.Key_O, Qt.Key_S, Qt.Key_T, Qt.Key_W)} | {
    (Qt.AltModifier, k) for k in (Qt.Key_N, Qt.Key_W, Qt.Key_T)}
# Commands of our tool row that the editor only offers as keys
_KEYS = {'undo': (Qt.Key_Z, Qt.ControlModifier), 'redo': (Qt.Key_Z, Qt.ControlModifier | Qt.ShiftModifier),
         'clean_up': (Qt.Key_K, Qt.ControlModifier | Qt.ShiftModifier), 'name_to_structure': (Qt.Key_I, Qt.ControlModifier),
         'copy': (Qt.Key_C, Qt.ControlModifier), 'paste': (Qt.Key_V, Qt.ControlModifier)}
# macOS: the page itself presses these keys. Of the key events from Qt the editor there understands Command alone, not with
# Shift (tried on a Mac runner, 2.0.1). Copy and paste need real key events for the clipboard.
_PAGE_KEYS = {'undo': 'C-z', 'redo': 'C-S-z', 'clean_up': 'C-S-k', 'name_to_structure': 'C-i'} if sys.platform == 'darwin' else {}


def _contents(root):
    """Objects of a drawing for the comparison before/after reading. ChemDraw writes an old twin of every new arrow
    (`SupersededBy`), atom labels are no free texts."""
    out = dict.fromkeys(_KEPT, 0)
    out['text'] = 0
    def walk(el, atom):
        for child in el:
            if child.get('SupersededBy'):
                continue
            tag = child.tag
            if tag in out:
                out[tag] += 1
            elif tag == 't' and not atom:
                out['text'] += 1
            elif tag == 'graphic' and child.get('ArrowType', 'NoHead') != 'NoHead':
                out['arrow'] += 1
            walk(child, atom or tag == 'n')
    walk(root, False)
    return out


def losses(text, answer):
    """What the editor would drop or replace: its own remarks and every object missing after a round trip."""
    lost = [w for w in answer.get('warnings') or [] if not w.startswith(_REMARKS)]
    if answer.get('cdxml'):
        before, after = (_contents(ET.fromstring(x)) for x in (text, answer['cdxml']))
        lost += [f'{k}: {n} > {after[k]}' for k, n in before.items() if after[k] < n]
    return lost


def fingerprint(path):
    p = Path(path)
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def asset_references(value):
    """Accept only bounded references, never file paths from the drawing host."""
    if not isinstance(value, list) or len(value) > 10000:
        raise ValueError('Invalid figure metadata')
    ids = set()
    for ref in value:
        if (not isinstance(ref, dict) or type(ref.get('shapeId')) is not int
                or not 0 <= ref['shapeId'] < 2**53 or ref['shapeId'] in ids
                or not isinstance(ref.get('key'), str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,80}', ref['key'])
                or ref.get('kind') not in ('profile', 'orbital')):
            raise ValueError('Invalid figure reference')
        ids.add(ref['shapeId'])
    # sha: the picture this record belongs to; svg: the figure as vectors, for later exports
    return [dict(shapeId=r['shapeId'], key=r['key'], kind=r['kind'],
                 **({'sha': r['sha']} if re.fullmatch(r'[0-9a-f]{64}', str(r.get('sha') or '')) else {}),
                 **({'svg': r['svg']} if isinstance(r.get('svg'), str) and len(r['svg']) <= MAX_BYTES
                    and '<!ENTITY' not in r['svg'].upper() else {})) for r in value]


def save_bundle(path, bundle, expected):
    """Validate first; retain a complete previous generation, then publish CDXML last.

    Each file is replaced atomically. The backup allows recovery if the process dies between replaces.
    External changes are rejected rather than overwritten. SVG/CDX are newer than CDXML for Elucida's cache.
    """
    path = Path(path)
    if path.suffix.lower() != '.cdxml':
        raise ValueError(T('draw_invalid'))
    if fingerprint(path) != expected:
        raise ValueError(T('draw_conflict'))
    xml, svg = bundle['cdxml'], bundle['svg']
    if not isinstance(xml, str) or not isinstance(svg, str) or max(len(xml), len(svg)) > MAX_BYTES:
        raise ValueError(T('draw_too_large'))
    if '<!ENTITY' in xml.upper() or '<!ENTITY' in svg.upper():
        raise ValueError(T('draw_invalid'))
    if ET.fromstring(xml).tag != 'CDXML' or ET.fromstring(svg).tag.split('}')[-1] != 'svg':
        raise ValueError(T('draw_invalid'))
    cdx = base64.b64decode(bundle['cdx'], validate=True)
    if not cdx.startswith(b'VjCD0100') or len(cdx) > MAX_BYTES:
        raise ValueError(T('draw_invalid'))
    reagents = bundle.get('reagents', [])
    if not isinstance(reagents, list) or len(reagents) > 10000:
        raise ValueError('Invalid reagent metadata')
    assets = asset_references(bundle.get('assets', []))
    payload = {'.cdxml': xml.encode(), '.svg': svg.encode(), '.cdx': cdx,
               '.elucida-drawing.json': json.dumps({'version': DRAWING_VERSION, 'editor': EDITOR, 'reagents': reagents, 'si': bundle.get('si'), 'tables': bundle.get('tables', []), 'assets': assets, 'source_sha': hashlib.sha256(xml.encode()).hexdigest()}, ensure_ascii=False).encode()}
    path.parent.mkdir(parents=True, exist_ok=True)
    backup = path.parent / BACKUP_DIR / (path.stem + '-' + time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:6])
    backup.mkdir(parents=True)
    for ext in (*payload, '.pdf', '.png', '.emf'):
        p = path.with_suffix(ext)
        if p.exists():
            shutil.copy2(p, backup / p.name)
    _keep_original(path, backup)
    temp = {}
    published = []
    try:
        for ext, content in payload.items():
            target = path.with_suffix(ext)
            p = target.with_name(target.name + '.' + uuid.uuid4().hex + '.tmp')
            with p.open('wb') as f:
                f.write(content); f.flush(); os.fsync(f.fileno())
            temp[ext] = p
        if fingerprint(path) != expected:
            raise ValueError(T('draw_conflict'))
        for ext in ('.svg', '.cdx', '.elucida-drawing.json', '.cdxml'):
            replace_file(temp[ext], path.with_suffix(ext))
            published.append(ext)
        stamp = path.stat().st_mtime_ns
        for ext in ('.svg', '.cdx'):
            os.utime(path.with_suffix(ext), ns=(stamp, stamp))
        # Older renderings must never override the newly exported SVG.
        for ext in ('.pdf', '.png', '.emf'):
            p = path.with_suffix(ext)
            if p.exists():
                os.utime(p, ns=(max(0, stamp-2_000_000_000), max(0, stamp-2_000_000_000)))
    except Exception:
        # Restore any files already published if a later replace fails (e.g. a locked CDXML).
        for ext in reversed(published):
            target = path.with_suffix(ext)
            previous = backup / target.name
            if previous.exists():
                recovery = target.with_name(target.name + '.recover.tmp')
                shutil.copy2(previous, recovery)
                replace_file(recovery, target)
            else:
                target.unlink(missing_ok=True)
        raise
    finally:
        for p in temp.values():
            p.unlink(missing_ok=True)
    _thin_backups(backup)
    return fingerprint(path)


def _keep_original(path, backup):
    """The last state another program (ChemDraw, the former editor) wrote stays for good; the history is thinned."""
    keep = path.parent / BACKUP_DIR / (path.stem + '-original')
    if keep.exists() or not path.exists():
        return
    from elucida.app.project import cdxml_has_content
    try:
        written = json.loads(path.with_suffix('.elucida-drawing.json').read_text(encoding='utf-8')).get('editor')
    except (OSError, ValueError, AttributeError):
        written = None
    if written != EDITOR and cdxml_has_content(path):
        shutil.copytree(backup, keep)


def _thin_backups(newest):
    """Every save needs a rollback copy, the history does not: 1 s autosave would fill the project folder."""
    stem = newest.name.rsplit('-', 3)[0]
    same = sorted(p for p in newest.parent.iterdir() if p.is_dir() and p != newest
                  and re.fullmatch(re.escape(stem) + r'-\d{8}-\d{6}-[0-9a-f]{6}', p.name))
    if not any(newest.iterdir()) or same and newest.stat().st_mtime - same[-1].stat().st_mtime < BACKUP_GAP_S:
        shutil.rmtree(newest, ignore_errors=True)
    for p in same[:-BACKUP_KEEP]:
        shutil.rmtree(p, ignore_errors=True)


class _Assets(http.server.SimpleHTTPRequestHandler):
    # Windows reads MIME types from the registry; text/plain there blanks the editor (module scripts).
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      '.js': 'text/javascript', '.mjs': 'text/javascript', '.wasm': 'application/wasm'}

    def translate_path(self, path):
        if path.split('?')[0] == '/inter.woff2':       # interface font, shared with the application
            return str(ROOT / 'assets' / 'fonts' / 'InterVariable.woff2')
        return super().translate_path(path)

    def log_message(self, *_):
        pass

    def copyfile(self, source, outputfile):
        try:
            outputfile.write(source.read())   # one send: small chunks wait for the GIL while the GUI thread is busy
        except ConnectionError:
            pass  # WebEngine cancels pending asset reads when the editor closes.

    def list_directory(self, path):
        self.send_error(403)
        return None


class _AssetServer(http.server.ThreadingHTTPServer):
    # Default backlog is 5: two editors starting together dropped requests, and a lost script left an editor dead.
    request_queue_size = 256
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], ConnectionError):   # Editor beim Laden geschlossen
            super().handle_error(request, client_address)


def asset_url(dark=False, convert=False, backdrop='window', radius=12):
    """dark: canvas colour (the panels follow the app's design). convert: page without a canvas, only files and prediction.
    backdrop, radius: colour role behind the round corners and their size."""
    global _SERVER
    folder = ROOT / 'assets' / 'reshiki'
    if not (folder / 'embedded.html').exists():
        raise RuntimeError(T('draw_build_missing'))
    if _SERVER is None:
        _SERVER = _AssetServer(('127.0.0.1', 0), functools.partial(_Assets, directory=str(folder)))
        threading.Thread(target=_SERVER.serve_forever, daemon=True).start()
    return (f'http://127.0.0.1:{_SERVER.server_port}/embedded.html?ui={STYLE._mode}&canvas={"dark" if dark else "light"}'
            f'&page={STYLE.colors()[backdrop][1:]}&line={STYLE.colors()["border"][1:]}&radius={radius}'
            + ('&convert' if convert else ''))


_WEB_CLASSES = []


def _web_classes():
    """Created once, not per editor. Lazy, WebEngine is a heavy import."""
    if not _WEB_CLASSES:
        from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineUrlRequestInterceptor

        class LocalOnly(QWebEngineUrlRequestInterceptor):
            def __init__(self, port, parent):
                super().__init__(parent)
                self.port = port

            def interceptRequest(self, info):
                u = info.requestUrl()
                allow = u.scheme() in ('qrc', 'data', 'blob') or (u.scheme() == 'http' and u.host() == '127.0.0.1' and u.port() == self.port)
                info.block(not allow)

        class Page(QWebEnginePage):
            def __init__(self, port, profile, parent):
                super().__init__(profile, parent)
                self.port = port

            def acceptNavigationRequest(self, u, kind, main):
                return not main or (u.host() == '127.0.0.1' and u.port() == self.port and u.path() == '/embedded.html')

            def javaScriptConsoleMessage(self, level, message, line, source):
                if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
                    print(f'Drawing JS: {message} ({line})')

        _WEB_CLASSES.extend((LocalOnly, Page))
    return _WEB_CLASSES


class Bridge(QObject):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner

    @Slot(bool)
    def state(self, dirty):
        self.owner.dirty = dirty
        self.owner.status.setText(T('draw_lossy') if self.owner.lossy else T('draw_unsaved') if dirty else self.owner.saved_message)
        if dirty:
            self.owner.autosave.start()
        else:
            self.owner.autosave.stop()
        # JavaScript has finished acknowledging the saved revision. Deliver the
        # saved data in this dialog's event loop, not through an unbound timer.
        self.owner.notify_saved()

    @Slot(int, str)
    def reply(self, job, raw):
        done = self.owner._jobs.pop(job, None)
        if done:
            done(raw)

    @Slot(str, str, result=str)
    def call(self, method, raw):
        try:
            if len(raw) > MAX_BYTES * 4:
                raise ValueError('Message too large')
            data = json.loads(raw)
            if method == 'save':
                if self.owner._saving:
                    raise RuntimeError(T('draw_saving'))
                self.owner.persist(data)
                value = True
            elif method == 'copy':
                from elucida.app.drawing_clipboard import copy_drawing
                value = copy_drawing(data)
            elif method == 'prediction':                       # NMR-Vorhersage (nmr_compare.Predictor)
                QTimer.singleShot(0, self.owner, lambda: self.owner.predicted.emit(data if isinstance(data, dict) else {}))
                value = True
            elif method == 'leave':                            # the menu row that names F6
                QTimer.singleShot(0, self.owner, self.owner.leave)
                value = True
            elif method == 'lost':                             # graphics driver restarted
                QTimer.singleShot(200, self.owner, self.owner.restore_canvas)
                value = True
            else:
                raise ValueError('Unsupported editor command')
            return json.dumps({'value': value})
        except Exception as ex:
            return json.dumps({'error': str(ex)})


class DrawingShortcutScope(QObject):
    """Keep host actions clickable but give their keyboard combinations to the drawing editor.

    One coordinator also handles switching between embedded and
    compound editors without restoring another editor's suspended keys.
    """
    def __init__(self, app):
        super().__init__(app)
        self.root = None
        self.views = weakref.WeakSet()
        self.saved = None
        QApplication.instance().focusChanged.connect(self.refresh)

    def register(self, view):
        self.views.add(view)
        self.refresh()

    def refresh(self, *_):
        focus = QApplication.focusWidget()
        root = None
        if focus:
            for view in list(self.views):
                try:
                    if focus == view or view.isAncestorOf(focus):
                        root = view
                        while root.parentWidget() is not None:
                            root = root.parentWidget()
                        break
                except RuntimeError:
                    self.views.discard(view)
        if self.saved is not None and root != self.root:
            saved, self.saved = self.saved, None
            for action, shortcuts in saved:
                try:
                    action.setShortcuts(shortcuts)
                except RuntimeError:
                    pass  # Host menus may have been rebuilt while focus changed.
        self.root = root
        if root is not None and self.saved is None:
            self.saved = []
            for action in root.findChildren(QAction):
                shortcuts = action.shortcuts()
                if shortcuts:
                    self.saved.append((action, shortcuts))
                    action.setShortcuts([])



# Command, text, symbol of our tool row. The editor's own header stays hidden: its files, tabs and name belong to Elucida.
TOOLS = (('undo', 'draw_undo', 'undo'), ('redo', 'draw_redo', 'redo'), ('check_structure', 'draw_check', 'open_check'),
         ('clean_up', 'draw_cleanup', 'wand'), ('name_to_structure', 'draw_name', 'type'), ('zoom_fit', 'draw_fit', 'fit'),
         ('panel', 'draw_panel', 'panel'))
LONE = ('undo', 'redo', 'zoom_fit', 'panel')


class StatusLabel(QLabel):
    """State of the editor. A host with a toast hides the line and shows `changed` there."""
    changed = Signal(str)

    def setText(self, text):
        super().setText(text)
        self.changed.emit(text)


class DrawingEditor(QWidget):
    saved = Signal(str)
    import_requested = Signal()
    external_requested = Signal()
    remove_requested = Signal()
    predicted = Signal(object)                              # Antwort von window.elucida.predict (Token, Wert, Fehler)
    backdrop = ('window', 12)                               # colour role behind the round corners, radius
    fit_view = False                                        # True: show the whole drawing, however large
    subject = None                                          # callable of the host: what is drawn (compound, formula)

    def __init__(self, parent=None, *, scheme_actions=True, draft=False, convert=False):
        super().__init__(parent)
        self.path = None
        self.expected = None
        self.lossy = []
        self.editable = False                               # canvas runs (needs WebGL 2)
        self.convert_only = convert                         # hidden helper: files and prediction, no canvas
        self._jobs, self._job, self._sending = {}, 0, False
        self.dirty = False
        self.ready = False
        self._saving = False
        self._pending = None
        self._saved_pending = None
        self._unplaced = self._anchored = False
        self.top_third = scheme_actions                     # reaction scheme: upper third, room for the table below
        self.canvas_dark = False
        self.saved_message = T('draw_draft_saved' if draft else 'draw_saved')
        self.export_directory = None
        self.autosave = QTimer(self, singleShot=True, interval=1000)
        self.autosave.timeout.connect(lambda: self.save_sync(quiet=True) if self.dirty else None)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.action_bar = QWidget()
        bar = QHBoxLayout(self.action_bar)
        bar.setContentsMargins(0, 0, 0, 0)
        bar.setSpacing(6)
        self.tools = {}
        for command, label, symbol in TOOLS:
            b = self.tools[command] = QPushButton('' if command in LONE else T(label), objectName='barBtn')
            b.setIcon(STYLE.icon(symbol, lone=command in LONE))
            b.setToolTip(T(label + '_tip'))
            b.setAccessibleName(T(label))
            if command in LONE:
                b.setFixedWidth(STYLE.BAR_H + 6)
            b.clicked.connect(lambda _=False, c=command: self.command(c))
            if command == 'panel':
                bar.addStretch(1)
            bar.addWidget(b)
        more = QPushButton(objectName='barBtn')
        more.setIcon(STYLE.icon('more', lone=True))
        more.setToolTip(T('draw_files'))
        more.setAccessibleName(T('draw_files'))
        menu = QMenu(more)
        if scheme_actions:
            menu.addAction(T('syn_scheme_pick'), self.import_requested.emit)
        menu.addAction(T('draw_export_files'), self.export_files)
        menu.addAction(T('chemdraw_edit'), lambda: self.external_requested.emit() if self.save_sync() else None)
        if scheme_actions:
            menu.addSeparator()
            menu.addAction(T('remove'), self.remove_requested.emit)
        more.setMenu(menu)
        self.more_menu = menu
        bar.addWidget(more)
        for b in (*self.tools.values(), more):
            b.setAutoDefault(False)                         # in a dialog the first button would turn blue and take Enter
        lay.addWidget(self.action_bar)
        self.status = StatusLabel(T('draw_loading'))
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        try:
            from PySide6.QtWebEngineWidgets import QWebEngineView
            from PySide6.QtWebEngineCore import QWebEngineProfile, QWebEngineScript
            from PySide6.QtWebChannel import QWebChannel
            url = self._url = asset_url(False, convert, *self.backdrop)
            port = QUrl(url).port()

            LocalOnly, Page = _web_classes()
            self.profile = QWebEngineProfile(self)
            self.interceptor = LocalOnly(port, self.profile)
            self.profile.setUrlRequestInterceptor(self.interceptor)
            self.view = QWebEngineView(self)
            self.view.setFocusPolicy(Qt.StrongFocus)
            self.page = Page(port, self.profile, self.view)
            self.view.setPage(self.page)
            # QObject deletes children in insertion order: destroy the page before its profile.
            self.profile.setParent(self.view)
            self.channel = QWebChannel(self.page)
            self.bridge = Bridge(self)
            self.channel.registerObject('elucidaHost', self.bridge)
            self.page.setWebChannel(self.channel)
            resource = QFile(':/qtwebchannel/qwebchannel.js')
            if not resource.open(QIODevice.ReadOnly):
                raise RuntimeError('Qt WebChannel script is missing')
            script = QWebEngineScript()
            script.setName('Elucida WebChannel')
            script.setInjectionPoint(QWebEngineScript.DocumentCreation)
            script.setWorldId(QWebEngineScript.MainWorld)
            script.setSourceCode(bytes(resource.readAll()).decode())
            self.page.scripts().insert(script)
            self._describe()
            self.view.installEventFilter(self)
            app = QApplication.instance()
            scope = getattr(app, '_drawing_shortcut_scope', None)
            if scope is None:
                scope = DrawingShortcutScope(app)
                app._drawing_shortcut_scope = scope
            scope.register(self.view)
            lay.addWidget(self.view, 1)
            self.page.loadFinished.connect(self._loaded)
            self.view.setUrl(QUrl(url))
            self._loaded(True)
        except (ImportError, RuntimeError, OSError) as ex:
            self.view = None
            lay.addWidget(QLabel(str(ex), wordWrap=True), 1)
            more.setEnabled(False)
        self.notice = QLabel(wordWrap=True, alignment=Qt.AlignCenter)      # no WebGL 2: what still works
        self.notice.setStyleSheet(STYLE.HINT_CSS)
        self.notice.hide()
        lay.addWidget(self.notice, 1)
        lay.addWidget(self.status)

    def _describe(self):
        """Language and colours for the page's tool bars, read by its first script."""
        from PySide6.QtWebEngineCore import QWebEngineScript
        from elucida.app import drawing_tools
        scripts = self.page.scripts()
        for old in scripts.find('Elucida bars'):
            scripts.remove(old)
        script = QWebEngineScript()
        script.setName('Elucida bars')
        script.setInjectionPoint(QWebEngineScript.DocumentCreation)
        script.setWorldId(QWebEngineScript.MainWorld)
        script.setSourceCode(drawing_tools.script())
        scripts.insert(script)

    def focus_canvas_if_idle(self):
        # The editor uses keys at the hovered atom/bond. A navigation button must not
        # retain Space while the pointer is over the canvas; text entry keeps focus.
        focus = QApplication.focusWidget()
        if self.view and self.isVisible() and not isinstance(
                focus, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox, QMenu, QFileDialog)):
            self.view.setFocus(Qt.MouseFocusReason)

    def announce(self):
        """Name for screen readers: what is drawn here, and the key that leads out. The canvas itself says nothing."""
        name = ', '.join(str(x) for x in (T('draw_access'), *(self.subject() if self.subject else ())) if x)
        for widget in (self.view, self.view.focusProxy()):
            if widget is not None:
                widget.setAccessibleName(name)
                widget.setAccessibleDescription(T('draw_leave'))
        if self.ready:
            self.page.runJavaScript(f'window.elucida?.describe({json.dumps(name)}, {json.dumps(T("draw_leave"))})')

    def leave(self, forward=True):
        """F6, Shift+F6: to the next or previous control outside. The drawing needs Tab and Esc itself, so without this the
        keyboard would not get out again. False: there is no other control."""
        w = self.view
        while True:
            w = w.nextInFocusChain() if forward else w.previousInFocusChain()
            if w is None or w is self.view:
                return False
            proxy = w.focusProxy()                          # a tab widget with a hidden bar would swallow the focus
            if self.view.isAncestorOf(w) or not w.isVisible() or not w.isEnabled() or proxy and not proxy.isVisible() \
                    or not w.focusPolicy().value & Qt.TabFocus.value:
                continue
            w.setFocus(Qt.TabFocusReason if forward else Qt.BacktabFocusReason)
            area = w.parentWidget()
            while area is not None:
                if isinstance(area, QScrollArea):
                    area.ensureWidgetVisible(w)
                area = area.parentWidget()
            return True

    def _menu_key(self, event):
        """Alt and Alt+letter of a menu belong to the menu bar of the window. On a Mac Option types characters."""
        window = self.window()
        bar = window.menuWidget() if isinstance(window, QMainWindow) else None
        if sys.platform == 'darwin' or bar is None or event.modifiers() != Qt.AltModifier:
            return False
        return event.key() == Qt.Key_Alt or QKeySequence(Qt.ALT | Qt.Key(event.key())) in [
            QKeySequence.mnemonic(a.text()) for a in bar.actions() if a.isEnabled()]

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Enter:
            self.focus_canvas_if_idle()
        if event.type() == QEvent.FocusIn:
            self.announce()                                 # name and formula may have changed since
            if self.ready and event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):
                self.page.runJavaScript('window.elucida?.welcome()')
        # The layout settles after the first show (column width, restored window): keep the drawing in place until the
        # user moves the view or draws.
        if event.type() in (QEvent.MouseButtonPress, QEvent.Wheel, QEvent.KeyPress, QEvent.NativeGesture):
            self._anchored = False
        elif event.type() == QEvent.Resize and obj is self.view and self._anchored:
            self._unplaced = True
            QTimer.singleShot(0, self, self.place)
        # A trackpad pinch (macOS) reaches Chromium as page zoom, which scales the editor off screen. Hand it over as
        # Ctrl+wheel instead, which zooms the drawing.
        if event.type() == QEvent.NativeGesture and getattr(self, "page", None) is not None and event.gestureType() in (
                Qt.ZoomNativeGesture, Qt.SmartZoomNativeGesture):
            if event.gestureType() == Qt.ZoomNativeGesture and event.value() > -1:
                p = event.position()
                self.page.runJavaScript(f'window.elucida?.zoom({p.x():.1f}, {p.y():.1f}, {-100 * math.log1p(event.value()):.3f})')
            return True
        # Keep drawing shortcuts in the web view; global Qt Undo/Save must not take them.
        if event.type() == QEvent.ShortcutOverride and self.view and (obj is self.view or isinstance(obj, QWidget) and self.view.isAncestorOf(obj)):
            if self._menu_key(event):
                event.ignore()
                return False
            event.accept()
            return True
        if event.type() == QEvent.KeyPress and not self._sending and self._host_key(event):
            return True
        return super().eventFilter(obj, event)

    def _host_key(self, event):
        """Keys Elucida answers itself: save, paste (the chemical clipboard) and everything about files."""
        combination = event.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier | Qt.AltModifier), Qt.Key(event.key())
        if combination in ((Qt.NoModifier, Qt.Key_F6), (Qt.ShiftModifier, Qt.Key_F6)):
            if not event.isAutoRepeat():
                self.leave(combination[0] == Qt.NoModifier)
            return True
        if combination == (Qt.ControlModifier, Qt.Key_S):
            if self.dirty and not event.isAutoRepeat():
                QTimer.singleShot(0, self, self.save_sync)
            return True
        if combination in ((Qt.ControlModifier, Qt.Key_V), (Qt.ShiftModifier, Qt.Key_Insert)):
            if not event.isAutoRepeat():
                QTimer.singleShot(0, self, self.paste)
            return True
        return combination in _FILE_KEYS

    def paste(self):
        """Give the page what ChemDraw, Word or Elucida copied, then let the editor paste it."""
        if not self.ready or not self.editable:
            return
        from elucida.app.drawing_clipboard import paste_drawing
        data = paste_drawing()
        present = data.pop('present', [])
        try:
            if self._js(f'window.elucida.paste({json.dumps(data)})'):
                self.send_key(*_KEYS['paste'])
            elif present:
                self.status.setText(T('draw_paste_none'))      # nichts Lesbares: Formate ins Protokoll (Windows-Prüfung)
                log = getattr(self.window(), 'log_signal', None)
                if log is not None:
                    log.emit(T('draw_paste_formats', f=', '.join(present)))
        except (ValueError, RuntimeError) as ex:
            self.status.setText(str(ex))

    def send_key(self, key, modifiers):
        proxy = self.view.focusProxy() or self.view
        # macOS: ControlModifier is Command. The page expects the key "Meta" with the state after the key; with "Control" the
        # editor ignores the shortcut, with the state before it the key stays down.
        mac = sys.platform == 'darwin'
        command = Qt.Key_Meta if mac else Qt.Key_Control
        held = [(k, m) for k, m in ((command, Qt.ControlModifier), (Qt.Key_Shift, Qt.ShiftModifier)) if modifiers & m]
        steps, down = [], Qt.NoModifier
        # The editor follows the modifier keys themselves. Their events carry the state before the key (Qt adds the key
        # itself): otherwise Ctrl stays down and the next key is lost.
        for k, m in held:
            steps.append((QEvent.KeyPress, k, down | m if mac else down))
            down |= m
        steps += [(QEvent.KeyPress, key, down), (QEvent.KeyRelease, key, down)]
        for k, m in reversed(held):
            steps.append((QEvent.KeyRelease, k, down & ~m if mac else down))
            down &= ~m
        self._sending = True
        try:
            for step in steps:
                QApplication.sendEvent(proxy, QKeyEvent(*step))
        finally:
            self._sending = False

    def _loaded(self, ok):
        if not ok:
            self.status.setText(T('draw_load_error')); return
        if hasattr(self, "poll"):
            return
        self._poll_count = 0
        self.poll = QTimer(self, interval=100)
        self.poll.timeout.connect(self._poll)
        self.poll.start()

    def _poll(self):
        self._poll_count += 1
        if self._poll_count == 300:                  # slow start is not failure: keep looking, less often
            self.status.setText(T('draw_load_error')); self.poll.setInterval(1000)
        elif self._poll_count > 900:
            self.poll.stop(); return
        self.page.runJavaScript('window.elucidaFailed ? "!" + window.elucidaFailed : '
                                'window.elucida ? (window.elucida.editable ? "canvas" : "files") : ""', self._ready)

    def _ready(self, state):
        # The answer can arrive after a tab rebuild deleted this editor (language or theme switch, undo).
        if not state or self.ready or not isValid(self):
            return
        self.poll.stop()
        if state.startswith('!'):
            self.status.setText(T('draw_load_error') + ' ' + state[1:])
            return
        self.ready, self.editable = True, state == 'canvas'
        blind = not self.editable and not self.convert_only    # files, checks and SI still work; ChemDraw can edit
        self.notice.setText(T('draw_no_webgl'))
        self.notice.setVisible(blind); self.view.setHidden(blind)
        for b in self.tools.values():
            b.setEnabled(self.editable)
        proxy = self.view.focusProxy()
        if proxy:
            proxy.installEventFilter(self)
        if self.view.underMouse():
            self.focus_canvas_if_idle()
        self.announce()
        self.status.setText(self.saved_message)
        if self._pending:
            QTimer.singleShot(0, self, self._open_pending)

    def _open_pending(self):
        if isValid(self) and self._pending:
            self.open_path(self._pending)

    def open_path(self, path):
        p = Path(path).resolve()
        if self.path == p and self.expected == fingerprint(p):
            return True
        if self.dirty and not self.save_sync():
            return False
        if not self.ready:
            self._pending = p; return True
        if getattr(self, '_opening', False):
            # Schon beim Laden: _js wartet in einer eigenen Ereignisschleife, in der ein weiteres _open_pending feuern kann.
            # Verschachtelt warten die Aufrufe aufeinander (je bis 15 s, das Fenster hängt): stattdessen vormerken.
            self._pending = p; return True
        self._opening, self._pending = True, None
        try:
            text = p.read_text(encoding='utf-8')
            if p.suffix.lower() != '.cdxml' or ET.fromstring(text).tag != 'CDXML':
                raise ValueError(T('draw_invalid'))
            expected = fingerprint(p)
            answer = self._js(f'window.elucida.load({json.dumps(text)}, {json.dumps(self._figures(p, expected))})')
            lost = losses(text, answer)
        except Exception as ex:
            if isValid(self):                              # während des Wartens kann der Tab neu gebaut worden sein
                self.status.setText(str(ex))
            return False
        finally:
            if isValid(self):
                self._opening = False
                if self._pending and self._pending != p:   # währenddessen wurde eine andere Datei verlangt
                    QTimer.singleShot(0, self, self._open_pending)
                else:
                    self._pending = None
        if not isValid(self):                              # beim Laden geschlossen: `_js` wartet in einer Ereignisschleife
            return False
        self.path, self.expected = p, expected
        self.lossy = lost
        if lost:
            self.status.setText(T('draw_lossy'))
        self.dirty = False
        self._unplaced = self._anchored = True
        self.place()
        return True

    @staticmethod
    def _figures(p, sha):
        """Figures made from data that belong to this very file (Reaktionspfad)."""
        try:
            meta = json.loads(p.with_suffix('.elucida-drawing.json').read_text(encoding='utf-8'))
            return asset_references(meta.get('assets', [])) if meta.get('source_sha') == sha else []
        except (OSError, ValueError, AttributeError):
            return []

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self, self.place)

    def status_to(self, show):
        """Host with a toast: hide the status line and pass on notes and errors only (saved/unsaved/saving change all
        the time with autosave)."""
        self.status.hide()
        routine = lambda: (self.saved_message, T('draw_unsaved'), T('draw_saving'), T('draw_loading'))
        self.status.changed.connect(lambda t: bool(t) and t not in routine() and show(t))

    def place(self, tries=100):
        """A hidden or not yet laid out editor has any size: place the drawing once the page has the size of the view."""
        page = getattr(self, 'page', None)                 # no web page: engine missing or switched off
        if not (isValid(self) and page is not None and isValid(page) and self._unplaced and self.ready and self.view.isVisible()):
            return                                         # hidden: showEvent asks again
        self._unplaced = False                             # one request at a time: a second one would move twice
        def done(placed):
            if isValid(self) and placed is False and tries:
                self._unplaced = True
                QTimer.singleShot(50, self, lambda: self.place(tries - 1))
        self.page.runJavaScript(f'window.elucida.place({self.view.width()}, {self.view.height()}, '
                                f'{json.dumps(self.top_third and not self.fit_view)})', done)

    def _js(self, expression):
        result = []
        loop = QEventLoop()
        timer = QTimer(singleShot=True, interval=15000)
        timer.timeout.connect(loop.quit)
        self.destroyed.connect(loop.quit)                  # sonst wartet die Schleife die vollen 15 s
        def done(raw):
            result.append(raw)
            loop.quit()
        self._job += 1
        job = self._job
        self._jobs[job] = done                             # the page answers over the bridge: its functions are asynchronous
        self.page.runJavaScript(f'window.elucida ? (window.elucida.run({job}, () => ({expression})), true) : false',
                                lambda ok: None if ok else loop.quit())
        timer.start()
        if not result:
            loop.exec()
        timer.stop()
        self._jobs.pop(job, None)
        if not result or not result[0]:
            raise RuntimeError(T('draw_load_error'))
        answer = json.loads(result[0])
        if answer.get('error'):
            raise ValueError(answer['error'])
        return answer.get('value')

    def command(self, name):
        if not self.ready or not self.editable:
            return
        self.view.setFocus()
        if name in _PAGE_KEYS:
            self.page.runJavaScript(f'window.elucida.tools.press({json.dumps(_PAGE_KEYS[name])}), 0')
        elif name in _KEYS:
            self.send_key(*_KEYS[name])
        else:
            self.page.runJavaScript(f'window.elucida.command({json.dumps(name)})')

    def selected_asset(self):
        """The figure made from data that is selected alone, else None (the editor tells its selection only by copying)."""
        self._js('window.elucida.watchSelection()')
        self.send_key(*_KEYS['copy'])
        return self._js('window.elucida.selectedAsset()')

    def persist(self, bundle):
        if self.path is None:
            raise ValueError(T('draw_no_file'))
        if self.lossy:
            raise ValueError(T('draw_lossy'))
        self.expected = save_bundle(self.path, bundle, self.expected)
        self.dirty = False
        self.status.setText(self.saved_message)
        # Notify after the JS acknowledgement, or synchronously before save_sync
        # returns. A caller accepting a modal dialog must already have its fields.
        self._saved_pending = str(self.path)

    def notify_saved(self):
        path, self._saved_pending = self._saved_pending, None
        if path:
            self.saved.emit(path)

    def wait_ready(self, seconds=30):
        """Export right after opening a compound: the page may still be loading."""
        end = time.monotonic() + seconds
        while not (self.ready and self.path) and time.monotonic() < end:
            QApplication.processEvents()
            time.sleep(0.02)
        return bool(self.ready and self.path)

    def save_sync(self, quiet=False):
        if self._saving:
            return False
        if not self.ready:
            self.status.setText(T('draw_loading'))
            return False
        self._saving = True
        self.status.setText(T("draw_saving"))
        try:
            self.persist(self._js('window.elucida.snapshot()'))
            self._js('window.elucida.markSaved()')
            self.notify_saved()
            return True
        except Exception as ex:
            self.status.setText(T('draw_save_failed') + ': ' + str(ex))
            if not quiet:
                QMessageBox.warning(self, T('draw_title'), str(ex))
            return False
        finally:
            self._saving = False

    def set_canvas_dark(self, dark):
        """Canvas colour and the design of the editor's panels. Both are set when the page starts, so a change loads it anew
        (the drawing is saved first; its undo history ends there)."""
        self.canvas_dark = bool(dark)
        if self.view is None:
            return
        self.page.setBackgroundColor(QColor('#000000' if self.canvas_dark else '#ffffff'))   # vor dem ersten Bild
        url = asset_url(self.canvas_dark, self.convert_only, *self.backdrop)
        if url == self._url:
            return
        if self.dirty and not self.save_sync(quiet=True):      # geschütztes Original: Änderungen nicht verlieren
            self.page.runJavaScript(f'window.elucida?.theme({json.dumps(self.canvas_dark)})')
            return
        self._reload(url)

    def restore_canvas(self):
        """The graphics context is gone (driver restart, standby): the drawing is still in the page, only its picture is not."""
        again = time.monotonic() - getattr(self, '_restored', -60) < 30       # keeps failing: no endless loop
        if again or not self.ready or self.dirty and not self.save_sync(quiet=True):
            return
        self._restored = time.monotonic()
        self._reload(self._url)

    def _reload(self, url):
        self._url = url
        self._pending, self.path, self.expected = self._pending or self.path, None, None
        self.ready = self.editable = False
        self.page.runJavaScript('window.elucida = undefined')
        self._describe()
        self.view.setUrl(QUrl(url))
        self._poll_count = 0
        self.poll.start(100)

    def export_files(self):
        if not self.ready or not self.path:
            return
        default = Path(self.export_directory or self.path.parent) / (self.path.stem + '_copy.cdxml')
        name, _ = QFileDialog.getSaveFileName(self, T('draw_export_files'), str(default), 'ChemDraw (*.cdxml *.cdx)')
        if name:
            target = Path(name)
            if target.suffix.lower() not in ('.cdxml', '.cdx'):
                target = target.with_name(target.name + '.cdxml')   # nie with_suffix: „S3.1“ -> „S3.cdxml“
            if target.resolve() in (self.path, self.path.with_suffix('.cdx')):
                self.save_sync()
                return
            try:
                # A separate copy must work even when the original has an external-edit conflict.
                bundle = self._js('window.elucida.snapshot()')
                if target.suffix.lower() == '.cdxml':
                    save_bundle(target, bundle, fingerprint(target))
                else:
                    data = base64.b64decode(bundle['cdx'], validate=True)
                    temporary = target.with_name(target.name + '.' + uuid.uuid4().hex + '.tmp')
                    try:
                        temporary.write_bytes(data)
                        replace_file(temporary, target)
                    finally:
                        temporary.unlink(missing_ok=True)
            except Exception as ex:
                QMessageBox.warning(self, T('draw_title'), str(ex))


def release_pages(app):
    """At quit, before the windows go: pages first, then give Chromium a moment. A page and its profile deleted in one
    step while the page was still loading ended the app on Windows (0x80000003, Chromium's fatal check)."""
    # Tabs mit ausstehendem deleteLater zuerst löschen (Ansicht samt Seite): bei abgeschalteten Signalen (Platzhalter beim
    # Verbindungswechsel) bemerkte die Ansicht das Löschen ihrer Seite nicht und stürzte beim eigenen Löschen ab
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    editors = [e for t in app.topLevelWidgets() for e in t.findChildren(DrawingEditor) if e.view is not None]
    for e in editors:
        e.poll.stop()
        e.autosave.stop()
        delete(e.page)
    nmr = sys.modules.get("elucida.tabs.nmr_web")          # Auswertungsseite des NMR-Tabs: dieselbe Reihenfolge
    webs = [p for t in app.topLevelWidgets() for p in t.findChildren(nmr.WebPage) if p._page is not None] if nmr else []
    for p in webs:
        p.tab = None
        for c in (p, *p.findChildren(QObject)):            # nach einem Verbindungswechsel stillgelegt: die Ansicht bemerkte das
            c.blockSignals(False)                          # Löschen ihrer Seite sonst nicht (Absturz beim Beenden)
        delete(p.page)
    end = time.monotonic() + (0.3 if editors or webs else 0)
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


class DrawingDialog(QDialog):
    """Reject closing when saving fails; keep the unsaved editor available for recovery."""
    editor = None

    def done(self, result):
        if self.editor and self.editor.dirty and not self.editor.save_sync():
            # A conflict can be permanent: export a copy first, but never trap the user in here.
            if QMessageBox.question(self, T('draw_title'), T('draw_discard_close'),
                                    QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Cancel) != QMessageBox.Discard:
                return
        super().done(result)
