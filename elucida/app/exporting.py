"""„Exportieren“ überall gleich: jede Ansicht (Abbildung, Tabelle, Text) und jeder Tab, jeder Vergleich, Reaktionspfad,
Synthese und Verbindung in denselben Formaten. Gerechnet und gezeichnet wird mit den vorhandenen Exporten der Tabs
(`export_to`, `table_files`, `docx_blocks`); hier kommt dazu, was ihnen fehlt: Auswahl der Formate, Folien (PPTX) mit Bild,
Unterschrift und Tabellen, ein Word-Dokument, Tabellen als Bild. Das Popover steht in `export_popup.py`.

Ansicht (`Source.view`): „figure“, „table“ oder „text“ der gezeigten Seite; „alles“ = der ganze Tab. Dateinamen der
Bilder und Daten sind in beiden Fällen dieselben, eine einzeln exportierte Abbildung ersetzt also genau ihre Datei; Sammel-
dateien (PPTX, Word, Excel) einer Ansicht heißen anders als die des ganzen Tabs."""
import base64
import contextlib
import html
import re
import shutil
import traceback
from pathlib import Path

from PySide6.QtWidgets import QLabel, QTableWidget

from elucida.app import export_run as EXPRUN
from elucida.app import project as PRJ
from elucida.app import si_doc as SIDOC
from elucida.app import style as STYLE
from elucida.app.i18n import T, to_en
from elucida.core import tables as TBL
from elucida.core import uvvis as core
from elucida.si import lines as SI
from elucida.si import pptx as PPTX
from elucida.si import presets as PRE
from elucida.tabs import base as TABS

FIGS, DATA, TEXT = ("svg", "pptx", "pdf", "png"), ("csv", "xlsx"), ("docx",)
KINDS = FIGS + DATA + TEXT
TEXT_SUFFIXES = {".docx", ".txt"}


def kind_of(path) -> str:
    """Format, zu dem eine Exportdatei gehört (Schalter im Popover). Daten ohne eigenen Schalter (xyz, cube, EasySpin)
    kommen mit CSV, SI-Texte mit Word, die ChemDraw-Dateien der Komposition mit SVG."""
    p = Path(path)
    ext = p.suffix.lower()
    if ext[1:] in KINDS:
        return ext[1:]
    if ext in (".cdxml", ".cdx", ".emf"):
        return "svg"
    if ext == ".txt" and p.name.endswith(PRJ.SI_SUFFIXES):
        return "docx"
    if ext in (".jpg", ".jpeg", ".tif", ".tiff"):
        return "png"
    return "csv"


def owner_of(main):
    return getattr(main, "owner", main)


@contextlib.contextmanager
def formats(main, kinds):
    """Formate für die vorhandenen Exporte des Tabs: PPTX und Word brauchen SVG und PNG als Zwischenbild."""
    slides = "pptx" in kinds or "docx" in kinds
    fmt = {"pdf": "pdf" in kinds, "svg": "svg" in kinds or slides, "png": "png" in kinds or slides}
    if not any(fmt.values()):
        fmt["svg"] = True                                    # nur Daten: das billigste Bild, wird nicht abgelegt
    keep = main.__dict__.get("_fmt_override")
    main.__dict__["_fmt_override"] = fmt
    try:
        yield fmt
    finally:
        if keep is None:
            main.__dict__.pop("_fmt_override", None)
        else:
            main.__dict__["_fmt_override"] = keep


# ---------------------------------------------------------------------------- Bilder ergänzen
def size_cm(path):
    """Größe eines Bilds in cm: SVG aus width/height, sonst Pixel und dpi."""
    p = Path(path)
    if p.suffix.lower() == ".svg":
        head = p.read_text(encoding="utf-8", errors="ignore")[:4000]
        m = re.search(r"<svg[^>]*>", head, re.S)
        vals = [re.search(rf'\b{k}="([\d.]+)(pt|px|cm|mm|in|)"', m.group(0)) if m else None for k in ("width", "height")]
        if all(vals):
            f = {"pt": 2.54 / 72, "px": 2.54 / 96, "": 2.54 / 96, "cm": 1.0, "mm": 0.1, "in": 2.54}
            return tuple(float(v.group(1)) * f[v.group(2)] for v in vals)
    from PIL import Image
    with Image.open(p) as im:
        dpi = (im.info.get("dpi") or (300, 300))[0] or 300
        return im.width / dpi * 2.54, im.height / dpi * 2.54


def raster_svg(png, svg):
    """Bild, das es nur als Pixel gibt (Foto, Ausschnitt eines Berichts): SVG in richtiger Größe mit dem ganzen Bild."""
    w, h = size_cm(png)
    data = base64.b64encode(Path(png).read_bytes()).decode()
    Path(svg).write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<svg xmlns="http://www.w3.org/2000/svg" '
        f'xmlns:xlink="http://www.w3.org/1999/xlink" width="{w:.4f}cm" height="{h:.4f}cm" viewBox="0 0 {w:.4f} {h:.4f}">'
        f'<image width="{w:.4f}" height="{h:.4f}" xlink:href="data:image/png;base64,{data}"/></svg>\n', encoding="utf-8")
    return Path(svg)


def raster_pdf(png, pdf):
    import pymupdf
    w, h = (v / 2.54 * 72 for v in size_cm(png))
    with pymupdf.open() as doc:
        page = doc.new_page(width=w, height=h)
        page.insert_image(page.rect, filename=str(png))
        doc.save(str(pdf), deflate=True)
    return Path(pdf)


def vector_files(src, stem, kinds, dpi=600):
    """Fertige Vektorgrafik (SVG oder PDF, auch bytes einer PDF) als <stem>.svg/.pdf/.png; Text im SVG immer als Pfade."""
    import pymupdf
    from elucida.core.images import open_mupdf, svg_defs_first
    out = []
    if not isinstance(src, bytes) and Path(src).suffix.lower() == ".svg":     # Clip-Pfade vor den Kurven, sonst ragt in PDF
        own = Path(stem).with_name(Path(stem).name + ".src.svg")              # und PNG etwas über die Achse (MuPDF)
        shutil.copyfile(src, own)
        try:
            svg_defs_first(own)
        except UnicodeDecodeError:                                            # fremde Kodierung: unverändert
            pass
        src = own
    doc = pymupdf.open("pdf", src) if isinstance(src, bytes) else open_mupdf(src)
    with doc:
        page = doc[0]
        if "svg" in kinds:
            p = PRJ.with_ext(stem, ".svg")
            if not isinstance(src, bytes) and Path(src).suffix.lower() == ".svg" and b"<text" not in Path(src).read_bytes():
                shutil.copyfile(src, p)
            else:
                p.write_text(page.get_svg_image(text_as_path=True), encoding="utf-8")
            out.append(p)
        if "pdf" in kinds:
            p = PRJ.with_ext(stem, ".pdf")
            if doc.is_pdf:
                with pymupdf.open() as one:
                    one.insert_pdf(doc, from_page=0, to_page=0)
                    one.save(str(p), deflate=True, garbage=3)
            else:
                p.write_bytes(doc.convert_to_pdf())
            out.append(p)
        if "png" in kinds:
            p = PRJ.with_ext(stem, ".png")
            pix = page.get_pixmap(dpi=int(dpi), alpha=False)
            pix.set_dpi(int(dpi), int(dpi))
            pix.save(str(p))
            out.append(p)
    return out


def complete(files, fmt):
    """Bilder, die ein Export nur als PNG schreibt (Pixelbild aus einem Bericht), auch als SVG und PDF."""
    files = [Path(f) for f in files]
    have = {f.name for f in files}
    out = list(files)
    for png in [f for f in files if f.suffix.lower() == ".png"]:
        for ext, make in ((".svg", raster_svg), (".pdf", raster_pdf)):
            p = PRJ.with_ext(png.with_name(png.stem), ext)
            if fmt.get(ext[1:]) and p.name not in have:
                out.append(make(png, p))
    return out


# ---------------------------------------------------------------------------- Tabellen
def _cell(v):
    """Angezeigter Text -> kleines HTML: Formelzeichen wie am Bildschirm, echtes Minus vor Zahlen."""
    t = re.sub(r"(?<![\w.])-(?=[\d.])", "−", str(v))
    h = STYLE.sci_html(html.escape(t, quote=False)).replace("\n", "<br>")
    return re.sub(r"<(?!/?(?:b|i|sub|sup)>|br\s*/?>)[^>]*>", "", h).replace("\u2060", "")


def grid_table(title, head, rows):
    return PPTX.Table(title, [_cell(h) for h in head], [[_cell(c) for c in r] for r in rows])


