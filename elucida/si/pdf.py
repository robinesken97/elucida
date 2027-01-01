"""SI als PDF, aus denselben fertig gesetzten Blöcken wie die Word-Datei (`flow.layout`): Nummern, Texte, Reihenfolge und
Bildgrößen sind also gleich. Die Blöcke werden zu einer HTML-Seite mit den Maßen von `lines.write_docx`, Qt WebEngine druckt sie.
Diagramme bleiben Vektorbilder, Text bleibt Text; 3D-Bilder und Fotos stehen mit bis zu 600 dpi darin (Word: 400).
Die Seitenzahlen im Verzeichnis stammen aus dem gedruckten PDF, Verzeichnis und Lesezeichen springen zum Kapitel."""
import html as _html
import os
import re
import shutil
import tempfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from elucida import replace_file
from elucida.si import lines as SI
from elucida.si import pack as PACK

DPI = 600                             # 3D-Bilder und Fotos
JPEG_QUALITY = 90
PLOT_MAX = 1_500_000                  # gepackt: Diagramme (höchstens `pack.PLOT_PATHS` Pfade); 3D-Bilder aus tausenden Flächen sind
SVG_MAX = 150_000                     # als Rasterbild viel kleiner und lassen sich schneller blättern
SVG_RAW = 12_000_000
LOAD_MS, PRINT_MS = 120_000, 300_000

_CSS = """
@page { size: A4; margin: 25mm 25mm 20mm 25mm; %(foot)s }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; background: #fff; color: #000; }
body { font: 11pt/1.725 %(font)s; text-align: justify; font-kerning: normal; overflow-wrap: break-word; }
p, h1, h2, h3, div { margin: 0; font-size: 11pt; font-weight: normal; }
p { orphans: 2; widows: 2; }
sub, sup { font-size: 65%%; line-height: 0; white-space: nowrap; }
.ov { text-decoration: overline; }
h1, h2, h3 { break-after: avoid; break-inside: avoid; text-align: left; }
h1 { font-size: 12pt; font-weight: bold; margin-bottom: 8pt; }
h1.section { font-size: 11pt; margin: 0 0 12pt 18pt; }
h2 { font-weight: bold; margin: 12pt 0 10pt; }
h2.in { margin-left: 18pt; }
h3 { font-weight: bold; margin: 12pt 0 6pt; }
.syn { font-weight: normal; margin: 0; text-align: justify; }
.char { margin-top: 10pt; }
.text { line-height: 1.32; margin-bottom: 3pt; }
.note { font-size: 9pt; line-height: 1.15; margin: 2pt 0 6pt; }
.fig { break-inside: avoid; }
.img { text-align: center; line-height: 1.15; margin-bottom: 6pt; break-inside: avoid; break-after: avoid; }
.img img { display: inline-block; vertical-align: bottom; }
.cap { margin-bottom: 12pt; }
.tabcap { margin: 12pt 0 6pt; break-after: avoid; }
.br { break-before: page; }
.gap { height: 8pt; }
.fields { display: flex; text-align: left; font-size: 9pt; line-height: 1.15; margin: 3pt 0; }
.fields > div { flex: 1 1 0; font-size: 9pt; }
.mono { font-family: "Courier New", "Liberation Mono", monospace; text-align: left; white-space: pre; line-height: 1.133; font-kerning: none; }
.small, .small .text { font-size: 9pt; line-height: 1.15; text-align: left; }
.cols { column-gap: 21.25pt; }
table { border-collapse: collapse; table-layout: fixed; margin: 0 auto; line-height: 1.15; text-align: center; }
table.keep { break-inside: avoid; }
tr { break-inside: avoid; }
th, td { padding: 0 3pt; vertical-align: middle; font-weight: normal; }
th { font-weight: bold; padding: 1.5pt 3pt; }
.t { border-top: 0.5pt solid #000; } .b { border-bottom: 0.5pt solid #000; }
.f { font-weight: bold; }
b { font-weight: 700; }
.grid { display: grid; break-inside: avoid; margin-bottom: 6pt; }
.grid > div { padding: 0 4pt; min-width: 0; }
.title { text-align: center; }
.toc { break-before: page; }
.toc h1 { margin-bottom: 12pt; }
.toc a { display: flex; color: #000; text-decoration: none; text-align: left; line-height: 1.32; margin-bottom: 2pt; }
.toc.wide a { line-height: 1.725; margin-bottom: 3pt; }
.toc a.l2 { padding-left: 18pt; }
.toc i { flex: 1 1 0; border-bottom: 1pt dotted #000; margin: 0 3pt 0.35em; min-width: 12pt; }
.marks { position: absolute; left: 0; top: 0; width: 1pt; height: 1pt; overflow: hidden; }
.marks a { position: absolute; left: 0; top: 0; width: 1pt; height: 1pt; }
"""


