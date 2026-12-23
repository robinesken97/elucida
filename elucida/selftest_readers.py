"""elucida/selftest_readers.py - Selbsttest der Textleser ohne Oberfläche (Gruppe „ir_hrms“): JCAMP-DX und IR-Text,
Elektrochemie, Chromatogramme, TGA/DSC, mzML, Berichte (Elementaranalyse, HPLC/GC). Alle Daten sind erfunden und werden hier
gebaut; die Dateien liegen in einem Ordner mit Umlaut."""
from __future__ import annotations

import base64
import struct
import zlib
from pathlib import Path

import numpy as np


def _refused(fn, *a, **kw):
    """ValueError mit Text (nie ein Schlüssel „rd_…“, nie ein anderer Fehler)."""
    try:
        fn(*a, **kw)
    except ValueError as e:
        assert str(e) and "rd_" not in str(e), e
        return str(e)
    raise AssertionError(f"not refused: {a}")


def _write(p: Path, text: str, enc="utf-8", nl="\r\n") -> Path:
    p.write_bytes(text.replace("\n", nl).encode(enc))
    return p


# ------------------------------------------------------------------------------------------------- JCAMP-DX
def _pack(y, form, width=9):
    """Ganzzahlen -> [Text je Zeile] ohne x: AFFN, SQZ oder DIFDUP (mit y-Prüfwert am Zeilenanfang und eigener Prüfzeile)."""
    pos = {"s": "@ABCDEFGHI", "d": "%JKLMNOPQR"}
    neg = {"s": "@abcdefghi", "d": "%jklmnopqr"}

    def sym(v, k):
        t = str(abs(v))
        return (neg if v < 0 else pos)[k][int(t[0])] + t[1:]
    rows, i = [], 0
    while i < len(y):
        part = y[i:i + width]
        if form == "affn":
            rows.append((i, " " + " ".join(str(v) for v in part)))
        elif form == "sqz":
            rows.append((i, "".join(sym(v, "s") for v in part)))
        else:
            start = max(i - 1, 0)                          # DIF: erster Wert = letzter der Zeile davor
            part = y[start:i + width]
            text, dif, k = sym(part[0], "s"), [b - a for a, b in zip(part, part[1:])], 0
            while k < len(dif):
                n = 1
                while k + n < len(dif) and dif[k + n] == dif[k]:
                    n += 1
                text += sym(dif[k], "d") + ("" if n == 1 else " STUVWXYZs"[int(str(n)[0])] + str(n)[1:])
                k += n
            rows.append((start, text))
        i += width
    if form == "dif":
        rows.append((len(y) - 1, sym(y[-1], "s")))         # Zeile nur mit Prüfwert
    return rows


def _jdx(y, form, unit="TRANSMITTANCE", yf=0.001, title="erfunden", typ="INFRARED SPECTRUM", x0=4000.0, dx=-2.0, **over):
    n = len(y)
    lab = {"JCAMP-DX": "4.24", "DATA TYPE": typ, "XUNITS": "1/CM", "YUNITS": unit, "XFACTOR": "0.5", "YFACTOR": f"{yf}",
           "FIRSTX": f"{x0}", "LASTX": f"{x0 + dx * (n - 1)}", "NPOINTS": f"{n}", "FIRSTY": f"{y[0] * yf}"}
    lab.update(over)
    rows = "\n".join(f"{int((x0 + dx * i) * 2)}{t}" for i, t in _pack(y, form))
    return (f"##TITLE={title} $$ Kommentar\n" + "\n".join(f"##{k}={v}" for k, v in lab.items() if v is not None)
            + f"\n##XYDATA=(X++(Y..Y))\n{rows}\n##END=\n")


