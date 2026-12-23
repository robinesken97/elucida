"""Screen-only inversion. Never mutate figures, pixmaps or export data."""
import elucida
import math
import os
import time
import weakref
import numpy as np
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QGraphicsEffect

_dark = False
_effects = weakref.WeakSet()

MIN_LUMA = 110      # dunkle gesättigte Farben auf Schwarz (reines Blau) sonst kaum lesbar


def dark_pixels(rgb):
    """Screen colours for a black canvas: mirror HSL lightness, keep the hue (red stays red, white -> #000000),
    then lift dark saturated colours. rgb: uint8 array (..., 3). Grey pixels (almost all of a plot) take the fast
    path, so rotating a molecule stays smooth."""
    out = 255 - rgb
    coloured = (rgb[..., 0] != rgb[..., 1]) | (rgb[..., 1] != rgb[..., 2])
    if coloured.any():
        c = rgb[coloured].astype(np.int32)       # int32: in int16 lief die Helligkeitssumme ab 128 über (weiße Säume)
        hi, lo = c.max(-1), c.min(-1)
        c += (255 - hi - lo)[:, None]
        luma = (54 * c[:, 0] + 183 * c[:, 1] + 19 * c[:, 2]) >> 8
        dim = (luma < MIN_LUMA) & (hi - lo > 32)
        t = (MIN_LUMA - luma[dim]) / (255.0 - luma[dim])
        c[dim] += ((255 - c[dim]) * t[:, None]).astype(np.int32)
        out[coloured] = c
    return out


BAND = 48           # Zeilen je Streifen: passt in den Cache, verteilt sich gut auf die Kerne
THREADS = min(4, os.cpu_count() or 1)
_pool = []


def _dark_rows(view):
    """`dark_pixels` streifenweise auf mehreren Kernen, an Ort und Stelle (view: H×W×4, Bytefolge B, G, R, A). Dasselbe
    Ergebnis wie in einem Stück."""
    def band(i):
        rows = view[i:i + BAND]
        rows[:, :, 2::-1] = dark_pixels(rows[:, :, 2::-1])
    starts = range(0, len(view), BAND)
    if view.shape[0] * view.shape[1] < 200_000 or THREADS < 2:
        for i in starts:
            band(i)
        return
    if not _pool:
        from concurrent.futures import ThreadPoolExecutor
        _pool.append(ThreadPoolExecutor(THREADS, thread_name_prefix="elucida-dark"))
    list(_pool[0].map(band, starts))


