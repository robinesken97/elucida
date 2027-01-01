"""elucida/app/demo_lab.py - Erfundene Beispieldaten zu Tab „HPLC + TGA“, JCAMP-DX, mzML und Berichten (deterministisch).

S3: Chromatogramm (Reinheit), TGA mit Restlösungsmittel, DSC mit Schmelzpeak. S2: IR als JCAMP-DX, HRMS-Rohdaten als mzML,
Peaktabelle und Elementaranalyse aus Berichten (PDF mit Textebene: das Öffnen startet keine Texterkennung)."""
from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path

import numpy as np

SOLVATE = "0.02 CH2Cl2"                                       # Restlösungsmittel von S3 in der TGA


def _text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\r\n")
    return path


def make_jcamp(path, name, bands):
    """IR-Spektrum als JCAMP-DX (Transmission 0–1, 4000–400 cm-1) mit denselben Banden wie `demo.make_opus`: (ṽ, Tiefe in %, Breite)."""
    wn = np.arange(4000.0, 399.0, -2.0)
    y = np.full(wn.size, 0.97) - 0.02 * (wn - 400) / 3600
    for v, depth, width in bands:
        y -= depth / 100 / (1 + ((wn - v) / width) ** 2)
    n = np.round((y + np.random.default_rng(4).normal(0, 4e-4, wn.size)) * 1e6).astype(int)
    rows = "\n".join(f"{wn[i]:.0f} " + " ".join(map(str, n[i:i + 8])) for i in range(0, wn.size, 8))
    return _text(path, f"##TITLE={name}\n##JCAMP-DX=4.24\n##DATA TYPE=INFRARED SPECTRUM\n##ORIGIN=artificial data\n##OWNER=public domain\n"
                 f"##XUNITS=1/CM\n##YUNITS=TRANSMITTANCE\n##XFACTOR=1\n##YFACTOR=1E-6\n##FIRSTX=4000\n##LASTX={wn[-1]:.0f}\n##NPOINTS={wn.size}\n"
                 f"##FIRSTY={n[0] * 1e-6:.6f}\n##XYDATA=(X++(Y..Y))\n{rows}\n##END=\n")


def make_mzml(path, formula, adduct="M+H", shift=0.0004, seed=3):
    """LC-MS-Lauf als mzML 1.1 (nur MS1, Linienspektren): Ion der Formel mit Isotopenmuster im LC-Peak bei 0.8 min, zwei
    Untergrundionen."""
    from elucida.tabs import hrms as HRMS
    from elucida.tabs import ir_ea as IRMS
    f_ion, z, _calc, _ = IRMS.ion(formula, adduct)
    pat, rng, body = HRMS.isotope_pattern(f_ion, z), np.random.default_rng(seed), []

    def arr(v, what):
        raw = base64.b64encode(zlib.compress(struct.pack(f"<{len(v)}d", *v))).decode()
        return (f'<binaryDataArray encodedLength="{len(raw)}"><cvParam accession="MS:1000523"/><cvParam accession="MS:1000574"/>'
                f'<cvParam accession="{what}"/><binary>{raw}</binary></binaryDataArray>')
    for k, rt in enumerate(np.arange(0.0, 100.1, 2.5)):
        amp = 1.6e5 * np.exp(-0.5 * ((rt - 48.0) / 5.0) ** 2)
        lines = [(149.0233, 2.8e3 * rng.normal(1, 0.08)), (279.1591, 4.1e3 * rng.normal(1, 0.08))]
        lines += [(m + shift + rng.normal(0, 2e-4), amp * r / 100 * rng.normal(1, 0.03)) for m, r in pat if amp * r > 4000]
        mz, y = zip(*sorted(lines))
        body.append(f'<spectrum index="{k}" id="scan={k + 1}" defaultArrayLength="{len(mz)}"><cvParam accession="MS:1000511" value="1"/>'
                    f'<cvParam accession="MS:1000130"/><cvParam accession="MS:1000127"/><scanList><scan><cvParam accession="MS:1000016" '
                    f'value="{rt / 60:.5f}" unitAccession="UO:0000031"/></scan></scanList><binaryDataArrayList>'
                    + arr(mz, "MS:1000514") + arr(y, "MS:1000515") + "</binaryDataArrayList></spectrum>")
    return _text(path, '<?xml version="1.0" encoding="utf-8"?>\n<mzML xmlns="http://psi.hupo.org/ms/mzml" version="1.1.0">'
                 '<source><cvParam accession="MS:1000073"/></source><run><spectrumList>' + "".join(body) + "</spectrumList></run></mzML>\n")


