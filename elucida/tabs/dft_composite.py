"""elucida/tabs/dft_composite.py - zusammengesetzte Energien im DFT-Tab und im Reaktionspfad: Karte (Gleichung, eigene
Summanden, Dateien der gewählten Rechnung), Ergebnisseite (Gleichung, Tabelle, Prüfungen), CSV und SI. Rechnung und Prüfungen
in `core/composite.py`.

Zustand `dft["composite"]`, erst wenn benutzt: eq (Gleichung), files (Anlagen, keine eigenen Strukturen), species {uid: {files:
{Rolle: Pfad | "own" | ""}, hand: {Summand: Text}}}. Ohne Eintrag ordnet `C.assign` nach dem Inhalt zu; "" = bewusst keine."""
import copy
import html
import re
import uuid
from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QCheckBox, QFileDialog, QGroupBox, QLabel, QMenu, QSizePolicy, QVBoxLayout

from elucida.app import panel as P
from elucida.app import removal as RM
from elucida.app import project as PRJ
from elucida.app import style as STYLE
from elucida.app.i18n import T
from elucida.core import composite as C
from elucida.tabs import excited as EXC
from elucida.tabs import xray as XRAY

WIDE = P.CARD_W - 2 * P.CARD_PAD
_SOLV = re.compile(r"(?i)\((smd|cpcmc?|alpb|ddcosmo|pcm)(?::([^)]*))?\)$")
KIND_NAME = {"G": "Gibbs free energies", "H": "enthalpies", "E": "electronic energies"}
UNIT_TEXT = {"Eh": "Eh", "kcal": "kcal mol⁻¹", "kJ": "kJ mol⁻¹", "eV": "eV"}


def wide(w):
    """Feld über die ganze Kartenbreite, auch in der breiteren Spalte des Reaktionspfads."""
    w.setMinimumWidth(80)
    w.setMaximumWidth(16777215)
    w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
    return w


def minus(s):
    return str(s).replace("-", "−")


def grouped(pairs):
    """[(Rechnung, Meldung)] -> „A, B: Meldung“: gleiche Meldung mehrerer Rechnungen nur einmal, in Reihenfolge."""
    d = {}
    for name, text in pairs:
        d.setdefault(text, {})[name] = None
    return [f"{', '.join(names)}: {text}" for text, names in d.items()]


def upper(s):
    return s[:1].upper() + s[1:]


def signed(v, digits=1):
    """Zahl mit echtem Minus, nie „−0.0“."""
    s = f"{v:.{digits}f}"
    return minus(s if float(s) else s.lstrip("-"))


def source(tab, p):
    """Rechnung für `core.composite`: nur, was die Leser liefern. Fehler der Leser gehen durch."""
    from elucida.tabs.dft_pages import level_of_theory
    c = tab.calc_file(p)
    f = tab.calc_geom(p)[0]
    lev, s = level_of_theory(c), c.get("solvation")
    m = _SOLV.search(lev)
    base = lev[:m.start()] if m else lev
    solv = (s["model"], s.get("solvent") or "") if s else (m.group(1).upper(), m.group(2) or "") if m else None
    if solv is None and c.get("moist") is not None:           # ORCA 7: Lösungsmittel da, Modell nicht gelesen (o7_w_moist)
        solv = ("MOIST", "")
    if solv and not m:                                        # Modell im Eingabeblock statt in der Zeile der Schlüsselwörter
        lev = base + f"({solv[0]}{':' + solv[1] if solv[1] else ''})"
    return dict(file=Path(p).name, path=p, energy=c.get("energy"), thermo=c.get("thermo") or {}, charge=c.get("charge"),
                mult=c.get("mult"), els=list(f["els"]), xyz=f["xyz"], normal=bool(c.get("normal")), mr=bool(c.get("multireference") or c.get("mr_unread")),
                opt_ok=c.get("opt_converged"), solv=solv, base=base, level=lev, excited=c.get("excited"), ms=EXC.broken(c))


def role_name(role, eq):
    """Rolle in der Sprache der Oberfläche; eigene Summanden mit ihrem Namen."""
    if role in ("sp", "freq", "sol", "gas"):
        return T("cmp_role_" + role)
    return next((t["name"].strip() for t in eq.get("extra") or [] if t["id"] == role and t.get("name", "").strip()), "?")


def issue_text(i, eq):
    """Meldung des Kerns als Satz."""
    kw = {k: v for k, v in i.items() if k not in ("code", "level")}
    if "role" in kw:
        kw["role"] = role_name(kw["role"], eq)
    if "state" in kw:
        kw.update(state=EXC.tag(kw["state"]), m=EXC.method(kw["state"]))
    if "solv" in kw:
        kw["solv"] = ", ".join(x for x in kw["solv"] if x)
    if "shift" in kw:
        kw["shift"] = f"{kw['shift']:.2f}"
    if "qty" in kw:
        kw["qty"] = kw["qty"].replace("-E", " − E_el")
    if "levels" in kw:
        kw["levels"] = "; ".join(x or "?" for x in kw["levels"])
    for k in ("T", "p"):
        if isinstance(kw.get(k), list):
            kw[k] = ", ".join(kw[k])
    if "name" in kw:
        kw["name"] = kw["name"].strip() or "?"
    return T("cmp_i_" + i["code"], **kw)


