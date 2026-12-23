"""tools/check_update.py - Update der gebauten App von außen prüfen (Build auf GitHub, je System).

    python tools/check_update.py Elucida-windows-x64.zip

Legt die App aus dem Paket in einen Ordner mit Leerzeichen und Umlaut und lässt sie sich zweimal selbst aktualisieren:
1. mit demselben Paket: neue App an der alten Stelle und gestartet, alte nach einer Minute entfernt, keine Reste;
2. mit einem Paket, dessen App sich sofort beendet: die alte ist wieder da und läuft.
Startet und beendet Elucida und schreibt in dessen Datenordner: nur auf Build-Rechnern (Umgebungsvariable CI)."""
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIN, MAC = sys.platform == "win32", sys.platform == "darwin"
VERSION = re.search(r'^APP_VERSION = "([^"]+)"', (ROOT / "elucida" / "__init__.py").read_text(encoding="utf-8"), re.M).group(1)
BAD = "99.0.0"


def data_dir():
    if WIN:
        return Path(os.environ["LOCALAPPDATA"]) / "Elucida"
    if MAC:
        return Path.home() / "Library" / "Application Support" / "Elucida"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "Elucida"


def running():
    """Prozesse der App: Kommandozeilen"""
    if WIN:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq Elucida.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
        return [x for x in out.splitlines() if x.startswith('"Elucida.exe"')]
    out = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True).stdout
    if MAC:                                                   # ohne Pfadvergleich: Umlaute stehen in ps anders
        return [x for x in out.splitlines() if x.rstrip().endswith("Elucida.app/Contents/MacOS/Elucida") and "/usr/bin/open" not in x]
    return [x for x in out.splitlines() if "/Elucida" in x and str(PLACE) in x and "check_update" not in x and "swap.sh" not in x]


def kill():
    if WIN:
        subprocess.run(["taskkill", "/F", "/T", "/IM", "Elucida.exe"], capture_output=True)
    else:
        subprocess.run(["pkill", "-9", "-f", "Elucida.app/Contents/MacOS/Elucida" if MAC else str(PLACE)], capture_output=True)
    time.sleep(3)


def until(what, test, limit):
    t0 = time.monotonic()
    while not test():
        if time.monotonic() - t0 > limit:
            print("LOG:", LOG.read_text(encoding="utf-8", errors="replace") if LOG.exists() else "(none)")
            print("PLACE:", sorted(p.name for p in PLACE.iterdir()), "RUNNING:", running())
            kill()
            sys.exit(f"FAILED: {what} (after {limit} s)")
        time.sleep(0.5)
    print(f"  {what}: OK ({time.monotonic() - t0:.0f} s)", flush=True)


def broken(package):
    """Kleines Paket gleichen Aufbaus und Namens, dessen App sich sofort beendet."""
    d = Path(tempfile.mkdtemp()) / "x"
    out = d.parent / package.name
    script = "#!/bin/sh\nexit 0\n"
    if WIN:
        with zipfile.ZipFile(out, "w") as z:
            z.write(Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe", "Elucida/Elucida.exe")
            z.writestr("Elucida/_internal/x.txt", "x")
        return out
    exe = {".AppImage": out, ".gz": d / "Elucida" / "Elucida", ".zip": d / "Elucida.app" / "Contents" / "MacOS" / "Elucida"}[package.suffix]
    exe.parent.mkdir(parents=True, exist_ok=True)
    exe.write_text(script)
    exe.chmod(0o755)
    if package.suffix == ".gz":
        (d / "Elucida" / "_internal").mkdir()
        with tarfile.open(out, "w:gz") as t:
            t.add(d / "Elucida", "Elucida")
    elif MAC:
        subprocess.run(["ditto", "-c", "-k", "--keepParent", str(d / "Elucida.app"), str(out)], check=True)
    return out


def marker(app):
    return app / ("Contents/Resources" if MAC else "_internal") / "check_update.txt"


def main():
    package = Path(sys.argv[1]).resolve()
    if not os.environ.get("CI"):
        sys.exit("only on build machines (CI)")
    global PLACE, LOG
    PLACE = Path(tempfile.mkdtemp()).resolve() / "Prüf Ordner"
    PLACE.mkdir()
    LOG = data_dir() / "update.log"
    image = package.suffix == ".AppImage"
    if image:
        app = exe = PLACE / package.name
        shutil.copy2(package, app)
        app.chmod(app.stat().st_mode | stat.S_IXUSR)
    elif WIN:
        zipfile.ZipFile(package).extractall(PLACE)
        app = PLACE / "Elucida"
        exe = app / "Elucida.exe"
    elif MAC:
        subprocess.run(["ditto", "-x", "-k", str(package), str(PLACE)], check=True)
        app = PLACE / "Elucida.app"
        exe = app / "Contents" / "MacOS" / "Elucida"
    else:
        tarfile.open(package).extractall(PLACE, filter="data")
        app = PLACE / "Elucida"
        exe = app / "Elucida"
    pending = data_dir() / "update_pending.json"
    is_old = lambda a: a.stat().st_mtime < 1e9 if image else marker(a).exists()        # noqa: E731
    for pkg, version, line in ((package, VERSION, "updated"), (broken(package), BAD, "failed: ")):
        print(f"{package.name}: update to {'itself' if version == VERSION else 'an app that ends at once'}", flush=True)
        LOG.unlink(missing_ok=True)
        os.utime(app, (9e8, 9e8)) if image else marker(app).write_text("old")
        p = subprocess.Popen([str(exe), "--selftest-update", str(pkg), version])
        until("app ends itself", lambda: p.poll() is not None, 420)
        until("helper reports", lambda: LOG.exists() and line in LOG.read_text(encoding="utf-8", errors="replace"), 300)
        until("app has reported back", lambda: not pending.exists(), 120)
        until("app is running", running, 30)
        until("no leftovers", lambda: not list(PLACE.glob("Elucida-update-*")), 60)
        if version != BAD:                                    # neue App eine Minute gelaufen: alte Version entfernt
            until("old version removed", lambda: not list(PLACE.glob("*-backup-*")) and not list(PLACE.glob("Elucida-update-*")), 240)
            until("app is still running", running, 5)
        backups = sorted(x.name for x in PLACE.glob("*-backup-*"))
        ok = app.exists() and not backups and is_old(app) == (version == BAD)
        print("  ", backups, LOG.read_text(encoding="utf-8", errors="replace").strip().replace("\n", " | "), flush=True)
        kill()
        if not ok:
            sys.exit(f"FAILED: wrong app in place: {sorted(x.name for x in PLACE.iterdir())}")
    shutil.rmtree(PLACE.parent, ignore_errors=True)
    print("Update of the built app and way back: OK")


if __name__ == "__main__":
    main()