def _ir(d):
    from elucida.formats import ir_text as IT
    from elucida.formats import jcamp as JC
    y = [int(v) for v in np.round(900 - 700 * np.exp(-((np.arange(60) - 30) / 5.0) ** 2) - 3 * (np.arange(60) % 4))]
    y[10:16] = [-12] * 6                                   # gleiche Werte (DUP) und negatives Vorzeichen
    got = {f: JC.read_ir(_write(d / f"ir_{f}.jdx", _jdx(y, f))) for f in ("affn", "sqz", "dif")}
    for f, r in got.items():
        assert np.array_equal(r["y"], got["affn"]["y"]) and r["kind"] == "T" and r["scaled"], f
        assert np.allclose(r["y"], np.array(y) * 0.1) and np.allclose(r["wn"], 4000 - 2.0 * np.arange(60)) and not r["warnings"], f
    # „E“ ist in gepackten Daten die Ziffer 5, kein Exponent; DUP nach DIF wiederholt die Differenz
    assert list(JC.decode_xydata([(1, "400E12JT"), (2, "402E14A7")])[0]) == [512, 513, 514, 17]
    _refused(JC.decode_xydata, [(1, "400E12JT"), (2, "402E15A7")])
    assert list(JC.decode_xydata([(1, "1 1.5E1 2,-3")])[0]) == [15, 2, -3]
    text = _jdx(y, "dif")
    lines = text.split("\n")
    k = lines.index("##XYDATA=(X++(Y..Y))")
    _refused(JC.read_ir, _write(d / "ir_gap.jdx", "\n".join(lines[:k + 3] + lines[k + 4:])))                    # Zeile fehlt
    _refused(JC.read_ir, _write(d / "ir_n.jdx", _jdx(y, "affn", NPOINTS="61", LASTX="3880")))
    _refused(JC.read_ir, _write(d / "ir_x.jdx", _jdx(y, "affn", LASTX="3000")))
    _refused(JC.read_ir, _write(d / "ir_um.jdx", _jdx(y, "affn", XUNITS="MICROMETERS")))
    _refused(JC.read_ir, _write(d / "ir_refl.jdx", _jdx(y, "affn", unit="REFLECTANCE")))
    _refused(JC.read_jcamp, _write(d / "ir_yf.jdx", _jdx(y, "affn", YFACTOR=None)))
    two = ("##TITLE=beide\n##JCAMP-DX=4.24\n##DATA TYPE=LINK\n##BLOCKS=3\n" + _jdx(y, "dif", title="eins")
           + _jdx([abs(v) for v in y], "sqz", unit="ABSORBANCE", title="zwei")
           + "##TITLE=Peaks\n##DATA TYPE=MASS SPECTRUM\n##PEAK TABLE=(XY..XY)\n10,20\n##END=\n##END=\n")
    p = _write(d / "ir_zwei.jdx", two, "cp1252")
    b = JC.read_jcamp(p)
    assert [c["title"] for c in b["blocks"]] == ["eins", "zwei"] and len(b["skipped"]) == 1
    assert "zwei" in _refused(JC.read_ir, p)
    a = JC.read_ir(p, block=1)
    assert a["kind"] == "A" and not a["scaled"] and abs(a["y"][0] - y[0] * 0.001) < 1e-12
    pairs = ("##TITLE=Paare\n##JCAMP-DX=5.01\n##DATA TYPE=INFRARED SPECTRUM\n##XUNITS=1/CM\n##YUNITS=ABSORBANCE\n##NPOINTS=3\n"
             "##XFACTOR=1\n##YFACTOR=1\n##XYPOINTS=(XY..XY)\n1000,0.1; 1001.5,0.2\n1007 0.3\n##END=\n")
    assert list(JC.read_ir(_write(d / "ir_xy.jdx", pairs))["wn"]) == [1000, 1001.5, 1007]
    _refused(JC.read_jcamp, _write(d / "nmr.jdx", "##TITLE=x\n##DATA TYPE=NMR SPECTRUM\n##NTUPLES=NMR SPECTRUM\n##END=\n"))
    _refused(JC.read_jcamp, _write(d / "kein.jdx", "Wellenzahl;T\n1;2\n"))
    # einfache Textdateien: Dezimalkomma, Zeichensätze, nichts raten
    wn = np.arange(4000, 3900, -5.0)
    rows = "\n".join(f"{x:.1f};{80 + i % 3 + 0.25:.2f}".replace(".", ",") for i, x in enumerate(wn))
    t = IT.read_ir_text(_write(d / "ir.txt", "Wellenzahl [cm-1];Transmission [%]\n" + rows, "utf-16"))
    assert t["kind"] == "T" and np.allclose(t["wn"], wn) and t["y"][1] == 81.25 and all(t["stated"].values())
    plain = _write(d / "ir_ohne.txt", rows, "cp1252")
    t = IT.read_ir_text(plain)
    assert t["kind"] is None and not t["stated"]["x_unit"]
    assert IT.read_ir_text(plain, kind="A")["kind"] == "A"
    _refused(IT.read_ir_text, d / "ir.txt", kind="A")
    amb = _write(d / "ir_mehrdeutig.txt", "\n".join(f"{x:.0f}\t1,{100 + i}" for i, x in enumerate(wn)))
    _refused(IT.read_ir_text, amb)
    assert abs(IT.read_ir_text(amb, kind="A", dec=",")["y"][0] - 1.1) < 1e-12


