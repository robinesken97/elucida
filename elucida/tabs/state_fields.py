"""Bausteine für Angaben, die nur nach einer Eingabe im Zustand stehen (`st[Teil][Schlüssel]`, fehlt = keine Angabe): Zahlenfeld,
Auswahl ohne stille Vorgabe, Ergebniszeile. Mischklasse für Tabs der neuen Oberfläche (Kinetik, Fluoreszenz)."""
from PySide6.QtWidgets import QDoubleSpinBox

from elucida.app import panel as P
from elucida.app import style as STYLE
from elucida.app.i18n import T


class StateFields:
    def sync_rules(self):
        """Zeilen zeigen, solange ihre Bedingung gilt (`_rows_when`)."""
        for rows, when in self.__dict__.get("_fit_rows", ()):
            on = bool(when())
            for r in rows:
                r.setVisible(on)
    def _rows_when(self, when, *rows):
        self.__dict__.setdefault("_fit_rows", []).append((rows, when))
        return rows[0]

    def _result(self, t, text, get, when):
        lb = P.label("", "text", strong=True)
        lb.pull = lambda *_: lb.setText(STYLE.sci(get() or ""))
        lb.setTextFormat(P.Qt.RichText)
        return self._rows_when(lambda: when() and bool(get()), t.field(text, lb))

    # -- Bausteine über dem Zustand -------------------------------------------------------------------------------
    def _part_get(self, part, key):
        return (self.st.get(part) or {}).get(key)

    def _part_set(self, part, key, value):
        """Eine Angabe setzen (None = keine); ohne Angaben verschwindet der ganze Teil aus dem Zustand."""
        d = {k: v for k, v in dict(self.st.get(part) or {}, **{key: value}).items() if v is not None}
        if d == (self.st.get(part) or {}):
            return
        if d:
            self.st[part] = d
        else:
            self.st.pop(part, None)
        self.timer.start()
        self.sync_soon()

    def _entry(self, part, key, decimals, unit="", width=P.CTRL_W):
        """Messgröße über null zum Eintippen; 0 oder leer = keine Angabe."""
        sp = QDoubleSpinBox(self, decimals=decimals, minimum=0, maximum=1e7, suffix=f" {unit}" if unit else "")
        sp.setSpecialValueText("–")
        sp.hide()
        sp.setValue(self._part_get(part, key) or 0.0)
        sp.valueChanged.connect(lambda v: self._part_set(part, key, v or None))
        e = P.Entry(sp, T("pan_enter"), width)
        base = e.pull

        def pull(*_):
            v = self._part_get(part, key) or 0.0
            if sp.value() != v:
                sp.blockSignals(True)
                sp.setValue(v)
                sp.blockSignals(False)
            base()
        e.pull = pull
        return e

    def _pick(self, part, key, items, default=None, width=P.WIDE_W, empty="uvb_choose"):
        """Auswahl; ohne `default` steht „wählen“ darin, bis der Nutzer entschieden hat (nie eine stille Vorgabe)."""
        s = P.Select(None, width)
        s.set_items(([(T(empty), "")] if default is None else []) + items)
        s.picked.connect(lambda v: self._part_set(part, key, v or None))
        s.pull = lambda *_: s.show_data(self._part_get(part, key) or default or "")
        return s