def dark_image(picture, half=False, opaque=False):
    """Bild für den dunklen Canvas umrechnen (neues QImage, gleiche Fläche auf dem Bildschirm). half: gröber umrechnen
    (True = halbe Seitenlänge, sonst Anteil) – nur beim Drehen auf langsamen Rechnern (`CanvasInvert.share`).
    opaque: Zeichenfläche (kein Vorschaubild) – durchsichtige oder nicht gezeichnete Pixel gelten als weißes Papier und
    werden schwarz; sonst blieb dort der alte Bildschirminhalt stehen (helle Zeile am Rand der Zeichenfläche)."""
    size, ratio = picture.size(), picture.devicePixelRatio()
    if opaque and picture.hasAlphaChannel():
        flat = QImage(size, QImage.Format_RGB32)
        flat.fill(Qt.white)
        picture.setDevicePixelRatio(1.0)
        p = QPainter(flat)
        p.drawImage(0, 0, picture)
        p.end()
        picture = flat
    f = 0.5 if half is True else float(half)
    if 0 < f < 1 and size.width() * size.height() > 1_000_000:
        picture = picture.scaled(int(size.width() * f), int(size.height() * f), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        ratio = ratio * picture.width() / size.width()         # dieselbe Fläche: Pixel je Punkt sinken mit
    # Farben ohne vorab eingerechnete Deckkraft umrechnen: Vorschaubilder haben durchsichtigen Grund, dessen Pixel
    # (0, 0, 0, 0) sonst zu Weiß mit Deckkraft 0 würden (ungültig, zerstörte die Bilder des Startbildschirms)
    if picture.format() not in (QImage.Format_RGB32, QImage.Format_ARGB32):
        picture = picture.convertToFormat(QImage.Format_ARGB32)
    view = np.frombuffer(picture.bits(), np.uint8).reshape(picture.height(), picture.bytesPerLine() // 4, 4)
    _dark_rows(view)
    picture.setDevicePixelRatio(ratio)
    return picture


def _photo_boxes(effect, source):
    """Fotos (Achsen mit `_photo`, core.uvvis._images) im Bild des Widgets: [(Zeilen, Spalten, Original-RGB, Deckkraft
    0..1)]. Die Abbildung bleibt unverändert; nur die Bildschirmpixel werden danach zurückgesetzt."""
    widget = effect._widget() if getattr(effect, "_widget", None) else None
    fig = getattr(widget, "figure", None)
    if fig is None:
        return []
    axes = [a for a in fig.axes if getattr(a, "_photo", None) is not None and a.get_visible() and a.images]
    if not axes:
        return []
    img = source.convertToFormat(QImage.Format_ARGB32)
    view = np.frombuffer(img.bits(), np.uint8).reshape(img.height(), img.bytesPerLine() // 4, 4)
    H, W = img.height(), img.width()
    out = []
    for a in axes:
        bb = a.bbox                                        # Pixel der Abbildung = Gerätepixel (dpi mit devicePixelRatio)
        mask = a._photo if isinstance(a._photo, np.ndarray) else np.asarray(a.images[0].get_array())[..., 3]
        r0, r1 = max(0, int(round(H - bb.y1))), min(H, int(round(H - bb.y0)))
        c0, c1 = max(0, int(round(bb.x0))), min(W, int(round(bb.x1)))
        if r1 <= r0 or c1 <= c0 or bb.width <= 0 or bb.height <= 0:
            continue
        ys = ((np.arange(r0, r1) + 0.5 - (H - bb.y1)) * mask.shape[0] / bb.height).astype(int).clip(0, mask.shape[0] - 1)
        xs = ((np.arange(c0, c1) + 0.5 - bb.x0) * mask.shape[1] / bb.width).astype(int).clip(0, mask.shape[1] - 1)
        out.append((slice(r0, r1), slice(c0, c1), view[r0:r1, c0:c1, :3].astype(np.int32),
                    mask[ys][:, xs].astype(np.float32) / 255))
    return out


def _keep_photos(picture, photos):
    """Fotopixel wie im hellen Bild; durchsichtige Teile (freigestellt) zeigen das dunkle Bild darunter: hell = a·Foto +
    (1−a)·Grund, dunkel(Grund) = 255 − Grund (grau) -> hell + (1−a)·(2·dunkel − 255)."""
    view = np.frombuffer(picture.bits(), np.uint8).reshape(picture.height(), picture.bytesPerLine() // 4, 4)
    for rows, cols, light, alpha in photos:
        dark = view[rows, cols, :3].astype(np.int32)
        view[rows, cols, :3] = np.clip(light + (1 - alpha[..., None]) * (2 * dark - 255), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------- 3D-Bilder: eigene Beleuchtung behalten
MIN_ATOM = 0.30     # Atomfarben dunkler als das (Helligkeit 0..1) gingen auf Schwarz unter: am Bildschirm so weit aufhellen


def screen_color(c):
    """Farbe einer Linie oder Schrift auf dem dunklen Canvas (`dark_pixels` für eine matplotlib-Farbe)."""
    from matplotlib.colors import to_rgba
    r, g, b, a = to_rgba(c)
    v = dark_pixels(np.array([[round(r * 255), round(g * 255), round(b * 255)]], np.uint8))[0] / 255.0
    return (*(float(x) for x in v), a)


def atom_lift(rgb):
    """Anteil Weiß, der eine sehr dunkle Atomfarbe auf Schwarz sichtbar macht (0 für fast alle)."""
    lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
    return max(0.0, (MIN_ATOM - lum) / (1 - lum))


class ScreenColors:
    """Linien und Texte einer Abbildung für den dunklen Canvas umfärben und danach genau zurücksetzen. Für Abbildungen, die
    ihre Bildschirmfarben selbst kennen (`register`, `_screen`): das fertige Bild wird dann nicht mehr umgekehrt."""

    def __init__(self):
        self.old = {}                                      # id -> (Künstler, Rückweg): hält ihn, die Kennung bleibt eindeutig

    def keep(self, artist, back):
        self.old[id(artist)] = (artist, back)

    def __contains__(self, artist):
        return id(artist) in self.old

    def restore(self):
        for _, back in self.old.values():
            back()
        self.old.clear()

    def line(self, a):
        c, mf, me = a.get_color(), a.get_markerfacecolor(), a.get_markeredgecolor()
        a.set_color(screen_color(c))
        marked = a.get_marker() not in (None, "None", "", " ")
        if marked:
            a.set_markerfacecolor(mf if mf in ("none", "None") else screen_color(mf))
            a.set_markeredgecolor(me if me in ("none", "None") else screen_color(me))
        self.keep(a, lambda: (a.set_color(c), marked and (a.set_markerfacecolor(mf), a.set_markeredgecolor(me))))

    def patch(self, a):
        f, e = a.get_facecolor(), a.get_edgecolor()
        a.set(facecolor=screen_color(f), edgecolor=screen_color(e))
        self.keep(a, lambda: a.set(facecolor=f, edgecolor=e))

    def collection(self, a, fill=None):
        """fill(RGBA-Feld) -> Füllfarben am Bildschirm; ohne: umgekehrt wie die Ränder."""
        f, e = a.get_facecolor().copy(), a.get_edgecolor().copy()
        turn = lambda v: np.array([screen_color(c) for c in v]).reshape(-1, 4)         # noqa: E731
        a.set(facecolor=(fill or turn)(f), edgecolor=turn(e))
        self.keep(a, lambda: a.set(facecolor=f, edgecolor=e))

    def text(self, a, halo=None):
        """Schrift, ihr Rand, Kasten und Pfeil. halo: Randbreite (pt) für Schrift ohne eigenen Rand, damit sie auf hellen wie
        dunklen Atomen lesbar bleibt."""
        import copy
        from matplotlib import patheffects as PE
        c, effects = a.get_color(), a.get_path_effects()
        a.set_color(screen_color(c))
        new = []
        for p in effects or ():
            gc = getattr(p, "_gc", None)
            if gc and "foreground" in gc:
                p = copy.copy(p)
                p._gc = dict(gc, foreground=screen_color(gc["foreground"]))
            new.append(p)
        if not new and halo:
            new = [PE.withStroke(linewidth=halo, foreground="black")]
        a.set_path_effects(new)
        parts = [p for p in (a.get_bbox_patch(), getattr(a, "arrow_patch", None)) if p is not None]
        for p in parts:
            self.patch(p)
        self.keep(a, lambda: (a.set_color(c), a.set_path_effects(effects)))

    def rest(self, fig, own=(), halo=None):
        """Alles, was noch nicht umgefärbt ist, außer den Künstlern in own (Kennungen) und Bildern."""
        from matplotlib.collections import Collection
        from matplotlib.lines import Line2D
        from matplotlib.patches import Patch
        from matplotlib.text import Text
        if fig.patch not in self:
            self.patch(fig.patch)
        for a in [*fig.texts, *fig.lines, *fig.patches, *(c for ax in fig.axes for c in
                  (*ax.lines, *ax.patches, *ax.texts, *ax.collections, ax.title, ax._left_title, ax._right_title))]:
            if a in self or id(a) in own:
                continue
            if isinstance(a, Text):
                self.text(a, halo)
            elif isinstance(a, Line2D):
                self.line(a)
            elif isinstance(a, Collection):
                self.collection(a)
            elif isinstance(a, Patch):
                self.patch(a)


def own_colors(widget, screen):
    """screen: Objekt mit `screen(dunkel) -> bool` (False: gilt nicht mehr für den heutigen Inhalt), das die Abbildung auf
    diesem Widget vor jedem Zeichnen selbst in die Farben des Bildschirms setzt."""
    if getattr(widget, "_canvas_invert", None) is not None:
        widget.__dict__["_screen"] = weakref.ref(screen)


def _prepare(widget, dark):
    d, fig = widget.__dict__, widget.figure
    ref, was = d.get("_screen"), d.get("_screen_ready")
    if ref is None:
        return
    if not was:
        d["_light_face"] = fig.get_facecolor()
    screen = ref()
    done = bool(screen is not None and screen.screen(dark) and dark)
    if was and not done and fig.get_facecolor() == d.get("_dark_face"):    # inzwischen anderer Inhalt: wieder helles Papier
        fig.set_facecolor(d["_light_face"])
    if done:
        d["_dark_face"] = fig.get_facecolor()
    d["_screen_ready"] = done                              # Puffer schon in Bildschirmfarben: nicht mehr umkehren


def _own_draw(widget):
    """Zeichnen am Bildschirm in dessen Farben, Speichern (auch Kacheln aus der Vorschau) immer in den hellen."""
    draw, save = widget.draw, widget.print_figure

    def screen_draw(*a, **k):
        _prepare(widget, widget._canvas_invert.isEnabled())
        return draw(*a, **k)

    def light_save(*a, **k):
        _prepare(widget, False)
        try:
            return save(*a, **k)
        finally:
            _prepare(widget, widget._canvas_invert.isEnabled())
    widget.draw, widget.print_figure = screen_draw, light_save


class CanvasInvert(QGraphicsEffect):
    suspended = False
    fast = False        # beim Drehen gröber umrechnen: nur, wenn die volle Umrechnung zu lange braucht (siehe moving)
    share = 0.5         # … Anteil der Seitenlänge
    full_s = 0.0        # gemessene Dauer der vollen Umrechnung (s)
    draw_s = 0.0        # Dauer des letzten Zeichnens ganz (s)
    ROOM = 0.016        # so viel Zeit bekommt die Umrechnung beim Drehen
    opaque = True       # Zeichenfläche; False: Bild mit durchsichtigem Grund (QLabel, Vorschaubilder)

    def draw(self, painter):
        # In Gerätepixeln: mit logischen Koordinaten blieb am unteren Rand eine Zeile des hellen Originals stehen (Rundung
        # auf HiDPI), die beim Drehen flackerte.
        from PySide6.QtGui import QTransform
        widget = self._widget() if getattr(self, "_widget", None) else None
        if widget is not None and widget.__dict__.get("_screen_ready"):
            self.draw_s = 0.0
            self.drawSource(painter)
            return
        start = time.perf_counter()
        offset = QPoint()
        pixmap = self.sourcePixmap(Qt.DeviceCoordinates, offset, QGraphicsEffect.NoPad)
        if pixmap.isNull():
            return
        source = pixmap.toImage()
        ratio = source.devicePixelRatio()                  # vor dark_image (setzt es bei opaque auf 1)
        area = QRectF(offset.x(), offset.y(), source.width() / ratio, source.height() / ratio)
        photos = _photo_boxes(self, source)
        t0 = time.perf_counter()
        picture = dark_image(source, self.share if self.fast else False, self.opaque)
        if not self.fast:
            dt = time.perf_counter() - t0
            self.full_s = min(dt, 2 * self.full_s) if self.full_s else dt     # ein einzelner Ausreißer zählt kaum
        # shortcut: in halber Auflösung (Drehen; nur X-Ray/NMR, ohne Fotos) bleiben Fotos umgerechnet, sonst Kästen skalieren
        if photos and picture.size() == source.size():
            _keep_photos(picture, photos)
        painter.setWorldTransform(QTransform())
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        # Zielfläche aus dem Quellbild, nicht aus devicePixelRatio des halben Bilds: bei 100 % (Verhältnis 0,5) zeichnete
        # Qt es in halber Größe links oben (Windows-Bericht 1.5.0)
        if self.opaque:                                    # Fläche zuerst schwarz, einen Punkt über den Rand: deckt das Bild
            painter.fillRect(area.adjusted(0, 0, 1, 1), Qt.black)   # eine Zeile nicht (Rundung), bleibt nichts Helles stehen
        painter.drawImage(area, picture)
        self.draw_s = time.perf_counter() - start


def register(widget):
    if elucida.drawing_enabled():
        effect = CanvasInvert()                            # setGraphicsEffect übernimmt den Besitz
        from PySide6.QtWidgets import QLabel
        effect.opaque = not isinstance(widget, QLabel)
        widget.setGraphicsEffect(effect)
        widget._canvas_invert = effect
        effect._widget = weakref.ref(widget)               # Abbildung des Widgets: Fotos bleiben unverändert
        effect.setEnabled(_dark)
        _effects.add(effect)
        if hasattr(widget, "print_figure"):
            _own_draw(widget)
    return widget


def moving(widget, on):
    """Während im Bild gedreht wird: der Effekt rechnet weiter in voller Auflösung, solange das schnell genug geht
    (gemessen an den vorigen vollen Bildern, `CanvasInvert.ROOM`), sonst gerade so grob wie nötig, nie unter der Hälfte.
    Entschieden wird einmal je Ziehen, damit nichts flackert; beim Loslassen wieder voll."""
    effect = getattr(widget, '_canvas_invert', None)
    if effect is None:
        return
    if on and not effect.fast and effect.full_s > effect.ROOM * 1.4:
        effect.share = max(0.5, math.sqrt(effect.ROOM / effect.full_s))
    elif on:
        return
    if effect.fast != bool(on):
        effect.fast = bool(on)
        if not on:
            widget.update()


def suspend(widget, off):
    """Text statt Bild im Widget: das Theme sorgt schon für Lesbarkeit."""
    effect = getattr(widget, '_canvas_invert', None)
    if effect is not None:
        effect.suspended = off
        effect.setEnabled(_dark and not off)


def configure(dark):
    global _dark
    _dark = bool(dark)
    for effect in list(_effects):
        try:
            effect.setEnabled(_dark and not effect.suspended)
            widget = effect._widget() if getattr(effect, "_widget", None) else None
            if widget is not None and widget.__dict__.get("_screen") is not None:
                widget.draw_idle()                         # Puffer hat noch die Farben des anderen Canvas
        except RuntimeError:
            _effects.discard(effect)