# ------------------------------------------------------------------------------------------------- Elektrochemie
def _echem(d):
    from elucida.formats import echem_text as EC
    E = np.round(np.concatenate([np.linspace(-0.2, 0.6, 9), np.linspace(0.5, -0.2, 8)]), 4)
    i_ma = np.round(0.01 * E + 0.002, 6)
    n = len(E)

    def mpt(dec, heads="mode\tox/red\ttime/s\tEwe/V\t<I>/mA\tcycle number\t", unit="mV/s", rate="50,000"):
        head = ["EC-Lab ASCII FILE", "Nb header lines : 9                         ", "", "Cyclic Voltammetry", "",
                "Reference electrode : Ag/AgCl (erfunden)", "Electrode surface area : 0.001 cm²",
                f"{'dE/dt':<20}{rate}              \n{'dE/dt unit':<20}{unit}                ", heads]
        head = "\n".join(head).split("\n")
        head[1] = f"Nb header lines : {len(head)}                         "
        body = [f"2\t1\t{0.5 * k:.6E}\t{e:.7E}\t{i:.7E}\t{1 + k // 9:.6E}\t" for k, (e, i) in enumerate(zip(E, i_ma))]
        return "\n".join(head + [b.replace(".", dec) for b in body]) + "\n"
    r = EC.read_echem(_write(d / "cv_übung.mpt", mpt(","), "cp1252"))
    m, c = r["meta"], r["cycles"]
    assert [len(x["E"]) for x in c] == [9, 8] and [x["cycle"] for x in c] == [1, 2] and m["scanrate"] == 50.0
    assert np.allclose(np.concatenate([x["I"] for x in c]), i_ma * 1e-3) and np.allclose(c[0]["E"], E[:9])
    assert m["reference"].startswith("Ag/AgCl") and m["area"] is None and m["area_file"] == 0.001
    assert m["sign"] == ("anodic+", "doc") and m["convention"] is None
    assert EC.read_echem(_write(d / "cv_min.mpt", mpt(".", unit="mV/mn", rate="60.000"), "cp1252"))["meta"]["scanrate"] == 1.0
    old = EC.read_echem(_write(d / "cv_alt.mpt", mpt(".").replace("Ewe/V", "<Ewe/V>"), "cp1252"))      # andere Schreibweise
    assert np.allclose(old["cycles"][0]["E"], E[:9])
    _refused(EC.read_echem, _write(d / "leer.mpt", mpt(".").split("2\t1\t")[0], "cp1252"))
    _refused(EC.read_echem, _write(d / "eis.mpt", mpt(".", "freq/Hz\tRe(Z)/Ohm\ttime/s\tEwe/V\t<I>/mA\tcycle number\t"), "cp1252"))
    # CH Instruments: zweite Arbeitselektrode, Segment ist keine Zyklusnummer, fehlende Zeitspalte wird genannt
    chi = ("Jan. 2, 2020   10:11:12\nCyclic Voltammetry\nInstrument Model:  CHI700E\n\nInit E (V) = -0.2\nSegment = 2\n"
           "Scan Rate (V/s) = 0.1\n\nPotential/V, i1/A, i2/A, Time/s\n\n")
    r = EC.read_echem(_write(d / "chi.txt", chi + "\n".join(f"{e:.3f}, {i * 1e-3:.4e}, {-i * 1e-3:.4e}" for e, i in zip(E, i_ma))))
    c = r["cycles"][0]
    assert len(r["cycles"]) == 1 and r["meta"]["segments"] == 2 and r["meta"]["scanrate"] == 100.0 and r["meta"]["warnings"]
    assert np.allclose(c["I2"], -c["I"]) and np.isnan(c["T"]).all() and r["meta"]["sign"] == (None, "")
    # NOVA: gemessenes und angelegtes Potential getrennt, leere Zeilen anderer Spalten, Reihenfolge der Spalten beliebig
    nova = "Column 1 (V/s);Scan;Potential applied (V);Time (s);WE(1).Current (A);WE(1).Potential (V)\n"
    body = [f"{'0,02' if k == 0 else ''};{1 + k // 9};{e + 0.001:.4f};{k};{i * 1e-3:.5E};{e:.4f}".replace(".", ",")
            for k, (e, i) in enumerate(zip(E, i_ma))] + [";3;;;;"]
    r = EC.read_echem(_write(d / "nova.txt", "\ufeff" + nova + "\n".join(body)))
    assert np.allclose(r["cycles"][0]["E"], E[:9]) and np.allclose(r["meta"]["applied"], E + 0.001) and len(r["cycles"]) == 2
    assert r["meta"]["scanrate"] == 20.0 and np.allclose(r["cycles"][1]["I"], i_ma[9:] * 1e-3)
    # PSTrace: Paare aus der Einheitenzeile, Titel mit Komma, verschieden lange Kurven, UTF-16
    ps = ("Date and time:,2020-01-02 03:04:05\nNotes:,\n\nCV a, b: Scan 1,,CV a, b: Scan 2,\n"
          "Date and time measurement:,2020-01-02 03:04:05,Date and time measurement:,2020-01-02 03:05:05\nV,µA,V,µA\n")
    body = [f"{e},{i * 1e3:.4f}," + (f"{e},{i * 2e3:.4f}" if k < 12 else ",") for k, (e, i) in enumerate(zip(E, i_ma))]
    r = EC.read_echem(_write(d / "ps.csv", ps + "\n".join(body) + "\n\ufeff", "utf-16"))
    assert [x["cycle"] for x in r["cycles"]] == [1, 2] and [len(x["E"]) for x in r["cycles"]] == [n, 12]
    assert np.allclose(r["cycles"][1]["I"], i_ma[:12] * 2e-3, atol=1e-10) and r["meta"]["sign"] == ("anodic+", "default")
    _refused(EC.read_echem, _write(d / "ps_eis.csv", ps.replace("V,µA,V,µA", "Ohm,Ohm,Ohm,Ohm") + "\n".join(body), "utf-16"))
    # freie Spalten: Vorschlag nur, wenn eindeutig; ohne Einheit keine Zahlen
    free = _write(d / "frei.dat", "Zeit/s\tSpannung/mV\tStrom 1/mA\tStrom 2/mA\n" + "\n".join(
        f"{k}\t{e * 1000:.1f}\t{i:.6f}\t{i:.6f}" for k, (e, i) in enumerate(zip(E, i_ma))))
    _refused(EC.read_echem, free)
    s = EC.inspect(free)
    assert s["proposal"] == {"T": 0, "E": 1} and s["ambiguous"] == {"I": [2, 3]} and s["missing"] == ["I"], s
    r = EC.read_columns(free, {"T": 0, "E": 1, "I": 3})
    assert np.allclose(r["cycles"][0]["E"], E) and np.allclose(r["cycles"][0]["I"], i_ma * 1e-3) and r["meta"]["sign"][0] is None
    _refused(EC.read_columns, free, {"E": 1, "I": 2}, {"I": "A"})                        # widerspricht dem Kopf
    bare = _write(d / "zwei.csv", "\n".join(f"{e},{i}" for e, i in zip(E, i_ma)))
    assert EC.inspect(bare)["missing"] == ["E", "I"]
    _refused(EC.read_columns, bare, {"E": 0, "I": 1})
    r = EC.read_columns(bare, {"E": 0, "I": 1}, {"E": "V", "I": "mA/cm²"})                # Stromdichte bleibt eine
    assert np.isnan(r["cycles"][0]["I"]).all() and np.allclose(r["cycles"][0]["J"], i_ma * 1e-3)


