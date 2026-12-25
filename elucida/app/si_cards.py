"""Karten des SI-Aufbaus: Bildstil, SI-Form, Datenregeln (Vorgaben der Verlage und eigene, si/presets.py) und Prüfung
(si/checks.py). Jede ist ein fertiges Thema (`panel.Topic`) für die schwebende Karte einer Seite; die Seite baut sie nur ein.

Woher das Dokument kommt und wohin eine Wahl geht, weiß der Zugang: `CompoundAccess` (offene Verbindung, jede Wahl ein
Rückgängig-Schritt) oder `ProjectAccess` (Projekt mit eigenem Verlauf). Die Karten lesen beim `refresh()` und schreiben nur nach
einer Eingabe; sie erzeugen nie von selbst Abbildungen.
"""
import html
import weakref

from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtWidgets import QApplication, QCheckBox, QDoubleSpinBox, QHBoxLayout, QVBoxLayout, QWidget

from elucida.app import panel as P
from elucida.app import si_doc as SIDOC
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.si import checks as CHK
from elucida.si import document as D
from elucida.si import lines as SI
from elucida.si import presets as PRE

FULL = P.CARD_W - 2 * P.CARD_PAD                           # Breite des Inhalts einer Karte


# -- Zugang zum Dokument -------------------------------------------------------------------------------------------------------------------
class CompoundAccess:
    """Offene Verbindung des Hauptfensters."""
    project = False

    def __init__(self, main):
        self.main, self.settings = main, main.settings

    def doc(self):
        try:
            return SIDOC.current(self.main)
        except D.UnknownVersion:
            return None

    def chosen(self, part):
        return SIDOC.chosen(self.main, part)

    def choose(self, part, vals):
        SIDOC.choose(self.main, part, vals)

    def chapters(self):
        return SIDOC.rows(self.main)

    def report(self):
        return _report(self.main, self.main.project_dir, self.chosen("style"))

    def data(self):
        return SIDOC.facts(self.main)

    def measure(self):
        """Abbildungen der SI zeichnen und messen (dauert)."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            SIDOC.measure(self.main)
        finally:
            QApplication.restoreOverrideCursor()


class ProjectAccess:
    """Projekt: `project` = das `si_doc.Project` der Seite; sections: Funktion -> gewählte Kapitel ohne eigenes Dokument."""
    project = True

    def __init__(self, main, project, sections=None):
        self.main, self.settings, self.pro, self.sections = main, main.settings, project, sections or (lambda: None)

    def doc(self):
        return self.pro.current(self.sections())

    def chosen(self, part):
        return PRE.chosen(self.pro.doc, part)

    def choose(self, part, vals):
        self.pro.change(D.set_choice(self.doc(), part, vals))

    def chapters(self):
        avail = SIDOC.project_items(self.pro.pdir, main=self.main)
        return D.resolve(self.doc(), avail, SIDOC.removed(self.doc(), avail))

    def report(self):
        return _report(self.main, self.pro.pdir, self.chosen("style"))

    def data(self):
        rep = self.report()
        return rep.data if rep is not None else []


def _report(main, folder, style):
    """Meldung des letzten Exports, wenn sie zu diesem Ordner und dem gewählten Bildstil gehört."""
    rep = main.__dict__.get("_si_report")
    return rep if rep is not None and rep.of == str(folder or "") and rep.style == style else None


def cards(access):
    """Die vier Themen in der Reihenfolge der Leiste."""
    return {"style": StyleCard(access), "form": FormCard(access), "rules": RulesCard(access), "check": CheckCard(access)}


_FILES = weakref.WeakSet()


def file_select(main):
    """Auswahl „Word und PDF · Word · PDF“ für die SI; alle Felder zeigen dieselbe Einstellung (`MainWindow.si_files`)."""
    w = P.Select(None, P.WIDE_W)
    w.set_items([(T("si_files_" + k), k) for k in ("both", "docx", "pdf")])
    w.setToolTip(T("si_files_tip"))
    w.setAccessibleName(T("si_files_label"))
    w.main = main
    w.show_data(main.si_files())
    w.picked.connect(main.set_si_files)
    _FILES.add(w)
    return w


def sync_files(main):
    for w in list(_FILES):
        try:
            if w.main is main:
                w.show_data(main.si_files())
        except RuntimeError:                               # mit seiner Seite gelöscht
            _FILES.discard(w)


# -- gemeinsamer Aufbau --------------------------------------------------------------------------------------------------------------------------
def _hint(text):
    lb = P.label(text, "text2")
    lb.setWordWrap(True)
    return lb


def _link():
    """Akzentfarbe für Links, im Dunkeln heller (Kontrast wie `panel.TextButton`)."""
    dark = STYLE.colors()["card"] < "#808080"
    return P.tint("text", "accent", 0.45 if dark else 0.0).name()


def _check(text, tip=""):
    """Häkchen mit Text rechts daneben (keine Schiebeschalter, wie „In die SI“ auf der Seite)."""
    cb = QCheckBox(text)
    cb.setToolTip(tip)
    cb.setCursor(Qt.PointingHandCursor)
    cb.setMinimumHeight(24)                                # Trefferfläche
    return cb


class _Values(QWidget):
    """Werte einer Vorgabe zum Lesen: Name und Wert je Zeile, darunter je Herkunft eine Zeile mit Quelle (Link), Pflicht oder
    Empfehlung und Geltung."""

    def __init__(self):
        super().__init__()
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(0, 0, 0, 0)
        self.v.setSpacing(4)
        self.shown = []

    def show_rows(self, rows):
        """rows: [(Name, Wert, V oder None)]; Wert None: steht schon als Feld auf der Karte, hier nur seine Herkunft. Je Gruppe
        eine Zeile „Pflicht laut Quelle · Haupttext“, alle Quellen einmal am Ende."""
        for w in self.shown:
            self.v.removeWidget(w)
            w.hide()
            w.deleteLater()
        self.shown, groups, srcs = [], {}, {}
        for name, value, v in rows:
            groups.setdefault((v.must, v.scope) if v else None, []).append((name, value))
            srcs.update(dict.fromkeys(v.src.split(", ") if v else ()))
        for k, (kind, mine) in enumerate(groups.items()):
            first = True
            for name, value in mine:
                if value is None:
                    continue
                w = QWidget()
                h = QHBoxLayout(w)
                h.setContentsMargins(0, 6 if k and first else 0, 0, 0)
                h.setSpacing(10)
                a, b = P.label(name, "text"), P.label(value, "text", strong=True)
                a.setWordWrap(True)
                b.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
                h.addWidget(a, 1)
                h.addWidget(b)
                self.shown.append(w)
                first = False
            text = T("pre_src_own") if kind is None else T("pre_" + kind[0]) + " · " + T("pre_scope_" + kind[1])
            fields = ", ".join(name for name, value in mine if value is None)
            self.shown.append(_hint(text + (f": {fields}" if fields else "")))
        if srcs:
            self.shown.append(self._sources(list(srcs)))
        for w in self.shown:
            self.v.addWidget(w)
        self.setVisible(bool(rows))

    @staticmethod
    def _sources(ks):
        """Alle Quellen der Karte einmal, als Links; Adressen im Tooltip."""
        links = ", ".join(f'<a href="{PRE.SOURCES[k][1]}" style="color: {_link()}; text-decoration: none;">'
                          f'{html.escape(PRE.SOURCES[k][0] if len(ks) == 1 else PRE.SOURCES[k][0].split(",")[0])}</a>' for k in ks)
        lb = _hint("")
        lb.setText(T("pre_source" if len(ks) == 1 else "pre_sources", items=links, d=PRE.READ))
        lb.setOpenExternalLinks(True)
        lb.setTextInteractionFlags(Qt.LinksAccessibleByMouse | Qt.LinksAccessibleByKeyboard)
        lb.setToolTip("\n".join(f"{PRE.SOURCES[k][0]}: {PRE.SOURCES[k][1]}" for k in ks))
        return lb


class ChoiceCard(P.Topic):
    """Vorgabe wählen, ihre Werte mit Quelle lesen, eigene Vorgaben anlegen, umbenennen, ändern und löschen."""
    changed = Signal()
    PART = ""

    def __init__(self, access):
        super().__init__(T("pre_" + self.PART))
        self.acc, self._loading = access, True
        self.sel = P.Select(None, FULL)
        self.sel.picked.connect(self._picked)
        self.below(T("pre_pick"), self.sel)
        self.build()
        self.values = self.add(_Values())
        self.name = P.Line.on(lambda: (self.acc.chosen(self.PART) or {}).get("name", ""), self._rename)
        self.r_name = self.field(T("pre_own_label"), self.name)
        self.form.insertWidget(1, self.r_name)             # gleich unter der Auswahl
        self.b_new = P.TextButton(T("pre_own_new"), "add", tip=T("pre_own_new_tip"))
        self.b_new.clicked.connect(self.add_own)
        self.b_del = P.TextButton(T("pre_own_del"), "trash")
        self.b_del.clicked.connect(self.delete_own)
        self.line(self.b_new, self.b_del)
        self.hints = [self.add(_hint(t)) for t in self.notes()]
        self.b_more = P.TextButton(T("pre_more"))          # Seltenes: erst auf Klick
        self.b_more.clicked.connect(self._more)
        self.line(self.b_more)
        self.more = [self.add(_hint(t)) for t in self.details()]
        self.opened = False
        self._loading = False
        self.refresh()

    # -- je Karte
    def build(self):
        """Eigene Felder der Karte."""

    def notes(self):
        """Höchstens zwei kurze Hinweise, immer zu sehen."""
        return []

    def details(self):
        """Weitere Hinweise unter „Mehr“."""
        return [T("pre_verify")]

    def _more(self):
        self.opened = not self.opened
        self.b_more.setText(T("pre_less" if self.opened else "pre_more"))
        self.b_more.updateGeometry()
        for h in self.more:
            h.setVisible(self.opened)
        P.refit(self)

    def rows(self, vals):
        """[(Name, Wert, V)] der Werte zum Lesen (`_Values.show_rows`)."""
        return []

    def sync(self, vals):
        """Eigene Felder nach der Wahl richten."""

    # -- Wahl
    def vals(self):
        return self.acc.chosen(self.PART)

    def own(self):
        """Ist die Wahl eine eigene Vorgabe dieses Rechners?"""
        pid = (self.vals() or {}).get("id")
        return next((p for p in PRE.own(self.acc.settings, self.PART) if p.id == pid), None)

    def put(self, vals, keep_own=True):
        """Wahl ablegen; Werte einer eigenen Vorgabe gelten auch für sie."""
        if vals == self.vals():
            return
        self.acc.choose(self.PART, vals)
        if keep_own and vals and self.own() is not None:
            PRE.change_own(self.acc.settings, self.PART, vals)
        self.refresh()
        self.changed.emit()

    def set(self, **kw):
        """Einzelne Werte ändern; None nimmt sie heraus. Ohne Vorgabe entsteht eine Wahl nur aus eigenen Angaben."""
        if self._loading:
            return
        v = dict(self.vals() or {"id": "", "name": T("pre_free")})
        for k, x in kw.items():
            if x is None:
                v.pop(k, None)
            else:
                v[k] = x
        self.put(v if len(v) > 2 or v["id"] else None)

    def _picked(self, pid):
        if self._loading or pid == (self.vals() or {}).get("id"):
            return
        own = PRE.own(self.acc.settings, self.PART)
        self.put(None if pid is None else PRE.values(self.PART, PRE.find(self.PART, pid, own)), keep_own=False)

    def add_own(self):
        cur = self.vals() or {"id": "", "name": ""}
        p = PRE.add_own(self.acc.settings, self.PART, cur, T("pre_own_name") if not cur["id"] else cur["name"].split(" (")[0])
        self.put(PRE.values(self.PART, p), keep_own=False)
        self.name.setFocus(Qt.OtherFocusReason)
        self.name.selectAll()

    def _rename(self, name):
        p = self.own()
        if p is None:
            return
        new = PRE.rename_own(self.acc.settings, self.PART, p.id, name)
        self.name.setText(new)
        if new != p.name:
            self.put(dict(self.vals(), name=new), keep_own=False)

    def delete_own(self):
        """Eigene Vorgabe dieses Rechners löschen; das Projekt behält seine Werte. Mit „Rückgängig“ in der Meldung."""
        p, s = self.own(), self.acc.settings
        if p is None:
            return
        before = s.value("si_presets/" + self.PART, "")
        PRE.delete_own(s, self.PART, p.id)
        self.refresh()

        def back():
            s.setValue("si_presets/" + self.PART, before)
            self.refresh()
        self.acc.main.notify(T("pre_own_gone", name=p.name), [(T("act_undo"), back)])

    # -- Anzeige
    def items(self, vals):
        own = PRE.own(self.acc.settings, self.PART)
        out = [(T("pre_none_" + self.PART), None)] + [(p.name, p.id) for p in PRE.BUILTIN[self.PART] + own]
        if vals and not any(d == vals["id"] for _t, d in out):          # gelöscht, von einem anderen Rechner oder frei eingetragen
            out.append((vals["name"] or T("pre_free"), vals["id"]))
        return out + [(T("pre_unread", name=n), "unread:" + n) for n in PRE.UNREAD]

    def refresh(self):
        self._loading = True
        try:
            vals, own = self.vals(), self.own()
            self.sel.set_items(self.items(vals))
            for i in range(self.sel.count()):              # ohne gelesene Werte: sichtbar, nicht wählbar
                if str(self.sel.itemData(i)).startswith("unread:"):
                    self.sel.model().item(i).setEnabled(False)
                    self.sel.setItemData(i, T("pre_unread_tip"), Qt.ToolTipRole)
            self.sel.show_data(vals["id"] if vals else None)
            self.sel.setToolTip(self.sel.currentText())
            self.sel.setEnabled(self.acc.doc() is not None)          # Aufbau einer neueren Version: nur ansehen
            self.sync(vals)
            self.values.show_rows(self.rows(vals) if vals else [])
            self.r_name.setVisible(own is not None)
            self.name.pull()
            self.b_new.setVisible(own is None)
            self.b_del.setVisible(own is not None)
            for h in self.more:
                h.setVisible(self.opened)
        finally:
            self._loading = False
        P.refit(self)

    def entry(self, key, digits, top, unit, step=1.0):
        """Zahlenfeld einer eigenen Vorgabe: leer = keine Angabe."""
        sp = QDoubleSpinBox(decimals=digits, minimum=0.0, maximum=top, singleStep=step)
        sp.setSpecialValueText("–")
        sp.setSuffix(" " + unit if unit else "")
        sp.setParent(self)
        sp.hide()
        sp.valueChanged.connect(lambda v, key=key: self.set(**{key: self.pack(key, v)}))
        w = P.Entry(sp, T("pan_enter"))
        w.row = self.field(T("pre_v_" + key), w)
        w.key = key
        return w

    def pack(self, key, v):
        return round(v, 4) if v > 0 else None

    @staticmethod
    def show_entry(w, value):
        w.src.blockSignals(True)
        w.src.setValue(float(value or 0))
        w.src.blockSignals(False)
        w.pull()


# -- Bildstil ----------------------------------------------------------------------------------------------------------------------------------------
class StyleCard(ChoiceCard):
    PART = "style"
    UNIT = {"min_w": "mm", "max_w": "mm", "max_h": "mm", "font_min": "pt", "font_max": "pt", "index_min": "pt", "line_min": "pt",
            **dict.fromkeys(("dpi_line", "dpi_gray", "dpi_mixed", "dpi_color", "dpi_photo"), "dpi")}
    MOST = ("max_w", "max_h", "font_max")

    def build(self):
        self.sel_w = P.Select(None, P.WIDE_W)             # nicht „width“: so heißt die Breite des Widgets
        self.sel_w.picked.connect(lambda mm: self.set(width=mm))
        self.r_width = self.field(T("pre_width"), self.sel_w)
        self.tiff = self.add(_check(T("pre_v_tiff"), T("pre_v_tiff_tip")))
        self.tiff.toggled.connect(lambda on: self.set(tiff=bool(on)))
        self.edit = [self.entry("width_own", 1, 400, "mm"), self.entry("max_w", 1, 400, "mm"), self.entry("max_h", 1, 400, "mm"),
                     self.entry("font_min", 1, 30, "pt", 0.5), self.entry("font_max", 1, 30, "pt", 0.5),
                     self.entry("line_min", 2, 5, "pt", 0.1), self.entry("dpi_line", 0, 2400, "dpi", 100)]

    def pack(self, key, v):
        return int(v) if key == "dpi_line" and v > 0 else super().pack(key, v)

    def set(self, **kw):
        if "width_own" in kw:                              # eigene Vorgabe: ihre Breite ist auch ihre Spaltenbreite
            w = kw.pop("width_own")
            kw.update(width=w, widths=[w] if w else None, between=None)
        super().set(**kw)

    def notes(self):
        return [T("pre_main_only"), T("pre_layer")]

    def details(self):
        return [T("pre_layer_more"), T("pre_verify")]

    def sync(self, vals):
        own = self.own() is not None
        mm = [(T("pre_width_tab"), None)] + [(T("pre_width_mm", v=f"{w:g}"), w) for w in (vals or {}).get("widths") or []]
        if vals and vals.get("width") and not any(d == vals["width"] for _t, d in mm):
            mm.append((T("pre_width_mm", v=f"{vals['width']:g}"), vals["width"]))
        self.sel_w.set_items(mm)
        self.sel_w.show_data((vals or {}).get("width"))
        self.r_width.setVisible(bool(vals) and not own and len(mm) > 1)
        self.tiff.setVisible(bool(vals))
        self.tiff.blockSignals(True)
        self.tiff.setChecked(bool((vals or {}).get("tiff")))
        self.tiff.blockSignals(False)
        for w in self.edit:
            w.row.setVisible(own)
            self.show_entry(w, (vals or {}).get("width" if w.key == "width_own" else w.key))

    def rows(self, vals):
        if self.own() is not None:
            return []
        out = []
        for k in PRE.KEYS["style"]:
            x = vals.get(k)
            if x is None or k in ("width", "caption_pt", "tiff"):
                continue
            name = T("pre_v_max_h_cap" if k == "max_h" and vals.get("caption_pt") else "pre_v_" + k)
            if k == "widths":
                text = " / ".join(f"{w:g}" for w in x) + " mm"
            elif k == "between":
                text = f"{x[0]:g}–{x[1]:g} mm"
            elif k == "fonts":
                text = ", ".join(x[:2]) + (" …" if len(x) > 2 else "")
            elif k == "letters":
                text = T("pre_v_letters_t", pt=f"{x['pt']:g}")
            else:
                text = T("pre_most" if k in self.MOST else "pre_least", v=f"{x:g} {self.UNIT[k]}")
            out.append((name, text, PRE.origin("style", vals, k)))
        return out


# -- SI-Form --------------------------------------------------------------------------------------------------------------------------------------------
class FormCard(ChoiceCard):
    PART = "form"

    def build(self):
        self.files = file_select(self.acc.main)
        self.field(T("si_files_label"), self.files)
        self.naming = P.Select(None, P.WIDE_W)
        self.naming.picked.connect(lambda k: self.set(naming=k or None))
        self.field(T("pre_v_naming"), self.naming)
        self.template = P.Select(None, P.WIDE_W)
        self.template.picked.connect(lambda k: self.set(template=k or None))
        self.r_template = self.field(T("pre_v_template"), self.template)
        self.tog = {}
        for k in ("pages", "toc", "title_page"):           # in der Einzel-SI gibt es keine Titelseite
            t = self.tog[k] = self.add(_check(T("pre_v_" + k)))
            t.toggled.connect(lambda on, k=k: self.set(**{k: bool(on)}))
            t.setVisible(k != "title_page" or self.acc.project)
        self.r_template.setVisible(self.acc.project)

    def usual(self, key):
        """Stand ohne eigene Wahl: Einzel-SI mit Verzeichnis und Seitenzahlen, Gesamt-SI wie auf der Seite „Export“."""
        if not self.acc.project:
            return key != "title_page"
        return str(self.acc.settings.value("pub_si_toc", "1")) not in ("0", "false") if key == "toc" else True

    def sync(self, vals):
        v = vals or {}
        self.naming.set_items([(T("pre_as_before"), "")] + [(T("sinames_" + k), k) for k in SI.NAMINGS])
        self.naming.show_data(v.get("naming") or "")
        self.naming.setToolTip(self.naming.currentText())
        self.template.set_items([(T("pre_as_before"), "")] + [(T("pub_tpl_" + k), k) for k in SI.TEMPLATES])
        self.template.show_data(v.get("template") or "")
        for k, t in self.tog.items():
            t.blockSignals(True)
            t.setChecked(bool(v.get(k, self.usual(k))))
            t.blockSignals(False)

    def rows(self, vals):
        out = []
        for k in ("si_name", "naming", "toc", "pages", "title_page"):
            v = PRE.origin("form", vals, k)
            if v is not None:                              # nur, was die Quelle nennt; eigene Angaben stehen in den Feldern
                x = vals[k]
                name = T("pre_v_" + k)
                if k == "title_page" and not self.acc.project:      # gibt es in der Einzel-SI nicht
                    out.append((T("pre_whole_only", name=name), T("pre_on"), v))
                else:                                      # die übrigen haben ein Feld: nicht doppelt zeigen
                    out.append((name, x if k == "si_name" else None, v))
        return out


# -- Datenregeln ------------------------------------------------------------------------------------------------------------------------------------------
class RulesCard(ChoiceCard):
    PART = "rules"

    def build(self):
        self.hrms = self.entry("hrms", 4, 1000, "")
        self.unit = P.Select(None, 92)
        self.unit.set_items([("ppm", "ppm"), ("m/z", "mz")])
        self.unit.setAccessibleName(T("pre_v_hrms"))
        self.unit.picked.connect(self._unit)
        lay = self.hrms.row.layout()
        lay.addWidget(self.unit)
        P.set_width(self.unit, 88)
        P.set_width(self.hrms, P.WIDE_W - 88 - lay.spacing())
        self.ea = self.entry("ea", 2, 10, "%", 0.1)
        self.warn = {}                                     # ausschalten kann eine Warnung nur der Nutzer selbst, nie ein Preset
        for art in ("hrms", "ea"):
            t = self.warn[art] = self.add(_check(T("pre_v_off_" + art)))
            t.toggled.connect(self._warn)

    def _warn(self, _on):
        self.set(off=[art for art, t in self.warn.items() if not t.isChecked()] or None)

    def notes(self):
        return [T("pre_rules_hint")]

    def pack(self, key, v):
        if key == "hrms":
            return {self.unit.currentData() or "ppm": round(v, 4)} if v > 0 else None
        return super().pack(key, v)

    def _unit(self, _u):
        self.set(hrms=self.pack("hrms", self.hrms.src.value()))

    def sync(self, vals):
        own, lim = self.own() is not None, (vals or {}).get("hrms") or {}
        for w in (self.hrms, self.ea):
            w.row.setVisible(own)
        self.unit.show_data("mz" if lim.get("mz") else "ppm" if lim or self.unit.currentIndex() < 0 else self.unit.currentData())
        self.show_entry(self.hrms, lim.get("mz") or lim.get("ppm"))
        self.show_entry(self.ea, (vals or {}).get("ea"))
        for art, t in self.warn.items():
            t.blockSignals(True)
            t.setChecked(not PRE.is_off(vals, art))
            t.blockSignals(False)

    def rows(self, vals):
        if self.own() is not None:
            return []
        at = lambda k: PRE.origin("rules", vals, k)       # noqa: E731
        out, plain = [], []
        for art in ("hrms", "ea"):
            lim, name = vals.get(art), T("pre_v_" + art)
            text = PRE.hrms_text({"hrms": lim} if lim else None) if art == "hrms" else PRE.ea_text({"ea": lim} if lim else None)
            if lim and art == "hrms" and lim.get("upto"):
                name += " (" + T("pre_v_hrms_long", m=f"{lim['upto']:g}") + ")"
            if lim:
                out.append((name, "≤ " + text, at(art)))
            else:                                          # nie still ohne Grenze: übliche Schwelle, und das steht da
                plain.append(f"{name}: ≤ {text}")
        if vals.get("either"):
            out.append((T("pre_v_either"), T("pre_v_either_t"), at("either")))
        if vals.get("nmr"):
            n = vals["nmr"]
            text = ", ".join(f"{s} {d}" for s, d in zip(("¹H", "¹³C", "J"), n))
            out.append((f"{T('pre_v_nmr')} ({T('pre_v_nmr_t')})", text, at("nmr")))
        self.none.setText("" if not plain else "; ".join(plain) + f" ({T('pre_usual')})")
        return out

    def refresh(self):
        if not hasattr(self, "none"):
            self.none = _hint("")
            self.form.insertWidget(self.form.indexOf(self.values) + 1, self.none)
        self.none.setText("")
        super().refresh()
        self.none.setVisible(bool(self.none.text()))
        P.refit(self)


# -- Prüfung ----------------------------------------------------------------------------------------------------------------------------------------------
class _Mark(QWidget):
    """Zeichen vor einer Zeile: Haken, Warnung oder Strich; nie nur an der Farbe zu erkennen."""

    def __init__(self):
        super().__init__()
        self.status = "ok"
        self.setFixedSize(18, 20)

    def set_status(self, status):
        self.status = status
        self.setToolTip(T("sic_" + status))
        self.setAccessibleName(T("sic_" + status))
        self.update()

    def paintEvent(self, _ev):
        c, p = STYLE.colors(), P._painter(self)
        name, role = {"ok": ("check", "text2"), "bad": ("alert", "warn"), "open": ("", "text2")}[self.status]
        if name:
            P.draw_icon(p, self, name, c[role], QRect(0, 2, 16, 16), 16)
        else:
            p.setPen(c[role])
            p.drawText(QRect(0, 1, 16, 18), Qt.AlignCenter, "–")


class _CheckRow(P.FieldRow):
    def __init__(self, card):
        super().__init__()
        self.card, self.line = card, None
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(8)
        self.mark = _Mark()
        self.name, self.detail = P.label("", "text"), _hint("")
        self.name.setWordWrap(True)
        self.src = _hint("")
        v = QVBoxLayout()
        v.setSpacing(1)
        for w in (self.name, self.detail, self.src):
            v.addWidget(w)
        self.b = P.TextButton(T("sic_show"))
        self.b.clicked.connect(lambda: self.card.show_item.emit(self.line.entry, self.line.tab, self.line.ref))
        h.addWidget(self.mark, 0, Qt.AlignTop)
        h.addLayout(v, 1)
        h.addWidget(self.b, 0, Qt.AlignTop)

    def show_line(self, x):
        self.line = x
        self.mark.set_status(x.status)
        self.name.setText(x.title)
        self.name.setProperty("strong", x.status == "bad")
        P.ink(self.name, "text" if x.status != "ok" else "text2")
        for lb, text in ((self.detail, x.detail), (self.src, "" if x.status != "bad" and x.source != T("pre_usual") else f"{x.source} · {T('pre_' + x.must)}" if x.must else x.source)):
            lb.setText(text)
            lb.setVisible(bool(text))
        self.setToolTip(x.tip)
        self.b.setVisible(x.status != "ok" and bool(x.tab or x.ref))
        self.b.setAccessibleName(f"{T('sic_show')}: {P.plain(x.title)} {P.plain(x.detail)}")


class CheckCard(P.Topic):
    """Ergebnis der Prüfung: zuerst, was nicht erfüllt ist, dann nicht Prüfbares, dann Erfülltes."""
    changed = Signal()
    counted = Signal(int)
    show_item = Signal(str, str, str)

    def __init__(self, access):
        super().__init__(T("pre_check"))
        self.acc, self.lines, self.bad = access, [], 0
        self.list = self.add(P.RowList(lambda _i: _CheckRow(self)))
        self.b = P.TextButton(T("sic_measure"), tip=T("sic_measure_tip"))
        self.b.clicked.connect(self.measure)
        self.row_b = self.line(self.b)
        self.row_b.setVisible(not access.project)
        self.refresh()

    def measure(self):
        self.acc.measure()
        self.refresh()
        self.changed.emit()

    def refresh(self):
        doc = self.acc.doc()
        if doc is None:                                    # neuere Fassung: nichts raten
            self.lines = [CHK.Line("version", "open", T("si_doc_version"))]
        else:
            self.lines = CHK.check(doc, self.acc.chapters(), self.acc.report(), self.acc.data())
        order = {"bad": 0, "open": 1, "ok": 2}
        self.lines.sort(key=lambda x: order[x.status])
        for r, x in zip(self.list.set_count(len(self.lines), [(x.key, x.status, x.ref, x.detail) for x in self.lines]), self.lines):
            r.show_line(x)
        self.bad = CHK.bad(self.lines)
        self.info = T("sic_n_bad", n=self.bad) if self.bad else ""
        P.refit(self)
        self.counted.emit(self.bad)
