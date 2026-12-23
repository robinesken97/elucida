"""Ganzes Molekülbild auf der Grafikkarte, nur solange gedreht, verschoben oder gezoomt wird: Kugeln, Stäbe, Elementsymbole
und Orbital in Bildschirmauflösung mit geglätteten Kanten. Ruhebild, Export, SI und Vorschaubilder zeichnen weiter
matplotlib und numpy; hier entsteht nie ein Bild, das gespeichert wird.
Licht und Farben wie `orbitals.ibo_light` (Stil „iboview“) bzw. `xray.SHADE["depth"]`, Kugeln und Stäbe aber je Pixel statt
aus Höhenlinien und Streifen; das Orbital wie `gpu3d` (gleiche Stützstellen, Treffer aus den ungerundeten Gitterwerten).
Shader: `assets/shaders/scene.*`, `scene_orb.frag` (`python tools/make_shaders.py`). Fenster, Einstellung und Rückfall
gehören zu `gpu3d`; vor dem ersten Bild vergleicht `check` mit einer numpy-Rechnung derselben erfundenen Szene."""
from __future__ import annotations

import math

import numpy as np

from elucida.core import gpu3d as GPU

ZOFF = 1000.0                                  # Tiefe in der Textur = z + ZOFF, 0 = nichts (scene.frag)
SS_PX = 3_500_000                              # bis zu so vielen Pixeln 2×2 Proben je Pixel, darüber eine (Speicher der Karte)
TILE = 32                                      # Kachel der Tiefenbereiche (gröber als im Ruhebild: schneller verteilt)
GRIDS = 8                                      # so viele Orbitale bleiben auf der Karte (vier NTO-Paare)
CHECK_PX = (200, 150)
CHECK_MEAN = 1.5                               # Selbstcheck: mittlere Abweichung (/255) höchstens
_S = {"w": None, "host": None, "ok": None}


def wanted():
    """Bild auf der Grafikkarte möglich (gleiche Einstellung wie `gpu3d`) und hier noch nicht gescheitert."""
    return GPU.wanted() and _S["ok"] is not False


def fail(reason):
    """Für diesen Lauf ohne Grafikkarte drehen; nur ausgeschaltet (Menü) ist kein Fehler."""
    if _S["ok"] is not False and GPU.wanted():
        _S["ok"] = False
        GPU.LOG("3D: rotation on the CPU (" + reason + ")")


def render(sc, W, H, scale=1.0, screen=None):
    """Bild W×H (uint8 RGBA, Zeile 0 oben, deckend; gültig bis zum nächsten Aufruf). Fehler -> Ausnahme.
    screen "light": statt dessen ein QImage zum Malen in der gerechneten Größe (scale < 1: kleiner als W×H, vergrößert wird
    beim Malen). screen "alpha": RGBA ohne Hintergrund (gerade Deckkraft, scale = 1).
    sc: dict(xlim, ylim, bg (RGB), prims (N×16: Anfang/Radius, Ende/Radius, Farbe/Aufhellung, Art/Sortiertiefe),
    phong (None oder dict wie `xray.SHADE` mit L, H), sprites (N×16) + atlas (h×w×2 uint8) oder None,
    orb (None oder dict vol, iso, plus, minus, alpha, R, center, zoff)). scale: Anteil der Auflösung (Seitenlänge)."""
    if not wanted():
        raise RuntimeError("GPU off")
    if _S["ok"] is None:
        _start()
    return _S["w"].run(sc, int(W), int(H), float(scale), screen)


def _start():
    """Einrichtung und Selbstcheck; Absturzmarke wie `gpu3d`."""
    if GPU._S["ok"] is None:
        GPU._start()                                              # Einrichtung der Karte, eigener Selbstcheck
    if not GPU.wanted():
        raise RuntimeError("GPU off")
    GPU._mark(True)
    try:
        _S["host"], _S["w"] = GPU._make_host(_widget_class())
        _S["ok"] = True
        d = check(*CHECK_PX)
        if d > CHECK_MEAN:
            raise RuntimeError(f"scene differs from CPU (mean {d:.2f}/255)")
    except Exception as ex:                                       # noqa: BLE001 – Rückfall: matplotlib beim Drehen
        _S["ok"] = None
        fail(str(ex) or type(ex).__name__)
        release()
        raise
    finally:
        GPU._mark(False)