def _runs(runs):
    out = []
    for t, st in runs:
        if "br" in st:
            out.append("<br>")
            continue
        x = _html.escape(t, quote=False).replace("\t", " ")
        for k, a, b in (("ov", '<span class="ov">', "</span>"), ("i", "<i>", "</i>"), ("b", "<b>", "</b>"),
                        ("sub", "<sub>", "</sub>"), ("sup", "<sup>", "</sup>")):
            if k in st:
                x = a + x + b
        out.append(x)
    return "".join(out)


def _rich(h):
    return _runs(SI.html_runs(SI.nbsp(h)))


def _mark(m, bold=False):
    return _runs(SI.markup_runs(m, bold=bold))


def _label(kind, num, text, again=False):
    """„Figure S1: …“ wie `lines._label_para`."""
    tpl = SI.TEMPLATES[SI._TEMPLATE]
    head = SI.labels()[0 if kind == "Figure" else 1] + str(num) + (" (continued)" if again else "")
    colon = tpl["colon"]
    return f"<b>{_html.escape(head)}</b>:" + " " + text if SI._TEMPLATE == "group" else f"<b>{_html.escape(head + colon)}</b> {text}"


def _table(header, rows, widths, size=20, after=0, bold_rows=(), span_equal=(), bold_cols=(), top=None, gaps=()):
    """Dreilinien-Tabelle wie `lines._table` (Breiten in twips, Schrift in halben Punkten)."""
    n, pad, edge, hp = len(rows), after / 40, SI.EDGE_PAD / 20, f' style="padding-top:{SI.HEAD_PAD / 20:g}pt;padding-bottom:{SI.HEAD_PAD / 20:g}pt"'
    x = [f'<table class="{"keep" if n <= SI.KEEP_ROWS else ""}" style="width:{sum(widths) / 20:.2f}pt;font-size:{size / 2:g}pt"><colgroup>',
         "".join(f'<col style="width:{w / 20:.2f}pt">' for w in widths), "</colgroup><thead>"]
    if top:
        x.append("<tr>" + "".join(f'<th class="t{" b" if t else ""}" colspan="{k}"{hp}>{_mark(t, True)}</th>' for t, k in top) + "</tr>")
    x.append("<tr>" + "".join(f'<th class="{"" if j in gaps else "b" if top else "t b"}"{hp}>{_mark(h, True)}</th>' for j, h in enumerate(header)))
    x.append("</tr>" + ("" if after else f'<tr><td colspan="{len(header)}" style="padding:0;height:{edge:g}pt"></td></tr>') + "</thead><tbody>")
    for i, r in enumerate(rows):
        line = "b" if i == n - 1 else ""
        vals = r[1:]
        x.append("<tr>")
        up, low = max(pad, edge if i == 0 and after else 0), max(pad, edge if i == n - 1 else 0)
        st = f' style="padding-top:{up:g}pt;padding-bottom:{low:g}pt"' if up or low else ""
        if i in span_equal and len(vals) > 1 and len(set(vals)) == 1:
            x.append(f'<td class="{line}"{st}>{_mark(r[0])}</td><td class="{line}" colspan="{len(vals)}"{st}>{_mark(vals[0])}</td>')
        else:
            x += [f'<td class="{"" if j in gaps else line}{" f" if (j > 0 and i in bold_rows) or j in bold_cols else ""}"{st}>'
                  f'{_mark(c or "")}</td>' for j, c in enumerate(r)]
        x.append("</tr>")
    return "".join(x) + "</tbody></table>"


