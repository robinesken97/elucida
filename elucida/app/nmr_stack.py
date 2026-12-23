"""elucida/app/nmr_stack.py - Vergleichsart „NMR gestapelt“: 1D-Spektren eines Kerns von mehreren Verbindungen (oder einer
Verbindung unter mehreren Bedingungen) übereinander auf gemeinsamer ppm-Achse.

Gelesen wird nur aus der Projektdatei und den Rohdaten der Verbindung (`nmr_compare.entries`/`spectrum_curve`): dieselbe
Rechnung wie im NMR-Tab, ohne ihn zu bauen, daher nie ein veralteter Stand. Gezeigt werden nur Spektren mit Messpunkten und
bestätigter Phase und Referenz; alles andere nennt ein Hinweis mit Grund. Verschoben oder geglättet wird nichts.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QGroupBox, QWidget

from elucida.app import comparison as CMP
from elucida.app.i18n import T
from elucida.app.style import make_form
from elucida.tabs import base as TABS
from elucida.tabs import nmr_compare as NC

WHY = {"open": "cmp_nmr_open", "raw": "cmp_nmr_raw", "image": "cmp_nmr_image", "scale": "cmp_nmr_scale"}
LINE_W = 0.8


def solvent_math(name):
    """„CDCl3“ -> „CDCl$_{3}$“, „DMSO-d6“ -> „DMSO-$\\mathit{d}$$_{6}$“ für Texte im Bild."""
    from elucida.tabs import nmr as NMR
    s = re.sub(r"\*(\w+)\*", r"$\\mathit{\1}$", NMR.solvent_markup(name))
    return re.sub(r"_\{(\w+)\}", r"$_{\1}$", s)


def conditions(s):
    """(Lösungsmittel, Frequenz in MHz, Temperatur in K) eines Spektrums als Text; unbekannt = ""."""
    from elucida.tabs import nmr as NMR
    return NMR.spec_solvent(s, []), NMR.freq_text(s, []), f"{round(float(s['temp']))}" if s.get("temp") else ""


class NMRStackTab(CMP.CompareTab):
    KIND = "nmr"
    SI_PAGE = True
    LABEL_CARD = True
    X_RANGE = (-1000.0, 1000.0, 2, 0.5)
    XRANGE_TEXT = "nmr_range"
    DEFAULT_STATE = dict(TABS.COMMON_DEFAULTS, x_min=0.0, x_max=9.0, ymax=0.0, members=[], nucleus="", stack_gap=1.1,
                         solvent=False, freq=False, temp=False, structures=False, struct_color=True, struct_w=0.0)
    CHECKS = ("solvent", "freq", "temp", "structures", "struct_color")
    _screen = False                      # zeichnet gerade die Vorschau (ausgedünnt); Export und SI: alle Punkte

    # -- Karten ----------------------------------------------------------------------------------------------------------
    def nuclei(self):
        """Kerne, von denen es im Projekt Spektren mit Messpunkten gibt (¹H, ¹³C, dann nach Massenzahl)."""
        from elucida.tabs import nmr as NMR
        return sorted({NC.nucleus(s) for m in self.members() for s in CMP.nmr_specs(self.page.records[m["dir"]])} - {""},
                      key=NMR.nuc_rank)

    def build_controls(self):
        if not self.st["nucleus"]:                           # neuer Vergleich: erster vorhandener Kern
            self.st["nucleus"] = next(iter(self.nuclei()), "")
        super().build_controls()

    def kind_controls(self):
        from elucida.core import nmr_nuclei as NN
        st = self.st
        self.det = QGroupBox(T("cmp_member"))
        f = make_form(self.det)
        self.cmb_spec = QComboBox()
        self.cmb_spec.setToolTip(T("cmp_nmr_spec_tip"))
        self.cmb_spec.currentIndexChanged.connect(self.detail_changed)
        f.addRow(T("cmp_measurement"), self.cmb_spec)
        self.lv.addWidget(self.det)
        g = QGroupBox(T("cv_display"))
        f = make_form(g)
        self.cmb_nuc = QComboBox()
        self.cmb_nuc.setToolTip(T("cmp_nmr_nucleus_tip"))
        for n in dict.fromkeys(self.nuclei() + ([st["nucleus"]] if st["nucleus"] else [])):
            self.cmb_nuc.addItem(NN.sup(n), n)
        self.cmb_nuc.setCurrentIndex(max(0, self.cmb_nuc.findData(st["nucleus"])))
        self.cmb_nuc.currentIndexChanged.connect(self.nucleus_changed)
        f.addRow(T("cmp_nmr_nucleus"), self.cmb_nuc)
        self.sp_gap = QDoubleSpinBox(decimals=2, minimum=0.0, maximum=5.0, singleStep=0.1, value=st["stack_gap"])
        self.sp_gap.setToolTip(T("cmp_nmr_gap_tip"))
        self.sp_gap.valueChanged.connect(self.changed)
        f.addRow(T("cmp_gap"), self.sp_gap)
        self.sp_struct_w = self.struct_size_spin()
        self.cb = {}
        for key in self.CHECKS:
            cb = QCheckBox(T(("cmp_" if key.startswith("struct") else "cmp_nmr_") + key))
            cb.setChecked(bool(st[key]))
            cb.toggled.connect(self.changed)
            f.addRow(cb)
            self.cb[key] = cb
        f.addRow(T("cmp_struct_size"), self.sp_struct_w)
        self.sp_struct_w.valueChanged.connect(self.changed)
        self.lv.addWidget(g)

    def collect(self):
        self.st.update(stack_gap=self.sp_gap.value(), struct_w=self.sp_struct_w.value(),
                       **{k: cb.isChecked() for k, cb in self.cb.items()})

    def nucleus_changed(self, *_):
        if self._loading or not self.cmb_nuc.currentData():
            return
        self.st["nucleus"] = self.cmb_nuc.currentData()
        self.pin()
        self.fill_members()                                  # Stand und Auswahl gelten je Kern
        self.changed()

    def axis_slot(self, k):
        return (("_" + self.st["nucleus"], 1.0) if k == "x" and self.st["nucleus"] else super().axis_slot(k))   # eigener Bereich je Kern

    field_kind = axis_slot

    # -- Spektrum je Zeile ------------------------------------------------------------------------------------------------
    def spectrum(self, rec, m):
        """Gewähltes Spektrum der Zeile, sonst das nächste noch nicht gezeigte (bestätigte zuerst)."""
        nuc = self.st["nucleus"]
        specs = CMP.nmr_specs(rec, nuc)
        own = next((s for s in specs if s["uid"] == (m.get("nmr") or {}).get(nuc)), None)
        if own is not None or not specs:
            return own
        same = [x for x in self.st["members"] if x["dir"] == m["dir"]]
        used = {(x.get("nmr") or {}).get(nuc) for x in same}
        free = sorted((s for s in specs if s["uid"] not in used), key=lambda s: NC.why_not(s) is not None) or specs
        auto = [x for x in same if (x.get("nmr") or {}).get(nuc) not in {s["uid"] for s in specs}]
        return free[min(auto.index(m) if m in auto else 0, len(free) - 1)]

    def pin(self):
        """Steht eine Verbindung mehrmals da, ihre Spektren festschreiben: Umordnen darf sie nicht vertauschen."""
        nuc = self.st["nucleus"]
        for m in self.members():
            s = self.spectrum(self.page.records[m["dir"]], m) if self._dup(m) else None
            if s is not None:
                m["nmr"] = dict(m.get("nmr") or {}, **{nuc: s["uid"]})

    def add_measurement(self):
        m = self.current_member()
        if m is None:
            return
        s = self.spectrum(self.page.records[m["dir"]], m)
        if s is not None:
            m["nmr"] = dict(m.get("nmr") or {}, **{self.st["nucleus"]: s["uid"]})
        super().add_measurement()
        self.current_member().pop("nmr", None)               # die neue Zeile: das nächste noch nicht gezeigte Spektrum
        self.pin()
        self.fill_members()

    def measurement_text(self, rec, s):
        """Kurztext eines Spektrums: die Angaben, die es von den anderen dieses Kerns unterscheiden, sonst sein Ordner."""
        mine, rest = conditions(s), [conditions(x) for x in CMP.nmr_specs(rec, self.st["nucleus"]) if x["uid"] != s["uid"]]
        parts = [mine[i] + unit for i, unit in ((2, " K"), (0, ""), (1, " MHz")) if mine[i] and any(r[i] != mine[i] for r in rest)]
        return ", ".join(parts) or Path(s.get("bruker") or "").name

    def measurement_of(self, m, rec):
        s = self.spectrum(rec, m)
        return "" if s is None else self.measurement_text(rec, s)

    def none_text(self, m):
        """Nur Bilder aus MNova oder ein nicht gewählter FID: der Grund statt „keine Daten“."""
        rec, nuc = self.page.records[m["dir"]], self.st["nucleus"]
        why = {NC.why_not(s) for s in rec.get("nmr1d") or () if nuc in ("", NC.nucleus(s))}
        return T("cmp_nmr_none_raw" if "raw" in why else "cmp_nmr_none_image") if why else super().none_text(m)

    def show_member(self):
        if not hasattr(self, "cmb_spec"):
            return
        m = self.current_member()
        self._loading = True
        self.cmb_spec.clear()
        rec = self.page.records[m["dir"]] if m else None
        for s in CMP.nmr_specs(rec, self.st["nucleus"]) if rec else ():
            what, folder = self.measurement_text(rec, s), Path(s.get("bruker") or "").name
            self.cmb_spec.addItem((what if what == folder else f"{what}, {folder}")
                                  + (f" ({T('cmp_nmr_unconfirmed')})" if NC.why_not(s) else ""), s["uid"])
        s = self.spectrum(rec, m) if rec else None
        if s is not None:
            self.cmb_spec.setCurrentIndex(max(0, self.cmb_spec.findData(s["uid"])))
        self.det.setEnabled(s is not None)
        self._loading = False

    def detail_changed(self, *_):
        m = self.current_member()
        if self._loading or m is None:
            return
        if self.cmb_spec.currentData() is not None:
            m["nmr"] = dict(m.get("nmr") or {}, **{self.st["nucleus"]: self.cmb_spec.currentData()})
            self.fill_members()
        self.timer.start()

    # -- Bild ---------------------------------------------------------------------------------------------------------------
    def rows(self):
        """-> ([(Mitglied, Verbindung, Spektrum, Kurve)], {Hinweis-Schlüssel: [Namen]}, [Lesefehler])."""
        from elucida.tabs import nmr as NMR
        rows, out, errors, scale0 = [], {}, [], None
        nuc = self.st["nucleus"]
        for m in self.drawn():
            rec = self.rec(m)
            s = self.spectrum(rec, m)
            if s is None:                                    # nur Bilder: ablehnen und sagen, warum
                why = {NC.why_not(x) for x in rec.get("nmr1d") or () if NC.nucleus(x) == nuc or not nuc}
                why = "raw" if "raw" in why else next(iter(why), None)
            else:
                why = NC.why_not(s)
            if why is None and s is not None:
                scale = NMR.own_scale(s)                     # ¹⁵N: zwei übliche Skalen, nie auf einer Achse
                if scale0 is not None and scale != scale0:
                    why = "scale"
                else:
                    try:
                        c = NC.spectrum_curve(s, self.main.extra_cache)
                    except (OSError, ValueError) as ex:
                        errors.append(f"{rec['name']}: {ex}")
                        continue
                    scale0 = scale
                    rows.append((m, rec, s, c))
            if why:
                out.setdefault(WHY[why], []).append(rec["name"])
        return rows, out, errors

    def tag(self, rec, s):
        """Beschriftung einer Kurve: Name, darunter wahlweise Lösungsmittel, Frequenz und Temperatur."""
        solv, mhz, temp = conditions(s)
        st = self.st
        more = [t for on, t in ((st["solvent"], solvent_math(solv) if solv else ""), (st["freq"], mhz and mhz + " MHz"),
                                (st["temp"], temp and temp + " K")) if on and t and t not in rec["name"]]
        return rec["name"] + ("\n" + ", ".join(more) if more else "")

    def shown_xlim(self, curves):
        """Gezeigter Bereich (links, rechts), fallend: Zusammenstellung, eigener Achsenbereich, alte Felder, automatisch."""
        own = self.panel.get("xlim") or self.axes_own().get("x")
        if own:
            return max(own), min(own)
        if not self.st["x_auto"]:
            return max(self.st["x_min"], self.st["x_max"]), min(self.st["x_min"], self.st["x_max"])
        return NC.stack_xlim(self.st["nucleus"], curves)

    def _build(self, fig):
        self._screen = fig is not None and isinstance(fig.canvas, QWidget)
        try:
            return super()._build(fig)
        finally:
            self._screen = False

    def told(self, out, errors):
        """Nicht gezeigte Spektren mit Grund unter das Bild; beim Export auch in dessen Meldung."""
        for text in [T(k, names=", ".join(dict.fromkeys(names))) for k, names in out.items()] + errors:
            self.add_note(text)
            if not self._screen:
                self.main.skip_part(text, part=T("cmp_kind_nmr"), withheld=True)

    def figure_spec(self):
        from elucida.tabs.nmr_view import nucleus_axis_label
        st = self.st
        cfg = self.base_cfg()
        rows, out, errors = self.rows()
        self.told(out, errors)
        if not rows:
            return None
        lim = self.shown_xlim([r[3] for r in rows])
        data = []
        for m, rec, s, c in rows:
            at = (c["x"] >= lim[1]) & (c["x"] <= lim[0])
            if at.any():
                data.append((m, rec, s, c, float(c["y"][at].max()), float(c["y"][at].min())))
            else:
                self.add_note(T("cmp_nmr_outside", name=rec["name"]))
        if not data:
            return None
        step = st["stack_gap"] * (max(d[4] for d in data) or 1.0)
        n, curves, ticks, traces = len(data), [], [], []
        lo, hi = [], []
        for k, (m, rec, s, c, top, low) in enumerate(data):
            off = (n - 1 - k) * step
            x, y = NC.thin(c["x"], c["y"], lim) if self._screen else (c["x"], c["y"])
            tag = self.tag(rec, s)
            curves.append({"member": m["key"], "x": x, "y": y + off, "val": y, "color": m["color"], "ls": self.dash(m), "lw": LINE_W,
                           "label": tag.replace("\n", ", ")})
            ticks.append((off, tag, m["color"]))
            traces.append((m, rec, x, y + off))
            lo.append(off + low)
            hi.append(off + top)
        span = (max(hi) - min(lo)) or 1.0
        cfg["xlim"] = [lim[0], lim[1]]
        cfg["ylim"] = [min(lo) - 0.03 * span, max(hi) + 0.05 * span]
        if st["ymax"] > 0:
            cfg["ylim"][1] = st["ymax"]
        cfg["xlabel"] = nucleus_axis_label(st["nucleus"]).replace("δ", "$\\mathcal{δ}$")   # steil wie im NMR-Tab
        cfg["y_axis"], cfg["ylabel"] = "no_numbers" if cfg["frame"] else "off", "intensity [arb. u.]"
        if step > 0 or n == 1:                               # Namen neben den Grundlinien, übereinandergelegt als Legende
            cfg["legend"], cfg["right_ticks"] = False, ticks
        else:
            cfg["legend"], cfg["legend_beside"] = True, True
        cfg["images"] = self.struct_images(cfg, traces)
        return cfg, curves, [], []

    def hover_text(self, x, val, name):
        return f"δ {x:.3f} ppm" + (f"  ·  {name}" if name else "")

    # -- Texte ----------------------------------------------------------------------------------------------------------------
    def si_caption(self, name):
        """„Stacked ¹H NMR spectra of A and B (from top to bottom; 500 MHz, CDCl₃, 298 K).“ nur aus den Angaben der Spektren:
        gleiche einmal, verschiedene je Verbindung."""
        from elucida.tabs import nmr as NMR
        from elucida.tabs import xray as XRAY
        rows = CMP._quiet(self.rows)[0]
        if not rows:
            return ""
        names = [rec["name"] for _m, rec, _s, _c in rows]
        cond = [conditions(s) for *_x, s, _c in rows]
        temps = [c[2] for c in cond]
        one = len(rows) > 1 and len({m["dir"] for m, *_r in rows}) == 1 and not any(m.get("title") for m, *_r in rows) \
            and all(temps) and len(set(temps)) == len(temps)  # eine Verbindung bei mehreren Temperaturen
        parts = [CMP._per_compound(list(zip(names, (c[1] for c in cond))), lambda v: v + " MHz"),
                 CMP._per_compound(list(zip(names, (c[0] for c in cond))), lambda v: XRAY.to_html(NMR.solvent_markup(v))),
                 "" if one else CMP._per_compound(list(zip(names, temps)), lambda v: v + " K")]
        head = "Stacked " if self.st["stack_gap"] > 0 and len(rows) > 1 else ""
        nuc = XRAY.to_html(NMR.nuc_markup(self.st["nucleus"]))
        h = f"{head}{nuc} NMR spectr{'a' if len(rows) > 1 else 'um'} of "
        h += f"{CMP._join_names([self.page.records[rows[0][0]['dir']]['name']])} at {', '.join(temps[:-1])} and {temps[-1]} K" if one \
            else CMP._join_names(names)
        inside = "; ".join(x for x in ("from top to bottom" if head else "", ", ".join(p for p in parts if p)) if x)
        h += f" ({inside})" if inside else ""
        nominal = [n for n, r in zip(names, rows) if r[2]["proc"].get("ref_src") == "nominal"]
        if nominal:
            h += "; the chemical shift axis " + ("" if len(nominal) == len(names) else f"of {CMP._join_names(nominal)} ") \
                + "is not referenced (nominal axis of the spectrometer)"
        return h + "."