def make_chromatogram(path, peaks, t_end=12.0):
    """Chromatogramm im Aufbau eines Chromeleon-Textexports: peaks = [(t in min, Höhe in mAU, σ in min)], leicht fallende Grundlinie."""
    t = np.round(np.arange(0.0, t_end + 1e-9, 1 / 240), 6)
    y = 1.5 - 0.06 * t + np.random.default_rng(6).normal(0, 0.05, t.size)
    y -= 6.0 * np.exp(-((t - 1.35) / 0.05) ** 2) - 9.0 * np.exp(-((t - 1.52) / 0.07) ** 2)     # Injektionspeak
    for tr, h, s in peaks:
        w = np.where(t < tr, s, 1.25 * s)                      # leichtes Tailing
        y += h * np.exp(-0.5 * ((t - tr) / w) ** 2)
    return _text(path, f"Chromatogram Data Information:\nTime Min. (min)\t0.000000\nData Points\t{t.size}\nDetector\tUV\nChannel\tUV_VIS_1\n\n"
                 "Chromatogram Data:\nTime (min)\tStep (s)\tValue (mAU)\n" + "\n".join(f"{a:.6f}\t0.25\t{b:.6f}" for a, b in zip(t, y)) + "\n")


def make_tga(path, first, onset2=292.0):
    """TGA im Aufbau eines NETZSCH-Exports (10 K/min, 30–600 °C): erste Stufe `first` % um 78 °C, Zersetzung ab etwa 260 °C."""
    T = np.arange(30.0, 600.01, 0.5)
    m = 100 - first / (1 + np.exp(-(T - 78) / 7)) - 71.0 / (1 + np.exp(-(T - onset2 - 46) / 14)) - 0.012 * np.clip(T - 420, 0, None)
    m += np.random.default_rng(8).normal(0, 0.006, T.size)
    return _text(path, "#EXPORTTYPE:ALL\n#INSTRUMENT:artificial data\n#SAMPLE MASS /mg:5.412\n#SEPARATOR:SEMICOLON\n#DECIMAL:POINT\n"
                 "##Temp./°C;Time/min;Mass/%\n" + "\n".join(f"{a:.3f};{(a - 30) / 10:.4f};{b:.5f}" for a, b in zip(T, m)) + "\n")


def make_dsc(path, onset, dh, rate=10.0):
    """DSC im Aufbau eines TRIOS-Exports (W/g, exotherm nach oben): Schmelzpeak mit gerader Anfangsflanke ab `onset` °C, dh in J/g."""
    T = np.arange(40.0, 200.001, 0.05)
    rise, tail = 1.6, 0.55
    peak = np.where((T >= onset) & (T < onset + rise), (T - onset) / rise, 0.0) + np.where(T >= onset + rise, np.exp(-(T - onset - rise) / tail), 0.0)
    peak = np.convolve(peak, np.exp(-0.5 * (np.arange(-20, 21) * 0.05 / 0.12) ** 2), "same")
    s = 60.0 / rate                                            # s je K
    peak *= dh / (np.sum(peak) * 0.05 * s)
    y = -0.21 - 0.0006 * (T - 40) - peak + np.random.default_rng(9).normal(0, 0.0015, T.size)
    return _text(path, "Filename\tartificial data\n[File Parameters]\nSample Mass\t3.18 mg\n[step]\nRamp 10.0 °C/min to 200 °C\n"
                 "Time\tTemperature\tHeat Flow (Normalized)\nmin\t°C\tW/g\n"
                 + "\n".join(f"{(a - 40) / rate:.5f}\t{a:.3f}\t{b:.6f}" for a, b in zip(T, y)) + "\n")


def _page(path, title, cells):
    """Berichtsseite mit Textebene: [(x, y, Text)]."""
    import pymupdf
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as doc:
        pg = doc.new_page()
        pg.insert_text((60, 60), title, fontsize=14)
        for x, y, t in cells:
            pg.insert_text((x, y), t, fontsize=10)
        pg.draw_line((60, 96), (535, 96), width=0.6)
        doc.save(str(path))
    return Path(path)


def _table(x0, y0, xs, rows, dy=18):
    return [(x0 + xs[k], y0 + dy * i, t) for i, r in enumerate(rows) for k, t in enumerate(r) if t]


def make_hplc_report(path):
    """Peaktabelle eines HPLC-Berichts."""
    return _page(path, "Area Percent Report", [(60, 88, "Signal 1: DAD1 A, Sig=254,4 Ref=off")] + _table(60, 112, [0, 60, 140, 240, 340], [
        ["Peak", "RetTime", "Area", "Height", "Area"], ["#", "[min]", "[mAU*s]", "[mAU]", "%"], ["1", "3.412", "41.27", "7.86", "1.0634"],
        ["2", "5.876", "3839.52", "512.40", "98.9366"]]))


def make_ea_report(path, calc, found, found2):
    """Bericht einer Elementaranalyse: berechnet, zwei Bestimmungen, Mittelwert."""
    els = [e for e in ("C", "H", "N", "S") if e in found]
    mean = {e: f"{(float(found[e]) + float(found2[e])) / 2:.2f}" for e in els}
    rows = [[""] + [f"{e} [%]" for e in els]] + [[t] + [d.get(e, "") for e in els] for t, d in (
        ("calculated", calc), ("found 1", found), ("found 2", found2), ("mean", mean))]
    return _page(path, "Elemental Analysis", _table(60, 120, [0, 110, 190, 270, 350], rows))


