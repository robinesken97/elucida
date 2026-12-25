"""elucida/tabs/other.py - Tab „Weitere“: fremde Abbildungen (PDF/SVG/PNG aus anderen Programmen) unverändert in die SI,
je mit Unterschrift und Kapitel (bestehendes SI-Kapitel oder eigene Überschrift; in der Gesamt-SI eigenes Kapitel am
Ende). Seitenverhältnis bleibt, zwei Abbildungen je Seite wie alle anderen (SI.two_per_page). Nie im Datenpaket.
"""
from __future__ import annotations

import html
import shutil
import uuid
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QHeaderView, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from elucida.app import project as PRJ, style as STYLE
from elucida.app import removal as RM
from elucida.app.i18n import T
from elucida.app.style import make_form
from elucida.si import flow as FLOW
from elucida.tabs import base as TABS

EXTS = (".pdf", ".svg", ".png")
# Kapitel der SI (Schlüssel wie si/publication_si.SECTIONS) für fremde Abbildungen; „new“ = eigene Überschrift
CHAPTERS = (("nmr", "NMR Spectra"), ("irms", "IR and Mass Spectra"), ("uvvis", "UV-Vis Spectroscopy"),
            ("epr", "EPR Spectroscopy"), ("cv", "Cyclic Voltammetry"), ("sec", "Spectroelectrochemistry"),
            ("hcell", "H-Cell Cycling"),             ("xray", "X-Ray Characterization Data"), ("dft", "Computational Section"), ("new", ""))
RENDER_DPI = 200


def render_rgba(path, dpi=RENDER_DPI):
    """Erste Seite (PDF/SVG) bzw. das Bild (PNG) als RGBA-Array für die Vorschau/den PNG-Ersatz."""
    from elucida.core.images import open_mupdf
    if Path(path).suffix.lower() == ".png":
        from PIL import Image
        with Image.open(path) as im:
            return np.asarray(im.convert("RGBA"))
    with open_mupdf(path) as doc:
        pix = doc[0].get_pixmap(dpi=int(dpi), alpha=True)
        return np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)


def natural_cm(path):
    """Natürliche Größe [cm] (Breite, Höhe): PDF/SVG aus der Seite (pt), PNG aus Pixeln und dpi (sonst 300 dpi)."""
    if Path(path).suffix.lower() == ".png":
        from PIL import Image
        with Image.open(path) as im:
            dpi = (im.info.get("dpi") or (300, 300))[0] or 300
            return im.width / dpi * 2.54, im.height / dpi * 2.54
    from elucida.core.images import open_mupdf
    with open_mupdf(path) as doc:
        r = doc[0].rect
        return r.width / 72 * 2.54, r.height / 72 * 2.54


def word_image(path, out_dir, stem):
    """-> ("image", PNG, b, h, SVG|None) für SI.write_docx: PNG unverändert; SVG unverändert + PNG-Ersatz; PDF als
    Vektor (SVG, Text als Pfade) + PNG-Ersatz. Breite höchstens Satzspiegel, Seitenverhältnis wie die Datei."""
    from elucida.core.images import open_mupdf
    p, out_dir = Path(path), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    w, h = natural_cm(p)
    if w > TABS.SI_MAX_W_CM:
        w, h = TABS.SI_MAX_W_CM, h * TABS.SI_MAX_W_CM / w
    ext = p.suffix.lower()
    if ext == ".png":
        return ("image", str(p), w, h, None)
    png = out_dir / f"{stem}.png"
    with open_mupdf(p) as doc:
        doc[0].get_pixmap(dpi=300, alpha=False).save(str(png))
        if ext == ".svg":
            svg = p
        else:
            svg = out_dir / f"{stem}.svg"
            svg.write_text(doc[0].get_svg_image(text_as_path=True), encoding="utf-8")
    return ("image", str(png), w, h, str(svg))


def heading_of(e):
    return (e.get("heading") or "").strip() if e.get("chapter") == "new" else ""


