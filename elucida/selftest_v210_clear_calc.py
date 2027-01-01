"""elucida/selftest_v210_clear_calc.py - Selbsttest-Gruppe „v210_clear_calc“: Herkunft und Annahmen in den Texten der Rechenreiter
(Rechenniveau, Verbreiterung und Verschiebung von TD-DFT, Energieprofil mit Multireferenz, Thermochemie, EPR-Simulation und A(iso),
IRC, NICS) und die angenommene NMR-Temperatur. Alle Dateien und Zahlen erfunden, eigenes Fenster. Meldungen nur mit cp1252-Zeichen."""
from __future__ import annotations

from pathlib import Path

from elucida.selftest_exports import Bench, pump


def orca(line, theory=None, solvation=None, **more):
    return dict(program="ORCA", keywords=line.split("|"), theory=theory or {}, solvation=solvation, **more)


def theory_levels(report):
    """Ein Text je Rechnung: nur Methode, Basis, Lösungsmittel; nichts aus Ablauf, Ausgabe, Konvergenz."""
    from elucida.core import theory_level as TL
    from elucida.tabs.dft_pages import level_of_theory
    th = dict(basis=["def2-TZVP", "EPR-III", "CP(PPP)"])
    dkh = dict(basis=["DKH-def2-TZVP", "SARC-DKH-TZVPP"], elements={"sarc-dkh-tzvpp": ["Bk"]})
    for c, want in (
            (orca("! UKS B3LYP def2-SVP NBO NoUseSym NoPop UNO"), "UB3LYP/def2-SVP"),
            (orca("! RKS PBE0 def2-SVP D3BJ TightSCF|! DefGrid3 KeepDens AIM"), "PBE0-D3BJ/def2-SVP"),
            (orca("! UKS PBE0 D3BJ PrintBasis", th), "UPBE0-D3BJ/def2-TZVP[EPR-III and CP(PPP) for selected atoms]"),
            (orca("! DKH DKH-def2-TZVP PBE0", dkh), "DKH-PBE0/DKH-def2-TZVP[SARC-DKH-TZVPP for Bk]"),
            (orca("! PBE def2-SVP RIJCOSX def2/J", None, dict(model="SMD", solvent="DIMETHYLSULFOXIDE", eps="47.2")), "PBE/def2-SVP(SMD:Dimethylsulfoxide)"),
            (orca("! HF def2-SVP CPCM", None, dict(model="CPCM", solvent="", eps="2.5")), "HF/def2-SVP(CPCM:ε = 2.5)"),
            (orca("! B3LYP def2-SVP CPCM(THF)", None, dict(model="CPCM", solvent="THF", eps="7.25")), "B3LYP/def2-SVP(CPCM:THF)"),
            (orca("! UHF DLPNO-CCSD(T) cc-pVTZ cc-pVTZ/C"), "UHF-DLPNO-CCSD(T)/cc-pVTZ"),
            (orca("! RI-MP2 NoFrozenCore cc-pVDZ"), "RI-MP2(full)/cc-pVDZ"),
            (orca("! B3LYP NoFrozenCore def2-SVP"), "B3LYP/def2-SVP"),
            (orca("! r2SCAN-3c Opt Freq"), "r2SCAN-3c"), (orca("! XTB|! NEB-TS"), "XTB"),
            (orca("! STO-3G TightSCF", dict(hf=True)), "HF/STO-3G"), (orca("! STO-3G", dict(functional="PBE")), "PBE/STO-3G"),
            (orca("! NewFunctional def2-SVP"), "NewFunctional/def2-SVP"),                     # unbekannt: bleibt stehen
            (orca("! def2-SVP", dict(hf=True), multireference=[1]), "def2-SVP"),                  # CASSCF: Methode nennt der Zustand
            (dict(program="Gaussian", keywords=["#p opt ub3lyp/def2svp empiricaldispersion=gd3bj scrf=(iefpcm, solvent=thf)"]), "ub3lyp-D3BJ/def2svp(PCM:thf)"),
            (dict(program="Gaussian", keywords=["# wb97xd/genecp scrf=(smd,solvent=n,n-dimethylformamide)"]),
             "wb97xd/genecp[basis sets defined in the input](SMD:n,n-dimethylformamide)"),
            (dict(program="Gaussian", keywords=["# ccsd(t)/cc-pvtz iop(10/93=1)"]), "ccsd(t)/cc-pvtz"),
            (dict(program="Gaussian", keywords=["# b3lyp/6-31g* scrf=pcm"]), "b3lyp/6-31g*(PCM)"),   # Lösungsmittel nicht genannt
            (dict(program="Gaussian", keywords=["#p opt oniom(b3lyp/6-31g:uff)"]), ""), (None, "")):
        assert level_of_theory(c) == want, (level_of_theory(c), want)
    assert TL.level(orca("! DKH DKH-def2-TZVP", dkh, multireference=[1]), "CASSCF(7,7)") == "CASSCF(7,7)-DKH/DKH-def2-TZVP[SARC-DKH-TZVPP for Bk]"
    got = TL.read_orca("INPUT FILE\n|  1> ! STO-3G\n|  2> %basis\n|  3>  newGTO Fe \"CP(PPP)\" end # newGTO H \"X\"\n|  4> %method functional BP86 end\n|  5> END OF INPUT\n"
                       "Your calculation utilizes the basis: STO-3G\nYour calculation utilizes the auxiliary basis: def2/J\nYour calculation utilizes the basis: CP(PPP)\n")
    assert got == dict(basis=["STO-3G", "CP(PPP)"], elements={"cp(ppp)": ["Fe"]}, hf=False, functional="BP86", rocis=False), got
    report.append("Level of theory: dispersion, solvent of an input block, further basis sets, no job or output keywords, unknown methods kept: OK")