# ------------------------------------------------------------------------------------------------- Chromatogramme, TGA/DSC
def _chrom(d):
    from elucida.formats import chrom_text as CH
    t = np.round(np.arange(40) * 0.05, 5)
    y = np.round(1e4 * np.exp(-((t - 1) / 0.1) ** 2)).astype(int)

    def shimadzu(npt=40):
        body = "\n".join(f"{a:.5f}\t{b}".replace(".", ",") for a, b in zip(t, y))
        return ("[Header]\nApplication Name\tLabSolutions\n\n[Peak Table(PDA-Ch1)]\n# of Peaks\t1\nPeak#\tR.Time\tArea\tHeight\tConc. %\n"
                f"1\t1,000\t1772\t10000\t100,000\n\n[PDA Multi Chromatogram(Ch1)]\nInterval(msec)\t3000\n# of Points\t{npt}\n"
                "Intensity Units\tmAU\nIntensity Multiplier\t0,001\nWavelength(nm)\t254\nR.Time (min)\tIntensity\n" + body
                + "\n\n[PDA 3D]\nR.Time (min)\t200\n0,0\t1\n")
    r = CH.read_chromatogram(_write(d / "lc.txt", shimadzu()))
    s = r["signals"][0]
    assert np.allclose(s["y"], y * 0.001) and (s["y_unit"], s["t_unit"], s["wavelength"]) == ("mAU", "min", 254.0)
    assert r["peaks"][0]["rows"][0][4] == "100,000" and r["peaks"][0]["columns"][4] == "Conc. %" and len(r["skipped"]) == 1
    _refused(CH.read_chromatogram, _write(d / "lc_kurz.txt", shimadzu(41)))
    dad = ",220.00000,254.00000\n" + "\n".join(f"{a:.5f},{b},{2 * b}" for a, b in zip(t, y))
    r = CH.read_chromatogram(_write(d / "dad.csv", dad, "utf-16"))
    assert [x["wavelength"] for x in r["signals"]] == [220.0, 254.0] and r["signals"][1]["y"].max() == 20000 and r["warnings"]
    ct = "".join('"Path","File","Date Acquired","Sample","Misc"\n"C:\\x","a.D","1 Jan","p","m"\n' + "".join(
        f'"{h}"\n' + "\n".join(f"{a:.3f},{b * k}" for a, b in zip(t, y)) + "\n" for k, h in
        ((1, "TIC: a.D\\data.ms"), (2, "Signal: a.D\\FID1A.ch"))) for _ in range(2))
    r = CH.read_chromatogram(_write(d / "CHROMTAB.CSV", ct))
    assert [x["label"] for x in r["signals"]] == ["TIC 1", "FID1A 1", "TIC 2", "FID1A 2"]
    cm = ("Chromatogram Data Information:\nData Points\t40\nDetector\tUV\nChannel\tUV_VIS_1\n\nChromatogram Data:\n"
          "Time (min)\tStep (s)\tValue (mAU)\n" + "\n".join(f"{a:.6f}\t3.00\t{b / 7:.6f}" for a, b in zip(t, y)))
    s = CH.read_chromatogram(_write(d / "cm.txt", cm))["signals"][0]
    assert s["y_unit"] == "mAU" and np.allclose(s["y"], y / 7, atol=1e-6)
    _refused(CH.read_chromatogram, _write(d / "cm_kurz.txt", cm.rsplit("\n", 3)[0]))
    arw = '"SampleName"\t"Channel"\n"x"\t"W2489 ChA"\n' + "\n".join(f"{a:.5f}\t{b / 7:.6f}" for a, b in zip(t, y))
    assert CH.read_chromatogram(_write(d / "w.arw", arw))["signals"][0]["channel"] == "W2489 ChA"
    free = _write(d / "gc.csv", "time;signal\n" + "\n".join(f"{a:.2f};{b}".replace(".", ",") for a, b in zip(t, y)))
    _refused(CH.read_chromatogram, free)
    assert CH.inspect(free)["proposal"] == {"t": 0, "y": 1}
    _refused(CH.read_columns, free, 0, 1)                                                 # keine Zeiteinheit
    assert CH.read_columns(free, 0, 1, "min", "pA")["signals"][0]["y_unit"] == "pA"


