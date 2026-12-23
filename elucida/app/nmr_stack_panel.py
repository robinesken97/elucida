"""elucida/app/nmr_stack_panel.py - neue Oberfläche von „NMR gestapelt“: die ppm-Bereiche einer unterbrochenen Achse im Thema „Achsen“."""
from elucida.app import panel as P
from elucida.app.compare_ui import ComparePanel
from elucida.app.i18n import T
from elucida.app.nmr_stack import spans


class NMRStackPanel(ComparePanel):
    parts_list = b_break = None

    def look_axis(self, k, t):
        super().look_axis(k, t)
        if k != "x":
            return
        self.parts_list = t.add(P.RowList(self._part_row))
        self.b_break = P.TextButton(T("cmp_nmr_break"), "add", tip=T("cmp_nmr_break_tip"))
        self.b_break.clicked.connect(self.break_axis)
        t.line(self.b_break)

    def _part_row(self, i):
        lo, hi = (P.Number(step=0.05, width=72, tip=T("pan_range_tip"), lo=self.X_RANGE[0], hi=self.X_RANGE[1]) for _ in "ab")
        b = P.IconButton("trash", T("cmp_nmr_part_remove"), danger=True)
        w = P.row(P.label(T("cmp_nmr_part", n=i + 1), "text"), None, hi, P.label("–", "text2"), lo, b)
        w.hi, w.lo = hi, lo
        hi.edited.connect(lambda v: self._part_in(i, (v, lo.value())))
        lo.edited.connect(lambda v: self._part_in(i, (hi.value(), v)))
        b.clicked.connect(lambda: self._store_parts([p for n, p in enumerate(self.parts_own()) if n != i]))
        return w

    def _part_in(self, i, part):
        """Grenze eines Bereichs aus dem Feld; „von“ ist wie auf der Achse der größere Wert."""
        if i >= len(self.parts_own()):
            return
        if part[0] <= part[1]:
            self.tell(T("acc_range_bad_down", axis=T("pan_axis_x"), a=f"{part[0]:g}", b=f"{part[1]:g}"), ms=0)
            return self._sync_timer.start()                  # Feld zeigt wieder, was gilt
        self._store_parts([part if n == i else p for n, p in enumerate(self.parts_own())])

    def _store_parts(self, parts):
        if self.set_parts(parts):
            self.tell(T("cmp_nmr_merged", r=spans(self.parts_own() or [self.axes_own()["x"]]) if parts else ""), ms=0)

    def can_range(self, k):
        return super().can_range(k) and not (k == "x" and self.parts_own())    # dann gilt die Liste darunter

    def _sync_axis(self, k):
        super()._sync_axis(k)
        if k == "x" and self.parts_list is not None:
            parts = self.parts_own()
            for w, (hi, lo) in zip(self.parts_list.set_count(len(parts), parts), parts):
                for n, v in ((w.hi, hi), (w.lo, lo)):
                    if not n.hasFocus():
                        n.set_value(v)
