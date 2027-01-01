"""elucida/tabs/raman_blank.py - Leerwert des Raman-Spektrums im Tab „IR + EA“: Auswertung (`BlankPart`, Mischklasse für `IRMSTab`) und
Zeilen der Karte „Raman“ (`BlankRows`, Mischklasse für `IRMSPanel`). Rechnung: `core/raman_blank.py`.

`raman_spectrum()` liest weiter die Rohdaten; alles Gezeigte (Abbildung, Stapel, Bandenliste, SI-Zeile) fragt `raman_shown()`."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QLineEdit

from elucida.app import panel as P
from elucida.app import project as PRJ
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import raman_blank as RB
from elucida.core import tables as TBL
from elucida.core.calc_common import Refused, note_text, plain, sig

COLOR = "#7f7f7f"


class BlankPart:
    # -- Zustand ----------------------------------------------------------------------------------------------------------------
    def blank(self):
        return self.st.get("ram_bg") or {}

    def blank_put(self, **kw):
        """Angaben setzen; None = keine Angabe. Ohne Datei gibt es den Eintrag nicht."""
        d = {k: v for k, v in dict(self.blank(), **kw).items() if v is not None}
        if d == self.blank():
            return
        if d.get("file"):
            self.st["ram_bg"] = d
        else:
            self.st.pop("ram_bg", None)
        self.timer.start()
        if hasattr(self, "sync_soon"):
            self.sync_soon()

    def choose_blank(self):
        if not self.main.ensure_project():
            return
        p, _ = QFileDialog.getOpenFileName(self, T("rb_load"), self.main.settings.value("last_dir", ""), f"{T('raman_flt')};;{T('flt_all')}")
        if p:
            self.set_blank(p)

    def set_blank(self, p):
        """Leerwert laden (Kopie in den Ordner der Verbindung): gezeigt, aber nicht abgezogen. Unlesbar: Meldung, nichts ändern."""
        from elucida.formats.xy import read_xy
        try:
            read_xy(p)
        except (OSError, ValueError) as e:
            return self.main.error(f"{Path(p).name}: {e}")
        p = self.main.import_file(p, PRJ.data_sub(self.STATE_KEY))
        self.st.pop("ram_bg", None)
        self.blank_put(file=str(p), show=True)

    def blank_spectrum(self):
        """Rohdaten des Leerwerts dict(wn, y) oder None."""
        return self._read_raman(self.blank().get("file"))

    def blank_result(self):
        """Abzug: Ergebnis von `raman_blank.subtract`, `Refused` (nicht möglich) oder None (ausgeschaltet, nichts geladen)."""
        o, sp, b = self.blank(), self.raman_spectrum(), self.blank_spectrum()
        if not o.get("sub") or sp is None or b is None:
            return None
        exc = self.st.get("ram_exc")

        def go():
            try:
                return RB.subtract(sp, b, o, exc)
            except Refused as ex:
                return ex
        return self.cache(("ramblank", self.st["ram_file"], o["file"], repr(sorted(o.items())), exc), go)

    def raman_shown(self):
        """Gezeigtes Spektrum: nach dem Abzug, sonst die Rohdaten."""
        r = self.blank_result()
        return {"wn": r["wn"], "y": r["y"]} if isinstance(r, dict) else self.raman_spectrum()

    def blank_shared(self, peaks):
        """Gerundete Lagen der Banden, die auch der Leerwert zeigt (auch nach dem Abzug: dort kann ein Rest bleiben)."""
        b = self.blank_spectrum()
        if b is None or not peaks:
            return set()
        from elucida.tabs.ir_ea import norm01, pick_peaks
        prom = self.st.get("ram_prom", 5.0) / 100
        x, y = RB.clean(b)
        return RB.shared(peaks, self.cache(("rampeaks", self.blank()["file"], prom), lambda: pick_peaks(x, norm01(y), "A", prominence=prom)))

    def blank_notes(self):
        r = self.blank_result()
        if isinstance(r, Refused):
            return [T("rb_not", why=str(r))]
        return [note_text(n) for n in r["warnings"]] if r else []

    def blank_trace(self):
        """Was gerade gezeigt ist und wie es entstand: Formel, Herkunft des Faktors, Messpunkte, nicht angewendete Schritte."""
        r, o = self.blank_result(), self.blank()
        if not isinstance(r, dict):
            return [T("rb_is_raw")]
        ends = lambda a, b: dict(a=plain(round(min(a, b), 1)), b=plain(round(max(a, b), 1)))                       # noqa: E731
        how = T("rb_from_range", p=sig(100 * r["share"], 3), **ends(o["lo"], o["hi"])) if r["how"] == "range" else T("rb_from_" + r["how"])
        a, b = self.st.get("ram_exc"), o.get("exc")
        exc = T("rb_exc_both", a=plain(a), b=plain(b)) if a and b else T("rb_exc_unknown")
        return [T("rb_is", f=RB.factor_text(r)), how, exc, T("rb_grid_interp", **ends(*r["span"])) if r["interp"] else T("rb_grid_same"), T("rb_none")]

    # -- Abbildung und Texte ------------------------------------------------------------------------------------------------------
    def blank_curves(self, lw):
        """Kurve des Leerwerts, wie geladen bzw. mit dem Faktor, mit dem er abgezogen wurde."""
        b, r = self.blank_spectrum(), self.blank_result()
        if b is None or not self.blank().get("show"):
            return []
        sub = isinstance(r, dict)
        x, y = (r["wn"], r["factor"] * r["blank"]) if sub else RB.clean(b)
        name = "blank" if not sub or r["how"] == "one" else f"blank × {RB.factor_text(r)}"
        return [{"x": x, "y": y, "color": COLOR, "label": name, "ls": "-", "lw": lw, "uid": "blank"}]

    def blank_caption(self, marked=False):
        """Sätze für die Bildunterschrift zu dem, was gezeigt ist (HTML, mit führendem Leerzeichen)."""
        r, t = self.blank_result(), []
        if isinstance(r, dict):
            t.append("From the measured intensities " + RB.caption_part(r, self.blank()) + "; negative values were kept.")
        if getattr(self, "_blank_drawn", False):
            t.append("Gray: spectrum of the blank" + (" as subtracted." if isinstance(r, dict) else ", not subtracted."))
        if marked:
            t.append("Bands marked with an asterisk also occur in the blank.")
        return "".join(" " + x for x in t)

    def methods_text(self, marked=False):
        r = self.blank_result()
        return RB.methods_text(r, self.blank(), self.st.get("ram_exc"), marked=marked) if isinstance(r, dict) else ""

    def methods_title(self):
        return "Raman spectroscopy"

    def blank_csv(self, base):
        """Probe, Leerwert und Differenz auf dem Raster der Probe (Rohwerte). -> [Pfad]"""
        sp, b, r = self.raman_spectrum(), self.blank_spectrum(), self.blank_result()
        if sp is None or b is None:
            return []
        head = ["Raman shift [cm-1]", "intensity, sample", "intensity, blank"]
        if isinstance(r, dict):
            head[2] += " (interpolated)" if r["interp"] else ""
            head.append(f"sample - {r['factor']:.10g} * blank")
            rows = zip(r["wn"], r["sample"], r["blank"], r["y"])
        else:                                                # nicht abgezogen: jede Kurve mit ihren eigenen Stellen
            from itertools import zip_longest
            head.insert(2, "Raman shift, blank [cm-1]")
            (x, y), (bx, by) = RB.clean(sp), RB.clean(b)
            rows = zip_longest(x, y, bx, by, fillvalue="")
        return [Path(TBL.write_csv(Path(base).with_name(Path(base).name + "_Raman_blank.csv"), head,
                                   [[v if v == "" else float(v) for v in row] for row in rows]))]


class BlankRows:
    """Zeilen der Karte „Raman“."""

    def _blank_num(self, key, unit="", low=None, width=P.CTRL_W):
        src = QLineEdit(self)
        src.hide()
        show = lambda: "" if self.blank().get(key) is None else f"{self.blank()[key]:.10g}"                       # noqa: E731

        def done():
            from elucida.tabs.nmr_calc_panel import parse
            try:
                v = parse(src.text())
            except ValueError:
                v = self.blank().get(key)
            self.blank_put(**{key: self.blank().get(key) if v is not None and low is not None and v <= low else v})
            src.setText(show())
        src.editingFinished.connect(done)
        src.setText(show())
        e = P.Entry(src, T("pan_enter"), width, unit=unit)
        base = e.pull

        def pull(*_):
            if src.text() != show():
                src.setText(show())
            base()
        e.pull = pull
        return e

    def _blank_switch(self, t, text, key, tip=""):
        on = P.Toggle(None, text)

        def pull(*_):
            on.blockSignals(True)
            on.setChecked(bool(self.blank().get(key)))
            on.blockSignals(False)
            on.update()
        on.pull = pull
        on.toggled.connect(lambda v: self.blank_put(**{key: bool(v)}))
        return t.field(text, on, tip=tip)

    def blank_rows(self, t):
        have = lambda: bool(self.blank().get("file"))                                                              # noqa: E731
        sub = lambda: have() and bool(self.blank().get("sub"))                                                     # noqa: E731
        raman = lambda: self.raman_spectrum() is not None                                                          # noqa: E731
        t.group(T("rb_blank"))
        load = P.TextButton(T("rb_load"), "open", tip=T("rb_load_tip"))
        load.clicked.connect(self.choose_blank)
        self.only(t.line(load), lambda: raman() and not have())
        name, off = P.NameLabel(""), P.IconButton("trash", T("rb_drop"), danger=True)
        name.pull = lambda *_: name.setText(Path(self.blank().get("file") or "").name)
        off.clicked.connect(lambda: self.remove_data("ram_bg"))
        self.only(t.field(T("pan_file"), name, off), have)
        self.only(t.field(T("raman_exc"), self._blank_num("exc", "nm", 0.0), tip=T("rb_exc_tip")), have)
        self.only(self._blank_switch(t, T("rb_show"), "show"), have)
        self.only(self._blank_switch(t, T("rb_sub"), "sub", T("rb_sub_tip")), have)
        how = P.Select(None, P.WIDE_W)
        how.set_items([(T("rb_one"), "one"), (T("rb_hand"), "hand"), (T("rb_range"), "range")])
        how.picked.connect(lambda v: self.blank_put(how=v))
        how.pull = lambda *_: how.show_data(self.blank().get("how") or "one")
        self.only(t.field(T("rb_factor"), how, tip=T("rb_factor_tip")), sub)
        self.only(t.field(T("rb_factor_v"), self._blank_num("factor", low=0.0)), lambda: sub() and self.blank().get("how") == "hand")
        ranged = lambda: sub() and self.blank().get("how") == "range"                                              # noqa: E731
        self.only(t.field(T("rb_span"), self._blank_num("lo", width=78), "–", self._blank_num("hi", width=78), unit="cm⁻¹", tip=T("rb_span_tip")), ranged)
        got = P.label("", "text", strong=True)
        got.pull = lambda *_: got.setText(RB.factor_text(self.blank_result()) if isinstance(self.blank_result(), dict) else "")
        self.only(t.field(T("rb_factor_v"), got), lambda: ranged() and isinstance(self.blank_result(), dict))
        self.only(self._blank_switch(t, T("rb_interp"), "interp", T("rb_interp_tip")), lambda: sub() and self._blank_grid())
        t.add(P.Note(lambda: "\n".join(self.blank_trace() if have() else ())))
        t.add(P.Note(lambda: "\n".join(self.blank_notes() if have() else ()), css=STYLE.NOTE_CSS))

    def _blank_grid(self):
        """Braucht der Abzug die Interpolation (anderes Raster)?"""
        r = self.blank_result()
        return bool(self.blank().get("interp")) or isinstance(r, Refused) and r.key == "calc_rb_grid"
