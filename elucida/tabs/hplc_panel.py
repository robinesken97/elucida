"""HPLC + TGA mit der neuen Oberfläche: jede Messung ein Chip, das Bild zeigt die gewählte; die Themen der Leiste folgen ihrer Art
(Integration, ee und dr | Zeilen des Berichts | Stufen | Peaks). Grenzen zieht man im Bild auf oder tippt sie ein, jede Wahl beginnt
leer. Der Zustand steht direkt im Eintrag (core/lab_curves.py), alte Bedienelemente gibt es nicht."""
import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QSizePolicy

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import lab_curves as LC
from elucida.formats import report_tables as RT
from elucida.tabs import base as TABS
from elucida.tabs import report_pick as RP
from elucida.tabs.file_panel import SpanPanelTab, put_number
from elucida.tabs.hplc import GAP, HplcTab
from elucida.tabs.sec import numbers

KIND_TOPICS = {"chrom": ("peaks", "ratio", "with"), "report": ("rows", "ratio"), "tga": ("steps", "with"), "dsc": ("heat", "with")}
OWN_TOPICS = {k for ks in KIND_TOPICS.values() for k in ks}
NAME_W, NUM_W, RES_W = 84, 58, 74


class Spans(P.RowList):
    """Tabelle zu einer Liste von Bereichen im Eintrag, eine Zeile je Bereich: Bezeichnung, von, bis, Ergebnis, Papierkorb; am
    Ende auf Wunsch eine leere Zeile zum Eintippen, die erst mit beiden Grenzen gilt. first(w) -> Feld der ersten Spalte (sonst
    „Peak 1“), extra(w) ergänzt die fertige Zeile; result: Kopf der Ergebnisspalte (Text oder Funktion)."""

    def __init__(self, tab, key, tip, title, result, first=None, extra=None):
        super().__init__(self._row, heads=[("first", title, True), (lambda w: w.nums[0], T("col_from")), (lambda w: w.nums[1], T("col_to")),
                                           ("res", result)])
        self.tab, self.name, self.tip, self.first_of, self.extra_of, self.blank = tab, key, tip, first, extra, False
        self.hint = ""                                         # Platzhalter der ersten Spalte statt „Peak 1“

    def items(self):
        e = self.tab.current_entry()
        return [] if e is None else LC.peaks_of(e) if e["kind"] == "chrom" else e.get(self.name) or []

    def _row(self, k):
        w = P.Topic()
        w.key, w.res = None, P.label("", "text", strong=True)
        w.res.setAlignment(Qt.AlignCenter)
        w.res.setFixedWidth(RES_W)
        w.nums = [P.Number(decimals=3, lo=-300, hi=1e5, step=0.1, width=NUM_W, trim=True, tip=T("pan_range_tip")) for _ in "ab"]
        w.off = P.IconButton("trash", self.tip, danger=True)
        w.first = self.first_of(w) if self.first_of is not None else P.label("", "text")
        w.first.setMinimumWidth(NAME_W)
        w.first.setMaximumWidth(P.CARD_W)
        w.first.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        w.line = w.add(P.row(w.first, *w.nums, w.res, w.off, spacing=6))
        w.line.layout().setStretch(0, 1)
        for n in w.nums:
            n.edited.connect(lambda _v, n=n: self._edited(w, n))
        w.off.clicked.connect(lambda: self.drop(w.key))
        if self.extra_of is not None:
            self.extra_of(w)
        return w

    def _edited(self, w, n):
        n.touched = True
        a, b = (n.value() for n in w.nums)
        if w.key == "new":
            if a < b and all(n.touched for n in w.nums):
                self.add(a, b)
            return
        if a < b:
            self.tab.change_span(self.name, w.key, a=a, b=b)
        for n in w.nums:
            n.set_bad(not a < b)

    def add(self, a, b):
        self.blank = False
        self.tab.add_span(self.name, a, b)

    def drop(self, key):
        if key == "new":
            self.blank = False
            return self.tab.sync_soon()
        self.tab.drop_span(self.name, key)

    def new(self):
        self.blank = True
        self.tab.sync_panel()
        w = self.rows[-1]
        for n in w.nums:
            n.touched = False
            n.set_bad(False)
            n.set_value(0.0)
        w.nums[0].setFocus()
        w.nums[0].selectAll()

    def show(self, results):
        """results: {Kennung: (Ergebnistext, Tooltip)}"""
        its = self.items()
        rows = self.set_count(len(its) + bool(self.blank), [x["id"] for x in its] + ["new"] * bool(self.blank))
        for k, w in enumerate(rows):
            x = its[k] if k < len(its) else None
            if hasattr(w.first, "setPlaceholderText"):
                w.first.setPlaceholderText(self.hint or T("lab_peak_no", n=k + 1))
                w.first.setEnabled(x is not None)             # erst die Grenzen, dann Name oder Solvat
                w.first.pull()
            else:
                w.first.setText(T("lab_peak_no", n=k + 1))
            text, tip = results.get(x["id"], ("", "")) if x else ("", "")
            w.res.setText(text)
            w.res.setToolTip(tip)
            for n, q in zip(w.nums, "ab"):
                if not hasattr(n, "touched"):
                    n.touched = True
                if x is not None:
                    put_number(n, x[q])
            if hasattr(w, "more"):
                w.more.setVisible(x is not None)
        return list(zip(its, rows))