def _thermal(d):
    from elucida.formats import thermal_text as TH
    T_ = np.round(np.linspace(30, 600, 20), 2)
    m = np.round(100 - 60 / (1 + np.exp(-(T_ - 300) / 20)), 4)

    def netzsch(dec, sep, dname, sname, head):
        body = "\n".join(sep.join(f"{v:.4f}" for v in (a, k, b)).replace(".", dec) for k, (a, b) in enumerate(zip(T_, m)))
        return f"#EXPORTTYPE:ALL\n#SAMPLE MASS /mg:4,20\n#SEPARATOR:{sname}\n#DECIMAL:{dname}\n#EXO:-1\n{head}\n{body}\n"
    r = TH.read_thermal(_write(d / "n.txt", netzsch(",", ";", "COMMA", "SEMICOLON", "##Temp./°C;Time/min;Mass/%"), "cp1252"))
    q = r["curves"][0]["q"]
    assert np.allclose(q["mass_pct"]["v"], m) and q["T"]["unit"] == "°C" and r["exo"] == "-1" and r["sample_mass"] == "4,20 mg"
    pad = netzsch(".", ",", "POINT", "COMMA", "##Temp./°C,Time/min,DSC/(mW/mg)").replace("#DECIMAL:", "#DECIMAL:        ;")
    assert TH.read_thermal(_write(d / "n2.csv", pad, "utf-16"))["curves"][0]["q"]["hf"]["unit"] == "mW/mg"
    _refused(TH.read_thermal, _write(d / "n3.txt", netzsch(",", ";", "KOMMA", "SEMICOLON", "##Temp./°C;Time/min;Mass/%")))
    ta = ("Version\t1\nSize\t4.2000\tmg\nNsig\t3\nSig1\tTime (min)\nSig2\tTemperature (°C)\nSig3\tWeight (mg)\nStartOfData\n"
          + "\n".join(f"{k * 0.5}\t{a}\t{b / 25}" for k, (a, b) in enumerate(zip(T_, m))) + "\n-3\t0\t0\n99\t600.0\t1.6\n")
    r = TH.read_thermal(_write(d / "ta.txt", ta, "cp1252"))
    assert r["n_markers"] == 1 and len(r["curves"][0]["q"]["T"]["v"]) == 21 and r["curves"][0]["q"]["mass"]["unit"] == "mg"
    tr = ("Filename\tx\n[File Parameters]\nSample Mass\t4.2 mg\n[step]\nRampe\nTime\tTemperature\tWeight\tHeat Flow (Normalized)\n"
          "min\t°C\tmg\tW/g\n" + "\n".join(f"{k}\t{a}\t{b}\t0.1" for k, (a, b) in enumerate(zip(T_, m))) + "\n")
    q = TH.read_thermal(_write(d / "trios.txt", tr))["curves"][0]["q"]
    assert set(q) == {"t", "T", "mass", "hf"} and q["hf"]["unit"] == "W/g"
    mt = ("Curve:\n  x\nFileName:\n  y\n  Heat Flow\n  Index       t      Ts      Tr   Value\n          [s]    [°C]    [°C]    [mW]\n"
          + "\n".join(f"  {k}  {k * 10}  {a}  {a + 1}  {b}" for k, (a, b) in enumerate(zip(T_, m))) + "\n")
    def pyris(total):                                      # sieben Spalten ohne Einheiten, Kopf nur beim ersten Schritt
        rows = [f"\t{k}\t{b}\t0\t{b}\t{a}\t{a}" for k, (a, b) in enumerate(zip(T_, m))]
        return ("Filename:\tx\nSample Weight:\t4.200 mg\n" + f"Total Points in Run:\t{total}\n"
                "1) TGA Isothermal\n\tTime\tUnsubtracted\tBaseline\tCalc\tProgram\tSample\n\t\tWeight\tWeight\tWeight\tTemperature\tTemperature\n"
                + "\n".join(rows[:8]) + "\n2) TGA Scan\n" + "\n".join(rows[8:]) + "\n")
    r = TH.read_thermal(_write(d / "pyris.txt", pyris(20)))
    q = r["curves"][0]["q"]
    assert np.allclose(q["mass"]["v"], m) and q["mass"]["unit"] == "" and list(r["curves"][0]["segment"]) == [1] * 8 + [2] * 12
    _refused(TH.read_thermal, _write(d / "pyris2.txt", pyris(21)))
    q = TH.read_thermal(_write(d / "mt.txt", mt, "cp1252"))["curves"][0]["q"]
    assert np.allclose(q["T_ref"]["v"], T_ + 1) and q["hf"]["unit"] == "mW"
    free = _write(d / "dsc.txt", "Erstellt heute\nTime(min) Temperature(°C) HeatFlow(mW)\n" + "\n".join(
        f"{k} {a} {b}" for k, (a, b) in enumerate(zip(T_, m))), "utf-16")
    _refused(TH.read_thermal, free)
    s = TH.inspect(free)
    assert s["proposal"] == {"t": 0, "T": 1, "hf": 2} and not s["missing"]
    assert TH.read_columns(free, s["proposal"])["curves"][0]["q"]["hf"]["unit"] == "mW"
    _refused(TH.read_columns, free, {"T": 1, "hf": 2}, {"hf": "W/g"})