def read_grid(t):
    """Beliebige Tabelle des Bildschirms: (Kopf englisch, Zeilen) genau wie angezeigt, auch Auswahlfelder in Zellen."""
    if hasattr(t, "file_table"):
        return t.file_table()
    cols = [c for c in range(t.columnCount()) if not t.isColumnHidden(c)
            and t.horizontalHeaderItem(c) is not None and t.horizontalHeaderItem(c).text()]

    def text(r, c):
        w, it = t.cellWidget(r, c), t.item(r, c)
        return w.currentText() if hasattr(w, "currentText") else it.text() if it is not None else ""
    return ([to_en(t.horizontalHeaderItem(c).text()) for c in cols],
            [[text(r, c) for c in cols] for r in range(t.rowCount()) if not t.isRowHidden(r)])


def strings(x):
    """Alle Texte in einem gespeicherten Zustand (Namen, Beschriftungen des Nutzers), Pfade auch als Dateiname."""
    if isinstance(x, str):
        return {x, Path(x).name, Path(x).stem} if x and len(x) < 1000 else set()
    vals = x.values() if isinstance(x, dict) else x if isinstance(x, (list, tuple)) else ()
    return set().union(*(strings(v) for v in vals)) if vals else set()


def grid_title(g, tabs):
    """Überschrift einer Tabelle (englisch): ihr Name, sonst die Beschriftung darüber, sonst der Name der Seite."""
    if getattr(g, "sheet", ""):
        return g.sheet
    lay = g.parentWidget().layout() if g.parentWidget() is not None else None
    for i in range(lay.indexOf(g) - 1, -1, -1) if lay is not None else ():
        w = STYLE.item_at(lay, i).widget()
        if isinstance(w, QTableWidget):
            break
        if isinstance(w, QLabel) and not w.isHidden() and w.text():
            t = html.unescape(re.sub(r"<[^>]+>", "", w.text())).strip(" :")
            if t and len(t) <= 60:
                return to_en(t)
            break
    page = next((i for i in range(tabs.count()) if tabs.widget(i).isAncestorOf(g)), -1)
    return to_en(tabs.tabText(page)) if page >= 0 else "Results"


def to_markup(h):
    """Kleines HTML -> Tabellen-Markup der SI (*kursiv*, _{tief}, ^{hoch})."""
    from elucida.tabs.xray import esc_markup
    out = ""
    for t, st in SI.html_runs(h):
        if "br" in st:
            out += "\n"
            continue
        t = esc_markup(t)
        t = f"_{{{t}}}" if "sub" in st else f"^{{{t}}}" if "sup" in st else t
        out += f"*{t}*" if "i" in st and t.strip() else t
    return out


def table_blocks(t):
    """`PPTX.Table` -> Word-Blöcke (Überschrift, Tabelle, Fußnote)."""
    title = re.sub(r"</?b>", "", t.title).rstrip(".")
    bold = tuple(j for j in range(len(t.header)) if t.rows and all(r[j].startswith("<b>") or not r[j] for r in t.rows)
                 and any(r[j] for r in t.rows))
    return ([("tabcap", to_markup(title), "")] if title else []) + [
        ("params", [to_markup(h) for h in t.header], [[to_markup(c) for c in r] for r in t.rows],
         {"fit": True, "bold_cols": bold})] + ([("note", to_markup(t.note))] if t.note else [])


def table_picture(tables, stem, kinds):
    """Tabellen einer Ansicht als Bild (Vektor): <stem>.svg/.pdf/.png, Dreilinien-Tabelle wie auf der Folie. Eigene
    PDF-Seite in genau der Größe der Tabellen, Text als Pfade im SVG."""
    import pymupdf
    css = "body{font-family:sans-serif;font-size:10pt} td,th{padding:2.5pt 6pt;text-align:center;white-space:nowrap} " \
          "th{font-weight:bold} .l{text-align:left} p{margin:0 0 5pt 0;text-align:center}"
    from elucida.si import pptx_table as TAB
    parts, width, height = [], 0.0, 0.0
    size = 10
    for t in tables:
        ws = TAB.widths(t.header, t.rows, size, 1e6) or [80.0] * len(t.header)
        hh, hs = TAB._heights(t.header, t.rows, ws, size)
        note = t.note
        parts.append((t, ws, hh, hs, note))
        width = max(width, sum(ws), min(420.0, TAB._measure(t.title)[0] * size + 12))
    m = 8.0
    doc = pymupdf.open()
    try:
        for t, ws, hh, hs, note in parts:
            height += TAB._wrapped(t.title, width / size) * size * TAB.LINE + 8 + hh + sum(hs) + 18
            height += TAB._wrapped(note, width / size) * size * TAB.LINE + 4 if note else 0
        page = doc.new_page(width=width + 2 * m, height=height + m)
        y = m

        def put(rect, h, align="center", bold=False):
            h = f"<div style='text-align:{align}'>{'<b>' + h + '</b>' if bold else h}</div>"
            page.insert_htmlbox(rect, h, css=css, scale_low=0.5)
        for t, ws, hh, hs, note in parts:
            if t.title:
                hc = TAB._wrapped(t.title, width / size) * size * TAB.LINE + 6
                put(pymupdf.Rect(m, y, m + width, y + hc), t.title)
                y += hc
            x0 = m + (width - sum(ws)) / 2
            line = lambda yy, w: page.draw_line((x0, yy), (x0 + sum(ws), yy), color=(0, 0, 0), width=w)     # noqa: E731
            line(y, 1.0)
            for i, (cells, h) in enumerate(zip([t.header] + list(t.rows), [hh] + hs)):
                x = x0
                for j, (c, w) in enumerate(zip(cells, ws)):
                    if c:
                        put(pymupdf.Rect(x + 3, y + TAB.PAD_Y, x + w - 3, y + h + TAB.PAD_Y), c, "left" if j == 0 else "center", i == 0)
                    x += w
                y += h
                if i == 0:
                    line(y, 0.75)
            line(y, 1.0)
            if note:
                hn = TAB._wrapped(note, width / size) * size * TAB.LINE + 4
                put(pymupdf.Rect(m, y + 3, m + width, y + 3 + hn), note, "left")
                y += hn
            y += 18
        doc.subset_fonts()
        data = doc.tobytes(garbage=3, deflate=True)
    finally:
        doc.close()
    return vector_files(data, stem, kinds, dpi=300)


