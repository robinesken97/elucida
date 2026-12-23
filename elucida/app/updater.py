"""elucida/app/updater.py - Neue Version laden, prüfen, neben der App entpacken und nach dem Beenden austauschen (ohne Oberfläche).

Ablauf: `find_target` (was wird ersetzt, darf es ersetzt werden?) -> `pick_asset` (Paket des neuesten Release) -> `download` (nur https,
nur das eigene Repo, SHA-256 gegen `digest` der GitHub-API) -> `unpack` (neuer Ordner neben der App) -> `start_helper` -> App beenden.
Der Helfer (PowerShell bzw. sh) liegt außerhalb der App, wartet auf ihr Ende, benennt sie um (Sicherung), setzt die neue an die Stelle und
startet sie. Meldet sich die neue Version nicht (`confirm_started` löscht die Merkdatei) und läuft sie nicht mehr, tauscht er zurück.
Projekte und Einstellungen liegen nie in diesen Ordnern; stehen fremde Dateien im Programmordner, wird nicht ausgetauscht.
Jede Ablehnung ist ein `Refused` mit Schlüssel (Text „updr_<Schlüssel>“ in i18n): dann bleibt es beim Link zur Release-Seite."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

from elucida.app import update as UPD

APP = "Elucida"
STAGE_PREFIX = "Elucida-update-"
STAGE_MARK = ".elucida-update"                                   # nur Ordner mit dieser Datei räumt `clean_stages` weg
CHUNK = 1 << 18
MAX_SIZE = 3 << 30                                               # Paket
MAX_UNPACKED = 12 << 30


class Refused(Exception):
    """Kein Update auf diesem Weg; `key` nennt den Grund."""

    def __init__(self, key, **kw):
        super().__init__(key)
        self.key, self.kw = key, kw


class Cancelled(Exception):
    pass


# ---------------------------------------------------------------------------- Paket wählen
def check_url(url):
    """Nur Release-Dateien des eigenen Repos über https."""
    u = urllib.parse.urlsplit(str(url or ""))
    path = urllib.parse.unquote(u.path)
    if u.scheme != "https" or u.netloc.lower() != "github.com" or ".." in path.split("/") or "\\" in path \
            or not path.lower().startswith(f"/{UPD.REPO.lower()}/releases/download/"):
        raise Refused("url")
    return url


def pick_asset(assets, kind, label=None):
    """Paket für dieses System aus `assets` der GitHub-API -> dict(name, url, size, sha256). Ohne gültige Prüfsumme: `Refused`."""
    end = {"windows": ".zip", "macos": ".zip", "folder": ".tar.gz", "appimage": ".AppImage"}[kind]
    name = f"{APP}-{label or UPD.platform_label()}{end}"
    a = next((x for x in assets or [] if x.get("name") == name), None)
    if a is None:
        raise Refused("no_asset")
    m = re.fullmatch(r"sha256:([0-9a-fA-F]{64})", str(a.get("digest") or ""))
    if not m:
        raise Refused("no_digest")
    size = a.get("size")
    if not isinstance(size, int) or not 0 < size <= MAX_SIZE:
        raise Refused("size")
    return {"name": name, "url": check_url(a.get("browser_download_url")), "size": size, "sha256": m[1].lower()}


# ---------------------------------------------------------------------------- Laden
class _Redirects(urllib.request.HTTPRedirectHandler):
    """GitHub leitet auf seinen Dateispeicher um: nur https. Was ankommt, entscheidet die Prüfsumme."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise Refused("url")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener():
    return urllib.request.build_opener(_Redirects, urllib.request.HTTPSHandler(context=UPD.ssl_context()))