def release():
    host = _S["host"]
    _S.update(host=None, w=None)
    if _S["ok"]:
        _S["ok"] = None
    if host is not None:
        import shiboken6
        if shiboken6.isValid(host):
            host.close()
            shiboken6.delete(host)


# ---------------------------------------------------------------------------- Selbstcheck
def check_scene(W, H):
    """Erfundene Szene: drei Kugeln, ein schräger Stab, ein Orbital (Volumen von `gpu3d`)."""
    from elucida.core import orbitals as ORB
    c, s = math.cos(0.5), math.sin(0.5)
    R = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    e = 3.6
    P = np.zeros((4, 16), np.float32)
    P[0, :4], P[0, 8:12] = (0.3, 0.2, 0.4, 0.6), (0.6, 0.6, 0.6, 0.0)
    P[1, :4], P[1, 8:12] = (-1.6, -0.9, -0.6, 0.5), (0.9, 0.2, 0.2, 0.1)
    P[2, :4], P[2, 8:12] = (2.9, 1.6, 0.2, 0.55), (0.3, 0.5, 0.9, 0.0)
    P[3, :4], P[3, 4:8] = (0.3, 0.2, 0.4, 0.16), (2.9, 1.6, 0.2, 0.12)
    P[3, 8:12], P[3, 12] = (0.6, 0.6, 0.6, 0.0), 1.0
    return dict(xlim=(-e, e), ylim=(-e * H / W, e * H / W), bg=(1.0, 1.0, 1.0), prims=P, phong=None, sprites=None,
                atlas=None, orb=dict(vol=GPU.test_volume(), iso=0.05, plus=(0.9, 0.3, 0.2), minus=(0.2, 0.4, 0.9),
                                     alpha=0.6, R=R, center=np.zeros(3), zoff=0.0)), ORB


def reference(sc, W, H):
    """Dieselbe Szene mit numpy (Kugeln/Stäbe je Teilpixel, Orbital mit `orbitals.render`) -> RGB 0..1, Zeile 0 oben."""
    from elucida.core import orbitals as ORB
    x0, x1 = sc["xlim"]
    y0, y1 = sc["ylim"]
    X, Y = np.meshgrid(x0 + (np.arange(2 * W) + 0.5) * (x1 - x0) / (2 * W),
                       y0 + (np.arange(2 * H) + 0.5) * (y1 - y0) / (2 * H))
    z, col = np.full(X.shape, -np.inf), np.ones(X.shape + (3,)) * np.asarray(sc["bg"])
    for p in sc["prims"].astype(float):
        A, r0, B, r1 = p[:3], p[3], p[4:7], p[7]
        if p[12] < 0.5:
            u, v = (X - A[0]) / r0, (Y - A[1]) / r0
            hit = u * u + v * v < 1
            n = np.stack([u, v, np.sqrt(np.clip(1 - u * u - v * v, 0, 1))], -1)
            zz = A[2] + r0 * n[..., 2]
        else:
            L = np.linalg.norm(B - A)
            a = (B - A) / L
            dxy = math.hypot(a[0], a[1])
            e = a[:2] / dxy
            al, v = (X - A[0]) * e[0] + (Y - A[1]) * e[1], (X - A[0]) * e[1] - (Y - A[1]) * e[0]
            s = al / dxy
            for _ in range(5):
                r = r0 + (r1 - r0) * np.clip(s / L, 0, 1)
                w = np.sqrt(np.clip(1 - (v / r) ** 2, 0, 1))
                s = (al + r * w * a[2]) / dxy
            hit = (np.abs(v) < r) & (s >= 0) & (s <= L)
            u = v / r
            n = np.stack([u * e[1] - a[2] * e[0] * w, -u * e[0] - a[2] * e[1] * w, dxy * w], -1)
            zz = A[2] + s * a[2] + r * n[..., 2]
        hit &= zz > z
        z[hit] = zz[hit]
        c = ORB.ibo_shade_rgb(p[8:11], n[hit])
        col[hit] = c + (1 - c) * p[11]
    o = sc["orb"]
    occ2 = (z - o["zoff"]).astype(np.float32)
    big = ORB.render(o["vol"], o["iso"], o["R"], o["center"], o["zoff"], sc["xlim"], sc["ylim"], 2 * W, 2 * H, o["plus"],
                     o["minus"], alpha=o["alpha"], occ=occ2, aa=False)
    out = big[..., :3] * big[..., 3:] + col * (1 - big[..., 3:])
    return out.reshape(H, 2, W, 2, 3).mean((1, 3))[::-1]