# ---------------------------------------------------------------------------- Quellen
class Source:
    """Was die gezeigte Ansicht exportieren kann. `owner` = Hauptfenster (Meldung, Protokoll)."""
    ALL = KINDS                                              # Formate für „alles“
    OWN_DOCX = False                                         # schreibt seine Word-Datei selbst
    FIT = False                                              # Bildstil der SI: fertige Bilder auf seine Größe bringen

    def __init__(self, owner, main=None):
        self.owner, self.main = owner, main or owner

    def missing(self):
        """Warum es nichts zu exportieren gibt (Text), sonst ''."""
        return ""

    def view(self):
        """(Art „figure“|„table“|„text“, Formate, Name für Sammeldateien) der gezeigten Seite oder None."""
        return None

    def prepare(self):
        """Das Exportfenster ist offen: was lange dauert, schon im Hintergrund rechnen."""

    # -- vom Tab
    def name(self):
        return self.main.export_name()

    def folder(self):
        return Path(self.main.project_dir)

    def stem(self):
        raise NotImplementedError

    def write(self, base):
        raise NotImplementedError

    def caption(self, path):
        """Unterschrift (HTML) zu einer Bilddatei; ohne eigene der Name der Verbindung, nie etwas Erfundenes."""
        return f"<b>{html.escape(self.name())}</b>"

    def tables(self):
        return []

    def texts(self):
        """Word-Blöcke mit Text (SI-Zeilen, Methodentext)."""
        return []

    def place(self, files):
        return PRJ.place_exports(self.folder(), files)

    def retire(self, files, kinds):
        return []

    # -- gemeinsam
    def run(self, kinds, scope="all"):
        """Exportieren -> [Pfade] (leer nach einer Fehlermeldung). kinds: Teilmenge von KINDS."""
        owner = self.owner
        kinds = [k for k in KINDS if k in kinds]
        if self.missing() or not kinds:
            owner.notify(self.missing() or T("exp_pick_format"), ms=8000)
            return []
        busy = STYLE_busy()
        with owner.collecting_skips(), busy, EXPRUN.running(owner, T("export_running"), 1), SIDOC.styled(self.main) as style:
            stage = None
            try:
                base = PRJ.staging(self.folder(), "all") / self.stem()
                stage = base.parent
                with formats(self.main, kinds) as fmt:
                    files = self.write_view(base) if scope == "view" else self.write(base)
                    files = complete(files, fmt)
                    if self.FIT and (scope == "all" or (self.view() or ("",))[0] == "figure"):
                        TABS.fit_files(files)
                files += self.collect(base, files, kinds, scope)
                tiff = PRE.more_formats(style) and set(kinds) & set(FIGS)      # verlangt der Bildstil: neben jedem Bildformat
                files = [f for f in dict.fromkeys(map(Path, files)) if (kind_of(f) in kinds or tiff and f.suffix == ".tif") and f.is_file()]
                if not files:
                    raise RuntimeError(owner.skips_text() or T("exp_nothing"))
                out = self.place(files)
            except EXPRUN.Cancelled:
                owner.notify(T("export_cancelled"), ms=8000)
                return []
            except PermissionError as ex:
                p = Path(getattr(ex, "filename", None) or "")
                owner.notify(T("exp_locked", p=p.name, d=str(p.parent)), ms=0)
                return []
            except Exception as ex:
                owner.log_signal.emit(traceback.format_exc())
                owner.notify(T("exp_failed", e=str(ex) or type(ex).__name__), ms=0)
                return []
            finally:
                if stage is not None:
                    shutil.rmtree(stage, ignore_errors=True)
            used = self.retire(out, kinds) if scope == "all" else []
            if style and any(kind_of(f) in FIGS for f in out):
                used = [SIDOC.style_line(style)] + list(used)
            told(owner, out, used)
        return out

    def slides(self, files):
        """[(PNG, Breite, Höhe, SVG, Unterschrift)] der Bilder unter `files`."""
        out, by = [], {}
        for f in map(Path, files):
            if f.suffix.lower() in (".svg", ".png", ".emf"):
                by.setdefault(f.name[:-4], {})[f.suffix.lower()] = f
        for got in by.values():
            png, svg = got.get(".png") or got.get(".emf"), got.get(".svg")
            if png is not None:
                w, h = size_cm(svg or png)
                out.append((str(png), w, h, str(svg) if svg else None, self.caption(svg or png)))
        return out

    def collect(self, base, files, kinds, scope):
        """Sammeldateien: PPTX, Word und (bei einer Ansicht) Excel."""
        v = self.view() if scope == "view" else None
        stem = base if v is None or not v[2] else base.with_name(base.name + v[2])
        out, have = [], {Path(f).name for f in files}
        if not {"pptx", "docx"} & set(kinds):
            return out
        figs = self.slides(files) if v is None or v[0] == "figure" else []
        tabs = self.tables() if v is None else self.view_tables() if v[0] == "table" else []
        if "pptx" in kinds and (figs or tabs):
            out.append(PPTX.write_pptx(PRJ.with_ext(stem, ".pptx"), figs + tabs))
        p = PRJ.with_ext(stem, ".docx")
        if "docx" in kinds and p.name not in have and not self.OWN_DOCX:
            blocks = []
            for f in figs:
                w, h = f[1:3]
                k = min(1.0, TABS.SI_MAX_W_CM / w, 22.0 / h)
                blocks += [("image", f[0], w * k, h * k, f[3]), ("figcap", f[4])]
            for t in tabs:
                blocks += table_blocks(t)
            if v is not None and v[0] == "text":
                blocks += self.si_text() or self.captions() + self.texts()
            elif v is None or v[0] == "figure":
                blocks += self.texts()
            if blocks:
                out.append(SI.write_docx(p, blocks) or p)
        return out

    def si_text(self):
        """Eigener SI-Text der Seite „SI-Text“ als Word-Blöcke, falls der Tab einen hat."""
        return []

    def captions(self):
        """Unterschrift der Hauptabbildung als Absatz (Seite „SI-Text“)."""
        cap = self.caption(PRJ.with_ext(Path(self.stem()), ".svg"))
        return [("text", "<b>Figure Sn</b>: " + cap)] if cap else []

    def view_tables(self):
        return self.tables()

    def shown_grids(self):
        """Tabellen (Widgets) der gezeigten Seite, deren Zahlen in den Dateien stehen müssen (Prüfung)."""
        return []

    def write_view(self, base):
        raise NotImplementedError


@contextlib.contextmanager
def STYLE_busy():
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        yield
    finally:
        QApplication.restoreOverrideCursor()


def told(owner, files, used=()):
    """Meldung: Dateinamen (höchstens drei), Sprung in den Ordner mit markierter Datei; ausgelassene Teile darunter."""
    names = [p.name for p in files]
    head = T("exp_done", f=", ".join(names[:3])) if len(names) <= 3 else T("exp_done_more", f=", ".join(names[:3]), n=len(names) - 3)
    owner.last_export = sorted({str(p.parent) for p in files})
    lines = [head] + [u for u in used if u]
    if owner.held_text():
        lines.append(owner.held_text())
    if owner.skips_text():
        lines.append(owner.skips_text())
    log = "\n".join([T("exp_done", f="")] + [f"  {p}" for p in files] + lines[1:])
    owner.notify("\n".join(lines), [(T("exp_show"), lambda p=files[0]: reveal(p))], ms=0 if owner.skips_text() else 30000,
                 log=log)
    owner._notice_place = owner._where()                      # verschwindet beim Wechsel zu einer anderen Verbindung


def reveal(path):
    """Datei im Ordner zeigen (Windows/macOS: markiert), sonst den Ordner öffnen."""
    import subprocess
    import sys
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    p = Path(path)
    if p.exists() and sys.platform == "win32":
        return subprocess.Popen(f'explorer /select,"{p}"')
    if p.exists() and sys.platform == "darwin":
        return subprocess.Popen(["open", "-R", str(p)])
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(p.parent)))


# -- Tabs mit Abbildung -------------------------------------------------------------------------------------------
def save_figure(F, stem, csv=True):
    """Fertig gebaute Abbildung in den Formaten ihres Tabs, Kurven als CSV -> Pfade."""
    fmts = [F.cfg["_main_fmt"]] + list(F.cfg["extra_formats"])
    F.cfg["output"], F.cfg["_base_dir"] = str(PRJ.with_ext(Path(stem).resolve(), "." + fmts[0])), Path(stem).resolve().parent
    F.export()
    out = [PRJ.with_ext(stem, "." + e) for e in fmts]
    curves = [c for c in getattr(F, "curves", None) or [] if len(c["x"]) and not c.get("aux")]
    if csv and curves:
        out.append(TABS.write_curves_csv(stem.with_name(stem.name + "_data.csv"), curves, F.cfg.get("xlabel", "x"),
                                         F.cfg.get("ylabel", "y")))
    return out


def new_fig():
    fig = TABS.MplFigure(figsize=(8, 6), dpi=TABS.PREVIEW_DPI)
    TABS.FigureCanvasAgg(fig)
    return fig


