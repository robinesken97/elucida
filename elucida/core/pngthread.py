"""PNG in einem Thread packen, während die übrigen Formate derselben Abbildung entstehen. matplotlib zeichnet und packt sonst
nacheinander; das Packen (bei 600 dpi 0,5-1 s je Bild) gibt Pythons Sperre frei. Gezeichnet wird weiter im Hauptthread. Bytes der
Datei wie bei `savefig`."""
import contextlib
from concurrent.futures import ThreadPoolExecutor


class _Sink:
    """Nimmt die fertigen Bildpunkte aus `savefig(format="rgba")` (Höhe, Breite, 4) an."""
    pixels = None

    def seek(self, *_):
        return 0

    def write(self, data):
        import numpy as np
        self.pixels = np.array(data)                          # der Puffer gehört dem Renderer
        return self.pixels.nbytes


@contextlib.contextmanager
def packing():
    """-> save(fig, Pfad, pil_kwargs=None, **wie savefig); am Ende des Blocks sind alle Dateien geschrieben."""
    import matplotlib.image
    jobs = []
    with ThreadPoolExecutor(2) as pool:
        def save(fig, path, pil_kwargs=None, **kw):
            sink = _Sink()
            fig.savefig(sink, format="rgba", **kw)
            jobs.append(pool.submit(matplotlib.image.imsave, path, memoryview(sink.pixels), format="png", origin="upper",
                                    dpi=kw["dpi"], pil_kwargs=pil_kwargs))
        yield save
        for j in jobs:
            j.result()
