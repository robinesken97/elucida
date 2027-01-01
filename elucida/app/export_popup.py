"""Popover „Exportieren“ am Knopf oben rechts in der Werkzeugleiste, in jeder Ansicht gleich: was (gezeigte Ansicht oder
alles), Formate zum Ankreuzen, Speichern. Die letzte Wahl bleibt gemerkt und „Speichern“ hat den Fokus: Klick + Eingabetaste (oder Strg+E +
Eingabetaste) wiederholt den Export. Kein eigenes Fenster und nicht modal; schließt mit Esc oder einem Klick daneben."""
from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer
from PySide6.QtWidgets import QApplication, QCheckBox, QFrame, QHBoxLayout, QPushButton, QVBoxLayout, QWidget

from elucida.app import exporting as EXP
from elucida.app import jobs as JOBS
from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T

W = 400
SHOWN = {"docx": "Word", "xlsx": "Excel"}                    # übrige: Name der Endung


def _box(kind):
    """Format an/aus: Kästchen mit Text (keine Pillen, Nutzerwunsch)."""
    b = QCheckBox(SHOWN.get(kind, kind.upper()))
    b.kind = kind
    b.setToolTip(T("exp_tip_" + kind))
    b.setAccessibleDescription(b.toolTip())
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.StrongFocus)
    b.setFixedWidth(68)
    return b