# ---------------------------------------------------------------------------- Energieprofil und Thermochemie
CUT = "Quasi RRHO          ...     True\nCut-Off Frequency   ...     1.00 cm^-1"


def mr_body(states):
    """CASSCF/NEVPT2 über mehrere Multiplizitäten: states = [(Multiplizität, [E(CASSCF), …], [E(NEVPT2), …])]."""
    L = ["ORCA-CASSCF", "Number of active electrons          ... 4", "Number of active orbitals           ... 4", "Active 1 - 4 (4 orbitals)",
         "Max. number of iterations           ... 100", "A PT2 calculation will be performed (PT2 = SC-NEVPT2)",
         "---- THE CAS-SCF ENERGY   HAS CONVERGED ----", "CASSCF RESULTS", "Final CASSCF energy : -78.100000000 Eh", ""]
    for b, (m, cas, _pt) in enumerate(states):
        L.append(f"CAS-SCF STATES FOR BLOCK {b} MULT= {m} NROOTS= {len(cas)}")
        for k, e in enumerate(cas):
            L += [f"ROOT {k}: E= {e} Eh", "0.90000 [0]: 2200", ""]
    L.append("NEVPT2 Results")
    for m, _cas, pt in states:
        for k, e in enumerate(pt):
            L += [f"MULT {m}, ROOT {k}", f"Total Energy (E0+dE) : E = {e}"]
    return "\n".join(L + ["TIMINGS NEVPT2", ""])


