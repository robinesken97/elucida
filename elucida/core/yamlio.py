"""Zustand als YAML schreiben: die eine Stelle für alle Dateien des Programms. numpy-Zahlen und -Felder (aus Ansichten und
Rechnungen) werden dabei zu gewöhnlichen Zahlen und Listen; `yaml.safe_dump` bricht an ihnen ab, und eine einzige davon im
Zustand verhinderte jedes weitere Speichern der Verbindung (2.0.1, Zoom im EPR-Tab)."""
import numpy as np
import yaml


class _Dumper(getattr(yaml, "CSafeDumper", yaml.SafeDumper)):
    """Wie SafeDumper (gleiche Ausgabe; mit libyaml viermal so schnell), kennt zusätzlich numpy."""


_Dumper.add_multi_representer(np.floating, lambda d, v: d.represent_float(float(v)))
_Dumper.add_multi_representer(np.integer, lambda d, v: d.represent_int(int(v)))
_Dumper.add_multi_representer(np.bool_, lambda d, v: d.represent_bool(bool(v)))
_Dumper.add_multi_representer(np.str_, lambda d, v: d.represent_str(str(v)))
_Dumper.add_multi_representer(np.ndarray, lambda d, v: d.represent_data(v.tolist()))


def dump(data, **kw):
    """Wie `yaml.safe_dump(data, **kw)` -> Text."""
    return yaml.dump(data, Dumper=_Dumper, **kw)