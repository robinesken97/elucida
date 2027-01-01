"""Gesetzte Formeln zwischen den Bildern behalten. matplotlib merkt sich geparsten Mathtext nur je Renderer und höchstens 50
Stück; jede Vorschau, jeder Export und jedes Messen bekam einen neuen Renderer und setzte dieselben Achsentitel und Labels
neu (rund 40 % eines Neuzeichnens). Der Schlüssel enthält alles, wovon das Ergebnis abhängt: Text, Auflösung, Schrift,
Glättung, Ausgabe und die Schriftvorgaben (rcParams) samt Zahl der bekannten Schriften."""
import functools

MATH = ("fontset", "default", "fallback", "rm", "it", "bf", "bfit", "sf", "tt", "cal")
FONT = ("family", "style", "variant", "weight", "stretch", "size", "serif", "sans-serif", "cursive", "fantasy", "monospace")


def install():
    """Einmal je Programm; ohne die erwarteten Innereien (andere matplotlib-Version) bleibt alles beim Alten."""
    import matplotlib
    from matplotlib import font_manager
    from matplotlib.mathtext import MathTextParser as Parser
    raw = getattr(Parser.__dict__.get("_parse_cached"), "__wrapped__", None)
    if raw is None:                                          # schon eingesetzt oder anders gebaut
        return
    rc, own = matplotlib.rcParams, {}

    @functools.lru_cache(1000)
    def parsed(output, s, dpi, prop, rest, settings):
        return raw(own.setdefault(output, Parser({"raster": "agg", "vector": "path"}[output])), s, dpi, prop, *rest)

    def _parse_cached(self, s, dpi, prop, *rest):
        settings = [rc["mathtext." + k] for k in MATH] + [rc["font." + k] for k in FONT] + [len(font_manager.fontManager.ttflist)]
        return parsed(self._output_type, s, dpi, prop, rest, tuple(tuple(v) if isinstance(v, list) else v for v in settings))
    Parser._parse_cached = _parse_cached
    _any_size(font_manager.FontManager)


def _any_size(manager):
    """Die Suche nach der Schriftdatei hängt bei skalierbaren Schriften nicht von der Größe ab, matplotlib sucht sie aber je Größe
    neu (alle Schriften des Rechners, ~3 ms); jede neue Bildgröße hat neue Schriftgrößen."""
    from matplotlib.font_manager import FontProperties
    find = manager.__dict__.get("_findfont_cached")
    if not hasattr(find, "__wrapped__"):
        return
    scalable, size = {}, 5                                                 # Platz von „font.size“ in rc_params (`FontManager.findfont`)

    def _findfont_cached(self, prop, fontext, directory, fallback, rebuild, rc_params):
        known = id(self), len(self.ttflist)
        if known not in scalable:
            scalable[known] = all(f.size == "scalable" for f in self.ttflist)
        if fontext != "afm" and scalable[known] and isinstance(prop, FontProperties) and len(rc_params) == 11:
            prop = prop.copy()
            prop.set_size(10.0)
            rc_params = rc_params[:size] + (10.0,) + rc_params[size + 1:]
        return find(self, prop, fontext, directory, fallback, rebuild, rc_params)
    _findfont_cached.cache_clear, _findfont_cached.cache_info = find.cache_clear, find.cache_info
    manager._findfont_cached = _findfont_cached