def profile(bench, report, d):
    """Multireferenz im Energieprofil: Mittelung, tieferer Zustand, ohne Frequenzrechnung keine Stufe in G und H."""
    from rdkit import Chem
    from rdkit.Chem import AllChem
    from elucida.app import demo as DEMO
    from elucida.app import reaction_paths as RP
    from elucida.app.i18n import T
    from elucida.tabs import dft_pages as PG
    from elucida.tabs import diagram_layout as DL
    from elucida.tabs import profile_parts as PP
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    m = Chem.AddHs(Chem.MolFromSmiles("C=C"))
    AllChem.EmbedMolecule(m, randomSeed=7)
    P, els = m.GetConformer().GetPositions(), [a.GetSymbol() for a in m.GetAtoms()]
    far = [P * k for k in (1.0, 1.03, 1.06)]
    freq = [str(DEMO.make_orca(d / f"s{k}.out", f"s{k}", m, far[k], -78.5 + 0.01 * k)) for k in range(2)]
    end = "                             ****ORCA TERMINATED NORMALLY****"

    def mr(name, pos, states):
        f = DEMO.make_orca_sp(d / f"{name}.out", name, els, pos, -78.0, "def2-SVP def2-SVP/C")
        s = f.read_text(encoding="utf-8")
        assert s.count(end) == 1
        f.write_text(s.replace(end, mr_body(states) + end), encoding="utf-8")
        return str(f)
    alone = mr("cas", far[2], [(3, ["-78.10", "-78.00"], ["-78.30", "-78.20"]), (1, ["-78.12"], ["-78.35"])])
    host = RP.PathHost(w, bench.pub, RP.create(bench.pub, "Mittelung"))
    try:
        th = host.tab
        for f in freq + [alone]:
            th.load_xyz(f)
        pg = th.pages
        pg.prof["y"], pg.prof["mode"] = "G", "levels"
        rows, _p, notes = pg.levels_spec()
        names = [r["label"] for r in pg.items()]
        assert [r["label"] for r in rows] == names[:2] and [it["label"] for it in pg.no_thermo()] == names[2:], (names, [r["label"] for r in rows])
        gone = T("dft_prof_mr_el", name=names[2], kind=PG.KINDS["G"][0])
        assert gone in notes and not PG.blocking(notes), notes
        cap = pg.levels_caption("X")
        assert f"No Gibbs free energy is available for {names[2]} (no frequency calculation); this level is not shown." in cap, cap
        pg.prof["si"] = {"energies": True, "methods": True}
        head, body = PP.level_table(pg)
        assert [r[0] for r in body] == names and body[2][1:] == ["–", "–"] and "–" not in body[0][1:] + body[1][1:], body
        said = [b[1] for b in PP.si_blocks(pg, "X") if b[0] == "note"]
        assert said == [f"–: no Gibbs free energy for {names[2]}, because there is no frequency calculation."], said
        text = PP.methods_html(pg)
        assert "quasi-RRHO treatment (reference frequency not given in the output)" in text, text
        pg.nics_enabled = False                              # wie im geöffneten Reaktionspfad
        csv = next(x for x in pg.export_to(d / "x" / "P") if str(x).endswith("_profile.csv"))
        lines = Path(csv).read_text(encoding="utf-8-sig").splitlines()
        assert lines[0].endswith(",note") and lines[3].endswith("no frequency calculation: no H and G"), lines
        cells = lines[3].split(",")
        assert cells[2] and cells[5] and not any(cells[k] for k in (3, 4, 6, 7)), cells          # E ja, H und G leer
        # fehlende Stufe in der Mitte: kein Verbinder über die Lücke; am Ende bleibt der Verbinder davor
        assert len(DL.edges_of(pg.prof, rows)) == 1
        uids = [it["uid"] for it in pg.items()]
        for uid, step in zip(uids, (1, 3, 2)):
            pg.prof["species"].setdefault(uid, {})["step"] = step
        rows = pg.levels_spec()[0]
        assert [r["step"] for r in rows] == [1, 3] and DL.edges_of(pg.prof, rows) == [], rows
        pg.prof["y"] = "E"
        assert len(DL.edges_of(pg.prof, pg.levels_spec()[0])) == 2
        pg.prof["y"] = "G"
        for uid in uids:
            pg.prof["species"][uid].pop("step")
        # Bezug ohne G: kein Profil statt eines falschen Nullpunkts
        pg.prof["ref"] = pg.items()[2]["uid"]
        assert not pg.levels_spec()[0]
        pg.prof.pop("ref")
        # Gegenprobe ΔE: alle Stufen, keine Lücke; Hinweis auf den tieferen Zustand, Mittelung in der Unterschrift
        pg.prof["y"] = "E"
        rows, _p, notes = pg.levels_spec()
        assert len(rows) == 3 and abs(rows[2]["abs"] + 78.30) < 1e-9 and gone not in notes and not pg.no_thermo(), rows
        low = T("lvl_lower", name=names[2], root=0, mult=3, root2=0, mult2=1, de="−31.4", unit="kcal/mol")
        assert low in notes, notes
        cap = pg.levels_caption("X")
        assert "The CASSCF orbitals were state-averaged over 1 singlet and 2 triplet roots." in cap and "not shown" not in cap, cap
        assert all("–" not in r[1:] for r in PP.level_table(pg)[1]) and not [b for b in PP.si_blocks(pg, "X") if b[0] == "note"]
        # tiefsten Zustand wählen: kein Hinweis; eine einzige Wurzel: kein Satz zur Mittelung
        uid, r = rows[2]["uid"], PG.mr_results(th.calc_of(next(e for e in th.entries() if e["uid"] == rows[2]["uid"])))[-1]
        pg.prof["species"].setdefault(uid, {}).update(mr_result=r["id"], mr_state=2)
        assert not any(names[2] in n and "Wurzel" in n for n in pg.levels_spec()[2])
        pg.prof["species"][uid] = {}
        # Multireferenz als Einzelpunkt auf einer Geometrie mit Frequenzen: G bleibt
        pg.prof["sp"] = [mr(f"sp{k}", far[k], [(1, [f"-78.1{k}"], [f"-78.3{k}"])]) for k in range(2)]
        pg.prof["y"] = "G"
        rows, _p, notes = pg.levels_spec()
        assert [r["label"] for r in rows] == names[:2] and "averaged" not in pg.levels_caption("X") and not any("Wurzel" in n for n in notes), notes
    finally:
        host.dispose()
    report.append("Energy profile: averaged roots and a lower state are named, multireference without frequencies has no level and empty cells in G and H, E unchanged: OK")


