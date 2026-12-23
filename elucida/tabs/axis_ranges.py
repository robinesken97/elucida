"""Eigener Achsenbereich: er gehört der Ansicht und der Größe, die gerade an der Achse steht (µA oder mA cm⁻², A oder %).

`st["axes"]` trägt je Ansicht die Vorgaben. Zeigt eine Achse je nach Einstellung Verschiedenes, liegen Bereich und
Teilstriche unter Ansicht + Zusatz (`y_kind`, `axis_slot`); beim Zurückschalten sind sie wieder da. Dieselbe Größe in
anderer Einheit (mT/G, Zeit) hat einen Zusatz und einen Umrechnungsfaktor. Ein Eintrag ohne Zusatz stammt aus einem
älteren Stand: er gilt für die Größe, die der Tab zuerst zeigt; erst eine Änderung ordnet ihn ein.
Die alten Felder `x_auto/x_min/x_max` und `ymax` gelten immer der gezeigten Größe; die Werte der anderen warten unter
`~x…`/`~y…` (`field_kind`)."""
import copy


def scaled(v, f):
    """Zahl oder [von, bis] mal f, ohne Rundungsreste (3412.3 G -> 341.23 mT); negativer Faktor dreht den Bereich um."""
    if isinstance(v, (list, tuple)):
        out = [float(f"{float(x) * f:.12g}") for x in v]
        return out[::-1] if f < 0 else out
    return float(f"{float(v) * abs(f):.12g}")