class ExportPopup(QFrame):
    def __init__(self, main, src, button):
        super().__init__(main, objectName="exportPopup")
        self.main, self.src, self.button = main, src, button
        self.setAccessibleName(T("btn_export"))
        self.setFixedWidth(W)
        v = QVBoxLayout(self)
        v.setContentsMargins(P.CARD_PAD, 14, P.CARD_PAD, P.CARD_PAD)
        v.setSpacing(12)
        h = QHBoxLayout()
        h.addWidget(P.label(T("btn_export"), "text", strong=True), 1)
        x = P.IconButton("close", T("notice_close"))
        x.clicked.connect(self.dismiss)
        h.addWidget(x)
        v.addLayout(h)
        self.boxes, self.seg = {}, None
        self.miss = src.missing()
        self.view = None if self.miss else src.view()
        if self.miss:
            lb = P.label(T("exp_empty") + " " + self.miss, "text2")
            lb.setWordWrap(True)
            v.addWidget(lb)
            self.save = None
        else:
            self._choices(v)
        # Nur Hauptfenster und sein QWindow, nie die ganze Anwendung: deren Filter bekäme auch die inneren Elemente eingebetteter
        # Webseiten, und PySide stürzt unter macOS und Linux ab, sobald es dafür ein Python-Objekt anlegt.
        self.watched = [x for x in (main, main.windowHandle()) if x is not None]
        for x in self.watched:
            x.installEventFilter(self)
        self.setStyleSheet(f"QFrame#exportPopup {{ background: {STYLE.colors()['card']}; "
                           f"border: 1px solid {STYLE.colors()['border_strong']}; border-radius: 12px; }}")

    def _choices(self, v):
        s = self.main.settings
        self.scopes = ["view"] * bool(self.view) + ["all"]
        what = {"figure": "exp_this_figure", "table": "exp_this_table", "text": "exp_this_text"}
        texts = ([T(what[self.view[0]])] if self.view else []) + [T(self._all_text())]
        self.seg = P.Segment(texts)
        last = str(s.value("export/scope", "view"))
        self.seg.set_current(self.scopes.index(last) if last in self.scopes else 0, tell=False)
        self.seg.changed.connect(lambda _i: self.sync())
        v.addWidget(self.seg)                                 # erst der Platz, dann zeigen (sonst blitzt ein Fenster auf)
        self.seg.setVisible(len(texts) > 1)
        chosen = self._last()
        for key, kinds in (("exp_row_figure", EXP.FIGS), ("exp_row_data", EXP.DATA), ("exp_row_text", EXP.TEXT)):
            w = QWidget()
            r = QHBoxLayout(w)
            r.setContentsMargins(0, 0, 0, 0)
            r.setSpacing(6)
            lb = P.label(T(key), "text2")
            lb.setFixedWidth(62)
            r.addWidget(lb)
            for k in kinds:
                b = self.boxes[k] = _box(k)
                b.setChecked(k in chosen)
                b.toggled.connect(self.sync)
                r.addWidget(b)
            r.addStretch(1)
            v.addWidget(w)
            w.kinds = kinds
            self.__dict__.setdefault("rows", []).append(w)
        self.note = P.label(T("exp_si_hint"), "text2")
        self.note.setWordWrap(True)
        key = self._si_key()
        if key:
            h = QHBoxLayout()
            h.addWidget(self.note, 1)
            b = P.TextButton(T("exp_to_si"), tip=T("exp_to_si_tip"))
            b.clicked.connect(lambda: (self.dismiss(), self.main.show_export_card(key)))
            h.addWidget(b, 0, Qt.AlignVCenter)
            v.addLayout(h)
        else:
            self.note.hide()
        self.save = QPushButton(STYLE.icon("export", "#FFFFFF"), T("exp_save"))
        self.save.setProperty("accent", True)
        self.save.setAutoDefault(True)
        self.save.clicked.connect(self.run)
        v.addWidget(self.save)
        self.sync()

    def _all_text(self):
        if isinstance(self.src, EXP.PathSource):
            return "exp_all_path"
        return "exp_all_tab" if self.main.project_dir else "exp_all_cmp"

    def _si_key(self):
        """Tab der Verbindung, dessen Karten im Tab „Export“ stehen."""
        i = self.main.main_tabs.currentIndex()
        key = self.main._tab_keys[i] if self.main.project_dir and 0 <= i < len(self.main._tab_keys) else None
        return None if key in ("compound", "export") else key

    def _last(self):
        v = self.main.settings.value("export/kinds", None)
        if v is None:                                         # erstes Mal: Formate der Verbindung und die Daten
            f = self.main.export_fmt() if self.main.project_dir else {"svg": True, "pdf": True, "png": True}
            return {k for k in f if f[k]} | set(EXP.DATA)
        return set(str(v).split(","))

    def scope(self):
        return self.scopes[self.seg.current]

    def kinds(self):
        """Gewählte Formate, die es für diese Auswahl gibt."""
        return [k for k in self.offered() if self.boxes[k].isChecked()]

    def offered(self):
        return [k for k in EXP.KINDS if k in (self.view[1] if self.scope() == "view" else self.src.ALL)]

    def sync(self, *_):
        off = self.offered()
        for w in self.rows:
            for k in w.kinds:
                self.boxes[k].setVisible(k in off)
            w.setVisible(any(k in off for k in w.kinds))
        ok = bool(self.kinds())
        self.save.setEnabled(ok)
        self.save.setToolTip("" if ok else T("exp_pick_format"))
        self.place()

    def place(self):
        """Unter dem Knopf der Werkzeugleiste (steht einer unten: darüber), rechtsbündig, immer ganz im Fenster."""
        self.layout().activate()
        self.setFixedHeight(self.layout().totalHeightForWidth(W) if self.layout().hasHeightForWidth()
                            else self.layout().totalSizeHint().height())
        b, m = self.button, self.main
        o = b.mapTo(m, QPoint(0, 0)) if b is not None and b.isVisible() else QPoint(m.width() - 16, m.height() - 40)
        r = o.x() + (b.width() if b is not None and b.isVisible() else 0)
        up = o.y() > m.height() / 2
        y = o.y() - self.height() - 8 if up else o.y() + b.height() + 8
        self.move(max(8, min(r - W, m.width() - W - 8)), max(8, min(y, m.height() - self.height() - 8)))

    def showEvent(self, ev):
        super().showEvent(ev)
        self.place()
        self.raise_()
        (self.save if self.save is not None and self.save.isEnabled() else self).setFocus(Qt.PopupFocusReason)

    def run(self):
        s, scope, kinds = self.main.settings, self.scope(), self.kinds()
        s.setValue("export/scope", scope)
        hidden = self._last() - set(self.offered())           # was es hier nicht gibt, bleibt für andere Ansichten gemerkt
        s.setValue("export/kinds", ",".join(k for k in EXP.KINDS if k in kinds or k in hidden))
        self.dismiss()
        return self.src.run(kinds, scope)

    def dismiss(self):
        app = QApplication.instance()
        for x in self.watched:
            x.removeEventFilter(self)
        self.watched = []
        if self.main.__dict__.get("_export_popup") is self:
            self.main.__dict__.pop("_export_popup")
        inside = self.isAncestorOf(app.focusWidget()) or app.focusWidget() is self if app and app.focusWidget() else True
        self.hide()
        if inside and self.button is not None and self.button.isVisible():
            self.button.setFocus(Qt.PopupFocusReason)
        self.deleteLater()

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape:
            return self.dismiss()
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self.save is not None and self.save.isEnabled():
            return self.save.click()                          # Qt klickt fokussierte Knöpfe nur in Dialogen mit Eingabe
        super().keyPressEvent(ev)

    def event(self, ev):
        if ev.type() == QEvent.ShortcutOverride and ev.key() == Qt.Key_Escape:   # Esc gehört hier dem Popover (`keyPressEvent`)
            ev.accept()
            return True
        return super().event(ev)

    def eventFilter(self, obj, ev):
        from shiboken6 import isValid
        if not isValid(self) or not self.isVisible():
            return False
        if ev.type() == QEvent.Resize and obj is self.main:
            self.dismiss()
        elif ev.type() == QEvent.MouseButtonPress and obj is not self.main:      # QWindow: Klick, bevor ihn ein Element bekommt
            at, b = ev.position().toPoint(), self.button
            if not self.geometry().contains(at):
                on = b is not None and b.isVisible() and QRect(b.mapTo(self.main, QPoint(0, 0)), b.size()).contains(at)
                self.dismiss()
                return on                                     # Klick auf den Knopf schließt nur
        return False


