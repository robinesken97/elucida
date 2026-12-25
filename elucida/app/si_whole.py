"""
elucida/app/si_whole.py - Quelle der Seite „SI-Aufbau“ für das ganze Projekt (`tabs/si_panel.SiPage`).

Liest nur gespeicherte Projektdateien und vorhandene Bilder, öffnet keine Verbindung. Der Aufbau steht in `si.elucida`
(`app/si_doc.Project`, eigener Verlauf). Eine Verbindung bringt ihren eigenen Aufbau mit; was sie selbst abgewählt hat, lässt sich hier nur
ansehen. Echte Bilder und Nummern gibt es nach „Gesamt-SI“ von dieser Seite (`si_doc.Collector` merkt sich die Elemente).
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFontComboBox

from elucida.app import project as PRJ
from elucida.app import publication as PUB
from elucida.app import si_doc as SIDOC
from elucida.app.i18n import T
from elucida.si import flow as FLOW
from elucida.app.si_preview import BLANK, Ctx, fill, pictures
from elucida.si import document as D
from elucida.si import items as ITEMS
from elucida.si import lines as SI


class WholeSource:
    OWN, VIEW, can_draw, groups = "si_state_own_pub", "_si_view_pub", False, True

    def __init__(self, host):
        """host: Reiter „Export“ der Projektseite (`project_export.ProjectExport`)."""
        self.host, self.main, self.removed, self.names, self.stamps = host, host.main, (), {}, {}
        self.font = QFontComboBox(host)
        self.font.hide()
        self.font.setCurrentFont(QFont(str(self.main.settings.value("si_font", "Arial") or "Arial")))
        self.font.currentFontChanged.connect(self._font)

    def _font(self, f):
        self.main.settings.setValue("si_font", f.family())
        SI.set_font(f.family())

    def folder(self):
        return str(self.host.pdir or "")

    @property
    def project(self):
        return self.host.si_project

    def sections(self):
        return self.host.si_card.sections()

    def access(self):
        from elucida.app import si_cards
        return si_cards.ProjectAccess(self.main, _Lazy(self.host), self.sections)

    # -- Lesen
    def load(self):
        pdir, main = self.host.pdir, self.main
        if self.project is None:
            SIDOC.load(pdir)                               # nennt den Grund
            self.host.si_project = SIDOC.of(main, pdir)     # inzwischen wieder lesbar
        self.project.sync()
        meta = PUB.load(pdir)
        done = main.__dict__.get("_si_real_pub") or {}
        done = done if done.get("pdir") == str(pdir) else {}
        comps, self.known, self.names, self.dirs, self.stamps = [], set(), {}, {}, {}
        for d in PUB.sync(pdir)[0]:
            try:
                stamp, state = SIDOC.state_of(d)
            except Exception:                              # nicht lesbar: die Projektseite nennt sie
                continue
            entry = PUB.entry_key(pdir, d, meta)
            ctx = Ctx(state, d, main.settings, meta.get("procedures") or ())
            was, got = done.get("comps", {}).get(entry, (None, []))
            real = {i.ref: i for i in got} if was == stamp else {}
            its, known = fill(ctx, ITEMS.whole(ITEMS.items_from_state(state)), real, pictures(ctx))
            self.known |= {entry + D.SEP + r for r in known}
            self.names[entry], self.dirs[entry], self.stamps[entry] = ctx.title, d, stamp
            try:
                own = D.check((state.get("export") or {}).get(SIDOC.KEY))
            except D.UnknownVersion:                       # Aufbau einer neueren Version: gilt hier nicht (der Export meldet es)
                own = None
            comps.append(D.Compound(entry, ctx.title, D.own_order(its, own), PUB.group_name(pdir, d, meta),
                                    (state.get("syn") or {}).get("gp") or None, live=True))
        cmps = SIDOC._comparisons(meta, {u: self._comparison(meta, u, done) for *_x, u, _n in SIDOC._comparisons(meta)})
        paths = done.get("paths") or [b for x in meta.get("reaction_paths") or [] for b in
                                      (("heading", x.get("name") or ""), ("image", "", 16.0, 10.0, None), ("figcap", BLANK * 140))]
        avail = D.project_items(meta, comps, SIDOC._setup(main), self.host.si_card.methods(), cmps, paths)
        table = [("tabcap", BLANK * 50, ""), ("crystal", ["", ""], [["", ""]] * 24)]
        all_real = {c.entry for c in comps} <= {e for e, (s, _g) in done.get("comps", {}).items() if self.stamps.get(e) == s}
        for i in avail:
            if i.ref == D.SEP + "crystal" and not all_real:
                i.blocks = table
            elif i.ref.startswith(D.SEP) and (all_real or not i.ref.startswith((D.SEP + "cmp:", D.SEP + "paths", D.SEP + "crystal"))):
                self.known.add(i.ref)
        self.avail, self.meta = avail, meta
        doc = self.project.current(self.sections())
        self.removed = SIDOC.removed(doc, avail)
        empty = {i.ref: i for i in avail if i.blocks == [] and i.ref in self.known}      # erzeugt, aber ohne Ergebnis: „leer“ in der Liste
        return doc, self._own(doc), avail, empty

    def _comparison(self, meta, uid, done):
        """Blöcke eines Vergleichs: zuletzt erzeugte, sonst sein vorhandenes Bild oder ein leerer Rahmen."""
        if uid in done.get("cmp", {}):
            return done["cmp"][uid]
        it = next(x for x in meta["comparisons"] if x["uid"] == uid)
        if it.get("kind") == "table":
            return [("tabcap", BLANK * 40, ""), ("params", [""] * 4, [[""] * 4] * 8)]
        pic = next(iter(sorted((Path(self.host.pdir) / PRJ.WORK / "si" / "comparisons").glob(f"*{uid}*.png"))), "")
        return [("image", str(pic), 16.0, 11.0, None), ("figcap", BLANK * 140)]

    def blocks(self, doc):
        form = doc.get("form") or {}
        return FLOW.layout(D.compile_project(doc, self.avail, self.meta, form.get("toc", self.host.si_card.toc()), self.removed)[0]), self.known

    def _own(self, doc):
        """Weicht der Aufbau vom üblichen ab? (Eine gewählte Vorgabe allein zählt nicht.)"""
        if self.project.doc is None:
            return False
        look = lambda d: [(c.key, c.title, c.on, [(r.id, {k: v for k, v in r.node.items() if k != "name"}) for r in c.rows if r.status != "removed"])      # noqa: E731
                          for c in D.resolve(d, self.avail, self.removed) if c.rows]
        return look(doc) != look(D.default_project(self.sections()))

    # -- Schreiben: ein Schritt im Verlauf des Projekts
    def stored(self):
        return self.project.doc

    def store(self, doc):
        self.project.change(doc)
        self.main._update_undo_actions()

    def reset(self):
        keep = {k: v for k, v in (self.project.doc or {}).items() if k in SIDOC.PRE.PARTS}
        self.store(dict(D.default_project(self.sections()), **keep) if keep else None)

    def undo(self):
        self.host.undo(-1)

    def set_on(self, doc, avail, ids, on):
        for i in ids:
            doc = D.set_node(doc, avail, i, removed=self.removed, on=on)
        return doc

    def locked(self, row):
        """In der Verbindung selbst abgewählt: dort anwählen."""
        return row.item is not None and not row.item.on

    # -- Namen und Wege
    def _parts(self, id_):
        """(Eintrag der Verbindung, Verweis darin) einer Zeile oder einer Verbindung im Kapitel."""
        if "//" in id_ and D.SEP not in id_:
            return id_.split("//")[1], ""
        return tuple(id_.split(D.SEP, 1)) if D.SEP in id_ else ("", "")

    def tab_of(self, id_):
        entry, ref = self._parts(id_)
        tab, _, name = ref.partition(":")
        tab = name if tab in ("methods", "setup") else tab
        return tab if entry and ITEMS.origin(ref) else ""

    def entry_title(self, id_):
        return self.names.get(self._parts(id_)[0], self._parts(id_)[0])

    def open_text(self, id_):
        entry, ref = self._parts(id_)
        if entry in self.names:
            return T("si_open_comp", name=self.names[entry])
        return T(self._place(ref)[0]) if self._place(ref) else ""

    def _place(self, ref):
        """Wo ein Teil des Projekts bearbeitet wird: (Text des Knopfs, Funktion)."""
        pub = self.host.page
        if ref.startswith(("text:", "setup:")):
            return "si_open_texts", lambda: (pub.edit_texts(), self.host.si_page.refresh())
        if ref.startswith("proc:"):
            from elucida.app.publication_view import edit_procedures
            return "si_open_procs", lambda: (edit_procedures(pub, pub.pdir), self.host.si_page.refresh())
        if ref.startswith("cmp:"):
            return "si_open_cmp", lambda: pub.compare_page.open(ref[4:])
        if ref == "paths":
            return "si_open_paths", lambda: pub.project_tabs.setCurrentWidget(pub.paths_page)
        return None

    def open(self, id_):
        entry, ref = self._parts(id_)
        if entry in self.dirs:
            return self.show_tab(entry, self.tab_of(id_) or "export")
        if self._place(ref):
            self._place(ref)[1]()

    def show_tab(self, entry, tab):
        if entry in self.dirs and self.main.open_project(self.dirs[entry], recent=False):
            self.main.show_tab(tab)

    def usual_head(self, ch):
        return D.chapter_title(ch.key)

    def chapter_name(self, ch):
        return D.chapter_title(ch.key) or T("si_ch_own")

    def draw(self):
        """Nur über „Gesamt-SI“: dafür müsste jede Verbindung geöffnet werden."""


class _Lazy:
    """`si_doc.Project` der Seite für die Karten: beim Wechsel des Projekts ein anderes."""

    def __init__(self, host):
        self._host = host

    def __getattr__(self, name):
        return getattr(self._host.si_project, name)