def thermochemistry(report, d):
    """Behandlung kleiner Schwingungen, Skalierung, mehrere Temperaturen: nur Gedrucktes."""
    from rdkit import Chem
    from rdkit.Chem import AllChem
    from elucida.app import demo as DEMO
    from elucida.app.i18n import T
    from elucida.formats import calc as CALC
    from elucida.tabs import dft as DFT
    from elucida.tabs import level_texts as LT
    m = Chem.AddHs(Chem.MolFromSmiles("C=C"))
    AllChem.EmbedMolecule(m, randomSeed=7)
    text = DEMO.make_orca(d / "t.out", "t", m, m.GetConformer().GetPositions(), -78.5).read_text(encoding="utf-8")
    text = text.replace("Quasi RRHO          ...     True", CUT)
    said = lambda c: [t for t, _h in DFT.si_parts(c, "X", [], {"freq": True})["extra"] if "ntrop" in t or "scaled" in t]      # noqa: E731
    c = CALC.parse_orca(text)
    assert said(c) == ["Vibrational entropies from the quasi-RRHO treatment (cut-off frequency 1.00 cm-1; reference frequency not given in the output)."], said(c)
    base = {k: c["thermo"][k] for k in ("E_el", "H", "G", "T")}
    mark = "VIBRATIONAL FREQUENCIES"
    scaled = CALC.parse_orca(text.replace(mark, mark + "\n-----------------------\n\nScaling factor for frequencies =  0.970000000  (already applied!)", 1))
    assert said(scaled)[0].endswith("; frequencies scaled by 0.970.") and {k: scaled["thermo"][k] for k in base} == base, said(scaled)
    plain = CALC.parse_orca(text.replace("Quasi RRHO          ...     True", "Quasi RRHO          ...     False"))
    assert said(plain) == [], said(plain)                     # nicht behauptet
    old = "\n".join(x for x in text.splitlines() if "Quasi RRHO" not in x and "Cut-Off" not in x)
    assert said(CALC.parse_orca(old)) == []
    five = CALC.parse_orca(old.replace("THERMOCHEMISTRY AT", "Vibrational entropy computed according to the QRRHO of S. Grimme\nTHERMOCHEMISTRY AT", 1))
    assert said(five) == ["Vibrational entropies from the quasi-RRHO treatment (reference frequency not given in the output)."], said(five)
    # mehrere Temperaturen: die letzte gilt wie bisher, der Reiter sagt es
    i = text.index("THERMOCHEMISTRY AT")
    i = text.rfind("\n", 0, text.rfind("---", 0, i)) + 1
    j = text.index("****ORCA TERMINATED NORMALLY****")
    two = CALC.parse_orca(text[:i] + text[i:j].replace("298.15", "310.00") + "\n" + text[i:])
    assert two["thermo"]["temps"] == ["310.00", "298.15"] and two["thermo"]["G"] == base["G"], two["thermo"]
    assert LT.temps_note(two) in DFT.calc_notes(two) and LT.temps_note(two) == T("lvl_temps", all="310.00 K, 298.15 K", t="298.15")
    assert not LT.temps_note(c)
    some = [dict(G="1", qrrho=True, scale="1.000000000"), dict(G="1", scale="0.97")]
    assert LT.thermo_sentence(some) == ("Vibrational entropies from the quasi-RRHO treatment for some of the species (reference frequency not given in the "
                                        "output); frequency scaling factors 1.000 and 0.970."), LT.thermo_sentence(some)
    report.append("Thermochemistry: quasi-RRHO with what the output prints, frequency scaling, several temperatures; values unchanged: OK")


