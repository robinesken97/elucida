"""Jede Auswertung in allen Formaten exportieren und die Dateien inhaltlich prüfen (SVG, PPTX, PDF, PNG, CSV, Excel, Word).

    python tools/check_exports.py                        # alles, je Teil ein eigener Prozess nacheinander
    python tools/check_exports.py --part cv --part cmp:hcell
    python tools/check_exports.py --lang en --out ordner --list

Arbeitet auf einer frisch gebauten Kopie des Beispielprojekts (erfundene Daten) unter --out (Vorgabe: temporärer Ordner);
die Dateien bleiben dort zum Ansehen liegen, dazu `matrix.tsv` (Teil, Ansicht, Formate, Dateien, Mängel). Teile und
Prüfungen: `elucida/selftest_exports.py`, `elucida/export_checks.py`. Exit-Code 1 bei Mängeln.
"""
import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAX_S = int(os.environ.get("ELUCIDA_CHECK_MAX", "600"))
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def one(name, out, lang):
    """Ein Teil in diesem Prozess -> Zahl der Mängel."""
    import faulthandler
    faulthandler.dump_traceback_later(MAX_S, exit=True)          # hängt etwas (z. B. ein Dialog): Stapel zeigen, beenden
    from PySide6.QtCore import QCoreApplication, Qt
    QCoreApplication.setAttribute(Qt.AA_ShareOpenGLContexts)
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication(sys.argv[:1])                       # noqa: F841
    from elucida.app import exporting as EXP
    from elucida.core import gpu3d as GPU
    from elucida.selftest_exports import Bench
    GPU.force_off()
    bench = Bench(out, pub=copy_demo, lang=lang)
    n = 0
    with open(out.parent / "matrix.tsv", "a", encoding="utf-8") as fh:
        for view, (files, bad) in bench.part(name).items():
            kinds = " ".join(k for k in EXP.KINDS if any(EXP.kind_of(f) == k for f in files))
            print(f"{name:20s} {view:28s} {kinds:36s} {len(files):3d}  {'OK' if not bad else 'MANGEL'}", flush=True)
            for b in bad:
                print("     ", b, flush=True)
            fh.write("\t".join((name, view, kinds, str(len(files)), " | ".join(bad))) + "\n")
            n += len(bad)
    return n


def copy_demo(win, folder):
    """Beispielprojekt: einmal je --out bauen (`_vorlage`), danach kopieren."""
    import shutil
    master = folder.parent.parent / "_vorlage"
    if not master.exists():
        built = Path(win.open_demo_publication(folder))
        shutil.copytree(built, master)
        return built
    shutil.copytree(master, folder)
    return folder


def leave(code):
    """Sofort beenden: Chromium und Qt räumen beim Beenden nicht immer sauber auf (Windows: hängt dann in ExitProcess)."""
    sys.stdout.flush()
    if sys.platform == "win32":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.TerminateProcess(ctypes.c_void_p(k.GetCurrentProcess()), code)
    os._exit(code)


def main():
    from elucida.selftest_exports import PARTS
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--part", action="append", help="nur dieser Teil (mehrfach möglich)")
    p.add_argument("--out", type=Path)
    p.add_argument("--lang", choices=("de", "en"), default="de")
    p.add_argument("--list", action="store_true", help="Teile nennen")
    p.add_argument("--inside", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.list:
        print("\n".join(PARTS))
        return 0
    if a.inside:
        n = one(a.part[0], a.out, a.lang)
        leave(1 if n else 0)
    if a.part and not set(a.part) <= set(PARTS):
        p.error(f"unbekannter Teil; möglich: {', '.join(PARTS)}")
    out = (a.out or Path(tempfile.mkdtemp(prefix="elucida_exports_"))).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if not (out / "matrix.tsv").exists():                      # weitere Teile später im selben Ordner: anhängen
        (out / "matrix.tsv").write_text("part\tview\tformats\tfiles\tproblems\n", encoding="utf-8")
    env = dict(os.environ, PYTHONUTF8="1", PYTHONUNBUFFERED="1")
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    env.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu-compositing")
    bad = []
    for name in a.part or PARTS:
        t = time.time()
        r = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--inside", "--part", name, "--lang", a.lang,
                            "--out", str(out / name.replace(":", "_"))], env=env)
        print(f"-- {name}: {'OK' if not r.returncode else 'FEHLER ' + str(r.returncode)}, {time.time() - t:.0f} s", flush=True)
        if r.returncode:
            bad.append(name)
    print(f"Dateien: {out}\n" + ("alles OK" if not bad else f"Mängel in: {', '.join(bad)}"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
