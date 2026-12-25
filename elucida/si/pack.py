"""Bilder für Word so klein wie möglich, ohne dass man es im Druck sieht (Nutzerwunsch: eine SI hat schnell hunderte Bilder).
Diagramme bleiben Vektorbilder, ohne überflüssige Nachkommastellen und doppelte Punkte, mit einem kleinen PNG als Ersatz für
Programme ohne SVG (Google Docs, Pages). Ist das Vektorbild schwerer als `SVG_MAX` und kein Diagramm (3D-Bilder aus tausenden
Flächen, Orbitale, Fotos), steht nur ein Rasterbild mit 400 dpi in der Datei. Die Dateien des Exports bleiben unberührt."""
import io
import re
import zlib

DPI = 400                             # Rasterbild ohne Vektorfassung (3D-Bilder: auch vergrößert am Bildschirm glatt)
FALLBACK_DPI = 220                    # Ersatz neben einem SVG
FALLBACK_COLORS = 64
SVG_MAX = 120_000                     # gepackt; darüber nur das Rasterbild
PLOT_MAX = 700_000                    # dasselbe für Diagramme (nur Linien und Text): ihre Schärfe geht vor
PLOT_PATHS = 1200                     # so viele Pfade hat ein Diagramm höchstens, ein 3D-Bild tausende
SVG_FROM = 30_000                     # kleinere SVG bleiben, wie sie sind
SVG_RAW = 4_000_000                   # ungepackt; darüber gar nicht erst versuchen
JPEG_QUALITY = 88
STEP = 0.08                           # pt: Punkte einer Linie, die näher beieinander liegen, sind im Druck einer
_NUM = re.compile(r"-?\d+\.\d{3,}")
_PLAIN = re.compile(r"(?:[MLCQz]|-?\d+(?:\.\d+)?(?=[\sMLCQz]|$)|\s+)+")
_SEG = re.compile(r"([A-Za-z])([^A-Za-z]*)")


def _short(m):
    t = f"{float(m.group()):.2f}".rstrip("0").rstrip(".")
    return "0" if t == "-0" else t


def _path(m):
    """Pfaddaten auf 0.01 pt, ohne Zwischenpunkte unter `STEP` (das Ende eines Zugs bleibt immer); Linienzüge als Schritte
    vom vorigen Punkt („l“, kürzer und besser zu packen), gerechnet aus den gerundeten Punkten, also ohne Aufsummieren."""
    text = m.group()
    if len(text) < 400 or not _PLAIN.fullmatch(text):      # kurz oder nicht von matplotlib (eingesetzte Struktur): unverändert
        return text
    segs = _SEG.findall(_NUM.sub(_short, text))
    out, last, run = [], None, False
    for k, (cmd, rest) in enumerate(segs):
        xy = rest.split()
        if cmd == "L" and last is not None and len(xy) == 2:
            p = float(xy[0]), float(xy[1])
            if abs(p[0] - last[0]) < STEP and abs(p[1] - last[1]) < STEP and k + 1 < len(segs) and segs[k + 1][0] == "L":
                continue
        was, last = last, (float(xy[-2]), float(xy[-1])) if cmd in "MLCQ" and len(xy) > 1 else None
        if cmd == "L" and was is not None and len(xy) == 2:
            dx, dy = (_num(b - a) for a, b in zip(was, last))
            lead = "l" if not run else "" if dx.startswith("-") else " "        # weitere Schritte ohne neuen Buchstaben
            out.append(lead + dx + ("" if dy.startswith("-") else " ") + dy)
            run = True
            continue
        run = False
        out.append(cmd + " ".join(xy))
    return "".join(out)


def _num(x):
    """Kürzeste Schreibweise auf 0.01: „.5“, „-1.25“, „3“."""
    t = f"{x:.2f}".rstrip("0").rstrip(".")
    return "0" if t in ("-0", "", "0") else t.replace("0.", ".", 1) if t.startswith(("0.", "-0.")) else t


def svg(data: bytes) -> bytes:
    """Nur Abbildungen von matplotlib (Koordinaten in Punkt); alles andere unverändert."""
    if len(data) < SVG_FROM or b"matplotlib" not in data[:3000]:
        return data
    text = data.decode("utf-8")
    cut = text.find("</defs>") + 1                         # Buchstaben (Einheiten der Schrift, verkleinert gesetzt) unverändert
    head, body = (text[:cut], text[cut:]) if 0 < cut < len(text) // 2 else ("", text)
    parts = re.split(r"(<defs>.*?</defs>)", body, flags=re.S)
    return (head + "".join(p if p.startswith("<defs>") else re.sub(r'(?<= d=")[^"]+', _path, p) for p in parts)).encode("utf-8")


def _open(data):
    from PIL import Image
    im = Image.open(io.BytesIO(data))
    im.load()
    if im.mode in ("RGBA", "LA", "P"):                    # auf Weiß, wie die Seite
        im = im.convert("RGBA")
        white = Image.new("RGB", im.size, "white")
        white.paste(im, mask=im.getchannel("A"))
        return white
    return im.convert("RGB")


def _sized(im, w_cm, dpi):
    from PIL import Image
    w = round((w_cm or 16.0) / 2.54 * dpi)
    return im.resize((w, max(1, round(im.height * w / im.width))), Image.LANCZOS) if im.width > 1.05 * w else im


def _png(im, colors=256):
    from PIL import Image
    if im.getcolors(256) or colors < 256:
        im = im.quantize(colors if not im.getcolors(colors) else 256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    out = io.BytesIO()
    im.save(out, "PNG", optimize=True)
    return out.getvalue()


def _jpeg(im, quality=JPEG_QUALITY):
    out = io.BytesIO()
    im.save(out, "JPEG", quality=quality, optimize=True, subsampling=0, progressive=True)
    return out.getvalue()


def picture(data: bytes, vector: bytes | None, w_cm: float):
    """Bild (PNG) und seine Vektorfassung für `w_cm` Breite -> (Daten, Endung, SVG oder None)."""
    try:
        im = _open(data)
    except Exception:                                     # kein lesbares Rasterbild: unverändert
        return data, ".png", vector
    if vector and len(vector) <= SVG_RAW:
        small = svg(vector)
        plot = small.count(b"<path") <= PLOT_PATHS and b"<image" not in small
        if len(zlib.compress(small, 6)) <= (PLOT_MAX if plot else SVG_MAX):
            got = _png(_sized(im, w_cm, FALLBACK_DPI), FALLBACK_COLORS)
            return (got if len(got) < len(data) else data), ".png", small
    im = _sized(im, w_cm, DPI)
    a, b = _png(im), _jpeg(im)
    best, ext = (b, ".jpg") if len(b) < 0.8 * len(a) else (a, ".png")
    return (best, ext, None) if len(best) < len(data) else (data, ".png", None)