# ---------------------------------------------------------------------------- EPR
def epr_couplings(bench, report, d):
    """A(FC) und A(iso) nebeneinander; gezeigt und exportiert wird der gedruckte Gesamtwert, sonst A(FC)."""
    from elucida.app.i18n import T
    from elucida.core import epr_couplings as HFC
    from elucida.formats.calc import parse_epr
    from elucida.tabs import epr_calc as EC
    els, xyz = ["Cu", "N", "H"], [(0, 0, 0), (0, 0, 2.0), (0, 0.9, 2.4)]
    f = EC.write_orca_epr(d / "metal.out", els, xyz, [0.6, 0.3, 0.1], [-300.0, 40.0, 6.0], version="5.0.4", aorb=(0,))
    s = f.read_text(encoding="utf-8")
    tot = next(x for x in s.splitlines() if "A(iso)= -300.0000" in x)
    both = s.replace(tot, " A(Tot)        -50.0000             -60.0000             -250.0000    A(iso)= -120.0000")
    none = "\n".join(x for x in s.splitlines() if "A(iso)=" not in x)
    c = parse_epr(both)
    assert HFC.kind(c) == "iso" and [HFC.couplings(c)[k][1] for k in range(3)] == [-120.0, 40.0, 6.0] and c["fermi"][0][1] == -300.0, c["total"]
    assert abs(c["total"][0][2] / c["fermi"][0][2] - 0.4) < 1e-9
    assert HFC.kind(parse_epr(s)) == "total" and HFC.kind(parse_epr(none)) == "fc" and HFC.couplings(parse_epr(none))[0][1] == -300.0
    one = parse_epr(s.replace(tot, ""))                       # nur ein Kern ohne Gesamtwert: nirgends gemischt
    assert HFC.kind(one) == "fc" and HFC.couplings(one) is one["fermi"]
    try:
        parse_epr(s.replace(tot, tot.replace("-300.0000", "-310.0000")[:-9] + "-310.0000"))
        raise AssertionError("A(iso) is not the mean of A(Tot), but was read")
    except ValueError:
        pass
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("epr")
    t = w.epr_tab
    cp, old = t.calc_pages, t.calc_pages.calc["file"]
    t.st.update(hfc_unit="MHz", hfc_min=1.0, hfc_dipole=False, hfc_signed=True)
    try:
        for name, text, heads, first, said, cap in (
                ("both", both, ["A_iso [MHz]", "A_FC [MHz]"], ["\u2212120.00", "\u2212300.00"], "epr_a_iso",
                 "total isotropic values <i>A</i><sub>iso</sub> including the orbital contribution, in MHz"),
                ("fc", none, ["A_FC [MHz]"], ["\u2212300.00"], "epr_a_fc", "Fermi contact terms <i>A</i><sub>FC</sub>, in MHz")):
            p = d / f"hfc_{name}.out"
            p.write_text(text, encoding="utf-8")
            cp.calc["file"] = str(p)
            c = cp.data()
            assert cp.headers("hfc")[2:-1] == heads and cp.rows("hfc", c)[0][2:-1] == first, (cp.headers("hfc"), cp.rows("hfc", c)[0])
            assert cap in cp.caption("hfc", "1"), cp.caption("hfc", "1")
            assert HFC.METHODS[HFC.kind(c)] in cp.methods_text(), cp.methods_text()
            items = EC.hfc_items(c, [], {}, "MHz", None, 1.0, True)
            assert any(first[0] in i["text"] for i in items), items
            assert T(said).split(",")[0] in cp.said(c), cp.said(c)
            w.show_tab("epr")
            cp.write_csv("hfc", d / f"{name}_hfc.csv")
            lines = (d / f"{name}_hfc.csv").read_text(encoding="utf-8-sig").splitlines()
            assert lines[0].split(",")[2:6] == ["A_iso [MHz]", "A_iso [G]", "A_FC [MHz]", "A_FC [G]"], lines[0]
            assert lines[1].split(",")[2] == ("-120.00000" if name == "both" else "") and lines[1].split(",")[4] == "-300.00000", lines[1]
        script = EC.easyspin_script([("1H", 1, 10.0, ["H3"], None)], kind="iso") + EC.easyspin_script([("1H", 1, 10.0, ["H3"], None)])
        assert "total isotropic values A(iso), including" in script and "no total A(iso) in the output" in script, script
    finally:
        cp.calc["file"] = old
    report.append("EPR of metals: A(iso) next to A(FC), figure, script, caption and CSV use the printed total, never mixed: OK")


def epr_simulation(bench, report, d):
    """Parameter und Feldverschiebung geladener Simulationen in Unterschrift und Methodentext."""
    from elucida.tabs import epr_texts as ET
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("epr")
    t, keep = w.epr_tab, list(w.epr_tab.st["entries"])
    t.st["mode"] = "spectra"
    f, par = d / "sim.txt", d / "sim.m"
    f.write_text("\n".join(f"{300 + 0.5 * k:.2f} {((k - 100) / 20) * 2.718 ** (-((k - 100) / 20) ** 2):.5f}" for k in range(201)) + "\n", encoding="utf-8")
    par.write_text("Sys.S = 1;\nSys.g = [2.0031 2.0027];\nSys.D = [-2997.92458 299.792458];\nSys.lw = 1;\n", encoding="utf-8")
    try:
        e = t._new("sim", str(f))
        e.update(label="Modell", params=str(par))
        own = [x for x in keep if x["kind"] == "iso" and x["visible"]]
        t.st["entries"][:] = [x for x in keep if x not in own] + [e]
        cap, text = t.si_caption("X"), t.methods_text()
        assert ("Simulation parameters: <i>S</i> = 1; <i>g</i> = 2.0031, 2.0027; <i>D</i> = −0.1000 cm<sup>−1</sup>; "
                "|<i>E</i>| = 0.0100 cm<sup>−1</sup>; <i>E</i>/<i>D</i> = 0.100.") in cap and "shifted" not in cap, cap
        assert "Modell: S = 1, g = 2.0031, 2.0027, D = −0.1000 cm-1" in text and "shifted" not in text, text
        e["shift"] = -0.35
        assert "The simulated spectrum was shifted by −0.350 mT along the field axis." in t.si_caption("X"), t.si_caption("X")
        assert "shifted by −0.350 mT" in t.methods_text()
        t.st["entries"] += own                               # neben einer eigenen Simulation: mit Namen
        cap = t.si_caption("X")
        assert own and "Simulation parameters (Modell): <i>S</i>" in cap and "field axis: Modell by −0.350 mT." in cap, cap
        t.st["entries"][:] = [x for x in t.st["entries"] if x not in own]
        e["params"] = None                                   # ohne Datei keine Angabe, die Verschiebung bleibt
        assert "Simulation parameters" not in t.si_caption("X") and "shifted by" in t.si_caption("X")
        t.st["entries"].append(dict(t._new("sim", str(f)), label="Zwei", shift=0.0))
        assert "Simulated spectra were shifted along the field axis: Modell by −0.350 mT." in t.si_caption("X")
        par.write_text("Sys.D = [30 3];\n", encoding="utf-8")                                   # kleine Werte nicht auf 0 runden
        assert ET.parameters(dict(params=str(par))) == [("D", "0.00100 cm-1"), ("|E|", "0.000100 cm-1"), ("E/D", "0.100")], ET.parameters(dict(params=str(par)))
        par.write_text("Sys.S = 5/2;\nSys.g = 2;\nSys.D = [1 0.1]*3e4;\n", encoding="utf-8")       # Ausdruck: nichts raten
        assert ET.parameters(dict(params=str(par))) == [("g", "2.0000")], ET.parameters(dict(params=str(par)))
        e["visible"] = False
        assert "Modell" not in t.si_caption("X")
    finally:
        t.st["entries"][:] = keep
    report.append("EPR simulations: S, g, D, E of the parameter file and the field shift in caption and methods text: OK")


