"""Konformere einer Stufe (core/conformers.py): tiefstes G, Boltzmann-Summe, Prüfungen. Alle Zahlen erfunden."""
import math
import unittest
from decimal import Decimal as D

from elucida.core import conformers as K

KB_EH = 1.380649e-23 / 4.3597447222060e-18         # Boltzmann-Konstante in Eh/K (CODATA 2018), unabhängig von composite.R_GAS


def conf(name, G, shift=0.0, **kw):
    c = dict(name=name, G=None if G is None else D(G), E=D(G or "0") - D("0.05"), T="298.15", P="1.00", level="B3LYP/def2-SVP",
             els=["C", "O", "H"], xyz=[[0, 0, 0], [0, 0, 1.2 + shift], [1.0, 0, -0.5]], charge=0, mult=1, g=1, n_imag=0)
    c.update(kw)
    return c


def codes(r, level="error"):
    return [i["code"] for i in r["issues"] if i["level"] == level]


class Conformers(unittest.TestCase):
    def test_boltzmann_against_floats(self):
        gs = ["-232.100000", "-232.098500", "-232.097000"]
        for T in ("298.15", "353.15"):
            cs = [conf(str(i), g, 0.1 * i, T=T) for i, g in enumerate(gs)]
            r = K.combine("boltzmann", cs)
            rt = KB_EH * float(T)
            rel = [float(D(g) - D(gs[0])) for g in gs]
            want = -rt * math.log(sum(math.exp(-x / rt) for x in rel))
            self.assertAlmostEqual(float(r["value"] - D(gs[0])), want, delta=1e-12)
            z = sum(math.exp(-x / rt) for x in rel)
            for w, x in zip(r["weights"], rel):
                self.assertAlmostEqual(float(w), math.exp(-x / rt) / z, places=9)
            self.assertLess(r["value"], D(gs[0]))              # die Summe liegt nie über dem tiefsten G

    def test_two_equal_energies_give_rt_ln2(self):
        r = K.combine("boltzmann", [conf("a", "-100.0"), conf("b", "-100.0", 0.3)])
        self.assertAlmostEqual(float(r["value"] + 100), -KB_EH * 298.15 * math.log(2), delta=1e-12)

    def test_degeneracy_only_as_entered(self):
        a = K.combine("boltzmann", [conf("a", "-100.0"), conf("b", "-99.999", 0.3)])
        b = K.combine("boltzmann", [conf("a", "-100.0", g=2), conf("b", "-99.999", 0.3)])
        rt = KB_EH * 298.15
        self.assertAlmostEqual(float(b["value"] + 100), -rt * math.log(2 + math.exp(-0.001 / rt)), delta=1e-12)
        self.assertLess(b["value"], a["value"])

    def test_lowest_is_exact(self):
        r = K.combine("lowest", [conf("a", "-100.123456"), conf("b", "-100.123457", 0.3)])
        self.assertEqual((r["value"], r["best"], r["issues"]), (D("-100.123457"), 1, []))

    def test_one_conformer_changes_nothing(self):
        for mode in K.MODES:
            self.assertEqual(K.combine(mode, [conf("a", "-100.123456")])["value"], D("-100.123456"))

    def test_refused(self):
        a = conf("a", "-100.0")
        for kw, code in ((dict(T="300.00"), "temperature"), (dict(P="2.00"), "pressure"), (dict(level="PBE/def2-SVP"), "level"),
                         (dict(charge=1), "charge"), (dict(mult=3), "mult"), (dict(els=["C", "S", "H"]), "atoms")):
            for mode in K.MODES:
                r = K.combine(mode, [a, conf("b", "-99.99", 0.3, **kw)])
                self.assertEqual((r["value"], codes(r)), (None, [code]), kw)
        r = K.combine("boltzmann", [a, conf("b", None, 0.3)])
        self.assertEqual((r["value"], codes(r)), (None, ["no_G"]))
        r = K.combine("boltzmann", [a, conf("b", "-99.9", 0.3)], kind="H")
        self.assertEqual((r["value"], codes(r)), (None, ["only_G"]))
        r = K.combine("boltzmann", [a, conf("b", "-100.0")])      # dieselbe Geometrie zweimal
        self.assertEqual((r["value"], codes(r)), (None, ["same"]))

    def test_same_number_written_differently(self):
        self.assertEqual(K.combine("boltzmann", [conf("a", "-100.0"), conf("b", "-99.99", 0.3, T="298.150", P="1.0")])["issues"], [])

    def test_isomers_are_reported(self):
        r = K.combine("lowest", [conf("a", "-100.0", graph="CO"), conf("b", "-99.99", 0.3, graph="OC=")])
        self.assertEqual((r["value"], codes(r, "warn")), (D("-100.0"), ["bonds"]))
        self.assertEqual(K.combine("lowest", [conf("a", "-100.0", graph="CO"), conf("b", "-99.99", 0.3)])["issues"], [])

    def test_different_imaginary_modes_warn(self):
        r = K.combine("lowest", [conf("a", "-100.0"), conf("b", "-99.99", 0.3, n_imag=1)])
        self.assertEqual((r["value"], codes(r, "warn")), (D("-100.0"), ["n_imag"]))


if __name__ == "__main__":
    unittest.main()
