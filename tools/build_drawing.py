"""Drawing editor for the app: fetch the pinned ReShiki packages, check them, add our host page -> assets/reshiki.

    python tools/build_drawing.py            # needs only Python; does nothing if the folder is up to date
    python tools/build_drawing.py --force

ReShiki (MIT or Apache-2.0) comes as two npm packages of the same release: the editor and the converter without a user
interface. They are not in the repository (90 MB WebAssembly). Every download must match the SHA-512 below; a new version
means new sums and a run of the self-test (sections "drawing …"), because the host page relies on its file format.
"""
import base64
import hashlib
import io
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = "0.18.0"
PACKAGES = {
    "editor": ("https://registry.npmjs.org/@ameyanagi/reshiki/-/reshiki-0.18.0.tgz",
               "9HHn9OC6aRwW94Pb0XwzarzsCljQLehsPVvTYNx+LZR2HCBmEaBmK8C8cmPUv4Sl1GlCqGozN8gaMNx3MqwBqg=="),
    "headless": ("https://registry.npmjs.org/@ameyanagi/reshiki-headless/-/reshiki-headless-0.18.0.tgz",
                 "mD7ZBT+YBLFBzAb7og628J+lFh9K9B/32J5ctZKwjP+R/Qjr7D8ESScGlK0eBtUrQrjAqZmiCMoH1L2qx3iF4w=="),
}
# Only what the host page loads (no type declarations, custom elements, iframe page or viewer)
KEEP = {
    "editor": ("src/editor.js", "src/fonts.js", "src/initialization.js", "src/worker.js", "src/worker-handler.js",
               "dist/editor/reshiki.js", "dist/editor/reshiki_bg.wasm",
               "dist/worker/reshiki_web_worker.js", "dist/worker/reshiki_web_worker_bg.wasm"),
    "headless": ("src/index.js", "src/api.js", "src/scenes.js", "src/worker.js", "src/worker-handler.js",
                 "src/figure-worker.js", "dist/wasm/reshiki_web.js", "dist/wasm/reshiki_web_bg.wasm"),
}
ROOT = Path(__file__).resolve().parent.parent
SOURCE, TARGET = ROOT / "frontend" / "reshiki", ROOT / "assets" / "reshiki"


def stamp():
    """Version, checksums and our own files: a change of any of them rebuilds the folder."""
    h = hashlib.sha256(repr((VERSION, PACKAGES, KEEP)).encode())
    for p in sorted(SOURCE.iterdir()):
        h.update(p.name.encode() + p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def problem():
    """Why assets/reshiki cannot be packaged (a file missing, older than its sources), else None."""
    need = [p.name for p in SOURCE.iterdir()] + [f"{part}/{n}" for part, names in KEEP.items() for n in names]
    lost = [n for n in need if not (TARGET / n).is_file()]
    lost += [n for part in PACKAGES for n in (f"licenses/{part}/LICENSE", f"licenses/{part}/THIRD-PARTY-NOTICES.txt")
             if not (TARGET / n).is_file()]
    mark = TARGET / "BUILD"
    if lost or not mark.is_file() or mark.read_text(encoding="utf-8") != stamp():
        return (f"assets/reshiki is {'incomplete (' + ', '.join(lost[:3]) + ')' if lost else 'out of date'}: "
                "run python tools/build_drawing.py --force")


def fetch(url, sha512):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "build-script"}), timeout=120) as r:
        data = r.read()
    if base64.b64encode(hashlib.sha512(data).digest()).decode() != sha512:
        raise SystemExit(f"Checksum mismatch, nothing installed: {url}")
    return data


def main():
    mark = TARGET / "BUILD"
    if "--force" not in sys.argv and mark.is_file() and mark.read_text(encoding="utf-8") == stamp():
        return print("assets/reshiki is up to date")
    new = TARGET.with_name("reshiki.new")
    shutil.rmtree(new, ignore_errors=True)
    for part, (url, sha) in PACKAGES.items():
        with tarfile.open(fileobj=io.BytesIO(fetch(url, sha)), mode="r:gz") as tar:
            files = {m.name.removeprefix("package/"): m for m in tar.getmembers() if m.isfile()}
            wanted = {name: new / part / name for name in KEEP[part]}
            wanted.update({n: new / "licenses" / part / Path(n).name for n in files if n.startswith("dist/licenses/")})
            wanted["package.json"] = new / part / "package.json"        # "type": "module", version
            for name, out in wanted.items():                            # names come from our own list, never from the archive
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(tar.extractfile(files[name]).read())
    for p in SOURCE.iterdir():
        shutil.copy2(p, new / p.name)
    (new / "BUILD").write_text(stamp(), encoding="utf-8")
    shutil.rmtree(TARGET, ignore_errors=True)
    new.rename(TARGET)
    print(f"assets/reshiki: ReShiki {VERSION}, {sum(p.stat().st_size for p in TARGET.rglob('*') if p.is_file()) / 1e6:.0f} MB")


if __name__ == "__main__":
    main()