def download(asset, folder, version, progress=None, cancelled=None, check=check_url, opener=None):
    """Paket in `folder` laden -> Pfad. progress(geladen, gesamt); cancelled() -> True bricht ab. Unvollständig oder falsche Prüfsumme:
    die Datei wird gelöscht. check/opener ersetzt nur der Selbsttest (Testserver ohne https)."""
    check(asset["url"])
    dest = Path(folder) / Path(asset["name"]).name
    part, h, n = dest.with_name(dest.name + ".part"), hashlib.sha256(), 0
    req = urllib.request.Request(asset["url"], headers={"User-Agent": f"{APP}/{version}", "Accept": "application/octet-stream"})
    try:
        with (opener or _opener()).open(req, timeout=30) as r, open(part, "wb") as f:
            while True:
                if cancelled and cancelled():
                    raise Cancelled
                data = r.read(CHUNK)
                if not data:
                    break
                n += len(data)
                if n > asset["size"]:
                    raise Refused("checksum")
                h.update(data)
                f.write(data)
                if progress:
                    progress(n, asset["size"])
        if n != asset["size"] or h.hexdigest() != asset["sha256"]:
            raise Refused("checksum")
        os.replace(part, dest)
    except BaseException:
        part.unlink(missing_ok=True)
        raise
    return dest


# ---------------------------------------------------------------------------- Entpacken
def _inside(name):
    """Eintragsname eines Archivs -> Teile; `Refused`, wenn er aus dem Zielordner führen könnte."""
    p = PurePosixPath(name)
    if not name or "\\" in name or "\0" in name or ":" in name or p.is_absolute() or ".." in p.parts:
        raise Refused("archive")
    return p.parts


def _link_inside(name, target):
    """Zeigt der Verweis `name` -> `target` in den Zielordner?"""
    t = PurePosixPath(target)
    if not target or "\\" in target or t.is_absolute():
        raise Refused("archive")
    depth = len(_inside(name)) - 1
    for part in t.parts:
        depth += -1 if part == ".." else 1
        if depth < 1:                                            # auch nicht neben den obersten Ordner
            raise Refused("archive")