class TabSource(Source):
    """Tab mit Abbildung (auch im Vergleich und im Reaktionspfad)."""
    FIT = True

    def __init__(self, owner, tab):
        super().__init__(owner, tab.main)
        self.tab = tab

    def missing(self):
        t = self.tab
        if hasattr(t, "export_table"):                        # Eigenschaftstabelle: keine Abbildung
            return "" if t.export_table()[1] and t.tb.get("cols") else T("exp_missing_cmp")
        if t.F is None:
            t.ensure_rendered()
        if t.F is not None or any(g.rowCount() for g in self._named()):
            return ""
        for check in (lambda: t.calc_pages.figures(), lambda: t.tau.res is not None, lambda: t.qy.res is not None, lambda: t.el.results, lambda: t.pages.figures(),
                      lambda: t.figure_items(), lambda: t._ms_line[0], lambda: t._ir_line[0] or t._ram_line[0] or t._ea_line[0]):
            try:
                if check():
                    return ""
            except (AttributeError, IndexError):
                pass
        if hasattr(t, "KIND") and hasattr(t, "members"):
            if t.members() and not getattr(t, "btn_refresh", t).isHidden():      # Stand fehlt oder ist veraltet
                return T("exp_missing_state")
            return T("exp_missing_cmp") if not t.members() else T("exp_missing", w=T("exp_missing_kind"))
        k = getattr(t, "GUIDE", None) or getattr(getattr(t, "empty_guide", None), "key", None)
        from elucida.app.i18n import TEXTS
        return T("exp_missing", w=T(f"guide_{k}_files") if f"guide_{k}_files" in TEXTS else T("exp_missing_kind"))

    def _named(self):
        return [g for g in self.tab.findChildren(STYLE.FitGrid) if g.export_name and not g.isHidden()]

    def name(self):
        return (getattr(self.main, "compound", None) or {}).get("name") or self.main.export_name()

    def stem(self):
        page = getattr(self.main, "page", None)
        if page is not None and hasattr(page, "export_stem"):
            return PRJ.short_name(page.export_stem())
        return PRJ.export_stem(self.main.export_name(), self.tab.STATE_KEY)

    def folder(self):
        page = getattr(self.main, "page", None)
        return Path(page.out_dir()) if page is not None and hasattr(page, "out_dir") else Path(self.main.project_dir)

    def place(self, files):
        f = getattr(self.main, "place_exports", None)
        return f(files) if f is not None else super().place(files)

    def retire(self, files, kinds):
        f = getattr(self.main, "retire_exports", None)
        return f(self.tab.STATE_KEY, files, lambda n: kind_of(n) in kinds) if f is not None else []

    def write(self, base):
        if hasattr(self.tab, "export_table"):                 # Eigenschaftstabelle: eine Ansicht, auch als Bild
            return self.write_view(base, ("table", KINDS, ""))
        out = list(self.tab.export_to(base))
        return out + list(TABS.table_files(self.tab, base, out))

    # -- Unterschriften nach dem Dateinamen
    def caption(self, path):
        t, name = self.tab, self.name()
        rest = Path(path).stem[len(self.stem()):] if Path(path).name.startswith(self.stem()) else Path(path).stem
        try:
            return self._caption(t, name, rest) or super().caption(path)
        except Exception as ex:                               # nur diese Unterschrift fehlt
            self.owner.skip_part(ex, part=Path(path).name)
            return super().caption(path)

    def _caption(self, t, name, rest):
        if hasattr(t, "caption_for"):
            return t.caption_for(name, rest)
        if hasattr(t, "export_items"):                        # X-Ray
            for e, nm in sorted(t.export_items(), key=lambda x: -len(x[1])):
                tail = rest[len(nm):] if rest.startswith(nm) else None
                if tail in ("", "_packing", "_pxrd"):
                    return {"": t.caption, "_packing": t.pack_caption, "_pxrd": t.pxrd_caption}[tail](e)[1]
        if hasattr(t, "nbo") and hasattr(t, "pages"):         # DFT
            for k, _, cap in t.pages.figures():
                if rest == "_" + k:
                    return cap(name)
            for f, d, structs, part in t.nbo.items() if rest.startswith("_NBO") else ():
                p = "_NBO" + (f"_{core.safe_name(part)}" if part else "")
                if rest == p:
                    return t.nbo._with(f, lambda: t.nbo.caption(d, name))
                if rest == p + "_resonance":
                    return t.nbo.rs_caption(d, structs, name)
            for e, nm in self.geometries():
                if rest == nm:
                    return f"<b>{html.escape(e.get('name') or name)}</b>"
                for item in e.get("orbitals") or [] if rest.startswith(nm + "_") else ():
                    if rest == f"{nm}_{t.orb_short(e, item)}":
                        return t.orbital_caption(e, item, html.escape(e.get("name") or name))
        if rest == "_decay" and hasattr(t, "tau"):
            return t.tau.caption(name)
        if rest == "_electrolysis" and hasattr(t, "el"):
            return t.el.caption(name)
        if rest == "_quantum_yield" and hasattr(t, "qy"):
            return t.qy.caption(name)
        if rest in ("_spin", "_hfc") and hasattr(t, "calc_pages"):
            return t.calc_pages.caption(rest[1:], name)
        if rest.startswith("_NTO_") and hasattr(t, "nto"):
            s = next((s for s in t.nto.states() if s["name"] == rest[5:]), None)
            return t.nto.caption_html(s, name=name) if s else ""
        if hasattr(t, "titr_caption"):                        # Titration: gezeigte Ansicht ohne, die andere mit Namensteil
            from elucida.tabs.uvkin import TITR_VIEWS
            v = rest[1:] or t.view()
            if v in TITR_VIEWS:
                return t.titr_caption(name, v)
            if rest and v in t.views():                       # Bindung, Eyring, Verlauf neben der gezeigten Ansicht
                return t.caption_of(name, v)
        return t.si_caption(name)

    def si_text(self):
        """DFT: Rechnungen mit Energien und Koordinaten wie in der SI."""
        t = self.tab
        if not hasattr(t, "docx_blocks") or not any(t.calc_of(e) is not None for e in t.entries()):
            return []
        return t.docx_blocks(PRJ.work_dir(self.main.project_dir, t.STATE_KEY))

    def geometries(self):
        """[(Eintrag, Namensteil)] der Geometrien wie `DFTTab.export_to`."""
        from elucida.tabs.dft import export_names
        t = self.tab
        es = [e for e in t.entries() if t.geometry(e) is not None]
        return [(e, "_" + n if len(es) > 1 else "") for e, n in
                zip(es, export_names([e.get("name") or Path(e["file"]).stem for e in es]))]

    # -- Tabellen und Texte
    def tables(self):
        t = self.tab
        if hasattr(t, "export_table"):                        # Eigenschaftstabelle
            return PPTX.figures_from_blocks(t.si_blocks(None, t.page.item), tables=True)
        out = self.crystal() if hasattr(t, "crystal_table") else []
        TABS.table_sheets(t)                                  # zeichnet einen nie gezeigten Tab vorher
        gs = [g for g in t.findChildren(STYLE.FitGrid) if g.rowCount() and not g.isHidden() and (
            g.export_name or not hasattr(t, "crystal_table") and t.right_tabs.isAncestorOf(g))]
        return out + self._from_grids(gs)

    def crystal(self):
        """Kristalldaten und ausgewählte Bindungen/Winkel wie in der SI."""
        t, name, out = self.tab, f"<b>{html.escape(self.name())}</b>", []
        if t.entries():
            out.append(PPTX.table_from_markup(f"Crystal data and structure refinement for {name}.", *t.crystal_table()))
            h, r, notes = t.params_table()
            if r:
                out.append(PPTX.table_from_markup(f"Selected bond lengths [Å] and angles [°] for {name}.", h, r)
                           ._replace(note="<br>".join(PPTX.markup_html(n) for n in notes)))
        return out

    def _from_grids(self, grids):
        """Tabellen des Bildschirms als `PPTX.Table`; gleiche Überschriften bekommen eine Nummer."""
        out, used, own = [], {}, strings(getattr(self.tab, "st", None))    # Namen des Nutzers nie übersetzen
        for g in grids:
            head, rows = read_grid(g)
            if not rows or len(head) < 2:
                continue
            rows = [[c if c in own else to_en(c) for c in r] for r in rows]
            title = grid_title(g, self.tab.right_tabs)
            used[title] = used.get(title, 0) + 1
            title += f" {used[title]}" if used[title] > 1 else ""
            out.append(grid_table(f"{title[:1].upper() + title[1:]} of <b>{html.escape(self.name())}</b>.", head, rows))
        return out

    def texts(self):
        t, out = self.tab, []
        for a in ("_ms_line", "_ir_line", "_ram_line", "_ea_line"):
            ln = getattr(t, a, None)
            if ln and ln[0]:
                out.append(("text", ln[1] if len(ln) > 1 and ln[1] else html.escape(ln[0])))
        try:
            m = t.methods_text()
        except Exception as ex:
            self.owner.skip_part(ex, part=t.STATE_KEY)
            m = ""
        return out + [("text", SI.methods_html(p)) for p in (m or "").split("\n") if p.strip()]

    def prepare(self):
        t = self.tab
        if hasattr(t, "export_ahead") and t.right_tabs.currentWidget() is t.preview_stack:
            with SIDOC.styled(self.main):
                t.export_ahead(new_fig())

    # -- gezeigte Seite
    def _page(self):
        """(Namensteil, Zeichner(base) -> Pfade, Daten?) der gezeigten Abbildung, None = Tabelle oder Text."""
        t = self.tab
        cur = t.right_tabs.currentWidget()
        on = lambda w: w is not None and cur is not None and (cur is w or cur.isAncestorOf(w))     # noqa: E731
        built = lambda sfx, make: (sfx, lambda base: self._built(make, base.with_name(base.name + sfx)))   # noqa: E731
        if cur is t.preview_stack or t.right_tabs.indexOf(t.preview_stack) >= 0 and on(t.preview_stack):
            if t.F is None:
                return None
            if hasattr(t, "report_image") and t.report_image() is not None:
                return "", lambda base: [f for f in t.export_to(base) if kind_of(f) in FIGS]
            if t.STATE_KEY == "hrms":                          # Linienspektren stehen in _sticks.csv, nicht in Kurven
                return "", lambda base: [f for f in t.export_to(base) if kind_of(f) in FIGS or Path(f).name.endswith("_sticks.csv")]
            if getattr(t, "KIND", "") == "panels":             # Zusammenstellung: Kurven je Feld
                return "", t.export_to
            if hasattr(t, "figure_suffix"):                    # HPLC + TGA: eine Abbildung je Messung
                return built(t.figure_suffix(), t.copy_build)
            sfx = ""
            if hasattr(t, "export_items"):
                sfx = next((nm for e, nm in t.export_items() if e is t.entry()), "")
                sfx += "_packing" if t.pack(t.entry()).get("on") else ""
            elif hasattr(t, "nbo"):
                e = t.entry()
                sfx = next((nm for x, nm in self.geometries() if x is e), "")
                orbs, k = (e or {}).get("orbitals") or [], t.orb_index(e) if e else None
                if isinstance(k, int) and 0 <= k < len(orbs):
                    sfx += "_" + t.orb_short(e, orbs[k])
            return built(sfx, t.copy_build)
        if hasattr(t, "tau") and t.tau.res is not None and on(t.tau.stack):
            return "_decay", t.tau.export_to
        if hasattr(t, "el") and t.el.results and on(t.el.stack):
            return "_electrolysis", t.el.export_to
        if hasattr(t, "qy") and t.qy.res is not None and on(t.qy.stack):
            return "_quantum_yield", t.qy.export_to
        if hasattr(t, "calc_pages"):
            for k in t.calc_pages.figures():
                if on(t.calc_pages.groups[k]):
                    return f"_{k}", lambda base, k=k: self._epr(k, base)
        if hasattr(t, "nto") and on(t.nto.page) and t.nto.current() is not None and t.nto.pairs(t.nto.current())[0]:
            s = t.nto.current()
            return f"_NTO_{s['name']}", lambda base: t.nto.export_figure(
                base.with_name(f"{base.name}_NTO_{s['name']}"), s, [x for x in ("png", "svg", "pdf") if t.fmt().get(x)])
        if hasattr(t, "grp_pxrd_res") and on(t.grp_pxrd_res) and t.entry() is not None:
            e = t.entry()
            nm = next((n for x, n in t.export_items() if x is e), "")
            return built(nm + "_pxrd", lambda fig: t.build_pxrd(fig, e))
        if hasattr(t, "nbo") and hasattr(t, "pages"):
            pg = t.pages
            if on(pg.profile_page()):
                k = "IRC" if pg.prof.get("mode") == "irc" else "profile"
                return built("_" + k, lambda fig: pg.build(fig)[0])
            if on(pg.nics_group) and pg.nics_data()[0]:
                grid = any(d["grid"] for d in pg.nics_data()[0]) and (
                    pg.nics["show"] == "3d" or not any(d["scan"] for d in pg.nics_data()[0]))
                return built("_NICS3D" if grid else "_NICS", pg.nics_copy)
            if on(t.orbpanel.group):
                e, sfx = t.entry(), "_" + t.orbpanel.key_of(t.entry())
                return sfx, lambda base: self._built(lambda fig: t.orbpanel.build(fig, e), base.with_name(base.name + sfx)) \
                    + t.orbpanel.single_files(base, e)
            if on(t.acid_page.group):
                return built("_ACID", lambda fig: t.acid_page.build(fig, False)[0])
            if on(t.nbo.page):
                got = next((x for x in t.nbo.items() if x[0]["file"] == t.nbo.st["current"]), None)
                f, d, structs, part = got or (None, {}, None, "")
                sfx = "_NBO" + (f"_{core.safe_name(part)}" if part else "")
                if d.get("geometry") and t.nbo.host.isVisibleTo(t.nbo.page):
                    return built(sfx, lambda fig: t.nbo.build(fig, d, interactive=False))
                if structs and t.nbo.rs_host.isVisibleTo(t.nbo.page):
                    return sfx + "_resonance", lambda base: self._plain(
                        lambda fig: t.nbo.build_rs(fig, d, structs), base.with_name(base.name + sfx + "_resonance"))
        return None

    def _built(self, make, stem):
        F = make(new_fig())
        if F is None:
            raise RuntimeError(T("exp_nothing"))
        return save_figure(F, stem)

    def _plain(self, draw, stem):
        """Abbildung ohne `Figure.export` (Resonanzformeln)."""
        from elucida.core.images import save_paths
        fig, cfg, out = new_fig(), self.tab.base_cfg(), []
        draw(fig)
        for e in [cfg["_main_fmt"]] + cfg["extra_formats"]:
            out.append(PRJ.with_ext(stem, "." + e))
            save_paths(fig, out[-1], dpi=cfg["dpi"], facecolor="white")
        return out

    def _epr(self, kind, base):
        cp, stem = self.tab.calc_pages, base.with_name(f"{base.name}_{kind}")
        return save_figure(cp._offscreen(kind), stem, csv=False) + [cp.write_csv(kind, PRJ.with_ext(stem, ".csv"))
                                                                   or PRJ.with_ext(stem, ".csv")]

    def grids(self):
        """Sichtbare Tabellen der gezeigten Ergebnisseite."""
        cur = self.tab.right_tabs.currentWidget()
        if cur is None or cur is self.tab.preview_stack:
            return []
        out = [g for g in cur.findChildren(QTableWidget) if g.isVisibleTo(cur) and g.rowCount() and g.columnCount() > 1]
        return [g for g in out if not any(o is not g and o.isAncestorOf(g) for o in out)]

    def view(self):
        pg = self._page()
        if pg is not None:
            data = pg[0] in ("_decay", "_quantum_yield", "_electrolysis", "_spin", "_hfc") or bool(getattr(self.tab.F, "curves", None)) and (pg[0] == "" or hasattr(self.tab, "figure_suffix")) \
                or pg[0].endswith(("_pxrd", "_NICS", "_IRC")) or getattr(self.tab, "KIND", "") == "panels"
            return "figure", FIGS + (DATA if data else ()) + TEXT, pg[0] or "_figure"
        if hasattr(self.tab, "export_table"):
            return "table", KINDS, ""
        if self._crystal():
            return "table", KINDS, "_crystal_tables"
        if self.grids():
            return "table", KINDS, "_" + self._table_name()
        if self.texts() or self.tab.F is not None:
            return "text", TEXT, "_text"
        return None

    def _table_name(self):
        gs = self.grids()                                     # mehrere Tabellen: nach der Seite benannt
        n = len(gs) == 1 and getattr(gs[0], "export_name", None) or \
            to_en(self.tab.right_tabs.tabText(self.tab.right_tabs.currentIndex()))
        n = core.safe_name(n).replace(" ", "_")
        return n if n.lower().endswith("table") else n + "_table"

    def shown_grids(self):
        return [] if hasattr(self.tab, "export_table") else self.grids()

    def view_tables(self):
        if hasattr(self.tab, "export_table"):
            return self.tables()
        return self.crystal() if self._crystal() else self._from_grids(self.grids())

    def _crystal(self):
        """X-Ray, Seite „Tabellen“ (gesetzte Vorschau, keine Zellen)?"""
        rt = self.tab.right_tabs
        return hasattr(self.tab, "crystal_table") and rt.tabText(rt.currentIndex()) == T("xr_tables")

    def write_view(self, base, view=None):
        kind, _, sfx = view or self.view()
        if kind == "text":
            return []
        if kind == "figure":
            pg = self._page()
            out = [Path(p) for p in pg[1](base)]
            curves = [p for p in out if p.suffix == ".csv"]
            if curves:
                from elucida.si import excel as XL
                out.append(XL.write_tables(PRJ.with_ext(base.with_name(base.name + sfx), ".xlsx"), [],
                                           [("data" if len(curves) == 1 else p.stem[len(base.name) + 1:], p) for p in curves]))
            return out
        if hasattr(self.tab, "export_table"):
            out = list(self.tab.export_to(base))
        else:
            out = table_data(self.view_tables(), self.grids(), base.with_name(base.name + sfx))
        stem = base.with_name(base.name + sfx)
        want = [k for k, on in self.main.__dict__["_fmt_override"].items() if on]
        return out + table_picture(self.view_tables(), stem, want)