class CompositePage:
    def __init__(self, tab, lay):
        self.tab = tab
        self.card = QGroupBox(T("cmp_card"))
        QVBoxLayout(self.card).setContentsMargins(*STYLE.CARD_MARGINS)
        self.body = P.Topic(T("cmp_card"))
        self.card.layout().addWidget(self.body)
        lay.addWidget(self.card)
        self._build_card(self.body)
        self.page = QGroupBox(T("cmp_page"))
        self.page.setProperty("hug", True)
        v = QVBoxLayout(self.page)
        self.lbl_eq = QLabel("")
        self.lbl_eq.setWordWrap(True)
        self.lbl_eq.setProperty("plaintext", True)
        v.addWidget(self.lbl_eq)
        # Ergebnis zuerst, die Summanden darunter: zusammen passen sie bei 1200 px nicht in eine Tabelle. Rohwerte:
        self.tbl = STYLE.name_table(STYLE.summary_grid([T("cmp_col_species")]), "composite", "Composite energies")   # _composite.csv
        self.tbl_terms = STYLE.name_table(STYLE.summary_grid([T("cmp_col_species")]), "composite_terms", "Composite terms")
        for t in (self.tbl, self.tbl_terms):
            t.elide_col = 0
            v.addWidget(t)
        self.lbl = QLabel("")
        self.lbl.setWordWrap(True)
        self.lbl.setProperty("plaintext", True)
        v.addWidget(self.lbl)
        lay.addWidget(self.page)

    # -- Zustand -----------------------------------------------------------------------------------------------
    @property
    def st(self):
        return self.tab.st.get("composite") or {}

    @property
    def eq(self):
        return self.st.get("eq")

    def _edit(self):
        """Zustand zum Ändern; entsteht erst mit der ersten Änderung (alte Projekte bekommen den Schlüssel nie vom Ansehen)."""
        s = self.tab.st.setdefault("composite", {})
        for k, v in (("files", []), ("species", {})):
            s.setdefault(k, v)
        return s

    def changed(self):
        self.sync()
        if self.in_path():                                    # Auswahl „zusammengesetzt“ und Werte des Energieprofils
            self.tab.pages.sync()
            self.tab.pages.refresh()
        self.tab.sync_result_tabs()
        self.tab.main.push_undo()

    def in_path(self):
        return getattr(self.tab.main, "item", None) is not None      # `PathHost`, auch der nur lesende der SI

    # -- Rechnung ----------------------------------------------------------------------------------------------
    def entries(self):
        pg = self.tab.pages
        return pg.profile_entries() if self.in_path() else pg.calc_entries()

    def name(self, e):
        n = e.get("name") or Path(e["file"]).stem
        d = (self.tab.pages.prof["species"].get(e["uid"]) or {}) if self.in_path() else {}
        # Stufe aus mehreren Rechnungen: Ihre Beschriftung („A + B“) gehört zur Summe, hier steht nur diese Rechnung
        from elucida.tabs.dft_pages import label_plain        # Klartext (Tabelle, CSV, SI): tief und hoch stehen dort als Mathtext
        return n if d.get("parts") or d.get("n", 1) != 1 or not d.get("label") else label_plain(d["label"])

    def needs_freq(self):
        return any(t["src"] == "std" or t["src"] == "calc" and t["role"] == "freq" and t["qty"] != "E" for t in C.terms(self.eq))

    def source(self, p):
        """Rechnung oder None (fehlt, unlesbar: gemeldet wie überall)."""
        if not p or not Path(p).exists():
            return None
        try:
            return self.tab.cache(("cmpsrc", str(p)), lambda: source(self.tab, p))
        except Exception as ex:
            self.tab.main.skip_part(ex, p)
            return None

    def pool(self, e):
        """Rechnungen zur Auswahl für einen Eintrag: Anlagen und die übrigen Einträge."""
        ps = list(self.st.get("files") or []) + [x["file"] for x in self.tab.pages.calc_entries() if x is not e]
        return [s for s in map(self.source, dict.fromkeys(ps)) if s is not None]

    def assigned(self, e):
        """{Rolle: (source | None, „auto“/„set“/„lost“)} eines Eintrags."""
        own = self.source(e["file"])
        chosen = ((self.st.get("species") or {}).get(e["uid"]) or {}).get("files") or {}
        roles = C.roles(self.eq)
        auto = C.assign(self.eq, own, self.pool(e)) if own is not None and any(r not in chosen for r in roles) else {}
        out = {"freq": (own, "set")}
        for r in roles:
            c = chosen.get(r)
            if c is None:
                out[r] = (auto.get(r), "auto")
            elif c in ("", C.OWN):
                out[r] = (own if c else None, "set")
            else:
                s = self.source(c)
                out[r] = (s, "set" if s is not None else "lost")
        return out

    def species(self, e):
        a = self.assigned(e)
        return dict(uid=e["uid"], name=self.name(e), files={r: s for r, (s, _h) in a.items()},
                    lost=[r for r, (_s, h) in a.items() if h == "lost"],
                    hand=((self.st.get("species") or {}).get(e["uid"]) or {}).get("hand") or {})

    def evaluate(self, e):
        sp = self.species(e)
        r = C.evaluate(self.eq, sp)
        for i in r["issues"]:
            if i["code"] == "missing" and i.get("role") in sp["lost"]:
                chosen = self.st["species"][e["uid"]]["files"][i["role"]]
                i.update(code="unreadable", file=Path(chosen).name)
        return sp, r

    def results(self):
        """-> ([(Eintrag, Spezies, Ergebnis)], Meldungen über alle, [Namen ohne Frequenzrechnung])."""
        if not self.eq:
            return [], [], []
        need, rows, skipped = self.needs_freq(), [], []
        for e in self.entries():
            c = self.tab.calc_of(e)
            if need and not (c.get("thermo") or {}).get(self.eq["kind"] if self.eq["kind"] != "E" else "G"):
                skipped.append(self.name(e))
                continue
            rows.append((e,) + self.evaluate(e))
        good = [sp for _e, sp, r in rows if r["value"] is not None]
        return rows, C.check_all(self.eq, good), skipped

    # -- Karte -------------------------------------------------------------------------------------------------
    def _build_card(self, t):
        self.sel_eq = P.Select(width=WIDE)
        self.sel_eq.set_items([(T("cmp_tpl_none"), "")] + [(T("cmp_tpl_" + k), k) for k in C.TEMPLATES])
        self.sel_eq.setToolTip(T("cmp_tpl_tip"))
        self.sel_eq.picked.connect(self.set_template)
        t.below(T("cmp_equation"), wide(self.sel_eq), tip=T("cmp_tpl_tip"))
        b = self.btn_take = P.TextButton(T("cmp_take"), tip=T("cmp_take_tip"))
        b.clicked.connect(self.take_menu)
        self.row_take = t.line(b)

        u = self.used = t.add(P.Topic())                      # erst mit einer Gleichung
        self.sel_kind = P.Select(width=P.CTRL_W)
        self.sel_kind.set_items([(T("cmp_kind_" + k), k) for k in C.KINDS])
        self.sel_kind.picked.connect(lambda k: self._set_eq(kind=k))
        u.field(T("cmp_result"), self.sel_kind)
        u.head(T("cmp_own_terms")).setToolTip(T("cmp_own_terms_tip"))
        self.rows_extra = u.add(P.RowList(self._extra_row, P.BLOCK_GAP))
        b = P.TextButton(T("cmp_term_add"), "add", soft=True, tip=T("cmp_own_terms_tip"))
        b.clicked.connect(self.add_term)
        u.line(b)
        self.src_std = QCheckBox(T("cmp_std"), self.card)      # Träger des Schalters (P.Toggle spiegelt ein Kästchen)
        self.src_std.hide()
        self.src_std.toggled.connect(lambda on: self._set_eq(std=on))
        self.row_std = u.field(T("cmp_std"), P.Toggle(self.src_std, T("cmp_std")), tip=T("cmp_std_tip"))

        self.head_sp = u.head("")
        self.rows_role = u.add(P.RowList(self._role_row))
        self.rows_hand = u.add(P.RowList(self._hand_row))
        self.note = u.add(P.Note(self._note_text))
        b = P.TextButton(T("cmp_files_add"), "add", soft=True, tip=T("cmp_files_tip"))
        b.clicked.connect(self.add_files)
        u.line(b)
        self.rows_file = u.add(P.RowList(self._file_row, 2, [("name", T("col_calc"), True), ("kind", T("col_method"))]))

    def _extra(self, i):
        x = (self.eq or {}).get("extra") or []
        return x[i] if i < len(x) else {}

    def _extra_row(self, i):
        def put(key):
            return lambda v: self._set_term(i, key, v)
        name = wide(P.Line.on(lambda: self._extra(i).get("name", ""), put("name"), WIDE, T("cmp_term_name")))
        off = P.IconButton("trash", T("cmp_term_remove"), danger=True)
        off.clicked.connect(lambda: self.remove_term(i))
        kind = P.Select(width=134)
        kind.set_items([(T("cmp_src_hand"), "hand")] + [(T("cmp_src_calc", q=q.replace("-E", " − Eₑₗ")), q) for q in C.QUANTITIES])
        kind.picked.connect(lambda v: self._set_source(i, v))
        times = P.Line.on(lambda: self._extra(i).get("factor", "1"), put("factor"), 52)
        times.setToolTip(T("cmp_term_factor_tip"))
        unit = P.Select(width=118)
        unit.set_items([(UNIT_TEXT[u], u) for u in ("kcal", "kJ", "eV", "Eh")])
        unit.picked.connect(put("unit"))
        origin = wide(P.Line.on(lambda: self._extra(i).get("origin", ""), put("origin"), WIDE, T("cmp_origin_hint")))
        origin.setToolTip(T("cmp_origin_tip"))
        w = P.Topic()
        w.add(P.row(name, off, spacing=4))
        w.line(P.label("×", "text2"), times, kind, unit).layout().setSpacing(6)
        w.add(origin)
        w.kind, w.unit, w.origin, w.lines = kind, unit, origin, (name, times, origin)
        return w

    def _role_row(self, i):
        w = P.Topic()
        sel = wide(P.Select(width=WIDE))
        sel.picked.connect(lambda v: self._assign(w.role, v))
        w.sel, w.role = sel, None
        w.lb = w.below("", sel).label
        return w

    def _hand_row(self, i):
        w = P.Topic()
        w.tid = None

        def get():
            return self._spec().get("hand", {}).get(w.tid, "")

        def put(v):
            s = self._edit()["species"].setdefault(self.tab.entry()["uid"], {}).setdefault("hand", {})
            s[w.tid] = v.strip()
            self.changed()
        w.line_ = P.Line.on(get, put, 110, T("pan_enter"), grow=False)
        w.unit = P.label("", "text2")
        w.lb = w.field("", w.line_, w.unit).label
        return w

    def _file_row(self, i):
        name, kind, off = P.NameLabel(), P.NameLabel(role="text2", right=True), P.IconButton("trash", T("cmp_file_remove"), danger=True)
        w = P.row(name, None, kind, off)
        w.name, w.kind = name, kind
        off.clicked.connect(lambda: self.remove_file(w.path))
        return w

    def _spec(self):
        e = self.tab.entry()
        return (self.st.get("species") or {}).get(e["uid"], {}) if e else {}

    # -- Aktionen ----------------------------------------------------------------------------------------------
    def set_template(self, key):
        if not key and not self.eq:
            return
        s = self._edit()
        if not key:
            s["kept"] = s.pop("eq", None)                     # Wechsel zurück bringt Summanden und Zuordnung wieder
        else:
            s["eq"] = dict(s.pop("kept", None) or s.get("eq") or C.new_equation(), template=key)
        self._follow_profile()
        self.changed()

    def _set_eq(self, **kw):
        if self.eq and any(self.eq.get(k) != v for k, v in kw.items()):
            self._edit()["eq"].update(kw)
            self._follow_profile()
            self.changed()

    def _follow_profile(self):
        """Das Energieprofil zeigt die zusammengesetzte Größe: gleiche Art; ohne Gleichung wieder die einfache."""
        p = self.tab.st.get("profile") or {}
        if p.get("composite"):
            if self.eq:
                p["y"] = self.eq["kind"]
            else:
                p.pop("composite")

    def add_term(self):
        eq = self._edit().setdefault("eq", C.new_equation("own"))
        eq.setdefault("extra", []).append(dict(id=uuid.uuid4().hex[:8], src="hand", name="", factor="1", unit="kcal", origin=""))
        self.changed()

    def remove_term(self, i):
        x = self._edit()["eq"]["extra"].pop(i)
        for s in self.st["species"].values():
            for k in ("files", "hand"):
                s.get(k, {}).pop(x["id"], None)
        self.changed()

    def _set_term(self, i, key, v):
        t = self._extra(i)
        v = v.strip()
        if key == "factor" and C.number(v) is None:           # keine Zahl: das Feld zeigt wieder den alten Faktor
            return self.sync()
        if t and t.get(key) != v:
            t[key] = minus_ascii(v) if key == "factor" else v
            self.changed()

    def _set_source(self, i, v):
        t = self._extra(i)
        if t:
            t.update(src="hand") if v == "hand" else t.update(src="calc", qty=v)
            self.changed()

    def _assign(self, role, v):
        s = self._edit()["species"].setdefault(self.tab.entry()["uid"], {}).setdefault("files", {})
        if v == "auto":
            s.pop(role, None)
        else:
            s[role] = v
        self.changed()

    def add_files(self):
        t = self.tab
        if not t.main.ensure_project():
            return
        ps, _ = QFileDialog.getOpenFileNames(t, T("cmp_files_add"), t.main.settings.value("last_dir", ""),
                                             f"{T('cmp_flt')} (*.out *.log);;{T('flt_all')}")
        self.load_files(ps)

    def load_files(self, ps):
        t, new = self.tab, []
        for p in ps:
            p = t.main.import_file(p, PRJ.data_sub(t.STATE_KEY))
            try:
                source(t, p)
            except Exception as ex:
                t.main.error(f"{Path(p).name}: {ex}")
                continue
            if p not in (self.st.get("files") or []) + new:
                new.append(p)
        if new:
            self._edit()["files"] += new
            self.changed()

    def remove_file(self, p):
        def drop():
            s = self._edit()
            s["files"].remove(p)
            for sp in s["species"].values():                  # ausdrücklich gewählt: wieder automatisch
                sp["files"] = {r: f for r, f in (sp.get("files") or {}).items() if f != p}
            self.changed()
        return RM.remove(self.tab, [p], drop, Path(p).name)

    # -- Gleichung aus dem Projekt ----------------------------------------------------------------------------
    def project_equations(self):
        """[(Name, Gleichung)] der übrigen Verbindungen und Reaktionspfade des Projekts."""
        from elucida.app import publication as PUB
        from elucida.app import reaction_paths as RP
        main = self.tab.main
        pdir = getattr(main, "pdir", None) or getattr(main, "publication_dir", None)
        if not pdir:
            return []
        here = Path(main.project_dir).resolve() if main.project_dir else None
        dirs = [(d.name, d) for d in PUB.sync(pdir)[0]] + \
            [(x["name"], RP.directory(pdir, x["uid"])) for x in PUB.load(pdir).get("reaction_paths", [])]
        out = []
        for name, d in dirs:
            if Path(d).resolve() == here:
                continue
            try:
                eq = ((PRJ.load(d).get("dft") or {}).get("composite") or {}).get("eq")
            except Exception:                                 # unlesbare Verbindung: meldet das Projekt selbst
                continue
            if eq:
                out.append((name, eq))
        return out

    def take_menu(self):
        m = QMenu(self.btn_take)
        found = self.project_equations()
        for name, eq in found:
            m.addAction(name, lambda eq=eq: self.take(eq))
        if not found:
            m.addAction(T("cmp_take_none")).setEnabled(False)
        m.setAttribute(Qt.WA_DeleteOnClose)
        m.popup(self.btn_take.mapToGlobal(QPoint(0, self.btn_take.height() + 4)))

    def take(self, eq):
        self._edit()["eq"] = copy.deepcopy(eq)
        self._follow_profile()
        self.changed()

    # -- Anzeige -----------------------------------------------------------------------------------------------
    def sync(self):
        eq, e = self.eq, self.tab.entry()
        self.sel_eq.show_data((eq or {}).get("template", ""))
        self.row_take.setVisible(not eq and bool(getattr(self.tab.main, "pdir", None) or getattr(self.tab.main, "publication_dir", None)))
        self.used.setVisible(bool(eq))
        if eq:
            self._sync_card(eq, e)
        self._sync_page()
        P.refit(self.body)

    def _sync_card(self, eq, e):
        self.sel_kind.show_data(eq["kind"])
        extra = eq.get("extra") or []
        for w, t in zip(self.rows_extra.set_count(len(extra), [t["id"] for t in extra]), extra):
            w.kind.show_data("hand" if t["src"] == "hand" else t["qty"])
            w.unit.show_data(t.get("unit", "kcal"))
            w.unit.setVisible(t["src"] == "hand")
            w.origin.setVisible(t["src"] == "hand")
            for x in w.lines:
                x.pull()
        self.row_std.setVisible(eq["kind"] == "G")          # Vorgabe aus (Nutzer 22.12.2026); nur G hängt vom Standardzustand ab
        self.src_std.blockSignals(True)
        self.src_std.setChecked(bool(eq.get("std")))
        self.src_std.blockSignals(False)
        for w in self.row_std.findChildren(P.Toggle):
            w.pull()
        calc = e is not None and self.tab.calc_of(e) is not None
        self.head_sp.setText(html.escape(P.elided(self.name(e), 38)) if e else "")
        roles = C.roles(eq) if calc else []
        got = self.assigned(e) if calc else {}
        pool = self.pool(e) if roles else []
        for w, r in zip(self.rows_role.set_count(len(roles), [(e["uid"], r) for r in roles] if roles else None), roles):
            src, how = got[r]
            w.role = r
            w.lb.setText(html.escape(upper(role_name(r, eq))))
            auto = T("cmp_auto", f=src["file"]) if how == "auto" and src is not None else T("cmp_auto_none")
            items = [(auto, "auto"), (T("cmp_same_calc"), C.OWN), (T("cmp_no_file"), "")] + [(s["file"], s["path"]) for s in pool]
            chosen = (self._spec().get("files") or {}).get(r, "auto")
            if how == "lost":
                items.append((Path(chosen).name, chosen))
            w.sel.set_items(items)
            w.sel.show_data(chosen)
            w.sel.setToolTip("" if src is None else f"{src['file']}\n{src['level']}")
        hand = [t for t in C.terms(eq) if t["src"] == "hand"] if calc else []
        for w, t in zip(self.rows_hand.set_count(len(hand), [(e["uid"], t["id"]) for t in hand] if hand else None), hand):
            w.tid = t["id"]
            w.lb.setText(html.escape(t["name"].strip() or T("cmp_term_name")))
            w.unit.setText(UNIT_TEXT[t["unit"]])
            w.line_.pull()
        self.note.pull()
        files = [p for p in self.st.get("files") or [] if self._concerns(p, e)]
        for w, p in zip(self.rows_file.set_count(len(files), files), files):
            s, w.path = self.source(p), p
            w.name.setText(Path(p).name)
            w.kind.setText(s["level"] if s else T("pan_unreadable"))
            w.setToolTip(f"{Path(p).name}\n{s['level']}" if s else Path(p).name)

    def _concerns(self, p, e):
        """Anlage in der Karte der gewählten Rechnung zeigen? Ihre eigenen und die, die zu keiner passen."""
        s = self.source(p)
        fits = [x for x in self.entries() if s is not None and (o := self.source(x["file"])) is not None and C.same_geometry(s, o)]
        return not fits or any(x is e for x in fits) or p in (self._spec().get("files") or {}).values()

    def _note_text(self):
        """Meldungen zur gewählten Rechnung."""
        e = self.tab.entry()
        if not self.eq or e is None:
            return ""
        c = self.tab.calc_of(e)
        if c is None:
            return T("cmp_no_calc")
        if self.needs_freq() and not (c.get("thermo") or {}).get("G"):
            return T("cmp_no_freq", name=self.name(e))
        return "\n".join(issue_text(i, self.eq) for i in self.evaluate(e)[1]["issues"])

    def equation_html(self):
        roles = {t["role"]: role_name(t["role"], self.eq) for t in C.terms(self.eq)}
        left = C.result_markup(self.eq).replace("solution", T("cmp_role_sol"))
        return XRAY.to_html(C.equation_markup(self.eq, {k: XRAY.esc_markup(v) for k, v in roles.items()}, left))

    def solv_name(self, rows):
        """ΔG_solv nur mit SMD in allen Lösungsrechnungen (`C.full_solvation`), sonst die Differenz selbst."""
        full = C.full_solvation([sp for _e, sp, _r in rows])
        return ("ΔG_solv", "Δ*G*_{solv}") if full else ("ΔE(sol−gas)", "*E*(solution) − *E*(gas phase)")

    def relative(self, rows):
        """{uid: Wert [kcal/mol] relativ zur ersten Spezies mit Wert}; nur bei gleicher Zusammensetzung und Ladung."""
        ok = [(sp, r) for _e, sp, r in rows if r["value"] is not None]
        if len(ok) < 2:
            return {}
        a = ok[0][0]["files"]["freq"]
        if any(not C.same_atoms(a, sp["files"]["freq"]) or sp["files"]["freq"]["charge"] != a["charge"] for sp, _r in ok):
            return {}
        return {r["uid"]: float(C.convert(r["value"] - ok[0][1]["value"], "Eh", "kcal")) for _sp, r in ok}

    def _heads(self, ts, solv):
        """(Köpfe der Ergebnisse, Köpfe der Summanden)"""
        z = STYLE.QTY
        q = {"E": f"E{z}", "G": f"G{z}", "H": f"H{z}", "G-E": f"G{z} − E_el", "H-E": f"H{z} − E_el", "ZPE": "ZPE"}
        first, out = [T("cmp_col_species")], []
        for t in ts:
            if t["src"] == "hand":
                out.append(T("cmp_col_hand", name=t["name"].strip() or "?", unit=UNIT_TEXT[t["unit"]]))
            elif t["src"] == "std":
                out.append(f"{T('cmp_col_std')} [{UNIT_TEXT['kcal']}]")
            else:
                own = t.get("name", "").strip()
                out.append(f"{q[t['qty']]} ({own or role_name(t['role'], self.eq)}) [Eh]")
        k = self.eq["kind"]
        return first + [f"{k}{z} [Eh]", f"{solv} [{UNIT_TEXT['kcal']}]", f"Δ{k}{z} [{UNIT_TEXT['kcal']}]"], first + out

    def _sync_page(self):
        rows, common, skipped = self.results()
        if not rows:
            for t in (self.tbl, self.tbl_terms):
                STYLE.fill_summary(t, [])
            self.lbl_eq.setText("")
            self.lbl.setText(html.escape(T("cmp_none")) if self.eq else "")
            return
        ts, rel = C.terms(self.eq), self.relative(rows)
        heads = self._heads(ts, self.solv_name(rows)[0])
        for t, hs in zip((self.tbl, self.tbl_terms), heads):
            if [t.horizontalHeaderItem(c).text() for c in range(t.columnCount())] != hs:
                t.setRowCount(0)
                t.setColumnCount(len(hs))
                t.setHorizontalHeaderLabels(hs)
        STYLE.fill_summary(self.tbl, [[sp["name"], minus(C.total_text(r)) or "–",
                                       "–" if r["solv"] is None else signed(float(C.convert(r["solv"], "Eh", "kcal"))),
                                       signed(rel[r["uid"]]) if r["uid"] in rel else "–"] for _e, sp, r in rows],
                           {c for c, off in ((2, self.eq.get("template") != "solv"), (3, not rel)) if off})
        STYLE.fill_summary(self.tbl_terms, [[sp["name"]] + [minus(a["text"]) or "–" for a in r["addends"]] for _e, sp, r in rows]
                           if ts else [])
        self.lbl_eq.setText(self.equation_html())
        self.lbl.setText("<br>".join(self.page_notes(rows, common, skipped)))

    def page_notes(self, rows, common, skipped):
        """Zeilen unter der Tabelle: Methoden, Handwerte mit Herkunft, Meldungen."""
        w, out = STYLE.colors()["note"], []
        for role, lev in C.levels(self.eq, [sp for _e, sp, _r in rows]):
            if any(lev):
                out.append(html.escape(f"{upper(role_name(role, self.eq))}: {'; '.join(x or '?' for x in lev)}"))
        for t in C.terms(self.eq):
            if t["src"] == "hand":
                out.append(html.escape(T("cmp_hand_note", name=t["name"].strip() or "?", origin=t["origin"].strip() or "?")))
        warn = grouped((sp["name"], issue_text(i, self.eq)) for _e, sp, r in rows for i in r["issues"])
        warn += [issue_text(i, self.eq) for i in common]
        if skipped:
            warn.append(T("cmp_skipped", names=", ".join(skipped)))
        # Formelzeichen nur für „E_el“: in Methodennamen („CCSD(T)“) ist T keine Größe
        return out + [f'<span style="color:{w}">⚠ {STYLE.sci(x) if "E_el" in x else html.escape(x)}</span>' for x in warn]

    # -- Energieprofil -----------------------------------------------------------------------------------------
    def level(self, uid):
        """(Spezies, Ergebnis) eines Eintrags für das Energieprofil oder None (ohne Gleichung)."""
        e = next((x for x in self.tab.pages.calc_entries() if x["uid"] == uid), None)
        return self.evaluate(e) if e is not None and self.eq else None

    def hand_terms(self):
        return [t for t in C.terms(self.eq) if t["src"] == "hand"] if self.eq else []

    def caption_html(self, uids):
        """Satz der Bildunterschrift des Energieprofils: Gleichung, Methode je Summand, Handwerte (im Bild mit „*“)."""
        sps = [x[0] for x in map(self.level, dict.fromkeys(uids)) if x is not None]
        lev = [f"{html.escape(C.ROLE_TEXT.get(r) or role_name(r, self.eq))}: {html.escape(', '.join(x for x in xs if x))}"
               for r, xs in C.levels(self.eq, sps) if any(xs)]
        out = f" from composite energies, {XRAY.to_html(C.equation_markup(self.eq))}" + (f" ({'; '.join(lev)})." if lev else ".")
        hand = self.hand_terms()
        if hand:
            out += " * Contains terms entered by hand: " + "; ".join(
                f"{html.escape(t['name'].strip())} ({html.escape(t['origin'].strip())})" for t in hand) + "."
        return out

    # -- Export und SI -----------------------------------------------------------------------------------------
    def export_csv(self, path):
        """Ein Summand je Zeile mit den gedruckten Ziffern, seiner Datei bzw. Herkunft; die Summe je Spezies zuletzt."""
        rows, _common, _skipped = self.results()
        rows = [x for x in rows if x[2]["value"] is not None]
        if not rows:
            return []
        from elucida.core import tables as TBL
        out, ts = [], C.terms(self.eq)
        for _e, sp, r in rows:
            for t, a in zip(ts, r["addends"]):
                src = sp["files"].get(t["role"]) if t["src"] == "calc" else None
                what = "entered by hand" if a["hand"] else "standard state" if t["src"] == "std" else a["file"]
                out.append([sp["name"], XRAY.to_plain(C.term_markup(t)), t["factor"], a["text"], TBL.plain(UNIT_TEXT[a["unit"]]),
                            what, t.get("origin", "") if a["hand"] else src["level"] if src else ""])
            out.append([sp["name"], XRAY.to_plain(C.result_markup(self.eq)), "", C.total_text(r), "Eh", "sum", ""])
        return [TBL.write_csv(Path(path), ["Species", "Term", "Factor", "Value", "Unit", "Source", "Level of theory or origin"], out)]

    def methods_html(self, rows):
        """Absatz unter der Gleichung (englisch): woraus die Summanden stammen, mit welcher Methode, was von Hand ist."""
        what = {"sp": "single-point calculations", "freq": "geometry optimizations with frequency calculations",
                "sol": "calculations with implicit solvent", "gas": "gas-phase calculations"}
        lev = {r: ", ".join(html.escape(x) for x in xs if x) for r, xs in C.levels(self.eq, [sp for _e, sp, _r in rows])}
        parts = []
        for r, x in lev.items():
            n = what.get(r) or "calculations for " + html.escape(role_name(r, self.eq))
            parts.append(n + (f" ({x})" if x else ""))
        joined = ", ".join(parts[:-1]) + (" and " if len(parts) > 1 else "") + parts[-1] if parts else ""
        out = f"Composite {KIND_NAME[self.eq['kind']]} were constructed according to the equation below" + \
            (f" from {joined}." if joined else ".")
        th = {tuple((sp["files"]["freq"].get("thermo") or {}).get(k, "") for k in ("T", "P")) for _e, sp, _r in rows}
        if self.eq["kind"] != "E" and len(th) == 1 and all(next(iter(th))):
            tp = next(iter(th))
            out += f" Thermal corrections refer to <i>T</i> = {html.escape(tp[0])} K and <i>p</i> = {html.escape(tp[1])} atm."
        for t in C.terms(self.eq):
            exc = {sp["name"]: sp["files"][t["role"]]["excited"] for _e, sp, _r in rows if t["src"] == "calc" and C.QUANTITIES[t["qty"]][1]
                   and (sp["files"].get(t["role"]) or {}).get("excited")}
            if exc:
                out += (f" The term {XRAY.to_html(C.term_markup(t))} comes from {EXC.methods(exc.values())} calculations for "
                        + "; ".join(f"{html.escape(n)} ({EXC.tag_en(x)})" for n, x in exc.items()) + ".")
            if t["src"] == "std":
                out += (" The change of standard state from an ideal gas at 1 atm to a solution of 1 mol L<sup>−1</sup>, "
                        "<i>RT</i> ln(<i>RT</i>/<i>p</i> · 1 mol L<sup>−1</sup>), is included as a separate term.")
            elif t["src"] == "hand":
                out += (f" The term “{html.escape(t['name'].strip())}” was not obtained from these calculations; origin: "
                        f"{html.escape(t['origin'].strip().rstrip('.'))}.")
        if self.eq.get("template") == "solv" and not C.full_solvation([sp for _e, sp, _r in rows]):
            out += (" The difference between the calculations with and without solvent contains the electrostatic contribution only, "
                    "without cavitation and dispersion terms.")
        return out

    def si_blocks(self, name):
        """Word (einspaltig): Methodenabsatz, Gleichung, Tabelle mit allen Summanden in den gedruckten Ziffern."""
        rows, _common, _skipped = self.results()
        for _e, sp, r in rows:
            if r["value"] is None:                            # nie still weglassen
                why = next((issue_text(i, self.eq) for i in r["issues"] if i["level"] == "error"), "")
                self.tab.main.skip_part(f"{T('cmp_card')}: {why}", part=sp["name"])
        rows = [x for x in rows if x[2]["value"] is not None]
        if not rows:
            return []
        ts, rel = C.terms(self.eq), self.relative(rows)
        head = ["Species"]
        for t in ts:
            unit = C.UNIT_MARKUP["kcal" if t["src"] == "std" else t["unit"] if t["src"] == "hand" else "Eh"]
            mark = "^{a}" if t["src"] == "hand" else ""
            head.append(f"{C.term_markup(t)}{mark} / {unit}")
        head.append(f"{C.result_markup(self.eq)} / {C.UNIT_MARKUP['Eh']}")
        solv = self.eq.get("template") == "solv"
        if solv:
            head.append(f"{self.solv_name(rows)[1]} / {C.UNIT_MARKUP['kcal']}")
        if rel:
            head.append(f"Δ{C.QTY_MARKUP[self.eq['kind']]} / {C.UNIT_MARKUP['kcal']}")
        body = []
        for _e, sp, r in rows:
            c = [XRAY.esc_markup(sp["name"])] + [minus(a["text"]) for a in r["addends"]] + [minus(C.total_text(r))]
            if solv:
                c.append(signed(float(C.convert(r["solv"], "Eh", "kcal"))))
            if rel:
                c.append(signed(rel[r["uid"]]))
            body.append(c)
        from elucida.si import flow as FLOW
        out = FLOW.tag([("text", "<b>Composite energies.</b> " + self.methods_html(rows)),
                        ("text", XRAY.to_html(C.equation_markup(self.eq)))], role="methods")
        out += [("tabcap", f"Composite {KIND_NAME[self.eq['kind']]} and their terms" + (" of" if name else ""), name)]
        # Zahlen mit allen gedruckten Stellen brechen nie um: passt die Tabelle nicht, stehen die Summanden in Zeilen; bei
        # zu vielen Spezies folgt darunter eine weitere Tabelle
        if not cells_fit(head, body):
            head, body = ["Term"] + [b[0] for b in body], [[h] + [b[k] for b in body] for k, h in enumerate(head) if k]
        def part(k, n):
            return [head[0]] + head[k:k + n], [[b[0]] + b[k:k + n] for b in body]
        m = len(head) - 1
        n = next((n for n in range(m, 1, -1) if all(cells_fit(*part(k, n)) for k in range(1, m + 1, n))), 1)
        n = -(-m // -(-m // n))                               # gleichmäßig verteilt: 4 Spezies als 2 + 2 statt 3 + 1
        out += [("params", *part(k, n), {"fit": True}) for k in range(1, m + 1, n)]
        out += [("note", f"^{{a}} Entered by hand: {XRAY.esc_markup(t['name'].strip())}, {XRAY.esc_markup(t['origin'].strip())}.")
                for t in ts if t["src"] == "hand"]
        return out


def cells_fit(head, rows):
    """Passt in der Word-Tabelle (10 pt) jede Zahl in eine Zeile ihrer Spalte? 112 twips je Ziffer, 130 für die Zellränder."""
    from elucida.si import lines as SI
    ws = SI.fit_widths(head, rows)
    return all(len(re.sub(r"[*_^{}\\]", "", r[j])) * 112 + 130 <= w for j, w in enumerate(ws) if j for r in rows)


def minus_ascii(s):
    return s.replace("−", "-").replace(",", ".")
