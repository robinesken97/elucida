"""elucida/app/column_dialog.py - „Spalten wählen“: gemeinsamer Dialog für Textdateien, die kein Leser eindeutig erkennt
(Elektrochemie, HPLC, TGA/DSC …).

`choose(parent, path, quantities, inspect, read, need)` -> dict(columns={Größe: Spalte}, units={Größe: Einheit}, table, dec) oder
None (abgebrochen). Der Dialog kennt keinen Leser: `inspect(path, table=…, dec=…)` und die Form ihres Ergebnisses sind in
`formats/echem_text`, `chrom_text` und `thermal_text` gleich, `read(Wahl)` ist die Prüfung vor dem Übernehmen (ValueError: der Text
steht im Dialog, er bleibt offen). Nichts wird geraten: die Felder sind leer, was die Spaltenköpfe eindeutig nennen, trägt erst
„Vorschlag übernehmen“ ein, die Einheit kommt aus dem Kopf oder vom Nutzer, und solange etwas fehlt, geht „Übernehmen“ nicht."""
from __future__ import annotations

import os
from pathlib import Path
from typing import NamedTuple

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.formats import textdata as TD

ROWS = 6                                                   # Zeilen der Vorschau


class Quantity(NamedTuple):
    """Größe: Schlüssel des Lesers, Beschriftung, wählbare Einheiten (leer = Größe ohne Einheit)."""
    key: str
    text: str
    units: tuple = ()


def echem(*keys):
    """Größen von `echem_text.read_columns`."""
    all_ = {"E": ("ec_q_E", ("V", "mV")), "I": ("ec_q_I", ("A", "mA", "µA", "nA")), "T": ("ec_q_T", ("s", "min", "h")),
            "cycle": ("ec_q_cycle", ())}
    return [Quantity(k, T(all_[k][0]), all_[k][1]) for k in keys]