def picture(png, svg, w_cm, dst, n):
    """Bild so scharf wie sinnvoll nach `dst` -> Dateiname. Diagramme als Vektorbild, sonst Rasterbild mit bis zu `DPI`.
    EMF liest nur Windows; anderswo -> None (die Word-Datei enthält es)."""
    vec = Path(svg) if svg else Path(png) if Path(png).suffix.lower() == ".svg" else None
    if vec is not None and vec.exists() and vec.stat().st_size <= SVG_RAW:
        small = PACK.svg(vec.read_bytes())
        plot = small.count(b"<path") <= PACK.PLOT_PATHS
        if len(zlib.compress(small, 6)) <= (PLOT_MAX if plot else SVG_MAX):
            (dst / f"b{n}.svg").write_bytes(small)
            return f"b{n}.svg"
    data = Path(png).read_bytes()
    if Path(png).suffix.lower() == ".emf":
        from PIL import Image
        try:
            with Image.open(png) as im:
                im.load(dpi=DPI)
                im = PACK._sized(im.convert("RGB"), w_cm, DPI)
        except Exception:
            return None
    else:
        im = PACK._sized(PACK._open(data), w_cm, DPI)
    a, b = PACK._png(im), PACK._jpeg(im, JPEG_QUALITY)
    data, ext = (b, "jpg") if len(b) < 0.8 * len(a) else (a, "png")
    (dst / f"b{n}.{ext}").write_bytes(data)
    return f"b{n}.{ext}"


