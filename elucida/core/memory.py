"""Wie viel Arbeitsspeicher der Rechner noch frei hat, für Arbeit, die auch ausbleiben darf (`app/warm.py`)."""
import os
import sys

ROOM = 4.0                      # GB, die frei bleiben sollen, bevor etwas auf Vorrat entsteht


def free_gb():
    """Freier Speicher in GB (Windows: der kleinere Wert aus RAM und reservierbarem Speicher), None: nicht zu ermitteln.
    macOS meldet freien Speicher nicht brauchbar (fast alles ist Zwischenspeicher): dort ein Drittel des eingebauten."""
    try:
        if sys.platform == "win32":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                    [(k, ctypes.c_ulonglong) for k in ("ram", "ram_free", "page", "page_free", "virt", "virt_free", "ext")]
            s = Status(length=ctypes.sizeof(Status))
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
                return None
            return min(s.ram_free, s.page_free) / 2 ** 30
        if sys.platform.startswith("linux"):
            with open("/proc/meminfo", encoding="ascii") as f:
                kb = next(int(x.split()[1]) for x in f if x.startswith("MemAvailable:"))
            return kb / 2 ** 20
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / 2 ** 30 / 3
    except Exception:                                           # noqa: BLE001 – nur ein Hinweis
        return None


def roomy():
    free = free_gb()
    return free is None or free >= ROOM