def load(w, inp, name, c):
    """Beispieldaten in die Tabs laden; Peaks, Grenzen und Bezug sind wie vom Nutzer gewählt."""
    from elucida.si import lines as SI
    d = Path(inp) / "lab"
    if name != "S3":
        w.irms_tab.load_ir(str(make_jcamp(d / f"{name}_IR.jdx", name, c["ir"])))
        w.hrms_tab.load_raw(str(make_mzml(d / f"{name}_HRMS.mzML", c["formula"], shift=c.get("ms_shift", 0.0004))))
        comp = SI.ea_composition(c["formula"])
        calc = {e: f"{comp[e]:.2f}" for e in ("C", "H", "N") if e in comp}
        w.irms_state["ea_doc"] = w.import_file(str(make_ea_report(d / f"{name}_EA.pdf", calc, c["ea"], c["ea2"])), "data/ir")
        w.irms_state["ea_from"] = {"file": f"{name}_EA.pdf", "ea_found": dict(c["ea"]), "ea_found2": dict(c["ea2"])}
        e, = w.hplc_tab.load_files([str(make_hplc_report(d / f"{name}_HPLC_report.pdf"))])
        e.update(t_unit="min", lam=254.0, cond="C18, MeCN/H2O 70:30, 1 mL min-1", rows=[
            {"id": "0.0", "name": "", "t_R": 3.412, "area": 41.27, "height": 7.86, "percent": 1.0634},
            {"id": "0.1", "name": "", "t_R": 5.876, "area": 3839.52, "height": 512.40, "percent": 98.9366}])
        # Chromatogramm, TGA und DSC auch hier: der Vergleich „Messkurven“ braucht zwei Verbindungen
        chrom, tga, dsc = w.hplc_tab.load_files([str(f) for f in (
            make_chromatogram(d / f"{name}_HPLC.txt", [(3.41, 7.8, 0.055), (5.88, 512.0, 0.07)]),
            make_tga(d / f"{name}_TGA.txt", 0.4, onset2=214.0), make_dsc(d / f"{name}_DSC.txt", 96.8, 21300 / c["mw"]))])
        chrom.update(label="HPLC", lam=254.0, base="each", cond="C18, MeCN/H2O 80:20, 1 mL min-1",
                     peaks=[{"id": "p1", "a": 3.15, "b": 3.8}, {"id": "p2", "a": 5.5, "b": 6.5}])
        tga.update(label="TGA", rate=10.0, gas="N2", steps=[{"id": "s1", "a": 150.0, "b": 360.0}])
        dsc.update(label="DSC", exo="up", rate=10.0, gas="N2", peaks=[{"id": "d1", "a": 91.0, "b": 105.0, "base": [70.0, 90.0]}])
        w.hplc_state["current"] = e["uid"]
        return
    M, M_s = c["mw"], 0.02 * 84.93
    files = [make_chromatogram(d / f"{name}_HPLC.txt", [(4.12, 6.1, 0.055), (6.84, 412.0, 0.075), (8.31, 3.4, 0.09)]),
             make_tga(d / f"{name}_TGA.txt", 100 * M_s / (M + M_s) - 0.02), make_dsc(d / f"{name}_DSC.txt", 141.4, 28400 / M)]
    crude = make_chromatogram(d / f"{name}_HPLC_crude.txt", [(4.12, 61.0, 0.055), (6.84, 355.0, 0.075), (8.31, 38.0, 0.09)])
    hplc, tga, dsc, raw = w.hplc_tab.load_files([str(f) for f in files + [crude]])
    for e, label in ((hplc, "HPLC"), (raw, "HPLC crude")):
        e.update(label=label, lam=254.0, base="each", cond="C18, MeCN/H2O 80:20, 1 mL min-1",
                 peaks=[{"id": "p1", "a": 3.85, "b": 4.5}, {"id": "p2", "a": 6.45, "b": 7.5}, {"id": "p3", "a": 7.95, "b": 8.85}])
    w.hplc_tab.set_with(hplc, [raw["uid"]])                    # Rohprodukt über der gereinigten Probe
    tga.update(label="TGA", reference="limit", rate=10.0, gas="N2",
               steps=[{"id": "s1", "a": 35.0, "b": 150.0, "solvate": SOLVATE}, {"id": "s2", "a": 230.0, "b": 440.0}])
    dsc.update(label="DSC", exo="up", rate=10.0, gas="N2", peaks=[{"id": "d1", "a": 136.0, "b": 149.0, "base": [115.0, 135.0]}])
    w.hplc_state["current"] = hplc["uid"]