def to_html(blocks, dst, columns=1, missed=None):
    """Blöcke von `lines.write_docx` -> (HTML, [(Titel, Ebene)]); die Bilder kommen nach `dst`. missed: Liste für die Namen
    der Bilder, die hier nicht gehen (EMF außerhalb von Windows)."""
    if SI._NAMING:
        blocks = [(b[0],) + tuple(SI.rename_refs(x) for x in b[1:]) if b[0] in SI._REF_KINDS else b for b in blocks]
    parts = any(b[0] == "part" for b in blocks)
    alone = not any(b[0] in ("section", "toc", "part") for b in blocks)
    out, heads, pics = [], [], []
    n_fig = n_tab = 0
    brk, outer, col = False, None, SI.TEXT_W
    width = lambda n: SI.TEXT_W if n == 1 else (SI.TEXT_W - SI.COL_GAP * (n - 1)) // n                    # noqa: E731

    def cls(*names):
        """Klassen eines Blocks; ein vorgemerkter Seitenumbruch steht am nächsten Block."""
        nonlocal brk
        c = [x for x in names if x] + (["br"] if brk else [])
        brk = False
        return f' class="{" ".join(c)}"' if c else ""

    def head(tag, text, level, *names):
        heads.append((SI._plain(text), level))
        out.append(f'<{tag}{cls(*names)} id="k{len(heads)}">{text}</{tag}>')

    if columns > 1:
        out.append(f'<div class="cols small" style="columns:{columns}">')
        col = width(columns)
    skip = set()
    for i, b in enumerate(blocks):
        k = b[0]
        if i in skip:
            continue
        if k in ("image", "ole"):
            if k == "ole":
                png, svg, w, h = (b[5] if len(b) > 5 and b[5] else b[2]), (b[6] if len(b) > 6 else None), b[3], b[4]
            else:
                png, svg, w, h = b[1], (b[4] if len(b) > 4 else None), b[2], b[3]
            w_cm = min(w, col / 567.0)
            pics.append((png, svg, w_cm, dst, len(pics) + 1))
            alt = _html.escape(SI.alt_text(blocks, i))
            pic = f'<div class="img"><img src="\0{len(pics)}\0" alt="{alt}" style="width:{w_cm:.3f}cm;height:{h * w_cm / w:.3f}cm"></div>'
            cap = ""
            if i + 1 < len(blocks) and blocks[i + 1][0] in SI.CAPS:      # Bild und Unterschrift nie getrennt
                again = blocks[i + 1][0] == "figcont"
                n_fig += not again
                cap = f'<p class="cap">{_label("Figure", max(1, n_fig), _rich(blocks[i + 1][1]), again)}</p>'
                skip.add(i + 1)
            out.append(f"<div{cls('fig')}>{pic}{cap}</div>")
        elif k in SI.CAPS:
            n_fig += k == "figcap"
            out.append(f'<p{cls("cap")}>{_label("Figure", max(1, n_fig), _rich(b[1]), k == "figcont")}</p>')
        elif k == "grid":
            outer, columns = columns, b[1]
            col = SI.TEXT_W // columns - 160
            out.append(f'<div{cls("grid", "small")} style="grid-template-columns:repeat({columns},1fr)"><div>')
        elif k == "next":
            out.append("</div><div>")
        elif k == "endgrid":
            out.append("</div></div>")
            columns, outer = outer, None
            col = width(columns)
        elif k == "columns":
            if b[1] != columns:
                if columns > 1:
                    out.append("</div>")
                columns = b[1]
                col = width(columns)
                if columns > 1:
                    out.append(f'<div{cls("cols", "small")} style="columns:{columns}">')
        elif k == "synthesis":
            text = f"Synthesis of <b>{_html.escape(b[1], quote=False)}</b>"
            head("h3", text, 2, "syn") if parts else out.append(f'<h3{cls("syn")}>{text}</h3>')
        elif k == "char":
            out.append(f'<p{cls("char")}>{_rich(b[1])}</p>')
        elif k == "text":
            out.append(f'<p{cls("text")}>{_rich(b[1])}</p>')
        elif k == "note":
            out.append(f'<p{cls("note")}>{_mark(b[1])}</p>')
        elif k == "tabcap":
            n_tab += 1
            name = f" <b>{_html.escape(b[2] + '.', quote=False)}</b>" if b[2] else "."
            out.append(f'<p{cls("tabcap")}>{_label("Table", n_tab, _mark(b[1]) + name)}</p>')
        elif k == "crystal":
            w, size = SI.table_widths(b[1], b[2])
            at = lambda t: [j for j, r in enumerate(b[2]) if r[0] == t]                                  # noqa: E731
            out.append(f"<div{cls()}>" + _table(b[1], b[2], w, size, SI.CRYSTAL_PAD, bold_rows=at("Internal reference"),
                                                span_equal=at("Refinement method")) + "</div>")
        elif k == "params":
            opts = dict(b[3]) if len(b) > 3 else {}
            hd, rows, w, size, after, gaps = SI.params_shape(b[1], b[2], opts)
            opts.pop("fit", None)
            out.append(f"<div{cls()}>" + _table(hd, rows, w, size, after, gaps=gaps, **opts) + "</div>")
        elif k in ("coords", "energies"):
            n = len(b[1])
            w = [int(col * 0.27)] + [int(col * 0.6 / (n - 2))] * (n - 2) + [int(col * 0.13)] if k == "coords" and n > 2 else [col // n] * n
            size = (14 if k == "coords" else 16) if columns > 1 else 18
            out.append(f'<div{cls()} style="margin-bottom:6pt">' + _table(b[1], b[2], w, size) + "</div>")
        elif k == "heading":
            out.append(f'<h3{cls()}>{_html.escape(b[1], quote=False)}</h3>')
        elif k == "part":
            brk = brk or bool(out)
            head("h1", _html.escape(b[1], quote=False), 1)
        elif k == "section":
            brk = brk or bool(out)
            head("h1", _html.escape(b[1], quote=False), 1, "section")
        elif k == "subsection":
            head("h2", _html.escape(b[1], quote=False), 2, "" if parts else "in")
        elif k == "fields":
            out.append(f'<div{cls("fields")}>' + "".join(f"<div>{_runs(SI.html_runs(h))}</div>" for h in b[1]) + "</div>")
        elif k == "mono":
            ln = b[1] or [""]
            size = max(10, min(16, int(2 * col / 20 / (0.6 * max(1, max(len(x) for x in ln))))))
            out.append(f'<div{cls("mono")} style="font-size:{size / 2:g}pt">' + _html.escape("\n".join(ln), quote=False) + "</div>")
        elif k == "pagebreak":
            brk = True
        elif k == "gap":
            out.append('<div class="gap"></div>')
        elif k == "title":
            head_ = _html.escape(SI.TEMPLATES[SI._TEMPLATE]["header"])
            out.append(f'<div class="title"><p style="font-size:18pt;margin:60pt 0 36pt">{head_}</p><p style="margin-bottom:30pt"><b>{_rich(b[1])}</b></p>'
                       + (f'<p style="margin-bottom:30pt">{_rich(b[2])}</p>' if len(b) > 2 and b[2] else "")
                       + "".join(f"<p>{_rich(ln)}</p>" for ln in (b[3] if len(b) > 3 and b[3] else "").splitlines()) + "</div>")
        elif k == "toc":
            brk = False
            entries = b[1] if len(b) > 1 else SI.toc_entries(blocks)
            pre = SI.TEMPLATES[SI._TEMPLATE]["page"]
            out.append(f'<div class="toc{"" if parts else " wide"}"{"" if out else " style=break-before:auto"}><h1>Table of Contents</h1>' + "".join(
                f'<a class="l{lvl}" href="#k{j}"><span>{_html.escape(t, quote=False)}</span><i></i><span>{pre}<span id="n{j}">{page}</span></span></a>'
                for j, (t, page, lvl) in enumerate(entries, 1)) + "</div>")
    if columns > 1:
        out.append("</div>")
    with ThreadPoolExecutor(min(6, os.cpu_count() or 2)) as pool:        # Packen und Umrechnen laufen ohne Python-Sperre
        names = list(pool.map(lambda a: picture(*a), pics))
    if missed is not None:
        missed += [Path(p[0]).name for p, n in zip(pics, names) if n is None]
    body = re.sub("\0(\\d+)\0", lambda m: names[int(m.group(1)) - 1] or "", "".join(out))
    foot = ""
    if SI._PAGE_NUMBERS:
        foot = '@bottom-center { content: "%s" counter(page); font: 9pt %s; }' % (SI.TEMPLATES[SI._TEMPLATE]["page"], _font())
    marks = '<div class="marks">' + "".join(f'<a href="#k{j}">&nbsp;</a>' for j in range(1, len(heads) + 1)) + "</div>"
    title = _html.escape(_title(blocks, ""))
    return ('<!DOCTYPE html><html lang="en-GB"><head><meta charset="utf-8"><title>' + title + "</title><style>"
            + _CSS % dict(foot=foot, font=_font()) + ("h3{font-weight:normal}" if alone else "") + "</style></head><body>"
            + marks + body + "</body></html>"), heads


def _font():
    """Schrift der Word-Datei (`lines.set_font`), mit ähnlichen als Ersatz."""
    name = _html.unescape(re.search(r'w:ascii="([^"]*)"', SI._FONT).group(1)).replace('"', "").replace("<", "")
    serif = any(x in name.lower() for x in ("times", "serif", "georgia", "garamond", "cambria", "palatino"))
    return f'"{name}", ' + ('"Liberation Serif", serif' if serif else '"Liberation Sans", Helvetica, sans-serif')


def _title(blocks, path):
    return next((SI._plain(b[1]) for b in blocks if b[0] == "title"), "") or (Path(path).stem.replace("_", " ") if path else "")


def _wait(start, ms, what):
    """Qt-Vorgang mit Rückruf abwarten, ohne Eingaben anzunehmen -> sein Ergebnis."""
    from PySide6.QtCore import QEventLoop, QTimer
    loop, box, timer = QEventLoop(), [], QTimer()

    def done(x=None):
        if not box:
            box.append(x)
            loop.quit()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(ms)
    start(done)
    if not box:
        loop.exec(QEventLoop.ExcludeUserInputEvents)
    timer.stop()
    if not box:
        raise RuntimeError(f"PDF: {what} timed out")
    return box[0]


def _pages(doc, n):
    """Seite (ab 1) und Höhe (pt) jeder Überschrift aus den unsichtbaren Sprungmarken auf Seite 1."""
    got, names = {}, doc.resolve_names()
    for ln in doc[0].get_links():
        to = ln.get("nameddest") or ln.get("name") or ""
        if to.startswith("k") and to[1:].isdigit() and to in names:
            got[int(to[1:])] = (names[to]["page"] + 1, names[to]["to"][1])
    return [got.get(j) for j in range(1, n + 1)]


def _print(url, fill):
    """Seite laden und drucken; `fill(pdf)` -> JavaScript für einen zweiten Druck oder ""."""
    from PySide6.QtCore import QMarginsF, QUrl
    from PySide6.QtGui import QPageLayout, QPageSize
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile
    layout = QPageLayout(QPageSize(QPageSize.A4), QPageLayout.Portrait,
                         QMarginsF(25, 25, 25, 20), QPageLayout.Millimeter)      # Ränder in CSS beachtet Qt nicht
    profile = QWebEngineProfile()                          # ohne Namen: nichts bleibt auf der Platte
    page = QWebEnginePage(profile)
    try:
        def load(done):
            page.loadFinished.connect(done)
            page.load(QUrl.fromLocalFile(str(url)))
        if not _wait(load, LOAD_MS, "loading"):
            raise RuntimeError("PDF: page not loaded")
        data = b""
        for _ in range(2):
            data = bytes(_wait(lambda done: page.printToPdf(done, layout), PRINT_MS, "printing"))
            if not data.startswith(b"%PDF"):
                raise RuntimeError("PDF: printing failed")
            js = fill(data)
            if not js:
                break
            _wait(lambda done, js=js: page.runJavaScript(js + ";1", 0, done), LOAD_MS, "page numbers")
        return data
    finally:
        page.deleteLater()                                 # Seite vor ihrem Profil
        page.destroyed.connect(profile.deleteLater)


def write_pdf(path, blocks, columns=1, missed=None):
    """Dieselben Blöcke wie `lines.write_docx` als PDF; Vorlage, Schrift und Bezeichner gelten auch hier. -> Pfad"""
    import pymupdf
    path = Path(path)
    tmp = Path(tempfile.mkdtemp(prefix="si_pdf_"))
    try:
        text, heads = to_html(blocks, tmp, columns, missed)
        (tmp / "si.html").write_text(text, encoding="utf-8")
        shown = next((b[1] if len(b) > 1 else SI.toc_entries(blocks) for b in blocks if b[0] == "toc"), [])

        def fill(data):
            """Seiten im Verzeichnis, die von den geschätzten abweichen."""
            with pymupdf.open("pdf", data) as d:
                at = _pages(d, len(heads))
            wrong = [(j, p[0]) for j, (e, p) in enumerate(zip(shown, at), 1) if p and p[0] != e[1]]
            shown[:] = [(e[0], p[0] if p else e[1], e[2]) for e, p in zip(shown, at)] + list(shown[len(at):])
            return ";".join(f'document.getElementById("n{j}").textContent="{p}"' for j, p in wrong)
        shown = list(shown)
        data = _print(tmp / "si.html", fill)
        with pymupdf.open("pdf", data) as d:
            at = _pages(d, len(heads))
            page = d[0]
            for ln in page.get_links():                    # Marken nur zum Auslesen
                if ln["from"].width < 3:
                    page.delete_link(ln)
            toc, last = [], 0
            for (t, lvl), p in zip(heads, at):
                if p:
                    lvl = min(lvl, last + 1)               # eine Ebene nach der anderen, sonst lehnt PDF das Verzeichnis ab
                    toc.append([lvl, t, p[0], {"kind": pymupdf.LINK_GOTO, "to": pymupdf.Point(0, max(0, d[p[0] - 1].rect.height - p[1])), "zoom": 0}])
                    last = lvl
            d.set_toc(toc)
            d.del_xml_metadata()
            d.set_metadata({**dict.fromkeys(("producer", "creator", "author", "subject", "keywords", "creationDate", "modDate"), ""),
                            "title": _title(blocks, path)})      # nie Programm, Person oder Datum
            out = d.tobytes(garbage=3, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".tmp")
    part.write_bytes(out)
    replace_file(part, path)                               # in einem Zug (offen in einem Betrachter: PermissionError)
    return path