class OwnRanges:
    """Teil von `FigureTab`: eigene Achsenvorgaben lesen, setzen und bei einem Wechsel der Größe mitführen."""

    stale = False                        # Rückgängig, Öffnen: der Zustand ist schon der neue, dieser Tab wird gleich ersetzt

    def y_kind(self):
        """Zusatz zur Ansicht, wenn deren y-Achse mehrere Größen tragen kann (H-Zelle: mAh neben %), sonst ""."""
        return ""

    def axis_slot(self, k):
        """(Zusatz, Faktor) der gezeigten Größe an Achse k: gezeigter Wert = gespeicherter × Faktor. None = noch nicht
        bekannt (Einheit ergibt sich erst beim Zeichnen)."""
        return (self.y_kind() if k == "y" else "", 1.0)

    def field_kind(self, k):
        """Dasselbe für die alten Felder (`x_min`/`x_max`, `ymax`): sie gelten oft für mehrere Ansichten."""
        return (self.y_kind() if k == "y" else "", 1.0)

    def axis_old(self, k):
        """Größe, zu der ein Eintrag ohne Zusatz gehört: die zuletzt gezeichnete, sonst die gezeigte."""
        return self.__dict__.get("_axis_seen", {}).get((self._axes_view(), k)) or self.axis_slot(k)

    def _axes_view(self):
        return self.card_view() or "main"

    def axes_own(self):
        """Eigene Achsenvorgaben der gezeigten Ansicht: {"x"|"y": [von, bis], "xs"|"ys": Schritt der Teilstriche, "xn"|"yn": Zahlen}; nur mit
        eigenem Wert im Zustand (`axes`), ohne Eintrag bleibt die Abbildung wie bisher. Schreibt nie."""
        axes, view = self.st.get("axes") or {}, self._axes_view()
        own = dict(axes.get(view) or {})
        for k in "xy":
            slot = self.axis_slot(k)
            if slot is None or not slot[0]:
                continue
            old, mine = self.axis_old(k), axes.get(view + slot[0]) or {}
            for n in (k, k + "s"):
                plain = own.pop(n, None)
                if mine.get(n):
                    own[n] = scaled(mine[n], slot[1])
                elif plain and old[0] == slot[0]:             # älterer Stand: gleiche Größe, ggf. andere Einheit
                    own[n] = plain if old == slot else scaled(plain, slot[1] / old[1])
        return own

    def _axes_store(self, axes):
        axes = {v: o for v, o in axes.items() if o}
        if axes:
            self.st["axes"] = axes
        else:
            self.st.pop("axes", None)

    @staticmethod
    def _axes_settle(axes, view, k, slot):
        """Einträge ohne Zusatz der Größe `slot` zuordnen (in der Kopie `axes`)."""
        plain = axes.get(view) or {}
        for n in (k, k + "s"):
            if slot and slot[0] and plain.get(n):
                axes.setdefault(view + slot[0], {}).setdefault(n, scaled(plain[n], 1 / slot[1]))
                del plain[n]

    def set_axis(self, key, value, view=None):
        """Vorgabe setzen (None = wieder automatisch) und neu zeichnen."""
        axes = copy.deepcopy(self.st.get("axes") or {})
        if view is None:                                      # eigene Ansicht einer Ergebnisseite: ohne Zusatz (`axes_to`)
            view, k = self._axes_view(), key[0]
            slot = self.axis_slot(k) if key in (k, k + "s") else None
            if slot and slot[0]:
                self._axes_settle(axes, view, k, self.axis_old(k))
                view += slot[0]
                value = None if value is None else scaled(value, 1 / slot[1])
        own = axes.setdefault(view, {})
        if value is None:
            own.pop(key, None)
        else:
            own[key] = value
        self._axes_store(axes)
        self.timer.start()

    def ranges_follow(self):
        """Zeigt eine Achse jetzt etwas anderes als im letzten Bild? Dann den Eintrag ohne Zusatz einordnen und die alten
        Felder austauschen bzw. umrechnen. Ohne Wechsel schreibt das nichts (Anschauen ändert kein Projekt)."""
        if self.stale:
            return
        seen, view = self.__dict__.setdefault("_axis_seen", {}), self._axes_view()
        for k in "xy":
            now = self.axis_slot(k)
            if now is not None:
                was = self.axis_old(k)
                if was != now and (self.st.get("axes") or {}).get(view):
                    axes = copy.deepcopy(self.st["axes"])
                    self._axes_settle(axes, view, k, was)
                    self._axes_store(axes)
                seen[view, k] = now
            now = self.field_kind(k)
            if seen.get(k, now) != now:
                self._fields_swap(k, seen[k], now)
            seen[k] = now

    def ranges_reset(self):
        """„Darstellung zurücksetzen“: auch die wartenden Werte der alten Felder vergessen."""
        axes = self.st.get("axes") or {}
        if any(v[:1] == "~" for v in axes):
            self._axes_store({v: o for v, o in axes.items() if v[:1] != "~"})

    def _fields_swap(self, k, was, now):
        st, axes = self.st, copy.deepcopy(self.st.get("axes") or {})
        if k == "x" and was[0] == now[0]:                     # nur andere Einheit
            st["x_min"], st["x_max"] = scaled([st["x_min"], st["x_max"]], now[1] / was[1])
        elif k == "x":
            if not st["x_auto"]:
                axes["~x" + was[0]] = {"x": scaled([st["x_min"], st["x_max"]], 1 / was[1])}
            back = (axes.pop("~x" + now[0], None) or {}).get("x")
            st["x_auto"] = back is None
            if back:
                st["x_min"], st["x_max"] = scaled(back, now[1])
        else:
            if st["ymax"] > 0:
                axes["~y" + was[0]] = {"ymax": st["ymax"]}
            st["ymax"] = (axes.pop("~y" + now[0], None) or {}).get("ymax", 0.0)
        if axes != (st.get("axes") or {}):
            self._axes_store(axes)
        ws =((self.cb_xauto, "x_auto"), (self.sp_xmin, "x_min"), (self.sp_xmax, "x_max")) if k == "x" else ((self.sp_ymax, "ymax"),)
        for w, n in ws:
            w.blockSignals(True)
            (w.setChecked if n == "x_auto" else w.setValue)(st[n])
            w.blockSignals(False)
        self._sync_common()