class ColumnDialog(QDialog):
    def __init__(self, parent, path, quantities, inspect, read=None, need=(), reason="", several=False):
        super().__init__(parent)
        self.path, self.quantities, self.inspect, self.read = Path(path), list(quantities), inspect, read
        self.need = [tuple(g) for g in need] or [(q.key,) for q in self.quantities]
        self.table = self.dec = self.info = None
        self.error, self.several, self.ask_dec, self.heads, self.own = "", False, False, [], []
        self.lines, _ = TD.read_lines(path)
        self.setWindowTitle(T("cd_title"))
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 16)
        v.setSpacing(10)
        name = P.label(self.path.name, "text", strong=True)
        v.addWidget(name)
        self.note = P.Note(lambda: reason.removeprefix(self.path.name + ": "))
        v.addWidget(self.note)
        t = self.top = P.Topic()
        self.sel_table, self.sel_dec = P.Select(None, P.WIDE_W), P.Select(None, P.WIDE_W)
        self.row_table = t.field(T("cd_table"), self.sel_table)
        self.row_dec = t.field(T("cd_decimal"), self.sel_dec)
        self.sel_dec.set_items([(T("choose"), None), (T("cd_dec_comma"), ","), (T("cd_dec_thousand"), "1000")])
        self.sel_table.picked.connect(self._table_picked)
        self.sel_dec.picked.connect(self._dec_picked)
        v.addWidget(t)
        self.view = QTableWidget(0, 0)
        self.view.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.view.setSelectionMode(QAbstractItemView.NoSelection)
        self.view.setFocusPolicy(Qt.NoFocus)
        self.view.verticalHeader().setVisible(False)
        self.view.setShowGrid(False)
        self.view.setAccessibleName(T("cd_preview"))
        v.addWidget(self.view)
        t = self.body = P.Topic()
        self.b_take = P.TextButton(T("cd_take"), "wand", soft=True, tip=T("cd_take_tip"))
        self.b_take.clicked.connect(self.take_proposal)
        self.row_take = t.line(self.b_take)
        self.col, self.unit, self.rows = {}, {}, {}
        for q in self.quantities:
            c, u = P.Select(None, P.WIDE_W), P.Select(None, 104)
            c.picked.connect(lambda _d, k=q.key: self._col_picked(k))
            u.picked.connect(lambda _d: self.sync())
            self.col[q.key], self.unit[q.key] = c, u
            opt = "" if any(q.key in g and len(g) == 1 for g in self.need) else f" ({T('cd_optional')})" \
                if not any(q.key in g for g in self.need) else ""
            self.rows[q.key] = t.field(q.text + opt, c, u)
            c.setFixedWidth(230)                              # Kopf der Spalte lesbar; nach `field`, das die Kartenbreite aufteilt
            u.setFixedWidth(120)
            keep = u.sizePolicy()
            keep.setRetainSizeWhenHidden(True)                # Größe ohne Einheit: Spaltenfelder bleiben untereinander
            u.setSizePolicy(keep)
        self.miss = t.add(P.Note(self.missing_text, css=STYLE.NOTE_CSS))
        self.cb_all = P.Toggle(None, T("cd_all"))
        self.row_all = t.field(T("cd_all"), self.cb_all, tip=T("cd_all_tip"))
        self.row_all.setVisible(several)
        v.addWidget(t)
        h = QHBoxLayout()
        h.addStretch(1)
        no, self.ok = QPushButton(T("cancel")), QPushButton(T("cd_ok"))
        self.ok.setDefault(True)
        no.clicked.connect(self.reject)
        self.ok.clicked.connect(self.accept)
        h.addWidget(no)
        h.addWidget(self.ok)
        v.addLayout(h)
        self.setMinimumWidth(620)
        self.load()

    # -- Datei --------------------------------------------------------------------------------------------
    def load(self):
        """Spalten der gewählten Tabelle; sind die Zahlen mehrdeutig, erst das Dezimalzeichen."""
        self.info, self.ask_dec = None, self.dec is not None
        try:
            self.info = self.inspect(self.path, table=self.table, dec=self.dec)
            geo = TD.find_tables(self.path, dec=self.dec)
        except ValueError as ex:
            if str(ex) != T("rd_dec_ambiguous", name=self.path.name):
                raise
            self.ask_dec, geo = True, TD.find_tables(self.path, dec=",")   # nur Aufbau, die Zahlen stehen wie in der Datei da
        k = self.info["table"] if self.info else TD.pick(geo, self.table, self.path.name, view=True)[0]
        self.several = len(geo["tables"]) > 1
        t = geo["tables"][k]
        self.heads = [h or T("cd_col", n=i + 1) for i, h in enumerate(t["heads"])]
        self.own = [c["unit"] for c in self.info["columns"]] if self.info else [""] * len(self.heads)
        raw = [TD.split(ln, geo["sep"]) for ln in self.lines[t["first"] - 1:t["first"] - 1 + ROWS]]
        self.view.setColumnCount(len(self.heads))
        self.view.setHorizontalHeaderLabels(self.heads)
        self.view.setRowCount(len(raw))
        for r, row in enumerate(raw):
            for c in range(len(self.heads)):
                it = QTableWidgetItem(row[c] if c < len(row) else "")
                it.setTextAlignment(Qt.AlignCenter)
                self.view.setItem(r, c, it)
        STYLE.tidy(self.view)
        few = len(self.heads) <= 5
        self.view.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch if few else QHeaderView.ResizeToContents)
        self.view.setFixedHeight(self.view.horizontalHeader().sizeHint().height() + sum(self.view.rowHeight(r) for r in range(len(raw)))
                                 + (4 if few else 18))
        self.sel_table.set_items([(T("choose"), None)] + [(T("cd_table_n", n=i + 1, m=len(x["data"])), i) for i, x in
                                                          enumerate(geo["tables"])])
        self.sel_table.show_data(self.table)
        self.sel_dec.show_data(self.dec)
        items = [(T("choose"), None)] + [(h, i) for i, h in enumerate(self.heads)]
        for q in self.quantities:
            self.col[q.key].set_items(items)
            self.col[q.key].show_data(None)
            self.unit[q.key].set_items([(T("cd_unit"), None)] + [(u, u) for u in q.units])
            self.unit[q.key].show_data(None)
        self.sync()

    def _table_picked(self, k):
        self.table = k
        self.load()

    def _dec_picked(self, d):
        self.error = T("cd_no_thousand") if d == "1000" else ""
        self.dec = "," if d == "," else None
        self.load()
        self.sel_dec.show_data(d)

    # -- Wahl ---------------------------------------------------------------------------------------------
    def _q(self, key):
        return next(q for q in self.quantities if q.key == key)

    def _col_picked(self, key):
        self.unit[key].show_data(self._head_unit(key))
        self.sync()

    def _head_unit(self, key):
        """Einheit aus dem Spaltenkopf, wenn sie zur Größe gehört."""
        i = self.col[key].currentData()
        return self.own[i] if i is not None and self.own[i] in self._q(key).units else None

    def take_proposal(self):
        for key, i in (self.info or {}).get("proposal", {}).items():
            if key in self.col:
                self.col[key].show_data(i)
                self._col_picked(key)

    def choice(self):
        cols = {k: c.currentData() for k, c in self.col.items() if c.currentData() is not None}
        return {"columns": cols, "units": {k: self.unit[k].currentData() for k in cols if self._q(k).units},
                "table": self.table, "dec": self.dec}

    def missing(self):
        """Was noch fehlt, als Liste von Texten."""
        out, ch = [], self.choice()
        if self.several and self.table is None:
            out.append(T("cd_table"))
        if self.info is None:
            return out + [T("cd_decimal")]
        for g in self.need:
            if not set(g) & set(ch["columns"]):
                out.append(T("cd_or").join(self._q(k).text for k in g))
        out += [T("cd_unit_of", q=self._q(k).text) for k, u in ch["units"].items() if u is None]
        if len(set(ch["columns"].values())) < len(ch["columns"]):
            out.append(T("cd_twice"))
        return out

    def missing_text(self):
        m = self.missing()
        return self.error or (T("cd_missing", items=", ".join(m)) if m else "")

    def sync(self):
        self.row_table.setVisible(self.several)
        self.row_dec.setVisible(self.ask_dec)
        self.top.setVisible(self.several or self.ask_dec)
        prop = (self.info or {}).get("proposal", {})
        self.row_take.setVisible(any(k in self.col for k in prop))
        for q in self.quantities:
            i, u = self.col[q.key].currentData(), self.unit[q.key]
            u.setVisible(bool(q.units))
            u.setEnabled(i is not None and self._head_unit(q.key) is None)     # steht im Kopf: nur anzeigen
        self.miss.pull()
        self.ok.setEnabled(not self.missing())
        self.error = ""

    def accept(self):
        if self.missing():
            return
        ch = self.choice()
        try:
            if self.read is not None:
                self.read(ch)
        except ValueError as ex:
            self.error = str(ex).removeprefix(self.path.name + ": ")
            self.sync()
            return
        super().accept()


