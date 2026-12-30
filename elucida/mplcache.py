"""elucida/mplcache.py - Schrift-Cache von matplotlib dauerhaft ablegen (gebaute App).

PyInstaller (`pyi_rth_mplconfig`) setzt MPLCONFIGDIR auf einen neuen Temp-Ordner und löscht ihn beim Beenden: der Cache
entstand bei jedem Start neu, auf dem Mac über `system_profiler` (Sekunden bis Dutzende Sekunden). `use()` gehört vor den
ersten matplotlib-Import (`Elucida.py`). Nur Standardbibliothek, nie ein Grund, nicht zu starten."""
from __future__ import annotations

import hashlib
import os
import shutil
import sys
from pathlib import Path

from elucida import APP_VERSION


def cache_root(platform=sys.platform, env=os.environ, home=None) -> Path:
    """Eigener Cache-Ordner, nicht der Datenordner der App (dessen Anlegen übernimmt beim ersten Mal alte Daten)."""
    home = Path(home) if home else Path.home()
    if platform.startswith("win"):
        return Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local") / "ElucidaCache" / "mpl"
    if platform == "darwin":
        return home / "Library" / "Caches" / "Elucida" / "mpl"
    return Path(env.get("XDG_CACHE_HOME") or home / ".cache") / "Elucida" / "mpl"


def font_dirs(platform=sys.platform, env=os.environ, home=None) -> list:
    home = Path(home) if home else Path.home()
    if platform.startswith("win"):
        local = Path(env.get("LOCALAPPDATA") or home / "AppData" / "Local")
        return [Path(env.get("WINDIR") or "C:/Windows") / "Fonts", local / "Microsoft" / "Windows" / "Fonts"]
    if platform == "darwin":
        return [Path("/System/Library/Fonts"), Path("/Library/Fonts"), home / "Library" / "Fonts"]
    return [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"), home / ".fonts", home / ".local" / "share" / "fonts"]


def key(dirs) -> str:
    """Version und Änderungszeit der Schriftordner: nach einem Update oder einer neuen Schrift entsteht der Cache neu."""
    h = hashlib.sha1()
    for d in dirs:
        try:
            h.update(f"{d}|{os.stat(d).st_mtime_ns}\n".encode("utf-8", "surrogateescape"))
        except OSError:
            continue
    return f"{APP_VERSION}-{h.hexdigest()[:12]}"


def use(root=None, dirs=None, env=os.environ):
    """MPLCONFIGDIR auf den dauerhaften Ordner setzen, ältere Stände entfernen -> Ordner oder None (dann bleibt es
    beim Temp-Ordner)."""
    try:
        root = Path(root) if root else cache_root()
        d = root / key(font_dirs() if dirs is None else dirs)
        d.mkdir(parents=True, exist_ok=True)
        if not os.access(d, os.W_OK):
            return None
        for old in root.iterdir():
            if old.is_dir() and old != d:
                shutil.rmtree(old, ignore_errors=True)
    except (OSError, RuntimeError):                      # kein Heimatordner, voller Datenträger …
        return None
    env["MPLCONFIGDIR"] = str(d)
    return d