# ---------------------------------------------------------------------------- TD-DFT
def overlay(bench, report, d):
    """Niveau, Spin-Bahn-Kopplung, Gewichte, Verbreiterung und Verschiebung in Unterschrift, Methodentext und Projektvergleich."""
    import numpy as np
    from elucida.app import comparison as CMP
    from elucida.app import demo as DEMO
    from elucida.core import tddft as X
    from elucida.selftest_v210_read import state_table
    from elucida.tabs import epr_calc as EC
    from elucida.tabs import td_texts as TD
    w = bench.win
    assert w.open_project(bench.prj, ask=False, recent=False)
    w.show_tab("overlay")
    t = w.ov_tab
    keep = list(t.st["entries"])

    def calc(name, line, *tables):
        p = DEMO.make_orca_sp(d / f"{name}.out", name, ["C", "O"], [(0.0, 0.0, 0.0), (0.0, 0.0, 1.2)], -99.85, line)
        s = p.read_text(encoding="utf-8")
        end = s.rindex("\n", 0, s.index("****ORCA TERMINATED")) + 1
        p.write_text(s[:end] + "".join(tables) + s[end:], encoding="utf-8", newline="")
        return str(p)
    rows = [(400.0, 0.2), (310.0, 0.05)]
    soc = state_table(rows).replace("         ABSORPTION SPECTRUM", "   SOC CORRECTED ABSORPTION SPECTRUM")
    try:
        t.st["entries"] = []
        t.add_calc([calc("eins", "PBE0 def2-SVP CPCM(THF)", state_table(rows))])
        pump(0.2)
        e = t.st["entries"][0]
        lev = TD.record(t, e)["sources"][0]["level"]
        assert "PBE0" in lev and "def2-SVP" in lev and lev.endswith("(CPCM:THF)"), lev
        cap = t.si_caption("X")
        assert f"Level of theory: {lev}. Calculated spectra: Gaussian broadening with a full width at half maximum of 0.3 eV." in cap, cap
        assert "shifted" not in cap and "spin–orbit" not in cap, cap
        e.update(fwhm=0.25, shift=-0.2)
        cap, text = t.si_caption("X"), t.methods_text()
        assert "of 0.25 eV, shifted by −0.20 eV." in cap, cap
        assert f"TD-DFT at {lev}" in text and "tabulated energies are unshifted" in text and "`" not in text, text
        assert any("(−0.20 eV)" in str(b[1]) for b in t.si_table_blocks("X") if b[0] == "note"), t.si_table_blocks("X")
        # Formel des Textes = gezeichnete Kurve
        lam, eps, _sl, _sh = X.broaden([3.0], [0.1], 0.25)
        sig = 0.25 * X.EV_TO_CM / (2 * np.sqrt(np.log(2)))
        k = int(np.argmin(np.abs(lam - 420)))
        assert abs(eps[k] / (1.306e8 * 0.1 / sig * np.exp(-((1e7 / lam[k] - 3.0 * X.EV_TO_CM) / sig) ** 2)) - 1) < 1e-3
        # zwei Jobs in einer Ausgabe: das Niveau der Rechnung, aus der die Tabelle stammt
        one = Path(calc("j1", "PBE0 def2-SVP", state_table(rows))).read_text(encoding="utf-8")
        p = d / "jobs.out"
        p.write_text(one + Path(calc("j2", "BP86 def2-TZVP")).read_text(encoding="utf-8"), encoding="utf-8", newline="")
        assert TD.level(str(p), None, "TD-DFT", t.cache) == "PBE0/def2-SVP", TD.level(str(p), None, "TD-DFT", t.cache)
        # Gaussian: Anregungen im ersten Job, danach ein eigener Job mit anderem Niveau
        g1, g2 = (EC.write_gaussian_epr(d / f"g{k}.log", ["C", "H"], [(0, 0, 0), (0, 0, 1.1)], [.9, .1], [50., 9.], route=r_, charge=0)
                  for k, r_ in enumerate(("#p td ucam-b3lyp/6-31G(d)", "#p ubp86/def2TZVP")))
        state = " Excited State   1:      2.000-A      3.1000 eV  399.95 nm  f=0.2000  <S**2>=0.750\n"
        g2_ = Path(g2).read_text(encoding="utf-8")
        p = d / "jobs.log"
        p.write_text(Path(g1).read_text(encoding="utf-8") + state + " Link1:  Proceeding to internal job step number  2.\n" + g2_, encoding="utf-8", newline="")
        lv = TD.level(str(p), None, "TD-DFT", t.cache)
        assert lv.lower().startswith("ucam-b3lyp/6-31g(d)"), lv
        # Ausgabe ohne Kopf: kein Niveau behaupten
        p = d / "kopflos.out"
        p.write_text(state_table(rows), encoding="utf-8", newline="")
        t.st["entries"] = []
        t.add_calc([str(p)])
        pump(0.2)
        assert "Level of theory: TD-DFT, not specified further in the output." in t.methods_text() and "Level of theory" not in t.si_caption("X"), t.methods_text()
        t.st["entries"] = [e]
        # Broken Symmetry: gedruckte Multiplizität 3 ist keine; Gegenprobe ohne die Lösung und mit einer im Job davor
        ref = state_table(rows).replace("   1   25000.0", "  0-1A  ->  1-3A    3.099605   25000.0").replace("   2   32258.1", "  0-1A  ->  2-1A    3.999490   32258.1")
        bs = "                                   MS(BS) =   0.0\n"
        marks = [X.parse_tddft(calc(f"bs{k}", "PBE0 def2-SVP", *t_))["mult"] for k, t_ in enumerate(((bs, ref), (ref,), (bs, "INPUT FILE\n", ref)))]
        assert marks == [[None, None], [3, 1], [3, 1]], marks
        # mit und ohne Spin-Bahn-Kopplung, zwei Rechnungen gewichtet, verschiedene Einstellungen
        t.add_calc([calc("zwei", "B3LYP def2-SVP", state_table(rows), soc)])
        pump(0.2)
        two = t.st["entries"][1]
        assert X.tddft_variants(two["file"]) == ["soc", "nosoc"]
        assert TD.record(t, two)["sources"][0]["soc"] == "soc" and ", with spin–orbit coupling (zwei)" in t.si_caption("X"), t.si_caption("X")
        two["variant"] = "nosoc"
        assert ", without spin–orbit coupling (zwei)" in t.si_caption("X") and "; Gaussian broadening" in t.si_caption("X"), t.si_caption("X")
        e["sources"] = [dict(file=e["file"], variant=None, weight=0.6), dict(file=two["file"], variant="soc", weight=0.4)]
        two["visible"] = False
        assert "sum of 0.6 × (" in t.si_caption("X") and "multiplied by the weights" in t.methods_text(), t.si_caption("X")
        # Vergleich im Projekt: dieselben Angaben; alte Datensätze ohne sie behaupten nichts
        r = next(x for x in CMP._ov_entry(w)["entries"] if x["kind"] == "calc")
        assert [s_["weight"] for s_ in r["theory"]] == [0.6, 0.4] and r["theory"][1]["soc"] == "soc", r["theory"]
        assert TD.sentences([("A", dict(sources=None, fwhm=0.3, shift=0.0))]) == "Calculated spectra: Gaussian broadening with a full width at half maximum of 0.3 eV."
        assert any(x[1] == "Calculated absorption spectra" and "0.6 ×" in x[2] for x in w.si_methods_items())
        # ohne Rechnung im Bild: kein Text
        e["visible"] = False
        assert t.methods_text() == "" and "Level of theory" not in t.si_caption("X")
        # 0 eV (Grundzustand auf sich selbst): kein Strich, keine Zeile, kein Abbruch der Tabelle
        zero = calc("null", "PBE0 def2-SVP", state_table(rows).replace("   1   25000.0    400.0   0.200000000", "   1       0.0      0.0   0.000000000"))
        t.st["entries"] = []
        t.add_calc([zero])
        pump(0.2)
        E, f, m = t.calc_data(t.st["entries"][0])
        assert len(E) == len(f) == len(m) == 1 and abs(1239.84198 / E[0] - 310) < 0.1, E
        assert [r_[2] for r_ in t.tdt_table()[0] if r_[1]] == ["4.00"], t.tdt_table()[0]
    finally:
        t.st["entries"] = keep
        t.timer.start()
        pump(0.3)
    report.append("Calculated spectra: level of theory, spin-orbit coupling, weights, broadening and shift stated, text matches the curve, 0 eV rows left out: OK")


