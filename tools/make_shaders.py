"""3D-Orbitalshader (assets/shaders: orb.*, scene.*) -> .qsb für QRhi (elucida/core/gpu3d.py, gpuscene.py).
python tools/make_shaders.py   (qsb liegt im PySide6-Paket; nach jeder Änderung an den Shadern ausführen, .qsb einchecken)"""
import subprocess
import sys
from pathlib import Path

import PySide6

ROOT = Path(__file__).resolve().parent.parent
SH = ROOT / "assets" / "shaders"
QSB = Path(PySide6.__file__).parent / ("qsb.exe" if sys.platform.startswith("win") else "qsb")
TARGETS = ["--glsl", "300 es,330", "--hlsl", "50", "--msl", "12"]      # GL 3.3/ES 3 (3D-Texturen), D3D11, Metal; SPIR-V immer


def main():
    jobs = [("orb.vert", "orb.vert.qsb", []), ("orb.frag", "orb1.frag.qsb", []), ("orb.frag", "orb2.frag.qsb", ["-DPASS2"]),
            ("scene.vert", "scene.vert.qsb", []), ("scene.vert", "sprite.vert.qsb", ["-DSPRITE"]),
            ("scene.frag", "scene.frag.qsb", []), ("scene.frag", "sprite.frag.qsb", ["-DSPRITE"]),
            ("scene_orb.frag", "scene_orb.frag.qsb", []), ("scene_orb.frag", "scene_comp.frag.qsb", ["-DCOMP"]),
            ("scene_orb.frag", "scene_up.frag.qsb", ["-DUP"])]
    for src, dst, extra in jobs:
        subprocess.run([str(QSB), *TARGETS, *extra, "-o", str(SH / dst), str(SH / src)], check=True)
        print(dst)


if __name__ == "__main__":
    main()
