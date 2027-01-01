"""elucida/core/epr_couplings.py - welcher isotrope Wert einer berechneten Hyperfeinkopplung gilt: A(iso) des Gesamttensors, wenn die
Ausgabe ihn für alle Kerne druckt (ORCA: mit Spin-Bahn-Beitrag A(ORB), an Metallen groß), sonst der Fermi-Kontakt-Term A(FC)."""
from __future__ import annotations

CAPTION = {"iso": "total isotropic values <i>A</i><sub>iso</sub> including the orbital contribution",
           "total": "total isotropic values <i>A</i><sub>iso</sub>, here equal to the Fermi contact terms",
           "fc": "Fermi contact terms <i>A</i><sub>FC</sub>"}
METHODS = {"iso": "total isotropic values A(iso) including the orbital contribution",
           "total": "total isotropic values A(iso), here equal to the Fermi contact terms", "fc": "Fermi contact terms"}


def has_total(d):
    """A(iso) für jeden Kern gedruckt? Sonst gilt überall A(FC): nie beides gemischt."""
    return bool(d["fermi"]) and set(d["fermi"]) <= set(d.get("total") or {})


def couplings(d) -> dict:
    """{Atomindex: (Isotop, MHz, Gauss)} der geltenden Werte, gleiche Form wie d["fermi"]."""
    return d["total"] if has_total(d) else d["fermi"]


def kind(d):
    """„iso“: A(iso) mit Spin-Bahn-Beitrag mindestens eines Kerns; „total“: A(iso) gedruckt, überall gleich A(FC); „fc“: nur A(FC)."""
    if not has_total(d):
        return "fc"
    return "iso" if any(abs(d["total"][k][1] - f[1]) > 5e-4 for k, f in d["fermi"].items()) else "total"
