"""elucida/tabs/ea_report.py - Elementaranalyse aus einem Bericht (PDF, Bild) im Thema „EA“ des Tabs IR + EA: gelesene Zahlen mit
Bildausschnitt, nichts angekreuzt; in die Felder „gefunden“ kommt nur, was der Nutzer ankreuzt und übernimmt."""
from pathlib import Path

from PySide6.QtWidgets import QFileDialog

from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import ocr as OCR
from elucida.formats import report_tables as RT
from elucida.si import lines as SI
from elucida.tabs import report_pick as RP


class EaReport:
    """Mischklasse für `IRMSPanel`. Zustand: `ea_doc` (Datei), `ea_from` {„file“, „ea_found“, „ea_found2“} (Herkunft)."""

    def _build_ea_doc(self, t, have):
        self._ea_sample = ""                                                  # Probenname einer Textdatei
        self._ea_cands, self._ea_state, self._ea_hidden, self._ea_ticks, self._ea_els = [], "", 0, set(), {}
        b = P.TextButton(T("eax_add"), "open", tip=T("eax_add_tip"))
        b.clicked.connect(self.choose_ea_doc)
        self.only(t.line(b), lambda: have() and not self.st.get("ea_doc"))
        t.add(P.Note(self._ea_origin))
        on = lambda: bool(self.st.get("ea_doc"))                                          # noqa: E731
        self.only(t.head(T("eax_title")), on)
        t.add(P.Note(lambda: T("eax_sample", s=self._ea_sample) if self._ea_sample else ""))
        t.add(P.Note(lambda: T("eax_how_txt" if RT.is_text(self.st["ea_doc"]) else "eax_how") if self._ea_cands else ""))
        self.list_ea = t.add(P.RowList(lambda _k: self._ea_row()))
        t.add(P.Note(lambda: (RP.state_text(self._ea_state) or ("" if self._ea_cands else T("eax_none"))) if on() else "", css=STYLE.NOTE_CSS))
        t.add(P.Note(lambda: T("eax_hidden", n=self._ea_hidden) if self._ea_hidden else ""))
        one, two, off = (P.TextButton(T(k), icon) for k, icon in (("eax_take", "check"), ("eax_take2", "check"), ("eax_close", "trash")))
        one.clicked.connect(lambda: self.take_ea("ea_found"))
        two.clicked.connect(lambda: self.take_ea("ea_found2"))
        off.clicked.connect(lambda: self.remove_data("ea_doc"))
        self.only(t.line(one, two), lambda: on() and bool(self._ea_cands))
        self.only(t.line(off), on)

    def choose_ea_doc(self):
        if not self.main.ensure_project():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("eax_file"), self.main.settings.value("last_dir", ""),
                                           f"{T('eax_file')} (*.pdf *.txt {' '.join('*' + e for e in OCR.IMAGE_EXT)});;{T('flt_all')}")
        if p:
            self.load_ea_doc(p)

    def load_ea_doc(self, p):
        try:
            RT.read_ea(p) if RT.is_text(p) else RT.needs_ocr(p)          # unlesbar: Grund statt leerer Karte
        except ValueError as ex:
            return self.main.error(str(ex))
        self.st["ea_doc"] = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
        self._ea_ticks, self._ea_els = set(), {}
        self.timer.start()
        self.sync_soon()

    def _ea_row(self):
        w = RP.CandRow(self._ea_tick)
        w.sel = P.Select(None, 110)
        w.sel.set_items([(T("lab_choose"), None)] + [(e, e) for e in SI.EA_ELEMENTS])
        w.sel.picked.connect(lambda v: self._ea_els.__setitem__(w.key, v))
        w.extra.field(T("eax_element"), w.sel)
        return w

    def _ea_tick(self, key, on):
        (self._ea_ticks.add if on else self._ea_ticks.discard)(key)

    def take_ea(self, field):
        """Angekreuzte Zahlen in die Felder „gefunden“ bzw. „2. Messung“: je Element genau eine. -> übernommen?"""
        got = {}
        for c in self._ea_cands:
            if c["id"] not in self._ea_ticks:
                continue
            el = c["element"] or self._ea_els.get(c["id"])
            if el is None:
                return self.main.error(T("eax_no_el", t=c["value"]))
            if el in got:
                return self.main.error(T("eax_twice", el=el))
            got[el] = c["value"]
        if not got:
            return False
        eds = self.ea_found_ed if field == "ea_found" else self.ea_found2_ed
        for el, v in got.items():
            eds[el].setText(v)
        src = dict(self.st.get("ea_from") or {}, file=Path(self.st["ea_doc"]).name)
        src[field] = dict(src.get(field) or {}, **got)
        self.st["ea_from"] = src
        self._ea_ticks = set()
        self.changed()
        return True

    def _ea_origin(self):
        """Welche eingetragenen Werte noch genau aus dem Bericht stammen."""
        src = self.st.get("ea_from") or {}
        els = [el for el in SI.EA_ELEMENTS if any((self.st.get(k) or {}).get(el) == v for k in ("ea_found", "ea_found2")
                                                  for e, v in (src.get(k) or {}).items() if e == el)]
        return T("eax_from", f=src.get("file", ""), els=", ".join(els)) if els else ""

    def sync_panel(self):
        """Kandidaten lesen, bevor sich die Hinweise der Karte auffrischen."""
        p = self.st.get("ea_doc")
        d, self._ea_state = RP.read(self, p, RT.read_ea) if p else (None, "")
        self._ea_cands, self._ea_hidden = RP.ea_rows(d, SI.EA_ELEMENTS) if d else ([], 0)
        self._ea_sample = (d or {}).get("sample", "")
        super().sync_panel()

    def _sync_ea_doc(self):
        p = self.st.get("ea_doc")
        for w, c in zip(self.list_ea.set_count(len(self._ea_cands), [(p, c["id"]) for c in self._ea_cands]), self._ea_cands):
            text = " ".join(x for x in (c["element"] or "?", c["value"], f"({c['run']})" if c["run"] else "") if x)
            w.show_cand((p, c["id"]), P.elided(text, 44), c["crop"], c["id"] in self._ea_ticks, c["row"])
            w.key = c["id"]
            w.extra.setVisible(c["element"] is None)
            w.sel.show_data(self._ea_els.get(c["id"]))