def coordinates(report):
    """IRC-Achse und Legende der NICS-Scans."""
    from elucida.tabs import level_texts as LT
    assert LT.nics_where(("plane", 1.02), 1, 1) == "1.0" and LT.nics_where(("normal", 0.0, 3.3), 1, 1) == "0.0 to 3.3 Å"
    assert LT.nics_where(("normal", -3.3, -0.5), 1, 1) == "0.5 to 3.3 Å" and LT.nics_where(("normal", -2.0, 2.0), 1, 1) == "−2.0 to 2.0 Å"
    assert LT.nics_where(("path",), 1, 1) == "" and LT.nics_where(("path",), 2, 2) == "scan 2"
    report.append("NICS scans: the legend names height, range or scan number: OK")


# ---------------------------------------------------------------------------- NMR
def nmr_temperature(bench, report, d):
    """298 K ohne Angabe ist als Annahme gekennzeichnet, bis der Nutzer bestätigt oder ändert oder die Datei sie nennt."""
    from elucida.app.i18n import T
    from elucida.tabs import nmr_temp as NT
    assert NT.assumed({}) and NT.assumed(dict(temp=298.0)) and NT.assumed(dict(temp=298, params={}))
    for s in (dict(temp=298.0, temp_ok=True), dict(temp=273.0), dict(temp=298.0, params=dict(te=298.1))):
        assert not NT.assumed(s), s
    s = dict(temp=298.0)
    assert NT.from_file(s, None) == 298.0 and NT.assumed(s) and NT.from_file(s, 298.0) == 298.0 and not NT.assumed(s)
    from elucida.app import panel as PANEL
    w, was = bench.win, PANEL.BY_SETTING
    assert w.open_project(bench.prj, ask=False, recent=False)
    PANEL.BY_SETTING = False                                  # NMR-Seite der neuen Oberfläche wie in der App
    w.show_tab("nmr")
    w.replace_tab("nmr")
    pump(0.3)
    t = w.nmr_tab
    s = next(x for x in t.spectra() if x.get("source") != "bruker")
    keep = {k: s[k] for k in ("temp", "temp_ok", "params") if k in s}

    def look():
        t.st["current"] = s["uid"]
        t.sync_widgets()
        t.draw_figure()
        pump(0.3)
        return T("nmrt_note").split(",")[0] in t.lbl_notes.text(), not t.row_temp_ok.isHidden()
    try:
        s.update(temp=298.0, params=None)
        s.pop("temp_ok", None)
        assert look() == (True, True), t.lbl_notes.text()
        from elucida.tabs.nmr import caption_html
        assert "298 K" in caption_html(s, t.blocks(), "X") and "temp_ok" not in s       # Ansehen schreibt nichts
        t.ed_solv.setText("CDCl3")                            # anderes Feld geändert: bleibt Annahme
        t.spec_edited()
        assert NT.assumed(s)
        t.lbl_notes.linkActivated.emit("temp")
        assert s["temp_ok"] is True and s["temp"] == 298.0 and look() == (False, False)
        s.pop("temp_ok")
        look()
        t.sp_temp.setValue(300)
        assert s["temp"] == 300 and s["temp_ok"] and look() == (False, False)
        t.sp_temp.setValue(298)
        assert s["temp"] == 298 and not NT.assumed(s)        # eigener Wert, auch wenn er 298 K heißt
    finally:
        for k in ("temp", "temp_ok", "params"):
            s.pop(k, None)
        s.update(keep)
        t.changed()
        PANEL.BY_SETTING = was
        w.replace_tab("nmr")
        pump(0.3)
    report.append("NMR temperature: 298 K without a statement in the file is marked as assumed until confirmed, edited or read: OK")


def run(section, report, out, pub=None):
    b, d = None, Path(out) / "v210_clear_calc"
    d.mkdir(parents=True, exist_ok=True)

    def bench():
        nonlocal b
        b = b or Bench(Path(out) / "v210_clear_calc_win", pub)
        return b
    try:
        with section:
            # v210c: Rechenniveau
            theory_levels(report)
        with section:
            # v210c: Thermochemie
            thermochemistry(report, d)
        with section:
            # v210c: Energieprofil mit Multireferenz
            profile(bench(), report, d)
        with section:
            # v210c: EPR A(iso) und A(FC)
            epr_couplings(bench(), report, d)
        with section:
            # v210c: EPR-Simulation
            epr_simulation(bench(), report, d)
        with section:
            # v210c: TD-DFT-Texte
            overlay(bench(), report, d)
        with section:
            # v210c: IRC und NICS
            coordinates(report)
        with section:
            # v210c: NMR-Temperatur
            nmr_temperature(bench(), report, d)
    finally:
        if b is not None:
            b.close()
