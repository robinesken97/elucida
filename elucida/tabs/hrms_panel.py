"""HRMS-Tab mit der neuen Oberfläche: Bericht und Rohdaten sind je ein Chip; Ion, gefundener Wert, LC-Peak und Fremdpeaks sind
die Themen. Rechnung, Zustand, Abbildung, Export und SI kommen unverändert aus `HRMSTab`."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGroupBox, QRadioButton, QVBoxLayout

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import ms_flags as FLAGS
from elucida.tabs import hrms as MS
from elucida.tabs.file_panel import FilePanelTab, menu_at, put_number, row_keys

DRAWN = ("axes", "curves", "texts", "font")                  # Themen, die ein gezeichnetes Spektrum brauchen
OWN = ("name", "formula", "ions")


class ImageSelect(P.Select):
    """Bilder des Berichts mit kurzem Namen; die Größe in Pixeln steht im Tooltip der Einträge."""

    def pull(self, *_):
        self.texts = {self.src.itemData(i): self.src.itemText(i).rpartition(" · ")[0] for i in range(1, self.src.count())}
        self.texts[0] = T("ms_img_none_plain")
        super().pull()
        for i in range(self.count()):
            self.setItemData(i, self.src.itemText(i), Qt.ToolTipRole)


class HRMSPanel(FilePanelTab, MS.HRMSTab):
    OPEN = "found"
    KINDS = ("report", "raw")
    FILE_FIELDS = {"report": "ms_file", "raw": "ms_raw"}
    MORE = ("own", "size")
    _drawn = False                                            # schon einmal gezeichnet (vorher ist jedes Bild leer)

    @property
    def DROP(self):
        return [T(k) for k in ("choose", "remove", "ms_copy", "ms_take_compound", "ms_own_add", "ms_own_reset")]

    def replaced(self):
        return self.cmb_found, self.tbl_cand, self.tbl_flags, self.tbl_own

    def arrange(self):
        """Prüfung, Rohdaten und Isotope als Tabellen auf einer Seite „Ergebnisse“."""
        super().arrange()
        self.page_res = QGroupBox(T("tab_results"))
        v = QVBoxLayout(self.page_res)
        self._heads = [(self._ms_head, self.tbl_ms), (STYLE.table_head(T("ms_raw"), self.tbl_raw), self.tbl_raw),
                       (STYLE.table_head(T("ms_show_calc"), self.tbl_iso), self.tbl_iso)]
        for w in [x for pair in self._heads for x in pair] + [self.lbl_ms_info, self.lbl_ms_warn]:
            v.addWidget(w)
        v.addStretch(1)
        self.to_right(self.page_res, T("tab_results"))

    def result_empty(self):
        for head, t in self._heads:
            head.setVisible(t.rowCount() > 0)
            t.setVisible(t.rowCount() > 0)
        return super().result_empty() + [(self.page_res, not any(t.rowCount() for _h, t in self._heads))]

    # -- Dateien ----------------------------------------------------------------------------------------
    def files(self):
        st, out = self.st, []
        for key, field, name in (("report", "ms_file", "ms_file"), ("raw", "ms_raw", "ms_raw")):
            if st.get(field):
                p = Path(st[field])
                out.append((key, p.name, T(name) + ("" if p.exists() else "\n" + T("pan_unreadable"))))
        return out

    def add_files(self):
        menu_at(self.btn_files, [(T("pan_ms_add_report"), self.choose_ms, T("ms_file_tip")),
                                 (T("pan_ms_add_raw"), self.choose_raw, T("ms_raw_tip")),
                                 (T("msx_add"), self.choose_mzml, T("msx_tip"))])

    def choose_mzml(self):
        ps = self.pick_files(T("msx_add"), f"mzML (*.mzML *.mzml);;{T('flt_all')}")
        for p in ps[:1]:
            self.load_raw(p)

    def file_texts(self, key):
        return T(f"pan_ms_other_{key}"), T(f"pan_ms_remove_{key}")

    def change_file(self, key):
        self.choose_ms() if key == "report" else self.choose_mzml() if MS.MZ.is_mzml(self.st.get("ms_raw") or "") else self.choose_raw()

    def drop_file(self, key):
        return self.remove_data("ms_raw" if key == "raw" else "ms_file")

    def item_report(self, t):
        t.add(P.Note(self.report_note))
        self._img = t.field(T("pan_ms_image"), *self.at(ImageSelect(self.cmb_img)), tip=T("ms_img_tip"))
        self._take = t.line(self.push(T("pan_ms_take"), "compound", self.take_compound, T("ms_take_compound_tip")))

    def report_note(self):
        tag = self.lbl_ms._tag.strip(" ()")
        return " · ".join(x for x in ("" if tag == T("ms_pdf_kind_text") else tag, (self.ms_report() or {}).get("ionisation")) if x)

    def item_raw(self, t):
        t.add(P.Note(lambda: (self.ms_raw() or {}).get("instrument") or ""))
        ed = P.Line.on(lambda: self.st.get("ms_scans") or "", self._scans_edited, hint=T("msx_scans_ph"))
        self._scans = t.field(T("msx_scans"), ed, tip=T("msx_scans_tip"))
        t.add(P.Note(self.scans_note))

    def _scans_edited(self, text):
        self.set_scans(text)
        self.sync_soon()

    def scans_note(self):
        p, raw = self.st.get("ms_raw"), self.ms_raw()
        if raw is None or not MS.MZ.is_mzml(p):
            return ""
        return T("msx_note", k=len(raw["spectra"]), n=len(self.mz_index(p)["scans"]))

    # -- Themen -----------------------------------------------------------------------------------------
    def build_eval(self):
        t = self.topic("ion", T("ms_adduct"))
        t.add(P.Note(self.lbl_formula, css="color: palette(text);"))
        self._part = t.field(T("ms_part"), *self.at(P.Select(self.cmb_part)), tip=T("ms_part_tip"))
        t.field(T("pan_ms_measured"), *self.at(P.Select(self.cmb_adduct)))
        t.field(T("ms_ionis"), *self.at(P.Select(self.cmb_ionis)), tip=T("ms_ionis_tip"))
        t.add(P.Note(lambda: getattr(self, "ionis_note", "")))
        self._own = [t.field(T("pan_ms_expr"), *self.at(P.Line.of(self.ed_own)), tip=T("ms_own_tip")),
                     t.field(T("pan_ms_charge"), self.entry(self.sp_own_z), tip=T("ms_own_tip"))]
        self.sp_own_z.setPrefix("")
        t.add(P.Note(self.lbl_own_err))
        t.add(P.Note(self.calc_note, css="color: palette(text);"))
        self._iso = [t.head(T("ms_show_calc")), self.add_switch(t, T("pan_ms_mirror"), self.cb_calc, T("ms_show_calc_long"))]
        t.add(P.Note(self.iso_note, css="color: palette(text);"))
        self._add_dock("ion", "compound", T("ms_adduct"))

        t = self.topic("found", T("kpi_found"))
        self.list_found = t.add(P.RowList(self._found_row, 2, [("on", "<i>m</i>/<i>z</i>", True), ("src", T("col_source"), True), ("dev", T("col_dev"))]))
        self.stands_for(self.list_found, self.cmb_found, self.tbl_cand)
        manual = P.Entry(self.sp_manual, T("pan_enter"), trim=False)
        self.sp_manual.valueChanged.connect(lambda _v: self.manual_edited())
        t.field(T("pan_ms_manual"), *self.at(manual), tip=T("ms_manual_tip"))
        t.add(P.Note(lambda: T("pan_ms_pick") if self.has_spectrum() else ""))
        t.add(P.Note(self.found_note))
        t.add(P.Note(self.lbl_ms_warn))
        self.txt_ms.document().documentLayout().documentSizeChanged.connect(self._fit_line)
        self._line = [t.head(T("line_ms")), t.add(self.moved(self.txt_ms)),
                      t.line(self.push(T("pan_ms_copy"), "copy", lambda: MS.copy_rich(*self._ms_line), T("ms_copy")))]
        self._add_dock("found", "target", T("kpi_found"))

        t = self.topic("lc", T("pan_ms_lc"))
        t.add(self.moved(self.ccanvas))
        self.rt = [P.Number(decimals=2, lo=0, hi=999, step=0.05, width=76, tip=T("ms_chrom_tip")) for _ in "ab"]
        for n in self.rt:
            n.edited.connect(lambda _v: self.rt_edited())
        t.field(T("pan_range"), self.rt[0], "–", self.rt[1], unit="min", tip=T("ms_chrom_tip"))
        self.stands_for(self.rt[0], self.sp_rt_lo, self.sp_rt_hi, self.cb_rt_auto)
        self._rt_back = t.line(self.push(T("pan_auto_again"), "reset", lambda: self.cb_rt_auto.setChecked(True), T("ms_rt_auto_tip")))
        t.add(P.Note(self.raw_note))
        self._add_dock("lc", "nmrv_peaks", T("pan_ms_lc"), T("ms_rt"))

        t = self.topic("flags", T("pan_ms_flags"))
        self.list_flags = t.add(P.RowList(self._flag_row, 2, [("mz", "<i>m</i>/<i>z</i>", True), ("hint", T("ov_name"), True), ("dev", T("col_dev"))]))
        self.stands_for(self.list_flags, self.tbl_flags)
        t.add(P.Note(self.lbl_flags))
        self.sp_flag_ppm.valueChanged.connect(lambda _v: self.flag_ppm_edited())
        t.field(T("ms_flag_ppm"), *self.at(P.Stepper(self.sp_flag_ppm)), tip=T("ms_flag_ppm_tip"))
        t.add(P.Note(lambda: T("pan_ms_flags_note") if self.tbl_flags.rowCount() else ""))
        self._add_dock("flags", "flask", T("pan_ms_flags"), T("ms_flag_tip"))

        t = self.topic("own", T("ms_own_card"))
        t.add(P.Note(lambda: T("ms_own_empty") + "." if not self.tbl_own.rowCount() else T("pan_ms_own_note")))
        self.list_own = t.add(P.RowList(self._own_row, heads=[(lambda w, c=c: w.eds[c], T(f"ms_own_{n}")) for c, n in enumerate(OWN)]))
        self.stands_for(self.list_own, self.tbl_own)
        t.add(P.Note(lambda: self.lbl_own_bad.text() if all(r["formula"] for r in self.own_rows()) else ""))
        t.line(self.push(T("ms_own_add"), "add", self.own_new, T("ms_own_card_tip"), soft=True))
        self._own_off = t.line(self.push(T("pan_ms_own_clear"), "trash", lambda: self.own_store([]), T("ms_own_reset_tip")))

    def look_texts(self, t):
        self.add_switch(t, T("ms_mz_labels"), self.cb_mzlab, T("ms_mz_labels_long"))

    def has_spectrum(self):
        """Gezeichnetes Spektrum (nicht: Bild aus dem Bericht, nichts)."""
        return getattr(self.F, "cfg", None) is not None

    # -- Ion --------------------------------------------------------------------------------------------
    def calc_note(self):
        return f"calc. m/z {self._ion[2]:.4f}" if self._ion else ""

    def iso_note(self):
        """Gemessene Isotopenpeaks gegen berechnete (dieselben Zahlen wie auf der Ergebnisseite)."""
        t = self.tbl_iso
        cell = lambda r, c: t.item(r, c).text()                                                  # noqa: E731
        return "\n".join(T("pan_ms_iso", m=cell(r, 0), a=cell(r, 1), b=cell(r, 2)) for r in range(t.rowCount()))

    # -- gefundener Wert: alle Quellen in einer Liste, die gewählte markiert -------------------------------
    def choices(self):
        """[(Kennung, m/z, Quelle, gewählt?, Tooltip, dieses Ion?)]: Auswahl des Tabs, danach die Kandidaten eines PDF/Scans. Ein
        gewählter Kandidat bleibt an seiner Stelle, die Liste ordnet sich beim Anklicken nicht um."""
        st, c, out = self.st, self.cmb_found, []
        val = {"raw": self._lc["mz"] if self._lc else None, "pick": st.get("found_pick"), "pdf": st.get("found_pdf"),
               "ocr": st.get("found_ocr"), "manual": st.get("found_manual")}
        cands, chosen = {v for v, _line in self._cands}, None
        for i in range(c.count()):
            d, text = c.itemData(i), c.itemText(i)
            if d in ("pdf", "ocr") and val[d] in cands:
                chosen = val[d] if i == c.currentIndex() else chosen
                continue
            other = isinstance(d, float) and "ppm" not in text    # Zeile eines anderen Ions im Bericht
            src = text.partition("(")[2].rstrip(")") if other else T("pan_ms_src_" + (d if d in val else "report"))
            if d == "raw":
                src += f", n = {self._lc['n']}"
            out.append((d, d if isinstance(d, float) else val[d], src, i == c.currentIndex(), text, not other))
        got = {v for _d, v, *_x in out}
        src = T("pan_ms_src_" + ("ocr" if (self.ms_report() or {}).get("kind") == "ocr" else "pdf"))
        for r, (v, _line) in enumerate(self._cands):
            if v not in got:
                out.append((("cand", v), v, src, v == chosen, self.tbl_cand.item(r, 0).toolTip(), True))
        return out

    def _found_row(self, _k):
        on, src, dev = QRadioButton(), P.label("", "text2"), P.label("", "text")
        on.setAutoExclusive(False)
        on.setMinimumHeight(26)
        src.setWordWrap(True)
        w = P.row(on, src, dev)
        w.layout().setStretch(1, 1)
        on.clicked.connect(lambda: self.choose_found(w.key))
        w.on, w.src, w.dev = on, src, dev
        return w

    def found_note(self):
        """Hinweise des Tabs, die zum nächsten Schritt gehören; Abweichung und Erklärung des Mittels stehen schon in der Karte
        oder auf der Ergebnisseite."""
        _a, c, f = self._ms_vals or (None, None, None)
        skip = {T("ms_raw_note")} | ({T("ms_dev", ppm=MS.dev_text(MS.ppm(f, c)))} if f is not None and c else set())
        return "\n".join(T("pan_ms_choose") if x == T("ms_cand_choose") else x for x in self.lbl_ms_info.text().split("\n") if x and x not in skip)

    def choose_found(self, key):
        if isinstance(key, tuple):
            self.candidate_clicked(next(r for r, (v, _l) in enumerate(self._cands) if v == key[1]))
        else:
            self.cmb_found.setCurrentIndex(self.cmb_found.findData(key))
        self.sync_soon()

    def _sync_found(self):
        rows, colors, rules = self.choices(), STYLE.colors(), self.si_rules()
        for w, (_d, v, src, on, tip, same) in zip(self.list_found.set_count(len(rows), [r[0] for r in rows]), rows):
            dev = MS.ppm(v, self._ion[2]) if self._ion and same else None
            is_calc = isinstance(w.key, tuple) and f"{v:.4f}" == f"{self._ion[2]:.4f}"
            flag = self._flags.get(float(v))
            w.on.setText(f"{v:.4f}")
            w.on.setChecked(on)
            w.src.setText(src)
            w.dev.setText("" if dev is None else T("ms_cand_is_calc") if is_calc else f"{MS.dev_text(dev)} ppm")
            bad = flag or is_calc or dev is not None and MS.dev_ok(dev, v, self._ion[2], rules) is False
            w.dev.setStyleSheet(f"color: {colors['note' if bad else 'text']};")
            w.setToolTip(tip if tip.startswith("<") else "\n".join([tip] + ([flag[0]] if flag else [])))

    # -- LC-Peak ----------------------------------------------------------------------------------------
    def rt_edited(self):
        self.rt_selected(*sorted(n.value() for n in self.rt))

    def raw_note(self):
        t = self.tbl_raw
        return T("pan_ms_raw", **{k: t.item(0, c).text() for c, k in enumerate(("n", "rt", "scans", "sd"))}) if t.rowCount() else ""

    # -- Fremdpeaks ---------------------------------------------------------------------------------------
    def _flag_row(self, _k):
        mz, hint, dev = P.label("", "text"), P.NameLabel(role="text2"), P.label("", "text2")
        w = P.row(mz, hint, None, dev)
        w.layout().addStrut(24)
        w.mz, w.hint, w.dev = mz, hint, dev
        return w

    def _sync_flags(self):
        t = self.tbl_flags
        for r, w in enumerate(self.list_flags.set_count(t.rowCount())):
            mz, dev, hint = (t.item(r, c).text() for c in range(3))
            w.mz.setText(mz)
            w.dev.setText(f"{dev} ppm")
            w.hint.setText(hint)
            w.setToolTip(t.item(r, 0).toolTip())

    def _fit_line(self, size):
        """Fertige Zeile: Feld so hoch wie ihr Text."""
        e = self.txt_ms
        e.setFixedHeight(int(size.height()) + 1 + max(2, e.height() - e.viewport().height()))

    def _own_row(self, k):
        eds = [P.Line.on(lambda c=c: self.own_text(k, c), lambda s, c=c: self.tbl_own.item(k, c).setText(s), w_, hint=T(f"ms_own_{n}"))
               for c, (n, w_) in enumerate(zip(OWN, (84, 84, 114)))]
        for e, n in zip(eds, OWN):
            e.setToolTip(T(f"ms_own_{n}"))
            P.name_fields(T(f"ms_own_{n}"), [e])
        off = P.IconButton("trash", T("pan_ms_own_off"), danger=True)
        off.clicked.connect(lambda: self.own_store([r for i, r in enumerate(self.own_rows()) if i != k]))
        w = P.row(*eds, None, off, spacing=6)
        w.eds = eds
        return w

    def own_text(self, k, c):
        it = self.tbl_own.item(k, c)
        return it.text() if it is not None else ""

    def own_new(self):
        FLAGS.save_own(self.main.settings, self.own_rows() + [dict(name="", formula="", ions="M+H;M+Na")])
        self.fill_own()
        self.sync_panel()
        self.list_own.rows[-1].eds[0].setFocus()

    def own_store(self, rows):
        """Liste dieses Computers neu setzen; sie steht nicht im Projekt, deshalb mit eigenem „Rückgängig“."""
        old = self.own_rows()

        def put(x):
            FLAGS.save_own(self.main.settings, x)
            self.fill_own()
            self.render()
        put(rows)
        self.tell(T("pan_ms_own_gone"), links=[(T("act_undo"), lambda: put(old))])

    # -- Klick ins Spektrum ---------------------------------------------------------------------------------
    def click_free(self):
        return super().click_free() and self.has_spectrum()

    def spectrum_clicked(self, ev):
        """Ein Klick auf einen Peak übernimmt ihn nur, solange die Liste der Werte offen ist (sonst öffnet er sie)."""
        if self.pview["open"] == "found":
            super().spectrum_clicked(ev)

    def figure_clicked(self, ev):
        F = self.F
        text = self.dragger is not None and self.dragger.label_key_at(ev) is not None
        if F.ax.bbox.contains(ev.x, ev.y) and not text and not (F.legend is not None and F.legend.contains(ev)[0]):
            return self.open_row("found")
        super().figure_clicked(ev)

    # -- Abgleich -----------------------------------------------------------------------------------------
    def render(self, *a, **kw):
        self._drawn = True
        super().render(*a, **kw)

    def sync_empty(self):
        super().sync_empty()
        if self.F is None and self.files() and self.empty_guide is not None:
            key = "raw" if self.st.get("ms_raw") else "pdf" if self.cmb_img.count() > 1 else "report"
            self.empty_guide.label.setText(f"<p style='font-size:15px'>{T('pan_ms_none_' + key)}</p>")
            self.empty_guide.fit_width()

    def compound_changed(self):
        super().compound_changed()
        self.sync_soon()

    def sync_topics(self):
        super().sync_topics()
        st, raw = self.st, self.ms_raw() is not None
        self._img.setVisible(self.cmb_img.count() > 1)
        self._take.setVisible(bool((self.ms_report() or {}).get("structure")))
        # Ion
        self._scans.setVisible(bool(st.get("ms_raw")) and MS.MZ.is_mzml(st["ms_raw"]))
        self._part.setVisible(self.cmb_part.count() > 0)
        self.show_rows(self._own, st.get("adduct") == "own")
        self.show_rows(self._iso, self.has_spectrum())
        # Gefunden
        self._sync_found()
        self.show_rows(self._line, bool(self._ms_line[0]))
        # LC-Peak
        own = bool(st.get("ms_rt"))
        for n, sp in zip(self.rt, (self.sp_rt_lo, self.sp_rt_hi)):
            put_number(n, sp.value(), own)
        self._rt_back.setVisible(own)
        self.offer("lc", raw)
        # Fremdpeaks
        self._sync_flags()
        rows = self.own_rows()
        for w in self.list_own.set_count(len(rows), row_keys(len(rows))):
            for e in w.eds:
                e.pull()
        self._own_off.setVisible(len(rows) > 1)
        if self._drawn:
            for k in DRAWN:
                self.offer(k, self.has_spectrum())