def table_data(tables, grids, stem):
    """Tabellen einer Ansicht als Excel (ein Blatt je Tabelle, Zahlen wie angezeigt) und CSV (Rohwerte, falls es sie gibt)."""
    from elucida.si import excel as XL
    plain = lambda h: "".join("\n" if "br" in st else t for t, st in SI.html_runs(h))        # noqa: E731
    out, sheets = [], []
    for k, t in enumerate(tables):
        g = grids[k] if len(grids) == len(tables) else None
        head, rows = [plain(h) for h in t.header], [[plain(c) for c in r] for r in t.rows]
        sheets.append(((getattr(g, "sheet", "") or f"table {k + 1}"), head, rows))
        p = stem.with_name(stem.name + (f"_{k + 1}" if len(tables) > 1 else "") + ".csv")
        if g is not None and hasattr(g, "file_table"):
            head, rows = g.file_table(raw=True)
        out.append(TBL.write_csv(p, head, [[c.replace("−", "-") if isinstance(c, str) else c for c in r] for r in rows]))
    return out + [XL.write_tables(PRJ.with_ext(stem, ".xlsx"), sheets)]


class EpsSource(Source):
    """UV-Vis (ε): je Serie eine Abbildung, Ergebnisse, Excel-Report."""
    ALL = KINDS

    def missing(self):
        return "" if self.owner.groups else T("exp_missing", w=T("guide_eps_files"))

    def name(self):
        return (self.owner.compound or {}).get("name") or self.owner.export_name()

    def stem(self):
        return PRJ.export_stem(self.owner.export_name(), "eps")

    def place(self, files):
        return self.owner.place_exports(files)

    def retire(self, files, kinds):
        return self.owner.retire_exports("eps", files, lambda n: kind_of(n) in kinds)

    def write(self, base):
        self.owner._eps_partial = False
        return self._stage(self.owner.export_all(place=False), base)

    def _stage(self, files, base):
        """Alles in einen Zwischenordner: gemeinsames Aufräumen, auch nach einem Abbruch."""
        out = []
        for f in map(Path, files):
            shutil.move(str(f), str(base.with_name(f.name)))
            if not any(f.parent.iterdir()):
                f.parent.rmdir()
            out.append(base.with_name(f.name))
        return out

    def _group(self, path):
        n = Path(path).stem
        if n == self.stem() and self.owner.current in self.owner.groups:
            return self.owner.current
        return next((g for g, s in sorted(self.owner.eps_stems().items(), key=lambda x: -len(x[1])) if n.startswith(s)), None)

    def caption(self, path):
        g = self._group(path)
        return self.owner.eps_caption(g, self.owner.make_cfg(g)["path_length_cm"], self.name()) if g else super().caption(path)

    def results(self, g):
        m = self.owner
        cfg, _, res = core.prepare_series(m.make_cfg(g), m.groups[g], g)
        return cfg, res

    def tables(self, groups=None):
        out = []
        for g in groups or self.owner.groups:
            cfg, res = self.results(g)
            rows = []
            for r in res:
                ft = r["fit"]
                lam = core.fmt_lam(r["lam"]) + (" (sh)" if r.get("shoulder") else "")
                if ft:
                    v, e = core.fmt_ve(r["eps"], r["eps_err"], max_decimals=core.eps_max_decimals(cfg))
                    b, be = core.fmt_ve(ft["intercept"], ft["se_intercept"])
                    rows.append([lam, f"{v} ± {e}" if e else v, f"{b} ± {be}" if be else b, core.r2_text(ft["r2"]), str(ft["n"])])
                else:
                    rows.append([lam, "–", "–", "–", str(len(r["used"]))])
            if rows:
                u = "<i>ε</i> [M<sup>−1</sup> cm<sup>−1</sup>]" if core.conc_factor(cfg) else "<i>a</i> [L g<sup>−1</sup> cm<sup>−1</sup>]"
                who = f"<b>{html.escape(self.name())}</b>" + (f" ({html.escape(g)})" if len(self.owner.groups) > 1 else "")
                out.append(PPTX.Table(f"Lambert–Beer evaluation of {who}.",
                                      ["<i>λ</i> [nm]", u, "Intercept [cm<sup>−1</sup>]", "<i>R</i><sup>2</sup>", "<i>n</i>"],
                                      [[_cell(c) for c in r] for r in rows]))
        return out

    def texts(self):
        out = []
        for g in self.owner.groups:
            cfg, spectra, res = core.prepare_series(self.owner.make_cfg(g), self.owner.groups[g], g)
            m = self.owner._eps_methods(cfg, res, spectra, (self.owner.series.get(g) or {}).get("solvent", ""))
            t = [("text", SI.methods_html(p)) for p in (m or "").split("\n") if p.strip()]
            out += [b for b in t if b not in out]
        return out

    def view(self):
        rt = self.owner.tabs
        g = self.owner.current
        if g not in self.owner.groups:
            return None
        sfx = self.owner.eps_stems()[g][len(self.stem()):] if self.owner.eps_stems()[g].startswith(self.stem()) else ""
        cur = rt.currentWidget()
        if cur is None or cur.isAncestorOf(self.owner.canvas) or cur is self.owner.canvas:
            return "figure", KINDS, sfx + "_figure"
        if cur.isAncestorOf(self.owner.table):
            return "table", KINDS, sfx + "_results_table"
        return "text", TEXT, "_text"

    def shown_grids(self):
        return [self.owner.table]

    def view_tables(self):
        return self.tables([self.owner.current])

    def write_view(self, base):
        kind, _, sfx = self.view()
        if kind == "text":
            return []
        stem = base.with_name(base.name + sfx)
        if kind == "table":
            want = [k for k, on in self.main.__dict__["_fmt_override"].items() if on]
            ts = self.view_tables()
            return table_data(ts, [], stem) + table_picture(ts, stem, want)
        files = self._stage(self.owner.export_all(place=False, groups=[self.owner.current]), base)
        out = []
        for f in files:                                       # Report enthält Spektren und Auswertung: das Excel der Ansicht
            if kind_of(f) != "docx":
                out.append(f)
        return out