def check(W, H):
    """Mittlere Abweichung (/255) der Grafikkarte von `reference` über die Pixel mit Inhalt."""
    sc, _ = check_scene(W, H)
    ref = reference(sc, W, H)
    img = np.asarray(render(sc, W, H))[..., :3] / 255.0
    on = (np.abs(ref - 1).max(-1) > 0.01) | (np.abs(img - 1).max(-1) > 0.01)
    return float(np.abs(ref - img)[on].mean() * 255)


# ---------------------------------------------------------------------------- Eingaben der Shader
def _tiles(orb, xlim, ylim, W, H):
    """Tiefenbereich je Kachel (wie `gpu3d._tiles`, gröber) -> RGBA32F (lo, hi, aktiv, 0)."""
    vol, S = orb["vol"], orb.get("S")
    if S is None:
        S = surface(orb)
    m = float(np.linalg.norm(vol.axes.sum(axis=0)))
    px, py = (xlim[1] - xlim[0]) / W * TILE, (ylim[1] - ylim[0]) / H * TILE
    TW, TH = (W + TILE - 1) // TILE, (H + TILE - 1) // TILE
    k = int(math.ceil(m / min(px, py)))
    nx, ny = TW + 2 * k, TH + 2 * k
    tx, ty = np.floor((S[:, 0] - xlim[0]) / px).astype(np.int64) + k, np.floor((S[:, 1] - ylim[0]) / py).astype(np.int64) + k
    ok = (tx >= 0) & (tx < nx) & (ty >= 0) & (ty < ny)
    lo, hi = np.full(nx * ny, np.inf), np.full(nx * ny, -np.inf)
    ij, z = ty[ok] * nx + tx[ok], S[ok, 2]
    np.minimum.at(lo, ij, z)
    np.maximum.at(hi, ij, z)
    lo, hi = lo.reshape(ny, nx), hi.reshape(ny, nx)
    a, b = np.full((TH, TW), np.inf), np.full((TH, TW), -np.inf)
    for dy in range(2 * k + 1):                                  # um k Kacheln erweitern (Fläche zwischen den Stützstellen)
        for dx in range(2 * k + 1):
            np.minimum(a, lo[dy:dy + TH, dx:dx + TW], out=a)
            np.maximum(b, hi[dy:dy + TH, dx:dx + TW], out=b)
    act = np.isfinite(a)
    t = np.zeros((TH, TW, 4), np.float32)
    t[..., 0], t[..., 1], t[..., 2] = np.where(act, a - m, 0), np.where(act, b + m, 0), act
    return t


def surface(orb):
    """Randpunkte der Isofläche in der Ansicht (N×3 float32)."""
    from elucida.core import orbitals as ORB
    P = ORB.surface_points(orb["vol"], orb["iso"])
    return ((P - orb["center"]).astype(np.float32) @ np.asarray(orb["R"], np.float32).T)


def _ubo_orb(sc, W, H, ss, screen=None):
    from elucida.core import orbitals as ORB
    x0, x1 = sc["xlim"]
    y0, y1 = sc["ylim"]
    ub = np.zeros((19, 4), np.float32)
    ub[7] = (x0, y0, (x1 - x0) / W, (y1 - y0) / H)
    ub[8, :3] = W, H, TILE
    o = sc["orb"]
    ub[0, 3] = sc.get("fog", 1.0)                                 # Aufhellung nach hinten: zu Weiß oder (dunkler Canvas) Schwarz
    if o is not None:
        vol, R = o["vol"], np.asarray(o["R"], float)
        inv = vol.inv
        ub[0, :3] = (np.asarray(o["center"], float) - vol.origin) @ inv.T
        ub[1, :3], ub[2, :3], ub[3, :3] = R[0] @ inv.T, R[1] @ inv.T, R[2] @ inv.T
        M = inv @ R.T
        ub[4, :3], ub[5, :3], ub[6, :3] = M[0], M[1], M[2]
        ub[9] = (*vol.n, vol.step * 0.5)
        al = o["alpha"] if isinstance(o["alpha"], (tuple, list)) else (o["alpha"],) * 2
        ub[10] = o["iso"], al[0], al[1], o["zoff"]
        ub[11], ub[12, :3] = (*o["plus"][:3], 1.0), o["minus"][:3]
    ub[12, 3] = ss
    for i, (L, w) in enumerate(ORB.IBO_LIGHTS):
        ub[13 + i] = (*L, w)
    ub[16] = ORB.IBO_REG["orbital"]
    ub[17] = (*ORB.IBO_FADE, ORB.MAX_LAYERS, ORB.AA_EDGE)
    ub[18] = (*sc["bg"][:3], {None: 0, "light": 1, "alpha": -1}[screen])
    return ub