# ------------------------------------------------------------------------------------------------- mzML
def _mzml(scans, ns="http://psi.hupo.org/ms/mzml", version="1.1.0", doctype=""):
    """scans: dict(rt (min), mz, y, pol, kind, size 32/64, zip, extra)."""
    def arr(v, acc, s):
        raw = struct.pack(f"<{len(v)}{'d' if s['size'] == 64 else 'f'}", *v)
        raw = zlib.compress(raw) if s["zip"] else raw
        return (f'<binaryDataArray encodedLength="0"><cvParam accession="{"MS:1000523" if s["size"] == 64 else "MS:1000521"}"/>'
                f'<cvParam accession="{s.get("comp", "MS:1000574" if s["zip"] else "MS:1000576")}"/><cvParam accession="{acc}"/>'
                f'<binary>{base64.b64encode(raw).decode()}</binary></binaryDataArray>')
    body = "".join(
        f'<spectrum index="{i}" id="scan={i + 1}" defaultArrayLength="{s.get("n", len(s["mz"]))}">'
        f'<referenceableParamGroupRef ref="{"pos" if s["pol"] == "+" else "neg"}"/><cvParam accession="MS:1000511" value="1"/>'
        f'<cvParam accession="{"MS:1000127" if s["kind"] == "centroid" else "MS:1000128"}"/><scanList><scan>'
        f'<cvParam accession="MS:1000016" value="{s["rt"]}" unitAccession="UO:0000031"/></scan></scanList><binaryDataArrayList>'
        + arr(s["mz"], "MS:1000514", s) + arr(s["y"], "MS:1000515", s) + "</binaryDataArrayList></spectrum>"
        for i, s in enumerate(scans))
    return (f'<?xml version="1.0" encoding="utf-8"?>\n{doctype}<mzML xmlns="{ns}" version="{version}"><referenceableParamGroupList>'
            '<referenceableParamGroup id="pos"><cvParam accession="MS:1000130"/></referenceableParamGroup>'
            '<referenceableParamGroup id="neg"><cvParam accession="MS:1000129"/></referenceableParamGroup>'
            '</referenceableParamGroupList><source><cvParam accession="MS:1000073"/></source><run><spectrumList>'
            + body + "</spectrumList></run></mzML>")


def _ms(d):
    from elucida.formats import mzml as MZ
    a = dict(rt=0.5, mz=[100.0, 200.0, 300.5], y=[10.0, 20.0, 30.0], pol="+", kind="centroid", size=64, zip=True)
    b = dict(a, rt=0.6, mz=[100.0002, 200.0], y=[30.0, 20.0], size=64, zip=False)
    c = dict(a, rt=0.7, pol="-", size=32)
    p = dict(a, rt=0.8, kind="profile")
    f = _write(d / "ms_größe.mzML", _mzml([a, b, c, p]))
    ix = MZ.index_mzml(f)
    assert [s["polarity"] for s in ix["scans"]] == ["+", "+", "-", "+"] and ix["ionisation"] == "ESI"
    assert np.allclose([s["rt_s"] for s in ix["scans"]], [30, 36, 42, 48])
    for (mz, y), s in zip(MZ.read_scans(ix, [3, 0, 2, 1]), (p, a, c, b)):
        assert np.allclose(mz, s["mz"], atol=1e-4) and np.allclose(y, s["y"])
    r = MZ.sum_scans(ix, MZ.select(ix, polarity="+", kind="centroid"))
    assert np.allclose(r["mz"], [100.00015, 200.0, 300.5], atol=1e-9) and np.allclose(r["y"], [20, 20, 15]) and r["n"] == 2
    _refused(MZ.sum_scans, ix, [0, 2])                     # Polarität
    _refused(MZ.sum_scans, ix, [0, 3])                     # Centroid und Profil
    assert MZ.select(ix, 35, 43) == [1, 2]
    _refused(MZ.read_mzml, f)                              # Profil dabei
    r = MZ.read_mzml(f, [0, 1])
    assert r["polarity"] == "+" and len(r["spectra"]) == 2 and r["spectra"][1][0] == 36.0 and r["kind"] == "raw"
    q = dict(p, mz=[100.0, 200.0, 300.0])
    assert MZ.sum_scans(MZ.index_mzml(_write(d / "p.mzML", _mzml([p, p]))), [0, 1])["y"][2] == 30
    _refused(MZ.sum_scans, MZ.index_mzml(_write(d / "p2.mzML", _mzml([p, q]))), [0, 1])                    # anderes Raster
    _refused(lambda: MZ.read_scans(MZ.index_mzml(_write(d / "n.mzML", _mzml([dict(a, n=4)]))), [0]))
    _refused(lambda: MZ.read_scans(MZ.index_mzml(_write(d / "np.mzML", _mzml([dict(a, comp="MS:1002312")]))), [0]))    # numpress
    _refused(MZ.index_mzml, _write(d / "alt.mzML", _mzml([a], ns="http://psi.hupo.org/schema_revision/mzML_0.99.1", version="0.99.1")))
    _refused(MZ.index_mzml, _write(d / "leer.mzML", _mzml([])))
    _refused(MZ.index_mzml, _write(d / "ab.mzML", _mzml([a, b])[:-300]))
    secret = _write(d / "geheim.txt", "geheim")
    for dt in ('<!DOCTYPE x [<!ENTITY e "aaaa">]>', f'<!DOCTYPE x SYSTEM "{secret.as_uri()}">'):
        assert "geheim" not in _refused(MZ.index_mzml, _write(d / "dtd.mzML", _mzml([a], doctype=dt)))


# ------------------------------------------------------------------------------------------------- Berichte
def _pdf(path, cells, scan=False):
    """Seite aus (x, y, Text); scan: dieselbe Seite nur als Bild. -> Pfad"""
    import pymupdf
    with pymupdf.open() as doc:
        pg = doc.new_page()
        for x, y, t in cells:
            pg.insert_text((x, y), t, fontsize=10)
        if scan:
            png = pg.get_pixmap(dpi=200).tobytes("png")
            with pymupdf.open() as d2:
                p2 = d2.new_page()
                p2.insert_image(p2.rect, stream=png)
                d2.save(str(path))
        else:
            doc.save(str(path))
    return path


def _grid(x0, y0, xs, rows):
    return [(x0 + xs[k], y0 + 18 * i, t) for i, r in enumerate(rows) for k, t in enumerate(r) if t]