class HplcPanel(SpanPanelTab, HplcTab):
    OPEN = "peaks"
    X_FIELDS = False                                          # Bereich je Messung in `axes`

    def replaced(self):
        return (self.btn_add,)

    # -- Messungen --------------------------------------------------------------------------------------
    def item_rows(self):
        out, cur, now = [], -1, self.current_entry()
        for i, e in enumerate(self.entries()):
            kind = {"chrom": T("sk_chrom"), "report": T("eax_title"), "tga": "TGA", "dsc": "DSC"}[e["kind"]]
            r = self._results.get(e["uid"])
            tip = [e["label"], kind] + ([T("pan_unreadable")] if isinstance(r, Exception) else [])
            out.append({"title": P.elided(e["label"], 30), "plain": e["label"], "tip": " · ".join(tip), "visible": True,
                        "color": None if e["kind"] == "report" else self.color_of(e)})
            if e is now:
                cur = i
        return out, cur

    def chip_current(self):
        """Das Bild zeigt immer genau eine Messung: ihr Chip bleibt gewählt, auch wenn ihre Karte zu ist."""
        return self.items_current

    def pick_item(self, i):
        es = self.entries()
        if not 0 <= i < len(es):
            return
        if es[i] is self.current_entry():
            return self.show_topic(None if self.pview["open"] == "item" else "item")
        self.st["current"] = es[i]["uid"]
        self.end_span()
        self.render()
        self.main.push_undo()
        self.show_topic("item")

    def loaded(self, new):
        """Karte mit der ersten offenen Frage: fehlende Einheiten stehen bei der Messung, sonst beginnt die Auswertung."""
        e = new[0]
        try:
            c = {} if e["kind"] == "report" else LC.chrom_curve(e, self.data(e)) if e["kind"] == "chrom" else LC.thermal_curve(e, self.data(e))
            asks = "t_unit" in c.get("asks", ()) or c.get("todo")
        except (OSError, ValueError):
            asks = True
        self.sync_panel()
        self.show_topic("item" if asks else KIND_TOPICS[e["kind"]][0])

    def move_item(self, src, dst):
        es = self.entries()
        if TABS.move_item(es, src, dst):
            self.st["entries"] = es
            self.timer.start()

    def color_item(self, i, c):
        self.update_entry(self.entries()[i], color=c)

    def remove_item(self, i):
        if self.remove(self.entries()[i]):
            self.sync_soon()

    def fill_chip_menu(self, m, i):
        if self.entries()[i]["kind"] != "report":
            m.addAction(T("pan_color_tip"), lambda: self.ask_color(i))
        m.addAction(STYLE.icon("trash"), T(self.REMOVE), lambda: self.remove_item(i))

    # -- Karte der Messung ---------------------------------------------------------------------------------
    def put(self, **kw):
        """Angabe zur gezeigten Messung; None nimmt sie zurück."""
        e = self.current_entry()
        if e is not None:
            self.update_entry(e, **kw)
            self.sync_soon()

    def text_field(self, key, hint="", width=P.WIDE_W):
        return P.Line.on(lambda: str((self.current_entry() or {}).get(key) or ""), lambda t: self.put(**{key: t.strip() or None}), width, hint)

    def pick_field(self, key, items):
        """Auswahl, die leer beginnt; items() -> [(Text, Wert)]."""
        s = P.Select(None, P.WIDE_W)
        s.picked.connect(lambda v: self.put(**{key: v}))
        s.refresh = lambda: (s.set_items([(T("lab_choose"), None)] + items()), s.show_data((self.current_entry() or {}).get(key)))
        self._picks.append(s)
        return s

    def number_field(self, key, decimals=2, width=96, tip="", hint="pan_enter", hi=1e5):
        """Angabe als Zahl; 0 = keine Angabe."""
        n = P.Number(decimals=decimals, lo=0, hi=hi, step=1, width=width, trim=True, tip=tip)
        n.setSpecialValueText(T(hint))
        n.edited.connect(lambda v: self.put(**{key: v or None}))
        n.refresh = lambda: put_number(n, float((self.current_entry() or {}).get(key) or 0.0), bool((self.current_entry() or {}).get(key)))
        self._picks.append(n)
        return n

    def build_item(self, t):
        self._picks, self._kind_rows = [], []
        self._cands, self._cand_state, self._exo_file, self._mass_file = [], "", "", None     # füllt sync_panel
        self._rep_signals = []
        only = lambda row, *kinds: self._kind_rows.append((row, kinds)) or row                              # noqa: E731
        t.field(T("ov_name"), P.Line.on(lambda: (self.current_entry() or {}).get("label", ""), self._rename), tip=T("lab_name_tip"))
        self.sw_color = P.Swatch(T("pan_color_tip"))
        self.sw_color.clicked.connect(lambda: self.ask_color(self.items_current))
        only(t.field(T("ov_color"), self.sw_color), "chrom", "tga", "dsc")
        # Chromatogramm
        self.sel_signal = P.Select(None, P.WIDE_W)
        self.sel_signal.picked.connect(lambda i: self.put(signal=i))
        self.row_signal = t.field(T("lab_signal"), self.sel_signal)
        self.row_tunit = t.field(T("lab_tunit"), self.pick_field("t_unit", lambda: [("min", "min"), ("s", "s")]))
        self.row_yunit = t.field(T("lab_yunit"), self.text_field("y_unit", T("lab_yunit_none")))
        self.row_lam = t.field(T("lab_lam"), self.number_field("lam", 0, hi=1200), unit="nm")
        # TGA/DSC
        self.sel_curve, self.sel_piece = P.Select(None, P.WIDE_W), P.Select(None, P.WIDE_W)
        self.sel_curve.picked.connect(lambda i: self.put(curve=i, piece=None))
        self.sel_piece.picked.connect(lambda i: self.put(piece=i))
        self.row_curve, self.row_piece = t.field(T("lab_curve"), self.sel_curve), t.field(T("lab_piece"), self.sel_piece)
        self.unit_rows = {}
        for q, key, units in (("T", "lab_unit_T", ("°C", "K")), ("mass", "lab_unit_y", ("mg", "g", "µg")), ("mass_pct", "lab_unit_y", ("%",)),
                              ("hf", "lab_unit_hf", ("mW", "W/g", "mW/mg", "µW", "W")), ("t", "lab_unit_t", ("min", "s", "h"))):
            s = P.Select(None, P.WIDE_W)
            s.picked.connect(lambda u, q=q: self._set_unit(q, u))
            s.units = units
            self.unit_rows[q] = (t.field(T(key), s), s)
        only(t.field(T("lab_rate"), self.number_field("rate"), unit="K min⁻¹", tip=T("lab_rate_tip")), "tga", "dsc")
        only(t.field(T("lab_gas"), self.text_field("gas", T("lab_gas_ph"))), "tga", "dsc")
        self.sw_pct = P.Toggle(None, T("lab_in_pct"))
        self.sw_pct.toggled.connect(lambda on: self.put(in_pct=on or None))
        self.row_pct = t.field(T("lab_in_pct"), self.sw_pct, tip=T("lab_in_pct_tip"))
        self.ed_cond = self.text_field("cond")
        t.field(T("lab_cond"), self.ed_cond, tip=T("lab_cond_tip"))
        t.add(P.Note(self._host_note))
        off = P.TextButton(T(self.REMOVE), "trash", tip=T("pan_remove"))
        off.clicked.connect(lambda: self.remove_item(self.items_current))
        t.line(off)

    def _rename(self, text):
        if text.strip():
            self.put(label=text.strip())

    def _set_unit(self, q, u):
        own = dict((self.current_entry() or {}).get("units") or {})
        own.pop(q, None)
        for k in (("T", "T_ref") if q == "T" else (q,)):
            if u:
                own[k] = u
            else:
                own.pop(k, None)
        self.put(units=own or None)

    # -- Bereiche ---------------------------------------------------------------------------------------------
    def add_span(self, name, a, b):
        e = self.current_entry()
        a, b = sorted((round(a, 3), round(b, 3)))
        self.update_entry(e, **{name: (e.get(name) or []) + [{"id": uuid.uuid4().hex[:6], "a": a, "b": b}]})

    def change_span(self, name, key, /, **kw):
        e = self.current_entry()
        self.update_entry(e, **{name: [dict(x, **kw) if x["id"] == key else x for x in e.get(name) or []]})

    def drop_span(self, name, key):
        """Bereich entfernen, mit allem, was auf ihn verweist (ee, dr)."""
        e = self.current_entry()
        kw = {name: [x for x in e.get(name) or [] if x["id"] != key] or None}
        if name == "peaks" and e["kind"] == "chrom":
            kw.update({k: None for k in ("ee", "dr") if key in (e.get(k) or [])})
        self.update_entry(e, **kw)

    def span_buttons(self, t, lst):
        """„Im Bild aufziehen“ (bis „Fertig“ mehrmals) und „Grenzen eintippen“."""
        b = self.push(T("lab_pick"), "target", lambda: self.pick_span(lst.name, lst.add), soft=True)
        b.key = lst.name
        self._pick_buttons.append(b)
        t.line(b, self.push(T("lab_type_in"), "add", lst.new))
        t.add(P.Note(lambda: T("lab_pick_how") if self._span_pick and self._span_pick[0] == lst.name else ""))
        return b

    def result_now(self):
        """Ergebnis der gezeigten Messung, wie es Bild und Tabelle zeigen, oder None."""
        e = self.current_entry()
        r = self._results.get(e["uid"]) if e else None
        return None if isinstance(r, Exception) else r

    def todo_note(self):
        """Was noch fehlt, bevor es Zahlen gibt."""
        r = self.result_now()
        return "\n".join(r["todo"]) if r else ""

    # -- Themen --------------------------------------------------------------------------------------------------
    def build_eval(self):
        self._pick_buttons = []
        self._build_peaks()
        self._build_rows()
        self._build_ratio()
        self._build_steps()
        self._build_heat()
        self._build_with()

    # Weitere Messungen derselben Art im selben Bild (Racemat über Probe)
    def _build_with(self):
        t = self.topic("with", T("lab_with"))
        t.add(P.Note(lambda: T("lab_with_how")))
        self.list_with = t.add(P.RowList(lambda _k: RP.CandRow(self.tick_with), 2))
        self.sel_place = P.Select(None, P.WIDE_W)
        self.sel_place.picked.connect(lambda v: self.put(place=v))
        self.num_gap = P.Number(decimals=0, lo=-100, hi=300, step=5, width=96, trim=True, tip=T("lab_gap_tip"))
        self.num_gap.edited.connect(lambda v: self.put(gap=float(v)))
        self.sw_norm = P.Toggle(None, T("lab_norm"))
        self.sw_norm.toggled.connect(lambda on: self.put(norm=on or None))
        self.row_place = t.field(T("lab_place"), self.sel_place)
        self.row_gap = t.field(T("lab_gap"), self.num_gap, unit="%", tip=T("lab_gap_tip"))
        self.row_norm = t.field(T("lab_norm"), self.sw_norm, tip=T("lab_norm_tip"))
        t.add(P.Note(lambda: T("lab_norm_note") if self.normed(self.current_entry() or {"kind": ""}) else ""))
        t.add(P.Note(self._with_note, css=STYLE.NOTE_CSS))
        self._add_dock("with", "traces", T("lab_with"))

    def mates(self, e):
        """Andere Messungen derselben Art."""
        return [x for x in self.entries() if e is not None and x is not e and x["kind"] == e["kind"] != "report"]

    def tick_with(self, uid, on):
        e = self.current_entry()
        self.set_with(e, [u for u in e.get("with") or [] if u != uid] + [uid] * bool(on))
        self.timer.start()
        self.sync_soon()

    def _with_note(self):
        e = self.current_entry()
        return "\n".join(T("lab_with_skip", name=g["label"], why=why) for g, why in self.others(e)[1]) if e and e.get("with") else ""

    def _host_note(self):
        e = self.current_entry()
        h = LC.hosts(self.entries()).get(e["uid"]) if e else None
        return T("lab_with_host", name=h["label"]) if h else ""

    def _sync_with(self, e):
        ms = self.mates(e)
        for w, x in zip(self.list_with.set_count(len(ms), [x["uid"] for x in ms]), ms):
            w.key = x["uid"]
            w.show_cand(x["uid"], x["label"], None, x["uid"] in (e.get("with") or []))
        on = bool(e.get("with"))
        self.row_place.setVisible(on)
        self.sel_place.set_items([(T("lab_place_stack"), "stack"), (T("lab_place_over"), "over")])
        self.sel_place.show_data(e.get("place") or "stack")
        self.row_gap.setVisible(on and e.get("place") != "over")
        put_number(self.num_gap, float(e.get("gap", GAP)))
        self.row_norm.setVisible(on and e["kind"] == "chrom")
        self._quiet(self.sw_norm, bool(e.get("norm")))

    def _build_peaks(self):
        t = self.topic("peaks", T("lab_integration"))

        def named(w):
            w.ed = P.Line.on(lambda: next((x.get("name") or "" for x in self.list_peaks.items() if x["id"] == w.key), ""),
                             lambda s: self.change_span("peaks", w.key, name=s.strip()), NAME_W, grow=True)
            P.name_fields(T("lab_peak_name"), [w.ed])
            return w.ed
        self.h_peaks = t.head(T("lab_heat"))
        self.list_peaks = t.add(Spans(self, "peaks", T("lab_peak_off"), T("lab_peak_name"),
                                      lambda: T("col_area") if len(self.list_peaks.items()) > 1 else "<i>t</i><sub>R</sub>", named))
        t.add(P.Note(lambda: "" if self.list_peaks.items() or self.list_peaks.blank else T("lab_peaks_none")))
        self.span_buttons(t, self.list_peaks)
        t.head(T("lab_eval"))
        t.field(T("lab_base"), self.pick_field("base", lambda: [(T("lab_base_" + k), k) for k in LC.CHR.BASELINES]), tip=T("lab_base_tip"))
        ed = P.Line.on(lambda: ", ".join(f"{v:g}" for v in (self.current_entry() or {}).get("points") or []),
                       lambda s: self.put(points=[v for v, _p in numbers(s, "nm")[0]] or None), P.WIDE_W, T("lab_points_ph"))
        self.b_points = self.push(T("lab_points_pick"), "target", lambda: self.pick_span("points", self._add_point, point=True), soft=True)
        self.b_points.key = "points"
        self._pick_buttons.append(self.b_points)
        self.rows_points = [t.field(T("lab_points"), ed), t.line(self.b_points)]
        x = self.extra(t, "lab_half")
        self.row_half = x.field(T("lab_half"), self.number_field("half", 3, tip=T("lab_half_tip"), hint="off"), tip=T("lab_half_tip"))
        t.add(P.Note(self.todo_note, css=STYLE.NOTE_CSS))
        t.add(P.Note(lambda: T("lab_area_note") if len((self.result_now() or {}).get("rows") or []) > 1 else ""))
        self._add_dock("peaks", "nmrv_integral", T("lab_integration"))

    def _add_point(self, x):
        e = self.current_entry()
        self.put(points=sorted(set((e.get("points") or []) + [round(x, 3)])))

    # Bericht: Zeilen der Peaktabelle bestätigen
    def _build_rows(self):
        t = self.topic("rows", T("lab_rows"))
        self.sel_rep_signal = P.Select(None, P.WIDE_W)
        self.sel_rep_signal.setToolTip(T("lab_rep_signal_tip"))
        self.sel_rep_signal.picked.connect(self.pick_rep_signal)
        self.row_rep_signal = t.field(T("lab_signal"), self.sel_rep_signal)
        t.add(P.Note(lambda: T("lab_rows_how_txt" if RT.is_text(self.current_entry()["file"]) else "lab_rows_how") if self._cands else ""))
        self.list_rows = t.add(P.RowList(lambda _k: self._cand_row()))
        t.add(P.Note(lambda: RP.state_text(self._cand_state) or ("" if self._cands else T("lab_rows_none")), css=STYLE.NOTE_CSS))
        t.add(P.Note(self._sum_note))
        t.add(P.Note(self.todo_note, css=STYLE.NOTE_CSS))
        self._add_dock("rows", "table", T("lab_rows"))

    def pick_rep_signal(self, i):
        """Anderes Signal eines Textberichts: Zeilen, ee, dr und Wellenlänge gehörten zum vorigen."""
        if i != (self.current_entry().get("signal") or 0):
            self.put(signal=i, rows=[], ee=None, dr=None, lam=None, picks=None)

    def _cand_row(self):
        w = RP.CandRow(self.tick_row)
        w.sels = {}
        for _c, q in RP.PEAK_Q:                                # mehrdeutige Zahl: der Nutzer wählt die Lesart
            s = P.Select(None, 110)
            s.picked.connect(lambda v, q=q: self.pick_reading(w.key, q, v))
            w.sels[q] = (w.extra.field(T("lab_q_" + q), s), s)
        return w

    def _sum_note(self):
        sums = [t["area_pct_sum"] for t in {id(c["table"]): c["table"] for c in self._cands}.values() if t["area_pct_sum"] is not None]
        return "\n".join(T("lab_rows_sum", v=f"{v:.2f}") for v in sums)

    def tick_row(self, key, on):
        e = self.current_entry()
        c = next(c for c in self._cands if c["id"] == key)
        rows = [r for r in e.get("rows") or [] if r["id"] != key] + ([RP.peak_entry(c, e.get("picks"))] if on else [])
        kw = {"rows": sorted(rows, key=lambda r: [int(x) for x in r["id"].split(".")])}
        if on:                                                 # Angaben des Berichts, sofern er sie nennt
            kw.update(lam=e.get("lam") or c["table"]["wavelength"], t_unit=e.get("t_unit") or next(
                (x["unit"] for x in c["table"]["columns"] if x["kind"] == "rt" and x["unit"] in LC.TIME), None))
        else:
            kw.update({k: None for k in ("ee", "dr") if key in (e.get(k) or [])})
        self.put(**kw)

    def pick_reading(self, key, q, v):
        e = self.current_entry()
        picks = dict(e.get("picks") or {}, **{f"{key}:{q}": v})
        c = next(c for c in self._cands if c["id"] == key)
        self.put(picks={k: x for k, x in picks.items() if x is not None} or None,
                 rows=[RP.peak_entry(c, picks) if r["id"] == key else r for r in e.get("rows") or []])

    def sync_panel(self):
        """Was die Hinweise der Karten nennen, steht fest, bevor sie sich auffrischen."""
        e, r = self.current_entry(), self.result_now()
        d, self._cand_state = RP.read(self, e["file"], RT.read_peaks) if e and e["kind"] == "report" else (None, "")
        self._rep_signals = RP.signals(d)
        self._cands = RP.peak_rows(d) if d else []
        if self._rep_signals:                                  # Textbericht: eine Tabelle je Signal, gezeigt wird das gewählte
            self._cands = [c for c in self._cands if c["id"].startswith(f"{e.get('signal') or 0}.")]
        dsc = e is not None and e["kind"] == "dsc" and r is not None
        self._exo_file = r["exo_file"] if dsc else ""
        self._mass_file = r["mass_file"] if dsc and r["curve"]["unit"] == "mW" else None
        super().sync_panel()

    def _sync_rows(self, e):
        got, picks = {r["id"] for r in e.get("rows") or []}, e.get("picks") or {}
        self.row_rep_signal.setVisible(bool(self._rep_signals))
        self.sel_rep_signal.set_items(self._rep_signals)
        self.sel_rep_signal.show_data(e.get("signal") or 0)
        unit = lambda c: e.get("t_unit") or next((x["unit"] for x in c["table"]["columns"] if x["kind"] == "rt" and x["unit"] in LC.TIME), "")   # noqa: E731
        for w, c in zip(self.list_rows.set_count(len(self._cands), [(e["uid"], c["id"]) for c in self._cands]), self._cands):
            w.key = c["id"]
            cell = lambda q, c=c: c["cells"][q]["text"] if q in c["cells"] else ""                        # noqa: E731
            text = " · ".join(x for x in (f"{cell('t_R')} {unit(c)}".strip(), cell("area"), cell("percent") and f"{cell('percent').rstrip('% ')} %") if x)
            w.show_cand((e["uid"], c["id"]), text, c["crop"], c["id"] in got, c["row"])
            w.key = c["id"]
            amb = {q: x for q, x in c["cells"].items() if x["ambiguous"]}
            for q, (row, s) in w.sels.items():
                row.setVisible(q in amb)
                if q in amb:
                    s.set_items([(T("lab_reading"), None)] + [(f"{v:g}", v) for v in amb[q]["readings"]])
                    s.show_data(picks.get(f"{c['id']}:{q}"))
            w.extra.setVisible(bool(amb))

    # ee und dr
    def _build_ratio(self):
        t = self.topic("ratio", T("lab_ratio"))
        t.add(P.Note(lambda: T("lab_ratio_note") if self._enough() else T("lab_ratio_none")))
        self.pairs, self.ratio_rows = {}, []
        for k in ("ee", "dr"):
            head, sels = t.head(T("lab_" + k)), []
            self.ratio_rows.append(head)
            for i, name in enumerate(("lab_peak_a", "lab_peak_b")):
                s = P.Select(None, P.WIDE_W)
                s.picked.connect(lambda v, k=k, i=i: self._pair(k, i, v))
                sels.append(s)
                self.ratio_rows.append(t.field(T(name), s))
            if k == "dr":
                self.sel_resp = P.Select(None, P.WIDE_W)
                self.sel_resp.picked.connect(lambda v: self.put(response=v))
                self.row_resp = t.field(T("lab_response"), self.sel_resp)
                self.num_resp = P.Number(decimals=4, lo=0, hi=1e4, step=0.01, width=96, trim=True)
                self.num_resp.setSpecialValueText(T("pan_enter"))
                self.num_resp.edited.connect(lambda v: self.put(response=v or "own"))
                self.row_factor = t.field(T("lab_factor"), self.num_resp)
            res = P.label("", "text", strong=True)
            self.pairs[k] = (sels, res, t.field(k, res))
        t.add(P.Note(self.todo_note, css=STYLE.NOTE_CSS))
        self._add_dock("ratio", "chart", T("lab_ratio"))

    def _enough(self):
        return len((self.result_now() or {}).get("rows") or []) > 1

    def _pair(self, k, i, v):
        ids = list((self.current_entry().get(k) or [None, None]))
        ids[i] = v
        self.put(**{k: ids if any(ids) else None})

    def _sync_ratio(self, e, r):
        rows, on = r["rows"] if r else [], self._enough()
        items = [(T("lab_choose"), None)] + [(T("lab_peak_n", n=x["n"], t=x.get("name") or f"{x['t_R']:.2f}"), x["id"]) for x in rows]
        for w in self.ratio_rows:
            w.setVisible(on)
        for k, (sels, res, line) in self.pairs.items():
            for s, v in zip(sels, e.get(k) or (None, None)):
                s.set_items(items)
                s.show_data(v if any(v == d for _t, d in items) else None)
            got = r[k] if r else None
            res.setText("" if not got else f"{LC.core.round_half_up(got['ee'], 1):.1f} %" if k == "ee" else
                        ":".join(f"{LC.core.round_half_up(v, 0):.0f}" for v in got["dr"]))
            line.setVisible(bool(got))
        resp = e.get("response")
        self.sel_resp.set_items([(T("lab_choose"), None), (T("lab_response_equal"), "equal"), (T("lab_response_own"), "own")])
        self.sel_resp.show_data(resp if resp in (None, "equal") else "own")
        dr = on and all(e.get("dr") or [None])
        self.row_resp.setVisible(dr)
        self.row_factor.setVisible(dr and resp not in (None, "equal"))
        if resp not in (None, "equal"):
            put_number(self.num_resp, 0.0 if resp == "own" else float(resp))

    # TGA
    def _build_steps(self):
        t = self.topic("steps", T("lab_steps"))

        def solvate(w):
            w.ed = P._chem_line()
            w.ed._setup(lambda: next((x.get("solvate") or "" for x in self.list_steps.items() if x["id"] == w.key), ""),
                        lambda s: self.change_span("steps", w.key, solvate=s.strip()), NAME_W, T("lab_solvate_ph"))
            w.ed.setToolTip(T("lab_solvate_tip"))
            P.name_fields(T("lab_solvate"), [w.ed])
            return w.ed

        def calculated(w):                                     # zum gemessenen Verlust darüber: der aus dem Solvat berechnete
            w.calc = P.label("", "text2")
            w.calc.setFixedWidth(RES_W)
            w.calc.setAlignment(Qt.AlignCenter)
            gap = P.QWidget()
            gap.setFixedWidth(w.off.sizeHint().width())
            w.more = P.ruled(w.add(P.row(P.label(T("lab_calc_word"), "text2"), None, w.calc, gap, spacing=6)), dense=True)
            w.more.joined = True
        self.list_steps = t.add(Spans(self, "steps", T("lab_step_off"), T("lab_solvate"), "Δ<i>m</i>", solvate, calculated))
        self.list_steps.hint = T("lab_solvate_ph")
        t.add(P.Note(lambda: "" if self.list_steps.items() or self.list_steps.blank else T("lab_steps_none")))
        self.span_buttons(t, self.list_steps)
        t.head(T("lab_eval"))
        t.field(T("lab_reference"), self.pick_field("reference", lambda: [(T("lab_ref_" + k), k) for k in ("limit", "start")]))
        x = self.extra(t, "lab_half_tga")
        x.field(T("lab_half"), self.number_field("half", 1, tip=T("lab_half_tip"), hint="off"), unit="K", tip=T("lab_half_tip"))
        t.add(P.Note(self.todo_note, css=STYLE.NOTE_CSS))
        self._add_dock("steps", "baseline", T("lab_steps"))

    # DSC
    def _build_heat(self):
        t = self.topic("heat", T("lab_heat"))
        def onset(w):
            w.base = [P.Number(decimals=1, lo=-300, hi=2000, step=1, width=NUM_W, trim=True, tip=T("pan_range_tip")) for _ in "ab"]
            for n in w.base:
                n.edited.connect(lambda _v: self._base_edited(w))
            w.base_off = P.IconButton("trash", T("pan_range_off"), danger=True)
            w.base_off.clicked.connect(lambda: self.change_span("peaks", w.key, base=None))
            w.on = P.label("", "text", strong=True)
            w.on.setFixedWidth(RES_W)
            w.on.setAlignment(Qt.AlignCenter)
            w.b_base = self.push(T("lab_onset_pick"), "target", lambda: self.pick_span(("base", w.key), lambda a, b: self._set_base(w.key, a, b)))
            w.lab = P.label(T("lab_onset"), "text2")
            w.lab.setMinimumWidth(NAME_W)
            w.more = P.ruled(w.add(P.row(w.lab, w.b_base, *w.base, w.on, w.base_off, spacing=6)), dense=True)
            w.more.layout().setStretch(0, 1)
            w.more.joined = True
        self.list_heat = t.add(Spans(self, "peaks", T("lab_peak_off"), T("lab_peak_name"), "Δ<i>H</i> [J g⁻¹]", extra=onset))
        t.add(P.Note(lambda: "" if self.list_heat.items() or self.list_heat.blank else T("lab_heat_none")))
        self.span_buttons(t, self.list_heat)
        t.head(T("lab_eval"))
        t.field(T("lab_exo_dir"), self.pick_field("exo", lambda: [(T("lab_up"), "up"), (T("lab_down"), "down")]))
        t.add(P.Note(lambda: T("lab_exo_file", v=self._exo_file) if self._exo_file and not (self.current_entry() or {}).get("exo") else ""))
        self.row_mass = t.field(T("lab_mass"), self.number_field("mass", 3), unit="mg")
        t.add(P.Note(lambda: T("lab_mass_file", v=f"{self._mass_file:g}") if self._mass_file and not (self.current_entry() or {}).get("mass") else ""))
        x = self.extra(t, "lab_window")
        x.field(T("lab_window"), self.number_field("window", 1, tip=T("lab_window_tip"), hint="auto"), unit="K", tip=T("lab_window_tip"))
        x.field(T("lab_half"), self.number_field("half", 1, tip=T("lab_half_tip"), hint="off"), unit="K", tip=T("lab_half_tip"))
        t.add(P.Note(self.todo_note, css=STYLE.NOTE_CSS))
        t.add(P.Note(lambda: T("lab_molar_none") if self.list_heat.items() and self.molar_mass() is None else ""))
        self._add_dock("heat", "nmrv_peaks", T("lab_heat"))

    def _set_base(self, key, a, b):
        self.change_span("peaks", key, base=sorted((round(a, 1), round(b, 1))))
        self.end_span()

    def _base_edited(self, w):
        a, b = (n.value() for n in w.base)
        for n in w.base:
            n.set_bad(not a < b)
        if a < b:
            self._set_base(w.key, a, b)

    # -- Aussehen ----------------------------------------------------------------------------------------------------
    def build_look(self):
        t = self.topic("curves", T("pan_curves"))
        c = self.tf_card
        t.field(T("pan_line_w"), *self.at(P.Stepper(c.sp_line)), tip=c.sp_line.toolTip())
        self.sw_area, self.sw_limits = P.Toggle(None, T("lab_show_area")), P.Toggle(None, T("lab_show_limits"))
        self.sw_area.toggled.connect(lambda on: self._show("show_area", on))
        self.sw_limits.toggled.connect(lambda on: self._show("show_limits", on))
        self.row_area, self.row_limits = t.field(T("lab_show_area"), self.sw_area), t.field(T("lab_show_limits"), self.sw_limits)
        self.role_rows(t)
        self._add_dock("curves", "curve", T("pan_curves"))

    def look_texts(self, t):
        self.sel_labels = P.Select(None, P.WIDE_W)
        self.sel_labels.picked.connect(lambda v: self._show("peak_labels", v))
        self.row_labels = t.field(T("lab_labels"), self.sel_labels)

    def _show(self, key, v):
        self.st[key] = v
        self.timer.start()

    # -- Themen je Art der Messung --------------------------------------------------------------------------------------
    def topic_has(self, key):
        e = self.current_entry()
        kind = e["kind"] if e else None
        if key == "with" and not self.mates(e):
            return False
        if key in OWN_TOPICS:
            return key in KIND_TOPICS.get(kind, ())
        if key in self.LOOK:
            return self.F is not None
        return super().topic_has(key)

    def curve_clicked(self, curve):
        if curve.get("uid") not in (None, self.current_entry()["uid"]):
            return self.open_row("with")                       # mit ins Bild genommen: dort steht sie in der Liste
        self.open_row(KIND_TOPICS[self.current_entry()["kind"]][0])

    def curve_tools(self, c, i):
        es, cur = self.entries(), self.current_entry()
        k = next((k for k, e in enumerate(es) if e["uid"] == c.get("uid")), -1)
        if k < 0:
            return {}
        out = {"color": lambda color: self.color_item(k, color)}
        if es[k] is cur:
            self._limit_note = ""
            out["acts"], out["note"] = self._limit_acts(cur, round(float(c["x"][i]), 3)), self._limit_note
        else:                                                  # mit ins Bild genommen: nur dort wieder heraus
            out["hide"] = T("pan_hide"), lambda: self.tick_with(es[k]["uid"], False)
        return out

    def _limit_acts(self, e, x):
        """Grenzen eines Peaks bzw. einer Stufe, DSC auch der Basislinie für den Onset: zwei Klicks (der erste wartet in `pview`)."""
        kind = e["kind"]
        name, unit = ("steps" if kind == "tga" else "peaks"), ("" if kind == "chrom" else " °C")
        spans = LC.peaks_of(e) if kind == "chrom" else e.get(name) or []
        at, tx = self.pview.get("limit"), f"{x:g}{unit}".replace("-", "−")
        what = T("cp_lab_" + kind)

        def first(key=None):
            self.pview["limit"] = (e["uid"], x, key)
            self.picker.sync()

        def done(fn=None):
            self.pview.pop("limit", None)
            fn() if fn is not None else self.picker.sync()
        if at is not None and at[0] == e["uid"] and (at[2] is None or any(s["id"] == at[2] for s in spans)):
            a, b = sorted((at[1], x))
            go = (lambda: self.add_span(name, a, b)) if at[2] is None else (lambda: self._set_base(at[2], a, b))
            text = T("cp_lab_to", what=what if at[2] is None else T("cp_lab_onset"), a=f"{a:g}".replace("-", "−"), b=f"{b:g}{unit}".replace("-", "−"))
            self._limit_note = T("cp_lab_wait", what=what if at[2] is None else T("cp_lab_onset"), x=f"{at[1]:g}{unit}".replace("-", "−"))
            return [(text, "target", lambda: done(go))] * (a < b) + [(T("cancel"), "close", done)]
        s = next((s for s in spans if s["a"] <= x <= s["b"]), None)
        if s is not None:
            return [(T("cp_lab_a", what=what, x=tx), "left", lambda: self.change_span(name, s["id"], a=x))] * (x > s["a"]) + \
                [(T("cp_lab_b", what=what, x=tx), "right", lambda: self.change_span(name, s["id"], b=x))] * (x < s["b"]) + \
                [(T("cp_lab_off", what=what), "trash", lambda: self.drop_span(name, s["id"]))]
        out = [(T("cp_lab_from", what=what, x=tx), "target", first, T("cp_lab_from_tip"))]
        if kind == "dsc" and spans:
            near = min(spans, key=lambda s: min(abs(s["a"] - x), abs(s["b"] - x)))
            out.append((T("cp_lab_from", what=T("cp_lab_onset"), x=tx), "baseline", lambda: first(near["id"]), T("cp_lab_from_tip")))
        return out

    def figure_clicked(self, ev):
        """Klick auf ein Label eines Peaks öffnet seine Zeile, alles andere wie überall."""
        key = self.dragger.label_key_at(ev) if self.dragger else None
        for pre, lst in (("label_pk_", self.list_peaks), ("label_st_", self.list_steps), ("label_dsc_", self.list_heat)):
            if key and key.startswith(pre):
                self.open_row(KIND_TOPICS[self.current_entry()["kind"]][0])
                w = next((w for w in lst.rows if w.key == key[len(pre):]), None)
                return self.card.show_widget(w) if w is not None else None
        super().figure_clicked(ev)

    # -- Abgleich ----------------------------------------------------------------------------------------------------------
    def render(self, *a, **kw):
        super().render(*a, **kw)
        g, e = self.empty_guide, self.current_entry()
        if g is None:
            return
        if self.F is None and e is not None:                   # Bericht oder unlesbare Datei: ein Satz statt der Anleitung
            g.label.setText(f"<p style='font-size:15px'>{T('lab_none' if e['kind'] == 'report' else 'lab_unreadable')}</p>")
        else:
            g.refill()
        if g.btn is not None:
            g.btn.setVisible(e is None)
        g.fit_width()

    def refresh_summary(self):
        super().refresh_summary()
        if self.F is None and self.entries() and self.lbl_methods is not None and self.right_tabs.currentWidget() is self.si_page:
            self.lbl_methods.setText(self.methods_text(marked=True))      # Bericht: Text ohne Abbildung

    def compound_changed(self):
        super().compound_changed()
        self.sync_soon()

    def sync_topics(self):
        super().sync_topics()
        e = self.current_entry()
        for b in self._pick_buttons:
            on = bool(self._span_pick) and self._span_pick[0] == b.key
            text = T("lab_pick_done") if on else T("lab_points_pick" if b.key == "points" else "lab_pick")
            if b.text() != text:
                b.setText(text)
                b.updateGeometry()
        if e is None:
            return
        kind, r = e["kind"], self.result_now()
        self.topics["item"].title = e["label"]
        for w in self._picks:
            w.refresh()
        for row, kinds in self._kind_rows:
            row.setVisible(kind in kinds)
        self.sw_color.color = self.color_of(e)
        self.sw_color.update()
        self.ed_cond.setPlaceholderText(T("lab_cond_ph_" + kind))
        self._sync_file(e, kind, r)
        R = LC.core.round_half_up
        rows = {x["id"]: x for x in (r or {}).get("rows") or []}
        if kind == "chrom":
            pct = len(rows) > 1
            self.list_peaks.show({k: (f"{R(x['percent'], 1):.1f} %" if pct else f"{x['t_R']:.2f}", f"t_R {x['t_R']:.3f}, {LC.CHR.sig(x['area'], 4)}")
                                  for k, x in rows.items()} if r else {})
            self.h_peaks.show_count(len(self.list_peaks.items()))
            self.show_rows(self.rows_points, e.get("base") == "points")
        elif kind == "tga":
            for x, w in self.list_steps.show({k: (f"−{R(x['res']['loss'], 2):.2f} %" if x["res"] else "–", x["why"]) for k, x in rows.items()}):
                calc = rows.get(x["id"], {}).get("calc")
                w.calc.setText(f"−{R(calc, 2):.2f} %" if calc is not None else "")
                w.more.setVisible(calc is not None)
        elif kind == "dsc":
            self._sync_heat(e, r, rows)
        else:
            self._sync_rows(e)
        if kind in ("chrom", "report"):
            self._sync_ratio(e, r)
        self._sync_with(e)
        # Aussehen
        self._quiet(self.sw_area, bool(self.st["show_area"]))
        self._quiet(self.sw_limits, bool(self.st["show_limits"]))
        self.row_area.setVisible(kind in ("chrom", "dsc"))
        self.row_limits.setVisible(kind in ("tga", "dsc"))
        for _sw, line in self.role_swatches:
            line.setVisible(kind in ("chrom", "dsc") and self.st["show_area"])
        self.row_labels.setVisible(kind == "chrom")
        self.sel_labels.set_items([(T("lab_lab_" + (k or "none")), k) for k in ("t", "pct", "both", "name", "")])
        self.sel_labels.show_data(self.st["peak_labels"])

    def _sync_file(self, e, kind, r):
        """Zeilen der Karte, die von der Datei abhängen: Signale, Kurven, Abschnitte, fehlende Einheiten."""
        try:
            d = self.data(e)
        except (OSError, ValueError):
            d = None
        c = r["curve"] if r and kind != "report" else None
        sig_ = [(s["label"] or str(i + 1), i) for i, s in enumerate(d["signals"])] if kind == "chrom" and d else []
        self.row_signal.setVisible(len(sig_) > 1)
        self.sel_signal.set_items(sig_)
        self.sel_signal.show_data(int(e.get("signal") or 0))
        asks = (c or {}).get("asks") or []
        self.row_tunit.setVisible(kind == "report" or kind == "chrom" and "t_unit" in asks)
        self.row_yunit.setVisible(kind == "chrom" and "y_unit" in asks)
        self.row_lam.setVisible(kind == "report" or kind == "chrom" and c is not None and c["wavelength"] is None)
        th = kind in ("tga", "dsc") and c is not None and d is not None
        curves = [(d["curves"][i]["label"] or str(i + 1), i) for i in c["curves"]] if th else []
        self.row_curve.setVisible(len(curves) > 1)
        self.sel_curve.set_items(curves)
        self.sel_curve.show_data(e.get("curve") if e.get("curve") in [i for _t, i in curves] else curves[0][1] if curves else None)
        runs = c["runs"] if th else []
        self.row_piece.setVisible(len(runs) > 1)
        self.sel_piece.set_items([(T("lab_piece_all"), None)] + [(self._run_text(x), i) for i, x in enumerate(runs)])
        self.sel_piece.show_data(e.get("piece"))
        own = e.get("units") or {}
        for q, (row, s) in self.unit_rows.items():
            k = next((x for x in (("T", "T_ref") if q == "T" else (q,)) if x in asks), None)
            row.setVisible(th and k is not None)
            s.set_items([(T("lab_choose"), None)] + [(u, u) for u in s.units])
            s.show_data(own.get(k))
        self.row_pct.setVisible(kind == "tga" and th and c["unit"] == "mg")
        self._quiet(self.sw_pct, bool(e.get("in_pct")))

    @staticmethod
    def _run_text(x):
        a, b = x["T0"], x["T1"]
        t = T("lab_piece_iso", a=f"{a:.0f}") if abs(b - a) < LC.TURN_K else T("lab_piece_heat" if b > a else "lab_piece_cool", a=f"{a:.0f}", b=f"{b:.0f}")
        return f"{x['seg']}: {t}" if x["seg"] is not None else t

    def _sync_heat(self, e, r, rows):
        self.row_mass.setVisible(bool(r) and r["curve"]["unit"] == "mW")
        res = {}
        for k, x in rows.items():
            a = x["area"]
            res[k] = ("–", x["why"]) if a is None else (f"{LC.CHR.sig(a['dh'])}", f"T_peak {a['T_peak']:.1f} °C" + (
                f", {LC.CHR.sig(a['dH_kJ_mol'])} kJ mol⁻¹" if a["dH_kJ_mol"] is not None else ""))
        for x, w in self.list_heat.show(res):
            base, o = x.get("base"), rows.get(x["id"], {}).get("onset")
            picking = bool(self._span_pick) and self._span_pick[0] == ("base", x["id"])
            w.b_base.setText(T("lab_pick_done" if picking else "lab_onset_pick"))
            w.b_base.setVisible(not base or picking)
            for q in (*w.base, w.on, w.base_off):
                q.setVisible(bool(base))
            w.on.setText(f"{LC.core.round_half_up(o['T_onset'], 1):.1f} °C" if o else "–")
            for n, v in zip(w.base, base or (0.0, 0.0)):
                put_number(n, v)