def asset_files(asset, stem, kinds):
    """Gezeichnete Struktur bzw. Schema (`images.load_structure`: PDF-Vektor + Ausschnitt, sonst Pixel) als Dateien."""
    if asset.get("pdf"):
        import pymupdf
        with pymupdf.open("pdf", asset["pdf"]) as src, pymupdf.open() as doc:
            clip = pymupdf.Rect(asset["clip"]) if asset.get("clip") else src[0].rect
            clip = pymupdf.Rect(clip.x0 - 2, clip.y0 - 2, clip.x1 + 2, clip.y1 + 2) & src[0].rect
            page = doc.new_page(width=clip.width, height=clip.height)
            page.show_pdf_page(page.rect, src, 0, clip=clip)
            data = doc.tobytes(garbage=3, deflate=True)
        return vector_files(data, stem, kinds)
    from PIL import Image
    png = PRJ.with_ext(stem, ".png")
    Image.fromarray(asset["rgba"]).convert("RGBA").save(png, dpi=(300, 300))
    return [png]


class DrawSource(Source):
    """Verbindung: die Struktur als Bild. Charakterisierung und SI-Abschnitt entstehen über „In die SI“."""
    ALL = FIGS

    def __init__(self, owner, tab):
        super().__init__(owner)
        self.tab = tab

    def name(self):
        return (self.owner.compound or {}).get("name") or self.owner.export_name()

    def stem(self):
        return f"{PRJ.short_name(core.safe_name(self.owner.export_name()))}_structure"

    def place(self, files):
        return self.owner.place_exports(files)

    def asset(self):
        from elucida.core import images as IMG
        ed = getattr(self.tab, "drawing_editor", None)
        if ed is not None and ed.dirty:
            ed.save_sync()
        p = (self.owner.compound or {}).get("structure")
        return IMG.load_structure(p) if p and PRJ.has_structure(p) else None

    def missing(self):
        ed = getattr(self.tab, "drawing_editor", None)
        p = (self.owner.compound or {}).get("structure")
        return "" if (ed is not None and ed.dirty) or PRJ.has_structure(p) else T("exp_missing_struct")

    def view(self):
        return "figure", FIGS, ""

    def write(self, base):
        a = self.asset()
        if a is None:
            raise RuntimeError(self.missing() or T("exp_nothing"))
        return asset_files(a, base, [k for k, on in self.main.__dict__["_fmt_override"].items() if on])

    write_view = write


class SynthSource(DrawSource):
    """Synthese: Schema als Bild, Mengen als Tabelle, Vorschrift als Word."""
    ALL, OWN_DOCX = KINDS, True

    def stem(self):
        return PRJ.export_stem(self.tab.compound_name() or self.owner.export_name(), self.tab.STATE_KEY)

    def name(self):
        return self.tab.compound_name() or self.owner.export_name()

    def missing(self):
        t = self.tab
        ed = getattr(t, "drawing_editor", None)
        if (ed is not None and ed.dirty) or PRJ.has_structure(t.st.get("scheme")) or (t.st.get("proc") or "").strip() \
                or t.st.get("reagents"):
            return ""
        return T("exp_missing_syn")

    def asset(self):
        ed = getattr(self.tab, "drawing_editor", None)
        if ed is not None and ed.dirty:
            ed.save_sync()
        return self.tab.scheme_asset() if PRJ.has_structure(self.tab.st.get("scheme")) else None

    def slides(self, files):
        """PowerPoint: das Schema als bearbeitbares ChemDraw-Objekt wie in Word, sonst als Bild."""
        figs = super().slides(files)
        cdx = self.tab.scheme_cdx() if len(figs) == 1 else None
        return [PPTX.Drawing(figs[0], cdx)] if cdx else figs

    def caption(self, path):
        return f"Synthesis of <b>{html.escape(self.name())}</b>."

    def tables(self):
        if not self.tab.st.get("reagents"):
            return []
        head, rows = read_grid(self.tab.tbl)
        t = grid_table(f"Amounts used in the synthesis of <b>{html.escape(self.name())}</b>.", head, rows)
        return [t._replace(rows=[[re.sub(r"<b>|</b>", "", SI.chem_name_html(r0[0]))] + r[1:] for r0, r in zip(rows, t.rows)])]

    def view(self):
        k = FIGS + TEXT if PRJ.has_structure(self.tab.st.get("scheme")) else TEXT
        return "figure" if len(k) > 1 else "text", k, "_scheme"

    def write(self, base):
        fmt = [k for k, on in self.main.__dict__["_fmt_override"].items() if on]
        a = self.asset()
        out = asset_files(a, base, fmt) if a is not None else []
        ts = self.tables()
        if ts:
            out += table_data(ts, [], base.with_name(base.name + "_amounts"))
        return out + self._docx(base)

    def _docx(self, base):
        """Wie bisher: Vorschrift mit ChemDraw-Objekt (`si_blocks`)."""
        p = PRJ.with_ext(base, ".docx")
        blocks = self.tab.gp_blocks() + self.tab.si_blocks(PRJ.work_dir(self.owner.project_dir, self.tab.STATE_KEY))
        return [SI.write_docx(p, blocks) or p] if len(blocks) > 1 else []

    def write_view(self, base):
        a = self.asset()
        fmt = [k for k, on in self.main.__dict__["_fmt_override"].items() if on]
        return (asset_files(a, base, fmt) if a is not None else []) + self._docx(base)


