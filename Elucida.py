"""Startdatei: python Elucida.py [VERBINDUNGSORDNER [--tab KEY] | PROJEKTORDNER | MESSDATEI]
[--selftest ORDNER [--selftest-group NAME[,NAME…]]] (auch Einstieg für PyInstaller, siehe tools/build.py)."""
import sys

if getattr(sys, "frozen", False):        # gebaute App: Schrift-Cache behalten statt bei jedem Start neu (vor matplotlib)
    from elucida import mplcache
    mplcache.use()

from elucida.app.main_window import main  # noqa: E402

if __name__ == "__main__":
    main()
