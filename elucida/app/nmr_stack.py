"""elucida/app/nmr_stack.py - Vergleichsart „NMR gestapelt“: 1D-Spektren eines Kerns von mehreren Verbindungen (oder einer
Verbindung unter mehreren Bedingungen) übereinander auf gemeinsamer ppm-Achse.

Gelesen wird nur aus der Projektdatei und den Rohdaten der Verbindung (`nmr_compare.entries`/`spectrum_curve`): dieselbe
Rechnung wie im NMR-Tab, ohne ihn zu bauen, daher nie ein veralteter Stand. Gezeigt werden nur Spektren mit Messpunkten und
bestätigter Phase und Referenz; alles andere nennt ein Hinweis mit Grund. Verschoben oder geglättet wird nichts; die
einzige Umrechnung ist ein Faktor je Spektrum (Skalierung, eigener Faktor), er steht in Unterschrift, Methodentext und CSV.
"""
from __future__ import annotations

import copy
import re
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QGroupBox, QHBoxLayout, QLabel, QWidget

from elucida.app import comparison as CMP
from elucida.app.i18n import T
from elucida.app.style import make_form
from elucida.core import broken_axis as BRK
from elucida.core import tables as TBL
from elucida.tabs import base as TABS
from elucida.tabs import nmr_compare as NC

WHY = {"open": "cmp_nmr_open", "raw": "cmp_nmr_raw", "image": "cmp_nmr_image", "scale": "cmp_nmr_skala"}
LINE_W = 0.8


def solvent_math(name):
    """„CDCl3“ -> „CDCl$_{3}$“, „DMSO-d6“ -> „DMSO-$\\mathit{d}$$_{6}$“ für Texte im Bild."""
    from elucida.tabs import nmr as NMR
    s = re.sub(r"\*(\w+)\*", r"$\\mathit{\1}$", NMR.solvent_markup(name))
    return re.sub(r"_\{(\w+)\}", r"$_{\1}$", s)