def toggle(main, src=None, button=None):
    """Popover zeigen bzw. schließen; ohne Ansicht zum Exportieren (Übersicht) eine Einblendung. -> ExportPopup|None"""
    old = main.__dict__.get("_export_popup")
    if old is not None:
        old.dismiss()
        return None
    page = main.__dict__.get("export_tab")
    if src is None and main.project_dir and main._tab_key == "export" and getattr(page, "si_open", False):
        page.run_si()                                         # Seite „SI-Aufbau“: der Knopf heißt dort „SI (Word)“
        return None
    src = src or EXP.source(main)
    if src is None:
        main.notify(T("exp_no_view"), ms=8000)
        return None
    pop = main.__dict__["_export_popup"] = ExportPopup(main, src, button or export_button(main))
    pop.show()

    def ahead():
        try:
            src.prepare()
        except Exception:                                     # noqa: BLE001 – nur ein Vorlauf: der Export meldet seine Fehler selbst
            pass
    if JOBS.of(main) is not None:
        QTimer.singleShot(60, pop, ahead)                     # nach dem Aufklappen
    return pop


def export_button(main):
    """Der sichtbare Exportknopf: der eine in der Werkzeugleiste (`MainWindow.btn_export_top`)."""
    bs = [b for b in main.findChildren(QPushButton) if b.property("exportButton") and b.isVisible()]
    return max(bs, key=lambda b: b.mapTo(main, QPoint(0, 0)).y(), default=None)


def tip():
    from PySide6.QtGui import QKeySequence
    return T("exp_tip", k=QKeySequence("Ctrl+E").toString(QKeySequence.NativeText))


def setup(button, main, fallback):
    """Exportknopf einer Ansicht: in der neuen Oberfläche sichtbar mit Popover, sonst wie bisher `fallback`."""
    owner = EXP.owner_of(main)
    new = P.enabled(owner.settings) and hasattr(owner, "notify")
    if not new:
        button.clicked.connect(lambda: fallback())
        return False
    button.setProperty("exportButton", True)
    button.setToolTip(tip())
    button.setAccessibleDescription(tip())
    button.clicked.connect(lambda: toggle(owner, button=button))
    STYLE.set_shown(button, True)
    return True