def _damaged(d):
    """Abgeschnittene und verfälschte Dateien: jeder Leser liefert ein Ergebnis oder einen ValueError, nie einen anderen Fehler."""
    from elucida.formats import chrom_text as CH, echem_text as EC, ir_text as IT, jcamp as JC, mzml as MZ, thermal_text as TH
    jobs = [(JC.read_ir, ("ir_dif.jdx", "ir_zwei.jdx")), (IT.read_ir_text, ("ir.txt",)),
            (EC.read_echem, ("cv_übung.mpt", "chi.txt", "nova.txt", "ps.csv")), (EC.inspect, ("frei.dat",)),
            (CH.read_chromatogram, ("lc.txt", "dad.csv", "CHROMTAB.CSV", "cm.txt", "w.arw")), (CH.inspect, ("gc.csv",)),
            (TH.read_thermal, ("n.txt", "n2.csv", "ta.txt", "trios.txt", "mt.txt", "pyris.txt")), (TH.inspect, ("dsc.txt",)),
            (lambda p: MZ.read_scans(MZ.index_mzml(p), [0, 1]), ("ms_größe.mzML",))]
    n = 0
    for fn, names in jobs:
        for name in names:
            raw = (d / name).read_bytes()
            digits = [i for i, c in enumerate(raw) if 48 <= c <= 57]
            bad = [raw[:len(raw) * k // 12] for k in range(12)]
            bad += [raw[:i] + b"x" + raw[i + 1:] for i in digits[::max(1, len(digits) // 25)]]
            for b in bad:
                p = d / ("kaputt_" + name)
                p.write_bytes(b)
                try:
                    fn(p)
                except ValueError as e:
                    assert name.split(".")[0] in str(e) or "****" in str(e) or not str(e).startswith(("could not", "invalid")), e
                n += 1
    assert n > 500
    for fn, a in ((EC.inspect, ()), (CH.inspect, ()), (TH.inspect, ()), (EC.read_columns, ({"E": 0},)), (CH.read_columns, (0, 1)),
                  (TH.read_columns, ({"T": 0},))):
        for k in (7, -1):
            _refused(fn, d / "frei.dat", *a, table=k)


def _reports(d) -> bool:
    from elucida.core import ocr as OCR
    from elucida.formats import ms_report as MSR
    from elucida.formats import report_tables as RT
    ea = [(60, 50, "Elementaranalyse"), (60, 70, "Bearbeiter 12,5"), *_grid(60, 110, [0, 90, 170, 250, 330, 410], [
        ["", "C [%]", "H [%]", "N [%]", "S [%]", "C/N"], ["berechnet", "45,32", "3,12", "5,60", "12,34", "8,09"],
        ["gefunden 1", "45,18", "3,25", "5,49", "12,01", "8,23"], ["gefunden 2", "45,22", "3,20", "5,51", "1,234", "8,21"],
        ["Mittelwert", "45,20", "3,23", "5,50", "", ""]]), (60, 330, "Rest 7,77")]
    want = {("calc", "berechnet"): ["45,32", "3,12", "5,60", "12,34"], ("found", "gefunden 1"): ["45,18", "3,25", "5,49", "12,01"],
            ("found", "gefunden 2"): ["45,22", "3,20", "5,51", "1,234"], ("derived", "Mittelwert"): ["45,20", "3,23", "5,50"]}

    def check_ea(r, source):
        got = {}
        for v in r["values"]:
            got.setdefault((v["role"], v["run"]), []).append(v["text"])
            assert v["crop"].shape[0] > 5 and v["source"] == source and v["page"] == 0 and v["unit"] == "%"
        assert got == want, got
        assert [v["element"] for v in r["values"]][:4] == ["C", "H", "N", "S"]
        amb = [v for v in r["values"] if v["ambiguous"]]
        assert [v["text"] for v in amb] == ["1,234"] and amb[0]["readings"] == [1.234, 1234.0] and r["dec"] == ","
        assert [v["text"] for v in r["unlabelled"]] == ["8,09", "8,23", "8,21", "7,77"], r["unlabelled"]
    check_ea(RT.read_ea(_pdf(d / "ea.pdf", ea)), "text")
    r = RT.read_ea(_pdf(d / "ea2.pdf", [(50, 50, "Anal. calcd. for C12H10N2S: C, 45.32; H, 3.12; N, 5.60. Found: C, 45.18; H, 3.25."),
                                       *_grid(60, 110, [0, 120, 220, 320], [["Element", "Theory", "Found 1", "Found 2"],
                                                                         ["Cl", "10.11", "10.02", "9.98"]])]))
    assert [(v["element"], v["role"], v["value"]) for v in r["values"]] == [
        ("C", "calc", 45.32), ("H", "calc", 3.12), ("N", "calc", 5.6), ("C", "found", 45.18), ("H", "found", 3.25),
        ("Cl", "calc", 10.11), ("Cl", "found", 10.02), ("Cl", "found", 9.98)]
    r = RT.read_ea(_pdf(d / "ea3.pdf", _grid(60, 60, [0, 90, 170], [["Nr.", "N [%]", "C [%]"], ["1", "5.49", "45.18"]])))
    assert [(v["element"], v["role"]) for v in r["values"]] == [("N", None), ("C", None)]           # nicht genannt: nicht geraten
    assert RT.element_of("0 [%]") is None and RT.element_of("C/N") is None and RT.element_of("Kohlenstoff") == "C"
    lc = [(60, 50, "Signal 1: DAD1 A, Sig=254,4 Ref=360,100"), *_grid(60, 80, [0, 50, 120, 170, 240, 320, 390], [
        ["Peak", "RetTime", "Type", "Width", "Area", "Height", "Area"], ["#", "[min]", "", "[min]", "[mAU*s]", "[mAU]", "%"],
        ["1", "2.345", "BB", "0.0567", "1234.56", "345.67", "12.3456"], ["2", "5.678", "BV", "0.0612", "8765.44", "2045.10", "87.6544"],
        ["Totals :", "", "", "", "10000.00", "2390.77", ""]]),
        (60, 220, "FID1 A"), *_grid(60, 250, [0, 50, 120, 190, 260], [["Nr.", "Ret.Zeit", "Fläche", "Höhe", "Fläche %"],
                                                                      ["1", "1,234", "1.234", "56,7", "40,5"]])]

    def check_lc(r, exact=True):
        a, b = r["tables"]
        if not exact:                                      # schräg und unscharf: Aufbau, nicht jede Ziffer der Erkennung
            assert [len(t["rows"]) for t in (a, b)] == [2, 1] and [c["kind"] for c in a["columns"]] == [
                "number", "rt", "type", None, "area", "height", "area_pct"]
            assert all({"rt", "area", "area_pct"} <= set(x["cells"]) and x["crop"].shape[0] > 5 for x in a["rows"] + b["rows"])
            return
        assert (a["detector"], a["wavelength"], len(a["rows"])) == ("DAD1", 254.0, 2) and abs(a["area_pct_sum"] - 100) < 1e-6
        c = a["rows"][1]["cells"]
        assert [c[k]["value"] for k in ("rt", "area", "height", "area_pct")] == [5.678, 8765.44, 2045.1, 87.6544]
        assert c["area"]["unit"] == "mAU*s" and [u["why"] for u in a["rows"][1]["unassigned"]] == ["Width"]
        c = b["rows"][0]["cells"]                          # „1.234“ neben Dezimalkommas: keine Zahl festlegen
        assert c["area"]["value"] is None and c["area"]["readings"] == [1.234, 1234.0] and c["rt"]["ambiguous"]
        assert b["detector"] == "FID1" and c["area_pct"]["value"] == 40.5
    check_lc(RT.read_peaks(_pdf(d / "lc.pdf", lc)))
    _refused(RT.read_ea, _write(d / "x.txt", "C 45,1"))
    _refused(RT.read_peaks, _write(d / "kaputt.pdf", "kein PDF"))
    if not OCR.available():
        return False
    # Texterkennung (langsam): Scan-PDF, schräges und unscharfes Bild, HRMS-Bericht als Scan
    check_ea(RT.read_ea(_pdf(d / "ea_scan.pdf", ea, scan=True)), "ocr")
    from PIL import Image, ImageFilter
    img = Image.fromarray(OCR.page_images(d / "lc.pdf")[0])
    img.rotate(1.5, expand=True, fillcolor="white", resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(1.2)).save(d / "lc.png")
    check_lc(RT.read_peaks(d / "lc.png", items=OCR.run(d / "lc.png")["items"]), exact=False)
    ms = _pdf(d / "ms_scan.pdf", [(60, 60, "Sample name X 176.0712"), (60, 100, "HR-MS (ESI+) found 176.0709"), (60, 130, "other 226.1234")],
              scan=True)
    assert MSR.read_ms_report(ms)["kind"] == "ocr"
    got = OCR.candidates(OCR.run(ms)["items"], r"\d{2,4}\.\d{3,6}", 50, 5000, MSR.header_line)
    assert [v for v, _, _ in got] == [176.0709, 226.1234], [v for v, _, _ in got]
    return True


def run(section, report, out: Path):
    """Abschnitte der Leser (je `with section:`)."""
    d = Path(out) / "leser_prüfung"
    d.mkdir(parents=True, exist_ok=True)
    with section:                                          # Leser: JCAMP-DX und IR-Text
        _ir(d)
        report.append("readers: JCAMP-DX (AFFN, SQZ, DIF/DUP identical, check values, several blocks) and IR text files: OK")
    with section:                                          # Leser: Elektrochemie
        _echem(d)
        report.append("readers: electrochemistry text (EC-Lab, CHI, NOVA, PSTrace, own columns; sign never flipped): OK")
    with section:                                          # Leser: Chromatogramme
        _chrom(d)
        report.append("readers: chromatograms (LabSolutions, ChemStation CSV, CHROMTAB, Chromeleon, Empower, own columns): OK")
    with section:                                          # Leser: TGA/DSC
        _thermal(d)
        report.append("readers: TGA/DSC text (NETZSCH, TA, TRIOS, STARe, Pyris, own columns): OK")
    with section:                                          # Leser: mzML
        _ms(d)
        report.append("readers: mzML 1.1 (32/64 bit, zlib, averaging, DOCTYPE and drafts refused): OK")
    with section:                                          # Leser: beschädigte Dateien
        _damaged(d)
        report.append("readers: truncated and altered files give a message, never a crash: OK")
    with section:                                          # Leser: Berichte aus PDF/Bild
        ocr = _reports(d)
        report.append("readers: elemental analysis and HPLC reports from PDF/image as candidates: OK" if ocr else
                      "readers: elemental analysis and HPLC reports from PDF OK; recognition SKIPPED: package rapidocr not installed")