class NmrSource(Source):
    """NMR: Spektren wie in Word (gleiche Freigaben), Signalzeilen; der Tab selbst bleibt unverändert."""
    ALL = FIGS + TEXT

    def __init__(self, owner, tab):
        super().__init__(owner)
        self.tab, self._caps, self._cmp = tab, {}, {}
        if tab.calc.present():                               # qNMR, Evans, DOSY bringen Tabellen mit
            self.ALL = KINDS

    def missing(self):
        return "" if self.tab.spectra() or self.tab.nmr_lines() or self.tab.calc.present() else T("exp_missing", w=T("guide_nmr_files"))

    def name(self):
        return self.tab.compound_name() or self.owner.export_name()

    def stem(self):
        return PRJ.export_stem(self.name(), self.tab.STATE_KEY)

    def place(self, files):
        return self.owner.place_exports(files)

    def caption(self, path):
        return self._caps.get(Path(path).stem) or super().caption(path)

    @staticmethod
    def part(caption):
        """Namensteil aus der Unterschrift: „¹H NMR spectrum of …“ -> „1H“, „¹H–¹³C HSQC …“ -> „1H-13C_HSQC“."""
        t = "".join(x for x, st in SI.html_runs(caption)).split(" of ")[0]
        t = re.sub(r"\([^)]*\)", "", t)                      # Feldstärke, Lösungsmittel, Temperatur
        t = re.sub(r"\b(NMR|spectrum|spectra)\b", "", t).replace("–", "-").replace("{", "").replace("}", "")
        return re.sub(r"\s+", "_", core.safe_name(" ".join(t.split())))[:40] or "spectrum"

    def _figures(self, blocks, base):
        fmt = self.main.__dict__["_fmt_override"]
        want = [k for k, on in fmt.items() if on]
        out, used = [], set()
        for k, b in enumerate(blocks):
            if b[0] != "image":
                continue
            cap = blocks[k + 1][1] if k + 1 < len(blocks) and blocks[k + 1][0] == "figcap" else ""
            first = part = self.part(cap)
            n = 2
            while part in used:
                part, n = f"{first}_{n}", n + 1
            used.add(part)
            if len(b) > 4 and b[4] and Path(b[4]).stem.endswith("_DOSY"):        # schreibt `calc.export_to`
                continue
            stem = base.with_name(f"{base.name}_{part}")
            self._caps[stem.name] = cap
            specs = self._specs(b[4]) if len(b) > 4 and b[4] else None
            if specs:                                         # Vergleich: selbst gezeichnet, je Format aus matplotlib
                out += [Path(self.tab.cmp_svg(specs, x, PRJ.with_ext(stem, "." + x))) for x in want]
            elif len(b) > 4 and b[4]:
                out += vector_files(b[4], stem, want, dpi=300)
            else:                                             # EMF aus MNova: unverändert
                out.append(Path(shutil.copyfile(b[1], PRJ.with_ext(stem, Path(b[1]).suffix.lower()))))
        return out

    def _specs(self, svg):
        """Spektren des Vergleichs, zu dem diese SVG gehört, sonst None."""
        if not self._cmp:
            self._cmp = {Path(self.tab.cmp_svg(specs)).name: specs for _, specs, why in self.tab.cmp_groups() if not why}
        return self._cmp.get(Path(svg).name)

    def write(self, base):
        blocks = self.tab.docx_blocks(PRJ.work_dir(self.owner.project_dir, self.tab.STATE_KEY))
        p = PRJ.with_ext(base, ".docx")
        out = self._figures(blocks, base)
        if blocks or self.texts():
            out.append(SI.write_docx(p, blocks + self.texts()) or p)
        lines = self.tab.nmr_lines()
        if lines:
            t = PRJ.with_ext(base, ".txt")
            t.write_text("; ".join(x for x, _ in lines) + "\n", encoding="utf-8")
            out.append(t)
        return out + self._calc_files(base)

    def _calc_files(self, base, keys=None):
        """Tabellen und Abbildung der Rechnungen (`nmr_calc`)."""
        calc = self.tab.calc
        if "dosy" in calc.present() and calc.result("dosy")["res"] is not None:
            self._caps[base.name + "_DOSY"] = calc.caption(self.name())
        return calc.export_to(base, keys)

    def _calc_key(self):
        """Gezeigte Rechnung (Seite „Rechnungen“) oder None."""
        t = self.tab
        there = not getattr(t, "web_on", lambda: True)() and getattr(t, "_page", "") == "calc"
        return t.calc.shown if there else None

    def tables(self):
        return self._calc_tables(self.tab.calc.present())

    def _calc_tables(self, keys):
        from elucida.app.i18n import T_en
        name = f"<b>{html.escape(self.name())}</b>"
        return [grid_table(f"{s} results for {name}.", h, r) for k in keys for _n, s, h, r in self.tab.calc.tables(k, T_en)[:1]]

    def view_tables(self):
        return self._calc_tables([self._calc_key()])

    def shown_grids(self):
        k = self._calc_key()
        return [self.tab.calc.grids[k]] if k and self.tab.calc.grids[k].rowCount() else []

    def texts(self):
        return [("text", h) for _, h in self.tab.nmr_lines()]

    def _current(self):
        """(SVG, Unterschrift) des gezeigten Spektrums oder der Grund als Text."""
        from elucida.tabs import nmr as NMR
        from elucida.tabs import nmr_compare as NC
        t, s = self.tab, self.tab.current()
        got = t.copy_figure(PRJ.work_dir(self.owner.project_dir, self.tab.STATE_KEY))
        if isinstance(got, str):
            return got
        for nuc, specs, why in t.cmp_groups():
            if len(specs) >= 2 and any(m["uid"] == s["uid"] for m in specs):
                return got[0], NC.caption_html(specs, t.blocks(), self.name(), t.cmp())
        return got[0], NMR.caption_html(dict(s, source=t.figure_source(dict(s, si_off=False))[0]), t.blocks(), self.name())

    def view(self):
        if getattr(self.tab, "text_shown", lambda: False)():
            return "text", TEXT, "_text"
        k = self._calc_key()
        if k is not None:
            r = self.tab.calc.result(k)
            return None if r is None or r["res"] is None else ("table", KINDS, "_" + self.tab.calc.tables(k)[0][0])
        return ("figure", FIGS + TEXT, "_view") if self.tab.current() is not None else None

    def si_text(self):
        return [("text", h) for h in self.tab.si_texts()] if hasattr(self.tab, "si_texts") else []

    def write_view(self, base):
        v = self.view()
        if v[0] == "text":
            return []
        if v[0] == "table":                                  # Rechnung: Werte als CSV und Excel, das Bild der Tabelle bzw. des Abfalls
            k, out = self._calc_key(), []
            want = [x for x, on in self.main.__dict__["_fmt_override"].items() if on]
            out = self._calc_files(base, [k])
            return out if k == "dosy" else out + table_picture(self.view_tables(), base.with_name(base.name + v[2]), want)
        got = self._current()
        if isinstance(got, str):
            raise RuntimeError(got)
        return self._figures([("image", "", 0, 0, got[0]), ("figcap", got[1])], base)


