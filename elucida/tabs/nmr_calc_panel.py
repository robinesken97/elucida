"""Seite „Rechnungen“ des NMR-Tabs (neue Oberfläche): Themen qNMR, Evans-Methode und DOSY. Mischklasse für `NMRPanel`; Rechnung,
Tabellen und Ausgaben in `tabs/nmr_calc.py`."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QFileDialog, QLineEdit, QPlainTextEdit

from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import removal as RM
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import nmr_calc_eval as NCE
from elucida.core.nmr_nuclei import sup
from elucida.formats.topspin import experiment_name
from elucida.tabs.file_panel import menu_at
from elucida.tabs.state_fields import StateFields

ICONS = {"qnmr": "nmrv_integral", "evans": "nmrv_peaks", "dosy": "chart"}
SNAP = 0.012                                                  # Klick auf eine Linie: höchster Punkt in ± 1.2 % der Bildbreite


def parse(text):
    """Getippte Zahl (Dezimalpunkt oder -komma) -> float; leer -> None; sonst ValueError."""
    t = str(text or "").strip().replace("−", "-").replace(",", ".")
    if not t:
        return None
    v = float(t)
    if v != v or v in (float("inf"), float("-inf")):
        raise ValueError(t)
    return v


class CalcTopics(StateFields):
    _line_pick = None                                         # para | ref: der nächste Klick ins Spektrum gibt diese Lage

    # -- Zustand ------------------------------------------------------------------------------------------------------------
    def _part_set(self, part, key, value):
        self.calc_put(part, **{key: value})

    def calc_put(self, part, read=(), **kw):
        """Angaben setzen (None = keine); ohne Angaben verschwindet der Teil aus dem Zustand. read: aus der Messdatei gelesene
        Schlüssel (`from` im Zustand); ein eingetragener Wert verliert diese Herkunft."""
        old = self.st.get(part) or {}
        kw["from"] = sorted((set(old.get("from") or ()) - set(kw)) | {k for k in read if kw.get(k) is not None})
        d = {k: v for k, v in dict(old, **kw).items() if v not in (None, [])}
        if d == old:
            return
        if set(d) - {"si", "si_in", "from"}:
            self.st[part] = d
        else:
            self.st.pop(part, None)
        self.calc_changed()

    def calc_changed(self):
        self._calc_timer.start()
        self.main.push_undo()
        self.sync_soon()

    # -- Bausteine ------------------------------------------------------------------------------------------------------------
    def _typed(self, get, put, unit="", width=P.CTRL_W, hint=None, sign="", low=None):
        """Zahl zum Eintippen, leer = keine Angabe; sign „−“: Betrag einer immer negativen Größe. low: nur größere Werte gelten."""
        src = QLineEdit(self)
        src.hide()
        show = lambda: "" if get() is None else f"{sign}{abs(get()) if sign else get():.10g}"                       # noqa: E731

        def done():
            try:
                v = parse(src.text())
            except ValueError:
                v = get()
            if sign and v is not None:
                v = abs(v)
            if v is not None and low is not None and v <= low:
                v = get()
            if v != get():
                put(v)
            src.setText(show())
        src.editingFinished.connect(done)
        src.setText(show())
        e = P.Entry(src, hint or T("pan_enter"), width, unit=unit)
        base = e.pull

        def pull(*_):
            if src.text() != show():
                src.setText(show())
            base()
        e.pull = pull
        return e

    def _val(self, part, key, unit="", width=P.CTRL_W, **kw):
        kw.setdefault("low", 0.0)
        return self._typed(lambda: self._part_get(part, key), lambda v: self._part_set(part, key, v), unit, width, **kw)

    def _pm(self, t, text, part, key, ukey, unit, tip="", **kw):
        """Zeile „Wert ± Unsicherheit“."""
        u = self._val(part, ukey, width=70, hint="u")
        u.setToolTip(T("nc_u_tip"))
        return t.field(text, self._val(part, key, unit, 120, **kw), "±", u, tip=tip)

    def _foot(self, t, key):
        """Ergebnis, Hinweise, Schalter für die SI, Löschen."""
        res = P.label("", "text", strong=True)
        res.setTextFormat(Qt.RichText)
        res.pull = lambda *_: res.setText("<br>".join(STYLE.sci(x) for x in self.calc.headline(key).split("<br>")))
        self._rows_when(lambda: bool(self.calc.headline(key)), t.field(T("nc_result"), res))
        t.add(P.Note(lambda: "\n".join(self.calc.notes(key)), css=STYLE.NOTE_CSS))
        on = P.Toggle(None, T("nc_si"))
        on.pull = lambda *_: self._quiet(on, NCE.in_si(self.st, key))
        on.toggled.connect(lambda v: self.calc_put(key, si=None if v else False))
        off = P.TextButton(T("nc_clear"), "trash")
        off.clicked.connect(lambda: self.calc_clear(key))
        there = lambda: NCE.has(self.st, key)                                                                       # noqa: E731
        self._rows_when(there, t.field(T("nc_si"), on))
        more = P.Toggle(None, T("nc_si_in"))
        more.pull = lambda *_: self._quiet(more, NCE.inputs_in_si(self.st, key))
        more.toggled.connect(lambda v: self.calc_put(key, si_in=True if v else None))
        self._rows_when(lambda: there() and NCE.in_si(self.st, key), t.field(T("nc_si_in"), more, tip=T("nc_si_in_tip")))
        self._rows_when(there, t.line(off))

    def calc_clear(self, key):
        def drop():
            self.st.pop(key, None)
            self._calc_timer.start()
            self.sync_soon()
        ser = self._part_get(key, "ser") if key == "dosy" else None
        if ser:                                               # samt Messordner, ein Schritt für „Rückgängig“
            return RM.remove(self, [ser], drop, T("nc_dosy"))
        drop()
        self.main.push_undo()
        self.tell(T("nc_cleared"), ms=4000)

    # -- Aufbau -----------------------------------------------------------------------------------------------------------------
    def _calc_page(self):
        """Nach der Seite „SI-Text“ angelegt; der Umschalter zeigt sie davor."""
        self._calc_timer = QTimer(self, singleShot=True, interval=0)
        self._calc_timer.timeout.connect(self.calc_refresh)
        self.page_calc = self.calc.build_page()
        self.right_tabs.addTab(self.page_calc, T("nc_page"))

    def _calc_topics(self):
        for key in NCE.PARTS:
            t = self.topic(key, T("nc_evans" if key == "evans" else "nc_" + key))
            getattr(self, "_topic_" + key)(t)
            self._foot(t, key)
            self._add_dock(key, ICONS[key], T("nc_evans_short" if key == "evans" else "nc_" + key))

    def calc_refresh(self):
        if self.mine() and self._page == "calc":
            self.calc.show(self.pview["open"] if self.pview["open"] in NCE.PARTS else None)

    def show_topic(self, key, save=True):
        super().show_topic(key, save)
        if key in NCE.PARTS and hasattr(self, "_calc_timer"):
            self._calc_timer.start()

    def calc_start(self, key):
        """Rechnung ohne Spektrum: Seite zeigen, das Thema öffnen."""
        self.main.__dict__["_nmr_front"] = "figure"
        self.right_tabs.setCurrentWidget(self.page_calc)
        self.show_front()
        self.show_topic(key)

    # -- qNMR -----------------------------------------------------------------------------------------------------------------------
    def _topic_qnmr(self, t):
        q = "qnmr"
        raw = lambda: bool(self._part_get(q, "uid"))                                                                # noqa: E731
        pure = lambda: self._part_get(q, "mode") != "yield"                                                         # noqa: E731
        self._calc_raw = raw
        t.field(T("nc_mode"), self._pick(q, "mode", [(T("nc_purity"), "purity"), (T("nc_yield"), "yield")], default="purity"))
        self.sel_qspec = P.Select(None, P.WIDE_W)
        self.sel_qspec.picked.connect(self.qnmr_source)
        t.field(T("nc_ints"), self.sel_qspec, tip=T("nc_ints_tip"))
        a, s, m = self.parts(t, [T("nc_sample"), T("nc_standard"), T("nc_measure")], "qnmr_part")
        self.list_qsig = a.add(P.RowList(self._qsig_row))
        add = P.TextButton(T("nc_sig_add"), "add", tip=T("nc_sig_tip"))
        add.clicked.connect(lambda: self.qnmr_add(add))
        a.line(add)
        self._rows_when(pure, self._pm(a, T("nc_m"), q, "m", "u_m", "mg"))
        self._rows_when(pure, a.field(T("nc_M"), self._molar(q), tip=T("nc_M_tip")))
        self._rows_when(lambda: not pure(), self._pm(a, T("nc_n_lim"), q, "n_lim", "u_lim", "mmol"))
        self._rows_when(lambda: not pure(), a.field(T("nc_ratio"), self._val(q, "ratio", hint="1"), tip=T("nc_ratio_tip")))
        s.field(T("nc_s_name"), P.Line.on(lambda: self._part_get(q, "s_name") or "", lambda v: self._part_set(q, "s_name", v.strip() or None)))
        lo, hi = (self._ppm_num(lambda k=k: self._part_get(q, k), lambda v, k=k: self._part_set(q, k, v)) for k in ("s_hi", "s_lo"))
        self._rows_when(raw, s.field(T("nc_range"), lo, "–", hi, unit="ppm"))
        take = P.TextButton(T("nc_sig_take"), "add", tip=T("nc_sig_tip"))
        take.clicked.connect(lambda: self.qnmr_add(take, std=True))
        self._rows_when(raw, s.line(take))
        self._rows_when(lambda: not raw(), s.field(T("nc_I"), self._val(q, "s_I")))
        s.field(T("nc_N"), self._val(q, "s_N"))
        self._pm(s, T("nc_m"), q, "s_m", "u_sm", "mg")
        s.field(T("nc_M"), self._val(q, "s_M", "g mol⁻¹"))
        self._pm(s, T("nc_s_P"), q, "s_P", "u_sP", "%")
        self.en_repeat = self._val(q, "repeat", "s")
        m.field(T("nc_repeat"), self.en_repeat, tip=T("nc_repeat_tip"))
        m.field(T("nc_t1"), self._val(q, "t1", "s"), tip=T("nc_t1_tip"))
        m.field(T("nc_pulse"), self._val(q, "pulse", "°"), tip=T("nc_pulse_tip"))
        m.field(T("nc_u_I"), self._val(q, "u_I", "%"), tip=T("nc_u_tip"))

    def _molar(self, part):
        """Molmasse: eigene Angabe, sonst grau die der Verbindung."""
        e = self._val(part, "M", "g mol⁻¹")
        base = e.pull

        def pull(*_):
            M = self.calc.M()
            e.spin.setPlaceholderText(f"{M:.2f}" if M else T("pan_enter"))
            base()
        e.pull = pull
        return e

    def _ppm_num(self, get, put):
        """Grenze eines Bereichs in ppm der gezeigten Achse; gespeichert auf der unkalibrierten."""
        ref = lambda: self.calc.ref(self._part_get("qnmr", "uid"))                                                  # noqa: E731
        return self._typed(lambda: None if get() is None else round(get() + ref(), 4),
                           lambda v: put(None if v is None else v - ref()), width=78, hint="–")

    def _qsig_row(self, i):
        sig = lambda: (self._part_get("qnmr", "sig") or [{}])[i] if i < len(self._part_get("qnmr", "sig") or []) else {}      # noqa: E731
        put = lambda k: (lambda v: self.qnmr_sig(i, **{k: v}))                                                      # noqa: E731
        hi, lo = (self._ppm_num(lambda k=k: sig().get(k), put(k)) for k in ("hi", "lo"))
        I = self._typed(lambda: sig().get("I"), put("I"), width=130, hint=T("nc_I"), low=0.0)
        N = self._typed(lambda: sig().get("N"), put("N"), width=56, hint="N", low=0.0)
        dash, off = P.label("–", "text2"), P.IconButton("trash", T("nc_sig_drop"), danger=True)
        N.setToolTip(T("nc_N"))
        off.clicked.connect(lambda: self.qnmr_drop(i))
        kind = P.label("", "text2")
        w = P.row(hi, dash, lo, kind, I, None, P.label(STYLE.sci("N\u200b"), "text2"), N, off, spacing=6)
        w.ranged, w.plain, w.kind = (hi, dash, lo), I, kind
        for x, text in ((hi, "nc_range"), (lo, "nc_range"), (I, "nc_I"), (N, "nc_N")):
            P.name_fields(T(text), [x])
        return w

    def qnmr_sig(self, i, **kw):
        if "N" in kw:
            kw["nf"] = None                                   # eingetragen, nicht mehr aus der Auswertung
        sig = [dict(s) for s in self._part_get("qnmr", "sig") or []]
        sig[i] = {k: v for k, v in dict(sig[i], **kw).items() if v is not None}
        self.calc_put("qnmr", sig=sig)

    def qnmr_drop(self, i):
        sig = list(self._part_get("qnmr", "sig") or [])
        self.calc_put("qnmr", sig=sig[:i] + sig[i + 1:])

    def qnmr_source(self, uid):
        """Andere Quelle der Integrale: Bereiche und Flächen der alten gelten dort nicht."""
        if (uid or None) == self._part_get("qnmr", "uid"):
            return
        sig = [{k: s[k] for k in ("N", "nf", "name") if s.get(k)} for s in self._part_get("qnmr", "sig") or []]
        self.calc_put("qnmr", uid=uid or None, sig=sig, s_lo=None, s_hi=None, s_I=None)

    def qnmr_signals(self):
        """[(Text, lo, hi, Kernzahl | None)] der Bereiche aus der Auswertung des gewählten Spektrums."""
        s = self.calc.find(self._part_get("qnmr", "uid"))
        if s is None:
            return []
        a, ref, out = s.get("ana") or {}, (s["proc"].get("ref") or 0.0), []
        for g in a.get("signals") or []:
            lo, hi = self.int_range(g)
            n = g.get("nH")
            out.append((f"{self.sig_pos(g) + ref:.2f} ppm" + (f" ({n:g})" if n else ""), lo, hi, n))
        have = {(round(lo, 4), round(hi, 4)) for _t, lo, hi, _n in out}
        for it in a.get("integrals") or []:
            lo, hi = sorted((it["lo"], it["hi"]))
            if (round(lo, 4), round(hi, 4)) not in have:
                out.append((f"{NCE.ppm(lo, hi, ref)} ppm", lo, hi, None))
        return out

    def qnmr_take(self, t, lo, hi, n, std=False):
        """Ausgewertetes Signal übernehmen; die Kernzahl behält ihre Herkunft (`nf` am Signal, `from` beim Standard)."""
        if std:
            return self.calc_put("qnmr", read=("s_N",) if n else (), s_lo=lo, s_hi=hi, **({"s_N": n} if n else {}))
        new = dict(lo=lo, hi=hi, N=n, nf=True if n else None, name=t.split(" (")[0])
        self.calc_put("qnmr", sig=list(self._part_get("qnmr", "sig") or []) + [{k: v for k, v in new.items() if v is not None}])

    def qnmr_add(self, at, std=False):
        put = lambda *x: self.qnmr_take(*x, std=std)                                                               # noqa: E731
        own = [] if std else [(T("nc_sig_own"), lambda: self.calc_put("qnmr", sig=list(self._part_get("qnmr", "sig") or []) + [{"name": ""}]), "")]
        if not self._calc_raw():
            return own[0][1]()
        rows = [(t, lambda r=(t, lo, hi, n): put(*r), "") for t, lo, hi, n in self.qnmr_signals()]
        if rows or own:
            return menu_at(at, rows + own)
        self.tell(T("nc_sig_none"), ms=6000)

    # -- Evans ------------------------------------------------------------------------------------------------------------------------
    def _topic_evans(self, t):
        e = "evans"
        lines = lambda: (self._part_get(e, "how") or "lines") == "lines"                                            # noqa: E731
        get = lambda k: self._part_get(e, k)                                                                        # noqa: E731
        t.field(T("nc_shift"), self._pick(e, "how", [(T("nc_how_lines"), "lines"), (T("nc_how_hz"), "hz")], default="lines"))
        for k in ("para", "ref"):
            b = P.IconButton("target", T("nc_pick"))
            b.clicked.connect(lambda _=False, k=k: self.pick_line(k))
            en = self._typed(lambda k=k: get(k), lambda v, k=k: self.calc_put(e, **{k: v, k + "_uid": None}), "ppm", 120)
            self._rows_when(lines, t.field(T("nc_" + k), b, en, tip=T(f"nc_{k}_tip")))
        self._rows_when(lambda: not lines(), self._pm(t, T("nc_dnu"), e, "dnu", "u_dnu", "Hz", tip=T("nc_dnu_tip"), low=None))
        t.field(T("nc_nu0"), self._val(e, "nu0", "MHz"))
        self._pm(t, T("nc_T"), e, "T", "u_T", "K")
        self._pm(t, T("nc_c"), e, "c", "u_c", "")
        t.field(T("nc_basis"), self._pick(e, "basis", [(T("nc_b_molar"), "molar"), (T("nc_b_mass"), "mass"), (T("nc_b_frac"), "mass_fraction")]))
        t.field(T("nc_geometry"), self._pick(e, "geometry", [(T("nc_parallel"), "parallel"), (T("nc_perpendicular"), "perpendicular")]), tip=T("nc_geometry_tip"))
        t.field(T("nc_M"), self._molar(e), tip=T("nc_M_tip"))
        t.group(T("nc_dia"))
        t.field(T("nc_source"), self._pick(e, "source", [(T("nc_s_" + k), k) for k in ("pascal", "ligand", "estimate", "none")]))
        self._rows_when(lambda: get("source") in ("pascal", "ligand"), t.field(
            STYLE.sci(T("nc_chi")), self._val(e, "chi", "10⁻⁶ cm³ mol⁻¹", sign="−"), tip=T("nc_chi_tip")))
        self._rows_when(lambda: get("source") in ("pascal", "ligand"), t.field(T("nc_u_chi"), self._val(e, "u_chi", "10⁻⁶ cm³ mol⁻¹")))
        t.group(T("nc_density"))
        t.field(T("nc_dp"), self._val(e, "dp", "g cm⁻³"), tip=T("nc_dens_tip"))
        t.field(T("nc_dm"), self._val(e, "dm", "g cm⁻³"), tip=T("nc_dens_tip"))
        solv = P.Toggle(None, T("nc_solv"))
        solv.pull = lambda *_: self._quiet(solv, bool(get("solv")))
        solv.toggled.connect(lambda v: self._part_set(e, "solv", True if v else None))
        t.field(T("nc_solv"), solv, tip=STYLE.sci(T("nc_solv_tip")))
        on = lambda: bool(get("solv"))                                                                              # noqa: E731
        self._rows_when(on, t.field(STYLE.sci(T("nc_chi0")), self._val(e, "chi0", "10⁻⁶ cm³ g⁻¹", 180, sign="−")))
        self._rows_when(on, t.field(STYLE.sci(T("nc_d0")), self._val(e, "d0", "g cm⁻³")))
        self._rows_when(on, t.field(STYLE.sci(T("nc_ds")), self._val(e, "ds", "g cm⁻³")))
        t.group(T("nc_compare"))
        t.field(T("nc_n"), self._pick(e, "n", [(str(k), k) for k in range(1, 8)], empty="nc_none", width=P.CTRL_W), tip=T("nc_n_tip"))

    def pick_line(self, which):
        """Der nächste Klick ins Spektrum gibt die Lage von `which`."""
        s = self.current()
        own = self.calc.own()
        if not own:
            return self.tell(T("nc_pick_none"), ms=8000)
        self._line_pick = which
        if s is None or not any(x["uid"] == s["uid"] for x in own):
            self.st["current"] = own[0]["uid"]
        self.main.__dict__["_nmr_front"] = "figure"
        self.right_tabs.setCurrentIndex(0)
        self.show_front()
        self.host.setCursor(Qt.CrossCursor)
        self.tell(T("nc_pick_" + which), links=[(T("cancel"), self.pick_end)], ms=0)

    def pick_end(self):
        """Suche nach einer Linie beenden; die Abbildung zeigt wieder, was vorher zu sehen war."""
        if self._line_pick is not None:
            self._line_pick = None
            self.host.unsetCursor()
            self.draw_figure()

    def calc_click(self, x, y):
        """Klick in die Abbildung, solange eine Linie gesucht ist. -> verbraucht?"""
        which = self._line_pick
        if which is None:
            return False
        s, h = self.current(), self.hits(self.current())
        ax, _ay, aw, _ah = h["axes"] if h and not h["two"] else (0, 0, 0, 0)
        if s is None or self._kind(s) != "own" or not aw or not ax <= x <= ax + aw:
            self.tell(T("nc_pick_miss"), links=[(T("cancel"), self.pick_end)], ms=0)
            return True
        ds, ref = self.raw_ds(s), s["proc"].get("ref") or 0.0
        left, right = self.si_xlim(s, ds, ref)
        at, near = left + (x - ax) / aw * (right - left), abs(left - right) * SNAP
        pos = self.line_at(ds["ax"] + ref, self.raw_y(s, ds)["y"], at, near)
        e = self.st.get("evans") or {}
        kw = {which: round(pos, 5), which + "_uid": s["uid"], "how": None}
        fill = {k: v for k, v in (("nu0", round(float(ds["sf"]), 4)), ("T", (s.get("params") or {}).get("te"))) if e.get(k) is None and v}
        self.calc_put("evans", read=fill, **kw, **fill)
        self.tell(T("nc_from_file") if fill else f"{pos:.3f} ppm", ms=6000)
        other = "ref" if which == "para" else "para"
        if e.get(other) is None:                              # gleich die zweite Linie, im selben Bild
            self.pick_line(other)
        else:
            self.pick_end()
            self.go_page("calc")
            self.show_topic("evans")
        return True

    @staticmethod
    def line_at(ax, y, at, near):
        """Scheitel des höchsten Punkts in at ± near (ppm)."""
        import numpy as np
        from elucida.core.nmr_analysis import _vertex
        idx = np.flatnonzero(np.abs(ax - at) <= near)
        i = int(idx[np.argmax(y[idx])]) if idx.size else int(np.argmin(np.abs(ax - at)))
        p = _vertex(y, i)[0] if 0 < i < len(y) - 1 and y[i] >= max(y[i - 1], y[i + 1]) else float(i)
        return float(np.interp(p, np.arange(len(ax)), ax))

    # -- DOSY ------------------------------------------------------------------------------------------------------------------------
    def _topic_dosy(self, t):
        d = "dosy"
        get = lambda k: self._part_get(d, k)                                                                        # noqa: E731
        ser = lambda: bool(get("ser"))                                                                              # noqa: E731
        a, s, r = self.parts(t, [T("nc_data"), T("nc_sequence"), T("nc_radius_short")], "dosy_part")
        self.ed_dosy = _TableEdit()
        self.ed_dosy.setPlaceholderText(T("nc_table_ph"))
        self.ed_dosy.done = lambda: self._part_set(d, "table", self.ed_dosy.toPlainText().strip("\n") or None)
        self.ed_dosy.pull = lambda *_: self.ed_dosy.hasFocus() or self.ed_dosy.toPlainText().strip("\n") == (get("table") or "") or \
            self.ed_dosy.setPlainText(get("table") or "")
        self._rows_when(lambda: not ser(), a.below(T("nc_table"), self.ed_dosy, tip=T("nc_table_tip")))
        name = P.NameLabel("")
        name.pull = lambda *_: name.setText(Path(get("ser") or "").name)
        off = P.IconButton("trash", T("nc_ser_drop"), danger=True)
        off.clicked.connect(self.dosy_drop)
        self._rows_when(ser, a.field(T("nc_ser_load"), name, off))
        load = P.TextButton(T("nc_ser_load"), "open", tip=T("nc_ser_tip"))
        load.clicked.connect(self.dosy_load)
        self._rows_when(lambda: not ser() and not get("table"), a.line(load))
        a.field(T("nc_unit"), self._pick(d, "unit", [("G cm⁻¹", "Gcm"), ("T m⁻¹", "Tm"), (T("nc_unit_pct"), "pct")]))
        self._rows_when(lambda: get("unit") == "pct", a.field(T("nc_gmax"), self._val(d, "gmax", "G cm⁻¹")))
        a.field(T("nc_kind"), self._pick(d, "gradient", [(T("nc_effective"), "effective"), (T("nc_peak"), "peak")]), tip=T("nc_kind_tip"))
        a.field(T("nc_nucleus"), self._pick(d, "nucleus", [(sup(n), n) for n in ("1H", "19F", "31P", "13C", "7Li")], default="1H"))
        a.group(T("nc_ranges"))
        self.list_range = a.add(P.RowList(self._dosy_row))
        find = P.TextButton(T("nc_ranges_find"), "wand", tip=T("nc_ranges_tip"))
        find.clicked.connect(self.dosy_find)
        more = P.TextButton(T("nc_range"), "add", tip=T("nc_drag_tip"))
        more.clicked.connect(lambda: self.dosy_range(None))
        self._rows_when(ser, a.line(more, find))
        self._rows_when(ser, a.field(T("nc_axis"), self._val(d, "ref", "ppm", low=None), tip=T("nc_axis_tip")))
        s.field(T("nc_seq"), self._pick(d, "seq", [(T("nc_mono"), "monopolar"), (T("nc_bip"), "bipolar")]))
        s.field(T("nc_shape"), self._pick(d, "shape", [(T("nc_sh_" + k), k) for k in ("sine", "rect", "smooth")]))
        s.field(T("nc_delta"), self._val(d, "delta", "ms"), tip=T("nc_delta_tip"))
        s.field(T("nc_Delta"), self._val(d, "Delta", "ms"))
        self._rows_when(lambda: get("seq") == "bipolar", s.field(T("nc_tau"), self._val(d, "tau", "ms", low=-1e-12), tip=T("nc_tau_tip")))
        r.field(T("nc_T"), self._val(d, "T", "K"))
        r.field(T("nc_eta"), self._val(d, "eta", "mPa s"), tip=T("nc_eta_tip"))
        self._rows_when(lambda: get("eta") is not None, r.field(T("nc_eta_src"), P.Line.on(
            lambda: get("eta_src") or "", lambda v: self._part_set(d, "eta_src", v.strip() or None)), tip=T("nc_eta_src_tip")))

    def _dosy_row(self, i):
        at = lambda k: ((self._part_get("dosy", "ranges") or [])[i:i + 1] or [[None, None]])[0][k]                 # noqa: E731
        ref = lambda: self._part_get("dosy", "ref") or 0.0                                                        # noqa: E731

        def put(k, v):
            rs = [list(r) for r in self._part_get("dosy", "ranges") or []]
            if v is not None and i < len(rs):
                rs[i][k] = round(v - ref(), 4)
                rs[i].sort()
                self.calc_put("dosy", ranges=rs)
        hi, lo = (self._typed(lambda k=k: None if at(k) is None else round(at(k) + ref(), 4), lambda v, k=k: put(k, v), width=92) for k in (1, 0))
        off = P.IconButton("trash", T("nc_range_drop"), danger=True)
        off.clicked.connect(lambda: self.calc_put("dosy", ranges=[r for k, r in enumerate(self._part_get("dosy", "ranges") or []) if k != i]))
        P.name_fields(T("nc_range"), [hi, lo])
        return P.row(hi, P.label("–", "text2"), lo, P.label("ppm", "text2"), None, off, spacing=6)

    def dosy_load(self):
        """Pseudo-2D-Messung wählen: Zeiten, Kern, Temperatur und Gradienten aus der Messung, Bereiche als Vorschlag."""
        if not self.main.ensure_project():
            return
        p = QFileDialog.getExistingDirectory(self, T("nc_ser_load"), self.main.settings.value("last_dir", ""))
        if p:
            self.main.settings.setValue("last_dir", str(Path(p).parent))
            self.dosy_read(p)

    def dosy_read(self, path):
        from elucida.formats import bruker_dosy as BD
        try:
            d = BD.folder(path)
            got = BD.parameters(d)
            r = BD.spectra(d)
            rs = BD.signals(r)
        except (OSError, ValueError, KeyError) as ex:
            self.main.error(str(ex))
            return False
        d = self.main.import_file(str(d), PRJ.data_sub(self.STATE_KEY) + "/DOSY", name=experiment_name(d))
        self.calc_put("dosy", table=None, ser=str(d), ranges=rs, proc=r["proc"], ref=BD.shift(r), tau=None, gmax=None, read=got, **got)
        if got["shape"] is None:
            self.tell(T("nc_shape_open"), ms=10000)
        return True

    def dosy_find(self):
        from elucida.formats import bruker_dosy as BD
        r = self.calc.ser_spectra()
        if r is not None:
            self.calc_put("dosy", ranges=BD.signals(r))

    def dosy_range(self, r):
        """Bereich ergänzen (Ziehen im Spektrum); None: leerer in der Mitte des Spektrums zum Eintippen."""
        if r is None:
            s = self.calc.ser_spectra()
            if s is None:
                return
            mid = float(s["ax"][len(s["ax"]) // 2])
            r = [round(mid - 0.05, 4), round(mid + 0.05, 4)]
        self.calc_put("dosy", ranges=sorted([list(x) for x in self._part_get("dosy", "ranges") or []] + [list(r)], reverse=True))

    def dosy_drop(self):
        """Messung samt Ordner im Verbindungsordner entfernen (Rückgängig holt beides zurück)."""
        p = self._part_get("dosy", "ser")
        drop = lambda: self.calc_put("dosy", **dict.fromkeys(("ser", "ranges", "proc", "ref", "d16")))             # noqa: E731
        return RM.remove(self, [p], drop, Path(p).name) if p else False

    # -- Abgleich -----------------------------------------------------------------------------------------------------------------------
    def sync_calc(self):
        self.sync_rules()
        if self._line_pick is not None and self.page_key() != "":       # weggeblättert statt geklickt
            self._line_pick = None
            self.host.unsetCursor()
        q = self.st.get("qnmr") or {}
        own = self.calc.own()
        names = {d["uid"]: f"{d['title']} {d['name']}" for d in self.spec_rows()}
        items = [(T("nc_typed"), "")] + [(names.get(s["uid"], ""), s["uid"]) for s in own]
        if q.get("uid") and not any(u == q["uid"] for _t, u in items):
            items.append((T("nc_gone"), q["uid"]))
        self.sel_qspec.set_items(items)
        self.sel_qspec.show_data(q.get("uid") or "")
        sp = self.calc.find(q.get("uid"))
        rep = self.calc.repeat(sp) if sp is not None else None
        self.en_repeat.spin.setPlaceholderText(f"{rep:.3g}" if rep else T("pan_enter"))
        raw = self._calc_raw()
        for w in self.list_qsig.set_count(len(q.get("sig") or [])):
            for x in w.ranged:
                x.setVisible(raw)
            w.plain.setVisible(not raw)
            w.kind.setText("ppm" if raw else STYLE.sci("I\u200b"))
        self.list_range.set_count(len((self.st.get("dosy") or {}).get("ranges") or []) if (self.st.get("dosy") or {}).get("ser") else 0)
        if self._page == "calc":
            self._calc_timer.start()


class _TableEdit(QPlainTextEdit):
    """Zahlentabelle zum Tippen und Einfügen; gilt beim Verlassen und gleich nach dem Einfügen."""

    def __init__(self):
        super().__init__()
        self.done = lambda: None
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setTabChangesFocus(False)
        self.setFixedHeight(150)

    def focusOutEvent(self, ev):
        super().focusOutEvent(ev)
        self.done()

    def insertFromMimeData(self, src):
        super().insertFromMimeData(src)
        self.done()

