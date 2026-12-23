"""Zusammengesetzte Energien (core/composite.py): Summe, Einheiten, Prüfungen. Alle Zahlen erfunden."""
import math
import unittest
from decimal import Decimal as D

from elucida.core import composite as C

XYZ = [[0.0, 0.0, 0.0], [0.0, 0.0, 1.2], [1.0, 0.0, -0.5]]


def src(file="opt.out", energy="-100.123456789012", solv=None, level="B3LYP/def2-SVP", els=("C", "O", "H"), xyz=XYZ, **kw):
    s = dict(file=file, energy=energy, thermo=dict(E_el="-100.12345679", H="-100.02345678", G="-100.05345678", ZPE="0.09000001",
                                                   T="298.15", P="1.00"),
             charge=0, mult=1, els=list(els), xyz=xyz, normal=True, mr=False, opt_ok=True, solv=solv, base=level,
             level=level + (f"({solv[0]}:{solv[1]})" if solv else ""))
    s.update(kw)
    return s


def codes(r, level=None):
    return [i["code"] for i in r["issues"] if level in (None, i["level"])]


def moved(d):
    return [XYZ[0], [0.0, 0.0, 1.2 + d], XYZ[2]]


class Composite(unittest.TestCase):
    def one(self, eq, hand=None, **files):
        return C.evaluate(eq, dict(uid="a", name="A", files=files, hand=hand or {}))

    def test_single_point_plus_correction(self):
        opt, sp = src(), src("sp.out", "-100.500000000001", level="CC/TZ")
        r = self.one(C.new_equation(), freq=opt, sp=sp)
        self.assertEqual(r["value"], D("-100.500000000001") + D("-100.05345678") - D("-100.12345679"))
        self.assertEqual([a["text"] for a in r["addends"]], ["-100.500000000001", "0.07000001"])
        self.assertEqual((C.total_text(r), r["issues"]), ("-100.42999999", []))
        r = self.one(C.new_equation(kind="H"), freq=opt, sp=sp)
        self.assertEqual(r["addends"][1]["text"], "0.10000001")
        self.assertEqual(self.one(C.new_equation(kind="E"), freq=opt, sp=sp)["value"], D("-100.500000000001"))

    def test_missing_part_gives_no_value(self):
        eq = C.new_equation("solv")
        r = self.one(eq, freq=src(), sp=src("sp"), sol=src("s", solv=("SMD", "thf")))
        self.assertIsNone(r["value"])
        self.assertIsNone(r["solv"])
        self.assertEqual((codes(r), C.total_text(r)), (["missing"], ""))
        no_freq = src(thermo=dict(E_el="-1.0"))
        self.assertEqual(codes(self.one(C.new_equation(), freq=no_freq, sp=src("sp"))), ["quantity"])
        self.assertIsNone(self.one(C.new_equation("own"), freq=src())["value"])       # Gleichung ohne Summanden

    def test_solution_minus_gas(self):
        eq = C.new_equation("solv")
        f = dict(freq=src(), sp=src("sp", "-101.0", level="CC/TZ"), sol=src("s", "-100.150000000000", solv=("SMD", "thf")),
                 gas=src("g", "-100.140000000000"))
        r = self.one(eq, **f)
        self.assertEqual(r["solv"], D("-0.01"))
        self.assertEqual(r["value"], D("-101.0") + D("0.07000001") - D("0.01"))
        self.assertTrue(C.full_solvation([dict(files=f)]))
        self.assertFalse(C.full_solvation([dict(files=dict(sol=src(solv=("CPCM", "thf"))))]))
        self.assertEqual(self.one(eq, **dict(f, sp=f["freq"], gas=f["freq"]))["issues"], [])   # Gasphasen-Opt für alles

    def test_solvent_is_never_counted_twice(self):
        smd = ("SMD", "thf")
        f = dict(freq=src(), sp=src("sp", solv=smd), sol=src("s", solv=smd), gas=src("g"))
        r = self.one(C.new_equation("solv"), **f)
        self.assertEqual((r["value"], codes(r)), (None, ["double_solvent"]))
        self.assertEqual(codes(self.one(C.new_equation("solv"), **dict(f, sp=src("sp"), gas=src("g", solv=smd)))),
                         ["solvent_in_gas"])
        self.assertEqual(codes(self.one(C.new_equation("solv"), **dict(f, sp=src("sp"), sol=src("s")))), ["no_solvent"])
        r = self.one(C.new_equation(), freq=src(solv=smd), sp=src("sp"))
        self.assertEqual((codes(r, "warn"), r["value"] is None), (["solvent_lost"], False))
        eq = C.new_equation()
        eq["extra"] = [dict(id="x1", src="hand", name="ΔG_solv", unit="kcal", origin="lab book")]
        r = self.one(eq, {"x1": "-3.0"}, freq=src(solv=smd), sp=src("sp"))
        self.assertEqual(codes(r), [])                                               # Handwert trägt das Lösungsmittel
        self.assertEqual(codes(self.one(eq, {"x1": "-3.0"}, freq=src(), sp=src("sp", solv=smd))), ["double_solvent_hand"])

    def test_wrong_calculations(self):
        ok = src()
        for bad, code in ((src("x", els=("C", "O", "Cl")), "atoms"), (src("x", charge=1), "charge"), (src("x", mult=3), "mult"),
                          (src("x", normal=False), "aborted"), (src("x", mr=True), "mr"), (src("x", None), "quantity")):
            r = self.one(C.new_equation(), freq=ok, sp=bad)
            self.assertEqual((r["value"], codes(r)), (None, [code]))
        for bad, code in ((src("x", xyz=moved(0.05)), "geometry"), (src("x", els=("O", "C", "H")), "order")):
            r = self.one(C.new_equation(), freq=ok, sp=bad)
            self.assertEqual((r["value"] is None, codes(r, "warn")), (False, [code]))

    def test_geometry_ignores_orientation(self):
        c, s = math.cos(0.7), math.sin(0.7)
        turned = [[c * x - s * y + 3, s * x + c * y, z - 1] for x, y, z in XYZ]
        self.assertTrue(C.same_geometry(src(), src(xyz=turned)))
        self.assertFalse(C.same_geometry(src(), src(xyz=moved(0.021))))

    def test_hand_values(self):
        eq = C.new_equation("own")
        eq["extra"] = [dict(id="x1", src="calc", qty="G"), dict(id="x2", src="hand", name="conformers", unit="kcal", origin="")]
        f = dict(freq=src(), x1=src())
        r = self.one(eq, {"x2": "−0,5"}, **f)
        self.assertEqual((r["value"], codes(r)), (None, ["origin"]))                 # ohne Herkunft kein Wert
        eq["extra"][1]["origin"] = "conformer search"
        r = self.one(eq, {"x2": "−0,5"}, **f)
        self.assertAlmostEqual(float(r["value"]), -100.05345678 - 0.5 / 627.5094740631, 12)
        a = r["addends"][1]
        self.assertEqual((a["hand"], a["text"], a["unit"]), (True, "-0.5", "kcal"))
        self.assertEqual(codes(self.one(eq, {"x2": "abc"}, **f)), ["hand_missing"])

    def test_units(self):
        self.assertAlmostEqual(float(C.convert(D(1), "Eh", "kJ")), 2625.4996394799, 9)
        self.assertEqual(C.convert(C.convert(D("1.89"), "kcal"), "Eh", "kcal").quantize(D("1e-20")), D("1.89").quantize(D("1e-20")))

    def test_standard_state(self):
        self.assertEqual(f"{C.convert(C.standard_state('298.15'), 'Eh', 'kcal'):.2f}", "1.89")
        self.assertEqual(f"{C.convert(C.standard_state('353.15'), 'Eh', 'kcal'):.2f}", "2.36")
        eq = dict(C.new_equation(), std=True)
        base = self.one(C.new_equation(), freq=src(), sp=src("sp"))
        r = self.one(eq, freq=src(), sp=src("sp"))
        self.assertAlmostEqual(float(r["value"] - base["value"]) * 627.5094740631, 1.894, 3)
        self.assertFalse(C.new_equation()["std"])
        hot = src(thermo=dict(src()["thermo"], P="2.00"))
        self.assertEqual(codes(self.one(eq, freq=hot, sp=src("sp"))), ["pressure"])
        self.assertEqual(len(C.terms(dict(eq, kind="E"))), 1)                        # nur für G

    def test_across_species(self):
        def sp(name, **f):
            return dict(uid=name, name=name, files=f)
        eq = C.new_equation("solv")
        a = sp("A", freq=src(), sp=src(level="CC/TZ"), sol=src(solv=("SMD", "thf")), gas=src())
        self.assertEqual(C.check_all(eq, [a, a]), [])
        b = sp("B", freq=src(thermo=dict(src()["thermo"], T="350.00")), sp=src(level="CC/QZ"), sol=src(solv=("SMD", "water")),
               gas=src(level="PBE/SV"))
        got = C.check_all(eq, [a, b])
        self.assertEqual([(i["code"], i.get("role")) for i in got],
                         [("levels", "sp"), ("levels", "sol"), ("levels", "gas"), ("pair_level", None), ("conditions", None)])

    def test_assign_by_content(self):
        eq, ref = C.new_equation("solv"), src("opt")
        sp, sol, gas = src("1", level="CC/TZ"), src("2", solv=("SMD", "thf")), src("3")
        other = src("4", xyz=moved(0.3))
        got = C.assign(eq, ref, [ref, sp, sol, gas, other])
        self.assertEqual({k: v["file"] for k, v in got.items()}, {"sp": "1", "sol": "2", "gas": "3"})
        self.assertIs(C.assign(eq, ref, [sp, sol])["gas"], ref)                       # Opt ist schon die Gasphasenrechnung
        self.assertEqual(C.assign(C.new_equation(), ref, [sp, gas]), {})             # zwei Möglichkeiten: nichts raten

    def test_equation_text(self):
        self.assertEqual(C.equation_markup(C.new_equation("solv")),
                         "*G*(solution) = *E*(single point) + [*G* − *E*_{el}](opt/freq) + [*E*(solution) − *E*(gas phase)]")
        eq = C.new_equation("own")
        eq["extra"] = [dict(id="a", src="hand", name="x_1", factor="-0.5", origin="y")]
        self.assertEqual(C.equation_markup(eq), "*G* = −0.5 x\\_1")
        self.assertEqual(C.equation_markup(C.new_equation("own")), "*G* = …")


if __name__ == "__main__":
    unittest.main()