class OtherTab(TABS.FigureTab):
    """Tab „Weitere“ (ganz am Ende): Abbildungen anderer Programme mit Unterschrift und Kapitel."""
    LINE_STYLE = False                 # Moleküle bzw. fremde Bilder: keine Linienbreiten der Stilkarte
    STATE_KEY = "other"
    GUIDE, GUIDE_ACTION = "other", ("guide_add", "add_files")
    DRAG_HINT = "drag_hint_plain"                        # fremde Abbildungen: keine Einblendung am Mauszeiger
    MAIN_SI = True                                       # fremde Abbildungen gehen nur in die SI (Nutzerwunsch)
    TEXT_OPTS = ()                                       # fertige Abbildungen: keine Karte „Schrift und Rahmen“
    RESET_KEEP = ("entries", "current")
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, entries=[], current=None)

    def copy_figure(self, tmp):               # fremde Dateien: kein eigenes SVG (Entscheidung 128 nennt nur eigene)
        return T("copy_fig_none")

    def common_box(self):                     # Dateien bleiben unverändert: keine Achsen/Größe/Formate
        g = QGroupBox()
        g.hide()
        return g

    def _sync_common(self):
        pass

    def collect_common(self):
        pass

    def arrange(self):
        pass

    def build_controls(self):
        g = QGroupBox(T("other_group"))
        v = QVBoxLayout(g)
        row = QHBoxLayout()                                 # Knopfreihe über der Liste wie in allen Tabs (Sichtung)
        for txt, fn in ((T("other_add"), self.add_files), ("↑", self.move_up), ("↓", self.move_down),
                        (T("remove"), self.remove)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.lst = QTableWidget(0, 2)                       # Tabelle wie überall (vorher eine schlichte Textliste)
        self.lst.setHorizontalHeaderLabels([T("nmr_file"), T("other_cap")])
        self.lst.verticalHeader().setVisible(False)
        self.lst.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.lst.setSelectionMode(QAbstractItemView.SingleSelection)
        self.lst.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.lst.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)   # Datei nach Inhalt, Unterschrift den Rest
        self.lst.setMinimumHeight(120)
        self.lst.currentCellChanged.connect(lambda row, *_: self.entry_selected(row))
        v.addWidget(self.lst)
        TABS.RowDrag(self.lst, self.move_row)
        STYLE.hide_when_empty(self.lst)
        self.lv.addWidget(g)
        self.det = QGroupBox(T("other_details"))
        f = make_form(self.det)
        self.ed_cap = QLineEdit()
        self.ed_cap.setPlaceholderText(T("other_cap_ph"))
        self.ed_cap.setToolTip(T("other_cap_tip"))
        f.addRow(T("other_cap"), self.ed_cap)
        self.cmb_chap = QComboBox()
        for k, title in CHAPTERS:
            self.cmb_chap.addItem(title or T("other_new_heading"), k)
        f.addRow(T("other_chapter"), self.cmb_chap)
        self.ed_head = QLineEdit()
        self.ed_head.setPlaceholderText(T("other_heading_ph"))
        f.addRow(T("other_heading"), self.ed_head)
        self.lv.addWidget(self.det)
        self.ed_cap.editingFinished.connect(self.details_changed)
        self.ed_head.editingFinished.connect(self.details_changed)
        self.cmb_chap.currentIndexChanged.connect(self.details_changed)
        self.sync_widgets()

    # -- Daten ------------------------------------------------------------------------------
    def entries(self):
        # .get: ein Tab, dessen Zustand beim Öffnen einer anderen Verbindung schon ersetzt ist, kann noch einmal zeichnen
        return self.st.get("entries", [])

    def entry(self):
        return next((e for e in self.entries() if e["uid"] == self.st.get("current")), None)

    def add_files(self):
        if not self.main.ensure_project():
            return
        ps, _ = QFileDialog.getOpenFileNames(self, T("other_add"), self.main.settings.value("last_dir", ""),
                                             f"{T('other_flt')} (*.pdf *.svg *.png);;{T('flt_all')}")
        self.load_files(ps)

    def load_files(self, ps):
        for p in ps:
            if Path(p).suffix.lower() not in EXTS:
                self.main.error(T("other_bad_ext", name=Path(p).name))
                continue
            p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
            try:
                natural_cm(p)
            except Exception as ex:
                self.main.error(f"{Path(p).name}: {ex}")
                continue
            e = dict(uid=uuid.uuid4().hex[:8], file=p, caption="", chapter="new", heading="")
            self.entries().append(e)
            self.st["current"] = e["uid"]
        self.sync_widgets()
        self.render()

    def move_up(self):
        es, e = self.entries(), self.entry()
        if e in es:
            self.move_row(es.index(e), es.index(e) - 1)

    def move_down(self):
        es, e = self.entries(), self.entry()
        if e in es:
            self.move_row(es.index(e), es.index(e) + 1)

    def move_row(self, src, dst):
        es = self.entries()
        e = es[src] if 0 <= src < len(es) else None
        if TABS.move_item(es, src, dst):
            self.st["current"] = e["uid"]
            self.sync_widgets()
            self.render()

    def remove(self, e=None):
        """Gewählte Abbildung (oder e) entfernen; die gezeigte bleibt stehen, wenn eine andere geht."""
        e = e or self.entry()
        if e is None:
            return False

        def drop():
            self.st["entries"] = [x for x in self.entries() if x is not e]
            if self.st.get("current") == e["uid"]:
                self.st["current"] = None
            self.sync_widgets()
            self.render()
        return RM.remove(self, [e], drop, Path(e["file"]).name)

    def entry_selected(self, i):
        if self._loading or not 0 <= i < len(self.entries()):
            return
        self.st["current"] = self.entries()[i]["uid"]
        self.sync_widgets()
        self.render()

    def details_changed(self, *_):
        e = self.entry()
        if self._loading or e is None:
            return
        e.update(caption=self.ed_cap.text().strip(), chapter=self.cmb_chap.currentData(),
                 heading=self.ed_head.text().strip())
        self.sync_widgets()
        self.render()

    def sync_widgets(self):
        self._loading = True
        es, e = self.entries(), self.entry()
        self.lst.setRowCount(len(es))
        for r, x in enumerate(es):
            self.lst.setItem(r, 0, QTableWidgetItem(Path(x["file"]).name))
            self.lst.setItem(r, 1, QTableWidgetItem(x.get("caption", "")))
            self.lst.item(r, 1).setToolTip(x.get("caption", ""))
        STYLE.fit_columns(self.lst)
        if e is not None:
            self.lst.selectRow(es.index(e))
        self.det.setEnabled(e is not None)
        self.ed_cap.setText((e or {}).get("caption", ""))
        self.ed_cap.setCursorPosition(0)                  # langer Text: Anfang zeigen, nicht das Ende
        self.cmb_chap.setCurrentIndex(max(0, self.cmb_chap.findData((e or {}).get("chapter", "new"))))
        self.ed_head.setText((e or {}).get("heading", ""))
        self.ed_head.setEnabled(e is not None and e.get("chapter") == "new")
        self._loading = False

    # -- Vorschau ------------------------------------------------------------------------------
    def render(self):
        """Gewählte (sonst erste) Abbildung unverändert anzeigen; leer -> Anleitung."""
        self.notes_begin()
        e = self.entry() or (self.entries()[0] if self.entries() else None)
        self.fig.clear()
        self.F = None
        try:
            if e is not None and Path(e["file"]).exists():
                img = self.cache(("otherimg", e["file"]), lambda: render_rgba(e["file"], 100))
                w, h = natural_cm(e["file"])
                self.host.set_figure_size(w / 2.54, h / 2.54)
                ax = self.fig.add_axes([0, 0, 1, 1])
                ax.imshow(img)
                ax.set_axis_off()
                self.F = ax
            elif e is not None:
                self.add_note(T("missing_file", p=e["file"]))
            self.preview_stack.setCurrentIndex(0 if self.F is None else 1)
            self.show_caption()
            self.canvas.draw_idle()
            self.notes_show()
        except Exception as ex:
            self.notes_show(error=ex)
        self.main.push_undo()

    # -- Export / SI ------------------------------------------------------------------------------
    def export_to(self, base: Path):
        """Dateien unverändert kopieren: <base>_1.pdf, <base>_2.png …"""
        base = Path(base)
        base.parent.mkdir(parents=True, exist_ok=True)
        files = []
        es = [e for e in self.entries() if Path(e["file"]).exists()]
        for e in self.entries():
            if e not in es:
                self.main.error(T("file_gone", name=Path(e["file"]).name))
        if not es:
            raise RuntimeError(T("tab_empty"))
        for k, e in enumerate(es, 1):
            dst = base.with_name(f"{base.name}_{k}{Path(e['file']).suffix.lower()}")
            shutil.copyfile(e["file"], dst)
            files.append(dst)
        return files

    def caption_html(self, e):
        return html.escape(e.get("caption") or "")

    def si_caption(self, name):
        """Unterschrift der angezeigten Abbildung (Reiter SI-Text, Fußleiste, Kopieren); je Bild eigene."""
        e = self.entry() or (self.entries()[0] if self.entries() else None)
        return self.caption_html(e) if e is not None else ""

    def show_caption(self):
        if getattr(self, "lbl_cap", None) is None:
            return
        self.lbl_cap.empty = T("other_cap_empty" if self.entries() else "si_caption_empty")
        cap = self.si_caption("")
        self.lbl_cap.setText("<b>Figure Sn</b>: " + cap if cap else "")

    def chapter_blocks(self, out_dir, name):
        """-> [(Kapitelschlüssel bzw. „new:<Überschrift>“, [image, figcap])] in Reihenfolge der Liste."""
        out = []
        for k, e in enumerate(self.entries()):
            if not Path(e["file"]).exists():
                continue
            img = word_image(e["file"], out_dir, f"{TABS.core.safe_name(name)}_other_{k}")
            key = "new:" + (heading_of(e) or "Further figures") if e.get("chapter", "new") == "new" else e["chapter"]
            out.append((key, [img, ("figcap", self.caption_html(e))]))
        return out

    def si_figure(self, out_dir, name):
        """Einzel-SI: Abbildungen in Listenfolge, eigene Überschriften davor (einmal je Überschrift)."""
        out, seen = [], set()
        for key, bl in self.chapter_blocks(out_dir, name):
            if key.startswith("new:") and key not in seen:
                seen.add(key)
                bl = [("heading", key[4:])] + bl           # reiner Text: `write_docx` maskiert selbst
            out += FLOW.tag(bl, "other", key[4:] if key.startswith("new:") else key)
        return out