def _ubo_scene(sc):
    from elucida.core import orbitals as ORB
    x0, x1 = sc["xlim"]
    y0, y1 = sc["ylim"]
    ub = np.zeros((14, 4), np.float32)
    ub[4] = x0, y0, 2 / (x1 - x0), 2 / (y1 - y0)
    P = sc["prims"]
    z = np.concatenate([P[:, 2] + P[:, 3], P[:, 2] - P[:, 3], P[P[:, 12] > 0, 6]]) if len(P) else np.zeros(1)
    hi, lo = float(z.max()) + 1.0, float(z.min()) - 1.0
    ub[5, :2], ub[5, 3] = (hi, 1.0 / (hi - lo)), sc.get("fog", 1.0)
    for i, (L, w) in enumerate(ORB.IBO_LIGHTS):
        ub[6 + i] = (*L, w)
    ub[9] = ORB.IBO_REG["atom"]
    ph = sc.get("phong")
    if ph is not None:
        ub[10], ub[11] = (*ph["L"], 1.0), (*ph["H"], ph["p"])
        ub[12] = ph["ka"], ph["kd"], ph["ks"], float(np.dot(ph["L"], ph["H"]))
    return ub


# ---------------------------------------------------------------------------- Qt
_CLS = []


def _widget_class():
    if _CLS:
        return _CLS[0]
    import shiboken6
    from PySide6.QtCore import QSize
    from PySide6.QtGui import (QColor, QImage, QRhi, QRhiBuffer, QRhiColorAttachment, QRhiDepthStencilClearValue,
                               QRhiGraphicsPipeline, QRhiRenderBuffer, QRhiSampler, QRhiShaderResourceBinding as B,
                               QRhiShaderStage, QRhiTexture, QRhiTextureRenderTarget, QRhiTextureRenderTargetDescription,
                               QRhiTextureSubresourceUploadDescription, QRhiTextureUploadEntry, QRhiVertexInputAttribute,
                               QRhiVertexInputBinding, QRhiVertexInputLayout, QRhiViewport, QShader)
    from PySide6.QtWidgets import QRhiWidget
    import elucida
    F, VF = QRhiTexture.Format, B.StageFlag.VertexStage | B.StageFlag.FragmentStage
    FRAG, RT = B.StageFlag.FragmentStage, QRhiTexture.Flag.RenderTarget
    SH = elucida.ROOT / "assets" / "shaders"
    CORNERS = np.array([[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]], np.float32)
    TRI = np.array([[-1, -1], [3, -1], [-1, 3]], np.float32)

    class GpuScene(QRhiWidget):
        """Durchgänge: Atome (Farbe + Tiefe, 2× je Richtung) -> Elementsymbole -> Orbital je Pixel -> Zusammensetzen mit
        geglätteten Kanten -> (bei scale < 1) auf die Bildgröße. Ergebnis über grabFramebuffer."""

        def __init__(self):
            super().__init__()
            self.setColorBufferFormat(QRhiWidget.TextureFormat.RGBA8)
            self.job, self.err = None, None
            self._forget()

        def _forget(self, alive=True):
            """Alles freigeben und neu anfangen (Fenster weg; alive=False: die Grafikschnittstelle gibt es schon nicht mehr)."""
            d = self.__dict__ if alive else {}
            GPU.discard(*(t[0] for t in d.get("_tex", {}).values()), *(b[0] for b in d.get("_buf", {}).values()),
                        *(t for g in d.get("_grids", {}).values() for t in g[1:]), *(x for p in d.get("_pipe", {}).values() for x in p),
                        *d.get("_srb", {}).values())
            self._drop_targets(d.get("_rt", {}))
            self._rhi = self._ptr = self._first = None
            self._grids = {}                                      # Gitter der letzten Orbitale (NTO: Loch und Teilchen)
            self._tex, self._buf, self._rt, self._srb, self._pipe = {}, {}, {}, {}, {}

        @staticmethod
        def _drop_targets(rt):
            GPU.discard(*(x for v in rt.values() if isinstance(v, tuple) and len(v) == 3 for x in v[:2]
                          if not isinstance(x, int)), rt.get("ds"))

        def _drop_srb(self, keep=lambda key: False):
            for key in [k for k in self._srb if not keep(k)]:
                srb = self._srb.pop(key)
                if all(p[1] is not srb for p in self._pipe.values()):       # Bauplan einer Pipeline: bleibt
                    GPU.discard(srb)

        def initialize(self, cb):
            pass

        def releaseResources(self):
            self._forget()

        def _init(self):
            rhi = self.rhi()
            if rhi is None:
                raise RuntimeError("no QRhi")
            ptr = shiboken6.getCppPointer(rhi)[0]
            if self._rhi is not None and self._ptr == ptr:
                return
            self._forget(alive=self._rhi is None)
            for f in (QRhi.Feature.ThreeDimensionalTextures, QRhi.Feature.Instancing):
                if not rhi.isFeatureSupported(f):
                    raise RuntimeError(f"{rhi.backendName()}: {f.name} missing")
            for f in (F.RGBA8, F.R32F, F.RGBA16F):
                if not rhi.isTextureFormatSupported(f, RT):
                    raise RuntimeError(f"{rhi.backendName()}: no {f.name} render target")
            self._ptr = ptr
            self.yup = rhi.isYUpInFramebuffer()
            m = rhi.clipSpaceCorrMatrix()
            self.corr = np.array([m.column(i).toTuple() for i in range(4)], np.float32)          # spaltenweise wie GLSL
            self._first = rhi.nextResourceUpdateBatch()
            for name, a in (("corners", CORNERS), ("tri", TRI)):
                b = rhi.newBuffer(QRhiBuffer.Type.Immutable, QRhiBuffer.UsageFlag.VertexBuffer, a.nbytes)
                b.create()
                self._first.uploadStaticBuffer(b, a.tobytes())
                self._buf[name] = (b, a.nbytes)
            for name, n in (("u_scene", 14), ("u_orb", 19), ("u_up", 1)):
                self._buf[name] = (self._new_buffer(rhi, QRhiBuffer.UsageFlag.UniformBuffer, n * 16), n * 16)

            def sampler(fl):
                s = rhi.newSampler(fl, fl, QRhiSampler.Filter.None_, QRhiSampler.AddressMode.ClampToEdge,
                                   QRhiSampler.AddressMode.ClampToEdge, QRhiSampler.AddressMode.ClampToEdge)
                s.create()
                return s
            self.near, self.lin = sampler(QRhiSampler.Filter.Nearest), sampler(QRhiSampler.Filter.Linear)
            self.sh = {}
            for n in ("orb.vert", "scene.vert", "sprite.vert", "scene.frag", "sprite.frag", "scene_orb.frag",
                      "scene_comp.frag", "scene_up.frag"):
                s = QShader.fromSerialized((SH / (n + ".qsb")).read_bytes())
                if not s.isValid():
                    raise RuntimeError("invalid shader " + n)
                self.sh[n] = s
            self._rhi = rhi

        @staticmethod
        def _new_buffer(rhi, usage, size):
            b = rhi.newBuffer(QRhiBuffer.Type.Dynamic, usage, size)
            if not b.create():
                raise RuntimeError("buffer")
            return b

        def _fill(self, u, name, a):
            """Vertexpuffer mit Reserve (wächst selten)."""
            raw = np.ascontiguousarray(a, np.float32).tobytes()
            if name not in self._buf or self._buf[name][1] < len(raw):
                size = max(4096, 2 * len(raw))
                if name in self._buf:
                    GPU.discard(self._buf[name][0])
                self._buf[name] = (self._new_buffer(self._rhi, QRhiBuffer.UsageFlag.VertexBuffer, size), size)
            u.updateDynamicBuffer(self._buf[name][0], 0, raw)

        def _texture(self, name, fmt, w, h, d=0, flag=None):
            key = (fmt, w, h, d)
            t = self._tex.get(name)
            if t is None or t[1] != key:
                tex = (self._rhi.newTexture(fmt, w, h, d, 1, QRhiTexture.Flag.ThreeDimensional) if d else
                       self._rhi.newTexture(fmt, QSize(w, h), 1, flag or QRhiTexture.Flag(0)))
                if not tex.create():
                    raise RuntimeError("texture " + name)
                if t is not None:
                    GPU.discard(t[0])
                self._tex[name] = (tex, key)
                self._drop_srb()                                  # Bindungen zeigen auf die alte Textur
            return self._tex[name][0]

        def _upload(self, u, name, fmt, a):
            u.uploadTexture(self._texture(name, fmt, a.shape[1], a.shape[0]), QRhiTextureUploadEntry(
                0, 0, QRhiTextureSubresourceUploadDescription(np.ascontiguousarray(a).tobytes())))

        def _targets(self, w, h, ss):
            """Zwischenbilder der Größe (w, h) mit ss² Proben für die Atome."""
            if self._rt.get("key") == (w, h, ss):
                return
            self._drop_targets(self._rt)
            rhi, big = self._rhi, QSize(w * ss, h * ss)
            col = self._texture("scol", F.RGBA8, w * ss, h * ss, flag=RT)
            zs = self._texture("zs", F.R32F, w * ss, h * ss, flag=RT)
            pre = self._texture("pre", F.RGBA16F, w, h, flag=RT)
            mid = self._texture("mid", F.RGBA8, w, h, flag=RT)
            ds = rhi.newRenderBuffer(QRhiRenderBuffer.Type.DepthStencil, big, 1)
            if not ds.create():
                raise RuntimeError("depth buffer")
            self._rt = {"key": (w, h, ss), "ds": ds}

            def target(name, attach, depth=None, flags=None):
                d = QRhiTextureRenderTargetDescription()
                d.setColorAttachments([QRhiColorAttachment(t) for t in attach])
                if depth is not None:
                    d.setDepthStencilBuffer(depth)
                rt = rhi.newTextureRenderTarget(d, flags) if flags is not None else rhi.newTextureRenderTarget(d)
                rp = rt.newCompatibleRenderPassDescriptor()
                rt.setRenderPassDescriptor(rp)
                if not rt.create():
                    raise RuntimeError("render target " + name)
                self._rt[name] = (rt, rp, d)
            target("atoms", (col, zs), ds)
            target("sprites", (col,), None, QRhiTextureRenderTarget.Flag.PreserveColorContents)
            target("orb", (pre,))
            target("comp", (mid,))

        def _pipeline(self, name, vert, frag, rp, binds, inst=False, depth=False, blend=False, n_col=1, grid=0):
            """Bindungen je Größe neu, das Übersetzen der Shader nur einmal (Bindungen und Ziele gleicher Bauart passen)."""
            rhi, srb = self._rhi, self._srb.get((name, grid))
            if srb is None:
                srb = rhi.newShaderResourceBindings()
                srb.setBindings(binds)
                if not srb.create():
                    raise RuntimeError("bindings " + name)
                self._srb[name, grid] = srb
            if name in self._pipe:
                return self._pipe[name][0], srb
            p = rhi.newGraphicsPipeline()
            p.setShaderStages([QRhiShaderStage(QRhiShaderStage.Type.Vertex, self.sh[vert]),
                               QRhiShaderStage(QRhiShaderStage.Type.Fragment, self.sh[frag])])
            A = QRhiVertexInputAttribute
            lay = QRhiVertexInputLayout()
            if inst:
                lay.setBindings([QRhiVertexInputBinding(8),
                                 QRhiVertexInputBinding(64, QRhiVertexInputBinding.Classification.PerInstance)])
                lay.setAttributes([A(0, 0, A.Format.Float2, 0)] + [A(1, i + 1, A.Format.Float4, 16 * i) for i in range(4)])
            else:
                lay.setBindings([QRhiVertexInputBinding(8)])
                lay.setAttributes([A(0, 0, A.Format.Float2, 0)])
            p.setVertexInputLayout(lay)
            p.setShaderResourceBindings(srb)
            p.setRenderPassDescriptor(rp)
            if depth:
                p.setDepthTest(True)
                p.setDepthWrite(True)
                p.setDepthOp(QRhiGraphicsPipeline.CompareOp.Less)
            tb = []
            for _ in range(n_col):
                b = QRhiGraphicsPipeline.TargetBlend()
                b.enable = blend                                  # Vorgabe von Qt: vormultipliziert (One, 1 − Alpha)
                tb.append(b)
            p.setTargetBlends(tb)
            if not p.create():
                raise RuntimeError("pipeline " + name)
            self._pipe[name] = (p, srb, rp)
            return p, srb

        def render(self, cb):
            try:
                self._render(cb)
            except Exception as ex:                               # noqa: BLE001 – in run() gemeldet
                self.err = ex

        def _render(self, cb):
            self._init()
            rhi, u, zero = self._rhi, self._rhi.nextResourceUpdateBatch(), QRhiDepthStencilClearValue(1.0, 0)
            clear = QColor(0, 0, 0, 0)
            if self._first is not None:
                u.merge(self._first)
                self._first = None
            if self.job is None:                                  # Zeichnen beim Zeigen: nur die Uploads abschicken
                cb.beginPass(self.renderTarget(), clear, zero, u)
                cb.endPass()
                return
            sc, w, h, ss, screen = self.job
            out = self.renderTarget().pixelSize()
            W, H = out.width(), out.height()
            self._targets(w, h, ss)
            orb = sc["orb"]
            us, uo = _ubo_scene(sc), _ubo_orb(sc, w, h, ss, screen)
            us[:4], us[5, 2], uo[8, 3] = self.corr, self.yup, self.yup
            u.updateDynamicBuffer(self._buf["u_scene"][0], 0, us.tobytes())
            u.updateDynamicBuffer(self._buf["u_orb"][0], 0, uo.tobytes())
            u.updateDynamicBuffer(self._buf["u_up"][0], 0, np.array([W, H, 0, 0], np.float32).tobytes())
            self._fill(u, "prims", sc["prims"] if len(sc["prims"]) else np.zeros((1, 16)))
            sprites = sc.get("sprites")
            if sprites is not None and len(sprites):
                self._fill(u, "sprites", sprites)
                if self._tex.get("atlas", (None, None, None))[2:] != (sc["atlas_key"],):
                    self._upload(u, "atlas", F.RG8, sc["atlas"])
                    self._tex["atlas"] = (*self._tex["atlas"][:2], sc["atlas_key"])
            grid = self._grid(u, orb["vol"]) if orb is not None else 0
            if orb is not None:
                self._upload(u, "tiles", F.RGBA32F, _tiles(orb, sc["xlim"], sc["ylim"], w, h))
            else:                                                 # Bindung verlangt etwas (cp.w = 0: nie gelesen)
                self._texture("none", F.R32F, 2, 2, 2)
                self._texture("noneh", F.R16F, 2, 2, 2)
                if "tiles" not in self._tex:
                    self._texture("tiles", F.RGBA32F, 1, 1)
            T = {k: v[0] for k, v in self._tex.items()}
            T["vol"], T["volh"] = self._grids[grid][1:] if grid else (T["none"], T["noneh"])
            buf = {k: v[0] for k, v in self._buf.items()}

            def tex(i, name, linear=False):
                return B.sampledTexture(i, FRAG, T[name], self.lin if linear else self.near)

            def draw(rt, size, pipe, vb, n, inst=0, up=None):
                p, srb = pipe
                cb.beginPass(rt, clear, zero, up)
                if n:
                    cb.setGraphicsPipeline(p)
                    cb.setViewport(QRhiViewport(0, 0, size[0], size[1]))
                    cb.setShaderResources(srb)
                    cb.setVertexInput(0, vb)
                    cb.draw(n, inst) if inst else cb.draw(n)
                cb.endPass()
            rt, rp, _ = self._rt["atoms"]
            draw(rt, (w * ss, h * ss), self._pipeline("atoms", "scene.vert", "scene.frag", rp,
                 [B.uniformBuffer(0, VF, buf["u_scene"])], inst=True, depth=True, n_col=2),
                 [(buf["corners"], 0), (buf["prims"], 0)], 6 if len(sc["prims"]) else 0, len(sc["prims"]), u)
            if sprites is not None and len(sprites):
                rt, rp, _ = self._rt["sprites"]
                draw(rt, (w * ss, h * ss), self._pipeline("sprites", "sprite.vert", "sprite.frag", rp,
                     [B.uniformBuffer(0, VF, buf["u_scene"]), tex(1, "zs"), tex(2, "atlas", True)], inst=True, blend=True),
                     [(buf["corners"], 0), (buf["sprites"], 0)], 6, len(sprites))
            binds = [B.uniformBuffer(0, FRAG, buf["u_orb"]), tex(1, "vol"), tex(2, "volh", True), tex(3, "tiles"), tex(4, "zs")]
            tri = [(buf["tri"], 0)]
            rt, rp, _ = self._rt["orb"]
            draw(rt, (w, h), self._pipeline("orb", "orb.vert", "scene_orb.frag", rp, binds, grid=grid), tri, 3 if orb is not None else 0)
            binds = binds + [tex(5, "scol"), tex(6, "pre")]
            end = self.renderTarget()
            if (w, h) == (W, H):
                draw(end, (W, H), self._pipeline("comp1", "orb.vert", "scene_comp.frag", end.renderPassDescriptor(), binds,
                     grid=grid), tri, 3)
                return
            rt, rp, _ = self._rt["comp"]
            draw(rt, (w, h), self._pipeline("comp", "orb.vert", "scene_comp.frag", rp, binds, grid=grid), tri, 3)
            draw(end, (W, H), self._pipeline("up", "orb.vert", "scene_up.frag", end.renderPassDescriptor(),
                 [B.uniformBuffer(0, FRAG, buf["u_up"]), tex(1, "mid", True)]), tri, 3)

        def _grid(self, u, vol):
            """Gitter einmal je Orbital auf die Karte: genaue Werte und halb genaue, gefilterte Kopie (Suche) -> Schlüssel."""
            k = id(vol)                                           # das Gitter bleibt gehalten, die Kennung also eindeutig
            if k in self._grids:
                self._grids[k] = self._grids.pop(k)
                return k
            n0, n1, n2 = vol.data.shape
            tex = []
            for f in (F.R32F, F.R16F):
                t = self._rhi.newTexture(f, n2, n1, n0, 1, QRhiTexture.Flag.ThreeDimensional)
                if not t.create():
                    raise RuntimeError("texture grid")
                tex.append(t)
            while len(self._grids) >= GRIDS:
                old = next(iter(self._grids))
                GPU.discard(*self._grids.pop(old)[1:])
                self._drop_srb(keep=lambda q: q[1] != old)
            self._grids[k] = (vol, *tex)
            for t, d in zip(tex, (vol.data, vol.data.astype(np.float16))):
                for i in range(n0):
                    u.uploadTexture(t, QRhiTextureUploadEntry(i, 0, QRhiTextureSubresourceUploadDescription(
                        np.ascontiguousarray(d[i]).tobytes())))
            return k

        def run(self, sc, W, H, scale, screen=None):
            w, h = max(2, round(W * scale)), max(2, round(H * scale))
            self.err, self.job = None, (sc, w, h, 2 if w * h <= SS_PX else 1, screen)
            if screen is not None:
                W, H = w, h                                       # vergrößert erst das Malen
            try:
                self.setFixedColorBufferSize(W, H)
                img = self.grabFramebuffer()
            finally:
                self.job = None
            if self.err is not None:
                raise self.err
            if img.isNull() or (img.width(), img.height()) != (W, H):
                raise RuntimeError("no QRhi image (grabFramebuffer)")
            if img.format() not in (QImage.Format.Format_RGBA8888, QImage.Format.Format_RGBA8888_Premultiplied,
                                    QImage.Format.Format_RGBX8888):
                img = img.convertToFormat(QImage.Format.Format_RGBA8888)
            self._img = img                                       # Speicher der Ansicht unten
            if screen == "light":
                return QImage(img.constBits(), W, H, img.bytesPerLine(), QImage.Format.Format_RGB32)
            return np.frombuffer(img.constBits(), np.uint8).reshape(H, img.bytesPerLine() // 4, 4)[:, :W]

    _CLS.append(GpuScene)
    return GpuScene
