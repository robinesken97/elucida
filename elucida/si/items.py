"""
elucida/si/items.py - Elemente der SI: was eine Verbindung zur SI beiträgt, einzeln benannt (Grundlage des SI-Dokuments,
si/document.py).

Ein Element (`Item`) ist eine Abbildung, eine Tabelle, ein Text oder ein zusammengehöriger Abschnitt mit festem Verweis
`ref`, z. B. „cv:main“, „xray:packing/<uid>“, „other:<uid>“, „eps:fig/<Reihe>“. Verweise nennen immer das Element selbst,
nie seine Nummer oder den Dateinamen: eine zweite Abbildung im Tab oder ein neuer Name macht aus einem vorhandenen Element
kein neues. (Die Karten im Tab „Export“ heißen anders, `tabs/export.card_id`: mit nur einer Karte steht dort bloß der Tab.
`card` übersetzt, An/Aus bleibt dort gespeichert, wo die Karten es ablegen.)

    items_from_state(state)   Elemente aus dem gespeicherten Zustand, ohne die Verbindung zu öffnen (ohne Blöcke)
    items(main)               Elemente der offenen Verbindung mit ihren Blöcken für `lines.write_docx`

`items` ruft dieselben Erzeuger wie `MainWindow.si_blocks`/`si_compound_parts` und zerteilt nur ihr Ergebnis; Seiten,
Nummern und Kapitel setzt erst das Kompilieren (Selbsttest „si document“: aneinandergereiht genau die heutigen Blöcke).
Ohne Qt; Zustände werden nur gelesen, nie ergänzt (ungebaute Tabs haben ihre Vorgaben noch nicht).
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path

from elucida.app.i18n import T
from elucida.core import lab_curves as LAB
from elucida.core import nmr_calc_eval as NCE
from elucida.si import lines as SI

GLUE = ("gap", "pagebreak", "columns")                     # Satzanweisungen ohne eigenen Inhalt
# Abbildungen der Einzel-SI in der Reihenfolge der Tabs (`MainWindow.si_figure_blocks`)
FIG_TABS = ("irms", "hrms", "hplc", "eps", "overlay", "uvkin", "fluo", "cv", "sec", "hcell", "epr", "other", "dft_figs")
ORIGINS = ("char", "nmr") + FIG_TABS + ("calc", "methods", "xray", "dft")      # was einzeln erzeugt werden kann
# Methodentexte (`MainWindow.si_methods_items`): Titel -> Tab
METHOD_TABS = {"NMR spectroscopy": "nmr", "Chromatography and thermal analysis": "hplc", "UV-Vis absorption spectroscopy": "eps", "UV-Vis kinetics": "uvkin",
               "Calculated absorption spectra": "overlay",
               "UV-Vis titration": "uvkin", "Fluorescence quantum yield": "fluo", "Fluorescence": "fluo",      # `methods_title` der Tabs
               "Time-resolved fluorescence": "fluo", "Cyclic voltammetry": "cv",
               "UV-Vis spectroelectrochemistry": "sec", "H-cell charge–discharge cycling": "hcell",
               "EPR spectroscopy": "epr"}
METHOD_PLACE = {"nmr": "nmr", "hplc": "hplc", "eps": "uvvis", "overlay": "uvvis", "uvkin": "uvvis", "fluo": "uvvis", "cv": "cv", "sec": "sec",
                "hcell": "hcell", "epr": "epr"}
# Kapitel der Gesamt-SI (publication_si.SECTIONS) je Tab der Abbildungen
TAB_PLACE = {"irms": "irms", "hrms": "irms", "hplc": "hplc", "eps": "uvvis", "overlay": "uvvis", "uvkin": "uvvis", "fluo": "uvvis",
             "cv": "cv", "sec": "sec", "hcell": "hcell", "epr": "epr"}


@dataclass
class Item:
    ref: str
    kind: str                                              # figure | table | text | mixed
    title: str = ""                                        # Name in Listen und Meldungen (Sprache der Oberfläche)
    chapter: str = ""                                      # übliches Kapitel der Einzel-SI (document.SINGLE)
    place: str = ""                                        # übliches Kapitel der Gesamt-SI, „new:<Überschrift>“ = eigenes
    on: bool = True
    blocks: list | None = None                             # None: nur aus dem Zustand gelesen
    lead: list = field(default_factory=list)               # Satzanweisungen davor, solange der übliche Vorgänger davor steht
    paged: bool = False                                    # nimmt an der Seitenaufteilung teil (lines.two_per_page)
    cols: int = 1                                          # Spalten, in denen das Element gesetzt ist
    head: str = ""                                         # Überschrift davor, einmal je Überschrift (Einzel-SI, „Weitere“)
    sub: tuple | None = None                               # Unterkapitel der Gesamt-SI: (Art, Name)
    weak: bool = False                                     # Einleitung: ohne anderen Inhalt fällt das Kapitel weg
    pos: int | None = None                                 # Platz in der üblichen Folge seines Kapitels, setzt document.chain
    path: tuple = ()                                       # Verbindung (Eintrag im Projekt), nur Gesamt-SI


# -- Verweise ---------------------------------------------------------------------------------------------------
def tab_of(ref):
    return ref.split(":", 1)[0]


def origin(ref):
    """Was erzeugt werden muss, damit es dieses Element gibt (Eintrag aus ORIGINS), None für Unbekanntes."""
    tab, _, name = ref.partition(":")
    if tab in ("syn", "compound"):
        return "char"
    if tab == "setup":                                     # Aufbau-Absatz: kommt mit den Abbildungen seines Tabs
        return name if name in FIG_TABS else None
    if tab == "dft":
        return "dft" if name in ("calc", "tables", "pop", "homa", "nbo") else "dft_figs"
    if ref in ("irms:irc_table", "overlay:tdt_table", "overlay:nto"):
        return "calc"
    return tab if tab in ORIGINS else None


# -- An/Aus: eine Stelle je Element, dieselbe wie bisher ----------------------------------------------------------
def _entry(state, tab, uid):
    return next((e for e in (state.get(tab) or {}).get("entries") or [] if e.get("uid") == uid), None)


def card(state, ref):
    """Karte im Tab „Export“, deren Abwahl (`export.si_off`) für dieses Element gilt -> (Tab, Kennung), sonst None.
    Wie `tabs/export.parts`: ein Tab mit nur einer Karte hat die Kennung ""."""
    tab, _, name = ref.partition(":")
    st = state.get(tab) or {}
    if tab == "eps" and name.startswith("fig/"):
        return "eps", name[4:] if len((state.get("eps") or {}).get("series") or {}) > 1 else ""
    if tab == "hplc":
        return ("hplc", name[4:] if len(LAB.figure_items(st.get("entries") or [])) > 1 else "") if name.startswith("fig/") else None
    if tab == "other":
        es = [e for e in st.get("entries") or [] if Path(e.get("file") or "").exists()] or st.get("entries") or []
        e = _entry(state, "other", name)
        return "other", Path((e or {}).get("file") or "").name if len(es) > 1 else ""
    if ref == "overlay:spectra":
        return "overlay", "spectra" if (st.get("nto") or {}).get("items") else ""
    if tab == "fluo":
        return "fluo", name if st.get("decay_file") or (st.get("qy") or {}).get("x") else ""
    if tab == "epr":
        return "epr", name if st.get("calc") else ""
    if tab == "hcell":                                     # Laden/Entladen und Elektrolyse
        return "hcell", name if st.get("entries") and (st.get("el") or {}).get("entries") else ""
    if tab == "dft" and origin(ref) == "dft_figs":
        many = bool(st.get("entries") or (st.get("nics") or {}).get("files"))
        return "dft", {"nics": "nics", "orbitals": "orbpanel"}.get(name, "report") if many else ""
    return (tab, "") if tab in ("irms", "hrms", "uvkin", "cv", "sec") and name == "main" else None


def flag(state, ref):
    """Element mit eigenem Schalter im Zustand seines Tabs -> (Pfad zum Schalter, Vorgabe), sonst None. Pfad:
    (Tab, Schlüssel …), ein Eintrag der Liste steht als („entries“, uid)."""
    tab, _, name = ref.partition(":")
    if tab == "xray" and "/" in name:
        what, uid = name.split("/", 1)
        if what in ("packing", "pxrd"):
            return ("xray", ("entries", uid), "pack" if what == "packing" else "pxrd", "si"), what == "pxrd"
        if what == "homa":
            return ("xray", "homa_si"), False
    if tab == "nmr" and name in NCE.PARTS:
        return ("nmr", name, "si"), True
    return {"overlay:nto": (("overlay", "nto", "si"), True), "overlay:tdt_table": (("overlay", "tdt_si"), True),
            "irms:irc_table": (("irms", "irc_si"), True), "dft:homa": (("dft", "homa_si"), False)}.get(ref)


def _walk(state, path, make=False):
    """Behälter des letzten Schlüssels eines Pfads; make: fehlende Teile anlegen (nur beim Setzen)."""
    cur = state
    for k in path[:-1]:
        if isinstance(k, tuple):
            cur = next((e for e in (cur.get(k[0]) or []) if e.get("uid") == k[1]), None)
        else:
            cur = cur.setdefault(k, {}) if make else cur.get(k)
        if not isinstance(cur, dict):
            return None
    return cur


def off_set(state, legacy=()):
    """Abgewählte Karten; ohne eigene Auswahl die frühere Abwahl dieses Rechners (wie `MainWindow.open_project`)."""
    ex = state.get("export") or {}
    return set(ex["si_off"] if "si_off" in ex else legacy) - {""}


def is_on(state, ref, legacy=()):
    """Element gewählt? Liest dieselben Schalter wie die Karten; Elemente ohne Schalter sind an (das SI-Dokument kann sie
    ausschalten). Ändert den Zustand nie."""
    f = flag(state, ref)
    if f is not None:
        at = _walk(state, f[0])
        return bool((at or {}).get(f[0][-1], f[1]))
    c = card(state, ref)
    if c is None:
        return True
    off = off_set(state, legacy)
    return c[0] not in off and not (c[1] and f"{c[0]}:{c[1]}" in off)


def has_switch(state, ref):
    return flag(state, ref) is not None or card(state, ref) is not None


# -- Elemente aus dem Zustand ---------------------------------------------------------------------------------------
def _name(e, *keys):
    return next((str(e[k]) for k in keys if e.get(k)), "") or Path(e.get("file") or "").stem


def _tab(key):
    return T("tab_" + key)


def items_from_state(state, legacy_off=(), setup=()):
    """Elemente einer gespeicherten Verbindung in der Reihenfolge der Einzel-SI, ohne sie zu öffnen und ohne Blöcke.
    Auch abgewählte (`on`). setup: Tabs mit Aufbau-Text auf diesem Rechner (`app/si_doc.setup_tabs`). Der Zustand nennt nur, wovon es Daten gibt: ein Element, dessen Datei sich nicht lesen lässt
    oder das nichts zu zeigen hat, steht hier und liefert beim Export keine Blöcke."""
    g = lambda k: state.get(k) or {}                       # noqa: E731
    out = []

    def add(ref, kind, title, chapter, place, **kw):
        out.append(Item(ref, kind, title, chapter, place, is_on(state, ref, legacy_off), **kw))
    if g("syn").get("gp"):
        add("syn:gp", "text", T("si_item_gp", key=g("syn")["gp"]), "char", "")
    add("syn:text", "text", _tab("syn"), "char", "char")
    add("compound:data", "text", T("si_chip_char"), "char", "char")
    nmr = g("nmr")
    if nmr.get("spectra"):
        add("nmr:spectra", "figure", T("si_chip_nmr"), "nmr", "nmr", paged=True)
        if (nmr.get("cmp") or {}).get("mode", "single") != "single":
            head = (nmr["cmp"].get("heading") or "").strip() or "NMR Comparisons"        # wie NMRTab.cmp_heading
            add("nmr:compare", "figure", T("si_item_nmr_cmp"), "nmr", "nmr", paged=True, head=head, sub=("nmr", head))
    for k in NCE.present(nmr):                             # qNMR, Evans, DOSY: je ein Unterkapitel wie der Vergleich
        add("nmr:" + k, "mixed" if k == "dosy" else "table", T("nc_evans" if k == "evans" else "nc_" + k), "nmr", "nmr", head=NCE.HEADS[k], sub=("nmr", NCE.HEADS[k]))

    def fig(ref, title):
        key = tab_of(ref)
        if key in setup and not any(tab_of(i.ref) == key for i in out):        # Aufbau-Absatz vor der ersten Abbildung
            add("setup:" + key, "text", T("si_item_setup", tab=_tab(key)), "figs", TAB_PLACE[key], paged=True)
        add(ref, "figure", title, "figs", TAB_PLACE[tab_of(ref)], paged=True)
    ir, hr, ov, fl, ep, dft = g("irms"), g("hrms"), g("overlay"), g("fluo"), g("epr"), g("dft")
    if any(ir.get(k) for k in ("ir_file", "ir_pdf", "ir_doc", "ram_file", "irc_file")):
        fig("irms:main", _tab("irms"))
    if hr.get("ms_file") or hr.get("ms_raw"):
        fig("hrms:main", _tab("hrms"))
    lab = LAB.figure_items(g("hplc").get("entries") or [])
    for e, _sfx in lab:
        fig(f"hplc:fig/{e['uid']}", _tab("hplc") + (f" · {e['label']}" if len(lab) > 1 else ""))
    if g("eps").get("files"):
        series = list(g("eps").get("series") or {})
        for s in series:
            fig("eps:fig/" + s, _tab("eps") + (f" · {s}" if len(series) > 1 else ""))
    if ov.get("entries"):
        fig("overlay:spectra", _tab("overlay"))
    if g("uvkin").get("entries") or g("uvkin").get("eyring"):
        fig("uvkin:main", _tab("uvkin"))
    if fl.get("abs_file") or fl.get("em_file") or fl.get("exc_file") or fl.get("esd_file"):
        fig("fluo:spectra", _tab("fluo"))
    if fl.get("decay_file"):
        fig("fluo:decay", f"{_tab('fluo')} · {T('export_part_decay')}")
    if (fl.get("qy") or {}).get("x"):
        fig("fluo:qy", f"{_tab('fluo')} · {T('uvq_page')}")
    for k, data in (("cv", g("cv").get("files")), ("sec", g("sec").get("spec_files")), ("hcell", g("hcell").get("entries"))):
        if data:
            fig(k + ":main", _tab(k))
    elys = (g("hcell").get("el") or {}).get("entries")
    if elys:
        fig("hcell:el", f"{_tab('hcell')} · {T('el_page')}")
    if ep.get("entries"):
        fig("epr:spectra", _tab("epr"))
    if ep.get("calc"):
        fig("epr:spin", f"{_tab('epr')} · {T('export_part_spin')}")
        fig("epr:hfc", f"{_tab('epr')} · {T('export_part_hfc')}")
    for e in g("other").get("entries") or []:
        key = other_place(e)
        add("other:" + str(e.get("uid")), "figure", f"{_tab('other')} · {Path(e.get('file') or '').name}", "figs", key, paged=True,
            head=key[4:] if key.startswith("new:") else "")
    prof = dft.get("profile") or {}
    for ref, title, data in (
            ("dft:profile", "si_item_profile", prof.get("species") or prof.get("sp") or prof.get("annotations") or
             prof.get("edges") or prof.get("composition_assets")),
            ("dft:irc", "si_item_irc", prof.get("irc")),
            ("dft:orbitals", "orp_page", any((e.get("orbpanel") or {}).get("on") for e in dft.get("entries") or [])), ("dft:nics", "si_item_nics", (dft.get("nics") or {}).get("files")),
            ("dft:acid", "si_item_acid", (dft.get("acid") or {}).get("cube") or (dft.get("acid") or {}).get("inc"))):
        if data:
            add(ref, "figure", f"{_tab('dft')} · {T(title)}", "figs", "dft", paged=True)
    if ir.get("irc_file"):
        add("irms:irc_table", "table", f"{_tab('irms')} · {T('export_part_irc')}", "calc", "dft")
    if any(e.get("kind") == "calc" for e in ov.get("entries") or []):
        add("overlay:tdt_table", "table", f"{_tab('overlay')} · {T('export_part_tdt')}", "calc", "dft")
    if (ov.get("nto") or {}).get("items"):
        add("overlay:nto", "figure", f"{_tab('overlay')} · NTO", "calc", "dft")
    for k, data in (("eps", g("eps").get("files")), ("hplc", g("hplc").get("entries")), ("uvkin", g("uvkin").get("entries") or g("uvkin").get("eyring")),
                    ("overlay", any(e.get("kind") == "calc" and e.get("visible", True) for e in ov.get("entries") or [])),
                    ("fluo", fl.get("decay_file") or (fl.get("qy") or {}).get("x")),
                    ("cv", g("cv").get("files")), ("sec", g("sec").get("spec_files")), ("hcell", g("hcell").get("entries") or elys),
                    ("epr", ep.get("entries") or ep.get("calc"))):
        if data:
            add("methods:" + k, "text", T("si_item_methods", tab=_tab(k)), "methods", METHOD_PLACE[k], paged=True)
    xs = g("xray").get("entries") or []
    for e in xs:
        uid, nm = str(e.get("uid")), _name(e, "name", "block")
        head = lambda part, nm=nm: f"{_tab('xray')} · {part}" + (f" · {nm}" if len(xs) > 1 else "")      # noqa: E731
        add("xray:structure/" + uid, "mixed", head(T("export_part_structure")), "xray", "xray")
        pk = e.get("pack") or {}
        if pk.get("on") or pk.get("used") or pk.get("si"):
            add("xray:packing/" + uid, "figure", head(T("export_part_packing")), "xray", "xray")
        if (e.get("pxrd") or {}).get("file"):
            add("xray:pxrd/" + uid, "figure", head("PXRD"), "xray", "xray")
        add("xray:homa/" + uid, "table", head("HOMA"), "xray", "xray")
    if xs:
        add("xray:crystal", "table", f"{_tab('xray')} · {T('si_item_crystal')}", "xray", "xray")
    if dft.get("entries"):
        add("dft:calc", "mixed", f"{_tab('dft')} · {T('si_item_calc')}", "dft", "dft", cols=2)
        add("dft:tables", "table", f"{_tab('dft')} · {T('export_part_tables')}", "dft", "dft")
        if any(e.get("pop_si") for e in dft["entries"]):
            add("dft:pop", "table", f"{_tab('dft')} · {T('si_item_pop')}", "dft", "dft")
        add("dft:homa", "table", f"{_tab('dft')} · HOMA", "dft", "dft")
    if (dft.get("nbo") or {}).get("files"):
        add("dft:nbo", "mixed", f"{_tab('dft')} · NBO", "dft", "dft")
    return out


def whole(its):
    """Reihenfolge und Umfang für die Gesamt-SI: allgemeine Vorschriften und Aufbau-Texte macht dort das Projekt, die
    Abbildungen aus „Weitere“ stehen in jedem Kapitel nach denen der Tabs."""
    own = [i for i in its if i.ref != "syn:gp" and tab_of(i.ref) != "setup"]
    return [i for i in own if tab_of(i.ref) != "other"] + [i for i in own if tab_of(i.ref) == "other"]


def other_place(e):
    """Kapitel einer Abbildung aus „Weitere“ (wie `OtherTab.chapter_blocks`)."""
    if e.get("chapter", "new") != "new":
        return e["chapter"]
    return "new:" + ((e.get("heading") or "").strip() or "Further figures")


# -- Blöcke zerteilen -------------------------------------------------------------------------------------------------
def split(blocks, start, first):
    """Blockliste in Stücke [(ref, Satzanweisungen davor, Blöcke)] teilen; aneinandergereiht wieder genau die Liste.
    start(i) -> Verweis des Elements, das mit Block i beginnt, sonst None; vor dem ersten gilt `first`. Satzanweisungen am
    Ende eines Stücks gehören zum nächsten (am Ende der Liste zum letzten)."""
    out, glue = [], []
    for i, b in enumerate(blocks):
        if b[0] in GLUE:
            glue.append(b)
            continue
        ref = start(i) or (out[-1][0] if out else first)
        if out and out[-1][0] == ref:
            out[-1][2].extend(glue + [b])
        else:
            out.append((ref, glue, [b]))
        glue = []
    if glue and out:
        out[-1][2].extend(glue)
    elif glue:
        out.append((first, glue, []))
    return out


def _title_starts(b, *texts):
    return b[0] == "tabcap" and str(b[1]).startswith(texts)


def xray_starts(blocks, uids):
    """Elemente der X-Ray-Blöcke (`MainWindow.si_xray_blocks`): je Struktur Abbildung samt Parametern, Packung, PXRD, HOMA;
    zuletzt die Kristalldaten. Eine Struktur beginnt mit ihrem Bild `…_xray`."""
    n = [0]

    def start(i):
        b, uid = blocks[i], uids[min(max(n[0] - 1, 0), len(uids) - 1)]
        if b[0] == "image":
            stem = Path(str(b[1])).stem
            if stem.endswith("_xray"):
                n[0] += 1
                return "xray:structure/" + uids[min(n[0] - 1, len(uids) - 1)]
            for end in ("packing", "pxrd"):
                if stem.endswith("_" + end):
                    return f"xray:{end}/{uid}"
        if _title_starts(b, "HOMA values"):
            return "xray:homa/" + uid
        return "xray:crystal" if _title_starts(b, "Crystal data and structure refinement") else None
    return start


def dft_starts(blocks):
    """Elemente der DFT-Blöcke (`DFTTab.docx_blocks`): Rechnungen (zweispaltig), Energietabellen, Ladungen, HOMA, NBO."""
    def start(i):
        b, before = blocks[i], blocks[i - 1] if i else ("",)
        if _title_starts(b, "HOMA values"):
            return "dft:homa"
        if b[0] == "heading" and str(b[1]).startswith("NBO analysis"):
            return "dft:nbo"
        if before == ("columns", 1):
            return "dft:pop" if b[0] == "tabcap" and "atomic charges" in str(b[1]) else "dft:tables"
        return None
    return start


# -- Elemente der offenen Verbindung ----------------------------------------------------------------------------------
def title_of(syn, compound, project_dir):
    """Name der Verbindung in der SI, aus dem Zustand."""
    return (syn or {}).get("name") or (compound or {}).get("name") or Path(project_dir or ".").name


def compound_title(main):
    return title_of(main.syn_tab.st, main.compound, main.project_dir)


def items(main, want=None, whole=False, skip_figs=None):
    """Elemente der offenen Verbindung mit Blöcken, Reihenfolge der Einzel-SI; abgewählte und leere fehlen. want: nur diese
    Teile erzeugen (aus ORIGINS). whole: für die Gesamt-SI (Titel der Methodentexte mit Namen, keine Aufbau-Absätze,
    allgemeine Vorschrift und Kristalldaten macht das Projekt). skip_figs: Tabs ohne Abbildungen (Vorgabe: Auswahl der
    Verbindung). Nicht lesbare Teile meldet `main.skip_part`, wie in `MainWindow.si_blocks`."""
    from elucida.app import project as PRJ
    from elucida.tabs import export as EX
    want = set(ORIGINS if want is None else want)
    state = main.get_state()
    known = {i.ref: i for i in items_from_state(state)}
    title, out = compound_title(main), []
    off = main.si_figs_off() if skip_figs is None else set(skip_figs)
    pdir = main.project_dir
    img = PRJ.work_dir(pdir, "si") if pdir else None
    main.skip_eps_error()
    main._si_tables = []                                   # Tabellen mit eigenem „In die SI“ (Exportmeldung)
    main._si_missing, main._si_plain = [], ""

    def add(ref, blocks, lead=(), **kw):
        base = known.get(ref) or Item(ref, "mixed", ref)   # der Zustand nennt es nicht: trotzdem nie weglassen
        out.append(replace(base, on=True, blocks=list(blocks), lead=list(lead), **kw))

    if "char" in want:
        main.si_step(T("si_chip_char"))
        blocks, main._si_missing, main._si_plain = main.si_part("syn", lambda: main.si_char_blocks(main.compound or {}, title),
                                                                ([("synthesis", title)], [], ""))
        gp = [] if whole else main.si_part("syn", main.syn_tab.gp_blocks, [])
        if gp:
            add("syn:gp", gp)
        if not whole or blocks != [("synthesis", title)]:  # Gesamt-SI: keine leere „Synthesis of X“
            k = len(blocks) - (1 if main._si_plain else 0)     # letzter Absatz: Charakterisierung
            add("syn:text", blocks[:k])
            if blocks[k:]:
                add("compound:data", blocks[k:])
    if "nmr" in want and main.nmr_tab.has_si() and pdir:
        main.si_step(T("tab_nmr"))

        def spectra():
            if whole:                                      # Gesamt-SI: schon je Verbindung auf Seiten verkleinert
                return main.nmr_tab.docx_blocks(img, cmp=False)
            with SI.unpaged():
                return main.nmr_tab.docx_blocks(img, cmp=False)
        bl = [b for b in main.si_part("nmr", spectra, []) if b[0] != "pagebreak"]
        if bl:
            add("nmr:spectra", bl, paged=True)
        cb = main.si_part("nmr", lambda: main.nmr_tab.cmp_blocks(img), [])
        if cb:
            head = main.nmr_tab.cmp_heading()
            add("nmr:compare", cb, paged=True, head=head, sub=("nmr", head))
        for k, head, bl in main.si_part("nmr", lambda: main.nmr_tab.calc.si_parts(img), []):
            add("nmr:" + k, bl, head=head, sub=("nmr", head))
    figs = [k for k in FIG_TABS if k in want and pdir and k != "dft_figs" and k not in off]
    for key in figs:
        if key != "other" or not whole:
            _figures(main, key, img, title, add, EX, whole)
    if "dft_figs" in want and pdir and "dft" not in off and main.dft_has_data():
        main.si_step(T("tab_dft"))
        got = main.si_part("dft", lambda: main.dft_tab.pages.si_figures(img, title), [])
        refs = {"profile": "dft:profile", "IRC": "dft:irc", "NICS": "dft:nics", "NICS3D": "dft:nics", "ACID": "dft:acid"}

        def ref_of(path):
            end = Path(str(path)).stem.rsplit("_dft_", 1)[-1]
            return "dft:orbitals" if end.startswith("orbitals") else refs.get(end, "dft:profile")      # eine Tafel je Geometrie
        for ref, lead, bl in split(got, lambda i: ref_of(got[i][1]) if got[i][0] == "image" else None, "dft:profile"):
            bl = EX.si_keep(main, "dft", bl)
            if bl:
                add(ref, bl, paged=True)
    if "calc" in want and pdir:
        got = main.si_calc_tables(title)

        def start(i):
            return "overlay:nto" if got[i][0] == "image" else "irms:irc_table" if _title_starts(got[i], "Measured and calculated") \
                else "overlay:tdt_table" if got[i][0] == "tabcap" and " excitations of" in str(got[i][1]) else None
        for ref, lead, bl in split(got, start, "irms:irc_table"):
            add(ref, bl, lead)
    if "methods" in want:
        for place, mtitle, txt in main.si_methods_items():
            paras = main._methods_paras(f"{mtitle} ({title})" if whole else mtitle, txt)
            if paras:
                tab = METHOD_TABS.get(mtitle, mtitle)
                add("methods:" + tab, paras, paged=True, place=place, kind="text", chapter="methods",
                    title=T("si_item_methods", tab=_tab(tab) if tab != mtitle else mtitle))
    if "xray" in want:
        main.si_step(T("tab_xray"))
        bl = main.si_part("xray", main.si_xray_part, [])
        uids = [str(e.get("uid")) for e in main.xray_tab.entries() if main.xray_tab.structure(e) is not None]
        if bl and uids:
            for ref, lead, part in split(bl, xray_starts(bl, uids), "xray:structure/" + uids[0]):
                add(ref, part, lead)
    if "dft" in want and pdir and main.dft_has_data():
        main.si_step(T("tab_dft"))
        db = main.si_part("dft", lambda: main.dft_tab.docx_blocks(img), [])
        if "dft" in off:                                   # DFT unter den Abbildungen abgewählt: auch Orbital- und NBO-Bilder
            db = main.drop_captioned_images(db)
        db = EX.si_keep(main, "dft", db)
        if any(b[0] != "columns" for b in db):
            for k, (ref, lead, part) in enumerate(split(db, dft_starts(db), "dft:calc")):
                add(ref, part, lead if k or whole else [("columns", 2)] + lead)
    if whole and "other" in figs:                          # Gesamt-SI: nach den Abbildungen der Tabs, in jedem Kapitel
        _figures(main, "other", img, title, add, EX, whole)
    return out


def _figures(main, key, img, title, add, EX, whole):
    """Abbildungen eines Tabs je Karte; abgewählte Karten fallen weg (`tabs/export.si_keep`)."""
    main.si_step(T("tab_" + key))
    try:
        tab = None if key == "eps" else getattr(main, main._tab_spec(key)[0])
        found, order = {}, []

        def put(ref, bl, **kw):
            if ref not in found:
                order.append((ref, kw))
            found.setdefault(ref, []).extend(bl)
        if key == "eps":
            got = main.si_part("eps", lambda: main.si_eps_figures(img, title), [])
            for (ref, lead, bl), g in zip(split(got, lambda i: str(i) if got[i][0] == "image" else None, "0"), main.groups):
                put("eps:fig/" + g, EX.si_keep(main, "eps", bl))
        elif key == "other":
            es = [e for e in tab.entries() if Path(e["file"]).exists()]
            for e, (place, bl) in zip(es, tab.chapter_blocks(img, title)):
                put("other:" + str(e.get("uid")), EX.si_keep(main, "other", bl), place=place,
                    head=place[4:] if place.startswith("new:") else "")
        else:
            got = tab.si_figure(img, title)
            for _, lead, bl in split(got, lambda i: str(i) if got[i][0] == "image" else None, "0"):
                pid = EX.si_pid(main, key, Path(str(bl[0][1])).stem) if bl[0][0] == "image" else ""
                put(f"{key}:{'fig/' if key == 'hplc' else ''}{pid or 'main'}", EX.si_keep(main, key, bl))
        first = True
        for ref, kw in order:
            if not found[ref]:
                continue
            setup = "" if whole or tab is None else tab.si_setup_text()
            if first and setup:                            # Aufbau-Absatz der Methode (lokal hinterlegt)
                add("setup:" + key, [("char", SI.chem_html(setup))], kind="text", chapter="figs", paged=True,
                    title=T("si_item_setup", tab=_tab(key)))
            first = False
            add(ref, found[ref], paged=True, **kw)
    except Exception as ex:
        main.skip_part(ex, part=T("tab_" + key))
