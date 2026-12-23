"""NMR evaluation page for the app: frontend/opennmr (Svelte) -> assets/opennmr.

    python tools/build_nmr.py            (only if something changed; --force: always)

The page is openNMR's plot (MIT or Apache-2.0, see frontend/opennmr/UPSTREAM.md) in Elucida's shell. It contains no
calculation: all numbers come from elucida/tabs/nmr_web.py. Node is needed for the build only, not in the app.
"""
import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE, TARGET = ROOT / "frontend" / "opennmr", ROOT / "assets" / "opennmr"
INPUTS = ("embedded.html", "vite.embed.config.ts", "package.json", "package-lock.json", "tsconfig.json", "src")
LICENSES = ("LICENSE-MIT", "LICENSE-APACHE")             # openNMR; the bundled packages: NOTICES, written by vite.embed.config.ts
NOTICES = "THIRD-PARTY-NOTICES.txt"


def stamp():
    """Checksum of everything that goes into the page."""
    h = hashlib.sha256()
    for name in INPUTS + LICENSES:
        p = SOURCE / name
        for f in sorted(p.rglob("*")) if p.is_dir() else [p]:
            if f.is_file() and not f.name.endswith(".test.ts"):
                h.update(f.relative_to(SOURCE).as_posix().encode() + f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def problem():
    """Why assets/opennmr cannot be packaged (a file missing, older than its sources), else None."""
    lost = [n for n in ("embedded.html", "nmr.js", "embedded.css", NOTICES) + LICENSES if not (TARGET / n).is_file()]
    mark = TARGET / "BUILD"
    if lost or not mark.is_file() or mark.read_text(encoding="utf-8") != stamp():
        return (f"assets/opennmr is {'incomplete (' + ', '.join(lost[:3]) + ')' if lost else 'out of date'}: "
                "run python tools/build_nmr.py --force")


def node():
    """Folder of node and npm: PATH, else the usual place on Windows."""
    found = shutil.which("node") or r"C:\Program Files\nodejs\node.exe"
    if not Path(found).is_file():
        raise SystemExit("Node.js is needed to build assets/opennmr")
    return Path(found).parent


def main():
    mark = TARGET / "BUILD"
    if "--force" not in sys.argv and mark.is_file() and mark.read_text(encoding="utf-8") == stamp():
        return print("assets/opennmr is up to date")
    folder = node()
    env = dict(os.environ, PATH=str(folder) + os.pathsep + os.environ.get("PATH", ""))
    npm = folder / ("npm.cmd" if os.name == "nt" else "npm")
    if not (SOURCE / "node_modules").is_dir():
        subprocess.run([str(npm), "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=SOURCE, env=env, check=True)
    vite = SOURCE / "node_modules" / "vite" / "bin" / "vite.js"
    subprocess.run([str(folder / ("node.exe" if os.name == "nt" else "node")), str(vite), "build", "--config",
                    "vite.embed.config.ts"], cwd=SOURCE, env=env, check=True)
    for name in LICENSES:
        shutil.copy2(SOURCE / name, TARGET / name)
    mark.write_text(stamp(), encoding="utf-8")
    print(f"assets/opennmr: {sum(p.stat().st_size for p in TARGET.rglob('*') if p.is_file()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
