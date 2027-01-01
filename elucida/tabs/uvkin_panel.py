"""UV-Vis-Kinetik und Titration mit der neuen Oberfläche: jede Reihe ein Chip (ihre Spektren zusammen umbenennen, zeigen,
entfernen); „Auswertung“ stellt Kinetik oder Titration und darin Spektren, den Verlauf bei einer Wellenlänge oder die
Auswertung daraus: Eyring bzw. Bindungskonstante (`uvkin_fits_panel`)."""

from PySide6.QtGui import QTextDocumentFragment

from elucida.app import curve_colors as CCOL
from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import uvvis as core
from elucida.tabs import base as TABS
from elucida.tabs.auto_panel import AutoPanelTab
from elucida.tabs.epr import sci_signed
from elucida.tabs.panel_tab import PanelTab
from elucida.tabs.uvkin import UNIT_S, UVKinTab, fmt_t
from elucida.tabs.uvkin_fits import BIND, EYRING
from elucida.tabs.uvkin_fits_panel import FitTopics

VIEWS = (("spectra", "trace", EYRING), ("titr", "titr_trace", BIND))   # [Kinetik | Titration][Spektren | Verlauf | Auswertung]


class UVKinPanel(FitTopics, AutoPanelTab, UVKinTab):
    GUIDE_EXTRA = "eyring_button"
    OPEN = "eval"
    DISPLAY_EXTRA = {"axes": {}}
    CARDS = ((("uvkin_eval", "uvkin_spectra", "uvkin_sel"), "hand", "", None, "hand"),)

    def replaced(self):
        return self.cmb_view, self.cmb_series, self.table, self.ed_series

    # -- Reihen als Chips ----------------------------------------------------------------------------------
    def rows_of(self, name):
        return [e for e in self.st["entries"] if str(e.get("series", "")).strip() == name]

    def names(self):
        return list(dict.fromkeys(n for n in (str(e.get("series", "")).strip() for e in self.st["entries"]) if n))

    def is_empty(self):
        return not self.st["entries"] and not self.st.get("eyring")      # k-Werte lassen sich auch ohne Spektren eintragen

    def item_rows(self):
        if self.view() in VIEWS[1]:                           # Titration: nach Äquivalenten, die Reihen spielen keine Rolle
            return [], -1
        used, trace, out = list(self.series_rows()), self.view() == "trace", []
        own = self.st.get("series_colors") or {}
        for n in self.names():
            title = core.unit_html(n)
            plain = QTextDocumentFragment.fromHtml(title).toPlainText()
            on = any(e.get("use", True) for e in self.rows_of(n))
            color = own.get(n) or CCOL.by_place(self.main, "uvkin", used.index(n))[0] if trace and n in used else None
            out.append({"title": title, "plain": plain, "tip": f"{plain} · {len(self.rows_of(n))} {T('uvkin_col_n')}", "visible": on,
                        "color": color})
        cur = self.pview["sel"] if self.pview["sel"] in self.names() else self.shown_series()[0] if self.view() == "spectra" else None
        return out, self.names().index(cur) if cur in self.names() else -1

    def chosen(self):
        return self.names()[self.items_current] if 0 <= self.items_current < len(self.names()) else None

    def pick_item(self, i):
        names = self.names()
        if not 0 <= i < len(names):
            return
        if names[i] == self.pview["sel"] and self.pview["open"] == "item":
            self.pview["sel"] = None
            self.sync_panel()
            return self.show_topic(None)
        self.pview["sel"] = names[i]
        k = self.cmb_series.findData(names[i])
        if k >= 0 and self.shown_series()[0] != names[i]:
            self.cmb_series.setCurrentIndex(k)                # „Spektren“ zeigt die gewählte Reihe
        self.sync_panel()
        self.show_topic("item")

    def color_item(self, i, c):
        self.st["series_colors"] = dict(self.st.get("series_colors") or {}, **{self.names()[i]: c})
        self.timer.start()
        self.sync_soon()

    def _changed_rows(self):
        self.fill_table()
        self.fill_series()
        self.timer.start()
        self.sync_soon()

    def show_item(self, i, on):
        for e in self.rows_of(self.names()[i]):
            e["use"] = bool(on)
        self._changed_rows()

    def move_item(self, src, dst):
        names = self.names()
        names.insert(dst, names.pop(src))
        place = {n: k for k, n in enumerate(names)}
        self.st["entries"].sort(key=lambda e: place.get(str(e.get("series", "")).strip(), len(names)))
        self._changed_rows()

    def remove_item(self, i):
        name = self.names()[i]
        if self.remove_data([e for e in self.st["entries"] if str(e.get("series", "")).strip() == name], core.si_units(name)):
            self.pview["sel"] = None
            self.sync_soon()

    def _rename(self, text):
        name, text = self.chosen(), text.strip()
        if not name or not text or text == name:
            return
        if self.st.get("series") == name:
            self.st["series"] = text
        for e in self.rows_of(name):
            e["series"] = text
        own = self.st.get("series_colors") or {}
        if name in own:
            self.st["series_colors"] = {text if k == name else k: v for k, v in own.items()}
        self.pview["sel"] = text
        self._changed_rows()

    def item_data(self, i):
        return self.rows_of(self.names()[i])

    def fill_chip_menu(self, m, i):
        on = self.chips.sig[i]["visible"]
        if self.chips.sig[i]["color"]:
            m.addAction(T("pan_color_tip"), lambda: self.ask_color(i))
        m.addAction(T("pan_hide" if on else "pan_show"), lambda: self.show_item(i, not on))
        m.addAction(STYLE.icon("trash"), T("pan_remove_series"), lambda: self.remove_item(i))

    def build_item(self, t):
        self._plan()
        t.field(T("ov_name"), P.Line.on(lambda: self.chosen() or "", self._rename))
        self.sw_color = P.Swatch(T("pan_color_tip"))
        self.sw_color.clicked.connect(lambda: self.ask_color(self.items_current))
        self.row_color = t.field(T("ov_color"), self.sw_color)
        self.sw_use = P.Toggle(None, T("pan_visible"))
        self.sw_use.toggled.connect(lambda on: self.items_current >= 0 and self.show_item(self.items_current, on))
        t.field(T("pan_visible"), self.sw_use)
        t.add(P.Note(lambda: self._series_note(self.chosen())))
        b = P.TextButton(T("pan_remove_series"), "trash", tip=T("pan_remove"))
        b.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(b)

    def _series_note(self, name):
        if not name:
            return ""
        out, s = [f"{len(self.rows_of(name))} {T('uvkin_col_n')}"], self.series_summary(name) if isinstance(self.rows_data, dict) else None
        if s is not None:
            out.append(f"0–{fmt_t(s['dur'])} {self.unit_used}")
            if s["fit"]:
                out.append(f"k = {sci_signed(s['fit']['k'])} {self.unit_used}⁻¹")
        return " · ".join(out)

    # -- Auswertung ------------------------------------------------------------------------------------------
    _read = None                                              # während eines Abgleichs: (Datei, Nummer) -> Probe

    def sample_of(self, e):
        """Ein Abgleich fragt je Spektrum viele Male, jede Frage prüft die Datei (zusammen ~100 ms): dort einmal je Spektrum."""
        if self._read is None:
            return super().sample_of(e)
        key = e["file"], e["idx"]
        if key not in self._read:
            self._read[key] = super().sample_of(e)
        return self._read[key]

    def sync_panel(self):
        self._read = {}
        try:
            super().sync_panel()
        finally:
            self._read = None

    def build_eval(self):
        t = self.topic("eval", T("uvkin_eval"))
        self._add_dock("eval", "chart", T("uvkin_eval"))
        self._places += [(self.cmb_view, "eval"), (self.cmb_series, "eval")]
        self.seg_kind = t.add(P.Segment([T("pan_kinetics"), T("pan_titration")]))
        self.seg_form = t.add(P.Segment([T("uvkin_spectra"), T("pan_course"), T("uve_short")]))
        for seg in (self.seg_kind, self.seg_form):
            seg.changed.connect(self._pick_view)
        self.build_source(t)
        self.build_result(t)
        f = t.field
        head = lambda key, row: (t.group(T(key)), row())[1]                              # noqa: E731
        self.fields = {
            "lam": f(T("uvkin_lam"), *self.at(P.Stepper(self.sp_lam, start=lambda: self.lam_used or 400.0)), tip=self.sp_lam.toolTip()),
            "win": f(T("uvkin_win"), *self.at(P.Stepper(self.sp_win)), tip=self.sp_win.toolTip()),
            "tol": f(T("uvtit_tol"), *self.at(P.Stepper(self.sp_tol)), tip=self.sp_tol.toolTip()),
            "y": head("pan_axes", lambda: f(T("uvkin_y"), *self.at(P.Select(self.cmb_y, texts={"abs": T("pan_as_measured"), "rel": T("pan_rel_first")})))),
            "unit": f(T("uvkin_unit"), *self.at(P.Select(self.cmb_unit))),
            "fit": head("grp_fit", lambda: self.add_switch(t, T("epr_kin_fit"), self.cb_fit)),
            "end": self.add_switch(t, T("kin_end"), self.cb_end, T("kin_end_tip"))}
        t.add(P.Note(self._fit_note))
        self.build_binding(t)
        self.build_eyring(t)

        t = self.topic("list", T("uvkin_spectra"))
        self._add_dock("list", "table", T("uvkin_spectra"))
        self._places.append((self.table, "list"))
        self.ln_free = P.Line.on(lambda: "", self._fill_free, hint=T("uvkin_series_ph"))
        self.row_free = t.field("", self.ln_free, tip=T("uvkin_series_tip"))
        self.time_head = ""
        self.build_volumes(t)
        self.spectra = t.add(P.RowList(self._spec_row, heads=[
            ("name", T("ov_name"), True),
            (lambda w: next((x for x in (w.t, w.eq, w.vol) if not x.isHidden()), None), lambda: self.time_head),
            ("ser", T("uvkin_series"))]))
        self.build_fill(t)
        super().build_eval()

    # -- Spektren: Häkchen, Zeit bzw. Äquivalente und Reihe in der Zeile ----------------------------------------------
    def _spec_row(self, i):
        on, name, t = P.Toggle(), P.NameLabel(), P.label("", "text2")
        on.setToolTip(T("pan_in_fit"))
        t.setFixedWidth(58)
        t.setAlignment(P.Qt.AlignCenter)
        eq = P.Number(3, -1, 1e4, 0.1, 58, T("uvtit_eq_tip"), trim=True)   # −1 = keine Angabe, 0 Äquivalente gibt es
        eq.setSpecialValueText("–")
        vol = P.Number(2, -1, 1e6, 5, 58, T("uvb_v_tip"), trim=True)
        vol.setSpecialValueText("–")
        vol.edited.connect(lambda v: self.put_volume(i, v))
        ser = P.Line.on(lambda: self._spec(i).get("series", ""), lambda text: self._put(i, 2, text), width=72, hint="–", grow=True)
        ser.setToolTip(T("uvkin_series_tip"))
        off = P.IconButton("trash", T("pan_remove"), danger=True)
        w = P.row(name, t, eq, vol, ser, off, on)
        w.layout().setStretch(0, 1)
        w.on, w.name, w.t, w.eq, w.vol, w.ser = on, name, t, eq, vol, ser
        on.clicked.connect(lambda v: self._put(i, 0, P.Qt.Checked if v else P.Qt.Unchecked))
        eq.edited.connect(lambda v: self._put(i, 4, f"{v:g}" if v >= 0 else ""))
        off.clicked.connect(lambda: self.drop_spectrum(i))
        return w

    def _spec(self, i):
        """Eintrag der i-ten gezeigten Zeile ({} = gerade entfernt)."""
        rows = self.spectra.rows if hasattr(self, "spectra") else ()
        e = getattr(rows[i], "entry", None) if i < len(rows) else None
        return e if self._place(e) is not None else {}

    def _place(self, e):
        return next((k for k, x in enumerate(self.st["entries"]) if x is e), None)

    def _put(self, i, col, value):
        """Wert in die Zeile der Tabelle, die denselben Eintrag trägt."""
        k = self._place(self._spec(i))
        if k is not None:
            it = self.table.item(k, col)
            it.setCheckState(value) if col == 0 else it.setText(value)

    def _sorted(self, titr):
        """Reihenfolge der Zeilen: was die Ansicht zeigt zuerst, Titration nach Äquivalenten, Kinetik je Reihe wie geladen."""
        es, names = self.st["entries"], self.names()
        if titr:
            return sorted(range(len(es)), key=lambda k: (es[k].get("eq") is None, es[k].get("eq") or 0.0))
        place = {n: k for k, n in enumerate(names)}
        return sorted(range(len(es)), key=lambda k: place.get(str(es[k].get("series", "")).strip(), len(names)))

    def drop_spectrum(self, i):
        k = self._place(self._spec(i))
        if k is None:
            return
        if self.remove_data([self.st["entries"][k]]):
            self.sync_soon()

    def _free(self):
        """Spektren, die noch zu keiner Reihe gehören (Kinetik)."""
        return [e for e in self.st["entries"] if not str(e.get("series", "")).strip() and e.get("eq") is None]

    def _fill_free(self, text):
        for e in self._free():
            e["series"] = text.strip()
        self.ln_free.clear()
        self._sync_view_combo()
        self._changed_rows()

    def _sync_list(self):
        es, titr = self.st["entries"], self.view() in VIEWS[1]
        start = {}
        for n in self.names():
            ts = [t for t in ((self.sample_of(e) or {}).get("time") for e in self.rows_of(n) if e.get("use", True)) if t]
            start[n] = min(ts) if ts else None
        used = getattr(self, "unit_used", None)                 # vor dem ersten Zeichnen noch unbekannt
        unit = used if used in UNIT_S and self.view() == "trace" else \
            self.unit(max([((self.sample_of(e) or {}).get("time") - t0).total_seconds() for n, t0 in start.items() if t0
                           for e in self.rows_of(n) if (self.sample_of(e) or {}).get("time")] or [0.0]))
        bind = self.view() == BIND
        self.time_head = (T("uvb_v_total_col") if self.pview.get("vol_total") else T("uvb_v_step_col")) if bind else \
            T("uvtit_eq_col") if titr else f"<i>t</i> [{unit}]"
        shown = self.part.entries() if bind else [es[k] for k in self._sorted(titr)]
        for n, (w, e) in enumerate(zip(self.spectra.set_count(len(shown), [id(e) for e in shown]), shown)):
            w.entry = e
            w.ser.pull()
            w.on.setChecked(bool(e.get("use", True)))
            w.name.setText(e["label"])
            s, t0 = self.sample_of(e) or {}, start.get(str(e.get("series", "")).strip())
            tip = f"{s['time']:%Y-%m-%d %H:%M}" if s.get("time") else T("uvkin_time") + ": –"
            w.name.setToolTip(f"{e['label']}\n{tip}" if s else f"{e['label']}\n{T('uvkin_missing')}")
            w.t.setText(fmt_t((s["time"] - t0).total_seconds() / UNIT_S[unit]) if t0 and s.get("time") else "–")
            w.t.setVisible(not titr)
            w.eq.setVisible(titr and not bind)
            w.ser.setVisible(not bind)                        # die Titration kennt keine Reihen
            w.vol.setVisible(bind)
            if bind and not w.vol.hasFocus():
                v = self.volume_shown(n, shown)
                w.vol.set_value(-1.0 if v is None else v)
            if not w.eq.hasFocus():
                w.eq.set_value(e["eq"] if e.get("eq") is not None else -1.0)
        n = len(self._free()) if not titr else 0
        self.row_free.setVisible(n > 0)
        self.row_free.label.setText(T("pan_no_series", n=n))

    def _pick_view(self, _i):
        self.cmb_view.setCurrentIndex(self.cmb_view.findData(VIEWS[self.seg_kind.current][self.seg_form.current]))

    def _fit_note(self):
        """Ergebnis je Reihe unter dem Schalter (dieselben Zahlen wie auf der Ergebnisseite)."""
        if self.view() != "trace" or not self.st["fit"] or not isinstance(self.rows_data, dict):
            return ""
        out = []
        for n in self.rows_data:
            s = self.series_summary(n)
            if s and s["fit"]:
                half = f", t½ = {s['fit']['half']:.3g} {self.unit_used}" if s["fit"]["half"] is not None else ""
                out.append(f"{core.si_units(n)}: k = {sci_signed(s['fit']['k'])} {self.unit_used}⁻¹{half}, R² = {core.r2_text(s['fit']['r2'])}")
        return "\n".join(out)

    def sync_topics(self):
        super().sync_topics()
        v = self.view()
        kind = next(i for i, vs in enumerate(VIEWS) if v in vs)
        self.seg_kind.set_current(kind, tell=False)
        self.seg_form.items = self.seg_form.items[:2] + [T("uvb_short" if kind else "uve_short")]
        self.seg_form.set_current(VIEWS[kind].index(v), tell=False)
        self.seg_form._parts_now()
        self.seg_form.update()
        read = v in ("trace", "titr_trace") or v == EYRING and self.part.source() == "fits"
        on = {"lam": read, "win": read, "y": v == "trace",
              "unit": v in ("spectra", "trace"),
              "tol": v == "titr", "fit": v == "trace",
              "end": v == "trace" and self.st["fit"] or v == EYRING and self.part.source() == "fits"}
        for k, w in self.fields.items():
            w.setVisible(on[k])
        self.sync_fits()
        self._sync_list()
        if self.items_current >= 0:
            d = self.chips.sig[self.items_current]
            self.topics["item"].title = d["title"]
            self._quiet(self.sw_use, d["visible"])
            self.row_color.setVisible(bool(d["color"]))        # „Spektren“ trägt den Farbverlauf der Zeit
            self.sw_color.color = d["color"] or "#000000"
            self.sw_color.update()

    def curve_clicked(self, curve):
        names = self.names()
        if curve.get("label") in names:
            return self.pick_item(names.index(curve["label"]))
        k = next((k for k, c in enumerate(self.F.curves) if c is curve), None)
        rows = self.series_rows().get(self.shown_series()[0]) or []
        rows = [r for r in rows if r["time"] is not None] + [r for r in rows if r["time"] is None]
        if self.view() == "spectra" and k is not None and k < len(rows):      # Spektrum angeklickt: seine Zeile zeigen
            self.show_topic("list")
            w = self.spectra.rows[next(i for i in range(len(self.st["entries"])) if self._spec(i) is rows[k]["e"])]
            self.card.show_widget(w)
            w.flash()

    def curve_tools(self, c, i):
        """Verlauf: Reihe und Spektrum dieses Punkts. Spektren: dieses Spektrum und seine Wellenlänge."""
        names, view = self.names(), self.view()
        off = lambda e: (T("cp_uv_off"), "eyeoff", lambda: self._use_entry(e, False), T("cp_uv_off_tip"))             # noqa: E731
        if c.get("label") in names:
            k = names.index(c["label"])
            rows = [r for r in self.series_rows().get(names[k]) or [] if r["time"] is not None]
            return {"color": lambda color: self.color_item(k, color), "hide": (T("pan_hide"), lambda: self.show_item(k, False)),
                    "acts": [off(rows[i]["e"])] if view == "trace" and len(rows) == len(c["x"]) else []}
        if view not in ("spectra", "titr"):
            return {}
        lam = round(float(c["x"][i]))
        e = self._entry_of(c)
        return {"acts": [(T("cp_uv_lam", lam=lam), "target", lambda: self.sp_lam.setValue(lam), T("cp_uv_lam_tip"))] + ([off(e)] if e is not None else [])}

    def _use_entry(self, e, on):
        e["use"] = bool(on)
        if self.view() == "trace":                            # der Punkt ist weg: nicht still seinen Nachbarn wählen
            self.picker.clear()
        self._changed_rows()

    def _entry_of(self, c):
        """Eintrag eines gezeichneten Spektrums (dieselben Messwerte) oder None."""
        return next((r["e"] for rows in self.series_rows().values() for r in rows if r["x"] is c["x"] and r["y"] is c["y"]), None)

    def look_curves(self, t):
        t.add(P.Note(lambda: T("pan_time_colors") if self.view() == "spectra" else ""))

    # -- x ist nur bei „Spektren“ die Wellenlänge (x_auto/x_min/x_max), sonst Zeit oder Äquivalente --------------------------
    def shown_range(self, k):
        if k == "x" and self.view() not in ("spectra", "titr"):
            return PanelTab.shown_range(self, k)
        return super().shown_range(k)

    def set_range(self, k, lim):
        if k == "x" and self.view() not in ("spectra", "titr"):
            return PanelTab.set_range(self, k, lim)
        super().set_range(k, lim)