def power(v):
    """„3.142e-09“ -> „3.142 × 10⁻⁹“."""
    a, _, b = f"{v:.4g}".partition("e")
    return a + (" × 10" + str(int(b)).translate(str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")) if b else "")


def ppm(v, d=2):
    return f"{v + 0.0:.{d}f}".replace("-", "−")


def spans(parts):
    """„9.00–6.00 and 4.00–2.00“."""
    names = [f"{ppm(max(p))}–{ppm(min(p))}" for p in parts]
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]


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
                         scale=True, scale_skip=True, solvent=False, freq=False, temp=False, structures=False, struct_color=True, struct_w=0.0)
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
        self.sp_factor = QDoubleSpinBox(decimals=3, minimum=0.001, maximum=1e6, singleStep=0.1, value=1.0)
        self.sp_factor.setToolTip(T("cmp_nmr_factor_tip"))
        self.sp_factor.valueChanged.connect(self.detail_changed)
        f.addRow(T("cmp_factor"), self.sp_factor)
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
        self.cb = {}
        self._check(f, "scale")
        self.cb["scale"].setToolTip(T("cmp_nmr_scale_tip"))
        self.row_scale = QHBoxLayout()                       # Bereich, dessen höchstes Signal zählt: auto = gezeigter Bereich
        self.cb_sauto = QCheckBox(T("auto"))
        lo, hi, dec, step = self.X_RANGE
        self.sp_sfrom, self.sp_sto = (QDoubleSpinBox(decimals=dec, minimum=lo, maximum=hi, singleStep=step) for _ in "ab")
        for w in (self.cb_sauto, self.sp_sfrom, QLabel("–"), self.sp_sto):
            self.row_scale.addWidget(w)
            w.setToolTip(T("cmp_nmr_scale_range_tip"))
        self.scale_fields()
        self.cb_sauto.toggled.connect(self.scale_own)
        self.sp_sfrom.valueChanged.connect(self.changed)
        self.sp_sto.valueChanged.connect(self.changed)
        f.addRow(T("cmp_nmr_scale_range"), self.row_scale)
        self._check(f, "scale_skip")
        self.cb["scale_skip"].setToolTip(T("cmp_nmr_scale_skip_tip"))
        self.form = f
        self.cb["scale"].toggled.connect(self.sync_scale)
        self.sync_scale()
        self.sp_struct_w = self.struct_size_spin()
        for key in self.CHECKS:
            self._check(f, key)
        f.addRow(T("cmp_struct_size"), self.sp_struct_w)
        self.sp_struct_w.valueChanged.connect(self.changed)
        self.lv.addWidget(g)

    def _check(self, f, key):
        cb = self.cb[key] = QCheckBox(T(("cmp_" if key.startswith("struct") else "cmp_nmr_") + key))
        cb.setChecked(bool(self.st[key]))
        cb.toggled.connect(self.changed)
        f.addRow(cb)

    def scale_fields(self):
        """Felder des Skalierungsbereichs auf den Kern stellen; ohne eigenen Bereich zeigt das Bild, was gilt."""
        own = (self.st.get("scale_range") or {}).get(self.st["nucleus"])
        ax = getattr(self.F, "ax", None)
        shown = own or (ax.get_xlim() if ax is not None else (9.0, 0.0))
        for w, v in ((self.cb_sauto, not own), (self.sp_sfrom, float(shown[0])), (self.sp_sto, float(shown[1]))):
            w.blockSignals(True)
            (w.setChecked if w is self.cb_sauto else w.setValue)(v)
            w.blockSignals(False)

    def scale_own(self, auto):
        if not auto:                                         # Anfang: was gerade gilt
            ax = getattr(self.F, "ax", None)
            for w, v in zip((self.sp_sfrom, self.sp_sto), ax.get_xlim() if ax is not None else ()):
                w.blockSignals(True)
                w.setValue(float(v))
                w.blockSignals(False)
        self.changed()

    def sync_scale(self, *_):
        on = self.cb["scale"].isChecked()
        for row in (self.row_scale, self.cb["scale_skip"]):
            self.form.setRowVisible(row, on)

    def collect(self):
        self.st.update(stack_gap=self.sp_gap.value(), struct_w=self.sp_struct_w.value(),
                       **{k: cb.isChecked() for k, cb in self.cb.items()})
        own, nuc = dict(self.st.get("scale_range") or {}), self.st["nucleus"]
        own.pop(nuc, None)
        if not self.cb_sauto.isChecked():
            own[nuc] = sorted((self.sp_sfrom.value(), self.sp_sto.value()), reverse=True)
        if own:
            self.st["scale_range"] = own
        else:
            self.st.pop("scale_range", None)                 # nur mit eigenem Bereich gespeichert

    def nucleus_changed(self, *_):
        if self._loading or not self.cmb_nuc.currentData():
            return
        self.collect()                                       # der eigene Bereich gehört noch dem bisherigen Kern
        self.st["nucleus"] = self.cmb_nuc.currentData()
        self.scale_fields()
        self.pin()
        self.fill_members()                                  # Stand und Auswahl gelten je Kern
        self.changed()

    def axis_slot(self, k):
        return (("_" + self.st["nucleus"], 1.0) if k == "x" and self.st["nucleus"] else super().axis_slot(k))   # eigener Bereich je Kern

    field_kind = axis_slot

    # -- Unterbrochene Achse -----------------------------------------------------------------------------------------------
    def parts_own(self):
        """Eigene ppm-Bereiche dieses Kerns, absteigend [(hi, lo)]; [] = eine durchgehende Achse. Sie stehen neben dem eigenen
        Achsenbereich des Kerns (`st["axes"][Ansicht_Kern]["parts"]`)."""
        own = (self.st.get("axes") or {}).get(f"{self._axes_view()}_{self.st['nucleus']}") or {}
        return [tuple(map(float, p)) for p in own.get("parts") or ()]

    def set_parts(self, parts):
        """Bereiche ordnen, überlappende und aneinanderstoßende zusammenfassen und speichern; ein einziger ist wieder der
        gewöhnliche eigene Achsenbereich. -> Wurde zusammengefasst?"""
        got = [[round(r["hi"], 6), round(r["lo"], 6)] for r in BRK.merge_ranges([{"lo": min(p), "hi": max(p)} for p in parts])][::-1]
        axes, view = copy.deepcopy(self.st.get("axes") or {}), self._axes_view()
        self._axes_settle(axes, view, "x", self.axis_old("x"))
        own = axes.setdefault(f"{view}_{self.st['nucleus']}", {})
        own.pop("x", None)
        own.pop("parts", None)
        own.update({"parts": got} if len(got) > 1 else {"x": got[0]} if got else {})
        self._axes_store(axes)
        self.timer.start()
        return len(got) < len(parts)

    def shown_parts(self, curves):
        """Gezeigte Bereiche [(links, rechts)], absteigend; ohne Unterbrechung einer."""
        return self.parts_own() or [self.shown_xlim(curves)]

    def break_axis(self):
        """Eine Unterbrechung mehr: im breitesten Stück ohne Signal, das gerade gezeigt wird."""
        rows = CMP._quiet(self.rows)[0]
        if not rows:
            return
        curves = [r[3] for r in rows]
        at = [p for c in curves for p, _h in c["lines"]] + [(a + b) / 2 for c in curves for a, b in c["solvent"]]
        parts = self.shown_parts(curves)
        cuts = [NC.break_at(p, at) for p in parts]
        i = max(range(len(parts)), key=lambda k: cuts[k][1] - cuts[k][0])
        hi, lo = parts[i]
        self.set_parts(parts[:i] + [(hi, round(cuts[i][1], 2)), (round(cuts[i][0], 2), lo)] + parts[i + 1:])

    def axes_apply(self, cfg):
        super().axes_apply(cfg)
        parts = self.parts_own()
        if parts:                                            # eigene Bereiche gehen vor (auch vor dem gemeinsamen Bereich im Feld)
            cfg["xlim"] = [parts[0][0], parts[-1][1]]
            cfg.pop("x_step", None)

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
        self.current_member().pop("factor", None)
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
        self.sp_factor.setValue(float((m or {}).get("factor") or 1.0))
        self.det.setEnabled(s is not None)
        self._loading = False

    def detail_changed(self, *_):
        m = self.current_member()
        if self._loading or m is None:
            return
        if self.cmb_spec.currentData() is not None:
            m["nmr"] = dict(m.get("nmr") or {}, **{self.st["nucleus"]: self.cmb_spec.currentData()})
            if self.sp_factor.value() != 1.0:                # nur mit eigenem Wert gespeichert
                m["factor"] = self.sp_factor.value()
            else:
                m.pop("factor", None)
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

    def _build_si_page(self):
        super()._build_si_page()
        self._methods_actions[1].hide()                      # „Aufbau-Text“ gehört dem Tab einer Methode, nicht einem Vergleich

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

    def scaled(self, rows):
        """Umrechnung der gezeigten Spektren -> (gezeigte Bereiche, Skalierungsbereiche oder None, [dict(m, rec, s, c, skip,
        f = Faktor, lo, hi = Höhen im Bild)], {Hinweis-Schlüssel: [Namen]}). Bild, Unterschrift und Methodentext lesen nur dies."""
        st, out, data = self.st, {}, []
        if not rows:
            return None, None, data, out
        parts = self.shown_parts([r[3] for r in rows])       # Ausgeblendetes zählt für keinen Faktor
        own = (st.get("scale_range") or {}).get(st["nucleus"])
        window = ([own] if own else parts) if st["scale"] else None
        for m, rec, s, c in rows:
            at = NC.within(c["x"], parts)
            if not at.any():
                out.setdefault("cmp_nmr_outside", []).append(rec["name"])
                continue
            skip = [w for w in c["solvent"] if window and st["scale_skip"] and any(w[1] >= min(p) and w[0] <= max(p) for p in window)]
            f = 1.0
            if window:
                h = NC.height(c, window, skip)
                if h is None:                                # nur Rauschen: ein Faktor daraus wäre erfunden
                    out.setdefault("cmp_nmr_empty", []).append(rec["name"])
                    continue
                f = 1.0 / h
            f *= float(m.get("factor") or 1.0)
            for a, b in c["solvent"] if window and st["scale_skip"] else ():
                at &= (c["x"] < a) | (c["x"] > b)             # ein höheres Lösungsmittelsignal darf oben aus dem Bild laufen
            y = c["y"][at] if at.any() else np.zeros(1)
            data.append(dict(m=m, rec=rec, s=s, c=c, skip=skip, f=f, lo=f * float(y.min()), hi=f * float(y.max())))
        return parts, window, data, out

    def figure_spec(self):
        from elucida.tabs.nmr_view import nucleus_axis_label
        st = self.st
        cfg = self.base_cfg()
        rows, out, errors = self.rows()
        parts, window, data, empty = self.scaled(rows)
        self.told(out, errors)
        self.told(empty, [])
        if not data:
            return None
        if window and st["scale_skip"] and st["nucleus"] in NC.AUTO:
            unknown = [d["rec"]["name"] for d in data if not d["c"]["solvent"]]
            if unknown:
                self.add_note(T("cmp_nmr_skip_unknown", names=", ".join(dict.fromkeys(unknown))))
        step = st["stack_gap"] * (max(d["hi"] for d in data) or 1.0)
        n, curves, ticks, traces, lo, hi = len(data), [], [], [], [], []
        for k, d in enumerate(data):
            m, rec, c, off = d["m"], d["rec"], d["c"], (n - 1 - k) * step
            x, y = c["x"], c["y"]
            if self._screen:                                 # Bildschirm: ausgedünnt, je Teil für sich
                x, y = (np.concatenate(v) for v in zip(*(NC.thin(x, y, p) for p in parts)))
            tag = self.tag(rec, d["s"])
            curves.append({"member": m["key"], "x": x, "y": y * d["f"] + off, "val": y, "color": m["color"], "ls": self.dash(m), "lw": LINE_W,
                           "label": tag.replace("\n", ", "),
                           "ylabel": "intensity (unscaled" + (f", factor in the figure {d['f']:.6g})" if d["f"] != 1.0 else ")")})
            ticks.append((off, tag, m["color"]))
            traces.append((m, rec, x, y * d["f"] + off))
            lo.append(off + d["lo"])
            hi.append(off + d["hi"])
        span = (max(hi) - min(lo)) or 1.0
        cfg["xlim"] = [parts[0][0], parts[-1][1]]
        cfg["x_breaks"] = breaks = [{"lo": b[0], "hi": a[1]} for a, b in zip(parts, parts[1:])]
        cfg["ylim"] = [min(lo) - 0.03 * span, max(hi) + 0.05 * span]
        if st["ymax"] > 0:
            cfg["ylim"][1] = st["ymax"]
        if self.cut(data, parts, step, cfg["ylim"][1]):
            self.add_note(T("cmp_nmr_cut"))
        cfg["xlabel"] = nucleus_axis_label(st["nucleus"]).replace("δ", "$\\mathcal{δ}$")   # steil wie im NMR-Tab
        cfg["y_axis"], cfg["ylabel"] = "no_numbers" if cfg["frame"] else "off", "intensity [arb. u.]"
        if step > 0 or n == 1:                               # Namen neben den Grundlinien, übereinandergelegt als Legende
            cfg["legend"], cfg["right_ticks"] = False, ticks
        else:
            cfg["legend"], cfg["legend_beside"] = True, True
        if breaks:                                           # Platzsuche rechnet linear zwischen den Enden der Achse
            traces = [(m, rec, BRK.straight(x, breaks, cfg["xlim"]), y) for m, rec, x, y in traces]
        cfg["images"] = self.struct_images(cfg, traces)
        return cfg, curves, [], []

    @staticmethod
    def cut(data, parts, step, top):
        """Läuft ein Signal oben aus dem Bild (höheres Lösungsmittelsignal, eigener Achsenbereich)?"""
        for k, d in enumerate(data):
            y = d["c"]["y"][NC.within(d["c"]["x"], parts)]
            if float(y.max()) * d["f"] + (len(data) - 1 - k) * step > top * (1 + 1e-9):
                return True
        return False

    def hover_text(self, x, val, name):
        parts = self.parts_own()
        if parts and not any(lo <= x <= hi for hi, lo in parts):
            return ""                                        # in der Lücke: dort steht kein ppm-Wert
        return f"δ {x:.3f} ppm" + (f"  ·  {name}" if name else "")

    # -- Texte ----------------------------------------------------------------------------------------------------------------
    def head(self, rows):
        """(Kern und Zahl der Spektren, Namen, Bedingungen) der Zeilen als HTML; gleiche Angaben einmal, sonst je Verbindung."""
        from elucida.tabs import nmr as NMR
        from elucida.tabs import xray as XRAY
        names = [rec["name"] for _m, rec, _s, _c in rows]
        cond = [conditions(s) for _m, _rec, s, _c in rows]
        temps = [c[2] for c in cond]
        one = len(rows) > 1 and len({m["dir"] for m, *_r in rows}) == 1 and not any(m.get("title") for m, *_r in rows) \
            and all(temps) and len(set(temps)) == len(temps)  # eine Verbindung bei mehreren Temperaturen

        def told(i, unit, fmt):                              # verschiedene Werte: nicht noch einmal, was der Name schon nennt
            vals = [c[i] for c in cond]
            same = len(set(vals)) == 1
            return CMP._per_compound([(n, v if same or v + unit not in n else "") for n, v in zip(names, vals)], fmt)
        parts = [told(1, " MHz", lambda v: v + " MHz"), told(0, "", lambda v: XRAY.to_html(NMR.solvent_markup(v))),
                 "" if one else told(2, " K", lambda v: v + " K")]
        nuc = XRAY.to_html(NMR.nuc_markup(self.st["nucleus"]))
        who = f"{CMP._join_names([self.page.records[rows[0][0]['dir']]['name']])} at {', '.join(temps[:-1])} and {temps[-1]} K" if one \
            else CMP._join_names(names)
        return f"{nuc} NMR spectr{'a' if len(rows) > 1 else 'um'} of {who}", ", ".join(p for p in parts if p)

    def shown_rows(self):
        parts, window, data, _out = self.scaled(CMP._quiet(self.rows)[0])
        return parts, window, data, [(d["m"], d["rec"], d["s"], d["c"]) for d in data]

    def scale_rule(self, window, data):
        """Worauf skaliert wurde: „the highest signal between 9.00 and 0.00 ppm, excluding the solvent signals (7.25–7.27 ppm)“."""
        skip = list(dict.fromkeys(f"{ppm(a, 3)}–{ppm(b, 3)}" for d in data for a, b in d["skip"]))
        where = f"between {ppm(max(window[0]))} and {ppm(min(window[0]))} ppm" if len(window) == 1 else "in the ranges shown"
        return f"the highest signal {where}" \
            + (f", excluding the solvent signal{'s' if len(skip) > 1 else ''} ({', '.join(skip)} ppm)," if skip else "")

    def si_caption(self, name):
        """„Stacked ¹H NMR spectra of A and B (from top to bottom; 500 MHz, CDCl₃, 298 K).“ nur aus den Angaben der Spektren,
        dazu jede Umrechnung der Intensität."""
        parts, window, data, rows = self.shown_rows()
        if not rows:
            return ""
        many, stacked = len(rows) > 1, self.st["stack_gap"] > 0 and len(rows) > 1
        what, cond = self.head(rows)
        inside = "; ".join(x for x in ("from top to bottom" if stacked else "", cond) if x)
        h = ("Stacked " if stacked else "") + what + (f" ({inside})" if inside else "")
        names = [r[1]["name"] for r in rows]
        nominal = [n for n, r in zip(names, rows) if r[2]["proc"].get("ref_src") == "nominal"]
        if nominal:
            h += "; the chemical shift axis " + ("" if len(nominal) == len(names) else f"of {CMP._join_names(nominal)} ") \
                + "is not referenced (nominal axis of the spectrometer)"
        if len(parts) > 1:
            h += f". Shown: {spans(parts)} ppm; the axis is broken between these ranges"
        if many and window:
            h += f". The spectra were scaled so that {self.scale_rule(window, data)} has the same height in each"
        elif many:
            h += ". The intensities were not scaled"
        own = [(n, float(m.get("factor") or 1.0)) for n, (m, *_r) in zip(names, rows)]
        if any(v != 1.0 for _n, v in own):                   # eigene Faktoren ändern die gezeigten Höhen
            h += ("; in addition, intensities were" if many else ". Intensities were") + " multiplied by " \
                + CMP._per_compound([(n, "" if v == 1.0 else f"{v:g}") for n, v in own], str)
        return h + "."

    @TBL.marks
    def methods_text(self):
        """Verarbeitung und Referenz je Spektrum (dieselben Sätze wie im NMR-Tab), danach die Faktoren der Darstellung."""
        from elucida.core import nmr_methods as NMM
        from PySide6.QtGui import QTextDocumentFragment
        parts, window, data, rows = self.shown_rows()
        groups = {}
        for r in rows:
            d = dict(r[3]["item"], solvent=conditions(r[2])[0])
            text = " ".join(NMM.processing(d) + NMM.referencing(d))
            groups.setdefault(text + (" " + NMM.NOISE if "times the noise" in text else ""), []).append(r)
        out = []
        for text, rs in groups.items():
            what, cond = self.head(rs)
            out.append(QTextDocumentFragment.fromHtml(self.flat(what + (f" ({cond})" if cond else ""))).toPlainText() + ": " + text)
        if not rows:
            return ""
        facs = ", ".join(f"{power(d['f'])} ({d['rec']['name']})" for d in data)
        if window:
            t = f"For the figure, each spectrum was divided by the height of {self.scale_rule(window, data)}" \
                + (" " if self.scale_rule(window, data)[-1] == "," else ", ") + "taken as the largest absolute intensity"
            own = [f"{d['m']['factor']:g} ({d['rec']['name']})" for d in data if float(d["m"].get("factor") or 1.0) != 1.0]
            t += (" and multiplied by " + ", ".join(own) if own else "") + f"; the resulting factors are {facs}."
        elif any(d["f"] != 1.0 for d in data):
            t = f"For the figure, the intensities were multiplied by {facs}."
        else:
            t = "The intensities were not scaled for the figure."
        if self.st["stack_gap"] > 0 and len(rows) > 1:
            t += " The spectra are offset vertically."
        if len(parts) > 1:
            t += f" The figure shows the ranges {spans(parts)} ppm at the same scale; the axis is broken between them."
        return "\n\n".join(out + [t])

    @staticmethod
    def flat(text):
        """Hoch- und tiefgestellte Ziffern als Zeichen: der Methodentext ist reiner Text („¹H“, „CDCl₃“)."""
        from elucida.core import nmr_methods as NMM
        text = re.sub(r"<sup>(\d+)</sup>", lambda m: m.group(1).translate(NMM.SUP), text)
        return re.sub(r"<sub>(\d+)</sub>", lambda m: m.group(1).translate(NMM.SUB), text)