class OtherSource(TabSource):
    """„Weitere“: fremde Dateien. Im Format der Datei unverändert, in den übrigen Formaten umgewandelt."""
    ALL = FIGS + TEXT

    def missing(self):
        return "" if self._items() else T("exp_missing", w=T("guide_other_files"))

    def _items(self):
        return [(k, e) for k, e in enumerate([e for e in self.tab.entries() if Path(e["file"]).exists()], 1)]

    def _one(self, k, e, base):
        fmt = self.main.__dict__["_fmt_override"]
        src, stem = Path(e["file"]), base.with_name(f"{base.name}_{k}")
        own = src.suffix.lower()
        out = [Path(shutil.copyfile(src, PRJ.with_ext(stem, own)))]
        if own in (".pdf", ".svg"):
            out += vector_files(src, stem, [x for x, on in fmt.items() if on and "." + x != own])
        return out

    def write(self, base):
        return [f for k, e in self._items() for f in self._one(k, e, base)]

    def caption(self, path):
        m = re.search(r"_(\d+)$", Path(path).stem)
        e = dict(self._items()).get(int(m.group(1))) if m else None
        return self.tab.caption_html(e) if e is not None else ""

    def tables(self):
        return []

    def _shown(self):
        e = self.tab.entry() or (self.tab.entries()[0] if self.tab.entries() else None)
        return next(((k, x) for k, x in self._items() if x is e), None)

    def view(self):
        got = self._shown()
        return ("figure", FIGS + TEXT, f"_{got[0]}_figure") if got else None

    def write_view(self, base):
        return self._one(*self._shown(), base)


class PathSource(TabSource):
    """Reaktionspfad: Komposition, Energieprofil und die Seiten des DFT-Teils."""

    def __init__(self, owner, workspace):
        super().__init__(owner, workspace.host.tab)
        self.ws = workspace

    def missing(self):
        return "" if self.tab.entries() or self.tab.pages.prof.get("irc") or self.tab.pages.prof.get("composition") \
            else T("exp_missing_path")

    def _drawn(self):
        """Komposition mit Inhalt?"""
        from elucida.app import path_composition as PC
        if not self.ws.composition:
            return False
        try:
            return bool(PC.composition_metadata(self.ws.host))
        except ValueError:
            return True                                       # veraltet oder unvollständig: beim Schreiben melden

    def _comp_stem(self):
        return PRJ.no_device(PRJ.short_name(core.safe_name(self.ws.item["name"])))

    def _composition(self, base):
        files = self.ws.composition.export(place=False) or []
        return [Path(shutil.move(str(f), str(base.with_name(Path(f).name)))) for f in files]

    def write(self, base):
        out = []
        try:
            out += self._composition(base) if self._drawn() else []
        except Exception as ex:                               # Profil und Strukturen trotzdem, mit Grund gemeldet
            self.owner.skip_part(ex, part=T("rp_compose"))
        if self.tab.entries() or self.tab.pages.prof.get("irc"):
            out += super().write(base)
        return out

    def caption(self, path):
        if Path(path).stem == self._comp_stem():
            from elucida.app import path_composition as PC
            return PC.composition_caption(self.ws.host, PC.composition_metadata(self.ws.host, False)[1])
        return super().caption(path)

    def view(self):
        cur = self.ws.tabs.currentWidget()
        if cur is self.ws.composition and cur is not None:
            return ("figure", FIGS + TEXT, "_composition") if self._drawn() else None
        if cur is self.ws.calc_page:
            if not self.tab.pages.figures():
                return None
            return "figure", FIGS + TEXT, "_IRC" if self.tab.pages.prof.get("mode") == "irc" else "_profile"
        return super().view()

    def write_view(self, base):
        cur = self.ws.tabs.currentWidget()
        if cur is self.ws.composition and cur is not None:
            return self._composition(base)
        if cur is self.ws.calc_page:
            pg = self.tab.pages
            return self._built(lambda fig: pg.build(fig)[0], base.with_name(base.name + self.view()[2]))
        return super().write_view(base)


class PathPanelSource(PathSource):
    """Reaktionspfad der neuen Oberfläche: Diagramm, SI-Text, Zeichenfläche und die Seiten der Rechnungen."""

    def _on(self, w):
        return w is not None and self.ws.stack.currentWidget() is w

    def _composition(self, base):
        self.ws.renew_canvas()
        return super()._composition(base)

    def _diagram(self):
        """„_profile“ bzw. „_IRC“, wenn das Diagramm vorn steht."""
        p = self.ws.profile
        if not self._on(p) or p.right_tabs.currentWidget() is not p.preview_stack:
            return None
        return "_IRC" if self.tab.pages.prof.get("mode") == "irc" else "_profile"

    def missing(self):
        return super().missing() and T("exp_missing_path_new")

    def caption(self, path):
        pg, stem = self.tab.pages, Path(path).stem
        if stem.endswith("_IRC" if pg.prof["mode"] == "irc" else "_profile") and stem.startswith(self.stem()):
            return pg.caption(self.name())
        return super().caption(path)

    def grids(self):
        p = self.ws.profile
        if not self._on(p):
            return super().grids()
        cur = p.right_tabs.currentWidget()
        return [g for g in cur.findChildren(QTableWidget) if g.isVisibleTo(cur) and g.rowCount()] if cur is not p.preview_stack else []

    def _table_name(self):
        gs = self.grids()
        return gs[0].export_name + "_table" if self._on(self.ws.profile) and gs else super()._table_name()

    def tables(self):
        """Dazu die Konformere des Diagramms."""
        g = self.ws.profile.tbl_conf
        self.ws.profile.fill_conformers()
        return super().tables() + (self._from_grids([g]) if g.rowCount() else [])

    def texts(self):
        from elucida.tabs import profile_parts as PARTS
        h = PARTS.methods_html(self.tab.pages)
        return ([("text", h)] if h else []) + super().texts()

    def si_text(self):
        """Word: die Teile, die auch in der SI des Projekts stehen; auf der Seite „Rechnungen“ jede Rechnung einzeln."""
        if self._on(self.tab):
            return super().si_text()
        from elucida.app.reaction_paths import path_tables
        return self.captions() + path_tables(self.owner, self.ws.host, self.name())

    def captions(self):
        cap = self.tab.pages.caption(self.name())
        return [("text", "<b>Figure Sn</b>: " + cap)] if cap else []

    def view(self):
        if self._on(self.ws.composition_page):
            return ("figure", FIGS + TEXT, "_composition") if self._drawn() else None
        k = self._diagram()
        if k is not None:
            return ("figure", FIGS + DATA + TEXT, k) if self.tab.pages.figures() else None
        if self._on(self.ws.profile):
            return ("table", KINDS, "_conformers_table") if self.grids() else ("text", TEXT, "_text")
        return TabSource.view(self) if self._on(self.tab) else None

    def write_view(self, base):
        if self._on(self.ws.composition_page):
            return self._composition(base)
        k = self._diagram()
        if k is None:
            return TabSource.write_view(self, base, self.view())
        pg = self.tab.pages
        out = self._built(lambda fig: pg.build(fig)[0], base.with_name(base.name + k))
        if k == "_profile":                                  # Stufen, Pfeile und Konformere statt der Linien des Bilds
            out = [p for p in out if Path(p).suffix != ".csv"]
            work = PRJ.work_dir(self.main.project_dir, "profile_data") / base.name
            out += [Path(shutil.move(str(f), str(base.with_name(Path(f).name)))) for f in pg.export_to(work)
                    if Path(f).suffix in (".csv", ".cdxml") and "_NICS" not in Path(f).name]
        from elucida.si import excel as XL
        csvs = [Path(p) for p in out if Path(p).suffix == ".csv"]
        if csvs:
            out.append(XL.write_tables(PRJ.with_ext(base.with_name(base.name + k), ".xlsx"), [],
                                       [(p.stem[len(base.name) + 1:] or "data", p) for p in csvs]))
        return out


# ---------------------------------------------------------------------------- was ist gerade zu sehen?
def source(main):
    """Quelle der gezeigten Ansicht des Hauptfensters oder None (Übersicht, Projektseiten, Tab „Export“)."""
    page = main.__dict__.get("pub_page")
    if not main.project_dir:
        if page is None or not page.isVisibleTo(main):
            return None
        cur, ws = page.project_tabs.currentWidget(), page.path_workspace
        if ws is not None and cur is page.paths_page:
            return (PathPanelSource if hasattr(ws, "profile_page") else PathSource)(main, ws)
        cp = page.compare_page
        if cur is cp and cp.item is not None and cp.tab is not None and cp.item.get("kind"):
            return TabSource(main, cp.tab)
        return None
    i = main.main_tabs.currentIndex()
    return for_key(main, main._tab_keys[i]) if 0 <= i < len(main._tab_keys) else None


def for_key(main, key):
    if key == "export":
        return None
    if key == "eps":
        return EpsSource(main)
    tab = getattr(main, main._tab_spec(key)[0])
    cls = {"compound": DrawSource, "syn": SynthSource, "nmr": NmrSource, "other": OtherSource}.get(key, TabSource)
    return cls(main, tab)