def unpack(archive, folder, kind, run=subprocess.run):
    """Archiv in `folder` (neu, leer) entpacken -> Pfad der neuen App. Alle Namen und Verweise werden vorher geprüft."""
    archive, folder = Path(archive), Path(folder)
    if kind == "appimage":
        new = folder / archive.name
        if new != archive:
            os.replace(archive, new)
        new.chmod(new.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return new
    top = f"{APP}.app" if kind == "macos" else APP
    if kind == "folder":
        with tarfile.open(archive, "r:gz") as t:
            total = 0
            for m in t:
                parts, total = _inside(m.name), total + m.size
                if parts[:1] != (top,) or total > MAX_UNPACKED or not (m.isfile() or m.isdir() or m.issym()):
                    raise Refused("archive")
                if m.issym():
                    _link_inside(m.name, m.linkname)
        with tarfile.open(archive, "r:gz") as t:
            t.extractall(folder, filter="data")                  # prüft noch einmal, behält die Ausführrechte
    else:
        with zipfile.ZipFile(archive) as z:
            total = 0
            for i in z.infolist():
                name = i.filename.replace("\\", "/") if kind == "windows" else i.filename   # ältere Compress-Archive: „\“
                parts, total = _inside(name.rstrip("/")), total + i.file_size
                link = stat.S_ISLNK(i.external_attr >> 16)
                if parts[:1] not in ((top,), ("__MACOSX",) if kind == "macos" else (top,)) or total > MAX_UNPACKED or link and kind != "macos":
                    raise Refused("archive")
                if link:
                    if i.file_size > 4096:
                        raise Refused("archive")
                    _link_inside(name, z.read(i).decode("utf-8"))
            if kind == "windows":
                z.extractall(folder)
        if kind == "macos":                                      # Rechte, Verweise, Signatur
            run(["/usr/bin/ditto", "-x", "-k", str(archive), str(folder)], check=True)
    new = folder / top
    if not (new / exe_inside(kind)).is_file():
        raise Refused("archive")
    return new


# ---------------------------------------------------------------------------- Was wird ersetzt?
def exe_inside(kind):
    """Startdatei innerhalb der App (AppImage: die Datei selbst)."""
    return {"windows": f"{APP}.exe", "macos": f"Contents/MacOS/{APP}", "folder": APP, "appimage": ""}[kind]


def find_target(frozen=None, exe=None, platform=None, env=None):
    """Ort und Art der laufenden App -> dict(kind, path); `Refused` mit Grund, wenn sie sich nicht selbst ersetzen kann. Die Argumente
    setzt nur der Selbsttest."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    exe, platform, env = Path(exe or sys.executable), platform or sys.platform, os.environ if env is None else env
    if not frozen:
        raise Refused("source")
    if platform == "darwin":
        path, kind = next((p for p in exe.parents if p.suffix == ".app"), None), "macos"
        if path is None:
            raise Refused("place")
        if "/AppTranslocation/" in path.as_posix():
            raise Refused("translocated")
    elif platform.startswith("win"):
        path, kind = exe.parent, "windows"
    elif env.get("APPIMAGE"):
        path, kind = Path(env["APPIMAGE"]), "appimage"
    else:
        path, kind = exe.parent, "folder"
    if not path.exists() or path.is_symlink():
        raise Refused("place")
    if kind in ("windows", "folder"):
        if not (path / "_internal").is_dir() or not (path / exe_inside(kind)).is_file():
            raise Refused("place")
        if {p.name for p in path.iterdir()} - {"_internal", exe_inside(kind)}:
            raise Refused("foreign", path=str(path))             # eigene Dateien des Nutzers wanderten sonst in die Sicherung
    try:                                                         # Schreibprobe: `os.access` stimmt unter Windows nicht
        fd, probe = tempfile.mkstemp(prefix=STAGE_PREFIX, dir=path.parent)
        os.close(fd)
        os.unlink(probe)
        if kind != "appimage":
            fd, probe = tempfile.mkstemp(prefix=STAGE_PREFIX, dir=path)
            os.close(fd)
            os.unlink(probe)
    except OSError:
        raise Refused("rights", path=str(path.parent)) from None
    return {"kind": kind, "path": path}


def new_stage(target):
    """Neuer leerer Ordner neben der App (gleiches Laufwerk: der Austausch ist nur ein Umbenennen)."""
    d = Path(tempfile.mkdtemp(prefix=STAGE_PREFIX, dir=target["path"].parent))
    (d / STAGE_MARK).write_text("", encoding="utf-8")
    return d


def drop_stage(d):
    d = Path(d)
    if d.name.startswith(STAGE_PREFIX) and (d / STAGE_MARK).is_file() and not d.is_symlink():
        shutil.rmtree(d, ignore_errors=True)


def clean_stages(target, older=86400.0):
    """Reste abgebrochener Updates (älter als ein Tag) neben der App; nur eigene Ordner."""
    for d in target["path"].parent.glob(STAGE_PREFIX + "*"):
        if d.is_dir() and time.time() - d.stat().st_mtime > older:
            drop_stage(d)


def free_space(target, asset):
    """Platz für Paket und entpackte App (gut das Dreifache des Pakets)."""
    if shutil.disk_usage(target["path"].parent).free < 4 * asset["size"]:
        raise Refused("space")


def backup_path(target, version):
    p = target["path"]
    base = p.parent / f"{p.stem}-backup-{re.sub(r'[^0-9A-Za-z.]', '', version)}{p.suffix}"
    for k in range(1, 1000):
        q = base if k == 1 else base.with_name(f"{base.stem}-{k}{base.suffix}")
        if not q.exists():
            return q
    raise Refused("place")


def note_backup(data_dir, backup):
    """Die neue Version läuft: alte Version zum Entfernen vormerken (übersteht ein frühes Beenden)."""
    (Path(data_dir) / "update_backup.json").write_text(json.dumps({"backup": str(backup)}), encoding="utf-8")


def drop_backup(target, data_dir):
    """Vorgemerkte alte Version löschen -> gelöscht? Nur die eigene Sicherung direkt neben der App und nur, wenn sie nichts Fremdes
    enthält; sonst bleibt sie liegen. Erst umbenannt, dann gelöscht: bricht es ab, räumt `clean_stages` den Rest weg."""
    note = Path(data_dir) / "update_backup.json"
    try:
        b = Path(json.loads(note.read_text(encoding="utf-8"))["backup"])
    except (OSError, ValueError, KeyError, TypeError):
        return False
    app, kind = target["path"], target["kind"]
    if b.parent != app.parent or b == app or b.is_symlink() or not b.exists() \
            or not re.fullmatch(re.escape(app.stem) + r"-backup-[0-9A-Za-z.]*(-\d+)?" + re.escape(app.suffix), b.name):
        note.unlink(missing_ok=True)
        return False
    own = {"windows": {"_internal", exe_inside(kind)}, "folder": {"_internal", exe_inside(kind)}, "macos": {"Contents"}}.get(kind)
    if (b.is_file() if own is None else b.is_dir() and {p.name for p in b.iterdir()} <= own):
        d = new_stage(target)
        try:
            b.rename(d / b.name)
        except OSError:                                          # noch gesperrt: beim nächsten Start wieder
            drop_stage(d)
            return False
        drop_stage(d)
        note.unlink(missing_ok=True)
        return True
    note.unlink(missing_ok=True)
    return False


# ---------------------------------------------------------------------------- Merkdatei: hat sich die neue Version gemeldet?
def pending_file(data_dir):
    return Path(data_dir) / "update_pending.json"


def confirm_started(data_dir, version):
    """Beim Start der App: Merkdatei löschen (der Helfer wartet darauf). -> None ohne Update, sonst dict(ok, version, backup): ok, wenn
    die laufende Version die neue ist, sonst wurde zurückgetauscht."""
    p = pending_file(data_dir)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    p.unlink(missing_ok=True)
    return {"ok": d.get("version") == version, "version": str(d.get("version") or ""), "backup": str(d.get("backup") or "")}


# ---------------------------------------------------------------------------- Helfer
HELPER_PS1 = r"""# Elucida: Austausch nach dem Beenden. Alle Angaben kommen aus Umgebungsvariablen (Pfade mit Leerzeichen und Umlauten).
$ErrorActionPreference = 'Stop'
$target = $env:ELU_TARGET; $new = $env:ELU_NEW; $backup = $env:ELU_BACKUP; $stage = $env:ELU_STAGE
$pending = $env:ELU_PENDING; $exe = $env:ELU_EXE; $wait = [int]$env:ELU_WAIT
function Write-Step($t) { try { [IO.File]::AppendAllText($env:ELU_LOG, (Get-Date -Format s) + ' ' + $t + "`r`n") } catch { } }
function Move-Folder($a, $b) {
    for ($i = 0; ; $i++) {
        try { [IO.Directory]::Move($a, $b); return } catch { if ($i -ge 40) { throw } ; Start-Sleep -Milliseconds 500 }
    }
}
function Start-App { Start-Process -FilePath (Join-Path $target $exe) -WorkingDirectory $target -PassThru }
$old = Get-Process -Id ([int]$env:ELU_PID) -ErrorAction SilentlyContinue
[IO.File]::WriteAllText($env:ELU_READY, 'ready')
if ($old -and -not $old.WaitForExit($wait * 1000)) { Write-Step 'app still running, nothing changed'; [IO.File]::Delete($pending); exit 2 }
if (Test-Path -LiteralPath $env:ELU_CANCEL) { Write-Step 'cancelled'; [IO.File]::Delete($pending); exit 3 }
$swapped = $false
try {
    Move-Folder $target $backup
    try { Move-Folder $new $target } catch { Move-Folder $backup $target; throw }
    $swapped = $true
    $p = Start-App
    $ok = $false
    for ($i = 0; $i -lt $wait * 2; $i++) {
        if (-not (Test-Path -LiteralPath $pending)) { $ok = $true; break }
        if ($p.HasExited) { Start-Sleep -Milliseconds 1000; $ok = -not (Test-Path -LiteralPath $pending); break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ok -and $p.HasExited) { throw 'new version ended without starting' }
    Write-Step 'updated'
} catch {
    Write-Step ('failed: ' + $_)
    if ($swapped) {
        try { Move-Folder $target (Join-Path $stage 'failed'); Move-Folder $backup $target } catch { Write-Step ('restore failed: ' + $_) }
    }
    if (Test-Path -LiteralPath (Join-Path $target $exe)) { Start-App | Out-Null }
}
if ((Split-Path $stage -Leaf).StartsWith('Elucida-update-') -and (Test-Path -LiteralPath (Join-Path $stage '.elucida-update'))) {
    try { Remove-Item -LiteralPath $stage -Recurse -Force -Confirm:$false } catch { Write-Step ('stage left: ' + $_) }
}
"""

HELPER_SH = r"""#!/bin/sh
# Elucida: Austausch nach dem Beenden. Alle Angaben kommen aus Umgebungsvariablen.
step() { printf '%s %s\n' "$(date +%Y-%m-%dT%H:%M:%S)" "$1" >> "$ELU_LOG" 2>/dev/null; }
main="$ELU_TARGET${ELU_EXE:+/$ELU_EXE}"
app_pid=""
start_app() {
    # macOS: "open -W" laeuft so lange wie die App. Nie den Pfad in "ps" suchen: Umlaute stehen dort anders (zerlegt oder maskiert).
    if [ "$ELU_KIND" = macos ]; then /usr/bin/open -n -W "$ELU_TARGET" >/dev/null 2>&1 & app_pid=$!
    else ( cd / && exec "$main" ) >/dev/null 2>&1 & app_pid=$!; fi
}
alive() { kill -0 "$app_pid" 2>/dev/null; }
printf ready > "$ELU_READY"
i=0
while kill -0 "$ELU_PID" 2>/dev/null; do
    i=$((i + 1))
    if [ "$i" -gt "$((ELU_WAIT * 2))" ]; then step 'app still running, nothing changed'; rm -f "$ELU_PENDING"; exit 2; fi
    sleep 0.5
done
if [ -e "$ELU_CANCEL" ]; then step cancelled; rm -f "$ELU_PENDING"; exit 3; fi
if mv "$ELU_TARGET" "$ELU_BACKUP"; then
    if mv "$ELU_NEW" "$ELU_TARGET"; then
        start_app
        ok=0; i=0
        while [ "$i" -lt "$((ELU_WAIT * 2))" ]; do
            if [ ! -e "$ELU_PENDING" ]; then ok=1; break; fi
            if [ "$i" -gt 20 ] && ! alive; then break; fi
            i=$((i + 1)); sleep 0.5
        done
        if [ "$ok" = 1 ] || alive; then step updated
        else
            step 'failed: new version ended without starting'
            mv "$ELU_TARGET" "$ELU_STAGE/failed" && mv "$ELU_BACKUP" "$ELU_TARGET" || step 'restore failed'
            start_app
        fi
    else step 'failed: new version not moved'; mv "$ELU_BACKUP" "$ELU_TARGET"; start_app; fi
else step 'failed: old version not moved'; start_app; fi
case "$(basename "$ELU_STAGE")" in Elucida-update-*) [ -e "$ELU_STAGE/.elucida-update" ] && rm -rf "$ELU_STAGE";; esac
"""


def clean_env(env, app_path):
    """Umgebung für Helfer und neue App: ohne die Angaben des laufenden PyInstaller-Programms und ohne Qt-Pfade in den alten Ordner;
    sonst hielte sich die neue Version für einen Unterprozess der alten."""
    out, old = {}, os.path.normcase(str(app_path))
    for k, v in env.items():
        if k.upper().startswith(("_PYI_", "_MEIPASS", "ELU_")) or k in ("QT_SCALE_FACTOR", "APPIMAGE", "APPDIR", "ARGV0", "OWD"):
            continue
        if k.upper().startswith("QT_") or k in ("QML2_IMPORT_PATH", "SSL_CERT_FILE"):
            if old in os.path.normcase(v) or "/.mount_" in v:
                continue
        out[k] = v
    if "LD_LIBRARY_PATH_ORIG" in out:
        out["LD_LIBRARY_PATH"] = out.pop("LD_LIBRARY_PATH_ORIG")
    elif "LD_LIBRARY_PATH" in env and getattr(sys, "frozen", False):
        out.pop("LD_LIBRARY_PATH", None)
    out["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return out


class Helper:
    """Gestarteter Helfer: wartet auf das Ende von `pid`. `cancel()`, wenn die App doch offen bleibt."""

    def __init__(self, proc, folder, pending):
        self.proc, self.folder, self.pending = proc, folder, pending

    def cancel(self):
        (self.folder / "cancel").write_text("", encoding="utf-8")
        self.proc.kill()                                         # er wartet nur; verschoben ist noch nichts
        self.pending.unlink(missing_ok=True)


def start_helper(target, new, stage, version, old_version, data_dir, pid=None, wait=120, exe=None, ready=20.0):
    """Helfer außerhalb der App starten und warten, bis er bereit ist -> Helper; startet er nicht (Richtlinie, Virenschutz): `Refused`,
    nichts ist geändert. Danach muss sich die App beenden."""
    folder = Path(tempfile.mkdtemp(prefix="elucida-helper-"))
    win, backup, pending = sys.platform.startswith("win"), backup_path(target, old_version), pending_file(data_dir)
    env = dict(clean_env(os.environ, target["path"]), ELU_PID=str(pid or os.getpid()), ELU_TARGET=str(target["path"]), ELU_NEW=str(new),
               ELU_BACKUP=str(backup), ELU_STAGE=str(stage), ELU_PENDING=str(pending), ELU_EXE=exe_inside(target["kind"]) if exe is None else exe,
               ELU_KIND=target["kind"], ELU_WAIT=str(int(wait)), ELU_LOG=str(Path(data_dir) / "update.log"),
               ELU_READY=str(folder / "ready"), ELU_CANCEL=str(folder / "cancel"))
    script = folder / ("swap.ps1" if win else "swap.sh")
    script.write_text(HELPER_PS1 if win else HELPER_SH, encoding="utf-8-sig" if win else "utf-8", newline="\r\n" if win else "\n")
    pending.write_text(json.dumps({"version": version, "backup": str(backup)}), encoding="utf-8")
    frozen_dir = getattr(sys, "_MEIPASS", None)
    try:
        if win:
            import ctypes
            ps = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
            cmd = [str(ps), "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)]
            if frozen_dir:                                       # sonst lüde der Helfer DLLs aus dem Ordner, den er umbenennen soll
                ctypes.windll.kernel32.SetDllDirectoryW(None)
            try:
                proc = subprocess.Popen(cmd, env=env, cwd=str(folder), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL, close_fds=True,
                                        creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
            finally:
                if frozen_dir:
                    ctypes.windll.kernel32.SetDllDirectoryW(frozen_dir)
        else:
            proc = subprocess.Popen(["/bin/sh", str(script)], env=env, cwd="/", stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, close_fds=True, start_new_session=True)
    except OSError:
        pending.unlink(missing_ok=True)
        raise Refused("helper") from None
    h, t0 = Helper(proc, folder, pending), time.monotonic()
    while not (folder / "ready").exists():
        if proc.poll() is not None or time.monotonic() - t0 > ready:
            h.cancel()
            raise Refused("helper")
        time.sleep(0.05)
    return h