def choose(parent, path, quantities, inspect, read=None, need=(), reason="", memo=None):
    """Dialog zeigen -> Wahl oder None (abgebrochen). memo: dict für mehrere Dateien einer Auswahl; mit „Auch für die übrigen
    Dateien“ gilt die Wahl dort, wo Köpfe und Aufbau gleich sind. Ohne Bildschirm (Selbsttest): ValueError mit `reason`."""
    key = None
    if memo is not None:
        try:
            d = TD.find_tables(path)
            key = tuple(tuple(t["heads"]) for t in d["tables"]) + (d["sep"], d["dec"])
        except ValueError:
            pass
        if key in memo and any(h for hs in key[:-2] for h in hs):
            try:
                read(memo[key]) if read is not None else None
                return memo[key]
            except ValueError:
                pass
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        raise ValueError(reason or T("rd_ec_unknown", name=Path(path).name))
    dlg = ColumnDialog(parent, path, quantities, inspect, read, need, reason, several=memo is not None)
    if dlg.exec() != QDialog.Accepted:
        return None
    ch = dlg.choice()
    if memo is not None and key is not None and dlg.cb_all.isChecked():
        memo[key] = ch
    return ch


def echem_choice(parent, path, kind, memo=None):
    """Elektrochemie-Datei: braucht sie eine Spaltenwahl? -> (Wahl oder None, weiter?). kind: „cv“ oder „ca“."""
    from elucida.formats import echem_any as ANY
    from elucida.formats import echem_text as ET
    reason = ANY.needs_choice(path)
    if reason is None:
        return None, True
    read = {"cv": ANY.read_cv, "ca": ANY.read_ca}[kind]
    qs, need = (("E", "I", "T", "cycle"), (("E",), ("I",))) if kind == "cv" else (("T", "I", "E"), (("T",), ("I",)))
    ch = choose(parent, path, echem(*qs), ET.inspect, lambda c: read(path, c), need, reason, memo)
    return ch, ch is not None